"""kit_authormore: small additions for books (1.9.7), each one subcommand of kit-author. Its records are kit-author's (author/), for you alone.
Read-only on every manuscript; whatever it drafts is a draft.

  kit-author sample FILE                 does the sample stand alone: notes, figures, and chapter links that point outside it
  kit-author corrections "TITLE" ...     which edition has each correction, and an errata slip for an older one
  kit-author places "TITLE" ...          copies at home, on consignment, and at events, with a count that has to agree
  kit-author front "TITLE" ...           the title page, spine, edition line, and catalog sheet, checked against each other
  kit-author waste ["TITLE" ...]         what printing wasted: guessed page counts, extra proofs, leftovers, and rush reorders
  kit-author rows FILE                   "the third row": words that point at a table that has since changed
  kit-author openings FILE               every chapter's first paragraph, side by side, with repeated constructions marked
  kit-author mentions "TITLE" FILE       what readers mention in the reviews you saved: praised, missed, and nothing answered
  kit-author posts FILE --chapter N      one chapter, six posts: lines, questions, and a short teaching, drafted for you to post
  kit-author concerns "TITLE" rank       where the comments pile up: the passages by how many notes each drew
  kit-author leans DRAFT                 how often a chapter cites each work, and the stretches that rest on one author

By the words: for you to judge. Standard library only.
"""
import datetime as dt
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc
import kit_promises as kp
from kit_author_base import DIR
from kit_author_books import books, find_book

MORE = DIR / "more"
ORD = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}


def _book(name, write=False, base=None):
    path = MORE / f"{name}.json"
    d = desk.load(path, "kit-author", dict({"rows": []}, **(base or {})), write) if (write or path.exists()) else dict({"rows": []}, **(base or {}))
    return path, d


def _blocks(f):
    p = pathlib.Path(f).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {f}")
    try:
        return doc.blocks(p)
    except Exception as e:  # noqa: BLE001 - a file that can't be read is said plainly
        raise desk.Fail(f"can't read {p.name} ({type(e).__name__}: {str(e)[:80]})")


def _title(name):
    return find_book(books(), name)["title"]


# ------------------------------------------------------------------ does the sample stand alone? (o24)
def cmd_sample(argv):
    if len(argv) != 1:
        raise desk.Fail("kit-author sample EXCERPT-FILE")
    blocks = _blocks(argv[0])
    whole = "\n".join(b.text for b in blocks)
    chapters = {m.group(1).lower() for b in blocks if b.kind == "heading" for m in [re.match(r"(?i)\s*chapter\s+(\w+)", b.text)] if m}
    figures = {m.lower() for m in re.findall(r"(?im)^\s*(?:figure|fig\.|table)\s+(\d+)", whole)}
    notes = set(re.findall(r"(?m)^\[\^(\w+)\]:", whole)) | set(re.findall(r"(?im)^\s*(\d+)\.\s+\S", whole))
    out = []
    for b in blocks:
        if b.kind == "heading":
            continue
        for s in doc.sentences(b.text):
            for m in re.finditer(r"(?i)\b(?:see |in |from )?chapter\s+(\w+)", s):
                if m.group(1).lower() not in chapters and m.group(1).lower() not in ("one", "the", "this", "that", "a"):
                    out.append((b.where, f"points to chapter {m.group(1)}, which isn't in the sample", s))
            for m in re.finditer(r"(?i)\b(figure|fig\.|table)\s+(\d+)", s):
                if m.group(2) not in figures and not re.match(r"(?i)\s*(?:figure|fig\.|table)\s+\d+", s):
                    out.append((b.where, f"points to {m.group(1).lower().rstrip('.')} {m.group(2)}, which isn't in the sample", s))
            for m in re.finditer(r"\[\^(\w+)\]", s):
                if m.group(1) not in notes:
                    out.append((b.where, f"has note {m.group(1)}, whose text isn't in the sample", s))
            if re.search(r"(?i)\b(?:as (?:we|you) saw (?:earlier|before|in the (?:last|previous) chapter)|in the (?:last|previous|next) chapter|later in (?:this|the) book|the appendix|appendix [a-z]\b|on page \d+)", s):
                out.append((b.where, "leans on a part of the book the reader of a sample won't have", s))
    for where, why, s in out:
        print(f"{where}: {why}\n    \"{kd.clip(s, 150)}\"")
    print(f"{pathlib.Path(argv[0]).name}: " + (f"{desk.plural(len(out), 'place')} that point{'s' if len(out) == 1 else ''} outside it." if out else "it stands alone: nothing points outside it."))
    return 1 if out else 0


