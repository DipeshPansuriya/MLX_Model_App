/* MLX Studio: the Chat screen. */
/* ───────────── chat model ───────────── */
// Chat asks the running API server, so only the models it serves can be chosen.
const CHAT_PLACEHOLDER = "Send a message…  (Enter to send, Shift+Enter for newline)";
// status: [dot, short text, longer text, placeholder, offer the API Server page]
const CHAT_STATUS = {
  ready: ["dot-ok", "Ready", "", CHAT_PLACEHOLDER, false],
  starting: ["dot-live", "Starting…",
    "The API server is starting. You can type when it is ready.",
    "Waiting for the API server…", false],
  restarting: ["dot-live", "Restarting…",
    "The API server is restarting. You can type when it is ready.",
    "Waiting for the API server…", false],
  stopped: ["dot-warn", "Server stopped",
    "Start the API server first. Chat uses the models it serves.",
    "Start the API server first…", true],
  failed: ["dot-bad", "Model not loaded",
    "The API server could not load its model. On the API Server page, press Stop, then Start Server again.",
    "Model not loaded: press Stop, then Start Server again", true],
};

function chatStatus(server) {
  if (server.starting) return server.running ? "restarting" : "starting";
  if (!server.running) return "stopped";
  if (server.load_failed) return "failed";
  return server.ready ? "ready" : "starting";
}

function renderChat(server) {
  const status = chatStatus(server);
  const served = server.running ? server.repos || [] : [];
  // The choice stays while it is still served; a server on its way does not change it.
  const chosen = served.includes(state.chatModel) ? state.chatModel : served[0] || "";
  if (status === "ready") state.chatModel = chosen;
  const select = $("#chatModelSelect");
  setHTML(select, served.length
    ? served.map((v) => `<option value="${esc(v)}">${esc(modelLabel(v))}</option>`).join("")
    : '<option value="">No model served</option>');
  select.value = chosen;
  const ready = status === "ready";
  select.disabled = !ready;
  renderModelPill(served, chosen, ready);

  const [dot, short, long, placeholder, offer] = CHAT_STATUS[status];
  setHTML($("#chatState"), `<span class="dot ${dot}"></span>${short}`);
  $("#chatState").classList.toggle("quiet", ready);
  $("#chatModelDot").className = `dot ${dot}`;
  $("#chatGate").hidden = ready;
  setText($("#chatGateText"), long);
  $("#chatGoServer").hidden = !offer;
  // Disabling keeps the typed text; the conversation is not touched.
  const input = $("#input");
  input.disabled = !ready;
  input.placeholder = placeholder;
  $("#sendBtn").disabled = !ready;
  renderChatMode(server);
  const became = ready && state.chatStatus !== "ready";
  state.chatStatus = status;
  const idle = !document.activeElement || document.activeElement === document.body;
  if (became && idle && $("#view-chat").classList.contains("active")) input.focus();

  $("#globalDot").className = `dot ${dot}`;
  setText($("#globalStatus"), ready ? served.map(displayName).join(", ")
    : server.running || server.starting ? short : "No model served");
}

/* ───────────── model pill ───────────── */
// The pill shows the choice; the menu lists what the server serves. The hidden select
// stays the one place the choice is kept, so every other part reads it as before.
function renderModelPill(served, chosen, ready) {
  const button = $("#chatModelBtn");
  const menu = $("#chatModelMenu");
  setText($("#chatModelName"), chosen ? modelLabel(chosen) : "No model served");
  button.disabled = !ready || !served.length;
  if (button.disabled) closeModelMenu();
  const key = JSON.stringify([served, chosen]);
  if (menu._key === key) return;
  menu._key = key;
  menu.replaceChildren(...served.map((repo) => {
    const item = document.createElement("li");
    item.className = "model-opt";
    item.setAttribute("role", "option");
    item.setAttribute("tabindex", "-1");
    item.setAttribute("aria-selected", String(repo === chosen));
    item.dataset.repo = repo;
    item.textContent = modelLabel(repo);
    return item;
  }));
}

