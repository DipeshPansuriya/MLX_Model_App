"""Row 1842 (L1) F54, F55: open the app at login, load the last model at start."""

from __future__ import annotations

import plistlib
import types
from pathlib import Path

import pytest

import engine_runtime
import settings_routes as routes

GB = 1024**3


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


@pytest.fixture
def bundle(tmp_path):
    resources = tmp_path / "Apps" / "MLX Studio.app" / "Contents" / "Resources"
    launcher = resources.parent / "MacOS" / "MLXStudio"
    launcher.parent.mkdir(parents=True)
    resources.mkdir(parents=True)
    launcher.write_text("#!/bin/sh\n")
    launcher.chmod(0o755)
    return resources


def make_app(**extra):
    asked = []

    def run_cmd(cmd, timeout=None):
        asked.append(cmd)
        return True, ""

    return types.SimpleNamespace(
        engine_runtime=engine_runtime,
        run_cmd=run_cmd,
        asked=asked,
        __file__="/src/app.py",
        **extra,
    )


def item(home):
    return home / "Library" / "LaunchAgents" / f"{routes.OPEN_LABEL}.plist"


# --- F54 -------------------------------------------------------------------


def test_it_is_off_until_the_user_switches_it_on(home, bundle):
    status = routes.login_open_status(make_app(), bundle)
    assert status["enabled"] is False and status["available"] is True
    assert not item(home).exists()


def test_switching_on_writes_one_item_that_only_opens_the_app(home, bundle):
    app = make_app()
    status = routes.set_login_open(app, True, bundle)
    assert status["enabled"] is True and status["problem"] is None
    plist = plistlib.loads(item(home).read_bytes())
    launcher = str(bundle.parent / "MacOS" / "MLXStudio")
    assert plist["ProgramArguments"] == [launcher]  # no flag: the window opens
    assert plist["Label"] == routes.OPEN_LABEL
    assert plist["RunAtLoad"] is True and plist["KeepAlive"] is False
    assert (item(home).stat().st_mode & 0o777) == 0o644


def test_it_has_its_own_label_so_the_start_at_login_server_is_not_touched(home, bundle):
    import login_agent

    assert routes.OPEN_LABEL != login_agent.LABEL
    routes.set_login_open(make_app(), True, bundle)
    assert item(home).name != login_agent.plist_path().name


def test_switching_off_removes_the_item_and_stops_the_job(home, bundle):
    app = make_app()
    routes.set_login_open(app, True, bundle)
    status = routes.set_login_open(app, False, bundle)
    assert status["enabled"] is False and not item(home).exists()
    assert any(
        c[:2] == ["/bin/launchctl", "bootout"] and c[2].endswith(routes.OPEN_LABEL)
        for c in app.asked
    )


def test_switching_off_when_it_is_already_off_is_fine(home, bundle):
    assert routes.set_login_open(make_app(), False, bundle)["enabled"] is False


def test_a_source_run_cannot_switch_it_on_and_says_why(home, tmp_path):
    status = routes.login_open_status(make_app(), tmp_path)
    assert status["available"] is False and "installed" in status["unavailable_reason"]
    with pytest.raises(engine_runtime.Refused):
        routes.set_login_open(make_app(), True, tmp_path)
    assert not item(home).exists()


def test_an_item_that_points_elsewhere_is_reported(home, bundle):
    routes.set_login_open(make_app(), True, bundle)
    other = plistlib.dumps({"Label": routes.OPEN_LABEL, "ProgramArguments": ["/elsewhere"]})
    item(home).write_bytes(other)
    status = routes.login_open_status(make_app(), bundle)
    assert status["enabled"] is True and "not right" in status["problem"]


def test_the_post_route_wants_a_true_or_false(home, bundle):
    code, answer = routes.handle_post(make_app(), "/api/login-open", {"enabled": "yes"})
    assert code == 400 and "true or false" in answer["error"]
    code, answer = routes.handle_post(make_app(), "/api/login-open", {})
    assert code == 400


