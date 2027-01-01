"""kit_attempts: each try at a scheduled run, read from the day's log and the run's own record of its steps (1.9.12). It writes nothing.

  attempts(kit, day, mode)   [{"id", "day", "mode", "n", "test", "from", "start", "end", "rc", "outcome", "release", "waited", "held",
                             "steps", "at", "asleep", "without"}], in the order they began, a test run among them:
                               from, start, end   when it got ready, when it began, and when it ended (None when it never did)
                               outcome            "ok", "failed", "timeout", or "unfinished" (it has no end: it was stopped, or is going still)
                               release            the version of Kit that was installed when it began, "" when that isn't known
                               without            why it has no brief of the model's (1.10.1): another run held the lock, a limit, no internet. "" when
                                                  the model wrote it. The run can still have ended well, but its times aren't a model's
                               waited, held       the minutes it waited for another run, and which
                               steps              [(when, step, status, detail)] of its own record; a replay's aren't a run's
                               asleep             the seconds the computer slept, by the runner's own count (1.10): (before it began, from there
                                                  to its end). None of it is time at work
                               at                 (first, start, end): its places in lines(); the end is None when it has none
  lines(kit, day)            [(when or None, the rest)] of the day's log: a stamped line has its time, any other line None
  steps(kit, day, mode)      [(when, step, status, detail)] of the day's record of that run, whichever try each belongs to
  skipped(kit, day, mode)    what the log says when the run was skipped that day, the last time it was, or ""
  said(kit, day, mode)       the log's lines about that run by name, less the ones a test run wrote (1.10): what shows the real one began,
                             waited, or was skipped

  apart(a, b)                the seconds from one of those times to a later one, by the zone each log line names, so an hour put forward or
                             back in between isn't counted; never less than 0 (1.10)
  STAMP, parse_when(text)    a log line's time and its rest, and that time read, without its zone; stamped(text) keeps the zone for apart()
  fault(kit)                 what's wrong with the record of installed versions when it's there and can't be read, or "" (1.10.1)

A day can have more than one try at the same run: one that was stopped, then one that was started again. An end belongs to the start
before it, and a step to the try that was going when it was written. kit_mornings (how long mornings take) and kit_missed (one run's
life, and one that never began) both read runs through here. Standard library only; macOS and Windows.
"""
import datetime as dt
import json
import pathlib
import re

MODE = r"[a-z][a-z0-9-]*"
# A line that isn't the next run getting ready: another run's start or end, or something a run says only once it has begun.
APART = re.compile(rf"(?:end {MODE} rc=|start {MODE}|{MODE} run skipped|replay |retrying {MODE} after|{MODE} run hit its time limit|"
                   rf"{MODE}: (?:no model run|no internet connection|Claude usage limit reached \()|usage limit cleared)")


ZONES = {"UTC": 0, "GMT": 0, "EDT": -4, "EST": -5, "CDT": -5, "CST": -6, "MDT": -6, "MST": -7, "PDT": -7, "PST": -8, "AKDT": -8, "AKST": -9, "HST": -10}


# run.sh stamps lines with `date` ("Mon Oct 19 07:30:06 EDT 2026"); run.ps1 with Get-Date, which in
# a string gives "10/19/2026 07:30:06" whatever the computer's language (or "10/19/2026 7:30:06 AM").
STAMP = re.compile(r"^== (\w{3} \w{3} +\d+ \d\d:\d\d:\d\d \S+ \d{4}"
                   r"|\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d\d:\d\d(?: [AP]M)?) (.*)$")


def parse_when(text):
    # "Mon Oct 19 07:30:06 EDT 2026": drop the zone name, which strptime can't read reliably.
    parts = text.split()
    try:
        return dt.datetime.strptime(" ".join(parts[:4] + parts[5:6]), "%a %b %d %H:%M:%S %Y")
    except (ValueError, IndexError):
        pass
    for f in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p"):   # run.ps1's Get-Date (en-US)
        try:
            return dt.datetime.strptime(text.strip(), f)
        except ValueError:
            continue
    return None


class When(dt.datetime):
    """A log line's time as it was on the clock, like any other here, and in .offset the hours its zone was from UTC, or None."""
    offset = None


def _when(at, stamp):
    m = re.search(r"\d\d:\d\d:\d\d (\S+) \d{4}$", stamp)
    if at is None or not m:
        return at
    out, num = When(*at.timetuple()[:6]), re.fullmatch(r"([+-])(\d\d):?(\d\d)?", m.group(1))
    out.offset = int(num.group(1) + "1") * (int(num.group(2)) + int(num.group(3) or 0) / 60) if num else ZONES.get(m.group(1))
    return out


def stamped(text):
    return _when(parse_when(text), text)


def apart(a, b):
    x, y = getattr(a, "offset", None), getattr(b, "offset", None)
    return max(0.0, (b - a).total_seconds() - ((y - x) * 3600 if x is not None and y is not None else 0))


def lines(kit, day, log=None):
    out = []
    try:
        text = pathlib.Path(log or pathlib.Path(kit) / f".install/logs/{day}.log").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        m = STAMP.match(line)
        out.append((stamped(m.group(1)), m.group(2)) if m else (None, line))
    return out


