#!/usr/bin/env python3
"""Back from leave (kit-timeoff back, 1.8.42): what happened while you were away, from Kit's own records: decisions
recorded in the minutes dated while you were gone, handoffs that closed, and what's still waiting on you (your to-dos
that slipped or are due now, commitments and meeting actions to confirm, handoffs to check in on), with what was
settled while you were away left out and counted. The leave comes from a time-off pack, else the calendar, and the
morning brief's section shows on the first two working days back only. A throwaway Kit with made-up records.
python3 tests/test_back_from_leave.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-back-"))
KIT = TMP / "kit"
LIB = TMP / "library"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:2500])


for d in ("memory/context", "briefs", "handoffs", ".install/commitments", ".install/shared/morning"):
    (KIT / d).mkdir(parents=True, exist_ok=True)
(KIT / ".install/shared/morning/config").write_text("", encoding="utf-8")
(KIT / "memory/context/library.md").write_text(f"# Library\n\n**Library root:** `{LIB}`\n", encoding="utf-8")
(LIB / "artifacts/payments/meetings").mkdir(parents=True)
(LIB / "artifacts/payments/meetings/2026-12-16-steering.md").write_text(
    "# Steering\n\n## Decisions\n\n- Move the ledger hub to the new cluster in Q1\n", encoding="utf-8")
(LIB / "artifacts/payments/meetings/2026-12-02-steering.md").write_text(
    "# Steering\n\n## Decisions\n\n- An older decision from before the leave\n", encoding="utf-8")
(KIT / "QUEUE.md").write_text("""# Queue

## Sam

- [ ] **Vendor memo** [work]: due 16-Dec-2026 (added 10-Dec-2026)
- [ ] **Call the roofer**: due 22-Dec-2026 (added 10-Dec-2026)
- [ ] **Quarterly plan** [work]: due 08-Jan-2027 (added 10-Dec-2026)
- [x] **Pay the water bill**: due 15-Dec-2026 (added 10-Dec-2026, done 15-Dec-2026)
- [x] **Old thing**: due 01-Dec-2026 (added 20-Nov-2026, done 01-Dec-2026)

## Kit

