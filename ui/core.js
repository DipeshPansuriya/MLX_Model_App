/* ─────────────────────────────────────────────────────────────
   MLX Studio — front-end controller
   ───────────────────────────────────────────────────────────── */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const state = {
  snapshot: null,
  messages: [],
  streaming: false,
  pollTimer: null,
  // The model the user chats with, and whether the server can be asked.
  chatModel: "",
  chatStatus: "",
  chatRef: null, // {id, updated} of the saved chat on screen
  screenKey: "", // names this chat on screen to the app, so a lost answer saves no copy
  unsaved: false, // the saved chat on screen lacks turns
  chatBusy: false, // its settings are being saved
  saveHistory: "on",
  historySaving: 0,
  historyRows: new Map(),
  historySeq: 0,
  openSeq: 0,
  renameId: "",
  nameKind: "", // what the name form is for: "chat", "folder" or "new-folder"
  historyMore: new Map(), // chat id to its menu button
  folders: [], // the chat folders, as the app listed them
  closedFolders: new Set(), // folders folded shut in the sidebar
  catalog: null,
  search: null,
  aliases: {}, // repo to its saved alias
  aliasRepo: "", // the model the alias editor is open for
  aliasSaving: false,
  searchSeq: 0,
  downloadsOpen: false,
  lastServerRunning: false,
  refreshing: null,
  refreshAgain: false,
  serverMode: "",
  // The API Server card: the user's edits (null: follow the server), what ran last
  // (when just opened: the last set that started), and edits to keep over a start.
  server: null,
  serverDraft: null,
  serverLast: [],
  serverLastBackground: null,
  serverRan: null, // { engine, anthropic } of the server that ran last
  keptSet: false,
  keptBox: false,
  boxEngine: null, // the engine the background box shows
  boxPick: {}, // clicks on that box, by engine
  serverStartError: "",
  serverSending: false,
  stopping: false, // Stop was pressed and the server is still going down
  guideSeen: false,
  portTyped: false, // the port box holds an unsaved edit
  openStartSaving: false,
  lastApplyNotice: null,
  view: "",
  // Test Connection: of the server with this pid, while it runs or what it found.
  test: { pid: null, running: false, result: null, error: "" },
  // Start at login: what the app last said, and for which server it was asked.
  autostart: null,
  autostartAt: null,
  autostartBusy: false,
  autostartError: "",
  autostartChanges: 0,
  theme: "system", // as last saved
  themeSaving: 0, // while a choice is being saved, polls may still carry the old one
  // The Configuration page: whose values it shows, and each field as it was loaded.
  config: { repo: "", view: null, loaded: {}, seq: 0 },
  // The Load Test page: the model, its figures and what the user chose.
  lt: { repo: "", view: null, seq: 0, picked: new Set(), extra: [], loaded: {},
    signature: "", testing: false, sending: false },
};

/* ───────────── utilities ───────────── */
// The app opens this window at /#t=<token>. A fragment is never sent to the
// server; we keep it for this tab only and take it out of the address bar.
// Every /api request carries it.
const API_TOKEN = (() => {
  const m = /^#t=([A-Za-z0-9_-]{32,})$/.exec(location.hash);
  let token = m ? m[1] : "";
  try {
    if (token) sessionStorage.setItem("mlx-token", token);
    else token = sessionStorage.getItem("mlx-token") || "";
  } catch (_) { /* storage off: the token lives in memory until reload */ }
  if (m) history.replaceState(null, "", location.pathname + location.search);
  return token;
})();

function apiHeaders() {
  return { "Content-Type": "application/json", "X-MLX-Token": API_TOKEN };
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: apiHeaders(),
    ...opts,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).error || msg; } catch (_) {}
    // answered: the app said no, unlike a request that never got through.
    throw Object.assign(new Error(msg), { answered: true });
  }
  return res.json();
}

// Touch the DOM only when content changes, so polling never steals focus,
// clears a selection, closes a dropdown or repeats a screen reader message.
function setHTML(el, html) {
  if (el._lastHtml === html) return false;
  const focused = focusedSelector(el);
  el._lastHtml = html;
  el.innerHTML = html;
  if (focused) el.querySelector(focused)?.focus({ preventScroll: true });
  return true;
}

// A redraw replaces card buttons; this finds the same one again by its data-*.
function focusedSelector(el) {
  const now = document.activeElement;
  if (!now || !el.contains?.(now)) return "";
  // A button with a slot keeps it when its action changes (Download becomes Installed).
  return Object.entries(now.dataset || {})
    .filter(([k]) => !(now.dataset.slot && ["act", "catDownload"].includes(k)))
    .map(([k, v]) => `[data-${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}="${CSS.escape(v)}"]`)
    .join("");
}

function setText(el, text) {
  if (el._lastText === text) return false;
  el._lastText = text;
  el.textContent = text;
  return true;
}

function toast(text, bad = false) {
  const el = $("#toast");
  el.textContent = text;
  el.className = "show" + (bad ? " bad" : "");
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.className = bad ? "bad" : ""; }, 3200);
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

