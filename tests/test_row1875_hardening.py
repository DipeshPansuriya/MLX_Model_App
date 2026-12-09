"""Row 1875: low-severity hardening from the security review (findings 4 to 8)."""

from __future__ import annotations

import json
import re
import socket
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


class _Info:
    """What the Hub says about a repo: a revision and its files."""

    def __init__(self, sha):
        self.sha = sha
        self.siblings = [types.SimpleNamespace(rfilename=n) for n in ("a.json", "b.safetensors")]


def _download(app_module, monkeypatch, sha):
    """Run a download against a fake Hub; return what each file was asked with."""
    asked = []
    hub = types.ModuleType("huggingface_hub")
    hub.hf_hub_download = lambda **kw: asked.append(kw)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setattr(app_module, "_download_info", lambda repo: (_Info(sha), None))
    app_module.worker_download("org/model")
    return asked


# Finding 4 ------------------------------------------------------------------ #
def test_every_file_is_fetched_at_the_revision_that_was_listed(app_module, monkeypatch):
    asked = _download(app_module, monkeypatch, "a" * 40)
    assert [kw["filename"] for kw in asked] == ["a.json", "b.safetensors"]
    assert {kw["revision"] for kw in asked} == {"a" * 40}


def test_a_hub_that_names_no_revision_still_downloads_unpinned(app_module, monkeypatch):
    asked = _download(app_module, monkeypatch, None)
    assert len(asked) == 2
    assert {kw["revision"] for kw in asked} == {None}  # the library's own default


# Finding 6 ------------------------------------------------------------------ #
def test_the_request_handler_has_an_idle_timeout(app_module):
    assert 0 < app_module.Handler.timeout <= 60


def test_an_idle_connection_is_dropped(app_module, server, monkeypatch):
    monkeypatch.setattr(app_module.Handler, "timeout", 0.3)
    with socket.create_connection(server.server_address, timeout=5) as sock:
        assert sock.recv(1) == b""  # the server closed it; it did not wait forever


# Finding 7 ------------------------------------------------------------------ #
@pytest.mark.parametrize("url", ["file:///etc/hosts", "http://x.test/latest.json", "ftp://x/y"])
def test_only_an_https_update_channel_is_fetched(app_module, monkeypatch, url):
    monkeypatch.setattr(app_module, "APP_UPDATE_URL", url)

    def refused(*args, **kwargs):
        pytest.fail("the update channel was opened")

    monkeypatch.setattr(app_module.urllib.request, "urlopen", refused)
    assert app_module.latest_app_version() is None


# Finding 5 ------------------------------------------------------------------ #
@pytest.fixture
def logged(app_module, monkeypatch):
    """Everything sent to ``log_app``: (level, message, fields)."""
    seen = []
    monkeypatch.setattr(
        app_module,
        "log_app",
        lambda level, message, **fields: seen.append((level, message, fields)),
    )
    return seen


def _boom(*args, **kwargs):
    raise RuntimeError("secret detail must not be logged")


def _only_the_type(seen):
    """A logged failure names the exception type, never its text."""
    assert seen, "nothing was logged"
    assert all("secret detail" not in json.dumps(fields) for _, _, fields in seen)
    assert any(fields.get("error") == "RuntimeError" for _, _, fields in seen)


def test_an_unknown_package_is_none_without_noise(app_module, logged):
    assert app_module.pkg_version("no-such-package-1875") is None
    assert logged == []  # absent is the normal answer, not a fault


def test_a_broken_version_lookup_is_logged(app_module, logged, monkeypatch):
    import importlib.metadata

    monkeypatch.setattr(importlib.metadata, "version", _boom)
    assert app_module.pkg_version("mlx") is None
    _only_the_type(logged)


def test_a_failed_pypi_lookup_is_logged(app_module, logged, monkeypatch):
    monkeypatch.setattr(app_module.urllib.request, "urlopen", _boom)
    assert app_module.latest_pypi_version("mlx") is None
    _only_the_type(logged)


def test_a_failed_update_manifest_is_logged(app_module, logged, monkeypatch):
    monkeypatch.setattr(app_module, "APP_UPDATE_URL", "https://x.test/latest.json")
    monkeypatch.setattr(app_module.urllib.request, "urlopen", _boom)
    assert app_module.latest_app_version() is None
    _only_the_type(logged)


def test_a_failed_instance_check_is_logged(app_module, logged, monkeypatch):
    monkeypatch.setattr(app_module.urllib.request, "urlopen", _boom)
    assert app_module.instance_is_running() is False
    assert app_module.request_focus_from_running_instance() is False
    _only_the_type(logged)
    assert len(logged) == 2


def test_an_unreadable_model_config_is_logged(app_module, logged, monkeypatch):
    monkeypatch.setattr(app_module.model_info, "read_config", _boom)
    assert app_module._model_config("org/model") == {}
    _only_the_type(logged)


def test_a_damaged_saved_start_is_logged_and_defaults_stay(app_module, logged, monkeypatch):
    monkeypatch.setattr(app_module, "_read_small", _boom)
    assert app_module._last_engine() == app_module.engines.OPTIQ.id
    assert app_module._last_anthropic() is True
    assert app_module._saved_backgrounds() == {}
    assert app_module._last_models() == []
    assert len(logged) == 4
    _only_the_type(logged)


def test_a_failed_speed_lookup_is_logged(app_module, logged, monkeypatch):
    import feature_routes

    monkeypatch.setattr(app_module, "_loadtest_file", _boom)
    assert feature_routes._saved_runs(app_module, "org/model", "mlx") == []
    _only_the_type(logged)


def test_a_failed_memory_probe_is_reported_and_logged(capsys):
    import mlx_loadtest as lt

    job = {"sizes": [1], "timeout_seconds": 5}
    runner = lt.Runner(job, print, spawn=None, probe=_boom, clock=None, count_tokens=None)
    assert runner.run() == ("failed", "memory could not be read")
    assert "RuntimeError" in capsys.readouterr().err


def test_a_damaged_login_item_is_unreadable_and_logged(tmp_path, monkeypatch, capsys):
    import login_agent

    damaged = tmp_path / "x.plist"
    damaged.write_bytes(b"not a plist")
    monkeypatch.setattr(login_agent, "plist_path", lambda: damaged)
    assert login_agent._login_item(Path("/Applications/MLX Studio.app")) == "unreadable"
    assert "login item" in capsys.readouterr().err


# Finding 8 ------------------------------------------------------------------ #
CHECKOUT = re.compile(r"uses: actions/checkout@\S+.*\n((?:[ ]{8,}\S.*\n)*)")


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_checkout_does_not_keep_the_token(workflow):
    text = workflow.read_text(encoding="utf-8")
    blocks = CHECKOUT.findall(text)
    assert blocks, workflow.name
    for block in blocks:
        assert "persist-credentials: false" in block, workflow.name


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_the_base_branch_name_reaches_the_shell_only_through_env(workflow):
    ref = "github.event.pull_request.base.ref"
    for line in workflow.read_text(encoding="utf-8").splitlines():
        if ref in line:
            assert re.fullmatch(r"\s+[A-Z_]+: \$\{\{ " + re.escape(ref) + r" \}\}", line), line


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_the_ci_tools_are_pinned(workflow):
    text = workflow.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "pip install" in line and "-c requirements.txt" not in line:
            for tool in ("ruff", "pytest", "pip-audit"):
                if re.search(rf"(?<![\w-]){tool}(?![\w=.-])", line):
                    pytest.fail(f"{workflow.name}: {tool} is not pinned: {line.strip()}")
