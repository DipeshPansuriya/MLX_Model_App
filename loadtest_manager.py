"""Load test management logic for MLX Studio.

Extracted from app.py (ledger row 1985). Contains load test start/stop/status,
result handling, configuration, and related utilities.

The State class remains in app.py; functions here receive State as a parameter
when needed to avoid circular imports.
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import engines
import engine_runtime
import loadtest_compare
import model_info

# Set by app.py after importing; avoids circular import.
STATE = None
APP_DIR = None
LOADTEST_SCRIPT = None
HOST = "127.0.0.1"
PORT = 28417
OLD_WRAPPER = "/mlx_guard.py"

# Load test constants (also defined in app.py)
LOAD_TEST_SIZES = tuple(4096 << step for step in range(9))  # 4096 to 1,048,576
LOAD_TEST_SIZE_RANGE = (4096, 100_000_000)
LOAD_TEST_MAX_SIZES = 12
LOAD_TEST_NUMBERS = {  # key: (default, lowest, highest)
    "reply_tokens": (256, 32, 1024),
    "rounds": (2, 1, 3),
    "timeout_seconds": (900, 60, 3600),
}
LOAD_TEST_LISTS = {"sizes": LOAD_TEST_SIZES, "last_sizes": ()}
LOADTEST_RESULT_BYTES = 256 * 1024
LOADTEST_RUNS_KEPT = 5  # for each model
LOADTEST_CANCEL_SECONDS = 10  # then the runner's process group is killed
LOADTEST_LINE_BYTES = 64 * 1024
LOADTEST_LOG_LINES = 50
LOADTEST_WAIT_SECONDS = 40  # longer than the runner waits for its server
CHAT_ONLY_SETTINGS = ("chat_max_reply_tokens", "chat_temperature", "chat_top_p")
PERFORMANCE_SETTINGS = ("performance_mode", "kv_bits", "kv_group_size", "prefill_step_size")


def _set_state(state, app_dir, loadtest_script, host=None, port=None):
    """Initialize module-level references to avoid circular imports."""
    global STATE, APP_DIR, LOADTEST_SCRIPT, HOST, PORT
    STATE = state
    APP_DIR = app_dir
    LOADTEST_SCRIPT = loadtest_script
    if host:
        HOST = host
    if port:
        PORT = port


def _loadtest_file() -> Path:
    return APP_DIR / "loadtest.json"


def _loadtest_pidfile() -> Path:
    return APP_DIR / "loadtest.pid"


def _loadtest_command() -> list[str]:
    return [sys.executable, str(LOADTEST_SCRIPT)]


def _loadtest_complain(message: str) -> None:
    if message not in STATE.loadtest_complaints:
        STATE.loadtest_complaints.add(message)
        _log_app("warning", message)


def _log_app(level: str, message: str, **fields) -> None:
    """Thin wrapper to call app.py's log_app."""
    # This will be imported from app.py at runtime
    pass


def _read_loadtest() -> list[dict]:
    """The stored runs, oldest first. Never raises."""
    try:
        raw = _read_small(_loadtest_file(), LOADTEST_RESULT_BYTES)
        runs = json.loads(raw.decode("utf-8"))["runs"]
        return [
            run
            for run in runs
            if isinstance(run, dict)
            and isinstance(run.get("id"), str)
            and isinstance(run.get("repo"), str)
            and isinstance(run.get("rows"), list)
            and all(isinstance(row, dict) for row in run["rows"])
        ]
    except FileNotFoundError:
        return []
    except Exception as exc:  # parsing can fail in more ways than ValueError
        _loadtest_complain(f"loadtest.json cannot be read ({type(exc).__name__})")
        return []