/* ───────────── copy model name ───────────── */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (_) { /* API missing or refused: copy through a selection instead */ }
  const before = document.activeElement;
  const area = document.createElement("textarea");
  area.value = text;
  area.className = "sr-only";
  area.setAttribute("readonly", "");
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (_) { /* reported by the caller */ }
  area.remove();
  before?.focus?.();
  return ok;
}

const COPY_LABEL = "Copy model name";

// What API clients send as "model": the alias if there is one, else the repo id.
// The name a client must send now: until Apply changes, a running server still
// answers to what it was started with, not to a newly saved alias.
function clientName(repo) {
  const server = state.snapshot?.server;
  if (!server?.running || !(server.repos || []).includes(repo)) return aliasOf(repo) || repo;
  return (repo === server.repo && server.alias) || repo;
}

// Our own check mark: fixed markup, never built from data.
const TICK_SVG = '<svg class="ico tick" viewBox="0 0 20 20" aria-hidden="true" focusable="false">' +
  '<path d="M4.5 10.5l3.5 3.5 7.5-8"/></svg>';

function copyButton(repo) {
  const name = clientName(repo);
  return `<button class="btn btn-mini btn-ghost" type="button" data-copy="${esc(name)}" aria-label="${COPY_LABEL} ${esc(name)}">${COPY_LABEL}</button>`;
}

// One listener for every card, including cards drawn later.
document.addEventListener("click", async (e) => {
  const btn = e.target.closest?.("[data-copy]");
  if (!btn) return;
  const repo = btn.dataset.copy;
  if (!(await copyText(repo))) {
    toast(`Copy failed. Model name: ${repo}`, true);
    return;
  }
  toast(`Copied ${repo}`);
  btn.textContent = "Copied";
  btn.dataset.done = "1"; // a check mark drawn by the style sheet
  clearTimeout(btn._t);
  btn._t = setTimeout(() => { btn.textContent = COPY_LABEL; delete btn.dataset.done; }, 1600);
});

function notify(title, body) {
  try {
    if (typeof Notification === "undefined") return;
    if (Notification.permission === "granted") new Notification(title, { body });
    else if (Notification.permission !== "denied") Notification.requestPermission();
  } catch (_) { /* notifications are best effort */ }
}

/* ───────────── navigation ───────────── */
const VIEWS = ["server", "chat", "models", "download", "downloads", "engines", "config",
  "loadtest", "logs", "settings", "files", "appearance", "shortcuts", "mac", "assistants", "help"];

function showView(name) {
  if (!VIEWS.includes(name)) name = VIEWS[0];
  $$(".nav-item").forEach((b) => {
    const current = b.dataset.view === name;
    b.classList.toggle("active", current);
    if (current) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
  paintShell(name);
  if (name === "chat" && state.view !== "chat" && typeof peekHistory === "function") peekHistory();
  if (location.hash.slice(1) !== name) location.hash = name;
  if (name === "logs") { loadLogs(); globalThis.loadRequests?.(); }
  if (name === "models") refreshModels();
  if (name === "download") loadCatalog();
  state.view = name;
  if (name === "config") loadConfig();
  if (name === "loadtest") loadLoadTest();
  watchMac(name === "mac");
  if (name === "settings") loadLoginOpen();
  if (name === "assistants") loadAssistants();
}
$$(".nav-item").forEach((btn) => btn.addEventListener("click", () => showView(btn.dataset.view)));
window.addEventListener("hashchange", () => showView(location.hash.slice(1)));

/* ───────────── state refresh ───────────── */
// One request at a time: a call made while one is running asks for one more.
function refreshState() {
  if (state.refreshing) {
    state.refreshAgain = true;
    return state.refreshing;
  }
  state.refreshing = (async () => {
    do {
      state.refreshAgain = false;
      try {
        const snap = await api("/api/state");
        state.snapshot = snap;
        render(snap);
      } catch (err) {
        console.warn("state refresh failed", err);
      }
    } while (state.refreshAgain);
    state.refreshing = null;
  })();
  return state.refreshing;
}

/* ───────────── appearance ───────────── */
const THEMES = ["system", "light", "dark"];

// The app window takes the colours from its native appearance; data-theme does the
// same in a browser. "System" leaves both to macOS.
function paintTheme(theme) {
  state.theme = THEMES.includes(theme) ? theme : "system";
  const root = document.documentElement;
  if (state.theme === "system") delete root.dataset.theme;
  else root.dataset.theme = state.theme;
  for (const name of THEMES) $(`#theme-${name}`).checked = name === state.theme;
}

async function chooseTheme(theme) {
  const before = state.theme;
  state.themeSaving += 1;
  paintTheme(theme);
  try {
    await api("/api/ui/settings", { method: "POST", body: JSON.stringify({ theme }) });
  } catch (err) {
    paintTheme(before);
    toast(`Could not save the appearance: ${err.message}`, true);
  } finally {
    state.themeSaving -= 1;
  }
  refreshState();
}

