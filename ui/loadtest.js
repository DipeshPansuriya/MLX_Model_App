/* MLX Studio: the Load Test page. */
/* ───────────── load test page ───────────── */
const LT_NUMBERS = ["reply_tokens", "rounds", "timeout_seconds"];
const LT_MAX_SIZES = 12;
const LT_ENDED = { done: "finished", memory: "stopped for memory safety",
  cancelled: "cancelled", failed: "failed", interrupted: "interrupted" };
const LT_PILL = { passed: "ok", skipped: "warn", cancelled: "warn", interrupted: "warn",
  stopped: "bad", failed: "bad" };

const ltError = (message) => setText($("#ltError"), message);
const figure = (v) => (typeof v === "number" ? String(Math.round(v * 10) / 10) : "n/a");
const seconds = (v) => (typeof v === "number" ? `${figure(v)} s` : "n/a");

function setLoadTestModel(repo) {
  Object.assign(state.lt, { repo, view: null, extra: [] });
  state.lt.picked.clear();
  ltError("");
  setHTML($("#ltSizes"), "");
  setHTML($("#ltResults"), "");
  globalThis.renderCompare?.(null);
  setText($("#ltRange"), "");
  setText($("#ltUseSaved"), "");
  $("#ltOutcome").hidden = true;
}

async function loadLoadTest() {
  const { repo } = state.lt;
  if (!API_TOKEN || !repo) return;
  const seq = ++state.lt.seq;
  try {
    const view = await api(`/api/loadtest${repoQuery(repo)}`);
    if (seq !== state.lt.seq) return;
    if (state.lt.failed) ltError("");
    state.lt.failed = false;
    state.lt.view = view;
    paintLoadTest();
  } catch (err) {
    if (seq !== state.lt.seq) return;
    state.lt.failed = true;
    ltError(err.message);
  }
}

function paintLoadTest() {
  const { view, loaded } = state.lt;
  for (const key of LT_NUMBERS) {
    const { value, min, max } = view.load_test[key];
    const input = $(`#lt-${key}`);
    input.min = min;
    input.max = max;
    if (loaded[key] === undefined || input.value === loaded[key]) input.value = String(value);
    loaded[key] = String(value);
  }
  const { min, max } = view.sizes;
  $("#ltCustom").min = min;
  $("#ltCustom").max = max;
  setText($("#ltRange"),
    `This model takes ${min} to ${max} tokens. Up to ${LT_MAX_SIZES} sizes in one test.`);
  paintLoadTestControls();
  paintResults();
  globalThis.renderCompare?.(view.compare);
}

// The settings' sizes, the ones used last and the ones typed now.
function listedSizes() {
  const { view, extra } = state.lt;
  const all = [...view.sizes.offered.map((s) => s.size),
    ...view.load_test.last_sizes.value, ...extra];
  return [...new Set(all)].sort((a, b) => a - b);
}

function paintSizes(off) {
  const { view, picked } = state.lt;
  if (!view) return;
  const { min, max } = view.sizes;
  setHTML($("#ltSizes"), listedSizes().map((size) => {
    const outside = size < min || size > max;
    return `<label class="check"><input type="checkbox" value="${esc(size)}" ` +
      `data-size="${esc(size)}"${picked.has(size) && !outside ? " checked" : ""}` +
      `${outside || off ? " disabled" : ""} /><span>${esc(size)} tokens` +
      `${outside ? ` (this model takes up to ${esc(max)})` : ""}</span></label>`;
  }).join(""));
}

