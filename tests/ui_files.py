"""The page's own files, read from index.html in the order the browser loads them."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
# Screens with their own tests, each in its own files.
ADDONS = ("download", "features", "projects")


def _links(pattern: str) -> list[str]:
    return re.findall(pattern, (UI / "index.html").read_text("utf-8"))


def page_scripts() -> list[str]:
    return _links(r'<script src="/([^"]+)"></script>')


def page_styles() -> list[str]:
    return _links(r'<link rel="stylesheet" href="/([^"]+)"')


def app_scripts() -> list[str]:
    """The app's own scripts: all but the add-on screens."""
    return [name for name in page_scripts() if Path(name).stem not in ADDONS]


def app_styles() -> list[str]:
    return [name for name in page_styles() if Path(name).stem not in ADDONS]


def text_of(names) -> str:
    return "".join((UI / name).read_text("utf-8") for name in names)


def app_text() -> str:
    return text_of(app_scripts())


def style_text() -> str:
    return text_of(app_styles())
