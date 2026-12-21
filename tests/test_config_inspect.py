#!/usr/bin/env python3
"""Tests the configuration inspector (kit-config inspect, kit_inspect, 1.8.42): each setting's value and where it
came from in the scheduled runs, your terminal, and Claude Code; where they'd disagree; settings set in an
environment; config lines Kit doesn't know; a credential's key left out and a value that looks like one masked;
the Windows rule (run.ps1 reads the config file, the Python commands it starts read the user environment first).
Everything in a throwaway home and Kit folder.
  python3 tests/test_config_inspect.py
"""
import json
import os
import pathlib
import plistlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_inspect as ki  # noqa: E402

TOOL = REPO / "shared/bin/kit-config"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-900:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home = tmp / "home"
kit = home / "Claude/Agents/kit"
conf = kit / ".install/shared/morning/config"
conf.parent.mkdir(parents=True)
fake_key = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
conf.write_text("\n".join([
    'OWNER_NAME="Pat"',
    'DELIVERY="local"',
    'QUIET_DAY=""',
    'PUBLISH_PERSONAL="off"',
    'TEXTBACK="on"',
    f'SECOND_OPINION_PROFILE="{fake_key}"',
    'NOT_A_REAL_SETTING="1"',
    'LOGOS_API_TOKEN="hidden-value-123"',
    'ALLOW_TOOLS_PREACH="Read"',
    'SERMON_DAY="6"',
]) + "\n", encoding="utf-8")
ext = kit / ".install/schema.d"                      # this Kit's own settings, as the health check reads them
ext.mkdir(parents=True)
(ext / "mine.json").write_text(json.dumps({"config": {"properties": {"SERMON_DAY": {
    "type": "string", "description": "The day the sermon is written.", "x-kit": {"group": "advanced",
                                                                                 "label": "Sermon day"}}}}}),
    encoding="utf-8")
agents = home / "Library/LaunchAgents"
agents.mkdir(parents=True)
with open(agents / "com.pat.kit.morning.plist", "wb") as f:
    plistlib.dump({"Label": "com.pat.kit.morning", "ProgramArguments": ["/bin/zsh", "run.sh"],
                   "EnvironmentVariables": {"DELIVERY": "imessage", "WSJF_BRIEF": "off", "PATH": "/usr/bin"}}, f)
(home / ".zshrc").write_text('export PUBLISH_PERSONAL="on"\nexport UNRELATED=1\n# export QUIET_DAY=on\n',
                             encoding="utf-8")
(home / ".claude").mkdir()
(home / ".claude/settings.json").write_text(json.dumps({"env": {"TEXTBACK": "off"}, "permissions": {}}),
                                            encoding="utf-8")

# ---- inside Claude Code on a Mac or Linux ---------------------------------------------------------------------
rep = ki.inspect(kit, home=home, environ={"CLAUDECODE": "1", "HOME": str(home)})
rows = {r["key"]: r for r in rep["settings"]}
ok(rep["counts"]["settings"] > 100 and "OWNER_NAME" in rows, "every setting Kit knows", rep["counts"])
d = rows["DELIVERY"]["places"]
ok(d["scheduled"][0] == "local" and "config file, line 2" in d["scheduled"][1],
   "the scheduled runs: a line in the config file wins over the job's own environment (run.sh sources it after)", d)
w = rows["WSJF_BRIEF"]["places"]
ok(w["scheduled"] == ("off", "the morning job's launchd environment") and rows["WSJF_BRIEF"]["disagree"],
   "a key the file doesn't have keeps the job's value, and the others don't see it", w)
p = rows["PUBLISH_PERSONAL"]["places"]
ok(p["terminal"] == ("on", "exported in ~/.zshrc") and p["scheduled"][0] == "off" and p["claude"][0] == "off",
   "your terminal: what its startup files export comes first", p)
t = rows["TEXTBACK"]["places"]
ok(t["claude"] == ("off", "the env in ~/.claude/settings.json") and t["terminal"][0] == "on",
   "Claude Code: the env in its settings comes first", t)
q = rows["QUIET_DAY"]["places"]
ok(q["scheduled"][1].startswith("the default") and not rows["QUIET_DAY"]["disagree"],
   "an empty line means the default, and a commented-out export doesn't count", q)
