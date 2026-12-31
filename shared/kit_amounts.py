"""kit_amounts: what a thing costs you, and what you're owed, kept behind the closed folder (1.9.8).

Kit's money/ folder is closed to texted questions and to a chat's answers (kit_closed). The income lumps and the unused benefits have
been kept there since 1.9.7. Two kinds of amount were still outside it, in files a chat can read: what each renewal costs
(expiry.json, beside the dates) and what a store or a company owes you back (lent.json, beside the returns). The dates and the names
stay where they were; the amounts are kept in money/amounts.json and put back into each row when its own command reads the list.

  join(kit, name, data)     after NAME ("expiry.json" or "lent.json") is read: each row gets its amounts back, from money/amounts.json.
                            A row that still carries its own (a list from before 1.9.8) keeps it until the next save
  part(kit, name, data)     before NAME is written: a copy of DATA without the amounts, which are kept in money/amounts.json first.
                            Amounts of rows that are gone are dropped
  carried(name, data)       how many amounts DATA's rows still carry themselves
  moves(kit, name, file)    how many amounts the list on disk still carries, their move waiting for your yes (1.9.9); 0 when
                            nothing waits. A list from before 1.9.8 keeps its amounts where they are until you say so: 1.9.8 moved
                            them the first time any command read the list, a scheduled run included (kit_moves). An amount added
                            to a row that keeps none of its own goes to the closed folder straight away, as it has since 1.9.8
  shows(name, n, prog)      the sentence that shows the move, and how to say yes. It counts the amounts and never states one
  who(name, data)           the rows whose amounts would move, by name
  read(kit, name, load)     the list LOAD() reads, with its amounts, both from the same save (1.9.12)
  save(kit, name, data, write)
                            the list and its amounts saved as one change (1.9.10). In four steps since 1.9.12:
    plan(kit, name, data)     what each file would hold, and the version of each this command read. Writes nothing
    stage(kit, plan)          both, before and after, written down in money/.amounts-pending.json. The two files aren't touched
    commit(kit, plan, write)  the amounts, then the list, then the note goes. A file that isn't the version the plan was made from is
                              a conflict, and neither is changed
    recover(kit)              a save that was stopped: done when the list was saved, undone when it wasn't. Every read asks it first
  clashes(name, data)       rows that share a name or have none, whose amounts can't be kept by name
  sound(kit, name, data, desk)
                            DATA, when it's in the shape its command writes; a LedgerError that says what isn't, otherwise (1.10.0). A
                            list in another shape used to read as one with no amounts in it
  settle(kit, name, file, save)
                            move them now: your yes (`kit-expiry move --yes`, `kit-lent move --yes`). How many were moved
  tell(kit)                 the sentence for a move 1.9.8 made in a scheduled run and hasn't told you of; "" when there's none
  waiting(kit)              {"expiry.json": 3, "lent.json": 1}: those, left as they are
  unattended()              a scheduled run, where a line on the error stream is read by nobody

Standard library and Kit's ledger only. The file is a ledger like the others: a copy before each change, and never saved over when it
can't be read.
"""
import contextlib
import copy
import hashlib
import json
import os
import pathlib
import shutil
import sys

import kit_ledger
import kit_moves

# list of rows, the field that names a row, the fields that are amounts. For lent.json every row has these fields, None when unset.
WHERE = {"expiry.json": (("items", "name", ("cost",), False),),
         "lent.json": (("returns", "id", ("refund", "got"), True), ("owed", "id", ("amount", "got"), True))}
LISTS = {"expiry.json": ("items",), "lent.json": ("things", "returns", "owed")}      # every list of rows in the file
DESK = "kit-amounts"


def path(kit):
    return pathlib.Path(kit) / "money" / "amounts.json"


def _kept(kit):
    kept = kit_ledger.load(path(kit), {}, desk=DESK)
    for name in WHERE:
        mine = kept.get(name) or {}
        if not (isinstance(mine, dict) and all(isinstance(recs, dict) and all(isinstance(rec, dict) for rec in recs.values()) for recs in mine.values())):
            kit_ledger._fail(path(kit), f"isn't in the shape Kit writes, under {name}", DESK)
    return kept


