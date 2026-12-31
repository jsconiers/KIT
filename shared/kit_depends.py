"""kit_depends: what needs what (1.9.8): a small model of dependencies read from a runbook's own steps, for two questions.

  kit-recovery order RUNBOOK [--json]
        does the runbook start anywhere? Each step is read for the systems it brings up (start, restore, deploy, promote...) and
        the ones it only uses. A step that uses something a later step brings up is out of order; one that uses something no step
        brings up, and the page never says is already there, rests on nothing; "the system" or "the service" with no name is a
        system nobody named. It ends with the first step that could really be first.
  kit-recovery outage "SERVICE" [--from DAY] [--days 7] [--doc RUNBOOK]... [--json FILE | --ics FILE] [--as-json]
        one outage across every plan: take a service away for a week, and what was counting on it: the demos, rehearsals and
        go-lives on the calendar, the to-dos due, and the dated lines in your projects' documents that name it, or name something
        that needs it (from the runbooks you give with --doc, and "- A needs B, C" lines in memory/context/depends.md).

  steps(blocks)             [{"n", "where", "text", "makes": [names], "uses": [names], "unnamed": [words]}], and the names the page says are there already
  problems(steps, given)    {"late": [...], "never": [...], "unnamed": [...], "start": n or None}
  needs(steps)              {name: {what it needs}} for every system a step brings up
  affected(name, graph)     {everything that needs NAME, directly or through something else: the chain back to it}

  read_order(path), order_lines(...)       what `order` says of a runbook, as lines (1.9.9: the tabletop packet carries them too)
  own_graph(docs), outage_report(...), outage_lines(...)   the same for `outage`

It reads the words: a name is "the Orders database", "Billing API", `queue-7` in backticks, or a bare DNS or VPN; what a step
"brings up" is decided by its verb. A real runbook will say things this misses, so every finding quotes its step. Read only.
The two commands themselves are in kit_dependsmore since 1.9.9, with what they gained there: the arrows of your diagrams and the
CMDB's links, a runbook's steps by who does them, and the packet for a tabletop.
"""
import datetime as dt
import pathlib
import re

KINDS = ("message queue", "load balancer", "domain controller", "file share", "data store", "database", "datastore", "db", "service", "api", "queue", "topic", "cluster", "server",
         "servers", "balancer", "cache", "gateway", "vault", "bucket", "site", "region", "network", "firewall", "portal", "app", "application", "job", "scheduler", "broker", "replica",
         "standby", "pipeline", "registry", "proxy", "directory", "share", "storage", "volume", "warehouse", "index", "console", "agent", "listener", "endpoint", "certificate", "certificates")
KIND = re.compile(r"(?i)(?<![\w-])(" + "|".join(re.escape(k) for k in KINDS) + r")(?![\w-])(?! (?:desk|team|teams|owner|owners|level|account|accounts|catalog|manager|provider|pack|window|request|ticket))")
BARE = re.compile(r"(?<![\w-])(DNS|VPN|SSO|LDAP|NTP|SMTP|CDN|WAF|MQ|IAM|KMS|PKI|SAN|NAS)(?![\w-])")
TICK = re.compile(r"`([^`\n]{2,40})`")
GENERIC = re.compile(r"\b(?:the|this|that) (?:system|platform|solution|environment|component|tool)\b", re.I)
MAKES = re.compile(r"\b(?:re)?(?:start|boot|launch|restore|rebuild|recreate|deploy|provision|create|enable|mount|promote|install|recover|activate|initiali[sz]e|bring(?:ing)? (?:up|back|online)|"
                   r"spin(?:ning)? up|power(?:ing)? on|turn(?:ing)? on|fail(?:ing)? over to|switch(?:ing)? (?:over )?to|stand(?:ing)? up)(?:s|ed|ing)?\b", re.I)
