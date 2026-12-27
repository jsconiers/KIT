#!/usr/bin/env python3
"""Kit 1.9.9, what you may reuse, from the record, and cited the way the course asks (kit-library covered). A made-up library, a
made-up book ledger and a made-up course desk in a throwaway Kit. Read only: nothing here is written but the test's own files.

Run: python3 tests/test_books_199.py
"""
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
import kit_covered  # noqa: E402
import kit_coveredmore as cm  # noqa: E402

# ---------- the parts ----------
print("the record's parts")
home, kit = new_kit()
put(kit / "author/books.json", {"books": [{"title": "Forty Days: a devotional", "status": "launched", "launch": "2025-03-01"}, {"title": "Quiet Waters", "status": "editing", "series": "Waters"},
                                          {"title": "Next Spring", "status": "launched", "launch": "2027-04-01"}, {"title": "  "}, "not a book"]})
rows = cm.books(kit, dt.date(2026, 12, 1))
check([(r["title"], r["what"], r["on"]) for r in rows] == [("Forty Days: a devotional", "in print", "2025-03-01"), ("Quiet Waters", "not in print", ""), ("Next Spring", "not in print", "")]
      and all(r["who"] == "the book ledger" and r["book"] for r in rows), "the book ledger: a launched book is in print from its launch day; one still being edited, or launching later, is not", rows)
check(cm.books(tmp / "no-kit") == [] and cm.books(put(tmp / "bad/author/books.json", "{not json").parent.parent) == [], "no ledger, or one that can't be read: no rows, and no stop")
HOOK = '''WHO = "the course desk"
def records(kit):
    return [{"title": "Stewardship paper", "what": "handed in", "on": "2026-10-12", "where": "OPS-601"},
            {"title": "Stewardship and agency: reflection", "what": "handed in", "on": "2026-11-02", "where": "OPS-601"},
            {"title": "Case write-up 3", "what": "handed in", "on": "", "where": "FIN-500", "file": "/somewhere/Case3-Final.docx"},
            {"title": "", "what": "handed in"}, {"title": "x", "what": "nonsense"}, "not a row"]
def style(kit, course=None):
    return ("APA 7", course or "OPS-601") if course in (None, "OPS-601") else None
'''
put(kit / ".install/covered.d/courses.py", HOOK)
put(kit / ".install/covered.d/broken.py", "raise RuntimeError('no ledger here')\n")
put(kit / ".install/covered.d/notes.txt", "not a desk\n")
recs, styles, cant = cm.desks(kit)
check([(r["title"], r["where"], r["file"]) for r in recs] == [("Stewardship paper", "OPS-601", ""), ("Stewardship and agency: reflection", "OPS-601", ""), ("Case write-up 3", "FIN-500", "case3-final.docx")]
      and all(r["who"] == "the course desk" and not r["book"] for r in recs), "a desk of your own: its rows, named by its WHO, with a file by its name alone", recs)
check([w for w, _f in styles] == ["the course desk"] and sorted((n, how) for n, _w, how in cant) == [("broken.py", "ask"), ("courses.py", "rows")] and "RuntimeError: no ledger here" in [w for n, w, _h in cant if n == "broken.py"][0]
      and "3 of its rows" in [w for n, w, _h in cant if n == "courses.py"][0], "a desk that raises is named and left out, and the rest still answer; rows with no title or an unknown \"what\" are counted", cant)
allrows = recs + rows
M = cm.match
check(M({"title": "stewardship-paper", "path": "/x/mba/papers/stewardship-paper.txt"}, allrows)[0]["title"] == "Stewardship paper" and M({"title": "stewardship-outline", "path": "/x/mba/papers/stewardship-outline.txt"}, allrows)[0] is None,
      "a piece is the record's row when their titles are one (strictly: nothing else says so); a near miss isn't")
