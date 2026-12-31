"""kit_weekread: a week read once, for every command that weighs one (1.10.0): its events, the hours still open, your to-dos, and what a title is about.

  monday(text)                 the Monday of this, last, or next week, or of a day's week
  between(first, last, argv)   the calendar's events from FIRST up to LAST (days); --json FILE or --ics FILE in ARGV stands in for the calendar
  rows(raw, first, last)       the timed ones that count, each once (kit_occur's rows), but not a day blocked off (sixteen hours or more)
  mine(row)                    whether it's your own: nobody else is on it, or you called it
  about(text), alike(a, b)     the words that carry a title, and whether two titles are about one thing: two words shared and half the shorter
                               one's, or its only word
  open_days(raw, first, last)  [(day, the minutes you can use, the minutes its to-dos ask)] by kit-meetload fit's own rules
  role_rules()                 your roles (memory/context/roles.md), or []
  hours(rows)                  their hours, a time two of them share counted once
  optional(row)                "" or why an event reads as optional: the calendar file says so for you, or the title does. The Mac's calendar
                               and Outlook's don't say, so none found isn't none there
  why(title, before)           [what's on record about it]: the decision notes and promises that share its words, from BEFORE that day

It reads, and changes nothing. Standard library only.
"""
import datetime as dt
import re

import kit_calread
import kit_daily as kd
import kit_day
import kit_desk as desk
import kit_meetfit as mf
import kit_occur
import kit_roles
from kit_meetbase import rest_windows, working_hours

DAY = dt.timedelta(days=1)
DAY3 = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PLAIN = set("the and for with from into your you our this that about meeting call focus time block work week weekly daily monthly review session prep prepare new get make finish start write "
            "optional hold tentative".split())


def monday(text="this"):
    t = kd.today()
    text = (text or "this").strip().lower()
    d = t if text == "this" else t + 7 * DAY if text == "next" else t - 7 * DAY if text == "last" else desk.day_of(text)
    return d - d.weekday() * DAY


def between(first, last, argv):
    js, ics = desk.opt(argv, "--json"), desk.opt(argv, "--ics")
    return kit_calread.read(first, last, js, ics)


def rows(raw, first, last):
    a, b = dt.datetime.combine(first, dt.time()), dt.datetime.combine(last, dt.time())
    return sorted((r for r in kit_occur.rows(raw, a, b) if r["e"] - r["s"] < kit_roles.LONG), key=lambda r: (r["s"], r["e"]))


def mine(r):
    return r["mine"] or not r["people"]


def about(text):
    text = re.sub(r"(?i)^\s*(?:focus|prep(?:are)?(?: for)?)\s*:?\s+", "", text or "")
    got = {re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 5 else w for w in re.findall(r"[a-z0-9][a-z0-9'-]+", text.lower()) if len(w) > 2 and w not in PLAIN}
    return got or {w for w in re.findall(r"[a-z0-9]{3,}", text.lower())}


def alike(a, b):
    a, b = about(a) if isinstance(a, str) else a, about(b) if isinstance(b, str) else b
    both, least = a & b, min(len(a), len(b))
    return bool(both) and (len(both) >= 2 and 2 * len(both) >= least or least == 1)


def open_days(raw, first, last, now=None):
    a, b = dt.datetime.combine(first, dt.time()), dt.datetime.combine(last, dt.time())
    meetings, blocks, spans = kit_calread.normalize(raw, a, b, "personal")
    wh, pct = working_hours()[:2], mf.number_setting("DAYFIT_USABLE_PCT", 75, 10, 100) / 100
    away, rest = mf.away_days(raw), rest_windows(first, last)
    set_aside = [r["title"] for r in rows(raw, first, last) if not r["people"] and (now is None or r["e"] > now)]
    todos = [t for t in mf.due_todos(last - DAY) if not any(alike(t["title"], x) for x in set_aside)]      # its block is off the open time already
    out, seen = [], set()
    for i in range((last - first).days):
        d = first + i * DAY
        noon = dt.datetime.combine(d, dt.time(12))
        free = 0 if d.weekday() >= 5 or d in away or any(x <= noon < y for x, y in rest) else mf.open_minutes(d, meetings + blocks, spans, wh, now)[0]
        due = [t for t in todos if t["n"] not in seen and t["due"] <= d]
        seen |= {t["n"] for t in due}
        out.append((d, int(free * pct), due))
    return out


def role_rules():
    return kit_roles.rules(kd.read(kd.CONTEXT / "roles.md"))[0]


def hours(rs):
    return kit_occur.hours([(r["s"], r["e"]) for r in rs])


def optional(r):
    if re.search(r"(?i)\boptional\b|\bif you can\b|\bfyi\b", r["title"]):
        return "its title says so"
    import kit_threadcheck as tc
    me = tc.me()
    for p in r["ev"].get("replies") or []:
        if p.get("optional") and tc.is_me((p.get("name", ""), p.get("email", "").lower()), me):
            return "the invitation says so"
    return ""


def why(title, before):
    out, want = [], about(title)
    for f in sorted((kd.KIT / "memory").glob("**/decisions/*.md")):
        day = kit_day.read(f.name[:10], kd.today()) if re.match(r"\d{4}-\d\d-\d\d", f.name) else None
        head = next((ln.lstrip("# ").strip() for ln in kd.read(f).splitlines() if ln.startswith("#")), f.stem[11:].replace("-", " "))
        if day and day <= before and alike(want, head):
            out.append((day, f"you decided it, {kd.fmt(day)}: {kd.clip(head, 100)}"))
    import kit_promisestore
    for r in kit_promisestore.read_pending(kd.KIT):
        day = kd.parse_date(r["found"])
        if r["status"].lower() != "dropped" and (day is None or day <= before) and alike(want, r["action"]):
            out.append((day or dt.date.min, f"you promised it{', ' + kd.fmt(day) if day else ''} ({kd.clip(r['source'], 60)}): {kd.clip(r['action'], 100)}"))
    return [x for _d, x in sorted(out, reverse=True)]


def day(d):
    return f"{DAY3[d.weekday()]} {kd.fmt(d)}"


def hm(minutes):
    m = int(round(minutes))
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 and m % 60 else f"{m // 60}h" if m >= 60 else f"{m}m"


def short():
    """What the calendar couldn't say, as a line to print, or ""."""
    return kit_calread.incomplete()
