"""Row 1943: the app page moved off a port other tools commonly use.

Nothing here binds a port: the single-instance check is shown a stand-in answer, and the
files are only read.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import portguard
import pytest

import mlx_loadtest
import optiq_engine

ROOT = Path(__file__).resolve().parent.parent
NEW_PORT = 28417
OLD_PORT = 8700 + 65  # built from parts: this file must not hold the old number as text
SKIPPED_DIRS = {
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "dist",
    "node_modules",
    "release",
    "screenshots",
}
TEXT_SUFFIXES = {".md", ".py", ".js", ".html", ".css", ".sh", ".command", ".c", ".txt", ".json"}
# Old entries describe the release they were written for: the history stays as written.
HISTORY = {"CHANGELOG.md"}


def _text_files():
    for folder, names, files in os.walk(ROOT):
        names[:] = [name for name in names if name not in SKIPPED_DIRS]
        for file in files:
            path = Path(folder) / file
            if path.suffix in TEXT_SUFFIXES and path.relative_to(ROOT).as_posix() not in HISTORY:
                yield path


def test_the_app_port_is_the_new_one_and_outside_the_busy_ranges(app_module):
    assert app_module.PORT == NEW_PORT
    assert app_module.PORT not in (OLD_PORT, app_module.SERVER_PORT)
    assert 1024 <= app_module.PORT < 32768  # below the Linux and macOS ephemeral ranges


def test_every_list_of_reserved_ports_agrees_with_the_app_port(app_module):
    assert optiq_engine.RESERVED_PORTS == (app_module.PORT,)
    assert mlx_loadtest.RESERVED_PORTS == (app_module.PORT, app_module.SERVER_PORT)
    assert portguard.APP_PORT == app_module.PORT
    assert {app_module.PORT, app_module.SERVER_PORT} == portguard.RESERVED_PORTS


def test_the_api_server_may_not_take_the_app_port_but_may_take_the_old_one(app_module):
    assert str(app_module.PORT) in app_module._port_value_problem(app_module.PORT)
    assert app_module._port_value_problem(OLD_PORT) is None


def test_the_engine_refuses_the_app_port(app_module):
    with pytest.raises(optiq_engine.Refused, match=str(app_module.PORT)):
        optiq_engine.command("/p", "/m", app_module.PORT, settings={}, performance={}, origins="x")


class _Answer(io.BytesIO):
    """What ``urlopen`` hands back: a body that is also a context manager."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def asked(app_module, monkeypatch):
    """The URLs the single-instance check asked, and the body each one is answered with."""
    urls: list[str] = []
    body: dict = {}

    def urlopen(target, timeout=None):
        urls.append(getattr(target, "full_url", target))
        return _Answer(json.dumps(body["answer"]).encode())

    monkeypatch.setattr(app_module.urllib.request, "urlopen", urlopen)
    return urls, body


def test_the_single_instance_check_asks_only_the_app_port(app_module, asked):
    urls, body = asked
    body["answer"] = {"ok": True, "app": app_module.APP_VERSION}
    assert app_module.instance_is_running() is True
    assert app_module.request_focus_from_running_instance() is True
    assert urls == [
        f"http://127.0.0.1:{NEW_PORT}/api/ping",
        f"http://127.0.0.1:{NEW_PORT}/api/focus",
    ]


def test_a_stranger_that_answers_ok_on_the_port_is_not_taken_for_the_app(app_module, asked):
    _, body = asked
    body["answer"] = {"ok": True}  # no app version: not MLX Studio
    assert app_module.instance_is_running() is False
    body["answer"] = {"ok": True, "app": ""}
    assert app_module.instance_is_running() is False
    body["answer"] = ["ok"]
    assert app_module.instance_is_running() is False


def test_no_file_still_names_the_old_port():
    stale = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in _text_files()
        for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1)
        if str(OLD_PORT) in line
    ]
    assert stale == []


def test_the_docs_and_the_build_check_name_the_new_port():
    readme = (ROOT / "README.md").read_text()
    runbook = (ROOT / "docs" / "RUNBOOK.md").read_text()
    build = (ROOT / "packaging" / "build_app.sh").read_text()
    assert f"**Port {NEW_PORT} busy**" in readme
    assert f"### 4.2 Port {NEW_PORT} is in use" in runbook
    assert f"lsof -nP -iTCP:{NEW_PORT} -sTCP:LISTEN" in runbook
    assert f"curl -s http://127.0.0.1:{NEW_PORT}/api/ping" in build
    assert f"127.0.0.1:{NEW_PORT}" in (ROOT / "SECURITY.md").read_text()


def test_the_changelog_says_why_the_port_moved_under_2_0_14():
    text = (ROOT / "CHANGELOG.md").read_text()
    # Find the 2.0.14 section (skip Unreleased if present)
    parts = text.split("\n## [")
    section = None
    for part in parts[1:]:
        if part.startswith("2.0.14]"):
            section = part
            break
    assert section is not None, "CHANGELOG must have a 2.0.14 section"
    assert f"from port {OLD_PORT} to {NEW_PORT}" in section
