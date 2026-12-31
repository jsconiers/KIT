"""kit_try: any command tried without doing it, for `kit-try COMMAND ARGS...` (1.9.13).

The command itself runs, on a private copy of Kit's records, so a command of several steps sees what its first ones wrote. What it
changed in the copy is then set beside the records, and the copy goes. Your records are only ever read.

  refused(install, name)      why a command isn't tried at all, or "": it isn't Kit's, it isn't on Python (so nothing can hold it), or
                              an install's own list (guards.d/*.json, "never_try": {name: why}) says never
  run(install, kit, words, out, err)    try it: {"code", "changed": [row, ...], "kept": how many of Kit's own notes changed, "refused":
                              [what it was stopped from doing], "after": whether anything changed after the first of those, "pages": whether it
                              would make a page again (the dashboard)}
  report(got, kit, name, ...) the lines that say so
  ready(root, box)            the environment that holds a program to a folder, for whoever else needs one (kit_trialweek)
  sweep()                     takes away a copy left by a try that was stopped dead (a power cut), once its program is gone

How it's held: each Python program it starts loads kit_door.hold before a line of the command's own, by a sitecustomize of ours, and
that's tried first: if it doesn't take, nothing is run. A held program writes inside the copy and nowhere else, reaches no network,
and starts only Kit's own Python programs (held the same way) and the few that only look. A command that needs more is told no, by
name, and the report says so.

The copy is in the system's scratch folder, readable only by you, and it goes at the end, after a failure or Ctrl-C too. On a Mac's own disk
it takes almost no room, since a copied file shares its place on the disk until one of the two changes.
Standard library only.
"""
import difflib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import kit_closed
import kit_door

HERE = pathlib.Path(__file__).resolve().parent
LOOKED_AT = (".git", "node_modules", ".install/backups", ".install/releases", ".install/snapshots", ".install/tests")      # linked to, not copied: they can be read there, and not written
EMPTY = (".install/tmp",)                                 # scratch, thousands of files on a Kit that's released from: the copy has the folder, with nothing in it
CODE = (".install/shared", ".install/bin", ".install/kit", ".install/platform")          # one call copies a whole folder of these, where the disk can
BIG = 64_000_000                                          # a file over this is linked too, where a copy would take real room
OURS = re.compile(r"^\.install/(?:logs|tmp|cache|undo)(?:/|$)|^\.install/state/shown(?:/|$)|\.(?:prev|lock|pyc|tmp)$|(?:^|/)(?:\.gitignore|__pycache__|\.DS_Store)(?:/|$)")
NAME = re.compile(r"[A-Za-z][\w.-]*")
PRE = "kit-try-"
SITE = '''import os, sys
if os.environ.get("KIT_TRY_ROOT"):
    sys.path.insert(0, os.environ["KIT_TRY_CODE"])
    try:
        import kit_door
        kit_door.hold(os.environ["KIT_TRY_ROOT"], os.environ["KIT_TRY_TO"])
        sys.kit_try_held = True
    except BaseException as e:
        os.write(2, ("kit-try: it couldn't be held (%s), so nothing was run\\n" % type(e).__name__).encode())
        os._exit(97)
    finally:
        sys.path.remove(os.environ["KIT_TRY_CODE"])
        sys.modules.pop("kit_door", None)                 # the hold stays; a program of another version loads its own
    _p = os.path.basename((getattr(sys, "argv", None) or [""])[0])
    if _p in ("dashboard.py", "life_dashboard.py", "team_dashboard.py"):      # a page made from the records: it's said, not made
        with open(os.environ["KIT_TRY_TO"] + ".pages", "a") as _h:
            _h.write(_p + "\\n")
        os._exit(0)
_mine = os.path.dirname(os.path.abspath(__file__))
for _d in sys.path:                                       # whatever this Python's own setup does, as before
    _f = os.path.join(_d, "sitecustomize.py")
    if _d and os.path.abspath(_d) != _mine and os.path.isfile(_f):
        with open(_f, encoding="utf-8") as _h:
            exec(compile(_h.read(), _f, "exec"), {"__name__": "sitecustomize", "__file__": _f})
        break
'''


class CantTry(Exception):
    pass


def find(install, name):
    for d in ("shared/bin", "bin"):
        p = pathlib.Path(install) / d / name
        if p.is_file():
            return p
    return None


def never(install):
    out = {}
    d = pathlib.Path(install) / "guards.d"
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            out.update(json.loads(f.read_text(encoding="utf-8-sig")).get("never_try") or {})
        except (OSError, ValueError, AttributeError, TypeError) as e:
            raise CantTry(f"{f.name}, which may name commands that are never tried, can't be read ({type(e).__name__}). Nothing was run") from None
    return out


