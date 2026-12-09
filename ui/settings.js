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

function wireSettings() {
  $$("[data-link]").forEach((button) =>
    button.addEventListener("click", () => openLink(button.dataset.link)));
}

wireSettings();
