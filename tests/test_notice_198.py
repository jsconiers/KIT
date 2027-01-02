#!/usr/bin/env python3
"""Kit 1.9.8: do the tests notice? Each check here is one a small mistake got past: .github/scripts/mutate.py put the mistake into a
copy of Kit on purpose (a == made !=, an `or` made `and`, a 2 made 3), ran the tests that name the module, and none failed. The
mistake each check now catches is named beside it. tests/MUTATIONS.md keeps the run, and the ones left as harmless.

Run: python3 tests/test_notice_198.py
"""
import datetime as dt
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401

# ---------------------------------------------------------------- kit_call: one way to call another program
print("kit_call")
import kit_call  # noqa: E402

py = sys.executable
r = kit_call.ran([py, "-c", "import sys; print('out'); print('side', file=sys.stderr); sys.exit(3)"])
check((r.code, r.out.strip(), r.err.strip()) == (3, "out", "side") and r.took >= 0, "ran: the exit code, what it printed, and what it said on the side")
for cmd, want in (([str(tmp / "no-such-program"), "x"], "no-such-program couldn't be asked: " + str(tmp / "no-such-program") + " isn't there"),):
    try:
        kit_call.ran(cmd)
        check(False, "a program that isn't there is a Failed")
    except kit_call.Failed as e:
        check(str(e) == want, "a program that isn't there: named by its last part, with the whole path it looked for (the name is the part after the last slash)", str(e))
try:
    kit_call.ran([py, "-c", "import time; time.sleep(5)"], limit=0.5, what="the slow one")
    check(False, "a program that doesn't answer is stopped")
except kit_call.Failed as e:
    check(str(e) == "the slow one didn't answer in 0.5 seconds, so it was stopped", "a program that doesn't answer in time is stopped, and it says how long it waited", str(e))
check(kit_call.out([py, "-c", "print('fine')"]).strip() == "fine", "out: what a program that ended well printed")
for code, said, want in ((2, "import sys; print('first line'); print('the reason', file=sys.stderr); sys.exit(2)", "python couldn't be read: the reason"),
                         (2, "import sys; print('only this'); sys.exit(2)", "python couldn't be read: only this"),
                         (4, "import sys; sys.exit(4)", "python couldn't be read: it ended with status 4 and said nothing")):
    try:
        kit_call.out([py, "-c", said], what="python")
        check(False, "out: a program that ended badly is a Failed")
    except kit_call.Failed as e:
        check(str(e) == want, f"out: one that ended with {code} says why: what it said on the side, else what it printed, else its status", str(e))
long = kit_call._last("word " * 100)
check(len(long) == 200 and kit_call._last(None) == "" and kit_call._last("  a\n b  ") == "a b", "the end of a long answer is kept, 200 characters of it; nothing at all is an empty line, not an error")
check(kit_call.answer([py, "-c", "print('[1, 2]')"], kind=list) == [1, 2] and kit_call.answer([py, "-c", "print('{}')"]) == {} and kit_call.answer([py, "-c", "print('[]')"], kind=None) == [],
      "answer: JSON of the kind asked for, or of any kind when none is asked")
for said, kind, want in (("print('[1]')", dict, "x gave an answer of the wrong kind (list, not dict)"), ("print('nope')", None, "x gave an answer that can't be read ('nope')"), ("pass", None, "x answered with nothing")):
    try:
        kit_call.answer([py, "-c", said], what="x", kind=kind)
        check(False, "answer: a wrong answer is a Failed")
    except kit_call.Failed as e:
        check(str(e) == want, f"answer: {want}", str(e))
prog = os.path.basename(py)
for call, want in ((lambda: kit_call.out([py, "-c", "import sys; sys.exit(4)"]), f"{prog} couldn't be read: it ended with status 4 and said nothing"), (lambda: kit_call.answer([py, "-c", "pass"]), f"{prog} answered with nothing")):
    try:
        call()
        check(False, "a failure with no name given is a Failed")
    except kit_call.Failed as e:
        check(str(e) == want, "with no name given, a failure is said by the program's own name, not by what it was handed (a 0 made 1 named its first argument)", str(e))
