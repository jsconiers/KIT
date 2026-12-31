"""kit_wordcount: a document's words counted by a form's own rules (kit-readtime form; 1.10): what the form leaves out of its limit, and the
sections nearest theirs. It reads the file and changes nothing.

  cmd(argv)             form FILE [--limit N] [--leave-out "headings, references, tables, captions"] [--section "Need=500"]... [--near 90] [--json]
  kinds(blocks)         [(kind, block, words)] for each block: heading, reference, table, caption, or text
  sections(rows, skip)  each heading's words by the form's rules, with those of the headings below it
  notes(path)           the words in a Word file's footnotes and endnotes, which a page count shows and this one keeps apart

A word is what stands between two spaces, as Word counts them, so "well-known" is one; a dash or a bullet by itself isn't a word.
"""
import json
import pathlib
import re
import zipfile

import kit_desk as desk

REFS = re.compile(r"(?i)^\W*(?:\d+(?:\.\d+)*\.?\s+)?(?:references|reference list|works cited|bibliography|literature cited)\W*$")
RULES = {"headings": "heading", "references": "reference", "tables": "table", "captions": "caption"}
USAGE = 'kit-readtime form FILE [--limit 3000] [--leave-out "headings, references, tables, captions"] [--section "Need=500"]... [--near 90] [--json]'


def count(text):
    return sum(1 for w in (text or "").split() if re.search(r"[^\W_]", w))


def kinds(blocks):
    out, refs = [], None
    for b in blocks:
        if b.kind == "heading":
            if REFS.match(b.text):
                refs = b.level or 0
            elif refs is not None and (b.level or 0) <= refs:
                refs = None
            out.append(("heading", b, count(b.text)))
            continue
        kind = "reference" if refs is not None else {"row": "table", "caption": "caption"}.get(b.kind, "text")
        out.append((kind, b, sum(count(c) for c in b.cells) if b.kind == "row" and b.cells else count(b.text)))
    return out


def sections(rows, skip):
    """[{"name", "own", "all"}], one for each heading in order: the words right under it, and with the headings below it, which is how a
    form counts a section."""
    out = [{"name": "", "own": 0, "all": 0}]
    under = []                                             # the headings this block is under: (level, its row)
    for kind, b, n in rows:
        if kind == "heading":
            level = b.level or 0
            under = [x for x in under if x[0] < level]
            out.append({"name": b.text, "own": 0, "all": 0})
            under.append((level, out[-1]))
        if kind in skip:
            continue
        for _level, s in under:
            s["all"] += n
        (under[-1][1] if under else out[0])["own"] += n
        if not under:
            out[0]["all"] += n
    return out


def notes(path):
    if path.suffix.lower() != ".docx":
        return 0
    import kit_doctext as doc
    n = 0
    with zipfile.ZipFile(path) as z:
        for name, tag in (("word/footnotes.xml", "footnote"), ("word/endnotes.xml", "endnote")):
            if name in z.namelist():
                for note in doc._part(z, name).iter(doc.W + tag):
                    if not note.get(doc.W + "type"):       # the rules that separate notes from the page are kept as notes too
                        n += sum(count(doc._ptext(p)) for p in note.iter(doc.W + "p"))
    return n


def cmd(argv):
    import kit_doctext
    argv = list(argv)
    as_json, limit, out_, near = desk.flag(argv, "--json"), desk.opt(argv, "--limit"), desk.opt(argv, "--leave-out", ""), desk.opt(argv, "--near", "90")
    caps = {}
    for one in desk.many(argv, "--section"):
        name, eq, n = one.rpartition("=")
        if not eq or not name.strip():
            raise desk.Fail(f'--section is a heading and its limit, like "Need=500", not {one!r}')
        caps[" ".join(name.split())] = desk.number(n, "--section's limit", 1, 1000000, True)
    if len(argv) != 1:
        raise desk.Fail(USAGE)
    limit, near = desk.number(limit, "--limit", 1, 10000000, True) if limit else None, desk.number(near, "--near (a percentage)", 1, 100)
    left = [w for w in re.split(r"[,\s]+", out_.lower()) if w]
    wrong = [w for w in left if w not in RULES]
    if wrong:
        raise desk.Fail(f"--leave-out {wrong[0]!r}: it's {', '.join(RULES)}")
    p = pathlib.Path(argv[0]).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {argv[0]}")
    try:
        rows, foot = kinds(kit_doctext.blocks(p)), notes(p)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as e:
        raise desk.Fail(f"can't read {p.name}: {str(e)[:160]}")
    skip = {RULES[w] for w in left}
    by, secs = {}, sections(rows, skip)
    for kind, _b, n in rows:
        by[kind] = by.get(kind, 0) + n
    total = sum(n for k, n in by.items() if k not in skip)
    if not sum(by.values()):
        print("Nothing to count: no words in that file.")
        return 0
    found, names = [], [s["name"] for s in secs if s["name"]]
    for name, cap in caps.items():
        want = name.lower()
        hit = next((h for h in ([s for s in secs if s["name"].lower() == want], [s for s in secs if re.sub(r"^[\d.]+\s+", "", s["name"]).lower() == want],
                                [s for s in secs if want in s["name"].lower()]) if h), [])
        if len(hit) != 1:
            raise desk.Fail(f"--section {name!r} fits " + ("more than one heading: " + "; ".join(s["name"] for s in hit[:5]) if hit else "no heading in it" + (": they are " + "; ".join(names[:12]) if names else ", and it has none Kit can see")))
        found.append((hit[0], cap))
    over = bool(limit and total > limit) or any(s["all"] > cap for s, cap in found)
    if as_json:
        print(json.dumps({"file": p.name, "words": total, "limit": limit, "left_out": {w: by.get(RULES[w], 0) for w in left}, "footnotes": foot,
                          "sections": [{"section": s["name"], "words": s["all"], "limit": next((c for x, c in found if x is s), None)} for s in secs if s["name"] or s["all"]]}, indent=1, ensure_ascii=False))
        return 1 if over else 0
    print(f"{p.name}, by the form's rules: {total:,} words" + (f" of {limit:,}, " + (f"{total - limit:,} OVER" if total > limit else f"{limit - total:,} left") if limit else "") + ".")
    print("  Left out: " + (", ".join(f"{w} ({by.get(RULES[w], 0):,})" for w in left) if left else "nothing; say what the form leaves out with --leave-out") + ".")
    inside = [(w, by.get(k, 0)) for w, k in RULES.items() if k not in skip and by.get(k)]
    if inside:
        print("  Counted in: the text, and " + ", ".join(f"{w} ({n:,})" for w, n in inside) + ". If the form says otherwise, the count changes by that much.")
    if foot:
        print(f"  Footnotes and endnotes hold {foot:,} more, not in the count: see what the form says about them.")
    if found:
        for s, cap in sorted(found, key=lambda x: -x[0]["all"] / x[1]):
            n = s["all"]
            print(f"  {s['name']}: {n:,} of {cap:,} ({100 * n / cap:.0f}%)" + (f", {n - cap:,} OVER" if n > cap else ", close to its limit" if 100 * n / cap >= near else ""))
    elif sum(1 for s in secs if s["own"]) > 1:
        top = sorted(secs, key=lambda s: -s["own"])[:3]
        print("  The longest sections: " + "; ".join(f"{s['name'] or 'before the first heading'}, {s['own']:,}" for s in top if s["own"]) + '. A section\'s own limit: --section "NAME=500".')
    print("  Words are counted between spaces, as Word does; the form's own counter decides if it differs.")
    return 1 if over else 0
