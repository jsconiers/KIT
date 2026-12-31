#!/usr/bin/env python3
"""Tests for 1.10's one part that decides for both runners (shared/kit_runner.py), what each runner does when that part can't be used, and
the runs a sleeping computer cut off. Everything runs in throwaway folders with stand-ins for the model, the sender, and the rest; no
schedule, text, or mail is touched. The runs of run.sh need zsh, and those of run.ps1 need pwsh and a "python" command; each is skipped
where it can't run. Standard library only.

  python3 tests/test_1110_runner.py
"""
import concurrent.futures as cf
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent.parent
SHARED = HERE / "shared"
sys.path.insert(0, str(SHARED))
for k in [k for k in os.environ if k.startswith("KIT_") or k in ("SKIP_DAYS", "EOD", "RETRY_ON")]:
    os.environ.pop(k)
import kit_attempts  # noqa: E402
import kit_missed  # noqa: E402
import kit_mornings  # noqa: E402
import kit_runconfig  # noqa: E402
import kit_runner as kr  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-runner-")).resolve()
_n = [0]


def folder(name):
    _n[0] += 1
    d = TMP / f"{name}-{_n[0]}"
    d.mkdir(parents=True)
    return d


def put(p, text=""):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


# ---- the decisions, by the table that was recorded from both of 1.9.13's runners
def begin(mode, now, config="", files=(), env=None, platform="mac"):
    kit = folder("kit")
    conf = put(kit / "config", config)
    for f in files:
        put(kit / ".install" / f, "for a test\n")
    os.environ.update(env or {})
    try:
        return tuple(dict(kr.start(kit, kr.Conf(conf, platform), mode, dt.datetime.fromisoformat(now), platform))[k] for k in ("do", "test"))
    finally:
        for k in env or {}:
            os.environ.pop(k)


TUE, SAT = "2026-12-29T", "2026-12-26T"
SKIP, MARK = 'SKIP_DAYS="6 7"\n', "platform/mac/morning/test-run"
ASKED = {"KIT_REPLAY_RUN": "morning", "KIT_REPLAY_DATE": "2026-12-29"}
RUN, NOT, TRY = ("run", "no"), ("skip", "no"), ("run", "yes")
for name, want, got in [
        ("an ordinary morning", RUN, begin("morning", TUE + "07:45")),
        ("a skip day", NOT, begin("morning", SAT + "07:45", SKIP)),
        ("the weekly review keeps its own days", RUN, begin("weekly", SAT + "07:45", SKIP)),
        ("skip days with a comma name no day, as before", RUN, begin("morning", SAT + "07:45", 'SKIP_DAYS="6,7"\n')),
        ("paused", NOT, begin("morning", TUE + "07:45", files=["PAUSED"])),
        ("paused, with a test marker", NOT, begin("morning", TUE + "07:45", files=["PAUSED", MARK])),
        ("paused, and a replay", NOT, begin("replay", TUE + "07:45", files=["PAUSED"], env=ASKED)),
        ("done already", NOT, begin("morning", TUE + "07:45", files=["logs/2026-12-29.done"])),
        ("another day's mark", RUN, begin("morning", "2026-12-30T00:01", files=["logs/2026-12-29.done"])),
        ("another run's mark", RUN, begin("open", TUE + "09:45", files=["logs/2026-12-29.done"])),
        ("a test, on a skip day and done", TRY, begin("morning", SAT + "07:45", SKIP, [MARK, "logs/2026-12-26.done"])),
        ("the other computer's test marker", RUN, begin("morning", TUE + "07:45", files=[MARK], platform="windows")),
        ("the open read at 11:59", RUN, begin("open", TUE + "11:59")), ("and at noon", NOT, begin("open", TUE + "12:00")),
        ("the journal at 15:59, even as a test", NOT, begin("journal", TUE + "15:59", files=[MARK])), ("and at 16:00", RUN, begin("journal", TUE + "16:00")),
        ("the wrap switched off", NOT, begin("eod", TUE + "17:30", 'EOD="off"\n')), ("OFF in capitals is off", NOT, begin("eod", TUE + "17:30", 'EOD="OFF"\n')),
        ("no isn't off, as before", RUN, begin("eod", TUE + "17:30", 'EOD="no"\n')),
        ("a replay asked for properly, on a skip day and done", RUN, begin("replay", SAT + "07:45", SKIP, ["logs/2026-12-26.done"], ASKED)),
        ("a replay with nothing said", ("refuse", "no"), begin("replay", TUE + "07:45")),
        ("a replay of a day that isn't one", ("refuse", "no"), begin("replay", TUE + "07:45", env=dict(ASKED, KIT_REPLAY_DATE="29-Dec-2026"))),
        ("the hour the clocks go forward", RUN, begin("morning", "2027-03-14T03:00")), ("and the hour they go back", RUN, begin("morning", "2026-11-01T01:30"))]:
    ok(got == want, f"start: {name}", got)


