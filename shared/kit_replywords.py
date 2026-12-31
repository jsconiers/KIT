"""kit_replywords: what a reply says about time and versions, and the time there is to do it (1.10). Read only.

  kit-cooloff clock DRAFT --to ZONE [--mine ZONE]
        whose five o'clock? Each time of day in a draft that doesn't say whose clock it's on, with both readings. ZONE is a name
        (America/Chicago, Eastern, London) or an offset (UTC-6)
  kit-cooloff version DRAFT [--attach FILE]...
        the version you promised: what the draft says it sends, against the files going with it
  kit-meetload window --by "DAY HH:MM" --theirs FILE [--their-zone ZONE] [--their-hours 09:00-17:00] [--json FILE | --ics FILE]
        the first real reply window: the working hours someone has open before a deadline, and the hours you both do. FILE is their
        calendar as JSON or .ics; no title in it is printed. The deadline is on your clock
  kit-meetload sittings "TASK" --need 4 --each 45m --by DAY [--a-day N] [--profile work|personal] [--json FILE | --ics FILE]
        enough sittings, not just hours: whether that many separate openings are left, each long enough

  times(text)            [{"said", "readings": [minutes after midnight], "zone": "" | "mine" | "theirs" | a zone, "start", "end"}]
  promised(text)         [(version, the sentence)] a message says it sends
"""
import datetime as dt
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc
import kit_saiddates
import kit_zones

HOURS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
AFTER = {"est": "eastern", "edt": "eastern", "et": "eastern", "eastern": "eastern", "cst": "central", "cdt": "central", "ct": "central", "central": "central", "mst": "mountain", "mdt": "mountain", "mountain": "mountain",
         "pst": "pacific", "pdt": "pacific", "pt": "pacific", "pacific": "pacific", "gmt": "UTC", "utc": "UTC", "bst": "london", "london": "london"}
WHOSE = r"(?:\s*\(?(?P<whose>(?:your|my|our)\s+(?:local\s+)?time|(?:" + "|".join(sorted(AFTER, key=len, reverse=True)) + r")(?:\s+time)?|(?:utc|gmt)\s*[+-]\s*\d{1,2})\)?(?![a-z]))?"
CLOCK = re.compile(r"(?i)\b(?P<lead>by|before|at|until|till|no later than|around|from|after)\s+(?:(?P<h>\d{1,2})(?::(?P<m>\d{2}))?|(?P<w>" + "|".join(HOURS) + r")|(?P<n>noon|midday|midnight)|(?P<e>(?:the )?(?:end of (?:the |my |your )?(?:business )?day|close of business|eod|cob)))"
                   r"(?:\s*(?P<ap>[ap]\.?m\b\.?))?(?P<oc>\s*o['’]?clock)?" + WHOSE)
GO_ON = re.compile(r"(?i)^\s*(?:$|[.,;:!?)\n]|-\s|(?:on|today|tomorrow|tonight|this|next|and|or|so|if|if you|please|at the latest|sharp|in the|for|to|when|but|mon|tue|wed|thu|fri|sat|sun)\b)")
WEEKDAY = re.compile(r"(?i)\b(mon|tues|wednes|thurs|fri|satur|sun)day\b")


def times(text):
    out = []
    for m in CLOCK.finditer(text):
        whose, ap = (m.group("whose") or "").lower(), (m.group("ap") or "").lower()[:1]
        if m.group("e"):
            read = [17 * 60]
        elif m.group("n"):
            read = [0 if m.group("n").lower() == "midnight" else 720]
        else:
            h, mm = int(m.group("h")) if m.group("h") else HOURS[m.group("w").lower()], int(m.group("m") or 0)
            if h > 23 or mm > 59 or ap and not 1 <= h <= 12:
                continue
            if not (ap or m.group("m") or m.group("oc") or whose) and (h > 12 or not h or not GO_ON.match(text[m.end():])):
                continue                                  # "by five people", "at 40 sites"
            if ap:
                read = [(h % 12 + (12 if ap == "p" else 0)) * 60 + mm]
            elif h > 12 or not h or m.group("h") and len(m.group("h")) == 2 and m.group("h")[0] == "0":
                read = [h * 60 + mm]
            else:
                read = [h * 60 + mm] if h in (9, 10, 11, 12) else [(h + 12) * 60 + mm] if h <= 6 else [h * 60 + mm, (h + 12) * 60 + mm]
        if m.group("e") and re.search(r"(?i)\b(my|your)\b", m.group("e")) and not whose:
            whose = "my time" if re.search(r"(?i)\bmy\b", m.group("e")) else "your time"
        zone = "mine" if whose.startswith("my") else "theirs" if whose.startswith("your") else "" if not whose or whose.startswith("our") else whose if re.search(r"[+-]", whose) else AFTER[whose.split()[0]]
        out.append({"said": " ".join(m.group(0).split()), "readings": read, "zone": zone, "guess": not (ap or m.group("n") or m.group("e")) and read != [int(m.group("h") or 0) * 60 + int(m.group("m") or 0)], "eod": bool(m.group("e")), "start": m.start(), "end": m.end()})
    return out


