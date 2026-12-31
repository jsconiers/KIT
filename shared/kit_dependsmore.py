"""kit_dependsmore: what needs what, from more than a runbook (1.9.9), and what that makes possible. Work content; read only but for
the one packet it drafts when asked.

  kit-recovery outage "SERVICE" [--from DAY] [--days 7] [--doc RUNBOOK]... [--diagram FILE]... [--links FILE] [--no-diagrams]
               [--no-cmdb] [--json FILE | --ics FILE] [--as-json]
        1.9.8's outage view knew what needs what only from the runbooks it was handed and the lines of memory/context/depends.md.
        It reads two more places by itself now: the arrows of the diagrams in your projects' diagrams/ folders, and the CMDB's own
        links (a relationships export named by CMDB_LINKS or --links, and the link columns of the newest snapshot kit-cmdb keeps).
  kit-recovery order RUNBOOK [--owners] [--json]
        --owners adds who does each step: the steps that name no role, and the roles the runbook names that nobody on the team map
        holds (kit-teammap duties' owners and backups, and the roles of kit-teammap skills).
  kit-recovery tabletop "SERVICE" [--from DAY] [--days 7] [--runbook FILE] [--design FILE] [--doc RUNBOOK]... [--write]
        an outage rehearsed on paper: one service and one week, as one packet for a tabletop. What counted on it (outage), whether
        its runbook starts anywhere and who does each step (order --owners), and the first-hour card (card), with the questions
        each gap puts to the table. --write drafts it in briefs/drafts/; nothing else is written.

  diagram_files(root)       the drawings in every project's diagrams/ folder (a spec only when no drawing has its name)
  diagram_graph(files)      ({A: {B}}, {name: as written}, {"files", "arrows", "read", "undirected", "unnamed", "loose", "unread"})
  links_graph(cols, rows)   the same from a CMDB export: a relationships table (parent, type, child) or a table with link columns
  cmdb_graph(links=None)    from CMDB_LINKS (or LINKS) and the newest snapshot
  gather(docs, ...)         all of it with depends.md and the runbooks, and a sentence saying where it came from
  roles_in(text)            the roles a sentence names: [(as written, key)]
  owners(steps, held)       {"none": [steps that name no role], "unheld": [{"role", "steps"}], "roles": [...], "held": n}

An arrow from A to B is read as A needing B: the caller needs what it calls. One whose label says data is sent along it (feeds,
publishes, replicates to, streams) is read the other way: the receiver needs the sender. An arrow with no head says nothing about
which, and is left out. A box with no name of its own ("Database", "Users") is left out too, since every diagram has one and they
aren't the same thing. Every count of what was left out is said. Kit read the words and the lines; a real diagram says things
this misses.
"""
import datetime as dt
import json
import pathlib
import re

import kit_depends as kdep

SUFFIXES = {".drawio", ".xml", ".vsdx"}
FLOWS = re.compile(r"(?i)\b(?:feeds?|publish(?:es|ed)?|sends?|sent|push(?:es|ed)?|replicat\w+|streams?|exports?|forwards?|notif(?:y|ies)|emits?|ships?|syncs? to|synchroni[sz]es? to|backs? up to|"
                   r"copies to|mirrors? to|data to|events? to|logs? to|writes? to)\b")
GENERIC = set(kdep.KINDS) | {"users", "user", "internet", "client", "clients", "browser", "browsers", "admin", "admins", "customer", "customers", "cloud", "on-prem", "on-premises", "datacenter",
                             "data center", "vendor", "partner", "partners", "third party", "external", "internal", "public", "private", "dmz", "zone", "subnet", "vpc", "vnet", "legend", "note", "notes"}
NEEDS = re.compile(r"(?i)^(?:depends? on|runs? on|hosted on|uses|requires?|needs?|connects? to|consumes?|calls?|reads? from|member of|contained by|installed on|virtuali[sz]ed by|stored on|receives? data from|managed by)\b")
GIVES = re.compile(r"(?i)^(?:used by|hosts?|runs|provides?(?: for)?|supports?|feeds?|sends? data to|powers?|enables?|contains?|members?|virtuali[sz]es|manages?|stores?)\b")
LINK_NEEDS = ("dependson", "dependencies", "dependency", "upstream", "requires", "needs", "runson", "hostedon", "uses", "consumes", "parent", "parents")
LINK_GIVES = ("usedby", "downstream", "dependents", "supports", "hosts", "children", "child", "consumers")


