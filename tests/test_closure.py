#!/usr/bin/env python3
"""Tests kit-closure (meeting actions likely done or still open) with a synthetic log, queue, mail, and library.
  python3 tests/test_closure.py"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-closure"
TMP = pathlib.Path(tempfile.mkdtemp())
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
        print("FAIL", n, detail)


def M(frm, date, subj, body):
    return f"From:    {frm}\nDate:    {date}\nSubject: {subj}\n" + "-" * 60 + "\n" + body + "\n"


def stamp(path, day):
    t = dt.datetime.fromisoformat(day).timestamp()
    os.utime(path, (t, t))


(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/actions").mkdir(parents=True)
(KIT / "briefs").mkdir()
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"# Library\n\n- **Library root:** `{LIB}`\n")
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Owner Person"\n')
QUEUE = ("# Queue\n\n## Owner Person\n\n"
         "- [ ] **Send the DR runbook** [work]: due 05-Dec-2026 (added 01-Dec-2026)\n"
         "  - From sync.md (line 4), approved 01-Dec-2026 (kit-actions A1)\n"
         "- [ ] **Update the capacity model for Q1** [work] (added 01-Dec-2026)\n"
         "- [ ] **Draft the migration cutover plan** [work] (added 01-Dec-2026)\n"
         "- [ ] **Chase the firewall request** [work]: due 04-Dec-2026 (added 01-Dec-2026)\n\n"
         "## Waiting on others\n\n"
         "- [ ] **Vendor quote for licences** [work]: waiting on vendor since 01-Dec-2026 (added 01-Dec-2026)\n\n"
         "## Done\n\n- [x] **Book the room** [work]: Owner Person, done 02-Dec-2026\n")
(KIT / "QUEUE.md").write_text(QUEUE)
when = "2026-12-01T10:00:00"
log = [{"when": when, "id": "A1", "decision": "approved", "action": "Send the DR runbook", "owner": "owner",
        "due": "05-Dec-2026", "project": "orders", "file": "/x/meetings/sync.md", "quote": "SECRET QUOTE ONE"},
       {"when": when, "id": "A2", "decision": "approved", "action": "Update the capacity model for Q1", "owner": "owner",
        "project": "orders", "quote": "SECRET QUOTE TWO"},
       {"when": when, "id": "A3", "decision": "approved", "action": "Vendor quote for licences", "owner": "vendor",
        "project": "orders"},
       {"when": when, "id": "A4", "decision": "approved", "action": "Draft the migration cutover plan", "owner": "owner",
        "project": "orders"},
       {"when": when, "id": "A5", "decision": "approved", "action": "Book the room", "owner": "owner"},
       {"when": when, "id": "A6", "decision": "approved", "action": "Gone from the list", "owner": "owner"},
       {"when": when, "id": "A7", "decision": "approved", "action": "Chase the firewall request", "owner": "owner",
        "due": "04-Dec-2026", "project": "orders"},
       {"when": when, "id": "A8", "decision": "dropped", "action": "Dropped one", "owner": "owner"}]
(KIT / ".install/actions/log.jsonl").write_text("\n".join(json.dumps(e) for e in log) + "\n")
proj = LIB / "artifacts/orders"
(proj / "drafts").mkdir(parents=True)
(proj / "meetings").mkdir()
(proj / "drafts/dr-runbook.md").write_text("# DR runbook\n")
stamp(proj / "drafts/dr-runbook.md", "2026-12-04T09:00:00")
(proj / "capacity-model.xlsx").write_bytes(b"not really a spreadsheet")
stamp(proj / "capacity-model.xlsx", "2026-11-20T09:00:00")         # before the approval: not evidence
(proj / "drafts/plan-notes.md").write_text("Notes: the migration cutover plan is drafted below.\n")
stamp(proj / "drafts/plan-notes.md", "2026-12-06T09:00:00")
(proj / "meetings/sync.md").write_text("- [action] Send the DR runbook | owner: owner\n")
stamp(proj / "meetings/sync.md", "2026-12-08T09:00:00")
sent = "=== message\n".join([
    M("Owner Person <me@example.com>", "Fri 05-Dec-2026 09:00", "RE: Capacity model",
      "Attached is the updated capacity model for Q1.\n\n> Can you update the capacity model?"),
    M("Owner Person <me@example.com>", "Mon 30-Nov-2026 09:00", "Firewall request", "Sent the firewall request."),
])
inbox = M("Vendor Rep <rep@example.com>", "Wed 03-Dec-2026 09:00", "Licences quote", "Here is the quote for the licences.")
(TMP / "sent.txt").write_text(sent)
(TMP / "inbox.txt").write_text(inbox)
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11")


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV)


r = run("list", "--sent", TMP / "sent.txt", "--inbox", TMP / "inbox.txt", "--json")
ok(r.returncode == 0, "runs", r.stderr)
rows = {x["id"]: x for x in json.loads(r.stdout or "[]")}
ok(set(rows) == {"A1", "A2", "A3", "A4", "A5", "A6", "A7"}, "approved actions only (a dropped one isn't listed)", rows.keys())
ok(rows["A1"]["status"] == "likely done" and rows["A1"]["evidence"][0]["what"] == "drafts/dr-runbook.md",
   "a document named for the action, changed since: likely done", rows["A1"])
ok(rows["A2"]["status"] == "likely done" and rows["A2"]["evidence"][0]["kind"] == "mail you sent",
   "your sent mail says it's attached: likely done", rows["A2"])
ok(all(e["what"] != "capacity-model.xlsx" for e in rows["A2"]["evidence"]), "a file changed before the approval isn't evidence")
ok(rows["A3"]["status"] == "likely done" and rows["A3"]["evidence"][0]["kind"] == "mail you received",
   "someone else's action: their mail says it's here", rows["A3"])
ok(rows["A4"]["status"] == "maybe done" and rows["A4"]["evidence"][0]["what"] == "drafts/plan-notes.md",
   "a document whose text has every key word: maybe done", rows["A4"])
ok(rows["A5"]["status"] == "done", "already ticked: done")
ok(rows["A6"]["status"] == "not in the queue", "edited away: not in the queue")
ok(rows["A7"]["status"] == "still open" and not rows["A7"]["evidence"], "sent mail from before the approval doesn't count",
   rows["A7"])
ok(not any(e["what"].startswith("meetings/") for x in rows.values() for e in x["evidence"]), "the minutes don't count")
r = run("--write", "--sent", TMP / "sent.txt", "--inbox", TMP / "inbox.txt")
rep = KIT / "briefs/closure-2026-12-11.md"
ok(r.returncode == 0 and rep.exists() and (KIT / "briefs/closure-latest.json").exists(), "--write saves both files", r.stderr)
t = rep.read_text()
ok("[work]" in t.splitlines()[0] and "## Likely done" in t and "## Still open" in t, "report sections", t[:500])
ok("due 04-Dec-2026 (overdue)" in t, "an open action past its due date is overdue")
ok("SECRET QUOTE" not in t and "SECRET QUOTE" not in (KIT / "briefs/closure-latest.json").read_text(),
   "kit-actions' quotes never appear")
ok("Book the room" not in t and "Gone from the list" not in t, "done and missing ones are left out of the report")
latest = json.loads((KIT / "briefs/closure-latest.json").read_text())
ok(latest["counts"] == {"likely done": 3, "maybe done": 1, "still open": 1} and latest["overdue"] == 1,
   "the latest file's counts", latest["counts"])
r = run("--brief", "--sent", TMP / "sent.txt", "--inbox", TMP / "inbox.txt")
lines = r.stdout.strip().splitlines()
ok(lines[0] == "Meeting actions" and all(x.startswith("[work] ") for x in lines[1:]), "brief lines are [work]", lines)
ok("3 likely done, 1 maybe done, 1 still open; 1 open past their due date." in r.stdout, "brief counts", r.stdout)
r = run("--brief")
ok("Not read" not in r.stdout and r.returncode == 0, "the brief works without mail")
r = run("show", "A2", "--sent", TMP / "sent.txt")
ok("mail you sent 05-Dec-2026: RE: Capacity model" in r.stdout and "key words: capacity, model, q1" in r.stdout,
   "show gives the evidence and the key words", r.stdout)
r = run("close", "A1", "--sent", TMP / "sent.txt")
ok("would tick \"Send the DR runbook\"" in r.stdout and (KIT / "QUEUE.md").read_text() == QUEUE,
   "close without --yes changes nothing", r.stdout)
r = run("close", "A1", "A5", "--yes")
q = (KIT / "QUEUE.md").read_text()
done = q.split("## Done", 1)[1]
ok(r.returncode == 0 and "- [x] **Send the DR runbook** [work]: Owner Person, done 11-Dec-2026 (added 01-Dec-2026)" in done,
   "close --yes moves it to Done, [work] kept", q)
ok("Closed 11-Dec-2026 with kit-closure (A1): document" in done and "  - From sync.md" in done,
   "the evidence and the to-do's own lines go with it")
ok("**Send the DR runbook**" not in q.split("## Waiting on others")[0].split("## Owner Person")[1], "no longer open")
ok("A5: already done" in r.stdout, "an already-ticked one is left alone")
r = run("close", "A99", "--yes")
ok(r.returncode == 2 and "no approved action A99" in r.stderr, "an unknown id says so")
r = run("list", "--project", "nothere", "--json")
ok(json.loads(r.stdout) == [], "--project filters")

# Same titles in different projects and sections (1.8.26): the action's ID decides, and an older match by title
# alone is refused when more than one open to-do fits.
QUEUE2 = ("# Queue\n\n## Owner Person\n\n"
          "- [ ] **Send the deck** [work] (added 01-Dec-2026)\n"
          "  - From alpha.md (line 3), approved 01-Dec-2026 (kit-actions B1)\n"
          "- [ ] **Send the deck** [work] (added 02-Dec-2026)\n\n"
          "## Waiting on others\n\n"
          "- [ ] **Send the deck** [work]: waiting on Dana since 02-Dec-2026 (added 02-Dec-2026)\n"
          "  - From beta.md (line 7), approved 02-Dec-2026 (kit-actions B2)\n"
          "- [ ] **Review the budget** [work] (added 01-Dec-2026)\n"
          "- [ ] **Review the budget** [work] (added 03-Dec-2026)\n\n"
          "## Done\n")
(KIT / "QUEUE.md").write_text(QUEUE2)
log2 = [{"when": when, "id": "B1", "decision": "approved", "action": "Send the deck", "owner": "owner",
         "project": "alpha", "file": "/x/alpha.md", "section": "Owner Person"},
        {"when": when, "id": "B2", "decision": "approved", "action": "Send the deck", "owner": "Dana",
         "project": "beta", "file": "/x/beta.md", "section": "Waiting on others"},
        {"when": when, "id": "B3", "decision": "approved", "action": "Review the budget", "owner": "Dana",
         "project": "beta"},
        {"when": when, "id": "B4", "decision": "approved", "action": "Send the deck", "owner": "owner",
         "project": "gamma", "file": "/x/gamma.md", "section": "Owner Person"}]
(KIT / ".install/actions/log.jsonl").write_text("\n".join(json.dumps(e) for e in log2) + "\n")
r = run("list", "--json", "--all")
rows = {x["id"]: x for x in json.loads(r.stdout or "[]")}
ok(rows.get("B2", {}).get("section") == "Waiting on others", "same title: B2's to-do is found by its ID, in its own section",
   rows.get("B2"))
ok(rows.get("B3", {}).get("status") == "unclear" and "2 open to-dos" in rows["B3"].get("note", ""),
   "two hand-filed to-dos with the action's title: unclear", rows.get("B3"))
r = run("close", "B2", "--yes")
q = (KIT / "QUEUE.md").read_text()
done = q.split("## Done", 1)[1]
ok("(kit-actions B2)" in done and "(kit-actions B1)" in q.split("## Waiting on others")[0],
   "close B2 ticks the Waiting on others to-do, not B1's with the same title", q)
r = run("close", "B3", "--yes")
q2 = (KIT / "QUEUE.md").read_text()
ok("not ticked" in r.stdout and q2 == q, "close refuses an unclear match and changes nothing", r.stdout)
r = run("close", "B4", "--yes")
q3 = (KIT / "QUEUE.md").read_text()
owner_part = q3.split("## Waiting on others")[0]
ok("(kit-actions B1)" in owner_part and owner_part.count("**Send the deck**") == 1
   and q3.split("## Done", 1)[1].count("**Send the deck**") == 2,
   "a match by title skips a to-do that carries another action's ID", q3)
shutil.rmtree(TMP)
print(f"\nkit-closure tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
