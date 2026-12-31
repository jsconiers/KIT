"""kit_partsign: accept part of a document (1.9.8): approve some sections, return others, and keep what was approved when the fix
arrives. Work content: its ledger is in the project's folder beside signoffs.md, never in Kit's.

  kit-signoff part PROJECT                          the documents with a part ruled on: what each role approved and returned
  kit-signoff part PROJECT FILE --by ROLE [--approve "SECTION"]... [--return "SECTION"]... [--approve-rest | --return-rest]
                   [--why TEXT] [--date D] [--write]
        rule on a document by section. Each section is noted with the SHA-256 of its own words, so a later version can be set
        against it. Shows the rows and writes nothing without --write
  kit-signoff part PROJECT FILE [--by ROLE] [--json]
        where this file stands against the rulings so far, usually the next version, when the fix arrives: the sections still
        approved word for word, the returned ones that changed (to look at now) and the ones that didn't, the approved ones whose
        words changed (the approval doesn't cover them), and what's new or gone. Exit 0 when every section is approved as it is
  kit-signoff part PROJECT FILE --carry [--by ROLE] [--write]
        record, against this version, the approvals that still stand, so nobody reviews those sections twice

  kit-signoff consent --by-section [PROJECT ...] [--write] [--json]
        a consent agenda by section (1.9.9): for each document ruled on by section, the sections every required role has approved
        as they are now go on the consent list, to approve together; the rest are for discussion, each with why (returned, and
        whether it has changed since; approved before and changed since; not ruled on by a role). The roles are the ledger's
        Required line, else the roles that have ruled on the document. A section any other role has returned is for discussion too.
        Each comes to approved, discuss, or unresolved (a role hasn't ruled, or which ruling is this section's can't be told),
        with its reason (1.10)
  kit-signoff part --returned [PROJECT ...] [--top 5] [--json]
        sections that keep coming back (1.9.9): across every sign-off by section, the sections returned most, in how many
        documents and projects, and the reasons given, as a change to propose to the template

  sections(blocks)          [{"title", "key", "sha", "words"}]: a section is a heading and what's under it, down to the next heading
  stand(rows, secs, role)   {"approved", "changed", "fixed", "unfixed", "conflict", "new", "gone"} for one role's rulings against a file's sections
  by_section(so, proj)      [{"document", "version", "file", "roles", "consent": [sections], "discuss": [{"section", "why"}]}]
  returned(ledgers)         [{"section", "returned", "ruled", "documents", "projects", "reasons": [(reason, times)]}], most returned first

A section is told by its heading (numbering and capitals aside); one that was renamed and not otherwise touched is found by its
words. The ledger is PROJECT/signoff-parts.md, a table you can read and edit. Roles, never names. Nothing is sent to anyone.
"""
import datetime as dt
import hashlib
import json
import re

import kit_order

LEDGER = "signoff-parts.md"
HEAD = ["Date", "Document", "Version", "Role", "Section", "Verdict", "Why", "Section SHA-256", "File"]
GOOD = ("approved", "carried")


def norm(title):
    return " ".join(re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)]?|[a-z][.)]|[ivxlc]+[.)])\s+", "", str(title or "").strip(), flags=re.I).lower().split())


def sections(blocks):
    out, cur = [], None
    for b in blocks:
        if b.kind == "heading":
            cur = {"title": " ".join(b.text.split()), "lines": []}
            out.append(cur)
            continue
        text = " ".join(b.text.split())
        if not text:
            continue
        if cur is None:
            cur = {"title": "(before the first heading)", "lines": []}
            out.append(cur)
        cur["lines"].append(text)
    seen, done = {}, []
    for s in out:
        if not s["lines"]:
            continue                                     # a heading with only headings under it has no words of its own to rule on
        base = norm(s["title"]) or "(untitled)"
        seen[base] = seen.get(base, 0) + 1
        again = f" ({seen[base]})" if seen[base] > 1 else ""      # two sections with one heading: the second is "Risks (2)"
        done.append({"title": s["title"] + again, "key": base + again, "sha": hashlib.sha256("\n".join(s["lines"]).encode("utf-8")).hexdigest(), "words": sum(len(x.split()) for x in s["lines"])})
    return done


