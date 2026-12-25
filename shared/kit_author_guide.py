"""kit_author_guide: a group's questions tied to the page (kit-author questions), and the promises on the back cover held against the book
(kit-author promise); both 1.9.6. By the words they share, for you to judge: no model reads anything, and no file is changed."""
import math
import pathlib
import re

from kit_author_audio import read_text, the_manuscript
from kit_author_base import Fail, opt
from kit_author_books import books, find_book
from kit_author_extras import bag, flag, sentences

ASK = re.compile(r"^\s*(?:(?:\d{1,3}|[a-z])[.)]|[-*\u2022])?\s*(\S.*\?)\s*$")
HEAD = re.compile(r"(?i)^\s*#*\s*((?:chapter|part)\s+\w+.*|introduction|epilogue|prologue)\s*$")
PLAIN = set("chapter book reader readers question group think feel story author page part why what how does did would".split())
OPEN = re.compile(r"(?i)\b(?:you(?:'ll| will)|learn|discover|find out|how to|why|shows?|teaches|reveals?|explores?|answers?|helps?|gives|offers|walks? you|steps?|ways?|keys?|\d+|inside)\b")


def book_of(argv):
    file, milestone = opt(argv, "--file"), opt(argv, "--milestone")
    title = argv.pop(0) if argv else ""
    if not title:
        raise Fail('which book? kit-author questions "TITLE" QUESTIONS.md [--file MANUSCRIPT]')
    b = find_book(books(), title)
    paras, name = the_manuscript(b, file, milestone)
    return b, [p for p in paras if len(p[2].split()) >= 4], name


def weigh(paras):
    sets, count = [bag(t) for _c, _n, t in paras], {}
    for s in sets:
        for w in s:
            count[w] = count.get(w, 0) + 1
    return sets, {w: math.log((len(paras) + 1) / k) + .1 for w, k in count.items()}


def best(words, paras, sets, idf, keep=None):
    """(score 0 to 1, index): the passage that shares the most of WORDS, the rare ones counting more."""
    words = {w for w in words if w in idf}
    if not words:
        return 0, None
    whole, top = sum(idf[w] for w in words), (0, None)
    for i, s in enumerate(sets):
        if keep is None or keep(i):
            near = s | (sets[i + 1] if i + 1 < len(sets) and paras[i + 1][0] == paras[i][0] else set())
            got = sum(idf[w] for w in words & s) + .5 * sum(idf[w] for w in words & (near - s))
            if got / whole > top[0]:
                top = (got / whole, i)
    return top


def quote(t, n=18):
    ws = t.split()
    return " ".join(ws[:n]) + (" ..." if len(ws) > n else "")


def cmd_questions(argv):
    argv = list(argv)
    b, paras, name = book_of(argv)
    if len(argv) != 1:
        raise Fail('questions "TITLE" QUESTIONS.md [--file MANUSCRIPT]')
    text, chapters = read_text(argv[0]), list(dict.fromkeys(c for c, _n, _t in paras))
    sets, idf = weigh(paras)
    ends = {c: max(i for i, p in enumerate(paras) if p[0] == c) for c in chapters}
    late = int(len(paras) * .85)
    first = {}
    for i, s in enumerate(sets):
        for w in s:
            first.setdefault(w, i)
    rows, here = [], None
    for ln in text.splitlines():
        h = HEAD.match(ln)
        if h and not ln.rstrip().endswith("?"):
            want = h.group(1).lower().split(":")[0].strip()
            here = next((c for c in chapters if c.lower().split(":")[0].strip() == want or c.lower() == h.group(1).lower()), None)
            continue
        m = ASK.match(ln)
        if not m:
            continue
        q = m.group(1)
        words = bag(q) - PLAIN
        score, i = best(words, paras, sets, idf, (lambda i: paras[i][0] == here) if here else None)
        if score < .34 and here:
            score, i = best(words, paras, sets, idf)
        upto = ends[here] if here else (i if i is not None else 0)
        spoils = sorted((w for w in words if first.get(w, 0) >= late and first[w] > upto), key=lambda w: -idf.get(w, 0)) if upto < late else []
        rows.append({"q": q, "at": paras[i] if i is not None and score >= .34 else None, "here": here, "spoils": spoils[:4]})
    if not rows:
        raise Fail(f"no questions in {pathlib.Path(argv[0]).name} (one to a line, each ending in ?)")
    for n, r in enumerate(rows, 1):
        print(f"{n}. {r['q']}")
        if r["at"]:
            c, k, t = r["at"]
            said = max(sentences(t) or [t], key=lambda s: len(bag(s) & bag(r["q"])))
            print(f"     {c}, paragraph {k}: \"{quote(said)}\"" + (f" (asked under {r['here']})" if r["here"] and r["here"] != c else ""))
        else:
            print("     no passage shares its words: about the whole book, or something that isn't in it")
        if r["spoils"]:
            print(f"     MAY GIVE AWAY THE ENDING: {', '.join(r['spoils'])} first comes up in the last part of the book")
    hit = {r["at"][0] for r in rows if r["at"]} | {r["here"] for r in rows if r["here"]}
    none = [c for c in chapters if c not in hit and c != "the opening"]
    print(f"\n{b['title']} ({name}): {len(rows)} questions, {sum(1 for r in rows if r['at'])} tied to a passage."
          + (f" No question on: {'; '.join(none[:12])}{' and more' if len(none) > 12 else ''}." if none else " Every chapter has one."))
    return 1 if any(r["spoils"] for r in rows) else 0


def cmd_promise(argv):
    argv = list(argv)
    everything = flag(argv, "--all")
    b, paras, name = book_of(argv)
    if len(argv) != 1:
        raise Fail('promise "TITLE" DESCRIPTION.txt [--file MANUSCRIPT] [--all]')
    text = re.sub(r"<[^>]+>", " ", read_text(argv[0]))
    sets, idf = weigh(paras)
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", ln).strip()
        lines += sentences(ln) or ([ln] if ln else [])
    rows = [s for s in lines if len(bag(s)) >= 3 and (everything or OPEN.search(s) or re.match(r"^[A-Z][^.!?]{8,90}$", s))]
    if not rows:
        raise Fail("nothing in it promises anything (--all looks at every sentence)")
    loose = 0
    for s in rows:
        words = bag(s) - PLAIN
        known = {w for w in words if w in idf}
        per = {}
        for i, p in enumerate(paras):
            got = sum(idf[w] for w in known & sets[i])
            per.setdefault(p[0], []).append((got, i))
        whole = sum(idf[w] for w in known) or 1
        rank = sorted(((sum(g for g, _i in sorted(v, reverse=True)[:3]) / whole / 1.5, max(v)) for v in per.values()), reverse=True)
        top = rank[0] if rank else (0, (0, 0))
        share = len(known) / max(1, len(words))
        kept = share >= .5 and top[0] >= .4
        loose += not kept
        print(f"{'kept ' if kept else 'LOOSE'}  {quote(s, 26)}")
        if kept:
            c, k, t = paras[top[1][1]]
            print(f"       {c}, paragraph {k}: \"{quote(max(sentences(t) or [t], key=lambda x: len(bag(x) & words)))}\"")
        else:
            gone = sorted(words - known)
            print("       no chapter clearly keeps it" + (f"; the book never uses: {', '.join(gone[:6])}" if gone else ""))
    print(f"\n{b['title']} ({name}): {len(rows) - loose} of {len(rows)} promises have a chapter behind them. By the words they share, so look before you change the cover.")
    return 1 if loose else 0
