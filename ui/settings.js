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

/* ───────────── what each refresh paints ───────────── */
// render() is wrapped once, so that server.js stays as it is.
const renderBase = render;
render = (snap) => {
  renderBase(snap);
  if (!state.fontSaving) paintFont(snap.ui?.font_size);
};

function wireAppearance() {
  $("#fontSize").addEventListener("change", (event) => chooseFont(event.target.value));
  $("#appearanceReset").addEventListener("click", resetAppearance);
}

function wireSettings() {
  wireLinks();
  wireAppearance();
}
wireSettings();
