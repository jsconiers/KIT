"""kit_archdocs: decisions, assumptions, estimates, and review findings against your documents (1.9.2). Work content: its records
are in the library's operations/ folder, never in Kit's. Read-only on every document.

  docs(root)                    [(project, path)]: the newest version of each document in the library
  cmd_superseded(argv)          kit-revisit superseded: a draft that still treats a replaced decision as binding
  cmd_assumptions(argv)         kit-revisit assumptions: what the plans rest on, who owns it, and when its evidence runs out
  cmd_interest(argv)            kit-techdebt interest: what each debt costs while it stands
  cmd_estimates(argv)           kit-roadmap estimates: why an estimate changed
  cmd_forecast(argv)            kit-comments forecast: the questions reviewers will likely ask about a draft
  cmd_calibrate(argv)           kit-reportcard calibrate: which kinds of finding you accept, and a severity to match
  cmd_standards(argv)           kit-lifecycle standards: what cites a version that moved
  cmd_assume(argv)              kit-precedent assume: which documents assume an RTO of 24 hours?
  cmd_waivers(argv)             kit-exceptions forecast: the exceptions a design will likely need
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc
import kit_promises as kp
import kit_mdtable

SKIP = {"archive", "old", "superseded", "scratch", ".git", "node_modules", "reviews", "red-team", "threat-model", "standards", "feedback"}
VER = re.compile(r"(?i)[ _-]*\bv(?:ersion)?[ ._]?(\d+(?:[._]\d+)*)\b")
READS = (".docx", ".md", ".pdf", ".pptx", ".txt")


def root():
    r = kd.library_root()
    if not r or not pathlib.Path(r).is_dir():
        raise desk.Fail("no library root yet (memory/context/library.md)")
    return pathlib.Path(r)


def store(name):
    return root() / "operations" / f"{name}.json"


def rel(p):
    try:
        return pathlib.Path(p).relative_to(root()).as_posix()
    except ValueError:
        return pathlib.Path(p).name


def docs(base=None, project=None):
    base, best = base or root(), {}
    top = base / "artifacts"
    for pr in sorted(x for x in top.iterdir() if x.is_dir() and not x.name.startswith(".")) if top.is_dir() else []:
        if project and pr.name.lower() != project.lower():
            continue
        for f in sorted(pr.rglob("*")):
            parts = {x.lower() for x in f.relative_to(pr).parts[:-1]}
            if not f.is_file() or f.suffix.lower() not in READS or f.name.startswith(("~$", ".")) or parts & SKIP or re.match(r"(?i)(?:review-decisions|feedback-v|comments\.md|readme)", f.name):
                continue
            m = None
            for m in VER.finditer(f.stem):
                pass
            ver = tuple(int(x) for x in re.split(r"[._]", m.group(1))) if m else ()
            key = (pr.name, re.sub(r"\W+", " ", VER.sub("", f.stem)).strip().lower())
            if key not in best or (ver, f.stat().st_mtime) > best[key][0]:
                best[key] = ((ver, f.stat().st_mtime), f)
    return [(k[0], v[1]) for k, v in sorted(best.items())]


def read(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        return doc.blocks(p)
    except Exception as e:  # noqa: BLE001 - one unreadable document is said, not fatal to a whole-library look
        raise desk.Fail(f"can't read {p.name} ({type(e).__name__}: {str(e)[:80]})")


def each(project=None, quiet=False):
    """(project, path, blocks) for every document that can be read; the others are named."""
    for pr, f in docs(project=project):
        try:
            yield pr, f, read(f)
        except desk.Fail as e:
            if not quiet:
                print(f"({e})")


# ------------------------------------------------------------------ superseded decisions (22)
ADR = re.compile(r"(?i)\bADR[- ]?(\d{1,5})\b")


def adr(n):
    return f"ADR-{int(n):04d}"


# A status on its own line; a blank table cell is a blank status, never the next row's label (1.10)
STATUS = re.compile(r"(?im)^[^\w\n]*status[^\w\n]+(\w[^\n|]*)")
STATUS_NEXT = re.compile(r"(?im)^(?:#+[ \t]*|[*_]+)?status[ \t:*_]*\n\s*(?![#|]|[^\n|]{0,40}:)[^\w\n]*(\w[^\n|]*)")          # "## Status", and the words under it


def decisions(d=None):
    """{"ADR-0012": {"title", "file", "by": the one that replaced it or "", "replaces": [...], "status"}}."""
    d = pathlib.Path(d) if d else root() / "decisions"
    out = {}
    for f in sorted(d.rglob("ADR-*.md")) if d.is_dir() else []:
        m = re.match(r"(?i)ADR-?(\d{1,5})", f.name)
        if not m:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        title = next((re.sub(r"^#+\s*", "", x).strip() for x in text.splitlines() if x.startswith("#")), f.stem)
        st = STATUS.search(text) or STATUS_NEXT.search(text)
        by = re.search(r"(?i)\b(?:superseded|replaced)\s+by\W{0,4}(?:\[)?ADR[- ]?(\d{1,5})", text)
        reps = [adr(x) for m2 in re.finditer(r"(?i)\b(?:supersedes|replaces)\W{0,4}((?:\[?ADR[- ]?\d{1,5}[^\n.;]{0,3}(?:,|and)?\s*)+)", text) for x in re.findall(r"(?i)ADR[- ]?(\d{1,5})", m2.group(1))]
        out[adr(m.group(1))] = {"title": title[:90], "file": f, "by": adr(by.group(1)) if by else "", "replaces": reps, "status": (st.group(1).strip(" *_") if st else "")}
    for a, r in out.items():
        for old in r["replaces"]:
            if old in out and not out[old]["by"]:
                out[old]["by"], out[old]["one_sided"] = a, True
    return out


def final(ds, a):
    seen = [a]
    while ds.get(a, {}).get("by") and ds[a]["by"] not in seen:
        a = ds[a]["by"]
        seen.append(a)
    return a, len(seen) > 1 and bool(ds.get(a, {}).get("by"))


def cmd_superseded(argv):
    ds = decisions()
    if not ds:
        raise desk.Fail("no ADR files in the library's decisions folder")
    old = {a: final(ds, a)[0] for a, r in ds.items() if r["by"]}
    if not argv:
        for a in sorted(old):
            now, loop = final(ds, a)
            print(f"{a} ({ds[a]['title']}) is replaced by {now}" + (f" ({ds[now]['title']})" if now in ds else ", which isn't in the folder") + ("; the chain goes in a circle" if loop else "")
                  + (f"; {a} itself doesn't say so" if ds[a].get("one_sided") else ""))
        print(f"{desk.plural(len(old), 'decision')} of {len(ds)} replaced. kit-revisit superseded DOCUMENT checks a draft against them." if old else f"None of the {len(ds)} decisions says it's been replaced.")
        return 0
    files = [pathlib.Path(a).expanduser() for a in argv] if argv != ["--library"] else [f for _p, f in docs()]
    bad = 0
    for f in files:
        blocks = read(f)
        for b in blocks:
            for m in ADR.finditer(b.text):
                a = adr(m.group(1))
                if a not in old:
                    if a not in ds and argv != ["--library"]:
                        print(f"{f.name}, {b.where}: {a} isn't in the decisions folder")
                    continue
                near = b.text[max(0, m.start() - 90):m.end() + 90]
                if re.search(r"(?i)\b(?:supersed\w+|replaced|former|previous(?:ly)?|no longer|withdrawn|history)\b", near) or old[a] in [adr(x) for x in ADR.findall(b.text)]:
                    continue
                bad += 1
                print(f"{f.name}, {b.where}: treats {a} as in force; it's replaced by {old[a]}" + (f" ({ds[old[a]]['title']})" if old[a] in ds else "") + f"\n    \"{kd.clip(near, 150)}\"")
    print(f"{desk.plural(len(files), 'document')} read; {desk.plural(bad, 'place')} to fix." if bad else f"{desk.plural(len(files), 'document')} read; none leans on a replaced decision.")
    return 1 if bad else 0


# ------------------------------------------------------------------ assumptions (23)
def cmd_assumptions(argv):
    path, prog = store("assumptions"), "kit-revisit"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("add", "renew", "scan", "drop", "due") else "list"
    if sub == "add":
        own, ev, on, exp, use = (desk.opt(argv, "--owner"), desk.opt(argv, "--evidence", ""), desk.opt(argv, "--on"), desk.opt(argv, "--expires", "6m"), desk.many(argv, "--in"))
        text = " ".join(argv).strip()
        if not text or not own:
            raise desk.Fail(f'{prog} assumptions add "WHAT YOU ASSUME" --owner ROLE [--evidence TEXT --on DATE] [--expires 6m] [--in "IA atlas 3.2"]...')
        d = desk.load(path, prog, {"rows": []}, True)
        when = desk.day_of(on, past=True) if on else kd.today()
        d["rows"].append({"id": desk.new_id(d), "what": text[:300], "owner": own[:60], "evidence": ev[:300], "on": when.isoformat(), "expires": kp.ahead(exp, when).isoformat(),
                          "in": [x[:120] for x in use]})
        desk.save(path, d, prog)
        print(f"{d['rows'][-1]['id']}. {text}: {own}, good until {kd.fmt(dt.date.fromisoformat(d['rows'][-1]['expires']))}" + ("." if ev else ". No evidence given."))
        return 0
    if sub in ("renew", "drop"):
        ev, exp, on = desk.opt(argv, "--evidence"), desk.opt(argv, "--expires", "6m"), desk.opt(argv, "--on")
        d = desk.load(path, prog, {"rows": []}, True)
        x = desk.find(d["rows"], " ".join(argv), "assumption", "what")
        if sub == "drop":
            d["rows"].remove(x)
        else:
            if not ev:
                raise desk.Fail("--evidence: what shows it still holds?")
            when = desk.day_of(on, past=True) if on else kd.today()
            x.update(evidence=ev[:300], on=when.isoformat(), expires=kp.ahead(exp, when).isoformat())
        desk.save(path, d, prog)
        print(f"{'Dropped' if sub == 'drop' else 'Renewed'}: {x['what']}" + ("" if sub == "drop" else f", good until {kd.fmt(dt.date.fromisoformat(x['expires']))}."))
        return 0
    if sub == "scan":
        if len(argv) != 1:
            raise desk.Fail(f"{prog} assumptions scan DOCUMENT")
        have = [kp.words(r["what"]) for r in desk.load(path, prog, {"rows": []})["rows"]]
        got = [(b.where, " ".join(b.text.split())) for b in read(argv[0]) if b.kind in ("para", "row", "cell") and (re.search(r"(?i)assumption", b.section or "") and len(b.text.split()) > 4
                                                                                                                or re.search(r"(?i)\b(?:we assume|it is assumed|assumes? that|assuming)\b", b.text))]
        new = [(w, t) for w, t in dict.fromkeys(got) if not any(len(kp.words(t) & h) >= max(min(2, len(h)), .6 * min(len(h), len(kp.words(t)))) for h in have if h)]
        for w, t in new:
            print(f"  {w}: {kd.clip(t, 160)}")
        print(f"{desk.plural(len(got), 'assumption')} in {pathlib.Path(argv[0]).name}, {len(new)} not in the register." + (f' Add one: {prog} assumptions add "..." --owner ROLE --in "{pathlib.Path(argv[0]).stem}"' if new else ""))
        return 1 if new else 0
    days, brief = desk.number(desk.opt(argv, "--days", "30"), "--days", 0, 1000, True), desk.flag(argv, "--brief")
    desk.done(argv, f"{prog} assumptions [due] [--days 30]")
    if brief and not kd.library_root():
        return 0
    rows, t = sorted(desk.load(path, prog, {"rows": []})["rows"], key=lambda r: r["expires"]), kd.today()
    soon = [r for r in rows if dt.date.fromisoformat(r["expires"]) <= t + dt.timedelta(days=days)]
    if brief:
        if soon:
            print("Assumptions to check [work]\n" + "\n".join(f"- [work] {kd.clip(r['what'], 90)} ({r['owner']}, {kd.fmt(dt.date.fromisoformat(r['expires']))})" for r in soon[:6]))
        return 0
    for r in soon if sub == "due" else rows:
        e = dt.date.fromisoformat(r["expires"])
        print(f"{r['id']}. {r['what']}\n     {r['owner']}; " + (f"evidence of {kd.fmt(dt.date.fromisoformat(r['on']))}: {r['evidence']}" if r["evidence"] else "no evidence") + f"; {'EXPIRED' if e < t else 'good until'} {kd.fmt(e)}")
        if r in soon and r["in"]:
            print("     rests on it: " + "; ".join(r["in"]))
    if not (soon if sub == "due" else rows):
        print("Nothing due." if rows else f'No assumptions written down: {prog} assumptions add "..." --owner ROLE, or {prog} assumptions scan DOCUMENT')
    return 1 if sub == "due" and soon else 0


# ------------------------------------------------------------------ debt interest (25)
def cmd_interest(argv):
    import importlib.machinery
    import importlib.util
    p = str(pathlib.Path(__file__).resolve().parent / "bin" / "kit-techdebt")
    spec = importlib.util.spec_from_loader("kit_techdebt", importlib.machinery.SourceFileLoader("kit_techdebt", p))
    td = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(td)
    path, prog = store("debt-interest"), "kit-techdebt"
    recs = td.load(td.register_path(None))[2]
    if argv[:1] == ["note"]:
        argv = argv[1:]
        hrs, cost, on, ref = desk.number(desk.opt(argv, "--hours", "0"), "--hours", 0, 10000), desk.number(desk.opt(argv, "--cost", "0"), "--cost"), desk.opt(argv, "--on"), desk.opt(argv, "--ref", "")
        if len(argv) < 2 or not (hrs or cost):
            raise desk.Fail(f'{prog} interest note TD-001 "WHAT IT COST YOU" --hours N [--cost N] [--on DATE] [--ref INC-123]')
        r = td.find(recs, argv[0])
        d = desk.load(path, prog, {"rate": 0, "rows": []}, True)
        d["rows"].append({"id": r["id"].upper(), "what": " ".join(argv[1:])[:200], "hours": hrs, "cost": cost, "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(), "ref": ref[:40]})
        desk.save(path, d, prog)
        print(f"{r['id']}: {hrs:g} hours" + (f" and ${cost:,.0f}" if cost else "") + " noted.")
        return 0
    if argv[:1] == ["rate"]:
        d = desk.load(path, prog, {"rate": 0, "rows": []}, True)
        d["rate"] = desk.number(argv[1] if len(argv) == 2 else "", "the rate (dollars an hour)", 0, 10000)
        desk.save(path, d, prog)
        print(f"An hour counts as ${d['rate']:,.0f}.")
        return 0
    months = desk.number(desk.opt(argv, "--months", "12"), "--months", 1, 120, True)
    desk.done(argv, f"{prog} interest [--months 12] | interest note ... | interest rate N")
    d, since = desk.load(path, prog, {"rate": 0, "rows": []}), (kd.today() - dt.timedelta(days=round(months * 30.44))).isoformat()
    live = {r["id"].upper(): r for r in recs if r["status_n"] in ("open", "planned", "in progress", "accepted")}
    rows = []
    for i, r in live.items():
        got = [x for x in d["rows"] if x["id"] == i and x["on"] >= since]
        if got:
            first = min(dt.date.fromisoformat(x["on"]) for x in got)
            span = max(1.0, min(months, (kd.today() - first).days / 30.44))
            h, c = sum(x["hours"] for x in got), sum(x["cost"] for x in got)
            rows.append((((h * d["rate"] + c) / span, h / span), i, r, h, c, got, span))
    rows.sort(key=lambda x: (-x[0][0], -x[0][1], x[1]))
    if not rows:
        print(f'No running costs noted in the last {months} months: {prog} interest note TD-001 "restarted it by hand" --hours 2')
        return 0
    print(f"What the debt costs while it stands, the last {months} months, the dearest first:")
    for (m, hm), i, r, h, c, got, span in rows:
        print(f"  {i} {kd.clip(r['item'], 60)}: " + (f"${m:,.0f} a month" if d["rate"] or c else f"{hm:.1f} hours a month") + f" ({h:g} h" + (f" and ${c:,.0f}" if c else "") + f" over {desk.plural(len(got), 'time')}, {span:.0f} mo); last: {kd.clip(max(enumerate(got), key=lambda g: (g[1]['on'], g[0]))[1]['what'], 70)}")
    print(f"{len(live) - len(rows)} other open items have nothing noted: no cost seen, or none written down." + ("" if d["rate"] else f" {prog} interest rate N turns hours into dollars."))
    return 0


# ------------------------------------------------------------------ why the estimate changed (27)
def days_in(text):
    """Working days in "40d", "8 weeks", or "3 months", or None: "5minutes" isn't five months (1.9.4)."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:(d|days?)|(w|wks?|weeks?)|(m|mos?|months?))", (text or "").strip().lower())
    return float(m.group(1)) * (1 if m.group(2) else 5 if m.group(3) else 21) if m else None


