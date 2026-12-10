"""Routes of the Settings pages: This Mac, open at login, load the last model, assistants.

``app`` is the running app module, handed in by the caller, so nothing here imports
it. What cannot be read is None, never zero or a guess (as in live_stats.py).
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import plistlib
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

import login_agent

GET_ROUTES = ("/api/mac", "/api/login-open", "/api/assistants")
POST_ROUTES = ("/api/mac/monitor", "/api/login-open", "/api/preload/last", "/api/assistants")

SYSCTL = "/usr/sbin/sysctl"
TOP = "/usr/bin/top"
OPEN = "/usr/bin/open"
MONITOR_APP = "Activity Monitor"
# `top` needs about a second for its second sample: asking again sooner reuses the answer.
CPU_SECONDS = 2.0
CPU_CACHE: dict = {}
CPU_LOCK = threading.Lock()
IDLE = re.compile(r"CPU usage:.*?([\d.]+)% idle")


def handle_get(app, path: str) -> tuple[int, dict] | None:
    """``(status, answer)`` for a path of ``GET_ROUTES``, else None."""
    if path == "/api/mac":
        return 200, mac_info(app)
    if path == "/api/login-open":
        return 200, login_open_status(app)
    if path == "/api/assistants":
        return 200, read_assistants(app)[1]
    return None


def handle_post(app, path: str, body: dict) -> tuple[int, dict] | None:
    """``(status, answer)`` for a path of ``POST_ROUTES``, else None."""
    if path == "/api/mac/monitor":
        return open_monitor(app)
    if path == "/api/login-open":
        if type(body.get("enabled")) is not bool:
            return 400, {"error": "enabled must be true or false"}
        try:
            return 200, set_login_open(app, body["enabled"])
        except app.engine_runtime.Refused as exc:
            return 409, {"error": str(exc)}
    if path == "/api/preload/last":
        return preload_last(app)
    if path == "/api/assistants":
        return change_assistants(app, body)
    return None


# -- This Mac ------------------------------------------------------------------ #
def _number(text: str) -> int | None:
    text = text.strip()
    return int(text) if text.isdigit() and int(text) > 0 else None


def _cpu_percent(app, now) -> float | None:
    """Processor use now: 100 minus idle, from the second of two samples."""
    with CPU_LOCK:
        at = now()
        if CPU_CACHE and at - CPU_CACHE["at"] < CPU_SECONDS:
            return CPU_CACHE["value"]
        ok, text = app.run_cmd([TOP, "-l", "2", "-n", "0", "-s", "1"], timeout=10)
        idle = IDLE.findall(text) if ok else []
        value = None
        if idle:
            value = round(min(100.0, max(0.0, 100.0 - float(idle[-1]))), 1)
        CPU_CACHE.update(at=at, value=value)
        return value


def mac_info(
    app,
    mac_ver=platform.mac_ver,
    machine=platform.machine,
    threads=os.cpu_count,
    now=time.monotonic,
) -> dict:
    """What the This Mac page shows. The chip and memory total are probed once by the app."""
    hardware = app.hardware()
    version = mac_ver()[0] or None
    total = hardware.get("ram_bytes") or None
    free = login_agent._free_memory(app)
    if free is not None and total and free > total:
        free = total
    used = round(100 * (1 - free / total), 1) if free is not None and total else None
    ok, cores = app.run_cmd([SYSCTL, "-n", "hw.physicalcpu"], timeout=5)
    return {
        "os_name": "macOS",
        "os_version": version,
        "chip": hardware.get("chip") or None,
        "arch": machine() or None,
        "cores": _number(cores) if ok else None,
        "threads": threads() or None,
        "ram_total_bytes": total,
        "ram_free_bytes": free,
        "ram_used_percent": used,
        "cpu_percent": _cpu_percent(app, now),
    }


def open_monitor(app) -> tuple[int, dict]:
    """Open macOS's own system monitor. It only shows; nothing here controls it."""
    ok, out = app.run_cmd([OPEN, "-a", MONITOR_APP], timeout=10)
    if ok:
        return 200, {"ok": True}
    return 500, {"error": f"could not open {MONITOR_APP}: {out.strip()[:200]}"}


