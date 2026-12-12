"""Row 1843: the server card, ready banner, guide, configuration forms and the Activity list.

ui scripts run under node against the stub DOM. Model, prompt and reply text must only
ever go into text nodes: a hostile name is drawn as plain text and no markup is built.
"""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run
from ui_files import UI, page_scripts, page_styles

HOSTILE = '<img src=x onerror="alert(1)">'
MODEL = "mlx-community/Llama-3.2-3B-Instruct-4bit"

SERVER = """
const optiq = { id: "optiq", name: "OptiQ", direct: true, selectable: true, installable: true,
  anthropic: true, state: "installed", port: 8080, missing: [] };
const mlx = { id: "mlx", name: "MLX (built in)", direct: false, selectable: true, state: "installed",
  missing: [] };
const up = (over = {}) => snap({ server: { running: true, ready: true, engine: "optiq",
  repo: "mlx-community/Llama-3.2-3B-Instruct-4bit", repos: ["mlx-community/Llama-3.2-3B-Instruct-4bit"],
  engines: [mlx, optiq], port: 8080, wanted_port: 8080, endpoint: "http://127.0.0.1:8080/v1",
  connections: 2, key_mode: "new", key_pending: false, open_start: false, lines: [],
  started_at: "2026-01-01 10:00:00", pid: 7, tool_support: {}, ...over },
  models: [{ repo: "mlx-community/Llama-3.2-3B-Instruct-4bit", complete: true, size_h: "2 GB" }] });
const down = (over = {}) => snap({ server: { running: false, engines: [mlx, optiq], port: 8080,
  wanted_port: 8080, endpoint: "http://127.0.0.1:8080/v1", connections: null, key_mode: "new",
  key_pending: false, open_start: false, lines: [], tool_support: {}, ...over } });
const text = (id) => document.querySelector(id).textContent;
const everyText = () => [...$$nodes.values()].map((n) => n.textContent + JSON.stringify(n.attrs)
  + n.value).join("|");
"""


def js(tmp_path, body):
    return run(tmp_path, SERVER + body)


# ---- registration ---------------------------------------------------------------------
def test_the_new_files_are_linked_in_load_order():
    scripts, styles = page_scripts(), page_styles()
    assert "activity.js" in scripts and scripts.index("activity.js") < scripts.index("app.js")
    assert {"server.css", "activity.css"} <= set(styles)
    assert (UI / "activity.js").is_file() and (UI / "server.css").is_file()


def test_activity_builds_everything_from_dom_calls_only():
    source = (UI / "activity.js").read_text("utf-8")
    assert "innerHTML" not in source and "insertAdjacentHTML" not in source
    assert "outerHTML" not in source and "document.write" not in source


# ---- F04, F05: the server card ----------------------------------------------------------
@needs_node
def test_a_ready_server_shows_state_engine_model_quant_and_connections(tmp_path):
    out = js(
        tmp_path,
        'render(up()); return ["#sideState", "#sideEngine",'
        ' "#sideModel", "#sideQuant", "#sideConnections"].map(text);',
    )
    assert out == ["Ready", "OptiQ", "Llama-3.2-3B-Instruct-4bit", "4-bit", "2 connected"]


@needs_node
def test_a_stopped_server_offers_start_and_hides_the_figures(tmp_path):
    out = js(
        tmp_path,
        'render(down()); return [text("#sideState"),'
        ' text("#sideConnections"), document.querySelector("#sideProgress").hidden];',
    )
    assert out == ["Stopped", "—", True]


@needs_node
def test_connections_are_said_in_words(tmp_path):
    out = js(
        tmp_path,
        "const r = []; for (const n of [0, 1, 5]) { render(up({ connections: n }));"
        ' r.push(text("#sideConnections")); } return r;',
    )
    assert out == ["none connected", "1 connected", "5 connected"]


@needs_node
def test_the_progress_line_names_loading_and_stopping(tmp_path):
    out = js(
        tmp_path,
        """
      render(up({ ready: false, starting: true }));
      const loading = [text("#sideState"), text("#sideProgress"), document.querySelector("#sideProgress").hidden];
      state.stopping = true; render(up());
      const stopping = [text("#sideProgress"), document.querySelector("#sideProgress").hidden];
      render(down()); state.stopping = true; render(down());
      return [loading, stopping, document.querySelector("#sideProgress").hidden];""",
    )
    assert out[0][0] == "Loading" and out[0][1].startswith("Loading") and out[0][2] is False
    assert out[1] == ["Stopping…", False]
    assert out[2] is True  # nothing is running: the line goes away


