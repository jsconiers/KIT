#!/usr/bin/env python3
"""Tests for kit-handoffs (1.8.31): add on one side only (work, church, personal kept apart, each with its own file
and IDs), a work handoff keeps a role and refuses a person's name or an address, the default check-in date (two days
before, a weekday for work, never the rest day, never before today), list, done, drop, push, checked, the check-ins
due and their drafts (never sent; an existing draft kept), the brief's sections per side (work lines tagged, the
church section titled so, nothing when nothing is due), the folder owner-only with its own .gitignore, and the
closed-to-texts lists. Synthetic handoffs only.

  python3 tests/test_handoffs.py
"""
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-handoffs"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1200])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-handoffs-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\nREST_DAY="saturday"\n')


def run(*a, today="2026-12-14"):
    env = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout + r.stderr


rc, out = run()
ok(rc == 0 and "No handoffs" in out, "nothing yet", out)
rc, out = run("brief", "morning", "--work")
ok(rc == 0 and out == "", "no file, no brief section", out)
rc, out = run("add", "Draft the cutover runbook", "--to", "release manager", "--by", "2026-12-21")
ok(rc == 2 and "say which side" in out, "a side is required", out)
rc, out = run("add", "Draft the cutover runbook", "--to", "Pat Doe", "--by", "2026-12-21", "--work")
ok(rc == 2 and "not a person's name" in out, "a work handoff refuses a person's name", out)
rc, out = run("add", "Draft the cutover runbook", "--to", "pat@example.com", "--by", "2026-12-21", "--work")
ok(rc == 2 and "never an address" in out, "an address is refused", out)
rc, out = run("add", "Draft the cutover runbook", "--to", "release manager", "--by", "2026-12-21", "--work")
# Monday 21-Dec: two days before is Saturday 19-Dec; a weekday for work: Friday 18-Dec.
ok(rc == 0 and "W1 (work)" in out and "check-in comes due 18-Dec-2026" in out, "work: W1, the check-in on a weekday", out)
rc, out = run("add", "Order the communion bread", "--to", "Deaconess Ruth", "--by", "2026-12-20", "--church")
# Sunday 20-Dec: two days before is Friday 18-Dec (not the rest day).
ok(rc == 0 and "C1 (church)" in out and "18-Dec-2026" in out, "church: its own IDs (C1)", out)
rc, out = run("add", "Fix the gutter", "--to", "the contractor", "--by", "2026-12-15", "--personal")
ok(rc == 0 and "P1 (personal)" in out and "check-in comes due 14-Dec-2026" in out,
   "the check-in is never before today", out)
# 1.8.40 (N29): made on Saturday 19-Dec (the rest day) for Tuesday 22-Dec: two days before (Sunday 20-Dec) is past for
# work, so not the Saturday itself but the next weekday, Monday 21-Dec.
rc, out = run("add", "Review the rollback plan", "--to", "on-call lead", "--by", "2026-12-22", "--work", today="2026-12-19")
ok(rc == 0 and "check-in comes due 21-Dec-2026" in out,
   "a check-in whose ideal day has passed goes to the next suitable day, not the rest day", out)
run("drop", "W2", today="2026-12-19")
# 1.8.44 (N29): on the rest day, due Monday: no weekday before then, so Sunday, and it says why. Due Sunday: Sunday.
rc, out = run("add", "Send the outage note", "--to", "on-call lead", "--by", "2026-12-21", "--work", today="2026-12-19")
ok(rc == 0 and "check-in comes due 20-Dec-2026 (Sunday: no weekday comes before it's due)" in out,
   "no weekday left before a work deadline: Sunday, labeled, never the rest day", out)
run("drop", "W3", today="2026-12-19")
rc, out = run("add", "Set up the chairs", "--to", "Elder Sam", "--by", "2026-12-20", "--personal", today="2026-12-19")
ok(rc == 0 and "20-Dec-2026 (Sunday: only the rest day comes before it's due)" in out,
   "only the rest day left: the day it's due", out)
run("drop", "P2", today="2026-12-19")
rc, out = run("add", "Plan the youth lock-in", "--to", "Elder Sam", "--by", "2026-12-21", "--church")
# Monday 21-Dec: two days before is Saturday 19-Dec, the rest day: Friday 18-Dec.
ok(rc == 0 and "C2" in out and "18-Dec-2026" in out, "never on the rest day", out)
ok(json.loads((KIT / "handoffs/work.json").read_text())["handoffs"][0]["to"] == "release manager"
   and not (KIT / "handoffs/church.json").read_text().count("runbook"), "each side in its own file")
