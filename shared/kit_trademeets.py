"""kit_trademeets: trades opened while you were in a meeting (1.9.11), for `kit-tradeinsights meetings`. Personal, and it only reads.

  kit-tradeinsights meetings [--days 90 | --month YYYY-MM | --from D --to D] [--calendar FILE] [--json]
        each trade opened between the start and the end of a meeting you'd accepted (or called yourself), what those trades made or
        lost beside the others, and what can't be told

When a trade opened comes from the journal's Open column or the open times kept beside it (kit_tradeopens); one with neither can't be
judged, and is counted as that. The calendar is read the way Kit reads it everywhere (kit_calread: kitcal, or the .ics or JSON file
--calendar names). When it doesn't answer, the copies Kit saved on those mornings are used (kit_calcache, the last two weeks' unless you keep more): only a copy
that covers the day, never one guessed from another week, and a day with no copy can't be judged.

A meeting is one the calendar says you accepted, or that you called with someone else in it. Not counted as one, and said: a meeting
you declined, answered "tentative", or never answered; an all-day event, or one of 12 hours or more; time marked free; a block with
nobody else in it. Accepting isn't attending: the calendar can't say whether you were in the room.

  kind(ev)          "meeting", "declined", "tentative", "no answer", "free", "own block", "long", "all-day", "cancelled" or "unread"
  east(text)        a calendar's time as New York's clock, which the journals keep
  span(ev)          an event's start and end that way, by the reading every calendar command shares (kit_occur; 1.10), or None. One with
                    no end to go by is an hour, and the page says so
  judge(trades, events)   [(trade, "meeting" or another kind or "", the event)]
Meetings are shown by their times, never their titles: a title is work's, and this page is yours. Standard library only.
"""
import datetime as dt
import json

import kit_calcache
import kit_calread as cal
import kit_daily as kd
import kit_occur
import kit_tradeopens as opens

USAGE = "kit-tradeinsights meetings [--days 90 | --month YYYY-MM | --from D --to D] [--calendar FILE] [--json]"
# what a trade was opened during when it wasn't a meeting you'd accepted, the nearest thing to one first
OTHER = (("tentative", "a meeting you'd only answered \"tentative\""), ("no answer", "a meeting with no answer from you on the calendar"), ("declined", "a meeting you'd declined"),
         ("own block", "a block with nobody else in it"), ("free", "time marked free"), ("long", "something of 12 hours or more"), ("all-day", "an all-day event"))
LEAST = 5


def east(text):
    t = cal.parse_when(text) if not isinstance(text, dt.datetime) else text
    if not isinstance(t, dt.datetime):
        return None
    return opens._et(t.astimezone(dt.timezone.utc).replace(tzinfo=None))      # parse_when gives this computer's own time


def span(ev):
    r = kit_occur.row(ev)
    return (east(r["s"]), east(r["e"])) if r and kit_occur.after(r["s"], r["e"]) else None


def _people(ev):
    return max(kit_occur.row(ev)["people"], 1 if ev.get("has_attendees") else 0)


def kind(ev):
    if ev.get("cancelled") or str(ev.get("status") or "").lower() in ("cancelled", "canceled"):
        return "cancelled"
    if ev.get("all_day") or len(str(ev.get("start") or "").strip()) == 10:
        return "all-day"
    at = span(ev)
    if at is None:
        return "unread"
    said, shows = str(ev.get("my_response") or "").strip().lower(), str(ev.get("show_as") or "").strip().lower()
    if said.startswith("declin"):
        return "declined"
    if at[1] - at[0] >= cal.LONG:
        return "long"
    if said.startswith("tentativ") or shows == "tentative":
        return "tentative"
    if shows == "free":
        return "free"
    if said in ("accepted", "accept"):
        return "meeting"
    if ev.get("i_organize") or said == "organizer":
        return "meeting" if _people(ev) else "own block"
    return "no answer" if _people(ev) else "own block"


def judge(trades, events):
    """TRADES have "date" and "open". Each is given once: to a meeting when it opened in one, else to the nearest thing to one."""
    rows = []
    for ev in events:
        k = kind(ev)
        if k in ("cancelled", "unread"):
            continue
        if k == "all-day":
            a, b = _date(ev.get("start")), _date(ev.get("end"))
            if a:
                last = b if b and b > a else a
                rows.append((k, dt.datetime.combine(a, dt.time()), dt.datetime.combine(last, dt.time()) + (dt.timedelta(days=1) if last == a else dt.timedelta()), ev))
        else:
            rows.append((k,) + span(ev) + (ev,))
    order = {"meeting": 0, **{k: i for i, (k, _w) in enumerate(OTHER, 1)}}
    out = []
    for t in trades:
        at = dt.datetime.combine(t["date"], dt.time()) + dt.timedelta(minutes=t["open"])
        hit = sorted((r for r in rows if r[1] <= at < r[2]), key=lambda r: (order[r[0]], r[1]))
        out.append((t, hit[0][0], hit[0]) if hit else (t, "", None))
    return out


def _date(text):
    try:
        return dt.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _days(ev):
    """The days an event is on: a three-day conference is on three (1.10.2). An end at midnight, or an all-day one's, is the day after its last."""
    a, b = _date(ev.get("start")), _date(ev.get("end"))
    if not a:
        return []
    if b and b > a and (kind(ev) == "all-day" or str(ev.get("end"))[11:16] in ("", "00:00")):
        b -= dt.timedelta(days=1)
    return [a + dt.timedelta(days=i) for i in range(min((b - a).days, 400) + 1)] if b and b > a else [a]


