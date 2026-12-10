"""Row 1934 (G1): sidebar chats, search dialog, rail New chat, model pill, tokens, leftovers."""

from __future__ import annotations

import re

from test_ui_behaviour import ROOT, needs_node, run
from ui_files import page_styles

UI = ROOT / "ui"
PAGE = (UI / "index.html").read_text(encoding="utf-8")
HISTORY = (UI / "history.js").read_text(encoding="utf-8")
CSS = {name: (UI / name).read_text(encoding="utf-8") for name in page_styles()}
ALL_CSS = "\n".join(CSS.values())
ALL_JS = "\n".join(p.read_text(encoding="utf-8") for p in UI.glob("*.js"))
ID = "0" * 32


def tag(element_id: str) -> str:
    found = re.search(rf'<[a-z]+[^>]*\bid="{element_id}"[^>]*>', PAGE)
    assert found, f"no element with id {element_id}"
    return found.group(0)


def section(start: str, end: str) -> str:
    return PAGE.split(start, 1)[1].split(end, 1)[0]


HELPERS = r"""
const el = (s) => document.querySelector(s);
wire();
state.chatStatus = "ready";
const ID = "0".repeat(32);
const summary = (n, over = {}) => ({ id: `${n}`.repeat(32), title: `Chat ${n}`, created: 1,
  updated: 5, model: "org/custom", project_id: null, count: 2, ...over });
let routes = {};
respond = (p, o) => routes[p.split("?")[0]]
  ? Promise.resolve({ ok: true, json: async () => routes[p.split("?")[0]](o) })
  : new Promise(() => {});
const bodies = (path) => calls.filter((c) => c.path === path).map((c) => JSON.parse(c.opts.body));
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
const click = async (node) => { await node.listeners.click({ preventDefault() {}, target: node });
  await tick(); };
const key = (selector, k, extra = {}) => { const e = { key: k, prevented: false, isComposing: false,
  preventDefault() { this.prevented = true; }, ...extra };
  el(selector).listeners.keydown(e); return e.prevented; };
const press = (k) => { const e = { key: k, metaKey: true, ctrlKey: false, altKey: false,
  shiftKey: false, isComposing: false, repeat: false, preventDefault() {} };
  document.listeners.keydown(e); };
const rows = (s) => el(s).children.map((li) => li.children);
"""


def ui(tmp_path, scenario):
    return run(tmp_path, HELPERS + scenario)


class TestSidebarMarkup:
    def test_chats_are_listed_under_workspace_without_a_toggle(self):
        side = section(
            'data-section="workspace" role="group"', 'data-section="server" role="group"'
        )
        for gone in (
            "historyBtn",
            "historyClose",
            "historyQuery",
            "historySearchBtn",
            "historyClear",
        ):
            assert f'id="{gone}"' not in PAGE
        assert 'data-view="chat"' not in side  # the duplicate "Chat" row
        assert 'id="newChatBtn"' in side and 'id="searchRowBtn"' in side
        assert 'id="historyList"' in side
        assert not re.search(r"\shidden[\s>]", tag("historyPanel"))

    def test_the_search_row_shows_its_key(self):
        row = section('id="searchRowBtn"', "</button>")
        assert "Search" in row and "&#8984;K" in row

    def test_save_history_and_delete_all_live_in_general(self):
        general = section('id="view-settings"', 'id="view-files"')
        for part in ("historySave", "historyDeleteAll", "historyNote"):
            assert f'id="{part}"' in general
        side = section(
            'data-section="workspace" role="group"', 'data-section="server" role="group"'
        )
        for part in ("historySave", "historyDeleteAll"):
            assert f'id="{part}"' not in side

    def test_a_native_dialog_holds_the_search(self):
        assert re.search(r'<dialog[^>]*id="searchDialog"', PAGE)
        dialog = section('id="searchDialog"', "</dialog>")
        assert 'role="combobox"' in dialog and 'id="chatSearchResults"' in dialog
        assert 'role="listbox"' in dialog and 'role="status"' in dialog

    def test_the_rail_has_a_new_chat_button(self):
        rail = section('<nav class="rail"', "</nav>")
        assert 'id="railNewChat"' in rail and 'aria-label="New chat"' in rail

    def test_results_are_built_by_dom_calls_only(self):
        body = HISTORY.split("function openSearch", 1)[1]
        assert "innerHTML" not in body and "insertAdjacentHTML" not in body


