/* MLX Studio: activity logs, starting the server and the confirm step. */
/* ───────────── logs ───────────── */
// Rows are built with DOM calls: a model name, a message or a file name is only ever text.
function logCell(text, className) {
  const cell = document.createElement("td");
  if (className) cell.className = className;
  cell.textContent = text;
  return cell;
}

function logRow(cells) {
  const row = document.createElement("tr");
  for (const cell of cells) row.appendChild(cell);
  return row;
}

async function loadLogs() {
  try {
    const { entries } = await api("/api/logs");
    const filter = $("#logFilter").value;
    const rows = entries.filter((e) => filter === "all" || e.action === filter).reverse();
    $("#logsEmpty").hidden = rows.length > 0;
    $("#logTable").hidden = rows.length === 0;
    $("#logBody").replaceChildren(...rows.map((e) => {
      const cls = e.status === "success" ? "st-ok" : e.status === "failed" ? "st-bad" : e.status === "running" ? "st-run" : "";
      return logRow([logCell(e.timestamp), logCell(e.action), logCell(e.model || "—"),
        logCell(e.status, cls), logCell(e.detail)]);
    }));
  } catch (err) { toast(err.message, true); }
  loadLogFiles();
  loadAppLog();
}

async function loadLogFiles() {
  try {
    const { dir, files } = await api("/api/logs/files");
    $("#logDirPill").textContent = `${files.length} file${files.length === 1 ? "" : "s"}`;
    $("#logDirPath").textContent = dir;
    $("#logFileTable").hidden = files.length === 0;
    $("#logFileBody").replaceChildren(...files.map((f) =>
      logRow([logCell(f.name, "mono"), logCell(f.size_h), logCell(f.modified)])));
  } catch (err) { toast(err.message, true); }
}

