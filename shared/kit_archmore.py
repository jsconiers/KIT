"""kit_archmore: small additions for architecture and project work (1.9.7). Each is one subcommand of a command that already exists;
the working is here, so the commands only read their words and print. Work content. Read-only on every document, and nothing is sent.

  kit-holes quiet OLD NEW            what the old system does quietly: jobs, feeds, and reports no requirement mentions
  kit-answers faq                    the questions you've answered three times, as one page to send
  kit-decisions unclear MINUTES...   decision or suggestion? the lines for the chair to settle
  kit-diaglint env DIAGRAM...        a test label on a production drawing, and the shared services you've cleared
  kit-vendors rests DOC              two options that rest on one supplier
  kit-onepager cfo DOC               the money first, and the terms that still need a sentence
  kit-rehearse practice DOC          an old design with its decisions taken out, and yours to compare afterward
  kit-facts rests PROJECT            the few figures the most rests on, who gave each, and when it was last checked
  kit-recovery card DOC              the first hour of an outage, from the design's own text, with the gaps marked
  kit-trace PROJECT --untested       requirements whose test result is missing, or older than the design's last change
  kit-exceptions normal              the exception that became normal: a question for the standard itself
  kit-depradar --decade DOC          the parts of a design that will need replacing in its expected life, by year

Its records (reports, handoffs that came back, project names, what slipped, feedback, what a decision closed off) are in kit_archrecords.

Everything that goes by words says so: for you to judge. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import sys

import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc
import kit_promises as kp


def _ad():
    import kit_archdocs
    return kit_archdocs


def _blocks(path):
    return _ad().read(path)


def _slug(s, n=50):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:n] or "item"


def _day(iso):
    return kd.fmt(dt.date.fromisoformat(iso))


def _units(blocks):
    """(where, one sentence or one table row) for every block that isn't a heading."""
    for b in blocks:
        if b.kind == "heading":
            continue
        for s in ([b.text] if b.kind in ("row", "cell") else doc.sentences(b.text)):
            if s.strip():
                yield b.where, " ".join(s.split())


# ------------------------------------------------------------------ what the old one did quietly (o17)
QUIET = (("a scheduled job", r"\b(?:nightly|overnight|daily|weekly|monthly|hourly|scheduled|cron|batch|job|runs? (?:at|every))\b"),
         ("a feed", r"\b(?:feed|extract|export|import|interface|file transfer|s?ftp|sends? (?:a |the )?file|replicat\w+|sync\w*)\b"),
         ("a report", r"\b(?:report|printout|statement|letter run|labels?|dashboard|e-?mail(?:s|ed)? (?:to|out)|notif\w+|alert\w*)\b"),
         ("housekeeping", r"\b(?:archiv\w+|purg\w+|back-?ups?|reconcil\w+|clean-?up|rotat\w+|re-?index\w*)\b"))
GENERIC = kp.words("system systems old new current legacy data file files process run runs every each day night week month time also then "
                   "nightly overnight daily weekly monthly hourly scheduled cron batch job jobs feed feeds extract export import interface report reports sends send")


def cmd_quiet(argv):
    as_json = desk.flag(argv, "--json")
    if len(argv) != 2:
        raise desk.Fail("kit-holes quiet OLD-SYSTEM-DOC REQUIREMENTS-DOC [--json]")
    old, new = _blocks(argv[0]), _blocks(argv[1])
    have = kp.words(" ".join(b.text for b in new))
    rows = []
    for where, s in _units(old):
        kind = next((k for k, rx in QUIET if re.search("(?i)" + rx, s)), None)
        mine = kp.words(s) - GENERIC
        if not kind or len(mine) < 2:
            continue
        share = len(mine & have) / len(mine)
        rows.append({"kind": kind, "where": where, "words": s, "covered": share >= .6, "share": round(share, 2)})
    quiet = [r for r in rows if not r["covered"]]
    if as_json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 1 if quiet else 0
    if not rows:
        print(f"Nothing in {pathlib.Path(argv[0]).name} reads like a job, a feed, a report, or housekeeping.")
        return 0
    if quiet:
        print(f"What the old one does that the requirements never mention ({len(quiet)} of {len(rows)}):")
        for r in quiet:
            print(f"  {r['kind']}: \"{kd.clip(r['words'], 150)}\" ({r['where']})")
    print(f"{desk.plural(len(rows), 'job, feed, report or chore', 'jobs, feeds, reports and chores')} found in {pathlib.Path(argv[0]).name}; "
          f"{len(rows) - len(quiet)} {'is' if len(rows) - len(quiet) == 1 else 'are'} covered by {pathlib.Path(argv[1]).name}.")
    print("By the words: one the requirements name differently will show here. For you to judge.")
    return 1 if quiet else 0


