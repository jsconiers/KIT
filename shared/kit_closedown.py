"""kit_closedown: what an ending leaves running (1.10): two systems kept side by side, and what a closed project still holds. Work content.

  kit-lifecycle overlap "OLD" --with "NEW" --from DAY --cost "licences 1200 a month" [--cost "support 18000 a year"]...
        keeps what running the old one costs, on its row of `kit-lifecycle retire`, from the day the new one took over
  kit-lifecycle overlap ["OLD"] [--json]
        by month, what keeping both has cost and will by the planned end, and what's in the way of that end. It only reads.
  kit-project left [PROJECT ...] [--json]
        for each closed project, the accounts, test systems, shared folders, vendor logins, samples, borrowed devices and paper
        approvals its documents asked for, with no line saying they were removed or returned. It only reads.

  months(first, last)          [(year, month, the share of that month)] from FIRST to LAST, both counted
  asks(units), ended(units)    [{"kind", "words", "where", "text"}]: what was asked for, and what was removed or given back

A project is closed when it was packed (kit-project pack), when its README or a status report says so, or when it's named here.
"""
import calendar
import datetime as dt
import json
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg

USE = 'kit-lifecycle overlap "OLD" --with "NEW" --from DAY --cost "licences 1200 a month" [--cost ...] | overlap ["OLD"] [--json]'
COST = re.compile(r"(?i)^(.*?)[\s:]*\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*(?:(?:a|an|per|each|every|/)\s*(month|quarter|year)|(monthly|quarterly|yearly|annually))\s*$")
OF = {"month": 1, "quarter": 3, "year": 12, "monthly": 1, "quarterly": 3, "yearly": 12, "annually": 12}


def months(first, last):
    out, d = [], first
    while d <= last:
        n = calendar.monthrange(d.year, d.month)[1]
        end = min(last, d.replace(day=n))
        out.append((d.year, d.month, ((end - d).days + 1) / n))
        d = d.replace(day=n) + dt.timedelta(days=1)
    return out


def cost_of(text):
    m = COST.match(text.strip())
    if not m or not m.group(1).strip():
        raise desk.Fail(f'--cost is what it is, how much, and how often, like "licences 1200 a month", not {text!r}')
    desk.no_secret(m.group(1))
    return {"what": m.group(1).strip(" ,:")[:80], "month": round(float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1) / OF[(m.group(4) or m.group(5)).lower()], 4)}