if os.name != "nt":
    locked = put(tmp / "progs" / "not-a-program", "#!/bin/sh\nexit 0\n")
    os.chmod(str(locked), 0o600)
    try:
        kit_call.ran([str(locked)])
        check(False, "a file that may not be run is a Failed")
    except kit_call.Failed as e:
        check(str(e) == f"not-a-program couldn't be asked: {os.strerror(13)}", "a program that may not be run says the system's own reason (an `or` made `and` gave the error's class name)", str(e))
import inspect  # noqa: E402
check(inspect.signature(kit_call.answer).parameters["limit"].default == 60 and inspect.signature(kit_call.ran).parameters["limit"].default == 60, "a program gets a minute unless the caller says otherwise")

# ---------------------------------------------------------------- kit_same: one answer to "are these the same thing?"
print("kit_same")
import kit_same  # noqa: E402

things = {"brake", "engine"}
check(kit_same.alike("alpha beta gamma delta", "alpha beta epsilon zeta", things) != "" and kit_same.alike("alpha beta gamma delta kappa", "alpha beta epsilon zeta theta", things) == "",
      "two notes are alike when half their words are the same, and not when two of five are (a 2 made 3 let a third be enough)")
real_why = kit_same.why
try:
    kit_same.why = lambda a, b: (f"same letter {a}" if a == b else "")
    got = kit_same.joined(["a1", "b1", "a2", "a3"], lambda t: t[0])
    n = {"n": 0}

    def counted(a, b):
        n["n"] += 1
        return f"reason {n['n']}" if a == b else ""
    kit_same.why = counted
    got2 = kit_same.joined(["a1", "a2", "a3"], lambda t: t[0])
finally:
    kit_same.why = real_why
check(got == [("a1", ["a2", "a3"], "same letter a"), ("b1", [], "")] and got2 == [("a1", ["a2", "a3"], "reason 1")], "things joined keep the first reason given, and one joined to nothing has none (a 0 made 1 took the second reason)", (got, got2))

# ---------------------------------------------------------------- kit_projectback: the project that went quiet
print("kit_projectback")
import kit_projectback as pb  # noqa: E402

today = dt.date(2026, 12, 1)
for what, files in (("a to-do", {"QUEUE.md": "# Queue\n\n## Pat\n\n- [ ] **Order the north-site survey** (added 20-Nov-2026)\n\n## Kit\n\n## Waiting on others\n\n"}),
                    ("a decision", {"decision-journal/journal.md": "# Decision journal\n\n## D-001: Pause north-site until spring (10-Nov-2026)\n\n- **Chose:** pause\n- **Why:** frost\n"})):
    home, kit = new_kit()
    for name, text in files.items():
        put(kit / name, text)
    page = pb.gather("north-site", kit=kit, today=today)
    check(page["found"] is True, f"a project with no folder is still found by {what} alone (an `or` made `and` wanted everything at once)", {k: page[k] for k in ("found", "last_moved")})