def key(name):
    """A name as the runbooks' reader keys it: case and spacing aside, and "Orders DB" is the Orders database (a `db-7` isn't)."""
    return re.sub(r"(?<= )db$", "database", " ".join(str(name or "").lower().split()))


def generic(k):
    return len(k) < 3 or k in GENERIC or re.fullmatch(r"[\d\s.,:/-]+", k) is not None


def diagram_files(root):
    out = []
    art = pathlib.Path(root) / "artifacts" if root else None
    for proj in sorted(art.iterdir()) if art and art.is_dir() else []:
        d = proj / "diagrams"
        if not d.is_dir() or proj.name.startswith("."):
            continue
        files = sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES and not p.name.startswith("."))
        stems = {p.stem.lower() for p in files}
        files += [s for s in sorted(d.glob("*-spec.json")) if s.name[:-len("-spec.json")].lower() not in stems]
        out += files
    return out


def diagram_graph(files):
    import kit_archsys as sysd
    import kit_desk as desk
    graph, written = {}, {}
    n = {"files": len(files), "read": 0, "arrows": 0, "took": 0, "undirected": 0, "unnamed": 0, "loose": 0, "unread": []}
    for f in files:
        try:
            pages = sysd.pages(str(f))
        except desk.Fail:
            n["unread"].append(pathlib.Path(f).name)
            continue
        n["read"] += 1
        for pg in pages:
            for e in pg["edges"]:
                n["arrows"] += 1
                a, b = pg["comps"].get(e.get("from")), pg["comps"].get(e.get("to"))
                if not a or not b:
                    n["loose"] += 1
                    continue
                ka, kb = key(a["name"]), key(b["name"])
                if generic(ka) or generic(kb):
                    n["unnamed"] += 1
                    continue
                heads = e.get("heads", 1)
                if not heads:
                    n["undirected"] += 1
                    continue
                if ka == kb:
                    continue
                written.setdefault(ka, a["name"])
                written.setdefault(kb, b["name"])
                pairs = [(ka, kb), (kb, ka)] if heads == 2 else [(kb, ka)] if FLOWS.search(e.get("label") or "") else [(ka, kb)]
                for who, whom in pairs:
                    graph.setdefault(who, set()).add(whom)
                n["took"] += 1
    return graph, written, n


def _split(v):
    return [x.strip() for x in re.split(r"[;|\n]|,(?!\d)", str(v or "")) if x.strip()]


def links_graph(cols, rows):
    """COLS is {normalized header: header}, ROWS [{normalized header: value}] (kit-cmdb's own reader). A relationships export has a
    parent and a child column, and usually a type ("Depends on::Used by"): the first half is read as what the parent does to the
    child. Any other table is read for columns that hold links: "Depends on", "Runs on", "Used by" and the like, beside a name."""
    graph, written = {}, {}
    n = {"links": 0, "took": 0, "unknown": {}, "kind": ""}
    col = lambda *names: next((c for c in cols for x in names if c == x), None) or next((c for c in cols for x in names if c.startswith(x)), None)  # noqa: E731

    def add(who, whom):
        a, b = key(who), key(whom)
        if not a or not b or a == b:
            return
        written.setdefault(a, " ".join(str(who).split()))
        written.setdefault(b, " ".join(str(whom).split()))
        graph.setdefault(a, set()).add(b)
        n["took"] += 1
    parent, child = col("parent", "source", "from"), col("child", "target", "to")
    if parent and child and parent != child:
        n["kind"] = "relationships"
        kind = col("type", "relationship", "relation", "rel")
        for r in rows:
            p, c = (r.get(parent) or "").strip(), (r.get(child) or "").strip()
            if not p or not c:
                continue
            n["links"] += 1
            t = (r.get(kind) or "").split("::")[0].strip() if kind else "depends on"
            if NEEDS.search(t):
                add(p, c)
            elif GIVES.search(t):
                add(c, p)
            else:
                n["unknown"][t or "(no type)"] = n["unknown"].get(t or "(no type)", 0) + 1
        return graph, written, n
    name = col("name", "ci", "configurationitem", "service", "application", "system") or next(iter(cols), None)
    needs, gives = [c for c in cols if c in LINK_NEEDS and c != name], [c for c in cols if c in LINK_GIVES and c != name]
    if not name or not (needs or gives):
        return graph, written, n
    n["kind"] = "columns"
    for r in rows:
        me = (r.get(name) or "").strip()
        if not me:
            continue
        for c in needs:
            for other in _split(r.get(c)):
                n["links"] += 1
                add(me, other)
        for c in gives:
            for other in _split(r.get(c)):
                n["links"] += 1
                add(other, me)
    return graph, written, n


