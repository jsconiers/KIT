"""kit_weekmore: what a week was for, and where it went (1.10.0). kit_weekread reads the week.

  kit-meetload crowded [--week this|next|DAY]     what you could have said no to, and what put it there
  kit-meetload three set "A; B; C" | three [--week last|DAY]
                                                  the week you said you'd have, beside the one the calendar shows
  kit-meetload before "REQUEST" --takes 3h [--by DAY] [--role ROLE]
                                                  a new request beside the open time, the role it draws from, and what it would push out
  kit-meetload went [DAY] [--keep]                the blocks you planned beside what the calendar says now, and the one you give away most
  kit-meetload stop                               one meeting, one report, and one standing task you could drop, with what each costs to keep
  kit-timeoff before [WHO] [--from DAY]           what only a person can settle before they're away, each with where it came from

For the evening wrap: went_lines(day) gives its lines, keeps that day, and says nothing when no block was planned.
Kept: quarter/weeks.json (each week's three) and quarter/given.json (each planned block and what became of it). Standard library only.
"""
import datetime as dt
import re

import kit_calcache
import kit_daily as kd
import kit_day_more
import kit_desk as desk
import kit_roles
import kit_times
import kit_weekread as wr

DAY = dt.timedelta(days=1)
CAL = "[--json FILE | --ics FILE]"


def _load(name, blank, write=False):
    p = desk.kit() / "quarter" / name
    d = desk.load(p, "kit-meetload", blank, write)
    if write and not (p.parent / ".gitignore").exists():
        import kit_save
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        kit_save.text(p.parent / ".gitignore", "*\n")
    return p, d


# ------------------------------------------------------------------ the decisions behind a crowded week (50)
def cmd_crowded(ml, argv):
    mon = wr.monday(desk.opt(argv, "--week", "this"))
    raw = wr.between(mon, mon + 7 * DAY, argv)
    desk.done(argv, f"kit-meetload crowded [--week this|next|DAY] {CAL}")
    rows = wr.rows(raw, mon, mon + 7 * DAY)
    chose = []
    for r in rows:
        opt = wr.optional(r)
        if opt or wr.mine(r):
            chose.append((r["s"].date(), f"{wr.DAY3[r['s'].weekday()]} {r['s']:%H:%M} {r['title']} ({wr.hm((r['e'] - r['s']).total_seconds() / 60)}): " + (f"optional, {opt}" if opt else "you set it"), r["title"]))
    todos = [t for t in ml.due_todos(mon + 6 * DAY) if t["due"] >= mon]
    dates = [t for t in todos if not t["firm"]]
    chose += [(t["due"], f"{wr.DAY3[t['due'].weekday()]} {t['title']} ({wr.hm(t['minutes'])}{'' if t['said'] else ', a guess'}): a date that isn't marked firm", t["title"]) for t in dates]
    print(f"The week of {kd.fmt(mon)}: {wr.hm(60 * wr.hours(rows))} on the calendar, and {desk.plural(len(todos), 'to-do')} due.")
    if not chose:
        print("Nothing on it reads as optional or as a date you set yourself.")
    for d, line, title in sorted(chose, key=lambda x: x[0]):
        print("- " + line)
        for w in wr.why(title, d)[:2] or ["no record of why"]:
            print(f"    {w}")
    print("Optional is known only when the title or an .ics invitation says it. Matched by words, so check one before you undo it.")
    if wr.short():
        print(wr.short())
    return 0