def pick(name, secs, fail):
    raw, want = " ".join(str(name).lower().split()), norm(name)
    tests = (lambda s: s["title"].lower() == raw, lambda s: s["title"].lower().startswith(raw), lambda s: s["key"] == want or re.fullmatch(re.escape(want) + r" \(\d+\)", s["key"]),
             lambda s: s["key"].startswith(want), lambda s: want in s["key"])
    for test in tests:
        got = [s for s in secs if test(s)]
        if len(got) == 1:
            return got[0]
        if len(got) > 1:
            raise fail(f"{name!r} is more than one section: " + "; ".join(s["title"] for s in got) + ". Give its heading as it's written")
    raise fail(f"no section {name!r}. The sections: " + "; ".join(s["title"] for s in secs))


def read(proj, mdtable, kd):
    rows, head = [], None
    for ln in kd.read(proj / LEDGER).splitlines():
        if not ln.strip().startswith("|"):
            continue                                      # 1.10: a blank line among the rows made the next one the headings, and the rest were lost at the next save
        cells = mdtable.cells(ln, raw=True)
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        if head is None or {"section", "verdict"} <= {c.lower() for c in cells}:
            head = [c.lower() for c in cells]
            continue
        r = dict(zip(head, cells))
        g = lambda *keys: next((v for k in keys for hk, v in r.items() if hk.startswith(k)), "")  # noqa: E731
        rows.append({"date": g("date"), "document": g("document"), "version": g("version").lstrip("vV"), "role": g("role"), "section": g("section"), "verdict": g("verdict").lower(), "why": g("why"),
                     "sha": g("section sha", "sha").lower(), "file": g("file")})
    return in_order(rows, kd)


def in_order(rows, kd):
    """By date, whichever order they were written in, so a ruling added by hand counts the same before the next save as after it (1.10). One
    whose date can't be read stays after the row above it."""
    keyed, last = [], dt.date.min
    for i, r in enumerate(rows):
        last = kd.parse_date(r["date"]) or last
        keyed.append((last, i, r))
    return [r for _d, _i, r in sorted(keyed, key=lambda k: k[:2])]


