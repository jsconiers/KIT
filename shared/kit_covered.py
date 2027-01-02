"""kit_covered: what you've already written about a subject (1.9.8), before you start an assignment, a chapter or a sermon.

  kit-library covered "SUBJECT" [--for assignment|chapter|sermon] [--ref "John 3:16"] [--limit 12] [--json]
        the library's own search for the subject (words, a passage, or both), one hit for each piece of work, sorted by what
        you may do with it for what you're starting: yours to reuse; cite it (it's in print, or it was handed in once, or it's
        someone else's); written for work, and not yours to carry out.
  kit-library covered "SUBJECT" ... [--no-record]
        from the record (1.9.9): the book ledger says what is in print and your own desks (.install/covered.d) say what was really
        handed in, and each line says which of them decided it; --no-record goes by where a piece is kept alone, as 1.9.8 did.
        Asked by text, no desk of yours is asked: what they keep is closed to texts
  kit-library covered "SUBJECT" ... --cite [--style apa|mla|chicago|harvard] [--course CODE]
        cited the way the course asks (1.9.9): for each piece to cite, the citation in the style the syllabus names (asked of the
        course's desk, or --style, or "- style:" in reuse.md), with what Kit's records don't hold left blank and marked

  rules(text)               {kind: [words]} from memory/context/reuse.md ("- handed in: mba, papers"), over the built-in words
  kind_of(hit, rule_map, work)   someone else's | published | handed in | sermon | notes | yours | work, with the word that decided it
  verdict(kind, purpose)    ("reuse" | "cite" | "leave", why)

What a piece of work is, Kit tells from the record when a record has it (kit_coveredmore), and otherwise from where it's kept: the
collection's name, label and tags, and the folders in its path. Each line says which decided it. Read only.
"""
import json
import os
import re

import kit_coveredmore

KINDS = ("someone else's", "published", "handed in", "sermon", "notes")
WORDS = {
    "someone else's": ("reference", "references", "commentary", "commentaries", "sources", "source", "ebooks", "others", "quotes", "research", "articles-saved", "clippings"),
    "published": ("published", "book", "books", "print", "printed", "kdp", "released", "journal-articles", "in-print"),
    "handed in": ("paper", "papers", "assignment", "assignments", "coursework", "course", "courses", "mba", "dmin", "dissertation", "thesis", "capstone", "essay", "essays", "school", "seminary", "submitted", "handed-in"),
    "sermon": ("sermon", "sermons", "preaching", "homily", "homilies", "messages"),
    "notes": ("notes", "note", "outline", "outlines", "study", "studies", "journal", "drafts", "draft"),
}
AKA = {"not mine": "someone else's", "someone elses": "someone else's", "others": "someone else's", "sources": "someone else's", "in print": "published", "printed": "published",
       "submitted": "handed in", "for a grade": "handed in", "papers": "handed in", "sermons": "sermon", "note": "notes"}
PURPOSES = ("assignment", "chapter", "sermon")
VERDICT = {
    "assignment": {"someone else's": ("cite", "someone else's work: cite it"), "published": ("cite", "in print: cite it like any other source"),
                   "handed in": ("cite", "handed in once: cite it, and ask before reusing any of it for credit again"), "sermon": ("reuse", "yours, never handed in or printed"),
                   "notes": ("reuse", "yours, never handed in or printed"), "yours": ("reuse", "yours, and nothing about where it's kept says it was handed in or printed"),
                   "work": ("leave", "written for work: not yours to carry into coursework without asking")},
    "chapter": {"someone else's": ("cite", "someone else's work: quote it and cite it"), "published": ("cite", "already in print: quote it and cite it, and check who holds the rights"),
                "handed in": ("reuse", "yours: a paper you wrote can go into your book"), "sermon": ("reuse", "yours"), "notes": ("reuse", "yours"),
                "yours": ("reuse", "yours, and nothing about where it's kept says it's in print"), "work": ("leave", "written for work: not yours to publish")},
    "sermon": {"someone else's": ("cite", "someone else's work: say whose it is"), "published": ("reuse", "yours, in print: name the book if you read from it"),
               "handed in": ("reuse", "yours"), "sermon": ("reuse", "yours: preached before, so say so if the same people will hear it"), "notes": ("reuse", "yours"), "yours": ("reuse", "yours"),
               "work": ("leave", "written for work: not for the pulpit")},
}
HEADS = (("reuse", "Yours to reuse"), ("cite", "To cite"), ("leave", "Written for work, and left where it is"))


