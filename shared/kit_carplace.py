"""kit_carplace: the car, in the right place (1.10.2), for kit-meetload car --drives: a shared car whose trip ends where the next driver
isn't.

  kit-meetload car --drives "WORDS IN THE TITLE=WHO"... [--at "WHO=PLACE"]... [--days 7] [--from DATE] [--json FILE | --ics FILE]

Who drives to what is asked for here, since no calendar says it, and so is where the next driver will be (--at). Neither is kept.

  follow(outs, at, mins)   [{"a", "b", "state", "why"}] for each change of driver in a day: "ok", "no", or "unknown"

One that can't be told says what's missing. The calendar is only read. Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_occur
from kit_calread import Fail
from kit_meettravel import drive_minutes


def pairs(texts, name):
    out = []
    for t in texts:
        k, eq, v = t.rpartition("=")
        k, v = " ".join(k.split()), " ".join(v.split())
        if not eq or not k or not v:
            raise Fail(f'{name} is "{"WORDS IN THE TITLE=WHO" if name == "--drives" else "WHO=PLACE"}", not {t!r}')
        out.append((k, v))
    return out


def driver(title, drives):
    """Who was said to drive to TITLE: a name, "" when nobody was named, or a Fail when two were."""
    who = {}
    for words, name in drives:
        if re.search(r"(?i)(?<!\w)" + re.escape(words) + r"(?!\w)", title):
            who.setdefault(name.lower(), name)
    if len(who) > 1:
        raise Fail(f"{title}: --drives names more than one person for it ({', '.join(who.values())})")
    return next(iter(who.values()), "")


def follow(outs, at, mins):
    """OUTS are one day's outings in order, each with "who". AT is {who in lower case: place}."""
    rows = []
    for a, b in zip(outs, outs[1:]):
        if a["who"] and a["who"].lower() == b["who"].lower():
            continue
        row = {"a": a, "b": b, "state": "unknown"}
        gap = round(kit_occur.hours([(a["e"], b["s"])]) * 60)
        there = at.get(b["who"].lower()) if b["who"] else None
        if not a["who"] or not b["who"]:
            row["why"] = "who drives to " + " and ".join(x["title"] for x in (a, b) if not x["who"]) + " isn't given (--drives)"
        elif gap < 0:
            row.update(state="no", why="the two overlap, so one car can't do both")
        elif not there:
            row["why"] = f"where {b['who']} is then isn't given (--at \"{b['who']}=Home\")"
        else:
            same = there.lower() == a["place"].lower()
            over = 0 if same else mins(a["place"], there)
            out = 0 if there.lower() == b["place"].lower() else mins(there, b["place"])
            lost = [f"{x} to {y}" for x, y, n in ((a["place"], there, over), (there, b["place"], out)) if n is None]
            if lost:
                row["why"] = f"{b['who']} is at {there}, and the drive from {' and from '.join(lost)} isn't in places.md"
            elif gap >= over + out:
                latest = b["s"] - dt.timedelta(minutes=out)
                row.update(state="ok", why=f"{b['who']} is there too" if same else f"only if {a['who']} brings it to {there} by {latest:%H:%M}, a {over}-min drive")
            else:
                row.update(state="no", why=f"{b['who']} is " + (f"there too, and the drive on is {out} min" if same else f"at {there}: bringing the car there is {over} min and the drive on is {out}") + f", with {gap} min between the two")
        rows.append(row)
    return rows


def show(outs, drives, at, drive_list, start, end):
    """The days from START up to END, said. 1 when a car would be in the wrong place."""
    known = {who.lower(): place for who, place in at}
    for o in outs:
        o["who"] = driver(o["title"], drives)
    unused = [w for w, _n in drives if not any(re.search(r"(?i)(?<!\w)" + re.escape(w) + r"(?!\w)", o["title"]) for o in outs)]
    days = {}
    for o in sorted(outs, key=lambda o: (o["s"], o["e"])):
        days.setdefault(o["s"].date(), []).append(o)
    last = end - dt.timedelta(days=1)
    print(f"Where the car is, {start:%a} {kd.fmt(start)}" + (f" to {last:%a} {kd.fmt(last)}" if last != start else "") + ":")
    bad = told = 0
    for day, mine in days.items():
        for r in follow(mine, known, lambda x, y: drive_minutes(x, y, drive_list)):
            a, b = r["a"], r["b"]
            bad += r["state"] == "no"
            told += 1
            print(f"- {day:%a} {kd.fmt(day)}: the car is at {a['place']} when {a['title']} ends at {a['e']:%H:%M}" + (f", with {a['who']}" if a["who"] else "") + f". Next: {b['title']} ({b['place']}), {b['s']:%H:%M}" + (f", {b['who']} driving" if b["who"] else "")
                  + ". " + {"no": "THE CAR IS IN THE WRONG PLACE: ", "ok": "It works: ", "unknown": "Can't tell: "}[r["state"]] + r["why"] + ".")
    if not told:
        print("- no day has one driver taking the car on from another." if outs else "- nothing on the calendar is at a place to drive to.")
    if unused:
        print("No drive matched: " + "; ".join(f'"{w}"' for w in unused) + ".")
    if told:
        print("Each day starts fresh, with the first driver at the car. It takes it that a trip ends where its appointment is, and that there's one car.")
    return 1 if bad else 0
