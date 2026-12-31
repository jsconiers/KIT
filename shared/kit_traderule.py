"""kit_traderule: what one of your own written rules would have done (1.9.8), over the trades in your journals.

  kit-tradeinsights rule                              the rules in journal/rules.md, numbered, each as Kit reads it
  kit-tradeinsights rule N | "RULE" [--days 90 | --month YYYY-MM | --from D --to D] [--by-close] [--json]
        that rule, run over each past journal day: the trades it would have left alone, the ones it would have stopped (and what
        they made or lost), and the ones it can't judge because the journal doesn't have what it needs (an open time, a size, a
        setup, the day's conditions, or a price at the moment the rule would have closed a trade). Then the days it changes most.

  kit-tradeinsights rule N + M | "RULE" + "RULE" [the same options]
        two rules at once (1.9.9): each alone, the two together, and what each adds to the other. Together, a trade is taken
        only when both would have let it be, given the trades taken before it: a trade one rule stops can't be the loss that
        sets the other one off.
  ... --stopped
        what the rule would have taken from you (1.9.9): every trade it would have stopped, the winners beside the losers. The
        totals and the biggest of each are in the answer without it.

  parse(text, setups=())    a rule Kit can run, {"kind", ..., "says"}, or CantRead with the kinds it knows
  judge(rule, day, by_close=False)   [{"close", "open", "contract", "pnl", "verdict": kept | stopped | smaller | unknown, "under", "why"}]
  together(rules, day, by_close=False)   the same for several rules at once, each row with "by": the rules that stopped or cut it
  run(rule, days, by_close=False)    the totals, by month, the days it changes most, and why each unknown is unknown; RULE may be a list

The rules it can read: no new trade after a time; flat by a time; none before a time (or in the first N minutes); at most N round
trips a day; stop after N losses (or N in a row), or N wins; stop at a day's target, or at a day's loss; wait N minutes after a loss;
at most N contracts; calls only or puts only; only, or never, one of your setups; not on a weekday; only, or never, on days whose
conditions have a word. It reviews what happened; it never suggests a trade, and it places none.
"""
import datetime as dt
import json
import re

NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20}
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")
OPEN_BELL = 9 * 60 + 30
TIME = r"(?:(noon|midday)|(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?)(?:\s*(?:et|est|edt|eastern))?"
NOT = r"(?:no|nothing|never|not|don'?t|do not|none)"
STOP = r"(?:stop|stopped|done|quit|finished|walk away|no more trades?|no new trades?)"
KINDS = ("no new trade after 12:30", "flat by 13:00", "no trade before 9:45", "at most 3 round trips a day", "stop after 2 losses in a row", "stop at +500", "stop at -300",
         "wait 10 minutes after a loss", "at most 2 contracts", "calls only", "only breakouts", "not on Fridays", "not on trend days")


class CantRead(Exception):
    pass


def _n(w):
    w = (w or "").lower().replace(",", "")
    return int(w) if w.isdigit() else NUM.get(w)


def _clock(m):
    return f"{m // 60}:{m % 60:02d}"


def _usd(n):
    return f"{'-' if n < 0 else '+'}${abs(n):,.0f}"


def _when(m, at):
    """Minutes after midnight from a TIME match's four groups starting at AT; an hour from 1 to 7 with no am or pm is the afternoon."""
    noon, h, mm, half = m.group(at), m.group(at + 1), m.group(at + 2), (m.group(at + 3) or "").replace(".", "")
    if noon:
        return 720
    h = int(h)
    if h > 23 or int(mm or 0) > 59:
        return None
    if half == "pm" and h < 12 or not half and 1 <= h <= 7:
        h += 12
    if half == "am" and h == 12:
        h = 0
    return h * 60 + int(mm or 0)