home, kit = new_kit()
check(pb.gather("north-site", kit=kit, today=today)["found"] is False, "and one nothing names isn't found")
home, kit, lib = new_kit(library=True)
(lib / "artifacts" / "north-site").mkdir(parents=True)
rc, out, err = run(home, "kit-project", "quiet", "north-site", "--json")
page = json.loads(out) if rc == 0 else {}
check(page.get("found") is True and page.get("project") == "north-site" and page.get("quiet_days") is None, "a project folder with nothing in it yet is found, with nothing dated to go by (the first `or` made `and` lost it)", out[:300] + err)
base = {"project": "north-site", "asked": "north-site", "found": True, "last_moved": "2026-11-10", "quiet_days": 21, "folder": None, "waiting": {"todos": [], "done": [], "handoffs": [], "promises": []}}
dec = {"id": "D-001", "title": "Pause", "made": "10-Nov-2026", "chose": "pause", "why": "", "look_back": "20-Nov-2026", "others": 0}
try:
    shown = {k: "\n".join(pb.lines(dict(base, decision=dict(dec, **more)), today)) for k, more in (("open", {}), ("reviewed", {"reviewed": "25-Nov-2026"}), ("outcome", {"outcome": "it held"}))}
    check("Its look-back was set for 20-Nov-2026, and hasn't been done" in shown["open"] and "look-back" not in shown["reviewed"] and "look-back" not in shown["outcome"],
          "a decision's look-back is named only while it's neither reviewed nor has an outcome (an `and` made `or` named it when one of the two was done)", shown)
except (KeyError, TypeError) as e:
    check(False, "a decision's look-back is named only while it's neither reviewed nor has an outcome", repr(e))

# ---------------------------------------------------------------- kit_still: reported fine, and nothing moved
print("kit_still")
import kit_still  # noqa: E402

check(kit_still._risky({"status_code": 1}) and kit_still._risky({"status_code": 2}) and not kit_still._risky({"status_code": 0}) and not kit_still._risky({"status_code": 3}) and not kit_still._risky({"status": "On Track"})
      and kit_still._risky({"status": "At Risk"}), "a project is at risk by its status code, 1 or 2 and no other, or by its status in words (a 1 made 2, or a 2 made 3, let one through)")

# ---------------------------------------------------------------- kit_permreading: the reading forms
print("kit_permreading")
import kit_permreading as pr  # noqa: E402

home, kit = new_kit()
settings, manifest = put(home / ".claude/settings.json", {"permissions": {"allow": ["Bash(kit-a)"]}}), put(kit / ".install/manifest.json", {"settings": {"added": {"allow": []}, "declined": ["Bash(kit-b show)", "Bash(kit-c list)"]}})
new = pr.add(settings, manifest, ["Bash(kit-b show)", "Bash(kit-a)"], kit / ".install/backups/x/settings.json")
man = json.loads(manifest.read_text(encoding="utf-8"))
check(new == ["Bash(kit-b show)"] and man["settings"]["declined"] == ["Bash(kit-c list)"] and man["settings"]["added"]["allow"] == ["Bash(kit-b show)"],
      "a rule you took out once and now add is no longer on the list of ones you declined, and the others stay on it (a `not in` made `in` kept the wrong ones)", man)

# ---------------------------------------------------------------- kit_reuse: only what changed
print("kit_reuse")
import kit_reuse  # noqa: E402

home, kit = new_kit()
a, b = str(kit / "briefs/one.md"), str(kit / "briefs/two.md")
one = os.path.join("briefs", "one.md")                    # the path as this system writes it
check(kit_reuse.usable({"wrote": [a]}, kit) == f"it wrote {one}" and kit_reuse.usable({"wrote": [a, b]}, kit) == f"it wrote {one} and 1 more" and kit_reuse.usable({"wrote": [a]}, kit, own=[a]) == "",
      "why a section's answer can't be kept: the file it wrote, and how many more only when there are more (a > made >= said \"and 0 more\")", kit_reuse.usable({"wrote": [a]}, kit))
folder_ = kit / "notes"
check(kit_reuse.differs({"state": {"folders": {str(folder_): None}}}, kit) == "", "a folder that still isn't there hasn't changed")
folder_.mkdir()
was_none = kit_reuse.differs({"state": {"folders": {str(folder_): None}}}, kit)
import kit_readtrace  # noqa: E402
names_now = kit_readtrace.names(str(folder_))
folder_.rmdir()
was_there = kit_reuse.differs({"state": {"folders": {str(folder_): names_now}}}, kit)
check(was_none.endswith(" is new") and was_there.endswith(" is gone"), "a folder that appeared is new and one that went is gone (an `is` made `is not` said them the other way round)", (was_none, was_there))
d = kit_reuse.folder(kit)
for name in ("morning.json", "morning-aaaa.txt", "evening.json", "evening-bbbb.txt", "morningish.json"):
    put(d / name, '{"weather": {}}')