def money(line, mode="morning", ess="", config="", resend=False, degraded=True):
    kit = folder("money")
    if degraded:
        put(kit / ".install/shared/bin/kit-degraded")
    d = dict(kr.budget(kit, kr.Conf(put(kit / "config", config)), mode, ess or mode, line, 0, resend))
    return d["level"], d["do"], bool(d["degrade"]), d["known"]


for name, want, got in [
        ("fine", ("ok", "run", False, "yes"), money("ok 10%")), ("near", ("warn", "run", False, "yes"), money("warn 85%; projected")),
        ("used up: the morning is written with no model", ("stop", "run", True, "yes"), money("stop 97%; over")),
        ("used up, degraded off", ("stop", "run", False, "yes"), money("stop 97%", config='DEGRADED_MODE="off"\n')),
        ("used up: another run is skipped", ("stop", "skip", False, "yes"), money("stop 97%", "worklist")),
        ("one named as essential goes on, in capitals too", ("stop", "run", False, "yes"), money("stop 97%", "weekly", config='COST_ESSENTIAL_MODES="morning Weekly"\n')),
        ("a replay counts as the run it replays", ("stop", "skip", False, "yes"), money("stop 97%", "replay", "weekly")),
        ("a resend uses no model, so it goes", "run", money("stop 97%", "replay", "weekly", resend=True)[1]),
        ("no answer isn't a budget used up", ("ok", "run", False, "no"), money("")), ("nor is nonsense", ("ok", "run", False, "no"), money("Traceback (most recent"))]:
    ok(got == want, f"budget: {name}", got)


def again(said, code=1, config="", **kw):
    d = dict(dict(timed_out=False, text=False, limited=False), **kw)
    return dict(kr.retry(kr.Conf(put(folder("again") / "config", config)), code, d["timed_out"], d["text"], d["limited"], said))["why"]


ok([again(x) for x in ("API Error: 529 Overloaded", "read ECONNRESET", "Error: Too Many Requests.", "bad prompt", "used 15290 tokens", "529 permission denied")]
   == ["Overloaded", "ECONNRESET", "Too Many Requests", "", "", ""], "retry: what will pass, and what won't")
ok(not any([again("529", code=0), again("529", timed_out=True), again("529", text=True), again("529", limited=True), again("529", config='RETRY_ON="Off"\n')]),
   "retry: never one that ended well, ran out of time, wrote its text, or met a usage limit, nor with RETRY_ON off")

conf = kr.Conf(put(folder("set") / "config", 'RUN_LOCK_WAIT="abc"\nRETRY_DELAY="-5"\nRUN_TIMEOUT=""\nRUN_TIMEOUT_WEEKLY="20m"\nHOOK_TIMEOUT=$((2*30))\nRUN_LOCK_STALE="999999"\n'
                                                   'QUIET_DAY="On"\nRETRY_ON="nope"\n'))
