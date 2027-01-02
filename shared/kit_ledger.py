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
      A held load, change, and save in one step:  with kit_ledger.edit(DATA, {"records": []}) as d: ...
  load(path, default, expect=dict, desk="", for_update=True)
      The same hold for a desk whose own load() and save() are separate steps (1.8.40): the ledger is held from
      this read to the end of the command, so the read, every check and new ID, and the save are one change.
      Another command that wants the ledger for an update (a for_update load or edit()) waits its turn, up to
      KIT_LEDGER_WAIT seconds (120), then reads what this one saved: two additions made at once both stay, each
      with its own ID. A wait that runs out raises LedgerBusy (a LedgerError): nothing is changed. A desk's
      commands also take their turns one at a time (the hold names the desk), so a desk with two ledgers never
      waits on itself. A plain load (no for_update) never waits.
      Every save also checks the file is still the one this command read (1.8.40): a ledger another command saved
      in between (one that didn't hold it) isn't saved over. LedgerConflict says so and nothing is saved; the
      command can simply be run again.
  version(path), on_disk(path), conflict(path, desk)
      For a change over two files (1.9.12): the version this command read, the one there now, and the LedgerConflict to
      raise when they differ.
  locked(path, kit=None, desk="")
      A short exclusive lock for a file that isn't a ledger, shared by every program that takes it: the phone's
      prayer inbox is appended to and claimed under it (kit_inbox and the prayer desk).

A ledger Kit couldn't read is noted in .install/logs/ledger-problems.json (its path, why, and since when; never its
contents), and doctor.py lists it in the brief's health lines until it reads again.

LedgerError is a SystemExit: uncaught, it ends the command with its message and exit status 1, and a broad
`except Exception` can't swallow it and go on to a save.

  python3 kit_ledger.py check PATH...    each file: ok, missing, or why it can't be read (changes nothing)
  python3 kit_ledger.py rehearse [--all] [--json] [PATH...]
      A rehearsal of the 1.8.40 change on copies (idea 48): each ledger copied to a scratch folder, read for
      update, saved, and read back there, and compared with what it held before: its records (how many in each
      list), its ID counters, the links between its records, its balance figures (whether they're the same, never
      the figures), and a digest of the whole. --all takes every ledger Kit has saved (a NAME.json with its
      NAME.json.prev). The ledgers themselves aren't touched, and nothing in them is printed. Exit 1 when one
      reads differently after the round trip or can't be read.

The copies stay out of the Kit folder's history: a ledger's folder with no .gitignore of its own gets one that
ignores *.prev the first time a copy is kept there.
"""
import atexit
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
import time

import kit_door

PROBLEMS = pathlib.Path(".install/logs/ledger-problems.json")


class LedgerError(SystemExit):
    """A ledger Kit couldn't read. Uncaught, the command ends with this message and exit status 1."""

    def __init__(self, message, path=None, why=""):
        super().__init__(message)
        self.message, self.path, self.why = message, path, why

    def __str__(self):
        return self.message


class LedgerBusy(LedgerError):
    """Another Kit command held the ledger longer than this one could wait (1.8.40). Nothing was changed."""


class LedgerConflict(LedgerError):
    """Another Kit command saved the ledger after this one read it (1.8.40). Nothing was saved over it."""


WAIT = 120   # seconds a command waits for another command's hold on a ledger (KIT_LEDGER_WAIT)


def wait_seconds():
    try:
        return max(0.0, float(os.environ.get("KIT_LEDGER_WAIT", "") or WAIT))
    except ValueError:
        return float(WAIT)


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


# The list of files Kit couldn't read is kept by kit_read (1.9.7), which reads files for the commands that aren't desks: this module
# asks it, and nothing below a ledger has to load one.
def _noted():
    import kit_read
    return kit_read


def _problems_file(kit=None):
    return _noted().noted_file(kit or kit_dir())


def _read_problems(kit=None):
    return _noted().noted(kit or kit_dir())


def _write_problems(data, kit=None):
    _noted().keep_noted(data, kit or kit_dir())


def note(path, why, desk, kit=None):
    """Note a ledger Kit couldn't read, for doctor.py (its path, why, and since when; never its contents)."""
    _noted().note_path(path, why, desk, kit or kit_dir())


def _clear(path):
    _noted().forget_path(path, kit_dir())