def cmd_estimates(argv):
    path, prog = store("estimates"), "kit-roadmap"
    if argv[:1] == ["add"]:
        argv = argv[1:]
        scope, eff, sure, on, why, chg = (desk.opt(argv, "--scope"), desk.opt(argv, "--effort"), desk.opt(argv, "--sure", "medium").lower(), desk.opt(argv, "--on"), desk.opt(argv, "--because", ""), desk.opt(argv, "--change", ""))
        days = days_in(eff)
        if len(argv) != 1 or not scope or days is None or sure not in ("low", "medium", "high"):
            raise desk.Fail(f'{prog} estimates add PROJECT --scope "WHAT IT COVERS" --effort 40d|8w|3m [--sure low|medium|high] [--on DATE] [--change CHG-12] [--because TEXT]')
        d = desk.load(path, prog, {"projects": {}}, True)
        d["projects"].setdefault(argv[0], []).append({"on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(), "scope": scope[:300], "days": days, "said": eff,
                                                      "sure": sure, "change": chg[:60], "why": why[:300]})
        d["projects"][argv[0]].sort(key=lambda r: r["on"])
        desk.save(path, d, prog)
        print(f"{argv[0]}: {eff}, {sure} confidence.")
        return 0
    if argv[:1] == ["why"]:
        if len(argv) < 4:
            raise desk.Fail(f'{prog} estimates why PROJECT DATE "THE REASON" [--change CHG-12]')
        chg = desk.opt(argv, "--change", "")
        d = desk.load(path, prog, {"projects": {}}, True)
        r = next((r for r in d["projects"].get(argv[1], []) if r["on"] == desk.day_of(argv[2], past=True).isoformat()), None)
        if not r:
            raise desk.Fail(f"no estimate of {argv[1]} on that day")
        r.update(why=" ".join(argv[3:])[:300], change=chg[:60] or r["change"])
        desk.save(path, d, prog)
        print("Kept.")
        return 0
    d = desk.load(path, prog, {"projects": {}})
    names = [argv.pop(0)] if argv else sorted(d["projects"])
    desk.done(argv, f"{prog} estimates [PROJECT]")
    if not names or names[0] not in d["projects"]:
        print(f"No estimates kept{' for ' + names[0] if names else ''}: {prog} estimates add PROJECT --scope \"...\" --effort 40d")
        return 0
    open_ = 0
    for n in names:
        was = None
        print(n)
        for r in d["projects"][n]:
            line = f"  {kd.fmt(dt.date.fromisoformat(r['on']))}: {r['said']}, {r['sure']} confidence; {r['scope']}"
            if was:
                pct = (r["days"] - was["days"]) / was["days"] * 100 if was["days"] else 0
                moved = [f"effort {pct:+.0f}%"] * (abs(pct) >= 10) + ["scope changed"] * (kp.words(r["scope"]) != kp.words(was["scope"])) + [f"confidence {was['sure']} to {r['sure']}"] * (r["sure"] != was["sure"])
                if moved:
                    told = r["change"] or r["why"]
                    open_ += not told
                    line += f"\n      {'; '.join(moved)}: " + ((f"{r['change']}. " if r["change"] else "") + r["why"] if told else "NEEDS A REASON" + (" (the same scope)" if "scope changed" not in moved else ""))
            print(line)
            was = r
    if open_:
        print(f"{desk.plural(open_, 'jump')} with no approved change and no reason: {prog} estimates why PROJECT DATE \"...\" --change CHG")
    return 1 if open_ else 0