rows = kr.settings(conf, "weekly")
got, notes = dict(r for r in rows if r[0] != "note"), " | ".join(v for k, v in rows if k == "note")
ok((got["RUN_LOCK_WAIT"], got["RETRY_DELAY"], got["RUN_TIMEOUT"], got["RUN_TIMEOUT_WEEKLY"], got["RUN_LOCK_STALE"], got["BRIEF_PREP_LIMIT"]) == (1800, 0, 1200, 3000, 10800, 900),
   "settings: a number that can't be used is the usual one, and a wait below nothing is none", got)
ok("HOOK_TIMEOUT" not in got and got["QUIET_DAY"] == "on" and got["RETRY_ON"] == "on", "settings: what only the shell can work out is left to it; switches in any case", got)
ok(all(x in notes for x in ("RUN_LOCK_WAIT", "RUN_TIMEOUT_WEEKLY", "RUN_LOCK_STALE", "RETRY_ON")) and "RETRY_DELAY" not in notes, "settings: each damaged one is named", notes)
ok(kr.slept((100.0, 50.0), (15400.0, 1150.0)) == 14200 and kr.slept((1.0, 1.0), (5.0, 5.001)) == 0, "clock: the time asleep, and none when there was none")
one = put(folder("same") / "config", 'EOD="on"\n')
kit_runconfig.read(one)
st = one.stat()
two = put(one.with_name("next"), 'EOD="no"\n')
os.utime(two, ns=(st.st_atime_ns, st.st_mtime_ns))
os.replace(two, one)
ok(kit_runconfig.read(one)["EOD"] == "no", "a settings file saved again at the same moment, as long as before, is read again")

# ---- a run that was cut off
NOW = dt.datetime(2026, 12, 29, 9, 0)
JOBS = [{"id": f"com.pat.kit.{m}", "path": "", "times": [{"at": at, "days": [1, 2, 3, 4, 5]}]} for m, at in (("morning", "07:45"), ("worklist", "09:00"), ("eod", "17:30"))]


def stamp(t):
    return f"== Tue Dec 29 {t} PST 2026 "


def cut(log, now=NOW, files=()):
    kit = folder("cut")
    put(kit / ".install/logs/2026-12-29.log", "".join(stamp(t) + words + "\n" for t, words in log))
    for f, at in files:
        os.utime(put(kit / f), (at.timestamp(), at.timestamp()))
    return kit, [r["mode"] for r in kit_missed.cut_off(kit, now, JOBS)]


BEGAN = ("07:46:00", "start morning ")
ok(cut([BEGAN])[1] == ["morning"], "a run that began and has no end, with no run going, was cut off")
for name, log, files in [("one that ended", [BEGAN, ("07:55:00", "end morning rc=1")], []), ("one you stopped", [BEGAN, ("07:50:00", "morning run stopped by you (kit-tasks stop)")], []),
                         ("one whose next try was skipped", [BEGAN, ("08:20:00", "morning run skipped: 97% of the monthly budget used (stop at 95%)")], []),
                         ("a test", [("07:46:00", "start morning [Test] ")], []), ("the wrap", [("17:31:00", "start eod (kit-wrap, no model) ")], []),
                         ("one done today", [BEGAN], [(".install/logs/2026-12-29.done", NOW)]), ("a paused Kit's", [BEGAN], [(".install/PAUSED", NOW)]),
                         ("one whose text had begun to go", [BEGAN], [("briefs/unsent-morning.job.json", NOW)])]:
    ok(cut(log, files=files)[1] == [], f"not cut off: {name}")