def cmd_overlap(argv):
    import kit_archsys
    import kit_undo
    argv = list(argv)
    path, prog = ad.store("retirements"), "kit-lifecycle"
    as_json, new, frm, costs = desk.flag(argv, "--json"), desk.opt(argv, "--with"), desk.opt(argv, "--from"), desk.many(argv, "--cost")
    name = " ".join(argv).strip()
    if any(a.startswith("--") for a in argv) or (new or frm or costs) and (not name or as_json):
        raise desk.Fail(USE)
    if new or frm or costs:
        costs = [cost_of(c) for c in costs]
        d = desk.load(path, prog, {"rows": []}, True)
        x = desk.find([r for r in d["rows"] if not r["off"]], name, "service on its way out (kit-lifecycle retire new)")
        had = x.get("overlap") or {}
        both = {"with": (new or had.get("with") or "")[:100], "from": desk.day_of(frm).isoformat() if frm else had.get("from") or "", "costs": [c for c in had.get("costs") or [] if c["what"].lower() not in {k["what"].lower() for k in costs}] + costs}
        if not both["with"] or not both["from"]:
            raise desk.Fail(f"what took over, and from which day? {USE}")
        x["overlap"] = both
        desk.save(path, d, prog)
        print(f"{x['name']} beside {both['with']} since {kd.fmt(dt.date.fromisoformat(both['from']))}: " + (f"{desk.usd(round(sum(c['month'] for c in both['costs']), 2))} a month." if both["costs"] else "no cost given yet (--cost)."))
        return 0
    kit_undo.none("it only reads")
    today, out = kd.today(), []
    rows = desk.load(path, prog, {"rows": []})["rows"]
    if name:
        rows = [desk.find(rows, name, "service on its way out")]
    for r in rows:
        o = r.get("overlap")
        if not o or r["off"] and not name:
            continue
        first, planned = dt.date.fromisoformat(o["from"]), dt.date.fromisoformat(r["by"])
        off = dt.date.fromisoformat(r["off"]) if r["off"] else None
        last = off or max(planned, today)
        each = sum(c["month"] for c in o["costs"])
        until = lambda d: sum(s for _y, _m, s in months(first, d)) * each  # noqa: E731
        out.append({"old": r["name"], "new": o["with"], "from": first, "by": planned, "off": off, "month": each, "costs": o["costs"], "so_far": until(min(today, last)), "to_plan": until(planned), "whole": until(last),
                    "rows": [(y, m, s * each) for y, m, s in months(first, last)], "blocked": [] if off else kit_archsys._left(r)})
    if as_json:
        print(json.dumps(out, default=lambda d: d.isoformat(), indent=1, ensure_ascii=False))
        return 0
    if not out:
        print(f"{rows[0]['name']} has no second system beside it yet: {USE.split(' | ')[0]}" if name else f"No two systems are kept side by side here. {USE.split(' | ')[0]}")
        return 0
    for x in out:
        end = f"off {kd.fmt(x['off'])}" if x["off"] else f"to end by {kd.fmt(x['by'])}" + (f", {desk.plural((today - x['by']).days, 'day')} ago" if x["by"] < today else "")
        print(f"{x['old']} beside {x['new']}, since {kd.fmt(x['from'])}, {end}")
        if x["from"] > today:
            print("  It hasn't started yet.")
        if x["costs"]:
            print(f"  Each month: {desk.usd(round(x['month'], 2))} ({', '.join(c['what'] + ' ' + desk.usd(round(c['month'], 2)) for c in x['costs'])})")
            run = 0.0
            for y, m, c in x["rows"][-24:]:
                run += c
                late = not x["off"] and (y, m) > (x["by"].year, x["by"].month)
                print(f"    {dt.date(y, m, 1):%b-%Y}  {desk.usd(round(c)):>10}" + ("  past the planned end" if late else "  this month" if (y, m) == (today.year, today.month) else ""))
            if len(x["rows"]) > 24:
                print(f"    (the last 24 of {len(x['rows'])} months)")
            print(f"  So far {desk.usd(round(x['so_far']))}" + (f"; {desk.usd(round(x['to_plan']))} by the planned end" if not x["off"] and x["by"] >= today else f", {desk.usd(round(x['so_far'] - x['to_plan']))} of it past the planned end" if x["so_far"] > x["to_plan"] else "")
                  + ("" if x["off"] else f". Each month more is {desk.usd(round(x['month'], 2))}") + ".")
        else:
            print("  No cost is given (--cost), so Kit can't say what it comes to.")
        if not x["off"]:
            print("  In the way: " + ("; ".join(x["blocked"]) or "nothing on the list; it's ready to turn off") + ".")
    print("The figures are the ones you gave, the same every month, with part of a month counted by its days. People's time isn't in them unless you gave it as a cost.")
    return 0


