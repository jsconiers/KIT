#!/usr/bin/env python3
"""A command switched off for a month before it's taken out (kit-commands retire try, out, back, trials; 1.10.1), on a made-up Kit
in a folder of its own with a PATH folder of its own.   python3 tests/test_1101_trial.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
WIN = os.name == "nt"
S = pathlib.Path(tempfile.mkdtemp(prefix="kit-trial-"))
HOME = S / "home"
KIT = HOME / "Claude/Agents/kit"
BINS = KIT / ".install/platform/windows/bin" if WIN else HOME / ".local/bin"
bad = []


def ok(cond, what, more=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f"\n     {more}"))
    if not cond:
        bad.append(what)


def run(*argv, day="2027-01-05", exe=None):
    env = dict(os.environ, HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), KIT_TODAY=day, PYTHONUTF8="1", CLAUDE_CONFIG_DIR=str(HOME / ".claude"))
    r = subprocess.run([sys.executable, str(exe or KIT / ".install/shared/bin/kit-commands"), *argv], capture_output=True, encoding="utf-8", env=env)
    return r.returncode, r.stdout, r.stderr


def typed(name, *argv, day="2027-01-06"):
    """NAME as it's typed: through what holds it on the PATH."""
    env = dict(os.environ, HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), KIT_TODAY=day)
    r = subprocess.run([str(BINS / (name + (".cmd" if WIN else ""))), *argv], capture_output=True, encoding="utf-8", env=env)
    return r.returncode, r.stdout, r.stderr


def link(name, program):
    at = BINS / (name + (".cmd" if WIN else ""))
    if at.exists() or at.is_symlink():
        at.unlink()
    if WIN:
        at.write_bytes(f'@echo off\r\nsetlocal\r\nset PYTHONUTF8=1\r\npython "{program}" %*\r\n'.encode("ascii"))
    else:
        at.symlink_to(program)