# ------------------------------------------------------------------ what reviewers will ask (21)
def past_comments():
    """[(project, the text it was on, the comment, who, answered)] from the comment harvests, feedback notes, and review findings."""
    out = []
    base = root() / "artifacts"
    for f in sorted(base.glob("*/comments.md")) if base.is_dir() else []:
        head = None
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = kit_mdtable.cells(line)
            if cells[0] == "ID":
                head = cells
            elif head and not re.fullmatch(r":?-+:?", cells[0]):
                r = dict(zip(head, cells))
                if r.get("Comment"):
                    out.append((f.parent.name, r.get("On", ""), r["Comment"], r.get("By", ""), bool(r.get("Reply") or r.get("Replies"))))
    return out


def cmd_forecast(argv):
    top, who = desk.number(desk.opt(argv, "--top", "12"), "--top", 1, 100, True), desk.opt(argv, "--reviewer")
    if len(argv) != 1:
        raise desk.Fail("kit-comments forecast DOCUMENT [--reviewer INITIALS] [--top 12]")
    blocks = read(argv[0])
    past = [c for c in past_comments() if not who or c[3].lower() == who.lower()]
    if not past:
        raise desk.Fail("no past review comments yet: kit-comments harvest PROJECT --write keeps them")
    secs = {}
    for b in blocks:
        s = secs.setdefault(b.section or "the opening", {"text": [], "words": set()})
        s["text"].append(b.text)
        s["words"] |= kp.words(b.text) | kp.words(b.section or "")
    groups = []
    for pr, on, text, by, _a in past:
        w = kp.words(text)
        if len(w) < 2:
            continue
        g = next((g for g in groups if len(w & g["w"]) / max(1, min(len(w), len(g["w"]))) >= .6), None)
        if g:
            g["n"] += 1
            g["who"].add(by)
            g["projects"].add(pr)
        else:
            groups.append({"text": text, "on": on, "w": w, "n": 1, "who": {by}, "projects": {pr}})
    rows = []
    for g in groups:
        want = g["w"] | kp.words(g["on"])
        # a comment on words that are a section's title belongs there; else the section that shares the most of its words
        best = max(((len(want & s["words"]) / max(1, min(len(want), 5)) + .4 * bool(kp.words(g["on"]) & kp.words(name)), name) for name, s in secs.items()), default=(0, ""))
        if best[0] < .34:
            continue
        ask = [x for x in (g["w"] - {"why", "how", "explain", "section", "document", "clarify"})]
        body = " ".join(secs[best[1]]["text"]).lower()
        nums = bool(re.search(r"(?i)\bhow (?:many|much|long)|what (?:is the )?(?:size|number|rto|rpo|cost|capacity)", g["text"]))
        seen = sum(1 for x in ask if x in body)
        said = seen >= .75 * max(1, len(ask)) and (not nums or bool(re.search(r"\d", body)))
        rows.append((g["n"] * best[0] * (0.4 if said else 1), g, best[1], said))
    rows.sort(key=lambda r: -r[0])
    if not rows:
        print("None of the past comments fits a section of this document.")
        return 0
    print(f"What reviewers asked about documents like this one ({desk.plural(len(past), 'past comment')}), by the section that would draw it:")
    for _s, g, sec, said in rows[:top]:
        print(f"  {sec}: \"{kd.clip(g['text'], 150)}\"\n      asked {desk.plural(g['n'], 'time')} by {', '.join(sorted(x for x in g['who'] if x)) or 'someone'}, on {', '.join(sorted(g['projects']))}; " + ("this section seems to answer it" if said else "this section doesn't seem to answer it"))
    n = sum(1 for r in rows[:top] if not r[3])
    print(f"{n} to answer before the board does." if n else "Each seems answered; read those sections once more.")
    return 1 if n else 0


