"""kit_author_bible: the series bible and its timeline (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import json
import os
import pathlib
import re
import sys

from kit_author_base import (
    SHARED_CODE, ATTRS, BIBLES, COLORS, Fail, KINDS, SHARED, WORDNUM, common_words, jload, many, opt, slug, today, write,
)
from kit_author_freeze import labelled

def bible_path(series):
    return BIBLES / f"{slug(series)}.json"


def bible(series):
    d = jload(bible_path(series), {"series": series, "entries": []})
    d.setdefault("entries", [])
    return d


def find_entry(d, name):
    key = name.strip().lower()
    return next((e for e in d["entries"] if e["name"].lower() == key or key in [a.lower() for a in e.get("aliases", [])]),
                None)


def cmd_bible(argv):
    argv = list(argv)
    if not argv:
        have = sorted(p.stem for p in BIBLES.glob("*.json")) if BIBLES.is_dir() else []
        print("Series bibles: " + (", ".join(have) if have else "none yet (kit-author bible SERIES add NAME ...)"))
        return 0
    series = argv.pop(0)
    sub = argv.pop(0) if argv else "show"
    d = bible(series)
    if sub == "add":
        kind = (opt(argv, "--kind", "character") or "").lower()
        alias, facts, ages = opt(argv, "--alias"), many(argv, "--fact"), many(argv, "--age")
        name = " ".join(argv).strip()
        if not name:
            raise Fail('kit-author bible SERIES add NAME [--kind character] [--alias A,B] [--fact "eyes=brown"]')
        if kind not in KINDS:
            raise Fail(f"--kind is one of: {', '.join(KINDS)}")
        e = find_entry(d, name)
        if not e:
            e = {"name": name[:80], "kind": kind, "aliases": [], "facts": {}, "ages": {}}
            d["entries"].append(e)
        if alias:
            e["aliases"] = sorted(set(e.get("aliases", [])) | {a.strip() for a in alias.split(",") if a.strip()})
        for f in facts:
            k, _, v = f.partition("=")
            if not k.strip() or not v.strip():
                raise Fail('--fact looks like "eyes=brown" or "father=Manoah"')
            e["facts"][k.strip().lower()] = v.strip()
        for a in ages:
            k, _, v = a.partition("=")
            if not v.strip().isdigit():
                raise Fail('--age looks like "Book One=17"')
            e["ages"][k.strip()] = int(v)
        write(bible_path(series), json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        print(f"{series} bible: {e['name']} ({e['kind']})" + (f"; facts: {', '.join(f'{k}={v}' for k, v in e['facts'].items())}"
                                                              if e["facts"] else "") + f". {len(d['entries'])} entries.")
        return 0
    if sub == "check":
        return bible_check(series, d, argv)
    if sub == "scene":
        return bible_scene(series, d, argv)
    if sub == "timeline":
        return bible_timeline(series, d)
    if sub == "refs":
        return bible_refs(series, d, argv)
    if not d["entries"]:
        print(f"No bible for {series} yet: kit-author bible {series} add NAME --kind character --fact ...")
        return 0
    for kind in KINDS:
        es = [e for e in d["entries"] if e["kind"] == kind]
        if es:
            print(f"{kind.capitalize()}s:")
            for e in sorted(es, key=lambda e: e["name"]):
                bits = [f"{k}: {v}" for k, v in e["facts"].items()] + [f"age {v} in {k}" for k, v in e["ages"].items()]
                print(f"  {e['name']}" + (f" (also {', '.join(e['aliases'])})" if e.get("aliases") else "")
                      + (f": {'; '.join(bits)}" if bits else ""))
    return 0


def scenes_module():
    sys.path.insert(0, str(SHARED_CODE))
    import kit_scenes
    return kit_scenes


def bible_scene(series, d, argv):
    ks = scenes_module()
    scenes = d.setdefault("scenes", [])
    if argv[:1] == ["remove"]:
        ids = [a.upper() for a in argv[1:]]
        gone = [s for s in scenes if s["id"] in ids]
        if not ids or len(gone) != len(ids):
            raise Fail(f"kit-author bible {series} scene remove S3 (kit-author bible {series} timeline lists them)")
        d["scenes"] = [s for s in scenes if s["id"] not in ids]
        write(bible_path(series), json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        left = sorted({s["id"] for s in d["scenes"] for a in s.get("after") or [] if a in ids})
        print(f"Removed {', '.join(ids)}." + (f" {', '.join(left)} still say{'s' if len(left) == 1 else ''} it comes first."
                                              if left else ""))
        return 0
    given = {k: opt(argv, "--" + k) for k in ("book", "chapter", "when", "after", "by", "who", "where", "ref")}
    what = " ".join(argv).strip()
    s = next((x for x in scenes if x["id"] == what.upper()), None)
    if not what or not s and re.fullmatch(r"(?i)s\d+", what):
        raise Fail(f'kit-author bible {series} scene "WHAT" [--when "year 20, month 3"] [--after S1] ...'
                   + (f" ({what} isn't on the timeline)" if what else ""))
    if not s:
        s = {"id": f"S{max([int(x['id'][1:]) for x in scenes] + [0]) + 1}", "what": what[:160]}
    for k, v in given.items():
        if v is None:
            continue
        v = " ".join(v.split())
        if k in ("when", "by") and v:
            try:
                ks.when(v)
            except ValueError as e:
                raise Fail(str(e))
        if k == "after":
            v = [x.strip().upper() for x in v.split(",") if x.strip()]
            known = {x["id"] for x in scenes}
            off = [x for x in v if x not in known or x == s["id"]]
            if off:
                raise Fail(f"no scene {', '.join(off)} to come after")
        if k == "who":
            v = [x.strip() for x in v.split(",") if x.strip()]
        if k == "ref" and v:
            refs = ks.references(v)
            if not refs or ks.problem(refs[0]):
                raise Fail(f"not a passage: {v!r}" + (f" ({ks.problem(refs[0])})" if refs else ""))
        s[k] = v
        if not v:
            s.pop(k)
    if s not in scenes:
        scenes.append(s)
    write(bible_path(series), json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    print(f"{s['id']}: {s['what']}" + (f", {s['when']}" if s.get("when") else ", with no time yet"))
    for _kind, ids, line in ks.check(scenes):
        if s["id"] in ids:
            print(f"  Look at this: {line}.")
    return 0


def bible_timeline(series, d):
    ks = scenes_module()
    scenes = d.get("scenes") or []
    if not scenes:
        print(f'No scenes yet: kit-author bible {series} scene "WHAT" --when "year 1, month 3"')
        return 0
    print(f"{series}, in story order:")
    for s in ks.order(scenes):
        spot = ", ".join(x for x in (s.get("book", ""), f"chapter {s['chapter']}" if s.get("chapter") else "") if x)
        bits = [spot, s.get("where", ""), ", ".join(s.get("who") or []), s.get("ref", ""),
                "after " + ", ".join(s["after"]) if s.get("after") else "", f"by {s['by']}" if s.get("by") else ""]
        print(f"  {s['id']:<4} {s.get('when') or 'no time yet'}: {s['what']}" + "".join(f"; {b}" for b in bits if b))
    found = ks.check(scenes)
    wrong = [x for x in found if x[0] != "scripture"]
    print()
    if not found:
        print("Nothing out of order.")
    for _kind, _ids, line in wrong:
        print(f"- {line}.")
    for _kind, _ids, line in [x for x in found if x[0] == "scripture"]:
        print(f"- To check: {line}.")
    return 1 if wrong else 0


def bible_refs(series, d, argv):
    ks = scenes_module()
    files = [pathlib.Path(os.path.expanduser(a)) for a in argv] or [pathlib.Path(p) for p in d.get("files", [])]
    if not files:
        raise Fail(f"kit-author bible {series} refs FILE... (the manuscripts: .docx, .md, or .txt)")
    bad, cited = [], {}
    for f in files:
        for chapter, n, text in labelled(f):
            for r in ks.references(text):
                spot = f"{f.stem}, {chapter}"
                why = ks.problem(r)
                if why:
                    bad.append(f"- {spot}, paragraph {n}: \u201c{r[4]}\u201d can't be right: {why}.")
                else:
                    cited.setdefault((r[0], r[1]), {}).setdefault(spot, []).append(r[2])
    total = sum(len(v) for x in cited.values() for v in x.values())
    print(f"{series}: {total + len(bad)} scripture reference{'s' if total + len(bad) != 1 else ''} in {len(files)} "
          f"manuscript{'s' if len(files) != 1 else ''}; {len(bad) or 'none'} can't be right.")
    for line in bad:
        print(line)
    names = [r[0] for r in json.loads(ks.DATA.read_text(encoding="utf-8"))["books"]]
    shared_ = sorted((k for k, v in cited.items() if len(v) > 1), key=lambda k: (names.index(k[0]), k[1]))
    if shared_:
        print("Cited in more than one place:")
        for k in shared_:
            print(f"- {k[0]} {k[1]}: " + "; ".join(
                spot + (" (v. " + ", ".join(str(x) for x in sorted({v for v in vs if v})) + ")" if any(vs) else "")
                for spot, vs in cited[k].items()))
    return 1 if bad else 0


def lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def manuscript(path):
    ext = path.suffix.lower()
    if ext == ".docx":
        sys.path.insert(0, str(SHARED))
        import kit_doctext
        return [(b.where or b.section or "", b.text) for b in kit_doctext.blocks(path)]
    text = path.read_text(encoding="utf-8", errors="replace")
    return [(f"paragraph {i}", p.strip()) for i, p in enumerate(re.split(r"\n\s*\n", text), 1) if p.strip()]


def number(w):
    w = w.lower()
    if w.isdigit():
        return int(w)
    if "-" in w:
        a, _, b = w.partition("-")
        if a in WORDNUM and b in WORDNUM:
            return WORDNUM[a] + WORDNUM[b]
    return WORDNUM.get(w)


def bible_check(series, d, argv):
    argv = list(argv)
    save_it = "--write" in argv
    argv = [a for a in argv if a != "--write"]
    files = [pathlib.Path(os.path.expanduser(a)) for a in argv] or [pathlib.Path(p) for p in d.get("files", [])]
    if not files:
        raise Fail(f"kit-author bible {series} check FILE... (the manuscripts: .docx, .md, or .txt)")
    for f in files:
        if not f.is_file():
            raise Fail(f"no file {f}")
    if not d["entries"]:
        raise Fail(f"the {series} bible is empty: add its people and places first (kit-author bible {series} add ...)")
    d["files"] = [str(f) for f in files]
    write(bible_path(series), json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    known = {e["name"].lower(): e for e in d["entries"]}
    accepted = {n.lower() for e in d["entries"] for n in [e["name"]] + e.get("aliases", [])}
    english = set()
    try:                                                # an ordinary word close to a name isn't a misspelling of it
        english = {w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8", errors="ignore")}
    except OSError:
        pass
    variants, facts, ages, unknown = {}, [], {}, {}
    common = common_words()
    for f in files:
        for where, text in manuscript(f):
            loc = f"{f.name}, {where}" if where else f.name
            for m in re.finditer(r"(?<![\w'])([A-Z][a-z]{2,})(?![\w'])", text):
                w = m.group(1)
                lw = w.lower()
                if lw in accepted or w in common:
                    continue
                for e in d["entries"]:
                    n = e["name"].split()[0]
                    if len(n) < 4 or not n[0].isupper() or lw in english:
                        continue
                    dist = lev(lw, n.lower())
                    if 0 < dist <= (1 if len(n) <= 6 else 2) and abs(len(w) - len(n)) <= 2:
                        v = variants.setdefault((w, e["name"]), {"n": 0, "where": loc})
                        v["n"] += 1
                        break
                else:
                    before = text[max(0, m.start() - 2):m.start()]
                    if m.start() > 0 and not re.search(r"[.!?\"“]\s*$", before):
                        unknown[w] = unknown.get(w, 0) + 1
            for e in d["entries"]:
                names = [e["name"]] + e.get("aliases", [])
                nrx = "|".join(re.escape(n) for n in names)
                for key, val in e["facts"].items():
                    if key not in ATTRS:
                        continue
                    arx = ATTRS[key]
                    if key in ("eyes", "hair"):
                        pat = rf"(?:\b(?:{nrx})(?:'s|’s)\s+(?:\w+\s+)?({'|'.join(COLORS)})\s+{arx}|\b(?:{nrx})(?:'s|’s)\s+{arx}\s+(?:were|was)\s+({'|'.join(COLORS)}))"
                    else:
                        pat = rf"(?:\b(?:{nrx})(?:'s|’s)\s+{arx},?\s+([A-Z][a-z]+)|\b([A-Z][a-z]+),\s+(?:the\s+)?{arx}\s+of\s+(?:{nrx})\b)"
                    for fm in re.finditer(pat, text):
                        said = next(g for g in fm.groups() if g)
                        if said.lower() != val.lower().split()[0] and said.lower() not in val.lower():
                            facts.append((e["name"], key, val, said, loc))
                age_rx = rf"\b(?:{nrx})\b(?:,)?\s+(?:was|is|now|at|aged)\s+(?:only\s+|just\s+)?(\d{{1,3}}|[a-z]+(?:-[a-z]+)?)" \
                         rf"(?:\s+years?)?(?:\s+old)?|(\d{{1,3}}|[a-z]+(?:-[a-z]+)?)-year-old\s+(?:{nrx})\b"
                for am in re.finditer(age_rx, text, re.I):
                    raw = am.group(1) or am.group(2)
                    n = number(raw)
                    tail = text[am.end():am.end() + 12].lower()
                    if n is None or not (am.group(2) or "year" in am.group(0).lower() or tail.startswith((" year", ","))):
                        continue
                    ages.setdefault(e["name"], []).append((n, f, loc))
    lines = [f"# Consistency check: {series}", "",
             f"{len(files)} manuscript(s) against the bible's {len(d['entries'])} entries, {today():%d-%b-%Y}. "
             "Words only, no model: check each before you change anything.", ""]
    lines += ["## Spellings close to a name in the bible", ""]
    if variants:
        for (w, name), v in sorted(variants.items(), key=lambda x: -x[1]["n"]):
            lines.append(f"- \"{w}\" ({v['n']} time{'s' if v['n'] != 1 else ''}, first in {v['where']}) looks like "
                         f"{name}" + (f"; if it's meant, add it: kit-author bible {series} add \"{name}\" --alias {w}"))
    else:
        lines.append("- None.")
    lines += ["", "## Facts the text contradicts", ""]
    lines += [f"- {name}'s {key}: the bible says {val}; {where} says {said}" for name, key, val, said, where in facts] \
        or ["- None found."]
    lines += ["", "## Ages", ""]
    any_age = False
    for name, rows in sorted(ages.items()):
        e = known.get(name.lower())
        by_file = {}
        for n, f, loc in rows:
            by_file.setdefault(f, set()).add(n)          # the file itself: two folders can each have a draft.md (1.10.2)
        for f, vals in by_file.items():
            fname = f.name if sum(x.name == f.name for x in files) == 1 else f"{f.parent.name}/{f.name}"
            book_age = next((v for k, v in (e or {}).get("ages", {}).items() if k.lower() in fname.lower()), None)
            if len(vals) > 1:
                lines.append(f"- {name} in {fname}: the text gives {', '.join(str(v) for v in sorted(vals))}")
                any_age = True
            elif book_age is not None and book_age not in vals:
                lines.append(f"- {name} in {fname}: the text says {min(vals)}; the bible says {book_age}")
                any_age = True
        seq = [min(by_file[f]) for f in files if f in by_file]
        if len(seq) > 1 and any(b < a for a, b in zip(seq, seq[1:])):
            lines.append(f"- {name}: younger in a later manuscript ({' then '.join(str(x) for x in seq)}, in the order "
                         "the files were given)")
            any_age = True
    if not any_age:
        lines.append("- Nothing that disagrees.")
    common_unknown = sorted(((w, n) for w, n in unknown.items() if n >= 3), key=lambda x: -x[1])[:15]
    lines += ["", "## Names the text uses that the bible doesn't have", ""]
    lines += [f"- {w} ({n} times)" for w, n in common_unknown] or ["- None used three times or more."]
    report = "\n".join(lines) + "\n"
    print(report, end="")
    if save_it:
        f = BIBLES / slug(series) / f"check-{today().isoformat()}.md"
        write(f, report)
        print(f"Saved author/bible/{slug(series)}/{f.name}")
    return 0
