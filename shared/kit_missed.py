"""kit_missed: a scheduled run that never started today, and one run's life from due to done (1.9.5), for kit-tasks missed and life.

  missed(kit, now)          [{"mode", "id", "due", "until", "late"}]: runs due today that nothing shows ever began: no start line, no
                            skip, no done mark, none going. The Mac was off, or nobody was signed in. launchd itself starts one the Mac
                            only slept through
  come_back(kit, now)       the to-do sync's call, every 15 minutes: one that was missing ten minutes ago too, and is still of use, is
                            started, once a day. A start that fails is tried again, three times in all and ten minutes apart, while
                            the run is still of use (1.9.7). RUN_MISSED="off" stops this
  life(kit, mode, day)      {"due", "started", "waited", "steps", "ended", "sent", "said"}: when each thing happened, so a slow run
                            isn't taken for one that never ran

A run is of use until: RUN_USEFUL, "morning=15:00 open=11:45", over what's below. Times come from the schedule on this computer and
the runs' own log. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess

import kit_runconfig
import kit_runs
import kit_save
import kit_schedule

UNTIL = {"morning": "15:00", "weekly": "23:00", "open": "11:45", "worklist": "16:00", "eod": "23:30", "journal": "23:30"}
STATE = ".install/state/missed-runs.json"
STAMP = re.compile(r"^== \w{3} (\w{3}) +(\d+) (\d\d:\d\d:\d\d) \S+ (\d{4}) (.*)$")


setting = kit_runconfig.of                 # (kit, key, default): Kit's one reader of its settings (1.9.7)


def until(kit):
    out = dict(UNTIL)
    out.update({k: v for k, v in re.findall(r"([a-z][a-z0-9-]*)=(\d{1,2}:\d{2})", setting(kit, "RUN_USEFUL"))})
    return out


def runs(kit, jobs=None):
    """The schedule's jobs that are runs of Kit's: [(mode, job)]."""
    out = []
    for j in kit_schedule.jobs() if jobs is None else jobs:
        mode = re.sub(r"^.*\bkit\.", "", j["id"])
        if mode in UNTIL or re.fullmatch(r"[a-z][a-z0-9-]*", mode) and (pathlib.Path(kit) / f".install/prompts/prompt-{mode}.md").is_file():
            out.append((mode, j))
    return out


def log_lines(kit, day):
    """[(when, what)] of a day's log: the lines that carry a time."""
    try:
        text = (pathlib.Path(kit) / f".install/logs/{day.isoformat()}.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for ln in text.splitlines():
        m = STAMP.match(ln)
        if m:
            try:
                out.append((dt.datetime.strptime(" ".join(m.group(i) for i in (1, 2, 4, 3)), "%b %d %Y %H:%M:%S"), m.group(5)))
            except ValueError:
                continue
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
    said = [w for _t, w in log_lines(kit, now.date())]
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
        if any(re.match(rf"(?:start )?{re.escape(mode)}\b", w) for w in said):
            continue                                                  # it began, or was skipped with a reason
        try:
            if j.get("path") and pathlib.Path(j["path"]).stat().st_mtime > max(due).timestamp():
                continue                                              # put on the schedule after it was due
        except OSError:
            continue
        end = _at(now.date(), stop.get(mode, "21:00"))
        out.append({"mode": mode, "id": j["id"], "due": max(due), "until": end, "late": now > end, "held": unsure.get(mode, "")})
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
            out.append({"n": n, "at": dt.datetime.fromisoformat(row["at"]), "ok": row.get("ok") is True, "why": str(row.get("why", ""))[:120]})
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
    if rows and (now - rows[-1]["at"]).total_seconds() < WAIT:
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


def come_back(kit, now=None, jobs=None):
    now, kit = now or dt.datetime.now(), pathlib.Path(kit)
    if setting(kit, "RUN_MISSED", "on") == "off":
        return ""
    rows = [r for r in missed(kit, now, jobs) if not r["late"]]
    p = kit / STATE
    try:
        seen = json.loads(p.read_text(encoding="utf-8"))
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    fresh, waiting = {}, []
    for r in rows:
        key = f"{r['mode']} {now.date().isoformat()}"
        fresh[key] = seen.get(key) or now.isoformat(timespec="seconds")
        try:
            waited = now - dt.datetime.fromisoformat(fresh[key]) >= dt.timedelta(minutes=10)
        except ValueError:
            waited = False
        if waited:
            waiting.append(r)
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
        return ""
    ok, why = start(ready)
    tried(kit, ready["mode"], now.date(), n, now, ok, why)
    line = f"{ready['mode']} run: due at {ready['due']:%H:%M} and never began; " + ("started now" if ok else f"it couldn't be started ({why})") + (f", try {n} of {TRIES}" if n > 1 or not ok else "")
    with open(kit / ".install/logs/catchup.log", "a", encoding="utf-8") as f:
        f.write(f"{now:%Y-%m-%d %H:%M} {line}\n")
    return line


def life(kit, mode, day, jobs=None):
    kit = pathlib.Path(kit)
    out = {"mode": mode, "day": day, "due": None, "started": None, "waited": 0.0, "held": "", "steps": [], "ended": None, "sent": "", "said": ""}
    for m, j in runs(kit, jobs):
        due = [_at(day, t["at"]) for t in j["times"] if day.isoweekday() in t["days"]] if m == mode else []
        if due:
            out["due"] = min(due)
    began = None
    for at, w in log_lines(kit, day):
        if re.match(rf"{re.escape(mode)}: waiting for another run", w):
            began, out["held"] = at, (re.search(r"\(([^)]*)\)", w) or [None, "another run"])[1]
        elif re.match(rf"start {re.escape(mode)}\b", w):
            out["started"], out["ended"] = at, None
            if began:
                out["waited"], began = (at - began).total_seconds() / 60, None
        elif re.match(rf"end {re.escape(mode)}\b", w):
            out["ended"] = at
            m = re.search(r"rc=(\d+)", w)
            out["said"] = "" if not m or m.group(1) == "0" else f"exit {m.group(1)}"
        elif re.match(rf"{re.escape(mode)} run (?:skipped|stopped)", w):
            out["said"] = re.sub(rf"^{re.escape(mode)} run ", "", w)[:200]
    f = kit / ".install/logs/steps" / f"{day.isoformat()}-{mode}.jsonl"
    try:
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    except (OSError, ValueError):
        rows = []
    for r in rows:
        if isinstance(r, dict) and r.get("step"):
            try:
                at = dt.datetime.fromisoformat(str(r.get("ts")))
            except ValueError:
                continue
            out["steps"].append((at, r["step"], r.get("status", ""), r.get("detail", "")))
            if r["step"] == "delivery":
                out["sent"] = r.get("status", "")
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
        gone = (at - last).total_seconds() / 60
        longest = max(longest, (gone, step))
        lines.append(f"  {at:%H:%M}  {step}: {status}" + (f" ({detail[:100]})" if detail and status not in ("ok", "delivered") else "") + (f", {gone:.0f} min" if gone >= 1 else ""))
        last = max(last, at)
    end = x["ended"]
    if end:
        lines.append(f"  {end:%H:%M}  ended" + (f" ({x['said']})" if x["said"] else ""))
    total = ((end or last) - x["started"]).total_seconds() / 60
    say = f"{head}: {'took' if end else 'has gone for' if x['day'] == now.date() else 'left no end, and went at least'} {(total if end or x['day'] != now.date() else (now - x['started']).total_seconds() / 60):.0f} min"
    if longest[0] >= 2:
        say += f", {longest[0]:.0f} of them on {longest[1]}"
    return [say + "."] + lines
