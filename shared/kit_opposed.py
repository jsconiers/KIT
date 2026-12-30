"""kit_opposed: two reviewers who ask for opposite things in one document (1.9.13), for `kit-comments opposed`.

  threads(path, comments)   the comments with where each sits: its section, its paragraph, and how far into the text it runs
  asks(text)                what a comment asks for: {"ways": [(way, what of)], "values": {kind: {value: shown}}, "names": [...]}
  pairs(rows)               [(what they may differ on, how near, first, second)] for comments by two people on the same or nearby text
  roles(rows, given)        {reviewer: how they're shown}: the role you gave, the one the document's author field holds, else initials

The numbers are read the way `kit-iadrift two` reads them (kit_disagree.facts and compare), so an RTO of 4 hours and one of 240
minutes are one answer here too. It goes by the words: two comments it sets side by side may well agree, and two that differ in
meaning only aren't seen. Read only.
"""
import re
import types
import xml.etree.ElementTree as ET
import zipfile

import kit_disagree
import kit_doctext as doc

NEARBY = 2                                               # paragraphs apart, in one section
SAME, SLIDE, CLOSE, BY = "on the same text", "on the same slide", "in the same paragraph", "nearby"

# each way of asking, and the words that ask it; the words after them are what it's asked of
WAYS = (
    ("cut", r"\b(?:remov(?:e|ing)|delet(?:e|ing)|drop|cut(?! ?-?over)(?! down)|tak(?:e|ing) (?:this |that |it |the \w+ )?out|leav(?:e|ing) (?:this |that |it )?out|omit|strike|get rid of|(?:not|isn't|aren't) (?:needed|necessary|required)|unnecessary|redundant|(?:don't|do not) need)\b"),
    ("keep", r"\b(?:add(?:ing)?(?! up)|include|insert|keep(?:ing)?|retain|restore|put (?:this |that |it )?back|leave (?:this|that|it)(?: \w+)? in|leave (?:this |that |it )?as is|(?:is|are) missing|needs? (?:a|an|the|to (?:say|state|stay|mention)))\b"),
    ("longer", r"\b(?:expand|elaborate|flesh (?:this |it )?out|say more|more detail(?:s|ed)?|(?:make (?:this|it) |be |needs to be )longer|too (?:short|brief|terse|thin|vague))\b"),
    ("shorter", r"\b(?:shorten|condense|tighten|trim|cut (?:this |it )?down|less detail(?:ed)?|(?:make (?:this|it) |be |needs to be )shorter|too (?:long|wordy|detailed|much detail)|wordy|summari[sz]e)\b"),
    ("raise", r"\b(?:increas(?:e|ing)|rais(?:e|ing)|(?:make (?:this|it) |be |set )(?:it )?higher|too low)\b"),
    ("lower", r"\b(?:decreas(?:e|ing)|reduc(?:e|ing)|lower(?:ing)?|(?:make (?:this|it) |be )lower|too high)\b"),
)
WAYS = tuple((k, re.compile(rx, re.I)) for k, rx in WAYS)
TURN = {"cut": "keep", "keep": "cut", "longer": "shorter", "shorter": "longer", "raise": "lower", "lower": "raise"}
AGAINST = {frozenset(("cut", "keep")): "keep it or cut it", frozenset(("longer", "shorter")): "longer or shorter", frozenset(("raise", "lower")): "higher or lower",
           frozenset(("cut", "longer")): "say more or cut it"}
NOT = re.compile(r"(?i)\b(?:don't|do not|didn't|not|never|no need to|shouldn't|rather than|instead of|without)\W+(?:\w+\W+){0,1}$")
CLAUSE = re.compile(r"[.;:!?\n]+\s*|,\s*(?:and|but|or|then)\s+|\bbut\b")
MEASURE = re.compile(r"(?i)\b(?:RTO|RPO|timeouts?|retention|windows?|intervals?|outages?|recovery)\b")      # "the RPO is too long" is about the number
HERE = set("this that it here there paragraph sentence section passage text line part bit whole all entire word words phrase bullet please page slide again back isn't aren't don't needed necessary required out in too".split())
PROPOSES = r"(?:should (?:be|say|read)|must be|make (?:it|this)|(?:change|rename|switch|set)(?: (?:it|this|that))? to|call (?:it|this|that)|use|say|replace (?:it |this )?with|needs to be|has to be|prefer|go with)"
NAMED = re.compile(r"(?i:\b" + PROPOSES + r")\s+(?:(?i:the|a|an)\s+)?(?:[\"“'‘]([^\"”'’]{2,50})[\"”'’]|([A-Z][\w&/+-]*(?:\s+(?:[A-Z][\w&/+-]*|\d+(?:\.\d+)*)){0,4}))")
PROPOSED = re.compile(r"(?i)\b" + PROPOSES + r"\s+(?:\w+\s+){0,3}$")
REFUSED = re.compile(r"(?i)^\W{0,3}(?:\w+\s+){0,2}?(?:is|are|seems?|looks?|feels?|sounds?|isn't|won't|can't|will|does|doesn't)\s+(?:\w+\s+)?(?:too|not|wrong|unrealistic|never|n't|enough|out)\b|^\W{0,3}(?:isn't|won't|can't|doesn't|is wrong)\b")
FROM = re.compile(r"(?i)\b(?:not|why|from|instead of|rather than|isn't|never|no longer)\W+(?:\w+\W+){0,2}$")
ROLE = re.compile(r"(?i)\b(?:lead|delegate|architect|owner|manager|director|engineer|analyst|officer|team|office|board|security|legal|finance|audit(?:or)?|compliance|operations|ops|reviewer|CISO|CIO|CTO|PMO|SRE|DBA|sponsor|counsel)\b")


