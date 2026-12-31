"""kit_changed: a target that changed between two versions of a design, with no decision found that says why (1.9.13), for
`kit-iadrift changed`.

  targets(blocks, own)       what a version states: the facts `kit-iadrift two` reads, and throughput by what's counted
  changed(old, new)          [{"target", "was": [...], "now": [...]}], in one unit: 4 hours and 240 minutes is no change
  records(folder)            the decision records, with what each one says and states
  nearest(row, recs, name)   (the decision nearest the change or None, whether it settles it)

A decision settles a change when it's in force, it names the design, its project or its system, and it states the new value for that target. In force is a
status that begins with one of the words of IN_FORCE (accepted, approved, decided...) and says nothing that takes it back: declined, deferred, pending, "not
approved", "approved in principle", a word Kit doesn't know, or no status at all isn't (1.10). Any other that mentions the target is shown as the nearest,
and the change stays on the list. What was decided and never written down can't be
seen here, so it says "no decision found", never that none was made. Read only.
"""
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_disagree as kg
import kit_doctext as doc
import kit_rates

WORDS = {"RTO": r"\bRTO\b|recovery time", "RPO": r"\bRPO\b|recovery point", "availability": r"\bavailab\w+|\buptime\b|\bSLA\b", "support hours": r"\bsupport hours\b|\bhours of (?:service|support)\b|\bon[- ]call\b|\b24\s?[x/]\s?7\b",
         "regions named": r"\bregions?\b", "regions": r"\bregions?\b", "resilience": r"\bactive[\s/-]+(?:active|passive|standby)\b|\bstandby\b|\bpilot[- ]light\b|\bresilien\w+|\bfailover\b", "retention": r"\bretention\b|\bretain\w*|\bkept for\b",
         "backups": r"\bback-?ups?\b", "TLS version": r"\bTLS\b", "AES key length": r"\bAES\b"}
IN_FORCE = ("accepted", "approved", "adopted", "agreed", "decided", "ratified", "signed off", "in force", "in effect", "effective", "active", "implemented", "final")
FORCE = re.compile(r"(?i)^(?:" + "|".join(IN_FORCE) + r")\b(?:(?:,| and|,? then)\s+(?:" + "|".join(IN_FORCE) + r")\b)*(?P<tail>.*)$")
TAIL = re.compile(r"(?i)^[\s.;,(\[:-]*(?:$|[\s.)\]]*$|\d|(?:by|on|at|in|since|from|as of)\s+\w|" + "|".join("jan feb mar apr may jun jul aug sep oct nov dec".split()) + ")")          # who said so, or when
TAKEN_BACK = re.compile(r"(?i)\bin\s+(?:principle|part|draft|theory)\b|\b(?:not|never|nobody|no|un\w*approved|pending|awaiting|waiting|subject to|condition\w*|provisional\w*|tentative\w*|proposed|draft|declined|deferred|"
                        r"rejected|revoked|rescinded|reversed|reopened|expired|lapsed|cancell?ed|superseded|deprecated|withdrawn|replaced|retired|hold|until|unless|if|once|except|discussion|review)\b|\?")
PLAIN = set("ia gds design general specification spec document impact assessment draft final version new old high low level architecture solution system project platform service the and for".split())


def folder():
    """The decisions folder, where kit-decisions keeps it."""
    m = re.match(r"`([^`]+)`", kd.setting(kd.read(kd.CONTEXT / "decisions.md"), "Folder"))
    p = pathlib.Path(m.group(1) if m else "decisions/").expanduser()
    if p.is_absolute():
        return p
    r = kd.library_root()
    return pathlib.Path(r) / p if r else None


def targets(blocks, own=()):
    out = kg.facts(blocks, own)
    for where, s in kg.units(blocks):
        plain = s.replace("|", " ")
        for r in kit_rates.rates(plain):
            if kg.asserted(plain, r["at"]):
                thing = "data" if r["thing"] == "byte" else r["thing"]
                out.append({"subject": f"throughput ({thing})", "value": kg.Exact(r["a_day"]), "shown": r["said"], "where": where, "text": s})
    return out


