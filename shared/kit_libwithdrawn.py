"""kit_libwithdrawn: the passages of a publication that rest on a document since withdrawn (kit-library withdrawn; 1.10.1). It reads the catalog and the
publication, and changes neither.

  cmd(lib, argv)             withdrawn PUBLICATION [--list FILE] [--json]
  gone(db)                   [{"title", "why", "id", "copies"}]: the cataloged documents that say they're withdrawn: a tag, the name or folder, or the first lines
  name_of(title)             (the name without its version, date, and state; the version, or "")
  look(rows, old, current)   [{"doc", "where", "text", "how", "sure"}] over the paragraphs of a publication

A passage rests on a document when it names it, links to it, or cites the entry for it in the list of references. Where a newer version has the same name
and the passage doesn't say which it means, both readings are given. What a passage uses without naming, Kit can't see.
"""
import json
import pathlib
import re
import urllib.parse
import zipfile

import kit_desk as desk
import kit_doctext as doc
from kit_author_cited import entry, HEAD
from kit_author_explained import paras, place
from kit_authormore import cites

STATE = r"(?:withdrawn|retracted|rescinded)"
SAYS = re.compile(rf"(?i)(?<![^\W_]){STATE}(?![^\W_])")
TOP = re.compile(rf"(?im)^\W*(?:(?:status|state)\W+)?{STATE}\b[^\n]{{0,60}}$")
VERSION = r"(?:v|ver|version|rev|revision|draft|edition|ed)\.?\s*(\d+(?:\.\d+)*|[A-Z](?![^\W_]))"
DATE = r"\d{4}-\d\d-\d\d|\d{1,2}[- ][A-Z][a-z]{2}[- ]\d{4}"
USAGE = "kit-library withdrawn PUBLICATION [--list FILE] [--json]   (a .docx, .md, or .txt; the list names one withdrawn document to a line)"


def name_of(title):
    t = re.sub(rf"(?i)[\[(]?\b{STATE}\b[\])]?|\bstatus\b\W*$", " ", title)
    v = re.search(rf"(?i)(?<![^\W_]){VERSION}", t)
    t = re.sub(rf"(?i)(?<![^\W_]){VERSION}|{DATE}|\bdraft\b", " ", t)
    return " ".join(re.sub(r"[\s_]+", " ", t).split()).strip(" -,.;:\u2013()[]"), v.group(1).lower() if v else ""


def gone(db):
    out, seen = [], {}
    for i, title, rel, tags, top in db.execute("SELECT d.id, d.title, d.rel, d.tags, substr(f.body, 1, 500) FROM fts f CROSS JOIN docs d ON d.id = f.rowid WHERE fts MATCH ? ORDER BY d.id",
                                               ("withdrawn OR retracted OR rescinded",)):
        tag, folder = SAYS.search(tags), SAYS.search(re.sub(r"_", " ", rel))
        why = f"tagged {tag.group().lower()}" if tag else "its name or folder says so" if folder else "its first lines say so" if TOP.search(top or "") else ""
        if why and title.lower() in seen:
            seen[title.lower()]["copies"].append(i)          # the same one kept as Word and PDF (1.10.2)
        elif why:
            seen[title.lower()] = {"id": i, "title": title, "why": why, "stem": pathlib.PurePath(rel).stem, "copies": [i]}
            out.append(seen[title.lower()])
    return out


def _links(path):
    """{a paragraph's text: [what it links to]} in a Word file; a text file keeps its links in the words."""
    if path.suffix.lower() != ".docx":
        return {}
    R, out = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}", {}
    with zipfile.ZipFile(path) as z:
        name = "word/_rels/document.xml.rels"
        to = {r.get("Id"): r.get("Target") or "" for r in doc._part(z, name).iter(doc.PKG_REL + "Relationship")} if name in z.namelist() else {}
        for p in doc._part(z, "word/document.xml").iter(doc.W + "p"):
            got = [to.get(h.get(R + "id"), "") for h in p.iter(doc.W + "hyperlink")]
            if any(got):
                out.setdefault(doc._ptext(p), []).extend(got)
    return out


def _flat(s):
    return " ".join(re.findall(r"[^\W_]+", s.lower()))