def parse(text, setups=()):
    s = " ".join(str(text or "").lower().replace("−", "-").replace("’", "'").split()).strip(" .")
    s = re.sub(r"^(?:rule\s*\d*\s*[:.)-]\s*|[-*]\s*|\d+[.)]\s*)", "", s)
    if not s:
        raise CantRead("no rule given")
    m = re.search(r"(\w+)\s*[- ]?(?:minutes?|mins?)\b.*\bafter (?:a|an|each|every|any) (?:loss|losing trade|loser|red trade)", s) or re.search(r"after (?:a|an|each|every|any) (?:loss|losing trade|loser|red trade)\b.*?(\w+)\s*[- ]?(?:minutes?|mins?)\b", s)
    if m and _n(m.group(1)):
        return {"kind": "cooloff", "minutes": _n(m.group(1)), "says": f"no new trade for {_n(m.group(1))} minutes after a loss"}
    m = re.search(STOP + r"\b.*?\bafter\s+(\w+)\s+(?:(?:consecutive|straight)\s+)?(loss(?:es)?|losers?|losing trades?|red trades?|wins?|winners?|winning trades?|green trades?)\b", s)
    if m and _n(m.group(1)):
        win, row = m.group(2)[0] in "wg", bool(re.search(r"in a row|straight|consecutive|back[- ]to[- ]back", s))
        return {"kind": "wins" if win else "losses", "n": _n(m.group(1)), "row": row, "says": f"no new trade after {_n(m.group(1))} {'win' if win else 'loss'}{'' if _n(m.group(1)) == 1 else 's' if win else 'es'}" + (" in a row" if row else " in a day")}
    if re.search(r"\bone and done\b", s):
        return {"kind": "count", "n": 1, "says": "at most 1 round trip a day"}
    m = re.search(r"(?:at most|max(?:imum)?(?: of)?|no more than|only|up to|limit(?:ed)? to|cap(?:ped)? (?:at|of))\s+(\w+)\s+(?:round[- ]?trips?|trades?)\b", s)
    if m and _n(m.group(1)):
        return {"kind": "count", "n": _n(m.group(1)), "says": f"at most {_n(m.group(1))} round trip{'s' if _n(m.group(1)) != 1 else ''} a day"}
    m = re.search(r"(?:at most|max(?:imum)?(?: of)?|no more than|only|up to|limit(?:ed)? to|size(?: of| at most| limit(?: of)?| cap(?: of)?)?)\s+(\w+)\s+(?:contracts?|lots?)\b", s) or re.search(r"(?:max(?:imum)? size|size (?:limit|cap)(?: of)?|size at most|size of)\s+(\w+)\b", s)
    m = m or re.search(r"^(\w+) (?:contracts?|lots?)(?: only| max| at most| a trade| per trade| at a time)*$", s)
    if m and _n(m.group(1)):
        return {"kind": "size", "n": _n(m.group(1)), "says": f"at most {_n(m.group(1))} contract{'s' if _n(m.group(1)) != 1 else ''} a trade"}
    m = re.search(STOP + r"\b.*?\b(?:at|when|once|if)\s+(?:(?:i'm|i am|the day is)\s+)?(?:down\s+|-\s*)\$?([\d,]+)(?![\d:])", s) or re.search(r"(?:max(?:imum)?|daily|day'?s?)\s+(?:loss|stop)(?: limit)?(?: of| is|:)?\s+-?\$?([\d,]+)(?![\d:])", s) \
        or re.search(r"loss limit(?: of| is|:)?\s+-?\$?([\d,]+)(?![\d:])", s)
    if m and _n(m.group(1)):
        return {"kind": "loss", "x": float(_n(m.group(1))), "says": f"no new trade once the day is down ${_n(m.group(1)):,}"}
    m = re.search(STOP + r"\b.*?\b(?:at|when|once|if)\s+(?:(?:i'm|i am|the day is)\s+)?(?:up\s+\$?|\+\s*\$?|\$)([\d,]+)(?![\d:])", s) or re.search(r"(?:daily |day'?s? )?target(?: of| is|:)?\s+\+?\$?([\d,]+)(?![\d:])", s) \
        or re.search(STOP + r"\s+at\s+(\d{2,3}(?:,\d{3})*|\d{3,})(?![\d:]|\s*(?:am|pm|et\b))", s)
    if m and _n(m.group(1)) and not re.search(STOP + r"\s+at\s+\d{1,2}(?::\d{2}|\s*(?:am|pm))", s):
        return {"kind": "target", "x": float(_n(m.group(1))), "says": f"no new trade once the day is up ${_n(m.group(1)):,}"}
    m = re.search(r"(?:hard stop|flat|out|all closed|closed|done|finished|stop)\b(?: trading)?\s*(?:by|at|is)?\s*" + TIME, s)
    if m and (m.group(1) or m.group(3) or m.group(4) or re.search(r"\b(?:by|at)\s+\d", s)) and not re.search(NOT + r"\b.*\b(?:after|before)\b", s) and _when(m, 1) is not None:
        return {"kind": "flat", "at": _when(m, 1), "says": f"flat by {_clock(_when(m, 1))}: nothing opened after it, and anything still open closed then"}
    m = re.search(TIME + r"\s*(?:hard[- ]stop|stop|cut-?off)\b", s)
    if m and (m.group(1) or m.group(3) or m.group(4)) and _when(m, 1) is not None:
        return {"kind": "flat", "at": _when(m, 1), "says": f"flat by {_clock(_when(m, 1))}: nothing opened after it, and anything still open closed then"}
    m = re.search(NOT + r"\b.*?\b(?:after|past)\s+" + TIME, s)
    if m and _when(m, 1) is not None:
        return {"kind": "after", "at": _when(m, 1), "says": f"no new trade after {_clock(_when(m, 1))}"}
    m = re.search(r"first\s+(\w+)\s+(?:minutes?|mins?)", s)
    if m and _n(m.group(1)) and re.search(NOT + r"|wait|skip|sit out", s):
        return {"kind": "before", "at": OPEN_BELL + _n(m.group(1)), "says": f"no trade before {_clock(OPEN_BELL + _n(m.group(1)))} (the first {_n(m.group(1))} minutes)"}
    m = re.search(r"(?:" + NOT + r"\b.*?\bbefore|wait (?:until|till)|not until|nothing until)\s+" + TIME, s)
    if m and _when(m, 1) is not None:
        return {"kind": "before", "at": _when(m, 1), "says": f"no trade before {_clock(_when(m, 1))}"}
    days = [i for i, d in enumerate(WEEKDAYS) if re.search(rf"\b{d}s?\b", s)]
    if days:
        only = bool(re.search(r"\bonly\b", s)) and not re.search(NOT + r"\b", s.replace("only", ""))
        names = ", ".join(WEEKDAYS[i].title() + "s" for i in days)
        return {"kind": "weekday", "days": days, "only": only, "says": f"{'only on' if only else 'not on'} {names}"}
    if re.search(r"\b(?:only calls?|calls? only|no puts?|never puts?)\b", s):
        return {"kind": "side", "keep": "call", "says": "calls only"}
    if re.search(r"\b(?:only puts?|puts? only|no calls?|never calls?)\b", s):
        return {"kind": "side", "keep": "put", "says": "puts only"}
    m = re.search(r"^(?:(only)(?: on| trade on| when it'?s)?|(?:" + NOT + r"|skip|sit out)(?: on| trades? on| trading on)?)\s+(.+?)\s+days?$", s)
    if m:
        words = [w for w in re.split(r"\s*(?:,|\band\b|\bor\b)\s*", m.group(2)) if w]
        return {"kind": "conditions", "words": words, "only": bool(m.group(1)), "says": f"{'only' if m.group(1) else 'not'} on days whose conditions say {' and '.join(words) if m.group(1) else ' or '.join(words)}"}
    m = re.search(r"^(?:(only)|" + NOT + r"|skip|avoid)\s+(?:the\s+|trade\s+|take\s+)?(.+?)(?:\s+(?:trades?|setups?))?$", s)
    if m:
        want = m.group(2).strip()
        for name in setups:
            if want in (name, name + "s", name + "es") or want.rstrip("s") == name.rstrip("s"):
                return {"kind": "setup", "name": name, "only": bool(m.group(1)), "says": f"{'only' if m.group(1) else 'never'} the {name} setup"}
    raise CantRead(f"Kit can't run {text.strip()!r} as a rule. The kinds it can: " + "; ".join(KINDS))