# ------------------------------------------------------------------ before they ask twice (o18)
def cmd_faq(argv):
    least, topic, write = desk.number(desk.opt(argv, "--min", "3"), "--min", 1, 99, True), desk.opt(argv, "--topic", ""), desk.flag(argv, "--write")
    desk.done(argv, "kit-answers faq [--min 3] [--topic T] [--write]")
    _path, d = kp._kept()
    t = kd.today().isoformat()
    rows = [r for r in d["rows"] if r["asked"] >= least and (not topic or r["topic"] == topic.lower())]
    if not rows:
        print(f"No kept answer has been asked for {least} times yet" + (f" under {topic}" if topic else "") + ". (kit-answers match counts each time one fits.)")
        return 0
    out = [f"# Questions that keep coming up, {kd.fmt(kd.today())}", ""]
    stale = 0
    for tp in sorted({r["topic"] for r in rows}):
        out += [f"## {tp.capitalize()}", ""]
        for r in sorted((r for r in rows if r["topic"] == tp), key=lambda r: -r["asked"]):
            old = r["check"] <= t
            stale += old
            out += [f"**{r['q']}**", "", r["a"], "", f"From {r['source']}; reviewed {_day(r['reviewed'])}; asked {r['asked']} times." + (" CHECK IT BEFORE THIS GOES: it's past its check date." if old else ""), ""]
    text = "\n".join(out)
    if write:
        print(f"Drafted: {desk.draft('faq-' + kd.today().isoformat(), text)} ({desk.plural(len(rows), 'question')}" + (f", {stale} to check first" if stale else "") + "). Kit sends nothing.")
    else:
        print(text)
    return 1 if stale else 0


# ------------------------------------------------------------------ decision or suggestion? (o52)
HEDGE = re.compile(r"(?i)\b(should probably|probably|maybe|perhaps|might|may want to|could (?:consider|look at)|consider(?:ing)?|it was suggested|suggest(?:ed|ion)s?|in principle|"
                   r"tentative(?:ly)?|lean(?:ing|s)? toward|ideally|would be (?:good|nice)|nice to have|explore|look into|think about|if possible|subject to|pending|tbc|tbd|"
                   r"provisional(?:ly)?|for now|unless)\b")
FIRM = re.compile(r"(?i)\b(decided|agreed|approved|rejected|confirmed|resolved|signed off|it was decided)\b")
DECIDES = re.compile(r"(?i)\b(decisions?|outcomes?|agreed|resolutions?|resolved)\b")


def cmd_unclear(argv):
    as_json = desk.flag(argv, "--json")
    if not argv:
        raise desk.Fail("kit-decisions unclear MINUTES [MINUTES ...] [--json]")
    out = []
    for f in argv:
        for b in _blocks(f):
            if b.kind == "heading" or len(b.text.split()) < 3:
                continue
            inside = bool(DECIDES.search(b.section or ""))
            for s in ([b.text] if b.kind in ("row", "cell") else doc.sentences(b.text)):
                h, firm = HEDGE.search(s), FIRM.search(s)
                if inside and h:
                    out.append({"file": pathlib.Path(f).name, "where": b.where, "line": " ".join(s.split()), "why": f'it\'s under {b.section}, and says "{h.group(0).lower()}"'})
                elif not inside and firm and not h and not re.search(r"(?i)\b(?:previous|last (?:meeting|time)|minutes (?:were|of))\b", s):
                    out.append({"file": pathlib.Path(f).name, "where": b.where, "line": " ".join(s.split()), "why": f'it says "{firm.group(0).lower()}", and it isn\'t under Decisions'})
    if as_json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 1 if out else 0
    for r in out:
        print(f"Decision or suggestion? \"{kd.clip(r['line'], 150)}\"\n  {r['file']}, {r['where']}: {r['why']}")
    print(f"{desk.plural(len(argv), 'file')} read; " + (f"{desk.plural(len(out), 'line')} for the chair to settle before one becomes a commitment." if out else "nothing unclear by its words.")
          + " By the words: for the chair to judge.")
    return 1 if out else 0


# ------------------------------------------------------------------ a test label on a production drawing (o55)
ENVS = (("production", re.compile(r"(?i)(?<![a-z0-9])(?:prod|production|prd|live)(?![a-z0-9])")), ("test", re.compile(r"(?i)(?<![a-z0-9])(?:test|tst|uat|sit|qa)(?![a-z0-9])")),
        ("development", re.compile(r"(?i)(?<![a-z0-9])(?:dev|development|sandbox|sbx)(?![a-z0-9])")), ("staging", re.compile(r"(?i)(?<![a-z0-9])(?:stag(?:e|ing)|pre-?prod|ppd)(?![a-z0-9])")),
        ("disaster recovery", re.compile(r"(?<![A-Za-z0-9])DR(?![A-Za-z0-9])|(?i:disaster recovery)")))


def _envs(text):
    return [name for name, rx in ENVS if rx.search(text or "")]


