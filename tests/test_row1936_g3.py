"""Row 1936 (G3): Load test cards and "use this size", Projects, Activity, Start flow, clashes."""

from __future__ import annotations

import re

from test_row848_ui import HELPERS
from test_ui_behaviour import ROOT, needs_node, run
from ui_files import page_styles

UI = ROOT / "ui"
PAGE = (UI / "index.html").read_text(encoding="utf-8")
CSS = {name: (UI / name).read_text(encoding="utf-8") for name in page_styles()}
ALL_CSS = "\n".join(CSS.values())
JS = {p.name: p.read_text(encoding="utf-8") for p in UI.glob("*.js")}


def section(start: str, end: str) -> str:
    return PAGE.split(start, 1)[1].split(end, 1)[0]


def ui(tmp_path, scenario):
    return run(tmp_path, HELPERS + scenario)


RUN = """
const done = (over = {}) => runRecord({ engine: "optiq", rows: [row(),
  row({ size: 8192 }), row({ size: 16384, status: "skipped", read_tps: null, write_tps: null,
  first_token_s: null, follow_up_first_token_s: null, reason: "memory" })], ...over });
const open = async (run) => { routes["/api/loadtest"] = () => view({ results: [run] });
  show(); showView("loadtest"); await tick(); };
const buttons = () => el("#ltResults").querySelectorAll("[data-use-size]");
"""


@needs_node
class TestUseThisSize:
    def test_a_passed_size_of_an_optiq_run_has_the_button_and_a_skipped_one_has_none(
        self, tmp_path
    ):
        out = ui(
            tmp_path,
            RUN + "await open(done()); return buttons().map((b) => b.dataset.useSize);",
        )
        assert out == ["4096", "8192"]

    def test_pressing_it_saves_the_size_for_that_model_through_the_settings_route(self, tmp_path):
        out = ui(
            tmp_path,
            RUN
            + """
            await open(done());
            const b = buttons()[1];
            await b.listeners.click({ preventDefault() {}, target: b }); await tick();
            return [sent.filter((s) => s[0] === "/api/server/settings"),
              el("#ltUseSaved").textContent];
            """,
        )
        posts, said = out
        assert posts == [
            ["/api/server/settings", {"repo": "org/custom", "values": {"max_context_tokens": 8192}}]
        ]
        assert "8192 tokens" in said and "custom" in said

    def test_a_refused_value_is_said_and_nothing_is_claimed(self, tmp_path):
        out = ui(
            tmp_path,
            RUN
            + """
            refuse["/api/server/settings"] = "max_context_tokens must be a whole number";
            await open(done());
            const b = buttons()[0];
            await b.listeners.click({ preventDefault() {}, target: b }); await tick();
            return [el("#ltError").textContent, el("#ltUseSaved").textContent];
            """,
        )
        assert out[0].startswith("max_context_tokens must be") and out[1] == ""

    def test_a_run_without_a_context_setting_gets_no_button_and_a_plain_reason(self, tmp_path):
        out = ui(
            tmp_path,
            RUN
            + """
            await open(done({ engine: "mlx" }));
            return [buttons().length, el("#ltUseWhy").textContent, el("#ltUseWhy").hidden];
            """,
        )
        assert out[0] == 0 and out[2] is False
        assert "MLX has no context limit" in out[1] and "OptiQ" in out[1]

    def test_an_old_run_and_a_stale_run_offer_nothing(self, tmp_path):
        out = ui(
            tmp_path,
            RUN
            + """
            await open(done({ stale: true }));
            const stale = buttons().length;
            routes["/api/loadtest"] = () => view({ results: [done({ id: "old" }), done()] });
            await loadLoadTest();
            return [stale, buttons().length];
            """,
        )
        # The newest run offers its two passed sizes; the older one nothing.
        assert out == [0, 2]

    def test_the_line_goes_when_another_model_is_chosen(self, tmp_path):
        out = ui(
            tmp_path,
            RUN
            + """
            await open(done());
            const b = buttons()[0];
            await b.listeners.click({ preventDefault() {}, target: b }); await tick();
            const before = el("#ltUseSaved").textContent;
            setLoadTestModel("org/other");
            return [before !== "", el("#ltUseSaved").textContent];
            """,
        )
        assert out == [True, ""]

    def test_the_markup_has_the_status_lines(self):
        for ident in ("ltUseSaved", "ltUseWhy"):
            assert re.search(rf'id="{ident}"[^>]*role="status"', PAGE) or re.search(
                rf'role="status"[^>]*id="{ident}"', PAGE
            )

    def test_no_new_way_to_write_config(self):
        text = JS["loadtest.js"]
        assert "postSettings(" in text.split("async function useSize", 1)[1].split("\n}\n", 1)[0]
        assert "/api/config" not in text.split("async function useSize", 1)[1].split("\n}\n", 1)[0]