def _file(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    return p


def _draft(path):
    import kit_threadcheck
    return kit_threadcheck.own_words(_file(path).read_text(encoding="utf-8", errors="replace"))


def _zone(name):
    try:
        return kit_zones.zone(name)
    except ValueError as e:
        raise desk.Fail(str(e)) from None


def _day(text, at, today):
    """The day a time in TEXT is on: the date or weekday in its own sentence, else today; and whether one was said."""
    a = max([text.rfind(c, 0, at) for c in ".!?\n"] + [-1]) + 1
    b = min([i for i in (text.find(c, at) for c in "!?\n") if i >= 0] + [len(text)])
    s = text[a:b]
    got = [(abs(a + x - at), meant) for x, _e, _s, _w, meant, _y, _n in kit_saiddates.dates(s, today) if meant]
    for m in WEEKDAY.finditer(s):
        n = ("mon", "tues", "wednes", "thurs", "fri", "satur", "sun").index(m.group(1).lower())
        got.append((abs(a + m.start() - at), today + dt.timedelta(days=(n - today.weekday()) % 7)))
    got += [(abs(a + m.start() - at), today + dt.timedelta(days=1)) for m in re.finditer(r"(?i)\btomorrow\b", s)]
    return (min(got)[1], True) if got else (today, False)


def _at(t, day):
    """A clock time, with the day when it isn't DAY."""
    return f"{t.hour % 12 or 12}:{t:%M} {'am' if t.hour < 12 else 'pm'}" + (f" on {t:%A}" if t.date() != day else "")


def cmd_clock(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    to, mine = desk.opt(argv, "--to"), desk.opt(argv, "--mine")
    if len(argv) != 1 or argv[0].startswith("--") or not to:
        raise desk.Fail("kit-cooloff clock DRAFT --to ZONE [--mine ZONE]")
    theirs, own, text, today = _zone(to), _zone(mine) if mine else None, _draft(argv[0]), kd.today()
    got, open_ = times(text), 0
    if not got:
        print("The draft gives no time of day.")
        return 0
    here, there = "in " + kit_zones.label(mine) if mine else "on your clock", kit_zones.label(to)
    for t in got:
        day, said = _day(text, t["start"], today)
        print(f"\"{t['said']}\"" + (f", {day:%A} {kd.fmt(day)}" if said else ", no day said, so worked out for today"))
        for n in t["readings"]:
            tag = "  " + ("or " if n != t["readings"][0] else "")
            face = _at(dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=n), day)
            as_mine, as_theirs = kit_zones.instant(day, n, own), kit_zones.instant(day, n, theirs)
            if t["zone"] in ("", "mine"):
                print(f"{tag}{face} {here} is {_at(kit_zones.there(as_mine, theirs), day)} in {there}")
            if t["zone"] in ("", "theirs"):
                print(f"{tag}{face} in {there} is {_at(kit_zones.there(as_theirs, own), day)} {here}")
            if t["zone"] not in ("", "mine", "theirs"):
                when = kit_zones.instant(day, n, _zone(t["zone"]))
                print(f"{tag}{face} {kit_zones.label(t['zone'])} is {_at(kit_zones.there(when, theirs), day)} in {there} and {_at(kit_zones.there(when, own), day)} {here}")
        if not t["zone"] and kit_zones.instant(day, t["readings"][0], own) != kit_zones.instant(day, t["readings"][0], theirs):
            open_ += 1
        if t["eod"]:
            print("  The end of the day is taken as 5:00 pm.")
        elif len(t["readings"]) > 1:
            print("  Morning or evening isn't said either.")
        elif t["guess"]:
            print("  Taken as the afternoon; it doesn't say.")
    if open_:
        print(f"{desk.plural(open_, 'time')} in it {'does' if open_ == 1 else 'do'}n't say whose clock. Name the zone, or give both.")
    else:
        print("Every time in it says whose clock, or is the same on both.")
    return 1 if open_ else 0


# ------------------------------------------------------------------ the version you promised
SENDS = re.compile(r"(?i)\b(?:attach(?:ed|ing|ment)?|enclos(?:ed|ing)|here(?:'s|’s| is| are)|sending|sent with this|please find|find)\b")
NOT_SENT = re.compile(r"(?i)\b(?:not attached|isn't attached|isn’t attached|will (?:send|attach|follow)|(?:i'll|i’ll|we'll|we’ll) (?:send|attach)|to follow)\b")
WORDS = dict({k: v for k, v in doc.NUMWORDS.items() if " " not in k})
VERS = re.compile(r"(?i)(?<![a-z])(?:v(?:ersion|er)?\.?\s*(\d+(?:[._]\d+)*)|version\s+(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r"))(?![\d])\b")


