#!/usr/bin/env python3
"""Kit 1.9.9: what the 1.9.8 build left, the tests carried on to the whole Kit, and what 1.9.8's new commands asked for next. Made-up
data in throwaway Kits.

Run: python3 tests/test_sprint_199.py
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401

py = sys.executable


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


def env_of(home, **more):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(pathlib.Path(home) / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **more)
    return e


# ---------------------------------------------------------------- 1. today, asked one way
print("one today")

DAY, NOW = "KIT_" + "TODAY", "KIT_" + "NOW"          # each in two parts: this file reads neither, it hands them to the commands it runs
home, kit = new_kit("# Queue\n\n## Pat\n\n- [ ] **Renew the lease** (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n")
seen = {}
for day in ("2026-12-03", "2026-12-20"):
    rc, out, err = run(home, "kit-queue", "hygiene", "--json", "--no-save", today=day)
    try:
        seen[day] = [(e["kind"], e["days"]) for e in json.loads(out)["entries"]]
    except (ValueError, KeyError) as e:
        seen[day] = repr(e) + err[-300:]
check(seen == {"2026-12-03": [], "2026-12-20": [("stale", 19)]},
      "the to-do list's tidy-up counts from the day it's told: two days on nothing is stale, nineteen days on one is (it asked the real clock, so both said the same)", seen)
code = "import sys\nsys.path.insert(0, sys.argv[1])\nimport kit_day\nprint(kit_day.today(), kit_day.stamp(), kit_day.made_up(), kit_day.read('tomorrow'), kit_day.read('friday'))\n"
r = subprocess.run([py, "-c", code, str(SHARED)], capture_output=True, text=True, env=env_of(home, **{DAY: "2026-12-01", NOW: "2026-12-01T08:30"}))
check(r.stdout.split() == ["2026-12-01", "2026-12-01T08:30", "True", "2026-12-02", "2026-12-04"],
      "a made-up day is the day everywhere: today, the stamp as the test wrote it, and what tomorrow and Friday mean", r.stdout + r.stderr[-300:])
r = subprocess.run([py, "-c", code, str(SHARED)], capture_output=True, text=True, env=env_of(home))
got = r.stdout.split()
check(len(got) == 5 and got[2] == "False" and len(got[1]) == 19 and got[1][:10] == got[0], "with no day made up, the real one, and a stamp to the second", r.stdout + r.stderr[-300:])

# ---------------------------------------------------------------- 6. tests that copy what they need
print("a test's copy of a command")
import kitbase  # noqa: E402

need = [f.name for f in kitbase.needs(BIN / "kit-cost")]
check(need[0] == "kit-cost" and {"kit_costs.py", "kit_save.py", "kit_day.py"} <= set(need) and len(need) == len(set(need)),
      "what a command loads is read from its own import lines, and theirs: kit-cost needs the cost ledger's module and what that stands on", need)
inst = tmp / "copied" / ".install"
kitbase.command(inst, "kit-cost", "shared/morning/connector_health.py")
have = sorted(p.relative_to(inst).as_posix() for p in inst.rglob("*") if p.is_file())
check("shared/bin/kit-cost" in have and "shared/kit_costs.py" in have and "shared/morning/connector_health.py" in have and "shared/kit_call.py" in have,
      "copied into a throwaway install at the same places, a file of the morning's with the one caller it now asks", have)
r = subprocess.run([py, str(inst / "shared/bin/kit-cost"), "--help"], capture_output=True, text=True, env=env_of(tmp / "copied-home"))
check(r.returncode == 0 and "kit-cost" in r.stdout and "Traceback" not in r.stderr, "and the copy runs there, with nothing else beside it", r.stderr[-400:])
r = subprocess.run([py, str(REPO / "tests/kitbase.py"), "needs", "kit-cost"], capture_output=True, text=True)
check(r.returncode == 0 and r.stdout.splitlines()[:1] == ["shared/bin/kit-cost"] and "shared/kit_costs.py" in r.stdout.split(),
      "a shell test asks the same thing: kitbase.py needs NAME, and is told with / on every system (GitHub's Windows job got \\ in the first line)", r.stdout[:300] + r.stderr[-300:])

# ---------------------------------------------------------------- 7. the last sameness rule
print("two titles read as one")
import kit_same  # noqa: E402

for a, b, strict, want, why in (
        ("Essay 2: Ethics", "  essay 2:   ethics. ", True, 1.0, "the same title"),
        ("Essay 2: Ethics", "essay 2 - ethics", True, None, "nearly the same title (9 letters in 10)"),
        ("Leadership essay", "Leadership essay (final draft)", True, 0.9, "one title holds the other"),
        ("Case study 3", "Case study 4", False, 0.0, ""),
        ("Quiz", "Quiz on chapter two", True, 0.9, "one title holds the other"),
        ("Lab", "Lab report", True, 0.0, ""),
        ("Reflection paper one", "Reflection papers one", True, None, "nearly the same title (10 letters in 10)"),
        ("Group project outline", "Group presentation outline", False, None, "nearly the same title (7 letters in 10)"),
        ("Group project outline", "Group presentation outline", True, 0.0, ""),
        ("Midterm review", "Final reflection", False, 0.0, "")):
    score, said = kit_same.titled(a, b, strict)
    check(said == why and (want is None or score == want), f"{a!r} and {b!r}{' (nothing else says they are one)' if strict else ''}: {why or 'two'}", (score, said))
loose = kit_same.titled("Group project outline", "Group presentation outline", False)
check(0.6 <= loose[0] < 0.8, "seven letters in ten is enough when the two fall on one day, and not when nothing else says they're one", loose)

# ---------------------------------------------------------------- 8. records written in place
print("a record saved in one step")
rel = load("kit_release_tried", BIN / "kit-release")
rec = put(tmp / "dist" / "release-9.9.9.json", json.dumps({"version": "9.9.9", "steps": {}}) + "\n")
was = rec.read_bytes()
try:
    rel.save_record(rec, {"version": "9.9.9", "steps": {"the tag": object()}})          # something that can't be written down
    check(False, "a release's record that can't be written stops")
except TypeError:
    check(rec.read_bytes() == was and [p.name for p in rec.parent.iterdir()] == [rec.name], "a release's record that can't be written leaves the old one whole, and nothing beside it",
          [p.name for p in rec.parent.iterdir()])
rel.save_record(rec, {"version": "9.9.9", "steps": {"the tag": {"state": "done"}}})
check(json.loads(rec.read_text(encoding="utf-8"))["steps"]["the tag"]["state"] == "done" and [p.name for p in rec.parent.iterdir()] == [rec.name], "and one that can is there whole")
home, kit = new_kit()
(kit / ".install/bin").mkdir(parents=True)
(kit / ".install/tests").mkdir(parents=True)
rc, out, err = run(home, "kit-commands", "desk", "book-club", "--about", "who reads what, and when we meet", "--yes")
made = {p.relative_to(kit).as_posix(): p for p in kit.rglob("*") if p.is_file() and "book" in p.as_posix().replace("_", "-")}
cmd_file, ignore = kit / ".install/bin/kit-book-club", kit / "book-club/.gitignore"
check(rc == 0 and cmd_file.is_file() and ignore.is_file(), "a new desk is made", (rc, out[-300:], err[-300:], sorted(made)))
if cmd_file.is_file() and ignore.is_file():
    check(b"\r" not in cmd_file.read_bytes() and cmd_file.read_bytes().startswith(b"#!"), "its command has the line ends it was written with, on every system")
    check(os.name == "nt" or (cmd_file.stat().st_mode & 0o777, ignore.stat().st_mode & 0o777) == (0o755, 0o600), "the command can be run and its folder's file is yours alone",
          (oct(cmd_file.stat().st_mode & 0o777), oct(ignore.stat().st_mode & 0o777)))
    check(not [p.name for p in (kit / ".install/bin").iterdir() if p.name.endswith(".tmp")], "with nothing left beside them")
prune = load("kit_prune", SHARED / "kit_prune.py")
sets = tmp / "prune" / "settings.json"                      # as Windows saves it: a mark in front, and its own line ends
sets.parent.mkdir(parents=True)
sets.write_bytes(b"\xef\xbb\xbf" + json.dumps({"permissions": {"allow": ["Bash(ls *)", "Bash(kit-tables *)"]}, "model": "x"}, indent=2).replace("\n", "\r\n").encode("utf-8"))
before = sets.read_bytes()
gone = prune.take_out(sets, tmp / "prune" / "manifest.json", ["Bash(ls *)"], tmp / "prune" / "kept" / "settings.json")
check(gone == ["Bash(ls *)"] and (tmp / "prune" / "kept" / "settings.json").read_bytes() == before,
      "the copy kept before a rule is taken out is the file as it was, byte for byte (its line ends and its first bytes used to be made over)")
check(json.loads(sets.read_text(encoding="utf-8"))["permissions"]["allow"] == ["Bash(kit-tables *)"] and [x.name for x in sets.parent.iterdir() if x.name.endswith(".tmp")] == [],
      "and the rule is out, with nothing left beside the file")

# ---------------------------------------------------------------- 9. one way to call a program, the rest
print("one way to call a program")
import kit_call  # noqa: E402

progs = tmp / "progs"
slow_child = put(progs / "starts_another.py", "import subprocess, sys, time\n"
                 "subprocess.Popen([sys.executable, '-c', 'import time, pathlib, sys\\ntime.sleep(3)\\npathlib.Path(sys.argv[1]).write_text(chr(120))', sys.argv[1]])\n"
                 "print('started', flush=True)\ntime.sleep(60)\n")
mark = progs / "outlived.txt"
began = time.monotonic()
try:
    kit_call.ran([py, slow_child, mark], 1, "the slow one", tree=True)
    check(False, "a program that starts another and waits is stopped at the limit")
except kit_call.Failed as e:
    took = time.monotonic() - began
    check(e.why == "slow" and "didn't answer in 1 seconds" in str(e), "a program that starts another and waits is stopped at the limit, and says which kind of failure it is", (e.why, str(e)))
    time.sleep(3.5)
    check(not mark.exists(), "and what it started is stopped with it: nothing is left running to hold the answer open", took)
for cmd, why, words in (([str(progs / "not-there")], "missing", "isn't there"), ([py, "-c", "import sys; sys.exit(3)"], "error", "couldn't be read")):
    try:
        kit_call.out(cmd, 30, "the thing")
        check(False, f"a {why} program fails")
    except kit_call.Failed as e:
        check(e.why == why and words in str(e), f"one that {'is not there' if why == 'missing' else 'ends with an error'} says so, as {why!r}", (e.why, str(e)))
for body, kind, why in (("", None, "empty"), ("not json", None, "unreadable"), ("[1]", dict, "kind")):
    try:
        kit_call.answer([py, "-c", f"print({body!r})"], 30, "the thing", kind)
        check(False, f"an answer that is {why} fails")
    except kit_call.Failed as e:
        check(e.why == why, f"an answer that is {why} says so", (e.why, str(e)))
r = kit_call.ran([py, "-c", "import sys; print(sys.stdin.read().upper()); sys.exit(4)"], 30, given="given", tree=True)
check((r.code, r.out.strip()) == (4, "GIVEN"), "in a group of its own it still takes what it's given, and its exit code is part of its answer", (r.code, r.out, r.err))
check(kit_call.Failed("said by another module").why == "", "a failure another module words has no kind, as before")
# the connector check, through it
ch = load("connector_health_tried", SHARED / "morning/connector_health.py")
kc = put(progs / "kit-connect", "import json, sys, time\ntime.sleep(float(open(sys.argv[0] + '.wait').read()))\nprint(json.dumps({'servers': [{'server': 'wiki', 'pass': True}]}))\n")
put(str(kc) + ".wait", "0")
check(ch.check(str(kc), 30) == ([("wiki", True, "")], "Connectors: wiki PASS."), "the connector check asks through it: a server that passes", ch.check(str(kc), 30))
put(str(kc) + ".wait", "30")
began = time.monotonic()
got = ch.check(str(kc), 1)
check(got == (None, "Connectors: not checked (kit-connect didn't finish in 1 s)."), "one that takes too long is stopped, in the words the brief already used", got)   # stopwatch: no limit is held here; the words are the check
check(ch.check(str(progs / "no-such-connect"), 5) == (None, "Connectors: not checked (kit-connect isn't installed)."), "and one that isn't installed says so")
# its example among the promises commands keep to each other stands a shell script in for kit-connect: run wherever there's a shell, left out only on Windows
if os.name == "nt":
    print("skip  the connector line's example is run wherever there's a shell: this is Windows, where it's left out by name")
else:
    rc, out, err = run(home, "kit-commands", "contracts")
    check(rc == 0 and "(not on Windows)" not in out, "the connector line's example is run wherever there's a shell, and left out only on Windows (a mistake put here on purpose went unnoticed)",
          out[-500:] + err[-300:])
# the alerts: a dashboard that can't be made isn't the alerts not being saved
ra = load("run_alerts_tried", SHARED / "morning/run_alerts.py")
fake_shared = tmp / "alerts-shared"
put(fake_shared / "dashboard.py", "import sys\nsys.exit('the page could not be drawn')\n")
ra.SHARED = str(fake_shared)
import contextlib  # noqa: E402
import io  # noqa: E402

said = io.StringIO()
with contextlib.redirect_stderr(said):
    ra.redraw(str(kit))
check("the dashboard wasn't made again: the page could not be drawn" in said.getvalue() and "save the alerts" not in said.getvalue(),
      "a dashboard that fails is said as that, not as the alerts not being saved", said.getvalue())
ra.SHARED = str(tmp / "nowhere")
said = io.StringIO()
with contextlib.redirect_stderr(said):
    ra.redraw(str(kit))
check(said.getvalue() == "", "and with no dashboard there's nothing to say")
# Outlook's script runner
mail = REPO / "platform/mac/mail"
if (mail / "outlook_script.py").is_file():
    code = ("import sys\nsys.path[:0] = [sys.argv[1], sys.argv[2]]\nimport outlook_base\nimport outlook_script as o\n"
            "try:\n    print(repr(o.osascript('return 1')))\nexcept outlook_base.Fail as e:\n    print('Fail:', e)\n")
    script = put(progs / "osa.py", "import sys, time\nwhat = open(sys.argv[0] + '.do').read()\nsent = sys.stdin.read()\n"
                 "if what == 'slow':\n    time.sleep(30)\nif what == 'denied':\n    sys.exit('execution error: Not authorized to send Apple events to Microsoft Outlook. (-1743)')\nprint('got ' + sent)\n")

    def osa(what, exe=None, limit="20"):
        put(str(script) + ".do", what)
        r = subprocess.run([py, "-c", code, str(mail), str(SHARED)], capture_output=True, text=True, encoding="utf-8",
                           env=env_of(home, KITMAIL_OSASCRIPT=exe or f"{py} {script}", KITMAIL_TIMEOUT=limit))
        return (r.stdout + r.stderr).strip()
    if " " in f"{py} {script}".replace(f"{py} ", "", 1) or " " in py:
        print("skip  Outlook's script runner: this folder's path has a space in it, and the stand-in is named by one line of words")
    else:
        check(osa("answer") == "'got return 1'", "Outlook's script runner asks through it too: the script goes in, the answer comes back without its last line end", osa("answer"))
        check("macOS hasn't let Kit control Outlook" in osa("denied"), "what Outlook says is still read for what went wrong", osa("denied"))
        check("osascript didn't run (" in osa("answer", exe=str(progs / "no-osascript")) and "isn't there)" in osa("answer", exe=str(progs / "no-osascript")),
              "a missing osascript is said plainly", osa("answer", exe=str(progs / "no-osascript")))
else:
    print("skip  Outlook's script runner: platform/mac/mail isn't here")

# ---------------------------------------------------------------- 10. three cases open on Windows
print("a link's target, as Windows hands it back")
import kit_targeted  # noqa: E402

T = "C:\\Users\\pat\\Claude\\Agents\\kit\\.install\\shared\\bin\\kit-example"
for got, to, windows, want, what in (
        ("\\\\?\\" + T, T, True, True, "with \\\\?\\ in front it's the same place"),
        (T, T, True, True, "and without"),
        ("\\\\?\\" + T.lower().replace("\\", "/"), T, True, True, "whatever its case and its slashes"),
        ("\\\\?\\UNC\\server\\share\\kit-example", "\\\\server\\share\\kit-example", True, True, "on another computer's share too"),
        ("\\\\?\\" + T + "-other", T, True, False, "another command's isn't"),
        ("/home/pat/kit/.install/shared/bin/kit-example", "/home/pat/kit/.install/shared/bin/kit-example", False, True, "on a Mac, letter for letter"),
        ("/home/pat/Kit/.install/shared/bin/kit-example", "/home/pat/kit/.install/shared/bin/kit-example", False, False, "where case matters")):
    check(kit_targeted.points_at(got, to, windows) is want, f"a link put back with its update: {what}", (got, to))
if os.name == "nt":                                         # the pipe asked directly, where there is one to ask
    import kit_opts
    rd, wr = os.pipe()
    check(kit_opts._reader_left_windows(wr) is False, "Windows: a pipe that's still read says so")
    os.close(rd)
    check(kit_opts._reader_left_windows(wr) is True, "Windows: a pipe whose reader has gone says so")
    os.close(wr)
    with open(tmp / "plain.txt", "w") as f:
        check(kit_opts._reader_left_windows(f.fileno()) is False, "Windows: a file has no reader to lose")

done("1.9.9")
