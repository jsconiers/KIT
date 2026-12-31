"""kit_runs: the scheduled runs going now, from the locks they hold (1.9.3).

  state(run, limit)   ("going" | "ended" | "can't tell", why): the one answer to whether a run is going (1.9.7). It ended when its
                  program is gone, when the program with its number started after the run did, or when its lock is older than the
                  runner's own limit (RUN_LOCK_STALE) and that program isn't plainly the run: a clock put forward makes a run that has
                  just begun look hours old, and a second one started beside it (1.10). Each caller used to look at the number alone, so an old lock whose number had
                  been given out again counted as a run going, and a missed run waited on nothing. The runners ask the same
                  question (`kit_runs.py reused LOCK`, and `held LOCK` of an old one), so what's called ended here is cleared by the next run
  going(kit)      [Run] going, or that can't be told, the one that started first first: .mode, .pid, .since (seconds), .shares,
                  .folder, .state, .why
  whose(run)      "" when the program with the run's number is the run (or something it's known to be), else why not: a number is given
                  out again once its program has ended, so an old lock can name a program that has nothing to do with Kit
  left(kit)       the locks of runs that ended, which a later run clears: .why says how it's known
  limit(kit)      the runner's own age limit for a lock, in seconds
  shares(kit, mode)   what a kind of run writes, by .install/run-shares and shared/morning/run-shares: {"all"} when neither says
  in_the_way(kit, mode)   the run going that one of MODE would wait for, or None

Two runs that share nothing go together since 1.9.3, so there can be more than one. Standard library only; macOS and Windows.
"""
import os
import pathlib
import re
import subprocess
import time


class Run:
    def __init__(self, folder):
        def word(n):
            try:
                return (folder / n).read_text(encoding="utf-8-sig", errors="replace").strip()
            except OSError:
                return ""
        self.folder, self.mode, self.pid = folder, word("mode") or "unknown", word("pid")
        self.shares = set(word("shares").split()) or {"all"}
        self.run = word("run")                           # its KIT_RUN_ID, as undo and the costs know it (1.9.4)
        try:
            self.since = int(word("started") or folder.stat().st_mtime)
        except (ValueError, OSError):
            self.since = int(time.time())


def alive(pid):
    try:
        pid = int(str(pid).strip())
    except ValueError:
        return False
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, errors="replace")
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _program(pid):
    """(when it started, its command) of a program, or (None, None) when the computer won't say."""
    try:
        if os.name == "nt":
            q = f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}'; if ($p) {{ [DateTimeOffset]::new($p.CreationDate).ToUnixTimeSeconds(); $p.CommandLine }}"
            r = subprocess.run(["powershell", "-NoProfile", "-Command", q], capture_output=True, text=True, errors="replace", timeout=30)
            when, _nl, what = r.stdout.strip().partition("\n")
            return int(when), what.strip()
        r = subprocess.run(["ps", "-o", "etime=,command=", "-p", str(int(pid))], capture_output=True, text=True, errors="replace", timeout=30)
        ago, _sp, what = r.stdout.strip().partition(" ")
        days, _d, clock = ago.rpartition("-")
        secs = 0
        for x in clock.split(":"):
            secs = secs * 60 + int(x)
        return time.time() - secs - int(days or 0) * 86400, what.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, None


SLACK = 90                       # a lock says when it was taken to the second, and ps how long ago a program started
STALE = 10800                    # the runner's own limit: a lock older than this is cleared whatever its number says


def whose(run):
    when, what = _program(run.pid)
    if when is None:
        return "the computer won't say what it is"
    if when > run.since + SLACK:
        return "it started after the run did, so it's another program with the same number"
    if not re.search(r"\brun\.(?:sh|ps1)\b", what):
        return "it isn't one of Kit's runs"
    return ""


def _same(run, when, what):
    """Whether the program with the run's number is plainly the run itself: one of Kit's runners, begun before the lock was taken."""
    return when is not None and when <= run.since + SLACK and bool(re.search(r"\brun\.(?:sh|ps1)\b", what))


def held(folder):
    """True when the run that took a lock is plainly still going, however old the clock makes the lock (1.10): the runner asks it of one past
    its limit. With any doubt it's False, and the old lock is cleared as it always was."""
    run = Run(pathlib.Path(folder))
    return bool(run.pid) and alive(run.pid) and _same(run, *_program(run.pid))


def _locks(kit):
    logs = pathlib.Path(kit) / ".install/logs"
    return sorted((Run(p) for p in logs.glob(".run.lock*") if p.is_dir()), key=lambda r: r.since)


def limit(kit=None):
    try:
        import kit_runconfig
        return kit_runconfig.number("RUN_LOCK_STALE", STALE, kit, low=1, whole=True)
    except ImportError:
        return STALE


def span(seconds):
    """A length of time in words: 3 hours, 1.5 hours, 10 minutes."""
    if seconds >= 3600:
        return f"{seconds / 3600:.1f}".rstrip("0").rstrip(".") + (" hour" if seconds == 3600 else " hours")
    return f"{max(1, round(seconds / 60))} minutes" if seconds >= 90 else f"{int(seconds)} seconds"


def state(run, limit=STALE):
    age = time.time() - run.since
    if not run.pid:
        return ("going", "it hasn't written its number yet") if age <= 120 else ("ended", "it never wrote its number")
    if not alive(run.pid):
        return "ended", "its program is gone"
    when, what = _program(run.pid)
    if age > limit and not _same(run, when, what):
        return "ended", f"its lock is older than the runner's limit of {span(limit)}, so its number is another program's now"
    if when is None:
        return "can't tell", "the computer won't say what the program with its number is"
    if when > run.since + SLACK:
        return "ended", "the program with its number started after the run did, so it's another program"
    if not re.search(r"\brun\.(?:sh|ps1)\b", what):          # the runner keeps such a lock until it's old, so it's said and nothing starts on top of it
        return "can't tell", "the program with its number doesn't look like one of Kit's runs"
    return "going", ""


def _told(kit):
    most, out = limit(kit), []
    for r in _locks(kit):
        r.state, r.why = state(r, most)
        out.append(r)
    return out


def going(kit):
    return [r for r in _told(kit) if r.state != "ended"]             # one that can't be told is taken to be going: nothing starts on top of it


def left(kit):
    return [r for r in _told(kit) if r.state == "ended"]


def reused(folder):
    """True when the program with a lock's number plainly started after the run that took the lock: the runner's question, and it asks
    nothing else of it, so a lock it can't be sure of stays."""
    run = Run(pathlib.Path(folder))
    if not run.pid or not alive(run.pid):
        return False
    when, _what = _program(run.pid)
    return when is not None and when > run.since + SLACK


def shares(kit, mode):
    for f in (".install/run-shares", ".install/shared/morning/run-shares"):
        try:
            text = (pathlib.Path(kit) / f).read_text(encoding="utf-8")
        except OSError:
            continue
        for ln in text.splitlines():
            name, colon, what = ln.partition(":")
            if colon and name.strip() == mode and not ln.startswith("#"):
                return set(what.split()) or {"all"}
    return {"all"}


def in_the_way(kit, mode):
    mine = shares(kit, mode)
    return next((r for r in going(kit) if r.mode == mode or "all" in mine | r.shares or mine & r.shares), None)


if __name__ == "__main__":
    import sys
    ask = {"reused": reused, "held": held}.get(sys.argv[1]) if len(sys.argv) == 3 else None
    sys.exit(0 if ask and ask(sys.argv[2]) else 1)
