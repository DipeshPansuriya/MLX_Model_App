"""Row 1844, group 1: the Downloads page (stat tiles, search and filter, progress rows)."""

from __future__ import annotations

import re
from pathlib import Path

from test_ui_behaviour import needs_node, run

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "ui" / "index.html").read_text("utf-8")

# A walk over DOM-built nodes: the stub keeps children, text and listeners.
WALK = """
const walk = (n, out = []) => { out.push(n); (n.children || []).forEach((c) => walk(c, out)); return out; };
const go = (s) => { state.snapshot = s; render(s); };
const words = (n) => walk(n).map((x) => x._text || "").join(" ");
"""


class TestBackend:
    def test_snapshot_reports_free_disk_space(self, app_module):
        disk = app_module.STATE.snapshot()["disk"]
        assert isinstance(disk["free"], int) and disk["free"] > 0
        assert disk["free_h"].endswith(("MB", "GB", "TB", "KB"))

    def test_download_entry_carries_bytes(self, app_module):
        app_module._set_download("org/m", "running", "x", 40, 400, 1000)
        entry = app_module.STATE.snapshot()["downloads"][0]
        assert (entry["done_bytes"], entry["total_bytes"]) == (400, 1000)

    def test_old_calls_without_bytes_still_work(self, app_module):
        app_module._set_download("org/m", "success", "complete", 100)
        entry = app_module.STATE.snapshot()["downloads"][0]
        assert entry["pct"] == 100 and entry["done_bytes"] is None


class TestPage:
    def test_has_its_own_view_and_sidebar_rows(self):
        assert 'id="view-downloads"' in HTML
        assert 'data-view="downloads"' in HTML
        assert 'data-view="engines"' in HTML
        assert 'id="navDownloads"' not in HTML  # the old side row is now a page row
        for element_id in ("dlTiles", "dlSearch", "dlFilter", "downloadCards", "downloadDone"):
            assert f'id="{element_id}"' in HTML

    def test_discovery_page_no_longer_holds_the_download_list(self):
        start = HTML.index('id="view-download"')
        end = HTML.index("</section>", start)
        assert 'id="downloadCards"' not in HTML[start:end]

    def test_ids_are_unique(self):
        ids = re.findall(r'\bid="([^"]+)"', HTML)
        assert len(ids) == len(set(ids))


@needs_node
class TestScript:
    def test_tiles_show_used_count_and_free(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          const models = [{ repo: "org/custom", path: "/c", size: 4509715660, size_h: "4.2 GB", complete: true },
                          { repo: "org/other", path: "/o", size: 1073741824, size_h: "1.0 GB", complete: true }];
          go(snap({ models, disk: { free: 5e9, free_h: "4.7 GB" } }));
          return words(document.querySelector("#dlTiles"));""",
        )
        assert "5.2 GB" in out and "2" in out and "4.7 GB" in out

    def test_running_row_shows_percent_bytes_and_cancel(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          const d = { repo: "org/big", status: "running", detail: "d", pct: 40,
                      done_bytes: 400e6, total_bytes: 1e9 };
          go(snap({ downloads: [d] }));
          return document.querySelector("#downloadCards").children[0].innerHTML;""",
        )
        assert "40%" in out and "381.5 MB of 953.7 MB" in out
        assert 'data-cancel="org/big"' in out and 'aria-valuenow="40"' in out

    def test_search_hides_other_rows(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          go(snap());
          document.querySelector("#dlSearch").value = "other";
          document.querySelector("#dlSearch").listeners.input({ type: "input" });
          return words(document.querySelector("#downloadDone"));""",
        )
        assert "other" in out and "custom" not in out

    def test_done_row_has_size_and_delete(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          go(snap());
          const row = document.querySelector("#downloadDone").children[0];
          return { text: words(row),
                   del: walk(row).some((n) => n.dataset?.act === "delete" && n.dataset.repo === "org/custom") };""",
        )
        assert "4.2 GB" in out["text"] and out["del"]

    def test_status_filter_running_hides_done_rows(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          go(snap());
          const f = document.querySelector("#dlFilter");
          f.value = "running";
          f.listeners.change({ type: "change" });
          return document.querySelector("#downloadDone").children.length;""",
        )
        assert out == 0

    def test_user_text_is_never_parsed_as_markup(self, tmp_path):
        out = run(
            tmp_path,
            WALK
            + """
          go(snap({ models: [{ repo: "o/<img src=x onerror=1>", path: "/p", size_h: "1 GB", complete: true }] }));
          return [document.querySelector("#downloadDone").innerHTML, words(document.querySelector("#downloadDone"))];""",
        )
        assert "<img" not in out[0] and "&lt;img" in out[0] and "<img" in out[1]