n = kit_reuse.forget(kit, "morning")
check(n == 1 and sorted(p.name for p in d.iterdir()) == ["evening-bbbb.txt", "evening.json", "morningish.json"], "forgetting one run's kept answers leaves another's alone, and one whose name only starts the same (an `is` made `is not` forgot none, or all)", sorted(p.name for p in d.iterdir()))
check(kit_reuse.forget(kit) == 2 and not list(d.iterdir()), "and with no run named, all of them go")
put(d / "morning.json", {"sec": {"at": "06:00", "state": {"files": {"/x/a": None, "/x/b": None}, "folders": {"/x/c": None}}, "words": "w"}})
t = kit_reuse.table(kit, "morning")
check(len(t) == 1 and (t[0]["files"], t[0]["folders"], t[0]["words"]) == (2, 1, True), "the table of what's kept counts the files and the folders each rests on (an `or` made `and` counted none)", t)

# ---------------------------------------------------------------- kit_ahead: the brief starts sooner
print("kit_ahead")
import kit_ahead  # noqa: E402

e1 = {"id": "7", "start": "2026-12-01T09:00", "end": "2026-12-01T10:00", "title": "Standup"}
check(kit_ahead._same(e1) == ("id", "7", "2026-12-01T09:00", "2026-12-01T10:00", "Standup") and kit_ahead._same({"id": "7", "date": "2026-12-01", "subject": "Mail"}) == ("id", "7", "2026-12-01", "", "Mail")
      and kit_ahead._same({"start": "s", "end": "e", "subject": "Hello", "from": "pat"}) == ("is", "s", "e", "Hello", "pat") and kit_ahead._same({"date": "d", "title": "T", "calendar": "Home"}) == ("is", "d", "", "T", "Home")
      and kit_ahead._same({"id": "", "start": "s"})[0] == "is",
      "what makes two readings the same event or message: its id with when and what, else when, what and who; a start or a date, a title or a subject, a sender or a calendar (an `or` made `and` dropped one of each pair)")
page = kit_ahead._page("calendar", [{"title": "Café ☕ réunion"}], "", "2026-12-01T05:58:00")
check("Café ☕ réunion" in page and "\n {\n  \"title\"" in page, "the page the model reads keeps a title's own letters, one field to a line (ensure_ascii made True wrote escapes; an indent made 2 moved the lines)", page[-200:])
row = {"part": "calendar", "status": "read", "at": "2026-12-01T05:58:00", "took": 1.5, "count": 1}
check(kit_ahead.said(row).startswith("The calendar: read at 05:58:00 in 1.5 s, 1 event") and kit_ahead.said(dict(row, part="mail", count=2)).startswith("The inbox: read at 05:58:00 in 1.5 s, 2 messages"),
      "each part is said by its own name: the calendar's line says calendar and the inbox's inbox (an == made != swapped them)", kit_ahead.said(row))
home, kit = new_kit()
os.environ["KIT_TODAY"] = "2026-12-01"
row = {"part": "calendar", "status": "read", "at": "2026-12-01T05:58:00", "rows": [{"title": "Café réunion"}], "free": ""}
kit_ahead._keep_night(kit, row)
kept = (kit_ahead.night_folder(kit) / "calendar.json").read_text(encoding="utf-8")
os.environ.pop("KIT_TODAY", None)
check("Café réunion" in kept and row.get("from") == "night", "what the night read is kept in its own letters (ensure_ascii made True wrote escapes)", kept[:200])

# ---------------------------------------------------------------- kit_amounts: prices behind the closed folder
print("kit_amounts")
import kit_amounts  # noqa: E402

