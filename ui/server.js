/* MLX Studio: what a state refresh draws, the API Server card and engines. */

function render(snap) {
  state.snapshot = snap; // what the Start areas read about installs
  const { app, hardware, python, versions, models, server, downloads, install } = snap;
  // Before anything is drawn: every screen names a model through these.
  state.aliases = Object.fromEntries(
    models.filter((m) => m.alias).map((m) => [m.repo, m.alias]));
  if (state.aliasRepo && !models.some((m) => m.repo === state.aliasRepo)) hideAlias();

  if (!state.themeSaving) paintTheme(snap.ui?.theme);
  if (!state.historySaving) paintSaveHistory(snap.ui?.save_history);

  // sidebar
  setText($("#appVersion"), `v${app.version}`);
  setText($("#hwInfo"), `${hardware.chip}\n${hardware.ram} unified`);

  const updateAvailable =
    versions.mlx_update || versions.mlx_lm_update || versions.huggingface_hub_update ||
    versions.mlx_missing || app.update;
  $("#navUpdateDot").classList.toggle("hidden", !updateAvailable);

  renderChat(server);

  // server
  const held = document.activeElement;
  const unloaded = !!(server.running && server.load_failed);
  const runningDot = unloaded ? "dot-bad" : "dot-ok";
  setHTML($("#serverState"), server.running
    ? `<span class="dot ${runningDot}"></span>${esc(unloaded
      ? "Model not loaded: press Stop, then Start Server" : runningNames(server))}`
    : `<span class="dot dot-warn"></span>Stopped`);
  $("#navServerDot").className = "dot " + (server.running ? runningDot : "");
  setText($("#navServerText"),
    unloaded ? "model not loaded" : server.running ? "server running" : "server stopped");
  setText($("#endpointText"), server.endpoint);
  setText($("#serverModePill"), server.running
    ? (server.background ? "background" : "foreground")
    : "stopped");
  $("#serverModePill").className = "pill " +
    (server.running ? (server.background ? "ok" : "") : "warn");
  const notice = $("#serverNotice");
  if (server.down_notice) {
    notice.hidden = false;
    setText($("#serverNoticeText"), `${server.down_notice} Next: read Server output below, ` +
      "then press Restart, or choose the other engine or a smaller model.");
  } else {
    notice.hidden = true;
  }
  // Desktop notification the first time we observe the server going down.
  if (state.lastServerRunning && !server.running && server.down_notice) {
    notify("MLX Studio — API server down", server.down_notice);
    toast(server.down_notice, true);
  }
  state.lastServerRunning = server.running;
  // The box shows a running server's mode. Set once per server, so a later click
  // stays, and a stopped server keeps the mode for the next start. A new server
  // also replaces the edits on the card: the list shows what is really running.
  const mode = server.running ? `${server.pid}:${!!server.background}` : "";
  if (mode && mode !== state.serverMode) {
    // Edits made after that server's start was sent are the newer wish: they stay.
    if (!state.keptBox) {
      $("#serverBackground").checked = !!server.background;
      state.boxEngine = server.engine || "mlx";
      state.boxPick = {};
    }
    if (!state.keptSet) state.serverDraft = null;
    state.keptSet = state.keptBox = false;
    state.serverMode = mode;
    state.serverStartError = "";
  }
  state.server = server;
  if (server.running) {
    state.serverLast = runningSet(server);
    state.serverLastBackground = !!server.background;
    const engine = server.engine || "mlx";
    // MLX has no Anthropic switch, so it says nothing about it.
    const anthropic = engineInfo(engine)?.direct ? !!server.anthropic : undefined;
    state.serverRan = { engine, anthropic };
  } else if (!state.serverLast.length) {
    // Just opened: the card starts with the last set that came up.
    state.serverLast = server.last_models || [];
  }
  $("#serverApplyNotice").hidden = !server.apply_notice;
  setText($("#serverApplyText"), server.apply_notice || "");
  // Said once, whichever page is open.
  if (server.apply_notice && server.apply_notice !== state.lastApplyNotice) {
    toast(server.apply_notice, true);
  }
  state.lastApplyNotice = server.apply_notice;
  const sLog = $("#serverLog");
  if (sLog) {
    const atBottom = sLog.scrollTop + sLog.clientHeight >= sLog.scrollHeight - 40;
    const lines = server.lines || [];
    if (setText(sLog, lines.join("\n")) && atBottom) sLog.scrollTop = sLog.scrollHeight;
  }

  // settings
  setText($("#setAppVersion"), `v${app.version}`);
  setText($("#setAppLatest"), app.latest || (app.channel === "local build" ? "local build" : "unknown"));
  setText($("#setAppChannel"), app.channel || "—");
  const appPill = $("#setAppPill");
  if (app.update) {
    appPill.textContent = `update → ${app.latest}`;
    appPill.className = "pill warn";
  } else if (app.channel && app.channel !== "local build") {
    appPill.textContent = "up to date";
    appPill.className = "pill ok";
  } else {
    appPill.textContent = "local build";
    appPill.className = "pill";
  }

  const rel = app.release || {};
  const updPanel = $("#appUpdatePanel");
  // Only an https link is ever opened or copied.
  const url = /^https:\/\//i.test(rel.url || "") ? rel.url : "";
  if (app.update && url) {
    updPanel.hidden = false;
    setText($("#appUpdatePill"), `v${rel.version || app.latest}`);
    setText($("#appUpdateVersion"), `v${rel.version || app.latest}`);
    setText($("#appUpdateNotes"), rel.notes || "—");
    setText($("#appUpdateSha"), rel.sha256 || "not published");
    $("#appUpdateDownload").onclick = () => window.open(url, "_blank", "noopener");
    $("#appUpdateCopy").onclick = async () => {
      try { await navigator.clipboard.writeText(url); toast("Download link copied"); }
      catch (_) { toast("Copy failed", true); }
    };
  } else {
    updPanel.hidden = true;
  }
  setText($("#setPython"), python);
  setText($("#setHardware"), `${hardware.chip} · ${hardware.ram}`);
  setText($("#setCheckedAt"), versions.checked_at || "never");
  setPkg("setMlx", "setMlxPill", versions.mlx, versions.mlx_update && versions.mlx_target, versions.mlx_missing);
  setPkg("setMlxLm", "setMlxLmPill", versions.mlx_lm, versions.mlx_lm_update && versions.mlx_lm_target, versions.mlx_lm_missing);
  setPkg("setHf", "setHfPill", versions.huggingface_hub,
    versions.huggingface_hub_update && versions.huggingface_hub_target, false);

  const hint = $("#setupHint");
  if (versions.mlx_missing || versions.mlx_lm_missing) {
    hint.textContent = "MLX is not installed yet — install it to run local models.";
  } else if (versions.mlx_update || versions.mlx_lm_update || versions.huggingface_hub_update) {
    hint.textContent = "A newer verified package release can be installed.";
  } else if (versions.checked_at) {
    hint.textContent = "Everything is installed and up to date.";
  } else {
    hint.textContent = "";
  }

  const installLog = $("#installLog");
  if (install && install.lines && install.lines.length) {
    installLog.hidden = false;
    if (setText(installLog, install.lines.join("\n"))) installLog.scrollTop = installLog.scrollHeight;
  }

  // model dropdowns
  const ready = models.filter((m) => m.complete !== false).map((m) => m.repo);
  state.readyModels = ready;
  paintServerCard();
  renderSideServer(server);
  renderServerForms(server);
  // A Restart button goes away with its notice: leave the focus on something that stays.
  if (held === $("#serverRestartBtn") && $("#serverNotice").hidden) spareControl().focus();
  renderToolsWarning(server);
  paintTest(server);
  watchAutostart(server);
  renderModelCards(models, server, downloads);
  renderDownloads(downloads);
  renderCatalog();
  renderConfigPage(server);
  renderLoadTest(snap);
  globalThis.renderFeatures?.(snap);
  paintEngineCards(install);
  globalThis.renderActivity?.(snap);
}

