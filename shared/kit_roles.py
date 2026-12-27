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


def timed(raw, start, end):
    """The events that count, each once: [{"s", "e", "title", "calendar", "series"}] between START and END (days, END not included)."""
    a, b = dt.datetime.combine(start, dt.time(0)), dt.datetime.combine(end, dt.time(0))
    out, seen = [], set()
    for ev in raw if isinstance(raw, list) else []:
        if not isinstance(ev, dict) or ev.get("all_day") or str(ev.get("my_response") or "").lower() in ("declined", "decline") or str(ev.get("show_as") or "").lower() == "free":
            continue
        s, e = _when(ev.get("start")), _when(ev.get("end") or ev.get("start"))
        if not s or not e or e <= s or s >= b or e <= a or e - s >= LONG:
            continue
        title = str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)"
        key = (title.lower(), s, e)
        if key in seen:
            continue
        seen.add(key)
        out.append({"s": max(s, a), "e": min(e, b), "title": title, "calendar": str(ev.get("calendar") or ""), "series": bool(ev.get("recurring") or ev.get("series_id") or ev.get("recurrence")), "ev": ev})
    return sorted(out, key=lambda x: (x["s"], x["e"], x["title"]))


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
        day = x["s"].date()
        spans.setdefault((f"{day.year:04d}-{day.month:02d}", role), []).append((x["s"], x["e"]))
    out = {}
    for (month, role), sp in sorted(spans.items()):
        out.setdefault(month, {})[role] = round(_hours(sp), 2)
    return out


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


USAGE = "kit-meetload roles [--weeks 4] [--ahead] [--json FILE | --ics FILE] [--as-json]"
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
    weeks = desk.number(desk.opt(argv, "--weeks", "4"), "--weeks", 1, 26, True)
    desk.done(argv, USAGE)
    path = kd.KIT / "memory" / "context" / "roles.md"
    try:
        rule_list, bad = rules(path.read_text(encoding="utf-8"))
    except OSError:
        raise desk.Fail(SETUP)
    if not rule_list:
        raise desk.Fail("roles.md names no role Kit can read. " + SETUP.split("\n", 1)[1].strip())
    today = kd.today()
    monday = today - dt.timedelta(days=today.weekday())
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