home, kit = new_kit()
called = []
f = put(kit / "home/expiry.json", [1, 2, 3])
n = kit_amounts.settle(kit, "expiry.json", f, lambda: called.append(1))
check(n == 0 and not called and not kit_amounts.waiting(kit), "a list on disk that isn't a list of rows has no amounts to move, and nothing is saved over it (the mistake that got past here was in a line that could never run: the line is gone)", (n, called))

# ---------------------------------------------------------------- the modules 1.9.8 added, from the second run of mistakes
print("kit_depends")
import datetime  # noqa: E402
import kit_archdocs  # noqa: E402
import kit_depends  # noqa: E402

home, kit, lib = new_kit(library=True)
book = put(kit / "r.md", "# Runbook\n\n1. Restore the Orders database for the Billing service.\n2. Start the Billing service.\n")
st, _given, _w = kit_depends.steps(kit_archdocs.read(str(book)))
check(st[0]["makes"] == ["orders database"] and st[0]["uses"] == ["billing service"], "what a step brings up is the first thing named after its verb; a second name after it is only used (a != made == brought up both)", (st[0]["makes"], st[0]["uses"]))
rc, out, err = run(home, "kit-recovery", "outage", "Orders API", "--days", "1", today="2026-11-30")
check(rc == 0 and "from 07-Dec-2026 to 07-Dec-2026" in out, "a window of one day is allowed, and asked on a Monday the week starts the next Monday, not the day after it (a 1 made 2 refused the day; a 7 made 8 began on Tuesday)", out + err)

home, kit, lib = new_kit(library=True)
steps21 = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one".split()
put(lib / "artifacts/orders-move/plan.md", "# Orders move\n\n| Milestone | Date |\n|---|---|\n" + "".join(f"| Orders API step {w} | 2026-12-08 |\n" for w in steps21))
rc, out, err = run(home, "kit-recovery", "outage", "Orders API", today="2026-12-02")
check(rc == 0 and out.count("Orders API step ") == 20 and "\n  and 1 more (--as-json has them all)\n" in out, "twenty-one dated lines count on it: twenty are shown, and a line says one more (a 20 made 21 left the last out without a word)", out[-500:] + err)

print("kit_disagree")
import kit_disagree  # noqa: E402

check(kit_disagree.hours_in("The desk is staffed 12am to 6am.") == [("00:00-06:00", "00:00-06:00")] and kit_disagree.hours_in("Support runs 12pm to 8pm.") == [("12:00-20:00", "12:00-20:00")],
      "twelve in the morning is midnight, and twelve in the afternoon is noon (a 0 made 1 put midnight at one o'clock)", kit_disagree.hours_in("The desk is staffed 12am to 6am."))

print("kit_covered")
home, kit = new_kit()
src = home / "docs"
put(src / "misc/plan.txt", "A cutover plan about stewardship of the data platform.\n")
put(src / "misc/walk.txt", "Loose thoughts on stewardship from a walk.\n")
put(kit / "library/collections.json", {"version": 1, "collections": [{"name": "misc", "folders": [str(src / "misc")], "rules": [{"match": "*plan*", "tags": ["work"]}]}]})
run(home, "kit-library", "index", "--quiet", KIT_LIBRARY_APP=str(home / "no-app"))
rc, out, err = run(home, "kit-library", "covered", "stewardship", "--json", KIT_LIBRARY_APP=str(home / "no-app"))
by = {r["title"]: r["kind"] for r in json.loads(out)["rows"]} if rc == 0 else {}
check(by == {"plan": "work", "walk": "yours"}, "one document tagged work, in a collection that isn't, is written for work, and its neighbor isn't (an `or` made `and` never looked at a document's own tags)", (by, err))

print("kit_traderule")
import kit_traderule  # noqa: E402

P = lambda t: kit_traderule.parse(t, ())  # noqa: E731


