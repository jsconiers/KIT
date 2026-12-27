#!/usr/bin/env python3
"""kit_readtrace: what a command really read, looked for, listed, wrote and started, from a real run of it (1.9.8).

  python3 kit_readtrace.py OUT COMMAND [ARGS...]   runs COMMAND (one of Kit's Python commands) as itself, with the same arguments,
                                                   input, output and exit code, and leaves the trace in OUT as JSON
  load(path)                                       the trace, or None when it isn't there or can't be read
  mark(path), state(trace)                         a file's size and time (None when it isn't there), and those of everything a trace
                                                   read, with each listed folder's names

The trace: {"read": [files opened to read], "asked": [paths it looked for without opening, there or not], "listed": [folders whose
names it read], "wrote": [files it opened to write, made, moved or removed], "ran": [programs it started], "net": [hosts it reached
for], "code": its exit code, "took": seconds}. Paths are whole. Python's own files and compiled copies are left out.

How each written file was written is there too, since that's what a stop halfway turns on: "replaced": [files put in place in one
step, by a rename of a file this run made], "inplace": [files opened to write over at their own name: a stop mid-write leaves half
of one], "appended": [files added to at the end], "removed": [files taken away], "left": [files this run made under a temporary name
and neither moved nor removed].

It listens to Python's own audit events (open, os.listdir, os.scandir, subprocess.Popen, socket.connect and the like), and to os.stat and
os.path.exists, which have none. Two things use it: a brief section's answer is kept for the day only while nothing in its trace
changed (kit_reuse), and the tests check what a command may leave behind against what a run of it left (tests/test_leaves_198.py).
What it can't see: whether the command went by the time of day. Standard library only.
"""
import json
import os
import re
import sys
import time

_seen = {"read": {}, "asked": {}, "listed": {}, "wrote": {}, "ran": [], "net": [], "steps": []}
TEMPORARY = re.compile(r"(?:^|[\\/])\.[^\\/]+\.\d+\.\d+(?:-\d+)?\.tmp$|\.tmp\d*$|\.tmp\.[^\\/]*$|\.part$")
_on = [False]
_real = {}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
OWN = tuple(os.path.realpath(p) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix, os.path.dirname(os.__file__)} if p)


def _path(p):
    """P as a whole path in text, or None for an open file's number and the like."""
    if isinstance(p, int) or p is None:
        return None
    try:
        p = os.fsdecode(os.fspath(p))
    except TypeError:
        return None
    return os.path.abspath(p) if p else None


def _note(kind, p):
    p = _path(p)
    if p:
        _seen[kind].setdefault(p, None)


def _step(kind, *paths):
    got = [_path(x) for x in paths]
    if all(got) and len(_seen["steps"]) < 20000:
        _seen["steps"].append((kind, *got))


def how(steps):
    """{"replaced", "inplace", "appended", "removed", "left"} from a run's writes in order: a file made and then renamed onto another
    replaced it in one step; a file opened to write at its own name was written in place."""
    made, out = set(), {"replaced": set(), "inplace": set(), "appended": set(), "removed": set()}
    for step in steps:
        kind, p = step[0], step[1]
        if kind in ("w", "x"):
            made.add(p)
            if kind == "w":
                out["inplace"].add(p)
        elif kind == "a":
            out["appended"].add(p)
        elif kind == "m":
            dst = step[2]
            if p in made:
                made.discard(p)
                out["inplace"].discard(p)
                out["replaced"].add(dst)
                out["inplace"].discard(dst)
            else:
                out["removed"].add(p)                     # a file that was there went to another name
                out["replaced"].add(dst)
        elif kind == "r":
            if p in made:
                made.discard(p)
                out["inplace"].discard(p)
            else:
                out["removed"].add(p)
    out["left"] = {p for p in made if TEMPORARY.search(p)}
    out["inplace"] -= out["left"]
    return {k: sorted(x for x in v if not _mine(x)) for k, v in out.items()}


def _name(x):
    return os.fsdecode(x) if isinstance(x, (bytes, os.PathLike)) else str(x)


