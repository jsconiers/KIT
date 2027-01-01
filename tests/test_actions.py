#!/usr/bin/env python3
"""kit-actions: meeting notes into proposed actions with an owner, a due date, and a source quote; nothing reaches
the queue until it's approved (1.8.6). Also the shared reading of proposal lines (kit_daily.proposal_status and
kit-ppmx's parser): an owner or due date "to be confirmed" never marks a proposal confirmed.
Throwaway Kit and notes, synthetic names only. Run: python3 tests/test_actions.py"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-actions"
sys.path.insert(0, str(REPO / "shared"))
PASS = FAIL = 0

QUEUE = """# Queue

## Sprint

No sprint running.

## Alex

- [ ] **Book the DR test window** [work]: due 10-Dec-2026 (added 11-Nov-2026)
- [ ] **Call the dentist** (added 20-Nov-2026)

## Kit

## Waiting on others

## Someday

## Done
"""
MINUTES = """# ARB 10-Nov-2026

Project: orders-upgrade

## Discussion

- [PM] The project manager said the runbook has to reach operations before the cutover rehearsal.
- [Architect] Alex agreed to draft the cutover plan once the DR test window is booked.

## Actions

- [action] Book the DR test window | owner: owner | due: 10-Dec-2026 | project: orders-upgrade | source: [PM]
- [action] Send the runbook to operations | owner: project manager | due: no date | project: orders-upgrade | source: [Transcript]
  > "We can't rehearse until ops has the runbook in hand." (Transcript, 00:41:10)
- [action] Draft the cutover plan | owner: owner | due: 12-Dec-2026 | project: orders-upgrade | source: [Architect]
- [action] Retire the old batch job | owner: Dana (DBA) | due: Friday | project: orders-upgrade | source: [PM]
- [action] Update the capacity model | owner: Priya | due: no date | project: orders-upgrade | source: [Architect]
- [action] Close the old ticket | owner: owner | due: no date | project: orders-upgrade | source: [PM] | status: done
- [action] An idea we let go | owner: owner | due: no date | project: orders-upgrade | source: [PM] dropped
"""
NOTES = """Date: 2026-11-20
Project: payments-poc

