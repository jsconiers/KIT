#!/usr/bin/env python3
"""What a run says when something around it fails (1.10.2, items 341, 342, and 350), in both runners: a health check or an audit that hangs is stopped and
the brief goes on; a notice that couldn't be sent isn't logged as sent, and goes with the next text that does; a dashboard that wasn't rebuilt is in the
log; and a blank text, a lock, and a setup check that crashed are each said for what they are. A throwaway Kit, a fake claude, and a fake sender.
The Windows runner is run here under PowerShell 7, which tries its logic and not Windows itself: it's skipped without pwsh.
Run: python3 tests/test_1102_wrong_runs.py"""
import datetime as dt
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

INSTALL = pathlib.Path(__file__).resolve().parent.parent
fails = []
TODAY = f"{dt.date.today():%Y-%m-%d}"


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-1500:]}"))
    if not cond:
        fails.append(what)


def put(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def read(path):
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.exists() else ""


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


HANG = '''import os, pathlib, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(90)"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
(pathlib.Path(__file__).resolve().parents[{up}] / "{name}.pids").write_text(f"{{os.getpid()}} {{child.pid}}")
time.sleep(90)
(pathlib.Path(__file__).resolve().parents[{up}] / "{name}.waited").write_text("nobody stopped it")
'''


def way(name, tmp):
    home = tmp / name
    kit = home / "Claude/Agents/kit"
    shared, logs, log = kit / ".install/shared", kit / ".install/logs", kit / f".install/logs/{TODAY}.log"
    shutil.copytree(INSTALL / "shared", shared, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (kit / "briefs").mkdir()
    logs.mkdir()
    for gone in ("kit-hooks", "kit-briefprep", "kit-calcache", "kit-retention", "kit-quietday", "kit-update", "kit-restday"):
        if (shared / "bin" / gone).exists():
            (shared / "bin" / gone).unlink()
    put(shared / "deliver.py", '''import pathlib, sys
here = pathlib.Path(__file__).resolve().parents[2]
text = pathlib.Path(sys.argv[sys.argv.index("--text") + 1])
code = int((here / "code").read_text())
if code == 0:
    with open(here / "went.txt", "a", encoding="utf-8") as f:
        f.write(text.read_text(encoding="utf-8-sig") + "\\n")
sys.exit(code)
''')
    put(shared / "dashboard.py", "raise SystemExit(5)\n")
    put(shared / "doctor.py", HANG.format(up=2, name="doctor"))
    put(shared / "bin/kit-audit", HANG.format(up=3, name="audit"))
    put(shared / "bin/kit-cost", "import sys\nsys.exit('kit-cost broke')\n")
    put(shared / "bin/kit-degraded", "raise SystemExit(1)\n")
    put(shared / "bin/kit-wrap", '''import pathlib
here = pathlib.Path(__file__).resolve().parents[3]
if not (here / "wrap-ok").exists():
    raise SystemExit(4)
(here / "briefs/eod-text.txt").write_text("The wrap itself", encoding="utf-8")
''')
    put(shared / "morning/ticket_watch.py", "raise RuntimeError('the ticket check broke')\n")
    config = ('DELIVERY="local"\nOUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nCALENDAR_CACHE="off"\nCONNECTOR_CHECK="off"\nRUN_ALERTS="off"\nRUN_AWAKE="off"\n'
              'TICKET_WATCH="on"\nSKIP_DAYS=""\nRETRY="off"\n')
    put(shared / "morning/config", config)
    claude = f'#!/bin/bash\nprintf "%s\\n" "$@" > "{home}/asked.txt"\n' + ("" if name == "mac" else f'cat >> "{home}/asked.txt"\n') + \
        f'printf "\\n  \\n" > "{kit}/briefs/latest-text.txt"\necho \'{{"type":"result","result":"done","total_cost_usd":0.01,"usage":{{}}}}\'\n'
    put(home / ".local/bin/claude", claude, 0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_") and k != "XPC_SERVICE_NAME"}
    env.update(HOME=str(home), USERPROFILE=str(home), PATH=f"{home}/.local/bin{os.pathsep}{os.environ['PATH']}", KIT_TEST_CHECK_LIMIT="3", PYTHONUTF8="1")
    cmd = ["zsh", str(INSTALL / "platform/mac/morning/run.sh")]
    if name == "windows":
        env["KIT_DIR"] = str(kit)
        cmd = ["pwsh", "-NoProfile", "-File", str(INSTALL / "platform/windows/morning/run.ps1")]

    def run(mode, code):
        put(kit / "code", str(code))
        if log.exists():
            log.unlink()
        for d in logs.glob("*.done"):
            d.unlink()
        subprocess.run([*cmd, mode], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=240)
        return read(log)

    kept = logs / "unsent-notice-eod.txt"
    said = run("eod", 1)
    ok("delivery failed: the failure notice couldn't be sent" in said and "== sent failure notice" not in said, f"{name}: a failure notice that didn't go isn't logged as sent", said)
    ok("end-of-day wrap didn't finish" in read(kept) and read(kept).startswith("From "), f"{name}: it's kept, with the time it's from", read(kept))
    ok("the dashboard couldn't be rebuilt (exit 5)" in said, f"{name}: a dashboard that wasn't rebuilt is in the log", said)
    put(kit / "wrap-ok", "")
    said = run("eod", 0)
    went = read(kit / "went.txt")
    ok("== delivered" in said and "an earlier notice went now" in said and not kept.exists() and not list(logs.glob("*.trying")), f"{name}: the next text that goes takes it along", said)
    ok(went.index("The wrap itself") < went.index("couldn't be sent: Kit's end-of-day wrap"), f"{name}: after its own text", went)
    said = run("eod", 0)
    ok("an earlier notice" not in said, f"{name}: and only once", said)

    said = run("morning", 0)
    waited = [n for n in ("doctor", "audit") if (kit / f"{n}.waited").exists()]      # each leaves this if it's let finish
    health, asked = read(kit / "briefs/health.txt"), read(home / "asked.txt")
    ok(asked and not waited, f"{name}: a health check and an audit that hang don't hold the brief", (waited, said))
    ok("Health check: it gave no answer in 3 seconds" in health and "gave no answer in 3 seconds and was stopped; briefs" in health, f"{name}: and the brief is told about both", health)
    ok(said.count("stopped after 3 s") == 2, f"{name}: so is the log", said)
    pids = {n: read(kit / f"{n}.pids").split() for n in ("doctor", "audit")}
    time.sleep(1)
    left = [p for n in pids for p in (pids[n] if name == "mac" else pids[n][:1]) if alive(p)]      # taskkill /T takes the children on Windows itself
    ok(all(pids.values()) and not left, f"{name}: nothing of them is left running", (pids, left))
    ok("Not checked: the setup check failed" in asked and "the ticket check broke" in said, f"{name}: a ticket check that crashed is in the brief, and its error in the log", said)
    ok("usage limit couldn't be checked" in said, f"{name}: so is a usage limit that couldn't be checked", said)
    ok("== sent failure notice" in said and "== delivered" not in said, f"{name}: blank lines aren't a text: the notice goes instead", said)
    (shared / "kit_permissions.py").unlink()
    run("morning", 0)
    notice = read(logs / "failure-morning.txt")
    ok("permission list couldn't be built" in notice and "rc=0" not in notice, f"{name}: a run with no model says why, not rc=0", notice)
    for p in [p for n in pids for p in pids[n] if alive(p)]:
        os.kill(int(p), 9)


with tempfile.TemporaryDirectory(prefix="kit-1102r-") as t:
    tmp = pathlib.Path(t).resolve()
    for name, has in (("mac", sys.platform == "darwin" and shutil.which("zsh")), ("windows", os.name != "nt" and shutil.which("pwsh") and shutil.which("python"))):
        if not has:
            print(f"ok   {name}: not tried here (it needs {'a Mac' if name == 'mac' else 'pwsh and a python command, and not Windows itself: the claude here is a shell script'})")
            continue
        try:
            way(name, tmp)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            ok(False, f"{name}: the runs finished", f"{type(e).__name__}: {e}")
print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
