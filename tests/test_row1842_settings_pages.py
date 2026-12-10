"""Row 1842 (L1): Settings is a set of pages, Help sits at the foot of the rail."""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI

PAGE = (UI / "index.html").read_text("utf-8")
SETTINGS_VIEWS = ["settings", "files", "appearance", "shortcuts", "mac", "assistants"]


def between(start: str, end: str) -> str:
    return PAGE.split(start, 1)[1].split(end, 1)[0]


def test_settings_has_six_pages_in_the_sidebar_and_help_has_one():
    sidebar = between('<aside class="sidebar"', "</aside>")
    groups = re.split(r'<div class="side-group" data-section="(\w+)"', sidebar)[1:]
    found = {
        name: re.findall(r'data-view="(\w+)"', body)
        for name, body in zip(groups[::2], groups[1::2], strict=True)
    }
    assert found["settings"] == SETTINGS_VIEWS
    assert found["help"] == ["help"]


def test_every_page_has_a_view_with_a_title():
    for view in [*SETTINGS_VIEWS, "help"]:
        section = between(f'<section class="view" id="view-{view}">', "</section>")
        assert re.search(r'<h1 class="title">[^<]+</h1>', section), view


def test_the_rail_foot_has_settings_then_help():
    rail = between('<nav class="rail"', "</nav>")
    names = re.findall(r'data-section="(\w+)"', rail)
    assert names[-2:] == ["settings", "help"]
    assert 'aria-label="Settings"' in rail and 'aria-label="Help"' in rail


def test_the_engines_block_moved_from_general_to_the_engines_page():
    general = between('<section class="view" id="view-settings">', "</section>")
    engines = between('<section class="view" id="view-engines">', "</section>")
    assert "engineCards" not in general and "Engines" not in re.findall(
        r"<h2[^>]*>([^<]+)", general
    )
    assert 'id="engineCards"' in engines


def test_the_theme_choice_moved_to_appearance_and_the_ids_stayed():
    general = between('<section class="view" id="view-settings">', "</section>")
    appearance = between('<section class="view" id="view-appearance">', "</section>")
    assert "theme-system" not in general
    for name in ("system", "light", "dark"):
        assert f'id="theme-{name}"' in appearance


def test_help_links_are_buttons_that_open_only_on_a_press():
    help_page = between('<section class="view" id="view-help">', "</section>")
    assert "<a " not in help_page and "href=" not in help_page
    assert re.findall(r'data-link="(\w+)"', help_page) == ["docs", "issues"]


@needs_node
def test_the_views_belong_to_their_sections(tmp_path):
    out = run(
        tmp_path,
        """
        const seen = {};
        for (const v of ["settings", "files", "appearance", "shortcuts", "mac", "assistants", "help"]) {
          seen[v] = sectionOf(v);
        }
        return [seen, VIEWS.length];
        """,
    )
    seen, count = out
    assert {v: seen[v] for v in SETTINGS_VIEWS} == dict.fromkeys(SETTINGS_VIEWS, "settings")
    assert seen["help"] == "help" and count == len(
        re.findall(r'<section class="view[^"]*" id="view-', PAGE)
    )


@needs_node
def test_a_link_button_opens_its_page_only_when_pressed(tmp_path):
    out = run(
        tmp_path,
        """
        const before = opened.length;
        const docs = document.querySelector('[data-link="docs"]');
        docs.dataset.link = "docs";
        const nodes = [docs];
        document.querySelectorAll = (s) => s === "[data-link]" ? nodes : [];
        wireSettings();
        nodes[0].listeners.click({});
        return [before, opened.length, opened[0]];
        """,
    )
    assert out[0] == 0 and out[1] == 1
    assert out[2].startswith("https://github.com/") and out[2].endswith("#readme")