def _norm(v):
    v = re.sub(r"_", ".", v)
    parts = [str(int(x)) for x in v.split(".")]
    while len(parts) > 1 and parts[-1] == "0":
        parts.pop()
    return ".".join(parts)


def _versions(s):
    return [(m.start(), _norm(m.group(1)) if m.group(1) else str(WORDS[m.group(2).lower()])) for m in VERS.finditer(s)]


def promised(text):
    out = []
    for s in re.split(r"(?<=[.!?;])\s+|\n+", text):
        send = SENDS.search(s)
        if not send or NOT_SENT.search(s):
            continue
        bare = re.sub(r"\S+\.(?:docx?|pdf|pptx?|xlsx?|md|txt)\b", lambda m: " " * len(m.group(0)), s)   # a file's own name isn't the promise
        got = _versions(bare)
        if got:
            out.append((min(got, key=lambda v: abs(v[0] - send.start()))[1], " ".join(s.split())))
    return out


def file_version(path):
    """(version, where it says so) of a file: its name, else its first lines."""
    p = pathlib.Path(path)
    got = _versions(re.sub(r"[_-]+", " ", re.sub(r"(\d)_(\d)", r"\1.\2", p.stem)))
    if got:
        return got[-1][1], "its name"
    try:
        for b in ad.read(p)[:20] if p.suffix.lower() in ad.READS else []:
            got = _versions(" ".join(b.cells) if b.cells else b.text)
            if got:
                return got[0][1], "its first page"
    except desk.Fail:
        pass
    return "", ""


