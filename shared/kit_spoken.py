"""kit_spoken: a line of Kit's, as something to read aloud (1.9.7: out of kit-audio-brief, so anything that says a line out loud says it
the same way). Dates become "March 4"; links, paths, check boxes, and marks are left out; a line with a long number, a work mark, or a
care mark isn't said at all.

  speakable(line, on)   the line to say, or "" when it should be left out
  say_date(d, on)       "March 4", with the year when it isn't this one

Standard library only.
"""
import datetime as dt
import re

MONTHS = "January February March April May June July August September October November December".split()
MON3 = [m[:3] for m in MONTHS]
DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday",
        "Sat": "Saturday", "Sun": "Sunday"}
LONG_NUMBER = re.compile(r"\d{6,}|\d{3,4}[ -]\d{3,4}[ -]\d{3,4}")
SKIP_MARKS = ("[work]", "care/", "pastoral")


def say_date(d, on):
    return f"{MONTHS[d.month - 1]} {d.day}" + (f", {d.year}" if d.year != on.year else "")


def speakable(line, on):
    """One line of the brief as something to read aloud, or "" when it should be left out."""
    s = line.strip()
    if not s or any(m in s.lower() for m in SKIP_MARKS) or LONG_NUMBER.search(s):
        return ""
    s = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|#+\s*)", "", s)
    s = re.sub(r"\[[ xX]\]\s*", "", s)
    s = s.replace("**", "").replace("__", "").replace("`", "")
    s = re.sub(r"\s*\(personal\)", "", s)
    s = re.sub(r"\bDraft needed:\s*\S+", "A draft is needed.", s)
    s = re.sub(r"\bDraft:\s*\S+", "A draft is ready.", s)
    link = r"(?:https?://\S+|\bwww\.\S+|(?<![\w.])(?:~|\.{1,2})?/?[\w.-]+(?:/[\w.-]+)+/?)"   # links and paths
    s = re.sub(r"\b(?:see|at|in|on|from|via|to|under)\s+" + link, "", s, flags=re.I)
    s = re.sub(link, "", s)
    s = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b",
               lambda m: _date_or(m, lambda: dt.date(int(m[1]), int(m[2]), int(m[3])), on), s)
    s = re.sub(r"\b(\d{1,2})-(" + "|".join(MON3) + r")-(\d{4})\b",
               lambda m: _date_or(m, lambda: dt.date(int(m[3]), MON3.index(m[2]) + 1, int(m[1])), on), s)
    s = re.sub(r"\b(\d{1,2})-(" + "|".join(MON3) + r")\b", lambda m: f"{MONTHS[MON3.index(m[2])]} {int(m[1])}", s)
    s = re.sub(r"\b(" + "|".join(DAYS) + r")\b(?=\s+(?:" + "|".join(MONTHS) + r")\b)", lambda m: DAYS[m[1]] + ",", s)
    s = re.sub(r"\b(" + "|".join(DAYS) + r")\b", lambda m: DAYS[m[1]], s)
    s = re.sub(r"\bTODAY\b", "Today,", s)
    s = re.sub(r"\bTOMORROW\b", "Tomorrow,", s)
    for a, b in (("·", ","), (" & ", " and "), ("%", " percent"), (" @ ", " at "), ("->", " to "), ("→", " to "),
                 ("w/", "with "), ("e.g.", "for example"), ("i.e.", "that is"), (" vs ", " versus "), ("~", "about ")):
        s = s.replace(a, b)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    s = re.sub(r"[,;:]\s*(?=[.!?]|$)", "", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ,;:")
    if not re.search(r"[A-Za-z]", s):
        return ""
    return s if s[-1] in ".!?" else s + "."


def _date_or(m, make, on):
    try:
        return say_date(make(), on)
    except ValueError:
        return m[0]
