"""kit_firstrun: the first run after an update, and going back by itself when that run is a bad one (1.9.5).

  note(kit, version, was, backup)     an update went in: what the last run's parts did before it (.install/state/first-run.json)
  look(kit, mode)                     {"state", "new", "why"} for the run that just ended:
      fine      nothing that worked before the update went wrong
      some      one or two parts did. That's said, with how to go back; nothing is done
      bad       three or more did, or a program of Kit's own can't be read at all
      unknown   the run can't be a judge: it left no record of its parts, or the limit, the network, or the sign-in stopped it
  after(kit, mode, back, losing)      the runner's call at the end of a morning or weekly run. A bad one puts the version before back
                                      (BACK is kit-update's own --files-back) and leaves a notice for you; it never does when that
                                      would lose sight of a record (LOSING), or a file has changed since, and says so. Going back
                                      is marked in the record before it starts and the notice is written first; a run that finds
                                      the mark finishes it, once, and then says how to by hand (1.9.7), but not when the version before
                                      would lose sight of a record by now (1.10). While some of the parts that worked before have left
                                      no record since the update, it says what it has seen and keeps watching, for three runs
  forget(kit, backup)                 that update was taken off by hand: nothing waits for its first run
  stay(kit)                           you're keeping the version: a going back that waits for you is dropped
  waiting(kit)                        a line when going back was begun and isn't finished

UPDATE_UNDO is on, ask (only say it), or off. A model run that failed is never blamed on an update: the model isn't Kit's. Only
an update that kept its own copies (kit-update --files) can be undone this way. Standard library only.
"""
import datetime as dt
import pathlib
import re

import kit_read
import kit_save
import kit_day

STATE = ".install/state/first-run.json"
UNDONE = ".install/state/update-undone.json"
NOTICE = ".install/logs/update-notice.txt"
OK, WRONG = {"ok", "empty", "delivered", "none"}, {"failed", "timeout"}
OUTSIDE = {"model", "outlook", "connectors", "delivery", "replay"}      # what these need isn't Kit's: a mail app, a server, a model
MANY = 3


def _json(p):
    return kit_read.json_file(p, {}).data


def _record(kit):
    """(the record of an update waiting for its first run, why it can't be read): a damaged record used to read as none at all, and the
    first run was then never looked at (1.9.7)."""
    r = kit_read.json_file(pathlib.Path(kit) / STATE, {})
    kit_read.note(r, kit)
    return r.data, (r.why if r.unreadable else "")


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


def forget(kit, backup):
    """That update was taken off, so nothing waits for its first run any more (1.10: the wait outlived a rollback by hand)."""
    p = pathlib.Path(kit) / STATE
    if backup and _json(p).get("backup") == backup:
        p.unlink()
        return True
    return False


def stay(kit):
    """You're keeping the version a bad first run was going back from: the going back that waited for you is dropped. Its version, or ""."""
    p = pathlib.Path(kit) / STATE
    d = _json(p)
    if not isinstance(d.get("going_back"), dict):
        return ""
    p.unlink()
    return str(d.get("version") or "")


def _done(kit):
    try:
        (pathlib.Path(kit) / STATE).unlink()
    except FileNotFoundError:                      # going back took it away itself
        pass


def broken(shared):
    """Kit's own programs that aren't Python any more: a half-copied file stops everything that loads it."""
    return unreadable(sorted(pathlib.Path(shared).glob("*.py")) + sorted((pathlib.Path(shared) / "bin").glob("*")))


def unreadable(files):
    """The names of the ones of FILES that are Python programs and can't be read as one."""
    out = []
    for p in map(pathlib.Path, files):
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


MISSING_RUNS = 3          # runs a part that worked before may leave no record in, before Kit says so and stops waiting


def look(kit, mode, date=None):
    kit = pathlib.Path(kit)
    d = _json(kit / STATE)
    if not d:
        return None
    date = date or kit_day.today().isoformat()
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
    # What an earlier run since the update showed counts as seen (1.10): it's the last each part did that's kept, in "seen".
    seen = dict((d.get("seen") or {}).get(mode) or {}, **{n: s for n, s in now.items() if n in before})
    out = {"new": new, "seen": seen, "failing": sorted(n for n, s in seen.items() if s in WRONG and before.get(n) in OK),
           "missing": sorted(n for n, s in before.items() if s in OK and n not in seen and kit_steps.kind(n) != "shell")}     # sections and hooks; a runner's step may not come round every run
    if not new:
        return dict(out, state="fine", why="")
    return dict(out, state="bad" if len(new) >= MANY else "some", why=_worked(new))


