"""Row 1844, group A3: tool cards (F08 grid, search, show all; F09 copy text only; F10 dot)."""

from __future__ import annotations

import re
import stat
from pathlib import Path

from test_row888_891_ui import CONNECT
from test_ui_behaviour import needs_node, run

import feature_routes as routes

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "ui" / "index.html").read_text("utf-8")
CONNECT_JS = (ROOT / "ui" / "connect.js").read_text("utf-8")

# Names already in the app today; any other card is generic, by protocol.
KNOWN = {"Claude Code", "DeepSeek Harness"}

WALK = """
const flat = (n, out = []) => { out.push(n); (n.children || []).forEach((c) => flat(c, out)); return out; };
const words = (n) => flat(n).map((x) => x._text || "").join(" ");
const grid = () => document.querySelector("#toolGrid").children;
const titles = () => [...grid()].map((c) => c.dataset.title);
const press = (card, cls) => flat(card).find((x) => x.className.includes(cls));
const optiqUp = { engine: "optiq", anthropic: true, port: 8080 };
"""


def _exe(folder: Path, name: str) -> None:
    path = folder / name
    path.write_text("#!/bin/sh\n", "utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class TestInstalledProbe:
    def test_a_program_on_the_path_is_installed(self, tmp_path):
        _exe(tmp_path, "claude")
        assert routes.installed_tools([str(tmp_path)]) == {"claude-code": True}

    def test_a_missing_program_is_not_installed(self, tmp_path):
        assert routes.installed_tools([str(tmp_path)]) == {"claude-code": False}

    def test_a_folder_with_the_name_is_not_a_program(self, tmp_path):
        (tmp_path / "claude").mkdir()
        assert routes.installed_tools([str(tmp_path)]) == {"claude-code": False}

    def test_the_route_is_read_only_and_listed(self, app_module):
        assert "/api/tools" in routes.GET_ROUTES
        code, answer = routes.handle_get(app_module, "/api/tools")
        assert code == 200 and set(answer["installed"]) == {"claude-code"}
        assert "/api/tools" not in routes.POST_ROUTES


class TestPage:
    def test_has_the_grid_the_search_and_the_show_all_button(self):
        for ident in ("toolGrid", "toolSearch", "toolMore", "toolEmpty"):
            assert f'id="{ident}"' in HTML
        assert len(re.findall(r'id="toolGrid"', HTML)) == 1

    def test_ids_are_unique(self):
        ids = re.findall(r'\sid="([^"]+)"', HTML)
        assert len(ids) == len(set(ids))

    def test_no_file_is_written_into_another_tool(self):
        assert not re.search(r"\b(writeFile|open\(|fs\.|shutil\.copy)", CONNECT_JS)
        assert "does not change any other app's settings" in " ".join(HTML.split())

    def test_cards_never_use_markup_strings(self):
        card_code = CONNECT_JS.split("/* tool cards */", 1)[1]
        assert "innerHTML" not in card_code and "setHTML" not in card_code

    def test_only_tools_already_in_the_app_are_named(self):
        titles = set(re.findall(r'title:\s*"([^"]+)"', CONNECT_JS.split("/* tool cards */", 1)[1]))
        generic = {t for t in titles if t not in KNOWN}
        assert generic and all("style" in t or "OpenAI" in t or "Anthropic" in t for t in generic)
        assert titles >= KNOWN


@needs_node
class TestCards:
    def test_a_card_has_icon_title_text_and_a_copy_button(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const card = grid()[0];
return [flat(card).some((x) => x.tag === "svg"), card.dataset.title,
  words(card), press(card, "tool-copy")._text];""",
        )
        has_icon, title, text, button = out
        assert has_icon is True and title == "Claude Code"
        assert "Coding agent" in text and button == "Copy setup"

    def test_four_cards_first_and_show_all_reveals_the_rest(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const first = grid().length;
const label = document.querySelector("#toolMore")._text;
document.querySelector("#toolMore").listeners.click();
return [first, label, grid().length, document.querySelector("#toolMore")._text];""",
        )
        first, label, total, after = out
        assert first == 4 and "Show all" in label and total > first and "fewer" in after.lower()

    def test_search_filters_by_title_and_text_and_says_when_empty(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const box = document.querySelector("#toolSearch");
box.value = "anthropic"; box.listeners.input();
const anth = titles();
box.value = "zzzz"; box.listeners.input();
const none = [grid().length, document.querySelector("#toolEmpty").hidden];
box.value = ""; box.listeners.input();
return [anth, none, document.querySelector("#toolEmpty").hidden];""",
        )
        anth, none, back = out
        assert anth and all("Anthropic" in t or t == "Claude Code" for t in anth)
        assert none == [0, False] and back is True

    def test_a_search_hit_beyond_the_first_four_is_found_without_show_all(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const box = document.querySelector("#toolSearch");
box.value = "editor"; box.listeners.input();
return titles();""",
        )
        assert out == ["Code editor plugin, OpenAI style"]

    def test_only_claude_code_and_deepseek_harness_are_named(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
document.querySelector("#toolMore").listeners.click();
return titles();""",
        )
        named = [t for t in out if t in KNOWN]
        assert named == ["Claude Code", "DeepSeek Harness"]
        assert all(t in KNOWN or "style" in t for t in out)

    def test_copy_setup_copies_that_tools_text_and_writes_no_file(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
const wrote = [];
navigator.clipboard = { writeText: async (t) => { wrote.push(t); } };
draw(live(optiqUp));
await press(grid()[0], "tool-copy").listeners.click();
await press(grid()[2], "tool-copy").listeners.click();
return [wrote, calls.filter((c) => c.opts?.method === "POST").map((c) => c.path),
  document.querySelector("#toast")._text];""",
        )
        wrote, posts, toast = out
        assert "ANTHROPIC_BASE_URL=http://127.0.0.1:8080" in wrote[0] and wrote[0].endswith(
            "claude"
        )
        assert "Base URL: http://127.0.0.1:8080/v1" in wrote[1]
        assert posts == [] and toast == "Setup copied"

    def test_generic_anthropic_text_has_no_launcher_line(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
const wrote = [];
navigator.clipboard = { writeText: async (t) => { wrote.push(t); } };
draw(live(optiqUp));
const card = [...grid()].find((c) => c.dataset.title === "Chat client, Anthropic style");
await press(card, "tool-copy").listeners.click();
return wrote;""",
        )
        assert "ANTHROPIC_BASE_URL" in out[0] and not out[0].rstrip().endswith("claude")

    def test_a_card_that_has_no_text_to_copy_is_disabled_and_says_why(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live());
const claude = grid()[0];
const dsh = [...grid()].find((c) => c.dataset.title === "DeepSeek Harness");
return [press(claude, "tool-copy").disabled, words(claude), press(dsh, "tool-copy").disabled,
  words(dsh)];""",
        )
        claude_off, claude_words, dsh_off, dsh_words = out
        assert claude_off is True and "OptiQ" in claude_words
        assert dsh_off is True and "context" in dsh_words.lower()

    def test_deepseek_harness_copy_waits_for_the_users_context_window(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const dsh = () => [...grid()].find((c) => c.dataset.title === "DeepSeek Harness");
const before = press(dsh(), "tool-copy").disabled;
document.querySelector("#dshContext").value = "65536";
document.querySelector("#dshContext").listeners.input();
return [before, press(dsh(), "tool-copy").disabled];""",
        )
        assert out == [True, False]

    def test_user_text_in_the_search_is_never_parsed_as_markup(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
draw(live(optiqUp));
const box = document.querySelector("#toolSearch");
box.value = "<img src=x onerror=alert(1)>"; box.listeners.input();
return [grid().length, document.querySelector("#toolGrid").innerHTML];""",
        )
        assert out[0] == 0 and "<img" not in out[1]


@needs_node
class TestInstalledDot:
    def test_the_dot_follows_what_the_app_found(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
respond = (path) => Promise.resolve({ ok: true, json: async () =>
  ({ installed: { "claude-code": true } }) });
draw(live(optiqUp));
await loadTools();
draw(live(optiqUp));
const card = grid()[0];
const dot = press(card, "tool-dot");
return [dot.className, dot.attrs["aria-label"], calls.some((c) => c.path === "/api/tools")];""",
        )
        cls, label, asked = out
        assert "on" in cls and label == "Installed" and asked is True

    def test_not_found_is_a_grey_dot_and_a_card_without_a_probe_has_none(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
respond = () => Promise.resolve({ ok: true, json: async () =>
  ({ installed: { "claude-code": false } }) });
draw(live(optiqUp));
await loadTools();
draw(live(optiqUp));
const claude = press(grid()[0], "tool-dot");
const generic = [...grid()].filter((c) => !["Claude Code"].includes(c.dataset.title))
  .map((c) => !!press(c, "tool-dot"));
return [claude.className, claude.attrs["aria-label"], generic];""",
        )
        cls, label, generic = out
        assert "on" not in cls.split() and label == "Not found on this Mac"
        assert generic and not any(generic)

    def test_a_failed_probe_shows_no_dot_at_all(self, tmp_path):
        out = run(
            tmp_path,
            CONNECT
            + WALK
            + """
respond = () => Promise.reject(new Error("down"));
draw(live(optiqUp));
await loadTools();
draw(live(optiqUp));
return !!press(grid()[0], "tool-dot");""",
        )
        assert out is False