def rules(text):
    """({kind: [words]}, [lines it couldn't read]) from reuse.md; your words are added to the built-in ones."""
    out, unread = {k: list(v) for k, v in WORDS.items()}, []
    for ln in (text or "").splitlines():
        m = re.match(r"^\s*[-*]\s*(.+?)\s*:\s*(.+?)\s*$", ln)
        if not m:
            continue
        kind = AKA.get(m.group(1).lower().strip("*_ "), m.group(1).lower().strip("*_ "))
        if kind in kit_coveredmore.ME_KEYS:               # "- cite me as:", "- school:", "- style:": about citing, read by kit_coveredmore.me
            continue
        if kind not in WORDS:
            unread.append(ln.strip())
            continue
        out[kind] += [w.strip().lower() for w in re.split(r",|;", m.group(2)) if w.strip() and w.strip().lower() not in out[kind]]
    return out, unread


def _places(hit):
    """The words that say where a piece of work is kept: its collection, the collection's label, its tags, its folders."""
    folders = re.split(r"[\\/]+", os.path.dirname(str(hit.get("path") or "")))[-4:]
    return [str(x).lower() for x in [hit.get("collection") or "", hit.get("label") or ""] + list(hit.get("tags") or []) + folders if x]


def kind_of(hit, rule_map, work=False):
    """(kind, the word that decided it). WORK is whether the library marks it work or confidential."""
    if work:
        return "work", "marked work"
    places = _places(hit)
    for kind in KINDS:
        for w in rule_map.get(kind, ()):
            rx = re.compile(r"(?<![a-z0-9])" + re.escape(w).replace(r"\-", r"[\s_-]") + r"(?![a-z0-9])")
            if any(rx.search(p) for p in places):
                return kind, w
    return "yours", ""


def verdict(kind, purpose):
    return VERDICT[purpose][kind]


