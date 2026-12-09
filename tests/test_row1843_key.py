"""Row 1843, F20 and F21: the server key can be generated or typed, and is never shown.

The key is stored in a private file, used for the next OptiQ start, and answered only
to Copy key. It is never in a state poll, a reply, a log or an error message.
"""

from __future__ import annotations

import json
import stat

import pytest
from test_row1843_port import REPO, call

OWN = "sk-optiq-" + "A1b2C3d4" * 5  # 40 characters after the prefix: a valid shape


def everything_logged(app_module) -> str:
    return "".join(
        path.read_text(errors="replace")
        for path in app_module.LOG_DIR.rglob("*")
        if path.is_file()
    )


@pytest.fixture
def free_port(app_module, monkeypatch):
    monkeypatch.setattr(app_module.engine_runtime, "listeners", lambda port, **kw: set())
    monkeypatch.setattr(app_module.engine_runtime, "answers", lambda port: False)


def test_generate_makes_a_private_key_and_does_not_say_it(app_module, base_url):
    code, answer = call(base_url, "/api/server/key/generate", {})
    assert (code, answer["mode"]) == (200, "own")
    path = app_module._own_key_file()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    key = path.read_text()
    assert app_module.engines.optiq_engine.KEY_SHAPE.fullmatch(key)
    assert key not in json.dumps(answer)
    assert key not in json.dumps(app_module.STATE.snapshot())
    assert key not in everything_logged(app_module)
    assert app_module.STATE.snapshot()["server"]["key_mode"] == "own"


def test_a_typed_key_is_kept_and_never_echoed(app_module, base_url):
    code, answer = call(base_url, "/api/server/key/set", {"key": OWN})
    assert (code, answer["mode"]) == (200, "own")
    assert app_module._own_key() == OWN
    assert OWN not in json.dumps(answer)
    assert OWN not in json.dumps(app_module.STATE.snapshot())
    assert OWN not in everything_logged(app_module)


@pytest.mark.parametrize(
    "bad",
    [
        "sk-optiq-short",
        "sk-other-" + "x" * 40,
        "sk-optiq-" + "x" * 200,
        OWN + "\n",
        " " + OWN,
        "sk-optiq-" + "é" * 40,
        "",
        None,
        12345,
        ["x"],
    ],
)
def test_a_key_of_the_wrong_shape_is_refused_without_repeating_it(app_module, base_url, bad):
    code, answer = call(base_url, "/api/server/key/set", {"key": bad})
    assert code == 400
    assert "sk-optiq-" in answer["error"]  # the rule is told
    if isinstance(bad, str) and bad.strip():
        assert bad.strip() not in answer["error"]
    assert not app_module._own_key_file().exists()
    assert (bad or "<none>") not in everything_logged(app_module) if isinstance(bad, str) else True


def test_clear_goes_back_to_a_new_key_at_every_start(app_module, base_url):
    call(base_url, "/api/server/key/generate", {})
    code, answer = call(base_url, "/api/server/key/clear", {})
    assert (code, answer["mode"]) == (200, "new")
    assert not app_module._own_key_file().exists()
    assert call(base_url, "/api/server/key/clear", {})[0] == 200  # nothing to clear is fine
    assert app_module.STATE.snapshot()["server"]["key_mode"] == "new"


def test_a_key_file_open_to_others_is_not_used(app_module, base_url):
    call(base_url, "/api/server/key/set", {"key": OWN})
    app_module._own_key_file().chmod(0o644)
    assert app_module._own_key() is None
    assert app_module.STATE.snapshot()["server"]["key_mode"] == "new"


def test_copy_key_answers_the_own_key_while_stopped(app_module, base_url):
    assert call(base_url, "/api/server/key", {})[0] == 409
    call(base_url, "/api/server/key/set", {"key": OWN})
    assert call(base_url, "/api/server/key", {}) == (200, {"key": OWN})


def test_the_next_optiq_start_uses_the_own_key(app_module, free_port, monkeypatch):
    app_module._write_private(app_module._own_key_file(), OWN)
    app_module._own_key_file().chmod(0o600)
    seen = {}
    engine = app_module.engines.OPTIQ
    monkeypatch.setattr(app_module, "_engine_refusal", lambda *a, **k: None)
    monkeypatch.setattr(app_module, "_snapshot_dir", lambda repo: app_module.APP_DIR)
    monkeypatch.setattr(engine, "program", lambda app_dir: "/p/python", raising=False)

    def spawn(cmd, env, repos, background, previous=None, cwd=None):
        seen["env"], seen["cmd"] = env, cmd
        seen["own"] = app_module.STATE.server_key_own
        return None

    monkeypatch.setattr(app_module, "_spawn_server", spawn)
    app_module._launch_direct(engine, REPO, False, None, True)
    assert seen["env"][engine.key_env] == OWN
    assert OWN not in " ".join(seen["cmd"])  # never on the command line
    assert seen["own"] is True


def test_without_an_own_key_every_start_makes_a_new_one(app_module, free_port, monkeypatch):
    seen = []
    engine = app_module.engines.OPTIQ
    monkeypatch.setattr(app_module, "_engine_refusal", lambda *a, **k: None)
    monkeypatch.setattr(app_module, "_snapshot_dir", lambda repo: app_module.APP_DIR)
    monkeypatch.setattr(engine, "program", lambda app_dir: "/p/python", raising=False)
    monkeypatch.setattr(
        app_module, "_spawn_server", lambda cmd, env, *a, **k: seen.append(env[engine.key_env])
    )
    app_module._launch_direct(engine, REPO, False, None, True)
    app_module._launch_direct(engine, REPO, False, None, True)
    assert len(set(seen)) == 2 and all(k.startswith("sk-optiq-") for k in seen)


def test_a_changed_key_waits_for_apply_changes(app_module, base_url, monkeypatch):
    engine = app_module.engines.OPTIQ
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: pid == 4_000_000)
    app_module.STATE.server_pid = 4_000_000
    app_module.STATE.server_engine = engine.id
    app_module.engine_runtime.write_key(app_module._key_file(), engine.new_key())
    assert app_module.STATE.snapshot()["server"]["key_pending"] is False
    call(base_url, "/api/server/key/set", {"key": OWN})
    assert app_module.STATE.snapshot()["server"]["key_pending"] is True
    app_module.engine_runtime.write_key(app_module._key_file(), OWN)
    assert app_module.STATE.snapshot()["server"]["key_pending"] is False
