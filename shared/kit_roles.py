"""kit_roles: hours by role (1.9.8), for `kit-meetload roles`, and the one count a desk of your own can put another view on.

Your calendar holds several lives at once. You say what they are and how many hours a week each should get, in
memory/context/roles.md, one line a role:

    - work: 40 a week: standup, review, planning, [work]
    - study: 6 a week: class, reading, assignment
    - family: 10 a week: dinner, school run, date night

The words after the second colon are what a meeting's title holds when it belongs to that role (a calendar's name in square brackets
counts every event on that calendar). An event goes to the first role one of whose words it holds; the rest are "not placed".

  rules(text)                        [{"role", "target" (hours a week, or None), "words": [...], "calendars": [...]}], and the lines it couldn't read
  place(event, rules)                the role an event belongs to, or ""
  count(raw, rules, start, end)      {"weeks": n, "roles": {role: {"hours", "a_week", "target", "events": n, "biggest": {...}}}, "unplaced": {...}}
                                     from the calendar's events between two days: timed ones only, not declined, not marked free
  could_move(report)                 the one thing that could move: in the role furthest over its target, the meeting that costs the
                                     most each week, and the role furthest under that it could make room for
  by_month(raw, groups, start, end)  {"YYYY-MM": {group: hours}} for another view of the same count (a desk's own groups of words)
  quiet(raw, rules, monday, n=3)     the roles with nothing on the calendar in each of the N weeks that end with this one (1.9.9)
  free_evening(raw, first, days, at, hours, skip, rest)
                                     the first evening from FIRST on that has nothing timed on it, isn't one you've set aside, and
                                     isn't inside the rest day

`kit-meetload roles --quiet` (1.9.9) is a role that got no hours: each role with nothing three weeks running, and the one evening in
the next two weeks that could take it.

Hours are counted once: two events at the same time in one role don't double it, and an event in two roles' words goes to the first.
Read only. Standard library and Kit's calendar reader only.
"""
import datetime as dt
import re

LONG = dt.timedelta(hours=16)
LINE = re.compile(r"^\s*[-*]\s*\**([^:*]+?)\**\s*:\s*(?:(\d+(?:\.\d+)?)\s*(?:h|hours?)?\s*a\s*week\s*:)?\s*(.*)$", re.I)


def rules(text):
    out, bad = [], []
    for ln in str(text or "").splitlines():
        if not ln.strip() or ln.lstrip().startswith(("#", ">", "<!--")):
            continue
        m = LINE.match(ln)
        if not m:
            if ln.lstrip().startswith(("-", "*")):
                bad.append(ln.strip()[:80])
            continue
        role = " ".join(m.group(1).split())
        parts = [p.strip() for p in m.group(3).split(",") if p.strip()]
        cals = [p[1:-1].strip().lower() for p in parts if p.startswith("[") and p.endswith("]") and p[1:-1].strip()]
        words = [p.lower() for p in parts if not (p.startswith("[") and p.endswith("]"))]
        if not role or not (words or cals):
            bad.append(ln.strip()[:80])
            continue
        out.append({"role": role, "target": float(m.group(2)) if m.group(2) else None, "words": words, "calendars": cals})
    return out, bad


def _when(s):
    s = str(s or "").strip()
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if len(s) > 10 else s)
    except ValueError:
        return None
    if t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return t


def _holds(title, word):
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", title) is not None


def place(ev, rule_list):
    title = str(ev.get("title") or ev.get("subject") or "").lower()
    cal = str(ev.get("calendar") or "").strip().lower()
    for r in rule_list:
        if (cal and cal in r["calendars"]) or any(_holds(title, w) for w in r["words"]):
            return r["role"]
    return ""


