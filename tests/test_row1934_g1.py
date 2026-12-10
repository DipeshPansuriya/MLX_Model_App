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
        assert out["labels"] == ["Open chat: Chat 1", "Rename chat: Chat 1", "Delete chat: Chat 1"]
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


def test_general_note_points_to_settings():
    assert "under History" not in HISTORY