async function loadAppLog() {
  try {
    const { entries } = await api("/api/logs/app?limit=300");
    const level = $("#appLogLevel").value;
    const rows = entries.filter((e) => level === "all" || e.level === level).reverse();
    $("#appLogEmpty").hidden = rows.length > 0;
    $("#appLogTable").hidden = rows.length === 0;
    $("#appLogBody").replaceChildren(...rows.map((e) => {
      const cls = e.level === "error" ? "st-bad" : e.level === "warning" ? "st-run" : "st-ok";
      const extra = Object.entries(e)
        .filter(([k]) => !["timestamp", "level", "message"].includes(k))
        .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`)
        .join(" ");
      const message = logCell(e.message);
      if (extra) {
        const detail = document.createElement("span");
        detail.className = "mono";
        detail.textContent = extra;
        message.appendChild(document.createTextNode(" "));
        message.appendChild(detail);
      }
      return logRow([logCell(e.timestamp), logCell(e.level, cls), message]);
    }));
  } catch (err) { toast(err.message, true); }
}

async function exportDiagnostics() {
  try {
    toast("Building diagnostics bundle…");
    const res = await fetch("/api/logs/export", { headers: apiHeaders() });
    if (!res.ok) throw new Error(`export failed (${res.status})`);
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="([^"]+)"/);
    const name = match ? match[1] : "mlx-studio-diagnostics.zip";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    toast(`Saved ${name} (${Math.round(blob.size / 1024)} KB)`);
  } catch (err) { toast(err.message, true); }
}

// One start at a time, held until the card shows what it did. ``keep`` names the
// card edits that are not part of this start.
async function sendStart(body, message, keep = {}) {
  if (state.serverSending) return;
  const stopped = !state.server?.running;
  state.keptSet = !!keep.set;
  state.keptBox = !!keep.box;
  state.serverSending = true;
  try {
    await api("/api/server/start", { method: "POST", body: JSON.stringify(body) });
  } catch (err) {
    state.serverSending = false;
    throw err;
  }
  // From stopped, this is now the set that Restart would try again.
  if (stopped) {
    state.serverLast = [body.repo];
    state.serverLastBackground = body.background;
    state.serverRan = { engine: body.engine || "mlx", anthropic: body.anthropic };
  }
  toast(message);
  refreshState().finally(() => { state.serverSending = false; });
}

// Start, or Apply changes, with what the API Server card shows.
async function startFromCard() {
  if (state.serverSending) return;
  const set = serverSet();
  if (!set.length) { toast("No model chosen. Press + Add model, then Start.", true); return; }
  const background = $("#serverBackground").checked;
  const applying = !!state.server?.running;
  state.serverStartError = "";
  try {
    await sendStart({ ...serverChoice(set), background },
      applying ? "Restarting server…"
        : background ? "Starting in background…" : "Starting server…");
  } catch (err) {
    // The reason stays on the card.
    state.serverStartError = err.message;
    paintServerCard();
    toast(err.message, true);
  }
}

/* ───────────── confirm before a start ───────────── */
const CONFIRM_KEYS = ["max_context_tokens", "server_reasoning", "prompt_cache_size",
  "prompt_cache_bytes", "kv_bits", "server_max_reply_tokens"];

function closeStartConfirm() {
  state.confirm = null;
  $("#startConfirm").hidden = true;
  $("#confirmError").textContent = "";
}

// Shows what the start would use. Nothing is saved or started here.
async function openStartConfirm() {
  if (state.serverSending) return;
  const set = serverSet();
  if (!set.length) { toast("No model chosen. Press + Add model, then Start.", true); return; }
  const choice = JSON.stringify(serverChoice(set));
  const engine = engineId();
  let view;
  try {
    view = await api(`/api/config${repoQuery(set[0])}`);
  } catch (err) {
    toast(`Could not read the settings: ${err.message}. Press Start again.`, true);
    return;
  }
  if (choice !== JSON.stringify(serverChoice())) return;
  const { settings = {}, performance } = view;
  const mode = settings.performance_mode?.value;
  const loaded = {};
  setText($("#confirmEngine"), engineInfo(engine)?.name || (engine === "mlx" ? "MLX" : engine));
  setText($("#confirmModel"), modelLabel(set[0]));
  for (const key of CONFIRM_KEYS) {
    const input = $(`#confirm-${key}`);
    const entry = settings[key] || {};
    let value = entry.value ?? "";
    let note = entry.inherited != null ? `Empty: the All models value (${entry.inherited}).`
      : "Empty: automatic.";
    let off = "";
    if (key === "kv_bits") {
      value = mode === "save_memory" ? 8 : mode === "advanced" ? value : "";
      note = "A change sets this model's performance mode to Advanced, or Standard when off.";
      const why = performance?.blocked?.save_memory;
      off = why ? `Not available for this model: ${why}.` : "";
    } else if (key === "server_reasoning") {
      note = "A model without a thinking switch ignores it.";
    } else if (key === "max_context_tokens") {
      if (engine === "mlx") off = "MLX has no context limit.";
      else note += " Older text is dropped beyond the limit.";
    }
    // MLX takes no limit: a value saved for OptiQ is not shown as one.
    loaded[key] = off && key === "max_context_tokens" ? "" : String(value);
    input.value = loaded[key];
    input.disabled = !!off;
    setText($(`#confirm-${key}-note`), off || note);
  }
  $("#confirmBackground").checked = $("#serverBackground").checked;
  $("#confirmError").textContent = "";
  state.confirm = { choice, repo: set[0], loaded, settings };
  $("#startConfirm").hidden = false;
  $("#confirmCancelBtn").focus();
}

// Saves what was changed, then starts. A refused value starts nothing.
async function confirmStart() {
  const open = state.confirm;
  if (!open || open.sending || state.serverSending) return;
  const values = {};
  for (const key of CONFIRM_KEYS) {
    const input = $(`#confirm-${key}`);
    const raw = String(input.value).trim();
    if (input.disabled || (raw === open.loaded[key] && !input.validity?.badInput)) continue;
    const label = $(`label[for="confirm-${key}"]`)?.textContent || key.replace(/_/g, " ");
    const { min, max } = open.settings[key] || {};
    const number = Number(raw);
    if (input.validity?.badInput || (key !== "server_reasoning" && key !== "kv_bits" && raw &&
      !(Number.isInteger(number) && number >= min && number <= max))) {
      $("#confirmError").textContent =
        `${label}: use a whole number from ${min} to ${max}, or leave it empty.`;
      return;
    }
    if (key === "kv_bits") {
      values.performance_mode = raw ? "advanced" : "standard";
      if (raw) values.kv_bits = number;
    } else {
      values[key] = raw === "" ? null : key === "server_reasoning" ? raw : number;
    }
  }
  open.sending = true;
  try {
    if (Object.keys(values).length) {
      await api("/api/server/settings",
        { method: "POST", body: JSON.stringify({ repo: open.repo, values }) });
    }
  } catch (err) {
    open.sending = false;
    $("#confirmError").textContent = `Nothing was started. ${err.message} Change it and try again.`;
    return;
  }
  // Cancel or a changed card while saving: no start.
  if (state.confirm !== open) return;
  $("#serverBackground").checked = $("#confirmBackground").checked;
  state.boxPick[engineId()] = $("#confirmBackground").checked;
  closeStartConfirm();
  // The button just pressed is gone: the focus goes back to Start, which moves it on.
  $("#serverStartBtn").focus();
  await startFromCard();
}

async function stopServer() {
  state.stopping = true;
  try { await api("/api/server/stop", { method: "POST", body: "{}" }); refreshState(); }
  catch (err) {
    state.stopping = false;
    toast(err.message, true);
    refreshState();
  }
}