GIVEN_HEAD = re.compile(r"(?i)\b(?:prerequisite|before you (?:start|begin)|assum|precondition|given|already (?:in place|there|up)|dependenc|in place)\w*")
SKIP_HEAD = re.compile(r"(?i)\b(?:purpose|scope|overview|background|contact|revision|history|glossary|reference|owner|approval|sign-?off|summary|introduction)\b")
STOP = set("""the a an our this that each every its their your new old same other any all then and or to of on in at from with for against into up it is are be been not no once after before
when until while if so as by via over under through than can could should must will may has have had do does did restore restart start check verify run point confirm test use using bring
back tell ask call notify wait ensure make log sign switch fail promote deploy enable disable mount update set open close stop connect reconnect reach reaches reached reaching whether
that's it's there here now first second third next last latest main whole both either""".split())


def clean(name):
    words = [w for w in re.split(r"\s+", name.strip().strip("`.,;:()")) if w]
    while words and words[0].lower() in STOP:
        words = words[1:]
    return " ".join(words)


def names_in(text):
    """The systems a sentence names, in order, each once: [(as written, key, where it starts)]. A kind with nothing before it ("the
    database") comes back with an empty key: a system that wasn't named."""
    found = []
    for m in TICK.finditer(text):
        found.append((m.group(1).strip(), m.group(1).strip().lower(), m.start()))
    for m in BARE.finditer(text):
        found.append((m.group(1), m.group(1).lower(), m.start()))
    for m in KIND.finditer(text):
        before = text[:m.start()]
        words, at = [], m.start()
        for w in reversed(list(re.finditer(r"[\w.'’-]+", before))[-3:]):
            gap = before[w.end():at]
            if gap.strip() or w.group(0).lower() in STOP or w.group(0)[-1] in ".,;:":
                break
            words.insert(0, w.group(0))
            at = w.start()
        kind = m.group(1)
        if not words and " " not in kind:
            found.append((kind, "", m.start()))            # "the database": which one?
            continue
        raw = " ".join(words + [kind])
        key = re.sub(r"\bdb\b", "database", raw.lower())
        key = re.sub(r"s$", "", key) if key.endswith(("servers", "certificates")) else key
        found.append((raw, key, at))
    out, seen = [], set()
    for raw, key, at in sorted(found, key=lambda x: x[2]):
        if any(at >= a2 and at < a2 + len(r2) and (raw, at) != (r2, a2) and len(r2) > len(raw) for r2, _k2, a2 in found):
            continue                                      # a bare DNS inside a longer name is that name
        if (key, at) not in seen and (key == "" or key not in {k for _r, k, _a in out}):
            seen.add((key, at))
            out.append((raw, key, at))
    return out


def steps(blocks):
    out, given, written, mode, texts, under = [], {}, {}, "steps", [], ""
    for b in blocks:
        if b.kind == "heading":
            mode = "given" if GIVEN_HEAD.search(b.text) else "skip" if SKIP_HEAD.search(b.text) else "steps"
            under = " ".join(b.text.split())
            continue
        text = " ".join(b.text.split())
        if text:
            texts.append((mode, b.where, text, names_in(text), under))
    for _mode, _where, _text, found, _under in texts:
        for raw, key, _at in found:
            if key:
                written.setdefault(key, raw)
    kinds = {}                                            # "the database" is the Orders database when the page names only one database
    for key in written:
        kinds.setdefault(key.rsplit(" ", 1)[-1], set()).add(key)
    for mode, where, text, found, under in texts:
        if mode == "skip":
            continue
        named, unnamed = [], [m.group(0) for m in GENERIC.finditer(text)]
        for raw, key, at in found:
            if not key:
                only = kinds.get(re.sub(r"\bdb\b", "database", raw.lower()), set())
                if len(only) == 1:
                    key = next(iter(only))
                else:
                    unnamed.append(f"the {raw.lower()}")
                    continue
            if key not in [k for _r, k, _a in named]:
                named.append((raw, key, at))
        if mode == "given":
            for _raw, key, _at in named:
                given[key] = text
            continue
        makes, uses = [], []
        verbs = [m.end() for m in MAKES.finditer(text)]
        for raw, key, at in named:
            # what a step brings up is what's named straight after one of its bringing-up verbs, in the same clause
            made = any(v <= at and not re.search(r"[,;.]|\b(?:and|then|to|at|on|against|with|from|over|via)\b", text[v:at]) and not names_between(text, v, at, named, key) for v in verbs)
            (makes if made else uses).append(key)
        out.append({"n": len(out) + 1, "where": where, "text": text, "makes": makes, "uses": [u for u in uses if u not in makes], "unnamed": unnamed, "under": under})
    return out, given, written