function paintLoadTestControls() {
  const snap = state.snapshot;
  if (!snap) return;
  const { view } = state.lt;
  const testing = !!snap.loadtest?.active;
  const none = !(state.readyModels || []).length;
  const serving = !!(snap.server?.running || snap.server?.starting);
  let why = "";
  if (!none && !testing) {
    why = serving ? "The API server is running. A load test needs it stopped."
      : view?.blocked ? `Cannot start now: ${view.blocked}.` : "";
  }
  const start = $("#ltStartBtn");
  const cancel = $("#ltCancelBtn");
  const held = document.activeElement;
  $("#ltNoModel").hidden = !none;
  setText($("#ltWhy"), why);
  const engine = $("#ltEngine").value || "mlx";
  paintInstall("lt", engine);
  start.disabled = none || testing || !!why || !view || !!engineNeed(engine);
  cancel.hidden = !testing;
  // aria-disabled, not disabled: the button keeps the focus while the test stops.
  if (snap.loadtest?.status === "cancelling") cancel.setAttribute("aria-disabled", "true");
  else cancel.removeAttribute("aria-disabled");
  const stopServing = $("#ltStopServerBtn");
  stopServing.hidden = !(serving && !testing);
  for (const id of ["#ltModelSelectSearch", "#ltCustom", "#ltAddBtn", "#ltEngine",
    ...LT_NUMBERS.map((key) => `#lt-${key}`)]) {
    $(id).disabled = none || testing;
  }
  paintSizes(testing);
  paintThinking(none || testing);
  // Focus follows Start to Cancel and back.
  if (held === start && testing) cancel.focus();
  const gone = (held === cancel && !testing) || (held === stopServing && stopServing.hidden);
  if (gone) (start.disabled ? $("#ltModelSelectSearch") : start).focus();
}

// Offered only where the model's chat template has the switch.
function paintThinking(off) {
  const found = state.lt.view?.thinking;
  const box = $("#ltThinking");
  box.disabled = off || !found?.supported;
  box.checked = !!found?.supported && state.lt.thinking !== false;
  setText($("#ltThinkingNote"), found && !found.supported ? found.reason
    : "Thinking uses the reply token budget (Reply tokens per request).");
}

// Only a new step is read out; the counts that move with every poll are not.
function paintProgress(run) {
  const testing = !!run?.active;
  $("#ltRunning").hidden = !testing;
  if (!testing) {
    if (state.lt.testing && run) {
      setText($("#ltAnnounce"), `Load test ${LT_ENDED[run.status] || run.status}.`);
    }
    state.lt.testing = false;
    return;
  }
  state.lt.testing = true;
  const cancelling = run.status === "cancelling";
  const where = run.size ? `, size ${run.index} of ${run.of} (${run.size} tokens)` : "";
  const phase = cancelling ? "Stopping the test…"
    : `Testing ${modelLabel(run.repo)}${where}: ${run.step || "starting"}.`;
  setText($("#ltStep"), phase);
  setText($("#ltAnnounce"), phase);
  const reading = !cancelling && run.total > 0;
  const bar = $("#ltProgress");
  bar.hidden = !reading;
  if (reading) {
    bar.max = run.total;
    bar.value = run.done;
  }
  setText($("#ltDetail"), [
    reading ? `Reading the prompt: ${run.done} of ${run.total} tokens.` : "",
    run.memory_percent == null ? ""
      : `Memory now: ${run.memory_percent}% of RAM.`,
  ].filter(Boolean).join(" "));
}

// Why the last test of this model did not finish, in one place.
function paintOutcome(last) {
  const told = !!last && !state.snapshot?.loadtest?.active &&
    !["done", "running", "cancelling"].includes(last.status);
  $("#ltOutcome").hidden = !told;
  if (!told) return;
  const memory = last.status === "memory";
  setText($("#ltOutcomeTitle"), memory ? "Stopped for memory safety"
    : `Test ${LT_ENDED[last.status] || last.status}`);
  setText($("#ltOutcomeText"), memory
    ? `${last.reason}. Larger sizes were not run.`
    : last.reason);
}

// The context limit is an OptiQ setting: only a test run with OptiQ can set it.
const acceptsSize = (run) => run.engine === "optiq";
const NO_SIZE_WORDS = "MLX has no context limit, so there is nothing to save from this run. " +
  "Run the test with OptiQ to choose a size for it.";

