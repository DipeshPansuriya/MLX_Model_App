/* MLX Studio: saved chats and chat settings. */
/* ───────────── saved chats ───────────── */
// Chat text, titles and file names are drawn as text nodes only, never as markup.
// field, key, lowest, highest, whole number, name
const CHAT_SETTINGS = [
  ["#chatMaxTokens", "max_tokens", 64, 131072, true, "Max reply tokens"],
  ["#chatTemp", "temperature", 0, 2, false, "Temperature"],
  ["#chatTopP", "top_p", 0.05, 1, false, "Top p"],
];
// button, panel, what takes the focus
const CHAT_PANELS = {
  settings: ["#chatSettingsBtn", "#chatSettingsPanel", "#chatSystem"],
};
const REPLY_RUNS = "Wait for the reply to end, or press Stop,";

const post = (body) => ({ method: "POST", body: JSON.stringify(body) });

// What the settings panel asks for; an empty field leaves the Configuration value.
// invalid is the first field that cannot be sent.
function chatExtras() {
  const settings = {};
  let invalid = null;
  let problem = "";
  for (const [field, key, low, high, whole, name] of CHAT_SETTINGS) {
    const input = $(field);
    const text = String(input.value).trim();
    const value = Number(text);
    const bad = !!input.validity?.badInput
      || (!!text && !(value >= low && value <= high && (!whole || Number.isInteger(value))));
    input.setAttribute("aria-invalid", String(bad));
    if (bad) {
      invalid ||= input;
      problem ||= `${name} must be ${whole ? "a whole number " : ""}from ${low} to ${high}.`;
    } else if (text) settings[key] = value;
  }
  setText($("#chatSettingsError"), problem);
  return { system: $("#chatSystem").value, settings, invalid };
}

function fillSettings(chat) {
  $("#chatSystem").value = chat?.system || "";
  for (const [field, key] of CHAT_SETTINGS) {
    $(field).value = String(chat?.settings?.[key] ?? "");
    $(field).removeAttribute("aria-invalid");
  }
  setText($("#chatSettingsError"), "");
  setText($("#chatSettingsState"), "");
}

async function saveChatSettings() {
  const { system, settings, invalid } = chatExtras();
  const say = (text) => setText($("#chatSettingsState"), text);
  if (invalid) { say(""); invalid.focus(); return; }
  const ref = state.chatRef;
  if (state.saveHistory === "off" || $("#chatTemporary").checked) {
    return say("Used from the next message. Not saved.");
  }
  if (!ref) return say("Used from the next message.");
  if (state.streaming) return say("A reply is running: used from the next message.");
  if (state.chatBusy) return;
  state.chatBusy = true;
  say("Saving…");
  try {
    const chat = await api("/api/chats/settings",
      post({ id: ref.id, updated: ref.updated, system, settings }));
    if (state.chatRef !== ref) return;
    state.chatRef = { id: chat.id, updated: chat.updated };
    say("Saved with this chat.");
  } catch (err) {
    if (state.chatRef !== ref) return;
    say("");
    setText($("#chatSettingsError"), err.message);
  } finally {
    state.chatBusy = false;
  }
}

function paintSaveState() {
  setText($("#chatSaveState"), $("#chatTemporary").checked
    ? "Temporary chat: nothing is saved."
    : state.saveHistory === "off"
      ? "Saving is off: nothing new is saved. Turn Save history on under Settings, General."
      : state.chatRef ? (state.unsaved
        ? "Not saved yet: the next reply also saves the missing turns." : "Saved chat.")
        : state.messages.length ? "Not saved yet: the next reply saves this whole chat."
          : "This chat will be saved on this Mac.");
}

function paintSaveHistory(value) {
  state.saveHistory = value === "off" ? "off" : "on";
  $("#historySave").checked = state.saveHistory === "on";
  paintSaveState();
}

async function chooseSaveHistory(value) {
  const before = state.saveHistory;
  state.historySaving += 1;
  paintSaveHistory(value);
  try {
    await api("/api/ui/settings", post({ save_history: value }));
  } catch (err) {
    paintSaveHistory(before);
    toast(`Could not change Save history: ${err.message}`, true);
  } finally {
    state.historySaving -= 1;
  }
  refreshState();
}

