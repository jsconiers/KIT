"""kit_readwait: what to hear, what to read, and what's still on its way (1.10.0). One rule for the three: what a decision rests on comes
first, and what didn't make it is said.

  kit-audio-brief --minutes 2|5|10 [--script]      spoken(a, on, named, minutes, rate): (the script, [what was left out])
  kit-offline queue FILE... | queue --in FOLDER --for 90m [--kind KIND]
                                                   documents for a train or a flight: whether each opens with no connection, how long it
                                                   takes you, and the decision it's for
  kit-errands parcel "WHAT" --due DAY --for "JOB; JOB" [--meanwhile "JOB; JOB"] | parcel | parcel N slips DAY | parcel N came
                                                   a delivery and the jobs that need it: what's late if it slips, and what can go on

  decisions()       [(title, due day or None, personal?)] still open that read as a decision: your to-dos and kit-threads' requests

Kept: only a parcel, in errands.json. Kit tracks no parcel and asks no carrier: the days are the ones you give. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_times
import kit_weekread as wr

DECIDE = re.compile(r"(?i)\b(?:decid\w*|decisions?|choose|choice|approv\w*|pick (?:a|an|the|between|one)|yes or no|sign[- ]off|go/no[- ]go|whether)\b")
SPEED = 170                      # words a minute, when you haven't set one: a computer's ordinary voice
READ = 230                       # words a minute, for somebody who has timed no reading


def decisions():
    lines, out = kd.queue_lines(), []
    sec = kd.owner_section(lines)
    for it in kd.items(lines, sec) if sec else []:
        if not it["done"] and DECIDE.search(it["title"]):
            out.append((it["title"], kd.due_of(it["line"]), "[work]" not in it["line"]))
    try:
        d = json.loads((desk.kit() / "threads" / "threads.json").read_text(encoding="utf-8"))
        out += [(r["what"], None, False) for r in d.get("requests", []) if not r.get("closed")]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass                                                     # that desk says so itself when its file can't be read
    return out


# ------------------------------------------------------------------ a brief by listening time (48)
def spoken(a, on, named, minutes, rate=None):
    """The script that fits MINUTES, the decisions first, and what was left out. A is kit-audio-brief itself, whose rules for what may be
    said aloud stand: personal only, no long number, and to-dos by name only when NAMED."""
    head, tail = f"Good morning. {on:%A}, {a.MONTHS[on.month - 1]} {on.day}, in {minutes} minutes.", "That's your brief."
    body = a.personal_text(on)
    if body is None and not named:
        raise a.Stop(f"no personal text for {on:%d-%b-%Y} yet (briefs/latest-text-personal.txt); the morning brief writes it, or use --named")
    first, rest = [], []
    for ln in body or []:
        s = a.speakable(ln, on)
        if s and s != "Nothing today.":
            (first if DECIDE.search(ln) else rest).append((s.rstrip("."), "Your brief's own lines"))
    ask = [(t, d) for t, d, own in decisions() if own and (d is None or (d - on).days <= 14)]
    if named:
        over, now, soon = a.personal_todos(on, {2: 3, 5: 7}.get(minutes, 14))
        named_too = {t for t, _d in ask}
        first += [(f"To decide: {a.speakable(t, on)}" + (f", due {a.say_date(d, on)}" if d else ""), "Decisions") for t, d in sorted(ask, key=lambda x: x[1] or dt.date.max) if a.speakable(t, on)]
        todo = [(f"Overdue: {{}}, due {a.say_date(d, on)}", t, "Overdue") for t, d in over] + [("Due today: {}", t, "Due today") for t, _d in now]
        late = [(f"Coming up: {{}}, {a.say_date(d, on)}", t, "Coming up") for t, d in soon]
        rest = [(f.format(a.speakable(t, on).rstrip(".")), k) for f, t, k in todo if t not in named_too and a.speakable(t, on)] + rest
        for label, cmd in (("Dates", "kit-dates"), ("Renewals", "kit-expiry")):
            rest += [(a.speakable(ln, on).rstrip("."), label) for ln in a.tool_lines(cmd, ["brief"]) if a.speakable(ln, on)]
        rest += [(f.format(a.speakable(t, on).rstrip(".")), k) for f, t, k in late if t not in named_too and a.speakable(t, on)]
    elif ask:
        first.insert(0, (f"{desk.plural(len(ask), 'to-do')} {'is' if len(ask) == 1 else 'are'} waiting for a decision", "Decisions"))
    room = int(minutes * (rate or SPEED)) - len((head + tail).split()) - 14       # and a few words to say what's missing
    said, left = [], []
    for s, kind in first + rest:
        n = len(s.split())
        if n <= room:
            said.append(s + ".")
            room -= n
        else:
            left.append((kind, s))
    if not first:
        said.insert(0, "Nothing is waiting for a decision that Kit knows of.")
    more = [f"{desk.plural(len(left), 'thing')} didn't fit: they're listed on your screen."] if left else []
    return " ".join([head] + said + more + [tail]), [f"{k}: {s}" for k, s in left]


# ------------------------------------------------------------------ a reading queue for a poor connection (62)
def here(path):
    """"" when PATH's words are on this computer, or why it won't open with no connection. Looking doesn't fetch it."""
    if path.name.startswith(".") and path.suffix == ".icloud":
        return "it's only in iCloud"
    st = path.stat()
    if getattr(st, "st_flags", 0) & 0x40000000 or getattr(st, "st_file_attributes", 0) & 0x401000:       # macOS dataless; Windows offline, or recalled when opened
        return "only its name is on this computer"
    return ""


