#!/usr/bin/env python3
"""Tests for kit-questions register (1.8.18): open and asked questions across every project's tracker, the longest
waiting first, with the owner role, the wait since asked ("not asked" otherwise), past-due marks, and what each holds
up; --owner, --min-days, --json; --chase drafts one message per owner role across projects (never sent); --write
saves both in Kit's briefs. Throwaway trackers.

  python3 tests/test_questions_register.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-questions"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-qreg-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11", PYTHONUTF8="1")
COLS = ["Q-ID", "Question", "Source", "Owner role", "Asked", "Due", "Status", "Answer", "Answer source",
        "Answer goes to", "Answered by (role)", "Answered"]


def tracker(project, rows):
    d = LIB / "artifacts" / project
    d.mkdir(parents=True)
    lines = [f"# Open questions: {project}", "", "## Questions", "", "| " + " | ".join(COLS) + " |",
             "|" + "---|" * len(COLS)]
    for r in rows:
        lines.append("| " + " | ".join(r + [""] * (len(COLS) - len(r))) + " |")
    (d / "questions.md").write_text("\n".join(lines) + "\n")


tracker("Orders", [
    ["Q-001", "Which region hosts the DR copy?", "IA v0.3", "SRE", "01-Dec-2026", "05-Dec-2026", "asked", "", "",
     "6.2 Resilience (suggested)"],
    ["Q-002", "Is the vendor SOC 2 report current?", "IA v0.3", "Vendor management", "", "", "open", "", "",
     "8.1 Third parties"],
    ["Q-003", "Who approves the change window?", "IA v0.3", "SRE", "20-Nov-2026", "", "answered", "Change board",
     "mail", "4.2"],
])
tracker("Ledger", [
    ["Q-001", "What is the agreed RPO?", "GDS v1.0", "SRE", "09-Dec-2026", "16-Dec-2026", "asked", "", "", ""],
    ["Q-004", "Does the ledger hold card data?", "GDS v1.0", "Compliance", "15-Nov-2026", "", "asked", "", "",
     "7.3 Data classification"],
])


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("register")
ok(rc == 0 and "4 open questions across 2 projects" in out, "every open or asked question across projects",
   out + err)
order = [ln.split("|")[2].strip() + "/" + ln.split("|")[1].strip() for ln in out.splitlines()
         if ln.startswith("| ") and "Q-0" in ln]
ok(order == ["Q-004/Ledger", "Q-001/Orders", "Q-001/Ledger", "Q-002/Orders"], "the longest waiting first; not asked "
   "last", order)
ok("| Orders | Q-001 | SRE | asked | 10 days | 05-Dec-2026 (past) | 6.2 Resilience | Which region" in out
   and "| Ledger | Q-001 | SRE | asked | 2 days | 16-Dec-2026 | not said |" in out
   and "| Orders | Q-002 | Vendor management | open | not asked |  | 8.1 Third parties |" in out,
   "wait, past due, and what each holds up", out)
ok("Q-003" not in out and "By owner role: SRE 2" in out, "answered questions left out; counts by role", out)
rc, out, _ = run("register", "--owner", "sre", "--json")
data = json.loads(out)
ok([(x["project"], x["id"]) for x in data["open"]] == [("Orders", "Q-001"), ("Ledger", "Q-001")]
   and data["open"][0]["overdue"] is True, "--owner and --json", data)
rc, out, _ = run("register", "--min-days", "5")
ok("Q-004" in out and "| Ledger | Q-001 |" not in out and "Q-002" in out, "--min-days keeps the long waits (and the "
   "never asked)", out)
rc, out, _ = run("register", "--chase")
ok("## To: SRE (2 across 2 projects)" in out and "Subject: 2 open questions waiting on SRE" in out
   and "- Q-001: Which region hosts the DR copy? (asked 10 days ago, past its due date; holds up 6.2 Resilience)"
   in out and "- Q-002: Is the vendor SOC 2 report current? (not asked before; holds up 8.1 Third parties)" in out,
   "--chase: one draft per role, across projects", out)
ok("Nothing has been sent" in out, "drafts only", out)
rc, out, _ = run("register", "--chase", "--write")
ok((KIT / "briefs/questions-register.md").is_file() and (KIT / "briefs/questions-chase-2026-12-11.md").is_file()
   and "nothing sent" in out, "--write saves the register and the drafts in briefs", out)
ok(not list(LIB.rglob("questions-ask-*")) and "Q-001 | Which region" in (LIB / "artifacts/Orders/questions.md")
   .read_text(), "the trackers are untouched", "")

# A same-day rerun after the owner edited the drafts (1.8.27): the edits stay, and a numbered new draft goes beside.
chase = KIT / "briefs/questions-chase-2026-12-11.md"
rc, out, _ = run("register", "--chase", "--write")
ok(chase.is_file() and not (KIT / "briefs/questions-chase-2026-12-11-2.md").exists(),
   "a rerun with no edits replaces Kit's own draft", out)
chase.write_text(chase.read_text() + "\nMY EDIT: call Sam first.\n")
rc, out, _ = run("register", "--chase", "--write")
second = KIT / "briefs/questions-chase-2026-12-11-2.md"
ok("MY EDIT: call Sam first." in chase.read_text() and second.is_file() and "MY EDIT" not in second.read_text()
   and "was changed since Kit wrote it" in out and str(second) in out,
   "a rerun after an edit keeps it, and writes a numbered new draft, saying so", out)
rc, out, _ = run("register", "--chase", "--write")
ok(not (KIT / "briefs/questions-chase-2026-12-11-3.md").exists() and "MY EDIT" in chase.read_text(),
   "the next rerun replaces its own numbered draft, not the edited one", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-questions register tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
