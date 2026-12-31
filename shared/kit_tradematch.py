"""kit_tradematch: which opening fill belongs to which journal trade (1.10.0; it was the middle of kit_tradeopens). It reads no file and
writes none: days and a record in, answers out.

  match(days, rec)          {"matched", "unsure", "unplaced", "unused", "rows"} for the journal trades with no open time. An unsure one fits
                            the record in more than one way, and is never settled by a guess
  place(days, rec)          the rows alone, in the journal's order
  recall(trades, rows)      the times kept before, given back to the trades that closed in that minute
  _mark(trade)              what tells a trade from another of its contract that closed in the same minute

DAYS are kit-tradeinsights' own; REC is kit_tradefills.record's. Standard library only.
"""
import hashlib

from kit_tradefills import clock, contract, differ, minutes, same, terms


def _mark(t):
    """What tells a trade from another of its contract that closed in the same minute, wherever its row is in the journal: a digest of
    its size and its result (1.10.0). Its place among them was all there was, and turning two rows round swapped their times."""
    return hashlib.sha256(f"{t.get('qty')}|{t.get('pnl')}".encode("utf-8")).hexdigest()[:8] if t.get("qty") is not None or t.get("pnl") is not None else ""


def _left(f):
    return (f["qty"] - f["used"]) if f["qty"] else 0.0 if f["used"] else 1.0


def _take(fills, need):
    """Use up NEED contracts of these fills, in order; without a size, the first. What's still needed after."""
    for f in fills:
        room = _left(f)
        if room <= 1e-9:
            continue
        got = room if need is None else min(room, need)
        f["used"] += got if f["qty"] else 1.0
        if need is None:
            return 0.0
        need -= got
        if need <= 1e-9:
            return 0.0
    return need or 0.0


def _known(day, fills, trips):
    """Set aside what the trades with an open time used already (1.9.10), the whole of each trade's size (1.10.0: a trade of two, filled
    a minute apart, set aside only the first, and the second was given to a later trade)."""
    short = []
    for t in day["trades"]:
        if t.get("open") is None:
            continue
        me = terms(t.get("contract"))
        trip = next((x for x in trips if not x["used"] and x["open"] == t["open"] and x["close"] is not None and abs(x["close"] - t["close"]) <= 1
                     and (not x["strike"] or not me["strike"] or same(x, me))), None)
        if trip:
            trip["used"] = True
        need = _take([f for f in fills if f["at"] == t["open"] and (not me["strike"] or same(f, me))], float(t.get("qty") or 0) or None)
        if need and me["strike"]:
            short.append((t, me, need))
    for t, me, need in short:                             # after every trade has had the fills of its own minute
        _take([f for f in fills if t["open"] < f["at"] <= t["close"] and same(f, me)], need)


def _kinds(found):
    """The different contracts among fills or trips of one strike, each as it's named."""
    out = []
    for f in sorted(found, key=lambda f: (not f.get("symbol")) + (not f.get("expiry"))):       # the ones that say most first: one that says nothing is like any of them
        if not any(not differ(f, g) for g in out):
            out.append(f)
    return [" ".join(x for x in (f.get("symbol"), "{1:02d}/{2:02d}".format(*f["expiry"]) if f.get("expiry") else "") if x) for f in out]


def match(days, rec):
    """What the record says of the journal trades with no open time (1.10.0): {"matched", "unsure", "unplaced", "unused"}. A row is the
    trade's day, close and contract, with its open time or why it has none. UNSURE is a trade the record fits in more than one way, which
    is never settled by a guess. UNUSED is the opening fills no trade in the journal took. DAYS are kit-tradeinsights' own."""
    fills, trips, rows = {}, {}, []
    for f in rec["fills"]:
        if f["effect"] == "open":
            fills.setdefault(f["date"], []).append(dict(f, used=0.0))
    for t in rec["trips"]:
        trips.setdefault(t["date"], []).append(dict(t, used=False))
    for v in fills.values():
        v.sort(key=lambda f: f["at"])
    for d in days:
        _known(d, fills.get(d["date"], []), trips.get(d["date"], []))
    for d in days:
        nth, todo = {}, []
        for t in sorted(d["trades"], key=lambda t: t["close"]):
            key = (clock(t["close"]), contract(t.get("contract")))
            nth[key] = nth.get(key, -1) + 1
            if t.get("open") is None:
                todo.append((key, t, {"date": d["date"].isoformat(), "close": key[0], "contract": t.get("contract", ""), "open": None, "why": "", "nth": nth[key], "mark": _mark(t), "unsure": False}))
        rows += [x[2] for x in todo]
        while todo:                                       # of trades that closed together, the one whose size is the next fill's goes first, whichever row is higher
            tied = [x for x in todo if x[0] == todo[0][0]]
            nxt = next((f for f in fills.get(d["date"], []) if len(tied) > 1 and _left(f) > 1e-9 and f["at"] <= tied[0][1]["close"] and same(f, terms(tied[0][1].get("contract")))), None)
            one = next((x for x in tied if nxt and x[1].get("qty") and float(x[1]["qty"]) == _left(nxt)), tied[0])
            todo = [x for x in todo if x is not one]
            _match_one(one[1], one[2], fills.get(d["date"]), trips.get(d["date"]))
    return {"matched": [r for r in rows if r["open"]], "unsure": [r for r in rows if r["unsure"]], "unplaced": [r for r in rows if not r["open"] and not r["unsure"]], "rows": rows,
            "unused": [f for _d, v in sorted(fills.items()) for f in v if not f["used"]]}


