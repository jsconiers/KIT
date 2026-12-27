#!/usr/bin/env python3
"""Kit 1.9.8: the forms of a command the registry says only read ("reads") really only read, and `kit-permissions reading`
offers a rule for each one your allow list doesn't cover, adding none without a yes. Throwaway Kits and a made-up settings file.

Run: python3 tests/test_reads_198.py
"""
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
import kit_commands  # noqa: E402
import kit_permreading as pr  # noqa: E402

# What a reading form may still write: Kit's own bookkeeping, none of it yours. Everything else in Kit's folder, the library, or the
# home folder is a record, a draft, a page or a setting, and a form that writes one isn't a reading form.
QUIET = (".install/logs/", ".install/undo/", ".install/tmp/", ".install/cache/", ".install/state/shown/")
BOOKKEEPING = {".install/state/commands-seen.json": "which commands you've been shown, so a new one is introduced once",
               ".install/state/moves.json": "when a record that waits to be moved was last said to wait, so it's said once a day (1.9.9)",
               ".install/state/settings-seen.json": "the settings as they were when you last looked, so a change can be named",
               ".install/state/meeting-places.json": "where each meeting was when last read, so a moved one can be named",
               ".install/state/meet.json": "which command was introduced today"}

reg = kit_commands.load()
forms, bad = pr.known(tmp / "no-kit", reg)
print(f"each of the registry's {len(forms)} reading forms, run for real")
check(len(forms) >= 80 and not bad, "the registry names its reading forms", (len(forms), bad))
check(all(kit_commands.find(reg, c) is not None and (BIN / c).is_file() for c, _p, _r in forms), "each is a form of a command that's there")
check(not kit_commands.problems(reg, REPO), "and the registry's own checks pass with them", kit_commands.problems(reg, REPO)[:3])
home, kit, lib = new_kit(library=True)
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Pat"\n')
probe = put(tmp / "probe" / "kitprobe-arg", "A made-up page.\n\nNothing in it.\n")


def traced(name, args, cwd):
    out = tmp / "trace.json"
    out.unlink() if out.exists() else None
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
    env.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY="2026-12-01", KIT_OSV_URL="http://127.0.0.1:9")
    r = subprocess.run([sys.executable, str(SHARED / "kit_readtrace.py"), str(out), str(BIN / name), *args], capture_output=True, encoding="utf-8", errors="replace", env=env, cwd=str(cwd),
                       stdin=subprocess.DEVNULL, timeout=180)
    try:
        t = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        t = None
    return r, t


def loud(trace):
    """The files a run wrote that aren't Kit's own bookkeeping, as paths from the home folder."""
    got = []
    for p in trace["wrote"]:
        p = pathlib.Path(p)
        try:
            rel = p.resolve().relative_to(kit.resolve()).as_posix()
        except ValueError:
            try:
                got.append("~/" + p.resolve().relative_to(home.resolve()).as_posix())
            except ValueError:
                pass                                      # the system's scratch folder and the like: not yours either
            continue
        plain = re.sub(r"/\.([^/]+?)(?:\.prev)?\.[A-Za-z0-9_]+\.tmp$", r"/\1", rel).replace(".prev", "")        # kit_save's own temporary names, and the copy kept before a change
        if not ((rel + "/").startswith(QUIET) or plain in BOOKKEEPING or rel in (".install/state", ".install", ".install/state/.gitignore")):
            got.append(rel)
    return sorted(set(got))


wrote, crashed, unread = {}, [], []
before = sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file() and not any(q in p.relative_to(home).as_posix() for q in ("/.install/logs/", "/.install/undo/", "/.install/state/", "/.install/tmp/", "/.install/cache/")))
for name, pattern, rule in forms:
    args = pr.sample(name, pattern).split(" ")[1:]
    r, t = traced(name, args, probe.parent)
    if t is None:
        unread.append(rule)
        continue
    if "Traceback" in r.stderr:
        crashed.append((rule, r.stderr.strip().splitlines()[-1][:160]))
    if loud(t):
        wrote[rule] = loud(t)
after = sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file() and not any(q in p.relative_to(home).as_posix() for q in ("/.install/logs/", "/.install/undo/", "/.install/state/", "/.install/tmp/", "/.install/cache/")))
check(not unread, "every form ran under the trace", unread[:5])
check(not wrote, "none wrote a record, a draft, a page or a setting", json.dumps(wrote, indent=1)[:1500])
check(not crashed, "none ended in a traceback (a made-up argument is a plain message)", crashed[:6])
check(before == after, "and the Kit holds the files it held before all of them ran", sorted(set(after) - set(before))[:10])
# a form that does write is caught by the same look
r, t = traced("kit-lent", ["out", "Ladder", "--to", "Sam"], probe.parent)
check(t is not None and "lent.json" in loud(t), "the look itself works: a form that keeps something is seen to", t and loud(t))
(kit / "lent.json").unlink()