mode = stat.S_IMODE(os.stat(KIT / "handoffs").st_mode)
ok((os.name == "nt" or (mode == 0o700 and stat.S_IMODE(os.stat(KIT / "handoffs/work.json").st_mode) == 0o600))
   and (KIT / "handoffs/.gitignore").read_text().strip() == "*", "the folder is owner-only and out of git", oct(mode))
rc, out = run("list", "--work")
ok("W1 Draft the cutover runbook, to release manager, due 21-Dec-2026" in out and "C1" not in out,
   "list one side", out)
rc, out = run("brief", "morning", "--work")
ok(rc == 0 and out == "", "nothing due yet: no section", out)
rc, out = run("brief", "morning", "--personal")
ok(out.startswith("Handoffs (personal)\n") and "1 check-in due; drafted in handoffs/drafts, never sent" in out
   and "P1 Fix the gutter, to the contractor, due 15-Dec-2026" in out and "[work]" not in out,
   "a check-in due today: the personal section, drafted", out)
d = KIT / "handoffs/drafts/P1-checkin.md"
ok(d.exists() and "Hi," in d.read_text() and 'checking in on "Fix the gutter" (due 15-Dec-2026)' in d.read_text() and "Subject:" not in d.read_text()
   and "never sends" in d.read_text(), "the personal draft (a role: Hi,)", d.read_text() if d.exists() else "")
rc, out = run("brief", "morning", "--work", today="2026-12-18")
ok(out.startswith("Handoffs\n") and "[work] 1 check-in due" in out and "- [work] W1 Draft the cutover runbook" in out,
   "the work section: tagged [work]", out)
w = KIT / "handoffs/drafts/W1-checkin.md"
ok(w.exists() and "Subject: Checking in: Draft the cutover runbook" in w.read_text() and "Alex" in w.read_text(),
   "the work draft has a subject and your name", w.read_text() if w.exists() else "")
rc, out = run("brief", "weekly", "--church", today="2026-12-16")
ok(out.startswith("Handoffs (church)\n") and "Due in the next 7 days: 2" in out and "Open in all: 2" in out
   and "[work]" not in out and "runbook" not in out, "the weekly church section: due soon, no work", out)
rc, out = run("brief", "morning", "--church", today="2026-12-18")
c = KIT / "handoffs/drafts/C1-checkin.md"
ok("2 check-ins due" in out and c.exists() and "Hi Deaconess Ruth," in c.read_text(),
   "a church draft greets by first name with the title", c.read_text() if c.exists() else out)
c.write_text("edited by hand\n")
rc, out = run("checkins", "--church", "--write", today="2026-12-18")
ok("drafted 0" in out and "already drafted" in out and c.read_text() == "edited by hand\n",
   "an existing draft is kept", out)
rc, out = run("checkins", "--church", "--write", "--force", today="2026-12-18")
ok("drafted 2" in out and "Hi Deaconess Ruth," in c.read_text(), "--force redrafts", out)
rc, out = run("brief", "morning", "--work", "--no-write", today="2026-12-23")
ok("past the date" in out and "2 days late" in out and "drafted in" not in out, "late, and --no-write drafts nothing", out)
rc, out = run("W1", "checked", today="2026-12-23")
ok(rc == 0 and "next check-in comes due 26-Dec-2026" in out and not w.exists(), "checked: three days on, the draft cleared",
   out)
rc, out = run("W1", "push", "2027-01-08", today="2026-12-23")
ok(rc == 0 and "now by 08-Jan-2027" in out and "06-Jan-2027" in out, "push moves the check-in with it", out)
rc, out = run("C1", "done", "--note", "ordered")
ok(rc == 0 and "C1: done" in out, "done", out)
rc, out = run("C2", "drop")
rc, out = run("list", "--church")
ok("No handoffs on the church side" in out, "done and dropped leave the list", out)
rc, out = run("list", "--church", "--all")
ok("[done]" in out and "[dropped]" in out, "--all shows them", out)
rc, out = run("X9", "done")
ok(rc == 2, "a bad ID is refused", out)
rc, out = run("W9", "done")
ok(rc == 2 and "no handoff W9" in out, "an unknown ID is refused", out)
(KIT / "handoffs/personal.json").write_text("{not json")
rc, out = run("list", "--personal")
ok(rc != 0 and "personal.json" in out, "an unreadable ledger stops the command", out)
CLOSED = (REPO / "shared/kit_closed.py").read_text(encoding="utf-8").split("MODELS_MAY = ")[0]
for name in ("kit-textback", "kit-library"):
    src = (REPO / "shared/bin" / name).read_text(encoding="utf-8")
    ok('"handoffs"' in CLOSED and "TEXT_CLOSED = kit_closed.FOLDERS" in src, f"{name} keeps handoffs from texts")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-handoffs tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