def cmdb_graph(links=None):
    """(graph, written, [{"from", "links", "took", "unknown"}, and "why" when nothing could be read from it]). LINKS, else CMDB_LINKS in the config (a CSV, or a folder whose newest
    CSV is read), and the newest snapshot kit-cmdb keeps. Nothing there is nothing found, not an error; a file named and unreadable is."""
    import kit_archsys as sysd
    import kit_desk as desk
    cm = sysd.tool("kit-cmdb")
    graph, written, read = {}, {}, []

    def take(text, where):
        cols, rows = cm.read_csv(text)
        g, w, n = links_graph(cols, rows)
        if n["kind"]:
            for a, deps in g.items():
                graph.setdefault(a, set()).update(deps)
            for k, v in w.items():
                written.setdefault(k, v)
            read.append({"from": where, "links": n["links"], "took": n["took"], "unknown": n["unknown"]})
        return bool(n["kind"])
    src = links or cm.setting("CMDB_LINKS")
    if src:
        p = pathlib.Path(src).expanduser()
        if p.is_dir():
            cands = sorted(p.glob("*.csv"), key=lambda f: (f.stat().st_mtime, f.name))
            if not cands:
                raise desk.Fail(f"there's no .csv in {p}, where the CMDB's links are kept")
            p = cands[-1]
        try:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as e:
            raise desk.Fail(f"can't read the CMDB's links at {p} ({e.strerror or type(e).__name__})")
        known = take(text, p.name)
        if not known and not links:
            read.append({"from": p.name, "links": 0, "took": 0, "unknown": {}, "why": "no columns Kit reads as links"})
        if not known and links:
            raise desk.Fail(f"{p.name} has no links Kit can read: a relationships export has parent and child columns (and a type); or a table has a name beside a column such as \"Depends on\" or \"Used by\"")
    try:
        snaps = cm.snapshots()
    except cm.Stop:
        snaps = []
    if snaps:
        try:
            take(pathlib.Path(snaps[-1]).read_text(encoding="utf-8-sig", errors="replace"), f"the snapshot {pathlib.Path(snaps[-1]).name}")
        except OSError as e:
            read.append({"from": f"the snapshot {pathlib.Path(snaps[-1]).name}", "links": 0, "took": 0, "unknown": {}, "why": f"it couldn't be read: {e.strerror or type(e).__name__}"})
    return graph, written, read


def gather(docs=(), diagrams=None, links=None, use_diagrams=True, use_cmdb=True):
    """(graph, written, sources): depends.md and the runbooks, the diagrams (DIAGRAMS, else every project's), the CMDB's links.
    SOURCES is {"said": one sentence, "own": n, "diagrams": {...}, "cmdb": [...]}."""
    import kit_daily as kd
    graph, written = kdep.own_graph(docs)
    own = sum(len(v) for v in graph.values())
    src = {"own": own, "diagrams": None, "cmdb": []}

    def fold(g, w):
        for a, deps in g.items():
            graph.setdefault(a, set()).update(deps)
        for k, v in w.items():
            written.setdefault(k, v)
    if use_diagrams:
        root = kd.library_root()
        files = [pathlib.Path(d).expanduser() for d in diagrams] if diagrams else diagram_files(root if root and pathlib.Path(root).is_dir() else None)
        if files:
            g, w, n = diagram_graph(files)
            fold(g, w)
            src["diagrams"] = n
    if use_cmdb:
        g, w, read = cmdb_graph(links)
        fold(g, w)
        src["cmdb"] = read
    said = []
    d = src["diagrams"]
    if d:
        left = [x for x in ((f"{d['undirected']} with no arrowhead" if d["undirected"] else ""), (f"{d['unnamed']} at a box with no name of its own" if d["unnamed"] else ""),
                            (f"{d['loose']} not attached at both ends" if d["loose"] else "")) if x]
        said.append(f"{d['took']} of the {d['arrows']} arrows in {d['read']} diagram{'s' if d['read'] != 1 else ''}" + (f" (left out: {', '.join(left)})" if left else "")
                    + (f"; {len(d['unread'])} couldn't be read ({', '.join(d['unread'][:3])})" if d["unread"] else ""))
    for c in src["cmdb"]:
        if c.get("why"):
            said.append(f"nothing from the CMDB's {c['from']} ({c['why']})")
            continue
        odd = sum(c["unknown"].values())
        said.append(f"{c['took']} of the CMDB's {c['links']} links in {c['from']}" + (f" ({odd} of a kind Kit doesn't read: {', '.join(sorted(c['unknown'])[:3])})" if odd else ""))
    if said:
        said = ([f"{own} from depends.md and the runbooks named"] if own else []) + said
        src["said"] = "What needs what came from: " + "; ".join(said) + "." + (" An arrow from A to B is read as A needing B, unless its label says data is sent along it." if d else "")
    else:
        src["said"] = ""
    return graph, written, src


