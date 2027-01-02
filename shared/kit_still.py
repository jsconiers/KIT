"""kit_still: reported fine, and nothing moved (1.9.8), for `kit-ppmx still`.

A project that says "on track" every week while its dates, its progress, its documents and its to-dos sit exactly where they were is
either finished, forgotten, or not being reported. From what Kit has already saved, with no call to PPM Express:

  the weekly pulse snapshots (briefs/ppmx/pulse-DATE.json)   a project open and never at risk through the window, whose status, progress,
                                                              finish date, manager and every key date read the same in each one
  its folder in the library, when one is mapped to it         no document written in the window (kit-ppmx actions map, or the same name)
  your to-do list                                             no open or finished item that names it moved in the window
  your tickets, as of the last check                          none that names it was updated in the window

  find(snaps, weeks, today, kit, project_map)   {"weeks", "from", "to", "snapshots", "open", "still": [...], "moved": [...], "young": n}
  lines(report, brief=False)                    the screen, or the weekly review's section; every line is [work]

Read only. A project is "still" only when every source Kit has says so: one that Kit can't see into (no folder, no to-do) is listed
with what it couldn't check. Standard library and Kit's readers only.
"""
import datetime as dt
import json
import pathlib

import kit_daily as kd
import kit_desk as desk

USAGE = "kit-ppmx still [--weeks 3] [--brief] [--line] [--json]"
FACTS = ("status", "progress", "finish", "start", "manager")
RISK_WORDS = ("at risk", "critical")


