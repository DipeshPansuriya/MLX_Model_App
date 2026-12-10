"""Row 1842 (L1) F76: saved assistants, a name and a system prompt each."""

from __future__ import annotations

import json
import os
import stat

import pytest

import settings_routes as routes


def save(app, name="Writer", prompt="You write short, plain answers.", ident=None):
    body = {"action": "save", "name": name, "prompt": prompt}
    if ident:
        body["id"] = ident
    return routes.handle_post(app, "/api/assistants", body)


def listed(app):
    return routes.handle_get(app, "/api/assistants")[1]["assistants"]


def test_there_are_none_until_one_is_made(app_module):
    assert routes.handle_get(app_module, "/api/assistants") == (200, {"assistants": []})
    assert not (app_module.APP_DIR / "assistants.json").exists()


def test_a_new_assistant_gets_an_id_from_the_app_and_is_kept_in_a_private_file(app_module):
    code, answer = save(app_module)
    assert code == 200
    (made,) = answer["assistants"]
    assert made["name"] == "Writer" and made["prompt"].startswith("You write")
    assert made["id"] and made["id"].isalnum()
    path = app_module.APP_DIR / "assistants.json"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert json.loads(path.read_text())["assistants"][0]["id"] == made["id"]


def test_an_id_sent_for_a_new_assistant_is_not_taken(app_module):
    code, answer = save(app_module, ident="chosen")
    assert code == 404 and "error" in answer


def test_an_edit_keeps_the_id_and_changes_the_text(app_module):
    ident = save(app_module)[1]["assistants"][0]["id"]
    code, answer = save(app_module, name="Editor", prompt="Fix grammar.", ident=ident)
    assert code == 200 and len(answer["assistants"]) == 1
    assert answer["assistants"][0] == {"id": ident, "name": "Editor", "prompt": "Fix grammar."}
    assert listed(app_module) == answer["assistants"]


def test_delete_removes_one_and_a_second_delete_says_not_found(app_module):
    first = save(app_module, "One")[1]["assistants"][0]["id"]
    save(app_module, "Two")
    code, answer = routes.handle_post(
        app_module, "/api/assistants", {"action": "delete", "id": first}
    )
    assert code == 200 and [a["name"] for a in answer["assistants"]] == ["Two"]
    code, _ = routes.handle_post(app_module, "/api/assistants", {"action": "delete", "id": first})
    assert code == 404


@pytest.mark.parametrize(
    "name,prompt",
    [
        ("", "x"),
        ("   ", "x"),
        ("n" * 61, "x"),
        ("ok", ""),
        ("ok", "  "),
        ("ok", "p" * 8001),
        (5, "x"),
        ("ok", None),
        ("bad\x00name", "x"),
        ("ok", "bad\x00prompt"),
    ],
)
def test_bad_text_is_refused_and_nothing_is_written(app_module, name, prompt):
    code, answer = save(app_module, name, prompt)
    assert code == 400 and answer["error"]
    assert not (app_module.APP_DIR / "assistants.json").exists()


def test_the_longest_allowed_text_is_kept_whole_and_a_newline_stays(app_module):
    code, answer = save(app_module, "n" * 60, "line one\nline two" + "p" * (8000 - 17))
    assert code == 200
    assert (
        answer["assistants"][0]["prompt"].count("\n") == 1
        and len(answer["assistants"][0]["prompt"]) == 8000
    )


def test_two_with_the_same_name_are_refused(app_module):
    save(app_module, "Writer")
    code, answer = save(app_module, "writer ", "other")
    assert code == 400 and "already" in answer["error"]


def test_at_most_fifty(app_module):
    for number in range(routes.ASSISTANT_MAX):
        assert save(app_module, f"A{number}")[0] == 200
    code, answer = save(app_module, "one too many")
    assert code == 400 and "50" in answer["error"]


@pytest.mark.parametrize(
    "body", [{}, {"action": "nope"}, {"action": "delete"}, {"action": "delete", "id": 3}]
)
def test_an_unknown_request_is_refused(app_module, body):
    assert routes.handle_post(app_module, "/api/assistants", body)[0] == 400


@pytest.mark.parametrize("content", ["not json", "[]", '{"assistants": 5}', ""])
def test_a_damaged_file_reads_as_empty_and_is_never_overwritten(app_module, content):
    path = app_module.APP_DIR / "assistants.json"
    app_module.APP_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    code, answer = routes.handle_get(app_module, "/api/assistants")
    assert code == 200 and answer["assistants"] == [] and answer["problem"]
    assert save(app_module)[0] == 409
    assert path.read_text() == content


def test_a_bad_entry_in_the_file_is_left_out_not_fatal(app_module):
    path = app_module.APP_DIR / "assistants.json"
    app_module.APP_DIR.mkdir(parents=True, exist_ok=True)
    good = {"id": "abc123", "name": "Good", "prompt": "p"}
    path.write_text(
        json.dumps({"assistants": [good, {"id": 1}, "x", {"id": "d", "name": "", "prompt": "p"}]})
    )
    assert listed(app_module) == [good]


def test_the_routes_are_listed_for_the_server(app_module):
    assert "/api/assistants" in routes.GET_ROUTES and "/api/assistants" in routes.POST_ROUTES
