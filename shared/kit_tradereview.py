"""kit_tradereview: three reviews of your own trading habits (1.9.7), each a subcommand of kit-tradeinsights. From your own journals and
what you tell it. Reviews of what you did: Kit places no order, fetches no price, and never suggests a trade.

  kit-tradeinsights passed [--month YYYY-MM | --from D --to D]
  kit-tradeinsights passed add [DAY] HH:MM SETUP [--why TEXT] [--then +140]
        the trade you didn't take: setups that met your rules and that you let go, and what came of them (as you looked it up)
  kit-tradeinsights size [--set N] [--days 90]
        does your size follow your rules? the size of each trade after a win, after a loss, and late in the day, against the size you set
  kit-tradeinsights near [--days 90] [--trips 9] [--stop 13:00] [--within 15] [--max-size N]
        the rule you almost broke: trades and days within a step of your own limits, by size, count, or time

The marks are journal/reviews.json, beside the journals. Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_desk as desk

LEAST = 5
LATE = 12 * 60


def _marks(ti, write=False):
    d = desk.load(ti.JOURNAL / "reviews.json", "kit-tradeinsights", {"satout": {}, "exits": {}}, write) if (write or (ti.JOURNAL / "reviews.json").exists()) else {"satout": {}, "exits": {}}
    d.setdefault("passed", [])
    d.setdefault("limits", {})
    return d


def _usd(n):
    return f"{'-' if n < 0 else '+'}${abs(n):,.0f}"


def _clock(m):
    return f"{m // 60}:{m % 60:02d}"


def _signed(s):
    m = re.fullmatch(r"([+\-\u2212]?)\$?([\d,]+(?:\.\d+)?)", (s or "").strip())
    if not m:
        raise desk.Fail(f"an amount is like +120 or -80, not {s!r}")
    return float(m.group(2).replace(",", "")) * (-1 if m.group(1) in ("-", "\u2212") else 1)


def _span(argv, days=90):
    frm, to, month = desk.opt(argv, "--from"), desk.opt(argv, "--to"), desk.opt(argv, "--month")
    if month:
        try:
            a = dt.datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise desk.Fail("--month is like 2026-12")
        nxt = (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return a, nxt - dt.timedelta(days=1)
    b = desk.day_of(to, past=True) if to else kd.today()
    return (desk.day_of(frm, past=True) if frm else b - dt.timedelta(days=days)), b


def span_days(argv, days=90):
    """_span, with --days N counted back from --to or from today. With --from or --month it has two beginnings, so it's asked about (1.10.2):
    --days won, and nothing said so."""
    two = next((x for x in ("--from", "--month") if x in argv), "")
    a, b = _span(argv, days)
    n = desk.opt(argv, "--days")
    if n and two:
        raise desk.Fail(f"--days and {two} both say where to begin: give one of them")
    return (b - dt.timedelta(days=int(desk.number(n, "--days", 5, 730, True))) if n else a), b


# ------------------------------------------------------------------ the trade you didn't take (o27)
def cmd_passed(ti, argv):
    why, then = desk.opt(argv, "--why", ""), desk.opt(argv, "--then")
    usage = 'kit-tradeinsights passed [--month YYYY-MM | --from D --to D] | passed add [DAY] HH:MM SETUP [--why TEXT] [--then +140] | passed then N +140 | passed drop N'
    if argv[:1] == ["add"]:
        rest = argv[1:]
        day = kd.today()
        if rest and not re.fullmatch(r"\d{1,2}:\d{2}", rest[0]):
            day = desk.day_of(rest.pop(0), past=True)
        if len(rest) < 2 or not re.fullmatch(r"\d{1,2}:\d{2}", rest[0]):
            raise desk.Fail(usage)
        setup = ti.setup_in(" ".join(rest[1:])) or " ".join(rest[1:]).lower()[:40]
        d = _marks(ti, True)
        n = max([r["id"] for r in d["passed"]] + [d.get("passed_last", 0)]) + 1
        d["passed_last"] = n
        d["passed"].append({"id": n, "day": day.isoformat(), "at": rest[0], "setup": setup, "why": " ".join(why.split())[:200], "then": _signed(then) if then else None})
        desk.save(ti.JOURNAL / "reviews.json", d, "kit-tradeinsights")
        print(f"{n}. {kd.fmt(day)} {rest[0]}, {setup}: passed on" + (f" ({why})" if why else "") + (f"; it went on to {_usd(_signed(then))}" if then else "; what it did next isn't noted yet: passed then N +140"))
        return 0
    if argv[:1] in (["then"], ["drop"]):
        d = _marks(ti, True)
        r = next((r for r in d["passed"] if len(argv) > 1 and str(r["id"]) == argv[1]), None)
        if not r or len(argv) != (3 if argv[0] == "then" else 2):
            raise desk.Fail(usage if r else f"no passed setup {argv[1] if len(argv) > 1 else ''}".strip())
        if argv[0] == "then":
            r["then"] = _signed(argv[2])
        else:
            d["passed"].remove(r)
        desk.save(ti.JOURNAL / "reviews.json", d, "kit-tradeinsights")
        print(f"{r['id']}. {r['setup']}: " + (f"it went on to {_usd(r['then'])}" if argv[0] == "then" else "taken off"))
        return 0
    a, b = _span(argv)
    desk.done(argv, usage)
    rows = [r for r in _marks(ti)["passed"] if a.isoformat() <= r["day"] <= b.isoformat()]
    if not rows:
        print(f"No setup you passed on is noted from {kd.fmt(a)} to {kd.fmt(b)}. kit-tradeinsights passed add HH:MM SETUP --why TEXT")
        return 0
    taken = {}
    for day in ti.read_days(a, b):
        for t in day["trades"]:
            if t.get("setup"):
                taken.setdefault(t["setup"], []).append(t["pnl"])
    print(f"Setups that met your rules and that you passed on, {kd.fmt(a)} to {kd.fmt(b)}:")
    for r in sorted(rows, key=lambda r: (r["day"], r["at"])):
        print(f"  {r['id']}. {kd.fmt(dt.date.fromisoformat(r['day']))} {r['at']} {r['setup']}" + (f": {r['why']}" if r["why"] else "") + (f"; then {_usd(r['then'])}" if r["then"] is not None else "; not looked up"))
    known = [r for r in rows if r["then"] is not None]
    by = {}
    for r in known:
        by.setdefault(r["setup"], []).append(r["then"])
    for setup, v in sorted(by.items()):
        mine = taken.get(setup, [])
        print(f"{setup}: {len(v)} passed, {sum(1 for x in v if x > 0)} would have paid, {_usd(sum(v))} together"
              + (f"; the {len(mine)} you took made {_usd(sum(mine))}, {_usd(sum(mine) / len(mine))} each" if mine else "; none taken in this period to set beside them")
              + ("" if len(v) >= LEAST else "  (too few to go by)"))
    if known:
        total = sum(r["then"] for r in known)
        print(f"{len(rows)} passed, {len(known)} looked up: {sum(1 for r in known if r['then'] > 0)} would have paid, {_usd(total)} together. "
              + ("Passing cost you." if total > 0 else "Passing saved you." if total < 0 else "Passing made no difference."))
    else:
        print(f"{len(rows)} passed, none looked up yet: kit-tradeinsights passed then N +140")
    print("What you noted, as you looked it up. A review, not advice.")
    return 0


# ------------------------------------------------------------------ does your size follow your rules? (n41)
def _sized(ti, a, b):
    """Each day's trades that carry a size, in order, with what came before each: [(day, trade, before)], before in first/win/loss/even."""
    out, bare = [], 0
    for day in ti.read_days(a, b):
        prev = None
        for t in day["trades"]:
            if t.get("qty"):
                out.append((day["date"], t, "first" if prev is None else "win" if prev["pnl"] > 0 else "loss" if prev["pnl"] < 0 else "even"))
            else:
                bare += 1
            prev = t
    return out, bare