def _one(a, b):
    """Two rows with one title, start and end are one event unless something says they're two (1.9.10, X28): two places, two people
    who called them, or two numbers on one calendar. The title and the times alone were looked at, so of two visits at one hour to
    two churches the second was dropped, and which church showed no visit depended on the order they came in."""
    said = lambda ev, *names: next((str(ev.get(n)).strip().lower() for n in names if ev.get(n) and not isinstance(ev.get(n), dict)),  # noqa: E731
                                   str((ev.get(names[0]) or {}).get("email") or (ev.get(names[0]) or {}).get("name") or "").strip().lower() if isinstance(ev.get(names[0]), dict) else "")
    ia, ib = said(a, "id", "uid"), said(b, "id", "uid")
    if ia and ia == ib:
        return True
    for names in (("location",), ("organizer_email",), ("organizer",)):
        x, y = said(a, *names), said(b, *names)
        if x and y and x != y:
            return False
    return not (ia and ib and said(a, "calendar") == said(b, "calendar"))


def timed(raw, start, end, long=False):
    """The events that count, each once: [{"s", "e", "title", "calendar", "series"}] between START and END (days, END not included).
    LONG keeps the ones that run sixteen hours or more (1.9.10, X17): they're left out of the hours, as a day blocked off rather
    than a meeting, and they still fill the time they cover."""
    a, b = dt.datetime.combine(start, dt.time(0)), dt.datetime.combine(end, dt.time(0))
    out, seen = [], {}
    for ev in raw if isinstance(raw, list) else []:
        if not isinstance(ev, dict) or ev.get("all_day") or str(ev.get("my_response") or "").lower() in ("declined", "decline") or str(ev.get("show_as") or "").lower() == "free":
            continue
        s, e = _when(ev.get("start")), _when(ev.get("end") or ev.get("start"))
        if not s or not e or e <= s or s >= b or e <= a or e - s >= LONG and not long:
            continue
        title = str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)"
        key = (title.lower(), s, e)
        if any(_one(ev, other) for other in seen.get(key, [])):
            continue
        seen.setdefault(key, []).append(ev)
        out.append({"s": max(s, a), "e": min(e, b), "title": title, "calendar": str(ev.get("calendar") or ""), "series": bool(ev.get("recurring") or ev.get("series_id") or ev.get("recurrence")), "ev": ev})
    return sorted(out, key=lambda x: (x["s"], x["e"], x["title"]))


def by_day(s, e):
    """A span cut at each midnight (1.9.10, X29), so the part of a late visit that falls on Monday, or on the first of the month,
    is counted there. It was all counted where it started."""
    out = []
    while s.date() < e.date():
        cut = dt.datetime.combine(s.date() + dt.timedelta(days=1), dt.time(0))
        out.append((s, cut))
        s = cut
    if e > s:
        out.append((s, e))
    return out


def _hours(spans):
    total, last = 0.0, None
    for s, e in sorted(spans):
        if last is None or s >= last:
            total += (e - s).total_seconds()
            last = e
        elif e > last:
            total += (e - last).total_seconds()
            last = e
    return total / 3600.0


def count(raw, rule_list, start, end):
    weeks = max((end - start).days / 7.0, 1 / 7.0)
    spans, events, titles = {}, {}, {}
    for x in timed(raw, start, end):
        role = place(x["ev"], rule_list)
        spans.setdefault(role, []).append((x["s"], x["e"]))
        events[role] = events.get(role, 0) + 1
        t = titles.setdefault(role, {}).setdefault(x["title"].lower(), {"title": x["title"], "hours": 0.0, "times": 0})
        t["hours"] += (x["e"] - x["s"]).total_seconds() / 3600.0
        t["times"] += 1
    out = {"from": start.isoformat(), "to": (end - dt.timedelta(days=1)).isoformat(), "weeks": round(weeks, 2), "roles": {}, "unplaced": None}
    for r in rule_list:
        h = _hours(spans.get(r["role"], []))
        big = max(titles.get(r["role"], {}).values(), key=lambda t: (t["hours"], t["title"]), default=None)
        out["roles"][r["role"]] = {"hours": round(h, 2), "a_week": round(h / weeks, 2), "target": r["target"], "events": events.get(r["role"], 0),
                                   "biggest": {"title": big["title"], "a_week": round(big["hours"] / weeks, 2), "times": big["times"]} if big else None}
    if "" in spans:
        h = _hours(spans[""])
        most = sorted(titles[""].values(), key=lambda t: (-t["hours"], t["title"]))[:5]
        out["unplaced"] = {"hours": round(h, 2), "a_week": round(h / weeks, 2), "events": events[""], "most": [{"title": t["title"], "hours": round(t["hours"], 2)} for t in most]}
    return out