# ------------------------------------------------------------------ what a closed project still holds
KINDS = (("vendor login", r"vendor(?:'s)? (?:portal |site )?(?:log-?ins?|accounts?|access)|(?:supplier|vendor|partner) portal|guest (?:log-?ins?|accounts?)"),
         ("borrowed device", r"(?:borrowed|loan(?:er|ed)?|on loan|evaluation|demo|test) (?:\w+ ){0,2}?(?:laptops?|devices?|phones?|tablets?|appliances?|hardware|servers?|tokens?|routers?|switch(?:es)?|equipment)"),
         ("test system", r"(?:test|sandbox|staging|trial|lab|temporary|dev|development|uat|proof[- ]of[- ]concept|poc) (?:\w+ )?(?:systems?|environments?|servers?|instances?|tenants?|clusters?|databases?|subscriptions?|vms?)|sandbox(?:es)?"),
         ("shared folder", r"(?:shared|team|project) (?:folders?|drives?|mailbox(?:es)?|sites?|channels?|workspaces?)|file shares?"),
         ("account", r"(?:service|test|admin|administrator|temporary|contractor|user|privileged|domain) accounts?|(?:admin|elevated|privileged|remote|vpn|firewall|read-only|temporary) access|firewall (?:rules?|openings?)|api keys?|access groups?"),
         ("sample", r"(?:sample|test|masked|copied) (?:data|files?|records?|extracts?)|samples"),
         ("paper approval", r"(?:signed|paper|wet-?ink|original) (?:\w+ )?(?:approvals?|forms?|copy|copies|letters?|contracts?|agreements?|sign-?offs?)"))
KIND = [(k, re.compile(r"(?i)\b(?:" + rx + r")\b")) for k, rx in KINDS]
ASK = re.compile(r"(?i)\b(?:request(?:s|ed)?|need(?:s|ed)?|creat(?:e|es|ed)|set ?up|provision(?:s|ed)?|open(?:s|ed)?|grant(?:s|ed)?|given|issued?|borrow(?:s|ed)?|on loan|loaned|lent|receiv(?:e|ed)|provid(?:e|ed)|asked for|ordered|stood up|obtain(?:ed)?|added|signed|collected|required?|requires|copied)\b")
GONE = re.compile(r"(?i)\b(?:remov(?:e|ed)|delet(?:e|ed)|disabled?|revok(?:e|ed)|closed|decommission(?:ed)?|return(?:ed)?|given back|sent back|handed back|torn down|tear(?:s|ing)? down|shut down|wiped|destroy(?:ed)?|expired|retired|cancell?ed|filed|archived|shredded|withdrawn|turned off)\b")
NOT_YET = re.compile(r"(?i)\b(?:not (?:yet |been |yet been )?|never |n't (?:yet |been )?|still (?:to be|to) |to be |will be |will |must be |must |should be |should |needs? to be |has to be |have to be |pending|outstanding|before |until |when |once )")
SMALL = set("the a an of for to in on is are be was were been and or with by from at it its this that we our they have has had will all any project team system account access test request requested needed created removed deleted returned closed".split())


def _found(s, verb):
    out = []
    for kind, rx in KIND:
        for m in rx.finditer(s):
            if not any(a < m.end() and m.start() < b for _k, a, b, _t in out):
                out.append((kind, m.start(), m.end(), m.group(0)))
    return [{"kind": k, "thing": " ".join(t.split()), "words": {re.sub(r"s$", "", w) for w in re.findall(r"[a-z0-9][\w-]{2,}", s.lower())} - SMALL} for k, _a, _b, t in sorted(out, key=lambda r: r[1])] if out and verb else []


APART = re.compile(r"(?i)(?:;|\bbut\b)(?!\s*(?:(?:it|that|this|they|which)\b(?:'s|'re)?\s*)?(?:(?:is|are|was|were)\s+)?(?:not yet|still|outstanding|pending)\b)")


def _done(s):
    """Whether a sentence says something was removed, and not that it's still to be. Each side of a semicolon or a "but" is read by itself
    (1.10.2: "the login was revoked; the final invoice is pending"), unless what follows only says more of the same: "; still pending"."""
    return any(any(not NOT_YET.search(c[max(0, m.start() - 26):m.start()]) for m in GONE.finditer(c)) and not re.search(r"(?i)\b(?:not yet|still open|outstanding|pending)\b", c)
               for c in APART.split(s))


def asks(units):
    return [dict(x, where=w, text=s) for w, s in units if not GONE.search(s) or re.search(r"(?i)\bon loan\b", s) and not _done(s) for x in _found(s, ASK.search(s))]


def ended(units):
    return [dict(x, where=w, text=s) for w, s in units if _done(s) for x in _found(s, True)]