# ------------------------------------------------------------------ calibration (36)
KINDS = (("security", r"\b(?:encrypt|tls|auth|access|secret|credential|privileg|vulnerab|segment|firewall|certificate)\w*"), ("resilience", r"\b(?:failover|backup|recover|dr|rto|rpo|redundan|single point|availability|quorum)\w*"),
         ("cost and sizing", r"\b(?:cost|licen[cs]e|budget|sizing|capacity|cpu|memory|storage|growth)\w*"), ("standards", r"\b(?:standard|policy|naming|template|compliance|exception|waiver)\w*"),
         ("operations", r"\b(?:monitor|alert|runbook|patch|support|on-?call|maintenance|logging)\w*"), ("clarity", r"\b(?:unclear|typo|wording|grammar|format|spelling|heading|reference|consisten|duplicate|acronym|defin)\w*"))


def cmd_calibrate(argv):
    least = desk.number(desk.opt(argv, "--least", "5"), "--least", 2, 100, True)
    desk.done(argv, "kit-reportcard calibrate [--least 5]")
    yes, no = {"accept", "accepted", "yes", "a"}, {"reject", "rejected", "no", "r", "overturned"}
    tally, base = {}, root() / "artifacts"
    for f in sorted(base.glob("*/review-decisions-*.md")) if base.is_dir() else []:
        head = None
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = kit_mdtable.cells(line)
            low = [c.lower() for c in cells]
            if any(c.startswith("decision") for c in low) and "source" in low:
                head = low
                continue
            if not head or re.fullmatch(r"[\s:|-]+", line):
                continue
            r = dict(zip(head, cells))
            dec = next((v for k, v in r.items() if k.startswith("decision")), "").lower().split()
            if not dec:
                continue
            text = " ".join(v for k, v in r.items() if re.match(r"(?:finding|issue|what|summary|fix)", k))
            sev = next((v for k, v in r.items() if re.match(r"(?:severity|rank|priority|level)", k)), "").lower() or "unranked"
            kind = next((k for k, rx in KINDS if re.search("(?i)" + rx, text)), "other")
            t = tally.setdefault((r["source"].lower(), kind, sev), [0, 0, 0])
            w = dec[0].strip(".,:")
            t[0 if w in yes else 1 if w in no else 2] += 1
    if not tally:
        print("No decided findings yet: fill in the Decision column of a review-decisions file (kit-review-loop merge).")
        return 0
    order = {"must fix": 3, "critical": 3, "high": 3, "should fix": 2, "major": 2, "medium": 2, "consider": 1, "minor": 1, "low": 1, "nit": 0}
    say = []
    print("Findings you accepted, by reviewer, kind, and severity:")
    for (src, kind, sev), (a, r, c) in sorted(tally.items(), key=lambda x: (x[0][0], -sum(x[1]))):
        n = a + r + c
        print(f"  {src}, {kind}, {sev}: {a} of {n} accepted" + (f", {c} changed" if c else "") + ("" if n >= least else " (too few to say)"))
        if n >= least:
            rank = next((v for k, v in order.items() if k in sev), None)
            if a / n <= .3 and rank != 0:
                say.append(f"{src}'s {kind} findings at {sev}: you turn down {r} of {n}. Rank them one lower")
            elif a / n >= .85 and rank is not None and rank <= 1:
                say.append(f"{src}'s {kind} findings at {sev}: you accept {a} of {n}. Rank them one higher")
    for s in say:
        print("Consider: " + s + ".")
    print("Proposals only: the reviewers' instructions change when you change them." if say else f"Nothing to tune yet: a kind needs {least} decided findings that lean one way.")
    return 0


