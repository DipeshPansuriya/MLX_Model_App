/* MLX Studio: model dropdown, installed models, alias and downloads. */
/* ───────────── searchable model dropdown ───────────── */
// A search box and list in front of a hidden <select>, which stays the value the
// app reads. Polling never overwrites an open list's typed text or highlight.
const pickers = {};
// A model's folder: our own icon, then the path as escaped text.
const FOLDER_ICON = '<svg class="ico" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 6.5A1.5 1.5 0 014.5 5H8l2 2h5.5A1.5 1.5 0 0117 8.5v6a1.5 1.5 0 01-1.5 1.5h-11A1.5 1.5 0 013 14.5z"/></svg>';
const folderRow = (path) => FOLDER_ICON + esc(path);

function createPicker(sel, { onLeave } = {}) {
  const select = $(sel);
  const box = $(`${sel}Search`);
  const list = $(`${sel}List`);
  const status = $(`${sel}Status`);
  const clear = $(`${sel}Clear`);
  const chosen = $(`${sel}Chosen`);
  const id = sel.slice(1);
  let values = [];
  let shown = [];
  let query = "";
  let active = "";

  function draw() {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    shown = values.filter((v) => words.every((w) => modelLabel(v).toLowerCase().includes(w)));
    if (!shown.includes(active)) {
      active = shown.includes(select.value) ? select.value : shown[0] || "";
    }
    setHTML(list, shown.length
      ? shown.map((v, i) => `<li id="${id}-opt-${i}" role="option" aria-selected="${v === active}" class="${v === select.value ? "chosen" : ""}" data-value="${esc(v)}" title="${esc(modelLabel(v))}">${esc(modelLabel(v))}</li>`).join("")
      : `<li class="picker-empty" role="presentation">No models match</li>`);
    if (active) box.setAttribute("aria-activedescendant", `${id}-opt-${shown.indexOf(active)}`);
    else box.removeAttribute("aria-activedescendant");
    const n = shown.length;
    setText(status, n ? `${n} model${n === 1 ? " matches" : "s match"}` : "No models match");
  }

  function reveal() {
    list.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }

  // The box only ever holds the search text; the choice is written beside it.
  function showState() {
    clear.hidden = !box.value;
    if (onLeave) return; // an "add" picker keeps no choice to show
    setText(chosen, `Selected: ${modelLabel(select.value) || "none"}`);
    chosen.title = modelLabel(select.value);
  }

  function open(text = "") {
    if (!values.length) return;
    query = text;
    active = text ? "" : select.value;
    list.hidden = false;
    box.setAttribute("aria-expanded", "true");
    showState();
    draw();
    reveal();
  }

  function close() {
    const wasOpen = !list.hidden;
    list.hidden = true;
    box.setAttribute("aria-expanded", "false");
    box.removeAttribute("aria-activedescendant");
    if (wasOpen) setText(status, "");
    if (box.value) box.value = "";
    showState();
  }

  function choose(value) {
    select.value = value;
    select.dispatchEvent(new Event("change"));
    close();
    setText(status, `Selected ${modelLabel(value)}`);
  }

  box.addEventListener("click", () => {
    if (list.hidden) open(box.value);
  });
  box.addEventListener("blur", () => {
    close();
    onLeave?.(false);
  });
  box.addEventListener("input", () => open(box.value));
  box.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Escape" && onLeave) {
      e.preventDefault();
      close();
      onLeave(true);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (list.hidden) { open(); return; }
      if (!shown.length) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      active = shown[(shown.indexOf(active) + step + shown.length) % shown.length];
      draw();
      reveal();
    } else if (list.hidden) {
      return;
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (active) choose(active);
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
    } else if (e.key === "Tab") {
      close();
    }
  });
  clear.addEventListener("mousedown", (e) => e.preventDefault());
  clear.addEventListener("click", () => {
    box.value = "";
    box.focus();
    open();
  });
  // Keeps focus in the search box while an option or the scrollbar is pressed.
  list.addEventListener("mousedown", (e) => e.preventDefault());
  list.addEventListener("click", (e) => {
    const option = e.target.closest("[data-value]");
    if (option) choose(option.dataset.value);
  });

  pickers[sel] = {
    open() { open(); },
    sync(next) {
      values = next;
      box.readOnly = !values.length;
      box.placeholder = values.length ? "Search models…" : "No models installed";
      if (list.hidden || !values.length) close();
      else draw();
    },
  };
}

