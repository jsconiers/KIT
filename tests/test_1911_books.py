#!/usr/bin/env python3
"""Kit 1.9.11 on the author's desk: one source cited three ways, launch day by the clock, and who to thank. Made-up books and people in
throwaway Kits. Nothing is posted, sent, or changed outside them.

Run: python3 tests/test_1911_books.py
"""
import datetime as dt
import json
import os
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import SHARED, check, done, new_kit, put, run, tmp  # noqa: E402
import kit_zones as kz  # noqa: E402

NEW_YORK = {"TZ": "America/New_York"}
old = tmp / "no-zoneinfo"                                  # a Python with no zone table, as 3.8 is
put(old / "zoneinfo.py", 'raise ImportError("no zoneinfo")\n')
posix = os.name != "nt"                                    # TZ sets a test's own clock on macOS and Linux only

# ---------- 36: one source, cited three ways ----------
print("one source, cited three ways")
import kit_author_cited as kc  # noqa: E402

FORMS = {"APA": "Marlowe, P., & Keene, K. L. (2016). *Harbor management: A guide* (15th ed.). Example Press.",
         "MLA": "Marlowe, Philip, and Kevin Lane Keene. *Harbor Management: A Guide*. 15th ed., Example Press, 2016.",
         "Chicago": "Marlowe, Philip, and Kevin Lane Keene. Harbor Management: A Guide. 15th ed. Springfield: Example Press, 2016.",
         "author-date": "Marlowe, Philip. 2016. Harbor Management: A Guide. Fifteenth edition".replace("Fifteenth", "15th") + ". Springfield: Example Press.",
         "Harvard": "Marlowe, P. (2016) Harbor management: a guide, 15th edn. Springfield: Example Press.", "numbered": "[4] P. Marlowe, \"Harbor Management: A Guide,\" 15th ed. Example Press, 2016."}
got = {k: kc.entry(v) for k, v in FORMS.items()}
check(len({kc._way(e) for k, e in got.items() if k != "numbered"}) == 1 and got["APA"]["year"] == 2016 and got["APA"]["edition"] == "15th", "one book set out five ways is one way of citing it", got)
check(got["numbered"] and got["numbered"]["title"].startswith("Harbor Management"), "a title in quotation marks is read", got["numbered"])
check(kc.entry("Page 12 of 30") is None and kc.entry("https://example.org/a/long/address/of/a/page") is None, "a line that's no reference isn't made into one")
home, kit = new_kit()
w = home / "work"
put(w / "paper-1.md", "# Paper 1\n\nHarbors differ (Marlowe, 2016).\n\n# References\n\n" + FORMS["APA"] + "\n\nOdell, R. (2001). *Tides*. Example Press.\n")
put(w / "paper-2.txt", "As Marlowe (2016) says.\n\nWorks Cited\n" + FORMS["MLA"] + "\n")
put(w / "chapter-4.md", "# Chapter 4\n\nMarlow (2012) says so, and again (Marlow, 2012).\n\n## Bibliography\n\nMarlow, P. (2012). *Harbour management: A guide*\n  (14th ed.). Example Press.\n\n# Chapter 5\n\nNo list here, only a long enough line of text (Odell, 1999).\n")
before = {p: p.read_bytes() for p in w.iterdir()}
rc, out, err = run(home, "kit-author", "cited", w)
check(rc == 1 and "cited 2 ways" in out and "1. 2016, 15th ed., Marlowe, " in out and "2. 2012, 14th ed., Marlow, Harbour management: chapter-4.md" in out, "the ways, with the files each is in", out + err)
check("the year, the edition, the author's name, and the title's spelling" in out and "keep 1, and change chapter-4.md." in out, "what differs, and the one most of them have", out)
check("chapter-4.md (2)" in out and "other page numbers" in out, "the text's own citations are counted, and the page numbers are a warning", out)
check("3 files, 2 sources: 1 cited more than one way." in out and {p: p.read_bytes() for p in w.iterdir()} == before, "nothing is changed", out)
rc, out, err = run(home, "kit-author", "cited", w / "paper-1.md", w / "chapter-4.md")
check(rc == 1 and "No way is used most" in out and "keep 1" not in out, "a tie isn't settled for you", out + err)
rc, out, err = run(home, "kit-author", "cited", w / "paper-1.md", w / "paper-2.txt", "--all")
check(rc == 0 and "one way, in paper-1.md, paper-2.txt" in out and "none cited more than one way" in out, "agreeing files say so", out + err)
# empty
rc, out, err = run(home, "kit-author", "cited")
check(rc == 1 and "FILE|FOLDER" in err and "Traceback" not in err, "nothing named: how to ask", err)
(home / "none").mkdir()
rc, out, err = run(home, "kit-author", "cited", home / "none")
check(rc == 1 and "no .docx" in err, "an empty folder is said", out + err)
put(home / "bare/essay.md", "# Essay\n\nWords, and no list.\n")
rc, out, err = run(home, "kit-author", "cited", home / "bare")
check(rc == 0 and "No list of references" in out and "essay.md" in out and "nothing to compare" in out, "a file with no list is named", out + err)
# awkward: volumes, a longer title, subtitles that disagree, a broken file, an old year, a book named by a year
put(home / "odd/a.md", "# References\n\nOdell, R. (1898). *Letters home*, vol. 1. Example Press.\n\nOdell, R. (1901). *Letters home*, vol. 2. Example Press.\n\nMarlowe, P. (2010). *Harbors*. Example Press.\n\n"
    "Marlowe, P. (2012). *Harbors and Rivers*. Example Press.\n\nKeene, K. (2001). *Leading: Theory and thought*. Example Press.\n\nKeene, K. (2004). *Leading: A workbook for crews*. Example Press.\n\nVance, T. (2019). *1984 and after*. Example Press.\n")