@needs_node
class TestSidebarList:
    def test_the_list_loads_when_the_chat_screen_shows(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chats"] = () => ({ chats: [summary(1), summary(2)], broken: [] });
            showView("server"); showView("chat"); await tick();
            return rows("#historyList").map((p) => p[0].textContent);
            """,
        )
        assert out == ["Chat 1", "Chat 2"]

    def test_a_row_opens_its_chat_and_keeps_rename_and_delete(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chats"] = () => ({ chats: [summary(1)], broken: [] });
            routes["/api/chats/get"] = () => ({ ...summary(1), messages: [], system: "", settings: {} });
            showView("chat"); await tick();
            const parts = rows("#historyList")[0];
            const labels = parts.filter((p) => p.tag === "button").map((p) => p.attrs["aria-label"]);
            await click(parts[0]);
            return { labels, got: calls.some((c) => c.path.startsWith("/api/chats/get")) };
            """,
        )
        assert out["labels"] == [
            "Open chat: Chat 1",
            "Rename chat: Chat 1",
            "Delete chat: Chat 1",
            "More for chat: Chat 1",
        ]
        assert out["got"]


@needs_node
class TestSearchDialog:
    OPEN = """
        routes["/api/chats"] = () => ({ chats: [summary(1), summary(2, { title: "<b>x</b>" })], broken: [] });
        routes["/api/chats/search"] = () => ({ chats: [summary(3, { title: "Cats" })], broken: [] });
        routes["/api/chats/get"] = () => ({ ...summary(1), messages: [], system: "", settings: {} });
        const dlg = el("#searchDialog"); let modal = 0, closed = 0;
        dlg.showModal = () => { modal += 1; dlg.attrs.open = ""; };
        dlg.close = () => { closed += 1; delete dlg.attrs.open; };
        el("#searchRowBtn").focus();
        await click(el("#searchRowBtn"));
    """

    def test_the_row_opens_it_with_the_field_focused_and_chats_listed(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN
            + """
            return { modal, focus: document.activeElement.selector,
              items: rows("#chatSearchResults").map((p) => p.map((c) => c.textContent)),
              writes: el("#chatSearchResults").writes, role: rows("#chatSearchResults")[0][0] && 1 };
            """,
        )
        assert out["modal"] == 1 and out["focus"] == "#chatSearchInput"
        assert out["items"][0][0] == "Chat 1" and out["items"][1][0] == "<b>x</b>"
        assert out["writes"] == 0  # no innerHTML for chat text

    def test_typing_asks_the_existing_search_route(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN
            + """
            el("#chatSearchInput").value = " cats ";
            el("#chatSearchInput").listeners.input();
            await tick(400);
            return { sent: bodies("/api/chats/search"),
              items: rows("#chatSearchResults").map((p) => p[0].textContent) };
            """,
        )
        assert out["sent"] == [{"query": "cats"}] and out["items"] == ["Cats"]

    def test_arrows_move_enter_opens_and_focus_leaves_the_dialog(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN
            + """
            const picked = () => el("#chatSearchResults").children.findIndex(
              (li) => li.attrs["aria-selected"] === "true");
            const first = picked();
            const down = key("#chatSearchInput", "ArrowDown");
            const second = picked();
            const active = el("#chatSearchInput").attrs["aria-activedescendant"];
            const wrap = key("#chatSearchInput", "ArrowDown");
            const wrapped = picked();
            key("#chatSearchInput", "ArrowUp");
            const back = picked();
            key("#chatSearchInput", "Enter"); await tick();
            return { first, second, wrapped, back, down, active, closed, view: state.view,
              id: el("#chatSearchResults").children[1].attrs.id,
              got: calls.filter((c) => c.path.startsWith("/api/chats/get")).map((c) => c.path) };
            """,
        )
        assert [out["first"], out["second"], out["wrapped"], out["back"]] == [0, 1, 0, 1]
        assert out["down"] and out["active"] == out["id"] and out["closed"] == 1
        assert out["got"] == [f"/api/chats/get?id={'2' * 32}"] and out["view"] == "chat"

    def test_escape_closes_and_returns_the_focus(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN
            + """
            const stopped = key("#searchDialog", "Escape");
            return { stopped, closed, focus: document.activeElement.selector, open: "open" in el("#searchDialog").attrs };
            """,
        )
        assert out == {"stopped": True, "closed": 1, "focus": "#searchRowBtn", "open": False}

    def test_tab_stays_inside_and_a_click_on_the_backdrop_closes(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN
            + """
            const held = key("#chatSearchInput", "Tab");
            const shift = key("#chatSearchInput", "Tab", { shiftKey: true });
            const inside = document.activeElement.selector;
            await el("#searchDialog").listeners.click({ target: {} });
            const stays = closed;
            await el("#searchDialog").listeners.click({ target: el("#searchDialog") });
            return { held, shift, inside, stays, closed };
            """,
        )
        assert out == {
            "held": True,
            "shift": True,
            "inside": "#chatSearchInput",
            "stays": 0,
            "closed": 1,
        }

    def test_command_k_opens_and_a_second_press_closes(self, tmp_path):
        out = ui(
            tmp_path,
            self.OPEN.replace('await click(el("#searchRowBtn"));', "")
            + """
            press("k"); await tick(); const one = [modal, closed];
            press("k"); await tick();
            return [one, [modal, closed]];
            """,
        )
        assert out == [[1, 0], [1, 1]]

    def test_the_old_panel_function_is_gone_from_the_shortcut(self, tmp_path):
        assert 'showChatPanel("history")' not in (UI / "settings.js").read_text("utf-8")


