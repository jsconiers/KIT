"""kit_lanejobs: the wrong model for the job (1.9.11), for `kit-lane jobs`. A job your home model does poorly, by your own trials, can be
sent the other way next time: to another profile in models.json. It moves only when you say so.

  kit-lane jobs [--json]                   your trials of the home model (kit-homelab trial), job by job, and which it did poorly; for
                                           each of those, where it could run instead, or why it's offered nowhere. Changes nothing
  kit-lane jobs move JOB [--to PROFILE]    what moving it would mean: which model, whose, and what goes to it. Changes nothing
  kit-lane jobs move JOB --to PROFILE --yes      move it. In a session only: a scheduled run is refused
  kit-lane jobs back JOB [--yes]           put it back on the home model

Poorly: at least 3 trials of the model that's on the personal lane now, more than half of them marked poor. Trials of another model, or
of work kit-lane has no job for, are listed and settle nothing.

What may go: only `kit-lane run JOB --input FILE`, for personal content, from a file you name. Kit's confidential folders are refused
there as before, and a file in any other folder that's closed to chats and texts stays on the home model. Text typed or piped in stays on the home model, since Kit can't tell what file it came from, and so does what Kit's own
desks ask of the home model. Work content is never moved. A profile that may not take personal content of this data class
(LANE_PERSONAL_CLASS, the provider's audience and max_data_class, the organization's cap), or that is the work lane's, is never offered.
All of that is asked again each time the job runs, and a profile that has changed since your yes is refused until you say so again:
nothing goes to another model in its place.

What you moved is kept in .install/state/lane-jobs.json. When that can't be read, a job that might have been moved is refused, and never
taken for one that wasn't.

  moved(job, kit)            the record of a job you moved, or None
  for_file(job, file, kit)   (that record, "") for a file it covers, or (None, why the file stays on the home model)
  chosen(kl, cfg, rec)       where it goes now, or kit_lane.Refused
  trials(kl, cfg, kit)       {"model", "jobs": {job: {...}}, "others": [...], "elsewhere": [...]}
Standard library and Kit's own parts only.
"""
import json
import pathlib

import kit_day
import kit_ledger

USAGE = "kit-lane jobs [--json] | jobs move JOB [--to PROFILE] [--yes] | jobs back JOB [--yes]"
DESK = "kit-lane"
LEAST = 3
KEPT = ("provider", "model", "base_url")                  # what your yes was for


def path(kit):
    return pathlib.Path(kit) / ".install" / "state" / "lane-jobs.json"


def load(kit, write=False):
    d = kit_ledger.load(path(kit), {"jobs": {}}, desk=DESK, for_update=write)
    if not isinstance(d.get("jobs"), dict) or not all(isinstance(r, dict) and r.get("to") for r in d["jobs"].values()):
        raise kit_ledger.LedgerError(f"{DESK}: .install/state/lane-jobs.json isn't the shape Kit writes, so it can't be told which jobs you moved. Nothing was changed. Fix the file, then run this again.", path=path(kit))
    return d


def moved(job, kit):
    return load(kit)["jobs"].get(job)


def for_file(job, file, kit):
    """(the record, or None, for a job on this file; why it stays on the home model though the job was moved, or "")."""
    import kit_closed
    rec = moved(job, kit)
    shut = kit_closed.folder_of(pathlib.Path(file).expanduser(), "text", kit) if rec else ""
    if shut:
        return None, f"you moved {job}, but this file is in Kit's {shut}/ folder, which is closed to chats and texts, so it stays on the home model"
    return rec, ""


def _what(cfg, ch):
    return {"provider": ch["provider_name"], "model": ch["model"], "base_url": str(ch["provider"].get("base_url") or "").rstrip("/")}


def target(kl, cfg, name):
    """The profile NAME as somewhere a personal job may go, or kit_lane.Refused with why not."""
    if name == kl.lanes(cfg).get("personal"):
        raise kl.Refused(f"{name!r} is the home model's own profile")
    ch = kl.choose(cfg, "personal", "moved", profile=name)
    import kit_models
    work = kit_models.profiles(cfg).get(kl.lanes(cfg).get("work")) or {}
    prov = (cfg.get("providers") or {}).get(work.get("provider")) or {}
    base = str(prov.get("base_url") or "").rstrip("/")
    if work and (work.get("provider") == ch["provider_name"] or base and base == _what(cfg, ch)["base_url"]):
        raise kl.Refused(f"{name!r} is on the work lane's provider, and personal content never goes there")
    return ch


def chosen(kl, cfg, rec):
    ch = target(kl, cfg, rec["to"])
    now = _what(cfg, ch)
    if any(now[k] != rec.get(k) for k in KEPT):
        raise kl.Refused(f"you moved this job to {rec['to']!r} when that was {rec.get('model')} on {rec.get('provider')}, and models.json says something else now")
    return ch


