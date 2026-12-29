"""kit_tradefees: what fees took (1.9.11), for `kit-tradeinsights fees`. Personal: from your own journals, and it only reads.

  kit-tradeinsights fees [--days 90 | --month YYYY-MM | --from D --to D] [--json]
        fees against gross, by month and for each round trip

A day counts when its journal gives both sides:

  the gross    its own gross total, else the sum of its table of your trades (when the table has every round trip the journal says
               there were, and isn't already after fees)
  the fees     its own fee total, else its table's Fees column when every trade has one, else the gross less the fee-inclusive total

A day whose journal gives no fees, gives them as an estimate, or whose figures don't go together is left out and said, with why.
Nothing is estimated, and no other day's rate is used for it. Tables under the trail guard, a bot, or the agentic account aren't
yours and are skipped, as they are everywhere in kit-tradeinsights.

  day(ti, d)       {"date", "gross", "fees", "trips", "how"} for one of kit-tradeinsights' days, or {"date", "trips", "why"}
Standard library and Kit's own parts only.
"""
import json
import re

import kit_daily as kd
import kit_mdtable

USAGE = "kit-tradeinsights fees [--days 90 | --month YYYY-MM | --from D --to D] [--json]"
FEE = r"(?:total )?(?:fees?|commissions?)(?: (?:and|&|\+) (?:fees?|commissions?))?(?: (?:paid|total|today))?"
FEE_LABEL = re.compile(FEE + r"$")
FEE_LINE = re.compile(r"^\s*(?:[-*]\s+)?\**" + FEE + r"\**\s*:\s*\**\s*(.+)$", re.I)
NET_LABEL = re.compile(r"fee-inclusive|net p&l|net, fee|after fees")
GROSS_LABEL = re.compile(r"\bgross\b|before fees")
GUESS = re.compile(r"~|≈|\babout\b|\bapprox|\best(?:\.|imate|imated)?\b", re.I)
HEADLINE_NET = re.compile(r"fee-inclusive p&l (?:was|of)\s*\**([+\-−]?\$[0-9,.]+)", re.I)
HOW = {"given": "the journal's own fee total", "column": "the trade table's Fees column", "less": "the gross less the fee-inclusive total"}


def _label(cell):
    return re.sub(r"\s*\([^)]*\)", "", kit_mdtable.name(cell)).strip(" :")


def _figures(ti, text):
    """What the journal's own tables and lines say, outside the sections that aren't your trading."""
    out = {"net": None, "gross": None, "fees": None, "guess": False, "trips": None, "after_fees": False, "column": []}
    for t in kit_mdtable.tables(text):
        if ti.SKIP_SECTION.search(t.heading or ""):
            continue
        close = next((i for i, n in enumerate(t.names) if re.match(r"(?:close|closed)\b", n)), None)
        pnl = next((i for i, n in enumerate(t.names) if re.search(r"p&l|pnl", n) and "cumul" not in n), None)
        if close is not None and pnl is not None:         # the table of your trades
            out["after_fees"] = out["after_fees"] or bool(re.search(r"\bnet\b|after fees|fee-inclusive", t.names[pnl]))
            col = next((i for i, n in enumerate(t.names) if FEE_LABEL.fullmatch(_label(n))), None)
            for r in t.rows:
                if ti.minutes(r[close]) is not None and ti.money(r[pnl]) is not None:
                    out["column"].append(None if col is None or GUESS.search(r[col]) else ti.money(r[col]))
            continue
        for r in t.rows:
            if len(r) < 2:
                continue
            name, v = _label(r[0]), ti.money(r[1])
            if re.fullmatch(r"(?:number of )?round[- ]trips?", name) and re.fullmatch(r"\W*\d+\W*", r[1]) and out["trips"] is None:
                out["trips"] = int(re.sub(r"\D", "", r[1]))
            if v is None:
                continue
            if FEE_LABEL.fullmatch(name):
                if GUESS.search(r[0] + " " + r[1]):
                    out["guess"] = True
                elif out["fees"] is None:
                    out["fees"] = abs(v)
            elif NET_LABEL.search(name):
                out["net"] = v if out["net"] is None else out["net"]
            elif GROSS_LABEL.search(name):
                out["gross"] = v if out["gross"] is None else out["gross"]
    section = ""
    for ln in text.splitlines():
        if ln.startswith("#"):
            section = ln
        m = FEE_LINE.match(ln) if not ti.SKIP_SECTION.search(section) else None
        v = ti.money(m.group(1)) if m else None
        if v is not None and out["fees"] is None:
            if GUESS.search(m.group(1)):
                out["guess"] = True
            else:
                out["fees"] = abs(v)
    if out["net"] is None:
        m = HEADLINE_NET.search(text)
        out["net"] = ti.money(m.group(1)) if m else None
    return out


def day(ti, d):
    f = _figures(ti, kd.read(ti.JOURNAL / f"{d['date'].isoformat()}.md"))
    n = len(d["trades"])
    out = {"date": d["date"], "trips": f["trips"] or n}
    column = f["column"] if f["column"] and all(x is not None for x in f["column"]) else None
    fees, how = (f["fees"], "given") if f["fees"] is not None else (round(sum(abs(x) for x in column), 2), "column") if column else (None, "less")
    if fees is None and f["guess"]:
        return dict(out, why="its fee figure is an estimate")
    if fees is None and f["net"] is None:
        return dict(out, why="it gives no fees, and no fee-inclusive total")
    gross = f["gross"]
    if gross is None and not n:
        return dict(out, why="it has no table of your trades, and no gross total")
    if gross is None and f["trips"] and f["trips"] != n:
        return dict(out, why=f"its table has {n} of the {f['trips']} round trips it counts, so the gross can't be told")
    if gross is None and f["after_fees"]:
        if fees is None:
            return dict(out, why="its trade table is after fees already, and it gives neither the fees nor the gross")
        gross = sum(t["pnl"] for t in d["trades"]) + fees
    if gross is None:
        gross = sum(t["pnl"] for t in d["trades"])
    if fees is None:
        fees = round(gross - f["net"], 2)
        if fees < 0:
            return dict(out, why="its fee-inclusive total is more than its gross, so the two don't go together")
    return dict(out, gross=round(gross, 2), fees=fees, how=how)