# --- F55 -------------------------------------------------------------------


@pytest.fixture
def preload_app(monkeypatch):
    import login_agent

    def make(
        *,
        setting="on",
        running=False,
        repos=("org/model",),
        engine="optiq",
        memory=None,
        engine_problem=None,
        port=None,
    ):
        monkeypatch.setattr(login_agent, "_engine_problem", lambda a, e, r: engine_problem)
        monkeypatch.setattr(login_agent, "_memory_problem", lambda a, r: memory)
        routes.PRELOAD.clear()
        return types.SimpleNamespace(
            ui_settings=lambda: {"preload_last": setting},
            _last_models=lambda: list(repos),
            _last_engine=lambda: engine,
            _last_anthropic=lambda: True,
            engines=types.SimpleNamespace(
                get=lambda ident: types.SimpleNamespace(id=ident, port=8123)
            ),
            STATE=types.SimpleNamespace(
                server_pending=[], server_proc=None, server_pid=1 if running else None
            ),
            _pid_alive=bool,
            engine_runtime=types.SimpleNamespace(port_problem=lambda number: port),
        )

    return make


def test_it_starts_the_last_model_when_on_and_everything_fits(preload_app):
    assert routes.preload_last(preload_app()) == (
        200,
        {"start": True, "repo": "org/model", "engine": "optiq", "anthropic": True},
    )


def test_it_is_off_by_default_and_says_nothing(preload_app):
    code, answer = routes.preload_last(preload_app(setting="off"))
    assert (code, answer) == (200, {"start": False})


def test_it_asks_only_once_per_run_even_when_the_switch_is_turned_on_later(preload_app):
    app = preload_app(setting="off")
    routes.preload_last(app)
    app.ui_settings = lambda: {"preload_last": "on"}
    assert routes.preload_last(app)[1] == {"start": False}


def test_a_running_server_is_left_alone_silently(preload_app):
    assert routes.preload_last(preload_app(running=True))[1] == {"start": False}


def test_no_last_model_starts_nothing_and_says_so(preload_app):
    answer = routes.preload_last(preload_app(repos=()))[1]
    assert answer["start"] is False and "No model" in answer["reason"]


@pytest.mark.parametrize("kind", ["engine_problem", "memory", "port"])
def test_a_failed_fit_check_starts_nothing_and_gives_the_reason(preload_app, kind):
    answer = routes.preload_last(preload_app(**{kind: f"{kind} says no"}))[1]
    assert answer == {"start": False, "reason": f"{kind} says no"}


def test_the_route_is_listed():
    assert "/api/preload/last" in routes.POST_ROUTES
    assert {"/api/login-open"} <= set(routes.GET_ROUTES) & set(routes.POST_ROUTES)


# --- wired into the app ------------------------------------------------------


def _call(server, app_module, path, body=None, token=True):
    import json
    import urllib.error
    import urllib.request

    headers = {"Content-Type": "application/json"}
    if token:
        headers[app_module.TOKEN_HEADER] = app_module.API_TOKEN
    data = None if body is None else json.dumps(body).encode()
    url = f"http://127.0.0.1:{server.server_address[1]}{path}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers)) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


@pytest.mark.parametrize("path", ["/api/login-open", "/api/preload/last"])
def test_the_routes_need_the_token(server, app_module, path):
    assert _call(server, app_module, path, token=False)[0] == 403
    assert _call(server, app_module, path, {}, token=False)[0] == 403


def test_a_source_run_reports_that_it_cannot_open_at_login(server, app_module):
    code, answer = _call(server, app_module, "/api/login-open")
    assert code == 200 and answer["available"] is False and answer["enabled"] is False
    assert _call(server, app_module, "/api/login-open", {"enabled": True})[0] == 409


def test_preload_is_silent_when_the_setting_is_off(server, app_module):
    routes.PRELOAD.clear()
    assert _call(server, app_module, "/api/preload/last", {}) == (200, {"start": False})
