"""kit_designtrail: a design's own words, followed (1.10): one worked example through its revisions, and a field to its last user. Work content.

  kit-trace example add "NAME" --design FILE --input "TEXT" --expect "TEXT" --rests "WORDS, WORDS"
        keeps one made-up example with a design: what goes in, what should come out, and the words of the rules it rests on
  kit-trace example "NAME" --design FILE [--expect "TEXT" | --same]
        reads a later version: the rules the example rests on that changed. --expect gives the new answer, --same says it's still
        the old one; without either nothing is kept, and it only shows
  kit-trace example ["NAME"]              the examples, or one through every version
  kit-interface field NAME PATH [PATH ...] [--json]
        a retiring field's last user: followed from the interface through saved mappings into reports, queries, and sample payloads,
        with the consumers on record. PATH is a file or a folder.

  rests(units, words)        [(words, [sentences that hold them])]
  chain(names, mappings)     {field key: [(from, to, file)]}: every name a field goes by, and how it got it

Kit can't work out an example's answer: it says which rules moved, and you say what comes out now.
"""
import json
import pathlib
import re
import zipfile

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg
import kit_doctext as doc
import kit_lost

ADD = 'kit-trace example add "NAME" --design FILE --input "TEXT" --expect "TEXT" --rests "WORDS, WORDS"'
LATER = 'kit-trace example "NAME" --design FILE [--expect "TEXT" | --same]'


def rests(units, words):
    return [(w, [" ".join(s.split()) for _at, s in units if doc.has_phrase(doc.norm(s), doc.norm(w))]) for w in words]


def _read(path):
    import kit_archextras
    p = pathlib.Path(path).expanduser()
    blocks = ad.read(p)
    m = None
    for m in ad.VER.finditer(p.stem):
        pass
    v = m.group(1).replace("_", ".") if m else next((kit_archextras.version_in(b.text) for b in blocks[:20] if kit_archextras.version_in(b.text)), "")
    label = f"version {v}" if v else p.name
    return label, list(kg.units(blocks))


def _moved(old, new):
    """[(words, before, after)] where the sentences a rule's words are in aren't the same."""
    was = {w: s for w, s in old}
    return [(w, was.get(w, []), s) for w, s in new if [doc.norm(x) for x in was.get(w, [])] != [doc.norm(x) for x in s]]


def _say_moved(moved):
    for w, a, b in moved:
        print(f"  \"{w}\"" + ("" if a and b else " is no longer in the design" if a else " is new in the design"))
        for s in [s for s in a if s not in b][:3]:
            print(f"    was: \"{kd.clip(s, 170)}\"")
        for s in [s for s in b if s not in a][:3]:
            print(f"    now: \"{kd.clip(s, 170)}\"")


def cmd_example(argv):
    import kit_undo
    argv = list(argv)
    path, prog = ad.store("examples"), "kit-trace"
    if argv[:1] == ["add"]:
        argv.pop(0)
        design, given, out, on = (desk.opt(argv, k) for k in ("--design", "--input", "--expect", "--rests"))
        name = " ".join(argv).strip()
        if not all((name, design, given, out, on)) or name.startswith("--"):
            raise desk.Fail(ADD)
        desk.no_secret(given, out)
        words = [" ".join(w.split()) for w in on.split(",") if w.strip()]
        label, units = _read(design)
        got = rests(units, words)
        miss = [w for w, s in got if not s]
        if miss:
            raise desk.Fail(f"{label} doesn't hold these words, so the example can't rest on them: {', '.join(miss)}")
        d = desk.load(path, prog, {"rows": []}, True)
        if any(r["name"].lower() == name.lower() for r in d["rows"]):
            raise desk.Fail(f"there is an example {name!r} already: {LATER}")
        d["rows"].append({"id": desk.new_id(d), "name": name[:100], "input": given[:1000], "versions": [{"label": label, "file": pathlib.Path(design).name, "on": kd.today().isoformat(), "expect": out[:1000], "rests": [[w, s] for w, s in got]}]})
        desk.save(path, d, prog)
        print(f"{name}: kept with {label}, resting on {desk.plural(sum(len(s) for _w, s in got), 'sentence')}. Made-up values only: it's kept as you typed it.")
        return 0
    design, out, same = desk.opt(argv, "--design"), desk.opt(argv, "--expect"), desk.flag(argv, "--same")
    name = " ".join(argv).strip()
    if any(a.startswith("--") for a in argv) or (out or same) and not design or out and same or design and not name:
        raise desk.Fail(f"{LATER} | {ADD}")
    keep = bool(out or same)
    if not keep:
        kit_undo.none("it only reads")
    d = desk.load(path, prog, {"rows": []}, keep)
    if not name:
        for r in d["rows"]:
            v = r["versions"][-1]
            print(f"{r['name']}: {kd.clip(r['input'], 60)} gives {kd.clip(v['expect'], 60)} ({v['label']}, {desk.plural(len(r['versions']), 'version')})")
        if not d["rows"]:
            print(f"No example is kept with a design yet: {ADD}")
        return 0
    x = desk.find(d["rows"], name, "example")
    if not design:
        print(f"{x['name']}\nIn: {x['input']}")
        for i, v in enumerate(x["versions"]):
            was = x["versions"][i - 1]["expect"] if i else ""
            print(f"{v['label']} ({v['file']}, {kd.fmt(desk.day_of(v['on']))}): {v['expect']}" + (" (the same)" if i and was == v["expect"] else ""))
            if i:
                _say_moved(_moved(x["versions"][i - 1]["rests"], v["rests"]))
        return 0
    label, units = _read(design)
    last = x["versions"][-1]
    now = rests(units, [w for w, _s in last["rests"]])
    moved = _moved(last["rests"], now)
    print(f"{x['name']}, {last['label']} to {label}\nIn: {x['input']}\nIt gave: {last['expect']}")
    print(f"The rules it rests on that changed ({len(moved)}):" if moved else "None of the sentences it rests on changed. A rule added elsewhere could still change the answer.")
    _say_moved(moved)
    if keep:
        if out:
            desk.no_secret(out)
        x["versions"].append({"label": label, "file": pathlib.Path(design).name, "on": kd.today().isoformat(), "expect": (out or last["expect"])[:1000], "rests": [[w, s] for w, s in now]})
        desk.save(path, d, prog)
        print(f"Kept: it gives {x['versions'][-1]['expect']}" + (", as before." if x["versions"][-1]["expect"] == last["expect"] else "."))
        return 0
    if moved:
        print("Work it through again, then --expect \"WHAT COMES OUT NOW\", or --same.")
    return 1 if moved else 0