// Throws the chat on screen away; a saved one stays in History.
function newChat() {
  // The reply being generated belongs to that chat.
  if (state.streaming) api("/api/chat/stop", post({})).catch(() => {});
  state.messages = [];
  if (typeof ProjectsUI === "object") ProjectsUI.detach();
  state.chatRef = null;
  state.screenKey = "";
  state.unsaved = false;
  state.openSeq += 1;
  $("#messages").replaceChildren();
  $("#chatEmpty").hidden = false;
  fillSettings(null);
  setText($("#chatSaveError"), "");
  paintSaveState();
}

// name is "settings" (the sheet at the right of the chat).
function setChatPanel(name, open) {
  const [button, panel] = CHAT_PANELS[name];
  $(panel).hidden = !open;
  $(button).setAttribute("aria-expanded", String(open));
}

function showChatPanel(name) {
  setChatPanel(name, true);
  if (name === "settings") loadAssistants();
  $(CHAT_PANELS[name][2]).focus();
}

// Closed by the user: the focus goes back to the button that opened it.
function closeChatPanel(name) {
  setChatPanel(name, false);
  $(CHAT_PANELS[name][0]).focus();
}

// The list is part of the sidebar: it is read when the chat screen comes up.
const peekHistory = () => loadHistory();

const historyStatus = (text) => setText($("#historyStatus"), text);

function textNode(tag, className, text = "") {
  const el = document.createElement(tag);
  el.className = className;
  el.textContent = text;
  return el;
}

function rowButton(className, text, label, onClick) {
  const button = textNode("button", className, text);
  button.setAttribute("type", "button");
  button.setAttribute("aria-label", label);
  button.addEventListener("click", onClick);
  return button;
}

function rowOf(...parts) {
  const row = textNode("li", "history-row");
  for (const part of parts) row.appendChild(part);
  return row;
}

function historyRow(chat) {
  const open = rowButton("history-open", chat.title, `Open chat: ${chat.title}`,
    () => openChat(chat.id));
  if (state.chatRef?.id === chat.id) open.setAttribute("aria-current", "true");
  const meta = textNode("span", "history-meta", [
    new Date(chat.updated).toLocaleString(),
    `${chat.count} messages`,
    chat.model ? displayName(chat.model) : "",
  ].filter(Boolean).join(" · "));
  const rename = rowButton("btn btn-mini", "Rename", `Rename chat: ${chat.title}`,
    () => openRename(chat));
  const remove = rowButton("btn btn-mini btn-danger", "Delete", `Delete chat: ${chat.title}`,
    () => deleteChat(chat.id, `"${chat.title}"`));
  state.historyRows.set(chat.id, rename);
  return rowOf(open, meta, rename, remove);
}

function brokenRow({ id, reason }) {
  const name = `${id}.json`;
  return rowOf(textNode("span", "history-broken", `Broken file ${name}: ${reason}`),
    rowButton("btn btn-mini btn-danger", "Delete", `Delete broken file ${name}`,
      () => deleteChat(id, `the file ${name}`)));
}

async function loadHistory() {
  const seq = ++state.historySeq;
  try {
    const { chats, broken } = await api("/api/chats");
    if (seq !== state.historySeq) return;
    state.historyRows = new Map();
    $("#historyList").replaceChildren(...chats.map(historyRow));
    $("#historyBroken").replaceChildren(...broken.map(brokenRow));
    historyStatus([
      chats.length ? "" : "No saved chats yet.",
      broken.length ? `${broken.length} file(s) cannot be read.` : "",
    ].filter(Boolean).join(" "));
  } catch (err) {
    if (seq === state.historySeq) historyStatus(`Could not read the saved chats: ${err.message}`);
  }
}