# ------------------------------------------------------------------ the week you said you'd have (55)
def cmd_three(ml, argv):
    usage = f'kit-meetload three set "A; B; C" [--week this|DAY] | three [--week this|last|DAY] {CAL}'
    setting = argv[:1] == ["set"]
    mon = wr.monday(desk.opt(argv, "--week", "this"))
    if setting:
        given = [" ".join(p.split())[:120] for p in re.split(r"[;\n]", " ".join(argv[1:])) if p.strip()]
        if not 1 <= len(given) <= 3:
            raise desk.Fail(usage + ": one to three, with semicolons between them")
        p, d = _load("weeks.json", {"weeks": {}}, True)
        old = d["weeks"].get(mon.isoformat())
        d["weeks"][mon.isoformat()] = {"three": given, "said": kd.today().isoformat()}
        desk.save(p, d, "kit-meetload")
        print(f"The week of {kd.fmt(mon)}: " + "; ".join(given) + "." + (f" In place of: {'; '.join(old['three'])}." if old and old["three"] != given else ""))
        return 0
    raw = wr.between(mon, mon + 7 * DAY, argv)
    desk.done(argv, usage)
    _p, d = _load("weeks.json", {"weeks": {}})
    said = d["weeks"].get(mon.isoformat())
    if not said:
        print(f"No three were set for the week of {kd.fmt(mon)}. On a Monday: kit-meetload three set \"A; B; C\"")
        return 0
    print("\n".join(three_lines(raw, mon, said, wr.role_rules())))
    return 0


def three_lines(raw, mon, said, rules):
    rows, now = [r for r in wr.rows(raw, mon, mon + 7 * DAY)], kd.now()
    done, ahead = [r for r in rows if r["e"] <= now], [r for r in rows if r["e"] > now]
    took = [t for t in kit_times.load() if mon.isoformat() <= t.get("day", "") <= (mon + 6 * DAY).isoformat()]
    used, out = [], [f"The week of {kd.fmt(mon)}, as you said it on {kd.fmt(dt.date.fromisoformat(said['said']))}, and as the calendar has it:"]
    for n, want in enumerate(said["three"], 1):
        got = [r for r in done if wr.alike(want, r["title"])]
        todo = [t for t in took if wr.alike(want, t["what"])]
        used += got
        h = 60 * wr.hours(got)
        later = 60 * wr.hours([r for r in ahead if wr.alike(want, r["title"])])
        role = kit_roles.place({"title": want}, rules)
        more = ([f"{wr.hm(sum(t['took'] for t in todo))} logged on its to-dos"] if todo else []) + ([f"{wr.hm(later)} still to come"] if later else [])
        out.append(f"{n}. {want}: " + (wr.hm(h) if h else "nothing on the calendar") + ("" if not more else "; " + "; ".join(more)) + (f". Role: {role}" if role else ""))
    left = {}
    for r in done:
        if r not in used:
            left.setdefault(r["title"].lower(), []).append(r)
    most = sorted(left.values(), key=lambda rs: -wr.hours(rs))[:3]
    if most:
        out.append("What took the most of the rest: " + "; ".join(f"{rs[0]['title']} ({wr.hm(60 * wr.hours(rs))}" + (f", {kit_roles.place(rs[0]['ev'], rules)}" if kit_roles.place(rs[0]["ev"], rules) else "") + ")" for rs in most) + ".")
    out.append("Found by the words of each title, so an hour spent on one under another name isn't in it. The calendar shows what was set, not what you did.")
    return out + ([wr.short()] if wr.short() else [])