// target is the version the Install button would apply, if newer than current.
function setPkg(valId, pillId, current, target, missing) {
  const val = $(`#${valId}`);
  const pill = $(`#${pillId}`);
  val.textContent = current || "not installed";
  if (missing || !current) {
    pill.textContent = "missing";
    pill.className = "pill bad";
  } else if (target) {
    pill.textContent = `update → ${target}`;
    pill.className = "pill warn";
  } else {
    pill.textContent = "installed";
    pill.className = "pill ok";
  }
}

/* ───────────── the API Server card ───────────── */
const MAX_SERVER_MODELS = 1;
const shortName = (repo) => String(repo || "").split("/").pop();
const aliasOf = (repo) =>
  (Object.hasOwn(state.aliases, repo) ? state.aliases[repo] : "");
// A short title, and a label for places with room for the actual name as well.
const displayName = (repo) => aliasOf(repo) || shortName(repo);
const modelLabel = (repo) => (aliasOf(repo) ? `${aliasOf(repo)} (${repo})` : repo);
const runningSet = (server) =>
  server?.repos?.length ? server.repos : server?.repo ? [server.repo] : [];
// Order does not make a different choice.
const sameSet = (a, b) => a.length === b.length && a.every((repo) => b.includes(repo));

// The names that are installed completely; all of them until the list has loaded.
const usable = (set) =>
  set.filter((repo) => !state.readyModels || state.readyModels.includes(repo));

