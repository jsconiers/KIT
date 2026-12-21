#!/usr/bin/env python3
"""Tests for kit-selftest (1.8.33): runs a folder of tests (Python and shell), records passed and failed with each
failure's last lines kept owner-only, a run of some tests kept apart from the full one, the timed tests run alone,
the brief's one line (all passed, which failed, not run lately, off), the scheduled call skipped while paused, and
the launchd template's schedule.

  python3 tests/test_selftest.py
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
TOOL = REPO / "shared/bin/kit-selftest"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-selftest-"))
KIT = T / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
DIR = T / "tests"
DIR.mkdir()
(DIR / "test_good.py").write_text("print('good tests: 3 passed, 0 failed')\n")
(DIR / "test_bad.py").write_text("import sys\nprint('line one')\nprint('bad tests: 1 passed, 2 failed')\nsys.exit(1)\n")
(DIR / "test_shell.sh").write_text("#!/bin/bash\necho 'shell tests: 4 passed, 0 failed'\n")
(DIR / "test_usage_limit.py").write_text("print('timed: ok')\n")   # one of the timed tests: runs alone, after
(DIR / "helper.py").write_text("raise SystemExit(5)\n")              # not a test
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_SELFTEST_DIR=str(DIR))
for k in ("SELFTEST", "SELFTEST_STALE_HOURS"):
    ENV.pop(k, None)


def st(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=dict(ENV, **env),
                       timeout=120)
    return r.returncode, r.stdout + r.stderr


try:
    code, out = st("brief")
    ok("no run yet" in out, "the brief says when there's been no run", out)

    code, out = st("run")
    rec = json.loads((KIT / ".install/logs/selftest.json").read_text())
    ok(code == 1 and rec["total"] == 4 and rec["passed"] == 3 and [f["name"] for f in rec["failed"]] == ["test_bad.py"],
       "a run: four tests, one failed (exit 1), the helper isn't a test", (out, rec))
    ok(out.index("test_usage_limit.py") > out.index("test_shell.sh"), "the timed tests run alone, after the rest", out)
    kept = KIT / ".install/logs/selftest-failures/test_bad.py.txt"
    ok(kept.exists() and "bad tests: 1 passed, 2 failed" in kept.read_text()
       and oct(kept.stat().st_mode & 0o777) == "0o600", "a failure's last lines are kept, owner-only", kept)
    ok(rec["failed"][0]["summary"] == "bad tests: 1 passed, 2 failed", "with its last line as the summary", rec)
    log = (KIT / ".install/logs/selftest.log").read_text()
    ok("3 of 4 passed; failed: test_bad.py" in log, "a line in the log", log)

    code, out = st("brief")
    ok("Self-test: 1 of 4 failed" in out and "test_bad.py" in out and "kit-selftest show" in out,
       "the brief's line names what failed", out)
    code, out = st("show", "test_bad.py")
    ok("bad tests: 1 passed, 2 failed" in out and "line one" in out, "show gives a failure's lines", out)
    code, out = st("status")
    ok(code == 1 and "3 of 4 passed" in out and "test_bad.py" in out, "status", out)

    (DIR / "test_bad.py").write_text("print('bad tests: fixed')\n")
    code, out = st("run", "--only", "test_bad")
    rec2 = json.loads((KIT / ".install/logs/selftest.json").read_text())
    ok(code == 0 and rec2 == rec and (KIT / ".install/logs/selftest-partial.json").exists(),
       "a run of some tests is kept apart from the full one", (out, rec2))
    code, out = st("show", "test_bad.py")
    ok(kept.exists() and "bad tests: 1 passed, 2 failed" in out,
       "and its passing run leaves the full run's failure lines for show (1.8.40)", out)
    code, out = st("run", "--only", "test_shell")
    code, out = st("show")
    ok("bad tests: 1 passed, 2 failed" in out, "two selective runs later, show still has them", out)

    code, out = st("run", "--quiet")
    ok(code == 0 and "4 of 4 passed" in out and "ok   test_good" not in out
       and not list((KIT / ".install/logs/selftest-failures").glob("*.txt")),
       "every test passes: exit 0, quiet, old failures cleared", out)
    code, out = st("brief")
    ok(out.startswith("Self-test: all 4 tests passed"), "the brief's green line", out)

    rec = json.loads((KIT / ".install/logs/selftest.json").read_text())
    rec["started"] = (dt.datetime.now() - dt.timedelta(hours=50)).replace(microsecond=0).isoformat()
    (KIT / ".install/logs/selftest.json").write_text(json.dumps(rec))
    code, out = st("brief")
    ok("no run since" in out, "a run older than 36 hours is called out", out)
    code, out = st("brief", SELFTEST="off")
    ok(out == "", "SELFTEST off: nothing in the brief", out)

    (KIT / ".install/PAUSED").write_text("paused for a test\n")
    before = (KIT / ".install/logs/selftest.json").read_text()
    code, out = st("run", "--scheduled")
    ok(code == 0 and "paused" in out and (KIT / ".install/logs/selftest.json").read_text() == before,
       "the scheduled call is skipped while Kit is paused", out)
    (KIT / ".install/PAUSED").unlink()

    (DIR / "test_slow.py").write_text("import time\ntime.sleep(30)\n")
    code, out = st("run", "--timeout", "2", "--quiet")
    rec = json.loads((KIT / ".install/logs/selftest.json").read_text())
    ok(code == 1 and any(f["name"] == "test_slow.py" and f["status"] == "timed out" for f in rec["failed"]),
       "a test past its time limit counts as failed (timed out)", rec)

    tpl = (REPO / "platform/mac/morning/com.USER.kit.selftest.plist.template").read_text()
    pl = plistlib.loads(tpl.replace("{{USER}}", "alex").replace("{{HOME}}", "/Users/alex").encode())
    ok(pl["Label"] == "com.alex.kit.selftest" and pl["StartCalendarInterval"] == {"Hour": 2, "Minute": 30}
       and "kit-selftest" in pl["ProgramArguments"][-1] and "--scheduled" in pl["ProgramArguments"][-1],
       "the launchd job: 02:30, the scheduled call", pl)
    reg = (REPO / "platform/windows/morning/register-tasks.ps1").read_text()
    ok('"Kit Self-Test"' in reg and "kit-selftest" in reg and "2:30am" in reg, "and the Windows task")
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-selftest tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