def misshapen(name, data):
    """What's wrong with a list's shape, in words; "" when every list in it is a list of rows."""
    if not isinstance(data, dict):
        return "isn't an object"
    for rows in LISTS.get(name, ()):
        got = data.get(rows)
        if got is None:
            continue
        if not isinstance(got, list):
            return f"holds {kit_ledger._kind(got)} under \"{rows}\", where a list of rows belongs"
        n = next((i for i, row in enumerate(got, 1) if not isinstance(row, dict)), 0)
        if n:
            return f"holds {kit_ledger._kind(got[n - 1])} as row {n} of \"{rows}\", where a row's own fields belong"
    return ""


def sound(kit, name, data, desk=""):
    why = misshapen(name, data) if name in WHERE else ""
    if why:
        kit_ledger._fail(pathlib.Path(kit) / name, why, desk or "kit-" + name.split(".")[0])
    return data


def _pending(kit):
    return path(kit).with_name(".amounts-pending.json")


def _bytes(f):
    try:
        return pathlib.Path(f).read_bytes()
    except OSError:
        return None


def _turn(kit):
    """One command at a time between a list and its amounts (1.9.12). A read waits for a save to finish: 1.9.10's took the note of a
    save still going for one that had been stopped, and put the amounts back under it. Nobody takes a ledger's hold in here, so two
    desks can't wait on each other."""
    return kit_ledger.locked(path(kit).with_name("amounts"), kit=kit, desk=DESK)


def _parsed(raw):
    """What a list holds: None when it isn't there. ValueError when it can't be read."""
    return None if raw is None else json.loads(raw.decode("utf-8-sig"))


def _rows(name, data):
    """{(rows, the row's own name): the row} for a list."""
    return {(rows, str(row.get(key))): row for rows, key, _fields, _always in WHERE[name]
            for row in ((data.get(rows) or []) if isinstance(data, dict) else []) if isinstance(row, dict)}


def _fits(name, now, before, after, had, new):
    """The amounts that go with the list as it is NOW, from those kept before the save (HAD) and those it was saving (NEW). A list changed
    by hand since is neither the one before nor the one after: a row that reads as the save left it gets the new amounts, any other the old."""
    if now == after:
        return new
    out = copy.deepcopy(had or {})
    if now != before:
        here, was, then = _rows(name, now), _rows(name, before), _rows(name, after)
        for rows, k in {(r, k) for side in (had, new) for r, recs in (side or {}).items() for k in recs}:
            if here.get((rows, k)) == then.get((rows, k)) != was.get((rows, k)):
                rec = ((new or {}).get(rows) or {}).get(k)
                if rec is None:
                    out.get(rows, {}).pop(k, None)
                else:
                    out.setdefault(rows, {})[k] = rec
    return {rows: recs for rows, recs in out.items() if recs} or None


def _keep(kit, name, mine, back=False):
    """Save one list's amounts, with the other list's as they are. BACK: a file the stopped save had made goes again."""
    kept = _kept(kit)
    if mine:
        kept[name] = mine
    else:
        kept.pop(name, None)
    if back and not set(kept) - {"about"}:
        with contextlib.suppress(FileNotFoundError):
            path(kit).unlink()
        return
    _put(kit, kept)


def _drop(kit):
    with contextlib.suppress(OSError):
        _pending(kit).unlink()