// The model on the card: the user's edit, else what runs, else what ran last.
function serverSet() {
  const server = state.server;
  if (server?.running) return state.serverDraft || runningSet(server);
  // An older version may have remembered two models.
  return usable(state.serverDraft || state.serverLast).slice(0, MAX_SERVER_MODELS);
}

// The card differs from the running server, so Apply has something to do.
function serverPending() {
  const server = state.server;
  return !!server?.running && (!sameSet(serverSet(), runningSet(server)) ||
    engineChanged() || $("#serverBackground").checked !== !!server.background ||
    !!server.settings_pending || portWaits(server) || !!server.key_pending);
}

// The model fields of a start request.
function serverChoice(set = serverSet(), engine = engineId(), anthropic = anthropicWanted()) {
  const [repo = ""] = set;
  // No engine named means MLX.
  return engine === "mlx" ? { repo } : { repo, engine, anthropic };
}

/* ───────────── engines ───────────── */
const engineList = () => state.server?.engines || [];
const runningEngine = () => state.server?.engine || "mlx";
const engineId = () => state.engine || (state.server?.running ? runningEngine()
  : state.serverRan?.engine || state.server?.last_engine) || "mlx";
const engineInfo = (id = engineId()) => engineList().find((engine) => engine.id === id);
// The switch as the user left it; else as the server runs, or ran; else on.
const anthropicWanted = () => state.anthropic ?? (state.server?.running
  ? (engineInfo(runningEngine())?.direct ? !!state.server.anthropic : true)
  : state.serverRan?.anthropic ?? state.server?.last_anthropic ?? true);

// "Run in background": what was clicked here, else the running server's mode, else
// the saved choice. With none, on for OptiQ and off for MLX (it has no password).
function backgroundFor(engine) {
  const server = state.server;
  return state.boxPick[engine] ??
    (server.running && engine === runningEngine() ? !!server.background
      : server.last_background?.[engine] ?? engine !== "mlx");
}

// The box follows the engine selection.
function paintBackground() {
  const engine = engineId();
  if (engine === state.boxEngine) return;
  state.boxEngine = engine;
  $("#serverBackground").checked = backgroundFor(engine);
}

function engineChanged() {
  const server = state.server;
  if (!server?.running) return false;
  if (engineId() !== runningEngine()) return true;
  return !!engineInfo()?.anthropic && anthropicWanted() !== !!server.anthropic;
}

// Whether the chosen engine can serve the model, as the app says.
async function loadEligibility(engine, repo) {
  const install = engineInfo(engine)?.state;
  const key = `${engine} ${repo} ${install}`;
  if (state.eligibilityKey === key) return;
  state.eligibilityKey = key;
  state.eligibility = null;
  try {
    const { engines } = await api(`/api/engines${repoQuery(repo)}`);
    if (state.eligibilityKey !== key) return;
    state.eligibility = engines.find((entry) => entry.id === engine) || null;
    paintServerCard();
  } catch (_) {
    state.eligibilityKey = "";
  }
}

function engineReason(set) {
  const engine = engineInfo();
  if (!engine?.direct) return "";
  if (!set.length) return "";
  loadEligibility(engine.id, set[0]);
  const found = state.eligibility;
  return found && found.id === engine.id && !found.eligible ? found.reason : "";
}