/* ───────────── model cards ───────────── */
const FIT_LABEL = { great: "great fit", good: "good fit", tight: "tight fit", "too-large": "too large", unknown: "fit unknown" };

// Draft models (speculative decoding) are not standalone; users should not delete them.
function isDraftModel(repo) {
  const lower = repo.toLowerCase();
  return lower.includes("dflash") || lower.includes("draft");
}

function fitBadge(fit) {
  return fit ? `<span class="fit fit-${esc(fit)}">${esc(FIT_LABEL[fit] || fit)}</span>` : "";
}

// Empty values are left out, so unknown models never show blank metadata.
function metaLine(...parts) {
  const text = parts.filter(Boolean).map(esc).join(" · ");
  return text ? `<div class="card-sub">${text}</div>` : "";
}

function modelCard(repo, badge, body, actions) {
  return `
    <div class="card">
      <div class="card-top">
        <div>
          <div class="card-name">${esc(displayName(repo))}</div>
          <div class="card-sub">${esc(repo)}</div>
        </div>
        ${badge}
      </div>
      ${body}
      <div class="card-actions">${actions}</div>
    </div>`;
}

/* ───────────── models view ───────────── */
function renderModelCards(models, server, downloads) {
  const wrap = $("#modelCards");
  if (!wrap) return;
  const busy = new Set((downloads || []).filter((d) => d.status === "running").map((d) => d.repo));
  const shown = models.filter((m) => !busy.has(m.repo));
  $("#navModelCount").textContent = shown.length;
  $("#modelsSummary").textContent = `${shown.length} model(s)`;
  $("#modelsEmpty").hidden = shown.length > 0;
  const catalog = new Map((state.catalog || []).map((m) => [m.repo, m]));

  const changed = setHTML(wrap, shown.map((m) => {
    const info = catalog.get(m.repo) || {};
    const served = !!server.running && (server.repos || []).includes(m.repo);
    const partial = m.complete === false;
    const badge = served ? '<span class="card-tag ok">served</span>'
      : partial ? '<span class="card-tag bad">incomplete</span>' : fitBadge(info.fit);
    const button = (act, label, extra = "", slot = "") =>
      `<button class="btn btn-mini ${extra}" data-act="${act}" data-repo="${esc(m.repo)}"${slot}>${label}</button>`;
    const MAIN = ' data-slot="main"';
    return modelCard(
      m.repo,
      badge,
      `${metaLine(m.size_h, info.params, info.pick)}
       ${metaLine(info.use)}
       <div class="card-path" title="${esc(m.path)}">${folderRow(m.path)}</div>`,
      (partial ? button("download", "Resume download", "", MAIN) : "") +
        button("reveal", "Reveal") +
        aliasButton(m.repo) +
        copyButton(m.repo) +
        (isDraftModel(m.repo) ? "" : button("delete", "Delete", "btn-danger")),
    );
  }).join(""));

  if (changed) {
    wrap.querySelectorAll("[data-act]").forEach((btn) => {
      btn.addEventListener("click", () => modelAction(btn.dataset.act, btn.dataset.repo));
    });
    wrap.querySelectorAll("[data-alias]").forEach((btn) => {
      btn.addEventListener("click", () => openAlias(btn.dataset.alias));
    });
  }
}

/* ───────────── model alias ───────────── */
function aliasButton(repo) {
  const label = aliasOf(repo) ? "Change alias" : "Set alias";
  return `<button class="btn btn-mini" type="button" data-alias="${esc(repo)}" ` +
    `aria-label="${label} for ${esc(repo)}">${label}</button>`;
}

