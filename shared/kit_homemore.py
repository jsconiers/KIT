"""kit_homemore: small additions around the house (1.9.7), each a subcommand of a command that was already there.

  kit-lent returns by | returns carrier ID CARRIER [--label print|code|none] [--drop "WHERE"]
        returns by where they go: grouped by carrier, the soonest last day first, with the ones that need a label printed
  kit-lent terms [ID [--with "case; charger"] [--shape "like new"] | ID back same|"WHAT'S DIFFERENT"]
        lending with terms: what went with it and its shape, looked at again when it's back
  kit-errands around --window 12:00-16:00 [--date DATE] [--from 08:00] [--to 20:00] [--came HH:MM]
        around a delivery: the errands that fit before the window opens, after it closes, and once it has come
  kit-meals guests ["MEAL" --serves 4 [--on DAY] | yes|no|maybe NAME [N] | size "THING" "16 oz" | clear]
        dinner for who's coming: the shopping list as people answer, in the sizes the store sells
  kit-expiry trip --back DATE [--leave DATE] [--margin 0]
        papers for the trip: what on your list runs out before the day you're back (or within the months a border asks for)

Nothing is ordered, sent, or looked up. Standard library only.
"""
import contextlib
import datetime as dt
import io
import math
import re

import kit_daily as kd
import kit_desk as desk


def _f(iso):
    return kd.fmt(dt.date.fromisoformat(iso))


# ------------------------------------------------------------------ returns by where they go (o106)
LABELS = {"print": "A LABEL TO PRINT", "code": "a code to show at the counter", "none": "no label needed"}


def cmd_returns_more(lent, argv):
    label, drop = desk.opt(argv, "--label"), desk.opt(argv, "--drop", "")
    if argv[:1] == ["carrier"]:
        if len(argv) != 3 or (label and label not in LABELS):
            raise desk.Fail('kit-lent returns carrier ID CARRIER [--label print|code|none] [--drop "the counter on Main"]')
        d = lent.load(True)
        x = desk.find([r for r in d["returns"] if not r["refunded"]], argv[1], "return", "thing")
        x["carrier"], x["label"], x["drop"] = " ".join(argv[2].split())[:40], label or x.get("label", ""), " ".join(drop.split())[:80] or x.get("drop", "")
        desk.save(lent.DATA, d, lent.PROG)
        print(f"{x['id']}. {x['thing']}: by {x['carrier']}" + (f", {LABELS[x['label']]}" if x["label"] else "") + (f", at {x['drop']}" if x["drop"] else ""))
        return 0
    desk.done(argv[1:], "kit-lent returns by")
    rows = [r for r in lent.load()["returns"] if not r["sent"] and not r["refunded"]]
    if not rows:
        print("Nothing waiting to go back.")
        return 0
    t, groups = kd.today(), {}
    for r in rows:
        groups.setdefault((r.get("carrier") or "", r.get("drop") or ""), []).append(r)
    labels = late = 0
    for (carrier, where), rs in sorted(groups.items(), key=lambda g: (not g[0][0], min(r["by"] for r in g[1]))):
        print((carrier or "No carrier noted (kit-lent returns carrier ID CARRIER)") + (f", {where}" if where else "") + ":")
        for r in sorted(rs, key=lambda r: r["by"]):
            left = (dt.date.fromisoformat(r["by"]) - t).days
            labels += r.get("label") == "print"
            late += left < 0
            print(f"  {r['id']}. {r['thing']}, to {r['to']}, by {_f(r['by'])}" + (f" ({desk.plural(left, 'day')} left)" if left > 0 else " (today)" if not left else " (THE WINDOW HAS CLOSED)")
                  + (f": {LABELS[r['label']]}" if r.get("label") else "") + ("" if r["packed"] else "; not packed yet"))
    stops = sum(1 for k in groups if k[0])
    print(f"{desk.plural(len(rows), 'return')} in {desk.plural(stops, 'stop')}" + (f"; {desk.plural(labels, 'label')} to print before you go" if labels else "") + ".")
    return 1 if late else 0


