/* MLX Studio: the rail, the section sidebar and its width. */
const SECTION_VIEWS = {
  workspace: ["chat"],
  server: ["server", "logs", "config"],
  models: ["models", "download", "loadtest"],
  settings: ["settings", "files", "appearance", "shortcuts", "mac", "assistants"],
  help: ["help"],
};
// rail and inset: what lies left of the sidebar panel.
const SIDE = { min: 200, max: 360, start: 232, step: 16, rail: 52, inset: 8 };
// The view last open in each section; the rail goes back to it.
const lastView = {};
const sectionOf = (view) =>
  Object.keys(SECTION_VIEWS).find((section) => SECTION_VIEWS[section].includes(view));

function paintShell(view) {
  const section = sectionOf(view);
  lastView[section] = view;
  $$(".rail-btn").forEach((button) => {
    if (button.dataset.section === section) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  });
  $$(".side-group").forEach((group) => { group.hidden = group.dataset.section !== section; });
}

function openSection(section) {
  setSidebar(true);
  showView(lastView[section] || SECTION_VIEWS[section][0]);
}

// Kept for the next start where the browser allows it.
function remember(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage is off */ }
}
function recall(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function setSidebar(open) {
  $("#sidebar").hidden = !open;
  $("#sideResize").hidden = !open;
  $("#sideToggle").setAttribute("aria-expanded", String(open));
  remember("mlx-sidebar", open ? "open" : "closed");
}

function setSideWidth(wanted) {
  const width = Math.round(Math.min(SIDE.max, Math.max(SIDE.min, Number(wanted) || SIDE.start)));
  $("#sidebar").style.width = `${width}px`;
  $("#sideResize").setAttribute("aria-valuenow", String(width));
  remember("mlx-sidebar-width", String(width));
}

function wireShell() {
  $$(".rail-btn").forEach((button) =>
    button.addEventListener("click", () => openSection(button.dataset.section)));
  $("#sideToggle").addEventListener("click", () => setSidebar($("#sidebar").hidden));
  $("#navDownloads").addEventListener("click", () => {
    showView("download");
    setDownloadsOpen(true);
    $("#toggleDownloads").focus();
  });
  let width = Number(recall("mlx-sidebar-width")) || SIDE.start;
  const resize = (next) => {
    width = Math.min(SIDE.max, Math.max(SIDE.min, next));
    setSideWidth(width);
  };
  const handle = $("#sideResize");
  handle.addEventListener("keydown", (event) => {
    const next = { ArrowLeft: width - SIDE.step, ArrowRight: width + SIDE.step,
      Home: SIDE.min, End: SIDE.max, Enter: SIDE.start }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    resize(next);
  });
  handle.addEventListener("dblclick", () => resize(SIDE.start));
  handle.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    handle.setPointerCapture(event.pointerId);
  });
  handle.addEventListener("pointermove", (event) => {
    if (handle.hasPointerCapture(event.pointerId)) resize(event.clientX - SIDE.rail - SIDE.inset);
  });
  resize(width);
  setSidebar(recall("mlx-sidebar") !== "closed");
}
