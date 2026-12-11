"""Row 2042: draft models (DFlash2, speculative decoding) cannot be deleted from the UI.

A draft model is not a standalone model, so the Delete button is hidden for
repos whose name contains "dflash" or "draft" (case-insensitive). Normal
models keep their Delete button on both the Models page and the Downloads page.
"""

from __future__ import annotations

import re

from test_ui_behaviour import needs_node, run

# A walk over DOM-built nodes: the stub keeps children, text and listeners.
WALK = """
const walk = (n, out = []) => { out.push(n); (n.children || []).forEach((c) => walk(c, out)); return out; };
const go = (s) => { state.snapshot = s; render(s); };
const finds = (root, repo) => walk(root)
  .filter((n) => n.dataset?.act === "delete" && n.dataset?.repo === repo).length;
"""

DRAFT_MODELS = [
    "incoai/Qwen4-35B-A3B-DFlash2",
    "org/draft-model",
    "org/some-DRAFT-thing",
]
NORMAL_MODELS = ["org/custom", "mlx-community/Qwen3-4B-4bit"]


def _model_js(repo):
    """Build a snap() call with one model for the given repo."""
    return (
        f" render(snap({{ models: [{{ repo: '{repo}', path: '/p',"
        f" size_h: '1 GB', complete: true }}] }}));"
        f" return html('#modelCards');"
    )


@needs_node
class TestDraftDeleteHidden:
    def test_draft_model_card_has_no_delete_button(self, tmp_path):
        for repo in DRAFT_MODELS:
            out = run(tmp_path, _model_js(repo))
            assert 'data-act="delete"' not in out, f"Delete button shown for draft {repo}"
            assert 'data-act="reveal"' in out, f"Reveal button missing for {repo}"

    def test_normal_model_card_keeps_delete_button(self, tmp_path):
        out = run(tmp_path, " render(snap()); return html('#modelCards');")
        # The default snap() has org/custom and org/other, both normal.
        assert out.count('data-act="delete"') >= 2

    def test_mixed_models_show_delete_only_for_normal(self, tmp_path):
        draft = DRAFT_MODELS[0]
        normal = NORMAL_MODELS[0]
        scenario = (
            f" render(snap({{ models: ["
            f" {{ repo: '{draft}', path: '/p1', size_h: '1 GB', complete: true }},"
            f" {{ repo: '{normal}', path: '/p2', size_h: '2 GB', complete: true }},"
            f" ] }})); return html('#modelCards');"
        )
        out = run(tmp_path, scenario)
        assert f'data-repo="{draft}"' in out
        assert f'data-repo="{normal}"' in out
        delete_count = out.count('data-act="delete"')
        assert delete_count == 1, f"Expected 1 delete button (normal only), got {delete_count}"

    def test_draft_model_downloads_page_has_no_delete(self, tmp_path):
        repo = DRAFT_MODELS[0]
        out = run(
            tmp_path,
            WALK
            + f"""
          const m = {{ repo: "{repo}", path: "/p", size_h: "1 GB", complete: true }};
          go(snap({{ models: [m] }}));
          return finds(document.querySelector("#downloadDone"), "{repo}");""",
        )
        assert out == 0, f"Delete button shown on downloads page for draft {repo}"

    def test_normal_model_downloads_page_keeps_delete(self, tmp_path):
        repo = NORMAL_MODELS[0]
        out = run(
            tmp_path,
            WALK
            + f"""
          const m = {{ repo: "{repo}", path: "/p", size_h: "1 GB", complete: true }};
          go(snap({{ models: [m] }}));
          return finds(document.querySelector("#downloadDone"), "{repo}");""",
        )
        assert out == 1, f"Delete button missing on downloads page for normal {repo}"


class TestSourceHasCheck:
    def test_models_js_has_draft_model_check(self):
        text = (
            __import__("pathlib").Path(__file__).resolve().parent.parent / "ui" / "models.js"
        ).read_text("utf-8")
        assert "isDraftModel" in text, "isDraftModel helper not found in models.js"
        assert "dflash" in text.lower(), "No dflash pattern check found"
        assert "draft" in text.lower(), "No draft pattern check found"