# ------------------------------------------------------------------ standards that moved (31)
def cited(text, name):
    """Versions of NAME cited in TEXT: "NIST SP 800-53 Rev. 4", "TLS 1.1", "CIS Benchmark v2.0"."""
    n = r"[\s_-]*".join(re.escape(w) for w in re.split(r"[\s_-]+", name.strip()))
    return [(m.group(1), m.start()) for m in re.finditer(rf"(?i)(?<!\w){n}[\s,]*(?:\(?(?:rev(?:ision)?|r|v(?:ersion)?|release|edition)?\.?\s*)(\d+(?:\.\d+)*[a-z]?)\b", text)]


def cmd_standards(argv):
    path, prog = store("standards"), "kit-lifecycle"
    if argv[:1] == ["moved"]:
        on, src = desk.opt(argv, "--on"), desk.opt(argv, "--source", "")
        if len(argv) != 3:
            raise desk.Fail(f'{prog} standards moved "NIST SP 800-53" 5 [--on DATE] [--source "WHERE YOU SAW IT"]')
        d = desk.load(path, prog, {"rows": []}, True)
        x = next((r for r in d["rows"] if r["name"].lower() == argv[1].lower()), None)
        now = re.sub(r"(?i)^(?:rev(?:ision)?|r|v(?:ersion)?)\.?\s*", "", argv[2])      # before it's compared (1.10): "Rev. 5" after "5" isn't a move
        if x is None:
            x = {"id": desk.new_id(d), "name": argv[1][:100], "was": []}
            d["rows"].append(x)
        elif x["now"].lower() != now.lower():
            x["was"].append(x["now"])
        x.update(now=now, on=(desk.day_of(on, past=True) if on else kd.today()).isoformat(), source=src[:200])
        x.setdefault("dates", {})[x["now"]] = x["on"]
        desk.save(path, d, prog)
        print(f"{x['name']} is at {x['now']} since {kd.fmt(dt.date.fromisoformat(x['on']))}. {prog} standards finds what cites an older one.")
        return 0
    name = " ".join(argv).strip()
    rows = desk.load(path, prog, {"rows": []})["rows"]
    rows = [desk.find(rows, name, "standard")] if name else rows
    if not rows:
        print(f'No standards kept yet: {prog} standards moved "NIST SP 800-53" 5')
        return 0
    n, read_ = 0, 0
    hits = {r["name"]: [] for r in rows}
    for pr, f, blocks in each():
        read_ += 1
        for b in blocks:
            for r in rows:
                for v, at in cited(b.text, r["name"]):
                    if v.lower() != r["now"].lower() and not re.search(r"(?i)\b(?:superseded|formerly|previously|replaced|migrat\w+ from|instead of|no longer|disable[ds]?|not (?:allowed|permitted))\b", b.text[max(0, at - 60):at + 100]):
                        hits[r["name"]].append((rel(f), b.where, v))
    for r in rows:
        got = list(dict.fromkeys(hits[r["name"]]))
        print(f"{r['name']}, now {r['now']} ({kd.fmt(dt.date.fromisoformat(r['on']))}): " + (f"{desk.plural(len(got), 'place')} cite an older one" if got else "nothing cites an older one"))
        for f, w, v in got[:25]:
            print(f"  {f}, {w}: {v}")
        n += len(got)
    print(f"{desk.plural(read_, 'document')} read.")
    return 1 if n else 0