def names_between(text, a, b, found, me):
    return any(a <= at < b and key != me for _raw, key, at in found)


def problems(step_list, given=()):
    made_at = {}
    for s in step_list:
        for k in s["makes"]:
            made_at.setdefault(k, s["n"])
    late, never, unnamed = [], [], []
    for s in step_list:
        for k in s["uses"]:
            if k in given:
                continue
            if k in made_at and made_at[k] > s["n"]:
                late.append({"step": s["n"], "needs": k, "made_at": made_at[k], "text": s["text"]})
            elif k not in made_at:
                never.append({"step": s["n"], "needs": k, "text": s["text"]})
        if s["unnamed"]:
            unnamed.append({"step": s["n"], "words": s["unnamed"], "text": s["text"]})
    blocked = {x["step"] for x in late}
    start = next((s["n"] for s in step_list if s["n"] not in blocked), None)
    return {"late": late, "never": never, "unnamed": unnamed, "start": start}


def needs(step_list):
    graph = {}
    for s in step_list:
        for k in s["makes"]:
            graph.setdefault(k, set()).update(u for u in s["uses"] if u != k)
    return graph


def affected(name, graph):
    """{thing: [the chain from it back to NAME]} for everything that needs NAME."""
    key = name.lower().strip()
    out, todo = {}, [(key, [key])]
    while todo:
        cur, chain = todo.pop(0)
        for thing, deps in sorted(graph.items()):
            if cur in deps and thing not in out and thing != key:
                out[thing] = [thing] + chain
                todo.append((thing, [thing] + chain))
    return out


def read_file_graph(path, written=None):
    """{A: {B, C}} from "- A needs B, C" lines (memory/context/depends.md); WRITTEN, when given, takes each name as the page has it."""
    graph = {}
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except OSError:
        return graph
    for ln in text.splitlines():
        m = re.match(r"^\s*[-*]\s*(.+?)\s+(?:needs|depends on|requires|uses|rests on)\s+(.+?)\s*$", ln, re.I)
        if not m:
            continue
        a, deps = clean(m.group(1)), [clean(x) for x in re.split(r",| and ", m.group(2)) if clean(x)]
        for name in [a] + deps:
            if written is not None:
                written.setdefault(name.lower(), name)
        graph.setdefault(a.lower(), set()).update(d.lower() for d in deps)
    return graph


# ------------------------------------------------------------------ the screens
def read_order(path):
    """(steps, given, written, problems) for a runbook, or desk.Fail when it has no steps Kit can read."""
    import kit_archdocs as ad
    import kit_desk as desk
    step_list, given, written = steps(ad.read(path))               # a file that isn't there, or can't be read, is ad.read's own plain Fail
    if not step_list:
        raise desk.Fail(f"{pathlib.Path(path).name} has no steps Kit can read: a runbook's steps are its paragraphs, list lines or table rows under a heading that isn't its overview or its prerequisites")
    return step_list, given, written, problems(step_list, given)


