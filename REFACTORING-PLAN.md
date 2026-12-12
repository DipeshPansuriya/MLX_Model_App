# MLX Studio app.py Refactoring Plan

**Ledger:** 1985
**Date:** 2026-12-11
**Current state:** app.py is 5,606 lines with 236 top-level functions/classes

---

## 1. Current Structure Analysis

### 1.1 Section Map (by line range)

| Section | Lines | Count | Responsibility |
|---------|-------|-------|----------------|
| Imports + Constants | 1-275 | ~40 | Config, paths, security tokens, CSP |
| Logging | 276-463 | 14 | Log rotation, activity log, diagnostics |
| Small helpers | 464-806 | 22 | Hardware probe, model scanning, search |
| Curated catalogue | 807-1035 | 2 | MODEL_CATALOG data, fit_rating |
| Application state | 1036-1233 | 1 | State class (30+ fields) + snapshot |
| Chat streaming | 1234-1522 | 12 | SSE chat, connection test |
| Request log | 1523-1662 | 12 | In-memory request tracking |
| Background workers | 1663-2058 | 14 | Download, install, version check |
| Server config + port | 2059-2219 | 12 | Port prefs, connections, autostart |
| Server key + engine | 2220-2666 | 20 | Key management, engine cards, server lifecycle |
| Model aliases + settings | 2667-3808 | 30+ | Aliases, favourites, settings, performance, server launch/stop |
| Load test | 3809-4348 | 25 | Load test orchestration, watch, cancel |
| Saved chats | 4349-4500 | 8 | Chat persistence, page save, turn save |
| HTTP handler | 4501-5269 | 2 | Handler class (do_GET ~150 lines, do_POST ~350 lines) |
| Entry point + window | 5270-5606 | 13 | main(), pywebview window, theme |

### 1.2 Already Extracted Modules (19 files, 5,695 lines)

| Module | Lines | Purpose | Depends on app.py |
|--------|-------|---------|-------------------|
| catalog_routes.py | 62 | Download screen GET routes | YES (globals()) |
| chat_store.py | 732 | Chat persistence (pure) | NO |
| engine_plan.py | 110 | Install/update planner (pure) | NO |
| engine_runtime.py | 473 | Engine shared logic | NO |
| engines.py | 239 | Engine registry (MLX, OptiQ) | NO |
| feature_routes.py | 221 | Live speed, install, release | YES (sys.modules) |
| hub_catalog.py | 412 | Hub search, model cards | NO (model_info) |
| live_stats.py | 129 | Memory/speed stats (pure) | NO |
| loadtest_compare.py | 120 | Load test comparison (pure) | NO |
| login_agent.py | 505 | LaunchAgent start-at-login | YES (sys.modules) |
| mlx_loadtest.py | 661 | Load test runner (external) | NO |
| model_import.py | 160 | Local model import | NO |
| model_info.py | 116 | Model config reader | NO |
| optiq_engine.py | 338 | OptiQ serve command | NO |
| project_routes.py | 198 | Project folder routes | YES (sys.modules) |
| projects.py | 621 | Project store (pure) | NO |
| settings_routes.py | 340 | Settings page routes | YES (sys.modules) |
| tool_null_text.py | 166 | Null text checker (pure) | NO |
| update_check.py | 92 | GitHub release check | NO |

### 1.3 Dependency Graph

```
app.py (5606 lines)
  +-- imports: catalog_routes, chat_store, engine_runtime, engines,
  |            feature_routes, loadtest_compare, login_agent, model_import,
  |            model_info, project_routes, settings_routes
  |
  +-- passes sys.modules[__name__] to:
  |     catalog_routes, feature_routes, login_agent, project_routes,
  |     settings_routes (5 modules use this pattern)
  |
  +-- pure modules (no app.py dependency):
        chat_store, engine_plan, engine_runtime, engines, hub_catalog,
        live_stats, loadtest_compare, mlx_loadtest, model_import,
        model_info, optiq_engine, projects, tool_null_text, update_check
```

**Circular dependency pattern:** The `sys.modules[__name__]` hack avoids a real circular
import. Modules receive app.py's globals at call time rather than import time. This works
but is fragile: any rename in app.py silently breaks the route modules.

### 1.4 What Can Be Cleanly Separated

1. **Logging** (14 functions, ~190 lines): Completely self-contained. No app state.
2. **Model scanning** (12 functions, ~240 lines): Uses only CACHE_DIR, no server state.
3. **Request log** (12 functions, ~140 lines): In-memory, thread-safe, no app state.
4. **Settings/aliases/favourites** (30+ functions, ~600 lines): File-based, only needs
   SETTINGS_LOCK and APP_DIR.
5. **Server key management** (6 functions, ~100 lines): File-based, engine-aware.
6. **Load test orchestration** (25 functions, ~540 lines): Uses STATE but only for
   coordination; could take a state reference.
7. **Chat streaming + connection test** (12 functions, ~290 lines): Uses STATE.server_*
   fields; tightly coupled to server lifecycle.