# ------------------------------------------------------------------ which edition has the correction (o25)
def cmd_corrections(argv):
    at, fixed, for_, write = desk.opt(argv, "--at", ""), desk.opt(argv, "--fixed-in", ""), desk.opt(argv, "--for"), desk.flag(argv, "--write")
    usage = 'kit-author corrections "TITLE" [add "WHAT\'S WRONG, AND WHAT IT SHOULD SAY" --at "ch. 3, p. 41" [--fixed-in "ebook 2; paperback 3"] | fixed N "paperback 3" | slip --for "paperback 2" [--write]]'
    if not argv:
        raise desk.Fail(usage)
    title, rest = _title(argv[0]), argv[1:]
    path, d = _book("corrections", bool(rest) and rest[0] != "slip")
    mine = [r for r in d["rows"] if r["book"] == title]
    split = lambda s: [" ".join(x.split()).lower()[:40] for x in s.split(";") if x.strip()]  # noqa: E731
    if rest[:1] == ["add"] and len(rest) == 2:
        d["rows"].append({"id": desk.new_id(d), "book": title, "what": " ".join(rest[1].split())[:300], "at": at[:60], "in": split(fixed), "on": kd.today().isoformat()})
        desk.save(path, d, "kit-author")
        mine = [r for r in d["rows"] if r["book"] == title]
    elif rest[:1] == ["fixed"] and len(rest) == 3:
        r = desk.find(mine, rest[1], "correction", "what")
        r["in"] = sorted(set(r["in"]) | set(split(rest[2])))
        desk.save(path, d, "kit-author")
    elif rest[:1] == ["slip"] and for_:
        left = [r for r in mine if for_.strip().lower() not in r["in"]]
        text = f"# Errata: {title} ({for_})\n\n" + ("\n".join(f"- {r['at'] + ': ' if r['at'] else ''}{r['what']}" for r in left) or "No corrections to list for this edition.") + "\n"
        if write:
            print(f"Drafted: {desk.draft('errata-' + re.sub(r'[^a-z0-9]+', '-', (title + ' ' + for_).lower()).strip('-')[:60], text)} ({desk.plural(len(left), 'correction')})")
        else:
            print(text, end="")
        return 0
    elif rest:
        raise desk.Fail(usage)
    eds = sorted({e for r in mine for e in r["in"]})
    for r in mine:
        print(f"{r['id']}. {r['at'] + ': ' if r['at'] else ''}{r['what']}\n     corrected in: {', '.join(r['in']) or 'NO EDITION YET'}")
    if mine:
        print(f"{desk.plural(len(mine), 'correction')}; editions that carry any: {', '.join(eds) or 'none'}. An errata slip for an older one: kit-author corrections \"{title}\" slip --for \"paperback 1\"")
    else:
        print(f"No corrections kept for {title}.")
    return 1 if any(not r["in"] for r in mine) else 0


