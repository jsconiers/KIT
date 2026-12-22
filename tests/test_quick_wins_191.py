#!/usr/bin/env python3
"""The fifty small ones of 1.9.1, the public half: a lighter day, meetings worth their hour, the offline folder, introductions, thank-yous,
handoffs with a finish line, lent and borrowed, meals, the household, the lost-computer card, everything around a book, money looked
at before and after, dead links, handouts, one decision at three lengths, the architecture helpers, on-call gaps, lab machines, a model
that changed, and a slow morning. Synthetic people, places, and figures; its own Kit and home; no network.

Run: python3 tests/test_quick_wins_191.py
"""
import http.server
import importlib.util
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile

SHARED = pathlib.Path(__file__).resolve().parent.parent / "shared"
sys.path.insert(0, str(SHARED))
fails, total = [], 0


def check(cond, what, extra=""):
    global total
    total += 1
    if not cond:
        fails.append(what)
        print("FAIL " + what + "\n     " + str(extra)[:1600].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
kit, lib = tmp / "kit", tmp / "lib"
for d in (kit / ".install", kit / "briefs", kit / "journal", kit / "meetings", kit / "care", kit / "memory/context", lib / "decisions", lib / "artifacts/atlas"):
    d.mkdir(parents=True)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "BIG_", "MONEY_", "REST_"))}
ENV.update(HOME=str(tmp), USERPROFILE=str(tmp), KIT_DIR=str(kit), KIT_TODAY="2026-12-22", KIT_NOW="2026-12-22 14:00", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", TZ="UTC", UNDO="off")


def run(cmd, *args, **env):
    r = subprocess.run([sys.executable, str(SHARED / "bin" / cmd), *map(str, args)], capture_output=True, encoding="utf-8", errors="replace", timeout=120, env=dict(ENV, **env), cwd=str(tmp))
    return r.returncode, r.stdout + r.stderr


def put(rel, text, base=None):
    p = (base or kit) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return p


def private(p):
    return os.name == "nt" or not p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO)


put("memory/context/library.md", f"- **Library root:** `{lib}`\n")
put("QUEUE.md", "# Queue\n\n## Sam\n\n- [ ] **Call the dentist** due 22-Dec-2026\n- [ ] **Rewrite the garden plan** ~3h due 22-Dec-2026\n- [ ] **File the form** (firm) due 22-Dec-2026\n")
cal = put("cal.json", [
    {"title": "Team sync", "start": "2026-12-22T09:00", "end": "2026-12-22T10:00", "attendees": 5, "recurring": True, "location": "https://meet.example.com/abc 555-123-4567"},
    {"title": "Focus", "start": "2026-12-22T10:30", "end": "2026-12-22T11:30"},
    {"title": "Choir practice", "start": "2026-12-23T18:30", "end": "2026-12-23T20:00", "attendees": 3},
    {"title": "Trip", "start": "2026-12-20", "end": "2026-12-22", "all_day": True}], tmp)

# ---- your day
rc, o = run("kit-meetload", "lighter", "--json", cal)
keep, rest = o.split("Could move or go")
check(rc == 0 and "Team sync" in keep and "File the form" in keep and "Focus" in rest and "Call the dentist" in rest.split("Leave for another day")[0] and "todo due 2 DATE" in rest,
      "a lighter day: what stays, what can move, the simple work, and what to leave", o)
check("Rewrite" in (kit / "QUEUE.md").read_text() and "nothing" in o.lower(), "and it moves nothing")
rc, o = run("kit-meetload", "worth", "ask", "--json", cal)
check("1. 09:00 Team sync" in o and "Focus" not in o, "asks only about a recurring one that's over", o)
run("kit-meetload", "worth", "1", "no")
run("kit-meetload", "worth", "Team Sync", "no", "--on", "15-Dec-2026")
rc, o = run("kit-meetload", "worth")
check("too few answers to say" in o, "two answers aren't a pattern", o)
run("kit-meetload", "worth", "Team Sync", "some", "--on", "8-Dec-2026")
rc, o = run("kit-meetload", "worth")
check("isn't earning its time (0 yes, 1 partly, 2 no" in o, "three are", o)
rc, o = run("kit-meetload", "worth", "Team Sync", "yes", "--on", "25-Dec-2026")
check(rc == 0 and "25-Dec-2025" in o or rc == 1, "a day that hasn't come isn't rated", o)