def refused(install, name):
    if not NAME.fullmatch(name):
        return f"{name!r} isn't a command's name"
    why = never(install).get(name)
    if why:
        return f"{name} is never tried: {why}. Nothing was run"
    if name == "kit-try":
        return "a try of a try would show nothing new"
    p = find(install, name)
    if p is None:
        return f"{name} isn't one of Kit's own Python commands, so it can't be held to a copy. Nothing was run"
    try:
        with open(p, "rb") as f:
            first = f.readline(200)
    except OSError as e:
        return f"{name} can't be read ({e.strerror}). Nothing was run"
    if not (first.startswith(b"#!") and b"python" in first):
        return f"{name} isn't on Python (it's a shell script or an app), so it can't be held to a copy. Nothing was run"
    return ""


def _alive(pid):
    if os.name == "nt":
        return True                                       # it can't be asked without risk there: a copy is left until it's a day old
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def _away(folder):
    def again(fn, path, _e):
        try:
            os.chmod(os.path.dirname(path), 0o700)
            os.chmod(path, 0o700)
            fn(path)
        except OSError:
            pass
    for wait in (0, .2, 1):
        time.sleep(wait)
        shutil.rmtree(str(folder), onerror=again)
        if not os.path.lexists(str(folder)):
            return True
    return False


def sweep():
    for d in pathlib.Path(tempfile.gettempdir()).glob(PRE + "*-*"):
        m = re.fullmatch(re.escape(PRE) + r"(\d+)-\w+", d.name)
        try:
            st = d.lstat()
            mine = d.is_dir() and not d.is_symlink() and (os.name == "nt" or st.st_uid == os.getuid())
            if m and mine and (not _alive(int(m.group(1))) or time.time() - st.st_mtime > 86400):
                _away(d)
        except OSError:
            continue


def _cloner():
    """A copy that shares its place on the disk (a Mac's own), or None where there's no such thing."""
    if sys.platform != "darwin":
        return None
    try:
        import ctypes
        fn = ctypes.CDLL(None, use_errno=True).clonefile
        fn.argtypes, fn.restype = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32], ctypes.c_int
        return lambda a, b: fn(os.fsencode(a), os.fsencode(b), 1) == 0      # 1: a link is copied as a link
    except (ImportError, OSError, AttributeError):
        return None


def _mark(path):
    st = os.lstat(path)
    return [st.st_size, st.st_mtime_ns, st.st_ino, st.st_mode]


def _whole(src, dest, rel, clone, was, live):
    """One folder of Kit's own code copied in one call, with its marks. False, and nothing left behind, when it isn't plain files or the disk can't."""
    rows = []
    for base, dirs, files in os.walk(src):
        if any(d == "node_modules" or os.path.islink(os.path.join(base, d)) for d in dirs):
            return False
        for f in files:
            p = os.path.join(base, f)
            try:
                st = os.lstat(p)
            except FileNotFoundError:
                return False
            if not stat_file(st):
                return False
            rows.append((os.path.relpath(p, src), [st.st_size, st.st_mtime_ns, st.st_ino, st.st_mode]))
    if not clone(src, dest):
        shutil.rmtree(dest, ignore_errors=True)
        return False
    for at, mark in rows:
        r = f"{rel}/{at}".replace(os.sep, "/")
        try:
            was[r] = _mark(os.path.join(dest, at))
            live[r] = mark
        except FileNotFoundError:
            continue                                      # another command took it away meanwhile
    return True


