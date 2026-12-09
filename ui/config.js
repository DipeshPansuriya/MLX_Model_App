/* MLX Studio: the Configuration page. */
/* ───────────── configuration page ───────────── */
const CONFIG_KEYS = ["max_context_tokens", "server_max_reply_tokens", "chat_max_reply_tokens",
  "chat_temperature", "chat_top_p", "prompt_cache_size", "prompt_cache_bytes",
  "performance_mode", "kv_bits", "kv_group_size", "prefill_step_size", "server_reasoning"];
const PERF_NAMES = { standard: "Standard", save_memory: "Save memory", advanced: "Advanced" };
const KV_GROUPS = [32, 64, 128];
const ALL_MODELS = "All models (defaults)";

const configField = (key) => $(`#cfg-${key}`);
const repoQuery = (repo) => (repo ? `?repo=${encodeURIComponent(repo)}` : "");

// Whether a field holds something the user typed and has not saved.
function configEdited(key) {
  const input = configField(key);
  const loaded = state.config.loaded[key];
  return loaded !== undefined && !input.disabled &&
    (input.value.trim() !== loaded || !!input.validity?.badInput);
}
const configDirty = () => CONFIG_KEYS.some(configEdited);

function fieldError(key, message) {
  const input = configField(key);
  if (message) input.setAttribute("aria-invalid", "true");
  else input.removeAttribute("aria-invalid");
  setText($(`#cfg-${key}-error`), message);
}

function clearConfig() {
  state.config.view = null;
  state.config.loaded = {};
  for (const key of CONFIG_KEYS) {
    configField(key).value = "";
    fieldError(key, "");
    setText($(`#cfg-${key}-now`), "");
  }
  for (const id of ["#configError", "#configTestWarn"]) setText($(id), "");
  $("#configSaveBtn").disabled = $("#configResetBtn").disabled = true;
  setText($("#cfg-performance_mode-blocked"), "");
  paintPerformance();
}

// The raw fields show only under Advanced; 4-bit is never chosen without a warning.
function paintPerformance() {
  const view = state.config.view;
  const inherited = (key) => (view?.repo ? view.settings[key]?.inherited : null);
  const mode = configField("performance_mode").value || inherited("performance_mode") || "standard";
  $("#cfg-advanced").hidden = mode !== "advanced";
  const bits = configField("kv_bits").value || String(inherited("kv_bits") ?? "");
  $("#cfg-kv4-warn").hidden = !(mode === "advanced" && bits === "4");
}

// What the chosen model cannot do is switched off, with the reason.
function paintBlocked(view) {
  const blocked = view.performance?.blocked || {};
  const groups = blocked.kv_group_size || {};
  const shared = view.settings.performance_mode?.inherited;
  setText($("#cfg-mode-default"), view.repo
    ? `Same as All models (${PERF_NAMES[shared] || PERF_NAMES.standard})`
    : "Standard (recommended)");
  // Under All models the first entry already is Standard.
  $("#cfg-mode-standard").hidden = !view.repo && view.settings.performance_mode?.value !== "standard";
  $("#cfg-mode-save_memory").disabled = !!blocked.save_memory;
  for (const g of KV_GROUPS) $(`#cfg-group-${g}`).disabled = !!groups[g];
  const none = KV_GROUPS.every((g) => groups[g]);
  if (none) configField("kv_bits").disabled = configField("kv_group_size").disabled = true;
  const unfit = [...new Set(Object.values(groups))].join("; ");
  setText($("#cfg-performance_mode-blocked"), blocked.save_memory
    ? `Save memory is not available for this model, so it stays on Standard: ${blocked.save_memory}.`
    : unfit ? `Some group sizes are not available for this model: ${unfit}.` : "");
}

function configHint(view, setting) {
  const now = `Effective: ${setting.effective}`;
  if (!view.repo) return now;
  if (setting.global_only) return `${now}. Change it under ${ALL_MODELS}.`;
  const shared = setting.inherited;
  if (setting.own != null) {
    return `${now} (set for this model${shared != null ? `; All models: ${shared}` : ""})`;
  }
  return shared != null ? `${now} (from All models)` : now;
}

// Typed, unsaved text stays; every other field follows what is saved.
function paintConfig(view) {
  state.config.view = view;
  for (const key of CONFIG_KEYS) {
    const setting = view.settings[key];
    const input = configField(key);
    const locked = !!(view.repo && setting.global_only);
    input.disabled = locked;
    const edited = configEdited(key);
    const saved = String((view.repo ? setting.own : setting.value) ?? "");
    input.min = setting.min;
    input.max = setting.max;
    input.step = setting.decimal ? "any" : "1";
    input.placeholder = view.repo && setting.inherited != null
      ? `inherited: ${setting.inherited}` : "automatic";
    if (!edited) input.value = locked ? String(setting.value ?? "") : saved;
    state.config.loaded[key] = saved;
    setText($(`#cfg-${key}-now`), configHint(view, setting));
  }
  paintBlocked(view);
  paintPerformance();
  $("#configSaveBtn").disabled = $("#configResetBtn").disabled = false;
}

