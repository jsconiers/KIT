"""kit_owed: what a design promises by when, and what one team hands another (1.10), for `kit-timeline promises` and `handoffs`. Work
content. Read only.

  kit-timeline promises DOCUMENT [--written DAY] [--on "go-live=14-Mar-2027"]... [--all] [--json]
        every "by the second quarter", "before go-live" and "within thirty days" as a dated list with its owner, the ones already past
        first. A year, or an event's day, that the document doesn't give isn't made up: the promise is listed with what's missing.
  kit-timeline handoffs [PROJECT] [--away "ROLE: DAY to DAY"]... [--me "ROLE"] [--json]
        what one team promises to deliver to another, as windows, and the ones that land when the receiver is away.

  deadlines(text, base, events)   [{"said", "day": the last day it allows or None, "why": what's missing}]
  given(sentence)                 (who gives, who gets) as [(as written, key)] lists, or None when it isn't a handoff

A quarter with no year is the next one after the day the design was written: its own "Date:" line, or --written.
"""
import datetime as dt
import json
import pathlib
import re
import sys

import kit_archdocs as ad
import kit_daily as kd
import kit_day
import kit_dependsmore as more
import kit_desk as desk
import kit_disagree as kg
import kit_doctext as doc
import kit_saiddates

NTH = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "last": 4}
NUM = dict({k: v for k, v in doc.NUMWORDS.items() if " " not in k}, fifteen=15, twenty=20, thirty=30, sixty=60, ninety=90)
LEAD = r"\b(?P<lead>by|before|prior to|no later than|due(?: by| on| in)?|within|in time for|ahead of|not later than)\s+(?:the\s+)?(?:(?P<part>end|start|beginning|middle|close)\s+of\s+(?:the\s+)?)?"
MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
QUARTER = re.compile(r"(?i)" + LEAD + r"(?:Q(?P<q>[1-4])|(?P<nth>first|second|third|fourth|last|1st|2nd|3rd|4th)\s+quarter)(?:\s+of)?(?:\s*,?\s*(?P<y>20\d\d))?\b")
MONTH = re.compile(r"(?i)" + LEAD + r"(?P<m>" + MON + r")(?:,?\s+(?P<y>20\d\d))?\b(?!\s*\d)")
YEAR = re.compile(r"(?i)" + LEAD + r"(?P<y>20\d\d)\b(?!-)")
SPAN = re.compile(r"(?i)\b(?P<lead>within|no later than|not later than|in)\s+(?P<n>\d{1,3}|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")\s+(?P<work>working |business |calendar )?(?P<u>days?|weeks?|months?)\b(?:\s+(?:of|after|from|following)\s+(?:the\s+)?(?P<ev>[a-z][\w-]*(?:\s+[a-z][\w-]*){0,2}))?")
EVENT = re.compile(r"(?i)\b(?P<lead>by|before|prior to|ahead of|in time for|no later than)\s+(?:the\s+|we\s+)?(?P<ev>go[- ]?live|cut-?over|launch|(?:production |first )?release|migration|(?:the )?pilot|uat|sign-?off|handover|deployment|kick-?off|phase (?:\d|one|two|three|four))\b")
DONE = re.compile(r"(?i)\b(?:was|were|has been|have been|had been)\b")
OPEN = re.compile(r"(?i)\b(?:will|must|shall|should|to be|needs? to|plan(?:s|ned)?|due|expected|target)\b")
CLOSED = re.compile(r"(?i)^(?:done|complete[d]?|closed|delivered|finished|met)\b")
WRITTEN = re.compile(r"(?i)^(?:date|version date|issued|written|published|last updated|document date|effective date)\b\W{1,4}(.{6,30})")


def _end(y, m):
    return dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)


def _part(part, first, last, lead=""):
    """The last day a promise allows. "By" a quarter is by its end; "before" it, or "by the start of" it, is the day before."""
    if part in ("start", "beginning") or not part and lead.lower() in ("before", "prior to", "ahead of"):
        return first - dt.timedelta(days=1) if lead.lower() in ("before", "prior to", "ahead of") else first
    return first + (last - first) // 2 if part == "middle" else last


def _event(text):
    return re.sub(r"[\s-]+", " ", re.sub(r"(?i)\b(?:the|a|an|our)\b", " ", text.lower())).replace("golive", "go live").replace("cut over", "cutover").replace("sign off", "signoff").strip()


