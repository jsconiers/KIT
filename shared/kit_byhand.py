"""kit_byhand: the manual work nobody draws (1.9.13), for `kit-diagtext manual`.

  steps(units)          [{"kind", "words", "from", "to", "how_often", "where", "text", "also"}]: each retyping, spreadsheet carried over, file
                        sent by e-mail, and check by phone that a design or a process describes, with the sentence it came from
  count(rows)           (how many one transaction goes through, how many only in some cases, how many once for a whole batch)
  on(rows, pages)       what the diagrams draw of each: no line, a line that doesn't say it's by hand, or one that does

A step the text says a machine does ("exported automatically", "a nightly job"), says is ending ("no longer rekeyed"), or weighs as an
option isn't counted. It counts what the words say: a step the text leaves out can't be seen, and one told in two places is counted
once when the two are close. Read only.
"""
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg
import kit_doctext as doc

FILE = r"(?:files?|spreadsheets?|workbooks?|reports?|forms?|attachments?|pdfs?|csvs?|extracts?|lists?|sheets?|documents?|cop(?:y|ies)|scans?|templates?)"
SHEET = r"(?:spreadsheets?|excel|workbooks?|csvs?|google sheets?)"
GAP = r"[^.;:]{0,60}?"
KINDS = (
    ("phone confirmation", r"\b(?:phones?|phoned|telephones?|telephoned|calls?|called|rings?|rang)\b(?! ?(?:number|back-?end|stack|cent))(?![^.;:]{0,40}\b(?:api|service|function|method|endpoint|webhook)\b)" + GAP + r"\b(?:confirm\w*|verif\w*|check\w*|approv\w*|agree\w*|read(?:s|ing)? (?:back|out)|ask\w*|tell\w*)\b"
                           r"|\b(?:confirm\w*|verif\w*|check\w*|approv\w*|agreed)\b" + GAP + r"\b(?:by|over the|on the|with a) (?:phone|telephone|call|phone call)\b"),
    ("e-mailed file", r"\be-?mail(?:s|ed|ing)?\b[^.;:]{0,40}?\b" + FILE + r"\b|\b(?:sen(?:ds?|t|ding)|attach\w*|return(?:s|ed)?|forward(?:s|ed)?)\b[^.;:]{0,60}?\b(?:by|via|over|in an?|to an?) e-?mail\b|\b" + FILE + r"\b[^.;:]{0,30}?\b(?:is|are|gets?) e-?mailed\b"),
    ("spreadsheet", r"\b(?:export\w*|download\w*|upload\w*|import\w*|sav(?:es?|ed|ing)|cop(?:y|ies|ied|ying)|paste[sd]?|pasting|load(?:s|ed|ing)?|reconcil\w*|track(?:s|ed|ing)?|fill(?:s|ed|ing)?|keep(?:s|ing)?|kept|record(?:s|ed)?|log(?:s|ged)?|updat(?:es?|ed|ing)|merg(?:es?|ed|ing)|maintain\w*)\b[^.;:]{0,60}?\b" + SHEET + r"\b"
                    r"|\b" + SHEET + r"\b[^.;:]{0,30}?\b(?:is|are|gets?) (?:then )?(?:exported|downloaded|uploaded|imported|copied|loaded|updated|filled)\b"),
    ("retyping", r"\bre-?(?:key|type|enter|input)(?:s|ed|d|ing)?\b|\bretyping\b|\b(?:key|keys|keyed|keying|types?|typed|typing) (?:it|them|\w+(?: \w+){0,3}? )?(?:in ?to|in|into|by hand)\b|\b(?:manual(?:ly)?|by hand)\b[^.;:]{0,20}?\b(?:enter(?:s|ed|ing)?|entry|input|key(?:s|ed)?)\b"
                 r"|\b(?:enter(?:s|ed|ing)?|cop(?:y|ies|ied|ying))\b[^.;:]{0,50}?\b(?:by hand|manually)\b|\bcop(?:y|ies|ied|ying) and past(?:es?|ed|ing)\b|\bcop(?:ies|ied)\b[^.;:]{0,40}?\b(?:from|into)\b[^.;:]{0,40}?\b(?:screen|form|system|portal|ledger|application)\b"),
    ("other work by hand", r"\b(?:manually|by hand)\b|\bprints?(?:ed)?\b[^.;:]{0,30}?\b(?:sign|scan|fax|fil)\w*|\bfax(?:es|ed)?\b|\bscans?(?:ned)? (?:it|them|the \w+) (?:in|into|to)\b"),
)
KINDS = tuple((k, re.compile(rx, re.I)) for k, rx in KINDS)
MACHINE = re.compile(r"(?i)\bautomatic(?:ally)?\b|\bautomated\b|\bscheduled (?:job|task|run|export)\b|\b(?:nightly|hourly|daily|batch|cron) job\b|\bscript(?:ed)?\b|\bvia (?:the |an? )?(?:API|webhook|queue)\b|\bby the (?:API|system|integration|job|scheduler)\b")
ENDING = re.compile(r"(?i)\b(?:no longer|without|never|not|n't|eliminat\w*|remov\w*|replac\w*|avoid\w*|ends|ending|retir\w*|instead of|rather than|used to|previously|formerly|no|stops?|stopped)\b[^.;,]{0,45}$")
ENDS_AFTER = re.compile(r"(?i)^[^.;,]{0,40}\b(?:is|are|will be|was|were) (?:eliminated|removed|retired|replaced|no longer|not (?:needed|done|used))\b")
NAME = r"((?:the |a |an |our |their )?(?:[A-Za-z][\w&/-]*)(?: (?!(?:and|or|by|from|into|to|in|on|for|with|who|which|that|then|when|if|as|at|each|every|once|where|it|is|are)\b)[\w&/-]+){0,3})"
SRC, DST = re.compile(r"(?i)\b(?:from|out of|off) " + NAME), re.compile(r"(?i)\b(?:into|to|in) " + NAME)
SOME = re.compile(r"(?i)\b(?:if|when|where|unless|only for|in case|sometimes|occasionally|exceptions?|rejected|failed)\b[^.;]{0,60}|\b\d+(?:\.\d+)?\s?% of [^.;,]{2,40}|\bup to half\b|\bsome (?:of the )?\w+")
BATCH = re.compile(r"(?i)\b(?:once |twice )?(?:an?|each|every|per) (?:hour|day|night|morning|evening|afternoon|week|month|quarter|shift)\b|\b(?:hourly|daily|nightly|weekly|monthly|quarterly)\b|\bat (?:the )?(?:end|close|start) of (?:the |each |every )?(?:day|week|month|business)\b|\bin (?:one )?batch(?:es)?\b")
TIMES = re.compile(r"(?i)\b(twice|three times|four times|both)\b")
EACH = re.compile(r"(?i)\b(?:for|per) (?:each|every) ((?:order |claim |invoice )?(?:line|item|page|leg|attachment|field|product)s?)\b|\bper ((?:order )?(?:line|item|page|leg))\b")
N = {"twice": 2, "both": 2, "three times": 3, "four times": 4}
CLAUSE = re.compile(r"[;:]|,\s*|\b(?:and then|then|who|which)\b|\band\b(?=\s+(?:\w+\s+){0,2}?(?:e-?mails?|phones?|calls?|re-?\w+s|copies|sends?|uploads?|exports?|types|keys|enters|prints?)\b)")
SELF = {"spreadsheet", "file", "phone", "email", "e-mail", "hand", "form", "excel", "workbook", "csv", "confirm", "check", "verify", "it", "them", "report", "batch", "place", "order", "time", "full", "turn", "day", "morning"}


