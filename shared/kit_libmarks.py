"""kit_libmarks: the passages you marked in one edition, found again in the one that replaces it (kit-library marks; 1.10.1). Both files are read and
neither is changed.

  cmd(lib, argv)         marks OLD NEW [--json]  |  marks NEW --marks FILE
  marked(path)           [(the words, where)]: highlighted or commented words in a .docx, ==marked== words in a .md or .txt
  listed(path)           [(the words, "")] from a list of passages, one to a line
  places(words, book)    where BOOK (a Book) has them: [(how alike, where, the words there)], the best first

A mark is found by its words. The same words are "the same"; anything else shows what the new edition says instead, one changed figure or a "not" included,
because a passage that's nearly the same is the one to look at. A short mark that's in several places shows them all.
"""
import difflib
import json
import pathlib
import re
import zipfile

import kit_desk as desk
import kit_doctext as doc
from kit_libpassage import tokens

KEPT, SHOWN = .6, 5                          # as alike as this is the same passage reworded; and the most places shown for one mark
MARKED = re.compile(r"==(?=\S)(.{2,2000}?)(?<=\S)==", re.S)
USAGE = "kit-library marks OLD NEW | marks NEW --marks FILE   (each a document's #number from search, or a file)"


def _docx(path):
    """Runs highlighted, or shaded, or inside a comment's range; the runs of one paragraph that touch are one mark."""
    W, out, head, held, on = doc.W, [], "", "", set()

    def close():
        nonlocal held
        if held.strip():
            out.append((" ".join(held.split()), head))
        held = ""

    with zipfile.ZipFile(path) as z:
        styles = doc._styles(z)
        for el in doc._part(z, "word/document.xml").iter():           # in the order of the page: a comment can begin between two paragraphs
            if el.tag == W + "p":
                close()
                text = doc._ptext(el)
                if text and doc._heading_level(doc._pstyle(el, styles), text) is not None:
                    head = text[:80]
            elif el.tag == W + "commentRangeStart":
                on.add(el.get(W + "id"))
            elif el.tag == W + "commentRangeEnd":
                on.discard(el.get(W + "id"))
            elif el.tag == W + "r":
                look = el.find(W + "rPr")
                hi, sh = (look.find(W + "highlight"), look.find(W + "shd")) if look is not None else (None, None)
                lit = hi is not None and hi.get(W + "val") != "none" or sh is not None and (sh.get(W + "fill") or "auto").lower() not in ("auto", "ffffff")
                said = "".join(t.text or "" for t in el.iter(W + "t"))
                if lit or on:
                    held += said
                elif said.strip():
                    close()
    close()
    return out


def marked(path):
    if path.suffix.lower() == ".docx":
        return _docx(path)
    if path.suffix.lower() in (".md", ".txt"):
        text, out = path.read_text(encoding="utf-8-sig", errors="replace"), []
        for m in MARKED.finditer(text):
            head = [h.group(2) for h in re.finditer(r"(?m)^(#{1,6})\s+(.*?)\s*#*\s*$", text[:m.start()])]
            out.append((" ".join(m.group(1).split()), head[-1][:80] if head else ""))
        return out
    raise desk.Fail(f"{path.name}: Kit reads marks from a Word file (highlights and comments) or ==marked words== in text. Copy the passages into a list, one to a line, and give it with --marks")


