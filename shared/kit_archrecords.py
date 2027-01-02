"""kit_archrecords: small records for architecture and project work (1.9.7), each one subcommand of a command that already exists.
Work content: the records are in the library's operations/ folder (the decision journal's stay in its own folder, which only you can
read). Nothing is sent, and no document is changed.

  kit-lifecycle reports ...          does anyone use this report, and retiring one that everybody has answered for
  kit-handoffs ID reopened | missed  what the handoff missed, and a change to the page
  kit-project alias | aliases        one project, many names, and what a search would then join
  kit-project slipped ...            what always slips to the next phase
  kit-quality ask | heard | asks     one question for feedback, by kind of deliverable, and what keeps coming up
  kit-decision-journal closed ...    what a decision closed off, and what going back would cost now
  kit-meetprep unreviewed            a milestone with no review booked (it only reads the saved PPM Express snapshot)

Standard library only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_promises as kp
from kit_archmore import _ad, _day


# ------------------------------------------------------------------ does anyone use this report? and retiring one (o56, o49)
def cmd_reports(argv):
    path, prog = _ad().store("reports"), "kit-lifecycle"
    usage = ('kit-lifecycle reports [add "NAME" [--every weekly] [--since DAY] [--readers "ROLE; ROLE"] | used "NAME" "WHAT WAS DONE BECAUSE OF IT" [--on DAY]\n'
             '    | retire "NAME" --with "WHAT REPLACES IT" | heard "NAME" "READER" ok|"WHAT THEY STILL NEED" | matched "NAME" [--on DAY] | off "NAME" | show "NAME"]')
    sub = argv.pop(0) if argv[:1] and argv[0] in ("add", "used", "retire", "heard", "matched", "off", "show") else "list"
    t = kd.today()
    if sub == "list":
        desk.done(argv, usage)
        rows = desk.load(path, prog, {"rows": []})["rows"] if path.exists() else []
        idle = 0
        for r in sorted((r for r in rows if not r["off"]), key=lambda r: r["name"].lower()):
            age = (t - dt.date.fromisoformat(r["since"])).days
            last = max(r["used"], key=lambda u: u["on"]) if r["used"] else None
            quiet = age >= 90 and (not last or (t - dt.date.fromisoformat(last["on"])).days >= 90)
            idle += quiet
            line = f"{r['id']}. {r['name']} ({r['every'] or 'no rhythm given'}, since {_day(r['since'])}): "
            line += (f"last led to something {_day(last['on'])}: {kd.clip(last['what'], 80)}" if last else "nothing done because of it is on record")
            if quiet:
                line += f". NOTHING TO SHOW in {'its' if not last else 'the last'} {age // 30 if not last else (t - dt.date.fromisoformat(last['on'])).days // 30} months: does anyone use it?"
            if r["retire"]:
                left = [x["who"] for x in r["retire"]["readers"] if x["said"] != "ok"]
                line += f" On its way out, replaced by {r['retire']['with']}: " + (f"waiting on {', '.join(left)}" if left else "every reader has answered") \
                    + ("" if r["retire"]["matched"] else "; the two haven't been matched yet")
            print(line)
        if not rows:
            print(f'No reports on the list yet: {prog} reports add "NAME" --every weekly --readers "ROLE; ROLE"')
        return 1 if idle else 0
    d = desk.load(path, prog, {"rows": []}, True)
    if sub == "add":
        every, since, readers = desk.opt(argv, "--every", ""), desk.opt(argv, "--since"), desk.opt(argv, "--readers", "")
        if len(argv) != 1 or not argv[0].strip():
            raise desk.Fail(usage)
        if any(r["name"].lower() == argv[0].strip().lower() for r in d["rows"]):
            raise desk.Fail(f"{argv[0]} is already on the list")
        r = {"id": desk.new_id(d), "name": " ".join(argv[0].split())[:120], "every": every[:40], "since": (desk.day_of(since, past=True) if since else t).isoformat(),
             "readers": [x.strip()[:60] for x in readers.split(";") if x.strip()], "used": [], "retire": None, "off": ""}
        d["rows"].append(r)
        desk.save(path, d, prog)
        print(f"{r['id']}. {r['name']}: on the list" + (f", read by {', '.join(r['readers'])}" if r["readers"] else "") + ".")
        return 0
    if not argv:
        raise desk.Fail(usage)
    r = desk.find([x for x in d["rows"] if not x["off"]], argv.pop(0), "report")
    if sub == "show":
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0
    if sub == "used":
        on = desk.opt(argv, "--on")
        if len(argv) != 1 or not argv[0].strip():
            raise desk.Fail(usage)
        r["used"].append({"on": (desk.day_of(on, past=True) if on else t).isoformat(), "what": " ".join(argv[0].split())[:200]})
        said = f"{r['name']}: noted. {desk.plural(len(r['used']), 'thing')} done because of it so far."
    elif sub == "retire":
        with_ = desk.opt(argv, "--with")
        if argv or not with_:
            raise desk.Fail(usage)
        if not r["readers"]:
            raise desk.Fail(f"who reads {r['name']}? It can't wait for everyone's answer with no readers on record ({prog} reports add ... --readers, or heard)")
        r["retire"] = {"with": with_[:120], "on": t.isoformat(), "matched": "", "readers": [{"who": w, "said": "", "on": ""} for w in r["readers"]]}
        said = f"{r['name']}: on its way out, replaced by {with_}. It waits for {desk.plural(len(r['readers']), 'reader')}: {', '.join(r['readers'])}."
    elif sub in ("heard", "matched", "off"):
        if not r["retire"]:
            raise desk.Fail(f"{r['name']} isn't being retired ({prog} reports retire \"{r['name']}\" --with \"WHAT REPLACES IT\")")
        rt = r["retire"]
        if sub == "heard":
            if len(argv) != 2:
                raise desk.Fail(usage)
            x = next((x for x in rt["readers"] if x["who"].lower() == argv[0].strip().lower()), None)
            if x is None:
                x = {"who": " ".join(argv[0].split())[:60], "said": "", "on": ""}
                rt["readers"].append(x)
                r["readers"].append(x["who"])
            x["said"], x["on"] = ("ok" if argv[1].strip().lower() in ("ok", "yes", "fine") else " ".join(argv[1].split())[:200]), t.isoformat()
            left = [y["who"] for y in rt["readers"] if y["said"] != "ok"]
            said = f"{r['name']}: {x['who']} " + ("is fine with it going." if x["said"] == "ok" else f"still needs: {x['said']}.") + (f" Still waiting on {', '.join(left)}." if left else " Every reader has answered.")
        elif sub == "matched":
            on = desk.opt(argv, "--on")
            desk.done(argv, usage)
            rt["matched"] = (desk.day_of(on, past=True) if on else t).isoformat()
            said = f"{r['name']}: it and {rt['with']} last matched {_day(rt['matched'])}."
        else:
            desk.done(argv, usage)
            left = [y["who"] + (f" (needs: {y['said']})" if y["said"] else " (no answer)") for y in rt["readers"] if y["said"] != "ok"]
            if left or not rt["matched"]:
                raise desk.Fail(f"{r['name']} can't go yet: " + "; ".join(([f"waiting on {', '.join(left)}"] if left else []) + ([] if rt["matched"] else [f"it has never been matched against {rt['with']}"])))
            r["off"] = t.isoformat()
            said = f"{r['name']}: retired. Every reader answered, and it last matched {rt['with']} on {_day(rt['matched'])}."
    desk.save(path, d, prog)
    print(said)
    return 0


# ------------------------------------------------------------------ what the handoff missed (o50)
MISSING = (("access", r"\b(?:access|login|log-?in|password|credential|permission|account|vpn|licen[cs]e)\w*"), ("who to ask", r"\b(?:who|contact|stakeholder|owner|escalat)\w*"),
           ("what done looks like", r"\b(?:done|finished|definition|accept\w*|criteria|scope|expect\w*)\b"), ("where the files are", r"\b(?:file|folder|link|document|repo|path|location|drive|where)\w*"),
           ("the date", r"\b(?:date|deadline|due|when|by)\b"), ("what they may decide", r"\b(?:decid\w*|authori\w*|approv\w*|sign-?off|budget)\b"), ("background", r"\b(?:context|background|history|why|reason)\w*"))


def handoff_reopened(ho, ident, argv):
    """ho is kit-handoffs itself. A handoff that came back: it's open again, and what was missing is kept."""
    missing = desk.opt(argv, "--missing")
    if argv or not missing:
        raise ho.Stop(f'{ident} reopened --missing "WHAT WAS MISSING FROM THE HANDOFF"')
    t = kd.today()

    def fn(h):
        if h.get("status") != "done":
            raise ho.Stop(f"{h['id']} isn't done, so it can't have come back (kit-handoffs list --all)")
        days = (t - dt.date.fromisoformat(h["closed"])).days if h.get("closed") else None
        h.setdefault("reopened", []).append({"on": t.isoformat(), "missing": " ".join(missing.split())[:200], "days": days})
        h["status"] = "open"
        return f"{h['id']}: open again" + (f", {days} day{'s' if days != 1 else ''} after it was done" if days is not None else "") + f". Missing: {' '.join(missing.split())}"
    print(ho.change(ident, fn))
    return 0


