"""kit_calread: the one way Kit's commands read the calendar (1.9.5). Four commands used to load the whole of kit-meetload for it.

  read(start, end, js=None, ics=None)   the events from START up to END (days): from a file you name, or kitcal. A list, always: a
                                        calendar that can't be read, or a file that isn't a list of events, is a Fail that says so,
                                        and never an empty day
  whole_days(start, end)                the same two days as date-times, midnight to midnight
  normalize(raw, start, end, profile)   (meetings, your own blocks, spans of 12 hours or more), as rows with s, e, title
  parse_when, from_kitcal, from_ics     the parts of it, for a command that needs one

It reads; it never changes a calendar. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import subprocess

import kit_daily as kd
import kit_logs
from kit_apps import calendar_command

KIT = kd.KIT
DAY = dt.timedelta(days=1)


class Fail(Exception):
    pass


def whole_days(start, end):
    return dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time())


def read(start, end, js=None, ics=None):
    if js:
        try:
            raw = json.loads(pathlib.Path(js).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise Fail(f"can't read {js}: {e.strerror if isinstance(e, OSError) else 'not JSON'}")
    elif ics:
        raw = from_ics(ics, *whole_days(start, end))
    else:
        raw = from_kitcal(start, end)
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise Fail("the calendar's answer isn't a list of events, so it can't be told what's on it")
    return raw


def parse_when(s):
    s = str(s or "").strip()
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if len(s) > 10 else s)
    except ValueError:
        return None
    if isinstance(t, dt.datetime) and t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return t


def kitcal_cmd():
    got = calendar_command(KIT)
    if not got:
        raise Fail("kitcal isn't installed, so the calendar can't be read (or give --json or --ics)")
    return got


def from_kitcal(start, end):
    r = subprocess.run(kitcal_cmd() + ["events", "--from", start.isoformat(), "--to", (end - DAY).isoformat()],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise Fail(f"the calendar couldn't be read: {(r.stderr or r.stdout).strip()[:200]}")
    return json.loads(r.stdout or "[]")


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def ics_time(value, params):
    """(local time, all day) for an ICS date or date-time. A UTC time (…Z) or one with a TZID is turned into
    this computer's local time; a time with neither is already local ("floating")."""
    v = value.strip()
    if "VALUE=DATE" in params.upper() and len(v) == 8:
        return dt.datetime.strptime(v, "%Y%m%d"), True
    utc = v.endswith("Z")
    t = dt.datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    zone = re.search(r"TZID=\"?([^\";:]+)", params, re.I)
    if utc or zone and re.fullmatch(r"(?i)(?:etc/)?(?:utc|gmt|z|zulu)", zone.group(1).strip()):      # known without a zone list (Python 3.8 has none)
        t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    elif zone:
        try:
            from zoneinfo import ZoneInfo
            t = t.replace(tzinfo=ZoneInfo(zone.group(1).strip())).astimezone().replace(tzinfo=None)
        except Exception:  # noqa: BLE001 - an unknown zone name (a Windows one, say): read the time as local
            kit_logs.note()
            pass
    return t, False


def ics_until(value):
    """RRULE's UNTIL as the last moment it allows. A bare date (20261130) means the whole of that day, so
    a meeting at 10:00 on the UNTIL date still counts."""
    v = value.strip()
    if len(v) == 8 and v.isdigit():
        return dt.datetime.strptime(v, "%Y%m%d") + dt.timedelta(days=1) - dt.timedelta(microseconds=1)
    return ics_time(v, "")[0]


def expand(ev, rule, start, end):
    """Occurrence starts of a repeating event inside [start, end): DAILY, WEEKLY (BYDAY), MONTHLY (the same day
    of the month), with INTERVAL, COUNT, and UNTIL. Other rules give the first occurrence only."""
    r = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    freq, step = r.get("FREQ", ""), int(r.get("INTERVAL", "1") or 1)
    count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
    until = ics_until(r["UNTIL"]) if r.get("UNTIL") else None
    codes = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
    days = [d[-2:] for d in r.get("BYDAY", "").split(",") if d[-2:] in codes]
    first, out, n, k, cur = ev["start"], [], 0, 0, ev["start"]
    if freq not in ("DAILY", "WEEKLY", "MONTHLY"):
        return [first] if start <= first < end else []
    for _ in range(5000):
        if freq == "MONTHLY":
            y, m = divmod(first.month - 1 + k * step, 12)
            k += 1
            try:
                cur = first.replace(year=first.year + y, month=m + 1)
            except ValueError:                   # the 31st in a shorter month: no meeting that month
                continue
        if freq == "WEEKLY" and days:
            monday = cur - dt.timedelta(days=cur.weekday())
            cands = sorted(monday + dt.timedelta(days=codes.index(d)) for d in days)
        elif freq == "DAILY" and days and codes[cur.weekday()] not in days:
            cands = []
        else:
            cands = [cur]
        for c in cands:
            if c < first:
                continue
            if (until and c > until) or (count is not None and n >= count) or c >= end:
                return out
            n += 1
            if c >= start:
                out.append(c)
        if freq == "DAILY":
            cur += dt.timedelta(days=step)
        elif freq == "WEEKLY":
            cur += dt.timedelta(weeks=step)
    return out


