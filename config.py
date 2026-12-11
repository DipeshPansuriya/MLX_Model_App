"""Configuration constants and settings for MLX Studio."""

from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path


def _hf_cache_dir() -> Path:
    """Where huggingface_hub, and so mlx_lm, keeps models (HF_HOME, HF_HUB_CACHE)."""
    try:
        from huggingface_hub import constants

        return Path(constants.HF_HUB_CACHE)
    except (ImportError, AttributeError):
        # Not installed yet (first run): follow the library's own lookup order.
        home = os.environ.get("HF_HOME") or os.path.join(
            os.environ.get("XDG_CACHE_HOME") or "~/.cache", "huggingface"
        )
        hub = (
            os.environ.get("HF_HUB_CACHE")
            or os.environ.get("HUGGINGFACE_HUB_CACHE")
            or os.path.join(home, "hub")
        )
        return Path(os.path.expandvars(os.path.expanduser(hub)))


APP_NAME = "MLX Studio"
APP_VERSION = "2.0.14"
APP_UPDATE_URL = os.environ.get("MLX_STUDIO_UPDATE_URL", "").strip()

HF_ORG = "mlx-community"

CACHE_DIR = _hf_cache_dir()
APP_DIR = Path.home() / ".mlx_studio"
LOG_DIR = APP_DIR / "logs"
ACTIVITY_LOG = LOG_DIR / "activity.log"
APP_LOG = LOG_DIR / "app.log"
SERVER_LOG = LOG_DIR / "server.log"
UI_DIR = Path(__file__).resolve().parent / "ui"
# The API server starts through this wrapper, which checks every request.
# The command line of a server an older build started behind its own wrapper script:
# such a server is still recognised, so it can be adopted and stopped.
OLD_WRAPPER = "/mlx_guard.py"
LOADTEST_SCRIPT = Path(__file__).resolve().parent / "mlx_loadtest.py"
# The .app keeps this next to app.py, in Contents/Resources.
APP_ICON = Path(__file__).resolve().parent / "AppIcon.icns"

# Rotation keeps the folder small enough to attach to a GitHub issue.
LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_BACKUPS = 3
LOG_LOCK = threading.Lock()


