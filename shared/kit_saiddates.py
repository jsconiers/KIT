"""kit_saiddates: a weekday and a date that disagree, and a date that has already passed, in something about to go out (1.9.7).

  found(text, base)   [{"kind": "disagree" | "passed", "said": the words, "note": what's wrong}]
  notes(text, base)   the same as lines, for the draft's check before it opens (kit_threadcheck) and `kit-cooloff dates` (kit_promises)
  dates(text, base)   every date said, as (start, end, said, weekday or None, the day meant or None, had a year)
  back_day(text, base) the day an out-of-office reply says they return, or None (kit-awaiting holds a nudge until the day after)

"Tuesday the 14th" is read as the next 14th; "Tuesday, December 14" as the next 14 December, or the last one when that was the
Tuesday. A date counts as passed only when the words before it look ahead ("by", "until", "join us on", "is on", "due"), so
"thanks for Tuesday, December 14" is left alone. It goes by the words: for you to judge. Standard library only; nothing is kept.
"""
import datetime as dt
import re

import kit_day

DAY3 = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MON = kit_day.MON.replace("?P<m>", "?:")
_FULL = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_WD = r"(?:mon(?:day)?|tue(?:s|sday)?|wed(?:s|nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
_DATE = (r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?(?:\s+of)?[\s-]+" + _MON + r"(?:[\s,-]+\d{4})?|" + _MON + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?"
         r"|\d{1,2}/\d{1,2}(?:/\d{4}|/\d{2})?)")
_DOM = r"\d{1,2}(?:st|nd|rd|th)"
# "Tuesday, December 14" | "Tuesday the 14th" (a day alone needs the whole weekday, or "the": "sat 3rd in line" isn't a date) | "14 December (Tuesday)"
SAID = re.compile(r"(?i)(?<![\w/-])(?:(?P<wd>" + _WD + r")\b\.?,?\s+(?:the\s+)?(?P<date>" + _DATE + r")"
                  r"|(?P<wd3>" + _FULL + r"),?\s+(?:the\s+)?(?P<dom>" + _DOM + r")|(?P<wd4>" + _WD + r")\b\.?,?\s+the\s+(?P<dom2>" + _DOM + r")"
                  r"|(?P<date2>" + _DATE + r")(?:(?:,\s*|\s*\(\s*|\s+)(?:an?\s+)?(?P<wd2>" + _WD + r")\b)?)(?![\w/]|-\d)")
AHEAD = re.compile(r"(?i)\b(?:by|before|until|till|due(?:\s+on)?|no later than|starting(?:\s+on)?|starts?(?:\s+on)?|begins?(?:\s+on)?|opens?(?:\s+on)?|closes?(?:\s+on)?"
                   r"|ends?(?:\s+on)?|join us(?:\s+on)?|see you(?:\s+on)?|scheduled (?:for|on)|(?:is|are|be|meet|meets|happening|held|takes place)\s+on|deadline(?:\s+is|\s+of)?(?:\s+on)?"
                   r"|rsvp(?:\s+by)?|arriv(?:e|es|ing)(?:\s+on)?|(?:this|next|coming))\s*(?:,\s*)?$")
RETURN = re.compile(r"(?i)\b(return(?:ing|s)?|back(?:\s+in(?:\s+the)?\s+office)?|until|till|through|thru)\b")


def _weekday(word):
    return ("mon", "tue", "wed", "thu", "fri", "sat", "sun").index(word[:3].lower())


def _month(base, add):
    m = base.month - 1 + add
    return base.year + m // 12, m % 12 + 1


def _near(base, month=None, day=None, dom=None):
    """(the next such day on or after base, the last one before it): either can be None."""
    if dom is not None:
        cands = []
        for add in (-1, 0, 1, 2):
            y, m = _month(base, add)
            try:
                cands.append(dt.date(y, m, dom))
            except ValueError:
                continue
    else:
        cands = []
        for y in (base.year - 1, base.year, base.year + 1):
            try:
                cands.append(dt.date(y, month, day))
            except ValueError:
                continue
    ahead, behind = [c for c in cands if c >= base], [c for c in cands if c < base]
    return (min(ahead) if ahead else None), (max(behind) if behind else None)


