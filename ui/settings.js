/* MLX Studio: the Settings pages and Help. Loaded after shell.js, before app.js. */

// Pages that open in the browser. Nothing is fetched: a link opens only when pressed.
const SITE = "https://github.com/DipeshPansuriya/MLX_Model_App";
const LINKS = {
  docs: `${SITE}#readme`,
  project: SITE,
  issues: `${SITE}/issues`,
  bug: `${SITE}/issues/new?template=bug_report.md`,
};

function openLink(name) {
  const url = LINKS[name];
  if (url) window.open(url, "_blank", "noopener");
}

function wireLinks() {
  $$("[data-link]").forEach((button) =>
    button.addEventListener("click", () => openLink(button.dataset.link)));
}

/* ───────────── appearance: font size, reset ───────────── */
const FONT_SIZES = ["small", "default", "large", "larger"];
state.fontSize = "default";
state.fontSaving = 0; // while a size is being saved, polls may still carry the old one

// A page that cannot take the saved size shows the normal one.
function paintFont(size) {
  state.fontSize = FONT_SIZES.includes(size) ? size : "default";
  document.documentElement.dataset.fontSize = state.fontSize;
  $("#fontSize").value = state.fontSize;
}

async function chooseFont(size) {
  const before = state.fontSize;
  state.fontSaving += 1;
  paintFont(size);
  try {
    await api("/api/ui/settings", { method: "POST", body: JSON.stringify({ font_size: size }) });
  } catch (err) {
    paintFont(before);
    toast(`Could not save the font size: ${err.message}`, true);
  } finally {
    state.fontSaving -= 1;
  }
  refreshState();
}

async function resetAppearance() {
  const before = { theme: state.theme, size: state.fontSize };
  state.themeSaving += 1;
  state.fontSaving += 1;
  paintTheme("system");
  paintFont("default");
  try {
    await api("/api/ui/settings", {
      method: "POST", body: JSON.stringify({ theme: "system", font_size: "default" }) });
    toast("Appearance reset");
  } catch (err) {
    paintTheme(before.theme);
    paintFont(before.size);
    toast(`Could not reset the appearance: ${err.message}`, true);
  } finally {
    state.themeSaving -= 1;
    state.fontSaving -= 1;
  }
  refreshState();
}

/* ───────────── general: open at login, load the last model ───────────── */
state.loginOpen = null;
state.loginOpenBusy = false;

// It can always be switched off; it can be switched on only from the installed app.
function paintLoginOpen(found) {
  const info = found || { available: true, enabled: false };
  state.loginOpen = info;
  const box = $("#loginOpenSwitch");
  box.checked = !!info.enabled;
  const blocked = state.loginOpenBusy || (!info.available && !info.enabled);
  if (blocked) box.setAttribute("aria-disabled", "true");
  else box.removeAttribute("aria-disabled");
  if (!info.available && !info.enabled && info.unavailable_reason) {
    setText($("#loginOpenHelp"), info.unavailable_reason);
  }
  setText($("#loginOpenProblem"), info.problem || "");
}

async function loadLoginOpen() {
  try {
    const found = await api("/api/login-open");
    if (!state.loginOpenBusy) paintLoginOpen(found);
  } catch (_) { /* the switch stays as it was */ }
}

async function switchLoginOpen() {
  const box = $("#loginOpenSwitch");
  if (box.getAttribute("aria-disabled") === "true") {
    paintLoginOpen(state.loginOpen); // puts the box back
    return;
  }
  const wanted = box.checked;
  state.loginOpenBusy = true;
  paintLoginOpen(state.loginOpen);
  box.checked = wanted;
  try {
    const found = await api("/api/login-open", {
      method: "POST", body: JSON.stringify({ enabled: wanted }) });
    state.loginOpenBusy = false;
    paintLoginOpen(found);
  } catch (err) {
    state.loginOpenBusy = false;
    paintLoginOpen(state.loginOpen);
    toast(err.message, true);
  }
}

state.preloadSaving = 0;
state.preloadAsked = false;