def _names(parts_):
    return ", ".join(re.sub(r"^\d+-", "", n) for n in parts_[:6])


def _worked(new):
    return f"{_names(new)} worked before it and {'fail' if len(new) > 1 else 'fails'} now"


def _notice(kit, text):
    kit_save.text(pathlib.Path(kit) / NOTICE, text.rstrip() + "\n", 0o600)


def after(kit, mode, back, losing, how="on", date=None):
    """What was found, in a line for the log; "" when no update is waiting for its first run."""
    kit = pathlib.Path(kit)
    d, damaged = _record(kit)
    if damaged and mode in ("morning", "weekly"):          # an update went in, and what it noted can't be read: say so once, and keep the file
        kept = kit_read.keep(kit / STATE, kit)
        _notice(kit, f"Kit was updated, and its note of what worked before ({STATE}) can't be read: {damaged}. So this first run wasn't compared with "
                "the last one, and nothing was undone. kit-update --first-run shows what Kit knows; kit-update --help has how to go back by hand."
                + (f" The damaged note is kept as {kept.name}." if kept else ""))
        if kept:
            _done(kit)
        return f"first run after an update: the note of it can't be read ({damaged}); said, and nothing undone"
    if not d or mode not in ("morning", "weekly"):
        return ""
    v, was = d.get("version"), d.get("was")
    by_hand = f"kit-update --files-back {d['backup']}" if d.get("backup") else "see kit-update --help"
    if isinstance(d.get("going_back"), dict):          # a run began going back and was cut off before it could say how it ended (1.9.7)
        if how in ("off", "ask"):                      # 1.9.10 (X11): the setting as it is now decides, not as it was when going back began
            if not d["going_back"].get("held"):
                d["going_back"]["held"] = True
                kit_save.as_json(kit / STATE, d, 0o600)
                _notice(kit, f"Kit {v} had a bad first run, and going back to {was} was begun and cut off. UPDATE_UNDO is \"{how}\" now, so Kit hasn't finished it and has changed nothing. "
                        f"To finish it by hand: {by_hand}")
            return f"first run of {v}: going back was cut off, and UPDATE_UNDO is {how} now; said, and nothing changed"
        lost = losing(was)                         # 1.10 (R14): asked again. What you kept since it was cut off counts too
        if lost:
            if d["going_back"].get("lost") != lost:
                d["going_back"]["lost"] = lost
                kit_save.as_json(kit / STATE, d, 0o600)
                _notice(kit, f"Kit {v} had a bad first run, and going back to {was} was begun and cut off. Kit hasn't finished it, because {was} would lose sight of {lost} now. "
                        f"To go back anyway: {by_hand}. To stay on {v}: kit-update --files --apply")
            return f"first run of {v}: going back was cut off, and {was} would lose sight of {lost}; said, and nothing changed"
        return _go_back(kit, d, back, by_hand, str(d["going_back"].get("why") or "its first run was a bad one"))
    if how == "off":
        return ""
    r = look(kit, mode, date)
    if r["state"] == "unknown":
        return f"first run of {v}: can't tell yet ({r['why']}); the next run is looked at"
    failing, missing = r.get("failing") or [], r.get("missing") or []
    act = r["state"] == "bad" and how != "ask" and d.get("backup")
    if missing and not act:      # 1.9.10 (X12): parts that worked before and left no record now aren't parts that still work. 1.10: nor when another part failed
        runs = d.get("missing_runs") if isinstance(d.get("missing_runs"), dict) else {}
        runs[mode] = int(runs.get(mode) or 0) + 1
        said, one = _names(missing), len(missing) == 1
        if runs[mode] < MISSING_RUNS:
            fresh = failing and failing != d.get("told")
            if fresh:
                _notice(kit, f"Kit {v}: since the update, {_worked(failing)}. {len(missing)} more part{'' if one else 's'} that worked before {'has' if one else 'have'} left no record yet ({said}), "
                        f"so Kit keeps watching. To go back to {was}: {by_hand}")
            d.update(missing_runs=runs, seen=dict(d.get("seen") or {}, **{mode: r["seen"]}), told=failing)
            kit_save.as_json(kit / STATE, d, 0o600)
            return (f"first run of {v}: " + (f"{_worked(failing)}, and " if failing else "") + f"can't tell yet ({len(missing)} part{'' if one else 's'} that worked before left no record this time: {said}); "
                    "the next run is looked at")
        _notice(kit, f"Kit {v}: " + (f"since the update, {_worked(failing)}. " if failing else "") + f"{said} ran under {was} and {'has' if one else 'have'} left no record in {MISSING_RUNS} {mode} runs since the update. "
                f"If this version retired {'it' if one else 'them'}, there's nothing to do. If not, to go back to {was}: {by_hand}")
        _done(kit)
        return f"first run of {v}: " + (f"{_worked(failing)}; " if failing else "") + f"{said} left no record in {MISSING_RUNS} runs; said, and nothing undone"
    # What's found is written down before the record of the update goes, so a stop between the two is seen by the next run (1.9.7:
    # the record went first, and a rollback that was cut off left neither a notice nor anything for the next run to find).
    if r["state"] == "fine" and not failing:
        _done(kit)
        return f"first run of {v}: every part that worked before still works"
    if not act:
        why = r["why"] if r["state"] == "bad" or not failing else _worked(failing)
        if not failing or failing != d.get("told"):
            _notice(kit, f"Kit {v}: since the update, {why}. Everything else ran. To go back to {was}: {by_hand}")
        _done(kit)
        return f"first run of {v}: {why}; said, and nothing undone"
    lost = losing(was)
    if lost:
        _notice(kit, f"Kit {v} had a bad first run: {r['why']}. It wasn't undone by itself, because {was} would lose sight of {lost}. To go back anyway: {by_hand}")
        _done(kit)
        return f"first run of {v}: bad, and not undone: {was} would lose sight of {lost}"
    return _go_back(kit, d, back, by_hand, r["why"])