def _span(s, at, end):
    a = max([m.end() for m in CLAUSE.finditer(s) if m.end() <= at] or [0])
    b = min([m.start() for m in CLAUSE.finditer(s) if m.start() >= end] or [len(s)])
    return a, b


def _name(rx, clause):
    for m in rx.finditer(clause):
        n = re.sub(r"(?i)^(?:the|a|an|our|their) ", "", m.group(1)).strip()
        if not {w.lower().rstrip("s") for w in n.split()} <= SELF and not re.match(r"(?:" + "|".join(SELF) + r")s?\b|(?i:" + SHEET + r")\b", n):
            return n
    return ""


def steps(units):
    out = []
    for where, s in units:
        plain = s.replace("|", ", ")
        taken = []
        for kind, rx in KINDS:
            for m in rx.finditer(plain):
                a, b = _span(plain, m.start(), m.end())
                if any(x < m.end() and m.start() < y for x, y in taken):
                    continue
                clause = plain[a:b]
                if MACHINE.search(clause) or ENDING.search(plain[a:m.start()]) or ENDS_AFTER.search(plain[m.end():b]) or not kg.asserted(plain, m.start()):
                    taken.append((m.start(), m.end()))
                    continue
                taken.append((m.start(), m.end()))
                often = EACH.search(clause)
                times = TIMES.search(clause)
                batch, some = BATCH.search(plain), SOME.search(plain)
                out.append({"kind": kind, "words": " ".join(m.group(0).split()), "from": _name(SRC, clause), "to": _name(DST, clause), "times": N[times.group(1).lower()] if times and kind != "other work by hand" else 1,
                            "each": next((g for g in often.groups() if g), "") if often else "", "batch": " ".join(batch.group(0).split()) if batch else "", "some": " ".join(some.group(0).split()) if some and not batch else "",
                            "where": where, "text": s, "also": []})
    return _once(out)


