"""kit_call: one way to call another program and read its answer (1.9.7).

About 170 files call other programs, each with its own idea of a time limit, a program that isn't there, and an answer that can't be
read. This is the small caller they're to share; the calendar's reader is the first to use it. Whatever goes wrong comes back as one
plain Failed, with the program's last words, so a command can say it and stop instead of showing a traceback.

  out(cmd, limit=60, what="", env=None, given=None)        its output as text. Failed when it isn't there, can't be started, takes
                                                           longer than LIMIT seconds, or ends with an error
  answer(cmd, limit=60, what="", kind=None, env=None)      its output read as JSON. Failed too when it's empty, cut short, not JSON,
                                                           or not the KIND asked for (list or dict)

WHAT names the thing for the message ("the calendar"). Standard library only; the same on macOS and Windows.
"""
import json
import subprocess


class Failed(Exception):
    pass


def _last(text, most=200):
    return " ".join((text or "").split())[-most:]


def out(cmd, limit=60, what="", env=None, given=None):
    what = what or str(cmd[0]).replace("\\", "/").rsplit("/", 1)[-1]
    try:
        r = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit, env=env,
                           input=given, stdin=None if given is not None else subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Failed(f"{what} didn't answer in {limit:g} seconds, so it was stopped") from None
    except FileNotFoundError:
        raise Failed(f"{what} couldn't be asked: {cmd[0]} isn't there") from None
    except OSError as e:
        raise Failed(f"{what} couldn't be asked: {e.strerror or type(e).__name__}") from None
    if r.returncode != 0:
        raise Failed(f"{what} couldn't be read: {_last(r.stderr or r.stdout) or f'it ended with status {r.returncode} and said nothing'}")
    return r.stdout


def answer(cmd, limit=60, what="", kind=None, env=None):
    what = what or str(cmd[0]).replace("\\", "/").rsplit("/", 1)[-1]
    text = out(cmd, limit, what, env)
    if not text.strip():
        raise Failed(f"{what} answered with nothing")
    try:
        got = json.loads(text)
    except ValueError:
        raise Failed(f"{what} gave an answer that can't be read ({_last(text, 80)!r})") from None
    if kind is not None and not isinstance(got, kind):
        raise Failed(f"{what} gave an answer of the wrong kind ({type(got).__name__}, not {kind.__name__})")
    return got
