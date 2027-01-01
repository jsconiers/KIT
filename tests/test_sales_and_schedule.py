#!/usr/bin/env python3
"""Tests for the 1.8.48 ideas: an author's own copies, prices, signing table, and orders; a pair of holds; what's saved for a
conversation; the decisions-only brief; one agenda at two lengths; a document's tables added up; settings profiles; what's
new beside its setting; the schedule and its times; what waits on battery; the storage forecast; the page check; and what
a command needs. Made-up names and figures; nothing is sent, bought, or scheduled for real.

  python3 tests/test_sales_and_schedule.py
"""
import datetime as dt
import json
import os
import pathlib
import plistlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-sales-"))
KIT, HOME = TMP / "kit", TMP / "home"
MORNING = KIT / ".install/shared/morning"
MORNING.mkdir(parents=True)
(KIT / ".install/logs").mkdir()
(KIT / ".install/shared/schema").mkdir()
HOME.mkdir()
shutil.copy(str(REPO / "shared/schema/config.schema.json"), str(KIT / ".install/shared/schema/config.schema.json"))
shutil.copy(str(REPO / "shared/morning/config.example"), str(MORNING / "config.example"))
CONFIG = MORNING / "config"
CONFIG.write_text((REPO / "shared/morning/config.example").read_text(encoding="utf-8").replace('OWNER_NAME=""', 'OWNER_NAME="Sam"'),
                  encoding="utf-8")
os.environ.update(KIT_DIR=str(KIT), HOME=str(HOME), KIT_TODAY="2026-12-21", KIT_NOW="2026-12-21T10:00:00", TZ="America/New_York")
sys.path.insert(0, str(REPO / "shared"))
import kit_a11y  # noqa: E402
import kit_agenda  # noqa: E402
import kit_bookstock as bs  # noqa: E402
import kit_needs  # noqa: E402
import kit_power  # noqa: E402
import kit_schedule  # noqa: E402
import kit_settings as ks  # noqa: E402
import kit_settings_guide as kg  # noqa: E402
import kit_tables as kt  # noqa: E402
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, **env):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8", **env), timeout=90)
    return r.returncode, r.stdout, r.stderr


def put(name, text):
    f = TMP / name
    f.write_text(text, encoding="utf-8")
    return f


A = "kit-author"
# ---- prices, against KDP's own worked examples
r = bs.paperback(bs.RATES, "paperback", "black", 300, False, 9.98)
ok((r["cost"], r["royalty"]) == (4.60, 0.39), "300 pages at $9.98: 50%, $0.39 (KDP's example)", r)
ok(bs.paperback(bs.RATES, "paperback", "black", 300, False, 9.99)["royalty"] == 1.39, "at $9.99: 60%, $1.39 (KDP's example)")
ok(bs.paperback(bs.RATES, "paperback", "black", 333, False, 15)["royalty"] == 4.00, "333 pages at $15: $4.00 (KDP's example)")
ok(bs.large_trim("6x9") is False and bs.large_trim("6.14x9.21") is True, "a large trim")
ok(bs.printing(bs.RATES, "paperback", "black", 900, False) is None, "a length it doesn't print")
rc, o, e = run(A, "price", "--list", "5", "--pages", "300")
ok(rc == 0 and "below the least you can list it at ($9.20)" in o and "Nothing at KDP changed" in o, "a price under the least", o + e)
rc, o, e = run(A, "price", "--ebook", "12.99")
ok("at 70%" not in o and "at 35%" in o, "an ebook over $9.99 has one plan", o + e)