def cmd_env(argv):
    ad = _ad()
    path = ad.store("shared-services")
    if argv[:1] == ["clear"]:
        if len(argv) != 2 or not argv[1].strip():
            raise desk.Fail('kit-diaglint env clear "A SHARED SERVICE"')
        d = desk.load(path, "kit-diaglint", {"rows": []}, True)
        if not any(r["name"].lower() == argv[1].strip().lower() for r in d["rows"]):
            d["rows"].append({"id": desk.new_id(d), "name": " ".join(argv[1].split())[:80], "on": kd.today().isoformat()})
            desk.save(path, d, "kit-diaglint")
        print(f"Cleared as shared: {argv[1].strip()}. It may sit on a drawing of any environment.")
        return 0
    cleared = [r["name"] for r in desk.load(path, "kit-diaglint", {"rows": []})["rows"]] if path.exists() else []
    if argv[:1] == ["cleared"]:
        print("\n".join(cleared) or 'None yet: kit-diaglint env clear "DNS"')
        return 0
    said = desk.opt(argv, "--is")
    if not argv:
        raise desk.Fail('kit-diaglint env DIAGRAM... [--is production|test|...] | env clear "A SHARED SERVICE" | env cleared')
    import kit_archsys
    n = bad = 0
    for f in argv:
        for pg in kit_archsys.pages(f):
            boxes = [dict(c, name=" ".join(str(c.get("label") or c["name"]).split())) for c in pg["comps"].values() if c.get("name")]
            boxes = [c for c in boxes if not any(re.search(r"(?<![a-z0-9])" + re.escape(x.lower()) + r"(?![a-z0-9])", c["name"].lower()) for x in cleared)]      # the whole label: the environment is often in brackets
            named = [(c, _envs(c["name"])) for c in boxes]
            own = (_envs(said) or [said.lower()]) if said else _envs(f"{pg['page']} {pathlib.Path(pg['file']).stem.replace('_', ' ').replace('-', ' ')}")
            n += len(boxes)
            where = f"{pg['file']}, {pg['page']}"
            if len(own) == 1:
                for c, e in named:
                    if e and own[0] not in e:
                        bad += 1
                        print(f"  {where}: \"{c['name']}\" [{c['id']}] says {e[0]} on a {own[0]} drawing")
                continue
            tally = {}
            for _c, e in named:
                for x in e:
                    tally[x] = tally.get(x, 0) + 1
            if not tally:
                bad += 1
                print(f"  {where}: neither the drawing nor a single box says which environment this is")
            elif len(tally) > 1:
                most = max(tally, key=lambda k: tally[k])
                for c, e in named:
                    if e and most not in e:
                        bad += 1
                        print(f"  {where}: \"{c['name']}\" [{c['id']}] says {e[0]}; most boxes here say {most}, and the drawing's name doesn't say which it is")
    print(f"{desk.plural(n, 'box', 'boxes')} read; {bad} to settle." + (f" {desk.plural(len(cleared), 'shared service')} cleared and passed over." if cleared else "")
          + " The number in brackets is the box's id in the diagram.")
    return 1 if bad else 0


# ------------------------------------------------------------------ two options, one supplier (o57)
SUPPLIERS = {"Amazon": "aws; amazon; s3; ec2; rds; dynamodb; redshift; eks; aurora", "Microsoft": "azure; microsoft; entra; office 365; m365; sql server; dynamics; power bi; sharepoint; github",
             "Google": "google; gcp; bigquery; gke; workspace", "Oracle": "oracle; exadata; oci; peoplesoft; netsuite", "IBM": "ibm; red hat; rhel; openshift; db2; ansible",
             "Broadcom": "vmware; vsphere; broadcom; nsx", "Salesforce": "salesforce; slack; tableau; mulesoft", "SAP": "sap; hana; successfactors", "Cisco": "cisco; splunk; webex; meraki",
             "Dell": "dell; emc; powerstore", "ServiceNow": "servicenow", "Snowflake": "snowflake", "Databricks": "databricks", "Atlassian": "atlassian; jira; confluence"}
OPTION = re.compile(r"(?i)^(?:\d+(?:\.\d+)*\.?\s+)?(?:option|alternative|approach|candidate|scenario)\b")


def _suppliers(extra):
    out = {k: [x.strip() for x in v.split(";")] for k, v in SUPPLIERS.items()}
    try:
        p = kd.library_root()
        more = json.loads((pathlib.Path(p) / "radar" / "suppliers.json").read_text(encoding="utf-8-sig")) if p else {}
        for k, v in (more or {}).items():
            out.setdefault(str(k), []).extend(str(x).strip() for x in (v.split(";") if isinstance(v, str) else v) if str(x).strip())
    except FileNotFoundError:
        pass                                  # quiet: the built-in list still stands when there's no list of your own
    except (OSError, ValueError, AttributeError, TypeError) as ex:      # your own list was passed over without a word before 1.10
        print(f"kit-vendors: your own suppliers list, radar/suppliers.json, can't be read ({str(ex)[:120]}), so this goes by Kit's list alone", file=sys.stderr)
    for part in (extra or "").split(";"):
        name, _, prods = part.partition(":")
        if name.strip():
            out.setdefault(name.strip(), []).extend([x.strip() for x in prods.split(",") if x.strip()] or [name.strip()])
    for k in out:
        out[k] = sorted({k.lower(), *[x.lower() for x in out[k]]}, key=len, reverse=True)
    return out


