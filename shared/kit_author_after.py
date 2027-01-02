"""kit_author_after: what an edit touches, where readers disagree, who to approach, and the index against the proof
(kit-author ripple, concerns, outreach, index; 1.9.2). Nothing here changes a manuscript or sends anything."""
import csv
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

from kit_author_base import DIR, KIT, SHARED_CODE, Fail, common_words, fmt, jload, opt, setting, slug, today, write
from kit_author_audio import the_manuscript
from kit_author_books import books, find_book
from kit_author_extras import SCRIPTURE, desk, flag, keep, norm
from kit_author_freeze import labelled

QUOTED = re.compile("[\u201c\"]([^\u201c\u201d\"]{12,400})[\u201d\"]")
BACK = re.compile(r"(?i)\b(?:as we (?:saw|have seen|noted|learned)|earlier|as (?:I|we) said|remember (?:that|when|how)|in the (?:last|previous) chapter|mentioned (?:above|before))\b")
AHEAD = re.compile(r"(?i)\b(?:in the next chapter|as we(?:'ll| will) see|later in this book|in a later chapter)\b")


def clip(s, n=90):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "..."


def km():
    sys.path.insert(0, str(SHARED_CODE))
    import kit_manuscript
    return kit_manuscript


def toc_of(paras):
    return list(dict.fromkeys(c for c, _n, _t in paras))


def numbered(toc):
    """{number: chapter title}: the number in the title, else its place among the chapters."""
    out, k, m = {}, 0, km()
    for c in toc:
        got = re.match(r"(?i)chapter\s+(\S+)", c)
        n = m.number_of(got.group(1).strip(".:,")) if got else None
        if n is None and re.match(r"\d+[.:)]?\s", c):
            n = int(re.match(r"\d+", c).group(0))
        if n is None and c.lower() in ("the opening", "introduction", "preface", "foreword", "conclusion", "epilogue", "prologue", "acknowledgments", "notes", "index", "bibliography"):
            continue
        k += 1
        out.setdefault(n if n is not None else k, c)
    return out


def chapter_refs(paras):
    """[(chapter it's in, paragraph, the number it names, the words)] for "see chapter 7", "chapters 3 and 4"."""
    out, m = [], km()
    for ch, n, text in paras:
        if text == ch:
            continue
        for g in re.finditer(r"(?i)\bchapters?\s+([A-Za-z0-9-]+)((?:\s*(?:,|and|to|through|-|\u2013)\s*(?:chapter\s+)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve))*)", text):
            for w in [g.group(1)] + re.findall(r"[A-Za-z0-9]+", g.group(2)):
                v = m.number_of(w)
                if v and w.lower() not in ("and", "to", "through", "chapter"):
                    out.append((ch, n, v, text[max(0, g.start() - 40):g.end() + 30]))
    return out


def names_in(text, common):
    return set(x for x in re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]{2,}\b", text) if x not in common)


def index_terms(path):
    """[(term, [(first, last)], the line)] from an index: "Judges, 4, 12-15, 88". An entry under another carries its heading."""
    p = pathlib.Path(os.path.expanduser(str(path)))
    if not p.is_file():
        raise Fail(f"no file {path}")
    if p.suffix.lower() == ".docx":
        sys.path.insert(0, str(SHARED_CODE))
        import kit_doctext
        lines = [b.text for b in kit_doctext.blocks(p) if b.text.strip()]
    else:
        lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    return parse_index(lines)


PAGES = re.compile(r"(?:,|\s{2,}|\.{2,}|\t)\s*((?:\d{1,4}(?:\s*[-\u2013]\s*\d{1,4})?(?:n\d*)?\s*[,;]?\s*)+)$")


