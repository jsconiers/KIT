"""kit_labnight: the lab's night shift (1.10.2), for kit-homelab night: slow jobs of yours, queued for the quiet hours.

  kit-homelab night                                     the queue, and what would run in the next quiet hours. Starts nothing
  kit-homelab night add scans [COLLECTION] --minutes N  read a collection's new and scanned files (kit-library index)
  kit-homelab night add transcribe FILE --minutes N [--audience personal|work]
                                                        a recording's words (kit-lane transcribe), to homelab/night/
  kit-homelab night drop N
  kit-homelab night run                                 start them, one after another: only when LAB_NIGHT is on, only inside
                                                        LAB_NIGHT_HOURS (22:00-06:00), and not on battery (POWER_SAVER)

Off unless you turn LAB_NIGHT on, and no schedule of Kit's starts it. A job is one of the two kinds above, by the command Kit already has
for it, with that command's own rules; it's never a command line of your own. The minutes are your guess: one is started only if they
fit before the quiet hours end, and it's stopped when they do. A queue entry keeps a name and a place, never a file's words.

  window(now, hours)          (start, end) of the quiet hours now, or the next ones
  plan(rows, start, end)      (what fits, in the order added, each with its start; what doesn't)
Standard library only.
"""
import datetime as dt
import pathlib
import re
import subprocess
import sys

import kit_daily as kd
import kit_desk as desk
import kit_ledger
import kit_occur

BIN = pathlib.Path(__file__).resolve().parent / "bin"
AUDIO = (".m4a", ".mp3", ".wav", ".aac", ".aif", ".aiff", ".flac", ".mp4")
STALE = dt.timedelta(hours=14)               # a job said to be running since longer than any night was cut off


def window(now, hours):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", hours or "")
    if not m or int(m.group(1)) > 23 or int(m.group(3)) > 23 or int(m.group(2)) > 59 or int(m.group(4)) > 59 or m.group(1, 2) == m.group(3, 4):
        raise desk.Fail(f"LAB_NIGHT_HOURS is two times, like 22:00-06:00, not {hours!r}")
    a, b = dt.time(int(m.group(1)), int(m.group(2))), dt.time(int(m.group(3)), int(m.group(4)))
    for back in (1, 0, -1):                                    # last night's may still be on
        s = dt.datetime.combine(now.date() - dt.timedelta(days=back), a)
        e = dt.datetime.combine(s.date() + dt.timedelta(days=b <= a), b)
        if e > now:
            return s, e


def plan(rows, start, end):
    at, fits, wait = start, [], []
    for x in rows:
        stop = at + dt.timedelta(minutes=x["minutes"])
        if stop <= end:
            fits.append((x, at))
            at = stop
        else:
            wait.append(x)
    return fits, wait


def _say(x):
    what = f"read the files in {x['target']}" if x["kind"] == "scans" and x["target"] else "read the new files in every collection" if x["kind"] == "scans" else f"transcribe {pathlib.Path(x['target']).name}"
    return f"{x['id']}. {what}, about {x['minutes']} min" + (f"; LAST TIME IT DIDN'T FINISH: {x['failed']}" if x.get("failed") else "")


def command(x, folder, minutes):
    """The one command for a job of this kind, or a Fail. MINUTES is what's left of the night."""
    if x["kind"] == "scans":
        return [sys.executable, str(BIN / "kit-library"), "index"] + ([x["target"]] if x["target"] else []) + ["--max-minutes", str(minutes)]
    if x["kind"] == "transcribe":
        if not pathlib.Path(x["target"]).is_file():
            raise desk.Fail("the recording isn't there any more")
        stem, n = kd.slug(pathlib.Path(x["target"]).stem) or "recording", 1
        out = folder / f"{stem}.txt"
        while out.exists():
            n += 1
            out = folder / f"{stem}-{n}.txt"
        return [sys.executable, str(BIN / "kit-lane"), "transcribe", x["target"], "--audience", x.get("audience") or "personal", "--out", str(out)]
    raise desk.Fail(f"{x['kind']!r} isn't a job Kit can run")


def _live(x, now):
    return bool(x.get("running")) and now - dt.datetime.fromisoformat(x["running"]) < STALE


def _mark(hl, n, now, **change):
    """One job's state changed, holding the lab list only that long: a night's run never keeps it from another command. False when it's gone or taken."""
    with kit_ledger.edit(hl.LAB, {"machines": []}, desk=hl.PROG) as d:
        rows = d.get("night", [])
        x = next((x for x in rows if x["id"] == n), None)
        if x is None or change.get("running") and _live(x, now):
            return False
        if change.get("done"):
            rows.remove(x)
        else:
            x.update(change)
    return True