print("the registry's rules for reading forms")
e = {"name": "kit-x", "area": "ops", "help": "x", "session": {"reads": ["list *", "show", "peek *"], "ask": ["list *", "peek *--yes*"], "ask_why": "it asks"}, "changes": {"show": "the list"}}
said = " | ".join(kit_commands.session_problems("kit-x", e))
check("reads pattern 'list *' is a form the command's own ask rule 'list *' catches" in said and "reads pattern 'show' names 'show', which \"changes\" says changes the list" in said,
      "a form can't both only read and ask, or be one the command changes something with", said)
check("'peek *'" not in said, "a reading form whose --yes asks is fine: the ask rule wins for that one shape", said)
check(any("wildcard before the end" in x for x in kit_commands.session_problems("kit-x", {"name": "kit-x", "session": {"reads": ["* brief"]}})), "a wildcard before the end is refused, as for an allow rule")
check(not kit_commands.session_problems("kit-x", {"name": "kit-x", "session": {"reads": ["list *", "show"]}}), "reading forms alone are a whole session entry")
import kit_setup  # noqa: E402
check(not any(r in kit_setup.ALLOW for _c, _p, r in forms if kit_commands.find(reg, _c) and not kit_commands.covered(kit_commands.find(reg, _c), _p)),
      "the installer adds no rule for a reading form by itself", [r for _c, _p, r in forms if r in kit_setup.ALLOW][:5])

print("kit-permissions reading")
settings = home / ".claude" / "settings.json"
mine = ["Bash(kit-household manuals *)", "Bash(kit-lent *)", "Bash(kit-awaiting)", "Read(~/x/**)", "Bash(kit-meetprep twice:*)"]
put(settings, {"model": "sample", "permissions": {"allow": list(mine), "ask": ["Bash(kit-errands carry *)", "Bash(*kit-tasks*stopped*)"], "deny": []}, "other": {"kept": True}})
put(kit / ".install/reads.d/mine.json", {"_about": "made up", "reads": {"kit-sample": ["list *", "status"], "kit-household": ["manuals *"]}})
put(kit / ".install/reads.d/broken.json", "{ nope")
put(kit / ".install/reads.d/shape.json", {"reads": {"kit-sample": ["* anything"]}})
put(kit / ".install/manifest.json", {"settings": {"added": {"allow": ["Bash(kit-lent *)"], "ask": []}, "declined": ["Bash(kit-touch hears)"]}})
raw_before = settings.read_text(encoding="utf-8")
rc, out, err = run(home, "kit-permissions", "reading", "--all")
check(rc == 0 and f"{len(forms) + 2} forms of Kit's commands only read." in out and "would ask first in a session." in out, "the registry's forms and your own are counted together, once each", out[:300] + err)
check("Bash(kit-household manuals *)" not in out and "Bash(kit-lent owed)" not in out and "Bash(kit-lent terms)" not in out and "Bash(kit-meetprep twice *)" not in out,
      "a form your allow list already covers isn't offered: by the same rule, by a wider one, or by the :* spelling", out)
check("  Bash(kit-errands carry *)  (caught by Bash(kit-errands carry *))" in out and "Bash(kit-tasks stopped)  (caught by Bash(*kit-tasks*stopped*))" in out and not any(ln.strip().split(". ", 1)[-1] in ("Bash(kit-errands carry *)", "Bash(kit-tasks stopped)") for ln in out.splitlines() if ln.strip()[:1].isdigit()),
      "a form one of your own ask rules catches is left alone, and named", out[-900:])
check("Not offered again: 1 rule you took out with kit-permissions prune." in out and not any(ln.strip().endswith(". Bash(kit-touch hears)") for ln in out.splitlines()), "a rule you took out before isn't offered again", out[-600:])
check(".install/reads.d/broken.json couldn't be used" in out and ".install/reads.d/shape.json couldn't be used" in out and "Bash(kit-sample list *)" in out and "Bash(kit-sample status)" in out,
      "your own forms come from .install/reads.d, and a file that can't be read or has a wildcard in the middle is named and passed over", out[-700:])
check("Bash(kit-awaiting agenda *)" in out and settings.read_text(encoding="utf-8") == raw_before and "Nothing was changed." in out, "showing the list changes nothing")
numbered = {ln.strip().split(". ", 1)[1]: int(ln.strip().split(". ", 1)[0]) for ln in out.splitlines() if ln.strip()[:1].isdigit() and ". Bash(" in ln}
a, b = numbered["Bash(kit-awaiting agenda *)"], numbered["Bash(kit-sample status)"]
rc, out, err = run(home, "kit-permissions", "reading", "--add", f"{a},{b}")
check(rc == 0 and out.startswith("Would add 2 allow rules to 5:") and "Bash(kit-awaiting agenda *)" in out and "Bash(kit-sample status)" in out and "Nothing was changed. Add --yes" in out and settings.read_text(encoding="utf-8") == raw_before,
      "--add without --yes shows the ones you chose and changes nothing", out + err)