def order_lines(name, step_list, given, written, p):
    """What `kit-recovery order` says of a runbook, a line a list entry."""
    import kit_desk as desk
    w = lambda k: written.get(k, k)  # noqa: E731
    named = list(dict.fromkeys(k for s in step_list for k in s["makes"] + s["uses"]))
    out = [f"{name}: {desk.plural(len(step_list), 'step')}, {desk.plural(len(named), 'system')} named" + (f" ({', '.join(w(k) for k in named[:8])}{', ...' if len(named) > 8 else ''})" if named else "")
           + (f"; said to be there already: {', '.join(w(k) for k in sorted(given))}" if given else "; nothing is said to be there already")]
    clip = lambda t: t if len(t) <= 150 else t[:147] + "..."  # noqa: E731
    if p["late"]:
        out.append(f"Out of order ({len(p['late'])}):")
        out += [f"  Step {x['step']} needs {w(x['needs'])}, which step {x['made_at']} brings up: \"{clip(x['text'])}\"" for x in p["late"]]
    if p["never"]:
        out.append(f"Used, and never brought up or said to be there ({len(p['never'])}):")
        out += [f"  Step {x['step']}: {w(x['needs'])}: \"{clip(x['text'])}\"" for x in p["never"]]
    if p["unnamed"]:
        out.append(f"A system nobody named ({len(p['unnamed'])}):")
        out += [f"  Step {x['step']} says \"{x['words'][0]}\": \"{clip(x['text'])}\"" for x in p["unnamed"]]
    if p["start"] is None:
        out.append("It starts nowhere: every step needs something a later step brings up.")
    elif p["start"] != 1:
        out.append(f"Where it could start: step {p['start']}, the first that needs nothing a later step brings up. Step 1 can't be first.")
    elif not (p["late"] or p["never"] or p["unnamed"]):
        out.append("It starts at step 1, and every step has what it needs by the time it runs.")
    else:
        out.append("It can start at step 1.")
    return out


READ_THE_WORDS = "Kit read the words: a name it didn't see as a system, or a verb it didn't take as bringing one up, isn't here."


DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b|\b(\d{1,2})[- ]([A-Z][a-z]{2})[a-z]*[- ,]+(\d{4})\b|\b([A-Z][a-z]{2})[a-z]* (\d{1,2}),? (\d{4})\b")
EVENT_KIND = (("go-live", r"go-?live|cut-?over|launch|release"), ("rehearsal", r"rehears|dry[- ]run|run-?through|practice"), ("demo", r"demo|showcase|walk-?through|show and tell"),
              ("test", r"\buat\b|test|drill|exercise|failover"), ("training", r"training|workshop|onboard"))


def _dates(text):
    out = []
    for m in DATE.finditer(text):
        try:
            if m.group(1):
                out.append(dt.date.fromisoformat(m.group(1)))
            elif m.group(2):
                out.append(dt.datetime.strptime(f"{m.group(2)} {m.group(3)} {m.group(4)}", "%d %b %Y").date())
            else:
                out.append(dt.datetime.strptime(f"{m.group(6)} {m.group(5)} {m.group(7)}", "%d %b %Y").date())
        except ValueError:
            continue
    return out


def _rx(name):
    return re.compile(r"(?i)(?<![a-z0-9])" + r"[\s_-]+".join(re.escape(w) for w in name.split()) + r"(?![a-z0-9])")


def hit(text, watch):
    """The first watched name TEXT holds, or ""."""
    return next((n for n, rx in watch if rx.search(text)), "")


def through(chain, w):
    """ "Reports portal needs Billing service, which needs Orders API" for a chain of names. """
    names = [w(x) for x in chain]
    return names[0] + " needs " + ", which needs ".join(names[1:]) if len(names) > 1 else names[0]