def _also(facts, own):
    names = {x["name"] for x in own}
    return list(own) + [{"name": n, "kind": "count"} for n in dict.fromkeys(f["subject"] for f in facts if f["subject"].startswith("throughput (")) if n not in names]


def changed(old, new, own=()):
    rows = kg.compare(old, new, _also(old + new, own))
    out = [{"target": r["subject"], "was": r["a"]["passages"], "now": r["b"]["passages"], "partly": r["status"] == "partly"} for r in rows if r["status"] in ("different", "partly")]
    return out, [r["subject"] for r in rows if r["status"] == "only_a"], [r["subject"] for r in rows if r["status"] == "only_b"], sum(1 for r in rows if r["status"] == "same")


def in_force(status):
    """Whether a decision's status says it's in force, in words Kit knows. Anything else is context for the reader, never a yes."""
    m = FORCE.match(" ".join((status or "").replace("*", " ").replace("_", " ").split()))
    return bool(m and TAIL.match(m.group("tail")) and not TAKEN_BACK.search(m.group("tail")))


def _date(text):
    m = re.search(r"(?im)^\W*(?:date(?: decided)?|decided on)\W+([^\n|]+)", text)
    return kd.parse_date(m.group(1)) if m else None


def records(d, own=()):
    out, bad = [], []
    for a, r in (ad.decisions(d) if d and pathlib.Path(d).is_dir() else {}).items():
        try:
            blocks = doc.blocks(r["file"])
            text = r["file"].read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            bad.append(a)
            continue
        out.append(dict(r, id=a, text=text, status=r["status"].split("|")[0].strip(), said=[s for _w, s in kg.units(blocks)], states=kg.answer(targets(blocks, own)), date=_date(text)))
    return out, bad


def called(*paths):
    """The words that name a design: its file's, without the version, and its project folder's."""
    out = set()
    for p in paths:
        p = pathlib.Path(p).resolve()
        pr = doc.project_of(p)
        for name in (ad.VER.sub(" ", p.stem), pr.name if pr else ""):
            out |= {w for w in re.findall(r"[a-z]{3,}", name.lower()) if w not in PLAIN}
    return out