def cmd_version(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    files = desk.many(argv, "--attach")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail("kit-cooloff version DRAFT [--attach FILE]...")
    text = _draft(argv[0])
    said = promised(text)
    going = [(pathlib.Path(f).name, *file_version(_file(f))) for f in files]
    named = [n for n in dict.fromkeys(re.findall(r"[\w.()-]+\.(?:docx?|pdf|pptx?|xlsx?|md|txt)\b", text)) if n not in {g[0] for g in going}]
    if not files:                                         # the names it gives are all there is to go by
        going = [(n, *file_version(pathlib.Path(n).name)) for n in named]
    if not said:
        print("The draft doesn't say which version it sends." + (f" Going with it: {', '.join(n + (' (version ' + v + ')' if v else '') for n, v, _w in going)}." if going else ""))
        return 0
    bad = 0
    for v, s in dict(said).items():
        hit = [n for n, x, _w in going if x == v]
        others = [(n, x, w) for n, x, w in going if x and x != v]
        blank = [n for n, x, _w in going if not x]
        print(f"It says version {v}: \"{kd.clip(s, 150)}\"")
        if hit:
            print(f"  {', '.join(hit)} is version {v}.")
        elif others:
            bad += 1
            print("  But " + "; ".join(f"{n} is version {x}, by {w}" for n, x, w in others) + ".")
        if blank and not hit:
            print(f"  {', '.join(blank)} {'gives' if len(blank) == 1 else 'give'} no version in the name or on the first page: open {'it' if len(blank) == 1 else 'them'} and look.")
        if not going:
            print("  No file was given to compare: --attach FILE for each one going with it.")
    if bad and not files:
        print("By the file names in the draft; --attach FILE reads the files themselves.")
    return 1 if bad else 0


# ------------------------------------------------------------------ the time there is
def _hm(m):
    import kit_meetfit
    return kit_meetfit.hm(m)


def _busy(raw, first, last, profile):
    """(what's taken, the whole days of leave, how many other all-day events there are) on this computer's clock."""
    import kit_calread
    import kit_leave
    a, b = dt.datetime.combine(first, dt.time()), dt.datetime.combine(last + dt.timedelta(days=1), dt.time())
    rx = kit_leave.leave_rx()
    days = {s + dt.timedelta(days=i) for e in raw if e.get("all_day") and kit_leave.is_leave(e, rx) for s, t in [kit_leave.ev_span(e)] for i in range(min((t - s).days, 400) + 1)}
    return [(r["s"], r["e"]) for rows in kit_calread.normalize(raw, a, b, profile) for r in rows], days, sum(1 for e in raw if e.get("all_day") and not kit_leave.is_leave(e, rx))


def _span(text):
    from kit_clocks import clock
    m = re.fullmatch(r"\s*(\S+?)\s*(?:-|–|to)\s*(\S+)\s*", text or "")
    a, b = (clock(m.group(1), "--their-hours"), clock(m.group(2), "--their-hours")) if m else (0, 0)
    if a >= b:
        raise desk.Fail(f"--their-hours is like 09:00-17:00, not {text!r}")
    return a, b


def _total(spans):
    return int(sum((e - s).total_seconds() for s, e in spans) // 60)


def cmd_window(argv):
    import kit_calread
    import kit_clocks
    import kit_meetbase as mb
    import kit_slots
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    by, theirs, zone, hours, js, ics = (desk.opt(argv, k) for k in ("--by", "--theirs", "--their-zone", "--their-hours", "--json", "--ics"))
    if argv or not by or not theirs or js and ics:
        raise desk.Fail('kit-meetload window --by "DAY HH:MM" --theirs FILE [--their-zone ZONE] [--their-hours 09:00-17:00] [--json FILE | --ics FILE]')
    end, now = kit_clocks.moment(by), kd.now().replace(tzinfo=None, second=0, microsecond=0)
    if end <= now:
        raise desk.Fail(f"{kd.fmt(end.date())} {end:%H:%M} has passed")
    if (end - now).days > 92:
        raise desk.Fail("--by is within three months")
    tz, (h0, h1) = _zone(zone) if zone else None, _span(hours) if hours else (540, 1020)
    first, last = now.date(), end.date()
    is_ics = _file(theirs).suffix.lower() == ".ics"
    taken, off, other = _busy(kit_calread.read(first, last + dt.timedelta(days=1), None if is_ics else theirs, theirs if is_ics else None), first, last, "personal")
    open_, d = [], first - dt.timedelta(days=1)
    while d <= last + dt.timedelta(days=1):               # their own days, which can start on another of yours
        if d.weekday() < 5 and d not in off:
            a, b = (kit_zones.there(kit_zones.instant(d, m, tz)) for m in (h0, h1))
            if max(a, now) < min(b, end):
                open_ += kit_slots.without([(max(a, now), min(b, end))], taken)
        d += dt.timedelta(days=1)
    show = lambda s, e: f"{s:%a} {kd.fmt(s.date())} {s:%H:%M}-{e:%H:%M}" + (f" ({kit_zones.there(kit_zones.instant(s.date(), s.hour * 60 + s.minute), tz):%H:%M}-{kit_zones.there(kit_zones.instant(e.date(), e.hour * 60 + e.minute), tz):%H:%M} in {kit_zones.label(zone)})" if zone else "")  # noqa: E731
    usable = [x for x in open_ if x[1] - x[0] >= dt.timedelta(minutes=30)]
    print(f"Before {end:%a} {kd.fmt(end.date())} {end:%H:%M}, on your clock: " + (f"{_hm(_total(open_))} of their working hours are open" if open_ else "none of their working hours are open") + ".")
    if usable:
        print(f"  The first of half an hour or more: {show(*usable[0])}")
        for s, e in usable[1:6]:
            print(f"  then {show(s, e)}")
        if len(usable) > 6:
            print(f"  and {len(usable) - 6} more")
    elif open_:
        print("  None of it is half an hour together.")
    w0, w1, note = mb.working_hours()
    mine, gone, _n = _busy(kit_calread.read(first, last + dt.timedelta(days=1), js, ics), first, last, "work")
    wh = [(dt.datetime.combine(d, w0), dt.datetime.combine(d, w1)) for d in (first + dt.timedelta(days=i) for i in range((last - first).days + 1)) if d.weekday() < 5 and d not in gone]
    both = [x for x in kit_slots.without(kit_slots.within(open_, wh), mine + mb.rest_windows(first, last + dt.timedelta(days=1))) if x[1] - x[0] >= dt.timedelta(minutes=15)]
    print("  Open for both of you: " + (f"{_hm(_total(both))}, first {show(*both[0])}" if both else "nothing of a quarter hour or more") + ".")
    if kit_calread.incomplete():
        print(kit_calread.incomplete())
    print(("" if hours else "Their hours are taken as 09:00-17:00, Monday to Friday" + (f" in {kit_zones.label(zone)}" if zone else ", on your clock (--their-zone)") + ". ") + "An open hour is only one with nothing on their calendar: their holidays and their other work aren't in it." + (f" {desk.plural(other, 'all-day event')} on it {'does' if other == 1 else 'do'}n't read as leave, and {'was' if other == 1 else 'were'} left out." if other else "") + (f" For you, {note}." if note else ""))
    return 0 if usable else 1


def cmd_sittings(argv):
    import kit_calread
    import kit_clocks
    import kit_meetbase as mb
    import kit_slots
    import kit_undo
    import os
    kit_undo.none("it only reads")
    argv = list(argv)
    need, each, by, cap, js, ics = (desk.opt(argv, k) for k in ("--need", "--each", "--by", "--a-day", "--json", "--ics"))
    profile = desk.opt(argv, "--profile") or ("work" if os.name == "nt" else "personal")
    if len(argv) != 1 or argv[0].startswith("--") or not need or not each or not by or profile not in ("work", "personal") or js and ics:
        raise desk.Fail('kit-meetload sittings "TASK" --need 4 --each 45m --by DAY [--a-day N] [--profile work|personal] [--json FILE | --ics FILE]')
    need, cap, least = desk.number(need, "--need", 1, 60, True), desk.number(cap, "--a-day", 1, 12, True) if cap else None, kit_clocks.length(each, "--each")
    last, now = desk.day_of(by), kd.now().replace(tzinfo=None, second=0, microsecond=0)
    if last < now.date() or (last - now.date()).days > 184 or not least:
        raise desk.Fail("--by is a day from today to six months on, and --each is more than nothing")
    first = now.date()
    taken, off, _n = _busy(kit_calread.read(first, last + dt.timedelta(days=1), js, ics), first, last, profile)
    w0, w1, note = mb.working_hours()
    rest, spans, short, free = mb.rest_windows(first, last + dt.timedelta(days=1)), [], 0, 0
    for i in range((last - first).days + 1):
        d = first + dt.timedelta(days=i)
        if d in off or not mb.work_day(d, profile):
            continue
        a, b = mb.day_bounds(d, profile, (w0, w1))
        if max(a, now) >= b:
            continue
        opened = kit_slots.without([(max(a, now), b)], taken + rest)
        good = [x for x in opened if (x[1] - x[0]).total_seconds() / 60 >= least]
        free += _total(opened)
        short += len(opened) - len(good)
        spans += good[:cap] if cap else good
    print(f"{argv[0]}: {desk.plural(need, 'sitting')} of {_hm(least)} by {last:%a} {kd.fmt(last)}. " + (f"There {'is' if len(spans) == 1 else 'are'} {len(spans)}" if spans else "There are none") + (", enough." if len(spans) >= need else f", {need - len(spans)} too few."))
    for s, e in spans[:need]:
        print(f"  {s:%a} {kd.fmt(s.date())} {s:%H:%M}-{e:%H:%M}")
    if len(spans) >= need:
        spare = len(spans) - need
        print(f"  {desk.plural(spare, 'more')} to spare." if spare == 1 else f"  {spare} more to spare." if spare else "  None to spare: one meeting put in any of them and it won't fit.")
    elif free >= need * least:
        print(f"  The hours are there ({_hm(free)} open for {_hm(need * least)} of work), but not in enough separate sittings" + (f": {desk.plural(short, 'opening')} {'is' if short == 1 else 'are'} too short" if short else "") + ".")
    split = sum(min(cap or 99, int((_total([x]) + 15) // (least + 15))) for x in spans)
    if split > len(spans):
        print(f"  If a long opening may hold more than one, a quarter hour apart, there are {split}.")
    if kit_calread.incomplete():
        print(kit_calread.incomplete())
    print("One opening counts as one sitting, however long it is" + (f", and {desk.plural(cap, 'sitting')} a day at most" if cap else "") + ("; from 07:00 to 21:00 every day but the rest day" if profile == "personal" else f"; in your working hours, {w0:%H:%M}-{w1:%H:%M}") + "." + (f" ({note})" if note and profile == "work" else ""))
    return 0 if len(spans) >= need else 1