def _row(t, verdict, under=None, why=""):
    return {"close": t["close"], "open": t.get("open"), "contract": t.get("contract", ""), "pnl": t["pnl"], "verdict": verdict, "under": t["pnl"] if under is None else under, "why": why}


def _entry(t, at, by_close, before=False):
    """Whether T was opened after AT (or, with BEFORE, before it): True, False, or None when the journal can't say."""
    o = t.get("open")
    if o is not None:
        return o < at if before else o > at
    if before:
        return True if t["close"] < at else False if by_close else None
    return False if t["close"] <= at else True if by_close else None


NO_OPEN = "no open time in the journal"


def judge(rule, day, by_close=False):
    trades = sorted(day["trades"], key=lambda t: (t["close"], t.get("open") or 0))
    kind, out = rule["kind"], []
    if kind in ("after", "before"):
        for t in trades:
            hit = _entry(t, rule["at"], by_close, kind == "before")
            out.append(_row(t, "unknown", why=NO_OPEN) if hit is None else _row(t, "stopped", 0.0) if hit else _row(t, "kept"))
    elif kind == "flat":
        for t in trades:
            o = t.get("open") if t.get("open") is not None else (t["close"] if by_close else None)
            if t["close"] <= rule["at"]:
                out.append(_row(t, "kept"))
            elif o is not None and o >= rule["at"]:
                out.append(_row(t, "stopped", 0.0))
            else:
                out.append(_row(t, "unknown", why=f"it would have been closed at {_clock(rule['at'])}, and the journal doesn't have the price then" if t.get("open") is not None else NO_OPEN))
    elif kind == "weekday":
        on = day["date"].weekday() in rule["days"]
        out = [_row(t, "kept") if on == rule["only"] else _row(t, "stopped", 0.0) for t in trades]
    elif kind == "side":
        out = [_row(t, "unknown", why="the contract doesn't say call or put") if not t.get("side") else _row(t, "kept") if t["side"] == rule["keep"] else _row(t, "stopped", 0.0) for t in trades]
    elif kind == "setup":
        out = [_row(t, "unknown", why="no setup noted for the trade") if not t.get("setup") else _row(t, "kept") if (t["setup"] == rule["name"]) == rule["only"] else _row(t, "stopped", 0.0) for t in trades]
    elif kind == "conditions":
        cond = day.get("conditions") or ""
        has = [bool(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", cond)) for w in rule["words"]]
        ok = all(has) if rule["only"] else not any(has)
        out = [_row(t, "unknown", why="no conditions noted that day") if not cond else _row(t, "kept") if ok else _row(t, "stopped", 0.0) for t in trades]
    elif kind == "size":
        for t in trades:
            q = t.get("qty")
            out.append(_row(t, "unknown", why="no size in the journal") if not q else _row(t, "kept") if q <= rule["n"] else _row(t, "smaller", round(t["pnl"] * rule["n"] / q, 2), f"{q} contracts cut to {rule['n']}"))
    elif kind == "count":
        if len(trades) <= rule["n"]:
            out = [_row(t, "kept") for t in trades]
        elif all(t.get("open") is not None for t in trades) or by_close:
            first = sorted(trades, key=lambda t: (t["open"] if t.get("open") is not None else t["close"], t["close"]))[:rule["n"]]
            out = [_row(t, "kept") if any(t is f for f in first) else _row(t, "stopped", 0.0) for t in trades]
        else:
            out = [_row(t, "unknown", why=NO_OPEN + f", so which {rule['n']} came first isn't known") for t in trades]
    elif kind in ("losses", "wins", "target", "loss"):
        at, run, total = None, 0, 0.0
        for t in trades:                                  # the trade whose close ends the day's trading
            total += t["pnl"]
            good = t["pnl"] > 0 if kind == "wins" else t["pnl"] < 0
            run = run + 1 if good else (0 if rule.get("row") else run)
            if kind in ("losses", "wins") and good and run >= rule["n"] or kind == "target" and total >= rule["x"] or kind == "loss" and total <= -rule["x"]:
                at = t
                break
        end = next((n for n, t in enumerate(trades) if t is at), len(trades))      # by its place (1.10): two trades alike in everything were taken for one
        for n, t in enumerate(trades):
            if n <= end:
                out.append(_row(t, "kept"))
                continue
            hit = _entry(t, at["close"] - 1, by_close)    # opened at or after the minute the day ended
            out.append(_row(t, "unknown", why=NO_OPEN) if hit is None else _row(t, "stopped", 0.0) if hit else _row(t, "kept"))
    elif kind == "cooloff":
        losses = []                                       # the closes of the losing trades that stand
        for t in trades:
            o = t.get("open") if t.get("open") is not None else (t["close"] if by_close else None)
            if o is not None:
                row = _row(t, "stopped", 0.0) if any(c <= o < c + rule["minutes"] for c in losses) else _row(t, "kept")
            else:
                row = _row(t, "unknown", why=NO_OPEN) if any(c < t["close"] for c in losses) else _row(t, "kept")
            out.append(row)
            if row["verdict"] != "stopped" and t["pnl"] < 0:
                losses.append(t["close"])
    return out


def together(rules, day, by_close=False):
    """One day under several rules at once (1.9.9). A trade is taken only when every rule would have let it be, given the trades
    taken before it: so the day is gone through again each time a trade is stopped or cut, without it or with it smaller. Each row
    has "by": which of RULES (0, 1, ...) stopped or cut it."""
    trades = [dict(t, _n=n) for n, t in enumerate(sorted(day["trades"], key=lambda t: (t["close"], t.get("open") or 0)))]
    was = {t["_n"]: t["pnl"] for t in trades}
    out, by = {}, {t["_n"]: [] for t in trades}
    for _turn in range(4 * len(trades) + 1):
        live = [t for t in trades if t["_n"] not in out]
        verdicts = [judge(r, dict(day, trades=live), by_close) for r in rules]
        hit = next((k for k in range(len(live)) if any(v[k]["verdict"] in ("stopped", "smaller") for v in verdicts)), None)
        if hit is None:
            for k, t in enumerate(live):
                why = next((v[k]["why"] for v in verdicts if v[k]["verdict"] == "unknown"), "")
                cut = was[t["_n"]] != t["pnl"]
                out[t["_n"]] = dict(_row(dict(t, pnl=was[t["_n"]]), "smaller" if cut else "unknown" if why else "kept", t["pnl"], why), by=by[t["_n"]])
            break
        t = live[hit]
        stops = [i for i, v in enumerate(verdicts) if v[hit]["verdict"] == "stopped"]
        if stops:
            out[t["_n"]] = dict(_row(dict(t, pnl=was[t["_n"]]), "stopped", 0.0), by=by[t["_n"]] + [i for i in stops if i not in by[t["_n"]]])
            continue
        i, row = next((i, v[hit]) for i, v in enumerate(verdicts) if v[hit]["verdict"] == "smaller")
        by[t["_n"]].append(i)
        t["pnl"], t["qty"] = row["under"], rules[i].get("n", t.get("qty"))
    return [out[n] for n in sorted(out)]


def run(rule, days, by_close=False):
    many = isinstance(rule, (list, tuple))
    rep = {"rule": " and ".join(r["says"] for r in rule) if many else rule["says"], "days": 0, "trades": 0, "actual": 0.0, "under": 0.0, "kept": [0, 0.0], "stopped": [0, 0.0], "smaller": [0, 0.0, 0.0],
           "unknown": [0, 0.0], "why": {}, "months": {}, "by_day": [], "cant": [], "unreadable": 0, "took": [], "keys": []}
    for d in days:
        if not d["trades"]:
            rep["unreadable"] += 0 if d.get("readable", True) else 1
            continue
        rows = together(rule, d, by_close) if many else judge(rule, d, by_close)
        rep["days"] += 1
        diff = 0.0
        for r in rows:
            if r["verdict"] in ("stopped", "smaller"):   # 1.9.9: what the rule would have taken, and what it would have saved, trade by trade
                gone = round(r["pnl"] - r["under"], 2)
                rep["took"].append({"date": d["date"].isoformat(), "close": _clock(r["close"]), "contract": r["contract"], "pnl": r["pnl"], "gone": gone, "cut": r["verdict"] == "smaller"})
                rep["keys"].append((d["date"].isoformat(), r["close"], r.get("open"), r["contract"], r["pnl"]))
            rep["trades"] += 1
            rep["actual"] += r["pnl"]
            rep["under"] += r["under"]
            diff += r["under"] - r["pnl"]
            b = rep[r["verdict"]]
            b[0] += 1
            b[1] += r["pnl"]
            if r["verdict"] == "smaller":
                b[2] += r["under"]
            if r["verdict"] == "unknown":
                rep["why"][r["why"]] = rep["why"].get(r["why"], 0) + 1
                rep["cant"].append({"date": d["date"].isoformat(), "close": _clock(r["close"]), "contract": r["contract"], "pnl": r["pnl"], "why": r["why"]})
        mo = rep["months"].setdefault(d["date"].strftime("%Y-%m"), {"days": 0, "stopped": 0, "unknown": 0, "actual": 0.0, "under": 0.0})
        mo["days"] += 1
        mo["stopped"] += sum(1 for r in rows if r["verdict"] in ("stopped", "smaller"))
        mo["unknown"] += sum(1 for r in rows if r["verdict"] == "unknown")
        mo["actual"] += sum(r["pnl"] for r in rows)
        mo["under"] += sum(r["under"] for r in rows)
        if abs(diff) > 0.005 or any(r["verdict"] == "stopped" for r in rows):
            rep["by_day"].append({"date": d["date"].isoformat(), "trades": len(rows), "stopped": sum(1 for r in rows if r["verdict"] in ("stopped", "smaller")), "actual": round(sum(r["pnl"] for r in rows), 2), "difference": round(diff, 2)})
    for k in ("actual", "under"):
        rep[k] = round(rep[k], 2)
    rep["difference"] = round(rep["under"] - rep["actual"], 2)
    rep["by_day"].sort(key=lambda x: (-abs(x["difference"]), x["date"]))
    wins, losses = [x for x in rep["took"] if x["gone"] > 0], [x for x in rep["took"] if x["gone"] < 0]
    rep["winners"] = {"n": len(wins), "total": round(sum(x["gone"] for x in wins), 2), "rows": sorted(wins, key=lambda x: (-x["gone"], x["date"], x["close"]))}
    rep["losers"] = {"n": len(losses), "total": round(sum(x["gone"] for x in losses), 2), "rows": sorted(losses, key=lambda x: (x["gone"], x["date"], x["close"]))}
    del rep["took"]
    return rep


def both_sides(rep, every=False, kd=None):
    """The winning trades a rule would have stopped, set beside the losing ones (1.9.9): lines."""
    w, lo = rep["winners"], rep["losers"]
    if not w["n"] and not lo["n"]:
        return []

    def one(x):
        d = dt.date.fromisoformat(x["date"])
        return f"{d:%a} {kd.fmt(d) if kd else x['date']} {x['close']} {x['contract'] or 'a trade'} {_usd(x['pnl'])}" + (f" (cut by {_usd(-x['gone'])[1:]})" if x["cut"] else "")
    out = ["Both sides of what it would have stopped:"]
    for name, side in (("Winners", w), ("Losers ", lo)):
        if not side["n"]:
            out.append(f"  {name}   0")
            continue
        out.append(f"  {name}  {side['n']:>3}  {_usd(side['total'])}" + ("" if every else "   the biggest: " + "; ".join(one(x) for x in side["rows"][:3])))
        if every:
            out += ["      " + one(x) for x in side["rows"]]
    out.append(f"  So it would have kept you out of {_usd(-lo['total'])[1:]} of losses, and out of {_usd(w['total'])[1:]} of gains." if w["n"] and lo["n"]
               else f"  Every trade it would have stopped was a {'winner' if w['n'] else 'loser'}.")
    if not every and (w["n"] > 3 or lo["n"] > 3):
        out.append("  --stopped lists every one.")
    return out


def pick(ti, words, mine, desk):
    """A rule from its number in journal/rules.md, or from its words: (the words, the rule)."""
    words = words.strip()
    if words.isdigit():
        if not mine:
            raise desk.Fail("no journal/rules.md to take rule " + words + ' from: give the rule in words, like "no new trade after 12:30"')
        if not 1 <= int(words) <= len(mine):
            raise desk.Fail(f"journal/rules.md has {desk.plural(len(mine), 'rule')}, so there's no number {words}")
        words, rule, why = mine[int(words) - 1]
        if rule is None:
            raise desk.Fail(f"{words!r} is {why}. The kinds it can: " + "; ".join(KINDS))
        return words, rule
    try:
        return words, parse(words, ti.setup_names())
    except CantRead as e:
        raise desk.Fail(str(e))


def two(ti, pair, a, b, by_close, as_json, every):
    """kit-tradeinsights rule A + B: each alone, the two together, and what each adds to the other."""
    import kit_daily as kd
    import kit_desk as desk
    (wa, ra), (wb, rb) = pair
    days = ti.read_days(a, b)
    one, other, both = run(ra, days, by_close), run(rb, days, by_close), run([ra, rb], days, by_close)
    shared = len(set(one["keys"]) & set(other["keys"]))
    n = lambda r: r["stopped"][0] + r["smaller"][0]  # noqa: E731
    adds = {"first": round(both["difference"] - other["difference"], 2), "second": round(both["difference"] - one["difference"], 2), "first_trades": n(both) - n(other), "second_trades": n(both) - n(one)}
    if as_json:
        for r in (one, other, both):
            del r["keys"]
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "by_close": by_close, "first": dict(one, words=wa), "second": dict(other, words=wb), "together": both, "adds": adds, "both_alone": shared}, indent=1))
        return 0
    print(f"Two rules at once:\n  1. {ra['says']}\n  2. {rb['says']}")
    if not both["trades"]:
        print(f"No trades in the journals from {kd.fmt(a)} to {kd.fmt(b)}.")
        return 0
    print(f"{kd.fmt(a)} to {kd.fmt(b)}: {desk.plural(both['days'], 'day')} traded, {desk.plural(both['trades'], 'trade')}, {_usd(both['actual'])} as you traded them.")
    print(f"  {'':<18}{'stopped or cut':>15}{'under it':>12}{'difference':>12}{'can' + chr(39) + 't judge':>13}")
    for name, r in (("The first alone", one), ("The second alone", other), ("Both together", both)):
        print(f"  {name:<18}{n(r):>15}{_usd(r['under']):>12}{_usd(r['difference']):>12}{r['unknown'][0]:>13}")
    more = lambda k: f"{_usd(adds[k])} ({adds[k + '_trades']} more trade{'s' if adds[k + '_trades'] != 1 else ''} stopped or cut)" if adds[k + "_trades"] or abs(adds[k]) > 0.005 else "nothing"  # noqa: E731
    print(f"What each adds to the other: with the second already kept, the first adds {more('first')}; with the first already kept, the second adds {more('second')}.")
    print(f"{desk.plural(shared, 'trade')} each would have stopped by itself." if shared else "No trade is one both would have stopped by themselves.")
    print("\n".join(both_sides(both, every, kd)))
    if both["by_day"]:
        print("The days the two change most:")
        for x in both["by_day"][:5]:
            d = dt.date.fromisoformat(x["date"])
            print(f"  {d:%a} {kd.fmt(d)}  {x['stopped']} of {x['trades']} stopped or cut  {_usd(x['actual'])} as traded, {_usd(x['actual'] + x['difference'])} under both ({_usd(x['difference'])})")
    if both["unknown"][0]:
        print(f"{both['unknown'][0]} they can't judge, counted as they happened: " + "; ".join(f"{why} ({k})" for why, k in sorted(both["why"].items(), key=lambda kv: -kv[1])) + ".")
    if by_close:
        print("With --by-close: a trade with no open time was taken as opened when it closed.")
    print("Together, a trade is taken only when both rules would have let it be, given the trades taken before it. What your own rules would have done with the trades you made: never advice, and Kit places no orders.")
    return 0