8. **HTTP handler routing** (Handler class, ~770 lines): The do_GET/do_POST methods are
   long if-else chains; each branch could be a route function.
9. **Server lifecycle** (20+ functions, ~800 lines): Start, stop, watch, adopt, restore.
   The most complex section; tightly coupled to STATE and engines.
10. **Window/theme** (8 functions, ~200 lines): pywebview + AppKit, main thread only.

### 1.5 What Cannot Be Easily Separated

- **State class**: Touched by almost every section. Moving it would require a shared
  state module that all others import, creating a new coupling point.
- **Server lifecycle + chat streaming**: Chat needs the running server's port, engine,
  and key. They share STATE.server_* fields deeply.
- **Handler class**: The HTTP handler reads/writes STATE directly and calls into almost
  every section. It is the glue.

---

## 2. Proposed Module Structure

### 2.1 New Modules (extracted from app.py)

```
mlx_studio/
  __init__.py          # re-exports for backward compat
  config.py            # Constants, paths, security tokens (~150 lines)
  logging_utils.py     # Log rotation, activity log, diagnostics (~190 lines)
  model_scanner.py     # Model scanning, completeness, search (~240 lines)
  request_log.py       # In-memory request tracking (~140 lines)
  settings_store.py    # Settings, aliases, favourites, UI prefs (~600 lines)
  server_lifecycle.py  # Server start/stop/watch/adopt/restore (~800 lines)
  server_keys.py       # Key generation, storage, validation (~100 lines)
  chat_stream.py       # SSE chat, connection test (~290 lines)
  loadtest_manager.py  # Load test orchestration (~540 lines)
  window_manager.py    # pywebview window, theme, native macOS (~200 lines)
  routes.py            # HTTP handler (slimmed: dispatch only, ~200 lines)
  app.py               # Entry point, main(), State class (~400 lines)
```

### 2.2 Module Responsibilities

| Module | Responsibility | Public API |
|--------|---------------|------------|
| config.py | All constants, paths, tokens, CSP | HOST, PORT, APP_DIR, API_TOKEN, etc. |
| logging_utils.py | Log files, rotation, diagnostics | log_app, log_activity, read_activity, build_diagnostic_bundle |
| model_scanner.py | Scan HF cache, check completeness | installed_models, search_hf, _disk_space |
| request_log.py | Track API requests in memory | request_begin, request_end, request_list, request_tiles |
| settings_store.py | Read/write settings.json, aliases, favs | save_settings, model_aliases, favourite_models, ui_settings |
| server_lifecycle.py | Start, stop, watch, restore server | worker_server_start, stop_server, restore_server_state, adopt_late_server |
| server_keys.py | Key file management | _own_key, _key_file, server_key_change |
| chat_stream.py | Stream chat replies via SSE | stream_chat, connection_test, start_connection_test |
| loadtest_manager.py | Run, watch, cancel load tests | start_loadtest, cancel_loadtest, loadtest_summary |
| window_manager.py | Native window, theme, browser mode | apply_native_theme, follow_window_background, launch_url |
| routes.py | HTTP handler, route dispatch | Handler class (slimmed) |
| app.py | State, main(), wiring | State, STATE, main() |

### 2.3 Dependency Flow (after refactoring)

```
config.py          (no deps)
  ^
  |
logging_utils.py   (config only)
  ^
  |
model_scanner.py   (config, logging_utils)
  ^
  |
settings_store.py  (config, logging_utils, model_scanner)
  ^
  |
server_keys.py     (config, engine_runtime)
  ^
  |
request_log.py     (config, settings_store)
  ^
  |
chat_stream.py     (config, logging_utils, model_scanner, server_keys)
  ^
  |
server_lifecycle.py (config, logging_utils, model_scanner, settings_store,
  |                   server_keys, chat_stream, engines, engine_runtime)
  ^
  |
loadtest_manager.py (config, logging_utils, settings_store, server_lifecycle)
  ^
  |
window_manager.py   (config, logging_utils)
  ^
  |
routes.py           (config, logging_utils, model_scanner, settings_store,
  |                   request_log, chat_stream, server_lifecycle, loadtest_manager,
  |                   window_manager, + existing route modules)
  ^
  |
app.py              (everything above, for wiring)
```

**No circular dependencies.** The flow is strictly one-directional: config -> utils ->
domain modules -> routes -> app.

---

## 3. Migration Strategy

### 3.1 Phased Approach (4 phases, each independently shippable)

#### Phase 1: Extract pure utilities (low risk, ~400 lines moved)

1. **config.py**: Move all constants (lines 68-275) here.
   - Keep re-exports in app.py: `from config import *`
   - Risk: LOW. Constants are read-only.
2. **logging_utils.py**: Move logging section (lines 276-463).
   - Depends only on config.py paths.
   - Risk: LOW. Self-contained.
3. **request_log.py**: Move request log section (lines 1523-1662).
   - Depends on config.py and settings_store (for save_history check).
   - Risk: LOW. In-memory, no persistence.

