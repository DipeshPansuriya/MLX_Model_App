/* MLX Studio: draws a reply's text as formatted blocks. */
// Model text is untrusted. It is only ever put into text nodes, inside the few
// elements made here: no markup is parsed, nothing in the text becomes an
// attribute, and there are no links or images, so a reply cannot load anything.
const MD_DEPTH = 6; // quotes and lists inside each other; deeper text stays plain
const MD_MARKS = [["**", "strong"], ["__", "strong"], ["~~", "del"], ["*", "em"], ["_", "em"]];
const MD_FENCE = /^ {0,3}(`{3,}|~{3,})(.*)$/;
const MD_HEADING = /^ {0,3}(#{1,6})\s+(.*)$/;
const MD_RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const MD_QUOTE = /^ {0,3}> ?/;
const MD_ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const MD_TABLE_RULE = /^[\s:|-]*-[\s:|-]*$/;

function mdNode(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function mdAppend(parent, ...children) {
  for (const child of children) parent.appendChild(child);
  return parent;
}

const mdSpace = (c) => c === undefined || c === " " || c === "\t";
const mdWord = (c) => c !== undefined && /[\p{L}\p{N}]/u.test(c);

// Where the mark that closes the one before `from` starts, or -1.
function mdClose(text, mark, from) {
  for (let at = text.indexOf(mark, from + 1); at !== -1; at = text.indexOf(mark, at + 1)) {
    if (mdSpace(text[at - 1])) continue;
    if (mark[0] === "_" && mdWord(text[at + mark.length])) continue;
    return at;
  }
  return -1;
}

// The run of exactly `size` backticks that ends a code span, or -1.
function mdTicks(text, size, from) {
  const runs = /`+/g;
  runs.lastIndex = from;
  for (let run = runs.exec(text); run; run = runs.exec(text)) {
    if (run[0].length === size) return run.index;
  }
  return -1;
}

function mdInline(parent, text, depth = 0) {
  // A mark with no end is not searched for again: long hostile text stays quick.
  const open = new Set();
  let plain = 0;
  let at = 0;
  const flush = (end) => {
    if (end > plain) parent.appendChild(document.createTextNode(text.slice(plain, end)));
  };
  const take = (node, next) => {
    flush(at);
    parent.appendChild(node);
    at = next;
    plain = next;
  };
  while (at < text.length) {
    if (text[at] === "`") {
      let size = 1;
      while (text[at + size] === "`") size += 1;
      const key = `\`${size}`;
      const end = open.has(key) ? -1 : mdTicks(text, size, at + size);
      if (end === -1) {
        open.add(key);
        at += size;
        continue;
      }
      take(mdNode("code", "", text.slice(at + size, end)), end + size);
      continue;
    }
    const found = depth < MD_DEPTH && MD_MARKS.find(([mark]) => text.startsWith(mark, at));
    if (!found) {
      at += 1;
      continue;
    }
    const [mark, tag] = found;
    const from = at + mark.length;
    const starts = !mdSpace(text[from]) && !(mark[0] === "_" && mdWord(text[at - 1]));
    const end = starts && !open.has(mark) ? mdClose(text, mark, from) : -1;
    if (end === -1) {
      if (starts) open.add(mark);
      at = from;
      continue;
    }
    const node = mdNode(tag);
    mdInline(node, text.slice(from, end), depth + 1);
    take(node, end + mark.length);
  }
  flush(text.length);
  return parent;
}

function mdLines(parent, lines) {
  lines.forEach((line, i) => {
    if (i) parent.appendChild(mdNode("br"));
    mdInline(parent, line);
  });
  return parent;
}

function mdCode(language, code) {
  const copy = mdNode("button", "btn btn-mini btn-ghost md-copy", "Copy");
  copy.setAttribute("type", "button");
  copy.setAttribute("aria-label", "Copy code");
  copy.addEventListener("click", async () => {
    const done = await copyText(code);
    toast(done ? "Code copied" : "Could not copy the code", !done);
  });
  return mdAppend(mdNode("div", "md-code"),
    mdAppend(mdNode("div", "md-code-head"), mdNode("span", "md-lang", language), copy),
    mdAppend(mdNode("pre"), mdNode("code", "", code)));
}

const mdCells = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|");

function mdTable(lines) {
  const row = (line, tag) => mdAppend(mdNode("tr"), ...mdCells(line)
    .map((cell) => mdInline(mdNode(tag), cell.trim())));
  return mdAppend(mdNode("div", "md-scroll"), mdAppend(mdNode("table", "md-table"),
    mdAppend(mdNode("thead"), row(lines[0], "th")),
    mdAppend(mdNode("tbody"), ...lines.slice(2).map((line) => row(line, "td")))));
}