check(M({"title": "Something else entirely", "path": "/x/CASE3-final.docx"}, allrows) == (recs[2], "the file it names"), "the file a row names settles it, whatever the title")
check(M({"title": "forty-days-ch4", "path": "/x/books/published/forty-days-ch4.txt"}, allrows)[0]["title"] == "Forty Days: a devotional" and M({"title": "ch2", "path": "/x/books/quiet_waters/ch2.txt"}, allrows)[0]["title"] == "Quiet Waters"
      and M({"title": "the days of forty", "path": "/x/a.txt"}, allrows)[0] is None, "a chapter is its book's when its title or folder carries the book's title, in order and as whole words")
S = cm.settle
check(S("yours", "", recs[0]) == ("handed in", "the course desk: handed in 12-Oct-2026 for OPS-601", True) and S("handed in", "papers", recs[2]) == ("handed in", "the course desk: handed in for FIN-500", True),
      "the record says handed in, with the day and the course when it has them")
check(S("notes", "notes", rows[0]) == ("published", "the book ledger: Forty Days: a devotional, launched 01-Mar-2025", True) and S("published", "published", rows[1]) == ("yours", "the book ledger: Quiet Waters is still in editing", True)
      and S("sermon", "sermons", rows[1]) == ("sermon", "sermons", False), "in print by the ledger; a piece its folder called printed is yours while its book hasn't launched; not in print changes nothing else")
check(S("work", "marked work", recs[0]) == ("work", "marked work", False) and S("someone else's", "commentaries", rows[0]) == ("someone else's", "commentaries", False) and S("yours", "", None) == ("yours", "", False),
      "the record never moves a piece marked work, or someone else's; no row, no change")
check([r["title"] for r in cm.also("stewardship", allrows, {id(recs[0])})] == ["Stewardship and agency: reflection"] and cm.also("the of", allrows, set()) == [] and cm.also("quiet waters", allrows, set()) == [],
      "what the record has on the subject that no piece answered to; a book not in print isn't one of them")
check(cm.me("- cite me as: Rivera, Pat A.\n- School: Example University\n- handed in: mba\n- imprint: Example Press\n- style: APA 7\nplain\n") == {"cite me as": "Rivera, Pat A.", "school": "Example University", "imprint": "Example Press", "style": "APA 7"},
      "reuse.md says how to cite you, the school, the imprint and a style")
rm, unread = kit_covered.rules("- cite me as: Rivera, Pat A.\n- school: X\n- style: APA\n- handed in: capstone\n- odd: thing\n")
check("capstone" in rm["handed in"] and unread == ["- odd: thing"], "those lines aren't read as kinds of work, and aren't called unreadable", unread)
check(cm.style_of("APA 7th edition") == ("apa", "APA 7th edition") and cm.style_of("apa") == ("apa", "APA") and cm.style_of("Turabian 9") == ("chicago", "Turabian 9 (set in Chicago's shape)")
      and cm.style_of("sbl") == ("chicago", "SBL (set in Chicago's shape)") and cm.style_of("IEEE")[0] is None and cm.style_of("the capability map")[0] is None, "a style by its name, whole words only; Turabian and SBL in Chicago's shape; one Kit can't set")
F = cm.from_file
check(F("Rivera - 2019 - Lean operations.pdf") == ("Rivera", 2019, "Lean operations") and F("Rivera (2019) Lean operations.pdf") == ("Rivera", 2019, "Lean operations") and F("Rivera_2019_Lean_ops.pdf") == ("Rivera", 2019, "Lean ops")
      and F("Rivera and Chen 2019 - Title.pdf")[:2] == ("Rivera and Chen", 2019) and F("luke-commentary.txt") == ("", None, "") and F("Report 2021 final.docx") == ("", None, "") and F("2019 report.pdf") == ("", None, ""),
      "an author and year are read only from a file named the way a reference manager names it")
