"""Row 1844, group 3: import a local MLX model folder (F36). Unsafe folders are refused."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from test_ui_behaviour import needs_node, run

import model_import

RUNTIME = ("*.json", "model*.safetensors", "*.txt", "*.jinja", "*.tiktoken", "tokenizer.model")


def make_model(root: Path, name="my-model", weights=b"w" * 64, extra=None) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "config.json").write_text("{}", "utf-8")
    (folder / "tokenizer.json").write_text("{}", "utf-8")
    (folder / "model.safetensors").write_bytes(weights)
    for file, data in (extra or {}).items():
        (folder / file).write_bytes(data)
    return folder


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """The user's home folder is the temp folder: imports are allowed from inside it only."""
    monkeypatch.setenv("HOME", str(tmp_path.resolve()))
    return tmp_path


@pytest.fixture
def cache(tmp_path):
    folder = tmp_path / "cache"
    folder.mkdir()
    return folder


def do_import(folder, cache):
    return model_import.import_folder(str(folder), cache, RUNTIME)


class TestWhereFromRefused:
    """The folder must sit inside the home folder or an external disk (path injection)."""

    @pytest.mark.parametrize("where", ["/etc", "/System", "/usr/bin", "/", "/Volumes"])
    def test_system_places_and_the_disk_root_are_refused(self, where, cache):
        with pytest.raises(model_import.ImportRefused, match="home folder or an external disk"):
            do_import(where, cache)

    def test_the_home_folder_itself_is_refused(self, tmp_path, cache):
        with pytest.raises(model_import.ImportRefused, match="home folder or an external disk"):
            do_import(tmp_path, cache)

    def test_a_sibling_of_the_home_folder_is_refused(self, tmp_path, cache, monkeypatch):
        (tmp_path / "home").mkdir()
        monkeypatch.setenv("HOME", str((tmp_path / "home").resolve()))
        sibling = make_model(tmp_path / "other")
        with pytest.raises(model_import.ImportRefused, match="home folder or an external disk"):
            do_import(sibling, cache)

    def test_a_folder_that_starts_like_home_but_is_not_inside_it_is_refused(
        self, tmp_path, cache, monkeypatch
    ):
        (tmp_path / "home").mkdir()
        monkeypatch.setenv("HOME", str((tmp_path / "home").resolve()))
        lookalike = make_model(tmp_path, "home-two")
        with pytest.raises(model_import.ImportRefused, match="home folder or an external disk"):
            do_import(lookalike, cache)

    def test_a_link_in_the_path_that_leads_out_of_home_is_refused(
        self, tmp_path, cache, monkeypatch
    ):
        (tmp_path / "home").mkdir()
        monkeypatch.setenv("HOME", str((tmp_path / "home").resolve()))
        outside = make_model(tmp_path / "away")
        os.symlink(outside.parent, tmp_path / "home" / "door")
        with pytest.raises(model_import.ImportRefused, match="home folder or an external disk"):
            do_import(tmp_path / "home" / "door" / "my-model", cache)

    def test_a_folder_inside_home_works_and_so_does_a_tilde_path(self, tmp_path, cache):
        make_model(tmp_path, "inside")
        assert model_import.import_folder("~/inside", cache, RUNTIME) == "local/inside"

    def test_an_external_disk_path_passes_the_check_and_then_must_be_a_folder(self, cache):
        with pytest.raises(model_import.ImportRefused, match="not a folder"):
            do_import("/Volumes/no-such-disk-1844/model", cache)

    def test_the_disk_root_itself_and_a_lookalike_are_refused(self, cache):
        for where in ("/Volumes", "/VolumesX/model"):
            with pytest.raises(model_import.ImportRefused, match="home folder or an exter"):
                do_import(where, cache)

    def test_a_link_in_the_folders_own_name_is_refused(self, tmp_path, cache):
        real = make_model(tmp_path / "elsewhere")
        os.symlink(real, tmp_path / "linked")
        with pytest.raises(model_import.ImportRefused, match="is a link"):
            do_import(tmp_path / "linked", cache)

    def test_a_cache_entry_name_that_leaves_the_cache_is_refused(
        self, tmp_path, cache, monkeypatch
    ):
        make_model(tmp_path, "inside")
        monkeypatch.setattr(model_import, "_name", lambda root: "/../../../evil")
        with pytest.raises(model_import.ImportRefused, match="not usable"):
            do_import(tmp_path / "inside", cache)
        assert not (tmp_path / "evil").exists() and list(cache.iterdir()) == []

    def test_a_dotdot_is_still_refused(self, tmp_path, cache):
        with pytest.raises(model_import.ImportRefused, match="without"):
            do_import(f"{tmp_path}/a/../b", cache)