function openModelMenu() {
  const menu = $("#chatModelMenu");
  if ($("#chatModelBtn").disabled || !menu.children.length) return;
  menu.hidden = false;
  $("#chatModelBtn").setAttribute("aria-expanded", "true");
  const items = [...menu.children];
  (items.find((o) => o.getAttribute("aria-selected") === "true") || items[0]).focus();
}

function closeModelMenu(focusButton = false) {
  const menu = $("#chatModelMenu");
  if (menu.hidden) return;
  menu.hidden = true;
  $("#chatModelBtn").setAttribute("aria-expanded", "false");
  if (focusButton) $("#chatModelBtn").focus();
}

function chooseChatModel(repo) {
  const select = $("#chatModelSelect");
  select.value = repo;
  select.dispatchEvent(new Event("change"));
  closeModelMenu(true);
  renderChat(state.server);
}

function wireModelPill() {
  const button = $("#chatModelBtn");
  const menu = $("#chatModelMenu");
  button.addEventListener("click", () => (menu.hidden ? openModelMenu() : closeModelMenu()));
  button.addEventListener("keydown", (event) => {
    if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    openModelMenu();
  });
  menu.addEventListener("click", (event) => {
    const repo = event.target?.dataset?.repo;
    if (repo) chooseChatModel(repo);
  });
  menu.addEventListener("keydown", (event) => {
    const items = [...menu.children];
    const at = items.indexOf(document.activeElement);
    const go = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 };
    if (event.key in go) {
      event.preventDefault();
      items[Math.max(0, Math.min(items.length - 1, go[event.key]))].focus();
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (items[at]) chooseChatModel(items[at].dataset.repo);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeModelMenu(true);
    } else if (event.key === "Tab") {
      closeModelMenu();
    }
  });
  // Leaving the pill (a click elsewhere, a Tab out) closes the menu.
  $("#chatModelPick").addEventListener("focusout", (event) => {
    if (!$("#chatModelPick").contains?.(event.relatedTarget)) closeModelMenu();
  });
}

// The mode the server reports for the chosen model; never guessed from what is saved.
function renderChatMode(server) {
  const perf = server?.performance;
  $("#chatMode").hidden = !perf;
  if (!perf) return;
  const model = server.running ? perf.models[$("#chatModelSelect").value] : null;
  const direct = !!server.engines?.find((e) => e.id === server.engine)?.direct;
  // OptiQ reports no mode back: only what is saved can be said.
  const unreported = !direct ? "not reported yet"
    : model ? `${model.saved} (saved; not reported by OptiQ)` : "not reported by OptiQ";
  setText($("#chatModeName"), server.running
    ? model?.in_force || unreported : `${perf.saved} (used at the next Start)`);
  const behind = server.settings_pending && model?.in_force && model.saved !== model.in_force;
  setText($("#chatModeNote"), [
    behind ? `${model.saved} is saved but not applied yet.` : "",
    model?.note || "",
    server.running && direct ? "In a long chat OptiQ drops older text." : "",
  ].filter(Boolean).join(" "));
}

/* ───────────── chat ───────────── */
function addMessage(role, text) {
  const wrap = $("#messages");
  const el = document.createElement("div");
  el.className = `msg msg-${role}`;
  const reply = role === "assistant";
  el.innerHTML = `
    <div class="msg-role">${reply ? "Assistant" : "You"}</div>
    ${reply ? `<details class="msg-think" hidden><summary>Thinking</summary>
      <div class="msg-think-text"></div></details>
    <div class="msg-wait" hidden></div>` : ""}
    <div class="msg-body"></div>
    ${reply ? '<div class="msg-note" hidden></div>' : ""}`;
  el.querySelector(".msg-body").textContent = text;
  el._raw = text;
  if (reply) {
    for (const part of [".msg-think", ".msg-wait", ".msg-note"]) {
      el.querySelector(part).hidden = true;
    }
  }
  messageActions(el, reply);
  wrap.appendChild(el);
  scrollChat();
  return el;
}

function actionButton(text, label, onClick, extra = "") {
  const button = document.createElement("button");
  button.className = `btn btn-mini btn-ghost${extra}`;
  button.textContent = text;
  button.setAttribute("type", "button");
  button.setAttribute("aria-label", label);
  button.addEventListener("click", onClick);
  return button;
}