def handoffs_missed(ho, argv):
    sides = [s for s in ho.SIDES if f"--{s}" in argv] or list(ho.SIDES)
    desk.done([a for a in argv if a[2:] not in ho.SIDES], "kit-handoffs missed [--work|--church|--personal]")
    rows = [(h, x) for s in sides for h in ho.load(s)["handoffs"] for x in h.get("reopened", []) if x.get("days") is not None and x["days"] <= 7]
    if not rows:
        print("Nothing came back within a week of being handed over.")
        return 0
    kinds = {}
    for h, x in rows:
        kind = next((k for k, rx in MISSING if re.search("(?i)" + rx, x["missing"])), "something else")
        kinds.setdefault(kind, []).append((h, x))
        print(f"{h['id']} {kd.clip(h['what'], 60)}: back after {x['days']} day{'s' if x['days'] != 1 else ''}; missing: {x['missing']}")
    top = max(kinds, key=lambda k: len(kinds[k]))
    line = {"what done looks like": "fill in --done-when on every handoff page", "what they may decide": "fill in --may on every handoff page", "who to ask": "fill in --ask, and name a role to go to",
            "access": "add a line for access to the note (what they need to get in, and who grants it)", "where the files are": "add a line for where the files are to the note",
            "the date": "say the by-date and the check-in date in the note itself", "background": "add two lines of why to the note"}.get(top, "look at what these have in common")
    print(f"{desk.plural(len(rows), 'handoff')} came back within a week. The most common gap: {top} ({len(kinds[top])} of {len(rows)}). A change to the page: {line}.")
    return 1