def reads(text):
    """The minute of the day a rule about a time names, or None when Kit can't read it as a rule."""
    try:
        return P(text)["at"]
    except kit_traderule.CantRead:
        return None


check(reads("no trades before 8") == 8 * 60 and reads("nothing after 7") == 19 * 60 and reads("nothing after 11") == 11 * 60 and reads("nothing after 23:30") == 23 * 60 + 30,
      "an hour with no am or pm: eight is the morning, one to seven the afternoon, and 23:30 is a time (a 7 made 8 put eight in the evening; a > made >= refused 23)", (reads("no trades before 8"), reads("nothing after 7"), reads("nothing after 23:30")))
check(reads("nothing after 15:59") == 15 * 60 + 59 and reads("nothing after 15:60") is None and reads("nothing after 23:30") == 23 * 60 + 30 and reads("nothing after 24:10") is None,
      "a minute runs to 59 and an hour to 23, and one past either isn't a time (a > made >= refused the last minute before the close)", (reads("nothing after 15:59"), reads("nothing after 15:60")))
T = lambda close, pnl, open_=None: {"close": int(close[:2]) * 60 + int(close[3:]), "open": (int(open_[:2]) * 60 + int(open_[3:])) if open_ else None, "contract": "X", "pnl": float(pnl), "qty": None, "side": "call", "setup": ""}  # noqa: E731
day = {"date": datetime.date(2026, 11, 23), "trades": [T("09:50", -50, "09:40"), T("10:25", -30, "10:10"), T("10:55", 300, "10:30"), T("11:25", 80, "11:10")], "conditions": ""}
got = [r["verdict"] for r in kit_traderule.judge(P("stop at -80"), day)]
check(got == ["kept", "kept", "stopped", "stopped"], "a day's loss limit is reached when the day is down exactly that much (a <= made < waited for one dollar more)", got)
rep = kit_traderule.run(P("no trades after 10:00"), [{"date": datetime.date(2026, 11, 23), "trades": [T("09:50", 10), T("10:30", -20)], "conditions": ""}])
check(rep["unknown"][0] == 1 and rep["stopped"][0] == 0, "run over the journals with nothing said about open times, a trade with none can't be judged (a False made True took its close for its open without being asked)", rep["unknown"])

print("kit_partsign")
home, kit, lib = new_kit(library=True)
doc = put(lib / "artifacts/pay/Pay IA v0.1.md", "# Pay IA\n\n## Scope\n\nCards.\n\n## Costs\n\nForty a month.\n")
run(home, "kit-signoff", "part", "pay", "Pay IA v0.1.md", "--by", "ARB chair", "--approve-rest", "--write")
rc, out, err = run(home, "kit-signoff", "part", "pay", "Pay IA v0.1.md", "--json")
check(rc == 0 and json.loads(out)["roles"]["ARB chair"]["new"] == [], "as JSON too, a document with every section approved as it is ends with 0 (a 0 made 1 said something was still to do)", (rc, out[:200], err))

print("kit_boardasks")
import kit_boardasks  # noqa: E402

check(kit_boardasks.questions_in("- Why two regions here?\n- Why two?\n") == ["Why two regions here?"], "a question of four words is one; one of two isn't (a 4 made 5 left the four-word one out)")
rc, out, err = run(home, "kit-rehearse", "asked", "add", "Who pays for the second region?", "--date", "20-Dec", today="2026-12-10")
rows = json.loads((lib / "operations/board-questions.json").read_text(encoding="utf-8"))["rows"] if rc == 0 else []
check(rows and rows[-1]["date"] == "2025-12-20", "a day given with no year is the last one that has been, since the board has already asked (True made False dated it ten days from now)", (rows[-1:] if rows else err))
for thing in "queue cache gateway ledger scheduler archive broker registry proxy warehouse mailer indexer vault".split():
    run(home, "kit-rehearse", "asked", "add", f"Who owns the {thing} after go-live?", today="2026-12-10")