# ------------------------------------------------------------------ who does each step
HEADS = ("on-call", "oncall", "team", "engineer", "engineers", "administrator", "administrators", "admin", "admins", "manager", "managers", "owner", "owners", "lead", "leads", "analyst", "analysts",
         "architect", "architects", "officer", "operator", "operators", "desk", "dba", "dbas", "sre", "sres", "noc", "soc", "vendor", "supplier", "commander", "coordinator", "controller", "support",
         "operations", "ops", "duty")
HEAD = re.compile(r"(?i)(?<![\w-])(" + "|".join(sorted((re.escape(h) for h in HEADS), key=len, reverse=True)) + r")(?![\w-])")
NOT_ROLE = set(kdep.STOP) | {"contact", "page", "email", "phone", "raise", "escalate", "inform", "alert", "by", "per", "see", "have", "get", "let", "when", "once", "then", "also", "only", "any", "no",
                             "if", "and", "or", "to", "of", "with", "for", "from", "as"}
SAME = (("administrators", "administrator"), ("admins", "admin"), ("engineers", "engineer"), ("managers", "manager"), ("owners", "owner"), ("leads", "lead"), ("analysts", "analyst"), ("architects", "architect"),
        ("operators", "operator"), ("dbas", "dba"), ("sres", "sre"), ("administrator", "admin"), ("database admin", "dba"), ("site reliability engineer", "sre"), ("help desk", "service desk"),
        ("helpdesk", "service desk"), ("oncall", "on-call"), ("ops", "operations"))          # in this order: the plural first, then the longer way of saying it
NOT_A_ROLE = re.compile(r"(?i)^(?:support|operations|duty|team|owner|lead|manager|admin|engineer|analyst|architect|operator|desk|controller|coordinator|vendor|supplier|officer|commander)$")


def role_key(text):
    k = " ".join(str(text or "").lower().replace("’", "'").split())
    for a, b in SAME:
        k = re.sub(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])", b, k)
    return k


def roles_in(text):
    """[(as written, key)] for the roles TEXT names: a word such as team, engineer, owner, DBA or on-call with the words that say
    which one. "The owner" or "support" with nothing before it names nobody."""
    out, seen, spans = [], set(), []
    for m in HEAD.finditer(text or ""):
        if any(a <= m.start() < b for a, b in spans):
            continue
        before, words, at = text[:m.start()], [], m.start()
        for w in reversed(list(re.finditer(r"[\w.'’&/-]+", before))[-3:]):
            gap = before[w.end():at]
            if gap.strip() or w.group(0).lower() in NOT_ROLE or w.group(0)[-1] in ".,;:":
                break
            words.insert(0, w.group(0))
            at = w.start()
        end = m.end()
        more = re.match(r"\s+(" + "|".join(sorted((re.escape(h) for h in HEADS), key=len, reverse=True)) + r")(?![\w-])", text[end:], re.I)
        while more:                                       # "on-call DBA", "service desk manager": one role
            end += more.end()
            more = re.match(r"\s+(" + "|".join(sorted((re.escape(h) for h in HEADS), key=len, reverse=True)) + r")(?![\w-])", text[end:], re.I)
        raw = text[at:end].strip()
        k = role_key(raw)
        spans.append((at, end))
        if NOT_A_ROLE.match(k) or k in seen:
            continue
        seen.add(k)
        out.append((raw, k))
    return out