def listed(path):
    return [(" ".join(re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", ln).split()), "") for ln in path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


class Book:
    """A document's words in one line, each with the paragraph it's in."""

    def __init__(self, blocks):
        self.words, self.at, self.raw, self.where = [], {}, [], []
        for b in blocks:
            for w, a, z in tokens(b.text):
                self.at.setdefault(w, []).append(len(self.words))
                self.words.append(w)
                self.raw.append((b.text, a, z))
                self.where.append(b.where)

    def said(self, a, b):
        """The words from A up to B as they're written, across paragraphs when they run over one."""
        out, i = [], a
        while i < b:
            text, start, end = self.raw[i]
            while i + 1 < b and self.raw[i + 1][0] is text and self.raw[i + 1][1] > start:
                i += 1
                end = self.raw[i][2]
            out.append(text[start:end])
            i += 1
        return " / ".join(out)


def places(words, book):
    asked = [w for w, _a, _b in tokens(words)]
    n = len(asked)
    if not n:
        return []
    rare = min(range(n), key=lambda i: len(book.at.get(asked[i], ())))      # word for word first, anywhere (1.10.2): a near one could hide it
    exact, last = [], -1
    for at in (j - rare for j in book.at.get(asked[rare], ())):
        if at >= max(0, last) and book.words[at:at + n] == asked:
            exact.append((1.0, book.where[at], book.said(at, at + n)))
            last = at + n
    if exact:
        return exact
    votes = {}
    for i, w in enumerate(asked):
        spots = book.at.get(w, ())
        for j in spots if len(spots) <= 400 or n < 4 else ():             # "the" says nothing about where
            votes[j - i] = votes.get(j - i, 0) + 1
    out, near = [], dict(votes)
    for at, v in votes.items() if n >= 4 else ():                   # a word added or dropped moves the rest along by one or two
        near[at] = v + sum(votes.get(at + d, 0) for d in range(-4, 5) if d) * .9
    for at in sorted(near, key=lambda a: (-near[a], a))[:60]:
        lo, hi = max(0, at - n // 2 - 2), min(len(book.words), at + n + n // 2 + 2)
        m = [b for b in difflib.SequenceMatcher(None, asked, book.words[lo:hi], autojunk=False).get_matching_blocks() if b.size]
        if not m:
            continue
        a, b = lo + m[0].b - m[0].a, lo + m[-1].b + m[-1].size + (n - m[-1].a - m[-1].size)
        a, b = (at, at + n) if at >= 0 and book.words[at:at + n] == asked else (max(lo, a), min(hi, b))
        if any(a < x[4] and x[3] < b for x in out):                  # the same stretch, come at a word to the side
            continue
        like = 1.0 if book.words[a:b] == asked else min(.99, difflib.SequenceMatcher(None, asked, book.words[a:b], autojunk=False).ratio())
        if like == 1.0 or n >= 4 and like >= KEPT:
            out.append((round(like, 2), book.where[a], book.said(a, b), a, b))
    best = max((x[0] for x in out), default=0)
    return sorted((x[:3] for x in out if x[0] == 1.0 or best < 1.0 and x[0] >= best - .1), key=lambda x: -x[0])


def _change(old, new):
    a, b = [w for w, _s, _e in tokens(old)], [w for w, _s, _e in tokens(new)]
    out = []
    for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = " ".join(a[i:j]), " ".join(b[k:m])
        if op != "equal":
            out.append(f'"{x}" is now "{y}"' if x and y else f'"{x}" is gone' if x else f'"{y}" is new')
    return out


def _path(lib, name):
    p = pathlib.Path(name).expanduser()
    if p.is_file():
        return p
    if not re.fullmatch(r"#?\d+", name):
        raise desk.Fail(f"no file {name}")
    p = pathlib.Path(lib.doc_row(lib.connect(create=False), name)["path"])
    if not p.is_file():
        raise desk.Fail(f"{name}: {lib.tilde(p)} isn't there now")
    return p


def cmd(lib, argv):
    argv = list(argv)
    as_json, given = desk.flag(argv, "--json"), desk.opt(argv, "--marks")
    if len(argv) != (1 if given else 2):
        raise desk.Fail(USAGE)
    files = [_path(lib, a) for a in argv]
    try:
        marks = listed(_path(lib, given)) if given else marked(files[0])
        book = Book(doc.blocks(files[-1]))
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as e:
        raise desk.Fail(f"can't read it ({getattr(e, 'why', None) or e or type(e).__name__})")
    if not marks:
        print(f"No marks in {files[0].name}: no highlighted or commented words Kit can see." if not given else "No passages in that list.")
        return 0
    if not book.words:
        raise desk.Fail(f"{files[-1].name} has no words Kit can read")
    rows = [{"mark": w, "was": where, "now": [{"alike": a, "where": x, "words": s} for a, x, s in places(w, book)]} for w, where in marks]
    if as_json:
        print(json.dumps({"new": str(files[-1]), "marks": rows}, indent=1, ensure_ascii=False))
        return 1 if any(len(r["now"]) != 1 or r["now"][0]["alike"] < 1 for r in rows) else 0
    out, n = [], {"same": 0, "reworded": 0, "several": 0, "gone": 0}
    for i, r in enumerate(rows, 1):
        now = r["now"]
        out.append(f"{i}. \"{r['mark'][:160]}{'...' if len(r['mark']) > 160 else ''}\"" + (f" ({r['was']})" if r["was"] else ""))
        if not now:
            n["gone"] += 1
            out.append("   NOT FOUND by its words: taken out, or rewritten past knowing" if len(tokens(r["mark"])) >= 4 else "   NOT FOUND: a mark this short is looked for word for word")
            continue
        n["several" if len(now) > 1 else "same" if now[0]["alike"] == 1 else "reworded"] += 1
        if len(now) > 1:
            out.append(f"   In {len(now)} places that fit as well; which one you marked, the words can't say:")
        for x in now[:SHOWN]:
            out.append(f"   {x['where']}: " + ("the same words" if x["alike"] == 1 else f"reworded: \"{x['words'][:300]}\" ({'; '.join(_change(r['mark'], x['words'])[:4])})"))
        if len(now) > SHOWN:
            out.append(f"   and {len(now) - SHOWN} more")
    print(lib.outside("\n".join(out), f"{files[0].name} and {files[-1].name}" if not given else files[-1].name, "document"))
    print(f"{desk.plural(len(rows), 'mark')}: {n['same']} the same, {n['reworded']} reworded, {n['several']} in more than one place, {n['gone']} not found. "
          "By the words alone: read a reworded one before you rely on it. Neither file was changed.")
    return 1 if len(rows) != n["same"] else 0
