#!/usr/bin/env python3
"""How much longer one test takes while it's listened to, measured on one computer (1.9.10).

  python3 .github/scripts/listen_cost.py tests/test_runps1.sh [--times 1] [--set NAME=VALUE ...] [--json OUT]

With the network taken away, run_tests.py listens to each test with strace. On GitHub the Windows runner's test took 837 seconds
that way against 190 plain, and nobody knew why. Before guessing: the same test, the same commit, the same computer, run plain, then
under the listener run_tests.py would choose, then under the heavier one, and once more with strace counting every call
(strace -f -c), which says how many programs the test started and which calls it makes most. A listener that stops a test only at its
connections still stops it at each signal, each new thread and each new program (ptrace does), so those are counted too (1.10.1). The reason turned
out to be new threads, which run_tests.py's listener() explains and now avoids; this stays, to show it if it comes back. --set runs it
all with a setting of your own, to try a reason. .github/workflows/measure.yml runs it on GitHub's own computers. Linux, with strace. It changes
nothing and takes the network from nothing: the cost of being listened to is the same with it there."""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests  # noqa: E402


def timed(cmd, env):
    began = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env, stdin=subprocess.DEVNULL)
    return round(time.time() - began, 1), r.returncode


def counted(cmd, env):
    """(seconds, programs started, [(call, times)] the ten made most) with strace counting every call."""
    out = os.path.join(tempfile.gettempdir(), f"listen-cost-{os.getpid()}.txt")
    began = time.time()
    subprocess.run(["strace", "-f", "-c", "-qq", "-o", out] + cmd, capture_output=True, env=env, stdin=subprocess.DEVNULL)
    took = round(time.time() - began, 1)
    rows = []
    try:
        for line in pathlib.Path(out).read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*[\d.]+\s+[\d.]+\s+\d+\s+(\d+)\s+(?:\d+\s+)?([a-z_0-9]+)\s*$", line)
            if m and m.group(2) != "total":
                rows.append((m.group(2), int(m.group(1))))
        os.unlink(out)
    except OSError:
        pass
    calls = dict(rows)
    return took, calls.get("execve", 0), sorted(rows, key=lambda r: -r[1])[:10], sum(calls.values())


def stops(cmd, env):
    """What the listener stops a test for besides its connections: {signals, threads, programs}, each counted once."""
    out = pathlib.Path(tempfile.gettempdir()) / f"listen-stops-{os.getpid()}.txt"
    subprocess.run(["strace", "-f", "-qq", "-e", "trace=clone,clone3,vfork,fork,execve", "-o", str(out)] + cmd, capture_output=True, env=env, stdin=subprocess.DEVNULL)
    got = {"signals": 0, "threads": 0, "programs": 0}
    try:
        with open(out, encoding="utf-8", errors="replace") as f:
            for line in f:
                got["signals"] += " --- SIG" in line
                got["threads"] += "CLONE_THREAD" in line
                got["programs"] += " execve(" in line and line.rstrip().endswith("= 0")
        out.unlink()
    except OSError:
        pass
    return got


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("test")
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", dest="put")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    if not sys.platform.startswith("linux") or not run_tests.shutil.which("strace"):
        print("listen_cost.py needs Linux with strace.")
        return 2
    path = pathlib.Path(a.test).resolve()
    cmd, env = run_tests.command(path), dict(os.environ, PYTHONDONTWRITEBYTECODE="1", KIT_OSV_URL="http://127.0.0.1:9")
    env.update(x.split("=", 1) for x in a.put if "=" in x)
    if a.put:
        print("with " + ", ".join(a.put))
    chosen, light = run_tests.listener()
    ways = [("plain", []), ("listened, as run_tests.py would" + (" (stopped at connections only)" if light else " (stopped at every call)"), chosen + ["-o", os.devnull])]
    if light:
        ways.append(("listened, stopped at every call", run_tests.LISTEN + ["-o", os.devnull]))
    got = {}
    for name, front in ways:
        runs = [timed(front + cmd, env) for _ in range(max(1, a.times))]
        got[name] = {"seconds": min(t for t, _rc in runs), "exit": runs[-1][1]}
        print(f"{got[name]['seconds']:8.1f} s  {name}" + ("" if not runs[-1][1] else f"   (the test ended with {runs[-1][1]})"), flush=True)
    plain = got["plain"]["seconds"] or 0.1
    for name in list(got)[1:]:
        print(f"          {name}: {got[name]['seconds'] / plain:.1f} times as long as plain")
    took, started, most, total = counted(cmd, env)
    print(f"{took:8.1f} s  with every call counted: {started} programs started, {total:,} calls in all; most: " + ", ".join(f"{c} {n:,}" for c, n in most))
    why = stops(cmd, env)
    print("          stopped for, besides connections: " + ", ".join(f"{n:,} {w}" for w, n in why.items()))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({"test": path.name, "ways": got, "stops": why, "counted": {"seconds": took, "programs": started, "calls": total, "most": most}}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
