"""Row 1935 (G2): pinned chats, chat folders, and cutting turns, in the store and its routes."""

# ruff: noqa: F811  (the upstream fixture is imported, then asked for by name)

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_row837_chat import upstream  # noqa: F401
from test_row1092_chats import chats  # noqa: F401

import chat_store

ASK = {"role": "user", "content": "How do I sort a list?"}
ANSWER = {"role": "assistant", "content": "Use sorted()."}
NO_SUCH = "9" * 32


@pytest.fixture
def folder(tmp_path):
    return tmp_path / ".mlx_studio" / "chats"


@pytest.fixture
def store(folder):
    return chat_store.ChatStore(folder)


def two_turns(store, count=2):
    messages = []
    for n in range(count):
        messages += [{**ASK, "content": f"q{n}"}, {**ANSWER, "content": f"a{n}"}]
    return store.create(messages)


def old_file(folder, chat_id="a" * 32):
    """A chat file as the version before this one wrote it: no pinned, no folder_id."""
    folder.mkdir(parents=True, mode=0o700)
    record = {
        "v": 1,
        "id": chat_id,
        "title": "Old",
        "created": 1,
        "updated": 2,
        "project_id": None,
        "model": "m",
        "system": "",
        "settings": {},
        "messages": [{**ASK, "ts": 1}, {**ANSWER, "ts": 2}],
    }
    path = folder / f"{chat_id}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