a = put("notes.md", "See https://example.com/plan for it.\n", tmp)
care_note = put("care/ruth.md", "x")
rc, o = run("kit-offline", "make", "today", "--file", a, "--file", care_note, "--json", cal)
page = (kit / "offline/2026-12-22/day.html").read_text(encoding="utf-8")
check(rc == 0 and "2 appointments" in o and "2 links would still need" in o and "Left out ruth.md" in o, "the offline folder, and what's left out of it", o)
check("555-123-4567" in page and "Needs a connection" in page and "Trip" not in page and not re.search(r"(?:src|href)=.https?:", page), "its page loads nothing, and a trip that ended yesterday isn't on it")
check((kit / "offline/.gitignore").read_text() == "*\n" and private(kit / "offline/2026-12-22/day.html"), "and it's kept out of history, for you alone")
check((kit / "offline/2026-12-22/files/notes.md").exists() and not list((kit / "offline").rglob("ruth*")), "the file is there, and the care note isn't")

# ---- people
rc, o = run("kit-touch", "intro", "Ana Ruiz", "Elder Sam Poe", "--why", "They both run food pantries")
asked = "".join(p.read_text() for p in (kit / "briefs/drafts").glob("intro-1-ask-*"))
check(rc == 0 and "Would you be open" in asked and "Hi Ana" in asked and "Hi Elder Poe" in asked, "each is asked first", o + asked)
run("kit-touch", "intro", "1", "yes", "ana")
check(not list((kit / "briefs/drafts").glob("*introduction*")), "one yes isn't both")
rc, o = run("kit-touch", "intro", "1", "yes", "sam")
check(len(list((kit / "briefs/drafts").glob("*introduction*"))) == 1, "then the introduction is drafted", o)
run("kit-touch", "intro", "Lee", "Kim", "--why", "chess")
rc, o = run("kit-touch", "intro", "2", "no", "lee")
check("needn't hear why" in o and "Lee" not in run("kit-touch", "intro")[1], "and a no ends it", o)
put("meetings/2026-12-20.md", "Thanks to Ana for the soup.\nSam Poe covered the front desk.\nThanks to the team for it.\nWe helped.\n")
rc, o = run("kit-touch", "thanks", "scan")
rc, o = run("kit-touch", "thanks")
check("1. Ana: the soup" in o and "You covered the front desk" in o and "team" not in o, "who to thank, from the notes, and only people", o)
check("0 new names" in run("kit-touch", "thanks", "scan")[1], "nobody twice")
run("kit-handoffs", "add", "Set up chairs", "--to", "Grace", "--by", "2027-01-10", "--church", "--done-when", "80 chairs out by 9")
rc, o = run("kit-handoffs", "C1", "brief")
check(rc == 0 and "80 chairs out by 9" in o and "Still to say: --may" in o, "a handoff says what done is, and what's missing", o)
run("kit-lent", "out", "the drill", "--to", "Sam Poe", "--back", "1-Jan")
run("kit-lent", "in", "a ladder", "--from", "Ana", "--back", "tomorrow")
rc, o = run("kit-lent", "brief")
check("a ladder" in o and "drill" not in o and "(personal)" in o, "the brief says what's due back, and only that", o)
rc, o = run("kit-lent", "remind", KIT_TODAY="2027-01-05")
check("lent-1" in o and "your ladder" in (kit / "briefs/drafts/lent-2-ana.md").read_text(), "a reminder for each side", o)
check("Nothing to ask" in run("kit-lent", "remind", KIT_TODAY="2027-01-06")[1], "and not again the next day")

