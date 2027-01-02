"""kit_oldroom: a room change, everywhere (1.10.2): where the room a meeting used to be in is still written down.

  kit-meetload oldroom ["MEETING"] [--was "ROOM 204"] [--in FILE|FOLDER]... [--days 60] [--json FILE | --ics FILE]
        the old room, from --was, from what kit-meetprep where keeps, or from Kit's own copies of the calendar; then every place it's still
        written: the meeting's own notes and other dates, your to-dos, today's and later briefs, drafts, the meeting papers in the library that
        are still to come, and the files you point at. With no MEETING, each one in the next days whose room is known to have changed

  spots(text, old, new="")   [(line number, line)] where OLD is written, the new room's own name not counted

Found by the room's own words, so a nickname for it isn't. It says what wasn't looked at. Nothing is changed. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re

import kit_calcache
import kit_calread
import kit_daily as kd
import kit_day
import kit_day_more
import kit_desk as desk
import kit_occur
import kit_read
import kit_weekread as wr

DAY = dt.timedelta(days=1)
PLAIN = (".md", ".txt", ".csv", ".ics", ".html", ".htm")
PAPERS = (".docx", ".pdf", ".pptx")
MOST = 400


def _pattern(room):
    words = re.findall(r"\w+", room)
    each = [r"(?:room|rm\.?)" if w.lower() in ("room", "rm") else re.escape(w) for w in words]
    return re.compile(r"(?i)(?<![\w.])" + r"[\s,.()#:_-]*".join(each) + r"(?![\w]|[-.]\w)") if words else None


def spots(text, old, new=""):
    rx, mine = _pattern(old), _pattern(new) if new and _pattern(old) and _pattern(old).search(new) else None
    out = []
    for n, ln in enumerate((text or "").splitlines(), 1):
        seen = mine.sub(" ", ln) if mine else ln                # "Room 12 Annex" isn't the old "Room 12"
        if rx and rx.search(seen):
            out.append((n, " ".join(ln.split())))
    return out


def _title(ev):
    return " ".join(str(ev.get("title") or ev.get("subject") or "").split())


def _room(place):
    """The room in a place as kit-meetprep where keeps it, without its link and dial-in."""
    return "; ".join(b for b in place.split("; ") if b and not re.match(r"(?i)https?:|dial \+?\d", b))


def was_in(ev, seen, kept):
    """[(the old room, where that's known from)] for one meeting, newest first."""
    at, now = kit_occur.when(ev.get("start")), _room(kit_day_more.place_of({"location": ev.get("location")}))
    out = []
    key = str(ev.get("id") or "") or f"{_title(ev).lower()}|{at.isoformat() if at else ''}"
    first = _room(str((seen.get(key) or {}).get("first") or ""))
    if first:
        out.append((first, "where it was when Kit first saw it"))
    for day, x in kept:
        if _title(x).lower() == _title(ev).lower() and x.get("location"):
            out.append((_room(kit_day_more.place_of({"location": x["location"]})), f"Kit's copy of the calendar from {kd.fmt(day)}"))
    got, names = [], set()
    for room, source in out:
        if room and room.lower() != now.lower() and room.lower() not in names and re.search(r"\w", room):
            names.add(room.lower())
            got.append((room, source))
    return got


def _text(p):
    """(text, why it couldn't be read)."""
    try:
        if p.suffix.lower() in PAPERS:
            import kit_doctext
            return "\n".join(" | ".join(b.cells) if b.cells else b.text for b in kit_doctext.blocks(p)), ""
        text = p.read_text(encoding="utf-8-sig", errors="replace")
        return re.sub(r"\r?\n[ \t]", "", text) if p.suffix.lower() == ".ics" else text, ""
    except (OSError, ValueError, RuntimeError) as e:
        return "", getattr(e, "why", "") or str(e)[:100]


def _dated(p):
    return kit_day.within(p.name) or kit_day.within(p.parent.name)


def papers(given, today):
    """([(label, path)], notes): Kit's own lists and papers that are still ahead, and the files given."""
    kit, out, notes = desk.kit(), [], []
    for folder in (kit / "briefs", kit / "briefs" / "drafts"):
        for p in sorted(folder.glob("*.md")) if folder.is_dir() else []:
            if folder.name == "drafts" or (_dated(p) or today - DAY) >= today:
                out.append((p.relative_to(kit).as_posix(), p))
    lib = kd.library_root()
    if lib and pathlib.Path(lib).is_dir():
        for p in sorted(pathlib.Path(lib).glob("artifacts/*/meetings/*")):
            if p.suffix.lower() in PLAIN + PAPERS and (_dated(p) or today - DAY) >= today:
                out.append((p.relative_to(lib).as_posix(), p))
    for g in given:
        p = pathlib.Path(g).expanduser()
        if p.is_dir():
            inside = [pathlib.Path(at) / n for at, dirs, names in os.walk(p) for n in sorted(names) if not dirs.sort()]
            files = [x for x in inside if x.suffix.lower() in PLAIN + PAPERS]
            if len(files) > MOST:
                notes.append(f"{len(files) - MOST} more files in {g}, past the first {MOST}")
            if len(inside) > len(files):
                notes.append(f"{desk.plural(len(inside) - len(files), 'file')} in {g} of a kind Kit can't read here")
            out += [(str(x.relative_to(p)), x) for x in files[:MOST]]
        elif p.is_file():
            if p.suffix.lower() in PLAIN + PAPERS:
                out.append((g, p))
            else:
                notes.append(f"{p.name}, of a kind Kit can't read here")
        else:
            raise desk.Fail(f"no file or folder {g}")
    return out, notes


def _names(name, text):
    """Whether TEXT names the meeting: its whole title, or the words that carry it."""
    return " ".join(name.lower().split()) in " ".join(text.lower().split()) or wr.about(name) <= wr.about(text)


def look(ev, old, new, raw, files, queue):
    """(hits that name the meeting or are its own, hits that only name the room, files that couldn't be read)."""
    name, mine, other, unread = _title(ev), [], [], []
    for x in sorted((x for x in raw if _title(x).lower() == name.lower()), key=lambda x: str(x.get("start"))):
        at = kit_occur.when(x.get("start"))
        day = f"{wr.DAY3[at.weekday()]} {kd.fmt(at.date())}" if at else "a date Kit can't read"
        for field, label in (("location", "its place"), ("notes", "its notes")):
            if spots(str(x.get(field) or ""), old, new):
                mine.append((f"the calendar, {day}", label, ""))
    for n, ln in spots(queue, old, new):
        if not re.match(r"- \[[xX]\]", ln):
            (mine if _names(name, ln) else other).append(("QUEUE.md", f"line {n}", ln))
    for label, p in files:
        text, why = _text(p)
        if why:
            unread.append(f"{label} ({why})")
            continue
        got = spots(text, old, new)
        whole = _names(name, p.stem.replace("-", " ")) or " ".join(name.lower().split()) in " ".join(text.lower().split())
        for n, ln in got:
            (mine if whole else other).append((label, f"line {n}", ln))
    return mine, other, unread


def cmd_oldroom(_ml, argv):
    usage = 'kit-meetload oldroom ["MEETING"] [--was "ROOM 204"] [--in FILE|FOLDER]... [--days 60] [--json FILE | --ics FILE]'
    was, given, days = desk.opt(argv, "--was"), desk.many(argv, "--in"), desk.number(desk.opt(argv, "--days", "60"), "--days", 1, 366, True)
    js, ics = desk.opt(argv, "--json"), desk.opt(argv, "--ics")
    want = " ".join(argv).strip()
    if want.startswith("--") or was and not want:
        raise desk.Fail(usage)
    if was and not re.search(r"\w", was):
        raise desk.Fail("--was is the room's name as it's written, like \"Room 204\"")
    t = kd.today()
    raw = kit_calread.read(t, t + days * DAY, js, ics, more=True)
    seen = kit_read.data(desk.kit() / kit_day_more.PLACES, {}, what="so a room it changed from isn't known", kit=desk.kit())
    kept = [(d, x) for d, doc in kit_calcache.copies(desk.kit()) for x in doc["events"] if isinstance(x, dict)]
    ahead = sorted((x for x in raw if kit_occur.when(x.get("start")) and _title(x)), key=lambda x: kit_occur.when(x["start"]))
    if want:
        hits = [x for x in ahead if want.lower() in _title(x).lower()]
        names = list(dict.fromkeys(_title(x) for x in hits))
        if not names:
            raise desk.Fail(f"no meeting called {want!r} on the calendar in the next {days} days")
        if len(names) > 1:
            exact = [n for n in names if n.lower() == want.lower()]
            if len(exact) != 1:
                raise desk.Fail(f"{want!r} fits more than one meeting: " + "; ".join(names[:6]))
            hits = [x for x in hits if _title(x) == exact[0]]
        ahead = [x for x in hits if was and x.get("location") and not spots(str(x["location"]), was)] + hits       # with --was, a date that's in the new room says what the new one is
    todo, done = [], set()
    for ev in ahead:
        for old, source in [(was, "you said")] if was else was_in(ev, seen, kept):
            if (_title(ev).lower(), old.lower()) not in done:
                done.add((_title(ev).lower(), old.lower()))
                todo.append((ev, old, source))
    if not todo:
        print((f"No other room is on record for {_title(ahead[0])}" if want else f"No meeting in the next {days} days is known to have changed its room") + ". Kit knows an earlier one only from kit-meetprep where and the calendar copies it keeps; --was \"ROOM\" says it.")
        return 0
    files, notes = papers(given, t)
    queue, found, unread = "\n".join(kd.queue_lines()), 0, []
    for ev, old, source in todo:
        new, at = _room(kit_day_more.place_of({"location": ev.get("location")})), kit_occur.when(ev["start"])
        mine, other, bad = look(ev, old, new, raw, files, queue)
        unread, found = unread + [b for b in bad if b not in unread], found + len(mine)
        print(f"{_title(ev)}, {wr.DAY3[at.weekday()]} {kd.fmt(at.date())}: now {new or 'no room given'}; before, {old} ({source}).")
        if was and new and spots(new, old):
            print("  The calendar still has it in that room.")
        for where, at_, ln in mine:
            print(f"  Still says {old}: {where}, {at_}" + (f": {kd.clip(ln, 110)}" if ln else ""))
        for where, at_, ln in other:
            print(f"  Names the room, and not this meeting: {where}, {at_}: {kd.clip(ln, 110)}")
        if not mine and not other:
            print("  Nothing Kit looked at still has the old room.")
    print(f"Looked at: the calendar for {days} days, your to-do list, {desk.plural(len(files), 'paper or file', 'papers and files')}.")
    if not any("notes" in x for x in raw):
        notes.insert(0, "the notes on the calendar (this calendar's answer doesn't give them)")
    print("Not looked at: " + "; ".join(notes + [f"{u}, which couldn't be read" for u in unread] + ["your mail", "a reminder kept only in another app", "anybody else's copy" + ("" if given else ", or a file you haven't named (--in)")]) + ".")
    return 1 if found else 0
