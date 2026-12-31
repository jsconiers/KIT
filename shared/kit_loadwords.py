"""kit_loadwords: the load figures of a capacity review, in one unit and by what they measure (1.10), for `kit-sizing units` and `loads`.
Work content. Read only.

  kit-sizing units DOCUMENT [DOCUMENT ...] [--in second|minute|hour|day] [--json]
        every quantity given by the second, minute, hour or day, set to one unit beside the original words.
  kit-sizing loads DOCUMENT [DOCUMENT ...] [--json]
        each load figure with whether it's a peak or an average and the window it was measured over, and the places that set one
        against the other. Exit 1 when some do.

  found(units)      [{... a row of kit_rates.rates, "where", "text", "kind": peak | average | most it can do | "", "window"}]
  mixed(rows)       [(a, b, why)]: two figures one sentence sets side by side that don't measure the same thing

The rates are kit_rates' own: a day is all 24 hours of it, a month isn't read, and orders aren't turned into messages. What a figure
measures is what its own clause says; one that doesn't say is listed as not saying, never taken for an average.
"""
import collections
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg
import kit_fallback as kf
import kit_rates as kr

ORDER = kf.UNIT_ORDER
LEFT = re.compile(r"(?i)(?<![\d.,$£€])\d[\d,.]*\s*(?:k|m|bn|thousand|million|billion)?\s+(?:[a-z][\w-]*\s+){1,3}(?:per|/|an?|each|every)\s*(?:week|month|quarter|year)\b")
PEAK = re.compile(r"(?i)\bpeaks?\b|\bbusiest\b|\bspikes?\b|\bburst(?:s|ing)?\b|\bhighest\b|\bworst[- ]case\b|\bmax(?:imum)?\b|\bp9\d(?:\.\d+)?\b|\b9\d(?:\.\d+)?th percentile\b")
MEAN = re.compile(r"(?i)\baverag(?:es?|ing)\b|\bmean\b|\btypical(?:ly)?\b|\busual(?:ly)?\b|\bnormal(?:ly)?\b|\bon a normal day\b|\bmedian\b|\bp50\b|\bsustained\b")
CAN = re.compile(r"(?i)\bcapacity\b|\bcan (?:handle|take|carry|do|process|serve)\b|\bhandles?\b|\bsized (?:for|at|to)\b|\brated\b|\blimit(?:ed)?\b|\bthrottl\w+\b|\bsupports?\b|\bup to\b")
SPAN = r"(?:\d+(?:\.\d+)?|one|two|three|five|ten|fifteen|thirty|a|an|the)?[- ]?(?:busiest |peak |worst |rolling |single )?(?:\d+[- ])?(?:seconds?|minutes?|mins?|hours?|days?|weeks?|months?|quarters?|years?)"
WINDOW = re.compile(r"(?i)\b(?:measured |averaged |taken |sampled )?(?:over|across|during|within|in|for)\s+(" + SPAN + r")\b(?:\s+(?:window|period|interval))?|\b(" + r"(?:busiest|peak|worst) (?:second|minute|hour|day|week|month)" + r")\b|\b(\d+[- ](?:second|minute|hour|day)) (?:average|peak|window|interval|samples?)\b")
AGAINST = re.compile(r"(?i)\bagainst\b|\bcompared (?:to|with)\b|\bversus\b|\bvs\.?(?=\s)|\bthan\b|\bexceeds?\b|\bcovers?\b|\bheadroom\b|\bmeets?\b|\benough\b|\babove\b|\bbelow\b|\bwithin\b|\btimes\b|\bwhile\b|\bso\b")


def _part(s, at):
    """The words that go with the figure at AT: its own clause, and no further than the figure on either side of it."""
    others = [(r["at"], r["end"]) for r in kr.rates(s) if r["at"] != at]
    a = max([0] + [e for _b, e in others if e <= at])
    b = min([len(s)] + [x for x, _e in others if x > at])
    cuts = [m for m in re.finditer(r"[;:()]|,\s|\b(?:but|while|whereas|against|than|versus|compared)\b", s)]
    a = max([a] + [m.end() for m in cuts if m.end() <= at])
    b = min([b] + [m.start() for m in cuts if m.start() > at and not re.match(r"[,(]\s*(?:measured|averaged|taken|sampled|over|in|p9)", s[m.start():])])
    return s[a:b]


def found(units):
    out = []
    for where, s in units:
        plain = s.replace("|", " ; ") if "|" in s else s
        for r in kr.rates(plain):
            c = _part(plain, r["at"])
            row = " ".join(plain.split(";")[:1]) if "|" in s else ""          # a table row's first cell says what the row is about
            look = c if PEAK.search(c) or MEAN.search(c) or CAN.search(c) else row or c
            kinds = [k for k, rx in (("peak", PEAK), ("average", MEAN)) if rx.search(look)]
            can = bool(CAN.search(look)) and not kinds
            rest = c.replace(r["said"], " ")
            w = WINDOW.search(rest)
            win = next((g for g in w.groups() if g), "") if w else ""
            out.append(dict(r, where=where, text=s, kind="can do" if can else kinds[0] if len(kinds) == 1 else "both" if kinds else "", window=" ".join(re.sub(r"(?i)^(?:the|an?)\s+", "", win).split())))
    return out


