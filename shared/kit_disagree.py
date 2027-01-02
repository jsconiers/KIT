"""kit_disagree: what a document states, and where two of them state it differently (1.9.8).

  kit-iadrift two A B [--all] [--json]
        two documents that disagree: the hours, the regions, the recovery targets and the like that both state, read from each
        and set side by side, each with its passage. Any two documents, not only an IA and its design.
  kit-precedent answers ["SUBJECT"] [--project P] [--all] [--json]
        the same answer to every team: across the newest version of each document in the library, the questions two of them
        answer differently: each answer, and the documents (and projects) that give it.

  facts(blocks, own=())     [{"subject", "value", "shown", "where", "text"}]: what a document states, one per statement
  SUBJECTS                  the questions it can read an answer to, in the order they're shown
  own(text)                 (your own questions, the lines it couldn't read): 1.9.9. A line of memory/context/subjects.md, or one given
                            with --subject, is "- NAME: the words that mark it: what marks the answer". What marks the answer is a unit
                            of time (minutes, days: any length of time is read), %, a unit of your own (characters, GB, nodes), number,
                            clock (a time of day or a window: 02:00 to 06:00), place (where: a region or a country), or the choices
                            themselves with | between them (yes | no). For example:
                                - patch window: patch window, maintenance window: clock
                                - where data may live: data residency, data may live, data is stored in: place
                                - password length: password, passphrase: characters
  answer(fact_list)         {subject: {value: [facts]}}; 90 days and 3 months are one value
  compare(a, b)             [{"subject", "status": same | different | partly | only_a | only_b, "a": {...}, "b": {...}}]
  across(docs)              [{"subject", "answers": [{"shown", "docs": [...]}]}] for [(project, file, facts)], most-split first

A statement in a section about alternatives or options considered, or one its own sentence rejects ("instead of 8 hours"),
isn't counted. Matched by wording and numbers, not by reading for meaning: every finding quotes its passage. Read only.
"""
import json
import pathlib
import re

SUBJECTS = ("RTO", "RPO", "availability", "support hours", "regions named", "regions", "resilience", "retention", "backups", "TLS version", "AES key length")
SETS = {"regions named"}                                 # a document's answer is the whole set it names
UNIT_MIN = {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "hr": 60, "h": 60, "day": 1440, "week": 10080, "month": 43800, "year": 525600}
NEAR = 0.02                                              # 90 days and 3 months, 365 days and 1 year: the same answer in different words
TIME = r"(\d+(?:\.\d+)?)\s*[- ]?(seconds?|secs?|minutes?|mins?|hours?|hrs?|h\b|days?|weeks?|months?|years?)"
NUMBERS = (
    ("RTO", re.compile(r"\b(?:RTO|recovery time(?: objective)?)\b[^.\d]{0,40}?" + TIME, re.I), "time"),
    ("RPO", re.compile(r"\b(?:RPO|recovery point(?: objective)?)\b[^.\d]{0,40}?" + TIME, re.I), "time"),
    ("availability", re.compile(r"(?:availability|uptime|available)[^.%\d]{0,40}?(\d{2}(?:\.\d+)?)\s*%|(\d{2}(?:\.\d+)?)\s*%\s*(?:availability|uptime|available)", re.I), "pct"),
    ("retention", re.compile(r"(?:retain(?:ed)?|retention|kept|keep)[^.\d]{0,40}?" + TIME, re.I), "time"),
    ("TLS version", re.compile(r"\bTLS\s*v?(1\.[0-3])", re.I), "num"),
    ("AES key length", re.compile(r"\bAES[- ]?(128|192|256)\b", re.I), "num"),
)
HOURS_ABOUT = re.compile(r"(?i)\b(?:support(?:ed)?|service desk|help ?desk|on[- ]call|cover(?:age|ed)?|staffed|operat(?:ing|ion|ed)|hours of (?:service|support|operation)|service hours|monitor(?:ed|ing)|available|open)\b")
ALWAYS = re.compile(r"(?i)\b24\s?(?:x|/|by)\s?7(?:\s?(?:x|/|by)\s?365)?\b|\b24 hours a day\b|\b(?:a)?round the clock\b|\bat all hours\b")
BUSINESS = re.compile(r"(?i)\b(?:business|office|working|core) hours\b")
CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"
SPAN = re.compile(r"(?i)\b" + CLOCK + r"\s*(?:-|–|to|until|till)\s*" + CLOCK + r"(?!\s*(?:%|hours?|days?|minutes?))")
DAYS = ((r"\b(?:mon(?:day)?\s*(?:-|–|to|through)\s*fri(?:day)?|weekdays?|on working days)\b", "Mon-Fri"), (r"\b(?:mon(?:day)?\s*(?:-|–|to|through)\s*sat(?:urday)?)\b", "Mon-Sat"),
        (r"\b(?:seven days|7 days|every day|mon(?:day)?\s*(?:-|–|to|through)\s*sun(?:day)?|daily)\b", "every day"))