function paintPreload(value) {
  $("#preloadSwitch").checked = value === "on";
}

async function switchPreload() {
  const before = !$("#preloadSwitch").checked;
  const wanted = $("#preloadSwitch").checked;
  state.preloadSaving += 1;
  try {
    await api("/api/ui/settings", {
      method: "POST", body: JSON.stringify({ preload_last: wanted ? "on" : "off" }) });
  } catch (err) {
    $("#preloadSwitch").checked = before;
    toast(`Could not save this choice: ${err.message}`, true);
  } finally {
    state.preloadSaving -= 1;
  }
  refreshState();
}

// Once per run of the app, at the first state. The app checks the model fits this Mac;
// the start is the normal one. A reason is shown only when it was asked for and cannot be done.
async function askPreload(snap) {
  if (state.preloadAsked) return;
  state.preloadAsked = true; // the first state decides; a switch turned on later waits for the next launch
  if (snap.ui?.preload_last !== "on") return;
  let answer;
  try {
    answer = await api("/api/preload/last", { method: "POST", body: "{}" });
  } catch (_) { return; }
  if (answer?.start) {
    try {
      await sendStart({ repo: answer.repo, engine: answer.engine, anthropic: answer.anthropic,
        background: false }, "Loading the last model\u2026");
    } catch (err) { toast(err.message, true); }
  } else if (answer?.reason) {
    toast(answer.reason, true);
  }
}

/* ───────────── assistants: a name and instructions, kept on this Mac ───────────── */
state.assistants = [];
state.assistantEdit = null; // the id being edited, or null for a new one
const PREVIEW_MAX = 90;

function paintAssistants(list) {
  state.assistants = Array.isArray(list) ? list : [];
  const rows = state.assistants.map((one) => {
    const row = textNode("div", "set-row");
    const text = textNode("div", "set-text");
    text.appendChild(textNode("span", "set-title", one.name));
    const first = one.prompt.split("\n")[0];
    text.appendChild(textNode("p", "set-help",
      first.length > PREVIEW_MAX ? `${first.slice(0, PREVIEW_MAX)}\u2026` : first));
    const side = textNode("div", "set-control");
    side.appendChild(rowButton("btn btn-mini", "Edit", `Edit ${one.name}`, () => editAssistant(one.id)));
    side.appendChild(rowButton("btn btn-mini btn-danger", "Delete", `Delete ${one.name}`,
      () => deleteAssistant(one.id)));
    row.appendChild(text);
    row.appendChild(side);
    return row;
  });
  if (!rows.length) {
    const none = textNode("div", "set-row");
    none.appendChild(textNode("p", "set-help", "No assistants yet. Press New assistant to make one."));
    rows.push(none);
  }
  $("#assistantList").replaceChildren(...rows);
  const pick = $("#chatAssistant");
  const chosen = pick.value;
  const none = textNode("option", "", "None");
  none.value = "";
  pick.replaceChildren(none, ...state.assistants.map((one) => {
    const option = textNode("option", "", one.name);
    option.value = one.id;
    return option;
  }));
  pick.value = state.assistants.some((one) => one.id === chosen) ? chosen : "";
}

function resetAssistantForm() {
  state.assistantEdit = null;
  $("#assistantName").value = "";
  $("#assistantPrompt").value = "";
  setText($("#assistantError"), "");
  setText($("#assistantFormTitle"), "New assistant");
}

async function loadAssistants() {
  try {
    const found = await api("/api/assistants");
    paintAssistants(found.assistants);
    setText($("#assistantError"), found.problem || "");
  } catch (_) { /* the list stays as it was */ }
}

function editAssistant(id) {
  const one = state.assistants.find((item) => item.id === id);
  if (!one) return;
  state.assistantEdit = id;
  $("#assistantName").value = one.name;
  $("#assistantPrompt").value = one.prompt;
  setText($("#assistantError"), "");
  setText($("#assistantFormTitle"), `Edit ${one.name}`);
  $("#assistantName").focus();
}

