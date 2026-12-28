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
  kit-tradeinsights opens from FILE [--write] [--json]
        the broker's own record, saved as a file: the orders or fills (one row a fill, each with its time, whether it opened or
        closed, and the contract), or the round trips (one row a trade, with when it opened and closed). CSV, or JSON as the
        broker gives it. Each journal trade with no open time is given the opening fill of its contract that came before its
        close. It shows what it would add and what it can't place; --write keeps them
  kit-tradeinsights opens set DAY CLOSE-HH:MM OPEN-HH:MM       one, by hand
  kit-tradeinsights opens drop DAY [CLOSE-HH:MM]               take a day's, or one, back out

  eastern(text)             (day, minutes after midnight) in New York for a time as the broker wrote it; a time with no zone is taken
                            as already Eastern
  record(path)              {"fills": [...], "trips": [...], "rows": n, "unread": n, "zoneless": n} from a saved record
  place(days, rec)          [{"date", "close", "contract", "open" or None, "why"}] for the journal trades with no open time
  attach(journal, days)     each trade's open, when the journal has none and the ledger does (and "open_from")

Times in the journal are Eastern, as the market's are. A fill is matched by its day, its contract (the strike and call or put), and
its place in the day: the first opening fill of that contract not already given to an earlier trade, at or before the trade's close.
A trade whose row names no contract, or whose contract the record never opened that day, is left without one, and said.
"""
import csv
import datetime as dt
import io
import json
import pathlib
import re

LEDGER = "opens.json"
ABOUT = "When each trade was opened, from the broker's own record (kit-tradeinsights opens). The journals are never changed; this sits beside them."
STRIKE = re.compile(r"(?<![\d.])(\d{2,5}(?:\.\d+)?)\s*([CP])\b|(?<![\d.])(\d{2,5}(?:\.\d+)?)\s*(call|put)s?\b", re.I)
HHMM = re.compile(r"^\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*(am|pm)?\s*$", re.I)


def clock(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _et(u):
    """A naive UTC time as New York's clock: daylight time from the second Sunday of March to the first Sunday of November."""
    y = u.year
    mar, nov = dt.datetime(y, 3, 8), dt.datetime(y, 11, 1)
    start = mar + dt.timedelta(days=(6 - mar.weekday()) % 7, hours=7)
    end = nov + dt.timedelta(days=(6 - nov.weekday()) % 7, hours=6)
    return u - dt.timedelta(hours=4 if start <= u < end else 5)


def eastern(text, day=None):
    """(date, minutes, whether it had a zone) or None. DAY is the row's own date, for a time written alone ("10:31")."""
    s = str(text or "").strip()
    if not s:
        return None
    m = HHMM.match(s)
    if m:
        if day is None:
            return None
        h = int(m.group(1)) % 12 + (12 if (m.group(3) or "").lower() == "pm" else 0) if m.group(3) else int(m.group(1))
        return (day, h * 60 + int(m.group(2)), False) if h < 24 and int(m.group(2)) < 60 else None
    s = re.sub(r"(\.\d{6})\d+", r"\1", s.replace("Z", "+00:00").replace(" UTC", "+00:00"))
    s = re.sub(r"^(\d{4}-\d{2}-\d{2}) ", r"\1T", s)
    try:
        t = dt.datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p", "%d-%b-%Y %H:%M", "%Y-%m-%dT%H:%M"):
            try:
                t = dt.datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    zoned = t.tzinfo is not None
    if zoned:
        t = _et((t - t.utcoffset()).replace(tzinfo=None))
    if (t.hour, t.minute, t.second) == (0, 0, 0) and not zoned and "T" not in s and ":" not in s:
        return None                                       # a date alone says nothing about when
    return t.date(), t.hour * 60 + t.minute, zoned


