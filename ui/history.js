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

// Our own small icons, drawn with DOM calls: one path in a 20 by 20 box.
function icon(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ico");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("aria-hidden", "true");
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  line.setAttribute("d", path);
  svg.appendChild(line);
  return svg;
}

/* ───────────── row menu: pin, move to a folder ───────────── */
const rowMenu = { el: null, button: null };

function closeRowMenu(focusButton = false) {
  const { el, button } = rowMenu;
  if (!el) return;
  rowMenu.el = null;
  rowMenu.button = null;
  el.remove();
  button.setAttribute("aria-expanded", "false");
  if (focusButton) button.focus();
}

// [words, what it does] for one chat.
function menuChoices(chat) {
  const choices = [[chat.pinned ? "Unpin chat" : "Pin chat",
    () => changeChat(chat, "pin", { pinned: !chat.pinned }, "Could not pin")]];
  for (const folder of state.folders) {
    if (folder.id === chat.folder_id) continue;
    choices.push([`Move to ${folder.name}`,
      () => changeChat(chat, "move", { folder_id: folder.id }, "Could not move")]);
  }
  if (state.folders.some((folder) => folder.id === chat.folder_id)) {
    choices.push(["Remove from folder",
      () => changeChat(chat, "move", { folder_id: null }, "Could not move")]);
  }
  return choices;
}

async function changeChat(chat, route, body, failure) {
  try {
    await api(`/api/chats/${route}`, post({ id: chat.id, ...body }));
  } catch (err) {
    return historyStatus(`${failure}: ${err.message}`);
  }
  await loadHistory();
  (state.historyMore.get(chat.id) || $("#searchRowBtn")).focus();
}

function openRowMenu(chat, button, row) {
  const again = rowMenu.button === button;
  closeRowMenu();
  if (again) return;
  const menu = textNode("div", "row-menu");
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", `Actions for ${chat.title}`);
  for (const [words, run] of menuChoices(chat)) {
    const item = rowButton("row-menu-item", words, words, () => {
      closeRowMenu();
      run();
    });
    item.setAttribute("role", "menuitem");
    item.setAttribute("tabindex", "-1");
    menu.appendChild(item);
  }
  menu.addEventListener("keydown", (event) => {
    const items = [...menu.children];
    const at = items.indexOf(document.activeElement);
    const go = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 };
    if (event.key in go) {
      event.preventDefault();
      items[Math.max(0, Math.min(items.length - 1, go[event.key]))].focus();
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeRowMenu(true);
    } else if (event.key === "Tab") {
      closeRowMenu();
    }
  });
  // Leaving the menu closes it; the button itself toggles it.
  menu.addEventListener("focusout", (event) => {
    if (event.relatedTarget === button || menu.contains?.(event.relatedTarget)) return;
    closeRowMenu();
  });
  row.appendChild(menu);
  rowMenu.el = menu;
  rowMenu.button = button;
  button.setAttribute("aria-expanded", "true");
  menu.scrollIntoView?.({ block: "nearest" }); // a row at the foot of the list
  menu.children[0].focus();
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
  const more = rowButton("btn btn-mini row-more", "", `More for chat: ${chat.title}`,
    () => openRowMenu(chat, more, row));
  more.appendChild(icon("M5 10h.01M10 10h.01M15 10h.01"));
  more.setAttribute("aria-haspopup", "menu");
  more.setAttribute("aria-expanded", "false");
  state.historyMore.set(chat.id, more);
  const row = rowOf(open, meta, rename, remove, more);
  return row;
}

/* ───────────── folders in the sidebar ───────────── */
function folderGroup(folder, chats) {
  const group = textNode("li", "folder-group");
  const shut = state.closedFolders.has(folder.id);
  const toggle = textNode("button", "history-open folder-toggle");
  toggle.setAttribute("type", "button");
  toggle.setAttribute("aria-expanded", String(!shut));
  toggle.setAttribute("aria-label", `Folder: ${folder.name}`);
  toggle.appendChild(icon("M7 5l5 5-5 5"));
  toggle.appendChild(textNode("span", "folder-name", folder.name));
  const list = textNode("ul", "history-list folder-chats");
  list.setAttribute("aria-label", `Chats in ${folder.name}`);
  list.hidden = shut;
  list.replaceChildren(...chats.map(historyRow));
  toggle.addEventListener("click", () => {
    const open = list.hidden;
    if (open) state.closedFolders.delete(folder.id);
    else state.closedFolders.add(folder.id);
    list.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
  });
  const count = textNode("span", "history-meta",
    `${chats.length} chat${chats.length === 1 ? "" : "s"}`);
  const rename = rowButton("btn btn-mini", "Rename", `Rename folder: ${folder.name}`,
    () => openNameForm("folder", folder.id, folder.name));
  const remove = rowButton("btn btn-mini btn-danger", "Delete", `Delete folder: ${folder.name}`,
    () => deleteFolder(folder));
  state.historyRows.set(folder.id, rename);
  const head = textNode("div", "history-row folder-head");
  for (const part of [toggle, count, rename, remove]) head.appendChild(part);
  group.appendChild(head);
  group.appendChild(list);
  return group;
}

