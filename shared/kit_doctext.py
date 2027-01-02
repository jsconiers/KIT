"""kit_doctext: read the text of a document, block by block, with the section each block sits in. Python standard
library only (pdftotext is used for a PDF when it's installed).

Shared by kit-diagtext, kit-dedupe, and kit-facts.

  table_row(block), first_row(block)   which table of its section and which row a block is; whether it's a table's first row
  blocks(path)      -> [Block]   .docx (paragraphs, table cells, captions), .md / .txt, .pdf (needs pdftotext),
                                 .pptx / .potx (each slide a section, "Slide 3: Its title"; text boxes, tables),
                                 .xlsx / .xlsm (each sheet a section) and .csv / .tsv, a row each (1.10.2)
  unkept(blocks)    -> the words for a table in a PDF whose rows couldn't be told for sure, or "" (1.10.2). One that could is
                                 rows like any other table's; one that couldn't comes back as running words, as it always did
  sentences(text)   -> [str]
  words(text)       -> lowercase word tokens
  norm(text)        -> lowercase text with punctuation turned into single spaces (for phrase matching)
  has_phrase(hay, phrase) -> does the normalized phrase appear, on word boundaries, in the normalized text
  money(text)       -> [(amount as float, matched text, start)]   $347,840  $1.2M  $350k  USD 40,000
  counts(text)      -> [(number, noun, qualifier, matched text, start)]   "6 nodes", "three production sites"
  dates(text)       -> [(ISO-ish key, matched text, start)]
  project_dir(name) -> a project folder under <library root>/artifacts/, or a path to one
  project_of(path)  -> the project folder a file sits in, or None

A Block has .text, .kind ("heading", "para", "cell", "caption", "row"), .section (the nearest heading, with its
number when it has one, for example "3.2 Network design"), .where (section plus paragraph or table position, for
reports), and .cells for a table row. Since 1.9.7 .where tells apart what used to read the same: a heading used more
than once says which it is ("Applicant (2nd), paragraph 1"), and a section's second table says so ("table 2, row 1").
A file that isn't what its name says (a .docx that breaks off) raises Unreadable, a ValueError with .why.
"""
import datetime as dt
import os
import pathlib
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_daily as kd  # noqa: E402
import kit_mdtable
import kit_save  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PML = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
DML = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
DOC_SUFFIXES = {".docx", ".md", ".txt", ".pdf"}       # what a project's drafts/ folder is read for
DECK_SUFFIXES = {".pptx", ".potx"}
BOOK_SUFFIXES = {".xlsx", ".xlsm"}
LIST_SUFFIXES = {".csv", ".tsv"}
READABLE = DOC_SUFFIXES | DECK_SUFFIXES | BOOK_SUFFIXES | LIST_SUFFIXES      # what blocks() reads


class Block:
    __slots__ = ("text", "kind", "section", "where", "cells", "index", "level")

    def __init__(self, text, kind, section, where, cells=None, index=0, level=None):
        self.text, self.kind, self.section, self.where = text, kind, section, where
        self.cells = cells or []
        self.index = index
        self.level = level          # a heading's level: 0 for Word's Title style, 1 for Heading 1 or "#", ...

    def __repr__(self):
        return f"Block({self.kind}, {self.where!r}, {self.text[:40]!r})"


# ---------------------------------------------------------------- reading
def _ptext(p):
    out = []
    for el in p.iter():
        if el.tag == W + "t" and el.text:
            out.append(el.text)
        elif el.tag == W + "tab":
            out.append(" ")
        elif el.tag in (W + "br", W + "cr"):
            out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _pstyle(p, styles):
    ps = p.find(f"{W}pPr/{W}pStyle")
    sid = ps.get(W + "val") if ps is not None else ""
    return styles.get(sid, sid) or ""


STRICT = re.compile(rb"http://purl\.oclc\.org/ooxml/(\w+)/(\w+)((?:/\w+)?)")
RENAMED = {b"extendedProperties": b"extended-properties", b"customProperties": b"custom-properties"}      # the two that are also spelled another way