def steps(kit, day, mode):
    out = []
    try:
        text = (pathlib.Path(kit) / f".install/logs/steps/{day}-{mode}.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        try:
            r = json.loads(line)
            if r.get("step") and not r.get("replay"):
                out.append((dt.datetime.fromisoformat(str(r["ts"])).replace(tzinfo=None), str(r["step"]), str(r.get("status") or ""), str(r.get("detail") or "")))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def skipped(kit, day, mode):
    said = [re.sub(rf"^{re.escape(mode)} run ", "", t) for w, t in lines(kit, day) if w and re.match(rf"{re.escape(mode)} run (?:skipped|stopped)", t)]
    return said[-1][:200] if said else ""


def said(kit, day, mode):
    tries, out = attempts(kit, day, mode), []
    for i, (w, t) in enumerate(lines(kit, day)):
        if not w or not re.match(rf"(?:start )?{re.escape(mode)}(?![\w-])", t):
            continue
        mine = [a for a in tries if a["at"][0] <= i]            # the last to have got ready by this line is whose it is, until it ends
        a = mine[-1] if mine else None
        if a and a["test"] and (a["at"][2] is None or i <= a["at"][2] or "another run was still finishing" in t):
            continue
        out.append(t)
    return out


def fault(kit):
    """A damaged record used to read as no record, so every run's version was blank and nothing said why (1.10.1)."""
    p = pathlib.Path(kit) / ".install" / "VERSION.json"
    try:
        if isinstance(json.loads(p.read_text(encoding="utf-8-sig")), dict):
            return ""
        why = "it isn't a record of versions"
    except FileNotFoundError:
        return ""
    except OSError as e:
        why = e.strerror or type(e).__name__
    except ValueError:
        why = "it isn't valid JSON"
    return f"the record of installed versions can't be read ({why}), so which release a run was on isn't known: {p}"


def releases(kit):
    """[(when it was installed, version)], oldest first: a datetime, or a date when the record has no hour."""
    try:
        v = json.loads((pathlib.Path(kit) / ".install" / "VERSION.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    if not isinstance(v, dict):
        return []
    out = []
    for e in [v] + list(v.get("history") or []) + ([v["previous"]] if isinstance(v.get("previous"), dict) else []):
        if not isinstance(e, dict):
            continue
        text = str(e.get("installed") or "").strip()
        try:
            out.append((dt.datetime.fromisoformat(text.replace(" ", "T")).replace(tzinfo=None) if len(text) > 10 else dt.date.fromisoformat(text), str(e.get("version") or "")))
        except ValueError:
            continue
    return sorted(out, key=lambda x: began(x[0]))


def began(when):
    """A day as its first moment, so days and datetimes sort together."""
    return when if isinstance(when, dt.datetime) else dt.datetime.combine(when, dt.time(0))


def release_at(rows, when):
    """The version installed at WHEN by ROWS (releases()). "" when nothing was yet, or when the record has only that day and no hour."""
    last = ""
    for at, version in rows:
        if not isinstance(at, dt.datetime) and at == when.date():
            return ""
        if began(at) <= when:
            last = version
    return last


def attempts(kit, day, mode, log=None):
    day, rows, name = str(day), lines(kit, day, log), re.escape(mode)
    out, wait = [], None
    for i, (w, t) in enumerate(rows):
        if not w:
            continue
        m = re.match(rf"start {name}(?![\w-])(.*)", t)
        if m:
            out.append({"id": f"{day}-{mode}-{len(out) + 1}", "day": day, "mode": mode, "n": len(out) + 1, "test": "[test]" in m.group(1).lower(), "from": w, "start": w,
                        "end": None, "rc": None, "outcome": "unfinished", "release": "", "waited": apart(wait[0], w) / 60 if wait else 0.0,
                        "held": wait[1] if wait else "", "steps": [], "at": (i, i, None), "without": ""})
            wait = None
        elif re.match(rf"{name}: waiting for another run", t):
            wait = (w, (re.search(r"\(([^)]*)\)", t) or [None, "another run"])[1])
        elif re.match(rf"{name} run skipped", t):
            wait = None
        elif out and out[-1]["end"] is None:
            none = re.match(rf"{name}: no model run \((.*)\)", t)
            if none:
                out[-1]["without"] = none.group(1)
            m = re.match(rf"end {name} rc=(-?\d+)", t)
            if m:
                rc = int(m.group(1))
                late = rc in (124, 142) or any(x[0] and re.match(rf"{name} run hit its time limit", x[1]) for x in rows[out[-1]["at"][1]:i])
                out[-1].update(end=w, rc=rc, outcome="timeout" if late else "failed" if rc else "ok", at=(out[-1]["at"][0], out[-1]["at"][1], i))
    known = releases(kit) if out else []
    for a in out:
        first = a["at"][1]
        for i in range(first - 1, -1, -1):                # back to where the run before it ended: the lines between are this one getting ready
            w, t = rows[i]
            if w and APART.match(t):
                break
            if w:
                first, a["from"] = i, w
        naps = [(j, int(n.group(1))) for j, (w, t) in enumerate(rows[first:a["at"][2]], first) for n in [re.match(rf"{name}: asleep for .*\((\d+) s\)", t)] if w and n]
        a["asleep"] = (sum(s for j, s in naps if j < a["at"][1]), sum(s for j, s in naps if j > a["at"][1] and a["at"][2]))
        a["at"], a["release"] = (first,) + a["at"][1:], release_at(known, a["start"])
    if out:
        import kit_steps
        for s in steps(kit, day, mode):
            mine = out[0]
            for before, a in zip(out, out[1:]):
                # The checks before a run begins are written down before the log has a line of its; what the run before wrote after its end isn't one of them.
                if s[0] >= a["from"] or kit_steps.kind(s[1]) == "shell" and s[0] > (before["end"] or before["start"]):
                    mine = a
            mine["steps"].append(s)
            if s[1] == "model" and s[2] in ("degraded", "skipped") and not mine["without"]:
                mine["without"] = s[3] or "the model wrote nothing"
    return out