def _same(said, prof, name):
    """Whether a model as you wrote it in a trial is the one on the lane: its name, the profile's, or the name after its maker's."""
    clean = lambda s: str(s or "").strip().lower().split("/")[-1].replace(":latest", "")  # noqa: E731
    return bool(clean(said)) and clean(said) in (clean(prof.get("model")), clean(name))


def _day(s):
    import datetime as dt
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def trials(kl, cfg, kit):
    import kit_models
    name = kl.lanes(cfg).get("personal")
    prof = kit_models.profiles(cfg).get(name) or {}
    got = kit_ledger.load(pathlib.Path(kit) / "homelab" / "lab.json", {}, desk=DESK).get("trials") or []
    out = {"profile": name, "model": prof.get("model"), "jobs": {}, "others": {}, "elsewhere": {}, "unread": 0, "kept": len(got) if isinstance(got, list) else 0}
    for r in got if isinstance(got, list) else []:
        if not isinstance(r, dict) or r.get("mark") not in ("good", "ok", "poor") or not r.get("job") or not r.get("model"):
            out["unread"] += 1
            continue
        job = str(r["job"]).strip().lower()
        if job not in kl.JOBS:
            out["elsewhere"][job] = out["elsewhere"].get(job, 0) + 1
        elif not _same(r["model"], prof, name):
            t = out["others"].setdefault((job, str(r["model"])), {"good": 0, "ok": 0, "poor": 0})
            t[r["mark"]] += 1
        else:
            t = out["jobs"].setdefault(job, {"good": 0, "ok": 0, "poor": 0, "last": None, "note": ""})
            t[r["mark"]] += 1
            on = _day(r.get("on"))
            if on and (t["last"] is None or on >= t["last"]):
                t["last"], t["note"] = on, str(r.get("note") or "") or t["note"]
    for t in out["jobs"].values():
        t["of"] = t["good"] + t["ok"] + t["poor"]
        t["poorly"] = t["of"] >= LEAST and t["poor"] * 2 > t["of"]
    return out


def _tally(t):
    return ", ".join(f"{t[k]} {k}" for k in ("good", "ok", "poor") if t[k])


def _other_way(kl, cfg):
    """The profile a personal job would go to if you name none: the one the lane's savings are set against."""
    return kl.lanes(cfg).get("compare") or cfg.get("default_profile")


def offer(kl, cfg, to=None):
    """(what may be offered, "") or (None, why nothing is)."""
    to = to or _other_way(kl, cfg)
    if not to:
        return None, "models.json names no other profile (its \"compare\" lane, or default_profile)"
    try:
        return target(kl, cfg, to), ""
    except kl.Refused as e:
        return None, str(e)


def _means(ch):
    return (f"What goes there: the whole text of each personal file you name to this job, up to {ch['data_class']}, to {ch['model']} on {ch['provider_name']}"
            + (", which bills for it." if ch["prices"] or ch["provider"].get("kind") in ("anthropic", "openai") else "."))


def _show(kl, cfg, kit, as_json, desk, kd):
    t, d = trials(kl, cfg, kit), load(kit)["jobs"]
    ch, why = offer(kl, cfg)
    if as_json:
        print(json.dumps({"home_model": t["model"], "jobs": {j: dict(x, last=x["last"].isoformat() if x["last"] else None) for j, x in sorted(t["jobs"].items())},
                          "offer": ch["profile"] if ch else None, "why_no_offer": why, "moved": d, "other_models": [{"job": j, "model": m, **x} for (j, m), x in sorted(t["others"].items())],
                          "not_lane_jobs": t["elsewhere"], "unreadable_trials": t["unread"]}, indent=1))
        return 0
    for job, r in sorted(d.items()):
        on = _day(r.get("on"))
        print(f"{job}: moved by you to {r['to']} ({r.get('model')})" + (f" on {kd.fmt(on)}" if on else "") + f". To put it back: kit-lane jobs back {job} --yes")
        try:
            chosen(kl, cfg, r)
        except kl.Refused as e:
            print(f"    It's refused there now: {e}. Nothing is sent until you move it again or put it back.")
        if t["model"] and r.get("from") and r["from"] != t["model"]:
            print(f"    The home model was {r['from']} then, and is {t['model']} now: your trials were of the old one.")
    if not t["model"]:
        print("There's no home model to judge: models.json has no personal lane.")
        return 0
    if not t["jobs"]:
        print(f"No trials of the home model ({t['model']}) at a job kit-lane does ({', '.join(sorted(kl.JOBS))}). After you try one: kit-homelab trial {t['model']} summarize good|ok|poor --note \"what it got wrong\"")
    else:
        print(f"The home model ({t['model']}), by your own trials:")
    for job, x in sorted(t["jobs"].items()):
        print(f"  {job}: {desk.plural(x['of'], 'trial')} ({_tally(x)})" + (f", last {kd.fmt(x['last'])}" if x["last"] else "") + (f": {x['note']}" if x["note"] else ""))
        if job in d:
            continue
        if not x["poorly"]:
            print("    " + (f"Too few to go by (it takes {LEAST})." if x["of"] < LEAST else "It stays where it is."))
        elif ch:
            print(f"    Poor more often than not. It could run on {ch['profile']} ({ch['model']}) instead: kit-lane jobs move {job} --to {ch['profile']}")
        else:
            print(f"    Poor more often than not, and it's offered nowhere else: {why}.")
    if t["others"]:
        print("Trials of other models, which settle nothing here: " + "; ".join(f"{m} at {j} ({_tally(x)})" for (j, m), x in sorted(t["others"].items())) + ".")
    if t["elsewhere"]:
        print("Trials of work kit-lane has no job for: " + ", ".join(f"{j} ({n})" for j, n in sorted(t["elsewhere"].items())) + ".")
    if t["unread"]:
        print(f"{desk.plural(t['unread'], 'trial')} in homelab/lab.json couldn't be read, and {'is' if t['unread'] == 1 else 'are'} not counted.")
    print("Nothing was changed. A job moves only on your --yes.")
    return 0


