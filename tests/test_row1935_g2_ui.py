"""Row 1935 (G2): message actions, pinned chats and folders in the page. ui/*.js under node."""

from __future__ import annotations

import re

from test_ui_behaviour import ROOT, needs_node, run

UI = ROOT / "ui"
PAGE = (UI / "index.html").read_text(encoding="utf-8")
CHAT_JS = (UI / "chat.js").read_text(encoding="utf-8")
HISTORY_JS = (UI / "history.js").read_text(encoding="utf-8")
CSS = (UI / "chat.css").read_text(encoding="utf-8")

HELPERS = r"""
const el = (s) => document.querySelector(s);
for (const s of ["#chatSettingsPanel", "#renameForm"]) el(s).hidden = true;
wire();
state.chatStatus = "ready";
el("#chatModelSelect").value = "org/custom";
const ID = "0".repeat(32);
const FOLDER = "f".repeat(32);
const summary = (over = {}) => ({ id: ID, title: "First", created: 1, updated: 5,
  model: "org/custom", project_id: null, count: 2, pinned: false, folder_id: null, ...over });
const stream = (done, token = "ok") => { let sent = false;
  const text = `event: token\ndata: ${JSON.stringify(token)}\n\n`
    + `event: done\ndata: ${JSON.stringify(done)}\n\n`;
  return Promise.resolve({ ok: true, body: { getReader: () => ({ read: async () => sent
    ? { done: true } : (sent = true, { done: false, value: new TextEncoder().encode(text) }) }) } });
};
let routes = {};
respond = (p, o) => routes[p.split("?")[0]] ? routes[p.split("?")[0]](o) : new Promise(() => {});
const bodies = (path) => calls.filter((c) => c.path === path).map((c) => JSON.parse(c.opts.body));
const say = async (text) => { el("#input").value = text; await sendMessage(); };
const tick = () => new Promise((r) => setTimeout(r, 0));
const click = async (node) => { await node.listeners.click({ preventDefault() {} }); await tick(); };
const keydown = (node, key) => { const e = { key, prevented: false, isComposing: false,
  preventDefault() { this.prevented = true; } }; node.listeners.keydown(e); return e.prevented; };
const msgs = () => el("#messages").children;
const bar = (m) => m.children.find((c) => c.className === "msg-actions");
const labels = (m) => bar(m).children.map((b) => b.attrs["aria-label"]);
const act = (m, label) => bar(m).children.find((b) => b.attrs["aria-label"] === label);
const live = () => { let n = 0; routes["/api/chat"] = () => stream({ chat: summary({ updated: 5 + n++ }) });
  routes["/api/chats"] = () => reply({ chats: [], broken: [], folders: [] }); };
const ok = (body = {}) => () => reply(body);
"""


def ui(tmp_path, scenario):
    return run(tmp_path, HELPERS + scenario)