// An OptiQ context above everything a load test has passed is only a hope: say so.
function warnUntested(view, tests) {
  const passed = (tests?.results || []).filter((run) => !run.stale)
    .flatMap((run) => run.rows.filter((r) => r.status === "passed").map((r) => r.size));
  const largest = Math.max(0, ...passed);
  const context = view.settings.max_context_tokens.value;
  setText($("#configTestWarn"), largest && context > largest
    ? `The OptiQ max context here (${context} tokens) is above the largest size that passed a load ` +
      `test (${largest} tokens).` : "");
}

async function loadConfig() {
  if (!API_TOKEN) return;
  const { repo } = state.config;
  const seq = ++state.config.seq;
  try {
    const view = await api(`/api/config${repoQuery(repo)}`);
    if (seq !== state.config.seq) return;
    if (state.config.failed) setText($("#configError"), "");
    state.config.failed = false;
    paintConfig(view);
    if (!repo) return setText($("#configTestWarn"), "");
    // The warning is extra: the page works when these figures cannot be read.
    api(`/api/loadtest${repoQuery(repo)}`)
      .then((tests) => { if (seq === state.config.seq) warnUntested(view, tests); })
      .catch(() => {});
  } catch (err) {
    if (seq !== state.config.seq) return;
    state.config.failed = true;
    setText($("#configError"), err.message);
  }
}

// Puts the app's choice in a page's searchable model list.
function setModelPick(sel, values, value) {
  fillSelect(sel, values, value);
  $(sel).value = value;
  pickers[sel]?.sync(values);
}
const paintConfigPick = () => setModelPick("#configModelSelect",
  [ALL_MODELS, ...(state.readyModels || [])], state.config.repo || ALL_MODELS);

async function chooseConfigModel(value) {
  const repo = value === ALL_MODELS ? "" : value;
  if (repo === state.config.repo) return;
  if (configDirty() && !confirm("Discard your unsaved changes?")) {
    paintConfigPick();
    await null; // the list says "Selected" when this first returns
    setText($("#configModelSelectStatus"), `Kept ${modelLabel(state.config.repo) || ALL_MODELS}.`);
    return;
  }
  state.config.repo = repo;
  paintConfigPick();
  clearConfig();
  await loadConfig();
}

function renderConfigPage(server) {
  const { repo } = state.config;
  const gone = !!repo && !(state.readyModels || []).includes(repo);
  if (gone) {
    state.config.repo = "";
    clearConfig();
  }
  paintConfigPick();
  if (gone && state.view === "config") loadConfig();
  const behind = !!(server.running && server.settings_pending);
  // The button goes away once applied: leave the focus on something that stays.
  const held = document.activeElement === $("#configApplyBtn");
  $("#configPending").hidden = !behind;
  const optiq = engineId() === "optiq" || (!!server.running && runningEngine() === "optiq");
  $("#configEngine").hidden = !optiq;
  if (held && !behind) $("#configModelSelectSearch").focus();
}

async function postSettings(body) {
  await api("/api/server/settings", { method: "POST", body: JSON.stringify(body) });
}

// Saves only the changed fields; an emptied one goes back to automatic or inherited.
async function saveConfig() {
  const { view, repo } = state.config;
  if (!view) return;
  const values = {};
  const bad = [];
  for (const key of CONFIG_KEYS) {
    fieldError(key, "");
    if (!configEdited(key)) continue;
    const { min, max, decimal } = view.settings[key];
    const input = configField(key);
    const raw = input.value.trim();
    // Every other setting is a number.
    const word = key === "performance_mode" || key === "server_reasoning";
    const value = raw === "" ? null : word ? raw : Number(raw);
    const fits = value === null || word ||
      (value >= min && value <= max && (decimal || Number.isInteger(value)));
    if (input.validity?.badInput || !fits) {
      const kind = decimal ? "number" : "whole number";
      fieldError(key, `Use a ${kind} from ${min} to ${max}, or leave it empty.`);
      bad.push(input);
    } else {
      values[key] = value;
    }
  }
  if (bad.length) {
    setText($("#configError"), bad.length === 1 ? "Not saved: 1 field needs a change."
      : `Not saved: ${bad.length} fields need a change.`);
    bad[0].focus();
    return;
  }
  setText($("#configError"), "");
  if (!Object.keys(values).length) return toast("Nothing changed");
  try {
    await postSettings({ values, ...(repo ? { repo } : {}) });
  } catch (err) {
    setText($("#configError"), err.message);
    return;
  }
  state.config.loaded = {};
  toast("Saved. Server limits apply at the next start or Apply changes.");
  refreshState();
  await loadConfig();
}

