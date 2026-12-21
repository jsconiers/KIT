#!/usr/bin/env python3
"""A day that fits (kit-meetload fit, 1.8.42): the to-dos due (today's and the overdue ones) against the day's open
time, and when the day is overfull, a shortlist of what to move, the lowest first: never an overdue one or one marked
(firm), each to the next day with room, a [work] one never to a weekend, nothing to the rest day; and `todo due`, the
command each proposal names. A throwaway Kit with a made-up queue and calendar. python3 tests/test_dayfit.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-dayfit-"))
KIT = TMP / "kit"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:2500])


(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / "briefs").mkdir()
(KIT / "memory/context/calendar.md").write_text("# Calendar\n\n- **Working hours and time zone:** 09:00-17:00, "
                                                "America/New_York\n", encoding="utf-8")
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.write_text('REST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\n', encoding="utf-8")
QUEUE = """# Queue

## Sam

- [ ] **Overdue report** [work]: due 18-Dec-2026 ~1h (added 10-Dec-2026)
- [ ] **Vendor memo** [work]: due 21-Dec-2026 ~2h (added 14-Dec-2026)
  - [ ] the pricing table
- [ ] **Board slides** [work]: due 21-Dec-2026 (firm) ~1.5h (added 14-Dec-2026)
- [ ] **Call the roofer**: due 21-Dec-2026 (added 15-Dec-2026)
- [ ] **Read the contract** [work]: due 21-Dec-2026 ~1h (added 16-Dec-2026)
- [ ] **Plan next week**: due 24-Dec-2026 ~30m (added 16-Dec-2026)
- [ ] **No date yet** (added 16-Dec-2026)
- [x] **Done already**: due 21-Dec-2026 ~3h (added 01-Dec-2026, done 20-Dec-2026)

## Kit