def _once(rows):
    """One step told in two places is one step: the same kind, the same two ends, and most of the words."""
    keep = []
    for r in rows:
        w = {x for x in doc.words(r["text"]) if x not in doc.STOP}
        twin = next((k for k in keep if k["kind"] == r["kind"] and (k["where"], k["text"]) != (r["where"], r["text"]) and not (k["to"] and r["to"] and k["to"].lower() != r["to"].lower())
                     and len(w & k["w"]) / max(1, min(len(w), len(k["w"]))) >= .7), None)
        if twin:
            twin["also"].append(r["where"])
        else:
            keep.append(dict(r, w=w))
    return [{k: v for k, v in r.items() if k != "w"} for r in keep]


def count(rows):
    every = [r for r in rows if not r["batch"] and not r["some"]]
    return sum(r["times"] for r in every), sum(1 for r in rows if r["some"]), sum(1 for r in rows if r["batch"])


HAND = re.compile(r"(?i)\bmanual|\bby hand\b|\bre-?key|\bre-?typ|\be-?mail|\bphone|\bspreadsheet|\bexcel\b|\bcopy|\bpaste|\bfax")


def on(rows, pages):
    """Sets "drawn" on each row whose two ends are on a diagram; and gives the drawn lines marked as by hand that no step in the text names."""
    def find(page, name):
        n = doc.norm(name)
        return {i for i, c in page["comps"].items() if name and (doc.norm(c["name"]) in n or n in doc.norm(c["name"]))}
    told = set()
    for r in rows:
        got = []
        for p in pages:
            a, b = find(p, r["from"]), find(p, r["to"])
            if r["from"] and r["to"] and a and b:
                lines = [e for e in p["edges"] if e["from"] in a and e["to"] in b or e["from"] in b and e["to"] in a]
                told |= {(p["file"], e["id"]) for e in lines}
                got.append("drawn, and marked as by hand" if any(HAND.search(e["label"]) for e in lines) else "drawn as a line that doesn't say it's by hand" if lines else "both ends are drawn, with no line between them")
        r["drawn"] = got[0] if got else "not on a diagram" + ("" if r["from"] and r["to"] else ": the text doesn't name both ends")
    extra = [(p["file"], p["comps"].get(e["from"], {}).get("name", "?"), p["comps"].get(e["to"], {}).get("name", "?"), e["label"]) for p in pages for e in p["edges"] if HAND.search(e["label"]) and (p["file"], e["id"]) not in told]
    return extra


def cmd_manual(argv, read_diagram):
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    if not argv or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-diagtext manual DOC [DIAGRAM ...] [--json]")
    rows, pages = steps(list(kg.units(ad.read(argv[0])))), []
    for x in argv[1:]:
        p = pathlib.Path(x).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {x}")
        pages += read_diagram(p)["pages"]
    extra = on(rows, pages) if pages else []
    n, some, batch = count(rows)
    lines = [r for r in rows if r["each"] and not r["batch"] and not r["some"]]
    name = pathlib.Path(argv[0]).name
    if as_json:
        print(json.dumps({"document": name, "for_one_transaction": n, "at_least": bool(lines), "in_some_cases": some, "once_for_a_batch": batch, "steps": rows,
                          "drawn_only": [dict(zip(("file", "from", "to", "label"), e)) for e in extra]}, indent=1, ensure_ascii=False))
        return 1 if rows or extra else 0
    if not rows:
        print(f"{name}: no work by hand is described in words Kit knows (retyping, a spreadsheet carried over, a file sent by e-mail, a check by phone).")
    else:
        kinds = {}
        for r in rows:
            if not r["batch"] and not r["some"]:
                kinds[r["kind"]] = kinds.get(r["kind"], 0) + r["times"]
        print(f"{name}: one transaction goes through {'at least ' if lines else ''}{desk.plural(n, 'step')} by hand" + (f" ({', '.join(f'{k} {v}' for k, v in kinds.items())})" if kinds else "")
              + (f"; {some} more only in some cases" if some else "") + (f"; {batch} more done once for a whole batch" if batch else "") + ".")
    for i, r in enumerate(rows, 1):
        ends = f" from {r['from']}" * bool(r["from"]) + f" to {r['to']}" * bool(r["to"])
        often = (f", {r['batch']}, for the batch" if r["batch"] else f", only: {kd.clip(r['some'], 60)}" if r["some"] else "") + (f", {r['times']} times" if r["times"] > 1 else "") + (f", for each {r['each']} (how many isn't counted)" if r["each"] else "")
        print(f"{i}. {r['kind']}{ends}{often}")
        print(f"     {r['where']}: \"{kd.clip(r['text'], 200)}\"" + (f" (also {', '.join(r['also'])})" if r["also"] else ""))
        if pages:
            print(f"     {r['drawn']}")
    for f, a, b, label in extra:
        print(f"Drawn and not in the text: {a} to {b}, \"{label}\" ({f})")
    if rows:
        print("Counted by the words, one sentence at a time: a step the text leaves out isn't here. Ask someone who does the work.")
    return 1 if rows or extra else 0
