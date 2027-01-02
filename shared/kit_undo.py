"""kit_undo: what a Kit command changed can be put back (1.9.0). Every Python command of Kit's calls watch() as it starts.

  watch()                 from now until this program ends, keep a copy of each file in Kit's folder (and Claude Code's
                          settings.json) as it was, just before the first time it's written over, renamed over, moved, or
                          deleted. A run that changes nothing leaves nothing behind
  none(why)               this run keeps no copies: for a command whose job is to forget something (an address, an old note)
  forget(*paths)          drop every copy already kept of the files under those paths too, and keep none this run; HOLDING: only the copies
                          with one of those words in them; NAMES: the files' names go from the list as well
  forget_orphans(words)   the same for a run that was stopped before it listed its copies (1.9.7): the ones holding one of those words
  entries(kit)            [{"id", "at", "what", "scheduled", "files": [{"path", "before", "after", "copy"}]}], newest first; a command and
                          the ones it ran are one entry
  sessions(kit, runs=False)       the same, a whole conversation (or scheduled run) to an entry (1.9.3)
  put_back(kit, entry, anyway=False)   ([put back], [left alone, with why]). A file something else changed since, or in between Kit's
                          own changes, is left alone, unless ANYWAY. Every copy is looked at before the first file is touched, and
                          if one can't be written the ones before it go back: all of an entry, or none of it (1.9.3)
  prune(kit)              forget the ones older than UNDO_DAYS (14), or past 400

The copies are in .install/undo/, readable only by you, never in Kit's history, a backup, a brief, a text, or a chat. What Kit keeps
for days only (LOCAL_ONLY: the texts it sent) is never copied, so it's gone when it expires. The name of the
command and its first word are kept with them, never the rest of what you typed. Not covered: files outside Kit's folder, logs,
caches, databases, files over 5 MB, and changes made by the shell scripts or by hand. UNDO="off" keeps nothing.

It uses Python's own audit events, so a command doesn't have to say what it's about to change. Standard library only.
"""
import atexit
import builtins
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import weakref

MAX_FILE, MAX_RUN, KEEP = 5_000_000, 60_000_000, 400
# On Windows a folder made with 0o700 gets its own access list instead of its parent's, which is already yours alone.
OWNER = 0o700 if os.name != "nt" else 0o777
SKIP_TOP = {".git", "node_modules"}
SKIP_INSTALL = {"undo", "logs", "cache", "tmp", "backups", "releases", "snapshots", "PAUSED", "library", "tests", "halfway"}
SKIP_NAME = re.compile(r"(?:\.tmp|\.lock|\.pyc|\.db|\.db-\w+|\.sqlite\d?|\.log|\.pid|\.sock|~)$|\.tmp\.|^\.~|__pycache__")
LOCAL_ONLY = re.compile(r"^\.install/textback/\.?sent-texts")          # kept for days only, on this computer only (1.9.3)
SENT = re.compile(r"^\.install/state/ppmx-sent\.json")                 # what another system has already been told can't be taken back here
SKIP_BRIEF = re.compile(r"^briefs/(?:extra-|audience-|sections-|preview-|steps-|.*\.tmp$)")
_run = None