def parse_index(lines):
    out, head = [], ""
    for line in lines:
        raw = line.rstrip()
        m = PAGES.search(raw)
        if not raw.strip() or not re.search(r"[A-Za-z]", raw):
            continue
        term = raw[:m.start()] if m else raw
        inner = bool(re.match(r"\s{2,}|\t|[-\u2013\u2014]\s", raw))
        term = term.strip(" ,.\t-\u2013\u2014")
        if not inner:
            head = term
        if not m:
            continue
        pages = []
        for a, b in re.findall(r"(\d{1,4})(?:\s*[-\u2013]\s*(\d{1,4}))?", m.group(1)):
            last = int(b) if b else int(a)
            if b and len(b) < len(a):                    # 112-15 is 112 to 115
                last = int(a[:len(a) - len(b)] + b)
            pages.append((int(a), last))
        out.append((f"{head}: {term}" if inner and head and head != term else term, pages, raw.strip()))
    return out


# ------------------------------------------------------------------ what an edit touches (1)
def MS(b, milestone):
    got = the_manuscript(b, None, milestone)
    return got[0] if isinstance(got, tuple) else got


def cmd_ripple(argv):
    argv = list(argv)
    was, file, milestone, idx = opt(argv, "--was"), opt(argv, "--file"), opt(argv, "--milestone"), opt(argv, "--index")
    move, save = None, flag(argv, "--write")
    if "--move" in argv:
        i = argv.index("--move")
        if len(argv) < i + 3 or not all(x.isdigit() for x in argv[i + 1:i + 3]):
            raise Fail('--move FROM TO, by chapter number (--move 7 3 puts chapter 7 where 3 is)')
        move = int(argv[i + 1]), int(argv[i + 2])
        del argv[i:i + 3]
    if len(argv) != 1 or not (was or move):
        raise Fail('ripple "TITLE" --was OLD-MANUSCRIPT [--file NEW] [--index INDEX-FILE] | ripple "TITLE" --move 7 3 [--file MANUSCRIPT]')
    b = find_book(books(), argv[0])
    paras = labelled(file) if file else MS(b, milestone)
    lines = [f"# What {'moving chapter %d to %d would change' % move if move else 'the edits touch'}: {b['title']}", ""]
    if move:
        lines += moved(paras, *move)
    else:
        lines += edited(b, labelled(was), paras, idx)
    lines += ["", "Kit changed nothing. These are places to look, found by the words; a clean line isn't a promise."]
    print("\n".join(lines))
    if save:
        p = DIR / "reports" / f"{slug(b['title'], 40)}-ripple.md"
        write(p, "\n".join(lines) + "\n", private=True)
        print(f"Written: {p.relative_to(KIT)}")
    return 0