# -- open the app at login (F54) -------------------------------------------------- #
OPEN_LABEL = "com.mlxstudio.app.login-open"
LAUNCHCTL = "/bin/launchctl"


def _item_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{OPEN_LABEL}.plist"


def _item_state(launcher: Path | None) -> str:
    """``ok``, ``missing``, ``other app`` or ``unreadable``."""
    try:
        with open(_item_path(), "rb") as handle:
            found = plistlib.load(handle)["ProgramArguments"]
    except FileNotFoundError:
        return "missing"
    except Exception:  # plistlib raises many kinds for a damaged file
        return "unreadable"
    return "ok" if launcher and found == [str(launcher)] else "other app"


def login_open_status(app, resources: Path | None = None) -> dict:
    """What the switch shows."""
    try:
        launcher, unavailable = login_agent.bundle_executable(app, resources), None
    except app.engine_runtime.Refused as exc:
        launcher, unavailable = None, str(exc)
    state = _item_state(launcher)
    enabled = state != "missing"
    problem = None
    if enabled and state != "ok":
        problem = (
            "Open at login is on, but its login item is not right. Switch it off and on again."
        )
    return {
        "available": launcher is not None,
        "unavailable_reason": unavailable,
        "enabled": enabled,
        "problem": problem,
    }


def _write_item(launcher: Path) -> None:
    path = _item_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    content = plistlib.dumps(
        {
            "Label": OPEN_LABEL,
            "ProgramArguments": [str(launcher)],  # no flag: the window opens as usual
            "RunAtLoad": True,
            "KeepAlive": False,  # one open per login, never a restart loop
        }
    )
    handle, temp = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(content)
            os.fchmod(out.fileno(), 0o644)  # launchd refuses a file others can write
        os.replace(temp, path)
    finally:
        with contextlib.suppress(OSError):  # already gone after a good replace
            os.unlink(temp)


def set_login_open(app, enabled: bool, resources: Path | None = None) -> dict:
    """Switch the login item on or off; it takes effect at the next login."""
    refused = app.engine_runtime.Refused
    if enabled:
        launcher = login_agent.bundle_executable(app, resources)  # refuses a source run
        try:
            _write_item(launcher)
        except OSError as exc:
            raise refused(f"The login item could not be written: {exc.strerror}.") from exc
    else:
        try:
            _item_path().unlink(missing_ok=True)
        except OSError as exc:
            raise refused(f"The login item could not be removed: {exc.strerror}.") from exc
        # Fails when launchd has not loaded it, which is as good.
        app.run_cmd([LAUNCHCTL, "bootout", f"gui/{os.getuid()}/{OPEN_LABEL}"], timeout=10)
    return login_open_status(app, resources)


# -- load the last model at start (F55) ------------------------------------------- #
PRELOAD: dict = {}
PRELOAD_LOCK = threading.Lock()


def preload_last(app) -> tuple[int, dict]:
    """Say whether the window should start the last served model, once per run of the app.

    The window then starts it through the normal start. Every check the login start
    makes comes first: the engine, the model's size against memory, and the port.
    A reason is given only when the user asked for this and it cannot be done.
    """
    with PRELOAD_LOCK:
        if PRELOAD.get("asked"):
            return 200, {"start": False}
        PRELOAD["asked"] = True  # the switch turned on later waits for the next launch
    if app.ui_settings().get("preload_last") != "on":
        return 200, {"start": False}
    state = app.STATE
    if state.server_pending or state.server_proc is not None or app._pid_alive(state.server_pid):
        return 200, {"start": False}
    repos = app._last_models()
    if not repos:
        return 200, {"start": False, "reason": "No model has been served on this Mac yet."}
    repo, engine = repos[0], app._last_engine()
    chosen = app.engines.get(engine)
    why = (
        login_agent._engine_problem(app, engine, repo)
        or login_agent._memory_problem(app, repo)
        or (chosen and app.engine_runtime.port_problem(chosen.port))
    )
    if why:
        return 200, {"start": False, "reason": why}
    return 200, {"start": True, "repo": repo, "engine": engine, "anthropic": app._last_anthropic()}


