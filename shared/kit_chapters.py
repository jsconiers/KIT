"""kit_chapters: a manuscript read by chapter, once, for every command that asks where in a book something is (1.10.1). It reads and changes nothing.

  read(path)               [Para]: every paragraph, table row, caption, and note of a .docx, .md, or .txt, with the chapter it's in
  grouped(rows)            the same from [(chapter, n, text)], the way kit-author freeze keeps a manuscript, where every heading is a chapter
  toc(paras)               the chapters, in order
  pattern(term)            finds a term or a phrase as whole words: its plural and its possessive too, in capitals or not
  place(p)                 "Chapter 3, paragraph 4", for a person to find it by

A Para has .chapter, .n (its number in the chapter, notes not counted), .section (the smaller heading it's under, or ""), .text, .kind ("para", "row",
"caption", "note"), and .marked (the words set in italics, which an author uses for a term). A heading smaller than a chapter's is a section: where the
headings say "Chapter 3", those are the chapters, and the headings as large as them (an introduction, an epilogue); else the largest heading there are two
or more of. A note goes with the chapter that points to it. Standard library only.
"""
import collections
import pathlib
import re
import zipfile

import kit_desk as desk
import kit_doctext as doc
from kit_author_base import CHAPTER, MS_SUFFIXES

Para = collections.namedtuple("Para", "chapter n section text kind marked")
OPENING = "the opening"
MARK = re.compile(r"(?<![\w*_])(\*\*\*|\*\*|\*|_)(?=\S)(.{1,200}?)(?<=\S)\1(?![\w*_])")
NOTE = re.compile(r"^\[\^([^\]\s]+)\]:\s*(.*)$", re.S)
POINT = re.compile(r"\[\^([^\]\s]+)\]")


def is_chapter(text):
    """"Chapter 3: The harbor", and not "Chapter one of his life was over." """
    return bool(CHAPTER.match(text)) and len(text) <= 80 and not (re.search(r"[.!?]$", text) and len(text.split()) > 3)


def _levels(heads):
    """Which headings begin a chapter, from [(text, level)]: a function that says so of one of them."""
    named = [lv for t, lv in heads if is_chapter(t)]
    if named:
        top = max(named)
        return lambda t, lv: is_chapter(t) or lv <= top and lv > 0 and not re.match(r"(?i)part\s+\S+", t)
    plain = [lv for t, lv in heads if lv > 0 and not re.match(r"(?i)part\s+\S+", t)]
    top = next((lv for lv in sorted(set(plain)) if plain.count(lv) > 1), min(plain, default=1))
    return lambda t, lv: lv == top and not re.match(r"(?i)part\s+\S+", t)


def _gather(rows):
    """[Para] from [(kind, text, level, marked)]."""
    starts = _levels([(t, lv) for k, t, lv, _m in rows if k == "heading"])
    out, chapter, section, n, used, bare = [], OPENING, "", 0, {}, False
    for kind, text, level, marked in rows:
        if kind == "heading":
            if starts(text, level) and not (bare and not is_chapter(text)):
                chapter, section, n = text[:80], "", 0
                used[chapter] = used.get(chapter, 0) + 1
                if used[chapter] > 1:
                    chapter += f" ({doc._nth(used[chapter])})"
                bare = bool(re.fullmatch(r"(?i)\s*(?:chapter|ch\.)\s+\S+\s*", text))      # "Chapter 3" alone: the next heading is its name
            elif bare:
                chapter, bare = f"{chapter}: {text}"[:80], False
            elif level > 0:
                section = text[:80]
            continue
        bare = False
        if kind != "note":
            n += 1
        out.append(Para(chapter, n, section, text, kind, marked))
    return out


def _bare(text):
    """A paragraph's words without their marks, and the words that were marked."""
    marked = [m.group(2) for m in MARK.finditer(text) if len(m.group(2).split()) <= 6]
    return " ".join(POINT.sub("", MARK.sub(lambda m: m.group(2), MARK.sub(lambda m: m.group(2), text))).split()), marked


