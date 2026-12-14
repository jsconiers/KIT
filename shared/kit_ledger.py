#!/usr/bin/env python3
"""kit_ledger: the JSON files Kit's desks keep their records in, read strictly and saved with the previous copy
kept (1.8.25). Standard library only.

  load(path, default, expect=dict, desk="")
      A missing file is a new ledger: a fresh copy of `default`. Any other failure (the file can't be read, is
      empty, isn't UTF-8 JSON, or holds the wrong kind of value) raises LedgerError, which stops the command with
      one message naming the file and the copy to go back to, and leaves the file exactly as it was. Nothing is
      ever saved over a ledger Kit couldn't read.
  save(path, data, indent=1, ensure_ascii=False, mode=0o600)   and   write_text(path, text, mode=0o600)
      A unique temporary file beside the ledger, the current file kept as NAME.prev (one generation back), then
      the new file put in place in one step. save() also refuses to write over a file that isn't valid JSON.
  next_id(data, prefix, items, counter="last_id")
      The next ID (C1, C2, ...) from a counter kept in the ledger. It never goes down, so an ID is never used
      twice, even after a record is removed or edited out by hand.
  edit(path, default, expect=dict, desk="", **save_options)
      A locked load, change, and save in one step:  with kit_ledger.edit(DATA, {"records": []}) as d: ...

A ledger Kit couldn't read is noted in .install/logs/ledger-problems.json (its path, why, and since when; never its
contents), and doctor.py lists it in the brief's health lines until it reads again.

LedgerError is a SystemExit: uncaught, it ends the command with its message and exit status 1, and a broad
`except Exception` can't swallow it and go on to a save.

  python3 kit_ledger.py check PATH...    each file: ok, missing, or why it can't be read (changes nothing)

The copies stay out of the Kit folder's history: a ledger's folder with no .gitignore of its own gets one that
ignores *.prev the first time a copy is kept there.
"""
import contextlib
import copy
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile

PROBLEMS = pathlib.Path(".install/logs/ledger-problems.json")


class LedgerError(SystemExit):
    """A ledger Kit couldn't read. Uncaught, the command ends with this message and exit status 1."""

    def __init__(self, message, path=None, why=""):
        super().__init__(message)
        self.message, self.path, self.why = message, path, why

    def __str__(self):
        return self.message


def kit_dir():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def _rel(path, kit=None):
    path = pathlib.Path(path)
    try:
        return str(path.resolve().relative_to(pathlib.Path(kit or kit_dir()).resolve()))
    except (ValueError, OSError):
        return str(path)


def _kind(value):
    return {dict: "an object", list: "a list", str: "text", int: "a number", float: "a number",
            bool: "true or false", type(None): "null"}.get(type(value), type(value).__name__)


def _kind_name(expect):
    kinds = expect if isinstance(expect, tuple) else (expect,)
    return " or ".join({dict: "an object", list: "a list"}.get(k, k.__name__) for k in kinds)


def previous(path):
    """NAME.prev beside the ledger: the copy one save back."""
    path = pathlib.Path(path)
    return path.with_name(path.name + ".prev")


def _problems_file(kit=None):
    return pathlib.Path(kit or kit_dir()) / PROBLEMS