def write(proj, rows, kd):
    cell = lambda s: str(s or "").replace("|", "/").replace("\n", " ").strip()  # noqa: E731
    rows = in_order(rows, kd)
    out = [f"# Sign-offs by section: {proj.name}", "", "Which sections of each document a role approved, and which it returned. Written by `kit-signoff part`; you can edit it by hand.",
           "The SHA-256 is of the section's own words, so the next version can be set against it.", "", "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    out += ["| " + " | ".join(cell(x) for x in (r["date"], r["document"], ("v" + r["version"]) if r["version"] else "", r["role"], r["section"], r["verdict"], r["why"], r["sha"], r["file"])) + " |" for r in rows]
    kd.write(proj / LEDGER, "\n".join(out) + "\n")


def latest(rows, doc, role):
    """{section key: its last ruling} by ROLE on DOC, in the ledger's order."""
    out = {}
    for r in rows:
        if r["document"].lower() == doc.lower() and r["role"].lower() == role.lower() and r["verdict"] in GOOD + ("returned",):
            out[norm(r["section"])] = r
    return out


def stand(rows, secs, doc, role):
    last = latest(rows, doc, role)
    by_key, by_sha = {s["key"]: s for s in secs}, {}
    for s in secs:
        by_sha.setdefault(s["sha"], []).append(s)
    res, used = {"approved": [], "changed": [], "fixed": [], "unfixed": [], "conflict": [], "new": [], "gone": []}, set()
    # 1.9.10 (X35): a ruling follows its words to a new heading only one to one. Two sections with the same words, one approved and one
    # returned, both fit the one section that replaced them, and the agenda took the approval.
    moved = {}
    for key, r in last.items():
        if key not in by_key:
            moved.setdefault(r["sha"], []).append(r)
    for key, r in last.items():
        s = by_key.get(key)
        if s is None and r["sha"] in by_sha:
            fresh = [x for x in by_sha[r["sha"]] if x["key"] not in last]      # the same words under a new heading
            if fresh and (len(fresh) > 1 or len(moved[r["sha"]]) > 1):
                for x in fresh:
                    if x["key"] not in used:
                        used.add(x["key"])
                        res["conflict"].append({"section": x["title"], "sha": x["sha"], "version": r["version"], "date": r["date"], "why": "", "was": "",
                                                "then": [f"{m['section']} ({m['verdict']})" for m in moved[r["sha"]]]})
                continue
            if fresh:
                s = fresh[0]
            elif any(last[x["key"]]["sha"] == r["sha"] for x in by_sha[r["sha"]]):
                continue                                  # and already ruled on under the new one: this row is its history
        if s is None:
            res["gone"].append({"section": r["section"], "was": r["verdict"], "version": r["version"]})
            continue
        used.add(s["key"])
        same = s["sha"] == r["sha"]
        kind = ("approved" if same else "changed") if r["verdict"] in GOOD else ("unfixed" if same else "fixed")
        res[kind].append({"section": s["title"], "sha": s["sha"], "version": r["version"], "date": r["date"], "why": r["why"], "was": r["verdict"], "then": r["section"] if norm(r["section"]) != s["key"] else ""})
    res["new"] = [{"section": s["title"], "sha": s["sha"]} for s in secs if s["key"] not in used]
    place = {s["title"]: i for i, s in enumerate(secs)}
    for k in ("approved", "changed", "fixed", "unfixed", "conflict"):
        res[k].sort(key=lambda x: place.get(x["section"], 0))     # in the document's own order
    return res


# The reviewers' rule, apart from which ruling is which section's (stand() answers that): what each way a role's ruling can stand means for the
# section, by whether the role is on the Required line. (verdict, reason); a way that isn't here has no bearing (1.10).
RULE = {
    ("approved", True): ("approved", ""),
    ("changed", True): ("discuss", "{role} approved it as it was in v{version}, and its words have changed since"),
    ("fixed", True): ("discuss", "{role} returned it{need}; it has changed since, so look at it now"),
    ("unfixed", True): ("discuss", "{role} returned it{need}; not a word has changed"),
    ("conflict", True): ("unresolved", "{role} ruled on these words under more than one heading, {then}, so which ruling it carries can't be told"),
    ("new", True): ("unresolved", "{role} hasn't ruled on it"),
    ("fixed", False): ("discuss", "{role}, who isn't on the Required line, returned it{need}; it has changed since, so look at it now"),
    ("unfixed", False): ("discuss", "{role}, who isn't on the Required line, returned it{need}; not a word has changed"),
    ("returned conflict", False): ("unresolved", "{role}, who isn't on the Required line, ruled on these words under more than one heading, {then}, so which ruling it carries can't be told"),
}
ORDER = ("discuss", "unresolved", "approved")            # the first of these any role's ruling comes to is the section's


def _where(got, title):
    """How one role's ruling stands on a section: (its kind, the row of stand() it came from)."""
    return next(((k, x) for k in ("conflict", "unfixed", "fixed", "changed", "approved") for x in got[k] if x["section"] == title), ("new", {}))


def decide(found):
    """("approved", "discuss" or "unresolved", [why]) for one section, from [(role, whether it's required, kind, row)]. With no required role
    there's nothing to approve it, so it's unresolved."""
    said, why = [], []
    for role, required, kind, x in found:
        if kind == "conflict" and not required and any(t.endswith("(returned)") for t in x["then"]):
            kind = "returned conflict"
        verdict, words = RULE.get((kind, required), ("", ""))
        if verdict:
            said.append(verdict)
        if words:
            why.append(words.format(role=role, version=x.get("version") or "?", need=f" for: {x['why']}" if x.get("why") else "", then=" and ".join(x.get("then") or [])))
    return next((v for v in ORDER if v in said), "unresolved"), why


def by_section(so, proj):
    """One project's documents that have been ruled on by section, each against its newest file."""
    import kit_archdocs as ad
    import kit_daily as kd
    import kit_desk as desk
    import kit_mdtable
    rows = read(proj, kit_mdtable, kd)
    required, _signed = so.read_ledger(proj)
    out = []
    for doc in sorted({r["document"] for r in rows if r["document"]}, key=str.lower):
        mine = [r for r in rows if r["document"].lower() == doc.lower()]
        files = so.doc_files(proj, doc, mine)
        if not files:
            out.append({"project": proj.name, "document": doc, "version": "", "file": "", "roles": [], "required": bool(required), "consent": [], "discuss": [], "unread": "its file isn't in the project"})
            continue
        version = max(files, key=so.vkey)
        f = files[version]
        try:
            secs = sections(ad.read(str(f)))
        except desk.Fail as e:
            out.append({"project": proj.name, "document": doc, "version": version, "file": f.name, "roles": [], "required": bool(required), "consent": [], "discuss": [], "unread": str(e)})
            continue
        roles = required or list(dict.fromkeys(r["role"] for r in mine))
        per = {role: stand(rows, secs, doc, role) for role in roles}
        # 1.9.12 (F0949): a role that isn't on the Required line needn't approve, but what it returned isn't one to approve together.
        others, had = {}, {r.lower() for r in roles}
        for r in mine:
            if r["role"].lower() not in had:
                had.add(r["role"].lower())
                others[r["role"]] = stand(rows, secs, doc, r["role"])
        consent, discuss = [], []
        for s in secs:
            found = [(role, True, *_where(per[role], s["title"])) for role in roles] + [(role, False, *_where(got, s["title"])) for role, got in others.items()]
            verdict, why = decide(found)
            if verdict == "approved":
                consent.append(s["title"])
            else:
                discuss.append({"section": s["title"], "verdict": verdict, "why": why})
        out.append({"project": proj.name, "document": doc, "version": version, "file": f.name, "roles": roles, "required": bool(required), "consent": consent, "discuss": discuss})
    return out


def cmd_consent(so, a):
    """kit-signoff consent --by-section: A is kit-signoff's own parsed arguments (projects, write, json)."""
    import kit_daily as kd
    root = kd.library_root()
    projs = [so.project_dir(p) for p in a.projects] if a.projects else sorted(p.parent for p in ((root / "artifacts").glob(f"*/{LEDGER}") if root and (root / "artifacts").is_dir() else []))
    if not projs:
        raise so.Stop("no project has sign-offs by section yet (kit-signoff part PROJECT FILE --by ROLE --approve ... --write)")
    docs = [d for p in projs for d in by_section(so, p)]
    yes, no = sum(len(d["consent"]) for d in docs), sum(len(d["discuss"]) for d in docs)
    open_ = sum(x["verdict"] == "unresolved" for d in docs for x in d["discuss"])
    if a.json:
        print(json.dumps({"documents": docs, "consent": yes, "discuss": no, "unresolved": open_}, indent=1))
        return 0
    out = [f"# Consent agenda by section, {kd.fmt(kd.today())}", "",
           "From each project's sign-offs by section. A section is on the consent list when every required role has approved it, word for word as it is now, and no other role has returned it; only the rest need the meeting.", "",
           f"{yes} section{'s' if yes != 1 else ''} to approve together, {no} to discuss, in {len(docs)} document{'s' if len(docs) != 1 else ''}."]
    for d in docs:
        out += ["", f"## {d['project']}: {d['document']}" + (f" v{d['version']}" if d["version"] else "") + (f" ({d['file']})" if d["file"] else ""), ""]
        if d.get("unread"):
            out.append(f"Couldn't be set against its rulings: {d['unread']}.")
            continue
        out.append("Roles: " + ", ".join(d["roles"]) + (" (the ledger's Required line)" if d["required"] else " (no Required line, so these are the roles that have ruled on it: kit-signoff require sets who must)"))
        total = len(d["consent"]) + len(d["discuss"])
        out += ["", f"To approve together ({len(d['consent'])} of {total}): " + ("; ".join(d["consent"]) if d["consent"] else "none"), "", f"To discuss ({len(d['discuss'])}):" + ("" if d["discuss"] else " none")]
        out += [f"- {x['section']}: " + "; ".join(x["why"]) for x in d["discuss"]]
        left = [x["section"] for x in d["discuss"] if x["verdict"] == "unresolved"]
        if left:
            out += ["", f"Of those, unresolved ({len(left)}), since a required role hasn't ruled or it can't be told which ruling is the section's: " + "; ".join(left)]
    out += ["", "Any member may ask for a section to move from the first list to the second."]
    text = "\n".join(out)
    print(text)
    if a.write:
        if not root:
            raise so.Stop("no library root to save it in (memory/context/library.md)")
        dest = root / f"consent-agenda-sections-{kd.today().isoformat()}.md"
        kd.write(dest, text + "\n")
        print(f"\nkit-signoff: saved {dest}")
    return 0


def returned(ledgers):
    """LEDGERS is [(project name, rows)]. A ruling is an approval or a return; an approval carried forward isn't a new one."""
    by = {}
    for project, rows in ledgers:
        for r in rows:
            if r["verdict"] not in ("approved", "returned"):
                continue
            e = by.setdefault(norm(r["section"]) or r["section"].lower(), {"section": r["section"], "returned": 0, "ruled": 0, "docs": set(), "projects": set(), "why": {}})
            e["ruled"] += 1
            if r["verdict"] == "returned":
                e["returned"] += 1
                e["section"] = r["section"]
                e["docs"].add((project, r["document"].lower()))
                e["projects"].add(project)
                why = " ".join(r["why"].split()).rstrip(".")
                if why:
                    k = why.lower()
                    e["why"].setdefault(k, [why, 0])[1] += 1
    out = [{"section": re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)]?)\s+", "", e["section"]), "returned": e["returned"], "ruled": e["ruled"], "documents": len(e["docs"]), "projects": len(e["projects"]),
            "reasons": sorted(((w, n) for w, n in e["why"].values()), key=lambda x: (-x[1], x[0].lower()))} for e in by.values() if e["returned"]]
    return sorted(out, key=lambda e: (-e["returned"], -e["documents"], e["section"].lower()))