REGION = re.compile(r"\b(?:(?:us|eu|ap|ca|sa|me|af|il|mx)-(?:gov-)?(?:north|south|east|west|central|northeast|southeast|northwest|southwest)-\d|(?:us|europe|asia|northamerica|southamerica|australia|me|africa)-"
                    r"(?:north|south|east|west|central|northeast|southeast|northwest|southwest)\d|(?:east|west|central|north|south|westcentral|northcentral|southcentral)(?:us|europe|asia)\d?)\b", re.I)
PLACE = re.compile(r"\b(?:(?:US|EU|UK|APAC|EMEA|North America|South America|Europe|Asia Pacific|Asia|Australia|Canada)[ -](?:East|West|Central|North|South)(?: \d)?|"
                   r"(?:East|West|Central|North|South) (?:US|Europe|Asia)(?: \d)?)\b")
CHOICES = (
    ("resilience", (("active-active", r"\bactive[\s/-]+active\b|\bmulti[- ]active\b"), ("active-passive", r"\bactive[\s/-]+(?:passive|standby)\b|\bhot[- ]standby\b"), ("warm standby", r"\bwarm[- ]standby\b"),
                    ("pilot light", r"\bpilot[- ]light\b"), ("backup and restore", r"\bbackup[- ](?:and|&)[- ]restore\b|\bcold[- ]standby\b"))),
    ("regions", (("more than one region", r"\bmulti[- ]region\b|\b(?:two|three|four|2|3|4|multiple|several)\s+(?:\w+\s+)?regions\b|\bcross[- ]region\b"), ("one region", r"\bsingle[- ]region\b|\bone region\b"))),
    ("backups", (("hourly", r"\bhourly (?:\w+ )?back-?ups?\b|\bback(?:ed)?[- ]?ups?\b[^.]{0,30}?\b(?:hourly|every hour)\b"), ("daily", r"\b(?:daily|nightly) (?:\w+ )?back-?ups?\b|\bback(?:ed)?[- ]?ups?\b[^.]{0,30}?\b(?:daily|nightly|every (?:day|night)|each (?:day|night))\b"),
                 ("weekly", r"\bweekly (?:\w+ )?back-?ups?\b|\bback(?:ed)?[- ]?ups?\b[^.]{0,30}?\b(?:weekly|every week|each week)\b"))),
)
REJECTED = re.compile(r"\b(?:instead of|rather than|considered|rejected|ruled out|not chosen|alternatives?|versus|vs\.?|compared (?:to|with)|used to be|previously|formerly|no longer|up from|down from|originally)\b", re.I)
PAST = re.compile(r"\b(?:was|were|used to be|previously|formerly|no longer|originally|had been)\b", re.I)      # between the subject and its value: how it was, not how it is
ASIDE = re.compile(r"\b(?:alternatives?|options?(?: considered| analysis)?|considered|rejected|trade-?offs?|history|change log|revision|background|glossary|definitions?)\b", re.I)
CLAUSE = re.compile(r"[;:()]|\bbut\b|\bwhile\b|\bwhereas\b")


class Exact(float):
    """A number that is only itself. A length of time close to another says the same thing; 99.9% and 99.99% are two answers (1.9.13)."""


def _minutes(n, unit):
    u = unit.lower().rstrip("s") or "minute"
    return round(float(n) * UNIT_MIN.get(u, UNIT_MIN.get(u[:1], 1)), 4)


def near(x, y):
    return x == y or (isinstance(x, float) and isinstance(y, float) and not isinstance(x, Exact) and not isinstance(y, Exact) and abs(x - y) <= NEAR * max(abs(x), abs(y)))


def merged(fact_lists):
    """{subject: {value: the value it counts as}} over every document compared. Values are taken smallest first, and one within a hair of
    the first of a group is in it, so which was read first never decides (1.10.2: 100, 102 and 104 days were one answer or two by their order)."""
    vals, out = {}, {}
    for f in (f for fl in fact_lists for f in fl):
        vals.setdefault(f["subject"], set()).add(f["value"])
    for subject, vs in vals.items():
        groups = []
        for v in sorted(vs, key=lambda v: (isinstance(v, str), isinstance(v, Exact), v)):
            groups.append(groups[-1] if groups and near(groups[-1], v) else v)
            out.setdefault(subject, {})[v] = groups[-1]
    return out


def _clock(h, mm, half):
    h = int(h)
    if h > 24 or int(mm or 0) > (0 if h == 24 else 59):
        return None
    if half == "pm" and h < 12:
        h += 12
    if half == "am" and h == 12:
        h = 0
    return h * 60 + int(mm or 0)