def _says(sentences, rx, values, shown):
    """Whether a sentence about the target holds one of VALUES ("the RTO moves from 4 hours to 8"), and doesn't turn it down."""
    for s in sentences:
        if not re.search(rx, s, re.I):
            continue
        got = [(m.start(), kg._minutes(m.group(1), m.group(2))) for m in re.finditer(kg.TIME, s, re.I)] + [(m.start(), kg.Exact(m.group(1))) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%", s)]
        got += [(r["at"], kg.Exact(r["a_day"])) for r in kit_rates.rates(s)] + [(s.lower().find(w), w) for w in shown if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", s.lower())]
        if any(kg.asserted(s, at) and any(type(v) is type(w) and kg.near(v, w) for w in list(values) + shown) for at, v in got):
            return True
    return False


def nearest(row, recs, name, own=()):
    mine = next((x for x in own if x["name"] == row["target"]), None)
    rx = WORDS.get(row["target"]) or (r"\bthroughput\b" if row["target"].startswith("throughput (") else None) or "|".join(r"\b" + re.escape(w) for w in (mine or {}).get("words", [row["target"]]))
    shown, best = sorted({p["shown"].lower() for p in row["now"]} - {p["shown"].lower() for p in row["was"]}), []
    for r in recs:
        vals = r["states"].get(row["target"], {})
        if not vals and not re.search(rx, r["text"], re.I):
            continue
        new = any(kg.near(v, w) for v in vals for w in row["values"]) or _says(r["said"], rx, row["values"], shown)
        ours = bool(name & set(re.findall(r"[a-z]{3,}", r["text"].lower())))
        force = not r["by"] and in_force(r["status"])
        why = ("states the new value" if new else "states another value" if vals else "mentions it, with no value") + ("" if ours else "; it doesn't name this design") + (f"; replaced by {r['by']}" if r["by"] else "" if force else f"; its status is {r['status'].lower()}, which doesn't say it's in force" if r["status"] else "; it gives no status, so nothing says it's in force")
        best.append(((new and ours and force, ours, new, force, str(r["date"] or "")), r, why))
    if not best:
        return None, False
    score, r, why = max(best, key=lambda b: b[0])
    return dict(r, why=why), score[0]


def cmd_changed(argv):
    import kit_undo
    kit_undo.none("it only reads")
    as_json, own = desk.flag(argv, "--json"), []
    mine, bad_lines = kg.load_own(desk.kit(), desk.many(argv, "--subject"), desk.Fail)
    own += mine
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail('kit-iadrift changed OLD NEW [--subject "NAME: words: unit"]... [--json]')
    old, new = (targets(ad.read(a), own) for a in argv)
    rows, gone, came, same = changed(old, new, own)
    d = folder()
    recs, unread = records(d, own)
    name = called(*argv)
    n_old, n_new = (pathlib.Path(a).name for a in argv)
    if n_old == n_new:
        n_old, n_new = (str(pathlib.Path(a)) for a in argv)
    for r in rows:
        ka, kb = kg.answer([f for f in old if f["subject"] == r["target"]]), kg.answer([f for f in new if f["subject"] == r["target"]])
        r["values"] = [v for v in kb.get(r["target"], {}) if not any(kg.near(v, w) for w in ka.get(r["target"], {}))] or list(kb.get(r["target"], {}))
        r["decision"], r["settled"] = nearest(r, recs, name, own)
    left = [r for r in rows if not r["settled"]]
    if as_json:
        print(json.dumps({"old": n_old, "new": n_new, "decisions_read": len(recs), "decisions_folder": bool(d and pathlib.Path(d).is_dir()), "no_decision_found": len(left), "only_in_old": gone, "only_in_new": came,
                          "changed": [{"target": r["target"], "was": r["was"], "now": r["now"], "decision_found": r["settled"], "nearest": {"id": r["decision"]["id"], "title": r["decision"]["title"], "status": r["decision"]["status"],
                                       "date": str(r["decision"]["date"] or ""), "why": r["decision"]["why"]} if r["decision"] else None} for r in rows]}, indent=1, ensure_ascii=False))
        return 1 if left else 0
    print(f"{n_old} to {n_new}: " + (f"{desk.plural(len(rows), 'target')} changed, {len(left)} with no decision found that says why." if rows else f"no target changed, of {desk.plural(same, 'target')} both state." if same else "no target Kit can read is stated in both."))
    for r in sorted(rows, key=lambda r: r["settled"]):
        print(f"{r['target']}" + (" (partly the same)" if r["partly"] else "") + ": " + ", ".join(p["shown"] for p in r["was"]) + " then, " + ", ".join(p["shown"] for p in r["now"]) + " now")
        for word, side in (("then", r["was"]), ("now", r["now"])):
            for p in side:
                print(f"  {word:<4}  {p['shown']}  {p['where']}: \"{kd.clip(p['text'], 140)}\"")
        x = r["decision"]
        if x:
            said = f"{x['id']} ({x['title']}{', ' + x['status'] if x['status'] else ''}{', ' + kd.fmt(x['date']) if x['date'] else ''})"
            print(f"  decision found: {said}" if r["settled"] else f"  no decision found; the nearest that mentions it is {said}: {x['why']}")
        else:
            print("  no decision found, and none mentions it")
    if gone or came:
        print("Not compared: " + "; ".join(x for x in (f"only the first states {', '.join(gone)}" if gone else "", f"only the second states {', '.join(came)}" if came else "") if x))
    if not (d and pathlib.Path(d).is_dir()):
        print("There's no decisions folder to look in (memory/context/decisions.md).")
    elif rows:
        print(f"{desk.plural(len(recs), 'decision record')} read" + (f"; {', '.join(unread)} couldn't be" if unread else "") + ". A decision nobody recorded there can't be seen from here.")
    if bad_lines:
        print(kg.unread_said(bad_lines))
    return 1 if left else 0