ok(cut([BEGAN], files=[("briefs/unsent-morning.job.json", NOW - dt.timedelta(days=1))])[1] == ["morning"], "yesterday's unsent text doesn't stand in the way")
kit, _ = cut([("07:46:00", "morning: the legal holds couldn't be read (kit-retention holds, exit 1); the brief says so")])
ok([r["mode"] for r in kit_missed.missed(kit, NOW, JOBS)] == ["morning"], "one cut off while it was getting ready, with a word of it in the log, is a missed run")
kit, _ = cut([("07:46:00", "morning: nothing to do: SKIP_DAYS has today (2)")])
ok(kit_missed.missed(kit, NOW, JOBS) == [], "and one with nothing to do isn't")
kit, _ = cut([BEGAN])
real_going = kit_missed.kit_runs.going
kit_missed.kit_runs.going = lambda k: [type("R", (), {"mode": "morning", "state": "going", "why": "", "shares": {"all"}})()]
ok(kit_missed.cut_off(kit, NOW, JOBS) == [], "not cut off: one that's still going")
kit_missed.kit_runs.going = real_going
started = []
real_start, kit_missed.start = kit_missed.start, lambda run: (started.append(run["mode"]) or True, "")
said = [kit_missed.come_back(kit, NOW + dt.timedelta(minutes=m), JOBS[:1]) for m in (0, 15, 30, 45)]
ok(started == ["morning"] and "began at 07:46 and was cut off; started now" in said[1], "it's started again after ten minutes, once that day", (started, said))
kit, _ = cut([BEGAN])
put(kit / ".install/shared/morning/config", 'RUN_MISSED="off"\n')
started.clear()
[kit_missed.come_back(kit, NOW + dt.timedelta(minutes=m), JOBS[:1]) for m in (0, 15)]
ok(started == [], "RUN_MISSED off: it isn't")
kit, _ = cut([BEGAN])
[kit_missed.come_back(kit, dt.datetime(2026, 12, 29, 15, 1) + dt.timedelta(minutes=m), JOBS[:1]) for m in (0, 15)]
ok(started == [], "nor once it's no longer of use")
kit_missed.start = real_start

# ---- time asleep, apart from time at work
kit, _ = cut([("07:45:00", "Outlook check: ok"), ("07:55:00", "morning: asleep for 5 min while this run was going (300 s), which isn't counted as its work"), ("07:55:01", "start morning "),
              ("12:10:01", "morning: asleep for 240 min while this run was going (14400 s), which isn't counted as its work"), ("12:10:01", "end morning rc=0")])
row = kit_mornings.one(kit, kit / ".install/logs/2026-12-29.log")
ok((row["before"], row["model"], row["asleep"]) == (301, 900, 14700), "a morning's time asleep is counted apart from each part of it", row)
told = kit_missed.told(kit_missed.life(kit, "morning", NOW.date(), JOBS), NOW)
ok("15 min at work, and the computer was asleep for 240 min more" in told[0], "kit-tasks life says both", told[0])
ok(kit_attempts.attempts(kit, "2026-12-29", "morning")[0]["asleep"] == (300, 14400), "each try has both")

# ---- the runners themselves, with the shared part as it is and in every way it can go wrong
STAND = {
    "shared/deliver.py": "import os, pathlib, sys\na = sys.argv\nk = pathlib.Path(__file__).resolve().parents[2]\nopen(k / 'sent', 'a').write(a[a.index('--text') + 1].replace(chr(92), '/').split('/')[-1] + '\\n')\n",
    "shared/bin/kit-cost": "import os, sys\nprint(os.environ.get('FAKE_COST', 'ok 10%')) if sys.argv[1] == 'check' else None\n",
    "shared/bin/kit-degraded": "import pathlib\n(pathlib.Path(__file__).resolve().parents[3] / 'briefs/latest-text.txt').write_text('degraded')\n",
    "shared/kit_permissions.py": "import sys\nt = 'allow\\tRead\\ndeny\\tWrite\\n'\no = [a[6:] for a in sys.argv if a.startswith('--out=')]\nopen(o[0], 'w').write(t) if o else print(t, end='')\n"}
CLAUDE = """#!/bin/bash
K="$HOME/Claude/Agents/kit"
echo x >> "$K/calls"
if [ "$(wc -l < "$K/calls")" -le "${FAKE_FAILS:-0}" ]; then echo "API Error: 529 Overloaded" >&2; exit 1; fi
echo Hello > "$K/briefs/latest-text.txt"; echo Hello > "$K/briefs/worklist-text.txt"
echo '{"type":"result","result":"done"}'
"""
BROKEN = {"missing": None, "broken": "import sys\nsys.exit('it broke')\n", "slow": "import time\ntime.sleep(60)\n", "talking nonsense": "print('go ahead')\n",
          "cut short": "import sys\nprint('kit-runner 1 ' + sys.argv[1])\nprint('do\\trun')\n",
          "saying a run that's done isn't": "import sys\nprint('kit-runner 1 ' + sys.argv[1] + '\\ndo\\trun\\ntest\\tno\\nsay\\t\\nend 3')\n" }