# ------------------------------------------------------------------ one project, many names (o51)
def _projects():
    top = _ad().root() / "artifacts"
    return sorted(p.name for p in top.iterdir() if p.is_dir() and not p.name.startswith(".")) if top.is_dir() else []


def cmd_alias(argv):
    ad = _ad()
    path, prog = ad.store("project-aliases"), "kit-project"
    remove = desk.flag(argv, "--remove")
    if len(argv) != 2 or not argv[1].strip():
        raise desk.Fail('kit-project alias PROJECT "ANOTHER NAME FOR IT" [--remove]')
    names = _projects()
    project = next((n for n in names if n.lower() == argv[0].strip().lower()), None)
    if not project:
        raise desk.Fail(f"no project {argv[0]!r} in the library" + (f" (there are: {', '.join(names[:12])})" if names else ""))
    alias = " ".join(argv[1].split())[:80]
    d = desk.load(path, prog, {"rows": []}, True)
    mine = next((r for r in d["rows"] if r["alias"].lower() == alias.lower()), None)
    if remove:
        if not mine or mine["project"] != project:
            raise desk.Fail(f"{alias!r} isn't a name for {project}")
        desk.drop(d, mine)
        desk.save(path, d, prog)
        print(f"{alias}: no longer a name for {project}.")
        return 0
    if mine and mine["project"] != project:
        raise desk.Fail(f"{alias!r} is already a name for {mine['project']}: one name, one project")
    if alias.lower() in (n.lower() for n in names if n != project):
        raise desk.Fail(f"{alias!r} is another project's own name")
    if not mine:
        d["rows"].append({"id": desk.new_id(d), "project": project, "alias": alias, "on": kd.today().isoformat()})
        desk.save(path, d, prog)
    print(f"{alias}: another name for {project}.")
    rx = re.compile(r"(?i)(?<![a-z0-9])" + r"[\s_-]+".join(re.escape(w) for w in alias.split()) + r"(?![a-z0-9])")
    joined = {}
    for pr, f, blocks in ad.each(quiet=True):
        if pr != project and (rx.search(f.stem) or any(rx.search(b.text) for b in blocks)):
            joined.setdefault(pr, []).append(f.name)
    if joined:
        n = sum(len(v) for v in joined.values())
        print(f"A search for it would also join {desk.plural(n, 'document')} from {desk.plural(len(joined), 'other project')}: "
              + "; ".join(f"{p} ({', '.join(v[:3])}{' and more' if len(v) > 3 else ''})" for p, v in sorted(joined.items())) + ". If those aren't this project, pick a name that's only its own.")
        return 1
    print("No other project's documents use that name: a search for it joins only this one.")
    return 0


