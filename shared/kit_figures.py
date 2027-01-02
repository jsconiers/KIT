"""kit_figures: where each figure in a document came from (1.9.6), for kit-facts source.

  figures(text)              [{"n", "said", "words", "line", "near"}]: amounts, percentages, and counts with a unit, each with the words beside it
  trace(rows, sources)       each one's "state": same (a source has that figure beside the same words, with the newest such source named),
                             newer (a later source has another figure beside them), cited (the document says where it's from), or none

A source's day is the one in its name, else its first date, else the file's own. It goes by words and figures, so "none" means look,
not wrong. Dates, versions, section numbers, and years are left out. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re

UNIT = r"%|percent|servers?|users?|customers?|hours?|minutes?|days?|weeks?|months?|years?|GB|TB|PB|MB|Mbps|Gbps|TPS|ms|seconds?|nodes?|sites?|regions?|applications?|databases?|people|staff|requests?|transactions?|VMs?|cores?|incidents?|tickets?|teams?"
FIG = re.compile(rf"(?<![\w.$/-])(?P<cur>[$\u20ac\u00a3])\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s?(?P<k>k|m|bn|million|billion|thousand)?\b|(?<![\w.$/-])(?P<b>\d[\d,]*(?:\.\d+)?)\s?(?P<u>{UNIT})(?![\w-])", re.I)
CITED = re.compile(r"(?i)\((?:source|from|per|see)[: ]|\bsource:|\baccording to\b|\bas of\b|\[\d{1,2}\]")
STOP = set("the a an and or of to in on at for with from by as is was were be been are it its this that these those we our their they has have had will would can could about over under more less than per each "
           "all any some into out up down not no yes year month week day percent total number figure".split())
TIMES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
DATE = re.compile(r"(20\d\d)-(\d\d)-(\d\d)|\b(\d{1,2})[- ](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[- ,]+(20\d\d)", re.I)
MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def day_in(text):
    m = DATE.search(text or "")
    try:
        return None if not m else dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m.group(1) else dt.date(int(m.group(6)), MON.index(m.group(5).lower()[:3]) + 1, int(m.group(4)))
    except ValueError:
        return None


def words(s):
    return {w[:7] for w in re.findall(r"[a-z][a-z-]{2,}", FIG.sub(" ", s).lower()) if w not in STOP}


def unit(u):
    u = (u or "").lower()
    return "%" if u in ("%", "percent") else re.sub(r"s$", "", u) if len(u) > 2 else u


def figures(text):
    out = []
    for n, ln in enumerate(text.splitlines(), 1):
        if ln.lstrip().startswith("#"):
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", ln):
            for m in FIG.finditer(s):
                v = float((m.group("a") or m.group("b")).replace(",", "")) * TIMES.get((m.group("k") or "").lower(), 1)
                a, z = max(0, m.start() - 70), m.end() + 70
                out.append({"n": v, "unit": m.group("cur") or unit(m.group("u")), "said": m.group(0).strip(), "words": words(s[a:z]), "line": n, "near": " ".join(s.split())[:160], "cited": bool(CITED.search(s))})
    return out


def source(path, text):
    p = pathlib.Path(path)
    d = day_in(p.name) or day_in("\n".join(text.splitlines()[:12])) or dt.date.fromtimestamp(p.stat().st_mtime)
    return {"name": p.name, "day": d, "figures": figures(text)}


def trace(rows, sources):
    out = []
    for r in rows:
        same, other = [], []
        for s in sources:
            for f in s["figures"]:
                if f["unit"] != r["unit"]:
                    continue
                shared = len(f["words"] & r["words"])
                if shared < 2 or shared * 2 < min(len(f["words"]), len(r["words"]), 6):
                    continue
                (same if abs(f["n"] - r["n"]) <= abs(r["n"]) * .005 else other).append((s["day"], shared, s, f))
        got = dict(r, state="none", source=None, other=None)
        if same:
            day, _k, s, f = max(same, key=lambda x: (x[0], x[1]))
            got.update(state="same", source=(s["name"], day, f["line"]))
            later = [x for x in other if x[0] > day and x[1] >= max(k for _d, k, _s, _f in same)]
            if later:
                day2, _k, s2, f2 = max(later, key=lambda x: (x[0], x[1]))
                got.update(state="newer", other=(s2["name"], day2, f2["said"]))
        elif r["cited"]:
            got["state"] = "cited"
        elif other:
            day2, _k, s2, f2 = max(other, key=lambda x: (x[1], x[0]))
            got["other"] = (s2["name"], day2, f2["said"])
        out.append(got)
    return out


def table_text(text):
    """A CSV file's rows as lines of text, each cell whole (1.9.7). Every comma used to be read as the end of a cell, so "1,200 users"
    inside quotation marks became 1 and 200 users, and a right figure was reported as wrong. Commas, semicolons, or tabs between cells."""
    import csv
    import io
    first = text[:4000]
    try:
        by = csv.Sniffer().sniff(first, delimiters=",;\t|").delimiter
    except csv.Error:
        by = max(",;\t", key=first.count) if first else ","
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=by))
    except csv.Error:
        return text
    return "\n".join(" | ".join(c.strip() for c in r) for r in rows) + "\n"


MOST = 400                       # documents read from one folder


def under(folder, kinds):
    """The documents in FOLDER. A folder above Kit's own closed ones (your home folder, say) used to bring care notes and feedback in
    as sources (1.9.12): they're left out, unless FOLDER is one of them or in one."""
    import kit_closed
    doors = [] if kit_closed.folder_of(folder, "chat") else [d for _f, d in kit_closed._doors("chat", None)]
    out = []
    for base, dirs, files in os.walk(str(folder)):
        dirs[:] = sorted(d for d in dirs if kit_closed._fold(os.path.realpath(os.path.join(base, d))) not in doors)
        out += [pathlib.Path(base) / f for f in files if pathlib.Path(f).suffix.lower() in kinds and not f.startswith((".", "~$"))]
    return sorted(out)