put(home / "odd/b.md", "# References\n\nVance, T. *1984 and After*. Example Press, 2019.\n")
with zipfile.ZipFile(home / "odd/broken.docx", "w") as z:
    z.writestr("x", "not a document")
rc, out, err = run(home, "kit-author", "cited", home / "odd")
check("cited 2 ways" not in out and "7 sources: none" in out and "Traceback" not in err, "two volumes, two books, and two subtitles stay two; a year in a title isn't its year", out + err)
check(rc == 1 and "Couldn't read: broken.docx" in out, "a file that can't be read is named", out)

# ---------- 37: launch day, hour by hour ----------
print("launch day, hour by hour")
check(kz.zone("Eastern") is not None and kz.label("America/New_York") == "New York" and kz.zone("UTC-5:30").utcoffset(None) == dt.timedelta(hours=-5, minutes=-30), "a zone by a plain word, and by its offset")
for bad in ("Nowhere/Town", "UTC+15", ""):
    try:
        kz.zone(bad)
        check(False, f"{bad!r} isn't a zone")
    except ValueError:
        check(True, "")
try:                                                       # the rules used when there's no zone table give the same clock as the table
    import zoneinfo
    wrong = []
    for name in kz.RULES:
        try:
            real = zoneinfo.ZoneInfo(name)
        except zoneinfo.ZoneInfoNotFoundError:
            continue
        mine, u = kz._ruled(name), dt.datetime(2026, 1, 1, 0, 30, tzinfo=dt.timezone.utc)
        for n in range(0, 2 * 365 * 24, 1):
            t = u + dt.timedelta(hours=n)
            if kz.there(t, mine) != kz.there(t, real):
                wrong.append((name, t))
                break
    check(not wrong, "the built-in rules agree with the zone table, every hour of two years", wrong)
except ImportError:
    pass
home, kit = new_kit()
k = lambda *a, **env: run(home, "kit-author", *a, **dict(NEW_YORK, **env))  # noqa: E731
k("book", "add", "The Long Pier", "--launch", "2027-01-12")
rc, out, err = k("launch", "The Long Pier", "day")
check(rc == 0 and "Nothing on the clock" in out, "an empty day says how to fill it", out + err)
k("launch", "The Long Pier", "day", "add", "9am", "The post with the link", "--kind", "post")
k("launch", "The Long Pier", "day", "add", "00:00", "The ebook's price goes to 0.99", "--kind", "price", "--in", "Pacific")
k("launch", "The Long Pier", "day", "add", "22:30", "The letter to the list", "--kind", "mail")
rc, out, err = k("launch", "The Long Pier", "day", "zones", "Pacific, Europe/London")
if posix:
    check(rc == 0 and out.index("03:00  price") < out.index("09:00  post") < out.index("22:30  mail") and "00:00 in Los Angeles" in out, "in order by the clock, each time from its own zone", out + err)
    check("Los Angeles 06:00, London 14:00" in out and "Los Angeles 19:30, London 03:30 Wed 13-Jan-2027" in out, "the readers' clocks, with the date when it's another day there", out)
    check("The clocks go" not in out and "Kit posts nothing, sends nothing" in out, "an ordinary day says nothing of clock changes", out)
    rc, out8, err = k("launch", "The Long Pier", "day", PYTHONPATH=str(old))
    check(rc == 0 and out8 == out, "the same without a zone table (Python 3.8)", out8 + err)
