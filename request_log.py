"""In-memory request log for MLX Studio API requests."""

from __future__ import annotations

import collections
import threading
from datetime import datetime

# Will be set by app.py after importing ui_settings
_text_kept_fn = None


def _set_text_kept_function(fn):
    """Set the function to check if text should be kept (ui_settings)."""
    global _text_kept_fn
    _text_kept_fn = fn


REQUEST_LOG_MAX = 200
REQUEST_TEXT_MAX = 20_000
REQUEST_LOG: collections.deque = collections.deque(maxlen=REQUEST_LOG_MAX)
REQUEST_LOCK = threading.Lock()
REQUEST_TOTALS: dict = {}


def _request_reset_totals() -> None:
    REQUEST_TOTALS.update(
        in_flight=0, requests=0, completed=0, errors=0, latency=[0.0, 0], speed=[0.0, 0]
    )


_request_reset_totals()


def _text_kept() -> bool:
    if _text_kept_fn is None:
        return False
    return _text_kept_fn()


def _clip(text: str) -> str:
    return text if len(text) <= REQUEST_TEXT_MAX else "…" + text[-REQUEST_TEXT_MAX:]


def request_begin(kind: str, repo: str, engine: str, messages: list[dict]) -> int:
    """Open a row for a request just sent; returns its id."""
    prompt = "\n\n".join(f"[{m.get('role')}] {m.get('content')}" for m in messages)
    with REQUEST_LOCK:
        REQUEST_TOTALS["requests"] += 1
        REQUEST_TOTALS["in_flight"] += 1
        rid = REQUEST_TOTALS["requests"]
        REQUEST_LOG.append(
            {
                "id": rid,
                "kind": kind,
                "at": datetime.now().strftime("%H:%M:%S"),
                "model": repo,
                "engine": engine,
                "status": "running",
                "_prompt": _clip(prompt) if _text_kept() else "",
                "_reply": "",
            }
        )
    return rid


def request_end(rid: int, status: str, text=None, **fields) -> None:
    """Close the row. Only the first ending counts; later calls change nothing."""
    with REQUEST_LOCK:
        row = next((r for r in REQUEST_LOG if r["id"] == rid), None)
        if row is None or row["status"] != "running":
            return
        row.update(fields, status=status)
        if text and _text_kept():
            row["_reply"] = _clip(text[0])
        totals = REQUEST_TOTALS
        totals["in_flight"] -= 1
        totals["errors" if status == "error" else "completed"] += 1
        if status != "error" and fields.get("elapsed_s") is not None:
            totals["latency"][0] += fields["elapsed_s"]
            totals["latency"][1] += 1
        if status != "error" and fields.get("tps"):
            totals["speed"][0] += fields["tps"]
            totals["speed"][1] += 1


def _request_fields(done: dict, track: dict) -> dict:
    """The figures of an answered reply, from the done event and the server's usage."""
    stats, usage = done.get("stats") or {}, track.get("usage") or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    return {
        "first_s": stats.get("first_s"),
        "elapsed_s": done.get("elapsed"),
        "prompt_tokens": stats.get("prompt_tokens"),
        "reply_tokens": stats.get("reply_tokens") or done.get("tokens"),
        "cached_tokens": cached if type(cached) is int and cached >= 0 else None,
        "tps": done.get("tps") or None,
        "stop_reason": track.get("finish"),
        "mode": stats.get("mode"),
    }


def request_tiles() -> dict:
    with REQUEST_LOCK:
        t = REQUEST_TOTALS
        mean = lambda pair: round(pair[0] / pair[1], 2) if pair[1] else None  # noqa: E731
        return {
            "in_flight": t["in_flight"],
            "requests": t["requests"],
            "completed": t["completed"],
            "errors": t["errors"],
            "avg_latency_s": mean(t["latency"]),
            "tokens_per_s": mean(t["speed"]),
        }


def _request_row(row: dict, text: bool = False) -> dict:
    out = {k: v for k, v in row.items() if not k.startswith("_")}
    if text:
        kept = _text_kept()
        out.update(
            prompt=row["_prompt"] if kept else "",
            reply=row["_reply"] if kept else "",
            text_kept=kept,
        )
    return out


def request_list() -> list[dict]:
    """The newest request first, without the prompt and reply text."""
    with REQUEST_LOCK:
        return [_request_row(row) for row in reversed(REQUEST_LOG)]


def request_detail(ident) -> tuple[int, dict]:
    if not (isinstance(ident, str) and ident.isdigit() and len(ident) < 10):
        return 400, {"error": "id must be a number"}
    with REQUEST_LOCK:
        row = next((r for r in REQUEST_LOG if r["id"] == int(ident)), None)
        if row is None:
            return 404, {"error": "That request is no longer in the list."}
        return 200, _request_row(row, text=True)


def request_forget_text() -> None:
    """Drop every prompt and reply held: Save history was switched off."""
    with REQUEST_LOCK:
        for row in REQUEST_LOG:
            row["_prompt"] = row["_reply"] = ""


def request_clear() -> None:
    with REQUEST_LOCK:
        REQUEST_LOG.clear()
        _request_reset_totals()
