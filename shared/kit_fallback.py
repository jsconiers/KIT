"""kit_fallback: is the fallback big enough? (1.9.13), for `kit-recovery fallback`.

  read(units)     what a plan states: {"does": [...], "least": [...], "normal": [...], "share": [...], "named": [...], "tested": [...]}
  judge(found)    [{"thing", "verdict": big enough | too small | depends | can't be told, "why", "does", "least"}], and what's missing

The fallback's own throughput beside the least work the plan expects of it, in one unit (kit_rates). What it does is a rate in a
sentence or a section about the fallback, the standby, or working by hand; the least is a rate there with "at least", "must", or
"minimum". Orders and payments aren't added up or converted, a rate for each person counts only when the plan says how many people, and
a day against an hour is said in hours of work rather than guessed. A share of a load the plan gives more than one figure for (this year's
peak and next year's) is worked out for each: when they don't agree it depends, and both are shown (1.10). By the words, for you to check. Read only.
"""
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg
import kit_doctext as doc
import kit_rates as kr

FB = re.compile(r"(?i)\bfall(?:s|ing)?[- ]?backs?\b|\bstand-?by\b|\bdegraded\b|\bcontingency\b|\bwork-?arounds?\b|\bmanual(?:ly)?\b|\bby hand\b|\bon paper\b|\bpaper (?:form|process|ticket)s?\b|\b(?:secondary|backup|recovery|DR|alternate) (?:site|path|route|region|system|process|link|centre|center)\b")
HEAD = re.compile(r"\bDR\b|(?i:\bdisaster recovery\b)")          # a section's name, where the word alone is enough
DOWN = re.compile(r"(?i)\b(?:in|during|through) (?:an? |the )?(?:outage|incident|failure|disruption)\b|\b(?:while|when|if|until)\b[^.;]{0,50}\b(?:down|unavailable|out|offline|fails?|failed|restored|back)\b")
LEAST = re.compile(r"(?i)\bat least\b|\bminimum\b|\bmin\.|\bmust\b|\bneeds?\b|\bha(?:s|ve) to\b|\brequire[sd]?\b|\bno (?:fewer|less) than\b|\bthe least\b")
NORMAL = re.compile(r"(?i)\bnormal(?:ly)?\b|\busual(?:ly)?\b|\baverages?\b|\btypical(?:ly)?\b|\bpeaks?\b|\bbusiest\b|\bbusiness as usual\b|\bprimary\b|\bin production\b|\bday to day\b")
SHARE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(?:%|percent\b)\s*(?:of\s+)?(?:the\s+|our\s+)?((?:normal|usual|full|peak|average|typical|primary|production)\b[^.,;]{0,30})")
TESTED = re.compile(r"(?i)\b(?:tested|measured|rehearsed|exercised|proven|timed|load[- ]test(?:ed)?|drill(?:ed)?)\b")
UNTESTED = re.compile(r"(?i)\b(?:not|never|n't|hasn't|yet to be|to be|will be|un|should be|before it is|needs? to be)\W*(?:been\W+|yet\W+|be\W+)*$")
CUT = re.compile(r"[;:()]|,\s+(?:and|but|while|so|yet|against)\b|\b(?:but|while|whereas|against)\b")
WHO = r"(?:person|clerk|operator|agent|teller|analyst|worker|trader|nurse|member|node|server|instance|line|station|desk)"
EACH = re.compile(r"(?i)\b(?:each|every|per|an?)\s+(" + WHO + r")\b|\b(?:for|by) each (" + WHO + r")\b|\b(" + WHO + r")s? each\b")
COUNT = r"(?i)\b(\d{1,4}|" + "|".join(k for k in doc.NUMWORDS if " " not in k) + r")\s+(?:\w+\s+)?"
UNIT_ORDER = ("second", "minute", "hour", "day")


def _clause(s, at):
    a = max([m.end() for m in CUT.finditer(s) if m.end() <= at] or [0])
    b = min([m.start() for m in CUT.finditer(s) if m.start() >= at] or [len(s)])
    return s[a:b]


