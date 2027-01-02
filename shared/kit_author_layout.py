"""kit_author_layout: a book's page references after a new layout, and an illustration sheet for the designer (1.9.13). Its records are kit-author's
(author/more/), for you alone. Read-only on every manuscript, layout, and picture.

  cmd_pages     kit-author pages "TITLE": each page reference kept with a few words from the page it points to, found again in the new layout
  cmd_figures   kit-author figures "TITLE": each figure's source file, caption, and wanted size, with what its file says and the ones missing
  match(pages, off, refs)          what a new layout says of each reference, as evidence: nothing printed, nothing kept (1.10.2)
  from_captions(rows, title, blocks)    what a manuscript's captions would add or change, the same way
  measure(got, size, dpi)          a picture's dpi and shape at its printed size
  _keep(path, d, edits)            the one place either list is saved: the additions, changes, and drops you approved
  image(path)   {"w", "h", "dpi"} of a PNG or JPEG from its own header, None for what it doesn't say, or {} for a file Kit can't read that way

Words are matched as they're printed, without their punctuation. Standard library only (a PDF's pages need Poppler's pdftotext).
"""
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
from kit_author_after import proof_pages, printed_offset
from kit_author_extras import norm
from kit_authormore import _blocks, _book, _title

PAGES = 'kit-author pages "TITLE" [add "WHERE IT SAYS SO" PAGE "WORDS FROM THAT PAGE" | drop N | check NEW-LAYOUT [--page-one N] [--write]]'
FIGURES = ('kit-author figures "TITLE" [add "Figure 3" --caption "..." [--file PICTURE] [--size "4 x 3 in"] [--dpi 300] [--credit TEXT] | captions MANUSCRIPT | drop N] [--write]')
CAPTION = re.compile(r"(?i)^\s*((?:figure|fig\.|map|chart|table|plate|illustration|photo)\s+[a-z]?\d+(?:[.\-]\d+)?[a-z]?)\s*[.:\u2013\u2014]\s*(\S.*)$", re.S)


# ------------------------------------------------------------------ the one writer
def _keep(path, d, edits):
    """EDITS, in order: ("add", row) for a new row, which gets its number here, ("set", row, {field: value}), and ("drop", row)."""
    for what, r, *new in edits:
        if what == "add":
            r["id"] = desk.new_id(d)
            d["rows"].append(r)
        elif what == "set":
            r.update(new[0])
        else:
            desk.drop(d, r)
    desk.save(path, d, "kit-author")


# ------------------------------------------------------------------ page references after a new layout
def _joined(pages):
    """(every page's words in one string, [where each page's words begin]): so words that run over a page's end are still found. A line that's
    only the page's number, and a running head (the same first or last line on three pages or more), aren't part of what's written."""
    edge = {}
    split = [[x.strip() for x in t.splitlines() if x.strip()] for t in pages]
    bare = lambda x: norm(re.sub(r"^\s*\d{1,4}\s{2,}|\s{2,}\d{1,4}\s*$", " ", x))  # noqa: E731
    for ls in split:
        for x in {bare(y) for y in ls[:1] + ls[-1:]}:
            edge[x] = edge.get(x, 0) + 1
    text, starts = " ", []
    for ls in split:
        keep = [x for i, x in enumerate(ls) if not (i in (0, 1, len(ls) - 1, len(ls) - 2) and re.fullmatch(r"\W*(?:\d{1,4}|[ivxlc]{1,7})\W*", x) or i in (0, len(ls) - 1) and edge.get(bare(x), 0) > 2)]
        starts.append(len(text))
        words = norm(re.sub(r"(?<=[a-z])[-\u00ad]\n(?=[a-z])", "", "\n".join(keep)))
        text += words + " " if words else ""
    return text, starts


def _found(text, starts, words):
    """The sheets the words begin on, one for each time they're there. Looked for again from the next word on (1.10): "again and again and again"
    can begin once at the end of one page and once more, inside that, on the next. Two on one page that run into each other are one."""
    key, out, at, last = " " + norm(words) + " ", [], 0, None
    while True:
        at = text.find(key, at)
        if at < 0:
            return out
        sheet = max(i for i, s in enumerate(starts, 1) if s <= at + 1)
        if last is None or at - last >= len(key) - 1 or sheet != out[-1]:
            out.append(sheet)
            last = at
        at += 1


