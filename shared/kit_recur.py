"""kit_recur: the dates a repeating event falls on (1.9.7). One set of rules for every reader and writer of a calendar.

The Outlook adapter worked out second Tuesdays, last Fridays, and moved dates correctly; the calendar-file reader beside it had a
second, simpler version, and put a meeting set for every second Tuesday on the same date each month. The adapter's rules are here,
with nothing of Outlook in them, and both use them.

  parse(value)                         an RRULE's parts: {"FREQ": "MONTHLY", "BYDAY": "2TU", ...}
  month_days(y, m, rule, default_day)  the days of one month a rule picks: BYMONTHDAY (a negative one counts from the end), BYDAY
                                       with or without a place in the month (2TU, -1FR), and BYSETPOS (the first weekday)
  dates(rule, first, stop)             the dates from FIRST up to STOP, in order, honoring INTERVAL, COUNT, UNTIL, WKST, and BYMONTH;
                                       None for a rule this doesn't know, so a caller can say so and never guess
  until_date(value)                    an UNTIL as a date here: a UTC time is turned into this computer's

Dates only: the caller keeps the time of day and the time zone. Standard library only; the same on macOS and Windows.
"""
import datetime as dt
import re

WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
MAX_STEPS = 40000


def parse(value):
    rule = {}
    for part in (value or "").split(";"):
        k, _, v = part.partition("=")
        if k.strip():
            rule[k.strip().upper()] = v.strip().upper()
    return rule