def mixed(rows):
    out, by = [], collections.OrderedDict()
    for r in rows:
        by.setdefault((r["where"], r["text"]), []).append(r)
    for (_w, text), got in by.items():
        for i, a in enumerate(got):
            for b in got[i + 1:]:
                if a["thing"] != b["thing"] or not (AGAINST.search(text) or "|" in text):
                    continue
                if {a["kind"], b["kind"]} == {"peak", "average"}:
                    out.append((a, b, "a peak against an average"))
                elif a["kind"] == b["kind"] == "peak" and a["window"] and b["window"] and a["window"].lower() != b["window"].lower():
                    out.append((a, b, f"two peaks measured over different windows ({a['window']}, {b['window']})"))
                elif {a["kind"], b["kind"]} == {"average", "can do"}:
                    out.append((a, b, "what it can do against an average, which says nothing about the busiest moment"))
    return out


def _read(argv):
    names = [pathlib.Path(a).name for a in argv]
    return names, [((f"{n}: " if len(argv) > 1 else "") + w, s) for a, n in zip(argv, names) for w, s in kg.units(ad.read(a))]


def _many(thing):
    return "data" if thing == "byte" else kr.shown(2 * 86400, thing, "second").split(" ")[1]


def cmd_units(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, unit = desk.flag(argv, "--json"), desk.opt(argv, "--in")
    if not argv or any(a.startswith("--") for a in argv) or unit and unit.rstrip("s") not in ORDER:
        raise desk.Fail("kit-sizing units DOCUMENT [DOCUMENT ...] [--in second|minute|hour|day] [--json]")
    names, units = _read(argv)
    rows = found(units)
    left = [(w, " ".join(m.group(0).split())) for w, s in units for m in LEFT.finditer(s)]
    unit = unit.rstrip("s") if unit else min((r["unit"] for r in rows), key=ORDER.index) if rows else ""
    if as_json:
        print(json.dumps({"documents": names, "unit": unit, "rows": [{"thing": _many(r["thing"]), "in_one_unit": kr.shown(r["a_day"], r["thing"], unit), "said": r["said"], "where": r["where"], "even_spread": (r["unit"] == "day") != (unit == "day")} for r in rows],
                          "left_alone": [{"where": w, "said": s} for w, s in left]}, indent=1, ensure_ascii=False))
        return 0
    if rows:
        print(f"By the {unit}: {', '.join(names)}")
    else:
        print(f"No quantity by the second, minute, hour or day in {', '.join(names)}.")
    spread = False
    for thing in dict.fromkeys(r["thing"] for r in rows):
        mine = sorted((r for r in rows if r["thing"] == thing), key=lambda r: -r["a_day"])
        print(f"{_many(thing).capitalize()}:")
        for r in mine:
            even = (r["unit"] == "day") != (unit == "day")
            spread = spread or even
            print(f"  {kr.shown(r['a_day'], thing, unit) + (' *' if even else ''):<28}  \"{r['said']}\"  {r['where']}")
    if spread:
        print("* A day is taken as all 24 hours of it, evenly: the busiest hour is higher, and work done in 8 hours is three times the figure.")
    if left:
        print("Left alone, since weeks and months hold no fixed number of working hours:")
        for w, s in left[:8]:
            print(f"  \"{s}\"  {w}")
    if len({r["thing"] for r in rows}) > 1:
        print("Different things aren't turned into each other: the document has to say how many of one make the other.")
    return 0


def cmd_loads(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    if not argv or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-sizing loads DOCUMENT [DOCUMENT ...] [--json]")
    names, units = _read(argv)
    rows = found(units)
    bad = mixed(rows)
    if as_json:
        keep = ("thing", "said", "kind", "window", "where", "text")
        print(json.dumps({"documents": names, "figures": [{k: r[k] for k in keep} for r in rows], "mixed": [{"a": a["said"], "b": b["said"], "why": why, "where": a["where"], "text": a["text"]} for a, b, why in bad]}, indent=1, ensure_ascii=False))
        return 1 if bad else 0
    if not rows:
        print(f"No load figure by the second, minute, hour or day in {', '.join(names)}.")
        return 0
    if bad:
        print(f"Set side by side, and not the same measure ({len(bad)}):")
        for a, b, why in bad:
            print(f"  {a['said']} and {b['said']}: {why}\n    {a['where']}: \"{kd.clip(a['text'], 170)}\"")
    for kind, head in (("peak", "Peak"), ("average", "Average"), ("can do", "What something can do"), ("both", "Said to be both"), ("", "Doesn't say which")):
        got = [r for r in rows if r["kind"] == kind]
        if got:
            print(f"{head} ({len(got)}):")
            for r in got:
                print(f"  {r['said']}, {'over ' + r['window'] if r['window'] else 'the window is not said'}  {r['where']}")
    quiet = sum(1 for r in rows if not r["window"])
    print(f"{desk.plural(len(rows), 'figure')}, {quiet} with no window. By the words in each figure's own clause: a peak hour named in another sentence isn't tied to it, and Kit hasn't measured anything.")
    return 1 if bad else 0
