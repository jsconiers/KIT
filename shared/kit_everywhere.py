"""kit_everywhere: one search over Kit's records, its drafts, and your documents, with the closed desks left out (1.10), for
`kit-library everywhere`.

  records(kit, words, drafts)     ([{"file", "line", "text"}], [what couldn't be read], {"folders", "drafts"}: how many were left out)
  documents(cfg, db, words, limit)     (hits, total) from the library's catalog, by kit_libsearch

Closed is what kit_closed closes to a texted question: Kit's own list and the folders you've declared private or care. It's held shut
where a file is opened (kit_closed.hold), so nothing here can open one, a link into one included. Left out too: a folder nobody has
declared; a draft made by a command that may read a closed folder, or that Kit has no note of the maker of; and a document that's
confidential, a letter, or a receipt. What's said about them is the same whether or not they'd have matched, since they weren't looked in. A
run nobody watches, a texted question, and a folder protected for work are refused (kit_watched) and keep the searches they had. Standard
library only; read only.
"""
import json
import os
import pathlib
import re

import kit_closed
import kit_watched

# Kit's own code, instructions and copies: not records.
NOT_RECORDS = {".install", ".git", ".claude", "agents", "skills", "templates", "desks", "models", "sandbox", "audit", "library", "briefs"}
DRAFTS = ("briefs/drafts", "briefs/followups")
EXTS = {".md", ".txt", ".json"}
MOST = 3_000_000


def wanted(words):
    """[(text, whole word?)] from what was typed: "a phrase" is kept together, word* fits what begins with it, and every one must be there."""
    out = [(" ".join(p.lower().split()), True) for p in re.findall(r'"([^"]+)"', words) if p.strip()]
    for w in re.sub(r'"[^"]*"', " ", words).replace('"', " ").lower().split():
        w2 = w.strip(".,;:!?()[]")
        if w2.strip("*"):
            out.append((w2.strip("*"), not w2.endswith("*")))
    return [re.compile(r"(?<!\w)" + re.escape(t).replace(r"\ ", r"\s+") + (r"(?:'?s)?(?!\w)" if whole else "")) for t, whole in out]


def _said(text, tests):
    import kit_libtext
    flat = " ".join(kit_libtext.redact(text).split())
    m = next((m for t in tests for m in [t.search(flat.lower())] if m), None)
    a = max(0, (m.start() if m else 0) - 70)
    return ("..." if a else "") + flat[a:a + 200] + ("..." if len(flat) > a + 200 else "")


def _leaves(x):
    if isinstance(x, dict):
        return [s for v in x.values() for s in _leaves(v)]
    if isinstance(x, list):
        return [s for v in x for s in _leaves(v)]
    return [str(x)] if isinstance(x, (str, int, float)) and not isinstance(x, bool) else []


def _json_rows(x):
    """Each record of a ledger as its own text: the things in its lists, and a table of things by name; what's left over is one more."""
    rows, rest = [], []
    for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else [("", x)]):
        if isinstance(v, list) and any(isinstance(i, dict) for i in v):
            rows += [" · ".join(_leaves(i)) for i in v]
        elif isinstance(v, dict) and v and all(isinstance(i, dict) for i in v.values()):
            rows += [f"{n} · " + " · ".join(_leaves(i)) for n, i in v.items()]
        elif isinstance(v, dict) or isinstance(x, list):
            rows.append(" · ".join(([str(k)] if isinstance(x, dict) else []) + _leaves(v)))
        else:
            rest += [f"{k}: {s}" for s in _leaves(v)]
    return rows + ([" · ".join(rest)] if rest else [])


def _blocks(text, ext):
    """[(line, text)]: a record of a ledger (no line), or a paragraph or a point of a note."""
    if ext == ".json":
        return [(0, r) for r in _json_rows(json.loads(text))]
    out, start, held = [], 1, []
    for n, ln in enumerate(text.splitlines() + [""], 1):
        if held and (not ln.strip() or re.match(r"\s*(?:[-*+]|\d+[.)])\s|#|\|", ln)):
            out.append((start, " ".join(held)))
            held = []
        if ln.strip():
            start = start if held else n
            held.append(ln.strip())
    return out