def cmd_rests_on(argv):
    extra, as_json = desk.opt(argv, "--suppliers"), desk.flag(argv, "--json")
    if len(argv) != 1:
        raise desk.Fail('kit-vendors rests DOCUMENT [--suppliers "Supplier: product, product; Another: product"] [--json]')
    opts = {}
    for b in _blocks(argv[0]):
        if OPTION.match(b.section or "") and b.kind != "heading":
            opts.setdefault(b.section, []).append(b.text)
        elif b.kind == "row" and b.cells and OPTION.match(b.cells[0].strip()):
            opts.setdefault(b.cells[0].strip(), []).append(b.text)
    if len(opts) < 2:
        raise desk.Fail("couldn't find two options in it: a heading, or a table's first column, that starts with Option, Alternative, Approach, Candidate, or Scenario")
    sup, found = _suppliers(extra), {}
    for name, texts in opts.items():
        text = " ".join(texts)
        for s, words in sup.items():
            hit = [w for w in sorted(words) if re.search(r"(?i)(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", text)]     # sorted: the same answer every run
            if hit:
                found.setdefault(s, {})[name] = hit[:4]
    shared = {s: v for s, v in found.items() if len(v) >= 2}
    if as_json:
        print(json.dumps({"options": list(opts), "suppliers": found, "shared": sorted(shared)}, indent=1, ensure_ascii=False))
        return 1 if shared else 0
    for s, v in sorted(shared.items(), key=lambda x: (-len(x[1]), x[0])):
        print(f"{desk.plural(len(v), 'option')} rest on {s}: " + "; ".join(f"{kd.clip(o, 50)} ({', '.join(w)})" for o, w in v.items()))
    alone = sorted(s for s, v in found.items() if len(v) == 1)
    print(f"{desk.plural(len(opts), 'option')} read. " + (f"{desk.plural(len(shared), 'supplier')} {'sits' if len(shared) == 1 else 'sit'} under more than one: if that supplier fails, raises its price, or drops the product, they fail together."
                                                         if shared else "No supplier Kit knows sits under two of them.") + (f" Named under one only: {', '.join(alone)}." if alone else ""))
    print("By the names Kit knows (add yours with --suppliers, or radar/suppliers.json in the library). For you to judge.")
    return 1 if shared else 0


# ------------------------------------------------------------------ say it to the CFO (o58)
PLAIN_OK = set("USD CFO CEO CIO CTO IT US UK EU OK FY Q1 Q2 Q3 Q4 PDF ID AM PM TBD TBC".split())
ASKING = re.compile(r"(?i)\b(?:approv\w+|recommend\w*|request(?:s|ed|ing)? (?:funding|approval|budget)|decision (?:needed|required|sought)|we ask|asks? the|seeking)\b")
COSTS = re.compile(r"(?i)\b(?:cost|costs|budget|capex|opex|saving|savings|spend|licen[cs]e fees?|per year|annual(?:ly)?|payback|funding|price|run[- ]rate)\b")


def cmd_cfo(argv):
    write = desk.flag(argv, "--write")
    if len(argv) != 1:
        raise desk.Fail("kit-onepager cfo DOCUMENT [--write]")
    blocks = _blocks(argv[0])
    whole = " ".join(b.text for b in blocks)
    units = list(_units(blocks))
    money = sorted(((max(m[0] for m in doc.money(s)), w, s) for w, s in units if doc.money(s)), key=lambda x: -x[0])[:6]
    costs = [(w, s) for w, s in units if COSTS.search(s) and not doc.money(s)][:2]
    about = next((b for b in blocks if b.kind != "heading" and re.search(r"(?i)\b(?:summary|overview|purpose|introduction|background)\b", b.section or "") and len(b.text.split()) >= 8), None) \
        or next((b for b in blocks if b.kind == "para" and len(b.text.split()) >= 8), None)
    asks = [(w, s) for w, s in units if ASKING.search(s)][:3]
    page = list(dict.fromkeys([s for _a, _w, s in money] + [s for _w, s in costs] + (doc.sentences(about.text)[:2] if about else []) + [s for _w, s in asks]))
    terms = {}
    for s in page:
        for t in re.findall(r"\b[A-Z][A-Z0-9]{1,5}s?\b", s):
            t = t[:-1] if t.endswith("s") and t[:-1].isupper() else t
            if t not in PLAIN_OK and not t.isdigit() and not re.search(r"\(\s*" + re.escape(t) + r"\s*\)", whole):
                terms[t] = terms.get(t, 0) + 1
    name = pathlib.Path(argv[0]).stem
    out = [f"# {name}, money first", "", "## The money", ""]
    out += [f"- {kd.clip(s, 220)} ({w})" for _a, w, s in money] or ["- ______ (the document states no amount: a CFO will ask for one)"]
    out += [f"- {kd.clip(s, 220)} ({w})" for w, s in costs]
    out += ["", "## What it is", ""] + ([f"- {kd.clip(s, 220)}" for s in doc.sentences(about.text)[:2]] if about else ["- ______ (no summary found)"])
    out += ["", "## What you're asked to decide", ""] + ([f"- {kd.clip(s, 220)} ({w})" for w, s in asks] or ["- ______ (the document doesn't say what it wants decided)"])
    out += ["", "## Terms that still need a sentence", ""] + ([f"- {t}: used {n} time{'s' if n != 1 else ''} above and never spelled out in the document" for t, n in sorted(terms.items(), key=lambda x: (-x[1], x[0]))]
                                                             or ["- None: every short form above is spelled out somewhere in the document."])
    long_ = [s for s in page if len(s.split()) > 32]
    if long_:
        out += ["", "## Sentences to shorten", ""] + [f"- {len(s.split())} words: {kd.clip(s, 110)}" for s in long_[:4]]
    out += ["", "The design's own sentences, chosen and put in a CFO's order; none is reworded. For you to put into plain words.", ""]
    text = "\n".join(out)
    if write:
        print(f"Drafted: {desk.draft('cfo-' + _slug(name), text)}")
    else:
        print(text)
    return 1 if not money or terms else 0