def hours_in(s):
    """[(value, shown)] for the hours a sentence states, when it's about being supported, staffed or open."""
    if not HOURS_ABOUT.search(s):
        return []
    out = []
    if ALWAYS.search(s):
        out.append(("24x7", "24x7"))
    for m in SPAN.finditer(s):
        h1, m1, half1, h2, m2, half2 = m.groups()
        half1, half2 = [(x or "").lower().replace(".", "") for x in (half1, half2)]
        bare = not (m1 or half1 or m2 or half2)
        if bare and not (6 <= int(h1) <= 10 and 3 <= int(h2) <= 8 and int(h2) < int(h1) and (re.search(r"(?i)\bto\b", m.group(0)) or (h1, h2) == ("9", "5"))):
            continue                                     # "3-5" or "8-6 tickets" is a count, not a time of day; "9 to 5" and "8 to 6" are a working day
        if not half1 and half2 == "pm" and int(h1) < int(h2) < 12:
            half1 = "pm"                                 # "1 to 5pm"
        a, b = _clock(h1, m1, half1), _clock(h2, m2, half2)
        if a is None or b is None:
            continue
        if b <= a < 720 and not half2 and int(h2) < 12:
            b += 720                                     # "8:00 to 6:00": the six is in the evening ("22:00 to 06:00" is overnight, and left)
        days = next((name for rx, name in DAYS if re.search(rx, s, re.I)), "")
        shown = "24x7" if (a, b) == (0, 1440) and days in ("", "every day") else \
            f"{a // 60:02d}:{a % 60:02d}-{b // 60 % 24 if b != 1440 else 24:02d}:{b % 60:02d}" + (f" {days}" if days else "")     # midnight to midnight is all day
        out.append((shown, shown))
    if not out and BUSINESS.search(s):
        out.append(("business hours", "business hours"))
    return out


def asserted(s, at):
    """False when the clause the match sits in rejects it, or speaks of how things were."""
    before = CLAUSE.split(s[:at])[-1]
    return not REJECTED.search(before[-60:])


# ------------------------------------------------------------------ your own questions (1.9.9)
OWN_FILE = "memory/context/subjects.md"
OWN_LINE = re.compile(r"^\s*[-*]\s*\**([^:*]+?)\**\s*:\s*([^:]+?)\s*:\s*(.+?)\s*$")
COUNTRY = re.compile(r"\b(?:EU|EEA|UK|US|USA|UAE|European Union|European Economic Area|United Kingdom|United States|Canada|Australia|India|Singapore|Japan|Germany|France|Ireland|Netherlands|"
                     r"Switzerland|Sweden|Norway|Denmark|Finland|Spain|Italy|Poland|Brazil|Mexico|South Africa|Hong Kong|China|South Korea|New Zealand|Europe|North America|South America|Asia|Africa|"
                     r"on-premises|on-prem)\b")
WEEKDAY = re.compile(r"(?i)\b(mon|tue|wed|thu|fri|sat|sun)(?:s|day|sday|nesday|rsday|urday)?s?\b")
KIND_WORDS = {"time": ("time", "duration", "how long", "length of time"), "pct": ("%", "percent", "percentage", "per cent"), "clock": ("clock", "time of day", "window", "a window", "when", "from to"),
              "place": ("place", "places", "where", "region", "regions", "country", "countries", "location", "locations"), "number": ("number", "a number", "count", "how many")}


def own(text, taken=()):
    """([{"name", "words", "kind", "unit", "choices"}], ["line: why it couldn't be read"]) from lines of "- NAME: words, words: what marks the answer"."""
    out, bad, seen = [], [], {s.lower() for s in SUBJECTS} | {t.lower() for t in taken}
    for ln in str(text or "").splitlines():
        if not ln.strip() or ln.lstrip().startswith(("#", ">", "<!--")):
            continue
        m = OWN_LINE.match(ln)
        if not m:
            if ln.lstrip().startswith(("-", "*")):
                bad.append(f"{ln.strip()[:80]}: it needs three parts with a colon between them (the name: the words that mark it: what marks the answer)")
            continue
        name, words, unit = " ".join(m.group(1).split()), [w.strip() for w in m.group(2).split(",") if w.strip()], " ".join(m.group(3).split())
        low = unit.lower().rstrip(".")
        if name.lower() in seen:
            bad.append(f"{name}: " + ("Kit already reads that" if name.lower() in {s.lower() for s in SUBJECTS} else "it's there twice"))
            continue
        if not words or any(len(w) < 3 for w in words):
            bad.append(f"{name}: the words that mark it are each three letters or more")
            continue
        row = {"name": name, "words": words, "kind": "", "unit": "", "choices": []}
        if "|" in unit:
            row["kind"], row["choices"] = "choice", [c.strip() for c in unit.split("|") if c.strip()]
            if len(row["choices"]) < 2:
                bad.append(f"{name}: choices need two or more, with | between them")
                continue
        elif low in UNIT_MIN or low.rstrip("s") in UNIT_MIN or low in KIND_WORDS["time"]:
            row["kind"] = "time"
        else:
            row["kind"] = next((k for k, ws in KIND_WORDS.items() if low in ws), "count")
            if row["kind"] == "count":
                if not re.fullmatch(r"[A-Za-z][A-Za-z -]{0,24}", unit):
                    bad.append(f"{name}: {unit!r} isn't something Kit can read an answer by (a unit of time, %, a unit of your own, number, clock, place, or choices with | between them)")
                    continue
                row["unit"] = low
        seen.add(name.lower())
        out.append(row)
    return out, bad