def held(kit=None):
    """{role key: as written} for the roles the team map says somebody holds: the owners and backups of kit-teammap duties, and the
    roles of kit-teammap skills (your own note of the team, read for its roles alone; no name leaves it)."""
    import kit_archdocs as ad
    import kit_desk as desk
    out = {}
    try:
        rows = desk.load(ad.store("duties"), "kit-teammap", {"rows": []})["rows"]
    except desk.Fail:
        rows = []
    for r in rows if isinstance(rows, list) else []:
        for f in ("owner", "backup"):
            v = str(r.get(f) or "").strip() if isinstance(r, dict) else ""
            if v:
                out.setdefault(role_key(v), v)
    try:
        people = json.loads((pathlib.Path(kit or desk.kit()) / "feedback" / "skills.json").read_text(encoding="utf-8")).get("people") or []
    except (OSError, ValueError, AttributeError):
        people = []
    for p in people if isinstance(people, list) else []:
        v = str(p.get("role") or "").strip() if isinstance(p, dict) else ""
        if v:
            out.setdefault(role_key(v), v)
    return out


def _words(k):
    return {w for w in re.findall(r"[a-z0-9-]+", k) if w not in ("team", "the", "of", "and")}


def holds(role, have):
    """The team map's role that is ROLE, or "": the same words, or all of one's words in the other ("network" and "network team")."""
    if role in have:
        return have[role]
    mine = _words(role)
    for k, v in have.items():
        theirs = _words(k)
        if mine and theirs and (mine <= theirs or theirs <= mine):
            return v
    return ""


def owners(step_list, have):
    """HAVE is held()'s answer. A step's roles are the ones its own words name, else the ones the heading over it names."""
    none, by = [], {}
    for s in step_list:
        got = roles_in(s["text"]) or roles_in(s.get("under") or "")
        if not got:
            none.append({"step": s["n"], "text": s["text"]})
        for raw, k in got:
            by.setdefault(k, {"role": raw, "steps": []})["steps"].append(s["n"])
    unheld = [dict(v, key=k) for k, v in by.items() if have and not holds(k, have)]
    return {"none": none, "unheld": unheld, "roles": [v["role"] for v in by.values()], "held": len(have)}


def owner_lines(o, steps_n):
    clip = lambda t: t if len(t) <= 130 else t[:127] + "..."  # noqa: E731
    out = []
    if o["none"]:
        out.append(f"Steps that name no role ({len(o['none'])} of {steps_n}): nobody is told it's theirs.")
        out += [f"  Step {x['step']}: \"{clip(x['text'])}\"" for x in o["none"][:12]]
        if len(o["none"]) > 12:
            out.append(f"  and {len(o['none']) - 12} more (--json has them all)")
    else:
        out.append(f"Every one of its {steps_n} steps names a role, or sits under a heading that does.")
    if not o["roles"]:
        return out
    if not o["held"]:
        out.append("The team map names no roles yet (kit-teammap duties set \"SERVICE\" \"DUTY\" --owner ROLE, or kit-teammap skills has \"WHO\" \"SKILL\" --role ROLE), so the roles this runbook names couldn't be checked: "
                   + ", ".join(o["roles"][:10]) + ".")
    elif o["unheld"]:
        out.append(f"Roles it names that nobody on the team map holds ({len(o['unheld'])}):")
        out += [f"  {x['role']}: step{'s' if len(x['steps']) != 1 else ''} {', '.join(str(n) for n in x['steps'][:10])}" for x in o["unheld"]]
    else:
        out.append(f"Every role it names is one the team map has somebody in: {', '.join(o['roles'][:10])}.")
    return out


