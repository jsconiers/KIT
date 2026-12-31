#!/usr/bin/env python3
"""kit-author: books and the dated launch checklist, the series bible and its consistency check (spellings, facts,
ages, unknown names), royalties from a KDP-style .xlsx (shared strings, date serials, a sheet per format) and an
IngramSpark-style .csv, replacement on re-import, the dashboard page, your own launch checklist, the words that
are never names, and the brief. Synthetic data only.

Run: python3 tests/test_author.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

import kitbase

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent                                   # the repo, or the installed copy (.install)
fails = []


def check(cond, what, extra=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if extra:
            print("     " + str(extra)[:1500].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp())
kit = tmp / "kit"
for d in (".install/shared/bin", ".install/shared/morning", ".install/logs"):
    (kit / d).mkdir(parents=True, exist_ok=True)
shutil.copy(ROOT / "shared/bin/kit-author", kit / ".install/shared/bin/kit-author")
for _p in (ROOT / "shared").glob("kit_author_*.py"):          # its parts (1.9.0)
    shutil.copy(_p, kit / ".install/shared" / _p.name)
shutil.copy(ROOT / "shared/kit_doctext.py", kit / ".install/shared/kit_doctext.py")
shutil.copy(ROOT / "shared/kit_daily.py", kit / ".install/shared/kit_daily.py")          # which kit_doctext stands on
kitbase.base(kit / ".install/shared")
shutil.copy(ROOT / "shared/kit_manuscript.py", kit / ".install/shared/kit_manuscript.py")
TOOL = kit / ".install/shared/bin/kit-author"
env = dict(os.environ, KIT_DIR=str(kit), KIT_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*args, **kw):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=dict(env, **kw),
                       timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# ---------------------------------------------------------------- books and the launch checklist
rc, o, e = run("book", "add", "The Lamp and the Road", "--series", "Lamp", "--launch", "2027-01-19")
check(rc == 0 and "Added The Lamp and the Road (Lamp), launching Tue 19-Jan-2027" in o, "book add", o + e)
run("book", "add", "The Lamp and the Road: A 40-Day Devotional", "--series", "Lamp", "--launch", "2027-01-19")
rc, o, e = run("launch", "The Lamp and the Road")
check(rc == 0 and o.startswith("Launch: The Lamp and the Road, Tue 19-Jan-2027"), "the exact title wins over another "
      "that starts the same", o + e)
rc, o, e = run("launch", "The Lamp")
check(rc == 1 and "fits more than one book" in e, "a start that fits two books asks which", e)
rc, o, e = run("launch", "The Lamp and the Road")
check("  1. [!] Final manuscript locked: every edit in (Wed 21-Oct-2026, -90 days)" in o
      and "Launch day: live in every format" in o and "(Tue 19-Jan-2027, +0 days)" in o, "the checklist, dated back", o + e)
rc, o, e = run("launch", "The Lamp and the Road", "done", "1", "2")
check(rc == 0 and "Done: Final manuscript locked" in o, "launch done N", o + e)
rc, o, e = run("launch", "The Lamp and the Road", "add", "Book signing at the church", "--offset", "10")
check(rc == 0 and "(+10 days)" in o, "launch add", o + e)
rc, o, e = run("brief")
check(o.startswith("Author (personal)\n") and 'Overdue for The Lamp and the Road: 4 items, the oldest "ISBNs assigned' in o
      and "Final manuscript locked" not in o, "brief: overdue items folded into a line, the done ones gone", o)
check("Cover final" not in o, "brief: items more than 30 days late drop off", o)
rc, o, e = run("brief", KIT_TODAY="2027-01-17")
check("Due Tue 19-Jan-2027 for The Lamp and the Road: Launch day: live in every format" in o
      and 'Overdue for The Lamp and the Road: 8 items, the oldest "Proof copy ordered"' in o, "brief: due in the next three days first; many "
      "overdue items in one line", o)
rc, o, e = run("brief", "weekly")
check("Launching Tue 19-Jan-2027: The Lamp and the Road (checklist 2 of 20)" in o, "weekly: launches in 60 days", o)
rc, o, e = run("books")
check("The Lamp and the Road [Lamp]: production, launch Tue 19-Jan-2027; launch checklist 2 of 20" in o, "books", o)

# ---------------------------------------------------------------- the series bible and the check
run("bible", "Lamp", "add", "Eliah", "--fact", "eyes=brown", "--fact", "father=Joram", "--age", "book1=17")
run("bible", "Lamp", "add", "Mirah", "--fact", "town=Bethel")
run("bible", "Lamp", "add", "Bethel", "--kind", "place")
rc, o, e = run("bible", "Lamp")
check("Characters:" in o and "Eliah: eyes: brown; father: Joram; age 17 in book1" in o and "Places:" in o, "bible show", o)
(tmp / "book1.md").write_text("""Eliah was seventeen years old when the lamp went out.

Eliah's green eyes searched the road. Eliah's father, Jorem, waited at the gate.

Elliah walked on. Elliah did not look back, and the Tabor road was long.

Mirah came out of Bethel. Tabor stood above them. On the road to Tabor they rested.

At the well Eliah, now nineteen, drank deeply.
""", encoding="utf-8")
(tmp / "book2.md").write_text("""The sixteen-year-old Eliah lit the lamp again.

