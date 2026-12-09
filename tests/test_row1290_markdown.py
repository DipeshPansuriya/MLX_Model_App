"""Model text is drawn as formatted blocks, from DOM calls only, and never as markup."""

from __future__ import annotations

import json
import re

from test_ui_behaviour import needs_node, run
from ui_files import UI

SOURCE = (UI / "markdown.js").read_text("utf-8") if (UI / "markdown.js").exists() else ""
ALLOWED = {
    "p", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "hr", "br", "pre", "code",
    "strong", "em", "del", "table", "thead", "tbody", "tr", "th", "td", "div", "span",
    "button", "#text",
}  # fmt: skip
TREE = """
const tree = (n) => ({ tag: n.tag, cls: n.className, attrs: n.attrs, writes: n.writes,
  text: n.children.length ? "" : n.textContent, kids: n.children.map(tree) });
const draw = (text) => { const el = document.createElement("div"); renderMarkdown(el, text);
  return el; };
"""


def render(tmp_path, text: str) -> dict:
    return run(tmp_path, TREE + f"return tree(draw({json.dumps(text)}));")


def walk(node):
    yield node
    for kid in node["kids"]:
        yield from walk(kid)


def text_of(node) -> str:
    return node["text"] + "".join(text_of(kid) for kid in node["kids"])


def shape(node) -> str:
    if node["tag"] == "#text":
        return node["text"]
    return f"<{node['tag']}>" + (node["text"] + "".join(shape(k) for k in node["kids"])) + "|"


HOSTILE = [
    "<script>alert(1)</script>",
    '<img src=x onerror="alert(1)">',
    "[click](javascript:alert(1))",
    "![pixel](https://example.invalid/leak?x=1)",
    "<a href=https://example.invalid>go</a>",
    '```"><svg onload=alert(1)>\n<iframe src=//example.invalid></iframe>\n```',
    "`<style>*{display:none}</style>`",
    "**<form action=//example.invalid>**",
    "| <b>a</b> | b |\n| --- | --- |\n| <meta> | <base> |",
    "> <object data=x>\n\n- <embed src=x>\n\n# <link rel=import>",
    "<https://example.invalid> www.example.invalid",
]


@needs_node
def test_hostile_text_stays_text(tmp_path):
    drawn = render(tmp_path, "\n\n".join(HOSTILE))
    nodes = list(walk(drawn))
    assert {n["tag"] for n in nodes} <= ALLOWED
    for node in nodes:
        assert node["writes"] == 0, node
        assert set(node["attrs"]) <= {"type", "aria-label"}, node
        assert re.fullmatch(r"(md-[a-z-]+|btn btn-mini btn-ghost md-copy)?", node["cls"]), node
    shown = text_of(drawn)
    for words in (
        "<script>alert(1)</script>",
        '<img src=x onerror="alert(1)">',
        "javascript:alert(1)",
        "https://example.invalid/leak?x=1",
        "<iframe src=//example.invalid></iframe>",
        "<style>*{display:none}</style>",
        "<object data=x>",
    ):
        assert words in shown


def test_the_renderer_has_no_way_to_write_markup_or_load_anything():
    assert SOURCE
    for banned in (
        "innerHTML", "outerHTML", "insertAdjacentHTML", "setHTML", "DOMParser", "eval(",
        "createContextualFragment", ".href", ".src", "setAttributeNS", "document.write",
    ):  # fmt: skip
        assert banned not in SOURCE, banned
    assert set(re.findall(r'mdNode\("([a-z0-9]+)"', SOURCE)) <= ALLOWED


@needs_node
def test_blocks_and_inline_marks(tmp_path):
    drawn = render(
        tmp_path,
        "# Title\n\nSome **bold**, *soft*, ~~gone~~ and `a*b` code.\nsecond line\n\n"
        "- one\n  - inner\n- two\n\n3. three\n\n> said\n\n---\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |",
    )
    assert [shape(k) for k in drawn["kids"]] == [
        "<h3>Title|",
        "<p>Some <strong>bold|, <em>soft|, <del>gone| and <code>a*b| code.<br>|second line|",
        "<ul><li>one<ul><li>inner|||<li>two||",
        "<ol><li>three||",
        "<blockquote><p>said||",
        "<hr>|",
        "<div><table><thead><tr><th>a|<th>b|||<tbody><tr><td>1|<td>2|||||",
    ]


@needs_node
def test_a_code_block_keeps_its_text_and_can_be_copied(tmp_path):
    out = run(
        tmp_path,
        TREE
        + """
        const copied = [];
        navigator.clipboard.writeText = async (t) => { copied.push(t); };
        const el = draw("```python\\nif a < b:\\n    **x**\\n```\\nafter");
        const [head, pre] = el.children[0].children;
        await head.children[1].listeners.click({});
        return { lang: head.children[0].textContent, code: pre.textContent, copied,
          label: head.children[1].attrs["aria-label"], after: el.children[1].textContent };
        """,
    )
    code = "if a < b:\n    **x**"
    assert out == {
        "lang": "python", "code": code, "copied": [code], "label": "Copy code", "after": "after",
    }  # fmt: skip


@needs_node
def test_plain_words_with_stars_and_underscores_stay(tmp_path):
    words = "2 * 3 * 4 and snake_case_name and a ** b, [1] (see) **open"
    assert text_of(render(tmp_path, words)) == words


@needs_node
def test_streaming_redraws_only_what_changed(tmp_path):
    out = run(
        tmp_path,
        TREE
        + """
        const el = draw("first\\n\\nsec");
        const [a, b] = el.children;
        renderMarkdown(el, "first\\n\\nsecond");
        const kept = [el.children[0] === a, el.children[1] === b, el.children.length];
        el.textContent = "an error";
        renderMarkdown(el, "first");
        return [kept, el.children.length, el.textContent];
        """,
    )
    assert out == [[True, False, 2], 1, "first"]


@needs_node
def test_hostile_length_and_depth_finish_quickly(tmp_path):
    out = run(
        tmp_path,
        TREE
        + """
        const cases = ["**".repeat(40000), "*a ".repeat(30000), "`".repeat(50000),
          "> ".repeat(20000) + "x", "[".repeat(60000), "_a".repeat(30000),
          Array.from({ length: 3000 }, (_, i) => " ".repeat(i % 400) + "- x").join("\\n"),
          "a ``".repeat(20000), "**a ".repeat(20000)];
        const started = Date.now();
        for (const text of cases) draw(text);
        return Date.now() - started;
        """,
    )
    assert out < 5000
