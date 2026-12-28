"""What each of Kit's programs wrote, from real runs (1.9.8; .github/scripts/leaves.py puts this folder on PYTHONPATH).

Python loads a module named sitecustomize as it starts. With LEAVES_TRACE_LOG naming a file, every run of one of Kit's own programs
adds one JSON line there: what it wrote, in order, and how it ended. Without it, this does nothing at all. Nothing of Kit's loads it,
and it's never installed.

  {"cmd": "kit-lent", "args": ["returns", "add"], "code": 0, "ev": [["x", "K/.lent.json.1.2.tmp"], ["mv", "K/.lent.json.1.2.tmp", "K/lent.json"]]}

Kinds: w (opened to write over, at that name), n (the same, where no file was: 1.9.9, so a new file isn't read as one written
over), x (made new, and only if the name was free), a (appended to), u (opened to change), mv (from, to), cp (from, to), cn (a copy
to a name that was free), rm, rmtree, mkdir, sql. Paths: K/ Kit's folder, L/ the library's folder when it lies outside Kit's (1.9.9: the desks that keep their
records there had no rows), H/ the home folder, T/ the temporary folder, else whole. Python 3.12 or newer says how a run ended
when it left by raising SystemExit; older ones only when it called sys.exit.

"gaps" (1.9.9): every file a run changes is looked at again just before each later step of its writing, as a stop there would find
it. One that was there before the run and is there after it, and was missing or empty at such a moment, is listed with which
(["gone", "K/lent.json"]): a stop at that step would have lost it. So is one made empty and only filled a step later. Ten commands
were stopped dead at each step by hand in 1.9.8; this watches every step of every program the tests run.

"ran" (1.9.9): the other programs it started, by name only (kitmail, osascript, git; "python" for a piece of Python of its own):
what a command reaches for besides files, which is what a rule that lets it run without asking is trusting."""
import atexit
import json
import os
import sys

_LOG = os.environ.get("LEAVES_TRACE_LOG")


def _wanted():
    argv = getattr(sys, "argv", None) or [""]
    a0 = argv[0] or ""
    if not _LOG or not a0 or a0 in ("-c", "-m") or not os.path.isfile(a0):
        return False
    full = os.path.abspath(a0).replace(os.sep, "/")
    base = os.path.basename(full)
    if "/tests/" in full or "/site-packages/" in full or "/.github/" in full or "/leaves_site/" in full:
        return False
    return base.startswith("kit") or base in ("todo", "doctor.py", "deliver.py", "dashboard.py", "run_alerts.py", "guard_check.py", "life_dashboard.py") or "/shared/" in full or "/platform/" in full or "/bin/" in full


def _carry():
    """A program started with surroundings of its own is still heard (1.9.10). A test that gives a child its own PYTHONPATH, or a
    clean environment, took this folder off the path, and the child ran unheard: one test did. Every start made from Python has
    this folder put back at the front of the child's PYTHONPATH, and the log's name with it."""
    try:
        import subprocess
    except Exception:                                     # noqa: BLE001
        return
    here, made = os.path.dirname(os.path.abspath(__file__)), subprocess.Popen.__init__
    if getattr(made, "_leaves", False):
        return

    def init(self, *a, **k):
        env = k.get("env")
        if env is not None:
            try:
                env = dict(env)
                parts = [x for x in str(env.get("PYTHONPATH") or "").split(os.pathsep) if x]
                if here not in parts:
                    env["PYTHONPATH"] = os.pathsep.join([here] + parts)
                env.setdefault("LEAVES_TRACE_LOG", _LOG)
                k["env"] = env
            except Exception:                             # noqa: BLE001
                pass
        return made(self, *a, **k)
    init._leaves = True
    subprocess.Popen.__init__ = init


if _LOG:
    _carry()

