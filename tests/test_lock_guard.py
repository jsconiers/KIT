#!/usr/bin/env python3
"""The health check's Run lock guard line (1.8.6): on macOS the runner won't start without zsh/system
(zsystem flock), so doctor says when that module can't load, and how to fix it. Uses fake zsh scripts in a
throwaway folder; on a Mac it also checks the real /bin/zsh. Run: python3 tests/test_lock_guard.py"""
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import doctor  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"ok   {name}")
    else:
        FAIL += 1; print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def guard(**kw):
    doctor.results.clear()
    doctor.check_lock_guard(**kw)
    return [r for r in doctor.results if r[1] == "Run lock guard"]


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-lockguard-test-"))
    saved = os.environ.pop("KIT_TEST_LOCK_GUARD", None)
    try:
        if sys.platform != "darwin":
            check("off a Mac, no line (launchd and zsh are macOS only)", guard() == [], doctor.results)
        os.environ["KIT_TEST_LOCK_GUARD"] = "1"
        res = guard(zsh=str(tmp / "no-such-zsh"))
        check("a missing zsh fails, saying runs can't start",
              res and res[0][0] == "FAIL" and "can't start" in res[0][2], res)
        if os.name != "nt":
            bad = tmp / "zsh-broken"
            bad.write_text("#!/bin/sh\necho 'zsh: failed to load module: zsh/system' >&2\nexit 1\n")
            bad.chmod(0o755)
            res = guard(zsh=str(bad))
            check("a zsh that can't load zsh/system fails, says what happens, and how to look",
                  res and res[0][0] == "FAIL" and "don't start" in res[0][2] and "without a model" in res[0][2]
                  and "module_path" in res[0][2] and "failed to load module" in res[0][2], res)
            good = tmp / "zsh-good"
            good.write_text("#!/bin/sh\nexit 0\n")
            good.chmod(0o755)
            res = guard(zsh=str(good))
            check("a zsh that loads it is ok", res and res[0][0] == "ok", res)
            real = shutil.which("zsh")
            if real:
                res = guard(zsh=real)
                check(f"the zsh on PATH ({real}) loads zsh/system", res and res[0][0] == "ok", res)
        if sys.platform == "darwin":
            os.environ.pop("KIT_TEST_LOCK_GUARD", None)
            res = guard()
            check("this Mac's /bin/zsh loads zsh/system", res and res[0][0] == "ok", res)
        src = (REPO / "shared/doctor.py").read_text()
        check("the health check runs it", "check_jobs, check_lock_guard," in src)
        run_sh = (REPO / "platform/mac/morning/run.sh").read_text()
        check("run.sh never runs unguarded", '[ -n "$LOCK_GUARD_OK" ] || return 4' in run_sh
              and "unguarded, as before" not in run_sh)
    finally:
        os.environ.pop("KIT_TEST_LOCK_GUARD", None)
        if saved is not None:
            os.environ["KIT_TEST_LOCK_GUARD"] = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"lock guard check tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
