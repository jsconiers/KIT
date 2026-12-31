"""kit_tradeopens: when each trade was opened, from the broker's own record (1.9.9). Personal, and read only at the broker's end:
Kit reads a record you saved, and places no orders.

The journal's table of your trades has when each one closed. A rule about entries (no new trade after 12:30, wait ten minutes after
a loss) needs when it opened, and without it `kit-tradeinsights rule` has to say "it can't judge". Two things give it that:

  - the journal run now asks for an Open column in the table, from the broker's record of the opening fill, and leaves it blank
    when no tool gives one (never an estimate);
  - for the days already written, this reads the broker's record you saved and keeps what it finds in journal/opens.json, beside
    the journals and never in them.

  kit-tradeinsights opens [--days 90 | --month YYYY-MM | --from D --to D] [--json]
        where the journals stand: by month, the trades with an open time (from the journal's own column, from the broker's
        record, set by you) and the ones with none
  kit-tradeinsights opens from FILE [--write [--plan ID]] [--json]
        the broker's own record, saved as a file: the orders or fills (one row a fill, each with its time, whether it opened or
        closed, and the contract), or the round trips (one row a trade, with when it opened and closed). CSV, or JSON as the
        broker gives it. Each journal trade with no open time is given the opening fill of its contract that came before its
        close. It shows what it would add, what it can't place, and the opening fills no trade took; --write keeps them, and
        --plan ID (the list prints it) keeps them only while they're still what was listed
  kit-tradeinsights opens set DAY CLOSE-HH:MM OPEN-HH:MM       one, by hand
  kit-tradeinsights opens drop DAY [CLOSE-HH:MM]               take a day's, or one, back out

The command only; the work is in three modules (1.10.0): kit_tradefills reads the record, kit_tradematch says which fill is whose, and
kit_tradekept keeps journal/opens.json. Their names are here too, for what asks this module for them.

Times in the journal are Eastern, as the market's are. A fill is matched by its day, its contract (the strike and call or put, and the
symbol and expiration when both sides name them; 1.10.0), and its place in the day: the first opening fill of that contract not already
given to an earlier trade, at or before the trade's close. A trade whose row names no contract, or whose contract the record never opened
that day, or opened under two symbols or dates the row doesn't tell apart, is left without one, and said.
"""
import csv
import datetime as dt
import hashlib
import json
import pathlib
import re

import kit_door
import kit_ledger
from kit_tradefills import HHMM, _et, clock, contract, differ, eastern, expiry, minutes, record, same, symbol, terms  # noqa: F401 - kit_trademeets and the tests ask here
from kit_tradekept import LEDGER, Damaged, _keep, attach, keep, load, save  # noqa: F401
from kit_tradematch import _mark, match, place  # noqa: F401


def _named(f):
    return " ".join(x for x in (f.get("symbol"), "{1:02d}/{2:02d}".format(*f["expiry"]) if f.get("expiry") else "", f["strike"] + f["side"]) if x) or "(no contract named)"


def plan_id(rows):
    """A short name for what would be kept, to say yes to exactly that (opens from FILE --write --plan ID)."""
    return hashlib.sha256(json.dumps([[r["date"], r["close"], r["contract"], r["open"], r["nth"], r["mark"]] for r in rows]).encode("utf-8")).hexdigest()[:8]


def _mine(ti, desk):
    try:
        return load(ti.JOURNAL, strict=True)
    except Damaged as e:
        raise desk.Fail(str(e))


def _saved(desk, fn, *a):
    try:
        fn(*a)
    except kit_door.ReadOnly:
        raise
    except OSError as e:
        raise desk.Fail(f"journal/{LEDGER} couldn't be saved ({e.strerror or type(e).__name__}); nothing was changed")


def _halves(argv):
    """The words of set and drop, with a pm typed apart from its time put back on it."""
    out = []
    for a in argv:
        if out and re.fullmatch(r"(?i)[ap]\.?m\.?", a) and HHMM.match(out[-1]):
            out[-1] += " " + a
        else:
            out.append(a)
    return out