@needs_node
class TestRailNewChat:
    def test_the_rail_button_starts_a_new_chat_from_any_screen(self, tmp_path):
        out = ui(
            tmp_path,
            """
            state.messages = [{ role: "user", content: "hi" }];
            showView("server");
            await click(el("#railNewChat"));
            return [state.view, state.messages.length];
            """,
        )
        assert out == ["chat", 0]


class TestOlderControlsStayReachable:
    def test_rename_form_and_status_are_still_in_the_list_panel(self):
        panel = section('id="historyPanel"', 'data-section="server" role="group"')
        for part in (
            "renameForm",
            "renameInput",
            "renameSaveBtn",
            "historyStatus",
            "historyBroken",
        ):
            assert f'id="{part}"' in panel


PILL = """
const srv = (over = {}) => ({ running: true, ready: true, load_failed: false, starting: false,
  repos: ["org/a", "org/b"], repo: "org/a", endpoint: "e", lines: [], tool_support: {}, ...over });
const show = (server) => render(snap({ server }));
const menu = () => el("#chatModelMenu");
const opts = () => menu().children;
const open = async () => { await click(el("#chatModelBtn")); };
const pick = (o) => menu().listeners.click({ target: o, preventDefault() {} });
"""


class TestModelPillMarkup:
    def test_a_button_and_a_listbox_replace_the_visible_select(self):
        button = tag("chatModelBtn")
        assert 'aria-haspopup="listbox"' in button and 'aria-expanded="false"' in button
        assert 'aria-controls="chatModelMenu"' in button
        menu = tag("chatModelMenu")
        assert 'role="listbox"' in menu and re.search(r"\shidden[\s>]", menu)
        # the select stays as the value store, out of sight and out of the tab order
        assert re.search(r"\shidden[\s>]", tag("chatModelSelect"))
        assert "<select" not in section('id="chatModelBtn"', 'id="chatSettingsBtn"').replace(
            tag("chatModelSelect"), ""
        )

    def test_the_button_has_a_dot_a_name_and_a_chevron(self):
        row = section('id="chatModelBtn"', "</button>")
        assert 'id="chatModelDot"' in row and 'id="chatModelName"' in row
        assert "<svg" in row and "&#" not in row

    def test_the_pill_is_a_pill(self):
        assert re.search(r"\.model-pill\s*\{[^}]*border-radius:\s*999px", ALL_CSS)
        assert "#chatModelMenu" in ALL_CSS or ".model-menu" in ALL_CSS


