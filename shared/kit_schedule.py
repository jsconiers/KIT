"""kit_schedule: when Kit's own runs start (1.8.48), for the settings page's timeline. On a Mac they're launchd jobs in
~/Library/LaunchAgents; on Windows, scheduled tasks, which this only reads.

  jobs()            [{"id", "name", "times": [{"at": "07:45", "days": [1..7]}], "every": minutes or 0, "path", "editable"}]
                    Monday is 1; days covers the week when it runs daily. A job whose file can't be read is there with no times and
                    "unread": why; Stop when the computer doesn't say what it has scheduled, which isn't an empty schedule (1.10.2)
  clashes(jobs)     [(day, "HH:MM", [ids])]: two or more that start within 5 minutes of each other
  change(job, old, new)         the file's new text with every OLD time NEW, checked by reading it back; raises ValueError
  save(job, old, new, state)    writes it (a copy of the old file kept in STATE), then has launchd load it again

Only the time changes: never what runs, its days, or anything else in the file. KIT_LAUNCH_DIR and KIT_LAUNCHCTL stand in for
the folder and launchctl in tests.
"""
import csv
import io
import os
import pathlib
import plistlib
import re
import subprocess
import sys
import time

import kit_call
import kit_save

NAMES = {"morning": "Morning brief", "open": "Second morning brief", "eod": "End of the day", "weekly": "Weekly review", "worklist": "Afternoon list",
         "preflight": "Sign-in check", "meetprep": "Meeting prep", "backup": "Backup", "selftest": "Self-test", "sync": "To-do sync",
         "textback": "Texts to Kit", "library": "Library index", "offsite": "Off-site backup", "catchup": "Catch up on missed runs",
         "guard": "Guard check", "journal": "Journal"}
WEEK = [1, 2, 3, 4, 5, 6, 7]


class Stop(Exception):
    """The schedule couldn't be read, and why."""


def folder():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_LAUNCH_DIR", "~/Library/LaunchAgents")))


def _name(label):
    tail = re.sub(r"^.*\bkit\.", "", label)
    return NAMES.get(tail, tail.replace("-", " ").replace("_", " ").capitalize())


def _times(d):
    cal = d.get("StartCalendarInterval")
    out = {}
    for c in cal if isinstance(cal, list) else [cal] if isinstance(cal, dict) else []:
        if "Minute" not in c and "Hour" not in c:
            continue
        hours = [int(c["Hour"])] if "Hour" in c else range(24)
        day = [((int(c["Weekday"]) - 1) % 7) + 1] if "Weekday" in c else WEEK
        for h in hours:
            out.setdefault(f"{h:02d}:{int(c.get('Minute', 0)):02d}", set()).update(day)
    return [{"at": t, "days": sorted(v)} for t, v in sorted(out.items())]


def jobs():
    if os.name == "nt" and not os.environ.get("KIT_LAUNCH_DIR"):
        return _windows()
    out, d = [], folder()
    for p in sorted(d.glob("*.kit.*.plist")) if d.is_dir() else []:
        try:
            data = plistlib.loads(p.read_bytes())
            label = str(data.get("Label") or p.stem)
            times, every = _times(data), int(data.get("StartInterval") or 0) // 60
        except Exception as x:  # noqa: BLE001 - a damaged plist can raise nearly anything (expat's own error among them)
            out.append({"id": p.stem, "name": _name(p.stem), "times": [], "every": 0, "path": str(p), "editable": False,
                        "unread": f"{p.name} can't be read ({type(x).__name__})"})
            continue
        cal = data.get("StartCalendarInterval")
        whole = all("Hour" in c and "Minute" in c for c in (cal if isinstance(cal, list) else [cal] if isinstance(cal, dict) else []))
        out.append({"id": label, "name": _name(label), "times": times, "every": every, "path": str(p),
                    "editable": bool(times) and whole and sys.platform == "darwin" or bool(times) and whole and bool(os.environ.get("KIT_LAUNCH_DIR"))})
    return sorted(out, key=lambda j: (not j["times"], j["times"][0]["at"] if j["times"] else "", j["name"]))


