"""kit_author_terms: a book's words, chapter by chapter (kit-author index "TITLE" worth, glossary, spoilers; 1.10.1). Each reads the manuscript through
kit_chapters and changes nothing in it. By the words: no model reads anything.

  cmd_worth(argv)          the index terms that point only to a passing mention, and the real references by chapter
  cmd_glossary(argv)       the special words, names, and recurring phrases a translator has to settle first, each with its sentences
  cmd_spoilers(argv)       where a fact is first told, and the summary, guide, or promotion that gives it away before that
"""
import pathlib
import re

import kit_chapters as kc
from kit_author_after import PAGES, clip, numbered
from kit_author_audio import the_manuscript
from kit_author_base import DIR, Fail, common_words, many, opt, slug, today, write
from kit_author_books import books, find_book
from kit_author_extras import STOP, bag, flag, sentences


def chaptered(b, file, milestone=None):
    """([Para], what it's called): the file, or a freeze of the book when none is named."""
    if file and not milestone:
        return kc.read(file), pathlib.Path(file).name
    rows, name = the_manuscript(b, None, milestone)
    return kc.grouped(rows), name


# ------------------------------------------------------------------ index entries worth their place
def entries(path):
    """[(the entry as written, [the words to look for], the heading it's under or "")] from an index, or from a plain list of terms."""
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise Fail(f"no file {path}")
    if p.suffix.lower() == ".docx":
        lines = [q.text for q in kc.read(p)]
    else:
        lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    out, head = [], ""
    for raw in lines:
        if not re.search(r"[^\W\d_]{2}", raw) or re.match(r"(?i)\s*#*\s*(?:subject |general )?index\s*$", raw) or re.search(r"(?i)[,.;]?\s*\bsee (?:also )?[^\W\d_]", raw) and not PAGES.search(raw):
            continue
        m = PAGES.search(raw.rstrip())
        inner = bool(re.match(r"\s{2,}|\t|[-\u2013\u2014]\s", raw))
        term = re.sub(r"(?i)[.;,]?\s*\bsee also\b.*$", "", raw.rstrip()[:m.start()] if m else raw).strip(" ,.;:*-\u2013\u2014\t")
        if not term:
            continue
        head = head if inner else term
        out.append((term, re.sub(r"\s*\([^)]*\)", "", term), head if inner and head != term else ""))
    names = [t.split(",")[0].strip().lower() for _r, t, _h in out if "," in t]
    done = []
    for raw, t, h in out:
        last, _c, first = (x.strip() for x in t.partition(","))
        ways = [t] if not first else [f"{first} {last}"] + ([last] if names.count(last.lower()) == 1 else [])      # two Marlowes: the surname alone is neither
        done.append((raw, ways, h))
    return done


def defines(rx, text):
    """Whether the paragraph says what the term is, not only that it's there."""
    for m in rx.finditer(text):
        if re.match(r"[*\"\u201d]?\s+(?:is|are|was|were|means?|refers? to)\s+(?:an?|the|any|what|when|how)\b|[*\"\u201d]?,\s+(?:or|meaning|that is|which means)\b", text[m.end():]) \
                or re.search(r"(?i)\b(?:called|known as|the (?:term|word)|we call (?:it|this))\s+(?:an?\s+|the\s+)?[*\"\u201c]?$", text[:m.start()]):
            return True
    return False


def weigh_term(ways, head, paras):
    """([real places], [passing ones]) of a term: real where a paragraph names it twice, defines it, is under a heading that has it, or is beside another that names it."""
    rxs = [x for x in map(kc.pattern, ways) if x]
    above = kc.pattern(head) if head else None
    hits = {}
    for i, p in enumerate(paras):
        n = max([len(rx.findall(p.text)) for rx in rxs] or [0])
        if n and (not above or above.search(f"{p.chapter} {p.section} {p.text}")):
            hits[i] = n
    real, passing = [], []
    for i, n in hits.items():
        p = paras[i]
        near = any(j in hits and paras[j].chapter == p.chapter for j in (i - 1, i + 1))
        named = any(rx.search(f"{p.chapter} | {p.section}") for rx in rxs)
        (real if n > 1 or near or named or any(defines(rx, p.text) for rx in rxs) else passing).append(p)
    return real, passing


def by_chapter(some):
    out = {}
    for p in some:
        out.setdefault(p.chapter, []).append(p.n)
    return "; ".join(f"{c} (par. {', '.join(map(str, sorted(set(ns))))})" for c, ns in out.items())


