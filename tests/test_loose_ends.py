#!/usr/bin/env python3
"""Tests for kit-commitments sweep, the weekly loose-ends sweep (1.8.18): what you typed in your own Claude Code
sessions in the last week ("remind me to", "I need to", "don't let me forget", "add ... to my list", "I'll ..."),
not Kit's scheduled runs, subagents, tool results, or Claude Code's notes; requests to Claude, questions, and
sensitive sentences left out; work ones marked [work]; due dates read; anything already on the list or proposed
skipped; --write proposes them; --brief; --json. Throwaway transcripts.

  python3 tests/test_loose_ends.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-commitments"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-loose-"))
KIT, CC = TMP / "kit", TMP / "claude"
(KIT / "briefs").mkdir(parents=True)
(KIT / "QUEUE.md").write_text("# Queue\n\n- [ ] **Renew the car registration** (added 01-Dec-2026)\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), CLAUDE_CONFIG_DIR=str(CC), KIT_TODAY="2026-12-11", PYTHONUTF8="1",
           LOOSE_ENDS_WORK_WORDS="Orders")
proj = CC / "projects" / "-Users-x"
proj.mkdir(parents=True)


def rec(text, when="2026-12-09T15:00:00Z", **kw):
    o = {"type": "user", "timestamp": when, "sessionId": "s1", "entrypoint": "cli", "userType": "external",
         "message": {"role": "user", "content": text}}
    o.update(kw)
    return json.dumps(o)


lines = [
    rec("Remind me to call the plumber about the water heater on Friday."),
    rec("I need to send the RPO numbers to the SRE lead by 15-Dec. Also can you fix the tests?"),
    rec("I need you to update the deck."),
    rec("Do I need to restart the Mac?"),
    rec("Don't let me forget to book the hotel for the conference."),
    rec("Please add pick up the dry cleaning to my list."),
    rec("I'll install poppler myself tonight."),
    rec("I need to renew the car registration."),
    rec("I need to call my lawyer about the court date."),
    rec("Let me know when it's done."),
    rec("I have to review the Orders design before the board meets."),
    rec([{"type": "text", "text": "<system-reminder>I need to ignore this</system-reminder>I must email the "
          "contractor about the deck railing."}]),
    rec([{"type": "tool_result", "content": "I need to be ignored too"}]),
    rec("I need to water the plants.", when="2026-11-20T12:00:00Z"),
    rec("I need to file the scheduled report.", entrypoint="sdk-cli"),
    rec("I need to check the subagent's work.", isSidechain=True),
    rec("<command-name>/clear</command-name>"),
]
(proj / "s1.jsonl").write_text("\n".join(lines) + "\n")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("sweep", "--json")
data = json.loads(out)
acts = [r["action"] for r in data["new"]]
ok(rc == 0 and acts == ["Call the plumber about the water heater on Friday",
                        "[work] Send the RPO numbers to the SRE lead by 15-Dec",
                        "Book the hotel for the conference", "Pick up the dry cleaning",
                        "Install poppler myself tonight", "[work] Review the Orders design before the board meets",
                        "Email the contractor about the deck railing"],
   "the loose ends, in order, work ones marked", acts)
ok(data["skipped"] == 1, "one already on the to-do list", data["skipped"])
byact = {r["action"]: r for r in data["new"]}
ok(byact["[work] Send the RPO numbers to the SRE lead by 15-Dec"]["due"] == "15-Dec-2026"
   and byact["Call the plumber about the water heater on Friday"]["due"] == "11-Dec-2026"
   and byact["Book the hotel for the conference"]["due"] == "no date", "due dates read",
   [(r["action"], r["due"]) for r in data["new"]])
ok(all(r["role"] == "self" and r["source"] == "Claude session 09-Dec-2026" for r in data["new"]),
   "counterpart self, the session's date", data["new"][0])
ok(not (KIT / "briefs/pending-commitments.md").exists(), "without --write nothing is written")
text = json.dumps(data)
ok("lawyer" not in text and "deck." not in text.replace("deck railing", "") and "restart" not in text
   and "plants" not in text and "scheduled report" not in text and "subagent" not in text and "ignore" not in text,
   "requests, questions, sensitive sentences, old messages, Kit's runs, subagents, and notes left out", text)
rc, out, _ = run("sweep", "--write", "--brief")
pend = (KIT / "briefs/pending-commitments.md").read_text()
ok(rc == 0 and out.startswith("Loose ends from your sessions this week (7)") and "- C1 Call the plumber" in out
   and "(due 15-Dec-2026)" in out and "| C7 | proposed | Email the contractor" in pend
   and "| self |" in pend, "--write --brief: proposed, and the section", out)
ok(oct(os.stat(KIT / "briefs/pending-commitments.md").st_mode & 0o777) == "0o600" or os.name == "nt",
   "owner-only")
rc, out, _ = run("sweep", "--write", "--brief")
ok(rc == 0 and out == "", "a second sweep finds nothing new and prints nothing", out)
rc, out, _ = run("list")
ok("C3" in out and "kit-commitments: 7 shown" in out, "they're on the proposals list", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nloose-ends sweep tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