def usual(raw):
    """A part's bytes with the addresses of an ordinary Office file, for a file saved as "Strict Open XML", whose addresses are others; as they
    are for any other. Every command with a reader of its own reads through this (1.10). For reading only: a file isn't made ordinary by it."""
    def one(m):
        kind, tail = m.group(2), m.group(3)[1:]
        return b"http://schemas.openxmlformats.org/" + m.group(1) + b"/2006/" + RENAMED.get(kind, kind) + (b"/" + RENAMED.get(tail, tail) if tail else b"")
    return STRICT.sub(one, raw) if is_strict(raw) else raw


def is_strict(raw):
    return b"http://purl.oclc.org/ooxml/" in raw


def _part(z, name):
    """A part of an Office file, parsed. One saved as "Strict Open XML" names the same elements by other addresses; read as it is, every
    check found an empty document and nothing wrong with it (1.9.13)."""
    return ET.fromstring(usual(z.read(name)))


def _styles(z):
    out = {}
    if "word/styles.xml" in z.namelist():
        for s in _part(z, "word/styles.xml").iter(W + "style"):
            n = s.find(W + "name")
            out[s.get(W + "styleId")] = n.get(W + "val") if n is not None else s.get(W + "styleId")
    return out


def _heading_level(style, text):
    s = (style or "").lower().replace(" ", "")
    m = re.match(r"heading(\d)", s)
    if m:
        return int(m.group(1))
    if s == "title":
        return 0
    return None


def _docx(path):
    z = zipfile.ZipFile(path)
    styles = _styles(z)
    body = _part(z, "word/document.xml").find(W + "body")
    out, sec, n, tb = [], "", 0, 0
    for el in list(body) if body is not None else []:
        if el.tag == W + "p":
            text = _ptext(el)
            if not text:
                continue
            style = _pstyle(el, styles)
            lvl = _heading_level(style, text)
            n += 1
            if lvl is not None:
                sec = text
                out.append(Block(text, "heading", sec, sec, level=lvl))
                n = tb = 0
            elif "caption" in style.lower() or re.match(r"(Figure|Fig\.|Table)\s+\d+", text):
                out.append(Block(text, "caption", sec, f"{sec or 'start'}, caption"))
            else:
                out.append(Block(text, "para", sec, f"{sec or 'start'}, paragraph {n}"))
        elif el.tag == W + "tbl":
            tb += 1
            for r, tr in enumerate(el.iter(W + "tr"), 1):
                cells = [" ".join(_ptext(p) for p in tc.iter(W + "p")).strip() for tc in tr.findall(W + "tc")]
                if any(cells):
                    out.append(Block(" | ".join(cells), "row", sec, f"{sec or 'start'}, {_table(tb)} row {r}", cells))
    return out


def _table(n):
    """How a section's tables are told apart: the first is "table", as it always was; the second "table 2,", so its row 1 isn't the
    first table's row 1 (1.9.7)."""
    return "table" if n < 2 else f"table {n},"


MD_HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def _text(text):
    out, sec, n, para = [], "", 0, []

    def flush():
        nonlocal n
        if para:
            t = " ".join(para).strip()
            n += 1
            kind = "caption" if re.match(r"\*{0,2}(Figure|Fig\.|Table)\s+\d+", t) else "para"
            out.append(Block(t, kind, sec, f"{sec or 'start'}, {'caption' if kind == 'caption' else f'paragraph {n}'}"))
            para.clear()
    row = tb = 0
    for line in text.splitlines():
        s = line.strip()
        m = MD_HEAD.match(s)
        if m:
            flush()
            sec, n, row, tb = m.group(2).strip(), 0, 0, 0
            out.append(Block(sec, "heading", sec, sec, level=len(m.group(1))))
        elif s.startswith("|") and s.endswith("|"):
            flush()
            cells = kit_mdtable.cells(s, raw=True)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            row += 1
            tb += row == 1
            out.append(Block(" | ".join(cells), "row", sec, f"{sec or 'start'}, {_table(tb)} row {row}", cells))
        elif not s:
            flush()
            row = 0
        elif re.match(r"^([-*+]|\d+[.)])\s+", s):
            flush()     # a list item is a block of its own
            para.append(re.sub(r"^([-*+]|\d+[.)])\s+", "", s))
        else:
            para.append(s)
    flush()
    return out


