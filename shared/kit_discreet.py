"""kit_discreet: what a page other people will read may say about someone (1.9.7).

The elders' cover page, the chaplain's card, the prayer list, and the wrap each had their own idea of a last name or a diagnosis, and
one of them looked only at the first two words. The rules are here once: a page says who will read it, and this says what to refuse.

  first_name(name)                   Mary Smith, Sister Mary Smith, and "Smith, Mary" are Mary; the Smith family is "a family"
  last_names(text, known=())         the full names in TEXT: a first and last name anywhere in it, with or without a title; a formal
                                     title with one name (Mrs. Baker); and any full name or surname from KNOWN, the lists a desk keeps. A
                                     name in capitals counts too (Ruth BAKER, LI WU; 1.10), and the usual short forms (ER, ICU) don't
  why(text), where(text), numbers(text)   a diagnosis or a treatment; a room, a bed, or a street address; a long number
  problems(text, audience, known=())      what's wrong with TEXT for that reader, by AUDIENCES
  kinds(text, audience, known=())         which rules it breaks ("last", "why", "where", "number"), for saying a line was held
                                          without repeating what was in it
  reader(audience)                        who that is, in words ("the prayer meeting"), for a page that states who will see it
  check(text, audience, known=(), error=None)   raises the first of them, said plainly: as ERROR (a desk's own Fail) when one's given

"elders" and "congregation" get first names and what to do: never a last name, why, where, or a number. The "prayer meeting" gets a
first name and what to pray for: never a last name, a room or an address, or a number. "teaching" is what goes on a card of general
practice: the same. A "text" to your own phone says what to do: never why, where, or a number. "you" gets anything but a long number.
reader(audience) is the words for who that is, for a page that states it. When it can't tell a last name from two other capitalized words it asks for another wording: a first name alone always
passes, and so does what's written without capitals. Standard library only.
"""
import functools
import json
import os
import pathlib
import re

CHURCH_TITLES = {"sister", "sis", "brother", "bro", "elder", "pastor", "deacon", "deaconess", "rev", "reverend", "mother", "minister"}
FORMAL_TITLES = {"mr", "mrs", "ms", "miss", "mx", "dr", "prof"}
TITLES = CHURCH_TITLES | FORMAL_TITLES | {"the"}
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
# Capitalized words that aren't anyone's name: the calendar, a church's week, and the places a visit happens.
NOT_NAMES = set("""monday tuesday wednesday thursday friday saturday sunday sabbath january february march april may june july august september october
november december morning afternoon evening night today tomorrow school communion lord lords supper prayer meeting bible study church hospital center
centre clinic home house hall room kitchen sanctuary fellowship service potluck choir youth pathfinder pathfinders adventurer adventurers deacons
deaconesses elders board committee class holy spirit god jesus christ psalm psalms proverbs gospel scripture hymn hymnal new old testament first second
third one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty sixty seventy eighty ninety hundred street avenue road
drive lane court nursing care rehab assisted living senior hospice health medical memorial general regional county city north south east west saint st
mount mt lake park river community vespers baptism wedding funeral anointing visitation christmas easter thanksgiving week day the a an and or for with
at on in to of by from her his their our your this that it is are was be if when then after before i""".split())
# Words a line like this starts with, capitalized only because they come first.
STARTERS = set("""call visit take bring pray read give drive check ask tell meet send pick drop help anoint sing share deliver see phone text write remind
follow welcome thank invite ride meal meals card cards flowers please weekly daily monthly needs wants would likes expects pickup mail email cook
arrange offer keep remember let make get have do go stop sit stay walk""".split())
WHY = re.compile(r"(?i)\b(?:cancer|tumou?r|biops\w*|surger\w*|stroke|diabet\w*|depress\w*|hospice|dementia|alzheimer\w*|dialysis|hiv|aids|chemo\w*|radiation|"
                 r"transplant|diagnos\w*|overdos\w*|addict\w*|miscarr\w*|suicid\w*|psychiatr\w*|seizure\w*|pneumonia|covid|heart attack|relapse\w*|rehab)\b")
WHERE = re.compile(r"(?i)\b(?:room|rm|bed|suite|apt|apartment|unit)\.?\s*#?\d+\w?\b|\b\d{1,5}\s+(?:[NSEW]\.?\s+)?[A-Z][\w']*(?:\s+[A-Z][\w']*)?\s+"
                   r"(?:st|street|rd|road|ave|avenue|dr|drive|ln|lane|blvd|boulevard|ct|court|way|pkwy|parkway|hwy|highway|cir|circle|pl|place|ter|terrace)\b\.?")