def listed(ti):
    """[(line, rule or None, why)] for the rules in journal/rules.md."""
    try:
        text = (ti.JOURNAL / "rules.md").read_text(encoding="utf-8")
    except OSError:
        return None
    out = []
    for ln in text.splitlines():
        m = re.match(r"^\s*(?:[-*]|\d+[.)])\s+(.+?)\s*$", ln)
        if not m:
            continue
        words = re.sub(r"[*_`]", "", m.group(1))
        try:
            out.append((words, parse(words, ti.setup_names()), ""))
        except CantRead:
            out.append((words, None, "not a kind of rule Kit can run"))
    return out


def cmd(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_tradereview as tr
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, by_close, every = desk.flag(argv, "--json"), desk.flag(argv, "--by-close"), desk.flag(argv, "--stopped")
    a, b = tr._span(argv)
    usage = 'kit-tradeinsights rule [N | "RULE" [+ N | "RULE"]] [--days 90 | --month YYYY-MM | --from D --to D] [--by-close] [--stopped] [--json]'
    days_opt = desk.opt(argv, "--days")
    if days_opt:
        a = b - dt.timedelta(days=int(desk.number(days_opt, "--days", 5, 730, True)))
    if any(x.startswith("--") for x in argv):
        raise desk.Fail(usage)
    mine = listed(ti)
    if not argv:
        if mine is None:
            print('No journal/rules.md yet. Put your rules there, one to a line ("- no new trade after 12:30"), or give one in words: kit-tradeinsights rule "stop after 2 losses in a row".')
            print("The kinds Kit can run: " + "; ".join(KINDS) + ".")
            return 0
        if as_json:
            print(json.dumps([{"n": i, "words": w, "rule": r["says"] if r else None} for i, (w, r, _why) in enumerate(mine, 1)], indent=1))
            return 0
        print(f"Your rules in journal/rules.md ({len(mine)}):")
        for i, (w, r, why) in enumerate(mine, 1):
            print(f"  {i}. {w}\n       " + (f"read as: {r['says']}" if r else f"{why}"))
        print("`kit-tradeinsights rule N` runs one over your journals. The kinds Kit can run: " + "; ".join(KINDS) + ".")
        return 0
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    if "+" in argv:                                       # 1.9.9: two rules at once
        at = argv.index("+")
        left, right = " ".join(argv[:at]), " ".join(argv[at + 1:])
        if not left.strip() or not right.strip() or "+" in argv[at + 1:]:
            raise desk.Fail('two rules, with a + between them: kit-tradeinsights rule 1 + 3, or rule "no new trade after 12:30" + "stop after 2 losses in a row"')
        return two(ti, (pick(ti, left, mine, desk), pick(ti, right, mine, desk)), a, b, by_close, as_json, every)
    words, rule = pick(ti, " ".join(argv), mine, desk)
    rep = run(rule, ti.read_days(a, b), by_close)
    rep.update({"words": words, "from": a.isoformat(), "to": b.isoformat(), "by_close": by_close})
    del rep["keys"]
    if as_json:
        print(json.dumps(rep, indent=1))
        return 0
    print(f"Rule: {rule['says']}" + (f"  (from \"{words}\")" if words.lower().strip(" .") != rule["says"] else ""))
    if not rep["trades"]:
        print(f"No trades in the journals from {kd.fmt(a)} to {kd.fmt(b)}." + (f" ({desk.plural(rep['unreadable'], 'day')} had no table of your trades.)" if rep["unreadable"] else ""))
        return 0
    print(f"{kd.fmt(a)} to {kd.fmt(b)}: {desk.plural(rep['days'], 'day')} traded, {desk.plural(rep['trades'], 'trade')}, {_usd(rep['actual'])} as you traded them.")
    w = len(str(rep["trades"]))
    print(f"  It would have left alone  {rep['kept'][0]:>{w}}  {_usd(rep['kept'][1])}")
    print(f"  It would have stopped     {rep['stopped'][0]:>{w}}  {_usd(rep['stopped'][1])}" + (f"  (so not taking them is {_usd(-rep['stopped'][1])})" if rep["stopped"][0] else ""))
    if rep["smaller"][0]:
        print(f"  It would have made smaller {rep['smaller'][0]:>{max(w - 1, 1)}}  {_usd(rep['smaller'][1])} as traded, {_usd(rep['smaller'][2])} at the rule's size")
    print(f"  It can't judge            {rep['unknown'][0]:>{w}}  {_usd(rep['unknown'][1])}" + ("  " + "; ".join(f"{why} ({n})" for why, n in sorted(rep["why"].items(), key=lambda kv: -kv[1])) if rep["unknown"][0] else ""))
    print(f"Under the rule: {_usd(rep['under'])}, a difference of {_usd(rep['difference'])}" + (f", counting the {rep['unknown'][0]} it can't judge as they happened." if rep["unknown"][0] else "."))
    for ln in both_sides(rep, every, kd):                 # 1.9.9: the winners it would have stopped, beside the losers
        print(ln)
    if len(rep["months"]) > 1:
        print("By month:")
        for mo, v in sorted(rep["months"].items()):
            print(f"  {mo}  {v['days']:>2} {'day ' if v['days'] == 1 else 'days'}  stopped or cut {v['stopped']:>3}  {_usd(v['actual'])} as traded, {_usd(v['under'])} under the rule ({_usd(v['under'] - v['actual'])})" + (f"; {v['unknown']} it can't judge" if v["unknown"] else ""))
    if rep["by_day"]:
        print("The days it changes most:")
        for x in rep["by_day"][:5]:
            d = dt.date.fromisoformat(x["date"])
            print(f"  {d:%a} {kd.fmt(d)}  {x['stopped']} of {x['trades']} stopped or cut  {_usd(x['actual'])} as traded, {_usd(x['actual'] + x['difference'])} under the rule ({_usd(x['difference'])})")
    else:
        print("It changes no day: every trade it can judge already kept it.")
    if rep["cant"]:
        print("The ones it can't judge" + (" (the first 8)" if len(rep["cant"]) > 8 else "") + ":")
        for c in rep["cant"][:8]:
            print(f"  {kd.fmt(dt.date.fromisoformat(c['date']))} {c['close']}  {c['contract'] or 'a trade'}  {_usd(c['pnl'])}: {c['why']}")
        if any(c["why"].startswith(NO_OPEN) for c in rep["cant"]) and not by_close:
            print("  --by-close takes a trade with no open time as opened when it closed, and judges those too. An Open column in the journal's table settles it.")
    if by_close:
        print("With --by-close: a trade with no open time was taken as opened when it closed.")
    if rep["unreadable"]:
        print(f"{desk.plural(rep['unreadable'], 'day')} in the period had no table of your trades, and isn't in this.")
    print("What your own rule would have done with the trades you made. It can't know what you'd have done instead, it is never advice, and Kit places no orders.")
    return 0