# ------------------------------------------------------------------ a retiring field's last user
COMMON = set("id name type date status code value total amount number key state note notes description title count".split())
SKIPS = {".git", "node_modules", "__pycache__", "archive"}


def leaf(name):
    return re.sub(r"[^a-z0-9]", "", re.split(r"[./]", re.sub(r"\[\d*\]", "", str(name)).strip("./ "))[-1].lower())


def chain(name, maps):
    got, todo = {leaf(name): []}, [leaf(name)]
    while todo:
        k = todo.pop(0)
        for f, rows in maps:
            for r in rows:
                for src in r["from"]:
                    for dst in r["to"] if leaf(src) == k else []:
                        if leaf(dst) and leaf(dst) not in got:
                            got[leaf(dst)] = got[k] + [(src, dst, f.name)]
                            todo.append(leaf(dst))
    return got


def _files(paths):
    out = []
    for a in paths:
        p = pathlib.Path(a).expanduser()
        if p.is_dir():
            out += [f for f in sorted(p.rglob("*")) if f.is_file() and not f.name.startswith((".", "~$")) and not SKIPS & {x.lower() for x in f.relative_to(p).parts[:-1]}]
        elif p.is_file():
            out.append(p)
        else:
            raise desk.Fail(f"no file or folder {a}")
    return list(dict.fromkeys(out))


def _rx(word):
    """The name as it might be written: order_total, orderTotal, OrderTotal, "order total"."""
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", re.split(r"[./]", word.strip("./ "))[-1])
    return re.compile(r"(?i)(?<![A-Za-z0-9])" + r"[\s_-]?".join(re.escape(p) for p in parts) + r"(?![A-Za-z0-9])") if parts else None