# ------------------------------------------------------------------ a practice round for a new architect (o59)
DECIDED = re.compile(r"(?i)\b(?:we (?:chose|selected|decided|will use|recommend|have chosen)|the decision is|decision:|selected option|the (?:chosen|preferred|recommended|selected) (?:option|approach|solution|pattern|design)"
                     r"|is the preferred|was (?:chosen|selected)|will be (?:hosted|built|deployed|implemented) (?:on|in|with|using)|option [a-z0-9]+ (?:is|was) (?:chosen|selected|recommended))\b")


def cmd_practice(argv):
    write, mine, key = desk.flag(argv, "--write"), desk.opt(argv, "--mine"), desk.flag(argv, "--key")
    if len(argv) != 1:
        raise desk.Fail("kit-rehearse practice DESIGN [--write] [--key] | practice DESIGN --mine YOUR-ANSWERS")
    blocks = _blocks(argv[0])
    name, n, out, keys, last = pathlib.Path(argv[0]).stem, 0, [], [], None
    for b in blocks:
        if b.kind == "heading":
            out += ["", f"## {b.text}", ""]
            continue
        if b.section != last and not out:
            out += [f"## {b.section}", ""]
        last = b.section
        parts = []
        for s in ([b.text] if b.kind in ("row", "cell") else doc.sentences(b.text)):
            if DECIDED.search(s):
                n += 1
                keys.append((n, b.where, " ".join(s.split())))
                parts.append(f"[Decision {n}: what would you decide here, and why?]")
            else:
                parts.append(s)
        out.append(" ".join(parts))
    if not keys:
        raise desk.Fail(f"{pathlib.Path(argv[0]).name} states no decision in words Kit knows (\"we chose\", \"the preferred option\", \"will be hosted on\"): nothing to take out")
    if mine:
        p = pathlib.Path(mine).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {mine}")
        yours = {int(m.group(1)): m.group(2).strip() for m in re.finditer(r"(?m)^\s*(?:Decision\s+)?(\d{1,3})\s*[:.)]\s*(.+)$", p.read_text(encoding="utf-8", errors="replace"))}
        for i, where, s in keys:
            print(f"Decision {i} ({where})\n  Yours:        {yours.get(i, '(nothing written)')}\n  The design's: {s}")
        print(f"{len(keys)} decisions; you wrote {sum(1 for i, _w, _s in keys if i in yours)}. Where yours differs, the design's reasons are around it in the original: read those next.")
        return 0
    head = [f"# Practice round: {name}", "", f"The design with its {desk.plural(len(keys), 'decision')} taken out. Write yours as lines like \"3: what I'd do, and why\", then: "
            f"kit-rehearse practice FILE --mine YOUR-ANSWERS", ""]
    text = "\n".join(head + out) + "\n"
    answers = "\n".join([f"# Key: {name}", ""] + [f"{i}. {s} ({where})" for i, where, s in keys]) + "\n"
    if write:
        print(f"Drafted: {desk.draft('practice-' + _slug(name), text)}")
        print(f"The key:  {desk.draft('practice-' + _slug(name) + '-key', answers)} (don't open it until you've written yours)")
    else:
        print(answers if key else text)
        if not key:
            print(f"{desk.plural(len(keys), 'decision')} taken out. --key shows them; --write saves both.")
    return 0