function resultRow(run, row, latest = false) {
  const used = run.values || {};
  const note = (text) => (text ? `<span class="lt-note">${esc(text)}</span>` : "");
  const use = latest && !run.stale && acceptsSize(run) && row.status === "passed"
    ? `<button type="button" class="btn btn-mini lt-use" data-use-size="${esc(row.size)}" ` +
      `aria-label="Use ${esc(row.size)} tokens as the context limit">Use this size</button>` : "";
  return `<tr><th scope="row">${esc(row.size)}` +
    note(row.prompt_tokens ? `${row.prompt_tokens} in prompt` : "") + use +
    `</th><td><span class="pill ${LT_PILL[row.status] || ""}">${esc(row.status)}</span>` +
    note(row.reason) +
    `</td><td>${figure(row.read_tps)}</td><td>${seconds(row.first_token_s)}` +
    note(row.follow_up_first_token_s == null ? ""
      : `follow-up ${seconds(row.follow_up_first_token_s)}`) +
    `</td><td>${figure(row.write_tps)}</td><td>` +
    (row.peak_percent == null ? "n/a" : `${figure(row.peak_percent)}%`) +
    note(row.server_peak_bytes
      ? `server ${(row.server_peak_bytes / 1e9).toFixed(1)} GB` : "") +
    `</td><td>${esc(`reply ${used.reply_tokens} tokens, ${used.rounds} rounds`)}` +
    "</td></tr>";
}

function resultRun(run, latest = false) {
  const name = `Run of ${run.time}`;
  const ended = LT_ENDED[run.status] || run.status;
  const heads = ["Size", "Status", "Read tok/s", "First token", "Write tok/s",
    "Peak memory", "Settings used"].map((h) => `<th scope="col">${h}</th>`).join("");
  const thinking = typeof run.thinking === "boolean"
    ? `, thinking ${run.thinking ? "on" : "off"}` : "";
  const named = run.engine ? engineInfo(run.engine)?.name || run.engine : "MLX";
  const engine = ` (${esc(named)})${thinking}`;
  return `<section class="panel lt-run"><h2>${esc(name)}${engine}: ${esc(ended)}` +
    `${run.stale ? ' <span class="pill warn">stale</span>' : ""}</h2>` +
    (run.stale ? '<p class="hint">Settings, software or the model changed since this run. ' +
      "Run it again.</p>" : "") +
    `<div class="lt-table" role="region" tabindex="0" aria-label="${esc(name)}">` +
    `<table class="table"><thead><tr>${heads}</tr></thead><tbody>` +
    (run.rows.map((row) => resultRow(run, row, latest)).join("") ||
      '<tr><td colspan="7">No size has finished.</td></tr>') +
    "</tbody></table></div>" +
    `<p class="hint">Server flags: <span class="mono">${esc((run.flags || []).join(" "))}` +
    "</span></p>" +
    '<p class="hint">A pass is a measurement, not a guarantee.</p></section>';
}

function paintResults() {
  const { view } = state.lt;
  if (!view) return;
  const [last, ...older] = [...view.results].reverse();
  paintOutcome(last);
  const box = $("#ltResults");
  // A line, not a button, for a run that has no setting to save.
  const showWhy = !!last && !last.stale && !acceptsSize(last) &&
    last.rows.some((row) => row.status === "passed");
  $("#ltUseWhy").hidden = !showWhy;
  setText($("#ltUseWhy"), showWhy ? NO_SIZE_WORDS : "");
  const drawn = setHTML(box, !last ? '<p class="hint">No results for this model yet.</p>'
    : resultRun(last, true) + (older.length
      ? `<details class="lt-history"><summary>Earlier runs (${older.length})</summary>` +
        `${older.map((run) => resultRun(run)).join("")}</details>` : ""));
  if (drawn) {
    box.querySelectorAll("[data-use-size]").forEach((btn) => {
      btn.addEventListener("click", () => useSize(Number(btn.dataset.useSize)));
    });
  }
}

// Saves the chosen size as this model's context limit: the settings route checks it.
async function useSize(size) {
  const repo = state.lt.repo;
  ltError("");
  try {
    await postSettings({ repo, values: { max_context_tokens: size } });
    setText($("#ltUseSaved"), `Context limit for ${modelLabel(repo)} is now ${size} tokens. ` +
      "The server uses it from its next start.");
  } catch (err) {
    setText($("#ltUseSaved"), "");
    ltError(err.message);
  }
}

