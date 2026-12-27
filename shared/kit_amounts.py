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
import json
import os
import pathlib

import kit_ledger
import kit_moves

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


def move_key(name):
    return "amounts:" + name


_NOW = set()                                              # the lists being moved in this run, on your yes (settle)


def _stays(kit, name, spec):
    """Until your yes (1.9.9): {(rows, row's name): the amounts that row still keeps itself, in the list on disk}. Those stay where
    they are; every other amount goes to the closed folder as it has since 1.9.8. None when the list can't be read, where nothing is
    taken out of a row at all."""
    if name in _NOW:
        return {}
    f = pathlib.Path(kit) / name
    raw = {}
    if f.exists():
        try:
            raw = kit_ledger.load(f, {}, desk=DESK)
        except kit_ledger.LedgerError:
            return None
    keep = {}
    for rows, key, fields, _always in spec:
        for row in (raw.get(rows) or []) if isinstance(raw, dict) else []:
            got = {x for x in fields if row.get(x) is not None} if isinstance(row, dict) else set()
            if got:
                keep[(rows, str(row.get(key)))] = got
    return keep


def part(kit, name, data):
    spec = WHERE.get(name)
    if not spec or not isinstance(data, dict):
        return data
    stays = _stays(kit, name, spec)                       # 1.9.9: an amount a row still keeps itself moves only on your yes
    if stays is None:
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
            stay = stays.get((rows, str(row.get(key))), ())
            rec = {f: row.pop(f) for f in fields if f in row and f not in stay}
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


def moves(kit, name, file):
    try:
        raw = kit_ledger.load(file, {}, desk=DESK)
    except kit_ledger.LedgerError:
        return 0                                          # the command's own read says what's wrong with it
    return carried(name, raw)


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
    if n:
        _NOW.add(name)
        try:
            save()
        finally:
            _NOW.discard(name)
        what = f"what {n} renewal{'s' if n != 1 else ''} cost{'s' if n == 1 else ''}" if name == "expiry.json" else f"{n} amount{'s' if n != 1 else ''} you're owed or were refunded"
        kit_moves.agree(kit, move_key(name), f"{what}, from {name} to money/amounts.json")   # your yes, noted with its day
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


def said(costs, owed, once=True):
    what = [x for x in ((f"what {costs} renewal{'s' if costs != 1 else ''} cost{'s' if costs == 1 else ''}" if costs else ""),
                        (f"{owed} amount{'s' if owed != 1 else ''} you're owed or were refunded" if owed else "")) if x]
    return ("Kit moved " + " and ".join(what) + " to money/amounts.json, a folder texted questions and chats can't read. The dates and names stay where they were, "
            "and every command shows the amounts as before." + (" (Said once.)" if once else ""))