function paintEngine(set) {
  const select = $("#engineSelect");
  setHTML(select, engineList().map((engine) =>
    `<option value="${esc(engine.id)}"${engine.selectable ? "" : " disabled"}>` +
    `${esc(engine.name)}${engine.selectable ? "" : ` (${esc(engine.reason)})`}</option>`).join(""));
  const engine = engineInfo();
  select.value = engineId();
  $("#anthropicBox").hidden = !engine?.anthropic;
  $("#engineAnthropic").checked = anthropicWanted();
  showLine("#engineWhy", engineNeed(engineId()) ? "" : engineReason(set));
  paintInstall("server", engineId());
  const missing = engine?.missing || [];
  const box = $("#engineMissing");
  if (box.hidden && missing.length) box.open = true;
  box.hidden = !missing.length;
  setText($("#engineMissingTitle"), `Not available with this engine (${missing.length})`);
  setHTML($("#engineMissingList"), missing.map(([what, why]) =>
    `<li>${esc(what)}: ${esc(why)}</li>`).join(""));
  paintClientSettings(engine);
}

/* ───────────── install from the Start area ───────────── */
const PACKAGE_KINDS = ["install", "update", "reinstall"];

// What the engine still needs before it can start, or null.
function engineNeed(id) {
  const versions = state.snapshot?.versions || {};
  if (id !== "mlx") {
    const found = engineInfo(id)?.state;
    return ["not_installed", "unsupported", "broken", "update"].includes(found) ? found : null;
  }
  return versions.mlx_missing || versions.mlx_lm_missing ? "not_installed" : null;
}

// The box under a Start button: ``prefix`` is "server" or "lt".
function paintInstall(prefix, id) {
  const need = engineNeed(id);
  $(`#${prefix}Install`).hidden = !need;
  if (!need) return;
  const install = state.snapshot?.install || {};
  const kind = String(install.kind || "");
  const mine = id === "mlx" ? PACKAGE_KINDS.includes(kind) : kind.startsWith(`${id} `);
  const lines = install.lines || [];
  const name = id === "mlx" ? "MLX" : engineInfo(id)?.name || id;
  const never = need === "unsupported";
  const busy = !!install.running;
  const failed = mine && !busy && lines.length > 0;
  let words;
  if (never) {
    words = `${engineInfo(id)?.unsupported || ""} ${name} cannot be installed on this Mac. ` +
      "Press Use MLX instead.";
  } else if (busy) {
    words = mine ? `Installing ${name}… This can take several minutes. Start when it is done.`
      : `${name} is not installed. Another install is running: wait for it to finish.`;
  } else if (failed) {
    const reason = [...lines].reverse().find((line) => /^error/i.test(line)) || lines.at(-1);
    words = `The install did not finish: ${reason.replace(/^error:\s*/i, "")}. Check the ` +
      "internet connection and free disk space, then press Install again" +
      (id === "mlx" ? "." : ", or use MLX instead.");
  } else {
    const what = { broken: "has a broken install", update: "needs an update" }[need] ||
      "is not installed";
    words = `${name} ${what}. Press Install, wait for it to finish, then start.`;
  }
  setText($(`#${prefix}InstallText`), words.trim());
  const log = $(`#${prefix}InstallLog`);
  log.hidden = !(mine && lines.length);
  setText(log, mine ? lines.slice(-8).join("\n") : "");
  const button = $(`#${prefix}InstallBtn`);
  button.hidden = never;
  button.disabled = busy;
  $(`#${prefix}UseMlx`).hidden = id === "mlx";
}

// The same two actions as the Setup page.
async function installEngine(id) {
  if (id !== "mlx") return changeEngine(id, "install");
  const kind = state.snapshot?.versions?.mlx_missing ? "install" : "update";
  try {
    await api("/api/install", { method: "POST", body: JSON.stringify({ kind }) });
    toast("Install started");
    refreshState();
  } catch (err) { toast(err.message, true); }
}