class TestOldFiles:
    def test_an_old_file_opens_unchanged_with_defaults_and_is_not_rewritten(self, store, folder):
        path = old_file(folder)
        before = path.read_bytes()
        chat = store.get("a" * 32)
        assert chat["pinned"] is False and chat["folder_id"] is None
        listed = store.list()["chats"][0]
        assert listed["pinned"] is False and listed["folder_id"] is None
        assert path.read_bytes() == before

    def test_a_bad_new_field_makes_the_file_broken_not_overwritten(self, store, folder):
        path = old_file(folder)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["pinned"] = "yes"
        path.write_text(json.dumps(record), encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(chat_store.Broken):
            store.get("a" * 32)
        with pytest.raises(chat_store.Broken):
            store.pin("a" * 32, True)
        assert path.read_bytes() == before


class TestPin:
    def test_pin_and_unpin_keep_updated_and_messages(self, store):
        chat = two_turns(store)
        pinned = store.pin(chat["id"], True)
        assert pinned["pinned"] is True and pinned["updated"] == chat["updated"]
        assert store.get(chat["id"])["messages"] == chat["messages"]
        assert store.list()["chats"][0]["pinned"] is True
        assert store.pin(chat["id"], False)["pinned"] is False

    def test_only_a_real_boolean_and_a_real_id_are_accepted(self, store):
        chat = two_turns(store)
        for bad in (1, "true", None, 0):
            with pytest.raises(chat_store.Invalid):
                store.pin(chat["id"], bad)
        for bad_id in (NO_SUCH, "../x", "", None, 5, "A" * 32):
            with pytest.raises(chat_store.NotFound):
                store.pin(bad_id, True)

    def test_the_number_of_pinned_chats_is_limited(self, store, monkeypatch):
        monkeypatch.setattr(chat_store, "MAX_PINNED", 2)
        ids = [two_turns(store)["id"] for _ in range(3)]
        store.pin(ids[0], True)
        store.pin(ids[1], True)
        store.pin(ids[1], True)  # already pinned: not counted twice
        with pytest.raises(chat_store.Invalid, match="pinned"):
            store.pin(ids[2], True)
        store.pin(ids[0], False)
        assert store.pin(ids[2], True)["pinned"] is True


class TestFolders:
    def test_create_list_rename_delete(self, store, folder):
        assert store.folders() == {"folders": [], "damaged": False}
        made = store.folder_create("  Work   notes ")
        assert chat_store.ID_PATTERN.fullmatch(made["id"]) and made["name"] == "Work notes"
        assert [f["name"] for f in store.folders()["folders"]] == ["Work notes"]
        assert store.folder_rename(made["id"], "Home")["name"] == "Home"
        store.folder_delete(made["id"])
        assert store.folders()["folders"] == []
        assert (folder / "folders.json").stat().st_mode & 0o077 == 0

    def test_names_are_checked(self, store):
        for bad in ("", "   ", "x" * 61, "a\x00b", "a\x1bb", 5, None, ["a"]):
            with pytest.raises(chat_store.Invalid):
                store.folder_create(bad)
        store.folder_create("Same")
        with pytest.raises(chat_store.Invalid, match="already"):
            store.folder_create("same")

    def test_the_number_of_folders_is_limited(self, store, monkeypatch):
        monkeypatch.setattr(chat_store, "MAX_FOLDERS", 2)
        store.folder_create("a")
        store.folder_create("b")
        with pytest.raises(chat_store.Invalid, match="folders"):
            store.folder_create("c")

    def test_an_unknown_or_badly_formed_id_is_not_found(self, store):
        store.folder_create("a")
        for bad in (NO_SUCH, "../x", "", None, 3, "A" * 32):
            with pytest.raises(chat_store.NotFound):
                store.folder_rename(bad, "b")
            with pytest.raises(chat_store.NotFound):
                store.folder_delete(bad)

    def test_a_damaged_folders_file_reads_as_empty_and_is_never_overwritten(self, store, folder):
        folder.mkdir(parents=True, mode=0o700)
        path = folder / "folders.json"
        for junk in (b"{not json", b'{"v": 2, "folders": []}', b'{"v":1,"folders":[{"id":1}]}'):
            path.write_bytes(junk)
            assert store.folders() == {"folders": [], "damaged": True}
            for act in (
                lambda: store.folder_create("x"),
                lambda: store.folder_rename("a" * 32, "x"),
                lambda: store.folder_delete("a" * 32),
            ):
                with pytest.raises(chat_store.Broken):
                    act()
            assert path.read_bytes() == junk

    def test_a_link_in_place_of_the_folders_file_is_not_followed(self, store, folder, tmp_path):
        folder.mkdir(parents=True, mode=0o700)
        target = tmp_path / "elsewhere.json"
        target.write_text('{"v":1,"folders":[{"id":"%s","name":"x","created":1}]}' % ("b" * 32))
        (folder / "folders.json").symlink_to(target)
        assert store.folders()["damaged"] is True
        with pytest.raises(chat_store.Broken):
            store.folder_create("y")


class TestMove:
    def test_move_in_and_out_keeps_updated(self, store):
        chat = two_turns(store)
        made = store.folder_create("Work")
        moved = store.move(chat["id"], made["id"])
        assert moved["folder_id"] == made["id"] and moved["updated"] == chat["updated"]
        assert store.list()["chats"][0]["folder_id"] == made["id"]
        assert store.move(chat["id"], None)["folder_id"] is None

    def test_an_unknown_folder_or_chat_is_refused(self, store):
        chat = two_turns(store)
        for bad in (NO_SUCH, "../x", 7, "", True):
            with pytest.raises(chat_store.ChatError):
                store.move(chat["id"], bad)
        made = store.folder_create("Work")
        with pytest.raises(chat_store.NotFound):
            store.move(NO_SUCH, made["id"])

    def test_deleting_a_folder_frees_its_chats_and_keeps_them(self, store):
        first, second = two_turns(store), two_turns(store)
        made = store.folder_create("Work")
        other = store.folder_create("Other")
        store.move(first["id"], made["id"])
        store.move(second["id"], other["id"])
        store.folder_delete(made["id"])
        assert store.get(first["id"])["folder_id"] is None
        assert store.get(first["id"])["messages"] == first["messages"]
        assert store.get(second["id"])["folder_id"] == other["id"]

    def test_a_chat_pointing_at_a_folder_that_is_gone_still_opens(self, store):
        chat = two_turns(store)
        made = store.folder_create("Work")
        store.move(chat["id"], made["id"])
        (store.folder / "folders.json").unlink()
        assert store.get(chat["id"])["folder_id"] == made["id"]  # the page shows it unfiled


class TestCut:
    def messages(self, store, chat_id):
        return [m["content"] for m in store.get(chat_id)["messages"]]

    def test_cut_drops_the_exchange_and_everything_after_it(self, store):
        chat = two_turns(store, 3)
        cut = store.cut(chat["id"], chat["updated"], index=2, count=6)
        assert self.messages(store, chat["id"]) == ["q0", "a0"]
        assert cut["updated"] > chat["updated"]

    def test_pointing_at_a_reply_starts_at_its_question(self, store):
        chat = two_turns(store, 3)
        store.cut(chat["id"], chat["updated"], index=3, count=6)
        assert self.messages(store, chat["id"]) == ["q0", "a0"]

    def test_cut_can_empty_a_chat_and_it_stays_saved(self, store):
        chat = two_turns(store, 1)
        store.cut(chat["id"], chat["updated"], index=0, count=2)
        assert store.get(chat["id"])["messages"] == []

    def test_remove_drops_only_one_exchange(self, store):
        chat = two_turns(store, 3)
        store.remove(chat["id"], chat["updated"], index=2, count=6)
        assert self.messages(store, chat["id"]) == ["q0", "a0", "q2", "a2"]
        chat = store.get(chat["id"])
        store.remove(chat["id"], chat["updated"], index=1, count=4)
        assert self.messages(store, chat["id"]) == ["q2", "a2"]

    def test_stale_wrong_count_and_bad_index_change_nothing(self, store):
        chat = two_turns(store, 2)
        before = store.get(chat["id"])
        for act in (store.cut, store.remove):
            with pytest.raises(chat_store.Stale):
                act(chat["id"], chat["updated"] - 1, index=0, count=4)
            with pytest.raises(chat_store.Stale):
                act(chat["id"], chat["updated"], index=0, count=3)
            for bad in (-1, 4, 99, True, "1", None, 1.0):
                with pytest.raises(chat_store.Invalid):
                    act(chat["id"], chat["updated"], index=bad, count=4)
            with pytest.raises(chat_store.Invalid):
                act(chat["id"], chat["updated"], index=0, count="4")
        assert store.get(chat["id"]) == before

    def test_the_next_whole_conversation_save_adds_only_the_new_turn(self, store):
        chat = two_turns(store, 2)
        cut = store.cut(chat["id"], chat["updated"], index=2, count=4)
        screen = [
            {"role": "user", "content": "q0"}, {"role": "assistant", "content": "a0"},
            {"role": "user", "content": "q1b"}, {"role": "assistant", "content": "a1b"},
        ]  # fmt: skip
        store.append(chat["id"], cut["updated"], screen, whole=True)
        assert self.messages(store, chat["id"]) == ["q0", "a0", "q1b", "a1b"]


class TestSource:
    def test_no_request_value_builds_a_path_in_the_new_code(self):
        source = Path(chat_store.__file__).read_text(encoding="utf-8")
        after = source.split("class ChatStore", 1)[1]
        for needle in (
            "os.path.join",
            "Path(chat_id",
            "Path(folder_id",
            "/ chat_id",
            "/ folder_id",
        ):
            # Only ChatStore._path joins: once for the file, once for its folder check.
            assert after.count(needle) <= (2 if needle == "os.path.join" else 0), needle
        assert source.count('"folders.json"') == 1


class TestRoutes:
    def post(self, chats, name, body):
        return chats.call(f"/api/chats/{name}", body)

    def test_pin_move_folders_cut_remove_over_http(self, chats):
        first = chats.new("hello")
        again = chats.ask("more", save={"id": first["id"], "updated": first["updated"]})["chat"]
        status, pinned = self.post(chats, "pin", {"id": first["id"], "pinned": True})
        assert status == 200 and pinned["pinned"] is True
        status, made = self.post(chats, "folder-create", {"name": "Work"})
        assert status == 200 and made["name"] == "Work"
        status, moved = self.post(chats, "move", {"id": first["id"], "folder_id": made["id"]})
        assert status == 200 and moved["folder_id"] == made["id"]
        status, listed = chats.call("/api/chats")
        assert listed["folders"] == [made] and listed["folders_damaged"] is False
        assert listed["chats"][0]["pinned"] is True
        status, renamed = self.post(chats, "folder-rename", {"id": made["id"], "name": "Home"})
        assert status == 200 and renamed["name"] == "Home"
        status, gone = self.post(
            chats,
            "remove",
            {"id": first["id"], "updated": again["updated"], "index": 0, "count": 4},
        )
        assert status == 200 and gone["count"] == 2
        status, cut = self.post(
            chats, "cut", {"id": first["id"], "updated": gone["updated"], "index": 0, "count": 2}
        )
        assert status == 200 and cut["count"] == 0
        assert self.post(chats, "folder-delete", {"id": made["id"]})[0] == 400  # needs confirm
        assert self.post(chats, "folder-delete", {"id": made["id"], "confirm": True})[0] == 200
        assert chats.call("/api/chats")[1]["folders"] == []
        assert chats.get(first["id"])[1]["folder_id"] is None

    def test_bad_bodies_are_refused_with_a_status_and_no_text_echo(self, chats):
        saved = chats.new("secret-turn-77")
        cases = [
            ("pin", {"id": saved["id"], "pinned": "yes"}, 400),
            ("pin", {"id": "../../etc/passwd", "pinned": True}, 404),
            ("pin", {"id": NO_SUCH, "pinned": True}, 404),
            ("move", {"id": saved["id"], "folder_id": NO_SUCH}, 404),
            ("move", {"id": saved["id"], "folder_id": "../x"}, 404),
            ("move", {"id": saved["id"]}, 400),
            ("folder-create", {"name": 5}, 400),
            ("folder-create", {}, 400),
            ("folder-rename", {"id": NO_SUCH, "name": "x"}, 404),
            (
                "cut",
                {"id": saved["id"], "updated": saved["updated"], "index": True, "count": 2},
                400,
            ),
            ("cut", {"id": saved["id"], "updated": saved["updated"], "index": 0}, 400),
            ("remove", {"id": saved["id"], "updated": "5", "index": 0, "count": 2}, 400),
            (
                "remove",
                {"id": saved["id"], "updated": saved["updated"] - 1, "index": 0, "count": 2},
                409,
            ),
        ]
        for name, body, code in cases:
            status, answer = self.post(chats, name, body)
            assert status == code, (name, body, status, answer)
            assert "secret-turn-77" not in json.dumps(answer)
        assert len(chats.get(saved["id"])[1]["messages"]) == 2
