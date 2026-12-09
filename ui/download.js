/* Download models screen: recommended picks and Hub search in one list.
   Loaded before app.js, whose helpers ($, api, state, esc and the rest) are used only
   inside functions. Server values are untrusted: text goes through esc(), class names
   are fixed here, and links go only to huggingface.co model pages. */

const downloadScreen = {
  loading: false,
  error: "",
  sizes: new Map(), // repo to its checked size
  asking: new Set(), // queued or being asked
  queue: [],
  active: 0,
  unchecked: new Set(), // drawn cards that still have no size
  observer: null,
  slots: [], // the action buttons drawn, watched for their size
  chips: new Set(), // the filters switched on; a row must match all of them
  sort: { key: "", dir: 1 }, // no key: the app's own order
  open: new Set(), // repos whose details are shown
  pending: new Set(), // favourite changes on their way
};
const DL_CHIPS = [
  ["best", "Best for Mac"], ["great", "Great fit"], ["good", "Good fit"], ["tight", "Tight fit"],
  ["Code", "Code"], ["Reasoning", "Reasoning"], ["Fast", "Fast"],
  ["installed", "Installed"], ["favourite", "Favourites"],
];
const DL_SIZE_CALLS = 4; // the server's limit
const DL_HUB_PAGE = /^https:\/\/huggingface\.co\/[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+$/;
const DL_SIZE_TEXT = {
  unchecked: "checking size",
  not_published: "size not published",
  failed: "could not check size",
};
const DL_FIT_FILTERS = ["great", "good", "tight"];

/* ───────────── loading ───────────── */
async function loadCatalog() {
  forgetFailedSizes();
  try {
    const { catalog, hardware } = await api("/api/catalog");
    state.catalog = catalog;
    setText($("#catalogHardware"),
      `${hardware.chip} · ${hardware.ram} unified. Fit counts weight files only, not context memory.`);
    renderCatalog();
  } catch (err) { toast(err.message, true); }
}

// An empty query lists more of mlx-community ("More from Hugging Face").
async function doSearch(q) {
  const seq = ++state.searchSeq; // only the newest search may draw
  for (const repo of downloadScreen.queue) downloadScreen.asking.delete(repo);
  downloadScreen.queue = [];
  forgetFailedSizes();
  Object.assign(downloadScreen, { loading: true, error: "" });
  state.search = null;
  renderCatalog();
  try {
    const { results, error } = await api(`/api/search?q=${encodeURIComponent(q)}`);
    if (seq !== state.searchSeq) return;
    state.search = results;
    downloadScreen.error = error || "";
  } catch (err) {
    if (seq !== state.searchSeq) return;
    downloadScreen.error = "Search failed. Showing recommended models. Check the connection and try again.";
    toast(err.message, true);
  }
  downloadScreen.loading = false;
  renderCatalog();
}

function showRecommended() {
  state.searchSeq += 1;
  state.search = null;
  Object.assign(downloadScreen, { loading: false, error: "" });
  $("#searchInput").value = "";
  renderCatalog();
}

/* ───────────── sizes, only for cards on screen ───────────── */
function forgetFailedSizes() {
  for (const [repo, found] of downloadScreen.sizes) {
    if (found.size_status === "failed") downloadScreen.sizes.delete(repo);
  }
}

function withSize(m) {
  const found = m.size_status === "unchecked" && downloadScreen.sizes.get(m.repo);
  return found ? { ...m, ...found } : m;
}

function watchSizes(buttons) {
  downloadScreen.observer?.disconnect();
  if (typeof IntersectionObserver !== "function") {
    buttons.forEach((btn) => wantSize(btn.dataset.repo));
    return;
  }
  downloadScreen.observer = new IntersectionObserver((entries) => entries
    .filter((e) => e.isIntersecting)
    .forEach((e) => wantSize(e.target.dataset.repo)));
  buttons.forEach((btn) => downloadScreen.observer.observe(btn));
}

function wantSize(repo) {
  const s = downloadScreen;
  if (!s.unchecked.has(repo) || s.asking.has(repo) || s.sizes.has(repo)) return;
  s.asking.add(repo);
  s.queue.push(repo);
  pumpSizes();
}

function pumpSizes() {
  const s = downloadScreen;
  while (s.active < DL_SIZE_CALLS && s.queue.length) {
    s.active += 1;
    askSize(s.queue.shift());
  }
}

async function askSize(repo) {
  const s = downloadScreen;
  let found = { size_status: "failed" };
  try {
    const answer = await api(`/api/model-size?repo=${encodeURIComponent(repo)}`);
    found = { size_status: answer.size_status, size_gb: answer.size_gb, fit: answer.fit };
  } catch (_) { /* the card says so; asked again after the next search or visit */ }
  s.active -= 1;
  s.asking.delete(repo);
  s.sizes.set(repo, found);
  pumpSizes();
  renderCatalog();
}

/* ───────────── drawing ───────────── */
function favourites() {
  return new Set(state.snapshot?.favourites || []);
}

function matchesFilter(m, filter) {
  if (filter === "all") return true;
  if (filter === "best") return m.pick_tag === "Best for Mac";
  if (filter === "installed") return !!m.installed;
  if (filter === "favourite") return favourites().has(m.repo);
  return [m.fit, m.pick, m.category, ...(m.chips || [])].includes(filter);
}

// Sort keys: what a column holds, as a number or text.
function paramsValue(text) {
  const found = /^(\d+(?:\.\d+)?)([BM])$/.exec(String(text || ""));
  return found ? Number(found[1]) * (found[2] === "B" ? 1e9 : 1e6) : null;
}
const DL_SORT = {
  name: (m) => displayName(m.repo).toLowerCase(),
  params: (m) => paramsValue(m.params),
  format: (m) => m.bits ?? null,
  size: (m) => (typeof m.size_gb === "number" ? m.size_gb : null),
  fit: (m) => ({ great: 0, good: 1, tight: 2, "too-large": 3, unknown: 4 })[m.fit] ?? 5,
  engine: (m) => engineWords(m).length,
};

// Empty values go last, whichever way the column runs.
function sortedRows(rows) {
  const { key, dir } = downloadScreen.sort;
  const by = DL_SORT[key];
  if (!by) return rows;
  return rows.map((m, i) => [m, i, by(m)]).sort(([, ai, a], [, bi, b]) => {
    if (a === null || b === null) return a === b ? ai - bi : a === null ? 1 : -1;
    return (a < b ? -dir : a > b ? dir : 0) || ai - bi;
  }).map(([m]) => m);
}

function sortBy(key) {
  const now = downloadScreen.sort;
  downloadScreen.sort = now.key !== key ? { key, dir: 1 } : now.dir === 1 ? { key, dir: -1 } : { key: "", dir: 1 };
  renderCatalog();
}

function paintSortHeads() {
  const { key, dir } = downloadScreen.sort;
  $$("[data-sort-head]").forEach((th) => {
    const on = th.dataset.sortHead === key;
    th.setAttribute("aria-sort", on ? (dir === 1 ? "ascending" : "descending") : "none");
  });
}

function toggleChip(value) {
  const chips = downloadScreen.chips;
  if (!chips.delete(value)) chips.add(value);
  renderCatalog();
}

function paintChips() {
  const wrap = $("#catalogChips");
  paintRows(wrap, [...downloadScreen.chips].join("|"), () => DL_CHIPS.map(([value, label]) => dom("button", {
    cls: "chip", text: label,
    attrs: { type: "button", "aria-pressed": downloadScreen.chips.has(value) },
    data: { chip: value, key: `chip-${value}` },
    on: { click: () => toggleChip(value) },
  })));
}

// Called after every poll too: setHTML and setText write only what changed.
function renderCatalog() {
  const wrap = $("#catalogCards");
  if (!wrap) return;
  const { loading, error } = downloadScreen;
  const list = loading ? null : state.search || state.catalog;
  const all = (list || []).map(withSize);
  const filter = $("#catalogFilter").value || "all";
  const chips = [...downloadScreen.chips];
  const kept = all.filter((m) => matchesFilter(m, filter) && chips.every((c) => matchesFilter(m, c)));
  const rows = sortedRows(kept);
  paintChips();
  paintSortHeads();
  setText($("#catalogCount"), list ? `${rows.length} of ${all.length} models` : "");

  const more = $("#showAllBtn");
  const back = $("#picksBtn");
  const held = document.activeElement;
  more.hidden = loading || !!state.search;
  back.hidden = !(loading || state.search || error);
  // Never leave the keyboard on a button that has just gone.
  if (held === more && more.hidden) back.focus();
  if (held === back && back.hidden) more.focus();

  const waiting = chips.some((c) => DL_FIT_FILTERS.includes(c) || c === "best")
    ? all.filter((m) => m.size_status === "unchecked").length : 0;
  setText($("#catalogNotice"), loading ? "Searching Hugging Face…" : [
    error,
    waiting && `${waiting} ${waiting === 1 ? "model without a checked size is" : "models without a checked size are"} hidden by this filter. Clear the filters and scroll to check sizes.`,
  ].filter(Boolean).join(" "));

  const empty = $("#catalogEmpty");
  empty.hidden = !list || rows.length > 0;
  if (!empty.hidden) {
    const [title, text] = all.length ? ["Nothing matches those filters", "Switch a filter off or pick another type."]
      : error ? ["No recommended model matches", "Search again when Hugging Face can be reached."]
      : ["No results", "Try a different query."];
    setText(empty.querySelector("h2"), title);
    setText(empty.querySelector("p"), text);
  }

  if (loading) {
    downloadScreen.observer?.disconnect();
    paintRows(wrap, "searching", () => [dom("tr", {},
      dom("td", { cls: "card-sub", attrs: { colspan: 9 }, text: "Searching…" }))]);
  } else if (list) {
    renderOfferCards(wrap, rows);
  }
}

function dlTag(text, kind = "", title = "") {
  if (!text) return null;
  return dom("span", { cls: `card-tag ${kind}`.trim(), text, attrs: title ? { title } : {} });
}

function hubLink(url, repo, kind, text, label) {
  if (typeof url !== "string" || !DL_HUB_PAGE.test(url)) return null;
  return dom("a", {
    cls: "dl-link", text,
    attrs: { href: url, target: "_blank", rel: "noopener noreferrer", "aria-label": label },
    data: { link: repo, kind },
  });
}

// Which engines can run it. A model that reads images is refused by OptiQ.
function engineWords(m) {
  return m.category === "Text" || m.category === "Not published" || m.category == null
    ? ["MLX", "OptiQ"] : ["MLX"];
}

const dlLine = (...parts) => {
  const text = parts.filter(Boolean).join(" · ");
  return text ? dom("div", { cls: "card-sub", text }) : null;
};

// The same model at other bit widths, from the list already on screen.
function otherSizes(m, all) {
  const stem = (repo) => repo.toLowerCase().replace(/[-_.](?:\d{1,2}-?bit|bf16|fp16|f16)\b/g, "");
  return all.filter((o) => o.repo !== m.repo && stem(o.repo) === stem(m.repo));
}

function sizeText(m) {
  return DL_SIZE_TEXT[m.size_status] || (m.size_gb != null ? `${m.size_gb} GB` : "size not published");
}

const detailId = (repo) => `more-${repo.replace(/[^A-Za-z0-9_-]/g, "_")}`;

function detailRow(m, busy, ready, all) {
  const asked = m.category != null;
  const missing = (what) => (asked ? `${what} not published` : "");
  const count = (n, word) => (typeof n === "number" ? `${n.toLocaleString("en-US")} ${word}` : "");
  const tags = [
    dlTag(m.pick_tag, m.pick_tag === "Best for Mac" ? "ok" : "dl-tag-warn",
      "A recommended pick and how it fits this Mac"),
    dlTag(m.pick && `Pick: ${m.pick}`, "run"),
    ...(m.chips || []).map((chip) => dlTag(chip)),
    dlTag(m.gated === true && "Gated", "dl-tag-warn", "Needs access approval on Hugging Face"),
  ].filter(Boolean);
  const base = m.base_model
    ? hubLink(m.base_model_url, m.repo, "base", `Base model: ${m.base_model}`,
      `Base model: ${m.base_model} on Hugging Face (new window)`) ||
      dlLine(`Base model: ${m.base_model}`)
    : dlLine(asked && "Base model not published");
  const others = otherSizes(m, all);
  const otherText = others.map((o) => `${o.bits ? `${o.bits}-bit` : displayName(o.repo)} ${sizeText(o)}`);
  const cell = dom("td", { attrs: { colspan: 9 } },
    tags.length ? dom("div", { cls: "dl-tags" }, tags) : null,
    dlLine(m.params ? `${m.params} params` : missing("parameters"),
      m.bits ? `${m.bits}-bit` : missing("bits"), sizeText(m),
      m.category === "Not published" ? "task not published" : m.category),
    dlLine(m.use),
    dlLine(m.license ? `license ${m.license}` : missing("license"), m.library,
      count(m.downloads, "downloads"), count(m.likes, "likes"), m.updated && `updated ${m.updated}`),
    base,
    dlLine(otherText.length && `Other sizes: ${otherText.join(", ")}`),
    hubLink(m.url, m.repo, "model", "Open on Hugging Face", `Open on Hugging Face: ${m.repo} (new window)`));
  const row = dom("tr", { cls: "mrow-more", attrs: { id: detailId(m.repo) } }, cell);
  row.hidden = !downloadScreen.open.has(m.repo);
  return row;
}

// One model: a table row, and a details row under it that opens on the chevron.
function offerRows(m, busy, ready, all, favs) {
  const running = busy.has(m.repo);
  const fit = Object.hasOwn(FIT_LABEL, m.fit) ? m.fit : "unknown";
  const disabled = fit === "too-large";
  const label = running ? "Downloading…" : disabled ? "Needs more RAM" : "Download";
  // The snapshot is live; the catalogue flag is only used before the first one.
  const installed = state.snapshot ? ready.has(m.repo) : m.installed;
  // One key for both states, so the focus follows Download to Installed.
  const slot = { slot: "main", repo: m.repo, key: `s-${m.repo}` };
  const open = downloadScreen.open.has(m.repo);
  const detail = detailRow(m, busy, ready, all);
  const [owner = "", ...rest] = m.repo.split("/");
  const faved = favs.has(m.repo);
  const act = (!running && installed)
    // aria-disabled keeps the focus the Download button had.
    ? dom("button", { cls: "btn btn-mini", text: "Installed", attrs: { type: "button", "aria-disabled": "true" }, data: slot })
    : dom("button", {
      cls: "btn btn-mini btn-primary", text: label,
      attrs: { type: "button", ...(disabled ? { disabled: "" } : running ? { "aria-disabled": "true" } : {}) },
      data: { ...slot, catDownload: m.repo },
    });
  downloadScreen.slots.push(act);
  const main = dom("tr", { cls: "mrow", data: { repo: m.repo } },
    dom("td", { cls: "mc-x" }, dom("button", {
      cls: "chev", text: open ? "▾" : "▸", data: { key: `x-${m.repo}`, expand: m.repo },
      attrs: { type: "button", "aria-expanded": open, "aria-controls": detailId(m.repo), "aria-label": `Details of ${m.repo}` },
      on: { click: () => toggleOpen(m.repo) },
    })),
    dom("td", { cls: "mc-name" },
      dom("div", { cls: "card-name", text: displayName(m.repo) }),
      dom("div", { cls: "card-sub", text: rest.length ? owner : m.repo })),
    dom("td", { cls: "mc-fav" }, dom("button", {
      cls: "star", text: faved ? "★" : "☆", data: { key: `f-${m.repo}`, fav: m.repo },
      attrs: { type: "button", "aria-pressed": faved, "aria-label": `Favourite ${m.repo}` },
      on: { click: () => setFavourite(m.repo, !faved) },
    })),
    dom("td", { cls: "mono", text: m.params || "—" }),
    dom("td", { cls: "mono", text: m.bits ? `${m.bits}-bit` : "—" }),
    dom("td", { cls: "mono", text: sizeText(m) }),
    dom("td", {}, dom("span", { cls: `fit fit-${fit}`, text: FIT_LABEL[fit],
      attrs: { title: "Rated on weight file size only; context memory is not included" } })),
    dom("td", { text: engineWords(m).join(", ") }),
    dom("td", { cls: "mc-act" }, act, dom("button", {
      cls: "btn btn-mini btn-ghost", text: COPY_LABEL, attrs: { type: "button", "aria-label": `${COPY_LABEL} ${clientName(m.repo)}` },
      data: { copy: clientName(m.repo) },
    })));
  return [main, detail];
}

function toggleOpen(repo) {
  const open = downloadScreen.open;
  if (!open.delete(repo)) open.add(repo);
  renderCatalog();
}

// The star is drawn at once and saved; a failed save puts it back.
async function setFavourite(repo, on) {
  if (downloadScreen.pending.has(repo)) return;
  downloadScreen.pending.add(repo);
  const before = state.snapshot?.favourites || [];
  const next = on ? [...before.filter((r) => r !== repo), repo] : before.filter((r) => r !== repo);
  if (state.snapshot) state.snapshot.favourites = next;
  renderCatalog();
  try {
    await api("/api/models/favourite", { method: "POST", body: JSON.stringify({ repo, on }) });
  } catch (err) {
    if (state.snapshot) state.snapshot.favourites = before;
    toast(err.message, true);
  }
  downloadScreen.pending.delete(repo);
  renderCatalog();
}

function renderOfferCards(wrap, rows) {
  // Button state comes from the latest snapshot, so a cancel or failure restores it.
  const busy = new Set((state.snapshot?.downloads || [])
    .filter((d) => d.status === "running").map((d) => d.repo));
  const ready = new Set((state.snapshot?.models || [])
    .filter((m) => m.complete !== false).map((m) => m.repo));
  downloadScreen.unchecked = new Set(rows
    .filter((m) => m.size_status === "unchecked").map((m) => m.repo));
  const favs = favourites();
  downloadScreen.slots = [];
  const signature = JSON.stringify([rows, [...busy], [...ready], [...favs],
    [...downloadScreen.open]]);
  if (!paintRows(wrap, signature, () => rows.flatMap((m) => offerRows(m, busy, ready, rows, favs)))) {
    return;
  }
  downloadScreen.slots.filter((btn) => btn.dataset.catDownload).forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.getAttribute("aria-disabled") === "true") return;
      btn.setAttribute("aria-disabled", "true");
      btn.textContent = "Downloading…";
      // The button no longer matches what is drawn: the next render redraws it.
      wrap._sig = null;
      try {
        // Switch to the Downloads page so the user can see progress
        showView("downloads");
        await api("/api/download", { method: "POST", body: JSON.stringify({ repo: btn.dataset.catDownload }) });
        toast("Download started");
        refreshState();
      } catch (err) {
        toast(err.message, true);
        btn.removeAttribute("aria-disabled");
        btn.textContent = "Download";
      }
    });
  });
  watchSizes(downloadScreen.slots);
}

document.querySelector("#picksBtn")?.addEventListener("click", showRecommended);
document.querySelector("#catalogHead")?.addEventListener("click", (event) => {
  const key = event.target?.closest?.("[data-sort]")?.dataset.sort;
  if (key) sortBy(key);
});
