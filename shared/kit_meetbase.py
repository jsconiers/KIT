"""kit_meetbase: what every part of kit-meetload stands on (1.9.8): Kit's folder, the day, a setting, working hours, busy times merged, and the rest day's windows."""
import datetime as dt
import re

import kit_daily as kd
import kit_args
import kit_logs
from kit_calread import Fail


KIT = kd.KIT
DAY = dt.timedelta(days=1)


def setting(key, default):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(kd.CONFIG, key, default)


def today():
    return kd.today()


def working_hours():
    text = kd.setting(kd.read(kd.CONTEXT / "calendar.md"), "Working hours and time zone") or ""
    m = re.search(r"(\d{1,2}):?(\d{2})?\s*(?:-|–|to)\s*(\d{1,2}):?(\d{2})?", text)
    if m:
        return dt.time(int(m.group(1)), int(m.group(2) or 0)), dt.time(int(m.group(3)), int(m.group(4) or 0)), ""
    return dt.time(9), dt.time(17), "working hours aren't set in memory/context/calendar.md, so 09:00-17:00 is assumed"


# ------------------------------------------------------------------ the numbers
def merged(rows):
    """Busy intervals with overlaps merged."""
    out = []
    for r in sorted(rows, key=lambda r: r["s"]):
        if out and r["s"] <= out[-1][1]:
            out[-1][1] = max(out[-1][1], r["e"])
        else:
            out.append([r["s"], r["e"]])
    return out


def hours(intervals):
    return sum((b - a).total_seconds() for a, b in intervals) / 3600


def day_bounds(d, profile, wh):
    if profile == "personal":
        return dt.datetime.combine(d, dt.time(7)), dt.datetime.combine(d, dt.time(21))
    return dt.datetime.combine(d, wh[0]), dt.datetime.combine(d, wh[1])


def work_day(d, profile):
    return profile == "personal" or d.weekday() < 5


def rest_windows(start, end):
    """The rest day's windows (REST_DAY) between two dates, as naive local datetimes."""
    try:
        import kit_restday
        rs = kit_restday.Settings()
        if not rs.day or rs.problem():
            return []
        out, at = [], kit_restday.midnight(start)
        stop = kit_restday.midnight(end)
        for _ in range(abs((end - start).days) // 7 + 2):
            w = rs.window(at)
            if not w or w[0] is None or w[0] >= stop:
                break
            out.append((w[0].astimezone().replace(tzinfo=None), w[1].astimezone().replace(tzinfo=None)))
            at = w[1] + dt.timedelta(minutes=1)
        return out
    except Exception:  # noqa: BLE001 - the plan still works without the rest day
        kit_logs.note()
        return []


opt = kit_args.taking(Fail)          # Kit's one opt, with this command's own kind of error (1.9.7)
