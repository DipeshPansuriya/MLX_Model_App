"""The design tokens: greys, one soft green and the status colours."""

from __future__ import annotations

import pytest
from test_row678_theme import palette, rgba, variables
from ui_files import style_text

LIGHT = {
    "--bg": "#f9f9f9",
    "--bg-2": "#fafafa",
    "--panel": "#ffffff",
    "--panel-2": "#f3f3f3",
    "--line": "#e1e1e1",
    "--line-2": "#e1e1e1",
    "--text": "#0a0a0a",
    "--text-2": "#626262",
    "--button": "#171717",
    "--on-accent": "#fafafa",
    "--red": "#dc000a",  # 4.5:1 on the off-white page
}
DARK = {
    "--bg": "#121212",
    "--bg-2": "#1b1b1b",
    "--panel": "#171717",
    "--panel-2": "#333333",
    "--line": "rgba(255, 255, 255, .14)",
    "--line-2": "rgba(255, 255, 255, .18)",
    "--text": "#fafafa",
    "--text-2": "#b7b7b7",
    "--button": "#e5e5e5",
    "--on-accent": "#171717",
    "--red": "#ff6467",  # oklch(0.704 0.191 22.216)
}
# Status colours, and the soft green behind server state and the main action.
COLOURED = ("--red", "--green", "--amber", "--on-amber", "--tint")


@pytest.mark.parametrize(("theme", "tokens"), [("light", LIGHT), ("dark", DARK)])
def test_the_palette_has_the_agreed_values(theme, tokens):
    colours = palette(theme)
    assert {name: colours[name] for name in tokens} == tokens


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_only_status_colours_and_the_tint_are_not_grey(theme):
    coloured = []
    for name, value in palette(theme).items():
        if name == "color-scheme" or name.startswith(COLOURED):
            continue
        if not value.strip().startswith(("#", "rgb")) or name == "--shadow":
            continue
        red, green, blue = rgba(value)[:3]
        if not red == green == blue:
            coloured.append((name, value))
    assert coloured == []


def test_corner_sizes():
    root = variables(":root")
    sizes = {"--radius-sm": "6px", "--radius-md": "8px", "--radius": "10px", "--radius-xl": "14px"}
    assert {name: root[name] for name in sizes} == sizes


def test_native_window_colours(app_module):
    assert app_module.WINDOW_BACKGROUNDS == {"light": "#f9f9f9", "dark": "#121212"}


def test_controls_are_28px_with_a_36px_click_area():
    css = " ".join(style_text().split())
    assert ".btn { position: relative; min-height: 28px;" in css
    assert '.btn::after { content: ""; position: absolute; inset: -4px 0; }' in css
    assert "button:not(:disabled), select:not(:disabled), summary { cursor: pointer; }" in css
