#!/usr/bin/env python3
"""Tests for kit-upkeep, the home upkeep calendar: the starter list, intervals and seasonal months, done (by number or
words), add, the due list, to-dos added once and merged, a checked-off to-do counting as done, the brief's one line,
and the morning runs' hook (UPKEEP, off by default) in run.sh and run.ps1. Synthetic Kit folder.

  python3 tests/test_upkeep.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-upkeep"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-upkeep-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
(KIT / "QUEUE.md").write_text("# Queue\n\n## You\n\n## Kit\n\n## Done\n")


def run(*args, today="2026-12-10"):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, HOME=str(TMP)))
    return r.returncode, r.stdout + r.stderr


code, out = run()
ok(code == 0 and "kit-upkeep init" in out, "no list: says how to start one", out)
code, out = run("init")
ok(code == 0 and (KIT / "upkeep.md").exists() and "12 tasks" in out, "init writes the starter list", out)
code, out = run("init")
ok(code == 1 and "already there" in out, "init never overwrites", out)
code, out = run()
ok(code == 0 and "DUE" in out and "Replace the HVAC filter" in out and "never recorded" in out,
   "never-done tasks are due now", out[:600])
ok("Replace the smoke and CO alarm batteries (each Nov" in out, "a seasonal task shows its months", out)
code, out = run("done", "hvac", "--date", "2026-12-01")
ok(code == 0 and "next due 01-Mar-2027" in out, "done by words: 90 days later", out)
code, out = run("done", "2")
ok(code == 0 and "next due 10-Jan-2027" in out, "done by number: a month later", out)
code, out = run("done", "clean")
ok(code == 1 and "tasks match" in out, "ambiguous words are refused", out)
code, out = run("done", "gutters")
ok(code == 0 and "next due 01-Apr-2027" in out, "a seasonal task's next month after it's done", out)
code, out = run("add", "Reseal the deck", "--every", "2 years", "--months", "May", "--notes", "Clear sealer")
ok(code == 0 and "| Reseal the deck | 2 years | May |" in (KIT / "upkeep.md").read_text(), "add a task", out)
code, out = run("add", "Bad", "--every", "sometimes")
ok(code == 1 and "number of days" in out, "a bad interval is refused", out)
code, out = run("due", "--brief")
ok(code == 0 and out.startswith("Home upkeep (personal): ") and "Replace the HVAC filter" not in out,
   "the brief's one line, without what's done", out)
code, out = run("due", "--todos")
q = (KIT / "QUEUE.md").read_text()
ok(code == 0 and "Clean the dryer vent (home upkeep)" in q and "Replace the HVAC filter" not in q,
   "--todos adds the due tasks to the to-do list", q[:800])
before = q.count("(home upkeep)")
run("due", "--todos")
ok((KIT / "QUEUE.md").read_text().count("(home upkeep)") == before, "--todos again doesn't add duplicates")
q = (KIT / "QUEUE.md").read_text()
q = q.replace("- [ ] **Clean the dryer vent (home upkeep)**", "- [x] **Clean the dryer vent (home upkeep)**: You, done "
              "09-Dec-2026\n- [ ] **old**", 1)
(KIT / "QUEUE.md").write_text(q)
code, out = run()
ok("| Clean the dryer vent | 1 year |  | 2026-12-09 |" in (KIT / "upkeep.md").read_text(),
   "a checked-off to-do counts as done", (KIT / "upkeep.md").read_text()[:900])
code, out = run(today="2027-11-02")
ok("Replace the smoke and CO alarm batteries" in out and "DUE" in out, "the seasonal task comes due in its month", out)
sh = (REPO / "platform/mac/morning/run.sh").read_text()
ps = (REPO / "platform/windows/morning/run.ps1").read_text()
sys.path.insert(0, str(REPO / "shared"))
import kit_producers as kp  # noqa: E402  (both runners start the brief's sections from this one table; 1.9.0)
p = kp.BY_NAME["upkeep"]
ok(p.run == ["kit-upkeep", "due", "--brief"] and p.switch == ("UPKEEP", "off") and kp.command(p, "morning", False, None)[-1] == "--todos"
   and "--todos" not in kp.command(p, "morning", True, None), "the morning run's part: off by default, and a test run adds no to-dos")
ok('kit-briefprep" sections' in sh and '"sections"' in ps, "both runners use the table")
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-upkeep tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
