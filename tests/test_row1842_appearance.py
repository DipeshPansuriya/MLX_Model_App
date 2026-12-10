"""Row 1842 (L1) F66, F67: font size and reset appearance."""

from __future__ import annotations

import re

import pytest
from test_row678_theme import main_thread, post  # noqa: F401  (main_thread is a fixture)
from test_ui_behaviour import needs_node, run
from ui_files import UI, style_text

PAGE = (UI / "index.html").read_text("utf-8")
SIZES = ["small", "default", "large", "larger"]


def test_the_default_size_is_the_normal_one(app_module):
    assert app_module.ui_settings()["font_size"] == "default"


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("main_thread")
def test_each_size_is_saved_and_read_back(app_module, base_url, size):
    assert post(base_url, {"font_size": size}) == (200, {"ok": True})
    assert app_module.ui_settings()["font_size"] == size


@pytest.mark.parametrize("bad", ["huge", "", None, 14, True, ["large"]])
def test_an_unknown_size_is_refused(app_module, base_url, bad):
    status, answer = post(base_url, {"font_size": bad})
    assert status == 400 and answer["error"]
    assert not (app_module.APP_DIR / "settings.json").exists()


@pytest.mark.usefixtures("main_thread")
def test_theme_and_size_can_be_reset_in_one_save(app_module, base_url):
    post(base_url, {"theme": "dark", "font_size": "larger"})
    assert post(base_url, {"theme": "system", "font_size": "default"})[0] == 200
    saved = app_module.ui_settings()
    assert (saved["theme"], saved["font_size"]) == ("system", "default")


def test_the_page_has_a_size_select_with_the_four_sizes_and_a_reset():
    page = PAGE.split('id="view-appearance"', 1)[1].split("</section>", 1)[0]
    select = re.search(r'<select[^>]*id="fontSize"[^>]*>(.*?)</select>', page, re.S).group(1)
    assert re.findall(r'<option value="(\w+)"', select) == SIZES
    assert re.search(
        r'<button[^>]*id="appearanceReset"[^>]*btn-danger|btn-danger[^>]*id="appearanceReset"', page
    )


def test_the_size_scales_the_app_by_zoom_and_the_app_fills_the_window_without_vh():
    css = " ".join(style_text().split())
    assert "#app { position: fixed; inset: 0;" in css
    for size, zoom in (("small", ".92"), ("large", "1.1"), ("larger", "1.25")):
        assert f'html[data-font-size="{size}"] #app' in css and f"zoom: {zoom}" in css
    assert "100vh" not in css


PRELUDE = """
const sizeBox = document.querySelector("#fontSize");
const sent = () => calls.filter((c) => c.path === "/api/ui/settings")
  .map((c) => JSON.parse(c.opts.body));
const shownSize = () => document.documentElement.dataset.fontSize;
"""


@needs_node
def test_painting_a_size_marks_the_page_and_the_select(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintFont("large");
        const first = [shownSize(), sizeBox.value];
        paintFont("nonsense");
        return [first, shownSize(), state.fontSize];
        """,
    )
    assert out == [["large", "large"], "default", "default"]


@needs_node
def test_choosing_a_size_saves_it(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ ok: true });
        await chooseFont("larger");
        return [sent(), shownSize(), state.fontSaving];
        """,
    )
    assert out == [[{"font_size": "larger"}], "larger", 0]


@needs_node
def test_a_failed_save_puts_the_old_size_back_and_says_so(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintFont("small");
        respond = () => reply({ error: "disk full" }, false);
        await chooseFont("large");
        return [shownSize(), document.querySelector("#toast").textContent];
        """,
    )
    assert out[0] == "small" and "disk full" in out[1]


@needs_node
def test_a_poll_during_a_save_does_not_undo_the_choice_and_later_polls_follow_the_file(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        let done;
        respond = (path) => path === "/api/ui/settings"
          ? new Promise((ok) => { done = ok; }) : new Promise(() => {});
        const saving = chooseFont("large");
        render(snap({ ui: { font_size: "default" } }));
        const during = shownSize();
        done({ ok: true, json: async () => ({ ok: true }) });
        await saving;
        render(snap({ ui: { font_size: "small" } }));
        return [during, shownSize()];
        """,
    )
    assert out == ["large", "small"]


@needs_node
def test_reset_saves_system_and_default_in_one_request(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintTheme("dark"); paintFont("larger");
        respond = () => reply({ ok: true });
        await resetAppearance();
        return [sent(), state.theme, shownSize()];
        """,
    )
    assert out == [[{"theme": "system", "font_size": "default"}], "system", "default"]


@needs_node
def test_a_failed_reset_restores_both(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintTheme("dark"); paintFont("larger");
        respond = () => reply({ error: "no" }, false);
        await resetAppearance();
        return [state.theme, shownSize()];
        """,
    )
    assert out == ["dark", "larger"]


@needs_node
def test_the_controls_are_wired(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        const reset = document.querySelector("#appearanceReset");
        return [typeof sizeBox.listeners.change, typeof reset.listeners.click];
        """,
    )
    assert out == ["function", "function"]
