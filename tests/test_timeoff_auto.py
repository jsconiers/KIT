#!/usr/bin/env python3
"""Tests for kit-timeoff auto, the travel and leave auto-pack (1.8.15): what counts as leave (out of office, an
all-day or long event whose title says so, a flight, a Leave word from timeoff.md), what doesn't (declined, holiday
and birthday calendars, a short meeting about leave, a weekend-only stretch), stretches joined across a weekend or a
public holiday, Outlook's next-day end for all-day events, the look-ahead window (TIMEOFF_AUTO_DAYS and --days),
--write makes each pack once (the leave event itself left out of it), --brief (dates only, never the title; a
reminder only when the leave starts within 3 days), and --json. A synthetic calendar file; kitcal isn't called.

  python3 tests/test_timeoff_auto.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-timeoff"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-timeoff-auto-"))
KIT = TMP / "kit"
for d in (KIT / ".install/shared/morning", KIT / "briefs", KIT / "memory/context"):
    d.mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
(KIT / "QUEUE.md").write_text("# Queue\n\n## Alex\n\n- [ ] **Ship the cost model** [work]: due 22-Dec-2026 "
                              "(added 01-Dec-2026)\n\n## Done\n")
(KIT / "memory/context/timeoff.md").write_text("# Time off\n\n- **Delegate:** Sam (deputy architect)\n"
                                               "- **Leave words:** jury duty, offsite retreat\n")
EV = [
    {"id": "v1", "title": "Vacation - Lisbon", "calendar": "Home|iCloud", "start": "2026-12-21", "end": "2026-12-24",
     "all_day": True},
    {"id": "v2", "title": "PTO", "calendar": "Home|iCloud", "start": "2026-12-28", "end": "2027-01-01",
     "all_day": True},
    {"id": "h1", "title": "Christmas Day", "calendar": "US Holidays|Subscribed", "start": "2026-12-25",
     "end": "2026-12-25", "all_day": True},
    {"id": "b1", "title": "Day off for Sam's birthday", "calendar": "Birthdays|Other", "start": "2026-12-14",
     "end": "2026-12-14", "all_day": True},
    {"id": "m1", "title": "Architecture review", "calendar": "Work|Exchange", "start": "2026-12-22T10:00:00",
     "end": "2026-12-22T11:00:00", "all_day": False, "attendees": 6},
    {"id": "f1", "title": "Flight to Dallas DL 1234", "calendar": "Home|iCloud", "start": "2026-12-15T07:00:00",
     "end": "2026-12-15T09:30:00", "all_day": False},
    {"id": "t1", "title": "Travel day", "calendar": "Work|Exchange", "start": "2026-12-12", "end": "2026-12-13",
     "all_day": True},
    {"id": "c1", "title": "Leave planning call", "calendar": "Work|Exchange", "start": "2026-12-16T13:00:00",
     "end": "2026-12-16T13:30:00", "all_day": False},
    {"id": "x1", "title": "PTO", "calendar": "Work|Exchange", "start": "2026-12-17", "end": "2026-12-17",
     "all_day": True, "my_response": "declined"},
]
CAL = TMP / "cal.json"
CAL.write_text(json.dumps(EV))
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONUTF8="1")
ENV.pop("TIMEOFF_AUTO_DAYS", None)


def run(*a, cal=CAL, **extra):
    args = [sys.executable, str(TOOL), "auto", *map(str, a)] + (["--calendar-json", str(cal)] if cal else [])
    r = subprocess.run(args, capture_output=True, text=True, env=dict(ENV, **extra), timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, _ = run("--json")
j = json.loads(out)
got = [(s["start"], s["end"], s["workdays"]) for s in j["stretches"]]
ok(got == [("2026-12-15", "2026-12-15", 1), ("2026-12-21", "2027-01-01", 9)],
   "a flight, and two stretches joined across a weekend and a public holiday", got)
ok(j["window"] == ["2026-12-11", "2026-12-31"], "21 days ahead by default", j["window"])
ok(not any(s["start"] in ("2026-12-12", "2026-12-14", "2026-12-16", "2026-12-17") for s in j["stretches"]),
   "a weekend-only stretch, a birthday calendar, a short meeting, and a declined event don't count")
rc, out, _ = run()
ok("Tue 15-Dec-2026 (1 working day): no pack yet" in out and "Mon 21-Dec-2026 to Fri 01-Jan-2027 (9 working days)"
   in out and "(nothing written; add --write" in out and not list((KIT / "briefs").glob("timeoff-*")),
   "the plain list writes nothing", out)
rc, out, _ = run("--days", "7")
ok("21-Dec" not in out and "15-Dec" in out, "--days narrows the window", out)
rc, out, _ = run(TIMEOFF_AUTO_DAYS="3")
ok("No leave or travel on your calendar from Fri 11-Dec-2026 to Sun 13-Dec-2026" in out, "TIMEOFF_AUTO_DAYS", out)

rc, out, _ = run("--write", "--brief")
lines = out.splitlines()
ok(lines[0] == "Time off" and len(lines) == 3 and all(ln.startswith("[work] Away ") for ln in lines[1:]),
   "the brief's section", out)
ok("Lisbon" not in out and "Vacation" not in out and "PTO" not in out and "Flight" not in out,
   "dates only, never the event's title", out)
ok("Away Mon 21-Dec-2026 to Fri 01-Jan-2027 (9 working days, from your calendar): the time-off pack is ready, "
   "briefs/timeoff-2026-12-21.md: 1 item(s) due while you're away" in out and "1 meeting(s) to decline" in out, "the "
   "new pack, counted", out)
pk = (KIT / "briefs/timeoff-2026-12-21.md").read_text()
ok(pk.startswith("# Time-off pack: Mon 21-Dec-2026 to Fri 01-Jan-2027 (DRAFT)") and "Delegate: Sam (deputy "
   "architect)" in pk and "- Architecture review, 2026-12-22T10:00:00 [work]" in pk, "the pack itself", pk[:600])
ok("Lisbon" not in pk and "PTO" not in pk and "Christmas" not in pk, "the leave and holidays aren't blocks to clear",
   pk)
(KIT / "briefs/timeoff-2026-12-21.md").write_text("my edits\n")
rc, out, _ = run("--write", "--brief", KIT_TODAY="2026-12-12")
ok(out.startswith("Time off\n[work] Away Tue 15-Dec-2026 (1 working day, from your calendar): starts soon; your pack "
                  "is briefs/timeoff-2026-12-15.md") and "21-Dec" not in out, "a pack is made once; a reminder only "
   "within 3 days", out)
ok((KIT / "briefs/timeoff-2026-12-21.md").read_text() == "my edits\n", "your edits to a pack are kept")
rc, out, _ = run("--brief", KIT_TODAY="2026-12-01")
ok(rc == 0 and out == "", "nothing new, nothing to say", out)

EV2 = [{"id": "o1", "title": "Busy", "calendar": "Calendar|Outlook", "start": "2027-01-11", "end": "2027-01-13",
        "all_day": True, "show_as": "out of office"},
       {"id": "o2", "title": "Jury duty", "calendar": "Calendar|Outlook", "start": "2027-01-18T08:00:00",
        "end": "2027-01-18T17:00:00", "all_day": False, "show_as": "busy"},
       {"id": "o3", "title": "Offsite retreat", "calendar": "Calendar|Outlook", "start": "2027-01-25",
        "end": "2027-01-26", "all_day": True, "show_as": "busy"}]
cal2 = TMP / "cal2.json"
cal2.write_text(json.dumps(EV2))
rc, out, _ = run("--json", cal=cal2, KIT_TODAY="2027-01-05")
got = [(s["start"], s["end"]) for s in json.loads(out)["stretches"]]
ok(got == [("2027-01-11", "2027-01-12"), ("2027-01-18", "2027-01-18"), ("2027-01-25", "2027-01-25")],
   "out of office, Leave words, and Outlook's next-day end", got)
bad = TMP / "bad.json"
bad.write_text("{nope")
rc, out, err = run(cal=bad)
ok(rc == 2 and "can't read" in err, "a calendar file that isn't JSON", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-timeoff auto tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