// Under each turn; `_raw` is the text as it was written, before it was formatted.
function messageActions(el, reply) {
  const bar = document.createElement("div");
  bar.className = "msg-actions";
  bar.appendChild(actionButton("Copy", "Copy message", async () => {
    const done = await copyText(el._raw);
    toast(done ? "Message copied" : "Could not copy the message", !done);
  }));
  if (!reply) {
    bar.appendChild(actionButton("Use again", "Use this message again",
      () => reuseMessage(el._raw)));
    el._edit = actionButton("Edit", "Edit message", () => startEdit(el), " msg-turn");
    bar.appendChild(el._edit);
  } else {
    el._regen = actionButton("Regenerate", "Make this reply again", () => regenerate(el),
      " msg-turn");
    el._regen.hidden = true;
    bar.appendChild(el._regen);
  }
  bar.appendChild(actionButton("Delete", "Delete this question and reply",
    () => deleteTurn(el), " msg-turn"));
  el.appendChild(bar);
}

/* ───────────── change an answered turn ───────────── */
// A turn is "live" once its reply is in state.messages: only then can it be edited, made
// again or deleted. `_turn` is that very message object, so its place is found by identity.
function bindTurn(el, turn, names = []) {
  el._turn = turn;
  el._names = names;
  el.classList.add("msg-live");
}

// Only the last reply can be made again.
function refreshRegenerate() {
  const last = state.messages[state.messages.length - 1];
  for (const el of $("#messages").children) {
    if (el._regen) el._regen.hidden = !(el._turn && el._turn === last);
  }
}

// The question and reply that message `index` belongs to: the same rule as chat_store.py.
function exchangeOf(messages, index) {
  let start = index;
  if (messages[index].role === "assistant" && index && messages[index - 1].role === "user") {
    start = index - 1;
  }
  let end = start + 1;
  if (messages[start].role === "user" && messages[end]?.role === "assistant") end += 1;
  return [start, end];
}

function turnBusy(needServer) {
  if (state.streaming || state.chatBusy) {
    toast(`${REPLY_RUNS} before changing a message.`, true);
    return true;
  }
  if (needServer && state.chatStatus !== "ready") {
    toast("Start the API server first", true);
    return true;
  }
  return false;
}

// Takes the exchange of `turn` out of the chat, and everything after it unless `only`.
// The saved copy goes first, so a refusal leaves the page as it was. Gives the removed
// messages, or null.
async function rewind(turn, only = false) {
  const at = state.messages.indexOf(turn);
  if (at < 0) {
    toast("This message can no longer be changed.", true);
    return null;
  }
  const ref = state.chatRef;
  if (ref) {
    if (state.unsaved) {
      toast("This chat has turns that are not saved yet. Send a new message first.", true);
      return null;
    }
    state.chatBusy = true;
    try {
      const chat = await api(`/api/chats/${only ? "remove" : "cut"}`, post({
        id: ref.id, updated: ref.updated, index: at, count: state.messages.length,
      }));
      if (state.chatRef !== ref) return null;
      state.chatRef = { id: chat.id, updated: chat.updated };
    } catch (err) {
      toast(`Could not change the chat: ${err.message}`, true);
      return null;
    } finally {
      state.chatBusy = false;
    }
  }
  const [start, end] = exchangeOf(state.messages, at);
  const gone = state.messages.splice(start, only ? end - start : state.messages.length - start);
  const shown = [...$("#messages").children];
  const first = shown.findIndex((el) => gone.includes(el._turn));
  for (const [place, el] of shown.entries()) {
    if (only ? gone.includes(el._turn) : place >= first) el.remove();
  }
  $("#chatEmpty").hidden = $("#messages").children.length > 0;
  refreshRegenerate();
  if (ref) loadHistory();
  return gone;
}

async function regenerate(el) {
  if (turnBusy(true)) return;
  const at = state.messages.indexOf(el._turn);
  const asked = state.messages[at - 1];
  if (at < 1 || at !== state.messages.length - 1 || asked.role !== "user") {
    return toast("Only the last reply can be made again.", true);
  }
  const userEl = [...$("#messages").children].find((m) => m._turn === asked);
  if (!(await rewind(asked))) return;
  await sendMessage({ text: asked.content, attachment: asked.attachment,
    names: userEl?._names || [] });
}