def _read_problems(kit=None):
    try:
        got = json.loads(_problems_file(kit).read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_problems(data, kit=None):
    f = _problems_file(kit)
    try:
        if not data:
            if f.exists():
                f.unlink()
            return
        f.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".ledger-problems.", suffix=".tmp", dir=str(f.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1)
        os.replace(tmp, f)
    except OSError:
        pass  # the note is a convenience for doctor.py; the error itself already stopped the command


def note(path, why, desk, kit=None):
    """Note a ledger Kit couldn't read, for doctor.py (its path, why, and since when; never its contents)."""
    data = _read_problems(kit)
    key = _rel(path, kit)
    old = data.get(key) or {}
    data[key] = {"why": why, "desk": desk, "since": old.get("since") or dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    _write_problems(data, kit)


def _clear(path):
    if not _problems_file().exists():
        return
    data = _read_problems()
    if data.pop(_rel(path), None) is not None:
        _write_problems(data)


def _fail(path, why, desk):
    path = pathlib.Path(path)
    desk = desk or pathlib.Path(sys.argv[0] or "kit").name or "kit"
    note(path, why, desk)
    prev = previous(path)
    if prev.is_file():
        when = dt.datetime.fromtimestamp(prev.stat().st_mtime).strftime("%d-%b-%Y %H:%M")
        then = (f"Fix the file, or put back the copy from the save before ({_rel(prev)}, {when}), "
                "then run this again.")
    else:
        then = "Fix the file, then run this again."
    raise LedgerError(f"{desk}: {_rel(path)} {why}. Nothing was changed. {then}", path=path, why=why)


def check(path, expect=dict):
    """(ok, why) for one ledger, changing nothing: why is "missing" for an absent file."""
    path = pathlib.Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return True, "missing"
    except OSError as e:
        return False, f"can't be read ({e.strerror or type(e).__name__})"
    if not raw.strip():
        return False, "is empty"
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return False, "isn't UTF-8 text"
    except ValueError as e:
        where = f"line {e.lineno}, column {e.colno}" if hasattr(e, "lineno") else str(e)
        return False, f"isn't valid JSON ({where})"
    if expect is not None and not isinstance(data, expect):
        return False, f"holds {_kind(data)} where {_kind_name(expect)} belongs"
    return True, "ok"


def load(path, default, expect=dict, desk=""):
    """The ledger's data; a fresh copy of `default` when the file is missing; LedgerError otherwise."""
    path = pathlib.Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return copy.deepcopy(default)
    except OSError as e:
        _fail(path, f"can't be read ({e.strerror or type(e).__name__})", desk)
    if not raw.strip():
        _fail(path, "is empty", desk)
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        _fail(path, "isn't UTF-8 text", desk)
    except ValueError as e:
        where = f"line {e.lineno}, column {e.colno}" if hasattr(e, "lineno") else str(e)
        _fail(path, f"isn't valid JSON ({where})", desk)
    if expect is not None and not isinstance(data, expect):
        _fail(path, f"holds {_kind(data)} where {_kind_name(expect)} belongs", desk)
    _clear(path)
    return data


@contextlib.contextmanager
def _lock(path):
    """An exclusive lock for one ledger, held in .install/tmp/locks (kept out of history), not beside it."""
    locks = kit_dir() / ".install" / "tmp" / "locks"
    try:
        locks.mkdir(parents=True, exist_ok=True)
        f = open(locks / (hashlib.sha1(str(pathlib.Path(path).resolve()).encode()).hexdigest()[:16] + ".lock"), "a+")
    except OSError:
        yield  # no lock folder (a read-only Kit folder, say): the save still goes through its temporary file
        return
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        f.close()  # closing releases the lock on both


def _keep_previous(path):
    if not path.is_file():
        return
    prev = previous(path)
    tmp = prev.with_name(f".{prev.name}.{os.getpid()}.tmp")
    try:
        shutil.copy2(path, tmp)
        os.replace(tmp, prev)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        return
    # The copy stays out of the Kit folder's history: a folder with no .gitignore of its own gets one for *.prev
    # (a folder that has one already keeps it as it is; Kit's private folders ignore everything in them).
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        with contextlib.suppress(OSError):
            ignore.write_text("*.prev\n", encoding="utf-8")


def write_text(path, text, mode=0o600, keep_previous=True):
    """Write `text` to the ledger through a unique temporary file, keeping the current file as NAME.prev."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        with contextlib.suppress(OSError):
            os.chmod(tmp, mode)
        with _lock(path):
            if keep_previous:
                _keep_previous(path)
            os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def save(path, data, indent=1, ensure_ascii=False, mode=0o600, desk="", trailing_newline=True, sort_keys=False):
    """Save a ledger. Refuses (LedgerError) to write over a file that's there but isn't valid JSON."""
    path = pathlib.Path(path)
    if path.exists():
        ok, why = check(path, expect=None)
        if not ok:
            _fail(path, why, desk)
    text = json.dumps(data, indent=indent, ensure_ascii=ensure_ascii, sort_keys=sort_keys)
    write_text(path, text + ("\n" if trailing_newline else ""), mode=mode)


def next_id(data, prefix, items, counter="last_id"):
    """The next ID for a record in data[items], from the counter data[counter], which this moves on."""
    pat = re.compile(re.escape(prefix) + r"(\d+)$")
    seen = []
    for x in data.get(items) or []:
        m = pat.match(str(x.get("id", ""))) if isinstance(x, dict) else None
        if m:
            seen.append(int(m.group(1)))
    try:
        last = int(data.get(counter) or 0)
    except (TypeError, ValueError):
        last = 0
    n = max([last] + seen) + 1
    data[counter] = n
    return f"{prefix}{n}"


@contextlib.contextmanager
def edit(path, default, expect=dict, desk="", **save_options):
    """Load, change, and save one ledger under its lock. Nothing is saved if the block raises."""
    path = pathlib.Path(path)
    with _lock(path.with_name(path.name + ".edit")):
        data = load(path, default, expect=expect, desk=desk)
        yield data
        save(path, data, desk=desk, **save_options)


def problems(kit=None):
    """The ledgers noted as unreadable that still are: [{"path", "why", "desk", "since"}]. Clears the rest."""
    kit = pathlib.Path(kit) if kit else kit_dir()
    data = _read_problems(kit)
    out, changed = [], False
    for rel, info in sorted(data.items()):
        p = pathlib.Path(rel)
        p = p if p.is_absolute() else kit / p
        ok, why = check(p, expect=None)
        if ok:
            data.pop(rel)
            changed = True
            continue
        out.append({"path": rel, "why": why, "desk": (info or {}).get("desk", ""),
                    "since": (info or {}).get("since", "")})
    if changed:
        _write_problems(data, kit)
    return out


def main(argv):
    if len(argv) < 2 or argv[0] != "check":
        print(__doc__.strip())
        return 2
    bad = 0
    for p in argv[1:]:
        ok, why = check(p, expect=None)
        print(f"{p}: {why if not ok else ('missing (a new ledger)' if why == 'missing' else 'ok')}")
        bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
