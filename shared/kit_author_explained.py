"""kit_author_explained: a book's special words, used first and explained later, or explained only in a note (kit-author explained; 1.10.1). It reads the
manuscript and changes nothing. By the words: no model reads anything.

  cmd_explained(argv)      explained MANUSCRIPT [--terms "TERM; TERM" | --terms FILE] [--all]
  paras(path)              the manuscript by chapter: [Para] with .chapter, .n, .section, .text, .kind ("para", "note"), and .marked (the words in italics).
                           Everything here stands on this one function
  explains(term, text)     whether a sentence of TEXT says what TERM is
  terms_of(rows)           the terms the book itself sets out: in its glossary, in italics and explained somewhere, or in quotation marks where it says what they are
  place(p)                 "Chapter 3, paragraph 4"

A sentence explains a term when it says "TERM is a ...", "TERM means", "TERM, or ...", "by TERM I mean", "called TERM", or the like. An explanation put
another way is missed, so "never explained" is a question to you, and the answer says so.
"""
import collections
import functools
import pathlib
import re
import zipfile

import kit_chapters
import kit_desk as desk
import kit_doctext as doc
from kit_author_base import CHAPTER, common_words, Fail, MS_SUFFIXES

Para = collections.namedtuple("Para", "chapter n section text kind marked")
MARK = re.compile(r"(?<![\w*_])(\*\*\*|\*\*|\*|_)(?=\S)(.{1,120}?)(?<=\S)\1(?![\w*_])")
POINT = re.compile(r"\[\^([^\]\s]+)\](?!:)")
NOTE = re.compile(r"\[\^([^\]\s]+)\]:\s*(.*?)(?=\s\[\^[^\]\s]+\]:|$)", re.S)
GLOSSARY = re.compile(r"(?i)^\W*(?:glossary|key terms|terms used|definitions)\b")
BACK = re.compile(r"(?i)^\W*(?:glossary|key terms|terms used|definitions|index|bibliography|references|works cited|contents|table of contents)\b")
USAGE = 'kit-author explained MANUSCRIPT [--terms "TERM; TERM" | --terms FILE] [--all]'


def _word(path):
    """[(text, heading level or None, [italic words], [note numbers])], and the notes: what kit_chapters reads of a Word file."""
    rows, notes = kit_chapters._word(path)
    return [(text, level, marked, refs) for text, marked, refs, level, _boxed in rows], notes


def paras(path):
    p = pathlib.Path(str(path)).expanduser()
    if not p.is_file():
        raise Fail(f"no file {path}")
    if p.suffix.lower() not in MS_SUFFIXES:
        raise Fail(f"{p.name}: a manuscript is .docx, .md, or .txt")
    try:
        if p.suffix.lower() == ".docx":
            rows, notes = _word(p)
        else:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            rows, notes = [], {}
            for b in doc._text(text):
                if re.match(r"\[\^[^\]\s]+\]:", b.text):
                    notes.update((k, " ".join(t.split())) for k, t in NOTE.findall(b.text))
                else:
                    bare = " ".join(POINT.sub("", MARK.sub(r"\2", b.text)).split())
                    rows.append((bare, b.level if b.kind == "heading" else None, [m.group(2) for m in MARK.finditer(b.text)], POINT.findall(b.text)))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, doc.ET.ParseError) as e:
        raise Fail(f"can't read {p.name} ({getattr(e, 'why', None) or type(e).__name__})")
    named = lambda t: bool(CHAPTER.match(t)) and len(t) <= 80 and not re.search(r"[.!?]$", t)  # noqa: E731
    rows = [(t, 1 if lv is None and named(t) else lv, m, r) for t, lv, m, r in rows]
    heads = [(t, lv) for t, lv, _m, _r in rows if lv]
    sizes = [lv for _t, lv in heads]
    top = max([lv for t, lv in heads if named(t)], default=None) or next((x for x in sorted(set(sizes)) if sizes.count(x) > 1), min(sizes, default=1))
    out, chapter, section, n = [], "the opening", "", 0
    for text, lv, marked, refs in rows:
        if lv is not None and text:
            if 0 < lv <= top:
                chapter, section, n = text[:80], "", 0
            else:
                section = text[:80] if lv else section
            continue
        if text:
            n += 1
            out.append(Para(chapter, n, section, text, "para", [m for m in marked if len(m.split()) <= 6]))
        out += [Para(chapter, n, section, notes.pop(r), "note", []) for r in refs if notes.get(r)]
    return out


