"""kit_door: the read-only door (1.9.12). With KIT_READ_ONLY=1 set, Kit's commands look at anything they usually may and change nothing.

  on()               whether the door is shut: KIT_READ_ONLY is set to anything but 0, off, no, or false
  check(path)        what the save helpers call first (kit_save, kit_ledger, kit_lock): raises ReadOnly when it's shut
  shut()             called as a command starts (kit_opts.ready): from here on, whatever this program tries to write, rename, delete, or
                     make is refused, and so is a request that sends something, a message, a signal to another program (one it started
                     itself may be stopped; 1.10), and starting any program but Kit's own (which are held the same way) and the few in
                     LOOKS, which only look
  database(path)     how to open one of Kit's databases: as usual, or to read only
  hold(root, to)     kit-try's door (1.9.13; kit_try): this program may write inside ROOT, a throwaway copy of Kit's records, and nowhere
                     else. What it's refused is written down in TO, and so is everything it would have sent, reached or started

The settings for a session or an agent behind the door are kit_doorset's (kit-permissions door).

What may still be written: the system's scratch folder, when it isn't in Kit's folder. Kit's own bookkeeping (its logs, the undo, what was
shown last) is left as it was, without a word. A command that had anything else refused ends with a line that says so. One record is
still written: connector-guard's audit log, since a session that only looks is no reason to stop logging what it asked for.

What it can't stop: a program that isn't Kit's (an editor, a shell's own redirection, a connector), and a program that takes the variable
away first. The settings file closes those as far as Claude Code's rules can. Only a session with no tool but these is sure.
Standard library only; Python 3.8 and later.
"""
import json
import os
import sys
import tempfile
import time

SAID = "Kit is read-only here (KIT_READ_ONLY), so nothing was changed"
# program: the first words it may be started with, or () for any. They print and change nothing
LOOKS = {"git": ("status", "log", "show", "diff", "rev-parse", "ls-files", "cat-file", "symbolic-ref", "rev-list", "ls-tree", "describe", "check-ignore", "merge-base", "for-each-ref", "blame", "grep"),
         "launchctl": ("print", "list", "blame"), "pmset": ("-g",), "defaults": ("read",), "ps": (), "uname": (), "sw_vers": (), "vm_stat": (), "df": (), "uptime": (), "which": (),
         "pdftotext": (), "pdfinfo": (), "mdls": ()}
# what changes a file: where its paths are among what Python tells, each with the place of the open folder it's named from, if it has one.
# (1.9.13: taking a folder away names each file in it that way, and those names were looked for in the folder the program was in)
WRITES = {"os.rename": ((0, 2), (1, 3)), "os.remove": ((0, 1),), "os.rmdir": ((0, 1),), "os.mkdir": ((0, 2),), "os.truncate": ((0, None),), "os.chmod": ((0, 2),), "os.chown": ((0, 3),), "os.utime": ((0, 3),),
          "os.setxattr": ((0, None),), "os.removexattr": ((0, None),), "os.chflags": ((0, None),), "os.link": ((1, 3),), "os.symlink": ((1, 2),)}
FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_shut, _refused, _said, _scratch = [False], [], [False], []
_root, _to = [None], [None]                               # kit-try's copy, and the open file its refusals go in
TRYING = "This is only a try (kit-try), so nothing was sent, started, or changed outside its copy"


class ReadOnly(PermissionError):
    """Something that would have changed a file, behind the read-only door."""

    def __init__(self, what=""):
        super().__init__(13, _words(), what or None)

    def __str__(self):                                    # a command says its errors by their words: said there, it isn't said again at the end
        _said[0] = True
        return _words()


def _words():
    return TRYING if _root[0] else SAID


def on():
    return os.environ.get("KIT_READ_ONLY", "").strip().lower() not in ("", "0", "off", "no", "false")


def _within(p, top):
    return p == top or p.startswith(top.rstrip(os.sep) + os.sep)


