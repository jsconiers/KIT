"""kit_read: reading a file says what happened (1.9.7).

185 files read JSON with their own few lines, and most ended "except (OSError, ValueError): return {}": a record that was damaged
(cut short, edited by hand, not text any more) looked exactly like one that was never written. The check after an update then found
nothing to check, a hook that runs on its own ran with the rest again, and the next save wrote a fresh record over the only copy of
the damaged one. One reader says which it was:

  json_file(path, default=None, expect=dict)   a Read: .data (the file's, or a fresh copy of DEFAULT), .state ("fine", "missing" or
                                          "unreadable"), .why (in words, when unreadable; never the file's contents), .path. It's true
                                          when the file was read. EXPECT is the kind of value it must hold (None: any)
  jsonl(path)                             the same for a file of one JSON record a line: .data is the rows, .skipped how many lines
                                          weren't a record. Unreadable when it can't be opened, or has lines and none of them is one
  text_file(path, default="")             the same for text
  data(path, default=None, expect=dict, what="", kit=None, quiet=False)
                                          for a reader that goes on either way: the data, and when the file is unreadable it's noted
                                          for kit doctor (its path, why, since when) and said once on the error stream, with WHAT it
                                          means here ("so every hook runs with the rest"). A file that reads again clears its note
  keep(path, kit=None)                    before a new record is saved where a damaged one is: the damaged file is kept beside it as
                                          NAME.unreadable (one back), out of Kit's history, and its path is returned; None when the
                                          file is fine or missing
  problems(kit=None)                      what's noted and still can't be read: [{"path", "why", "since"}]
  noted(kit), note_path(path, why, desk, kit), forget_path(path, kit)
                                          the list itself (.install/logs/ledger-problems.json), which the desks' ledgers use too

Nothing here changes a file except keep(). Standard library only.
"""
import copy
import json
import os
import pathlib
import sys

FINE, MISSING, UNREADABLE = "fine", "missing", "unreadable"
_SAID = set()


class Read:
    """What reading a file gave: .data, .state, .why, .path, and .skipped for a file of lines."""
    __slots__ = ("data", "state", "why", "path", "skipped")

    def __init__(self, data, state, why="", path="", skipped=0):
        self.data, self.state, self.why, self.path, self.skipped = data, state, why, str(path), skipped

    fine = property(lambda self: self.state == FINE)
    missing = property(lambda self: self.state == MISSING)
    unreadable = property(lambda self: self.state == UNREADABLE)

    def __bool__(self):
        return self.state == FINE

    def __iter__(self):
        return iter((self.data, self.state, self.why))

    def __repr__(self):
        return f"Read({self.state}{', ' + self.why if self.why else ''})"


def _kind(v):
    return {dict: "a record", list: "a list", str: "text", int: "a number", float: "a number", bool: "yes or no", type(None): "nothing"}.get(type(v), type(v).__name__)


def _raw(path):
    """(bytes, "") or (None, state, why)."""
    try:
        with open(path, "rb") as f:
            return f.read(), FINE, ""
    except FileNotFoundError:
        return None, MISSING, ""
    except IsADirectoryError:
        return None, UNREADABLE, "it's a folder, not a file"
    except PermissionError:
        return None, UNREADABLE, "this account isn't allowed to open it"
    except OSError as e:
        return None, UNREADABLE, f"it can't be opened ({type(e).__name__})"


def _text(raw):
    try:
        return raw.decode("utf-8-sig"), ""
    except UnicodeDecodeError:
        return None, "it isn't text (not UTF-8)"


def json_file(path, default=None, expect=dict):
    raw, state, why = _raw(path)
    if raw is None:
        return Read(copy.deepcopy(default), state, why, path)
    text, why = _text(raw)
    if text is None:
        return Read(copy.deepcopy(default), UNREADABLE, why, path)
    if not text.strip():
        return Read(copy.deepcopy(default), UNREADABLE, "it's empty", path)
    try:
        got = json.loads(text)
    except ValueError as e:
        at = f", line {e.lineno}" if getattr(e, "lineno", 0) else ""
        return Read(copy.deepcopy(default), UNREADABLE, f"it isn't whole JSON (it breaks off or was changed by hand{at})", path)
    if expect is not None and not isinstance(got, expect):
        want = _kind(expect() if isinstance(expect, type) else expect[0]())
        return Read(copy.deepcopy(default), UNREADABLE, f"it holds {_kind(got)} where {want} belongs", path)
    return Read(got, FINE, "", path)


