#!/usr/bin/env python3
"""Tests for kit-questions' contact map by role (1.8.15): answer --by records the role that answered and the day;
map lists each answering role across the projects (count, projects, topics, typical days, last) and the questions
asked of one role but answered by another; route ranks the roles that answered similar questions; an older tracker
without the new columns still reads; --json, --write, and --project. Synthetic library only.

  python3 tests/test_contact_map.py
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
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-contacts-"))
KIT = TMP / "kit"
LIB = TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")


def env(day):
    return dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=day, PYTHONDONTWRITEBYTECODE="1")


def run(*a, day="2026-12-10"):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env(day),
                       timeout=60)
    return r.returncode, r.stdout, r.stderr


def project(name, questions):
    d = LIB / "artifacts" / name / "drafts"
    d.mkdir(parents=True)
    (d / f"{name} IA v0.1.md").write_text("# IA\n\n## Open questions\n\n" + "".join(
        f"{i}. {q} ({o})\n" for i, (q, o) in enumerate(questions, 1)))
    rc, out, err = run("extract", d / f"{name} IA v0.1.md", "--project", name, "--write", day="2026-11-20")
    assert rc == 0, out + err
    run("ask", "--project", name, "--write", day="2026-11-20")
    ids = [f"Q-{i:03d}" for i in range(1, len(questions) + 1)]
    run("status", *ids, "asked", "--project", name, "--write", day="2026-11-20")


project("payments-hub", [("Which database version does the ledger run?", "SRE"),
                         ("What is the backup retention for the ledger database?", "SRE"),
                         ("Who approves firewall changes for the DMZ?", "Network")])
project("card-vault", [("What database version does the vault use?", "Platform"),
                       ("Which HSM model holds the keys?", "Security")])
run("answer", "Q-001", "PostgreSQL 15", "--source", "chat 21-Nov", "--project", "payments-hub", "--by", "DBA team",
    "--write", day="2026-11-22")
run("answer", "Q-002", "35 days", "--source", "runbook", "--project", "payments-hub", "--by", "DBA team", "--write",
    day="2026-11-24")
run("answer", "Q-003", "The change board", "--source", "mail", "--project", "payments-hub", "--write",
    day="2026-11-21")
run("answer", "Q-001", "PostgreSQL 14", "--source", "ticket", "--project", "card-vault", "--by", "DBA team", "--write",
    day="2026-11-30")
tracker = (LIB / "artifacts/payments-hub/questions.md").read_text()
ok("| Answered by (role) | Answered |" in tracker and "| DBA team | 22-Nov-2026 |" in tracker
   and "| Network | 21-Nov-2026 |" in tracker, "answer records who answered (default: the owner) and when", tracker)
rc, out, err = run("answer", "Q-002", "x", "--source", "y", "--project", "card-vault", "--by", "dba@example.com")
ok(rc != 0 and "role" in (out + err), "--by takes a role, not an address", out + err)

rc, out, err = run("map")
ok(rc == 0 and "From 4 answered questions across the projects" in out, "map counts answers across projects",
   out + err)
ok("- **DBA team**: 3 answered (card-vault, payments-hub); usually in 4 days; topics: database, ledger, version"
   in out, "a role's count, projects, typical days, and topics", out)
ok("- **Network**: 1 answered (payments-hub); usually in 1 day" in out, "the owner role answered its own", out)
ok("- asked SRE, answered by DBA team: 2 (payments-hub Q-001, payments-hub Q-002)" in out
   and "- asked Platform, answered by DBA team: 1 (card-vault Q-001)" in out,
   "questions asked of one role but answered by another", out)
rc, out, _ = run("map", "--project", "card-vault", "--json")
j = json.loads(out)
ok(j["answered"] == 1 and j["roles"][0]["role"] == "DBA team", "--project and --json", j)
rc, out, _ = run("map", "--write")
ok((KIT / "briefs/contact-map.md").read_text().startswith("# Contact map by role"), "--write saves it in briefs/", out)

rc, out, err = run("route", "Which", "database", "version", "will", "the", "reporting", "replica", "run?")
ok(rc == 0 and out.splitlines()[0].startswith("1. DBA team") and "payments-hub Q-001" in out,
   "route ranks the role that answered similar questions", out + err)
rc, out, _ = run("route", "Who", "approves", "firewall", "changes", "--json")
ok(json.loads(out)[0]["role"] == "Network", "route --json", out)
rc, out, _ = run("route", "What", "colour", "are", "the", "badges?")
ok(rc == 1 and "no answered question is like it yet" in out, "nothing similar: exit 1", out)

# an older tracker without the new columns
old = LIB / "artifacts/legacy"
old.mkdir(parents=True)
(old / "questions.md").write_text(
    "# Open questions: legacy\n\n## Questions\n\n| Q-ID | Question | Source | Owner role | Asked | Due | Status | Answer | "
    "Answer source | Answer goes to |\n|---|---|---|---|---|---|---|---|---|---|\n| Q-001 | Which load balancer fronts "
    "the portal? | intake | Network | 01-Nov-2026 | 05-Nov-2026 | answered | F5 | mail | 3 Design |\n")
rc, out, _ = run("map", "--project", str(old))
ok(rc == 0 and "- **Network**: 1 answered (legacy)" in out, "an older tracker still reads (the owner is who answered)",
   out)
rc, out, _ = run("list", "--project", str(old), "--json")
ok(json.loads(out)["questions"][0]["answered_by"] == "", "its new columns are empty", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-questions contact map tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
