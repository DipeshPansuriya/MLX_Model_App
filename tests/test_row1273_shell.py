"""The shell: a rail of sections, the section's sidebar, and every view still reachable."""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI, style_text

PAGE = (UI / "index.html").read_text("utf-8")
SECTIONS = {
    "workspace": ["chat"],
    "server": ["server", "logs", "config"],
    "models": ["downloads", "download", "engines", "models", "loadtest"],
    "settings": ["settings", "files", "appearance", "shortcuts", "mac", "assistants"],
    "help": ["help"],
}


def between(start: str, end: str) -> str:
    return PAGE.split(start, 1)[1].split(end, 1)[0]


RAIL = between('<nav class="rail"', "</nav>")
SIDEBAR = between('<aside class="sidebar"', "</aside>")


def test_the_rail_has_one_named_button_per_section():
    buttons = re.findall(r'<button type="button" class="rail-btn[^"]*"([^>]*)>', RAIL)
    names = [re.search(r'data-section="(\w+)"', b).group(1) for b in buttons]
    assert names == list(SECTIONS)
    assert all("aria-label=" in b and "title=" in b for b in buttons)


def test_every_view_has_one_row_in_its_section():
    groups = re.split(r'<div class="side-group" data-section="(\w+)"', SIDEBAR)[1:]
    found = {
        name: re.findall(r'<button class="nav-item[^"]*" data-view="(\w+)"', body)
        for name, body in zip(groups[::2], groups[1::2], strict=True)
    }
    # The chat screen has no row of its own: New chat and the saved chats open it.
    assert found == {**SECTIONS, "workspace": []}
    assert 'id="newChatBtn"' in SIDEBAR and 'id="historyList"' in SIDEBAR


def test_the_sidebar_rows_are_named_as_in_the_spec():
    labels = re.findall(r'data-view="(\w+)"[^>]*>.*?<span>([^<]+)</span>', SIDEBAR, flags=re.S)
    names = dict(labels)
    assert names["server"] == "Overview" and names["logs"] == "Activity"
    assert names["config"] == "Configuration" and names["models"] == "Installed"
    assert 'class="side-rule"' in between('data-section="models"', 'data-view="models"')


def test_icons_are_our_own_inline_drawings():
    for part in (RAIL, SIDEBAR):
        # The rows that move around the app; the saved chat list has plain buttons.
        rows = r'<button\b[^>]*class="(?:rail-btn|rail-tool|nav-item|side-row)\b[^>]*>.*?</button>'
        rows += r'|<button\b[^>]*type="button" class="(?:rail-btn|rail-tool|side-row)\b[^>]*>.*?</button>'
        for button in re.findall(rows, part, flags=re.S):
            assert '<svg class="ico" viewBox="0 0 20 20" aria-hidden="true">' in button, button
            assert all(ord(c) < 0x2000 for c in button), button
    assert "<use " not in PAGE and "<image" not in PAGE


def test_the_resize_handle_is_a_keyboard_separator():
    tag = re.search(r'<div[^>]*id="sideResize"[^>]*>', PAGE).group(0)
    for part in (
        'role="separator"',
        'aria-orientation="vertical"',
        'tabindex="0"',
        'aria-label="Sidebar width"',
        'aria-valuemin="200"',
        'aria-valuemax="360"',
        'aria-valuenow="232"',
    ):
        assert part in tag


def test_widths_and_focus():
    css = " ".join(style_text().split())
    assert ".rail { width: 52px; flex: 0 0 52px;" in css
    assert ".sidebar { width: 232px; flex: 0 0 auto;" in css
    assert ".sidebar[hidden], .side-group[hidden], .side-resize[hidden] { display: none; }" in css
    assert ":focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }" in css


PRELUDE = """
const rail = ["workspace", "server", "models", "settings", "help"].map((s) => {
  const b = element("rail-" + s); b.dataset.section = s; return b; });
const groups = ["workspace", "server", "models", "settings", "help"].map((s) => {
  const g = element("group-" + s); g.dataset.section = s; return g; });
document.querySelectorAll = (s) => s === ".rail-btn" ? rail : s === ".side-group" ? groups : [];
const shown = () => groups.filter((g) => !g.hidden).map((g) => g.dataset.section);
const current = () => rail.filter((b) => b.attrs["aria-current"]).map((b) => b.dataset.section);
"""


@needs_node
def test_the_view_decides_the_section(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        const seen = [];
        for (const view of ["logs", "loadtest", "chat", "settings"]) {
          showView(view); seen.push([shown(), current()]);
        }
        return seen;
        """,
    )
    assert out == [[[s], [s]] for s in ("server", "models", "workspace", "settings")]


@needs_node
def test_a_rail_button_returns_to_the_sections_last_view(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        showView("chat"); openSection("server"); const first = state.view;
        showView("config"); showView("models"); openSection("server");
        return [first, state.view];
        """,
    )
    assert out == ["server", "config"]


@needs_node
def test_the_sidebar_is_resized_by_keys_and_reset_by_a_double_click(tmp_path):
    out = run(
        tmp_path,
        """
        wireShell();
        const handle = document.querySelector("#sideResize");
        const bar = document.querySelector("#sidebar");
        const seen = [];
        const key = (k) => { handle.listeners.keydown({ key: k, preventDefault() {} });
          seen.push([bar.style.width, handle.attrs["aria-valuenow"]]); };
        for (const k of ["ArrowRight", "End", "ArrowRight", "Home", "ArrowLeft"]) key(k);
        handle.listeners.dblclick({});
        seen.push([bar.style.width, handle.attrs["aria-valuenow"]]);
        return seen;
        """,
    )
    widths = [248, 360, 360, 200, 200, 232]
    assert out == [[f"{w}px", str(w)] for w in widths]


@needs_node
def test_the_sidebar_closes_and_a_section_opens_it_again(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        wireShell();
        const toggle = document.querySelector("#sideToggle");
        const bar = document.querySelector("#sidebar");
        const look = () => [bar.hidden, toggle.attrs["aria-expanded"]];
        toggle.listeners.click({}); const closed = look();
        openSection("models");
        return [closed, look()];
        """,
    )
    assert out == [[True, "false"], [False, "true"]]