async function saveAssistant() {
  const name = $("#assistantName").value.trim();
  const prompt = $("#assistantPrompt").value.trim();
  if (!name || !prompt) {
    setText($("#assistantError"), "Give the assistant a name and instructions.");
    return;
  }
  const body = { action: "save", name, prompt };
  if (state.assistantEdit) body.id = state.assistantEdit;
  try {
    const found = await api("/api/assistants", { method: "POST", body: JSON.stringify(body) });
    resetAssistantForm();
    paintAssistants(found.assistants);
    toast("Assistant saved");
  } catch (err) {
    setText($("#assistantError"), err.message); // the form keeps what was typed
  }
}

async function deleteAssistant(id) {
  const one = state.assistants.find((item) => item.id === id);
  if (!one || !confirm(`Delete the assistant "${one.name}"?`)) return;
  try {
    const found = await api("/api/assistants", {
      method: "POST", body: JSON.stringify({ action: "delete", id }) });
    if (state.assistantEdit === id) resetAssistantForm();
    paintAssistants(found.assistants);
  } catch (err) {
    toast(err.message, true);
  }
}

// Choosing one fills the system prompt; None leaves what is typed.
function pickAssistant() {
  const one = state.assistants.find((item) => item.id === $("#chatAssistant").value);
  if (one) $("#chatSystem").value = one.prompt;
}

/* ───────────── what each refresh paints ───────────── */
// render() is wrapped once, so that server.js stays as it is.
const renderBase = render;
render = (snap) => {
  renderBase(snap);
  if (!state.fontSaving) paintFont(snap.ui?.font_size);
  if (!state.preloadSaving) paintPreload(snap.ui?.preload_last);
  askPreload(snap);
};

/* ───────────── shortcuts: one table drives the keys and the page ───────────── */
// Only Command with a plain letter or comma. Never Command+P (print) or the system's own
// keys; never Control (on a Mac, Control+B moves the cursor in a text field).
const CMD = "\u2318";
const SHORTCUTS = [
  { key: "n", label: "New chat", caps: [CMD, "N"],
    run() { showView("chat"); newChat(); } },
  { key: "b", label: "Show or hide the sidebar", caps: [CMD, "B"],
    run() { setSidebar($("#sidebar").hidden); } },
  { key: "k", label: "Search saved chats", caps: [CMD, "K"],
    run() { openSection("workspace"); showView("chat"); showChatPanel("history"); } },
  { key: ",", label: "Open settings", caps: [CMD, ","],
    run() { openSection("settings"); } },
];
// Typed in the message box, so they are listed but not handled here.
const TYPING_KEYS = [
  { label: "Send message", caps: ["\u21A9"] },
  { label: "New line", caps: ["\u21E7", "\u21A9"] },
];

function onShortcut(event) {
  if (!event.metaKey || event.ctrlKey || event.altKey || event.shiftKey || event.isComposing) return;
  const found = SHORTCUTS.find((item) => item.key === String(event.key).toLowerCase());
  if (!found) return;
  event.preventDefault();
  if (!event.repeat) found.run();
}

function paintShortcuts() {
  const card = $("#shortcutList");
  card.replaceChildren(...[...SHORTCUTS, ...TYPING_KEYS].map((item) => {
    const row = textNode("div", "set-row");
    const text = textNode("div", "set-text");
    text.appendChild(textNode("div", "set-title", item.label));
    const caps = textNode("div", "set-control");
    for (const cap of item.caps) caps.appendChild(textNode("kbd", "keycap", cap));
    row.appendChild(text);
    row.appendChild(caps);
    return row;
  }));
}

/* ───────────── This Mac ───────────── */
const MAC_EVERY = 3000;
state.macTimer = null;
state.macShown = "";

const dash = "\u2014";
const gb = (bytes) => `${(bytes / 1024 ** 3).toFixed(1)} GB`;
const known = (value) => value !== null && value !== undefined;

