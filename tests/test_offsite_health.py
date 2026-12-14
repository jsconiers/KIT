#!/usr/bin/env python3
"""The health check's off-computer backup line goes by the newest copy's own date (1.8.27). The copying can run every
day and copy nothing new when no new backup has been made; before, the line stayed green because it went by when the
copying last ran. Now three days with no new local backup is a warning, and so are copying that stopped and a weekly
recheck of a copy against its original that's overdue. An older status file (no newest_made) reads as before.
Synthetic status files in a throwaway home; nothing real is touched.

  python3 tests/test_offsite_health.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print(f"ok   {name}")
    else:
        F += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-offsite-health-"))
LOGS = TMP / "Claude/Agents/kit/.install/logs"
LOGS.mkdir(parents=True)
PROBE = ("import sys, json; sys.path.insert(0, sys.argv[1]); import doctor; doctor.results.clear(); "
         "doctor.check_offsite(); print(json.dumps(doctor.results))")


def line(status):
    (LOGS / "backup-offsite.json").write_text(json.dumps(status))
    env = dict(os.environ, HOME=str(TMP), USERPROFILE=str(TMP))
    r = subprocess.run([sys.executable, "-c", PROBE, str(REPO / "shared")], capture_output=True, text=True, env=env,
                       timeout=60)
    rows = json.loads(r.stdout) if r.stdout.strip() else []
    return rows[0] if rows else (None, None, r.stderr[-300:])


now = dt.datetime.now()
iso = lambda d: d.isoformat(timespec="seconds")  # noqa: E731
newest = "kit-backup-{:%Y%m%d-%H%M%S}.tar.gz.enc"
today = now.date().isoformat()

lvl, _, detail = line({"last_ok": iso(now), "newest": newest.format(now), "copies": 7})
ok(lvl == "ok", "an older status file with a recent run reads as before", detail)
three = now - dt.timedelta(days=3, hours=1)
lvl, _, detail = line({"last_ok": iso(now), "newest": newest.format(three), "newest_made": iso(three), "copies": 7,
                       "copied_this_run": 0, "verified": today, "verified_copy": newest.format(three)})
ok(lvl == "warn" and "is 3 days old" in detail and "no newer backup" in detail,
   "three days with no new local backup: a warning, though the copying ran today", detail)
lvl, _, detail = line({"last_ok": iso(now - dt.timedelta(days=4)), "newest": newest.format(now),
                       "newest_made": iso(now - dt.timedelta(days=4)), "copies": 7, "verified": today})
ok(lvl == "warn" and "hasn't worked for 4 days" in detail, "copying that stopped: a warning", detail)
lvl, _, detail = line({"last_ok": iso(now), "newest": newest.format(now), "newest_made": iso(now), "copies": 7,
                       "verified": (now.date() - dt.timedelta(days=20)).isoformat()})
ok(lvl == "warn" and "checked against its original" in detail, "a weekly recheck overdue: a warning", detail)
lvl, _, detail = line({"last_ok": iso(now), "newest": newest.format(now), "newest_made": iso(now), "copies": 7,
                       "verified": "", "verified_copy": ""})
ok(lvl == "warn" and "checked against its original" in detail, "no recheck yet: a warning", detail)
lvl, _, detail = line({"last_ok": iso(now), "newest": newest.format(now), "newest_made": iso(now), "copies": 7,
                       "verified": today, "repaired": "kit-backup-20261201-123000.tar.gz.enc"})
ok(lvl == "ok" and "copied again" in detail, "all well, naming a copy that was copied again", detail)
(LOGS / "backup-offsite.json").write_text("{not json")
env = dict(os.environ, HOME=str(TMP), USERPROFILE=str(TMP))
r = subprocess.run([sys.executable, "-c", PROBE, str(REPO / "shared")], capture_output=True, text=True, env=env,
                   timeout=60)
ok("can't be read" in r.stdout, "a status file that can't be read: a warning", r.stdout)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\noffsite health tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