LONG = re.compile(r"(?<![\w$.,])(?:\+?\d[\s().-]?){7,}\d(?![\d,])")
WORD = re.compile(r"[A-Za-z][\w'’-]*\.?")
AUDIENCES = {"elders": ("last", "why", "where", "number"), "congregation": ("last", "why", "where", "number"), "helpers": ("last", "why", "number"),
             "prayer meeting": ("last", "where", "number"),       # a request they've said may be shared says what to pray for, never who exactly or where
             "teaching": ("last", "where", "number"),             # what was learned at a bedside, for a card: a kind of situation, never a person
             "text": ("why", "where", "number"),                  # a short text to your own phone: an action and a first name
             "you": ("number",)}
ONLY = {"prayer meeting": "the list says only who, and what to pray for", "teaching": "the card holds what you learned, never who or where",
        "text": "a text says only what to do"}
READERS = {"elders": "the elders", "congregation": "the church", "helpers": "the people helping", "prayer meeting": "the prayer meeting",
           "teaching": "anyone you show the card to", "text": "a text on your phone", "you": "you alone"}


class Fail(Exception):
    pass


def _plain(w):
    return w.strip(".,;:!?()\"'’").lower()


def first_name(name):
    name = re.sub(r"\s+", " ", (name or "").strip())
    if re.match(r"^[\w-]+['’]s family$", name, re.I):          # Mary-Ann's family; O'Neil's family is more likely a surname, so it's "a family"
        return name[0].upper() + name[1:]
    if re.search(r"\bfamily\b", name, re.I):
        return "a family"
    if "," in name:
        name = name.split(",", 1)[1].strip() or name
    words = [w for w in name.split() if _plain(w) not in TITLES]
    if not words:
        return "?"
    return words[0].capitalize() if words[0].islower() else words[0]


def _cap(w):
    return w[:1].isupper() and not (len(w.rstrip(".")) > 1 and w.rstrip(".").isupper())


PARTICLES = {"de", "la", "del", "della", "di", "da", "dos", "das", "du", "le", "van", "von", "der", "den", "ten", "ter", "bin", "ibn", "al", "el", "st", "y"}


# Capitals that aren't a name, besides any with no vowel in it (NG, CPR, DNR), which is taken for a short form: a page can't tell Ng in capitals from one.
SHORT = set("""er icu nicu picu ccu iv uti mri ekg ecg eeg ent gi ob ot pa ems emt ed copd adhd als sda acs ay ays aa aaa aarp acpe ymca ywca va hoa usa us uk ga al eta faq id pin am ok
asap marta zoom me my we he she him up out no yes not do go all new very urgent only now soon also who what where why how again still""".split())