def edited(b, old, new, idx):
    d, common = km().editions(old, new), common_words()
    touched = [(ch, n, a, z) for ch, n, a, z in d["corrected"] + d["rewritten"]] + [(ch, n, "", t) for ch, n, t in d["added"]] + [(ch, n, t, "") for ch, n, t in d["removed"]]
    if not touched and not d["moved"]:
        return ["No paragraph differs between the two."]
    out = [f"{len(d['corrected'])} paragraphs corrected, {len(d['rewritten'])} rewritten, {len(d['added'])} new, {len(d['removed'])} taken out, {len(d['moved'])} moved, in: "
           + "; ".join(dict.fromkeys(t[0] for t in touched)), ""]

    def section(title, rows, none):
        out.append(f"## {title}")
        out.extend([f"- {r}" for r in dict.fromkeys(rows)] or [none])
        out.append("")
    # the index: terms that were in a changed paragraph and are gone from it, or are new in one
    rows = []
    if idx:
        for term, _pages, _raw in index_terms(idx):
            key = norm(term.split(": ")[-1])
            if len(key) < 3:
                continue
            for ch, n, a, z in touched:
                ha, hz = f" {key} " in f" {norm(a)} ", f" {key} " in f" {norm(z)} "
                if ha != hz:
                    rows.append(f"{term}: {'no longer in' if ha else 'now also in'} {ch}, paragraph {n}")
        section("Index entries", rows, "None of its terms came or went.")
    else:
        fresh = sorted(set().union(*[names_in(z, common) for _c, _n, _a, z in touched] or [set()]) - set().union(*[names_in(t, common) for _c, _n, t in old] or [set()]))
        section("Index entries", [f"New name in the book: {x}" for x in fresh[:20]], "No name the book didn't have. (--index FILE checks each entry.)")
    toc = numbered(toc_of(new))
    refs = [f"{ch}, paragraph {n} names chapter {v}, which this book doesn't have: \"...{clip(t)}\"" for ch, n, v, t in chapter_refs(new) if v not in toc]
    hot = {c for c, _n, _a, _z in touched}
    refs += [f"{ch}, paragraph {n} points to chapter {v}, which changed: \"...{clip(t)}\"" for ch, n, v, t in chapter_refs(new) if toc.get(v) in hot and toc.get(v) != ch]
    gone = {c for c in toc_of(old) if c not in toc_of(new)}
    refs += [f"The chapter title \"{c}\" is gone or renamed; look for it in the contents, the back cover, and the study guide" for c in sorted(gone)]
    section("Cross-references", refs, "None points to what changed.")
    quotes = []
    for ch, n, a, z in touched:
        qa, qz = set(QUOTED.findall(a)) | set(SCRIPTURE.findall(a)), set(QUOTED.findall(z)) | set(SCRIPTURE.findall(z))
        quotes += [f"{ch}, paragraph {n}: check \"{clip(q)}\" against its source" for q in sorted(qz - qa)]
        quotes += [f"{ch}, paragraph {n}: \"{clip(q, 60)}\" isn't there now; its note or its permission may not be needed" for q in sorted(qa - qz) if len(q) > 24 and not any(norm(q) in norm(t) for _c, _n, t in new)]
    section("Quotations and scripture", quotes, "No quotation or reference changed.")
    asks, g = [], DIR / "guides" / f"{slug(b['title'])}-discussion.md"
    if g.is_file():
        where = ""
        for ln in g.read_text(encoding="utf-8").splitlines():
            if ln.startswith("#"):
                where = ln.strip("# ")
            elif re.match(r"\s*(?:\d+\.|-)\s", ln) and any(norm(c) and norm(c) in norm(where) for c in hot):
                asks.append(f"{where}: {clip(ln.strip())}")
    section("Reader questions on a changed chapter", asks[:30], "None in the discussion guide." if g.is_file() else f'No discussion guide yet (kit-author discuss "{b["title"]}").')
    return out[:-1]


def moved(paras, a, z):
    toc = toc_of(paras)
    num = numbered(toc)
    if a not in num or z not in num or a == z:
        raise Fail("the chapters are " + ", ".join(f"{k}: {clip(v, 30)}" for k, v in sorted(num.items())))
    order = [num[k] for k in sorted(num)]
    title = order.pop(order.index(num[a]))
    order.insert(sorted(num).index(z), title)
    renum = {old: sorted(num)[order.index(num[old])] for old in num}
    change = {o: n for o, n in renum.items() if o != n}
    out = [f"\"{title}\" would be chapter {z}.", "", "## Chapters that change number"] + [f"- {o} becomes {n}: {num[o]}" for o, n in sorted(change.items())] + ["", "## References to fix"]
    refs = [f"- {ch}, paragraph {n}: chapter {v} would be chapter {change[v]}: \"...{clip(t)}\"" for ch, n, v, t in chapter_refs(paras) if v in change]
    out += refs or ["None names a chapter whose number changes."]
    common, seen, first_now, first_then = common_words(), {}, {}, {}
    for ch, _n, t in paras:
        seen.setdefault(ch, set()).update(names_in(t, common))
    count = {}
    for s in seen.values():
        for x in s:
            count[x] = count.get(x, 0) + 1
    for lst, into in (([num[k] for k in sorted(num)], first_now), (order, first_then)):
        for c in lst:
            for x in seen.get(c, ()):
                into.setdefault(x, c)
    out += ["", "## People and places met somewhere else first"]
    rows = [f"- {x}: first in \"{first_now[x]}\" now, in \"{first_then[x]}\" after the move" for x in sorted(first_now) if first_now[x] != first_then.get(x) and count.get(x, 0) > 1]
    out += rows[:40] or ["Nobody."]
    lo, hi = min(a, z), max(a, z)
    hot = {num[k] for k in num if lo <= k <= hi}
    out += ["", "## Words that look back or ahead, in the chapters that shift"]
    rows = [f"- {ch}, paragraph {n}: \"{clip(t[max(0, m.start() - 30):m.end() + 40])}\"" for ch, n, t in paras if ch in hot for m in [BACK.search(t) or AHEAD.search(t)] if m]
    out += rows[:40] or ["None."]
    return out


