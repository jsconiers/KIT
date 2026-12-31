"""kit_missed: a scheduled run that never started today, and one run's life from due to done (1.9.5), for kit-tasks missed and life.

  missed(kit, now)          [{"mode", "id", "due", "until", "late"}]: runs due today that nothing shows ever began: no start line, no
                            skip, no done mark, none going. The Mac was off, or nobody was signed in. launchd itself starts one the Mac
                            only slept through
  cut_off(kit, now)         the same of today's runs that began and were cut off (1.10): a start line, no end, the run's program gone, and nothing
                            sent. One you stopped isn't one, nor is one a later try was skipped after. The end-of-day wrap is never said to be:
                            it takes no lock, so nothing tells a slow one from a stopped one
  come_back(kit, now)       the to-do sync's call, every 15 minutes: one that was missing ten minutes ago too, and is still of use, is
                            started, once a day. A start that fails is tried again, three times in all and ten minutes apart, while
                            the run is still of use (1.9.7). A run that was cut off is started again the same way, within the same tries: a run
                            is started like this once a day, whichever it was, and it goes by the budget like any other. RUN_MISSED="off" stops this
  life(kit, mode, day)      {"due", "started", "waited", "steps", "ended", "sent", "said"}: when each thing happened, so a slow run
                            isn't taken for one that never ran

  useful(kit)               ({mode: until when it's of use}, [the entries of RUN_USEFUL that can't be used, each named])

A run is of use until: RUN_USEFUL, "morning=15:00 open=11:45", over what's below. Times come from the schedule on this computer and
the runs' own log (kit_attempts). Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess

import kit_attempts
import kit_runconfig
import kit_runs
import kit_save
import kit_schedule

UNTIL = {"morning": "15:00", "weekly": "23:00", "open": "11:45", "worklist": "16:00", "eod": "23:30", "journal": "23:30"}
OTHER = "21:00"                      # a run of your own
STATE = ".install/state/missed-runs.json"


setting = kit_runconfig.of                 # (kit, key, default): Kit's one reader of its settings (1.9.7)


def _a_run(kit, mode):
    return mode in UNTIL or bool(re.fullmatch(r"[a-z][a-z0-9-]*", mode)) and (pathlib.Path(kit) / f".install/prompts/prompt-{mode}.md").is_file()


def useful(kit):
    """({mode: "HH:MM"}, [what's wrong with an entry of RUN_USEFUL]). Each entry is read apart (1.9.12): one that isn't a run and a time of
    day is named and left out, and that run keeps its usual time. 09:75 used to stop the check for every run."""
    out, wrong = dict(UNTIL), []
    for word in re.sub(r"\s*=\s*", "=", setting(kit, "RUN_USEFUL")).replace(",", " ").replace(";", " ").split():
        m = re.fullmatch(r"([^=]+)=(\d{1,2}):(\d{2})", word)
        if m and _a_run(kit, m.group(1)) and int(m.group(2)) < 24 and int(m.group(3)) < 60:
            out[m.group(1)] = f"{m.group(2)}:{m.group(3)}"
            continue
        mode = word.split("=")[0]
        wrong.append(f"RUN_USEFUL: '{word}' " + (f"isn't a time of day, so the {mode} run keeps {out.get(mode, OTHER)}" if _a_run(kit, mode)
                                                 else "isn't one of Kit's runs and a time (like morning=15:00), so it's left out"))
    return out, wrong


def until(kit):
    return useful(kit)[0]


def runs(kit, jobs=None):
    """The schedule's jobs that are runs of Kit's: [(mode, job)]."""
    out = []
    for j in kit_schedule.jobs() if jobs is None else jobs:
        mode = re.sub(r"^.*\bkit\.", "", j["id"])
        if _a_run(kit, mode):
            out.append((mode, j))
    return out


def _at(day, clock):
    h, m = clock.split(":")
    return dt.datetime.combine(day, dt.time(min(int(h), 23), int(m)))


def done(kit, mode, day):
    return (pathlib.Path(kit) / ".install/logs" / (f"{day.isoformat()}.done" if mode == "morning" else f"{day.isoformat()}.{mode}.done")).exists()


def missed(kit, now, jobs=None):
    kit = pathlib.Path(kit)
    if (kit / ".install/PAUSED").exists():
        return []
    skip, stop, out = setting(kit, "SKIP_DAYS").split(), until(kit), []
    locks = kit_runs.going(kit)
    going = {r.mode for r in locks if r.state == "going"}
    unsure = {r.mode: r.why for r in locks if r.state != "going"}        # a lock that may be an old one: the run is said, with what's in its way (1.9.7)
    for mode, j in runs(kit, jobs):
        if mode != "weekly" and str(now.isoweekday()) in skip or mode == "eod" and setting(kit, "EOD", "on") == "off":
            continue
        due = [_at(now.date(), t["at"]) for t in j["times"] if now.isoweekday() in t["days"]]
        due = [d for d in due if d <= now - dt.timedelta(minutes=5)]
        if not due or done(kit, mode, now.date()) or mode in going:
            continue
        if any(not re.match(r"\S+: (?:asleep for|the legal holds)", t) for t in kit_attempts.said(kit, now.date(), mode)):      # those two come before it begins (1.10)
            continue                                                  # it began, or was skipped with a reason. A test run is neither (1.10)
        try:
            if j.get("path") and pathlib.Path(j["path"]).stat().st_mtime > max(due).timestamp():
                continue                                              # put on the schedule after it was due
        except OSError:
            continue
        end = _at(now.date(), stop.get(mode, OTHER))
        out.append({"mode": mode, "id": j["id"], "due": max(due), "until": end, "late": now > end, "held": unsure.get(mode, "")})
    return sorted(out, key=lambda x: x["due"])


def _sending(kit, mode, since):
    """Whether MODE's text had begun to go since SINCE: deliver.py keeps the job before anything is sent, and the receipt after."""
    for f in (f"briefs/unsent-{mode}.job.json", f".install/logs/delivery-{mode}.json", f".install/logs/.sending-{mode}"):
        try:
            if (pathlib.Path(kit) / f).stat().st_mtime >= since.timestamp() - 1:
                return True
        except OSError:
            continue
    return False


def cut_off(kit, now, jobs=None):
    kit, day, stop, out = pathlib.Path(kit), now.date(), until(kit), []
    if (kit / ".install/PAUSED").exists():
        return []
    held = {r.mode for r in kit_runs.going(kit)}                      # going, or that can't be told: left alone
    for mode, j in runs(kit, jobs):
        if mode == "eod" or mode in held or done(kit, mode, day) or any(r["mode"] == mode for r in out):
            continue
        tries = [a for a in kit_attempts.attempts(kit, day, mode) if not a["test"]]
        a = tries[-1] if tries else None
        if not a or a["end"] or any(t["end"] and t["outcome"] == "ok" for t in tries) or _sending(kit, mode, dt.datetime(*a["start"].timetuple()[:6])):
            continue
        if any(w and re.match(rf"{re.escape(mode)} run (?:stopped|skipped)", t) for w, t in kit_attempts.lines(kit, day)[a["at"][1]:]):
            continue
        end = _at(day, stop.get(mode, OTHER))
        out.append({"mode": mode, "id": j["id"], "due": dt.datetime(*a["start"].timetuple()[:6]), "until": end, "late": now > end, "held": "", "cut": True})
    return sorted(out, key=lambda x: x["due"])


def start(run):
    if os.name == "nt":
        cmd = ["schtasks", "/run", "/tn", run["id"]]
    else:
        cmd = [os.environ.get("KIT_LAUNCHCTL", "/bin/launchctl"), "kickstart", f"gui/{os.getuid()}/{run['id']}"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, errors="replace")
        return r.returncode == 0, (r.stderr or r.stdout).strip()[:120]
    except (OSError, subprocess.SubprocessError) as e:
        return False, type(e).__name__


TRIES, WAIT = 3, 600                 # a start that fails is tried again, this many times in all, this long apart (1.9.7)


def tries(kit, mode, day):
    """[{"n", "at", "ok", "why"}] of today's starts of a missed run. OK is None for one that was cut off before it could say."""
    logs, out = pathlib.Path(kit) / ".install/logs", []
    old = logs / f"{day.isoformat()}.{mode}.catchup"
    if old.exists():                                       # 1.9.5 and 1.9.6 left an empty mark, once a day
        out.append({"n": 0, "at": dt.datetime.fromtimestamp(old.stat().st_mtime), "ok": True, "why": ""})
    for n in range(1, TRIES + 1):
        p = logs / f"{day.isoformat()}.{mode}.catchup.{n}"
        try:
            text, when = p.read_text(encoding="utf-8"), dt.datetime.fromtimestamp(p.stat().st_mtime)
        except OSError:
            continue
        try:
            row = json.loads(text)
            out.append({"n": n, "at": dt.datetime.fromisoformat(row["at"]).replace(tzinfo=None), "ok": row.get("ok") is True, "why": str(row.get("why", ""))[:120]})
        except (ValueError, KeyError, TypeError):
            out.append({"n": n, "at": when, "ok": None, "why": "it was cut off"})
    return out


def may_try(kit, mode, day, now):
    """(the number of the next try or 0, why not)."""
    rows = tries(kit, mode, day)
    if any(r["ok"] for r in rows):
        return 0, f"the {mode} run was started this way once today already"
    if len(rows) >= TRIES:
        return 0, f"the {mode} run was tried {len(rows)} times today and couldn't be started ({rows[-1]['why'] or 'no reason was given'})"
    if rows and 0 <= (now - rows[-1]["at"]).total_seconds() < WAIT:          # a last try still to come is a clock put back since (1.10): it's due
        return 0, f"the {mode} run was tried at {rows[-1]['at']:%H:%M} and couldn't be started; the next try is after {rows[-1]['at'] + dt.timedelta(seconds=WAIT):%H:%M}"
    return len(rows) + 1, ""


def claim(kit, mode, day, now=None):
    """The number of this try, taken so that no other program makes the same one, or 0 when there's none to make: a run is started this
    way once a day, and a start that fails is tried again TRIES times in all, WAIT apart. Kit used to mark the day as used before it
    started the run, so one failed start was the only one."""
    n, _why = may_try(kit, mode, day, now or dt.datetime.now())
    if not n:
        return 0
    p = pathlib.Path(kit) / ".install/logs" / f"{day.isoformat()}.{mode}.catchup.{n}"
    try:
        os.close(os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        return n
    except OSError:
        return 0


def tried(kit, mode, day, n, now, ok, why):
    """What came of try N, kept beside the runs' logs."""
    p = pathlib.Path(kit) / ".install/logs" / f"{day.isoformat()}.{mode}.catchup.{n}"
    kit_save.text(p, json.dumps({"at": now.isoformat(timespec="seconds"), "ok": bool(ok), "why": (why or "")[:120]}) + "\n", 0o600)


def _first_seen(saved, now):
    """The time a missing run was first seen, as saved, or None when that isn't one: 1.10, since a value that couldn't be read was kept as
    it was, and the run was never started; a number there stopped the check for every run."""
    try:
        at = dt.datetime.fromisoformat(saved)
        at = at.astimezone().replace(tzinfo=None) if at.tzinfo else at
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return at if at <= now else None


def come_back(kit, now=None, jobs=None):
    now, kit = now or dt.datetime.now(), pathlib.Path(kit)
    if setting(kit, "RUN_MISSED", "on") == "off":
        return ""
    rows, wrong = sorted((r for r in missed(kit, now, jobs) + cut_off(kit, now, jobs) if not r["late"]), key=lambda r: r["due"]), "; ".join(useful(kit)[1])
    p = kit / STATE
    try:
        seen = json.loads(p.read_text(encoding="utf-8"))
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    fresh, waiting = {"RUN_USEFUL": wrong} if wrong else {}, []
    note = wrong if wrong != seen.get("RUN_USEFUL", "") else ""           # said once, not at every look
    odd = []
    for r in rows:
        key = f"{r['mode']} {now.date().isoformat()}"
        at = _first_seen(seen.get(key), now)
        if at is None and key in seen:
            odd.append(r["mode"])
        fresh[key] = (at or now).isoformat(timespec="seconds")
        if at and now - at >= dt.timedelta(minutes=10):
            waiting.append(r)
    if odd:                                               # said once: a time that can be read is in its place from here on
        note = "; ".join(x for x in (note, f"{STATE}: the time the {' and '.join(odd)} run was first missed couldn't be read, so the ten minutes are counted from now") if x)
    if fresh != seen:
        kit_save.as_json(p, fresh, 0o600)
    # 1.9.10 (X13): the first that can be started, in the order they were due, and one at a time. Only the earliest was looked at, so
    # a morning run that had used up its tries kept the open run, still worth having, from ever being tried.
    ready = n = None
    for r in waiting:
        if kit_runs.in_the_way(kit, r["mode"]):
            continue
        n = claim(kit, r["mode"], now.date(), now)
        if n:
            ready = r
            break
    if not ready:
        return note
    ok, why = start(ready)
    tried(kit, ready["mode"], now.date(), n, now, ok, why)
    line = f"{ready['mode']} run: " + (f"began at {ready['due']:%H:%M} and was cut off; " if ready.get("cut") else f"due at {ready['due']:%H:%M} and never began; ") + ("started now" if ok else f"it couldn't be started ({why})") + (f", try {n} of {TRIES}" if n > 1 or not ok else "")
    with open(kit / ".install/logs/catchup.log", "a", encoding="utf-8") as f:
        f.write(f"{now:%Y-%m-%d %H:%M} {line}\n")
    return "; ".join(x for x in (note, line) if x)


def life(kit, mode, day, jobs=None):
    kit = pathlib.Path(kit)
    out = {"mode": mode, "day": day, "asleep": 0, "due": None, "started": None, "waited": 0.0, "held": "", "steps": [], "ended": None, "sent": "", "said": ""}
    for m, j in runs(kit, jobs):
        due = [_at(day, t["at"]) for t in j["times"] if day.isoweekday() in t["days"]] if m == mode else []
        if due:
            out["due"] = min(due)
    tries = kit_attempts.attempts(kit, day, mode)
    a = ([t for t in tries if not t["test"]] or tries or [None])[-1]     # the last time it began; a test run only when there's no other
    if a:
        out.update(asleep=a["asleep"][1], started=a["start"], ended=a["end"], waited=a["waited"], held=a["held"], steps=a["steps"], said=f"exit {a['rc']}" if a["rc"] else "")
    else:
        out.update(said=kit_attempts.skipped(kit, day, mode), steps=kit_attempts.steps(kit, day, mode))
    for _at_, step, status, _detail in out["steps"]:
        if step == "delivery":
            out["sent"] = status
    if not out["sent"] and done(kit, mode, day):
        out["sent"] = "done"
    return out


def told(x, now):
    """LIFE in lines."""
    head = f"The {x['mode']} run of {x['day']:%a %d-%b-%Y}"
    lines = []
    if not x["started"]:
        if x["said"]:
            return [f"{head}: {x['said']}."]
        if x["due"] and x["due"] > now:
            return [f"{head} is due at {x['due']:%H:%M}."]
        return [f"{head} never began" + (f". It was due at {x['due']:%H:%M}" if x["due"] else "; it wasn't on that day's schedule") + "."]
    late = (x["started"] - x["due"]).total_seconds() / 60 if x["due"] else 0
    if x["due"]:
        lines.append(f"  {x['due']:%H:%M}  due")
    if x["waited"] >= 1:
        lines.append(f"  {x['started'] - dt.timedelta(minutes=x['waited']):%H:%M}  waited {x['waited']:.0f} min for {x['held']}")
    lines.append(f"  {x['started']:%H:%M}  began" + (f", {late:.0f} min after it was due" if late >= 5 else ""))
    last, longest = x["started"], (0, "")
    for at, step, status, detail in x["steps"]:
        gone = kit_attempts.apart(last, at) / 60
        longest = max(longest, (gone, step))
        lines.append(f"  {at:%H:%M}  {step}: {status}" + (f" ({detail[:100]})" if detail and status not in ("ok", "delivered") else "") + (f", {gone:.0f} min" if gone >= 1 else ""))
        last = max(last, at)
    end = x["ended"]
    if end:
        lines.append(f"  {end:%H:%M}  ended" + (f" ({x['said']})" if x["said"] else ""))
    total = kit_attempts.apart(x["started"], end or last) / 60
    say = f"{head}: {'took' if end else 'has gone for' if x['day'] == now.date() else 'left no end, and went at least'} {(total if end or x['day'] != now.date() else kit_attempts.apart(x['started'], now) / 60):.0f} min"
    if x.get("asleep"):                     # said apart (1.10), and then no step is said to have taken the time
        say = say.replace(f"{total:.0f} min", f"{max(0, total - x['asleep'] / 60):.0f} min at work", 1) + f", and the computer was asleep for {x['asleep'] / 60:.0f} min more"
    elif longest[0] >= 2:
        say += f", {longest[0]:.0f} of them on {longest[1]}"
    return [say + "."] + lines
