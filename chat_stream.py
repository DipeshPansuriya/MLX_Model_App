"""Chat streaming logic for MLX Studio.

Extracted from app.py (ledger row 1985). Contains the SSE streaming pipeline:
connecting to the API server, reading SSE events, replying stats, and the
public stream_chat generator. Saved-chat helpers and chat CRUD stay in app.py.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import queue
import socket
import sys
import threading
import time

import chat_store  # noqa: F401  (used by callers in app.py)
import engine_runtime  # noqa: F401  (used by _chat_headers)
import feature_routes
import request_log

# --------------------------------------------------------------------------- #
# Chat constants (also used by app.py constants section)
# --------------------------------------------------------------------------- #
CHAT_CONNECT_SECONDS = 5
CHAT_BEAT_SECONDS = 1.0
CHAT_LINE_BYTES = 1024 * 1024
CHAT_ERROR_BYTES = 64 * 1024
CHAT_CUT_SHORT = "The API server stopped before the reply finished. Check the API Server page."
CHAT_EMPTY_RESPONSE = (
    "The model returned no content. The request may have been too complex or hit a limit."
)
CHAT_STREAM_TIMEOUT_SECONDS = 300
CHAT_RETRY_ATTEMPTS = 3
CHAT_RETRY_DELAY_BASE = 0.5

# Set by app.py after importing; avoids circular import.
HOST: str = "127.0.0.1"


def _set_host(host: str) -> None:
    global HOST
    HOST = host


# --------------------------------------------------------------------------- #
# Saved-chat page tracking (UNSEEN / _page_save)
# --------------------------------------------------------------------------- #
import collections  # noqa: E402

UNSEEN: collections.OrderedDict = collections.OrderedDict()
UNSEEN_MAX = 32
UNSEEN_LOCK = threading.Lock()


def saved_chats_factory(app_dir_path):
    """Return a factory that creates a ChatStore rooted at app_dir/chats."""
    from pathlib import Path

    chats_dir = Path(app_dir_path) / "chats"
    return chat_store.ChatStore(chats_dir)


# --------------------------------------------------------------------------- #
# Chat helper functions
# --------------------------------------------------------------------------- #
def _chat_refusal(stream: http.client.HTTPResponse) -> str:
    """The API server's own words for a refused request."""
    try:
        error = json.loads(stream.read(CHAT_ERROR_BYTES))["error"]
        if isinstance(error, dict):
            error = error["message"]
        said = str(error)[:500]
    except Exception:
        said = f"{stream.status} {stream.reason}"
    return f"The API server refused the request: {said}"


def _chat_target(repo: str, messages: list[dict], settings: dict, running_engine, server_port_fn):
    """What Chat asks the running server, and on which port."""
    engine = running_engine()
    body = {
        "model": engine.request_model,
        "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        "stream": True,
        "stream_options": {"include_usage": True},
        **settings,
    }
    return body, server_port_fn()


def _chat_headers(running_engine, server_port_fn, state, key_file_fn):
    """The headers for the running server, only while every listener on its port is it."""
    engine = running_engine()
    key = engine.read_key(key_file_fn()) if engine.direct else None
    if (engine.direct and not key) or not engine_runtime.listener_is(
        server_port_fn(), state.server_pid
    ):
        unsent = "The key was not sent" if engine.direct else "Nothing was sent"
        raise engine_runtime.Refused(
            f"{unsent}: another program may listen on the server's port. "
            "Press Stop, then Start Server."
        )
    return {"Authorization": f"Bearer {key}"} if key else {}


