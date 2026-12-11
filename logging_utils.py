"""Logging utilities for MLX Studio: rotation, activity log, diagnostics."""

from __future__ import annotations

import contextlib
import json
import platform
import zipfile
from datetime import datetime
from pathlib import Path

import engine_runtime

from config import (
    ACTIVITY_LOG,
    APP_DIR,
    APP_LOG,
    APP_NAME,
    APP_UPDATE_URL,
    APP_VERSION,
    CACHE_DIR,
    LOG_BACKUPS,
    LOG_DIR,
    LOG_LOCK,
    LOG_MAX_BYTES,
    PORT,
    SERVER_LOG,
    UI_DIR,
)


def _rotate(path: Path) -> None:
    """Keep path, path.1 … path.N, dropping the oldest. Best effort."""
    try:
        if not path.exists() or path.stat().st_size < LOG_MAX_BYTES:
            return
    except OSError:
        return
    with contextlib.suppress(OSError):
        for index in range(LOG_BACKUPS - 1, 0, -1):
            older = path.with_name(f"{path.name}.{index}")
            if older.exists():
                older.replace(path.with_name(f"{path.name}.{index + 1}"))
        path.replace(path.with_name(f"{path.name}.1"))


def _migrate_legacy_logs() -> None:
    """Move 2.0.0-era logs from ~/.mlx_studio/ into ~/.mlx_studio/logs/."""
    for legacy in (APP_DIR / "activity.log", APP_DIR / "launch.log"):
        if not legacy.is_file():
            continue
        target = LOG_DIR / legacy.name
        with contextlib.suppress(OSError):
            if not target.exists():
                legacy.replace(target)
                target.chmod(0o600)
            else:
                legacy.unlink(missing_ok=True)


def _append(path: Path, line: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with LOG_LOCK:
            _rotate(path)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line if line.endswith("\n") else line + "\n")
            with contextlib.suppress(OSError):
                path.chmod(0o600)
    except OSError as exc:
        print(f"log write failed ({path.name}): {exc}")


def log_app(level: str, message: str, **fields) -> None:
    """Structured application log: lifecycle, HTTP errors, worker failures."""
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "level": level,
        "message": message,
    }
    if fields:
        entry.update(fields)
    _append(APP_LOG, json.dumps(entry, ensure_ascii=False, default=str))


def log_activity(action: str, model: str, status: str, detail: str) -> None:
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "model": model,
        "status": status,
        "detail": detail,
    }
    _append(ACTIVITY_LOG, json.dumps(entry, ensure_ascii=False))


def _read_jsonl(path: Path, limit: int) -> list[dict]:
    if not path.exists():
        return []
    out: list[dict] = []
    try:
        with open(path, encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    out.append(
                        {
                            "timestamp": "",
                            "action": "raw",
                            "model": "",
                            "status": "info",
                            "detail": line,
                        }
                    )
    except OSError:
        return []
    return out[-limit:]


def read_activity(limit: int = 2000) -> list[dict]:
    return _read_jsonl(ACTIVITY_LOG, limit)


def read_app_log(limit: int = 500) -> list[dict]:
    return _read_jsonl(APP_LOG, limit)


def log_files() -> list[dict]:
    """Every file in the log folder, newest first, with size and mtime."""
    from app import human_size

    out: list[dict] = []
    if not LOG_DIR.is_dir():
        return out
    for path in sorted(LOG_DIR.iterdir()):
        if not path.is_file():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        out.append(
            {
                "name": path.name,
                "size": stat.st_size,
                "size_h": human_size(stat.st_size),
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "path": str(path),
            }
        )
    out.sort(key=lambda f: f["modified"], reverse=True)
    return out


def environment_report() -> dict:
    """Facts a maintainer needs to triage a report, with no prompts included."""
    from app import hardware, installed_models, pkg_version, _wanted_port

    hw = hardware()
    return {
        "app": {"name": APP_NAME, "version": APP_VERSION},
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "chip": hw["chip"],
        "ram": hw["ram"],
        "packages": {
            "mlx": pkg_version("mlx"),
            "mlx-lm": pkg_version("mlx-lm"),
            "huggingface-hub": pkg_version("huggingface-hub"),
            "pywebview": pkg_version("pywebview"),
        },
        "paths": {
            "app_dir": str(APP_DIR),
            "log_dir": str(LOG_DIR),
            "cache_dir": str(CACHE_DIR),
            "ui_dir": str(UI_DIR),
        },
        "ports": {"app": PORT, "server": _wanted_port()},
        "env": {
            "MLX_STUDIO_UPDATE_URL": APP_UPDATE_URL or "",
            "HF_TOKEN": "set" if __import__("os").environ.get("HF_TOKEN") else "",
        },
        "models": [m["repo"] for m in installed_models()],
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_diagnostic_bundle() -> tuple[bytes, str]:
    """Zip the log folder plus an environment report, ready to attach to an issue.

    Chat text is not logged on purpose, but error messages and the background
    server's output (server.log) can quote it. The user saves the bundle; it is
    never uploaded anywhere automatically.
    """
    import io

    buffer = io.BytesIO()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"mlx-studio-diagnostics-{stamp}.zip"
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "environment.json", json.dumps(environment_report(), indent=2, ensure_ascii=False)
        )
        if LOG_DIR.is_dir():
            for path in sorted(LOG_DIR.iterdir()):
                if path.is_file():
                    with contextlib.suppress(OSError):
                        text = path.read_bytes().decode("utf-8", "surrogateescape")
                        text = engine_runtime.redact(text)
                        archive.writestr(
                            f"logs/{path.name}", text.encode("utf-8", "surrogateescape")
                        )
    return buffer.getvalue(), name