def could_move(report):
    """{"from", "over", "title", "a_week", "to", "under"} or None: nothing is over its target, or nothing there repeats."""
    judged = [(n, r) for n, r in report["roles"].items() if r["target"] is not None]
    over = sorted(((r["a_week"] - r["target"], n) for n, r in judged if r["a_week"] - r["target"] >= 0.5), reverse=True)
    under = sorted(((r["target"] - r["a_week"], n) for n, r in judged if r["target"] - r["a_week"] >= 0.5), reverse=True)
    if not over:
        return None
    gap, name = over[0]
    big = report["roles"][name]["biggest"]
    if not big:
        return None
    return {"from": name, "over": round(gap, 1), "title": big["title"], "a_week": big["a_week"], "times": big["times"],
            "to": under[0][1] if under else "", "under": round(under[0][0], 1) if under else 0.0}


def by_month(raw, groups, start, end):
    """GROUPS: [(name, [words])], the first match winning. {"YYYY-MM": {name: hours, "": hours not in any group}}."""
    rule_list = [{"role": n, "target": None, "words": [w.lower() for w in words], "calendars": []} for n, words in groups]
    spans = {}
    for x in timed(raw, start, end):
        role = place(x["ev"], rule_list)
        for s, e in by_day(x["s"], x["e"]):
            spans.setdefault((f"{s.year:04d}-{s.month:02d}", role), []).append((s, e))
    out = {}
    for (month, role), sp in sorted(spans.items()):
        out.setdefault(month, {})[role] = round(_hours(sp), 2)
    return out


def quiet(raw, rule_list, monday, n=3):
    """[{"role", "target", "last": the day it last had something, or ""}] for the roles with no timed event in any of the N weeks that
    end with the week of MONDAY. A role whose target is 0 is one you mean to give nothing, and is left out."""
    start, end = monday - dt.timedelta(weeks=n - 1), monday + dt.timedelta(weeks=1)
    had, last = set(), {}
    for x in timed(raw, start - dt.timedelta(weeks=12), end):
        role = place(x["ev"], rule_list)
        if not role:
            continue
        if x["s"].date() >= start:
            had.add(role)
        else:
            last[role] = max(last.get(role, x["s"].date()), x["s"].date())
    return [{"role": r["role"], "target": r["target"], "last": last[r["role"]].isoformat() if r["role"] in last else ""} for r in rule_list if r["role"] not in had and r["target"] != 0]


def free_evening(raw, first, days=14, at=(18, 0), hours=3, skip=(), rest=None):
    """(day, start, end) for the first evening from FIRST on, within DAYS, with nothing timed between AT and HOURS hours later. SKIP is the
    days already taken (set aside, or given to another role); REST, when given, says whether a moment is inside the rest day."""
    evs = timed(raw, first - dt.timedelta(days=31), first + dt.timedelta(days=days + 1), long=True)     # whatever is busy then, a long shift or a block of days too (1.9.10, X17)
    for i in range(days):
        day = first + dt.timedelta(days=i)
        a = dt.datetime.combine(day, dt.time(*at))
        b = a + dt.timedelta(hours=hours)
        if day.isoformat() in skip or any(x["s"] < b and x["e"] > a for x in evs):
            continue
        if rest and (rest(a) or rest(b - dt.timedelta(minutes=1))):
            continue
        return day, a, b
    return None


