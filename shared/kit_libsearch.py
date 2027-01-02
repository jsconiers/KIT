"""kit_libsearch: finding a document in the library's catalog (1.9.7). Moved out of kit-library with the reading of text
(kit_libtext): what's asked, turned into a query the catalog can't be broken by; the Bible references a document cites; and the
search itself, one hit for each piece of work.

  fts_query(words)            a safe full-text query from what someone typed: words quoted, "phrases" kept, OR / AND / NOT kept,
                              word* a prefix
  search(cfg, db, words, coll, tag, ext, ref, year, limit, offset, closed)
                              (hits, total): by words, by a Bible reference, by collection, tag, kind of file, or year; a sermon saved
                              as Word and as PDF is one hit, with the other named beside it
  find_refs(text, strict=True, cap=500)    [(book, chapter, verse, last verse)] cited in TEXT
  ref_label(book, ch, v1, v2), parse_ref(text)   John 3:16-18; one reference from what was typed, or NotARef (a ValueError)
  BOOKS, CHAPTERS             the books, and how many chapters each has

  nth(n)                                  1st, 2nd, 3rd
  asks(kit), keep_asks(kit, rows)         the questions you've saved with the document each should find (library/asks.json)
  try_asks(rows, find, top=5)             each one asked again: [{"q", "path", "title", "place" (0: not in the first TOP),
                                          "there" (the document is still cataloged)}]. FIND(words, limit) gives the hits

The catalog is opened, and who may see a document decided, by kit-library: this module is handed both. kit-library keeps every one
of these names. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re

BOOKS = [("Genesis", 50, "Gen Gn"), ("Exodus", 40, "Exod Ex"), ("Leviticus", 27, "Lev Lv"),
         ("Numbers", 36, "Num Nm"), ("Deuteronomy", 34, "Deut Dt"), ("Joshua", 24, "Josh"),
         ("Judges", 21, "Judg Jdg"), ("Ruth", 4, ""), ("1 Samuel", 31, "Sam"), ("2 Samuel", 24, ""),
         ("1 Kings", 22, "Kgs"), ("2 Kings", 25, ""), ("1 Chronicles", 29, "Chron Chr"), ("2 Chronicles", 36, ""),
         ("Ezra", 10, ""), ("Nehemiah", 13, "Neh"), ("Esther", 10, "Esth"), ("Job", 42, ""),
         ("Psalms", 150, "Psalm Ps Psa Pss"), ("Proverbs", 31, "Prov Prv"), ("Ecclesiastes", 12, "Eccl Eccles Ecc"),
         ("Song of Solomon", 8, "Song of Songs|SOS"), ("Isaiah", 66, "Isa"), ("Jeremiah", 52, "Jer"),
         ("Lamentations", 5, "Lam"), ("Ezekiel", 48, "Ezek Eze"), ("Daniel", 12, "Dan"), ("Hosea", 14, "Hos"),
         ("Joel", 3, ""), ("Amos", 9, ""), ("Obadiah", 1, "Obad"), ("Jonah", 4, "Jon"), ("Micah", 7, "Mic"),
         ("Nahum", 3, "Nah"), ("Habakkuk", 3, "Hab"), ("Zephaniah", 3, "Zeph"), ("Haggai", 2, "Hag"),
         ("Zechariah", 14, "Zech"), ("Malachi", 4, "Mal"), ("Matthew", 28, "Matt Mt"), ("Mark", 16, "Mk Mrk"),
         ("Luke", 24, "Lk"), ("John", 21, "Jn Jhn"), ("Acts", 28, ""), ("Romans", 16, "Rom"),
         ("1 Corinthians", 16, "Cor"), ("2 Corinthians", 13, ""), ("Galatians", 6, "Gal"), ("Ephesians", 6, "Eph"),
         ("Philippians", 4, "Phil Php"), ("Colossians", 4, "Col"), ("1 Thessalonians", 5, "Thess Thes"),
         ("2 Thessalonians", 3, ""), ("1 Timothy", 6, "Tim"), ("2 Timothy", 4, ""), ("Titus", 3, ""),
         ("Philemon", 1, "Phlm Philem"), ("Hebrews", 13, "Heb"), ("James", 5, "Jas"), ("1 Peter", 5, "Pet"),
         ("2 Peter", 3, ""), ("1 John", 5, ""), ("2 John", 1, ""), ("3 John", 1, ""), ("Jude", 1, ""),
         ("Revelation", 22, "Rev Revelations")]
CHAPTERS = {b: n for b, n, _ in BOOKS}
# Book names that are also everyday words or names: in running text they count only when capitalized.
AMBIGUOUS = {"job", "acts", "numbers", "mark", "ruth", "judges", "kings", "james", "song", "jude", "amos", "joel",
             "titus", "daniel", "john", "luke", "peter", "timothy", "esther", "jonah", "ezra", "hosea", "micah",
             "nahum", "revelation", "romans", "hebrews", "lamentations", "chronicles", "samuel", "philemon"}


def _book_words():
    """word (lowercase) -> (base book, numbered?, is abbreviation)."""
    words = {}
    for name, _, abbrs in BOOKS:
        numbered = name[0].isdigit()
        base = name.split(" ", 1)[1] if numbered else name
        words.setdefault(base.lower(), (base, numbered, False))
        for a in [x for x in re.split(r"[ |]", abbrs.replace("Song of Songs", "Song_of_Songs")) if x]:
            a = a.replace("_", " ")
            words.setdefault(a.lower(), (base, numbered, len(a) <= 5 and a.lower() not in ("psalm", "song of songs")))
    for w in ("john", "jn", "jhn"):
        words[w] = ("John", True, words[w][2])        # 1 John with a number, the Gospel without one
    return words


BOOK_WORDS = _book_words()
_names = sorted(BOOK_WORDS, key=len, reverse=True)
REF_RX = re.compile(
    r"(?<![A-Za-z0-9])(?:(?P<num>[123]|iii|ii|i|1st|2nd|3rd|first|second|third)\s*)?"
    r"(?P<book>" + "|".join(re.escape(n).replace(r"\ ", " ").replace(" ", r"\s+") for n in _names) + r")\.?"
    r"\s*(?P<ch>\d{1,3})(?:(?::\s*|\.)(?P<v1>\d{1,3})(?:\s*[-–—]\s*(?P<v2>\d{1,3}))?)?(?![0-9])",
    re.I)
ORDINAL = {"1": "1", "2": "2", "3": "3", "i": "1", "ii": "2", "iii": "3", "1st": "1", "2nd": "2", "3rd": "3",
           "first": "1", "second": "2", "third": "3"}


def find_refs(text, strict=True, cap=500):
    """Scripture references in text: [(book, chapter, first verse, last verse)]. strict: everyday-word
    book names count only capitalized, and abbreviations only with a verse (Rom 8:28, not Rom 8)."""
    out, seen = [], set()
    for m in REF_RX.finditer(text or ""):
        word = re.sub(r"\s+", " ", m.group("book"))
        base, numbered, abbr = BOOK_WORDS[word.lower()]
        raw = m.group("num") or ""
        num = ORDINAL.get(raw.lower())
        if strict:
            if not word[0].isupper() and (word.lower() in AMBIGUOUS or abbr):
                continue
            if abbr and not m.group("v1") and base != "Psalms":
                continue
            if raw.lower() in ("i", "ii", "iii") and not raw.isupper():
                num = None                        # the word "i", not a Roman numeral
        if numbered:
            if num:
                book = f"{num} {base}"
            elif base == "John":
                book = "John"
            else:
                continue                          # "Samuel 3": which one?
        else:
            book = base                           # a number before Genesis is just a number
        if book not in CHAPTERS:
            continue
        ch = int(m.group("ch"))
        v1 = int(m.group("v1")) if m.group("v1") else None
        v2 = int(m.group("v2")) if m.group("v2") else v1
        if CHAPTERS[book] == 1 and v1 is None:
            ch, v1, v2 = 1, ch, ch                # Jude 3 is verse 3
        if not 1 <= ch <= CHAPTERS[book] or (v1 is not None and not 1 <= v1 <= 176):
            continue
        if v2 is not None and v1 is not None and v2 < v1:
            v2 = v1
        key = (book, ch, v1, v2)
        if key not in seen:
            seen.add(key)
            out.append(key)
            if len(out) >= cap:
                break
    return out


def ref_label(book, ch, v1, v2):
    name = "Psalm" if book == "Psalms" else book
    if v1 is None:
        return f"{name} {ch}"
    return f"{name} {ch}:{v1}" + (f"-{v2}" if v2 and v2 != v1 else "")


class NotARef(ValueError):
    pass


def parse_ref(text):
    refs = find_refs(text, strict=False, cap=1)
    if not refs:
        raise NotARef(f"not a Bible reference: {text!r} (like John 3:16, Psalm 23, or 1 Cor 13)")
    return refs[0]


def fts_query(words):
    """A safe FTS5 query from what someone typed: words are quoted (so punctuation can't break it),
    "phrases" stay phrases, OR / AND / NOT stay operators, word* stays a prefix search."""
    out = []
    for tok in re.findall(r'"[^"]*"|\S+', words):
        if tok in ("OR", "AND", "NOT"):
            if out and out[-1] not in ("OR", "AND", "NOT"):
                out.append(tok)
            continue
        star = tok.endswith("*") and not tok.startswith('"')
        tok = tok.strip('"').rstrip("*").replace('"', "")
        if not re.search(r"\w", tok):
            continue
        out.append(f'"{tok}"' + ("*" if star else ""))
    while out and out[-1] in ("OR", "AND", "NOT"):
        out.pop()
    return " ".join(out)


def piece(path, title):
    """What makes two files one piece of work: the same folder, and the same title in letters and figures."""
    return os.path.dirname(path) + "\0" + re.sub(r"[^a-z0-9]+", "", title.lower())


def search(cfg, db, words="", coll=None, tag=None, ext=None, ref=None, year=None, limit=10, offset=0, closed=None):
    """(the hits, how many there are in all). COLL is a collection's own name and TAG a tag as it's stored; CLOSED(row) says why a
    document may not be shown to whoever is asking (a texted question), or nothing: such rows are left out before they're counted."""
    where, args, source = [], [], "docs d"
    rank = "0"
    if words:
        q = fts_query(words)
        if not q:
            return [], 0
        # The words first, then each document they're in (CROSS JOIN keeps that order). Left to choose, SQLite began with a collection's documents and looked the
        # words up afresh for every one: minutes in a library of 50,000 (1.10.1).
        source = "fts CROSS JOIN docs d ON d.id = fts.rowid"
        where.append("fts MATCH ?")
        args.append(q)
        # bm25 is negative (lower is better), so a collection's weight above 1 lifts its documents.
        weights = " ".join(f"WHEN '{c['name']}' THEN {float(c.get('weight', 1.0)):.3f}" for c in cfg["collections"]
                           if re.fullmatch(r"[a-z0-9:-]+", c["name"]))
        rank = f"bm25(fts, 10.0, 3.0, 4.0, 1.0) * (CASE d.collection {weights} ELSE 1.0 END)" if weights \
            else "bm25(fts, 10.0, 3.0, 4.0, 1.0)"
    if ref:
        book, ch, v1, v2 = parse_ref(ref)
        sub = "SELECT doc FROM refs WHERE book=? AND chapter=?"
        rargs = [book, ch]
        if v1 is not None:
            sub += " AND (v1 IS NULL OR (v1 <= ? AND IFNULL(v2, v1) >= ?))"
            rargs += [v2 or v1, v1]
        where.append(f"d.id IN ({sub})")
        args += rargs
    if coll:
        where.append("d.collection = ?")
        args.append(coll)
    if tag:
        where.append("d.tags LIKE ?")
        args.append(f"% {tag} %")
    if ext:
        e = ext.lower().lstrip(".")
        if e in ("media", "audio", "video"):
            where.append("d.kind = 'media'")
        elif e in ("word", "doc"):
            where.append("d.ext IN ('.doc', '.docx')")
        elif e in ("powerpoint", "slides", "ppt"):
            where.append("d.ext IN ('.ppt', '.pptx', '.key')")
        else:
            where.append("d.ext = ?")
            args.append("." + e)
    if year:
        where.append("strftime('%Y', d.mtime, 'unixepoch', 'localtime') = ?")
        args.append(str(year))
    if not words and not ref and not (coll or tag or ext or year):
        return [], 0
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    order = f"{rank}, d.mtime DESC, d.id" if words else "d.mtime DESC, d.id"            # the number last, so two that tie keep their places from page to page (1.10.1)
    if ref and not words:
        order = "(SELECT COUNT(*) FROM refs r WHERE r.doc = d.id) DESC, d.mtime DESC, d.id"
    rows = db.execute(f"SELECT d.id, d.path, d.collection, d.title, d.ext, d.mtime, d.tags, d.area, d.rel, d.status "
                      f"FROM {source}{sql_where} ORDER BY {order}", args)
    # All of them are looked at (1.9.13: stopped at 400, the count was wrong and the later pages empty), one at a time, and only this page's are kept
    # (1.10.1). One result per piece of work: "Sermon.docx" and "Sermon.pdf" side by side are one hit, however far apart they rank.
    seen, page = set(), {}
    for r in rows:
        if closed and closed(r):
            continue
        key = piece(r[1], r[3])
        if key in page:
            page[key].append(r)
        elif key not in seen:
            if offset <= len(seen) < offset + limit:
                page[key] = [r]
            seen.add(key)
    total = len(seen)
    out = []
    prefer = [".docx", ".doc", ".pages", ".rtf", ".odt", ".scriv", ".md", ".txt", ".pptx", ".key", ".pdf"]
    for g in page.values():
        best = sorted(g, key=lambda r: prefer.index(r[4]) if r[4] in prefer else len(prefer))[0]
        c = next((x for x in cfg["collections"] if x["name"] == best[2]), {"label": best[2]})
        stem = os.path.splitext(best[1])[0] + "."
        also = {r[0]: (r[1], r[4]) for r in g if r[0] != best[0]}
        for i, p, e in db.execute("SELECT id, path, ext FROM docs WHERE path >= ? AND path < ? AND id != ?",     # by the catalog's own index of paths: "/" comes after "."
                                  (stem, stem[:-1] + "/", best[0])):
            if "/" not in p[len(stem):]:
                also[i] = (p, e)
        hit = {"id": best[0], "title": best[3], "collection": best[2], "label": c.get("label", best[2]),
               "path": best[1], "ext": best[4].lstrip("."), "modified": dt.date.fromtimestamp(best[5]).isoformat()
               if best[5] else None, "tags": best[6].split(), "area": best[7],
               "also": [{"id": i, "path": p, "ext": e.lstrip(".")} for i, (p, e) in sorted(also.items())]}
        if words:
            snip = db.execute("SELECT snippet(fts, 3, '[', ']', '...', 14) FROM fts WHERE fts MATCH ? AND rowid = ?",
                              (fts_query(words), best[0])).fetchone()
            hit["snippet"] = re.sub(r"\s+", " ", snip[0]).strip() if snip and snip[0] else ""
        if ref:
            book, ch, v1, v2 = parse_ref(ref)
            cites = db.execute("SELECT book, chapter, v1, v2 FROM refs WHERE doc=? AND book=? AND chapter=?",
                               (best[0], book, ch)).fetchall()
            hit["cites"] = [ref_label(*x) for x in cites][:6]
        out.append(hit)
    return out, total


# ------------------------------------------------------------------ does search still find it? (1.9.7)
ASKS = "library/asks.json"


def nth(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def asks(kit):
    """[{"q", "path", "title", "added"}]; a file that can't be read is said by kit_read, and reads as none saved."""
    import kit_read
    d = kit_read.data(pathlib.Path(kit) / ASKS, {}, what="so your saved questions weren't tried", kit=kit)
    return [a for a in d.get("asks", []) if isinstance(a, dict) and a.get("q") and a.get("path")]


def keep_asks(kit, rows):
    import kit_read
    import kit_save
    p = pathlib.Path(kit) / ASKS
    kit_read.keep(p, kit)
    d = kit_read.data(p, {}, what="so your saved questions weren't tried", kit=kit)
    left = [a for a in d.get("asks", []) if not (isinstance(a, dict) and a.get("q") and a.get("path"))] if isinstance(d.get("asks", []), list) else []
    kit_save.as_json(p, dict(d, asks=rows + left))          # what a later Kit put beside them stays (1.10.2)


def try_asks(rows, find, top=5, known=None):
    """Ask each saved question again. FIND(words, limit) -> the hits, as search gives them; KNOWN(path) -> whether the catalog has it."""
    out = []
    for a in rows:
        hits = find(a["q"], max(top, 25))
        paths = [[h["path"]] + [x["path"] for x in h.get("also", [])] for h in hits]
        at = next((i for i, group in enumerate(paths, 1) if a["path"] in group), 0)
        out.append({"q": a["q"], "path": a["path"], "title": a.get("title", ""), "place": at if 0 < at <= top else 0, "seen_at": at,
                    "there": bool(known(a["path"])) if known else True})
    return out