def cmd(kl, argv):
    import kit_amounts
    import kit_daily as kd
    import kit_desk as desk
    import kit_undo
    argv, kit = list(argv), kl.KIT
    as_json, yes, to = desk.flag(argv, "--json"), desk.flag(argv, "--yes"), desk.opt(argv, "--to")
    sub = argv.pop(0) if argv and argv[0] in ("move", "back") else ""
    if yes and kit_amounts.unattended():
        raise desk.Fail("a scheduled run doesn't change where a job runs: ask in a session")
    if not sub:
        if yes or to:
            raise desk.Fail(f"which job? {USAGE}")
        desk.done(argv, USAGE)
        kit_undo.none("it only reads")
        return _show(kl, kl.config(), kit, as_json, desk, kd)
    if len(argv) != 1 or as_json or sub == "back" and to:
        raise desk.Fail(USAGE)
    job = argv[0].strip().lower()
    if job not in kl.JOBS:
        raise desk.Fail(f"no job {job!r} to move: {', '.join(sorted(kl.JOBS))}" + (". transcribe has a lane of its own" if job == "transcribe" else ""))
    d = load(kit, write=yes)
    was = d["jobs"].get(job)
    if sub == "back":
        if not was:
            raise desk.Fail(f"{job} hasn't been moved: it runs on the home model")
        if not yes:
            print(f"{job} would go back from {was['to']} ({was.get('model')}) to the home model. Nothing was changed. Add --yes to do it.")
            return 0
        del d["jobs"][job]
        kit_ledger.save(path(kit), d, desk=DESK)
        print(f"{job} is back on the home model.")
        return 0
    if yes and not to:
        raise desk.Fail(f"say where, so your yes is for that model and no other: kit-lane jobs move {job} --to PROFILE --yes")
    cfg = kl.config()
    t = trials(kl, cfg, kit)
    x = t["jobs"].get(job)
    if not t["model"]:
        raise desk.Fail("models.json has no personal lane, so there's no home model to move it from")
    if not x or not x["poorly"]:
        raise desk.Fail(f"your trials don't say {t['model']} does {job} poorly: " + (f"{desk.plural(x['of'], 'trial')} ({_tally(x)})" if x else "none is kept") + f". It takes {LEAST} or more, with more than half of them poor. Nothing was changed")
    ch, why = offer(kl, cfg, to)
    if not ch:
        raise desk.Fail(f"{job} isn't offered there: {why}. Nothing was changed")
    if was and was["to"] == ch["profile"] and all(_what(cfg, ch)[k] == was.get(k) for k in KEPT):
        raise desk.Fail(f"{job} runs on {ch['profile']} already. To put it back: kit-lane jobs back {job} --yes")
    print(f"{job}: {t['model']} was poor in {x['poor']} of {desk.plural(x['of'], 'trial')}. {'Moving' if yes else 'It would move'} to {ch['profile']}.")
    print(_means(ch))
    print("What doesn't: work content, anything in a folder Kit keeps closed to chats and texts, and anything typed or piped in.")
    if not yes:
        print(f"Nothing was changed. To do it: kit-lane jobs move {job} --to {ch['profile']} --yes")
        return 0
    d["jobs"][job] = {"to": ch["profile"], **_what(cfg, ch), "from": t["model"], "on": kit_day.today().isoformat(), "poor": x["poor"], "of": x["of"]}
    kit_ledger.save(path(kit), d, desk=DESK)
    print(f"Moved. To put it back: kit-lane jobs back {job} --yes")
    return 0
