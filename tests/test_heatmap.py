#!/usr/bin/env python3
"""Tests kit-heatmap (who you owe a reply) with synthetic mail, a meeting-actions log, and a queue.
  python3 tests/test_heatmap.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-heatmap"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


def M(frm, date, subj, body, to="Owner Person <me@example.com>", cc=""):
    head = f"From:    {frm}\nTo:      {to}\n" + (f"Cc:      {cc}\n" if cc else "") + f"Date:    {date}\nSubject: {subj}\n"
    return head + "-" * 60 + "\n" + body + "\n"


(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/actions").mkdir(parents=True)
(KIT / "briefs").mkdir()
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Owner Person"\n')
(KIT / "QUEUE.md").write_text("# Queue\n\n## Owner Person\n\n"
                              "- [ ] **Send the DR runbook** [work]: due 05-Dec-2026 (added 01-Dec-2026)\n"
                              "  - From platform-sync.md (line 4), approved 01-Dec-2026 (kit-actions A1)\n"
                              "- [x] **Book the room** [work] (added 01-Dec-2026)\n\n## Waiting on others\n\n")
log = [
    {"when": "2026-12-01T10:00:00", "id": "A1", "decision": "approved", "action": "Send the DR runbook",
     "owner": "owner", "due": "05-Dec-2026", "file": "/lib/artifacts/p/meetings/platform-sync.md", "line": 4},
    {"when": "2026-12-01T10:00:00", "id": "A2", "decision": "approved", "action": "Book the room", "owner": "owner"},
    {"when": "2026-12-01T10:00:00", "id": "A3", "decision": "approved", "action": "Vendor quote", "owner": "vendor"},
]
(KIT / ".install/actions/log.jsonl").write_text("\n".join(json.dumps(e) for e in log) + "\n")
inbox = "=== message\n".join([
    M("Dana Reyes <dana@example.com>", "Mon 30-Nov-2026 09:00", "Cutover date", "Can you confirm the cutover date?"),
    M("Dana Reyes <dana@example.com>", "Tue 01-Dec-2026 09:00", "Re: Cutover date", "Any update?\n\n> earlier text"),
    M("Dana Reyes <dana@example.com>", "Wed 02-Dec-2026 09:00", "Budget", "Could you approve the lab budget?"),
    M("Dana Reyes <dana@example.com>", "Thu 03-Dec-2026 09:00", "Licences", "Do you have the licence count?"),
    M("Sam Ito <sam@example.com>", "Tue 08-Dec-2026 09:00", "Design review", "What do you think of section 3?"),
    M("Lee Park <lee@example.com>", "Mon 07-Dec-2026 09:00", "Answered one", "Can you send the diagram?"),
    M("Jo Wren <jo@example.com>", "Mon 07-Dec-2026 09:00", "FYI", "Sharing the notes. Let me know if you have any questions."),
    M("Calendar <calendar-notification@example.com>", "Mon 07-Dec-2026 09:00", "Invitation: sync", "Can you join?"),
    M("Ops <no-reply@example.com>", "Mon 07-Dec-2026 09:00", "Ticket 4", "Can you rate us?"),
    M("Ari Bell <ari@example.com>", "Mon 07-Dec-2026 09:00", "Copied only", "Can you all review?",
      to="Team <team@example.com>", cc="Owner Person <me@example.com>"),
    M("Owner Person <me@example.com>", "Mon 07-Dec-2026 09:00", "Mine", "Can you see this?"),
])
sent = M("Owner Person <me@example.com>", "Tue 08-Dec-2026 10:00", "RE: Answered one", "Here it is.",
         to="Lee Park <lee@example.com>")
(TMP / "inbox.txt").write_text(inbox)
(TMP / "sent.txt").write_text(sent)
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11")


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV)


r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--json")
ok(r.returncode == 0, "runs", r.stderr)
res = json.loads(r.stdout or "{}")
who = {row["who"]: row for row in res.get("rows", [])}
ok("Dana Reyes" in who and who["Dana Reyes"]["owed"] == 3, "three threads owed to one person (a follow-up joins its thread)",
   who.get("Dana Reyes"))
ok(who.get("Dana Reyes", {}).get("heat") == "hot" and who["Dana Reyes"]["oldest"] == 11, "hot: three owed, oldest 11 days")
ok(who.get("Sam Ito", {}).get("heat") == "warm", "warm at 3 days", who.get("Sam Ito"))
ok("Lee Park" not in who, "a reply you sent after it clears it")
ok("Jo Wren" not in who, "'let me know if you have any questions' isn't an ask")
ok(not any("alendar" in w or w == "Ops" for w in who), "calendar invites and no-reply senders are left out")
ok("Owner Person" not in who, "your own messages are skipped")
ok("meeting: platform-sync.md" in who and who["meeting: platform-sync.md"]["owed"] == 1, "an open meeting action of yours")
ok(not any("Book the room" in json.dumps(row) for row in res["rows"]), "a done to-do isn't owed")
ok(not any("Vendor quote" in json.dumps(row) for row in res["rows"]), "someone else's action isn't yours to owe")
ok("@" not in r.stdout, "no addresses kept")
r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--me", "me@example.com", "--json")
res2 = json.loads(r.stdout or "{}")
ok("Ari Bell" not in {row["who"] for row in res2["rows"]}, "--me: a message that only copies you isn't counted")
r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--json")
ok("Ari Bell" in r.stdout, "without --me, a copied message still counts")
r = run("--inbox", TMP / "inbox.txt", "--json")
res3 = json.loads(r.stdout or "{}")
ok(res3["mail_read"] is False and all(row["kind"] == "minutes" for row in res3["rows"]),
   "no --sent: mail is left out, meetings still counted")
ok("no --sent file" in r.stderr, "says why mail was left out")
r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--write")
rep = KIT / "briefs/heatmap-2026-12-11.md"
ok(r.returncode == 0 and rep.exists() and (KIT / "briefs/heatmap-latest.json").exists(), "--write saves both files")
t = rep.read_text()
ok("[work]" in t.splitlines()[0] and "| Dana Reyes | 3 | 11 day(s) | hot |" in t, "the report's table", t[:600])
ok("due 05-Dec-2026 (overdue)" in t, "a meeting action's due date, marked overdue")
ok("earlier text" not in t, "quoted text is never shown")
latest = json.loads((KIT / "briefs/heatmap-latest.json").read_text())
ok(latest["owed"] == res["owed"] and "items" not in latest["rows"][0], "the latest file has counts, not the asks")
if os.name != "nt":
    ok(oct(rep.stat().st_mode & 0o777) == "0o600", "the report is owner-only")
r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--brief")
lines = r.stdout.strip().splitlines()
ok(lines[0] == "Replies you owe" and all(ln.startswith("[work] ") for ln in lines[1:]), "brief lines are [work]", lines)
ok("Hot: Dana Reyes (3, 11 days)" in r.stdout, "the brief names who's hot")
r = run("--inbox", TMP / "inbox.txt", "--sent", TMP / "sent.txt", "--hot", "30", "--json")
ok(json.loads(r.stdout)["rows"][0]["heat"] == "hot", "three owed is hot whatever --hot says")
(KIT / "QUEUE.md").write_text("# Queue\n\n## Owner Person\n\n")
r = run("--brief")
ok(r.returncode == 0 and r.stdout.strip() == "", "nothing owed: the brief says nothing")
shutil.rmtree(TMP)
print(f"\nkit-heatmap tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