def contract(text, strike=None, kind=None):
    """(strike as text, "C" or "P") for a contract as the journal or the broker writes it, or ("", "")."""
    if strike not in (None, "") and kind:
        try:
            return f"{float(str(strike).replace(',', '')):g}", "C" if str(kind).strip().lower().startswith("c") else "P"
        except ValueError:
            pass
    m = None
    for m in STRIKE.finditer(str(text or "").replace(",", "")):
        pass                                              # the last one: "SPXW 12/01 6000 C" has a date before its strike
    if not m:
        return "", ""
    return f"{float(m.group(1) or m.group(3)):g}", (m.group(2) or m.group(4))[0].upper()


def _effect(*words):
    s = " ".join(str(w or "") for w in words).lower()
    if re.search(r"\bbto\b|\bsto\b|to open|\bopen(?:ing)?\b", s):
        return "open"
    if re.search(r"\bstc\b|\bbtc\b|to close|\bclos(?:e|ing)\b", s):
        return "close"
    return ""


def _qty(v):
    try:
        return abs(float(str(v).replace(",", ""))) or None
    except (TypeError, ValueError):
        return None


def _norm(h):
    return re.sub(r"[^a-z0-9]+", "", str(h or "").lower())


def _rows_of(rows, out):
    """ROWS are dicts with normalized keys, a row a fill or a round trip."""
    def pick(r, *names):
        return next((r[k] for n in names for k in r if (k == n or k.startswith(n)) and str(r[k]).strip()), "")
    for r in rows:
        out["rows"] += 1
        day = eastern(pick(r, "date", "day", "activitydate", "tradedate"))
        day = day[0] if day else None
        if day is None:
            m = re.match(r"\s*(\d{4}-\d{2}-\d{2})\s*$", str(pick(r, "date", "day", "activitydate", "tradedate")))
            day = dt.date.fromisoformat(m.group(1)) if m else None
        strike, side = contract(pick(r, "contract", "symbol", "instrument", "description", "option", "name"), pick(r, "strike"), pick(r, "optiontype", "callput", "type", "right"))
        qty = _qty(pick(r, "quantity", "qty", "contracts", "filledquantity", "size"))
        opened, closed = pick(r, "opened", "opentime", "openedat", "entrytime", "timeopened", "open"), pick(r, "closed", "closetime", "closedat", "exittime", "timeclosed", "close")
        if opened and (HHMM.match(str(opened)) or eastern(opened)):
            a, b = eastern(opened, day), eastern(closed, day) if closed else None
            if a:
                out["zoneless"] += not a[2]
                out["trips"].append({"date": a[0], "open": a[1], "close": b[1] if b else None, "strike": strike, "side": side, "qty": qty})
                continue
        at = eastern(pick(r, "filledat", "executedat", "timestamp", "lasttransactionat", "time", "createdat", "updatedat", "datetime", "date"), day)
        eff = _effect(pick(r, "positioneffect", "effect", "openclose", "action", "transcode", "side", "description", "type"))
        if not at or not eff:
            out["unread"] += 1
            continue
        out["zoneless"] += not at[2]
        out["fills"].append({"date": at[0], "at": at[1], "effect": eff, "strike": strike, "side": side, "qty": qty})


def _orders(doc, out):
    """A broker's own JSON: a list of orders, each with legs that say open or close and the times they were filled."""
    rows = doc if isinstance(doc, list) else next((doc[k] for k in ("results", "orders", "data", "items", "fills", "trades") if isinstance(doc.get(k), list)), []) if isinstance(doc, dict) else []
    flat = []
    for o in rows:
        if not isinstance(o, dict):
            continue
        legs = o.get("legs")
        if not isinstance(legs, list):
            flat.append({_norm(k): v for k, v in o.items() if not isinstance(v, (dict, list))})
            continue
        if str(o.get("state") or "filled").lower() not in ("filled", "partially_filled", "partially filled"):
            continue
        for leg in legs:
            if not isinstance(leg, dict):
                continue
            out["rows"] += 1
            eff = _effect(leg.get("position_effect"), leg.get("effect"))
            times = [e.get("timestamp") for e in leg.get("executions") or [] if isinstance(e, dict) and e.get("timestamp")] or [o.get("last_transaction_at") or o.get("updated_at") or o.get("created_at")]
            at = eastern(sorted(str(t) for t in times if t)[0]) if any(times) else None
            strike, side = contract(" ".join(str(leg.get(k) or "") for k in ("long_strategy_code", "description")), leg.get("strike_price") or o.get("strike_price"), leg.get("option_type") or o.get("option_type"))
            if not at or not eff:
                out["unread"] += 1
                continue
            out["zoneless"] += not at[2]
            qty = _qty(sum(float(e.get("quantity") or 0) for e in leg.get("executions") or [] if isinstance(e, dict)) or o.get("processed_quantity") or o.get("quantity"))
            out["fills"].append({"date": at[0], "at": at[1], "effect": eff, "strike": strike, "side": side, "qty": qty})
    _rows_of(flat, out)