def _h(x):
    return f"{x:.1f}".rstrip("0").rstrip(".") if x % 1 else f"{int(x)}"


def lines(report, bad=()):
    out = [f"Hours by role, {report['from']} to {report['to']} ({_h(report['weeks'])} weeks), a week on average:"]
    wide = max([len(n) for n in report["roles"]] + ([len("not placed")] if report["unplaced"] else []), default=4)
    for name, r in report["roles"].items():
        t = r["target"]
        if t is None:
            verdict = "no target set"
        elif abs(r["a_week"] - t) < 0.5:
            verdict = f"on its {_h(t)}"
        else:
            verdict = f"{_h(abs(r['a_week'] - t))} {'over' if r['a_week'] > t else 'under'} its {_h(t)}"
        out.append(f"  {name.ljust(wide)}  {_h(r['a_week']).rjust(5)} h  {verdict}" + (f"  ({r['events']} events)" if r["events"] else "  (nothing on the calendar)"))
    u = report["unplaced"]
    if u:
        out.append(f"  {'not placed'.ljust(wide)}  {_h(u['a_week']).rjust(5)} h  " + "; ".join(f"{m['title']} ({_h(m['hours'])} h)" for m in u["most"][:3]))
    m = could_move(report)
    if m:
        out.append(f"One thing that could move: \"{m['title']}\" takes {_h(m['a_week'])} h a week of {m['from']}, which is {_h(m['over'])} h over."
                   + (f" {m['to']} is {_h(m['under'])} h under." if m["to"] else ""))
    elif any(r["target"] is not None for r in report["roles"].values()):
        out.append("Nothing is over its target by half an hour or more.")
    for b in bad:
        out.append(f"A line in roles.md Kit couldn't read: {b}")
    return out


USAGE = "kit-meetload roles [--weeks 4] [--ahead] [--json FILE | --ics FILE] [--as-json] | roles --quiet [--weeks 3] [--from 18:00] [--json FILE | --ics FILE] [--as-json]"
SETUP = """memory/context/roles.md isn't there yet. One line a role, the hours a week you'd give it, and the words its meetings' titles hold:

    - work: 40 a week: standup, review, planning, [Work]
    - study: 6 a week: class, reading, assignment
    - family: 10 a week: dinner, school run

A calendar's name in square brackets counts everything on that calendar. Leave "N a week:" out for a role with no target."""


def cmd(ml, argv):
    import json

    import kit_calread
    import kit_daily as kd
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    js, ics, ahead, as_json = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.flag(argv, "--ahead"), desk.flag(argv, "--as-json")
    silent, frm = desk.flag(argv, "--quiet"), desk.opt(argv, "--from")
    weeks = desk.number(desk.opt(argv, "--weeks", "3" if silent else "4"), "--weeks", 1, 26, True)
    desk.done(argv, USAGE)
    if silent and ahead:                                  # 1.9.10 (X18): every use of --ahead was refused, with a word about --from
        raise desk.Fail("--quiet looks back, so --ahead doesn't go with it")
    if frm and not silent:
        raise desk.Fail("--from goes with --quiet: the hour an evening starts")
    path = kd.KIT / "memory" / "context" / "roles.md"
    try:
        rule_list, bad = rules(path.read_text(encoding="utf-8"))
    except OSError:
        raise desk.Fail(SETUP)
    if not rule_list:
        raise desk.Fail("roles.md names no role Kit can read. " + SETUP.split("\n", 1)[1].strip())
    today = kd.today()
    monday = today - dt.timedelta(days=today.weekday())
    if silent:                                            # 1.9.9: a role that got no hours
        return _quiet(rule_list, bad, monday, today, int(weeks), frm, js, ics, as_json)
    start, end = (monday, monday + dt.timedelta(weeks=weeks)) if ahead else (monday - dt.timedelta(weeks=weeks - 1), monday + dt.timedelta(weeks=1))
    try:
        raw = kit_calread.read(start, end, js, ics)
    except kit_calread.Fail as e:
        raise desk.Fail(str(e))
    report = count(raw, rule_list, start, end)
    if as_json:
        print(json.dumps({**report, "could_move": could_move(report), "unread": bad}, indent=1))
        return 0
    print("\n".join(lines(report, bad)))
    return 0


