#!/usr/bin/env python3
"""Tests kit-hooks (1.8.42): the brief hooks run and timed (start-up to the first output, run time, outcome), each
outcome a line of briefs/sections-MODE.tsv as before (ok, empty, failed, timeout, off), a hook stopped at
HOOK_TIMEOUT along with what it started, the weekly line after 3 of the last 5 runs over (and after 3 failures),
isolate and restore (only with --yes), and an isolated hook's last good result in the brief while its next run goes
on in the background. On Windows, the kind of file decides how a hook runs (--by-kind). Nothing outside a
throwaway folder.
  python3 tests/test_brief_hooks.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-hooks"
WINDOWS = os.name == "nt"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-900:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
kit = tmp / "kit"
hooks = kit / ".install/brief.d"
hooks.mkdir(parents=True)
(kit / "briefs").mkdir()
ENV = dict(os.environ, KIT_DIR=str(kit), PYTHONUTF8="1", HOOK_TIMEOUT="5", HOOK_SLOW="1")
BY_KIND = ["--by-kind"] if WINDOWS else []


def hook(name, body):
    """A Python hook: on Windows its .py kind decides; elsewhere it's executable with a shebang."""
    p = hooks / name
    p.write_text((f"#!{sys.executable}\n" if not WINDOWS else "") + "import sys, time\n" + body, encoding="utf-8")
    if not WINDOWS:
        p.chmod(0o755)
    return p


def kh(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, timeout=300,
                       env=dict(ENV, **env))
    return r.returncode, r.stdout + r.stderr


def tsv(mode="morning"):
    rows = {}
    for ln in (kit / f"briefs/sections-{mode}.tsv").read_text(encoding="utf-8").splitlines():
        parts = ln.split("\t")
        rows[parts[0]] = parts[1:]
    return rows


def log():
    p = kit / ".install/logs/hooks.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


ext = ".py" if WINDOWS else ""
good, empty, broken = f"10-good{ext}", f"20-empty{ext}", f"30-broken{ext}"
slow, child = f"40-slow{ext}", f"50-child{ext}"
hook(good, "print('Good hook')\nprint('- mode ' + sys.argv[1])\n")
hook(empty, "pass\n")
hook(broken, "print('half')\nsys.exit(4)\n")
hook(slow, "time.sleep(0.3)\nprint('Slow hook', flush=True)\ntime.sleep(1.2)\nprint('- done')\n")
# A hook that starts a child which would outlive it: stopping the hook stops the child too.
marker = tmp / "child-still-ran"
grandchild = tmp / "grandchild.py"
grandchild.write_text(f"import pathlib, time\ntime.sleep(8)\npathlib.Path({str(marker)!r}).write_text('x')\n",
                      encoding="utf-8")
hook(child, f"import subprocess\nsubprocess.Popen([sys.executable, {str(grandchild)!r}])\ntime.sleep(30)\n")
(hooks / ("README.txt" if WINDOWS else "60-off")).write_text("notes\n", encoding="utf-8")   # not a program
off = "README.txt" if WINDOWS else "60-off"

# ---- a run --------------------------------------------------------------------------------------------------
start = time.time()
rc, out = kh("run", "morning", *BY_KIND)
took = time.time() - start
rows = tsv()
ok(rc == 0 and rows.get(good, [""])[0] == "ok" and rows.get(empty, [""])[0] == "empty" and
   rows.get(broken) == ["failed", "exit 4"] and rows.get(off, [""])[0] == "off",
   "each hook's outcome is a line of sections-MODE.tsv, as before (ok, empty, failed, off)", rows)
ok((kit / f"briefs/extra-{good}.txt").read_text(encoding="utf-8") == "Good hook\n- mode morning\n",
   "a hook's output becomes its section, with the mode as its argument")
ok(not (kit / f"briefs/extra-{broken}.txt").exists() and not (kit / f"briefs/extra-{empty}.txt").exists(),
   "a failed or empty hook leaves no section")
ok(rows.get(child) == ["timeout", "after 5 s"] and took < 30, "a hook past HOOK_TIMEOUT is stopped", (rows, took))   # stopwatch: HOOK_TIMEOUT is 5 seconds here and the hook would sleep on; under 30 means it was stopped at its limit
time.sleep(4)
ok(not marker.exists(), "and so is what it started", marker)
recs = {r["hook"]: r for r in log()}
ok(recs[slow]["status"] == "ok" and 200 <= (recs[slow]["startup_ms"] or 0) < 2000 and recs[slow]["run_ms"] >= 1400,
   "each run is timed: start-up to the first output, and the whole run", recs[slow])
ok(recs[empty]["startup_ms"] is None and recs[broken]["rc"] == 4, "no output: no start-up time; a failure's exit "
   "status", (recs[empty], recs[broken]))
ok("Good hook" not in (kit / ".install/logs/hooks.jsonl").read_text(encoding="utf-8"), "the log never holds output")

# ---- running over, and the weekly line -------------------------------------------------------------------------
rc, out = kh("brief")
ok(rc == 0 and out.strip() == "", "one run over isn't enough for the weekly line", out)
for _ in range(2):
    kh("run", "morning", *BY_KIND)
rc, out = kh("brief")
ok(out.startswith("Brief hooks\n") and f"{slow} ran over in 3 of its last 3 runs" in out and
   f"kit-hooks isolate {slow} --yes" in out, "3 runs over: the proposal to run it on its own", out)
ok(f"{child} ran over" in out, "a hook stopped at its limit each time is proposed too", out)
ok(f"{broken} failed in 3 of its last 3 runs (exit 4)" in out and "won't fix that" in out,
   "3 failures: look at it, since running it alone won't help", out)