@functools.lru_cache(maxsize=None)
def _own_short():
    """The short names of your own churches and places, from who.json: capitals too, and nobody's name."""
    kit, out = pathlib.Path(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit").expanduser(), set()
    for f in (pathlib.Path(__file__).resolve().parent.parent / "who.json", kit / "memory/context/who.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out |= {_plain(w) for k in ("churches", "places") for key in d.get(k) or {} for w in str(key).split() if w.isupper()}
        except (OSError, ValueError, AttributeError, TypeError):
            continue                                                  # none here, or not to be read: a page is only a little more careful
    return out


def _shout(w, least=2):
    w = re.sub(r"['’-]", "", w.rstrip(".,;:"))
    return len(w) >= least and w.isalpha() and w.isupper() and bool(re.search("[AEIOUY]", w) or len(w) > 4) and _plain(w) not in SHORT | _own_short() | NOT_NAMES | SUFFIXES | STARTERS


def _known(known):
    """({full names, lower}, {surnames that are nobody's first name, lower})."""
    full, last, first = set(), set(), set()
    for n in known or ():
        words = [w for w in re.sub(r"\(.*?\)", " ", str(n).replace(",", " ")).split() if _plain(w) not in TITLES and _plain(w) not in SUFFIXES]
        if "," in str(n) and len(words) >= 2:                        # "Baker, Ruth"
            words = words[1:] + words[:1]
        if len(words) >= 2:
            full.add(" ".join(_plain(w) for w in words))
            last.add(_plain(words[-1]))
        if words:
            first.add(_plain(words[0]))
    return full, last - first


def last_names(text, known=()):
    text, out = str(text or ""), []
    full, surnames = _known(known)
    low = " ".join(_plain(w) for w in WORD.findall(text))
    out += [n.title() for n in sorted(full) if re.search(rf"(?<![\w'-]){re.escape(n)}(?![\w'-])", low)]
    words = WORD.findall(text)
    for i, w in enumerate(words):
        p = re.sub(r"['’]s$", "", _plain(w))
        if p in surnames and not any(p in o.lower().split() for o in out):
            out.append(w.strip(".,;:"))
        if p in FORMAL_TITLES and i + 1 < len(words) and (_cap(words[i + 1]) or _shout(words[i + 1])) and _plain(words[i + 1]) not in NOT_NAMES and w[:1].isupper():
            if i + 2 >= len(words) or not (_cap(words[i + 2]) or _shout(words[i + 2])) or _plain(words[i + 2]) in NOT_NAMES:     # "Mrs. Baker": the one name is the last one
                out.append(f"{w} {words[i + 1].rstrip('.,;:')}")
    starts = {0} | {m.end() for m in re.finditer(r"[.:;!?]\s+", text)}
    at = [m.start() for m in WORD.finditer(text)]
    i = 0
    while i < len(words) - 1:
        a, j = words[i], i + 1
        while j < len(words) - 1 and _plain(words[j]) in PARTICLES and not text[at[j - 1] + len(words[j - 1]):at[j]].strip():
            j += 1                                                    # 1.9.10 (W02): "Ruth de la Cruz": the small words of a surname don't end the name
        b = words[j]
        gap = text[at[j - 1] + len(words[j - 1]):at[j]]
        shout = (_shout(a) or _cap(a)) and _shout(b) or _shout(a, 4) and _cap(b)      # "RUTH BAKER", "LI WU", "Ruth BAKER", "BAKER Ruth" (1.9.10, 1.10; W02)
        named = (_cap(a) and _cap(b) or shout) and not gap.strip() and _plain(a) not in NOT_NAMES | TITLES and _plain(b) not in NOT_NAMES | TITLES and not a.endswith((".", ":"))
        if named and at[i] in starts and _plain(a) in STARTERS:
            named = False                                             # "Take Ruth": the first is only the start of the line
        if named:
            pair = " ".join([a] + words[i + 1:j] + [b.rstrip('.,;:')])
            if not any(pair.lower() in o.lower() or o.lower() in pair.lower() for o in out):
                out.append(pair)
            i = j + 1
            continue
        i += 1
    return out


def why(text):
    return sorted({m.group(0).lower() for m in WHY.finditer(str(text or ""))})


def where(text):
    return [m.group(0) for m in WHERE.finditer(str(text or ""))]


def numbers(text):
    return [m.group(0).strip() for m in LONG.finditer(str(text or ""))]


def problems(text, audience, known=()):
    if audience not in AUDIENCES:
        raise Fail(f"nobody has said what a page for {audience!r} may carry")
    rules, out = AUDIENCES[audience], []
    if "last" in rules:
        names = last_names(text, known)
        if names:
            out.append(f"that may be a last name ({', '.join(names[:3])}): first names only. If it isn't a name, write it without capitals")
    said = (why(text)[:3] if "why" in rules else []) + (where(text)[:1] if "where" in rules else [])
    only = ONLY.get(audience, "the page says only who and what to do. Tell them the rest yourself")
    if said and "why" in rules and "where" in rules:
        out.append(f"that says why, or where ({', '.join(said)}): {only}")
    elif said:
        out.append(f"that says {'why' if 'why' in rules else 'where'} ({', '.join(said)}): {only}")
    if "number" in rules and numbers(text):
        out.append("that has a long number in it: a phone, an account, or a record number isn't kept on a page")
    return out


def kinds(text, audience, known=()):
    """Which of an audience's rules TEXT breaks ("last", "why", "where", "number"), for a place that says a line was held without
    repeating what was in it."""
    if audience not in AUDIENCES:
        raise Fail(f"nobody has said what a page for {audience!r} may carry")
    rules = AUDIENCES[audience]
    return [k for k, hit in (("last", "last" in rules and last_names(text, known)), ("why", "why" in rules and why(text)),
                             ("where", "where" in rules and where(text)), ("number", "number" in rules and numbers(text))) if hit]


def reader(audience):
    if audience not in AUDIENCES:
        raise Fail(f"nobody has said what a page for {audience!r} may carry")
    return READERS[audience]


def check(text, audience, known=(), error=None):
    bad = problems(text, audience, known)
    if bad:                                   # the caller's own kind of error (a desk's Fail), so this module loads nothing above it (1.9.7)
        raise (error or Fail)(bad[0])
    return text
