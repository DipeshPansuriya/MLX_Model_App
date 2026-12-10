---
type: Security
title: "Security — MLX Studio"
status: "2.0.13 is the latest release (2026-11-28); parts marked unreleased shipped after 2.0.9"
date: 2026-11-25
author: "Dipesh Pansuriya"
project: mlx-studio
version: "2.0.9"
related:
  - ARCHITECTURE.md
  - DEPLOYMENT.md
  - PRD.md
---

# Security — MLX Studio

In this file **unreleased** means not in 2.0.9: those changes shipped in 2.0.10 to 2.0.13 (latest release, 2026-11-28).

This file describes the source tree. An app built before 2.0.9, or an API server
still running from it, does not have the 2.0.9 controls (see §5).

## 1. Threat model

MLX Studio is a single-user desktop app with two HTTP servers on `127.0.0.1`.
Nothing listens on the network, but loopback is still reachable by:

| Attacker | Example | Position |
|---|---|---|
| A web page in your browser | Cross-site POST, DNS rebinding | Refused on 28417 (§4.1). **Not refused by the MLX server on 8080** (§4.2) |
| Another process or user on this Mac | `curl` against either port | **Not blocked.** Accepted risk (§5) |
| A model repository | Custom code shipped with weights | Custom code stays disabled (§4.4) |
| A tampered download | Replaced installer or update file | Checksums only; no publisher signature (§5) |

There is no account system and no telemetry in the app.

## 2. Trust boundaries

| Boundary | Control |
|---|---|
| Browser to app, port 28417 | Host and Origin checks; session token on `/api/*` (not `/api/ping`, `/api/focus`); POST also needs JSON |
| Client to API server, port 8080 | MLX: `--allowed-origins` only (§4.2). OptiQ: API key |
| App to API server process | Separate process, argument list (no shell), pidfile identity check |
| App to internet | Hugging Face (search, download), PyPI (version check, `pip install`), update manifest URL if set |
| App to disk | Static files from a startup allowlist; `~/.mlx_studio` owner-only |

## 3. What is exposed

| Surface | Bind | Authentication |
|---|---|---|
| UI and API | `127.0.0.1:28417` | No user authentication. Session token on `/api/*` GET and POST (not `GET /api/ping` or `POST /api/focus`) |
| OpenAI-compatible API server | `127.0.0.1:8080` | MLX: none. OptiQ: key |

## 4. Controls in place

### 4.1 App server, port 28417

| Rule | Refusal | Code (`app.py`) |
|---|---|---|
| Exactly one `Host` header, `127.0.0.1:<port>` or `localhost:<port>` (GET and POST) | 403 | `_foreign_request` |
| `Origin`, if sent, must be one of those two (GET and POST) | 403 | `_foreign_request` |
| POST must be `application/json` | 415 | `_post_refusal` |
| Every `/api/*` GET and POST must carry `X-MLX-Token`; `GET /api/ping` and `POST /api/focus` are exempt | 403 | `do_GET`, `_post_refusal` |
| Malformed or oversized body (limit 8 MiB), connection closed | 400, 411, 413 | `_body` |
| Framing by another page is denied | — | response headers |
| Every reply carries `X-Content-Type-Options: nosniff` | — | `end_headers` |

In 2.0.9 the token is new on every app start and is written into `index.html`
when it is served. `GET /` needs no token, so any local program or macOS user can
read it from there: it is a defence against web pages, **not** against local
software. `/api/ping` stays open because a second launch cannot know the token; it
returns only `ok` and the version.

**Unreleased (2.0.10 source)**