# ---- the house
run("kit-meals", "add", "Chili", "--needs", "2 cans black beans; 1 lb beef; onion", "--minutes", "50", "--ahead")
run("kit-meals", "add", "Tacos", "--needs", "1 1/2 lb beef; 1 can black beans; tortillas @bakery", "--minutes", "20")
rc, o = run("kit-meals", "plan", "--days", "3", "--json", cal)
check("Tue 22-Dec: Chili" in o and "Wed 23-Dec: Tacos (quick: Choir practice" in o and "leftovers" in o, "meals against the evenings out", o)
rc, o = run("kit-meals", "plan", "--days", "3", "--from", "24-Dec", "--json", cal, REST_DAY="friday")
check("Thu 24-Dec: Chili (made ahead" in o and "Fri 25-Dec: leftovers" in o and "Sat 26-Dec: Tacos" in o, "the rest day and its evening get what's made ahead", o)
rc, o = run("kit-meals", "list", "--write")
check("beef, 2.5 lb" in o and "black beans, 3 cans" in o and o.index("Bakery") < o.index("Canned"), "one list by aisle, added up", o)
rc, o = run("kit-household", "sitter", "alarm", "the code is 4455")
check(rc == 1 and "4455" not in o and not (kit / "household/house.json").exists(), "a code is refused, and never repeated", o)
run("kit-household", "sitter", "trash", "Out on Monday night")
run("kit-household", "shutoff", "water", "Behind the panel", "--how", "Turn it clockwise", "--photo", a)
run("kit-household", "shutoff", "checked", "water", "--on", "2025-01-01")
check("over a year ago" in run("kit-household", "shutoffs")[1], "a shutoff not tried for a year")
rc, o = run("kit-household", "sitter", "print", "--from", "24-Dec", "--to", "4-Jan")
page = (kit / "household/sitter.html").read_text(encoding="utf-8")
check("Monday 28-Dec-2026" in page and "Monday 04-Jan-2027" in page and "Behind the panel" in page and "Nobody is listed" in o, "the sitter's page has the trash days that fall then", o)
run("kit-household", "part", "Furnace", "filter", "--model", "16x25x1", "--have", "1")
run("kit-household", "part", "used", "furnace")
check("Furnace: filter, 16x25x1, none" in run("kit-household", "parts", "--buy")[1], "what's run out")
run("kit-household", "own", "=Desk", "--room", "Office", "--value", "450", "--receipt", a)
run("kit-household", "inventory", "--csv")
check("Office,'=Desk" in (kit / "household/inventory.csv").read_text() and private(kit / "household/house.json") and (kit / "household/.gitignore").exists(), "the inventory, never a formula, for you alone")
rc, o = run("kit-household", "own", "remove", "1")
check(not list((kit / "household/files").glob("receipt*")), "its receipt goes with it", o)
rc, o = run("kit-backup", "card", "--passphrase-kept", "the password is hunter22")
check(rc == 1 and "hunter22" not in o, "the card refuses a password", o)
put(".mcp.json", {"mcpServers": {"notes": {"env": {"NOTES_KEY": "zzz-secret-value"}}}})
rc, o = run("kit-backup", "card", "--passphrase-kept", "the safe", BACKUP_OFFSITE_DIR=str(tmp / "Cloud"), BACKUP_ENCRYPT="on")
page = (kit / "briefs/if-this-computer-is-lost.html").read_text(encoding="utf-8")
check(rc == 0 and "the safe" in page and "Cloud" in page and "notes" in page and "zzz-secret" not in page, "where things are, by name only", o)

# ---- around a book
fill = ["River stone market bread lamp morning field.", "The road to the harbor was quiet all winter.", "Garden and window and table and letter.", "A lamp burned over the stone stairs."]
story = "A fisherman named Tobiah lost his anchor in the storm off Kessim, tied his boat to a church bell, and heard it ringing under the water all night."
parts = []
for c in range(1, 9):
    parts += [f"# Chapter {c}", "In the morning old Marek refused the coin that Jorun offered. " + " ".join(fill * 5)]
    parts += [story] if c == 3 else ["Then came Azubah with a lantern, and Marek asked Azubah why grace is never enough for the proud. Would you have stayed?"] if c == 5 else []
    parts += ["***", " ".join(fill * 5)]
ms = put("ms.md", "\n\n".join(parts), tmp)
ms2 = put("ms2.md", ms.read_text().replace("why grace is never enough for the proud", "why the proud never rest").replace("old Marek", "Old man Marek") + "\n\n# Also in Harbor\n\n1. The Lamp\n\n2. The Bell\n", tmp)
sermon = put("sermon.md", "# Bells\n\nLet me tell you about Tobiah the fisherman. A storm took his anchor off Kessim, so he tied the boat to a sunken church bell, and all night he heard the ringing under the water. "
             "We are all tied to something. What are you tied to this morning, and will it hold when the water rises?\n", tmp)
