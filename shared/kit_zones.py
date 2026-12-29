"""kit_zones: one hour in several places (1.9.11), for a day that's planned by the clock and read somewhere else.

  zone(name)            a time zone by its name (America/Chicago), a plain word for the common ones (Eastern, London), or an offset
                        (UTC-6); a ValueError says what to give instead. Python 3.8 has no zone table, so the common ones are worked
                        out from their own rules there, and any other has to be an offset
  label(name)           how a zone is shown: "Chicago", "UTC-6"
  instant(day, m, tz)   the moment it is M minutes after midnight on DAY in TZ, in UTC. TZ None is this computer's own zone
  there(when, tz)       that moment on TZ's clock, with no zone attached
  odd(day, m, tz)       "" for an ordinary time; "skipped" when the clocks jump over it that day, "twice" when they go back over it
  shift(day, tz)        the minutes the clocks move by on DAY in TZ: 60 forward, -60 back, 0 on an ordinary day

Standard library only.
"""
import datetime as dt
import re

UTC = dt.timezone.utc
NAMES = {"eastern": "America/New_York", "et": "America/New_York", "central": "America/Chicago", "ct": "America/Chicago", "mountain": "America/Denver", "mt": "America/Denver",
         "arizona": "America/Phoenix", "pacific": "America/Los_Angeles", "pt": "America/Los_Angeles", "alaska": "America/Anchorage", "hawaii": "Pacific/Honolulu",
         "london": "Europe/London", "uk": "Europe/London", "utc": "UTC", "gmt": "UTC"}
# For a Python with no zone table: (standard hours, daylight hours, whose rule). Two sets of rules cover them, as they've stood since 2007.
RULES = {"America/New_York": (-5, -4, "us"), "America/Toronto": (-5, -4, "us"), "America/Chicago": (-6, -5, "us"), "America/Denver": (-7, -6, "us"), "America/Phoenix": (-7, -7, ""),
         "America/Los_Angeles": (-8, -7, "us"), "America/Anchorage": (-9, -8, "us"), "Pacific/Honolulu": (-10, -10, ""), "Europe/London": (0, 1, "eu"), "Europe/Paris": (1, 2, "eu"),
         "Europe/Berlin": (1, 2, "eu"), "America/Jamaica": (-5, -5, ""), "Africa/Lagos": (1, 1, ""), "Africa/Nairobi": (3, 3, ""), "UTC": (0, 0, "")}


def _ruled(name):
    std, day, rule = RULES[name]
    if not rule:
        return dt.timezone(dt.timedelta(hours=std), name)
    import kit_ics                                         # Kit's own zones-from-rules, the ones a calendar file carries
    at = (lambda off: f"{2 if rule == 'us' else 1 + off:02d}0000")          # noqa: E731 - the US changes at 2:00 by each zone's clock, Europe at 1:00 UTC
    spring, autumn = (("20070311", "3;BYDAY=2SU"), ("20071104", "11;BYDAY=1SU")) if rule == "us" else (("20070325", "3;BYDAY=-1SU"), ("20071028", "10;BYDAY=-1SU"))
    sign = lambda h: f"{'-' if h < 0 else '+'}{abs(h):02d}00"  # noqa: E731
    part = lambda kind, when, frm, to: {"_kind": kind, "DTSTART": f"{when[0]}T{at(frm)}", "RRULE": f"FREQ=YEARLY;BYMONTH={when[1]}", "TZOFFSETFROM": sign(frm), "TZOFFSETTO": sign(to)}  # noqa: E731

    class Zone(kit_ics.RuleZone):
        def fromutc(self, d):                              # by the last change before that moment, so the hour that comes twice is right near UTC too
            u = d.replace(tzinfo=None)
            past = [(t - p["from"], p["to"]) for y in (u.year - 1, u.year) for t, p in self.onsets(y) if t - p["from"] <= u]
            return (u + (max(past, key=lambda x: x[0])[1] if past else self.std)).replace(tzinfo=self)
    return Zone(name, [part("DAYLIGHT", spring, std, day), part("STANDARD", autumn, day, std)])


def full(name):
    n = " ".join(str(name or "").split())
    return NAMES.get(re.sub(r"\s+time$", "", n.lower()), n)


def zone(name):
    n = full(name)
    m = re.fullmatch(r"(?i)(?:utc|gmt)\s*([+-])(\d{1,2})(?::?(\d{2}))?", n)
    if m:
        gap = dt.timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        if gap > dt.timedelta(hours=14) or int(m.group(3) or 0) > 59:
            raise ValueError(f"no such offset: {name}")
        return dt.timezone(gap if m.group(1) == "+" else -gap)
    if n == "UTC":
        return UTC
    try:
        import zoneinfo
    except ImportError:                                    # Python 3.8
        if n in RULES:
            return _ruled(n)
        raise ValueError(f"this Python can't look up the time zone {n!r}: give its offset on that day, like UTC-6") from None
    try:
        return zoneinfo.ZoneInfo(n)
    except Exception:  # noqa: BLE001 - zoneinfo raises several kinds for a name it doesn't have
        if n in RULES:                                     # a computer with no zone data
            return _ruled(n)
        raise ValueError(f"no time zone {name!r}: use a name like America/Chicago, or an offset like UTC-6") from None


def label(name):
    return full(name).split("/")[-1].replace("_", " ")


def _wall(day, minutes):
    return dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=minutes)


def instant(day, minutes, tz=None):
    t = _wall(day, minutes)
    return (t.replace(tzinfo=tz) if tz else t).astimezone(UTC)


def there(when, tz=None):
    return when.astimezone(tz).replace(tzinfo=None)


def odd(day, minutes, tz=None):
    t, u = _wall(day, minutes), instant(day, minutes, tz)
    if there(u, tz) != t:
        return "skipped"
    hour = dt.timedelta(hours=1)
    return "twice" if t in (there(u + hour, tz), there(u - hour, tz)) else ""


def shift(day, tz=None):
    a, b = instant(day, 0, tz), instant(day + dt.timedelta(days=1), 0, tz)
    return 24 * 60 - int((b - a).total_seconds() // 60)