def cmd_aliases(argv):
    path = _ad().store("project-aliases")
    want = " ".join(argv).strip().lower()
    rows = [r for r in (desk.load(path, "kit-project", {"rows": []})["rows"] if path.exists() else []) if not want or r["project"].lower() == want]
    for pr in sorted({r["project"] for r in rows}):
        print(f"{pr}: " + ", ".join(sorted(r["alias"] for r in rows if r["project"] == pr)))
    if not rows:
        print("No other names kept" + (f" for {want}" if want else "") + ': kit-project alias PROJECT "ANOTHER NAME"')
    return 0


def aliases_of(project):
    """Other names a project goes by, for a command that searches by project. [] when none are kept, or there's no library."""
    try:
        path = _ad().store("project-aliases")
        return [r["alias"] for r in desk.load(path, "kit-project", {"rows": []})["rows"] if r["project"].lower() == str(project).lower()] if path.exists() else []
    except Exception:  # noqa: BLE001 - quiet: a search goes on by the project's own name when the list can't be had
        return []


# ------------------------------------------------------------------ what always slips to the next phase (o54)
SLIPS = (("security", r"\b(?:security|pen ?test|vulnerab|hardening|scan)\w*"), ("tests", r"\b(?:test|uat|regression|performance test)\w*"), ("documentation", r"\b(?:document|runbook|manual|guide|diagram|wiki)\w*"),
         ("training", r"\b(?:train|onboard|handover to support)\w*"), ("monitoring", r"\b(?:monitor|alert|dashboard|logging)\w*"), ("data migration", r"\b(?:migrat|data load|cut-?over data|reconcil)\w*"),
         ("decommissioning", r"\b(?:decommission|retire|switch off|turn off|clean-?up)\w*"), ("access", r"\b(?:access|permission|role|account)\w*"), ("recovery", r"\b(?:backup|restore|dr test|failover|recovery)\w*"))


