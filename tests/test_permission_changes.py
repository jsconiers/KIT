#!/usr/bin/env python3
"""Permission changes on upgrade (1.8.29): each install says what it did to Claude Code's rules (added, retired, kept,
left out because the owner's allow list has them) and which tools the new-tool alarm still holds; it keeps that in
.install/state/permission-changes.json, kit-permissions changes shows it, and the release notes the next brief shows
carry it. Synthetic home folders; nothing outside them is touched.

  python3 tests/test_permission_changes.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SETUP = REPO / "shared/kit_setup.py"
sys.path.insert(0, str(REPO / "shared"))
import kit_setup  # noqa: E402

fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-perm-changes-"))


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if detail:
            print("     " + str(detail)[:1200].replace("\n", "\n     "))


def home(name):
    h = TMP / name
    (h / "Claude/Agents/kit/.install").mkdir(parents=True)
    (h / ".claude").mkdir(parents=True)
    (h / "Claude/Agents/kit/.install/VERSION").write_text("1.8.29\n")
    return h


def env(h):
    return dict(os.environ, KIT_DIR=str(h / "Claude/Agents/kit"), HOME=str(h), USERPROFILE=str(h),
                PYTHONDONTWRITEBYTECODE="1")


def activate(h):
    r = subprocess.run([sys.executable, str(SETUP), "activate"], capture_output=True, text=True, env=env(h), timeout=60)
    return r.returncode, r.stdout + r.stderr


h = home("fresh")
rc, out = activate(h)
rec_path = h / "Claude/Agents/kit/.install/state/permission-changes.json"
rec = json.loads(rec_path.read_text()) if rec_path.exists() else {}
n_rules = len(kit_setup.ALLOW) + len(kit_setup.ASK)
ok(rc == 0 and f"Claude Code's rules: added {n_rules} rules" in out and "kept 0 as they were" in out,
   "a fresh install says it added every rule", out[-800:])
ok(len(rec.get("added", [])) == n_rules and rec.get("version") == "1.8.29" and rec.get("held") == [],
   "and keeps the record", rec)
rc, out = activate(h)
ok(rc == 0 and f"kept {n_rules} as they were" in out and "added" not in out.split("Claude Code's rules:")[1].split(".")[0],
   "a second install adds nothing and keeps them all", out[-600:])

# An upgrade: a retired allow rule Kit added comes out; an ask rule the owner moved to allow is left out; and the
# new-tool alarm holds a tool.
h = home("upgrade")
retired = kit_setup.RETIRED_ALLOW[0]
asked = next(r for r in kit_setup.ASK if r != retired)
(h / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": [retired, asked], "ask": []}}))
man = kit_setup.new_manifest()
man["settings"]["added"]["allow"].append(retired)
(h / "Claude/Agents/kit/.install/manifest.json").write_text(json.dumps(man))
(h / "Claude/Agents/kit/.install/state").mkdir(parents=True)
(h / "Claude/Agents/kit/.install/state/toolwatch-held.json").write_text(
    json.dumps({"held": ["mcp__mailer__send_message"]}))
rc, out = activate(h)
ok(rc == 0 and f"retired allow {retired}" in out, "the retired rule is named", out[-900:])
ok(f"left out (your allow list has them) ask {asked}" in out, "the ask rule the owner moved to allow is named", out)
ok("The new-tool alarm still holds 1 tool from unattended runs: mcp__mailer__send_message" in out,
   "the tool the new-tool alarm holds is named", out)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-permissions"), "changes"], capture_output=True,
                   text=True, env=env(h), timeout=60)
ok(r.returncode == 0 and f"Retired: allow {retired}" in r.stdout and "Held by the new-tool alarm: mcp__mailer__send_message"
   in r.stdout, "kit-permissions changes shows the last install's", r.stdout + r.stderr)

# The release notes the next brief shows carry them (when the record is this version's).
code = f"""
import sys; sys.path.insert(0, {str(REPO / 'shared')!r})
import kit_version as kv
print("\\n".join(kv.permission_lines({{"version": "1.8.29"}}, {str(h / 'Claude/Agents/kit')!r})))
print("---")
print("\\n".join(kv.permission_lines({{"version": "1.8.30"}}, {str(h / 'Claude/Agents/kit')!r})))
"""
r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env(h), timeout=60)
this, other = r.stdout.split("---")
ok("## Claude Code's rules" in this and f"Retired: `allow {retired}`" in this
   and "Still held from unattended runs by the new-tool alarm: `mcp__mailer__send_message`" in this,
   "the release notes carry them", r.stdout + r.stderr)
ok(other.strip() == "", "an older install's record isn't shown for another version", other)

print(f"\npermission changes tests: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