# ------------------------------------------------------------------ where readers disagree (3)
WAYS = {"less of it": r"\b(?:cut|shorten|shorter|too long|trim|drags?|dragged|slow|repeats?|repetitive|remove|less|skip)\b",
        "more of it": r"\b(?:more|expand|longer|too short|develop|deeper|wanted to know|say more|add)\b",
        "loved it": r"\b(?:love[ds]?|favou?rite|beautiful|powerful|moving|moved me|best|perfect|keep)\b",
        "didn't work": r"\b(?:confus\w+|unclear|lost me|didn't follow|don't understand|hard to follow|didn't work|weak|hate[ds]?|boring|awkward|wrong|offen\w+)\b"}
AGAINST = [("less of it", "more of it"), ("loved it", "didn't work"), ("loved it", "less of it")]
TASTE = re.compile(r"(?i)\b(?:I(?:'d| would) (?:prefer|rather|have)|personally|my taste|just me|I like|I don't care for|not my)\b")


def ways(text):
    t = text.lower()
    # "don't cut it, I loved it" is still loved (1.10), and "don't cut anything, but the middle is confusing" is still trouble (1.10.2)
    left = re.sub(r"\b(?:not|don't|didn't|doesn't|never|no|isn't|wasn't)\s+(?:\w+\s+){0,1}(?:cut|confus|change|trim|shorten|remove|skip|drag|slow|repeat|boring|weak|wrong)\w*", " ", t.replace("\u2019", "'"))
    return {k for k, r in WAYS.items() if re.search(r, left if k in ("less of it", "didn't work") else t)}


