"""Row 1843, F05: how many programs are connected to the running server."""

from __future__ import annotations

import subprocess

LISTING = (
    "p4242\nf5\nn127.0.0.1:8080->127.0.0.1:50001\nf6\nn127.0.0.1:8080->127.0.0.1:50002\n"
    "f7\nn[::1]:8080->[::1]:50003\n"
)


def fake(stdout="", code=0, seen=None):
    def run(cmd, **kwargs):
        if seen is not None:
            seen.append(cmd)
        return subprocess.CompletedProcess(cmd, code, stdout, "")

    return run


def test_open_connections_of_the_servers_own_process_are_counted(app_module):
    seen = []
    assert app_module._count_connections(4242, run=fake(LISTING, seen=seen)) == 3
    cmd = seen[0]
    assert "-p" in cmd and "4242" in cmd and "-sTCP:ESTABLISHED" in cmd


def test_no_connection_is_zero_and_a_failed_look_is_unknown(app_module):
    assert app_module._count_connections(4242, run=fake("", code=1)) == 0
    assert app_module._count_connections(4242, run=fake("", code=2)) is None

    def broken(cmd, **kwargs):
        raise OSError("no lsof")

    assert app_module._count_connections(4242, run=broken) is None


def test_the_state_asks_only_for_a_ready_server_and_not_every_poll(app_module, monkeypatch):
    asked = []
    monkeypatch.setattr(
        app_module, "_count_connections", lambda pid, run=None: asked.append(pid) or 2
    )
    monkeypatch.setattr(app_module, "_pid_alive", lambda pid: pid == 4242)
    assert app_module.STATE.snapshot()["server"]["connections"] is None  # nothing runs
    app_module.STATE.server_pid = 4242
    app_module.STATE.server_verdict = "starting"
    assert app_module.STATE.snapshot()["server"]["connections"] is None
    app_module.STATE.server_verdict = "ready"
    assert app_module.STATE.snapshot()["server"]["connections"] == 2
    app_module.STATE.snapshot()
    assert asked == [4242]  # the second poll used the kept answer
