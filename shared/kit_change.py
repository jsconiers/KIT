"""kit_change: a change asked of another program that doesn't answer in time: was it made? (1.10.1)

A calendar or a mail app that's slow may have done what it was asked and not said so. Read as a refusal, it's asked again, and the
event is there twice. So a change goes through here. When no answer comes, what was asked for is looked for, and the answer is one of:

  made       it said so, or it was found afterwards
  refused    it said no, or never started: nothing was changed, and asking again is safe
  unsure     no answer, and it can't be found or can't be looked for. It may still turn up, so it's never asked again on its own

  change(run, there=None, limit=90, what="the calendar", wait=3)
        RUN() gives (code, out, err), with SLOW as the code when the limit passed. THERE() says whether it's there now: True, False,
        or None when it can't tell. Returns a Change: .state, .said (in words, for you), .out, and it's true when made
  ask(cmd, limit=90, env=None)                 a RUN for a command: its (code, out, err)
  event(cmd, title, day, start, cal="")        a THERE for one calendar event, counted once before the change, so one of the same name and
                                               time that was there already isn't taken for the new one. None when the calendar can't be read

Nothing here asks twice. Standard library only.
"""
import json
import subprocess
import time

SLOW = 124


class Change:
    __slots__ = ("state", "said", "out")

    def __init__(self, state, said="", out=""):
        self.state, self.said, self.out = state, said, out

    def __bool__(self):
        return self.state == "made"


def change(run, there=None, limit=90, what="the calendar", wait=3):
    code, out, err = run()
    if code == 0:
        return Change("made", "", out)
    if code != SLOW:
        return Change("refused", " ".join((err or out or f"it ended with status {code} and said nothing").split())[:160], out)
    slow = f"{what} didn't answer in {limit:g} seconds"
    seen = None
    for pause in (0, wait):                       # it can land a moment after the limit
        time.sleep(pause)
        seen = there() if there else None
        if seen or seen is None:
            break
    if seen:
        return Change("made", f"{slow}, but it was done: Kit looked", out)
    return Change("unsure", slow + (", and it isn't there yet. It may still turn up, so look" if seen is False else ", so it may or may not have been done. Look") + " before you ask again", out)


def ask(cmd, limit=90, env=None):
    """(code, out, err) of a command, with SLOW when it took longer than LIMIT."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit, env=env, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return SLOW, "", f"no answer within {limit:g} seconds"
    except OSError as e:
        return 1, "", f"{cmd[0]} couldn't be started: {e.strerror or type(e).__name__}"


def _count(cmd, title, day, start, cal):
    try:
        r = subprocess.run([*cmd, "events", "--from", day, "--to", day], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL)
        rows = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(rows, list):
        return None
    same = lambda e: " ".join(str(e.get("title") or "").split()) == " ".join(title.split())      # noqa: E731
    at = lambda e: not start or str(e.get("start") or "").replace("T", " ")[:16] == f"{day} {start}"      # noqa: E731
    on = lambda e: not cal or not e.get("calendar") or str(e["calendar"]).split("|")[0].lower() == cal.split("|")[0].lower()      # noqa: E731
    return sum(1 for e in rows if isinstance(e, dict) and same(e) and at(e) and on(e))


def event(cmd, title, day, start, cal=""):
    before = _count(cmd, title, day, start, cal)

    def there():
        now = _count(cmd, title, day, start, cal)
        return None if before is None or now is None else now > before
    there.before = before
    return there
