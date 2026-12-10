"""Row 1842 (L1) F54, F55, F56: the General page's switches and links, in the page."""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI

PAGE = (UI / "index.html").read_text("utf-8")
SCRIPT = (UI / "settings.js").read_text("utf-8")
GENERAL = PAGE.split('id="view-settings"', 1)[1].split("</section>", 1)[0]


def test_two_switches_and_three_links_are_on_the_general_page():
    for ident in ("loginOpenSwitch", "preloadSwitch"):
        assert re.search(rf'<input type="checkbox" role="switch" id="{ident}"', GENERAL), ident
    assert re.findall(r'data-link="(\w+)"', GENERAL) == ["project", "issues", "bug"]


def test_a_link_is_a_button_not_an_anchor_so_nothing_can_be_fetched_or_followed_by_itself():
    assert "<a " not in GENERAL and "href=" not in GENERAL


def test_the_settings_script_puts_no_text_through_innerhtml():
    assert "innerHTML" not in SCRIPT and "insertAdjacentHTML" not in SCRIPT


PRELUDE = """
const sw = (id) => document.querySelector(id);
const posted = (path) => calls.filter((c) => c.path === path && c.opts?.method === "POST")
  .map((c) => JSON.parse(c.opts.body));
const status = (over = {}) => ({ available: true, unavailable_reason: null, enabled: false,
  problem: null, ...over });
const flush = () => new Promise((r) => setTimeout(r, 0));
"""


@needs_node
def test_the_login_switch_shows_what_the_app_reports(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintLoginOpen(status({ enabled: true }));
        const on = [sw("#loginOpenSwitch").checked, sw("#loginOpenSwitch").attrs["aria-disabled"]];
        paintLoginOpen(status({ available: false, unavailable_reason: "Only the installed app." }));
        return [on, sw("#loginOpenSwitch").attrs["aria-disabled"], sw("#loginOpenHelp").textContent];
        """,
    )
    assert out[0] == [True, None]
    assert out[1] == "true" and "Only the installed app." in out[2]


@needs_node
def test_switching_login_open_on_and_off_posts_the_choice(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p, o) => reply(status({ enabled: JSON.parse(o.body).enabled }));
        sw("#loginOpenSwitch").checked = true;
        await switchLoginOpen();
        sw("#loginOpenSwitch").checked = false;
        await switchLoginOpen();
        return [posted("/api/login-open"), sw("#loginOpenSwitch").checked];
        """,
    )
    assert out == [[{"enabled": True}, {"enabled": False}], False]


@needs_node
def test_a_refused_switch_goes_back_and_says_why(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ error: "Only the installed MLX Studio app can start at login." }, false);
        sw("#loginOpenSwitch").checked = true;
        await switchLoginOpen();
        return [sw("#loginOpenSwitch").checked, sw("#toast").textContent];
        """,
    )
    assert out[0] is False and "installed MLX Studio" in out[1]


@needs_node
def test_the_login_item_is_read_when_the_general_page_opens(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p) => p === "/api/login-open" ? reply(status({ enabled: true })) : new Promise(() => {});
        showView("settings");
        await flush();
        return sw("#loginOpenSwitch").checked;
        """,
    )
    assert out is True


@needs_node
def test_the_preload_switch_saves_and_polls_follow_the_file(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ ok: true });
        sw("#preloadSwitch").checked = true;
        await switchPreload();
        const sent = posted("/api/ui/settings");
        render(snap({ ui: { preload_last: "off" } }));
        return [sent, sw("#preloadSwitch").checked];
        """,
    )
    assert out == [[{"preload_last": "on"}], False]


@needs_node
def test_a_failed_preload_save_puts_the_switch_back(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        render(snap({ ui: { preload_last: "off" } }));
        respond = () => reply({ error: "disk full" }, false);
        sw("#preloadSwitch").checked = true;
        await switchPreload();
        return [sw("#preloadSwitch").checked, sw("#toast").textContent];
        """,
    )
    assert out[0] is False and "disk full" in out[1]


@needs_node
def test_the_first_state_asks_once_and_starts_what_the_app_allows(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p) => p === "/api/preload/last"
          ? reply({ start: true, repo: "org/model", engine: "optiq", anthropic: true })
          : p === "/api/server/start" ? reply({ ok: true }) : new Promise(() => {});
        const on = snap({ ui: { preload_last: "on" } });
        render(on); await flush(); await flush();
        render(on); await flush();
        return [posted("/api/preload/last").length, posted("/api/server/start")];
        """,
    )
    assert out == [
        1,
        [{"repo": "org/model", "engine": "optiq", "anthropic": True, "background": False}],
    ]


@needs_node
def test_a_refused_preload_says_why_and_starts_nothing(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p) => p === "/api/preload/last"
          ? reply({ start: false, reason: "org/model is too large for this Mac's memory." })
          : new Promise(() => {});
        render(snap({ ui: { preload_last: "on" } })); await flush(); await flush();
        return [posted("/api/server/start"), sw("#toast").textContent];
        """,
    )
    assert out[0] == [] and "too large" in out[1]


@needs_node
def test_a_silent_answer_shows_nothing_and_starts_nothing(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p) => p === "/api/preload/last" ? reply({ start: false }) : new Promise(() => {});
        render(snap({ ui: { preload_last: "on" } })); await flush(); await flush();
        return [posted("/api/server/start"), sw("#toast").textContent];
        """,
    )
    assert out == [[], ""]


@needs_node
def test_nothing_opens_until_a_link_is_pressed(tmp_path):
    out = run(
        tmp_path,
        """
        const before = opened.length;
        openLink("project"); openLink("issues"); openLink("bug"); openLink("nope");
        return [before, opened];
        """,
    )
    assert out[0] == 0 and len(out[1]) == 3
    assert all(u.startswith("https://github.com/") for u in out[1])
    assert out[1][1].endswith("/issues") and "bug_report" in out[1][2]


@needs_node
def test_with_the_switch_off_nothing_is_asked(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        render(snap()); await flush(); await flush();
        render(snap({ ui: { preload_last: "off" } })); await flush();
        return calls.filter((c) => c.path === "/api/preload/last").length;
        """,
    )
    assert out == 0
