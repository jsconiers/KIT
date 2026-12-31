"""kit_waitson: three more questions for the model of what needs what (1.10; kit_depends and kit_dependsmore). Work content. Read only.

  kit-recovery circle [RUNBOOK ...] [--diagram FILE]... [--links FILE] [--no-diagrams] [--no-cmdb] [--json]
        a startup that can't start: the smallest group of services that each wait on another, and the other circles beside it.
  kit-recovery together RUNBOOK RUNBOOK [RUNBOOK ...] [--diagram FILE]... [--links FILE] [--no-diagrams] [--no-cmdb] [--json]
        two runbooks, one first hour: the system, backup, link or role that two of them need in their first hour, for when both have
        to be run on one night, and what both rest on further down. A step's time is the one written in it ("T+20", "10 minutes").
  kit-sysprofile reading "SERVICE" [--project P] [--json]
        where to start reading: the documents about a service, in an order where each comes after the ones it cites, with the ones
        that cite each other marked, and what's cited or needed and isn't in the library.

  circles(graph)              every smallest way round, shortest first: [[a, b, ...]], each once
  first_hour(steps)           (the steps that begin in the first 60 minutes, whether any time is written, how many have none)
  wants(steps, given)         {key: {"shown", "kind": system | backup | link | role, "steps": [n]}}
  order(nodes, cites)         ([node or [nodes of a circle]], in reading order)

It reads the words: a name or a citation written another way isn't seen, and each screen says so.
"""
import json
import pathlib
import re

import kit_depends as kdep

GATHER = "[--diagram FILE]... [--links FILE] [--no-diagrams] [--no-cmdb]"


def _model(argv):
    import kit_dependsmore as more
    import kit_desk as desk
    a = {"links": desk.opt(argv, "--links"), "diagrams": desk.many(argv, "--diagram"), "no_diagrams": desk.flag(argv, "--no-diagrams"), "no_cmdb": desk.flag(argv, "--no-cmdb")}
    if a["no_diagrams"] and a["diagrams"]:
        raise desk.Fail("--diagram FILE or --no-diagrams, not both")
    return lambda docs: more.gather(docs, a["diagrams"], a["links"], not a["no_diagrams"], not a["no_cmdb"])


# ------------------------------------------------------------------ a startup that can't start
def circles(graph):
    out, seen = [], set()
    for a in sorted(graph):
        back, todo, found = {a: None}, [a], None
        while todo and found is None:
            cur = todo.pop(0)
            for b in sorted(graph.get(cur, ())):
                if b == a and cur != a:
                    found = cur
                    break
                if b not in back:
                    back[b] = cur
                    todo.append(b)
        if found is None:
            continue
        ring = []
        while found is not None:
            ring.append(found)
            found = back[found]
        ring.reverse()
        k = ring.index(min(ring))
        ring = ring[k:] + ring[:k]
        if tuple(ring) not in seen:
            seen.add(tuple(ring))
            out.append(ring)
    return sorted(out, key=lambda r: (len(r), r))


