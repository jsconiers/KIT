"""kit_mornings: a week of mornings, timed (1.9.9), for `kit-reliability mornings`.

1.9.8's first aim was a quicker morning: Kit reads the calendar and the inbox itself before the model starts, so the model reads two
pages instead of asking and waiting. This is how that's checked, from the run's own records and nothing else: the mornings before
the day a release was installed and the mornings from it on, each part timed.

  before the model   from the run's first line in the day's log to "start morning": the checks, the hooks, Kit's own parts of the brief
  reading ahead      the calendar and the inbox as Kit read them, by the time each took (the day's log says)
  the model          "start morning" to "end morning"
  after the model    from the model's end to the last step the run's record has (the delivery)

  mornings(kit, since)        [{"day", "before", "ahead", "ahead_read", "model", "after", "whole", "ok", "steps": {step: seconds}}], oldest first
  installed(kit, version)     the day that release was installed (.install/VERSION.json), or None
  compare(rows, day, n=7)     {"day", "before": [the n mornings before DAY], "after": [the n from DAY on], "parts": {part: [median before,
                              median after]}, "slowest": [(section, median seconds)] of the mornings after}
  verdict(c)                  what that shows, in sentences: whether the model's part got shorter, and what to try when it didn't
  lines(c, each=False)        the screen

Medians, since one slow morning isn't the week; a morning whose run failed or was stopped at its time limit is shown and left out of
them. It only reads. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import statistics

PARTS = ("before", "ahead", "model", "after", "whole")
NAMES = {"before": "before the model", "ahead": "reading ahead", "model": "the model", "after": "after the model", "whole": "the whole run"}
AHEAD = re.compile(r"kit-briefprep: the (calendar|inbox): read at \d\d:\d\d:\d\d in ([\d.]+) s")


def _stamped(log):
    """[(when or None, the rest of the line)] for a day's log: a stamped line has its time, any other line None."""
    import kit_reliability as kr
    out = []
    try:
        text = pathlib.Path(log).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return out
    for line in text.splitlines():
        m = kr.STAMP.match(line)
        out.append((kr.parse_when(m.group(1)), m.group(2)) if m else (None, line))
    return out


