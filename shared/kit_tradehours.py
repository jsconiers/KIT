"""kit_tradehours: your trades by half hour and by weekday (1.9.6), for kit-tradeinsights hours. From your own journals only.

  grid(days)        {(start minute, weekday): [P&L, ...]}, by when each trade was opened, or closed when the journal has no open time
  stretch(cells)    the half hour, and the half hour of one weekday, that cost the most, with five trades in it at least

It reviews; Kit places no order and never tells you to trade. Standard library only.
"""
WEEK = ("Mon", "Tue", "Wed", "Thu", "Fri")
OPEN, CLOSE, LEAST = 9 * 60 + 30, 16 * 60, 5


def clock(m):
    return f"{m // 60}:{m % 60:02d}"


def grid(days):
    out = {}
    for d in days:
        for t in d["trades"]:
            at = t["open"] if t.get("open") is not None else t["close"]
            if OPEN <= at < CLOSE + 30:
                out.setdefault(((at - OPEN) // 30 * 30 + OPEN, d["date"].weekday()), []).append(t["pnl"])
    return out


def add(cells, i=None):
    out = {}
    for k, v in cells.items():
        out.setdefault(k[i], []).extend(v)
    return out


def stretch(cells):
    half = {k: v for k, v in add(cells, 0).items() if len(v) >= LEAST}
    one = {k: v for k, v in cells.items() if len(v) >= LEAST}
    worst = lambda d: min(d, key=lambda k: sum(d[k])) if d and min(sum(v) for v in d.values()) < 0 else None  # noqa: E731
    return worst(half), worst(one)


def usd(n):
    return f"{'-' if n < 0 else '+'}${abs(n):,.0f}"


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import datetime as dt
    days = desk.number(desk.opt(argv, "--days", "90"), "--days", 5, 730, True)
    desk.done(argv, "kit-tradeinsights hours [--days 90]")
    t = kd.today()
    rows = ti.read_days(t - dt.timedelta(days=days), t)
    cells = grid(rows)
    n = sum(len(v) for v in cells.values())
    if not n:
        print(f"No trade with a time in the last {days} days' journals.")
        return 0
    guessed = sum(1 for d in rows for x in d["trades"] if x.get("open") is None)
    half, week = add(cells, 0), add(cells, 1)
    last = max(half)
    show = lambda v: f"{len(v):>3} trades, {round(100 * sum(1 for x in v if x > 0) / len(v)):>3}% won, {usd(sum(v)):>8}, {usd(sum(v) / len(v))} each" + ("" if len(v) >= LEAST else "  (too few to go by)")  # noqa: E731
    print(f"The last {days} days: {desk.plural(n, 'trade')}.")
    for name, m in (("First half hour", OPEN), ("Your last half hour", last)):
        if m in half:
            print(f"  {name} ({clock(m)}): {show(half[m])}")
    print("By half hour:")
    for m in sorted(half):
        print(f"  {clock(m):>5}  {show(half[m])}")
    print("By day:")
    for d in sorted(week):
        print(f"  {WEEK[d] if d < 5 else 'Sat'}    {show(week[d])}")
    a, b = stretch(cells)
    if a is None and b is None:
        print(f"No half hour with {LEAST} trades or more has cost you money.")
    else:
        if a is not None:
            print(f"Costs you the most: {clock(a)} to {clock(a + 30)}, {usd(sum(half[a]))} over {len(half[a])} trades.")
        if b is not None:
            print(f"And of one day: {WEEK[b[1]]} {clock(b[0])} to {clock(b[0] + 30)}, {usd(sum(cells[b]))} over {len(cells[b])}.")
    if guessed:
        print(f"{guessed} of them had no open time in the journal, so they go by when they closed.")
    print("From your own journals, before fees. A review, not advice.")
    return 0