def match(pages, off, refs):
    """[{"ref", "sheets": where its words begin, "is": "same", "moved", "twice" or "gone", "page": the page to change it to}], by page. OFF is how
    many sheets come before page 1. Only a reference found once has a page to offer: None for one before page 1, and for one that's in doubt."""
    text, starts = _joined(pages)
    out = []
    for r in sorted(refs, key=lambda r: (r["page"], r["id"])):
        at = _found(text, starts, r["words"])
        how = "gone" if not at else "twice" if len(at) > 1 else "same" if at[0] - off == r["page"] else "moved"
        out.append({"ref": r, "sheets": at, "is": how, "page": at[0] - off if how == "moved" and at[0] > off else None})
    return out


def _ref(r):
    return f"{r['id']}. {r['where']}: page {r['page']}, \"{kd.clip(r['words'], 70)}\""


def cmd_pages(argv):
    argv = list(argv)
    first, write = desk.opt(argv, "--page-one"), desk.flag(argv, "--write")
    if not argv:
        raise desk.Fail(PAGES)
    title, rest = _title(argv[0]), argv[1:]
    path, d = _book("pages", rest[:1] in (["add"], ["drop"]) or bool(write))
    mine = [r for r in d["rows"] if r["book"] == title]
    if rest[:1] == ["add"] and len(rest) == 4:
        page, words = int(desk.number(rest[2], "the page", 1, 9999, True)), " ".join(rest[3].split())
        if len(norm(words).split()) < 4:
            raise desk.Fail("four words or more from the page it points to, as they're printed: fewer turn up in more than one place")
        if len(words) > 200:
            raise desk.Fail("a few words are enough: 200 characters at most")
        r = {"id": None, "book": title, "where": " ".join(rest[1].split())[:80], "page": page, "words": words, "on": kd.today().isoformat()}
        _keep(path, d, [("add", r)])
        print(_ref(r))
        return 0
    if rest[:1] == ["drop"] and len(rest) == 2:
        r = desk.find(mine, rest[1], "page reference", "where")
        _keep(path, d, [("drop", r)])
        print(f"Dropped: {r['where']}")
        return 0
    if rest[:1] == ["check"] and len(rest) == 2:
        if not mine:
            raise desk.Fail(f"no page references kept for {title}: {PAGES}")
        pages = proof_pages(rest[1])
        off = int(desk.number(first, "--page-one", 1, len(pages), True)) - 1 if first else printed_offset(pages)
        if off is None:
            raise desk.Fail("Kit can't tell the printed page numbers in that layout: --page-one N, the sheet whose printed number is 1")
        name = lambda s: f"page {s - off}" if s > off else f"sheet {s}, before page 1"  # noqa: E731
        got = {"same": [], "moved": [], "twice": [], "gone": []}
        for x in match(pages, off, mine):
            got[x["is"]].append(x)
        same, moved, twice, gone = got.values()
        for head, rows in (("Change these", [f"  {x['ref']['id']}. {x['ref']['where']}: page {x['ref']['page']} is now {name(x['sheets'][0])}" for x in moved]),
                           ("Found more than once: keep more of the words, or look", [f"  {_ref(x['ref'])}\n     now on {', '.join(name(s) for s in x['sheets'])}" for x in twice]),
                           ("Not found: the words changed, or were cut", [f"  {_ref(x['ref'])}" for x in gone])):
            if rows:
                print(f"{head} ({len(rows)}):\n" + "\n".join(rows))
        print(f"{title}: {desk.plural(len(mine), 'page reference')} against {pathlib.Path(rest[1]).name} ({len(pages)} pages): {len(same)} the same, {len(moved)} moved, {len(twice)} found more than once, {len(gone)} not found.")
        if write:
            kept = [("set", x["ref"], {"page": x["page"]}) for x in moved if x["page"]]
            if kept:
                _keep(path, d, kept)
            print(f"Kept {desk.plural(len(kept), 'new page')} here. Your manuscript wasn't changed: put each one in it yourself.")
        elif moved:
            print("Change them in the manuscript yourself; --write keeps the new pages here for the next layout.")
        return 1 if moved or twice or gone else 0
    if rest:
        raise desk.Fail(PAGES)
    for r in sorted(mine, key=lambda r: (r["page"], r["id"])):
        print(_ref(r))
    print(f"{desk.plural(len(mine), 'page reference')} for {title}. After a new layout: kit-author pages \"{title}\" check NEW-LAYOUT.pdf" if mine else
          f"No page references kept for {title}. kit-author pages \"{title}\" add \"ch. 3, see page 41\" 41 \"a few words printed on page 41\"")
    return 0


