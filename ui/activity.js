/* MLX Studio: the requests this app sent to its own server (tiles, list, detail).
   Everything is drawn with DOM calls. A model name, a prompt or a reply is only ever a
   text node, never markup. Other programs' requests are not counted. */

const REQ_FILTERS = {
  all: () => true,
  completed: (row) => row.status === "completed",
  errors: (row) => row.status === "error",
  running: (row) => row.status === "running",
};
const REQ_WORDS = { running: "in flight", completed: "completed", error: "error" };

const req = { rows: [], tiles: {}, picked: 0, detail: null, loading: false, again: false,
  sig: "", search: "", status: "all", seq: 0 };

function reqNode(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

const secs1 = (v) => (v == null ? "—" : `${Number(v).toFixed(1)} s`);
const exact = (v) => (v == null ? "—" : `${Number(v).toFixed(2)} s`);
const perSecond = (v) => (v == null ? "—" : `${Number(v).toFixed(1)} tok/s`);

function paintTiles(tiles) {
  const put = (key, text) => setText($(`#tile-${key}`), text);
  for (const key of ["in_flight", "requests", "completed", "errors"]) put(key, String(tiles[key] ?? 0));
  put("avg_latency_s", secs1(tiles.avg_latency_s));
  put("tokens_per_s", perSecond(tiles.tokens_per_s));
}

const shownRows = () => {
  const words = req.search.trim().toLowerCase();
  return req.rows.filter((row) => (REQ_FILTERS[req.status] || REQ_FILTERS.all)(row) &&
    (!words || [row.model, row.engine, row.status, REQ_WORDS[row.status], row.kind, row.at, row.id]
      .some((v) => String(v ?? "").toLowerCase().includes(words))));
};

function requestRow(row) {
  const item = reqNode("li");
  const button = reqNode("button", "req-row");
  button.type = "button";
  button.dataset.reqId = String(row.id);
  if (row.id === req.picked) button.setAttribute("aria-current", "true");
  button.appendChild(reqNode("span", "req-time mono", row.at || ""));
  button.appendChild(reqNode("span", "req-model", shortName(row.model) || "—"));
  button.appendChild(reqNode("span", `req-status ${row.status}`, REQ_WORDS[row.status] || row.status));
  button.appendChild(reqNode("span", "req-latency mono", secs1(row.elapsed_s)));
  button.addEventListener("click", () => chooseRequest(row.id));
  item.appendChild(button);
  return item;
}

function paintRequests() {
  const rows = shownRows();
  const sig = JSON.stringify([rows, req.picked]);
  const list = $("#reqList");
  if (sig !== req.sig) {
    req.sig = sig;
    const held = list.contains?.(document.activeElement) ? document.activeElement.dataset.reqId : "";
    list.replaceChildren(...rows.map(requestRow));
    if (held) list.querySelector?.(`[data-req-id="${held}"]`)?.focus?.();
  }
  const empty = $("#reqEmpty");
  empty.hidden = rows.length > 0;
  setText(empty, req.rows.length ? "No request matches the search."
    : "No requests yet. Send a chat message and it appears here.");
}

function renderRequests(data) {
  req.rows = data.requests || [];
  req.tiles = data.tiles || {};
  paintTiles(req.tiles);
  paintRequests();
  // A request that was still running when its detail was read: read it again.
  const row = req.rows.find((r) => r.id === req.picked);
  if (row && req.detail && req.detail.status !== row.status) chooseRequest(row.id);
  if (req.picked && !row && req.detail) { req.picked = 0; req.detail = null; paintDetail(); }
}

function detailFact(label, value) {
  const wrap = reqNode("div", "req-fact");
  wrap.appendChild(reqNode("span", "req-fact-label", label));
  wrap.appendChild(reqNode("span", "mono", value == null || value === "" ? "—" : String(value)));
  return wrap;
}

function detailText(title, text) {
  const wrap = reqNode("div", "req-text");
  wrap.appendChild(reqNode("h3", "", title));
  const body = reqNode("pre", "req-pre", text);
  wrap.appendChild(body);
  return wrap;
}

function paintDetail(failed = "") {
  const box = $("#reqDetail");
  const d = req.detail;
  if (failed || !d) {
    box.replaceChildren(reqNode("p", "hint", failed || "Choose a request to see its details."));
    return;
  }
  const parts = [];
  parts.push(reqNode("h3", "req-detail-title", `${d.model || "—"} · ${d.engine || "—"}`));
  parts.push(reqNode("p", "hint", `${REQ_WORDS[d.status] || d.status} at ${d.at || "—"}`));
  if (d.error) parts.push(reqNode("p", "field-error", d.error));
  const facts = reqNode("div", "req-facts");
  for (const [label, value] of [
    ["First token", exact(d.first_s)], ["Whole reply", exact(d.elapsed_s)],
    ["Speed", perSecond(d.tps)], ["Prompt tokens", d.prompt_tokens],
    ["Reply tokens", d.reply_tokens], ["Cached tokens", d.cached_tokens],
    ["Stop reason", d.stop_reason], ["Mode", d.mode],
  ]) facts.appendChild(detailFact(label, value));
  parts.push(facts);
  if (d.text_kept) {
    parts.push(detailText("Prompt", d.prompt || "(empty)"));
    parts.push(detailText("Reply", d.reply || "(none yet)"));
  } else {
    parts.push(reqNode("p", "hint",
      "Save history is off, so this app keeps no prompt or reply text. Switch it on in Settings to see them here."));
  }
  box.replaceChildren(...parts);
}

async function chooseRequest(id) {
  req.picked = id;
  const mine = ++req.seq;
  paintRequests();
  try {
    const d = await api(`/api/requests?id=${encodeURIComponent(id)}`);
    if (mine !== req.seq) return;
    req.detail = d;
    paintDetail();
  } catch (err) {
    if (mine !== req.seq) return;
    req.detail = null;
    paintDetail(err.message);
  }
}

// One read at a time; a call made while one runs asks for one more.
async function loadRequests() {
  if (req.loading) { req.again = true; return; }
  req.loading = true;
  try {
    do {
      req.again = false;
      try { renderRequests(await api("/api/requests")); } catch (_) { /* the next poll tries again */ }
    } while (req.again);
  } finally { req.loading = false; }
}

// The poll refreshes the list only while the Activity page is on screen.
function renderActivity() {
  if (state.view === "logs") loadRequests();
}

function wireActivity() {
  $("#reqSearch").addEventListener("input", () => {
    req.search = $("#reqSearch").value;
    paintRequests();
  });
  $("#reqStatus").addEventListener("change", () => {
    req.status = $("#reqStatus").value;
    paintRequests();
  });
  $("#reqRefresh").addEventListener("click", loadRequests);
  $("#reqClear").addEventListener("click", async () => {
    if (!confirm("Clear the list of requests from this app?")) return;
    try {
      await api("/api/requests/clear", { method: "POST", body: "{}" });
      req.picked = 0;
      req.detail = null;
      paintDetail();
      toast("Requests cleared");
      loadRequests();
    } catch (err) { toast(err.message, true); }
  });
  paintDetail();
}
