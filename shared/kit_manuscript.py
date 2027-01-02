"""kit_manuscript: a manuscript against its audiobook, its last edition, and its series' style (1.8.46), for kit-author.

  narration(paras, transcript)      a transcript lined up with the manuscript: sentences left out, lines read twice,
                                    likely substitutions, and extra words, by chapter, with the time when it has one
  chapter_order(toc, files, spoken) audiobook files against the table of contents: missing, twice, out of order, a
                                    credit in the wrong place, a file whose narrator says another chapter
  editions(old, new)                what changed between two editions, by chapter: corrections, rewritten passages, new
                                    material, passages moved, passages taken out
  style_check(rules, paras)         a series' style sheet (spelling, capitals, numerals, scripture references) over the
                                    text, quotations left alone

A manuscript is [(chapter, paragraph number in it, text)], as kit-author reads one. Words only: no model call, no
network, nothing changed. Standard library only.
"""
import difflib
import re
from bisect import bisect_left

WORD = re.compile(r"[A-Za-z0-9\u00c0-\u024f]+(?:['\u2019][A-Za-z\u00c0-\u024f]+)*")
STAMP = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,]\d+)?\s*-->\s*.*$")
LEAD_STAMP = re.compile(r"^\s*[\[(]?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,]\d+)?[\])]?\s+(?=\S)")
SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n):
    """A whole number under 1,000 in words (["one", "hundred", "five"]), or None."""
    if n < 20:
        return [SMALL[n]]
    if n < 100:
        return [TENS[n // 10 - 2]] + ([SMALL[n % 10]] if n % 10 else [])
    if n < 1000:
        return [SMALL[n // 100], "hundred"] + (number_words(n % 100) if n % 100 else [])
    return None


def words(text):
    """[(the word as compared, the word as written)]: case, accents on the apostrophe, and digits evened out."""
    out = []
    for m in WORD.finditer(text):
        w = m.group(0)
        k = w.lower().replace("\u2019", "'")
        if k.isdigit() and int(k) < 1000 and number_words(int(k)):
            out += [(x, w) for x in number_words(int(k))]
        else:
            out.append((k, w))
    return out


def clock(sec):
    if sec is None:
        return ""
    h, m, s = sec // 3600, sec // 60 % 60, sec % 60
    return (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")


def transcript_words(text):
    """[(compared, written, seconds or None)] from a transcript: plain text, .srt, .vtt, or lines that start with a
    time."""
    out, at = [], None
    lines = text.replace("\ufeff", "").splitlines()
    for i, line in enumerate(lines):
        m = STAMP.match(line)
        if m:
            at = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            continue
        if line.strip() == "WEBVTT" or (line.strip().isdigit() and i + 1 < len(lines) and STAMP.match(lines[i + 1])):
            continue
        m = LEAD_STAMP.match(line)
        if m:
            at = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            line = line[m.end():]
        out += [(k, w, at) for k, w in words(re.sub(r"<[^>]*>", "", line))]
    return out


def _rising(pairs):
    """The longest run of (i, j) pairs that rises in both (pairs sorted by i)."""
    tails, at, prev = [], [], [None] * len(pairs)
    for n, (_i, j) in enumerate(pairs):
        k = bisect_left(tails, j)
        prev[n] = at[k - 1] if k else None
        if k == len(tails):
            tails.append(j)
            at.append(n)
        else:
            tails[k], at[k] = j, n
    out, n = [], at[-1] if at else None
    while n is not None:
        out.append(pairs[n])
        n = prev[n]
    return out[::-1]


def align(a, b, size=4):
    """difflib's opcodes for two long word lists: anchored first on the runs of SIZE words each has once, so a whole
    book lines up in seconds."""
    def once(ws):
        seen = {}
        for i in range(len(ws) - size + 1):
            k = tuple(ws[i:i + size])
            seen[k] = None if k in seen else i
        return {k: i for k, i in seen.items() if i is not None}
    oa, ob = once(a), once(b)
    anchors = _rising(sorted((i, ob[k]) for k, i in oa.items() if k in ob))
    ops, ia, ib = [], 0, 0

    def add(tag, i1, i2, j1, j2):
        if i1 == i2 and j1 == j2:
            return
        if ops and ops[-1][0] == tag == "equal":
            ops[-1] = (tag, ops[-1][1], i2, ops[-1][3], j2)
        else:
            ops.append((tag, i1, i2, j1, j2))

    def between(i1, i2, j1, j2):
        if (i2 - i1) * (j2 - j1) > 4_000_000:        # nothing lines up here: a chapter only one of them has
            add("replace", i1, i2, j1, j2)
            return
        for tag, x1, x2, y1, y2 in difflib.SequenceMatcher(None, a[i1:i2], b[j1:j2], autojunk=False).get_opcodes():
            add(tag, i1 + x1, i1 + x2, j1 + y1, j1 + y2)
    for i, j in anchors:
        if i < ia or j < ib:
            continue
        between(ia, i, ib, j)
        n = 0
        while i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
            n += 1
        add("equal", i, i + n, j, j + n)
        ia, ib = i + n, j + n
    between(ia, len(a), ib, len(b))
    return ops


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])[\"'\u201d\u2019)]*\s+(?=[\"'\u201c\u2018(]*[A-Z0-9])", text) if s.strip()]


def clip(ws, n=14):
    return " ".join(ws[:n]) + (" \u2026" if len(ws) > n else "")


def narration(paras, transcript):
    """{"chapters": [...], "found": [{kind, chapter, para, at, book, read}], "missing": [chapters not read],
    "words", "matched"}. KIND: left out, read twice, substitution, extra."""
    a, spot, told = [], [], None
    for ch, n, text in paras:
        if ch != told and ch != "the opening":           # the title, which a reader may announce or not
            told = ch
            for k, w in words(ch):
                a.append(k)
                spot.append((ch, 0, 0, w))
        for s, sent in enumerate(sentences(text)):
            for k, w in words(sent):
                a.append(k)
                spot.append((ch, n, s, w))
    b = transcript_words(transcript) if isinstance(transcript, str) else transcript
    keys = [x[0] for x in b]
    ops = align(a, keys)
    hit = {}
    for tag, i1, i2, _j1, _j2 in ops:
        for i in range(i1, i2):
            c = hit.setdefault(spot[i][0], [0, 0])
            c[0] += tag == "equal"
            c[1] += 1
    order = list(dict.fromkeys(ch for ch, _n, _t in paras))
    unread = [ch for ch in order if ch in hit and hit[ch][0] < 0.2 * hit[ch][1]]
    size = {}
    for sp in spot:
        size[sp[:3]] = size.get(sp[:3], 0) + 1
    found = []

    def at(j):
        return b[min(j, len(b) - 1)][2] if b else None

    def add(kind, i, book, read, j):
        ch, n = spot[min(i, len(spot) - 1)][:2]
        found.append({"kind": kind, "chapter": ch, "para": n, "at": at(j), "book": book, "read": read})
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        left = [i for i in range(i1, i2) if spot[i][0] not in unread and spot[i][1]]
        said = b[j1:j2]
        if left and said and "".join(a[i] for i in left) == "".join(x[0] for x in said).replace("'", ""):
            continue                                     # "every one" heard as "everyone"
        if tag == "insert" or (said and not left):
            again = keys[j1:j2]
            n = len(again)
            if n >= 2 and (keys[max(0, j1 - n):j1] == again or keys[j2:j2 + n] == again):
                add("read twice", i1, "", clip([x[1] for x in said]), j1)
            elif i1 not in (0, len(a)) or n < 3:         # before the first line and after the last: the credits
                add("extra", i1, "", clip([x[1] for x in said]), j1)
            continue
        whole = {}
        for i in left:
            whole.setdefault(spot[i][:3], []).append(i)
        gone = [s for s, idx in whole.items() if len(idx) >= 0.8 * size[s] and size[s] >= 3]
        if tag == "delete" or not said or gone and len(said) < 0.5 * len(left):
            for s, idx in whole.items():
                if said and s not in gone:               # the one word read for another, before the sentence it lost
                    add("substitution", idx[0], clip([spot[i][3] for i in idx]), clip([x[1] for x in said]), j1)
                    said = []
                    continue
                add("left out", idx[0], ("the sentence " if s in gone else "") + "\u201c"
                    + clip([spot[i][3] for i in idx]) + "\u201d", "", j1)
            continue
        if left:
            add("substitution", left[0], clip([spot[i][3] for i in left]), clip([x[1] for x in said]), j1)
    return {"chapters": order, "found": found, "missing": unread, "words": len(a),
            "matched": sum(c[0] for c in hit.values())}


# ------------------------------------------------------------------ the chapters, in order
ORDINALS = {w: i for i, w in enumerate("zeroth first second third fourth fifth sixth seventh eighth ninth tenth "
                                       "eleventh twelfth".split())}
FRONT = ("dedication", "foreword", "preface", "introduction", "prologue", "acknowledgments", "acknowledgements",
         "epilogue", "conclusion", "afterword", "epigraph", "authors note", "a note to the reader", "about the author")


def plain(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower().replace("'", "").replace("\u2019", "")).split())


def roman(s):
    vals, total = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}, 0
    if not s or any(c not in vals for c in s):
        return None
    for x, y in zip(s, s[1:] + "i"):
        total += -vals[x] if vals[x] < vals[y] else vals[x]
    return total