def cmd_worth(argv):
    argv = list(argv)
    idx, file, milestone = opt(argv, "--index"), opt(argv, "--file"), opt(argv, "--milestone")
    if len(argv) != 2 or argv[1] != "worth" or not idx:
        raise Fail('index "TITLE" worth --index INDEX-FILE [--file MANUSCRIPT | --milestone M]')
    b = find_book(books(), argv[0])
    paras, name = chaptered(b, file, milestone)
    terms = entries(idx)
    if not terms:
        print(f"No index terms in {pathlib.Path(idx).name}: one to a line, with page numbers or without.")
        return 0
    thin, gone, good = [], [], []
    for raw, ways, head in terms:
        real, passing = weigh_term(ways, head, paras)
        said = f"{head}: {raw}" if head else raw
        if real:
            good.append(f"  {said}: {by_chapter(real)}" + (f"; only in passing: {by_chapter(passing)}" if passing else ""))
        elif passing:
            thin.append(f"  {said}: {by_chapter(passing)}\n      \"{clip(next((s for s in sentences(passing[0].text) if any(kc.pattern(w).search(s) for w in ways if kc.pattern(w))), passing[0].text), 130)}\"")
        else:
            gone.append(f"  {said}")
    for title, rows in (("Only a passing mention, so maybe not worth an entry:", thin), ("The book talks about these:", good),
                        ("Not in the book in these words (a theme, another spelling, or gone since):", gone)):
        if rows:
            print("\n".join([title] + rows))
    print(f"{b['title']} ({name}): {len(terms)} terms; {len(thin)} only in passing, {len(gone)} not found. \"In passing\" is once in a paragraph that doesn't define it, "
          "with none beside it that names it. A single line can still matter: you decide.")
    return 1 if thin or gone else 0


# ------------------------------------------------------------------ a glossary before translation
NAME = re.compile(r"[^\W\d_a-z][^\W\d_]*[a-z][^\W\d_]*(?:['\u2019-][^\W\d_]+)*(?:\s+(?:(?:of|de|ben|bar|van|von)\s+)?[^\W\d_a-z][^\W\d_]*[a-z][^\W\d_]*)*")


def named(paras):
    """{name: how often}: words with a capital in the middle of a sentence, and not more often without one."""
    found, low, usual = {}, {}, common_words()
    for p in paras:
        for s in sentences(p.text):
            for w in re.findall(r"(?<![^\W_])[a-z]+(?![^\W_])", s):
                low[w] = low.get(w, 0) + 1
            first = re.match(r"\W*", s).end()
            for m in NAME.finditer(s):
                ws = m.group(0).split()
                while ws and (m.start() == first and ws[0] in usual or ws[0] in usual and len(ws) > 1):
                    ws = ws[1:]
                if ws and not (m.start() == first and len(ws) == 1) and not (m.start() > 0 and s[m.start() - 1] in "\"\u201c\u2018" and len(ws) == 1) and " ".join(ws) not in usual:
                    found[" ".join(ws)] = 0
    for k in list(found):
        rx = re.compile(r"(?<![^\W_])" + re.escape(k) + r"(?![^\W_])")
        found[k] = sum(len(rx.findall(p.text)) for p in paras)
        if " " not in k and low.get(k.lower(), 0) >= found[k]:
            del found[k]
    return found


def phrases(paras, least=3):
    """{phrase: how often}: three to seven words, the same each time, with two that carry meaning, and not part of a longer one said as often."""
    count, shown = {}, {}
    for i, p in enumerate(paras):
        for s in sentences(p.text):
            ws = re.findall(r"[^\W_]+(?:['\u2019][^\W_]+)?", s)
            low = [w.lower().replace("\u2019", "'") for w in ws]
            for n in range(3, 8):
                for a in range(len(ws) - n + 1):
                    g = tuple(low[a:a + n])
                    if g[-1] not in STOP and len({w for w in g if w not in STOP and len(w) > 2}) >= 2:
                        count.setdefault(g, []).append(i)
                        shown.setdefault(g, " ".join(ws[a:a + n]))
    keep = {g: at for g, at in count.items() if len(at) >= least and len(set(at)) > 1}
    inside = lambda g, h: any(h[k:k + len(g)] == g for k in range(len(h) - len(g) + 1))  # noqa: E731
    return {shown[g]: len(at) for g, at in keep.items() if not any(len(h) > len(g) and len(hat) >= len(at) and inside(g, h) for h, hat in keep.items())}