def cmd_concerns(argv):
    argv = list(argv)
    if not argv:
        raise Fail('concerns "TITLE" | concerns "TITLE" add "WHAT THEY SAID" --reader NAME --at "chapter 3" | concerns "TITLE" from FILE.csv')
    b = find_book(books(), argv.pop(0))
    d = jload(desk("readers/concerns"), {})
    rows = d.setdefault(b["title"], [])
    sub = argv.pop(0) if argv else "show"

    def put(reader, at, said):
        r = {"id": max([x["id"] for x in rows] or [0]) + 1, "reader": " ".join(reader.split())[:60], "at": " ".join(at.split())[:80], "said": " ".join(said.split())[:1500], "on": today().isoformat(), "done": ""}
        if any((x["reader"].lower(), x["at"].lower(), x["said"]) == (r["reader"].lower(), r["at"].lower(), r["said"]) for x in rows):
            return False
        rows.append(r)
        return True
    if sub == "add":
        reader, at = opt(argv, "--reader"), opt(argv, "--at", "the whole book")
        if not reader or not argv:
            raise Fail('concerns "TITLE" add "WHAT THEY SAID" --reader NAME [--at "chapter 3, the well scene"]')
        put(reader, at, " ".join(argv))
        keep("readers/concerns", d)
        print(f"Kept: {reader} on {at}.")
        return 0
    if sub == "from":
        if len(argv) != 1:
            raise Fail('concerns "TITLE" from FILE.csv (columns: reader, passage, comment)')
        p = pathlib.Path(os.path.expanduser(argv[0]))
        if not p.is_file():
            raise Fail(f"no file {argv[0]}")
        n = seen = 0
        with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                low = {(k or "").strip().lower(): (v or "") for k, v in r.items() if isinstance(v, str)}
                pick = lambda *ks: next((low[k] for x in ks for k in low if x in k and low[k].strip()), "")  # noqa: E731
                who, at, said = pick("reader", "name", "who"), pick("passage", "chapter", "where", "page"), pick("comment", "feedback", "note", "said", "thought")
                seen += 1
                n += bool(who and said and put(who, at or "the whole book", said))
        if not n and not seen:
            raise Fail(f"{p.name} has no rows")
        keep("readers/concerns", d)
        print(f"{n} comments added of {seen} rows." + ("" if n == seen else " The rest had no reader or comment, or were here already."))
        return 0
    if sub == "done":
        want = [r for r in rows if str(r["id"]) in argv]
        if not want:
            raise Fail('concerns "TITLE" done N [N ...]')
        for r in want:
            r["done"] = today().isoformat()
        keep("readers/concerns", d)
        print(f"{len(want)} settled.")
        return 0
    if sub != "show":
        raise Fail(f"concerns: add, from, or done, not {sub!r}")
    live = [r for r in rows if not r["done"]]
    if not live:
        print(f"No open comments on {b['title']}." if rows else f'No comments on {b["title"]} yet: kit-author concerns "{b["title"]}" add "..." --reader NAME --at "chapter 3"')
        return 0
    by = {}
    for r in live:
        k = norm(r["at"])
        m = re.match(r"(?:chapter|chap|ch)\s*(\w+)(.*)", k)
        v = km().number_of(m.group(1)) if m else None
        by.setdefault(f"chapter {v}{m.group(2)}" if v else k, []).append(r)
    several, split, single = [], [], []
    for at, rs in by.items():
        got = {}
        for r in rs:
            for w in ways(r["said"]):
                got.setdefault(w, {})[r["reader"].lower()] = r
        against = [(x, y) for x, y in AGAINST if x in got and y in got and set(got[x]) != set(got[y])]
        same = [w for w in ("didn't work", "less of it", "more of it") if len(got.get(w, {})) > 1]
        (split if against else several if same else single).append((at, rs, against, same))
    lines = []
    if several:
        lines.append("Several readers, the same trouble (look at these first):")
        for at, rs, _x, same in sorted(several, key=lambda t: -len(t[1])):
            lines.append(f"  {at}: {'; '.join(same)}")
            lines += [f"    {r['id']}. {r['reader']}: {clip(r['said'], 140)}" for r in rs]
    if split:
        lines.append("Readers who want opposite things (yours to decide; changing it pleases one and loses another):")
        for at, rs, against, _s in split:
            lines.append(f"  {at}: {'; '.join(' against '.join(p) for p in against)}")
            lines += [f"    {r['id']}. {r['reader']}: {clip(r['said'], 140)}" for r in rs]
    if single:
        lines.append("One reader each:")
        for at, rs, _x, _s in single:
            lines += [f"  {at}: {r['id']}. {r['reader']}: {clip(r['said'], 140)}" + (" (their taste, by their words)" if TASTE.search(r["said"]) else "") for r in rs]
    print(f"{b['title']}: {len(live)} open comments from {len({r['reader'].lower() for r in live})} readers.")
    print("\n".join(lines))
    print("Sorted by the words they used; read them before you edit.")
    return 0


# ------------------------------------------------------------------ who to approach (2)
KINDS = {"church": "Church", "bookstore": "Christian bookstore", "library": "Library"}


