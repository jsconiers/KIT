"""kit_undo: what a Kit command changed can be put back (1.9.0). Every Python command of Kit's calls watch() as it starts.

  watch()                 from now until this program ends, keep a copy of each file in Kit's folder (and Claude Code's
                          settings.json) as it was, just before the first time it's written over, renamed over, moved, or
                          deleted. A run that changes nothing leaves nothing behind
  none(why)               this run keeps no copies: for a command whose job is to forget something (an address, an old note)
  forget(*paths)          drop every copy already kept of the files under those paths too, and keep none this run
  entries(kit)            [{"id", "at", "what", "scheduled", "files": [{"path", "before", "after", "copy"}]}], newest first; a command and
                          the ones it ran are one entry
  put_back(kit, entry, anyway=False)   ([put back], [left alone, with why]). A file changed since is left alone, unless ANYWAY
  prune(kit)              forget the ones older than UNDO_DAYS (14), or past 400

The copies are in .install/undo/, readable only by you, never in Kit's history, a brief, a text, or a chat. The name of the
command and its first word are kept with them, never the rest of what you typed. Not covered: files outside Kit's folder, logs,
caches, databases, files over 5 MB, and changes made by the shell scripts or by hand. UNDO="off" keeps nothing.

It uses Python's own audit events, so a command doesn't have to say what it's about to change. Standard library only.
"""
import atexit
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time

MAX_FILE, MAX_RUN, KEEP = 5_000_000, 60_000_000, 400
# On Windows a folder made with 0o700 gets its own access list instead of its parent's, which is already yours alone.
OWNER = 0o700 if os.name != "nt" else 0o777
SKIP_TOP = {".git", "node_modules"}
SKIP_INSTALL = {"undo", "logs", "cache", "tmp", "backups", "releases", "snapshots", "PAUSED", "library", "tests"}
SKIP_NAME = re.compile(r"(?:\.tmp|\.lock|\.pyc|\.db|\.db-\w+|\.sqlite\d?|\.log|\.pid|\.sock|~)$|\.tmp\.|^\.~|__pycache__")
SKIP_BRIEF = re.compile(r"^briefs/(?:extra-|audience-|sections-|preview-|steps-|.*\.tmp$)")
_run = None


def _kit():
    return os.path.realpath(os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def folder(kit=None):
    return os.path.join(str(kit or _kit()), ".install", "undo")


def _setting(kit, key, default):
    if os.environ.get(key):
        return os.environ[key]
    try:
        with open(os.path.join(kit, ".install/shared/morning/config"), encoding="utf-8", errors="replace") as f:
            m = re.findall(rf'^\s*{key}="?([^"\n#]*)"?', f.read(), re.M)
        return m[-1].strip() or default if m else default
    except OSError:
        return default


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


class Run:
    def __init__(self, kit):
        self.kit, self.seen, self.size, self.off = kit, {}, 0, False
        self.busy = threading.local()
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
        full = os.path.join(os.path.realpath(os.path.dirname(path) or "."), os.path.basename(path))
        if full == self.settings or os.path.realpath(full) == self.settings:
            return "~settings.json"
        if not full.startswith(self.kit + os.sep):
            return None
        rel = full[len(self.kit) + 1:].replace(os.sep, "/")
        parts = rel.split("/")
        if parts[0] in SKIP_TOP or parts[0] == ".install" and (len(parts) < 2 or parts[1] in SKIP_INSTALL) or SKIP_NAME.search(rel) \
                or SKIP_BRIEF.match(rel) or rel.startswith("letters/signature"):      # your signature is never copied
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
            return
        real = os.path.realpath(path)
        row = {"path": rel, "before": None, "copy": None}
        try:
            st = os.stat(real)
            if not os.path.isfile(real):
                return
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

    def hook(self, event, args):
        if self.off or event not in ("open", "os.rename", "os.remove", "os.truncate"):
            return
        if getattr(self.busy, "on", False):
            return
        self.busy.on = True
        try:
            if event == "open":
                flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
                mode = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
                if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND) or re.search(r"[wax+]", mode):
                    self.keep(args[0])
            elif event == "os.rename":
                self.keep(args[1])
                self.keep(args[0])
            else:
                self.keep(args[0])
        except Exception:  # noqa: BLE001 - keeping a copy must never stop the command
            pass
        finally:
            self.busy.on = False

    def finish(self):
        self.busy.on = True
        try:
            rows = []
            for r in [] if self.off else self.seen.values():
                now = _sha(self.settings if r["path"] == "~settings.json" else os.path.join(self.kit, r["path"]))
                if now != r["before"]:
                    rows.append(dict(r, after=now))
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
                   "scheduled": scheduled(), "files": rows}
            tmp = os.path.join(self.dir, "entry.tmp")
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(json.dumps(rec, indent=1) + "\n")
            os.replace(tmp, os.path.join(self.dir, "entry.json"))
            if self.group == self.id:
                prune(self.kit)
        except Exception:  # noqa: BLE001
            pass