# ---- copies, the table, and orders
run(A, "book", "add", "Sample Title")
run(A, "copies", "Sample", "ordered", "20", "--cost", "90")
rc, o, e = run(A, "copies", "Sample", "gave", "2")
ok(rc == 0 and "18 left (20 ordered, 2 given); each cost you $4.50" in o, "copies: what's left and what each cost", o + e)
rc, _o, e = run(A, "copies", "Sample", "sold", "50")
ok(rc == 1 and "18 left" in e, "you can't sell what you don't have", e)
rc, o, e = run(A, "table", "Book fair", "--date", "2027-01-10", "--bring", "Sample=25@15")
page = (KIT / "author/sales/table-book-fair.html").read_text(encoding="utf-8")
ok(rc == 0 and "You have 18" in o and "25 copies of Sample Title" in page and "$15" in page and not kit_a11y.check(page), "a signing table, and too few copies", o + e)
rc, o, e = run(A, "table", "Book fair", "--sold", "Sample=6", "--follow-up", "Dana", "--about", "book club")
ok("sold 6 Sample Title, $90.00" in o and "Follow up: Dana: book club" in o and "12 left" in run(A, "copies")[1], "what sold comes off your copies", o + e)
ok(run(A, "table", "Book fair", "--sold", "Sample=6")[0] == 1, "and only once")
run(A, "order", "Sample", "--to", "Pat Roe", "--price", "18", "--shipping", "5", "--address", "1 Main St; Sample Town")
rc, _o, e = run(A, "order", "O1", "shipped")
ok(rc == 1 and "isn't marked paid" in e, "an unpaid order doesn't ship", e)
run(A, "order", "O1", "paid")
run(A, "order", "O1", "slip")
slip = KIT / "author/sales/O1-slip.html"
ok("Pat Roe<br>1 Main St<br>Sample Town" in slip.read_text(encoding="utf-8") and (os.name == "nt" or slip.stat().st_mode & 0o077 == 0),
   "the slip and label, readable only by you")
rc, o, e = run(A, "order", "O1", "shipped")
ok("shipped Mon 21-Dec-2026" in o and "11 left" in run(A, "copies")[1], "shipped: off your copies", o + e)
run(A, "order", "O1", "forget")
kept = (KIT / "author/sales/sales.json").read_text(encoding="utf-8")
ok("Pat" not in kept and "Main St" not in kept and not slip.exists(), "forget takes the name and address off", kept)

# ---- a pair of holds, and the decisions-only brief
H = "kit-holds"
none = put("none.json", "[]")
rc, o, e = run(H, "pair", "Vendor call", "--first", "2027-01-05 10:00", "--fallback", "2027-01-07 14:00", "--let-go", "2026-12-21", "--calendar-json", none)
ok(rc == 0 and "1. Vendor call: Tue 05-Jan 10:00, or Thu 07-Jan 14:00" in o and len(list((KIT / "briefs/holds").glob("*/*.ics"))) == 2, "both drafted", o + e)
rc, o, e = run(H, "pair", "Late", "--first", "2026-12-20 10:00", "--fallback", "2027-01-07 14:00")
ok(rc != 0 and "has passed" in e, "a time that has passed", e)
(KIT / "QUEUE.md").write_text("# Q\n\n## Sam\n- [ ] **Renew the card** : due 18-Dec-2026\n- [ ] **Send the plan** [work]: due 17-Dec-2026\n\n## Done\n",
                              encoding="utf-8")
rc, o, e = run("kit-approvals", "short")
ok("Vendor call: 2027-01-05 10:00 or the fallback, 2027-01-07 14:00?" in o and "1. Send the plan [work]: was due" in o and "2. Renew the card" in o
   and "todo due 1 DATE" in o, "what needs a yes, a no, or a date", o + e)
rc, o, e = run("kit-approvals", "short", "--personal")
ok("Renew the card" in o and "plan" not in o and "Vendor" not in o and "And 2 for work" in o, "for a phone: work is counted, not named", o + e)
rc, o, e = run(H, "settle", "1", "first")
ok("Take off your calendar: the hold on Thu 07-Jan 14:00" in o and "Vendor" not in run("kit-approvals", "short")[1], "settled", o + e)

# ---- saved for a conversation
T = "kit-touch"
run(T, "topic", "Lee Poe", "the reading group", "--alone")
run(T, "topic", "Lee Poe", "a surprise for Pat", "--not-with", "Pat")
run(T, "topic", "Lee Poe", "the garden")
ev = put("ev.json", json.dumps([{"title": "Lunch with Lee and Pat", "start": "2026-12-22T12:00", "end": "2026-12-22T13:00", "attendees": 3},
                                {"title": "Coffee with Lee Poe", "start": "2026-12-23T09:00", "end": "2026-12-23T10:00", "attendees": 2},
                                {"title": "Leeward review", "start": "2026-12-23T11:00", "end": "2026-12-23T12:00"}]))
