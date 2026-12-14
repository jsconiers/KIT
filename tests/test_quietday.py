#!/usr/bin/env python3
"""Tests kit-quietday (the quiet-day brief): what counts as new since the last morning brief, the files it writes,
and the state it keeps. python3 tests/test_quietday.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-quietday"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
B = KIT / "briefs"
B.mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Sam"\nQUIET_DAY_MAX="2"\n')
P = F = 0

QUEUE = """# Queue

## Sam

- [ ] **Renew the garden club form** due 20-Dec-2026
- [ ] **Call the plumber**
- [ ] **Book the dentist** due 09-Dec-2026

## Done

- [x] **Old thing**
"""


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:700])


def run(day, *args):
    env = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=day, PYTHONDONTWRITEBYTECODE="1")
    env.pop("QUIET_DAY_MEETINGS", None)
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env, timeout=60)
    return r


def verdict(day, *extra, delivered=True):
    """The morning run's two calls: check --write before the model, and promote once the brief has gone (1.8.27)."""
    r = run(day, "check", "--write", "--json", *extra)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        return {"error": r.stdout + r.stderr}
    if delivered:
        run(day, "promote")
    return out


(KIT / "QUEUE.md").write_text(QUEUE)
(B / "health.txt").write_text("OK: everything checked\n")
(B / "extra-garden.txt").write_text("Garden club (personal)\nForm due in 9 days\n")
v = verdict("2026-12-11")
ok(v.get("quiet") is False and v["reasons"] == ["no earlier brief to compare with"], "the first run isn't quiet", v)
ok(not (B / "quiet-day.txt").exists(), "no instruction on a day that isn't quiet")
state = KIT / ".install/state/quiet-day.json"
ok(state.exists() and (oct(state.stat().st_mode & 0o777) == "0o600" if os.name == "posix" else True),
   "the state is kept, owner-only")
raw = state.read_text()
ok("plumber" not in raw and "garden" not in raw.lower().replace('"garden"', ""), "the state holds digests, not names",
   raw[:300])

(B / "extra-garden.txt").write_text("Garden club (personal)\nForm due in 8 days\n")       # only a countdown moved
v = verdict("2026-12-12")
ok(v.get("quiet") is True and v["since"] == "2026-12-11", "nothing new: quiet", v)
txt = (B / "quiet-day.txt").read_text()
ok("since the last brief (Fri 11-Dec)" in txt and "at most 2 lines" in txt and "that Sam needs today" in txt
   and "Quiet day: nothing new since Fri 11-Dec" in txt, "the instruction", txt)
ok(oct((B / "quiet-day.txt").stat().st_mode & 0o777) == "0o600" if os.name == "posix" else True,
   "the instruction file is owner-only")
data = json.loads((B / "quiet-day.json").read_text())
ok(data["quiet"] is True and "plumber" not in json.dumps(data).lower(), "quiet-day.json: counts only")

v = verdict("2026-12-12")
ok(v.get("quiet") is True and v["since"] == "2026-12-11", "a second run the same day compares with the day before",
   v)

(KIT / "QUEUE.md").write_text(QUEUE.replace("- [ ] **Call the plumber**\n",
                                            "- [ ] **Call the plumber**\n- [ ] **Return the ladder**\n"))
v = verdict("2026-12-13")
ok(v.get("quiet") is False and "1 to-do(s) added" in v["reasons"], "a to-do added", v)
ok(not (B / "quiet-day.txt").exists(), "the old instruction is removed")

(KIT / "QUEUE.md").write_text(QUEUE)
v = verdict("2026-12-14")
ok(v.get("quiet") is False and "1 to-do(s) finished or removed" in v["reasons"], "a to-do finished", v)

v = verdict("2026-12-15")
ok(v.get("quiet") is True, "back to quiet", v)

v = verdict("2026-12-20")
ok(v.get("quiet") is False and "1 to-do(s) came due" in v["reasons"], "a to-do came due (due on a day since)", v)
v = verdict("2026-12-21")
ok(v.get("quiet") is True, "overdue since the last brief isn't news", v)