def scheduled():
    return bool(os.environ.get("KIT_SCHEDULED")) or ".kit." in os.environ.get("XPC_SERVICE_NAME", "")


def watch():
    global _run
    if _run is not None or not hasattr(sys, "addaudithook"):
        return
    kit = _kit()
    if not os.path.isdir(os.path.join(kit, ".install")) or _setting(kit, "UNDO", "on").lower() == "off":
        return
    _run = Run(kit)
    atexit.register(_run.finish)
    sys.addaudithook(_run.hook)


def none(why=""):
    """Keep no copies of what this run changes, and drop any it has kept."""
    if _run is not None:
        _run.off = True
        shutil.rmtree(_run.dir, ignore_errors=True)


def forget(*prefixes, kit=None):
    """Drop every copy kept of the files under PREFIXES (in Kit's folder), this run's included, and keep none from here on: for a
    command that takes someone's details off the record."""
    none()
    top = folder(kit)
    for name in os.listdir(top) if os.path.isdir(top) else []:
        path = os.path.join(top, name, "entry.json")
        try:
            with open(path, encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        hit = [r for r in e["files"] if r.get("copy") and r["path"].startswith(tuple(prefixes))]
        for r in hit:
            try:
                os.remove(os.path.join(top, name, r["copy"]))
            except OSError:
                pass
            r.update(copy=None, before="forgotten since")
        if hit:
            with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(json.dumps(e, indent=1) + "\n")
            os.replace(path + ".tmp", path)


def entries(kit=None):
    top, groups = folder(kit), {}
    for name in sorted(os.listdir(top), reverse=True) if os.path.isdir(top) else []:
        try:
            with open(os.path.join(top, name, "entry.json"), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        g = groups.setdefault(e.get("group") or e["id"], {"id": e.get("group") or e["id"], "at": e["at"], "what": e["what"], "scheduled": e.get("scheduled"),
                                                         "files": [], "parts": []})
        if e["id"] == g["id"]:
            g.update(what=e["what"], scheduled=e.get("scheduled"))
        g["at"] = max(g["at"], e["at"])
        g["parts"].append(e["id"])
        for r in e["files"]:
            old = next((x for x in g["files"] if x["path"] == r["path"]), None)
            if old is None:
                g["files"].append(dict(r, dir=name, order=e["at"]))
            else:                                       # two of its commands changed the same file: the first copy, the last result
                early, late = (r, old) if name < old["dir"] else (old, r)
                old.update(before=early["before"], copy=early["copy"], after=late["after"], dir=min(name, old["dir"]), mode=early.get("mode"))
    return sorted(groups.values(), key=lambda g: g["at"], reverse=True)


def put_back(kit, entry, anyway=False):
    kit, done, left = str(kit or _kit()), [], []
    for r in entry["files"]:
        real = os.path.realpath(os.path.expanduser("~/.claude/settings.json")) if r["path"] == "~settings.json" else os.path.join(kit, r["path"])
        shown = "Claude Code's settings" if r["path"] == "~settings.json" else r["path"]
        now = _sha(real)
        if now == r["before"]:
            left.append((shown, "it's already the way it was"))
            continue
        if now != r["after"] and not anyway:
            left.append((shown, "something changed it since"))
            continue
        if r["before"] is not None and not r["copy"]:
            left.append((shown, "no copy was kept (" + str(r["before"]) + ")"))
            continue
        if r["before"] is None:
            os.remove(real)                             # this run's own copy of it is kept, so this can be undone too
            done.append((shown, "taken away: it was new"))
            continue
        with open(os.path.join(folder(kit), r["dir"], r["copy"]), "rb") as f:
            raw = f.read()
        if hashlib.sha256(raw).hexdigest() != r["before"]:
            left.append((shown, "its copy is damaged"))
            continue
        os.makedirs(os.path.dirname(real), exist_ok=True)
        tmp = os.path.join(os.path.dirname(real), f".{os.path.basename(real)}.{os.getpid()}.tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(raw)
        os.chmod(tmp, r.get("mode") or 0o600)
        os.replace(tmp, real)
        done.append((shown, "put back"))
    return done, left


def prune(kit=None, days=None, keep=KEEP):
    top = folder(kit)
    if not os.path.isdir(top):
        return 0
    days = days if days is not None else int(_setting(str(kit or _kit()), "UNDO_DAYS", "14") or 14)
    names = sorted((n for n in os.listdir(top) if re.fullmatch(r"\d{8}-\d{12}-\d+", n)), reverse=True)
    floor = (dt.datetime.now() - dt.timedelta(days=days)).strftime("%Y%m%d-%H%M%S")
    n = 0
    for i, name in enumerate(names):
        stale = i >= keep or name[:15] < floor or name[:15] < (dt.datetime.now() - dt.timedelta(days=1)).strftime("%Y%m%d-%H%M%S") \
            and not os.path.exists(os.path.join(top, name, "entry.json"))
        if stale:
            shutil.rmtree(os.path.join(top, name), ignore_errors=True)
            n += 1
    return n