ok(good not in out, "a quick hook isn't mentioned", out)
rc, out = kh()
ok(rc == 0 and slow in out and "start-up" in out, "the report: each hook's runs and times", out)
rc, out = kh("show", slow)
ok(rc == 0 and out.count("\n") == 3 and "ok" in out, "show: its runs", out)

hook(child, "pass\n")                    # (it has been stopped three times; each more is five seconds)
# ---- isolate and restore ---------------------------------------------------------------------------------------
rc, out = kh("isolate", slow)
ok(rc == 0 and "Add --yes" in out and not (kit / ".install/state/hooks.json").exists(),
   "isolate without --yes changes nothing", out)
rc, out = kh("isolate", slow, "--yes")
state = json.loads((kit / ".install/state/hooks.json").read_text(encoding="utf-8"))
ok(rc == 0 and slow in state["isolated"] and "ran over" in state["isolated"][slow]["why"],
   "isolate --yes: it runs on its own, with why", state)
rc, out = kh("isolate", "nope", "--yes")
ok(rc == 1, "a hook that isn't there", out)
start = time.time()
rc, out = kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
section = (kit / f"briefs/extra-{slow}.txt").read_text(encoding="utf-8")
ok(tsv()[slow][0] == "ok" and section.startswith("Slow hook\n- done\n") and "Its last good result, from" in section,
   "the brief uses its last good result, marked with when it's from", section)
ok(time.time() - start < 15, "and doesn't wait for it")   # stopwatch: the hook that runs on its own gets ten minutes; under 15 seconds means the brief didn't wait for it
cache = kit / f".install/cache/hooks/{slow}.morning.json"
old = (dt.datetime.now() - dt.timedelta(days=4)).isoformat(timespec="seconds")
cache.write_text(json.dumps({"at": old, "mode": "morning"}), encoding="utf-8")
kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
ok(tsv()[slow][0] == "isolated" and not (kit / f"briefs/extra-{slow}.txt").exists(),
   "a last good result older than 3 days isn't used; the brief says why", tsv()[slow])
# Its run on its own, in the background, keeps the next good result (with up to 10 minutes).
rc, out = kh("_solo", slow, "morning", *BY_KIND)
ok(json.loads(cache.read_text(encoding="utf-8"))["at"] > old and [r for r in log() if r.get("solo")],
   "a run on its own keeps its result for the next brief, and is recorded as its own", log()[-1])
for _ in range(2):
    kh("_solo", slow, "morning", *BY_KIND, HOOK_SLOW="10")
rc, out = kh("brief", HOOK_SLOW="10")
ok(f"{slow} has run in under 10 s on its own lately" in out and f"kit-hooks restore {slow} --yes" in out,
   "an isolated hook that's quick again: the proposal to bring it back", out)
rc, out = kh("run", "morning", *BY_KIND)          # the real background start
time.sleep(4)
solos = [r for r in log() if r.get("solo")]
ok(len(solos) >= 4, "the brief's run starts its next run in the background", len(solos))
rc, out = kh("restore", slow, "--yes")
ok(rc == 0 and slow not in json.loads((kit / ".install/state/hooks.json").read_text())["isolated"],
   "restore --yes: back in the brief's run", out)

# ---- 1.8.43 (review R07, R12): what an isolated hook's kept result may be used for ------------------------------
said = f"70-said{ext}"
part = kit / f"briefs/extra-{said}.txt"
hook(said, "# kit-audience: personal\nprint('Old marker')\n")
kh("run", "morning", *BY_KIND)
kh("isolate", said, "--yes")
kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
ok("Old marker" in part.read_text(encoding="utf-8"), "the same hook: its last good result is used")
hook(said, "# kit-audience: work\nprint('New text')\n")
kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
ok(not part.exists() and tsv()[said] == ["isolated", "no result yet since the hook changed"],
   "a changed hook: what the old one said is never filed under the new one's audience", tsv()[said])
kh("_solo", said, "morning", *BY_KIND)
kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
ok("New text" in part.read_text(encoding="utf-8"), "its next good run is used")
FLAG = tmp / "said-flag"
hook(said, f"import pathlib\nf = pathlib.Path({str(FLAG)!r}).read_text()\nif f == 'fail': sys.exit(3)\nprint(f)\n")
for flag, want in (("An alert", "ok"), ("", "empty"), ("fail", "empty")):
    FLAG.write_text(flag)
    kh("_solo", said, "morning", *BY_KIND)
    kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
    ok(tsv()[said][0] == want and part.exists() == (want == "ok"),
       f"after a run that {'printed an alert' if want == 'ok' else 'failed' if flag else 'had nothing to say'}: {want}",
       tsv()[said])
FLAG.write_text("An alert")
kh("_solo", said, "morning", *BY_KIND)
FLAG.write_text("fail")
kh("_solo", said, "morning", *BY_KIND)
kh("run", "morning", *BY_KIND, KIT_HOOKS_NO_SOLO="1")
ok(part.exists() and "An alert" in part.read_text(encoding="utf-8"), "a failed run keeps the last good result")

# ---- kit_sections reads the new outcomes -------------------------------------------------------------------------
sys.path.insert(0, str(REPO / "shared"))
import kit_sections  # noqa: E402
(kit / "briefs/sections-weekly.tsv").write_text(f"{slow}\tisolated\tno result yet\n{child}\ttimeout\tafter 5 s\n",
                                                encoding="utf-8")
missing = dict(kit_sections.missing("weekly", kit=kit)) if hasattr(kit_sections, "missing") else None
run = kit_sections.read_run("weekly", kit)
ok(run.get(slow, {}).get("status") == "isolated" and run.get(child, {}).get("status") == "timeout",
   "kit_sections reads an isolated hook's line", run)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-hooks tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
