"""kit_formats: numbered changes to the shape of Kit's own records, each one able to run backward (1.9.3).

A release that keeps a record in a new shape adds a Step here. An update runs the ones not done yet, in order; going back runs them
in reverse, so an older Kit finds its records the way it knows them. Which steps are done is kept beside the records
(.install/state/formats.json), not inside them, since an older Kit could trip on a field it has never seen.

  STEPS                 [Step(number, since, about, files, up, down)]. FILES are patterns in Kit's folder; UP and DOWN each take a file's
                        text and give its new text, or None to leave it alone. DOWN undoes UP: what it can't carry back it lists with
                        lost(what). None so far: 1.9.3 only brings the way to do it
  yours(kit)            your own private steps, from .install/formats.d/*.py, each with a STEPS of its own (numbers from 1000)
  status(kit)           [(step, done)]
  before(kit, version)  the last step a Kit of VERSION knows: where to stand before going back to it
  move(kit, to, yes)    run what's needed to stand at step TO (None: all of them; 0: none). A step is all or nothing: every file is
                        changed in memory and read back first, and a copy of each is kept in .install/backups/formats/. Each is
                        looked at again just before it's written: one that was saved meanwhile stops the step, with that change
                        kept and the rest put back (1.9.7). What it's
                        about to do is written down before it starts, so one that was cut off is put back before anything else
                        is done, and never done twice. Returns
                        [(step, "up" or "down", files, [what couldn't be carried back])]

Standard library only.
"""
import datetime as dt
import hashlib
import importlib.util
import json
import pathlib
import tempfile

import kit_save

STATE = ".install/state/formats.json"
DOING = ".install/state/formats-doing.json"


class Step:
    def __init__(self, number, since, about, files, up, down):
        self.number, self.since, self.about, self.files, self.up, self.down = number, since, about, tuple(files), up, down


STEPS = []
_lost = []


class Fail(Exception):
    pass


def lost(what):
    if what not in _lost:
        _lost.append(what)