@needs_node
class TestMessageActions:
    def test_each_saved_turn_has_its_actions_and_only_the_last_reply_regenerates(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live();
            await say("a"); await say("b");
            const [u1, r1, u2, r2] = msgs();
            return {
              user: labels(u2), reply: labels(r2),
              liveClass: [u1, r1, u2, r2].map((m) => m.classList.contains("msg-live")),
              regen: [r1, r2].map((m) => m.children.find((c) => c.className === "msg-actions")
                .children.find((b) => b.attrs["aria-label"] === "Make this reply again").hidden),
            };
            """,
        )
        assert out["user"] == ["Copy message", "Use this message again", "Edit message",
                               "Delete this question and reply"]  # fmt: skip
        assert out["reply"] == ["Copy message", "Make this reply again",
                                "Delete this question and reply"]  # fmt: skip
        assert out["liveClass"] == [True] * 4
        assert out["regen"] == [True, False]

    def test_the_send_button_still_sends_what_was_typed(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live();
            el("#input").value = "typed";
            await click(el("#sendBtn"));
            return bodies("/api/chat").map((b) => b.messages[0].content);
            """,
        )
        assert out == ["typed"]

    def test_regenerate_cuts_the_saved_chat_then_asks_again_with_the_same_question(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); routes["/api/chats/cut"] = ok(summary({ updated: 9, count: 0 }));
            await say("a");
            await click(act(msgs()[1], "Make this reply again"));
            return { cut: bodies("/api/chats/cut"), sent: bodies("/api/chat"), n: msgs().length,
                     ref: state.chatRef };
            """,
        )
        assert out["cut"] == [{"id": "0" * 32, "updated": 5, "index": 0, "count": 2}]
        _, again = out["sent"]
        assert again["messages"] == [{"role": "user", "content": "a"}]
        assert again["save"] == {"id": "0" * 32, "updated": 9}
        assert out["n"] == 2 and out["ref"]["id"] == "0" * 32

    def test_edit_opens_an_editor_and_cancel_returns_the_focus(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); await say("a");
            const user = msgs()[0];
            const edit = act(user, "Edit message");
            await click(edit);
            const box = user.children.find((c) => c.className === "msg-edit");
            const [area, row] = box.children;
            const opened = { tag: area.tag, value: area.value, buttons: row.children.map((b) => b.textContent) };
            await click(row.children[1]);
            return { opened, gone: !user.children.some((c) => c.className === "msg-edit"
              && !c.removed), focus: document.activeElement === edit, calls: calls.length };
            """,
        )
        assert out["opened"] == {
            "tag": "textarea",
            "value": "a",
            "buttons": ["Send again", "Cancel"],
        }
        assert out["gone"] and out["focus"]

    def test_edit_send_replaces_the_later_reply_and_sends_the_new_text(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); routes["/api/chats/cut"] = ok(summary({ updated: 9, count: 0 }));
            await say("a"); await say("b");
            const user = msgs()[2];
            await click(act(user, "Edit message"));
            const box = user.children.find((c) => c.className === "msg-edit");
            box.children[0].value = "  b edited ";
            await click(box.children[1].children[0]);
            const sent = bodies("/api/chat");
            return { cut: bodies("/api/chats/cut"), last: sent[sent.length - 1],
                     shown: msgs().map((m) => m._raw) };
            """,
        )
        assert out["cut"] == [{"id": "0" * 32, "updated": 6, "index": 2, "count": 4}]
        assert [m["content"] for m in out["last"]["messages"]] == ["a", "ok", "b edited"]
        assert out["shown"] == ["a", "ok", "b edited", "ok"]

    def test_an_empty_edit_is_refused_and_nothing_is_sent(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); await say("a");
            const user = msgs()[0];
            await click(act(user, "Edit message"));
            const box = user.children.find((c) => c.className === "msg-edit");
            box.children[0].value = "   ";
            const before = calls.length;
            await click(box.children[1].children[0]);
            return { more: calls.length - before, toasts: toasts.length };
            """,
        )
        assert out["more"] == 0

    def test_delete_asks_first_then_removes_one_exchange(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); routes["/api/chats/remove"] = ok(summary({ updated: 9, count: 2 }));
            await say("a"); await say("b");
            confirm = () => false;
            await click(act(msgs()[0], "Delete this question and reply"));
            const refused = { calls: bodies("/api/chats/remove").length, n: msgs().length };
            confirm = () => true;
            await click(act(msgs()[0], "Delete this question and reply"));
            return { refused, remove: bodies("/api/chats/remove"), shown: msgs().map((m) => m._raw),
                     held: state.messages.map((m) => m.content), ref: state.chatRef };
            """,
        )
        assert out["refused"] == {"calls": 0, "n": 4}
        assert out["remove"] == [{"id": "0" * 32, "updated": 6, "index": 0, "count": 4}]
        assert out["shown"] == ["b", "ok"] and out["held"] == ["b", "ok"]
        assert out["ref"] == {"id": "0" * 32, "updated": 9}

    def test_a_temporary_chat_changes_only_the_page(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chat"] = () => stream({});
            el("#chatTemporary").checked = true;
            await say("a");
            const before = calls.length;
            await click(act(msgs()[1], "Make this reply again"));
            const sent = bodies("/api/chat");
            return { store: calls.slice(before).filter((c) => c.path.startsWith("/api/chats")).length,
                     sent: sent.length, save: sent[1].save ?? null };
            """,
        )
        assert out == {"store": 0, "sent": 2, "save": None}

    def test_a_refused_cut_leaves_the_page_as_it_was(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live();
            routes["/api/chats/cut"] = () => reply({ error: "this chat was changed in another window" }, false);
            await say("a");
            await click(act(msgs()[1], "Make this reply again"));
            return { n: msgs().length, held: state.messages.length, sent: bodies("/api/chat").length };
            """,
        )
        assert out == {"n": 2, "held": 2, "sent": 1}

    def test_nothing_changes_while_a_reply_runs(self, tmp_path):
        out = ui(
            tmp_path,
            """
            live(); await say("a");
            state.streaming = true;
            const before = calls.length;
            await click(act(msgs()[0], "Edit message"));
            await click(act(msgs()[1], "Make this reply again"));
            await click(act(msgs()[1], "Delete this question and reply"));
            return { more: calls.length - before, n: msgs().length };
            """,
        )
        assert out == {"more": 0, "n": 2}

    def test_an_opened_chat_gets_the_same_actions(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chats/get"] = ok({ ...summary(), system: "", settings: {},
              messages: [{ role: "user", content: "q", ts: 1 }, { role: "assistant", content: "<b>a</b>", ts: 2 }] });
            routes["/api/chats"] = () => reply({ chats: [summary()], broken: [], folders: [] });
            await openChat(ID);
            const [u, r] = msgs();
            return { user: labels(u).length, reply: labels(r),
                     regen: r.children.find((c) => c.className === "msg-actions").children
                       .find((b) => b.attrs["aria-label"] === "Make this reply again").hidden };
            """,
        )
        assert out["user"] == 4 and out["regen"] is False