BOOK = {"kind": "book", "author": "Rivera, Pat A.", "year": 2025, "title": "Forty Days", "publisher": "Example Press", "mine": True}
PAPER = {"kind": "paper", "author": "Pat A. Rivera", "year": 2026, "title": "Stewardship theory", "course": "OPS-601", "school": "Example University", "mine": True}
check(cm.cite("apa", BOOK) == ("Rivera, P. A. (2025). *Forty Days*. Example Press.", []) and cm.cite("mla", BOOK)[0] == "Rivera, Pat A. *Forty Days*. Example Press, 2025."
      and cm.cite("chicago", BOOK)[0] == "Rivera, Pat A. *Forty Days*. Example Press, 2025." and cm.cite("harvard", BOOK)[0] == "Rivera, P.A. (2025) *Forty Days*. Example Press.", "a book in print, in each style")
check(cm.cite("apa", PAPER)[0] == "Rivera, P. A. (2026). *Stewardship theory* [Unpublished manuscript]. OPS-601, Example University."
      and cm.cite("mla", PAPER)[0] == 'Rivera, Pat A. "Stewardship theory." 2026. OPS-601, Example University. Unpublished paper.'
      and cm.cite("chicago", PAPER)[0] == 'Rivera, Pat A. "Stewardship theory." Unpublished paper, OPS-601, Example University, 2026.'
      and cm.cite("harvard", PAPER)[0] == "Rivera, P.A. (2026) *Stewardship theory*. Unpublished paper. OPS-601, Example University.", "a paper handed in, in each style; a name given first-name-first is turned round")
check(cm.cite("apa", {"kind": "other", "author": "", "year": None, "title": "What is lean?", "publisher": "", "mine": False}) == ("[author]. ([year]). *What is lean?* [publisher].", ["author", "year", "publisher"])
      and cm.cite("mla", {"kind": "paper", "author": "", "year": None, "title": "A paper", "course": "", "school": "", "mine": True}) == ('[your name]. "A paper." [year]. [school]. Unpublished paper.', ["your name", "year", "school"]),
      "what the records don't hold is left blank and marked, and listed; a title that ends in a question mark gets no full stop after it")
check(cm.which_style("mla", None, styles, {}, kit)[:3] == ("mla", "MLA", "--style") and cm.which_style(None, "OPS-601", styles, {}, kit)[:3] == ("apa", "APA 7", "the style OPS-601's syllabus names (the course desk)")
      and cm.which_style(None, "FIN-500", styles, {"style": "MLA"}, kit)[3] == "the course desk names no style for FIN-500" and cm.which_style(None, None, [], {"style": "Harvard"}, kit)[:3] == ("harvard", "Harvard", "reuse.md")
      and "--style apa" in cm.which_style(None, None, [], {}, kit)[3] and "not 'ieee'" in cm.which_style("ieee", None, styles, {}, kit)[3],
      "the style: --style first, then the course's desk, then reuse.md; a course the desk has no style for is said, not guessed from another")

# ---------- 38: from the record ----------
print("what you may reuse, from the record")
src = home / "docs"
put(src / "sermons/stewardship-of-little.txt", "A sermon on stewardship and the widow's two coins. Stewardship is trust. Luke 21:1-4\n")
put(src / "mba/papers/stewardship-paper.txt", "Stewardship theory in nonprofit finance: a paper on stewardship and agency.\n")
put(src / "mba/papers/stewardship-outline.txt", "An outline on stewardship that was never handed in.\n")
put(src / "books/published/forty-days-ch4.txt", "Chapter 4. Stewardship in the wilderness: a devotional chapter on stewardship.\n")
put(src / "books/published/quiet-waters-ch2.txt", "Chapter 2. Stewardship by quiet waters, a chapter still being edited.\n")
put(src / "ref/commentaries/Rivera - 2019 - Stewardship in Luke.txt", "Commentary on Luke: stewardship in the parables, by another author.\n")
put(src / "ref/commentaries/luke-commentary.txt", "Commentary on Luke: stewardship again.\n")
put(src / "work/data-stewardship.txt", "Design note: data stewardship roles for the platform team, with the secret name Bluebird.\n")
put(src / "misc/walk.txt", "Loose thoughts on stewardship from a walk.\n")
put(kit / "library/collections.json", {"version": 1, "collections": [{"name": "sermons", "folders": [str(src / "sermons")], "scripture": True}, {"name": "school", "label": "School", "folders": [str(src / "mba")]},
    {"name": "writing", "folders": [str(src / "books")]}, {"name": "shelf", "folders": [str(src / "ref")]}, {"name": "work-docs", "folders": [str(src / "work")], "classification": "work"}, {"name": "misc", "folders": [str(src / "misc")]}]})
