"""Row 2580: on a Mac too old for the pinned MLX, Install / Update says so and keeps what is there."""

from __future__ import annotations

import pytest

import feature_routes


def _install(app_module, monkeypatch, mac, mlx, kind="install"):
    """Run the install step; return (ok, log lines, pip commands started)."""
    started = []

    def popen(cmd, **_):
        started.append(cmd)
        raise OSError("no pip in tests")

    monkeypatch.setattr(feature_routes.platform, "mac_ver", lambda: (mac, ("", "", ""), ""))
    monkeypatch.setattr(app_module, "pkg_version", lambda name: mlx if name == "mlx" else None)
    monkeypatch.setattr(app_module.subprocess, "Popen", popen)
    lines = []
    ok = feature_routes.pip_install(app_module, kind, lines)
    return ok, lines, started


@pytest.mark.parametrize("kind", ["install", "reinstall"])
@pytest.mark.parametrize(("mac", "mlx"), [("14.7.1", "0.32.5"), ("14.0", None), ("13.6", None)])
def test_an_old_mac_gets_a_clear_message_and_pip_never_runs(
    app_module, monkeypatch, mac, mlx, kind
):
    ok, lines, started = _install(app_module, monkeypatch, mac, mlx, kind)
    assert ok is False
    assert started == []
    text = "\n".join(lines)
    assert f"MLX {app_module.PINNED_PACKAGES['mlx']} needs macOS 15 or newer" in text
    assert f"This Mac has macOS {mac}" in text
    assert "Nothing was changed" in text


@pytest.mark.parametrize(
    ("mac", "mlx"),
    [("15.0", "0.32.5"), ("27.2.1", None), ("14.7.1", "0.33.0"), ("", None), ("10.16", None)],
)
def test_pip_still_runs_where_it_can_work(app_module, monkeypatch, mac, mlx):
    _, lines, started = _install(app_module, monkeypatch, mac, mlx)
    assert len(started) == 1
    assert "needs macOS" not in "\n".join(lines)
