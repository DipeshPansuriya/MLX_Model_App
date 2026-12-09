/* MLX Studio: the Engines page. One card per engine: model count, build and state.
   Engine names and notes come from the app and are drawn as text nodes only. */

const ENGINE_STATES = { installed: "installed", not_installed: "not installed",
  update: "update ready", broken: "broken: remove, or install again",
  unsupported: "not supported on this Mac", unavailable: "not available yet" };
const engineOpen = new Set(); // engines whose details are shown

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// The built in engine updates with the packages; the others with the app's lock.
function engineStateWords(engine, install) {
  if (install?.running && String(install.kind).startsWith(engine.id)) return "working…";
  const versions = state.snapshot?.versions || {};
  if (engine.id === "mlx" && (versions.mlx_update || versions.mlx_lm_update)) return "update ready";
  return ENGINE_STATES[engine.state] || "";
}

function engineButtons(engine, install) {
  const off = !!install?.running;
  const button = (action, words, disabled, onClick) => dom("button", {
    cls: "btn btn-mini", text: words,
    attrs: { type: "button", "aria-label": `${words} ${engine.name}`, ...(off || disabled ? { disabled: "" } : {}) },
    data: { engine: engine.id, action },
    on: { click: onClick },
  });
  const serving = !!state.server?.running && runningEngine() === engine.id;
  if (engine.id === "mlx") {
    const versions = state.snapshot?.versions || {};
    return versions.mlx_update || versions.mlx_lm_update || versions.mlx_missing
      ? [dom("button", { cls: "btn btn-mini", text: "Update packages",
        attrs: { type: "button", "aria-label": "Update the MLX packages", ...(off ? { disabled: "" } : {}) },
        data: { mlxUpdate: "1" }, on: { click: () => installEngine("mlx") } })]
      : [];
  }
  if (!engine.installable) return [];
  const unsupported = engine.state === "unsupported";
  const buttons = [button("install", "Install / Update", unsupported || engine.state === "installed",
    () => changeEngine(engine.id, "install"))];
  if (["installed", "update", "broken"].includes(engine.state)) {
    buttons.push(button("remove", "Remove", serving, () => changeEngine(engine.id, "remove")));
  }
  return buttons;
}

function engineCard(engine, install) {
  const open = engineOpen.has(engine.id);
  const unsupported = engine.state === "unsupported";
  const serving = !!state.server?.running && runningEngine() === engine.id;
  const note = !engine.installable && engine.reason ? engine.reason
    : unsupported ? engine.unsupported
      : serving && engine.installable ? "Stop the API server to remove this engine." : "";
  const missing = (engine.missing || []).map(([what, why]) =>
    dom("li", { text: why ? `${what}: ${why}` : what }));
  const count = typeof engine.models === "number" ? plural(engine.models, "model") : "no models";
  const more = dom("div", { cls: "eng-more" },
    missing.length ? dom("p", { cls: "hint", text: "This engine does not have:" }) : null,
    missing.length ? dom("ul", { cls: "hint eng-list" }, missing) : null);
  more.hidden = !open;
  // The note stays in view without opening: it says why nothing can be pressed.
  const shown = note ? dom("p", { cls: "hint", text: note }) : null;
  const toggle = () => {
    if (!engineOpen.delete(engine.id)) engineOpen.add(engine.id);
    paintEngineCards(state.snapshot?.install);
  };
  return dom("div", { cls: "card eng-card" },
    dom("div", { cls: "eng-head" },
      dom("button", { cls: "chev", text: open ? "▾" : "▸",
        attrs: { type: "button", "aria-expanded": open, "aria-label": `Details of ${engine.name}` },
        data: { key: `ex-${engine.id}`, expandEngine: engine.id }, on: { click: toggle } }),
      dom("div", { cls: "eng-name" },
        dom("div", { cls: "card-name", text: engine.name }),
        dom("div", { cls: "card-sub mono", text: engine.build ? `build ${engine.build}` : "no build" })),
      dom("span", { cls: "muted", text: count }),
      dom("span", { cls: "pill", text: engineStateWords(engine, install) }),
      dom("div", { cls: "eng-actions" }, engineButtons(engine, install))),
    shown, more);
}

function paintEngineCards(install) {
  const wrap = $("#engineCards");
  if (!wrap) return;
  const list = engineList();
  const ready = list.filter((e) => e.state === "installed" || e.state === "update").length;
  setText($("#engineSummary"), list.length ? `${ready} of ${list.length} installed` : "");
  const signature = JSON.stringify([list, install?.running, install?.kind, state.server?.running,
    state.server?.engine, [...engineOpen], state.snapshot?.versions]);
  paintRows(wrap, signature, () => list.map((engine) => engineCard(engine, install)));
}

// Asks the app to look up the newest releases again, then draws the cards.
async function checkEngineUpdates() {
  const button = $("#engineCheckBtn");
  button.setAttribute("aria-disabled", "true");
  toast("Checking PyPI…");
  try {
    const versions = await api("/api/versions");
    refreshState();
    const news = versions.mlx_update || versions.mlx_lm_update;
    toast(news ? "An engine update is ready" : "Version check complete: everything is up to date");
  } catch (err) {
    toast(err.message, true);
  }
  button.removeAttribute("aria-disabled");
}

function wireEnginesPage() {
  $("#engineCheckBtn").addEventListener("click", () => {
    if ($("#engineCheckBtn").getAttribute("aria-disabled") !== "true") checkEngineUpdates();
  });
}