def cmd_returned(so, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_mdtable
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    top = desk.number(desk.opt(argv, "--top", "5"), "--top", 1, 50, True)
    if any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-signoff part --returned [PROJECT ...] [--top 5] [--json]")
    root = kd.library_root()
    try:
        projs = [so.project_dir(p) for p in argv] if argv else sorted(p.parent for p in ((root / "artifacts").glob(f"*/{LEDGER}") if root and (root / "artifacts").is_dir() else []))
    except so.Stop as e:
        raise desk.Fail(str(e))
    if not projs:
        raise desk.Fail("no project has sign-offs by section yet (kit-signoff part PROJECT FILE --by ROLE --approve ... --write)")
    ledgers = [(p.name, read(p, kit_mdtable, kd)) for p in projs]
    rows = returned(ledgers)
    rulings = sum(1 for _n, rs in ledgers for r in rs if r["verdict"] in ("approved", "returned"))
    back = sum(r["returned"] for r in rows)
    if as_json:
        print(json.dumps({"projects": len(projs), "rulings": rulings, "returned": back, "sections": rows[:top]}, indent=1))
        return 0
    print(f"Sign-offs by section in {desk.plural(len(projs), 'project')}: {desk.plural(rulings, 'ruling')}, {back} of them a return.")
    if not rows:
        print("No section has been returned yet, so there's nothing to propose.")
        return 0
    print("Returned most:")
    for i, r in enumerate(rows[:top], 1):
        print(f"  {i}. {r['section']}: returned {desk.plural(r['returned'], 'time')} in {desk.plural(r['documents'], 'document')}" + (f" ({desk.plural(r['projects'], 'project')})" if len(projs) > 1 else "")
              + f", of the {r['ruled']} times it was ruled on")
        for why, n in r["reasons"][:5]:
            print(f"       {why}" + (f" ({n} times)" if n > 1 else ""))
        if len(r["reasons"]) > 5:
            print(f"       and {len(r['reasons']) - 5} more reasons (--json has them all)")
    first = rows[0]
    if first["returned"] < 2:
        print("Nothing has come back twice yet: one return is a document's own gap, not the template's.")
        return 0
    asked = "; ".join(w for w, _n in first["reasons"][:3])
    print(f"A change to propose to the template: the \"{first['section']}\" section comes back more than any other ({first['returned']} of the {first['ruled']} times it was ruled on)."
          + (f" Say in its guidance what reviewers have asked for: {asked}." if asked else " No reason was given with the returns, so ask the reviewers what it lacks."))
    print("From the rulings as recorded. Nothing was changed, and the template is yours to change.")
    return 0


def cmd(so, argv):
    """SO is kit-signoff: the project's folder, the file, a document's name and version are its to decide."""
    import kit_archdocs as ad
    import kit_daily as kd
    import kit_desk as desk
    import kit_mdtable
    import shlex
    argv = list(argv)
    if desk.flag(argv, "--returned"):                    # 1.9.9: sections that keep coming back, across every project
        return cmd_returned(so, argv)
    by, why, date = desk.opt(argv, "--by"), desk.opt(argv, "--why") or "", desk.opt(argv, "--date")
    ok, back = desk.many(argv, "--approve"), desk.many(argv, "--return")
    ok_rest, back_rest, carry, write_it, as_json = desk.flag(argv, "--approve-rest"), desk.flag(argv, "--return-rest"), desk.flag(argv, "--carry"), desk.flag(argv, "--write"), desk.flag(argv, "--json")
    usage = 'kit-signoff part PROJECT [FILE] [--by ROLE] [--approve "SECTION"]... [--return "SECTION"]... [--approve-rest | --return-rest] [--why TEXT] [--carry] [--write] [--json]'
    if not argv or len(argv) > 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail(usage)
    try:
        proj = so.project_dir(argv[0])
        rows = read(proj, kit_mdtable, kd)
        if len(argv) == 1:
            return _all(proj, rows, as_json, desk, kd)
        f = so.find_file(proj, argv[1])
    except so.Stop as e:
        raise desk.Fail(str(e))
    doc, version = so.doc_and_version(f)
    said = f"kit-signoff part {shlex.quote(argv[0])} {shlex.quote(f.name)}"      # the command again, as it can be typed
    secs = sections(ad.read(str(f)))
    if not secs:
        raise desk.Fail(f"{f.name} has no sections Kit can read: a section is a heading with words under it")
    ruling = bool(ok or back or ok_rest or back_rest)
    if ruling:
        if carry:
            raise desk.Fail("--carry records what still stands; rule on sections in a run of its own")
        if not by or not by.strip():
            raise desk.Fail("--by needs the role that's ruling (ARB chair, CISO delegate, domain owner)")
        if ok_rest and back_rest:
            raise desk.Fail("--approve-rest or --return-rest, not both")
        when = kd.parse_date(date) if date else kd.today()
        if not when:
            raise desk.Fail("--date takes DD-Mmm-YYYY or YYYY-MM-DD")
        yes, no = [pick(n, secs, desk.Fail) for n in ok], [pick(n, secs, desk.Fail) for n in back]
        both = [s["title"] for s in yes if any(s is x for x in no)]
        if both:
            raise desk.Fail(f"{both[0]!r} is both approved and returned")
        named = {s["key"] for s in yes + no}
        rest = [s for s in secs if s["key"] not in named]
        yes, no = yes + (rest if ok_rest else []), no + (rest if back_rest else [])
        if no and not why.strip():
            raise desk.Fail("--why says what a returned section needs, so the fix can be told when it arrives")
        new = [{"date": kd.fmt(when), "document": doc, "version": version, "role": by.strip(), "section": s["title"], "verdict": v, "why": why.strip() if v == "returned" else "", "sha": s["sha"], "file": so.rel_to_project(f, proj)}
               for v, group in (("approved", yes), ("returned", no)) for s in group]
        print(f"{by.strip()} on {doc} v{version or '?'} ({f.name}), {kd.fmt(when)}:")
        if yes:
            print(f"  approved ({len(yes)}): " + "; ".join(s["title"] for s in yes))
        if no:
            print(f"  returned ({len(no)}): " + "; ".join(s["title"] for s in no) + f"\n      what they need: {why.strip()}")
        left = [s["title"] for s in secs if s["key"] not in {x["key"] for x in yes + no}]
        if left:
            print(f"  not ruled on ({len(left)}): " + "; ".join(left))
        if not write_it:
            print(f"Nothing written (add --write to record it in {proj / LEDGER}).")
            return 0
        write(proj, rows + new, kd)
        print(f"Recorded in {proj / LEDGER}." + (f" When the next version arrives: kit-signoff part {shlex.quote(argv[0])} NEW-FILE" if no else ""))
        return 0
    roles = list(dict.fromkeys(r["role"] for r in rows if r["document"].lower() == doc.lower()))
    if by:
        roles = [r for r in roles if r.lower() == by.strip().lower()]
    if not roles:
        if as_json:
            print(json.dumps({"document": doc, "version": version, "sections": [s["title"] for s in secs], "roles": {}}, indent=1))
            return 1
        print(f"No part of {doc} has been ruled on" + (f" by {by.strip()}" if by else "") + f". Its sections ({len(secs)}): " + "; ".join(s["title"] for s in secs))
        print(f'To rule: {said} --by "ROLE" --approve "SECTION" --return "SECTION" --why "what it needs" --write')
        return 1
    got = {role: stand(rows, secs, doc, role) for role in roles}
    if carry:
        if len(roles) != 1:
            raise desk.Fail("--carry needs --by: more than one role has ruled on this document (" + ", ".join(roles) + ")")
        role, res = roles[0], got[roles[0]]
        have = {(r["version"], norm(r["section"]), r["sha"]) for r in rows if r["document"].lower() == doc.lower() and r["role"].lower() == role.lower()}
        new = [{"date": kd.fmt(kd.today()), "document": doc, "version": version, "role": role, "section": x["section"], "verdict": "carried", "why": f"unchanged since v{x['version'] or '?'}", "sha": x["sha"],
                "file": so.rel_to_project(f, proj)} for x in res["approved"] if (version, norm(x["section"]), x["sha"]) not in have]
        if not new:
            print(f"Nothing to carry: {role}'s approvals that still stand are already recorded against v{version or '?'}, or none stands.")
            return 0
        print(f"{role}'s approvals that still stand in {doc} v{version or '?'} ({len(new)}): " + "; ".join(x["section"] for x in new))
        if not write_it:
            print("Nothing written (add --write).")
            return 0
        write(proj, rows + new, kd)
        print(f"Recorded in {proj / LEDGER} as carried.")
        return 0
    if as_json:
        print(json.dumps({"document": doc, "version": version, "file": f.name, "roles": got}, indent=1))
        return 0 if all(not (r["changed"] or r["fixed"] or r["unfixed"] or r["conflict"] or r["new"]) for r in got.values()) else 1
    need = False
    for role, res in got.items():
        was = sorted({x["version"] for k in ("approved", "changed", "fixed", "unfixed") for x in res[k] if x["version"]}, key=kit_order.natural)
        print(f"{doc} v{version or '?'} ({f.name}), against {role}'s rulings" + (f" on v{', v'.join(was)}" if was else "") + ":")
        names = lambda xs: "; ".join(x["section"] + (f" (was \"{x['then']}\")" if x.get("then") else "") for x in xs)  # noqa: E731
        if res["approved"]:
            print(f"  Still approved, word for word ({len(res['approved'])}): {names(res['approved'])}")
        if res["fixed"]:
            print(f"  Returned, and changed since: look at these now ({len(res['fixed'])}): {names(res['fixed'])}")
            for x in res["fixed"]:
                if x["why"]:
                    print(f"      {x['section']} was returned for: {x['why']}")
        for x in res["conflict"]:
            print(f"  {x['section']}: its words were ruled on under more than one heading ({'; '.join(x['then'])}), so no ruling is carried to it. Rule on it again.")
        if res["unfixed"]:
            print(f"  Returned, and not a word changed ({len(res['unfixed'])}): {names(res['unfixed'])}")
        if res["changed"]:
            print(f"  Approved before, and changed since: the approval doesn't cover the new words ({len(res['changed'])}): {names(res['changed'])}")
        if res["new"]:
            print(f"  New, or never ruled on ({len(res['new'])}): {names(res['new'])}")
        if res["gone"]:
            print(f"  No longer in the document ({len(res['gone'])}): " + "; ".join(f"{x['section']} ({x['was']})" for x in res["gone"]))
        todo = res["changed"] or res["fixed"] or res["unfixed"] or res["conflict"] or res["new"]       # 1.10: one whose ruling can't be told isn't approved
        need = need or bool(todo)
        fresh = [x for x in res["approved"] if x["version"] != version]
        if fresh:
            print(f'  `{said} --carry --by "{role}" --write` records the {len(fresh)} that still stand against this version.')
        if not todo and res["approved"]:
            print(f'  Every section is approved as it is: `kit-signoff add {shlex.quote(argv[0])} {shlex.quote(f.name)} --by "{role}" --write` records the whole document.')
    return 1 if need else 0


def _all(proj, rows, as_json, desk, kd):
    docs = {}
    for r in rows:
        docs.setdefault(r["document"], {}).setdefault(r["role"], {})[norm(r["section"])] = r
    if as_json:
        print(json.dumps({d: {role: [{"section": r["section"], "verdict": r["verdict"], "version": r["version"], "date": r["date"]} for r in last.values()] for role, last in roles.items()} for d, roles in docs.items()}, indent=1))
        return 0
    if not docs:
        print(f"No document in {proj.name} has been ruled on by section. kit-signoff part {proj.name} FILE lists a file's sections.")
        return 0
    print(f"Ruled on by section in {proj.name}:")
    for d, roles in sorted(docs.items()):
        for role, last in roles.items():
            yes, no = [r for r in last.values() if r["verdict"] in GOOD], [r for r in last.values() if r["verdict"] == "returned"]
            ver = sorted({r["version"] for r in last.values() if r["version"]}, key=kit_order.natural)
            print(f"  {d}" + (f" (v{', v'.join(ver)})" if ver else "") + f", {role}: {len(yes)} approved, {len(no)} returned" + (": " + "; ".join(r["section"] for r in no) if no else ""))
    print("The approvals hold for the words as they were: `kit-signoff part PROJECT FILE` sets a file against them.")
    return 0
