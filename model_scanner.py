"""Model directory scanning logic for MLX Studio."""

from __future__ import annotations

import contextlib
import fnmatch
import json
import re
import threading
import time
from pathlib import Path

from config import CACHE_DIR


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{int(num)} B" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


# Written into a model folder while this app downloads it; lists the expected files.
DOWNLOAD_MARKER = ".mlx_studio_download.json"
WEIGHT_SUFFIXES = (".safetensors", ".npz", ".gguf", ".bin")
# The files mlx_lm reads; a model without the others (README and so on) still runs.
RUNTIME_PATTERNS = (
    "*.json",
    "model*.safetensors",
    "*.txt",
    "*.jinja",
    "*.tiktoken",
    "tokenizer.model",
)
# Re-walk even an unchanged-looking model after this long (a growing partial file
# changes no directory timestamp).
MODEL_SCAN_TTL = 30.0
_model_cache: dict[str, tuple[tuple, float, dict]] = {}
_model_cache_lock = threading.Lock()


def invalidate_models() -> None:
    with _model_cache_lock:
        _model_cache.clear()


def _model_stamp(entry: Path) -> tuple:
    """Directory timestamps that move when files are added, removed or renamed."""
    paths = [entry, entry / "blobs", entry / "refs", entry / "snapshots"]
    with contextlib.suppress(OSError):
        paths += sorted((entry / "snapshots").iterdir())
    stamp = []
    for path in paths:
        with contextlib.suppress(OSError):
            stamp.append((path.name, path.stat().st_mtime_ns))
    return tuple(stamp)


def _snapshot_complete(snapshot: Path) -> bool:
    """Weights present, including every shard that an index or file name announces."""
    names = {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()}
    if not any(name.endswith(WEIGHT_SUFFIXES) for name in names):
        return False
    for name in names:
        if name.endswith(".safetensors.index.json"):
            try:
                shards = set(
                    json.loads((snapshot / name).read_text("utf-8"))["weight_map"].values()
                )
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                return False
            if not shards <= names:
                return False
        shard = re.fullmatch(r"(.*)-\d{5}-of-(\d{5})(\.\w+)", name)
        if shard:
            stem, total, suffix = shard.groups()
            if any(
                f"{stem}-{i:05d}-of-{total}{suffix}" not in names for i in range(1, int(total) + 1)
            ):
                return False
    return True


def _hub_reports_incomplete(repo: str) -> bool:
    """Ask the hub library, offline, whether its cached file listing has gaps."""
    try:
        from huggingface_hub import snapshot_download

        snapshot_download(
            repo,
            cache_dir=str(CACHE_DIR),
            local_files_only=True,
            allow_patterns=list(RUNTIME_PATTERNS),
        )
    except Exception as exc:
        # Anything else (not installed, no refs) says nothing about completeness.
        return type(exc).__name__ == "IncompleteSnapshotError"
    return False


def _model_complete(entry: Path, repo: str) -> bool:
    snapshots = entry / "snapshots"
    try:
        commit = (entry / "refs" / "main").read_text("utf-8").strip()
    except OSError:
        commit = ""
    marker = entry / DOWNLOAD_MARKER
    if marker.is_file():
        try:
            wanted = json.loads(marker.read_text("utf-8"))
            revision = wanted.get("revision") or commit
            files = wanted["files"]
            needed = [n for n in files if any(fnmatch.fnmatch(n, p) for p in RUNTIME_PATTERNS)]
            if not any(n.endswith(WEIGHT_SUFFIXES) for n in needed):
                needed = files  # a layout these patterns do not describe
            if all((snapshots / revision / name).is_file() for name in needed):
                return True
            if not commit or commit == revision:
                return False
            # Another tool has since fetched a newer revision: judge that one.
            newer = snapshots / commit
            return (
                ("config.json" not in files or (newer / "config.json").is_file())
                and newer.is_dir()
                and _snapshot_complete(newer)
                and not _hub_reports_incomplete(repo)
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return False
    if any((entry / "blobs").glob("*.incomplete")):
        return False
    if commit and (snapshots / commit).is_dir():
        candidates = [snapshots / commit]
    else:
        candidates = [p for p in snapshots.glob("*") if p.is_dir()]
    return any(map(_snapshot_complete, candidates)) and not _hub_reports_incomplete(repo)


def _scan_model(entry: Path) -> dict:
    parts = entry.name.split("--")
    repo = f"{parts[1]}/{'--'.join(parts[2:])}"
    # Snapshot files are symlinks into ../blobs; follow them and de-duplicate
    # by inode so shared blobs are not counted twice.
    seen: set[tuple[int, int]] = set()
    size = 0
    for f in entry.rglob("*"):
        try:
            st = f.stat()  # follows symlinks
        except OSError:
            continue
        if not f.is_file():
            continue
        key = (st.st_dev, st.st_ino)
        if key in seen:
            continue
        seen.add(key)
        size += st.st_size
    return {
        "repo": repo,
        "path": str(entry),
        "size": size,
        "size_h": human_size(size),
        "complete": _model_complete(entry, repo),
    }


def installed_models(cache_dir: Path | None = None) -> list[dict]:
    """Every model folder in the cache; ``complete`` is False for partial downloads.

    ``cache_dir`` defaults to the config cache; the app passes its own so the tests
    (which point the app's cache at a temporary home) see the models they made.
    """
    root = CACHE_DIR if cache_dir is None else cache_dir
    if not root.exists():
        return []
    models: list[dict] = []
    for entry in sorted(root.iterdir()):
        if not entry.name.startswith("models--") or len(entry.name.split("--")) < 3:
            continue
        stamp = _model_stamp(entry)
        with _model_cache_lock:
            cached = _model_cache.get(str(entry))
        if cached and cached[0] == stamp and time.monotonic() - cached[1] < MODEL_SCAN_TTL:
            model = cached[2]
        else:
            model = _scan_model(entry)
            with _model_cache_lock:
                _model_cache[str(entry)] = (stamp, time.monotonic(), model)
        models.append(dict(model))
    models.sort(key=lambda m: m["repo"])
    return models


def _complete_models(cache_dir: Path | None = None) -> set[str]:
    """Installed models whose files are all there."""
    return {m["repo"] for m in installed_models(cache_dir) if m["complete"]}