def _makers(kit):
    """{a draft's place: the command that made it}, as far as Kit's own notes go: what kit_drafts wrote down, and the undo's copies."""
    import kit_undo
    out = {}
    for e in reversed(kit_undo.entries(str(kit))):
        for f in e["files"]:
            if f["path"].startswith(DRAFTS):
                out.setdefault(f["path"], str(e["what"]).split(" ")[0])
    try:
        for k, v in json.loads((kit / ".install/state/drafts-written.json").read_text(encoding="utf-8")).items():
            if k.startswith("by:"):
                out["briefs/drafts/" + k[3:]] = str(v)
    except (OSError, ValueError, AttributeError):
        pass
    return out


def open_drafts(kit):
    """(the drafts it can be told came from an open desk, what couldn't be read). One made by a command that may read a closed folder
    (kit_readers' table) can have some of it in it, and one Kit has no note of might, so both stay out."""
    import kit_readers
    kit = pathlib.Path(kit)
    table, bad = kit_readers.table(kit / ".install")
    shut = {c for c, folders in table.items() if set(folders) - {"names"}}
    return ({p for p, who in _makers(kit).items() if re.match(r"[a-z]", who) and who not in shut} if table and not bad else set()), bad


def files(kit, drafts):
    """([(a record or a draft, its place)], how many folders and how many drafts were left out, what couldn't be told)."""
    import kit_privacy
    told, problem = kit_privacy.declarations(kit)
    shut = kit_closed.closed_for("text", kit)
    out, unread, folders, kept = [], [problem] if problem else [], 0, 0
    inside = lambda rel: any(rel == d or rel.startswith(d + "/") for d in shut)  # noqa: E731
    known = lambda n: n in told and told[n][0] not in ("private", "care")  # noqa: E731
    for p in sorted(kit.iterdir(), key=lambda p: p.name):
        if p.name in NOT_RECORDS or p.name.startswith("."):
            continue
        try:
            if p.is_file():
                if p.suffix.lower() in EXTS and p.name != "KIT.md" and told.get(p.name, ("",))[0] not in ("private", "care"):
                    out.append((p, p.name))
                continue
        except OSError:
            continue
        if inside(p.name) or not known(p.name):
            folders += 1
            continue
        for top, dirs, names in os.walk(p):
            rel = pathlib.Path(top).relative_to(kit).as_posix()
            keep = [d for d in sorted(dirs) if not d.startswith(".") and not inside(f"{rel}/{d}") and not os.path.islink(os.path.join(top, d))]
            folders += sum(inside(f"{rel}/{d}") for d in dirs)
            dirs[:] = keep
            out += [(pathlib.Path(top) / n, f"{rel}/{n}") for n in sorted(names) if os.path.splitext(n)[1].lower() in EXTS and not n.startswith(".")]
    for d in DRAFTS:
        for p in sorted((kit / d).glob("*")) if (kit / d).is_dir() else []:
            if p.suffix.lower() in EXTS and p.is_file():
                if d == DRAFTS[1] or f"{d}/{p.name}" in drafts:            # the follow-ups are made from the to-do list alone
                    out.append((p, f"{d}/{p.name}"))
                else:
                    kept += 1
    return out, {"folders": folders, "drafts": kept}, unread


def records(kit, words, drafts):
    tests, hits = wanted(words), []
    kit = pathlib.Path(kit)
    rows, left, unread = files(kit, drafts)
    if not tests:
        return [], unread, left
    for p, rel in rows:
        try:
            if kit_closed.inside(p, kit) is None:          # a link that leads out of Kit's folder: not a record of Kit's
                continue
            real = kit_closed.check(p, "text", kit)
            if os.path.getsize(real) > MOST:
                unread.append(f"{rel} is too long to search here")
                continue
            text = kit_closed.read_text(p, "text", kit, errors="replace")
            blocks = _blocks(text.lstrip("\ufeff"), p.suffix.lower())
        except kit_closed.Closed:                          # a link into a closed folder: left out like the folder
            continue
        except ValueError:
            unread.append(f"{rel} isn't valid JSON, so it wasn't searched; it's as it was")
            continue
        except OSError as e:
            unread.append(f"{rel} can't be read ({e.strerror or type(e).__name__})")
            continue
        named = re.sub(r"[-_.]", " ", os.path.basename(rel)).lower()
        got = [(n, t) for n, t in blocks if all(x.search(" ".join(t.lower().split())) for x in tests)]
        if got:
            hits.append({"file": rel, "line": got[0][0], "text": _said(got[0][1], tests), "more": len(got) - 1})
        elif all(x.search(named) for x in tests):
            hits.append({"file": rel, "line": 0, "text": "its name fits", "more": 0})
    return hits, unread, left


