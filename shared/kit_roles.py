"""kit_roles: hours by role (1.9.8), for `kit-meetload roles`, and the one count a desk of your own can put another view on.

Your calendar holds several lives at once. You say what they are and how many hours a week each should get, in
memory/context/roles.md, one line a role:

    - work: 40 a week: standup, review, planning, [work]
    - study: 6 a week: class, reading, assignment
    - family: 10 a week: dinner, school run, date night

The words after the second colon are what a meeting's title holds when it belongs to that role (a calendar's name in square brackets
counts every event on that calendar). An event goes to the first role one of whose words it holds; the rest are "not placed".

  rules(text)                        [{"role", "target" (hours a week, or None), "words": [...], "calendars": [...]}], and the lines it couldn't read
  place(event, rules)                the role an event belongs to, or "". One found on two calendars is on both, whichever was read first:
                                     the first line of roles.md that names either, or a word of its title, has it (1.10)
  count(raw, rules, start, end)      {"weeks": n, "roles": {role: {"hours", "a_week", "target", "events": n, "biggest": {...}}}, "unplaced": {...}}
                                     from the calendar's events between two days: timed ones only, not declined, not marked free
  could_move(report)                 the one thing that could move: in the role furthest over its target, the meeting that costs the
                                     most each week, and the role furthest under that it could make room for
  by_month(raw, groups, start, end)  {"YYYY-MM": {group: hours}} for another view of the same count (a desk's own groups of words)
  quiet(raw, rules, monday, n=3)     the roles with nothing on the calendar in each of the N weeks that end with this one (1.9.9)
  free_evening(raw, first, days, at, hours, skip, rest)
                                     the first evening from FIRST on that has nothing timed on it (nor anything that began that day
                                     with no end to go by), isn't one you've set aside, and
                                     isn't inside the rest day

`kit-meetload roles --quiet` (1.9.9) is a role that got no hours: each role with nothing three weeks running, and the one evening in
the next two weeks that could take it.

Hours are counted once: two events at the same time in one role don't double it, and an event in two roles' words goes to the first.
Read only. Standard library and Kit's calendar reader only.
"""
import datetime as dt
import re

import kit_occur
from kit_occur import by_day, hours, when  # noqa: F401 - a desk of your own counts with them from here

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


def _holds(title, word):
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", title) is not None


def place(ev, rule_list):
    title = str(ev.get("title") or ev.get("subject") or "").lower()
    cals = {str(c or "").strip().lower() for c in ev.get("calendars") or [ev.get("calendar")]} - {""}
    for r in rule_list:
        if cals & set(r["calendars"]) or any(_holds(title, w) for w in r["words"]):
            return r["role"]
    return ""


def timed(raw, start, end, long=False):
    """The events that count, each once: [{"s", "e", "title", "calendar", "series"}] between START and END (days, END not included).
    LONG keeps the ones that run sixteen hours or more (1.9.10, X17): they're left out of the hours, as a day blocked off rather
    than a meeting, and they still fill the time they cover."""
    a, b = dt.datetime.combine(start, dt.time(0)), dt.datetime.combine(end, dt.time(0))
    out = [{"s": max(r["s"], a), "e": min(r["e"], b), "title": r["title"], "calendar": r["calendar"], "series": bool(r["recurring"] or r["ev"].get("series_id") or r["ev"].get("recurrence")), "guess": r["guess"],
            "ev": dict(r["ev"], calendars=r["calendars"]) if len(r["calendars"]) > 1 else r["ev"]}
           for r in kit_occur.rows(raw, a, b) if long or r["e"] - r["s"] < LONG]
    return sorted(out, key=lambda x: (x["s"], x["e"], x["title"]))