def runner(which, part="as it is", mode="worklist", config="", files=(), env=None, more=None, bins=None, fault=""):
    home = folder(which)
    kit = home / "Claude/Agents/kit"
    inst = kit / ".install"
    for n, text in STAND.items():
        put(inst / n, text)
    for n in ("prompt.md", "prompt-worklist.md"):
        put(inst / "shared/morning" / n, "Hello\n")
    for n in ("kit_runconfig.py", "kit_runs.py", "kit_runner.py"):
        shutil.copy(SHARED / n, inst / "shared" / n)
    if part in BROKEN:
        (inst / "shared/kit_runner.py").unlink()
        if BROKEN[part]:
            put(inst / "shared/kit_runner.py", BROKEN[part])
    put(inst / "shared/morning/config", 'CONNECTION_CHECK="off"\nRUN_ALERTS="off"\nOUTLOOK_CHECK="off"\nCONNECTOR_CHECK="off"\nRETRY_DELAY="0"\nRUN_AWAKE="off"\n' + config)
    (kit / "briefs").mkdir()
    day = dt.date.today().isoformat()
    for f in files:
        put(inst / f.replace("DAY", day), "for a test\n")
    for f, text in (more or {}).items():
        put(kit / f.replace("DAY", day), text)
    b = home / ".local/bin"
    for n, text in (bins or {}).items():
        put(b / n, text).chmod(0o755)
    put(b / "claude", CLAUDE).chmod(0o755)
    put(b / "security", "#!/bin/bash\nexit 1\n").chmod(0o755)
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "ANTHROPIC_", "CLAUDE"))}
    e.update(HOME=str(home), USERPROFILE=str(home), PATH=f"{b}{os.pathsep}{e['PATH']}", KIT_TEST_DECIDE_LIMIT="2" if part == "slow" else "20", PYTHONDONTWRITEBYTECODE="1", **(env or {}))
    script = HERE / ("platform/mac/morning/run.sh" if which == "mac" else "platform/windows/morning/run.ps1")
    if fault:                              # the runner with a fault of its own put in before this line of it
        text = script.read_text(encoding="utf-8")
        ok(text.count("\n" + fault) == 1, f"{which}: the line to put a fault at is there", fault)
        script = put(home / "run.ps1", text.replace("\n" + fault, "\nthrow 'a fault for a test'\n" + fault))
    cmd = ["zsh", str(script), mode] if which == "mac" else ["pwsh", "-NoProfile", "-File", str(script), mode]
    r = subprocess.run(cmd, env=e, capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL)

    def lines(p):
        return p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []
    return {"calls": len(lines(kit / "calls")), "sent": lines(kit / "sent"), "done": len(list((inst / "logs").glob("*.done"))), "log": "\n".join(lines(inst / f"logs/{day}.log")), "rc": r.returncode,
            "lock": (inst / "logs/.run.lock").exists()}


# as the runners ask it, on the Python this test has: options first, then the files, which argparse alone refuses before Python 3.12
said = put(folder("asked") / "run.err", "API Error: 529 overloaded_error\n")
r = subprocess.run([sys.executable, str(SHARED / "kit_runner.py"), "retry", "--platform=mac", f"--file={said.parent / 'config'}", "--code=1", str(said), str(said)], capture_output=True, text=True, timeout=60)
ok(r.returncode == 0 and "do\tretry" in r.stdout, "the runners' question about a second try is understood, its files after its options", r.stdout + r.stderr[-300:])

HAVE = [w for w, need in (("mac", ("zsh", "perl", "python3")), ("windows", ("pwsh", "python"))) if os.name != "nt" and all(shutil.which(n) for n in need)]
if not HAVE:
    print("skip  the runners' own runs: they need zsh, or pwsh, on macOS or Linux")