# ------------------------------------------------------------------ which documents assume this (43)
UNITS = {"minute": 1, "min": 1, "m": 1, "hour": 60, "hr": 60, "h": 60, "day": 1440, "d": 1440, "week": 10080, "month": 43830, "year": 525960}
AKA = {"rto": ("rto", "recovery time objective"), "rpo": ("rpo", "recovery point objective"), "retention": ("retention", "retain", "retained", "kept for"), "availability": ("availability", "uptime", "sla"),
       "patching": ("patching", "patch window", "patched"), "failover": ("failover", "fail over", "fails over")}


def value(text):
    """("time", minutes) | ("percent", n) | ("number", n) for "24 hours", "99.9%", "3"; else ("words", ...)."""
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(\d[\d,]*(?:\.\d+)?)\s*[- ]?(%|percent|[a-z]+?)?s?", s)
    if m:
        n, u = float(m.group(1).replace(",", "")), m.group(2) or ""
        if u in ("%", "percent"):
            return "percent", n
        if u in UNITS:
            return "time", n * UNITS[u]
        if not u:
            return "number", n
    return "words", s


def cmd_assume(argv):
    project, as_json = desk.opt(argv, "--project"), desk.flag(argv, "--json")
    if len(argv) == 1:
        m = re.match(r"(?i)^(.*?)\s*(?:\bof\b|=|:|\bis\b)?\s*((?:not\s+)?\d[\d,.]*\s*(?:%|[a-z]+)?)$", argv[0].strip())
        if m and m.group(1):
            argv = [m.group(1).strip(), m.group(2).strip()]
    if not argv or len(argv) > 2:
        raise desk.Fail('kit-precedent assume "RTO" ["24 hours"] [--project P] (or one phrase: "RTO of 24 hours")')
    subj = argv[0].lower().strip()
    names = AKA.get(subj, (subj,))
    want = value(argv[1]) if len(argv) == 2 else None
    rx = re.compile(r"(?i)(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)")
    others = re.compile(r"(?i)(?<!\w)(?:" + "|".join(re.escape(n) for k in ("rto", "rpo", "retention", "availability") for n in AKA[k] if n not in names) + r")(?!\w)")

    def its_own(s, m, v):
        """Whether the value at V is the subject's at M: another subject between them breaks it off (1.10), unless the two are named together ("RTO and RPO of 4 hours")."""
        ahead = v.start() > m.start()
        gap = s[m.end():v.start()] if ahead else s[v.end():m.start()]
        o = others.search(gap)
        return not o or bool(re.fullmatch(r"(?i)[\s,/&()|]*(?:and|or)?[\s,/&()|]*", gap[:o.start()] if ahead else gap[o.end():]))
    val = re.compile(r"(?i)\d[\d,]*(?:\.\d+)?\s*(?:%|percent\b|(?:-| )?(?:minutes?|mins?|hours?|hrs?|h|days?|weeks?|months?|years?)\b)?")
    same, other, nov, read_ = [], [], [], 0
    for pr, f, blocks in each(project):
        read_ += 1
        for b in blocks:
            row = " | ".join(b.cells) if getattr(b, "cells", None) else b.text
            for s in ([row] if b.kind in ("row", "cell") else doc.sentences(b.text)):
                m = rx.search(s)
                if not m:
                    continue
                if want is None:
                    same.append((pr, f, b.where, s, ""))
                    continue
                if want[0] == "words":
                    (same if want[1] in s.lower() else nov).append((pr, f, b.where, s, want[1]))
                    continue
                # the value nearest the words, of the same kind; another subject between them breaks it off
                got = [(abs(v.start() - m.end()) + (15 if v.start() < m.start() else 0), v.group(0).strip()) for v in val.finditer(s) if value(v.group(0).strip().replace("-", " "))[0] == want[0] and its_own(s, m, v)]
                if not got:
                    nov.append((pr, f, b.where, s, ""))
                    continue
                v = min(got)[1]
                (same if abs(value(v.replace("-", " "))[1] - want[1]) < 1e-6 else other).append((pr, f, b.where, s, v))
    if as_json:
        print(json.dumps({"same": [[p, rel(f), w, s, v] for p, f, w, s, v in same], "other": [[p, rel(f), w, s, v] for p, f, w, s, v in other]}, indent=1, ensure_ascii=False))
        return 0
    title = argv[0] + (f" of {argv[1]}" if len(argv) == 2 else "")

    def show(rows, n=40):
        last = None
        for p, f, w, s, v in list(dict.fromkeys(rows))[:n]:
            if f != last:
                print(f"  {rel(f)}")
                last = f
            print(f"    {w}" + (f" [{v}]" if v else "") + f": {kd.clip(s, 140)}")
    print(f"{title}: {len({f for _p, f, *_r in same})} documents, {desk.plural(len(set(same)), 'place')}")
    show(same)
    if other:
        print(f"A different value: {len({f for _p, f, *_r in other})} documents")
        show(other, 20)
    if nov and want:
        print(f"{desk.plural(len(nov), 'more place')} name it with no value of that kind beside it.")
    print(f"{desk.plural(read_, 'document')} read, the newest version of each. Found by the words, so a value kept only in a picture is missed.")
    return 0 if same else 1