def _hook(event, args):
    if not _on[0]:
        return
    try:
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & WRITE_FLAGS)
            _note("wrote" if writes else "read", path)
            if writes:
                if isinstance(mode, str):
                    kind = "a" if "a" in mode else "x" if "x" in mode else "w"
                else:
                    kind = "x" if (flags or 0) & os.O_EXCL else "a" if (flags or 0) & os.O_APPEND else "w"
                _step(kind, path)
        elif event in ("os.listdir", "os.scandir"):
            _note("listed", args[0] if args and args[0] is not None else ".")
        elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate", "os.chmod", "os.chown", "os.utime", "shutil.rmtree", "os.symlink", "os.link"):
            _note("wrote", args[1] if event in ("os.symlink", "os.link") else args[0])
            if event in ("os.remove", "os.truncate"):
                _step("r" if event == "os.remove" else "w", args[0])
        elif event in ("os.rename", "shutil.move", "shutil.copyfile", "shutil.copytree"):
            if event.startswith("shutil.copy"):
                _note("read", args[0])
            else:
                _note("wrote", args[0])
            _note("wrote", args[1])
            if event == "os.rename":
                _step("m", args[0], args[1])
            elif event == "shutil.copyfile":
                _step("w", args[1])
        elif event == "sqlite3.connect":
            _note("wrote", args[0])                       # a database may be written by any statement: counted as written
        elif event == "subprocess.Popen":
            cmd = args[1] if len(args) > 1 and args[1] else [args[0]]
            _seen["ran"].append(" ".join(str(x) for x in (cmd if isinstance(cmd, (list, tuple)) else [cmd]))[:300])
        elif event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile"):
            by = sys._getframe(1).f_code                  # who called it: subprocess's own posix_spawn is the start it has just named
            if not (event == "os.posix_spawn" and by.co_name == "_posix_spawn" and os.path.basename(by.co_filename) == "subprocess.py"):
                _seen["ran"].append(_name(args[0])[:300])
        elif event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "urllib.Request", "http.client.connect"):
            who = args[1] if event in ("socket.connect", "http.client.connect") and len(args) > 1 else args[0]
            _seen["net"].append(str(who)[:120])
    except Exception:                                     # noqa: BLE001 - quiet: a listener must never stop the command it listens to
        pass


class _Asking:
    """What stands in for os.stat and its kin while a run is listened to. An object and not a function: Python 3.8's pathlib keeps
    os.stat as an attribute of a class, and a function kept there is handed that class's instance as its first argument."""

    def __init__(self, name, real):
        self.__name__, self.real = name, real

    def __call__(self, path, *a, **kw):
        if _on[0]:
            _note("asked", path)
        return self.real(path, *a, **kw)


def _asking(name, real):
    return _Asking(name, real)


def start():
    """Begin listening. It can't be undone in this process: Python keeps an audit hook for good."""
    if _real:
        _on[0] = True
        return
    sys.addaudithook(_hook)
    for mod, names in ((os, ("stat", "lstat")), (os.path, ("exists", "lexists", "isfile", "isdir"))):
        for n in names:
            _real[(mod.__name__, n)] = getattr(mod, n)
            setattr(mod, n, _asking(n, getattr(mod, n)))
    _on[0] = True


def _mine(p):
    """Whether P is Python's own (its library, its compiled copies): never part of a trace."""
    return p.endswith((".pyc", ".pyo")) or f"{os.sep}__pycache__" in p or os.path.realpath(p).startswith(OWN)


def result(code=0, took=0.0):
    _on[0] = False
    wrote = sorted(p for p in _seen["wrote"] if not _mine(p))
    read = sorted(p for p in _seen["read"] if not _mine(p))
    listed = sorted(p for p in _seen["listed"] if not _mine(p))
    asked = sorted(p for p in _seen["asked"] if not _mine(p) and p not in _seen["read"] and p not in _seen["listed"])
    return {"read": read, "asked": asked, "listed": listed, "wrote": wrote, "ran": list(_seen["ran"]), "net": sorted(set(_seen["net"])),
            "code": code, "took": round(took, 3), **how(_seen["steps"])}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) and isinstance(got.get("read"), list) else None
    except (OSError, ValueError):
        return None


def mark(path):
    """[size, time] of a file or folder as it is now, or None when it isn't there."""
    try:
        st = (_real.get(("os", "stat")) or os.stat)(path)
    except OSError:
        return None
    import stat as _stat
    return [-1, 0] if _stat.S_ISDIR(st.st_mode) else [st.st_size, st.st_mtime_ns]      # a folder: only that it's there (its time moves with every file made in it)


def names(folder):
    """A folder's own names with each one's mark, in order; None when it can't be listed."""
    try:
        with os.scandir(folder) as it:
            return sorted([e.name, mark(e.path)] for e in it)
    except OSError:
        return None


def state(trace, skip=()):
    """{"files": {path: mark}, "folders": {path: names}} for everything TRACE read, asked after or listed. SKIP leaves places out:
    a list of folders, or a function saying whether a path is to be left out."""
    if callable(skip):
        kept = lambda p: not skip(p)                          # noqa: E731
    else:
        kept = lambda p: not any(p == s or p.startswith(s.rstrip(os.sep) + os.sep) for s in skip)      # noqa: E731
    files = {p: mark(p) for p in sorted(set(trace.get("read", [])) | set(trace.get("asked", []))) if kept(p)}
    return {"files": files, "folders": {p: names(p) for p in trace.get("listed", []) if kept(p)}}


def main(argv):
    if len(argv) < 2 or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help", "help") else 2
    out, tool = argv[0], argv[1]
    import runpy
    sys.argv = [tool] + list(argv[2:])
    sys.path[0] = os.path.dirname(os.path.abspath(tool))     # as if the command had been started itself
    began, code = time.monotonic(), 0
    start()
    try:
        runpy.run_path(tool, run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, str):
            _on[0] = False
            print(e.code, file=sys.stderr)
            code = 1
        else:
            code = e.code or 0
    finally:
        got = result(code, time.monotonic() - began)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except (OSError, ValueError):
            pass
        try:
            with open(out, "w", encoding="utf-8") as f:           # in place: what this one run read, for the tool that asked; new each run
                json.dump(got, f)
        except OSError:
            pass
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