def record(path):
    p = pathlib.Path(path).expanduser()
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    out = {"fills": [], "trips": [], "rows": 0, "unread": 0, "zoneless": 0, "name": p.name}
    if text.lstrip()[:1] in "[{":
        _orders(json.loads(text), out)
    else:
        reader = csv.reader(io.StringIO(text))
        head = [_norm(h) for h in next(reader, [])]
        _rows_of([dict(zip(head, r)) for r in reader if any(c.strip() for c in r)], out)
    return out


def place(days, rec):
    """Each journal trade that has no open time, and the one the record gives it. DAYS are kit-tradeinsights' own."""
    fills, trips, out = {}, {}, []
    for f in rec["fills"]:
        if f["effect"] == "open":
            fills.setdefault(f["date"], []).append(dict(f, used=0.0))
    for t in rec["trips"]:
        trips.setdefault(t["date"], []).append(dict(t, used=False))
    for v in fills.values():
        v.sort(key=lambda f: f["at"])
    for d in days:                                        # 1.9.10: a trade whose open time is known already has its fill, and no later trade is given it
        for t in d["trades"]:
            if t.get("open") is None:
                continue
            strike, side = contract(t.get("contract"))
            trip = next((x for x in trips.get(d["date"], []) if not x["used"] and x["open"] == t["open"] and x["close"] is not None and abs(x["close"] - t["close"]) <= 1
                         and (not x["strike"] or not strike or (x["strike"], x["side"]) == (strike, side))), None)
            if trip:
                trip["used"] = True
            need = float(t.get("qty") or 0) or None
            for f in fills.get(d["date"], []):
                if f["at"] != t["open"] or (strike and (f["strike"], f["side"]) != (strike, side)) or not (f["used"] < f["qty"] if f["qty"] else not f["used"]):
                    continue
                room = (f["qty"] - f["used"]) if f["qty"] else 1.0
                take = room if need is None else min(room, need)
                f["used"] += take if f["qty"] else 1.0
                if need is None:
                    break
                need -= take
                if need <= 1e-9:
                    break
    for d in days:
        nth = {}
        for t in sorted(d["trades"], key=lambda t: t["close"]):
            key = (clock(t["close"]), contract(t.get("contract")))
            mine_nth = nth[key] = nth.get(key, -1) + 1
            if t.get("open") is not None:
                continue
            row = {"date": d["date"].isoformat(), "close": clock(t["close"]), "contract": t.get("contract", ""), "open": None, "why": "", "nth": mine_nth}
            out.append(row)
            strike, side = contract(t.get("contract"))
            trip = next((x for x in trips.get(d["date"], []) if not x["used"] and x["close"] is not None and abs(x["close"] - t["close"]) <= 1 and x["open"] <= t["close"]
                         and (not x["strike"] or not strike or (x["strike"], x["side"]) == (strike, side))), None)
            if trip:
                trip["used"] = True
                row["open"] = clock(trip["open"])
                continue
            if d["date"] not in fills and d["date"] not in trips:
                row["why"] = "the record has nothing for that day"
                continue
            if not strike:
                row["why"] = "the journal's row names no contract (a strike and C or P)"
                continue
            want = t.get("qty") or 0
            mine = [f for f in fills.get(d["date"], []) if (f["strike"], f["side"]) == (strike, side) and f["at"] <= t["close"] and (f["used"] < f["qty"] if f["qty"] else not f["used"])]
            if not mine:
                row["why"] = f"the record has no opening fill of the {strike}{side} before {clock(t['close'])} that an earlier trade didn't take"
                continue
            row["open"] = clock(mine[0]["at"])
            need = float(want) if want else None
            for f in mine:                                # the fills this trade used up: its own size when the journal has one, else the first
                room = (f["qty"] - f["used"]) if f["qty"] else 1.0
                take = room if need is None else min(room, need)
                f["used"] += take if f["qty"] else 1.0
                if need is None:
                    break
                need -= take
                if need <= 1e-9:
                    break
    return out


