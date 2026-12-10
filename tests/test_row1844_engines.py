"""Row 1844, group 4: the Engines page (F43 cards, F44 check for updates)."""

from __future__ import annotations

import re
from pathlib import Path

from test_ui_behaviour import needs_node, run

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "ui" / "index.html").read_text("utf-8")

ENGINES = """
const mlx = { id: "mlx", name: "MLX (built in)", version: null, build: "0.32.2", models: 3, state: "installed",
  installable: false, selectable: true, direct: false, missing: [["API key", "any program on this Mac can use the server"]] };
const optiq = { id: "optiq", name: "OptiQ", version: "0.9", build: "0.9", models: 2, state: "not_installed",
  installable: true, selectable: true, direct: true, missing: [] };
const splash = { id: "splash", name: "Splash", version: null, build: null, models: null, state: "unavailable",
  installable: false, selectable: false, direct: false, reason: "Not available yet: security review pending.", missing: [] };
const withEngines = (list, over = {}) => snap({ server: { running: false, endpoint: "e", lines: [], tool_support: {},
  engines: list, ...over } });
const flat = (n, out = []) => { out.push(n); (n.children || []).forEach((c) => flat(c, out)); return out; };
const text = (n) => flat(n).map((x) => x._text || "").join(" ");
const cards = () => document.querySelector("#engineCards").children;
"""


class TestBackend:
    def test_cards_have_build_and_model_count(self, app_module, monkeypatch):
        monkeypatch.setattr(app_module, "pkg_version", lambda name: "9.9.9")
        monkeypatch.setattr(app_module, "_complete_models", lambda: {"org/a", "org/b"})
        monkeypatch.setattr(app_module, "_snapshot_dir", lambda repo: app_module.APP_DIR)
        monkeypatch.setattr(
            app_module.engines.OPTIQ, "check_model", lambda repo, snap: None, raising=False
        )
        by_id = {c["id"]: c for c in app_module._engine_cards()}
        assert by_id["mlx"]["build"] == "9.9.9" and by_id["mlx"]["models"] == 2
        assert by_id["optiq"]["models"] == 2
        assert by_id["splash"]["models"] is None  # never starts: no count

    def test_a_refused_model_is_not_counted(self, app_module, monkeypatch):
        monkeypatch.setattr(app_module, "_complete_models", lambda: {"org/a", "org/b"})
        monkeypatch.setattr(app_module, "_snapshot_dir", lambda repo: app_module.APP_DIR)

        def check(repo, snap):
            if repo == "org/b":
                raise app_module.engine_runtime.Refused("images")

        monkeypatch.setattr(app_module.engines.OPTIQ, "check_model", check, raising=False)
        cards = {c["id"]: c for c in app_module._engine_cards()}
        assert cards["optiq"]["models"] == 1

    def test_the_snapshot_carries_the_cards(self, app_module):
        engines = app_module.STATE.snapshot()["server"]["engines"]
        assert {"build", "models"} <= set(engines[0])


class TestPage:
    def test_has_the_page_the_check_button_and_one_card_list(self):
        assert 'id="view-engines"' in HTML and 'id="engineCheckBtn"' in HTML
        assert HTML.count('id="engineCards"') == 1
        assert "Other engines" not in HTML  # the old block left Setup

    def test_ids_are_unique(self):
        ids = re.findall(r'\bid="([^"]+)"', HTML)
        assert len(ids) == len(set(ids))


@needs_node
class TestScript:
    def test_every_engine_gets_a_card_with_count_build_and_state(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          render(withEngines([mlx, optiq, splash]));
          return [cards().length, text(cards()[0]), text(cards()[1]), document.querySelector("#engineSummary").textContent];""",
        )
        assert out[0] == 3
        assert (
            "MLX (built in)" in out[1]
            and "3 models" in out[1]
            and "0.32.2" in out[1]
            and "installed" in out[1]
        )
        assert "OptiQ" in out[2] and "2 models" in out[2] and "not installed" in out[2]
        assert out[3] == "1 of 3 installed"

    def test_unavailable_engine_says_why_and_has_no_buttons(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          render(withEngines([mlx, optiq, splash]));
          const c = cards()[2];
          return [text(c), flat(c).filter((n) => n.dataset?.engine).length];""",
        )
        assert "security review pending" in out[0] and out[1] == 0

    def test_details_open_on_the_chevron_and_list_what_is_missing(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          render(withEngines([mlx, optiq, splash]));
          const detail = () => flat(cards()[0]).find((n) => n.className === "eng-more").hidden;
          const before = detail();
          flat(cards()[0]).find((n) => n.dataset?.expandEngine).listeners.click();
          return [before, detail(), text(cards()[0]).includes("API key")];""",
        )
        assert out == [True, False, True]

    def test_install_posts_for_that_engine(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          render(withEngines([mlx, optiq, splash]));
          respond = () => reply({ ok: true });
          const b = flat(cards()[1]).find((n) => n.dataset?.action === "install");
          await b.listeners.click();
          const c = calls.find((x) => x.path === "/api/engines/install");
          return JSON.parse(c.opts.body);""",
        )
        assert out == {"engine": "optiq"}

    def test_check_for_updates_asks_the_app_and_says_so(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          respond = () => reply({ mlx_update: false });
          await checkEngineUpdates();
          return [calls.some((c) => c.path === "/api/versions"), document.querySelector("#toast").textContent];""",
        )
        assert out[0] is True and "up to date" in out[1]

    def test_an_update_is_named_on_the_card(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          const s = { ...withEngines([mlx, optiq, splash]), versions: { mlx_update: true } };
          state.snapshot = s; render(s);
          return text(cards()[0]);""",
        )
        assert "update ready" in out

    def test_user_text_is_a_text_node(self, tmp_path):
        out = run(
            tmp_path,
            ENGINES
            + """
          render(withEngines([{ ...optiq, name: "<img src=x>" }]));
          return document.querySelector("#engineCards").innerHTML.includes("<img");""",
        )
        assert out is False
