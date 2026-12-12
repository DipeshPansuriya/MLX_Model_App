/* MLX Studio: server card edits, start at login and the connection test.
   Decision (row 1936): the tool cards ("Tools") stay inside the Overview panel of the
   server page. They are copy-only help, so they get no page of their own. */

// Where focus goes when its button cannot be used: never Start or Stop. The add
// button lives in a collapsed disclosure, so a closed one is skipped for its summary.
function spareControl() {
  const add = $("#serverAddBtn");
  if (add.disabled) return $("#serverBackground");
  return visibleAdd() ? add : $("#serverAddDetails").querySelector("summary");
}

// The add button is only reachable while the disclosure holding it is open.
function visibleAdd() {
  const details = $("#serverAddDetails");
  return !details || details.open;
}

// A start has been sent and the server it makes is not on screen yet.
const startOnItsWay = () => !!(state.serverSending || state.server?.starting);

// An edit of the card. Back to what runs, the card follows the server again; while
// a start is on its way the old server is about to go, so the edit is kept.
function editServerSet(next) {
  const server = state.server;
  const busy = startOnItsWay();
  if (busy) state.keptSet = true;
  state.serverDraft =
    !busy && server?.running && sameSet(next, runningSet(server)) ? null : next;
  serverCardChanged();
}

function serverCardChanged() {
  state.serverStartError = "";
  paintServerCard();
  if (state.snapshot) renderToolsWarning(state.snapshot.server);
}

function addServerModel() {
  const repo = $("#serverModelSelect").value;
  const set = serverSet();
  if (!repo || set.includes(repo) || set.length >= MAX_SERVER_MODELS) return;
  showAddPicker(false);
  editServerSet([...set, repo]);
  setText($("#serverSetStatus"), `Added ${displayName(repo)}.`);
  const add = $("#serverAddBtn");
  const row = Array.from($("#serverModelList").querySelectorAll("[data-remove]"))
    .find((btn) => btn.dataset.remove === repo);
  if (add.disabled && row) row.focus();
  else if (visibleAdd()) add.focus();
  else $("#serverAddDetails").querySelector("summary").focus();
}

function removeServerModel(repo) {
  editServerSet(serverSet().filter((other) => other !== repo));
  setText($("#serverSetStatus"), `Removed ${displayName(repo)}.`);
  const next = $("#serverModelList").querySelectorAll("[data-remove]")[0];
  if (serverSet().length && next) next.focus();
  else if (visibleAdd()) $("#serverAddBtn").focus();
  else $("#serverAddDetails").querySelector("summary").focus();
}

// Warn only for models marked as unable to call tools; unmarked means unknown.
function renderToolsWarning(server) {
  const support = server.tool_support || {};
  const choice = serverChoice();
  const repos = server.running
    ? (server.repos?.length ? server.repos : [server.repo])
    : [choice.repo];
  const without = repos.filter((repo) => support[repo] === false);
  const warn = without.length > 0;
  $("#serverToolsWarn").hidden = !warn;
  if (!warn) return;
  const verified = Object.keys(support).find((r) => support[r]);
  setText($("#serverToolsWarnText"),
    (repos.length > 1 ? `${without.map(displayName).join(", ")}: ` : "") +
    "Agent clients will not get tool calls from it; they may show them as plain text." +
    (verified ? ` For tool use, choose ${modelLabel(verified)}.` : ""));
}

/* ───────────── start at login ───────────── */
// Asked when the page is shown and when the running server changes.
function watchAutostart(server) {
  if (state.view !== "server") {
    state.autostartAt = null;
    return;
  }
  const at = `${server?.pid} ${!!server?.ready}`;
  if (state.autostartAt === at) return;
  state.autostartAt = at;
  loadAutostart();
}

async function loadAutostart() {
  const before = state.autostartChanges;
  let found;
  try {
    found = await api("/api/autostart");
  } catch (_) {
    state.autostartAt = null; // asked again with the next poll
    return;
  }
  // Read before or during a change: it must not overwrite what the change answered.
  if (state.autostartBusy || before !== state.autostartChanges) {
    state.autostartAt = null;
    return;
  }
  state.autostart = found;
  paintAutostart();
  paintServerCard();
}