def from_ics(path, start, end):
    try:
        lines = unfold(pathlib.Path(path).read_text(encoding="utf-8", errors="replace"))
    except OSError as e:
        raise Fail(f"can't read {path}: {e}")
    events, cur = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            cur = {"exdates": []}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            name = name.upper()
            try:
                if name == "DTSTART":
                    cur["start"], cur["all_day"] = ics_time(value, params)
                elif name == "DTEND":
                    cur["end"] = ics_time(value, params)[0]
                elif name == "SUMMARY":
                    cur["title"] = value.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
                elif name == "RRULE":
                    cur["rrule"] = value
                elif name == "EXDATE":
                    cur["exdates"] += [ics_time(v, params)[0] for v in value.split(",")]
                elif name == "RECURRENCE-ID":
                    cur["recurrence_id"] = ics_time(value, params)[0]
                elif name == "UID":
                    cur["uid"] = value
                elif name == "ATTENDEE":
                    cur["attendees"] = cur.get("attendees", 0) + 1
                    cn = re.search(r'(?i)(?:^|;)CN=(?:"([^"]*)"|([^;]*))', params)
                    answer = re.search(r"(?i)(?:^|;)PARTSTAT=([^;]*)", params)
                    cur.setdefault("replies", []).append({
                        "name": (cn.group(1) or cn.group(2) or "") if cn else "",
                        "email": re.sub(r"(?i)^mailto:", "", value).strip(),
                        "response": answer.group(1).lower() if answer else ""})
                elif name == "TRANSP" and value.strip().upper() == "TRANSPARENT":
                    cur["show_as"] = "free"
                elif name == "X-MICROSOFT-CDO-BUSYSTATUS" and value.strip().upper() in ("OOF", "BUSY"):
                    cur.setdefault("show_as", {"OOF": "out of office", "BUSY": "busy"}[value.strip().upper()])
                elif name == "STATUS" and value.strip().upper() == "CANCELLED":
                    cur["cancelled"] = True
            except ValueError:
                continue
    moved = {(e.get("uid"), e["recurrence_id"]) for e in events if e.get("recurrence_id")}
    out = []
    for e in events:
        if "start" not in e or e.get("cancelled"):
            continue
        length = (e.get("end") or e["start"] + dt.timedelta(hours=1)) - e["start"]
        starts = expand(e, e["rrule"], start, end) if e.get("rrule") else [e["start"]]
        for s in starts:
            if s in e["exdates"] or (e.get("rrule") and (e.get("uid"), s) in moved):
                continue
            out.append({"title": e.get("title", ""), "start": s.isoformat(sep=" ", timespec="minutes"),
                        "end": (s + length).isoformat(sep=" ", timespec="minutes"), "all_day": e.get("all_day", False),
                        "recurring": bool(e.get("rrule") or e.get("recurrence_id")),
                        "attendees": e.get("attendees", 0), "show_as": e.get("show_as"),
                        **({"replies": e["replies"]} if e.get("replies") else {})})
    return out


TRAVEL = re.compile(r"\b(flights?|fly|rental|pick ?up|drop ?off|reminder|hotel|check[- ]?in|check[- ]?out|travel|"
                    r"trip|depart|departs|arrive|arrives)\b", re.I)
LONG = dt.timedelta(hours=12)


def normalize(raw, start, end, profile):
    """Events inside the window that count: (meetings, own blocks, long spans). Each is a dict with s, e, title,
    and so on. A timed event of 12 hours or more (a trip, a conference) is a span, not a meeting, and the same
    event on two calendars counts once."""
    meetings, blocks, spans, seen = [], [], [], set()
    for ev in raw if isinstance(raw, list) else []:
        if ev.get("all_day"):
            continue
        if str(ev.get("my_response") or "").lower() in ("declined", "decline"):
            continue
        if str(ev.get("show_as") or "").lower() == "free":
            continue
        s, e = parse_when(ev.get("start")), parse_when(ev.get("end") or ev.get("start"))
        if not s or not e or e <= s or s >= end or e <= start:
            continue
        n = ev.get("attendees")
        people = len(n) if isinstance(n, list) else int(n or 0)
        row = {"s": s, "e": e, "title": (ev.get("title") or ev.get("subject") or "").strip() or "(no title)",
               "recurring": bool(ev.get("recurring")), "people": people,
               "mine": bool(ev.get("i_organize")) or str(ev.get("my_response") or "").lower() == "organizer"}
        key = (row["title"].lower(), s)
        if key in seen:
            continue
        seen.add(key)
        if e - s >= LONG:
            spans.append(row)
        elif profile == "work" and people == 0 and not row["mine"]:
            blocks.append(row)
        else:
            meetings.append(row)
    by = lambda r: r["s"]  # noqa: E731
    return sorted(meetings, key=by), sorted(blocks, key=by), sorted(spans, key=by)