@needs_node
def test_the_quant_badge_reads_the_bits_from_the_name(tmp_path):
    out = js(
        tmp_path,
        'return ["a/b-4bit", "a/b-8bit-DWQ", "a/b-6-bit", "a/plain", "a/b-16bit",'
        ' "a/3bitwise"].map(quantOf);',
    )
    assert out == ["4-bit", "8-bit", "6-bit", "", "16-bit", ""]


@needs_node
def test_a_hostile_model_name_is_text_on_the_card(tmp_path):
    out = js(
        tmp_path,
        f"""
      const bad = {HOSTILE!r}; const s = up({{ repo: "x/" + bad, repos: ["x/" + bad] }});
      s.models = [{{ repo: "x/" + bad, complete: true, size_h: "1 GB" }}]; render(s);
      return [text("#sideModel"), document.querySelector("#sideModel").writes];""",
    )
    assert out[0] == f"{HOSTILE}" and out[1] == 0


@needs_node
def test_the_stop_button_stops_a_running_server_and_says_stopping(tmp_path):
    # One button: while the server runs it reads Stop; pressing it stops the server.
    out = js(
        tmp_path,
        """
      render(up()); respond = () => reply({ ok: true });
      document.querySelector("#serverStartBtn").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      return [calls.filter((c) => c.path === "/api/server/stop").length, state.stopping];""",
    )
    assert out == [1, True]


@needs_node
def test_the_guide_start_step_goes_to_the_server_page(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); showView("logs");
      document.querySelector("#guideGoStart").listeners.click({});
      return [state.view, calls.filter((c) => c.path === "/api/server/start").length];""",
    )
    assert out == ["server", 0]


# ---- F06, F07: ready banner and guide -----------------------------------------------------
@needs_node
def test_the_ready_banner_names_model_and_engine_only_when_ready(tmp_path):
    out = js(
        tmp_path,
        """
      const b = document.querySelector("#serverBanner");
      render(up()); const ready = [b.hidden, text("#bannerText")];
      render(up({ ready: false })); const loading = b.hidden;
      render(down()); return [ready, loading, b.hidden];""",
    )
    assert out[0][0] is False
    assert "Llama-3.2-3B-Instruct-4bit" in out[0][1] and "OptiQ" in out[0][1]
    assert out[1] is True and out[2] is True


@needs_node
def test_the_guide_marks_each_step_from_what_is_true(tmp_path):
    out = js(
        tmp_path,
        """
      const done = () => ["guideInstall", "guideModel", "guideStart", "guideConnect"]
        .map((id) => document.querySelector("#" + id).classList.contains("done"));
      render(snap({ versions: { mlx_missing: true }, models: [], server: down().server }));
      const none = done();
      render(down()); const model = done();
      render(up()); const running = done();
      return [none, model, running];""",
    )
    assert out[0] == [False, False, False, False]
    assert out[1] == [True, True, False, False]
    assert out[2][:3] == [True, True, True]


@needs_node
def test_the_guide_opens_and_closes_from_its_button(tmp_path):
    out = js(
        tmp_path,
        """
      const panel = document.querySelector("#guidePanel");
      render(up()); const first = panel.hidden;
      document.querySelector("#guideToggle").listeners.click({});
      const second = panel.hidden;
      document.querySelector("#guideToggle").listeners.click({});
      return [first, second, panel.hidden];""",
    )
    assert out[1] != out[2]


# ---- F18: port ---------------------------------------------------------------------------
@needs_node
def test_a_port_that_is_not_a_number_in_range_is_said_before_anything_is_sent(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const input = document.querySelector("#cfgPort");
      const said = [];
      for (const v of ["", "abc", "80", "70000", "9091.5"]) {
        input.value = v; document.querySelector("#cfgPortSave").listeners.click({});
        said.push(text("#cfgPortError"));
      }
      return [said, calls.filter((c) => c.path === "/api/server/config").length];""",
    )
    assert all("1024" in line and "65535" in line for line in out[0])
    assert out[1] == 0


