"""kit_tradesteps: the orders that didn't fill, kept (kit-tradeinsights steps; 1.10.2): cancelled, replaced, rejected, and expired orders out of
the broker's own record you saved, apart from the fills, so a review can see the steps before one. Personal, and read only at the broker's
end: Kit reads a file, and places, changes, and cancels no orders.

  kit-tradeinsights steps from FILE [--write] [--json]
        FILE is the broker's orders (JSON as it gives them, or CSV with a State or Status column). Each fill is shown with the orders of the
        same contract, opening or closing alike, placed before it that day; --write keeps them in journal/orders.json, beside the journals
  kit-tradeinsights steps [DAY] [--json]
        the ones kept: a day's, or a count for each day

  orders(path)     {"undone": [row], "fills": [row], "unread": n, "stateless": n}
  lead(got)        each undone row given "before": the time of the fill it came before, or "", and "linked": whether the record itself says
                   the one took the other's place, or Kit only goes by the contract and the clock

An order is matched to the next fill of its contract that wasn't filled yet when it was placed. That says what came first, and not why.
Standard library and Kit's ledger only.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib

import kit_day
import kit_ledger
from kit_tradefills import _effect, _norm, _qty, clock, eastern, same, terms, undone

LEDGER = "orders.json"
ABOUT = "Orders that didn't fill, from the broker's own record (kit-tradeinsights steps). The journals are never changed; this sits beside them."
PLACED = ("createdat", "submittedat", "placedat", "placed", "ordertime", "timeplaced", "entered", "created", "submitted", "orderdate", "date", "time")
ENDED = ("canceledat", "cancelledat", "replacedat", "expiredat", "failedat", "endedat", "lasttransactionat", "updatedat", "closedat")
FILLED = ("filledat", "executedat", "timefilled", "filledtime", "executiontime", "lasttransactionat", "updatedat")


def _first(r, names):
    return next((r[n] for n in names if str(r.get(n) or "").strip()), "")


def _price(v):
    try:
        return float(str(v).replace("$", "").replace(",", ""))
    except ValueError:
        return None


def _flat(o):
    return {_norm(k): v for k, v in o.items() if not isinstance(v, (dict, list))}


def _raw(path):
    """[(the order's own fields, its leg's)] from the file."""
    text = pathlib.Path(path).expanduser().read_text(encoding="utf-8-sig", errors="replace")
    if text.lstrip()[:1] not in "[{":
        rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
        head = [_norm(h) for h in (rows or [[]])[0]]
        return [(r, r, []) for r in (dict(zip(head, x)) for x in rows[1:])]
    doc = json.loads(text)
    rows = doc if isinstance(doc, list) else next((doc[k] for k in ("results", "orders", "data", "items") if isinstance(doc.get(k), list)), []) if isinstance(doc, dict) else []
    out = []
    for o in (o for o in rows if isinstance(o, dict)):
        legs = [g for g in o["legs"] if isinstance(g, dict)] if isinstance(o.get("legs"), list) else []
        out += [(_flat(o), _flat(g), [e for e in g.get("executions") or [] if isinstance(e, dict)]) for g in legs] or [(_flat(o), _flat(o), [])]
    return out


def orders(path):
    out = {"undone": [], "fills": [], "unread": 0, "stateless": 0}
    for n, (o, g, runs) in enumerate(_raw(path)):
        get = lambda *names: _first(g, names) or _first(o, names)  # noqa: E731,B023
        state = _first(o, ("state", "status", "orderstatus")) or _first(g, ("state", "status"))
        if not state:
            out["stateless"] += 1
            continue
        end = undone(state)
        filled = sum(_qty(e.get("quantity")) or 0 for e in runs) or _qty(get("filledquantity", "filledqty", "processedquantity", "cumulativequantity")) or 0
        if not end and "fill" not in str(state).lower():
            continue                                      # still working, or a state that says neither
        day = eastern(get("date", "orderdate"))
        day = day[0] if day else kit_day.whole(get("date", "orderdate"))
        what = terms(" ".join(str(x) for x in (get("contract", "symbol", "instrument", "description", "name", "longstrategycode"),)), get("strike", "strikeprice"), get("optiontype", "callput", "right"),
                     get("chainsymbol", "underlyingsymbol", "underlying", "symbol"), get("expirationdate", "expiration", "expiry"))
        placed, ended = eastern(_first(o, PLACED), day), eastern(_first(o, ENDED), day)
        effect = _effect(get("positioneffect", "effect", "openclose", "positionintent", "action", "side", "description"))
        row = {"id": str(_first(o, ("id", "orderid", "ordernumber"))), "to": str(_first(o, ("replacedby", "replacedbyid", "replacementorderid"))), "of": str(_first(o, ("replaces", "replacesid", "originalorderid"))),
               "effect": effect, "qty": _qty(get("quantity", "qty", "contracts", "size")), "price": _price(_first(o, ("price", "limitprice", "limit"))), "filled": filled, "what": what, "row": n}
        times = sorted(x for x in (eastern(e.get("timestamp")) for e in runs) if x)
        at = (times[0] if times else eastern(_first(o, FILLED), day)) if filled or not end else None
        if not (placed or at) or not effect or not what["strike"]:
            out["unread"] += 1
            continue
        if at and (filled or not end):
            out["fills"].append(dict(row, date=at[0], at=at[1]))
        if end:
            p = placed or at
            out["undone"].append(dict(row, state=end, date=p[0], at=p[1], ended=ended[1] if ended and ended[0] == p[0] else None))
    return out


def lead(got):
    fills = sorted(got["fills"], key=lambda f: (f["date"], f["at"]))
    ids = {f["id"]: f for f in fills if f["id"]}
    mine = {r["id"]: r for r in got["undone"] if r["id"]}
    for r in got["undone"]:
        x, seen = r, set()
        hit = None
        while x and id(x) not in seen and not hit:        # the order that took its place, and the one that took that one's
            seen.add(id(x))
            to = x["to"] or next((y["id"] for y in got["fills"] + got["undone"] if x["id"] and y["of"] == x["id"]), "")
            hit, x = ids.get(to), mine.get(to)
        r["linked"] = bool(hit)
        hit = hit or next((f for f in fills if f["date"] == r["date"] and f["at"] >= r["at"] and f["effect"] == r["effect"] and same(f["what"], r["what"]) and f["row"] != r["row"]), None)
        r["before"] = clock(hit["at"]) if hit else ""
        r["paid"] = hit["price"] if hit else None
    return got


def _named(w):
    return " ".join(x for x in (w.get("symbol"), "{1:02d}/{2:02d}".format(*w["expiry"]) if w.get("expiry") else "", w["strike"] + w["side"]) if x)


def _kept(rows):
    """ROWS as they're kept: no order number, only a short mark made from it, so one saved file read twice adds nothing."""
    out, nth = {}, {}
    for r in sorted(rows, key=lambda r: (r["date"], r["at"])):
        x = {"placed": clock(r["at"]), "ended": clock(r["ended"]) if r["ended"] is not None else "", "state": r["state"], "effect": r["effect"], "contract": _named(r["what"]), "qty": r["qty"], "price": r["price"],
             "filled": r["filled"], "before": r["before"], "linked": r["linked"], "fill_price": r["paid"]}
        k = (r["date"], r["id"]) if r["id"] else (r["date"], x["placed"], x["state"], x["effect"], x["contract"], x["qty"], x["price"])
        nth[k] = nth.get(k, -1) + 1
        x["mark"] = hashlib.sha256(json.dumps([str(k), x["contract"], nth[k]]).encode("utf-8")).hexdigest()[:12]
        out.setdefault(r["date"].isoformat(), []).append(x)
    return out


