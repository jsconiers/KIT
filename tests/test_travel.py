#!/usr/bin/env python3
"""kit-meetload travel (1.8.41): back-to-back appointments in different places, flagged with the drive between them
and how short the gap is, and a proposal (join the second remotely, start it later, or leave the first earlier),
before anything is changed. The drives come from memory/context/places.md; an online event needs no drive; a place
that isn't named is counted, not guessed; the brief's lines carry times and places, never titles; --draft writes a
note to send yourself; nothing on the calendar changes. Invented places and events only.

Run: python3 tests/test_travel.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-meetload"
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-travel-"))
kit = tmp / "kit"
(kit / "memory/context").mkdir(parents=True)
(kit / ".install/shared/morning").mkdir(parents=True)
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Sam"\n')
events = tmp / "events.json"


def ev(title, start, end, location="", **kw):
    return dict({"title": title, "start": f"2026-12-22T{start}:00", "end": f"2026-12-22T{end}:00",
                 "location": location, "all_day": False, "attendees": 2}, **kw)


def run(*args):
    env = dict(os.environ, KIT_DIR=str(kit), KIT_TODAY="2026-12-22", HOME=str(tmp))
    r = subprocess.run([sys.executable, str(TOOL), "travel", *args], capture_output=True, text=True, env=env,
                       timeout=60)
    return r.returncode, r.stdout + r.stderr


events.write_text(json.dumps([ev("Budget review", "09:00", "10:00", "Office, 100 Main St")]))
rc, out = run("--json", str(events), "--from", "2026-12-22")
check(rc == 1 and "no places or drives" in out and "places.md" in out, "no places named: it says where they go", out)
rc, out = run("brief", "--json", str(events))
check(rc == 0 and out == "", "and the brief says nothing", out)

(kit / "memory/context/places.md").write_text("""# Places

## Places
- Office: office, 100 Main St
- Riverside church: Riverside, 12 River Rd
- Hospital: Memorial, hospital (visits)

## Drives
- Office to Riverside church: 55
- Office to Hospital: 25 (the back way)
- Riverside church - Hospital: 70
""")
events.write_text(json.dumps([
    ev("Budget review", "09:00", "10:00", "Office, 100 Main St"),
    ev("Deacons meeting", "10:30", "11:30", "Riverside Church, 12 River Rd"),     # 30 min gap, 55 + 10 needed
    ev("Lunch", "11:30", "12:30", "Riverside church hall"),                       # same place: fine
    ev("Pastoral visit", "13:00", "14:00", "Memorial Hospital, room 4"),           # 30 min gap, 70 + 10 needed
    ev("Vendor call", "14:00", "14:30", "https://example.com/meet/123"),           # online: no drive
    ev("Staff meeting", "15:10", "15:40", "Office"),                               # 40 min free after the call: fine
    ev("Dentist", "16:00", "17:00", "Elm Street Dental"),                          # a place not named
    ev("Team offsite", "09:00", "17:00", "Office", all_day=True),                   # all-day: never counts
    ev("Declined thing", "15:30", "16:00", "Riverside", my_response="declined"),
]))
rc, out = run("--json", str(events), "--from", "2026-12-22", "--days", "1")
check(rc == 0 and "Budget review (Office, ends 10:00) then Deacons meeting (Riverside church, 10:30): a 55-min drive "
      "(with the buffer, 65), 30 min between: 35 min short" in out, "a tight move between two places, with the drive",
      out)
check("Lunch (Riverside church, ends 12:30) then Pastoral visit (Hospital, 13:00): a 70-min drive" in out
      and "50 min short" in out, "a drive given either way round", out)
check("join Deacons meeting remotely, if it allows; or start Deacons meeting at 11:05; or leave Budget review at 09:25"
      in out and "Change nothing until you've asked" in out, "the proposals: remote, later, or earlier", out)
check("Vendor call" not in out and "Staff meeting" not in out and "Team offsite" not in out
      and "Declined thing" not in out, "online, all-day, and declined events need no drive", out)
check("1 appointment(s) at a place not named in places.md" in out, "a place not named is counted, not guessed", out)
rc, out = run("brief", "--json", str(events), "--days", "1")
check(out.startswith("Travel between appointments\n- Tue 22-Dec: 10:00 at Office to 10:30 at Riverside church")
      and "start it at 11:05" in out and "Deacons" not in out and "Budget" not in out,
      "the brief: times and places, never titles", out)
rc, out = run("--json", str(events), "--days", "1", "--as-json")
j = json.loads(out)
check([(h["from"], h["to"], h["short"]) for h in j["hops"]] == [("Office", "Riverside church", 35),
                                                                  ("Riverside church", "Hospital", 50)]
      and j["unknown_places"] == 1, "--as-json", out)
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Sam"\nTRAVEL_BUFFER_MIN="0"\n')
rc, out = run("--json", str(events), "--days", "1")
check("25 min short" in out and "(with the buffer, 55)" in out, "TRAVEL_BUFFER_MIN", out)
before = events.read_text()
rc, out = run("--json", str(events), "--days", "1", "--draft")
drafts = sorted((kit / "briefs/drafts").glob("travel-2026-12-22-*.md"))
check(len(drafts) == 2 and "could we start at 10:55" in drafts[0].read_text()
      and "Kit never sends this" in drafts[0].read_text(), "--draft: a note to send yourself", out)
# 1.8.44 (R10): a note you changed is never written over, whatever its place in the list
mine = drafts[0]
mine.write_text(mine.read_text() + "MYEDIT\n")
rc, out = run("--json", str(events), "--days", "1", "--draft")
names = sorted(p.name for p in (kit / "briefs/drafts").glob("travel-*.md"))
check("MYEDIT" in mine.read_text() and len(names) == 3 and mine.name.replace(".md", "-2.md") in names,
      "made again: yours stays, and the new one goes beside it", names)
rc, out = run("--json", str(events), "--days", "1", "--draft")
check(sorted(p.name for p in (kit / "briefs/drafts").glob("travel-*.md")) == names, "and again: no pile of copies")
check(events.read_text() == before, "the calendar is never changed")

# 1.8.46 (R22): a call between two places doesn't move you, and uses up the drive's time
def hops(*evs):
    events.write_text(json.dumps(list(evs)))
    return json.loads(run("--json", str(events), "--days", "1", "--as-json")[1])["hops"]


a, b = ev("One", "09:00", "10:00", "Office"), ev("Two", "10:15", "11:00", "Riverside church")
zoom = ev("Call", "10:00", "10:15", "https://example.com/zoom")
one, two = hops(a, b), hops(a, zoom, b)
check(len(one) == len(two) == 1 and two[0]["taken"] == 15 and two[0]["short"] == one[0]["short"] + 15,
      "a call in the gap: the warning stays, and says more", (one, two))
late = ev("Two", "11:10", "12:00", "Riverside church")
check(not hops(a, late) and len(hops(a, ev("Call", "10:10", "10:40", "Zoom"), ev("Call 2", "10:30", "10:50", "Zoom"),
                                     late)) == 1, "enough time, until two calls take it")
check(hops(a, ev("Somewhere", "10:00", "10:15", "Elm Street"), b)[0]["taken"] == 15, "a place not named: the same")
check(not hops(a, zoom, ev("Back", "10:15", "11:00", "Office")), "a call, then the same place: nothing")

shutil.rmtree(tmp, ignore_errors=True)
print()
print("travel tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
