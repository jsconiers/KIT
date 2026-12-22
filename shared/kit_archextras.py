"""kit_archextras: small architecture tools (1.9.1). Work content.

  cmd_waiting(argv)        kit-wsjf waiting: what each blocked decision costs a week, how sure you are, the effort to settle it
  cmd_same(pbc, a, argv)   kit-pbc same: requests that ask for the same document, and whether one copy would do for them
  cmd_agenda(rt, argv)     kit-readtime agenda: a whole board pack's reading time, shared pages counted once
  cmd_dissent(rv, argv)    kit-revisit dissent: the minority opinion kept with a decision, back if what it predicted comes true
  cmd_reuse(argv)          kit-wins reuse: the hours and cost each reuse of a pattern or a past document saved
  cmd_retired(argv)        kit-glossary retired: old system, team, and product names in a document, with the current ones
"""
import datetime as dt
import hashlib
import pathlib
import re

import kit_daily as kd
import kit_desk as desk

SURE = {"high": 1.0, "medium": .6, "low": .3}


def usd(n):
    return f"${n:,.0f}"


# ------------------------------------------------------------------ the cost of waiting
def effort_days(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(h|hours?|d|days?|w|weeks?)", (text or "").strip().lower())
    if not m or not float(m.group(1)):
        raise desk.Fail("--effort is like 4h, 3d, or 2w")
    return float(m.group(1)) * {"h": 1 / 8, "d": 1, "w": 5}[m.group(2)[0]]


def cmd_waiting(argv):
    path, prog = desk.kit() / "decisions" / "waiting.json", "kit-wsjf"
    if argv[:1] == ["add"]:
        argv = argv[1:]
        low, high, sure, eff = desk.opt(argv, "--low"), desk.opt(argv, "--high"), desk.opt(argv, "--sure", "medium").lower(), desk.opt(argv, "--effort")
        since, blocks, basis = desk.opt(argv, "--since"), desk.opt(argv, "--blocks", ""), desk.opt(argv, "--because", "")
        what = " ".join(argv).strip()
        if not what or low is None or high is None or not eff:
            raise desk.Fail('kit-wsjf waiting add "DECISION" --low 2000 --high 8000 --effort 3d [--sure low|medium|high] [--since DATE] [--blocks TEXT] [--because "WHERE THE FIGURES COME FROM"]')
        a, b = desk.number(low, "--low"), desk.number(high, "--high")
        if b < a:
            raise desk.Fail("--high is below --low")
        if sure not in SURE:
            raise desk.Fail("--sure is low, medium, or high")
        days = effort_days(eff)
        d = desk.load(path, prog, {"rows": []}, write=True)
        x = next((r for r in d["rows"] if not r["done"] and r["what"].lower() == what.lower()), None)
        if not x:
            x = {"id": max([r["id"] for r in d["rows"]] or [0]) + 1, "what": what[:200], "since": kd.today().isoformat(), "done": ""}
            d["rows"].append(x)
        if since:
            x["since"] = desk.day_of(since, past=True).isoformat()
        x.update(low=a, high=b, sure=sure, effort=eff, days=days, blocks=blocks[:200] or x.get("blocks", ""), basis=basis[:200] or x.get("basis", ""))
        desk.save(path, d, prog)
        print(f"{x['id']}. {x['what']}: {usd(a)} to {usd(b)} a week while it waits ({sure} confidence), {eff} to settle.")
        return 0
    if argv[:1] == ["settled"]:
        d = desk.load(path, prog, {"rows": []}, write=True)
        x = desk.find([r for r in d["rows"] if not r["done"]], " ".join(argv[1:]), "waiting decision", "what")
        x["done"] = kd.today().isoformat()
        desk.save(path, d, prog)
        w = (kd.today() - dt.date.fromisoformat(x["since"])).days / 7
        print(f"{x['what']}: settled after {w:.1f} weeks, an estimated {usd(x['low'] * w)} to {usd(x['high'] * w)}.")
        return 0
    desk.done(argv, "kit-wsjf waiting [add | settled]")
    rows = [r for r in desk.load(path, prog, {"rows": []})["rows"] if not r["done"]]
    if not rows:
        print('No blocked decision written down: kit-wsjf waiting add "DECISION" --low N --high N --effort 3d')
        return 0
    rank = lambda r: -((r["low"] + r["high"]) / 2 * SURE[r["sure"]] / r["days"])  # noqa: E731
    print("Decisions waiting, the most worth settling first (weekly cost, less the doubt in it, for each day of effort):")
    for r in sorted(rows, key=rank):
        w = max(0, (kd.today() - dt.date.fromisoformat(r["since"])).days / 7)
        print(f"  {r['id']}. {r['what']}\n     {usd(r['low'])} to {usd(r['high'])} a week, {r['sure']} confidence" + (f" ({r['basis']})" if r["basis"] else ", no basis given")
              + f"; {r['effort']} to settle; waiting {w:.1f} weeks, so {usd(r['low'] * w)} to {usd(r['high'] * w)} so far" + (f"\n     holds up: {r['blocks']}" if r["blocks"] else ""))
    print("Estimates, yours: say so when you quote them.")
    return 0


# ------------------------------------------------------------------ one document, several requests
FILL = set("the a an of for and to in on with your our please provide current latest copy evidence document documentation showing show most recent all any signed approved".split())


def key_words(text):
    t = re.sub(r"(?i)\bv(?:ersion)?\.?\s*\d+(?:\.\d+)*\b", " ", text or "")
    return {re.sub(r"(?<=[a-z]{3})s$", "", w) for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in FILL and len(w) > 1}


def version_in(text):
    m = re.search(r"(?i)\bv(?:ersion)?\.?\s*(\d+(?:\.\d+)*)\b", text or "")
    return m.group(1) if m else ""


def table_rows(path):
    """Rows of the Markdown tables in PATH, as {column in lower case: cell}."""
    rows, head = [], None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.lstrip().startswith("|"):
            head = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", c or "-") for c in cells):
            continue
        if head is None:
            head = [c.lower() for c in cells]
            continue
        rows.append(dict(zip(head, cells)))
    return rows


def cmd_same(rows, argv):
    """ROWS: the open PBC requests, [{"id", "audit", "item", "requester", "due_d", "notes"}]."""
    more, near = desk.many(argv, "--also"), desk.number(desk.opt(argv, "--days", "30"), "--days", 0, 365, True)
    desk.done(argv, "kit-pbc same [--also REVIEWS.md] [--days 30]")
    asks = [{"id": r["id"], "from": r["audit"], "item": r["item"], "who": r.get("requester") or "", "due": r.get("due_d"), "notes": r.get("notes") or ""} for r in rows]
    for f in more:
        p = pathlib.Path(f).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {f}")
        got = 0
        for r in table_rows(p):
            item = next((r[k] for k in r if re.match(r"(?:document|item|needs?|request|artifact)", k)), "")
            src = next((r[k] for k in r if re.match(r"(?:review|audit|board|for)", k)), p.stem)
            if item:
                got += 1
                asks.append({"id": next((r[k] for k in r if re.match(r"(?:request )?id$", k)), "") or f"{p.stem} {got}", "from": src, "item": item,
                             "who": next((r[k] for k in r if re.match(r"(?:audience|requester|who)", k)), ""), "due": kd.parse_date(next((r[k] for k in r if "due" in k or "date" in k), "") or ""),
                             "notes": next((r[k] for k in r if "note" in k or "version" in k), "")})
        if not got:
            raise desk.Fail(f"{p.name}: no table with a Document (or Item) column")
    groups = []
    for a in asks:
        a["k"] = key_words(a["item"])
        g = next((g for g in groups if a["k"] and all(len(a["k"] & b["k"]) / max(1, len(a["k"] | b["k"])) >= .6 or min(len(a["k"]), len(b["k"])) >= 2
                                                      and (a["k"] <= b["k"] or b["k"] <= a["k"]) for b in g)), None)
        if g is not None:
            g.append(a)
        else:
            groups.append([a])
    many = [g for g in groups if len(g) > 1]
    if not many:
        print(f"{desk.plural(len(asks), 'open request')}: none ask for the same document.")
        return 0
    one = 0
    for g in many:
        dates = sorted(a["due"] for a in g if a["due"])
        vers = {version_in(f"{a['item']} {a['notes']}") for a in g} - {""}
        who = {a["who"].strip().lower() for a in g if a["who"].strip()}
        no = []
        if len(vers) > 1:
            no.append(f"they ask for different versions ({', '.join(sorted(vers))})")
        if len(who) > 1:
            no.append(f"they're for different readers ({', '.join(sorted(a['who'] for a in {x['who'].lower(): x for x in g if x['who']}.values()))}): check each may see the same copy")
        if len(dates) > 1 and (dates[-1] - dates[0]).days > near:
            no.append(f"their dates are {(dates[-1] - dates[0]).days} days apart, so the first copy may be out of date by the last")
        if len(dates) < len(g):
            no.append("one has no date")
        one += not no
        print(f"- {min((a['item'] for a in g), key=len)}: {len(g)} requests")
        for a in sorted(g, key=lambda a: a["due"] or dt.date.max):
            print(f"    {a['id']}, {a['from']}" + (f", for {a['who']}" if a["who"] else "") + (f", due {kd.fmt(a['due'])}" if a["due"] else ", no date"))
        print("    " + (f"One copy will do for all of them, ready by {kd.fmt(dates[0])}." if not no else "Not one copy yet: " + "; ".join(no) + "."))
    print(f"{desk.plural(len(many), 'document')} asked for more than once; one copy will do for {one}. Matched by the words of each request: look before you merge.")
    return 0


# ------------------------------------------------------------------ a board pack's reading load
def cmd_agenda(rt, argv):
    import kit_doctext
    wpm = desk.number(desk.opt(argv, "--wpm") or rt.setting("READTIME_WPM", "230"), "--wpm", 50, 1000, True)
    early, by = desk.number(desk.opt(argv, "--early", "20"), "--early", 1, 600), desk.opt(argv, "--meeting")
    if not argv or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-readtime agenda FILE|FOLDER... [--early 20] [--meeting DATE]")
    files = []
    for a in argv:
        p = pathlib.Path(a).expanduser()
        if p.is_dir():
            files += sorted(x for x in p.iterdir() if x.suffix.lower() in (".docx", ".pptx", ".pdf", ".md", ".txt") and not x.name.startswith(("~$", ".")))
        elif p.is_file():
            files.append(p)
        else:
            raise desk.Fail(f"no file {a}")
    if not files:
        raise desk.Fail("nothing to read there")
    seen, rows, shared, bad = {}, [], {}, []
    for p in files:
        try:
            blocks = [b for b in kit_doctext.blocks(p) if b.kind != "heading"]
        except Exception as e:  # noqa: BLE001 - one file that can't be read is named, never a crash
            bad.append(f"{p.name} ({type(e).__name__})")
            continue
        secs = {}
        for b in blocks:
            secs.setdefault(b.section or "", []).append(b)
        own = again = 0
        for name, bs in secs.items():
            n = rt.measure(bs)["time_words"]
            h = hashlib.sha256(" ".join(re.findall(r"[a-z0-9]+", " ".join(b.text for b in bs).lower())).encode()).hexdigest()
            if n >= 40 and h in seen and seen[h] != p.name:
                again += n
                shared.setdefault((name or "the opening", seen[h]), [n, []])[1].append(p.name)
            else:
                seen.setdefault(h, p.name)
                own += n
        rows.append((p.name, own, again))
    if not rows:
        raise desk.Fail("none could be read: " + ", ".join(bad))
    total, dup = sum(r[1] for r in rows), sum(r[2] for r in rows)
    mins = lambda n: rt.duration(n, wpm)  # noqa: E731
    print(f"The pack: {desk.plural(len(rows), 'document')}, about {mins(total)} to read at {wpm} words a minute" + (f" (pages in more than one counted once; {mins(total + dup)} if they weren't)" if dup else "") + ".")
    for name, own, again in sorted(rows, key=lambda r: -r[1]):
        print(f"  {name}: {mins(own)}" + (f", and {mins(again)} you'll have read already" if again else ""))
    for (sec, first), (n, others) in shared.items():
        print(f"  Shared: \"{sec}\" is in {first} and {', '.join(others)}: send it once, on its own")
    send = [r[0] for r in sorted(rows, key=lambda r: -r[1]) if r[1] / wpm >= early]
    if send:
        when = ""
        if by:
            d = desk.day_of(by)
            back, left = d, max(1, -(-int(total / wpm) // 45))      # about 45 minutes of reading in a working day
            while left:
                back -= dt.timedelta(days=1)
                left -= back.weekday() < 5
            when = f" by {back:%a} {kd.fmt(back)}, so 45 minutes a day gets through it" if back >= kd.today() else ": there isn't time left for 45 minutes a day, so cut the pack or the agenda"
        print(f"Send early{when}: {', '.join(send)}")
    if bad:
        print(f"Couldn't be read: {', '.join(bad)}")
    return 1 if bad else 0


# ------------------------------------------------------------------ dissent kept with the decision
def cmd_dissent(rv, argv):
    pred, role = desk.opt(argv, "--predicts"), desk.opt(argv, "--from", "")
    if argv and argv[0] == "brief":
        argv = []
    elif argv:
        aid = rv.adr_id(argv.pop(0))
        text = " ".join(argv).strip()
        if not text or not pred:
            raise desk.Fail('kit-revisit dissent ADR-0012 "THE MINORITY VIEW, IN A SENTENCE OR TWO" --predicts "orders per day > 50000" [--from "the DBA team"]')
        c = rv.parse(pred)
        if not c:
            raise desk.Fail("--predicts: what they said would happen")
        with rv.edit_ledger() as d:
            d.setdefault("dissents", {}).setdefault(aid, []).append({"text": text[:600], "predicts": c["text"], "from": role[:80], "on": kd.today().isoformat()})
            have = d.setdefault("conditions", {}).setdefault(aid, [])
            if c["text"] not in have:
                have.append(c["text"])
        print(f"{aid}: the dissent is kept. " + ("Kit can't check that prediction by itself, so it's listed for you to look at." if c["kind"] == "watch"
                                                 else f"If it comes true ({c['text']}), the weekly review brings it back."))
        return 0
    kept = rv.load().get("dissents") or {}
    if not kept:
        print('No dissents kept: kit-revisit dissent ADR-0012 "THE VIEW" --predicts "CONDITION"')
        return 0
    state = {(r["adr"], rv.norm(r["text"])): r for r in rv.evaluate()}
    for aid, rows in sorted(kept.items()):
        for x in rows:
            r = state.get((aid, rv.norm(x["predicts"])), {})
            mark = {"fired": "IT CAME TRUE", "acknowledged": "it came true, and you've looked again", "waiting": "not so far", "check": "yours to check"}.get(r.get("state"), "not tracked")
            print(f"{aid}: \"{x['text']}\"" + (f" ({x['from']})" if x["from"] else "") + f"\n  predicted: {x['predicts']} [{mark}" + (f": {r['why']}" if r.get("why") else "") + "]")
    return 0


# ------------------------------------------------------------------ savings from reuse
def cmd_reuse(argv):
    path, prog = desk.kit() / "memory" / "reuse.json", "kit-wins"
    if argv[:1] == ["add"]:
        argv = argv[1:]
        where, hours, cost, src, on, why = (desk.opt(argv, k) for k in ("--in", "--hours", "--cost", "--kind", "--on", "--basis"))
        what = " ".join(argv).strip()
        if not what or not where or hours is None:
            raise desk.Fail('kit-wins reuse add "WHAT WAS REUSED" --in "THE DESIGN" --hours 12 [--cost 4000] [--basis "WHAT IT TOOK LAST TIME"] [--on DATE]')
        d = desk.load(path, prog, {"rows": []}, write=True)
        x = {"id": max([r["id"] for r in d["rows"]] or [0]) + 1, "what": what[:160], "in": where[:160], "hours": desk.number(hours, "--hours", 0, 10000),
             "cost": desk.number(cost, "--cost") if cost else 0, "kind": (src or "")[:40], "basis": (why or "")[:200],
             "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat()}
        if any((r["what"].lower(), r["in"].lower()) == (x["what"].lower(), x["in"].lower()) for r in d["rows"]):
            raise desk.Fail("that reuse is already counted (kit-wins reuse)")
        d["rows"].append(x)
        desk.save(path, d, prog)
        print(f"{x['id']}. {x['what']}, reused in {x['in']}: {x['hours']:g} hours" + (f" and {usd(x['cost'])}" if x["cost"] else "") + " saved.")
        return 0
    if argv[:1] == ["remove"]:
        d = desk.load(path, prog, {"rows": []}, write=True)
        n = len(d["rows"])
        d["rows"] = [r for r in d["rows"] if [str(r["id"])] != argv[1:]]
        if len(d["rows"]) == n:
            raise desk.Fail("kit-wins reuse remove N")
        desk.save(path, d, prog)
        print("Removed.")
        return 0
    year = desk.opt(argv, "--year") or str(kd.today().year)
    desk.done(argv, "kit-wins reuse [--year YYYY] | reuse add ... | reuse remove N")
    rows = [r for r in desk.load(path, prog, {"rows": []})["rows"] if r["on"].startswith(year)]
    if not rows:
        print(f"No reuse written down for {year}: kit-wins reuse add \"WHAT\" --in \"THE DESIGN\" --hours N")
        return 0
    by = {}
    for r in rows:
        by.setdefault(r["what"].lower(), []).append(r)
    print(f"Reuse in {year}: {desk.plural(len(rows), 'time')}, {sum(r['hours'] for r in rows):,.0f} hours" + (f" and {usd(sum(r['cost'] for r in rows))}" if any(r["cost"] for r in rows) else "") + " saved (estimates).")
    for rs in sorted(by.values(), key=lambda rs: -sum(r["hours"] for r in rs)):
        print(f"- {rs[0]['what']}: {sum(r['hours'] for r in rs):g} hours, in " + "; ".join(f"{r['in']} ({r['id']}{', ' + r['basis'] if r['basis'] else ''})" for r in rs))
    none = sum(1 for r in rows if not r["basis"])
    if none:
        print(f"{none} of them don't say what the hours rest on: a figure in a review needs that (--basis).")
    return 0


# ------------------------------------------------------------------ retired names
def cmd_retired(argv):
    import kit_doctext as dtx
    path, prog = desk.kit() / "memory" / "context" / "retired-names.json", "kit-glossary"
    if argv[:1] == ["add"]:
        argv = argv[1:]
        kind, since, note = desk.opt(argv, "--kind", ""), desk.opt(argv, "--since"), desk.opt(argv, "--note", "")
        if len(argv) != 2 or argv[0].strip().lower() == argv[1].strip().lower():
            raise desk.Fail('kit-glossary retired add "OLD NAME" "CURRENT NAME" [--kind system|team|product] [--since DATE]')
        d = desk.load(path, prog, {"names": []}, write=True)
        d["names"] = [n for n in d["names"] if n["old"].lower() != argv[0].strip().lower()] + [{"old": argv[0].strip()[:80], "new": argv[1].strip()[:120], "kind": kind[:20],
                      "since": desk.day_of(since, past=True).isoformat() if since else "", "note": note[:160]}]
        desk.save(path, d, prog)
        print(f"{argv[0]} is now {argv[1]}.")
        return 0
    if argv[:1] == ["remove"]:
        d = desk.load(path, prog, {"names": []}, write=True)
        d["names"].remove(desk.find(d["names"], " ".join(argv[1:]), "retired name", "old"))
        desk.save(path, d, prog)
        print("Removed.")
        return 0
    names = desk.load(path, prog, {"names": []})["names"]
    if not argv:
        for n in sorted(names, key=lambda n: n["old"].lower()):
            print(f"  {n['old']} is now {n['new']}" + (f" ({n['kind']})" if n["kind"] else "") + (f", since {kd.fmt(dt.date.fromisoformat(n['since']))}" if n["since"] else ""))
        print(end="" if names else 'No retired names yet: kit-glossary retired add "OLD" "CURRENT"\n')
        return 0
    if not names:
        raise desk.Fail('no retired names yet: kit-glossary retired add "OLD" "CURRENT"')
    hits = 0
    now = {n["old"].lower(): n for n in names}

    def current(n):                       # an old name whose new name was itself retired: follow it to today's
        seen, x = {n["old"].lower()}, n["new"]
        while x.lower() in now and x.lower() not in seen:
            seen.add(x.lower())
            x = now[x.lower()]["new"]
        return x
    for f in argv:
        p = pathlib.Path(f).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {f}")
        try:
            blocks = dtx.blocks(p)
        except Exception as e:  # noqa: BLE001
            raise desk.Fail(f"{p.name} can't be read ({type(e).__name__})")
        found = {}
        for b in blocks:
            text = b.text
            for n in sorted(names, key=lambda n: -len(n["old"])):
                flags = 0 if len(n["old"]) <= 5 and n["old"].isupper() else re.I          # a short all-capitals name (CAT) isn't the word
                new = current(n)
                for m in re.finditer(rf"(?<![\w-]){re.escape(n['old'])}(?![\w-])", text, flags):
                    before, after = text[:m.start()], text[m.end():]
                    if re.search(r"(?i)\b(?:formerly|previously|once|was|known as|old name|renamed from|replaces|replaced|retired|decommissioned)\b[\s\"'(:]*(?:called|known as|named)?[\s\"'(]*$", before) \
                            or re.match(rf"(?i)[\s\"',(]*(?:is|are)?\s*(?:now|renamed(?: to)?|became|replaced by)\b[\s\"'(]*(?:called|known as|named)?[\s\"'(]*{re.escape(new)}", after):
                        continue                                                     # it's already explained: "Atlas (formerly Orion)"
                    found.setdefault(n["old"], [new, []])[1].append(b.section or "the opening")
                text = re.sub(rf"(?<![\w-]){re.escape(n['old'])}(?![\w-])", lambda m: "\0" * len(m.group(0)), text, flags=flags)
        print(f"{p.name}: " + (desk.plural(sum(len(v[1]) for v in found.values()), "old name") if found else "no old names"))
        for old, (new, where) in found.items():
            hits += len(where)
            print(f"  - {old} is now {new}: {len(where)} time{'s' if len(where) > 1 else ''}, in {'; '.join(list(dict.fromkeys(where))[:4])}")
    return 1 if hits else 0
