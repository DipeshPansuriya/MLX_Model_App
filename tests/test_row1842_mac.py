"""Row 1842 (L1) F72-F75: the This Mac page, its route and the system monitor button."""

from __future__ import annotations

import json
import re
import types
import urllib.error
import urllib.request

import pytest
from test_ui_behaviour import needs_node, run
from ui_files import UI

import settings_routes as routes

GB = 1024**3
TOP = """Processes: 400 total
Load Avg: 1.5, 1.4, 1.3
CPU usage: 50.00% user, 20.00% sys, 30.00% idle
Processes: 401 total
CPU usage: 6.25% user, 3.75% sys, 90.00% idle
"""
VM = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               100000.
Pages inactive:                           100000.
Pages speculative:                         24576.
"""


@pytest.fixture(autouse=True)
def fresh_cpu_cache():
    routes.CPU_CACHE.clear()


def fake_app(answers=None, hardware=None):
    asked = []

    def run_cmd(cmd, timeout=None):
        asked.append(cmd)
        for needle, reply in (answers or {}).items():
            if needle in cmd[0] or needle in cmd:
                return reply
        return False, ""

    app = types.SimpleNamespace(
        run_cmd=run_cmd,
        hardware=lambda: hardware or {"chip": "Apple M2 Pro", "ram_bytes": 32 * GB, "ram": "32 GB"},
        asked=asked,
    )
    return app


ANSWERS = {
    "/usr/bin/top": (True, TOP),
    "/usr/bin/vm_stat": (True, VM),
    "hw.physicalcpu": (True, "10\n"),
}


def test_the_page_shows_os_chip_architecture_cores_and_memory():
    app = fake_app({**ANSWERS, "/usr/sbin/sysctl": (True, "10\n")})
    info = routes.mac_info(
        app,
        mac_ver=lambda: ("15.1.1", ("", "", ""), ""),
        machine=lambda: "arm64",
        threads=lambda: 12,
    )
    assert info["os_name"] == "macOS" and info["os_version"] == "15.1.1"
    assert info["chip"] == "Apple M2 Pro" and info["arch"] == "arm64"
    assert info["cores"] == 10 and info["threads"] == 12
    assert info["ram_total_bytes"] == 32 * GB
    # (100000 + 100000 + 24576) pages of 16384 bytes are free
    assert info["ram_free_bytes"] == 224576 * 16384
    assert info["ram_used_percent"] == pytest.approx(
        100 * (1 - 224576 * 16384 / (32 * GB)), abs=0.1
    )


def test_cpu_use_is_the_second_sample_not_the_first():
    info = routes.mac_info(
        fake_app(ANSWERS),
        mac_ver=lambda: ("15.1", ("", "", ""), ""),
        machine=lambda: "arm64",
        threads=lambda: 8,
    )
    assert info["cpu_percent"] == 10.0


def test_what_cannot_be_read_is_none_never_zero():
    app = fake_app({}, hardware={"chip": "", "ram_bytes": 0, "ram": ""})
    info = routes.mac_info(
        app, mac_ver=lambda: ("", ("", "", ""), ""), machine=lambda: "", threads=lambda: None
    )
    for key in (
        "os_version",
        "chip",
        "arch",
        "cores",
        "threads",
        "ram_total_bytes",
        "ram_free_bytes",
        "ram_used_percent",
        "cpu_percent",
    ):
        assert info[key] is None, key


def test_the_cpu_figure_is_cached_for_a_moment_so_polling_does_not_pile_up_top():
    app = fake_app(ANSWERS)
    clock = iter([100.0, 100.5, 105.0])
    routes.CPU_CACHE.clear()
    kwargs = {
        "mac_ver": lambda: ("15", ("", "", ""), ""),
        "machine": lambda: "arm64",
        "threads": lambda: 8,
        "now": lambda: next(clock),
    }
    for _ in range(3):
        routes.mac_info(app, **kwargs)
    tops = [c for c in app.asked if c[0] == "/usr/bin/top"]
    assert len(tops) == 2


def test_the_monitor_button_opens_activity_monitor_by_name():
    app = fake_app({"/usr/bin/open": (True, "")})
    assert routes.handle_post(app, "/api/mac/monitor", {}) == (200, {"ok": True})
    assert app.asked[-1] == ["/usr/bin/open", "-a", "Activity Monitor"]


def test_a_monitor_that_cannot_open_says_so():
    app = fake_app({"/usr/bin/open": (False, "no such app")})
    code, answer = routes.handle_post(app, "/api/mac/monitor", {})
    assert code == 500 and "no such app" in answer["error"]


# --- wired into the app ----------------------------------------------------


def call(base, app, path, body=None, token=True):
    headers = {"Content-Type": "application/json"}
    if token:
        headers[app.TOKEN_HEADER] = app.API_TOKEN
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


@pytest.fixture
def base(server):
    return f"http://127.0.0.1:{server.server_address[1]}"


def test_the_routes_need_the_token(base, app_module):
    assert call(base, app_module, "/api/mac", token=False)[0] == 403
    assert call(base, app_module, "/api/mac/monitor", {}, token=False)[0] == 403


def test_the_mac_route_answers_with_the_real_machine(base, app_module):
    code, info = call(base, app_module, "/api/mac")
    assert code == 200 and info["os_name"] == "macOS"
    assert set(info) >= {
        "os_version",
        "chip",
        "arch",
        "cores",
        "ram_total_bytes",
        "ram_free_bytes",
        "cpu_percent",
    }


# --- the page --------------------------------------------------------------

PAGE = (UI / "index.html").read_text("utf-8")


def test_the_page_has_a_card_area_and_the_monitor_button():
    view = PAGE.split('id="view-mac"', 1)[1].split("</section>", 1)[0]
    assert 'id="macPanel"' in view
    assert re.search(r'<button[^>]*id="macMonitor"', view)


MAC = """{ os_name: "macOS", os_version: "15.1", chip: "Apple M2 Pro", arch: "arm64",
  cores: 10, threads: 12, ram_total_bytes: 34359738368, ram_free_bytes: 8589934592,
  ram_used_percent: 75, cpu_percent: 12.5 }"""


@needs_node
def test_the_page_draws_the_figures_and_two_bars(tmp_path):
    out = run(
        tmp_path,
        f"""
        paintMac({MAC});
        const card = document.querySelector("#macPanel");
        const text = card.textContent;
        const bars = [];
        const walk = (n) => {{ if (n.attrs?.role === "progressbar") bars.push(
          [n.attrs["aria-label"], n.attrs["aria-valuenow"]]); n.children.forEach(walk); }};
        walk(card);
        return [text, bars];
        """,
    )
    text, bars = out
    for part in (
        "macOS 15.1",
        "Apple M2 Pro",
        "arm64",
        "10 cores",
        "12 threads",
        "32.0 GB",
        "8.0 GB free",
        "13%",
    ):
        assert part in text, part
    assert bars == [["Processor use", "13"], ["Memory use", "75"]]


@needs_node
def test_an_unknown_figure_shows_a_dash_and_no_bar_value(tmp_path):
    out = run(
        tmp_path,
        """
        paintMac({ os_name: "macOS", os_version: null, chip: null, arch: null, cores: null,
          threads: null, ram_total_bytes: null, ram_free_bytes: null, ram_used_percent: null,
          cpu_percent: null });
        return document.querySelector("#macPanel").textContent;
        """,
    )
    assert "NaN" not in out and "null" not in out and "undefined" not in out and "—" in out


@needs_node
def test_only_text_nodes_carry_what_the_machine_reports(tmp_path):
    out = run(
        tmp_path,
        """
        paintMac({ os_name: "macOS", os_version: "<img src=x>", chip: "<b>x</b>", arch: "a",
          cores: 1, threads: 1, ram_total_bytes: 1, ram_free_bytes: 1, ram_used_percent: 1,
          cpu_percent: 1 });
        const panel = document.querySelector("#macPanel");
        return [panel.writes, panel.innerHTML];
        """,
    )
    writes, drawn = out
    assert writes == 0  # nothing was set through innerHTML
    assert "&lt;img src=x&gt;" in drawn and "<img" not in drawn and "<b>" not in drawn


@needs_node
def test_the_page_asks_only_while_it_is_open(tmp_path):
    out = run(
        tmp_path,
        """
        const asked = () => calls.filter((c) => c.path === "/api/mac").length;
        respond = (p) => p === "/api/mac" ? reply(__MAC__) : new Promise(() => {});
        showView("server");
        const closed = asked();
        showView("mac");
        await new Promise((r) => setTimeout(r, 0));
        const open = asked();
        const timers = intervals.length;
        showView("server");
        return [closed, open, timers, state.macTimer === null];
        """.replace("__MAC__", MAC),
    )
    assert out[0] == 0 and out[1] == 1 and out[3] is True


@needs_node
def test_the_monitor_button_calls_the_route(tmp_path):
    out = run(
        tmp_path,
        """
        respond = () => reply({ ok: true });
        await openMonitor();
        return calls.filter((c) => c.path === "/api/mac/monitor").map((c) => c.opts.method);
        """,
    )
    assert out == ["POST"]