def look(rows, old, current, links=None):
    """OLD is the withdrawn documents, CURRENT the names of the ones that aren't."""
    links, out, entries = links or {}, [], []
    refs = [p for p in rows if HEAD.match(p.section or p.chapter)]
    for d in old:
        name, version = name_of(d["title"])
        ws = re.findall(r"[^\W_]+", name)
        rx = re.compile(r"(?i)(?<![^\W_])" + r"[\W_]+".join(map(re.escape, ws)) + r"(?![^\W_])") if len(ws) > 1 or ws and re.search(r"\d", name) else None
        newer = _flat(name) in current

        def judge(text):
            """("names it" and the like, sure) or None."""
            stem = _flat(d.get("stem") or "")
            if len(stem) > 6 and any(stem in _flat(urllib.parse.unquote(x)) for x in links.get(text, []) + re.findall(r"\]\(([^)]+)\)", text)):
                return "links to it", True
            found = None
            for m in rx.finditer(text) if rx else ():
                v = re.match(rf"(?i)[\s,(\"\u201d*_]*{VERSION}", text[m.end():m.end() + 40])
                said = v.group(1).lower() if v else ""
                if said and version and said != version:
                    continue                                 # it means another version
                sure = bool(said and said == version) or not version and not newer and not said
                found = ("names it", True) if sure else found or ("names it, without saying which version" if not said else f"names version {said}; the withdrawn one doesn't say its own", False)
            return found
        for p in rows:
            hit = judge(p.text)
            if hit and p in refs:
                n, e = re.match(r"\W{0,2}(\d{1,3})[\].)]", p.text), entry(p.text)
                entries.append((d, p, n.group(1) if n else "", (e["who"].split()[0].lower(), str(e["year"])) if e and e["year"] else None, hit))
            elif hit:
                out.append({"doc": d, "where": place(p), "text": p.text, "how": hit[0], "sure": hit[1], "said": bool(SAYS.search(p.text))})
    for d, e, n, who, hit in entries:
        users = [p for p in rows if p not in refs and any(n and c == (f"[{n}]", "") or who and (c[0].lower(), c[1]) == who for c in cites(p.text))]
        out.append({"doc": d, "where": place(e), "text": e.text, "how": "the entry for it", "sure": hit[1], "said": bool(SAYS.search(e.text))})
        for p in users:
            if not any(x["doc"] is d and x["where"] == place(p) for x in out):
                out.append({"doc": d, "where": place(p), "text": p.text, "how": f"cites it as [{n}]" if n else "cites it by author and year", "sure": hit[1], "said": bool(SAYS.search(p.text))})
    return out


def cmd(lib, argv):
    argv = list(argv)
    as_json, listed = desk.flag(argv, "--json"), desk.opt(argv, "--list")
    if len(argv) != 1:
        raise desk.Fail(USAGE)
    path = pathlib.Path(argv[0]).expanduser()
    if re.fullmatch(r"#?\d+", argv[0]) and not path.exists():
        path = pathlib.Path(lib.doc_row(lib.connect(create=False), argv[0])["path"])
    rows = paras(path)
    if listed:
        lp = pathlib.Path(listed).expanduser()
        if not lp.is_file():
            raise desk.Fail(f"no file {listed}")
        old = [{"id": None, "title": " ".join(re.sub(r"^\s*[-*]\s+", "", ln).split()), "why": "on your list", "stem": ""} for ln in lp.read_text(encoding="utf-8-sig", errors="replace").splitlines()
               if ln.strip() and not ln.startswith("#")]
        current = set()
    else:
        db = lib.connect(create=False)
        every = gone(db)
        old = [d for d in every if pathlib.Path(path).stem != d["stem"]]
        ids = {i for d in every for i in d["copies"]}
        current = {_flat(name_of(t)[0]) for i, t in db.execute("SELECT id, title FROM docs") if i not in ids} if old else set()
    if not old:
        print("No withdrawn document to look for: " + ("the list is empty." if listed else "nothing in the catalog is tagged withdrawn, or says withdrawn, retracted, or rescinded in its name, its folder, or its first lines. Name them with --list FILE."))
        return 0
    found = look(rows, old, current, _links(path))
    if as_json:
        print(json.dumps([dict(x, doc=x["doc"]["title"]) for x in found], indent=1, ensure_ascii=False))
        return 1 if any(not x["said"] for x in found) else 0
    out = []
    for d in old:
        mine = [x for x in found if x["doc"] is d]
        if mine:
            out.append(f"{d['title']} ({d['why']}" + (f", #{d['id']}" if d["id"] else "") + ")")
        for x in mine:
            out.append(f"   {x['where']}: {x['how']}" + ("" if x["sure"] else ". There's a current one by that name too, so it may mean that" if _flat(name_of(d["title"])[0]) in current else ". Look at which it means")
                       + (". The passage says it's withdrawn" if x["said"] else "") + f'\n      "{x["text"][:220]}{"..." if len(x["text"]) > 220 else ""}"')
    if out:
        print(lib.outside("\n".join(out), f"{path.name} and your library", "document"))
    left = sum(not x["said"] for x in found)
    print(f"{path.name}, against {desk.plural(len(old), 'withdrawn document')}: " + (f"{desk.plural(left, 'passage')} to decide on." if left else "every passage that names one says it's withdrawn." if found else "no passage names, links to, or cites one.")
          + " What a passage uses without naming it, Kit can't see. Nothing was changed.")
    return 1 if left else 0