def add(rows):
    gross, fees, trips = (round(sum(r[k] for r in rows), 2) for k in ("gross", "fees", "trips"))
    return {"days": len(rows), "trips": int(trips), "gross": gross, "fees": fees, "net": round(gross - fees, 2),
            "share_of_gross": round(100 * fees / gross, 1) if gross > 0 else None,
            "fees_a_trip": round(fees / trips, 2) if trips else None, "gross_a_trip": round(gross / trips, 2) if trips else None}


def _usd(n):
    return f"{'-' if n < 0 else '+'}${abs(n):,.2f}"


def cmd(ti, argv):
    import datetime as dt

    import kit_desk as desk
    import kit_tradereview as tr
    import kit_undo
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    days = int(desk.number(desk.opt(argv, "--days", "90"), "--days", 1, 3660, True))
    a, b = tr._span(argv, days)
    desk.done(argv, USAGE)
    if a > b:
        raise desk.Fail(f"{kd.fmt(a)} is after {kd.fmt(b)}")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    kit_undo.none("it only reads")
    all_days = ti.read_days(a, b)
    rows = [day(ti, d) for d in all_days if d["trades"]]
    totals = [r for r in (day(ti, d) for d in all_days if not d["readable"]) if "fees" in r and r["trips"]]       # no table of trades, and the day's own totals all the same
    rows = sorted(rows + totals, key=lambda r: r["date"])
    known, left = [r for r in rows if "fees" in r], [r for r in rows if "why" in r]
    blank = [d["date"] for d in all_days if not d["readable"] and d["date"] not in {r["date"] for r in totals}]
    months = {}
    for r in known:
        months.setdefault(r["date"].strftime("%Y-%m"), []).append(r)
    if as_json:
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "months": {m: add(rs) for m, rs in sorted(months.items())}, "total": add(known) if known else None,
                          "how": {k: sum(r["how"] == k for r in known) for k in HOW}, "left_out": [{"date": r["date"].isoformat(), "trips": r["trips"], "why": r["why"]} for r in left],
                          "no_trade_table": [d.isoformat() for d in blank]}, indent=1))
        return 0
    span = f"{kd.fmt(a)} to {kd.fmt(b)}"
    if not rows:
        print(f"No trades in the journals from {span}.")
    elif not known:
        print(f"What fees took, {span}: it can't be told. None of the {desk.plural(len(rows), 'day')} you traded has a journal that gives them.")
    else:
        t = add(known)
        print(f"What fees took, {span}: ${t['fees']:,.2f} on {desk.plural(t['trips'], 'round trip')} over {desk.plural(t['days'], 'day')}, ${t['fees_a_trip']:,.2f} a round trip.")
        print(f"Gross {_usd(t['gross'])}, after fees {_usd(t['net'])}. " + (f"Fees took {t['share_of_gross']:g}% of the gross." if t["share_of_gross"] is not None else "The gross wasn't a gain, so there's no share of it to give: the fees came on top."))
        print(f"\n  {'Month':<9} {'Trips':>5} {'Gross':>13} {'Fees':>11} {'Of gross':>9}   A round trip: gross, fees")
        for m, rs in sorted(months.items()):
            x = add(rs)
            print(f"  {dt.date.fromisoformat(m + '-01'):%b-%Y}  {x['trips']:>5} {_usd(x['gross']):>13} {'$' + format(x['fees'], ',.2f'):>11} {(format(x['share_of_gross'], 'g') + '%') if x['share_of_gross'] is not None else '-':>9}   {_usd(x['gross_a_trip'])}, ${x['fees_a_trip']:,.2f}")
        print("\nWhere the fees come from: " + "; ".join(f"{HOW[k]}, {desk.plural(n, 'day')}" for k, n in ((k, sum(r["how"] == k for r in known)) for k in HOW) if n) + ".")
        zero = [r for r in known if r["how"] == "less" and not r["fees"]]
        if zero:
            print(f"On {desk.plural(len(zero), 'day')} the gross and the fee-inclusive total are the same figure, so the fees come out at zero there: " + ", ".join(kd.fmt(r["date"]) for r in zero[:6]) + (f" and {len(zero) - 6} more" if len(zero) > 6 else "") + ".")
    if left:
        print(f"Left out, {desk.plural(len(left), 'day')} ({desk.plural(sum(r['trips'] for r in left), 'round trip')}): the journal doesn't say what the fees were, and Kit doesn't estimate them.")
        for r in left[:8]:
            print(f"  {kd.fmt(r['date'])}: {r['why']}")
        if len(left) > 8:
            print(f"  and {len(left) - 8} more")
    if blank:
        print(f"{desk.plural(len(blank), 'journal')} had no table of your trades to read: " + ", ".join(kd.fmt(d) for d in blank[:6]) + (f" and {len(blank) - 6} more" if len(blank) > 6 else "") + ".")
    print("From your own journals. A review, not advice.")
    return 0