class Blocks(list):
    """What blocks() gives for a PDF: the blocks, and .loose, the pages with a table whose rows it couldn't keep."""
    loose = ()


def unkept(blocks):
    pages = sorted(set(getattr(blocks, "loose", ())))
    if not pages:
        return ""
    where = f"page {pages[0]}" if len(pages) == 1 else "pages " + ", ".join(map(str, pages))
    return (f"A table on {where} of this PDF couldn't be read row by row, so its columns run together and nothing here goes by them. "
            "Give the Word or Excel file it was made from, or check that table yourself.")


CELL = re.compile(r"\S+(?: \S+)*")
LEADERS = re.compile(r"\.{4,}|(?:\. ){3,}")
NO_FIGURE = re.compile(r"(?i)tb[dca]|n/?a|none|[-\u2013\u2014]+")          # what a column of figures or dates has where there's none yet
HALF_DATE = re.compile(r"\d{1,2}-(?:[A-Z][a-z]{2}-)?$|\b[A-Z][a-z]{2}-$")


def _figure(cell):
    """Whether a table's cell holds a figure or a date; a year alone may be a column's name."""
    return bool(re.search(r"\d", cell)) and not re.fullmatch(r"(?:19|20)\d\d", cell)


def _shape(cell):
    return re.sub(r"[A-Za-z]+", "a", re.sub(r"\d+", "9", cell))


def _lined_up(rows):
    """Whether rows of (start, end, words) have as many cells each, with a clear strip of page between every two columns."""
    return len({len(r) for r in rows}) == 1 and all(max(r[j][1] for r in rows) < min(r[j + 1][0] for r in rows) for j in range(len(rows[0]) - 1))


def _figured(rows):
    """The columns after the first that are all figures or dates: what three columns of prose never have."""
    return [j for j in range(1, len(rows[0])) if all(_figure(r[j][2]) or NO_FIGURE.fullmatch(r[j][2]) for r in rows) and sum(_figure(r[j][2]) for r in rows) * 2 >= len(rows)]


def _sure(rows):
    """Whether lined-up rows are a table with its headings: not one that goes on from the page before, and not a list of contents."""
    if len(rows) < 3 or not _lined_up(rows) or not _figured(rows[1:]):
        return False
    if any(_figure(rows[0][j][2]) and _shape(rows[0][j][2]) in {_shape(r[j][2]) for r in rows[1:]} for j in _figured(rows[1:])):
        return False                                         # its first row is like the ones under it, so it isn't headings
    return not _contents(rows[1:])


def _contents(rows):
    return len(rows[0]) == 3 and all(re.fullmatch(r"[\d.]+", r[0][2]) and re.fullmatch(r"\d+", r[2][2]) for r in rows)


def _table_all_the_same(rows):
    """Whether rows that can't be told for sure are a table's at all: two or more lined up, short cells, and figures under one another."""
    most = max((sum(len(r) == n for r in rows), n) for n in {len(r) for r in rows})[1]
    same = [r for r in rows if len(r) == most]
    cells = [x[2] for r in same for x in r]
    return (len(same) >= 2 and _lined_up(same) and not _contents(same[1:]) and sum(map(len, cells)) < 24 * len(cells)
            and (any(HALF_DATE.search(c) for c in cells) or any(sum(_figure(r[j][2]) for r in same) >= 2 for j in range(1, most))))