def yours(kit):
    out = []
    for p in sorted((pathlib.Path(kit) / ".install/formats.d").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"kit_formats_{p.stem}", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        out += list(m.STEPS)
    return out


def steps(kit):
    out = sorted(STEPS + yours(kit), key=lambda s: s.number)
    nums = [s.number for s in out]
    if len(set(nums)) != len(nums) or any(n < 1 for n in nums):
        raise Fail("two steps have one number, or one is below 1: " + ", ".join(str(n) for n in nums))
    return out


def done(kit):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        return {int(k): v for k, v in d["done"].items()}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise Fail(f"{STATE} can't be read; nothing was converted")


def status(kit):
    have = done(kit)
    return [(s, s.number in have) for s in steps(kit)]


def before(kit, version):
    def n(v):
        return tuple(int(x) for x in str(v).lstrip("v").split(".")[:3] if x.isdigit())
    return max([s.number for s in steps(kit) if s.number < 1000 and n(s.since) <= n(version)] or [0])


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def recover(kit):
    """A step that was cut off before it was written down as done: its files as they were. Returns the step's number, or None."""
    kit = pathlib.Path(kit)
    try:
        d = json.loads((kit / DOING).read_text(encoding="utf-8"))
        rows, keep = d["files"], kit / d["keep"]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        raise Fail(f"{DOING} can't be read, so it can't be told what a step that was cut off had done; nothing was converted")
    if (d["step"] in done(kit)) == (d["way"] == "up"):              # it was written down as done after all
        (kit / DOING).unlink()
        return None
    back = []
    for r in rows:
        p = kit / r["path"]
        now = _sha(p.read_text(encoding="utf-8")) if p.is_file() else None
        if now == r["before"]:
            continue
        old = (keep / r["path"]).read_text(encoding="utf-8") if (keep / r["path"]).is_file() else None
        if now != r["after"] or old is None or _sha(old) != r["before"]:
            raise Fail(f"step {d['step']} was cut off, and {r['path']} has changed since, so it isn't touched. Its copy from before is in {d['keep']}")
        back.append((p, old))
    for p, old in back:
        kit_save.text(p, old)
    (kit / DOING).unlink()
    return d["step"]


def _still(p, text):
    """Whether P is as it was written. One that's gone or can't be read has changed (1.10.2)."""
    try:
        return p.read_text(encoding="utf-8") == text
    except (OSError, ValueError):
        return False


def _one(kit, step, way, record):
    """RECORD() writes down that it's done; if that fails, everything goes back."""
    kit, fn, plan = pathlib.Path(kit), getattr(step, way), []
    for pat in step.files:
        for p in sorted(kit.glob(pat)):
            if not p.is_file() or p.is_symlink():
                continue
            old = p.read_text(encoding="utf-8")
            new = fn(old)
            if new is None or new == old:
                continue
            if p.suffix == ".json":
                json.loads(new)
            plan.append((p, old, new))
    top = kit / ".install/backups/formats"
    top.mkdir(parents=True, exist_ok=True)
    keep = pathlib.Path(tempfile.mkdtemp(prefix=f"{dt.datetime.now():%Y%m%d-%H%M%S}-step{step.number}-{way}-", dir=top))
    for p, old, _new in plan:
        kit_save.text(keep / p.relative_to(kit), old, 0o600)
    names = [p.relative_to(kit).as_posix() for p, _o, _n in plan]
    kit_save.as_json(kit / DOING, {"step": step.number, "way": way, "keep": keep.relative_to(kit).as_posix(),
                                   "files": [{"path": n, "before": _sha(o), "after": _sha(w)} for n, (_p, o, w) in zip(names, plan)]}, 0o600)
    wrote, moved = [], None
    try:
        for p, old, new in plan:
            if p.read_text(encoding="utf-8") != old:            # looked at again just before it's written (1.9.7): they were all read first, and
                moved = p                                       # what was saved to a later one while the earlier ones were written was written over
                break
            kit_save.text(p, new)
            wrote.append((p, old, new))
        if moved is None:
            record(len(plan))
    except BaseException as e:
        try:
            recover(kit)
        except Fail as f:                                       # both are said (1.9.13): the second hid why it stopped in the first place
            raise Fail(f"step {step.number} stopped ({type(e).__name__}: {e}), and putting it back stopped too: {f}") from e
        raise
    if moved is not None:                                       # its change is kept; the ones already written go back, unless they've changed too
        kept = [p for p, _old, new in wrote if not _still(p, new)]
        for p, old, new in wrote:
            if p not in kept:
                kit_save.text(p, old)
        (kit / DOING).unlink()
        raise Fail(f"{moved.relative_to(kit).as_posix()} was changed while step {step.number} was converting Kit's records. That change is kept, and the others are as they were"
                   + (f" (but {', '.join(p.name for p in kept)} changed too, and stayed as written; the copies from before are in {keep.relative_to(kit).as_posix()})" if kept else "")
                   + "; run it again")
    (kit / DOING).unlink()
    return names


def move(kit, to=None, yes=False):
    if yes:
        recover(kit)
    rows, have, out = steps(kit), done(kit), []
    up = [s for s in rows if s.number not in have and (to is None or s.number <= to)]
    down = [s for s in reversed(rows) if to is not None and s.number in have and s.number > to]
    gone = [n for n in have if n not in {s.number for s in rows} and to is not None and n > to]
    if gone:
        raise Fail(f"step {gone[0]} was done by a Kit that isn't here any more, so this one can't undo it; go back from the newer Kit first")
    for way, todo in (("down", down), ("up", up)):
        for s in todo:
            _lost.clear()
            if not yes:
                out.append((s, way, [], []))
                continue
            def record(n, s=s, way=way):
                now = {k: v for k, v in have.items() if k != s.number}
                if way == "up":
                    now[s.number] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "files": n}
                kit_save.as_json(pathlib.Path(kit) / STATE, {"done": {str(k): v for k, v in sorted(now.items())}}, 0o600)
                have.clear()
                have.update(now)
            try:
                files = _one(kit, s, way, record)
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
                raise Fail(f"step {s.number} ({s.about}) stopped, and nothing was changed: {type(e).__name__}: {e}")
            out.append((s, way, files, list(_lost)))
    return out
