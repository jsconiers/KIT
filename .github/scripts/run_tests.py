#!/usr/bin/env python3
"""Run every test in tests/: test_*.py with this Python and test_*.sh with the shell its first line names (bash or
zsh), each in its own process with a time limit, several at once. One line per test, the failures' output at the
end, and a summary. Exits 1 if any test failed or ran out of time.

  python3 .github/scripts/run_tests.py [--jobs N] [--timeout SECONDS] [--only NAME]... [--skip NAME]... [--list]
                                       [--as-scheduled]

NAME is a test's file name (test_wrap.py) or its stem (test_wrap). The macOS job in .github/workflows/checks.yml runs
all of them, the way the Mac runs Kit; a test that needs something the machine lacks (pwsh, a 'python' command,
python-docx) says so and passes. Tests that check how long something took run one at a time, after the rest, so a
busy machine can't make them fail. Each run gets a temporary folder of its own that nobody else can open (1.9.1), as on a
Mac; Windows keeps its own. Standard library only.

--as-scheduled (1.9.3) gives each test the surroundings of a job the Mac starts by itself, not a Terminal's: a short PATH, no
language or terminal settings, no editor or shell of yours, the name launchd gives a job, and the root folder to start in. One
test failed only there, every night, and passed whenever anyone looked.
"""
import argparse
import atexit
import concurrent.futures as cf
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
# They time a wait or a time limit, so they run alone.
SERIAL = {"test_runsh.sh", "test_runps1.sh", "test_run_alerts.sh", "test_connector_health.sh", "test_usage_limit.py",
          "test_kit_hook.py", "test_calendar_cache.py", "test_outlook_recover.py", "test_kitrun.sh",
          "test_kitrun_mcp.sh"}


# A Mac's own temporary folder is closed to everyone else, and /tmp isn't: a test that only passes in one of them is wrong.
PRIVATE_TMP = None if os.name == "nt" else tempfile.mkdtemp(prefix="kt-")
if PRIVATE_TMP:
    atexit.register(shutil.rmtree, PRIVATE_TMP, ignore_errors=True)


def shell_for(path):
    first = path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
    return "zsh" if first and "zsh" in first[0] else "bash"


def command(path):
    if path.suffix == ".py":
        return [sys.executable, str(path)]
    return [shell_for(path), str(path)]


def scheduled_env():
    e = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "SYSTEMROOT", "GITHUB_ACTIONS", "TZ") if k in os.environ}
    here = os.path.dirname(sys.executable)
    e["PATH"] = os.pathsep.join([here, os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    e["XPC_SERVICE_NAME"], e["XPC_FLAGS"] = "com.example.kit.selftest", "0x0"
    return e


SCHEDULED = False


def run_one(path, timeout):
    started = time.time()
    env = dict(scheduled_env() if SCHEDULED else os.environ, PYTHONUTF8="0" if os.environ.get("KIT_TEST_LOCALE") else "1", PYTHONDONTWRITEBYTECODE="1",
               KIT_OSV_URL="http://127.0.0.1:9")                 # no test looks anything up
    if PRIVATE_TMP:
        env["TMPDIR"] = PRIVATE_TMP
    try:
        r = subprocess.run(command(path), cwd="/" if SCHEDULED else str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        rc, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        rc = 124
        out = ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
            + f"\n(stopped after {timeout} s)"
    return path.name, rc, out, time.time() - started


def last_line(out):
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    return lines[-1][:110] if lines else ""


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=max(2, min(6, (os.cpu_count() or 2))))
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--as-scheduled", action="store_true")
    a = ap.parse_args(argv)
    global SCHEDULED
    SCHEDULED = a.as_scheduled and os.name != "nt"
    want = {x for x in a.only}
    skip = {x for x in a.skip}
    tests = []
    for p in sorted(TESTS.glob("test_*")):
        if p.suffix not in (".py", ".sh") or not p.is_file():
            continue
        if want and p.name not in want and p.stem not in want:
            continue
        if p.name in skip or p.stem in skip:
            continue
        tests.append(p)
    if a.list:
        print("\n".join(p.name for p in tests))
        return 0
    if not tests:
        print("No tests matched.")
        return 1
    print(f"Running {len(tests)} test{'' if len(tests) == 1 else 's'} ({a.jobs} at a time; the timed ones alone, after), {a.timeout} s limit each, "
          f"with {sys.executable} ({sys.version.split()[0]})")
    started = time.time()
    results = []
    par = [p for p in tests if p.name not in SERIAL]
    ser = [p for p in tests if p.name in SERIAL]
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for fut in cf.as_completed([pool.submit(run_one, p, a.timeout) for p in par]):
            name, rc, out, took = fut.result()
            results.append((name, rc, out, took))
            print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:<34} {took:6.1f}s  {last_line(out)}", flush=True)
    for p in ser:
        name, rc, out, took = run_one(p, a.timeout)
        results.append((name, rc, out, took))
        print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:<34} {took:6.1f}s  {last_line(out)}", flush=True)
    failed = [r for r in results if r[1] != 0]
    for name, rc, out, _ in sorted(failed):
        print(f"\n===== {name} (exit {rc}) =====")
        lines = out.strip().splitlines()
        shown = [ln for ln in lines if ln.startswith(("FAIL", "Traceback", "  File", "Error", "E ")) or "Error" in ln]
        print("\n".join((shown or lines)[-60:]))
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed, in {time.time() - started:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