def _word(path):
    """[(paragraph's text, [italic words], [the notes it points to], its heading's level or None, whether it's in a table)], and {note: its text}, which kit_doctext leaves out."""
    W, out, notes = doc.W, [], {}
    with zipfile.ZipFile(path) as z:
        styles = doc._styles(z)
        for kind in ("footnote", "endnote"):
            if f"word/{kind}s.xml" in z.namelist():
                for x in doc._part(z, f"word/{kind}s.xml").iter(W + kind):
                    text = " ".join(t for t in (doc._ptext(p) for p in x.iter(W + "p")) if t)
                    if text and x.get(W + "type") in (None, "normal"):
                        notes[kind, x.get(W + "id")] = text
        page = doc._part(z, "word/document.xml")
        boxed = {p for t in page.iter(W + "tbl") for p in t.iter(W + "p")}
        for p in page.iter(W + "p"):
            runs = []
            for r in p.iter(W + "r"):
                look, said = r.find(W + "rPr"), "".join(t.text or "" for t in r.iter(W + "t"))
                i, style = (look.find(W + "i"), look.find(W + "rStyle")) if look is not None else (None, None)
                on = i is not None and i.get(W + "val", "1") not in ("0", "false", "off") or style is not None and "emphasis" in (style.get(W + "val") or "").lower()
                if runs and (runs[-1][0] == on or not said.strip()):
                    runs[-1][1] += said
                elif said:
                    runs.append([on, said])
            text = doc._ptext(p)
            out.append((text, [t.strip(" .,;:!?") for on, t in runs if on and t.strip() and len(t.split()) <= 6],
                        [(k, x.get(W + "id")) for k in ("footnote", "endnote") for x in p.iter(W + k + "Reference")],
                        doc._heading_level(doc._pstyle(p, styles), text), p in boxed))
    return out, notes


def read(path):
    p = pathlib.Path(str(path)).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    if p.suffix.lower() not in MS_SUFFIXES:
        raise desk.Fail(f"{p.name}: a manuscript is .docx, .md, or .txt")
    try:
        rows = []
        if p.suffix.lower() == ".docx":
            extra, notes = _word(p)
            at = {}
            for text, marked, refs, _level, boxed in extra:      # a table's cell and a paragraph with the same words are two (1.10.2)
                at.setdefault((boxed, text), []).append((marked, refs))
            for b in doc.blocks(p):
                mine = at.get((b.kind == "row", b.text), at.get((b.kind != "row", b.text)))
                marked, refs = mine.pop(0) if mine else ([], [])
                plain = b.kind == "para" and is_chapter(b.text)
                rows.append(("heading" if plain else b.kind, b.text, 1 if plain else b.level, marked))
                rows += [("note", notes.pop(r), None, []) for r in refs if r in notes]
            return _gather(rows)
        notes, used = {}, set()
        text = re.sub(r"(?m)^(?=[ \t]*\[\^[^\]\s]+\]:)", "\n", p.read_text(encoding="utf-8-sig", errors="replace"))     # a note begins a line (1.10.2): one can quote another's mark
        for b in doc._text(text):
            m = NOTE.match(b.text) if b.kind != "heading" else None
            if m:
                notes[m.group(1)] = _bare(m.group(2))
            else:
                plain = b.kind == "para" and is_chapter(b.text)
                rows.append(("heading" if plain else b.kind, b.text, 1 if plain else b.level, []))
        out = []
        for kind, text, level, _m in rows:
            text_, marked = _bare(text)
            if text_:
                out.append((kind, text_, level, marked))
            for r in POINT.findall(text):
                if r in notes and r not in used:
                    used.add(r)
                    out.append(("note", notes[r][0], None, notes[r][1]))
        return _gather(out)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        raise desk.Fail(f"can't read {p.name} ({getattr(e, 'why', None) or type(e).__name__})")


def grouped(rows):
    """A freeze keeps every heading as a chapter and not how large it was, so only headings that say "Chapter" can gather the smaller ones."""
    names = list(dict.fromkeys(c for c, _n, _t in rows))
    if not any(is_chapter(c) for c in names):
        return [Para(c, n, "", *_bare(t)[:1], "para", _bare(t)[1]) for c, n, t in rows]
    out, chapter, n, was = [], OPENING, 0, None
    for c, _n, t in rows:
        if c != was:
            if is_chapter(c) or FRONT.match(c):
                chapter, n = c, 0
            was = c
        n += 1
        text, marked = _bare(t)
        out.append(Para(chapter, n, "" if c == chapter else c, text, "para", marked))
    return out


FRONT = re.compile(r"(?i)\s*(?:introduction|preface|foreword|prologue|epilogue|afterword|conclusion|acknowledg\w+|appendix.*|about the author|notes|glossary|bibliography|references|index|the opening)\s*$")


def toc(paras):
    return list(dict.fromkeys(p.chapter for p in paras))


def pattern(term):
    ws = re.findall(r"[^\W_]+", re.sub(r"(?<=\w)['\u2019]s\b", "", term))
    if not ws:
        return None
    last = re.escape(ws[-1][:-1]) + r"(?:y|ies|y['\u2019]s)" if re.search(r"(?i)[^aeiou]y$", ws[-1]) else re.escape(ws[-1]) + r"(?:['\u2019]s|(?:es|s)?['\u2019]?)"
    return re.compile(r"(?i)(?<![^\W_])" + r"(?:[\s\-\u2013,]+)".join([re.escape(w) for w in ws[:-1]] + [last]) + r"(?![^\W_])")


def place(p):
    where = p.chapter[:1].upper() + p.chapter[1:] + (f" ({p.section})" if p.section else "")
    return f"{where}, {'a note to paragraph' if p.kind == 'note' else 'paragraph'} {p.n}"
