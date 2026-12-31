"""kit_promisestore: the table of promises, briefs/pending-commitments.md, and the log of what you decided (1.10.0). kit_commitments finds
the promises; this is the only code that writes them down.

  read_pending(kit)               [{"id", "status", "action", "role", "due", "source", "found"}] for every row that can be read
  write_pending(rows, kit)        the rows that aren't in the table yet go under it. One whose number is taken gets the next, and is told
  mark(cid, status, kit, by)      your verdict on one row; set_due(cid, day, kit, by) the day it's owed. Each is logged with who gave it
  top(kit)                        the highest number any row has, one that can't be read included
  pending_path(kit), decisions_path(kit)      the table, and the log (.install/commitments/log.jsonl, readable only by you)

What it promises:
  - every line it wasn't asked to change stays as it was, byte for byte: a note of yours, a row typed without spaces, a damaged row, and
    the file's own line ends, Windows' included
  - one change at a time among Kit's commands; and a table some other program saved after Kit read it, an editor say, isn't written over:
    Changed says so, nothing is saved, and the command can be run again. (Another program could still save in the instant between that
    look and the save. Nothing Kit does can close that.)
  - a row whose number is there twice, or that can't be read, is never changed: Unsure
  - the log is opened before the table is touched, so a verdict that can't be logged isn't made

Standard library and Kit's own parts only.
"""
import datetime as dt
import json
import os
import pathlib
import re

import kit_door
import kit_lock
import kit_save

KIT = pathlib.Path(os.environ.get("KIT_DIR", pathlib.Path.home() / "Claude/Agents/kit")).expanduser()
COLUMNS = ("id", "status", "action", "role", "due", "source", "found")
HEADER = ("# Pending commitments\n\n"
          "Promises found in your own sent mail or meeting minutes. Proposals only: confirm or drop each "
          "with Kit in a session. Confirmed ones become your to-dos; nothing is added on its own.\n\n"
          "| Id | Status | Action | Counterpart | Due | Source | Found |\n"
          "|---|---|---|---|---|---|---|\n")
NUMBERED = re.compile(r"^\s*\|?\s*(C\d+)\s*\|", re.I)      # a line that means to be a row, whether or not the rest of it can be read


class Unsure(ValueError):
    """The table can't be changed safely: the row asked for is there twice, or can't be read."""


class Changed(Unsure):
    """Another program saved the table after Kit read it. Nothing was saved over it."""


def pending_path(kit=None):
    return (pathlib.Path(kit) if kit else KIT) / "briefs/pending-commitments.md"


def decisions_path(kit=None):
    return (pathlib.Path(kit) if kit else KIT) / ".install" / "commitments" / "log.jsonl"


def _cells(line):
    """A row's seven cells, or None. A row written by hand with no spaces round its bars is a row all the same (1.9.10: it used to be
    skipped, and the next save, which wrote the table again from the rows it had read, dropped it)."""
    t = line.strip()
    if not (t.startswith("|") and t.endswith("|")):
        return None
    cells = [c.strip() for c in t[1:-1].split("|")]
    return cells if len(cells) == 7 and re.match(r"^C\d+$", cells[0]) and re.match(r"^\w+$", cells[1]) else None


def _line(r):
    return f"| {r['id']} | {r['status']} | {r['action']} | {r['role']} | {r['due']} | {r['source']} | {r['found']} |"


def _raw(kit=None):
    try:
        return pending_path(kit).read_bytes()
    except FileNotFoundError:
        return None


def _split(raw):
    """The table's lines, each with the \\r it ends in, if it has one."""
    try:
        return raw.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        raise Unsure("pending-commitments.md isn't UTF-8 text, so it can't be read; nothing was changed")


def _lines(kit=None):
    raw = _raw(kit)
    return None if raw is None else _split(raw)


def _save(lines, kit, was):
    """Put the table in place, if it's still the one that was read (WAS, its bytes; None when there was none). The bytes saved."""
    p, raw = pending_path(kit), "\n".join(lines).encode("utf-8")
    if _raw(kit) != was:
        raise Changed(f"{p.name} was changed by another program while Kit was working on it; nothing was changed. Run this again")
    kit_save.data(p, raw, 0o600)
    return raw


def _locked(kit=None):
    """One writer of the table at a time, from its read to its save (1.9.10: two changes at once each read the table, and the second
    to save put back what the first had changed)."""
    p = pending_path(kit)
    return kit_lock.held(p.with_name(p.name + ".lock"), what="the list of promises")


def _number(line):
    m = NUMBERED.match(line)
    return m.group(1).upper() if m else ""


def read_pending(kit=None):
    return [dict(zip(COLUMNS, c)) for c in map(_cells, _lines(kit) or []) if c]