# ------------------------------------------------------------------ lending with terms (o107)
def cmd_terms(lent, argv):
    inside, shape = desk.opt(argv, "--with"), desk.opt(argv, "--shape")
    usage = 'kit-lent terms [ID [--with "case; charger"] [--shape "like new; a dent in the lid"] | ID back same|"WHAT\'S DIFFERENT"]'
    d = lent.load(bool(argv))
    if not argv:
        rows = [x for x in d["things"] if x.get("with") or x.get("shape")]
        look = 0
        for x in rows:
            due = x["done"] and not x.get("looked")
            look += bool(due)
            print(f"{x['id']}. {x['thing']}, {'with' if x['way'] == 'out' else 'from'} {x['who']}: " + (f"went with {', '.join(x['with'])}; " if x.get("with") else "") + (f"shape: {x['shape']}" if x.get("shape") else "shape not noted")
                  + (f"  -> back {_f(x['done'])}: " + (x["looked"] if x.get("looked") else "NOT LOOKED AT YET") if x["done"] else ""))
        print(f"{desk.plural(len(rows), 'loan')} with terms" + (f"; {look} back and not looked at." if look else ".") if rows else f"No loan has terms yet. {usage}")
        return 1 if look else 0
    x = next((x for x in d["things"] if str(x["id"]) == argv[0]), None)
    if not x:
        raise desk.Fail(f"nothing lent or borrowed is number {argv[0]!r} (kit-lent)")
    if argv[1:2] == ["back"] and len(argv) == 3:
        if not x["done"]:
            raise desk.Fail(f"it isn't back yet: kit-lent back {x['id']}")
        x["looked"] = "the same as it went" if argv[2].strip().lower() == "same" else " ".join(argv[2].split())[:200]
    elif len(argv) == 1 and (inside is not None or shape is not None):
        desk.no_secret(inside, shape)
        if inside is not None:
            x["with"] = [w.strip()[:60] for w in inside.split(";") if w.strip()]
        if shape is not None:
            x["shape"] = " ".join(shape.split())[:200]
    else:
        raise desk.Fail(usage)
    desk.save(lent.DATA, d, lent.PROG)
    print(f"{x['id']}. {x['thing']}: " + (f"went with {', '.join(x['with'])}; " if x.get("with") else "") + (f"shape: {x['shape']}" if x.get("shape") else "shape not noted")
          + (f"; back: {x['looked']}" if x.get("looked") else ""))
    return 1 if x.get("looked") and x["looked"] != "the same as it went" else 0


def back_note(x):
    """What kit-lent back says when the thing had terms: look at it again."""
    if not (x.get("with") or x.get("shape")):
        return ""
    return ("  Look at it again: " + (f"it went with {', '.join(x['with'])}" if x.get("with") else "") + ("; " if x.get("with") and x.get("shape") else "")
            + (f"its shape was: {x['shape']}" if x.get("shape") else "") + f". Then: kit-lent terms {x['id']} back same")


# ------------------------------------------------------------------ around a delivery (o105)
def _clock(text, what):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", text or "")
    if not m or int(m.group(1)) > 24 or int(m.group(2)) > 59:
        raise desk.Fail(f"{what} is a time, like 12:00")
    return int(m.group(1)) * 60 + int(m.group(2))


def cmd_around(er, argv):
    window, date, frm, to, came = desk.opt(argv, "--window"), desk.opt(argv, "--date"), desk.opt(argv, "--from", "08:00"), desk.opt(argv, "--to", "20:00"), desk.opt(argv, "--came")
    m = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*(?:-|to)\s*(\d{1,2}:\d{2})\s*", window or "")
    if argv or not m:
        raise desk.Fail("kit-errands around --window 12:00-16:00 [--date DATE] [--from 08:00] [--to 20:00] [--came HH:MM]")
    a, b, lo, hi = _clock(m.group(1), "the window"), _clock(m.group(2), "the window"), _clock(frm, "--from"), _clock(to, "--to")
    if not lo <= a < b <= hi:
        raise desk.Fail("the window sits inside the day you give: --from, then the window, then --to")
    d = er.load()
    if not d["errands"]:
        print("No errands to fit around it.")
        return 0
    day = er.day_of(date) if date else kd.now().date()
    hm = lambda n: f"{n // 60:02d}:{n % 60:02d}"  # noqa: E731

    def fits(start, stop):
        if stop - start < 15:
            return set()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            er.cmd_plan(["--date", day.isoformat(), "--from", hm(start), "--to", hm(stop)])
        can = buf.getvalue().split("These wait:")[0]
        return {x["id"] for x in d["errands"] if f"{x['id']} {x['what']}" in can}
    say = lambda ids: "; ".join(f"{x['id']} {x['what']} ({x['place']})" for x in d["errands"] if x["id"] in ids) or "nothing fits"  # noqa: E731
    before, after = fits(lo, a), fits(b, hi)
    mid = _clock(came, "--came") if came else (a + b) // 2
    if not a <= mid <= b:
        raise desk.Fail("--came is a time inside the window")
    early = fits(mid, hi) - before
    print(f"A delivery between {hm(a)} and {hm(b)}, {day:%a} {kd.fmt(day)}. Someone has to be home until it comes.")
    print(f"Either way, before the window opens ({hm(lo)} to {hm(a)}): {say(before)}")
    print(f"If it comes late, after {hm(b)}: {say(after - before)}")
    print(f"If it has come by {hm(mid)}, from then: {say(early)}")
    never = [x for x in d["errands"] if x["id"] not in before | after | early]
    need = [x for x in d["errands"] if x.get("by") and x["by"] <= day.isoformat() and x["id"] not in before | after]
    if never:
        print("Fits neither way that day: " + "; ".join(f"{x['id']} {x['what']} ({x['place']})" + (" NEEDED BY THEN" if x in need else "") for x in never))
    only_early = early - after
    if only_early:
        print(f"{desk.plural(len(only_early), 'errand')} can only be done if it comes early: don't count on " + ("it." if len(only_early) == 1 else "them."))
    for x in need:
        if x not in never:
            print(f"NEEDED THAT DAY AND NOT SURE: {x['id']} {x['what']} ({x['place']}) fits only if the delivery has come by {hm(mid)}. Do it the day before, or ask someone to wait in.")
    return 1 if need else 0