def _aside(kit, name, got):
    """The note of a stopped save that couldn't be settled for certain, kept in the closed folder, and what to look at. No amount is said."""
    import kit_save
    n, f = 1, path(kit).with_name("amounts-unsettled.json")
    while f.exists():
        n += 1
        f = f.with_name(f"amounts-unsettled-{n}.json")
    kit_save.as_json(f, got, 0o600)
    had, new = got["mine"], got["now"]
    known = _rows(name, got["out"])
    known.update(_rows(name, _parsed((got["was"] or "{}").encode("utf-8"))))
    differ = sorted({(r, k) for side in (had, new) for r, recs in (side or {}).items() for k in recs if ((had or {}).get(r) or {}).get(k) != ((new or {}).get(r) or {}).get(k)})
    names = [str(known.get(x, {}).get("name") or known.get(x, {}).get("thing") or known.get(x, {}).get("what") or x[1]) for x in differ]
    print(f"kit-amounts: a save of {name} was stopped part way, and a file was changed by hand since, so Kit can't be sure which amounts belong with it. "
          f"Check what's kept for {', '.join(names)}. The amounts from before and after are both in money/{f.name}.", file=sys.stderr)


def recover(kit):
    """Settle a save of a list and its amounts that was stopped part way (1.9.10). The note stage() leaves holds both files as they
    were and as they'd be. The list is saved last, so it says which: the list as it was, and the amounts go back; the list as it
    would be, and the amounts are the new ones. Either way the next read sees one whole pair. A list that can't be read
    settles nothing: the note stays until it can (1.9.12; the note used to be dropped, and the amounts left as the stopped save had them)."""
    if _pending(kit).exists():
        with _turn(kit):
            _recover(kit)


def _recover(kit):
    if not _pending(kit).exists():
        return
    got = kit_ledger.load(_pending(kit), {}, desk=DESK)
    name = got.get("name")
    if name not in WHERE or not ("now" in got or "list" in got):
        raise kit_ledger.LedgerError(f"{DESK}: money/{_pending(kit).name} doesn't say which save it was for. Nothing was changed. Look over money/amounts.json, "
                                     "then move that note out of the folder and run this again.", path=_pending(kit), why="can't be used")
    file = pathlib.Path(kit) / name
    try:
        raw = _bytes(file)
        now = _parsed(raw)
    except ValueError:
        return
    if raw is None and file.exists():
        return
    if "now" not in got:                                  # a note 1.9.10 or 1.9.11 left: it says only what the list was
        if hashlib.sha256(raw or b"").hexdigest() == got["list"]:
            _keep(kit, name, (got.get("had") or {}).get(name), back=True)
        _drop(kit)
        return
    had, new = got["mine"], got["now"]
    before, after = _parsed(None if got["was"] is None else got["was"].encode("utf-8")), got["out"]
    kept, want = _kept(kit).get(name), _fits(name, now, before, after, had, new)
    known = kept in (had, new)                            # anything else was put there by hand since, and stays
    if not known or now not in (before, after):
        _aside(kit, name, got)
    if known and kept != want:
        _keep(kit, name, want, back=True)
    if got.get("move") and now == after:
        behind(kit, name, file, None if got["was"] is None else got["was"].encode("utf-8"))
    _drop(kit)


def clashes(name, data):
    """The rows of a list that share a name, or have none: what one costs can't be kept by name then (1.9.10: the second of two
    renewals both named Alpha took the first one's place, and both read back with its cost)."""
    out = []
    for rows, key, fields, _always in WHERE.get(name) or ():
        seen = {}
        for row in (data.get(rows) or []) if isinstance(data, dict) else []:
            if isinstance(row, dict):
                seen.setdefault(str(row.get(key)) if row.get(key) not in (None, "") else "", []).append(row)
        for k, rs in seen.items():
            if (len(rs) > 1 or not k) and any(r.get(f) is not None for r in rs for f in fields):
                out.append(k or "(a row with no name)")
    return out


def _twins(name, rows, data):
    """The names more than one row of a list has."""
    key = next(k for r, k, _f, _a in WHERE[name] if r == rows)
    seen = [str(row.get(key)) for row in data.get(rows) or [] if isinstance(row, dict) and row.get(key) not in (None, "")]
    return {k for k in seen if seen.count(k) > 1}


_TOLD = set()                                             # the shared names said already in this command


