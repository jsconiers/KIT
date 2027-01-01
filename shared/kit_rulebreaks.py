"""kit_rulebreaks: when each of your own trading rules breaks (1.10.1), over the trades in your journals. Personal. It reviews what
happened; it never suggests a trade, and Kit places no orders.

  kit-tradeinsights rule breaks [N | "RULE"] [--days 90 | --month YYYY-MM | --from D --to D] [--by-close] [--json]
        each rule in journal/rules.md, or the one you name: the trades that broke it by the hour they were opened, and by what came
        just before (the day's first trade, a win, a loss, or a trade larger than the one before it), each beside all the trades
        of that hour or kind, so a busy hour isn't taken for a weak one

  breaks(rule, days, by_close=False)   {"trades", "broke", "cant", "no_open", "hours": {hour: [broke, trades]}, "before": {...}, "larger": [broke, trades]}

A break is a trade the rule would have stopped or cut (kit_traderule.judge). What came before a trade is the last one closed by the
time it was opened; without an open time neither the hour nor that can be told, and the trade is counted apart. Standard library only.
"""
import json

import kit_traderule as tr

BEFORE = ("the day's first trade", "after a win", "after a loss", "after one that came out even", "while the day's earlier ones were still open")
LEAST = 5
OWN = {"after": "the time of day", "before": "the time of day", "flat": "the time of day", "losses": "what came before", "wins": "what came before", "cooloff": "what came before"}


def breaks(rule, days, by_close=False):
    out = {"trades": 0, "broke": 0, "cant": 0, "no_open": 0, "hours": {}, "before": {}, "larger": [0, 0]}
    for day in days:
        trades = sorted(day["trades"], key=lambda t: (t["close"], t.get("open") or 0))          # judge's own order, so row and trade go together
        for n, (t, r) in enumerate(zip(trades, tr.judge(rule, day, by_close))):
            out["trades"] += 1
            if r["verdict"] == "unknown":
                out["cant"] += 1
                continue
            hit = r["verdict"] in ("stopped", "smaller")
            out["broke"] += hit
            at = t.get("open") if t.get("open") is not None else t["close"] if by_close else None
            if at is None:
                out["no_open"] += hit
                continue
            done = [x for k, x in enumerate(trades) if k != n and x["close"] <= at and (k < n or x["close"] < t["close"])]
            earlier = any(k != n and (x.get("open") if x.get("open") is not None else x["close"]) < at for k, x in enumerate(trades))
            last = done[-1] if done else None
            kind = BEFORE[(1 if last["pnl"] > 0 else 2 if last["pnl"] < 0 else 3) if last else 4 if earlier else 0]
            groups = [out["hours"].setdefault(at // 60, [0, 0]), out["before"].setdefault(kind, [0, 0])]
            if len(done) > 1 and done[-1].get("qty") and done[-2].get("qty") and done[-1]["qty"] > done[-2]["qty"]:
                groups.append(out["larger"])
            for g in groups:
                g[0] += hit
                g[1] += 1
    return out


def lines(rule, got):
    import kit_desk as desk
    left = got["trades"] - got["cant"]
    out = [f"{got['broke']} of the {desk.plural(left, 'trade')} it can judge broke it" + (f"; {got['cant']} it can't" if got["cant"] else "") + "." if left else f"It can't judge any of the {desk.plural(got['trades'], 'trade')}: the journal doesn't have what it needs."]
    if not got["broke"]:
        return out
    w = lambda pair: f"{pair[0]} of {pair[1]}"  # noqa: E731
    hours = [(h, v) for h, v in sorted(got["hours"].items()) if v[0]]
    if hours:
        out.append("  By the hour it was opened: " + "; ".join(f"{h}:00 to {h}:59, {w(v)}" for h, v in hours))
        out.append("  By what came just before: " + "; ".join(f"{k}, {w(got['before'][k])}" for k in BEFORE if got["before"].get(k, [0])[0]))
        if got["larger"][0]:
            out.append(f"  After a trade larger than the one before it: {w(got['larger'])} (these are in the line above too)")
    if got["no_open"]:
        out.append(f"  {got['no_open']} of the breaks {'has' if got['no_open'] == 1 else 'have'} no open time, so the hour and what came before can't be told (--by-close goes by when it closed).")
    if rule["kind"] in OWN:
        out.append(f"  The rule is itself about {OWN[rule['kind']]}, so that line says how it's built as much as when you slip.")
    if got["broke"] < LEAST:
        out.append(f"  Fewer than {LEAST} breaks: too few to be a habit.")
    return out


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_tradereview
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, by_close, days_opt = desk.flag(argv, "--json"), desk.flag(argv, "--by-close"), desk.opt(argv, "--days")
    a, b = kit_tradereview._span(argv, int(desk.number(days_opt, "--days", 5, 730, True)) if days_opt else 90)
    if any(x.startswith("--") for x in argv):
        raise desk.Fail('kit-tradeinsights rule breaks [N | "RULE"] [--days 90 | --month YYYY-MM | --from D --to D] [--by-close] [--json]')
    mine = tr.listed(ti)
    if argv:
        rules, cant = [tr.pick(ti, " ".join(argv), mine, desk)], []
    elif not mine:
        print('No rules in journal/rules.md. Put yours there, one to a line, or give one in words: kit-tradeinsights rule breaks "no new trade after 12:30".')
        return 0
    else:
        rules, cant = [(w, r) for w, r, _why in mine if r], [w for w, r, _why in mine if not r]
    days = ti.read_days(a, b)
    got = [(w, r, breaks(r, days, by_close)) for w, r in rules]
    if as_json:
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "by_close": by_close, "rules": [dict(g, words=w, rule=r["says"]) for w, r, g in got], "not_read": cant}, indent=1))
        return 0
    if not any(d["trades"] for d in days):
        print(f"No trades in the journals from {kd.fmt(a)} to {kd.fmt(b)}.")
        return 0
    print(f"When your rules break, {kd.fmt(a)} to {kd.fmt(b)}:")
    for w, r, g in got:
        print(f"{r['says']}")
        print("\n".join("  " + x for x in lines(r, g)))
    if cant:
        print("Not a kind of rule Kit can run: " + "; ".join(cant) + ".")
    print("\"Broke\" means the rule, as Kit reads it, would have stopped the trade or made it smaller. A review of trades already made: never advice, and Kit places no orders.")
    return 0