def _changed(p):
    try:
        return p.stat().st_mtime
    except OSError:
        return 0


def cmd(argv):
    """kit-facts source DOC [--in FILE|FOLDER]... [--all]"""
    import kit_daily as kd
    import kit_desk as desk
    import kit_doctext
    import kit_undo
    kit_undo.none("it only reads")
    places, every = desk.many(argv, "--in"), desk.flag(argv, "--all")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail("kit-facts source DOC [--in FILE|FOLDER]... [--all]")
    doc = pathlib.Path(argv[0]).expanduser().resolve()
    if not doc.is_file():
        raise desk.Fail(f"no file {argv[0]}")
    kinds = (".md", ".txt", ".csv", ".docx", ".xlsx", ".pptx", ".pdf")
    files, left = [], 0
    for p in [pathlib.Path(x).expanduser().resolve() for x in places] or [doc.parent]:
        if not p.exists():
            raise desk.Fail(f"nothing at {p}")
        found = [p] if p.is_file() else under(p, kinds)
        if len(found) > MOST:                                 # the newest ones, and it says so (1.10.2)
            left += len(found) - MOST
            found = sorted(sorted(found, key=_changed, reverse=True)[:MOST])
        files += found

    def read(p):
        try:
            return "\n".join(b.text for b in kit_doctext.blocks(p)) if p.suffix.lower() not in (".md", ".txt", ".csv") else table_text(p.read_text(encoding="utf-8-sig", errors="replace")) if p.suffix.lower() == ".csv" \
                else p.read_text(encoding="utf-8-sig", errors="replace")
        except (OSError, ValueError, KeyError, SystemExit, kit_doctext.Stop):
            return ""
    rows = figures(read(doc))
    if not rows:
        print(f"{doc.name}: no amounts, percentages, or counted things found.")
        return 0
    srcs = [source(p, t) for p in dict.fromkeys(files) if p != doc for t in [read(p)] if t]
    got = trace(rows, srcs)
    n = {s: [r for r in got if r["state"] == s] for s in ("newer", "none", "cited", "same")}
    print(f"{doc.name}: {desk.plural(len(got), 'figure')} against {desk.plural(len(srcs), 'source')}. A newer one: {len(n['newer'])}. No source found: {len(n['none'])}. Cited in the text: {len(n['cited'])}. Traced: {len(n['same'])}.")
    for r in n["newer"]:
        print(f"  line {r['line']}: {r['said']} is from {r['source'][0]} ({kd.fmt(r['source'][1])}); {r['other'][0]} ({kd.fmt(r['other'][1])}) says {r['other'][2]}\n      {r['near']}")
    for r in n["none"][:None if every else 25]:
        print(f"  line {r['line']}: {r['said']} has no source here" + (f"; {r['other'][0]} says {r['other'][2]}" if r["other"] else "") + f"\n      {r['near']}")
    if len(n["none"]) > 25 and not every:
        print(f"  and {len(n['none']) - 25} more (--all)")
    if every:
        for r in n["same"]:
            print(f"  line {r['line']}: {r['said']}, {r['source'][0]} line {r['source'][2]} ({kd.fmt(r['source'][1])})")
    if left:
        print(f"{desk.plural(left, 'older document')} {'was' if left == 1 else 'were'} not read: a folder's newest {MOST} are. Name a smaller folder, or the file, with --in.")
    print("It matches words and figures, so read a line before you change it.")
    return 1 if n["newer"] or n["none"] else 0