def _say_shared(name, k, kit):
    if (str(kit), name, k) in _TOLD:
        return
    _TOLD.add((str(kit), name, k))
    what = f"two renewals in {name} are both named {k}. What's kept for that name is counted once, for the first of them" if name == "expiry.json" else (
        f"two rows of {name} are both number {k}. The amount kept for that number is counted once, for the first of them")
    print(f"kit-amounts: {what}. Give each its own in the file.", file=sys.stderr)


_SEEN = {}                                                # (the Kit, the list) -> its amounts as this command last read or saved them


def join(kit, name, data):
    return read(kit, name, lambda: data)


def read(kit, name, load):
    """LOAD() reads the list; its rows get their amounts back. Both are read in one turn, so they're from the same save (1.9.12). A
    command that means to save the list takes its hold on it before this (kit_ledger.hold)."""
    if not path(kit).parent.exists():
        return _join(kit, name, sound(kit, name, load()))
    with _turn(kit):
        _recover(kit)
        return _join(kit, name, sound(kit, name, load()))


def _join(kit, name, data):
    spec = WHERE.get(name)
    if not spec or not isinstance(data, dict):
        return data
    kept = _kept(kit).get(name)
    _SEEN[(str(kit), name)] = copy.deepcopy(kept)
    kept = kept or {}
    for rows, key, fields, always in spec:
        mine, had = kept.get(rows) or {}, set()
        twins = _twins(name, rows, data)
        for row in data.get(rows) or []:
            if not isinstance(row, dict):
                continue
            k = str(row.get(key))
            rec = {} if k in had else mine.get(k) or {}   # 1.10.0: a second row of that name has no cost here; it used to be given the first one's
            if rec and k in twins and any(row.get(f) is not None for f in rec):
                rec = {}                                  # this one has its own in the list, so what's kept is another's
            if rec and k in twins:
                had.add(k)
                _say_shared(name, k, kit)
            for f in fields:
                if row.get(f) is None and f in rec:
                    row[f] = rec[f]
                elif always:
                    row.setdefault(f, None)
    return data


def move_key(name):
    return "amounts:" + name


_NOW = set()                                              # the lists being moved in this run, on your yes (settle)


def _stays(kit, name, spec):
    """Until your yes (1.9.9): {(rows, row's name): the amounts that row still keeps itself, in the list on disk, a set for each row of
    that name}. Those stay where they are; every other amount goes to the closed folder as it has since 1.9.8. A list that can't be read
    now stops the save (1.10.0): it was saved with every amount in it, where a texted question could read them."""
    if name in _NOW:
        return {}
    f = pathlib.Path(kit) / name
    raw = {}
    if f.exists():                                        # read plainly: the ledger's reader would note this read as the one the save is checked against (1.9.10)
        try:
            raw = json.loads(f.read_bytes().decode("utf-8-sig"))
        except (OSError, ValueError) as e:
            raise _unsure(name, f, e)
        sound(kit, name, raw)
    keep = {}
    for rows, key, fields, _always in spec:
        for row in raw.get(rows) or []:
            keep.setdefault((rows, str(row.get(key))), []).append({x: row[x] for x in fields if row.get(x) is not None})
    return keep


def _unsure(name, f, e):
    return kit_ledger.LedgerError(f"{DESK}: {name} couldn't be read again before the save ({getattr(e, 'strerror', None) or type(e).__name__}), so Kit can't tell which amounts belong "
                                  "in the closed folder. Nothing was changed. Run this again.", path=f, why="can't be read")


def _staying(there, nth, row, fields):
    """The amounts of the NTH row of its name that stay in the list: the ones that row has there itself. With two rows of one name, one
    of which may have been taken out since, an amount that's there word for word stays too."""
    if len(there) < 2:
        return set(there[0]) if there and not nth else set()
    own = there[nth] if nth < len(there) else {}
    return {f for f in fields if f in own or any(f in t and t[f] == row.get(f) for t in there)}