for t, d in (("The Bell", "2027-03-01"), ("The Lamp", "2026-03-01"), ("The Gate", "2027-09-01")):
    run("kit-author", "book", "add", t, "--series", "Harbor", "--launch", d)
run("kit-author", "names", "say", "Azubah", "uh-ZOO-buh")
rc, o = run("kit-author", "names", "The Bell", "--chapter", "5", "--file", ms)
check(rc == 0 and "1 new name to practice, 2 you've read before" in o and "Azubah: uh-ZOO-buh" in o and "with a lantern" in o, "only the names that are new", o)
run("kit-author", "promises", "The Bell", "add", "Why grace is never enough", "--quote", "grace is never enough", "--file", ms)
run("kit-author", "promises", "The Bell", "add", "A bell that rings all night", "--quote", "ringing under the water", "--file", ms)
check("2 of 2 kept" in run("kit-author", "promises", "The Bell", "check", "--file", ms)[1], "promises kept")
rc, o = run("kit-author", "promises", "The Bell", "check", "--file", ms2)
check(rc == 1 and "CHANGED in Chapter 5" in o and "still there, in Chapter 3" in o, "and one whose part changed", o)
check(run("kit-author", "promises", "The Bell", "add", "x", "--quote", "not in the book at all", "--file", ms)[0] == 1, "a claim can't rest on words that aren't there")
rc, o = run("kit-author", "stories", ms, sermon)
ident = re.search(r"- (\w{6}):", o)
check(rc == 0 and ident and "ms.md (Chapter 3) and sermon.md (Bells)" in o and "1 story" in o, "one story, told in two places", o)
run("kit-author", "stories", "fine", ident.group(1) if ident else "x", "it's the book's own talk")
check("0 stories" in run("kit-author", "stories", ms, sermon)[1], "and on purpose, it isn't said again")
rc, o = run("kit-author", "group", "The Bell", "--weeks", "4", "--file", ms, "--start", "2027-01-06")
check(rc == 0 and o.count("**Week") == 5 and "catch up" in o and "stop after" not in o and "Chapter 7 to Chapter 8" in o and "Wed 03-Feb-2027" in o, "four even readings that end with a chapter, and a week to catch up", o)
run("kit-author", "declined", "The Bell", "add", "old Marek", "Old man Marek", "--why", "his age comes later")
rc, o = run("kit-author", "declined", "The Bell", "check", ms2)
check(rc == 1 and "made in this copy" in o and "his age comes later" in o, "an edit you turned down, made anyway", o)
check(run("kit-author", "declined", "The Bell", "check", ms)[0] == 0 and run("kit-author", "declined", "The Bell", "check", put("sug.txt", "p. 3: old Marek => Old man Marek\n", tmp))[0] == 1,
      "or suggested again")
rc, o = run("kit-author", "also", "Harbor", "check", ms2)
check(rc == 1 and "missing: The Gate" in o, "an old series page", o)
desc = put("desc.html", "<p>A quiet harbor town learns to forgive.</p><p>When the lamp goes out, Marek stays.</p>", tmp)
store = put("store.html", "<title>The Bell</title><script>Marek stays</script><h1>The Bell: A Novel</h1><p>A quiet harbor town learns to forgive.</p><p>When the lamp goes out, Marek leaves.</p>", tmp)
run("kit-author", "listing", "The Bell", "--subtitle", "A Novel", "--description", desc)
rc, o = run("kit-author", "listing", "The Bell", "check", store)
check(rc == 1 and "Marek stays" in o and "learns to forgive" not in o and "subtitle" not in o.split("Keywords")[0].split("\n")[0], "the one line on the store page that isn't yours", o)
rc, o = run("kit-author", "listing", "The Bell", "--keywords", "; ".join("k" * 51 if i == 0 else f"word {i}" for i in range(8)))
check(rc == 1 and "8 keywords" in o and "51 characters" in o, "the limits", o)
rc, o = run("kit-author", "discuss", "The Bell", "--file", ms)
g = (kit / "author/guides/the-bell-discussion.md").read_text(encoding="utf-8")
check(rc == 0 and g.count("## Chapter") == 8 and "Would you have stayed?" in g, "questions for every chapter", o)
rc, o = run("kit-author", "discuss", "The Bell", "--file", ms, "--ask-claude")
check(rc == 0 and "add --yes" in o, "nothing goes to a model without a yes", o)
run("kit-author", "press", "bio", "--short", "Short one.", "--long", "The long one.")
rc, o = run("kit-author", "press", "The Bell", "--order", "Shop=https://example.com/bell")
page = (kit / "author/press/the-bell.html").read_text(encoding="utf-8")
check(rc == 1 and "Still missing: the cover" in o and "Short one." in page and "learns to forgive" in page and "example.com/bell" in page, "a press page, and what's still missing", o)

