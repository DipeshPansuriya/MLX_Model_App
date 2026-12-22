"""Row 2580: the CodeQL workflow reports the check names the branch ruleset requires."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ["python", "javascript-typescript", "actions", "c-cpp"]


def _workflow() -> str:
    return (ROOT / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8")


def _has_paths_filter(text: str) -> bool:
    """True if a `paths` or `paths-ignore` key appears outside a comment.

    Read as text: CI installs only pytest, and PyYAML reads the key `on` as True.
    """
    code = re.sub(r"(?m)(^|\s)#.*$", "", text)
    return re.search(r"""(?<![\w-])["']?paths(-ignore)?["']?\s*:""", code) is not None


def test_the_job_names_are_the_required_checks():
    text = _workflow()
    assert "\n    name: Analyze (${{ matrix.language }})\n" in text
    assert f"language: [{', '.join(LANGUAGES)}]\n" in text


def test_it_runs_on_every_pull_request_so_a_required_check_always_reports():
    text = _workflow()
    for trigger in ("\n  pull_request:\n", "\n  push:\n    branches: [main]\n", "\n  schedule:\n"):
        assert trigger in text
    assert not _has_paths_filter(text)


@pytest.mark.parametrize(
    "added",
    [
        "    paths: ['**.py']\n",
        "    paths-ignore:\n      - 'docs/**'\n",
        "    'paths':\n      - 'ui/**'\n",
    ],
)
@pytest.mark.parametrize("trigger", ["push", "pull_request"])
def test_the_paths_filter_check_catches_a_filter(trigger, added):
    head = f"  {trigger}:\n    branches: [main]\n"
    text = _workflow().replace(head, head + added)
    assert text != _workflow()
    assert _has_paths_filter(text)


def test_the_paths_filter_check_catches_the_inline_form():
    head = "  pull_request:\n    branches: [main]\n"
    text = _workflow().replace(head, "  pull_request: {branches: [main], paths: [a]}\n")
    assert text != _workflow()
    assert _has_paths_filter(text)


def test_nothing_is_built_and_only_the_job_may_write_results():
    text = _workflow()
    assert "build-mode: none" in text
    assert "\npermissions:\n  contents: read\n\n" in text
    assert text.count("security-events: write") == 1
    uses = re.findall(r"uses: (\S+)", text)
    assert uses
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", item) for item in uses)