def unread_said(bad):
    return f"{len(bad)} of your own questions in {OWN_FILE} couldn't be read: " + ("; ".join(bad) if len(bad) == 1 else "`kit-precedent answers --subjects` says why each") + "."


def load_own(kit, lines=(), fail=ValueError):
    """Your questions from memory/context/subjects.md, and the lines of the file that couldn't be read; then the ones in LINES (each a
    --subject), where one that can't be read is FAIL's to say, since you just typed it."""
    text, shut = "", []
    try:
        text = (pathlib.Path(kit) / OWN_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        pass
    except (OSError, UnicodeDecodeError) as ex:       # a file that's there and can't be read isn't one with no questions in it (1.10)
        shut = [f"the whole file ({type(ex).__name__}): save it as plain UTF-8 text you can open"]
    mine, bad = own(text)
    bad = shut + bad
    extra, wrong = own("\n".join("- " + ln.lstrip("-* ") for ln in lines), [x["name"] for x in mine])
    if wrong:
        raise fail("--subject " + wrong[0].lstrip("-* "))
    return mine + extra, bad


def _values(subj, plain):
    """[(where it starts, value, as shown)] for every answer of SUBJ's kind in a sentence."""
    kind, out = subj["kind"], []
    if kind == "time":
        for m in re.finditer(TIME, plain, re.I):
            unit = re.sub(r"(?i)^(?:hrs?|h)$", "hours", re.sub(r"(?i)^mins?$", "minutes", re.sub(r"(?i)^secs?$", "seconds", m.group(2))))
            out.append((m.start(), _minutes(m.group(1), m.group(2)), f"{m.group(1)} {unit}"))
    elif kind == "pct":
        out += [(m.start(), Exact(m.group(1)), f"{float(m.group(1)):g}%") for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", plain, re.I)]
    elif kind == "count":
        stem = re.escape(re.sub(r"s$", "", subj["unit"]))
        for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*-?\s*" + stem + r"(?:s|es)?\b", plain, re.I):
            n = Exact(m.group(1).replace(",", ""))
            out.append((m.start(), n, f"{n:g} {subj['unit']}"))
    elif kind == "number":
        out += [(m.start(), Exact(m.group(1).replace(",", "")), m.group(1)) for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?![\w%]|\.\d)", plain)]
    elif kind == "clock":
        m = ALWAYS.search(plain)
        if m:
            out.append((m.start(), "24x7", "24x7"))
        for m in SPAN.finditer(plain):
            h1, m1, half1, h2, m2, half2 = m.groups()
            half1, half2 = [(x or "").lower().replace(".", "") for x in (half1, half2)]
            if not (m1 or half1 or m2 or half2):
                continue                                  # "3-5" is a count; a window says its minutes or its am and pm
            if not half1 and half2 == "pm" and int(h1) < int(h2) < 12:
                half1 = "pm"
            a, b = _clock(h1, m1, half1), _clock(h2, m2, half2)
            if a is None or b is None:
                continue
            days = list(dict.fromkeys(d.group(1).capitalize() for d in WEEKDAY.finditer(plain)))
            shown = f"{a // 60:02d}:{a % 60:02d}-{b // 60 % 24:02d}:{b % 60:02d}" + (" " + ", ".join(days) if days else "")
            out.append((m.start(), shown, shown))
    elif kind == "place":
        for m in list(REGION.finditer(plain)) + list(PLACE.finditer(plain)) + list(COUNTRY.finditer(plain)):
            name = m.group(0)
            out.append((m.start(), re.sub(r"[\s-]+", " ", name.lower()), name))
    elif kind == "choice":
        for c in subj["choices"]:
            out += [(m.start(), c.lower(), c) for m in re.finditer(r"(?<![\w-])" + r"[\s-]+".join(re.escape(w) for w in c.split()) + r"(?![\w-])", plain, re.I)]
    return sorted(out, key=lambda v: v[0])


def own_facts(where, s, subjects):
    """What one sentence states of your own questions: the answer nearest the words that mark the question, in the same sentence and
    no more than 80 characters off. A place question takes every place the sentence names."""
    plain, out = s.replace("|", " "), []
    for subj in subjects:
        marks = [m for w in subj["words"] for m in re.finditer(r"(?<![\w-])" + r"[\s-]+".join(re.escape(x) for x in w.split()) + r"(?:s|es)?(?![\w-])", plain, re.I)]
        if not marks:
            continue
        vals = [v for v in _values(subj, plain) if asserted(plain, v[0])]
        if not vals:
            continue

        def off(v):
            return min(v[0] - m.end() if v[0] >= m.end() else m.start() - v[0] for m in marks)
        if subj["kind"] == "place":
            near = [v for v in vals if off(v) <= 80]
        else:
            best = min(vals, key=lambda v: (off(v), v[0]))
            mark = min(marks, key=lambda m: abs(best[0] - m.end()))
            between = plain[min(mark.end(), best[0]):max(mark.end(), best[0])]
            near = [best] if off(best) <= 80 and not PAST.search(between) else []
        seen = set()
        for _at, value, shown in near:
            if value not in seen:
                seen.add(value)
                out.append({"subject": subj["name"], "value": value, "shown": shown, "where": where, "text": s})
    return out


def units(blocks):
    """(where, section, one sentence or one table row) for every block that isn't a heading or in a section about what wasn't chosen."""
    import kit_doctext as doc
    for b in blocks:
        if b.kind == "heading" or ASIDE.search(b.section or ""):
            continue
        row = " | ".join(b.cells) if getattr(b, "cells", None) else b.text
        for s in ([row] if b.kind in ("row", "cell") else doc.sentences(b.text) or [b.text]):
            s = " ".join(s.split())
            if s:
                yield b.where, s


def facts(blocks, own=()):
    out = []

    def add(subject, value, shown, where, text):
        out.append({"subject": subject, "value": value, "shown": shown, "where": where, "text": text})
    for where, s in units(blocks):
        plain = s.replace("|", " ")
        out += own_facts(where, s, own) if own else []
        for name, rx, kind in NUMBERS:
            for m in rx.finditer(plain):
                g = [x for x in m.groups() if x]
                if not g or not asserted(plain, m.start()) or PAST.search(m.group(0)):
                    continue
                if kind == "time":
                    unit = re.sub(r"(?i)^(?:hrs?|h)$", "hours", re.sub(r"(?i)^mins?$", "minutes", re.sub(r"(?i)^secs?$", "seconds", g[1])))
                    add(name, _minutes(g[0], g[1]), f"{g[0]} {unit}", where, s)
                elif kind == "pct":
                    add(name, Exact(g[0]), f"{float(g[0]):g}%", where, s)
                else:
                    add(name, Exact(g[0]), g[0], where, s)
        for v, shown in hours_in(plain):
            add("support hours", v, shown, where, s)
        for m in list(REGION.finditer(plain)) + list(PLACE.finditer(plain)):
            if asserted(plain, m.start()):
                name = m.group(0)
                add("regions named", re.sub(r"[\s-]+", " ", name.lower()) if " " in name or name[:1].isupper() else name.lower(), name if " " in name or name[:1].isupper() else name.lower(), where, s)
        for subject, choices in CHOICES:
            for value, rx in choices:
                m = re.search(rx, plain, re.I)
                if m and asserted(plain, m.start()) and not re.search(r"\b(?:no|not|without|never)\b[^,;]{0,25}$", plain[:m.start()], re.I):
                    add(subject, value, value, where, s)
    return out


def answer(fact_list, same=None):
    """{subject: {value: [facts]}}; values that say the same thing are one (merged, over these facts or over every document's)."""
    same, out = same or merged([fact_list]), {}
    for f in fact_list:
        out.setdefault(f["subject"], {}).setdefault(same[f["subject"]][f["value"]], []).append(f)
    return out


def _side(subject, vals, sets=SETS):
    rows = sorted(vals.items(), key=lambda kv: str(kv[0]))
    if subject in sets and rows:
        return {"values": [fs[0]["shown"] for _v, fs in rows], "passages": [{"shown": ", ".join(fs[0]["shown"] for _v, fs in rows), "where": rows[0][1][0]["where"], "text": rows[0][1][0]["text"], "times": 1}]}
    return {"values": [fs[0]["shown"] for _v, fs in rows], "passages": [{"shown": fs[0]["shown"], "where": fs[0]["where"], "text": fs[0]["text"], "times": len(fs)} for _v, fs in rows]}


def compare(a, b, own=()):
    """A and B are fact lists. One row per subject either states, in SUBJECTS order, then yours (OWN) in the order you gave them."""
    same = merged([a, b])
    aa, ab, rows = answer(a, same), answer(b, same), []
    sets = SETS | {x["name"] for x in own if x["kind"] == "place"}
    for subject in SUBJECTS + tuple(x["name"] for x in own):
        va, vb = aa.get(subject, {}), ab.get(subject, {})
        if not va and not vb:
            continue
        ka, kb = set(va), set(vb)
        status = "only_a" if not vb else "only_b" if not va else "same" if ka == kb else "partly" if ka & kb else "different"
        row = {"subject": subject, "status": status, "a": _side(subject, va, sets), "b": _side(subject, vb, sets)}
        if status == "partly":
            row["only_a"], row["only_b"] = [va[k][0]["shown"] for k in sorted(ka - kb, key=str)], [vb[k][0]["shown"] for k in sorted(kb - ka, key=str)]
        rows.append(row)
    return rows


def across(docs, subject=None, own=()):
    """DOCS is [(project, file, fact list)]. Per subject, the documents grouped by the answer each gives; most-split first."""
    order = SUBJECTS + tuple(x["name"] for x in own)
    out, same = [], merged([fl for _p, _f, fl in docs])
    read = [(project, f, answer(fl, same)) for project, f, fl in docs]
    for subj in order:
        if subject and subj.lower() != subject.lower():
            continue
        groups = {}
        for project, f, got in read:
            vals = sorted(got.get(subj, {}).items(), key=lambda kv: str(kv[0]))
            if not vals:
                continue
            g = groups.setdefault(tuple(k for k, _fs in vals), {"shown": "", "said": [], "docs": []})
            said = ", ".join(fs[0]["shown"] for _k, fs in vals)
            if said not in g["said"]:
                g["said"].append(said)                   # "90 days" in one document and "3 months" in another are one answer, and both wordings are shown
            g["shown"] = " = ".join(g["said"])
            g["docs"].append({"project": project, "file": str(f), "where": vals[0][1][0]["where"], "text": vals[0][1][0]["text"]})
        if groups:
            answers = sorted(groups.values(), key=lambda g: (-len(g["docs"]), g["shown"]))
            for g in answers:
                del g["said"]
            out.append({"subject": subj, "answers": answers, "documents": sum(len(g["docs"]) for g in answers), "projects": len({d["project"] for g in answers for d in g["docs"]})})
    return sorted(out, key=lambda r: (-len(r["answers"]), order.index(r["subject"])))


# ------------------------------------------------------------------ the screens
WORD = {"same": "the same", "different": "THEY DISAGREE", "partly": "PARTLY THE SAME", "only_a": "only the first says", "only_b": "only the second says"}


def _clip(t, n=150):
    return t if len(t) <= n else t[:n - 3] + "..."


def cmd_two(argv):
    import kit_archdocs as ad
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, show_all = desk.flag(argv, "--json"), desk.flag(argv, "--all")
    mine, bad_lines = load_own(desk.kit(), desk.many(argv, "--subject"), desk.Fail)
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail('kit-iadrift two FIRST SECOND [--subject "NAME: words: unit"]... [--all] [--json]')
    fa, fb = facts(ad.read(argv[0]), mine), facts(ad.read(argv[1]), mine)
    rows = compare(fa, fb, mine)
    names = [pathlib.Path(a).name for a in argv]
    if names[0] == names[1]:
        names = [str(pathlib.Path(a)) for a in argv]
    bad = [r for r in rows if r["status"] in ("different", "partly")]
    if as_json:
        print(json.dumps({"first": names[0], "second": names[1], "rows": rows, "disagree": len(bad), "yours": [x["name"] for x in mine], "unread": bad_lines}, indent=1, ensure_ascii=False))
        return 1 if bad else 0
    both = [r for r in rows if r["status"] in ("same", "different", "partly")]
    print(f"{names[0]} and {names[1]}: " + (f"{desk.plural(len(both), 'thing')} both state, {len(bad)} stated differently." if both else "nothing Kit can read is stated by both."))
    w = max(len(n) for n in names)
    for r in rows:
        if r["status"] in ("same", "only_a", "only_b") and not show_all:
            continue
        print(f"{r['subject']}: {WORD[r['status']]}" + (f" (only the first: {', '.join(r['only_a']) or 'nothing'}; only the second: {', '.join(r['only_b']) or 'nothing'})" if r["status"] == "partly" else ""))
        for name, side in ((names[0], r["a"]), (names[1], r["b"])):
            for p in side["passages"]:
                print(f"  {name:<{w}}  {p['shown']}  {p['where']}: \"{_clip(p['text'])}\"" + (f"  (and {p['times'] - 1} more)" if p["times"] > 1 else ""))
    quiet = [r for r in rows if r["status"] in ("same", "only_a", "only_b")]
    if quiet and not show_all:
        same, one = [r["subject"] for r in quiet if r["status"] == "same"], [r["subject"] for r in quiet if r["status"] != "same"]
        print("Not shown: " + "; ".join(x for x in (f"the same in both: {', '.join(same)}" if same else "", f"stated by only one: {', '.join(one)}" if one else "") if x) + " (--all shows them)")
    print("Kit reads: " + ", ".join(SUBJECTS) + (". And yours: " + ", ".join(x["name"] for x in mine) if mine else "") + ". Matched by wording and numbers: check each passage in the document.")
    if bad_lines:
        print(unread_said(bad_lines))
    return 1 if bad else 0


KEPT = ".install/state/answers-by-month"


def by_doc(rows):
    """{subject: {document: its answer}} from across()'s rows: what a month's reading is kept as (1.9.10)."""
    return {r["subject"]: {d["file"]: g["shown"] for g in r["answers"] for d in g["docs"]} for r in rows}


def moved(then, now):
    """[{"subject", "was": [answers], "now": [answers], "by": [{"file", "was", "now"}]}] for each question whose set of answers isn't
    what it was, with the documents that moved it: one that says something else now, a new one, or one that's gone."""
    out = []
    for subj in sorted(set(then) | set(now)):
        a, b = then.get(subj, {}), now.get(subj, {})
        if sorted(set(a.values())) == sorted(set(b.values())):
            continue
        by = [{"file": f, "was": a.get(f, ""), "now": b.get(f, "")} for f in sorted(set(a) | set(b)) if a.get(f, "") != b.get(f, "")]
        out.append({"subject": subj, "was": sorted(set(a.values())), "now": sorted(set(b.values())), "by": by})
    return out


def cmd_answers(argv):
    import kit_archdocs as ad
    import kit_desk as desk
    import kit_undo
    argv = list(argv)
    keep, want_moved, since = desk.flag(argv, "--keep-now"), desk.flag(argv, "--moved"), desk.opt(argv, "--since")
    if desk.flag(argv, "--keep"):                          # every form of `answers` only reads: keeping is its own word
        raise desk.Fail("to keep this month's answers: kit-precedent keep-answers")
    if not keep:
        kit_undo.none("it only reads")
    project, as_json, show_all = desk.opt(argv, "--project"), desk.flag(argv, "--json"), desk.flag(argv, "--all")
    listing = desk.flag(argv, "--subjects")
    mine, bad_lines = load_own(desk.kit(), desk.many(argv, "--subject"), desk.Fail)
    if len(argv) > 1 or any(a.startswith("--") for a in argv) or (listing and argv):
        raise desk.Fail('kit-precedent answers ["SUBJECT"] [--project P] [--subject "NAME: words: unit"]... [--subjects] [--all] [--json] | answers --moved [--since YYYY-MM] [--json] | keep-answers')
    if listing:                                           # 1.9.9: what it reads, and what of yours
        said = {"time": "a length of time", "pct": "a percentage", "clock": "a time of day or a window", "place": "a region or a country", "number": "a number", "choice": "one of"}
        print("Kit reads an answer to: " + ", ".join(SUBJECTS) + ".")
        if mine:
            print(f"And to {len(mine)} of yours ({OWN_FILE}):")
            for x in mine:
                how = (said["choice"] + " " + ", ".join(x["choices"])) if x["kind"] == "choice" else f"a number of {x['unit']}" if x["kind"] == "count" else said[x["kind"]]
                print(f"  {x['name']}: marked by {', '.join(x['words'])}; the answer is {how}")
        else:
            print(f"None of yours yet. One takes a line in {OWN_FILE}:\n  - patch window: patch window, maintenance window: clock\n  - password length: password, passphrase: characters\n"
                  "  - where data may live: data residency, data may live: place\nWhat marks the answer: a unit of time, %, a unit of your own, number, clock, place, or the choices with | between them.")
        for b in bad_lines:
            print(f"Couldn't be read: {b}")
        return 1 if bad_lines else 0
    subject = argv[0].strip() if argv else None
    if subject:
        aka = {"hours": "support hours", "service hours": "support hours", "region": "regions named", "recovery time": "RTO", "recovery point": "RPO", "uptime": "availability", "tls": "TLS version", "aes": "AES key length", "backup": "backups"}
        subject = aka.get(subject.lower(), subject)
        if subject.lower() not in [s.lower() for s in SUBJECTS] + [x["name"].lower() for x in mine]:
            raise desk.Fail(f"Kit can't read an answer to {argv[0]!r}. It reads: {', '.join(SUBJECTS)}" + (", and yours: " + ", ".join(x["name"] for x in mine) if mine else "")
                            + f". A question of your own takes a line in {OWN_FILE} (kit-precedent answers --subjects shows how). For other words, `kit-precedent assume \"{argv[0]}\"` lists the documents that mention them")
    docs, unread = [], 0
    for pr, f in ad.docs(project=project):
        try:
            docs.append((pr, ad.rel(f), facts(ad.read(f), mine)))
        except desk.Fail:
            unread += 1
    if not docs:
        raise desk.Fail("no documents to read" + (f" in the project {project}" if project else " under the library's artifacts folder"))
    rows = across(docs, subject, mine)
    split = [r for r in rows if len(r["answers"]) > 1]
    if keep or want_moved:                                # 1.9.10: the answers kept month to month, and what moved them
        import datetime as dt

        import kit_day
        import kit_save
        if subject or project:
            raise desk.Fail("keeping a month's answers, and --moved, are for the whole library: leave the subject and --project off")
        folder, month = desk.kit() / KEPT, f"{kit_day.today():%Y-%m}"
        now = by_doc(rows)
        if keep:
            folder.mkdir(parents=True, exist_ok=True)
            if not (folder / ".gitignore").exists():
                kit_save.text(folder / ".gitignore", "*\n", 0o600)
            kit_save.text(folder / f"{month}.json", json.dumps({"month": month, "kept": kit_day.today().isoformat(), "answers": now}, indent=1, ensure_ascii=False, sort_keys=True) + "\n", 0o600)
            print(f"Kept as {month}'s answers: {desk.plural(len(now), 'question')} across {desk.plural(len(docs), 'document')}. kit-precedent answers --moved sets a later month against it.")
            return 0
        if since and not re.fullmatch(r"\d{4}-\d{2}", since):
            raise desk.Fail("--since is a month: 2026-11")
        have = sorted(p.stem for p in folder.glob("????-??.json")) if folder.is_dir() else []
        earlier = [m for m in have if m < month] if not since else [m for m in have if m == since]
        if not earlier:
            raise desk.Fail((f"no answers are kept for {since}" if since else "no earlier month's answers are kept yet") + (f" (kept: {', '.join(have)})" if have else "")
                            + ": kit-precedent keep-answers keeps this month's, and next month there's something to set against")
        try:
            then = json.loads((folder / f"{earlier[-1]}.json").read_text(encoding="utf-8"))["answers"]
        except (OSError, ValueError, KeyError):
            raise desk.Fail(f"{earlier[-1]}'s kept answers can't be read")
        got = moved(then, now)
        if as_json:
            print(json.dumps({"since": earlier[-1], "moved": got}, indent=1, ensure_ascii=False))
            return 0
        label = f"{dt.date.fromisoformat(earlier[-1] + '-01'):%B %Y}"
        if not got:
            print(f"No question's answers have moved since {label}'s were kept.")
            return 0
        print(f"{desk.plural(len(got), 'question')} whose answers moved since {label}:")
        for g in got:
            print(f"{g['subject']}: was {' | '.join(g['was']) or 'not stated'}; now {' | '.join(g['now']) or 'not stated'}")
            for d in g["by"]:
                print(f"    {d['file']}: " + (f"{d['was']} then, {d['now']} now" if d["was"] and d["now"] else f"new, and says {d['now']}" if d["now"] else f"said {d['was']}, and isn't read now"))
        print("A document that moved an answer may be right to: this shows which did. Read only.")
        return 1
    if as_json:
        print(json.dumps({"read": len(docs), "unread": unread, "questions": rows, "split": len(split), "yours": [x["name"] for x in mine], "unread_subjects": bad_lines}, indent=1, ensure_ascii=False))
        return 0
    where = f"the project {project}" if project else "the library"
    print(f"{desk.plural(len(docs), 'document')} read in {where}" + (f" ({unread} couldn't be read)" if unread else "") + ": "
          + (f"{desk.plural(len(split), 'question')} answered differently" + (f", of {len(rows)} that any document answers." if rows else ".") if rows else "none states anything Kit can read an answer to."))
    for r in rows:
        if len(r["answers"]) < 2 and not (show_all or subject):
            continue
        n = len(r["answers"])
        print(f"{r['subject']}: " + (f"{n} answers" if n > 1 else "one answer") + f" in {desk.plural(r['documents'], 'document')}" + (f", {desk.plural(r['projects'], 'project')}" if not project else ""))
        for g in r["answers"]:
            print(f"  {g['shown']} ({len(g['docs'])})")
            for d in g["docs"][:8]:
                print(f"    {d['file']}  {d['where']}: \"{_clip(d['text'], 130)}\"")
            if len(g["docs"]) > 8:
                print(f"    and {len(g['docs']) - 8} more")
    agreed = [r["subject"] for r in rows if len(r["answers"]) < 2]
    if agreed and not (show_all or subject):
        print(f"One answer everywhere it's stated: {', '.join(agreed)} (--all shows them)")
    if bad_lines:
        print(unread_said(bad_lines))
    print("Two systems can rightly have different answers: this shows where they differ, and you say which matter. Read only.")
    return 0