async function openChat(id) {
  if (state.streaming) return historyStatus(`${REPLY_RUNS} before opening a chat.`);
  const seq = ++state.openSeq;
  let chat;
  try {
    chat = await api(`/api/chats/get?id=${encodeURIComponent(id)}`);
  } catch (err) {
    return historyStatus(`Could not open the chat: ${err.message}`);
  }
  // A message, New chat or a later Open came first.
  if (seq !== state.openSeq || state.streaming) return;
  state.messages = chat.messages.map(({ role, content }) => ({ role, content }));
  if (typeof ProjectsUI === "object") ProjectsUI.detach();
  state.chatRef = { id: chat.id, updated: chat.updated };
  state.screenKey = "";
  state.unsaved = false;
  $("#chatTemporary").checked = false;
  $("#messages").replaceChildren();
  $("#chatEmpty").hidden = chat.messages.length > 0;
  for (const message of chat.messages) {
    const reply = message.role === "assistant";
    const el = addMessage(message.role, reply ? "" : message.content);
    addFiles(el, (message.files || []).map((file) => file.path));
    if (!reply) continue;
    paintReply(el, { thinking: message.thinking || "", answer: message.content });
    addMeta(el, statsLine(message));
  }
  fillSettings(chat);
  setText($("#chatSaveError"), "");
  paintSaveState();
  setChatPanel("settings", false);
  loadHistory();
  const carries = chat.messages.some((m) => m.files?.length);
  setText($("#chatAnnounce"), `Opened chat: ${chat.title}` + (carries
    ? ". Its attached files are sent again with your next message." : ""));
  const input = $("#input");
  (input.disabled ? $("#searchRowBtn") : input).focus();
}

function openRename(chat) {
  state.renameId = chat.id;
  $("#renameInput").value = chat.title;
  setText($("#renameError"), "");
  $("#renameForm").hidden = false;
  $("#renameInput").focus();
}

function hideRename() {
  state.renameId = "";
  $("#renameForm").hidden = true;
}

function closeRename() {
  const id = state.renameId;
  hideRename();
  (state.historyRows.get(id) || $("#searchRowBtn")).focus();
}

async function saveTitle() {
  const id = state.renameId;
  if (!id) return;
  setText($("#renameError"), "");
  try {
    await api("/api/chats/rename", post({ id, title: $("#renameInput").value }));
  } catch (err) {
    return setText($("#renameError"), err.message);
  }
  await loadHistory();
  if (state.renameId === id) closeRename();
}

async function deleteChat(id, name) {
  if (!confirm(`Delete ${name}? This cannot be undone, and it is not a secure erase.`)) return;
  try {
    await api("/api/chats/delete", post({ id, confirm: true }));
  } catch (err) {
    return historyStatus(`Could not delete: ${err.message}`);
  }
  if (state.chatRef?.id === id) newChat();
  if (state.renameId === id) hideRename();
  await loadHistory();
  $("#searchRowBtn").focus(); // the button that was pressed is gone
}

async function deleteAllChats() {
  // A running reply would be saved again right after.
  if (state.streaming) return toast(`${REPLY_RUNS} before deleting all chats.`, true);
  if (!confirm("Delete every saved chat? This cannot be undone, and it is not a secure erase.")) {
    return;
  }
  let result;
  try {
    result = await api("/api/chats/delete-all", post({ confirm: true }));
  } catch (err) {
    return toast(`Could not delete: ${err.message}`, true);
  }
  if (state.chatRef) newChat();
  hideRename();
  await loadHistory();
  toast(result.failed
    ? `${result.deleted} chat(s) deleted, ${result.failed} file(s) could not be deleted.`
    : `${result.deleted} chat(s) deleted.`, !!result.failed);
}

function wireSavedChats() {
  const [button, panel] = CHAT_PANELS.settings;
  $(button).addEventListener("click", () => {
    if ($(panel).hidden) showChatPanel("settings");
    else closeChatPanel("settings");
  });
  $(panel).addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    closeChatPanel("settings");
  });
  $("#renameForm").addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    closeRename();
  });
  $("#chatSettingsClose").addEventListener("click", () => closeChatPanel("settings"));
  // Switching starts a new chat, so no temporary message is ever saved afterwards.
  $("#chatTemporary").addEventListener("change", () => {
    if (state.messages.length || state.chatRef) newChat();
    else paintSaveState();
  });
  $("#historySave").addEventListener("change",
    () => chooseSaveHistory($("#historySave").checked ? "on" : "off"));
  // The page's policy allows no forms: a button, and Enter in the field it belongs to.
  const act = (button, run, ...fields) => {
    $(button).addEventListener("click", run);
    for (const field of fields) {
      $(field).addEventListener("keydown", (e) => {
        if (e.key !== "Enter" || e.isComposing) return;
        e.preventDefault();
        run();
      });
    }
  };
  act("#renameSaveBtn", saveTitle, "#renameInput");
  act("#chatSettingsSave", saveChatSettings, ...CHAT_SETTINGS.map(([field]) => field));
  $("#renameCancel").addEventListener("click", closeRename);
  $("#historyDeleteAll").addEventListener("click", deleteAllChats);
  wireSearch();
}