def pdf_tables(lines):
    """([(first line, last line, [[cell]])], [line]) from one page as pdftotext -layout sets it: the tables whose rows are certain, and where
    there's one whose rows aren't. Certain is three rows or more, one line each, as many cells in every one, columns with clear space between
    them, a column of figures or dates, and headings over it. A cell over two lines, or an empty one, leaves a row in doubt: then none is kept."""
    spans = [[] if LEADERS.search(ln) else [(m.start(), m.end(), m.group()) for m in CELL.finditer(ln)] for ln in lines]
    groups, kept, loose = [], [], []
    for i in (i for i, s in enumerate(spans) if len(s) >= 3):
        if groups and i - groups[-1][-1] <= 3:
            groups[-1].append(i)
        else:
            groups.append([i])
    for g in groups:
        rows, a, z = [spans[i] for i in g], g[0], g[-1]
        after = spans[z + 1] if z + 1 < len(lines) else []
        doubt = (any(lines[i].strip() for i in range(a, z + 1) if i not in g) or a > 0 and len(spans[a - 1]) > 1           # a cell, or the headings, over two lines
                 or len(after) > 1 or after and after[0][2][:1].islower() or any(HALF_DATE.search(x[2]) for r in rows for x in r))
        if not doubt and _sure(rows):
            kept.append((a, z, [[x[2] for x in r] for r in rows]))
        elif _table_all_the_same(rows):
            loose.append(a)
    return kept, loose


PDF_HEAD = re.compile(r"^(\d+(?:\.\d+){0,3})\.?\s+[A-Z][^.]{2,80}$")


def _pdf(path):
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("reading a PDF needs pdftotext (poppler), which isn't installed; give the .docx instead")
    r = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, text=True, timeout=120)
    if r.returncode and not r.stdout.strip():                # damaged or locked isn't empty (1.10)
        raise Unreadable(path, "it needs a password" if "password" in (r.stderr or "").lower() else "it's damaged, or isn't a PDF")
    lines, loose = [], []
    for page, text in enumerate(r.stdout.split("\f"), 1):
        rows = text.splitlines()
        lines += [""] * (page > 1)                           # a page's end ends its last paragraph
        kept, odd = pdf_tables(rows)
        loose += [page] * bool(odd)
        at = {a: (z, cells) for a, z, cells in kept}
        i = 0
        while i < len(rows):
            if i in at:                                      # its rows, one line each, as a table written in Markdown has them
                lines += ["", *(kit_mdtable.row(c) for c in at[i][1]), ""]
                i = at[i][0] + 1
                continue
            s = rows[i].strip()
            lines += ["", "# " + s, ""] if PDF_HEAD.match(s) else [s]
            i += 1
    out = Blocks(_text("\n".join(lines)))
    out.loose = loose
    return out


def _sheets(path):
    """A workbook: each sheet a section, and each row a table's, by its own number in the sheet."""
    import kit_xlsx
    out = []
    for name, rows in kit_xlsx.read(path, usual):
        out.append(Block(name, "heading", name, name, level=1))
        out += [Block(" | ".join(cells), "row", name, f"{name}, table row {n}", cells) for n, cells in rows]
    return out


def _csv(path):
    """A CSV or TSV file's rows. Excel saves one in the system's own letters or in UTF-16, and with semicolons where a comma is the decimal point."""
    import csv
    import io
    raw = pathlib.Path(path).read_bytes()
    for enc in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise Unreadable(path, "a part of it is damaged")
    first = next((ln for ln in text.splitlines() if re.search(r"[,;\t]", ln)), "")
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter="\t" if pathlib.Path(path).suffix.lower() == ".tsv" else max(",;\t", key=first.count)))
    except csv.Error as e:
        raise Unreadable(path, f"its rows break off ({e})") from None
    out = []
    for n, cells in enumerate(rows, 1):
        cells = [" ".join(c.split()) for c in cells]
        if any(cells):
            out.append(Block(" | ".join(cells), "row", "", f"start, table row {n}", cells))
    return out