def _months(day, n):
    last = _end(day.year + (day.month - 1 + n) // 12, (day.month - 1 + n) % 12 + 1)
    return last.replace(day=min(day.day, last.day))


def deadlines(text, base, events=()):
    events, out, spans = dict(events), [], []

    def add(m, day, why=""):
        if not any(a < m.end() and m.start() < b for a, b in spans):
            spans.append((m.start(), m.end()))
            out.append({"said": " ".join(m.group(0).split()), "day": day, "why": why, "at": m.start()})

    def anchored(name, days=lambda d: d):
        got = events.get(name) or next((v for k, v in events.items() if k and re.search(r"\b" + re.escape(k) + r"\b", name)), None)
        if not got:
            return None, f"no day is given for {name}"
        if len(got) > 1:
            return None, f"{name} is given more than one day: " + ", ".join(kd.fmt(d) for d in sorted(got))
        return days(next(iter(got))), ""
    for s, e, said, _w, meant, year, _near in kit_saiddates.dates(text, base or kd.today()):
        lead = re.search(r"(?i)\b(by|before|prior to|no later than|not later than|due(?: by| on)?|ahead of|between|to|and|-|–)\s*(?:the\s+)?$", text[:s])
        if meant and (lead or "|" in text):
            fake = re.compile(re.escape(text[lead.start() if lead else s:e])).search(text, lead.start() if lead else s)
            before = lead and lead.group(1).lower() in ("before", "prior to", "ahead of")
            if not year and not base:
                add(fake, None, f"no year is written with {said}, and the design gives no date of its own (--written DAY)")
            else:
                add(fake, meant - dt.timedelta(days=1) if before else meant)
    for m in QUARTER.finditer(text):
        q = int(m.group("q") or NTH[m.group("nth").lower()])
        if not m.group("y") and not base:
            add(m, None, "no year is written, and the design gives no date of its own (--written DAY)")
            continue
        y = int(m.group("y") or base.year)
        if not m.group("y") and _end(y, q * 3) < base:
            y += 1
        add(m, _part((m.group("part") or "").lower(), dt.date(y, q * 3 - 2, 1), _end(y, q * 3), m.group("lead")))
    for m in MONTH.finditer(text):
        if m.group("m") == "may" or re.match(r"mar(?:ch)?$", m.group("m")):       # "until we may", "before march"
            continue
        n = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(m.group("m")[:3].lower()) + 1
        if not m.group("y") and not base:
            add(m, None, "no year is written, and the design gives no date of its own (--written DAY)")
            continue
        y = int(m.group("y") or base.year)
        if not m.group("y") and _end(y, n) < base:
            y += 1
        add(m, _part((m.group("part") or "").lower(), dt.date(y, n, 1), _end(y, n), m.group("lead")))
    for m in YEAR.finditer(text):
        y = int(m.group("y"))
        add(m, _part((m.group("part") or "").lower(), dt.date(y, 1, 1), dt.date(y, 12, 31), m.group("lead")))
    for m in SPAN.finditer(text):
        if m.group("lead").lower() == "in" and not m.group("ev"):
            continue
        n, u = int(m.group("n")) if m.group("n").isdigit() else NUM[m.group("n").lower()], m.group("u").lower()
        work = (m.group("work") or "").strip().lower() in ("working", "business")

        def after(d, n=n, u=u, work=work):
            if not work:
                return _months(d, n) if u.startswith("month") else d + dt.timedelta(days=n * (7 if u.startswith("week") else 1))
            while n:
                d += dt.timedelta(days=1)
                n -= d.weekday() < 5
            return d
        if not m.group("ev"):
            add(m, None, "of what isn't said")
        else:
            ev = _event(m.group("ev"))
            day, why = anchored(ev, after)
            add(m, day, why)
    for m in EVENT.finditer(text):
        by = m.group("lead").lower() in ("by", "no later than")
        day, why = anchored(_event(m.group("ev")), (lambda d: d) if by else (lambda d: d - dt.timedelta(days=1)))
        add(m, day, why)
    return sorted(out, key=lambda r: r["at"])


def written_on(blocks):
    for b in blocks[:40]:
        text = ": ".join(b.cells[:2]) if b.cells and len(b.cells) > 1 else b.text
        m = WRITTEN.match(" ".join(text.split()))
        d = kit_day.within(m.group(1)) or kit_day.whole(m.group(1).strip(" .")) if m else None
        if d:
            return d
    return None


EVENT_DAY = re.compile(r"(?i)\b(go[- ]?live|cut-?over|launch|release|migration|pilot|uat|sign-?off|approval|handover|deployment|kick-?off|contract signature|phase (?:\d|one|two|three|four))\b")


def event_days(units):
    """{event: {days}}: the full dates a sentence or a row gives as an event's own, "Go-live: 14-Mar-2027"."""
    out = {}
    for _w, s in units:
        for m in EVENT_DAY.finditer(s):
            near = re.match(r"\s*(?:date|day)?\s*(?:\||:|is|on|is on|will be|is planned for|planned for|is set for|takes place|happens|-|–|\(|,|\s)*\s*", s[m.end():], re.I)
            at = m.end() + (near.end() if near else 0)
            got = [d for key, raw, i in doc.dates(s) if len(key) == 10 and i == at for d in [dt.date.fromisoformat(key)]]
            if got and not re.search(r"(?i)\b(?:before|after|of|from|following)\s+(?:the\s+)?$", s[:m.start()]):
                out.setdefault(_event(m.group(1)), set()).add(got[0])
    return out


def _quiet():
    import kit_undo
    kit_undo.none("it only reads")


def _heads(blocks):
    """{a table row's place: its column headings}."""
    out, head = {}, None
    for b in blocks:
        if b.kind == "row":
            head = b.cells if doc.first_row(b) else head
            out[b.where] = [c.lower() for c in head or []]
    return out


def owner(where, s, heads):
    col = next((i for i, h in enumerate(heads.get(where) or []) if re.search(r"\b(?:owner|who|responsible|lead|assigned)\b", h)), None)
    if col is not None and "|" in s:
        cells = [c.strip() for c in s.split("|")]
        return cells[col] if col < len(cells) and cells[col] not in ("-", "") else ""
    got = more.roles_in(s)
    return got[0][0] if got else ""


def cmd_promises(argv):
    _quiet()
    argv = list(argv)
    as_json, every, on, wrote = desk.flag(argv, "--json"), desk.flag(argv, "--all"), desk.many(argv, "--on"), desk.opt(argv, "--written")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail('kit-timeline promises DOCUMENT [--written DAY] [--on "go-live=14-Mar-2027"]... [--all] [--json]')
    blocks = ad.read(argv[0])
    if doc.unkept(blocks):                                   # an owner's column can't be told in it (1.10.2)
        print(f"kit-timeline: {doc.unkept(blocks)}", file=sys.stderr)
    units, heads, today = list(kg.units(blocks)), _heads(blocks), kd.today()
    base = desk.day_of(wrote, past=True) if wrote else written_on(blocks)
    events = event_days(units)
    for x in on:
        name, eq, day = x.partition("=")
        if not eq or not name.strip():
            raise desk.Fail(f'--on is an event and its day, like "go-live=14-Mar-2027", not {x!r}')
        events[_event(name)] = {desk.day_of(day.strip())}
    rows, done = [], 0
    for w, s in units:
        if w in heads and "|" in s and [c.strip().lower() for c in s.split("|")] == heads[w]:
            continue
        own_events = event_days([(w, s)])
        for d in deadlines(s, base, events):
            if any(d["day"] in v for v in own_events.values()) and not OPEN.search(s) and "|" not in s:
                continue                                  # "Go-live: 14-Mar-2027" is the event, not a promise
            if DONE.search(s) and not OPEN.search(s) or "|" in s and any(CLOSED.match(c.strip()) for c in s.split("|")):
                done += 1
                continue
            rows.append(dict(d, where=w, text=s, owner=owner(w, s, heads), past=bool(d["day"] and d["day"] < today)))
    rows.sort(key=lambda r: (r["day"] is None, r["day"] or today))
    past = [r for r in rows if r["past"]]
    if as_json:
        print(json.dumps({"document": pathlib.Path(argv[0]).name, "written": base and base.isoformat(), "promises": [{"by": r["day"] and r["day"].isoformat(), "said": r["said"], "owner": r["owner"], "past": r["past"], "missing": r["why"], "where": r["where"], "text": r["text"]} for r in rows], "read_as_done": done}, indent=1, ensure_ascii=False))
        return 1 if past else 0
    if not rows:
        print(f"{pathlib.Path(argv[0]).name} promises nothing by a day, a quarter, or an event" + (f"; {done} read as done" if done else "") + ".")
        return 0
    print(f"{pathlib.Path(argv[0]).name}: {desk.plural(len(rows), 'promise')} with a time on it, {len(past)} already past" + (f"; written {kd.fmt(base)}" if base else "; it doesn't say when it was written") + ".")
    for head, got in (("Past", past), ("Ahead", [r for r in rows if r["day"] and not r["past"]]), ("No day can be put on it", [r for r in rows if not r["day"]])):
        if got:
            print(f"{head} ({len(got)}):")
        for r in got if every else got[:25]:
            print(f"  {kd.fmt(r['day']) if r['day'] else '(' + r['why'] + ')'}  {r['owner'] or 'no owner named'}  \"{r['said']}\"\n    {r['where']}: \"{kd.clip(r['text'], 150)}\"")
        if len(got) > 25 and not every:
            print(f"  and {len(got) - 25} more (--all)")
    print("By the words: a past one may have been kept, if the design was never updated." + (f" {done} more read as done and left out." if done else ""))
    return 1 if past else 0


# ------------------------------------------------------------------ handoffs between teams
GIVES = re.compile(r"(?i)\b(?:deliver(?:s|ed|y)?|hand(?:s|ed)?(?: \w+){0,6}? (?:over )?to|hands? over|provides?|supply|supplies|sends?|gives?|passes?|returns?|releases?|transfers?|ships?)\b")
TO = re.compile(r"(?i)\bto\s+(?:the\s+)?")
AWAY = re.compile(r"(?i)\b(?:away|on leave|unavailable|not available|out of (?:the )?office|closed|on holiday|off site|offsite|shut ?down|no cover)\b")


def given(s):
    m = GIVES.search(s)
    if not m:
        return None
    giver = more.roles_in(s[:m.start()])
    best = None
    for t in TO.finditer(s, m.start()):
        got = more.roles_in(s[t.end():])
        if got and s[t.end():].lower().startswith(got[0][0].lower()):
            best = [got[0]]
            break
    if best is None:                                      # "gives the network team the plan"
        after = re.match(r"\s+(?:the\s+)?", s[m.end():])
        rest = s[m.end() + (after.end() if after else 0):]
        got = more.roles_in(rest)
        best = [got[0]] if got and rest.lower().startswith(got[0][0].lower()) else None
    return (giver[-1:], best) if best and (not giver or giver[-1][1] != best[0][1]) else None


def _row_given(s, heads):
    cells = [c.strip() for c in s.split("|")]
    col = lambda rx: next((cells[i] for i, h in enumerate(heads) if re.search(rx, h) and i < len(cells) and cells[i]), "")  # noqa: E731
    a, b = col(r"^(?:from|giver|provider|supplier|delivered by|given by)\b"), col(r"^(?:to|receiver|recipient|consumer|delivered to|given to)\b")
    return ([(a, more.role_key(a))] if a else [], [(b, more.role_key(b))]) if b and cells != heads else None


def _span_of(tl, s, base):
    """(first or None, last) day of the sentence's window: a range, or the one day it's due by."""
    rs = tl.text_ranges(s)
    if rs:
        return min(rs[0][:2]), max(rs[0][:2])
    ds = [d for d, _a, _b in tl.full_dates(s)]
    if ds:
        return None if len(ds) == 1 else min(ds), max(ds)
    got = [d["day"] for d in deadlines(s, base) if d["day"]]
    return (None, max(got)) if got else (None, None)


def cmd_handoffs(argv):
    import kit_archsys
    _quiet()
    argv = list(argv)
    as_json, away, me = desk.flag(argv, "--json"), desk.many(argv, "--away"), desk.opt(argv, "--me")
    if len(argv) > 1 or any(a.startswith("--") for a in argv):
        raise desk.Fail('kit-timeline handoffs [PROJECT] [--away "ROLE: DAY to DAY"]... [--me "ROLE"] [--json]')
    tl, today = kit_archsys.tool("kit-timeline"), kd.today()
    out_of = []                                           # (role key, as said, first, last, where it says so)
    for x in away:
        who, _c, when = x.partition(":")
        got = tl.ranges(when)
        if not who.strip() or not got:
            raise desk.Fail(f'--away is who and when, like "Network team: 21-Dec-2026 to 02-Jan-2027", not {x!r}')
        out_of += [(more.role_key(who.strip()), who.strip(), a, b, "you said") for a, b, _t in got]
    rows, n, undated = [], 0, []
    for pr, f, blocks in ad.each(project=argv[0] if argv else None):
        n += 1
        heads, base = _heads(blocks), written_on(blocks)
        for w, s in kg.units(blocks):
            if AWAY.search(s):
                a, b = _span_of(tl, s, base)
                out_of += [(k, raw, a or b, b, f"{ad.rel(f)}, {w}") for raw, k in more.roles_in(s) if b]
                continue
            got = _row_given(s, heads.get(w) or []) if "|" in s else given(s)
            if not got:
                continue
            a, b = _span_of(tl, s, base)
            row = {"project": pr, "from": got[0][0][0] if got[0] else "", "to": got[1][0][0], "key": got[1][0][1], "first": a, "last": b, "where": f"{ad.rel(f)}, {w}", "text": s}
            (rows if b else undated).append(row)
    if argv and not n and not (ad.root() / "artifacts" / argv[0]).is_dir():
        raise desk.Fail(f"no project {argv[0]!r} in the library")
    days = [d for r in rows for d in (r["first"], r["last"]) if d] or [today]
    cfg = tl.setup(min(days + [today]), max(days + [today]))
    if me:
        out_of += [(more.role_key(me), me, a, b, why) for a, b, why in cfg["leave"]]
    late = 0
    for r in rows:
        r["gone"] = [x for x in out_of if more.holds(r["key"], {x[0]: x[1]})]
        a, b = r["first"] or r["last"], r["last"]
        span = [a + dt.timedelta(days=i) for i in range(min((b - a).days, 800) + 1)]
        there = [d for d in span if tl.working(d, cfg) and not any(x[2] <= d <= x[3] for x in r["gone"])]
        hit = [x for x in r["gone"] if x[2] <= b and x[3] >= a]
        r["note"] = ""
        if not there:
            r["note"] = (f"{r['to']} is away {kd.fmt(hit[0][2])} to {kd.fmt(hit[0][3])} ({hit[0][4]})" if hit else f"{b:%A} {kd.fmt(b)} is " + (cfg["holidays"].get(b) or "a weekend") if a == b else "no working day falls in that window")
        elif hit:
            r["note"] = f"{r['to']} is away for part of it ({kd.fmt(hit[0][2])} to {kd.fmt(hit[0][3])}, {hit[0][4]}): {desk.plural(len(there), 'working day')} of the window left"
        r["lands_away"], late = not there and b >= today, late + (not there and b >= today)
    rows.sort(key=lambda r: r["last"])
    if as_json:
        keep = ("project", "from", "to", "note", "lands_away", "where", "text")
        print(json.dumps({"handoffs": [dict({k: r[k] for k in keep}, first=r["first"] and r["first"].isoformat(), last=r["last"].isoformat()) for r in rows], "undated": [{"to": r["to"], "where": r["where"], "text": r["text"]} for r in undated]}, indent=1, ensure_ascii=False))
        return 1 if late else 0
    ahead = [r for r in rows if r["last"] >= today]
    if not rows and not undated:
        print(f"No handoff from one team to another in {desk.plural(n, 'document')}" + ("" if n else ": the library has none yet") + ".")
        return 0
    print(f"{desk.plural(len(ahead), 'handoff')} ahead in {desk.plural(n, 'document')}, {late} landing when nobody is there to take it.")
    for r in ahead:
        when = f"{kd.fmt(r['first'])} to {kd.fmt(r['last'])}" if r["first"] and r["first"] != r["last"] else f"by {kd.fmt(r['last'])}"
        print(f"  {when}  {r['from'] or '(who gives it is not said)'} to {r['to']}" + (f"\n    {'LANDS AWAY: ' if r['lands_away'] else ''}{r['note']}" if r["note"] else "") + f"\n    {r['where']}: \"{kd.clip(r['text'], 140)}\"")
    if undated:
        print(f"With no day ({len(undated)}):")
        for r in undated[:8]:
            print(f"  to {r['to']}, {r['where']}: \"{kd.clip(r['text'], 120)}\"")
    old = len(rows) - len(ahead)
    print((f"{desk.plural(old, 'more')} already past. " if old == 1 else f"{old} more already past. " if old else "") + "Who is away comes from --away, from lines in the documents that say so, and from your own leave with --me; Kit doesn't see other teams' calendars.")
    return 1 if late else 0