rc, o, e = run(T, "topics", "--json", ev)
ok("Tue 22-Dec 12:00, with Lee Poe: the garden (2 kept back)" in o and "Wed 23-Dec 09:00, with Lee Poe: the reading group; a surprise for Pat; the garden" in o
   and "11:00" not in o, "only what suits who's there", o + e)
run(T, "topic", "done", "Lee", "3")
ok("the garden" not in run(T, "topics", "--json", none)[1], "talked about: off the list")

# ---- one agenda, two lengths
title, items = kit_agenda.read("# Review\n\n- Welcome ~3m\n- Budget ~12m (Pat)\n- Choose the vendor ~10m [must] (Dana, Lee)\n- Questions\n")
s, m = kit_agenda.fit(items, 15), kit_agenda.fit(items, 30)
ok([x["what"] for x in s["now"]] == ["Welcome", "Choose the vendor"] and s["free"] == ["Pat"] and [x["what"] for x in s["later"]] == ["Budget", "Questions"],
   "15 minutes: the must first, and who isn't needed", s)
ok(sum(x["minutes"] for x in m["now"]) + m["close"] + m["over"] == 30 and "Budget" in [x["what"] for x in m["now"]], "30 minutes add up", m)
ok(kit_agenda.fit(items, 8)["short"] == ["Choose the vendor"], "too short for what it's for: said")
ok(run("kit-meetprep", "--lengths", put("empty.md", "nothing here\n"))[0] == 1, "no items: an error")

# ---- tables
md = put("t.md", "# Costs\n\n| Item | Qty | Price | Total |\n|---|---|---|---|\n| A | 2 | $10 | $20 |\n| B | 3 | $9.99 | $31.97 |\n| Total | | | $51.97 |\n\n"
         "| Team | Q1 | Q2 | Total |\n|---|---|---|---|\n| X | 10 | 12 | 22 |\n| Y | 5 | 7 | 12 |\n| Subtotal | 15 | 19 | 34 |\n| Z | 1 | 1 | 2 |\n| Total | 16 | 20 | 37 |\n\n"
         "| Part | Share |\n|---|---|\n| a | 33.3% |\n| b | 33.3% |\n| c | 33.3% |\n| Total | 100% |\n")
got = [kt.check(t["rows"]) for t in kt.tables(md)]
ok([(x["row"], x["col"], x["is"]) for x in got[0]] == [(3, 4, "$29.97")], "quantity times price", got[0])
ok([(x["row"], x["col"], x["is"]) for x in got[1]] == [(6, 4, "36")], "a grand total over subtotals", got[1])
ok(got[2] == [], "shares that only rounding keeps from 100", got[2])
ok(kt.number("(450)")["v"] == -450 and kt.number("$1.2M")["v"] == 1200000 and kt.number("n/a") is None and kt.number("12-Dec") is None, "what's a number")
rc, o, e = run("kit-tables", put("fine.csv", "Item,Cost\nA,1.50\nB,2.25\nTotal,3.75\n"))
ok(rc == 0 and "everything that can be checked agrees" in o, "a CSV that agrees", o + e)
ok(run("kit-tables", md)[0] == 1 and run("kit-tables", TMP / "gone.docx")[0] == 2, "the exit codes")

# ---- settings profiles
S = "kit-settings"


def value(key):
    return next(x["value"] for x in ks.collect(KIT) if x["name"] == key and x["kind"] == "config")


rc, o, e = run(S, "profile", "save", "traveling", "EOD=nonsense")
ok(rc != 0 and "EOD" in e, "a value the setting doesn't take is refused", o + e)
run(S, "profile", "save", "traveling", "EOD=off", "QUIET_HOURS=21:00-08:00", "WRAP_START=off")
was = value("QUIET_HOURS")
rc, o, e = run(S, "profile", "on", "Traveling", "--until", "2026-12-28")
ok(rc == 0 and (value("EOD"), value("QUIET_HOURS"), value("WRAP_START")) == ("off", "21:00-08:00", "off"), "on: together", o + e)
ok(run(S, "profile", "on", "traveling")[0] != 0, "one at a time")
ks.apply_edit(KIT, next(x["id"] for x in ks.collect(KIT) if x["name"] == "QUIET_HOURS"), "23:00-06:00", rebuild=False)
run(S, "profile", "check", KIT_TODAY="2026-12-28")
ok(value("EOD") == "off", "still on, on its last day")
rc, o, e = run(S, "profile", "check", KIT_TODAY="2026-12-29")
ok(rc == 0 and value("EOD") != "off" and value("WRAP_START") == "on" and value("QUIET_HOURS") == "23:00-06:00" != was,
   "the day after: back, but what you changed since stays", o + e)