(B / "alerts.txt").write_text("Alert: backup hasn't run in 3 days\n")
v = verdict("2026-12-22")
ok(v.get("quiet") is False and "1 open alert(s)" in v["reasons"], "an open alert", v)
(B / "alerts.txt").write_text("")

(B / "health.txt").write_text("OK: everything checked\nWARN: github: no result in 2 days\n")
v = verdict("2026-12-23")
ok(v.get("quiet") is False and "1 new health problem(s)" in v["reasons"], "a new health problem", v)
(B / "health.txt").write_text("OK: everything checked\nWARN: github: no result in 3 days\n")
v = verdict("2026-12-24")
ok(v.get("quiet") is True, "the same health problem a day older isn't new", v)

(B / "extra-garden.txt").write_text("Garden club (personal)\nForm due in 8 days\nNew: the club moved its meeting\n")
v = verdict("2026-12-25")
ok(v.get("quiet") is False and "new lines in garden" in v["reasons"], "a section with a new line", v)
(B / "extra-books.txt").write_text("Books\nReader copies: 2 out\n")
v = verdict("2026-12-26")
ok(v.get("quiet") is False and "new lines in books" in v["reasons"], "a new section", v)

(B / "pending-commitments.md").write_text("| What | Status |\n|---|---|\n| Send the notes | proposed |\n")
v = verdict("2026-12-27")
ok(v.get("quiet") is False and any(r.startswith("more waiting for approval: commitments +1") for r in v["reasons"]),
   "a new proposal", v)
v = verdict("2026-12-28")
ok(v.get("quiet") is True, "the same proposal the next day isn't new", v)

cache = KIT / ".install/cache"
cache.mkdir(parents=True)
events = [{"start": f"2026-12-29T{h:02d}:00:00", "title": f"Meeting {h}"} for h in (9, 11, 14)]
(cache / "calendar-2026-12-29.json").write_text(json.dumps({"saved": "2026-12-29T06:00:00", "covers_from":
                                                            "2026-12-29", "covers_to": "2026-12-30",
                                                            "events": events}))
v = verdict("2026-12-29")
ok(v.get("quiet") is False and "3 meetings today (more than 2)" in v["reasons"], "more meetings than the limit", v)
r = run("2026-12-29", "check")
ok(r.returncode == 0 and r.stdout.startswith(("Quiet:", "Not quiet:")), "the plain check", r.stdout + r.stderr)
before = state.read_text()
verdict("2026-12-30", "--no-save")
ok(state.read_text() == before, "--no-save keeps the state as it was")

# A canceled morning, then a normal one (1.8.27): the canceled run's check never moves the state, so the next brief
# still compares with the last one that went, and what changed in between is still news.
(cache / "calendar-2026-12-29.json").unlink()
verdict("2027-01-04")                                     # a brief that went
(KIT / "QUEUE.md").write_text(QUEUE.replace("- [ ] **Call the plumber**\n",
                                            "- [ ] **Call the plumber**\n- [ ] **Order the filters**\n"))
v = verdict("2027-01-05", delivered=False)                # the run was canceled after its check
ok(v.get("quiet") is False and "1 to-do(s) added" in v["reasons"], "the canceled morning saw the new to-do", v)
ok(json.loads(state.read_text()).get("date") == "2027-01-04", "and left the state at the last brief that went")
v = verdict("2027-01-06")
ok(v.get("quiet") is False and "1 to-do(s) added" in v["reasons"] and v.get("since") == "2027-01-04",
   "the next morning still reports it, compared with the last brief that went", v)
v = verdict("2027-01-07")
ok(v.get("quiet") is True, "and once that brief went, it isn't news again", v)
r = run("2027-01-07", "promote")
ok(r.returncode == 0 and "Nothing to promote" in r.stdout, "promote with no candidate from today changes nothing",
   r.stdout)
for name in ("run.sh", "run.ps1"):
    src = (REPO / ("platform/mac/morning/" if name == "run.sh" else "platform/windows/morning/") / name).read_text()
    ok("kit-quietday" in src and ("promote" in src.split("kit-quietday", 2)[-1] or '"promote"' in src),
       f"{name} promotes the state after a brief goes")
shutil.rmtree(TMP)
print(f"\nquiet-day tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