# ------------------------------------------------------------------ copies in three places (o84)
def cmd_places(argv):
    usage = 'kit-author places "TITLE" [home N | consignment "SHOP" N | event "WHICH" N]'
    if not argv:
        raise desk.Fail(usage)
    import kit_author_stock as st
    title, rest = _title(argv[0]), argv[1:]
    path, d = _book("places", bool(rest))
    if rest:
        kind = rest[0]
        if kind not in ("home", "consignment", "event") or len(rest) != (2 if kind == "home" else 3):
            raise desk.Fail(usage)
        where = "home" if kind == "home" else " ".join(rest[1].split())[:60]
        n = int(desk.number(rest[-1], "the count", 0, 100000, True))
        d["rows"] = [r for r in d["rows"] if (r["book"], r["kind"], r["where"].lower()) != (title, kind, where.lower())]
        if n:
            d["rows"].append({"id": desk.new_id(d), "book": title, "kind": kind, "where": where, "n": n, "on": kd.today().isoformat()})
        desk.save(path, d, "kit-author")
    mine = [r for r in d["rows"] if r["book"] == title]
    for kind in ("home", "consignment", "event"):
        rows = [r for r in mine if r["kind"] == kind]
        print(f"  {kind}: {sum(r['n'] for r in rows)}" + (" (" + "; ".join(f"{r['where']} {r['n']}, counted {kd.fmt(dt.date.fromisoformat(r['on']))}" for r in rows) + ")" if rows and kind != "home" else ""))
    total, left = sum(r["n"] for r in mine), st._left(st.sales(), title)["left"]
    ok = total == left
    print(f"{title}: {total} counted in the three places; your copies ledger says {left} left. " + ("They agree." if ok else f"THEY DON'T AGREE: {abs(total - left)} {'more counted than the ledger has' if total > left else 'unaccounted for'}."))
    return 0 if ok else 1


# ------------------------------------------------------------------ the front matter, edition by edition (o86)
PARTS = ("title-page", "spine", "edition-line", "catalog")


def cmd_front(argv):
    said = {p: desk.opt(argv, "--" + p) for p in PARTS}
    ed = desk.opt(argv, "--edition", "")
    if len(argv) != 1:
        raise desk.Fail('kit-author front "TITLE" [--edition "paperback 2"] [--title-page "..."] [--spine "..."] [--edition-line "..."] [--catalog "..."]')
    title = _title(argv[0])
    path, d = _book("front", any(said.values()))
    key = (title, ed.strip().lower())
    r = next((r for r in d["rows"] if (r["book"], r["edition"]) == key), None)
    if any(said.values()):
        if r is None:
            r = dict({"id": desk.new_id(d), "book": title, "edition": key[1]}, **{p: "" for p in PARTS})
            d["rows"].append(r)
        r.update({p: " ".join(v.split())[:300] for p, v in said.items() if v})
        desk.save(path, d, "kit-author")
    if r is None:
        print(f"Nothing kept for {title}" + (f", {ed}" if ed else "") + " yet: give each part's words as printed.")
        return 0
    probs = [f"the {p.replace('-', ' ')} hasn't been given" for p in PARTS if not r[p]]
    have = {p: r[p] for p in PARTS if r[p]}
    norm = lambda s: " ".join(re.findall(r"[a-z0-9]+", s.lower()))  # noqa: E731
    for p, text in have.items():
        if norm(title) not in norm(text) and p != "edition-line":
            probs.append(f"the {p.replace('-', ' ')} doesn't carry the title as the book has it (\"{title}\")")
    years = {p: set(re.findall(r"\b(?:19|20)\d\d\b", t)) for p, t in have.items()}
    nums = {p: set(re.findall(r"(?i)\b(\d+)(?:st|nd|rd|th)?\s+edition|\bedition\s+(\d+)", t)) for p, t in have.items()}
    flat = {p: {x for pair in v for x in pair if x} for p, v in nums.items()}
    if len({frozenset(v) for v in years.values() if v}) > 1:
        probs.append("the year differs: " + "; ".join(f"{p.replace('-', ' ')} says {', '.join(sorted(v))}" for p, v in years.items() if v))
    if len({frozenset(v) for v in flat.values() if v}) > 1:
        probs.append("the edition number differs: " + "; ".join(f"{p.replace('-', ' ')} says {', '.join(sorted(v))}" for p, v in flat.items() if v))
    for p in PARTS:
        print(f"  {p.replace('-', ' ')}: {r[p] or '(not given)'}")
    for x in probs:
        print(f"CHECK: {x}")
    print(f"{title}{', ' + ed if ed else ''}: " + (f"{desk.plural(len(probs), 'thing')} to settle before it's printed." if probs else "the four agree."))
    return 1 if probs else 0