def slide_parts(z):
    """The slide part names of an open .pptx in show order (presentation.xml's list), else by number."""
    names = z.namelist()
    found = []
    try:
        pres = _part(z, "ppt/presentation.xml")
        rels = _part(z, "ppt/_rels/presentation.xml.rels")
        target = {r.get("Id"): r.get("Target") for r in rels.iter(PKG_REL + "Relationship")}
        for sid in pres.iter(PML + "sldId"):
            t = target.get(sid.get(REL + "id"), "")
            n = "ppt/" + t.lstrip("/").replace("ppt/", "", 1) if not t.startswith("/") else t.lstrip("/")
            if n in names:
                found.append(n)
    except (KeyError, ET.ParseError):
        found = []
    if not found:
        def num(n):
            m = re.search(r"(\d+)\.xml$", n)
            return int(m.group(1)) if m else 0
        found = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=num)
    return found


def _apara(p):
    out = []
    for el in p.iter():
        if el.tag == DML + "t" and el.text:
            out.append(el.text)
        elif el.tag == DML + "br":
            out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip()


def slide_notes(z, part):
    """The speaker notes' text for a slide part, or ""."""
    rels = part.replace("slides/", "slides/_rels/") + ".rels"
    try:
        for r in _part(z, rels).iter(PKG_REL + "Relationship"):
            if r.get("Type", "").endswith("/notesSlide"):
                name = "ppt/" + r.get("Target", "").replace("../", "")
                root = _part(z, name)
                texts = []
                for sp in root.iter(PML + "sp"):
                    ph = sp.find(f"{PML}nvSpPr/{PML}nvPr/{PML}ph")
                    if ph is not None and ph.get("type") in ("body",):
                        texts += [t for t in (_apara(p) for p in sp.iter(DML + "p")) if t]
                return " ".join(texts)
    except (KeyError, ET.ParseError):
        pass
    return ""


def _pptx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for n, part in enumerate(slide_parts(z), 1):
            root = _part(z, part)
            title, texts = "", []
            for sp in root.iter(PML + "sp"):
                ph = sp.find(f"{PML}nvSpPr/{PML}nvPr/{PML}ph")
                kind = ph.get("type") if ph is not None else None
                if kind in ("sldNum", "dt", "ftr"):
                    continue                    # slide number, date, and footer placeholders
                paras = [t for t in (_apara(p) for p in sp.iter(DML + "p")) if t]
                if kind in ("title", "ctrTitle") and not title:
                    title = " ".join(paras)
                else:
                    texts += paras
            sec = f"Slide {n}: {title}" if title else f"Slide {n}"
            out.append(Block(sec, "heading", sec, sec, level=1))
            for i, t in enumerate(texts, 1):
                out.append(Block(t, "para", sec, f"{sec}, text {i}"))
            for tb, tbl in enumerate(root.iter(DML + "tbl"), 1):
                for r, tr in enumerate(tbl.iter(DML + "tr"), 1):
                    cells = [" ".join(_apara(p) for p in tc.iter(DML + "p")).strip() for tc in tr.findall(DML + "tc")]
                    if any(cells):
                        out.append(Block(" | ".join(cells), "row", sec, f"{sec}, {_table(tb)} row {r}", cells))
    return out


TABLE_ROW = re.compile(r"table(?: (\d+),)? row (\d+)$")


def table_row(block):
    """(which table of its section, which row) for a table row's block, else None: what .where says, for the commands that used to
    read "table row 1" out of it themselves."""
    m = TABLE_ROW.search(getattr(block, "where", "") or "")
    return (int(m.group(1) or 1), int(m.group(2))) if m else None


def first_row(block):
    """Whether a block is the first row of its table: usually its headings."""
    at = table_row(block)
    return bool(at) and at[1] == 1


class Unreadable(ValueError):
    """A document that isn't what its name says: a Word file that breaks off, a deck with a part missing. .path, .why."""

    def __init__(self, path, why):
        ValueError.__init__(self, f"{pathlib.Path(path).name} can't be read: {why}")
        self.path, self.why = str(path), why


