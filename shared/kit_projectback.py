"""kit_projectback: the project that went quiet (1.9.8), for `kit-project quiet`.

A message brings back something from months ago, and before you answer you need where it stood. From Kit's own records and the
project's folder in the library, on one screen:

  where it stood     the stage its documents reached, the last document written, and the newest status note's opening lines
  what was waiting   the open to-dos that name it (yours, Kit's, and the ones waiting on others), the handoffs still open, and the
                     promises proposed and not yet confirmed
  the last decision  the newest entry in the decision journal that names it, with why, and a look-back that's due
  how long           the days since anything above last moved

  gather(words, kit, today)   the page as a dict; lines(page) prints it. Nothing is written, and nothing outside Kit's folder and the
                              library is read.

`kit-project quiet "WORDS" --waiting [--write]` (1.9.9) is who is still waiting on it: the people the project left with something
open, from the same records, each with what is open between you and one line on where it stands, for you to send or not.

  left_waiting(page, kit)   [{"who", "on_you": [...], "on_them": [...], "line"}]: the people you promised something on it (Kit's
                            commitments, by the role recorded there), the ones who promised you something, and the ones holding a
                            handoff of yours. --write keeps the lines as one draft in briefs/drafts/; Kit sends nothing.

A project is found by its folder's name, by another name you gave it (kit-project alias), or, when neither fits, by the words alone in
Kit's records. Standard library and Kit's readers only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_queue as kq

USAGE = 'kit-project quiet "THE PROJECT, OR WORDS FROM THE MESSAGE" [--json] | quiet "..." --waiting [--write] [--json]'
SKIP_NAMES = (".DS_Store", "Thumbs.db")


def _rx(phrase):
    return re.compile(r"(?i)(?<![a-z0-9])" + r"[\s_-]+".join(re.escape(w) for w in phrase.split()) + r"(?![a-z0-9])")


def _day(s):
    for f in ("%Y-%m-%d", "%d-%b-%Y"):
        try:
            return dt.datetime.strptime(str(s)[:11].strip(), f).date()
        except ValueError:
            continue
    return None


def find_project(words, root):
    """(folder name, [every name it goes by]) for the project the words name, or (None, [the words])."""
    top = pathlib.Path(root) / "artifacts" if root else None
    names = sorted(p.name for p in top.iterdir() if p.is_dir() and not p.name.startswith(".")) if top and top.is_dir() else []
    aliases = {}
    store = pathlib.Path(root) / "operations" / "project-aliases.json" if root else None
    if store and store.exists():
        try:
            for r in json.loads(store.read_text(encoding="utf-8")).get("rows", []):
                aliases.setdefault(r["project"], []).append(r["alias"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            aliases = {}
    want = " ".join(words.split()).lower()
    slug = re.sub(r"[\s_]+", "-", want)
    for n in names:
        if n.lower() in (want, slug) or want in (a.lower() for a in aliases.get(n, [])):
            return n, [n, n.replace("-", " ")] + aliases.get(n, [])
    hits = [n for n in names if _rx(n.replace("-", " ")).search(want) or any(_rx(a).search(want) for a in aliases.get(n, []))]
    if len(hits) == 1:
        return hits[0], [hits[0], hits[0].replace("-", " ")] + aliases.get(hits[0], [])
    return None, [want]


def _names(text, rxs):
    return any(r.search(text) for r in rxs)


def folder_state(root, project, today):
    """What the project's own folder says: its stage, its last document, and its newest status note."""
    base = pathlib.Path(root) / "artifacts" / project
    files = [f for f in sorted(base.rglob("*")) if f.is_file() and f.name not in SKIP_NAMES and not any(p.startswith(".") for p in f.relative_to(base).parts)]
    out = {"stage": None, "last": None, "status": None, "files": len(files)}
    if not files:
        return out
    newest = max(files, key=lambda f: f.stat().st_mtime)
    out["last"] = {"path": newest.relative_to(base).as_posix(), "on": dt.date.fromtimestamp(newest.stat().st_mtime).isoformat()}
    stages = []
    try:
        readme = (base / "README.md").read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(?im)^\**stages?\**\s*:\s*(.+)$", readme)
        if m:                                             # "Stages: intake, review, done"
            stages = [s.strip(" .*`") for s in re.split(r",|->|→|;", m.group(1)) if s.strip(" .*`")]
        else:                                             # kit-project new writes them as a numbered list under "## Stages"
            sec = re.search(r"(?ims)^##\s*stages\s*$(.*?)(?=^##\s|\Z)", readme)
            stages = [x.strip() for x in re.findall(r"(?m)^\s*\d+\.\s+(.+?)\s*$", sec.group(1))] if sec else []
    except OSError:
        pass
    by_folder = {}
    for f in files:
        parts = f.relative_to(base).parts
        if len(parts) > 1:
            by_folder[parts[0]] = max(by_folder.get(parts[0], 0), f.stat().st_mtime)
    if by_folder:
        last_folder = max(by_folder, key=by_folder.get)
        out["stage"] = {"folder": last_folder, "of": stages}
    notes = sorted((f for f in files if f.relative_to(base).parts[0] == "status" and f.suffix.lower() in (".md", ".txt")), key=lambda f: f.stat().st_mtime)
    if notes:
        try:
            text = notes[-1].read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        said = [" ".join(ln.strip(" #*-").split()) for ln in text.splitlines() if ln.strip(" #*-\t")][:3]
        out["status"] = {"path": notes[-1].relative_to(base).as_posix(), "on": dt.date.fromtimestamp(notes[-1].stat().st_mtime).isoformat(), "said": [s[:200] for s in said]}
    return out


