#!/usr/bin/env python3
"""Commitment verdicts ask (1.8.27): `kit-commitments mark` is registered as a change, so Claude Code asks before
each one, Kit's unattended runs are denied it, and each verdict is logged with who gave it. The installer's effective
rules on a fresh install and on an upgrade from a version that allowed it (the old allow rule is taken out again,
only where Kit's install record shows Kit added it; an owner's own rule of the same text stays). Synthetic home
folder; nothing outside it is touched.

  python3 tests/test_commitment_rules.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SETUP = REPO / "shared/kit_setup.py"
sys.path.insert(0, str(REPO / "shared"))
import kit_permissions as kp  # noqa: E402
import kit_setup  # noqa: E402

P = F = 0
RULE = "Bash(kit-commitments mark *)"


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-commit-rules-"))


def home(name):
    h = TMP / name
    (h / "Claude/Agents/kit").mkdir(parents=True)
    (h / ".claude").mkdir(parents=True)
    return h


def activate(h):
    env = dict(os.environ, KIT_DIR=str(h / "Claude/Agents/kit"), HOME=str(h), USERPROFILE=str(h),
               PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(SETUP), "activate"], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout + r.stderr


def perms(h):
    return json.loads((h / ".claude/settings.json").read_text())["permissions"]


# ---- the lists the registry writes
ok(RULE in kit_setup.ASK and RULE not in kit_setup.ALLOW, "mark asks, and is no longer allowed")
ok({"Bash(kit-commitments sweep)", "Bash(kit-commitments sweep *)"} <= set(kit_setup.ALLOW),
   "sweep still runs without asking")
ok(RULE in kit_setup.RETIRED_ALLOW, "the old allow rule is retired on upgrade")
ok(("kit-commitments mark", "your verdicts on proposed commitments") in kp.RECORD_COMMANDS,
   "unattended runs are denied it")

# ---- a fresh install
h = home("fresh")
(h / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
rc, out = activate(h)
p = perms(h)
ok(rc == 0 and RULE in p["ask"] and RULE not in p["allow"], "fresh install: mark asks", out)

# ---- an upgrade from a version that allowed it: Kit's own allow rule is taken out, and the ask rule goes in
h = home("upgrade")
(h / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
rc, out = activate(h)
man_path = kit_setup.MANIFEST.relative_to(kit_setup.HOME)   # the install record, in this test's home
man_path = h / man_path
man = json.loads(man_path.read_text()) if man_path.exists() else None
ok(man is not None and "settings" in man, "the install record is there", man_path)
data = json.loads((h / ".claude/settings.json").read_text())
data["permissions"]["allow"].append(RULE)            # as 1.8.26 left it: Kit's own allow rule
data["permissions"]["ask"] = [r for r in data["permissions"]["ask"] if r != RULE]
(h / ".claude/settings.json").write_text(json.dumps(data))
man["settings"]["added"]["allow"].append(RULE)
man["settings"]["added"]["ask"] = [r for r in man["settings"]["added"].get("ask", []) if r != RULE]
man_path.write_text(json.dumps(man))
rc, out = activate(h)
p = perms(h)
ok(rc == 0 and RULE not in p["allow"] and RULE in p["ask"], "upgrade: Kit's old allow rule is gone and mark asks",
   (p.get("allow", [])[-5:], out[-400:]))

# ---- an owner's own allow rule of the same text stays (their decision), and Kit doesn't add the ask back over it
h = home("owner")
(h / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls)", RULE]}}))
rc, out = activate(h)
p = perms(h)
ok(rc == 0 and RULE in p["allow"] and RULE not in p.get("ask", []),
   "an owner's own allow rule for mark is the owner's decision, and stays", (out[-400:], p.get("ask", [])[:3]))

# ---- each verdict is logged with who gave it
kit = TMP / "kit-log"
(kit / "briefs").mkdir(parents=True)
env = dict(os.environ, KIT_DIR=str(kit), HOME=str(TMP / "h"), PYTHONDONTWRITEBYTECODE="1")
import kit_commitments as kc  # noqa: E402
kc.write_pending([{"id": "C1", "status": "proposed", "action": "Send the deck", "role": "self", "due": "no date",
                   "source": "Claude session 01-Dec-2026", "found": "01-Dec-2026"}], kit)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-commitments"), "mark", "C1", "confirmed"],
                   capture_output=True, text=True, env=env, timeout=60)
log = kit / ".install/commitments/log.jsonl"
rows = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
ok(r.returncode == 0 and rows and rows[-1]["id"] == "C1" and rows[-1]["decision"] == "confirmed"
   and rows[-1]["was"] == "proposed" and rows[-1]["by"] == "the owner, in a session",
   "a verdict is logged with who gave it", (r.stdout + r.stderr, rows))
if os.name != "nt":
    ok(log.stat().st_mode & 0o077 == 0, "the log is owner-only")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\ncommitment rule tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