# ------------------------------------------------------------------ the screens
def cmd_order(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, who = desk.flag(argv, "--json"), desk.flag(argv, "--owners")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail("kit-recovery order RUNBOOK [--owners] [--json]")
    step_list, given, written, p = kdep.read_order(argv[0])
    o = owners(step_list, held()) if who else None
    bad = bool(p["late"] or p["never"] or p["unnamed"] or (o and (o["none"] or o["unheld"])))
    if as_json:
        doc = {"steps": [{k: v for k, v in s.items() if k not in ("where", "under")} for s in step_list], "given": sorted(given), **p, "needs": {k: sorted(v) for k, v in kdep.needs(step_list).items()}}
        if o:
            doc["owners"] = o
        print(json.dumps(doc, indent=1))
        return 1 if bad else 0
    print("\n".join(kdep.order_lines(pathlib.Path(argv[0]).name, step_list, given, written, p) + (owner_lines(o, len(step_list)) if o else [])))
    print(kdep.READ_THE_WORDS + (" A role is a word such as team, engineer, owner or on-call with the words that say which one." if o else ""))
    return 1 if bad else 0


def _outage_args(argv, usage, extra=()):
    import kit_daily as kd
    import kit_desk as desk
    a = {"js": desk.opt(argv, "--json"), "ics": desk.opt(argv, "--ics"), "frm": desk.opt(argv, "--from"), "links": desk.opt(argv, "--links"),
         "no_diagrams": desk.flag(argv, "--no-diagrams"), "no_cmdb": desk.flag(argv, "--no-cmdb")}
    a["days"] = desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 60, True)
    a["docs"], a["diagrams"] = desk.many(argv, "--doc"), desk.many(argv, "--diagram")
    for name in extra:
        a[name.lstrip("-").replace("-", "_")] = desk.opt(argv, name)
    if len(argv) != 1 or argv[0].startswith("--") or not argv[0].strip():
        raise desk.Fail(usage)
    if a["no_diagrams"] and a["diagrams"]:
        raise desk.Fail("--diagram FILE or --no-diagrams, not both")
    a["service"] = " ".join(argv[0].split())
    today = kd.today()
    a["start"] = desk.day_of(a["frm"]) if a["frm"] else kdep.next_monday(today)
    return a