def cmd_slipped(argv):
    path, prog = _ad().store("slipped"), "kit-project"
    kind = desk.opt(argv, "--kind", "")
    if len(argv) == 3:
        names = _projects()
        project = next((n for n in names if n.lower() == argv[0].strip().lower()), None)
        if not project:
            raise desk.Fail(f"no project {argv[0]!r} in the library")
        what = " ".join(argv[2].split())[:200]
        kind = kind.strip().lower()[:40] or next((k for k, rx in SLIPS if re.search("(?i)" + rx, what)), "other")
        d = desk.load(path, prog, {"rows": []}, True)
        d["rows"].append({"id": desk.new_id(d), "project": project, "milestone": " ".join(argv[1].split())[:80], "what": what, "kind": kind, "on": kd.today().isoformat()})
        desk.save(path, d, prog)
        print(f"{project}, {d['rows'][-1]['milestone']}: crossed unfinished: {what} ({kind}).")
        return 0
    if len(argv) > 1 or kind:
        raise desk.Fail('kit-project slipped PROJECT "MILESTONE" "WHAT CROSSED IT UNFINISHED" [--kind KIND] | slipped [PROJECT]')
    rows = desk.load(path, prog, {"rows": []})["rows"] if path.exists() else []
    rows = [r for r in rows if not argv or r["project"].lower() == argv[0].lower()]
    if not rows:
        print('Nothing recorded yet: kit-project slipped PROJECT "MILESTONE" "WHAT CROSSED IT UNFINISHED"')
        return 0
    every = []
    for pr in sorted({r["project"] for r in rows}):
        mine = [r for r in rows if r["project"] == pr]
        stones = list(dict.fromkeys(r["milestone"] for r in mine))
        print(pr)
        for m in stones:
            print(f"  {m}: " + "; ".join(f"{r['what']} ({r['kind']})" for r in mine if r["milestone"] == m))
        for k in sorted({r["kind"] for r in mine}):
            at = [m for m in stones if any(r["kind"] == k for r in mine if r["milestone"] == m)]
            if len(stones) >= 2 and len(at) == len(stones) and k != "other":
                every.append((pr, k, len(stones)))
                print(f"  Every time: {k} crossed all {len(stones)} milestones unfinished.")
    kinds = {}
    for r in rows:
        kinds.setdefault(r["kind"], set()).add((r["project"], r["milestone"]))
    total = len({(r["project"], r["milestone"]) for r in rows})
    worst = sorted(((len(v), k) for k, v in kinds.items() if k != "other"), reverse=True)[:3]
    if worst and total >= 2:
        print("Across what's recorded: " + "; ".join(f"{k} at {n} of {total} milestones" for n, k in worst) + ". Plan for the first of these before the next phase starts, or say now that it won't be in it.")
    return 1 if every else 0


# ------------------------------------------------------------------ one question for feedback (o53)
QUESTIONS = {"ia": "What's the one impact here you think we've understated?", "gds": "Which part of this design would you least like to be woken up for?",
             "deck": "Which slide would you cut?", "memo": "What did you have to read twice?", "diagram": "What did you look for on this drawing and not find?",
             "roadmap": "Which date here don't you believe?", "status": "What did this report not tell you that you needed?", "estimate": "Which number here would you bet against?",
             "minutes": "What was decided that these don't say?", "review": "What should this review have caught that it didn't?"}


def cmd_ask(argv):
    path, prog = _ad().store("feedback-asks"), "kit-quality"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("ask", "heard", "asks") else ""
    d = desk.load(path, prog, {"rows": [], "questions": {}}, sub != "asks") if (sub != "asks" or path.exists()) else {"rows": [], "questions": {}}
    qs = dict(QUESTIONS, **d["questions"])
    usage = 'kit-quality ask KIND [--set "YOUR OWN QUESTION"] | heard KIND "WHAT THEY SAID" [--about DOCUMENT] | asks'
    if sub == "ask":
        own = desk.opt(argv, "--set")
        if len(argv) != 1:
            raise desk.Fail(usage + ". Kinds: " + ", ".join(sorted(qs)))
        kind = argv[0].strip().lower()
        if own:
            d["questions"][kind] = " ".join(own.split())[:200]
            desk.save(path, d, prog)
            qs[kind] = d["questions"][kind]
        if kind not in qs:
            raise desk.Fail(f"no question for a {kind} yet (kinds: {', '.join(sorted(qs))}); give it one: kit-quality ask {kind} --set \"...\"")
        print(qs[kind])
        return 0
    if sub == "heard":
        about = desk.opt(argv, "--about", "")
        if len(argv) != 2 or not argv[1].strip():
            raise desk.Fail(usage)
        desk.no_secret(argv[1])
        d["rows"].append({"id": desk.new_id(d), "kind": argv[0].strip().lower()[:30], "said": " ".join(argv[1].split())[:300], "about": pathlib.Path(about).name[:120], "on": kd.today().isoformat()})
        desk.save(path, d, prog)
        print(f"Kept ({desk.plural(sum(1 for r in d['rows'] if r['kind'] == d['rows'][-1]['kind']), 'answer')} for a {d['rows'][-1]['kind']} now).")
        return 0
    desk.done(argv, usage)
    if not d["rows"]:
        print("No answers kept yet. Ask one question when you hand something over: kit-quality ask gds")
        return 0
    back = 0
    for kind in sorted({r["kind"] for r in d["rows"]}):
        mine = [r for r in d["rows"] if r["kind"] == kind]
        count = {}
        for r in mine:
            for w in kp.words(r["said"]):
                count[w] = count.get(w, 0) + 1
        again = sorted(((n, w) for w, n in count.items() if n >= 2), reverse=True)[:5]
        back += bool(again)
        print(f"{kind} ({desk.plural(len(mine), 'answer')}): \"{qs.get(kind, '(your own question)')}\"")
        print("  Keeps coming up: " + (", ".join(f"{w} ({n})" for n, w in again) if again else "nothing twice yet"))
        for r in mine[-3:]:
            print(f"  {_day(r['on'])}: {kd.clip(r['said'], 110)}" + (f" ({r['about']})" if r["about"] else ""))
    return 1 if back else 0