def _split(kit, name, data):
    """(the list without the amounts that go behind the closed folder, the amounts as kept now, as they'd be kept). None when
    nothing may be taken out."""
    spec = WHERE.get(name)
    if not spec or not isinstance(data, dict):
        return None
    stays = _stays(kit, name, spec)                       # 1.9.9: an amount a row still keeps itself moves only on your yes
    out = copy.deepcopy(data)
    had = _kept(kit)
    now = copy.deepcopy(had)
    mine = {}
    for rows, key, fields, _always in spec:
        got, nth = {}, {}
        for row in out.get(rows) or []:
            if not isinstance(row, dict) or row.get(key) in (None, ""):
                continue                                  # a row with no name keeps its own
            k = str(row.get(key))
            nth[k] = nth.get(k, -1) + 1
            stay = _staying(stays.get((rows, k), []), nth[k], row, fields)
            rec = {f: row.pop(f) for f in fields if f in row and f not in stay}
            rec = {f: v for f, v in rec.items() if v is not None}
            if rec and k in got:                          # 1.10.0: only one amount can be kept for a name, and neither goes in the open list
                raise kit_ledger.LedgerError(f"{DESK}: {name} has more than one row for {k}, each with an amount of its own to keep, and an amount is kept by that name. "
                                             "Nothing was changed. Give each its own in the file first.", path=pathlib.Path(kit) / name, why="has a name twice")
            if rec:
                got[k] = rec
        if got:
            mine[rows] = got
    if mine:
        now[name] = mine
    else:
        now.pop(name, None)
    return out, had, now


def _put(kit, now):
    p = path(kit)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, mode=0o700 if os.name != "nt" else 0o777)
    now.setdefault("about", "What each renewal costs, and what stores and companies owe you back: kept here, behind the closed folder, by kit-expiry and kit-lent (1.9.8). "
                            "The dates and names are in expiry.json and lent.json.")
    kit_ledger.save(p, now, desk=DESK)


def part(kit, name, data):
    got = _split(kit, name, data)
    if got is None:
        return data
    out, had, now = got
    if now != had:
        _put(kit, now)
    return out


def plan(kit, name, data):
    """What saving DATA would leave in each file, and the versions it was made from: the list's and its amounts' as this command read
    them. None when nothing may be taken out of the list. Writes nothing."""
    got = _split(kit, name, data)
    if got is None:
        return None
    out, had, now = got
    file, mine = pathlib.Path(kit) / name, had.get(name)
    raw = _bytes(file)
    if raw is None and file.exists():
        raise _unsure(name, file, OSError())
    return {"name": name, "out": json.loads(json.dumps(out)), "was": None if raw is None else raw.decode("utf-8"), "mine": mine, "now": now.get(name),
            "had": had, "move": name in _NOW, "versions": {"list": kit_ledger.version(file), "amounts": _SEEN.get((str(kit), name), mine)}}


def _pairs(p):
    """True when a plan changes both files: only then can a stop fall between them. A move is always one (1.10.0): made a second time,
    with the same amounts kept already, it changed only the list, and the copy beside it was left with every amount in it."""
    return (p["move"] or p["mine"] != p["now"]) and _parsed(None if p["was"] is None else p["was"].encode("utf-8")) != p["out"]


def stage(kit, p):
    """Write the plan down, in the closed folder, readable only by you: both files as they are and as they'd be."""
    if not path(kit).parent.exists():
        path(kit).parent.mkdir(parents=True, mode=0o700 if os.name != "nt" else 0o777)
    note = _pending(kit)
    if note.exists():
        raise kit_ledger.LedgerError(f"{DESK}: the last save of a list and its amounts was stopped part way, and can't be settled while that list can't be read. "
                                     "Nothing was changed. `kit-expiry list` and `kit-lent list` say which it is.", path=note, why="still waits")
    kit_ledger.load(note, {}, desk=DESK)                  # so the ledger's own check knows there was none
    row = {k: v for k, v in p.items() if k != "versions"}
    row["list"] = hashlib.sha256((p["was"] or "").encode("utf-8")).hexdigest()      # with "had", what 1.9.10 and 1.9.11 go by, after a step back to one
    kit_ledger.write_text(note, json.dumps(row), mode=0o600, keep_previous=False, desk=DESK)


