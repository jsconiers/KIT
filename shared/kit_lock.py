"""kit_lock: one lock for everything that takes one, with a limit and a word on the screen (1.9.7).

Eight files each locked a file their own way. On a Mac one of them, the to-do list's, waited as long as it took with nothing on the
screen; on Windows the same function gave up after a minute and said why. This is the lock they share:

  take(f, wait=60, what="", say=2.0)      lock the open file F. True once it's ours, False when WAIT seconds run out (None: as long as
                                          it takes). After SAY seconds one line goes to the screen saying what's waited for and, when
                                          the lock says, which program has it. Another holder is waited out; any other failure is raised
  let_go(f)                               unlock it
  held(path, wait=60, what="")            `with held(PATH, what="the library's index"):` opens PATH (made if need be), takes it, and lets
                                          it go at the end. Busy when the wait runs out
  Job(path, said, error)                  `with kit_lock.Job(PATH, "another index run is going", Fail):` one job of a kind at a time. It
                                          doesn't wait: a second one is told at once, with which program has it, by raising ERROR(SAID)
  busy(path)                              True while another program holds PATH's lock; nothing is taken
  note(f)                                 write this program's name and number into a lock it holds, for the next one's message
  run(main)                               a command's last line: its exit status, with a lock that stayed busy said in one line
  who(f)                                  what a lock's holder wrote there, or ""

The same on macOS and Windows: a whole-file lock the system drops when its program ends, so one can't be left behind. A lock held
longer than a moment is worth a line from its holder (note). Standard library only.
"""
import contextlib
import errno
import os
import sys
import time

BUSY = (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, getattr(errno, "EDEADLK", 35), getattr(errno, "EDEADLOCK", 36))
WAIT = 60.0


class Busy(OSError):
    """The wait for a lock ran out."""


def limit(default=WAIT):
    """Seconds to wait, KIT_LOCK_WAIT when it's set (a test, or a slow disk)."""
    try:
        return max(0.0, float(os.environ.get("KIT_LOCK_WAIT", "") or default))
    except ValueError:
        return default


def _try(f):
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def who(f):
    try:
        pos = f.tell()
        f.seek(0)
        text = f.read(200)
        f.seek(pos)
        return " ".join(str(text).split())[:80] if isinstance(text, str) else ""
    except (OSError, ValueError):
        return ""


def note(f):
    """Best effort: a lock that can't be written to still locks."""
    try:
        f.seek(0)
        f.truncate()
        f.write(f"{os.path.basename(sys.argv[0] or 'a Kit program')} (program {os.getpid()})\n")
        f.flush()
    except (OSError, ValueError):
        pass


def take(f, wait=WAIT, what="", say=2.0):
    began, said, pause = time.monotonic(), False, 0.02
    while True:
        try:
            _try(f)
            return True
        except OSError as e:
            if e.errno not in BUSY:
                raise
        waited = time.monotonic() - began
        if wait is not None and waited >= wait:
            return False
        if not said and say is not None and waited >= say:
            said, by = True, who(f)
            print(f"Waiting for {what or 'another Kit program'}" + (f": {by} has it" if by else ": another Kit program has it")
                  + ("" if wait is None else f". It gives up in {max(1, round(wait - waited))} seconds") + ".", file=sys.stderr, flush=True)
        time.sleep(pause)
        pause = min(pause * 2, 0.25)


def let_go(f):
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextlib.contextmanager
def held(path, wait=WAIT, what=""):
    os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
    with open(str(path), "a+", encoding="utf-8") as f:
        if not take(f, wait, what):
            raise Busy(f"{what or path} has been in use by {who(f) or 'another Kit program'} for {wait:g} seconds; nothing was changed. Try again in a moment")
        note(f)
        try:
            yield f
        finally:
            let_go(f)


class Job:
    def __init__(self, path, said, error=Busy):
        self.path, self.said, self.error, self.f = str(path), said, error, None

    def __enter__(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.f = open(self.path, "a+", encoding="utf-8")
        if not take(self.f, 0, say=None):
            by = who(self.f)
            self.f.close()
            self.f = None
            raise self.error(self.said + (f" ({by})" if by else ""))
        note(self.f)
        return self

    def __exit__(self, *exc):
        if self.f is not None:
            let_go(self.f)
            self.f.close()
        return False


def busy(path):
    try:
        with open(str(path), "a+", encoding="utf-8") as f:
            if not take(f, 0, say=None):
                return True
            let_go(f)
    except OSError:
        return False
    return False


def run(main, argv=None):
    """A command's last line, `sys.exit(kit_lock.run(main))`: main's exit status, and a lock that stayed busy said in one line."""
    try:
        return main(sys.argv[1:] if argv is None else argv)
    except Busy as e:
        print(f"{os.path.basename(sys.argv[0])}: {e}.", file=sys.stderr)
        return 1