# ---- money
rc, o = run("kit-cooloff", "buy", "A lathe", "--cost", "900", "--why", "Turning legs", "--also", "90 shipping; 40 a year insurance for 3 years")
check("$1,110 in all" in o and "29-Dec-2026" in o, "the full cost, and a week to wait", o)
check(run("kit-cooloff", "buys", "brief")[1] == "" and "A lathe" in run("kit-cooloff", "buys", "brief", KIT_TODAY="2026-12-29")[1] and run("kit-cooloff", "buys", "brief", KIT_TODAY="2026-12-30")[1] == "",
      "asked once, when the wait is over")
check("doesn't wait" in run("kit-cooloff", "buy", "A mug", "--cost", "12", "--why", "x")[1] and "let go" in run("kit-cooloff", "buy", "1", "no")[1], "a small one doesn't wait")
for args in (("Car insurance", "--date", "2027-01-15", "--every", "6m", "--cost", "700"), ("Property tax", "--date", "2027-10-15", "--every", "1y", "--cost", "2400"), ("Domain", "--date", "2027-03-01", "--every", "1y")):
    run("kit-expiry", "add", *args)
rc, o = run("kit-expiry", "year")
check(rc == 0 and "The year: $3,800" in o and len(re.findall("HEAVY", o)) == 3 and "15-Jul Car insurance" in o and "1 date with no amount" in o, "a year of money dates", o)
for d in ("01", "02", "03", "04", "07"):
    put(f"journal/2026-12-{d}.md", "# Day\n\nConditions: short gamma trend\n\n| Closed (ET) | Contract | P&L |\n|---|---|---|\n| 10:05 | SPX 6000C | +$100.00 |\n| 10:45 | SPX 6000P | -$40.00 |\n")
put("journal/2026-12-09.md", "# Day\nConditions: short gamma trend\n\nMade no SPX trades.\n")
run("kit-tradeinsights", "satout", "add", "10-Dec-2026", "--why", "CPI", "--would", "breakout -80", "--would", "fade +20")
rc, o = run("kit-tradeinsights", "satout")
check("on 5 days like it you averaged +60" in o and "staying out saved 60" in o and "too few" in o, "sat out: what you looked up, apart from an estimate", o)
run("kit-tradeinsights", "exits", "add", "2-Dec-2026", "10:45", "--rule", "-25")
rc, o = run("kit-tradeinsights", "exits")
check("1 of 10 trades" in o and "would have made 15 more" in o and "too few to judge" in o, "your exit against the rule's", o)
check(run("kit-tradeinsights", "exits", "add", "2-Dec-2026", "11:45", "--rule", "5")[0] == 1, "only for a trade that's in the journal")

# ---- documents
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'


def zipped(name, files):
    with zipfile.ZipFile(tmp / name, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return tmp / name


def rel(*targets):
    return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        f'<Relationship Id="r{i}" Type="http://x/hyperlink" Target="{t}" TargetMode="External"/>' for i, t in enumerate(targets)) + "</Relationships>"


class H(http.server.BaseHTTPRequestHandler):
    asked = []

    def do_HEAD(self):
        H.asked.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
(tmp / "gds-v2.docx").write_text("")
(tmp / "gds-v10.docx").write_text("")
doc = zipped("d.docx", {"word/document.xml": f'<w:document {W}><w:body><w:bookmarkStart w:id="1" w:name="ok"/><w:p><w:hyperlink w:anchor="ok"/><w:hyperlink w:anchor="gone"/></w:p></w:body></w:document>',
                        "word/_rels/document.xml.rels": rel("gds-v2.docx", f"http://127.0.0.1:{srv.server_port}/in", "lost%20file.xlsx")})