def _kit():
    return os.path.realpath(os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def _folder(fd):
    """The path of an open folder, or None when this system won't say."""
    try:
        if sys.platform == "darwin":
            import fcntl
            return os.fsdecode(fcntl.fcntl(fd, getattr(fcntl, "F_GETPATH", 50), b"\0" * 1024).split(b"\0")[0]) or None
        return os.readlink(f"/proc/self/fd/{fd}")
    except (ImportError, OSError, ValueError):
        return None


def _may(path, folder=None):
    if path is None or isinstance(path, int):             # an open file: it was let through, or not, when it was opened
        return True
    try:
        p = os.fsdecode(path)
        if isinstance(folder, int) and folder >= 0 and not os.path.isabs(p):
            at = _folder(folder)
            if at is None:
                return False
            p = os.path.join(at, p)
        real = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(p))), os.path.basename(p))
    except (TypeError, ValueError):
        return False
    if real in ("/dev/null", "/dev/tty", "/dev/stdout", "/dev/stderr") or p.lower() in ("nul", "con"):
        return True
    if _root[0]:
        return os.path.isdir(_root[0]) and _within(real, _root[0]) and _within(os.path.realpath(real), _root[0])      # (one that outlives the try can't make its copy again)
    return not _within(os.path.realpath(real), _kit()) and not _within(real, _kit()) and any(_within(os.path.realpath(real), t) for t in _scratch)


def _refuse(what, path=""):
    if _root[0]:
        _refused.append(what)
        os.write(_to[0], (json.dumps([time.time_ns(), what[:400]]) + "\n").encode("utf-8"))
        raise ReadOnly(what)
    at = os.path.realpath(os.fsdecode(path)) if path else ""
    if not (at and _within(at, os.path.join(_kit(), ".install"))):       # bookkeeping isn't worth a line
        _refused.append(what)
    raise ReadOnly(what)


def check(path=""):
    """Raise ReadOnly when the door is shut. A save helper calls it before it does anything."""
    if on():
        shut()
        if not (path and _may(path)):
            _refuse(f"write {path}", path)


def _program(args):
    """Whether a program may be started: one of Kit's own on Python, or one of LOOKS."""
    words = args[1] if len(args) > 1 and args[1] else [args[0]]
    if isinstance(words, (str, bytes)):
        return False                                      # a shell's line could be anything
    words = [os.fsdecode(w) for w in words]
    name, rest = os.path.basename(words[0]).lower(), words[1:]
    name = name[:-4] if name.endswith(".exe") else name
    env = args[3] if len(args) > 3 else None
    need = ("KIT_TRY_ROOT", "KIT_DIR", "PYTHONPATH") if _root[0] else ("KIT_READ_ONLY",)
    env = os.environ if env is None and _root[0] else env
    env = None if env is None else {os.fsdecode(a): os.fsdecode(b) for a, b in env.items()}
    kept = env is None or all(n in env for n in need)      # else it would start with the door open
    if _root[0] and kept:
        kept = all(env[n] == os.environ.get(n) for n in need)
        for w in rest:                                    # a Python told to pass over its settings would start without the hold
            if not w.startswith("-") or w in ("-c", "-m"):
                break
            kept = kept and not any(c in w for c in "IES")
    here = os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    own = lambda p: any(_within(os.path.realpath(p), top) for top in (here, os.path.join(_kit(), ".install")))  # noqa: E731
    if name.startswith("python") or os.path.realpath(words[0]) == os.path.realpath(sys.executable):
        while rest and rest[0] in ("-I", "-u", "-B", "-E", "-s"):
            rest = rest[1:]
        return kept and bool(rest) and not rest[0].startswith("-") and own(rest[0])
    if name in LOOKS and not (_root[0] and name == "pdftotext" and rest[-1:] != ["-"]):      # (given a second name, that one writes a file)
        while name == "git" and rest[:1] in (["-C"], ["-c"]):
            rest = rest[2:]
        return not LOOKS[name] or bool(rest) and rest[0] in LOOKS[name] and not any(r.startswith(("--output", "--ext-diff")) for r in rest)
    if own(words[0]):
        try:
            with open(words[0], "rb") as f:
                first = f.readline(200)
                return kept and b"python" in first and not (_root[0] and b" -" in first)
        except OSError:
            return False
    return False


