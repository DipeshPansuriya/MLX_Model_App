"""The chat screen: history in the sidebar, a model pill, a composer card, reply actions."""

from __future__ import annotations

from test_row1092_chats_ui import ui as chats
from test_ui_behaviour import needs_node
from ui_files import UI

PAGE = (UI / "index.html").read_text("utf-8")


def between(start: str, end: str) -> str:
    return PAGE.split(start, 1)[1].split(end, 1)[0]


def test_saved_chats_live_in_the_workspace_sidebar():
    group = between('data-section="workspace" role="group"', 'data-section="server" role="group"')
    for part in ("newChatBtn", "historyBtn", "historyPanel", "historyList", "historyDeleteAll"):
        assert f'id="{part}"' in group


def test_the_model_and_its_settings_share_one_pill():
    pill = between('<div class="model-pill">', "</header>")
    for part in ("chatState", "chatModelSelect", "chatSettingsBtn"):
        assert f'id="{part}"' in pill
    assert 'class="panel chat-sheet" id="chatSettingsPanel"' in PAGE


def test_the_composer_is_one_card_with_named_round_buttons():
    card = between('<div class="composer-card">', "<!-- /composer -->")
    for part in ("input", "chatPlusBtn", "sendBtn", "stopBtn"):
        assert f'id="{part}"' in card
    for name in ('aria-label="Send"', 'aria-label="Stop"', 'aria-label="Attach project files"'):
        assert name in card


@needs_node
def test_a_reply_is_formatted_and_a_question_stays_plain(tmp_path):
    out = chats(
        tmp_path,
        """
        routes["/api/chat"] = () => stream({ chat: null }, "a **bold** <img src=x>");
        await say("**mine**");
        const [mine, answer] = el("#messages").children;
        const kinds = (m) => m.querySelector(".msg-body").children
          .map((b) => [b.tag, b.children.map((c) => c.tag)]);
        return [kinds(mine), mine.querySelector(".msg-body").textContent,
          kinds(answer), answer.querySelector(".msg-body").textContent];
        """,
    )
    assert out == [
        [], "**mine**",
        [["p", ["#text", "strong", "#text"]]], "a bold <img src=x>",
    ]  # fmt: skip


@needs_node
def test_each_turn_can_be_copied_and_a_question_used_again(tmp_path):
    out = chats(
        tmp_path,
        """
        const copied = [];
        navigator.clipboard.writeText = async (t) => { copied.push(t); };
        routes["/api/chat"] = () => stream({ chat: null }, "**raw** reply");
        await say("question");
        const bars = el("#messages").children.map((m) =>
          m.children.find((c) => c.className === "msg-actions"));
        const names = bars.map((bar) => bar.children.map((b) => b.attrs["aria-label"]));
        for (const bar of bars) await click(bar.children[0]);
        el("#input").disabled = false;
        el("#input").value = "half typed";
        await click(bars[0].children[1]);
        return { names, copied, input: el("#input").value, sent: bodies("/api/chat").length };
        """,
    )
    assert out == {
        "names": [["Copy message", "Use this message again"], ["Copy message"]],
        "copied": ["question", "**raw** reply"],
        "input": "half typed\nquestion",
        "sent": 1,
    }


@needs_node
def test_the_chat_view_lists_saved_chats_without_taking_the_focus(tmp_path):
    out = chats(
        tmp_path,
        """
        routes["/api/chats"] = () => reply({ chats: [summary()], broken: [] });
        el("#chatSettingsPanel").hidden = true;
        el("#input").focus();
        showView("chat");
        await new Promise((done) => setTimeout(done, 20));
        const first = [el("#historyPanel").hidden, el("#historyBtn").attrs["aria-expanded"],
          document.activeElement.selector, el("#historyList").children.length];
        await click(el("#historyBtn"));
        showView("server"); showView("chat");
        return [first, el("#historyPanel").hidden];
        """,
    )
    assert out == [[False, "true", "#input", 1], True]


@needs_node
def test_the_plus_button_opens_the_project_files(tmp_path):
    out = chats(
        tmp_path,
        """
        const panel = el("#projectPanel"), plus = el("#chatPlusBtn");
        await click(plus); const open = [panel.open, plus.attrs["aria-expanded"]];
        await click(plus);
        return [open, [panel.open, plus.attrs["aria-expanded"]]];
        """,
    )
    assert out == [[True, "true"], [False, "false"]]
