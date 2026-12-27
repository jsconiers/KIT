"""kit_leave: what counts as leave on a calendar, and the calendar's events for a window (out of kit-timeoff in 1.9.8).

  leave_rx()            the words that mean leave: the usual ones, and your own "Leave words" from memory/context/timeoff.md
  is_leave(event, rx)   whether an all-day event reads as leave or travel
  ev_span(event)        the first and last day an event takes, or None
  NOT_MINE              a holiday or birthday calendar, by its name: its days are nobody's leave
  meetings(start, end)  (events, note): the calendar's events between two days, read only, and where they came from or why not

kit-timeoff, kit-meetload's day-fit and the travel desk use the same rules; the other two used to load the whole of kit-timeoff
for them."""
import datetime as dt
import json
import re

import kit_call
import kit_daily as kd
from kit_apps import calendar_command


SETUP = kd.CONTEXT / "timeoff.md"


def field(name):
    v = kd.setting(kd.read(SETUP), name)
    return "" if not v or v.lower().startswith("not set") else v.rstrip(".")


# ---------------------------------------------------------------- auto: leave and travel from the calendar
LEAVE_WORDS = (r"pto|ooo|out of (?:the )?office|vacation|vacay|annual leave|leave|time off|days? off|holidays?|"
               r"sabbatical|travel(?:ling|ing)?|trip|conference")
FLIGHT = re.compile(r"(?i)\bflights?\b|\bfly(?:ing)? (?:to|home|back)\b")
NOT_MINE = re.compile(r"(?i)holiday|birthday")       # subscribed holiday and birthday calendars


def leave_rx():
    extra = [re.escape(w.strip()) for w in re.split(r"[,;]", field("Leave words")) if w.strip()]
    return re.compile(r"(?i)\b(?:" + LEAVE_WORDS + ("|" + "|".join(extra) if extra else "") + r")\b")


def _when(v):
    v = str(v or "")
    try:
        return dt.datetime.fromisoformat(v.replace("Z", "+00:00").replace(" ", "T")) if "T" in v or " " in v.strip() \
            else dt.datetime.combine(dt.date.fromisoformat(v[:10]), dt.time())
    except ValueError:
        return None


def ev_span(e):
    """(first day, last day) of an event, both inclusive, or None. Outlook gives an all-day event's end as the next
    day (kitcal on Windows, which also gives show_as); the Mac gives the last day itself."""
    a, b = _when(e.get("start")), _when(e.get("end")) or _when(e.get("start"))
    if not a:
        return None
    first, last = a.date(), (b or a).date()
    if e.get("all_day") and "show_as" in e and last > first:
        last -= dt.timedelta(days=1)
    elif not e.get("all_day") and b and b.time() == dt.time() and last > first:
        last -= dt.timedelta(days=1)              # a timed event that ends at midnight ends the day before
    return first, max(first, last)


def is_leave(e, rx):
    if not isinstance(e, dict) or str(e.get("my_response", "")).lower() == "declined":
        return False
    if NOT_MINE.search(str(e.get("calendar", "")).split("|")[0]):
        return False
    if str(e.get("show_as", "")).lower() == "out of office":
        return True
    title = str(e.get("title") or "")
    if FLIGHT.search(title):
        return True
    if not rx.search(title):
        return False
    if e.get("all_day"):
        return True
    a, b = _when(e.get("start")), _when(e.get("end"))
    return bool(a and b and (b - a) >= dt.timedelta(hours=4))


def meetings(start, end, use=True):
    """(events, note). Read only: kitcal events for the window."""
    if not use:
        return [], "calendar not read (--no-calendar)"
    cmd = calendar_command(kd.KIT)
    if not cmd:
        return [], "kitcal isn't installed here, so meetings aren't listed: check your calendar for the window"
    try:                                                 # the one caller (1.9.8)
        r = kit_call.ran(cmd + ["events", "--from", start.isoformat(), "--to", end.isoformat()], 120, "the calendar")
        evs = json.loads(r.out) if r.code == 0 and r.out.strip() else None
    except (kit_call.Failed, ValueError):
        evs = None
    if evs is None:
        return [], "the calendar didn't answer (is Outlook running?), so meetings aren't listed"
    return [e for e in evs if isinstance(e, dict)], "from your calendar (kitcal), read only"
