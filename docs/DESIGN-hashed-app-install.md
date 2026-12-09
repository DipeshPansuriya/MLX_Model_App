# Design note: hash-checked install of the app's MLX packages (row 1875, finding 2)

Status: not built. Decision recorded; nothing here changes the code.

## The gap
Setup runs `pip install --upgrade mlx==.. mlx-lm==.. huggingface-hub==..`
(`feature_routes.py:71-72`, specs from `app.install_specs`, pins in `app.PINNED_PACKAGES`)
with the user's own interpreter. The three direct packages are exact, but their
dependencies (transformers, tokenizers, numpy, safetensors) float to the latest release,
and no hash is checked. The OptiQ path is the model to copy: its own venv,
`--isolated --require-hashes --no-deps --only-binary=:all:`, and a lock whose SHA-256 is
checked first (`optiq_engine.py:144`, `packaging/optiq-lock.txt`, `LOCK_SHA256`).

## Why it was not done as a small change
- `--isolated` (or `PIP_CONFIG_FILE=/dev/null`) makes pip ignore the user's `pip.conf` and
  `PIP_*` variables. Users behind a proxy or a private index would stop being able to
  install. The OptiQ venv can afford this; the user's own interpreter cannot.
- `-c requirements.txt` fails when a newer release is already installed, because
  `install_specs` deliberately never downgrades. The two rules conflict.
- `--require-hashes` needs every wheel hash for every Python the user may run (cp312 to
  cp315, arm64). One lock per interpreter tag, or a managed interpreter.
- The pin set already lives in three places (`app.py:202`, `requirements.txt`, the docs) and
  moves with PR #40. A fourth copy (the lock) would be worse. This row also stays off the
  pin set, by instruction.

## Recommended path (three steps, each its own row)
1. One source for the pins: `app.PINNED_PACKAGES` reads `requirements.txt` (the test
   tripwire in `tests/test_row1846_pins.py`, from PR #40, then derives from it).
2. Ship `packaging/mlx-lock.txt` made with `pip-compile --generate-hashes` for macOS arm64,
   gated by a `LOCK_SHA256` constant exactly like OptiQ's.
3. Install it into an app-owned venv (as `optiq_engine.install` does) with
   `--isolated --require-hashes --no-deps --only-binary=:all:`. A newer package in the
   user's own interpreter is then irrelevant, so the no-downgrade rule is not needed.

Cost: about one day, plus a release. Risk: moves the MLX engine out of the user's
interpreter, which changes how `mlx_lm` is launched. Needs a design pass (mahesh-architect)
before building. Until then the residual risk stays listed in `docs/SECURITY.md`.