def cmd_queue(links_in, argv):
    import kit_audience
    import kit_readpace
    usage = "kit-offline queue FILE... | queue --in FOLDER --for 90m [--kind KIND]"
    folder, room, kind = desk.opt(argv, "--in"), desk.opt(argv, "--for"), desk.opt(argv, "--kind", "").lower()
    minutes = kit_times.minutes_of(room) if room else None
    if any(x.startswith("--") for x in argv) or bool(argv) == bool(folder) or not minutes:
        raise desk.Fail(usage)
    if folder:
        top = pathlib.Path(folder).expanduser()
        if not top.is_dir():
            raise desk.Fail(f"no folder {folder}")
        files = sorted(p for p in top.iterdir() if p.is_file() and (p.suffix.lower() in (".docx", ".pdf", ".md", ".txt", ".pptx", ".icloud")) and (not p.name.startswith((".", "~$")) or p.suffix == ".icloud"))
    else:
        files = [pathlib.Path(x).expanduser() for x in argv]
        gone = [p for p in files if not p.is_file()]
        if gone:
            raise desk.Fail(f"no file {gone[0]}")
    rows = desk.load(kit_readpace.FILE, "kit-readtime", {"rows": []})["rows"]
    paces = kit_readpace.paces(rows)
    if kind and kind not in paces:
        raise desk.Fail(f"no timed reading of the kind {kind!r}" + (f" (there's {', '.join(sorted(paces))})" if paces else " (kit-readtime pace add)"))
    speed = paces[kind][1] if kind else sorted(p[1] for p in paces.values())[len(paces) // 2] if paces else READ
    asks, ready, cant = decisions(), [], []
    for p in files:
        why = here(p) or kit_audience.file_decision(p.resolve(), desk.kit())
        if why:
            cant.append((p.name.lstrip(".")[:-7] if p.suffix == ".icloud" else p.name, why))
            continue
        try:
            words = kit_readpace._words(p)
        except desk.Fail as e:
            cant.append((p.name, str(e)))
            continue
        if not words:
            cant.append((p.name, "it has no words Kit can read (a scan, say)"))
            continue
        name = re.sub(r"[_\W]+", " ", p.stem)
        fits = [(t, d) for t, d, _own in asks if wr.alike(t, name)]
        ready.append({"name": p.name, "min": max(1, round(words / speed)), "for": fits, "links": len(set(links_in(p) or []))})
    ready.sort(key=lambda r: (min([d or dt.date.max - dt.timedelta(1) for _t, d in r["for"]] or [dt.date.max]), r["min"]))
    used, took, late = 0, [], []
    for r in ready:
        fits = used + r["min"] <= minutes
        (took if fits else late).append(r)
        used += r["min"] if fits else 0

    def show(r):
        return (f"{r['name']}, about {wr.hm(r['min'])}" + (": for " + "; or ".join(f"\"{kd.clip(t, 80)}\"" + (f", due {kd.fmt(d)}" if d else "") for t, d in r["for"][:2]) if r["for"] else ": no decision on your lists shares its words")
                + (f" ({desk.plural(r['links'], 'link')} in it won't open)" if r["links"] else ""))
    print(f"For {wr.hm(minutes)} with no connection: {desk.plural(len(took), 'document')}, {wr.hm(used)}.")
    for n, r in enumerate(took, 1):
        print(f"{n}. {show(r)}")
    if late:
        print("If there's time left:")
        for r in late:
            print(f"- {show(r)}")
    if cant:
        print("Won't be there:")
        for n, why in cant:
            print(f"- {n}: {why}")
    print((f"At your own timed pace, {speed:.0f} words a minute." if paces else f"At {READ} words a minute, a guess: you've timed no reading (kit-readtime pace add).") + " A file on this computer isn't on your phone: kit-offline make DAY --file FILE puts copies in one folder to carry.")
    return 0


# ------------------------------------------------------------------ waiting on something in the mail (67)
def _jobs(text):
    return [" ".join(x.split())[:160] for x in (text or "").split(";") if x.strip()]


def _due(job):
    """[(its to-do, the day it's due)] for each to-do that's about JOB."""
    lines = kd.queue_lines()
    sec = kd.owner_section(lines)
    return [(it["title"], kd.due_of(it["line"])) for it in (kd.items(lines, sec) if sec else []) if not it["done"] and kd.due_of(it["line"]) and wr.alike(job, it["title"])]


def parcel_lines(x, today):
    day = dt.date.fromisoformat(x["due"])
    late = (today - day).days
    out = [f"{x['id']}. {x['what']}, due {wr.day(day)}" + (f" ({desk.plural(late, 'day')} late)" if late > 0 else "") + (f"; it was {kd.fmt(dt.date.fromisoformat(x['first']))}" if x["first"] != x["due"] else "")]
    for j in x["jobs"]:
        got = _due(j)
        short = [(t, d) for t, d in got if d < max(day, today)]
        out.append(f"   needs it: {j}" + (f". \"{short[0][0]}\" is due {kd.fmt(short[0][1])}, before it comes" if short else f" (due {kd.fmt(got[0][1])}, still all right)" if got else " (no to-do with a day)"))
    out += [f"   can go on without it: {j}" for j in x["meanwhile"]]
    if not x["meanwhile"]:
        out.append("   nothing is down as able to go on without it (--meanwhile)")
    return out


def cmd_parcel(load, save, argv):
    usage = 'kit-errands parcel "WHAT" --due DAY --for "JOB; JOB" [--meanwhile "JOB; JOB"] | parcel | parcel N slips DAY | parcel N came|drop'
    t = kd.today()
    if not argv:
        rows = load().get("parcels", [])
        for x in sorted(rows, key=lambda x: (x["due"], x["id"])):
            print("\n".join(parcel_lines(x, t)))
        print(end="" if rows else 'Nothing is on its way: kit-errands parcel "WHAT" --due DAY --for "THE JOB THAT NEEDS IT"\n')
        return 0
    d = load(True)
    rows = d.setdefault("parcels", [])
    if len(argv) > 1 and argv[1] in ("slips", "came", "drop"):
        x = desk.find(rows, argv[0], "parcel", "what")
        if argv[1] == "slips":
            if len(argv) != 3:
                raise desk.Fail("kit-errands parcel N slips DAY")
            x["due"] = desk.day_of(argv[2]).isoformat()
            save(d)
            print("\n".join(parcel_lines(x, t)))
            return 0
        if len(argv) != 2:
            raise desk.Fail(usage)
        rows.remove(x)
        save(d)
        print(f"{x['what']}: " + ("it came. Free to start: " + "; ".join(x["jobs"]) + "." if argv[1] == "came" else "off the list."))
        return 0
    due, jobs, mean = desk.opt(argv, "--due"), _jobs(desk.opt(argv, "--for")), _jobs(desk.opt(argv, "--meanwhile"))
    if len(argv) != 1 or argv[0].startswith("--") or not due or not jobs:
        raise desk.Fail(usage)
    desk.no_secret(argv[0], *jobs)
    day = desk.day_of(due).isoformat()
    x = {"id": desk.new_id(d, "parcels"), "what": " ".join(argv[0].split())[:160], "due": day, "first": day, "jobs": jobs, "meanwhile": mean, "on": t.isoformat()}
    rows.append(x)
    save(d)
    print("\n".join(parcel_lines(x, t)))
    return 0
