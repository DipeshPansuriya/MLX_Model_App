"""Row 1842 (L1) F69, F71: keyboard shortcuts and the page that lists them."""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI

SCRIPT = (UI / "settings.js").read_text("utf-8")
PAGE = (UI / "index.html").read_text("utf-8")
# Keys macOS or the native menus already use with Command: never taken.
SYSTEM_KEYS = set("qwhmcvxazspfrtluoi,") - {","}


def test_the_four_shortcuts_are_the_agreed_ones_and_take_no_system_key():
    keys = re.findall(r'key: "(.)", label', SCRIPT)
    assert sorted(keys) == sorted(["n", "b", "k", ","])
    assert not set(keys) & SYSTEM_KEYS
    assert 'key: "p"' not in SCRIPT  # Command+P is print


def test_the_page_has_a_place_for_the_list():
    assert 'id="shortcutList"' in PAGE


PRELUDE = """
const press = (key, extra = {}) => {
  const event = { key, metaKey: true, ctrlKey: false, altKey: false, shiftKey: false,
    isComposing: false, repeat: false, prevented: false, ...extra,
    preventDefault() { this.prevented = true; } };
  document.listeners.keydown(event);
  return event.prevented;
};
const bar = document.querySelector("#sidebar");
"""


@needs_node
def test_command_b_shows_and_hides_the_sidebar(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        wireShell();
        const first = bar.hidden;
        const stopped = press("b");
        const second = bar.hidden;
        press("b");
        return [first, stopped, second, bar.hidden];
        """,
    )
    assert out == [False, True, True, False]


@needs_node
def test_command_n_opens_a_new_chat(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        state.messages = [{ role: "user", content: "hi" }];
        showView("server");
        const stopped = press("n");
        return [stopped, state.view, state.messages.length];
        """,
    )
    assert out == [True, "chat", 0]


@needs_node
def test_command_comma_opens_settings_and_the_sidebar(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        wireShell();
        bar.hidden = true;
        const stopped = press(",");
        return [stopped, state.view, bar.hidden];
        """,
    )
    assert out == [True, "settings", False]


@needs_node
def test_command_k_opens_the_search_dialog(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        wireShell();
        showView("server");
        const stopped = press("k");
        const dialog = document.querySelector("#searchDialog");
        return [stopped, "open" in dialog.attrs, document.activeElement.selector];
        """,
    )
    assert out == [True, True, "#chatSearchInput"]


@needs_node
def test_other_keys_and_other_modifiers_are_left_alone(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        wireShell();
        showView("server");
        const results = [
          press("p"), press("q"), press("w"), press("b", { metaKey: false }),
          press("b", { ctrlKey: true, metaKey: false }), press("b", { shiftKey: true }),
          press("b", { altKey: true }), press("b", { isComposing: true }),
          press("b", { repeat: true }), press("N", { shiftKey: true }),
        ];
        return [results, bar.hidden, state.view];
        """,
    )
    # A held key is swallowed (no browser action) but does not act again.
    assert out == [[False] * 8 + [True, False], False, "server"]


@needs_node
def test_a_capital_letter_with_caps_lock_still_works(tmp_path):
    out = run(
        tmp_path, PRELUDE + 'wireShell(); const stopped = press("B"); return [stopped, bar.hidden];'
    )
    assert out == [True, True]


@needs_node
def test_the_page_lists_every_shortcut_with_its_keys(tmp_path):
    out = run(
        tmp_path,
        """
        paintShortcuts();
        const card = document.querySelector("#shortcutList");
        const rows = card.children.map((row) => row.textContent);
        return [rows, card.children.length];
        """,
    )
    rows, count = out
    assert count == 6
    assert rows[:4] == [
        "New chat⌘N",
        "Show or hide the sidebar⌘B",
        "Search saved chats⌘K",
        "Open settings⌘,",
    ]
    assert rows[4:] == ["Send message↩", "New line⇧↩"]
