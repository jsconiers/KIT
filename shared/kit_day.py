"""kit_day: the one reader of dates people type or write (1.9.3). About thirty commands each had their own.

  read(text, today=None, past=False, today_counts=True, back=0)
                       the day TEXT means, or None: a date in any of the ways below, today, tonight, tomorrow, yesterday, a weekday
                       ("fri", "friday"), "next friday" (the one in the week after this one, weeks starting Monday), "last friday",
                       "next week" (its Monday), "in 3 days", "2 weeks ago". A date with no year, and a weekday, is the next one, or
                       with PAST the last one; BACK lets a date with no year be up to that many days gone. TODAY_COUNTS says whether
                       today's own weekday means today
  whole(text)          a date with its year and nothing else in TEXT, or None
  within(text)         the first 2027-01-14 or 14-Jan-2027 anywhere in TEXT, or None
  parts(text)          (year or None, month, day), or None
  no(text)             what to say when it isn't one: the same words everywhere

The ways: 2027-01-14, 2027/01/14, 14-Jan-2027, 14 January 2027, Jan 14, 2027, January 14th 2027, 1/14/2027, 1/14/27, and each without
its year. Month names are English whatever the computer's language is. Standard library only.
"""
import datetime as dt
import os
import re

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
SEP = r"[\s\-/.,]+"
MON = r"(?P<m>jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec|" + "|".join(MONTHS) + r")\.?"
WAYS = [re.compile(p) for p in (
    r"(?P<y>\d{4})[-/](?P<n>\d{1,2})[-/](?P<d>\d{1,2})",
    r"(?P<n>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>\d{4}|\d{2}))?",
    r"(?P<d>\d{1,2})(?:st|nd|rd|th)?" + SEP + r"(?:of\s+)?" + MON + r"(?:" + SEP + r"(?P<y>\d{4}))?",
    MON + SEP + r"(?P<d>\d{1,2})(?:st|nd|rd|th)?(?:" + SEP + r"(?P<y>\d{4}))?")]
ISO, WRITTEN = re.compile(r"(\d{4})-(\d{2})-(\d{2})"), re.compile(r"\b(\d{1,2})-([A-Za-z]{3})-(\d{4})\b")
HOW = "like 14-Jan-2027, 2027-01-14, 1/14, Friday, or tomorrow"


def today():
    """Today, or the day a test says it is (KIT_TODAY): the one today for every command (1.9.7; some 60 files each had this line)."""
    s = os.environ.get("KIT_TODAY")
    return dt.date.fromisoformat(s) if s else dt.date.today()


_today = today                                # for read(), whose own TODAY is the day it's told


def now():
    """This minute, or the one a test says it is (KIT_NOW)."""
    s = os.environ.get("KIT_NOW")
    return dt.datetime.fromisoformat(s) if s else dt.datetime.now()


def stamp():
    """This second, written down (2027-01-14T08:30:00), or the minute a test says it is, as the test wrote it (KIT_NOW)."""
    return os.environ.get("KIT_NOW") or dt.datetime.now().isoformat(timespec="seconds")


def made_up():
    """Whether a test has said what day it is (KIT_TODAY): the hour on the real clock then says nothing about that day."""
    return bool(os.environ.get("KIT_TODAY"))


def no(text):
    return f"not a date: {text!r} ({HOW})"


def _clean(text):
    s = " ".join(str(text or "").lower().split()).strip(" .,")
    return re.sub(r"^(?:" + "|".join(f"{d[:3]}|{d}" for d in DAYS) + r"|tues|thurs|thur)\.?,?\s+(?=\d|" + MON.replace("?P<m>", "?:") + r"\s)", "", s)


def parts(text):
    s = _clean(text)
    for way in WAYS:
        m = way.fullmatch(s)
        if m:
            g = m.groupdict()
            month = int(g["n"]) if g.get("n") else [x[:3] for x in MONTHS].index(g["m"][:3]) + 1
            year = int(g["y"]) if g.get("y") else None
            if year is not None and year < 100:
                year += 2000
            try:
                dt.date(year or 2000, month, int(g["d"]))              # (2000 has a 29 February)
            except ValueError:
                return None
            return year, month, int(g["d"])
    return None


def whole(text):
    p = parts(text)
    return dt.date(*p) if p and p[0] else None


def within(text):
    s, names = str(text or ""), [x[:3].title() for x in MONTHS]
    found = [(m.start(), int(m[1]), int(m[2]), int(m[3])) for m in ISO.finditer(s)]
    found += [(m.start(), int(m[3]), names.index(m[2].title()) + 1, int(m[1])) for m in WRITTEN.finditer(s) if m[2].title() in names]
    for _at, y, mo, d in sorted(found):                          # the first in the text, whichever way it's written (1.9.4)
        try:
            return dt.date(y, mo, d)
        except ValueError:
            continue
    return None


def weekday(word):
    w = word.strip(". ")
    return next((i for i, d in enumerate(DAYS) if len(w) >= 3 and d.startswith(w)), None)


def read(text, today=None, past=False, today_counts=True, back=0):
    s, t = _clean(text), today or _today()
    if not s:
        return None
    if s in ("today", "tonight", "tomorrow", "yesterday"):
        return t + dt.timedelta(days={"tomorrow": 1, "yesterday": -1}.get(s, 0))
    if s in ("next week", "last week"):
        return t + dt.timedelta(days=(7 if s[0] == "n" else -7) - t.weekday())
    m = re.fullmatch(r"(?:in (\d{1,3}) (day|week)s?|(\d{1,3}) (day|week)s? (ago|from now))", s)
    if m:
        n = int(m[1] or m[3]) * (7 if (m[2] or m[4]) == "week" else 1)
        return t + dt.timedelta(days=-n if m[5] == "ago" else n)
    m = re.fullmatch(r"(?:(next|last|this|on) )?([a-z]+)\.?", s)
    i = weekday(m[2]) if m else None
    if i is not None:
        if m[1] == "next":
            return t + dt.timedelta(days=7 - t.weekday() + i)
        if m[1] == "last" or past and m[1] != "this":
            return t - dt.timedelta(days=(t.weekday() - i) % 7 or (7 if m[1] == "last" or not today_counts else 0))
        return t + dt.timedelta(days=(i - t.weekday()) % 7 or (0 if today_counts else 7))
    p = parts(s)
    if not p:
        return None
    if p[0]:
        return dt.date(*p)
    from_day = t - dt.timedelta(days=back)
    for y in range(t.year, t.year - 9, -1) if past else range(from_day.year, t.year + 9):       # 29 February finds its next leap year
        try:
            d = dt.date(y, p[1], p[2])
        except ValueError:
            continue
        if d <= t if past else d >= from_day:
            return d
    return None
