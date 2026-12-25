"""kit_runs: the scheduled runs going now, from the locks they hold (1.9.3).

  going(kit)      [Run] whose program is alive, the one that started first first: .mode, .pid, .since (seconds), .shares, .folder
  left(kit)       the locks of runs whose program is gone, which the next run clears
  shares(kit, mode)   what a kind of run writes, by .install/run-shares and shared/morning/run-shares: {"all"} when neither says
  in_the_way(kit, mode)   the run going that one of MODE would wait for, or None

Two runs that share nothing go together since 1.9.3, so there can be more than one. Standard library only; macOS and Windows.
"""
import os
import pathlib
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