rc, out, err = run(home, "kit-rehearse", "asked", today="2026-12-10")
rc2, out2, err2 = run(home, "kit-rehearse", "asked", "--top", "12", today="2026-12-10")
check(rc == 0 and out.count("\n  ") == 14 and rc2 == 0 and out2.count("\n  ") == 12, "the list is every question kept unless you ask for fewer, and asking for twelve gets twelve (1.9.8's first cut gave the whole list for --top 12)", (out.count("\n  "), out2.count("\n  "), err + err2))

for bad in (["x"], [], ["1", "2"]):
    rc, out, err = run(home, "kit-rehearse", "asked", "drop", *bad, today="2026-12-10")
    check(rc in (1, 2) and "Traceback" not in err and "asked drop N" in out + err, f"asked drop {' '.join(bad) or '(nothing)'}: refused with how to ask (an or made and went on to read a number that wasn't one)", (rc, (out + err)[-300:]))

print("kit_roles")
rc, out, err = run(home, "kit-meetload", "roles", "--weeks", "2.5", today="2026-12-10")
check(rc != 0 and "--weeks is a whole number from 1 to 26" in out + err, "weeks are whole (True made False took two and a half)", (rc, out + err))

print("kit_disagree, across documents")
home, kit, lib = new_kit(library=True)
for i in range(10):
    put(lib / f"artifacts/p{i:02d}/ia.md", "# IA\n\n## Recovery\n\nThe RTO is 4 hours.\n")
put(lib / "artifacts/odd/ia.md", "# IA\n\n## Recovery\n\nThe RTO is 8 hours.\n")
rc, out, err = run(home, "kit-precedent", "answers", "RTO")
check(rc == 0 and "  4 hours (10)\n" in out and out.count("\n    artifacts/p") == 8 and "\n    and 2 more\n" in out, "ten documents with one answer: eight are shown, and the line under them says two more (an 8 made 9 said one)", out[-700:] + err)

print("the lines that say how many more")
import kit_still  # noqa: E402

row = {"status": "On Track", "progress": "40%", "finish": "2027-01-30", "key_dates": 1, "folder": "", "last_doc": "", "todo": "", "ticket": "", "blind": []}
rep = {"have": 4, "from": "2026-11-30", "to": "2026-12-21", "snapshots": 4, "open": 9, "weeks": 3, "still": [dict(row, name=f"Project {c}") for c in "ABCDEFGH"], "moved": [], "young": 0}
got = kit_still.lines(rep, brief=True)
check(len([ln for ln in got if "Project " in ln]) == 6 and got[-1] == "[work]   and 2 more: kit-ppmx still", "eight still projects in the weekly review: six are named and the line says two more (a 6 made 7 said one)", got[-2:])
home, kit, lib = new_kit(library=True, queue="# Queue\n\n## Pat\n\n" + "".join(f"- [ ] **Harbour: step {w}** [work]: due 10-Aug-2026 (added 01-Aug-2026)\n" for w in "one two three four five six seven eight nine ten".split())
                         + "\n## Kit\n\n## Waiting on others\n\n## Done\n")
put(lib / "artifacts" / "harbour" / "README.md", "# harbour\n")
rc, out, err = run(home, "kit-project", "quiet", "harbour", today="2026-12-26")
check(rc == 0 and "  Pat (10):\n" in out and out.count("\n    Harbour: step ") == 8 and "\n    and 2 more: todo --for harbour\n" in out, "ten open to-dos for a quiet project: eight are shown and the line says two more (an 8 made 9 said one)", out[:900] + err)

import re  # noqa: E402

