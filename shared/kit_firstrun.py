"""kit_firstrun: the first run after an update, and going back by itself when that run is a bad one (1.9.5).

  note(kit, version, was, backup)     an update went in: what the last run's parts did before it (.install/state/first-run.json)
  look(kit, mode)                     {"state", "new", "why"} for the run that just ended:
      fine      nothing that worked before the update went wrong
      some      one or two parts did. That's said, with how to go back; nothing is done
      bad       three or more did, or a program of Kit's own can't be read at all
      unknown   the run can't be a judge: it left no record of its parts, or the limit, the network, or the sign-in stopped it
  after(kit, mode, back, losing)      the runner's call at the end of a morning or weekly run. A bad one puts the version before back
                                      (BACK is kit-update's own --files-back) and leaves a notice for you; it never does when that
                                      would lose sight of a record (LOSING), or a file has changed since, and says so

UPDATE_UNDO is on, ask (only say it), or off. A model run that failed is never blamed on an update: the model isn't Kit's. Only
an update that kept its own copies (kit-update --files) can be undone this way. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_save

STATE = ".install/state/first-run.json"
UNDONE = ".install/state/update-undone.json"
NOTICE = ".install/logs/update-notice.txt"
OK, WRONG = {"ok", "empty", "delivered", "none"}, {"failed", "timeout"}
OUTSIDE = {"model", "outlook", "connectors", "delivery", "replay"}      # what these need isn't Kit's: a mail app, a server, a model
MANY = 3


def _json(p):
    try:
        d = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def parts(kit, mode, date):
    """{part: status}: your hooks and Kit's sections from the run's own list, and the runner's steps."""
    import kit_steps
    kit, out = pathlib.Path(kit), {}
    f = kit / "briefs" / f"sections-{mode}.tsv"
    try:
        if dt.date.fromtimestamp(f.stat().st_mtime).isoformat() == date or not date:
            for ln in f.read_text(encoding="utf-8", errors="replace").splitlines():
                x = ln.split("\t")
                if len(x) > 1:
                    out[x[0]] = x[1]
    except OSError:
        pass
    for step, r in kit_steps.latest((kit_steps.load(kit, date, mode) if date else []) or []).items():
        if step not in OUTSIDE and kit_steps.kind(step) == "shell":
            out[step] = r["status"]
    return out


def last_good(kit, mode):
    """The parts of the newest run of MODE that's on record, whatever day it was."""
    kit = pathlib.Path(kit)
    days = sorted(p.name[:10] for p in (kit / ".install/logs/steps").glob(f"????-??-??-{mode}.jsonl"))
    got = parts(kit, mode, days[-1]) if days else {}
    return got or parts(kit, mode, "")


def note(kit, version, was, backup):
    kit = pathlib.Path(kit)
    d = {"version": version, "was": was, "backup": backup, "at": dt.datetime.now().isoformat(timespec="seconds"),
         "before": {m: last_good(kit, m) for m in ("morning", "weekly")}}
    kit_save.as_json(kit / STATE, d, 0o600)
    return d


def broken(shared):
    """Kit's own programs that aren't Python any more: a half-copied file stops everything that loads it."""
    out = []
    for p in sorted(pathlib.Path(shared).glob("*.py")) + sorted((pathlib.Path(shared) / "bin").glob("*")):
        if not p.is_file():
            continue
        try:
            raw = p.read_bytes()
        except OSError:
            continue
        if p.suffix != ".py" and b"python" not in raw[:60]:
            continue
        try:
            compile(raw, p.name, "exec")
        except (SyntaxError, ValueError):
            out.append(p.name)
    return out


def look(kit, mode, date=None):
    kit = pathlib.Path(kit)
    d = _json(kit / STATE)
    if not d:
        return None
    date = date or dt.date.today().isoformat()
    bad = broken(kit / ".install/shared")
    if bad:
        return {"state": "bad", "new": bad, "why": f"{', '.join(bad[:3])} can't be read as a program"}
    import kit_steps
    m = kit_steps.latest(kit_steps.load(kit, date, mode) or []).get("model") or {}
    if m.get("status") not in ("ok", None) and re.search(r"(?i)connection|internet|network|offline|limit|sign|log ?in|budget", str(m.get("detail"))):
        return {"state": "unknown", "new": [], "why": str(m["detail"])[:120]}
    now, before = parts(kit, mode, date), (d.get("before") or {}).get(mode) or {}
    if not now:
        return {"state": "unknown", "new": [], "why": f"the {mode} run left no record of its parts"}
    new = sorted(n for n, s in now.items() if s in WRONG and before.get(n) in OK)
    if not new:
        return {"state": "fine", "new": [], "why": ""}
    said = ", ".join(re.sub(r"^\d+-", "", n) for n in new[:6])
    return {"state": "bad" if len(new) >= MANY else "some", "new": new, "why": f"{said} worked before it and {'fail' if len(new) > 1 else 'fails'} now"}


def _notice(kit, text):
    kit_save.text(pathlib.Path(kit) / NOTICE, text.rstrip() + "\n", 0o600)


def after(kit, mode, back, losing, how="on", date=None):
    """What was found, in a line for the log; "" when no update is waiting for its first run."""
    kit = pathlib.Path(kit)
    d = _json(kit / STATE)
    if not d or how == "off" or mode not in ("morning", "weekly"):
        return ""
    r, v, was = look(kit, mode, date), d.get("version"), d.get("was")
    if r["state"] == "unknown":
        return f"first run of {v}: can't tell yet ({r['why']}); the next run is looked at"
    (kit / STATE).unlink()
    if r["state"] == "fine":
        return f"first run of {v}: every part that worked before still works"
    by_hand = f"kit-update --files-back {d['backup']}" if d.get("backup") else "see kit-update --help"
    if r["state"] == "some" or how == "ask" or not d.get("backup"):
        _notice(kit, f"Kit {v}: since the update, {r['why']}. Everything else ran. To go back to {was}: {by_hand}")
        return f"first run of {v}: {r['why']}; said, and nothing undone"
    lost = losing(was)
    if lost:
        _notice(kit, f"Kit {v} had a bad first run: {r['why']}. It wasn't undone by itself, because {was} would lose sight of {lost}. To go back anyway: {by_hand}")
        return f"first run of {v}: bad, and not undone: {was} would lose sight of {lost}"
    ok, said = back(d["backup"])
    if not ok:
        _notice(kit, f"Kit {v} had a bad first run: {r['why']}. Going back to {was} didn't work ({said}). By hand: {by_hand}")
        return f"first run of {v}: bad, and going back failed: {said}"
    kit_save.as_json(kit / UNDONE, {"version": v, "was": was, "at": dt.datetime.now().isoformat(timespec="seconds"), "why": r["why"]}, 0o600)
    _notice(kit, f"Kit went back to {was}. The first run of {v} was a bad one: {r['why']}. Your records are as they were. {v} stays out until you ask for it.")
    return f"first run of {v}: bad ({r['why']}); {was} is back"


def undone(kit, version):
    """Why VERSION was undone here, or ""."""
    d = _json(pathlib.Path(kit) / UNDONE)
    return f"{d.get('why')} ({str(d.get('at'))[:10]})" if d.get("version") == version else ""