def _save_loadtest(record: dict) -> None:
    """Store one run, keeping the last few of each model and engine."""
    runs = _read_loadtest()
    for at, run in enumerate(runs):
        if run["id"] == record["id"]:
            runs[at] = record
            break
    else:
        runs.append(record)
    kept = loadtest_compare.trim_history(runs, LOADTEST_RUNS_KEPT)
    text = json.dumps({"runs": kept})
    while kept and len(text.encode("utf-8")) > LOADTEST_RESULT_BYTES:
        del kept[0]
        text = json.dumps({"runs": kept})
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        _write_private(_loadtest_file(), text)
    except OSError as exc:
        _loadtest_complain(f"loadtest.json cannot be written ({type(exc).__name__})")


def _stored_runs(repo: str) -> list[dict]:
    """The runs of ``repo``, with the last one from memory if it could not be stored."""
    runs = [run for run in _read_loadtest() if run["repo"] == repo]
    last = STATE.loadtest
    ended = last and not last["active"] and last["repo"] == repo
    if ended and all(run["id"] != last["record"]["id"] for run in runs):
        runs.append(last["record"])
    return runs


def _loadtest_fingerprint(repo: str, engine_id: str = "mlx",
                         server_settings_fn=None, _snapshot_dir_fn=None,
                         pkg_version_fn=None, hardware_fn=None,
                         performance_flags_fn=None) -> dict:
    """What a result depends on; the max context is left out, as each test sets its own."""
    unused = (*CHAT_ONLY_SETTINGS, "max_context_tokens")
    settings = {
        k: v
        for k, v in server_settings_fn([repo]).items()
        if k not in (*unused, *PERFORMANCE_SETTINGS)
    }
    engine = engines.get(engine_id)
    # Named only for another engine, so MLX results made before stay current.
    other = {"engine": engine.id, "engine_version": engine.version} if engine.direct else {}
    return {
        **other,
        "revision": _snapshot_dir_fn(repo).name,
        "mlx": pkg_version_fn("mlx"),
        "mlx_lm": pkg_version_fn("mlx-lm"),
        "ram_bytes": hardware_fn().get("ram_bytes"),
        # Standard adds nothing, so results made without a mode stay current.
        "settings": {**settings, **performance_flags_fn(repo)[0]},
    }


def _model_max_size(repo: str, _model_config_fn=None) -> int:
    limit = model_info.context_limit(_model_config_fn(repo))
    return min(limit or LOAD_TEST_SIZE_RANGE[1], LOAD_TEST_SIZE_RANGE[1])


def _offered_sizes(repo: str, values: dict, _model_config_fn=None) -> list[int]:
    """The saved sizes, and the model's own limit so that its top size can be picked."""
    sizes = values["sizes"]["value"]
    own = model_info.context_limit(_model_config_fn(repo))
    low, high = LOAD_TEST_SIZE_RANGE
    if own and low <= own <= high and own not in sizes:
        return sorted([*sizes, own])
    return list(sizes)