def _read_reply(conn: http.client.HTTPConnection, body: bytes, put, headers=None) -> None:
    """Send the request and ``put`` what comes back; runs in its own thread."""
    usage, finish = {}, None
    last_error = None

    for attempt in range(CHAT_RETRY_ATTEMPTS):
        try:
            headers = {"Content-Type": "application/json", **(headers or {})}
            conn.request("POST", "/v1/chat/completions", body, headers)
            response = conn.getresponse()
            if response.status != 200:
                put(("error", _chat_refusal(response)))
                return
            token_count = 0
            while line := response.readline(CHAT_LINE_BYTES):
                line = line.decode("utf-8").strip()
                if line.startswith(": keepalive "):
                    done, _, total = line.removeprefix(": keepalive ").partition("/")
                    with contextlib.suppress(ValueError):
                        put(("status", {"state": "prompt", "done": int(done), "total": int(total)}))
                if not line.startswith("data: "):
                    continue
                if line == "data: [DONE]":
                    if token_count == 0 and finish != "length":
                        put(("error", CHAT_EMPTY_RESPONSE))
                    else:
                        put(("end", {"usage": usage, "finish": finish}))
                    return
                data = json.loads(line.removeprefix("data: "))
                usage = data.get("usage") or usage
                for choice in data.get("choices") or []:
                    finish = choice.get("finish_reason") or finish
                    delta = choice.get("delta") or {}
                    for kind, key in (
                        ("reasoning", "reasoning"),
                        ("reasoning", "reasoning_content"),
                        ("token", "content"),
                    ):
                        if isinstance(delta.get(key), str) and delta[key]:
                            token_count += 1
                            put((kind, delta[key]))
            put(("error", CHAT_CUT_SHORT))
            return
        except (OSError, http.client.HTTPException) as exc:
            last_error = exc
            if attempt < CHAT_RETRY_ATTEMPTS - 1:
                delay = CHAT_RETRY_DELAY_BASE * (2**attempt)
                time.sleep(delay)
                continue
            else:
                put(("error", CHAT_CUT_SHORT))
                return
        except Exception as exc:
            put(("error", f"The API server sent a reply that could not be read: {exc}"[:500]))
            return


def _reply_stats(usage: dict, asked: float, first, ended: float, mode: str | None) -> dict:
    """The figures under a reply: the server's counts and this app's clock."""
    counts = {k: usage.get(f"{k}_tokens") for k in ("prompt", "completion")}
    prompt, reply = (v if type(v) is int and v >= 0 else None for v in counts.values())
    writing = ended - first if first else 0
    return {
        "first_s": round(first - asked, 2) if first else None,
        "tps": round(reply / writing, 1) if reply and reply > 1 and writing >= 0.05 else None,
        "prompt_tokens": prompt,
        "reply_tokens": reply,
        "mode": mode,
    }


def _page_save(save: dict, screen, saved_chats_fn) -> dict:
    """Where this send is to be saved."""
    named = (save.get("id"), save.get("updated"))
    screen = screen if isinstance(screen, str) and 0 < len(screen) <= 64 else None
    target = {"id": named[0], "updated": named[1], "named": named, "screen": screen}
    with UNSEEN_LOCK:
        last = UNSEEN.get(screen)
    if last and last[0] == named:
        try:
            saved_chats_fn().current(*last[1])
        except chat_store.ChatError:
            return target
        target.update(id=last[1][0], updated=last[1][1], retry=True)
    return target


def _chat_extras(body: dict, ui_settings_fn, saved_chats_fn) -> tuple[str, dict, dict | None]:
    """``(system, settings, save)`` sent with a message; ChatError if unusable."""
    system, own = chat_store.clean_extras(body.get("system", ""), body.get("settings", {}))
    save = body.get("save")
    if save is None:
        return system, own, None
    if not isinstance(save, dict):
        raise chat_store.Invalid("save must name the chat")
    if ui_settings_fn()["save_history"] != "on":
        return system, own, None
    save = _page_save(save, body.get("screen"), saved_chats_fn)
    if save["id"] is not None:
        saved_chats_fn().current(save["id"], save["updated"])
    return system, own, save


def _split_reply(reasoning: str, content: str) -> tuple[str, str]:
    """``(thinking, answer)``, as the screen splits them."""
    text = content.lstrip()
    if text.startswith("<think>"):
        thought, _, answer = text[len("<think>") :].partition("</think>")
        return (reasoning + thought).strip(), answer.lstrip()
    return reasoning.strip(), content


