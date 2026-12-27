"""kit_call: one way to call another program and read its answer (1.9.7).

About 170 files call other programs, each with its own idea of a time limit, a program that isn't there, and an answer that can't be
read. This is the small caller they're to share; the calendar's reader is the first to use it. Whatever goes wrong comes back as one
plain Failed, with the program's last words, so a command can say it and stop instead of showing a traceback.

  out(cmd, limit=60, what="", env=None, given=None)        its output as text. Failed when it isn't there, can't be started, takes
                                                           longer than LIMIT seconds, or ends with an error
  ran(cmd, limit=60, what="", env=None, given=None,        what it did, whatever its exit code (1.9.8): .code, .out, .err, and .took
      tree=False, cwd=None)                                seconds. For a command whose exit code is part of its answer (a brief
                                                           section ends with 1 when it found something). Failed only when it isn't
                                                           there, can't be started, or takes longer than LIMIT
  answer(cmd, limit=60, what="", kind=None, env=None)      its output read as JSON. Failed too when it's empty, cut short, not JSON,
                                                           or not the KIND asked for (list or dict)

WHAT names the thing for the message ("the calendar"). GIVEN is text for it to read. TREE (1.9.9) is for a program that starts
others: it runs in a group of its own, and at the limit everything it started is stopped with it, so one of those can't hold the
answer open past the limit (the connector check starts claude that way). A Failed says which kind it is in .why, for a caller with
words of its own: "slow" (the limit), "missing" (it isn't there), "start" (it couldn't be started), "error" (it ended with one),
"empty", "unreadable" or "kind" (its answer). Standard library only; the same on macOS and Windows.
"""
import json
import os
import signal
import subprocess
import time


class Failed(Exception):
    why = ""

    def __init__(self, text="", why=""):
        super().__init__(text)
        self.why = why


def _last(text, most=200):
    return " ".join((text or "").split())[-most:]


class Ran:
    """What a program did: its exit code, what it printed and what it said on the side, and how long it took."""
    __slots__ = ("code", "out", "err", "took")

    def __init__(self, code, out, err, took):
        self.code, self.out, self.err, self.took = code, out, err, took


def _with_all_it_starts(words, limit, env, given, cwd):
    """(code, out, err) of WORDS run in a group of its own. At the limit the whole group is stopped, then TimeoutExpired is raised."""
    own = {"start_new_session": True} if os.name != "nt" else {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    p = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.PIPE if given is not None else subprocess.DEVNULL,
                         text=True, encoding="utf-8", errors="replace", env=env, cwd=cwd, **own)
    try:
        got, err = p.communicate(given, timeout=limit)
        return p.returncode, got, err
    except BaseException:                                 # the limit, or you stopped it: nothing it started is left running
        try:
            if os.name != "nt":
                os.killpg(p.pid, signal.SIGKILL)
            else:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        except OSError:
            p.kill()
        try:
            p.communicate(timeout=5)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise


def ran(cmd, limit=60, what="", env=None, given=None, tree=False, cwd=None):
    what = what or str(cmd[0]).replace("\\", "/").rsplit("/", 1)[-1]
    began = time.monotonic()
    words = [str(x) for x in cmd]
    try:
        if tree:
            code, got, err = _with_all_it_starts(words, limit, env, given, cwd)
        else:
            r = subprocess.run(words, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit, env=env, cwd=cwd,
                               input=given, stdin=None if given is not None else subprocess.DEVNULL)
            code, got, err = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        raise Failed(f"{what} didn't answer in {limit:g} seconds, so it was stopped", "slow") from None
    except FileNotFoundError:
        raise Failed(f"{what} couldn't be asked: {cmd[0]} isn't there", "missing") from None
    except OSError as e:
        raise Failed(f"{what} couldn't be asked: {e.strerror or type(e).__name__}", "start") from None
    return Ran(code, got, err, time.monotonic() - began)


def out(cmd, limit=60, what="", env=None, given=None):
    what = what or str(cmd[0]).replace("\\", "/").rsplit("/", 1)[-1]
    r = ran(cmd, limit, what, env, given)
    if r.code != 0:
        raise Failed(f"{what} couldn't be read: {_last(r.err or r.out) or f'it ended with status {r.code} and said nothing'}", "error")
    return r.out


def answer(cmd, limit=60, what="", kind=None, env=None):
    what = what or str(cmd[0]).replace("\\", "/").rsplit("/", 1)[-1]
    text = out(cmd, limit, what, env)
    if not text.strip():
        raise Failed(f"{what} answered with nothing", "empty")
    try:
        got = json.loads(text)
    except ValueError:
        raise Failed(f"{what} gave an answer that can't be read ({_last(text, 80)!r})", "unreadable") from None
    if kind is not None and not isinstance(got, kind):
        raise Failed(f"{what} gave an answer of the wrong kind ({type(got).__name__}, not {kind.__name__})", "kind")
    return got