async function deleteFolder(folder) {
  if (!confirm(`Delete the folder "${folder.name}"? Its chats are kept and move to Chats.`)) {
    return;
  }
  try {
    await api("/api/chats/folder-delete", post({ id: folder.id, confirm: true }));
  } catch (err) {
    return historyStatus(`Could not delete the folder: ${err.message}`);
  }
  if (state.renameId === folder.id) hideRename();
  await loadHistory();
  $("#newFolderBtn").focus(); // the button that was pressed is gone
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
    const { chats, broken, folders = [], folders_damaged: damaged = false } =
      await api("/api/chats");
    if (seq !== state.historySeq) return;
    closeRowMenu();
    state.historyRows = new Map();
    state.historyMore = new Map();
    state.folders = folders;
    // Pinned chats on top; then the folders with their chats; then the rest. A chat whose
    // folder is gone is shown with the rest.
    const known = new Set(folders.map((folder) => folder.id));
    const pinned = chats.filter((chat) => chat.pinned);
    const rest = chats.filter((chat) => !chat.pinned);
    $("#pinnedHead").hidden = !pinned.length;
    $("#historyPinned").replaceChildren(...pinned.map(historyRow));
    $("#historyFolders").replaceChildren(...folders.map((folder) =>
      folderGroup(folder, rest.filter((chat) => chat.folder_id === folder.id))));
    $("#historyList").replaceChildren(
      ...rest.filter((chat) => !known.has(chat.folder_id)).map(historyRow));
    $("#historyBroken").replaceChildren(...broken.map(brokenRow));
    historyStatus([
      chats.length ? "" : "No saved chats yet.",
      broken.length ? `${broken.length} file(s) cannot be read.` : "",
      damaged ? "The folders file cannot be read, so no folders are shown." : "",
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
  for (const [index, message] of chat.messages.entries()) {
    const reply = message.role === "assistant";
    const el = addMessage(message.role, reply ? "" : message.content);
    const names = (message.files || []).map((file) => file.path);
    addFiles(el, names);
    bindTurn(el, state.messages[index], names);
    if (!reply) continue;
    paintReply(el, { thinking: message.thinking || "", answer: message.content });
    addMeta(el, statsLine(message));
  }
  refreshRegenerate();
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

// The one small form of the sidebar: a chat title, a new folder, or a folder name.
// kind: [label, button, longest name]
const NAME_FORMS = {
  chat: ["New title", "Save title", 120],
  folder: ["Folder name", "Save folder", 60],
  "new-folder": ["Folder name", "Save folder", 60],
};

function openNameForm(kind, id, value) {
  const [label, save, longest] = NAME_FORMS[kind];
  state.nameKind = kind;
  state.renameId = id;
  setText($("#renameLabel"), label);
  setText($("#renameSaveBtn"), save);
  $("#renameInput").setAttribute("maxlength", String(longest));
  $("#renameInput").value = value;
  setText($("#renameError"), "");
  $("#renameForm").hidden = false;
  $("#renameInput").focus();
}

const openRename = (chat) => openNameForm("chat", chat.id, chat.title);

function hideRename() {
  state.renameId = "";
  state.nameKind = "";
  $("#renameForm").hidden = true;
}

function closeRename() {
  const { renameId: id, nameKind: kind } = state;
  hideRename();
  (state.historyRows.get(id)
    || (kind === "new-folder" ? $("#newFolderBtn") : $("#searchRowBtn"))).focus();
}

async function saveTitle() {
  const id = state.renameId;
  const kind = state.nameKind || (id ? "chat" : "");
  if (!kind) return;
  const text = $("#renameInput").value;
  setText($("#renameError"), "");
  try {
    if (kind === "chat") await api("/api/chats/rename", post({ id, title: text }));
    else if (kind === "folder") await api("/api/chats/folder-rename", post({ id, name: text }));
    else await api("/api/chats/folder-create", post({ name: text }));
  } catch (err) {
    return setText($("#renameError"), err.message);
  }
  await loadHistory();
  if (state.renameId === id && (state.nameKind || kind) === kind) closeRename();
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
  $("#newFolderBtn").addEventListener("click", () => openNameForm("new-folder", "", ""));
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