rc, o = run("kit-links", "check", doc)
check(rc == 1 and "(#gone)" in o and "lost file.xlsx: the file isn't there" in o and "gds-v10.docx is beside it" in o and "1 web link not opened" in o and "#ok" not in o, "dead links, and one to an old version", o)
rc, o = run("kit-links", "check", doc, "--net", NO_PROXY="*")
check("private network" in o and not H.asked, "an address on a private network is never asked", o)
srv.shutdown()
spec = importlib.util.spec_from_file_location("kit_docextras", SHARED / "kit_docextras.py")
kx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kx)


def slide(title, points, more=""):
    return (f'<p:sld {P} {more}><p:cSld><p:spTree><p:sp><p:nvSpPr><p:cNvPr id="1" name="t"/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="b"/><p:nvPr/></p:nvSpPr><p:txBody>' + "".join(f"<a:p><a:r><a:t>{x}</a:t></a:r></a:p>" for x in points) + "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>")


deck = zipped("deck.pptx", {"ppt/slides/slide1.xml": slide("Moving to Atlas", ["December"]), "ppt/slides/slide2.xml": slide("Why now", ["Support ends in March"]),
                            "ppt/slides/slide3.xml": slide("Margins", ["Forty two percent"], 'show="0"'), "ppt/slides/slide4.xml": slide("What it costs", ["$40k"])})
rc, o = run("kit-onepager", "handout", deck, "--write")
check(rc == 0 and "Support ends in March" in o and "Forty two" not in o + (tmp / "deck-handout.html").read_text(encoding="utf-8") and "1 hidden slide left out" in o, "a handout with nothing from a hidden slide", o)
adr = put("decisions/ADR-0012-queue.md", "# ADR-0012: A queue between orders and billing\n\n- Status: Accepted\n\n## Context\n\nBilling falls over when orders spike.\n\n## Decision\n\nWe put a managed queue between them.\n\n"
          "## Consequences\n\n- Invoices may lag by a minute\n", lib)
rc, o = run("kit-onepager", "lengths", adr)
check(rc == 0 and "Thirty seconds" in o and o.count("We put a managed queue between them.") == 2 and "doesn't state the options considered" in o, "one decision at three lengths, and what it doesn't state", o)
run("kit-glossary", "retired", "add", "Orion", "Atlas", "--kind", "system")
run("kit-glossary", "retired", "add", "CAT", "Tomcat")
n = put("n.md", "# X\n\n## Scope\n\nOrion holds orders. Atlas (formerly Orion) is new. The cat sat. CAT runs.\n", tmp)
rc, o = run("kit-glossary", "retired", n)
check(rc == 1 and "Orion is now Atlas: 1 time" in o and "CAT is now Tomcat: 1 time" in o, "old names, but not one that's explained, nor the animal", o)
gds = put("gds.md", "# Atlas General Design Specification\n\n## Problem statement\n\nOrders are lost when billing is down.\n\n## Solution overview\n\nA queue holds orders until billing is back.\n", tmp)
check(run("kit-patterns", "lesson", gds)[0] == 1, "a lesson comes from a signed-off design")
rc, o = run("kit-patterns", "lesson", gds, "--force", "--change", "Load test sooner")
check(rc == 0 and "NOT recorded as signed off" in o and "Orders are lost" in o and "Load test sooner" in o and "17:00  Questions" in o, "or says it isn't one", o)