reg = json.loads((SHARED / "commands.json").read_text(encoding="utf-8"))
many = [c["name"] for c in reg["commands"] if len((c.get("session") or {}).get("reads") or []) >= 1]
home, kit = new_kit()
for want in (9, 8):                                       # nine of your own rules in the way, then eight
    got, n = [], 0
    for name in many:                                     # an ask rule of yours for whole commands, until it catches exactly WANT reading forms
        k = len(next(c for c in reg["commands"] if c["name"] == name)["session"]["reads"])
        if n + k <= want:
            got.append(f"Bash({name} *)")
            n += k
        if n == want:
            break
    put(home / ".claude" / "settings.json", {"permissions": {"allow": [], "ask": got, "deny": []}})
    rc, out, err = run(home, "kit-permissions", "reading")
    m = re.search(r"Left alone, since a rule of your own asks or denies \((\d+)\):\n((?:  .*\n)+)", out)
    shown = [ln for ln in (m.group(2).splitlines() if m else []) if "(caught by" in ln]
    if not m or int(m.group(1)) != want:
        check(False, f"(setting up: {want} forms caught by your own rules)", (n, got, out[-400:] + err))
    elif want == 9:
        check(len(shown) == 8 and "  and 1 more (--all)\n" in m.group(2), "nine of your own rules in the way: eight are shown, and a line says one more (an 8 made 9 left the ninth out without a word)", m.group(2)[-300:])
    else:
        check(len(shown) == 8 and "more (--all)" not in m.group(2), "eight are all shown, with no line under them", m.group(2)[-300:])

# ---------------------------------------------------------------- kit_opts: a reader that has all it wanted (found by listening to every program: without.py)
print("kit_opts")
import subprocess  # noqa: E402

HEAD = f"import sys\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_opts\nkit_opts.ready()\n"
chatty = put(tmp / "progs" / "kit-chatty", HEAD + "for i in range(200000):\n    print('line', i)\n")
p = subprocess.Popen([py, str(chatty)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
first = p.stdout.readline()
p.stdout.close()                                         # the reader has what it wanted, as `kit-chatty | head -1` would
err = p.stderr.read().decode("utf-8", "replace")
rc = p.wait(timeout=60)
p.stderr.close()
check(first.strip() == b"line 0" and "Traceback" not in err and "Exception ignored" not in err and rc == 0 and err == "",      # it finishes what it was doing, so it's done (1.10; it was stopped before)
      "a command whose reader has gone ends without a word, on Windows too since 1.9.9 (every command printed a traceback: `kit-commands list | head -1`)", (rc, err[-400:]))
for body, name in (("1 / 0\n", "ZeroDivisionError"), ("raise BrokenPipeError(32, 'a pipe to something else')\n", "BrokenPipeError")):
    r = subprocess.run([py, str(put(tmp / "progs" / "kit-other", HEAD + "print('before')\n" + body))], capture_output=True, text=True, timeout=60)
    check(r.returncode == 1 and r.stdout.strip() == "before" and "Traceback" in r.stderr and name in r.stderr,
          f"any other error is still said in full, a {name} with its reader still there included (on Windows too since 1.9.9: it asks the pipe)", r.stderr[-300:])
    check(r.stderr.lstrip().startswith("Traceback") and r.stderr.count("Traceback (most recent call last)") == 1 and "excepthook" not in r.stderr and "TypeError" not in r.stderr,
          f"and it's said once, the way Python says it (1.9.9: 1.9.8 answered every {name} of a command's own with \"'list' object is not callable\" in front of it)", r.stderr[-500:])
TOLD = HEAD.replace("import kit_opts\n", "sys.excepthook = lambda kind, err, tb: print('told of a', kind.__name__)\nimport kit_opts\n")
r = subprocess.run([py, str(put(tmp / "progs" / "kit-told", TOLD + "1 / 0\n"))], capture_output=True, text=True, timeout=60)
check(r.returncode == 1 and r.stdout.strip() == "told of a ZeroDivisionError" and r.stderr == "",
      "whatever said errors before is still the one told of them (1.9.9: the tests' listener is, and in 1.9.8 it never heard that a command had crashed)", (r.returncode, r.stdout, r.stderr[-400:]))

done("1.9.8 mistakes the tests now notice")
