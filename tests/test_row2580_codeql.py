"""Row 2580: the CodeQL workflow reports the check names the branch ruleset requires."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ["python", "javascript-typescript", "actions", "c-cpp"]


def _workflow() -> str:
    return (ROOT / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8")


def test_the_job_names_are_the_required_checks():
    text = _workflow()
    assert "\n    name: Analyze (${{ matrix.language }})\n" in text
    assert f"language: [{', '.join(LANGUAGES)}]\n" in text


def test_it_runs_on_every_pull_request_so_a_required_check_always_reports():
    text = _workflow()
    for trigger in ("\n  pull_request:\n", "\n  push:\n    branches: [main]\n", "\n  schedule:\n"):
        assert trigger in text
    # The workflow must not have a paths filter (check for YAML key, not the word in comments).
    import yaml
    workflow = yaml.safe_load(text)
    if "on" in workflow:
        for trigger in workflow["on"].values():
            if isinstance(trigger, dict):
                assert "paths" not in trigger


def test_nothing_is_built_and_only_the_job_may_write_results():
    text = _workflow()
    assert "build-mode: none" in text
    assert "\npermissions:\n  contents: read\n\n" in text
    assert text.count("security-events: write") == 1
    uses = re.findall(r"uses: (\S+)", text)
    assert uses
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", item) for item in uses)
