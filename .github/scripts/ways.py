#!/usr/bin/env python3
"""Run what a build changed each way a release is run, before anything is pushed (1.9.9).

GitHub's jobs each run Kit's tests a way of their own: the oldest Python, the newest, a Mac as a job it starts by itself would be,
and Windows. A Kit that keeps its tests runs them a fifth way every night, with none of the repository's own folders. 1.9.8 took
three pushes to pass the first four, and one of its tests failed the fifth after the release. This runs the tests a build changed
(run_tests.py --changed) each of those ways that this computer can stand in for, one after another, and says which passed.

  python3 .github/scripts/ways.py [--since REF] [--all] [--python PATH]... [--only WAY]... [--skip WAY]... [--jobs N] [--list]

The ways:
  this              this Python, as you'd run a test yourself
  python X.Y        every other Python it finds (python3.8 to python3.15 on the PATH, each --python, each path in KIT_PYTHONS)
  scheduled         as a job the Mac starts by itself (run_tests.py --as-scheduled)
  installed         as an install has them, and scheduled: no .git, .github, docs or dist (--as-installed)
  no-network        with the network taken away and each test listened to (--no-network; Linux with unshare and strace)
  windows-text      Windows' line ends, stood in for (KIT_WINLIKE; .github/scripts/winlike)
  windows-codepage  Windows' older code page for text (cp1252), when this computer has a locale near it (Latin-1 or Latin-9)

--all runs every test each way and not only what changed. A way this computer can't stand in for is named and left out. The last
two are stand-ins for GitHub's Windows job, so they run only the tests that job runs: the ones its steps name in
.github/workflows/checks.yml (of what changed, or with --all every one of them). The rest are tests Windows never runs. Run there
anyway, 33 of 236 failed for reasons no Windows has: a shell reading a command's words keeps the line end Windows adds, where
PowerShell doesn't, and a command started without the UTF-8 mode that every one of Kit's commands is started with on Windows. The
stand-ins find a test that writes or reads text the way only a Mac does, and nothing about Windows' paths or programs, which
GitHub's Windows jobs still have to show. Exits 1 if any way had a failure. Standard library only.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
RUN = HERE / "run_tests.py"


def version_of(py):
    try:
        r = subprocess.run([py, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def pythons(given):
    """{version: path} of the other Pythons here, oldest first; this one's own version is left out."""
    mine, found = "%d.%d" % sys.version_info[:2], {}
    names = list(given) + [p for p in os.environ.get("KIT_PYTHONS", "").split(os.pathsep) if p] + [f"python3.{n}" for n in range(8, 16)]
    for name in names:
        path = name if os.path.isabs(name) and os.path.isfile(name) else shutil.which(name)
        v = version_of(path) if path else None
        if v and v != mine and v not in found:
            found[v] = path
    return dict(sorted(found.items(), key=lambda kv: tuple(int(x) for x in kv[0].split("."))))


def cp1252_locale():
    try:
        r = subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    for name in r.stdout.split():
        if name.lower().replace("-", "").endswith(("cp1252", "iso88591", "iso885915")):
            return name
    return None


def windows_tests(root=None):
    """The tests GitHub's Windows job runs, by name: every tests/test_*.py its steps name in checks.yml, and not one that a note there
    only mentions. None when that can't be told (no workflow here, or no job by that name), and then the stand-in runs whatever
    was asked for."""
    try:
        text = ((root or HERE.parent.parent) / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"(?ms)^  windows-install:\n(.*?)(?=^  [a-z][a-z0-9_-]*:\n|\Z)", text)
    if not m:
        return None
    run = "\n".join(ln for ln in m.group(1).splitlines() if not ln.lstrip().startswith("#"))
    return sorted(set(re.findall(r"tests/(test_[a-z0-9_]+\.py)", run)))


