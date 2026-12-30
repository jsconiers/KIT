#!/usr/bin/env python3
"""What a real Windows computer found in the scheduled runs (1.9.13): the prompt cut at its first double quote, a cost nobody could read, tasks
Task Scheduler refused, rules for Bash alone, and an order-tool warning where no trading tool is set up. The runner is tried under PowerShell 7
where there is one; what only Windows PowerShell 5.1 does is checked in the text."""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_permissions as kp  # noqa: E402

FAILED = 0


def ok(good, what, more=""):
    global FAILED
    FAILED += not good
    print(("ok   " if good else "FAIL ") + what + ("" if good else f": {more}"))


def read(name):
    return (REPO / "platform/windows/morning" / name).read_text(encoding="utf-8-sig")


# ---- the scheduled tasks
tasks = read("register-tasks.ps1")
code = "\n".join(x for x in tasks.splitlines() if not x.lstrip().startswith("#"))
ok("MaxValue" not in code and "-RepetitionDuration (New-TimeSpan -Days 3650)" in code, "the sync task repeats for a length Task Scheduler takes")
ok(all("-User " in x for x in code.splitlines() if "-AtLogOn" in x) and "-AtLogOn" in code, "a task at logon is for this user's logon, which needs no administrator")
bare = [x.strip()[:90] for x in code.splitlines() if re.search(r"\bpython [`'\"]", x) and "py -3" not in x]
ok(not bare, "every task that runs Python tries the py launcher", bare)

# ---- the runner
run = read("run.ps1")
ok('"-p", $promptText' not in run and "$promptText | & claude @claudeArgs" in run, "the prompt isn't an argument")
for name in ("run.ps1", "preflight.ps1"):
    ok(not re.search(r"^\s*& claude .*1> ", read(name), re.M), f"{name}: claude's answer isn't written by PowerShell's own redirection")

if shutil.which("pwsh") and os.name != "nt":
    T = pathlib.Path(tempfile.mkdtemp())
    (T / "claude").write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" > "{T}/args"\ncat > "{T}/stdin"\necho \'{{"type":"result","result":"caf\u00e9"}}\'\necho "a warning" >&2\nexit 3\n', encoding="utf-8")
    (T / "claude").chmod(0o755)
    block = re.search(r"\$job = Start-Job -ScriptBlock (\{.*?\n    \}) -ArgumentList \$claudeArgs", run, re.S).group(1)
    prompt = 'Say "yes" to the \u201cfirst\u201d one,\nand don\'t stop at a "quote".'
    (T / "prompt").write_text(prompt, encoding="utf-8")
    (T / "go.ps1").write_text(f"$p = [System.IO.File]::ReadAllText('{T}/prompt')\n$a = @('-p', '--append-system-prompt', 'Run id: kit-x')\n& {block} $a '{T}' '{T}/out' '{T}/err' $p\n", encoding="utf-8-sig")
    r = subprocess.run(["pwsh", "-NoProfile", "-File", str(T / "go.ps1")], env=dict(os.environ, PATH=f"{T}{os.pathsep}{os.environ['PATH']}"), capture_output=True, text=True, timeout=60)
    ok((T / "stdin").read_text(encoding="utf-8").rstrip("\n") == prompt, "the whole prompt arrives, quotes and all", ((T / "stdin").read_text(encoding="utf-8"), r.stderr[-300:]))
    ok((T / "args").read_text().splitlines() == ["-p", "--append-system-prompt", "Run id: kit-x"], "and the run's id is on the command line", (T / "args").read_text())
    raw = (T / "out").read_bytes()
    ok(raw[:1] == b"{" and json.loads(raw.decode("utf-8"))["result"] == "caf\u00e9", "the answer is JSON in UTF-8, with no mark in front", raw[:40])
    ok((T / "err").read_bytes().startswith(b"a warning") and r.stdout.strip().endswith("3"), "what it complained of is UTF-8 too, and its exit code comes back", (r.stdout, (T / "err").read_bytes()[:40]))
    shutil.rmtree(T)
else:
    print("skip the runner's own lines: no pwsh here, or this is Windows")

# ---- what a run may do
got = kp.powershell_twins(["Bash(date:*)", "Edit(~/x/**)", "Bash", "Bash(date:*)"])
ok(got == ["Bash(date:*)", "PowerShell(date:*)", "Edit(~/x/**)", "Bash", "PowerShell"], "each Bash rule has a PowerShell twin, once", got)
lists = {}
for plat in ("windows", "mac"):
    r = subprocess.run([sys.executable, str(REPO / "shared/kit_permissions.py"), "runner", "--mode=morning", f"--platform={plat}"], capture_output=True, text=True, encoding="utf-8")
    lists[plat] = [x.split("\t", 1) for x in r.stdout.splitlines()]
for kind in ("allow", "deny"):
    rules = {r for k, r in lists["windows"] if k == kind}
    alone = [r for r in rules if r.startswith("Bash(") and "PowerShell" + r[4:] not in rules]
    ok(rules and not alone, f"on Windows no {kind} rule is for Bash alone", alone[:4])
ok(["allow", "PowerShell(Get-Date:*)"] in lists["windows"] and not any("PowerShell" in r for _k, r in lists["mac"]), "the date by its PowerShell name too, and none of it on a Mac")
size = sum(len(r) + 3 for _k, r in lists["windows"])
ok(size < 24000, "and the lists fit on a Windows command line (32,767 characters)", size)

# ---- the health check
spec = importlib.util.spec_from_file_location("doctor_1913", REPO / "shared/doctor.py")
doc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doc)
every = list(doc.ORDER_TOOLS)
ok(doc.order_tools_open({}, set()) == [], "no trading tool set up: nothing to warn about")
ok(doc.order_tools_open({}, None) == every, "servers that can't be read: every one counts")
ok(doc.order_tools_open({}, {"alpaca"}) == ["mcp__alpaca"], "only the ones set up here count")
tasty = {"tastytrade"}
ok(doc.order_tools_open({"deny": ["mcp__tastytrade"]}, tasty) == [] and doc.order_tools_open({"deny": [t for t in every if "tasty" in t]}, tasty) == [], "a deny rule, for one tool or the whole server, counts as well as ask")
ok(doc.order_tools_open({"ask": ["mcp__tastytrade__place_order"]}, tasty) == [t for t in every if "tasty" in t and t != "mcp__tastytrade__place_order"], "and what's on neither is still named")
print("all passed" if not FAILED else f"{FAILED} failed")
sys.exit(1 if FAILED else 0)