def number_of(text):
    """The number in "12", "twelve", "twenty-one", or "XII" (the first word or two), or None."""
    ws = plain(text).split()
    if not ws:
        return None
    if ws[0].isdigit():
        return int(ws[0])
    if ws[0] in TENS:
        n = 20 + 10 * TENS.index(ws[0])
        return n + SMALL.index(ws[1]) if len(ws) > 1 and ws[1] in SMALL[1:10] else n
    if ws[0] in SMALL:
        return SMALL.index(ws[0])
    return ORDINALS[ws[0]] if ws[0] in ORDINALS else roman(ws[0])


def section_of(label, toc):
    """Which part of the book a file name or a spoken label is: ("chapter", place in TOC), ("opening credits", None),
    ("closing credits", None), ("sample", None), or None."""
    t = plain(label)
    if re.search(r"\b(?:opening|front|start) ?credits?\b|\bopening\b", t):
        return "opening credits", None
    if re.search(r"\b(?:closing|end|back) ?credits?\b|\bclosing\b|\bthe end\b", t):
        return "closing credits", None
    if "credits" in t.split():
        return "credits", None
    if re.search(r"\b(?:retail )?sample\b", t):
        return "sample", None
    keys = [(i, plain(x)) for i, x in enumerate(toc)]
    m = re.search(r"\b(?:chapter|chap|ch) ?([a-z0-9]+(?: [a-z0-9]+)?)", t)
    n = number_of(m.group(1)) if m else None
    if n is not None:
        for i, k in keys:
            c = re.match(r"(?:chapter|ch) ([a-z0-9]+(?: [a-z0-9]+)?)", k)
            if c and number_of(c.group(1)) == n:
                return "chapter", i
        numbered = [i for i, k in keys if not k.startswith(FRONT)]
        if not any(re.match(r"(?:chapter|ch) ", k) for _i, k in keys) and 1 <= n <= len(numbered):
            return "chapter", numbered[n - 1]
    best = None
    for i, k in keys:
        title = re.sub(r"^(?:chapter|ch) \S+ ?", "", k) or k
        if len(title) >= 4 and re.search(r"\b" + re.escape(title) + r"\b", t) and (not best or len(title) > best[1]):
            best = (i, len(title))
    return ("chapter", best[0]) if best else None