rc, out, err = run(home, "kit-permissions", "reading", "--add-all", "--yes", KIT_SCHEDULED="1")
check(rc == 1 and "a scheduled run doesn't change your allow list" in err and settings.read_text(encoding="utf-8") == raw_before, "a scheduled run can't add one", err)
rc, out, err = run(home, "kit-permissions", "reading", "--add", f"{a},{b}", "--yes")
now = json.loads(settings.read_text(encoding="utf-8"))
copies = list((kit / ".install/backups").glob("*-before-reading/settings.json"))
check(rc == 0 and "Added 2." in out and now["permissions"]["allow"] == mine + ["Bash(kit-awaiting agenda *)", "Bash(kit-sample status)"] and now["permissions"]["ask"] == ["Bash(kit-errands carry *)", "Bash(*kit-tasks*stopped*)"]
      and now["other"] == {"kept": True} and now["model"] == "sample", "--yes adds exactly those, after the ones you had, and touches nothing else in the file", out + err)
check(len(copies) == 1 and copies[0].read_text(encoding="utf-8") == raw_before, "the file as it was is kept in .install/backups first")
man = json.loads((kit / ".install/manifest.json").read_text(encoding="utf-8"))
check(man["settings"]["added"]["allow"] == ["Bash(kit-lent *)", "Bash(kit-awaiting agenda *)", "Bash(kit-sample status)"], "and the install record knows they're Kit's, so removing Kit takes them out", man)
rc, out, err = run(home, "kit-permissions", "reading", "--add", "999", "--yes")
check(rc == 1 and "no number 999" in err and "Nothing was changed" in err, "a number that isn't on the list is refused", err)
rc, out, err = run(home, "kit-permissions", "reading", "--add", "1", "--add-all")
check(rc == 1 and "not both" in err, "--add and --add-all together are refused", err)
rc, out, err = run(home, "kit-permissions", "reading", "--json")
j = json.loads(out)
check(rc == 0 and j["forms"] == len(forms) + 2 and "Bash(kit-awaiting agenda *)" not in [x["rule"] for x in j["ask"]] and j["unreadable"] == ["broken.json", "shape.json"], "--json is the same list, with what was added now covered", out[:200])
rc, out, err = run(home, "kit-permissions", "reading", "--add-all", "--yes")
left = json.loads(run(home, "kit-permissions", "reading", "--json")[1])
check(rc == 0 and left["ask"] == [] and len(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"]) == len(set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"])), "--add-all adds the rest, none twice", (out[-200:], left["ask"][:3]))
check("Nothing to add" in run(home, "kit-permissions", "reading", "--add-all", "--yes")[1], "and then there's nothing left to add")
home3, kit3 = new_kit()
rc, out, err = run(home3, "kit-permissions", "reading")
check(rc == 1 and "isn't there" in err and "Traceback" not in err, "with no settings file it says so", err)
put(home3 / ".claude" / "settings.json", "{ not json")
check(run(home3, "kit-permissions", "reading")[0] == 1, "and with one that can't be read")
put(home3 / ".claude" / "settings.json", {"permissions": {"allow": "everything"}})
rc, out, err = run(home3, "kit-permissions", "reading", "--add-all", "--yes")
check(rc == 1 and "nothing was added" in err, "a settings file whose lists aren't lists is left alone", err + out[-200:])
check(pr.sample("kit-x", "") == "kit-x" and pr.sample("kit-x", "list *") == "kit-x list kitprobe-arg" and pr.sample("kit-x", "show --json") == "kit-x show --json", "the command each form stands for")

print("what an install says about them")
home4, kit4 = new_kit()
put(home4 / ".claude" / "settings.json", {"permissions": {"allow": ["Bash(kit-lent *)"], "ask": [], "deny": []}})
before4 = (home4 / ".claude" / "settings.json").read_text(encoding="utf-8")
code = ("import sys; sys.path.insert(0, sys.argv[1]); import kit_setup; "
        "kit_setup.report_permission_changes({'added': [], 'retired': [], 'kept': 1, 'left_out': []})")
env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
env.update(HOME=str(home4), USERPROFILE=str(home4), KIT_DIR=str(kit4), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
r = subprocess.run([sys.executable, "-c", code, str(SHARED)], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
m = re.search(r"(\d+) forms of Kit's commands that only read would still ask first in a session\. `kit-permissions reading` lists them and adds the ones you choose\.", r.stdout)
lent = sum(1 for c, _p, _r in forms if c == "kit-lent")          # the forms that one allow rule already covers: owed, terms, and since 1.9.9 move
check(r.returncode == 0 and m and lent >= 2 and int(m.group(1)) == len(forms) - lent and (home4 / ".claude" / "settings.json").read_text(encoding="utf-8") == before4,
      "an install counts the reading forms that would still ask (it asks kit-permissions, as a command), says where the list is, and adds none", r.stdout[-400:] + r.stderr[-400:])

done("1.9.8 reading forms")