def _nth(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _repeats(out):
    """A heading used more than once (a form's "Applicant", three times) says which one it is in every place it's named: "Applicant
    (2nd), paragraph 1" isn't the first Applicant's paragraph 1 (1.9.7). The section's own name is left as it is, for the commands
    that match one version's sections with another's."""
    times = {}
    for b in out:
        if b.kind == "heading":
            times[b.section] = times.get(b.section, 0) + 1
    seen, at = {}, 0
    for b in out:
        if b.kind == "heading":
            seen[b.section] = at = seen.get(b.section, 0) + 1
        if b.section and times.get(b.section, 0) > 1 and at and b.where.startswith(b.section):
            b.where = f"{b.section} ({_nth(at)})" + b.where[len(b.section):]
    return out


def blocks(path):
    p = pathlib.Path(path)
    suf = p.suffix.lower()
    try:
        if suf == ".docx":
            out = _docx(p)
        elif suf in DECK_SUFFIXES:
            out = _pptx(p)
        elif suf == ".pdf":
            out = _pdf(p)
        elif suf in BOOK_SUFFIXES:
            out = _sheets(p)
        elif suf in LIST_SUFFIXES:
            out = _csv(p)
        else:
            out = _text(p.read_text(encoding="utf-8", errors="replace"))
    except zipfile.BadZipFile:                               # not an OSError or a ValueError: it used to pass every caller's handler (1.9.7)
        raise Unreadable(p, "it isn't a whole file of its kind (it breaks off, or was saved as something else)") from None
    except KeyError as e:
        raise Unreadable(p, f"a part every file of its kind has is missing ({e.args[0] if e.args else 'a part'})") from None
    except ET.ParseError:
        raise Unreadable(p, "a part of it is damaged") from None
    for i, b in enumerate(_repeats(out)):
        b.index = i
    return out


# ---------------------------------------------------------------- text helpers
ABBR = re.compile(r"\b(e\.g|i\.e|etc|vs|approx|Fig|No|Mr|Ms|Dr|Inc|Ltd)\.$", re.I)


def sentences(text):
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9\"'(\[])", text.strip())
    out = []
    for p in parts:
        if out and ABBR.search(out[-1]):
            out[-1] += " " + p
        elif p:
            out.append(p)
    return out


def words(text):
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", (text or "").lower())


def norm(text):
    return " " + " ".join(re.findall(r"[a-z0-9]+", (text or "").lower())) + " "


def plural(w):
    if re.search(r"(s|x|ch|sh)$", w):
        return w + "es"
    if re.search(r"[^aeiou]y$", w):
        return w[:-1] + "ies"
    return w + "s"


def has_phrase(hay_norm, phrase):
    p = norm(phrase)
    return len(p.strip()) > 0 and p in hay_norm


STOP = set("""a an the and or of to in on for with by at from as is are was were be been being this that these those
it its into per via over under than then so not no any all each our we you they their there which who whom whose
will would shall should can could may might must also only more most less least new one""".split())

NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10, "eleven": 11, "twelve": 12, "a pair of": 2, "single": 1, "dual": 2}

MONEY = re.compile(r"(?:(?P<cur>\$|USD\s?|US\$\s?|£|€)\s?(?P<n>\d[\d,]*(?:\.\d+)?)\s?(?P<suf>[kKmM]\b|million\b|"
                   r"thousand\b|bn\b|billion\b)?|(?P<n2>\d[\d,]*(?:\.\d+)?)\s?(?P<suf2>[kKmM]\s|million\s|thousand\s)?"
                   r"\s?(?P<cur2>USD|dollars)\b)")
MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}


def money(text):
    out = []
    for m in MONEY.finditer(text or ""):
        n = m.group("n") or m.group("n2")
        suf = (m.group("suf") or m.group("suf2") or "").strip().lower()
        try:
            v = float(n.replace(",", "")) * MULT.get(suf, 1)
        except ValueError:
            continue
        out.append((v, m.group(0).strip(), m.start(), bool(suf)))
    return out