# -- saved assistants (F76) -------------------------------------------------------- #
ASSISTANT_MAX = 50
NAME_MAX = 60
PROMPT_MAX = 8000
ASSISTANT_FILE_MAX = 1024 * 1024


def _clean(value, limit: int, lines: bool) -> str | None:
    """The trimmed text, or None when it is empty, too long, not text or holds control characters."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    allowed = "\n\t" if lines else ""
    if not text or len(text) > limit or any(c < " " and c not in allowed for c in text):
        return None
    return text


def _assistant(entry) -> dict | None:
    if not isinstance(entry, dict):
        return None
    ident, name, prompt = (
        entry.get("id"),
        _clean(entry.get("name"), NAME_MAX, False),
        _clean(entry.get("prompt"), PROMPT_MAX, True),
    )
    if not (isinstance(ident, str) and ident.isalnum() and len(ident) <= 32 and name and prompt):
        return None
    return {"id": ident, "name": name, "prompt": prompt}


def read_assistants(app) -> tuple[bool, dict]:
    """``(file usable, {"assistants": [...]})``. A damaged file reads as empty with a ``problem``."""
    path = app.APP_DIR / "assistants.json"
    try:
        data = json.loads(app._read_small(path, ASSISTANT_FILE_MAX).decode("utf-8"))
        found = data["assistants"]
        if not isinstance(found, list):
            raise ValueError("not a list")
    except FileNotFoundError:
        return True, {"assistants": []}
    except (OSError, ValueError, KeyError, TypeError):
        return False, {
            "assistants": [],
            "problem": "The saved assistants file cannot be read, so it is left as it is.",
        }
    return True, {"assistants": [one for one in map(_assistant, found) if one]}


def change_assistants(app, body: dict) -> tuple[int, dict]:
    """Save (new when there is no ``id``, else an edit) or delete one assistant."""
    usable, state = read_assistants(app)
    if not usable:
        return 409, {"error": state["problem"]}
    kept, action = state["assistants"], body.get("action")
    if action == "delete":
        ident = body.get("id")
        if not isinstance(ident, str):
            return 400, {"error": "id is required"}
        if not any(one["id"] == ident for one in kept):
            return 404, {"error": "That assistant is not saved."}
        kept = [one for one in kept if one["id"] != ident]
    elif action == "save":
        name, prompt = (
            _clean(body.get("name"), NAME_MAX, False),
            _clean(body.get("prompt"), PROMPT_MAX, True),
        )
        if not name:
            return 400, {"error": f"The name needs 1 to {NAME_MAX} characters, on one line."}
        if not prompt:
            return 400, {"error": f"The instructions need 1 to {PROMPT_MAX} characters."}
        ident = body.get("id")
        if ident is not None and not (
            isinstance(ident, str) and any(one["id"] == ident for one in kept)
        ):
            return 404, {"error": "That assistant is not saved."}
        if any(one["name"].lower() == name.lower() and one["id"] != ident for one in kept):
            return 400, {"error": "An assistant with this name already exists."}
        if ident is None:
            if len(kept) >= ASSISTANT_MAX:
                return 400, {"error": f"At most {ASSISTANT_MAX} assistants can be saved."}
            kept = [*kept, {"id": uuid.uuid4().hex[:16], "name": name, "prompt": prompt}]
        else:
            kept = [
                {"id": ident, "name": name, "prompt": prompt} if one["id"] == ident else one
                for one in kept
            ]
    else:
        return 400, {"error": "action must be save or delete"}
    try:
        app.APP_DIR.mkdir(parents=True, exist_ok=True)
        app._write_private(
            app.APP_DIR / "assistants.json", json.dumps({"assistants": kept}, indent=2)
        )
    except OSError as exc:
        return 500, {"error": f"The assistants could not be saved: {exc.strerror}."}
    return 200, {"assistants": kept}