Action: Ask the vendor for the SOC 2 report @procurement by 1-Dec-2026
TODO: Book the POC environment by Friday
- [ ] Review the findings with the security architect (owner: Alex)
AI: see below
Actions: none
"""


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"ok   {name}")
    else:
        FAIL += 1; print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-actions-test-"))
    kit = tmp / "kit"
    try:
        (kit / "briefs").mkdir(parents=True)
        (kit / ".install/shared/morning").mkdir(parents=True)
        (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\n')
        (kit / "QUEUE.md").write_text(QUEUE)
        mins = tmp / "lib/artifacts/orders-upgrade/meetings/2026-11-10-arb.md"
        mins.parent.mkdir(parents=True)
        mins.write_text(MINUTES)
        notes = tmp / "notes.md"
        notes.write_text(NOTES)
        env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
        env.update(KIT_DIR=str(kit), KIT_TODAY="2026-11-29", PYTHONUTF8="1")

        def run(*args):
            return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env,
                                  encoding="utf-8")

        pending = kit / "briefs/pending-actions.md"
        r = run("list")
        check("nothing proposed yet: says so, and writes no file", r.returncode == 0 and "0 waiting" in r.stdout
              and not pending.exists(), r.stdout + r.stderr)
        r = run("propose", str(mins), str(notes))
        out = r.stdout
        check("propose: runs", r.returncode == 0 and "7 proposed" in out, out + r.stderr)
        check("propose: an action already in the queue is skipped",
              "'Book the DR test window': already in the queue (Alex: Book the DR test window)" in out, out)
        check("propose: a done action, and one marked dropped, aren't proposed",
              "Close the old ticket" not in out and "An idea we let go" not in out, out)
        text = pending.read_text()
        check("pending: one scribe-form line per action, each with an id",
              text.count("- [action] ") == 7 and "| id: A1" in text and "| id: A7" in text, text)
        check("pending: a role is kept, a name around it isn't",
              "Retire the old batch job | owner: DBA |" in text and "Dana" not in text, text)
        check("pending: a name with no role becomes to be confirmed",
              "Update the capacity model | owner: to be confirmed" in text and "Priya" not in text, text)
        check("pending: a weekday is read from the meeting's date", "Retire the old batch job | owner: DBA | due: 13-Nov-2026" in text, text)
        check("pending: plain notes too: Action:, TODO:, and a checkbox, with @role and (owner: you)",
              "Ask the vendor for the SOC 2 report | owner: procurement | due: 01-Dec-2026 | project: payments-poc" in text
              and "Book the POC environment | owner: to be confirmed | due: 27-Nov-2026" in text
              and "Review the findings with the security architect | owner: owner" in text, text)
        check("pending: filler (AI: see below, Actions: none) isn't an action", "See below" not in text and "None" not in text, text)
        check("pending: quotes stay out of briefs/", "rehearse" not in text and "agreed" not in text, text)
        import kit_daily as kd
        from ppmx import actions as pa
        lines = [ln for ln in text.splitlines() if ln.startswith("- [action]")]
        check("the brief, the wrap, and meeting prep read every one as proposed (an owner to be confirmed too)",
              all(kd.proposal_status(ln) == "proposed" for ln in lines), [kd.proposal_status(ln) for ln in lines])
        check("kit-ppmx reads them as proposed too", [a["status"] for a in pa.parse(text)] == ["proposed"] * 7,
              [a["status"] for a in pa.parse(text)])
        state = kit / ".install/actions/pending.json"
        st = json.loads(state.read_text())
        check("the quotes and sources are kept owner-only beside the install",
              st["items"]["A1"]["quote"].startswith('"We can\'t rehearse') and st["items"]["A1"]["line"] == 13
              and (os.name == "nt" or (state.stat().st_mode & 0o777) == 0o600), st["items"]["A1"])

        r = run("list")
        check("list: each with owner, due, project, where it came from, and its quote",
              "A1  Send the runbook to operations" in r.stdout and "from 2026-11-10-arb.md:13" in r.stdout
              and "We can't rehearse" in r.stdout and "7 waiting on you" in r.stdout, r.stdout)
        r = run("show", "A2")
        check("show: a quote found in the discussion",
              "quote:   “[Architect] Alex agreed to draft the cutover plan" in r.stdout, r.stdout)
        r = run("show", "a4")
        check("show: no quote in the file says so", "quote:   none: nothing else in the file says it" in r.stdout, r.stdout)
        r = run("show", "A99")
        check("show: an unknown id says so", r.returncode != 0 and "no proposal A99" in (r.stdout + r.stderr))

        r = run("propose", str(mins), str(notes))
        check("propose again: everything is already proposed", "0 proposed" in r.stdout and
              r.stdout.count("already proposed as") == 7, r.stdout)

        before_q, before_p = (kit / "QUEUE.md").read_text(), pending.read_text()
        r = run("approve", "A2", "--dry-run")
        check("approve --dry-run: says what it would add, changes nothing",
              "would add to Alex: - [ ] **Draft the cutover plan** [work]: due 12-Dec-2026 (added 29-Nov-2026)" in r.stdout
              and (kit / "QUEUE.md").read_text() == before_q and pending.read_text() == before_p, r.stdout)
        r = run("approve", "A2", "A1")
        q = (kit / "QUEUE.md").read_text()
        check("approve yours: a [work] to-do in your section, with where it came from",
              "- [ ] **Draft the cutover plan** [work]: due 12-Dec-2026 (added 29-Nov-2026)\n"
              "  - From 2026-11-10-arb.md (line 15), approved 29-Nov-2026 (kit-actions A2)" in q, q)
        check("approve someone else's: Waiting on others, by role",
              "## Waiting on others\n\n- [ ] **Send the runbook to operations** [work]: waiting on project manager since "
              "29-Nov-2026 (added 29-Nov-2026)" in q, q)
        p = pending.read_text()
        check("approved lines are marked confirmed, with the date",
              "id: A1 | confirmed 29-Nov-2026" in p and "id: A2 | confirmed 29-Nov-2026" in p, p)
        check("other lines are left as they were (an owner to be confirmed isn't confirmed)",
              "Update the capacity model | owner: to be confirmed | due: no date | project: orders-upgrade | source: "
              "[Architect] | id: A4\n" in p and "id: A6\n" in p, p)
        before_q = q
        r = run("approve", "A4")
        check("approve with no role: refused until --owner, nothing changed",
              "approve it with --owner ROLE" in r.stdout and (kit / "QUEUE.md").read_text() == before_q, r.stdout)
        r = run("approve", "A4", "--owner", "Priya (security architect)", "--due", "2026-12-15")
        q = (kit / "QUEUE.md").read_text()
        check("approve --owner keeps the role, not the name; --due takes a date",
              "**Update the capacity model** [work]: waiting on security architect since 29-Nov-2026; due 15-Dec-2026" in q
              and "Priya" not in q, q)
        r = run("approve", "A2")
        check("approve twice: already confirmed", "already confirmed on 29-Nov-2026" in r.stdout, r.stdout)
        r = run("drop", "A6")
        check("drop: marked dropped", "id: A6 | dropped 29-Nov-2026" in pending.read_text(), r.stdout)
        r = run("approve", "A6")
        check("a dropped one can't be approved", "already dropped" in r.stdout and "Book the POC environment" not in
              (kit / "QUEUE.md").read_text(), r.stdout)
        r = run("approve", "A2", "A3", "--owner", "DBA")
        check("--owner and --due apply to one proposal at a time", r.returncode != 0, r.stdout + r.stderr)

        # a duplicate of an open to-do: confirmed, nothing added
        with open(pending, "a") as f:
            f.write("- [action] Book the DR test window | owner: owner | due: 10-Dec-2026 | project: orders-upgrade | "
                    "source: [PM]\n- [action] Order the badges | owner: owner | due: no date | project: x | source: [PM] | id: A1\n")
        r = run("list")
        p = pending.read_text()
        check("lines copied in by hand get an id; a repeated id gets a new one",
              "Book the DR test window | owner: owner | due: 10-Dec-2026 | project: orders-upgrade | source: [PM] | id: A8" in p
              and "Order the badges | owner: owner | due: no date | project: x | source: [PM] | id: A9" in p, p)
        r = run("show", "A8")
        check("show: a hand-copied line has no recorded quote", "none recorded (copied in by hand)" in r.stdout, r.stdout)
        with open(pending, "a") as f:
            f.write("- [action] Book the room | owner: PM | due: no date | project: x | source: [PM] confirmed\n"
                    "- [action] An old idea | owner: owner | due: no date | project: x | source: [PM] dropped 28-Nov-2026\n")
        run("list")
        p = pending.read_text()
        check("a hand-copied mark stays as it was: no date made up, none lost, the word not repeated",
              "Book the room | owner: PM | due: no date | project: x | source: [PM] | id: A10 | confirmed\n" in p
              and "An old idea | owner: owner | due: no date | project: x | source: [PM] | id: A11 | dropped 28-Nov-2026" in p, p)
        q0 = (kit / "QUEUE.md").read_text()
        r = run("approve", "A8")
        check("approving what's already an open to-do adds nothing and marks it confirmed",
              "already in the queue (Alex: Book the DR test window)" in r.stdout
              and (kit / "QUEUE.md").read_text() == q0 and "id: A8 | confirmed 29-Nov-2026" in pending.read_text(), r.stdout)

        r = run("log")
        check("log: newest first, with what was added and the quote",
              r.stdout.index("A8") < r.stdout.index("A6") < r.stdout.index("A4") and "added: - [ ] **Update the capacity model**" in r.stdout
              and "We can't rehearse" in r.stdout and "dropped  A6" in r.stdout, r.stdout)
        logf = kit / ".install/actions/log.jsonl"
        rows = [json.loads(x) for x in logf.read_text().splitlines()]
        check("the log records who approved, when, and the quote",
              all(x["by"] == "the owner, in a session" and x["when"].startswith(str(dt.date.today().year)) for x in rows)      # real clock: the log is stamped as it is written
              and any(x["decision"] == "approved" and x["id"] == "A1" and "rehearse" in x["quote"] for x in rows), rows[:1])
        r = run("brief")
        check("brief: a line with how many wait", r.stdout.startswith("Meeting actions to approve: 4") and "kit-actions list" in r.stdout,
              r.stdout)
        for i in ("A3", "A5", "A7", "A9"):
            run("drop", i)
        r = run("brief")
        check("brief: nothing when none wait", r.stdout == "", r.stdout)
        check("personal to-dos are never touched", "- [ ] **Call the dentist** (added 20-Nov-2026)" in (kit / "QUEUE.md").read_text())

        # scheduled runs can't approve or drop
        import kit_permissions as kp
        rules = [r for r, _ in kp.RECORD_COMMANDS]
        check("scheduled runs are denied approve and drop", "kit-actions approve" in rules and "kit-actions drop" in rules)
        check("...but not propose (proposals change nothing)", "kit-actions propose" not in rules and "kit-actions" not in rules)

        # the shared status reader
        cases = [
            ("- [action] Send it | owner: to be confirmed | due: no date | source: [PM]", "proposed"),
            ("- [action] Send it | owner: architect | due: to be confirmed", "proposed"),
            ("- [action] Fix the dropped packets | owner: ops | due: no date", "proposed"),
            ("- [action] Confirmed: book the hall | owner: PM | source: [PM]", "proposed"),
            ("- [action] Send it | owner: PM | source: [PM] | id: A2 | confirmed 29-Nov-2026", "confirmed"),
            ("- [action] Send it | owner: PM | source: [PM] confirmed", "confirmed"),
            ("- [action] Send it | owner: PM | source: [PM] dropped on 28-Nov-2026", "dropped"),
            ("- [action] Send it | owner: PM | status: dropped", "dropped"),
            ("| C1 | proposed | Send it | pm | 01-Dec | mail | 29-Nov |", "proposed"),
            ("|---|---|", None), ("Just a line", None),
        ]
        check("proposal_status reads every form", all(kd.proposal_status(l) == w for l, w in cases),
              [(l, kd.proposal_status(l)) for l, w in cases if kd.proposal_status(l) != w])
        check("kit-ppmx's parser agrees", all(pa.parse(l)[0]["status"] == w for l, w in cases if l.startswith("- [action]")),
              [(l, pa.parse(l)[0]["status"]) for l, w in cases if l.startswith("- [action]") and pa.parse(l)[0]["status"] != w])
        sh = (REPO / "platform/mac/install.sh").read_text(encoding="utf-8")
        ps1 = (REPO / "platform/windows/install.ps1").read_text(encoding="utf-8")
        check("both installers put kit-actions on the PATH", " kit-actions" in sh.split("for tool in", 1)[1].split("; do", 1)[0]
              and '"kit-actions"' in ps1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"actions tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