# ------------------------------------------------------------------ what printing wasted (o87)
def cmd_waste(argv):
    cost, why = desk.opt(argv, "--cost"), desk.opt(argv, "--why", "")
    usage = 'kit-author waste ["TITLE" guess|proof|leftover|reorder N --cost TOTAL [--why "WHAT CAUSED IT"]]'
    path, d = _book("waste", bool(argv))
    if argv:
        if len(argv) != 3 or argv[1] not in ("guess", "proof", "leftover", "reorder") or not cost:
            raise desk.Fail(usage + "\n  guess: a cover redone for a page count that was guessed; proof: a proof beyond the first; leftover: copies ordered and not needed; reorder: a rush order")
        d["rows"].append({"id": desk.new_id(d), "book": _title(argv[0]), "kind": argv[1], "n": int(desk.number(argv[2], "the count", 0, 100000, True)),
                          "cost": round(desk.number(cost, "--cost", 0, 1_000_000), 2), "why": why[:200], "on": kd.today().isoformat()})
        desk.save(path, d, "kit-author")
    year = str(kd.today().year)
    rows = [r for r in d["rows"] if r["on"][:4] == year]
    names = {"guess": "page counts guessed", "proof": "extra proofs", "leftover": "copies left over", "reorder": "rush reorders"}
    for kind, label in names.items():
        mine = [r for r in rows if r["kind"] == kind]
        if mine:
            print(f"{label}: ${sum(r['cost'] for r in mine):,.2f} ({sum(r['n'] for r in mine)})" + "".join(f"\n    {r['book']}: {r['why']}" for r in mine if r["why"]))
    print(f"What printing wasted in {year}: ${sum(r['cost'] for r in rows):,.2f}." if rows else f"Nothing recorded as wasted in {year}.")
    return 0


# ------------------------------------------------------------------ "the third row" (o88)
ROWREF = re.compile(r"(?i)\b(?:the\s+)?(" + "|".join(ORD) + r"|last|\d{1,2}(?:st|nd|rd|th))\s+(row|column)\b|\b(row|column)\s+(\d{1,2})\b")


def cmd_rows(argv):
    if len(argv) != 1:
        raise desk.Fail("kit-author rows MANUSCRIPT")
    blocks = _blocks(argv[0])
    tables = {}
    for i, b in enumerate(blocks):
        if b.kind == "row":
            key = (b.section, (doc.table_row(b) or (1, 1))[0])
            t = tables.setdefault(key, {"at": i, "rows": 0, "cols": 0})
            t["rows"] += 1
            t["cols"] = max(t["cols"], len(b.cells))
    out = n = 0
    for i, b in enumerate(blocks):
        if b.kind not in ("para", "caption"):
            continue
        for m in ROWREF.finditer(b.text):
            word, what = (m.group(1) or m.group(4)).lower(), (m.group(2) or m.group(3)).lower()
            if word == "last":
                continue
            want = ORD.get(word) or int(re.match(r"\d+", word).group(0))
            near = sorted((abs(t["at"] - i), t) for (sec, _n), t in tables.items() if sec == b.section) or sorted((abs(t["at"] - i), t) for t in tables.values())
            n += 1
            if not near:
                out += 1
                print(f"{b.where}: \"{m.group(0)}\", and there's no table in the manuscript to have one")
                continue
            t = near[0][1]
            have = t["rows"] - 1 if what == "row" else t["cols"]            # the heading row isn't one a reader counts
            if want > have:
                out += 1
                print(f"{b.where}: \"{m.group(0)}\", and the nearest table has {have} {what}{'s' if have != 1 else ''} now\n    \"{kd.clip(b.text, 140)}\"")
    print(f"{desk.plural(n, 'mention')} of a row or a column by its place; " + (f"{out} that the table no longer has." if out else "each is still there."))
    return 1 if out else 0


# ------------------------------------------------------------------ chapter openings, side by side (o89)
KINDS = (("the weather or the light", r"(?i)^(?:the\s+)?(?:rain|sun|wind|snow|fog|dawn|morning light|sky|storm|heat|cold)\b|\b(?:rained|shone|dawned)\b"),
         ("a time of day or a date", r"(?i)^(?:the next|that|one|early|late|by|at|on|in the)\s+(?:morning|evening|night|day|afternoon|week|dawn|noon|dusk)\b|^\w+ (?:days?|weeks?|years?|hours?) (?:later|before)\b"),
         ("someone speaking", r"^[\"“']"), ("someone waking", r"(?i)\b(?:woke|awoke|opened (?:his|her|their|my) eyes)\b"), ("it was", r"(?i)^(?:it|there) (?:was|were|is|had)\b"))