def count(raw, rule_list, start, end):
    weeks = max((end - start).days / 7.0, 1 / 7.0)
    spans, events, titles = {}, {}, {}
    for x in timed(raw, start, end):
        role = place(x["ev"], rule_list)
        spans.setdefault(role, []).append((x["s"], x["e"]))
        events[role] = events.get(role, 0) + 1
        t = titles.setdefault(role, {}).setdefault(x["title"].lower(), {"title": x["title"], "spans": [], "times": 0})
        t["spans"].append((x["s"], x["e"]))
        t["times"] += 1
    for t in (t for ts in titles.values() for t in ts.values()):
        t["hours"] = hours(t.pop("spans"))                # in the hours that pass, as the role's own total is (1.10, R46)
    out = {"from": start.isoformat(), "to": (end - dt.timedelta(days=1)).isoformat(), "weeks": round(weeks, 2), "roles": {}, "unplaced": None}
    for r in rule_list:
        h = hours(spans.get(r["role"], []))
        big = max(titles.get(r["role"], {}).values(), key=lambda t: (t["hours"], t["title"]), default=None)
        out["roles"][r["role"]] = {"hours": round(h, 2), "a_week": round(h / weeks, 2), "target": r["target"], "events": events.get(r["role"], 0),
                                   "biggest": {"title": big["title"], "a_week": round(big["hours"] / weeks, 2), "times": big["times"]} if big else None}
    if "" in spans:
        h = hours(spans[""])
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
        out.setdefault(month, {})[role] = round(hours(sp), 2)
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
        if day.isoformat() in skip or any(x["s"] < b and (x["e"] > a or x["guess"] and x["s"].date() == day) for x in evs):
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
        print(json.dumps({**report, "could_move": could_move(report), "unread": bad, "incomplete": kit_calread.incomplete()}, indent=1))
        return 0
    print("\n".join(lines(report, bad) + [x for x in (kit_calread.incomplete(),) if x]))
    return 0


def _quiet(rule_list, bad, monday, today, weeks, frm, js, ics, as_json):
    import json

    import kit_calread
    import kit_daily as kd
    import kit_desk as desk
    import kit_ledger
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", frm or "18:00")
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise desk.Fail("--from is the hour an evening starts, like 18:00")
    at = (int(m.group(1)), int(m.group(2) or 0))
    try:
        raw = kit_calread.read(monday - dt.timedelta(weeks=weeks + 11), today + dt.timedelta(days=16), js, ics)
    except kit_calread.Fail as e:
        raise desk.Fail(str(e))
    rows = quiet(raw, rule_list, monday, weeks)
    kept, unsure = set(), []                              # what an evening couldn't be held against is said (1.10): it was passed over
    try:
        kept = {r["day"] for r in desk.load(desk.kit() / "evenings.json", "kit-meetload", {"rows": []})["rows"]}
    except (desk.Fail, kit_ledger.LedgerError, KeyError, TypeError):
        unsure.append("the evenings you've set aside (evenings.json can't be read)")
    rest = None
    try:
        import kit_restday
        st = kit_restday.Settings()
        if st.day and not st.problem():
            rest = lambda t: st.current(t.astimezone()) is not None  # noqa: E731
        elif st.day:
            unsure.append(f"your rest day ({st.problem()})")
    except Exception as ex:                               # noqa: BLE001 - said below: an evening may fall in the rest day
        rest = None
        unsure.append(f"your rest day (its settings can't be read: {type(ex).__name__})")
    taken = set(kept)
    for r in sorted(rows, key=lambda r: -(r["target"] or 0)):      # the role owed the most gets the first clear evening
        got = free_evening(raw, today + dt.timedelta(days=1), 14, at, 3, taken, rest)
        r["evening"] = {"day": got[0].isoformat(), "from": f"{got[1]:%H:%M}", "to": f"{got[2]:%H:%M}"} if got else None
        if got:
            taken.add(got[0].isoformat())
    since = monday - dt.timedelta(weeks=weeks - 1)
    if as_json:
        print(json.dumps({"weeks": weeks, "from": since.isoformat(), "to": (monday + dt.timedelta(days=6)).isoformat(), "quiet": rows, "unread": list(bad), "not_checked": unsure, "incomplete": kit_calread.incomplete()}, indent=1))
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
    if rows and unsure:
        print("Not checked, so look before you keep an evening: " + "; ".join(unsure) + ".")
    if rows:
        print("An evening is clear when nothing timed is on the calendar then. Kit adds nothing to the calendar.")
    if kit_calread.incomplete():                          # 1.10 (X21): said here too, since an evening may not be free
        print(kit_calread.incomplete())
    return 0