def read(units):
    out = {"does": [], "least": [], "normal": [], "share": [], "named": [], "tested": [], "untested": []}
    for where, s in units:
        plain = s.replace("|", " ")
        here = bool(FB.search(plain) or FB.search(where) or HEAD.search(where))
        if here:
            if FB.search(plain):
                out["named"].append((where, s))
            for m in TESTED.finditer(plain):
                out["untested" if UNTESTED.search(plain[:m.start()]) else "tested"].append((where, s))
        got = kr.rates(plain)
        for r in got:
            c = _clause(plain, r["at"])
            row = dict(r, where=where, text=s, each="", people=None)
            if NORMAL.search(c) and not (FB.search(c) and not SHARE.search(c)):
                out["normal"].append(row)
            elif LEAST.search(c) and (here or DOWN.search(plain)):
                out["least"].append(row)
            elif here:
                who = EACH.search(re.sub(r"(?i)\ban?\s+(?=(?:second|minute|hour|day)\b)", "", c))
                row["each"] = next((g.lower() for g in who.groups() if g), "") if who else ""
                out["does"].append(row)
        m = SHARE.search(plain)
        if m and here and not LEAST.search(_clause(plain, m.start())):
            out["share"].append({"pct": float(m.group(1)), "of": " ".join(m.group(2).split()), "where": where, "text": s, "said": " ".join(m.group(0).split())})
    for r in out["does"]:
        if r["each"]:
            many = r"(?:" + re.escape(r["each"]) + r"s" + (r"|people" if r["each"] == "person" else "") + r")\b"
            said = {int(m.group(1)) if m.group(1).isdigit() else doc.NUMWORDS[m.group(1).lower()] for w, s in units if FB.search(s) or FB.search(w) for m in re.finditer(COUNT + many, s)}
            r["people"] = said.pop() if len(said) == 1 else None
    return out


def _unit(rows):
    """The unit to say them all in: the smallest one used, so nothing is rounded into a day."""
    return min((r["unit"] for r in rows), key=UNIT_ORDER.index)


def _beside(low, top, thing):
    """(verdict, why) for one figure of what the fallback does beside the least it has to do."""
    if not top["a_day"]:
        return "can't be told", f"the least it has to do is given as {top['said']}, which asks nothing of it"
    if not low["a_day"]:
        return "too small", f"it does none ({low.get('how') or low['said']}), and the least is {top['said']}"
    u = _unit([low, top])
    a, b = (kr.shown(x["a_day"], thing, u) for x in (low, top))
    if (low["unit"] == "day") != (top["unit"] == "day"):
        if low["unit"] == "day":
            hours = low["a_day"] / (top["a_day"] / 24)
            return "big enough" if hours >= 24 else "depends", f"{low.get('how') or low['said']} lasts {kr.num(hours)} hours at {top['said']}" + ("" if hours >= 24 else ": enough only if the work comes in no more hours than that a day")
        hours = top["a_day"] / (low["a_day"] / 24)
        return "too small" if hours > 24 else "depends", (f"{low.get('how') or low['said']} takes {kr.num(hours)} hours to do {top['said']}"
                                                          + (", and a day has 24" if hours > 24 else ": enough only if the fallback works that long every day"))
    if low["a_day"] + 1e-6 >= top["a_day"]:
        return "big enough", f"it does {a}, and the least is {b}"
    return "too small", f"it does {a}, and the least is {b}: {kr.shown(top['a_day'] - low['a_day'], thing, u)} are left undone ({kr.num(100 * low['a_day'] / top['a_day'])}% of it is done)"


def _of(share, normal):
    """The loads a share is a share of: the ones its own word names, by the word nearest before each figure first, and every different figure."""
    kind = re.compile(r"(?i)\b" + re.escape(share["of"].split()[0]))
    for named in (lambda n: kind.match((NORMAL.findall(n["text"].replace("|", " ")[:n["at"]]) or [""])[-1]), lambda n: kind.search(n["text"]), lambda n: True):
        of = [n for n in normal if named(n)]
        if of:
            return list({(n["thing"], round(n["a_day"], 6)): n for n in reversed(of)}.values())[::-1]
    return []


