"""kit_opts: one way with help and with a mistyped option, for every command (1.9.3).

  ready()      called as a command starts. `NAME help` is `NAME --help`. An option the command doesn't have stops it before it does
               anything, with exit status 2 and the nearest one it does have; ten commands used to pass over one and go ahead, so
               `kit-pause --jsut-checking` paused Kit. --help or -h anywhere is only ever a question: the help, and nothing done. A
               command that reads its options with argparse already does this
  known(path)  the options a command's code names, its own shared modules' too

ready() also starts kit_stuck's watch (1.9.7): a command that passes its usual time has what it's waiting on saved, and says so.
And (1.9.8) it sees that a command whose reader has gone (`kit-x | head -1`) ends quietly, where each one printed a traceback.

Exit status, everywhere: 0 done (or nothing to say), 1 it found something wrong or couldn't do it, 2 it wasn't asked right.
Standard library only.
"""
import difflib
import errno
import os
import re
import stat
import sys

OPTION = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def known(path):
    shared, todo, seen, out = os.path.dirname(os.path.dirname(os.path.realpath(path))), [os.path.realpath(path)], set(), set()
    here = os.path.dirname(os.path.realpath(__file__))
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        text = _read(p)
        out |= set(OPTION.findall(text))
        for n in re.findall(r"\b(?:import|from)\s+(_?[a-z][a-z0-9_]*)", text):
            for d in (os.path.dirname(p), shared, here):
                q = os.path.join(d, n + ".py")
                if os.path.isfile(q) and n not in ("kit_opts", "kit_undo"):
                    todo.append(q)
    return out


def _reader_left():
    """Whether nobody is reading what this program prints any more (`kit-x | head -1`): True, False, or None when it can't be told."""
    try:
        fd = sys.stdout.fileno()
    except (AttributeError, ValueError, OSError):
        return False
    try:
        import select
        poll = select.poll()
        poll.register(fd, select.POLLOUT)
        return any(ev & (select.POLLERR | select.POLLHUP | select.POLLNVAL) for _fd, ev in poll.poll(0))
    except (AttributeError, ImportError, OSError, ValueError):
        pass                                              # no poll on this system (Windows)
    try:
        return None if stat.S_ISFIFO(os.fstat(fd).st_mode) else False
    except OSError:
        return None


def quiet_pipe(kind, err, tb, _said=sys.__excepthook__):
    """A program whose reader has all it wanted ends without a traceback, as `ls | head -1` does (1.9.8: every command printed one).
    Any other error, a pipe to some other program included, is said as before."""
    left = False
    if issubclass(kind, OSError) and (issubclass(kind, BrokenPipeError) or getattr(err, "errno", None) in (errno.EPIPE, errno.EINVAL)):
        left = _reader_left()
    if left is False:
        _said(kind, err, tb)
        return
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())      # so what's still waiting to be printed has somewhere to go as Python ends
    except (OSError, ValueError, AttributeError):
        pass
    if left is None:                                      # it can't be told which pipe closed, so one line in place of a traceback
        print(f"{os.path.basename(sys.argv[0] or 'kit')}: stopped, since what it was printing to stopped reading ({type(err).__name__})", file=sys.stderr)


def ready(argv=None):
    a = sys.argv if argv is None else argv
    said = sys.excepthook
    if getattr(said, "kit_quiet_pipe", False) is False:   # once, in front of whatever says an error now (Python's own way, or a listener's)
        def hook(kind, err, tb):
            quiet_pipe(kind, err, tb, said)
        hook.kit_quiet_pipe = True
        sys.excepthook = hook
    try:                                      # what it was doing if it passes its usual time (kit_stuck; 1.9.7). It never stops a command
        import kit_stuck
        kit_stuck.watch(os.path.basename(a[0]))
    except Exception:  # noqa: BLE001 - quiet: a command starts whether or not the watch can
        pass
    if len(a) == 2 and a[1] == "help":
        a[1] = "--help"
        return
    rest = a[1:a.index("--")] if "--" in a else a[1:]
    said = [x.split("=")[0] for x in rest if re.match(r"--[^\s=-]", x) and not re.search(r"\s", x.split("=")[0])]
    asked = "--help" in rest or "-h" in rest
    if not said and not asked:
        return
    if re.search(r"^\s*(?:import|from) argparse\b", _read(a[0]), re.M):
        return
    if asked:
        a[1:] = ["--help"]
        return
    have = known(a[0]) | {"--help"}
    for x in said:
        if x not in have:
            name = os.path.basename(a[0])
            near = difflib.get_close_matches(x, sorted(have), 1, .7)
            print(f"{name}: no option {x}" + (f". Did you mean {near[0]}?" if near else "") + f" ({name} --help)", file=sys.stderr)
            sys.exit(2)