def waiting(kit, rxs):
    """The to-dos, handoffs and proposed promises in Kit's records that name it."""
    out = {"todos": [], "done": [], "handoffs": [], "promises": []}
    try:
        lines = kq.load(pathlib.Path(kit) / "QUEUE.md")
    except (OSError, SystemExit):
        lines = []
    for it in kq.open_items(lines):
        text = " ".join(lines[it["line"]:it["end"]])
        if it["parent"] is None and _names(text, rxs):
            added, updated, _d = kq.dates_in(it["rest"])
            due = re.search(r"due (\d{1,2}-[A-Z][a-z]{2}-\d{4})", it["rest"])
            out["todos"].append({"section": it["section"], "title": it["title"], "due": due.group(1) if due else "", "on": (updated or added).isoformat() if (updated or added) else ""})
    for i, j in kq.blocks(lines, "Done", checked=True):
        if _names(" ".join(lines[i:j]), rxs):
            title, rest = kq.split_item(lines[i])
            _a, _u, done = kq.dates_in(rest)
            out["done"].append({"title": title, "on": done.isoformat() if done else ""})
    out["done"] = sorted(out["done"], key=lambda r: r["on"], reverse=True)[:3]
    folder = pathlib.Path(kit) / "handoffs"
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            rows = json.loads(f.read_text(encoding="utf-8")).get("handoffs", [])
        except (OSError, ValueError, AttributeError):
            continue
        for h in rows if isinstance(rows, list) else []:
            if isinstance(h, dict) and h.get("status") == "open" and _names(f"{h.get('what', '')} {h.get('note', '')}", rxs):
                out["handoffs"].append({"id": h.get("id", ""), "what": str(h.get("what", ""))[:120], "to": str(h.get("to", "")), "by": str(h.get("by", "")), "given": str(h.get("given", ""))})
    pend = pathlib.Path(kit) / "briefs" / "pending-commitments.md"
    try:
        for ln in pend.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 7 and cells[1] == "proposed" and _names(cells[2] + " " + cells[5], rxs):
                out["promises"].append({"id": cells[0], "action": cells[2][:140], "due": cells[4], "found": cells[6]})
    except OSError:
        pass
    return out


def last_decision(kit, rxs):
    path = pathlib.Path(kit) / "decision-journal" / "journal.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    found, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^## (D-\d{3,}): (.+?) \((\d{1,2}-[A-Z][a-z]{2}-\d{4})\)\s*$", line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2), "made": m.group(3), "body": ""}
            found.append(cur)
        elif cur is not None:
            cur["body"] += line + "\n"
            f = re.match(r"^- \*\*(Chose|Why|Look back|Reviewed|Outcome):\*\*\s*(.*)$", line)
            if f:
                cur[f.group(1).lower().replace(" ", "_")] = f.group(2).strip()
    mine = [d for d in found if _names(d["title"] + " " + d["body"], rxs)]
    if not mine:
        return None
    d = max(mine, key=lambda d: _day(d["made"]) or dt.date.min)
    return dict({k: v for k, v in d.items() if k != "body"}, others=len(mine) - 1)        # not `a | b`: Python 3.8 has no such thing for two dicts