def outage(service, start, days, graph, raw_events, queue_lines, library_root, written=None):
    import kit_queue as kq
    import kit_roles
    end = start + dt.timedelta(days=days)
    chain = affected(service, graph)
    written = dict(written or {})
    written[service.lower()] = service
    w = lambda k: written.get(k, k)  # noqa: E731
    watch = [(service, _rx(service))] + [(n, _rx(n)) for n in chain]
    why = lambda n: "" if n.lower() == service.lower() or n.lower() not in chain else f" ({through(chain[n.lower()], w)})"  # noqa: E731
    out = {"service": service, "from": start.isoformat(), "to": (end - dt.timedelta(days=1)).isoformat(), "needs_it": {w(k): [w(x) for x in v] for k, v in sorted(chain.items())}, "events": [], "todos": [], "lines": []}
    a, b = dt.datetime.combine(start, dt.time(0)), dt.datetime.combine(end, dt.time(0))
    seen = set()
    for ev in raw_events if isinstance(raw_events, list) else []:
        if not isinstance(ev, dict) or str(ev.get("my_response") or "").lower() in ("declined", "decline"):
            continue
        s = kit_roles.when(ev.get("start"))
        if not s or not a <= s < b:
            continue
        title = str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)"
        n = hit(" ".join(str(ev.get(k) or "") for k in ("title", "subject", "notes", "description", "location")), watch)
        if n and (title.lower(), s) not in seen:
            seen.add((title.lower(), s))
            kind = next((k for k, rx in EVENT_KIND if re.search(rx, title, re.I)), "meeting")
            out["events"].append({"day": s.date().isoformat(), "at": "all day" if ev.get("all_day") else f"{s:%H:%M}", "title": title, "kind": kind, "names": n, "why": why(n)})
    for it in kq.open_items(queue_lines):
        if it["parent"] is not None:
            continue
        text = " ".join(queue_lines[it["line"]:it["end"]])
        n = hit(text, watch)
        m = re.search(r"\bdue (\d{1,2}-[A-Z][a-z]{2}-\d{4})", queue_lines[it["line"]])
        try:
            due = dt.datetime.strptime(m.group(1), "%d-%b-%Y").date() if m else None
        except ValueError:
            due = None
        if n and due and start <= due < end:
            title = re.sub(r"\s*\((?:added|updated)[^)]*\)\s*$", "", it["title"]).strip()
            out["todos"].append({"due": due.isoformat(), "title": title, "section": it["section"], "names": n, "why": why(n)})
    root = pathlib.Path(library_root) / "artifacts" if library_root else None
    for f in sorted(root.rglob("*")) if root and root.is_dir() else []:
        if not (f.is_file() and f.suffix.lower() in (".md", ".txt") and not any(p.startswith(".") for p in f.relative_to(root).parts)):
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ln in text.splitlines():
            n = hit(ln, watch)
            when = [d for d in _dates(ln) if start <= d < end] if n else []
            if when:
                out["lines"].append({"day": when[0].isoformat(), "project": f.relative_to(root).parts[0], "file": f.relative_to(root).as_posix(), "text": " ".join(ln.strip(" -*|#").split())[:160], "names": n, "why": why(n)})
    for k in ("events", "todos", "lines"):
        out[k].sort(key=lambda r: (r.get("day") or r.get("due"), r.get("title") or r.get("text")))
    return out


def next_monday(today):
    return today + dt.timedelta(days=(7 - today.weekday()) % 7 or 7)


def own_graph(docs=()):
    """({A: {B}}, {name: as written}) from memory/context/depends.md and the runbooks named."""
    import kit_archdocs as ad
    import kit_daily as kd
    written = {}
    graph = read_file_graph(kd.KIT / "memory" / "context" / "depends.md", written)
    for d in docs:
        got, _given, names = steps(ad.read(d))
        for k, v in names.items():
            written.setdefault(k, v)
        for k, v in needs(got).items():
            graph.setdefault(k, set()).update(v)
    return graph, written


