#!/usr/bin/env python3
"""kit-sync-doctor (1.8.41): the to-do sync's failures grouped by cause, with the fix proposed, and the titles never
printed; `scrub` takes the titles out of failures logged before 1.8.41; `brief` speaks only after 3 failures in a week;
and the sync itself logs a timeout as the app and the step, never the command and its titles (Reminders' JXA and
Outlook's AppleScript alike), with SYNC_TIMEOUT for the wait. Invented to-dos only.

Run: python3 tests/test_sync_doctor.py
"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-sync-doctor"
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-syncdoc-"))
kit = tmp / "kit"
logs = kit / ".install/logs"
logs.mkdir(parents=True)
now = dt.datetime.now().replace(second=0, microsecond=0)


def at(days, hour):
    """DAYS ago at HOUR:07, never in the last half hour or later: a run just after midnight would otherwise log
    today's 01:07 failure in the future, after the last clean run."""
    t = (now - dt.timedelta(days=days)).replace(hour=hour, minute=7)
    if t > now - dt.timedelta(minutes=30):
        t -= dt.timedelta(days=1)
    return t.strftime("%Y-%m-%d %H:%M")


MIRROR = ("sync failed: sync (apple): Command '['/usr/bin/osascript', '-l', 'JavaScript', '-', '[{\"title\": "
          "\"SECRETTITLE renew the passport\", \"due\": null}, {\"title\": \"SECRETTITLE call the roofer\", \"due\": "
          "\"2026-10-30\"}]', 'Kit: Sam']' timed out after 120 seconds")
INBOX = "sync failed: sync (apple): Command '['/usr/bin/osascript', '-l', 'JavaScript', '-', 'Kit Inbox']' timed out after 120 seconds"
lines = [f"{at(30, 9)} {MIRROR}"]                                   # an old one: outside the 7 days
lines += [f"{at(d, h)} {MIRROR}" for d, h in ((5, 23), (4, 23), (3, 0), (2, 23))]
lines += [f"{at(1, 6)} {INBOX}"]
lines += [f"{at(1, 23)} sync failed: sync (apple): execution error: Error: Error: Application isn't running. (-600)"]
lines += [f"{at(0, 1)} sync failed: personal (apple): Reminders didn't answer within 120 seconds "
          f"(mirroring 41 to-do(s) to Kit: Sam)"]
lines += [f"{at(0, 2)} added for Sam: SECRETTITLE a normal change line"]
(logs / "sync.log").write_text("\n".join(lines) + "\n")
(logs / "sync.err").write_text(MIRROR + "\n")
(logs / "sync.ok").write_text((now - dt.timedelta(minutes=10)).isoformat(timespec="seconds") + "\n")


def run(*args):
    env = dict(os.environ, KIT_DIR=str(kit))
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout + r.stderr


rc, out = run()
check(rc == 0 and "7 failure(s) in the last 7 days" in out, "the week's failures, the old one left out", out)
check("5 x the app didn't answer in time (Reminders, mirroring the to-dos to Kit: Sam)" in out,
      "grouped by cause and step: the mirror's timeouts together, old and new logging alike", out)
check("1 x the app didn't answer in time (Reminders, reading Kit Inbox)" in out
      and "1 x the app wasn't running (Reminders, the sync)" in out, "the inbox read and the app not running apart", out)
check("Raise SYNC_TIMEOUT" in out and "(41 of them at the most)" in out and "REMINDERS_BACKEND" in out,
      "the mirror's fix: the wait, fewer to-dos, or Outlook", out)
check("Nothing to fix if it's rare" in out, "a one-off app not running: nothing to fix", out)
check("mostly around" in out and "23:00" in out, "the hours they fall in", out)
check("Most came at night" in out and "Power Nap" in out, "mostly at night: the Mac's own wake-ups named", out)
check("Last clean run:" in out and "clean since the last failure" in out, "and whether it's clean now", out)
check("SECRETTITLE" not in out, "no to-do title is ever printed", out)
check("6 failure line(s) logged before 1.8.41 carry your to-dos' titles" in out, "it counts the lines that carry them",
      out)
