"""kit_halfway: work that changes several files writes its steps down first (1.9.7).

A command that moves a file, saves a row, and then erases a copy can be stopped between any two of them. It says what it's about to
do before it starts, marks each step as it's done, and takes the note away when the work is whole. A note that's still there at the
next start means the work was cut off: the command that left it finishes it or puts it back, and `kit-tasks stopped` lists every one.

  begin(job, steps, about="", finish=(), back=(), kit=None)   write it down; JOB is the command and what it's working on
                                                              ("kit-paper drop 3"), FINISH and BACK the commands that settle it
  did(job, step)            that step is done
  end(job)                  the work is whole, or was put back: the note goes
  get(job)                  one note, or None
  left(kit=None)            [note] still there, the oldest first; each says whether the program that wrote it is still going
  held(job, steps, ...)     `with held(...) as note:` ends by itself when the block does, and a stop leaves the note behind

A note says what and how far, never whose: a name, an amount, or a line of a record stays in the desk's own file. The notes are in
.install/halfway/, readable only by you, out of Kit's history, and never copied by kit-undo (putting one back would say work had
stopped that hadn't). Standard library only; the same on macOS and Windows.
"""
import contextlib
import datetime as dt
import json
import os
import pathlib
import re

import kit_save

FOLDER = ".install/halfway"
OWNER = 0o700 if os.name != "nt" else 0o777


class Fail(Exception):
    pass


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def _now():
    return os.environ.get("KIT_NOW") or dt.datetime.now().isoformat(timespec="seconds")


def _file(job, kit=None):
    slug = re.sub(r"[^a-z0-9]+", "-", str(job).lower()).strip("-")[:90]
    if not slug:
        raise Fail("a job needs a name")
    return _kit(kit) / FOLDER / f"{slug}.json"


def begin(job, steps, about="", finish=(), back=(), kit=None):
    p = _file(job, kit)
    if not p.parent.is_dir():
        p.parent.mkdir(parents=True, exist_ok=True, mode=OWNER)
    ignore = p.parent / ".gitignore"
    if not ignore.exists():
        kit_save.text(ignore, "*\n", 0o600)
    note = {"job": str(job), "about": str(about)[:200], "at": _now(), "pid": os.getpid(), "steps": [{"name": str(s), "done": ""} for s in steps],
            "finish": [str(x) for x in finish], "back": [str(x) for x in back]}
    kit_save.as_json(p, note, 0o600)
    return note


def get(job, kit=None):
    try:
        d = json.loads(_file(job, kit).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("steps"), list) else None
    except (OSError, ValueError):
        return None


def did(job, step, kit=None):
    """Mark STEP done. A note that's gone (the work ended, or never said it began) is left gone."""
    note = get(job, kit)
    if not note:
        return None
    for s in note["steps"]:
        if s.get("name") == step and not s.get("done"):
            s["done"] = _now()
    kit_save.as_json(_file(job, kit), note, 0o600)
    return note


def end(job, kit=None):
    try:
        _file(job, kit).unlink()
    except OSError:
        pass


def _alive(pid):
    try:
        import kit_runs
        return kit_runs.alive(pid)
    except ImportError:
        return False


def left(kit=None):
    top, out = _kit(kit) / FOLDER, []
    for p in sorted(top.glob("*.json")) if top.is_dir() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(d, dict) or not isinstance(d.get("steps"), list):
                raise ValueError
        except (OSError, ValueError):
            d = {"job": p.stem, "about": "its note can't be read", "at": "", "pid": 0, "steps": [], "finish": [], "back": [], "unreadable": True}
        d["file"] = p
        d["going"] = bool(d.get("pid")) and d.get("pid") != os.getpid() and _alive(d["pid"]) and not _old(d.get("at"))
        out.append(d)
    return sorted(out, key=lambda d: (str(d.get("at") or ""), d["job"]))


def _old(at, hours=6):
    """A note this old isn't work in progress, whatever program has its number now."""
    try:
        return dt.datetime.fromisoformat(_now()) - dt.datetime.fromisoformat(str(at)) > dt.timedelta(hours=hours)
    except ValueError:
        return True


def where(note):
    """("2 of 3", the next step's name or "") for a note."""
    done = [s for s in note["steps"] if s.get("done")]
    rest = [s["name"] for s in note["steps"] if not s.get("done")]
    return f"{len(done)} of {len(note['steps'])}", rest[0] if rest else ""


@contextlib.contextmanager
def held(job, steps, about="", finish=(), back=(), kit=None):
    note = begin(job, steps, about, finish, back, kit)
    yield note
    end(job, kit)
