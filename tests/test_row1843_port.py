"""Row 1843, F18: the API server's port is a saved choice, checked before it is saved.

Nothing real runs: the port checks are replaced, ``ps`` answers from a table, and no
process is started. The default stays 8080, which the test run must never touch.
"""

from __future__ import annotations

import json
import stat
import urllib.error
import urllib.request

import portguard
import pytest

REPO = "mlx-community/Tiny-Model-4bit"
CHOSEN = 9091


def call(base, path, body=None):
    """``(status, answer)`` for a GET, or for a POST of ``body``."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data=data)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


@pytest.fixture
def free_port(app_module, monkeypatch):
    """Every port is free, and nothing holds it."""
    monkeypatch.setattr(app_module.engine_runtime, "listeners", lambda port, **kw: set())
    monkeypatch.setattr(app_module.engine_runtime, "answers", lambda port: False)


def test_the_default_port_is_8080_and_the_state_says_so(app_module):
    assert app_module._wanted_port() == 8080
    assert app_module._server_port() == 8080
    server = app_module.STATE.snapshot()["server"]
    assert (server["port"], server["wanted_port"]) == (8080, 8080)
    assert server["endpoint"] == "http://127.0.0.1:8080/v1"


def test_a_free_port_is_saved_privately_and_becomes_the_endpoint(app_module, base_url, free_port):
    code, answer = call(base_url, "/api/server/config", {"port": CHOSEN})
    assert (code, answer["port"]) == (200, CHOSEN)
    saved = app_module._server_prefs_file()
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    assert app_module._wanted_port() == CHOSEN
    server = app_module.STATE.snapshot()["server"]
    assert server["endpoint"] == f"http://127.0.0.1:{CHOSEN}/v1"
    assert call(base_url, "/api/server/config")[1]["port"] == CHOSEN


def test_a_busy_port_is_refused_and_nothing_is_saved(app_module, base_url, monkeypatch):
    runtime = app_module.engine_runtime
    monkeypatch.setattr(runtime, "listeners", lambda port, **kw: {4242})
    code, answer = call(base_url, "/api/server/config", {"port": CHOSEN})
    assert code == 409 and "Another program uses port 9091" in answer["error"]
    assert app_module._wanted_port() == 8080
    assert not app_module._server_prefs_file().exists()


def test_an_unknown_owner_is_refused_too(app_module, base_url, monkeypatch):
    monkeypatch.setattr(app_module.engine_runtime, "listeners", lambda port, **kw: None)
    code, answer = call(base_url, "/api/server/config", {"port": CHOSEN})
    assert code == 409 and "cannot be checked" in answer["error"]
    assert not app_module._server_prefs_file().exists()


@pytest.mark.parametrize(
    "bad", [80, 1023, 65536, -1, "9091", 9091.5, True, None, portguard.APP_PORT]
)
def test_a_port_that_cannot_be_used_is_refused(app_module, base_url, free_port, bad):
    code, answer = call(base_url, "/api/server/config", {"port": bad})
    assert code == 400 and "port" in answer["error"].lower()
    assert not app_module._server_prefs_file().exists()


def test_a_broken_file_reads_as_the_default(app_module):
    path = app_module._server_prefs_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    for text in (
        "not json",
        '{"port": 80}',
        '{"port": "9091"}',
        "[1]",
        f'{{"port": {portguard.APP_PORT}}}',
    ):
        path.write_text(text)
        assert app_module._wanted_port() == 8080, text


def test_the_server_is_started_on_the_saved_port(app_module, free_port, monkeypatch):
    app_module._write_server_prefs({"port": CHOSEN})
    seen = {}

    def spawn(cmd, env, repos, background, previous=None, cwd=None):
        seen["cmd"], seen["port"] = cmd, app_module.STATE.server_port

    monkeypatch.setattr(app_module, "_spawn_server", spawn)
    app_module._launch_server(REPO, False)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--port") + 1] == str(CHOSEN)
    assert seen["port"] == CHOSEN


def test_a_direct_engine_is_started_on_the_saved_port(app_module, free_port, monkeypatch):
    app_module._write_server_prefs({"port": CHOSEN})
    engine = app_module.engines.OPTIQ
    asked = {}

    def command(program, model, port, **options):
        asked["port"] = port
        raise app_module.engine_runtime.Refused("stop here")

    monkeypatch.setattr(app_module, "_engine_refusal", lambda *a, **k: None)
    monkeypatch.setattr(app_module, "_snapshot_dir", lambda repo: app_module.APP_DIR)
    monkeypatch.setattr(engine, "command", command, raising=False)
    monkeypatch.setattr(engine, "program", lambda app_dir: "/p/python", raising=False)
    with pytest.raises(app_module.engine_runtime.Refused):
        app_module._launch_direct(engine, REPO, False, None, True)
    assert asked["port"] == CHOSEN


def test_the_start_check_looks_at_the_saved_port(app_module, monkeypatch):
    app_module._write_server_prefs({"port": CHOSEN})
    asked = []
    monkeypatch.setattr(app_module, "_port_refusal", asked.append)
    app_module._engine_refusal("mlx", [REPO])
    assert asked == [CHOSEN]


def test_a_running_server_keeps_its_port_until_it_is_restarted(
    app_module, base_url, free_port, monkeypatch
):
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: pid == 4_000_000)
    app_module.STATE.server_pid = 4_000_000
    app_module.STATE.server_port = 8080
    call(base_url, "/api/server/config", {"port": CHOSEN})
    assert app_module._server_port() == 8080
    assert app_module._wanted_port() == CHOSEN


def test_the_identity_check_reads_the_port_it_was_started_with(app_module, monkeypatch):
    command = f"/py -m mlx_lm server --model {REPO} --host 127.0.0.1 --port {CHOSEN} --x"
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(app_module, "_ps_field", lambda pid, field: command)
    assert app_module._is_our_server(7, REPO, None, CHOSEN) is True
    assert app_module._is_our_server(7, REPO, None, 8080) is False
    app_module.STATE.server_port = CHOSEN
    assert app_module._still_our_server(7, REPO) is True
    app_module.STATE.server_port = 8080
    assert app_module._still_our_server(7, REPO) is False


def test_a_kept_server_is_adopted_with_its_own_port(app_module, monkeypatch):
    command = f"/py -m mlx_lm server --model {REPO} --host 127.0.0.1 --port {CHOSEN} --x"
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(app_module, "_ps_field", lambda pid, field: command)
    monkeypatch.setattr(
        app_module.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda s: None})()
    )
    app_module.APP_DIR.mkdir(parents=True, exist_ok=True)
    app_module._server_pidfile().write_text(
        json.dumps({"pid": 7, "repo": REPO, "background": True, "port": CHOSEN})
    )
    app_module.restore_server_state()
    assert app_module.STATE.server_pid == 7
    assert app_module.STATE.server_port == CHOSEN
    assert app_module._server_port() == CHOSEN
