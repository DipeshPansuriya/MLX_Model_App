"""Row 1844, group 2: the model table (F31 filters, F32 sort, F33 columns, F34 details, F35 stars)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from test_row1036_download_screen import PRELUDE, SCREEN, needs_node, read
from ui_files import app_text

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"


def run(tmp_path, scenario):
    script = tmp_path / "screen.js"
    script.write_text(read(UI / "download.js") + "\n" + app_text(), encoding="utf-8")
    path = tmp_path / "scenario.js"
    path.write_text(PRELUDE + SCREEN + TABLE + scenario, encoding="utf-8")
    proc = subprocess.run(
        ["node", str(ROOT / "tests" / "ui_harness.js"), str(script), str(path), "{}"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


TABLE = """
const flat = (n, out = []) => { out.push(n); (n.children || []).forEach((c) => flat(c, out)); return out; };
const rowsOf = () => $q('#catalogCards').children.filter((r) => r.className === 'mrow');
const names = () => rowsOf().map((r) => r.dataset.repo);
const cell = (row, i) => flat(row.children[i]).map((n) => n._text || '').join('');
const three = () => [
  card({ repo: 'o/big-4bit', params: '7B', bits: 4, size_gb: 4, size_status: 'ok', fit: 'good', category: 'Text', chips: ['Code'] }),
  card({ repo: 'o/small-4bit', params: '500M', bits: 4, size_gb: 0.3, size_status: 'ok', fit: 'great', category: 'Text' }),
  card({ repo: 'o/eye-8bit', params: '3B', bits: 8, size_gb: 3, size_status: 'ok', fit: 'tight', category: 'Vision' }),
];
"""


@needs_node
class TestColumns:
    def test_a_row_shows_parameters_format_size_fit_and_engine(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); const r = rowsOf()[0];"
            " return [3, 4, 5, 6, 7].map((i) => cell(r, i));",
        )
        assert out == ["7B", "4-bit", "4 GB", "good fit", "MLX, OptiQ"]

    def test_a_vision_model_lists_only_mlx(self, tmp_path):
        out = run(tmp_path, " show(...three()); return cell(rowsOf()[2], 7);")
        assert out == "MLX"

    def test_unknown_values_are_a_dash_never_a_guess(self, tmp_path):
        out = run(
            tmp_path,
            " show(card({ repo: 'o/x' })); return [cell(rowsOf()[0], 3), cell(rowsOf()[0], 4)];",
        )
        assert out == ["—", "—"]


@needs_node
class TestFilters:
    def test_type_select_keeps_only_that_type_and_counts(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); filterBy('Vision');"
            " return [names(), $q('#catalogCount').textContent];",
        )
        assert out == [["o/eye-8bit"], "1 of 3 models"]

    def test_chips_combine_so_a_row_must_match_all(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); toggleChip('good'); const one = names();"
            " toggleChip('Code'); const both = names(); toggleChip('great');"
            " return [one, both, names(), $q('#catalogCount').textContent];",
        )
        assert out == [["o/big-4bit"], ["o/big-4bit"], [], "0 of 3 models"]

    def test_a_chip_is_a_pressed_button(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); toggleChip('great');"
            " return $q('#catalogChips').children.filter((c) => c.attrs['aria-pressed'] === 'true')"
            ".map((c) => c.textContent);",
        )
        assert out == ["Great fit"]

    def test_installed_and_favourite_chips(self, tmp_path):
        out = run(
            tmp_path,
            " state.snapshot = { favourites: ['o/eye-8bit'], models: [], downloads: [] };"
            " show(...three()); toggleChip('favourite'); return names();",
        )
        assert out == ["o/eye-8bit"]


@needs_node
class TestSort:
    @pytest.mark.parametrize(
        ("key", "wanted"),
        [
            ("params", ["o/small-4bit", "o/eye-8bit", "o/big-4bit"]),
            ("size", ["o/small-4bit", "o/eye-8bit", "o/big-4bit"]),
            ("fit", ["o/small-4bit", "o/big-4bit", "o/eye-8bit"]),
            ("name", ["o/big-4bit", "o/eye-8bit", "o/small-4bit"]),
        ],
    )
    def test_first_press_sorts_up(self, tmp_path, key, wanted):
        out = run(tmp_path, f" show(...three()); sortBy('{key}'); return names();")
        assert out == wanted

    def test_second_press_reverses_third_returns_to_the_apps_order(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); sortBy('size'); sortBy('size'); const down = names();"
            " sortBy('size'); return [down, names()];",
        )
        assert out == [
            ["o/big-4bit", "o/eye-8bit", "o/small-4bit"],
            ["o/big-4bit", "o/small-4bit", "o/eye-8bit"],
        ]

    def test_empty_values_stay_last_both_ways(self, tmp_path):
        out = run(
            tmp_path,
            " show(card({ repo: 'o/none' }), ...three()); sortBy('size'); const up = names();"
            " sortBy('size'); return [up.at(-1), names().at(-1)];",
        )
        assert out == ["o/none", "o/none"]


@needs_node
class TestDetails:
    def test_details_are_hidden_until_the_chevron_is_pressed(self, tmp_path):
        out = run(
            tmp_path,
            " show(...three()); const more = () => $q('#catalogCards').children[1].hidden;"
            " const before = more(); const chev = rowsOf()[0].querySelectorAll('[data-expand]')[0];"
            " chev.listeners.click(); return [before, more(),"
            " rowsOf()[0].querySelectorAll('[data-expand]')[0].attrs['aria-expanded']];",
        )
        assert out == [True, False, "true"]

    def test_other_quant_sizes_come_from_the_list_already_loaded(self, tmp_path):
        out = run(
            tmp_path,
            " const before = calls.length;"
            " show(...three(), card({ repo: 'o/big-8bit', bits: 8, size_gb: 8, size_status: 'ok' }));"
            " const text = flat($q('#catalogCards').children[1]).map((n) => n._text || '').join(' ');"
            " return [text.includes('Other sizes: 8-bit 8 GB'), calls.length - before];",
        )
        assert out[0] is True
        assert out[1] == 0  # nothing new is sent

    def test_user_text_in_a_row_is_a_text_node(self, tmp_path):
        out = run(
            tmp_path,
            " show(card({ repo: 'o/<b>x</b>', use: '<img src=x>' }));"
            " const out = $q('#catalogCards').innerHTML; return [out.includes('<img'), out.includes('&lt;img')];",
        )
        assert out == [False, True]


@needs_node
class TestFavourites:
    def test_star_posts_and_flips(self, tmp_path):
        out = run(
            tmp_path,
            " state.snapshot = { favourites: [], models: [], downloads: [] };"
            " respond = () => reply({ ok: true }); show(...three());"
            " await rowsOf()[0].querySelectorAll('[data-fav]')[0].listeners.click();"
            " const sent = calls.find((c) => c.path === '/api/models/favourite');"
            " return [JSON.parse(sent.opts.body), state.snapshot.favourites,"
            " rowsOf()[0].querySelectorAll('[data-fav]')[0].attrs['aria-pressed']];",
        )
        assert out == [{"repo": "o/big-4bit", "on": True}, ["o/big-4bit"], "true"]

    def test_a_failed_save_puts_the_star_back(self, tmp_path):
        out = run(
            tmp_path,
            " state.snapshot = { favourites: [], models: [], downloads: [] };"
            " respond = () => Promise.resolve({ ok: false, statusText: 'no', json: async () => ({ error: 'disk full' }) });"
            " show(...three());"
            " await rowsOf()[0].querySelectorAll('[data-fav]')[0].listeners.click();"
            " return state.snapshot.favourites;",
        )
        assert out == []


class TestBackend:
    def test_snapshot_lists_favourites(self, app_module):
        assert app_module.STATE.snapshot()["favourites"] == []

    def test_save_and_remove(self, app_module):
        assert app_module.save_favourite("org/a", True) is None
        assert app_module.favourite_models() == ["org/a"]
        assert app_module.save_favourite("org/a", False) is None
        assert app_module.favourite_models() == []

    @pytest.mark.parametrize("repo", ["", "../x", "a/b/c", "x" * 300, None, 5])
    def test_bad_repos_are_refused(self, app_module, repo):
        assert app_module.save_favourite(repo, True)
        assert app_module.favourite_models() == []

    def test_the_list_is_capped(self, app_module):
        for i in range(app_module.FAVOURITES_MAX):
            assert app_module.save_favourite(f"o/m{i}", True) is None
        assert app_module.save_favourite("o/extra", True)
