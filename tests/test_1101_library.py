#!/usr/bin/env python3
"""Kit 1.10.1 on the library and its books: a search that keeps one page, a passage half remembered, marks carried to a new edition, missing volumes, a
table in black and white, a withdrawn source, and a term used before it's explained. Made-up documents in throwaway Kits.

Run: python3 tests/test_1101_library.py
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sys
import zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, check, done, new_kit, put, run, tmp  # noqa: E402

home, kit = new_kit()
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def go(tool, *a):
    r = run(home, tool, *[str(x) for x in a])
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)}: no traceback", r[2])
    return r


def refused(tool, *a):
    rc, out, err = go(tool, *a)
    return rc == 1 and not out.strip() and err.startswith(tool + ":")


def r_(text, look=""):
    return f'<w:r>{f"<w:rPr>{look}</w:rPr>" if look else ""}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def p_(*runs, style=""):
    return "<w:p>" + (f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else "") + "".join(x if x.startswith("<") else r_(x) for x in runs) + "</w:p>"


def word(path, body, **parts):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document {W_NS}><w:body>{body}</w:body></w:document>')
        z.writestr("word/styles.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:styles {W_NS}><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>')
        for name, text in parts.items():
            z.writestr(name.replace("__", "/").replace("_rels", ".rels") if "/" not in name else name, text)
    return path


# ---------------------------------------------------------------- a made-up library, put straight into a catalog
os.environ.update(KIT_DIR=str(kit), HOME=str(home), USERPROFILE=str(home))
put(kit / "library/collections.json", {"collections": [
    {"name": "papers", "folders": [str(home / "papers")]}, {"name": "sets", "folders": [str(home / "sets")]},
    {"name": "work", "folders": [str(home / "work")], "classification": "work"}]})
loader = importlib.machinery.SourceFileLoader("kit_library_1101", str(BIN / "kit-library"))
lib = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_library_1101", loader))
loader.exec_module(lib)
db = lib.connect()


def keep(rel, body="", title=None, mtime=1.7e9, tags=(), on_disk=False):
    path = home / rel
    if on_disk:
        put(path, body)
        mtime = path.stat().st_mtime
    coll, inside = rel.split("/", 1)
    parts = inside.split("/")
    n = lib.catalog.store(db, {"path": str(path), "collection": coll, "rel": inside, "area": parts[0] if len(parts) > 1 else "", "title": title or lib.clean_title(path.stem),
                               "ext": path.suffix, "kind": "document", "size": len(body.encode()), "mtime": mtime, "tags": list(tags)}, body, "ok", lib.find_refs(body))
    db.commit()
    return n


# ---------------------------------------------------------------- 270: a page at a time
print("a page at a time")
for i in range(60):                                       # the same words and the same day: only the number can order them
    keep(f"papers/tie/Harbor note {i:02}.docx", "the harbor at evening " + "calm " * (i % 3))
    if i % 4 == 0:
        keep(f"papers/tie/Harbor note {i:02}.pdf", "the harbor at evening, as printed, with a good many more words in it than the other copy has " * 3, mtime=1.6e9)
for i in range(6):
    keep(f"work/Harbor plan {i}.docx", "the harbor at evening")
cfg = lib.load_config()
whole, total = lib.search(cfg, db, "harbor", limit=1000)
paged = [h for off in range(0, total + 7, 7) for h in lib.search(cfg, db, "harbor", limit=7, offset=off)[0]]
check(total == 66 and len(whole) == 66 and paged == whole, "the pages put together are the whole list, each piece once", (total, len(whole), len(paged)))
check(all(len(h["also"]) == (1 if int(h["title"][-2:]) % 4 == 0 else 0) for h in whole if h["collection"] == "papers"), "a piece's other copy is beside it, however far down it ranks", whole[:2])
check(lib.search(cfg, db, "harbor", limit=10, offset=66) == ([], 66), "past the end: nothing, and the count still right")
safe, n = lib.search(cfg, db, "harbor", limit=1000, safe=True)
check(n == 60 and not [h for h in safe if h["collection"] == "work"], "a texted search leaves work out of the list and of the count", n)
got = {"rows": 0, "most": 0}


class Slow:
    """The catalog, counting how many rows of the long list are held at once."""
    def execute(self, sql, args=()):
        cur = db.execute(sql, args)
        if "ORDER BY" not in sql:
            return cur

        class Rows:
            def __iter__(self):
                for row in cur:
                    got["rows"] += 1
                    yield row

            def fetchall(self):
                got["most"] = len(cur.fetchall())
                return []
        return Rows()


lib.kit_libsearch.search(cfg, Slow(), "harbor", limit=5)
check(got["rows"] == 81 and got["most"] == 0, "the long list is gone through row by row, never fetched whole", got)
# the folders' real places, found once for a search: the same answer as one by one, links and capitals included
if os.name != "nt":
    for d in ("care", "letters", "drafts"):
        put(kit / d / "a.txt", "x")
    (home / "papers").mkdir(exist_ok=True)
    (home / "papers/in-care").symlink_to(kit / "care")
    (home / "papers/one.txt").symlink_to(kit / "letters/a.txt")
    (home / "papers/fine.txt").symlink_to(kit / "drafts/a.txt")
    places = lib.conf.Places(cfg)
    for path, want in ((home / "papers/in-care/a.txt", "care"), (home / "papers/one.txt", "letters"), (home / "papers/fine.txt", None), (kit / "CARE/a.txt", "care"),
                       (home / "papers/../work/x.txt", "work"), (home / "Documents/Kit Output/Letters/x.docx", "letters"), (home / "papers/plain.txt", None)):
        why = lib.conf.text_closed_reason(cfg, str(path), None, "", places)
        check((want in why if want else why is None) and why == lib.conf.text_closed_reason(cfg, str(path)), f"closed to texts or not: {path.name} in {path.parent.name}", why)

# the words are looked up once, whatever else the search is narrowed by: begun from the collection, they were looked up again for each of its documents
for how in ({"coll": "papers"}, {"ref": "John 3"}, {"tag": "class"}, {"year": "2023"}):
    said = []
    db.set_trace_callback(said.append)
    lib.search(lib.conf.load_config(), db, words="record", **how)
    db.set_trace_callback(None)
    plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + next(x for x in said if "MATCH" in x))]
    check("fts" in plan[0] and " d " in plan[1] + " ", f"the words first, with {how}", plan)

# ---------------------------------------------------------------- 273: a passage you half remember
print("a passage half remembered")
filler = "The pilots kept their own book of the weather and nobody thought to ask them for it until the winter was over. " * 30
scan = keep("papers/old/Lights of the coast.pdf", filler + "He said the keeper of the larnp never once aban-\ndoned his stairs, though the rnist came in for eleven nights. " + filler)
other = keep("papers/old/Lamps.txt", "Lamp, keeper, stairs, mist, nights: an index of words, abandoned. " * 20)
rc, out, err = go("kit-library", "passage", "keeper of the lamp never abandoned his stairs though the mist")
check(rc == 0 and f"#{scan}" in out.splitlines()[0] + out.splitlines()[1] and '"lamp" reads "larnp"' in out and "never once abandoned his stairs" in out, "found through a misread word and a broken one", (rc, out, err))
check(f"#{other}" not in out and "page numbers" in out, "the same words out of order aren't the passage", out)
rc, out, err = go("kit-library", "passage", "the keeper of the lamp sailed away to Boston harbor forever")
check(rc == 0 and out.startswith("No passage"), "most of the words have to be there", (rc, out, err))
check(refused("kit-library", "passage", "of the lamp"), "one word and some small ones are too few")
year = keep("papers/old/Years.txt", "The great storm broke the harbor wall in 1844 and nobody rebuilt it.")
rc, out, err = go("kit-library", "passage", "storm broke the harbor wall in 1843", "--json")
hit = json.loads(out)["results"][0]
check(hit["id"] == year and ["1843", None] in hit["pairs"], "another year is never taken for the one you gave", hit)
keep("work/Wall.txt", "The storm broke the harbor wall in 1843.")
rc, out, err = go("kit-library", "passage", "storm broke the harbor wall in 1843", "--json", "--safe")
check(rc == 0 and [h["id"] for h in json.loads(out)["results"]] == [year], "a texted question doesn't get a work document's words", out + err)

# ---------------------------------------------------------------- 274: marks carried to a new edition
print("marks carried over")
HI = '<w:highlight w:val="yellow"/>'
old = word(tmp / "old.docx", p_("Tides", style="Heading1") + p_("First. ", r_("The ferry does not sail after ", HI), r_("nine in the evening.", HI), " Second.")
           + '<w:commentRangeStart w:id="1"/>' + p_("Every pilot signs the harbor book before the tide turns.") + '<w:commentRangeEnd w:id="1"/>'
           + p_(r_("The old lighthouse on the point was lit with whale oil.", HI)) + p_(r_("See above.", HI)) + p_("Not marked at all."))
new = put(tmp / "new.md", "# Sailing\n\nIt's settled: the ferry does sail after nine in the evening.\n\n# The book\n\nEvery pilot signs the harbor book before the tide turns.\n\nSee above.\n\nSee above.\n")
rc, out, err = go("kit-library", "marks", old, new)
check(rc == 1 and "The book, paragraph 1: the same words" in out and "(Tides)" in out, "a commented passage, in its new place", (rc, out, err))
check('"not" is gone' in out and "Sailing, paragraph 1: reworded" in out, "a word that turns the meaning is never the same", out)
check("whale oil" in out and "NOT FOUND" in out and "In 2 places" in out and "4 marks: 1 the same, 1 reworded, 1 in more than one place, 1 not found" in out, "gone, and in two places", out)
check("Not marked" not in out, "only what was marked", out)
rc, out, err = go("kit-library", "marks", put(tmp / "plain.md", "Nothing here.\n"), new)
check(rc == 0 and out.startswith("No marks in plain.md"), "no marks", (rc, out, err))
rc, out, err = go("kit-library", "marks", new, "--marks", put(tmp / "list.txt", "- Every pilot signs the harbor book before the tide turns.\n"))
check(rc == 0 and "1 the same" in out, "a list of passages", (rc, out, err))
check(refused("kit-library", "marks", new), "one file and no list")

# ---------------------------------------------------------------- 275: missing volumes
print("missing volumes")
rc, out, err = go("kit-library", "volumes")
check(rc == 0 and out.startswith("No set in the catalog"), "no sets", (rc, out, err))
for t in ("Harbor Commentary, Vol. 1 - Tides", "Harbor Commentary Vols. 2-3", "The Harbor Commentary, Volume V", "Harbor Commentary vol 6", "Coast Guide Vol 1", "Coast Guide Vol 2",
          "Pilot Letters Volume 1 of 3", "Pilot Letters Volume 2 of 3", "Winter Diary Vol. 2", "Vivid color v. mild tones", "Harbor Commentary: The Lost Winter"):
    keep(f"sets/{t.split()[0] if t.split()[0] != 'The' else 'Harbor'}/{t}.pdf")
rc, out, err = go("kit-library", "volumes")
check(rc == 1 and "Harbor Commentary: no volume 4. You have 1-3, 5, 6." in out, "a real gap, and a book of two volumes fills both", (rc, out, err))
check("under another name: Harbor Commentary: The Lost Winter" in out and "One book holds several: Harbor Commentary Vols. 2-3" in out, "one that may be it, beside the gap and not filling it", out)
check("Pilot Letters: no volume 3. You have 1, 2 of 3" in out and "Coast Guide" not in out and "Winter" not in out.replace("Lost Winter", ""), "a title that says how many; a whole set and a lone volume aren't gaps", out)
check("3 sets of two volumes or more: 2 with a gap, 1 with" in out and "1 title with one volume alone" in out and "looks whole" in out, "the count, and what it can't know", out)
rc, out, err = go("kit-library", "volumes", "coast", "--json")
check(rc == 0 and json.loads(out) == [{"name": "Coast Guide", "have": [1, 2], "of": None, "missing": [], "perhaps": []}], "one set by name", (rc, out, err))

# ---------------------------------------------------------------- 276: a table in black and white
print("a table in black and white")


def grid(rows, head=True):
    """ROWS of (text, fill) or (text, fill, run's look)."""
    out = ""
    for i, row in enumerate(rows):
        out += "<w:tr>" + ("<w:trPr><w:tblHeader/></w:trPr>" if head and not i else "")
        for c in row:
            text, fill, look = (c + (None, ""))[:3] if isinstance(c, tuple) else (c, None, "")
            out += "<w:tc><w:tcPr>" + (f'<w:shd w:val="clear" w:fill="{fill}"/>' if fill else "") + "</w:tcPr>" + p_(r_(text, look) if text else r_("")) + "</w:tc>"
        out += "</w:tr>"
    return f"<w:tbl>{out}</w:tbl>"


RED, GREEN, GRAY = "FF9999", "99CC99", "DDDDDD"
by_color = grid([["Port", "Ships"]] + [[(a, f), (b, f)] for a, b, f in (("Ames", "4", RED), ("Bute", "7", GREEN), ("Cove", "7", RED), ("Dale", "9", GREEN), ("Eden", "2", GREEN))])
by_word = grid([["Port", "State"]] + [[(a, f), (b, f)] for a, b, f in (("Ames", "Late", RED), ("Bute", "On time", GREEN), ("Cove", "Late", RED), ("Dale", "On time", GREEN), ("Eden", "On time", GREEN))])
stripes = grid([["Port", "Ships"]] + [[(a, GRAY if i % 2 else None), (str(i), GRAY if i % 2 else None)] for i, a in enumerate(("Ames", "Bute", "Cove", "Dale"))])
lights = grid([["Port", "Ready"]] + [[a, ("", f)] for a, f in (("Ames", RED), ("Bute", GREEN), ("Cove", GREEN), ("Dale", RED))])
rc, out, err = go("kit-tables", "gray", word(tmp / "ports.docx", p_("Ports", style="Heading1") + by_color + p_("Then.") + by_word + p_("Then.") + stripes + p_("Ready", style="Heading1") + lights))
check(rc == 1 and "4 tables; 2 where color alone" in out and "Ports, whole rows: red: rows 2, 4; green: rows 3, 5, 6" in out, "rows told apart by color alone", (rc, out, err))
check("table 2" not in out and "table 3" not in out, "a word that says the same, and stripes, aren't faults", out)
check('Ready, column 2 ("Ready"): red: rows 2, 5; green: rows 3, 4' in out and "Put a symbol or a word in rows 2, 4 (red)" in out and "what a color means" in out, "cells with a color and no word", out)
rc, out, err = go("kit-tables", "gray", word(tmp / "none.docx", p_("Ports", style="Heading1") + grid([["A", "B"], ["1", "2"], ["3", "4"]])))
check(rc == 0 and "1 table; none where color alone" in out, "a table with no color", (rc, out, err))
web = "<h2>Tides</h2><table><tr><th>Day</th><th>Feet</th></tr><tr style='color:#c00000'><td>1</td><td>4</td></tr><tr><td>2</td><td>5</td></tr><tr><td>3</td><td>5</td></tr></table>"
rc, out, err = go("kit-tables", "gray", put(tmp / "tides.html", web))
check(rc == 1 and "Tides, whole rows: red letters: row 2; no color: rows 3, 4" in out, "red letters in a web page", (rc, out, err))
rc, out, err = go("kit-tables", "gray", put(tmp / "t.csv", "a,b\n1,2\n"))
check(rc == 2 and "colors aren't kept" in err, "a file with no colors to read", (rc, out, err))

# ---------------------------------------------------------------- 277: resting on a withdrawn document
print("resting on a withdrawn document")
guide = put(tmp / "guide.md", "# One\n\nWe follow the Harbor Lighting Standard v1 here.\n\nThe Harbor Lighting Standard v2 changed the lamps.\n\nThe Harbor Lighting Standard covers every pier.\n\n"
            "Fog signals follow the earlier study [2].\n\nThe Tide Table Method was withdrawn in May.\n\nNothing else.\n\n# References\n\n[1] Ames, R. (2019). Pier repairs.\n\n[2] Bute, S. (2020). Fog Signal Study.\n")
rc, out, err = go("kit-library", "withdrawn", guide)
check(rc == 0 and out.startswith("No withdrawn document"), "nothing withdrawn", (rc, out, err))
keep("papers/std/Harbor Lighting Standard v1 (withdrawn).docx", "Lamps.")
keep("papers/std/Harbor Lighting Standard v2.docx", "Lamps.")
keep("papers/std/Fog Signal Study.docx", "Status: Withdrawn\nThe horns.")
keep("papers/std/Tide Table Method.docx", "Tides.", tags=["withdrawn"])
keep("papers/std/Pier repairs.docx", "The plan was never withdrawn, and the piers were mended in the spring of that year.")
rc, out, err = go("kit-library", "withdrawn", guide)
check(rc == 1 and "One, paragraph 1: names it\n" in out and "changed the lamps" not in out, "the withdrawn version is named, and another version isn't it", (rc, out, err))
check("One, paragraph 3: names it, without saying which version. There's a current one by that name too" in out, "a name that fits both says so", out)
check("One, paragraph 4: cites it as [2]" in out and "the entry for it" in out and "Pier repairs (" not in out, "cited by number, and a document that only uses the word isn't withdrawn", out)
check("The passage says it's withdrawn" in out and "against 3 withdrawn documents: 4 passages to decide on" in out, "a passage that already says so isn't counted", out)
R_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
linked = word(tmp / "linked.docx", p_("See ", '<w:hyperlink r:id="rId9">' + r_("the study") + "</w:hyperlink>", " for the horns."),
              **{"word/_rels/document.xml.rels": f'<?xml version="1.0"?><Relationships xmlns="{R_NS}"><Relationship Id="rId9" Target="https://example.com/files/Fog%20Signal%20Study.docx" TargetMode="External" Type="x/hyperlink"/></Relationships>'})
rc, out, err = go("kit-library", "withdrawn", linked)
check(rc == 1 and "links to it" in out, "a link to it, whatever its words", (rc, out, err))
rc, out, err = go("kit-library", "withdrawn", guide, "--list", put(tmp / "gone.txt", "- Coast Survey of 1990\n"))
check(rc == 0 and "no passage names" in out, "your own list", (rc, out, err))

# ---------------------------------------------------------------- 278: explained before it's used
print("explained before it's used")
book = ("# Chapter 1: Out\n\nThe *flensing* began at dawn, and the slack water held.\n\nA *kedge* is a small anchor carried out by boat.\n\nThe kedge was ready.[^1]\n\n"
        "# Chapter 2: Back\n\nFlensing means cutting the blubber away in strips.\n\nThe drift net came up empty. Flensing is hard work.\n\n[^1]: The slack water is the hour when the tide stands still. A lanyard is a cord.\n\n"
        "# Glossary\n\nDrift net: a net that hangs free in the current.\n\nSlack water: the still hour of the tide.\n\nWindlass: a winch on the deck of a ship.\n")
ms = put(tmp / "book.md", book)
rc, out, err = go("kit-author", "explained", ms)
check(rc == 1 and "flensing: used first in Chapter 1: Out, paragraph 1, explained in Chapter 2: Back, paragraph 1." in out, "used first, explained later", (rc, out, err))
check("Slack water: explained only in a note (Chapter 1: Out, a note to paragraph 3); used first in Chapter 1: Out, paragraph 1" in out, "explained only in a note", out)
check("kedge" not in out and "Drift net: used first in Chapter 2: Back, paragraph 2, and Kit found no sentence that explains it outside the glossary" in out and "Windlass: in the glossary, and never used" in out, "explained in time; only in the glossary; never used", out)
rc, out, err = go("kit-author", "explained", ms, "--terms", "kedge; marlinspike", "--all")
check(rc == 0 and "kedge: explained where it's first used (Chapter 1: Out, paragraph 2)" in out and "marlinspike: not in the text" in out, "your own terms", (rc, out, err))
rc, out, err = go("kit-author", "explained", put(tmp / "bare.md", "# One\n\nA plain chapter.\n"))
check(rc == 0 and out.startswith("No terms to follow"), "a book with no special words", (rc, out, err))
NOTES = f'<?xml version="1.0" encoding="UTF-8"?><w:footnotes {W_NS}><w:footnote w:type="separator" w:id="0">{p_("")}</w:footnote><w:footnote w:id="2">{p_("A kedge is a small anchor.")}</w:footnote></w:footnotes>'
docx = word(tmp / "book.docx", p_("Chapter 1", style="Heading1") + p_("They carried the ", r_("kedge", "<w:i/>"), " out.", '<w:r><w:footnoteReference w:id="2"/></w:r>') + p_("Chapter 2", style="Heading1") + p_("So the kedge is not the anchor you know."),
            **{"word/footnotes.xml": NOTES})
rc, out, err = go("kit-author", "explained", docx, "--terms", "kedge")
check(rc == 1 and "kedge: explained only in a note (Chapter 1, a note to paragraph 1)" in out, "a Word footnote", (rc, out, err))

done("test_1101_library")