def special(paras):
    """{word: why it's here}: set in italics, defined in the text, or spelled with letters English doesn't use."""
    out, whole = {}, " ".join(p.text for p in paras)
    for p in paras:
        for m in p.marked:
            m = m.strip(" .,;:!?\"\u201c\u201d")
            rx = kc.pattern(m)
            if rx and len(m) > 2 and not all(w in STOP for w in m.lower().split()) and (" " in m or len(rx.findall(whole)) <= 3 * sum(m.lower() == x.strip(" .,;:!?").lower() for q in paras for x in q.marked)):
                out.setdefault(m, "in italics")
        for m in re.finditer(r"(?i)\b(?:called|known as|the (?:term|word))\s+(?:an?\s+|the\s+)?[\"\u201c]?([^\W\d_][\w'\u2019-]{2,}(?:\s[^\W\d_][\w'\u2019-]+)?)[\"\u201d]?(?=[,.;:)]|\s+(?:is|means|because)\b)", p.text):
            if m.group(1).lower() not in STOP:
                out.setdefault(m.group(1), "named in the text")
        for w in re.findall(r"[^\W\d_]+", p.text):
            if any(ord(c) > 127 for c in w):
                out.setdefault(w, "letters English doesn't use")
    low = {}
    for k, why in out.items():
        low.setdefault(k.lower(), (k, why))
    return dict(low.values())


def cmd_glossary(argv):
    argv = list(argv)
    series, least, save = opt(argv, "--bible"), opt(argv, "--least", "2"), flag(argv, "--write")
    if len(argv) != 1 or not least.isdigit() or int(least) < 1:
        raise Fail("glossary MANUSCRIPT [--bible SERIES] [--least 2] [--write]")
    paras = kc.read(argv[0])
    groups = [("Special words", special(paras))]
    names = {k: f"{n} times" for k, n in named(paras).items() if n >= int(least)}
    if series:
        from kit_author_bible import bible
        kinds = {}
        for e in bible(series).get("entries", []):
            for x in [e["name"]] + list(e.get("aliases") or []):
                if kc.pattern(x) and any(kc.pattern(x).search(p.text) for p in paras):
                    kinds[x] = f"{e.get('kind', 'name')}, from the series bible"
        names = dict(kinds, **{k: v for k, v in names.items() if k not in kinds})
    groups[0] = ("Special words", {k: v for k, v in groups[0][1].items() if k not in names})
    groups.append(("Names", names))
    said = phrases(paras)
    groups.append(("Phrases that come back", {k: f"{n} times" for k, n in sorted(said.items(), key=lambda kv: (-kv[1], kv[0]))[:40] if k not in names}))
    lines, table, total = [], [], 0
    for title, some in groups:
        if not some:
            continue
        lines.append(f"{title}:")
        for k in sorted(some, key=str.lower) if title != "Phrases that come back" else some:
            rx = kc.pattern(k)
            at = [(p, s) for p in paras for s in sentences(p.text) if rx and rx.search(s)]
            forms = list(dict.fromkeys(m.group(0) for _p, s in at for m in rx.finditer(s))) if rx else []
            lower = [f for f in forms if f.lower() == k.lower() and f != k and title == "Names"]
            lines.append(f"  {k} ({some[k]})" + (f"; also \"{lower[0]}\", without the capital: one meaning or two?" if lower else ""))
            shown = [at[0]] + [x for x in at[1:] if x[0].chapter != at[0][0].chapter][:1] if at else []
            lines += [f"      {kc.place(p)}: \"{clip(s, 160)}\"" for p, s in shown]
            table.append("| " + " | ".join(x.replace("|", "/") for x in (k, title, " ", "; ".join(f"\"{clip(s, 160)}\" ({kc.place(p)})" for p, s in shown))) + " |")
            total += 1
    if not total:
        print("Nothing to settle first: no word in italics, no name said twice, and no phrase said three times.")
        return 0
    print("\n".join(lines))
    print(f"{total} to settle before the translation starts. Kit found them by capitals, italics, letters, and repetition, so an ordinary word used in a special way isn't "
          "here unless the book marks it, and it can't tell two senses of one word apart.")
    if save:
        out = DIR / "glossary" / f"{slug(pathlib.Path(argv[0]).stem)}-{today().isoformat()}.md"
        write(out, f"# Glossary for the translator: {pathlib.Path(argv[0]).stem}\n\n| Term | Kind | In translation | Where it's used |\n|---|---|---|---|\n" + "\n".join(table) + "\n", private=True)
        print(f"Saved: {out}")
    return 0


# ------------------------------------------------------------------ a spoiler check
def facts_of(typed, path):
    """[(words, the chapter it's told in when he says so, or "")]."""
    lines = list(typed)
    if path:
        p = pathlib.Path(path).expanduser()
        if not p.is_file():
            raise Fail(f"no file {path}")
        lines += [ln.strip(" -*\t") for ln in p.read_text(encoding="utf-8-sig", errors="replace").splitlines() if ln.strip(" -*\t") and not ln.startswith("#")]
    out = []
    for ln in lines:
        m = re.match(r"(?i)\s*(?:ch\.|chapter)\s*([\w-]+)\s*:\s*(.+)", ln)
        out.append((m.group(2), m.group(1)) if m else (ln, ""))
    return out


