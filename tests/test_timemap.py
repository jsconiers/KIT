#!/usr/bin/env python3
"""Tests for kit-meetload timemap (1.8.32): last week's meetings and your own blocks matched to the demand register's
open projects (a demand number in the title, the project's name, two of its distinct words, or a rule of yours
first), hours and share per project, what isn't tied to one, priority mismatches, the weekly review's lines (no
meeting titles), and --write's .md and .json (which kit-oneonone status reads). A throwaway Kit and made-up meetings.

  python3 tests/test_timemap.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = REPO / "shared/bin"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if detail:
            print("     " + str(detail)[:2000].replace("\n", "\n     "))


home = pathlib.Path(tempfile.mkdtemp(prefix="kit-timemap-"))
kit = home / "Claude/Agents/kit"
lib = kit / "library"
for d in ("briefs", ".install/shared/morning", "memory/context", "library/demands"):
    (kit / d).mkdir(parents=True, exist_ok=True)
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\n')
(kit / "memory/context/library.md").write_text(f"- **Library root:** `{lib}`\n")
(kit / "memory/context/calendar.md").write_text("- **Working hours and time zone:** 08:00-17:00\n")
(lib / "demands/REGISTER.md").write_text("""# Demand register

| # | Title | Status | Priority | Project | Due |
|---|---|---|---|---|---|
| DMD-101 | Tokenise card numbers at the edge | In progress | High | Payments modernization | 30-Jan-2027 |
| DMD-102 | Settlement file rework | Open | Medium | Payments modernization | |
| DMD-140 | Move the general ledger to the new cluster | Open | Low | Ledger migration | |
| DMD-150 | Retire NTLM on the file servers | Open | High | Identity uplift | |
| DMD-090 | Old printer fleet | Closed | High | Printers | |
""")
(kit / "memory/context/timemap.md").write_text("# Time map\n\n## Rules\n\n- vendor steerco, acme => Ledger migration\n")

# Today is Wednesday 13-Jan-2027; last week is Monday 4-Jan to Sunday 10-Jan.
TODAY = "2027-01-13"


def ev(day, start, end, title, people=3, **kw):
    return dict({"title": title, "start": f"{day}T{start}:00", "end": f"{day}T{end}:00", "attendees": people}, **kw)


cal = [ev("2027-01-04", "09:00", "10:00", "DMD-101 design review"),
       ev("2027-01-05", "13:00", "15:00", "Payments modernization working session"),
       ev("2027-01-06", "10:00", "11:00", "Settlement file rework: sync"),
       ev("2027-01-06", "14:00", "16:00", "Focus: tokenise card numbers", people=0),
       ev("2027-01-07", "09:00", "10:30", "Vendor steerco"),
       ev("2027-01-07", "11:00", "12:00", "Ledger cluster sizing with ACME"),
       ev("2027-01-08", "09:00", "10:00", "All hands"),
       ev("2027-01-08", "13:00", "14:00", "Weekly team sync"),
       ev("2027-01-08", "15:00", "16:00", "Declined thing", my_response="declined"),
       ev("2027-01-12", "09:00", "10:00", "DMD-150 kickoff")]     # this week: not counted for last week
(kit / "cal.json").write_text(json.dumps(cal))


def run(*args, **extra):
    env = dict(os.environ, KIT_DIR=str(kit), HOME=str(home), KIT_TODAY=TODAY, PYTHONUTF8="1", **extra)
    r = subprocess.run([sys.executable, str(BIN / args[0]), *args[1:]], capture_output=True, text=True, timeout=180,
                       env=env, cwd=str(kit))
    return r.returncode, r.stdout, r.stderr


try:
    rc, out, err = run("kit-meetload", "timemap", "--json", str(kit / "cal.json"), "--profile", "work", "--write")
    ok(rc == 0 and "Time by project, week of 04-Jan-2027" in out, "last week by default", (out, err))
    ok("Payments modernization (High): 6h" in out and "3 meetings, 1 block of your own" in out,
       "Payments: a demand number, the project's name, a demand's words, and a focus block of your own", out)
    ok("Ledger migration (Low): 2.5h" in out and "your rule" in out, "your rules map the vendor meetings", out)
    ok("Not tied to a project: 2h" in out and "All hands" in out and "Declined" not in out,
       "what isn't tied to a project, declined meetings left out", out)
    ok("Identity uplift is high priority (High) and got no time" in out and "Printers" not in out,
       "a high-priority open project with no time is flagged; closed demands don't count", out)
    data = json.loads((kit / "briefs/timemap-2027-01-04.json").read_text())
    ok(data["week"] == "04-Jan-2027" and data["projects"][0]["project"] == "Payments modernization"
       and data["projects"][0]["hours"] == 6 and data["unassigned_hours"] == 2,
       "--write saves the .json kit-oneonone status reads", data)
    rc, out, err = run("kit-meetload", "timemap", "brief", "--json", str(kit / "cal.json"), "--profile", "work")
    ok(rc == 0 and out.startswith("Time by project [work]") and "- [work] Week of 04-Jan-2027: Payments modernization 6h"
       in out and "All hands" not in out and "design review" not in out,
       "brief: [work] lines with project names and hours, never meeting titles", out)
    rc, out, err = run("kit-meetload", "timemap", "--json", str(kit / "cal.json"), "--profile", "work", "--week", "this")
    ok(rc == 0 and "Identity uplift (High): 1h" in out, "--week this", out)
    (kit / "memory/context/timemap.md").unlink()
    rc, out, err = run("kit-meetload", "timemap", "--json", str(kit / "cal.json"), "--profile", "work")
    ok("Ledger migration" in out and "Vendor steerco" in out.split("Not tied to a project")[1],
       "without the rule, the steerco isn't guessed", out)

    # The manager status shows where the time went.
    (kit / "QUEUE.md").write_text("# Queue\n\n## Alex Rivera\n\n## Kit\n\n## Waiting on others\n\n## Done\n")
    rc, out, err = run("kit-oneonone", "status", "--print")
    ok("## Where the time went" in out and "Payments modernization 6h" in out, "kit-oneonone status reads the map", out)

    for f in (kit / "briefs").glob("timemap-*"):
        f.unlink()
    rc, out, err = run("kit-meetload", "timemap", "brief", "--auto", "--json", str(kit / "cal.json"))
    ok(rc == 0 and not out and not list((kit / "briefs").glob("timemap-*")), "--auto does nothing with TIMEMAP_BRIEF off",
       (out, err))
    rc, out, err = run("kit-meetload", "timemap", "brief", "--auto", "--json", str(kit / "cal.json"), TIMEMAP_BRIEF="on")
    ok(rc == 0 and "[work] Week of 04-Jan-2027" in out and (kit / "briefs/timemap-2027-01-04.json").exists(),
       "--auto with TIMEMAP_BRIEF on: the work profile's lines, and the map saved", (out, err))
    (lib / "demands/REGISTER.md").write_text("# Demand register\n\nNothing yet.\n")
    rc, out, err = run("kit-meetload", "timemap", "--json", str(kit / "cal.json"), "--profile", "work")
    ok(rc == 1 and "no open demands" in err, "no open demands: says so", (out, err))
    rc, out, err = run("kit-meetload", "timemap", "brief", "--json", str(kit / "cal.json"), "--profile", "work")
    ok(rc == 0 and not out, "brief with no register: nothing", (out, err))
finally:
    shutil.rmtree(home, ignore_errors=True)

print(f"\ntime map tests: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