async function deleteTurn(el) {
  if (turnBusy(false)) return;
  if (!confirm("Delete this question and its reply? This cannot be undone.")) return;
  if (!(await rewind(el._turn, true))) return;
  (!$("#input").disabled ? $("#input") : $("#searchRowBtn")).focus();
}

// The question turns into a small editor; sending it again replaces the reply that followed.
function startEdit(el) {
  if (turnBusy(true) || el._editing || !el._turn) return;
  el._editing = true;
  el.classList.add("msg-editing");
  const body = el.querySelector(".msg-body");
  const bar = el.querySelector(".msg-actions");
  const box = document.createElement("div");
  box.className = "msg-edit";
  const area = document.createElement("textarea");
  area.className = "input msg-edit-input";
  area.setAttribute("rows", "3");
  area.setAttribute("aria-label", "Edit message");
  area.value = el._raw;
  const buttons = document.createElement("div");
  buttons.className = "card-actions";
  const stop = () => {
    el._editing = false;
    el.classList.remove("msg-editing");
    box.remove();
    body.hidden = false;
    bar.hidden = false;
  };
  const submit = async () => {
    const text = area.value.trim();
    if (!text) return toast("The message is empty.", true);
    if (turnBusy(true)) return;
    const turn = el._turn;
    const names = el._names || [];
    if (!(await rewind(turn))) return;
    await sendMessage({ text, attachment: turn.attachment, names });
  };
  const send = actionButton("Send again", "Send the edited message", submit);
  send.className = "btn btn-mini btn-primary";
  const cancel = actionButton("Cancel", "Cancel editing", () => {
    stop();
    el._edit.focus();
  });
  area.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      stop();
      el._edit.focus();
    } else if (event.key === "Enter" && (event.metaKey || event.ctrlKey) && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });
  buttons.appendChild(send);
  buttons.appendChild(cancel);
  box.appendChild(area);
  box.appendChild(buttons);
  body.hidden = true;
  bar.hidden = true;
  el.appendChild(box);
  area.focus();
}

// Into the composer, after anything already typed there; nothing is sent.
function reuseMessage(text) {
  const input = $("#input");
  if (input.disabled) return toast("Start the API server first", true);
  input.value = input.value ? `${input.value}\n${text}` : text;
  input.dispatchEvent(new Event("input"));
  input.focus();
}

function wireChatScreen() {
  const panel = $("#projectPanel");
  const plus = $("#chatPlusBtn");
  const paint = () => plus.setAttribute("aria-expanded", String(!!panel.open));
  plus.addEventListener("click", () => {
    panel.open = !panel.open;
    paint();
    if (panel.open) panel.querySelector("summary").focus();
  });
  panel.addEventListener("toggle", paint);
}

function scrollChat() {
  const s = $("#chatScroll");
  s.scrollTop = s.scrollHeight;
}

// A reply's thinking and answer. The server sends thinking apart (mlx_lm calls it
// "reasoning"); some chat templates leave it in the text between <think> tags.
function splitReply(reasoning, content) {
  const text = content.trimStart();
  if (text.startsWith("<think>")) {
    const end = text.indexOf("</think>");
    return {
      thinking: reasoning + text.slice(7, end === -1 ? undefined : end),
      answer: end === -1 ? "" : text.slice(end + 8).trimStart(),
    };
  }
  // The first tokens may be the start of the tag.
  if ("<think>".startsWith(text)) return { thinking: reasoning, answer: "" };
  return { thinking: reasoning, answer: reasoning ? text : content };
}

function paintReply(el, { thinking, answer }) {
  el.querySelector(".msg-think").hidden = !thinking.trim();
  setText(el.querySelector(".msg-think-text"), thinking.trim());
  el._raw = answer;
  renderMarkdown(el.querySelector(".msg-body"), answer);
}

// Drawn during a reply at most this often. Tokens arrive several times a frame on
// a fast local model, and each draw re-parses the markdown of the whole reply.
const STREAM_PAINT_MS = 50;