Mirah's town, Bethel, was quiet under Tabor.
""", encoding="utf-8")
rc, o, e = run("bible", "Lamp", "check", str(tmp / "book1.md"), str(tmp / "book2.md"), "--write")
check(rc == 0 and '"Elliah" (2 times, first in book1.md, paragraph 3) looks like Eliah' in o, "check: a close spelling", o + e)
check("Eliah's eyes: the bible says brown; book1.md, paragraph 2 says green" in o, "check: a fact the text contradicts", o)
check("Eliah's father: the bible says Joram; book1.md, paragraph 2 says Jorem" in o, "check: a relation that differs", o)
check("Eliah in book1.md: the text gives 17, 19" in o, "check: two ages in one book", o)
check("Eliah: younger in a later manuscript (17 then 16" in o, "check: younger in a later book", o)
check("- Tabor (3 times)" in o, "check: names the bible doesn't have", o)
check("Mirah's town" not in o.split("## Facts")[1].split("##")[0] or "says Bethel" not in o, "a fact that agrees isn't flagged", o)
check((kit / "author/bible/lamp/check-2026-12-10.md").exists(), "--write saves the report")
(kit / ".install/shared/morning/config").write_text('AUTHOR_COMMON_WORDS="Tabor, Gate"\n', encoding="utf-8")
rc, o, e = run("bible", "Lamp", "check", str(tmp / "book1.md"), str(tmp / "book2.md"))
check(rc == 0 and "Tabor (" not in o and "Elliah" in o, "AUTHOR_COMMON_WORDS: a word your books use isn't a name", o + e)
(kit / ".install/shared/morning/config").write_text("", encoding="utf-8")
rc, o, e = run("bible", "Lamp", "check")
check(rc == 0 and "Consistency check: Lamp" in o, "check again: the files are remembered", o + e)

# ---------------------------------------------------------------- royalties
def xlsx(path, sheets):
    """A workbook like KDP's: shared strings, numbers, and a date serial."""
    strings, sheet_xml = [], []

    def sidx(s):
        if s not in strings:
            strings.append(s)
        return strings.index(s)
    for name, rows in sheets:
        out = []
        for r, row in enumerate(rows, 1):
            cells = []
            for c, v in enumerate(row):
                ref = f"{chr(65 + c)}{r}"
                if isinstance(v, (int, float)):
                    cells.append(f'<c r="{ref}"><v>{v}</v></c>')
                else:
                    cells.append(f'<c r="{ref}" t="s"><v>{sidx(v)}</v></c>')
            out.append(f'<row r="{r}">{"".join(cells)}</row>')
        sheet_xml.append((name, f'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
                                f'2006/main"><sheetData>{"".join(out)}</sheetData></worksheet>'))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/'
                   'spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets>' + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in
                                        enumerate(sheet_xml, 1)) + '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.'
                   'openxmlformats.org/package/2006/relationships">' + "".join(
                       f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheet_xml) + 1))
                   + '</Relationships>')
        for i, (_, x) in enumerate(sheet_xml, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", x)
        z.writestr("xl/sharedStrings.xml", '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/'
                   'spreadsheetml/2006/main">' + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")


HEAD = ["Royalty Date", "Title", "Author Name", "ASIN/ISBN", "Marketplace", "Royalty Type", "Transaction Type",
        "Units Sold", "Units Refunded", "Net Units Sold", "Avg. List Price", "Royalty", "Currency"]
xlsx(tmp / "kdp.xlsx", [
    ("eBook Royalty", [["Sales Period: October 2026"], HEAD,
                       [46296, "The Lamp and the Road", "Author", "B0X", "Amazon.com", "70%", "Standard", 12, 1, 11, 4.99, 38.42, "USD"],
                       [46297, "The Lamp and the Road", "Author", "B0X", "Amazon.co.uk", "70%", "Standard", 3, 0, 3, 3.99, 7.12, "GBP"]]),
    ("Paperback Royalty", [HEAD,
                           [46300, "The Lamp and the Road", "Author", "979", "Amazon.com", "60%", "Standard", 20, 0, 20, 14.99, 61.30, "USD"]]),
    # The same sales again in a combined tab and an orders tab: never counted twice.
    ("Combined Sales", [HEAD,
                        [46296, "The Lamp and the Road", "Author", "B0X", "Amazon.com", "70%", "Standard", 12, 1, 11, 4.99, 38.42, "USD"],
                        [46300, "The Lamp and the Road", "Author", "979", "Amazon.com", "60%", "Standard", 20, 0, 20, 14.99, 61.30, "USD"]]),
    ("eBook Orders", [["Order Date", "Title", "ASIN", "Marketplace", "Net Units Sold"],
                      [46296, "The Lamp and the Road", "B0X", "Amazon.com", 11]])])
rc, o, e = run("royalties", "import", str(tmp / "kdp.xlsx"))
led = json.loads((kit / "author/royalties/ledger.json").read_text(encoding="utf-8")) if (kit / "author/royalties/ledger.json").exists() else {}
check(rc == 0 and "Imported kdp.xlsx (kdp): 3 total(s) for 2026-10; $99.72 in USD." in o, "import a KDP workbook", o + e)
check((oct((kit / "author/royalties/ledger.json").stat().st_mode & 0o777) == "0o600"
       and oct((kit / "author/royalties").stat().st_mode & 0o777) == "0o700") if os.name == "posix" else True,
      "the ledger is owner-only")
check({(r["format"], r["currency"]) for r in led.get("rows", [])} == {("ebook", "USD"), ("ebook", "GBP"), ("paperback", "USD")}
      and next(r for r in led["rows"] if r["format"] == "ebook" and r["currency"] == "USD")["units"] == 11,
      "formats from the sheet names; net units", led)
check("Author Name" not in json.dumps(led) and "B0X" not in json.dumps(led), "totals only: no other columns kept")
rc, o, e = run("royalties", "import", str(tmp / "kdp.xlsx"))
check(rc == 1 and "imported already" in e, "the same file twice is refused", e)
(tmp / "ingram.csv").write_text("Period,Title,ISBN,Format,Market,Net Qty,Publisher Compensation,Currency\n"
                                "2026-11,The Lamp and the Road,979,Paperback,US,5,22.50,USD\n"
                                "2026-11,The Lamp and the Road,979,Hardcover,US,2,(4.10),USD\n", encoding="utf-8")
rc, o, e = run("royalties", "import", str(tmp / "ingram.csv"))
check(rc == 0 and "(ingramspark)" in o and "$18.40 in USD" in o, "import an IngramSpark CSV (a return in brackets)", o + e)
xlsx(tmp / "kdp2.xlsx", [("eBook Royalty", [HEAD, [46296, "The Lamp and the Road", "A", "B0X", "Amazon.com", "70%",
                                                    "Standard", 14, 0, 14, 4.99, 48.90, "USD"]])])
rc, o, e = run("royalties", "import", str(tmp / "kdp2.xlsx"), "--whole")
check(rc == 0 and "replaced 3 earlier total(s) for those months" in o, "a later KDP report for October, said to be the whole of it, replaces it", o + e)
rc, o, e = run("royalties", "--html")
check(rc == 0 and "Royalties, 2026: $67.30 on 21 units (in USD; no other currencies)" in o
      and "By month: Oct $48.90 (14); Nov $18.40 (7)" in o, "the dashboard's totals", o + e)
page = kit / "author/royalties/dashboard-2026.html"
check(page.exists() and "<svg" in page.read_text(encoding="utf-8") and "$67.30" in page.read_text(encoding="utf-8"), "--html: a page with a chart")
rc, o, e = run("royalties", "--year", "2025")
check("No royalties for 2025" in o, "a year with nothing", o)
rc, o, e = run("brief", "weekly")
check("Royalties, November: $18.40 (kit-author royalties)" in o, "weekly: last month's royalties", o)
rc, o, e = run()
check("Royalties, November: $18.40 on 7 units" in o and "Launch Tue 19-Jan-2027: The Lamp and the Road" in o, "overview", o)
check((kit / "author/royalties/.gitignore").read_text(encoding="utf-8") == "*\n", "the royalties folder keeps itself out of history")
# Your own launch checklist replaces the usual one; a book's own items stay on top.
(kit / "author/launch-checklist.json").write_text(json.dumps([[-10, "Order the banners"],
                                                              {"offset": 0, "item": "Launch party"}, ["bad"], [5, ""]]), encoding="utf-8")
rc, o, e = run("launch", "The Lamp and the Road")
check(rc == 0 and "Order the banners" in o and "Launch party" in o and "Book signing at the church" in o
      and "Proof copy ordered" not in o, "author/launch-checklist.json: your checklist, the book's items on top", o + e)
(kit / "author/launch-checklist.json").write_text("not json", encoding="utf-8")
rc, o, e = run("launch", "The Lamp and the Road")
check(rc == 0 and "Proof copy ordered" in o, "an unreadable checklist file: the usual checklist", o + e)
(tmp / "junk.csv").write_text("a,b\n1,2\n", encoding="utf-8")
rc, o, e = run("royalties", "import", str(tmp / "junk.csv"))
check(rc == 1 and "no royalty rows" in e, "a file that isn't a report is refused", e)

# ---------------------------------------------------------------- the launch dashboard (1.8.6)
kit2 = tmp / "kit2"
(kit2 / "author/royalties").mkdir(parents=True)
(kit2 / ".install/shared/morning").mkdir(parents=True)
(kit2 / "author/books.json").write_text(json.dumps({"books": [
    {"title": "Ruth & the Harvest", "series": "", "status": "launched", "launch": "2026-05-01", "done": {}},
    {"title": "The Lamp and the Road", "series": "Lamp", "status": "production", "launch": "2027-01-19",
     "done": {"Final manuscript locked: every edit in": "2026-10-20", "Cover final: front, spine, and back, with the back-cover copy": "2026-11-04"}},
]}), encoding="utf-8")
rows = []
def row(month, title, royalty, currency="USD", units=3):
    rows.append({"platform": "kdp", "month": month, "title": title, "format": "ebook", "market": "US", "currency": currency,
                 "units": units, "royalty": royalty})
row("2026-04", "Old Book", 7.0)                                   # covered; May has no report at all
for i, m in enumerate(["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]):
    row(m, "Ruth & the Harvest", 10.0 * (i + 1))                  # a straight line: 10, 20, ... 60
row("2026-09", "The Lamp and the Road", 5.0); row("2026-10", "The Lamp and the Road", 15.0)
row("2026-11", "The Lamp and the Road", 10.0)
row("2026-11", "Single Month", 4.0)
row("2026-11", "Ruth & the Harvest", 3.5, currency="EUR")
row("2026-12", "Ruth & the Harvest", 999.0)                       # the month isn't over: never counted
(kit2 / "author/royalties/ledger.json").write_text(json.dumps({"rows": rows, "imports": []}), encoding="utf-8")
env2 = dict(env, KIT_DIR=str(kit2))


def run2(*args):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env2, timeout=120,
                       stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, o, e = run2("dashboard")
check(rc == 0 and o.startswith("Book launch dashboard, Thu 10-Dec-2026 (personal)"), "dashboard: runs, marked personal", o + e)
check("The Lamp and the Road (production): launches Tue 19-Jan-2027 (in 40 days); checklist 2 of" in o
      and "overdue:" in o and "next:" in o, "dashboard: a coming launch's milestones (done, overdue, next)", o)
check("Ruth & the Harvest (launched): launched Fri 01-May-2026" in o, "dashboard: a launched book", o)
check("Royalties, Apr-2026 to Nov-2026" in o or "Royalties, Jan-2026 to Nov-2026" in o or "to Nov-2026 (USD" in o,
      "dashboard: royalties up to the last month that's over", o)
check("999" not in o, "dashboard: the month that isn't over isn't counted", o)
check("No report imported for May-2026: left out, not counted as nothing" in o, "dashboard: a month no report covers", o)
check("Other currencies (not converted): 3.50 EUR" in o, "dashboard: other currencies listed, not converted", o)
check("Ruth & the Harvest: Dec $70.00 to $70.00, Jan $80.00 to $80.00, Feb $90.00 to $90.00 (the trend of the last 6 "
      "months (+$10.00 a month), give or take its widest miss ($0.00))" in o, "dashboard: four or more months: the trend", o)
check("The Lamp and the Road: Dec $5.00 to $15.00, Jan $5.00 to $15.00, Feb $5.00 to $15.00 (the lowest to the highest "
      "of the 3 months so far" in o, "dashboard: two or three months: their range", o)
check("Single Month: not enough history (1 month of royalties)" in o, "dashboard: one month: not enough history", o)
allb = [ln for ln in o.splitlines() if ln.strip().startswith("All books:")]
check(allb and "the trend of the last 6 months" in allb[0], "dashboard: all books together", allb)
rc, o, e = run2("dashboard", "--ahead", "1", "--months", "3")
check(rc == 0 and "Forecast, Dec-2026 (a range" in o and "Royalties, Sep-2026 to Nov-2026" in o,
      "dashboard: --months and --ahead", o + e)
rc, o, e = run2("dashboard", "--months", "2")
check(rc == 1 and "--months is 3 to 60" in e, "dashboard: --months out of range", e)
rc, o, e = run2("dashboard", "--html")
page = kit2 / "author/royalties/launch-dashboard.html"
txt = page.read_text(encoding="utf-8") if page.exists() else ""
check(rc == 0 and "<svg" in txt and "Forecast range" in txt and "Milestones" in txt and "Ruth &amp; the Harvest" in txt
      and "999" not in txt, "dashboard --html: the page, with the chart and the forecast band", o + e)
check((oct(page.stat().st_mode & 0o777) == "0o600") if os.name == "posix" and page.exists() else True,
      "dashboard --html: owner-only, beside the ledger (kept out of history)")
(kit2 / "author/royalties/ledger.json").unlink()
rc, o, e = run2("dashboard")
check(rc == 0 and "Royalties: none imported yet" in o and "Milestones" in o, "dashboard: no royalties yet", o + e)
rc, o, e = run2("brief", "weekly")
check("dashboard" not in o.lower() and "forecast" not in o.lower(), "the brief stays as it was (the dashboard is never in a text)", o)

# ---------------------------------------------------------------- the advance reader team (1.8.23)
rc, o, e = run("readers")
check(rc == 0 and o.startswith("No reader team yet"), "readers: none yet", o + e)
rc, o, e = run("readers", "add", "Avery Stone", "--contact", "avery@example.com")
check(rc == 0 and "Added Avery Stone to the reader team (1 now)." in o, "readers add", o + e)
rc, o, e = run("readers", "add", "avery stone")
check(rc == 1 and "already on the team" in e, "no reader twice", e)
csvf = tmp / "signups.csv"
csvf.write_text("Name,Email\nBlair Fox,blair@example.com\nCasey Lin,casey@example.com\nAvery Stone,x@example.com\n", encoding="utf-8")
rc, o, e = run("readers", "import", str(csvf))
check(rc == 0 and "Imported 2 reader(s); the team has 3." in o, "readers import skips one already there", o + e)
team = kit / "author/readers/team.json"
check(((oct(team.stat().st_mode & 0o777) == "0o600" and oct(team.parent.stat().st_mode & 0o777) == "0o700")
       if os.name == "posix" else True)
      and (team.parent / ".gitignore").read_text(encoding="utf-8") == "*\n", "the team is owner-only and out of Kit's history")
rc, o, e = run("readers", "sent", "The Lamp and the Road", "all", "--format", "paperback")
check(rc == 0 and "3 reader(s) marked sent The Lamp and the Road (paperback)." in o, "readers sent all", o + e)
rc, o, e = run("readers", "reviewed", "The Lamp and the Road", "Blair", "--where", "goodreads")
check(rc == 0 and "1 reader(s) marked reviewed The Lamp and the Road on goodreads." in o, "readers reviewed", o + e)
rc, o, e = run("readers", "reviewed", "The Lamp and the Road", "Blair", "--where", "myspace")
check(rc == 1 and "--where is one of" in e, "an unknown review site is refused", e)
rc, o, e = run("readers", "status", "The Lamp and the Road")
check("3 copies out, 1 review(s) in" in o and "Blair Fox: reviewed Thu 10-Dec-2026 on goodreads" in o
      and "Casey Lin: sent Thu 10-Dec-2026" in o, "readers status", o + e)
rc, o, e = run("brief", "morning")
check("Reader team" not in o, "before launch day, no reader lines in the morning brief", o)
rc, o, e = run("brief", "weekly")
check("Reader team, The Lamp and the Road: 3 copies out, 1 review(s) in" in o and "Avery" not in o
      and "example.com" not in o, "the weekly brief: counts only", o)
rc, o, e = run("brief", "morning", KIT_TODAY="2027-01-22")
check("Reader team, The Lamp and the Road: 2 to ask for a review (1 of 3 in)." in o and "Casey" not in o,
      "after launch: who to ask, counted", o)
rc, o, e = run("readers", "ask", "The Lamp and the Road", "--link", "https://example.com/lamp", "--where", "amazon",
               KIT_TODAY="2027-01-22", AUTHOR_NAME="Jordan Writer")
req = kit / "author/readers/requests/the-lamp-and-the-road-2027-01-22.md"
body = req.read_text(encoding="utf-8") if req.exists() else ""
check(rc == 0 and "Drafted 2 review request(s)" in o and "never sent" in o, "readers ask drafts", o + e)
check("Drafts only: Kit never sends these." in body and "## To Avery Stone <avery@example.com>" in body
      and "Hi Casey," in body and "on Amazon" in body and "https://example.com/lamp" in body
      and "Jordan Writer" in body and "Blair" not in body, "the drafts: one per reader who hasn't reviewed", body[:900])
check((oct(req.stat().st_mode & 0o777) == "0o600") if os.name == "posix" else True, "the drafts are owner-only")
rc, o, e = run("readers", "ask", "The Lamp and the Road", KIT_TODAY="2027-01-25")
check(rc == 0 and o.startswith("Nobody to ask"), "nobody asked twice within READER_NUDGE_DAYS", o + e)
rc, o, e = run("brief", "morning", KIT_TODAY="2027-01-25")
check("Reader team" not in o, "the brief stays quiet while they were just asked", o)
rc, o, e = run("readers", "ask", "The Lamp and the Road", KIT_TODAY="2027-02-01")
check(rc == 0 and "Drafted 2 review request(s)" in o, "a week later they can be asked again", o + e)
rc, o, e = run("readers", "pause", "Casey")
check(rc == 0 and "paused" in o, "readers pause", o + e)
rc, o, e = run("readers", "remove", "Avery")
check(rc == 1 and "Add --yes" in o, "remove asks for --yes", o + e)
rc, o, e = run("readers", "remove", "Avery", "--yes")
check(rc == 0 and "Removed Avery Stone." in o and "Avery" not in team.read_text(encoding="utf-8"), "remove --yes", o + e)
rc, o, e = run("readers", "reviewed", "The Lamp and the Road", "Nobody")
check(rc == 1 and "no reader 'Nobody'" in e, "an unknown reader", e)

# ---------------------------------------------------------------- writing pace (1.8.31)
shutil.copy(ROOT / "shared/kit_restday.py", kit / ".install/shared/kit_restday.py")
(kit / ".install/shared/morning/config").write_text('REST_DAY="saturday"\n', encoding="utf-8")
ms = tmp / "manuscript"
ms.mkdir()
(ms / "ch01.md").write_text("# Chapter One\n\n" + "word " * 1000, encoding="utf-8")
(ms / "ch02.md").write_text("# Chapter Two\n\n" + "word " * 500, encoding="utf-8")
rc, o, e = run("pace", "Ruth Retold", "--target", "10,000", "--deadline", "2027-01-30", "--file", str(ms),
               "--chapters", "10", KIT_TODAY="2027-01-01")
check(rc == 0 and "Writing goal for Ruth Retold: 10,000 words by Sat 30-Jan-2027, 10 chapters." in o
      and "1,504 of 10,000 words (15%); 2 of 10 chapters, 8 left; not enough days counted yet, 340 a day needed over 25 "
      "writing days to make Sat 30-Jan-2027" in o, "a goal: counted from a folder of chapters, the rest day left out",
      o + e)
(ms / "ch03.md").write_text("Chapter Three\n\n" + "word " * 2000, encoding="utf-8")
rc, o, e = run("pace", KIT_TODAY="2027-01-08")
check(rc == 0 and "Ruth Retold: 3,506 of 10,000 words (35%); 3 of 10 chapters, 7 left; lately 286 words a day, 342 a "
      "day needed over 19 writing days to make Sat 30-Jan-2027 (behind); at the recent pace it's done about "
      "Sun 31-Jan-2027" in o and "over 28" not in o, "a week on: the pace measured, behind, and when it would be done",
      o + e)
rc, o, e = run("brief", "weekly", KIT_TODAY="2027-01-08")
check("Writing pace for Ruth Retold: 3,506 of 10,000 words (35%); 3 of 10 chapters, 7 left; lately 286 words a day, "
      "342 a day needed over 19 writing days to make Sat 30-Jan-2027 (behind) (kit-author pace)" in o
      and o.startswith("Author (personal)"), "the weekly review's pace line", o + e)
(ms / "ch04.md").write_text("Chapter Four\n\n" + "word " * 3000, encoding="utf-8")
rc, o, e = run("brief", "morning", KIT_TODAY="2027-01-09")
log = json.loads((kit / "author/pace.json").read_text(encoding="utf-8"))["goals"]["Ruth Retold"]["log"]
check("Writing pace" not in o and log[-1] == {"on": "2027-01-09", "words": 6508},
      "the morning brief keeps the day's count, quietly", (o, log))
single = tmp / "book.md"
single.write_text("# The Book\n\nChapter 1\n\n" + "a " * 300 + "\n\nChapter 2\n\n" + "b " * 300, encoding="utf-8")
rc, o, e = run("pace", "One File", "--target", "5000", "--deadline", "2027-02-01", "--file", str(single),
               KIT_TODAY="2027-01-09")
check(rc == 0 and "6" in o and "of 5,000 words" in o, "a single file counts", o + e)
check(run("pace", "One File", KIT_TODAY="2027-01-09")[1].count("chapters") == 0, "no chapter goal: no chapter count")
sys.path.insert(0, str(ROOT / "tests"))
import docfixtures  # noqa: E402
shutil.copy(ROOT / "shared/kit_daily.py", kit / ".install/shared/kit_daily.py")
wd = tmp / "draft.docx"
docfixtures.docx(wd, [("title", "The Draft"), ("h1", "The Call"), ("p", "one two three four five"),
                      ("h1", "The Road"), ("p", "six seven eight")])
rc, o, e = run("pace", "Word Draft", "--target", "1000", "--deadline", "2027-02-01", "--file", str(wd),
               "--chapters", "12", KIT_TODAY="2027-01-09")
check(rc == 0 and "14 of 1,000 words (1%); 2 of 12 chapters, 10 left" in o,
      "a Word manuscript: its words, and its top headings as chapters", o + e)
rc, o, e = run("pace", "Hand Count", "--target", "4000", "--deadline", "2027-02-01", "--words", "1000",
               KIT_TODAY="2027-01-01")
rc, o, e = run("pace", "Hand Count", "--words", "1600", KIT_TODAY="2027-01-04")
check(rc == 0 and "1,600 of 4,000 words (40%); lately 200 words a day" in o, "a goal counted by hand (--words)", o + e)
rc, o, e = run("pace", "Hand Count", KIT_TODAY="2027-02-03")
check("the date (Mon 01-Feb-2027) has passed with 2,400 words to go" in o, "a date that's passed", o + e)
rc, o, e = run("pace", "Ruth Retold", "--file", str(tmp / "nowhere"))
check(rc == 1 and "isn't there" in e, "a manuscript that isn't there is refused", e)
rc, o, e = run("pace", "Hand Count", "--clear")
check(rc == 0 and "Removed the writing goal for Hand Count" in o, "--clear", o + e)
rc, o, e = run("pace", "New One", "--target", "1000")
check(rc == 1 and "needs --target and --deadline" in e, "a goal needs a date", e)

# ---------------------------------------------------------------- 1.8.40: the editorial freeze
ms = tmp / "lamp.md"
ms.write_text("# Chapter 1\n\nEliah walked to the well at dawn.\n\nThe road was long and dusty.\n\n# Chapter 2\n\n"
              "Mirah waited by the gate.\n\nShe sang an old song.\n", encoding="utf-8")
rc, o, e = run("freeze", "The Lamp and the Road", "--file", str(ms), "--milestone", "after copyediting")
check(rc == 0 and "The Lamp and the Road: frozen after copyediting (Thu 10-Dec-2026): 4 paragraphs, 23 words." in o,
      "freeze: the manuscript locked at a named milestone", o + e)
fz = kit / "author/freeze"
check((fz / ".gitignore").read_text(encoding="utf-8") == "*\n"
      and (os.name == "nt" or oct((fz / "the-lamp-and-the-road").stat().st_mode & 0o777) == "0o700"),
      "the frozen text is owner-only (POSIX) and never in Kit's history")
rc, o, e = run("freeze", "The Lamp and the Road", "--file", str(ms), "--milestone", "After copyediting")
check(rc == 1 and "already frozen after copyediting" in e, "the same milestone twice is refused", e)
ms.write_text("# Chapter 1\n\nEliah walked to the well before dawn.\n\n# Chapter 2\n\nMirah waited by the gate.\n\n"
              "A stranger came with news from the north.\n\nShe sang an old song.\n", encoding="utf-8")
rc, o, e = run("freeze", "The Lamp and the Road", "changes")
check(rc == 0 and "3 changes since it was frozen after copyediting (Thu 10-Dec-2026); 23 words then, 25 now." in o
      and "## Chapter 1" in o and "- [ ] paragraph 1, changed: …to the well [-at-]{+before+} dawn.…" in o
      and "- [ ] paragraph 2 (as frozen), removed: \u201cThe road was long and dusty.\u201d (6 words)" in o
      and "## Chapter 2" in o and "- [ ] paragraph 2, added: \u201cA stranger came with news from the north.\u201d (8 words)" in o,
      "changes: every paragraph changed, removed, or added since, by chapter, as a checklist", o + e)
rc, o, e = run("freeze", "The Lamp and the Road", "changes", "--write")
saved = fz / "the-lamp-and-the-road/changes-after-copyediting-2026-12-10.md"
check(rc == 0 and saved.is_file() and "Decide which need a second proof:" in saved.read_text(encoding="utf-8"),
      "changes --write saves the checklist beside the freeze", o + e)
rc, o, e = run("freeze")
check("The Lamp and the Road: frozen after copyediting (Thu 10-Dec-2026), 23 words" in o, "freeze: the list", o)
rc, o, e = run("freeze", "The Lamp and the Road", "changes", "--milestone", "after proofs")
check(rc == 1 and "no freeze 'after proofs'" in e, "a milestone that isn't there", e)

# ---------------------------------------------------------------- 1.8.40: the rights and permissions log
rt = tmp / "lamp-rights.md"
rt.write_text(
    "Copyright page. Scripture quotations are taken from the Holy Bible, New International Version.\n\n"
    "# Chapter 1\n\n\u201cLight rises on the patient road and the morning keeps its word\u201d (Romans 5:8). We begin.\n\n"
    "The psalmist sings, \u201cThe Lord is my shepherd, I lack nothing\u201d (Psalm 23:1-3, ESV).\n\n"
    "See Romans 8:28 for more on this.\n\n"
    "> The morning bell is ringing clear\n> Across the valley wide\n> \u2014 A. Hymnwriter\n\n"
    "\u201cLong quotation from a modern author that runs on for more than twenty-five words so that it counts as a "
    "quotation needing a decision about permission and fair use here today,\u201d \u2014 Ann Writer, Modern Book\n\n"
    "![Sunrise over the hills](images/sunrise.jpg)\n", encoding="utf-8")
rc, o, e = run("rights", "The Lamp and the Road", "scan", str(rt))
check(rc == 0 and "Scripture in the NIV unless tagged; 3 quotation(s), song(s) or poem(s), and image(s)" in o
      and "NIV: 1 verse, within Biblica's limit of 500 verses and under 25% of the text" in o
      and "ESV: 3 verses, within Crossway's limit" in o and "Romans" not in o
      and "song or poem (Chapter 1): \u201cThe morning bell is ringing clear / Across the valley wide\u201d \u2014 A. Hymnwriter" in o
      and "\u2014 Ann Writer, Modern Book [to-check]" in o and "image (Chapter 1, paragraph 6)" in o
      and "Read-only: --write keeps it" in o and not (kit / "author/rights").exists(),
      "scan: the translation from the copyright page, verses against each limit, a reference only not counted, the "
      "quotation, the song, the image; read-only", o + e)
small = tmp / "small.md"
small.write_text("\u201cLight rises on the patient road and the morning keeps its word\u201d (Romans 5:8). Amen.\n",
                 encoding="utf-8")
rc, o, e = run("rights", "The Lamp and the Road", "scan", str(small), "--translation", "NIV")
check("! NIV: 1 verse, over its limit (" in o and "of the text, at or over its 25%): written permission from Biblica is needed"
      in o, "scan: a translation over its share of the text needs permission", o + e)
rc, o, e = run("rights", "The Lamp and the Road", "scan", str(rt), "--write")
log = json.loads((kit / "author/rights/the-lamp-and-the-road.json").read_text(encoding="utf-8"))
check(rc == 0 and [i["id"] for i in log["items"]] == ["R1", "R2", "R3"] and log["default"] == "NIV"
      and log["bible"]["ESV"]["verses"] == 3, "scan --write: kept, numbered", log)
ids = {i["kind"]: i["id"] for i in log["items"]}
rc, o, e = run("rights", "The Lamp and the Road", "set", ids["song or poem"], "public-domain", "--note", "1850 hymnal")
rc, o, e = run("rights", "The Lamp and the Road", "set", ids["image"], "own")
rc, o, e = run("rights", "The Lamp and the Road", "set", ids["quotation"], "granted")
check(rc == 1 and "keeps its terms" in e, "granted only with its terms", e)
rc, o, e = run("rights", "The Lamp and the Road", "grant", ids["quotation"], "--from", "Modern House", "--uses", "print",
               "--languages", "English", "--expires", "2027-01-01")
check(rc == 0 and "! the grant covers print; the book is also ebook" in o
      and "! the grant expires Fri 01-Jan-2027, before the launch Tue 19-Jan-2027" in o,
      "grant: a format it doesn't cover and an expiry before the launch are flagged", o + e)
run("book", "set", "The Lamp and the Road", "--language", "Spanish")
rc, o, e = run("rights", "The Lamp and the Road")
check("the grant is for English; the book is in Spanish" in o and "[public-domain]" in o and "[own]" in o
      and "from Modern House; uses print; languages English; expires Fri 01-Jan-2027" in o, "the log: decisions, terms, "
      "and another language flagged", o)
rc, o, e = run("rights")
check("The Lamp and the Road: 3 item(s), 2 translation(s); 1 to clear before the launch Tue 19-Jan-2027" in o,
      "rights: every book's count", o)
rc, o, e = run("brief", "weekly")
check("Rights to clear before print for The Lamp and the Road: 1" in o, "weekly: rights not cleared before a launch", o)
run("book", "add", "Second Book", "--launch", "2027-06-01")
rc, o, e = run("rights", "Second Book", "scan", str(rt), "--write")
check("! granted for The Lamp and the Road, not for this book" in o, "the same quotation in another book: its grant "
      "doesn't carry over", o)
rt.write_text(rt.read_text(encoding="utf-8").replace("> The morning bell is ringing clear\n> Across the valley wide\n"
                                                     "> \u2014 A. Hymnwriter\n\n", ""), encoding="utf-8")
rc, o, e = run("rights", "The Lamp and the Road", "scan", str(rt), "--write")
log = json.loads((kit / "author/rights/the-lamp-and-the-road.json").read_text(encoding="utf-8"))
st = {i["id"]: i["status"] for i in log["items"]}
check("1 no longer in it" in o and st[ids["song or poem"]] == "not-in-it-now" and st[ids["quotation"]] == "granted",
      "a rescan keeps the decisions, and marks what's no longer in it", o)
rc, o, e = run("rights", "limits")
check(rc == 0 and "NIV     500 verses, under 25% of the work's text" in o and "NASB   1000 verses, under 50%" in o
      and "KJV   public domain in the US" in o, "limits: the translations' notices", o)

# ---------------------------------------------------------------- 1.8.46: narration, chapters, editions, style
ms = tmp / "dawn-v1.md"
ms.write_text("""# Dedication

For the readers.

# Chapter 1: Dawn

The sun rose over the valley. Eliah walked down to the well with 12 jars. Everyone was asleep.

He counted them twice. Then he sat and waited for his father. The dog slept.

# Chapter 2: Noon

By noon the heat was heavy on the road. No one spoke of the letter until the wind came up from the river.

# Chapter 3: Dusk

At dusk they reached the gate and the watchman let them in without a word to anyone.
""", encoding="utf-8")
run("book", "add", "Dawn Rising", "--series", "Valley")
srt = tmp / "ch1.srt"
srt.write_text("""1
00:00:01,000 --> 00:00:05,000
Chapter one. Dawn. The sun rose over the valley. Eliah walked to the well with twelve jars.

2
00:01:06,000 --> 00:01:12,000
Every one was asleep. He counted them twice. He counted them twice. Then he sat and waited for his brother.
""", encoding="utf-8")
rc, o, e = run("narration", "Dawn Rising", str(srt), "--file", str(ms), "--chapter", "1", "--write")
check(rc == 1 and "4 to listen to" in o and "left out: \u201cdown\u201d" in o
      and "[1:06] paragraph 2: read twice: \u201cHe counted them twice\u201d" in o
      and "the book has \u201cfather\u201d, the reader \u201cbrother\u201d" in o
      and "left out: the sentence \u201cThe dog slept\u201d" in o,
      "narration: words and sentences left out, a line read twice, a substitution; 12 and twelve are the same", o + e)
saved = list((kit / "author/audio").glob("pickups-*.md"))
check(saved and (os.name != "posix" or oct(saved[0].stat().st_mode & 0o777) == "0o600")
      and (kit / "author/audio/.gitignore").exists(),
      "the pickup list is saved for you only", saved)
good = tmp / "good.txt"
good.write_text(ms.read_text(encoding="utf-8").replace("#", "").replace("For the readers.", "For the readers"))
rc, o, e = run("narration", "Dawn Rising", str(good), "--file", str(ms))
check(rc == 0 and "0 to listen to; 100.0%" in o, "a clean reading: nothing to pick up", o + e)
rc, o, e = run("narration", "Dawn Rising", str(srt), "--file", str(ms))
check("Not in the transcript: Dedication; Chapter 2: Noon; Chapter 3: Dusk" in o, "chapters not in it, named once", o)
rc, o, e = run("narration", "Dawn Rising", str(srt))
check(rc == 1 and "which manuscript" in e, "no manuscript named and no freeze: it asks", o + e)
aud, tr = tmp / "audio", tmp / "transcripts"
aud.mkdir()
tr.mkdir()
for n in ("00_Opening Credits", "01_Dedication", "02_Chapter 1", "03_Chapter 2", "10_Chapter 3", "11_Closing Credits"):
    (aud / f"{n}.mp3").write_bytes(b"x")
rc, o, e = run("chapters", "Dawn Rising", str(aud), "--file", str(ms))
check(rc == 0 and "all there and in order" in o and "no retail sample" in o, "chapters: a whole set", o + e)
(aud / "10_Chapter 3.mp3").rename(aud / "02b_Chapter Three.mp3")
(aud / "11_Closing Credits.mp3").rename(aud / "02c_Closing Credits.mp3")
(aud / "04_Chapter 2 take 2.mp3").write_bytes(b"x")
(aud / "01_Dedication.mp3").unlink()
rc, o, e = run("chapters", "Dawn Rising", str(aud), "--file", str(ms))
check(rc == 1 and "'Chapter 2: Noon' comes after 'Chapter 3: Dusk'" in o and "Chapter 2: Noon: twice" in o
      and "missing: Dedication" in o and "should come last" in o,
      "chapters: out of order, twice, missing, and credits in the wrong place", o + e)
(tr / "02_Chapter 1.txt").write_text("Chapter two. Noon. By noon the heat", encoding="utf-8")
rc, o, e = run("chapters", "Dawn Rising", str(aud), "--file", str(ms), "--transcripts", str(tr))
check("the name says 'Chapter 1: Dawn', and the reader says 'Chapter 2: Noon'" in o, "chapters: what the reader says", o)
run("freeze", "Dawn Rising", "--file", str(ms), "--milestone", "first edition")
v2 = tmp / "dawn-v2.md"
v2.write_text(ms.read_text(encoding="utf-8").replace("heavy on the road", "heavy upon the road").replace("# Chapter 3: Dusk", "# Chapter 3: Evening")
              .replace("He counted them twice. Then he sat and waited for his father. The dog slept.\n\n", "")
              + "\nHe counted them twice. Then he sat and waited for his father. The dog slept.\n\n# Chapter 4: Night\n\n"
              "That night the letter was read aloud for the first time, and nobody slept.\n")
rc, o, e = run("editions", "Dawn Rising", "--from", "first edition", "--to", str(v2), "--write")
check(rc == 0 and "1 corrected, 0 rewritten, 1 new, 1 moved, 0 taken out" in o and "[-on-]{+upon+}" in o
      and "New chapters: Chapter 4: Night" in o and "Chapter 3: Dusk is now Chapter 3: Evening" in o
      and "moved here from Chapter 1: Dawn" in o, "editions: corrected, moved, new, and renamed, told apart", o + e)
guide = next((kit / "author/editions").glob("*.md")).read_text(encoding="utf-8").split("\n---\n")[0]
check("New chapter: Chapter 4: Night" in guide and "material from Chapter 1: Dawn is now in Chapter 3: Evening" in guide
      and "1 small ones" in guide and "nobody slept" not in guide, "the reader's guide: no passage in it", guide)
for a in (["spelling", "judgement=judgment"], ["capital", "Promised Land"], ["numerals", "words-under-100"],
          ["scripture", "full"], ["range", "en"]):
    rc, o, e = run("style", "Valley", "set", *a)
    check(rc == 0, "style set " + a[0], o + e)
sty = tmp / "style.md"
sty.write_text("""# Chapter 1

Judgement came to the promised land after 40 years, at 7 a.m., as Gen. 12:1-3 and page 12 say. \u201cThe judgement of 12
men,\u201d he said, "in the promised land." The Promised Land had 144 springs.
""", encoding="utf-8")
rc, o, e = run("style", "Valley", "check", str(sty))
check(rc == 1 and "4 to look at" in o and "\u201cJudgement\u201d \u2192 \u201cJudgment\u201d" in o
      and "\u201c40\u201d \u2192 \u201cforty\u201d" in o and "\u201cGenesis 12:1\u20133\u201d" in o
      and "\u201cpromised land\u201d \u2192 \u201cPromised Land\u201d" in o,
      "style check: spelling, capitals, numerals, scripture; nothing inside quotation marks", o + e)
rc, o, e = run("style", "Valley", "set", "numerals", "sometimes")
check(rc == 1 and "numerals words-under-100" in e, "a rule it doesn't know is refused", e)
rc, o, e = run("style", "Valley")
check("Spelling: judgment, not judgement" in o and "Capitals: Promised Land" in o, "the sheet, shown", o)

shutil.rmtree(tmp)
print(f"\n{'FAILED' if fails else 'passed'}: kit-author, {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