def cmd_openings(argv):
    if len(argv) != 1:
        raise desk.Fail("kit-author openings MANUSCRIPT")
    blocks, rows, head = _blocks(argv[0]), [], None
    for b in blocks:
        if b.kind == "heading":
            head = b.text if re.match(r"(?i)\s*(?:chapter|part|prologue|epilogue|\d+\b)", b.text) or (b.level or 9) <= 2 else head
            took = False
        elif head and b.kind == "para" and not took and len(b.text.split()) >= 4:
            first = (doc.sentences(b.text) or [b.text])[0]
            rows.append((head, first, " ".join(first.lower().split()[:2]), next((k for k, rx in KINDS if re.search(rx, first)), "")))
            took = True
    if len(rows) < 2:
        raise desk.Fail("fewer than two chapters with a first paragraph were found (headings that start with Chapter, Part, or a number)")
    words, kinds = {}, {}
    for _h, _f, two, kind in rows:
        words[two] = words.get(two, 0) + 1
        if kind:
            kinds[kind] = kinds.get(kind, 0) + 1
    marked = 0
    for h, first, two, kind in rows:
        notes = ([f"{words[two]} chapters open with \"{two}\""] if words[two] > 1 else []) + ([f"{kinds[kind]} open with {kind}"] if kind and kinds[kind] > 1 else [])
        marked += bool(notes)
        print(f"{kd.clip(h, 40)}: {kd.clip(first, 120)}" + (f"\n    REPEATED: {'; '.join(notes)}" if notes else ""))
    print(f"{len(rows)} openings; {marked} that open the way another does." if marked else f"{len(rows)} openings, no two alike in their first words or their kind.")
    return 1 if marked else 0


# ------------------------------------------------------------------ what readers mention (o92)
GOOD = re.compile(r"(?i)\b(?:loved?|beautiful\w*|moving|powerful|favou?rite|couldn't put|wonderful|enjoyed|gripping|vivid|hope\w*|comfort\w*|helpful|recommend\w*|blessed)\b")
MISSED = re.compile(r"(?i)\b(?:wish(?:ed)?|wanted more|more of|too (?:long|short|slow|fast|much|many)|slow|confus\w+|didn't (?:understand|like)|missing|lacked?|hard to follow|dragg\w+|repetit\w+|rushed|but\b)")


def cmd_mentions(argv):
    if len(argv) != 2:
        raise desk.Fail('kit-author mentions "TITLE" REVIEWS-FILE   (the public reviews, saved by you: one to a paragraph, or a CSV with a review column)')
    title = _title(argv[0])
    p = pathlib.Path(argv[1]).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {argv[1]}")
    raw = p.read_text(encoding="utf-8-sig", errors="replace")
    reviews = [x for x in re.split(r"\n\s*\n", raw) if x.strip()]
    if p.suffix.lower() == ".csv":
        import csv
        import io
        rows = list(csv.DictReader(io.StringIO(raw)))
        col = next((k for k in (rows[0] if rows else {}) if k and re.search(r"(?i)review|text|comment|body", k)), None)
        reviews = [r[col] for r in rows if col and (r.get(col) or "").strip()]
    if not reviews:
        raise desk.Fail(f"{p.name} has no reviews Kit can read")
    skip = kp.words(title + " book read reading story author really just very much many with this that have was were")
    tally, said = {"praised": {}, "missed": {}}, {}
    for rv in reviews:
        for s in doc.sentences(" ".join(rv.split())):
            for side, rx in (("missed", MISSED), ("praised", GOOD)):
                if rx.search(s):
                    rest = rx.sub(" ", s)
                    for w in kp.words(rest) - skip:
                        tally[side][w] = tally[side].get(w, 0) + 1
                    for w in re.findall(r"[a-z][a-z0-9'-]{2,}", rest.lower()):          # the word as readers wrote it, to show
                        for stem in kp.words(w):
                            said.setdefault(stem, {})[w] = said.setdefault(stem, {}).get(w, 0) + 1
                    break
    as_said = lambda stem: max(sorted(said.get(stem, {stem: 1}).items()), key=lambda x: x[1])[0]  # noqa: E731
    print(f"{title}: {desk.plural(len(reviews), 'review')} read")
    for side, label in (("praised", "What's praised"), ("missed", "What's missed")):
        top = sorted(((n, w) for w, n in tally[side].items() if n >= 2), reverse=True)[:8]
        print(f"  {label}: " + (", ".join(f"{as_said(w)} ({n})" for n, w in top) if top else "nothing that comes up twice"))
    print("Words that recur near praise, and near a wish or a but. Nothing is answered for you, and no reviewer is named.")
    return 0