| Control | Detail |
|---|---|
| Token handoff | The token is never served. The window opens `/#t=<token>`; the fragment is not sent over HTTP. The page keeps it in `sessionStorage` and removes it from the address bar. Without it the page shows one message and sends no requests |
| Browser mode | The address goes to `osascript` on standard input. If that fails, it is opened inside the app's process (`NSWorkspace`); if that fails too, nothing is opened and the user is told to quit and open the app from its icon. The token is never put on a command line. A second launch makes the running app open a new tab, at most once every 3 seconds (`/api/focus`). Checked with stubs, not live |
| Origin | Every `Origin` header must be one of the two app origins, not only the first |
| Content type | A POST needs exactly one `Content-Type` header, and it must be `application/json` |
| Window library logging | `PYWEBVIEW_LOG` is removed from the environment before `pywebview` is loaded |
| Chat (2.0.13) | `/api/chat` keeps the token and Origin checks and only names a model the running server serves; the browser never calls 8080. Only role and content are sent on |
| Prompt length (2.0.13) | The guard refuses a prompt over the server's limit before generation (`400 context_length_exceeded`). The one-model automatic limit is calculated to keep the whole Mac within 80% of RAM, from the memory other apps held when the server started; no guarantee. A set max context follows the same rule. A reply is capped to the limit; the prompt cache has a byte cap; the load test sends requests only to a port its own server holds |
| Content-Security-Policy | Sent from `end_headers` on every reply: `default-src 'self'; script-src 'self'; style-src 'self'` plus one hash for the style `pywebview` 6.2.1 adds; `style-src-attr 'unsafe-inline'` (progress bar); `img-src 'self' data:`; `object-src`, `base-uri`, `form-action` and `frame-ancestors` set to `'none'` |
| UI rule | No inline script, event handler or `eval`. A `pywebview` upgrade needs the style hash and the window rechecked; `tests/test_row603_csp.py` fails on purpose |

The token is still not user authentication: programs running as the same user are
not shut out.

Static files come from a list built at startup from `ui/` (html, css, js, svg,
png, ico). The request path is only a lookup key, so it never builds a
filesystem path.

### 4.2 MLX API server, port 8080

2.0.13 source (unreleased): the app starts `mlx_lm server` itself. The request guard
of 2.0.10 to 2.0.12 (`mlx_guard.py`, [ADR-009](adr/ADR-009-api-server-guard.md))
and the 80% memory rule are **removed, with no replacement**.

| Still in place | Detail |
|---|---|
| Bind | `127.0.0.1` only |
| CORS | `--allowed-origins` is the app's two origins (the default of `mlx_lm` is `*`). It limits which pages can read replies; it does not block requests from being sent, and it does not stop DNS rebinding, through which a website may read replies and the list of downloaded models |
| Offline | `HF_HUB_OFFLINE=1` and a minimal environment: no keys or tokens of the app are passed on |
| Remote code | No `--trust-remote-code` |
| Processes | Port ownership is checked before the first request; leftover servers are matched by command line, port and start time |

| Not protected any more | Effect |
|---|---|
| `Host`, `Origin` and JSON-only checks | A web page (including through DNS rebinding) or any local program can send requests |
| Model, draft model and adapter rules | A request can load another cached model, a local folder, an adapter or a draft model |
| Request size limits | None from the app |
| Memory limit, prompt limit, reply cap | A large model, prompt or reply can freeze or crash the Mac |
| Null tool argument fix | Replies are passed through |