def commit(kit, p, write):
    """Save the pair: the amounts, then WRITE(the list without them), then the note goes. If either file has moved on from the version
    the plan was made from, that's a conflict and neither is changed. If a save fails, the pair is put back as it was."""
    name, file = p["name"], pathlib.Path(kit) / p["name"]
    moved = file if kit_ledger.on_disk(file) != p["versions"]["list"] else path(kit) if _kept(kit).get(name) != p["versions"]["amounts"] else None
    if moved is not None:
        _drop(kit)                                        # nothing was saved yet, so there's nothing to settle
        raise kit_ledger.conflict(moved, DESK if moved == path(kit) else "")
    if not _pairs(p):
        done = write(p["out"])
        if p["mine"] != p["now"]:
            _keep(kit, name, p["now"])
    else:
        try:
            _keep(kit, name, p["now"])
            done = write(p["out"])
        except BaseException:
            with contextlib.suppress(OSError, kit_ledger.LedgerError):      # what can't be put back now is, at the next read
                _recover(kit)
            raise
        if p["move"]:
            behind(kit, name, file, None if p["was"] is None else p["was"].encode("utf-8"))
        _drop(kit)
    _SEEN[(str(kit), name)] = copy.deepcopy(p["now"])
    return done


def save(kit, name, data, write):
    """Save a list and its amounts as one change (1.9.10): plan, stage, commit, in one turn. WRITE(list without amounts) saves the list."""
    with _turn(kit):
        if path(kit).parent.exists():
            _recover(kit)
        p = plan(kit, name, data)
        if p is None:
            return write(data)
        if _pairs(p):
            stage(kit, p)
        return commit(kit, p, write)


def carried(name, data):
    n = 0
    for rows, _key, fields, _always in WHERE.get(name) or ():
        n += sum(1 for row in (data.get(rows) or []) if isinstance(row, dict) for f in fields if row.get(f) is not None)
    return n


def _note(kit):
    return pathlib.Path(kit) / ".install" / "state" / "amounts-moved.json"


def waiting(kit):
    try:
        got = json.loads(_note(kit).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: int(v) for k, v in got.items() if k in WHERE and isinstance(v, int) and v > 0} if isinstance(got, dict) else {}


def moves(kit, name, file):
    try:
        raw = kit_ledger.load(file, {}, desk=DESK)
    except kit_ledger.LedgerError:
        return 0                                          # the command's own read says what's wrong with it
    return carried(name, raw)


def unread(kit, name):
    """True when the list is there and can't be read, so nobody can say whether anything in it waits (1.9.10)."""
    f = pathlib.Path(kit) / name
    if not f.exists():
        return False
    try:
        return bool(misshapen(name, json.loads(f.read_bytes().decode("utf-8-sig"))))
    except (OSError, ValueError):
        return True


def who(name, data):
    out = []
    for rows, _key, fields, _always in WHERE.get(name) or ():
        for row in (data.get(rows) or []) if isinstance(data, dict) else []:
            if isinstance(row, dict) and any(row.get(f) is not None for f in fields):
                out.append(str(row.get("name") or row.get("thing") or row.get("what") or row.get("id") or "?"))
    return out


def shows(name, n, prog):
    what = (f"What {n} renewal{'s' if n != 1 else ''} cost{'s' if n == 1 else ''} is" if name == "expiry.json"
            else f"{n} amount{'s' if n != 1 else ''} you're owed or were refunded {'is' if n == 1 else 'are'}")
    return (f"{what} still kept in {name}, beside the names and dates, where a texted question or a chat can read {'it' if n == 1 or name == 'expiry.json' else 'them'}. "
            f"Kit keeps amounts in money/amounts.json now, a closed folder. Nothing was moved: `{prog} move` shows which, and `{prog} move --yes` moves them. "
            "Until then they stay where they are, and everything works as before.")