def _match_one(t, row, fills, trips):
    me, unsure = terms(t.get("contract")), "the record has the {} under more than one symbol or date ({}), and the journal's row doesn't say which"
    if fills is None and trips is None:
        row["why"] = "the record has nothing for that day"
        return
    near = [x for x in trips or [] if not x["used"] and x["close"] is not None and abs(x["close"] - t["close"]) <= 1 and x["open"] <= t["close"] and (not x["strike"] or not me["strike"] or same(x, me))]
    kinds = _kinds([x for x in near if x["strike"]]) if me["strike"] else []
    if len(kinds) > 1:
        row.update(unsure=True, why=unsure.format(me["strike"] + me["side"], ", ".join(kinds)))
        return
    if near:
        near[0]["used"] = True
        row["open"] = clock(near[0]["open"])
        return
    if not me["strike"]:
        row["why"] = "the journal's row names no contract (a strike and C or P)"
        return
    mine = [f for f in fills or [] if same(f, me) and f["at"] <= t["close"] and _left(f) > 1e-9]
    if not mine:
        row["why"] = f"the record has no opening fill of the {me['strike']}{me['side']} before {clock(t['close'])} that an earlier trade didn't take"
        return
    kinds = _kinds(mine)
    if len(kinds) > 1:
        row.update(unsure=True, why=unsure.format(me["strike"] + me["side"], ", ".join(kinds)))
        return
    row["open"] = clock(mine[0]["at"])
    _take(mine, float(t.get("qty") or 0) or None)         # the fills this trade used up: its own size when the journal has one, else the first


def place(days, rec):
    """Each journal trade that has no open time, in the journal's order, and the one the record gives it."""
    return match(days, rec)["rows"]


def _nth(r):
    return r["nth"] if isinstance(r.get("nth"), int) else 0


def recall(trades, rows):
    """The trades that closed in one minute, and the times kept for it. A kept time goes to one trade at most: to the one whose mark it
    has, by its place among them when it was kept before there were marks, and to one that has changed since only when nothing else fits."""
    def give(i, j):
        t, r = trades[i][0], rows[j][0]
        found[i], used[j] = True, True
        at = minutes(r.get("open"))
        if t.get("open") is None and at is not None and at <= t["close"]:
            t["open"], t["open_from"] = at, "you" if r.get("from") == "you" else "broker"
    found, used = [False] * len(trades), [False] * len(rows)
    fits = lambda i, j: not used[j] and same(trades[i][1], rows[j][1])  # noqa: E731
    for test in (lambda i, j: rows[j][0].get("mark") and rows[j][0]["mark"] == _mark(trades[i][0]) and _nth(rows[j][0]) == trades[i][2],
                 lambda i, j: rows[j][0].get("mark") and rows[j][0]["mark"] == _mark(trades[i][0]),
                 lambda i, j: not rows[j][0].get("mark") and _nth(rows[j][0]) == trades[i][2]):
        for i in range(len(trades)):
            j = next((j for j in range(len(rows)) if fits(i, j) and test(i, j)), None) if not found[i] else None
            if j is not None:
                give(i, j)
    for i in range(len(trades)):                          # a size or a result corrected in the journal since: that trade's, when there's no other it could be
        if not found[i]:
            left = [j for j in range(len(rows)) if fits(i, j) and rows[j][0].get("mark")]
            alike = [k for k in range(len(trades)) if not found[k] and same(trades[k][1], trades[i][1])]
            if len(left) == 1 and len(alike) == 1:
                give(i, left[0])
    if len(rows) == 1 and not used[0]:                    # a time kept for another contract is this trade's only when one of the two names no contract (1.9.10)
        for i in range(len(trades)):
            if not found[i] and not used[0] and not (trades[i][1]["strike"] and rows[0][1]["strike"]) and not differ(trades[i][1], rows[0][1]):
                give(i, 0)