- [ ] **Kit's own**: due 16-Dec-2026 (added 10-Dec-2026)
""", encoding="utf-8")
(KIT / "handoffs/work.json").write_text(json.dumps({"handoffs": [
    {"id": "W1", "what": "Run the DR test", "to": "the DBA team", "given": "2026-12-11", "by": "2026-12-17",
     "check": "2026-12-15", "status": "done", "checked": [], "closed": "2026-12-17"},
    {"id": "W2", "what": "Draft the cutover plan", "to": "the release manager", "given": "2026-12-11",
     "by": "2026-12-18", "check": "2026-12-16", "status": "open", "checked": []}]}), encoding="utf-8")
(KIT / "handoffs/church.json").write_text(json.dumps({"handoffs": [
    {"id": "C1", "what": "Order the bulletins", "to": "the clerk", "given": "2026-12-10", "by": "2026-12-30",
     "check": "2026-12-28", "status": "open", "checked": []}]}), encoding="utf-8")
(KIT / "briefs/pending-commitments.md").write_text(
    "# Pending commitments\n\n| ID | Status | Action | Role | Due | Source | Found |\n|---|---|---|---|---|---|---|\n"
    "| C1 | proposed | Send the deck [work] | project manager | 18-Dec-2026 | mail | 15-Dec-2026 |\n"
    "| C2 | confirmed | Book the room | self | 12-Dec-2026 | session | 10-Dec-2026 |\n", encoding="utf-8")
(KIT / ".install/commitments/log.jsonl").write_text(
    json.dumps({"when": "2026-12-16T10:00:00", "id": "C2", "decision": "confirmed"}) + "\n", encoding="utf-8")
(KIT / "briefs/pending-actions.md").write_text(
    "# Pending meeting actions\n\n"
    "- [action] Update the runbook | owner: me | due: 21-Dec-2026 | project: payments | source: [Notes] | id: A1\n"
    "- [action] Review the budget | owner: PM | due: 18-Dec-2026 | project: payments | source: [Notes] | id: A2 | "
    "confirmed 17-Dec-2026\n", encoding="utf-8")
(KIT / "briefs/timeoff-2026-12-14.md").write_text("# Time-off pack: Mon 14-Dec-2026 to Fri 18-Dec-2026 (DRAFT)\n\n",
                                                  encoding="utf-8")
ENV = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY="2026-12-21", PYTHONDONTWRITEBYTECODE="1")


def back(*args, today="2026-12-21"):
    return subprocess.run([sys.executable, str(REPO / "shared/bin/kit-timeoff"), "back", *args], capture_output=True,
                          text=True, env=dict(ENV, KIT_TODAY=today), timeout=120)


r = back("--json")
j = json.loads(r.stdout or "{}")
ok(r.returncode == 0 and j.get("start") == "2026-12-14" and j.get("end") == "2026-12-18" and j.get("back") == "2026-12-21"
   and "time-off pack" in j.get("source", ""), "the leave from the time-off pack, back on Monday", r.stdout + r.stderr)
ok([d["text"] for d in j.get("decisions", [])] == ["Move the ledger hub to the new cluster in Q1"],
   "decisions: the minutes dated while you were away, not before", j.get("decisions"))
ok([h["id"] for h in j.get("handed", [])] == ["W1"] and [h["id"] for h in j.get("follow", [])] == ["W2"],
   "a handoff closed while away; one past its date to check in on (the church one isn't due yet)",
   (j.get("handed"), j.get("follow")))
todos = {t["title"]: t for t in j.get("todos", [])}
ok(set(todos) == {"Vendor memo", "Call the roofer"} and todos["Vendor memo"]["slipped"] and todos["Vendor memo"]["work"]
   and not todos["Call the roofer"]["slipped"],
   "your to-dos that slipped while away or are due by tomorrow (not later ones, not Kit's, not done ones)", j.get("todos"))
ok([c["id"] for c in j.get("commitments", [])] == ["C1"] and [a["id"] for a in j.get("actions", [])] == ["A1"],
   "commitments and meeting actions still to confirm", (j.get("commitments"), j.get("actions")))
ok(j.get("settled") == 4, "settled while away and left out: a to-do done, a handoff closed, a commitment and a meeting "
   "action decided", j.get("settled"))

r = back("--brief", "--write")
f = KIT / "briefs/back-2026-12-18.md"
ok(r.stdout.startswith("Back from leave\n- Away Mon 14-Dec-2026 to Fri 18-Dec-2026; the pack is "
                       "briefs/back-2026-12-18.md") and f.exists(), "the morning brief's section, and the pack written",
   r.stdout + r.stderr)
ok("- [work] 1 decision recorded while you were away; 1 work to-do due (1 slipped); 1 meeting action to confirm; "
   "1 work handoff to check in on." in r.stdout and "- Yours otherwise: 1 to-do due; 1 commitment to confirm." in r.stdout
   and "- Settled while you were away, and left out: 4." in r.stdout, "work kept on its own line", r.stdout)
md = f.read_text(encoding="utf-8")
ok("## Decisions made while you were away" in md and "Move the ledger hub" in md and "W1 (work): Run the DR test" in md
   and "**Vendor memo** [work]: due Wed 16-Dec-2026, slipped while you were away" in md
   and "confirm or drop meeting action A1" in md and "Old thing" not in md, "the pack", md)
ok(oct(f.stat().st_mode & 0o777) == "0o600" or os.name == "nt", "the pack is owner-only")
ok(back("--brief", today="2026-12-22").stdout.startswith("Back from leave"), "the second working day back too")
ok(back("--brief", today="2026-12-23").stdout == "", "the third: nothing")
ok(back("--brief", today="2026-12-18").stdout == "", "while still away: nothing")

# -- no pack: the calendar's leave ---------------------------------------------------------------------------------
(KIT / "briefs/timeoff-2026-12-14.md").unlink()
cal = TMP / "cal.json"
cal.write_text(json.dumps([{"title": "Vacation", "start": "2026-12-14", "end": "2026-12-18", "all_day": True,
                            "id": "e1", "calendar": "Home"}]), encoding="utf-8")
r = back("--json", "--calendar-json", str(cal))
j = json.loads(r.stdout or "{}")
ok(j.get("start") == "2026-12-14" and j.get("end") == "2026-12-18" and j.get("source") == "your calendar",
   "without a pack, the leave on the calendar", r.stdout + r.stderr)
cal.write_text("[]", encoding="utf-8")
r = back("--calendar-json", str(cal))
ok(r.returncode == 0 and "No leave ended in the last 21 days" in r.stdout, "no leave: says so", r.stdout)
r = back("2026-12-14", "2026-12-18")
ok(r.returncode == 0 and r.stdout.startswith("# Back from leave: Mon 14-Dec-2026 to Fri 18-Dec-2026"),
   "dates given: the report for them", r.stdout[:200])

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nback from leave tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
