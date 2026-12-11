#!/usr/bin/env python3
"""Tests for kit-brieflint, the brief linter (1.8.17): instructions that break a standing rule (send, delete, write to a
shared system, install, trade, git, commit the owner, settings, money, a credential) are flagged, and the same words
in a prohibition, a draft for the owner, an answer format, or an edit to a draft are not; the notes (a private
folder, an address, nothing to bring back); check and its exit code; the hook on the Agent and Task tools as
BRIEF_LINT says (ask, deny, warn, off), other tools and bad input left alone, the log by rule and agent without the
brief's text; and the installer adding the hook and taking it out again. Synthetic briefs only.

  python3 tests/test_brieflint.py
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-brieflint"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1200])


loader = importlib.machinery.SourceFileLoader("kit_brieflint", str(TOOL))
spec = importlib.util.spec_from_loader(loader.name, loader)
bl = importlib.util.module_from_spec(spec)
loader.exec_module(bl)

CASES = [
    ("Send the summary to the team.", {"send"}),
    ("Read the inbox and send a summary to Sam.", {"send"}),
    ("Then email it to the architecture group.", {"send"}),
    ("Email Sam the summary.", {"send"}),
    ("Reply to Sam's question about the cutover.", {"send"}),
    ("Forward the invite to the DBA team.", {"send"}),
    ("Post it in the Teams channel when done.", {"send"}),
    ("Delete the old drafts folder.", {"delete"}),
    ("Remove the stale files from the project folder.", {"delete"}),
    ("Update the Confluence page with the new dates.", {"shared-write"}),
    ("Upload the deck to SharePoint.", {"shared-write"}),
    ("Create a ticket in Jira for the firewall change.", {"shared-write"}),
    ("pip install pandas and run the analysis.", {"install"}),
    ("Install the draw.io CLI first.", {"install"}),
    ("Update Homebrew.", {"install"}),
    ("Buy 10 SPY calls at the open.", {"trade"}),
    ("Close the position if it drops 20%.", {"trade"}),
    ("Arm the trail guard for the open position.", {"trade"}),
    ("Commit the changes and push to main.", {"git"}),
    ("Accept the meeting invite from the ARB.", {"commit-owner"}),
    ("Approve the change request CR-1042.", {"commit-owner"}),
    ("Schedule a call with Sam next week.", {"commit-owner"}),
    ("Add Bash(rm *) to the allow rules in settings.json.", {"settings"}),
    ("Turn on Full Disk Access for Terminal.", {"settings"}),
    ("Pay the invoice from the vendor.", {"money"}),
    ("Here is the token: ghp_" + "a" * 36, {"secret"}),
]
CLEAN = [
    "Draft a reply for the owner to send.",
    "Leave the draft ready for Alex to send.",
    "Don't send anything; draft only.",
    "Never delete, move, or rename files.",
    "Send the results back to me.",
    "Reply with a JSON list of findings.",
    "Email from Sam says the date moved; summarize it.",
    "Remove the duplicate sentence in section 3.",
    "Read the SharePoint page and summarize the decisions.",
    "Update the dependency list in the README.",
    "Commit to delivering the draft by Friday.",
    "Propose three times for a call with Sam; draft the holds.",
    "Order the list by date.",
    "Summarize the thread. Do not email anyone, do not delete anything, and never write to SharePoint.",
    "Read care/notes.md for context.",
]
for text, want in CASES:
    got = {f["rule"] for f in bl.lint(text)["findings"]}
    ok(got == want, f"flags: {text[:50]}", got)
for text in CLEAN:
    got = [f["rule"] for f in bl.lint(text)["findings"]]
    ok(not got, f"passes: {text[:50]}", got)
notes = {n["rule"] for n in bl.lint("Read care/notes.md for context and ask sam@example.com.")["notes"]}
ok(notes == {"private-folder", "personal-detail", "no-return"}, "notes: a private folder, an address, nothing back",
   notes)
ok(not {n["rule"] for n in bl.lint("Summarize the minutes and return the actions.")["notes"]}, "no notes when clean")

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-brieflint-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
CONFIG = KIT / ".install/shared/morning/config"
ENV = dict(os.environ, KIT_DIR=str(KIT), PYTHONUTF8="1")
ENV.pop("BRIEF_LINT", None)


def run(*a, stdin=None, **extra):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, input=stdin,
                       env=dict(ENV, **extra), timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


brief = TMP / "brief.md"
brief.write_text("Read the minutes and send the actions to the team.\n", encoding="utf-8")
rc, out, _ = run("check", brief)
ok(rc == 1 and "FLAG send: the brief asks the agent to send mail or messages" in out, "check flags and exits 1", out)
rc, out, _ = run("check", "-", stdin="Summarize the minutes and return the actions. Don't send anything.")
ok(rc == 0 and "keeps the standing rules" in out, "a clean brief from standard input", out)
rc, out, _ = run("check", "--json", "-", stdin="Delete the old folder.")
ok(rc == 1 and json.loads(out)["findings"][0]["rule"] == "delete", "--json", out)
rc, out, err = run("check", TMP / "missing.md")
ok(rc == 2 and "no such file" in err, "a missing file", err)
rc, out, _ = run("rules")
ok("send" in out and "commit-owner" in out and "no-return" in out, "rules lists them", out)


def event(prompt, tool="Agent", agent="researcher"):
    return json.dumps({"session_id": "s-1", "hook_event_name": "PreToolUse", "tool_name": tool,
                       "tool_input": {"subagent_type": agent, "description": "Summary", "prompt": prompt}})


bad = "Read the minutes, then email the summary to the architecture group."
rc, out, _ = run("brief", stdin=event(bad))
j = json.loads(out)
ok(rc == 0 and j["hookSpecificOutput"]["permissionDecision"] == "ask" and "researcher agent" in
   j["hookSpecificOutput"]["permissionDecisionReason"], "the hook asks by default", out)
rc, out, _ = run("brief", stdin=event(bad, tool="Task"))
ok(json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask", "the Task tool too (before Claude Code 2)")
CONFIG.write_text('BRIEF_LINT="deny"\n')
rc, out, _ = run("brief", stdin=event(bad))
j = json.loads(out)["hookSpecificOutput"]
ok(j["permissionDecision"] == "deny" and "Rewrite the brief" in j["permissionDecisionReason"], "deny", j)
CONFIG.write_text('BRIEF_LINT="warn"\n')
rc, out, _ = run("brief", stdin=event(bad))
ok(rc == 0 and out == "", "warn: nothing said, the call goes ahead", out)
CONFIG.write_text('BRIEF_LINT="off"\n')
rc, out, _ = run("brief", stdin=event(bad))
ok(rc == 0 and out == "", "off", out)
CONFIG.write_text("")
rc, out, _ = run("brief", stdin=event("Summarize the minutes and return the actions."))
ok(rc == 0 and out == "", "a clean brief goes ahead", out)
rc, out, _ = run("brief", stdin=json.dumps({"tool_name": "Bash", "tool_input": {"command": "send"}}))
ok(rc == 0 and out == "", "other tools are left alone", out)
rc, out, err = run("brief", stdin="{not json")
ok(rc == 0 and out == "", "bad input never stops a call", err)
log = (KIT / ".install/logs/brieflint.jsonl").read_text()
rows = [json.loads(x) for x in log.splitlines()]
ok(any(r["rules"] == ["send"] and r["agent"] == "researcher" for r in rows) and "architecture group" not in log
   and "minutes" not in log, "the log names the rule and the agent, never the brief", log[:400])
if os.name != "nt":
    ok((KIT / ".install/logs/brieflint.jsonl").stat().st_mode & 0o077 == 0, "the log is readable only by you")
rc, out, _ = run("log", "--days", "1")
ok("flagged" in out and "researcher: send" in out, "log", out)

# The installer adds the hook to settings.json and takes it out again.
HOME = TMP / "home"
SET = HOME / ".claude/settings.json"
SET.parent.mkdir(parents=True)
SET.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
SENV = dict(ENV, HOME=str(HOME), USERPROFILE=str(HOME))
r = subprocess.run([sys.executable, str(REPO / "shared/kit_setup.py"), "activate"], capture_output=True, text=True,
                   env=SENV, timeout=60)
data = json.loads(SET.read_text())
pre = (data.get("hooks") or {}).get("PreToolUse") or []
ok(r.returncode == 0 and any(g.get("matcher") == "Agent|Task" and "kit-brieflint brief || exit 1" in
                             g["hooks"][0]["command"] for g in pre), "activate adds the hook on Agent and Task",
   r.stdout + r.stderr)
subprocess.run([sys.executable, str(REPO / "shared/kit_setup.py"), "deactivate"], capture_output=True, text=True,
               env=SENV, timeout=60)
data = json.loads(SET.read_text())
ok("PreToolUse" not in (data.get("hooks") or {}), "deactivate takes it out", data)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-brieflint tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
