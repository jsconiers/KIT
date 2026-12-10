#!/usr/bin/env python3
"""Tests for kit-commands usage (kit_cmdusage): command names from Claude Code transcripts and timed shell history,
never their arguments; wrappers, assignments, and interpreters unwrapped; your own kit-* commands apart; the window and
the retire list by area. Synthetic transcripts and histories.

  python3 tests/test_cmdusage.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_cmdusage as cu  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


ok(cu.names_in("kit-preach next && kit-wins | head") == ["kit-preach", "kit-wins", "head"], "parts split at && and |")
ok(cu.names_in("FOO=1 sudo env BAR=2 kit-cost check") == ["kit-cost"], "assignments and wrappers unwrapped")
ok(cu.names_in("python3 ~/Claude/Agents/kit/.install/shared/bin/kit-models check") == ["kit-models"],
   "an interpreter running a script counts as the script")
ok(cu.names_in("timeout 30 kit-audit --daily; cd /tmp") == ["kit-audit", "cd"], "timeout's seconds skipped")
ok(cu.names_in('echo "a b" | kit-x') == ["echo", "kit-x"], "quoted words don't break it")

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-cmdusage-"))
HOME = TMP / "home"
proj = HOME / ".claude/projects/-Users-alex"
proj.mkdir(parents=True)
KIT = HOME / "Claude/Agents/kit"
(KIT / ".install/bin").mkdir(parents=True)
(KIT / ".install/bin/kit-secret-tool").write_text("#!/bin/sh\n")
today = dt.date.today()
old = today - dt.timedelta(days=200)


def line(day, cmd):
    return json.dumps({"timestamp": f"{day.isoformat()}T15:00:00Z", "type": "assistant",
                       "message": {"content": [{"type": "tool_use", "name": "Bash",
                                                "input": {"command": cmd, "description": "x"}}]}})


(proj / "s1.jsonl").write_text("\n".join([
    line(today, "kit-docsite status --weeks 3 --secret-argument"),
    line(today, "kit-cost check && kit-cost"),
    line(today, "kit-secret-tool go"),
    line(old, "kit-wins month"),
    json.dumps({"timestamp": today.isoformat() + "T01:00:00Z", "type": "user", "message": {"content": "kit-wins"}}),
]) + "\n")
stamp = int(dt.datetime.combine(today, dt.time(12)).timestamp())
(HOME / ".zsh_history").write_text(f": {stamp}:0;kit-audit --daily\n: {stamp}:0;ls\nkit-ignored-no-time\n")
env = dict(os.environ, HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT))
env.pop("HISTFILE", None)
env.pop("CLAUDE_CONFIG_DIR", None)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-commands"), "usage", "--json"], capture_output=True,
                   text=True, env=env, timeout=60)
j = json.loads(r.stdout) if r.returncode == 0 else {}
used = j.get("used", {})
ok(used.get("kit-cost", {}).get("times") == 2 and used.get("kit-docsite", {}).get("days") == 1,
   "this month: times and days per command", j)
ok("kit-audit" in used, "the terminal's timed history counts", used)
ok("kit-wins" not in used, "a session line from long ago, and a user's message, don't count this month", used)
ok("kit-secret-tool" in j.get("own", {}) and "kit-secret-tool" not in used, "your own commands apart", j.get("own"))
ok("--secret-argument" not in r.stdout and "go" not in json.dumps(j.get("own")), "arguments are never kept")
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-commands"), "usage", "--retire-days", "365", "--json"],
                   capture_output=True, text=True, env=env, timeout=60)
j2 = json.loads(r.stdout)
ok("kit-wins" not in j2["not_used_in_retire_days"] and "kit-wins" in j2["unused_in_window"],
   "used 200 days ago: not to retire over a year, but unused this month", j2["unused_in_window"][:5])
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-commands"), "usage"], capture_output=True, text=True,
                   env=env, timeout=60)
ok(r.returncode == 0 and "kit-cost" in r.stdout and "Your own commands" in r.stdout and "candidates to retire" in r.stdout,
   "the text report", r.stdout[:600] + r.stderr)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-commands usage tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
