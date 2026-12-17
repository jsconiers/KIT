#!/usr/bin/env python3
"""Tests for kit-stakeholders --prep (1.8.32): a meeting prep for one stakeholder by role: their projects (from each
project's map), what they're waiting on from you (commitments, your actions and work to-dos that name them), what
you're waiting on from them (handoffs, their actions, the open questions they own, waiting-on items), decisions on
their projects, the last minutes they were in, and talking points; roles only, no names. A fake Kit and library.

  python3 tests/test_stakeholder_prep.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-stakeholders"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:2500])


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-stakeprep-"))
kit, lib = tmp / "kit", tmp / "library"
for p in ("memory/context", "briefs", "handoffs", ".install/shared/morning"):
    (kit / p).mkdir(parents=True)
for p in ("artifacts/payments/meetings", "artifacts/ledger/meetings", "artifacts/intranet", "decisions", "demands"):
    (lib / p).mkdir(parents=True)
(kit / "memory/context/library.md").write_text(f"- **Library root:** `{lib}`.\n")
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\n')
env = {k: v for k, v in os.environ.items() if k != "KIT_TODAY"}
env.update(KIT_DIR=str(kit), KIT_TODAY="2026-12-17", PYTHONUTF8="1")

(lib / "demands/REGISTER.md").write_text(
    "| # | Title | Status | Project | Project manager | Requester |\n|---|---|---|---|---|---|\n"
    "| DMD-1 | Tokenise cards | Open | payments | Project manager | Business owner |\n"
    "| DMD-2 | Ledger move | Open | ledger | Project manager | Finance |\n"
    "| DMD-3 | Intranet refresh | Open | intranet | - | Communications |\n")
(lib / "artifacts/payments/meetings/2026-12-10-payments-sync.md").write_text(
    "# Payments sync, 10-Dec-2026\n\nAttendees: Project manager, Security architect, Jane Example\n\n"
    "- [action] Send the capacity numbers | owner: Project manager | due: 18-Dec-2026\n")
(lib / "artifacts/payments/meetings/2026-11-02-kickoff.md").write_text(
    "# Kickoff\n\nAttendees: Project manager\n")
(lib / "artifacts/ledger/questions.md").write_text(
    "# Open questions: ledger\n\n## Questions\n\n| Q-ID | Question | Source | Owner role | Asked | Due | Status | Answer | Answer source | "
    "Answer goes to |\n|---|---|---|---|---|---|---|---|---|---|\n"
    "| Q-001 | When is the cutover window? | GDS 4.2 | Project manager | 01-Dec-2026 | 10-Dec-2026 | asked | | | GDS 6.1 |\n"
    "| Q-002 | Which cipher suites? | GDS 5.1 | Security architect | 05-Dec-2026 | 20-Dec-2026 | asked | | | GDS 5.1 |\n")
(lib / "decisions/INDEX.md").write_text(
    "| ADR | Title | Status | Date | Project | File |\n|---|---|---|---|---|---|\n"
    "| ADR-0010 | Tokenise at the edge | proposed | 01-Dec-2026 | payments | |\n"
    "| ADR-0011 | Keep the ledger on-prem | accepted | 05-Dec-2026 | ledger | |\n"
    "| ADR-0012 | Intranet CMS | proposed | 01-Dec-2026 | intranet | |\n")
(kit / "briefs/pending-commitments.md").write_text(
    "# Pending commitments\n\n| Id | Status | Action | Counterpart | Due | Source | Found |\n|---|---|---|---|---|---|---|\n"
    "| C1 | proposed | Send the DR runbook | project manager | 19-Dec-2026 | chat 10-Dec-2026 | 10-Dec-2026 |\n"
    "| C2 | dropped | Old promise | project manager | no date | chat | 01-Dec-2026 |\n"
    "| C3 | proposed | Review the deck | security architect | no date | mail | 12-Dec-2026 |\n")
(kit / "briefs/pending-actions.md").write_text(
    "# Pending actions\n\n- [action] Book the cutover rehearsal with the project manager | owner: me | due: 22-Dec-2026\n"
    "- [action] Confirm the vendor slot | owner: Project manager | due: 15-Dec-2026\n")
(kit / "handoffs/work.json").write_text(json.dumps({"handoffs": [
    {"id": "W1", "what": "Collect the test evidence", "to": "project manager", "by": "2026-12-16", "status": "open",
     "added": "2026-12-01"},
    {"id": "W2", "what": "Old one", "to": "project manager", "by": "2026-11-01", "status": "done"}]}))
(kit / "QUEUE.md").write_text("# Queue\n\n## Alex Rivera\n\n- [ ] **Draft the status note for the project manager** "
                              "[work] (added 10-Dec-2026)\n- [ ] **Call the project manager about dinner** (added 10-Dec-2026)\n\n"
                              "## Kit\n\n## Waiting on others\n\n- [ ] **Budget sign-off** [work]: project manager, since "
                              "01-Dec-2026 (added 01-Dec-2026)\n\n## Done\n")


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=300, env=env)
    return r.returncode, r.stdout, r.stderr


def part(text, title):
    s = text.split(f"## {title}", 1)
    return s[1].split("\n## ", 1)[0] if len(s) == 2 else ""


try:
    rc, out, err = run("--prep", "PM")
    ok(rc == 0 and out.startswith("# Meeting prep: the project manager [work], 17-Dec-2026"),
       "a role on the list (PM) is named in full; [work]", (out, err))
    proj = part(out, "Their projects")
    ok("- ledger" in proj and "- payments" in proj and "intranet" not in proj, "the projects they're on", proj)
    you = part(out, "Waiting on you")
    ok("your commitment: Send the DR runbook" in you and "Old promise" not in you
       and "meeting action: Book the cutover rehearsal with the project manager" in you
       and "to-do: Draft the status note for the project manager" in you and "dinner" not in you,
       "waiting on you: commitments, your actions and work to-dos that name them; nothing dropped or personal", you)
    them = part(out, "Waiting on them")
    ok("handed off (W1): Collect the test evidence" in them and "Old one" not in them
       and "meeting action: Confirm the vendor slot" in them and "question ledger Q-001: When is the cutover window?"
       in them and "holds up GDS 6.1" in them and "Q-002" not in them and "waiting on: Budget sign-off" in them,
       "waiting on them: handoffs, their actions, the questions they own, waiting-on items", them)
    dec = part(out, "Decisions on their projects")
    ok("ADR-0010 Tokenise at the edge: proposed" in dec and "ADR-0011" in dec and "ADR-0012" not in dec,
       "decisions on their projects only", dec)
    mins = part(out, "The last minutes they were in")
    ok("payments: 2026-12-10-payments-sync.md (1 action)" in mins, "the newest minutes they were in", mins)
    pts = part(out, "Talking points")
    ok(pts.strip().startswith("1. Start with what you owe them:") and "Overdue from them:" in pts and "Decide: ADR-0010" in pts,
       "talking points: what you owe first, then what's overdue from them, then decisions", pts)
    ok("Jane" not in out and "Alex" not in out, "no names", out)
    rc, out, err = run("--prep", "security architect", "--project", "ledger", "--json")
    d = json.loads(out)
    ok(rc == 0 and d["role"] == "Security architect" and any("Q-002" in x["what"] for x in d["on_them"])
       and any("Review the deck" in x["what"] for x in d["on_you"]), "--project and --json", d)
    rc, out, err = run("--prep", "cutover crew")
    ok(rc == 0 and "isn't on the role list, so it was matched by its words" in out, "a role not on the list", out)
    rc, out, err = run("--prep", "PM", "--write")
    ok((kit / "briefs/stakeholder-prep/project-manager-2026-12-17.md").exists(), "--write saves it", (out, err))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nstakeholder prep tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