def snapshots(folder):
    out = []
    for f in pathlib.Path(folder).glob("pulse-*.json") if pathlib.Path(folder).is_dir() else []:
        try:
            out.append((dt.date.fromisoformat(f.stem[6:]), json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    out = sorted(((d, s) for d, s in out if isinstance(s, dict) and isinstance(s.get("projects"), dict)), key=lambda ds: ds[0])
    return [(d, s) for d, s in out if s.get("scope") == out[-1][1].get("scope")]      # one taken of other projects says nothing about these (1.10.2)


def _risky(p):
    return p.get("status_code") in (1, 2) or any(w in str(p.get("status") or "").lower() for w in RISK_WORDS)


def _dates(snap, pid):
    kds = snap.get("key_dates") if isinstance(snap.get("key_dates"), dict) else {}
    return sorted((k, v.get("date", ""), v.get("status", ""), bool(v.get("done"))) for k, v in kds.items() if isinstance(v, dict) and str(v.get("project")) == pid)


def _day(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def local(name, slug, kit, root, since, tickets):
    """What Kit's own records say moved for the project since SINCE: {"folder", "last_doc", "todo", "ticket", "blind": [what it couldn't check]}.
    TICKETS is None when the saved ones can't be read."""
    import kit_projectback as pb
    out = {"folder": "", "last_doc": "", "todo": "", "ticket": "", "blind": []}
    project, names = (slug, [slug, slug.replace("-", " "), name]) if slug else pb.find_project(name, root)
    if project and root and (pathlib.Path(root) / "artifacts" / project).is_dir():
        out["folder"] = project
        st = pb.folder_state(root, project, kd.today())
        out["last_doc"] = st["last"]["on"] if st["last"] else ""
        names = list(dict.fromkeys(names + [name]))
    else:
        out["blind"].append("no folder in the library is tied to it")
        names = [name]
    rxs = [pb._rx(n) for n in names if n and n.strip()]
    w = pb.waiting(kit, rxs)
    moved = [d for d in (_day(t["on"]) for t in w["todos"] + w["done"]) if d]
    out["todo"] = max(moved).isoformat() if moved else ""
    if not (w["todos"] or w["done"]):
        out["blind"].append("no to-do names it")
    if tickets is None:
        out["blind"].append("the saved tickets can't be read")
    hit = [_day(t.get("updated")) for t in tickets or () if any(r.search(str(t.get("title", ""))) for r in rxs)]
    hit = [d for d in hit if d]
    out["ticket"] = max(hit).isoformat() if hit else ""
    out["moved"] = sorted(k for k in ("last_doc", "todo", "ticket") if out[k] and _day(out[k]) and _day(out[k]) > since)
    return out


def find(snaps, weeks=3, today=None, kit=None, project_map=None, tickets=()):
    today = today or kd.today()
    kit = pathlib.Path(kit or kd.KIT)
    rep = {"weeks": weeks, "from": "", "to": "", "snapshots": 0, "open": 0, "still": [], "moved": [], "young": 0, "have": len(snaps)}
    if len(snaps) < 2:
        return rep
    new_day, new = snaps[-1]
    base = [(d, s) for d, s in snaps if d <= new_day - dt.timedelta(days=weeks * 7 - 1)]
    if not base:
        rep["to"], rep["oldest"] = new_day.isoformat(), snaps[0][0].isoformat()
        return rep
    window = [(d, s) for d, s in snaps if d >= base[-1][0]]
    rep.update({"from": window[0][0].isoformat(), "to": new_day.isoformat(), "snapshots": len(window)})
    root = kd.library_root()
    root = root if root and pathlib.Path(root).is_dir() else None
    slugs = {}
    for slug, v in (project_map or {}).items():
        pid = str(v.get("id") if isinstance(v, dict) else v)
        slugs[pid] = slug
    for pid, p in sorted(new["projects"].items(), key=lambda kv: str(kv[1].get("name", "")).lower()):
        if p.get("done"):
            continue
        rep["open"] += 1
        rows = [s["projects"].get(pid) for _d, s in window]
        if any(r is None for r in rows):
            rep["young"] += 1                             # it wasn't there when the window began
            continue
        if any(_risky(r) or r.get("done") for r in rows):
            continue                                      # it said so itself at some point: the pulse covers those
        if any(tuple(r.get(f) for f in FACTS) != tuple(rows[0].get(f) for f in FACTS) for r in rows) or any(_dates(s, pid) != _dates(window[0][1], pid) for _d, s in window):
            continue                                      # something in PPM Express moved
        here = local(str(p.get("name", "")), slugs.get(pid, ""), kit, root, window[0][0], tickets)
        row = {"id": pid, "name": str(p.get("name", "")), "status": str(p.get("status", "")) or "no status", "progress": str(p.get("progress", "")), "finish": str(p.get("finish", "")),
               "portfolio": str(p.get("portfolio", "") or ""),
               "key_dates": len(_dates(new, pid)), "manager": str(p.get("manager", "")), **here}
        (rep["moved"] if here["moved"] else rep["still"]).append(row)
    return rep


def most(rep):
    """The projects that haven't moved, added up (1.9.10): {"still": n, "portfolio": (name, n) or None, "manager": (name, n) or None}.
    The portfolio and the manager with the most of them; a tie goes to the name first in the alphabet, and one project alone names
    nobody."""
    def top(key):
        count = {}
        for r in rep["still"]:
            if r.get(key):
                count[r[key]] = count.get(r[key], 0) + 1
        best = sorted(count.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:1]
        return best[0] if best and best[0][1] > 1 else None
    return {"still": len(rep["still"]), "portfolio": top("portfolio"), "manager": top("manager")}


def most_line(rep):
    """One line for Monday's pulse, or "" when fewer than two projects stand still or nothing gathers them."""
    m = most(rep)
    parts = [f"{m[k][1]} in the {m[k][0]} portfolio" if k == "portfolio" else f"{m[k][1]} managed by {m[k][0]}" for k in ("portfolio", "manager") if m[k]]
    if m["still"] < 2 or not parts:
        return ""
    return (f"[work] Reported fine and not moving, {_fmt(rep['from'])} to {_fmt(rep['to'])}: {m['still']} projects, " + " and ".join(parts) + " (kit-ppmx still)")


def _fmt(iso):
    d = _day(iso)
    return kd.fmt(d) if d else ""


def lines(rep, brief=False):
    if rep["have"] < 2 or not rep["from"]:
        if brief:
            return []
        need = f"{rep['weeks']} weeks"
        return [f"[work] Reported fine, and nothing moved: not enough to go by yet. This compares the weekly pulse snapshots across {need}, and Kit has "
                + (f"{desk.plural(rep['have'], 'snapshot')}" + (f", the oldest from {_fmt(rep.get('oldest', ''))}" if rep.get("oldest") else "") if rep["have"] else "none")
                + ". `kit-ppmx pulse --save` keeps one each week (PPMX_PULSE=\"on\" does it on Mondays)."]
    n = len(rep["still"])
    head = (f"[work] Reported fine, and nothing moved, {_fmt(rep['from'])} to {_fmt(rep['to'])} ({desk.plural(rep['snapshots'], 'snapshot')}): "
            + (f"{n} of {desk.plural(rep['open'], 'open project')}" if n else f"none of {desk.plural(rep['open'], 'open project')}"))
    out = [head]
    for r in rep["still"][:6 if brief else 40]:
        facts = [f'"{r["status"]}" all along'] + ([f"progress {r['progress']}"] if r["progress"] else []) + ([f"finish {_fmt(r['finish'])}"] if _fmt(r["finish"]) else [])
        facts += [f"{desk.plural(r['key_dates'], 'key date')} unchanged"] if r["key_dates"] else ["no key dates"]
        seen = []
        if r["folder"]:
            seen.append(f"no document in {r['folder']}/ since {_fmt(r['last_doc'])}" if r["last_doc"] else f"{r['folder']}/ has no documents")
        if r["todo"]:
            seen.append(f"its to-dos last moved {_fmt(r['todo'])}")
        if r["ticket"]:
            seen.append(f"its tickets last moved {_fmt(r['ticket'])}")
        out.append(f"[work]   {r['name']}: " + ", ".join(facts) + ("; " + "; ".join(seen) if seen else "") + (f" (not checked: {'; '.join(r['blind'])})" if r["blind"] and not brief else ""))
    if brief and len(rep["still"]) > 6:
        out.append(f"[work]   and {len(rep['still']) - 6} more: kit-ppmx still")
    if not brief and most_line(rep):
        m = most(rep)
        out.append("[work] Most of them: " + " and ".join(f"{m[k][1]} in the {m[k][0]} portfolio" if k == "portfolio" else f"{m[k][1]} managed by {m[k][0]}" for k in ("portfolio", "manager") if m[k]) + ".")
    if not brief:
        if rep["moved"]:
            out.append(f"[work] Unchanged in PPM Express, though work moved here ({len(rep['moved'])}): "
                       + "; ".join(f"{r['name']} ({', '.join({'last_doc': 'a document', 'todo': 'a to-do', 'ticket': 'a ticket'}[k] + ' ' + _fmt(r[k]) for k in r['moved'])})" for r in rep["moved"][:12])
                       + ". The status report may only be behind.")
        if rep["young"]:
            out.append(f"[work] Not judged: {desk.plural(rep['young'], 'project')} newer than the window.")
        out.append("[work] From the snapshots Kit saved; PPM Express wasn't asked, and nothing was changed.")
    return out if (n or not brief) else []


def cmd(argv, folder, project_map):
    argv = list(argv)
    brief, as_json, one = desk.flag(argv, "--brief"), desk.flag(argv, "--json"), desk.flag(argv, "--line")
    weeks = desk.opt(argv, "--weeks", "3")
    desk.done(argv, USAGE)
    if not str(weeks).isdigit() or not 2 <= int(weeks) <= 26:
        raise desk.Fail("--weeks is 2 to 26")
    import kit_undo
    kit_undo.none("it only reads")
    tickets = []
    try:
        got = json.loads((kd.KIT / ".install/cache/tickets-snapshot.json").read_text(encoding="utf-8")).get("tickets") or {}
        tickets = [t for t in (got.values() if isinstance(got, dict) else got) if isinstance(t, dict)]
    except FileNotFoundError:
        pass
    except (OSError, ValueError, AttributeError):
        tickets = None                                    # said beside each project (1.10.2): it passed for no ticket having moved
    rep = find(snapshots(folder), int(weeks), kd.today(), kd.KIT, project_map, tickets)
    if as_json:
        m = most(rep)
        print(json.dumps(dict(rep, most={"still": m["still"], "portfolio": list(m["portfolio"]) if m["portfolio"] else None, "manager": list(m["manager"]) if m["manager"] else None}), indent=1))
        return 0
    if one:                                               # the one line Monday's pulse carries (1.9.10)
        if most_line(rep):
            print(most_line(rep))
        return 0
    out = lines(rep, brief)
    if out:
        print("\n".join(out))
    return 0
