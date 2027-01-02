"""kit_housekeep: four small records of the house (1.10.2), each a part of kit-household. They're kept with the house's own records
(household/, private: closed to texts and chats, and never in a brief).

  paint, can, touchup    the paint room by room: its finish, formula and batch, where it was touched up, and which cans match it
  damaged                a parcel that came damaged: its notices, photos and letters in order of their days, as one sheet
  bin, bins              storage bins by shelf, and the months each is wanted
  repair N photo         a repair photographed again from the same angle, the earlier photo beside the later one

Every day, label and angle is the one you give. Kit looks at no picture, and says nothing about what one shows.
Standard library only.
"""
import calendar
import hashlib
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
from kit_housemore import _add, _f, _one, _rows

SHEENS = ("semi-gloss", "semigloss", "high-gloss", "eggshell", "satin", "matte", "matt", "flat", "pearl", "gloss")


def _words(text, n=120):
    return " ".join(str(text or "").split())[:n]


def _flat(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _file(path):
    """A file to copy, looked at before anything is kept."""
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


# ------------------------------------------------------------------ paint, room by room (141)
def sheen_of(r):
    """The finish as it's written down: its own field, or the word for one in the paint's name."""
    if r.get("sheen"):
        return _flat(r["sheen"])
    m = re.search(r"(?i)(?<![\w-])(" + "|".join(SHEENS) + r")(?![\w-])", r.get("which") or r.get("name") or "")
    return _flat(m.group(1)) if m else ""


def color_of(r):
    return _flat(re.sub(r"(?i)(?<![\w-])(?:" + "|".join(SHEENS) + r")(?![\w-])", " ", r.get("which") or r.get("name") or ""))


def match(wall, can):
    """(rank, why): 0 the same paint and batch, 1 the same paint, 2 it may be, 3 it isn't; None when nothing ties them together."""
    both = lambda k: wall.get(k) and can.get(k)  # noqa: E731
    same = lambda k: _flat(wall[k]).replace(" ", "") == _flat(can[k]).replace(" ", "")  # noqa: E731 - "SW7008" is "SW 7008"
    name = color_of(wall) == color_of(can) != ""
    if both("code") and not same("code"):
        return (3, "the same name, and another code: not this one") if name else None
    if both("formula") and not same("formula"):
        return (3, "the formula on the can is another one") if name or both("code") else None
    sure = both("code") or both("formula")
    if not sure and not name:
        return None
    a, b = sheen_of(wall), sheen_of(can)
    if a and b and a != b:
        return 3, f"the same color in {b}, and this is {a}: it will show"
    rest = [] if a and b else ["the finish isn't written down for both"]
    if not sure:
        return 2, "; ".join(["the name matches, and no code or formula is written down for both: read the can's label"] + rest)
    if both("batch"):
        rest.append("the same batch" if same("batch") else "ANOTHER BATCH: try it where it won't be seen")
    else:
        rest.append("the batch isn't written down for both")
    return (2 if not (a and b) else 0 if both("batch") and same("batch") else 1), "; ".join(["the same " + ("code" if both("code") else "formula")] + rest)


def _can(c):
    return (f"can {c['id']}, {c['name']}" + "".join(f", {w} {c[k]}" if w else f", {c[k]}" for k, w in (("sheen", ""), ("code", ""), ("batch", "batch")) if c.get(k))
            + (f", {c['left']} left" if c.get("left") else ", how much is left isn't noted") + (f", in {c['where']}" if c.get("where") else ""))


def _matches(d, r):
    got = [(m, c) for m, c in ((match(r, c), c) for c in d.get("cans", [])) if m]
    for (rank, why), c in sorted(got, key=lambda x: (x[0][0], x[1]["id"])):
        print(f"      {('Matches', 'Matches', 'May match', 'No')[rank]}: {_can(c)}: {why}.")
    if not any(m[0] < 3 for m, _c in got):
        print("      No can on the list matches it." if d.get("cans") else '      No can is written down: kit-household can "Alabaster" --code "SW 7008" --finish eggshell --batch B12')


def cmd_paint(hh, argv):
    import kit_houserooms
    want, d = " ".join(argv).lower(), hh.load()
    rows = [r for r in d.get("finishes", []) if not r.get("until") and kit_houserooms.fits(d, want, r["room"])]
    if not rows:
        print("No paint or finish written down" + (f" for {want}" if want else "") + ': kit-household finish "Hall" "walls" "Alabaster" --sheen eggshell --code "SW 7008" --batch B12')
        return 0
    room = None
    for r in sorted(rows, key=lambda r: (r["room"].lower(), r["what"].lower(), r["id"])):
        if r["room"] != room:
            room = r["room"]
            print(room)
        print(f"  {r['id']}. {r['what']}: {r['which']}" + (f", {r['sheen']}" if r.get("sheen") else "") + (f", {r['code']}" if r.get("code") else "") + (f", formula {r['formula']}" if r.get("formula") else "")
              + (f", batch {r['batch']}" if r.get("batch") else "") + (f", {r['on']}" if r.get("on") else ", no date"))
        for t in r.get("touched", []):
            print(f"      Touched up {_f(t['on'])}: {t['where']}" + (f", from {t['can']}" if t.get("can") else ""))
        _matches(d, r)
    print("Kit goes by what's written on each. A wall fades and a can goes off, so try any of them first.")
    return 0


def cmd_can(hh, argv):
    usage = 'kit-household can "NAME" [--code "SW 7008"] [--formula F] [--finish eggshell] [--batch B] [--left "a third"] [--where "the garage"] | can N --left "..." | can N gone'
    got = {k: desk.opt(argv, "--" + o) for k, o in (("code", "code"), ("formula", "formula"), ("sheen", "finish"), ("batch", "batch"), ("left", "left"), ("where", "where"))}
    got = {k: _words(v, 60) for k, v in got.items() if v is not None}
    d = hh.load(True)
    rows = _rows(d, "cans")
    if len(argv) == 2 and argv[1] == "gone":
        c = _one(rows, argv[0], "can")
        rows.remove(c)
        hh.save(d)
        print(f"Gone: {c['name']}.")
        return 0
    if len(argv) != 1:
        raise desk.Fail(usage)
    if argv[0].lstrip("#").isdigit():
        c = _one(rows, argv[0], "can")
        if not got:
            raise desk.Fail(usage)
        c.update(got)
    else:
        c = _add(d, "cans", dict({"name": _words(argv[0], 80)}, **got))
    hh.save(d)
    print(f"{_can(c)[:1].upper()}{_can(c)[1:]}.")
    return 0


def cmd_touchup(hh, argv):
    on, can = desk.opt(argv, "--on"), desk.opt(argv, "--can")
    if len(argv) != 2:
        raise desk.Fail('kit-household touchup N "WHERE" [--on DAY] [--can N]   (N is the number kit-household paint prints)')
    day = desk.day_of(on, past=True) if on else kd.today()
    if day > kd.today():
        raise desk.Fail("a touch-up is dated the day it was done")
    d = hh.load(True)
    r = _one(_rows(d, "finishes"), argv[0], "finish")
    c = _one(_rows(d, "cans"), can, "can") if can else None
    r.setdefault("touched", []).append({"where": _words(argv[1]), "on": day.isoformat(), "can": f"can {c['id']}, {c['name']}" + (f", batch {c['batch']}" if c.get("batch") else "") if c else ""})
    r["touched"].sort(key=lambda t: t["on"])
    hh.save(d)
    print(f"{r['room']}, {r['what']}: touched up {kd.fmt(day)}, {_words(argv[1])}.")
    if c:
        m = match(r, c)
        if not m or m[0] >= 2:
            print("  Look again: " + (m[1] if m else "nothing written down ties that can to this wall") + ".")
    return 0


# ------------------------------------------------------------------ a damaged parcel, in order (142)
KINDS = {"notice": "Notice", "photo": "Photo", "letter": "Letter", "call": "Call", "other": "Other"}


def _parcel_rows(x):
    """The dated ones in order of their days, as they were added within a day; then the ones with no day."""
    return sorted((r for r in x["rows"] if r["on"]), key=lambda r: (r["on"], r["id"])), [r for r in x["rows"] if not r["on"]]


def cmd_damaged(hh, argv):
    frm, on, file, pr = desk.opt(argv, "--from"), desk.opt(argv, "--on"), desk.opt(argv, "--file"), desk.flag(argv, "--print")
    usage = ('kit-household damaged "THE PARCEL" [--from WHO] | damaged N notice|photo|letter|call|other "WHAT IT SAYS" [--on DAY] [--file FILE] '
             "| damaged N [--print] | damaged N drop ROW | damaged N settled")
    change = bool(argv) and not (len(argv) == 1 and argv[0].lstrip("#").isdigit())
    d = hh.load(change)
    rows = _rows(d, "damaged")
    if not argv:
        if pr or frm or on or file:
            raise desk.Fail(usage)
        for x in rows:
            print(f"{x['id']}. {x['what']}" + (f", from {x['from']}" if x["from"] else "") + f": {desk.plural(len(x['rows']), 'paper or photo', 'papers and photos')}" + (f"; settled {_f(x['settled'])}" if x.get("settled") else ""))
        if not rows:
            print('No damaged parcel written down: kit-household damaged "THE PARCEL" --from WHO')
        return 0
    if len(argv) == 1 and change:
        if on or file or pr:
            raise desk.Fail(usage)
        desk.no_secret(argv[0], frm)
        x = _add(d, "damaged", {"what": _words(argv[0]), "from": _words(frm, 80), "rows": [], "settled": ""})
        hh.save(d)
        print(f"{x['id']}. {x['what']}. Next: kit-household damaged {x['id']} photo \"the box, before it was opened\" --on DAY --file FILE")
        return 0
    x = _one(rows, argv[0], "damaged parcel")
    if len(argv) == 3 and argv[1] in KINDS:
        desk.no_secret(argv[2])
        if argv[1] == "photo" and not file:
            raise desk.Fail("a photo needs its file: --file FILE")
        day = desk.day_of(on, past=True) if on else None
        if day and day > kd.today():
            raise desk.Fail("that day hasn't come yet: --on is the day on the paper, or the day the photo was taken")
        r = {"kind": argv[1], "what": _words(argv[2], 300), "on": day.isoformat() if day else "", "file": "", "sha": ""}
        if file:
            _p, r["sha"] = _file(file)
            twin = [(y, o) for y in rows for o in y["rows"] if o.get("sha") == r["sha"]]
            if any(y is x for y, _o in twin):
                raise desk.Fail("that same file is on this parcel already; nothing was added")
            for y, _o in twin:
                print(f"The same file is on parcel {y['id']}, {y['what']}, too: make sure it's about this one.")
            r["file"] = hh.keep(file, f"parcel-{x['id']}-{argv[1]}")
        r["id"] = x["last"] = max([o["id"] for o in x["rows"]] + [x.get("last", 0)]) + 1
        x["rows"].append(r)
        hh.save(d)
    elif len(argv) == 3 and argv[1] == "drop":
        r = _one(x["rows"], argv[2], "line on that parcel")
        x["rows"].remove(r)
        hh.save(d)
        print(f"Off the sheet: {r['what']}." + (f" Its copy stays in household/files/{r['file']}." if r["file"] else ""))
    elif len(argv) == 2 and argv[1] == "settled":
        x["settled"] = (desk.day_of(on, past=True) if on else kd.today()).isoformat()
        hh.save(d)
    elif len(argv) != 1:
        raise desk.Fail(usage)
    dated, bare = _parcel_rows(x)
    head = x["what"] + (f", from {x['from']}" if x["from"] else "")
    if pr:
        if not x["rows"]:
            raise desk.Fail("nothing is on that parcel yet, so there's no sheet to print")

        def part(r):
            return f'<div class="card"><p><strong>{_f(r["on"]) if r["on"] else "No day given"}, {KINDS[r["kind"]].lower()}</strong>: {desk.esc(r["what"])}</p>' + (hh.pics([(r["file"], r["what"])]) if r["file"] else "") + "</div>"
        body = f"<p>{desk.esc(head)}</p>" + "".join(map(part, dated)) + ("<h2>No day given</h2>" + "".join(map(part, bare)) if bare else "")
        return hh.out(f"parcel-{x['id']}.html", "A damaged parcel, in order", body + '<p class="small">The days are the ones on the papers, or the ones given for the photos.</p>')
    print(f"{x['id']}. {head}" + (f" (settled {_f(x['settled'])})" if x.get("settled") else "") + ":")
    for r in dated:
        print(f"  {r['id']}. {_f(r['on'])}, {KINDS[r['kind']].lower()}: {r['what']}" + (" (file kept)" if r["file"] else ""))
    for r in bare:
        print(f"  {r['id']}. NO DAY GIVEN, {KINDS[r['kind']].lower()}: {r['what']}" + (" (file kept)" if r["file"] else "") + ": it can't be put in order")
    if not x["rows"]:
        print("  Nothing on it yet.")
    else:
        none = [KINDS[k].lower() for k in ("notice", "photo", "letter") if not any(r["kind"] == k for r in x["rows"])]
        print("  " + (f"No {' or '.join(none)} on it. " if none else "") + f"One sheet to print: kit-household damaged {x['id']} --print")
    return 0


# ------------------------------------------------------------------ a storage map by season (143)
MONTHS = [m.lower() for m in calendar.month_abbr[1:]] if calendar.month_abbr[1].lower() == "jan" else "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _month(w):
    hit = [i for i, m in enumerate(MONTHS, 1) if len(w) >= 3 and w.startswith(m)]
    if not hit:
        raise desk.Fail(f"not a month: {w!r} (--months nov-jan, or apr,oct)")
    return hit[0]


def months_of(text):
    """The months in "nov-jan" or "apr, oct", in the order they come: a span may run over the new year."""
    out = []
    for part in re.split(r"[,;]", text or ""):
        ends = [_month(w) for w in re.findall(r"[a-z]+", part.lower()) if w not in ("to", "and")]
        if len(ends) == 2 and re.search(r"-|\u2013|\bto\b", part):
            n = ends[0]
            while n != ends[1]:
                out.append(n)
                n = n % 12 + 1
            out.append(n)
        else:
            out += ends
    if not out:
        raise desk.Fail("--months is like nov-jan, or apr,oct")
    return list(dict.fromkeys(out))


def _bin(b):
    return f"{b['id']}. {b['name']}" + (f": {'; '.join(b['has'])}" if b["has"] else ": WHAT'S IN IT ISN'T NOTED")


def _wanted(b):
    return ", ".join(MONTHS[m - 1].capitalize() for m in b["months"]) if b["months"] else "NO MONTH NOTED"


def cmd_bin(hh, argv):
    shelf, months, has = desk.opt(argv, "--shelf"), desk.opt(argv, "--months"), desk.opt(argv, "--has")
    usage = 'kit-household bin "NAME" --shelf "garage, top" [--months nov-jan] [--has "lights; the wreath"] | bin remove N   (the same name again changes it)'
    d = hh.load(True)
    rows = _rows(d, "bins")
    if len(argv) == 2 and argv[0] == "remove":
        b = _one(rows, argv[1], "bin")
        rows.remove(b)
        hh.save(d)
        print(f"Off the map: {b['name']}.")
        return 0
    if len(argv) != 1:
        raise desk.Fail(usage)
    desk.no_secret(argv[0], shelf, has)
    b = next((b for b in rows if _flat(b["name"]) == _flat(argv[0])), None)
    if not b and not shelf:
        raise desk.Fail(usage)
    wanted = months_of(months) if months is not None else None
    b = b or _add(d, "bins", {"name": _words(argv[0], 60), "shelf": "", "months": [], "has": []})
    was = b["shelf"]
    if shelf is not None:
        b["shelf"] = _words(shelf, 60)
    if wanted is not None:
        b["months"] = wanted
    if has is not None:
        b["has"] = [_words(x, 80) for x in has.split(";") if x.strip()]
    hh.save(d)
    print(f"{_bin(b)}. On {b['shelf']}" + (f" (it was on {was})" if was and was != b["shelf"] else "") + f"; wanted: {_wanted(b)}.")
    return 0


def cmd_bins(hh, argv):
    month, find, pr = desk.opt(argv, "--month"), desk.opt(argv, "--find"), desk.flag(argv, "--print")
    desk.done(argv, 'kit-household bins [--month dec | --find "THING"] [--print]')
    rows = hh.load().get("bins", [])
    if not rows:
        print('No bin on the map: kit-household bin "Winter coats" --shelf "garage, top" --months nov-mar')
        return 0
    if find:
        got = [b for b in rows if _flat(find) and _flat(find) in _flat(" ".join([b["name"]] + b["has"]))]
        for b in got:
            print(f"{b['shelf']}: {_bin(b)}")
        if not got:
            print(f"{find} is in no bin that's written down.")
        return 0
    shelves = {}
    for b in sorted(rows, key=lambda b: (b["shelf"].lower(), b["id"])):
        shelves.setdefault(b["shelf"], []).append(b)
    if pr:
        body = "".join(f"<h2>{desk.esc(s)}</h2><table><thead><tr><th>Bin</th><th>What's in it</th><th>Wanted</th></tr></thead><tbody>" + "".join(
            f"<tr><td>{b['id']}. {desk.esc(b['name'])}</td><td>{desk.esc('; '.join(b['has']) or 'not noted')}</td><td>{desk.esc(_wanted(b).capitalize() if not b['months'] else _wanted(b))}</td></tr>" for b in bs) + "</tbody></table>" for s, bs in shelves.items())
        return hh.out("bins.html", "Where the bins are", body)
    if month:
        now = _month(month.strip().lower())
    else:
        now = kd.today().month
        for s, bs in shelves.items():
            print(s)
            for b in bs:
                print(f"  {_bin(b)} ({_wanted(b)})")
    nxt = now % 12 + 1
    for n, word in ((now, "Wanted in"), (nxt, "And in")):
        got = [b for b in rows if n in b["months"]]
        print(f"{word} {calendar.month_name[n]}: " + ("; ".join(f"{b['name']} ({b['shelf']})" for b in got) or "nothing with a month on it") + ".")
    done = [b for b in rows if now not in b["months"] and (now - 2) % 12 + 1 in b["months"]]
    if done:
        print("Can go back up: " + "; ".join(f"{b['name']} ({b['shelf']})" for b in done) + ".")
    bare = [b["name"] for b in rows if not b["months"]]
    if bare:
        print(f"No month noted, so never listed as wanted: {', '.join(bare)}.")
    return 0


# ------------------------------------------------------------------ the same photo, later (294)
def pairs(shots):
    """[(item, angle, its photos by day)]: a pair is the same item from the same angle, by the words you gave."""
    out = {}
    for s in sorted(shots, key=lambda s: (s["on"], s["id"])):
        out.setdefault((_flat(s["item"]), _flat(s["angle"])), []).append(s)
    return [(g[0]["item"], g[0]["angle"], g) for g in out.values()]


def cmd_photo(hh, argv):
    """repair N photo "ITEM" --angle A --file F --on DAY | repair N photos [--print] | repair N photos drop K"""
    usage = 'kit-household repair N photo "ITEM" --angle "from the door" --on DAY --file FILE | repair N photos [--print] | repair N photos drop K'
    angle, file, on, pr = desk.opt(argv, "--angle"), desk.opt(argv, "--file"), desk.opt(argv, "--on"), desk.flag(argv, "--print")
    add, drop = argv[1] == "photo", argv[1:3] == ["photos", "drop"] and len(argv) == 4
    d = hh.load(add or drop)
    r = _one(_rows(d, "repairs"), argv[0], "repair visit")
    shots = r.setdefault("photos", [])
    if add:
        if len(argv) != 3 or not angle or not file or not on or pr:
            raise desk.Fail(usage + "   (--on is the day it was taken)")
        desk.no_secret(argv[2], angle)
        day = desk.day_of(on, past=True)
        if day > kd.today():
            raise desk.Fail("--on is the day the photo was taken, and that day hasn't come")
        p, sha = _file(file)
        if p.suffix.lower() not in hh.IMAGE:
            raise desk.Fail(f"{p.name} isn't a photo; nothing was added")
        twin = next((s for s in shots if s["sha"] == sha), None)
        if twin:
            raise desk.Fail(f"that's the same file as photo {twin['id']} ({twin['item']}, {_f(twin['on'])}), not a later one; nothing was added")
        r["photos_last"] = max([s["id"] for s in shots] + [r.get("photos_last", 0)]) + 1
        shots.append({"id": r["photos_last"], "item": _words(argv[2], 80), "angle": _words(angle, 80), "on": day.isoformat(), "sha": sha, "file": hh.keep(file, f"repair-{r['id']}-{argv[2]}")})
        hh.save(d)
    elif drop:
        s = _one(shots, argv[3], "photo of that repair")
        shots.remove(s)
        hh.save(d)
        print(f"Not paired any more: {s['item']}, {s['angle']}, {_f(s['on'])}. Its copy stays in household/files/{s['file']}.")
    elif len(argv) != 2 or angle or file or on:
        raise desk.Fail(usage)
    if not shots:
        print(f"{r['what']}: no photo kept. {usage}")
        return 0
    got = pairs(shots)
    done = f"; the repair was marked done {_f(r['done'])}" if r.get("done") else "; the repair isn't marked done"
    if pr:
        body = f"<p>{desk.esc(r['what'] + done)}.</p>"
        for item, ang, g in got:
            body += f"<h2>{desk.esc(item)}, {desk.esc(ang)}</h2>" + "".join(f"<p><strong>{_f(s['on'])}</strong></p>" + hh.pics([(s["file"], f"{item}, {ang}, {_f(s['on'])}")]) for s in g) + ("" if len(g) > 1 else "<p>One photo: nothing to set beside it.</p>")
        return hh.out(f"repair-{r['id']}-photos.html", "The same photo, later", body)
    print(f"{r['what']}{done}.")
    for item, ang, g in got:
        days = [s["on"] for s in g]
        print(f"  {item}, {ang}: " + ", then ".join(f"photo {s['id']}, {_f(s['on'])}" for s in g)
              + ("" if len(g) > 1 else ": ONE PHOTO, nothing to set beside it") + ("; two have one day, so which came first isn't known" if len(set(days)) < len(days) else ""))
        other = sorted({a for i, a, _g in got if _flat(i) == _flat(item) and a != ang})
        if len(g) == 1 and other:
            print(f"      There's one from another angle ({'; '.join(other)}), which isn't paired with it.")
    print(f"Paired by the words you gave, and dated the days you gave. What a photo shows is for you to say. Side by side: kit-household repair {r['id']} photos --print")
    return 0