COUNT_NOUNS = {
    "node": "node", "nodes": "node", "server": "server", "servers": "server", "site": "site", "sites": "site",
    "region": "region", "regions": "region", "zone": "zone", "zones": "zone", "cluster": "cluster",
    "clusters": "cluster", "instance": "instance", "instances": "instance", "vm": "vm", "vms": "vm",
    "firewall": "firewall", "firewalls": "firewall", "appliance": "appliance", "appliances": "appliance",
    "database": "database", "databases": "database", "domain": "domain", "domains": "domain",
    "controller": "controller", "controllers": "controller", "broker": "broker", "brokers": "broker",
    "host": "host", "hosts": "host", "datacenter": "data center", "datacenters": "data center",
    "data-center": "data center", "data-centers": "data center", "switch": "switch", "switches": "switch",
    "router": "router", "routers": "router", "gateway": "gateway", "gateways": "gateway", "proxy": "proxy",
    "proxies": "proxy", "replica": "replica", "replicas": "replica", "shard": "shard", "shards": "shard",
    "subnet": "subnet", "subnets": "subnet", "environment": "environment", "environments": "environment",
    "tier": "tier", "tiers": "tier", "balancer": "load balancer", "balancers": "load balancer", "pod": "pod",
    "pods": "pod", "worker": "worker", "workers": "worker", "queue": "queue", "queues": "queue",
}
_NUM = r"(?<![\d,.])(?P<num>\d{1,3}(?:,\d{3})+|\d{1,6}|" + "|".join(sorted((k for k in NUMWORDS), key=len, reverse=True)) + r")"
_NOUNS = "|".join(sorted((re.escape(k) for k in COUNT_NOUNS), key=len, reverse=True))
COUNT = re.compile(r"\b" + _NUM + r"(?:\s*[x×]\s*|\s+|-)(?P<q>(?:[A-Za-z][\w/-]*\s+){0,2}?)(?P<noun>data[ -]centers?|"
                   r"load[ -]balancers?|" + _NOUNS + r")\b", re.I)
NOT_COUNT_AFTER = re.compile(r"^\s*(per|each|in each|for each|a|an)\b", re.I)
PRODUCT_BEFORE = re.compile(r"\b[A-Z][A-Za-z]+\s+$")      # a product name just before a year
PRODUCT_VERSION = re.compile(r"\s+((?:19|20)\d{2})\b")       # a product version just after the noun


def counts(text):
    out = []
    for m in COUNT.finditer(text or ""):
        noun = m.group("noun").lower().replace(" ", "-")
        noun = noun.replace("load-balancer", "balancer")
        key = COUNT_NOUNS.get(noun) or COUNT_NOUNS.get(noun.replace("data-", "data"))
        if not key:
            continue
        tail = text[m.end():m.end() + 14]
        if NOT_COUNT_AFTER.match(tail) or NOT_COUNT_AFTER.match(m.group("q") or ""):
            continue
        before = text[max(0, m.start() - 12):m.start()].lower()
        if re.search(r"(version|v|phase|wave|step|figure|table|section|§|q-|tier|level)\s*$", before):
            continue
        num = m.group("num").lower()
        n = NUMWORDS.get(num) if num in NUMWORDS else int(num.replace(",", ""))
        if num.isdigit() and len(num) == 4 and 1990 <= n <= 2099 and PRODUCT_BEFORE.search(text[max(0, m.start() - 30):m.start()]):
            continue    # "Server 2016 servers": 2016 names the product, it isn't a count
        q = " ".join(w for w in words(m.group("q")) if w not in STOP)
        ver = PRODUCT_VERSION.match(text[m.end():m.end() + 8])
        if ver:         # "51 Server 2016 servers": the version is part of what's counted
            q = (q + " " + ver.group(1)).strip()
        out.append((n, key, q, m.group(0), m.start()))
    return out


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                       "dec"], 1)}
DATE = re.compile(r"\b(?:(?P<iso>\d{4}-\d{2}-\d{2})|(?P<d>\d{1,2})[- ](?P<mon>[A-Z][a-z]{2,8})[- ,]+(?P<y>\d{4})|"
                  r"(?P<mon2>[A-Z][a-z]{2,8})\s+(?P<d2>\d{1,2}),?\s+(?P<y2>\d{4})|(?P<q>Q[1-4])\s+(?P<y3>\d{4})|"
                  r"(?P<mon3>[A-Z][a-z]{2,8})\s+(?P<y4>\d{4}))\b")


