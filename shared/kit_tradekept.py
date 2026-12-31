"""kit_tradekept: journal/opens.json, the open times kept beside the journals (1.10.0; it was the last part of kit_tradeopens). The only code
that writes it.

  load(journal, strict)     {"days": {day: [row]}}. STRICT is a writer's read: it holds the ledger to the end of the command, and refuses one
                            that's damaged or has a row Kit didn't write (Damaged)
  keep(journal, led, rows, where)
                            the matched rows, as they were shown, and nothing the record was unsure of
  save(journal, led)        the ledger, if nothing else has saved it since it was read (kit_ledger)
  attach(journal, days)     each trade's open, when the journal has none and the ledger does (and "open_from")

A row is {"close", "contract", "open", "from"}, with "nth", its place among trades of one contract that closed in one minute, and since
1.10.0 "mark" (kit_tradematch). 1.9.13 reads a ledger with marks as it always did, by place. Standard library and Kit's ledger only.
"""
import json
import pathlib

import kit_ledger
from kit_tradefills import clock, contract, minutes, terms
from kit_tradematch import _nth, recall

LEDGER = "opens.json"
ABOUT = "When each trade was opened, from the broker's own record (kit-tradeinsights opens). The journals are never changed; this sits beside them."


class Damaged(ValueError):
    """journal/opens.json is there and can't be read."""


def _bad_row(days):
    """Where the kept times aren't as Kit writes them, or ""."""
    for day, rows in sorted(days.items()):
        for n, r in enumerate(rows, 1):
            if not (isinstance(r, dict) and minutes(r.get("close")) is not None and minutes(r.get("open")) is not None and isinstance(r.get("contract", ""), str)
                    and isinstance(r.get("nth", 0), int) and isinstance(r.get("mark", ""), str)):
                return f"row {n} under {day} isn't an open time"
    return ""


def load(journal, strict=False):
    """The kept open times. Only a ledger that isn't there is an empty one. One that is there and can't be read is empty to a reader,
    and STRICT, which every writer asks for, refuses it: 1.9.10, since a new time saved over a damaged ledger replaced every date
    that could still have been got back from it. A writer holds the ledger from this read to the end of its command (1.10.0: two at
    once each read it, and the second to save put back what it had been before the first), and every row has to be one Kit writes."""
    f = pathlib.Path(journal) / LEDGER
    why = ""
    try:
        d = kit_ledger.load(f, {"days": {}}, desk="kit-tradeinsights", for_update=True) if strict else json.loads(f.read_text(encoding="utf-8"))
        if not (isinstance(d, dict) and isinstance(d.get("days"), dict) and all(isinstance(v, list) for v in d["days"].values())):
            raise ValueError("not the shape Kit writes")
        why = _bad_row(d["days"]) if strict else ""
        if why:
            raise ValueError(why)
    except FileNotFoundError:
        return {"days": {}}
    except (kit_ledger.LedgerBusy, kit_ledger.LedgerConflict):
        raise
    except (OSError, ValueError, kit_ledger.LedgerError) as e:
        if strict:
            raise Damaged(f"journal/{LEDGER} can't be read ({getattr(e, 'why', '') or why or type(e).__name__}), so nothing was changed. Mend it, or move it aside to start a new one; its bytes are as they were")
        return {"days": {}}
    return d


def save(journal, d):
    d["about"] = ABOUT
    kit_ledger.save(pathlib.Path(journal) / LEDGER, d, sort_keys=True, ensure_ascii=True, desk="kit-tradeinsights")


def attach(journal, days):
    led = load(journal)["days"]
    for d in days:
        kept = [r for r in led.get(d["date"].isoformat()) or [] if isinstance(r, dict)]
        nth, minute = {}, {}
        for t in sorted(d["trades"], key=lambda t: t["close"]):
            key = (clock(t["close"]), contract(t.get("contract")))
            nth[key] = nth.get(key, -1) + 1
            minute.setdefault(key[0], []).append((t, terms(t.get("contract")), nth[key]))
            if t.get("open") is not None:
                t["open_from"] = "journal"
        for close, trades in minute.items():
            recall(trades, [(r, terms(r.get("contract"))) for r in kept if r.get("close") == close])
    return days


def _keep(led, date, close, contract_text, opened, where, nth=0, mark=""):
    rows = led["days"].setdefault(date, [])
    mine = [r for r in rows if r.get("close") == close and contract(r.get("contract")) == contract(contract_text)]
    old = next((r for r in mine if mark and r.get("mark") == mark and _nth(r) == nth), None) or next((r for r in mine if _nth(r) == nth and not (mark and r.get("mark"))), None)
    if old is None:
        while any(_nth(r) == nth for r in mine):          # its place is another trade's, which was kept when the rows stood another way
            nth += 1
    new = {"close": close, "contract": contract_text, "open": opened, "from": where}
    if nth:
        new["nth"] = nth
    if mark:
        new["mark"] = mark
    if old is None:
        rows.append(new)
    else:
        old.update(new)
    rows.sort(key=lambda r: (r.get("close") or "", r.get("contract") or "", _nth(r)))


def keep(journal, led, rows, where):
    """The one writer of what was matched: ROWS, as they were shown, and nothing the record was unsure of."""
    for r in rows:
        if r["open"]:
            _keep(led, r["date"], r["close"], r["contract"], r["open"], where, r.get("nth", 0), r.get("mark", ""))
    save(journal, led)
