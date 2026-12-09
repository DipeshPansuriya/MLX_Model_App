"""Routes of the Settings pages: This Mac, open at login, load the last model, assistants.

``app`` is the running app module, handed in by the caller, so nothing here imports
it. What cannot be read is None, never zero or a guess (as in live_stats.py).
"""

from __future__ import annotations

import os
import platform
import re
import threading
import time

import login_agent

GET_ROUTES = ("/api/mac",)
POST_ROUTES = ("/api/mac/monitor",)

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
    return None


def handle_post(app, path: str, body: dict) -> tuple[int, dict] | None:
    """``(status, answer)`` for a path of ``POST_ROUTES``, else None."""
    if path == "/api/mac/monitor":
        return open_monitor(app)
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