def place(p):
    return f"{p.chapter[:1].upper() + p.chapter[1:]}" + (f" ({p.section})" if p.section else "") + f", {'a note to ' if p.kind == 'note' else ''}paragraph {p.n}"


@functools.lru_cache(maxsize=4000)
def _rx(term):
    """The term as whole words, its plural too; capitals count only for one that's all capitals (an abbreviation)."""
    ws = re.findall(r"[^\W_]+", term)
    last = re.escape(ws[-1][:-1]) + "(?:y|ies)" if re.search(r"(?i)[^aeiou]y$", ws[-1]) else re.escape(ws[-1]) + "(?:es|s)?"
    return ("" if term.isupper() else "(?i:") + r"(?<![^\W_])" + r"[\s\-]+".join([re.escape(w) for w in ws[:-1]] + [last]) + r"(?![^\W_])" + ("" if term.isupper() else ")")


@functools.lru_cache(maxsize=4000)
def _shapes(term):
    t, q = _rx(term), "[\"\u201c\u201d'\u2018\u2019]?"
    a = r"(?:an?|the|any|one|what|when|where|how|whatever|our|my|simply|that)\b"
    return [re.compile(x) for x in (
        rf"(?:^|[.!?;:]\s+|\b(?i:so|and|but|here|now|for us|in this book),?\s+)(?:(?i:an?|the|this)\s+)?{q}{t}{q},?\s+(?i:is|are|was|were)\s+(?i:{a})",
        rf"{t}{q},?\s+(?i:means?|meant|refers?\s+to|describes?|stands?\s+for|is\s+(?:defined|known|used|understood)|is\s+the\s+(?:word|name|term))\b",
        rf"{t}{q},?\s*(?:,\s*(?i:or|that is|which is|which means|meaning)\b|\((?i:or|that is|an?|the|i\.e\.))",
        rf"{t}{q}\s*(?:\u2014|\u2013| - |:)\s*(?i:{a})",
        rf"(?i:by|call(?:ed|s)?(?:\s+(?:this|it|them|these))?|known\s+as|the\s+(?:word|term|name)|termed|named|defin\w+)\s+(?:(?i:an?|the)\s+)?{q}{t}",
        rf"(?i:what)\s+(?i:i|we)\s+(?i:mean\s+by|call)\s+(?:(?i:an?|the)\s+)?{q}{t}")]


def explains(term, text):
    return bool(has(term, text)) and any(rx.search(text) for rx in _shapes(term))


@functools.lru_cache(maxsize=4000)
def _start(term):
    return re.findall(r"[^\W_]+", term)[0].lower()[:-1]          # without its last letter: pastry, pastries


def has(term, text):
    """The term in TEXT, or None. Plain letters are looked for first: a whole book is asked about every term."""
    return re.search(_rx(term), text) if _start(term) in text.lower() else None


def glossary(rows):
    """{term: what it says} from the book's own glossary: "Term: what it means", or the same with a dash or a period."""
    out = {}
    for p in rows:
        if GLOSSARY.match(p.section or p.chapter):
            m = re.match(r"\W*([^\W_][^:.\u2014\u2013]{1,50}?)\s*(?::|\.|\u2014|\u2013| - )\s*(\S.{8,})", p.text)
            if m and len(m.group(1).split()) <= 5:
                out[m.group(1).strip()] = m.group(2)
    return out


