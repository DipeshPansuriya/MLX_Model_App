"""The look: floating sidebar panel, off-white page, soft tint, rounded controls."""

from __future__ import annotations

import re

import pytest
from test_row678_theme import contrast, palette
from ui_files import UI, style_text

PAGE = (UI / "index.html").read_text("utf-8")
CSS = " ".join(re.sub(r"/\*.*?\*/", "", style_text(), flags=re.S).split())

TOKENS = {
    "light": {
        "--bg": "#f9f9f9",
        "--rail-bg": "#ffffff",
        "--bg-2": "#fafafa",
        "--panel": "#ffffff",
        "--panel-2": "#f3f3f3",
        "--select": "#d4d4d4",
        "--line": "#e1e1e1",
        "--tint": "#ecf3f0",
        "--tint-strong": "#b5e0d4",
    },
    "dark": {
        "--bg": "#121212",
        "--rail-bg": "#1b1b1b",
        "--bg-2": "#1b1b1b",
        "--panel": "#171717",
        "--panel-2": "#333333",
        "--select": "#333333",
        "--tint": "#16241f",
        "--tint-strong": "#1f4a3c",
    },
}


def rule(selector: str) -> str:
    found = re.findall(r"(?:^|\})\s*" + re.escape(selector) + r" \{([^}]*)\}", CSS)
    assert found, selector
    return " ".join(found)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_tokens(theme):
    colours = palette(theme)
    assert {name: colours.get(name) for name in TOKENS[theme]} == TOKENS[theme]


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(
    ("text", "surface"),
    [
        ("--text", "--rail-bg"),
        ("--text-2", "--rail-bg"),
        ("--text", "--select"),
        ("--text", "--tint"),
        ("--text-2", "--tint"),
        ("--green", "--tint"),
        ("--green", "--tint-strong"),
        ("--text-3", "--bg-2"),
        ("--on-red", "--red"),
    ],
)
def test_new_surfaces_pass_aa(theme, text, surface):
    assert contrast(theme, text, surface) >= 4.5


@pytest.mark.parametrize(
    ("selector", "parts"),
    [
        (".rail", ["width: 52px", "background: var(--rail-bg)"]),
        (".rail-btn, .rail-tool", ["width: 36px", "height: 36px"]),
        ('.rail-btn[aria-current="true"]', ["background: var(--select)"]),
        (
            ".sidebar",
            [
                "width: 232px",
                "margin: 8px 0 8px 8px",
                "border: 1px solid var(--line)",
                "border-radius: 14px",
            ],
        ),
        (".nav-item, .side-row", ["min-height: 32px"]),
        (".nav-item.active", ["background: var(--select)", "color: var(--text)"]),
        (".title", ["font-size: 18px", "font-weight: 600"]),
        (".panel", ["border-radius: 12px", "border: 1px solid var(--line)"]),
        (".btn", ["border-radius: 999px", "background: var(--panel-2)", "min-height: 28px"]),
        (".btn-danger", ["background: var(--red)", "color: var(--on-red)"]),
        (".select, .input", ["background: var(--panel-2)", "border-radius: 8px"]),
        (".kv-row", ["min-height: 41px"]),
    ],
)
def test_layout_and_components(selector, parts):
    body = rule(selector)
    for part in parts:
        assert part in body, (selector, part)


def test_page_header_is_a_plain_title():
    assert "border-bottom" not in rule(".topbar")
    assert "uppercase" not in rule(".panel-head")


def test_cards_do_not_lift_or_cast_shadows():
    assert "box-shadow" not in " ".join(re.findall(r"\.card:hover \{([^}]*)\}", CSS))


def test_the_sidebar_toggle_is_at_the_top_of_the_rail():
    rail = PAGE.split('<nav class="rail"', 1)[1].split("</nav>", 1)[0]
    assert re.findall(r'<button[^>]*(?:id|data-section)="(\w+)"', rail)[0] == "sideToggle"
    assert 'class="rail-mark"' in rail


def test_a_switch_is_a_drawn_native_input():
    assert "appearance: none" in rule('input[type="checkbox"][role="switch"]')