Full list: [README](../README.md#protections-removed-in-2013). Stop the server when
you do not use it.

### 4.3 Destructive actions

| Action | Guard |
|---|---|
| Delete a model | 409 while the model is served by name, starting or downloading; confirmation dialog in the UI. A model a request made the MLX server load is **not** known to the app and is not protected |
| Clear the activity log | Confirmation dialog in the UI; removes `activity.log*` only |
| Install or reinstall MLX packages | Explicit action; fixed package list from `app.py` |

The dialogs are UI controls. A direct API call skips them.

### 4.4 Processes and model code

- The API server and `pip` are started from argument lists with `sys.executable`.
- A process is treated as the app's server only if its command line, port and
  start time match the pidfile record.
- The app never passes `trust_remote_code`. In the installed `mlx_lm` it
  defaults to off, and a model that needs a custom module is refused.

### 4.5 Secrets and TLS

- The app stores no credential. `huggingface_hub` may use your saved token or
  `HF_TOKEN`. Model search and sizes are asked without it. A download asks
  without it first and sends it only when the Hub refuses a stranger (401, 403 or
  404) or marks the model gated or private. The diagnostic bundle records
  `HF_TOKEN` only as `set` or empty.
- `truststore` is used for the PyPI and update-manifest requests when it is
  available, otherwise the default CA bundle. The app does not switch
  certificate verification off.
- Repository rule and scanner: [PUSH-POLICY.md](PUSH-POLICY.md),
  `scripts/check_secrets.py`.

### 4.6 Logs

| File in `~/.mlx_studio/logs/` | What it can hold |
|---|---|
| `activity.log` | Action, model, status. A chat entry holds token count and speed, not the prompt. A failed chat holds error text up to 300 characters |
| `app.log` | Lifecycle events, HTTP errors, worker failures |
| `server.log` | Raw `mlx_lm` output of a background API server. **It can contain request content**: `mlx_lm` logs the body when the JSON is invalid or is not an object (read in 0.32.2 source). The log export zips it |

Directories are set to `0700`, and the files the app writes to `0600`. Review a
diagnostic bundle before sharing: it includes the logs, local paths, model names and the value of
`MLX_STUDIO_UPDATE_URL`.

### 4.7 Added in 2.0.14

2.0.14 is not the latest release. All routes below sit behind the checks of §4.1.

#### Start at login and its key

| Control | Detail |
|---|---|
| Opt-in | Off until switched on. Writes one user LaunchAgent, `~/Library/LaunchAgents/com.mlxstudio.app.login-server.plist`, holding the app's launcher and one flag: no key, no environment. Only the installed app can do this, not a source run, a disk image or a translocated copy |
| Password required | Only an engine with its own key support may start at login; the built-in MLX server is refused |
| One try | `KeepAlive` is false. The start is refused for an incomplete model, low memory, or a busy or unknown port |
| Key file | `~/.mlx_studio/autostart.key`, mode `0600`. A link, a file open to others or text that is not a key is refused. The key reaches the server in the environment, not on the command line; the auto-start status gives no key |
| Revoking | Switching off or **Clear default** removes the file; switching on again makes a new key. A running server keeps its key until **Stop**. Update your clients |
| Limits | Programs of the same user can read the key file. A program answering on port 28417 with an `ok` and an app version makes the login start skip (`instance_is_running` in `app.py`). A normal launch of another copy of the app points the login item at that copy |

#### Chat history

| Control | Detail |
|---|---|
| Storage | `~/.mlx_studio/chats/`, one file per chat, **plain text, not encrypted**. Folder `0700`, files `0600`, no link followed, at most 16 MiB each |
| Names | The app makes each id (32 hex characters); any other id is refused, and the resulting path must be inside the chats folder |
| When saved | **Save history** is on by default. Temporary chats, and chats sent while it is off, are not saved. Switching it off deletes nothing |
| Deleting | Only **Delete** and **Delete all**, which need confirmation. Not a secure erase. Chats never expire |
| Logs | The chat store logs nothing and the diagnostic bundle does not read the chat files. `server.log` (§4.6), which the bundle includes, may quote prompt text, file text included (UNVERIFIED) |

#### Project folder files

| Control | Detail |
|---|---|
| Choosing a folder | Only through the app window's own folder dialog; no web request can give a path, and browser mode cannot choose. The home folder, its parents, `/System` and private folders (for example `~/.ssh`, `~/Library`, `~/.config`) are refused |
| Reading | Read only: nothing is written or run in a project. No link is followed. At most 256 KiB per file, 50 files and a token budget per message |
| Secret files | Names that usually hold secrets (`.env*`, key and certificate files, `*secret*`, `*credential*` and others) are never listed or read. **The list cannot be complete** |
| Before sending | A preview shows the exact text, with pattern-based key warnings; a file changed since the preview is refused. The page cannot supply file text itself |
| Where it goes | To the running model server, after a port owner check. The MLX server has no password (§4.2). With **Save history** on, the text is kept in the chat file and goes again with later messages |

#### Release check

| Control | Detail |
|---|---|
| When | Only when you press the button. GitHub sees your IP address and the request |
| Request | One anonymous GET of the fixed HTTPS address of the latest release; redirects refused |
| Reply | Treated as untrusted: at most 512 KiB, drafts and pre-releases refused, only a strict `x.y.z` version taken, no GitHub text shown |
| Result | The release page link is built by the app. Nothing is downloaded, saved or run. The timeout applies to each read, not the whole exchange |

### 4.8 Redesigned UI (2.0.14 source, unreleased)

| Area | Control |
|---|---|
| Model import (`POST /api/models/import`) | The path text comes from the user. It must be absolute with no `..`, sit inside your home folder or on an external disk (`/Volumes`), name a real folder (not a link) and hold `config.json` and `model*.safetensors`. The check returns one value, the one that passed, and only that value is used. A link inside the folder that points outside it refuses the whole import. Hidden files, files with secret-like names and sub folders are never brought in. Files go into a new folder beside the final one and are renamed into place, so a failure leaves nothing half done. Your folder is not changed. A home folder of `/` allows nothing. Code: `model_import.py` |
| Rendering of model text | Replies, chat titles, request details, assistants and model names are put into text nodes with DOM calls (`textContent`). Reply text is not parsed as markup, nothing in it becomes an attribute, and there are no links or images in a reply (`ui/markdown.js`) |
| Server key | The own OptiQ key is written to a private file, never shown in the page, never logged (the log records only the word `generate`, `set` or `clear`) and never in an answer. The page can fetch the running key only with **Copy key**, and only while this app's own keyed server holds the port. A key set by hand must match `sk-optiq-` plus 32 to 128 letters, digits, dashes or underscores |
| Port | A saved port is refused when another program holds it. The host stays `127.0.0.1` |
| Request list | In memory only, last 200. Prompt and reply text are kept only while **Save history** is on; turning it off drops them. Other programs' requests are not counted |
| Chats | Ids are matched by a fixed pattern and looked up in parsed data; only the store joins a path. A damaged `folders.json` is not followed or rewritten. Edit, Regenerate and Delete are refused with 409 when another window changed the chat |
| Tool cards | Copy only. This app writes no other app's settings file |
| Code scanning | The import check was changed after a CodeQL path-injection finding (commits `780520a`, `0f3c24c`). CodeQL also runs as a check on pull requests (seen as a check run on pull requests #46 and #47). CodeQL settings: [BRANCH-POLICY](BRANCH-POLICY.md) |

Not checked by a person in a real app window: UNVERIFIED.

## 5. Accepted and open risks

| Risk | State | Reason or workaround |
|---|---|---|
| 2.0.9: local processes and users can call the app port. Reads and POSTs need the token, but any local caller can get it from `index.html`, then read state and logs, export diagnostics, delete models or run install | Accepted in 2.0.9; changed in the unreleased source (token not served, section 4.1) | Single-user desktop. Quit the app when others share the Mac |
| Unreleased source: programs running as the same user are still not shut out of the app | Accepted | Same advice |
| Unreleased, browser mode (L1): the token could reach the `/usr/bin/open` command line if `osascript` failed | Fixed in the unreleased source (section 4.1); checked with stubs, not live | Not in any released build |
| Unreleased, browser mode (L2): the browser may keep `/#t=<token>` in history, stored before the page removes it from the address bar | Known limit, documented; the security re-check rated it acceptable for a 2.0.10 pre-release. Not checked in a live browser | The token is new per launch and stops working when the app quits. The native window is the default |
| Unreleased 2.0.13: no memory limit, prompt limit or request guard on the MLX server (§4.2) | Removed by the owner's decision; open | Stop the server when not in use; keep prompts and models small for this Mac |
| No authentication on the MLX server on 8080; local processes can generate and load other models, folders and adapters | Open | Stop the server when not in use |
| App bundle is ad-hoc signed, the `.pkg` is unsigned, nothing is notarised | Accepted | No Apple Developer account, [ADR-007](adr/ADR-007-adhoc-signing.md) |
| One-line installer runs a script from `main` and takes checksums from the same repository | Accepted | Proves the download is intact, not who published it. Read the script first |
| The update manifest URL must be HTTPS (other schemes, including `file://`, are refused and logged). A download link is shown only if it is HTTPS; its checksum is displayed, not enforced | Fixed in the unreleased source (row 1875) | Compare the checksum yourself |
| Package versions are pinned; `pip` is not run with hash checking | Open | Design and plan: [DESIGN-hashed-app-install.md](DESIGN-hashed-app-install.md) |
| No extra integrity check on model weights beyond `huggingface_hub` | Accepted | Every file is fetched at the revision listed when the download starts (row 1875) |
| A background server started by an older build is adopted and keeps that build's behaviour until restarted | Release step | Press Stop, then Start Server |
| The page's Content-Security-Policy only sets `frame-ancestors 'none'`; no `default-src` or `script-src`, so an unescaped value would be able to run inline script. No such place was found in the new cards, search fields or download cards | Known issue in 2.0.9; fixed in the unreleased source (section 4.1) | Not in any released build |
| Unreleased source (I6): the policy keeps `style-src-attr 'unsafe-inline'` for inline styles (progress bar width and fixed `style` attributes) | Known limit, documented (Info); scripts are not affected | None needed |

## 6. Hardening guidance for users

| If you… | Then |
|---|---|
| Share the Mac with other accounts | Treat both ports as open to them; quit the app and stop the server |
| Need the API from another machine | Use an SSH tunnel, `ssh -L 8080:127.0.0.1:8080 you@mac`, and call it as `127.0.0.1` |
| Need the server on the LAN | Not supported; the bind is fixed |
| Want to check a download | Compare `shasum -a 256 <file>` with the checksum published for that release |
| Change a limit (2.0.13, unreleased) | `~/.mlx_studio/settings.json` holds whole-number limits only, read as a regular file without following a link. Ports, hosts, the token, Origin/CSP and other checks cannot be set there. A max context is lowered to the memory ceiling by a formula that can be too low, so memory can still pass the limit ([keys](API.md#6b-user-settings)). The Load Test samples memory and cannot guarantee 80% ([limits](API.md#6c-configuration-and-load-test)) |
| Share diagnostics | Open the zip and remove anything private |

## 7. What would change the model

| Change | Consequence |
|---|---|
| Binding to `0.0.0.0` | Authentication becomes mandatory |
| Adding accounts | Credential storage and sessions to protect |
| Enabling `trust_remote_code` | Model repositories gain code execution |
| Auto-installing updates | The manifest becomes a code-execution channel; signing becomes mandatory |
| Upgrading `mlx-lm` | Re-check the guard hooks; run `tests/test_guard.py` |

## 8. Verification

| Check | Evidence | Date |
|---|---|---|
| Guard policy, real handler, fail-closed, launch | `tests/test_guard.py`; 545 tests passed in that run | 2026-11-25 |
| Guard end to end with `mlx_lm` 0.32.2 and tiny random-weight models: listener on loopback, refusals as in §4.2 | Same run, temporary port | 2026-11-25 |
| App server Host, Origin, token and body rules | `tests/test_security.py`; full run of 714 passed reported for this tree, not re-run for this document | 2026-11-25 |
| Image URL refusal with the installed `mlx_lm` handler and a stubbed download | `tests/test_guard.py`, same reported run | 2026-11-25 |
| `null` argument rule: code review and edge-case probes; full suite 1059 passed | Independent security check, offline; live server not probed by it | 2026-11-26 |
| Released app, installed: guarded server with the 1M model answered a chat; foreign `Origin` (8080 and the app port) and foreign `Host` got 403 | Release run on one Mac ([DEPLOYMENT.md](DEPLOYMENT.md) §11) | 2026-11-26 |
| GUI client, app window and UI clicks | — | UNVERIFIED |
| Unreleased source (token handoff, CSP, second model): security review, verdict SHIP at source level, no Critical, High or Medium; 515 selected tests passed; probes on a temporary instance | No real model loaded, packaged app not rebuilt, browser mode not run live | 2026-11-26 |
| Security re-check of the review and security fixes: SHIP at source level; L1, L3 and I1 to I5 fixed; 575 selected tests passed, probes on a temporary copy | No real model, no browser, packaged app not rebuilt | 2026-11-26 |
| Follow-up fixes N1 to N3 (budget file written and read without following links, bad values ignored; `/api/load` installed check): fixed, with tests in `tests/test_row731_fixes.py` | Reported by the fix run; no separate security re-check recorded here | 2026-11-26 |
| Unreleased source: full test run before the memory limits | 1406 passed, reported by that fix run | 2026-11-26 |
| Unreleased source with the memory limits: full test run (functional, not a security review; no security review of these limit changes is recorded here) | 1503 passed, 0 skipped, temporary `HOME`; no real model loaded | 2026-11-26 |
| Signature, checksums and dependency scan for 2.0.9 | `--verify --release` passed; audit `--release`: 37 pass, 2 expected signing warnings, 0 fail; published assets matched `release/SHA256SUMS`; CI `Security audit` job with `pip-audit` passed | 2026-11-26 |
| 2.0.14 (§4.7): three security reviews by static reading, no Critical, High or Medium left open; the first asked for a fix of key revocation, confirmed closed by the second. No app, login start, dialog or release check was run by them | Security reviews of the 2.0.14 changes | 2026-11-28 |

[SECURITY-AUDIT.md](SECURITY-AUDIT.md) is the historical audit of 2.0.0. To
report a vulnerability, use [the security policy](../SECURITY.md).

## 9. Sources read for this file

`app.py`, `mlx_guard.py`, `scripts/install.sh`, `packaging/build_app.sh`,
`scripts/security_audit.sh`, installed `mlx_lm` (`server.py`, `utils.py`).

## Engines other than MLX

OptiQ runs as its publisher's own server: the per-launch key is its only request gate.
The child environment is built from nothing (no cloud or user keys, offline, private
home). Port 8080 is used only after every listener, at any address, is seen to be our
child. `lsof` lists only this user's sockets, so before a start the app also connects to
`127.0.0.1` and `::1`. A listener of another user on another address stays unseen.
Missing protections: [ENGINES.md](ENGINES.md).