# ------------------------------------------------------------------ before you say yes (56)
def cmd_before(ml, argv):
    usage = f'kit-meetload before "REQUEST" --takes 3h [--by DAY] [--role ROLE] {CAL}'
    takes, by, role = kit_times.minutes_of(desk.opt(argv, "--takes", "")), desk.opt(argv, "--by"), desk.opt(argv, "--role", "")
    t = kd.today()
    last = desk.day_of(by) if by else t + (6 - t.weekday()) * DAY
    if takes is None or last < t or (last - t).days > 92:
        raise desk.Fail(usage + ": --takes is like 3h or 45m, and --by a day in the next three months")
    raw = wr.between(t - t.weekday() * DAY, last + DAY, argv)
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail(usage)
    what, rules = argv[0], wr.role_rules()
    names = {r["role"].lower(): r["role"] for r in rules}
    if role and role.lower() not in names:
        raise desk.Fail(f"no role {role!r} in memory/context/roles.md" + (f" (it has {', '.join(names.values())})" if names else ""))
    days = wr.open_days(raw, t, last + DAY, kd.now())
    free, todos = sum(m for _d, m, _t in days), [x for _d, _m, ts in days for x in ts]
    asked = sum(x["minutes"] for x in todos)
    room = free - asked
    print(f"{what}: {wr.hm(takes)}, by {wr.day(last)}.")
    print(f"Open until then: {wr.hm(free)} you can use, less {wr.hm(asked)} for {desk.plural(len(todos), 'to-do')} due, leaves {wr.hm(room) if room > 0 else 'nothing'}" + (f" ({wr.hm(-room)} short already)" if room < 0 else "") + ".")
    if takes <= room:
        print("It fits, and pushes nothing out.")
    else:
        need, out = takes - max(room, 0), []
        for x in sorted((x for x in todos if not x["firm"]), key=lambda x: (-x["due"].toordinal(), x["minutes"])):
            if sum(y["minutes"] for y in out) >= need:
                break
            out.append(x)
        print(f"It doesn't fit: {wr.hm(need)} has to come from somewhere. It would push out:" if out else f"It doesn't fit, by {wr.hm(need)}, and no to-do due by then could move.")
        for x in out:
            print(f"  {x['title']} ({wr.hm(x['minutes'])}{'' if x['said'] else ', a guess'}, due {kd.fmt(x['due'])})")
        got = sum(y["minutes"] for y in out)
        if out and got < need:
            print(f"  and that's still {wr.hm(need - got)} short: a later day, or a smaller piece of it.")
    role = names.get(role.lower()) or kit_roles.place({"title": what}, rules)
    if role:
        mon = t - t.weekday() * DAY
        r = kit_roles.count(raw, rules, mon, min(mon + 7 * DAY, last + DAY) if last < mon + 6 * DAY else mon + 7 * DAY)["roles"][role]
        if r["target"] is None:
            print(f"It would draw from {role}, which has {wr.hm(60 * r['hours'])} on this week's calendar and no hours set for it.")
        else:
            after = r["hours"] + takes / 60.0
            print(f"It would draw from {role}: {wr.hm(60 * r['hours'])} on this week's calendar of the {r['target']:g}h you set, {wr.hm(60 * after)} with this" + (f", {wr.hm(60 * (after - r['target']))} over." if after > r["target"] + 1 / 60 else "."))
    elif rules:
        print("Which role it draws from can't be told from its words: --role ROLE.")
    else:
        print("No roles are set (memory/context/roles.md), so it isn't weighed against one.")
    if wr.short():
        print(wr.short())
    return 0 if takes <= room else 1


# ------------------------------------------------------------------ where the day went (58)
def _became(b, now):
    """What became of block B [row] in NOW [rows]: (kind, words)."""
    same = [r for r in now if b["id"] and r["id"] == b["id"]] or [r for r in now if r["title"].lower() == b["title"].lower() and r["s"].date() == b["s"].date()]
    if not same:
        over = [r for r in now if r["s"] < b["e"] and r["e"] > b["s"] and not wr.mine(r)]
        return "given", "gone" + (f"; {over[0]['title']} is there now" if over else "")
    r = min(same, key=lambda x: abs(x["s"] - b["s"]))
    over = [x for x in now if x is not r and not wr.mine(x) and x["s"] < r["e"] and x["e"] > r["s"]]
    if over:
        return "given", f"{over[0]['title']} was put on top of it"
    if (r["s"], r["e"]) == (b["s"], b["e"]):
        return "kept", "kept"
    if r["e"] - r["s"] < b["e"] - b["s"]:
        return "cut", f"cut to {wr.hm((r['e'] - r['s']).total_seconds() / 60)}"
    return "moved", f"moved to {r['s']:%H:%M}"


def went(day, raw):
    """([(title, start, end, kind, words)], when the plan was saved) for the blocks of your own on DAY's morning calendar, or (None, "")."""
    doc = next((d for d in (x[1] for x in kit_calcache.copies(desk.kit()) if x[0] == day)), None)
    if doc is None:
        return None, ""
    was, now = wr.rows(doc.get("events") or [], day, day + DAY), wr.rows(raw, day, day + DAY)
    out = []
    for b in was:
        if not b["people"]:
            clash = [r for r in was if r is not b and not wr.mine(r) and r["s"] < b["e"] and r["e"] > b["s"]]
            kind, words = _became(b, [r for r in now if not any(r["title"] == c["title"] and r["s"] == c["s"] for c in clash)])       # it was planned that way
            out.append((b["title"], b["s"], b["e"], kind, words))
    return out, str(doc.get("saved") or "")[11:16]


