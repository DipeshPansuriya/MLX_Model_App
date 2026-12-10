"""Row 1843, F14 to F16: this app's own requests, counted and listed.

The upstream is the fake API server of the chat tests; nothing listens on 8080.
Text of prompts and replies stays in memory, and only while Save history is on.
"""

# ruff: noqa: F811  (the upstream fixture is imported, then asked for by name)

from __future__ import annotations

import json

import pytest
from test_row837_chat import DONE, ONE, USAGE, chunk, events, post, running, upstream  # noqa: F401
from test_row1843_port import call

SECRET = "walrus-prompt-7731"
REPLY = "otter-reply-5520"
USAGE_CACHED = (
    'data: {"choices": [], "usage": {"prompt_tokens": 20, "completion_tokens": 4, '
    '"total_tokens": 24, "prompt_tokens_details": {"cached_tokens": 12}}}\n\n'
)


@pytest.fixture
def chat(app_module, base_url, upstream):
    running(app_module)
    upstream.script = [
        chunk(content=REPLY[:5]),
        chunk(content=REPLY[5:], finish="stop"),
        USAGE_CACHED,
        DONE,
    ]

    def ask(text=SECRET):
        body = {"repo": ONE, "messages": [{"role": "user", "content": text}]}
        return events(post(base_url, "/api/chat", body), "done")

    return ask


def log(base, ident=None):
    return call(base, "/api/requests" + (f"?id={ident}" if ident else ""))


def test_nothing_asked_means_empty_tiles_and_list(app_module, base_url):
    code, answer = log(base_url)
    assert code == 200 and answer["requests"] == []
    assert answer["tiles"] == {
        "in_flight": 0,
        "requests": 0,
        "completed": 0,
        "errors": 0,
        "avg_latency_s": None,
        "tokens_per_s": None,
    }


def test_an_answered_chat_is_listed_with_timings_tokens_cached_and_stop_reason(
    app_module, base_url, chat
):
    chat()
    _, answer = log(base_url)
    (row,) = answer["requests"]
    assert (row["status"], row["model"], row["kind"]) == ("completed", ONE, "chat")
    assert answer["tiles"]["completed"] == 1 and answer["tiles"]["requests"] == 1
    _, detail = log(base_url, row["id"])
    assert (detail["prompt_tokens"], detail["reply_tokens"], detail["cached_tokens"]) == (20, 4, 12)
    assert detail["stop_reason"] == "stop"
    assert detail["elapsed_s"] is not None and detail["first_s"] is not None
    assert detail["engine"] == "mlx"
    assert detail["prompt"].endswith(SECRET) and detail["reply"] == REPLY


def test_a_refused_request_counts_as_an_error(app_module, base_url, upstream, monkeypatch):
    running(app_module)
    upstream.status, upstream.body = 500, b'{"error": "boom"}'
    body = {"repo": ONE, "messages": [{"role": "user", "content": SECRET}]}
    events(post(base_url, "/api/chat", body), "error")
    _, answer = log(base_url)
    (row,) = answer["requests"]
    assert row["status"] == "error"
    assert answer["tiles"]["errors"] == 1 and answer["tiles"]["completed"] == 0
    assert "boom" in log(base_url, row["id"])[1]["error"]


def test_a_request_in_flight_is_counted_until_it_ends(app_module):
    rid = app_module.request_begin("chat", ONE, "mlx", [{"role": "user", "content": "x"}])
    assert app_module.request_tiles()["in_flight"] == 1
    app_module.request_end(rid, "completed", reply_tokens=10, tps=5.0, elapsed_s=2.0)
    app_module.request_end(rid, "error", error="late")  # the first ending counts
    tiles = app_module.request_tiles()
    assert (tiles["in_flight"], tiles["completed"], tiles["errors"]) == (0, 1, 0)
    assert tiles["avg_latency_s"] == 2.0 and tiles["tokens_per_s"] == 5.0


def test_averages_cover_finished_requests_only(app_module):
    for elapsed, tps in ((1.0, 10.0), (3.0, 20.0)):
        rid = app_module.request_begin("chat", ONE, "mlx", [])
        app_module.request_end(rid, "completed", elapsed_s=elapsed, tps=tps)
    app_module.request_begin("chat", ONE, "mlx", [])
    tiles = app_module.request_tiles()
    assert (tiles["avg_latency_s"], tiles["tokens_per_s"]) == (2.0, 15.0)
    assert (tiles["requests"], tiles["in_flight"]) == (3, 1)


def test_with_save_history_off_no_text_is_kept(app_module, base_url, chat):
    app_module.save_ui({"save_history": "off"})
    chat()
    row = log(base_url)[1]["requests"][0]
    detail = log(base_url, row["id"])[1]
    assert detail["prompt"] == "" and detail["reply"] == ""
    assert detail["text_kept"] is False
    assert SECRET not in json.dumps(log(base_url)[1])
    assert SECRET not in json.dumps([e for e in app_module.REQUEST_LOG])


def test_turning_save_history_off_forgets_the_text_already_held(app_module, base_url, chat):
    chat()
    assert SECRET in json.dumps(log(base_url, log(base_url)[1]["requests"][0]["id"])[1])
    assert call(base_url, "/api/ui/settings", {"save_history": "off"})[0] == 200
    assert SECRET not in json.dumps([e for e in app_module.REQUEST_LOG])
    assert log(base_url, log(base_url)[1]["requests"][0]["id"])[1]["prompt"] == ""


def test_the_text_is_never_written_to_disk(app_module, base_url, chat):
    chat()
    for path in app_module.APP_DIR.rglob("*"):
        if path.is_file() and "chats" not in path.parts:
            assert REPLY not in path.read_text(errors="replace"), path


def test_the_list_is_newest_first_and_bounded(app_module):
    for _number in range(app_module.REQUEST_LOG_MAX + 5):
        app_module.request_end(app_module.request_begin("chat", ONE, "mlx", []), "completed")
    rows = app_module.request_list()
    assert len(rows) == app_module.REQUEST_LOG_MAX
    assert rows[0]["id"] > rows[-1]["id"]
    assert app_module.request_tiles()["requests"] == app_module.REQUEST_LOG_MAX + 5


def test_long_text_is_cut_and_an_unknown_id_is_not_found(app_module, base_url):
    rid = app_module.request_begin("chat", ONE, "mlx", [{"role": "user", "content": "a" * 90_000}])
    assert len(log(base_url, rid)[1]["prompt"]) <= app_module.REQUEST_TEXT_MAX + 20
    assert log(base_url, 99999)[0] == 404
    assert log(base_url, "abc")[0] == 400


def test_clear_empties_the_list_and_the_tiles(app_module, base_url, chat):
    chat()
    assert call(base_url, "/api/requests/clear", {})[0] == 200
    answer = log(base_url)[1]
    assert answer["requests"] == [] and answer["tiles"]["requests"] == 0
