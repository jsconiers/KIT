"""kit_libpassage: a passage you half remember, found by a few of its words in order (kit-library passage; 1.10.1). It reads the catalog and changes nothing.

  cmd(lib, argv)             passage "WORDS IN ORDER" [--in NAME] [--tag T] [--limit 5] [--json] [--safe]; LIB is kit-library, whose search this stands on
  tokens(text)               [(word, where it starts, where it ends)], a word broken at a line's end put back together
  alike(a, b)                two words that are one, allowing for a scan's usual errors (rn for m, 1 for l, cl for d) and a letter or so wrong
  best(asked, toks)          (how much of it is there, the first word's place, the last's, [(the word asked, the word found or None)]) or None

An ordinary search wants every word spelled as it is in the document. Here a third of them may be wrong, missing, or misread, as long as the rest come
in the order you gave. The documents holding the most of your words, the rarer ones counting for more, are read first, and the answer says how many
weren't read.
"""
import collections
import difflib
import functools
import json
import math
import re
import unicodedata

import kit_libsearch

READ, CHARS = 150, 40_000_000                # the most documents, and the most text, read through for one question: some seconds
GAP = 5                                      # words that may come between two of yours
ENOUGH = .6
SMALL = set("the a an and or but of to in on at for with from by as is was were be been are it its this that these those he she they his her their we our you your i not no so if "
            "then than there have has had do did will would shall can could may who which what when where".split())
WORD = re.compile(r"[^\W_]+(?:['\u2019\u00ad][^\W_]+)*")
BROKEN = re.compile(r"([^\W\d_]{2,})[-\u00ad\u2010\u00ac][ \t]*\r?\n\s*([^\W\d_]{2,})")
SCAN = (("rn", "m"), ("vv", "w"), ("cl", "d"), ("ii", "n"), ("\u017f", "s"), ("0", "o"), ("1", "l"), ("5", "s"), ("8", "b"), ("i", "l"), ("!", "l"))


@functools.lru_cache(maxsize=200000)
def _plain(w):
    w = w.lower().replace("\u2019", "'").replace("\u00ad", "")
    return w if w.isascii() else "".join(c for c in unicodedata.normalize("NFD", w) if not unicodedata.combining(c))      # an accent doesn't count, as in search


def tokens(text):
    """A hyphen at a line's end is a break in one word, mostly ("remem-" and "bered"), so the two halves are one word here."""
    out, joins, end = [], {m.start(): m for m in BROKEN.finditer(text)}, 0
    for m in WORD.finditer(text):
        if m.start() < end:
            continue
        j = joins.get(m.start())
        if j:
            out.append((_plain(j.group(1) + j.group(2)), j.start(), j.end()))
            end = j.end()
        else:
            out.append((_plain(m.group()), m.start(), m.end()))
    return out


def _scanned(w):
    for a, b in SCAN:
        w = w.replace(a, b)
    return w


@functools.lru_cache(maxsize=200000)
def alike(a, b):
    if a == b:
        return True
    if a.isdigit() and b.isdigit():
        return False                                         # 1844 isn't 1843, however close
    if _scanned(a) == _scanned(b):
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 3:
        return False
    if a.startswith(b) or b.startswith(a):                   # record, recorded
        return True
    s = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return s.real_quick_ratio() >= .8 and s.quick_ratio() >= .8 and s.ratio() >= .8


def _weight(w):
    return .3 if w in SMALL else 1.0


def best(asked, toks):
    """The stretch of the document that keeps the most of ASKED in order. Small words count for less, and never begin a stretch."""
    kinds = {w for w, _a, _b in toks}
    at = collections.defaultdict(list)                       # a place in the document -> which of the asked words could be there
    fits = [{k for k in kinds if alike(w, k)} for w in asked]
    for i, (w, _a, _b) in enumerate(toks):
        for n, f in enumerate(fits):
            if w in f:
                at[i].append(n)
    whole, top = sum(map(_weight, asked)), None
    chains = {}                                              # (place, which word) -> (weight, the first place, the one before)
    for i in sorted(at):
        for n in at[i]:
            w = _weight(asked[n]) * (1 if toks[i][0] == asked[n] else .95)
            here = (w, i, None) if asked[n] not in SMALL else None
            for back in range(max(0, i - GAP - 1), i):
                for m in at.get(back, ()):
                    c = chains.get((back, m))
                    if c and m < n and (here is None or c[0] + w > here[0]):
                        here = (c[0] + w, c[1], (back, m))
            if here:
                chains[i, n] = here
                if top is None or here[0] > top[0]:
                    top = (here[0], i, n)
    if top is None:
        return None
    found, step = {}, (top[1], top[2])
    while step:
        found[step[1]] = step[0]
        step = chains[step][2]
    return top[0] / whole, chains[top[1], top[2]][1], top[1], [(w, toks[found[n]][0] if n in found else None) for n, w in enumerate(asked)]