def cmd_outreach(argv):
    argv = list(argv)
    d = jload(desk("readers/outreach"), {"places": [], "asks": []})
    d.setdefault("places", [])
    d.setdefault("asks", [])
    sub = argv.pop(0) if argv else "list"
    state = {"asked": "asked", "yes": "yes", "no": "no", "later": "later"}

    def place(key):
        hit = [p for p in d["places"] if str(p["id"]) == key] or [p for p in d["places"] if key.lower() in p["name"].lower()]
        if len(hit) != 1:
            raise Fail(f"{'no place' if not hit else 'more than one place'} {key!r} (kit-author outreach)")
        return hit[0]
    if sub == "add":
        kind, town, who, note = (opt(argv, "--kind") or "").lower(), opt(argv, "--town", ""), opt(argv, "--who", ""), opt(argv, "--note", "")
        name = " ".join(argv).strip()
        if kind not in KINDS or not name:
            raise Fail('outreach add "NAME" --kind church|bookstore|library [--town TOWN] [--who "MS LEE, ADULT BOOKS"] [--note TEXT]')
        if any(p["name"].lower() == name.lower() and p["town"].lower() == town.lower() for p in d["places"]):
            raise Fail(f"{name} is on the list")
        d["places"].append({"id": max([p["id"] for p in d["places"]] or [0]) + 1, "name": name[:100], "kind": kind, "town": town[:60], "who": who[:100], "note": note[:300]})
        keep("readers/outreach", d)
        print(f"{d['places'][-1]['id']}. {name} ({KINDS[kind].lower()}).")
        return 0
    if sub == "drop":
        p = place(" ".join(argv))
        d["places"].remove(p)
        d["asks"] = [a for a in d["asks"] if a["place"] != p["id"]]
        keep("readers/outreach", d)
        print(f"Dropped {p['name']}.")
        return 0
    if sub == "heard":
        what = argv.pop().lower() if argv else ""
        title = opt(argv, "--book")
        if what not in state or not argv or not title:
            raise Fail('outreach heard PLACE --book "TITLE" yes|no|later|asked')
        b, p = find_book(books(), title), place(" ".join(argv))
        a = next((a for a in d["asks"] if a["place"] == p["id"] and a["book"] == b["title"]), None)
        if a is None:
            a = {"place": p["id"], "book": b["title"], "on": today().isoformat(), "state": what}
            d["asks"].append(a)
        a["state"], a["heard"] = what, today().isoformat()
        keep("readers/outreach", d)
        print(f"{p['name']}, {b['title']}: {what}.")
        return 0
    if sub == "pitch":
        kind, n = opt(argv, "--kind"), int(opt(argv, "--count", "5"))
        offer = opt(argv, "--offer", "")
        if not argv:
            raise Fail('outreach pitch "TITLE" [PLACE] [--kind library] [--count 5] [--offer "A TALK AND SIGNING"]')
        b = find_book(books(), argv.pop(0))
        asked = {a["place"] for a in d["asks"] if a["book"] == b["title"]}
        todo = [place(" ".join(argv))] if argv else [p for p in d["places"] if p["id"] not in asked and (not kind or p["kind"] == kind)][:max(1, n)]
        if not todo:
            raise Fail("nobody left to approach for this book: kit-author outreach add ...")
        listing, press = jload(desk("listings"), {}).get(b["title"], {}), jload(desk("press"), {})
        about = " ".join(re.sub(r"<[^>]+>", " ", listing.get("description", "")).split())
        about = " ".join(re.split(r"(?<=[.!?])\s+", about)[:2]) if about else "[TWO SENTENCES ON WHAT IT'S ABOUT]"
        me, bio = setting("OWNER_NAME") or "[YOUR NAME]", press.get("bio", {}).get("short", "")
        links = press.get("books", {}).get(b["title"], {}).get("order", {})
        sys.path.insert(0, str(SHARED_CODE))
        import kit_drafts
        for p in todo:
            hello = "Hello " + (p["who"].split(",")[0] if p["who"] else "there") + ","
            ask = {"church": f"Would {p['name']} have a use for it, for a small group, a book table, or a program?",
                   "bookstore": f"Would {p['name']} consider carrying it? I can bring a copy to look through, and I'm glad to talk about terms and returns.",
                   "library": f"Would {p['name']} consider it for the collection? I'm glad to donate a review copy."}[p["kind"]]
            body = [f"To: {p['name']}" + (f", {p['town']}" if p["town"] else ""), f"Subject: {b['title']}, for {p['name']}", "", hello, "",
                    f"I'm the author of {b['title']}" + (f", part of the {b['series']} series" if b.get("series") else "") + ".", "", about, "", ask]
            if offer:
                body += ["", f"I could also offer {offer}."]
            body += ["", "Thank you for reading this far. A short no is just as welcome as a yes.", "", me] + ([bio] if bio else []) + [f"{k}: {v}" for k, v in links.items()]
            dest = KIT / "briefs" / "drafts" / f"outreach-{slug(b['title'], 30)}-{p['id']}.md"
            dest.parent.mkdir(parents=True, exist_ok=True)
            got = kit_drafts.save(KIT, dest, "\n".join(body) + "\n")
            print(f"Drafted for {p['name']}: {got.relative_to(KIT)}")
        print("Kit sends nothing. After you've sent one: kit-author outreach heard PLACE --book TITLE asked")
        return 0
    if sub != "list" or argv:
        raise Fail("outreach: add, pitch, heard, or drop")
    if not d["places"]:
        print('Nobody on the list yet: kit-author outreach add "NAME" --kind church|bookstore|library --town TOWN')
        return 0
    for p in d["places"]:
        got = "; ".join(f"{a['book']}: {a['state']} {fmt(a.get('heard') or a['on'])}" for a in d["asks"] if a["place"] == p["id"])
        print(f"{p['id']}. {p['name']} ({KINDS[p['kind']].lower()}{', ' + p['town'] if p['town'] else ''}): {got or 'not approached yet'}" + (f". {p['note']}" if p["note"] else ""))
    return 0