def _loadtest_blocked_locked(repo: str) -> str | None:
    """Why no load test of ``repo`` may start now. The caller holds ``STATE.lock``."""
    if STATE.testing():
        return "a load test is already running"
    if STATE.server_pending or STATE.server_proc is not None or _pid_alive(STATE.server_pid):
        return "stop the API server first"
    if STATE.install["running"]:
        return "an install is running"
    if STATE.downloads.get(repo, {}).get("status") == "running":
        return "the model is downloading"
    if repo in STATE.deleting:
        return "the model is being deleted"
    return None


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _read_small(path: Path, limit: int) -> bytes:
    """Read a small file; refuse anything larger."""
    with open(path, "rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        if size > limit:
            raise ValueError(f"file too large: {size} bytes")
        return handle.read()


def _write_private(path: Path, text: str) -> None:
    """Write text to path with user-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def _direct_test_launch(engine, repo: str, settings: dict,
                       _snapshot_dir_fn=None, _direct_settings_fn=None,
                       performance_flags_fn=None) -> tuple[list[str], dict, dict]:
    """``(command, runner environment, job fields)`` for a direct engine's test.

    The key travels only in the environment; the job file never holds it.
    """
    command = engine.command(
        engine.program(APP_DIR),
        _snapshot_dir_fn(repo),
        0,  # the runner puts a spare port here
        settings=_direct_settings_fn(settings),
        performance=performance_flags_fn(repo)[0],
        origins=f"http://{HOST}:{PORT}",
        anthropic=False,
    )
    root = APP_DIR / "engines" / engine.id / "run"
    key = engine.new_key()
    server_env = engine.environment(root, key)
    del server_env[engine.key_env]
    env = {
        **engine_runtime.minimal_environment(),
        "HF_HUB_OFFLINE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        engine.key_env: key,
    }
    fields = {
        "engine": engine.id,
        "key_env": engine.key_env,
        "server_env": server_env,
        "server_dir": str(root),
    }
    return command, env, fields


def _loadtest_job(
    repo: str,
    sizes: list[int],
    run_id: str,
    workdir: Path,
    engine_id: str = "mlx",
    thinking: bool | None = None,
    load_test_view_fn=None,
    server_settings_fn=None,
    _snapshot_dir_fn=None,
    _server_command_fn=None,
    _server_env_fn=None,
    _direct_test_launch_fn=None,
    performance_flags_fn=None,
) -> tuple[dict, dict]:
    """The runner's job and the environment its server inherits."""
    engine = engines.get(engine_id)
    values = {key: entry["value"] for key, entry in load_test_view_fn().items()}
    settings = server_settings_fn([repo])
    # The largest size asked for, plus room for its follow-up reply (a direct engine
    # is started with it as its max context).
    asked = {**settings, "max_context_tokens": max(sizes) + values["reply_tokens"]}
    fields = {}
    if engine.direct:
        command, env, fields = _direct_test_launch_fn(engine, repo, asked)
    else:
        command = _server_command_fn(repo, asked, 0, performance_flags_fn(repo)[0])
        env = _server_env_fn()
        env["PYTHONDONTWRITEBYTECODE"] = "1"  # nothing is written into the app bundle
    snapshot = _snapshot_dir_fn(repo)
    config = model_info.read_config(snapshot)
    if thinking is not None:
        fields["thinking"] = thinking
    job = {
        "run_id": run_id,
        "repo": repo,
        "sizes": sorted(sizes),
        **{key: values[key] for key in LOAD_TEST_NUMBERS},
        "context_limit": model_info.context_limit(config),
        "request_model": engine.request_model,
        "snapshot": str(snapshot),
        "command": command,
        "workdir": str(workdir),
        **fields,
    }
    return job, env


def start_loadtest(
    repo: str,
    sizes,
    engine_id: str = "mlx",
    thinking: bool | None = None,
    _complete_models_fn=None,
    _valid_sizes_fn=None,
    thinking_support_fn=None,
    _engine_refusal_fn=None,
    _loadtest_blocked_locked_fn=None,
    _loadtest_job_fn=None,
    _loadtest_command_fn=None,
    _write_loadtest_pidfile_fn=None,
    _save_loadtest_fn=None,
    _log_activity_fn=None,
    _log_app_fn=None,
    _watch_loadtest_fn=None,
    _model_max_size_fn=None,
    _loadtest_fingerprint_fn=None,
) -> tuple[int, dict]:
    """``(HTTP status, reply)``. Starts nothing while a server or other work runs."""
    engine = engines.get(engine_id)
    if engine is None or not engine.selectable:
        return 400, {"error": "that engine cannot be tested"}
    if repo not in _complete_models_fn():
        return 400, {"error": f"{repo} is not installed completely"}
    most = _model_max_size_fn(repo)
    if not _valid_sizes_fn(sizes, most):
        return 400, {
            "error": f"sizes: 1 to {LOAD_TEST_MAX_SIZES} different whole numbers "
            f"from {LOAD_TEST_SIZE_RANGE[0]} to {most}"
        }
    if thinking is not None and type(thinking) is not bool:
        return 400, {"error": "thinking must be true or false"}
    support = thinking_support_fn(repo)
    if thinking and not support["supported"]:
        return 400, {"error": support["reason"]}
    # Named in every request where the model has the switch; not given means on.
    thinking = thinking is not False if support["supported"] else None
    if engine.direct and (why := _engine_refusal_fn(engine.id, [repo], port_too=False)):
        return 409, {"error": why}
    run_id = secrets.token_hex(8)
    with STATE.server_lock:
        with STATE.lock:
            if blocked := _loadtest_blocked_locked_fn(repo):
                return 409, {"error": blocked}
            # No queued start or restore may follow.
            STATE.server_stops += 1
            STATE.server_fallback = None
            record = {
                "id": run_id,
                "repo": repo,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "running",
                "reason": "",
                "sizes": sorted(sizes),
                "rows": [],
            }
            if engine.direct:
                record["engine"] = engine.id
            if thinking is not None:
                record["thinking"] = thinking
            run = {"active": True, "repo": repo, "record": record, "status": "running"}
            run.update(progress={}, cancel=False, proc=None, server_pid=None)
            previous, STATE.loadtest = STATE.loadtest, run
        workdir = None
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            workdir = Path(tempfile.mkdtemp(prefix="loadtest-run-", dir=APP_DIR))
            job, env = _loadtest_job_fn(repo, sizes, run_id, workdir, engine.id, thinking)
            # ``python -m`` imports from the working directory, which the MLX server
            # inherits: a fresh private one, never wherever the app was started.
            where, after = {"cwd": str(workdir)}, "--max-tokens"
            if engine.direct:
                where = {"cwd": job["server_dir"]}
                run["pids"] = {"repo": repo, "engine": engine.id, "snapshot": job["snapshot"]}
            record.update(
                fingerprint=_loadtest_fingerprint_fn(repo, engine.id),
                flags=job["command"][
                    job["command"].index("--port") + 2
                    if engine.direct
                    else job["command"].index(after) :
                ],
                values={key: job[key] for key in LOAD_TEST_NUMBERS},
            )
            with open(workdir / "runner.log", "wb") as errors:
                proc = subprocess.Popen(
                    _loadtest_command_fn(),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=errors,
                    text=True,
                    env=env,
                    start_new_session=True,
                    **where,
                )
            run["proc"] = proc
            _write_loadtest_pidfile_fn(run, runner=proc.pid)
            proc.stdin.write(json.dumps(job) + "\n")
            proc.stdin.flush()
        except Exception as exc:
            if run["proc"]:
                _kill_runner(run["proc"])
            if workdir:
                shutil.rmtree(workdir, ignore_errors=True)
            _loadtest_pidfile().unlink(missing_ok=True)
            STATE.loadtest = previous
            _log_app_fn("error", "load test failed to start", repo=repo, error=repr(exc)[:500])
            return 500, {"error": f"the load test could not start ({type(exc).__name__})"}
    _save_loadtest_fn(record)
    _log_activity_fn("loadtest", repo, "running", f"load test started: {record['sizes']}")
    run["thread"] = threading.Thread(target=_watch_loadtest_fn, args=(run, workdir), daemon=True)
    run["thread"].start()
    return 200, {"ok": True, "run_id": run_id}


def _write_loadtest_pidfile(run: dict, **pids) -> None:
    """Who to end if this app dies: each pid with its start time."""
    saved = run.setdefault("pids", {"repo": run["repo"]})
    for name, pid in pids.items():
        saved[name], saved[f"{name}_started"] = pid, _ps_field(pid, "lstart")
    with contextlib.suppress(OSError):
        _write_private(_loadtest_pidfile(), json.dumps(saved))


def _ps_field(pid: int, field: str) -> str:
    """One field of one process from ``ps``; empty when the process is gone."""
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", field],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0:
            return ""
        return result.stdout.strip()
    except (subprocess.TimeoutExpired, OSError):
        return ""


def _loadtest_event(run: dict, event: dict) -> None:
    record, kind = run["record"], event.get("event")
    if kind == "progress":
        fields = {key: value for key, value in event.items() if key != "event"}
        last = run["progress"]
        if fields.get("size") == last.get("size"):
            fields = {**last, **fields}
            if "done" not in event and "step" in event:
                fields.pop("done", None)
                fields.pop("total", None)
        run["progress"] = fields
    elif kind == "server" and type(event.get("pid")) is int:
        run["server_pid"] = event["pid"]
        _write_loadtest_pidfile(run, server=event["pid"])
    elif kind == "row" and isinstance(event.get("row"), dict):
        record["rows"] = [*record["rows"], event["row"]]
        _save_loadtest(record)
    elif kind == "done":
        record["status"] = str(event.get("status"))
        record["reason"] = str(event.get("reason") or "")[:500]


def _log_tail(path: Path) -> list[str]:
    try:
        with open(path, "rb") as handle:
            handle.seek(max(0, os.fstat(handle.fileno()).st_size - 64 * 1024))
            text = handle.read().decode("utf-8", "replace")
    except OSError:
        return []
    return text.splitlines()[-LOADTEST_LOG_LINES:]


def _watch_loadtest(run: dict, workdir: Path) -> None:
    """Follow the runner to its end, then remove its files."""
    proc, record = run["proc"], run["record"]
    try:
        while line := proc.stdout.readline(LOADTEST_LINE_BYTES):
            try:
                _loadtest_event(run, json.loads(line))
            except Exception as exc:  # one bad line must not end the watch
                _log_app("warning", "load test: unusable event", error=type(exc).__name__)
        proc.wait(timeout=LOADTEST_WAIT_SECONDS)
    except Exception as exc:
        _log_app("error", "load test watch failed", error=repr(exc)[:300])
    finally:
        _kill_runner(proc)
        # The server does not exit by itself when the runner is gone.
        _end_test_server(run.get("pids", {}))
        if record["status"] == "running":
            if run["cancel"]:
                record["status"], record["reason"] = "cancelled", "cancelled by you"
            else:
                record["status"] = "failed"
                record["reason"] = "the test runner stopped unexpectedly"
        if record["status"] == "failed":
            lines = _log_tail(workdir / "runner.log") + _log_tail(workdir / "server.log")
            _log_app(
                "error",
                "load test failed",
                repo=record["repo"],
                reason=record["reason"],
                log=lines[-LOADTEST_LOG_LINES:],
            )
        shutil.rmtree(workdir, ignore_errors=True)
        _loadtest_pidfile().unlink(missing_ok=True)
        _save_loadtest(record)
        _log_activity("loadtest", record["repo"], record["status"], record["reason"])
        with STATE.lock:
            run["status"], run["active"] = record["status"], False


def _log_activity(action: str, model: str, status: str, detail: str) -> None:
    """Thin wrapper to call app.py's log_activity."""
    pass


def _kill_runner(proc: subprocess.Popen) -> None:
    """End the runner's process group; the watcher then ends its test server."""
    if proc.poll() is None:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait(timeout=5)


def cancel_loadtest() -> bool:
    """Ask the runner to stop; False when no test runs."""
    with STATE.lock:
        run = STATE.loadtest
        if not (run and run["active"] and run["proc"]):
            return False
        run["cancel"], run["status"] = True, "cancelling"
    proc = run["proc"]
    with contextlib.suppress(OSError, ValueError):
        proc.stdin.write("cancel\n")
        proc.stdin.flush()
    timer = threading.Timer(LOADTEST_CANCEL_SECONDS, _kill_runner, args=(proc,))
    timer.daemon = True
    timer.start()
    return True


def shutdown_loadtest() -> None:
    """Quitting the app: end the test and wait until its files are cleared."""
    if not cancel_loadtest():
        return
    run = STATE.loadtest
    if thread := run.get("thread"):
        thread.join(timeout=LOADTEST_CANCEL_SECONDS)
        _kill_runner(run["proc"])
        thread.join(timeout=5)


def _end_left(saved: dict, name: str, marks: tuple[str, ...]) -> None:
    """Kill the process stored as ``name``, only while it is still the one we started."""
    pid, started = saved.get(name), saved.get(f"{name}_started")
    if type(pid) is not int or not started or not _pid_alive(pid):
        return
    command = f"{_ps_field(pid, 'command')} "
    if _ps_field(pid, "lstart") == started and all(mark in command for mark in marks):
        with contextlib.suppress(OSError):
            if os.getpgid(pid) == pid:
                os.killpg(pid, signal.SIGKILL)
            else:
                os.kill(pid, signal.SIGKILL)
        _log_app("info", "ended a left over load test process", pid=pid, kind=name)


def _end_test_server(saved: dict) -> None:
    """End a load test's server, if one is left: it does not exit when the runner is gone."""
    engine = engines.get(saved.get("engine"))
    if engine is not None and engine.direct:
        marks = (engine.identity(saved.get("snapshot")),)
    else:
        repo = saved.get("repo")
        marks = tuple(
            f"{start} --model {repo} --host " for start in (" -m mlx_lm server", OLD_WRAPPER)
        )
    for mark in marks:
        _end_left(saved, "server", (mark,))


def restore_loadtest() -> None:
    """Clear what a killed app left: end only processes that are still ours."""
    try:
        saved = json.loads(_read_small(_loadtest_pidfile(), 4096))
        saved["repo"]
    except Exception:  # missing or unusable: nothing is signalled
        saved = {}
    _end_left(saved, "runner", (str(LOADTEST_SCRIPT),))
    _end_test_server(saved)
    for record in _read_loadtest():
        if record.get("status") == "running":
            record["status"] = "interrupted"
            record["reason"] = "MLX Studio stopped during the test"
            _save_loadtest(record)
    for left in APP_DIR.glob("loadtest-run-*"):
        if left.is_dir() and not left.is_symlink():
            shutil.rmtree(left, ignore_errors=True)
    with contextlib.suppress(OSError):
        _loadtest_pidfile().unlink(missing_ok=True)


def loadtest_summary() -> dict | None:
    """The short form for polling."""
    run = STATE.loadtest
    if not run:
        return None
    record = run["record"]
    return {
        **run["progress"],
        "active": run["active"],
        "repo": run["repo"],
        "run_id": record["id"],
        "status": run["status"],
        "reason": record["reason"],
    }


def loadtest_view(repo: str, load_test_view_fn=None, _model_max_size_fn=None,
                 _loadtest_blocked_locked_fn=None, _stored_runs_fn=None,
                 _offered_sizes_fn=None, thinking_support_fn=None,
                 _loadtest_fingerprint_fn=None) -> dict:
    """The Load Test page for ``repo``."""
    current = functools.cache(lambda engine: _loadtest_fingerprint_fn(repo, engine))
    most = _model_max_size_fn(repo)
    values = load_test_view_fn()
    with STATE.lock:
        blocked = _loadtest_blocked_locked_fn(repo)
    run = STATE.loadtest
    return {
        "repo": repo,
        "status": loadtest_summary(),
        "rows": list(run["record"]["rows"]) if run and run["repo"] == repo else [],
        "results": [
            {**record, "stale": record.get("fingerprint") != current(record.get("engine", "mlx"))}
            for record in _stored_runs_fn(repo)
        ],
        "sizes": {
            "min": LOAD_TEST_SIZE_RANGE[0],
            "max": most,
            "offered": [
                {"size": size, "allowed": size <= most} for size in _offered_sizes_fn(repo, values)
            ],
        },
        "load_test": values,
        "thinking": thinking_support_fn(repo),
        "blocked": blocked,
        "compare": loadtest_compare.side_by_side(_stored_runs_fn(repo), repo),
    }