"""kit_runs: the scheduled runs going now, from the locks they hold (1.9.3).

  going(kit)      [Run] whose program is alive, the one that started first first: .mode, .pid, .since (seconds), .shares, .folder
  whose(run)      "" when the program with the run's number is the run (or something it's known to be), else why not: a number is given
                  out again once its program has ended, so an old lock can name a program that has nothing to do with Kit
  left(kit)       the locks of runs whose program is gone, which the next run clears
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


def whose(run):
    when, what = _program(run.pid)
    if when is None:
        return "the computer won't say what it is"
    if when > run.since + SLACK:
        return "it started after the run did, so it's another program with the same number"
    if not re.search(r"\brun\.(?:sh|ps1)\b", what):
        return "it isn't one of Kit's runs"
    return ""


def _locks(kit):
    logs = pathlib.Path(kit) / ".install/logs"
    return sorted((Run(p) for p in logs.glob(".run.lock*") if p.is_dir()), key=lambda r: r.since)


def _on(r):
    return alive(r.pid) if r.pid else time.time() - r.since <= 120         # one that hasn't written its number yet


def going(kit):
    return [r for r in _locks(kit) if _on(r)]


def left(kit):
    return [r for r in _locks(kit) if not _on(r)]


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