def natural(name):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name.lower())]


def chapter_order(toc, files, spoken=None):
    """{"rows": [(file, what it is)], "problems": [...], "notes": [...]}. TOC: the chapter titles in order; FILES: names
    without their suffix, in upload order; SPOKEN: {file: the first words read in it}."""
    rows, problems, notes, seen, last = [], [], [], {}, (-1, "")
    spoken = spoken or {}
    for n, f in enumerate(files):
        what = section_of(re.sub(r"[_\-.]+", " ", f), toc)
        heard = section_of(" ".join(words_only(spoken[f])[:14]), toc) if spoken.get(f) else None
        if what and what[0] == "credits":
            what = ("opening credits" if n < len(files) / 2 else "closing credits", None)
        if heard and heard[0] == "chapter":
            if what and what[0] == "chapter" and what != heard:
                problems.append(f"{f}: the name says {toc[what[1]]!r}, and the reader says {toc[heard[1]]!r}")
            what = heard
        if not what:
            problems.append(f"{f}: can't tell which part of the book it is (name it for its chapter)")
            rows.append((f, "?"))
            continue
        kind, i = what
        rows.append((f, toc[i] if kind == "chapter" else kind))
        if what in seen:
            problems.append(f"{toc[i] if kind == 'chapter' else kind}: twice ({seen[what]} and {f})")
            continue
        seen[what] = f
        if kind == "chapter":
            if i < last[0]:
                problems.append(f"{f}: {toc[i]!r} comes after {toc[last[0]]!r} ({last[1]})")
            else:
                last = (i, f)
    names = [w for _f, w in rows]
    body = [k for k, w in enumerate(names) if w not in ("opening credits", "closing credits", "sample")]
    for kind, right, where in (("opening credits", 0, "first"), ("closing credits", None, "last")):
        if kind not in names:
            problems.append(f"no {kind}")
        elif body and (names.index(kind) > body[0] if right == 0 else names.index(kind) < body[-1]):
            problems.append(f"{kind} ({files[names.index(kind)]}) should come {where}")
    for i, title in enumerate(toc):
        if ("chapter", i) not in seen:
            problems.append(f"missing: {title}")
    if "sample" not in names:
        notes.append("no retail sample among the files")
    return {"rows": rows, "problems": problems, "notes": notes}