class Damaged(ValueError):
    """journal/opens.json is there and can't be read."""


def load(journal, strict=False):
    """The kept open times. Only a ledger that isn't there is an empty one. One that is there and can't be read is empty to a reader,
    and STRICT, which every writer asks for, refuses it: 1.9.10, since a new time saved over a damaged ledger replaced every date
    that could still have been got back from it."""
    f = pathlib.Path(journal) / LEDGER
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        if not (isinstance(d, dict) and isinstance(d.get("days"), dict) and all(isinstance(v, list) for v in d["days"].values())):
            raise ValueError("not the shape Kit writes")
    except FileNotFoundError:
        return {"days": {}}
    except (OSError, ValueError) as e:
        if strict:
            raise Damaged(f"journal/{LEDGER} can't be read ({type(e).__name__}), so nothing was changed. Mend it, or move it aside to start a new one; its bytes are as they were")
        return {"days": {}}
    return d


def save(journal, d):
    import kit_save
    d["about"] = ABOUT
    kit_save.text(pathlib.Path(journal) / LEDGER, json.dumps(d, indent=1, sort_keys=True) + "\n", 0o600)


def attach(journal, days):
    led = load(journal)["days"]
    for d in days:
        rows = led.get(d["date"].isoformat()) or []
        nth = {}
        for t in sorted(d["trades"], key=lambda t: t["close"]):
            strike, side = contract(t.get("contract"))
            key = (clock(t["close"]), (strike, side))
            n = nth[key] = nth.get(key, -1) + 1
            if t.get("open") is not None:
                t["open_from"] = "journal"
                continue
            got = [r for r in rows if isinstance(r, dict) and r.get("close") == clock(t["close"])]
            same = [r for r in got if contract(r.get("contract")) == (strike, side)]
            if same:                                      # 1.9.10: the second of two trades of one contract that closed in one minute has a time of its own
                got = [r for r in same if int(r.get("nth") or 0) == n]
            else:                                         # a time kept for another contract is this trade's only when one of the two names no contract (1.9.10)
                got = [got[0]] if len(got) == 1 and (not strike or not contract(got[0].get("contract"))[0]) else []
            m = HHMM.match(str(got[0].get("open") or "")) if got else None
            if m and int(m.group(1)) * 60 + int(m.group(2)) <= t["close"]:
                t["open"], t["open_from"] = int(m.group(1)) * 60 + int(m.group(2)), "you" if got[0].get("from") == "you" else "broker"
    return days


def _keep(led, date, close, contract_text, opened, where, nth=0):
    rows = led["days"].setdefault(date, [])
    old = next((r for r in rows if r.get("close") == close and contract(r.get("contract")) == contract(contract_text) and int(r.get("nth") or 0) == nth), None)
    new = {"close": close, "contract": contract_text, "open": opened, "from": where}
    if nth:
        new["nth"] = nth
    if old is None:
        rows.append(new)
    else:
        old.update(new)
    rows.sort(key=lambda r: (r.get("close") or "", r.get("contract") or "", int(r.get("nth") or 0)))