def _started(pid):
    """Whether PID is a program this one started and hasn't been told the end of: the system says so, not the program (1.10)."""
    if os.name == "nt" or not isinstance(pid, int) or pid <= 1:      # 0 and below are whole groups
        return False
    if hasattr(os, "waitid"):
        try:
            os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)      # only looks: its end is still there to be told
            return True
        except OSError:
            return False
    import subprocess
    try:
        r = subprocess.run(["/bin/ps", "-o", "ppid=", "-p", str(pid)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        return r.stdout.strip() == str(os.getpid()).encode()
    except (OSError, ValueError):
        return False


def _hook(event, args):
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        if (any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & FLAGS)) and not (_may(path) and not (
                _root[0] and mode is None and not isinstance(path, int) and not os.path.isabs(os.fsdecode(path)))):      # (which folder it's named from isn't told)
            _refuse(f"write {path}", path)
    elif event in WRITES:
        for i, at in WRITES[event] + (((0, 2),) if event == "os.link" and _root[0] else ()):      # a second name for a file outside would be a way to change it
            p, folder = args[i], args[at] if at is not None and at < len(args) else None
            if not _may(p, folder):
                if event == "os.mkdir" and os.path.isdir(p):
                    raise FileExistsError(17, "File exists", os.fsdecode(p))
                _refuse(f"{event[3:]} {os.fsdecode(p)}", p)
    elif event == "sqlite3.connect":
        at = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes, os.PathLike)) else ""
        if at not in ("", ":memory:") and "mode=ro" not in at and "immutable=1" not in at and not _may(at):
            _refuse(f"open {at} to change it", "" if at.startswith("file:") else at)
    elif event == "subprocess.Popen":
        if not _program(args):
            words = args[1] if len(args) > 1 and args[1] else args[0]
            _refuse(f"start {os.path.basename(os.fsdecode(words[0] if isinstance(words, (list, tuple)) else words).split(' ')[0])}" if _root[0] else f"start {args[0]}")
    elif event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile"):
        if os.path.basename(sys._getframe(1).f_code.co_filename) != "subprocess.py":
            _refuse(f"start {args[0]}")
    elif event in ("os.kill", "os.killpg"):
        if args[1] != 0 and not (event == "os.kill" and _started(args[0])):
            _refuse("stop a program")
    elif event == "urllib.Request":
        if args[1] is not None or (len(args) > 3 and str(args[3] or "GET").upper() not in ("GET", "HEAD")):
            _refuse("send something")
    elif event in ("smtplib.connect", "ftplib.connect", "imaplib.open", "poplib.connect", "telnetlib.Telnet.open"):
        _refuse("reach a mail or file server")
    elif _root[0] and (event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg") or event.startswith("winreg.") and event.split(".")[1][:3] in ("Set", "Cre", "Del", "Sav", "Loa")
                       or event == "ctypes.dlopen" and os.name != "nt"):
        _refuse("load a system library, which can't be held" if event.startswith("ctypes") else "change the registry" if event.startswith("winreg") else "reach the network")


def _told(kind, err, tb, _before=None):
    if isinstance(err, ReadOnly):
        _said[0] = True
        print(f"{os.path.basename(sys.argv[0] or 'kit')}: {_words()}.", file=sys.stderr)
    else:
        (_before or sys.__excepthook__)(kind, err, tb)


def _last():
    if _refused and not _said[0]:
        try:
            print(f"{SAID}, whatever is said above.", file=sys.stderr)
        except (OSError, ValueError):
            pass


def shut():
    """Hold this program to the door, when it's shut. Called again, it does nothing."""
    if _shut[0] or not on():
        return
    _shut[0] = True
    if not hasattr(sys, "addaudithook"):
        return
    import atexit
    _scratch[:] = [os.path.realpath(tempfile.gettempdir())]  # found now: looking for it later would try a file in each candidate
    sys.dont_write_bytecode = True
    before = sys.excepthook
    sys.excepthook = lambda kind, err, tb: _told(kind, err, tb, before)
    atexit.register(_last)
    sys.addaudithook(_hook)


def hold(root, to):
    """Hold this program to ROOT (kit-try; 1.9.13), before anything of the command's own runs. TO: the file its refusals are added to."""
    if not hasattr(sys, "addaudithook"):
        raise RuntimeError("this Python can't be held")
    if _root[0]:
        return
    _to[0] = os.open(to, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    _root[0] = os.path.realpath(root)
    before = sys.excepthook
    sys.excepthook = lambda kind, err, tb: _told(kind, err, tb, before)
    sys.addaudithook(_hook)


def database(path):
    """(what to give sqlite3.connect, whether it's a uri) for PATH: as usual, or to read only behind the door. One that nobody has open and
    whose journal is empty is opened as a file that can't change, since SQLite would make its own files beside it otherwise."""
    if not on():
        return str(path), False
    import pathlib
    import urllib.parse
    wal = str(path) + "-wal"
    still = not os.path.exists(wal) or os.path.getsize(wal) == 0
    p = urllib.parse.quote(pathlib.Path(path).absolute().as_posix())
    return "file:" + ("" if p.startswith("/") else "/") + p + ("?mode=ro&immutable=1" if still else "?mode=ro"), True