// The editor is outside the cards, so a poll never clears what is typed.
function openAlias(repo) {
  state.aliasRepo = repo;
  setText($("#aliasRepo"), repo);
  $("#aliasInput").value = aliasOf(repo);
  $("#aliasRemoveBtn").hidden = !aliasOf(repo);
  setText($("#aliasError"), "");
  $("#aliasPanel").hidden = false;
  $("#aliasInput").focus();
}

function hideAlias() {
  state.aliasRepo = "";
  $("#aliasPanel").hidden = true;
}

// Closed by the user: the focus goes back to the button that opened it.
function closeAlias() {
  const repo = state.aliasRepo;
  hideAlias();
  Array.from($("#modelCards").querySelectorAll("[data-alias]"))
    .find((btn) => btn.dataset.alias === repo)?.focus();
}

async function saveAlias(alias = $("#aliasInput").value.trim()) {
  const repo = state.aliasRepo;
  if (!repo || state.aliasSaving) return;
  state.aliasSaving = true;
  setText($("#aliasError"), "");
  try {
    await api("/api/models/alias", { method: "POST", body: JSON.stringify({ repo, alias }) });
  } catch (err) {
    setText($("#aliasError"), err.message);
    return;
  } finally {
    state.aliasSaving = false;
  }
  toast(alias ? "Alias saved" : "Alias removed");
  if (state.aliasRepo === repo) closeAlias();
  refreshState();
}

async function modelAction(act, repo) {
  if (act === "delete" && !confirm(`Delete ${modelLabel(repo)} from disk?`)) return;
  try {
    await api(`/api/${act}`, { method: "POST", body: JSON.stringify({ repo }) });
    if (act === "delete") toast("Model deleted");
    if (act === "download") showView("downloads");
    refreshState();
  } catch (err) { toast(err.message, true); }
}

async function refreshModels() { await refreshState(); }

/* ───────────── small DOM helpers ───────────── */
// Text from the server or the user goes in as text nodes and attributes only.
function dom(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  if (props.cls) node.className = props.cls;
  if (props.text != null) node.textContent = String(props.text);
  for (const [name, value] of Object.entries(props.attrs || {})) {
    if (name === "disabled") node.disabled = true;
    else node.setAttribute(name, String(value));
  }
  for (const [name, value] of Object.entries(props.data || {})) node.dataset[name] = String(value);
  for (const [name, fn] of Object.entries(props.on || {})) node.addEventListener(name, fn);
  for (const kid of kids.flat()) if (kid) node.appendChild(kid);
  return node;
}

// Same units and rounding as the app's own size text.
function fmtBytes(n) {
  let value = Number(n) || 0;
  const units = ["B", "KB", "MB", "GB", "TB"];
  let at = 0;
  while (value >= 1024 && at < units.length - 1) { value /= 1024; at += 1; }
  return at === 0 ? `${Math.round(value)} B` : `${value.toFixed(1)} ${units[at]}`;
}

