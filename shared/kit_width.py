"""kit_width: a table on a screen it's too wide for (1.10.2). A terminal folds a long row in the middle of a column, and the figures under one
heading stop lining up with it.

  columns()              how many characters across the terminal is, or None when what's printed goes to a file, a pipe, a brief, or a text
  lay(head, rows, lines, across=None)
                         LINES, the table as the command has always printed it, whenever they fit or nobody's at a terminal. Otherwise the same
                         cells (HEAD's names over ROWS) laid out to fit: the widest columns folded between words, or, when there's no room for
                         columns at all, one field a line under the row's first. HEAD is None for a list whose columns have no names
  fit(lines, across=None)
                         the same for lines with Markdown tables among them ("| a | b |"): each table that's too wide is laid out again, and
                         every other line is left for the terminal to fold
  usage(text, across=None)
                         a command's help the same way: each form, and under it what it does, once the two no longer fit side by side
  tables(text)           the tables in a command's output, each a list of its lines
  unreadable(text, across, whole=None)
                         what keeps TEXT from being readable at that width, or []. Readable means: no table has a row wider than the screen, so
                         no column runs into another or loses its heading; no word or figure of WHOLE (the same output with all the room it
                         wants) is missing without a "..." or a dash of its own to say so; and nothing is told by color alone, so it's all there with the color
                         taken out. A line of prose longer than the screen is fine: the terminal folds it

Nothing here cuts a word or a figure. Standard library only.
"""
import os
import re
import sys
import textwrap

COLOR = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
RULE = re.compile(r"\s*\|?[\s:|-]*-{2,}[\s:|-]*")
GAP = 2
LEAST = 8                                                  # a column narrower than this, folded, is a word a line


def columns():
    try:
        return os.get_terminal_size(sys.stdout.fileno()).columns or None if sys.stdout.isatty() else None
    except (AttributeError, OSError, ValueError):
        return None


def _wrap(s, n):
    return textwrap.wrap(s, n, break_long_words=False, break_on_hyphens=False) or [""]


def _word(s):
    return max([len(w) for w in s.split()] or [0])


def _widths(grid, room):
    """How wide each column can be for the grid to fit in ROOM with no word broken, or None."""
    want = [max(len(r[i]) for r in grid) for i in range(len(grid[0]))]
    least = [min(w, max(LEAST, max(_word(r[i]) for r in grid))) for i, w in enumerate(want)]
    room -= GAP * (len(want) - 1)
    if sum(least) > room:
        return None
    while sum(want) > room:
        i = max((i for i in range(len(want)) if want[i] > least[i]), key=lambda i: want[i])
        want[i] -= 1
    return want


def _number(s):
    return bool(re.fullmatch(r"[-+(]?[$]?[\d,.]+[%x)]?|-|", s))


def lay(head, rows, lines, across=None):
    lines, n = list(lines), across or columns()
    if not n or all(len(x) <= n for x in lines):
        return lines
    grid = [[" ".join(str("" if c is None else c).split()) for c in r] for r in [head or [""] * max([len(r) for r in rows] + [1])] + [list(r) for r in rows]]
    if len(grid) < 2 or len({len(r) for r in grid}) > 1:
        return lines
    w = _widths(grid, n) if n > 60 or len(grid[0]) < 4 else None      # four columns on a phone's width are a word a line each
    if w is None:
        out = []
        for r in grid[1:]:
            out.append((grid[0][0] + ": " if grid[0][0] else "") + (r[0] or "-"))
            out += [f"  {h + ': ' if h else ''}{c or '-'}" for h, c in zip(grid[0][1:], r[1:]) if c or h]
        return out
    right = [all(_number(r[i]) for r in grid[1:]) for i in range(len(w))]
    out = []
    for k, r in enumerate(grid):
        if k == 0 and not head:
            continue
        cells = [_wrap(c, x) for c, x in zip(r, w)]
        for j in range(max(map(len, cells))):
            out.append((" " * GAP).join((c[j] if j < len(c) else "").rjust(x) if f else (c[j] if j < len(c) else "").ljust(x) for c, x, f in zip(cells, w, right)).rstrip())
        if k == 0:
            out.append((" " * GAP).join("-" * x for x in w))
    return out


def _cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def fit(lines, across=None):
    lines, n = list(lines), across or columns()
    if not n:
        return lines
    out, block = [], []

    def close():
        if block:
            rows = [_cells(x) for x in block]
            if len(rows) > 2 and RULE.fullmatch(block[1]) and len({len(r) for r in rows}) == 1:
                out.extend(lay(rows[0], rows[2:], block, n))
            else:
                out.extend(block)
            block.clear()
    for x in "\n".join(lines).split("\n"):
        if x.lstrip().startswith("|") and x.rstrip().endswith("|"):
            block.append(x)
        else:
            close()
            out.append(x)
    close()
    return out


def usage(text, across=None):
    lines, n = text.split("\n"), across or columns()
    if not n or all(len(x) <= n for x in lines):
        return text
    out, i = [], 0
    while i < len(lines):
        x, i = lines[i], i + 1
        m = re.match(r"( *)(\S.*?) {2,}(?=\S)", x)
        if not m:
            lead = " " * (len(x) - len(x.lstrip()))
            out += textwrap.wrap(x, n, initial_indent="", subsequent_indent=lead[:n // 3], break_long_words=False, break_on_hyphens=False) if len(x) > n else [x]
            continue
        at, does = m.end(), [x[m.end():]]
        while i < len(lines) and lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) == at:
            does.append(lines[i].strip())
            i += 1
        for lead, words in ((m.group(1), m.group(2)), (m.group(1) + "    ", " ".join(does))):
            out += textwrap.wrap(words, n, initial_indent=lead, subsequent_indent=lead + "  " * (lead == m.group(1)), break_long_words=False, break_on_hyphens=False)
    return "\n".join(out)


# ------------------------------------------------------------------ is it readable?
def _starts(line):
    return {m.end() for m in re.finditer(r"(?<=\S) {2,}(?=\S)", line)}


def tables(text):
    """Runs of two lines or more with cells between bars, or with columns that start at the same place in most of them."""
    out, block = [], []
    for x in COLOR.sub("", text).expandtabs(8).splitlines() + [""]:
        if x.strip() and (_starts(x) or x.count("|") >= 2):
            block.append(x)
            continue
        if len(block) > 1:
            at = {}
            for s in (s for y in block for s in _starts(y)):
                at[s] = at.get(s, 0) + 1
            if all(y.count("|") >= 2 for y in block) or any(v >= max(2, len(block) / 2) for v in at.values()):
                out.append(block)
        block = []
    return out


def _said(text):
    return [w.strip(":") for w in re.findall(r"[^\s|]+", COLOR.sub("", text)) if re.search(r"\w", w)]


def unreadable(text, across, whole=None):
    out = [f"a table's row is {max(map(len, t))} wide: {max(t, key=len).strip()[:70]}" for t in tables(text) if max(map(len, t)) > across]
    if whole is not None:
        have = {}
        for w in _said(text):
            have[w] = have.get(w, 0) + 1
        gone = []
        for w in _said(whole):
            if have.get(w, 0) > 0:
                have[w] -= 1
            elif not any(h.endswith(("...", "\u2026")) and w.startswith(h.rstrip(".\u2026")) for h in have):
                gone.append(w)
        out += [f"missing at this width, with no sign of it: {' '.join(gone[:12])}"] if gone else []
    return out