rc, out, err = k("launch", "The Long Pier", "day", "zones", "Asia/Tokyo", PYTHONPATH=str(old))
check(rc == 1 and "UTC-6" in err and "Traceback" not in err, "a zone that Python can't name asks for its offset", err)
# awkward: the clocks change on launch day, the launch moves, and a title with the word day in it
k("book", "set", "The Long Pier", "--launch", "2027-03-14")
k("launch", "The Long Pier", "day", "add", "2:30", "A post in the hour that isn't there")
if posix:
    rc, out, err = k("launch", "The Long Pier", "day")
    check(rc == 1 and "THERE IS NO 02:30" in out and "The clocks go forward where you are" in out and "The clocks go forward in Los Angeles" in out and "in London" not in out, "a time the clocks skip is said, with whose clocks move", out + err)
    check("09:00  post: The post with the link" in out and "Los Angeles 06:00, London 13:00" in out, "London is an hour nearer that week", out)
    rc, out8, err = k("launch", "The Long Pier", "day", PYTHONPATH=str(old))
    check(out8 == out, "and the same without a zone table", out8 + err)
    k("book", "set", "The Long Pier", "--launch", "2027-11-07")
    k("launch", "The Long Pier", "day", "add", "1:30", "A post in the hour that comes twice")
    rc, out, err = k("launch", "The Long Pier", "day")
    check(rc == 1 and "01:30 COMES TWICE" in out and "go back" in out and "THERE IS NO" not in out, "and one that comes twice", out + err)
rc, out, err = k("launch", "The Long Pier", "day", "add", "25:00", "x")
check(rc == 1 and "not a time" in err, "25:00 isn't a time", err)
rc, out, err = k("launch", "The Long Pier", "day", "add", "9", "x")
check(rc == 1 and "not a time" in err, "9 alone could be morning or night, so it's asked", err)
rc, out, err = k("launch", "The Long Pier", "day", "drop", "1")
check(rc in (0, 1) and "Dropped: 09:00" in out and "(1)" not in out, "one comes off", out + err)
k("book", "add", "Harbor day")
rc, out, err = k("launch", "Harbor", "day")
check(rc == 0 and "Launch: Harbor day" in out, "a title with day in it, given without quotes, still shows its checklist", out + err)
k("launch", "Harbor day", "day", "add", "9:00", "A post")
rc, out, err = k("launch", "Harbor day", "day")
check(rc == 0 and "no launch date" in out and "09:00  other: A post" in out, "no launch date: the times as given, and why they aren't set beside anyone's", out + err)
rc, out, err = k("launch", "The Long Pier")
check(rc == 0 and "Launch day: live in every format" in out, "the dated checklist is as it was", out + err)
rc, out, err = k("brief", "morning")
check("The letter to the list" not in out, "nothing of it goes in the brief", out)

# ---------- 39: nobody left out of the thanks ----------
print("nobody left out of the thanks")
home, kit = new_kit()
k = lambda *a, **env: run(home, "kit-author", *a, **env)  # noqa: E731
k("book", "add", "The Long Pier")
k("book", "add", "Another Book")
rc, out, err = k("thanks", "The Long Pier")
check(rc == 0 and "Nobody to thank in Kit's records" in out and "add" in out, "no records: said, and how to add someone", out + err)
proof = put(home / "proof.md", "# Chapter 1\n\nThe pier was teh longest in the county, and nobody knew it yet.\n")
k("proofs", "The Long Pier", "start", "--file", proof)
rc, out, err = run(home, "kit-author", "proofs", "The Long Pier", "add", "Ada Example", "-", inp="ch 1, para 1: teh => the\n")
k("concerns", "The Long Pier", "add", "The storm is too long", "--reader", "Ben Sample", "--at", "chapter 1")
k("concerns", "The Long Pier", "add", "A good start", "--reader", "Ada", "--at", "chapter 1")
for name in ("Cleo Test", "Dan Trial"):
    k("readers", "add", name)
