"""Import a local MLX model folder into the model cache (read-only on the user's folder).

The path text comes from the user, so it is checked before anything is read: it must be
absolute with no ``..``, sit inside the user's home folder or an external disk
(``/Volumes``), name a real folder (not a link), and hold ``config.json`` and
``model*.safetensors``. A link anywhere inside that points out of the folder refuses the
whole import. Only the files the engines read are brought in, never hidden files or
files whose name looks like a secret, and never sub folders. The files are hard linked
when the cache is on the same disk, copied otherwise, into a folder made beside the
final one and renamed into place, so a failure leaves nothing half done.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

NAME_MAX = 80
REPO_OWNER = "local"
EXTERNAL_DISKS = "/Volumes"
WHERE = "the folder must be inside your home folder or an external disk"
MARGIN = 256 * 1024 * 1024  # room left after the copy
SECRET_NAME = re.compile(
    r"(^\.)|\.(pem|key|p12|pfx|crt|cer|keystore)$|^id_(rsa|dsa|ecdsa|ed25519)|"
    r"secret|password|passwd|credential|\.netrc|(^|[-_.])(api[-_]?key|token)([-_.]|$)|^hf_token",
    re.IGNORECASE,
)


class ImportRefused(Exception):
    """The folder cannot be imported; the message says why."""


def free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def _allowed(path: str) -> str:
    """The path, only if it is below the home folder or an external disk; else refused.

    Each root has its own ``if`` so the check is plain: the value returned is the one
    that passed it. The root itself does not pass (the prefix ends with a separator).
    """
    home = os.path.realpath(os.path.expanduser("~")).rstrip(os.sep) + os.sep
    safe = ""
    if path.startswith(home):
        safe = path
    if home == os.sep:  # a home folder of "/" would allow everything
        safe = ""
    if path.startswith(EXTERNAL_DISKS + os.sep):
        safe = path
    if not safe:
        raise ImportRefused(WHERE)
    return safe


def _folder(text) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ImportRefused("path required: the full path of the model folder")
    text = text.strip()
    if "\0" in text or len(text) > 1024:
        raise ImportRefused("path is not usable")
    expanded = os.path.expanduser(text)
    if not os.path.isabs(expanded) or ".." in expanded.split(os.sep):
        raise ImportRefused("path must be a full path without '..'")
    # Resolve once, then use only the checked value. It must sit below an allowed root
    # (the root itself is not a model folder), so a path text can never reach system files.
    safe = _allowed(os.path.realpath(expanded))
    # A link in the folder's own name is refused; a link higher up that stays inside is fine.
    plain = os.path.normpath(expanded)
    parent = _allowed(os.path.realpath(os.path.dirname(plain)) + os.sep)
    if os.path.join(parent, os.path.basename(plain)) != safe:
        raise ImportRefused("the folder is a link: give the real folder")
    if not os.path.isdir(safe):
        raise ImportRefused("path is not a folder")
    return safe


def _inside(root: Path, target: Path) -> bool:
    return target == root or root in target.parents


def _files(root: Path, patterns) -> list[Path]:
    real = root.resolve()
    found = []
    for entry in sorted(root.iterdir()):
        if entry.is_symlink() and not _inside(real, entry.resolve()):
            raise ImportRefused(f"{entry.name} is a link that leaves the folder")
        if entry.is_dir():
            if entry.is_symlink():
                raise ImportRefused(f"{entry.name} is a linked folder")
            continue  # sub folders are not part of a model
        if SECRET_NAME.search(entry.name):
            continue
        if entry.is_file() and any(fnmatch.fnmatch(entry.name, p) for p in patterns):
            found.append(entry)
    # Links in sub folders matter too: nothing in the tree may reach outside.
    for folder, folders, names in os.walk(root):
        for name in (*folders, *names):
            item = Path(folder, name)
            if item.is_symlink() and not _inside(real, item.resolve()):
                raise ImportRefused(f"{item.relative_to(root)} is a link that leaves the folder")
    return found


def _name(root: Path) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", root.name).strip("-._")[:NAME_MAX]
    if not name:
        raise ImportRefused("the folder name has no usable letters")
    return name


def import_folder(text, cache_dir: Path, patterns) -> str:
    """Bring the folder into ``cache_dir``; returns its model id (``local/<name>``)."""
    root = Path(_folder(text))
    try:
        files = _files(root, patterns)
    except (OSError, RuntimeError):  # a loop of links, or a file that cannot be read
        raise ImportRefused("the folder cannot be read safely") from None
    names = {f.name for f in files}
    if "config.json" not in names:
        raise ImportRefused("this is not a model folder: config.json is missing")
    if not any(fnmatch.fnmatch(n, "model*.safetensors") for n in names):
        raise ImportRefused("no weights: model*.safetensors files are missing")
    name = _name(root)
    base = os.path.normpath(str(cache_dir))
    entry = os.path.normpath(os.path.join(base, f"models--{REPO_OWNER}--{name}"))
    if not entry.startswith(base + os.sep):
        raise ImportRefused("the model name is not usable")
    if os.path.exists(entry):
        raise ImportRefused(f"{REPO_OWNER}/{name} is already imported")
    cache_dir.mkdir(parents=True, exist_ok=True)
    size = sum(f.stat().st_size for f in files)
    if free_bytes(cache_dir) < size + MARGIN:
        raise ImportRefused("not enough room on the disk for this model")
    revision = hashlib.sha256(f"{name}:{size}:{len(files)}".encode()).hexdigest()[:40]
    work = Path(tempfile.mkdtemp(prefix=".import-", dir=cache_dir))
    try:
        snapshot = work / "snapshots" / revision
        snapshot.mkdir(parents=True)
        (work / "refs").mkdir()
        (work / "blobs").mkdir()
        (work / "refs" / "main").write_text(revision, "utf-8")
        for source in files:
            target = snapshot / source.name
            real = source.resolve()
            try:
                os.link(real, target)
            except OSError:
                shutil.copyfile(real, target)
        work.rename(entry)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return f"{REPO_OWNER}/{name}"