def forget(path, kit=None):
    """A file that reads again comes off the list."""
    _noted().forget_path(path, kit or kit_dir())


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
        data = json.loads(raw.decode("utf-8-sig"))      # a file saved by a Windows editor may start with its mark (1.9.7)
    except UnicodeDecodeError:
        return False, "isn't UTF-8 text"
    except ValueError as e:
        where = f"line {e.lineno}, column {e.colno}" if hasattr(e, "lineno") else str(e)
        return False, f"isn't valid JSON ({where})"
    if expect is not None and not isinstance(data, expect):
        return False, f"holds {_kind(data)} where {_kind_name(expect)} belongs"
    return True, "ok"


def load(path, default, expect=dict, desk="", for_update=False, wait=None):
    """The ledger's data; a fresh copy of `default` when the file is missing; LedgerError otherwise. for_update
    holds the ledger from this read to the end of the command first (1.8.40; see hold())."""
    path = pathlib.Path(path)
    if for_update:
        hold(path, desk=desk, wait=wait)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        _note_read(path, None)
        return copy.deepcopy(default)
    except OSError as e:
        _fail(path, f"can't be read ({e.strerror or type(e).__name__})", desk)
    if not raw.strip():
        _fail(path, "is empty", desk)
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        _fail(path, "isn't UTF-8 text", desk)
    except ValueError as e:
        where = f"line {e.lineno}, column {e.colno}" if hasattr(e, "lineno") else str(e)
        _fail(path, f"isn't valid JSON ({where})", desk)
    if expect is not None and not isinstance(data, expect):
        _fail(path, f"holds {_kind(data)} where {_kind_name(expect)} belongs", desk)
    _clear(path)
    _note_read(path, raw)
    return data


# ---- What this command read, so a save never goes over a change made since (1.8.40) -------------------------

_READ = {}   # full path -> a digest of the bytes this command last read or saved there ("" for a missing file)


def _digest(raw):
    return "" if raw is None else hashlib.sha256(raw).hexdigest()


def _note_read(path, raw):
    with contextlib.suppress(OSError):
        _READ[str(pathlib.Path(path).resolve())] = _digest(raw)


def _changed_since_read(path):
    """True when the file isn't what this command last read or saved there (it never read it: False)."""
    key = str(pathlib.Path(path).resolve())
    if key not in _READ:
        return False
    try:
        now = path.read_bytes()
    except FileNotFoundError:
        now = None
    except OSError:
        return False   # the save itself will say what's wrong
    return _digest(now) != _READ[key]


def version(path):
    """Which version of a ledger this command stands on (1.9.12): the one it last read or saved there, or what's on disk when it never
    read it. A change planned over two files carries both versions, and is refused when either has moved on (kit_amounts.commit)."""
    path = pathlib.Path(path)
    key = str(path.resolve())
    return _READ[key] if key in _READ else on_disk(path)


def on_disk(path):
    """The version that's there now, in version()'s own terms; "" for a missing file."""
    try:
        return _digest(pathlib.Path(path).read_bytes())
    except FileNotFoundError:
        return ""


def conflict(path, desk=""):
    who = desk or pathlib.Path(sys.argv[0] or "kit").name or "kit"
    return LedgerConflict(f"{who}: {_rel(path)} was changed by another Kit command after this one read "
                          "it. Nothing was saved, so that change stays as it is. Run this again.",
                          path=path, why="changed since read")


def _locks(kit=None):
    return pathlib.Path(kit or kit_dir()) / ".install" / "tmp" / "locks"


def _lock_file(path, kit=None):
    """The lock for one file: .install/tmp/locks/<a digest of its full path>.lock, kept out of history."""
    return _locks(kit) / (hashlib.sha1(str(pathlib.Path(path).resolve()).encode()).hexdigest()[:16] + ".lock")


def _gate_file(desk, kit=None):
    """The turn-taking lock for one desk's commands (1.8.40)."""
    return _locks(kit) / ("desk-" + hashlib.sha1(desk.encode("utf-8")).hexdigest()[:16] + ".lock")


def _take(f, wait, what=""):
    """Lock the open file f: True once it's ours, False when `wait` seconds run out (None: wait as long as it
    takes). Another holder is waited out; any other failure is raised."""
    import kit_lock          # Kit's one lock (1.9.7): the same limit on both systems, and a word on the screen after two seconds of waiting
    return kit_lock.take(f, wait, what or "a record another Kit command is saving")


def _open_lock(lock):
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        return open(lock, "a+", encoding="utf-8")
    except OSError:
        return None   # no lock folder (a read-only Kit folder, say): the save still goes through its temporary file


SLOW_WAIT, SLOW_HOLD = 0.1, 2.0      # seconds that make a wait, or a hold, worth a line in the log
_SAVING = [0.0]                      # seconds this command has spent writing ledgers