# ------------------------------------------------------------------ what this decision closed off (n12)
def cmd_closed_off(dj, argv):
    """dj is kit-decision-journal itself: the journal and its own folder, which only you can read."""
    path, prog = dj.FOLDER / "closed-off.json", "kit-decision-journal"
    back, renews, due, brief = desk.opt(argv, "--back"), desk.opt(argv, "--renews"), desk.flag(argv, "--due"), desk.flag(argv, "--brief")
    usage = 'kit-decision-journal closed D-003 "THE OPTION YOU DIDN\'T CHOOSE" --back "WHAT IT WOULD COST NOW TO GO BACK TO IT" [--renews DAY] | closed [D-003] [--due] [--brief]'
    entries, t = dj.read(), kd.today()
    if len(argv) == 2:
        if not back:
            raise desk.Fail(usage)
        e = dj.find(entries, argv[0])
        desk.no_secret(argv[1], back)
        dj.FOLDER.mkdir(parents=True, exist_ok=True)
        d = desk.load(path, prog, {"rows": []}, True)
        r = next((x for x in d["rows"] if x["decision"] == e["id"] and x["option"].lower() == argv[1].strip().lower()), None)
        if r is None:
            r = {"id": desk.new_id(d), "decision": e["id"], "option": " ".join(argv[1].split())[:120], "log": [], "renews": ""}
            d["rows"].append(r)
        r["log"].append({"on": t.isoformat(), "back": " ".join(back.split())[:300]})
        if renews:
            r["renews"] = desk.day_of(renews).isoformat()
        desk.save(path, d, prog)
        print(f"{e['id']} {e['title']}: going back to {r['option']} would now cost: {r['log'][-1]['back']}" + (f" Look again before {_day(r['renews'])}." if r["renews"] else ""))
        if len(r["log"]) > 1:
            print(f"  On {_day(r['log'][-2]['on'])} you said it would cost: {r['log'][-2]['back']}")
        return 0
    if len(argv) > 1 or back or renews:
        raise desk.Fail(usage)
    rows = desk.load(path, prog, {"rows": []})["rows"] if path.exists() else []
    if argv:
        e = dj.find(entries, argv[0])
        rows = [r for r in rows if r["decision"] == e["id"]]
    soon = [r for r in rows if r["renews"] and 0 <= (dt.date.fromisoformat(r["renews"]) - t).days <= 90]
    if brief:
        if soon:
            print("A decision to look at again before a contract renews")
            for r in sorted(soon, key=lambda r: r["renews"]):
                print(f"- {r['decision']}: renews {_day(r['renews'])}; what going back would cost was last looked at {_day(r['log'][-1]['on'])} (kit-decision-journal closed {r['decision']})")
        return 0
    title = {e["id"]: e["title"] for e in entries}
    for r in sorted(soon if due else rows, key=lambda r: (r["decision"], r["id"])):
        print(f"{r['decision']} {title.get(r['decision'], '')}: not chosen: {r['option']}")
        print(f"  To go back now: {r['log'][-1]['back']} (as of {_day(r['log'][-1]['on'])})" + (f"; renews {_day(r['renews'])}" + (" - LOOK AGAIN" if r in soon else "") if r["renews"] else ""))
    if not (soon if due else rows):
        print("Nothing due a second look." if due else 'Nothing kept yet: kit-decision-journal closed D-001 "THE OTHER OPTION" --back "WHAT GOING BACK WOULD COST"')
    return 1 if soon else 0


