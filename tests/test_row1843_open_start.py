"""Row 1843, F23: start the server when the app opens, only after the fit check.

Nothing real runs: the worker that would start a server is replaced and records its
arguments, and the memory and port answers are set by each test.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_row1843_port import REPO, call


@pytest.fixture
def opened(app_module, monkeypatch):
    """An app that remembers one model; each test sets what the checks say."""
    started = []
    monkeypatch.setattr(app_module, "worker_server_start", lambda *args: started.append(args))
    monkeypatch.setattr(app_module.threading, "Thread", FakeThread)
    app_module.APP_DIR.mkdir(parents=True, exist_ok=True)
    app_module._last_models_file().write_text(json.dumps({"repos": [REPO], "engine": "optiq"}))
    login = app_module.login_agent
    monkeypatch.setattr(login, "_engine_problem", lambda app, engine, repo: None)
    monkeypatch.setattr(login, "_memory_problem", lambda app, repo: None)
    monkeypatch.setattr(app_module, "_port_refusal", lambda port: None)
    app_module._write_server_prefs({"open_start": True})
    return started


class FakeThread:
    def __init__(self, target=None, args=(), **kwargs):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


def test_it_is_off_until_the_user_switches_it_on(app_module, opened):
    app_module._write_server_prefs({"open_start": False})
    assert app_module.start_when_opened() == "off"
    assert opened == []


def test_a_fresh_install_has_it_off(app_module):
    assert app_module.server_prefs()["open_start"] is False


def test_with_it_on_the_last_model_and_engine_are_started(app_module, opened):
    assert app_module.start_when_opened() is None
    ((repo, background, _ticket, engine, anthropic),) = opened
    assert (repo, engine) == (REPO, "optiq")
    assert background is True and anthropic is True
    assert REPO in app_module.STATE.server_pending


def test_a_model_that_does_not_fit_is_not_started_and_the_page_says_why(
    app_module, opened, monkeypatch
):
    monkeypatch.setattr(
        app_module.login_agent, "_memory_problem", lambda app, repo: "Not enough free memory: 9 GB"
    )
    assert "Not enough free memory" in app_module.start_when_opened()
    assert opened == []
    assert "Not enough free memory" in app_module.STATE.server_down_notice
    assert app_module.STATE.server_pending == []


def test_the_fit_check_runs_before_anything_is_started(app_module, opened, monkeypatch):
    order = []
    login = app_module.login_agent
    monkeypatch.setattr(login, "_memory_problem", lambda app, repo: order.append("fit"))
    app_module.worker_server_start = lambda *args: order.append("start")
    app_module.start_when_opened()
    assert order == ["fit", "start"]


def test_a_busy_port_is_not_started_and_is_said(app_module, opened, monkeypatch):
    monkeypatch.setattr(
        app_module, "_port_refusal", lambda port: f"Another program uses port {port}."
    )
    assert "Another program uses port 8080" in app_module.start_when_opened()
    assert opened == []
    assert "Another program" in app_module.STATE.server_down_notice


def test_nothing_remembered_means_nothing_to_start_and_no_complaint(app_module, opened):
    app_module._last_models_file().unlink()
    assert app_module.start_when_opened() == "no model has been started yet"
    assert opened == [] and app_module.STATE.server_down_notice is None


def test_a_running_server_is_left_alone(app_module, opened, monkeypatch):
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: True)
    app_module.STATE.server_pid = 7
    assert app_module.start_when_opened() == "A server is already running."
    assert opened == []


def test_the_app_asks_once_it_has_looked_for_a_kept_server():
    text = (Path(__file__).resolve().parent.parent / "app.py").read_text("utf-8")
    source = text.split("def main() -> None:", 1)[1]
    assert source.index("restore_server_state()") < source.index("start_when_opened()")


def test_the_choice_is_saved_and_must_be_true_or_false(app_module, base_url):
    assert call(base_url, "/api/server/config", {"open_start": True})[1]["open_start"] is True
    assert app_module.server_prefs()["open_start"] is True
    assert call(base_url, "/api/server/config", {"open_start": "yes"})[0] == 400
    assert call(base_url, "/api/server/config", {})[0] == 400
    assert call(base_url, "/api/server/config", {"open_start": False})[1]["open_start"] is False