# ------------------------------------------------------------------ dinner for who's coming (o112)
def cmd_guests(meals, argv):
    serves, on = desk.opt(argv, "--serves"), desk.opt(argv, "--on")
    usage = 'kit-meals guests ["MEAL" --serves 4 [--on DAY] | yes|no|maybe NAME [N] | size "THING" "16 oz" | clear]'
    d = meals.load(bool(argv))
    g = d.setdefault("guests", {"meal": "", "serves": 4, "on": "", "answers": {}, "sizes": {}})
    if argv[:1] == ["clear"] and len(argv) == 1:
        g.update(meal="", on="", answers={})
    elif argv[:1] and argv[0] in ("yes", "no", "maybe") and len(argv) in (2, 3):
        n = int(desk.number(argv[2], "how many", 1, 40, True)) if len(argv) == 3 else 1
        g["answers"][" ".join(argv[1].split())[:40]] = {"says": argv[0], "n": n}
    elif argv[:1] == ["size"] and len(argv) == 3:
        row = meals.need(argv[2] + " x")
        if row["n"] is None:
            raise desk.Fail('a size is an amount: "16 oz", "1 lb", "12"')
        g["sizes"][re.sub(r"(?<=[a-z]{3})(?<!s)s$", "", " ".join(argv[1].lower().split()))] = {"n": row["n"], "unit": row["unit"]}
    elif len(argv) == 1 and serves:
        m = desk.find(d["meals"], argv[0], "meal")
        g.update(meal=m["name"], serves=int(desk.number(serves, "--serves", 1, 200, True)), on=desk.day_of(on).isoformat() if on else g["on"])
    elif argv:
        raise desk.Fail(usage)
    if argv:
        desk.save(meals.DATA, d, meals.PROG)
    m = next((m for m in d["meals"] if m["name"] == g["meal"]), None)
    if not m:
        print(f'No dinner set. A meal you make (kit-meals known), and how many its amounts serve: kit-meals guests "MEAL" --serves 4 --on DAY\n{usage}')
        return 0
    yes = sum(a["n"] for a in g["answers"].values() if a["says"] == "yes")
    maybe = sum(a["n"] for a in g["answers"].values() if a["says"] == "maybe")
    names = lambda says: ", ".join(k + (f" ({a['n']})" if a["n"] > 1 else "") for k, a in sorted(g["answers"].items()) if a["says"] == says) or "nobody yet"  # noqa: E731
    print(f"{m['name']}" + (f", {_f(g['on'])}" if g["on"] else "") + f": coming: {names('yes')}; maybe: {names('maybe')}; not coming: {names('no')}.")
    people = yes + 1                                     # and you
    print(f"For {people} with you" + (f" (up to {people + maybe} if the maybes come)" if maybe else "") + f"; the meal as written serves {g['serves']}:")
    for n in m["needs"]:
        if n["n"] is None:
            print(f"  [ ] {n['thing']}")
            continue
        want, top = n["n"] * people / g["serves"], n["n"] * (people + maybe) / g["serves"]
        size = g["sizes"].get(re.sub(r"(?<=[a-z]{3})(?<!s)s$", "", n["thing"].lower()))
        u = n["unit"]
        unit = lambda v: "" if not u else " " + (u if v <= 1 or u in ("lb", "oz", "g", "kg", "tbsp", "tsp") else u + ("es" if u in ("bunch", "box") else "s"))  # noqa: E731
        if size and size["unit"] == u:
            packs, more = math.ceil(want / size["n"] - 1e-9), math.ceil(top / size["n"] - 1e-9)
            print(f"  [ ] {n['thing']}: {packs} of the {size['n']:g}{unit(size['n'])} size ({want:g}{unit(want)} needed)" + (f"; {more} if the maybes come" if more != packs else ""))
        else:
            whole = u in ("", "can", "jar", "bag", "bunch", "box", "pack")
            num = lambda v: math.ceil(v - 1e-9) if whole else round(v, 2)  # noqa: E731
            print(f"  [ ] {n['thing']}: {num(want):g}{unit(num(want))}" + (f"; {num(top):g} if the maybes come" if num(top) != num(want) else "")
                  + ("" if whole else f"  (the size the store sells: kit-meals guests size \"{n['thing']}\" \"16 oz\")"))
    waiting = "" if g["answers"] else " Nobody has answered yet: kit-meals guests yes NAME [N]."
    print(f"The list moves as people answer.{waiting}")
    return 0