# ------------------------------------------------------------------ one chapter, six posts (o93)
def cmd_posts(argv):
    chap, write = desk.opt(argv, "--chapter"), desk.flag(argv, "--write")
    if len(argv) != 1 or not chap:
        raise desk.Fail("kit-author posts MANUSCRIPT --chapter N [--write]")
    blocks = _blocks(argv[0])
    want = re.compile(r"(?i)^\s*(?:chapter\s+)?" + re.escape(chap.strip()) + r"\b")
    mine, on = [], False
    for b in blocks:
        if b.kind == "heading" and re.match(r"(?i)\s*(?:chapter|\d+\b)", b.text):
            on = bool(want.match(b.text))
        elif on and b.kind == "para":
            mine.append(b.text)
    if not mine:
        raise desk.Fail(f"no chapter {chap} with words in it (headings that start with Chapter N, or the number)")
    sents = [s for t in mine for s in doc.sentences(t)]
    lines = sorted((s for s in sents if 6 <= len(s.split()) <= 22 and not s.endswith("?") and not re.match(r"(?i)^(?:he|she|they|it|and|but|then|so)\b", s) and "\"" not in s and "“" not in s),
                   key=lambda s: (-len(kp.words(s)) / max(1, len(s.split())), len(s)))[:3]
    asks = [s for s in sents if s.endswith("?") and 4 <= len(s.split()) <= 25][:2]
    teach = max(mine, key=lambda t: len(re.findall(r"(?i)\b(?:because|so that|therefore|which means|this is why|that is why)\b", t)) * 50 + min(len(t.split()), 120))
    posts = [("A line", s) for s in lines] + [("A question", s) for s in asks] + [("A short teaching", kd.clip(teach, 600))]
    if len(posts) < 6:
        posts += [("A line", s) for s in sents if 6 <= len(s.split()) <= 22 and s not in lines and s not in asks][:6 - len(posts)]
    name = pathlib.Path(argv[0]).stem
    text = f"# Six posts from chapter {chap} of {name}\n\nDrafts in the chapter's own words, for you to choose from, trim, and post. Kit posts nothing.\n\n" + "\n\n".join(f"## {i}. {kind}\n\n{s}" for i, (kind, s) in enumerate(posts, 1)) + "\n"
    if write:
        print(f"Drafted: {desk.draft('posts-' + re.sub(r'[^a-z0-9]+', '-', (name + ' ch ' + chap).lower()).strip('-')[:60], text)} ({desk.plural(len(posts), 'post')})")
    else:
        print(text, end="")
    return 0


# ------------------------------------------------------------------ where the comments pile up (n34)
def cmd_concerns_rank(argv):
    from kit_author_base import jload
    from kit_author_extras import desk as place
    title = _title(argv[0])
    rows = [r for r in jload(place("readers/concerns"), {}).get(title, []) if not r.get("done")]
    if not rows:
        print(f"No open comments on {title}.")
        return 0
    by = {}
    for r in rows:
        by.setdefault(" ".join(r["at"].lower().split()), []).append(r)
    for at, got in sorted(by.items(), key=lambda x: (-len(x[1]), x[0])):
        readers = sorted({r["reader"] for r in got})
        print(f"{len(got):>3}  {at} ({desk.plural(len(readers), 'reader')})")
    top = max(by.items(), key=lambda x: len(x[1]))
    print(f"{desk.plural(len(rows), 'open comment')} on {desk.plural(len(by), 'passage')}. Start with {top[0]}: it drew the most. What each said: kit-author concerns \"{title}\"")
    return 0