def _keep(day, got):
    p, d = _load("given.json", {"days": {}}, True)
    d["days"][day.isoformat()] = [{"title": t[:120], "kind": k, "minutes": int((e - s).total_seconds() // 60)} for t, s, e, k, _w in got]
    for old in sorted(d["days"])[:-120]:
        del d["days"][old]
    desk.save(p, d, "kit-meetload")
    return d


def _most(d, day):
    """The block given away most often in DAY's month, twice at least, in words, or ""."""
    n = {}
    for k, rows in d["days"].items():
        if k[:7] == day.isoformat()[:7] and k <= day.isoformat():
            for r in rows:
                x = n.setdefault(r["title"].lower(), [r["title"], 0, 0])
                x[1] += r["kind"] == "given"
                x[2] += 1
    top = max(n.values(), key=lambda x: (x[1], x[0]), default=None)
    return f"Given away most this month: {top[0]}, {top[1]} of {desk.plural(top[2], 'time')} planned." if top and top[1] >= 2 else ""


def went_lines(day, raw=None, keep=True):
    """The wrap's lines: the planned blocks and what became of each. [] when there was no plan to look at or no block in it."""
    if raw is None:
        raw = wr.between(day, day + DAY, [])
    got, _saved = went(day, raw)
    if not got:
        return []
    d = _keep(day, got) if keep else _load("given.json", {"days": {}})[1]
    out = [f"{s:%H:%M}-{e:%H:%M} {t}: {w}" for t, s, e, _k, w in got]
    return out + ([_most(d, day)] if _most(d, day) else [])


def cmd_went(ml, argv):
    keep = desk.flag(argv, "--keep")
    js, ics = desk.opt(argv, "--json"), desk.opt(argv, "--ics")
    day = desk.day_of(argv.pop(0), past=True) if argv else kd.today()
    desk.done(argv, f"kit-meetload went [DAY] [--keep] {CAL}")
    raw = wr.between(day, day + DAY, ["--json", js] if js else ["--ics", ics] if ics else [])
    got, saved = went(day, raw)
    if got is None:
        print(f"No copy of the calendar was saved on the morning of {kd.fmt(day)}, so there's no plan to set the day beside. (The morning run keeps one for 14 days.)")
        return 0
    if not got:
        print(f"No block of your own was on the calendar for {kd.fmt(day)}.")
        return 0
    print(f"{wr.day(day)}, the blocks you'd planned as of {saved or 'the morning'}, and what the calendar says now:")
    print("\n".join("- " + ln for ln in went_lines(day, raw, keep)))
    print("That's the calendar's word: a block still there may not have been used.")
    return 0


# ------------------------------------------------------------------ three things to stop (59)
SAFE = re.compile(r"(?i)\b(?:smoke|co alarms?|carbon|fire|alarms?|gas|brakes?|tires?|medic\w*|prescriptions?|doctor|dentist|insurance|tax\w*|backups?|rent|mortgage|safety|dryer|water heater|gfci|licen[cs]e|registration|inspection)\b")


def _meeting(raw, start, end):
    """(what, why, what it costs a quarter) for the recurring meeting your own answers say isn't earning its time, or the roles' count."""
    rated, by = desk.load(desk.kit() / "meeting-worth.json", "kit-meetload", {"answers": []})["answers"], {}
    for a in rated:
        if start.isoformat() <= a["day"] <= end.isoformat():
            by.setdefault(a["key"], []).append(a)
    bad = []
    for ans in by.values():
        score = sum({"yes": 1, "some": .5, "no": 0}[a["answer"]] for a in ans) / len(ans)
        rs = [r for r in wr.rows(raw, start, end) if r["title"].lower() == ans[-1]["title"].lower()]
        if len(ans) >= 3 and score < .5:
            bad.append((60 * wr.hours(rs) or sum(a["minutes"] or 0 for a in ans), ans[-1]["title"], f"{sum(a['answer'] == 'no' for a in ans)} of your {len(ans)} answers called it not worth the time"))
    if bad:
        m, title, reason = max(bad)
        return title, reason, wr.hm(m) + " in the last quarter"
    rules = wr.role_rules()
    move = kit_roles.could_move(kit_roles.count(raw, rules, start, end)) if rules else None
    if move and move["times"] >= 6:
        return move["title"], f"the biggest thing in {move['from']}, which runs {move['over']:g}h a week over what you set. You haven't rated it", f"{wr.hm(60 * move['a_week'])} a week"
    return None


def _report(start, end):
    import kit_sectioncost
    import kit_unread
    quiet, _live = kit_unread.quiet(desk.kit(), (end - start).days, end)
    if not quiet:
        return None
    r = quiet[0]
    name = kit_sectioncost.key(r["about"]).lower()
    n = [w for (day, _m), rs in kit_sectioncost.rows(desk.kit()).items() if day >= start.isoformat() for x in rs for s, w in x.get("wrote", {}).items() if s.lower() in (name, r["name"].lower())]
    return f"the brief's {r['about']}", f"it spoke on {desk.plural(r['said'], 'day')} and nothing shows you used it", (f"about {desk.plural(max(1, round(sum(n) / 200)), 'minute')} of reading a quarter" if n else f"its lines on {desk.plural(r['said'], 'morning')}") + f". To rest it: {r['how']}"


def _task(start, end):
    """The standing task that went undone longest with nobody asking, else the one that took the most of your time."""
    import kit_mdtable
    late = []
    for tb in kit_mdtable.tables(kd.read(desk.kit() / "upkeep.md")):
        for r in tb.dicts():
            m = re.fullmatch(r"(?:(\d+) (day|week|month|year)s?|(weekly|monthly|quarterly|yearly))", r.get("every", "").strip().lower())
            last = kd.parse_date(r.get("last done", ""))
            if m and last and not SAFE.search(r.get("task", "")):
                each = {"weekly": 7, "monthly": 30, "quarterly": 91, "yearly": 365}[m.group(3)] if m.group(3) else int(m.group(1)) * {"day": 1, "week": 7, "month": 30, "year": 365}[m.group(2)]
                times = (end - last).days // each                  # every due date since, today's too (1.10.2): it said one fewer
                if times >= 3:
                    late.append((times, r["task"], last))
    if late:
        n, task, last = max(late)
        return task, f"it has come due {desk.plural(n, 'time')} since you last did it ({kd.fmt(last)})", "a line on the list each time. If it matters, do it or give it a longer interval"
    rows, groups = [r for r in kit_times.load() if start.isoformat() <= r.get("day", "") <= end.isoformat() and not SAFE.search(r["what"])], []
    for r in rows:
        g = next((g for g in groups if kit_times.like(r["what"], g[:1])), None)
        (g.append(r) if g else groups.append([r]))
    often = [g for g in groups if len(g) >= 3]
    if not often:
        return None
    g = max(often, key=lambda g: sum(r["took"] for r in g))
    return g[-1]["what"], f"you did it {len(g)} times. Nothing here says it's wasted: ask who would miss it", wr.hm(sum(r["took"] for r in g)) + " in the last quarter"


def cmd_stop(ml, argv):
    end = kd.today()
    start = end - 91 * DAY
    raw = wr.between(start, end + DAY, argv)
    desk.done(argv, f"kit-meetload stop {CAL}")
    print(f"Three things you could stop, by {kd.fmt(start)} to {kd.fmt(end)}:")
    none = {"meeting": "none stands out. After a recurring one: kit-meetload worth ask", "report": "no part of the brief went unused long enough to say", "task": "none that repeats shows up in your lists or your logged times (todo done N --took 40m)"}
    for kind, got in (("meeting", _meeting(raw, start, end)), ("report", _report(start, end)), ("task", _task(start, end))):
        print(f"- A {kind}: " + (f"{got[0]}. Why: {got[1]}. It costs {got[2]}." if got else none[kind] + "."))
    print("Yours to decide. Nothing was cancelled or taken off a list.")
    if wr.short():
        print(wr.short())
    return 0


# ------------------------------------------------------------------ decisions before someone goes on leave (68)
def _away(raw, who, first):
    """[(name, first day, last day, title)]: leave on the calendar that names someone, from FIRST on. WHO narrows it to one person."""
    import kit_leave
    rx, out = kit_leave.leave_rx(), []
    for ev in raw:
        title, span = str(ev.get("title") or ""), kit_leave.ev_span(ev)
        if not span or span[1] < first or not kit_leave.is_leave(dict(ev, my_response=""), rx):
            continue
        m = re.match(r"^\s*([A-Z][\w'-]+(?: [A-Z][\w'-]+){0,2}?)(?:'s|:|\s+-|\s+(?:is|on|out|away|off|ooo|pto|OOO|PTO|vacation|leave|holiday)\b)", title)
        name = m.group(1) if m else ""
        if name and rx.search(name):
            name = ""
        if name and (not who or who.lower() == name.lower() or who.lower().split()[0] == name.lower().split()[0]):
            out.append((name, span[0], span[1], title))
    return sorted(set(out), key=lambda x: x[1])


def _named(name, text):
    """Whether TEXT, a name on a list, is NAME: the same, or one of them only a first name that fits."""
    a, b = name.lower().split(), re.sub(r"[^\w' -]", " ", text.lower()).split()
    return bool(a and b) and (a == b or (len(a) == 1 or len(b) == 1) and a[0] == b[0])


def needs(name):
    """[(what, where it's from)] still open that NAME settles or owes you."""
    out = []
    d = desk.load(desk.kit() / "threads" / "threads.json", "kit-threads", {"requests": []})
    for r in d["requests"]:
        if not r.get("closed") and _named(name, r.get("decides") or ""):
            heard = "; ".join(f"{x['title']}, {x['on']}" for x in r.get("links", [])[:2])
            out.append((r["what"], f"kit-threads {r['id']}, asked {r.get('on', 'on no recorded day')}" + (f": {heard}" if heard else "")))
    for who, rows in kit_day_more.waiting_on(kd.queue_lines(), kd.today()).values():
        if _named(name, who):
            out += [(title, "your to-do list, " + (f"waiting since {kd.fmt(since)}" if since else "no day given")) for _n, since, title, _sec in rows]
    return out


def cmd_leave(argv):
    first = desk.opt(argv, "--from")
    first = desk.day_of(first) if first else None
    t = kd.today()
    raw = wr.between(t, t + 60 * DAY, argv)
    who = " ".join(argv)
    if any(a.startswith("--") for a in argv) or first and not who:
        raise desk.Fail(f"kit-timeoff before [WHO] [--from DAY] {CAL}")
    away = [(who, first, None, "")] if first else _away(raw, who, t)
    if not away:
        print(f"The calendar has no leave for {who} in the next 60 days. If you know the day: kit-timeoff before \"{who}\" --from DAY" if who else "The calendar has no leave with someone's name on it in the next 60 days.")
        return 0
    shown = 0
    if not who:                                                    # "Company holiday" starts with a capital too: only somebody Kit's lists know
        away = [x for x in away if needs(x[0])]
        if not away:
            print("There's leave on the calendar in the next 60 days, and nothing open on Kit's lists waits on anybody it names.")
            return 0
    for name, a, b, title in away:
        rows = needs(name)
        shown += len(rows)
        if a <= t:
            print(f"{name} is away already ({title or kd.fmt(a)}" + (f", back after {kd.fmt(b)}" if b else "") + ").")
        else:
            print(f"{name}, away from {wr.day(a)}" + (f" to {kd.fmt(b)}" if b and b != a else "") + f", {desk.plural((a - t).days, 'day')} from now" + (f" (\"{title}\")" if title else "") + ":")
        for what, src in rows:
            print(f"- {what}\n    From {src}")
        if not rows:
            print("- nothing open on Kit's lists waits on them")
    print("From kit-threads (who decides) and what you've marked as waiting on someone. A question that's only in your mail isn't here." if shown else "Kit knows only what kit-threads and your to-do list say someone decides.")
    if wr.short():
        print(wr.short())
    return 0