function paintClientSettings(picked) {
  const server = state.server;
  // A running server's own settings, not those of a choice that waits for Apply.
  const running = !!server.running;
  const engine = running ? engineInfo(runningEngine()) : picked;
  const direct = !!engine?.direct;
  const base = `http://127.0.0.1:${(direct ? engine.port : 8080) || 8080}`;
  // What a running server answers to; before a start, what the chosen model would get.
  // Without an alias, default_model: both engines call their start model that.
  const [chosen = ""] = running ? runningSet(server) : serverSet();
  const alias = running ? server.alias || "" : aliasOf(chosen);
  const model = alias || "default_model";
  const keyed = direct && running && server.ready;
  $("#copyKey").hidden = !keyed;
  $("#curlExample").hidden = direct;
  setText($("#curlExample"), `curl ${base}/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{"model":"${model}","messages":[{"role":"user","content":"Hello!"}]}'`);
  $("#mlxModelHint").hidden = direct;
  setText($("#mlxModelHint"), (alias
    ? `Send the model name ${alias} or default_model. While an alias is set the server ` +
      "lists only this model, and other cached models are not found by name. A folder " +
      "path can still make it load other files."
    : "Send the model name default_model. Another name makes the MLX server load that " +
      "model instead.") + " No password: any program on this Mac, and a website open in " +
    "your browser, can send it requests while it runs.");
  $("#mlxOpenWarn").hidden = direct;
  const auto = state.autostart;
  const stable = direct && !!auto?.key_in_use;
  const keyWords = !direct ? "not needed"
    : stable ? "press Copy key (kept for start at login)" : "press Copy key (new at every start)";
  setText($("#openaiSettings"), `Base URL: ${base}/v1\nModel: ${model}\nAPI key: ${keyWords}`);
  const saved = running && auto?.enabled && auto.default?.repo === chosen &&
    auto.default?.engine === runningEngine();
  $("#keyUse").hidden = !direct;
  setText($("#keyUse"), [
    "Send the key as the header Authorization: Bearer <key> or x-api-key. Claude Code reads " +
      "it from ANTHROPIC_AUTH_TOKEN; in DeepSeek Harness put it in this provider's API key " +
      "field. Keep it in the tool's own secret setting or an environment variable, never in " +
      "a shared file.",
    stable ? "This key stays the same while start at login is on for this model, so set your " +
      `tool up once. It is also in the file ${auto.key_file}.`
      : saved ? "Press Stop, then Start Server, to use the saved start at login key." : "",
  ].filter(Boolean).join(" "));
  $("#connectPanel").hidden = !running;
  const waiting = running && aliasOf(chosen) !== (server.alias || "");
  setText($("#connectState"), [
    running && !server.ready
      ? "The server is still starting. Use these settings once it is ready." : "",
    waiting ? "The saved alias is not in use yet: press Apply changes." : "",
  ].filter(Boolean).join(" "));
  const typed = Number($("#dshContext").value);
  const context = Number.isInteger(typed) && typed > 0 ? typed : null;
  setText($("#dshSettings"), `Type: OpenAI compatible\nBase URL: ${base}/v1\nModel: ${model}\n` +
    `Context window: ${context ?? "(type a number above)"}\nAPI key: ${keyWords}`);
  $("#copyDsh").disabled = !context;
  const claude = direct && (running ? !!server.anthropic : anthropicWanted());
  setText($("#claudeSettings"), claude
    ? [`export ANTHROPIC_BASE_URL=${base}`,
      "export ANTHROPIC_AUTH_TOKEN=<paste the copied key>",
      `export ANTHROPIC_MODEL=${model}`,
      `export ANTHROPIC_DEFAULT_HAIKU_MODEL=${model}`,
      "claude"].join("\n")
    : direct ? "Switch on the Anthropic route, then apply, to use Claude Code."
      : "Not available: the MLX engine has no Anthropic route. Choose OptiQ.");
  $("#copyClaude").hidden = !claude;
}

const ENGINE_STATES = { installed: "installed", not_installed: "not installed",
  update: "update ready", broken: "broken: remove, or install again",
  unsupported: "not supported on this Mac", unavailable: "not available yet" };