function meter(label, percent) {
  const bar = textNode("div", "meter");
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", label);
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  const fill = textNode("div", "meter-fill");
  if (known(percent)) {
    const value = Math.round(percent);
    bar.setAttribute("aria-valuenow", String(value));
    fill.style.width = `${value}%`;
  }
  bar.appendChild(fill);
  return bar;
}

function factRow(title, value, extra) {
  const row = textNode("div", "set-row");
  row.appendChild(textNode("div", "set-title", title));
  const side = textNode("div", "set-control");
  side.appendChild(textNode("span", "mono", value));
  if (extra) side.appendChild(extra);
  row.appendChild(side);
  return row;
}

function meterRow(label, percent) {
  const row = textNode("div", "set-row meter-row");
  row.appendChild(meter(label, percent));
  row.appendChild(textNode("span", "mono meter-value", known(percent) ? `${Math.round(percent)}%` : dash));
  return row;
}

function paintMac(info) {
  const shown = JSON.stringify(info);
  if (shown === state.macShown) return;
  state.macShown = shown;
  const system = [info.os_name, info.os_version].filter(Boolean).join(" ");
  const cores = known(info.cores) ? `${info.cores} cores` : dash;
  const threads = known(info.threads) ? `${info.threads} threads` : "";
  const cards = [
    [factRow("System", system || dash)],
    [
      factRow("Chip", info.chip || dash),
      factRow("Architecture", info.arch || dash),
      factRow("Cores", [cores, threads].filter((t) => t !== dash && t).join(", ") || dash),
      meterRow("Processor use", info.cpu_percent),
    ],
    [
      factRow("Memory", known(info.ram_total_bytes) ? gb(info.ram_total_bytes) : dash),
      factRow("Free memory", known(info.ram_free_bytes) ? `${gb(info.ram_free_bytes)} free` : dash),
      meterRow("Memory use", info.ram_used_percent),
    ],
  ];
  $("#macPanel").replaceChildren(...cards.map((rows) => {
    const card = textNode("div", "set-card");
    rows.forEach((row) => card.appendChild(row));
    return card;
  }));
}

async function loadMac() {
  try {
    paintMac(await api("/api/mac"));
  } catch (err) {
    if (!state.macShown) toast(`Could not read this Mac: ${err.message}`, true);
  }
}

// Asks now and every few seconds, only while the page is open.
state.macRun = 0;
function watchMac(on) {
  clearTimeout(state.macTimer);
  state.macTimer = null;
  const visit = ++state.macRun; // a request still on its way from an earlier visit stops there
  if (!on) return;
  const tick = async () => {
    await loadMac();
    if (visit === state.macRun) state.macTimer = setTimeout(tick, MAC_EVERY);
  };
  tick();
}

async function openMonitor() {
  try {
    await api("/api/mac/monitor", { method: "POST", body: "{}" });
  } catch (err) {
    toast(`Could not open the system monitor: ${err.message}`, true);
  }
}

function wireAppearance() {
  $("#fontSize").addEventListener("change", (event) => chooseFont(event.target.value));
  $("#appearanceReset").addEventListener("click", resetAppearance);
}

function wireSettings() {
  wireLinks();
  wireAppearance();
  $("#macMonitor").addEventListener("click", openMonitor);
  $("#loginOpenSwitch").addEventListener("change", switchLoginOpen);
  $("#loginOpenSwitch").addEventListener("click", (event) => {
    // aria-disabled keeps the focus but not the box: stop it flipping.
    if (event.target.getAttribute("aria-disabled") === "true") event.preventDefault();
  });
  $("#preloadSwitch").addEventListener("change", switchPreload);
  $("#assistantSave").addEventListener("click", saveAssistant);
  $("#assistantCancel").addEventListener("click", resetAssistantForm);
  $("#assistantNew").addEventListener("click", () => { resetAssistantForm(); $("#assistantName").focus(); });
  $("#chatAssistant").addEventListener("change", pickAssistant);
  document.addEventListener("keydown", onShortcut);
  paintShortcuts();
}
wireSettings();