def _go_back(kit, d, back, by_hand, why):
    """Going back, with a mark that outlasts it: the mark and a notice are written first, and both stay until it's known how it ended."""
    v, was = d.get("version"), d.get("was")
    mark = d.get("going_back") if isinstance(d.get("going_back"), dict) else {}
    again = int(mark.get("tries") or 0)
    d["going_back"] = {"at": mark.get("at") or dt.datetime.now().isoformat(timespec="seconds"), "why": why, "tries": again + 1}
    kit_save.as_json(kit / STATE, d, 0o600)
    _notice(kit, f"Kit {v} had a bad first run: {why}. Kit began going back to {was}" + (", a second time, since the first was cut off" if again else "")
            + f". If nothing follows this, it was cut off again: the next run finishes it, or by hand: {by_hand}")
    try:
        ok, said = back(d["backup"])
    except Exception as e:                     # noqa: BLE001 - whatever cut it off, the mark stays and the next run looks
        if again:                              # twice is enough: say how, and stop trying
            _notice(kit, f"Kit {v} had a bad first run: {why}. Going back to {was} was cut off twice ({type(e).__name__}: {e}). Kit {v} may be half in place. By hand: {by_hand}")
            _done(kit)
            return f"first run of {v}: bad, and going back was cut off twice ({type(e).__name__}); said, with how to do it by hand"
        return f"first run of {v}: bad, and going back was cut off ({type(e).__name__}: {e}); the next run finishes it"
    if not ok:
        _notice(kit, f"Kit {v} had a bad first run: {why}. Going back to {was} didn't work ({said}). By hand: {by_hand}")
        _done(kit)
        return f"first run of {v}: bad, and going back failed: {said}"
    kit_save.as_json(kit / UNDONE, {"version": v, "was": was, "at": dt.datetime.now().isoformat(timespec="seconds"), "why": why}, 0o600)
    _notice(kit, f"Kit went back to {was}. The first run of {v} was a bad one: {why}. Your records are as they were. {v} stays out until you ask for it.")
    _done(kit)
    return f"first run of {v}: bad ({why}); {was} is back" + (", at the second try" if again else "")


def waiting(kit):
    """A line when going back was begun and hasn't been finished, for a command that's asked what's waiting; else ""."""
    d = _json(pathlib.Path(kit) / STATE)
    m = d.get("going_back") if isinstance(d.get("going_back"), dict) else None
    if not m:
        return ""
    if m.get("lost"):
        return (f"Kit {d.get('version')} had a bad first run, and going back to {d.get('was')} was begun and cut off. It waits, since {d.get('was')} would lose sight of {m['lost']}. "
                f"To go back anyway: kit-update --files-back {d.get('backup')}. To stay: kit-update --files --apply")
    return (f"Kit {d.get('version')} had a bad first run, and going back to {d.get('was')} was begun at {str(m.get('at'))[:16].replace('T', ' ')} and not finished. "
            f"The next morning or weekly run finishes it, or by hand: kit-update --files-back {d.get('backup')}")


def undone(kit, version):
    """Why VERSION was undone here, or ""."""
    d = _json(pathlib.Path(kit) / UNDONE)
    return f"{d.get('why')} ({str(d.get('at'))[:10]})" if d.get("version") == version else ""