def _quiet(rule_list, bad, monday, today, weeks, frm, js, ics, as_json):
    import json

    import kit_calread
    import kit_daily as kd
    import kit_desk as desk
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", frm or "18:00")
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise desk.Fail("--from is the hour an evening starts, like 18:00")
    at = (int(m.group(1)), int(m.group(2) or 0))
    try:
        raw = kit_calread.read(monday - dt.timedelta(weeks=weeks + 11), today + dt.timedelta(days=16), js, ics)
    except kit_calread.Fail as e:
        raise desk.Fail(str(e))
    rows = quiet(raw, rule_list, monday, weeks)
    kept = set()
    try:
        kept = {r["day"] for r in desk.load(desk.kit() / "evenings.json", "kit-meetload", {"rows": []})["rows"]}
    except (desk.Fail, KeyError, TypeError):
        pass
    rest = None
    try:
        import kit_restday
        st = kit_restday.Settings()
        if st.day and not st.problem():
            rest = lambda t: st.current(t.astimezone()) is not None  # noqa: E731
    except Exception:                                     # noqa: BLE001 - quiet: no rest day set, or one that can't be worked out, rules no evening out
        rest = None
    taken = set(kept)
    for r in sorted(rows, key=lambda r: -(r["target"] or 0)):      # the role owed the most gets the first clear evening
        got = free_evening(raw, today + dt.timedelta(days=1), 14, at, 3, taken, rest)
        r["evening"] = {"day": got[0].isoformat(), "from": f"{got[1]:%H:%M}", "to": f"{got[2]:%H:%M}"} if got else None
        if got:
            taken.add(got[0].isoformat())
    since = monday - dt.timedelta(weeks=weeks - 1)
    if as_json:
        print(json.dumps({"weeks": weeks, "from": since.isoformat(), "to": (monday + dt.timedelta(days=6)).isoformat(), "quiet": rows, "unread": list(bad)}, indent=1))
        return 0
    n = {1: "a week", 2: "two weeks running", 3: "three weeks running", 4: "four weeks running"}.get(weeks, f"{weeks} weeks running")
    if not rows:
        print(f"Every role in roles.md had something on the calendar in the last {weeks} week{'s' if weeks != 1 else ''} ({kd.fmt(since)} to {kd.fmt(monday + dt.timedelta(days=6))}).")
    for r in rows:
        last = f"; the last thing it had was on {kd.fmt(dt.date.fromisoformat(r['last']))}" if r["last"] else ""
        print(f"{r['role']}: nothing on the calendar for {n} (since {kd.fmt(since)})" + (f", against {_h(r['target'])} h a week" if r["target"] is not None else "") + last + ".")
        e = r["evening"]
        if e:
            d = dt.date.fromisoformat(e["day"])
            print(f"  The one evening that could take it: {d:%a} {kd.fmt(d)}, {e['from']} to {e['to']} is clear. `kit-meetload evening add {e['day']} --from {e['from']} --note \"{r['role']}\"` keeps it.")
        else:
            print(f"  No evening in the next two weeks is clear from {at[0]:02d}:{at[1]:02d}" + (", outside the rest day and the evenings you've set aside" if rest or kept else "") + ".")
    for b in bad:
        print(f"A line in roles.md Kit couldn't read: {b}")
    if rows:
        print("An evening is clear when nothing timed is on the calendar then. Kit adds nothing to the calendar.")
    return 0