**Test gate:** All existing tests pass. Run `pytest tests/` before and after.

#### Phase 2: Extract domain logic (medium risk, ~1000 lines moved)

4. **model_scanner.py**: Move model scanning helpers (lines 566-806).
   - Depends on config.py (CACHE_DIR, RUNTIME_PATTERNS).
   - Risk: MEDIUM. Other sections call installed_models().
5. **settings_store.py**: Move aliases, favourites, settings (lines 2667-3100).
   - Depends on config.py, model_scanner.py, logging_utils.py.
   - Risk: MEDIUM. Many callers. Use re-exports.
6. **server_keys.py**: Move key management (lines 2220-2270).
   - Depends on config.py, engine_runtime.
   - Risk: LOW. Small, self-contained.

**Test gate:** All tests pass. Add integration test for settings round-trip.

#### Phase 3: Extract complex sections (high risk, ~1500 lines moved)

7. **chat_stream.py**: Move chat streaming + connection test (lines 1234-1522).
   - Needs STATE reference (pass as parameter or import from app).
   - Risk: HIGH. Tightly coupled to server state.
8. **loadtest_manager.py**: Move load test orchestration (lines 3809-4348).
   - Needs STATE reference.
   - Risk: HIGH. Many moving parts.
9. **server_lifecycle.py**: Move server start/stop/watch (lines 2270-3808).
   - Needs STATE, engines, settings_store, server_keys.
   - Risk: HIGH. Most complex section.

**Test gate:** All tests pass. Add manual smoke test: start server, chat, stop.

#### Phase 4: Slim the handler (medium risk, ~600 lines removed)

10. **window_manager.py**: Move window/theme code (lines 5270-5500).
    - Risk: LOW. Isolated to macOS window management.
11. **routes.py**: Slim Handler class to dispatch-only.
    - Move do_GET/do_POST if-else chains to route functions.
    - Each route function takes (handler, path, query/body) and returns (code, json).
    - Risk: MEDIUM. Must preserve exact routing behavior.

**Test gate:** All tests pass. Run full API test suite.

### 3.2 Backward Compatibility

Every extracted module re-exports its public names in app.py:

```python
# app.py
from config import HOST, PORT, APP_DIR, API_TOKEN, ...
from logging_utils import log_app, log_activity, ...
from model_scanner import installed_models, search_hf, ...
```

This ensures:
- External code (tests, scripts) keeps working.
- Existing route modules (catalog_routes, feature_routes, etc.) keep working.
- `sys.modules[__name__]` pattern still resolves correctly.

### 3.3 Testing Approach

1. **Before each phase:** Run `pytest tests/ -v` and record pass count.
2. **After each phase:** Run `pytest tests/ -v` and compare.
3. **Smoke test after phase 3:** Start app, start server, send chat, stop server.
4. **Full regression after phase 4:** Run all 100+ test files.
5. **New tests needed:**
   - `test_config.py`: Verify constants match expected values.
   - `test_routes_dispatch.py`: Verify each route maps to correct handler.

### 3.4 Risk Assessment

| Phase | Risk | Mitigation |
|-------|------|------------|
| 1 (pure utils) | LOW | Constants and logs are read-only; no behavior change |
| 2 (domain logic) | MEDIUM | Re-exports preserve API; add integration tests |
| 3 (complex sections) | HIGH | Smoke test manually; STATE coupling needs care |
| 4 (handler slim) | MEDIUM | Full API test suite catches regressions |

**Key risks:**
- **State coupling:** The State class is used everywhere. Moving sections that read/write
  STATE requires passing it explicitly or keeping a shared reference. Recommendation: keep
  State in app.py and pass `STATE` to modules that need it.
- **Route module pattern:** The 5 route modules use `sys.modules[__name__]` to access
  app.py globals. This must keep working. Recommendation: keep the pattern for now; it
  works and changing it is out of scope.
- **Thread safety:** Multiple sections share locks (STATE.lock, SETTINGS_LOCK, etc.).
  Moving code must preserve lock acquisition order. Recommendation: document lock order
  in config.py.

---

## 4. Expected Outcome

| Metric | Before | After |
|--------|--------|-------|
| app.py lines | 5,606 | ~800 |
| Total modules | 20 | 32 |
| Max module size | 5,606 | ~800 |
| Circular deps | 5 (via sys.modules hack) | 0 (strict one-way) |
| Test files | 100+ | 100+ (unchanged) |

---

## 5. Next Steps

1. Review this plan with the team.
2. Agree on phase order (recommend 1 -> 2 -> 3 -> 4).
3. Create ledger rows for each phase.
4. Start Phase 1: extract config.py and logging_utils.py.
5. Run tests after each extraction.

---

**Owner:** arjun-fullstack
**Evidence:** 236 functions, 19 sections, 5,606 lines analyzed. 19 modules already
extracted (5,695 lines). 100+ test files (31,616 lines).