# ------------------------------------------------------------------ the index against the proof (4)
def proof_pages(path):
    p = pathlib.Path(os.path.expanduser(path))
    if not p.is_file():
        raise Fail(f"no file {path}")
    if p.suffix.lower() != ".pdf":
        text = p.read_text(encoding="utf-8", errors="replace")
        if "\f" not in text:
            raise Fail(f"{p.name}: the proof is a PDF (or a text file with a page break, \\f, between pages)")
    else:
        tool = shutil.which("pdftotext") or next((x for x in ("/opt/homebrew/bin/pdftotext", "/usr/local/bin/pdftotext") if os.path.exists(x)), None)
        if not tool:
            raise Fail("reading a PDF's pages needs pdftotext (Poppler)")
        r = subprocess.run([tool, "-layout", "-enc", "UTF-8", str(p), "-"], capture_output=True, timeout=300)
        if r.returncode:
            raise Fail(f"pdftotext couldn't read {p.name}")
        text = r.stdout.decode("utf-8", "replace")
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    if not any(re.search(r"[A-Za-z]{3}", x) for x in pages):
        raise Fail(f"{p.name} has no words Kit can read (a scan?)")
    return pages


def printed_offset(pages):
    """How far a sheet's place in the file is past its printed number, from the numbers at the top or the bottom of the pages."""
    votes = {}
    for i, t in enumerate(pages, 1):
        lines = [x.strip() for x in t.splitlines() if x.strip()]
        for x in set(lines[:2] + lines[-2:]):
            m = re.fullmatch(r"(\d{1,4})|(\d{1,4})\s{3,}.*|.*\s{3,}(\d{1,4})", x)
            if m:
                n = int(next(g for g in m.groups() if g))
                votes[i - n] = votes.get(i - n, 0) + 1
    best = max(votes.items(), key=lambda v: v[1], default=(0, 0))
    return best[0] if best[1] >= 3 or best[1] >= len(pages) * .5 and best[1] else None