def changed_tests(what):
    """The tests `run_tests.py --changed` would run, by name."""
    r = subprocess.run([sys.executable, str(RUN)] + what + ["--list"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return {ln.split()[0] for ln in r.stdout.splitlines() if ln.startswith("test_")}


def ways(given):
    """[(name, command prefix, extra environment, why it can't be run here or "")]"""
    out = [("this", [sys.executable], {}, "")]
    for v, path in pythons(given).items():
        out.append((f"python {v}", [path], {}, ""))
    posix = os.name != "nt"
    out.append(("scheduled", [sys.executable], {"__args": ["--as-scheduled"]}, "" if posix else "Windows has no such job"))
    out.append(("installed", [sys.executable], {"__args": ["--as-installed"] + (["--as-scheduled"] if posix else [])}, ""))
    can = sys.platform.startswith("linux") and shutil.which("unshare") and shutil.which("strace")
    out.append(("no-network", [sys.executable], {"__args": ["--no-network"]}, "" if can else "it needs Linux with unshare and strace"))
    win = HERE / "winlike"
    out.append(("windows-text", [sys.executable], {"KIT_WINLIKE": "1", "__windows": True, "PYTHONPATH": os.pathsep.join([str(win)] + [p for p in [os.environ.get("PYTHONPATH")] if p])},
                "" if posix and (win / "sitecustomize.py").is_file() else "this is Windows itself" if not posix else "the stand-in isn't here"))
    loc = cp1252_locale() if posix else None
    out.append(("windows-codepage", [sys.executable], {"LC_ALL": loc or "", "KIT_TEST_LOCALE": "1", "PYTHONCOERCECLOCALE": "0", "PYTHONUTF8": "0", "KIT_WINLIKE_CODEPAGE": "cp1252", "__windows": True,
                                                       "PYTHONPATH": os.pathsep.join([str(win)] + [p for p in [os.environ.get("PYTHONPATH")] if p])},
                "" if loc else "this is Windows itself" if not posix else "this computer has no Latin-1, Latin-9 or cp1252 locale (locale -a)"))
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", metavar="REF")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--python", action="append", default=[], metavar="PATH")
    ap.add_argument("--only", action="append", default=[], metavar="WAY")
    ap.add_argument("--skip", action="append", default=[], metavar="WAY")
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    todo = ways(a.python)
    known = {w[0] for w in todo}
    for name in a.only + a.skip:
        if name not in known:
            print(f"ways.py: no way called {name!r}. The ways here: {', '.join(w[0] for w in todo)}")
            return 2
    if a.list:
        for name, cmd, _env, why in todo:
            print(f"{name:<17} {'not here: ' + why if why else cmd[0]}")
        return 0
    what = [] if a.all else ["--changed"] + ([a.since] if a.since else [])
    rows, bad = [], 0
    logs = pathlib.Path(os.environ.get("KIT_WAYS_LOGS") or os.path.join(os.environ.get("TMPDIR") or "/tmp", f"kit-ways-{os.getpid()}"))
    logs.mkdir(parents=True, exist_ok=True)
    for name, cmd, extra, why in todo:
        if a.only and name not in a.only or name in a.skip:
            continue
        if why:
            rows.append((name, "left out", why))
            print(f"{name}: left out ({why})", flush=True)
            continue
        env = dict(os.environ, **{k: v for k, v in extra.items() if not k.startswith("__")})
        which = what
        theirs = windows_tests() if extra.get("__windows") else None
        if theirs is not None:                            # a stand-in for Windows: only what GitHub's Windows job runs
            mine = sorted(set(theirs) & changed_tests(what)) if what else theirs
            if not mine:
                rows.append((name, "passed", "nothing the Windows job runs changed"))
                print(f"{name}: nothing the Windows job runs changed", flush=True)
                continue
            which = [x for n in mine for x in ("--only", n)]
        args = cmd + [str(RUN)] + which + extra.get("__args", []) + (["--jobs", str(a.jobs)] if a.jobs else [])
        log = logs / (name.replace(" ", "-") + ".log")
        began = time.time()
        print(f"{name}: running ...", flush=True)
        with open(log, "w", encoding="utf-8") as f:
            rc = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, env=env, stdin=subprocess.DEVNULL).returncode
        lines = [ln for ln in log.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        last = lines[-1] if lines else ""
        if rc == 0:
            said = last if "passed" in last else "nothing changed" if any("Changed since" in ln and ": 0 tests" in ln for ln in lines) else last or "passed"
            rows.append((name, "passed", said))
        elif rc == 2:
            rows.append((name, "left out", last))
        else:
            bad += 1
            failed = [ln.split()[1] for ln in lines if ln.startswith("FAIL ") and len(ln.split()) > 1 and ln.split()[1].startswith("test_")]
            rows.append((name, "FAILED", (last + ": " if last else "") + ", ".join(sorted(set(failed))[:12]) + f" (the whole of it: {log})"))
        print(f"{name}: {rows[-1][1]} in {time.time() - began:.0f} s", flush=True)
    print("")
    for name, how, said in rows:
        print(f"{name:<17} {how:<9} {said}")
    print("\n" + (f"{bad} way{'' if bad == 1 else 's'} had a failure." if bad else "Every way that could be run here passed."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