def _save_turn(
    repo: str,
    messages: list[dict],
    extras: tuple,
    reply: dict,
    done: dict,
    saved_chats_fn,
) -> dict:
    """Save an answered or stopped turn; what to add to the ``done`` event."""
    system, own, save = extras
    thinking, answer = _split_reply(reply["reasoning"], reply["token"])
    if save is None or not answer.strip():
        return {}
    turns = [{k: m[k] for k in ("role", "content", "files") if k in m} for m in messages]
    turns.append(
        {
            "role": "assistant",
            "content": answer,
            "thinking": thinking,
            "stats": done.get("stats") or {},
            "stopped": bool(done.get("stopped")),
        }
    )
    kept = {"model": repo, "system": system, "settings": own}
    try:
        if save["id"] is None:
            chat = saved_chats_fn().create(turns, **kept)
        else:
            chat = saved_chats_fn().append(
                save["id"], save["updated"], turns, whole=True, retry="retry" in save, **kept
            )
    except chat_store.ChatError as exc:
        return {"save_error": f"This reply was not saved: {exc}."}
    if screen := save["screen"]:
        with UNSEEN_LOCK:
            UNSEEN[screen] = (save["named"], (chat["id"], chat["updated"]))
            UNSEEN.move_to_end(screen)
            while len(UNSEEN) > UNSEEN_MAX:
                UNSEEN.popitem(last=False)
    return {"chat": saved_chats_fn().summary(chat)}


# Pinned chats, folders and cut turns (row 1935).
CHAT_TURN_ROUTES = frozenset(
    {"pin", "move", "cut", "remove", "folder-create", "folder-rename", "folder-delete"}
)


def _chat_turns(store: chat_store.ChatStore, name: str, body: dict) -> dict:
    chat_id = body.get("id")
    if name == "pin":
        return store.summary(store.pin(chat_id, body.get("pinned")))
    if name == "move":
        if "folder_id" not in body:
            raise chat_store.Invalid("folder_id must be named")
        return store.summary(store.move(chat_id, body["folder_id"]))
    if name in ("cut", "remove"):
        change = store.cut if name == "cut" else store.remove
        return store.summary(
            change(chat_id, body.get("updated"), index=body.get("index"), count=body.get("count"))
        )
    if name == "folder-create":
        return store.folder_create(body.get("name"))
    if name == "folder-rename":
        return store.folder_rename(chat_id, body.get("name"))
    if body.get("confirm") is not True:
        raise chat_store.Invalid("confirm must be true")
    store.folder_delete(chat_id)
    return {"ok": True}


def chat_change(
    name: str, body: dict, saved_chats_fn
) -> tuple[int, dict]:
    """The POST routes under ``/api/chats/``: ``(status, answer)``."""
    store = saved_chats_fn()
    chat_id = body.get("id")
    try:
        if name in ("delete", "delete-all") and body.get("confirm") is not True:
            return 400, {"error": "confirm must be true"}
        if name == "search":
            return 200, store.search(body.get("query"))
        if name == "rename":
            return 200, store.summary(store.rename(chat_id, body.get("title")))
        if name == "settings":
            system, own = chat_store.clean_extras(body.get("system"), body.get("settings"))
            chat = store.update(chat_id, body.get("updated"), system=system, settings=own)
            return 200, store.summary(chat)
        if name == "delete":
            store.delete(chat_id)
            return 200, {"ok": True}
        if name == "delete-all":
            return 200, store.delete_all()
        if name in CHAT_TURN_ROUTES:
            return 200, _chat_turns(store, name, body)
    except chat_store.ChatError as exc:
        return exc.status, {"error": str(exc)}
    return 404, {"error": "unknown chat action"}