@needs_node
def test_a_good_port_is_sent_and_a_refusal_stays_on_the_card(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const input = document.querySelector("#cfgPort");
      respond = (p, o) => p === "/api/server/config"
        ? Promise.resolve({ ok: false, statusText: "x",
          json: async () => ({ error: "Another program uses port 9091. Quit it." }) })
        : reply({});
      input.value = "9091";
      document.querySelector("#cfgPortSave").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      const sent = calls.find((c) => c.path === "/api/server/config");
      return [JSON.parse(sent.opts.body), text("#cfgPortError")];""",
    )
    assert out[0] == {"port": 9091}
    assert "Another program" in out[1]


@needs_node
def test_a_port_that_waits_for_a_restart_makes_apply_changes_possible(tmp_path):
    out = js(
        tmp_path,
        """
      render(up()); const quiet = serverPending();
      render(up({ wanted_port: 9091 })); const waiting = serverPending();
      return [quiet, waiting, text("#cfgPortNote")];""",
    )
    assert out[0] is False and out[1] is True
    assert "9091" in out[2] and "8080" in out[2]


@needs_node
def test_the_port_box_keeps_what_is_being_typed_over_a_poll(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const input = document.querySelector("#cfgPort");
      input.value = "9999"; input.listeners.input({});
      render(down()); return input.value;""",
    )
    assert out == "9999"


# ---- F20, F21: key -----------------------------------------------------------------------
@needs_node
def test_the_key_state_is_said_and_the_key_is_never_drawn(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const a = text("#cfgKeyState");
      render(down({ key_mode: "own" })); const b = text("#cfgKeyState");
      return [a, b];""",
    )
    assert "new key" in out[0].lower() and "own key" in out[1].lower()


@needs_node
def test_a_typed_key_is_sent_once_then_cleared_and_never_in_the_page(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const key = "sk-optiq-" + "Zq9".repeat(14);
      const input = document.querySelector("#cfgKeyInput");
      respond = () => reply({ ok: true, mode: "own" });
      input.value = key;
      document.querySelector("#cfgKeySet").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      const sent = calls.find((c) => c.path === "/api/server/key/set");
      return [JSON.parse(sent.opts.body).key === key, input.value, everyText().includes(key),
        input.attrs.type];""",
    )
    assert out == [True, "", False, "password"]


@needs_node
def test_a_refused_key_is_said_without_repeating_it(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); const input = document.querySelector("#cfgKeyInput");
      respond = () => Promise.resolve({ ok: false, statusText: "x",
        json: async () => ({ error: "A key starts with sk-optiq-. Nothing was saved." }) });
      input.value = "hunter2-secret-text";
      document.querySelector("#cfgKeySet").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      return [text("#cfgKeyError"), everyText().includes("hunter2-secret-text")];""",
    )
    assert "Nothing was saved" in out[0] and out[1] is False


@needs_node
def test_generate_and_forget_call_the_key_routes(tmp_path):
    out = js(
        tmp_path,
        """
      render(down()); respond = () => reply({ ok: true, mode: "own" });
      document.querySelector("#cfgKeyGenerate").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      document.querySelector("#cfgKeyForget").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      return calls.map((c) => c.path).filter((p) => p.includes("/key/"));""",
    )
    assert out == ["/api/server/key/generate", "/api/server/key/clear"]


@needs_node
def test_a_key_that_waits_for_a_restart_is_said_and_makes_apply_changes_possible(tmp_path):
    out = js(
        tmp_path,
        'render(up({ key_pending: true })); return [serverPending(), text("#cfgKeyNote")];',
    )
    assert out[0] is True and "Apply changes" in out[1]


@needs_node
def test_the_mlx_engine_says_it_has_no_key(tmp_path):
    out = js(tmp_path, 'state.engine = "mlx"; render(down()); return text("#cfgKeyEngine");')
    assert "no key" in out.lower()


# ---- F23: open start ---------------------------------------------------------------------
@needs_node
def test_the_open_start_box_follows_the_app_and_saves_a_change(tmp_path):
    out = js(
        tmp_path,
        """
      const box = document.querySelector("#cfgOpenStart");
      render(down({ open_start: true })); const on = box.checked;
      respond = () => reply({ ok: true });
      box.checked = false; box.listeners.change({});
      await new Promise((r) => setTimeout(r, 0));
      const sent = calls.find((c) => c.path === "/api/server/config");
      return [on, JSON.parse(sent.opts.body)];""",
    )
    assert out == [True, {"open_start": False}]


# ---- F14 to F16: Activity -----------------------------------------------------------------
ROWS = """
const rows = [
  { id: 3, kind: "chat", at: "10:03:00", model: "org/zeta", engine: "mlx", status: "error",
    error: "boom", elapsed_s: null },
  { id: 2, kind: "chat", at: "10:02:00", model: "org/alpha", engine: "optiq", status: "completed",
    elapsed_s: 2.5, tps: 40.2, reply_tokens: 100 },
  { id: 1, kind: "chat", at: "10:01:00", model: "org/alpha", engine: "optiq", status: "running" },
];
const tiles = { in_flight: 1, requests: 3, completed: 1, errors: 1, avg_latency_s: 2.5,
  tokens_per_s: 40.2 };