# ------------------------------------------------------------------ leaning on one source (n36)
CITE = re.compile(r"\(([^()]{0,160}?\b(?:19|20)\d\d[a-z]?[^()]{0,40})\)|\b([A-Z][A-Za-z'\u2019-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z'\u2019-]+|\s+et al\.?)?)\s+\(((?:19|20)\d\d)[a-z]?[^()]{0,30}\)|\[(\d{1,3}(?:\s*[,\u2013-]\s*\d{1,3})*)\]")
NOT_AUTHOR = set("In On At By For The A An And As See Table Figure Chapter Section Since Until After Before During From Of To With Also But Cf".split())


def cites(text):
    """The works a stretch of text cites, in order: [(author or number, year or "")]."""
    out = []
    for m in CITE.finditer(text):
        if m.group(1):                                  # (Porter, 1985; Barney & Hesterly, 1991, p. 4)
            for part in m.group(1).split(";"):
                y = re.search(r"\b((?:19|20)\d\d)[a-z]?\b", part)
                who = re.match(r"\s*(?:see |e\.g\.,? |cf\.? )?([A-Z][A-Za-z'\u2019-]+)", part)
                if y and who and who.group(1) not in NOT_AUTHOR:
                    out.append((who.group(1), y.group(1)))
        elif m.group(2):                                # Porter (1985)
            who = m.group(2).split()[0]
            if who not in NOT_AUTHOR:
                out.append((who, m.group(3)))
        else:                                           # [3], [3, 5], [3-5]
            for part in re.split(r"\s*,\s*", m.group(4)):
                ends = [int(x) for x in re.findall(r"\d+", part)]
                out += [(f"[{n}]", "") for n in (range(ends[0], ends[-1] + 1) if len(ends) == 2 and ends[0] < ends[1] <= ends[0] + 20 else ends)]
    return out


def cmd_leans(argv, prog="kit-author", word="leans"):
    run_, share = desk.opt(argv, "--run", "3"), desk.opt(argv, "--share", "40")
    if len(argv) != 1:
        raise desk.Fail(f"{prog} {word} DRAFT [--run 3] [--share 40]")
    run_n, most = int(desk.number(run_, "--run", 2, 20, True)), desk.number(share, "--share", 10, 100)
    paras, on = [], True
    for b in _blocks(argv[0]):
        if b.kind == "heading":
            on = not re.match(r"(?i)\W*(?:references|reference list|works cited|bibliography|sources|notes)\W*$", b.text)
        elif on and b.kind == "para":
            paras.append((b.where, cites(b.text)))
    every = [c for _w, cs in paras for c in cs]
    if not every:
        print(f"{pathlib.Path(argv[0]).name}: no citations Kit can read (Author, 2020), Author (2020), or [3].")
        return 0
    works, authors = {}, {}
    for who, year in every:
        works[(who, year)] = works.get((who, year), 0) + 1
        authors[who] = authors.get(who, 0) + 1
    for (who, year), n in sorted(works.items(), key=lambda x: (-x[1], x[0])):
        print(f"{n:>3}  {who}{' ' + year if year else ''}  ({100 * n / len(every):.0f}%)")
    flags = 0
    top, top_n = max(authors.items(), key=lambda x: x[1])
    if len(authors) > 1 and 100 * top_n / len(every) > most:
        flags += 1
        print(f"LEANS: {100 * top_n / len(every):.0f}% of the {len(every)} citations are {top}'s (over {most:g}%).")
    i = 0
    while i < len(paras):
        who = {c[0] for c in paras[i][1]}
        j = i
        if len(who) == 1:
            while j + 1 < len(paras) and {c[0] for c in paras[j + 1][1]} == who:
                j += 1
            if j - i + 1 >= run_n:
                flags += 1
                print(f"{j - i + 1} paragraphs in a row rest on {next(iter(who))} alone: {paras[i][0]} to {paras[j][0]}.")
        i = j + 1
    print(f"{len(every)} citations of {desk.plural(len(works), 'work')} by {desk.plural(len(authors), 'author or number', 'authors or numbers')}; "
          + (f"{desk.plural(flags, 'place')} where it leans on one." if flags else "no stretch rests on one alone."))
    return 1 if flags else 0