// The reply as it arrives: the last draw is kept, so the end of the stream shows
// everything. Painted in step with the events, not from a later callback.
function paintStream(el, parts, last = false) {
  el._parts = parts;
  const now = Date.now();
  // `_paintedAt` unset is the first token of the reply: always drawn.
  if (!last && el._paintedAt !== undefined && now - el._paintedAt < STREAM_PAINT_MS) return;
  el._paintedAt = now;
  paintReply(el, parts);
}

// Whatever arrived after the last draw of the stream. Nothing once the reply has
// been settled: that text is the turn as it was saved, and must not be undone by
// the last token that reached the screen.
function paintStreamEnd(el) {
  if (el._parts) paintReply(el, el._parts);
  el._parts = null;
}

function replyNote(el, text) {
  const note = el.querySelector(".msg-note");
  note.hidden = !text;
  setText(note, text);
}

// Calls onEvent(name, data) for every event of the app's reply stream.
async function readEvents(res, onEvent) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      const evLine = frame.split("\n").find((l) => l.startsWith("event: "));
      const dataLine = frame.split("\n").find((l) => l.startsWith("data: "));
      if (!evLine || !dataLine) continue;
      onEvent(evLine.slice(7).trim(), JSON.parse(dataLine.slice(6)));
    }
  }
}

// The small line under a reply. A figure that is not known is left out.
function statsLine(data) {
  const s = data.stats || {};
  const known = (value, words) => (value === null || value === undefined ? "" : words);
  return [
    known(s.reply_tokens, `${s.reply_tokens} tokens`),
    known(s.first_s, `First answer after ${s.first_s} s`),
    known(s.tps, `Writing ${s.tps} tokens/s`),
    known(s.prompt_tokens, `Prompt ${s.prompt_tokens} tokens`),
    known(s.mode, `${s.mode} mode`),
    data.stopped ? "stopped" : "",
    data.truncated ? "length limit reached" : "",
  ].filter(Boolean).join(" · ");
}

// A message's file text goes out again with the later messages of its chat.
function addFiles(el, names) {
  if (!names.length) return;
  addMeta(el, `Attached files: ${names.join(", ")}. Their text is sent again with ` +
    "your next messages in this chat.");
}

function addMeta(el, text) {
  if (!text) return;
  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.textContent = text;
  el.appendChild(meta);
}