# ------------------------------------------------------------------ the number everything rests on (n11)
def cmd_rests(fx, argv):
    """fx is kit-facts itself: its sheet, and its way of finding a fact's name in a sentence."""
    as_json, top = desk.flag(argv, "--json"), desk.number(desk.opt(argv, "--top", "5"), "--top", 1, 50, True)
    if len(argv) != 1:
        raise desk.Fail("kit-facts rests PROJECT [--top 5] [--json]")
    try:
        project = doc.project_dir(argv[0])
    except doc.Stop as e:
        raise desk.Fail(str(e))
    rows = fx.read_sheet(project)
    if not rows:
        raise desk.Fail(f"{project.name} has no fact sheet yet (kit-facts set {project.name} KEY VALUE --write)")
    files = [f for f in doc.drafts(project) if f.suffix.lower() in doc.READABLE]
    use = {r["key"]: {"places": set(), "docs": set(), "sums": 0} for r in rows}
    for f in files:
        try:
            blocks = doc.blocks(f)
        except Exception as e:  # noqa: BLE001 - one draft that can't be read is said; the others still count
            print(f"({f.name} couldn't be read: {type(e).__name__})")
            continue
        for b in blocks:
            if b.kind == "heading":
                continue
            for r in rows:
                if fx.mention_spans(b.text, r):
                    u = use[r["key"]]
                    u["places"].add((f.name, b.section))
                    u["docs"].add(f.name)
                    u["sums"] += bool(doc.money(b.text) or re.search(r"(?i)\b(?:total|sized?|sizing|capacity|therefore|so we|which gives|times|multipl\w+|per (?:user|month|year|day))\b", b.text))
    t, out = kd.today(), []
    for r in rows:
        u = use[r["key"]]
        agreed = kd.parse_date(r["agreed"])
        age = (t - agreed).days if agreed else None
        out.append({"key": r["key"], "value": (r["value"] + " " + r["unit"]).strip(), "places": len(u["places"]), "documents": len(u["docs"]), "in_sums": u["sums"],
                    "from": r["source"], "by": r["by"], "checked": agreed.isoformat() if agreed else None, "days": age,
                    "weight": len(u["places"]) + 2 * u["sums"]})
    out.sort(key=lambda r: (-r["weight"], r["key"].lower()))
    out = [r for r in out if r["places"]][:int(top)]
    if as_json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 0
    if not out:
        print(f"None of the {len(rows)} agreed figures is named in {project.name}'s {desk.plural(len(files), 'draft')}.")
        return 0
    weak = 0
    print(f"{project.name}: the figures the most rests on")
    for r in out:
        flags = ([] if r["from"] else ["no source"]) + ([] if r["by"] else ["nobody named for it"]) + (["never dated"] if r["days"] is None else [f"last checked {r['days']} days ago"] if r["days"] > 180 else [])
        weak += bool(flags)
        print(f"  {r['key']} = {r['value']}: used in {desk.plural(r['places'], 'section')} of {desk.plural(r['documents'], 'draft')}" + (f", {r['in_sums']} of them a sum or a cost" if r["in_sums"] else ""))
        print(f"    from {r['from'] or '(no source)'}, by {r['by'] or '(nobody named)'}, " + (f"agreed {kd.fmt(dt.date.fromisoformat(r['checked']))}" if r["checked"] else "no date") + (". CHECK: " + ", ".join(flags) if flags else ""))
    print(f"{desk.plural(len(files), 'draft')} read. " + (f"{weak} of these {'needs' if weak == 1 else 'need'} checking before anything more rests on {'it' if weak == 1 else 'them'}." if weak else "Each has a source, a name, and a recent date.")
          + " Ranked by how much names it, not by the arithmetic.")
    return 1 if weak else 0


# ------------------------------------------------------------------ the first hour of an outage (n14)
SEES = re.compile(r"(?i)\b(?:users?|customers?|clients?|staff|members?|callers?|the business)\b.{0,80}\b(?:see|sees|unable|cannot|can't|errors?|unavailable|degrad\w+|slow\w*|time-?outs?|lose|lost|fail\w*|read-only|queue\w*)\b")
LOOK = re.compile(r"(?i)\b(?:monitor\w*|alert\w*|dashboards?|logs?|logging|health ?checks?|metrics?|runbooks?|status page|probes?|heartbeat|trace\w*)\b")
CALL = re.compile(r"(?i)\b(?:on-?call|escalat\w+|support (?:team|group|desk)|service desk|help ?desk|duty manager|incident manager|vendor support|operations team|(?:service|system|product|platform) owner"
                  r"|dba team|network team|security team)\b")
PERSONAL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|\+?\d[\d ().-]{7,}\d")


def card_text(design):
    """(the card as Markdown, the parts the design doesn't say) for a design's first hour. The tabletop packet carries it too (1.9.9)."""
    units = list(_units(_blocks(design)))
    got = {"What users would see": [(w, s) for w, s in units if SEES.search(s)][:5],
           "What to look at first": [(w, s) for w, s in units if LOOK.search(s)][:5],
           "Whom to call, by role": [(w, PERSONAL.sub("[left out]", s)) for w, s in units if CALL.search(s)][:5]}
    name = pathlib.Path(design).stem
    out, gaps = [f"# The first hour of an outage: {name}", "", f"From the design's own words, {kd.fmt(kd.today())}. A blank is a gap in the design, not in this card.", ""], []
    for head, rows in got.items():
        out += [f"## {head}", ""]
        if rows:
            out += [f"- {kd.clip(s, 200)} ({w})" for w, s in rows]
        else:
            gaps.append(head.lower())
            out += ["- ______________________________ (NOT IN THE DESIGN: fill this in before go-live)"]
        out.append("")
    out += ["Roles only: a name, an address or a number in the design is left out here, and belongs in the on-call list.", ""]
    return "\n".join(out), gaps


def cmd_card(argv):
    write = desk.flag(argv, "--write")
    if len(argv) != 1:
        raise desk.Fail("kit-recovery card DESIGN [--write]")
    text, gaps = card_text(argv[0])
    name = pathlib.Path(argv[0]).stem
    if write:
        print(f"Drafted: {desk.draft('outage-card-' + _slug(name), text)}" + (f". Gaps: {', '.join(gaps)}." if gaps else "."))
    else:
        print(text)
    return 1 if gaps else 0