def copy(kit, to):
    """KIT in TO. ({name: its mark in the copy}, {name: its mark in KIT}, [what was linked to and not copied])."""
    kit, to = os.path.realpath(str(kit)), str(to)
    clone, was, live, linked = _cloner(), {}, {}, []

    def link(a, b, rel, folder=False):
        try:
            os.symlink(a, b, target_is_directory=folder)
        except OSError:                                   # Windows without the right to make a link: it's left out, and said
            pass
        linked.append(rel)

    os.makedirs(to, mode=0o700)
    for base, dirs, files in os.walk(kit):
        rel = os.path.relpath(base, kit).replace(os.sep, "/")
        at = to if rel == "." else os.path.join(to, *rel.split("/"))
        for d in list(dirs):
            r = d if rel == "." else f"{rel}/{d}"
            src, dest = os.path.join(base, d), os.path.join(at, d)
            if os.path.islink(src) or r in LOOKED_AT or d == "node_modules":
                dirs.remove(d)
                inside = os.path.islink(src) and _under(os.path.realpath(src), kit)
                link(inside and os.path.join(to, inside) or os.path.realpath(src), dest, r, True)
            elif r in EMPTY:
                dirs.remove(d)
                os.mkdir(dest, 0o700)
            elif clone and r in CODE and _whole(src, dest, r, clone, was, live):
                dirs.remove(d)
            else:
                os.mkdir(dest, 0o700)
        for f in files:
            r = f if rel == "." else f"{rel}/{f}"
            src, dest = os.path.join(base, f), os.path.join(at, f)
            try:
                if os.path.islink(src):
                    inside = _under(os.path.realpath(src), kit)
                    link(inside and os.path.join(to, inside) or os.path.realpath(src), dest, r)
                    continue
                st = os.lstat(src)
                if not stat_file(st):
                    continue                              # a socket or a pipe: nothing to copy
                if not (clone and clone(src, dest)):
                    if st.st_size > BIG:
                        link(src, dest, r)
                        continue
                    shutil.copy2(src, dest)
                live[r] = [st.st_size, st.st_mtime_ns, st.st_ino, st.st_mode]
                was[r] = _mark(dest)
            except FileNotFoundError:
                continue                                  # another command took it away meanwhile
    return was, live, linked


def stat_file(st):
    import stat
    return stat.S_ISREG(st.st_mode)


def _under(path, top):
    top = top.rstrip(os.sep) + os.sep
    return path[len(top):] if path.startswith(top) else ""


def compare(kit, to, was, live):
    """[{"path", "how": new, changed, gone or who, "before", "after", "moved", "at"}]: BEFORE is the record as it is, read only now. MOVED: it changed
    during the try, by something else, so the two aren't a fair pair."""
    kit, to, out, seen = os.path.realpath(str(kit)), str(to), [], set()

    def raw(p):
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError:
            return None
    for base, dirs, files in os.walk(to):
        for f in files:
            p = os.path.join(base, f)
            r = os.path.relpath(p, to).replace(os.sep, "/")
            if os.path.islink(p):
                continue
            seen.add(r)
            now = _mark(p)
            if now == was.get(r):
                continue
            st = os.lstat(p)
            row = {"path": r, "at": max(st.st_mtime_ns, st.st_ctime_ns if os.name != "nt" else 0), "after": raw(p), "before": raw(os.path.join(kit, *r.split("/"))) if r in was else None, "moved": False}
            if r in was:
                try:
                    row["moved"] = _mark(os.path.join(kit, *r.split("/"))) != live[r]
                except OSError:
                    row["moved"] = True
                row["how"] = "changed" if row["after"] != row["before"] else "who" if now[3] != was[r][3] else ""
            else:
                row["how"] = "new"
            if row["how"]:
                out.append(row)
    for r in sorted(set(was) - seen):
        try:                                              # when it went: when its folder last changed
            at = os.lstat(os.path.dirname(os.path.join(to, *r.split("/")))).st_mtime_ns
        except OSError:
            at = time.time_ns()
        try:                                              # 1.10: it may have been written again, or gone already, while the try ran
            moved = _mark(os.path.join(kit, *r.split("/"))) != live[r]
        except OSError:
            moved = True
        out.append({"path": r, "how": "gone", "before": raw(os.path.join(kit, *r.split("/"))), "after": None, "moved": moved, "at": at})
    return sorted(out, key=lambda x: x["path"])


def _through(stream, sink, pairs):
    """What the command prints, as it prints it, with the copy's own path said as your folder's."""
    longest = max(len(a) for a, _b in pairs)
    left = b""
    try:
        while True:
            piece = os.read(stream.fileno(), 8192)
            left += piece
            for a, b in pairs:
                left = left.replace(a, b)
            hold = 0
            if piece:                                     # the end may be the start of the path, with the rest still to come
                for n in range(min(longest - 1, len(left)), 0, -1):
                    if any(a.startswith(left[-n:]) for a, _b in pairs):
                        hold = n
                        break
            go, left = left[:len(left) - hold], left[len(left) - hold:]
            if go and sink:
                sink(go)
            if not piece:
                return
    except (OSError, ValueError):
        pass