rc, out = run("--all", "--json")
j = json.loads(out)
check(j["failures"] == 8 and j["groups"][0]["count"] == 6 and j["lines_with_titles"] == 6,
      "--all: every failure logged", out[:400])
rc, out = run("brief")
check(out.startswith("To-do sync\n- 7 failure(s) this week, 5 of them the app didn't answer in time"),
      "the weekly brief's line after 3 or more", out)
(logs / "sync.log").write_text(f"{at(1, 6)} {INBOX}\n")
rc, out = run("brief")
check(rc == 0 and out == "", "fewer than 3 in a week: the brief says nothing", out)

# scrub: the titles out of the old lines, the rest kept, the logs before kept as .prev
(logs / "sync.log").write_text("\n".join(lines) + "\n")
before = (logs / "sync.log").read_text()
rc, out = run("scrub")
check("would take the to-do titles out of 6 failure line(s)" in out and (logs / "sync.log").read_text() == before,
      "scrub without --yes changes nothing", out)
rc, out = run("scrub", "--yes")
after = (logs / "sync.log").read_text()
check(rc == 0 and "SECRETTITLE" not in after.replace("SECRETTITLE a normal change line", "")
      and "sync (apple): Reminders didn't answer within 120 seconds (mirroring 2 to-do(s) to Kit: Sam)" in after
      and INBOX in after, "scrub --yes: the step and the error stay, as the sync logs them now; no title, no change",
      after)
check("SECRETTITLE a normal change line" in after and "SECRETTITLE" not in (logs / "sync.err").read_text()
      and (logs / "sync.log.prev").read_text() == before, "other lines untouched; sync.err too; the .prev kept")
rc, out = run()
check("5 x the app didn't answer in time (Reminders, mirroring the to-dos to Kit: Sam)" in out,
      "the scrubbed log still groups the same", out)
rc, out = run("scrub", "--yes")
check("nothing to scrub" in out, "scrub again: nothing left", out)


# The sync logs a timeout without the command: Reminders (JXA) and Outlook (AppleScript).
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


home = tmp / "home"
(home / "Claude/Agents/kit/.install/shared/morning").mkdir(parents=True)
(home / "Claude/Agents/kit/.install/shared/morning/config").write_text('OWNER_NAME="Sam"\nSYNC_TIMEOUT="45"\n')
(home / "Claude/Agents/kit/QUEUE.md").write_text("# Queue\n\n## Sam\n\n## Done\n")
(home / "Claude/Agents/kit/.install/shared/bin").mkdir(parents=True)
shutil.copy(REPO / "shared/bin/todo", home / "Claude/Agents/kit/.install/shared/bin/todo")
shutil.copy(REPO / "shared/kit_queue.py", home / "Claude/Agents/kit/.install/shared/kit_queue.py")
kitbase.base(home / "Claude/Agents/kit/.install/shared")
os.environ["HOME"] = str(home)
real_run = subprocess.run
seen = {}


def fake_run(cmd, **kw):
    seen["timeout"] = kw.get("timeout")
    raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))


rs = load("reminders_sync_t", REPO / "shared/reminders_sync.py")
rs.subprocess.run = fake_run
try:
    rs.AppleRemindersBackend().mirror([{"title": "SECRETTITLE one", "due": None}], "Kit: Sam")
    msg = ""
except RuntimeError as e:
    msg = str(e)
finally:
    rs.subprocess.run = real_run
check(msg == "Reminders didn't answer within 45 seconds (mirroring 1 to-do(s) to Kit: Sam)" and seen["timeout"] == 45,
      "Reminders: the step and SYNC_TIMEOUT, never the titles", msg)
ob = load("outlook_tasks_t", REPO / "platform/mac/reminders/outlook_tasks_backend.py")
ob.subprocess.run = fake_run
ob.TIMEOUT = 45
try:
    ob._osa("tell application \"Microsoft Outlook\" to return 1", "Kit: Sam", "SECRETTITLE two")
    msg = ""
except RuntimeError as e:
    msg = str(e)
finally:
    ob.subprocess.run = real_run
check(msg == "Outlook didn't answer within 45 seconds", "Outlook: the same, never a task's title", msg)

shutil.rmtree(tmp, ignore_errors=True)
print()
print("sync doctor tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