def answered(a, gone):
    """The line that ends what A asked for: the same kind, and either a word of its own in both or nothing that tells them apart."""
    best = [g for g in gone if g["kind"] == a["kind"]]
    own = lambda x: {w for w in x["words"] if w not in x["thing"].lower() and not ASK.fullmatch(w) and not GONE.fullmatch(w)}  # noqa: E731
    return next((g for g in best if own(a) & own(g)), None) or next((g for g in best if re.search(r"(?i)\ball\b|\bevery\b", g["text"])), None)


CLOSED = re.compile(r"(?i)\b(?:project|status|state|phase)\b[^.\n]{0,30}\b(?:is |was |: *|\| *|- *)?(?:closed|completed?|finished|cancell?ed)\b(?! (?:by|on or before|when|once|until))")


def closed_how(root, pr):
    for f in sorted((root / "archive").glob(f"{pr}-closed-*.zip")) if (root / "archive").is_dir() else []:
        return f"packed {f.stem.rsplit('-closed-', 1)[1]}"
    top = root / "artifacts" / pr
    for f in sorted(top.iterdir()):
        if f.is_file() and f.suffix.lower() in (".md", ".txt") and re.search(r"(?i)readme|status|clos", f.stem):
            for ln in f.read_text(encoding="utf-8", errors="replace").splitlines():
                m = CLOSED.search(re.sub(r"[*_#`]", "", ln))
                if m and not re.search(r"(?i)\b(?:not|will|to be|before|n't)\b", ln):
                    return f"{f.name} says \"{kd.clip(' '.join(ln.strip(' #*-').split()), 60)}\""
    return ""


def cmd_left(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    if any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-project left [PROJECT ...] [--json]")
    root = ad.root()
    top = root / "artifacts"
    have = sorted(x.name for x in top.iterdir() if x.is_dir() and not x.name.startswith(".")) if top.is_dir() else []
    out = []
    for a in argv:
        if a.lower() not in {h.lower() for h in have}:
            raise desk.Fail(f"no project {a!r} in the library")
    for pr in have:
        if argv and pr.lower() not in {a.lower() for a in argv}:
            continue
        how = closed_how(root, pr) or ("you named it" if argv else "")
        if not how:
            continue
        got, gone, n = [], [], 0
        for _p, f, blocks in ad.each(pr, quiet=as_json):
            n += 1
            units = [(f"{ad.rel(f)}, {w}", s) for w, s in kg.units(blocks)]
            got += asks(units)
            gone += ended(units)
        left, seen = [], set()
        for a in got:
            same = (a["kind"], a["thing"].lower(), frozenset(a["words"]))
            if not answered(a, gone) and same not in seen:
                seen.add(same)
                left.append(a)
        out.append({"project": pr, "closed": how, "documents": n, "asked": len(got), "left": left})
    if as_json:
        print(json.dumps([dict(x, left=[{k: a[k] for k in ("kind", "thing", "where", "text")} for a in x["left"]]) for x in out], indent=1, ensure_ascii=False))
        return 1 if any(x["left"] for x in out) else 0
    if not out:
        print("No closed project in the library: none is packed, and no README or status report says one is closed. Name one to read it anyway.")
        return 0
    for x in out:
        print(f"{x['project']} ({x['closed']}): " + (f"{len(x['left'])} asked for, with no line saying it was removed or returned" if x["left"] else f"nothing left behind that {desk.plural(x['documents'], 'document')} would show" if x["asked"] else f"{desk.plural(x['documents'], 'document')} asked for nothing Kit knows how to look for"))
        for kind in dict.fromkeys(k for k, _rx in KINDS):
            for a in [a for a in x["left"] if a["kind"] == kind]:
                print(f"  {kind}: \"{kd.clip(a['text'], 150)}\"\n    {a['where']}")
    print("By the documents alone: something removed and never written down is still listed, and Kit hasn't looked at any system. A thing asked for and then never made is listed too.")
    return 1 if any(x["left"] for x in out) else 0