def chapter_at(toc, want):
    """The chapter's place in the contents, by its number or by words of its title; None when it isn't clear."""
    import kit_manuscript as km
    n, have = km.number_of(want), numbered(toc)
    if n is not None and n in have:
        return toc.index(have[n])
    key = km.plain(want)
    hits = [i for i, c in enumerate(toc) if key and (km.plain(c) == key or key in km.plain(c))]
    return hits[0] if len(hits) == 1 else None


def cmd_spoilers(argv):
    argv = list(argv)
    typed, files, listed, after = many(argv, "--fact"), many(argv, "--against"), opt(argv, "--facts"), opt(argv, "--after")
    if len(argv) != 1 or not (typed or listed):
        raise Fail('spoilers MANUSCRIPT --fact "WHAT IT GIVES AWAY" [--fact "ch. 12: ..."] [--facts FILE] [--against SUMMARY-OR-PROMOTION]... [--after N]')
    paras = [p for p in kc.read(argv[0]) if p.kind != "note"]
    toc = kc.toc(paras)
    if after is not None:
        if chapter_at(toc, after) is None:
            raise Fail(f"no chapter {after!r} ({'; '.join(toc[:12])})")
        after = chapter_at(toc, after)
    others = []                                            # (what it's called, how far its reader has read, where, words)
    for f in files:
        name = pathlib.Path(f).name
        mine = kc.read(f)
        for p in mine:
            upto = after if after is not None else -1
            under = None
            for h in (p.section, p.chapter):
                if h and h != kc.OPENING and under is None:
                    m = re.match(r"(?i)\s*(?:chapter|ch\.)\s+([\w-]+)", h)
                    under = chapter_at(toc, m.group(1) if m else h)
            ss = sentences(p.text) or [p.text]
            others += [(name, under if under is not None else upto, under is not None or after is not None, " ".join(ss[i:i + 2])) for i in range(len(ss))]
    others += [("the book's own contents", -1, False, c) for c in toc if c != kc.OPENING]
    bad = look = lost = 0
    for fact, told in facts_of(typed, listed):
        want = bag(fact)
        if len(want) < 2:
            raise Fail(f"{fact!r}: a fact needs two words of its own, so it can be found (\"Micah sold the boat\")")
        sets = [bag(p.text) for p in paras]
        at = next((i for i, s in enumerate(sets) if want <= s), None)
        if told:
            ch = chapter_at(toc, told)
            if ch is None:
                raise Fail(f"no chapter {told!r} ({'; '.join(toc[:12])})")
            print(f"{fact}: told in {toc[ch]}, you said")
        elif at is None:
            lost += 1
            near = max(range(len(paras)), key=lambda i: len(want & sets[i]), default=None)
            print(f"{fact}: no paragraph has all of these words, so Kit can't say where it's told." + (f" The nearest is {kc.place(paras[near])}: \"{clip(paras[near].text, 110)}\"" if near is not None and len(want & sets[near]) > 1 else "")
                  + " Say where: --fact \"ch. 12: ...\"")
            continue
        else:
            ch = toc.index(paras[at].chapter)
            print(f"{fact}: first told in {kc.place(paras[at])}: \"{clip(max(sentences(paras[at].text) or [paras[at].text], key=lambda s: len(bag(s) & want)), 130)}\"")
        best = {}                                          # the closest passage in each place, so a near miss never hides the real one
        for name, upto, placed, text in others:
            got = len(want & bag(text)) / len(want)
            if upto < ch and got >= .75 and got > best.get((name, upto), (0,))[0]:
                best[name, upto] = (got, placed, text)
        for (name, upto), (got, placed, text) in best.items():
            where = f"{name}, " + (f"for a reader who has finished {toc[upto]}" if placed and upto >= 0 else "read before the book") if name != "the book's own contents" else name
            if got == 1:
                bad += 1
                print(f"  ! GIVES IT AWAY: {where}: \"{clip(text, 150)}\"")
            else:
                look += 1
                print(f"  ? Close to it: {where}: \"{clip(text, 150)}\"")
    print((f"{bad} give{'s' if bad == 1 else ''} something away" if bad else "Nothing found that gives one away") + (f", {look} to read yourself" if look else "") + (f", {lost} Kit couldn't place" if lost else "") + "."
          + ("" if files else " Only the contents page was checked: --against names a summary, a guide, or a promotion.")
          + " By the words: the same thing said another way, or hinted at, isn't found.")
    return 1 if bad or look or lost else 0