// Why the switch cannot be turned on. It can always be turned off.
function autostartBlock(auto) {
  if (!auto) return "Reading…";
  if (auto.enabled) return "";
  if (!auto.available) return auto.unavailable_reason;
  if (!auto.default) return "Choose a default model first: pick it above, then press Set as default model.";
  return auto.autostart_refusal || "";
}

function paintAutostart() {
  const auto = state.autostart;
  const block = autostartBlock(auto);
  const chosen = auto?.default;
  $("#setDefault").setAttribute("aria-disabled", String(state.autostartBusy));
  $("#autostartSwitch").checked = !!auto?.enabled;
  $("#autostartSwitch").setAttribute("aria-disabled", String(state.autostartBusy || !!block));
  setText($("#defaultState"), !auto ? "" : !chosen ? "No default model."
    : `Default model: ${modelLabel(chosen.repo)} (${chosen.engine === "mlx" ? "MLX"
      : engineInfo(chosen.engine)?.name || chosen.engine}). Its saved server settings apply.`);
  setText($("#autostartWhy"), block || (auto.enabled
    ? "On: the server starts at your next login." : "Off: nothing starts at login."));
  setText($("#autostartNote"), auto?.password_note || "");
  const last = auto?.last;
  setText($("#autostartLast"), last
    ? `Last login start (${last.at}): ${last.result}${last.reason ? `. ${last.reason}` : ""}` : "");
  setText($("#autostartProblem"), state.autostartError || auto?.problem || "");
}

async function changeAutostart(path, body) {
  if (state.autostartBusy) return;
  Object.assign(state, { autostartBusy: true, autostartError: "" });
  paintAutostart();
  try {
    state.autostart = await api(path, { method: "POST", body: JSON.stringify(body) });
  } catch (err) {
    state.autostartError = err.message;
  }
  state.autostartBusy = false;
  state.autostartChanges += 1;
  paintAutostart();
  paintServerCard();
}

// The model, engine and route as the card above shows them.
function setDefaultModel() {
  const [repo = ""] = serverSet();
  return changeAutostart("/api/autostart/default",
    { repo, engine: engineId(), anthropic: anthropicWanted() });
}

function switchAutostart() {
  const wanted = $("#autostartSwitch").checked;
  if ($("#autostartSwitch").getAttribute("aria-disabled") === "true") {
    paintAutostart(); // puts the box back
    return;
  }
  return changeAutostart("/api/autostart", { enabled: wanted });
}

/* ───────────── test connection ───────────── */
const TEST_POLL_MS = 1000;
const TEST_POLL_MISSES = 5; // polls in a row that may fail before the test is given up
const TEST_MARK = "mlx-testing"; // kept over a reload while a test is followed
const TEST_WORDS = {
  pass: ["ok", "Passed"], warn: ["warn", "Check"],
  fail: ["bad", "Failed"], skipped: ["", "Not tried"],
};

function testRow(row) {
  const [tone, word] = TEST_WORDS[row?.status] || TEST_WORDS.fail;
  return `<span class="pill ${tone}">${word}</span> ${esc(row?.detail)}`;
}

// A result belongs to one running server: another one starts empty.
function paintTest(server) {
  const test = state.test;
  const pid = server?.running && server.ready ? server.pid : null;
  if (test.pid !== pid) {
    Object.assign(test, { pid, result: null, error: "" });
    if (pid !== null && !test.running && testMarked()) resumeTest();
  }
  // Not disabled: that would drop the keyboard focus. testConnection ignores the press.
  $("#testBtn").setAttribute("aria-disabled", String(pid === null || test.running));
  $("#testResults").hidden = !(test.result || (test.running && pid !== null));
  const rows = test.result || {};
  setHTML($("#testReply"), test.running ? "Testing…" : test.result ? testRow(rows.reply) : "");
  setHTML($("#testTool"), test.running ? "Testing…" : test.result ? testRow(rows.tool) : "");
  setText($("#testError"), test.error);
}