try:
    (KIT / ".install").mkdir(parents=True)
    BINS.mkdir(parents=True, exist_ok=True)
    shutil.copytree(str(ROOT / "shared"), str(KIT / ".install/shared"), ignore=shutil.ignore_patterns("__pycache__"))
    for n, more in (("kit-oldthing", ""), ("kit-wanted", ""), ("kit-nightly", ""), ("kit-called", "")):
        p = KIT / ".install/shared/bin" / n
        p.write_text(f'#!/usr/bin/env python3\n"""{n}: a made-up command."""\nprint("{n} ran")\n')
        p.chmod(0o755)
        link(n, p)
    (KIT / ".install/shared/kit_trialoff.py").chmod(0o600)            # as an update puts a new file in
    (KIT / ".install/brief.d").mkdir()
    (KIT / ".install/brief.d/hook.py").write_text("import subprocess\nsubprocess.run(['kit-called', 'brief'])\n")
    jobs = HOME / "Library/LaunchAgents"
    jobs.mkdir(parents=True)
    (jobs / "com.example.night.plist").write_text("<plist><string>kit-nightly run</string></plist>")
    LIST = KIT / ".install/state/switched-off.json"

    rc, out, err = run("retire", "try", "kit-oldthing")
    ok(rc == 0 and "would be switched off until 2027-02-04" in out and "add --yes" in out and not LIST.exists() and typed("kit-oldthing")[1].strip() == "kit-oldthing ran",
       "without --yes it says what it would do, and the command still works", (out, err))
    rc, out, err = run("retire", "try", "oldthing", "--yes")
    ok(rc == 0 and "switched off until 2027-02-04" in out, "with it, the name goes off for 30 days", (out, err))
    rc, out, err = typed("kit-oldthing", "list")
    ok(rc == 3 and not out and "kit-commands retire back kit-oldthing" in err, "typing it says so, and how to get it back", (rc, out, err))
    rc, out, err = run("oldthing", exe=KIT / ".install/shared/bin/kit")
    ok(rc == 3 and "switched off" in err, "`kit oldthing` says the same", (rc, out, err))
    ok(json.loads(LIST.read_text())["kit-oldthing"]["tried"] == ["2027-01-06", "2027-01-05"], "and both times are counted, by day", LIST.read_text())
    r = subprocess.run([sys.executable, str(KIT / ".install/shared/bin/kit-oldthing")], capture_output=True, encoding="utf-8")
    ok(r.stdout.strip() == "kit-oldthing ran", "its program is untouched")

    for name, word in (("kit-called", "hook.py"), ("kit-nightly", "com.example.night.plist"), ("kit-update", "need it"), ("kit-none", "no command")):
        rc, out, err = run("retire", "try", name, "--yes")
        ok(rc == 1 and word in err and name not in json.loads(LIST.read_text()), f"{name} is refused: {word}", (rc, out, err))

    rc, out, err = run("retire", "out", "kit-oldthing", "--yes")
    ok(rc == 1 and "only after that" in err, "it can't be taken off before its month is up", (out, err))
    rc, out, err = run("retire", "out", "kit-wanted", "--yes")
    ok(rc == 1 and "hasn't had its trial" in err, "nor without a trial", (out, err))
    rc, out, err = run("retire", "--brief", day="2027-02-04")
    ok("kit-oldthing's trial is over: you asked for it 2 times, so put it back" in out, "the month's report says the trial is over, and that it was wanted", (out, err))
    rc, out, err = run("retire", "out", "kit-oldthing", "--yes", day="2027-02-04")
    ok(rc == 0 and "was taken off on 2027-02-04" in out, "then it's taken off", (out, err))

    link("kit-oldthing", KIT / ".install/shared/bin/kit-oldthing")                     # what an install does to every name
    ok(typed("kit-oldthing")[0] == 0, "an install links it again")
    rc, out, err = run("--again", exe=KIT / ".install/shared/kit_trialoff.py")
    ok(rc == 0 and "still switched off, as you asked: kit-oldthing" in out and typed("kit-oldthing")[0] == 3, "and the install's last step leaves it off", (out, err))
    for f in ("platform/mac/install.sh", "platform/windows/install.ps1"):
        ok("--again" in (ROOT / f).read_text(encoding="utf-8"), f"{f} takes that step")

    rc, out, err = run("retire", "trials")
    ok("kit-oldthing: taken off on 2027-02-04" in out, "trials lists it", (out, err))
    rc, out, err = run("retire", "back", "kit-oldthing")
    ok(rc == 0 and "add --yes" in out and typed("kit-oldthing")[0] == 3, "back asks for --yes too", (out, err))
    rc, out, err = run("retire", "back", "kit-oldthing", "--yes")
    ok(rc == 0 and typed("kit-oldthing")[1].strip() == "kit-oldthing ran", "and puts the name back", (out, err))

    if not WIN:
        (HOME / "mine").write_text("#!/bin/sh\necho mine\n")
        (HOME / "mine").chmod(0o755)
        link("kit-wanted", HOME / "mine")
        rc, out, err = run("retire", "try", "kit-wanted", "--yes")
        ok(rc == 0 and "isn't on your PATH by Kit's hand" in out and typed("kit-wanted")[1].strip() == "mine", "another program of that name is left alone", (out, err))
    LIST.write_text("{broken")
    rc, out, err = run("retire", "try", "kit-oldthing", "--yes")
    ok(rc == 1 and "nothing was changed" in err and LIST.read_text() == "{broken", "a damaged list is named and kept, not started over", (out, err))
    rc, out, err = run("oldthing", exe=KIT / ".install/shared/bin/kit")
    ok(out.strip() == "kit-oldthing ran", "and keeps no command from you", (out, err))
finally:
    shutil.rmtree(str(S), ignore_errors=True)
print(f"\n{len(bad)} failed" + (": " + "; ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