def _run(hl, d, now, hours):
    import kit_power
    if hl.setting("LAB_NIGHT", "off").strip().lower() != "on":
        raise desk.Fail('the night shift is off, so nothing was started. Kit runs these only once you turn it on: LAB_NIGHT="on" in Kit\'s settings')
    start, end = window(now, hours)
    if now < start:
        raise desk.Fail(f"it isn't the quiet hours: they start {start:%a %H:%M}. Nothing was started")
    if kit_power.saver(kd.KIT) and kit_power.on_battery():
        raise desk.Fail("this computer is on battery, so the night shift waits for power. Nothing was started")
    hl.prepare()
    folder = hl.FOLDER / "night"
    bad = 0
    for x in list(d.get("night", [])):
        at = kd.now()
        left = int(kit_occur.hours([(at, end)]) * 60)
        if x["minutes"] > left:
            print(f"Waits for another night, {left} min left of this one: {_say(x)}")
            continue
        if not _mark(hl, x["id"], at, running=at.isoformat(timespec="seconds")):
            print(f"Passed over, it's running already or off the list: {_say(x)}")
            continue
        why = "it was stopped"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            r = subprocess.run(command(x, folder, left), capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=left * 60)
            why = "" if r.returncode == 0 else ((r.stderr or r.stdout).strip().splitlines() or [f"exit {r.returncode}"])[-1][:200]
        except subprocess.TimeoutExpired:
            why = "the quiet hours ended first, so it was stopped"
        except (OSError, desk.Fail) as e:
            why = str(e)
        finally:
            _mark(hl, x["id"], at, **({"running": "", "failed": why} if why else {"done": True}))
        bad += bool(why)
        print(("Didn't finish: " + _say(dict(x, failed="")) + f": {why}. It stays in the queue.") if why else "Done: " + _say(dict(x, failed="")))
    return 1 if bad else 0


def cmd_night(hl, argv):
    usage = "kit-homelab night | night add scans [COLLECTION] --minutes N | night add transcribe FILE --minutes N [--audience personal|work] | night drop N | night run"
    now, hours = kd.now(), hl.setting("LAB_NIGHT_HOURS", "22:00-06:00")
    minutes, audience = desk.opt(argv, "--minutes"), desk.opt(argv, "--audience")
    start, end = window(now, hours)
    if argv[:1] == ["run"]:
        if len(argv) != 1 or minutes or audience:
            raise desk.Fail(usage)
        d = hl.load(change=False)
        if not d.get("night"):
            print("Nothing is queued for the night.")
            return 0
        return _run(hl, d, now, hours)
    d = hl.load(change=bool(argv))
    rows = d.setdefault("night", [])
    if argv[:1] == ["drop"] and len(argv) == 2:
        x = next((x for x in rows if str(x["id"]) == argv[1].lstrip("#")), None)
        if not x:
            raise desk.Fail(f"no job {argv[1]} in the night's queue")
        rows.remove(x)
        hl.save(d)
        print(f"Off the queue: {_say(x)}.")
        return 0
    if argv[:1] == ["add"]:
        kind, rest = (argv[1:2] or [""])[0], argv[2:]
        if kind not in ("scans", "transcribe") or not minutes or len(rest) > 1 or kind == "transcribe" and len(rest) != 1 or kind == "scans" and audience or audience not in (None, "personal", "work"):
            raise desk.Fail(usage + "   (--minutes is your guess at how long it takes)")
        target = rest[0] if rest else ""
        if target.startswith("-"):
            raise desk.Fail(usage)
        if kind == "transcribe":
            import kit_audience
            p = pathlib.Path(target).expanduser().resolve()
            if not p.is_file():
                raise desk.Fail(f"no file {target}")
            if p.suffix.lower() not in AUDIO:
                raise desk.Fail(f"{p.name} isn't a recording ({', '.join(AUDIO)})")
            shut = kit_audience.file_decision(p, kd.KIT)
            if shut:
                raise desk.Fail(shut)
            target = str(p)
        n = desk.number(minutes, "--minutes", 1, 1440, True)
        if n > kit_occur.hours([(start, end)]) * 60:
            raise desk.Fail(f"{n} minutes is longer than the quiet hours ({hours}), so it would never run")
        x = {"id": max([x["id"] for x in rows] + [d.get("night_last", 0)]) + 1, "kind": kind, "target": target, "minutes": n, "added": kd.today().isoformat(), "running": "", "failed": ""}
        if kind == "transcribe":
            x["audience"] = audience or "personal"
        d["night_last"] = x["id"]
        rows.append(x)
        hl.save(d)
        print(f"Queued: {_say(x)}.")
    elif argv or minutes or audience:
        raise desk.Fail(usage)
    if not rows:
        print("Nothing is queued for the night: kit-homelab night add scans COLLECTION --minutes 60")
        return 0
    busy = [x for x in rows if _live(x, now)]
    fits, wait = plan([x for x in rows if x not in busy], max(start, now), end)
    print(f"Quiet hours: {start:%a %H:%M} to {end:%a %H:%M}" + (", on now" if start <= now else "") + ". What would run, one after another:")
    for x, at in fits:
        print(f"  {at:%H:%M}  {_say(x)}")
    if not fits:
        print("  nothing fits")
    for x in busy:
        print(f"  Running since {x['running'][11:16]}: {_say(x)}")
    for x in wait:
        print(f"  Waits for another night: {_say(x)}")
    on = hl.setting("LAB_NIGHT", "off").strip().lower() == "on"
    print("The minutes are your guesses. " + ("LAB_NIGHT is on: kit-homelab night run starts them in those hours. No schedule of Kit's does." if on else "Nothing starts: the night shift is off (LAB_NIGHT)."))
    return 0