SAID = "goes by its own rules, as before 1.10"
WENT = (1, ["worklist-text.txt"], 1)
plan = {}
for w in HAVE:
    plan[w, "as it is"] = dict()
    for part in BROKEN:
        plan[w, part] = dict(part=part)
    plan[w, "done, saying it isn't"] = dict(part="saying a run that's done isn't", files=["logs/DAY.worklist.done"])
    plan[w, "paused, broken"] = dict(part="broken", files=["PAUSED"])
    plan[w, "one failure, broken"] = dict(part="broken", env={"FAKE_FAILS": "1"})
    plan[w, "one failure"] = dict(env={"FAKE_FAILS": "1"})
    plan[w, "used up"] = dict(env={"FAKE_COST": "stop 97%; over"})
    plan[w, "numbers damaged"] = dict(config='RUN_LOCK_WAIT="abc"\nRUN_TIMEOUT_WORKLIST="soon"\nRUN_LOCK_STALE="x"\n')
    plan[w, "numbers damaged, missing"] = dict(part="missing", config='RUN_LOCK_WAIT="abc"\n')
    plan[w, "history locked"] = dict(more={".git/index.lock": "", ".git/HEAD": "ref: refs/heads/main\n", ".git/config": "[core]\n\trepositoryformatversion = 0\n", ".git/objects/x": "", ".git/refs/x": ""})
    plan[w, "holds unreadable"] = dict(mode="morning", more={".install/shared/bin/kit-retention": "import sys\nsys.exit(1)\n"})
if "mac" in HAVE:      # a full disk, near enough: the lock's folder can be made, and none of its files written, by root either (a folder has each name)
    plan["mac", "lock can't be filled"] = dict(config='RUN_LOCK_WAIT="0"\n', bins={"mkdir": '#!/bin/bash\n/bin/mkdir "$@" || exit 1\ncase "${@: -1}" in *.run.lock*) for f in shares token pid mode started run; do /bin/mkdir "${@: -1}/$f"; done ;; esac\n'})
if "windows" in HAVE:
    plan["windows", "a fault before the model"] = dict(mode="morning", fault='Write-Log "== $(Get-Date) start $Mode $Test"')
    plan["windows", "a fault after it's sent"] = dict(mode="morning", fault="} catch {\n    # A fault of the runner's own")
with cf.ThreadPoolExecutor(4) as ex:
    out = dict(zip(plan, ex.map(lambda k: runner(k[0], **plan[k]), plan)))
for w in HAVE:
    def r(name):
        x = out[w, name]
        return (x["calls"], x["sent"], x["done"]), x["log"]
    got, log = r("as it is")
    ok(got == WENT and SAID not in log, f"{w}: with the shared part, one run and one delivery", (got, log))
    for part in BROKEN:
        got, log = r(part)
        ok(got == WENT and log.count(SAID) == 1, f"{w}: the shared part {part}: the run goes, once, is delivered once, and says so once", (got, log))
    got, log = r("done, saying it isn't")
    ok(got == (0, [], 1), f"{w}: told to run what's done today: it doesn't", (got, log))
    got, log = r("paused, broken")
    ok(got == (0, [], 0) and "Kit is paused" in log, f"{w}: a broken part doesn't lift a pause", (got, log))
    for name in ("one failure", "one failure, broken"):
        got, log = r(name)
        ok(got == (2, ["worklist-text.txt"], 1) and "retrying worklist after transient failure (Overloaded)" in log, f"{w}: {name}: tried once more, sent once", (got, log))
    got, log = r("used up")
    ok(got == (0, ["cost-notice.txt"], 0) and "worklist run skipped: 97% of the monthly budget used (stop at 95%)" in log, f"{w}: the budget used up: skipped, and said", (got, log))
    for name in ("numbers damaged", "numbers damaged, missing"):
        got, log = r(name)
        ok(got == WENT, f"{w}: {name}: the run still goes", (got, log))

    got, log = r("history locked")
    ok(got == WENT and "the day's changes weren't saved to Kit's history" in log and "index.lock" in log, f"{w}: a history that can't be saved is said, and the run is as it was", (got, log))
    got, log = r("holds unreadable")
    ok(got[0] == 1 and "the legal holds couldn't be read (kit-retention holds, exit 1)" in log, f"{w}: legal holds that can't be read are said, not taken as none", (got, log))