class TestLoadTestCards:
    def test_the_page_is_cards_not_one_panel(self):
        page = section('id="view-loadtest"', 'id="view-logs"')
        assert len(re.findall(r'<section class="panel|<div class="panel', page)) >= 4
        assert page.count('class="panel-head"') >= 3
        for ident in ("ltStartBtn", "ltCancelBtn", "ltEngine", "ltSizes", "ltResults", "ltCustom"):
            assert f'id="{ident}"' in page

    def test_old_words_are_gone(self):
        assert "Download page" not in PAGE and "Download page" not in JS["loadtest.js"]
        assert "Setup page" not in JS["server.js"]


LOGS = section('id="view-logs"', 'id="view-settings"')


@needs_node
class TestActivityLogs:
    def test_the_log_rows_are_text_never_markup(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/logs"] = () => ({ entries: [{ timestamp: "t1", action: "chat",
              model: "<i>m</i>", status: "failed", detail: "<b>bad</b>" }] });
            routes["/api/logs/app"] = () => ({ entries: [{ timestamp: "t2", level: "error",
              message: "<u>x</u>", extra: "<s>y</s>" }] });
            routes["/api/logs/files"] = () => ({ dir: "/d", files: [{ name: "<a>.log",
              size_h: "1 KB", modified: "now" }] });
            show(); el('#logFilter').value = 'all'; el('#appLogLevel').value = 'all';
            await loadLogs(); await tick();
            return [html("#logBody"), html("#appLogBody"), html("#logFileBody"),
              el("#logBody").children.length, el("#logTable").hidden, el("#logsEmpty").hidden];
            """,
        )
        for markup in out[:3]:
            assert "&lt;" in markup and not re.search(r"<(b|i|u|s|a)>", markup)
        assert out[3:] == [1, False, True]

    def test_start_js_has_no_innerhtml_for_data(self):
        assert "innerHTML" not in JS["start.js"]

    def test_the_old_header_buttons_moved_into_a_card(self):
        head = LOGS.split("</header>", 1)[0]
        for ident in ("logFilter", "refreshLogsBtn", "clearLogsBtn"):
            assert f'id="{ident}"' not in head
            assert f'id="{ident}"' in LOGS
        assert 'id="exportLogsBtn"' in head
        assert LOGS.count('class="panel') >= 3
        assert "↻" not in PAGE


class TestProjectsPanel:
    def test_no_old_border_or_text_check(self):
        css = CSS["projects.css"]
        assert "currentColor" not in css and "currentcolor" not in css
        assert "content:" not in css
        assert "TICK_SVG" in JS["projects.js"] and 'class="ico tick"' in JS["core.js"]

    def test_the_panel_is_a_card_with_a_title_and_spec_buttons(self):
        panel = section('id="projectPanel"', "</details>")
        assert "<summary>Project files (read only)</summary>" in panel
        assert "btn-ghost" in panel and 'class="btn btn-primary"' in panel
        assert re.search(r"\.project-panel \{[^}]*border-radius: 12px", CSS["projects.css"])


class TestTicksAndEmoji:
    def test_ticks_are_our_svg(self):
        for name in ("core.js", "models.js", "server.css", "projects.css"):
            text = JS.get(name) or CSS[name]
            assert "✓" not in text and "\\2713" not in text, name

    def test_no_emoji_or_check_glyph_anywhere_in_the_page_files(self):
        text = PAGE + "\n".join(JS.values()) + ALL_CSS
        assert not re.search("[\U0001f000-\U0001ffff\u2705\u2713\u2714\u2715\u2716]", text)


class TestStartConfirm:
    def test_the_step_is_a_card_with_a_grid_of_fields(self):
        step = section('id="startConfirm"', 'id="serverToolsWarn"')
        assert "settings-grid" in step
        assert re.search(r"\.start-confirm\s*\{[^}]*border: 1px solid var\(--line\)", ALL_CSS)
        assert re.search(r"\.start-confirm\s*\{[^}]*border-radius: 12px", ALL_CSS)


class TestClashes:
    def test_spec_numbers(self):
        assert re.search(r"\.title\s*\{[^}]*font-size: 18px", CSS["shell.css"])
        assert re.search(r"\.composer-card\s*\{[^}]*border-radius: 24px", CSS["chat.css"])
        for rule in (r"\.panel", r"\.card", r"\.tile"):
            found = re.search(rf"(?m)^{rule}\s*\{{[^}}]*border-radius: (\d+)px", ALL_CSS)
            assert found and found.group(1) == "12", rule
        assert "--bg: #f9f9f9" in CSS["style.css"] or "--bg:#f9f9f9" in CSS["style.css"]
        assert re.search(r"--rail-w:\s*52px|width: 52px", CSS["shell.css"] + CSS["style.css"])
        assert "232px" in CSS["shell.css"] + CSS["style.css"]

    def test_one_tile_rule(self):
        assert len(re.findall(r"(?m)^\.tile\s*\{", ALL_CSS)) == 1

    def test_tools_stay_in_the_overview_panel(self):
        assert 'id="view-tools"' not in PAGE and 'data-view="tool"' not in PAGE
        overview = section('id="view-server"', 'id="view-config"')
        assert 'id="toolGrid"' in overview
