"""kit_clocks: small sums about time that a design leaves to its reader (1.10). Work content. Read only; each says what it was given.

  kit-recovery backlog --arrives "600 orders an hour" --clears "900 orders an hour" --out 3h [--waiting N] [--back "DAY HH:MM"] [--json]
        after an outage: how much is waiting, and when work is normal again, or that it never is. CLEARS is everything it gets through
        once it's back, the new work included; --extra when it's on top of the new work.
  kit-recovery maintenance DOCUMENT | --target 99.9 --window "4 hours a month" [--json]
        does maintenance count against the target? What the document says, or the target worked out both ways when it doesn't.
  kit-timeline cutoff --batch "18:00" [--batch ...] --takes "transfer 20m, checks 15m" [--every 15m] [--now HH:MM] [--json]
        the latest arrival that still reaches each batch: for certain, and with luck when something only looks every so often.
  kit-iadrift clocks A B [--created DAY] [--closed DAY] [--json]
        records kept from creation in one document and from closing in another, with the day each would let one go.

  minutes(text)   "3h", "90 minutes", "1h30m", "2 days" in minutes, or None
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_rates as kr

LENGTH = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(days?|d|hours?|hrs?|hr|h|minutes?|mins?|min|m)(?![a-z])")
EACH = {"d": 1440, "h": 60, "m": 1}


def minutes(text):
    text = (text or "").strip()
    got = LENGTH.findall(text)
    if not got or re.sub(r"[\s,]|\band\b", "", LENGTH.sub("", text)):
        return None
    return sum(float(n) * EACH[u[0].lower()] for n, u in got)


def length(text, what):
    n = minutes(text)
    if n is None:
        raise desk.Fail(f"{what} is a length of time, like 90m, 3h or 1h30m, not {text!r}")
    return n


def said(m):
    """MINUTES as words: 2 days 3 hours, 1 hour 30 minutes."""
    m = int(round(m))
    parts = [(m // 1440, "day"), (m % 1440 // 60, "hour"), (m % 60, "minute")]
    return " ".join(desk.plural(n, w) for n, w in parts if n) or "under a minute"


def _quiet():
    import kit_undo
    kit_undo.none("it only reads")


# ------------------------------------------------------------------ the backlog after an outage
def _rate(text, what):
    got = kr.rates(text or "")
    if len(got) != 1:
        raise desk.Fail(f'{what} is one rate, like "600 orders an hour", not {text!r}')
    return got[0]


def backlog(arrives, clears, out, waiting=0, extra=False):
    """ARRIVES and CLEARS are a day's worth, OUT minutes. {"waiting", "net", "minutes": until it's gone, or None: never}."""
    pile = waiting + arrives * out / 1440
    net = clears if extra else clears - arrives
    return {"waiting": pile, "net": net, "minutes": 0 if pile <= 0 else pile / net * 1440 if net > 1e-9 else None}


def cmd_backlog(argv):
    _quiet()
    argv = list(argv)
    as_json, extra = desk.flag(argv, "--json"), desk.flag(argv, "--extra")
    a, c, o, w, b = (desk.opt(argv, k) for k in ("--arrives", "--clears", "--out", "--waiting", "--back"))
    if argv or not a or not c or not o:
        raise desk.Fail('kit-recovery backlog --arrives "600 orders an hour" --clears "900 orders an hour" --out 3h [--extra] [--waiting N] [--back "DAY HH:MM"] [--json]')
    comes, goes, out, had = _rate(a, "--arrives"), _rate(c, "--clears"), length(o, "--out"), desk.number(w or 0, "--waiting")
    if comes["thing"] != goes["thing"]:
        raise desk.Fail(f"{comes['said']} and {goes['said']} don't count the same thing, and Kit doesn't guess how many of one make the other")
    back = moment(b) if b else None
    r = backlog(comes["a_day"], goes["a_day"], out, had, extra)
    done = back + dt.timedelta(minutes=r["minutes"]) if back and r["minutes"] is not None else None
    unit = min((comes["unit"], goes["unit"]), key=("second", "minute", "hour", "day").index)
    if as_json:
        print(json.dumps({"waiting": round(r["waiting"], 2), "minutes_to_normal": None if r["minutes"] is None else round(r["minutes"], 1), "normal_at": done.isoformat(timespec="minutes") if done else None}, indent=1))
        return 0 if r["minutes"] is not None else 1
    many = "bytes" if comes["thing"] == "byte" else kr.shown(2 * 86400, comes["thing"], "second").split(" ")[1]
    print(f"After {said(out)} out, {kr.num(r['waiting'])} {many} are waiting" + (f" ({kr.num(had)} were there before)" if had else "") + ".")
    if r["minutes"] is None:
        print(f"It never catches up: {comes['said']} still arrive, and {goes['said']} get done, " + ("so the pile stays as it is." if abs(r["net"]) < 1e-9 else f"so the pile grows by {kr.shown(-r['net'], comes['thing'], unit)}."))
    else:
        print(f"Work is normal again {said(r['minutes'])} after it's back" + (f", {done:%a} {kd.fmt(done.date())} {done:%H:%M}" if done else "") + f": the pile falls by {kr.shown(r['net'], comes['thing'], unit)}.")
        print(f"From the start of the outage, that's {said(out + r['minutes'])}.")
    print(("What it clears is taken as on top of the new work." if extra else "What it clears is taken as everything it gets through, new work included (--extra if it's on top of that).")
          + " Both rates are taken as steady: a busy hour while it catches up makes it longer." + (" A figure by the day is spread over all 24 hours." if "day" in (comes["unit"], goes["unit"]) else ""))
    return 0 if r["minutes"] is not None else 1


def clock(text, what="a time"):
    m = re.fullmatch(r"(?i)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*", text or "")
    h, mm = (int(m.group(1)), int(m.group(2) or 0)) if m else (99, 0)
    if m and m.group(3):
        h = 99 if not 1 <= h <= 12 else h % 12 + (12 if m.group(3).lower() == "pm" else 0)
    if h > 23 or mm > 59 or not m.group(2) and not m.group(3):
        raise desk.Fail(f"{what} is a time like 18:00 or 6pm, not {text!r}")
    return h * 60 + mm


def moment(text):
    """ "14-Jan-2027 18:00", "friday 6pm", or a time alone for today, as a date and time."""
    m = re.fullmatch(r"(?i)\s*(?:(.*?)\s+)?(\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\s*", text or "")
    if not m:
        raise desk.Fail(f'a day and a time like "14-Jan-2027 18:00", not {text!r}')
    day = desk.day_of(m.group(1)) if m.group(1) else kd.today()
    return dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=clock(m.group(2)))


# ------------------------------------------------------------------ does maintenance count?
KEPT_OUT = re.compile(r"(?i)\b(?:exclud(?:es?|ing)|except(?:ing)?(?: for)?|other than|outside(?: of)?|not (?:counting|including)|does(?:n't| not) (?:count|include)|without counting)\b[^.;]{0,40}\bmaintenance\b|\bmaintenance\b[^.;]{0,50}\b(?:is|are) (?:excluded|not counted|exempt)\b|\bmaintenance\b[^.;]{0,40}\b(?:does(?:n't| not)|do(?:n't| not)) count\b")
COUNTED = re.compile(r"(?i)\binclud(?:es?|ing)\b[^.;]{0,40}\bmaintenance\b|\bmaintenance\b[^.;]{0,50}\b(?:is|are) (?:included|counted)\b|\bmaintenance\b[^.;]{0,30}\bcounts\b")
TARGET = re.compile(r"(?i)(?:availability|uptime|available)[^.%\d]{0,40}?(\d{2,3}(?:\.\d+)?)\s*%|(\d{2,3}(?:\.\d+)?)\s*%\s*(?:availability|uptime|available|target|slo|sla)\b")
MAINT = re.compile(r"(?i)\bmaintenance\b|\bpatch(?:ing)?\b")
OFTEN = re.compile(r"(?i)\b(?:a|per|each|every|/)\s*(week|month|quarter|year)\b|\b(weekly|monthly|quarterly|yearly|annual(?:ly)?)\b|\b(?:every|each|on)\s+(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b")
A_MONTH = {"week": 52 / 12, "month": 1, "quarter": 1 / 3, "year": 1 / 12}
MONTH = 30 * 1440


def window(text):
    """(minutes of maintenance in a month, as said) from a sentence, or None. A clock window counts when it says how often."""
    m = OFTEN.search(text)
    if not m:
        return None
    word = (m.group(1) or m.group(2) or "week").lower()
    each = A_MONTH[{"weekly": "week", "monthly": "month", "quarterly": "quarter", "yearly": "year", "annual": "year", "annually": "year"}.get(word, word)]
    span = re.search(r"\b(\d{1,2}):(\d{2})\s*(?:-|–|to|until)\s*(\d{1,2}):(\d{2})\b", text)
    if span:
        a, b, c, d = (int(x) for x in span.groups())
        n = ((c * 60 + d) - (a * 60 + b)) % 1440
    else:
        got = re.search(r"(?i)\b(\d+(?:\.\d+)?|one|two|three|four|five|six|eight)[- ](hours?|hrs?|minutes?|mins?)\b", text)
        if not got:
            return None
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8}
        n = float(words.get(got.group(1).lower()) or got.group(1)) * (60 if got.group(2)[0].lower() == "h" else 1)
    return n * each if n else None


def both_ways(pct, maint):
    """{"left_out": unplanned minutes a month allowed beside the maintenance, "counted": what's left once it's taken out}"""
    return {"left_out": (MONTH - maint) * (100 - pct) / 100, "counted": MONTH * (100 - pct) / 100 - maint}


def cmd_maintenance(argv):
    import kit_archdocs as ad
    import kit_disagree as kg
    _quiet()
    argv = list(argv)
    as_json, target, win = desk.flag(argv, "--json"), desk.opt(argv, "--target"), desk.opt(argv, "--window")
    if len(argv) > 1 or any(a.startswith("--") for a in argv) or not argv and not (target and win):
        raise desk.Fail('kit-recovery maintenance DOCUMENT | --target 99.9 --window "4 hours a month" [--json]')
    units = list(kg.units(ad.read(argv[0]))) if argv else []
    targets = {}
    if target:
        targets[desk.number(target.rstrip("% "), "--target", 50, 100)] = ("given", target)
    for w, s in units if not target else []:
        for m in TARGET.finditer(s):
            targets.setdefault(float(m.group(1) or m.group(2)), (w, s))
    says = [(k, w, s) for w, s in units for k, rx in (("left out", KEPT_OUT), ("counted", COUNTED)) if rx.search(s)]
    says = [x for x in says if x[0] == "left out" or not KEPT_OUT.search(x[2])]
    if win:
        if window(win) is None:
            raise desk.Fail(f'--window is how long and how often, like "4 hours a month" or "every Sunday 02:00 to 06:00", not {win!r}')
        wins = {round(window(win), 2): ("given", win)}
    else:
        wins = {}
        for w, s in units:
            n = window(s) if MAINT.search(s) else None
            if n:
                wins.setdefault(round(n, 2), (w, s))
    ways = sorted({k for k, _w, _s in says})
    rows = [{"target": p, "maintenance": n, **both_ways(p, n)} for p in sorted(targets) for n in sorted(wins)]
    if as_json:
        print(json.dumps({"says": [{"maintenance": k, "where": w, "text": s} for k, w, s in says], "worked_out": rows}, indent=1, ensure_ascii=False))
        return 0 if len(ways) == 1 else 1
    if not targets:
        print(f"No availability target in {pathlib.Path(argv[0]).name}, so there's nothing for maintenance to count against.")
        return 0
    if len(ways) == 1:
        print(f"It says: planned maintenance is {ways[0]}{' of the target' if ways[0] == 'left out' else ' against the target'}.")
    else:
        print("It says both, in different places:" if ways else "Whether maintenance counts isn't said" + (", so both ways:" if rows else "."))
    for k, w, s in says[:4]:
        print(f"  {k}: {w}: \"{kd.clip(s, 160)}\"")
    for p, (w, s) in sorted(targets.items()):
        print(f"Target {p:g}%" + (f" ({w})" if w != "given" else ""))
        if not wins:
            print(f"  allows {said(MONTH * (100 - p) / 100)} down in a 30-day month. How much maintenance there is isn't said, so it can't be worked out both ways (--window \"4 hours a month\").")
        for n in sorted(wins):
            r = both_ways(p, n)
            print(f"  with {said(n)} of maintenance a month" + (f" ({wins[n][0]})" if wins[n][0] != "given" else "") + ":")
            if ways != ["counted"]:
                print(f"    if it doesn't count: {said(r['left_out'])} of other downtime is allowed besides, so users may see {said(n + r['left_out'])} in all ({100 - (n + r['left_out']) / MONTH * 100:.2f}% up)")
            if ways != ["left out"]:
                print("    if it counts: " + (f"{said(r['counted'])} is left for everything else" if r["counted"] > 0 else f"the maintenance alone goes past what the target allows ({said(MONTH * (100 - p) / 100)}) by {said(-r['counted'])}, so it can't be met"))
    if rows:
        print("A month is 30 days here, and a weekly window comes 52 times a year. Which one was agreed is for whoever signed it to say.")
    return 0 if len(ways) == 1 else 1


# ------------------------------------------------------------------ the last file that makes the cutoff
def cmd_cutoff(argv):
    _quiet()
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    batches, takes, every, now = desk.many(argv, "--batch"), desk.opt(argv, "--takes"), desk.opt(argv, "--every"), desk.opt(argv, "--now")
    if argv or not batches or not takes:
        raise desk.Fail('kit-timeline cutoff --batch "18:00" [--batch ...] --takes "transfer 20m, checks 15m" [--every 15m] [--now HH:MM] [--json]')
    steps = []
    for part in re.split(r"[,;]", takes):
        if part.strip():
            m = LENGTH.search(part)
            n = minutes(part[m.start():]) if m else None
            if n is None:
                raise desk.Fail(f'--takes is each step and how long it takes, like "transfer 20m, checks 15m"; {part.strip()!r} gives no length')
            steps.append((part[:m.start()].strip() or "getting there", n))
    need, look = sum(n for _s, n in steps), length(every, "--every") if every else 0
    times = sorted({clock(t, "--batch") for b in batches for t in re.split(r"[,;]", b) if t.strip()})

    def at(m):
        m = int(m)
        ago = -(m // 1440)
        return f"{m % 1440 // 60:02d}:{m % 60:02d}" + ("" if ago <= 0 else " the day before" if ago == 1 else f" {ago} days before")
    rows = [{"batch": at(t), "for_certain": t - need - look, "with_luck": t - need} for t in times]
    if as_json:
        print(json.dumps({"takes_minutes": need, "looks_every": look, "batches": [dict(r, for_certain=at(r["for_certain"]), with_luck=at(r["with_luck"])) for r in rows]}, indent=1))
        return 0
    print(f"It takes {said(need)} to be ready ({', '.join(f'{s} {said(n)}' for s, n in steps)})" + (f", and something looks for it only every {said(look)}" if look else "") + ".")
    for r in rows:
        print(f"  For the {r['batch']} batch: in by {at(r['for_certain'])}" + (f" to be certain; by {at(r['with_luck'])} only if the next look comes at once" if look else ""))
    if now:
        n = clock(now, "--now")
        hit = next(((d, r) for d in (0, 1440) for r in rows if n <= r["for_certain"] + d), None)
        d, r = hit if hit else (0, None)
        print(f"One that arrives at {at(n)} makes the {r['batch']} batch{' tomorrow' if d else ''} for certain." if r else f"One that arrives at {at(n)} can't be placed: it takes more than a day to be ready.")
    print("The batch is taken to start on time and to read what's there at that minute, and each step to take what you gave. A file that comes at the very minute is counted as in.")
    return 0


# ------------------------------------------------------------------ two retention clocks
KEEP = re.compile(r"(?i)\b(?:retain(?:ed|s)?|retention|kept|keep|stored|held|archived|destroy(?:ed)?|deleted?|purged?|disposed)\b")
PERIOD = re.compile(r"(?i)\b(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|twelve)[- ](years?|months?|weeks?|days?)\b")
CLOSES = re.compile(r"(?i)\b(?:clos(?:ed|es|ing|ure)|terminat(?:ed|ion)|end of (?:the |its |an? )?(?:\w+ ){0,2}?(?:contract|relationship|account|agreement|case|matter|employment|term|project)|expir(?:y|es|ed|ation)|"
                    r"last (?:activity|transaction|use|used|updated?|entry)|final (?:payment|settlement)|settled|completion|(?:contract|account|relationship|case|matter) ends)\b")
STARTS = re.compile(r"(?i)\b(?:creat(?:ed|ion)|capture[d]?|receipt|received|recorded|written|issued?|opened|(?:transaction|trade|record|document|origination|entry) date|date of (?:the )?(?:record|transaction|trade|document|entry)|made|collected|collection)\b")
FROM = re.compile(r"(?i)\b(?:from|after|since|following|of|once|beginning|starting)\b")
SMALL = set("the a an of for from after and or to in on is are be been must shall will all any each their its it kept keep retained retain retention stored held records record data years year months month days day weeks week archived deleted destroyed period least".split())
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def later(day, n, unit):
    if unit in ("day", "week"):
        return day + dt.timedelta(days=n * (7 if unit == "week" else 1))
    m = day.year * 12 + day.month - 1 + n * (12 if unit == "year" else 1)
    for d in (day.day, 30, 29, 28):
        if d <= day.day:
            try:
                return dt.date(m // 12, m % 12 + 1, d)
            except ValueError:
                continue
    return dt.date(m // 12, m % 12 + 1, 28)


def retention(units):
    """[{"n", "unit", "clock": created | closed | "" , "about": words, "where", "text"}]"""
    out = []
    for where, s in units:
        if not KEEP.search(s):
            continue
        for m in PERIOD.finditer(s):
            rest = s[m.end():m.end() + 90]
            rest = re.split(r"[.;]|,\s*(?:and|but)\s|\b(?:while|whereas)\b", rest)[0]
            rest = rest[:next((p.start() for p in PERIOD.finditer(rest)), len(rest))]
            f = FROM.search(rest)
            tail = rest[f.end():] if f else rest if "|" in s else ""
            closes, starts = CLOSES.search(tail), STARTS.search(tail)
            kind = "closed" if closes and (not starts or closes.start() < starts.start()) else "created" if starts else ""
            about = {re.sub(r"s$", "", w) for w in re.findall(r"[a-z]{4,}", s[:m.start()].lower()) if w not in SMALL}
            out.append({"n": WORDS.get(m.group(1).lower()) or int(m.group(1)), "unit": m.group(2).lower().rstrip("s"), "clock": kind, "about": about, "where": where, "text": s})
    return out


def cmd_clocks(argv):
    import kit_archdocs as ad
    import kit_disagree as kg
    _quiet()
    argv = list(argv)
    as_json, made, shut = desk.flag(argv, "--json"), desk.opt(argv, "--created"), desk.opt(argv, "--closed")
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-iadrift clocks A B [--created DAY] [--closed DAY] [--json]")
    made, shut = desk.day_of(made, past=True) if made else None, desk.day_of(shut) if shut else None
    if made and shut and shut < made:
        raise desk.Fail("--closed comes on or after --created")
    names = [pathlib.Path(a).name for a in argv]
    names = names if names[0] != names[1] else [f"{pathlib.Path(a).parent.name}/{n}" for a, n in zip(argv, names)]
    sides = [retention(kg.units(ad.read(a))) for a in argv]
    pairs = [(a, b) for a in sides[0] for b in sides[1] if a["about"] & b["about"] or len(sides[0]) == len(sides[1]) == 1]
    start = {"created": made, "closed": shut}
    say = lambda r: desk.plural(r["n"], r["unit"]) + (f" from when it's {r['clock']}" if r["clock"] else ", from when isn't said")  # noqa: E731
    rows = []
    for a, b in pairs:
        days = [later(start[r["clock"]], r["n"], r["unit"]) if r["clock"] and start[r["clock"]] else None for r in (a, b)]
        same = (a["n"], a["unit"], a["clock"]) == (b["n"], b["unit"], b["clock"]) and a["clock"]
        rows.append({"a": a, "b": b, "days": days, "apart": (days[1] - days[0]).days if all(days) else None, "same": bool(same)})
    odd = [r for r in rows if not r["same"]]
    if as_json:
        flat = lambda r: {k: r[k] for k in ("n", "unit", "clock", "where", "text")}  # noqa: E731
        print(json.dumps({"documents": names, "pairs": [{"a": flat(r["a"]), "b": flat(r["b"]), "a_until": r["days"][0] and r["days"][0].isoformat(), "b_until": r["days"][1] and r["days"][1].isoformat(), "days_apart": r["apart"]} for r in rows]}, indent=1, ensure_ascii=False))
        return 1 if odd else 0
    for name, side in zip(names, sides):
        if not side:
            print(f"{name} states no time to keep records for.")
    if all(sides) and not pairs:
        print("Both say how long records are kept, for records that share no word, so Kit set none side by side:")
        for name, side in zip(names, sides):
            for r in side[:5]:
                print(f"  {name}, {r['where']}: {say(r)}")
    for r in rows:
        a, b = r["a"], r["b"]
        both = sorted(a["about"] & b["about"])
        print((f"{', '.join(both[:4]).capitalize()}: " if both else "") + ("the same clock" if r["same"] else "two clocks" if a["clock"] and b["clock"] and a["clock"] != b["clock"] else "two periods" if (a["n"], a["unit"]) != (b["n"], b["unit"]) else "one of them doesn't say from when"))
        for name, x, d in zip(names, (a, b), r["days"]):
            print(f"  {name}, {x['where']}: {say(x)}" + (f", so until {kd.fmt(d)}" if d else "") + f": \"{kd.clip(x['text'], 140)}\"")
        if r["same"]:
            continue
        if r["apart"] is not None:
            print("  The same day for that record." if not r["apart"] else f"  {names[1] if r['apart'] > 0 else names[0]} keeps it {desk.plural(abs(r['apart']), 'day')} longer.")
        elif {a["clock"], b["clock"]} == {"created", "closed"}:
            print("  They part by however long a record stays open" + ("" if (a["n"], a["unit"]) == (b["n"], b["unit"]) else ", and the two periods differ as well") + ": --created DAY --closed DAY gives the days for one.")
    if rows:
        print("Matched by the words before each period; which one governs, or whether a hold overrides both, isn't Kit's to say.")
    return 1 if odd else 0