- [ ] **Kit's own item**: due 21-Dec-2026 ~4h (added 15-Dec-2026)
"""
(KIT / "QUEUE.md").write_text(QUEUE, encoding="utf-8")
EVENTS = TMP / "events.json"


def events(extra=()):
    base = [{"title": "Architecture review", "start": "2026-12-21T09:00:00", "end": "2026-12-21T12:00:00",
             "attendees": 6},
            {"title": "Steering", "start": "2026-12-21T13:00:00", "end": "2026-12-21T15:00:00", "attendees": 4},
            {"title": "Declined one", "start": "2026-12-21T15:00:00", "end": "2026-12-21T17:00:00", "attendees": 3,
             "my_response": "declined"}]
    EVENTS.write_text(json.dumps(base + list(extra)), encoding="utf-8")


ENV = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY="2026-12-21", KIT_NOW="2026-12-21T07:00:00",
           PYTHONDONTWRITEBYTECODE="1")
for k in ("DAYFIT_DEFAULT_MIN", "DAYFIT_USABLE_PCT", "REST_DAY"):
    ENV.pop(k, None)


def fit(*args):
    return subprocess.run([sys.executable, str(REPO / "shared/bin/kit-meetload"), "fit", *args, "--json", str(EVENTS),
                           "--profile", "personal"], capture_output=True, text=True, env=ENV, timeout=120)


# -- overfull: what to move, the lowest first ------------------------------------------------------------------------
events()
r = fit("--as-json")
p = json.loads(r.stdout or "{}")
ok(r.returncode == 0 and p.get("load") == 360 and p.get("free") == 180 and p.get("usable") == 135
   and p.get("over") == 225 and p.get("overdue") == 1,
   "6h due (the overdue one included, a done one and Kit's own left out) against 3h open, 75% usable", r.stdout + r.stderr)
moves = [(m["title"], m["to"]) for m in p.get("moves", [])]
ok(moves == [("Read the contract", "2026-12-22"), ("Call the roofer", "2026-12-22"), ("Vendor memo", "2026-12-22")],
   "the lowest first, to the next day with room; never the overdue one or the one marked (firm)", moves)
ok(p.get("after") == 15, "and it says how much is left over even then", p)
r = fit()
ok("A day that fits, Mon 21-Dec-2026:" in r.stdout and "3h 45m too much" in r.stdout
   and "**Read the contract** [work] (1h) to Tue 22-Dec (todo due 5 22-Dec)" in r.stdout
   and "**Call the roofer** (30m, estimated) to Tue 22-Dec (todo due 4 22-Dec)" in r.stdout
   and "Even then it's 15m over: the overdue items alone need 1h" in r.stdout
   and "1 of the to-dos have no estimate" in r.stdout and "Nothing is moved until you say" in r.stdout,
   "the report: the load, each move with the todo command, what's still over", r.stdout + r.stderr)
r = fit("brief")
ok(r.stdout.startswith("A day that fits\n- Mon 21-Dec has 6h of to-dos due (5, 1 of them overdue)"),
   "the morning brief's section", r.stdout)

# -- the next days are taken: a [work] one never to the weekend, nothing to the rest day -----------------------------
events([{"title": "Conference", "start": "2026-12-22T00:00:00", "end": "2026-12-26T00:00:00", "attendees": 0}])
p = json.loads(fit("--as-json").stdout or "{}")
moves = [(m["title"], m["to"]) for m in p.get("moves", [])]
ok(moves == [("Read the contract", "2026-12-28"), ("Call the roofer", "2026-12-27"), ("Vendor memo", "2026-12-28")],
   "with Tue to Fri away: the personal one to Sunday, the work ones to Monday, nothing on the rest day", moves)

# -- a day that fits says nothing in the brief ------------------------------------------------------------------------
EVENTS.write_text("[]", encoding="utf-8")
CONFIG.write_text(CONFIG.read_text() + 'DAYFIT_USABLE_PCT="100"\n', encoding="utf-8")
r = fit("brief")
ok(r.returncode == 0 and r.stdout == "", "a day that fits: no section in the brief", r.stdout)
r = fit()
ok("it fits." in r.stdout, "and the report says so", r.stdout)
ENV["KIT_TODAY"] = "2026-12-17"
ENV["KIT_NOW"] = "2026-12-17T07:00:00"
r = fit("brief")
ok(r.stdout == "" and fit().stdout.startswith("Nothing of yours is due Thu 17-Dec"), "nothing due: nothing to say")
ENV["KIT_TODAY"], ENV["KIT_NOW"] = "2026-12-21", "2026-12-21T15:30:00"
p = json.loads(fit("--as-json").stdout or "{}")
ok(p.get("free") == 90, "today, from now on: what's left of the day", p)

# -- todo due: the move each proposal names ----------------------------------------------------------------------------
r = subprocess.run([sys.executable, str(REPO / "shared/bin/todo"), "due", "5", "22-Dec-2026"], capture_output=True,
                   text=True, env=ENV, timeout=60)
q = (KIT / "QUEUE.md").read_text(encoding="utf-8")
ok(r.returncode == 0 and "- [ ] **Read the contract** [work]: due 22-Dec-2026 ~1h (added 16-Dec-2026, updated" in q,
   "todo due replaces the item's due date and stamps it", r.stdout + r.stderr + q)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/todo"), "due", "7", "28-Dec-2026"], capture_output=True,
                   text=True, env=ENV, timeout=60)
q = (KIT / "QUEUE.md").read_text(encoding="utf-8")
ok(r.returncode == 0 and "- [ ] **No date yet**: due 28-Dec-2026 (added 16-Dec-2026, updated" in q,
   "and gives one to an item that had none", q)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/todo"), "due", "2", "someday"], capture_output=True,
                   text=True, env=ENV, timeout=60)
ok(r.returncode != 0 and "isn't a date" in r.stderr, "a word that isn't a date changes nothing", r.stderr)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nday fit tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