def words_only(text):
    return [w for _k, w, _t in transcript_words(text)]


# ------------------------------------------------------------------ between two editions
def alike(a, b):
    sm = difflib.SequenceMatcher(None, a.split(), b.split(), autojunk=False)
    return sm.ratio() if sm.real_quick_ratio() > 0.5 and sm.quick_ratio() > 0.5 else 0.0


def editions(old, new):
    """{"corrected": [(chapter, n, was, now)], "rewritten": [...], "added": [(chapter, n, text)], "moved": [(from
    chapter, to chapter, text)], "removed": [...], "chapters_added", "chapters_removed", "chapters_renamed"}."""
    ta, tb = [t for _c, _n, t in old], [t for _c, _n, t in new]
    # 1. the paragraphs that are the same, in the order they come
    where = {}
    for j, t in enumerate(tb):
        where.setdefault(" ".join(t.lower().split()), []).append(j)
    pairs, used = {}, set()
    for i, t in enumerate(ta):
        same = where.get(" ".join(t.lower().split()))
        if same:
            pairs[i] = same.pop(0)
            used.add(pairs[i])
    # 2. between two that stayed in order, each new paragraph and the old one it's most like
    kept = _rising(sorted(pairs.items()))
    for (i1, j1), (i2, j2) in zip([(-1, -1)] + kept, kept + [(len(ta), len(tb))]):
        olds = [i for i in range(i1 + 1, i2) if i not in pairs]
        for j in range(j1 + 1, j2):
            if j in used or not olds or len(olds) * (j2 - j1) > 40_000:
                continue
            best = max((alike(ta[i], tb[j]), -i) for i in olds)
            if best[0] >= 0.6:
                olds.remove(-best[1])
                pairs[-best[1]] = j
                used.add(j)
    # 3. the ones left: moved and touched up on the way
    olds, news = [i for i in range(len(ta)) if i not in pairs], [j for j in range(len(tb)) if j not in used]
    for j in news if len(olds) * len(news) <= 100_000 else []:
        best = max(((alike(ta[i], tb[j]), -i) for i in olds), default=(0, 0))
        if best[0] >= 0.85 and len(tb[j].split()) >= 8:
            olds.remove(-best[1])
            pairs[-best[1]] = j
            used.add(j)
    out = {k: [] for k in ("corrected", "rewritten", "added", "moved", "removed")}
    in_order = set(_rising(sorted(pairs.items())))
    for i, j in sorted(pairs.items(), key=lambda t: t[1]):
        ch, n, now = new[j]
        if (i, j) not in in_order:
            out["moved"].append((old[i][0], ch, now))
        if ta[i] != now:
            out["corrected" if alike(ta[i], now) >= 0.85 or ta[i].lower() == now.lower() else "rewritten"].append(
                (ch, n, ta[i], now))
    out["added"] = [new[j] for j in range(len(tb)) if j not in used]
    out["removed"] = [old[i] for i in range(len(ta)) if i not in pairs]
    ca, cb = (list(dict.fromkeys(c for c, _n, _t in x)) for x in (old, new))
    lost, fresh = [c for c in ca if c not in cb], [c for c in cb if c not in ca]
    renamed = []
    for c in list(lost):
        first = {t for ch, _n, t in old if ch == c}
        for f in list(fresh):
            if len(first & {t for ch, _n, t in new if ch == f}) * 2 >= max(1, len(first)):
                renamed.append((c, f))
                lost.remove(c)
                fresh.remove(f)
                break
    out.update(chapters_added=fresh, chapters_removed=lost, chapters_renamed=renamed)
    return out


