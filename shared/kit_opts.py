"""kit_opts: one way with help and with a mistyped option, for every command (1.9.3).

  ready()      called as a command starts. `NAME help` is `NAME --help`. An option the command doesn't have stops it before it does
               anything, with exit status 2 and the nearest one it does have; ten commands used to pass over one and go ahead, so
               `kit-pause --jsut-checking` paused Kit. --help or -h anywhere is only ever a question: the help, and nothing done. A
               command that reads its options with argparse already does this
  known(path)  the options a command's code names, its own shared modules' too

ready() also starts kit_stuck's watch (1.9.7): a command that passes its usual time has what it's waiting on saved, and says so.
And (1.9.8) it sees that a command whose reader has gone (`kit-x | head -1`) ends quietly, where each one printed a traceback.
On Windows it asks the pipe itself (1.9.9), where it used to say one line because it couldn't tell which pipe had closed.
And any other error is said once, by whatever said errors before (1.9.9): 1.9.8 put an error of its own in front of every one.
And a request that can't be done as it was typed gets one line (1.9.13): a file that isn't there or can't be read, a word where a number
or a date goes, a program this computer doesn't have. Each command still says its own; this is for what one didn't think of, where a
traceback came out. Only for what was typed: an error over anything else is a fault of Kit's, and is said in full as before.
A reader that stops reading doesn't stop the command (1.10): what's left of the answer goes nowhere, and what the command was doing is
finished, where one that saved after a long answer used to end with nothing saved, or half of it. One that never ends by itself (a
follower) asks reader_left(). Ctrl-C ends with one line, in place of a traceback.

Exit status, everywhere: 0 done (or nothing to say), 1 it found something wrong or couldn't do it, 2 it wasn't asked right,
5 you were asked and said no (kit_args.NO; 1.10), 130 you stopped it.
Standard library only.
"""
import difflib
import errno
import io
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


def _reader_left(fd=None):
    """Whether nobody is reading what this program prints any more (`kit-x | head -1`): True, False, or None when it can't be told."""
    try:
        fd = sys.stdout.fileno() if fd is None else fd
    except (AttributeError, ValueError, OSError):
        return False
    try:
        import select
        poll = select.poll()
        poll.register(fd, select.POLLOUT)
        return any(ev & (select.POLLERR | select.POLLHUP | select.POLLNVAL) for _fd, ev in poll.poll(0))
    except (AttributeError, ImportError, OSError, ValueError):
        pass                                              # no poll on this system (Windows)
    if os.name == "nt":
        return _reader_left_windows(fd)
    try:
        return None if stat.S_ISFIFO(os.fstat(fd).st_mode) else False
    except OSError:
        return None


def _reader_left_windows(fd):
    """Windows has no poll, so the pipe is asked (1.9.9): a write of nothing. A pipe whose reader has gone refuses even that (232, the
    pipe is being closed, or 109, the pipe has been ended), and one that's still read takes it. What isn't a pipe has no reader to
    lose. Anything else, and it can't be told: None, and the caller says its one line."""
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetFileType.argtypes, k.GetFileType.restype = [wintypes.HANDLE], wintypes.DWORD
        k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.WriteFile.restype = wintypes.BOOL
        h = msvcrt.get_osfhandle(fd)
        if k.GetFileType(h) != 3:                         # FILE_TYPE_PIPE
            return False
        n, nothing = wintypes.DWORD(0), ctypes.create_string_buffer(1)
        ctypes.set_last_error(0)
        if k.WriteFile(h, nothing, 0, ctypes.byref(n), None):
            return False
        return True if ctypes.get_last_error() in (109, 232) else None
    except Exception:  # noqa: BLE001 - quiet: not being able to ask is the same as not being able to tell
        return None


class _Answer(io.FileIO):
    """What a command prints, or says went wrong, on its way down a pipe. Once the reader has gone the rest goes nowhere (1.10)."""
    gone = False

    def write(self, b):
        if not self.gone:
            try:
                return super().write(b)
            except OSError as e:
                if e.errno not in (errno.EPIPE, errno.EINVAL) or _reader_left(self.fileno()) is False:
                    raise
            self.gone = True
            try:                                          # a program started from here on has somewhere to print to as well
                null = os.open(os.devnull, os.O_WRONLY)
                os.dup2(null, self.fileno())
                os.close(null)
            except OSError:
                pass
        return len(b)


def reader_left():
    """Whether whoever was reading this command's answer has stopped, for one that would go on by itself for ever (1.10)."""
    raw = getattr(getattr(sys.stdout, "buffer", None), "raw", getattr(sys.stdout, "buffer", None))
    return bool(getattr(raw, "gone", False))


def _outlast_the_reader():
    for name in ("stdout", "stderr"):
        was = getattr(sys, name)
        try:
            if type(was) is not io.TextIOWrapper or was is not getattr(sys, f"__{name}__") or not (
                    os.name == "nt" and not was.isatty() or stat.S_ISFIFO(os.fstat(was.fileno()).st_mode) or stat.S_ISSOCK(os.fstat(was.fileno()).st_mode)):
                continue                                  # a screen or a file has no reader to lose
            was.flush()
            raw = _Answer(was.fileno(), "wb", closefd=False)
            setattr(sys, name, io.TextIOWrapper(raw if isinstance(was.buffer, io.RawIOBase) else io.BufferedWriter(raw), encoding=was.encoding, errors=was.errors,
                                                line_buffering=was.line_buffering, write_through=was.write_through))
        except (AttributeError, OSError, ValueError):
            continue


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


def _typed(argv):
    """What was typed after the command's name, an option's value (--file=X) by itself too."""
    words = [str(x) for x in argv[1:]]
    return words + [x.split("=", 1)[1] for x in words if x.startswith("--") and "=" in x]