def _mine(ti, desk):
    try:
        return load(ti.JOURNAL, strict=True)
    except Damaged as e:
        raise desk.Fail(str(e))


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_tradereview as tr
    argv = list(argv)
    usage = "kit-tradeinsights opens [--days 90 | --month YYYY-MM | --from D --to D] [--json] | opens from FILE [--write] | opens set DAY CLOSE-HH:MM OPEN-HH:MM | opens drop DAY [CLOSE-HH:MM]"
    as_json, write = desk.flag(argv, "--json"), desk.flag(argv, "--write")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    sub = argv[0] if argv and argv[0] in ("from", "set", "drop") else ""
    if sub == "set":
        if len(argv) != 4 or not HHMM.match(argv[2]) or not HHMM.match(argv[3]):
            raise desk.Fail("kit-tradeinsights opens set DAY CLOSE-HH:MM OPEN-HH:MM")
        day = desk.day_of(argv[1], past=True)
        close, opened = (clock(int(HHMM.match(x).group(1)) * 60 + int(HHMM.match(x).group(2))) for x in (argv[2], argv[3]))
        got = [t for d in ti.read_days(day, day) for t in d["trades"] if clock(t["close"]) == close]
        if not got:
            raise desk.Fail(f"the journal for {kd.fmt(day)} has no trade that closed at {close}")
        if len(got) > 1:
            raise desk.Fail(f"{len(got)} trades closed at {close} on {kd.fmt(day)}: `opens from FILE` places them by their contracts")
        if opened > close:
            raise desk.Fail(f"{opened} is after it closed ({close})")
        led = _mine(ti, desk)
        _keep(led, day.isoformat(), close, got[0].get("contract", ""), opened, "you")
        save(ti.JOURNAL, led)
        print(f"{kd.fmt(day)}: the trade that closed at {close} opened at {opened}. Kept in journal/{LEDGER}; the journal itself isn't changed.")
        return 0
    if sub == "drop":
        if len(argv) not in (2, 3) or (len(argv) == 3 and not HHMM.match(argv[2])):
            raise desk.Fail("kit-tradeinsights opens drop DAY [CLOSE-HH:MM]")
        day = desk.day_of(argv[1], past=True)
        led = _mine(ti, desk)
        rows = led["days"].get(day.isoformat()) or []
        close = clock(int(HHMM.match(argv[2]).group(1)) * 60 + int(HHMM.match(argv[2]).group(2))) if len(argv) == 3 else None
        keep = [r for r in rows if close is not None and r.get("close") != close]
        if len(keep) == len(rows):
            raise desk.Fail(f"nothing is kept for {kd.fmt(day)}" + (f" at {close}" if close else ""))
        if keep:
            led["days"][day.isoformat()] = keep
        else:
            led["days"].pop(day.isoformat(), None)
        save(ti.JOURNAL, led)
        print(f"{kd.fmt(day)}: {desk.plural(len(rows) - len(keep), 'open time')} taken back out.")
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
        days = ti.read_days(dates[0], dates[-1])
        rows = place(days, rec)
        found = [r for r in rows if r["open"]]
        if as_json:
            print(json.dumps({"file": f.name, "fills": len(opens), "trips": len(rec["trips"]), "days": len(dates), "unread_rows": rec["unread"], "placed": found, "not_placed": [r for r in rows if not r["open"]], "written": bool(write and found)}, indent=1))
        else:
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
                    print(f"    and {len(found) - 8} more")
                why = {}
                for r in rows:
                    if not r["open"]:
                        why.setdefault(r["why"], []).append(r)
                for w, rs in sorted(why.items(), key=lambda kv: -len(kv[1])):
                    print(f"  {len(rs)} it can't place: {w}" + (f" (the first: {kd.fmt(dt.date.fromisoformat(rs[0]['date']))} {rs[0]['close']} {rs[0]['contract']})" if rs else ""))
        if not write:
            if not as_json:
                print("Nothing was kept. --write keeps them in journal/" + LEDGER + "; the journals themselves are never changed.")
            return 0
        if found:
            led = _mine(ti, desk)
            for r in found:
                _keep(led, r["date"], r["close"], r["contract"], r["open"], f.name, r.get("nth", 0))
            save(ti.JOURNAL, led)
        if not as_json:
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