def cmd_circle(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, model = desk.flag(argv, "--json"), _model(argv)
    if any(a.startswith("--") for a in argv):
        raise desk.Fail(f"kit-recovery circle [RUNBOOK ...] {GATHER} [--json]")
    graph, written, src = model(argv)
    w, rings = (lambda k: written.get(k, k)), circles(graph)
    n = sum(len(v) for v in graph.values())
    if as_json:
        print(json.dumps({"circles": [[w(k) for k in r] for r in rings], "known": n, "sources": {k: v for k, v in src.items() if k != "said"}}, indent=1))
        return 1 if rings else 0
    if not n:
        print('Kit knows nothing that needs anything yet: name a RUNBOOK, or add "- A needs B" lines to memory/context/depends.md.')
        return 0
    if rings:
        few = [r for r in rings if len(r) == len(rings[0])]
        print(f"The smallest group that can't start by itself: {len(rings[0])} services, each waiting on another" + (f" (there are {len(few)} of that size)" if len(few) > 1 else "") + ".")
        for r in few[:6]:
            print("  " + kdep.through(r + r[:1], w))
        more = [r for r in rings if len(r) > len(rings[0])]
        if more:
            print(f"Longer ways round ({len(more)}):")
            for r in more[:6]:
                print("  " + kdep.through(r + r[:1], w))
            if len(more) > 6:
                print(f"  and {len(more) - 6} more (--json has them all)")
        print("One of them has to be able to start without the next. Kit can't tell a need at startup from one that comes later: ask that of each.")
    else:
        print(f"No circle: nothing among the {desk.plural(n, 'need')} Kit knows waits on itself.")
    print(src["said"] or 'What needs what came from the runbooks named and the "- A needs B" lines of memory/context/depends.md.')
    return 1 if rings else 0


# ------------------------------------------------------------------ two runbooks, one first hour
AT = re.compile(r"(?i)\bT\s*\+\s*(?:(\d{1,2}):(\d{2})\b|(\d{1,3})\s*(h|hrs?|hours?)?\b)")
TAKES = re.compile(r"(?i)(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*[- ]?(minutes?|mins?|hours?|hrs?)\b")
BACKUP = re.compile(r"(?i)(?<![\w-])((?:[\w-]+\s+){0,2}?(?:back-?ups?|snapshots?|tapes?))(?![\w-])(?!\s+(?:site|region|server|team|link|path|owner|engineer|admin|operator|person|contact|role|job|database))")
LINK = re.compile(r"(?i)(?<![\w-])((?:[\w-]+\s+){0,2}?(?:links?|circuits?|leased lines?|tunnels?|cross-connects?))(?![\w-])")
WHEN = {"nightly", "daily", "weekly", "hourly", "last", "latest", "newest", "recent", "full", "good", "clean"}


def first_hour(step_list):
    out, clock, timed, bare = [], 0.0, False, 0
    for s in step_list:
        m = AT.search(s["text"])
        if m:
            timed = True
            clock = int(m.group(1)) * 60 + int(m.group(2)) if m.group(1) else int(m.group(3)) * (60 if m.group(4) else 1)
        if clock < 60:
            out.append(s)
        took = TAKES.search(AT.sub(" ", s["text"]))
        if took:
            timed = True
            clock += float(took.group(1)) * (60 if took.group(2)[0] in "hH" else 1)
        elif not m:
            bare += 1
    return out, timed, bare


def _plain(phrase):
    words = [x for x in phrase.split() if x.lower() not in kdep.STOP]
    k = " ".join(re.sub(r"s$", "", x.lower().replace("back-up", "backup")) for x in words if x.lower() not in WHEN)
    return " ".join(words), k


def wants(step_list, given=()):
    import kit_dependsmore as more
    out = {}

    def add(k, shown, kind, n):
        row = out.setdefault((kind, k), {"key": k, "shown": shown, "kind": kind, "steps": []})
        if n not in row["steps"]:
            row["steps"].append(n)
    for s in step_list:
        for k in s["uses"] + s["makes"]:
            add(k, "", "system", s["n"])
        for kind, rx in (("backup", BACKUP), ("link", LINK)):
            for m in rx.finditer(s["text"]):
                shown, k = _plain(m.group(1))
                if " " in k:                              # "the backup", "the link": which one isn't said
                    add(k, shown, kind, s["n"])
        for raw, k in more.roles_in(s["text"]) or more.roles_in(s.get("under") or ""):
            add(k, raw, "role", s["n"])
    for k in given:
        add(k, "", "system", 0)                           # 0: said to be there before step 1
    return out


def _below(keys, graph):
    """{thing: the key that rests on it} for everything KEYS need, at any depth."""
    out, todo = {}, [(k, k) for k in sorted(keys)]
    while todo:
        k, first = todo.pop(0)
        for d in sorted(graph.get(k, ())):
            if d not in out:
                out[d] = first
                todo.append((d, first))
    return out


def cmd_together(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, model = desk.flag(argv, "--json"), _model(argv)
    if len(argv) < 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail(f"kit-recovery together RUNBOOK RUNBOOK [RUNBOOK ...] {GATHER} [--json]")
    if len({str(pathlib.Path(a).expanduser().resolve()) for a in argv}) < len(argv):
        raise desk.Fail("the same runbook is named twice")
    names = [pathlib.Path(a).name for a in argv]
    names = names if len(set(names)) == len(names) else [f"{pathlib.Path(a).parent.name}/{n}" for a, n in zip(argv, names)]
    graph, written, src = model([])
    books = []
    for a, name in zip(argv, names):
        step_list, given, said, _p = kdep.read_order(a)
        hour, timed, bare = first_hour(step_list)
        for k, v in said.items():
            written.setdefault(k, v)
        for k, v in kdep.needs(step_list).items():
            graph.setdefault(k, set()).update(v)
        books.append({"name": name, "steps": len(step_list), "hour": len(hour), "timed": timed, "bare": bare, "wants": wants(hour, given)})
    shared = []
    for key in sorted({k for b in books for k in b["wants"]}):
        who = [b for b in books if key in b["wants"]]
        if len(who) > 1:
            row = who[0]["wants"][key]
            shared.append({"kind": key[0], "what": row["shown"] or written.get(key[1], key[1]), "key": key[1], "in": {b["name"]: b["wants"][key]["steps"] for b in who}})
    direct = {r["key"] for r in shared}
    below = [(b["name"], _below({k for kind, k in b["wants"] if kind == "system"}, graph)) for b in books]
    deep = []
    for k in sorted({k for _n, d in below for k in d} - direct):
        who = {n: d[k] for n, d in below if k in d}
        for b in books:
            if ("system", k) in b["wants"]:
                who.setdefault(b["name"], k)
        if len(who) > 1:
            deep.append({"what": written.get(k, k), "through": {n: written.get(v, v) for n, v in who.items()}})
    if as_json:
        print(json.dumps({"runbooks": [{k: v for k, v in b.items() if k != "wants"} for b in books], "shared": shared, "further_down": deep}, indent=1))
        return 1 if shared or deep else 0
    print(f"If these had to be run on one night: {', '.join(names)}")
    for b in books:
        print(f"  {b['name']}: " + (f"{b['hour']} of its {desk.plural(b['steps'], 'step')} begin in the first hour" + (f" ({b['bare']} give{'s' if b['bare'] == 1 else ''} no time, counted as none)" if b["bare"] else "") if b["timed"]
                                    else f"no step of its {b['steps']} says how long it takes, so all of them are compared"))

    def at(ns):
        real = [n for n in ns if n]
        return "step" + ("s" if len(real) != 1 else "") + " " + ", ".join(str(n) for n in real) if real else "said to be up before step 1"
    for kind, head in (("backup", "The same backup"), ("link", "The same link"), ("role", "The same role"), ("system", "The same system")):
        rows = [r for r in shared if r["kind"] == kind]
        if rows:
            print(f"{head} ({len(rows)}):")
            for r in rows:
                print(f"  {r['what']}: " + "; ".join(f"{n}, {at(s)}" for n, s in r["in"].items()))
    if deep:
        print(f"They rest on it further down ({len(deep)}):")
        for r in deep[:12]:
            print(f"  {r['what']}: " + "; ".join(f"{n}, " + ("by name" if v == r["what"] else f"through {v}") for n, v in r["through"].items()))
        if len(deep) > 12:
            print(f"  and {len(deep) - 12} more (--json has them all)")
    if not shared and not deep:
        print("Nothing Kit could read is needed by two of them in that hour.")
    print("Whether one of these can serve both at once, and whether a role is one person or several, the runbooks don't say: ask. " + kdep.READ_THE_WORDS)
    if src["said"]:
        print(src["said"])
    return 1 if shared or deep else 0


# ------------------------------------------------------------------ where to start reading
FILE = re.compile(r"(?<![\w/.-])((?:[A-Z][\w-]* ){0,6}\w[\w.-]{0,80}\.(?i:docx|pdf|md|pptx|xlsx|txt))(?!\w)")
KIND = ((r"\breadme\b|overview|introduction|context", 0), (r"\bia\b|impact|requirements?|demand", 1), (r"\bgds\b|design|\bhld\b|\blld\b|architecture", 2), (r"\badr\b|decision", 3), (r"interface|\bapi\b|mapping", 4),
        (r"test", 5), (r"run-?book|playbook|recovery|operat", 6))


def _title(path):
    import kit_archdocs as ad
    return " ".join(re.sub(r"[\W_]+", " ", ad.VER.sub("", pathlib.Path(path).stem)).split()).lower()


def _kind(title):
    return next((n for rx, n in KIND if re.search(rx, title)), 7)


def order(nodes, cites, first=lambda n: n):
    """NODES in reading order: a document after the ones it cites (CITES {a: {b}}); one that can't be, since they cite each other, comes
    as a list with the rest of its circle."""
    reach = {}
    for a in nodes:
        seen, todo = set(), [a]
        while todo:
            for b in cites.get(todo.pop(), ()):
                if b in nodes and b not in seen:
                    seen.add(b)
                    todo.append(b)
        reach[a] = seen
    left, groups = sorted(nodes, key=first), []
    while left:
        a = left[0]
        g = [b for b in left if b == a or (b in reach[a] and a in reach[b])]
        groups.append(g)
        left = [b for b in left if b not in g]
    out, done = [], set()
    while groups:
        g = next(g for g in groups if all(b in done or b in g for a in g for b in cites.get(a, ()) if b in nodes))
        groups.remove(g)
        done.update(g)
        out.append(g[0] if len(g) == 1 else g)
    return out


def cmd_reading(argv):
    import kit_archdocs as ad
    import kit_desk as desk
    import kit_doctext as doc
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, project, model = desk.flag(argv, "--json"), desk.opt(argv, "--project"), _model(argv)
    if len(argv) != 1 or argv[0].startswith("--") or not argv[0].strip():
        raise desk.Fail(f'kit-sysprofile reading "SERVICE" [--project P] {GATHER} [--json]')
    service = " ".join(argv[0].split())
    texts, unread, adrs = {}, [], {}
    for _pr, f in ad.docs(project=project):
        try:
            texts[f] = "\n".join(" | ".join(b.cells) if b.cells else b.text for b in ad.read(f))
        except desk.Fail as e:
            unread.append(str(e))
    folder = ad.root() / "decisions"
    for f in sorted(folder.rglob("ADR-*.md")) if folder.is_dir() else []:
        m = re.match(r"(?i)ADR-?(\d{1,5})", f.name)
        if m:
            adrs[ad.adr(m.group(1))] = f
            texts[f] = f.read_text(encoding="utf-8", errors="replace")
    rx = kdep._rx(service)
    about = {f for f, t in texts.items() if rx.search(_title(f)) or len(rx.findall(t)) >= 2 or rx.search(next((ln for ln in t.splitlines() if ln.strip()), ""))}
    once = [f for f, t in texts.items() if f not in about and rx.search(t)]
    names, titles, gaps, cites = {f.name.lower(): f for f in texts}, {}, {}, {}
    for f in texts:
        titles.setdefault(_title(f), []).append(f)

    def read(f):
        t, got = texts[f], set()
        for m in FILE.finditer(t):
            words = m.group(1).split(" ")                 # a name can hold spaces, and "See" before it isn't part of it
            tries = [" ".join(words[i:]) for i in range(len(words))]
            hit = next((x for x in tries if x.lower() in names or _title(x) in titles), None)
            if hit:
                same = titles.get(_title(hit), [])
                got.update([names[hit.lower()]] if hit.lower() in names else same[:1] if len(same) == 1 else [])
            else:
                starts = m.start() == 0 or re.search(r"[.!?\n|]\s*$", t[:m.start()])
                gaps.setdefault(tries[1] if starts and len(tries) > 1 else tries[0], set()).add(f)
        for m in ad.ADR.finditer(t):
            n = ad.adr(m.group(1))
            if n in adrs:
                got.add(adrs[n])
            else:
                gaps.setdefault(n, set()).add(f)
        flat = doc.norm(t)
        for title, fs in titles.items():
            if len(title.split()) > 1 and len(fs) == 1 and doc.has_phrase(flat, title):
                got.add(fs[0])
        cites[f] = got - {f}
    todo = sorted(about)
    while todo:                                           # what they cite is read too, one after another
        f = todo.pop()
        read(f)
        todo += [b for b in sorted(cites[f]) if b not in cites and b not in todo]
    nodes = set(cites)
    groups = order(nodes, cites, lambda f: (_kind(_title(f)), f.as_posix()))
    graph, written, _src = model([])
    bare = [written.get(k, k) for k in sorted(graph.get(service.lower(), ())) if not any(kdep._rx(k).search(_title(f)) for f in texts)]
    odd = bool(gaps or bare or any(isinstance(g, list) for g in groups))
    if as_json:
        print(json.dumps({"service": service, "order": [[ad.rel(f) for f in (g if isinstance(g, list) else [g])] for g in groups], "cited_and_missing": {k: sorted(ad.rel(f) for f in v) for k, v in sorted(gaps.items())},
                          "needs_with_no_document": bare, "named_once": [ad.rel(f) for f in once], "unread": unread}, indent=1))
        return 1 if odd else 0
    print(f"Reading about {service}, each after what it cites:" if nodes else f"No document in the library is about {service}"
          + (f"; {len(once)} name{'s' if len(once) == 1 else ''} it once: {', '.join(ad.rel(f) for f in once[:5])}" if once else "") + ".")
    n = 0
    for g in groups:
        fs = g if isinstance(g, list) else [g]
        if len(fs) > 1:
            print(f"  The next {len(fs)} cite each other, so none can come first; Kit put them by kind:")
        for f in fs:
            n += 1
            why = sorted(_title(b) for b in cites[f] if b in nodes)
            print(f"  {n}. {ad.rel(f)}" + ("" if f in about else " (cited by one of these; it isn't about it)") + (f"  [cites {', '.join(why[:4])}{', ...' if len(why) > 4 else ''}]" if why else ""))
    if gaps:
        print(f"Cited, and not in the library ({len(gaps)}):")
        for k, fs in sorted(gaps.items())[:12]:
            print(f"  {k}: in {', '.join(sorted(ad.rel(f) for f in fs)[:3])}")
    if bare:
        print(f"It needs these, and no document is named for them: {', '.join(bare[:10])}")
    if nodes and once:
        print(f"{desk.plural(len(once), 'more document')} only name{'s' if len(once) == 1 else ''} it once.")
    for u in unread:
        print(f"({u})")
    print("A citation is a file's name, a document's whole title, or an ADR's number; one written another way isn't seen. Kit can't tell which is out of date.")
    return 1 if odd else 0