function paintEngineCards(install) {
  setHTML($("#engineCards"), engineList().filter((engine) => engine.id !== "mlx").map((engine) => {
    const busy = !!install?.running && String(install.kind).startsWith(engine.id);
    const off = install?.running ? " disabled" : "";
    const button = (action, words, disabled = "") =>
      `<button type="button" class="btn btn-mini" data-engine="${esc(engine.id)}" ` +
      `data-action="${action}" aria-label="${words} ${esc(engine.name)}"${off || disabled}>` +
      `${words}</button>`;
    const unsupported = engine.state === "unsupported";
    const serving = !!state.server?.running && runningEngine() === engine.id;
    const note = !engine.installable ? engine.reason : unsupported ? engine.unsupported
      : serving ? "Stop the API server to remove this engine." : "";
    const buttons = !engine.installable ? "" :
      button("install", "Install / Update",
        unsupported || engine.state === "installed" ? " disabled" : "") +
      (["installed", "update", "broken"].includes(engine.state)
        ? button("remove", "Remove", serving ? " disabled" : "") : "");
    return `<div class="kv-row"><span>${esc(engine.name)}</span>` +
      `<span class="mono">${esc(engine.version || "—")}</span>` +
      `<span class="pill">${busy ? "working…" : ENGINE_STATES[engine.state] || ""}</span>` +
      `<span>${buttons}</span></div>` + (note ? `<p class="hint">${esc(note)}</p>` : "");
  }).join(""));
}

async function changeEngine(engine, action) {
  if (action === "remove" && !confirm("Remove this engine? Your models stay.")) return;
  if (action === "install" && ["update", "broken"].includes(engineInfo(engine)?.state) &&
    !confirm("The current engine folder is removed before the download. " +
      "If the download fails, there is no engine until you install again. Continue?")) return;
  try {
    await api(`/api/engines/${action}`, { method: "POST", body: JSON.stringify({ engine }) });
    toast(action === "remove" ? "Engine removed" : "Install started");
  } catch (err) { toast(err.message, true); }
  state.eligibilityKey = "";
  refreshState();
}

async function copyServerKey() {
  try {
    const { key } = await api("/api/server/key", { method: "POST", body: "{}" });
    await navigator.clipboard.writeText(key);
    toast(state.autostart?.key_in_use ? "Key copied. It is kept for start at login."
      : "Key copied. It changes at every start.");
  } catch (err) {
    toast(err.message || "The key was not copied. Press Copy key again.", true);
  }
}

function wireEngines() {
  $("#engineSelect").addEventListener("change", () => {
    state.engine = $("#engineSelect").value;
    state.serverStartError = "";
    serverCardChanged();
  });
  $("#engineAnthropic").addEventListener("change", () => {
    state.anthropic = $("#engineAnthropic").checked;
    serverCardChanged();
  });
  $("#engineCards").addEventListener("click", (event) => {
    const button = event.target.closest?.("[data-engine]");
    if (button) changeEngine(button.dataset.engine, button.dataset.action);
  });
  $("#copyKey").addEventListener("click", copyServerKey);
  $("#dshContext").addEventListener("input", () => paintClientSettings(engineInfo()));
  $("#serverInstallBtn").addEventListener("click", () => installEngine(engineId()));
  $("#serverUseMlx").addEventListener("click", () => {
    state.engine = "mlx";
    serverCardChanged();
  });
  $("#ltInstallBtn").addEventListener("click", () => installEngine($("#ltEngine").value));
  $("#ltUseMlx").addEventListener("click", () => {
    state.lt.engine = "mlx";
    if (state.snapshot) renderLoadTest(state.snapshot);
  });
  $("#ltEngine").addEventListener("change", () => {
    state.lt.engine = $("#ltEngine").value;
    paintLoadTestControls();
  });
  for (const [button, box] of [["#copyOpenai", "#openaiSettings"],
    ["#copyClaude", "#claudeSettings"], ["#copyDsh", "#dshSettings"]]) {
    $(button).addEventListener("click", async () => {
      try { await navigator.clipboard.writeText($(box).textContent); toast("Settings copied"); }
      catch (_) { toast("Copy failed. Select the text and press Command-C.", true); }
    });
  }
}

function runningNames(server) {
  return `Running — ${runningSet(server).map(displayName).join(" and ")}`;
}


