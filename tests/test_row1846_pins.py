"""Row 1846: the app pin set moves as one human-owned change, the OptiQ lock stays put."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

import optiq_engine

ROOT = Path(__file__).resolve().parent.parent
APP_PINS = {"mlx": "0.32.5", "mlx-lm": "0.32.2", "huggingface-hub": "2.8.0"}
OLD = {
    "mlx": "0.32.4",
    "huggingface-hub": "2.4.0",
    "huggingface-hub (before the 2.6.0 move)": "2.5.0",
    "transformers": "5.24.1",
    "huggingface-hub (before the 2.8.0 move)": "2.6.0",
    "transformers (before the 5.27.1 move)": "5.26.0",
}
# Current-state documents. The CHANGELOG keeps older releases as written.
DOCS = [
    "README.md",
    "docs/PRD.md",
    "docs/RUNBOOK.md",
    "docs/DEPLOYMENT.md",
    "docs/DESIGN.md",
    "docs/SECURITY-AUDIT.md",
    "docs/diagrams/state-model.md",
    "docs/diagrams/update-decision.md",
]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_the_app_pins_are_the_reviewed_set(app_module):
    assert app_module.PINNED_PACKAGES == APP_PINS


def test_requirements_carry_the_same_pins_and_the_audit_pins():
    text = _read("requirements.txt")
    for name, version in APP_PINS.items():
        assert f"\n{name}=={version}\n" in text
    assert "\ntransformers==5.27.1\n" in text
    assert "\ntokenizers==0.23.3\n" in text


@pytest.mark.parametrize("path", DOCS)
def test_current_docs_state_no_old_pin(path):
    text = _read(path)
    for name, version in OLD.items():
        assert version not in text, f"{path} still names {name} {version}"


def test_the_docs_name_the_new_pins():
    assert "0.32.5" in _read("docs/RUNBOOK.md")
    assert "2.8.0" in _read("docs/RUNBOOK.md")
    assert "0.32.5" in _read("docs/DEPLOYMENT.md")
    assert "2.8.0" in _read("README.md")


def test_the_optiq_lock_is_left_at_its_reviewed_release():
    lock = ROOT / "packaging" / "optiq-lock.txt"
    assert hashlib.sha256(lock.read_bytes()).hexdigest() == optiq_engine.LOCK_SHA256
    text = lock.read_text(encoding="utf-8")
    assert "\nmlx==0.32.4 " in text
    assert "\nmlx-metal==0.32.4 " in text


class TestDependabotConfig:
    text = _read(".github/dependabot.yml")

    def test_the_lock_is_not_offered_to_dependabot(self):
        assert re.search(r"exclude-paths:\s*\n\s*- \"packaging/optiq-lock\.txt\"", self.text)

    def test_pins_that_move_together_are_grouped(self):
        assert re.search(
            r"mlx-runtime:\s*\n\s*patterns:\s*\n\s*- \"mlx\"\s*\n\s*- \"mlx-\*\"", self.text
        )
        for name in ("huggingface-hub", "transformers", "tokenizers", "safetensors"):
            assert f'- "{name}"' in self.text

    def test_the_stale_no_requirements_file_comment_is_gone(self):
        assert "no requirements file" not in self.text