def dates(text):
    out = []
    for m in DATE.finditer(text or ""):
        g = m.groupdict()
        try:
            if g["iso"]:
                key = dt.date.fromisoformat(g["iso"]).isoformat()
            elif g["d"]:
                key = dt.date(int(g["y"]), MONTHS[g["mon"][:3].lower()], int(g["d"])).isoformat()
            elif g["d2"]:
                key = dt.date(int(g["y2"]), MONTHS[g["mon2"][:3].lower()], int(g["d2"])).isoformat()
            elif g["q"]:
                key = f"{g['y3']}-{g['q']}"
            else:
                key = f"{g['y4']}-{MONTHS[g['mon3'][:3].lower()]:02d}"
        except (KeyError, ValueError):
            continue
        out.append((key, m.group(0), m.start()))
    return out


# ---------------------------------------------------------------- projects
class Stop(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def project_dir(name):
    p = pathlib.Path(os.path.expanduser(str(name)))
    if p.is_dir() and (p.is_absolute() or os.sep in str(name) or "/" in str(name)):
        return p.resolve()
    root = kd.library_root()
    if not root:
        raise Stop("no library root: set Library root in memory/context/library.md, or give the project's path")
    p = root / "artifacts" / str(name)
    if not p.is_dir():
        raise Stop(f"no project folder {p}")
    return p.resolve()


def project_of(path):
    p = pathlib.Path(path).resolve()
    root = kd.library_root()
    if root:
        art = (root / "artifacts").resolve() if (root / "artifacts").exists() else None
        if art:
            try:
                rel = p.relative_to(art)
                return art / rel.parts[0] if len(rel.parts) > 1 else None
            except ValueError:
                pass
    for parent in p.parents:
        if parent.name in ("drafts", "diagrams", "reviews"):
            return parent.parent
    return None


def find_doc(project, name):
    """A file in the project (its drafts/ folder is looked in too), or a path."""
    p = pathlib.Path(os.path.expanduser(str(name)))
    if p.is_file():
        return p.resolve()
    if project:
        for c in (project / name, project / "drafts" / name):
            if c.is_file():
                return c.resolve()
    raise Stop(f"no file {name}" + (f" in {project}" if project else ""))


def drafts(project):
    d = project / "drafts"
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in DOC_SUFFIXES
                  and not p.name.startswith(("~$", ".")))


VERSIONED = re.compile(r"(?i)[\s_-]*v?(\d+(?:\.\d+)*)(?:[\s_-]*(?:draft|final))?$")


def newest_each(paths):
    """{a document's name without its version: its newest file} (1.10.2): the highest version when every file of it has one, and the time it was
    saved only between two of the same version: a copy or a restore gives an old draft today's time."""
    by = {}
    for p in paths:
        by.setdefault(VERSIONED.sub("", p.stem).strip().lower(), []).append(p)

    def key(p, every):
        return (tuple(int(x) for x in VERSIONED.search(p.stem).group(1).split(".")) if every else (), p.stat().st_mtime)
    return {k: max(ps, key=lambda p: key(p, all(VERSIONED.search(x.stem) for x in ps))) for k, ps in by.items()}


def newest(paths):
    """The newest version of the document that was saved last."""
    last = max(paths, key=lambda p: p.stat().st_mtime)
    return newest_each(paths)[VERSIONED.sub("", last.stem).strip().lower()]


def save_report(project, stem, kind, text):
    rev = project / "reviews"
    rev.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-") or "document"
    out = rev / f"{safe}-{kind}-{kd.today().isoformat()}.md"
    kit_save.text(out, text)
    return out