def judge(found):
    out, missing = [], []
    does, normal = [dict(r) for r in found["does"]], {r["thing"]: r for r in found["normal"]}
    for r in does:
        if r["each"]:
            if r["people"]:
                r["a_day"] *= r["people"]
                r["how"] = f"{r['said']} for each {r['each']}, by {r['people']}"
            else:
                r["alone"] = True
    for i, sh in enumerate(found["share"]):
        of = _of(sh, found["normal"])
        for n in of:
            does.append(dict(n, a_day=n["a_day"] * sh["pct"] / 100, how=f"{sh['said']}, stated as {n['said']}", where=sh["where"], text=sh["text"], each="", people=None, share=i))
        if not of:
            missing.append(f"what {sh['of']} is, as so many in an hour or a day: the fallback is given only as {sh['said']} ({sh['where']})")
    things = list(dict.fromkeys(r["thing"] for r in does + found["least"]))
    for thing in things:
        have, want = [r for r in does if r["thing"] == thing], [r for r in found["least"] if r["thing"] == thing]
        many = "data" if thing == "byte" else kr.shown(2 * 86400, thing, "second").split(" ")[1]
        row = {"thing": many, "does": have, "least": want, "verdict": "can't be told", "why": ""}
        out.append(row)
        if not want:
            row["why"] = "the plan doesn't say the least it has to do"
            missing.append(f"the least number of {many} the fallback has to do" + (f" (it says what's normal, {normal[thing]['said']}, which isn't the same)" if thing in normal else ""))
            continue
        if not have:
            others = sorted({r["thing"] for r in does if r["thing"] != thing})
            row["why"] = "the plan doesn't say how many the fallback does" + (f"; it's stated in {', '.join(kr.shown(2 * 86400, o, 'second').split(' ')[1] if o != 'byte' else 'data' for o in others)}, and nothing says how many {many} that is" if others else "")
            missing.append(f"how many {many} the fallback does")
            continue
        whole = [r for r in have if not r.get("alone")]
        if not whole:
            row["why"] = f"it's stated for each {have[0]['each']}, and how many there are isn't said"
            missing.append(f"how many {have[0]['each']}s work the fallback")
            continue
        low, top = min(whole, key=lambda r: r["a_day"]), max(want, key=lambda r: r["a_day"])
        most = {}                  # a share of a load given twice is one figure or the other: the best it could be is the larger of each
        for n, r in enumerate(whole):
            key = r.get("share", f"own {n}")
            most[key] = max(most.get(key, r), r, key=lambda r: r["a_day"])
        best = min(most.values(), key=lambda r: r["a_day"])
        row["verdict"], row["why"] = _beside(low, top, thing)
        other = _beside(best, top, thing)
        if other[0] != row["verdict"]:
            row["why"] = f"the plan gives more than one load to take a share of: {low.get('how') or low['said']} is {row['verdict']} ({row['why']}); {best.get('how') or best['said']} is {other[0]} ({other[1]})"
            row["verdict"] = "depends"
            missing.append("which of those loads the fallback has to meet")
        elif row["verdict"] == "can't be told":
            missing.append(f"the least number of {many} the fallback has to do")
        if (low["unit"] == "day") != (top["unit"] == "day") and "depends" in (other[0], _beside(low, top, thing)[0]):
            missing.append("how many hours a day the fallback works")
    if does or found["share"]:
        if found["untested"] and not found["tested"]:
            missing.append(f"what it really does: the plan says it isn't tested ({found['untested'][0][0]})")
        elif not found["tested"]:
            missing.append("what it really does: nothing says the fallback's figure was ever tested or measured")
    return out, list(dict.fromkeys(missing))


def cmd_fallback(argv):
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    if not argv or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-recovery fallback DOCUMENT [DOCUMENT ...] [--json]")
    names = [pathlib.Path(a).name for a in argv]
    units = [((f"{n}: " if len(argv) > 1 else "") + w, s) for a, n in zip(argv, names) for w, s in kg.units(ad.read(a))]
    found = read(units)
    rows, missing = judge(found)
    ok = bool(rows) and all(r["verdict"] == "big enough" for r in rows)
    if as_json:
        keep = ("said", "a_day", "unit", "how", "where", "text")
        print(json.dumps({"documents": names, "rows": [dict(r, does=[{k: x.get(k) for k in keep} for x in r["does"]], least=[{k: x.get(k) for k in keep} for x in r["least"]]) for r in rows],
                          "never_stated_or_measured": missing}, indent=1, ensure_ascii=False))
        return 0 if ok else 1
    print(f"Is the fallback big enough? {', '.join(names)}")
    if not rows:
        print("No throughput is stated for a fallback, and no least work for it" + (". It's named in:" if found["named"] else ", and no fallback is named in words Kit knows."))
        for w, s in found["named"][:4]:
            print(f"  {w}: \"{kd.clip(s, 150)}\"")
    for r in rows:
        print(f"{r['thing']}: {r['verdict'].upper()}: {r['why']}")
        for word, side in (("fallback", r["does"]), ("least", r["least"])):
            for x in side:
                print(f"  {word:<8}  {x.get('how') or x['said']}  {x['where']}: \"{kd.clip(x['text'], 150)}\"")
    if missing:
        print("Never stated or measured:")
        for m in missing:
            print(f"  - {m}")
    if rows:
        print("Read by the words, and a stated figure isn't a measured one: check each passage.")
    return 0 if ok else 1