if "mac" in HAVE:
    x = out["mac", "lock can't be filled"]
    ok(x["calls"] == 0 and x["done"] == 0 and not x["lock"] and "worklist run skipped" in x["log"], "mac: a lock with nothing in it isn't taken, and the run says it was skipped", x)

if "windows" in HAVE:
    x = out["windows", "a fault before the model"]
    ok(x["calls"] == 0 and len(x["sent"]) == 1 and "the runner stopped on a fault of its own: a fault for a test" in x["log"] and not x["lock"],
       "windows: a fault of the runner's own is logged, and the brief from Kit's files or a notice goes, once", x)
    x = out["windows", "a fault after it's sent"]
    ok((x["calls"], x["sent"], x["done"], x["lock"]) == (1, ["latest-text.txt"], 1, False), "windows: one after the brief went sends nothing more", x)

# ---- kit-briefprep's limit
ran = []
loader = importlib.machinery.SourceFileLoader("briefprep", str(SHARED / "bin/kit-briefprep"))
bp = importlib.util.module_from_spec(importlib.util.spec_from_loader("briefprep", loader))
loader.exec_module(bp)
bp.do = lambda args, out=None, timeout=60, keep=False, env=None, left=None, reuse=None: (ran.append((args[0], left)) or (0, [], []))
bp.together = lambda steps, left: ran.append(("together", left))
for said, mode, want in (("20m", "weekly", 880), ("20", "weekly", 880), ("", "weekly", 880), ("300", "weekly", 280), ("99999", "morning", 200)):
    ran.clear()
    bp.setting = lambda k, d="", said=said: said if k == "BRIEF_PREP_LIMIT" else d
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        bp.before(mode, True)
    got = dict(ran)
    ok(abs(got["together"] - want) < 3 and ("BRIEF_PREP_LIMIT" in err.getvalue()) == (said not in ("", "300")), f"kit-briefprep: a limit of {said!r} for the {mode} run", (got["together"], err.getvalue()))
    ok(got["kit-audience"] is not None and got["kit-audience"] <= want + 60, f"kit-briefprep: with {said!r}, what comes last has only the time that's left", got)

if "mac" in HAVE:      # what a sleeping Mac is held awake by, with a stand-in
    home = folder("awake")
    kit = home / "Claude/Agents/kit"
    for n, text in STAND.items():
        put(kit / ".install" / n, text)
    put(kit / ".install/shared/morning/prompt-worklist.md", "Hello\n")
    put(kit / ".install/shared/morning/config", 'CONNECTION_CHECK="off"\nRUN_ALERTS="off"\n')
    (kit / "briefs").mkdir()
    for n, text in (("claude", CLAUDE), ("security", "#!/bin/bash\nexit 1\n"), ("caffeinate", '#!/bin/bash\necho "$PPID $@" > "$HOME/awake"\n')):
        put(home / ".local/bin" / n, text).chmod(0o755)
    e = dict(os.environ, HOME=str(home), PATH=f"{home}/.local/bin{os.pathsep}{os.environ['PATH']}")
    subprocess.run(["zsh", str(HERE / "platform/mac/morning/run.sh"), "worklist"], env=e, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    for _ in range(30):
        if (home / "awake").is_file() and (home / "awake").read_text().strip():
            break
        time.sleep(0.1)
    words = (home / "awake").read_text().split() if (home / "awake").is_file() else []
    ok(words[1:-1] == ["-i", "-s", "-t", "14400", "-w"] and words[-1].isdigit(), "a run holds the Mac awake, tied to its own number", words)

with contextlib.suppress(OSError):
    shutil.rmtree(TMP)
print(f"{P} passed, {F} failed")
sys.exit(bool(F))