def until_date(value):
    v = (value or "").strip()
    try:
        if re.fullmatch(r"\d{8}", v):
            return dt.datetime.strptime(v, "%Y%m%d").date()
        m = re.fullmatch(r"(\d{8}T\d{4}(?:\d{2})?)(Z?)", v)
        if not m:
            return None
        t = dt.datetime.strptime(m.group(1).ljust(15, "0"), "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    if m.group(2):
        t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return t.date()


def month_days(y, m, rule, default_day):
    """The days of one month a rule picks. A day of the month and a weekday together mean both (1.9.10, X20): BYMONTHDAY=13 with
    BYDAY=FR is Friday the 13th. The days of the month were given back before the weekday was looked at, so a Monday the 13th came
    out of a Friday-only rule. BYSETPOS picks from what's left, last."""
    import calendar as _cal
    last = _cal.monthrange(y, m)[1]
    picked = None
    if rule.get("BYMONTHDAY"):
        out = []
        for x in rule["BYMONTHDAY"].split(","):
            try:
                d = int(x)
            except ValueError:
                continue
            d = d if d > 0 else last + 1 + d
            if 1 <= d <= last:
                out.append(d)
        picked = set(out)
    if rule.get("BYDAY"):
        days = []
        for tok in rule["BYDAY"].split(","):
            mm = re.fullmatch(r"([+-]?\d{1,2})?([A-Z]{2})", tok.strip())
            if not mm or mm.group(2) not in WD:
                continue
            wd = WD.index(mm.group(2))
            all_wd = [d for d in range(1, last + 1) if dt.date(y, m, d).weekday() == wd]
            if mm.group(1):
                k = int(mm.group(1))
                if 1 <= k <= len(all_wd):
                    days.append(all_wd[k - 1])
                elif -len(all_wd) <= k <= -1:
                    days.append(all_wd[k])
            else:
                days += all_wd
        picked = set(days) if picked is None else picked & set(days)
    if picked is None:
        return [default_day] if default_day <= last else []
    picked = sorted(picked)
    if rule.get("BYSETPOS"):
        out = []
        for x in rule["BYSETPOS"].split(","):
            try:
                k = int(x)
            except ValueError:
                continue
            if 1 <= k <= len(picked):
                out.append(picked[k - 1])
            elif -len(picked) <= k <= -1:
                out.append(picked[k])
        return sorted(set(out))
    return picked


def year_days(y, rule, bymonth, first):
    """The dates of one year a yearly rule picks. With no BYMONTH, a weekday or a day of the month is looked for in every month, and a
    weekday's number counts through the year: 20MO is the year's 20th Monday, -1FR its last Friday (1.10: only the first date's own month
    was looked at). BYSETPOS picks from the whole year's, last."""
    if not (rule.get("BYDAY") or rule.get("BYMONTHDAY")):
        return sorted(dt.date(y, mo, d) for mo in set(bymonth or [first.month]) if 1 <= mo <= 12 for d in month_days(y, mo, {}, first.day))
    whole = not bymonth and re.search(r"\d", rule.get("BYDAY") or "")
    part = {k: v for k, v in rule.items() if k == "BYMONTHDAY" or k == "BYDAY" and not whole}
    out = sorted(dt.date(y, mo, d) for mo in set(bymonth or range(1, 13)) if 1 <= mo <= 12 for d in month_days(y, mo, part, first.day)) \
        if part else [dt.date(y, 1, 1) + dt.timedelta(days=n) for n in range((dt.date(y + 1, 1, 1) - dt.date(y, 1, 1)).days)]
    if whole:
        want = set()
        for tok in rule["BYDAY"].split(","):
            m = re.fullmatch(r"([+-]?\d{1,2})?([A-Z]{2})", tok.strip())
            if not m or m.group(2) not in WD:
                continue
            day = dt.date(y, 1, 1) + dt.timedelta(days=(WD.index(m.group(2)) - dt.date(y, 1, 1).weekday()) % 7)
            every = [day + dt.timedelta(days=7 * n) for n in range(53) if (day + dt.timedelta(days=7 * n)).year == y]
            k = int(m.group(1) or 0)
            want.update(every if not m.group(1) else every[k - 1:k] if k > 0 else every[k:][:1] if 0 < -k <= len(every) else [])
        out = [d for d in out if d in want]
    if rule.get("BYSETPOS"):
        at = {int(x) for x in rule["BYSETPOS"].split(",") if re.fullmatch(r"[+-]?\d{1,3}", x.strip())}
        out = [d for n, d in enumerate(out) if n + 1 in at or n - len(out) in at]
    return out


def dates(rule, first, stop):
    """The dates a rule gives from the series' first day FIRST up to STOP (a date), in order, honoring COUNT and UNTIL;
    None for a rule this doesn't know."""
    rule = {k: v.replace(" ", "") if k.startswith("BY") and isinstance(v, str) else v for k, v in rule.items()}      # "MO ,TU" (1.10.2)
    freq = rule.get("FREQ")
    try:
        interval = max(1, int(rule.get("INTERVAL") or 1))
        count = int(rule["COUNT"]) if rule.get("COUNT") else None
    except ValueError:
        return None
    until = None
    if rule.get("UNTIL"):
        until = until_date(rule["UNTIL"])
        if until is None:
            return None
    wkst = WD.index(rule["WKST"]) if rule.get("WKST") in WD else 0
    byday = [WD.index(x[-2:]) for x in (rule.get("BYDAY") or "").split(",") if x[-2:] in WD]
    bymonth = [int(x) for x in (rule.get("BYMONTH") or "").split(",") if x.strip().isdigit()]
    out, n, k = [], 0, 0
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None
    if any(rule.get(x) for x in ("BYWEEKNO", "BYYEARDAY", "BYHOUR", "BYMINUTE", "BYSECOND")) or rule.get("BYSETPOS") and freq in ("DAILY", "WEEKLY"):
        return None                                   # parts this doesn't work out (1.9.10): said as not known, never read as if they weren't there
    for part, form in (("BYDAY", r"(?:[+-]?\d{1,2})?(?:" + "|".join(WD) + r")"), ("BYMONTH", r"0?[1-9]|1[0-2]"), ("BYMONTHDAY", r"[+-]?\d{1,2}"), ("BYSETPOS", r"[+-]?\d{1,3}")):
        if any(x.strip() and not re.fullmatch(form, x.strip()) for x in (rule.get(part) or "").split(",")):
            return None                               # a part written wrong was left out, and the rest gave other dates (1.10)
    if freq == "WEEKLY" and any(re.match(r"[+-]?\d", x) for x in (rule.get("BYDAY") or "").split(",") if x):
        return None
    if freq == "WEEKLY" and rule.get("BYMONTHDAY"):
        return None                                   # the standard doesn't allow the two together, so what's meant can't be told (1.10)
    week0 = first - dt.timedelta(days=(first.weekday() - wkst) % 7)
    while k < MAX_STEPS:
        if freq == "DAILY":
            d = first + dt.timedelta(days=k * interval)
            cands = [d] if (not byday or d.weekday() in byday) and (not bymonth or d.month in bymonth) else []
            if cands and rule.get("BYMONTHDAY"):          # every day that's the 13th, and COUNT counts those (1.10, X20)
                cands = [d] if d.day in month_days(d.year, d.month, {"BYMONTHDAY": rule["BYMONTHDAY"]}, 0) else []
            period_start = d
        elif freq == "WEEKLY":
            ws = week0 + dt.timedelta(days=7 * k * interval)
            days = byday or [first.weekday()]
            cands = sorted(ws + dt.timedelta(days=(wd - wkst) % 7) for wd in days)
            cands = [c for c in cands if not bymonth or c.month in bymonth]
            period_start = ws
        elif freq == "MONTHLY":
            mi = first.month - 1 + k * interval
            y, mo = first.year + mi // 12, mi % 12 + 1
            cands = [dt.date(y, mo, d) for d in month_days(y, mo, rule, first.day)] \
                if not bymonth or mo in bymonth else []
            period_start = dt.date(y, mo, 1)
        else:
            y = first.year + k * interval
            cands = year_days(y, rule, bymonth, first)
            period_start = dt.date(y, 1, 1)
        if period_start > stop:
            break
        for c in cands:
            if c < first:
                continue
            if until and c > until:
                return out
            n += 1
            if count is not None and n > count:
                return out
            if c > stop:
                return out
            out.append(c)
        k += 1
    return out