def _shut_document(cfg, row):
    """Why a cataloged document stays out: it's in a closed folder, a letter or a receipt, or confidential. (Work is shown: it's yours, in a session.)"""
    import kit_libbase as base
    import kit_libconf as conf
    path, coll, tags = row[1], row[2], (row[6] or "").split()
    try:
        if kit_closed.folder_of(path, "text", base.KIT):
            return "closed"
    except (OSError, ValueError):
        return "it can't be told where it is"
    kind = conf.output_kind(cfg, path)
    if kind in base.TEXT_CLOSED_KINDS or "confidential" in tags or str((cfg["output"].get("classification") or {}).get(kind or "", "")).lower() == "confidential":
        return "confidential"
    held = {coll} | {c["name"] for folder, c in conf.folder_pairs(cfg) if conf._under(path, folder)}
    return "confidential" if any(c["name"] in held and (str(c.get("classification") or "").lower() == "confidential" or "confidential" in [base.slug(t) for t in c.get("tags", [])])
                                 for c in cfg["collections"]) else None


def documents(cfg, db, words, limit):
    import kit_libsearch
    return kit_libsearch.search(cfg, db, words, limit=limit, closed=lambda r: _shut_document(cfg, r))


def cmd(argv):
    """kit-library everywhere WORDS [--limit 8] [--json]"""
    import kit_desk as desk
    import kit_libbase as base
    import kit_libcatalog as catalog
    import kit_libconf as conf
    import kit_untrusted
    who = kit_watched.nobody()
    if who:
        raise desk.Fail(f"this is {who}, which doesn't search every desk. Nothing was searched; `kit-library search` finds documents")
    limit, as_json = desk.number(desk.opt(argv, "--limit", "8"), "--limit", 1, 200, True), desk.flag(argv, "--json")
    words = " ".join(argv).strip()
    if not wanted(words):
        raise desk.Fail("kit-library everywhere WORDS [--limit 8] [--json]")
    drafts, bad = open_drafts(base.KIT)
    conf.hold_for_texts()                                  # from here on, no file in a closed folder can be opened by this program at all
    got, unread, left = records(base.KIT, words, drafts)
    unread += bad
    docs, total = [], 0
    try:
        docs, total = documents(conf.load_config(), catalog.connect(create=False), words, limit)
    except (base.Fail, OSError) as e:
        unread.append(f"your documents weren't searched: {e}")
    letters = [h for h in got if h["file"].startswith(DRAFTS)]
    recs = [h for h in got if h not in letters]
    out = f"Left out, and not looked in: {desk.plural(left['folders'], 'closed or undeclared folder')}" + (f", {desk.plural(left['drafts'], 'draft')} that came from a closed desk, or that Kit has no note of the maker of" if left["drafts"] else "") \
        + ", and any confidential document, letter, or receipt. Ask one of those desks itself."
    if as_json:
        print(json.dumps({"records": recs, "drafts": letters, "documents": docs, "documents_total": total, "left_out": left, "unread": unread}, indent=1, ensure_ascii=False))
        return 0
    said = []
    for name, rows in (("Records", recs), ("Drafts", letters)):
        if rows:
            said.append(f"{name} ({len(rows)}):")
            said += [f"  {h['file']}" + (f":{h['line']}" if h["line"] else "") + f"  {h['text']}" + (f"  (and {h['more']} more in it)" if h["more"] else "") for h in rows[:limit]]
            said += [f"  and {len(rows) - limit} more (--limit)"] if len(rows) > limit else []
    if docs:
        said.append(f"Documents ({total}):")
        said += [f"  #{h['id']} {h['title']}  [{h['label']}]" + (f"  {h['snippet'][:160]}" if h.get("snippet") else "") for h in docs]
        said += [f"  and {total - len(docs)} more (kit-library search)"] if total > len(docs) else []
    print(kit_untrusted.for_output("\n".join(said), "Kit's records, drafts, and documents", "file") if said else "Nothing found in Kit's open records, drafts, and documents.")
    for u in unread:
        print(f"NOT SEARCHED: {u}.")
    print(out)
    return 0