if _wanted():
    _ev, _st = [], {"code": None, "raised": None, "crash": None, "on": True}
    _seen = {}                                            # each file this run changed: how it was first found, and the worst it was found since
    _ran = set()                                          # the other programs it started, by name
    _WR = os.O_WRONLY | os.O_RDWR
    _own = tuple(os.path.realpath(p) for p in {sys.prefix, sys.base_prefix, os.path.dirname(os.__file__)} if p)

    def _p(p):
        if isinstance(p, int) or p is None:
            return None
        try:
            p = os.fsdecode(os.fspath(p))
        except TypeError:
            return None
        return os.path.abspath(p) if p else None

    def _state(p):
        try:
            st = os.stat(p)
        except OSError:
            return "gone"
        return "there" if st.st_size or not os.path.isfile(p) else "empty"

    _tracer = os.path.abspath(sys.argv[1]) if os.path.basename(sys.argv[0]) == "kit_readtrace.py" and len(sys.argv) > 1 else None      # a test's own note of what a wrapped command read

    def _add(kind, *paths):
        got = [_p(x) for x in paths]
        if all(got) and _tracer not in got and len(_ev) < 6000 and not any(g.endswith((".pyc",)) or "__pycache__" in g or g.startswith(_own) or g == os.devnull for g in got):
            # Just before this step: how a stop here would find each file the run has changed so far (the audit hook speaks before the step).
            for q, was in _seen.items():
                now = _state(q)
                if now != "there" and was[1] != "gone":
                    was[1] = now
            if kind in ("w", "cp") and _state(got[-1]) == "gone":
                kind = "n" if kind == "w" else "cn"       # nothing was there to write over
            if kind in ("w", "n", "x", "a", "u", "mv", "cp", "cn", "rm"):
                for g in got:
                    if g not in _seen and len(_seen) < 400:
                        _seen[g] = [_state(g), "there"]
            _ev.append([kind] + got)

    def _hook(event, args):
        if not _st["on"]:
            return
        try:
            if event == "open":
                path, mode, flags = (list(args) + [None, None, None])[:3]
                if isinstance(mode, str):
                    kind = "w" if "w" in mode else "x" if "x" in mode else "a" if "a" in mode else "u" if "+" in mode else ""
                else:
                    f = flags or 0
                    kind = "" if not f & _WR else "x" if f & os.O_EXCL else "a" if f & os.O_APPEND else "w" if f & (os.O_TRUNC | os.O_CREAT) else "u"
                if kind:
                    _add(kind, path)
            elif event == "os.rename":
                _add("mv", args[0], args[1])
            elif event in ("os.remove", "os.rmdir") and len(args) > 1 and args[1] not in (None, -1) and not os.path.isabs(os.fsdecode(args[0])):
                pass                                      # a name inside a folder that's open (shutil.rmtree's own steps): where it is can't be told from here, and the rmtree itself is noted
            elif event == "os.remove":
                _add("rm", args[0])
            elif event in ("os.rmdir", "shutil.rmtree"):
                _add("rmtree", args[0])
            elif event == "os.mkdir":
                _add("mkdir", args[0])
            elif event == "os.truncate":
                _add("u", args[0])
            elif event == "shutil.copyfile":
                _add("cp", args[0], args[1])
            elif event == "sqlite3.connect":
                _add("sql", args[0])
            elif event in ("subprocess.Popen", "os.posix_spawn", "os.exec", "os.system") and len(_ran) < 60:
                words = args[1] if event != "os.system" and len(args) > 1 else args[0]
                words = [os.fsdecode(w) if isinstance(w, bytes) else str(w) for w in words] if isinstance(words, (list, tuple)) else str(os.fsdecode(words) if isinstance(words, bytes) else words).split()
                name = os.path.basename(words[0]) if words else ""
                if name.lower().startswith("python") or name == os.path.basename(sys.executable):
                    name = os.path.basename(words[1]) if len(words) > 1 and not words[1].startswith("-") else "python"
                if name:
                    _ran.add(name[:40])
        except Exception:                                     # noqa: BLE001 - never the command's problem
            pass

    sys.addaudithook(_hook)
    _real_exit = sys.exit

    def _exit(code=0):
        _st["code"] = code
        _real_exit(code)

    sys.exit = _exit
    if hasattr(sys, "monitoring"):
        try:
            _m = sys.monitoring
            _m.use_tool_id(4, "leaves")
            _m.register_callback(4, _m.events.RAISE, lambda code, off, exc: _st.__setitem__("raised", [exc.code]) if isinstance(exc, SystemExit) else None)
            _m.register_callback(4, _m.events.EXCEPTION_HANDLED, lambda code, off, exc: _st.__setitem__("raised", None) if isinstance(exc, SystemExit) else None)
            _m.set_events(4, _m.events.RAISE | _m.events.EXCEPTION_HANDLED)
        except Exception:                                     # noqa: BLE001
            pass
    _old = sys.excepthook

    def _crash(t, v, tb):
        _st["crash"] = t.__name__
        _old(t, v, tb)

    sys.excepthook = _crash

    def _short(p, kit, home, tmp, lib=None):
        for mark, root in (("K", kit), ("L", lib), ("H", home), ("T", tmp)):
            if root and (p == root or p.startswith(root + os.sep)):
                return mark + p[len(root):].replace(os.sep, "/")
        return p.replace(os.sep, "/")

    def _library(kit):
        """The library's folder, as Kit's own note of it says (memory/context/library.md), when it isn't inside Kit's folder."""
        try:
            import re
            with open(os.path.join(kit, "memory", "context", "library.md"), encoding="utf-8", errors="replace") as f:
                m = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`", f.read())
            lib = os.path.realpath(os.path.expanduser(m.group(1))) if m else None
            return lib if lib and lib != kit and not lib.startswith(kit + os.sep) else None
        except OSError:
            return None

    def _done():
        _st["on"] = False
        try:
            home = os.path.realpath(os.path.expanduser("~"))
            kit = os.path.realpath(os.path.expanduser(os.environ.get("KIT_DIR") or os.path.join(home, "Claude", "Agents", "kit")))
            import tempfile
            tmp = os.path.realpath(tempfile.gettempdir())
            code = _st["code"]
            if code is None and _st["raised"] is not None:
                code = _st["raised"][0]
            if _st["crash"]:
                code = "crash:" + _st["crash"]
            if code is not None and not isinstance(code, (int, str)):
                code = repr(code)
            if isinstance(code, str) and not code.startswith("crash:"):
                code = 1                                      # sys.exit("a message") is exit status 1
            lib = _library(kit)

            def short(x):
                return _short(os.path.realpath(os.path.dirname(x)) + os.sep + os.path.basename(x), kit, home, tmp, lib)
            line = {"cmd": os.path.basename(sys.argv[0]), "args": [str(a)[:40] for a in sys.argv[1:4]], "code": 0 if code is None else code,
                    "ev": [[e[0]] + [short(x) for x in e[1:]] for e in _ev]}
            gaps = []
            for q, (first, worst) in _seen.items():
                end = _state(q)
                if worst != "there" and end == "there" and (first == "there" or first == "gone" and worst == "empty"):
                    gaps.append([worst, short(q)])
            if gaps:
                line["gaps"] = gaps
            if _ran:
                line["ran"] = sorted(_ran)
            fd = os.open(_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)      # one write: lines from two runs at once don't mix
            try:
                os.write(fd, (json.dumps(line) + "\n").encode("utf-8"))
            finally:
                os.close(fd)
        except Exception:                                     # noqa: BLE001
            pass

    atexit.register(_done)