# ------------------------------------------------------------------ the waiver forecast (44)
ASKS = [  # what a policy usually asks, the words that show a design does otherwise, the words that show it's met
    ("Encryption in transit", r"\b(?:http(?!s)|ftp(?!s)|telnet|ldap(?!s)|unencrypted|clear ?text|plain ?text)\b", r"\b(?:tls ?1\.[23]|https only|mutual tls|ipsec)\b"),
    ("Encryption at rest", r"\b(?:not encrypted at rest|unencrypted (?:disk|volume|backup|storage)|no encryption at rest)\b", r"\b(?:encrypted at rest|tde|aes-?256|luks|bitlocker)\b"),
    ("Supported software", r"\b(?:end[- ]of[- ](?:life|support)|unsupported|out of support|windows (?:server )?(?:2008|2012)|rhel ?[67]\b|sql server 201[24]|tls ?1\.[01])\b", r"\b(?:in support|supported until|extended support)\b"),
    ("Single sign-on and multi-factor", r"\b(?:local accounts?|shared (?:account|credential|login)s?|basic auth(?:entication)?|no mfa|without mfa|generic account)\b", r"\b(?:mfa|multi-?factor|sso|saml|oidc)\b"),
    ("Least privilege", r"\b(?:domain admin|sudo all|root access|administrator rights|sysadmin|full access|any[- ]any)\b", r"\b(?:least privilege|role-?based|rbac|just[- ]in[- ]time|pam)\b"),
    ("Network segmentation", r"\b(?:flat network|same (?:subnet|vlan) as|directly (?:from|to) the internet|internet[- ]facing|public ip|open to the internet)\b", r"\b(?:dmz|segmented|waf|reverse proxy|private link)\b"),
    ("Recovery", r"\b(?:no (?:dr|disaster recovery|failover)|single (?:server|node|site|instance)|manual failover|no backup)\b", r"\b(?:tested failover|active[/-](?:active|passive)|dr test)\b"),
    ("Logging and monitoring", r"\b(?:no (?:logging|monitoring|agent)|not (?:logged|monitored)|agent(?:less| can't| cannot))\b", r"\b(?:siem|splunk|log(?:s|ging) (?:is|are) (?:sent|forwarded))\b"),
    ("Patching", r"\b(?:not patched|patch(?:ing)? (?:exception|exempt)|cannot be patched|vendor-managed patching)\b", r"\b(?:monthly patch|patch(?:ed|ing) (?:monthly|within))\b"),
    ("Data leaving the company", r"\b(?:third[- ]party|vendor|saas|external party)\b[^.]{0,80}\b(?:data|records|files)\b", r"\b(?:dpa|data processing agreement|contract covers|tokeni[sz]ed|masked)\b"),
]