def terms_of(rows):
    """{term: why it's taken for one}."""
    out, seen, common = {}, set(), common_words()

    def add(t, why):
        t = " ".join(t.split()).strip(" .,;:!?\"'\u201c\u201d\u2018\u2019")
        key = re.sub(r"s$", "", t.lower())
        if t and key not in seen and re.search(r"[^\W\d_]{2}", t) and not (len(t.split()) == 1 and t.lower() in common and why != "in the glossary"):
            seen.add(key)
            out[t] = why
    for t in glossary(rows):
        add(t, "in the glossary")
    told = lambda t, p: has(t, p.text) and any(explains(t, s) for s in doc.sentences(p.text))  # noqa: E731
    for p in rows:
        for t in re.findall("[\"\u201c]([^\"\u201c\u201d]{2,50})[\"\u201d]", p.text):           # quotation marks are mostly speech: only beside the explanation
            if re.search(r"[^\W_]", t) and len(t.split()) <= 4 and told(t, p):
                add(t, "set out where it's explained")
    for t in dict.fromkeys(t for p in rows for t in p.marked if re.search(r"[^\W_]", t) and len(t.split()) <= 4):
        if any(told(t, p) for p in rows):
            add(t, "set in italics, and explained somewhere")
    return out


def _listed(given):
    p = pathlib.Path(given).expanduser()
    text = p.read_text(encoding="utf-8-sig", errors="replace") if p.suffix.lower() in (".txt", ".md") and p.is_file() else given
    got = [" ".join(re.sub(r"^\s*[-*]\s+", "", t).split()) for t in re.split(r"[;\n]", text)]
    return {t: "yours" for t in got if re.search(r"[^\W_]", t) and not t.startswith("#")}


def look(rows, terms):
    """[{"term", "first", "said", "note", "uses"}]: where each is first used, first explained in the text, and first explained in a note."""
    body, words = [p for p in rows if not BACK.match(p.section or p.chapter)], glossary(rows)
    out = []
    for t in terms:
        at = [(i, p) for i, p in enumerate(body) if has(t, p.text)]
        said = next(((i, p) for i, p in at if p.kind != "note" and any(explains(t, s) for s in doc.sentences(p.text))), None)
        note = next(((i, p) for i, p in at if p.kind == "note" and any(explains(t, s) for s in doc.sentences(p.text))), None)
        first = next(((i, p) for i, p in at if p.kind != "note"), None)
        out.append({"term": t, "first": first, "said": said, "note": note, "uses": len(at), "glossary": next((g for g in words if g.lower() == t.lower()), None)})
    return out


def cmd_explained(argv):
    argv = list(argv)
    given, every = desk.opt(argv, "--terms"), desk.flag(argv, "--all")
    if len(argv) != 1:
        raise desk.Fail(USAGE)
    rows = paras(argv[0])
    terms = _listed(given) if given else terms_of(rows)
    if not rows or not terms:
        print("No words in that manuscript." if not rows else "No terms to follow: the book has no glossary, and Kit found no word set in italics or quotation marks where it's explained. Name yours with --terms \"TERM; TERM\".")
        return 0
    late = 0
    for r in look(rows, terms):
        t, first, said, note = r["term"], r["first"], r["said"], r["note"]
        where = lambda x: place(x[1])  # noqa: E731
        if not first and not note:
            print(f"{t}: not in the text." if not r["glossary"] else f"{t}: in the glossary, and never used in the text.")
            continue
        if not first:
            print(f"{t}: used only in a note ({where(note)}).")
        elif said and said[0] <= first[0]:
            if every:
                print(f"{t}: explained where it's first used ({where(first)}).")
            continue
        elif said:
            before = sum(1 for p in rows[:rows.index(said[1])] if p.kind != "note" and has(t, p.text))
            print(f"{t}: used first in {where(first)}, explained in {where(said)}" + (f"; {before} paragraphs use it before then" if before > 1 else "") + (". A note explains it sooner: " + where(note) if note and note[0] < said[0] else "") + ".")
        elif note:
            print(f"{t}: explained only in a note ({where(note)}); used first in {where(first)}. A reader who skips the notes, or hears the book read, never gets it.")
        else:
            print(f"{t}: used first in {where(first)}, and Kit found no sentence that explains it" + (" outside the glossary." if r["glossary"] else "."))
        late += 1
    print(f"{desk.plural(len(terms), 'term')}: " + (f"{late} to look at." if late else "each is explained where it's first used, or isn't used.")
          + " By the shape of the sentences (\"X is a...\", \"X means\", \"called X\"): an explanation put another way is missed, and a term your readers already know needs none.")
    return 1 if late else 0