def gather(words, kit=None, today=None):
    kit = pathlib.Path(kit or kd.KIT)
    today = today or kd.today()
    root = kd.library_root()
    root = root if root and pathlib.Path(root).is_dir() else None
    project, names = find_project(words, root)
    rxs = [_rx(n) for n in dict.fromkeys(n for n in names if n.strip())]
    page = {"asked": " ".join(words.split()), "project": project, "names": names if project else [], "folder": folder_state(root, project, today) if project else None,
            "waiting": waiting(kit, rxs), "decision": last_decision(kit, rxs)}
    days = []
    if page["folder"] and page["folder"]["last"]:
        days.append(_day(page["folder"]["last"]["on"]))
    days += [_day(t["on"]) for t in page["waiting"]["todos"] + page["waiting"]["done"]] + [_day(h["given"]) for h in page["waiting"]["handoffs"]]
    days += [_day(p["found"]) for p in page["waiting"]["promises"]]
    if page["decision"]:
        days.append(_day(page["decision"]["made"]))
    days = [d for d in days if d and d <= today]
    page["last_moved"] = max(days).isoformat() if days else ""
    page["quiet_days"] = (today - max(days)).days if days else None
    page["found"] = bool(project or days or page["waiting"]["todos"] or page["waiting"]["handoffs"] or page["waiting"]["promises"] or page["decision"])
    return page


def lines(page, today=None):
    today = today or kd.today()
    name = page["project"] or f'"{page["asked"]}"'
    if not page["found"]:
        return [f"Nothing in Kit's records or the library names {name}: no project folder, to-do, handoff, promise or decision.",
                'If it goes by another name, try that, or tie the name to its project: kit-project alias PROJECT "ANOTHER NAME"']
    out = [f"{name}: " + (f"quiet for {desk.plural(page['quiet_days'], 'day')} (last moved {kd.fmt(_day(page['last_moved']))})" if page["quiet_days"] is not None else "nothing dated to go by")
           + ("" if page["project"] else "; no project folder by that name, so this is from Kit's records alone")]
    f = page["folder"]
    out.append("Where it stood")
    if f and f["last"]:
        if f["stage"]:
            of = f["stage"]["of"]
            out.append(f"  Its newest documents are in {f['stage']['folder']}/" + (f" (the stages its README lists: {', '.join(of)})" if of else ""))
        out.append(f"  Last document: {f['last']['path']}, {kd.fmt(_day(f['last']['on']))} ({f['files']} in all)")
        if f["status"]:
            out.append(f"  Status then ({f['status']['path']}, {kd.fmt(_day(f['status']['on']))}):")
            out += [f"    {s}" for s in f["status"]["said"]]
        else:
            out.append("  No status note in its folder.")
    else:
        out.append("  No documents to go by." if f else "  No folder in the library.")
    w = page["waiting"]
    out.append("What was waiting")
    if not (w["todos"] or w["handoffs"] or w["promises"]):
        out.append("  Nothing open names it: no to-do, handoff or proposed promise.")
    for section in dict.fromkeys(t["section"] for t in w["todos"]):
        mine = [t for t in w["todos"] if t["section"] == section]
        out.append(f"  {section} ({len(mine)}):")
        for t in mine[:8]:
            late = _day(t["due"])
            out.append(f"    {t['title']}" + (f", due {t['due']}" + (f" ({desk.plural((today - late).days, 'day')} ago)" if late and late < today else "") if t["due"] else ""))
        if len(mine) > 8:
            out.append(f"    and {len(mine) - 8} more: todo --for {page['asked']}")
    if w["handoffs"]:
        out.append(f"  Handed to someone and still open ({len(w['handoffs'])}):")
        for h in w["handoffs"][:6]:
            by = _day(h["by"])
            out.append(f"    {h['id']} {h['what']}, to {h['to']}" + (f", promised by {kd.fmt(by)}" + (f" ({desk.plural((today - by).days, 'day')} ago)" if by < today else "") if by else ""))
    if w["promises"]:
        out.append(f"  Promises of yours found and not yet confirmed ({len(w['promises'])}):")
        out += [f"    {p['id']} {p['action']}" + (f", due {p['due']}" if p["due"] != "no date" else "") for p in w["promises"][:6]]
    if w["done"]:
        out.append("  The last things finished: " + "; ".join(f"{d['title']}" + (f" ({kd.fmt(_day(d['on']))})" if _day(d["on"]) else "") for d in w["done"]))
    d = page["decision"]
    out.append("The last decision")
    if d:
        out.append(f"  {d['id']} {d['title']} ({d['made']})" + (f": chose {d['chose']}" if d.get("chose") else ""))
        if d.get("why"):
            out.append(f"    Why: {d['why'][:240]}")
        look = _day(d.get("look_back", ""))
        if look and not d.get("reviewed") and not d.get("outcome"):
            out.append(f"    Its look-back was set for {kd.fmt(look)}" + (", and hasn't been done" if look <= today else ""))
        if d["others"]:
            out.append(f"    {desk.plural(d['others'], 'earlier decision')} also name{'s' if d['others'] == 1 else ''} it: kit-decision-journal list")
    else:
        out.append("  None in the decision journal names it.")
    out.append("Nothing was changed.")
    return out