def waiting_moves(kit):
    """[{"key", "n", "shows", "yes"}]: the lists whose amounts still wait to be moved, for kit-update --moves."""
    out = []
    for name, prog in (("expiry.json", "kit-expiry"), ("lent.json", "kit-lent")):
        f = pathlib.Path(kit) / name
        if unread(kit, name):
            out.append({"key": move_key(name), "n": None, "shows": f"{name} can't be read, so Kit can't say whether an amount in it waits to be moved. `{prog} list` says what's wrong with it.", "yes": ""})
            continue
        n = moves(kit, name, f) if f.exists() else 0
        if n:
            out.append({"key": move_key(name), "n": n, "shows": shows(name, n, prog), "yes": f"{prog} move --yes"})
    return out


def brief_line(kit, name, file, prog):
    """The same, for a brief: said once a week while it waits (kit_moves.due), "" otherwise. A brief never moves anything."""
    n = moves(kit, name, file) if pathlib.Path(file).exists() else 0
    if n and kit_moves.due(kit, move_key(name), "brief"):
        return shows(name, n, prog)
    return ""


def settle(kit, name, file, save):
    """Your yes: FILE is the list on disk; SAVE() is asked to read and write it again, which moves the amounts its rows still carry
    (part). Returns how many were moved, 0 when there was nothing to move or the list can't be had."""
    try:
        raw = kit_ledger.load(file, {}, desk=DESK)
    except kit_ledger.LedgerError:
        return 0
    n = carried(name, raw)                                # the ledger's reader hands back an object or says why not, so there's nothing else to ask
    if n and (misshapen(name, raw) or clashes(name, raw)):
        return 0
    if n:
        _NOW.add(name)
        try:
            save()
        finally:
            _NOW.discard(name)
        what = f"what {n} renewal{'s' if n != 1 else ''} cost{'s' if n == 1 else ''}" if name == "expiry.json" else f"{n} amount{'s' if n != 1 else ''} you're owed or were refunded"
        kit_moves.agree(kit, move_key(name), f"{what}, from {name} to money/amounts.json")   # your yes, noted with its day
    return n


def behind(kit, name, file, was):
    """The list as it was before its amounts moved goes behind the closed folder too (money/NAME.before-move), and the copy the
    ledger keeps beside the list (NAME.prev) becomes the list as it is now: 1.9.10, since that copy still held every amount where a
    texted question or a chat could read it. Part of the save since 1.9.12: a move stopped before this used to leave that copy for good."""
    if was is None:
        return
    import kit_save
    kit_save.data(path(kit).with_name(name + ".before-move"), was, 0o600)
    prev = kit_ledger.previous(file)
    if prev.exists():
        try:
            shutil.copy2(str(file), str(prev))
        except OSError:                                   # 1.10.0: a copy that can't be brought up to date is taken away, or said
            try:
                prev.unlink()
            except OSError:
                print(f"kit-amounts: {prev.name} still holds the amounts, where a texted question or a chat can read them, and Kit can't change it. Delete it by hand.", file=sys.stderr)
    for half in pathlib.Path(file).parent.glob(f".{prev.name}.*.tmp"):        # that copy, half made when an earlier try was stopped
        with contextlib.suppress(OSError):
            half.unlink()


def unattended():
    return bool(os.environ.get("KIT_SCHEDULED")) or ".kit." in os.environ.get("XPC_SERVICE_NAME", "")


def tell(kit):
    got = waiting(kit)
    if not got:
        return ""
    with contextlib.suppress(OSError):
        _note(kit).unlink()
    return said(got.get("expiry.json", 0), got.get("lent.json", 0))


def said(costs, owed, once=True):
    what = [x for x in ((f"what {costs} renewal{'s' if costs != 1 else ''} cost{'s' if costs == 1 else ''}" if costs else ""),
                        (f"{owed} amount{'s' if owed != 1 else ''} you're owed or were refunded" if owed else "")) if x]
    return ("Kit moved " + " and ".join(what) + " to money/amounts.json, a folder texted questions and chats can't read. The dates and names stay where they were, "
            "and every command shows the amounts as before." + (" (Said once.)" if once else ""))
