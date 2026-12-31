#!/usr/bin/env python3
"""1.10's work ideas: what waits on what, load figures, clocks, promises, projects that end, a design's own words, and replies. Made-up
documents and calendars only; no network.

Run: python3 tests/test_1110_feat_work.py [-v]"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
SHOW = "-v" in sys.argv
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-work-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\nREST_DAY="saturday"\n', encoding="utf-8")
(LIB / "artifacts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n", encoding="utf-8")
(KIT / "memory/context/calendar.md").write_text("- **Working hours and time zone:** 09:00-17:00\n", encoding="utf-8")


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1800]}"))
    if not cond:
        fails.append(what)


def run(name, *a, today="2026-12-28", now="09:00:00", **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith(("KIT_", "KITMAIL_", "EDITS_", "COOLOFF")) and x != "XPC_SERVICE_NAME"}
    e.update(KIT_DIR=str(KIT), HOME=str(TMP), USERPROFILE=str(TMP), KIT_TODAY=today, KIT_NOW=f"{today}T{now}", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **more)
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=90, stdin=subprocess.DEVNULL, encoding="utf-8")
    if SHOW:
        print(f"$ {name} {' '.join(map(str, a))}\n{r.stdout}{r.stderr}[{r.returncode}]\n")
    ok("Traceback" not in r.stderr, f"{name} {a[0] if a else ''} doesn't break", r.stderr) if "Traceback" in r.stderr else None
    return r.returncode, r.stdout, r.stderr


def put(name, text, base=None):
    p = (base or TMP) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


# ---------------------------------------------------------------- 245: a startup that can't start
print("a startup that can't start")
rc, out, err = run("kit-recovery", "circle")
ok(rc == 0 and "knows nothing that needs anything yet" in out, "with nothing on record it says so", out + err)
deps = put("memory/context/depends.md", "- Orders needs Login\n- Login needs Vault\n- Vault needs Login\n- Billing needs Ledger\n- Ledger needs Queue\n- Queue needs Billing\n- Reports needs Orders\n", KIT)
rc, out, err = run("kit-recovery", "circle")
ok(rc == 1 and "smallest group that can't start by itself: 2 services" in out, "the smallest circle comes first", out + err)
ok("Longer ways round (1)" in out and "Orders" not in out.split("One of them")[0] and "Reports" not in out, "a longer one is beside it, and a service that only waits on a circle isn't in one", out)
deps.write_text("- Orders needs Login\n- Login needs Vault\n- Reports needs Vault\n", encoding="utf-8")
rc, out, err = run("kit-recovery", "circle")
ok(rc == 0 and "No circle" in out and "3 needs" in out, "no circle is one line", out + err)

# ---------------------------------------------------------------- 78: two runbooks, one first hour
print("two runbooks, one first hour")
A = put("orders-runbook.md", "# Orders runbook\n\n1. DBA: start `orders-db` from the nightly orders backup (20 minutes).\n2. Network engineer: bring up the Dallas replication link (15 minutes).\n3. Start `orders-api`, which needs `orders-db` (30 minutes).\n4. Security lead: open the vault console.\n")
B = put("billing-runbook.md", "# Billing runbook\n\n1. DBA: start `billing-db` from the billing backup (10 minutes).\n2. Check the Dallas replication link.\n3. Start `billing-api`, which needs `billing-db` (60 minutes).\n4. Security lead: sign the restart off.\n")
rc, out, err = run("kit-recovery", "together", A, B)
ok(rc == 1 and "The same role" in out and "DBA: orders-runbook.md, step 1; billing-runbook.md, step 1" in out, "the role both need first", out + err)
ok("The same link" in out and "Dallas replication link" in out, "the link both need", out)
ok("Security lead" not in out, "a role both need only after the first hour isn't in it", out)
ok("The same backup" not in out, "two different backups aren't the same one", out)
C = put("mail-runbook.md", "# Mail runbook\n\n1. Mail admin: start `mail-hub`.\n")
rc, out, err = run("kit-recovery", "together", A, C)
ok(rc == 0 and "Nothing Kit could read is needed by two" in out and "no step of its 1 says how long" in out, "nothing shared, and a runbook with no times, are said", out + err)
rc, out, err = run("kit-recovery", "together", A, A)
ok(rc != 0 and "named twice" in err, "one runbook twice is refused", out + err)

# ---------------------------------------------------------------- 72: where to start reading
print("where to start reading")
put("artifacts/hub/Order Hub GDS v0.3.md", "# Order Hub design\n\nOrder Hub follows ADR-0007 and the Order Hub IA v0.2.md.\n\nOrder Hub reads the Retry Notes.md first.\n", LIB)
put("artifacts/hub/Order Hub IA v0.2.md", "# Order Hub impact\n\nOrder Hub changes three systems. See ADR-0099.\n", LIB)
put("artifacts/hub/Order Hub runbook.md", "# Order Hub runbook\n\nOrder Hub starts after the steps in the Order Hub test plan.\n", LIB)
put("artifacts/hub/Order Hub test plan.md", "# Order Hub test plan\n\nOrder Hub is tested against the Order Hub runbook.\n", LIB)
put("artifacts/other/Payroll GDS.md", "# Payroll\n\nPayroll once called Order Hub.\n", LIB)
put("decisions/ADR-0007-broker.md", "# ADR-0007 Broker\n\nStatus: accepted\n\nOne broker.\n", LIB)
rc, out, err = run("kit-sysprofile", "reading", "Order Hub")
pos = [out.find(x) for x in ("Order Hub IA v0.2.md\n", "ADR-0007-broker.md", "Order Hub GDS v0.3.md")]
ok(rc == 1 and -1 not in pos and pos[2] > max(pos[:2]), "a design comes after the assessment and the decision it cites", out + err)
ok("The next 2 cite each other" in out, "two that cite each other are marked as a circle", out)
ok("ADR-0099" in out and "Cited, and not in the library" in out, "a decision that isn't there is a gap", out)
ok("  Retry Notes.md: in" in out and "  v0.2.md" not in out, "a file name with a space in it is one name", out)
ok("only names it once" in out and "Payroll GDS" not in out, "a passing mention isn't reading for it", out)
rc, out, err = run("kit-sysprofile", "reading", "Parcel Tracker")
ok(rc == 0 and "No document in the library is about Parcel Tracker" in out, "a service nothing is about", out + err)

# ---------------------------------------------------------------- 81 and 83: load figures
print("load figures")
cap = put("capacity.md", "# Load\n\nThe hub takes 600 orders per minute at peak, over the busiest hour.\n\nThe store writes 20 orders per second on average.\n\nThe old feed sends 864,000 orders a day.\n\nIt also sends 30,000 reports a month.\n\n"
          "A peak of 40 orders per second is within the 15 orders per second average the broker saw.\n")
rc, out, err = run("kit-sizing", "units", cap, "--in", "second")
ok(rc == 0 and "10 orders a second" in out and '"600 orders per minute"' in out, "one unit beside the original words", out + err)
ok("*" in out and "all 24 hours" in out, "a day's figure is marked as spread evenly", out)
ok("Left alone" in out and "30,000 reports a month" in out, "a month is left alone, and said", out)
rc, out, err = run("kit-sizing", "loads", cap)
ok(rc == 1 and "a peak against an average" in out and "over busiest hour" in out, "a peak set against an average, and a window", out + err)
ok("Doesn't say which (1)" in out and "864,000" in out.split("Doesn't say which")[1], "a figure that doesn't say isn't called an average", out)
flat = put("flat.md", "# Notes\n\nThe team meets twice.\n")
rc, out, err = run("kit-sizing", "loads", flat)
ok(rc == 0 and out.startswith("No load figure"), "nothing to show is one line", out + err)
rc, out, err = run("kit-sizing", "units", flat)
ok(rc == 0 and out.startswith("No quantity"), "and so with units", out + err)

# ---------------------------------------------------------------- 243: a backlog after an outage
print("a backlog after an outage")
rc, out, err = run("kit-recovery", "backlog", "--arrives", "600 orders an hour", "--clears", "900 orders an hour", "--out", "3h", "--back", "28-Dec-2026 20:00")
ok(rc == 0 and "1,800 orders are waiting" in out and "normal again 6 hours after" in out and "29-Dec-2026 02:00" in out, "when it's normal again", out + err)
rc, out, err = run("kit-recovery", "backlog", "--arrives", "600 orders an hour", "--clears", "10 orders a minute", "--out", "3h")
ok(rc == 1 and "never catches up" in out and "stays as it is" in out, "the same rate in another unit never catches up", out + err)
rc, out, err = run("kit-recovery", "backlog", "--arrives", "600 orders an hour", "--clears", "300 orders an hour", "--out", "3h", "--extra")
ok(rc == 0 and "normal again 6 hours" in out, "a rate on top of the new work", out + err)
rc, out, err = run("kit-recovery", "backlog", "--arrives", "600 orders an hour", "--clears", "900 messages an hour", "--out", "3h")
ok(rc != 0 and "don't count the same thing" in err, "orders aren't set against messages", out + err)

# ---------------------------------------------------------------- 244: does maintenance count?
print("does maintenance count")
quiet = put("target.md", "# Service\n\nThe service has 99.9% availability.\n\nMaintenance runs every Sunday 02:00 to 04:00.\n")
rc, out, err = run("kit-recovery", "maintenance", quiet)
ok(rc == 1 and "isn't said, so both ways" in out and "if it doesn't count" in out and "can't be met" in out, "silent wording is worked out both ways", out + err)
rc, out, err = run("kit-recovery", "maintenance", put("target2.md", "# Service\n\nAvailability is 99.9%, excluding planned maintenance.\n\nMaintenance takes 4 hours a month.\n"))
ok(rc == 0 and "left out of the target" in out and "if it counts" not in out, "a document that says so is taken at its word", out + err)
rc, out, err = run("kit-recovery", "maintenance", put("target3.md", "# Service\n\nAvailability is 99.9%, not including planned maintenance.\n"))
ok(rc == 0 and "left out" in out, "\"not including\" isn't \"including\"", out + err)
rc, out, err = run("kit-recovery", "maintenance", flat)
ok(rc == 0 and "No availability target" in out, "no target, one line", out + err)

# ---------------------------------------------------------------- 246: the last file that makes the cutoff
print("the last file that makes the cutoff")
rc, out, err = run("kit-timeline", "cutoff", "--batch", "02:00, 18:00", "--takes", "transfer 20m, checks 15m", "--every", "15m", "--now", "17:20")
ok(rc == 0 and "18:00 batch: in by 17:10 to be certain; by 17:25 only if" in out, "for certain and with luck are kept apart", out + err)
ok("arrives at 17:20 makes the 02:00 batch tomorrow" in out, "one between the two isn't promised today's batch", out)
rc, out, err = run("kit-timeline", "cutoff", "--batch", "00:20", "--takes", "transfer 45m")
ok("in by 23:35 the day before" in out, "a cutoff before midnight is the day before", out + err)
rc, out, err = run("kit-timeline", "cutoff", "--batch", "18:00", "--takes", "transfer")
ok(rc != 0 and "gives no length" in err, "a step with no length is asked for", out + err)

# ---------------------------------------------------------------- 247: two retention clocks
print("two retention clocks")
R1 = put("policy.md", "# Policy\n\nTrade records are kept for seven years from creation.\n")
R2 = put("design.md", "# Design\n\nTrade records are retained for 7 years after the account is closed.\n")
rc, out, err = run("kit-iadrift", "clocks", R1, R2, "--created", "01-Mar-2020", "--closed", "01-Mar-2024")
ok(rc == 1 and "two clocks" in out and "until 01-Mar-2027" in out and "until 01-Mar-2031" in out and "design.md keeps it 1461 days longer" in out, "both dates and the days between", out + err)
rc, out, err = run("kit-iadrift", "clocks", R1, R2)
ok(rc == 1 and "part by however long a record stays open" in out, "with no dates it says what the gap depends on", out + err)
rc, out, err = run("kit-iadrift", "clocks", R1, R1.with_name("policy2.md") if R1.with_name("policy2.md").write_text(R1.read_text(encoding="utf-8"), encoding="utf-8") else R1)
ok(rc == 0 and "the same clock" in out, "one clock in both", out + err)
rc, out, err = run("kit-iadrift", "clocks", R1, put("other.md", "# Design\n\nLogin attempts are kept for 90 days from creation.\n\nBackups are kept for 30 days from creation.\n"))
ok(rc == 0 and "share no word" in out and "two clocks" not in out, "records of different kinds aren't set side by side", out + err)

# ---------------------------------------------------------------- 79: a design's promises, dated
print("a design's promises")
D = put("promise.md", "# Hub design\n\nDate: 15-Sep-2026\n\nGo-live: 14-Mar-2027\n\nThe network team will open the ports by the fourth quarter.\n\nThe DBA must finish the load test before go-live.\n\nThe vendor will sign within thirty days of the pilot.\n\n"
        "The security review was done by 01-Oct-2026.\n\n| Action | Owner | Due |\n|---|---|---|\n| Buy the licences | Procurement lead | 01-Nov-2026 |\n")
rc, out, err = run("kit-timeline", "promises", D)
ok(rc == 1 and "Past (1)" in out and "01-Nov-2026  Procurement lead" in out, "one already past, with its owner from the table", out + err)
ok("31-Dec-2026  network team" in out and "13-Mar-2027  DBA" in out, "a quarter by its last day, and before go-live by the day before", out)
ok("no day is given for pilot" in out and "security review" not in out, "an event with no day isn't given one, and a done one is left out", out)
bare = put("bare.md", "# Design\n\nThe network team will open the ports by the second quarter.\n")
rc, out, err = run("kit-timeline", "promises", bare)
ok(rc == 0 and "no year is written" in out and "--written" in out, "a quarter with no year isn't guessed", out + err)
rc, out, err = run("kit-timeline", "promises", bare, "--written", "01-Feb-2026")
ok(rc == 1 and "30-Jun-2026" in out, "nor needed once the day it was written is given", out + err)
rc, out, err = run("kit-timeline", "promises", flat)
ok(rc == 0 and "promises nothing" in out, "nothing promised, one line", out + err)

# ---------------------------------------------------------------- 73: handoffs between teams
print("handoffs between teams")
rc, out, err = run("kit-timeline", "handoffs", "hub")
ok(rc == 0 and out.startswith("No handoff"), "nothing to show is one line", out + err)
put("artifacts/hub/Plan.md", "# Plan\n\nThe network team delivers the firewall plan to the security team by 06-Jan-2027.\n\nThe DBA hands the schema to the network team between 11-Jan-2027 and 15-Jan-2027.\n\nThe security team is away 04-Jan-2027 to 08-Jan-2027.\n", LIB)
rc, out, err = run("kit-timeline", "handoffs", "hub")
ok(rc == 1 and "LANDS AWAY: security team is away 04-Jan-2027 to 08-Jan-2027" in out, "one that lands while the receiver is away", out + err)
ok("11-Jan-2027 to 15-Jan-2027  DBA to network team" in out and out.count("LANDS AWAY") == 1, "a window they're in for isn't marked", out)
rc, out, err = run("kit-timeline", "handoffs", "hub", "--away", "Network team: 13-Jan-2027 to 20-Jan-2027")
ok("away for part of it" in out and "2 working days of the window left" in out, "away for part of a window", out + err)

# ---------------------------------------------------------------- 71: the same specialist, twice
print("the same specialist, twice")
put("artifacts/pay/Plan.md", "# Plan\n\nThe DBA migrates the ledger from 12-Jan-2027 to 14-Jan-2027.\n\nThe network team moves the circuit on 02-Mar-2027.\n", LIB)
rc, out, err = run("kit-teammap", "weeks")
ok(rc == 1 and "DBA" in out and "week of 11-Jan-2027: hub, pay" in out and "isn't on the team map" in out, "one role, two projects, one week", out + err)
ok("02-Mar" not in out and "week of 01-Mar" not in out, "a week only one project asks for isn't listed", out)
put("feedback/skills.json", json.dumps({"people": [{"name": "Robin", "role": "DBA"}, {"name": "Kim", "role": "DBA"}], "needs": []}), KIT)
rc, out, err = run("kit-teammap", "weeks", "--role", "DBA")
ok(rc == 0 and "No week has more projects" in out and "Robin" not in out, "enough people for it, and none named", out + err)

# ---------------------------------------------------------------- 74: the cost of keeping both
print("the cost of keeping both")
rc, out, err = run("kit-lifecycle", "overlap")
ok(rc == 0 and "No two systems are kept side by side" in out, "nothing kept, one line", out + err)
run("kit-lifecycle", "retire", "new", "Old Mail", "--owner", "Mail lead", "--by", "15-Jan-2027")
run("kit-lifecycle", "retire", "user", "Old Mail", "Payroll")
rc, out, err = run("kit-lifecycle", "overlap", "Old Mail", "--with", "New Mail", "--from", "01-Nov-2026", "--cost", "licences 1200 a month", "--cost", "support 18000 a year")
ok(rc == 0 and "$2,700 a month" in out, "a year's cost is kept by the month", out + err)
rc, out, err = run("kit-lifecycle", "overlap")
ok(rc == 0 and "Nov-2026" in out and "$1,306" in out and "still used by Payroll" in out, "by month, part of the last one, and what's in the way", out + err)
rc, out, err = run("kit-lifecycle", "overlap", "Old Mail", today="2027-02-28")
ok("past the planned end" in out and "44 days ago" in out, "and past its planned end", out + err)
rc, out, err = run("kit-lifecycle", "retire", "user", "Old Mail", "Reports")
rc, out, err = run("kit-lifecycle", "overlap", "Old Mail")
ok("$2,700" in out and "Payroll, Reports" in out, "a later change to the retire list keeps the costs", out + err)

# ---------------------------------------------------------------- 75: access left behind
print("access left behind")
rc, out, err = run("kit-project", "left")
ok(rc == 0 and "No closed project" in out, "nothing closed, one line", out + err)
put("artifacts/scan/README.md", "# Scan\n\nStatus: closed\n", LIB)
put("artifacts/scan/Requests.md", "# Requests\n\nWe requested a service account for the scanner.\n\nWe requested a sandbox environment for the parser.\n\nThe vendor login for Acme was created in May.\n\nWe requested a staging server for the loader.\n\nThe evaluation laptop is on loan from Acme.\n", LIB)
put("artifacts/scan/Closing.md", "# Closing\n\nThe scanner service account was removed.\n\nThe parser sandbox environment has not yet been removed.\n\nThe loader staging server will be removed in June.\n\nThe evaluation laptop was returned to Acme.\n", LIB)
rc, out, err = run("kit-project", "left")
ok(rc == 1 and "scan (README.md says" in out and "sandbox environment for the parser" in out and "staging server for the loader" in out, "ones still to be removed are left", out + err)
ok("vendor login" in out and "service account for the scanner" not in out and "evaluation laptop is on loan" not in out, "a login nobody ended is left; what was removed or returned isn't", out)
ok("hub" not in out, "an open project isn't read", out)

# ---------------------------------------------------------------- 241: work lent out, with a day back
print("work lent, with a day back")
rc, out, err = run("kit-handoffs", "back")
ok(rc == 0 and "No work is lent" in out, "nothing lent, one line", out + err)
rc, out, err = run("kit-handoffs", "add", "Run the intake desk", "--to", "the intake team", "--by", "29-Jan-2027", "--work", "--back", "11-Jan-2027", "--choices", "keep the new form; who covers Fridays")
ok(rc == 0 and "back with you 11-Jan-2027, with 2 choices" in out, "lent when it's handed over", out + err)
rc, out, err = run("kit-handoffs", "back")
ok("keep the new form" in out and "after it comes back" in out, "what comes back with it, and a due date after it", out + err)
rc, out, err = run("kit-handoffs", "brief", "morning", "--work", "--no-write", today="2027-01-10")
ok("[work] Coming back to you: 1" in out and "who covers Fridays" in out, "the brief says it the day before", out + err)
rc, out, err = run("kit-handoffs", "W1", "lent", "--back", "never")
rc2, out2, _e = run("kit-handoffs", "back")
ok(rc == 0 and "stays with the intake team" in out and "No work is lent" in out2, "it can stay with them after all", out + err + out2)
rc, out, err = run("kit-handoffs", "add", "Watch the queue", "--to", "the desk", "--by", "29-Jan-2027", "--work", "--choices", "x")
ok(rc != 0 and "--back DAY" in err and "Watch" not in run("kit-handoffs", "list")[1], "choices with no day back save nothing", out + err)

# ---------------------------------------------------------------- 80: one example followed through a design
print("one example through a design")
E1 = put("Fees GDS v0.1.md", "# Fees\n\nOrders over 100 lots pay a flat fee of 5 dollars.\n\nFees are rounded up.\n")
E2 = put("Fees GDS v0.2.md", "# Fees\n\nOrders over 100 lots pay a flat fee of 7 dollars.\n\nFees are rounded up.\n")
E3 = put("Fees GDS v0.3.md", "# Fees\n\nOrders over 100 lots pay a flat fee of 7 dollars.\n\nFees are rounded up.\n\nA new section.\n")
rc, out, err = run("kit-trace", "example")
ok(rc == 0 and "No example is kept" in out, "none kept, one line", out + err)
rc, out, err = run("kit-trace", "example", "add", "big order", "--design", E1, "--input", "120 lots", "--expect", "5 dollars", "--rests", "flat fee, rounded up")
ok(rc == 0 and "resting on 2 sentences" in out, "kept with the design", out + err)
rc, out, err = run("kit-trace", "example", "big order", "--design", E2)
ok(rc == 1 and "changed (1)" in out and "was: \"Orders over 100 lots pay a flat fee of 5" in out and "Work it through again" in out, "the rule that changed, and no answer made up", out + err)
ok("7 dollars" not in run("kit-trace", "example")[1], "looking keeps nothing")
rc, out, err = run("kit-trace", "example", "big order", "--design", E2, "--expect", "7 dollars")
rc, out, err = run("kit-trace", "example", "big order", "--design", E3)
ok(rc == 0 and "None of the sentences it rests on changed" in out and "added elsewhere" in out, "a version that leaves its rules alone, and what that can't tell", out + err)
rc, out, err = run("kit-trace", "example", "big order")
ok("version 0.1" in out and "version 0.2" in out and "now: \"Orders over 100 lots pay a flat fee of 7" in out, "one through every version", out + err)
rc, out, err = run("kit-trace", "example", "add", "x", "--design", E1, "--input", "1", "--expect", "2", "--rests", "late charge")
ok(rc != 0 and "doesn't hold these words" in err, "words the design doesn't hold are refused", out + err)

# ---------------------------------------------------------------- 86: a retiring field's last user
print("a retiring field's last user")
F_ = TMP / "field"
put("map.csv", "source field,target field,rule\norder.old_total,invoice.amount_due,copy\norder.id,invoice.ref,copy\n", F_)
put("report.sql", "-- monthly\nSELECT amount_due FROM invoice;\nSELECT * FROM invoice;\nSELECT subtotal FROM invoice;\n", F_)
put("sample.json", json.dumps([{"order": {"id": 1, "old_total": 5}}, {"order": {"id": 2, "old_total": ""}}, {"order": {"id": 3}}]), F_)
(F_ / "chart.bin").write_bytes(b"\x89\xff\x00amount_due")
run("kit-interface", "consumer", "Ledger", "--of", "Orders", "--uses", "order.old_total")
rc, out, err = run("kit-interface", "field", "old_total", F_)
ok(rc == 1 and "goes on as invoice.amount_due" in out and "report.sql as invoice.amount_due, line 2" in out, "followed under its new name", out + err)
ok("in 2 of 3 records, with a value in 1" in out and "Ledger (Orders)" in out, "samples and the list of consumers", out)
ok("take every column" in out and "line 3" in out and "subtotal" not in out, "a query for every column is said, and another field that ends alike isn't it", out)
ok("Not read: chart.bin" in out, "a file that isn't words is named as not read", out)
rc, out, err = run("kit-interface", "field", "legacy_flag", F_)
ok(rc == 0 and "Nothing in them names it" in out and "Only the files given were read" in out, "nothing found isn't nobody", out + err)

# ---------------------------------------------------------------- 238: whose five o'clock?
print("whose five o'clock")
Z = ("--to", "America/Chicago", "--mine", "America/New_York")
m = put("a.md", "Please send it by five on Friday.\n")
rc, out, err = run("kit-cooloff", "clock", m, *Z)
ok(rc == 1 and "5:00 pm in New York is 4:00 pm in Chicago" in out and "5:00 pm in Chicago is 6:00 pm in New York" in out, "both readings", out + err)
rc, out, err = run("kit-cooloff", "clock", put("b.md", "Please send it by 5pm Central.\nWe need it by five people.\n"), *Z)
ok(rc == 0 and "five people" not in out and "5:00 pm" in out, "one that names the zone isn't asked about, and five people aren't a time", out + err)
rc, out, err = run("kit-cooloff", "clock", put("c.md", "Can we talk at 7 tomorrow?\n"), *Z)
ok("7:00 am" in out and "7:00 pm" in out and "Morning or evening" in out, "seven could be either, and both show", out + err)
rc, out, err = run("kit-cooloff", "clock", put("d.md", "Thanks for the note.\n"), *Z)
ok(rc == 0 and "gives no time of day" in out, "no time, one line", out + err)

# ---------------------------------------------------------------- 240: the version you promised
print("the version you promised")
V3, V4 = put("Hub design v3.md", "# Hub\n"), put("Hub design v4.0.md", "# Hub\n")
m = put("send.md", "Version four is attached, with your comments in it.\n\nOn Monday, Ana wrote:\n> version 2 is attached\n")
rc, out, err = run("kit-cooloff", "version", m, "--attach", V3)
ok(rc == 1 and "It says version 4" in out and "Hub design v3.md is version 3" in out, "promises four and attaches three", out + err)
rc, out, err = run("kit-cooloff", "version", m, "--attach", V4)
ok(rc == 0 and "is version 4" in out and "But" not in out, "4.0 is version four", out + err)
rc, out, err = run("kit-cooloff", "version", put("s2.md", "I've attached the design. Version 2 was the last one you saw.\n"), "--attach", V3)
ok(rc == 0 and "doesn't say which version" in out, "an older version spoken of isn't a promise", out + err)

rc, out, err = run("kit-cooloff", "version", put("s3.md", "Version 4 will follow next week; version 3 is attached.\n"), "--attach", V3)
ok(rc == 0 and "It says version 3" in out and "version 4" not in out.split("\n")[0], "one that will follow isn't the one it sends", out + err)

# ---------------------------------------------------------------- 239 and 242: real time
print("the time there is")


def ev(title, a, b, **k):
    return dict({"title": title, "start": a, "end": b, "calendar": "Work", "all_day": False, "attendees": 3}, **k)


theirs = put("theirs.json", json.dumps([ev("SECRET REVIEW", "2026-12-28T09:00:00", "2026-12-28T16:00:00"), ev("Out of office", "2026-12-29", "2026-12-29", all_day=True)]))
mine = put("mine.json", json.dumps([ev("Standup", "2026-12-28T16:00:00", "2026-12-28T16:30:00")]))
rc, out, err = run("kit-meetload", "window", "--by", "30-Dec-2026 10:00", "--theirs", theirs, "--json", mine)
ok(rc == 0 and "2h of their working hours" in out and "28-Dec-2026 16:00-17:00" in out and "SECRET" not in out, "their real hours, with a day off and no title", out + err)
ok("Open for both of you: 1h 30m" in out, "and the hours you both have", out)
rc, out, err = run("kit-meetload", "window", "--by", "28-Dec-2026 15:00", "--theirs", theirs, "--json", mine)
ok(rc == 1 and "none of their working hours are open" in out, "none before the deadline", out + err)
rc, out, err = run("kit-meetload", "window", "--by", "30-Dec-2026 10:00", "--theirs", theirs, "--json", mine, "--their-zone", "Nowhere/Land")
ok(rc != 0 and "time zone" in err, "a zone that isn't one", out + err)
rc, out, err = run("kit-meetload", "sittings", "essay", "--need", "4", "--each", "45m", "--by", "29-Dec-2026", "--profile", "work", "--json", mine)
ok(rc == 1 and "There are 2" in out and "2 too few" in out and "may hold more than one" in out and "The hours are there" in out, "hours enough, sittings too few", out + err)
rc, out, err = run("kit-meetload", "sittings", "essay", "--need", "3", "--each", "30m", "--by", "29-Dec-2026", "--profile", "work", "--json", mine)
ok(rc == 0 and "enough" in out and "None to spare" in out, "enough, with none to spare", out + err)
rc, out, err = run("kit-meetload", "sittings", "essay", "--need", "1", "--each", "9h", "--by", "29-Dec-2026", "--profile", "work", "--json", mine)
ok(rc == 1 and "There are none" in out and "The hours are there" in out, "a sitting longer than any day has", out + err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
