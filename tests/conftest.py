"""Shared fixtures for the MLX Studio test suite.

``app.py`` resolves ``~/.mlx_studio`` and ``~/.cache/huggingface`` at import
time, so every test gets a throwaway ``HOME`` and a freshly imported module.
That keeps the developer's real logs and model cache untouched and gives each
test a clean ``STATE``.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
import threading
import urllib.request
import uuid
from pathlib import Path

import portguard
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # app.py imports its sibling modules
portguard.install()


def pytest_sessionfinish(session, exitstatus):
    problems = [*portguard.VIOLATIONS, *portguard.kill_leftovers()]
    if problems:
        print("\nThe run used a reserved port or left a process behind:")
        print("\n".join(problems))
        session.exitstatus = 1


@pytest.fixture(autouse=True)
def reserved_ports():
    """The test that touches the app's port or 8080 is the one that fails."""
    before = len(portguard.VIOLATIONS)
    yield
    assert portguard.VIOLATIONS[before:] == []


@pytest.fixture(autouse=True)
def fresh_listener_cache():
    """The listeners() cache is per port and TTL'd; clear it so one test's mock
    answer is never read by the next test on the same port."""
    import engine_runtime

    engine_runtime.clear_listener_cache()
    yield
    engine_runtime.clear_listener_cache()


@pytest.fixture(autouse=True)
def fresh_request_log():
    """app.py is imported anew per test, request_log is not: empty it."""
    import request_log

    request_log.request_clear()
    yield
    request_log.request_clear()


def _nobody_on_the_server_port(runtime, monkeypatch):
    """A start checks port 8080: tests see it free and never look at the real one."""
    for name, free in (("listeners", set()), ("answers", False)):
        real = getattr(runtime, name)

        def fake(port, *args, _real=real, _free=free, **kwargs):
            return type(_free)(_free) if port == 8080 else _real(port, *args, **kwargs)

        monkeypatch.setattr(runtime, name, fake)


@pytest.fixture
def app_module(tmp_path, monkeypatch):
    """Import app.py with HOME pointed at a temporary directory."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("MLX_STUDIO_UPDATE_URL", raising=False)
    # The model cache must never resolve into the developer's real home.
    for name in ("HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    cache = home / ".cache" / "huggingface" / "hub"
    with contextlib.suppress(ImportError):
        from huggingface_hub import constants

        monkeypatch.setattr(constants, "HF_HUB_CACHE", str(cache))

    name = f"mlxapp_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(name, ROOT / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        assert cache == module.CACHE_DIR
        _nobody_on_the_server_port(module.engine_runtime, monkeypatch)
        yield module
    finally:
        portguard.shut_down(module)
        sys.modules.pop(name, None)


@pytest.fixture
def server(app_module):
    """Run the real request handler on an ephemeral loopback port."""
    httpd = app_module.LocalServer(("127.0.0.1", 0), app_module.Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def base_url(server, app_module, monkeypatch):
    """Server address; urllib requests to it carry the launch token like the UI does."""
    host, port = server.server_address[:2]
    original = urllib.request.Request

    def with_token(url, *args, **kwargs):
        request = original(url, *args, **kwargs)
        request.add_header("X-MLX-Token", app_module.API_TOKEN)
        return request

    monkeypatch.setattr(urllib.request, "Request", with_token)
    return f"http://{host}:{port}"