class ConnectionRun:
    """One Test Connection at work, then its answer."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.code, self.answer = 500, {"error": "The test failed. Press Test Connection again."}


HOST = "127.0.0.1"
PORT = 28417  # the app's own page; a port other tools rarely use
SERVER_PORT = 8080
# Chat asks the running API server with these settings.
CHAT_SETTINGS = {"max_tokens": 2048, "temperature": 0.7, "top_p": 0.95}
CHAT_CONNECT_SECONDS = 5
CHAT_BEAT_SECONDS = 1.0  # how often a silent wait is reported to the browser
CHAT_LINE_BYTES = 1024 * 1024
CHAT_ERROR_BYTES = 64 * 1024
CHAT_CUT_SHORT = "The API server stopped before the reply finished. Check the API Server page."
CHAT_EMPTY_RESPONSE = (
    "The model returned no content. The request may have been too complex or hit a limit."
)
CHAT_STREAM_TIMEOUT_SECONDS = 300  # 5 minutes: generous but not infinite
CHAT_RETRY_ATTEMPTS = 3
CHAT_RETRY_DELAY_BASE = 0.5  # exponential backoff: 0.5s, 1s, 2s
CONNECTION_TEST_SECONDS = 90  # for each of the two requests of Test Connection
CONNECTION_TEST_LOCK = threading.Lock()
# One request is held no longer than this: the window's fetch gives up near 60 s.
CONNECTION_TEST_HOLD_SECONDS = 20
CONNECTION_TEST_RUNS: list[ConnectionRun] = []  # only the latest one
CONNECTION_TEST_RUN_LOCK = threading.Lock()
AUTOSTART_LOCK = threading.Lock()  # one change of the start-at-login files at a time
AUTOSTART_PATHS = ("/api/autostart", "/api/autostart/default", "/api/autostart/clear")
# mlx_lm cuts replies at 512 tokens when a client sends no max_tokens.
SERVER_MAX_TOKENS = 8192
# Limits for reading server.last.json: far above two real model ids.
LAST_MODELS_MAX_BYTES = 4096
MODEL_NAME_MAX = 200
# The limits the user may set in settings.json: (lowest, highest). A key that is
# absent keeps the built-in rule. Ports, hosts, the token, Origin/CSP checks and
# paths are deliberately not here.
SETTINGS = {
    "max_context_tokens": (4096, 100_000_000),  # OptiQ only: mlx_lm has no such flag
    "server_max_reply_tokens": (64, 131072),
    "chat_max_reply_tokens": (64, 131072),
    "prompt_cache_size": (1, 100),
    "prompt_cache_bytes": (100_000_000, 100_000_000_000),
    "chat_temperature": (0, 2),
    "chat_top_p": (0.05, 1),
    "server_reasoning": ("on", "off"),  # unset: the model's own default
    # (first, last) of CHOICE_SETTINGS; the read step is model_info.PREFILL_RANGE.
    "performance_mode": ("standard", "advanced"),
    "kv_bits": (4, 8),
    "kv_group_size": (32, 128),
    "prefill_step_size": (64, 2048),
}
# These take one of the listed values only (see model_info.KV_BITS, KV_GROUPS).
CHOICE_SETTINGS = {
    "server_reasoning": ("on", "off"),
    "performance_mode": ("standard", "save_memory", "advanced"),
    "kv_bits": (4, 8),
    "kv_group_size": (32, 64, 128),
}
# mlx_lm's own flags. Advanced passes the set ones; they are never merged by "lower".
PERFORMANCE_FLAGS = ("kv_bits", "kv_group_size", "prefill_step_size")
PERFORMANCE_SETTINGS = ("performance_mode", *PERFORMANCE_FLAGS)
# What "Save memory" passes: the pair measured on one model and one Mac.
SAVE_MEMORY_FLAGS = {"kv_bits": 8, "prefill_step_size": 256}
# These take decimals; every other key takes whole numbers.
DECIMAL_SETTINGS = ("chat_temperature", "chat_top_p")
# Sent with each Chat request, so a change needs no server restart.
CHAT_ONLY_SETTINGS = ("chat_max_reply_tokens", *DECIMAL_SETTINGS)
# The "load_test" block of settings.json. The offered sizes are only test sizes, none
# of them a chosen limit.
LOAD_TEST_SIZES = tuple(4096 << step for step in range(9))  # 4096 to 1,048,576
LOAD_TEST_SIZE_RANGE = (4096, 100_000_000)
LOAD_TEST_MAX_SIZES = 12  # every offered size and a few typed ones
LOAD_TEST_NUMBERS = {  # key: (default, lowest, highest)
    "reply_tokens": (256, 32, 1024),
    "rounds": (2, 1, 3),
    "timeout_seconds": (900, 60, 3600),
}
LOAD_TEST_LISTS = {"sizes": LOAD_TEST_SIZES, "last_sizes": ()}
LOADTEST_RESULT_BYTES = 256 * 1024
TEMPLATE_BYTES = 8 * 1024 * 1024
LOADTEST_RUNS_KEPT = 5  # for each model
LOADTEST_CANCEL_SECONDS = 10  # then the runner's process group is killed
LOADTEST_LINE_BYTES = 64 * 1024
LOADTEST_LOG_LINES = 50
LOADTEST_WAIT_SECONDS = 40  # longer than the runner waits for its server
# The keys a model may override under "models".
MODEL_SETTINGS = tuple(SETTINGS)
SETTINGS_MAX_BYTES = 64 * 1024
# The ``ui`` block of settings.json: what the screens remember.
UI_CHOICES = {
    "theme": ("system", "light", "dark"),
    "save_history": ("on", "off"),
    "font_size": ("small", "default", "large", "larger"),
    "preload_last": ("on", "off"),
}
UI_DEFAULTS = {
    "theme": "system",
    "save_history": "on",
    "font_size": "default",
    "preload_last": "off",
}
# The native window behind the page: the same as --bg in ui/style.css.
WINDOW_BACKGROUNDS = {"light": "#f9f9f9", "dark": "#121212"}
SETTINGS_LOCK = threading.Lock()
# How long a server may take to report ready. After it the app stops the server, and
# a server that this one replaced is started again.
START_WATCH_SECONDS = 600
# Versions verified for this release (mirrors requirements.txt).
PINNED_PACKAGES = {"mlx": "0.32.5", "mlx-lm": "0.32.2", "huggingface-hub": "2.6.0"}

# New on every launch. Handed to our own window in the URL fragment, never served,
# so an /api request carrying it came from our own UI.
API_TOKEN = secrets.token_urlsafe(32)
TOKEN_HEADER = "X-MLX-Token"  # noqa: S105 - a header name, not a secret
# A second launch is a different process and cannot know the token. Raising the
# window changes no data, and the Host, Origin and JSON checks still apply.
TOKEN_EXEMPT = frozenset({"/api/focus"})
# It asks this first, to learn that we are here. The reply is only the version.
OPEN_GETS = frozenset({"/api/ping"})
BAD_TOKEN = "invalid session token; open MLX Studio again from its icon"  # noqa: S105
# Browser mode: a second launch opens a new tab, no more often than this.
REOPEN_SECONDS = 3.0
REOPEN_LOCK = threading.Lock()

# Scripts run only from files this server sends: no inline script, handler or
# eval, so a missed escape in the UI cannot run code. The style hash is the
# <style> pywebview 6.2.1 adds to turn text selection off; style attributes are
# for the download progress bar; data: is the empty favicon.
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'sha256-RoIvEyQwR8x7XAq0wvZTfMiswRYjOD0c8DenZVf2Kss='",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    )
)


def _build_static_allowlist(root: Path) -> dict[str, Path]:
    """Map relative posix path -> absolute file, for files under root only."""
    allowed: dict[str, Path] = {}
    if not root.is_dir():
        return allowed
    resolved_root = root.resolve()
    for entry in resolved_root.rglob("*"):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in {".html", ".css", ".js", ".svg", ".png", ".ico"}:
            continue
        allowed[entry.relative_to(resolved_root).as_posix()] = entry
    return allowed


STATIC_FILES = _build_static_allowlist(UI_DIR)

# Create directories with owner-only permissions.
APP_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
