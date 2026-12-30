#!/usr/bin/env python3
"""1.9.13: the release check keeps the computer awake and says when it slept; the scan is given the commit the push sends."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
sys.dont_write_bytecode = True
import kit_releasecheck as rc  # noqa: E402

fails = []


def ok(cond, what, why=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f": {why}"))
    if not cond:
        fails.append(what)


class Clock:
    """time, with a sleep in it when it's told: the wall clock goes on and the other one stops."""

    def __init__(self):
        self.wall, self.mono = 1000.0, 50.0

    def time(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def go(self, awake, asleep=0):
        self.mono += awake
        self.wall += awake + asleep


real, clock = rc.time, Clock()
rc.time = clock
which, rc.shutil.which = rc.shutil.which, lambda name, *a, **k: None
try:
    a = rc.Awake()
    clock.go(600)
    ok(a.slept() == 0, "a long check with no sleep in it isn't called one")
    clock.go(5, 40)
    ok(a.slept() == 0, "nor is the clock being put right by a few seconds")
    clock.go(5, 7200)
    ok(a.slept() == 7240, "two hours asleep are counted", a.slept())
    a.done()
finally:
    rc.time, rc.shutil.which = real, which

if sys.platform == "darwin" and shutil.which("caffeinate"):
    a = rc.Awake()
    up = a.keeper is not None and a.keeper.poll() is None
    a.done()
    ok(up and a.keeper.poll() is not None, "the Mac is kept awake while it runs, and let go after")

# A whole check, in a repository of its own, whose clock sleeps during one part.
top = pathlib.Path(tempfile.mkdtemp(prefix="kit-1913-release-")).resolve()
try:
    repo = top / "repo"
    repo.mkdir()
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", HOME=str(top), USERPROFILE=str(top), EMAIL="t@example.com")
    git = lambda *x: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *x], env=env, capture_output=True, text=True)  # noqa: E731
    git("init", "-q", "-b", "main")
    (repo / ".github/scripts").mkdir(parents=True)
    (repo / ".github/scripts/checks.py").write_text("import sys\nprint('FAIL a test that watches the clock')\nsys.exit(1)\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "one")
    for asleep, want in ((7200, True), (0, False)):
        clock, real_run, said, copies = Clock(), rc.subprocess.run, [], []

        def run(cmd, *x, _asleep=asleep, _copies=copies, **k):
            if any("checks.py" in str(c) for c in cmd):
                clock.go(30, _asleep)
            if "clone" in cmd or "checkout" in cmd:
                _copies.append((k.get("env") or {}).get("EMAIL"))
            return real_run(cmd, *x, **k)
        rc.time, rc.subprocess.run = clock, run
        try:
            out = rc.run(repo, only=("files", "checks"), say=said.append)
        finally:
            rc.time, rc.subprocess.run = real, real_run
        row = [d for w, s, d in out["rows"] if w == "checks" and s == "FAILED"]
        ok(len(row) == 1 and ("slept 120 min" in row[0] and "again before you believe it" in row[0]) == want and not out["ok"],
           "a part that failed in a sleep says to run it again, and still counts as failed" if want else "and one that failed awake says nothing of sleep", out["rows"])
        ok(len(copies) == 2 and all(copies), "git is given an email, so it doesn't ask the network this computer's name to make one up", copies)
        ok(not any("slept" in d for w, _s, d in out["rows"] if w == "files"), "the part before it isn't blamed", out["rows"])

    # kit-release: the scan's range ends at the commit, whatever the tag says by then.
    loader = importlib.machinery.SourceFileLoader("kit_release_1913", str(ROOT / "shared/bin/kit-release"))
    kr = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_release_1913", loader))
    with contextlib.redirect_stdout(io.StringIO()):
        loader.exec_module(kr)
    hub = top / "hub.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(hub)], env=env, check=True)
    git("remote", "add", "origin", str(hub))
    git("push", "-q", "origin", "main")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "two")
    commit = git("rev-parse", "HEAD").stdout.strip()
    git("tag", "v9.9.9", "HEAD~1")                        # the tag, moved
    rng, out = kr.outgoing(repo, "origin", "main", "9.9.9", commit)
    ok(rng == f"origin/main..{commit}" and [c for c, _m, _t in out] == [commit], "the scan's range is the commits looked at", rng)
finally:
    shutil.rmtree(top, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