def _line(r):
    n = f"{r['qty']:g} at " if r.get("qty") else ""
    return (f"{r['placed']} {r['effect']} {r['contract']}, {n}" + (f"{r['price']:.2f}" if r.get("price") is not None else "no price given") + f": {r['state']}" + (f" at {r['ended']}" if r.get("ended") else "")
            + (f", after {r['filled']:g} filled" if r.get("filled") else ""))


def show(day, rows, kd):
    out, by = [f"{kd.fmt(dt.date.fromisoformat(day))}:"], {}
    for r in rows:
        by.setdefault((r["before"], r["contract"], r["effect"]) if r["before"] else ("", "", ""), []).append(r)
    for (at, what, effect), rs in sorted(by.items(), key=lambda kv: kv[0] if kv[0][0] else ("99",)):
        p = rs[0].get("fill_price")
        out.append(f"  Before the {at} fill to {effect} {what}" + (f" at {p:.2f}" if p is not None else "") + ":" if at else "  With no fill of that contract after them that day:")
        out += ["    " + _line(r) + ("" if not at or r["linked"] else "  (by the contract and the clock: the record doesn't link them)") for r in rs]
    return out


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    argv = list(argv)
    as_json, write = desk.flag(argv, "--json"), desk.flag(argv, "--write")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    path, fresh = ti.JOURNAL / LEDGER, {"about": ABOUT, "days": {}}
    if argv[:1] != ["from"]:
        if len(argv) > 1 or write:
            raise desk.Fail("kit-tradeinsights steps [DAY] | steps from FILE [--write]")
        days = desk.load(path, "kit-tradeinsights", fresh)["days"]
        if argv:
            day = desk.day_of(argv[0], past=True).isoformat()
            days = {day: days[day]} if day in days else {}
            if not days:
                print(f"Nothing is kept for {kd.fmt(dt.date.fromisoformat(day))}. That's no sign there were none: only a file you've read with --write is kept.")
                return 0
        if as_json:
            print(json.dumps(days, indent=1))
        elif not days:
            print("No unfilled orders are kept yet: kit-tradeinsights steps from FILE --write, with the broker's orders saved as a file.")
        elif argv:
            print("\n".join(show(day, days[day], kd)))
        else:
            for d, rows in sorted(days.items()):
                n = {}
                for r in rows:
                    n[r["state"]] = n.get(r["state"], 0) + 1
                print(f"{kd.fmt(dt.date.fromisoformat(d))}: " + ", ".join(f"{v} {k}" for k, v in sorted(n.items())) + f"; {sum(1 for r in rows if r['before'])} came before a fill")
            print("(kit-tradeinsights steps DAY shows one day's.)")
        return 0
    if len(argv) != 2:
        raise desk.Fail("kit-tradeinsights steps from FILE [--write] [--json]")
    f = pathlib.Path(argv[1]).expanduser()
    if not f.is_file():
        raise desk.Fail(f"no file {argv[1]}")
    try:
        got = lead(orders(f))
    except (ValueError, csv.Error, OSError) as e:
        raise desk.Fail(f"can't read {f.name} as the broker's record ({type(e).__name__}): a CSV with a header row, or the broker's own JSON")
    days = _kept(got["undone"])
    new = 0
    if write and days:
        with kit_ledger.edit(path, fresh, desk="kit-tradeinsights") as d:
            if not isinstance(d.get("days"), dict):
                raise desk.Fail(f"journal/{LEDGER} isn't the shape Kit writes, so nothing was changed")
            for day, rows in days.items():
                old = {r.get("mark"): r for r in d["days"].get(day, [])}
                new += sum(1 for r in rows if r["mark"] not in old)
                for r in rows:                            # a later file may hold the fill an earlier one broke off before
                    old[r["mark"]] = r if r["before"] or r["mark"] not in old else old[r["mark"]]
                d["days"][day] = sorted(old.values(), key=lambda r: (r["placed"], r["mark"]))
    if as_json:
        print(json.dumps({"file": f.name, "days": days, "fills": len(got["fills"]), "unread_rows": got["unread"], "no_state": got["stateless"], "added": new}, indent=1))
        return 0
    for day, rows in sorted(days.items()):
        print("\n".join(show(day, rows, kd)))
    n = len(got["undone"])
    if not n and got["stateless"]:
        print(f"{f.name} doesn't say what became of its orders (no State or Status), so Kit can't tell a cancelled one from a fill. Save the broker's orders, not its fills.")
        return 1
    print(f"{f.name}: {desk.plural(n, 'order')} that didn't fill, or not all of it, beside {desk.plural(len(got['fills']), 'fill')}." + (f" {desk.plural(got['unread'], 'row')} without a time, a contract, or whether it opened or closed {'was' if got['unread'] == 1 else 'were'} left out." if got["unread"] else "")
          + (f" {desk.plural(got['stateless'], 'row')} gave no state." if got["stateless"] else "") + (" What came first, not why." if n else ""))
    if n:
        print(f"{new} new kept in journal/{LEDGER}; the journals aren't changed." if write else f"Nothing was kept. --write keeps them in journal/{LEDGER}.")
    return 0