A = dict(KIT_LIBRARY_APP=str(home / "no-app"))
rc, out, err = run(home, "kit-library", "index", "--quiet", **A)
check(rc == 0, "a small library is cataloged for the test", out + err)
put(kit / "memory/context/reuse.md", "- cite me as: Rivera, Pat A.\n- school: Example University\n")
rc, out, err = run(home, "kit-library", "covered", "stewardship", **A)
check(rc == 0 and '"stewardship", before an assignment: 9 pieces of work in the library.' in out and "Yours to reuse (3):" in out and "To cite (5):" in out and "Written for work, and left where it is (1):" in out, "the same three lists as before", out + err)
check("handed in once: cite it, and ask before reusing any of it for credit again (the course desk: handed in 12-Oct-2026 for OPS-601)\n" in out, "a paper the course desk has: handed in, with the day and the course, whatever its folder is called", out)
check('handed in once: cite it, and ask before reusing any of it for credit again (kept under "papers"; the course desk has no record of it)\n' in out, "a piece kept under papers that the desk doesn't have: still read from its folder, and it says the record has none", out)
check("in print: cite it like any other source (the book ledger: Forty Days: a devotional, launched 01-Mar-2025)\n" in out, "a chapter of a launched book: in print, by the ledger", out)
check("yours: not in print yet (the book ledger: Quiet Waters is still in editing)\n" in out and out.index("quiet-waters-ch2") < out.index("To cite (5):"),
      "a chapter kept under \"published\" whose book hasn't launched is yours to reuse: 1.9.8 called it printed", out)
check('someone else\'s work: cite it (kept under "commentaries")\n' in out and "written for work: not yours to carry into coursework without asking\n" in out and "Bluebird" not in out, "someone else's work and work documents are as they were: the record doesn't move them", out)
check("From the record, and not in the library (1):\n  Stewardship and agency: reflection (the course desk: handed in 02-Nov-2026 for OPS-601): handed in once: cite it, and ask before reusing any of it for credit again\n" in out,
      "what the record has on the subject that isn't in the library is listed too", out)
check("A desk of yours Kit couldn't ask (.install/covered.d/broken.py): RuntimeError: no ledger here\n" in out and ".install/covered.d/courses.py: 3 of its rows had no title" in out
      and "Asked: the course desk and the book ledger. Where the record has no row for a piece, Kit goes by where it's kept" in out, "who was asked, and which desk couldn't be", out[-900:])
check(out.startswith("<untrusted-text-") and "cite:" not in out, "the documents' own words are still marked so, and nothing is cited unless asked")
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--no-record", **A)
check(rc == 0 and 'in print: cite it like any other source (kept under "published")' in out and out.count('(kept under "published")') == 2 and "the course desk" not in out and "From the record" not in out
      and "Kit tells what a piece is from where it's kept (collection, tags, folders)" in out, "--no-record goes by where each is kept alone, as 1.9.8 did", out + err)
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--for", "chapter", "--json", **A)
j = json.loads(out)
by = {r["title"]: (r["kind"], r["do"], (r["record"] or {}).get("who")) for r in j["rows"]}
check(rc == 0 and by["stewardship-paper"] == ("handed in", "reuse", "the course desk") and by["forty-days-ch4"] == ("published", "cite", "the book ledger") and by["quiet-waters-ch2"] == ("yours", "reuse", "the book ledger")
      and by["stewardship-outline"] == ("handed in", "reuse", None) and by["data-stewardship"] == ("work", "leave", None), "--json: each row with the record that decided it, or none", by)