def ready(root, box):
    """The environment every program of a try is started in, held to the folder ROOT, with BOX (inside it) for Kit's. The hold is tried on
    a program of nothing first: CantTry when it doesn't take."""
    root = pathlib.Path(root)
    try:
        for d in ("tmp", "site"):
            (root / d).mkdir(mode=0o700, exist_ok=True)
        (root / "site" / "sitecustomize.py").write_text(SITE, encoding="utf-8")      # in place: in the throwaway folder
    except OSError as e:
        raise CantTry(f"the throwaway folder can't be written ({e.strerror or type(e).__name__}). Nothing was run") from None
    env = {k: v for k, v in os.environ.items() if k not in ("KIT_HOME", "PYTHONSAFEPATH", "PYTHONNOUSERSITE", "KIT_UNDO_GROUP")}
    env.update(KIT_DIR=str(box), KIT_TRY_ROOT=str(root), KIT_TRY_CODE=str(HERE), KIT_TRY_TO=str(root / "refused"), PYTHONPATH=os.pathsep.join([str(root / "site")] + [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x]),
               TMPDIR=str(root / "tmp"), TEMP=str(root / "tmp"), TMP=str(root / "tmp"), UNDO="off", GIT_OPTIONAL_LOCKS="0", PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    probe = subprocess.run([sys.executable, "-c", "import sys, os\nif not getattr(sys, 'kit_try_held', 0): sys.exit(3)\ntry: open(os.path.join(os.environ['KIT_TRY_ROOT'], '..', 'kit-try-probe'), 'w')\n"
                            "except PermissionError: sys.exit(0)\nsys.exit(4)"], env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=60, cwd=str(root))
    if probe.returncode:
        raise CantTry("this Python can't be held to a copy" + (f" (exit {probe.returncode})" if probe.returncode != 97 else "") + ". Nothing was run")
    (root / "refused").write_bytes(b"")                   # in place: in the throwaway folder
    return env


def run(install, kit, words, out=None, err=None):
    why = refused(install, words[0])
    if why:
        raise CantTry(why)
    if kit_door.on():
        raise CantTry("Kit is read-only here (KIT_READ_ONLY): run the command itself, which changes nothing and says so")
    if not hasattr(sys, "addaudithook"):
        raise CantTry("this needs Python 3.8 or later")
    if not os.path.isdir(str(kit)):
        raise CantTry(f"there's no Kit folder at {kit}")
    sweep()
    before = {}

    def stop(_n, _f):
        raise KeyboardInterrupt
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name) and threading.current_thread() is threading.main_thread():
            before[name] = signal.signal(getattr(signal, name), stop)
    root = child = None
    try:
        root = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix=f"{PRE}{os.getpid()}-")))
        os.chmod(root, 0o700)
        box = root / "kit"
        try:
            was, live, linked = copy(kit, box)
        except OSError as e:
            raise CantTry(f"a copy of Kit's folder couldn't be made ({e.strerror or type(e).__name__}). Nothing was run") from None
        env = ready(root, box)
        child = subprocess.Popen([sys.executable, str(find(install, words[0])), *words[1:]], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pairs = sorted({(os.fsencode(str(box)), os.fsencode(str(kit))), (os.fsencode(str(root)), b"(the copy)")}, key=lambda x: -len(x[0]))
        readers = [threading.Thread(target=_through, args=(s, k, pairs), daemon=True) for s, k in ((child.stdout, out), (child.stderr, err))]
        for t in readers:
            t.start()
        code = None
        while code is None:                               # in short waits: a signal the system gives to one of the readers' threads is acted on
            try:                                          # by this one only once it's back from waiting
                code = child.wait(1)
            except subprocess.TimeoutExpired:
                pass
        for t in readers:
            t.join(10)
        rows, no, pages = compare(kit, box, was, live), [], root / "refused.pages"
        for ln in (root / "refused").read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                no.append(json.loads(ln))
            except ValueError:
                no.append([0, "something it couldn't write down"])
        first = min((t for t, _w in no), default=None)
        mine = [r for r in rows if not OURS.search(r["path"])]
        for r in mine:
            r["after_no"] = first is not None and r["at"] >= first
        shown = list(dict.fromkeys(w.replace(str(box), str(kit)) for _t, w in no))
        return {"code": code, "changed": mine, "kept": len(rows) - len(mine), "refused": shown, "after": any(r["after_no"] for r in mine), "linked": linked,
                "pages": pages.is_file()}
    finally:
        for name in before:
            signal.signal(getattr(signal, name), signal.SIG_IGN)
        try:
            if child is not None and child.poll() is None:
                child.kill()
                child.wait()
            if root is not None and not _away(root):
                print(f"kit-try: the copy couldn't be taken away whole. It's yours only, and safe to delete: {root}", file=sys.stderr)
        finally:
            for name, how in before.items():
                signal.signal(getattr(signal, name), how)


def _lines(raw):
    try:
        return raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None


def _count(n, what):
    return f"{n:,} {what}{'' if n == 1 else 's'}"


def diff(row, most=12, wide=160):
    """[a line, ...] for one file: what goes with a minus, what comes with a plus."""
    a, b = _lines(row["before"] or b""), _lines(row["after"] or b"")
    if a is None or b is None:
        return [f"    (not text: {len(row['before'] or b''):,} bytes before, {len(row['after'] or b''):,} after)"]
    if row["how"] == "gone":
        return [f"    ({_count(len(a), 'line')})"]
    got = [x for x in difflib.unified_diff(a, b, n=0, lineterm="") if not x.startswith(("---", "+++", "@@"))] if len(a) + len(b) < 40_000 else None
    if got is None:
        return [f"    ({_count(len(a), 'line')} before, {len(b):,} after: too long to set side by side)"]
    if not got:
        return ["    (only its line ends)"]
    out = ["    " + (x if len(x) <= wide or not most else x[:wide] + "...") for x in (got[:most] if most else got)]
    return out + ([f"    ... and {_count(len(got) - most, 'more line')} (--full shows every one)"] if most and len(got) > most else [])


def tally(row):
    a, b = _lines(row["before"] or b""), _lines(row["after"] or b"")
    if a is None or b is None or len(a) + len(b) >= 40_000:
        return "its contents differ"
    d = [x[0] for x in difflib.unified_diff(a, b, n=0, lineterm="") if not x.startswith(("---", "+++", "@@"))]
    return f"{_count(d.count('+'), 'line')} in, {d.count('-'):,} out"


HOW = {"new": "new", "changed": "changed", "gone": "taken away", "who": "who may read it changes"}


def report(got, kit, name, full=False, closed=False):
    out, rows = [], got["changed"]
    if rows:
        out.append(f"{name} would change {_count(len(rows), 'file')} (this was a try: nothing was changed):")
    for r in rows:
        shut = not r["path"].startswith(".install/") and kit_closed.why(os.path.join(str(kit), *r["path"].split("/")), "chat", kit)
        out.append(f"  {r['path']}: {HOW[r['how']]}" + (", after it was refused something (below)" if r["after_no"] else "")
                   + (". It also changed while this ran, by something else, so the two sides aren't a fair pair" if r["moved"] else ""))
        if r["how"] != "who":
            out += [f"    ({tally(r)}; this folder is closed, so what they say is left out: --closed shows it)"] if shut and not closed else diff(r, 0 if full else 12)
    if not rows:
        out.append(f"{name} would change none of your records" + (", as far as it got" if got["refused"] else "") + ".")
    if got["kept"]:
        out.append(f"It would also bring {_count(got['kept'], 'file')} of Kit's own up to date (logs, locks, the copy from the save before).")
    if got["pages"]:
        out.append("It would make the dashboard's page again.")
    if got["refused"]:
        out.append("It was refused these, which a try can't hold:")
        most = len(got["refused"]) if full else 12
        out += [f"  {w}" for w in got["refused"][:most]] + ([f"  ... and {len(got['refused']) - most} more (--full names them)"] if len(got["refused"]) > most else [])
        out.append("For real it would go on from there, so this may not be all it does" + (", and what's marked above may come out differently" if got["after"] else "") + ".")
    if got["code"]:
        out.append(f"{name} ended with exit status {got['code']}.")
    return out


USAGE = "kit-try [--full] [--closed] [--quiet] COMMAND [ARGS ...]"


def main(argv, install, kit):
    opts = []
    argv = list(argv)
    while argv and argv[0].startswith("-"):
        opts.append(argv.pop(0))
    bad = [o for o in opts if o not in ("--full", "--closed", "--quiet")]
    if bad or not argv:
        print(f"kit-try: {'no option ' + bad[0] if bad else 'which command?'} ({USAGE})", file=sys.stderr)
        return 2

    def to(stream):
        def go(raw):
            try:
                getattr(stream, "buffer", stream).write(raw) if hasattr(stream, "buffer") else stream.write(raw.decode("utf-8", "replace"))
                stream.flush()
            except (OSError, ValueError):
                pass
        return go
    quiet = "--quiet" in opts
    try:
        if not quiet and not refused(install, argv[0]):
            print(f"What {argv[0]} says, on a copy:", flush=True)
        got = run(install, kit, argv, None if quiet else to(sys.stdout), None if quiet else to(sys.stderr))
    except CantTry as e:
        print(f"kit-try: {e}.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("kit-try: stopped. Nothing was changed, and the copy is gone.", file=sys.stderr)
        return 130
    print(("" if quiet else "\n") + "\n".join(report(got, kit, argv[0], "--full" in opts, "--closed" in opts)))
    return 1 if got["refused"] or got["code"] else 0