# ------------------------------------------------------------------ requirements nobody tested (n15)
RESULT = re.compile(r"(?i)\b(pass(?:ed)?|fail(?:ed)?|blocked|not run|not executed|pending|skipped)\b")


DAY = re.compile(r"\d{1,2}-[A-Z][a-z]{2}-\d{4}|\d{4}-\d{2}-\d{2}")


def result_day(text, m):
    """The day of a result: the one after its verdict, else the last one before it (1.9.13: the first in the whole case was often the day it was planned)."""
    before = [d for d in map(kd.parse_date, DAY.findall(text[:m.start()])) if d]
    return kd.parse_date(text[m.end():m.end() + 60]) or (before[-1] if before else kd.parse_date(text))


def untested(tr, res, a):
    """tr is kit-trace itself, res the matrix it built. Requirements a test case names, whose result is missing or older than the design."""
    plan = res["sources"].get("test_plan")
    if not plan:
        raise desk.Fail("no test plan in the project (name it with 'test-plan', or use --test-plan): nothing to check results against")
    cases = {label: text for label, text, _i in tr.units(tr.Doc(pathlib.Path(plan)), "test")}
    if getattr(a, "results", None):
        p = pathlib.Path(a.results).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {a.results}")
        for label, text, _i in tr.units(tr.Doc(p), "test"):
            cases[label] = cases.get(label, "") + "\n" + text
    gds = res["sources"].get("gds")
    changed, how = None, ""
    if gds:
        head = "\n".join(tr.Doc(pathlib.Path(gds)).lines[:80])
        dates = [kd.parse_date(m.group(0)) for m in re.finditer(r"\d{1,2}-[A-Z][a-z]{2}-\d{4}|\d{4}-\d{2}-\d{2}", head)]
        dates = [d for d in dates if d and d <= kd.today()]
        if dates and re.search(r"(?i)\b(?:version|revision|history|changed|updated|date)\b", head):
            changed, how = max(dates), "the latest date in its version history"
        else:
            changed, how = dt.date.fromtimestamp(pathlib.Path(gds).stat().st_mtime), "when its file last changed"
    out = []
    for r in res["rows"]:
        refs = [e["ref"] for e in r["tests"]]
        if not refs:
            continue                           # no test case names it: kit-trace's own "untested" gap already says so
        runs = []
        for ref in refs:
            text = cases.get(ref, "")
            m = RESULT.search(text)
            verdict = m.group(1).lower() if m else ""
            day = result_day(text, m) if m else None
            if verdict.startswith(("pass", "fail")):
                runs.append((ref, verdict, day))
        if not runs:
            out.append({"id": r["id"], "text": r["text"], "tests": refs, "why": "no result recorded for " + ", ".join(refs)})
        elif changed and all(d is None or d < changed for _r, _v, d in runs):
            newest = max((d for _r, _v, d in runs if d), default=None)
            out.append({"id": r["id"], "text": r["text"], "tests": refs,
                        "why": (f"last result {kd.fmt(newest)}, before the design changed ({kd.fmt(changed)})" if newest else "its result has no date, so it can't be set beside the design's last change")})
    if a.json:
        print(json.dumps({"project": res["project"], "design_changed": changed.isoformat() if changed else None, "by": how, "untested": out}, indent=1, ensure_ascii=False))
        return 1 if out else 0
    for r in out:
        print(f"{r['id']}: {r['why']}\n    {kd.clip(r['text'], 140)}")
    named = sum(1 for r in res["rows"] if r["tests"])
    print(f"{res['project']}: {named} of {len(res['rows'])} requirements have a test case; " + (f"{len(out)} of those have no result that stands." if out else "each has a result newer than the design.")
          + (f" The design's last change: {kd.fmt(changed)} ({how})." if changed else " No design to date the results against."))
    return 1 if out else 0