# ---- architecture
run("kit-revisit", "dissent", "ADR-0012", "It will cost more than scaling billing", "--predicts", "queue cost per month > 900", "--from", "the DBA team")
check("not so far" in run("kit-revisit", "dissent")[1] and "dissent" not in run("kit-revisit", "brief")[1].lower(), "a dissent is kept, and quiet")
run("kit-revisit", "measure", "queue cost per month", "1200")
rc, o = run("kit-revisit", "brief")
check("A dissent said this would happen (the DBA team)" in o, "until it comes true", o)
run("kit-wsjf", "waiting", "add", "Pick the vendor", "--low", "2000", "--high", "8000", "--effort", "3d", "--sure", "high", "--since", "1-Dec-2026")
run("kit-wsjf", "waiting", "add", "Name the owner", "--low", "500", "--high", "900", "--effort", "3d")
rc, o = run("kit-wsjf", "waiting")
check(o.index("Pick the vendor") < o.index("Name the owner") and "waiting 3.0 weeks, so $6,000 to $24,000 so far" in o and "no basis given" in o, "what waiting costs", o)
rev = put("rev.md", "| Review | Document | Audience | Due date |\n|---|---|---|---|\n| SOC 2 | Access policy v3 | auditor | 2027-01-10 |\n| ISO | Current access policy v3 | auditor | 2027-01-20 |\n"
          "| Board | Network diagram | board | 2027-02-01 |\n| PCI | Network diagrams | QSA | 2027-02-03 |\n| Lab | Backup report | auditor | 2027-02-03 |\n", tmp)
put("memory/context/compliance.md", f"- **PBC tracker:** `{lib / 'pbc.md'}`\n")
rc, o = run("kit-pbc", "same", "--also", rev)
check("ready by 10-Jan-2027" in o and "different readers" in o and "one copy will do for 1" in o and "Backup report" not in o, "one copy, only when the readers and dates agree", o)
app = "## Appendix A\n\n" + "The shared appendix says the same thing here. " * 30 + "\n"
p1, p2 = put("p1.md", "# One\n\n## Body\n\n" + "Alpha beta gamma delta words. " * 1000 + "\n\n" + app, tmp), put("p2.md", "# Two\n\n## Body\n\n" + "Other words entirely here now. " * 200 + "\n\n" + app, tmp)
rc, o = run("kit-readtime", "agenda", p1, p2, "--meeting", "5-Jan-2027")
check(rc == 0 and "counted once" in o and 'Shared: "Appendix A" is in p1.md and p2.md' in o and "Send early by Mon 04-Jan-2027" in o and o.rstrip().endswith("p1.md"), "a pack's reading time, the appendix once", o)
run("kit-wins", "reuse", "add", "Queue pattern", "--in", "Atlas", "--hours", "40")
rc, o = run("kit-wins", "reuse")
check("40 hours" in o and "don't say what the hours rest on" in o and run("kit-wins", "reuse", "add", "queue pattern", "--in", "atlas", "--hours", "1")[0] == 1, "reuse is counted once, and asks for its basis", o)
zones = importlib.util.find_spec("zoneinfo") is not None
try:
    import zoneinfo
    zoneinfo.ZoneInfo("America/New_York")
except Exception:  # noqa: BLE001 - no zone names on this computer: offsets
    zones = False
ny, ldn = ("America/New_York", "Europe/London") if zones else ("UTC-5", "UTC")
run("kit-oncall", "service", "Payments", "--hours", "Mon-Fri 07:00-19:00", "--zone", ny)
check(run("kit-oncall", "gaps", "--weeks", "1")[0] == 1, "nobody on call at all")
run("kit-oncall", "cover", "London ops", "--for", "pay", "--hours", "Mon-Fri 09:00-17:00", "--zone", ldn, "--holidays", "2026-12-28")
run("kit-oncall", "cover", "NYC ops", "--for", "pay", "--hours", "Mon-Fri 12:00-19:00", "--zone", ny)
run("kit-oncall", "holiday", "2026-12-25", "a holiday")
rc, o = run("kit-oncall", "gaps", "--weeks", "1")
check(rc == 1 and "5 of its 48 open hours" in o and "Mon 28-Dec-2026 07:00 to 12:00  (London ops is off)" in o, "the hours nobody covers, holidays counted", o)
if zones:
    # 14 to 28 March 2027: New York's clocks have changed and London's haven't, so London stops an hour later there
    rc, o = run("kit-oncall", "gaps", "--from", "15-Mar-2027", "--weeks", "1")
    check(rc == 0 and "all 60 open hours are covered" in o, "the weeks when only one place has changed its clocks", o)
    run("kit-oncall", "cover", "NYC ops", "--for", "pay", "--hours", "Mon-Fri 13:00-19:00", "--zone", ny)
    a1, a2 = run("kit-oncall", "gaps", "--from", "8-Mar-2027", "--weeks", "1", "--json")[1], run("kit-oncall", "gaps", "--from", "15-Mar-2027", "--weeks", "1", "--json")[1]
    check(json.loads(a1)[0]["uncovered_hours"] == 5 and json.loads(a2)[0]["uncovered_hours"] == 0, "an hour a day that's covered in one week and not the other", a1 + a2)