# ------------------------------------------------------------------ a series' style sheet
QUOTED = re.compile(r"\u201c[^\u201d]*(?:\u201d|$)|(?<![\w\"])\"[^\"]*(?:\"|$)")
BOOKS = {"Genesis": "Gen", "Exodus": "Exod", "Leviticus": "Lev", "Numbers": "Num", "Deuteronomy": "Deut",
         "Joshua": "Josh", "Judges": "Judg", "Samuel": "Sam", "Kings": "Kgs", "Chronicles": "Chron", "Nehemiah": "Neh",
         "Esther": "Esth", "Psalms": "Ps", "Psalm": "Ps", "Proverbs": "Prov", "Ecclesiastes": "Eccles", "Isaiah": "Isa",
         "Jeremiah": "Jer", "Lamentations": "Lam", "Ezekiel": "Ezek", "Daniel": "Dan", "Hosea": "Hos", "Micah": "Mic",
         "Habakkuk": "Hab", "Zephaniah": "Zeph", "Haggai": "Hag", "Zechariah": "Zech", "Malachi": "Mal",
         "Matthew": "Matt", "Romans": "Rom", "Corinthians": "Cor", "Galatians": "Gal", "Ephesians": "Eph",
         "Philippians": "Phil", "Colossians": "Col", "Thessalonians": "Thess", "Timothy": "Tim", "Hebrews": "Heb",
         "Peter": "Pet", "Revelation": "Rev"}
SHORT = {v: k for k, v in BOOKS.items() if k != "Psalms"}
SHORT.update({"Ex": "Exodus", "Mt": "Matthew", "Lk": "Luke", "Jn": "Jo" "hn", "Mk": "Mark", "Pss": "Psalms"})
REF = re.compile(r"\b((?:[1-3] )?)(" + "|".join(sorted(list(BOOKS) + list(SHORT), key=len, reverse=True))
                 + r")(\.?) (\d{1,3})([:.])(\d{1,3})(?:\s?([-\u2013\u2014])\s?(\d{1,3}))?")
