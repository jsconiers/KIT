"""kit_housemore: small additions to the house on paper (1.9.7), each a subcommand of kit-household. They keep to its rules: private, in
household/ in Kit's folder, no codes or passwords, and never in a brief, a text, or a chat.

  repair     ready for a repair visit: what to clear and by when, and a short page for the visitor
  finish     which paint was it: the color, finish, or fixture in each room, and when it went in
  room       a furnished room, handed over: what's in it, its shape at the start, and the list for giving it back
  ready      when can we use the room: drying, airing, and cleaning counted in, from the times you give
  storm      before a storm: a list for this house, in order, from what you own
  seller     what the last owner knew: questions to ask before closing, with the answers going to the house pages
  manual     one drawer of manuals: the manual and the warranty beside what you own, and a missing serial number flagged
  leaving    leaving the house for a week: the order of things on the way out and back, timed from the flight
  turn       whose turn is it: shared jobs by who did each last; no score is kept beyond that
  album      where the photo came from: a scan with its album, page, and caption, and two names for one face until someone settles it

Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_desk as desk


def _rows(d, key):
    return d.setdefault(key, [])


def _new(d, key):
    return max([r["id"] for r in d.get(key, [])] + [d.get(key + "_last", 0)]) + 1


def _add(d, key, row):
    row["id"] = d[key + "_last"] = _new(d, key)
    _rows(d, key).append(row)
    return row


def _one(rows, n, what):
    r = next((r for r in rows if str(r["id"]) == str(n).lstrip("#")), None)
    if not r:
        raise desk.Fail(f"no {what} {n}")
    return r


def _f(iso):
    return kd.fmt(dt.date.fromisoformat(iso))


def _span(text, what):
    """Minutes in "4h", "90m", "2d", "1h30"."""
    m = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)\s*d(?:ays?)?)?\s*(?:(\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*(?:(\d+)\s*m(?:in(?:utes?)?)?)?\s*", (text or "").lower())
    if not m or not any(m.groups()):
        raise desk.Fail(f"{what} is a length of time like 4h, 90m, or 2d, not {text!r}")
    return int(float(m.group(1) or 0) * 1440 + float(m.group(2) or 0) * 60 + int(m.group(3) or 0))


def _when(text, what):
    m = re.fullmatch(r"\s*(?:(\d{4}-\d{2}-\d{2})[ T])?(\d{1,2}):(\d{2})\s*", text or "")
    if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
        raise desk.Fail(f'{what} is a time, like 14:30, or a day and a time, "2026-12-20 07:15"')
    day = dt.date.fromisoformat(m.group(1)) if m.group(1) else kd.today()
    return dt.datetime.combine(day, dt.time(int(m.group(2)), int(m.group(3))))


def _at(t):
    return f"{t:%a} {kd.fmt(t.date())} {t:%H:%M}"


# ------------------------------------------------------------------ ready for the repair visit (o30)
def cmd_repair(hh, argv):
    on, time, who, where = desk.opt(argv, "--on"), desk.opt(argv, "--time", ""), desk.opt(argv, "--who", ""), desk.opt(argv, "--where", "")
    clear, tell, pr = desk.many(argv, "--clear"), desk.many(argv, "--tell"), desk.flag(argv, "--print")
    usage = 'kit-household repair "WHAT\'S BEING FIXED" --on DAY [--time "8-12"] [--who "the plumber"] [--where "under the kitchen sink"] [--clear "the cabinet; the hall"]... [--tell "..."]... | repair [N] [--print] | repair done N'
    d = hh.load(bool(argv) and not pr)
    rows = _rows(d, "repairs")
    if argv[:1] == ["done"] and len(argv) == 2:
        r = _one(rows, argv[1], "repair visit")
        r["done"] = kd.today().isoformat()
        hh.save(d)
        print(f"Done: {r['what']}.")
        return 0
    if argv and not argv[0].isdigit():
        if len(argv) != 1 or not on:
            raise desk.Fail(usage)
        desk.no_secret(argv[0], where, *clear, *tell)
        r = _add(d, "repairs", {"what": " ".join(argv[0].split())[:120], "on": desk.day_of(on).isoformat(), "time": time[:40], "who": who[:60], "where": where[:120],
                                "clear": [x.strip()[:100] for c in clear for x in c.split(";") if x.strip()], "tell": [t.strip()[:200] for t in tell if t.strip()], "done": ""})
        hh.save(d)
        argv = [str(r["id"])]
    live = [r for r in rows if not r["done"]]
    if not argv:
        for r in sorted(live, key=lambda r: r["on"]):
            print(f"{r['id']}. {_f(r['on'])}{' ' + r['time'] if r['time'] else ''}: {r['what']}" + (f" ({r['who']})" if r["who"] else "") + (f"; {desk.plural(len(r['clear']), 'thing')} to clear" if r["clear"] else ""))
        if not live:
            print(f"No repair visit coming. {usage}")
        return 0
    if len(argv) != 1:
        raise desk.Fail(usage)
    r = _one(rows, argv[0], "repair visit")
    day = dt.date.fromisoformat(r["on"])
    words = (r["what"] + " " + r["where"]).lower()
    shut = [s for s in d["shutoffs"] if re.search(r"(?<!\w)" + re.escape(s["name"].lower()) + r"(?!\w)", words) or (s["name"].lower() == "water" and re.search(r"sink|pipe|leak|toilet|faucet|plumb|heater|dishwasher|washer", words))
            or (s["name"].lower() == "gas" and re.search(r"\b(?:furnace|stove|range|gas|boiler)s?\b", words)) or (s["name"].lower() == "power" and re.search(r"outlet|panel|electric|wiring|light|breaker", words))]
    if pr:
        body = f"<p><strong>{desk.esc(r['what'])}</strong>" + (f", {desk.esc(r['where'])}" if r["where"] else "") + "</p>"
        if r["tell"]:
            body += "<h2>What we've noticed</h2><ul>" + "".join(f"<li>{desk.esc(t)}</li>" for t in r["tell"]) + "</ul>"
        if shut:
            body += "<h2>Where it shuts off</h2><ul>" + "".join(f"<li><strong>{desk.esc(s['name'].capitalize())}</strong>: {desk.esc(s['where'])}"
                                                                + (f". {desk.esc(s['how'])}" if s.get("how") else "") + (f" You'll need {desk.esc(s['tool'])}." if s.get("tool") else "") + "</li>" for s in shut) + "</ul>"
        body += "<p>Please tell us what you found and what you did before you go.</p>"
        return hh.out(f"repair-{r['id']}.html", f"For the visit on {kd.fmt(day)}", body)
    print(f"{r['what']}: {day:%a} {kd.fmt(day)}{' ' + r['time'] if r['time'] else ''}" + (f", {r['who']}" if r["who"] else "") + (f", {r['where']}" if r["where"] else ""))
    eve = day - dt.timedelta(days=1)
    for c in r["clear"]:
        print(f"  Clear {c} by the evening of {eve:%a} {kd.fmt(eve)}")
    if not r["clear"]:
        print("  Nothing to clear noted: what's in the way? --clear \"the cabinet under the sink\"")
    for s in shut:
        print(f"  The {s['name']} shuts off {s['where']}" + (f" ({s['how']})" if s.get("how") else ""))
    if not shut and not d["shutoffs"]:
        print("  No shutoff is written down yet (kit-household shutoff water \"WHERE\").")
    print(f"  A page for the visitor: kit-household repair {r['id']} --print")
    return 0


# ------------------------------------------------------------------ which paint was it? (o108)
def cmd_finish(hh, argv):
    on, frm, code = desk.opt(argv, "--on", ""), desk.opt(argv, "--from", ""), desk.opt(argv, "--code", "")
    more = {k: " ".join(v.split())[:60] for k, v in ((k, desk.opt(argv, "--" + k)) for k in ("sheen", "formula", "batch")) if v}      # 1.10.2: what a can is matched by
    d = hh.load(bool(argv))
    rows = _rows(d, "finishes")
    if argv[:1] == ["remove"] and len(argv) == 2:
        rows.remove(_one(rows, argv[1], "finish"))
        hh.save(d)
        return 0
    if len(argv) != 3:
        raise desk.Fail('kit-household finish "ROOM" "WHAT" "WHICH" [--code "SW 7008"] [--sheen eggshell] [--formula F] [--batch B] [--on WHEN] [--from "the store"] | finish remove N   (finish "Hall" "walls" "Alabaster, eggshell")')
    desk.no_secret(*argv)
    room, what = " ".join(argv[0].split())[:60], " ".join(argv[1].split())[:60]
    old = next((r for r in rows if (r["room"].lower(), r["what"].lower()) == (room.lower(), what.lower()) and not r.get("until")), None)
    if old:
        old["until"] = on or kd.today().isoformat()[:7]
    r = _add(d, "finishes", {"room": room, "what": what, "which": " ".join(argv[2].split())[:120], "code": code[:40], "on": on[:20], "from": frm[:60], "until": "", **more})
    hh.save(d)
    print(f"{r['id']}. {room}, {what}: {r['which']}" + (f" ({code})" if code else "") + (f", {on}" if on else "") + (f". Before that: {old['which']}" if old else "") + ".")
    return 0


def cmd_finishes(hh, argv):
    import kit_houserooms                                  # by any name the room has had (1.10)
    want, d = " ".join(argv).lower(), hh.load()
    rows = [r for r in _rows(d, "finishes") if kit_houserooms.fits(d, want, r["room"])]
    if not rows:
        print('Nothing written down yet: kit-household finish "Hall" "walls" "Alabaster, eggshell" --code "SW 7008" --on 2024-05')
        return 0
    room = None
    for r in sorted(rows, key=lambda r: (r["room"].lower(), r["what"].lower(), bool(r["until"]), r["id"])):
        if r["room"] != room:
            room = r["room"]
            print(room)
        print(f"  {r['id']}. {r['what']}: {r['which']}" + (f" ({r['code']})" if r["code"] else "") + (f", {r['on']}" if r["on"] else ", no date") + (f", from {r['from']}" if r["from"] else "")
              + (f"  (until {r['until']})" if r["until"] else ""))
    return 0


# ------------------------------------------------------------------ a furnished room, handed over (o110)
def cmd_room(hh, argv):
    to, frm, until, shape, photo, pr = desk.opt(argv, "--to"), desk.opt(argv, "--from"), desk.opt(argv, "--until"), desk.opt(argv, "--shape", ""), desk.opt(argv, "--photo"), desk.flag(argv, "--print")
    usage = ('kit-household room "NAME" [--to WHO] [--from DAY] [--until DAY] | room "NAME" has "THING" [--shape "a scratch on the left arm"] [--photo FILE] '
             '| room "NAME" back [N same|"WHAT CHANGED"] | room "NAME" [--print]')
    d = hh.load(len(argv) > 1 or any((to, frm, until)))
    rooms = d.setdefault("rooms", {})
    if not argv:
        for name, r in rooms.items():
            print(f"{name}: {desk.plural(len(r['things']), 'thing')}" + (f", with {r['to']}" if r["to"] else "") + (f" until {_f(r['until'])}" if r["until"] else ""))
        if not rooms:
            print(f"No room handed over. {usage}")
        return 0
    name = next((k for k in rooms if k.lower() == " ".join(argv[0].split()).lower()), " ".join(argv[0].split())[:60])
    rest = argv[1:]
    if name not in rooms and (rest[:1] == ["back"] or (not rest and not any((to, frm, until)))):
        raise desk.Fail(f'no room {name!r} yet: kit-household room "{name}" has "THING" --shape "..."')
    r = rooms.setdefault(name, {"to": "", "from": "", "until": "", "things": [], "last": 0})
    if to:
        r["to"] = " ".join(to.split())[:60]
    if frm:
        r["from"] = desk.day_of(frm).isoformat()
    if until:
        r["until"] = desk.day_of(until).isoformat()
    if rest[:1] == ["has"] and len(rest) == 2:
        desk.no_secret(rest[1], shape)
        r["last"] += 1
        r["things"].append({"id": r["last"], "thing": " ".join(rest[1].split())[:120], "shape": " ".join(shape.split())[:200], "photo": hh.keep(photo, f"room-{name}-{rest[1]}") if photo else "", "back": ""})
    elif rest[:1] == ["back"] and len(rest) == 3:
        x = _one(r["things"], rest[1], "thing in that room")
        x["back"] = "same" if rest[2].strip().lower() == "same" else " ".join(rest[2].split())[:200]
    elif rest and rest != ["back"]:
        raise desk.Fail(usage)
    if len(argv) > 1 or any((to, frm, until)):
        hh.save(d)
    back = rest[:1] == ["back"]
    if pr:
        body = "<p>" + desk.esc(f"{name}" + (f", with {r['to']}" if r["to"] else "") + (f", from {_f(r['from'])}" if r["from"] else "") + (f" to {_f(r['until'])}" if r["until"] else "")) + "</p><table><thead><tr><th>What's in it</th><th>Its shape at the start</th><th>When it's given back</th></tr></thead><tbody>"
        body += "".join(f"<tr><td>{desk.esc(x['thing'])}</td><td>{desk.esc(x['shape'] or 'not noted')}</td><td>{desk.esc(x['back']) or '&#9744;'}</td></tr>" for x in r["things"]) + "</tbody></table>"
        body += "<p>Signed at the start: ____________________ &nbsp; and at the end: ____________________</p>"
        return hh.out(f"room-{kd.slug(name)}.html", f"{name}: what's in it", body)
    print(f"{name}" + (f", with {r['to']}" if r["to"] else "") + (f", from {_f(r['from'])}" if r["from"] else "") + (f" until {_f(r['until'])}" if r["until"] else "") + ":")
    changed = 0
    for x in r["things"]:
        changed += x["back"] not in ("", "same")
        print(f"  {x['id']}. {x['thing']}: " + (x["shape"] or "ITS SHAPE AT THE START ISN'T NOTED") + (" (photo kept)" if x["photo"] else "")
              + (f"  -> back: {x['back']}" if x["back"] else "  -> to look at when it's given back" if back else ""))
    todo = sum(1 for x in r["things"] if not x["back"])
    bare = sum(1 for x in r["things"] if not x["shape"])
    print(f"{desk.plural(len(r['things']), 'thing')}" + (f"; {bare} with no shape noted, which is the one that gets argued about" if bare else "")
          + (f"; {todo} still to look at, {changed} came back changed" if back or changed else "") + ".")
    return 1 if changed or (back and todo) else 0


# ------------------------------------------------------------------ when can we use the room? (o113)
def cmd_ready(hh, argv):
    done, on, steps = desk.opt(argv, "--done"), desk.opt(argv, "--on"), desk.many(argv, "--step")
    if len(argv) != 1 or not done or not steps:
        raise desk.Fail('kit-household ready "ROOM" --done 14:30 [--on DAY] --step "dry 4h" --step "second coat 2h" --step "air 24h" --step "clean 1h"')
    t = _when(done, "--done")
    if on:
        t = dt.datetime.combine(desk.day_of(on), t.time())
    print(f"{argv[0]}: the work stops {_at(t)}.")
    for s in steps:
        m = re.fullmatch(r"\s*(.+?)\s+(\d[\d.\s]*[dhm]\w*(?:\s*\d+\s*m\w*)?)\s*", s)
        if not m:
            raise desk.Fail(f'--step is what and how long, like "dry 4h", not {s!r}')
        mins = _span(m.group(2), "a step's length")
        end = t + dt.timedelta(minutes=mins)
        print(f"  {m.group(1)}: {_at(t)} to {_at(end)}")
        t = end
    night = t.hour >= 22 or t.hour < 6
    print(f"You can use it from {_at(t)}" + (": that's the middle of the night, so the next morning in practice." if night else "."))
    return 0


# ------------------------------------------------------------------ before a storm (n52)
STORM = ("charge", "fill", "bring", "photograph", "check", "other")
SAY = {"charge": "Charge", "fill": "Fill", "bring": "Bring in", "photograph": "Photograph", "check": "Check on", "other": "And"}
POWERED = re.compile(r"(?i)\b(phone|laptop|tablet|power ?bank|flashlight|lantern|radio|battery|batteries|generator|drill|vacuum|headlamp|camera|speaker|ups|inverter|jump ?starter)\b")
OUTSIDE = re.compile(r"(?i)\b(patio|porch|deck|yard|garden|outside|outdoor|balcony|driveway|lawn|shed)\b")


def cmd_storm(hh, argv):
    pr = desk.flag(argv, "--print")
    d = hh.load(bool(argv))
    rows = _rows(d, "storm")
    if argv[:1] == ["add"] and len(argv) == 3 and argv[1] in STORM:
        desk.no_secret(argv[2])
        _add(d, "storm", {"kind": argv[1], "what": " ".join(argv[2].split())[:160]})
        hh.save(d)
    elif argv[:1] == ["remove"] and len(argv) == 2:
        rows.remove(_one(rows, argv[1], "line"))
        hh.save(d)
    elif argv:
        raise desk.Fail('kit-household storm [add charge|fill|bring|photograph|check|other "WHAT" | remove N] [--print]')
    own = {"charge": [x["thing"] for x in d["things"] if POWERED.search(x["thing"])], "bring": [x["thing"] for x in d["things"] if OUTSIDE.search(x["room"])]}
    no_photo = [x for x in d["things"] if not x["photos"]]
    out = []
    for kind in STORM:
        mine = [(f"{r['id']}. ", r["what"]) for r in rows if r["kind"] == kind] + [("", t + " (from what you own)") for t in own.get(kind, []) if not any(t.lower() in r["what"].lower() for r in rows if r["kind"] == kind)]
        if kind == "photograph" and no_photo:
            mine.append(("", f"the {desk.plural(len(no_photo), 'thing')} in your inventory with no photo, a room at a time (kit-household inventory)"))
        out += [(SAY[kind], pre, what) for pre, what in mine]
    shut = [(s["name"], s["where"]) for s in d["shutoffs"]]
    if not out and not shut:
        print('Nothing to go on yet. What you own (kit-household own) fills some of it; add the rest: kit-household storm add fill "the car\'s tank" | add check "Mrs. Lee next door"')
        return 0
    if pr:
        body = "<ol>" + "".join(f"<li><strong>{desk.esc(say)}</strong> {desk.esc(what)}</li>" for say, _p, what in out) + "</ol>"
        if shut:
            body += "<h2>If it comes to it, where things shut off</h2><ul>" + "".join(f"<li><strong>{desk.esc(n.capitalize())}</strong>: {desk.esc(w)}</li>" for n, w in shut) + "</ul>"
        return hh.out("storm.html", "Before a storm", body)
    for i, (say, pre, what) in enumerate(out, 1):
        print(f"{i:>2}. {say} {what}" + (f"  [{pre.strip('. ')}]" if pre else ""))
    for n, w in shut:
        print(f"    If it comes to it, the {n} shuts off {w}")
    lack = [SAY[k].lower() for k in ("fill", "check") if not any(r["kind"] == k for r in rows)]
    print(f"{desk.plural(len(out), 'thing')}, in the order to do them." + (f" Nothing yet to {' or '.join(lack)}: those are yours to add." if lack else ""))
    return 0


# ------------------------------------------------------------------ what the last owner knew (n53)
ASK = ("Where does the water shut off, and does the valve turn?", "Where does the gas shut off?", "Which breaker is which, and is anything on an odd circuit?",
       "Is there a switch that seems to do nothing? What is it for?", "Who did the roof, and when? Is there a warranty that passes to us?",
       "Who do you call for the plumbing, the heat and air, and the electric?", "Where is the sewer cleanout, or the septic tank and its lid?",
       "What are the paint colors, and is there any left?", "What still has a warranty, and where are the papers?", "When were the filters last changed, and what size are they?",
       "Has water ever come in anywhere? Where, and what was done?", "What does the house do in winter, or in a hard rain, that we should know?", "Which days are trash and recycling?",
       "Where are the property corners?")


def cmd_seller(hh, argv):
    shut, pr = desk.opt(argv, "--shutoff"), desk.flag(argv, "--print")
    d = hh.load(bool(argv))
    rows = _rows(d, "seller")
    if not rows:                                      # the questions most houses need asked, to start from
        for q in ASK:
            rows.append({"id": len(rows) + 1, "q": q, "a": "", "on": ""})
        d["seller_last"] = len(rows)
    if argv[:1] == ["ask"] and len(argv) == 2:
        _add(d, "seller", {"q": " ".join(argv[1].split())[:240], "a": "", "on": ""})
        hh.save(d)
    elif argv[:1] == ["answer"] and len(argv) == 3:
        r = _one(rows, argv[1], "question")
        desk.no_secret(argv[2])
        r["a"], r["on"] = " ".join(argv[2].split())[:500], kd.today().isoformat()
        if shut:
            old = next((s for s in d["shutoffs"] if s["name"].lower() == shut.lower()), None)
            if old:
                old["where"] = r["a"][:200]
            else:
                d["shutoffs"].append({"name": shut.lower()[:30], "where": r["a"][:200], "how": "", "tool": "", "photos": [], "checked": ""})
        hh.save(d)
        print(f"{r['id']}. {r['q']}\n     {r['a']}" + (f"\n     Written to the {shut.lower()} shutoff too: check it yourself (kit-household shutoff checked {shut.lower()})." if shut else ""))
        return 0
    elif argv[:1] == ["drop"] and len(argv) == 2:
        rows.remove(_one(rows, argv[1], "question"))
        hh.save(d)
    elif argv:
        raise desk.Fail('kit-household seller [ask "QUESTION" | answer N "WHAT THEY SAID" [--shutoff water|gas|power] | drop N] [--print]')
    if pr:
        body = "<ol>" + "".join(f"<li>{desk.esc(r['q'])}<br>" + (f"<em>{desk.esc(r['a'])}</em>" if r["a"] else "______________________________________________") + "</li>" for r in rows) + "</ol>"
        return hh.out("seller.html", "Before closing: what the last owner knows", body)
    todo = [r for r in rows if not r["a"]]
    for r in rows:
        print(f"{r['id']}. {r['q']}" + (f"\n     {r['a']}" if r["a"] else ""))
    print(f"{desk.plural(len(rows), 'question')}, {len(todo)} still to ask. They leave with the keys: ask before closing. A page to take: kit-household seller --print")
    return 1 if todo else 0


# ------------------------------------------------------------------ one drawer of manuals (n54)
def cmd_manual(hh, argv):
    file, where, link, until, terms = desk.opt(argv, "--file"), desk.opt(argv, "--where", ""), desk.opt(argv, "--link", ""), desk.opt(argv, "--warranty-until"), desk.opt(argv, "--warranty", "")
    if len(argv) != 1 or not any((file, where, link, until, terms)):
        raise desk.Fail('kit-household manual N|"THING" [--file MANUAL.pdf | --where "the kitchen drawer" | --link URL] [--warranty-until DAY] [--warranty "5 years on the compressor"]')
    d = hh.load(True)
    x = next((x for x in d["things"] if str(x["id"]) == argv[0]), None) or desk.find(d["things"], argv[0], "thing you own", "thing")
    desk.no_secret(where, terms)
    if link and not re.match(r"https?://\S+$", link):
        raise desk.Fail("--link is a web address")
    m = x.setdefault("manual", {"file": "", "where": "", "link": "", "until": "", "terms": ""})
    if file:
        m["file"] = hh.keep(file, f"manual-{x['thing']}")
    m["where"], m["link"], m["terms"] = where[:120] or m["where"], link[:300] or m["link"], terms[:200] or m["terms"]
    if until:
        m["until"] = desk.day_of(until).isoformat()
    hh.save(d)
    print(_manual_line(x))
    return 0


def _manual_line(x):
    m = x.get("manual") or {}
    t = kd.today()
    has = m.get("file") and "kept" or m.get("where") or m.get("link")
    war = ""
    if m.get("until"):
        left = (dt.date.fromisoformat(m["until"]) - t).days
        war = f"; warranty to {_f(m['until'])}" + (f" ({left} days left)" if 0 <= left <= 90 else " (OVER)" if left < 0 else "") + (f": {m['terms']}" if m.get("terms") else "")
    elif m.get("terms"):
        war = f"; warranty: {m['terms']}"
    need = (m.get("until") or m.get("terms") or x["maker"]) and not x["serial"]
    return f"{x['id']}. {x['thing']} ({x['room']})" + (f", {x['maker']}" if x["maker"] else "") + ": manual " + (has if has else "NOT KEPT") + war + ("; NO SERIAL NUMBER: a warranty claim asks for it" if need else "")


def cmd_manuals(hh, argv):
    want = " ".join(argv).lower()
    rows = [x for x in hh.load()["things"] if want in x["room"].lower() or want in x["thing"].lower()]
    if not rows:
        print('Nothing in the inventory yet: kit-household own "THING" --room ROOM --maker M --serial S')
        return 0
    bare = serial = 0
    for x in sorted(rows, key=lambda x: (x["room"].lower(), x["thing"].lower())):
        line = _manual_line(x)
        bare += "NOT KEPT" in line
        serial += "NO SERIAL NUMBER" in line
        print(line)
    print(f"{desk.plural(len(rows), 'thing')}: {bare} with no manual kept, {serial} with a maker or a warranty and no serial number.")
    return 1 if serial else 0


# ------------------------------------------------------------------ leaving the house for a week (n55)
def cmd_leaving(hh, argv):
    flight, back, drive, pr = desk.opt(argv, "--flight"), desk.opt(argv, "--back"), desk.opt(argv, "--airport-minutes", "120"), desk.flag(argv, "--print")
    before, after, me = desk.opt(argv, "--before"), desk.opt(argv, "--after"), desk.flag(argv, "--me")
    usage = ('kit-household leaving --flight "2026-12-20 07:15" [--back "2026-12-27 18:40"] [--airport-minutes 120] [--print] '
             '| leaving add out|back "WHAT" --before 2d | --after 1h [--me] | leaving remove N')
    d = hh.load(bool(argv))
    rows = _rows(d, "leaving")
    if argv[:1] == ["add"] and len(argv) == 3 and argv[1] in ("out", "back") and bool(before) != bool(after):
        desk.no_secret(argv[2])
        _add(d, "leaving", {"way": argv[1], "what": " ".join(argv[2].split())[:160], "mins": -_span(before, "--before") if before else _span(after, "--after"), "me": me})
        hh.save(d)
    elif argv[:1] == ["remove"] and len(argv) == 2:
        rows.remove(_one(rows, argv[1], "step"))
        hh.save(d)
    elif argv:
        raise desk.Fail(usage)
    if not rows:
        print("No steps yet. In the order you'd do them, each timed from the flight:\n  kit-household leaving add out \"Stop the mail\" --before 3d --me\n  kit-household leaving add out \"Take out the trash\" --before 3h\n"
              "  kit-household leaving add back \"Turn the water heater back up\" --after 1h")
        return 0
    if not flight:
        for way, label in (("out", "On the way out"), ("back", "On the way back")):
            mine = sorted((r for r in rows if r["way"] == way), key=lambda r: r["mins"])
            if mine:
                print(label + ":")
            for r in mine:
                n = abs(r["mins"])
                gap = f"{n // 1440}d" if n >= 1440 and not n % 1440 else f"{n // 60}h" if n >= 60 and not n % 60 else f"{n}m"
                print(f"  {r['id']}. {r['what']}: {gap} {('before you fly' if way == 'out' else 'before you land') if r['mins'] < 0 else 'after ' + ('you leave' if way == 'out' else 'you land')}" + (" (only you)" if r["me"] else ""))
        print('With the flight, each gets its day and time: kit-household leaving --flight "2026-12-20 07:15" --back "2026-12-27 18:40"')
        return 0
    out_t = _when(flight, "--flight")
    leave = out_t - dt.timedelta(minutes=desk.number(drive, "--airport-minutes", 0, 600))
    lines = [(out_t + dt.timedelta(minutes=r["mins"]), r) for r in rows if r["way"] == "out"]
    late = [r for t_, r in lines if t_ > leave and r["mins"] < 0]
    lines.append((leave, {"what": "Leave for the airport", "me": False, "id": 0}))
    lines.append((out_t, {"what": "The flight out", "me": False, "id": 0}))
    if back:
        back_t = _when(back, "--back")
        if back_t <= out_t:
            raise desk.Fail("--back is before the flight out")
        lines.append((back_t, {"what": "You land", "me": False, "id": 0}))
        lines += [(back_t + dt.timedelta(minutes=r["mins"]), r) for r in rows if r["way"] == "back"]
    lines.sort(key=lambda x: (x[0], x[1]["id"] == 0))
    only = sum(1 for _t, r in lines if r["me"])
    if pr:
        body = "<table><thead><tr><th>When</th><th>What</th><th>Who</th></tr></thead><tbody>" + "".join(
            f"<tr><td>{desk.esc(_at(t_))}</td><td>{desk.esc(r['what'])}</td><td>{'only you' if r['me'] else ''}</td></tr>" for t_, r in lines) + "</tbody></table>"
        return hh.out("leaving.html", "Leaving the house", body)
    for t_, r in lines:
        print(f"  {_at(t_)}  {r['what']}" + ("  (only you)" if r["me"] else ""))
    if not back and any(r["way"] == "back" for r in rows):
        print("The steps for the way back need --back, the day and time you land.")
    for r in late:
        print(f"TOO LATE AS WRITTEN: \"{r['what']}\" falls after you've left for the airport.")
    print(f"{desk.plural(len(lines), 'line')}; {only} only you can do, so those can't be left for whoever's watching the house.")
    return 1 if late else 0


# ------------------------------------------------------------------ whose turn is it? (n57)
def cmd_turn(hh, argv):
    between, on = desk.opt(argv, "--between"), desk.opt(argv, "--on")
    usage = 'kit-household turn "JOB" --between "A, B" | turn did "JOB" WHO [--on DAY] | turn remove "JOB" | turns'
    d = hh.load(True)
    jobs = d.setdefault("turns", {})
    def find(name):
        n = " ".join(name.lower().split())
        for test in (lambda k: k.lower() == n, lambda k: k.lower().startswith(n), lambda k: n in k.lower()):
            hits = [k for k in jobs if test(k)]
            if len(hits) == 1:
                return hits[0]
            if hits:
                raise desk.Fail(f"{name!r} fits more than one job: " + "; ".join(hits))
        return None
    if argv[:1] == ["did"] and len(argv) == 3:
        k = find(argv[1])
        if not k:
            raise desk.Fail(f'no shared job {argv[1]!r} yet: kit-household turn "{argv[1]}" --between "A, B"')
        said, people = argv[2].lower(), jobs[k]["people"]
        fits = [p for p in people if p.lower() == said] or [p for p in people if p.lower().startswith(said)]
        who = fits[0] if fits else None
        if len(set(fits)) > 1:
            raise desk.Fail(f"{argv[2]!r} fits more than one of them: " + ", ".join(fits))
        if not who:
            raise desk.Fail(f"{k} is shared between {' and '.join(jobs[k]['people'])}")
        jobs[k].update(last=who, on=(desk.day_of(on, past=True) if on else kd.today()).isoformat())
    elif argv[:1] == ["remove"] and len(argv) == 2:
        k = find(argv[1])
        if not k:
            raise desk.Fail(f"no shared job {argv[1]!r}")
        del jobs[k]
    elif len(argv) == 1 and between:
        people = [" ".join(p.split())[:30] for p in between.split(",") if p.strip()]
        if len(people) < 2:
            raise desk.Fail('--between names the people who share it: "A, B"')
        k = find(argv[0]) or " ".join(argv[0].split())[:60]
        jobs[k] = dict(jobs.get(k, {"last": "", "on": ""}), people=people)
    else:
        raise desk.Fail(usage)
    hh.save(d)
    return cmd_turns(hh, [])


def cmd_turns(hh, argv):
    jobs = hh.load().get("turns") or {}
    if not jobs:
        print('No shared jobs yet: kit-household turn "Take out the trash" --between "A, B"')
        return 0
    for k, j in sorted(jobs.items()):
        if j["last"]:
            nxt = j["people"][(j["people"].index(j["last"]) + 1) % len(j["people"])] if j["last"] in j["people"] else j["people"][0]
            print(f"{k}: {j['last']} did it last ({_f(j['on'])}), so it's {nxt}'s turn")
        else:
            print(f"{k}: nobody's marked it yet ({' and '.join(j['people'])})")
    print("Only the last time is kept: no tally, and no score.")
    return 0


# ------------------------------------------------------------------ where the photo came from (o111)
def cmd_album(hh, argv):
    album, page, caption, faces, says = desk.opt(argv, "--album"), desk.opt(argv, "--page", ""), desk.opt(argv, "--caption", ""), desk.many(argv, "--face"), desk.opt(argv, "--says", "")
    usage = ('kit-household album add SCAN --album "Grandma\'s green album" [--page 12] [--caption "what\'s written under it"] [--face "left: May or Fay"]... '
             '| album who N "left" "May" [--says WHO] | album [unsettled]')
    d = hh.load(bool(argv) and argv[0] in ("add", "who"))
    rows = _rows(d, "album")
    if argv[:1] == ["add"] and len(argv) == 2 and album:
        fs = []
        for f in faces:
            where, _, names = f.partition(":")
            got = [" ".join(n.split())[:60] for n in re.split(r"\s+or\s+|\s*/\s*", names.strip()) if n.strip()]
            if not got:
                raise desk.Fail('--face is where in the picture, then the name or names: "left: May or Fay"')
            fs.append({"where": " ".join(where.split())[:40], "names": got, "by": ""})
        r = _add(d, "album", {"scan": hh.keep(argv[1], f"album-{album}-{page}"), "album": " ".join(album.split())[:80], "page": page[:20], "caption": " ".join(caption.split())[:300], "faces": fs, "on": kd.today().isoformat()})
        hh.save(d)
        print(_album_line(r))
        return 0
    if argv[:1] == ["who"] and len(argv) == 4:
        r = _one(rows, argv[1], "scan")
        f = next((f for f in r["faces"] if f["where"].lower() == argv[2].lower()), None)
        if not f:
            f = {"where": argv[2][:40], "names": [], "by": ""}
            r["faces"].append(f)
        f["names"], f["by"] = [" ".join(argv[3].split())[:60]], " ".join(says.split())[:60] or "you"
        hh.save(d)
        print(_album_line(r))
        return 0
    if argv not in ([], ["unsettled"]):
        raise desk.Fail(usage)
    show = [r for r in rows if not argv or any(len(f["names"]) > 1 for f in r["faces"])]
    for r in show:
        print(_album_line(r))
    open_ = sum(1 for r in rows for f in r["faces"] if len(f["names"]) > 1)
    print(f"{desk.plural(len(rows), 'scan')} kept, {desk.plural(open_, 'face')} with two names until someone settles it." if rows else f"No scans kept yet. {usage}")
    return 0


def _album_line(r):
    faces = "; ".join(f"{f['where']}: " + (" or ".join(f["names"]) + " (NOT SETTLED)" if len(f["names"]) > 1 else f["names"][0] + (f" (settled by {f['by']})" if f["by"] else "")) for f in r["faces"])
    return f"{r['id']}. {r['album']}" + (f", page {r['page']}" if r["page"] else "") + (f": \"{r['caption']}\"" if r["caption"] else ": no caption") + (f"\n     {faces}" if faces else "") + f"\n     the scan: files/{r['scan']}"