function markTest(on) {
  try {
    if (on) sessionStorage.setItem(TEST_MARK, "1");
    else sessionStorage.removeItem(TEST_MARK);
  } catch (_) { /* storage refused: a reload then forgets the test */ }
}

function testMarked() {
  try { return !!sessionStorage.getItem(TEST_MARK); } catch (_) { return false; }
}

// Follows a test the app is still at work on: after a reload, a refused or lost
// start, or polls that stopped getting through.
async function resumeTest() {
  const found = await api("/api/server/test").catch(() => null);
  if (found?.running) await followTest(() => found);
}

async function testConnection() {
  if (state.test.running || state.test.pid === null) return;
  await followTest(() => api("/api/server/test", { method: "POST", body: "{}" }));
  if (state.test.error) await resumeTest();
}

async function followTest(start) {
  const test = state.test;
  if (test.running || test.pid === null) return;
  const asked = test.pid;
  Object.assign(test, { running: true, result: null, error: "" });
  markTest(true);
  paintTest(state.server);
  let result = null;
  let error = "";
  try {
    result = await start();
    // A slow model: the app keeps testing and is asked again, so no request times out.
    let missed = 0;
    while (result.running) {
      await new Promise((done) => setTimeout(done, TEST_POLL_MS));
      try {
        result = await api("/api/server/test");
        missed = 0;
      } catch (err) {
        if (err.answered || ++missed >= TEST_POLL_MISSES) throw err;
      }
    }
  } catch (err) {
    result = null;
    error = err.message;
  }
  test.running = false;
  markTest(false);
  // An answer about a server that is gone says nothing about this one.
  if (test.pid === asked && (!result || result.pid === asked)) Object.assign(test, { result, error });
  paintTest(state.server);
}

function fillSelect(sel, values, current) {
  const el = $(sel);
  if (!el) return;
  const prev = el.value;
  const rebuilt = setHTML(el, values.length
    ? values.map((v) => `<option value="${esc(v)}">${esc(modelLabel(v))}</option>`).join("")
    : `<option value="">No models installed</option>`);
  // Follow the app only when its model changes; otherwise keep the user's choice.
  const moved = el._current !== current;
  el._current = current;
  if (rebuilt || moved) {
    const want = (moved && current) || prev || current;
    if (want && values.includes(want)) el.value = want;
  }
  pickers[sel]?.sync(values);
}


/* tool cards */
// Setup text to copy for a tool. MLX Studio never writes into another tool's files.
// Only tools already named in this app have a name; the rest are generic by protocol.
const TOOL_SHOWN = 4;
const SVG_NS = "http://www.w3.org/2000/svg";
const TOOL_ICONS = {
  terminal: ["M3 4.5h14v11H3z", "M6 8.5l2.5 1.5L6 11.5", "M10.5 12H14"],
  chat: ["M3.5 4.5h13v8h-6l-3.5 3v-3h-3.5z"],
  code: ["M7.5 6.5L4 10l3.5 3.5", "M12.5 6.5L16 10l-3.5 3.5"],
  script: ["M5 3.5h7l3 3v10H5z", "M12 3.5v3h3", "M7.5 10h5M7.5 13h5"],
};
const TOOLS = [
  { id: "claude-code", title: "Claude Code", icon: "terminal", kind: "anthropic-cli", probe: "claude-code",
    text: "Coding agent in the terminal. Anthropic style." },
  { id: "dsh", title: "DeepSeek Harness", icon: "terminal", kind: "dsh",
    text: "Coding agent. OpenAI style; you choose the context window." },
  { id: "chat-openai", title: "Chat client, OpenAI style", icon: "chat", kind: "openai",
    text: "Any chat app that takes an OpenAI compatible address." },
  { id: "chat-anthropic", title: "Chat client, Anthropic style", icon: "chat", kind: "anthropic",
    text: "Any chat app that takes an Anthropic compatible address." },
  { id: "editor-openai", title: "Code editor plugin, OpenAI style", icon: "code", kind: "openai",
    text: "A plugin that asks for a base URL, a model and a key." },
  { id: "script-openai", title: "Script or library, OpenAI style", icon: "script", kind: "openai",
    text: "Your own program using an OpenAI compatible client." },
  { id: "script-anthropic", title: "Script or library, Anthropic style", icon: "script", kind: "anthropic",
    text: "Your own program using an Anthropic compatible client." },
];

