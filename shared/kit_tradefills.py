"""kit_tradefills: the broker's own record, read (1.10.0; it was the first half of kit_tradeopens). Nothing here knows the journals, and it
never reaches a broker: it reads a file you saved.

  record(path)              {"fills": [...], "trips": [...], "rows": n, "unread": n, "zoneless": n, "undone": n, "name"} from orders or fills, or from round
                            trips; CSV, or JSON as the broker gives it. Each has its day, its minute, its size, and terms()
                            (UNDONE: the cancelled, replaced, rejected, and expired orders passed over; kit_tradesteps keeps those)
  undone(state)             which of those an order's state is, or ""
  minutes(text)             a time of day written alone, as minutes after midnight; None when it isn't one. The one reader of those
  eastern(text, day)        (day, minutes, whether it had a zone) in New York; a time with no zone is taken as already Eastern
  terms(text, ...)          {"strike", "side", "symbol", "expiry"}: what tells one contract from another, each empty when nothing says it
  same(a, b), differ(a, b)  whether two of those can be one contract: what one of them doesn't say isn't held against it

Standard library only.
"""
import csv
import datetime as dt
import io
import json
import pathlib
import re

import kit_day

STRIKE = re.compile(r"(?<![\d.])(\d{2,5}(?:\.\d+)?)\s*([CP])\b|(?<![\d.])(\d{2,5}(?:\.\d+)?)\s*(call|put)s?\b", re.I)
HHMM = re.compile(r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(?:([ap])\.?m\.?)?\s*$", re.I)
WEEKLY = {"SPXW": "SPX", "NDXP": "NDX", "RUTW": "RUT", "VIXW": "VIX"}                  # the weekly's own symbol, for one index
NO_SYMBOL = set("""BUY SELL BOT SOLD TO OPEN CLOSE OPENING CLOSING CALL CALLS PUT PUTS C P BTO STO STC BTC LONG SHORT DTE ODTE EXP EXPIRY EXPIRES WEEKLY WEEKLYS DAILY AM PM ET EST EDT
ATM OTM ITM IC PCS CCS BUTTERFLY SPREAD OPTION OPTIONS INDEX THE A AN AT OF X LOT LOTS NEAR LEG VERTICAL IRON CONDOR LIMIT MARKET ORDER DAY GTC FILLED JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC
JANUARY FEBRUARY MARCH APRIL JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER MON TUE WED THU FRI""".split())
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
EXPIRY = re.compile(r"(?<![\d/-])(?:(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})|(?P<m2>\d{1,2})/(?P<d2>\d{1,2})(?:/(?P<y2>\d{4}|\d{2}))?|(?P<d3>\d{1,2})[ -](?P<b3>" + "|".join(MONTHS) + r")[a-z]*(?:[ -](?P<y3>\d{4}))?"
                    r"|(?P<b4>" + "|".join(MONTHS) + r")[a-z]* (?P<d4>\d{1,2})(?:,? (?P<y4>\d{4}))?)(?![\d/-])", re.I)


def clock(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def minutes(text):
    """Minutes after midnight for a time of day written alone: 13:05, 1:05 pm, 9:05:30. None when it isn't one (09:75, 25:00, 13:05 am).
    Every time a person types, a record holds, or the ledger keeps is read here (1.10.0): set and drop had a looser reader of their
    own, which kept "1:05 pm" as 01:05 and 09:75 as 10:15."""
    m = HHMM.match(str(text or ""))
    if not m:
        return None
    h, mi, half = int(m.group(1)), int(m.group(2)), (m.group(4) or "").lower()
    if h > 23 or mi > 59 or int(m.group(3) or 0) > 59 or half == "a" and h > 12 or half == "p" and h == 0:
        return None
    if half and h <= 12:
        h = h % 12 + (12 if half == "p" else 0)
    return h * 60 + mi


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
    if HHMM.match(s):
        at = minutes(s)
        return (day, at, False) if day is not None and at is not None else None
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


def symbol(text):
    """The underlying a contract names (SPX for SPXW: one index, its weekly), or "" when it names none."""
    for w in re.findall(r"(?<![A-Za-z0-9])[A-Z]{2,5}(?![A-Za-z0-9])", re.sub(r"(?i)\b(spxw?|xsp|spy|qqq|ndxp?|rutw?|iwm|vixw?)\b", lambda m: m.group(0).upper(), str(text or ""))):
        if w not in NO_SYMBOL:
            return WEEKLY.get(w, w)
    return ""


def expiry(text):
    """(year or 0, month, day) for the date a contract names, or None."""
    for m in EXPIRY.finditer(str(text or "")):
        g = m.groupdict()
        mo = int(g["m"] or g["m2"] or 0) or MONTHS.index((g["b3"] or g["b4"]).lower()[:3]) + 1
        d, y = int(g["d"] or g["d2"] or g["d3"] or g["d4"]), int(g["y"] or g["y2"] or g["y3"] or g["y4"] or 0)
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return (y + 2000 if 0 < y < 100 else y), mo, d
    return None


def terms(text, strike=None, kind=None, under="", expires=""):
    """What tells one contract from another: {"strike", "side", "symbol", "expiry"}, each empty when nothing says it (1.10.0)."""
    k, side = contract(text, strike, kind)
    return {"strike": k, "side": side, "symbol": symbol(under) or symbol(text), "expiry": expiry(expires) or expiry(text)}


def differ(a, b):
    """True when two contracts of one strike can't be the same one: both name a symbol, or both a date, and they aren't the same."""
    if a.get("symbol") and b.get("symbol") and a["symbol"] != b["symbol"]:
        return True
    x, y = a.get("expiry"), b.get("expiry")
    return bool(x and y and (x[1:] != y[1:] or x[0] and y[0] and x[0] != y[0]))


def same(a, b):
    return (a["strike"], a["side"]) == (b["strike"], b["side"]) and not differ(a, b)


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


def undone(state):
    """"cancelled", "replaced", "rejected", or "expired" for an order's state as a broker writes it, or "" for any other (1.10.2)."""
    s = str(state or "").lower()
    return next((w for k, w in (("replaced", "replaced"), ("cancel", "cancelled"), ("reject", "rejected"), ("expired", "expired"), ("voided", "cancelled"), ("failed", "rejected")) if k in s), "")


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
            day = kit_day.whole(pick(r, "date", "day", "activitydate", "tradedate"))          # 12/21/2026 too, the way a broker's CSV writes it (1.10.2)
        what = terms(pick(r, "contract", "symbol", "instrument", "description", "option", "name"), pick(r, "strike"), pick(r, "optiontype", "callput", "type", "right"),
                     pick(r, "chainsymbol", "underlying", "ticker", "root", "symbol"), pick(r, "expiration", "expiry", "expires", "expdate"))
        qty = _qty(pick(r, "quantity", "qty", "contracts", "filledquantity", "size"))
        opened, closed = pick(r, "opened", "opentime", "openedat", "entrytime", "timeopened", "open"), pick(r, "closed", "closetime", "closedat", "exittime", "timeclosed", "close")
        if opened and (HHMM.match(str(opened)) or eastern(opened)):
            a, b = eastern(opened, day), eastern(closed, day) if closed else None
            if a:
                out["zoneless"] += not a[2]
                out["trips"].append({"date": a[0], "open": a[1], "close": b[1] if b else None, "qty": qty, **what})
                continue
        if undone(r.get("state") or r.get("status") or r.get("orderstatus")) and not _qty(r.get("filledquantity") or r.get("filledqty") or r.get("processedquantity")):
            out["undone"] += 1                            # a cancelled or replaced order's row was read as a fill (1.10.2)
            continue
        at = eastern(pick(r, "filledat", "executedat", "timestamp", "lasttransactionat", "time", "createdat", "updatedat", "datetime", "date"), day)
        eff = _effect(pick(r, "positioneffect", "effect", "openclose", "action", "transcode", "side", "description", "type"))
        if not at or not eff:
            out["unread"] += 1
            continue
        out["zoneless"] += not at[2]
        out["fills"].append({"date": at[0], "at": at[1], "effect": eff, "qty": qty, **what})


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
        if str(o.get("state") or "filled").lower() not in ("filled", "partially_filled", "partially filled") and not any(isinstance(g, dict) and g.get("executions") for g in legs):
            out["undone"] += bool(undone(o.get("state")))   # (one cancelled after part of it filled did open, or close, that part; 1.10.2)
            continue
        for leg in legs:
            if not isinstance(leg, dict):
                continue
            out["rows"] += 1
            eff = _effect(leg.get("position_effect"), leg.get("effect"))
            times = [e.get("timestamp") for e in leg.get("executions") or [] if isinstance(e, dict) and e.get("timestamp")] or [o.get("last_transaction_at") or o.get("updated_at") or o.get("created_at")]
            read = [eastern(t) for t in times if t]
            at = min(read) if read and all(read) else None      # the earliest by the clock, not by how it's written (1.10.2)
            what = terms(" ".join(str(leg.get(k) or "") for k in ("long_strategy_code", "description")), leg.get("strike_price") or o.get("strike_price"), leg.get("option_type") or o.get("option_type"),
                         next((str(x[k]) for x in (leg, o) for k in ("chain_symbol", "underlying_symbol", "symbol") if x.get(k)), ""), next((x[k] for x in (leg, o) for k in ("expiration_date", "expiration") if x.get(k)), ""))
            if not at or not eff:
                out["unread"] += 1
                continue
            out["zoneless"] += not at[2]
            qty = _qty(sum(float(e.get("quantity") or 0) for e in leg.get("executions") or [] if isinstance(e, dict)) or o.get("processed_quantity") or o.get("quantity"))
            out["fills"].append({"date": at[0], "at": at[1], "effect": eff, "qty": qty, **what})
    _rows_of(flat, out)


def record(path):
    p = pathlib.Path(path).expanduser()
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    out = {"fills": [], "trips": [], "rows": 0, "unread": 0, "zoneless": 0, "undone": 0, "name": p.name}
    if text.lstrip()[:1] in "[{":
        _orders(json.loads(text), out)
    else:
        reader = csv.reader(io.StringIO(text))
        head = [_norm(h) for h in next(reader, [])]
        _rows_of([dict(zip(head, r)) for r in reader if any(c.strip() for c in r)], out)
    return out
