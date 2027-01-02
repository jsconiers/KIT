"""kit_archsys: diagrams, inventories, services, and the team (1.9.2). Work content: its records are in the library's operations/
folder; the skills matrix is the one private to you, in Kit's folder.

  cmd_diagram(argv)      kit-cmdb diagram: a diagram against an inventory export, both ways
  cmd_domains(argv)      kit-cmdb domains: directory domains, their owners, controllers, and retirement dates
  cmd_single(argv)       kit-diaglint single: the boxes and links whose loss stops the service
  cmd_flows(argv)        kit-diaglint flows: each arrow's data class, encryption, and control
  cmd_retire(argv)       kit-lifecycle retire: a service on its way out, until nothing uses it
  cmd_duties(argv)       kit-teammap duties: duties with no owner, no backup, or two
  cmd_skills(argv)       kit-teammap skills: the team's skills against what the quarter needs (owner-only)
"""
import io
import csv
import datetime as dt
import importlib.machinery
import importlib.util
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc
import kit_promises as kp


def tool(name):
    p = str(pathlib.Path(__file__).resolve().parent / "bin" / name)
    spec = importlib.util.spec_from_loader(name.replace("-", "_"), importlib.machinery.SourceFileLoader(name.replace("-", "_"), p))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pages(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        got = tool("kit-diagtext").read_diagram(p)["pages"]
    except Exception as e:  # noqa: BLE001 - a file that isn't a diagram is said plainly
        raise desk.Fail(f"can't read {p.name} as a diagram ({type(e).__name__}: {str(e)[:80]})")
    if not any(g["comps"] for g in got):
        raise desk.Fail(f"{p.name} has no labeled boxes")
    return got


def norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def day(iso):
    return kd.fmt(dt.date.fromisoformat(iso))


# ------------------------------------------------------------------ the diagram and the inventory (28)
NAMES = ("name", "ciname", "hostname", "host", "server", "servername", "system", "application", "device", "asset")
PLACE = ("location", "site", "datacenter", "region", "dc")
VERSION = ("version", "osversion", "os", "operatingsystem", "release")


def inventory(path, where, col):
    cm = tool("kit-cmdb")
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    cols, rows = cm.read_csv(p.read_text(encoding="utf-8-sig", errors="replace"))
    if not rows:
        raise desk.Fail(f"{p.name} has no rows")
    if where:
        try:
            q = cm.parse_query(where)
        except Exception as e:  # noqa: BLE001 - kit-cmdb's own words for a filter it can't read
            raise desk.Fail(str(e))
        n, missing = cm.count(rows, q, cols)
        if missing:
            raise desk.Fail(f"no column {', '.join(missing)} in {p.name}")
        rows = [r for r in rows if cm.matches(r, q)]
    pick = lambda names, said=None: norm(said) if said and norm(said) in cols else next((n for n in names if n in cols), None)  # noqa: E731
    name = pick(NAMES, col)
    if not name or col and norm(col) not in cols:
        raise desk.Fail(f"which column has the names? --name COLUMN ({', '.join(cols.values())})")
    return rows, name, pick(PLACE), pick(VERSION)


def name_of(col):
    return {"dc": "data center", "datacenter": "data center"}.get(col, col)


# Words under a box that say what it does or how it's set up, not where it is.
NOT_A_PLACE = set("""active passive primary secondary standby read replica replicas node nodes cluster clustered pair instance instances server servers service
services database db app web api vm vms pod pods container containers windows linux ubuntu rhel oracle cache queue load balancer tier prod production dev test
staging uat dr backup shared internal external public private new existing legacy planned managed hosted ha tls https http https sso mfa version size small medium
large per for and the with only""".split())


SITE_SAID = re.compile(r"(?i)\b(?:site|location|region|data ?cent(?:er|re)|dc)\s*[:=]\s*([\w][\w .-]{1,30})")


def strange_place(b, rows):
    """A place written under a box that the inventory has nowhere, or "" (1.9.3: only places another row had were looked for). It's
    said to be one ("Site: Dayton", "in Dayton"), or it's a line or part of its own: a capital, letters only, three words at most, and
    none of them in what the inventory says about the thing itself."""
    said = SITE_SAID.search(b["under"]) or \
        re.search(r"\b(?:in|at)\s+([A-Z][\w-]+(?: [A-Z][\w-]+){0,2})\s*$", b["under"])
    if said:
        return said.group(1).strip()
    known = {w for r in rows for v in r.values() for w in re.findall(r"[a-z]+", (v or "").lower())} | NOT_A_PLACE
    for part in re.split(r"[\n,;|()/]+", b["under"]):
        words = part.split()
        if 0 < len(words) <= 3 and all(re.fullmatch(r"[A-Z][a-z]{2,}\.?", w) for w in words) and not {w.lower().strip(".") for w in words} & known:
            return " ".join(words)
    return ""


def cmd_diagram(argv):
    exp, where, col, as_json = desk.opt(argv, "--export"), desk.opt(argv, "--where"), desk.opt(argv, "--name"), desk.flag(argv, "--json")
    if not argv or not exp:
        raise desk.Fail('kit-cmdb diagram DIAGRAM... --export INVENTORY.csv [--where "app=Atlas; status!=Retired"] [--name COLUMN]')
    rows, name, place, ver = inventory(exp, where, col)
    inv = {}
    for r in rows:
        inv.setdefault(norm(r.get(name)), []).append(r)
    inv.pop("", None)
    boxes = {}
    for d in argv:
        for pg in pages(d):
            for c in pg["comps"].values():
                boxes.setdefault(norm(c["name"]), {"name": c["name"], "say": (c["label"] + " " + c["sub"]).strip(), "under": c["sub"], "mult": c["mult"], "at": f"{pg['file']}, {pg['page']}"})
    used, only, short, differ, check = set(), [], [], [], []
    for k, b in sorted(boxes.items()):
        hit = {k} & set(inv) or {i for i in inv if len(k) > 3 and len(i) > 3 and (re.fullmatch(re.escape(k) + r"\d{1,4}[a-z]?", i) or re.fullmatch(re.escape(i) + r"\d{1,4}[a-z]?", k))}
        if not hit:
            words = {w for w in re.findall(r"[a-z0-9]{3,}", b["name"].lower())}
            hit = {i for i, rs in inv.items() if words and len(words) > 1 and words <= set(re.findall(r"[a-z0-9]{3,}", (rs[0].get(name) or "").lower()))}
        used |= hit
        got = [r for i in hit for r in inv[i]]
        if not got:
            only.append(b)
            continue
        if b["mult"] > 1 and len(got) != b["mult"]:
            short.append((b, len(got)))
        say = b["say"].lower()
        if place:
            sites = {(r.get(place) or "").strip() for rs in inv.values() for r in rs} - {""}
            told = SITE_SAID.search(b["under"])                  # what the box says is its site, before any place in its own name (1.9.4)
            there = told.group(1).lower() if told else re.sub(rf"(?<!\w){re.escape(b['name'].lower())}(?!\w)", " ", say)
            named = {s for s in sites if re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", there)}
            real = {(r.get(place) or "").strip() for r in got} - {""}
            if named and real - named:
                differ.append((b, f"the diagram says {', '.join(sorted(named))}; the inventory says {', '.join(sorted(real))}"))
            elif real and not named:
                odd = strange_place(b, got)
                if odd:
                    check.append((b, f"the diagram says {odd}, which is no {name_of(place)} in the inventory; it has {', '.join(sorted(real))}"))
        if ver:
            for r in got:
                has, cell = re.findall(r"\b(?:v|version\s*)?(\d{4}|\d+(?:\.\d+)+|\d+)\b", re.sub(re.escape(b["name"].lower()), " ", say)), (r.get(ver) or "").lower()
                nums = re.findall(r"\d+(?:\.\d+)*", cell)
                product = {w for w in re.findall(r"[a-z]{3,}", cell)} & {w for w in re.findall(r"[a-z]{3,}", say)}
                if has and nums and product and not any(h == n or n.startswith(h + ".") or h.startswith(n + ".") for h in has for n in nums):
                    differ.append((b, f"the diagram says {has[0]}; the inventory has {r.get(name)} at {r.get(ver)}"))
                    break
    missing = [inv[i][0].get(name) for i in sorted(set(inv) - used)]
    if as_json:
        print(json.dumps({"only_in_diagram": [b["name"] for b in only], "only_in_inventory": missing, "counts": [[b["name"], b["mult"], n] for b, n in short], "differ": [[b["name"], w] for b, w in differ], "to_check": [[b["name"], w] for b, w in check]}, indent=1, ensure_ascii=False))
        return 1 if only or missing or short or differ or check else 0
    print(f"{desk.plural(len(boxes), 'box', 'boxes')} in {desk.plural(len(argv), 'diagram')} against {desk.plural(sum(map(len, inv.values())), 'inventory row')}: {len(boxes) - len(only)} found.")
    for title, got in (("In the diagram, not in the inventory (planned, renamed, or outside the filter)", [f"{b['name']} ({b['at']})" for b in only]), ("In the inventory, not in a diagram", missing),
                       ("A different number", [f"{b['name']}: {b['mult']} drawn, {n} in the inventory" for b, n in short]), ("A different place or version", [f"{b['name']}: {w}" for b, w in differ]), ("Maybe a different place: look", [f"{b['name']}: {w}" for b, w in check])):
        if got:
            print(f"{title}:")
            for g in got[:40]:
                print(f"  {g}")
            if len(got) > 40:
                print(f"  and {len(got) - 40} more")
    return 1 if only or missing or short or differ or check else 0


# ------------------------------------------------------------------ directory domains (29)
def cmd_domains(argv):
    path, prog = ad.store("domains"), "kit-cmdb"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("set", "from", "drop", "used") else "list"
    if sub == "from":
        if len([a for a in argv if a != "--check"]) != 1 or not pathlib.Path(next(a for a in argv if a != "--check")).expanduser().is_file():
            raise desk.Fail(f"{prog} domains from FILE.csv [--check] (columns like domain, owner, dcs, retires, forest)")
        p = pathlib.Path(next(a for a in argv if a != "--check")).expanduser()
        text, look = p.read_text(encoding="utf-8-sig", errors="replace"), desk.flag(argv, "--check")
        heads = next(csv.reader(io.StringIO(text)), [])
        plain = [norm(h) for h in heads if norm(h)]
        twice = sorted({h.strip() for h in heads if plain.count(norm(h)) > 1})
        if twice:                                            # the second would quietly take the first one's place (1.9.4)
            raise desk.Fail(f"{p.name} has more than one column called {', '.join(twice)}, so nothing was taken in: give each its own name")
        cols, rows = tool("kit-cmdb").read_csv(text)
        at = columns(cols, DOMAIN_COLUMNS, ("name",))
        if "name" not in at:
            raise desk.Fail(f"no column of {p.name} is the domain's name. It has {', '.join(cols.values()) or 'none'}: head the right one Domain")
        got, wrong = {}, []
        for n, r in enumerate(rows, 2):                      # every row looked at before anything is saved (1.9.3)
            f = {k: (r.get(c) or "").strip() for k, c in at.items()}
            if not f["name"]:
                wrong += [f"row {n} has no domain"] if any(f.values()) else []
                continue
            try:
                x = domain_fields(f["name"], *(f.get(k, "") for k in ("owner", "dcs", "retires", "forest")))
            except desk.Fail as e:
                wrong.append(f"row {n}: {e}")
                continue
            if got.setdefault(x["name"], (n, x))[1] != x:
                wrong.append(f"rows {got[x['name']][0]} and {n} both have {x['name']}, and they differ")
        if wrong or not got:
            raise desk.Fail(f"nothing was taken in from {p.name}: " + ("; ".join(wrong[:6]) + (f"; and {len(wrong) - 6} more" if len(wrong) > 6 else "") if wrong else "no domain in it"))
        if look:
            print(f"{desk.plural(len(got), 'domain')} in {p.name}, by " + ", ".join(f"{k} from {cols[c]!r}" for k, c in at.items()) + ". Nothing was taken in: without --check it is.")
            return 0
        d = desk.load(path, prog, {"rows": []}, True)
        for _n, x in got.values():
            put_domain(d, x, p.name)
        desk.save(path, d, prog)
        print(f"{desk.plural(len(got), 'domain')} taken in from {p.name}, by " + ", ".join(f"{k} from {cols[c]!r}" for k, c in at.items()) + ".")
        return 0
    if sub == "set":
        own, dcs, ret, forest, src = (desk.opt(argv, "--" + k) for k in ("owner", "dcs", "retires", "forest", "source"))
        if len(argv) != 1:
            raise desk.Fail(f'{prog} domains set corp.example.com [--owner ROLE] [--dcs N] [--retires DATE|no] [--forest F] [--source "Q-14 answer"]')
        new = domain_fields(argv[0], own, dcs, ret, forest)
        d = desk.load(path, prog, {"rows": []}, True)
        x = put_domain(d, new, src or "said by you")
        desk.save(path, d, prog)
        print(f"{x['name']}: " + _said(x))
        return 0
    if sub == "drop":
        d = desk.load(path, prog, {"rows": []}, True)
        x = desk.find(d["rows"], " ".join(argv), "domain")
        d["rows"].remove(x)
        desk.save(path, d, prog)
        print(f"Dropped {x['name']}.")
        return 0
    rows = desk.load(path, prog, {"rows": []})["rows"]
    if sub == "used":                                      # which documents name one, and what they say that the register doesn't
        if not rows:
            raise desk.Fail("no domains yet")
        n = 0
        for _pr, f, blocks in ad.each():
            for x in rows:
                for b in blocks:
                    if not re.search(rf"(?i)(?<![\w.-]){re.escape(x['name'])}(?![\w-])", b.text):
                        continue
                    say = [f"{m.group(1)} domain controllers, not {x['dcs']}" for m in re.finditer(r"(?i)\b(\d+)\s+(?:domain controllers?|DCs?)\b", b.text) if x["dcs"] and int(m.group(1)) != x["dcs"]]
                    if x["retires"] and x["retires"] <= kd.today().isoformat() and not re.search(r"(?i)retir|decom", b.text):
                        say.append(f"it was due to retire {day(x['retires'])}")
                    n += len(say)
                    print(f"{ad.rel(f)}, {b.where}: {x['name']}" + (": " + "; ".join(say) if say else ""))
        return 1 if n else 0
    desk.done(argv, f"{prog} domains [set | from | used | drop]")
    for x in sorted(rows, key=lambda r: (r["retires"] or "9", r["name"])):
        print(f"{x['name']}: {_said(x)}")
    gaps = [x["name"] for x in rows if not x["owner"]]
    if gaps:
        print("No owner: " + ", ".join(gaps))
    if not rows:
        print(f"No domains yet: {prog} domains set corp.example.com --owner ROLE --dcs 4")
    return 0


def _said(x):
    late = x["retires"] and x["retires"] < kd.today().isoformat()
    return "; ".join([x["owner"] or "no owner", desk.plural(x["dcs"], "domain controller") if x["dcs"] is not None else "controllers not known", (("past its retirement date, " if late else "retires ") + day(x["retires"])) if x["retires"] else "no retirement date"]
                     + ([f"forest {x['forest']}"] if x["forest"] else []) + [f"from {x['source']}, {day(x['on'])}"])


DOMAIN_COLUMNS = {"name": ("domain", "domainname", "dnsname", "fqdn", "name"), "owner": ("owner", "ownername", "domainowner", "businessowner", "ownedby"),
                  "dcs": ("dcs", "dc", "domaincontrollers", "controllers", "dccount", "numberofdcs"), "forest": ("forest", "forestname"),
                  "retires": ("retires", "retire", "retirement", "retirementdate", "decom", "decommission", "decomdate", "endoflife")}


def columns(cols, wanted, exact=()):
    """{field: the column that has it}: a heading that is one of its names, in the order they're listed, and only then one that has
    one of its longer names in it (never for a field in EXACT: "Domain group" isn't the domain). No column is taken twice, so where they stand in the file changes nothing (1.9.3)."""
    out = {f: next(n for n in names if n in cols) for f, names in wanted.items() if any(n in cols for n in names)}
    for f, names in wanted.items():
        if f not in out and f not in exact:
            near = sorted({c for c in cols if c not in out.values() and any(len(n) > 4 and n in c for n in names)})
            if len(near) == 1:
                out[f] = near[0]
    return out


def domain_fields(name, own="", dcs=None, ret=None, forest=""):
    """What's kept about a domain, from what was typed or read: None for what wasn't said."""
    name = name.strip().lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*", name):
        raise desk.Fail(f"not a domain name: {name!r}")
    n = desk.number(dcs, "--dcs", 0, 10000, True) if dcs not in (None, "") else None
    r = "" if ret and ret.strip().lower() in ("no", "none", "never") else desk.day_of(ret, past=bool(re.search(r"\d{4}", ret))).isoformat() if ret else None
    return {"name": name, "owner": own or None, "dcs": n, "retires": r, "forest": forest or None}


def put_domain(d, new, src):
    x = next((x for x in d["rows"] if x["name"] == new["name"]), None)
    if x is None:
        x = {"id": max([y["id"] for y in d["rows"]] or [0]) + 1, "name": new["name"], "owner": "", "dcs": None, "retires": "", "forest": ""}
        d["rows"].append(x)
    x.update({k: v for k, v in new.items() if v is not None})
    x.update(source=src[:80], on=kd.today().isoformat())
    return x


# ------------------------------------------------------------------ single points of failure (30)
SPARE = re.compile(r"(?i)\b(?:clusters?|clustered|pool|pair|ha|redundant|active[-/ ](?:active|passive|standby)|always ?on|replica\w*|farm|stack|mirror\w*|dual)\b")
COVER = re.compile(r"(?i)\b(?:failover|fails? over|redundan\w+|standby|replica\w*|cluster\w*|second (?:site|node|instance)|high availability|restor\w+|backup|rebuil\w+|spare|accept(?:ed|s)? (?:the )?risk)\b")
PEOPLE = re.compile(r"(?i)\b(?:users?|clients?|customers?|browser|internet|staff|traders?|members?|workstations?|laptops?|callers?|consumers?)\b")


def cuts(nodes, edges):
    """(articulation points, bridges) of an undirected graph with parallel links kept (two links between two boxes aren't a bridge)."""
    near = {n: [] for n in nodes}
    for i, (a, b) in enumerate(edges):
        near[a].append((b, i))
        near[b].append((a, i))
    seen, low, art, bridge, clock = {}, {}, set(), set(), 0
    for start in nodes:
        if start in seen:
            continue
        seen[start] = low[start] = clock = clock + 1
        stack, kids = [(start, None, iter(near[start]))], 0
        while stack:
            n, via, it = stack[-1]
            step = next(it, None)
            if step is None:
                stack.pop()
                if stack:
                    up = stack[-1][0]
                    low[up] = min(low[up], low[n])
                    if low[n] > seen[up]:
                        bridge.add(via)
                    if up != start and low[n] >= seen[up]:
                        art.add(up)
                continue
            m, i = step
            if i == via:
                continue
            if m in seen:
                low[n] = min(low[n], seen[m])
            else:
                seen[m] = low[m] = clock = clock + 1
                kids += n == start
                stack.append((m, i, iter(near[m])))
        if kids > 1:
            art.add(start)
    return art, bridge


def cmd_single(argv):
    docf, frm, to = desk.opt(argv, "--doc"), desk.opt(argv, "--from"), desk.opt(argv, "--to")
    if not argv:
        raise desk.Fail('kit-diaglint single DIAGRAM... [--doc GDS.docx] [--from "Users"] [--to "Orders database"]')
    blocks, open_ = ad.read(docf) if docf else [], 0
    text = [(b.where, s) for b in blocks for s in doc.sentences(b.text)]
    for d in argv:
        for pg in pages(d):
            comps = {i: c for i, c in pg["comps"].items()}
            # boxes that are one thing drawn several times (web1, web2) stand in for each other: they become one box with spares
            group = {}
            for i, c in comps.items():
                stem = re.sub(r"[\s_-]*(?:#?\d{1,3}|[ab])$", "", c["name"].lower()).strip()
                group.setdefault(stem if stem and stem != c["name"].lower() else c["name"].lower() + "|" + i, []).append(i)
            of, spare, label = {}, set(), {}
            for g, ids in group.items():
                links = [{e["to"] if e["from"] == i else e["from"] for e in pg["edges"] if i in (e["from"], e["to"])} for i in ids]
                same = len(ids) > 1 and bool(set.intersection(*links)) if links else False
                for i in ids:
                    key = ids[0] if same else i
                    of[i] = key
                    label.setdefault(key, comps[i]["name"] if not same else re.sub(r"[\s_-]*(?:#?\d{1,3}|[aAbB])$", "", comps[i]["name"]))
                    if same or comps[i]["mult"] > 1 or SPARE.search(comps[i]["label"] + " " + comps[i]["sub"]):
                        spare.add(key)
            nodes = set(of.values())
            edges = [(of[e["from"]], of[e["to"]], e) for e in pg["edges"] if e["from"] in of and e["to"] in of and of[e["from"]] != of[e["to"]]]
            if not edges:
                print(f"{pg['file']}, {pg['page']}: no link joins two boxes, so there's nothing to follow")
                continue
            ends = lambda want, rx: {n for n in nodes if want and want.lower() in label[n].lower()} or ({n for n in nodes if rx and rx.search(label[n])} if not want else set())  # noqa: E731
            src, dst = ends(frm, PEOPLE), ends(to, None)
            for w, got in ((frm, src), (to, dst)):
                if w and not got:
                    raise desk.Fail(f"no box named {w!r} on {pg['page']}")
            art, bridge = cuts(sorted(nodes), [(a, b) for a, b, _e in edges])

            def reach(starts, without=None, cut=None):
                seen, todo = set(starts) - {without}, [s for s in starts if s != without]
                while todo:
                    n = todo.pop()
                    for i, (a, b, _e) in enumerate(edges):
                        if i != cut and n in (a, b):
                            m = b if n == a else a
                            if m not in seen and m != without:
                                seen.add(m)
                                todo.append(m)
                return seen
            rows = []
            whole = reach(src) if src else nodes
            for n in sorted(nodes - src, key=lambda n: label[n]):
                if n in spare:
                    continue
                if src:
                    lost = {x for x in whole - {n} if x not in reach(src, without=n)} - src
                    stops = n in dst or bool(lost & dst) if dst else bool(lost) or n in whole and not {m for a, b, _e in edges for m in (a, b) if n in (a, b)} - src - {n}
                else:
                    lost, stops = set(), n in art
                if stops:
                    rows.append((label[n], "box", sorted(label[x] for x in lost), n))
            for i, (a, b, e) in enumerate(edges):
                if i in bridge and not (src and reach(src, cut=i) >= whole):
                    if dst and reach(src, cut=i) >= dst & whole:
                        continue
                    name = f"{label[a]} to {label[b]}" + (f" ({e['label']})" if e["label"] else "")
                    if not re.search(r"(?i)\b(?:dual|redundant|x2|2x|pair|bond\w*|lag)\b", e["label"] or ""):
                        rows.append((name, "link", [], None))
            print(f"{pg['file']}, {pg['page']}: {desk.plural(len(nodes), 'box', 'boxes')}, {desk.plural(len(edges), 'link')}" + (f", from {', '.join(sorted(label[s] for s in src))}" if src else "") + (f", {len(spare)} drawn with a spare" if spare else ""))
            for name, kind, lost, _n in rows:
                said = [(w, s) for w, s in text if norm(name.split(" to ")[0].split(" (")[0]) and norm(name.split(" (")[0].split(" to ")[0]) in norm(s) and COVER.search(s)] if kind == "box" else \
                    [(w, s) for w, s in text if all(norm(x) in norm(s) for x in name.split(" (")[0].split(" to ")) and COVER.search(s)]
                covered = f" The document says how ({said[0][0]}): \"{kd.clip(said[0][1], 110)}\"" if said else " The document doesn't say how it's covered." if docf else ""
                open_ += not said
                print(f"  {'Box' if kind == 'box' else 'Link'}: {name}." + (f" Without it, {', '.join(lost[:6])}{' and more' if len(lost) > 6 else ''} can't be reached." if lost else "") + covered)
            if not rows:
                print("  Nothing here stops the service alone, as it's drawn.")
    print("From the drawing alone: a box that hides its own spare, or shares a rack with one, isn't seen.")
    return 1 if open_ else 0


# ------------------------------------------------------------------ data flows and their controls (32)
CLASS = re.compile(r"(?i)\b(public|internal|confidential|restricted|secret|pii|pci|phi|personal data|non-?public)\b")
ENC = re.compile(r"(?i)\b(tls(?: ?1\.\d)?|https|mtls|sftp|ftps|ssh|ldaps|ipsec|vpn|kerberos|encrypted|aes(?:-?\d+)?|wss|smb ?3|jdbcs)\b")
BARE = re.compile(r"(?i)\b(http|ftp|telnet|ldap|smtp|unencrypted|clear ?text|smb ?1|snmp ?v?[12])\b")
CONTROL = re.compile(r"(?i)\b(firewall|waf|proxy|gateway|dlp|mfa|sso|saml|oauth|token\w*|mask\w*|allow-?list|private ?link|private endpoint|approval|signed|api key|certificate|rbac|iam)\b")


def cmd_flows(argv):
    docf, as_csv = desk.opt(argv, "--doc"), desk.opt(argv, "--csv")
    if not argv:
        raise desk.Fail("kit-diaglint flows DIAGRAM... [--doc GDS.docx] [--csv OUT.csv]")
    sents = [s for b in (ad.read(docf) if docf else []) for s in ([" | ".join(b.cells)] if getattr(b, "cells", None) else doc.sentences(b.text))]
    rows = []
    for d in argv:
        for pg in pages(d):
            for e in pg["edges"]:
                a, b = pg["comps"].get(e["from"]), pg["comps"].get(e["to"])
                if not a or not b:
                    rows.append((pg["page"], a["name"] if a else "(nothing)", b["name"] if b else "(nothing)", e["label"], "", "", "", "it isn't attached at both ends"))
                    continue
                near = [s for s in sents if norm(a["name"]) in norm(s) and norm(b["name"]) in norm(s)]
                say = " ".join([e["label"] or ""] + near)
                cl, enc, bare, ctl = CLASS.search(say), ENC.search(say), BARE.search(e["label"] or "") or (BARE.search(" ".join(near)) if near else None), CONTROL.search(say)
                if enc and bare and enc.start() != bare.start() and not re.search(r"(?i)" + re.escape(bare.group(0)) + r"(?!s)", re.sub(re.escape(enc.group(0)), " ", say)):
                    bare = None
                miss = ["no data class"] * (not cl) + ([f"{bare.group(0)} isn't encrypted"] if bare and not enc else ["no encryption named"] if not enc else []) + ["no control named"] * (not ctl)
                rows.append((pg["page"], a["name"], b["name"], e["label"], cl.group(0) if cl else "", enc.group(0) if enc else "", ctl.group(0) if ctl else "", "; ".join(miss)))
    if not rows:
        raise desk.Fail("no arrows found")
    bad = [r for r in rows if r[7]]
    if as_csv:
        safe = lambda v: "'" + v if v[:1] in "=+-@" else v  # noqa: E731
        # in place: the list you named with --csv, made again by asking
        with open(pathlib.Path(as_csv).expanduser(), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["page", "from", "to", "label", "data class", "encryption", "control", "to settle"])
            w.writerows([safe(str(c or "")) for c in r] for r in rows)
        print(f"Written: {as_csv}")
    for r in sorted(rows, key=lambda r: -len(r[7])):
        print(f"  {r[1]} to {r[2]}" + (f" ({kd.clip(r[3], 40)})" if r[3] else "") + ": " + (r[7] if r[7] else f"{r[4]}, {r[5]}, {r[6]}"))
    print(f"{desk.plural(len(rows), 'flow')}; {len(bad)} with something to settle." + ("" if docf else " --doc GDS.docx reads what the text says about each."))
    return 1 if bad else 0


# ------------------------------------------------------------------ a service on its way out (42)
STEPS = ("users", "data", "support", "signoff")


def cmd_retire(argv):
    path, prog = ad.store("retirements"), "kit-lifecycle"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("new", "user", "moved", "data", "support", "signoff", "seen", "off") else "list"
    if sub == "new":
        why, by, own = desk.opt(argv, "--decision", ""), desk.opt(argv, "--by"), desk.opt(argv, "--owner")
        name = " ".join(argv).strip()
        if not name or not own or not by:
            raise desk.Fail(f'{prog} retire new "SERVICE" --owner ROLE --by DATE [--decision ADR-0012]')
        d = desk.load(path, prog, {"rows": []}, True)
        if any(r["name"].lower() == name.lower() and not r["off"] for r in d["rows"]):
            raise desk.Fail(f"{name} is on the list")
        d["rows"].append({"id": desk.new_id(d), "name": name[:100], "owner": own[:60], "by": desk.day_of(by).isoformat(), "decision": why[:60], "on": kd.today().isoformat(), "users": [], "data": [], "support": "", "signoff": "",
                          "seen": [], "off": ""})
        desk.save(path, d, prog)
        print(f"{name}: off by {day(d['rows'][-1]['by'])}. Who still uses it? {prog} retire user \"{name}\" \"WHO\"")
        return 0
    if sub != "list":
        ends, hold = desk.opt(argv, "--ends"), desk.opt(argv, "--hold-until")
        on = desk.opt(argv, "--on")
        d = desk.load(path, prog, {"rows": []}, True)
        live = [r for r in d["rows"] if not r["off"]]
        if not argv:
            raise desk.Fail(f'{prog} retire {sub} "SERVICE" ...')
        x, rest, today = desk.find(live, argv[0], "service"), " ".join(argv[1:]).strip(), (desk.day_of(on, past=True) if on else kd.today()).isoformat()
        if sub == "user":
            if not rest:
                raise desk.Fail(f'{prog} retire user "SERVICE" "WHO"')
            x["users"].append({"who": rest[:100], "gone": ""})
        elif sub == "moved":
            u = desk.find([u for u in x["users"] if not u["gone"]], rest, "user", "who")
            u["gone"] = today
        elif sub == "data":
            if rest.lower().startswith("done"):
                desk.find([t for t in x["data"] if not t["done"]], rest[4:].strip(), "data", "what")["done"] = today
            elif not rest:
                raise desk.Fail(f'{prog} retire data "SERVICE" "WHAT, AND WHERE IT GOES" [--hold-until DATE] | data "SERVICE" "done WHAT"')
            else:
                x["data"].append({"what": rest[:200], "hold": desk.day_of(hold).isoformat() if hold else "", "done": ""})
        elif sub == "support":
            x["support"] = desk.day_of(ends or rest).isoformat()
        elif sub == "signoff":
            if not rest:
                raise desk.Fail(f'{prog} retire signoff "SERVICE" "WHO"')
            left = [u["who"] for u in x["users"] if not u["gone"]]
            if left:
                raise desk.Fail(f"still used by {', '.join(left)}: move them first")
            x["signoff"] = f"{rest[:60]}, {day(today)}"
        elif sub == "seen":
            x["seen"].append({"what": (rest or "activity")[:200], "on": today})
        elif sub == "off":
            left = _left(x)
            if left:
                raise desk.Fail(f"not yet: {'; '.join(left)}")
            x["off"] = today
        desk.save(path, d, prog)
        print(f"{x['name']}: " + (f"off {day(x['off'])}." if x["off"] else "; ".join(_left(x)) or "ready to turn off."))
        return 0
    if desk.flag(argv, "--brief"):
        if kd.library_root():
            rows = [r for r in desk.load(path, prog, {"rows": []})["rows"] if not r["off"] and (r["by"] <= (kd.today() + dt.timedelta(days=30)).isoformat())]
            if rows:
                print("Services to turn off [work]\n" + "\n".join(f"- [work] {r['name']}, by {day(r['by'])}: {'; '.join(_left(r)) or 'ready'}" for r in rows[:6]))
        return 0
    desk.done(argv, f"{prog} retire [new | user | moved | data | support | signoff | seen | off]")
    rows = [r for r in desk.load(path, prog, {"rows": []})["rows"] if not r["off"]]
    for r in sorted(rows, key=lambda r: r["by"]):
        print(f"{r['name']} ({r['owner']}), off by {day(r['by'])}" + (" LATE" if r["by"] < kd.today().isoformat() else "") + (f", {r['decision']}" if r["decision"] else ""))
        for x in _left(r) or ["ready to turn off"]:
            print(f"  {x}")
    if not rows:
        print(f'None on the way out: {prog} retire new "SERVICE" --owner ROLE --by DATE')
    return 0


def _left(x):
    out, t = [], kd.today().isoformat()
    u = [u["who"] for u in x["users"] if not u["gone"]]
    out += [f"still used by {', '.join(u)}"] if u else ["nobody has listed who uses it"] if not x["users"] else []
    out += [f"data to move or keep: {d['what']}" + (f" (hold until {day(d['hold'])})" if d["hold"] else "") for d in x["data"] if not d["done"]]
    out += [f"data held until {day(d['hold'])}: {d['what']}" for d in x["data"] if d["done"] and d["hold"] > t]
    out += [f"support is owed until {day(x['support'])}"] if x["support"] > t else []
    last = max((s["on"] for s in x["seen"]), default="")
    if last and (dt.date.fromisoformat(t) - dt.date.fromisoformat(last)).days < 30:
        out.append(f"it still showed activity {day(last)}: {x['seen'][-1]['what']}")
    out += ["the owner hasn't signed off"] if not x["signoff"] else []
    return out


# ------------------------------------------------------------------ responsibility gaps (35)
def cmd_duties(argv):
    path, prog = ad.store("duties"), "kit-teammap"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("set", "from", "drop") else "list"
    if sub == "set":
        own, back, src = desk.opt(argv, "--owner", ""), desk.opt(argv, "--backup", ""), desk.opt(argv, "--source", "you")
        if len(argv) != 2:
            raise desk.Fail(f'{prog} duties set "SERVICE" "DUTY" [--owner TEAM-OR-ROLE] [--backup TEAM-OR-ROLE] [--source "WHERE IT SAYS SO"]')
        d = desk.load(path, prog, {"rows": []}, True)
        _duty(d, argv[0], argv[1], own, back, src)
        desk.save(path, d, prog)
        print(f"{argv[0]}, {argv[1]}: {own or 'no owner'}" + (f", {back} behind them" if back else ", no backup") + ".")
        return 0
    if sub == "from":
        if len(argv) != 1 or not pathlib.Path(argv[0]).expanduser().is_file():
            raise desk.Fail(f"{prog} duties from FILE.csv (columns: service, duty, owner, backup)")
        p = pathlib.Path(argv[0]).expanduser()
        cols, rows = tool("kit-cmdb").read_csv(p.read_text(encoding="utf-8-sig", errors="replace"))
        # A heading that is the word itself, then one that holds it (1.10): "service owner" isn't the service, nor "backup owner" the owner.
        heads = lambda ks: [k for x in ks for k in cols if k == x] or [k for x in ks for k in cols if x in k]  # noqa: E731
        g = lambda r, *ks: next((r[k].strip() for k in heads(ks) if r.get(k, "").strip()), "")  # noqa: E731
        d, n = desk.load(path, prog, {"rows": []}, True), 0
        for r in rows:
            s, t = g(r, "service", "system"), g(r, "duty", "task", "activity", "responsib")
            if s and t:
                _duty(d, s, t, g(r, "owner", "accountable", "primary"), g(r, "backup", "secondary", "deputy"), p.name)
                n += 1
        if not n:
            raise desk.Fail("no service and duty columns found")
        desk.save(path, d, prog)
        print(f"{desk.plural(n, 'duty', 'duties')} from {p.name}.")
        return 0
    if sub == "drop":
        if len(argv) not in (1, 2):
            raise desk.Fail(f'{prog} duties drop "SERVICE" ["DUTY"]')
        d = desk.load(path, prog, {"rows": []}, True)
        keep = [r for r in d["rows"] if not (r["service"].lower() == argv[0].lower() and (len(argv) == 1 or r["duty"].lower() == argv[1].lower()))]
        n = len(d["rows"]) - len(keep)
        if not n:
            raise desk.Fail(f"no duty kept for {' / '.join(argv)} ({prog} duties lists them)")
        d["rows"] = keep
        desk.save(path, d, prog)
        print(f"{n} dropped.")
        return 0
    desk.done(argv, f"{prog} duties [set | from | drop]")
    rows, by = desk.load(path, prog, {"rows": []})["rows"], {}
    for r in rows:
        by.setdefault((r["service"].lower(), " ".join(sorted(kp.words(r["duty"]))) or r["duty"].lower()), []).append(r)
    none, alone, two = [], [], []
    for rs in by.values():
        owners = {r["owner"].lower(): r for r in rs if r["owner"]}
        x = rs[0]
        if not owners:
            none.append(f"{x['service']}: {x['duty']}")
        elif len(owners) > 1:
            two.append(f"{x['service']}: {x['duty']} (" + "; ".join(f"{r['owner']}, says {r['source']}" for r in owners.values()) + ")")
        elif not any(r["backup"] for r in rs):
            alone.append(f"{x['service']}: {x['duty']} (only {x['owner'] or next(iter(owners.values()))['owner']})")
    usual = {}
    for r in rows:
        usual.setdefault(" ".join(sorted(kp.words(r["duty"]))), {"say": r["duty"], "at": set()})["at"].add(r["service"].lower())
    svcs = {r["service"].lower(): r["service"] for r in rows}
    unsaid = [f"{svcs[s]}: {u['say']} (named for {len(u['at'])} other services)" for u in usual.values() if len(u["at"]) >= max(2, .6 * len(svcs)) for s in sorted(set(svcs) - u["at"])]
    for title, got in (("Nobody owns", none), ("Two each named as the owner", two), ("One owner and no backup", alone), ("Nobody has said", unsaid)):
        if got:
            print(f"{title}:")
            for g in sorted(got):
                print(f"  {g}")
    print(f"{desk.plural(len(by), 'duty', 'duties')} across {desk.plural(len(svcs), 'service')}." if rows else f'No duties yet: {prog} duties set "SERVICE" "DUTY" --owner TEAM, or {prog} duties from FILE.csv')
    return 1 if none or two else 0


def _duty(d, service, duty, own, back, src):
    x = next((r for r in d["rows"] if r["service"].lower() == service.lower() and r["duty"].lower() == duty.lower() and r["source"].lower() == src.lower()), None)
    if x is None:
        x = {"service": service[:80], "duty": duty[:120], "source": src[:80]}
        d["rows"].append(x)
    x.update(owner=own[:80], backup=back[:80])


# ------------------------------------------------------------------ the team's skills (37)
def cmd_skills(argv):
    path, prog = desk.kit() / "feedback" / "skills.json", "kit-teammap"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("has", "cert", "need", "drop") else "list"
    if sub in ("has", "cert"):
        role, lvl, exp = desk.opt(argv, "--role"), desk.opt(argv, "--level", "3"), desk.opt(argv, "--expires")
        if len(argv) != 2:
            raise desk.Fail(f'{prog} skills has "WHO" "SKILL" --level 1-4 [--role ROLE] | skills cert "WHO" "CERTIFICATION" [--expires DATE]')
        d = _skills(path, prog, True)
        p = next((p for p in d["people"] if p["name"].lower() == argv[0].lower()), None)
        if p is None:
            p = {"name": argv[0][:60], "role": "", "skills": {}, "certs": {}}
            d["people"].append(p)
        if role:
            p["role"] = role[:60]
        if sub == "has":
            p["skills"][argv[1].lower()[:60]] = desk.number(lvl, "--level (1 learning, 2 with help, 3 alone, 4 teaches it)", 1, 4, True)
        else:
            p["certs"][argv[1][:60]] = desk.day_of(exp).isoformat() if exp else ""
        desk.save(path, d, prog)
        print(f"{p['name']}: {argv[1]}.")
        return 0
    if sub == "need":
        lvl, n, by = desk.opt(argv, "--level", "3"), desk.opt(argv, "--people", "2"), desk.opt(argv, "--by", "")
        if len(argv) != 2:
            raise desk.Fail(f'{prog} skills need "PROJECT" "SKILL" [--level 3] [--people 2] [--by DATE]')
        d = _skills(path, prog, True)
        d["needs"] = [x for x in d["needs"] if (x["project"].lower(), x["skill"]) != (argv[0].lower(), argv[1].lower())]
        d["needs"].append({"project": argv[0][:80], "skill": argv[1].lower()[:60], "level": desk.number(lvl, "--level", 1, 4, True), "people": desk.number(n, "--people", 1, 50, True), "by": desk.day_of(by).isoformat() if by else ""})
        desk.save(path, d, prog)
        print(f"{argv[0]} needs {argv[1]}.")
        return 0
    if sub == "drop":
        w = " ".join(argv).lower()
        if not w:
            raise desk.Fail(f'{prog} skills drop "WHO or PROJECT"')
        d = _skills(path, prog, True)
        n = len(d["people"]) + len(d["needs"])
        d["people"], d["needs"] = [p for p in d["people"] if p["name"].lower() != w], [x for x in d["needs"] if x["project"].lower() != w]
        if len(d["people"]) + len(d["needs"]) == n:
            raise desk.Fail(f"nobody and no project here called {' '.join(argv)} ({prog} skills lists them)")
        desk.save(path, d, prog)
        print(f"{n - len(d['people']) - len(d['needs'])} dropped.")
        return 0
    plan = desk.flag(argv, "--plan")
    desk.done(argv, f"{prog} skills [--plan]")
    d = _skills(path, prog)
    if not d["people"]:
        print(f'Nobody listed yet: {prog} skills has "WHO" "SKILL" --level 3 --role ROLE')
        return 0
    soon = (kd.today() + dt.timedelta(days=90)).isoformat()
    for r in sorted({p["role"] or "No role given" for p in d["people"]}):
        print(r)
        for p in (p for p in d["people"] if (p["role"] or "No role given") == r):
            print(f"  {p['name']}: " + (", ".join(f"{s} {n}" for s, n in sorted(p["skills"].items(), key=lambda x: (-x[1], x[0]))) or "no skills listed")
                  + ("; " + ", ".join(c + (f" (runs out {day(e)})" if e and e <= soon else "") for c, e in p["certs"].items()) if p["certs"] else ""))
    gaps = []
    for x in d["needs"]:
        have = [p for p in d["people"] if p["skills"].get(x["skill"], 0) >= x["level"]]
        if len(have) < x["people"]:
            gaps.append((x, have))
    if gaps:
        print("Short for what's coming:")
        for x, have in sorted(gaps, key=lambda g: (g[0]["by"] or "9", len(g[1]) - g[0]["people"])):
            near = sorted((p for p in d["people"] if 0 < p["skills"].get(x["skill"], 0) < x["level"]), key=lambda p: -p["skills"][x["skill"]])
            print(f"  {x['project']}" + (f", by {day(x['by'])}" if x["by"] else "") + f": {x['skill']} needs {x['people']} at {x['level']}, has {len(have)}" + (f" ({', '.join(p['name'] for p in have)})" if have else ""))
            if plan:
                teach = next((p["name"] for p in d["people"] if p["skills"].get(x["skill"], 0) == 4), "")
                if near:
                    print(f"    nearest: {', '.join(p['name'] for p in near[:3])}; " + (f"{teach} could teach it" if teach else "no one here teaches it yet: a course, or time beside someone outside"))
                else:
                    print("    nobody has started: a course, a new hire, or outside help")
    elif d["needs"]:
        print("Every need listed is covered.")
    one = sorted({s for p in d["people"] for s, n in p["skills"].items() if n >= 3 and sum(1 for q in d["people"] if q["skills"].get(s, 0) >= 3) == 1})
    if one:
        print("Only one person can do alone: " + ", ".join(one))
    print("For you alone: talk with each person before any of this goes in a plan.")
    return 0


def _skills(path, prog, write=False):
    d = desk.load(path, prog, {"people": [], "needs": []}, write)
    if write and not (path.parent / ".gitignore").exists():
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        (path.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    return d