def cmd_size(ti, argv):
    setn, days = desk.opt(argv, "--set"), int(desk.number(desk.opt(argv, "--days", "90"), "--days", 5, 730, True))
    desk.done(argv, "kit-tradeinsights size [--set N] [--days 90]")
    if setn:
        d = _marks(ti, True)
        d["limits"]["size"] = int(desk.number(setn, "--set", 1, 1000, True))
        desk.save(ti.JOURNAL / "reviews.json", d, "kit-tradeinsights")
    size = _marks(ti)["limits"].get("size")
    if not size:
        raise desk.Fail("what size did you set? kit-tradeinsights size --set 2 (contracts a trade), once")
    t = kd.today()
    rows, bare = _sized(ti, t - dt.timedelta(days=days), t)
    if not rows:
        print(f"The size you set: {size}. No trade in the last {days} days' journals carries a size (a Qty, Contracts, or Size column in the trade table).")
        return 0
    print(f"The size you set: {size}. The last {days} days: {desk.plural(len(rows), 'trade')} with a size in the journal" + (f" ({bare} without)" if bare else "") + ".")
    groups = (("the first trade of the day", [x for x in rows if x[2] == "first"]), ("after a win", [x for x in rows if x[2] == "win"]),
              ("after a loss", [x for x in rows if x[2] == "loss"]), ("after one that broke even", [x for x in rows if x[2] == "even"]), (f"after {_clock(LATE)}", [x for x in rows if (x[1]["open"] if x[1].get("open") is not None else x[1]["close"]) >= LATE]))
    flags = 0
    for name, g in groups:
        if not g:
            continue
        over = [x for x in g if x[1]["qty"] > size]
        avg = sum(x[1]["qty"] for x in g) / len(g)
        mark = len(g) >= LEAST and len(over) * 4 > len(g)
        flags += mark
        print(f"  {name}: {desk.plural(len(g), 'trade')}, {avg:.1f} on average, {len(over)} above your size" + ("  LARGER THAN YOU SET" if mark else "" if len(g) >= LEAST else "  (too few to go by)"))
    over = [x for x in rows if x[1]["qty"] > size]
    if over:
        print(f"Above your size {desk.plural(len(over), 'time')} in all; those trades made {_usd(sum(x[1]['pnl'] for x in over))} together.")
    else:
        print("Never above the size you set.")
    print("From your own journals, before fees. A review of what you did; it never suggests a trade.")
    return 1 if flags else 0


