---
type: Design
title: "Design — MLX Studio interface"
status: "2.0.14 source (unreleased): redesigned shell and screens in sections 3 to 7 and 12; text marked 2.0.0 or 2.0.13 describes older builds; not seen by a person in a real app window (UNVERIFIED)"
date: 2026-12-10
author: "Dipesh Pansuriya"
project: mlx-studio
version: "2.0.0"
related:
  - PRD.md
  - ARCHITECTURE.md
  - ../screenshots/
---

# Design — MLX Studio interface

> **2.0.13 supersedes parts of this file.** `mlx_guard.py` and the 80%
> memory rule are removed: MLX is `mlx_lm`'s own server with one model, no memory or
> prompt limit and no request checks beyond `--allowed-origins`. Text, figures and
> diagrams about the guard, memory limits or two models apply to 2.0.12 and earlier.
> [What is no longer protected](../README.md#protections-removed-in-2013).
>
> In this file **unreleased** means not in 2.0.9: those changes shipped in 2.0.10 to 2.0.13 (latest release, 2026-11-28).

> **2.0.14 source (unreleased) redesigned the window.** Sections 3, 4, 7.9 to 7.14, 9, 10
> and 12 describe the new layout and tokens. The 2.0.13 screen texts in 7.1 to 7.8 keep
> their behaviour but sit in the new places: Setup is now Settings > General, Download is
> Models > Models, History is the chat sidebar. The old dark-only palette, the 68 px
> collapsed sidebar and the top bar controls no longer exist.

## 1. What this document is for

It records the interface as shipped: the layout model, the design tokens, the
state vocabulary, and the rules that keep the six screens consistent. It exists so
a change can be judged against intent rather than taste, and so the visual language
survives a rewrite of the front-end.

The aim: quiet, keyboard-first, with the model's state always visible and never more
than one click from chat. Since 2.0.14 it has a light and a dark grey theme with a soft
green tint.

## 2. Principles

| # | Principle | Consequence in the UI |
|---|---|---|
| 1 | **State is always visible** | The sidebar foot and the Server button on the rail show server state on every screen |
| 2 | **One primary action per screen** | Exactly one accent-filled button; everything else is neutral |
| 3 | **Chat is the centre** | Workspace (chat) is the first rail button; chats are one click away in the sidebar |
| 4 | **Never lie about progress** | Three distinct states — not loaded, loading, loaded — never a spinner in place of truth |
| 5 | **Density over decoration** | 13–14 px body text, hairline borders; a shadow only on menus and dialogs |
| 6 | **Destructive actions are quiet and red** | Delete is outlined red, right-aligned, and confirms |
| 7 | **The keyboard is enough** | Enter sends, Shift+Enter newlines, `Cmd+N`, `Cmd+B`, `Cmd+K`, `Cmd+,`; hash routing gives Back/Forward |

## 3. Layout model

```
┌────┬──────────────┬───────────────────────────────────────────────────┐
│Rail│  Sidebar     │  Title (18 px) and page controls                  │
│52px│  232 px      ├───────────────────────────────────────────────────┤
│    │  section     │                                                   │
│ W  │  pages       │  Scroll region                                    │
│ S  │              │  (chat column 768 px | cards | table | pages)     │
│ M  │  ─────────   │                                                   │
│ ⚙  │  brand       ├───────────────────────────────────────────────────┤
│ ?  │  hardware    │  Composer card (chat only)                        │
└────┴──────────────┴───────────────────────────────────────────────────┘
```

| Region | Size | Behaviour |
|---|---|---|
| Rail | 52 px | Sidebar toggle, **New chat**, then Workspace, Server, Models, Settings (with an update badge) and Help. The Server button carries a state dot |
| Sidebar | 232 px floating panel; drag its edge from 200 to 360 px, double-click resets; hidden with `Cmd+B` | Shows the pages of the section chosen on the rail. Foot: app name and version, hardware, server status |
| Title | 18 px | Page name; the top bar holds no action buttons |
| Scroll region | Flex | The only scrolling area per page |
| Chat column | 768 px at most, centred | Messages, mode and gate notes, and the composer share the width |
| Composer | Card with 24 px radius | Auto-growing text area, round send and stop buttons |

Sidebar sections:

| Section | Pages |
|---|---|
| Workspace | New chat, Search (`Cmd+K`), Pinned, Folders, Chats |
| Server | Overview, Activity, Configuration |
| Models | Downloads; Discover: Models, Engines; Installed, Load Test |
| Settings | General, Files, Appearance, Shortcuts, This Mac; Workspace: Assistants |
| Help | Guide |

Below 900 px the sidebar is at most 200 px wide; its names stay. Each view is
`display: none` until active, so exactly one scroll container per page.

## 4. Design tokens

Defined once in `:root` (`ui/style.css:6`) and referenced everywhere.

### 4.1 Colour

Defined in `ui/style.css`. The dark values apply by default; the light values apply
when macOS is light (System) or when Light is chosen in Settings > Appearance.

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#121212` | `#f9f9f9` | Page |
| `--rail-bg` | `#1b1b1b` | `#ffffff` | Rail |
| `--panel` | `#171717` | `#ffffff` | Cards, panels, inputs |
| `--panel-2` | `#333333` | `#f3f3f3` | Hover, active row |
| `--tint` | `#16241f` | `#ecf3f0` | Soft green tint behind notes and banners |
| `--text` | `#fafafa` | `#0a0a0a` | Primary text |
| `--text-2` | `#b7b7b7` | `#626262` | Secondary text |
| `--accent`, `--button` | `#e5e5e5` | `#171717` | Primary action |
| `--green` | `#37d399` | `#086743` | Ready, success |
| `--amber` | `#f0a23c` | `#7d4a00` | Attention |
| `--red` | `#ff6467` | `#dc000a` | Failure, destructive |

Semantics are fixed: **green means ready or current, amber means attention
without failure, red means a failed operation.** Colour is never the only signal:
every status carries a word. The primary button is neutral grey, not blue.

### 4.2 Type

| Role | Family | Size | Weight |
|---|---|---|---|
| Body | `-apple-system`, SF Pro Text | 14 px | 400 |
| Chat body | same | 12 px | 400, 1.62 line-height |
| Title | same | 18 px | 650 |
| Section head | same | 12 px, uppercase, 0.08em | 750 |
| Label | same | 10–11 px, uppercase | 700 |
| Mono | SF Mono, Menlo | 11–12.5 px | 400 |
| Brand | same | 14.5 px | 650 |

### 4.3 Space and shape

| Token | Value |
|---|---|
| Cards, panels, tiles, tables, code blocks | 12 px radius |
| Composer card | 24 px radius |
| Buttons, inputs | 6 to 8 px radius (`--radius-sm`, `--radius-md`) |
| `--shadow` | `0 8px 30px` with 40% black (dark) or 14% (light); menus and dialogs |
| Card padding | 16 px |
| Font size | Small, Default, Large, Larger (Settings > Appearance) |

All tiles share one rule (`.tile`): label, monospace value, note.

## 5. Components

| Component | Class | States |
|---|---|---|
| Button | `.btn` | default, hover, active (1 px press), disabled (45% opacity) |
| Primary button | `.btn-primary` | accent fill; disabled desaturates to `#a7c8ea` |
| Danger button | `.btn-danger` | outlined red; hover tints background |
| Mini button | `.btn-mini` | 11.5 px, used inside cards |
| Select / input | `.select`, `.input` | focus ring `0 0 0 3px rgba(79,140,255,.16)` |
| Card | `.card` | static; form cards on Configuration use `.set-card` rows |
| Panel | `.panel` | static container with uppercase head |
| Pill | `.pill` | `.ok`, `.warn`, `.bad`, or neutral |
| Dot | `.dot` | `.dot-ok`, `.dot-warn`, `.dot-bad`, `.dot-live` (pulse) |
| Table | `.table`, `.mtable` | hover row tint; status cells coloured; model table heads sort |
| Tile | `.tile` | label, monospace value, note |
| Chip | `.chip` | filter toggle, `aria-pressed` |
| Model pill | `#chatModelBtn` | dot, name, chevron; menu of served models |
| Search dialog | `#searchDialog` | arrows, Enter, Esc, focus trap, focus returns |
| Console | `.console` | monospace, max-height 340 px |
| Empty state | `.empty` | mark tile, heading, one-line hint |
| Toast | `#toast` | bottom centre, 3.2 s, `.bad` variant. Unreleased: a refused or failed Load request uses the panel below instead |
| Load-failure panel (unreleased) | `#loadProblemBox` | bottom right, red border, `role="alert"`; stays until **Dismiss** or the next load |

## 6. State vocabulary

This is the contract between backend and interface. Every surface derives from
`/api/state`.

### 6.1 Model

2.0.13 source (unreleased). In 2.0.14 the pages sit under the rail sections (section 3); the app opens on **Server > Overview**.

Chat and the sidebar follow the API server.

| Server | Sidebar pill | Chat status | Chat notice | Input |
|---|---|---|---|---|
| stopped | `No model served`, amber | `Server stopped` | **Start the API server first.** + **Go to API Server** | off |
| starting | `Starting…`, blue | `Starting…` | wait text | off |
| restarting | `Restarting…`, blue | `Restarting…` | wait text | off |
| load failed | `Model not loaded`, red | `Model not loaded` | + **Go to API Server** | off |
| ready | served names, green | `Ready` | none | on |

A served model's card carries a green `served` tag.

### 6.2 Server

| Backend | Server pill | Nav dot | Buttons |
|---|---|---|---|
| `server.running = false` | `● Stopped`, amber | dim | **Start** |
| `server.running = true` | `● Running — <name>`, green | green | **Stop** |

### 6.3 Versions

| Condition | Pill |
|---|---|
| Installed, latest equal | `up to date`, green |
| Installed, latest newer | `update → x.y.z`, amber |
| Not importable | `missing`, red |
| No channel configured | `local build`, neutral |

## 7. Screen specifications

### 7.1 Chat

- 2.0.14: the model pill (7.9) replaces the select; New chat is on the rail.
- 2.0.13: `Model` label, native select of the served models (max 380 px), status,
  **＋ New chat** on the right. Reasoning shows in a collapsed **Thinking** block.
  A reply with no answer after its thinking shows that text as the reply.
- Transcript: max 860 px centred column; user messages use `--panel-2` and an
  accent role label; assistant messages use `--panel`.
- Streaming: the live message body carries `.cursor`, a blinking block.
- Metrics: a `.msg-meta` line per completed turn — `N tokens · X tok/s`, plus `stopped` or `length limit reached`.
- Composer: auto-growing textarea, **Send** accent, **Stop** appears only while
  generating and Send hides.
- Empty state: mark tile, "Start a conversation", one sentence of instruction.

### 7.2 Models

- Header: title plus `N model(s)` summary on the right.
- Card: short name, full repo id, size, then **Reveal**, **Delete**.
- A served card carries a green `served` tag.
- Empty state points at Download.

### 7.3 Download

- Topbar: search input, **Search**, **Show all**.
- One card layout for recommended and search models; unknown fields are labelled,
  never filled in.
- Active Downloads starts collapsed; its header shows count and progress.
- The toggle's name is fixed (**Active downloads**); `aria-expanded` gives its state.
- A busy **Download** button uses `aria-disabled`, so it keeps keyboard focus.

### 7.4 API Server

- Topbar: title and state pill only.
- Endpoint panel: monospace URL, **Copy**, one-line hint, `curl` example.
- Output panel: live subprocess stdout, auto-scrolled only when already at bottom.
- Unreleased (2.0.12 source): one card, top to bottom.

  | Part | Design |
  |---|---|
  | **Models (max 2)** | A list: short name (full id in the tooltip), **about NK context** when known (K = tokens ÷ 1024), and **×** labelled **Remove <model id>**. Empty: **No model chosen.** |
  | **+ Add model** | Opens the searchable picker, which offers only models not on the list. Off with a reason: **Two models is the maximum. Remove one to add another.**, **No other installed model to add.** or **No models installed. Get one on the Download page.** |
  | Memory | **Memory: X / Y GB**: need out of allowed, or measured use out of the server's budget for the unchanged running server. Hidden while a pair is refused: the refusal gives its own figures |
  | Reason line | One line, amber: **Starting the server…**, the last start error, **Add a model to start the server.** / **Add a model, or press Stop.**, **No memory estimate: …**, the refusal, **Shorter context: about NK tokens per model.** (two), **Shorter context: about NK tokens.** or **This model may not fit: …** (one, never blocked) |
  | **Details** | Closed by default: the take-turns hint and safe-context line (two only), what **Memory** means, the estimate, the measured memory and the prompt length |
  | **Background** | Checkbox; changing it is a change to apply |
  | Buttons | **Start Server** (stopped) or **Apply changes** (running; off until the set, in any order, or **Background** differs), **Starting…** while a start is under way, **Stop** while running or starting. Beside a pending change: **Applying restarts the server: a reply in progress will be interrupted.** |

  - State: the list is the user's edits, else the running server's models, else
    the last set that ran (when the app has just opened, the last set whose start
    reported ready; models no longer installed completely are left out). Polls
    never overwrite edits. A new server process drops them, so the list shows what
    really runs, except edits made after its start was sent: those stay as a change
    to apply.
  - **Restart** in the stopped banner sends the models and **Background** mode that
    last ran (after a start from stopped that never ran, those that were sent), not
    an unapplied choice, which stays on the card. Models no longer installed
    completely are left out. When a new set and the previous one both fail, it may
    retry the failed new set. **Background** mode is not remembered after the app
    is closed (`server.last.json` holds model ids only).
  - The second click of a double click on a button or checkbox of this page is
    ignored. At 480 px or less a row's context sits under the name.
  - Keyboard and screen readers: adding returns focus to **+ Add model** (at two,
    to the new row's **×**); removing moves it to the remaining **×**, else to
    **+ Add model**; **Escape** closes the picker and returns to **+ Add model**; a
    focused button that turns off or hides passes focus to the next usable one.
    **Start Server** / **Apply changes** passes it to **+ Add model**, or to
    **Background** when that is off, never to **Stop**. **Restart** and
    **Restart now** pass it the same way when their banner goes. A further start,
    from any of these three buttons, is ignored until the status after the first
    one is on screen. A hidden status line says **Added …** / **Removed …**.
  - The estimate is asked again every 10 s while stopped or with a change waiting;
    an unchanged running server keeps its answer, and a refused estimate is not
    shown for it.
  - A start that replaces a server and fails brings the last working models back
    and shows the **Changes not applied** alert; if the restored server stops later,
    **API server stopped** takes over both texts (see API.md section 5).
  - Estimate words (GB to one decimal, K = context ÷ 1000, rounded down):

    | Case | Words |
    |---|---|
    | Shorter context | **Two models: about 10K tokens each (one model alone can use more). Uses about X of Y GB free.** plus **Close other apps for more.** only when free memory is the limit |
    | 32,768 | **Two models: 32K tokens each. Uses about X of Y GB free.** |
    | Different pair while a server runs | **Uses about X of Y GB available.** or **Needs about X GB, Y GB would be available.** (free plus the running server's memory) |
    | Same pair while a server runs | **Uses about X of Y GB available.** or **Needs about X GB, Y GB would be available.** (free plus the running server's memory) |
    | Free memory unreadable | **Uses about X GB.** then **Free memory could not be read; using the fixed 52% rule.** |
    | Refused, free memory | **Not enough free memory for two models: X GB free, Y GB needed for 8K each. Close other apps or start one model.** |
    | Refused, 52% rule or unreadable | **Not enough memory for two models: X GB allowed for the API server, Y GB needed for 8K each. Choose smaller models or start one model.** |
  - Under a running pair: **Keep prompts to T tokens or fewer. The prompt cache holds
    about 2T tokens in total; above that, older prompts are dropped and read
    again.** The cap is 2 × KV × T bytes, so by arithmetic a single conversation
    up to about 2 × T can still be cached, pushing out the other; the line is the
    safe limit, not the exact one (not tested).
  - The visible reason line is hidden from screen readers; a status line that is
    always in the page speaks it, only when it changes, and describes the main
    button.
  - A measured memory line: active, peak and budget with two models; active and
    peak only with one. The
    two-model line says **Measured by the API server, refreshed about every 10 s.**
  - One notice, inside an always-present status region. The first that applies, in
    this order: **One model at a time**; **Loaded without enough memory**; **Free
    memory is low**; **Loaded models changed** (a model was replaced); **Second
    model not preloaded**; **Loaded models changed** (unloaded to make room). The
    pill lists the loaded models, current one first.

    | Title | Text |
    |---|---|
    | **Loaded without enough memory** | Names the model, says it does not fit in the memory the API server may use now (with the GB figure and **with room for a T-token reply** when known), then **The other model was unloaded.** if an eviction of it is in the recent events. It ends **macOS may slow down or stop the API server. Free some memory or choose a smaller model.** |
    | **Free memory is low** | **Other apps now use memory the API server was counting on (X GB short). Replies may slow down. Close apps, or restart the server for a smaller context.** |

  - The **server unprotected**, **API server stopped** and **Changes not applied**
    alerts sit above the card.
  - A **Prompt limit** line names the longest prompt per served model.
  - A link, **Context, reply limits and memory: open Configuration**, stands
    where the Settings disclosure was (7.7). A max context above the memory
    ceiling shows a memory warning on the card.
  - Without a session token the app shows one toast, "This page has no session.
    Open MLX Studio from its app icon."

### 7.5 Activity

- Topbar: title, action filter (8 options), **Refresh**, **Clear**.
- Table: Time · Action · Model · Status · Detail; newest first.
- Status colouring: `success` green, `failed` red, `running` blue.
- Empty state explains what will appear.

### 7.6 Setup (2.0.13; now Settings > General, see 7.12)

- Application panel: version, latest release, channel, Python, hardware, last check,
  plus an **App update available** panel when the manifest is newer.
- Runtime packages panel: MLX, MLX-LM, huggingface-hub with version and pill;
  **Install / Update** installs `mlx`, `mlx-lm` and `huggingface-hub` 2.6.0 (newer
  versions are kept), streaming output into a console; the hub row has an update pill.
- Hint line states the conclusion in words: "Everything is installed and up to
  date." / "A newer MLX release is available on PyPI."

### 7.7 Configuration (2.0.13, unreleased)

- One panel: **Settings for** (the searchable model list: All models, then
  installed models), notes, a field
  grid (one column when narrow), **Save**, **Reset this entry**.
- Each field: label, number input, **Effective: …** line saying where the value
  comes from. Placeholder: `automatic` or `inherited: N`.
- Memory limit is read only under a model.
- **MLX buffer cache limit (MB)** is empty for MLX's default; 0 is a real value.
- **Performance mode** comes first: one list with one plain sentence. The three raw
  fields show only under Advanced; 4-bit shows a warning. Under a model, choices it
  cannot use are disabled and the reason is written beside them.
- Chat: the mode in force and a link to Configuration under the top bar (not a live
  region); a small stats line added under a reply only once it has ended.
- API Server card: when the one-model automatic context is below 4096, an amber
  line says every prompt would be refused and what to do.
- Amber lines: the lowered-context message, and a context above the largest size
  that passed a load test.
- **Apply changes** notice while the running server is behind the saved values.
- Invalid fields get a red border and their own message; one summary is announced
  and the first invalid field takes focus. Nothing is sent.
- Unsaved edits survive polling and page switches. Changing the model, or applying
  a load test size to that model, asks before dropping them.

### 7.8 Load Test (2.0.13, unreleased)

| State | Shown | Controls |
|---|---|---|
| No model | Link to Download | All off |
| API server running | The reason | **Stop API server**; Start off |
| Idle | Last result, earlier runs folded, **stale** tag | Start; Apply on passed rows of current runs |
| Running | Searchable model list (off), size i of n, step, read bar, memory now and limit | **Cancel test** only |
| Cancelling | **Stopping the test…** | Cancel marked unavailable, keeps focus |
| Memory stop or skip | **Stopped for memory safety** with the measured or projected figure and the limit | Start; Apply on earlier passed rows |
| Failed, cancelled, interrupted | Title and one reason | Start |

- Sizes are check boxes from the settings, the last used and typed ones; none is
  ticked on opening. A size over the model's limit is off and says why.
- Offered sizes double from 4096 to 1,048,576. A line under them says large sizes
  take long and get 3600 seconds above 32768.
- **Thinking** check box: on by default; off and disabled, with the reason, where the
  chat template has no `enable_thinking`. Its note says it uses the reply tokens. The
  run title says "thinking on" or "off"; memory figures of the other choice are not
  reused.
- Run values sit in a closed disclosure and are saved when a test starts.
- Only a new step or the end is announced. Counts and memory change silently.
- Table columns: Size, Status, Read tok/s, First token, Write tok/s, Peak memory,
  Settings used, and the Apply button. It scrolls sideways when narrow.

### 7.9 Chat in 2.0.14

- Header: the model pill (dot, name, chevron) opens a menu of served models; next to it
  the chat settings button; on the right the **Temporary** switch.
- Sidebar (Workspace): **New chat**, **Search**, **Pinned**, **Folders** with a **New
  folder** button, and **Chats**. A row has a small menu: pin, move to folder, rename,
  delete. A broken chat file is listed apart and can be deleted.
- Search dialog (`Cmd+K`): a text box and a list; arrows move, Enter opens, Esc closes.
- Under a saved turn: **Copy**, **Edit** (user), **Regenerate** (last reply) and
  **Delete** (asks first).
- Replies are blocks: headings, lists, quotes, tables, code, bold, italic. Text only.

### 7.10 Server pages in 2.0.14

- **Overview:** server card (state, **Start** or **Stop**, engine, model, connections),
  a **Server is ready** banner, a four-step **Setup guide**, the endpoint, memory and
  speed, Test Connection and **Connect your tool** cards that only copy text.
- **Configuration:** form cards for port, start when the app opens, and API key
  (OptiQ), then **Advanced**. The port is refused when busy. The key is never shown.
- **Activity:** six tiles, a request list with search and an All, Completed, Errors, In
  flight filter, a detail view, then the log folder, application log and action log.

### 7.11 Models pages in 2.0.14

- **Downloads:** three tiles (used space, items, free space), search, status filter and
  rows with progress.
- **Models (Discover):** sortable table (model, favourite, parameters, format, size, fit,
  engine), filter chips, type menu, details row, **Import a model folder**.
- **Engines:** engine rows with model count, build, state, **Check for updates**.
- **Load Test:** **Use this size** on a passed OptiQ row.

### 7.12 Settings pages in 2.0.14

General (open at login, load last model, save history, links, application, update check,
runtime packages), Files (placeholder, not built), Appearance (theme, font size, reset),
Shortcuts (the list from `ui/settings.js`), This Mac (memory and processor, refreshed
every 3 s while open), Assistants (name and instructions).

### 7.13 Shortcuts

| Keys | Action |
|---|---|
| `Cmd+N` | New chat |
| `Cmd+B` | Show or hide the sidebar |
| `Cmd+K` | Search saved chats |
| `Cmd+,` | Open Settings |
| `Enter`, `Shift+Enter` | Send, new line |

Only Command with a plain letter or comma; never Control. Ignored while composing text.

### 7.14 Not built

Files and local endpoints pages, connectors, skills, cloud models, image and video
models, accounts, and drag and drop of chats into folders.

## 8. Interaction rules## 9. Accessibility

| Concern | State |
|---|---|
| Contrast | Colour pairs were set per theme; contrast ratios were not re-measured for 2.0.14 (UNVERIFIED). The 2.0.0 dark palette measured 15:1 and 7:1 |
| Colour independence | Every status pill pairs colour with a word |
| Keyboard | All controls are native `button`/`select`/`input`; focus rings visible |
| Focus order | DOM order matches visual order in every view |
| Motion | Only the cursor blink and the live dot pulse; both are opacity-only |
| Zoom | Layout is flex-based; font size has four steps in Settings > Appearance |
| Screen readers | Semantic headings, table headers, `aria-pressed` chips, a dialog with a focus trap; live regions **not** yet used for streaming (§11) |

## 10. Responsive behaviour

| Width | Behaviour |
|---|---|
| > 900 px | Sidebar at its chosen width (200 to 360 px) |
| ≤ 900 px | Sidebar at most 200 px; names stay |
| Any width | Card grid reflows by `minmax(340px, 1fr)`; the chat column is 768 px at most |

## 11. Known gaps

| Gap | Impact | Note |
|---|---|---|
| No `aria-live` on the transcript | Screen readers do not announce streaming tokens | Would need a polite live region on the assistant body |
| No reduced-motion query | Pulse and blink always animate | `prefers-reduced-motion` not yet honoured |
| Saved chats are plain text | Anyone who can read your files can read them | Turn **Save history** off or use **Temporary** |
| No real-window check | The 2.0.14 screens were built and tested by the suite, not seen by a person in the app window | UNVERIFIED |

## 12. Screenshots

Captured from the 2.0.14 source (redesigned window). File names are kept from earlier versions.

| View | File |
|---|---|
| Chat, empty: greeting and composer | [01-chat-empty.png](../screenshots/01-chat-empty.png) |
| Chat with a reply, model pill and sidebar | [02-chat-loaded.png](../screenshots/02-chat-loaded.png) |
| Models > Installed: cards | [03-models.png](../screenshots/03-models.png) |
| Models > Downloads | [04-download.png](../screenshots/04-download.png) |
| Server > Overview | [05-server.png](../screenshots/05-server.png) |
| Server > Activity | [06-activity.png](../screenshots/06-activity.png) |
| Settings > General | [07-setup.png](../screenshots/07-setup.png) |
| Settings > General, app update available | [08-app-update.png](../screenshots/08-app-update.png) |
| Models > Models: the download catalog table | [09-catalog.png](../screenshots/09-catalog.png) |
| Server overview with Connect your tool cards | [10-server-background.png](../screenshots/10-server-background.png) |
| Server > Activity with one request picked | [11-logs-export.png](../screenshots/11-logs-export.png) |

## 13. Changing this file

A visual change updates §4 (if a token moved), §5 (if a component changed), §6 (if
a state was added) and §7 (if a screen changed), and re-captures the affected
screenshot in the same commit.