// Replaces a list's rows only when what they show has changed.
function paintRows(wrap, signature, build) {
  if (wrap._sig === signature) return false;
  wrap._sig = signature;
  const now = document.activeElement;
  const key = wrap.contains?.(now) ? now.dataset?.key : "";
  wrap.replaceChildren(...build());
  if (key) wrap.querySelector?.(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  return true;
}

/* ───────────── downloads page ───────────── */
// Shown in the header and the tiles.
function downloadSummary(downloads) {
  const parts = [`${downloads.length} download${downloads.length !== 1 ? "s" : ""}`];
  const running = downloads.filter((d) => d.status === "running");
  if (running.length) {
    const pct = Math.round(running.reduce((sum, d) => sum + (d.pct || 0), 0) / running.length);
    parts.push(`${running.length} running, ${running.length > 1 ? "average " : ""}${pct}%`);
  }
  for (const [status, label] of [["success", "complete"], ["failed", "failed"], ["cancelled", "cancelled"]]) {
    const n = downloads.filter((d) => d.status === status).length;
    if (n) parts.push(`${n} ${label}`);
  }
  return parts.join(" · ");
}

function statTile(label, value, note) {
  return dom("div", { cls: "tile" },
    dom("div", { cls: "tile-label", text: label }),
    dom("div", { cls: "tile-value mono", text: value }),
    dom("div", { cls: "tile-note", text: note }));
}

function paintDownloadTiles(snap) {
  const models = snap?.models || [];
  const used = models.reduce((sum, m) => sum + (Number(m.size) || 0), 0);
  const running = (snap?.downloads || []).filter((d) => d.status === "running").length;
  const free = snap?.disk?.free_h || "unknown";
  paintRows($("#dlTiles"), `${used}|${models.length}|${running}|${free}`, () => [
    statTile("Used space", fmtBytes(used), "by models on this Mac"),
    statTile("Items", String(models.length), running ? `${running} downloading now` : "installed models"),
    statTile("Free space", free, "on the disk with the models"),
  ]);
}

// Which rows the page's search box and status menu keep.
function downloadWanted(repo, group) {
  const words = ($("#dlSearch")?.value || "").toLowerCase().split(/\s+/).filter(Boolean);
  const text = `${repo} ${displayName(repo)}`.toLowerCase();
  const pick = $("#dlFilter")?.value || "all";
  const status = pick === "all" || group === pick;
  return status && words.every((w) => text.includes(w));
}

const DL_GROUP = { running: "running", success: "done", failed: "failed", cancelled: "failed" };

function downloadBytes(d) {
  return d.status === "running" && d.total_bytes
    ? `${fmtBytes(d.done_bytes)} of ${fmtBytes(d.total_bytes)}` : "";
}

function renderDownloads(downloads) {
  const wrap = $("#downloadCards");
  if (!wrap) return;
  setText($("#downloadCount"), downloadSummary(downloads || []));
  paintDownloadTiles(state.snapshot);
  (downloads || []).forEach((d) => {
    let card = wrap.querySelector(`[data-dl="${CSS.escape(d.repo)}"]`);
    if (!card) {
      card = document.createElement("div");
      card.className = "card";
      card.dataset.dl = d.repo;
      wrap.prepend(card);
    }
    card.hidden = !downloadWanted(d.repo, DL_GROUP[d.status] || "failed");
    const pct = d.pct || 0;
    const tag = d.status === "success" ? "ok" : d.status === "running" ? "run" : "bad";
    const bytes = downloadBytes(d);
    const progressBar = d.status === "running"
      ? `<div class="progress-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="Download progress for ${esc(d.repo)}"><div class="progress-fill" style="width:${pct}%"></div><span class="progress-pct">${pct}%</span></div>` +
        (bytes ? `<div class="card-sub mono">${esc(bytes)}</div>` : "")
      : d.status === "success"
      ? `<div class="progress-done">${TICK_SVG} Complete</div>`
      : "";
    // Show the on-disk path once the download has finished.
    const installed = (state.snapshot?.models || []).find((m) => m.repo === d.repo);
    const pathLine = d.status === "success" && installed
      ? `<div class="card-path" title="${esc(installed.path)}">${folderRow(installed.path)}</div>`
      : "";
    const cancel = d.status === "running"
      ? `<button class="btn btn-mini" data-cancel="${esc(d.repo)}" aria-label="Cancel download of ${esc(d.repo)}">Cancel</button>`
      : "";
    const changed = setHTML(card, `
      <div class="card-top">
        <div>
          <div class="card-name">${esc(displayName(d.repo))}</div>
          <div class="card-sub">${esc(d.repo)}</div>
        </div>
        <span class="card-tag ${tag}">${esc(d.status)}</span>
      </div>
      <div class="card-sub">${esc(d.detail || "")}</div>
      ${progressBar}
      ${pathLine}
      <div class="card-actions">${cancel}${copyButton(d.repo)}</div>`);
    if (changed) {
      card.querySelectorAll("[data-cancel]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api("/api/download/cancel", { method: "POST", body: JSON.stringify({ repo: btn.dataset.cancel }) });
            refreshState();
          } catch (err) { toast(err.message, true); }
        });
      });
    }
  });
  renderDownloaded(downloads || []);
}