@needs_node
class TestModelPill:
    def test_the_menu_lists_the_served_models_and_the_button_names_the_choice(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv());
            return { names: opts().map((o) => o.textContent), name: el("#chatModelName").textContent,
              picked: opts().map((o) => o.attrs["aria-selected"]), off: el("#chatModelBtn").disabled };
            """,
        )
        assert out["names"] == ["org/a", "org/b"] and out["name"] == "org/a"
        assert out["picked"] == ["true", "false"] and out["off"] is False

    def test_an_unchanged_poll_does_not_rebuild_the_menu(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv()); const first = opts().slice();
            show(srv()); show(srv());
            const same = opts().every((o, i) => o === first[i]);
            show(srv({ repos: ["org/a", "org/c"] }));
            return { same, after: opts().map((o) => o.textContent) };
            """,
        )
        assert out == {"same": True, "after": ["org/a", "org/c"]}

    def test_the_button_opens_and_closes_the_menu(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv()); const shut = menu().hidden;
            await open(); const opened = [menu().hidden, el("#chatModelBtn").attrs["aria-expanded"]];
            await open();
            return { shut, opened, again: [menu().hidden, el("#chatModelBtn").attrs["aria-expanded"]] };
            """,
        )
        assert out == {"shut": True, "opened": [False, "true"], "again": [True, "false"]}

    def test_choosing_a_model_sets_the_store_and_the_mode_line(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv()); await open();
            pick(opts()[1]);
            return { value: el("#chatModelSelect").value, chosen: state.chatModel,
              closed: menu().hidden, name: el("#chatModelName").textContent,
              focus: document.activeElement === el("#chatModelBtn") };
            """,
        )
        assert out["value"] == out["chosen"] == "org/b" and out["closed"] is True
        assert out["name"] == "org/b" and out["focus"] is True

    def test_the_keyboard_moves_picks_and_escapes(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv());
            const k = (node, name) => { const e = { key: name, prevented: false,
              preventDefault() { this.prevented = true; } }; node.listeners.keydown(e); return e; };
            const opened = k(el("#chatModelBtn"), "ArrowDown").prevented;
            const first = document.activeElement === opts()[0];
            k(menu(), "ArrowDown"); const second = document.activeElement === opts()[1];
            k(menu(), "Enter");
            const picked = el("#chatModelSelect").value;
            await open(); k(menu(), "Escape");
            return { opened, first, second, picked, shut: menu().hidden,
              back: document.activeElement === el("#chatModelBtn") };
            """,
        )
        assert out == {
            "opened": True,
            "first": True,
            "second": True,
            "picked": "org/b",
            "shut": True,
            "back": True,
        }

    def test_leaving_the_menu_closes_it(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv()); await open();
            const wrap = el("#chatModelPick");
            wrap.listeners.focusout({ relatedTarget: null });
            return menu().hidden;
            """,
        )
        assert out is True

    def test_no_server_disables_the_button_and_says_why(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv({ running: false, ready: false, repos: [] }));
            return { off: el("#chatModelBtn").disabled, name: el("#chatModelName").textContent,
              menu: menu().hidden, dot: el("#chatModelDot").className };
            """,
        )
        assert out["off"] is True and out["name"] == "No model served" and out["menu"] is True
        assert "dot-warn" in out["dot"]

    def test_ready_is_told_by_the_dot_not_by_text(self, tmp_path):
        out = ui(
            tmp_path,
            PILL
            + """
            show(srv()); const ready = [el("#chatModelDot").className, el("#chatState").classList.contains("quiet")];
            show(srv({ ready: false, starting: true }));
            return { ready, starting: el("#chatState").classList.contains("quiet") };
            """,
        )
        assert "dot-ok" in out["ready"][0] and out["ready"][1] is True
        assert out["starting"] is False


def css_rule(selector: str) -> str:
    found = re.search(rf"(?:^|\n|\}})\s*{re.escape(selector)}\s*\{{([^}}]*)\}}", ALL_CSS)
    assert found, f"no CSS rule for {selector}"
    return " ".join(found.group(1).split())


class TestTokens:
    def test_title_is_18_and_cards_are_12(self):
        assert "font-size: 18px" in css_rule(".title")
        assert "border-radius: 12px" in css_rule(".card")
        assert "border-radius: 12px" in css_rule(".panel")
        assert "border-radius: 24px" in css_rule(".composer-card")
        assert "border-radius: 14px" in css_rule(".sidebar")  # the spec keeps the panel at 14

    def test_the_resize_handle_takes_no_room_of_its_own(self):
        rule = css_rule(".side-resize")
        assert "flex: 0 0 0" in rule or "width: 0" in rule
        assert ".side-resize::before" in ALL_CSS  # the grab area is a pseudo element

    def test_the_chat_column_is_768_at_1080(self):
        # 52 rail + 8 inset + 232 sidebar + a zero-width handle leaves 788 for the page.
        page = 1080 - 52 - 8 - 232
        for name in (".chat-dock", ".chat-gate"):
            assert "calc(100% - 20px)" in css_rule(name) or "calc(100% - 20px)" in ALL_CSS
        assert re.search(r"\.chat-mode, \.chat-gate[^{]*\{[^}]*calc\(100% - 20px\)", ALL_CSS)
        assert "padding: 16px 10px 8px" in css_rule(".chat-scroll")
        assert "max-width: 768px" in css_rule("#messages")
        assert page - 2 * 10 == 768

    def test_one_tile_rule_and_one_side_sub_rule(self):
        assert len(re.findall(r"(?m)^\.tile \{", ALL_CSS)) == 1
        assert len(re.findall(r"(?m)^\.tile-value \{", ALL_CSS)) == 1
        assert len(re.findall(r"(?m)^\.side-sub \{", ALL_CSS)) == 1
        assert "var(--mono)" in css_rule(".tile-value")
        assert "border-radius: 12px" in css_rule(".tile")


MODELS_JS = (UI / "models.js").read_text(encoding="utf-8")
SERVER_JS = (UI / "server.js").read_text(encoding="utf-8")
LOADTEST_JS = (UI / "loadtest.js").read_text(encoding="utf-8")


def stray_symbols(text: str) -> list[str]:
    """Emoji, arrows and dingbats a button or an empty state should draw as SVG instead."""
    return [
        c
        for c in text
        if ord(c) >= 0x1F000
        or 0x2190 <= ord(c) <= 0x21FF
        or 0x2900 <= ord(c) <= 0x297F
        or 0x2B00 <= ord(c) <= 0x2BFF
    ]


class TestOwnIcons:
    def test_no_emoji_or_arrow_glyphs_in_the_page_or_the_model_cards(self):
        body = "\n".join(ln for ln in PAGE.splitlines() if not ln.strip().startswith("<!--"))
        assert stray_symbols(body) == []
        assert stray_symbols(MODELS_JS) == []

    def test_every_empty_state_mark_is_an_svg(self):
        marks = re.findall(r'<div class="empty-mark">(.*?)</div>', PAGE, re.S)
        assert len(marks) >= 4 and all("<svg" in m for m in marks)

    def test_refresh_buttons_use_our_button_with_an_icon(self):
        for ident in ("refreshModelsBtn", "refreshLogsBtn", "reqRefresh", "refreshLogFiles"):
            button = section(f'id="{ident}"', "</button>")
            assert "<svg" in button and "Refresh" in button
        export = section('id="exportLogsBtn"', "</button>")
        assert "<svg" in export and "Export diagnostics" in export

    @needs_node
    def test_a_model_path_row_has_an_svg_and_the_path_as_text(self, tmp_path):
        out = ui(
            tmp_path,
            """
            const m = { repo: "org/custom", path: "/c/<b>x</b>", size_h: "1 GB", installed: true };
            return folderRow(m.path);
            """,
        )
        assert out.startswith("<svg") and "/c/&lt;b&gt;x&lt;/b&gt;" in out and "<b>" not in out


class TestWording:
    def test_the_old_page_names_are_gone(self):
        assert "Download page" not in PAGE + LOADTEST_JS
        assert "Setup page" not in SERVER_JS
        assert "Get one on the Models page" in LOADTEST_JS
        assert "Get one on the Models page" in PAGE
        assert "<b>Download</b>" not in PAGE


class TestGeneralRows:
    def test_update_and_runtime_panels_are_rows_inside_general(self):
        general = section('id="view-settings"', "</section>")
        for ident in (
            "setAppVersion",
            "appUpdatePanel",
            "ftUpdateBtn",
            "planBtn",
            "installBtn",
            "setMlx",
            "setMlxLm",
            "setHf",
            "setupHint",
            "installLog",
            "appUpdateSha",
        ):
            assert f'id="{ident}"' in general, ident
        assert 'class="panel"' not in general and "kv-row" not in general
        assert re.search(r"\shidden[\s>]", tag("appUpdatePanel")) and "set-card" in tag(
            "appUpdatePanel"
        )


def test_scripts_use_only_what_a_real_browser_has():
    """The node stub gives .children an array and nodes an .attrs map; a browser has neither."""
    found = re.findall(r"\.children\.(?:forEach|map|find|indexOf|filter|some|every)\b", ALL_JS)
    assert found == []
    assert not re.search(r"\.attrs\[", ALL_JS)


def test_general_note_points_to_settings():
    assert "under History" not in HISTORY