def candidates(db, asked, coll=None, tag=None):
    """[document number], the likeliest first: by how many of the words it holds, and how many of each two that come together, the rare ones
    counting for more. Each is looked up as an ordinary search would."""
    everything = db.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    score = collections.Counter()
    for w in dict.fromkeys([w for w in asked if w not in SMALL] + [f'"{a} {b}"' for a, b in zip(asked, asked[1:]) if a not in SMALL or b not in SMALL]):
        ids = [r[0] for r in db.execute("SELECT rowid FROM fts WHERE fts MATCH ?", ("body : " + kit_libsearch.fts_query(w),))]
        for i in ids:
            score[i] += math.log(1 + everything / len(ids))
    if coll or tag:
        sql, args = (["collection = ?"] if coll else []) + (["tags LIKE ?"] if tag else []), ([coll] if coll else []) + ([f"% {tag} %"] if tag else [])
        keep = {r[0] for r in db.execute("SELECT id FROM docs WHERE " + " AND ".join(sql), args)}
        score = {i: s for i, s in score.items() if i in keep}
    return sorted(score, key=lambda i: (-score[i], i))


def find(db, asked, ids, closed=None):
    """([{"id", "score", "pairs", "words", "through", ...}], how many were read, whether it stopped before the last). Word and PDF copies of one piece are one answer."""
    out, seen, read, chars, stopped = [], set(), 0, 0, False
    for i in ids:
        row = db.execute("SELECT d.id, d.path, d.collection, d.title, d.ext, d.mtime, d.tags, f.body FROM docs d JOIN fts f ON f.rowid = d.id WHERE d.id = ?", (i,)).fetchone()
        if not row or closed and closed(row):
            continue
        piece = kit_libsearch.piece(row[1], row[3])
        if piece in seen:
            continue
        if read >= READ or chars >= CHARS:                   # only when there's one left to read (1.10.2)
            stopped = True
            break
        read += 1
        body = row[7] or ""
        chars += len(body)
        toks = tokens(body)
        got = best(asked, toks)
        if not got or got[0] < ENOUGH:
            continue
        seen.add(piece)
        a, b = toks[max(0, got[1] - 6)][1], toks[min(len(toks) - 1, got[2] + 6)][2]
        out.append({"id": row[0], "title": row[3], "collection": row[2], "path": row[1], "score": round(got[0], 3), "pairs": got[3],
                    "words": " ".join(BROKEN.sub(r"\1\2", body[a:b]).split()), "through": round(100 * toks[got[1]][1] / max(1, len(body)))})
    return sorted(out, key=lambda h: -h["score"]), read, stopped


def cmd(lib, argv):
    argv = list(argv)
    as_json, safe = lib.flag(argv, "--json"), lib.flag(argv, "--safe") or lib.SAFE
    coll, tag, limit = lib.base.opt(argv, "--in"), lib.base.opt(argv, "--tag"), lib.base.opt(argv, "--limit", "5")
    asked = [w for w, _a, _b in tokens(" ".join(argv).replace("\n", " "))]
    if sum(w not in SMALL for w in asked) < 3 or not limit.isdigit():
        raise lib.Fail('kit-library passage "WORDS IN ORDER" [--in NAME] [--tag T] [--limit 5]: at least three words beyond the small ones (the, of, and), in the order you remember them')
    if len(asked) > 40:
        raise lib.Fail("forty words at the most: the part you remember best")
    if safe:
        lib.conf.hold_for_texts()
    cfg, db = lib.load_config(), lib.connect(create=False)
    places = lib.conf.Places(cfg) if safe else None
    ids = candidates(db, asked, lib.conf.collection(cfg, coll)["name"] if coll else None, lib.base.slug(tag) if tag else None)
    hits, read, stopped = find(db, asked, ids, (lambda r: lib.conf.text_closed_reason(cfg, r[1], r[2], r[6] or "", places)) if safe else None)
    shown = hits[:int(limit)]
    unread = "" if not stopped or hits and hits[0]["score"] > .95 else f"Kit read the {read} documents with the most of your words; others hold some of them, so add a rarer word if it isn't here."
    if as_json:
        print(json.dumps({"total": len(hits), "read": read, "results": shown, "note": unread}, indent=2))
        return 0
    if not hits:
        print("No passage with most of those words in that order." + (" " + unread if unread else " Try the words you're surest of: a word Kit can't match costs more than one left out."))
        return 0
    out = []
    for n, h in enumerate(shown, 1):
        odd = [f'"{w}"' + (f' reads "{f}"' if f else " isn't there") for w, f in h["pairs"] if f != w]
        there = sum(1 for _w, f in h["pairs"] if f)
        out += [f"{n}. {h['title']}  #{h['id']}, about {h['through']}% of the way in: " + ("every word, in order" if not odd else f"{there} of {len(h['pairs'])} words, in order"),
                f"   {lib.tilde(h['path'])}", f"   ... {h['words'][:400]} ..."] + ([f"   {'; '.join(odd[:8])}"] if odd else [])
    print(lib.outside("\n".join(out), "the library's documents", "document"))
    if len(hits) > len(shown):
        print(f"({len(hits)} in all; --limit {len(hits)} for the rest)")
    print((unread + " " if unread else "") + "The catalog doesn't keep page numbers; check the words against the page before you quote them.")
    return 0