def of_word(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def content(text):
    return {of_word(w) for w in doc.words(text) if w not in doc.STOP and w not in HERE and len(w) > 1}


def asks(text):
    ways = []
    for clause in CLAUSE.split(text or ""):
        if not clause:
            continue
        for way, rx in WAYS:
            m = rx.search(clause)
            if not m or way in ("longer", "shorter") and MEASURE.search(clause):
                continue
            of = content(clause[m.end():]) or (content(clause[:m.start()]) if way in ("cut", "keep") and re.search(r"(?i)\b(?:needed|necessary|required|missing|redundant|unnecessary)$", m.group(0)) else set())
            ways.append((TURN[way] if NOT.search(clause[:m.start()]) else way, of))
    return {"ways": ways, "values": values(text), "names": names(text)}


def names(text):
    out = []
    for m in NAMED.finditer(text or ""):
        if not NOT.search(text[:m.start()]):
            out.append((m.group(1) or m.group(2)).strip(" .,"))
    return out


def values(text):
    """{kind: {value: as said}}: the number a comment asks for, by its unit. One it turns down ("4 hours is too long") isn't one it asks
    for, a question asks for none, and two of a kind that it doesn't choose between are left out."""
    found = {}
    for sent in doc.sentences(text or ""):
        got = [("a length of time", kit_disagree._minutes(m.group(1), m.group(2)), m.group(0), m.start(), m.end()) for m in re.finditer(kit_disagree.TIME, sent, re.I)]
        got += [("a percentage", kit_disagree.Exact(m.group(1)), m.group(0), m.start(), m.end()) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b)", sent)]
        got += [("an amount", kit_disagree.Exact(v), said, at, at + len(said)) for v, said, at, _s in doc.money(sent)]
        got += [("how many " + doc.plural(noun), kit_disagree.Exact(n), said, at, at + len(said)) for n, noun, _q, said, at in doc.counts(sent)]
        for kind, v, said, at, end in got:
            chosen = bool(PROPOSED.search(sent[:at]))
            if not chosen and (sent.rstrip().endswith("?") or FROM.search(sent[:at]) or REFUSED.search(sent[end:])):
                continue
            found.setdefault(kind, []).append((chosen, v, " ".join(said.split())))
    out = {}
    for kind, rows in found.items():
        rows = [r for r in rows if r[0]] or rows
        if len({r[1] for r in rows}) == 1:
            out[kind] = {rows[0][1]: rows[0][2]}
    return out


def stated(text):
    """What a comment says a named thing is (an RTO, support hours, the region), as kit-iadrift two reads a document."""
    return [] if (text or "").rstrip().endswith("?") else kit_disagree.facts([types.SimpleNamespace(text=text or "", kind="para", section="", where="", cells=[])])


# ------------------------------------------------------------------ where each comment sits
def _word_places(z):
    """{comment id: (section, first paragraph, last paragraph, text from, text to, where in words)}."""
    styles, out, opened = doc._styles(z), {}, {}
    sec, para, at, n, here = "", 0, 0, 0, "the start"
    try:
        root = ET.fromstring(z.read("word/document.xml"))
    except KeyError:
        return {}
    tabled = {id(p) for t in root.iter(doc.W + "tbl") for p in t.iter(doc.W + "p")}
    for el in root.iter():
        i = el.get(doc.W + "id")
        if el.tag == doc.W + "p":
            para += 1
            said = doc._ptext(el)
            if said and doc._heading_level(doc._pstyle(el, styles), said) is not None:
                sec = here = said
                n = 0
            elif id(el) in tabled:
                here = f"{sec or 'start'}, a table"
            elif said:
                n += 1                                   # counted as kit_doctext counts them
                here = f"{sec or 'start'}, paragraph {n}"
        elif el.tag == doc.W + "t":
            at += len(el.text or "")
        elif el.tag == doc.W + "commentRangeStart":
            opened[i] = (sec, para, at, here)
        elif el.tag == doc.W + "commentRangeEnd" and i in opened:
            s, p, a, h = opened.pop(i)
            out[i] = (s or sec, max(p, 1), max(para, 1), a, at, h if p else here)
        elif el.tag == doc.W + "commentReference" and i not in out:
            out[i] = (sec, max(para, 1), max(para, 1), at, at, here)          # on a point in the text, with no words marked
    return out


def _deck_places(z):
    """{comments part: "Slide 3"}: a deck's comments are on a slide, not on words."""
    out = {}
    for n, part in enumerate(doc.slide_parts(z), 1):
        try:
            rels = ET.fromstring(z.read(part.replace("slides/", "slides/_rels/") + ".rels"))
        except (KeyError, ET.ParseError):
            continue
        for r in rels.iter(doc.PKG_REL + "Relationship"):
            if "omment" in r.get("Type", ""):
                out[r.get("Target", "").rsplit("/", 1)[-1]] = f"Slide {n}"
    return out


def threads(path, comments):
    with zipfile.ZipFile(path) as z:
        word = "word/document.xml" in z.namelist()
        where = _word_places(z) if word else _deck_places(z)
    top, rows = {c["id"]: c for c in comments}, []
    for n, c in enumerate(comments):
        t, seen = c, set()
        while t.get("parent") in top and t["id"] not in seen:
            seen.add(t["id"])
            t = top[t["parent"]]
        if word:
            at = where.get(c["id"]) or where.get(t["id"])
            place = at[5] if at else "no place in the text"
        else:
            at = (c["on"], 1, 1, 0, 0, "")
            place = where.get(c["on"], "a slide")
        rows.append(dict(c, n=n, thread=t["id"], at=at, place=place, words=t.get("on", "") if word else ""))
    return rows


def near(a, b):
    """How near two comments are, or "" when they aren't."""
    if not a["at"] or not b["at"]:
        return ""
    if a["thread"] == b["thread"]:
        return SAME
    (sa, pa, qa, fa, ta, _h), (sb, pb, qb, fb, tb, _i) = a["at"], b["at"]
    if sa != sb:
        return ""
    if not a["words"] and not b["words"] and sa.endswith(".xml"):
        return SLIDE
    if fa < tb and fb < ta or fa == fb and ta == tb:
        return SAME
    gap = max(pa, pb) - min(qa, qb)
    return CLOSE if gap <= 0 else BY if gap <= NEARBY else ""


def _differ(a, b, how):
    """What two comments may differ on: [words for it]."""
    out, x, y = [], a["asks"], b["asks"]
    tight = how == SAME
    for wa, oa in x["ways"]:
        for wb, ob in y["ways"]:
            what = AGAINST.get(frozenset((wa, wb))) if wa != wb else None
            if not what:
                continue
            ta, tb = oa, ob
            if how == CLOSE and what == "keep it or cut it":
                ta, tb = oa or content(a["words"]), ob or content(b["words"])      # "remove this" means the words it's on
            if ta & tb or how != BY and (not ta or not tb):
                if what == "say more or cut it" and (ta if wa == "cut" else tb):
                    continue                             # cutting one named thing leaves room to say more of the rest
                out.append(what)
    for r in kit_disagree.compare(a["said"], b["said"]):
        if r["status"] == "different":
            out.append(f"{r['subject']}: {', '.join(r['a']['values'])} or {', '.join(r['b']['values'])}")
    named = any(":" in w for w in out)
    for kind in x["values"]:
        if kind in y["values"] and not named and (tight or kind.startswith("how many")):
            (va, sa), (vb, sb) = next(iter(x["values"][kind].items())), next(iter(y["values"][kind].items()))
            if not kit_disagree.near(va, vb):
                out.append(f"{kind}: {sa} or {sb}")
    if tight and x["names"] and y["names"]:
        la, lb = doc.norm(x["names"][-1]), doc.norm(y["names"][-1])
        if la not in lb and lb not in la:
            out.append(f"the name: {x['names'][-1]} or {y['names'][-1]}")
    return list(dict.fromkeys(out))


def pairs(rows):
    for r in rows:
        r["asks"], r["said"] = asks(r["text"]), stated(r["text"])
    out = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if not a["author"] or not b["author"] or a["author"] == b["author"]:
                continue                                 # one person's second thought is theirs to settle
            how = near(a, b)
            what = _differ(a, b, how) if how else []
            if what:
                out.append(("; ".join(what), how, a, b))
    order = {SAME: 0, SLIDE: 1, CLOSE: 1, BY: 2}
    return sorted(out, key=lambda p: (order[p[1]], p[2]["n"], p[3]["n"]))


def roles(rows, given, initials):
    out, used = {}, {}
    for r in rows:
        who = r["author"]
        if who in out:
            continue
        ini = initials(who)
        role = given.get(who.lower()) or given.get(ini.lower())
        if not role and ROLE.search(who):
            role = who
        if not role:
            used[ini] = used.get(ini, 0) + 1
            role = ini + (f" ({used[ini]})" if used[ini] > 1 else "") + " (role not given)"
        out[who] = role
    return out