def jsonl(path):
    raw, state, why = _raw(path)
    if raw is None:
        return Read([], state, why, path)
    text, why = _text(raw)
    if text is None:
        return Read([], UNREADABLE, why, path)
    rows, bad = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if isinstance(row, dict):
            rows.append(row)
        else:
            bad += 1
    if bad and not rows:
        return Read([], UNREADABLE, f"none of its {bad} line{'s' if bad != 1 else ''} is a record", path, bad)
    return Read(rows, FINE, "", path, bad)


def text_file(path, default=""):
    raw, state, why = _raw(path)
    if raw is None:
        return Read(default, state, why, path)
    text, why = _text(raw)
    return Read(default, UNREADABLE, why, path) if text is None else Read(text, FINE, "", path)


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def _name(path, kit=None):
    try:
        return pathlib.Path(os.path.abspath(str(path))).relative_to(pathlib.Path(os.path.abspath(str(_kit(kit))))).as_posix()
    except ValueError:
        return str(path)


# ------------------------------------------------------------------ the list of files Kit couldn't read
NOTED = ".install/logs/ledger-problems.json"    # its name is from when only the desks' ledgers were on it


def noted_file(kit=None):
    return _kit(kit) / NOTED


def noted(kit=None):
    """{path within Kit's folder: {"why", "desk", "since"}}."""
    r = json_file(noted_file(kit), {})
    return r.data if isinstance(r.data, dict) else {}


def keep_noted(rows, kit=None):
    f = noted_file(kit)
    try:
        if not rows:
            if f.exists():
                f.unlink()
            return
        import kit_save
        kit_save.as_json(f, rows)
    except OSError:                           # quiet: the list is a convenience for kit doctor; the error itself already stopped the command
        pass


def _rel(path, kit=None):
    try:
        return str(pathlib.Path(path).resolve().relative_to(_kit(kit).resolve()))
    except (ValueError, OSError):
        return str(path)


def note_path(path, why, desk="", kit=None):
    """A file Kit couldn't read: its path, why, and since when; never its contents."""
    import datetime as dt
    rows = noted(kit)
    key = _rel(path, kit)
    rows[key] = {"why": why, "desk": desk, "since": (rows.get(key) or {}).get("since") or dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    keep_noted(rows, kit)


def forget_path(path, kit=None):
    if not noted_file(kit).exists():
        return
    rows = noted(kit)
    if rows.pop(_rel(path, kit), None) is not None:
        keep_noted(rows, kit)


def note(read, kit=None):
    """An unreadable file goes on kit doctor's list; one that reads again comes off it. The list is the one the desks' ledgers use."""
    if read.unreadable:
        note_path(read.path, read.why, "", kit)
    elif read.fine:
        forget_path(read.path, kit)


def data(path, default=None, expect=dict, what="", kit=None, quiet=False):
    r = json_file(path, default, expect)
    note(r, kit)
    if r.unreadable and not quiet and str(path) not in _SAID:
        _SAID.add(str(path))
        print(f"Kit couldn't read {_name(path, kit)}: {r.why}" + (f", {what}" if what else "") + ". The file is left as it is; kit doctor lists it until it reads again.", file=sys.stderr)
    return r.data


def keep(path, kit=None, expect=dict):
    path = pathlib.Path(path)
    if not json_file(path, expect=expect).unreadable or not path.is_file():      # a list where a record belongs is read as damaged, so it's kept as damaged (1.10)
        return None
    aside = path.with_name(path.name + ".unreadable")
    try:
        import kit_save
        kit_save.data(aside, path.read_bytes(), 0o600)
        ignore = path.parent / ".gitignore"                  # the copy stays out of the Kit folder's history, as a ledger's .prev does
        if not ignore.exists():
            kit_save.text(ignore, "*.prev\n*.unreadable\n")
        elif "*.unreadable" not in ignore.read_text(encoding="utf-8", errors="replace").split() and "*" not in ignore.read_text(encoding="utf-8", errors="replace").split():
            with open(ignore, "a", encoding="utf-8") as f:
                f.write(("" if ignore.read_bytes()[-1:] in (b"", b"\n") else "\n") + "*.unreadable\n")
    except OSError:
        return None
    return aside


def problems(kit=None):
    """What's noted and still can't be read: [{"path", "why", "since"}]. One that reads again comes off the list."""
    rows, out, changed = noted(kit), [], False
    for rel, info in sorted(rows.items()):
        p = pathlib.Path(rel)
        r = json_file(p if p.is_absolute() else _kit(kit) / p, expect=None)
        if not r.unreadable:
            rows.pop(rel)
            changed = True
            continue
        out.append({"path": rel, "why": r.why, "since": (info or {}).get("since", "")})
    if changed:
        keep_noted(rows, kit)
    return out