// `given` sends a question again (edit, regenerate): {text, attachment, names}.
async function sendMessage(given) {
  // A button or key handler passes its event: only a {text} object is a question to resend.
  const over = typeof given?.text === "string" ? given : undefined;
  const input = $("#input");
  const text = over ? over.text : input.value.trim();
  if (!text || state.streaming || state.chatBusy || state.chatStatus !== "ready") return;
  const repo = $("#chatModelSelect").value;
  const extras = chatExtras();
  if (extras.invalid) {
    showChatPanel("settings");
    extras.invalid.focus();
    return;
  }
  // Absent for a temporary chat: nothing of it is saved.
  const save = $("#chatTemporary").checked ? undefined
    : state.chatRef ? { ...state.chatRef } : { id: null };
  state.screenKey = state.screenKey ||
    `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;

  if (!over) {
    input.value = "";
    input.style.height = "auto";
  }
  $("#chatEmpty").hidden = true;

  const history = state.messages; // New chat replaces it while a reply is running
  const turn = { role: "user", content: text };
  // typeof: this file also runs alone, without the project panel's script.
  const attachment = over ? over.attachment
    : typeof ProjectsUI === "object" && ProjectsUI.take();
  if (attachment) turn.attachment = attachment;
  state.messages.push(turn);
  const userEl = addMessage("user", text);
  const names = over ? over.names || [] : attachment ? ProjectsUI.names() : [];
  let replied = false;
  setText($("#chatAnnounce"), "Assistant is replying");

  const assistantEl = addMessage("assistant", "");
  const body = assistantEl.querySelector(".msg-body");
  const wait = assistantEl.querySelector(".msg-wait");
  body.classList.add("cursor");

  state.streaming = true;
  $("#sendBtn").hidden = true;
  $("#stopBtn").hidden = false;

  let reasoning = "";
  let content = "";
  let ended = false;
  let stopped = false;
  let unanswered = false;
  // Shows what arrived. Once the reply is over nothing may stay folded away
  // without an answer under it: then the thinking is the reply.
  const settle = () => {
    const parts = splitReply(reasoning, content);
    let alone = "";
    if (!parts.answer) {
      alone = parts.thinking.trim();
      parts.answer = alone || content;
      parts.thinking = "";
    }
    paintReply(assistantEl, parts);
    assistantEl._parts = null;
    return { answer: parts.answer, alone: !!alone };
  };
  const fail = (message) => {
    ended = true;
    assistantEl.classList.add("msg-error");
    if (reasoning || content) {
      settle();
      replyNote(assistantEl, message);
    } else {
      body.textContent = message;
    }
    toast(message, true);
  };

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: apiHeaders(),
      body: JSON.stringify({
        repo, messages: state.messages, system: extras.system, settings: extras.settings, save,
        screen: state.screenKey,
      }),
    });
    if (!res.ok) {
      // Refused before anything was asked: give the typed text back.
      if (!input.value) input.value = text;
      const err = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error || "chat failed");
    }

    await readEvents(res, (ev, data) => {
      if (ev === "status") {
        // Once the reply has begun, a pause needs no words.
        if (reasoning || content) return;
        wait.hidden = false;
        setText(wait, data.state === "prompt"
          ? `Reading the prompt… ${data.done} of ${data.total} tokens`
          : "Waiting for the API server… It may be answering another client or loading the model.");
        return;
      }
      wait.hidden = true;
      if (ev === "token" || ev === "reasoning") {
        if (ev === "token") content += data;
        else reasoning += data;
        paintStream(assistantEl, splitReply(reasoning, content));
        scrollChat();
      } else if (ev === "done") {
        ended = true;
        stopped = !!data.stopped;
        const { answer, alone } = settle();
        const notes = [];
        if (alone) notes.push("No answer came after the thinking, so it is shown here.");
        if (!answer) notes.push(stopped ? "Stopped before any reply." : "The reply was empty.");
        replyNote(assistantEl, notes.join(" "));
        addMeta(assistantEl, statsLine(data));
        // Only for the chat still on screen: New chat may have replaced it.
        if (state.messages === history) {
          // A warning stays until a later save succeeds.
          if (data.chat) {
            state.chatRef = { id: data.chat.id, updated: data.chat.updated };
            state.unsaved = false;
            setText($("#chatSaveError"), "");
          } else {
            if (save && answer && !alone) state.unsaved = true;
            if (data.save_error) setText($("#chatSaveError"), data.save_error);
          }
        }
        if (data.chat) loadHistory();
        // A turn with no answer is dropped below, like a failed one: an empty reply,
        // or thinking alone, which the model must not take for what it answered.
        unanswered = alone;
        if (answer && !alone) {
          if (state.messages === history) {
            const reply = { role: "assistant", content: answer };
            history.push(reply);
            bindTurn(userEl, turn, names);
            bindTurn(assistantEl, reply);
            refreshRegenerate();
          }
          replied = true;
          addFiles(userEl, names);
        }
      } else if (ev === "error") {
        fail(data);
      }
    });
    if (!ended) fail("The reply was cut off.");
  } catch (err) {
    fail(err.message);
  } finally {
    paintStreamEnd(assistantEl);
    // A turn without a reply would break role alternation on every later send.
    const at = state.messages.indexOf(turn);
    if (!replied && at !== -1) state.messages.splice(at, 1);
    // Refused, unreachable or unanswered: the files wait for the next try.
    if (!replied && !over && typeof ProjectsUI === "object") ProjectsUI.restore();
    wait.hidden = true;
    body.classList.remove("cursor");
    setText($("#chatAnnounce"),
      stopped ? "Reply stopped" : replied ? "Reply complete"
        : unanswered ? "Reply ended without an answer" : "Reply failed");
    state.streaming = false;
    const held = document.activeElement === $("#stopBtn");
    $("#sendBtn").hidden = false;
    $("#stopBtn").hidden = true;
    if (held) $("#input").focus();
    paintSaveState();
    refreshState();
  }
}

