"""Row 1842 (L1) F76: the Assistants page and the Assistant pick in the chat settings."""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI

PAGE = (UI / "index.html").read_text("utf-8")
SCRIPT = (UI / "settings.js").read_text("utf-8")
VIEW = PAGE.split('id="view-assistants"', 1)[1].split("</section>", 1)[0]

PRELUDE = """
const sw = (id) => document.querySelector(id);
const posted = (path) => calls.filter((c) => c.path === path && c.opts?.method === "POST")
  .map((c) => JSON.parse(c.opts.body));
const flush = () => new Promise((r) => setTimeout(r, 0));
const two = [{ id: "a1", name: "Writer", prompt: "Write plainly." },
             { id: "b2", name: "<b>Coder</b>", prompt: "Reply with code." }];
"""


def test_the_page_has_a_list_and_a_form_with_limits():
    for ident in (
        "assistantList",
        "assistantForm",
        "assistantSave",
        "assistantCancel",
        "assistantNew",
    ):
        assert f'id="{ident}"' in VIEW, ident
    assert re.search(r'id="assistantName"[^>]*maxlength="60"', VIEW)
    assert re.search(r'id="assistantPrompt"[^>]*maxlength="8000"', VIEW)


def test_the_chat_settings_sheet_has_an_assistant_pick_before_the_system_prompt():
    sheet = PAGE.split('id="chatSettingsPanel"', 1)[1]
    assert sheet.index('id="chatAssistant"') < sheet.index('id="chatSystem"')
    assert '<label for="chatAssistant">' in sheet


def test_assistant_text_never_goes_through_innerhtml():
    assert "innerHTML" not in SCRIPT


@needs_node
def test_the_list_shows_names_as_text_and_the_pick_offers_the_same(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintAssistants(two);
        const rows = sw("#assistantList").children.length;
        const opts = sw("#chatAssistant").children.map((o) => [o.value, o.textContent]);
        return [rows, sw("#assistantList").textContent.includes("<b>Coder</b>"), opts];
        """,
    )
    assert out[0] == 2 and out[1] is True
    assert out[2] == [["", "None"], ["a1", "Writer"], ["b2", "<b>Coder</b>"]]


@needs_node
def test_an_empty_list_says_how_to_start(tmp_path):
    out = run(tmp_path, PRELUDE + 'paintAssistants([]); return sw("#assistantList").textContent;')
    assert "No assistants yet" in out


@needs_node
def test_saving_a_new_one_posts_name_and_prompt_and_clears_the_form(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ assistants: two });
        sw("#assistantName").value = "  Writer "; sw("#assistantPrompt").value = "Write plainly.";
        await saveAssistant();
        return [posted("/api/assistants"), sw("#assistantName").value, state.assistants.length];
        """,
    )
    assert out == [[{"action": "save", "name": "Writer", "prompt": "Write plainly."}], "", 2]


@needs_node
def test_editing_fills_the_form_and_saves_with_the_id(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ assistants: two });
        paintAssistants(two);
        editAssistant("b2");
        const filled = [sw("#assistantName").value, sw("#assistantPrompt").value];
        sw("#assistantPrompt").value = "Reply with short code.";
        await saveAssistant();
        return [filled, posted("/api/assistants")];
        """,
    )
    assert out[0] == ["<b>Coder</b>", "Reply with code."]
    assert out[1] == [
        {"action": "save", "id": "b2", "name": "<b>Coder</b>", "prompt": "Reply with short code."}
    ]


@needs_node
def test_a_refused_save_keeps_the_form_and_says_why(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ error: "An assistant with this name already exists." }, false);
        sw("#assistantName").value = "Writer"; sw("#assistantPrompt").value = "x";
        await saveAssistant();
        return [sw("#assistantName").value, sw("#assistantError").textContent];
        """,
    )
    assert out[0] == "Writer" and "already exists" in out[1]


@needs_node
def test_an_empty_form_is_not_sent(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ assistants: [] });
        sw("#assistantName").value = " "; sw("#assistantPrompt").value = "x";
        await saveAssistant();
        return [calls.filter((c) => c.path === "/api/assistants").length, sw("#assistantError").textContent];
        """,
    )
    assert out[0] == 0 and out[1]


@needs_node
def test_delete_asks_first_and_posts_only_when_confirmed(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = () => reply({ assistants: [two[0]] });
        paintAssistants(two);
        confirm = () => false;
        await deleteAssistant("b2");
        const refused = posted("/api/assistants").length;
        confirm = () => true;
        await deleteAssistant("b2");
        return [refused, posted("/api/assistants"), state.assistants.length];
        """,
    )
    assert out == [0, [{"action": "delete", "id": "b2"}], 1]


@needs_node
def test_picking_an_assistant_fills_the_system_prompt_and_none_leaves_it(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        paintAssistants(two);
        sw("#chatAssistant").value = "b2";
        pickAssistant();
        const filled = sw("#chatSystem").value;
        sw("#chatSystem").value = "typed by hand";
        sw("#chatAssistant").value = "";
        pickAssistant();
        return [filled, sw("#chatSystem").value];
        """,
    )
    assert out == ["Reply with code.", "typed by hand"]


@needs_node
def test_the_list_is_read_when_the_page_or_the_sheet_opens(tmp_path):
    out = run(
        tmp_path,
        PRELUDE
        + """
        respond = (p) => p === "/api/assistants" ? reply({ assistants: two }) : new Promise(() => {});
        showView("assistants");
        await flush();
        return state.assistants.length;
        """,
    )
    assert out == 2