// Items deeper than the one before them open a list inside it.
function mdList(lines) {
  const stack = [];
  let root;
  for (const line of lines) {
    const item = MD_ITEM.exec(line);
    if (!item) {
      const last = stack[stack.length - 1].item;
      last.appendChild(mdNode("br"));
      mdInline(last, line.trim());
      continue;
    }
    const [, indent, mark, text] = item;
    while (stack.length > 1 && indent.length < stack[stack.length - 1].indent) stack.pop();
    let top = stack[stack.length - 1];
    if (!top || (indent.length > top.indent + 1 && stack.length < MD_DEPTH)) {
      const list = mdNode(/\d/.test(mark) ? "ol" : "ul");
      const first = parseInt(mark, 10);
      if (first > 1) list.start = first;
      if (top) top.item.appendChild(list);
      else root = list;
      top = { list, indent: indent.length };
      stack.push(top);
    }
    top.item = mdInline(mdNode("li"), text);
    top.list.appendChild(top.item);
  }
  return root;
}

const mdStartsBlock = (line) => MD_FENCE.test(line) || MD_HEADING.test(line)
  || MD_RULE.test(line) || MD_QUOTE.test(line) || MD_ITEM.test(line);

// The text as blocks: `key` is the source of a block, `make` draws it.
function mdBlocks(text, depth = 0) {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let at = 0;
  const add = (kind, from, make) =>
    blocks.push({ key: `${kind}\n${lines.slice(from, at).join("\n")}`, make });
  const gather = (wanted) => {
    while (at < lines.length && wanted(lines[at])) at += 1;
  };
  while (at < lines.length) {
    const from = at;
    const line = lines[at];
    const fence = MD_FENCE.exec(line);
    const heading = MD_HEADING.exec(line);
    if (!line.trim()) {
      at += 1;
    } else if (fence) {
      at += 1;
      gather((next) => !next.trim().startsWith(fence[1]));
      const code = lines.slice(from + 1, at).join("\n");
      at = Math.min(at + 1, lines.length); // an unfinished block runs to the end
      add("code", from, () => mdCode(fence[2].trim().split(/\s+/)[0], code));
    } else if (heading) {
      at += 1;
      // The page title is the first level; a reply starts below it.
      const level = Math.min(heading[1].length + 2, 6);
      add("heading", from, () => mdInline(mdNode(`h${level}`, "md-head"), heading[2]));
    } else if (MD_RULE.test(line)) {
      at += 1;
      add("rule", from, () => mdNode("hr"));
    } else if (depth < MD_DEPTH && MD_QUOTE.test(line)) {
      gather((next) => MD_QUOTE.test(next));
      const inner = lines.slice(from, at).map((l) => l.replace(MD_QUOTE, "")).join("\n");
      add("quote", from, () => mdAppend(mdNode("blockquote"),
        ...mdBlocks(inner, depth + 1).map((block) => block.make())));
    } else if (MD_ITEM.test(line)) {
      gather((next) => MD_ITEM.test(next) || (/^\s+\S/.test(next) && !MD_FENCE.test(next)));
      const items = lines.slice(from, at);
      add("list", from, () => mdList(items));
    } else if (line.includes("|") && MD_TABLE_RULE.test(lines[at + 1] || "")) {
      at += 2;
      gather((next) => next.includes("|"));
      const rows = lines.slice(from, at);
      add("table", from, () => mdTable(rows));
    } else {
      at += 1;
      gather((next) => next.trim() && !mdStartsBlock(next)
        && !(next.includes("|") && MD_TABLE_RULE.test(lines[at + 1] || "")));
      const words = lines.slice(from, at);
      add("text", from, () => mdLines(mdNode("p"), words));
    }
  }
  return blocks;
}

// Called for every piece of a streamed reply: blocks that did not change stay.
function renderMarkdown(el, text) {
  const blocks = mdBlocks(text);
  const before = el._md && el.children[0] === el._md.nodes[0] ? el._md : null;
  let kept = 0;
  if (before) {
    while (kept < blocks.length && before.keys[kept] === blocks[kept].key) kept += 1;
    before.nodes.slice(kept).forEach((node) => node.remove());
  } else el.textContent = "";
  const nodes = before ? before.nodes.slice(0, kept) : [];
  for (const block of blocks.slice(kept)) nodes.push(el.appendChild(block.make()));
  el._md = { keys: blocks.map((block) => block.key), nodes };
}