run("kit-oncall", "service", "Night batch", "--hours", "Fri 22:00-06:00", "--zone", "UTC")
rc, o = run("kit-oncall", "gaps", "Night", "--from", "2027-01-04", "--weeks", "1")
check("8 of its 8 open hours" in o and "Fri 08-Jan-2027 22:00 to Sat 06:00" in o, "a shift past midnight", o)
check(run("kit-oncall", "cover", "ana@example.com", "--for", "Night", "--hours", "always", "--zone", "UTC")[0] == 1, "a team, never an address")

# ---- Kit itself
run("kit-homelab", "add", "Forge")
run("kit-homelab", "add", "Anvil")
run("kit-homelab", "speed", "Forge", "small-32b", "42")
run("kit-homelab", "speed", "Anvil", "small-32b", "60")
rc, o = run("kit-homelab", "best", "chat")
check("small-32b, chat: Anvil, 60 tokens" in o and "Forge: 42, 30% slower" in o, "the machine for the job", o)
steps = [("05:30:05", "outlook", "timeout", "over 120 s"), ("05:30:20", "health", "ok", ""), ("05:31:00", "renewals", "ok", ""), ("05:44:00", "model", "ok", ""), ("05:44:20", "delivery", "delivered", "")]
put(".install/logs/steps/2026-12-21-morning.jsonl", "".join(json.dumps({"ts": f"2026-12-21T{t}", "mode": "morning", "step": s, "status": st, "detail": d}) + "\n" for t, s, st, d in steps))
put(".install/logs/2026-12-21.log", "== Mon Dec 21 05:32:30 EST 2026 start morning \n")
rc, o = run("kit-replay", "slow", "21-Dec-2026", "--by", "05:40")
check(rc == 0 and "What held it up: the model run" in o and "2 min  your brief hooks" in o and "start it 4 min earlier" in o and "ready at 05:32" in o, "what held up a slow morning", o)
check("stamp" in open(SHARED / "kit_upkeepkit.py", encoding="utf-8").read(), "its own reader of the log's times")
sys.path.insert(0, str(SHARED))
import kit_upkeepkit as uk  # noqa: E402
check([uk.stamp(x) and uk.stamp(x).strftime("%H:%M") for x in ("Mon Dec 21 05:32:30 EST 2026", "12/21/2026 05:32:30", "Mon Dec 21 05:32:30 2026", "12/21/2026 5:32:30 PM", "nonsense")] == ["05:32", "05:32", "05:32", "17:32", None],
      "times as either computer's log writes them")
shutil.copy(SHARED.parent / "kit/models.json" if (SHARED.parent / "kit/models.json").exists() else SHARED.parent / "models.json", kit / "models.json") if (SHARED.parent / "kit/models.json").exists() else None
if (kit / "models.json").exists():
    rc, o = run("kit-evals", "changed")
    check(rc == 0 and "Noted the" in o and run("kit-evals", "changed", "brief")[1] == "", "the first look only takes note", o)
    f = kit / ".install/state/eval-models.json"
    d = json.loads(f.read_text())
    k = sorted(d["models"])[0]
    d["models"][k] = "older-model"
    f.write_text(json.dumps(d))
    rc, o = run("kit-evals", "changed", "brief")
    check(f"{k}: older-model is now" in o, "then it says when one moved", o)
    rc, o = run("kit-evals", "changed", "--agents", "none-such")
    check(rc == 2 and "older-model is now" in o and json.loads(f.read_text())["models"][k] == "older-model", "and doesn't settle it by looking", o)
    run("kit-evals", "changed", "seen")
    check(run("kit-evals", "changed", "brief")[1] == "", "until you accept it")

shutil.rmtree(tmp, ignore_errors=True)
print(f"quick wins (1.9.1) tests: {total - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
