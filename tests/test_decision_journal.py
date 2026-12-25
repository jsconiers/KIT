#!/usr/bin/env python3
"""Tests for kit-decision-journal (1.8.15): add (shown, then saved with --write), the look-back date (a period or a
date), the folder readable only by you with its own .gitignore, list and its filters, show, due and its exit code,
the weekly review's sections (work and personal apart, nothing when none are due), review, stats against stated
confidence, the closed-to-texts lists, and bad input. Synthetic decisions only.

  python3 tests/test_decision_journal.py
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
TOOL = REPO / "shared/bin/kit-decision-journal"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1200])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-dj-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
J = KIT / "decision-journal/journal.md"


def run(*a, today="2026-12-10"):
    env = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout, r.stderr


rc, out, _ = run("add", "Move the ledger to the new cluster", "--chose", "Cut over in January", "--option",
                 "Wait for Q2", "--option", "Run both for a quarter", "--why", "Support for the old cluster ends",
                 "--expect", "Under an hour of downtime", "--confidence", "80", "--look-back", "3m", "--work")
ok(rc == 0 and "look back 10-Mar-2027" in out and "nothing written" in out and not J.exists(),
   "add shows the decision and writes nothing without --write", out)
run("add", "Move the ledger to the new cluster", "--chose", "Cut over in January", "--option", "Wait for Q2",
    "--option", "Run both for a quarter", "--why", "Support for the old cluster ends", "--expect",
    "Under an hour of downtime", "--confidence", "80", "--look-back", "3m", "--work", "--write")
run("add", "Rent near the office", "--chose", "Rent for a year", "--confidence", "60", "--look-back", "2026-12-01",
    "--write")
run("add", "Hire a second architect", "--chose", "Hire in Q1", "--look-back", "2w", "--work", "--write",
    today="2026-11-20")
run("add", "Sell the second car", "--chose", "Keep it", "--look-back", "1y", "--write", today="2025-12-31")
text = J.read_text()
ok("## D-001: Move the ledger to the new cluster (10-Dec-2026)" in text and "- **Options:** Wait for Q2; Run both "
   "for a quarter" in text and "- **Confidence:** 80%" in text and "- **Kind:** [work]" in text, "the journal's layout",
   text)
ok("- **Look back:** 04-Dec-2026" in text and "- **Look back:** 31-Dec-2026" in text,
   "periods: 2 weeks, and a year from 31-Dec", text)
if os.name != "nt":
    ok(stat.S_IMODE(J.stat().st_mode) == 0o600 and stat.S_IMODE(J.parent.stat().st_mode) == 0o700,
       "readable only by you")
ok((J.parent / ".gitignore").read_text() == "*\n", "kept out of git")

rc, out, _ = run("list")
lines = out.splitlines()
ok(len(lines) == 4 and lines[0].startswith("D-001 Move the ledger to the new cluster [work]: chose Cut over in January")
   and "DUE for a look back since 01-Dec-2026" in lines[1] and "(personal)" in lines[1], "list", out)
rc, out, _ = run("list", "--due")
ok([ln.split()[0] for ln in out.splitlines()] == ["D-002", "D-003"], "list --due", out)
rc, out, _ = run("list", "--open", "--json")
ok([e["id"] for e in json.loads(out)] == ["D-001", "D-004"], "list --open --json", out)
rc, out, _ = run("show", "1")
ok(rc == 0 and "Options: Wait for Q2; Run both for a quarter" in out and "(10-Dec-2026, open)" in out,
   "show by number", out)

rc, out, _ = run("due")
ok(rc == 1 and "D-002 Rent near the office (personal): chose Rent for a year" in out and "D-003" in out,
   "due lists what's due and exits 1", out)
rc, out, _ = run("due", "--brief", "work")
ok(out.startswith("Decision journal\n[work] 1 decision to look back at: D-003 Hire a second architect (look back "
                  "since 04-Dec-2026).") and "Rent" not in out, "the work section", out)
rc, out, _ = run("due", "--brief", "personal")
ok(out.startswith("Decision journal (personal)\n1 decision to look back at: D-002 Rent near the office")
   and "[work]" not in out and "architect" not in out, "the personal section, apart", out)
rc, out, _ = run("due", "--brief", "work", today="2026-11-25")
ok(rc == 0 and out == "", "nothing when none are due")

rc, out, err = run("review", "D-002", "--outcome", "Rented; prices fell", "--turned-out", "maybe", "--write")
ok(rc == 2 and "right, partly, or wrong" in err, "turned-out is checked", err)
run("review", "D-002", "--outcome", "Rented; prices fell", "--turned-out", "right", "--lesson", "Waiting paid off",
    "--write")
run("review", "D-003", "--outcome", "The hire slipped to Q2", "--turned-out", "wrong", "--write")
run("review", "D-001", "--outcome", "Two hours of downtime", "--turned-out", "partly", "--write")
text = J.read_text()
ok("- **Turned out:** right" in text and "- **Lesson:** Waiting paid off" in text and "- **Reviewed:** 10-Dec-2026"
   in text, "review records the outcome", text)
rc, out, _ = run("stats")
ok("3 reviewed decisions: 1 right, 1 partly, 1 wrong" in out and "when you were 70-89% sure: 50% turned out right "
   "(1 decision" in out and "when you were 50-69% sure: 100%" in out and "D-002: Waiting paid off" in out,
   "stats against stated confidence", out)
rc, out, _ = run("list", "--reviewed")
ok(len(out.splitlines()) == 3 and "turned out partly" in out, "list --reviewed", out)

rc, out, err = run("show", "D-099")
ok(rc == 2 and "no decision D-099" in err, "an unknown decision", err)
rc, out, err = run("add", "X", "--chose", "Y", "--look-back", "soon")
ok(rc == 2 and "--look-back" in err, "a bad look-back", err)
rc, out, err = run("add", "X", "--chose", "Y", "--confidence", "140")
ok(rc == 2 and "0 to 100" in err, "confidence is 0 to 100", err)

CLOSED = (REPO / "shared/kit_closed.py").read_text(encoding="utf-8").split("MODELS_MAY = ")[0]
for name in ("kit-textback", "kit-library"):
    src = (REPO / "shared/bin" / name).read_text(encoding="utf-8")
    ok('"decision-journal"' in CLOSED and "TEXT_CLOSED = kit_closed.FOLDERS" in src, f"{name} keeps the journal from texts")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-decision-journal tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