# ------------------------------------------------------------------ the exception that became normal (n16)
def cmd_normal(argv):
    import kit_compliance as kc
    reg, as_json = desk.opt(argv, "--register"), desk.flag(argv, "--json")
    desk.done(argv, "kit-exceptions normal [--register FILE] [--json]")
    path = kc.exception_register(None, reg)
    if not path or not pathlib.Path(path).exists():
        raise desk.Fail("no exception register yet (kit-exceptions add ... --write starts one)")
    _text, found, recs = kc.load_exceptions(path)
    if found is None:
        raise desk.Fail(f"{path} has no table with ID and Expiry columns")
    every, recs = len(recs), [r for r in recs if r["status_n"] not in ("candidate", "revoked")]
    out = []
    pol = lambda r: " ".join(re.sub(r"(?i)\b(?:v(?:ersion)?\s*\d[\d.]*|section|sec\.|§)\b", " ", r["policy"]).lower().split())  # noqa: E731
    by = {}
    for r in recs:
        by.setdefault((pol(r), r["system"].strip().lower()), []).append(r)
    for (_p, _s), rows in by.items():
        again = len(rows) - 1 + sum(max(len(re.findall(r"(?i)\brenew(?:ed|al)\b", r[k])) for k in ("reason", "status", "evidence", "ticket")) for r in rows)      # one renewal told in two columns is one
        if again >= 2 and rows[0]["system"].strip():
            out.append({"kind": "renewed", "policy": rows[0]["policy"], "ids": [r["id"] for r in rows], "times": again,
                        "ask": f"{rows[0]['system']} has had its exception to {rows[0]['policy']} renewed {again} times ({', '.join(r['id'] for r in rows)}). Is the standard still right for a system like it, or is this now how it's done?"})
    groups = {}
    for r in recs:
        groups.setdefault(pol(r), []).append(r)
    for _p, rows in groups.items():
        seen = []
        for r in rows:
            w = kp.words(r["reason"])
            g = next((g for g in seen if w and len(w & g["words"]) / max(1, min(len(w), len(g["words"]))) >= .5), None)
            if g is None:
                g = {"words": set(w), "rows": []}
                seen.append(g)
            g["rows"].append(r)
        for g in seen:
            systems = sorted({r["system"].strip() for r in g["rows"] if r["system"].strip()})
            if len(systems) >= 3:
                out.append({"kind": "one reason", "policy": g["rows"][0]["policy"], "ids": [r["id"] for r in g["rows"]], "times": len(systems),
                            "ask": f"{len(systems)} designs have needed the same exception to {g['rows'][0]['policy']}, for one reason (\"{kd.clip(g['rows'][0]['reason'], 90)}\"): "
                                   f"{', '.join(r['id'] for r in g['rows'])}. Should the standard say so, instead of each design asking?"})
    if as_json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 1 if out else 0
    for r in out:
        print("- " + r["ask"])
    left = f" ({every - len(recs)} more only proposed or revoked, and left out)" if every > len(recs) else ""        # as many as the list shows (1.9.12)
    print(f"{desk.plural(len(recs), 'exception')} read{left}. " + (f"{desk.plural(len(out), 'question')} for the owner of the standard." if out else "None renewed more than once, and no reason shared by three designs."))
    return 1 if out else 0


# ------------------------------------------------------------------ a design in ten years (n17)
def decade(dr, life, root, a):
    """dr is kit-depradar itself, life what kit-lifecycle knows. The platforms this design names, by the year their support ends."""
    p = pathlib.Path(a.decade).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {a.decade}")
    blocks = dr.blocks(p)
    if blocks is None:
        raise desk.Fail(f"can't read {p.name}")
    whole = " ".join(t for _s, t in blocks)
    m = re.search(r"(?i)\b(?:expected|design|service|useful|planned) (?:life|lifetime|lifespan)\b[^.\n]{0,40}?(\d{1,2})\s*years?", whole)
    years = a.years or (int(m.group(1)) if m else 10)
    t = dt.date.fromisoformat(a.today) if a.today else kd.today()
    radar, rows, undated = dr.kr.radar_dir(root), [], []
    for item in life.get("items", []):
        rxs, want = dr.patterns(dr.names_for(item["product"], radar)), dr.version_key(item)
        hit = None
        for section, text in blocks:
            for mm in (mm for rx in rxs for mm in rx.finditer(text)):
                ver = mm.group("ver")
                if not ver or not want or dr.same_cycle(ver, want):
                    hit = hit or section
        if not hit:
            continue
        end = item.get("extended") or item.get("eol")
        who = ", ".join(item.get("owners") or []) or "(no owner in the inventory)"
        label = f"{item['product']} {want or item.get('version') or ''}".strip()
        day = kd.parse_date(str(end)) if end else None
        if not day:
            undated.append((label, who, hit))
        else:
            rows.append((day, label, who, hit))
    last = t.year + int(years)
    if a.json:
        print(json.dumps({"document": p.name, "years": int(years), "replace": [{"by": d.isoformat(), "what": w, "who": who, "section": s} for d, w, who, s in sorted(rows) if d.year <= last],
                          "no_date": [{"what": w, "who": who, "section": s} for w, who, s in undated]}, indent=1, ensure_ascii=False))
        return 1 if any(d.year <= last for d, *_ in rows) else 0
    print(f"{p.name}: an expected life of {int(years)} years ({'its own words' if m and not a.years else 'the default; --years N, or say it in the design'}), to {last}")
    inside = [r for r in sorted(rows) if r[0].year <= last]
    for year in sorted({d.year for d, *_ in inside}):
        print(f"  {year}" + (" (already past)" if year < t.year else ""))
        for d, what, who, section in inside:
            if d.year == year:
                print(f"    {what}: support ends {kd.fmt(d)}; {who} would have to replace it ({section})")
    if not inside:
        print("  Nothing the inventory dates ends inside that life.")
    for what, who, section in undated:
        print(f"  No end date known: {what} ({who}; {section})")
    out = [r for r in rows if r[0].year > last]
    print(f"{desk.plural(len(inside), 'part')} of this design will need replacing before {last}" + (f"; {len(out)} outlast it" if out else "") + (f"; {len(undated)} with no date to go by" if undated else "")
          + ". From the names the inventory knows: a product the design calls something else isn't here.")
    return 1 if inside else 0