# ------------------------------------------------------------------ a milestone with no review booked (n13)
NEEDS_REVIEW = re.compile(r"(?i)\b(?:go[- ]?live|cut-?over|launch|deploy\w*|implementation|build (?:start|begins?)|migration|release|production|roll-?out|procure\w*|contract sign\w*)\b")
REVIEW = re.compile(r"(?i)\b(?:review|ARB|design authority|architecture board|TDA|walk-?through)\b")


def cmd_unreviewed(argv):
    import kit_calread
    js, ics, snap, brief = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.opt(argv, "--snapshot"), desk.flag(argv, "--brief")
    days = int(desk.number(desk.opt(argv, "--days", "60"), "--days", 1, 365, True))
    desk.done(argv, "kit-meetprep unreviewed [--days 60] [--brief] [--snapshot FILE] [--json FILE | --ics FILE]")
    if snap:
        f = pathlib.Path(snap).expanduser()
    else:
        snaps = sorted((kd.BRIEFS / "ppmx").glob("pulse-*.json")) if (kd.BRIEFS / "ppmx").is_dir() else []
        f = snaps[-1] if snaps else None
    if not f or not f.is_file():
        if brief:
            return 0
        raise desk.Fail("no PPM Express snapshot saved (kit-ppmx pulse --save keeps one). This only reads the saved one: it never calls PPM Express")
    try:
        data = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise desk.Fail(f"couldn't read {f.name} ({type(e).__name__})")
    t = kd.today()
    events = kit_calread.read(t, t + dt.timedelta(days=days + 1), js, ics)
    booked = []
    for ev in events if isinstance(events, list) else []:
        title = (ev.get("title") or ev.get("subject") or "")
        if REVIEW.search(title) and not str(ev.get("my_response") or "").lower().startswith("declin"):
            booked.append((str(ev.get("start") or "")[:10], title.lower()))
    out, projects = [], data.get("projects") or {}
    in_names = lambda w: sum(1 for p in projects.values() if w in re.findall(r"[a-z0-9]{4,}", ((p or {}).get("name") or "").lower()))  # noqa: E731
    for k, kdate in (data.get("key_dates") or {}).items():
        d = kd.parse_date(kdate.get("date") or "")
        if kdate.get("done") or not d or not t <= d <= t + dt.timedelta(days=days) or not NEEDS_REVIEW.search(kdate.get("name") or ""):
            continue
        pid = kdate.get("project") or k.split("/")[0]
        name = (projects.get(pid) or {}).get("name") or pid
        words = [w for w in re.findall(r"[a-z0-9]{4,}", name.lower()) if w not in ("project", "program", "programme", "phase", "release")]
        words = [w for w in words if in_names(w) < 2] or words                  # "Data Migration design review" isn't Data Platform's (1.10.2)
        short = [] if words else re.findall(r"[a-z0-9]+", name.lower())          # "HR" or "CRM 2" has no longer word to look for (1.10)
        if not any(day <= d.isoformat() and (any(w in title for w in words) or short and set(short) <= set(re.findall(r"[a-z0-9]+", title))) for day, title in booked):
            out.append((d, name, kdate.get("name") or ""))
    out.sort()
    if brief:
        if out:
            print("A milestone with no review booked [work]")
            for d, name, what in out[:5]:
                print(f"- [work] {kd.fmt(d)} {name}: {what} (in {(d - t).days} days)")
        return 0
    for d, name, what in out:
        print(f"{kd.fmt(d)} {name}: {what} (in {(d - t).days} days): no design review on the calendar before it")
    print(f"{f.name}: " + (f"{desk.plural(len(out), 'key date')} in the next {days} days with no review booked first." if out else f"every go-live, cutover, or release in the next {days} days has a review on the calendar before it.")
          + " Read from the saved snapshot and your calendar; nothing was asked of PPM Express.")
    return 1 if out else 0