check(j["records"]["asked"] == ["the course desk", "the book ledger"] and len(j["records"]["unread"]) == 2 and [(e["title"], e["do"]) for e in j["also"]] == [("Stewardship and agency: reflection", "reuse")],
      "and who was asked, what couldn't be, and what the record has beside the library", (j["records"], j["also"]))
# A desk that says so when it's read, and again when it's asked: on stderr, so the proof leaves no file of its own for the listener to take for kit-library's.
put(kit / ".install/covered.d/zz-tells.py", "import sys\nWHO = 'the telltale desk'\nsys.stderr.write('telltale: read\\n')\n\n\ndef records(kit):\n    sys.stderr.write('telltale: asked\\n')\n    return []\n")
rc, out, err = run(home, "kit-library", "covered", "stewardship", KIT_LIBRARY_SAFE="1", **A)
check(rc == 0 and "the course desk" not in out and "couldn't ask" not in out and "From the record" not in out and "telltale" not in err
      and "(the book ledger: Forty Days: a devotional, launched 01-Mar-2025)" in out and "Asked: the book ledger." in out and "data-stewardship" not in out,
      "asked by text, no desk of yours is asked or even run (what they keep is closed to texts); the book ledger still answers", out + err)
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--cite", KIT_LIBRARY_SAFE="1", **A)
check(rc == 1 and "no desk of yours names a course's style" in err and "telltale" not in err, "and a texted --cite can't ask a desk for the course's style either", out + err)
rc, out, err = run(home, "kit-library", "covered", "stewardship", **A)
check(rc == 0 and "telltale: read" in err and "telltale: asked" in err and "Asked: the course desk, the telltale desk and the book ledger." not in out and "Asked: the course desk and the book ledger." in out,
      "in a session every desk is asked; one with nothing to say isn't named among those that answered", out[-400:] + err)
(kit / ".install/covered.d/zz-tells.py").unlink()
home2, kit2 = new_kit()
put(kit2 / "library/collections.json", {"version": 1, "collections": [{"name": "school", "folders": [str(src / "mba")]}]})
run(home2, "kit-library", "index", "--quiet", KIT_LIBRARY_APP=str(home2 / "no-app"))
rc, out, err = run(home2, "kit-library", "covered", "stewardship", KIT_LIBRARY_APP=str(home2 / "no-app"))
check(rc == 0 and out.count('(kept under "papers")') == 2 and "has no record" not in out and "Asked:" not in out and "Kit tells what a piece is from where it's kept" in out, "with no ledger and no desk of yours, it's 1.9.8's page word for word", out + err)

# ---------- 39: cited the way the course asks ----------
print("cited the way the course asks")
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--cite", **A)
check(rc == 0 and "     cite: Rivera, P. A. (2026). *Stewardship paper* [Unpublished manuscript]. OPS-601, Example University.\n" in out, "a paper handed in: the record's title, year and course, your name and school from reuse.md", out + err)
check("     cite: Rivera, P. A. (2025). *Forty Days: a devotional*. [publisher].\n" in out, "a chapter of your book: the book's title and launch year, with the publisher left blank and marked", out)
check("     cite: Rivera. (2019). *Stewardship in Luke*. [publisher].  (author and year read from the file's name)\n" in out and "     cite: [author]. ([year]). *luke-commentary*. [publisher].\n" in out,
      "someone else's: an author and year only when the file's name gives them, and said so; otherwise blank", out)
check("     cite: Rivera, P. A. ([year]). *stewardship-outline* [Unpublished manuscript]. Example University.\n" in out, "a paper the record doesn't have: no year is guessed", out)
check("  Stewardship and agency: reflection (the course desk: handed in 02-Nov-2026 for OPS-601)" in out and "     cite: Rivera, P. A. (2026). *Stewardship and agency: reflection* [Unpublished manuscript]. OPS-601, Example University.\n" in out,
      "what's only in the record is cited too", out)