/* ───────────── the server card in the sidebar, the ready banner, the guide ───────────── */
// "4bit", "8-bit" or "6-bit" in a model's name, said as "4-bit". Nothing when it has none.
function quantOf(repo) {
  const found = /(?:^|[-_.])(\d{1,2})-?bit(?![a-z0-9])/i.exec(shortName(repo));
  return found ? `${found[1]}-bit` : "";
}

// A saved port that the running server has not taken yet.
const portWaits = (server) =>
  !!server?.running && server.wanted_port != null && server.port != null &&
  server.wanted_port !== server.port;

function connectionsWords(server) {
  const n = server.connections;
  if (!server.running || !server.ready || n == null) return "—";
  return n === 0 ? "none connected" : `${n} connected`;
}

function renderSideServer(server) {
  if (!server.running) state.stopping = false;
  const failed = !!(server.running && server.load_failed);
  const stopping = !!state.stopping && !!server.running;
  const loading = !stopping && !failed && (!!server.starting || (!!server.running && !server.ready));
  const ready = !!server.running && !!server.ready && !failed && !stopping;
  const set = server.running ? runningSet(server) : serverSet();
  const repo = set[0] || "";
  const engine = server.running ? runningEngine() : engineId();
  const engineName = engineInfo(engine)?.name || (engine === "mlx" ? "MLX" : engine);

  const word = stopping ? "Stopping" : loading ? "Loading" : failed ? "Not loaded"
    : server.running ? "Ready" : "Stopped";
  setText($("#sideState"), word);
  $("#sideDot").className = "dot " + (ready ? "dot-ok" : failed ? "dot-bad" : stopping || loading ? "dot-warn" : "");
  const progress = $("#sideProgress");
  progress.hidden = !(stopping || loading);
  setText(progress, stopping ? "Stopping…" : loading ? `Loading ${repo ? displayName(repo) : "the model"}…` : "");

  const button = $("#sideServerBtn");
  setText(button, server.running || server.starting ? "Stop" : "Start");
  button.disabled = !!state.stopping && !!server.running;
  setText($("#sideEngine"), repo || server.running ? engineName : "—");
  setText($("#sideModel"), repo ? displayName(repo) : "—");
  const quant = $("#sideQuant");
  const bits = repo ? quantOf(repo) : "";
  quant.hidden = !bits;
  setText(quant, bits);
  setText($("#sideConnections"), connectionsWords(server));

  // The banner on the Server page: only for a server that can answer.
  $("#serverBanner").hidden = !ready;
  setText($("#bannerText"), ready ? ` — ${repo ? displayName(repo) : "model"} on ${engineName}` : "");
  paintGuide(server, ready);
}

function paintGuide(server, ready) {
  const versions = state.snapshot?.versions || {};
  const installed = !(versions.mlx_missing || versions.mlx_lm_missing);
  const hasModel = (state.readyModels || []).length > 0;
  const steps = { guideInstall: installed, guideModel: hasModel, guideStart: ready,
    guideConnect: ready && (server.connections || 0) > 0 };
  for (const [id, done] of Object.entries(steps)) $(`#${id}`).classList.toggle("done", done);
  // A new user sees the guide once; the button brings it back.
  if (!state.guideSeen && !(installed && hasModel)) {
    state.guideSeen = true;
    setGuide(true);
  }
}

function setGuide(open) {
  $("#guidePanel").hidden = !open;
  $("#guideToggle").setAttribute("aria-expanded", String(open));
}

function pressSideServer() {
  const server = state.server;
  if (server?.running || server?.starting) {
    state.stopping = true;
    renderSideServer(server);
    return stopServer();
  }
  showView("server");
  if (serverSet().length) return openStartConfirm();
}

function wireServerCard() {
  $("#sideServerBtn").addEventListener("click", pressSideServer);
  $("#guideToggle").addEventListener("click", () => setGuide($("#guidePanel").hidden));
  $("#guideGoInstall").addEventListener("click", () => showView("settings"));
  $("#guideGoModel").addEventListener("click", () => showView("download"));
  $("#guideGoStart").addEventListener("click", pressSideServer);
  $("#guideGoConnect").addEventListener("click", async () => {
    showView("server");
    try { await navigator.clipboard.writeText($("#endpointText").textContent); toast("Endpoint copied"); }
    catch (_) { toast("Copy failed", true); }
  });
}