def cmd(lib, argv):
    """LIB is kit-library, which opens the catalog and decides who may see what."""
    import kit_desk as desk
    argv = list(argv)
    as_json, purpose, ref = desk.flag(argv, "--json"), (desk.opt(argv, "--for") or "assignment").lower(), desk.opt(argv, "--ref")
    no_record, want_cite, style, course = desk.flag(argv, "--no-record"), desk.flag(argv, "--cite"), desk.opt(argv, "--style"), desk.opt(argv, "--course")
    limit = desk.number(desk.opt(argv, "--limit", "12"), "--limit", 1, 50, True)
    safe = desk.flag(argv, "--safe") or lib.SAFE
    purpose = {"paper": "assignment", "essay": "assignment", "class": "assignment", "book": "chapter", "preaching": "sermon", "talk": "sermon"}.get(purpose, purpose)
    usage = 'kit-library covered "SUBJECT" [--for assignment|chapter|sermon] [--ref "John 3:16"] [--limit 12] [--no-record] [--cite [--style apa|mla|chicago|harvard] [--course CODE]] [--json]'
    if purpose not in PURPOSES:
        raise desk.Fail(f"--for is one of {', '.join(PURPOSES)}, not {purpose!r}")
    if any(a.startswith("--") for a in argv):
        raise desk.Fail(usage)
    words = " ".join(argv).strip()
    if not words and not ref:
        raise desk.Fail(usage)
    if (style or course) and not want_cite:
        raise desk.Fail("--style and --course go with --cite")
    if safe:
        lib.hold_for_texts()
    cfg = lib.load_config()
    db = lib.connect(create=False)
    try:
        hits, total = lib.search(cfg, db, words, None, None, None, ref, None, limit, 0, safe)
    except lib.Fail as e:
        raise desk.Fail(str(e))
    try:
        text = (lib.KIT / "memory" / "context" / "reuse.md").read_text(encoding="utf-8")
    except OSError:
        text = ""
    rule_map, unread = rules(text)
    mine = kit_coveredmore.me(text)
    import kit_day
    # A texted question never hears from a desk of your own: their records are in folders closed to texts (career/, church/), and a desk
    # is your code. The book ledger's titles aren't closed, so it still answers.
    recs, styles, cant = ([], [], []) if (no_record or safe) else kit_coveredmore.desks(lib.KIT)
    ledger = [] if no_record else kit_coveredmore.books(lib.KIT, kit_day.today())
    recs = recs + ledger
    key = said = where_from = ""
    if want_cite:
        key, said, where_from, problem = kit_coveredmore.which_style(style, course, styles, mine, lib.KIT)
        if problem:
            raise desk.Fail(problem)
    rows, taken, blanks = [], set(), []
    for h in hits:
        is_work = bool(lib.work_reason(cfg, h["path"], h["collection"], h.get("tags") or []))
        kind, word = kind_of(h, rule_map, is_work)
        rec, same = (None, "") if is_work else kit_coveredmore.match(h, recs)
        kind, word, decided = kit_coveredmore.settle(kind, word, rec)
        if rec is not None:
            taken.add(id(rec))
        do, why = verdict(kind, purpose)
        if decided and kind == "yours":                   # the ledger says its book hasn't launched: nothing about a folder's name decided it
            why = "yours: not in print yet"
        row = {"id": h["id"], "title": h["title"], "label": h.get("label") or h["collection"], "ext": h["ext"], "modified": h.get("modified"), "path": h["path"], "kind": kind, "by": word,
               "do": do, "why": why, "snippet": "" if kind == "work" else h.get("snippet") or "", "cites": h.get("cites") or []}
        if not no_record:
            row["record"] = {k: rec[k] for k in ("who", "what", "on", "where", "title")} if decided else None
            row["same"] = same if decided else ""
        if want_cite and do == "cite":
            src = kit_coveredmore.source(row, rec if decided else None, mine)
            row["cite"], left = kit_coveredmore.cite(key, src)
            row["read_from_name"] = bool(src.get("read"))
            blanks += left
        rows.append(row)
    extra = []
    for r in [] if no_record else kit_coveredmore.also(words, recs, taken):
        kind = "handed in" if r["what"] == "handed in" else "published"
        do, why = verdict(kind, purpose)
        e = {"title": r["title"], "kind": kind, "do": do, "why": why, "by": kit_coveredmore.settle(kind, "", r)[1]}
        if want_cite and do == "cite":
            e["cite"], left = kit_coveredmore.cite(key, kit_coveredmore.source({"kind": kind, "title": r["title"], "path": ""}, r, mine))
            blanks += left
        extra.append(e)
    asked = [] if no_record else list(dict.fromkeys([r["who"] for r in recs]))
    subject = " ".join(x for x in (f'"{words}"' if words else "", f"({ref})" if ref else "") if x)
    if as_json:
        page = {"subject": words, "ref": ref, "for": purpose, "total": total, "rows": rows, "unread": unread}
        if not no_record:
            page.update(records={"asked": asked, "unread": [f"{n}: {w}" for n, w, _k in cant]}, also=extra)
        if want_cite:
            page.update(style={"key": key, "said": said, "from": where_from}, blank=list(dict.fromkeys(blanks)))
        print(json.dumps(page, indent=1, ensure_ascii=False))
        return 0
    if not rows and not extra:
        print(f"Nothing in the library covers {subject}." + ("" if lib.CONFIG.exists() else " (No collections are cataloged yet: kit-library add NAME FOLDER.)"))
        return 0
    import datetime as dt
    out = [f"{subject}, before {'an' if purpose[0] in 'aeiou' else 'a'} {purpose}: {desk.plural(len(rows), 'piece')} of work in the library" + (f" (the first {len(rows)} of {total})" if total > len(rows) else "") + "."]
    n = 0
    has = {w: any(r["what"] == w and not r["book"] for r in recs) for w in ("handed in", "in print")}
    for do, head in HEADS:
        group = [r for r in rows if r["do"] == do]
        if not group:
            continue
        out.append(f"{head} ({len(group)}):")
        for r in group:
            n += 1
            when = dt.date.fromisoformat(r["modified"]).strftime("%d-%b-%Y") if r["modified"] else "?"
            out.append(f"  {n}. {r['title']}  [{r['label']} · {r['ext']} · {when}]  #{r['id']}")
            by = ""
            if r.get("record"):
                by = f" ({r['by']})"
            elif r["by"] and r["kind"] != "work":
                none = [w for w in asked if w != "the book ledger"] if r["kind"] == "handed in" and has["handed in"] else ["the book ledger"] if r["kind"] == "published" and ledger else []
                by = f" (kept under \"{r['by']}\"" + (f"; {' and '.join(none)} {'has' if len(none) == 1 else 'have'} no record of it" if none else "") + ")"
            out.append(f"     {r['why']}{by}")
            if r.get("cite"):
                out.append(f"     cite: {r['cite']}" + ("  (author and year read from the file's name)" if r.get("read_from_name") else ""))
            if r["cites"]:
                out.append(f"     cites {', '.join(r['cites'])}")
            if r["snippet"]:
                out.append(f"     {r['snippet'][:200]}")
    if extra:
        out.append(f"From the record, and not in the library ({len(extra)}):")
        for e in extra:
            out.append(f"  {e['title']} ({e['by']}): {e['why']}")
            if e.get("cite"):
                out.append(f"     cite: {e['cite']}")
    # Titles and snippets are the documents' own words: marked untrusted for a model reading this output.
    print(lib.outside("\n".join(out), "the library's search results", "document"))
    if purpose == "assignment" and any(r["kind"] == "handed in" for r in rows):
        print("A paper handed in once and used again without saying so is self-plagiarism at most schools: cite it, or ask the instructor first.")
    for ln in unread:
        print(f"A line in reuse.md Kit couldn't read: {ln}")
    for name, why, how in cant:
        print(f"A desk of yours Kit couldn't ask (.install/covered.d/{name}): {why}" if how == "ask" else f".install/covered.d/{name}: {why}; they were left out")
    if want_cite:
        fill = {"your name": '"- cite me as: Last, First M."', "school": '"- school: ..."', "publisher": '"- imprint: ..."'}
        left = list(dict.fromkeys(blanks))
        mine_left = [f"{b} ({fill[b]})" for b in left if b in fill]
        print(f"Cited in {said}, {where_from}." + (" Left blank, and marked: " + ", ".join(left) + "." if left else " Nothing was left blank.")
              + (" In memory/context/reuse.md: " + ", ".join(mine_left) + "." if mine_left else "") + " Titles are as Kit's records have them: check each against the manual the course uses.")
    if asked:
        print(f"Asked: {asked[0] if len(asked) == 1 else ', '.join(asked[:-1]) + ' and ' + asked[-1]}. Where the record has no row for a piece, Kit goes by where it's kept (collection, tags, folders); "
              "memory/context/reuse.md takes lines like \"- handed in: mba, papers\". `kit-library show #ID --text` reads one.")
    else:
        print("Kit tells what a piece is from where it's kept (collection, tags, folders); memory/context/reuse.md takes lines like \"- handed in: mba, papers\". `kit-library show #ID --text` reads one.")
    return 0