def calendar(days, file=None):
    """(events, the days it can speak for, where they came from, why the calendar itself wasn't read)."""
    a, b = min(days) - dt.timedelta(days=1), max(days) + dt.timedelta(days=2)      # a day each side: the calendar's clock may not be New York's
    if file:
        ics = str(file).lower().endswith(".ics")
        return cal.read(a, b, ics=file if ics else None, js=None if ics else file), set(days), "the file you named", ""
    try:
        return cal.read(a, b), set(days), "your calendar", ""
    except cal.Fail as e:
        why = str(e)
    events, have = [], set()
    for d in sorted(days):
        got, _label, how = kit_calcache.lookup(kd.KIT, d)
        if how != "cache":                                # "recurring" is another week's calendar, and only likely
            continue
        events += got
        have.add(d)
    return cal.checked(events), have, "the copies Kit saved on those mornings", why


def _sum(ts):
    return {"trades": len(ts), "pnl": round(sum(t["pnl"] for t in ts), 2), "each": round(sum(t["pnl"] for t in ts) / len(ts), 2) if ts else None}


def _usd(n):
    return f"{'-' if n < 0 else '+'}${abs(n):,.2f}"


def cmd(ti, argv):
    import kit_desk as desk
    import kit_tradereview as tr
    import kit_undo
    argv = list(argv)
    as_json, file = desk.flag(argv, "--json"), desk.opt(argv, "--calendar")
    days = int(desk.number(desk.opt(argv, "--days", "90"), "--days", 1, 3660, True))
    a, b = tr._span(argv, days)
    desk.done(argv, USAGE)
    if a > b:
        raise desk.Fail(f"{kd.fmt(a)} is after {kd.fmt(b)}")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    kit_undo.none("it only reads")
    trades = [dict(t, date=d["date"]) for d in ti.read_days(a, b) for t in d["trades"]]
    timed = [t for t in trades if t.get("open") is not None]
    span = f"{kd.fmt(a)} to {kd.fmt(b)}"
    if not timed:
        if as_json:
            print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "trades": len(trades), "no_open_time": len(trades), "judged": 0}, indent=1))
        else:
            print(f"No trades in the journals from {span}." if not trades else
                  f"None of the {desk.plural(len(trades), 'trade')} from {span} has an open time, so it can't be told what you were in when they opened. `kit-tradeinsights opens from FILE` reads the times from the broker's record you saved.")
        return 0
    events, have, where, why = calendar({t["date"] for t in timed}, file)
    short = cal.incomplete() if have else ""
    seen = [t for t in timed if t["date"] in have]
    dark = [t for t in timed if t["date"] not in have]
    got = judge(seen, events)
    during, rest = [(t, r) for t, k, r in got if k == "meeting"], [t for t, k, _r in got if k != "meeting"]
    other = {k: sum(1 for _t, x, _r in got if x == k) for k, _w in OTHER}
    full = {d for ev in events for d in _days(ev)}
    empty = sorted({t["date"] for t in seen} - full)
    if as_json:
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "calendar": where if have else "", "calendar_failed": why, "trades": len(trades), "no_open_time": len(trades) - len(timed),
                          "no_calendar": len(dark), "judged": len(seen), "in_a_meeting": _sum([t for t, _r in during]), "not_in_one": _sum(rest), "not_counted": {k: n for k, n in other.items() if n},
                          "nothing_on_the_calendar": [d.isoformat() for d in empty],
                          "rows": [{"date": t["date"].isoformat(), "open": opens.clock(t["open"]), "contract": t.get("contract", ""), "pnl": t["pnl"], "from": f"{r[1]:%H:%M}", "to": f"{r[2]:%H:%M}"} for t, r in during]}, indent=1))
        return 0
    if why:
        print(f"The calendar wasn't read: {why}. " + (f"This goes by {where}, so a meeting added or moved later that day isn't seen." if have else "Kit has no saved copy that covers those days either (it keeps only the last weeks')."))
    if seen:
        print(f"Trades opened during a meeting you'd accepted, {span}: {len(during)} of the {desk.plural(len(seen), 'trade')} that can be judged.")
        for t, r in during[:20]:
            print(f"  {t['date']:%a} {kd.fmt(t['date'])} {opens.clock(t['open'])}  {_usd(t['pnl']):>11}  {t.get('contract', '')}  in the {r[1]:%H:%M} to {r[2]:%H:%M} meeting")
        if len(during) > 20:
            print(f"  and {len(during) - 20} more (--json has them all)")
        if during:
            m, o = _sum([t for t, _r in during]), _sum(rest)
            print(f"Those made {_usd(m['pnl'])} together, {_usd(m['each'])} each" + (f"; the other {o['trades']} made {_usd(o['pnl'])}, {_usd(o['each'])} each" if rest else "") + ", before fees."
                  + ("" if m["trades"] >= LEAST else " Too few to go by."))
        said = [f"{n} during {w}" for k, w in OTHER for n in (other[k],) if n]
        if said:
            print("Not counted as meetings: " + "; ".join(said) + ".")
        if empty:
            print(f"The calendar has nothing at all on {desk.plural(len(empty), 'of those days', 'of those days')}, which may mean a free day or a calendar that doesn't go back that far: "
                  + ", ".join(kd.fmt(d) for d in empty[:6]) + (f" and {len(empty) - 6} more" if len(empty) > 6 else "") + ".")
    if short:
        print(short)
    if len(timed) < len(trades):
        print(f"Can't be judged: {desk.plural(len(trades) - len(timed), 'trade')} with no open time (kit-tradeinsights opens).")
    if dark:
        print(f"Can't be judged: {desk.plural(len(dark), 'trade')} on {desk.plural(len({t['date'] for t in dark}), 'day')} with no calendar to read.")
    print("Times are Eastern. The calendar says what you accepted, not whether you were there. A review of what you did; it never suggests a trade.")
    return 0