const names = () => document.querySelector("#reqList").children.map((li) => li.textContent);
"""


@needs_node
def test_the_six_tiles_show_this_apps_figures(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + """
      renderRequests({ tiles, requests: rows });
      return ["in_flight", "requests", "completed", "errors", "avg_latency_s", "tokens_per_s"]
        .map((k) => text("#tile-" + k));""",
    )
    assert out == ["1", "3", "1", "1", "2.5 s", "40.2 tok/s"]


@needs_node
def test_unknown_averages_show_a_dash(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + """
      renderRequests({ tiles: { ...tiles, avg_latency_s: null, tokens_per_s: null }, requests: [] });
      return [text("#tile-avg_latency_s"), text("#tile-tokens_per_s"),
        document.querySelector("#reqEmpty").hidden];""",
    )
    assert out == ["—", "—", False]


@needs_node
def test_the_list_filters_by_search_and_status(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + """
      renderRequests({ tiles, requests: rows });
      const all = names().length;
      document.querySelector("#reqSearch").value = "alpha";
      document.querySelector("#reqSearch").listeners.input({});
      const found = names().length;
      document.querySelector("#reqStatus").value = "completed";
      document.querySelector("#reqStatus").listeners.change({});
      const both = names();
      document.querySelector("#reqSearch").value = "";
      document.querySelector("#reqSearch").listeners.input({});
      document.querySelector("#reqStatus").value = "errors";
      document.querySelector("#reqStatus").listeners.change({});
      return [all, found, both.length, names().length];""",
    )
    assert out == [3, 2, 1, 1]


@needs_node
def test_a_hostile_model_name_in_the_list_is_text_and_builds_no_markup(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + f"""
      const bad = {HOSTILE!r};
      renderRequests({{ tiles, requests: [{{ ...rows[1], model: bad }}] }});
      const list = document.querySelector("#reqList");
      return [list.textContent.includes(bad), list.writes, list.children.length];""",
    )
    assert out == [True, 0, 1]


@needs_node
def test_choosing_a_row_loads_and_shows_its_detail_as_text(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + f"""
      const bad = {HOSTILE!r};
      respond = (p) => reply({{ ...rows[1], first_s: 0.42, prompt_tokens: 20, reply_tokens: 4,
        cached_tokens: 12, stop_reason: "stop", prompt: "[user] " + bad, reply: "hi <b>there</b>",
        text_kept: true }});
      renderRequests({{ tiles, requests: rows }});
      const button = document.querySelector("#reqList").children[1].children[0];
      button.listeners.click({{}});
      await new Promise((r) => setTimeout(r, 0));
      const detail = document.querySelector("#reqDetail");
      return [detail.textContent, detail.writes, calls.some((c) => c.path === "/api/requests?id=2")];""",
    )
    shown, writes, asked = out
    assert asked and writes == 0
    for part in ("0.42", "12", "stop", "20", HOSTILE, "hi <b>there</b>", "optiq"):
        assert part in shown, part


@needs_node
def test_a_detail_without_kept_text_says_why(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + """
      respond = () => reply({ ...rows[1], prompt: "", reply: "", text_kept: false });
      renderRequests({ tiles, requests: rows });
      document.querySelector("#reqList").children[1].children[0].listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      return text("#reqDetail");""",
    )
    assert "Save history is off" in out


@needs_node
def test_the_list_follows_the_polls_only_while_the_activity_page_is_open(tmp_path):
    out = js(
        tmp_path,
        """
      respond = () => reply({ tiles: {}, requests: [] });
      showView("server"); render(down()); renderActivity(down());
      const closed = calls.filter((c) => c.path === "/api/requests").length;
      showView("logs"); renderActivity(down());
      return [closed, calls.filter((c) => c.path === "/api/requests").length > 0];""",
    )
    assert out == [0, True]


@needs_node
def test_clear_requests_asks_then_calls_the_route(tmp_path):
    out = js(
        tmp_path,
        ROWS
        + """
      respond = () => reply({ ok: true });
      renderRequests({ tiles, requests: rows });
      document.querySelector("#reqClear").listeners.click({});
      await new Promise((r) => setTimeout(r, 0));
      return calls.filter((c) => c.path === "/api/requests/clear").length;""",
    )
    assert out == 1


def test_the_stylesheets_have_the_layout_rules_of_the_spec():
    css = " ".join((UI / "activity.css").read_text("utf-8").split())
    assert re.search(r"\.req-tiles \{[^}]*repeat\(3, 1fr\)", css)
    assert re.search(r"grid-template-columns: 380px", css)
    assert "@container" in css and "900px" in css