def _kit():
    return os.path.realpath(os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def folder(kit=None):
    return os.path.join(str(kit or _kit()), ".install", "undo")


def _setting(kit, key, default):
    try:
        import kit_runconfig                  # Kit's one reader of its settings (1.9.7)
    except ImportError:                       # a Kit folder with only part of the shared one: the environment, and what's built in
        return os.environ.get(key) or default
    return kit_runconfig.at(os.path.join(kit, ".install/shared/morning/config"), key, default)


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _session():
    """The scheduled run this is part of ("run:morning-20261224-063000"), or a short mark for the Claude Code session, or ""."""
    if os.environ.get("KIT_RUN_ID"):
        return "run:" + re.sub(r"[^\w-]", "", os.environ["KIT_RUN_ID"])[:60]
    s = os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CLAUDE_SESSION_ID") or os.environ.get("TERM_SESSION_ID") or ""
    return "s:" + hashlib.sha256(s.encode()).hexdigest()[:10] if s else ""


class Run:
    def __init__(self, kit):
        self.kit, self.seen, self.size, self.off = kit, {}, 0, False
        self.busy, self.real = threading.local(), {}
        self.settings = os.path.realpath(os.path.expanduser("~/.claude/settings.json"))
        self.id = f"{dt.datetime.now():%Y%m%d-%H%M%S%f}-{os.getpid()}"
        self.dir = os.path.join(folder(kit), self.id)
        group, _, began = os.environ.get("KIT_UNDO_GROUP", "").partition("@")
        fresh = group and began.isdigit() and 0 <= time.time() - int(began) < 600       # a program that runs for days starts new ones
        self.group = group if fresh else self.id
        if not fresh:
            os.environ["KIT_UNDO_GROUP"] = f"{self.id}@{int(time.time())}"

    def wanted(self, path):
        """PATH's name under Kit's folder ("~settings.json" for Claude Code's), or None when no copy is kept of it."""
        d = os.path.abspath(os.path.dirname(path) or ".")          # where a folder really is, worked out once in a run (1.10.1)
        if d not in self.real:
            self.real[d] = os.path.realpath(d)
        full = os.path.join(self.real[d], os.path.basename(path))
        if full == self.settings or os.path.islink(full) and os.path.realpath(full) == self.settings:
            return "~settings.json"
        if not full.startswith(self.kit + os.sep):
            return None
        rel = full[len(self.kit) + 1:].replace(os.sep, "/")
        parts = rel.split("/")
        if parts[0] in SKIP_TOP or parts[0] == ".install" and (len(parts) < 2 or parts[1] in SKIP_INSTALL) or SKIP_NAME.search(rel) \
                or SKIP_BRIEF.match(rel) or LOCAL_ONLY.match(rel) or SENT.match(rel) or rel.startswith("letters/signature"):      # your signature is never copied
            return None
        return rel

    def keep(self, path):
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if not isinstance(path, (str, os.PathLike)):
            return
        path = os.path.abspath(os.fspath(path))
        rel = self.wanted(path)
        if rel is None or rel in self.seen:
            return rel
        real = os.path.realpath(path)
        row = {"path": rel, "before": None, "copy": None}
        try:
            st = os.stat(real)
            if not os.path.isfile(real):
                return None
            if st.st_size > MAX_FILE or self.size + st.st_size > MAX_RUN:
                row["before"] = "too big to keep"
            else:
                with open(real, "rb") as f:
                    raw = f.read()
                os.makedirs(self.dir, mode=OWNER, exist_ok=True)
                row.update(before=hashlib.sha256(raw).hexdigest(), copy=f"{len(self.seen) + 1:04d}", mode=st.st_mode & 0o777)
                with open(os.open(os.path.join(self.dir, row["copy"]), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                    f.write(raw)
                self.size += st.st_size
        except FileNotFoundError:
            pass                                        # it's new: putting it back means taking it away
        except OSError:
            row["before"] = "couldn't be read"
        self.seen[rel] = row
        return rel

    # What each write of this run's did, [when, the file before it, the file after it], so that a change something else made between
    # them, or before the run ended, isn't taken for this run's (1.9.3). A rename is exact: what's moved into place is what it'll be.
    # After an open, they're looked at as the file is closed, so that what another program writes there a moment later isn't taken for
    # this run's. One this run never saw closed is looked at before the next write, before a program is started, and at the end.
    def _real(self, rel):
        return self.settings if rel == "~settings.json" else os.path.join(self.kit, rel)

    def settle(self, rel):
        """What the last open for writing left. Written over by another program's rename, or not what was there when this run looked
        and only added to since: that was something else."""
        row = self.seen[rel]
        if "open" not in row:
            return
        ino, look, now, step = row.pop("open"), row.pop("look", None), self.digest(rel), row["steps"][-1]
        if "closed" in row:
            step[2] = row.pop("closed")
            return
        try:
            other = ino is not None and os.stat(self._real(rel)).st_ino != ino
        except OSError:
            other = False
        step[2] = look[1] if look and self.start(rel, look[0]) != look[1] else "written over" if other else now

    def digest(self, rel):
        try:
            if os.path.getsize(self._real(rel)) > MAX_FILE:
                return "too big to keep"
        except OSError:
            return None
        return _sha(self._real(rel))

    def step(self, rel, after="", opened=False):
        if rel is None:
            return
        self.settle(rel)
        row, now = self.seen[rel], self.digest(rel)
        steps = row.setdefault("steps", [])
        if steps and steps[-1][2] == now:
            steps[-1][2] = after
        elif len(steps) < 40:
            steps.append([time.time(), now, after])
        if opened:
            try:
                row["open"] = os.stat(self._real(rel)).st_ino
            except OSError:
                row["open"] = None

    def opened(self, f, name):
        """F is open for writing: when it's closed, what's in it then is what this run wrote."""
        if self.off or getattr(self.busy, "on", False):
            return
        self.busy.on = True
        try:
            if isinstance(name, int):                   # by its number, after os.open
                at = os.fstat(name)
                rel = next((k for k, r in self.seen.items() if "open" in r and self.same(k, at)), None)
            else:
                rel = self.wanted(os.path.abspath(os.fsdecode(name)))
            if rel not in self.seen or "open" not in self.seen[rel]:
                return
            shut, me = type(f).close, weakref.ref(f)     # never F itself: a file nobody closes is closed when nothing holds it any more

            def closing():
                f = me()
                if f.closed:
                    return
                shut(f)
                row = self.seen.get(rel, {})
                if "open" in row:
                    was, self.busy.on = getattr(self.busy, "on", False), True
                    try:
                        row["closed"] = self.digest(rel)
                    finally:
                        self.busy.on = was
            f.close = closing
        except Exception:  # noqa: BLE001 - quiet: as in hook(), below
            pass
        finally:
            self.busy.on = False

    def same(self, rel, at):
        try:
            return os.path.samestat(os.stat(self._real(rel)), at)
        except OSError:
            return False

    def look(self):
        """Before another program starts: what the files opened for writing hold now. One still being added to only grows."""
        for rel, row in self.seen.items():
            if "open" in row:
                try:
                    with open(self._real(rel), "rb") as f:
                        raw = f.read(MAX_FILE)
                    row["open"] = os.stat(self._real(rel)).st_ino
                except OSError:
                    continue
                row["look"] = [len(raw), hashlib.sha256(raw).hexdigest()]

    def hook(self, event, args):
        if self.off or event not in ("open", "os.rename", "os.remove", "os.truncate", "subprocess.Popen"):
            return
        if getattr(self.busy, "on", False):
            return
        self.busy.on = True
        try:
            if event == "open":
                flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
                mode = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
                if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND) or re.search(r"[wax+]", mode):
                    self.step(self.keep(args[0]), opened=True)
            elif event == "os.rename":
                self.step(self.keep(args[1]), after=_sha(args[0]))
                self.step(self.keep(args[0]), after=None)
            elif event == "os.remove":
                self.step(self.keep(args[0]), after=None)
            elif event == "os.truncate":
                self.step(self.keep(args[0]), opened=True)
            else:
                self.look()
        except Exception:  # noqa: BLE001 - quiet: keeping a copy must never stop the change itself, and note() would write from inside it
            pass
        finally:
            self.busy.on = False

    def start(self, rel, n):
        try:
            with open(self._real(rel), "rb") as f:
                return hashlib.sha256(f.read(n)).hexdigest()
        except OSError:
            return None

    def finish(self):
        self.busy.on = True
        try:
            rows = []
            for r in [] if self.off else self.seen.values():
                self.settle(r["path"])
                now = self.digest(r["path"])
                steps = r.get("steps") or [[time.time(), r["before"], now]]
                if len(steps) > 1 and steps[-1][2] != now == steps[-1][1]:
                    steps.pop()                                         # the last one didn't happen after all
                elif steps[-1][2] != now == steps[-1][1]:
                    continue
                if steps[-1][2] != r["before"]:
                    rows.append(dict(r, after=steps[-1][2], steps=steps))
            if not rows:
                shutil.rmtree(self.dir, ignore_errors=True)
                return
            os.makedirs(self.dir, mode=OWNER, exist_ok=True)
            top = folder(self.kit)
            if not os.path.exists(os.path.join(top, ".gitignore")):
                os.chmod(top, 0o700)
                with open(os.open(os.path.join(top, ".gitignore"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                    f.write("*\n")
            words = [os.path.basename(sys.argv[0] or "python")] + [a for a in sys.argv[1:2] if re.fullmatch(r"[a-z][a-z-]{0,20}", a)]
            rec = {"id": self.id, "group": self.group, "at": dt.datetime.now().isoformat(timespec="milliseconds"), "what": " ".join(words),
                   "scheduled": scheduled(), "files": rows, "session": _session()}
            tmp = os.path.join(self.dir, "entry.tmp")
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(json.dumps(rec, indent=1) + "\n")
            os.replace(tmp, os.path.join(self.dir, "entry.json"))
            if self.group == self.id:
                prune(self.kit)
        except Exception:  # noqa: BLE001 - quiet: keeping a copy must never stop the change itself, and note() would write from inside it
            pass


def scheduled():
    return bool(os.environ.get("KIT_SCHEDULED")) or ".kit." in os.environ.get("XPC_SERVICE_NAME", "")


def watch():
    global _run
    if _run is not None or not hasattr(sys, "addaudithook"):
        return
    if os.environ.get("KIT_READ_ONLY"):
        import kit_door
        if kit_door.on():                                  # read-only (1.9.12): there's nothing to keep a copy of
            return
    kit = _kit()
    if not os.path.isdir(os.path.join(kit, ".install")) or _setting(kit, "UNDO", "on").lower() == "off":
        return
    _run = Run(kit)
    atexit.register(_run.finish)
    sys.addaudithook(_run.hook)
    _see_closes(_run)


def _see_closes(run):
    real = io.open

    def opening(file, mode="r", *more, **named):
        f = real(file, mode, *more, **named)
        if isinstance(mode, str) and re.search(r"[wax+]", mode):
            run.opened(f, file)
        return f
    opening.__doc__, opening.__name__ = real.__doc__, "open"
    io.open = builtins.open = opening


def none(why=""):
    """Keep no copies of what this run changes, and drop any it has kept."""
    if _run is not None:
        _run.off = True
        shutil.rmtree(_run.dir, ignore_errors=True)


def forget(*prefixes, kit=None, holding=(), names=False):
    """Drop every copy kept of the files under PREFIXES (in Kit's folder), this run's included, and keep none from here on: for a
    command that takes someone's details off the record. HOLDING: only the copies with one of those words in them. NAMES: the files go
    from the lists too, when it's their names that say it. Returns how many copies couldn't be taken away."""
    none()
    top, stuck, words = folder(kit), 0, [w.encode("utf-8") for w in holding if w]
    for name in os.listdir(top) if os.path.isdir(top) else []:
        path = os.path.join(top, name, "entry.json")
        try:
            with open(path, encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        hit = [r for r in e["files"] if r["path"].startswith(tuple(prefixes)) and (r.get("copy") or names)]
        if holding:
            hit = [r for r in hit if r.get("copy") and _has(os.path.join(top, name, r["copy"]), words)]
        for r in hit:
            try:
                if r.get("copy"):
                    os.remove(os.path.join(top, name, r["copy"]))
            except FileNotFoundError:
                pass
            except OSError:
                stuck += 1
                continue
            r.update(copy=None, before="forgotten since")
        if hit:
            if names:
                e["files"] = [r for r in e["files"] if r not in hit or r.get("copy")]
                if not e["files"]:
                    shutil.rmtree(os.path.join(top, name), ignore_errors=True)
                    continue
            with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(json.dumps(e, indent=1) + "\n")
            os.replace(path + ".tmp", path)
    return stuck


def _gone(pid, name, old):
    """Whether the program that kept the copies in NAME has ended: its number isn't running, or belongs to one that started after
    it (1.9.12, No. 19: it went by age, so one that ran past 6 hours lost its copies). When the computer won't say when that one
    started, OLD decides."""
    try:
        import kit_runs
        if not kit_runs.alive(pid):
            return True
        began = dt.datetime.strptime(name.rpartition("-")[0], "%Y%m%d-%H%M%S%f").timestamp()
        when = kit_runs._program(pid)[0]
        return old if when is None else when > began + kit_runs.SLACK
    except Exception:  # noqa: BLE001 - quiet: when it can't be told, the copies are a stopped run's
        return True


def forget_orphans(holding, kit=None):
    """Copies a run kept and never listed, because it was stopped before it could say what it had changed: the ones with any of those
    words in them go (1.9.7). forget() can't see them, since nothing says which files they were. A run that's still going is left
    alone. Returns how many couldn't be taken away."""
    top, stuck, words = folder(kit), 0, [w.encode("utf-8") for w in holding if w and len(w) >= 4]
    for name in os.listdir(top) if words and os.path.isdir(top) else []:
        d = os.path.join(top, name)
        if not os.path.isdir(d) or os.path.exists(os.path.join(d, "entry.json")) or _run is not None and d == _run.dir:
            continue
        pid = name.rpartition("-")[2]
        try:
            old = time.time() - os.stat(d).st_mtime >= 6 * 3600
        except OSError:
            continue
        if pid.isdigit() and int(pid) != os.getpid() and not _gone(pid, name, old):
            continue
        for f in os.listdir(d):
            if os.path.isfile(os.path.join(d, f)) and _has(os.path.join(d, f), words):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    stuck += 1
        try:
            os.rmdir(d)                                 # nothing else was in it
        except OSError:
            pass
    return stuck


def _has(path, words):
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return True                                     # it can't be looked at, so it goes
    return any(w in raw for w in words)


def _mixed(steps):
    """Whether something else changed the file between these changes: one starts from what none of them left."""
    steps = sorted(steps, key=lambda s: s[0])
    return any(b[1] != a[2] for a, b in zip(steps, steps[1:]))


def _steps(r, at):
    return r.get("steps") or [[dt.datetime.fromisoformat(at).timestamp(), r["before"], r["after"]]]


def entries(kit=None):
    top, groups = folder(kit), {}
    for name in sorted(os.listdir(top), reverse=True) if os.path.isdir(top) else []:
        try:
            with open(os.path.join(top, name, "entry.json"), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        g = groups.setdefault(e.get("group") or e["id"], {"id": e.get("group") or e["id"], "at": e["at"], "what": e["what"], "scheduled": e.get("scheduled"),
                                                         "session": e.get("session") or "", "files": [], "parts": []})
        if e["id"] == g["id"]:
            g.update(what=e["what"], scheduled=e.get("scheduled"))
        g["at"] = max(g["at"], e["at"])
        g["parts"].append(e["id"])
        for r in e["files"]:
            old = next((x for x in g["files"] if x["path"] == r["path"]), None)
            if old is None:
                g["files"].append(dict(r, dir=name, order=e["at"], steps=_steps(r, e["at"]), mixed=_mixed(_steps(r, e["at"]))))
            else:                                       # two of its commands changed the same file: the first copy, the last result
                early, late = (r, old) if name < old["dir"] else (old, r)
                steps = sorted(old["steps"] + _steps(r, e["at"]), key=lambda s: s[0])
                old.update(before=early["before"], copy=early["copy"], after=steps[-1][2] if all(x.get("steps") for x in (r, old)) else late["after"],
                           dir=min(name, old["dir"]), mode=early.get("mode"), steps=steps, mixed=_mixed(steps))
    return sorted(groups.values(), key=lambda g: g["at"], reverse=True)


def sessions(kit=None, runs=False):
    """Whole conversations, or with RUNS whole scheduled runs, newest first: entries put together, each file from before the first
    change to after the last. Changes from before 1.9.3, or a terminal that doesn't say which one it is, go together when they're
    within 30 minutes of each other."""
    out, last = [], None
    for e in entries(kit):                              # newest first
        if bool(e["scheduled"] or e["session"].startswith("run:")) != runs:
            continue
        at = dt.datetime.fromisoformat(e["at"])
        g = next((x for x in out if e["session"] and x["session"] == e["session"]), None)
        if g is None and not e["session"] and last is not None and not last["session"] and dt.datetime.fromisoformat(last["from"]) - at < dt.timedelta(minutes=30):
            g = last
        if g is None:
            g = dict(e, files=[], parts=[], whats=[], **{"from": e["at"]})
            out.append(g)
        last = g
        g["from"], g["parts"] = e["at"], g["parts"] + e["parts"]
        g["whats"] += [e["what"]] if e["what"] not in g["whats"] else []
        for r in e["files"]:
            new = next((x for x in g["files"] if x["path"] == r["path"]), None)
            if new is None:
                g["files"].append(dict(r))
            else:                                       # E is older: its copy is the one from before it all
                steps = sorted(r["steps"] + new["steps"], key=lambda s: s[0])
                new.update(before=r["before"], copy=r["copy"], dir=r["dir"], mode=r.get("mode"), steps=steps, mixed=_mixed(steps))
    for g in out:
        g["what"] = ", ".join(g["whats"][:4]) + (f", and {len(g['whats']) - 4} more" if len(g["whats"]) > 4 else "")
        g["files"] = [f for f in g["files"] if f["before"] != f["after"]]      # one changed and changed back is as it was
    return [g for g in out if g["files"]]


def put_back(kit, entry, anyway=False):
    kit, todo, left, bad = str(kit or _kit()), [], [], []
    for r in entry["files"]:                            # all of them looked at before the first is touched (1.9.3)
        real = os.path.realpath(os.path.expanduser("~/.claude/settings.json")) if r["path"] == "~settings.json" else os.path.join(kit, r["path"])
        shown = "Claude Code's settings" if r["path"] == "~settings.json" else r["path"]
        now = _sha(real)
        if now == r["before"]:
            left.append((shown, "it's already the way it was"))
        elif now != r["after"] and not anyway:
            left.append((shown, "something changed it since"))
        elif r.get("mixed") and not anyway:
            left.append((shown, "something else changed it in between Kit's changes, and that would go too"))
        elif r["before"] is not None and not r["copy"]:
            left.append((shown, "no copy was kept (" + str(r["before"]) + ")"))
        elif r["before"] is None:
            todo.append((r, shown, real, None))
        else:
            try:
                with open(os.path.join(folder(kit), r["dir"], r["copy"]), "rb") as f:
                    raw = f.read()
            except OSError:
                bad.append((shown, "its copy is gone"))
                continue
            if hashlib.sha256(raw).hexdigest() != r["before"]:
                bad.append((shown, "its copy is damaged"))
            else:
                todo.append((r, shown, real, raw))
    if bad:
        return [], left + bad + [(shown, "it goes with the one above, so nothing was put back") for _r, shown, _p, _w in todo]
    done, undo = [], []
    for r, shown, real, raw in todo:
        try:
            was = None
            if os.path.exists(real):
                with open(real, "rb") as f:
                    was = f.read()
            if raw is None:
                os.remove(real)                         # this run's own copy of it is kept, so this can be undone too
            else:
                _write(real, raw, r.get("mode") or 0o600)
            undo.append((real, was, r.get("mode") or 0o600))
            done.append((shown, "taken away: it was new" if raw is None else "put back"))
        except OSError as e:
            stuck = []
            for at, old, mode in reversed(undo):
                try:
                    os.remove(at) if old is None else _write(at, old, mode)
                except OSError:
                    stuck.append(os.path.basename(at))
            why = f"it couldn't be written ({e.strerror or type(e).__name__}), so " + (
                f"the rest went back, except {', '.join(stuck)}: look at that yourself" if stuck else "nothing was put back")
            return [], left + [(shown, why)]
    if done:                                  # which command's work was put back, by name only (kit-commands firstmonth; 1.9.7)
        try:
            with open(os.path.join(kit, ".install", "logs", "undone.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "what": str(entry.get("what") or "").split(" ")[0]}) + "\n")
        except OSError:
            pass                              # the files are back either way; the count is only a count
    return done, left


def _write(real, raw, mode):
    os.makedirs(os.path.dirname(real), exist_ok=True)
    tmp = os.path.join(os.path.dirname(real), f".{os.path.basename(real)}.{os.getpid()}.tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(raw)
    os.chmod(tmp, mode)
    os.replace(tmp, real)


def _drop_local(top, names):
    """Copies an older Kit made of what's kept for days only (LOCAL_ONLY; 1.9.3)."""
    for name in names:
        path = os.path.join(top, name, "entry.json")
        try:
            with open(path, encoding="utf-8") as f:
                e = json.load(f)
            hit = [r for r in e["files"] if r.get("copy") and LOCAL_ONLY.match(r["path"])]
            for r in hit:
                os.remove(os.path.join(top, name, r["copy"]))
                r.update(copy=None, before="kept for days only")
            if hit:
                with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                    f.write(json.dumps(e, indent=1) + "\n")
                os.replace(path + ".tmp", path)
        except (OSError, ValueError, KeyError, TypeError):
            continue


def kept(kit=None):
    """The folders of copies there are now."""
    top = folder(kit)
    return [n for n in os.listdir(top) if re.fullmatch(r"\d{8}-\d{12}-\d+", n)] if os.path.isdir(top) else []


def prune(kit=None, days=None, keep=KEEP):
    """Drop the copies past their days or their number. Returns how many are gone, not how many were tried (1.9.12, No. 21)."""
    top = folder(kit)
    if not os.path.isdir(top):
        return 0
    days = days if days is not None else int(_setting(str(kit or _kit()), "UNDO_DAYS", "14") or 14)
    names = sorted(kept(kit), reverse=True)
    floor = (dt.datetime.now() - dt.timedelta(days=days)).strftime("%Y%m%d-%H%M%S")
    n = 0
    _drop_local(top, names)
    for i, name in enumerate(names):
        stale = i >= keep or name[:15] < floor or name[:15] < (dt.datetime.now() - dt.timedelta(days=1)).strftime("%Y%m%d-%H%M%S") \
            and not os.path.exists(os.path.join(top, name, "entry.json"))
        if stale and not os.path.exists(os.path.join(top, name, "entry.json")):      # its program may be running still (1.10.2)
            pid = name.rpartition("-")[2]
            stale = not pid.isdigit() or _gone(pid, name, name[:15] < floor)
        if stale:
            shutil.rmtree(os.path.join(top, name), ignore_errors=True)
            n += not os.path.exists(os.path.join(top, name))
    return n