k("readers", "sent", "The Long Pier", "all")
k("readers", "reviewed", "The Long Pier", "Cleo Test")
k("blurbs", "ask", "The Long Pier", "Dr. Ada Example")
k("blurbs", "quote", "The Long Pier", "Dr. Ada Example", "--text", "A fine book.", "--approved")
k("blurbs", "ask", "The Long Pier", "Eve Never")
k("blurbs", "ask", "Another Book", "Flo Elsewhere")
k("blurbs", "quote", "Another Book", "Flo Elsewhere", "--text", "Another fine book.")
k("outreach", "add", "Example Library", "--kind", "library")
k("outreach", "heard", "Example Library", "--book", "The Long Pier", "yes")
k("courtesy", "The Long Pier", "--to", "Gil Gift", "--for", "a colleague")
put(kit / "author/rights/the-long-pier.json", {"items": [{"id": "Q1", "kind": "poem", "where": "chapter 2", "status": "granted", "grant": {"from": "Hollow Press"}},
                                                        {"id": "Q2", "kind": "poem", "where": "chapter 3", "status": "removed", "grant": {"from": "Gone Press"}}], "bible": {}})
files = {p: p.read_bytes() for p in (kit / "author").rglob("*") if p.is_file()}
rc, out, err = k("thanks", "The Long Pier")
check(rc == 0 and "To thank in The Long Pier: 6." in out and "Ada Example: 1 correction to proof 1 [proofs]; an endorsement [blurbs]" in out, "each name once, with the records it's from; a title in front doesn't make two of one person", out + err)
check(all(x in out for x in ("Ben Sample: 1 comment on the manuscript [concerns]", "Cleo Test: read an advance copy", "Hollow Press: permission for Q1, a poem (chapter 2) [rights]", "Example Library: said yes to the book [outreach]")), "comments, reviews, permissions, places", out)
check("Eve" not in out and "Flo" not in out and "Gone Press" not in out, "someone who gave nothing, another book's, and a passage taken out aren't there", out)
check("nothing back noted" in out and out.index("nothing back noted") < out.index("Dan Trial") < out.index("Gil Gift"), "a copy sent isn't help given, and it's shown apart", out)
check("Ada and Ada Example may be one person" in out, "a first name alone is a question, not a guess", out)
check({p: p.read_bytes() for p in (kit / "author").rglob("*") if p.is_file()} == files, "looking changes nothing")
k("thanks", "The Long Pier", "add", "Ira Tide", "--for", "how a pier is built")
rc, out, err = k("thanks", "The Long Pier", "leave", "Ben Sample")
check(rc == 0 and "Ben" not in out and "1 left out" in out and "Ira Tide: how a pier is built [you, Tue 01-Dec-2026]" in out, "one you add, and one who'd rather not be named", out + err)
rc, out, err = k("thanks", "The Long Pier", "--write")
page = kit / "author/readers/thanks/the-long-pier.md"
text = page.read_text(encoding="utf-8") if page.exists() else ""
check(rc == 0 and "Ira Tide: how a pier is built." in text and "Ada Example" in text and "Ben Sample" not in text and "Dan Trial" not in text and "A draft from Kit's records" in text, "the page is drafted, without the ones left out or unsure", out + err + text)
if posix:
    check(oct(page.stat().st_mode)[-3:] == "600", "and only you can read it")
put(page, text + "My own words.\n")
rc, out, err = k("thanks", "The Long Pier", "--write")
check("My own words." in page.read_text(encoding="utf-8") and (page.parent / "the-long-pier-2.md").exists(), "a draft you've worked on is never written over", out + err)
rc, out, err = k("thanks", "The Long Pier", "leave", "Nobody Here")
check(rc == 1 and "isn't among them" in err, "a name that isn't there", err)
rc, out, err = k("thanks", "The Long Pier", "leave", "Ben Sample", "--undo")
check(rc == 0 and "Ben Sample" in out, "and he can come back", out + err)
rc, out, err = k("brief", "weekly")
check("Ada" not in out and "Ira" not in out, "no name goes in the brief", out)
check(json.loads((kit / "author/readers/thanks.json").read_text())["The Long Pier"]["left"] == [], "the record keeps it")
check(not (SHARED / "bin" / "zoneinfo.py").exists(), "")
done("test_1911_books")
