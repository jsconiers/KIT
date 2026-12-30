"""kit_rates: how much gets through in how long, read from a sentence and put in one unit (1.9.13), for kit-iadrift changed and
kit-recovery fallback.

  rates(text)      [{"thing": "order", "a_day": 86400.0, "said": "60 orders a minute", "unit": "minute", "at": start, "end": end}]
  shown(row, u)    the same rate said by another unit of time: "1 order a second"

A rate is so many of one thing in a second, a minute, an hour, or a day. An hour and a minute are exact; a day is all 24 hours of it,
so a rate said by the day is an even spread, and the caller says so. A month isn't read (months differ). Two rates are comparable only
when they count the same thing: orders aren't messages, and Kit doesn't guess how many messages an order is. Data (Mbps, GB an hour)
is one thing, kept in bytes. Standard library only.
"""
import re

SECS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
_UNIT = {"s": "second", "sec": "second", "secs": "second", "second": "second", "min": "minute", "mins": "minute", "minute": "minute", "h": "hour", "hr": "hour", "hour": "hour",
         "hourly": "hour", "day": "day", "d": "day", "daily": "day"}
MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "billion": 1e9, "bn": 1e9, "": 1}
_N = r"(?<![\d.,$£€])(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?(?P<mult>k\b|m\b|bn\b|thousand\b|million\b|billion\b)?"
_PER = r"\s*(?:per|/|an?|each|every)\s*"
_T = r"(?P<u>seconds?|secs?|s|minutes?|mins?|hours?|hrs?|h|days?|d)\b"
SHORT = {"tps": "transaction", "rps": "request", "qps": "query"}
RATE = re.compile(r"(?i)" + _N + r"\s+(?P<thing>(?:[a-z][\w-]*\s+){0,2}?[a-z][a-z-]*?)" + _PER + _T)
ABBR = re.compile(r"(?i)" + _N + r"\s*(?P<ab>tps|rps|qps)\b")
BARE = re.compile(r"(?i)" + _N + _PER + _T)
DATA = re.compile(_N + r"\s?(?P<p>[KMGT]i?)?(?P<b>bps|bits?|B|bytes?|b)(?:" + _PER + _T + r")?(?![A-Za-z])")
SIZE = {"K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "Ki": 2 ** 10, "Mi": 2 ** 20, "Gi": 2 ** 30, "Ti": 2 ** 40, "": 1}
NOT = set("minute hour day second week month year time percent % dollar usd cent to of the and or is at in on by for from with than up about least most".split())


def one(noun):
    w = " ".join(noun.lower().split())
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if re.search(r"(?:ch|sh|x|ss)es$", w):
        return w[:-2]
    return w[:-1] if w.endswith("s") and not w.endswith("ss") else w


def _num(m):
    return float(m.group("n").replace(",", "")) * MULT[(m.group("mult") or "").lower()]


def _unit(u):
    u = u.lower()
    return _UNIT.get(u) or _UNIT[u.rstrip("s")]


def rates(text):
    text, out = text or "", []

    def add(thing, n, unit, m):
        out.append({"thing": thing, "a_day": round(n * 86400 / SECS[unit], 6), "said": " ".join(m.group(0).split()), "unit": unit, "at": m.start(), "end": m.end()})
    for m in ABBR.finditer(text):
        add(SHORT[m.group("ab").lower()], _num(m), "second", m)
    for m in DATA.finditer(text):
        b, u = m.group("b"), m.group("u")
        if b != "bps" and not u:
            continue
        bits = b in ("bps", "bit", "bits", "b")
        add("byte", _num(m) * SIZE[m.group("p") or ""] / (8 if bits else 1), "second" if b == "bps" else _unit(u), m)
    for m in RATE.finditer(text):
        words = m.group("thing").lower().split()
        if any(one(w) in NOT for w in words) or any(r["at"] < m.end() and m.start() < r["end"] for r in out):
            continue
        add(one(words[-1]), _num(m), _unit(m.group("u")), m)
    for m in BARE.finditer(text):                        # "20 orders an hour, and at least 60 an hour": the same thing
        last = [r["thing"] for r in out if r["end"] <= m.start()]
        if last and not any(r["at"] < m.end() and m.start() < r["end"] for r in out):
            add(last[-1], _num(m), _unit(m.group("u")), m)
    return sorted(out, key=lambda r: r["at"])


def num(x):
    if x >= 100:
        return f"{x:,.0f}"
    return f"{x:,.2f}".rstrip("0").rstrip(".") if x >= .01 else f"{x:.2g}"


def shown(a_day, thing, unit):
    n = a_day * SECS[unit] / 86400
    if thing == "byte":
        p, by = next(((p, s) for p, s in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)) if n >= s), ("bytes", 1))
        return f"{num(n / by)} {p} a{'n' if unit == 'hour' else ''} {unit}"
    many = thing if num(n) == "1" else thing[:-1] + "ies" if re.search(r"[^aeiou]y$", thing) else thing + ("es" if re.search(r"(?:ch|sh|x|ss)$", thing) else "s")
    return f"{num(n)} {many} a{'n' if unit == 'hour' else ''} {unit}"