def outage_report(service, start, days, graph, written, js=None, ics=None):
    """The report for one service away, read from the calendar, the to-do list and the library, and why the calendar wasn't read ("")."""
    import kit_calread
    import kit_daily as kd
    import kit_desk as desk
    import kit_queue as kq
    no_cal = no_list = ""
    try:
        raw = kit_calread.read(start, start + dt.timedelta(days=days), js, ics)
    except kit_calread.Fail as e:
        if js or ics:
            raise desk.Fail(str(e))
        raw, no_cal = [], str(e)                         # no calendar to read isn't a reason to say nothing about the to-dos and the documents
    try:
        lines = kq.load(kd.KIT / "QUEUE.md")
    except FileNotFoundError:
        lines = []
    except (OSError, SystemExit, ValueError) as e:
        lines, no_list = [], getattr(e, "strerror", "") or "it isn't plain text"
    root = kd.library_root()
    rep = outage(service, start, days, graph, raw, lines, root if root and pathlib.Path(root).is_dir() else None, written)
    rep["calendar"] = "not read: " + no_cal if no_cal else "read"
    rep["todo_list"] = "not read: " + no_list if no_list else "read"
    return rep, no_cal


def outage_lines(rep, no_cal="", sources=""):
    """What `kit-recovery outage` says, a line a list entry. SOURCES, when given, is the sentence that says where what-needs-what came from."""
    import kit_daily as kd
    import kit_desk as desk
    service = rep["service"]
    f = lambda iso: kd.fmt(dt.date.fromisoformat(iso))  # noqa: E731
    n = len(rep["events"]) + len(rep["todos"]) + len(rep["lines"])
    out = [f"If {service} were away from {f(rep['from'])} to {f(rep['to'])}: " + (f"{desk.plural(n, 'thing')} in your plans counted on it." if n else "nothing dated in your plans names it, or anything known to need it.")]
    if rep["needs_it"]:
        chains = list(rep["needs_it"].values())
        out.append("  Known to need it: " + "; ".join(c[0] + (f" (through {c[1]})" if len(c) > 2 else "") for c in chains[:14]) + (f"; and {len(chains) - 14} more (--as-json has them all)" if len(chains) > 14 else ""))
    else:
        out.append('  Nothing is known to need it beyond its own name: `--doc RUNBOOK` reads a runbook for that, and memory/context/depends.md takes "- A needs B" lines.')
    if sources:
        out.append("  " + sources)
    for kind, head in (("go-live", "Go-lives"), ("rehearsal", "Rehearsals"), ("demo", "Demos"), ("test", "Tests and drills"), ("training", "Training"), ("meeting", "Other meetings that name it")):
        rows = [e for e in rep["events"] if e["kind"] == kind]
        if rows:
            out.append(f"{head} ({len(rows)}):")
            out += [f"  {f(e['day'])} {e['at']}  {e['title']}{e['why']}" for e in rows]
    if rep["todos"]:
        out.append(f"To-dos due that week ({len(rep['todos'])}):")
        out += [f"  due {f(t['due'])}  {t['title']}{t['why']}" for t in rep["todos"]]
    if rep["lines"]:
        out.append(f"Dated lines in your projects' documents ({len(rep['lines'])}):")
        out += [f"  {f(ln['day'])}  {ln['project']}: {ln['text']}{ln['why']}  [{ln['file']}]" for ln in rep["lines"][:20]]
        if len(rep["lines"]) > 20:
            out.append(f"  and {len(rep['lines']) - 20} more (--as-json has them all)")
    if no_cal:
        out.append(f"The calendar wasn't read ({no_cal}), so meetings aren't in this: the to-dos and the documents are.")
    no_list = str(rep.get("todo_list") or "").startswith("not read")
    if no_list:                                       # it was taken for a list with nothing on it (1.10)
        out.append(f"Your to-do list couldn't be read ({rep['todo_list'][10:]}), so no to-do is in this.")
    out.append("Read from " + " and ".join(([] if no_cal else ["the calendar"]) + ([] if no_list else ["your to-do list"]) + ["the library's project folders"]).replace(" and ", ", ", 0 if no_cal or no_list else 1) + ". Nothing was changed.")
    return out