function renderLoadTest(snap) {
  const lt = state.lt;
  const run = snap.loadtest;
  const testing = !!run?.active;
  const ready = state.readyModels || [];
  // A running test is shown whatever was picked before.
  const repo = testing ? run.repo : ready.includes(lt.repo) ? lt.repo
    : ready.includes(run?.repo) ? run.repo : ready[0] || "";
  const moved = repo !== lt.repo;
  if (moved) setLoadTestModel(repo);
  setModelPick("#ltModelSelect", ready, repo);
  const signature = JSON.stringify([repo, snap.server?.running, snap.server?.starting,
    snap.install?.running, (snap.downloads || []).find((d) => d.repo === repo)?.status,
    run?.run_id, run?.status, run?.active, run?.size]);
  const changed = signature !== lt.signature;
  lt.signature = signature;
  // What blocked a start may be over: it is asked for again below.
  if (changed && lt.view) lt.view = { ...lt.view, blocked: null };
  // The user's pick, else the saved engine of the API Server.
  $("#ltEngine").value = testing ? run.engine || "mlx"
    : lt.engine || snap.server?.last_engine || "mlx";
  paintProgress(run);
  paintLoadTestControls();
  if (state.view === "loadtest" && (changed || (!testing && lt.view?.blocked))) loadLoadTest();
}

// The typed size: {size: null} when the field is empty.
function typedSize() {
  const input = $("#ltCustom");
  const raw = input.value.trim();
  if (raw === "" && !input.validity?.badInput) return { size: null };
  const { min, max } = state.lt.view.sizes;
  const size = Number(raw);
  return Number.isInteger(size) && size >= min && size <= max && raw !== "" ? { size }
    : { problem: `Custom size: use a whole number from ${min} to ${max}.` };
}

function keepSize(size) {
  state.lt.extra.push(size);
  state.lt.picked.add(size);
  $("#ltCustom").value = "";
  paintLoadTestControls();
}

function addCustomSize() {
  if (!state.lt.view) return;
  const { size, problem } = typedSize();
  if (problem || size === null) {
    const { min, max } = state.lt.view.sizes;
    ltError(problem || `Custom size: use a whole number from ${min} to ${max}.`);
    $("#ltCustom").focus();
    return;
  }
  ltError("");
  keepSize(size);
}

// No engine named means MLX.
function ltRequest(repo, sizes) {
  const engine = $("#ltEngine").value;
  const request = engine && engine !== "mlx" ? { repo, sizes, engine } : { repo, sizes };
  if (state.lt.view?.thinking?.supported) request.thinking = state.lt.thinking !== false;
  return request;
}

async function startLoadTest() {
  const lt = state.lt;
  if (!lt.view || lt.sending || $("#ltStartBtn").disabled) return;
  const typed = typedSize();
  if (typed.problem) return ltError(typed.problem);
  const { max } = lt.view.sizes;
  const sizes = [...new Set([...lt.picked, ...(typed.size ? [typed.size] : [])])]
    .filter((size) => size <= max).sort((a, b) => a - b);
  if (!sizes.length) return ltError("Choose at least one context size.");
  if (sizes.length > LT_MAX_SIZES) {
    return ltError(`Choose at most ${LT_MAX_SIZES} sizes; ${sizes.length} are chosen.`);
  }
  const values = {};
  for (const key of LT_NUMBERS) {
    const { min, max: most } = lt.view.load_test[key];
    const input = $(`#lt-${key}`);
    const raw = input.value.trim();
    const value = raw === "" ? null : Number(raw);
    if (input.validity?.badInput || (value !== null &&
      !(Number.isInteger(value) && value >= min && value <= most))) {
      return ltError(`Run values, ${key.replace(/_/g, " ")}: use a whole number from ` +
        `${min} to ${most}, or leave it empty.`);
    }
    values[key] = value;
  }
  if (typed.size) keepSize(typed.size);
  ltError("");
  lt.sending = true;
  try {
    await postSettings({ load_test: { ...values, last_sizes: sizes } });
    await api("/api/loadtest/start",
      { method: "POST", body: JSON.stringify(ltRequest(lt.repo, sizes)) });
    lt.loaded = {};
    toast("Load test started");
  } catch (err) {
    ltError(err.message);
  }
  lt.sending = false;
  refreshState();
  await loadLoadTest();
}