def cmd_field(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    if len(argv) < 2 or any(a.startswith("--") for a in argv) or not leaf(argv[0]):
        raise desk.Fail("kit-interface field NAME PATH [PATH ...] [--json]")
    name, files, maps, unread = argv[0], _files(argv[1:]), [], []
    for f in files:
        if f.suffix.lower() in (".csv", ".tsv", ".docx", ".md"):
            try:
                maps.append((f, kit_lost.mapping(f)))
            except desk.Fail:
                continue                                  # not a mapping: it's read below as what it is
    names = chain(name, maps)
    shown = {leaf(name): name, **{leaf(dst): dst for hops in names.values() for _s, dst, _f in hops}}
    rxs, mapped, users, stars = {k: _rx(shown[k]) for k in names}, {f for f, _r in maps}, [], []
    for f, rows in maps:
        for r in rows:
            for src in r["from"]:
                if leaf(src) in names:
                    users.append({"file": f, "kind": "mapping", "as": src, "what": "goes to " + ", ".join(r["to"]) if r["to"] else "is dropped here"})
    for f in files:
        end = f.suffix.lower()
        if f in mapped:
            continue
        try:
            if end in (".json", ".csv", ".tsv"):
                good, _bad = kit_lost.samples(f)
                for k in names:
                    hit = [[v for key, vals in rec.items() if any(leaf(part) == k for part in str(key).split(".")) for v in vals] for _i, rec in good]
                    n, full = sum(1 for h in hit if h), sum(1 for h in hit if any(str(v).strip() for v in h))
                    if n:
                        users.append({"file": f, "kind": "sample", "as": shown[k], "what": f"in {n} of {desk.plural(len(good), 'record')}, with a value in {full}"})
            elif end == ".xlsx":
                import kit_libtext
                got = kit_libtext.text_xlsx(f)
                for cell in got if isinstance(got, list) else got.splitlines():
                    k = next((k for k in names if rxs[k] and rxs[k].search(cell)), None)
                    if k:
                        users.append({"file": f, "kind": "document", "as": shown[k], "what": f"a cell: \"{kd.clip(' '.join(cell.split()), 120)}\""})
            elif end in ad.READS:
                for b in ad.read(f):
                    text = " | ".join(b.cells) if b.cells else b.text
                    k = next((k for k in names if rxs[k] and rxs[k].search(text)), None)
                    if k:
                        users.append({"file": f, "kind": "document", "as": shown[k], "what": f"{b.where}: \"{kd.clip(' '.join(text.split()), 120)}\""})
            else:                                         # a query, a report's own file, a script: anything that's written as words
                text = f.read_text(encoding="utf-8", errors="strict")
                if "\0" in text:
                    raise ValueError
                for n, ln in enumerate(text.splitlines(), 1):
                    if re.search(r"(?i)\bselect\s+(?:\w+\.)?\*", ln):
                        stars.append(f"{f.name}, line {n}")
                    k = next((k for k in names if rxs[k] and rxs[k].search(ln)), None)
                    if k:
                        note = " (a comment)" if re.match(r"\s*(?:--|//|#|/\*|\*|<!--)", ln) else ""
                        users.append({"file": f, "kind": "query or report", "as": shown[k], "what": f"line {n}{note}: \"{kd.clip(' '.join(ln.split()), 120)}\""})
        except (desk.Fail, OSError, ValueError, zipfile.BadZipFile, KeyError) as e:
            why = str(e) if isinstance(e, desk.Fail) else (e.strerror or "it can't be opened") if isinstance(e, OSError) else "not plain text" if end not in ad.READS + (".json", ".csv", ".tsv", ".xlsx") \
                else "it doesn't read as what its name says"
            unread.append(f"{f.name} ({why})")
    try:
        held = desk.load(ad.store("consumers"), "kit-interface", {"rows": []})["rows"]
    except desk.Fail:
        held = []                                         # no library yet
    record = [{"who": r["who"], "of": r["of"]} for r in held if any(leaf(u) in names for u in r["uses"])]
    quiet = [f"{r['who']} ({r['of']})" for r in held if not r["uses"]]
    if as_json:
        print(json.dumps({"field": name, "names": {shown[k]: [list(h) for h in hops] for k, hops in names.items()}, "users": [dict(u, file=str(u["file"])) for u in users], "consumers": record, "every_column": stars, "not_read": unread}, indent=1, ensure_ascii=False))
        return 1 if users or record else 0
    print(f"{name}, in {desk.plural(len(files), 'file')}")
    for k, hops in names.items():
        if hops:
            print(f"  goes on as {shown[k]}: " + ", then ".join(f"{a} to {b} ({f})" for a, b, f in hops))
    for kind, head in (("mapping", "Saved mappings"), ("query or report", "Queries and reports"), ("document", "Documents"), ("sample", "Sample payloads")):
        got = [u for u in users if u["kind"] == kind]
        if got:
            print(f"{head} ({len(got)}):")
            for u in got[:20]:
                print(f"  {u['file'].name}" + (f" as {u['as']}" if leaf(u["as"]) != leaf(name) else "") + f", {u['what']}")
            if len(got) > 20:
                print(f"  and {len(got) - 20} more (--json has them all)")
    if record:
        print("On record as using it: " + ", ".join(f"{r['who']} ({r['of']})" for r in record))
    if not users and not record:
        print("  Nothing in them names it.")
    if stars:
        print(f"These take every column, so they may use it without naming it: {', '.join(stars[:6])}")
    if quiet:
        print(f"On record with no fields listed, so ask: {', '.join(quiet[:6])}")
    if any(k in COMMON for k in names):
        print("One of those names is a common one, so some of these may be another record's field.")
    if unread:
        print(f"Not read: {', '.join(unread[:6])}" + (f" and {len(unread) - 6} more" if len(unread) > 6 else ""))
    print("Only the files given were read. A reader outside them, or one that takes it by its place in the record, isn't seen: check the interface's own logs before it goes.")
    return 1 if users or record else 0