# ------------------------------------------------------------------ the rule you almost broke (n42)
def cmd_near(ti, argv):
    days = int(desk.number(desk.opt(argv, "--days", "90"), "--days", 5, 730, True))
    trips = int(desk.number(desk.opt(argv, "--trips", "9"), "--trips", 1, 200, True))
    stop, within, maxs = desk.opt(argv, "--stop", "13:00"), int(desk.number(desk.opt(argv, "--within", "15"), "--within", 1, 120, True)), desk.opt(argv, "--max-size")
    desk.done(argv, "kit-tradeinsights near [--days 90] [--trips 9] [--stop 13:00] [--within 15] [--max-size N]")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", stop)
    if not m:
        raise desk.Fail("--stop is a time, like 13:00")
    stop_m = int(m.group(1)) * 60 + int(m.group(2))
    size = int(desk.number(maxs, "--max-size", 1, 1000, True)) if maxs else _marks(ti)["limits"].get("size")
    t = kd.today()
    rows = [d for d in ti.read_days(t - dt.timedelta(days=days), t) if d["trades"]]
    if not rows:
        print(f"No trades in the last {days} days' journals.")
        return 0
    close = {}
    count = [(d["date"], len(d["trades"])) for d in rows if trips - 1 <= len(d["trades"]) <= trips]
    for day, n in count:
        close.setdefault(day, []).append("count")
    late = [(d["date"], x) for d in rows for x in d["trades"] if stop_m - within <= x["close"] < stop_m]
    for day, _x in late:
        close.setdefault(day, []).append("time")
    big = [(d["date"], x) for d in rows for x in d["trades"] if size and x.get("qty") == size and size > 1] if size else []
    over = [(d["date"], len(d["trades"])) for d in rows if len(d["trades"]) > trips]
    print(f"Within a step of your own limits, the last {days} days ({desk.plural(len(rows), 'day')} traded):")
    print(f"  Count (at most {trips} round trips): " + (f"{desk.plural(len(count), 'day')} with {trips - 1} or {trips}: " + ", ".join(f"{d:%a} {kd.fmt(d)} ({n})" for d, n in count[:8]) if count else f"no day came within one of {trips}")
          + (f"; {desk.plural(len(over), 'day')} went past it" if over else ""))
    print(f"  Time (the {stop} stop): " + (f"{desk.plural(len(late), 'trade')} closed in the last {within} minutes before it, {_usd(sum(x['pnl'] for _d, x in late))} together: "
                                             + ", ".join(f"{d:%a} {kd.fmt(d)} {_clock(x['close'])}" for d, x in late[:8]) if late else f"no trade closed in the last {within} minutes before it"))
    if size and size > 1:
        for day, _x in big:
            close.setdefault(day, []).append("size")
        print(f"  Size (at most {size}): " + (f"{desk.plural(len(big), 'trade')} at {size}, {_usd(sum(x['pnl'] for _d, x in big))} together" if big else f"no trade at {size}"))
    else:
        print("  Size: no size limit to set them beside (kit-tradeinsights size --set N, or --max-size N).")
    two = sorted((d, sorted(set(w))) for d, w in close.items() if len(set(w)) > 1)
    if two:
        print("Close on two or more the same day: " + "; ".join(f"{d:%a} {kd.fmt(d)} ({', '.join(w)})" for d, w in two[:8]))
    near_days = len(close)
    print(f"{desk.plural(near_days, 'day')} of {len(rows)} came within a step of a limit. A review of habits, from your own journals. It is never advice.")
    return 1 if near_days else 0