def cmd_index(argv):
    argv = list(argv)
    proof, idx, first = opt(argv, "--proof"), opt(argv, "--index"), opt(argv, "--page-one")
    as_json = flag(argv, "--json")
    if len(argv) != 1 or not proof:
        raise Fail('index "TITLE" --proof PROOF.pdf [--index INDEX-FILE] [--page-one N] (N: the sheet of the PDF whose printed number is 1)')
    b = find_book(books(), argv[0])
    pages = proof_pages(proof)
    if first is not None and not re.fullmatch(r"0*[1-9]\d*", first):
        raise Fail(f"--page-one is a sheet of the PDF, counted from 1, not {first!r}")
    off = int(first) - 1 if first else printed_offset(pages)
    if off is None:
        raise Fail("Kit can't tell the printed page numbers in that proof: --page-one N, the sheet of the PDF whose printed number is 1")
    last, start = len(pages) - off, None
    for i in range(len(pages) - 1, max(-1, len(pages) // 2 - 1), -1):
        if any(re.fullmatch(r"(?:general |subject |scripture )?index(?: of .*)?", x.strip().lower()) for x in pages[i].splitlines()[:6]):
            start = i + 1                                  # the sheet the index begins on; the earliest heading in a run of them
    if idx:
        entries = index_terms(idx)
    else:
        if not start:
            raise Fail("no page headed Index in that proof: --index FILE")
        lines = []
        for t in pages[start - 1:]:
            for ln in t.splitlines():
                lines += [x for x in re.split(r"(?<=\d)\s{3,}(?=[A-Za-z])", ln)]         # two columns
        entries = parse_index([x for x in lines if not re.fullmatch(r"\s*(?:\d+|index)\s*", x.lower())])
    if not entries:
        raise Fail("no index entries with page numbers found")
    text = [norm(t) for t in pages]
    idx_first = start - off if start else None
    bad = []
    for term, rows, raw in entries:
        leaf = [w for w in norm(re.sub(r"\(.*?\)", " ", term.split(": ")[-1])).split() if len(w) > 2] or norm(term).split()
        stem = [w[:-1] if w.endswith("s") and len(w) > 4 else w for w in leaf]
        real = []
        for i, t in enumerate(text, 1):
            if start and i >= start:
                break
            if all(f" {w}" in f" {t}" for w in stem):
                real.append(i - off)
        if not rows:
            bad.append((term, "no page numbers", raw))
        if real == [] and leaf:
            bad.append((term, "none of the book's pages has these words (a theme, or gone since)", raw))
        for a, z in rows:
            said = f"{a}-{z}" if z != a else str(a)
            if a < 1 or z > last:
                bad.append((term, f"{said} is outside the book, whose last page is {last}", raw))
            elif z < a:
                bad.append((term, f"{said} runs backward", raw))
            elif idx_first and a >= idx_first:
                bad.append((term, f"{said} points to the index itself", raw))
            elif real and not any(a <= p <= z for p in real):
                near = sorted(real, key=lambda p: abs(p - a))[:3]
                bad.append((term, f"{said} doesn't have it; {', '.join(map(str, sorted(near)))} do", raw))
        spans = [set(range(a, z + 1)) for a, z in rows if 0 <= z - a < 2000]
        if len(spans) > 1 and sum(map(len, spans)) > len(set().union(*spans)):
            bad.append((term, "a page is listed twice", raw))
    if as_json:
        print(json.dumps({"entries": len(entries), "last_page": last, "problems": [{"term": t, "why": w, "entry": r} for t, w, r in bad]}, indent=1, ensure_ascii=False))
        return 1 if bad else 0
    print(f"{b['title']}: {len(entries)} index entries against {last} numbered pages" + (f" (sheet {off + 1} is page 1)" if off else "") + ".")
    for t, w, _r in bad:
        print(f"  {t}: {w}")
    print(f"{len({t for t, _w, _r in bad})} entries to look at." if bad else "Every entry's pages have its words.")
    return 1 if bad else 0