def cmd_waivers(argv):
    as_json, rules = desk.flag(argv, "--json"), desk.opt(argv, "--rules")
    if len(argv) != 1:
        raise desk.Fail("kit-exceptions forecast DOCUMENT|--library [--rules FILE]")
    asks = list(ASKS)
    for p in [pathlib.Path(rules).expanduser()] if rules else [root() / "compliance" / "forecast-rules.json"]:
        if rules and not p.is_file():
            raise desk.Fail(f"no file {rules}")
        if p.is_file():
            try:
                for r in json.loads(p.read_text(encoding="utf-8-sig"))["rules"]:
                    re.compile(r["otherwise"]), re.compile(r.get("met") or "")
                    asks = [a for a in asks if a[0].lower() != r["policy"].lower()] + [(r["policy"], r["otherwise"], r.get("met") or r"(?!)")]
            except (ValueError, KeyError, TypeError, re.error) as e:
                raise desk.Fail(f"{p.name}: each rule has policy, otherwise, and met, as patterns ({type(e).__name__}: {e})")
    past = _past_exceptions()
    out = []
    todo = [(None, pathlib.Path(argv[0]).expanduser(), None)] if argv != ["--library"] else [(p, f, None) for p, f in docs() if re.search(r"(?i)\b(?:gds|ia|design|architecture)\b", f.stem.replace("-", " ").replace("_", " "))]
    for _pr, f, _b in todo:
        blocks = read(f)
        whole = " ".join(b.text for b in blocks)
        for policy, bad, good in asks:
            rows = []
            for b in blocks:
                for s in doc.sentences(b.text):
                    m = re.search("(?i)" + bad, s)
                    if m and not re.search(r"(?i)\b(?:no longer|instead of|replac\w+|retir\w+|disabl\w+|remov\w+|not (?:allowed|permitted|used|supported)|must not|never|block(?:s|ed)?|reject\w*|prevent\w*|avoid\w*)\b", s[max(0, m.start() - 60):m.end() + 60]):
                        rows.append((b.where, s, m.group(0)))
            if rows:
                hist = [e for e in past if len(kp.words(policy) & kp.words(e["policy"])) >= 1]
                met = bool(re.search("(?i)" + good, whole))
                filed = [e for e in hist if e["system"] and e["system"].lower() in whole.lower()]
                score = min(95, 35 + 15 * min(len(rows), 3) + (15 if hist else 0) - (15 if met else 0))
                out.append({"document": rel(f), "policy": policy, "likely": score, "where": rows[:4], "more": max(0, len(rows) - 4), "met_elsewhere": met, "past": len(hist), "filed": [e["id"] for e in filed]})
    out.sort(key=lambda r: (r["document"], -r["likely"]))
    if as_json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 1 if any(not r["filed"] for r in out) else 0
    last = None
    for r in out:
        if r["document"] != last:
            last = r["document"]
            print(last)
        print(f"  {r['policy']}: {'filed as ' + ', '.join(r['filed']) if r['filed'] else 'likely' if r['likely'] >= 65 else 'possible'}" + ("; the design also says it's met elsewhere" if r["met_elsewhere"] else "")
              + (f"; {desk.plural(r['past'], 'past exception')} for this" if r["past"] else ""))
        for w, s, hit in r["where"]:
            print(f"    {w}: \"{kd.clip(s, 130)}\" [{hit}]")
        if r["more"]:
            print(f"    and {r['more']} more")
    n = sum(1 for r in out if not r["filed"])
    print(f"{desk.plural(len(todo), 'design')} read. " + (f"{desk.plural(n, 'exception')} to settle before review: change the design, or start one with kit-exceptions add." if n else "None that Kit can see."))
    print("A forecast by the words, not a ruling: the policy and its owner decide.")
    return 1 if n else 0


def _past_exceptions():
    p = root() / "compliance" / "exception-register.md"
    out, head = [], None
    if p.is_file():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip().startswith("|"):
                head = None
                continue
            cells = kit_mdtable.cells(line)
            if head is None:
                head = [c.lower() for c in cells]
            elif not re.fullmatch(r":?-+:?", cells[0] or "-"):
                r = dict(zip(head, cells))
                g = lambda k: next((v for h, v in r.items() if k in h), "")  # noqa: E731
                if re.match(r"(?i)exc-\d+", g("id")):
                    out.append({"id": g("id"), "policy": g("policy"), "system": g("system")})
    return out