@needs_node
class TestSidebar:
    SETUP = """
        const folder = { id: FOLDER, name: "Work", created: 1 };
        const listing = (chats, folders = [folder], extra = {}) => () => reply(
          { chats, broken: [], folders, folders_damaged: false, ...extra });
        const names = (s) => el(s).children.map((li) => li.children[0].children?.[0]?.textContent
          ?? li.children[0].textContent);
    """

    def test_pinned_folders_and_chats_are_three_sections(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            routes["/api/chats"] = listing([
              summary({ id: "1".repeat(32), title: "Pin me", pinned: true }),
              summary({ id: "2".repeat(32), title: "In work", folder_id: FOLDER }),
              summary({ id: "3".repeat(32), title: "Pinned and filed", pinned: true, folder_id: FOLDER }),
              summary({ id: "4".repeat(32), title: "Orphan", folder_id: "e".repeat(32) }),
              summary({ id: "5".repeat(32), title: "Loose" })]);
            await loadHistory();
            const titles = (s) => el(s).children.map((li) => li.children[0].textContent);
            const group = el("#historyFolders").children[0];
            return { pinned: titles("#historyPinned"), head: el("#pinnedHead").hidden,
                     loose: titles("#historyList"), folders: el("#historyFolders").children.length,
                     groupHead: group.children[0].children.map((c) => c.textContent),
                     inside: group.children[1].children.map((li) => li.children[0].textContent) };
            """,
        )
        assert out["pinned"] == ["Pin me", "Pinned and filed"] and out["head"] is False
        assert out["loose"] == ["Orphan", "Loose"]  # a folder that is gone shows the chat unfiled
        assert out["folders"] == 1 and out["inside"] == ["In work"]
        assert out["groupHead"][0] == "Work" and "1 chat" in out["groupHead"][1]

    def test_without_pins_the_pinned_heading_is_hidden_and_old_replies_still_load(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chats"] = () => reply({ chats: [summary()], broken: [] });
            await loadHistory();
            return { head: el("#pinnedHead").hidden, rows: el("#historyList").children.length,
                     folders: el("#historyFolders").children.length };
            """,
        )
        assert out == {"head": True, "rows": 1, "folders": 0}

    def test_names_are_text_not_markup(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            const evil = { id: FOLDER, name: "<img src=x onerror=1>", created: 1 };
            routes["/api/chats"] = listing([summary({ title: "<b>t</b>", folder_id: FOLDER })], [evil]);
            await loadHistory();
            const all = [el("#historyFolders"), el("#historyList"), el("#historyPinned")];
            return { writes: all.map((n) => n.writes),
                     name: el("#historyFolders").children[0].children[0].children[0].textContent };
            """,
        )
        assert out["writes"] == [0, 0, 0] and out["name"] == "<img src=x onerror=1>"

    def test_the_row_menu_pins_and_moves_with_the_keyboard(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            routes["/api/chats"] = listing([summary()]);
            routes["/api/chats/pin"] = ok(summary({ pinned: true }));
            routes["/api/chats/move"] = ok(summary({ folder_id: FOLDER }));
            await loadHistory();
            const row = el("#historyList").children[0];
            const more = row.children.find((c) => c.attrs["aria-haspopup"] === "menu");
            await click(more);
            const menu = row.children.find((c) => c.attrs.role === "menu");
            const items = menu.children.map((b) => b.textContent);
            const first = document.activeElement === menu.children[0];
            keydown(menu, "ArrowDown");
            const second = document.activeElement === menu.children[1];
            keydown(menu, "Home"); keydown(menu, "End");
            const last = document.activeElement === menu.children[menu.children.length - 1];
            const stopped = keydown(menu, "Escape");
            const closed = { gone: menu.removed === true, focus: document.activeElement === more,
                             expanded: more.attrs["aria-expanded"] };
            await click(more);
            const again = row.children.find((c) => c.attrs.role === "menu");
            await click(again.children[0]);
            await click(row.children.find((c) => c.attrs["aria-haspopup"] === "menu"));
            const menu3 = row.children.find((c) => c.attrs.role === "menu");
            await click(menu3.children[1]);
            return { items, first, second, last, stopped, closed, pin: bodies("/api/chats/pin"),
                     move: bodies("/api/chats/move") };
            """,
        )
        assert out["items"] == ["Pin chat", "Move to Work"]
        assert out["first"] and out["second"] and out["last"] and out["stopped"]
        assert out["closed"] == {"gone": True, "focus": True, "expanded": "false"}
        assert out["pin"] == [{"id": "0" * 32, "pinned": True}]
        assert out["move"] == [{"id": "0" * 32, "folder_id": "f" * 32}]

    def test_a_pinned_chat_in_a_folder_offers_unpin_and_remove_from_folder(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            routes["/api/chats"] = listing([summary({ pinned: true, folder_id: FOLDER })]);
            await loadHistory();
            const row = el("#historyPinned").children[0];
            await click(row.children.find((c) => c.attrs["aria-haspopup"] === "menu"));
            return row.children.find((c) => c.attrs.role === "menu").children.map((b) => b.textContent);
            """,
        )
        assert out == ["Unpin chat", "Remove from folder"]

    def test_new_folder_rename_and_delete_use_the_routes(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            routes["/api/chats"] = listing([summary({ folder_id: FOLDER })]);
            routes["/api/chats/folder-create"] = ok({ id: "a".repeat(32), name: "New", created: 2 });
            routes["/api/chats/folder-rename"] = ok({ ...folder, name: "Home" });
            routes["/api/chats/folder-delete"] = ok({ ok: true });
            await loadHistory();
            await click(el("#newFolderBtn"));
            const form = { shown: el("#renameForm").hidden === false, label: el("#renameLabel").textContent,
                           save: el("#renameSaveBtn").textContent };
            el("#renameInput").value = "New";
            await click(el("#renameSaveBtn"));
            const head = () => el("#historyFolders").children[0].children[0].children;
            const rename = head().find((c) => c.attrs["aria-label"] === "Rename folder: Work");
            await click(rename);
            el("#renameInput").value = "Home";
            await click(el("#renameSaveBtn"));
            const del = head().find((c) => c.attrs["aria-label"] === "Delete folder: Work");
            await click(del);
            return { form, create: bodies("/api/chats/folder-create"),
                     rename: bodies("/api/chats/folder-rename"), del: bodies("/api/chats/folder-delete"),
                     hidden: el("#renameForm").hidden };
            """,
        )
        assert out["form"] == {"shown": True, "label": "Folder name", "save": "Save folder"}
        assert out["create"] == [{"name": "New"}]
        assert out["rename"] == [{"id": "f" * 32, "name": "Home"}]
        assert out["del"] == [{"id": "f" * 32, "confirm": True}]
        assert out["hidden"] is True

    def test_a_folder_opens_and_closes(self, tmp_path):
        out = ui(
            tmp_path,
            self.SETUP
            + """
            routes["/api/chats"] = listing([summary({ folder_id: FOLDER })]);
            await loadHistory();
            const group = () => el("#historyFolders").children[0];
            const toggle = () => group().children[0].children[0];
            const before = { open: toggle().attrs["aria-expanded"], hidden: group().children[1].hidden };
            await click(toggle());
            return { before, after: { open: toggle().attrs["aria-expanded"],
              hidden: group().children[1].hidden } };
            """,
        )
        assert out["before"] == {"open": "true", "hidden": False}
        assert out["after"] == {"open": "false", "hidden": True}

    def test_a_damaged_folders_file_is_said_in_the_status(self, tmp_path):
        out = ui(
            tmp_path,
            """
            routes["/api/chats"] = () => reply({ chats: [], broken: [], folders: [], folders_damaged: true });
            await loadHistory();
            return el("#historyStatus").textContent;
            """,
        )
        assert "folders file" in out.lower()


class TestMarkupAndStyle:
    def test_the_page_has_the_new_sections(self):
        for needle in ('id="historyPinned"', 'id="historyFolders"', 'id="newFolderBtn"',
                       'id="pinnedHead"', 'id="renameLabel"'):  # fmt: skip
            assert needle in PAGE, needle

    def test_no_data_goes_through_inner_html_in_the_new_code(self):
        for text in (CHAT_JS, HISTORY_JS):
            for found in re.finditer(r"innerHTML\s*=\s*([^;]*);", text):
                assert "${" not in found.group(1) or "msg-role" in found.group(1), found.group(0)

    def test_the_new_rules_use_tokens_only(self):
        added = CSS.split("/* Message actions and the sidebar groups (row 1935). */", 1)[1]
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", added)
        assert "msg-live" in added and "folder-" in added