// Models already on disk: size and Delete, or Resume for a half download.
function renderDownloaded(downloads) {
  const busy = new Set(downloads.filter((d) => d.status === "running").map((d) => d.repo));
  const rows = (state.snapshot?.models || []).filter((m) => !busy.has(m.repo))
    .filter((m) => downloadWanted(m.repo, m.complete === false ? "failed" : "done"));
  const shownActive = downloads.some((d) => downloadWanted(d.repo, DL_GROUP[d.status] || "failed"));
  const wrap = $("#downloadDone");
  paintRows(wrap, JSON.stringify(rows.map((m) => [m.repo, m.size_h, m.complete, m.alias])), () =>
    rows.map((m) => {
      const act = (name, label, cls = "") => dom("button", {
        cls: `btn btn-mini ${cls}`.trim(), text: label,
        attrs: { type: "button", "aria-label": `${label} ${m.repo}` },
        data: { act: name, repo: m.repo },
        on: { click: () => modelAction(name, m.repo) },
      });
      return dom("div", { cls: "card" },
        dom("div", { cls: "card-top" },
          dom("div", {},
            dom("div", { cls: "card-name", text: displayName(m.repo) }),
            dom("div", { cls: "card-sub", text: m.repo })),
          dom("span", { cls: `card-tag ${m.complete === false ? "bad" : "ok"}`,
            text: m.complete === false ? "incomplete" : "done" })),
        dom("div", { cls: "card-sub mono", text: m.size_h || "" }),
        dom("div", { cls: "card-actions" },
          m.complete === false ? act("download", "Resume") : null,
          isDraftModel(m.repo) ? null : act("delete", "Delete", "btn-danger")));
    }));
  const none = !rows.length && !shownActive;
  const everything = !(state.snapshot?.models || []).length && !downloads.length;
  $("#downloadEmpty").hidden = !none;
  setText($("#downloadEmptyText"), everything ? "Downloads will appear here." : "Nothing matches that search.");
}

function wireDownloadsPage() {
  const again = () => state.snapshot && renderDownloads(state.snapshot.downloads || []);
  $("#dlSearch").addEventListener("input", again);
  $("#dlFilter").addEventListener("change", again);
}

/* ───────────── import a local model folder ───────────── */
function showImport(open) {
  $("#importPanel").hidden = !open;
  $("#importBtn").setAttribute("aria-expanded", String(open));
  setText($("#importError"), "");
  if (open) $("#importPath").focus();
  else $("#importBtn").focus();
}

async function importFolder() {
  const path = $("#importPath").value.trim();
  setText($("#importError"), "");
  if (!path) {
    setText($("#importError"), "path required: the full path of the model folder");
    return;
  }
  if (state.importing) return;
  state.importing = true;
  try {
    const { repo } = await api("/api/models/import", { method: "POST", body: JSON.stringify({ path }) });
    toast(`Imported ${repo}`);
    $("#importPath").value = "";
    showImport(false);
    refreshState();
  } catch (err) {
    setText($("#importError"), err.message);
  } finally {
    state.importing = false;
  }
}

function wireImport() {
  $("#importBtn").addEventListener("click", () => showImport($("#importPanel").hidden));
  $("#importGoBtn").addEventListener("click", importFolder);
  $("#importCancelBtn").addEventListener("click", () => showImport(false));
  $("#importPath").addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter") { e.preventDefault(); importFolder(); }
    if (e.key === "Escape") { e.preventDefault(); showImport(false); }
  });
}