async function cancelLoadTest() {
  if ($("#ltCancelBtn").getAttribute("aria-disabled") === "true") return;
  try { await api("/api/loadtest/cancel", { method: "POST", body: "{}" }); }
  catch (err) { toast(err.message, true); }
  refreshState();
}

// Why the button is off, or what to do next.
function serverReason(server, set) {
  if (server.starting) return "Starting the server…";
  if (state.serverStartError) return state.serverStartError;
  if (set.length) return "";
  return server.running ? "Add a model to restart the server." : "Add a model to start the server.";
}

// A line inside the card, hidden while it has nothing to say.
function showLine(id, words) {
  $(id).hidden = !words;
  setText($(id), words);
}

function paintServerCard() {
  const server = state.server;
  if (!server) return;
  const set = serverSet();
  paintBackground(); // before serverPending, which reads the box
  const pending = serverPending();

  const list = $("#serverModelList");
  const drawn = setHTML(list, set.map((repo) =>
    `<li><span class="model-name" title="${esc(repo)}">${esc(displayName(repo))}</span>` +
    (aliasOf(repo) ? `<span class="model-id">${esc(repo)}</span>` : "") +
    `<button class="btn btn-mini btn-ghost" type="button" data-remove="${esc(repo)}" ` +
    `aria-label="Remove ${esc(repo)}">×</button></li>`).join(""));
  if (drawn) {
    list.querySelectorAll("[data-remove]").forEach((btn) => {
      btn.addEventListener("click", () => removeServerModel(btn.dataset.remove));
    });
  }
  $("#serverModelEmpty").hidden = set.length > 0;

  const ready = state.readyModels || [];
  const others = ready.filter((repo) => !set.includes(repo));
  fillSelect("#serverModelSelect", others, null);
  // Nothing is preselected: every pick in the list adds that model.
  $("#serverModelSelect").value = "";
  const noAdd = set.length >= MAX_SERVER_MODELS
    ? "The server serves one model. Remove it to choose another."
    : !ready.length ? "No models installed. Get one on the Models page."
      : !others.length ? "No other installed model to add." : "";
  $("#serverAddBtn").disabled = !!noAdd;
  setText($("#serverAddWhy"), noAdd);
  if (noAdd) showAddPicker(false);

  // For another engine only a refused start is said here; engineWhy says the rest.
  const direct = !!engineInfo()?.direct;
  const reason = direct ? state.serverStartError : serverReason(server, set);
  showLine("#serverWhy", reason);
  // The status region is always in the page, so a screen reader hears its changes.
  setText($("#serverStartWhy"), direct ? "" : reason);
  paintEngine(set);
  const start = $("#serverStartBtn");
  const focused = document.activeElement;
  setText(start, server.starting ? "Starting…" : server.running ? "Stop" : "Start Server");
  // One button: Start Server when off, Stop while the server runs. While it runs it
  // is never disabled, so it can always stop the server (and apply a pending change
  // when the card differs from what runs). While it is off it needs a model and a
  // working engine.
  start.disabled = !!server.starting ||
    (!server.running && (!set.length || !!engineReason(set) || !!engineNeed(engineId())));
  // Focus must not stay on a button that can no longer be used.
  if (focused === start && start.disabled) spareControl().focus();
  setText($("#serverApplyNote"), pending && set.length && !server.starting
    ? "Applying restarts the server: a reply in progress will be interrupted." : "");
}

function showAddPicker(show) {
  $("#serverAddPicker").hidden = !show;
  $("#serverAddBtn").setAttribute("aria-expanded", String(show));
  // The picker lives inside "Choose a different model": it must be open for the
  // picker to be seen, and follows it closed, so the card reads the same either way.
  const details = $("#serverAddDetails");
  if (details) details.open = !!show;
}