# ------------------------------------------------------------------ an illustration sheet for the designer
def image(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(4_000_000)
    except OSError:
        return {}
    n = lambda a, k: int.from_bytes(raw[a:a + k], "big")  # noqa: E731
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
        out, at = {"w": n(16, 4), "h": n(20, 4), "dpi": None}, 8
        while at + 12 <= len(raw) and raw[at + 4:at + 8] not in (b"IDAT", b"IEND"):
            if raw[at + 4:at + 8] == b"pHYs" and raw[at + 16:at + 17] == b"\x01" and n(at + 8, 4):
                out["dpi"] = round(n(at + 8, 4) * 0.0254)
            at += 12 + n(at, 4)
        return out
    if raw[:2] == b"\xff\xd8":
        at, dpi = 2, None
        while at + 9 < len(raw) and raw[at] == 0xFF:
            kind = raw[at + 1]
            if kind == 0xFF:                              # padding between two parts
                at += 1
                continue
            if kind == 0xE0 and raw[at + 4:at + 9] == b"JFIF\0" and n(at + 12, 2) > 1:
                dpi = {1: n(at + 12, 2), 2: round(n(at + 12, 2) * 2.54)}.get(raw[at + 11])
            if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
                return {"w": n(at + 7, 2), "h": n(at + 5, 2), "dpi": dpi}
            at += 2 + max(2, n(at + 2, 2))
    return {}


PER = {"in": 1, "cm": 2.54, "mm": 25.4}


def _size(text):
    """(wide, high, "in", "cm" or "mm") from "4 x 3 in". "4 in x 3 cm" is each side in its own unit, said in the second's (1.10)."""
    m = re.fullmatch(r"(?i)\s*(\d+(?:\.\d+)?)\s*(in|inch|inches|\"|cm|mm)?\s*(?:x|\u00d7|by)\s*(\d+(?:\.\d+)?)\s*(in|inch|inches|\"|cm|mm)\s*", text or "")
    if not m or not float(m.group(1)) or not float(m.group(3)):
        raise desk.Fail(f"--size is the printed size, like \"4 x 3 in\" or \"10 x 8 cm\", not {text!r}")
    a, b = ({"cm": "cm", "mm": "mm"}.get(u.lower(), "in") for u in (m.group(2) or m.group(4), m.group(4)))
    return float(m.group(1)) * (1 if a == b else PER[b] / PER[a]), float(m.group(3)), b


def measure(got, size, dpi):
    """{"dpi": what the picture GOT comes to at the printed SIZE, "small": under the DPI wanted, "shape": not the size's shape}"""
    w, h, unit = _size(size)
    per = PER[unit]
    real = round(min(got["w"] * per / w, got["h"] * per / h))
    return {"dpi": real, "small": real < dpi, "shape": abs(got["w"] / got["h"] - w / h) > .03 * w / h}


def _look(r):
    """([what the file says], [what's wrong]) for one figure."""
    said, wrong = [], []
    if not r["file"]:
        return said, ["NO SOURCE FILE NAMED"]
    p = pathlib.Path(r["file"])
    if not p.is_file():
        return said, ["FILE MISSING"]
    got = image(p)
    if not got:
        return [f"{p.suffix.lstrip('.').upper() or 'this kind of'} file: Kit can't read its size, so open it to check"], wrong
    said.append(f"{got['w']} x {got['h']} pixels" + (f", {got['dpi']} dpi by its own tag" if got["dpi"] else ", and the file doesn't say its dpi"))
    if r["size"]:
        at = measure(got, r["size"], r["dpi"])
        said.append(f"{at['dpi']} dpi at {r['size']}")
        if at["small"]:
            wrong.append(f"TOO SMALL for {r['dpi']} dpi at that size")
        if at["shape"]:
            wrong.append("its shape isn't the wanted size's: it will be cropped or need a new size")
    return said, wrong


NEW = {"file": "", "caption": "", "size": "", "dpi": 300, "credit": ""}


def _label(s):
    return re.sub(r"(?i)^fig\.\s*", "Figure ", " ".join(s.split()))[:40]


def from_captions(rows, title, blocks):
    """The edits a manuscript's captions ask for: a figure not on the list yet, or one whose caption reads differently now."""
    have, edits = {}, []
    for r in rows:
        if r["book"] == title:
            have.setdefault(r["name"].lower(), [r, r["caption"]])
    for b in blocks:
        m = CAPTION.match(b.text)
        if not m or len(b.text) > 400:                # a paragraph that long is the book's text, not a caption
            continue
        name, text = _label(m.group(1)), " ".join(m.group(2).split())
        now = have.get(name.lower())
        if not now:
            r = dict(NEW, id=None, book=title, name=name, caption=text)
            have[name.lower()] = [r, text]
            edits.append(("add", r))
        elif now[1] != text:
            now[1] = text
            edits.append(("set", now[0], {"caption": text}))
    return edits


def cmd_figures(argv):
    argv = list(argv)
    f, caption, size, dpi, credit, write = desk.opt(argv, "--file"), desk.opt(argv, "--caption"), desk.opt(argv, "--size"), desk.opt(argv, "--dpi"), desk.opt(argv, "--credit"), desk.flag(argv, "--write")
    if not argv:
        raise desk.Fail(FIGURES)
    title, rest = _title(argv[0]), argv[1:]
    path, d = _book("figures", bool(rest))
    mine = [r for r in d["rows"] if r["book"] == title]
    if rest[:1] == ["add"] and len(rest) == 2:
        r = next((r for r in mine if r["name"].lower() == _label(rest[1]).lower()), None)
        if size:
            _size(size)
        n = int(desk.number(dpi, "--dpi", 72, 2400, True)) if dpi else None
        if not r and not caption:
            raise desk.Fail("a new figure needs its --caption, as it will be printed")
        given = {"file": str(pathlib.Path(f).expanduser().resolve()) if f else None, "caption": caption and " ".join(caption.split())[:500], "size": size and " ".join(size.split()), "dpi": n,
                 "credit": credit and " ".join(credit.split())[:120]}
        edits = [] if r else [("add", dict(NEW, id=None, book=title, name=_label(rest[1])))]
        _keep(path, d, edits + [("set", r or edits[0][1], {k: v for k, v in given.items() if v is not None})])
    elif rest[:1] == ["captions"] and len(rest) == 2:
        edits = from_captions(d["rows"], title, _blocks(rest[1]))
        if edits:
            _keep(path, d, edits)
        added, changed = (sum(e[0] == what for e in edits) for what in ("add", "set"))
        print(f"{desk.plural(added, 'figure')} added and {desk.plural(changed, 'caption')} changed from {pathlib.Path(rest[1]).name}: only lines like \"Figure 3. Caption\" are read, and nothing else of it is kept.")
    elif rest[:1] == ["drop"] and len(rest) == 2:
        r = desk.find(mine, rest[1], "figure")
        _keep(path, d, [("drop", r)])
        print(f"Dropped {r['name']}. Its file is where it was.")
    elif rest:
        raise desk.Fail(FIGURES)
    mine = sorted((r for r in d["rows"] if r["book"] == title), key=lambda r: [int(x) if x.isdigit() else 0 for x in re.split(r"(\d+)", r["name"])] + [r["id"]])
    if not mine:
        print(f"No figures kept for {title}. {FIGURES}")
        return 0
    page, bad = [f"# Illustrations: {title}", "", f"{desk.plural(len(mine), 'figure')}, {kd.fmt(kd.today())}. The files come separately.", ""], 0
    for r in mine:
        said, wrong = _look(r)
        bad += bool(wrong)
        name = pathlib.Path(r["file"]).name if r["file"] else ""
        want = (f"{r['size']} at {r['dpi']} dpi" if r["size"] else "no size given")
        print(f"{r['id']}. {r['name']}: {name or 'no file'}; wanted: {want}" + (f"; {'; '.join(said)}" if said else "") + (f"\n     {'; '.join(wrong)}" if wrong else "") + f"\n     {r['caption']}" + (f"\n     Credit: {r['credit']}" if r["credit"] else ""))
        if wrong[:1] == ["FILE MISSING"]:
            print(f"     it was at {r['file']}")
        page += [f"## {r['name']}", "", f"- Source file: {name or 'none yet'}", f"- Caption: {r['caption']}", f"- Wanted size: {want}"] + [f"- The file: {x}" for x in said] + [f"- Credit: {r['credit']}"] * bool(r["credit"]) + [f"- **{x}**" for x in wrong] + [""]
    print(f"{desk.plural(len(mine), 'figure')} for {title}; {bad} with something to settle." if bad else f"{desk.plural(len(mine), 'figure')} for {title}, each with its file.")
    if write:
        print(f"Drafted: {desk.draft('illustrations-' + re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')[:60], chr(10).join(page).rstrip() + chr(10))}, for you to send with the files: captions and file names, and nothing else of the book.")
    return 1 if bad else 0