# ------------------------------------------------------------------ papers for the trip (n58)
PAPERS = ("document", "license", "passport", "card", "id", "registration", "insurance", "membership", "visa", "permit", "certification")


def cmd_trip(ex, argv):
    back, leave, margin = desk.opt(argv, "--back"), desk.opt(argv, "--leave"), desk.opt(argv, "--margin", "0")
    if argv or not back:
        raise desk.Fail("kit-expiry trip --back DATE [--leave DATE] [--margin MONTHS]   (--margin 6: some borders ask that a passport be good for six months after you leave)")
    home = desk.day_of(back)
    out = desk.day_of(leave) if leave else kd.today()
    if home < out:
        raise desk.Fail("--back is before you leave")
    months = int(desk.number(margin, "--margin", 0, 12, True))
    need = home + dt.timedelta(days=round(months * 30.44))
    bad = soon = 0
    seen = []
    for item in ex.load().get("items", []):
        kind = (item.get("kind") or "").lower()
        name = item["name"]
        if item.get("check") or kind in ("token", "login", "key", "domain", "cert", "certificate") or item.get("side") == "work":
            continue
        if not (kind in PAPERS or re.search(r"(?i)passport|licen[sc]e|\bcard\b|\bid\b|registration|insurance|visa|permit|global entry|precheck", name)):
            continue
        if not item.get("expires"):
            seen.append(f"  {name}: NO DATE WRITTEN DOWN (kit-expiry set \"{name}\" DATE)")
            bad += 1
            continue
        d = dt.date.fromisoformat(item["expires"])
        passport = bool(re.search(r"(?i)passport", name))
        limit = need if passport else home
        if d < out:
            seen.append(f"  {name}: ALREADY RUN OUT ({kd.fmt(d)})")
            bad += 1
        elif d < limit:
            seen.append(f"  {name}: RUNS OUT {kd.fmt(d)}, " + ("while you're away" if d <= home else f"inside the {months} months a border can ask for after {kd.fmt(home)}") + (f": {item['renew']}" if item.get("renew") else ""))
            bad += 1
        elif (d - home).days <= 30:
            seen.append(f"  {name}: good until {kd.fmt(d)}, {desk.plural((d - home).days, 'day')} after you're back")
            soon += 1
        else:
            seen.append(f"  {name}: good until {kd.fmt(d)}")
    print(f"Away {kd.fmt(out)} to {kd.fmt(home)}" + (f", with {months} months' margin on a passport" if months else "") + ":")
    print("\n".join(seen) if seen else "  No license, passport, or card is on your list yet: kit-expiry add \"Passport\" --kind document --date 2031-05-12")
    if seen:
        print(f"{desk.plural(len(seen), 'paper')} checked; " + (f"{bad} to renew or look up before you go." if bad else "all good on the day you return.") + (f" {soon} run out within a month of it." if soon else ""))
    return 1 if bad else 0