def _time(desk, text):
    at = minutes(text)
    if at is None:
        raise desk.Fail(f"{text!r} isn't a time of day: 13:05, or \"1:05 pm\". Nothing was changed")
    return at


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_tradereview as tr
    argv = list(argv)
    usage = "kit-tradeinsights opens [--days 90 | --month YYYY-MM | --from D --to D] [--json] | opens from FILE [--write [--plan ID]] | opens set DAY CLOSE-HH:MM OPEN-HH:MM | opens drop DAY [CLOSE-HH:MM]"
    as_json, write, plan = desk.flag(argv, "--json"), desk.flag(argv, "--write"), desk.opt(argv, "--plan")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    sub = argv[0] if argv and argv[0] in ("from", "set", "drop") else ""
    if plan and not (sub == "from" and write):
        raise desk.Fail("--plan goes with `opens from FILE --write`: the ID its list gave")
    if sub == "set":
        argv = _halves(argv)
        if len(argv) != 4:
            raise desk.Fail("kit-tradeinsights opens set DAY CLOSE-HH:MM OPEN-HH:MM")
        at, opened = _time(desk, argv[2]), _time(desk, argv[3])
        day, close = desk.day_of(argv[1], past=True), clock(at)
        led = _mine(ti, desk)                             # held from here to the save, so the journals are read beside what's kept now
        got = [t for d in ti.read_days(day, day) for t in d["trades"] if t["close"] == at]
        if not got:
            raise desk.Fail(f"the journal for {kd.fmt(day)} has no trade that closed at {close}")
        if len(got) > 1:
            raise desk.Fail(f"{len(got)} trades closed at {close} on {kd.fmt(day)}: `opens from FILE` places them by their contracts")
        if opened > at:
            raise desk.Fail(f"{clock(opened)} is after it closed ({close})")
        text = got[0].get("contract", "")
        led["days"][day.isoformat()] = [r for r in led["days"].get(day.isoformat(), []) if r["close"] != close or contract(r.get("contract")) != contract(text)]      # the one trade of that minute has one time
        _keep(led, day.isoformat(), close, text, clock(opened), "you", 0, _mark(got[0]))
        _saved(desk, save, ti.JOURNAL, led)
        print(f"{kd.fmt(day)}: the trade that closed at {close} opened at {clock(opened)}. Kept in journal/{LEDGER}; the journal itself isn't changed.")
        return 0
    if sub == "drop":
        argv = _halves(argv)
        if len(argv) not in (2, 3):
            raise desk.Fail("kit-tradeinsights opens drop DAY [CLOSE-HH:MM]")
        close = clock(_time(desk, argv[2])) if len(argv) == 3 else None
        day = desk.day_of(argv[1], past=True)
        led = _mine(ti, desk)
        rows = led["days"].get(day.isoformat()) or []
        keep_ = [r for r in rows if close is not None and r.get("close") != close]
        if len(keep_) == len(rows):
            raise desk.Fail(f"nothing is kept for {kd.fmt(day)}" + (f" at {close}" if close else ""))
        if keep_:
            led["days"][day.isoformat()] = keep_
        else:
            led["days"].pop(day.isoformat(), None)
        _saved(desk, save, ti.JOURNAL, led)
        print(f"{kd.fmt(day)}: {desk.plural(len(rows) - len(keep_), 'open time')} taken back out.")
        return 0
    if sub == "from":
        if len(argv) != 2:
            raise desk.Fail("kit-tradeinsights opens from FILE [--write]")
        f = pathlib.Path(argv[1]).expanduser()
        if not f.is_file():
            raise desk.Fail(f"no file {argv[1]}")
        try:
            rec = record(f)
        except (ValueError, csv.Error, OSError) as e:
            raise desk.Fail(f"can't read {f.name} as the broker's record ({type(e).__name__}): a CSV with a header row, or the broker's own JSON")
        opens = [x for x in rec["fills"] if x["effect"] == "open"]
        if not opens and not rec["trips"]:
            raise desk.Fail(f"{f.name} has no opening fill Kit can read: each row needs a time, whether it opened or closed (\"buy to open\", BTO, position_effect), and the contract; or a round trip's own Opened and Closed columns")
        dates = sorted({x["date"] for x in opens} | {x["date"] for x in rec["trips"]})
        shut, led = None, None
        if write:                                         # held before the journals are read, so what's kept is what's worked out here
            try:
                led = _mine(ti, desk)
            except (desk.Fail, kit_ledger.LedgerError) as e:
                shut = e
        got = match(ti.read_days(dates[0], dates[-1]), rec)
        rows, found = got["rows"], got["matched"]
        if plan and plan != plan_id(found):
            shut = shut or desk.Fail(f"what {f.name} gives isn't what plan {plan} listed any more (it's {plan_id(found)} now), so nothing was kept. Look at it again first")
        if as_json:                                       # it says "written" once the times are saved, and only then (1.10.0)
            try:
                if write and found and not shut:
                    _saved(desk, keep, ti.JOURNAL, led, found, f.name)
            except (desk.Fail, kit_ledger.LedgerError) as e:
                shut = e
            said = lambda rs: [{k: v for k, v in r.items() if k not in ("mark", "unsure")} for r in rs]  # noqa: E731
            print(json.dumps({"file": f.name, "fills": len(opens), "trips": len(rec["trips"]), "days": len(dates), "unread_rows": rec["unread"], "placed": said(found), "not_placed": said(r for r in rows if not r["open"]),
                              "unsure": len(got["unsure"]), "unused_fills": [{"date": x["date"].isoformat(), "at": clock(x["at"]), "contract": _named(x)} for x in got["unused"]], "plan": plan_id(found),
                              "written": bool(write and found and not shut)}, indent=1))
            if shut:
                raise shut
            return 0
        what = desk.plural(len(opens), "opening fill") if opens else desk.plural(len(rec["trips"]), "round trip")
        print(f"{f.name}: {what} on {desk.plural(len(dates), 'day')}, {kd.fmt(dates[0])} to {kd.fmt(dates[-1])}" + (f" ({rec['unread']} rows it couldn't read)" if rec["unread"] else "") + ".")
        if rec["zoneless"]:
            print(f"  {desk.plural(rec['zoneless'], 'time')} had no time zone, and {'was' if rec['zoneless'] == 1 else 'were'} taken as Eastern already.")
        if not rows:
            print("  Every journal trade on those days already has an open time, or the journals have no trades there.")
        else:
            print(f"  It gives an open time to {len(found)} of the {desk.plural(len(rows), 'journal trade')} that had none.")
            for r in found[:8]:
                print(f"    {kd.fmt(dt.date.fromisoformat(r['date']))}  closed {r['close']}, opened {r['open']}  {r['contract']}")
            if len(found) > 8:
                print(f"    and {len(found) - 8} more (--json lists every one)")
            why = {}
            for r in rows:
                if not r["open"]:
                    why.setdefault(r["why"], []).append(r)
            for w, rs in sorted(why.items(), key=lambda kv: -len(kv[1])):
                print(f"  {len(rs)} it can't place: {w}" + (f" (the first: {kd.fmt(dt.date.fromisoformat(rs[0]['date']))} {rs[0]['close']} {rs[0]['contract']})" if rs else ""))
        if got["unused"]:
            x = got["unused"][0]
            print(f"  {desk.plural(len(got['unused']), 'opening fill')} no trade in the journals took (the first: {kd.fmt(x['date'])} {clock(x['at'])} {_named(x)}).")
        if shut:
            raise shut
        if not write:
            print("Nothing was kept. --write keeps them in journal/" + LEDGER + "; the journals themselves are never changed." + (f" (--write --plan {plan_id(found)} keeps exactly these.)" if found else ""))
            return 0
        if found:
            _saved(desk, keep, ti.JOURNAL, led, found, f.name)
        print(f"Kept {desk.plural(len(found), 'open time')} in journal/{LEDGER}. `kit-tradeinsights rule` can judge those trades by when they opened now.")
        return 0
    a, b = tr._span(argv)
    days_opt = desk.opt(argv, "--days")
    if days_opt:
        a = b - dt.timedelta(days=int(desk.number(days_opt, "--days", 5, 730, True)))
    if argv:
        raise desk.Fail(usage)
    import kit_undo
    kit_undo.none("it only reads")
    months = {}
    for d in ti.read_days(a, b):
        for t in d["trades"]:
            m = months.setdefault(d["date"].strftime("%Y-%m"), {"trades": 0, "journal": 0, "broker": 0, "you": 0, "none": 0})
            m["trades"] += 1
            m[t.get("open_from") or "none"] += 1
    total = {k: sum(m[k] for m in months.values()) for k in ("trades", "journal", "broker", "you", "none")}
    if as_json:
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "months": months, "total": total}, indent=1))
        return 0
    if not total["trades"]:
        print(f"No trades in the journals from {kd.fmt(a)} to {kd.fmt(b)}.")
        return 0
    have = total["trades"] - total["none"]
    print(f"{kd.fmt(a)} to {kd.fmt(b)}: {have} of {desk.plural(total['trades'], 'trade')} have an open time ({total['journal']} from the journal's own Open column, {total['broker']} from the broker's record, {total['you']} set by you).")
    for mo, m in sorted(months.items()):
        print(f"  {mo}  {m['trades']:>3} trades  {m['trades'] - m['none']:>3} with an open time  {m['none']:>3} without")
    if total["none"]:
        print(f"{total['none']} without: a rule about entries can't judge those. `kit-tradeinsights opens from FILE` reads them from the broker's record you saved (orders or fills, CSV or JSON); the journal run now asks for the column itself.")
    else:
        print("Every trade has one: a rule about entries can judge them all.")
    print("Read only: Kit reads what you saved, and places no orders.")
    return 0