def top(kit=None):
    return max([int(n[1:]) for n in map(_number, _lines(kit) or []) if n] or [0])


def write_pending(rows, kit=None):
    """Add to the table the rows it doesn't have. Every line already there stays as it is, byte for byte: a row is changed only by
    mark() and set_due(), one row at a time. A new row whose number another program took meanwhile gets the next free one, and the
    row handed in is told (its "id" changes)."""
    with _locked(kit):
        was = _raw(kit)
        lines = HEADER.split("\n") if was is None else _split(was)
        end = "\r" if lines[0].endswith("\r") else ""
        while lines and lines[-1].strip("\r") == "":
            lines.pop()
        if lines and end and not lines[-1].endswith("\r"):
            lines[-1] += end                              # the last line had no line end of its own
        have = {n: None for n in map(_number, lines) if n}      # a row that can't be read has its number all the same
        have.update({c[0]: c for c in map(_cells, lines) if c})
        last = max([int(i[1:]) for i in have] or [0])
        added = False
        for r in rows:
            if r["id"] in have:
                mine = have[r["id"]]
                if mine and mine[2] == str(r["action"]).strip():
                    continue
                last += 1
                r["id"] = f"C{last}"
            last = max(last, int(r["id"][1:]))
            have[r["id"]] = _cells(_line(r))
            lines.append(_line(r) + end)
            added = True
        if added or was is None:
            _save(lines + [""], kit, was)


def _open_log(kit):
    """The log, open to add a line to, and made readable only by you from the start: it used to be made as any file is, and closed after."""
    log = decisions_path(kit)
    kit_door.check(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    return open(os.open(str(log), os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o600), "ab", buffering=0)


def _change(cid, kit, edit, decision, by):
    """Change one row where it stands and log the decision. The other lines aren't touched. If the log can't be written the row is
    put back as it was, so the table never says what the log doesn't (1.9.10)."""
    name = pending_path(kit).name
    with _locked(kit):
        was = _raw(kit)
        lines = [] if was is None else _split(was)
        at = [i for i, ln in enumerate(lines) if _number(ln) == cid.upper()]
        if not at:
            raise KeyError(cid)
        if len(at) > 1:                                   # counted before any is read: a damaged one beside it is one of them (1.10.0)
            raise Unsure(f"{cid} is in {name} {len(at)} times; nothing was changed. Give each row a number of its own")
        mine = lines[at[0]]
        cells = _cells(mine)
        if cells is None:
            raise Unsure(f"the row for {cid} in {name} can't be read (it should have seven cells); nothing was changed")
        r = dict(zip(COLUMNS, cells))
        before = edit(r)
        lines[at[0]] = _line(r) + ("\r" if mine.endswith("\r") else "")
        try:
            log = _open_log(kit)
        except kit_door.ReadOnly:
            raise
        except OSError as e:
            raise OSError(f"the decision can't be logged ({e.strerror or e}), so {r['id']} was left as it was")
        with log:
            now = _save(lines, kit, was)
            row = json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "id": r["id"], "decision": decision(r), "was": before, "action": r["action"], "by": by}) + "\n"
            size = os.fstat(log.fileno()).st_size
            try:
                _append(log, row.encode("utf-8"))
            except OSError as e:
                try:
                    os.ftruncate(log.fileno(), size)      # no half of a line is left in it
                except OSError:
                    pass
                lines[at[0]] = mine
                try:
                    _save(lines, kit, now)
                except (Changed, OSError):
                    raise OSError(f"the decision couldn't be logged ({e.strerror or e}), and {r['id']} couldn't be put back: {name} has the change and the log doesn't")
                raise OSError(f"the decision couldn't be logged ({e.strerror or e}), so {r['id']} was put back as it was")
        return r


def _append(log, raw):
    while raw:
        raw = raw[log.write(raw):]


def set_due(cid, day, kit=None, by="the owner, in a session"):
    """Give a promise its day (DD-Mmm-YYYY in the table, as the rest are), and log it beside the verdicts."""
    def edit(r):
        before, r["due"] = r["due"], day.strftime("%d-%b-%Y")
        return before
    return _change(cid, kit, edit, lambda r: "due " + r["due"], by)


def mark(cid, status, kit=None, by="the owner, in a session"):
    """Record a verdict on a proposed commitment, and log it with who gave it (.install/commitments/log.jsonl).
    `kit-commitments mark` asks every time in a session, and Kit's unattended runs can't run it (1.8.27)."""
    if status not in ("confirmed", "dropped", "proposed"):
        raise ValueError("status is confirmed, dropped, or proposed")

    def edit(r):
        before, r["status"] = r["status"], status
        return before
    return _change(cid, kit, edit, lambda r: status, by)