dis = {r["key"] for r in rep["disagree"]}
ok({"WSJF_BRIEF", "PUBLISH_PERSONAL", "TEXTBACK"} <= dis and "OWNER_NAME" not in dis,
   "where they'd disagree", sorted(dis))
ok("LOGOS_API_TOKEN" not in rows and "hidden-value-123" not in json.dumps(rep), "a credential's key is left out")
ok(rows["SECOND_OPINION_PROFILE"]["places"]["scheduled"][0] == ki.ks.MASK and fake_key not in json.dumps(rep),
   "a value that looks like a credential is masked", rows["SECOND_OPINION_PROFILE"]["places"])
ok([tuple(x) for x in rep["unknown"]] == [("NOT_A_REAL_SETTING", "the config file, line 7")],
   "a config line that isn't a setting Kit knows", rep["unknown"])
ok(rows.get("SERMON_DAY", {}).get("places", {}).get("scheduled", ("",))[0] == "6"
   and rows.get("ALLOW_TOOLS_PREACH", {}).get("places", {}).get("terminal", ("",))[0] == "Read",
   "this Kit's own settings (.install/schema.d) and a run's own (ALLOW_TOOLS_<RUN>) are settings, not typos",
   [k for k in rows if k in ("SERMON_DAY", "ALLOW_TOOLS_PREACH")])
text = ki.render(rep)
ok("would disagree" in text and "PUBLISH_PERSONAL" in text and "NOT_A_REAL_SETTING (line 7)" in text and
   fake_key not in text, "the report", text)
text = ki.render(rep, keys=["publish_personal", "logos_api_token", "nope"])
ok("your terminal" in text and "exported in ~/.zshrc" in text and "LOGOS_API_TOKEN: a credential, left out" in text
   and "NOPE: not a setting Kit knows" in text, "KEY... shows those settings in each place", text)

# ---- this terminal (not inside Claude Code): its own environment ------------------------------------------------
rep = ki.inspect(kit, home=home, environ={"HOME": str(home), "OWNER_NAME": "Patricia"})
rows = {r["key"]: r for r in rep["settings"]}
ok(rows["OWNER_NAME"]["places"]["terminal"] == ("Patricia", "this terminal's environment") and
   rows["PUBLISH_PERSONAL"]["places"]["terminal"][0] == "off",
   "run in a terminal, that terminal's own environment is the answer (not the startup files)",
   rows["OWNER_NAME"]["places"])

# ---- Windows: run.ps1 reads the file; the Python commands it starts read the user environment first ----------------
rep = ki.inspect(kit, home=home, environ={"CLAUDECODE": "1"}, user_env={"DELIVERY": "sms", "Path": "C:\\"})
d = {r["key"]: r for r in rep["settings"]}["DELIVERY"]["places"]
ok(d["runner"][0] == "local" and d["scheduled"] == ("sms", "your Windows user environment"),
   "on Windows a user environment variable wins for Kit's commands but not for run.ps1: a disagreement", d)

# ---- kit-config inspect -------------------------------------------------------------------------------------------
env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE",)}
env.update(HOME=str(home), KIT_DIR=str(kit), PYTHONUTF8="1", USERPROFILE=str(home))
for k in ("DELIVERY", "PUBLISH_PERSONAL", "TEXTBACK", "QUIET_DAY", "WSJF_BRIEF", "OWNER_NAME"):
    env.pop(k, None)
r = subprocess.run([sys.executable, str(TOOL), "inspect"], capture_output=True, text=True, env=env, timeout=120)
ok(r.returncode == 0 and "kit-config inspect:" in r.stdout and "TEXTBACK" in r.stdout, "kit-config inspect",
   r.stdout + r.stderr)
r = subprocess.run([sys.executable, str(TOOL), "inspect", "DELIVERY", "--json"], capture_output=True, text=True,
                   env=env, timeout=120)
data = json.loads(r.stdout)
ok(r.returncode == 0 and [s["key"] for s in data["settings"]] == ["DELIVERY"], "--json, for the keys asked", r.stdout)
r = subprocess.run([sys.executable, str(TOOL), "inspect", "--all"], capture_output=True, text=True, env=env,
                   timeout=120)
ok(r.returncode == 0 and "Every setting:" in r.stdout and "OWNER_NAME" in r.stdout, "--all", r.stdout[-300:])
ok(conf.read_text(encoding="utf-8").count("\n") == 10, "and nothing is changed")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nconfiguration inspector tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