# ---- what's new, beside its setting
(KIT / ".install/CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n- SKIP_DAYS\n\n## [9.9.9] - 2026-12-21\n\n### Added\n- The evening wrap says where to\n  start. "
                                           "WRAP_START=\"off\" leaves it out.\n- Nothing to set here.\n\n### Fixed\n- EOD is fixed.\n", encoding="utf-8")
got = kg.whats_new(KIT, ks.collect(KIT))
ok(len(got) == 1 and got[0][0] == "9.9.9" and [k for _w, k in got[0][2]] == [["WRAP_START"]], "the new release's settings, and only those", got)

# ---- the schedule
JOBS = TMP / "jobs"
JOBS.mkdir()


def job(name, cal, comment=""):
    body = plistlib.dumps({"Label": f"com.me.kit.{name}", "ProgramArguments": ["/bin/zsh", "x"], "StartCalendarInterval": cal}).decode()
    (JOBS / f"com.me.kit.{name}.plist").write_text(body.replace("<array>", f"<!-- {comment} --><array>", 1) if comment else body, encoding="utf-8")


job("morning", [{"Weekday": d, "Hour": 7, "Minute": 45} for d in range(1, 6)] + [{"Weekday": 0, "Hour": 9, "Minute": 0}], "Morning brief")
job("backup", {"Hour": 7, "Minute": 47})
job("hourly", {"Minute": 5})
(JOBS / "com.me.kit.sync.plist").write_bytes(plistlib.dumps({"Label": "com.me.kit.sync", "StartInterval": 900}))
(JOBS / "com.me.kit.broken.plist").write_text("not a plist", encoding="utf-8")
ctl = put("ctl.py", "import pathlib, sys\npathlib.Path(sys.argv[0]).with_name('ctl.log').open('a').write(' '.join(sys.argv[1:3]) + '\\n')\n"
          "sys.exit(1 if pathlib.Path(sys.argv[0]).with_name('refuse').exists() and sys.argv[1] == 'bootstrap' else 0)\n")
stub = put("launchctl", f"#!/bin/sh\nexec '{sys.executable}' '{ctl}' \"$@\"\n")
os.chmod(stub, 0o755)
os.environ.update(KIT_LAUNCH_DIR=str(JOBS), KIT_LAUNCHCTL=str(stub))
rows = {j["name"]: j for j in kit_schedule.jobs()}
ok(rows["Morning brief"]["times"] == [{"at": "07:45", "days": [1, 2, 3, 4, 5]}, {"at": "09:00", "days": [7]}] and rows["To-do sync"]["every"] == 15
   and len(rows["Hourly"]["times"]) == 24 and not rows["Hourly"]["editable"], "each run's times and days", rows)
c = kit_schedule.clashes(list(rows.values()))
ok([x[0] for x in c] == [1, 2, 3, 4, 5] and c[0][1:] == ("07:45", ["Backup", "Morning brief"]), "two that start together", c)
new = kit_schedule.change(rows["Morning brief"], "07:45", "06:30")
ok(new.count("<integer>30</integer>") == 5 and "<!-- Morning brief -->" in new and "<integer>9</integer>" in new, "only that time changes, and the comment stays")
for old, to, why in (("07:46", "06:30", "no 07:46 start"), ("07:45", "25:00", "HH:MM")):
    try:
        kit_schedule.change(rows["Morning brief"], old, to)
        ok(False, why)
    except ValueError as x:
        ok(why in str(x), f"refused: {why}", x)
