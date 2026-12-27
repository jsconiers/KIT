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
  settle(kit, name, file, save)
                            move them now, when the list on disk still carries any: how many were moved. The move is noted, so
                            you're told of it once, wherever you'll see it first
  tell(kit)                 the sentence for the moves you haven't been told of, which are told now; "" when there are none
  waiting(kit)              {"expiry.json": 3, "lent.json": 1}: those moves, left as they are
  unattended()              a scheduled run, where a line on the error stream is read by nobody: the brief says it instead

Standard library and Kit's ledger only. The file is a ledger like the others: a copy before each change, and never saved over when it
can't be read.
"""
import contextlib
import copy
import json
import os
import pathlib

import kit_ledger
import kit_save

# list of rows, the field that names a row, the fields that are amounts. For lent.json every row has these fields, None when unset.
WHERE = {"expiry.json": (("items", "name", ("cost",), False),),
         "lent.json": (("returns", "id", ("refund", "got"), True), ("owed", "id", ("amount", "got"), True))}
DESK = "kit-amounts"


def path(kit):
    return pathlib.Path(kit) / "money" / "amounts.json"


def _kept(kit, for_update=False):
    return kit_ledger.load(path(kit), {}, desk=DESK, for_update=for_update)


def join(kit, name, data):
    spec = WHERE.get(name)
    if not spec or not isinstance(data, dict):
        return data
    kept = (_kept(kit).get(name) or {}) if path(kit).exists() else {}
    for rows, key, fields, always in spec:
        mine = kept.get(rows) or {}
        for row in data.get(rows) or []:
            if not isinstance(row, dict):
                continue
            rec = mine.get(str(row.get(key))) or {}
            for f in fields:
                if row.get(f) is None and f in rec:
                    row[f] = rec[f]
                elif always:
                    row.setdefault(f, None)
    return data


def part(kit, name, data):
    spec = WHERE.get(name)
    if not spec or not isinstance(data, dict):
        return data
    out = copy.deepcopy(data)
    had = _kept(kit, for_update=True) if path(kit).exists() else {}
    now = copy.deepcopy(had)
    mine = {}
    for rows, key, fields, _always in spec:
        got = {}
        for row in out.get(rows) or []:
            if not isinstance(row, dict):
                continue
            rec = {f: row.pop(f) for f in fields if f in row}
            rec = {f: v for f, v in rec.items() if v is not None}
            if rec:
                got[str(row.get(key))] = rec
        if got:
            mine[rows] = got
    if mine:
        now[name] = mine
    else:
        now.pop(name, None)
    if now != had:
        p = path(kit)
        if not p.parent.exists():
            p.parent.mkdir(parents=True, mode=0o700 if os.name != "nt" else 0o777)
        now.setdefault("about", "What each renewal costs, and what stores and companies owe you back: kept here, behind the closed folder, by kit-expiry and kit-lent (1.9.8). "
                                "The dates and names are in expiry.json and lent.json.")
        kit_ledger.save(p, now, desk=DESK)
    return out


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


def settle(kit, name, file, save):
    """FILE is the list on disk; when its rows still carry amounts, SAVE() is asked to read and write it again, which moves them
    (part). Returns how many amounts were moved, 0 when there was nothing to do or the list can't be had."""
    try:
        raw = kit_ledger.load(file, {}, desk=DESK)
    except kit_ledger.LedgerError:
        return 0                                          # the command's own read says what's wrong with it
    n = carried(name, raw)                                # the ledger's reader hands back an object or says why not, so there's nothing else to ask
    if n:
        save()
        got = waiting(kit)
        got[name] = got.get(name, 0) + n
        with contextlib.suppress(OSError):
            _note(kit).parent.mkdir(parents=True, exist_ok=True)
            kit_save.text(_note(kit), json.dumps(got), 0o600)
    return n


def unattended():
    return bool(os.environ.get("KIT_SCHEDULED")) or ".kit." in os.environ.get("XPC_SERVICE_NAME", "")


def tell(kit):
    got = waiting(kit)
    if not got:
        return ""
    with contextlib.suppress(OSError):
        _note(kit).unlink()
    return said(got.get("expiry.json", 0), got.get("lent.json", 0))


def said(costs, owed):
    what = [x for x in ((f"what {costs} renewal{'s' if costs != 1 else ''} cost{'s' if costs == 1 else ''}" if costs else ""),
                        (f"{owed} amount{'s' if owed != 1 else ''} you're owed or were refunded" if owed else "")) if x]
    return ("Kit moved " + " and ".join(what) + " to money/amounts.json, a folder texted questions and chats can't read. The dates and names stay where they were, "
            "and every command shows the amounts as before. (Said once.)")
