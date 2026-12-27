"""kit_covered: what you've already written about a subject (1.9.8), before you start an assignment, a chapter or a sermon.

  kit-library covered "SUBJECT" [--for assignment|chapter|sermon] [--ref "John 3:16"] [--limit 12] [--json]
        the library's own search for the subject (words, a passage, or both), one hit for each piece of work, sorted by what
        you may do with it for what you're starting: yours to reuse; cite it (it's in print, or it was handed in once, or it's
        someone else's); written for work, and not yours to carry out.

  rules(text)               {kind: [words]} from memory/context/reuse.md ("- handed in: mba, papers"), over the built-in words
  kind_of(hit, rule_map, work)   someone else's | published | handed in | sermon | notes | yours | work, with the word that decided it
  verdict(kind, purpose)    ("reuse" | "cite" | "leave", why)

What a piece of work is, Kit tells from where it's kept: the collection's name, label and tags, and the folders in its path. It
can't know what you handed in or printed unless that shows there, so each line says which word decided it. Read only.
"""
import json
import os
import re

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
    limit = desk.number(desk.opt(argv, "--limit", "12"), "--limit", 1, 50, True)
    safe = desk.flag(argv, "--safe") or lib.SAFE
    purpose = {"paper": "assignment", "essay": "assignment", "class": "assignment", "book": "chapter", "preaching": "sermon", "talk": "sermon"}.get(purpose, purpose)
    usage = 'kit-library covered "SUBJECT" [--for assignment|chapter|sermon] [--ref "John 3:16"] [--limit 12] [--json]'
    if purpose not in PURPOSES:
        raise desk.Fail(f"--for is one of {', '.join(PURPOSES)}, not {purpose!r}")
    if any(a.startswith("--") for a in argv):
        raise desk.Fail(usage)
    words = " ".join(argv).strip()
    if not words and not ref:
        raise desk.Fail(usage)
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
    rows = []
    for h in hits:
        kind, word = kind_of(h, rule_map, bool(lib.work_reason(cfg, h["path"], h["collection"], h.get("tags") or [])))
        do, why = verdict(kind, purpose)
        rows.append({"id": h["id"], "title": h["title"], "label": h.get("label") or h["collection"], "ext": h["ext"], "modified": h.get("modified"), "path": h["path"], "kind": kind, "by": word,
                     "do": do, "why": why, "snippet": "" if kind == "work" else h.get("snippet") or "", "cites": h.get("cites") or []})
    subject = " ".join(x for x in (f'"{words}"' if words else "", f"({ref})" if ref else "") if x)
    if as_json:
        print(json.dumps({"subject": words, "ref": ref, "for": purpose, "total": total, "rows": rows, "unread": unread}, indent=1, ensure_ascii=False))
        return 0
    if not rows:
        print(f"Nothing in the library covers {subject}." + ("" if lib.CONFIG.exists() else " (No collections are cataloged yet: kit-library add NAME FOLDER.)"))
        return 0
    import datetime as dt
    out = [f"{subject}, before {'an' if purpose[0] in 'aeiou' else 'a'} {purpose}: {desk.plural(len(rows), 'piece')} of work in the library" + (f" (the first {len(rows)} of {total})" if total > len(rows) else "") + "."]
    n = 0
    for do, head in HEADS:
        group = [r for r in rows if r["do"] == do]
        if not group:
            continue
        out.append(f"{head} ({len(group)}):")
        for r in group:
            n += 1
            when = dt.date.fromisoformat(r["modified"]).strftime("%d-%b-%Y") if r["modified"] else "?"
            out.append(f"  {n}. {r['title']}  [{r['label']} · {r['ext']} · {when}]  #{r['id']}")
            out.append(f"     {r['why']}" + (f" (kept under \"{r['by']}\")" if r["by"] and r["kind"] != "work" else ""))
            if r["cites"]:
                out.append(f"     cites {', '.join(r['cites'])}")
            if r["snippet"]:
                out.append(f"     {r['snippet'][:200]}")
    # Titles and snippets are the documents' own words: marked untrusted for a model reading this output.
    print(lib.outside("\n".join(out), "the library's search results", "document"))
    if purpose == "assignment" and any(r["kind"] == "handed in" for r in rows):
        print("A paper handed in once and used again without saying so is self-plagiarism at most schools: cite it, or ask the instructor first.")
    for ln in unread:
        print(f"A line in reuse.md Kit couldn't read: {ln}")
    print("Kit tells what a piece is from where it's kept (collection, tags, folders); memory/context/reuse.md takes lines like \"- handed in: mba, papers\". `kit-library show #ID --text` reads one.")
    return 0
