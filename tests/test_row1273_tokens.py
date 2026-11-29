"""The grey design tokens, in dark, in light and in the native window."""

from __future__ import annotations

import pytest
from test_row678_theme import palette, rgba, variables
from ui_files import style_text

LIGHT = {
    "--bg": "#ffffff",
    "--bg-2": "#f2f2f2",
    "--panel": "#ffffff",
    "--panel-2": "#f5f5f5",
    "--line": "#e5e5e5",
    "--line-2": "#e5e5e5",
    "--text": "#0a0a0a",
    "--text-2": "#666666",
    "--button": "#171717",
    "--on-accent": "#fafafa",
    "--red": "#e7000b",  # oklch(0.577 0.245 27.325)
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
STATUS = ("--green", "--amber", "--red")


@pytest.mark.parametrize(("theme", "tokens"), [("light", LIGHT), ("dark", DARK)])
def test_the_palette_has_the_agreed_values(theme, tokens):
    colours = palette(theme)
    assert {name: colours[name] for name in tokens} == tokens


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_only_status_colours_are_not_grey(theme):
    coloured = []
    for name, value in palette(theme).items():
        if name == "color-scheme" or name.startswith(("--red", "--green", "--amber", "--on-amber")):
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
    assert app_module.WINDOW_BACKGROUNDS == {"light": "#ffffff", "dark": "#121212"}


def test_controls_are_28px_with_a_36px_click_area():
    css = " ".join(style_text().split())
    assert ".btn { position: relative; min-height: 28px;" in css
    assert '.btn::after { content: ""; position: absolute; inset: -4px 0; }' in css
    assert "button:not(:disabled), select:not(:disabled), summary { cursor: pointer; }" in css