def dates(text, base, slashes=False):
    """[(start, end, said, weekday index or None, the day it most likely means or None, a year was written, (next, last))]. A bare
    1/14 counts only beside a weekday, or with slashes (an out-of-office reply): 3/4 of the team isn't the fourth of March."""
    out = []
    for m in SAID.finditer(text or ""):
        g = m.groupdict()
        wd, dom, date = g["wd"] or g["wd2"] or g["wd3"] or g["wd4"], g["dom"] or g["dom2"], g["date"] or g["date2"]
        said = " ".join(m.group(0).split()).rstrip("( ,")
        said += ")" if said.count("(") > said.count(")") else ""
        if dom:
            n = int(re.match(r"\d+", dom).group(0))
            if not 1 <= n <= 31:
                continue
            nxt, last = _near(base, dom=n)
            year = False
        else:
            p = kit_day.parts(date)
            if not p:
                continue
            year = bool(p[0])
            if "/" in date and not year and not wd and not slashes:
                continue
            if year:
                d = dt.date(*p)
                nxt, last = (d, None) if d >= base else (None, d)
            else:
                nxt, last = _near(base, month=p[1], day=p[2])
        w = _weekday(wd) if wd else None
        meant = nxt or last
        if w is not None and not year and last is not None and (nxt is None or nxt.weekday() != w) and last.weekday() == w:
            meant = last
        out.append((m.start(), m.end(), said, w, meant, year, (nxt, last)))
    return out


def found(text, base):
    out, seen = [], set()
    for start, _end, said, w, meant, year, (nxt, last) in dates(text, base):
        if meant is None or said.lower() in seen:
            continue
        ahead = bool(AHEAD.search((text[max(0, start - 40):start]).replace("\n", " ")))
        if w is None and not year and ahead and last is not None and (base - last).days <= 60 and (nxt is None or (nxt - base).days > 300):
            meant = last                                  # "RSVP by November 20", read on the first of December
        if w is not None and meant.weekday() != w:
            near = min((meant + dt.timedelta(days=k) for k in range(-6, 7) if (meant + dt.timedelta(days=k)).weekday() == w), key=lambda d: abs((d - meant).days))
            verb = "is" if meant >= base else "was"
            out.append({"kind": "disagree", "said": said, "day": meant.isoformat(),
                        "note": f'it says "{said}", but {_fmt(meant)} {verb} a {DAYS[meant.weekday()]} (the nearest {DAYS[w]} is {_fmt(near)})'})
            seen.add(said.lower())
        elif meant < base and ahead and (year or (base - meant).days <= 60):
            ago = (base - meant).days
            out.append({"kind": "passed", "said": said, "day": meant.isoformat(),
                        "note": f'it says "{said}", and {_fmt(meant)} has passed ({ago} day{"s" if ago != 1 else ""} ago)'})
            seen.add(said.lower())
    return out


def _fmt(d):
    return f"{DAY3[d.weekday()]} {d.day:02d}-{kit_day.MONTHS[d.month - 1][:3].title()}-{d.year}"


def notes(text, base, most=4):
    rows = found(text, base)
    return [r["note"] for r in rows[:most]] + ([f"and {len(rows) - most} more dates to check"] if len(rows) > most else [])


def back_day(text, base):
    """The day an out-of-office reply says they're back: "return on", "back on", "until" give that day; "through" the day after."""
    best = None
    for start, _end, _said, _w, meant, year, (nxt, last) in dates(text, base, slashes=True):
        before = text[max(0, start - 60):start].replace("\n", " ")
        cues = [c for c in RETURN.finditer(before) if "." not in before[c.end():] and len(before) - c.end() <= 40]
        if not cues or meant is None:
            continue
        m = cues[-1]                                      # the word nearest the date: "through Dec 18, returning Dec 21"
        day = meant if year else (nxt or meant)
        if not year and last is not None and (base - last).days <= 3 and (nxt is None or (nxt - base).days > 300):
            day = last                                    # "back on 14 December", read on the 15th
        if m.group(1).lower() in ("through", "thru"):
            day += dt.timedelta(days=1)
        best = day if best is None else max(best, day)
    return best