/* ───────────── search dialog (Cmd+K) ───────────── */
// Results are drawn with DOM calls only; a title or file name is never markup.
const SEARCH_WAIT = 180;
const search = { opener: null, seq: 0, timer: 0, items: [], at: -1, open: false };

function showDialog(dialog) {
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function hideDialog(dialog) {
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
}

function searchItem(chat, index) {
  const li = textNode("li", "search-item");
  li.setAttribute("id", `searchItem${index}`);
  li.setAttribute("role", "option");
  li.setAttribute("aria-selected", "false");
  li.appendChild(textNode("span", "search-title", chat.title));
  li.appendChild(textNode("span", "search-meta", [
    new Date(chat.updated).toLocaleDateString(),
    `${chat.count} messages`,
    chat.model ? displayName(chat.model) : "",
  ].filter(Boolean).join(" · ")));
  li.addEventListener("click", () => chooseSearchItem(index));
  return li;
}

// Marks one result as the active one; the field keeps the focus.
function pointSearch(at) {
  search.at = search.items.length ? (at + search.items.length) % search.items.length : -1;
  const list = [...$("#chatSearchResults").children];
  list.forEach((li, i) => li.setAttribute("aria-selected", String(i === search.at)));
  const input = $("#chatSearchInput");
  if (search.at < 0) input.removeAttribute("aria-activedescendant");
  else {
    input.setAttribute("aria-activedescendant", list[search.at].getAttribute("id"));
    list[search.at].scrollIntoView?.({ block: "nearest" });
  }
}

async function runSearch() {
  const seq = ++search.seq;
  const query = $("#chatSearchInput").value.trim();
  const status = (text) => setText($("#chatSearchStatus"), text);
  try {
    const { chats } = await (query
      ? api("/api/chats/search", post({ query })) : api("/api/chats"));
    if (seq !== search.seq || !search.open) return;
    search.items = chats;
    $("#chatSearchResults").replaceChildren(...chats.map(searchItem));
    pointSearch(chats.length ? 0 : -1);
    status(chats.length ? `${chats.length} chat(s).`
      : query ? "No saved chat matches the search." : "No saved chats yet.");
  } catch (err) {
    if (seq === search.seq) status(`Could not read the saved chats: ${err.message}`);
  }
}

function openSearch() {
  if (search.open) return;
  search.open = true;
  search.opener = document.activeElement;
  $("#chatSearchInput").value = "";
  search.items = [];
  $("#chatSearchResults").replaceChildren();
  setText($("#chatSearchStatus"), "");
  showDialog($("#searchDialog"));
  $("#chatSearchInput").focus();
  runSearch();
}

function closeSearch() {
  if (!search.open) return;
  search.open = false;
  search.seq += 1;
  clearTimeout(search.timer);
  hideDialog($("#searchDialog"));
  // The button that opened it, or the search row if that is gone.
  const back = search.opener && search.opener !== document.body ? search.opener : $("#searchRowBtn");
  search.opener = null;
  back.focus();
}

function toggleSearch() {
  if (search.open) closeSearch();
  else openSearch();
}

function chooseSearchItem(index) {
  const chat = search.items[index];
  if (!chat) return;
  // The chat is opened from the chat screen; the focus then moves to the message box.
  search.opener = null;
  closeSearch();
  showView("chat");
  openChat(chat.id);
}

function wireSearch() {
  const dialog = $("#searchDialog");
  const input = $("#chatSearchInput");
  $("#searchRowBtn").addEventListener("click", openSearch);
  input.addEventListener("input", () => {
    clearTimeout(search.timer);
    search.timer = setTimeout(runSearch, SEARCH_WAIT);
  });
  input.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    const move = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (move) {
      e.preventDefault();
      pointSearch(search.at + move);
    } else if (e.key === "Enter") {
      e.preventDefault();
      chooseSearchItem(search.at);
    } else if (e.key === "Tab") {
      // The field is the one stop inside the dialog.
      e.preventDefault();
      input.focus();
    }
  });
  dialog.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    closeSearch();
  });
  // The browser's own Esc closes a dialog without our focus return.
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeSearch();
  });
  // A click on the dim area, which is the dialog itself, closes it.
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) closeSearch();
  });
}
