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
                        changed in memory and read back first, and a copy of each is kept in .install/backups/formats/. Returns
                        [(step, "up" or "down", files, [what couldn't be carried back])]

Standard library only.
"""
import datetime as dt
import importlib.util
import json
import pathlib

import kit_save

STATE = ".install/state/formats.json"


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


def _one(kit, step, way):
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
    keep = kit / ".install/backups/formats" / f"{dt.datetime.now():%Y%m%d-%H%M%S}-step{step.number}-{way}"
    for p, old, _new in plan:
        kit_save.text(keep / p.relative_to(kit), old, 0o600)
    put = []
    try:
        for p, old, new in plan:
            kit_save.text(p, new)
            put.append((p, old))
    except OSError:
        for p, old in put:
            kit_save.text(p, old)
        raise
    return [p.relative_to(kit).as_posix() for p, _o, _n in plan]


def move(kit, to=None, yes=False):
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
            try:
                files = _one(kit, s, way)
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
                raise Fail(f"step {s.number} ({s.about}) stopped before it changed anything: {type(e).__name__}: {e}")
            if way == "up":
                have[s.number] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "files": len(files)}
            else:
                have.pop(s.number, None)
            kit_save.as_json(pathlib.Path(kit) / STATE, {"done": {str(k): v for k, v in sorted(have.items())}}, 0o600)
            out.append((s, way, files, list(_lost)))
    return out
