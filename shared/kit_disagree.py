"""kit_disagree: what a document states, and where two of them state it differently (1.9.8).

  kit-iadrift two A B [--all] [--json]
        two documents that disagree: the hours, the regions, the recovery targets and the like that both state, read from each
        and set side by side, each with its passage. Any two documents, not only an IA and its design.
  kit-precedent answers ["SUBJECT"] [--project P] [--all] [--json]
        the same answer to every team: across the newest version of each document in the library, the questions two of them
        answer differently: each answer, and the documents (and projects) that give it.

  facts(blocks)             [{"subject", "value", "shown", "where", "text"}]: what a document states, one per statement
  SUBJECTS                  the questions it can read an answer to, in the order they're shown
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


def _minutes(n, unit):
    u = unit.lower().rstrip("s") or "minute"
    return round(float(n) * UNIT_MIN.get(u, UNIT_MIN.get(u[:1], 1)), 4)


def near(x, y):
    return x == y or (isinstance(x, float) and isinstance(y, float) and abs(x - y) <= NEAR * max(abs(x), abs(y)))


def snap(v, seen):
    """V, or the value already in SEEN that says the same thing."""
    return next((k for k in seen if near(k, v)), v)


def _clock(h, mm, half):
    h = int(h)
    if h > 24 or int(mm or 0) > 59:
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
        shown = f"{a // 60:02d}:{a % 60:02d}-{b // 60 % 24:02d}:{b % 60:02d}" + (f" {days}" if days else "")
        out.append((shown, shown))
    if not out and BUSINESS.search(s):
        out.append(("business hours", "business hours"))
    return out


def asserted(s, at):
    """False when the clause the match sits in rejects it, or speaks of how things were."""
    before = CLAUSE.split(s[:at])[-1]
    return not REJECTED.search(before[-60:])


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


def facts(blocks):
    out = []

    def add(subject, value, shown, where, text):
        out.append({"subject": subject, "value": value, "shown": shown, "where": where, "text": text})
    for where, s in units(blocks):
        plain = s.replace("|", " ")
        for name, rx, kind in NUMBERS:
            for m in rx.finditer(plain):
                g = [x for x in m.groups() if x]
                if not g or not asserted(plain, m.start()) or PAST.search(m.group(0)):
                    continue
                if kind == "time":
                    unit = re.sub(r"(?i)^(?:hrs?|h)$", "hours", re.sub(r"(?i)^mins?$", "minutes", re.sub(r"(?i)^secs?$", "seconds", g[1])))
                    add(name, _minutes(g[0], g[1]), f"{g[0]} {unit}", where, s)
                elif kind == "pct":
                    add(name, float(g[0]), f"{float(g[0]):g}%", where, s)
                else:
                    add(name, float(g[0]), g[0], where, s)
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


def answer(fact_list, seen=None):
    """{subject: {value: [facts]}}; a value within a hair of one already there (or in SEEN[subject]) is that one."""
    out = {}
    for f in fact_list:
        vals = out.setdefault(f["subject"], {})
        v = snap(f["value"], list(vals) + list((seen or {}).get(f["subject"], ())))
        vals.setdefault(v, []).append(f)
    return out


def _side(subject, vals):
    rows = sorted(vals.items(), key=lambda kv: str(kv[0]))
    if subject in SETS and rows:
        return {"values": [fs[0]["shown"] for _v, fs in rows], "passages": [{"shown": ", ".join(fs[0]["shown"] for _v, fs in rows), "where": rows[0][1][0]["where"], "text": rows[0][1][0]["text"], "times": 1}]}
    return {"values": [fs[0]["shown"] for _v, fs in rows], "passages": [{"shown": fs[0]["shown"], "where": fs[0]["where"], "text": fs[0]["text"], "times": len(fs)} for _v, fs in rows]}


def compare(a, b):
    """A and B are fact lists. One row per subject either states, in SUBJECTS order."""
    aa = answer(a)
    ab, rows = answer(b, aa), []
    for subject in SUBJECTS:
        va, vb = aa.get(subject, {}), ab.get(subject, {})
        if not va and not vb:
            continue
        ka, kb = set(va), set(vb)
        status = "only_a" if not vb else "only_b" if not va else "same" if ka == kb else "partly" if ka & kb else "different"
        row = {"subject": subject, "status": status, "a": _side(subject, va), "b": _side(subject, vb)}
        if status == "partly":
            row["only_a"], row["only_b"] = [va[k][0]["shown"] for k in sorted(ka - kb, key=str)], [vb[k][0]["shown"] for k in sorted(kb - ka, key=str)]
        rows.append(row)
    return rows


def across(docs, subject=None):
    """DOCS is [(project, file, fact list)]. Per subject, the documents grouped by the answer each gives; most-split first."""
    out, seen = [], {}
    read = []
    for project, f, fl in docs:
        got = answer(fl, seen)
        for subj, vals in got.items():
            seen.setdefault(subj, [])
            seen[subj] += [v for v in vals if v not in seen[subj]]
        read.append((project, f, got))
    for subj in SUBJECTS:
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
    return sorted(out, key=lambda r: (-len(r["answers"]), SUBJECTS.index(r["subject"])))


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
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-iadrift two FIRST SECOND [--all] [--json]")
    fa, fb = facts(ad.read(argv[0])), facts(ad.read(argv[1]))
    rows = compare(fa, fb)
    names = [pathlib.Path(a).name for a in argv]
    if names[0] == names[1]:
        names = [str(pathlib.Path(a)) for a in argv]
    bad = [r for r in rows if r["status"] in ("different", "partly")]
    if as_json:
        print(json.dumps({"first": names[0], "second": names[1], "rows": rows, "disagree": len(bad)}, indent=1, ensure_ascii=False))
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
    print("Kit reads: " + ", ".join(SUBJECTS) + ". Matched by wording and numbers: check each passage in the document.")
    return 1 if bad else 0


def cmd_answers(argv):
    import kit_archdocs as ad
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    project, as_json, show_all = desk.opt(argv, "--project"), desk.flag(argv, "--json"), desk.flag(argv, "--all")
    if len(argv) > 1 or any(a.startswith("--") for a in argv):
        raise desk.Fail('kit-precedent answers ["SUBJECT"] [--project P] [--all] [--json]')
    subject = argv[0].strip() if argv else None
    if subject:
        aka = {"hours": "support hours", "service hours": "support hours", "region": "regions named", "recovery time": "RTO", "recovery point": "RPO", "uptime": "availability", "tls": "TLS version", "aes": "AES key length", "backup": "backups"}
        subject = aka.get(subject.lower(), subject)
        if subject.lower() not in [s.lower() for s in SUBJECTS]:
            raise desk.Fail(f"Kit can't read an answer to {argv[0]!r}. It reads: {', '.join(SUBJECTS)}. For other words, `kit-precedent assume \"{argv[0]}\"` lists the documents that mention them")
    docs, unread = [], 0
    for pr, f in ad.docs(project=project):
        try:
            docs.append((pr, ad.rel(f), facts(ad.read(f))))
        except desk.Fail:
            unread += 1
    if not docs:
        raise desk.Fail("no documents to read" + (f" in the project {project}" if project else " under the library's artifacts folder"))
    rows = across(docs, subject)
    split = [r for r in rows if len(r["answers"]) > 1]
    if as_json:
        print(json.dumps({"read": len(docs), "unread": unread, "questions": rows, "split": len(split)}, indent=1, ensure_ascii=False))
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
    print("Two systems can rightly have different answers: this shows where they differ, and you say which matter. Read only.")
    return 0