# ------------------------------------------------------------------ who is still waiting on it (1.9.9)
def _said(text):
    """A promise's words, ready to follow "I still owe you: ": no [work] tag, no "Waiting on X:" lead, no closing full stop."""
    t = re.sub(r"^\[work\]\s*", "", str(text or "").strip())
    t = re.sub(r"(?i)^waiting on [^:]{1,60}:\s*", "", t).strip().rstrip(".")
    return t[:1].lower() + t[1:] if t[:1].isupper() and not t[:2].isupper() and t[:2] != "I " else t


def left_waiting(page, kit=None, today=None):
    """The people the project left with something open, each once, in the order of the oldest thing open with them."""
    kit = pathlib.Path(kit or kd.KIT)
    today = today or kd.today()
    rxs = [_rx(n) for n in dict.fromkeys(n for n in (page["names"] or [page["asked"]]) if n.strip())]
    people, unnamed = {}, 0

    def add(who, way, what, ref, since="", due=""):
        who = " ".join(str(who or "").split())
        key = who.lower()
        if not key:
            return False
        p = people.setdefault(key, {"who": who, "on_you": [], "on_them": []})
        p[way].append({"what": what, "from": ref, "since": since, "due": due})
        return True
    try:
        rows = (kit / "briefs" / "pending-commitments.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        rows = []
    for ln in rows:
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) < 7 or c[1] not in ("proposed", "confirmed") or not _names(c[2] + " " + c[5], rxs):
            continue
        due = "" if c[4].lower() in ("no date", "", "-") else c[4]
        theirs = re.match(r"(?i)^(?:\[work\]\s*)?waiting on ([^:]{1,60}):", c[2])
        if theirs:
            add(c[3] if c[3].lower() not in ("self", "me", "") else theirs.group(1), "on_them", _said(c[2]), f"promise {c[0]}", c[6], due)
        elif c[3].lower() not in ("self", "me", ""):
            add(c[3], "on_you", _said(c[2]), f"promise {c[0]}", c[6], due)
    for h in page["waiting"]["handoffs"]:
        by = _day(h["by"])
        if not add(h["to"], "on_them", _said(h["what"]), f"handoff {h['id']}".strip(), kd.fmt(_day(h["given"])) if _day(h["given"]) else "", kd.fmt(by) if by else ""):
            unnamed += 1
    for t in page["waiting"]["todos"]:
        if t["section"] != "Waiting on others":
            continue
        m = re.search(r"(?i)\bwaiting on ([^:,(]{2,40})", t["title"])
        if not (m and add(m.group(1).strip(), "on_them", _said(t["title"]), "to-do", kd.fmt(_day(t["on"])) if _day(t["on"]) else "", t["due"])):
            unnamed += 1
    f = page["folder"] or {}
    name = page["project"] or page["asked"]
    if page["quiet_days"] is None:
        lead = f"Where {name} stands: nothing dated to go by."
    else:
        lead = f"Where {name} stands: nothing has moved on it since {kd.fmt(_day(page['last_moved']))} ({desk.plural(page['quiet_days'], 'day')})."
    if f.get("status") and f["status"]["said"]:
        said = f["status"]["said"]
        title = len(said) > 1 and len(said[0].split()) <= 4 and not re.search(r"[.:;,]", said[0])          # "Status", "Weekly status report": the note's heading, not what it said
        lead += f" The last status note ({kd.fmt(_day(f['status']['on']))}) said: {said[1 if title else 0][:160].rstrip('.')}."
    elif f.get("last"):
        lead += f" Its last document is {f['last']['path']} ({kd.fmt(_day(f['last']['on']))})."

    def oldest(p):
        days = [_day(x["since"]) for x in p["on_you"] + p["on_them"] if _day(x["since"])]
        return min(days) if days else today
    out = []
    for p in sorted(people.values(), key=lambda p: (not p["on_you"], oldest(p), p["who"].lower())):
        line = lead
        if p["on_you"]:
            line += " I still owe you: " + "; ".join(x["what"] + (f" (due {x['due']})" if x["due"] else "") for x in p["on_you"]) + "."
        if p["on_them"]:
            line += " I'm still counting on: " + "; ".join(x["what"] + (f" (by {x['due']})" if x["due"] else "") for x in p["on_them"]) + "."
        out.append(dict(p, line=line))
    return out, unnamed


