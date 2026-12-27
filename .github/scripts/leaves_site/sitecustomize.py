"""What each of Kit's programs wrote, from real runs (1.9.8; .github/scripts/leaves.py puts this folder on PYTHONPATH).

Python loads a module named sitecustomize as it starts. With LEAVES_TRACE_LOG naming a file, every run of one of Kit's own programs
adds one JSON line there: what it wrote, in order, and how it ended. Without it, this does nothing at all. Nothing of Kit's loads it,
and it's never installed.

  {"cmd": "kit-lent", "args": ["returns", "add"], "code": 0, "ev": [["x", "K/.lent.json.1.2.tmp"], ["mv", "K/.lent.json.1.2.tmp", "K/lent.json"]]}

Kinds: w (opened to write over, at that name), x (made new), a (appended to), u (opened to change), mv (from, to), cp (from, to), rm,
rmtree, mkdir, sql. Paths: K/ Kit's folder, H/ the home folder, T/ the temporary folder, else whole. Python 3.12 or newer says how a
run ended when it left by raising SystemExit; older ones only when it called sys.exit."""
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


if _wanted():
    _ev, _st = [], {"code": None, "raised": None, "crash": None, "on": True}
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

    def _add(kind, *paths):
        got = [_p(x) for x in paths]
        if all(got) and len(_ev) < 6000 and not any(g.endswith((".pyc",)) or "__pycache__" in g or g.startswith(_own) or g == os.devnull for g in got):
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

    def _short(p, kit, home, tmp):
        for mark, root in (("K", kit), ("H", home), ("T", tmp)):
            if root and (p == root or p.startswith(root + os.sep)):
                return mark + p[len(root):].replace(os.sep, "/")
        return p.replace(os.sep, "/")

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
            line = {"cmd": os.path.basename(sys.argv[0]), "args": [str(a)[:40] for a in sys.argv[1:4]], "code": 0 if code is None else code,
                    "ev": [[e[0]] + [_short(os.path.realpath(os.path.dirname(x)) + os.sep + os.path.basename(x), kit, home, tmp) for x in e[1:]] for e in _ev]}
            fd = os.open(_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)      # one write: lines from two runs at once don't mix
            try:
                os.write(fd, (json.dumps(line) + "\n").encode("utf-8"))
            finally:
                os.close(fd)
        except Exception:                                     # noqa: BLE001
            pass

    atexit.register(_done)