def _same_path(a, b):
    return os.path.abspath(os.path.expanduser(a)) == os.path.abspath(os.path.expanduser(b))


def _along(word, name):
    """Whether NAME is a folder on the way to the path WORD, or would be under it. Only for a word that is a path, and not for a folder
    that's there: what goes wrong inside one is Kit's to say in full."""
    if not re.search(r"[\\/]", word) or os.path.isdir(os.path.expanduser(word)):
        return False
    a, b = os.path.abspath(os.path.expanduser(word)), os.path.abspath(os.path.expanduser(name))
    try:
        return os.path.commonpath([a, b]) in (a, b)
    except ValueError:                                    # two drives
        return False


def _bad_date(word):
    import datetime
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", word):
        return False
    try:
        datetime.date(*map(int, word.split("-")))
    except ValueError:
        return True
    return False


def asked_wrong(err, argv):
    """One plain line for an error that comes from what was typed, or "" when it doesn't, or that can't be told (1.9.13)."""
    words = [w for w in _typed(argv) if w]
    if isinstance(err, OSError):
        name = err.filename
        if isinstance(name, bytes):
            name = os.fsdecode(name)
        if not isinstance(name, str) or not name:
            return ""
        w = next((w for w in words if _same_path(w, name) or _along(w, name)), None)
        if w is not None:
            return f"can't use {w}: {(err.strerror or type(err).__name__).lower()}"
        if isinstance(err, FileNotFoundError) and not re.search(r"[\\/]", name) and _starting(err):
            import shutil
            if not shutil.which(name):
                return f"this needs {name}, and this computer doesn't have it, or not where Kit looks"
        return ""
    if isinstance(err, UnicodeDecodeError):
        for w in words:
            try:
                with open(os.path.expanduser(w), "rb") as f:
                    if err.object and f.read(256) == bytes(err.object[:256]):
                        return f"can't read {w}: it isn't a text file"
            except (OSError, ValueError):
                continue
        return ""
    if type(err).__name__ == "Unreadable" and type(err).__module__ == "kit_doctext":      # it says its own, and only of a document it was given
        return str(err) if any(_same_path(w, getattr(err, "path", "")) for w in words) else ""
    if type(err) is ValueError:
        said = str(err)
        m = re.match(r"(invalid literal for int\(\) with base \d+: |could not convert string to float: |Invalid isoformat string: |time data )(['\"])(.*?)\2(?= does not match|$)", said)
        if m and m.group(3).strip() and any(m.group(3) in w for w in words):
            return f"{m.group(3)} isn't a " + ("number" if m.group(1)[:3] in ("inv", "cou") else "date Kit can read (write it 2026-12-30)")
        if re.match(r"not a date: ", said) and any(repr(w)[1:-1] in said for w in words):
            return said
        if re.match(r"(month|day|year) .*(must be in|is out of range|out of range)", said):
            w = next((w for w in words if _bad_date(w)), None)
            if w:
                return f"{w} isn't a day on the calendar"
    return ""


def _starting(err):
    """Whether the error came from starting a program."""
    tb = err.__traceback__
    while tb is not None:
        if os.path.basename(tb.tb_frame.f_code.co_filename) == "subprocess.py":
            return True
        tb = tb.tb_next
    return False


def ready(argv=None):
    a = sys.argv if argv is None else argv
    before = sys.excepthook
    if getattr(before, "kit_quiet_pipe", False) is False:   # once, in front of whatever says an error now (Python's own way, or a listener's)
        def hook(kind, err, tb, _before=before):          # held here, by value (1.9.9: 1.9.8 held it under a name this function uses again
            try:
                line = asked_wrong(err, a)
            except Exception:  # noqa: BLE001 - quiet: what went wrong first is what's said
                line = ""
            if issubclass(kind, KeyboardInterrupt):       # you stopped it: Python still ends as a stopped program does (1.10)
                line = "stopped"
            if line:
                print(f"{os.path.basename(a[0] or 'kit')}: {line}", file=sys.stderr)
                return
            quiet_pipe(kind, err, tb, _before)            # below for a list, so an error of a command's own was said twice over, the first
        hook.kit_quiet_pipe = True                        # time as "'list' object is not callable", and a listener was never told of it)
        sys.excepthook = hook
        _outlast_the_reader()
    try:                                      # what it was doing if it passes its usual time (kit_stuck; 1.9.7). It never stops a command
        import kit_stuck
        kit_stuck.watch(os.path.basename(a[0]))
    except Exception:  # noqa: BLE001 - quiet: a command starts whether or not the watch can
        pass
    try:                                      # on a screen of your own, the code and the way out under what a command refused (kit_refusals; 1.10)
        if sys.stderr.isatty() or os.environ.get("KIT_CODES", "").strip().lower() == "on":
            import kit_refusals
            kit_refusals.watch(os.path.basename(a[0]))
    except (ImportError, AttributeError, ValueError):
        pass
    try:                                      # KIT_READ_ONLY=1: this command changes nothing (kit_door; 1.9.12)
        import kit_door
    except ImportError:
        if os.environ.get("KIT_READ_ONLY"):   # half a Kit, and asked to change nothing: it doesn't start
            sys.exit("Kit is read-only here (KIT_READ_ONLY), and the part that holds it to that is missing, so nothing was run")
    else:
        kit_door.shut()
    try:                                      # on a screen its help is too wide for, the help is laid out to fit (kit_width; 1.10.2)
        main = sys.modules.get("__main__")
        if sys.stdout.isatty() and getattr(main, "__doc__", None):
            import kit_width
            main.__doc__ = kit_width.usage(main.__doc__)
    except (ImportError, AttributeError, ValueError, OSError):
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