class TestImport:
    def test_a_good_folder_lands_in_the_cache_as_a_local_model(self, tmp_path, cache):
        src = make_model(tmp_path)
        repo = do_import(src, cache)
        assert repo == "local/my-model"
        entry = cache / "models--local--my-model"
        commit = (entry / "refs" / "main").read_text("utf-8")
        snap = entry / "snapshots" / commit
        assert sorted(p.name for p in snap.iterdir()) == [
            "config.json",
            "model.safetensors",
            "tokenizer.json",
        ]
        assert (snap / "model.safetensors").read_bytes() == b"w" * 64
        assert src.exists()  # the user's folder is left as it was

    def test_secrets_and_hidden_files_are_never_copied(self, tmp_path, cache):
        src = make_model(
            tmp_path,
            extra={
                ".env": b"KEY=1",
                "id_rsa": b"x",
                "server.pem": b"x",
                "hf_token.json": b"{}",
                "credentials.json": b"{}",
                ".netrc": b"x",
                "notes.txt": b"fine",
            },
        )
        do_import(src, cache)
        snap = next((cache / "models--local--my-model" / "snapshots").iterdir())
        names = {p.name for p in snap.iterdir()}
        assert names == {"config.json", "model.safetensors", "tokenizer.json", "notes.txt"}

    def test_subfolders_are_not_copied(self, tmp_path, cache):
        src = make_model(tmp_path)
        (src / "sub").mkdir()
        (src / "sub" / "x.json").write_text("{}", "utf-8")
        do_import(src, cache)
        snap = next((cache / "models--local--my-model" / "snapshots").iterdir())
        assert not (snap / "sub").exists()


class TestRefused:
    @pytest.mark.parametrize("text", ["", "relative/path", "~/../etc", "/a/../b", "/x\0y", None, 5])
    def test_bad_path_text(self, cache, text):
        with pytest.raises(model_import.ImportRefused):
            model_import.import_folder(text, cache, RUNTIME)

    def test_a_file_or_missing_folder(self, tmp_path, cache):
        (tmp_path / "f").write_text("x", "utf-8")
        for target in (tmp_path / "f", tmp_path / "nope"):
            with pytest.raises(model_import.ImportRefused):
                do_import(target, cache)

    def test_a_symlink_that_leaves_the_folder(self, tmp_path, cache):
        outside = tmp_path / "secret.txt"
        outside.write_text("top secret", "utf-8")
        src = make_model(tmp_path)
        os.symlink(outside, src / "notes.txt")
        with pytest.raises(model_import.ImportRefused, match="link"):
            do_import(src, cache)
        assert not list(cache.iterdir())  # nothing half imported

    def test_a_folder_that_is_itself_a_link(self, tmp_path, cache):
        src = make_model(tmp_path)
        os.symlink(src, tmp_path / "alias")
        with pytest.raises(model_import.ImportRefused):
            do_import(tmp_path / "alias", cache)

    def test_a_weight_file_that_is_a_link_out(self, tmp_path, cache):
        src = make_model(tmp_path)
        elsewhere = tmp_path / "elsewhere.safetensors"
        elsewhere.write_bytes(b"x")
        (src / "model.safetensors").unlink()
        os.symlink(elsewhere, src / "model.safetensors")
        with pytest.raises(model_import.ImportRefused):
            do_import(src, cache)

    def test_not_a_model_folder(self, tmp_path, cache):
        plain = tmp_path / "docs"
        plain.mkdir()
        (plain / "a.txt").write_text("x", "utf-8")
        with pytest.raises(model_import.ImportRefused, match="model"):
            do_import(plain, cache)
        nowt = make_model(tmp_path, "noweights")
        (nowt / "model.safetensors").unlink()
        with pytest.raises(model_import.ImportRefused, match="weights"):
            do_import(nowt, cache)

    def test_already_imported(self, tmp_path, cache):
        src = make_model(tmp_path)
        do_import(src, cache)
        with pytest.raises(model_import.ImportRefused, match="already"):
            do_import(src, cache)

    def test_not_enough_room(self, tmp_path, cache, monkeypatch):
        src = make_model(tmp_path)
        monkeypatch.setattr(model_import, "free_bytes", lambda _path: 10)
        with pytest.raises(model_import.ImportRefused, match="room"):
            do_import(src, cache)


class TestRoute:
    def test_route_imports_and_the_snapshot_lists_it(self, app_module):
        src = make_model(Path(os.environ["HOME"]).resolve())
        code, answer = app_module.import_local_model({"path": str(src)})
        assert code == 200 and answer == {"ok": True, "repo": "local/my-model"}
        repos = [m["repo"] for m in app_module.STATE.snapshot()["models"]]
        assert "local/my-model" in repos

    def test_route_refuses_with_400_and_a_reason(self, app_module, tmp_path):
        code, answer = app_module.import_local_model({"path": "/nope/../x"})
        assert code == 400 and "path" in answer["error"]

    def test_route_wants_a_path(self, app_module):
        code, _ = app_module.import_local_model({})
        assert code == 400


@needs_node
class TestScreen:
    def test_import_sends_the_path_and_shows_the_refusal(self, tmp_path):
        out = run(
            tmp_path,
            """
          respond = () => Promise.resolve({ ok: false, statusText: "no", json: async () => ({ error: "not a model folder" }) });
          document.querySelector("#importPath").value = "/Users/x/model";
          await importFolder();
          const sent = calls.find((c) => c.path === "/api/models/import");
          return [JSON.parse(sent.opts.body), document.querySelector("#importError").textContent];""",
        )
        assert out == [{"path": "/Users/x/model"}, "not a model folder"]

    def test_an_empty_box_sends_nothing(self, tmp_path):
        out = run(
            tmp_path,
            """
          document.querySelector("#importPath").value = "  ";
          await importFolder();
          return [calls.some((c) => c.path === "/api/models/import"), document.querySelector("#importError").textContent];""",
        )
        assert out[0] is False and "path" in out[1]