def cmd_outage(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json = desk.flag(argv, "--as-json")
    a = _outage_args(argv, 'kit-recovery outage "SERVICE" [--from DAY] [--days 7] [--doc RUNBOOK]... [--diagram FILE]... [--links FILE] [--no-diagrams] [--no-cmdb] [--json FILE | --ics FILE] [--as-json]')
    graph, written, src = gather(a["docs"], a["diagrams"], a["links"], not a["no_diagrams"], not a["no_cmdb"])
    rep, no_cal = kdep.outage_report(a["service"], a["start"], a["days"], graph, written, a["js"], a["ics"])
    if as_json:
        rep["sources"] = {k: v for k, v in src.items() if k != "said"}
        print(json.dumps(rep, indent=1))
        return 0
    print("\n".join(kdep.outage_lines(rep, no_cal, src["said"])))
    return 0


def find_doc(service, words, root):
    """The files under the library's artifacts whose name holds one of WORDS and every word of SERVICE."""
    art = pathlib.Path(root) / "artifacts" if root else None
    want = [w for w in re.findall(r"[a-z0-9]+", service.lower()) if len(w) > 1]
    out = []
    for f in sorted(art.rglob("*")) if art and art.is_dir() and want else []:
        name = f.stem.lower()
        if f.is_file() and f.suffix.lower() in (".md", ".docx", ".txt") and not any(p.startswith(".") for p in f.relative_to(art).parts) and any(w in name for w in words) \
                and all(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", name) for w in want):
            out.append(f)
    return out


def cmd_tabletop(argv):
    import kit_archmore
    import kit_daily as kd
    import kit_desk as desk
    argv = list(argv)
    write = desk.flag(argv, "--write")
    usage = 'kit-recovery tabletop "SERVICE" [--from DAY] [--days 7] [--runbook FILE] [--design FILE] [--doc RUNBOOK]... [--diagram FILE]... [--links FILE] [--no-diagrams] [--no-cmdb] [--write]'
    a = _outage_args(argv, usage, ("--runbook", "--design"))
    service, f = a["service"], lambda d: kd.fmt(d)  # noqa: E731
    root = kd.library_root()
    root = root if root and pathlib.Path(root).is_dir() else None
    found = {}
    for what, words in (("runbook", ("runbook", "run-book", "playbook", "recovery")), ("design", ("gds", "design", "hld", "lld"))):
        if a[what]:
            found[what] = (pathlib.Path(a[what]).expanduser(), "")
            continue
        got = find_doc(service, words, root)
        found[what] = (got[0], "found by its name") if len(got) == 1 else (None, "none in the library is named for it" if not got else "more than one is named for it: " + ", ".join(g.name for g in got[:4]))
    runbook, design = found["runbook"][0], found["design"][0]
    graph, written, src = gather(a["docs"] + ([str(runbook)] if runbook and str(runbook) not in a["docs"] else []), a["diagrams"], a["links"], not a["no_diagrams"], not a["no_cmdb"])
    rep, no_cal = kdep.outage_report(service, a["start"], a["days"], graph, written, a["js"], a["ics"])
    end = a["start"] + dt.timedelta(days=a["days"] - 1)
    out = [f"# Tabletop: {service} away, {f(a['start'])} to {f(end)}", "",
           f"Made by Kit on {f(kd.today())} for a rehearsal on paper. Three of its answers, put together: what counted on the service, whether its runbook starts anywhere, and the first hour. "
           "A gap here is a gap in the plans, the runbook or the design, and each one is a question for the table.", "", "## 1. What counted on it", ""]
    out += ["    " + ln for ln in kdep.outage_lines(rep, no_cal, src["said"])]
    asks = [f"{e['title']} on {f(dt.date.fromisoformat(e['day']))} counted on it: who tells its owner, and what happens to it?" for e in rep["events"] if e["kind"] in ("go-live", "rehearsal", "demo")][:6]
    out += ["", "## 2. Does the runbook start anywhere, and who does each step?", ""]
    bad = False
    if runbook:
        step_list, given, names, p = kdep.read_order(str(runbook))
        o = owners(step_list, held())
        out += [f"From {runbook.name}" + (f" ({found['runbook'][1]})" if found["runbook"][1] else "") + ":", ""]
        out += ["    " + ln for ln in kdep.order_lines(runbook.name, step_list, given, names, p) + owner_lines(o, len(step_list))]
        w = lambda k: names.get(k, k)  # noqa: E731
        asks += [f"Step {x['step']} needs {w(x['needs'])}, which step {x['made_at']} brings up: what does the team do until then?" for x in p["late"][:4]]
        asks += [f"{w(x['needs'])} is used at step {x['step']} and never brought up: is it there when {service} is away, and who checks?" for x in p["never"][:4]]
        asks += [f"Nobody is named for step {x['step']} (\"{x['text'][:70]}{'...' if len(x['text']) > 70 else ''}\"): whose is it?" for x in o["none"][:4]]
        asks += [f"The runbook leaves step{'s' if len(x['steps']) != 1 else ''} {', '.join(str(n) for n in x['steps'][:6])} to the {x['role']}, a role nobody on the team map holds: who is that today?" for x in o["unheld"][:4]]
        bad = bool(p["late"] or p["never"] or p["unnamed"] or o["none"] or o["unheld"])
    else:
        out.append(f"No runbook was read: {found['runbook'][1]}. `--runbook FILE` names one.")
        asks.append(f"There is no runbook for {service} that Kit could find: is there one, and where?")
        bad = True
    out += ["", "## 3. The first hour", ""]
    if design:
        text, gaps = kit_archmore.card_text(str(design))
        out += [f"From {design.name}" + (f" ({found['design'][1]})" if found["design"][1] else "") + ":", ""]
        out += [re.sub(r"^(#+) ", lambda m: m.group(1) + "# ", ln) for ln in text.splitlines()[2:]]
        asks += [f"The design doesn't say {g}: who decides that in the first hour?" for g in gaps]
        bad = bad or bool(gaps)
    else:
        out.append(f"No design was read: {found['design'][1]}. `--design FILE` names one.")
        asks.append(f"No design for {service} was read, so there's no first-hour card: what would users see, what do we look at first, and whom do we call?")
        bad = True
    out += ["", "## Questions for the table", ""] + ([f"{i}. {q}" for i, q in enumerate(asks, 1)] if asks else ["None came out of the three: the plans that week don't name it, its runbook starts and every step has an owner, and the design says what the first hour needs."])
    out += ["", "Read from" + ("" if no_cal else " the calendar,") + " your to-do list, the library, and the two documents named above. Roles only: no name, address or number is in this packet. " + kdep.READ_THE_WORDS, ""]
    text = "\n".join(out)
    if write:
        slug = re.sub(r"[^a-z0-9]+", "-", service.lower()).strip("-") or "service"
        print(f"Drafted: {desk.draft('tabletop-' + slug, text)}. {len(asks)} question{'s' if len(asks) != 1 else ''} for the table.")
    else:
        print(text)
    return 1 if bad else 0
