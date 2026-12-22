"""kit_lighter: two things kit-meetload does about a day and its meetings (1.9.1).

  cmd_lighter(ml, argv)   a lighter day, when you ask for one: what has to stay, what can move, the simple work grouped
  cmd_worth(ml, argv)     whether a recurring meeting earned its hour: your one-word answer, and the pattern over a quarter
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk

WORTH = "meeting-worth.json"
MUST = re.compile(r"(?i)\b(?:doctor|dr\.?|dentist|hospital|clinic|appointment|surgery|interview|court|hearing|closing|flight|funeral|wedding|exam|"
                  r"school|pick[- ]?up|drop[- ]?off|deadline|go[- ]live|cutover|review board|board meeting)\b")
KINDS = (("Calls and messages", r"\b(?:call|text|email|reply|respond|message|write to|follow up|remind|thank|rsvp)\b"),
         ("Paperwork and small admin", r"\b(?:pay|renew|file|sign|submit|book|schedule|order|register|update|upload|scan|print|form|invoice|expense)\w*\b"),
         ("Reading", r"\b(?:read|skim|look over|watch|listen)\b"),
         ("Around the house and errands", r"\b(?:clean|tidy|wash|laundry|water|trash|buy|pick up|drop off|return|mail|store)\b"))


def _raw(ml, js, ics, start, end):
    if js:
        return json.loads(pathlib.Path(js).read_text(encoding="utf-8-sig"))
    if ics:
        return ml.from_ics(ics, dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time()))
    return ml.from_kitcal(start, end)


def cmd_lighter(ml, argv):
    js, ics, simple = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.number(desk.opt(argv, "--simple", "20"), "--simple", 5, 120, True)
    day = desk.day_of(argv.pop(0)) if argv else kd.today()
    desk.done(argv, "kit-meetload lighter [DAY] [--simple 20]")
    raw = _raw(ml, js, ics, day, day + dt.timedelta(days=1))
    must, could = [], []
    for ev in ml.travel_events(raw, dt.datetime.combine(day, dt.time()), dt.datetime.combine(day, dt.time()) + dt.timedelta(days=1)):
        people = len(ev["people"]) if isinstance(ev["people"], list) else int(ev["people"] or 0)
        why = "it's the kind you can't miss" if MUST.search(ev["title"]) else "other people are coming" if people else \
            "it's somewhere you have to be" if ev["location"] and not re.search(r"(?i)https?:|zoom|teams|meet\b", ev["location"]) else ""
        (must if why else could).append((ev, why))
    keep, small, big = [], {}, []
    for t in ml.due_todos(day):
        if t["firm"]:
            keep.append(t)
            continue
        kind = next((k for k, rx in KINDS if re.search("(?i)" + rx, t["title"])), None)
        if t["minutes"] <= simple or kind and not t["said"]:
            small.setdefault(kind or "Other short ones", []).append(t)
        else:
            big.append(t)
    print(f"A lighter {day:%A}, {kd.fmt(day)}. Nothing has been moved: this is a suggestion.")
    print("\nKeep")
    for ev, why in must:
        print(f"- {ev['s']:%H:%M}-{ev['e']:%H:%M} {ev['title']} ({why})")
    for t in keep:
        print(f"- {t['n']}. {t['title']} (a firm date, {kd.fmt(t['due'])})")
    if not must and not keep:
        print("- nothing you can't move")
    if could:
        print("\nCould move or go")
        for ev, _w in could:
            print(f"- {ev['s']:%H:%M}-{ev['e']:%H:%M} {ev['title']}")
    if small:
        print("\nSimple work, one kind at a time (stop whenever you like)")
        for kind, ts in small.items():
            print(f"- {kind}, about {ml.hm(sum(t['minutes'] for t in ts))}: " + "; ".join(f"{t['n']}. {t['title']}" for t in ts))
    if big:
        print("\nLeave for another day")
        for t in big:
            print(f"- {t['n']}. {t['title']} ({ml.hm(t['minutes'])}{'' if t['said'] else ', a guess'}): todo due {t['n']} DATE")
    return 0


def _key(title):
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"\d{1,2}[/-]\w+([/-]\d+)?", " ", title.lower())).split())


def cmd_worth(ml, argv):
    path = desk.kit() / WORTH
    js, ics, on, note = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.opt(argv, "--on"), desk.opt(argv, "--note")
    t = kd.today()
    if argv and argv[-1].lower() in ("yes", "some", "no") and len(argv) > 1:
        ans, what = argv[-1].lower(), " ".join(argv[:-1])
        day = desk.day_of(on, past=True) if on else t
        d = desk.load(path, "kit-meetload", {"asked": {}, "answers": []}, write=True)
        title, mins = what, None
        if what.isdigit():
            asked = d["asked"].get("rows") or []
            if not 1 <= int(what) <= len(asked):
                raise desk.Fail("that number isn't on the last list (kit-meetload worth ask)")
            title, mins, day = asked[int(what) - 1]["title"], asked[int(what) - 1]["minutes"], dt.date.fromisoformat(asked[int(what) - 1]["day"])
        else:
            same = [a for a in d["answers"] if a["key"] == _key(title)]
            mins = same[-1]["minutes"] if same else None
        if day > t:
            raise desk.Fail("that day hasn't come yet")
        d["answers"] = [a for a in d["answers"] if (a["key"], a["day"]) != (_key(title), day.isoformat())]
        d["answers"].append({"key": _key(title), "title": title[:160], "day": day.isoformat(), "answer": ans, "minutes": mins, "note": (note or "")[:200]})
        d["answers"].sort(key=lambda a: a["day"])
        desk.save(path, d, "kit-meetload")
        print(f"{title}, {kd.fmt(day)}: {'worth it' if ans == 'yes' else 'partly' if ans == 'some' else 'not worth it'}.")
        return 0
    if argv and argv[0] == "ask":
        desk.done(argv[1:], "kit-meetload worth ask")
        day = desk.day_of(on, past=True) if on else t
        raw = _raw(ml, js, ics, day, day + dt.timedelta(days=1))
        d = desk.load(path, "kit-meetload", {"asked": {}, "answers": []}, write=True)
        had = {(a["key"], a["day"]) for a in d["answers"]}
        again = {_key(ev.get("title") or ev.get("subject") or "") for ev in raw if ev.get("recurring")}
        rows = [e for e in ml.travel_events(raw, dt.datetime.combine(day, dt.time()), dt.datetime.combine(day + dt.timedelta(days=1), dt.time()))
                if _key(e["title"]) in again and e["e"] <= kd.now() and (_key(e["title"]), day.isoformat()) not in had]
        d["asked"] = {"rows": [{"title": e["title"], "minutes": int((e["e"] - e["s"]).total_seconds() // 60), "day": day.isoformat()} for e in rows]}
        desk.save(path, d, "kit-meetload")
        if not rows:
            print("No recurring meeting that's over is waiting for an answer.")
            return 0
        print("Worth the time? Answer yes, some, or no:")
        for n, e in enumerate(rows, 1):
            print(f"  {n}. {e['s']:%H:%M} {e['title']}: kit-meetload worth {n} yes|some|no")
        return 0
    desk.done(argv, "kit-meetload worth [ask | N|\"TITLE\" yes|some|no]")
    d = desk.load(path, "kit-meetload", {"asked": {}, "answers": []})
    since = t - dt.timedelta(days=91)
    groups = {}
    for a in d["answers"]:
        if since <= dt.date.fromisoformat(a["day"]) <= t:
            groups.setdefault(a["key"], []).append(a)
    if not groups:
        print("No answers in the last three months. After a recurring meeting: kit-meetload worth ask")
        return 0
    print(f"Recurring meetings, by your own answers since {kd.fmt(since)}:")
    rows = []
    for ans in groups.values():
        n, score = len(ans), sum({"yes": 1, "some": .5, "no": 0}[a["answer"]] for a in ans)
        mins = [a["minutes"] for a in ans if a["minutes"]]
        rows.append((score / n, -n, ans[-1]["title"], n, ans, sum(mins)))
    for share, _n, title, n, ans, mins in sorted(rows, key=lambda r: r[:3]):
        c = {k: sum(a["answer"] == k for a in ans) for k in ("yes", "some", "no")}
        verdict = "too few answers to say" if n < 3 else "isn't earning its time" if share < .5 else "earns its time" if share >= .75 else "mixed"
        print(f"- {title}: {verdict} ({c['yes']} yes, {c['some']} partly, {c['no']} no" + (f"; {ml.hm(mins)} rated" if mins else "") + ")")
        if n >= 3 and share < .5:
            print("  Ask for a shorter or less frequent one, or to skip it: kit-meetload declutter drafts the note.")
    return 0