UNIT = re.compile(r"\s*(?:%|percent\b|a\.?m\b|p\.?m\b|:\d|\.\d|,\d{3})", re.I)


def style_check(rules, paras):
    """[{chapter, para, found, want, why, near}] where the text outside quotations departs from RULES: {"spelling":
    {other: preferred}, "capitals": [as written], "numerals": "words-under-N"|"digits", "scripture":
    "full"|"short", "range": "en"|"hyphen"}."""
    out = []
    for ch, n, text in paras:
        held = [m.span() for m in QUOTED.finditer(text)]
        if len(text) > 1 and text.lstrip().startswith(">"):
            continue

        def note(m, want, why):
            s, e = m.span()
            if any(a < e and s < b for a, b in held):
                return
            out.append({"chapter": ch, "para": n, "found": m.group(0), "want": want, "why": why,
                        "near": " ".join(text[max(0, s - 30):e + 30].split())})
        for other, want in (rules.get("spelling") or {}).items():
            for m in re.finditer(r"(?<![\w-])" + re.escape(other) + r"(?![\w-])", text, re.I):
                w = want[0].upper() + want[1:] if m.group(0)[0].isupper() and want[0].islower() else want
                if m.group(0) != w and m.group(0) != want:
                    note(m, w, "spelling")
        for want in rules.get("capitals") or []:
            for m in re.finditer(r"(?<![\w-])" + re.escape(want) + r"(?![\w-])", text, re.I):
                opens = m.start() == 0 or re.search(r"[.!?][\"'\u201d\u2019)]*\s+[\"'\u201c\u2018(]*$", text[:m.start()])
                if m.group(0) != want and not (opens and m.group(0) == want[0].upper() + want[1:]):
                    note(m, want, "capitals")
        refs = [m.span() for m in REF.finditer(text)]
        for m in REF.finditer(text):
            pre, book, dot, c, sep, v, dash, end = m.groups()
            b = book
            if rules.get("scripture") == "full":
                b, dot = SHORT.get(book, book), "" if book in SHORT else dot
            elif rules.get("scripture") == "short" and book in BOOKS:
                b, dot = BOOKS[book], "."
            elif rules.get("scripture") == "short":
                dot = "."
            d = {"en": "\u2013", "hyphen": "-"}.get(rules.get("range"), dash) if dash else ""
            want = f"{pre}{b}{dot} {c}:{v}" + (f"{d}{end}" if dash else "")
            if want != m.group(0) and (rules.get("scripture") or rules.get("range")):
                note(m, want, "scripture reference")
        how = str(rules.get("numerals") or "")
        limit = re.fullmatch(r"words-under-(\d+)", how)
        if limit:
            for m in re.finditer(r"(?<![\w$#:.,/\u2013-])\d{1,3}(?![\w/\u2013-])", text):
                if any(a <= m.start() < b for a, b in refs) or UNIT.match(text[m.end():]):
                    continue
                if int(m.group(0)) < int(limit.group(1)) and not re.search(
                        r"(?i)\b(?:chapter|page|verse|verses|psalm|psalms|figure|table|part|no\.?|january|february|march|"
                        r"april|may|june|july|august|september|october|november|december)\s$", text[:m.start()]):
                    w = number_words(int(m.group(0)))
                    if w:
                        note(m, "-".join(w) if len(w) == 2 and w[0] in TENS else " ".join(w), "numerals")
        elif how == "digits":
            for m in re.finditer(r"(?i)\b(" + "|".join(TENS) + r")(?:-(" + "|".join(SMALL[1:10]) + r"))?\b|\b("
                                 + "|".join(SMALL[10:]) + r")\b", text):
                note(m, str(number_of(m.group(0))), "numerals")
    return out