if os.name != "nt":
    f = JOBS / "com.me.kit.morning.plist"
    before = f.read_bytes()
    kit_schedule.save(rows["Morning brief"], "07:45", "06:30", TMP / "kept")
    ok("06:30" in [t["at"] for t in {j["name"]: j for j in kit_schedule.jobs()}["Morning brief"]["times"]]
       and (TMP / "ctl.log").read_text(encoding="utf-8").split()[0::2] == ["bootout", "bootstrap"]
       and [p.read_bytes() for p in (TMP / "kept").iterdir()] == [before], "saved, loaded again, and the old file kept")
    (TMP / "refuse").write_text("", encoding="utf-8")
    now = f.read_bytes()
    real_sleep, kit_schedule.time.sleep = kit_schedule.time.sleep, lambda s: None
    try:
        kit_schedule.save({j["name"]: j for j in kit_schedule.jobs()}["Morning brief"], "06:30", "05:00", TMP / "kept")
        ok(False, "launchd refuses")
    except ValueError as x:
        ok("neither the new time nor the old one" in str(x) and "The old file is back" in str(x) and f.read_bytes() == now, "launchd refuses: the old time is back", x)
    kit_schedule.time.sleep = real_sleep

# ---- on battery
cmd = ["kit-library", "index", "--quiet", "--max-minutes", "5"]
os.environ["KIT_POWER"] = "ac"
ok(not kit_power.wait(KIT, "library", cmd) and not kit_power.waiting(KIT), "plugged in: nothing waits")
os.environ["KIT_POWER"] = "battery"
ok(kit_power.wait(KIT, "library", cmd) and "waiting since" in run("kit-power")[1], "on battery: the job waits, and says so")
ok("Still on battery" in run("kit-power", "resume")[1] and kit_power.waiting(KIT), "resume waits for power too")
ok(run("kit-power", "brief")[1] == "", "nothing in the brief the first day")
(KIT / kit_power.STATE).write_text(json.dumps({"waiting": {"x": {"since": "2026-12-01T00:00:00", "cmd": ["rm", "-rf", "x"]}}}), encoding="utf-8")
ok("waited a day or more" in run("kit-power", "brief")[1], "a day later, a line")
rc, o, e = run("kit-power", "resume", KIT_POWER="ac")
ok(rc == 0 and not kit_power.waiting(KIT) and "done" not in o, "resume runs only Kit's own two jobs, whatever the file says", o + e)
ok(not kit_power.wait(KIT, "library", cmd) if os.environ.update(POWER_SAVER="off") is None else False, "POWER_SAVER=off: nothing waits")
del os.environ["POWER_SAVER"]

# ---- the storage forecast
GB = 1024 ** 3
data = KIT / ".install/state/storage.json"
day0 = dt.date(2026, 12, 2)
data.write_text(json.dumps([{"day": (day0 + dt.timedelta(days=i)).isoformat(), "free": (100 - i * 2 - (30 if i > 9 else 0)) * GB,
                             "sizes": {"logs": i * GB, "briefs": 5 * GB}} for i in range(20)]), encoding="utf-8")
f = json.loads(run("kit-storage", "--json", STORAGE_RESERVE_GB="10")[1])
ok(f["gb_a_day"] == -2.0 and f["days"] == 11 and f["reaches"] == "2027-01-01", "the usual pace, not the one big day", f)
ok(f["growing"][0] == {"name": "logs", "gb": 19.0, "gb_a_week": 7.0}, "what's growing", f["growing"])
rc, o, e = run("kit-storage", "brief", STORAGE_RESERVE_GB="10")
ok("reaches your 10 GB reserve about Fri 01-Jan-2027. Kit's own: logs +7.0 GB a week" in o, "the brief's line", o + e)
ok(run("kit-storage", "brief", STORAGE_RESERVE_GB="10", STORAGE_WARN_DAYS="5")[1] == "", "too far off to mention")
data.write_text("[]", encoding="utf-8")
ok("about a week of daily notes" in run("kit-storage", STORAGE_RESERVE_GB="0.001")[1], "too few notes to say")

# ---- the page check
bad = """<!DOCTYPE html><html><head><title></title></head><body><h1>A</h1><h3>B</h3><table><tr><td>1</td></tr><tr><td>2</td></tr></table>
<img src="x.png"><a href="#gone">here</a><input id="n"><button></button><div onclick="x()">go</div><p id="p"></p><p id="p"></p></body></html>"""
got = [w for _n, w in kit_a11y.check(bad)]
for want in ("language", "no title", "from level 1 to level 3", "no header cells", "no alternative text", "#gone, which isn't", "only says 'here'",
             "field with no label", "button with no name", "can't reach from the keyboard", "used twice"):
    ok(any(want in w for w in got), f"found: {want}", got)