def _steps(kit, day):
    """[(step, when)] from the run's own record of that morning, in order; a replay's lines left out."""
    out = []
    try:
        text = (pathlib.Path(kit) / ".install" / "logs" / "steps" / f"{day}-morning.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        try:
            r = json.loads(line)
            if not r.get("replay"):
                out.append((str(r["step"]), dt.datetime.fromisoformat(str(r["ts"]))))
        except (ValueError, KeyError, TypeError):
            continue
    return out


def one(kit, log):
    """The morning run in one day's log, timed, or None when the day had none. A test run (start morning test) isn't a morning."""
    rows = _stamped(log)
    starts = [i for i, (w, t) in enumerate(rows) if w and re.fullmatch(r"start morning\s*", t)]
    if not starts:
        return None
    # 1.9.10 (X36): a start is paired with the end that comes before the next start. The first start was paired with the next end
    # whatever lay between, so a run stopped at 07:00 and one that took two minutes at 08:00 read as one run of an hour and two
    # minutes. The morning that's timed is the last that ran to its end, or the last that began when none did.
    tries = []
    for n, i in enumerate(starts):
        stop = starts[n + 1] if n + 1 < len(starts) else len(rows)
        tries.append((i, next((j for j in range(i + 1, stop) if rows[j][0] and re.match(r"end morning rc=(\d+)", rows[j][1])), None)))
    start, end = next((t for t in reversed(tries) if t[1] is not None), tries[-1])
    first = start
    for i in range(start - 1, -1, -1):                    # back to where the run before it ended: the lines between are this run getting ready
        w, t = rows[i]
        if w and re.match(r"(?:end \w+ rc=|start \w+|\w+ run skipped|replay )", t):
            break
        if w:
            first = i
    day = pathlib.Path(log).stem
    began, model_at = rows[first][0], rows[start][0]
    ended = rows[end][0] if end is not None else None
    rc = int(re.match(r"end morning rc=(\d+)", rows[end][1]).group(1)) if end is not None else None
    ahead, read = 0.0, 0
    for _w, t in rows[first:start]:
        m = AHEAD.search(t)
        if m:
            ahead += float(m.group(2))
            read += 1
    steps, last = {}, began
    recorded = _steps(kit, day)
    for step, when in recorded:
        if last and when >= last:
            steps[step] = steps.get(step, 0.0) + (when - last).total_seconds()
        last = when
    final = max([w for _s, w in recorded if ended and w >= ended] or [ended]) if ended else None
    timed_out = any(w is None and "hit its time limit" in t or (w and "hit its time limit" in t) for w, t in rows[start:(end or len(rows))])
    row = {"day": day, "at": (began or model_at).isoformat(timespec="seconds"), "tries": len(tries), "before": (model_at - began).total_seconds() if began and model_at and first != start else None,
           "ahead": round(ahead, 1) if read else None, "ahead_read": read,
           "model": (ended - model_at).total_seconds() if ended and model_at else None,
           "after": (final - ended).total_seconds() if final and ended and final > ended else None,
           "ok": rc == 0 and not timed_out, "steps": {k: round(v, 1) for k, v in steps.items()}}
    row["whole"] = sum(row[k] for k in ("before", "model", "after") if row[k] is not None) if row["model"] is not None else None
    return row


def mornings(kit, since=None):
    logs = pathlib.Path(kit) / ".install" / "logs"
    out = []
    for log in sorted(logs.glob("????-??-??.log")) if logs.is_dir() else []:
        try:
            day = dt.date.fromisoformat(log.stem)
        except ValueError:
            continue
        if since and day < since:
            continue
        row = one(kit, log)
        if row:
            out.append(row)
    return out


def installed(kit, version):
    try:
        v = json.loads((pathlib.Path(kit) / ".install" / "VERSION.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    days = []
    for e in [v] + list(v.get("history") or []) + ([v["previous"]] if isinstance(v.get("previous"), dict) else []):
        if isinstance(e, dict) and str(e.get("version") or "") == version:
            try:
                days.append(dt.date.fromisoformat(str(e.get("installed") or "")[:10]))
            except ValueError:
                continue
    return min(days) if days else None


def installed_at(kit, version):
    """(when VERSION was installed, when the release after it was, each a datetime, a date when the record has no hour, or None)
    (1.9.10, X37). The hour was dropped, so a morning run before an evening install was counted as a morning of the new release;
    and the mornings of later releases stayed in its count."""
    try:
        v = json.loads((pathlib.Path(kit) / ".install" / "VERSION.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None, None
    seen = []
    for e in [v] + list(v.get("history") or []) + ([v["previous"]] if isinstance(v.get("previous"), dict) else []):
        if not isinstance(e, dict):
            continue
        text = str(e.get("installed") or "").strip()
        try:
            when = dt.datetime.fromisoformat(text.replace(" ", "T")) if len(text) > 10 else dt.date.fromisoformat(text)
        except ValueError:
            continue
        seen.append((when, str(e.get("version") or "")))
    at_start = lambda w: w if isinstance(w, dt.datetime) else dt.datetime.combine(w, dt.time(0))  # noqa: E731
    mine = sorted((w for w, ver in seen if ver == version), key=at_start)
    if not mine:
        return None, None
    later = sorted((w for w, ver in seen if ver != version and at_start(w) > at_start(mine[0])), key=at_start)
    return mine[0], (later[0] if later else None)


def _median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def sections(kit, days):
    """[(section, its median seconds)] of Kit's own parts of the brief on DAYS, slowest first (.install/logs/sections.jsonl)."""
    got = {}
    try:
        text = (pathlib.Path(kit) / ".install" / "logs" / "sections.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    want = set(days)
    for line in text.splitlines():
        try:
            r = json.loads(line)
            if str(r.get("at"))[:10] in want and isinstance(r.get("run_ms"), (int, float)):
                got.setdefault(str(r["section"]), []).append(r["run_ms"] / 1000)
        except (ValueError, KeyError, TypeError):
            continue
    return sorted(((s, round(statistics.median(v), 1)) for s, v in got.items()), key=lambda x: -x[1])


def compare(kit, rows, day, n=7, until=None):
    """DAY is a date, or the moment of an install; UNTIL, when given, is where the next release begins. With only a date for an
    install, a morning on that day could be either side of it, so it's left out and named in "unsure"."""
    unsure = []
    if isinstance(day, dt.datetime):
        at, cut = day.isoformat(timespec="seconds"), day.date().isoformat()
        before, after = [r for r in rows if r.get("at", r["day"]) < at], [r for r in rows if r.get("at", r["day"]) >= at]
    else:
        cut = day.isoformat()
        before, after = [r for r in rows if r["day"] < cut], [r for r in rows if r["day"] >= cut]
    if until is not None:
        end = until.isoformat(timespec="seconds") if isinstance(until, dt.datetime) else until.isoformat()
        after = [r for r in after if (r.get("at", r["day"]) if isinstance(until, dt.datetime) else r["day"]) < end]
        if not isinstance(until, dt.datetime):
            unsure += [r["day"] for r in rows if r["day"] == end]
    before, after = before[-n:], after[:n]
    good = lambda rs: [r for r in rs if r["ok"]]  # noqa: E731
    parts = {p: [_median(r[p] for r in good(before)), _median(r[p] for r in good(after))] for p in PARTS}
    steps = sorted({s for r in before + after for s in r["steps"]})
    return {"day": cut, "unsure": sorted(set(unsure)), "before": before, "after": after, "parts": parts, "counted": [len(good(before)), len(good(after))],
            "steps": {s: [_median(r["steps"].get(s) for r in good(before)), _median(r["steps"].get(s) for r in good(after))] for s in steps},
            "slowest": sections(kit, [r["day"] for r in after])[:5], "ahead_read": sum(1 for r in after if r["ahead_read"])}


def hm(seconds):
    if seconds is None:
        return "-"
    s = int(round(seconds))
    return f"{s // 60}m {s % 60:02d}s" if s >= 60 else f"{s}s"


def verdict(c, name="it", need=3):
    """Sentences. The model's part is called shorter when its median fell by a tenth or more."""
    nb, na = c["counted"]
    if nb < need or na < need:
        short = "after" if na < need else "before"
        have = na if na < need else nb
        return [f"Too few mornings {short} {name} to say yet ({have} that ran to the end; {need} are needed, and seven make a week). Ask again later."]
    was, now = c["parts"]["model"]
    out = []
    if was and now is not None and now <= was * 0.9:
        out.append(f"The model's part got shorter: {hm(was)} before, {hm(now)} after, {round((was - now) / was * 100)}% less.")
        if c["parts"]["whole"][0] and c["parts"]["whole"][1] and c["parts"]["whole"][1] >= c["parts"]["whole"][0]:
            out.append(f"The whole run didn't: {hm(c['parts']['whole'][0])} before, {hm(c['parts']['whole'][1])} after. What the model no longer waits for, Kit now does first.")
        return out
    out.append(f"The model's part is no shorter: {hm(was)} before, {hm(now)} after.")
    tried = len(c["after"])
    if c["ahead_read"] < tried:
        out.append(f"Reading ahead happened on {c['ahead_read']} of those {tried} mornings. To try: `kit-briefprep ahead morning` says what was read and why a part wasn't; "
                   "BRIEF_AHEAD in the config turns it on, and AHEAD_SECONDS (40) is how long each part may take.")
    else:
        out.append("Reading ahead did happen every one of those mornings, so the calendar and the inbox weren't what the model was waiting on.")
        if c["slowest"]:
            out.append("To try: the parts of the brief Kit makes itself that take longest are " + ", ".join(f"{s} ({hm(t)})" for s, t in c["slowest"][:3])
                       + "; `kit-tasks wasted` shows which of the model's own sections cost the most for what they say.")
        else:
            out.append("To try: `kit-tasks wasted` shows which sections cost the most for what they say; one the model still fetches for itself is the next to read ahead.")
    return out


def lines(c, name="it", each=False):
    nb, na = len(c["before"]), len(c["after"])
    if not nb and not na:
        return ["No morning run is in the logs yet (.install/logs/YYYY-MM-DD.log)."]
    day = dt.date.fromisoformat(c["day"])
    when = f"{day:%d-%b-%Y}"
    out = [f"Mornings before and after {name}" + ("" if when in name else f" ({when})") + f": {nb} before, {na} after" + (" so far" if na < 7 else "") + ". Medians of the ones that ran to the end:",
           f"  {'':<18}{'before':>10}{'after':>10}"]
    for p in PARTS:
        was, now = c["parts"][p]
        change = ""
        if was and now is not None and p != "ahead":
            pct = round((now - was) / was * 100)
            change = f"   {abs(pct)}% {'shorter' if pct < 0 else 'longer'}" if abs(pct) >= 5 else "   about the same"
        out.append(f"  {NAMES[p]:<18}{hm(was):>10}{hm(now):>10}{change}")
    if each:
        out.append("Each morning (a * is one left out of the medians: it failed or was stopped):")
        for r in c["before"] + c["after"]:
            out.append(f"  {r['day']}{' ' if r['ok'] else '*'} before {hm(r['before'])}, ahead {hm(r['ahead'])}, model {hm(r['model'])}, after {hm(r['after'])}"
                       + ("   <- from here on" if r["day"] == c["after"][0]["day"] and c["after"] else ""))
        if c["steps"]:
            out.append("By the run's own record of its steps (before, after): " + "; ".join(f"{s} {hm(v[0])}, {hm(v[1])}" for s, v in c["steps"].items()) + ".")
    if c.get("unsure"):
        out.append("Left out, since the record has the day of an install and not the hour, so the morning could be either side of it: " + ", ".join(c["unsure"]) + ".")
    return out + verdict(c, name)


def cmd(argv):
    """kit-reliability mornings [--release VERSION | --since DATE] [--days 7] [--each] [--json]"""
    import kit_day
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    release, since = desk.opt(argv, "--release"), desk.opt(argv, "--since")
    n = desk.number(desk.opt(argv, "--days") or "7", "--days", 1, 60, True)
    each, as_json = desk.flag(argv, "--each"), desk.flag(argv, "--json")
    desk.done(argv, "kit-reliability mornings [--release VERSION | --since DATE] [--days 7] [--each] [--json]")
    kit = desk.kit()
    if release and since:
        raise desk.Fail("--release VERSION or --since DATE, not both")
    if since:
        day = kit_day.read(since, past=True)
        if not day:
            raise desk.Fail(kit_day.no(since))
        name = f"{day:%d-%b-%Y}"
    else:
        release = (release or "1.9.8").lstrip("v")
        at, until = installed_at(kit, release)
        if not at:
            raise desk.Fail(f"this Kit has no record of when {release} was installed (.install/VERSION.json keeps the last few): name the day with --since DATE")
        day, name = at if isinstance(at, dt.date) and not isinstance(at, dt.datetime) else at.date(), f"Kit {release}"
    until = None if since else until
    rows = mornings(kit, day - dt.timedelta(days=n * 4 + 14))
    if since or isinstance(at, dt.datetime):
        c = compare(kit, rows, day if since else at, n, until)
    else:                                                 # only the day is on record: that day's morning could be either side of the install
        c = compare(kit, [r for r in rows if r["day"] != day.isoformat()], day, n, until)
        c["unsure"] = sorted(set(c["unsure"] + [r["day"] for r in rows if r["day"] == day.isoformat()]))
    if as_json:
        print(json.dumps(dict(c, name=name, verdict=verdict(c, name)), indent=1))
        return 0
    print("\n".join(lines(c, name, each)))
    return 0
