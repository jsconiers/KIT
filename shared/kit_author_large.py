"""kit_author_large: a large-print edition, estimated from a sample chapter (kit-author large; 1.10). It reads the sample and changes nothing.

  cmd_large(argv)          large SAMPLE [--sizes 14,16,18,20] [--trim 6x9] [--book-words N]
  lines_at(blocks, t, s)   how many lines of type the sample takes at size S on trim T
  too_wide(rows, t, s)     why a table can't keep its layout at size S, or ""

A letter of an ordinary book face is taken as 0.46 of the type's size across, a line as 1.3 of it down, and the margins as the ones kit-author
signatures uses. Those are averages: a wide or a narrow face moves the count by a tenth or more, and the output says so.
"""
import math
import re

import kit_desk as desk
from kit_author_print import HEAD, SIDE
from kit_authormore import _blocks

LETTER, LINE, GUTTER = .46, 1.3, .12          # a letter's width and a line's height, in type sizes; inches between two columns
USAGE = "kit-author large SAMPLE [--sizes 14,16,18,20] [--trim 6x9] [--book-words 52000]"


def across(t, size):
    return max(1, int((t[0] - SIDE) * 72 / (size * LETTER)))


def down(t, size):
    return max(1, int((t[1] - HEAD) * 72 / (size * LINE)))


def _cell_lines(rows, t, size):
    """The lines a table takes with its columns as wide as its words ask, in proportion."""
    cols = max(len(r) for r in rows)
    want = [max([len(r[i]) for r in rows if i < len(r)] + [1]) for i in range(cols)]
    room = max(cols, across(t, size) - int(GUTTER * 72 / (size * LETTER) * (cols - 1)))
    wide = [max(1, int(room * w / sum(want))) for w in want] if sum(want) > room else want
    return sum(max(math.ceil(max(1, len(c)) / wide[i]) for i, c in enumerate(r)) for r in rows if r)


def too_wide(rows, t, size):
    cols = max(len(r) for r in rows)
    longest = [max((w for r in rows if i < len(r) for w in re.split(r"[\s/]+|(?<=-)", r[i])), key=len, default="") for i in range(cols)]
    need = sum(len(w) for w in longest) * size * LETTER / 72 + GUTTER * (cols - 1)
    have = t[0] - SIDE
    return f"its {cols} columns need {need:.1f} in for their longest words alone, and the page has {have:.1f}" if need > have + .005 else ""


def tables(blocks):
    """[(where, [rows of cells])], each table whole."""
    import kit_doctext
    out, last = [], None
    for b in blocks:
        at = kit_doctext.table_row(b) if b.kind == "row" else None
        if not at:
            last = None
            continue
        if last is None or at[1] == 1:
            out.append((b.where.rsplit(" row ", 1)[0].rstrip(",").replace(", table", ""), []))
        out[-1][1].append(b.cells)
        last = at
    return out


def lines_at(blocks, t, size):
    n, wide = 0, across(t, size)
    for b in blocks:
        if b.kind == "row":
            continue
        n += 3 if b.kind == "heading" else math.ceil((len(b.text) + 3) / wide)
    return n + sum(_cell_lines(rows, t, size) + 2 for _w, rows in tables(blocks))


def cmd_large(argv):
    import kit_doctext
    import kit_printcheck as pc
    argv = list(argv)
    sizes, trim, whole = desk.opt(argv, "--sizes", "14,16,18,20"), desk.opt(argv, "--trim", "6x9"), desk.opt(argv, "--book-words")
    if len(argv) != 1:
        raise desk.Fail(USAGE)
    t = pc.parse_trim(trim)
    if not t or t[0] < 4 or t[1] < 6 or t[0] > 12 or t[1] > 14:
        raise desk.Fail(f"--trim is a page like 6x9, from 4x6 to 12x14 inches, not {trim!r}")
    sizes = sorted({desk.number(x, "--sizes", 9, 36) for x in sizes.split(",") if x.strip()})
    if not sizes:
        raise desk.Fail(USAGE)
    whole = desk.number(whole, "--book-words", 1, 5000000, True) if whole else None
    blocks = _blocks(argv[0])
    words = sum(len(kit_doctext.words(b.text)) for b in blocks)
    if not words:
        print("Nothing to measure: no words in that file.")
        return 0
    grids = tables(blocks)
    if words < 1000:
        print("A short sample: a whole chapter says more.")
    print(f"{words:,} words" + (f" and {desk.plural(len(grids), 'table')}" if grids else "") + f" in the sample, on {pc.trim_name(t)} pages:")
    first = None
    for s in sizes:
        pages = lines_at(blocks, t, s) / down(t, s)
        first = first or pages
        print(f"  {s:g} point: about {math.ceil(pages)} page{'s' if math.ceil(pages) != 1 else ''}, {round(words / pages)} words to a page"
              + (f"; the whole book, {whole:,} words, about {math.ceil(pages * whole / words):,}" if whole else "")
              + (f" ({pages / first:.1f} times the pages at {sizes[0]:g})" if s != sizes[0] else ""))
    bad = []
    for n, (where, rows) in enumerate(grids, 1):
        hit = next(((s, too_wide(rows, t, s)) for s in sizes if too_wide(rows, t, s)), None)
        if hit:
            bad.append(f"  Table {n} ({where}) needs another layout from {hit[0]:g} point up: {hit[1]}.")
    if bad:
        print("\n".join(bad))
    elif grids:
        print(f"  {'The table keeps its' if len(grids) == 1 else 'Every table keeps its'} layout at {'that size' if len(sizes) == 1 else 'these sizes'}, by the longest word in each column.")
    print("An estimate, from an average book face and margins: another face can move it by a tenth or more. "
          + ("The whole book is taken to be like the sample. " if whole else "") + "Pictures aren't counted. Set a few pages to be sure.")
    return 1 if bad else 0
