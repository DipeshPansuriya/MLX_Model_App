"""The page is split by screen: every file loads, ships and is checked."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from ui_files import ROOT, UI, app_scripts, app_styles, page_scripts, page_styles

NODE = shutil.which("node")
SCREEN_SCRIPTS = {
    "core.js",
    "server.js",
    "config.js",
    "loadtest.js",
    "connect.js",
    "models.js",
    "engines.js",
    "markdown.js",
    "chat.js",
    "history.js",
    "start.js",
    "app.js",
}
SCREEN_STYLES = {"style.css", "shell.css", "controls.css", "chat.css", "panels.css"}


def read(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text("utf-8")


def test_each_screen_has_its_own_file():
    assert set(app_scripts()) >= SCREEN_SCRIPTS
    assert set(app_styles()) >= SCREEN_STYLES
    assert page_scripts().index("core.js") < page_scripts().index("app.js")
    assert page_styles()[0] == "style.css"


def test_the_page_links_every_script_and_stylesheet():
    on_disk = {path.name for path in UI.iterdir() if path.suffix in (".js", ".css")}
    assert on_disk == set(page_scripts()) | set(page_styles())


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_scripts_load_one_by_one_as_in_a_browser(tmp_path):
    """A browser runs each file on its own: nothing may need a later file at load."""
    names = tmp_path / "page.list"
    names.write_text("\n".join(str(UI / name) for name in page_scripts()))
    scenario = tmp_path / "scenario.js"
    scenario.write_text("return [typeof showView, typeof wire, VIEWS.length];")
    proc = subprocess.run(
        [NODE, str(ROOT / "tests" / "ui_harness.js"), str(names), str(scenario)],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == ["function", "function", 10]


@pytest.mark.parametrize("name", page_scripts() + page_styles() + ["index.html"])
def test_every_page_file_is_shipped(name):
    assert f'"ui/{name}",' in read("packaging", "release_manifest.py")
    assert f'"$ROOT/ui/{name}"' in read("packaging", "build_app.sh")


@pytest.mark.parametrize("name", page_scripts())
@pytest.mark.parametrize(
    "checker",
    [
        (".github", "workflows", "quality.yml"),
        (".github", "workflows", "pr-review.yml"),
        ("scripts", "security_audit.sh"),
        (".githooks", "pre-commit"),
    ],
    ids=lambda parts: parts[-1],
)
def test_every_script_is_syntax_checked(checker, name):
    assert f"ui/{name}" in read(*checker)