def _note_lock(desk, what, waited, held, saving=0.0, kit=None):
    """A line in .install/logs/lock-waits.jsonl about a lock that was slow to get, or held for long (1.9.3): which command, how long,
    and how much of it was the write itself. Never which record, or what's in it. kit-logs waits adds them up."""
    if waited < SLOW_WAIT and held < SLOW_HOLD:
        return
    try:
        p = pathlib.Path(kit or kit_dir()) / ".install" / "logs" / "lock-waits.jsonl"
        if not p.parent.is_dir():
            return
        if p.is_file() and p.stat().st_size > 1_000_000:
            os.replace(p, p.with_name("lock-waits.1.jsonl"))
        row = {"on": time.strftime("%Y-%m-%d"), "by": desk or pathlib.Path(sys.argv[0] or "kit").name or "kit", "what": what, "waited": round(waited, 2),
               "held": round(held, 2), "saving": round(min(saving, held), 2)}
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, (json.dumps(row) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
    except (OSError, ValueError, TypeError):
        pass


def _busy(path, desk, wait):
    desk = desk or pathlib.Path(sys.argv[0] or "kit").name or "kit"
    return LedgerBusy(f"{desk}: {_rel(path)} is in use by another Kit command, which didn't finish within "
                      f"{wait:g} seconds. Nothing was changed. Try again in a minute.",
                      path=pathlib.Path(path), why="busy")


@contextlib.contextmanager
def _lock(path, wait=None, kit=None, desk=""):
    """An exclusive lock for one file, held in .install/tmp/locks (kept out of history), not beside it. wait=None
    waits as long as it takes (a save's own short lock); a number raises LedgerBusy when it runs out."""
    f = _open_lock(_lock_file(path, kit))
    if f is None:
        yield
        return
    asked = got = time.monotonic()
    try:
        ok = _take(f, wait, f"{_rel(path)}, which another Kit command is saving")
        got = time.monotonic()
        if not ok:
            raise _busy(path, desk, wait)
        yield
    finally:
        f.close()  # closing releases the lock on both
        now = time.monotonic()
        _note_lock(desk, "save", got - asked, now - got, now - got, kit)


def locked(path, kit=None, desk="", wait=None):
    """A short exclusive lock for a file that isn't a ledger, shared by every program that takes it (1.8.40): the
    phone's prayer inbox is appended to and claimed under it. Waits up to KIT_LEDGER_WAIT seconds (120)."""
    return _lock(path, wait=wait_seconds() if wait is None else wait, kit=kit, desk=desk)


# ---- Holds: one change to a ledger, from its read to its save, at a time (1.8.40) ------------------------------

_SINCE = {}  # lock file -> (desk, what, seconds waited, when it was got, seconds spent saving before then)
_HELD = {}   # lock file -> its open file, held until release() or the end of the command
HOLD_MAX = 48   # ledgers one command holds at most; past that its desk's turn and the save's check cover the rest


def _edit_lock(path):
    path = pathlib.Path(path)
    return _lock_file(path.with_name(path.name + ".edit"))


def _hold_file(lock, wait, path, desk):
    key = str(lock)
    if key in _HELD:
        return True
    f = _open_lock(lock)
    if f is None:
        return False
    asked = time.monotonic()
    ok = _take(f, wait)
    got = time.monotonic()
    if not ok:
        f.close()
        _note_lock(desk, "gave up", got - asked, 0.0)
        raise _busy(path, desk, wait)
    _HELD[key] = f
    _SINCE[key] = (desk, "turn" if key == str(_gate_file(desk)) else "change", got - asked, got, _SAVING[0])
    return True


def hold(path, desk="", wait=None):
    """Hold one ledger for the rest of this command, so its read, every check and new ID, and its save are one
    change: another command that wants it for an update (load(for_update=True) or edit()) waits its turn, up to
    `wait` seconds (KIT_LEDGER_WAIT, 120), and then reads what this one saved. When it names its desk, the desk's
    commands take their turns too (one at a time), so a desk with two ledgers can't wait on itself. Holding it
    again in the same command does nothing. False when there's no lock folder (a read-only Kit folder), or past
    HOLD_MAX ledgers in one command, where the desk's turn and the save's own check (LedgerConflict) still hold."""
    wait = wait_seconds() if wait is None else wait
    if desk:
        _hold_file(_gate_file(desk), wait, path, desk)
    if str(_edit_lock(path)) not in _HELD and len(_HELD) >= HOLD_MAX:
        return False   # a command reading many ledgers (a year of reports): one open lock each would run out
    return _hold_file(_edit_lock(path), wait, path, desk)


def held(path):
    """Whether this command holds the ledger at `path`."""
    return str(_edit_lock(path)) in _HELD


def _drop(key):
    f = _HELD.pop(key, None)
    if f is not None:
        with contextlib.suppress(OSError):
            f.close()
        desk, what, waited, got, saved = _SINCE.pop(key, ("", "change", 0.0, time.monotonic(), _SAVING[0]))
        _note_lock(desk, what, waited, time.monotonic() - got, _SAVING[0] - saved)


def release(path=None, desk=None):
    """Let go of a hold: the ledger at `path`, the turn of `desk`, or (neither) everything this command holds,
    which happens by itself when the command ends."""
    if path is None and desk is None:
        for key in list(_HELD):
            _drop(key)
        return
    if path is not None:
        _drop(str(_edit_lock(path)))
    if desk:
        _drop(str(_gate_file(desk)))


atexit.register(release)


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


def write_text(path, text, mode=0o600, keep_previous=True, desk=""):
    """Write `text` to the ledger through a unique temporary file, keeping the current file as NAME.prev. A ledger
    this command read is saved only if it's still what it read (1.8.40): LedgerConflict otherwise."""
    kit_door.check(path)                                     # read-only here: nothing is written (1.9.12)
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        with contextlib.suppress(OSError):
            os.chmod(tmp, mode)
        with _lock(path):
            if _changed_since_read(path):
                raise conflict(path, desk)
            if keep_previous:
                _keep_previous(path)
            os.replace(tmp, path)
            _note_read(path, text.encode("utf-8"))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    finally:
        _SAVING[0] += time.monotonic() - began


def save(path, data, indent=1, ensure_ascii=False, mode=0o600, desk="", trailing_newline=True, sort_keys=False):
    """Save a ledger. Refuses (LedgerError) to write over a file that's there but isn't valid JSON."""
    path = pathlib.Path(path)
    if path.is_symlink() and not path.exists():              # a plain file took the link's place (1.10.2)
        _fail(path, "is a link to a file that isn't there", desk)
    if path.exists():
        ok, why = check(path, expect=None)
        if not ok:
            _fail(path, why, desk)
    text = json.dumps(data, indent=indent, ensure_ascii=ensure_ascii, sort_keys=sort_keys)
    write_text(path, text + ("\n" if trailing_newline else ""), mode=mode, desk=desk)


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
def edit(path, default, expect=dict, desk="", wait=None, **save_options):
    """Load, change, and save one ledger held (see hold()). Nothing is saved if the block raises. A hold this command
    already had stays; one taken here ends with the block."""
    path = pathlib.Path(path)
    had_path = held(path)
    had_desk = bool(desk) and str(_gate_file(desk)) in _HELD
    hold(path, desk=desk, wait=wait)
    try:
        data = load(path, default, expect=expect, desk=desk)
        yield data
        save(path, data, desk=desk, **save_options)
    finally:
        if not had_path:
            release(path)
        if desk and not had_desk:
            release(desk=desk)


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


# ---- The rehearsal (idea 48) -----------------------------------------------------------------------------------

ID_RE = re.compile(r"^[A-Za-z]{1,4}-?\d{1,6}$")
COUNTER_RE = re.compile(r"(?i)(^|_)(id|next|last|counter|seq)(_|$)")
BALANCE_RE = re.compile(r"(?i)(amount|balance|total|paid|owed|limit|cost|price|budget|value)")


def _canon(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _walk(data, key=""):
    """(key, value) for every value in the ledger, nested ones included."""
    if isinstance(data, dict):
        for k, v in data.items():
            yield k, v
            yield from _walk(v, k)
    elif isinstance(data, list):
        for v in data:
            yield key, v
            yield from _walk(v, key)


def shape(data):
    """What a rehearsal compares, with nothing from inside the ledger: records per list, ID counters, how many
    links between its records, how many balance figures and a digest of them, and a digest of the whole."""
    records = {}
    if isinstance(data, dict):
        records = {k: len(v) for k, v in data.items() if isinstance(v, (list, dict))}
    elif isinstance(data, list):
        records = {"(list)": len(data)}
    counters = {}
    if isinstance(data, dict):
        counters = {k: v for k, v in data.items()
                    if isinstance(v, int) and not isinstance(v, bool) and COUNTER_RE.search(k)}
    ids = {str(v) for k, v in _walk(data) if k == "id" and isinstance(v, str) and ID_RE.match(v)}
    links = sum(1 for k, v in _walk(data) if k != "id" and isinstance(v, str) and v in ids)
    figures = [v for k, v in _walk(data) if BALANCE_RE.search(str(k)) and isinstance(v, (int, float))
               and not isinstance(v, bool)]
    return {"records": records, "counters": counters, "links": links, "balance_figures": len(figures),
            "balances": hashlib.sha256(json.dumps(figures).encode()).hexdigest()[:12],
            "digest": hashlib.sha256(_canon(data).encode("utf-8")).hexdigest()[:12]}


def discover(kit=None):
    """Every ledger Kit has saved under the Kit folder: a NAME.json with its NAME.json.prev beside it."""
    kit = pathlib.Path(kit or kit_dir())
    found = []
    for prev in sorted(kit.rglob("*.json.prev")):
        parts = prev.relative_to(kit).parts
        if parts[0] == ".git" or parts[:2] == (".install", "tmp"):
            continue
        led = prev.with_name(prev.name[:-len(".prev")])
        if led.is_file():
            found.append(led)
    return found


def rehearse(paths, kit=None):
    """Each ledger copied to a scratch folder, read for update, saved, and read back there through this module, and
    compared with what it held before. The ledgers themselves are never touched."""
    kit = pathlib.Path(kit or kit_dir())
    out = []
    old_env = os.environ.get("KIT_DIR")
    with tempfile.TemporaryDirectory(prefix="kit-rehearse-") as tmp:
        scratch = pathlib.Path(tmp)
        os.environ["KIT_DIR"] = str(scratch)   # the copies' locks and notes stay in the scratch folder
        try:
            for i, p in enumerate(paths):
                p = pathlib.Path(p)
                rel = pathlib.PurePath(_rel(p, kit)).as_posix()
                ok, why = check(p, expect=None)
                if not ok:
                    out.append({"path": rel, "result": "unreadable", "why": why})
                    continue
                if why == "missing":
                    out.append({"path": rel, "result": "missing"})
                    continue
                before = json.loads(p.read_bytes().decode("utf-8-sig"))
                c = scratch / str(i) / p.name
                c.parent.mkdir(parents=True)
                shutil.copy2(p, c)
                try:
                    data = load(c, None, expect=None, desk="rehearsal", for_update=True)
                    save(c, data, desk="rehearsal")
                    after = load(c, None, expect=None, desk="rehearsal")
                    kept = previous(c).is_file()
                except LedgerError as e:
                    out.append({"path": rel, "result": "failed", "why": e.why or "failed"})
                    continue
                finally:
                    release()
                a, b = shape(before), shape(after)
                same = a == b and _canon(before) == _canon(after)
                out.append(dict(a, path=rel, result="ok" if same else "changed", previous_kept=kept,
                                **({} if same else {"after": b})))
        finally:
            if old_env is None:
                os.environ.pop("KIT_DIR", None)
            else:
                os.environ["KIT_DIR"] = old_env
    return out


def _rehearse_line(r):
    if r["result"] in ("unreadable", "failed"):
        return f"{r['path']}: can't be rehearsed: it {r['why']}"
    if r["result"] == "missing":
        return f"{r['path']}: missing (a new ledger; nothing to rehearse)"
    bits = [", ".join(f"{k} {v}" for k, v in sorted(r["records"].items())) or "no lists"]
    if r["counters"]:
        bits.append(", ".join(f"counter {k} {v}" for k, v in sorted(r["counters"].items())))
    bits.append(f"{r['links']} link{'s' if r['links'] != 1 else ''}")
    bits.append(f"{r['balance_figures']} balance figure{'s' if r['balance_figures'] != 1 else ''}")
    verdict = "ok, the same after the round trip" if r["result"] == "ok" else "CHANGED by the round trip"
    return f"{r['path']}: {verdict} ({'; '.join(bits)})"


def main(argv):
    if argv and argv[0] == "rehearse":
        rest = [a for a in argv[1:] if a not in ("--all", "--json")]
        paths = [pathlib.Path(a) for a in rest] + (discover() if "--all" in argv else [])
        if not paths:
            print("kit_ledger rehearse: name the ledgers, or --all for every one Kit has saved", file=sys.stderr)
            return 2
        got = rehearse(paths)
        if "--json" in argv:
            print(json.dumps(got, indent=1))
        else:
            for r in got:
                print(_rehearse_line(r))
            good = sum(1 for r in got if r["result"] == "ok")
            print(f"{good} of {len(got)} ledger(s) the same after a held read and save on a copy; "
                  "the ledgers themselves weren't touched.")
        return 1 if any(r["result"] not in ("ok", "missing") for r in got) else 0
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