def _windows():
    try:
        ran = kit_call.ran(["schtasks", "/query", "/fo", "csv", "/v"], 60, "the Task Scheduler")
        rows = list(csv.DictReader(io.StringIO(ran.out)))
    except (kit_call.Failed, csv.Error) as x:
        raise Stop(f"the schedule couldn't be read: {x}") from None
    got = {}
    names = {"MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6, "SUN": 7}
    for r in rows:
        task = (r.get("TaskName") or "").rsplit("\\", 1)[-1]
        m = re.match(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*([AP]M)?", r.get("Start Time") or "")
        if not task.startswith("Kit ") or not m:
            continue
        h = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0) if m.group(3) else int(m.group(1))
        days = sorted({names[x] for x in re.findall(r"[A-Z]{3}", (r.get("Days") or "").upper()) if x in names}) or WEEK
        j = got.setdefault(task, {"id": task, "name": task[4:], "times": [], "every": 0, "path": "", "editable": False})
        t = {"at": f"{h:02d}:{m.group(2)}", "days": days}
        if t not in j["times"]:
            j["times"].append(t)
    if ran.code and not got:                          # it can end badly over one damaged task and still list the rest
        said = ((ran.err or ran.out).strip().splitlines() or [f"it ended with status {ran.code}"])[-1][:200]
        raise Stop(f"the schedule couldn't be read: the Task Scheduler said: {said}")
    return sorted(got.values(), key=lambda j: (j["times"][0]["at"], j["name"]))


def clashes(rows):
    out = []
    for day in WEEK:
        at = sorted((int(t["at"][:2]) * 60 + int(t["at"][3:]), j["name"]) for j in rows for t in j["times"]
                    if day in t["days"] and len(j["times"]) < 24)
        said = 0                              # each run of five minutes that holds two jobs, unless one already said has them all (1.9.3)
        for i, (start, _name) in enumerate(at):
            end = next((k for k in range(i, len(at)) if at[k][0] - start >= 5), len(at))
            if end > said and len({n for _m, n in at[i:end]}) > 1:
                out.append((day, f"{start // 60:02d}:{start % 60:02d}", sorted({n for _m, n in at[i:end]})))
                said = end
    return out


def _clock(text):
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", text or "")
    if not m:
        raise ValueError("a time is HH:MM, like 07:45")
    return int(m.group(1)), int(m.group(2))


BLOCK = re.compile(r"<dict>(?:(?!<dict>|</dict>).)*</dict>", re.S)


def change(job, old, new):
    (h0, m0), (h1, m1) = _clock(old), _clock(new)
    if not job["editable"]:
        raise ValueError(f"{job['name']}'s time can't be changed here")
    raw = pathlib.Path(job["path"]).read_bytes()
    text = raw.decode("utf-8")
    n = 0

    def swap(m):
        nonlocal n
        b = m.group(0)
        h = re.search(r"(<key>Hour</key>\s*<integer>)\s*(\d+)\s*(</integer>)", b)
        k = re.search(r"(<key>Minute</key>\s*<integer>)\s*(\d+)\s*(</integer>)", b)
        if not h or not k or (int(h.group(2)), int(k.group(2))) != (h0, m0):
            return b
        n += 1
        b = re.sub(r"(<key>Hour</key>\s*<integer>)\s*\d+\s*(</integer>)", rf"\g<1>{h1}\g<2>", b)
        return re.sub(r"(<key>Minute</key>\s*<integer>)\s*\d+\s*(</integer>)", rf"\g<1>{m1}\g<2>", b)
    out = BLOCK.sub(swap, text)
    if not n:
        raise ValueError(f"{job['name']} has no {old} start any more: open the page again")
    was, now = plistlib.loads(raw), plistlib.loads(out.encode("utf-8"))
    want = [{"at": f"{h1:02d}:{m1:02d}" if t["at"] == f"{h0:02d}:{m0:02d}" else t["at"], "days": t["days"]} for t in _times(was)]
    merged = {}
    for t in want:
        merged.setdefault(t["at"], set()).update(t["days"])
    if {k: v for k, v in was.items() if k != "StartCalendarInterval"} != {k: v for k, v in now.items() if k != "StartCalendarInterval"} \
            or _times(now) != [{"at": k, "days": sorted(v)} for k, v in sorted(merged.items())]:
        raise ValueError("the file isn't laid out the way Kit writes it, so it's left alone")
    return out


def save(job, old, new, state):
    text = change(job, old, new)
    p = pathlib.Path(job["path"])
    if p.is_symlink():
        raise ValueError("that job's file is a link, so it's left alone")
    state = pathlib.Path(state)
    state.mkdir(parents=True, exist_ok=True)
    kept = state / f"{p.name}.{time.strftime('%Y%m%d-%H%M%S')}"
    while kept.exists():                              # two changes in one second: each keeps its own copy (1.10.2)
        kept = kept.with_name(kept.name + "b")
    before = p.read_bytes()
    kept.write_bytes(before)                          # in place: a copy of the job's file as it was, under a name with the time in it
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.chmod(tmp, p.stat().st_mode & 0o777)
    os.replace(str(tmp), str(p))
    ctl = os.environ.get("KIT_LAUNCHCTL", "/bin/launchctl")
    try:
        who = f"gui/{os.getuid()}"
        out = subprocess.run([ctl, "bootout", f"{who}/{job['id']}"], capture_output=True, text=True, timeout=30)
        held = out.returncode not in (0, 3, 113)      # 3 and 113: it wasn't loaded, which is fine. Any other and the old one is still going (1.10.2)
        for wait in (0, 1, 3):                    # launchd can take a moment to let the old one go
            time.sleep(wait)
            r = subprocess.run([ctl, "bootstrap", who, str(p)], capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                return kept.name
        kit_save.data(p, before)                      # the old file back, in one step (1.9.9)
        if held:
            raise ValueError(f"launchd didn't let go of {job['name']} as it was (launchctl bootout ended {out.returncode}"
                             f"{': ' + out.stderr.strip()[:120] if (out.stderr or '').strip() else ''}), so it keeps its old time and the old file is back")
        back = subprocess.run([ctl, "bootstrap", who, str(p)], capture_output=True, timeout=30)
        raise ValueError(f"launchd didn't take the new time, so the old one is back ({(r.stderr or '').strip()[:120]})" if back.returncode == 0 else
                         f"launchd took neither the new time nor the old one, so {job['name']} isn't loaded. The old file is back: log out and in, or run launchctl bootstrap {who} {p}")
    except (OSError, subprocess.SubprocessError, AttributeError) as x:
        kit_save.data(p, before)
        raise ValueError(f"launchd can't be reached, so the old time is back ({type(x).__name__})")