good = """<!DOCTYPE html><html lang="en"><head><title>T</title></head><body><h1>A</h1><h2>B</h2><table><tr><th>x</th></tr><tr><td>1</td></tr></table>
<img src="x.png" alt=""><a href="#p">The part</a><label for="n">N</label><input id="n"><label>Y <input></label><button>Go</button><p id="p"></p></body></html>"""
ok(kit_a11y.check(good) == [], "a page with none of them", kit_a11y.check(good))
import kit_inscribe  # noqa: E402
ok(kit_a11y.check(kit_inscribe.cards("Sample Title")) == [], "Kit's own signing page", kit_a11y.check(kit_inscribe.cards("Sample Title")))

# ---- what a command needs
n = kit_needs.needs("kit-backup", REPO / "shared")
ok("git" in n["programs"] and "openssl" in n["can_do_without"] and "BACKUP_DIR" in n["settings"] and "kit_ledger" in n["modules"], "kit-backup's needs", n)
n = kit_needs.needs("kit-errands", REPO / "shared")
ok("errands.json" in n["writes"] and not n["programs"] and "kit_slots" in n["modules"], "kit-errands' needs", n)
missing = [x.name for x in sorted((REPO / "shared/bin").iterdir()) if x.is_file() and x.read_bytes()[:40].startswith(b"#!/usr/bin/env python3")
           and kit_needs.needs(x.name, REPO / "shared") is None]
ok(not missing, "every Python command can be read", missing)
# each file is read once for each version of it (1.9.8): the settings page asked for sixty commands, and read the modules they share sixty times
tiny = TMP / "tiny" / "shared"
(tiny / "bin").mkdir(parents=True)
(tiny / "bin" / "kit-one").write_text("#!/usr/bin/env python3\nimport kit_a\nBACKUPS = KIT / 'one.json'\nBACKUPS.write_text('{}')\n", encoding="utf-8")
(tiny / "bin" / "kit-two").write_text("#!/usr/bin/env python3\nimport kit_a\n", encoding="utf-8")
(tiny / "bin" / "notes.txt").write_bytes(b"\xff\xfe not a program (")
(tiny / "kit_a.py").write_text("import kit_b\n", encoding="utf-8")
(tiny / "kit_b.py").write_text("X = 1\n", encoding="utf-8")
read, real = [], kit_needs._tree
kit_needs._tree = lambda path: read.append(path.name) or real(path)
try:
    first = kit_needs.needs("kit-one", tiny)
    ok(first["modules"] == ["kit_a", "kit_b"] and first["writes"] == ["one.json"] and sorted(read) == ["kit-one", "kit_a.py", "kit_b.py"], "a command's needs, with each of its files read once", (first, read))
    del read[:]
    two = kit_needs.needs("kit-two", tiny)
    ok(two["modules"] == ["kit_a", "kit_b"] and read == ["kit-two"], "the next command reads only its own file: the modules they share were read already", read)
    del read[:]
    again = kit_needs.needs("kit-one", tiny)
    again["modules"].append("spoiled")
    ok(again["writes"] == first["writes"] and read == [] and kit_needs.needs("kit-one", tiny)["modules"] == ["kit_a", "kit_b"], "asked again, nothing is read, and what a caller does to its answer doesn't reach the next one", (again, read))
    (tiny / "kit_b.py").write_text("import kit_c\nY = 22\n", encoding="utf-8")
    (tiny / "kit_c.py").write_text("Z = 3\n", encoding="utf-8")
    del read[:]
    changed = kit_needs.needs("kit-one", tiny)
    ok(changed["modules"] == ["kit_a", "kit_b", "kit_c"] and "kit_b.py" in read and "kit_c.py" in read and "kit_a.py" not in read, "a module that changed is read again, and only it and what's new", (changed["modules"], read))
    ok(kit_needs.needs("notes.txt", tiny) is None and kit_needs.needs("notes.txt", tiny) is None and kit_needs.needs("kit-none", tiny) is None, "a file that isn't a program, and one that isn't there, have no answer either time")
    (tiny / "bin" / "kit-none").write_text("#!/usr/bin/env python3\nimport kit_b\n", encoding="utf-8")
    ok((kit_needs.needs("kit-none", tiny) or {}).get("modules") == ["kit_b", "kit_c"], "a command that arrives later is read then", kit_needs.needs("kit-none", tiny))
finally:
    kit_needs._tree = real

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nsales, schedule, and page tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
