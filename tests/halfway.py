"""A command stopped at every step of its writing (1.9.8): the helper for the tests of what a stop halfway leaves.

  from halfway import stops

  stops(home, tool, args, records)   runs the command once whole in a copy of HOME, to learn its steps (each file opened to write,
                                     renamed, removed or copied over) and the end state; then once for each step, in a fresh copy,
                                     stopped dead just before that step, as a power cut would. Returns
                                     {"steps": n, "bad": [(k, file, why)], "stuck": [k...], "after": {file: bytes or None}}:
                                     bad is each stop that left one of RECORDS neither as it was nor as the whole run leaves it;
                                     stuck is each stop that changed none of them yet after which the same command, run again
                                     whole, didn't end as the whole run does (something the stop left was in its way).

RECORDS are paths from HOME. The stop is os._exit, so nothing is tidied: no finally, no atexit. Standard library only.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

STOPPER = r'''
import atexit, os, runpy, sys
_n, _count, _on, _prev = int(os.environ.get("HALFWAY_STOP_AT", "0")), [0], [True], [None]
_WR = os.O_WRONLY | os.O_RDWR


def _hook(event, args):
    if not _on[0]:
        return
    was, _prev[0] = _prev[0], None                        # the event just before this one, when it was a file opened by name to write
    if event == "open":
        mode, flags = (list(args) + [None, None, None])[1:3]
        if not (any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & _WR)):
            return
    elif event not in ("os.rename", "os.remove", "os.truncate", "shutil.copyfile"):
        return
    if isinstance(args[0], int):
        return                                            # a file already open, by its number: the step was the open that made it
    p = os.fsdecode(args[0]) if isinstance(args[0], (bytes, os.PathLike)) else str(args[0])
    if "__pycache__" in p or p.endswith(".pyc") or p == os.devnull:
        return
    if event == "open":
        if mode is None and was == (p, flags):
            return                                        # one open, said twice: Python 3.8 and 3.9's pathlib opens through os.open, and both speak
        if isinstance(mode, str):
            _prev[0] = (p, flags)
    _count[0] += 1
    if _count[0] == _n:
        if os.environ.get("HALFWAY_MID") and event == "open":
            # the stop falls inside this step: a file opened to write over is already empty, and what was to go in it never did
            mode, flags = (list(args) + [None, None, None])[1:3]
            if ("w" in mode) if isinstance(mode, str) else bool((flags or 0) & os.O_TRUNC):
                _on[0] = False
                try:
                    os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
                except OSError:
                    pass
                os._exit(71)
        os._exit(70)


def _say():
    _on[0] = False
    with open(os.environ["HALFWAY_COUNT"], "w") as f:
        f.write(str(_count[0]))


sys.addaudithook(_hook)
if not _n:
    atexit.register(_say)
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def _run(stopper, home, tool, args, at, count, today, mid=False):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "HALFWAY_", "XPC_", "TERM_SESSION"))}
    if mid:
        e["HALFWAY_MID"] = "1"
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(pathlib.Path(home) / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today,
             KIT_NOW=today + "T09:00:00", HALFWAY_STOP_AT=str(at), HALFWAY_COUNT=str(count), KIT_OSV_URL="http://127.0.0.1:9")
    return subprocess.run([sys.executable, str(stopper), str(tool), *[str(a) for a in args]], capture_output=True, encoding="utf-8", errors="replace", env=e, stdin=subprocess.DEVNULL, timeout=120)


def _state(home, records):
    """Each record's bytes (None when it isn't there), with this copy's own folder written as <HOME> so two copies can be compared."""
    out, root = {}, str(home).encode("utf-8")
    for rel in records:
        try:
            out[rel] = (pathlib.Path(home) / rel).read_bytes().replace(root, b"<HOME>")
        except OSError:
            out[rel] = None
    return out


def _copy(home, dest):
    """HOME copied to DEST, and every small text file in the copy that names HOME by its whole path made to name the copy instead:
    a Kit says where its library is that way, and a copy that pointed back at the first one would write there."""
    shutil.copytree(home, dest, symlinks=True)
    old, new = str(home).encode("utf-8"), str(dest).encode("utf-8")
    for f in pathlib.Path(dest).rglob("*"):
        try:
            if f.is_file() and not f.is_symlink() and f.stat().st_size < 1_000_000:
                raw = f.read_bytes()
                if old in raw:
                    f.write_bytes(raw.replace(old, new))
        except OSError:
            pass


def stops(home, tool, args, records, today="2026-12-01", most=400):
    home = pathlib.Path(home)
    work = pathlib.Path(tempfile.mkdtemp(prefix="kit-halfway-"))
    try:
        stopper = work / "stopper.py"
        stopper.write_text(STOPPER, encoding="utf-8")
        before = _state(home, records)
        whole = work / "whole"
        _copy(home, whole)
        r = _run(stopper, whole, tool, args, 0, work / "count", today)
        steps = int((work / "count").read_text()) if (work / "count").exists() else 0
        after = _state(whole, records)
        out = {"steps": steps, "bad": [], "stuck": [], "after": after, "code": r.returncode, "err": r.stderr[-400:]}
        for k in range(1, min(steps, most) + 1):
            for mid in (False, True):                     # just before the step, and inside it (a file opened to write over, still empty)
                here = work / f"stop{k}{'m' if mid else ''}"
                _copy(home, here)
                s = _run(stopper, here, tool, args, k, work / "none", today, mid)
                if s.returncode == 70 and mid:
                    shutil.rmtree(here, ignore_errors=True)
                    continue                              # this step isn't one a stop can fall inside: the stop before it was the same
                if s.returncode not in (70, 71):
                    out["bad"].append((k, "", f"the run didn't stop at step {k} (exit {s.returncode})"))
                    shutil.rmtree(here, ignore_errors=True)
                    continue
                now = _state(here, records)
                for rel in records:
                    if now[rel] != before[rel] and now[rel] != after[rel]:
                        out["bad"].append((k, rel, ("inside the step: " if mid else "") + ("missing" if now[rel] is None else "empty" if not now[rel] else f"{len(now[rel])} bytes that are neither the old file nor the new one")))
                if now == before:                         # nothing of yours had changed yet: the same command, run again, must get there
                    again = _run(stopper, here, tool, args, 0, work / "none", today)
                    if again.returncode != r.returncode or _state(here, records) != after:
                        out["stuck"].append((k, again.returncode, again.stderr.strip()[-200:]))
                shutil.rmtree(here, ignore_errors=True)
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)
