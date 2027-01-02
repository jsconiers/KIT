"""outlook_events: the calendar as read from classic Outlook (out of kitmail_outlook.py in 1.9.8): one event, a repeating series
laid out over the days asked for (by Outlook's own record of the rule, or the calendar text it carries), your answer to an
invitation, free time, and clashes. The calendar is only read; calendars and accounts on the exclusion list are left out."""
import datetime as dt
import re
import sys

from outlook_base import CAL_CONFIG, Fail, MONTHS, excluded, exclusions, parse_day, records, say_failed, setting, split_acct, this_day, window, without_failed, working_hours
from outlook_script import osascript, script_calendar, script_series
from kit_ics import Clock, UTC, ical_events, ical_one, ical_when, parse_rrule, series_clock, zone_label, zone_named
import kit_slots
from kit_recur import WD, dates as series_dates


ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1, "1": 1, "2": 2, "3": 3, "4": 4, "5": -1}
MONTHNAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december"]


def as_date(s):
    """A date from Outlook's AppleScript date text, in the usual English layouts, or None."""
    s = re.sub(r"\s+", " ", (s or "").strip())
    for f in ("%A, %B %d, %Y at %I:%M:%S %p", "%A, %B %d, %Y at %H:%M:%S", "%A, %d %B %Y at %H:%M:%S",
              "%A, %d %B %Y at %I:%M:%S %p", "%A %d %B %Y at %H:%M:%S", "%B %d, %Y at %I:%M:%S %p",
              "%A, %B %d, %Y", "%d %B %Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def rule_from_record(text):
    """An RRULE-style rule from Outlook's recurrence record (as AppleScript prints it), or None when any part of it,
    the end above all, can't be read for certain. Outlook's dictionary names the week of the month "ordinal" (1 to 4,
    5 for the last) and the month "month number"."""
    t = (text or "").lower()
    m = re.search(r"recurrence type:\s*([a-z ]+?)\s*(?:,|\})", t)
    kind = m.group(1).strip() if m else ""
    freq = {"daily": "DAILY", "weekly": "WEEKLY", "absolute monthly": "MONTHLY", "relative monthly": "MONTHLY",
            "monthly": "MONTHLY", "absolute yearly": "YEARLY", "relative yearly": "YEARLY", "yearly": "YEARLY"}.get(kind)
    if not freq:
        return None
    rule = {"FREQ": freq}
    m = re.search(r"occurrence interval:\s*(\d+)", t)
    rule["INTERVAL"] = m.group(1) if m else "1"
    m = re.search(r"days of week:\s*\{([^}]*)\}", t)
    days = [WD[["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].index(d)]
            for d, on in re.findall(r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday):\s*(true|false)",
                                    m.group(1) if m else "") if on == "true"]
    m = re.search(r"\b(?:instance|week of month|week number|which week|ordinal)[a-z ]*:\s*"
                  r"(first|second|third|fourth|last|[1-5])\b", t)
    nth = ORDINAL[m.group(1)] if m else None
    dom = re.search(r"day of month:\s*(\d+)", t)
    moy = re.search(r"(?:month of year|month number):\s*(\d+|[a-z]+)", t)
    if kind.startswith("relative"):
        if not days or nth is None:
            return None
        rule["BYDAY"] = ",".join(days)
        rule["BYSETPOS"] = str(nth)
    elif freq in ("MONTHLY", "YEARLY"):
        if not dom:
            return None
        rule["BYMONTHDAY"] = dom.group(1)
    elif days:
        rule["BYDAY"] = ",".join(days)
    if freq == "YEARLY":
        if not moy:
            return None
        mo = moy.group(1)
        rule["BYMONTH"] = mo if mo.isdigit() else str(MONTHNAMES.index(mo) + 1) if mo in MONTHNAMES else ""
        if not rule["BYMONTH"]:
            return None
    et = re.search(r"end type:\s*([a-z ]+?)\s*(?:,|\})", t)
    end_kind = et.group(1) if et else ""
    if "no end" in end_kind:
        return rule
    n = re.search(r"\bdata:\s*(\d+)\b", t)
    if "number" in end_kind or "occurrence" in end_kind:
        if not n:
            return None
        rule["COUNT"] = n.group(1)
        return rule
    d = re.search(r'\bdata:\s*date "([^"]+)"', text or "") or re.search(r'end date:\s*date "([^"]+)"', text or "")
    if d and as_date(d.group(1)):
        rule["UNTIL"] = as_date(d.group(1)).strftime("%Y%m%dT235959")
        return rule
    return None                                  # an end that can't be read: never guess a series runs on


def expand(series, w0, w1, info=None):
    """The meetings of a recurring SERIES (an event record with its iCalendar data or Outlook's recurrence record)
    that start in [w0, w1), as event records, or None when its rule can't be read. INFO, a dict, is told which time
    zone the meetings were worked out in."""
    info = {} if info is None else info
    ical = series.get("_ical", "")
    evs = ical_events(ical)
    master = next((e for e in evs if "RRULE" in e and "RECURRENCE-ID" not in e), None)
    local_start = series.get("_start")
    duration = (series["_end"] - series["_start"]) if series.get("_end") and series.get("_start") else \
        dt.timedelta(hours=1)
    ex_local, ex_days, overrides = set(), set(), []
    if master is not None:
        rule = parse_rrule(ical_one(master, "RRULE")[1])
        p, v = ical_one(master, "DTSTART")
        wall, allday, zid = ical_when(p, v)
        if wall is None:
            return None
        pe, ve = ical_one(master, "DTEND")
        wall_end, _, zid_end = ical_when(pe, ve)
        if wall_end and wall_end > wall and zid_end == zid:
            duration = wall_end - wall
        clock = series_clock(ical, zid, wall, local_start, allday, info)
        for params, value in master.get("EXDATE", []):
            for x in value.split(","):
                t, is_day, z = ical_when(params, x)
                if t is None:
                    continue
                if is_day:
                    ex_days.add(t.date())
                else:
                    lt = clock.local(t, z)
                    if lt is not None:
                        ex_local.add(lt)
        uid = ical_one(master, "UID")[1]
        for e in evs:
            if "RECURRENCE-ID" in e and (not uid or ical_one(e, "UID")[1] in ("", uid)):
                rp, rv = ical_one(e, "RECURRENCE-ID")
                t, is_day, z = ical_when(rp, rv)
                if t is not None:
                    overrides.append((t.date() if is_day else clock.local(t, z), is_day, e))
    else:
        rule = rule_from_record(series.get("_record", ""))
        if not rule or not local_start:
            return None
        allday = series.get("all_day", False)
        wall, clock = local_start, Clock("")
        tzn = series.get("_tzname", "")
        z = zone_named(tzn) if tzn and not allday else None
        if z is not None:                        # the record's days are the series' own: work them out there
            wall = local_start.astimezone(z).replace(tzinfo=None)
            clock.zid, clock.zone = tzn, z
            info["zone"] = f"{tzn} ({zone_label(z)})"
        else:
            info["zone"] = "all day" if allday else "Outlook's time at the series' start" + (
                f" ({tzn}: not a zone this computer knows)" if tzn else "")
    if not rule:
        return None
    stop = (w1 + dt.timedelta(days=2)).date()      # zones put a meeting a day either side of this computer's date
    dates = series_dates(rule, wall.date(), stop)
    if dates is None:
        return None
    moved_local = {o for o, is_day, _ in overrides if o is not None and not is_day}
    moved_days = {o for o, is_day, _ in overrides if is_day}
    out = []
    for d in dates:
        w = dt.datetime.combine(d, wall.time())
        if allday:
            if d in ex_days or d in moved_days or w in ex_local:
                continue
            if w0.date() <= d < w1.date():
                out.append(occurrence(series, w, w + duration))
            continue
        start = clock.local(w)
        if start is None or d in ex_days or start in ex_local or start in moved_local:
            continue
        if w0 <= start < w1:
            out.append(occurrence(series, start, start + duration))
    for _, _, e in overrides:
        if ical_one(e, "STATUS")[1].strip().upper() == "CANCELLED":
            continue
        sp, sv = ical_one(e, "DTSTART")
        ep, evv = ical_one(e, "DTEND")
        s0, s_day, sz = ical_when(sp, sv)
        e0, _, ez = ical_when(ep, evv)
        if s0 is None:
            continue
        start = s0 if s_day else clock.local(s0, sz)
        end = (e0 if s_day else clock.local(e0, ez)) if e0 is not None else None
        if start is None:
            continue
        if w0 <= start < w1 or (s_day and w0.date() <= start.date() < w1.date()):
            occ = occurrence(series, start, end if end is not None and end > start else start + duration)
            summ = ical_one(e, "SUMMARY")[1]
            if summ:
                occ["subject"] = occ["title"] = summ.replace("\\,", ",").replace("\\;", ";")
            out.append(occ)
    return out


def occurrence(series, start, end):
    ev = {k: v for k, v in series.items() if not k.startswith("_")}
    ev["start"], ev["end"] = start.strftime("%Y-%m-%dT%H:%M:00"), end.strftime("%Y-%m-%dT%H:%M:00")
    ev["occurrence"] = True
    ev["id"] = f"{series.get('id', '')}@{start:%Y-%m-%dT%H:%M}"
    return ev


# ---------------------------------------------------------------- your answer, and how the time shows
PARTSTAT = {"ACCEPTED": "accepted", "DECLINED": "declined", "TENTATIVE": "tentative", "NEEDS-ACTION": "not responded",
            "DELEGATED": "delegated"}


def addr_of(v):
    return re.sub(r"(?i)^mailto:", "", (v or "").strip()).strip().strip("<>").lower()


# Who you are in an invitation (1.8.34): Exchange delivers invitations to an alias as often as to the account's own
# address, so your answer is found by any of your addresses (your accounts', and the aliases in KITMAIL_ME), or by
# your name (your accounts' names, the names in KITMAIL_ME, and OWNER_NAME): "Doe, Jane" and "Jane Doe" are the same
# name; initials, titles, and a bracketed note like "(Ops)" are left out of the match.
NAME_SKIP = {"jr", "sr", "ii", "iii", "iv", "dr", "mr", "mrs", "ms", "rev", "phd", "md", "esq"}


def name_key(s):
    """A name as the set of its words, so "Doe, Jane (Ops)" and "Jane Doe" match; an address gives its local part's."""
    s = re.sub(r"<[^>]*>|\([^)]*\)|\[[^\]]*\]", " ", s or "").strip().strip("\"'").strip()
    if "@" in s and not re.search(r"\s", s):
        s = re.sub(r"[._+-]+", " ", s.split("@")[0])
    if "," in s:
        last, _, first = s.partition(",")
        s = f"{first} {last}"
    return frozenset(t for t in re.findall(r"[^\W\d_]+", s.lower()) if len(t) > 1 and t not in NAME_SKIP)


class Me:
    """Your addresses and names, as kitmail finds you in an invitation."""

    def __init__(self, addrs=(), names=()):
        self.addrs = {addr_of(a) for a in addrs if a and "@" in a}
        self.keys = []
        for n in names:
            k = name_key(n)
            if len(k) >= 2 and k not in self.keys:        # one word ("Jane") is too little to be sure it's you
                self.keys.append(k)

    def name(self, s):
        k = name_key(s)
        return bool(k) and any(mk <= k for mk in self.keys)

    def who(self, params, value):
        """Whether an ORGANIZER or ATTENDEE line is you: by address, else by its name (CN), else, with no name, by the
        address's local part."""
        a = addr_of(value)
        if a and a in self.addrs:
            return True
        cn = (params or {}).get("CN", "").strip()
        if cn:
            return self.name(cn)
        return "@" in a and self.name(a)


def identity(addrs, names):
    """You, from your Outlook accounts' ADDRS and NAMES, the aliases and names in KITMAIL_ME (separated by
    semicolons: jane.doe@example.com; Doe, Jane), and OWNER_NAME."""
    more_addrs, more_names = [], []
    for part in setting("KITMAIL_ME").split(";"):
        part = part.strip()
        if "@" in part:
            more_addrs += [x for x in re.split(r"[,\s]+", part) if "@" in x]
        elif part:
            more_names.append(part)
    owner = setting("OWNER_NAME")
    names = [n for n in names if n and n.strip().lower() != "missing value"] + more_names + ([owner] if owner else [])
    return Me(list(addrs) + more_addrs, names)


def answer_of(status):
    st = (status or "").lower()
    if not st or st == "missing value":
        return ""
    return ("accepted" if "accept" in st and "tentat" not in st else "tentative" if "tentat" in st else
            "declined" if "declin" in st else "not responded")


def response(ical_evs, org, atts, people, me):
    """Your answer to a meeting: organizer, accepted, tentative, declined, not responded, or none (no invitation, or
    you aren't in it). From the iCalendar data's ORGANIZER and ATTENDEE lines; else from the attendees Outlook lists
    (address, name, and status, read only when there's no iCalendar data); else from the organizer's name."""
    ev = next((e for e in ical_evs if "RECURRENCE-ID" not in e), ical_evs[0] if ical_evs else None)
    if ev:
        p, v = ical_one(ev, "ORGANIZER")
        if v and me.who(p, v):
            return "organizer"
        for params, value in ev.get("ATTENDEE", []):
            if me.who(params, value):
                return PARTSTAT.get(params.get("PARTSTAT", "").upper(), "not responded")
    if "\x1c" in (atts or "") or "\x1d" in (atts or ""):
        for entry in (atts or "").split("\x1d"):
            addr, nm, status = (entry.split("\x1c") + ["", "", ""])[:3]
            if (addr and addr_of(addr) in me.addrs) or (nm and me.name(nm)):
                return answer_of(status) or "not responded"
    elif answer_of(atts):                   # 1.8.33's record: your status alone
        return answer_of(atts)
    o = (org or "").strip()
    if o and (any(a in o.lower() for a in me.addrs) or me.name(re.sub(r"<[^>]*>", " ", o))):
        return "organizer"
    return "none"                       # no invitation, or you can't be found in it


def show_as(fb, ical_evs):
    s = (fb or "").strip().lower()
    if not s and ical_evs:
        s = ical_one(ical_evs[0], "X-MICROSOFT-CDO-BUSYSTATUS")[1].strip().lower()
    if "out" in s or s == "oof":
        return "out of office"
    if "tent" in s:
        return "tentative"
    if "elsewhere" in s:
        return "working elsewhere"
    if "free" in s:
        return "free"
    if "busy" in s:
        return "busy"
    return s


# ---------------------------------------------------------------- the calendar
def stamp_time(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


FIELDS = 18                              # an event record's fields (1.8.34 added the series' time zone name)


def all_day_midnight(t):
    """The midnight an all-day event's start or end stands for (1.8.36). Outlook can give an all-day event as
    midnight UTC, which reads as the evening before here (19:00 in New York): local midnight stays as it is, UTC
    midnight becomes its own date, and anything else (an all-day event made in another time zone) the nearest
    midnight."""
    if t is None or t.time() == dt.time(0, 0):
        return t
    try:
        u = t.astimezone(UTC)                # a naive time is this computer's
    except (OverflowError, ValueError, OSError):
        u = None
    if u is not None and u.time() == dt.time(0, 0):
        return dt.datetime.combine(u.date(), dt.time())
    return dt.datetime.combine((t + dt.timedelta(hours=12)).date(), dt.time())


def all_day_span(start, end):
    """An all-day event's (start, end) at the midnights they stand for; at least one day."""
    s, e = all_day_midnight(start), all_day_midnight(end)
    if s is not None and (e is None or e <= s):
        e = s + dt.timedelta(days=1)
    return s, e


def iso(t, raw):
    """An event's start or end as kitcal gives it, from the time read (else Outlook's text as it came)."""
    return t.strftime("%Y-%m-%dT%H:%M:00") if t else (raw.replace(" ", "T") + ":00" if raw else "")


def event_of(f, me):
    subj, start, end, allday, loc, org, people, fb, rec, cal, acct, eid, occ, src, ical, rtext, atts, tzn = f[:FIELDS]
    try:
        n = int(people or 0)
    except ValueError:
        n = 0
    evs = ical_events(ical) if ical else []
    s0, e0 = stamp_time(start), stamp_time(end)
    if allday == "true":
        s0, e0 = all_day_span(s0, e0)
    mine = response(evs, org, atts, n, me)
    sa = show_as(fb, evs)
    return {"id": eid, "subject": subj, "title": subj, "start": iso(s0, start), "end": iso(e0, end),
            "all_day": allday == "true", "location": loc, "organizer": org, "attendees": n, "has_attendees": n > 0,
            "show_as": sa, "free_busy": sa, "my_response": mine, "i_organize": mine == "organizer",
            "recurring": rec == "true", "calendar": cal, "_ical": ical, "_record": rtext, "_tzname": tzn,
            "_start": s0, "_end": e0}


def series_of(f):
    """A "#series" row: id, start, end, all day, iCalendar data, recurrence record, time zone name."""
    _, eid, start, end, ad, ical, rtext, tzn = (list(f) + [""] * 8)[:8]
    s0, e0 = stamp_time(start), stamp_time(end)
    if ad == "true":
        s0, e0 = all_day_span(s0, e0)
    return {"id": eid, "_start": s0, "_end": e0, "all_day": ad == "true", "_ical": ical, "_record": rtext,
            "_tzname": tzn, "subject": ""}


def calendar(frm, to=None, whole=False):
    """Events from FRM's day through TO's (FRM's alone with no TO), each meeting of a recurring series on its own, as
    kitcal gives them (with my_response, i_organize, and show_as, also as free_busy)."""
    today = this_day()
    a, b = window(frm, to, today)
    return calendar_days(a, b, today, whole)


def calendar_days(a, b, today=None, whole=False):
    """The events that overlap days [A, B) from today (an all-day Out of Office that began earlier counts), and each
    meeting of a recurring series that starts in them. A calendar Outlook couldn't read is said (1.10.2), and stops this when nothing
    else was found or the answer needs the WHOLE calendar: free time and clashes would be wrong without it."""
    ex = exclusions(CAL_CONFIG, "calendar")
    today = today or this_day()
    w0 = dt.datetime.combine(today + dt.timedelta(days=a), dt.time())
    w1 = dt.datetime.combine(today + dt.timedelta(days=b), dt.time())
    addrs, names, rows, series, notes = [], [], [], [], []
    got_rows, failed = without_failed(records(osascript(script_calendar(a, b, ex)), FIELDS), ex, "calendar")
    for f in got_rows:
        if f[0] == "#mine":
            addrs = [x for x in f[1:] if x]
        elif f[0] == "#names":
            names = [x for x in f[1:] if x]
        elif f[0] == "#series":
            series.append(series_of(f))
        else:
            rows.append(f)
    me = identity(addrs, names)
    out = []
    for f in rows:
        nm, em = split_acct(f[10])
        if ex and (not (f[9] or nm or em) or excluded([f[9], nm, em], ex)):
            continue
        ev = event_of(f, me)
        s0 = ev["_start"]
        if s0 is None or (s0 < w1 and max(ev["_end"] or s0, s0 + dt.timedelta(minutes=1)) > w0
                          and not (ev["recurring"] and s0 < w0)):
            out.append(ev)               # a series' first meeting from before the window isn't shown; its rule is
        if ev["recurring"] and (ev["_ical"] or ev["_record"]):
            more = expand(ev, w0, w1)
            if more is None:
                notes.append(ev["subject"])
            else:
                out += more
    wanted, unread = [], []
    for s_ in series:
        got = expand(s_, w0, w1)
        if got is None:
            unread.append(s_)
        elif got:
            wanted.append(s_)
    if wanted:
        got_rows, more_failed = without_failed(records(osascript(script_series([s["id"] for s in wanted if s["id"].isdigit()], ex)), FIELDS), ex, "calendar")
        failed += more_failed
        for f in got_rows:
            nm, em = split_acct(f[10])
            if ex and (not (f[9] or nm or em) or excluded([f[9], nm, em], ex)):
                continue
            ev = event_of(f, me)
            more = expand(ev, w0, w1)
            if more is None:
                notes.append(ev["subject"])
            else:
                out += more
    seen, final = {}, []
    lo, hi = w0.strftime("%Y-%m-%dT%H:%M:00"), w1.strftime("%Y-%m-%dT%H:%M:00")
    for ev in sorted(out, key=lambda e: (e["start"], 0 if not e.get("occurrence") else 1)):
        key = (ev["subject"].strip().lower(), ev["start"])
        if key in seen and (ev.get("occurrence") or ev.get("end") in seen[key]):
            continue                     # the same meeting again; one that ends at another time is another meeting (1.10)
        seen.setdefault(key, []).append(ev.get("end"))
        if ev.get("occurrence") and not ev.get("all_day") and not (lo <= ev["start"] < hi):
            continue                     # Outlook chose the window's own events; a series' meetings are checked here
        final.append({k: v for k, v in ev.items() if not k.startswith("_")})
    say_failed(failed, "calendar", whole or not final)
    if notes or unread:
        print(f"kitmail: {len(notes) + len(unread)} recurring series whose rule couldn't be read were left as Outlook "
              "gave them (kitmail recurring lists them)", file=sys.stderr)
    return final


BLOCKS_ALL_DAY = ("busy", "out of office")


def busy_of(evs):
    """The time that's taken, as (start, end, event): meetings not shown as free, not declined, not cancelled; and,
    from 1.8.34, all-day events shown as busy or Out of Office, for the whole of each day they cover (an all-day event
    shown as free, a holiday say, or tentative, takes nothing)."""
    out = []
    for e in evs:
        if e.get("my_response") == "declined" or re.match(r"(?i)^\s*cancel+ed\s*:", e.get("subject", "")):
            continue
        s, en = stamp_time(e["start"][:16].replace("T", " ")), stamp_time(e["end"][:16].replace("T", " "))
        if e.get("all_day"):
            if e.get("show_as") not in BLOCKS_ALL_DAY or not s:
                continue
            if not en or en <= s:
                en = s + dt.timedelta(days=1)
            out.append((s, en, e))
        elif e.get("show_as") != "free" and s and en and en > s:
            out.append((s, en, e))
    return sorted(out, key=lambda x: x[0])


def free_time(date_s, frm, to):
    """kitcal free's answer: the busy blocks merged, and the open ones, between FRM and TO on a day (both default to
    your working hours, else 08:00 to 21:00)."""
    today = this_day()
    d = today + dt.timedelta(days=parse_day(date_s or "today", today))
    day_from, day_to = working_hours()
    try:
        ws = dt.datetime.combine(d, dt.datetime.strptime(frm or day_from, "%H:%M").time())
        we = dt.datetime.combine(d, dt.datetime.strptime(to or day_to, "%H:%M").time())
    except ValueError:
        raise Fail("--from and --to are times like 08:00")
    if we <= ws:
        raise Fail("--to must be after --from")
    off = (d - today).days
    blocks = [(max(s, ws), min(e, we)) for s, e, _ in busy_of(calendar_days(off, off + 1, today, whole=True))
              if s < we and e > ws]
    merged, opens = kit_slots.merged(blocks), kit_slots.without([(ws, we)], blocks)
    fmt = lambda t: t.strftime("%Y-%m-%d %H:%M")  # noqa: E731
    return {"date": d.isoformat(), "busy": [{"from": fmt(s), "to": fmt(e)} for s, e in merged],
            "free": [{"from": fmt(s), "to": fmt(e)} for s, e in opens]}


def conflicts(frm, to):
    """Meetings that overlap, each pair with how many minutes they share; a meeting during an all-day busy or Out of
    Office event clashes with it (two all-day events don't)."""
    evs = busy_of(calendar(frm, to, whole=True))
    out = []
    for i, (s1, e1, a) in enumerate(evs):
        for s2, e2, b in evs[i + 1:]:
            if s2 >= e1:
                break
            if a.get("all_day") and b.get("all_day"):
                continue
            minutes = int((min(e1, e2) - s2).total_seconds() // 60)
            if minutes > 0:
                pick = lambda e: {"subject": e["subject"], "start": e["start"], "end": e["end"],  # noqa: E731
                                  "all_day": bool(e.get("all_day")), "show_as": e.get("show_as", ""),
                                  "my_response": e.get("my_response", ""), "organizer": e.get("organizer", "")}
                out.append({"date": max(s1, s2).date().isoformat(), "first": pick(a), "second": pick(b),
                            "minutes": minutes})
    return out


def hm(iso_s):
    return iso_s[11:16] if len(iso_s) >= 16 else ""


def day_label(iso_s):
    try:
        d = dt.date.fromisoformat(iso_s[:10])
        return f"{d:%a} {d.day:02d}-{MONTHS[d.month - 1]}"
    except ValueError:
        return iso_s[:10]


def calendar_text(evs):
    lines, last = [], None
    for e in evs:
        day = day_label(e["start"])
        if day != last:
            lines.append(day)
            last = day
        when = "all day" if e.get("all_day") else f"{hm(e['start'])}-{hm(e['end'])}"
        extra = [x for x in (e.get("location"), f"{e['attendees']} attendees" if e.get("attendees") else "",
                             e.get("my_response") if e.get("my_response") not in ("", "none") else "",
                             e.get("show_as") if e.get("show_as") not in ("", "busy") else "",
                             "recurring" if e.get("recurring") else "") if x]
        lines.append(f"  {when:<11}  {e['subject']}" + (f"  ({'; '.join(extra)})" if extra else ""))
    return "\n".join(lines) or "No events."


def recurring_report(frm, to):
    """Each recurring series Outlook has (outside the exclusion list), how its rule was read, the time zone its
    meetings were worked out in, and its meetings in the window: for checking the expansion against Outlook's own
    calendar view."""
    ex = exclusions(CAL_CONFIG, "calendar")
    today = this_day()
    a, b = window(frm, to, today)
    w0 = dt.datetime.combine(today + dt.timedelta(days=a), dt.time())
    w1 = dt.datetime.combine(today + dt.timedelta(days=b), dt.time())
    rows, nobody = [], Me()
    got_rows, failed = without_failed(records(osascript(script_calendar(a, b, ex)), FIELDS), ex, "calendar")
    for f in got_rows:
        if f[0] == "#series":
            s = series_of(f)
        elif f[0] not in ("#mine", "#names") and f[8] == "true":
            nm, em = split_acct(f[10])
            if ex and (not (f[9] or nm or em) or excluded([f[9], nm, em], ex)):
                continue
            s = event_of(f, nobody)
        else:
            continue
        evs = ical_events(s["_ical"])
        rr = next((ical_one(e, "RRULE")[1] for e in evs if "RRULE" in e), "")
        info = {}
        got = expand(s, w0, w1, info)
        how = f"RRULE {rr}" if rr else ("Outlook's record: " + (
            ";".join(f"{k}={v}" for k, v in (rule_from_record(s["_record"]) or {}).items()) or "not read"))
        zone = f"; zone {info['zone']}" if info.get("zone") else ""
        rows.append(f"#{s['id']}  {s.get('subject') or '(series)'}: {how}{zone}; "
                    + ("not expanded" if got is None else f"{len(got)} in the window"
                       + (": " + ", ".join(f"{day_label(e['start'])} {hm(e['start'])}" for e in got[:6])
                          + (" ..." if len(got) > 6 else "") if got else "")))
    say_failed(failed, "calendar", not rows)
    return "\n".join(rows) or "No recurring series."