# --------------------------------------------------------------------------- #
# Core streaming pipeline
# --------------------------------------------------------------------------- #
def _stream_chat(
    repo: str,
    messages: list[dict],
    stop: threading.Event,
    state,
    system: str = "",
    own: dict | None = None,
    track: dict | None = None,
    *,
    chat_settings_fn,
    performance_in_force_fn,
    running_engine_fn,
    server_port_fn,
    key_file_fn,
    app_module=None,
):
    """Ask the running API server, yielding ``(event, data)`` for the browser."""
    if system.strip():
        messages = [{"role": "system", "content": system}, *messages]
    asked_body, port = _chat_target(
        repo, messages, {**chat_settings_fn(repo), **(own or {})}, running_engine_fn, server_port_fn
    )
    served = (state.server_engine, state.server_pid)
    body = json.dumps(asked_body).encode("utf-8")
    conn = http.client.HTTPConnection(HOST, port, timeout=CHAT_CONNECT_SECONDS)
    try:
        conn.connect()
    except OSError:
        yield ("error", "The API server could not be reached. Check the API Server page.")
        return
    sock = conn.sock
    conn.auto_open = 0
    sock.settimeout(CHAT_STREAM_TIMEOUT_SECONDS)
    inbox: queue.Queue = queue.Queue()
    asked = time.monotonic()
    try:
        headers = _chat_headers(running_engine_fn, server_port_fn, state, key_file_fn)
    except engine_runtime.Refused as exc:
        conn.close()
        yield ("error", str(exc))
        return
    reader = (conn, body, inbox.put, headers) if headers else (conn, body, inbox.put)
    threading.Thread(target=_read_reply, args=reader, daemon=True).start()
    pieces, first = 0, None
    try:
        while True:
            try:
                item = inbox.get(timeout=CHAT_BEAT_SECONDS)
            except queue.Empty:
                item = None
            if stop.is_set():
                item = ("end", {"usage": {}, "finish": None})
            if item is None:
                yield ("status", {"state": "waiting"})
                continue
            kind, data = item
            if kind in ("token", "reasoning"):
                pieces += 1
                first = first or time.monotonic()
            if kind != "end":
                yield item
                if kind == "error":
                    return
                continue
            tokens = data["usage"].get("completion_tokens") or pieces
            if track is not None:
                track.update(usage=data["usage"], finish=data["finish"])
            ended = time.monotonic()
            elapsed = max(ended - first, 1e-6) if first else 0
            mode = performance_in_force_fn(repo)
            done = {
                "tokens": tokens,
                "tps": round(tokens / elapsed, 1) if elapsed else 0.0,
                "elapsed": round(elapsed, 2),
                "stopped": stop.is_set(),
                "truncated": data["finish"] == "length",
                "repo": repo,
                "stats": _reply_stats(data["usage"], asked, first, ended, mode),
            }
            feature_routes.record_chat_speed(app_module or sys.modules.get("app"), done, *served)
            yield ("done", done)
            return
    finally:
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        conn.close()
        sock.close()


def stream_chat(
    repo: str,
    messages: list[dict],
    stop: threading.Event,
    state,
    system: str = "",
    own: dict | None = None,
    *,
    chat_settings_fn,
    performance_in_force_fn,
    running_engine_fn,
    server_port_fn,
    key_file_fn,
    app_module=None,
):
    """``_stream_chat``, with the request written in this app's request log."""
    shown = [{"role": "system", "content": system}, *messages] if system.strip() else messages
    rid = request_log.request_begin("chat", repo, running_engine_fn().id, shown)
    track: dict = {}
    reply: list[str] = []
    try:
        for event, data in _stream_chat(
            repo,
            messages,
            stop,
            state,
            system,
            own,
            track,
            chat_settings_fn=chat_settings_fn,
            performance_in_force_fn=performance_in_force_fn,
            running_engine_fn=running_engine_fn,
            server_port_fn=server_port_fn,
            key_file_fn=key_file_fn,
            app_module=app_module,
        ):
            if event == "token" and len(reply) < request_log.REQUEST_TEXT_MAX:
                reply.append(data)
            elif event == "error":
                request_log.request_end(rid, "error", error=str(data)[:300], text=["".join(reply), None])
            elif event == "done":
                request_log.request_end(
                    rid,
                    "stopped" if data["stopped"] else "completed",
                    **request_log._request_fields(data, track),
                    text=["".join(reply), None],
                )
            yield event, data
    finally:
        request_log.request_end(rid, "stopped")