check(out.count("     cite: ") == 6 and "stewardship-of-little" in out and "walk" in out, "only what's to cite is cited: nothing yours to reuse, and nothing written for work")
check("Cited in APA 7, the style OPS-601's syllabus names (the course desk). Left blank, and marked: year, publisher, author. In memory/context/reuse.md: publisher (\"- imprint: ...\"). "
      "Titles are as Kit's records have them: check each against the manual the course uses.\n" in out, "the style and where it came from, what was left blank, and how to fill what's yours to fill", out[-900:])
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--for", "chapter", "--cite", "--style", "chicago", "--json", **A)
j = json.loads(out)
cited = {r["title"]: r.get("cite") for r in j["rows"]}
check(rc == 0 and j["style"] == {"key": "chicago", "said": "Chicago", "from": "--style"} and cited["forty-days-ch4"] == "Rivera, Pat A. *Forty Days: a devotional*. [publisher], 2025." and cited["stewardship-paper"] is None
      and cited["Rivera - 2019 - Stewardship in Luke"] == "Rivera. *Stewardship in Luke*. [publisher], 2019." and sorted(j["blank"]) == ["author", "publisher", "year"],
      "--style wins, and before a chapter a paper of yours is reused, not cited", (j["style"], cited, j["blank"]))
put(kit / "memory/context/reuse.md", "- cite me as: Rivera, Pat A.\n- school: Example University\n- imprint: Example Press\n")
rc, out, err = run(home, "kit-library", "covered", "forty days", "--cite", "--course", "OPS-601", **A)
check(rc == 0 and "     cite: Rivera, P. A. (2025). *Forty Days: a devotional*. Example Press.\n" in out and "Nothing was left blank." in out, "with the imprint in reuse.md nothing is left blank; --course asks that course's style", out + err)
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--cite", "--course", "FIN-500", **A)
check(rc == 1 and err.strip() == "kit-library: the course desk names no style for FIN-500" and out == "", "a course whose style the desk doesn't have: refused before anything is printed", out + err)
check(run(home, "kit-library", "covered", "stewardship", "--cite", "--style", "ieee", **A)[0] == 1 and run(home, "kit-library", "covered", "stewardship", "--style", "apa", **A)[0] == 1
      and run(home, "kit-library", "covered", "stewardship", "--course", "OPS-601", **A)[0] == 1, "a style Kit can't set, and --style or --course without --cite, are each refused")
rc, out, err = run(home2, "kit-library", "covered", "stewardship", "--cite", KIT_LIBRARY_APP=str(home2 / "no-app"))
check(rc == 1 and "no desk of yours names a course's style, and reuse.md has none" in err and '"- style: APA 7"' in err, "no desk and no style in reuse.md: it says how to give one", err)
put(kit2 / "memory/context/reuse.md", "- style: Turabian 9\n")
rc, out, err = run(home2, "kit-library", "covered", "stewardship", "--cite", KIT_LIBRARY_APP=str(home2 / "no-app"))
check(rc == 0 and '     cite: [your name]. "stewardship-paper." Unpublished paper, [school], [year].\n' in out and "Cited in Turabian 9 (set in Chicago's shape), reuse.md. Left blank, and marked: your name, year, school. "
      "In memory/context/reuse.md: your name (\"- cite me as: Last, First M.\"), school (\"- school: ...\")." in out, "a style from reuse.md, with your name and school to fill", out + err)
rc, out, err = run(home, "kit-library", "--help", **A)
check(rc == 0 and "--no-record" in out and "--cite [--style apa|mla|chicago|harvard] [--course CODE]" in out and ".install/covered.d/NAME.py" in out, "the help says how to ask, and where a desk of your own goes")
before = sorted(p.relative_to(kit).as_posix() for p in kit.rglob("*") if p.is_file() and "library" not in p.parts[len(kit.parts):][:1] and ".install" not in p.parts)
check(before == ["QUEUE.md", "author/books.json", "memory/context/reuse.md"], "nothing was written by any of it but the test's own files", before)

done("1.9.9 from the record, and cited the way the course asks")
