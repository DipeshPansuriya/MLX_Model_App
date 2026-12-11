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

async function stopServer() {
  state.stopping = true;
  try { await api("/api/server/stop", { method: "POST", body: "{}" }); refreshState(); }
  catch (err) {
    state.stopping = false;
    toast(err.message, true);
    refreshState();
  }
}