def waiting_lines(page, people, unnamed=0):
    name = page["project"] or f'"{page["asked"]}"'
    head = f"{name}: " + (f"quiet for {desk.plural(page['quiet_days'], 'day')} (last moved {kd.fmt(_day(page['last_moved']))})" if page["quiet_days"] is not None else "nothing dated to go by")
    if not people:
        return [head + ". Nobody is left waiting on it in Kit's records: no promise of yours or theirs names it, and no handoff is open."
                + (f" {desk.plural(unnamed, 'open item')} name{'s' if unnamed == 1 else ''} it without saying who." if unnamed else "")]
    out = [head + f". {desk.plural(len(people), 'person', 'people')} it left waiting:"]
    for p in people:
        bits = ([f"waiting on you for {desk.plural(len(p['on_you']), 'thing')}"] if p["on_you"] else []) + ([f"holding {desk.plural(len(p['on_them']), 'thing')} for you"] if p["on_them"] else [])
        out.append(f"  {p['who']}: " + ", and ".join(bits))
        for x in p["on_you"]:
            out.append(f"    you said you'd {x['what']} ({x['from']}" + (f", found {x['since']}" if x["since"] else "") + (f", due {x['due']}" if x["due"] else ", no date") + ")")
        for x in p["on_them"]:
            out.append(f"    they have: {x['what']} ({x['from']}" + (f", since {x['since']}" if x["since"] else "") + (f", by {x['due']}" if x["due"] else "") + ")")
        out.append(f"    To say: {p['line']}")
    if unnamed:
        out.append(f"  {desk.plural(unnamed, 'more open item')} name{'s' if unnamed == 1 else ''} it without saying who: kit-project quiet \"{page['asked']}\"")
    return out


def cmd(argv):
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    asked, write = desk.flag(argv, "--waiting"), desk.flag(argv, "--write")
    words = " ".join(a for a in argv if not a.startswith("--")).strip()
    if not words or any(a.startswith("--") for a in argv) or (write and not asked):
        raise desk.Fail("--write goes with --waiting: it keeps the lines as a draft" if write and not asked and words else USAGE)
    import kit_undo
    page = gather(words)
    if asked:                                             # 1.9.9: who is still waiting on it
        people, unnamed = left_waiting(page)
        if not (write and people and not as_json):
            kit_undo.none("it only reads")
        if as_json:
            print(json.dumps(dict(page, left_waiting=people, unnamed=unnamed), indent=1))
            return 0
        if not page["found"]:
            print("\n".join(lines(page)))
            return 1
        print("\n".join(waiting_lines(page, people, unnamed)))
        if write and people:
            name = page["project"] or page["asked"]
            body = f"# Where {name} stands: a line for each person it left waiting\n\nDrafted {kd.fmt(kd.today())} from Kit's records. Nothing has been sent: each line is yours to change, send, or leave.\n"
            for p in people:
                body += f"\n## {p['who']}\n\n{p['line']}\n"
            path = desk.draft("quiet-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60], body)
            print(f"Draft: {path}")
        print("Kit sends nothing." if people else "Nothing was changed.")
        return 0
    kit_undo.none("it only reads")
    if as_json:
        print(json.dumps(page, indent=1))
        return 0
    print("\n".join(lines(page)))
    return 0 if page["found"] else 1