function toolIcon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("class", "ico");
  svg.setAttribute("aria-hidden", "true");
  for (const d of TOOL_ICONS[name]) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.appendChild(path);
  }
  return svg;
}

// The text a card copies, read from the settings shown below it, and why it may not exist.
function toolSetup(tool) {
  const claude = $("#claudeSettings").textContent;
  switch (tool.kind) {
    case "openai":
      return { text: $("#openaiSettings").textContent, note: "" };
    case "dsh":
      return $("#copyDsh").disabled
        ? { text: "", note: "Type a context window under Settings text first." }
        : { text: $("#dshSettings").textContent, note: "" };
    default: {
      if ($("#copyClaude").hidden) return { text: "", note: claude };
      const lines = claude.split("\n");
      return { text: (tool.kind === "anthropic" ? lines.slice(0, -1) : lines).join("\n"), note: "" };
    }
  }
}

function toolMatches(tool, query) {
  const words = query.trim().toLowerCase();
  return !words || `${tool.title} ${tool.text}`.toLowerCase().includes(words);
}

async function copyToolSetup(tool) {
  const { text } = toolSetup(tool);
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    toast("Setup copied");
  } catch (_) {
    toast("Copy failed. Select the text under Settings text and press Command-C.", true);
  }
}

function toolCard(tool) {
  const { text, note } = toolSetup(tool);
  const seen = tool.probe && state.toolsFound ? state.toolsFound[tool.probe] : undefined;
  const dot = typeof seen === "boolean"
    ? dom("span", { cls: seen ? "tool-dot on" : "tool-dot",
      attrs: { role: "img", "aria-label": seen ? "Installed" : "Not found on this Mac",
        title: seen ? "Installed" : "Not found on this Mac" } })
    : null;
  return dom("div", { cls: "card tool-card", data: { title: tool.title }, attrs: { role: "listitem" } },
    dom("div", { cls: "tool-head" }, toolIcon(tool.icon),
      dom("div", { cls: "card-name", text: tool.title }), dot),
    dom("p", { cls: "hint", text: tool.text }),
    note ? dom("p", { cls: "hint", text: note }) : null,
    dom("button", { cls: "btn btn-mini tool-copy", text: "Copy setup",
      attrs: { type: "button", ...(text ? {} : { disabled: true }) },
      data: { key: `tc-${tool.id}` }, on: { click: () => copyToolSetup(tool) } }));
}

function paintToolCards() {
  const wrap = $("#toolGrid");
  if (!wrap) return;
  if (state.toolsFound === undefined && !state.toolsAsked) loadTools();
  const query = state.toolSearch || "";
  const hits = TOOLS.filter((tool) => toolMatches(tool, query));
  const limited = !query.trim() && !state.toolsAll;
  const shown = limited ? hits.slice(0, TOOL_SHOWN) : hits;
  const more = $("#toolMore");
  more.hidden = !!query.trim() || TOOLS.length <= TOOL_SHOWN;
  setText(more, state.toolsAll ? "Show fewer" : `Show all (${TOOLS.length})`);
  more.setAttribute("aria-expanded", String(!!state.toolsAll));
  $("#toolEmpty").hidden = hits.length > 0;
  const signature = JSON.stringify([shown.map((t) => [t.id, toolSetup(t)]), state.toolsFound]);
  paintRows(wrap, signature, () => shown.map(toolCard));
}

// Which known tools are on this Mac. A failed look leaves no dot, never a wrong one.
async function loadTools() {
  state.toolsAsked = true;
  try {
    state.toolsFound = (await api("/api/tools")).installed || null;
  } catch (_) {
    state.toolsFound = null;
  }
  paintToolCards();
}

function wireToolCards() {
  $("#toolSearch").addEventListener("input", () => {
    state.toolSearch = $("#toolSearch").value;
    paintToolCards();
  });
  $("#toolMore").addEventListener("click", () => {
    state.toolsAll = !state.toolsAll;
    paintToolCards();
  });
}