async function resetConfig() {
  const { view, repo } = state.config;
  if (!view || !confirm(`Clear every value saved for ${modelLabel(repo) || ALL_MODELS}?`)) return;
  try {
    await postSettings({ reset: true, ...(repo ? { repo } : {}) });
  } catch (err) {
    setText($("#configError"), err.message);
    return;
  }
  clearConfig();
  toast(repo ? "This model uses the All models values again." : "Defaults reset to automatic.");
  refreshState();
  await loadConfig();
}


/* ───────────── form cards: port, key, start when the app opens ───────────── */
const PORT_RULE = "Use a whole number from 1024 to 65535.";

function renderServerForms(server) {
  const input = $("#cfgPort");
  if (!state.portTyped) input.value = String(server.wanted_port ?? server.port ?? "");
  const waiting = portWaits(server);
  setText($("#cfgPortNote"), waiting
    ? `The server runs on port ${server.port}. Port ${server.wanted_port} is used after Apply changes.`
    : `The server listens on port ${server.wanted_port ?? server.port ?? "—"}.`);
  const own = server.key_mode === "own";
  setText($("#cfgKeyState"), own ? "Your own key is used at every start."
    : "A new key is made at every start.");
  setText($("#cfgKeyPill"), own ? "own key" : "new each start");
  setText($("#cfgKeyNote"), server.key_pending
    ? "The key you chose is used after Apply changes." : "");
  const mlx = (server.running ? runningEngine() : engineId()) === "mlx";
  setText($("#cfgKeyEngine"), mlx ? "The MLX engine has no key. Choose OptiQ to use one." : "");
  for (const id of ["#cfgKeyInput", "#cfgKeySet", "#cfgKeyGenerate", "#cfgKeyForget"]) $(id).disabled = mlx;
  $("#cfgKeyCopy").disabled = !(server.running && server.ready && !mlx);
  if (!state.openStartSaving) $("#cfgOpenStart").checked = !!server.open_start;
}

async function savePort() {
  const raw = $("#cfgPort").value.trim();
  const port = /^\d{1,5}$/.test(raw) ? Number(raw) : 0;
  if (port < 1024 || port > 65535) {
    setText($("#cfgPortError"), PORT_RULE);
    return;
  }
  setText($("#cfgPortError"), "");
  try {
    await api("/api/server/config", { method: "POST", body: JSON.stringify({ port }) });
    state.portTyped = false;
    toast("Port saved");
    refreshState();
  } catch (err) { setText($("#cfgPortError"), err.message); }
}

// The key leaves the box as soon as it is read: it is never kept, shown or repeated.
async function sendKey(action, body = {}) {
  setText($("#cfgKeyError"), "");
  try {
    await api(`/api/server/key/${action}`, { method: "POST", body: JSON.stringify(body) });
    toast({ set: "Key saved", generate: "New key saved", clear: "Your key was forgotten" }[action]);
    refreshState();
  } catch (err) { setText($("#cfgKeyError"), err.message); }
}

function useTypedKey() {
  const box = $("#cfgKeyInput");
  const key = box.value.trim();
  box.value = "";
  if (!key) { setText($("#cfgKeyError"), "Type a key first."); return; }
  return sendKey("set", { key });
}

async function saveOpenStart() {
  const box = $("#cfgOpenStart");
  state.openStartSaving = true;
  try {
    await api("/api/server/config", { method: "POST", body: JSON.stringify({ open_start: box.checked }) });
  } catch (err) { toast(err.message, true); }
  state.openStartSaving = false;
  refreshState();
}

function wireServerForms() {
  // Whatever the markup says, a key is typed into a hidden field.
  $("#cfgKeyInput").setAttribute("type", "password");
  $("#cfgPort").addEventListener("input", () => {
    state.portTyped = true;
    setText($("#cfgPortError"), "");
  });
  $("#cfgPort").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); savePort(); }
  });
  $("#cfgPortSave").addEventListener("click", savePort);
  $("#cfgKeySet").addEventListener("click", useTypedKey);
  $("#cfgKeyGenerate").addEventListener("click", () => sendKey("generate"));
  $("#cfgKeyForget").addEventListener("click", () => sendKey("clear"));
  $("#cfgKeyCopy").addEventListener("click", copyServerKey);
  $("#cfgOpenStart").addEventListener("change", saveOpenStart);
}
