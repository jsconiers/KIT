"""kit_turnback: before a change, and after it (1.9.6), for kit-golive turnback and watch. Kit runs none of the steps.

  gates(steps)        [{"n", "what", "before", "at", "undo", "unknown"}]: each step with no way back, the decision just before it, how far in
                      it comes, and what undoing everything up to there would take
  watch               for each change: the sign it worked, who's watching, and when there's first something to see

STEPS are kit-golive's own, read from the runbook: (what, minutes, minutes to undo, no way back). Standard library only.
"""
import datetime as dt

import kit_daily as kd
import kit_desk as desk


def gates(steps):
    out, at, undo, unknown, before = [], 0, 0, 0, ""
    for n, (what, mins, back, never) in enumerate(steps, 1):
        if never:
            out.append({"n": n, "what": what, "before": before, "at": at, "undo": undo, "unknown": unknown})
            undo = unknown = 0                         # nothing before this can be undone any more
        else:
            undo += back if back is not None else (mins or 0)
            unknown += back is None
        at += mins or 0
        before = what
    return out


def hm(n):
    return f"{n // 60} h {n % 60:02d}" if n >= 60 else f"{n} min"


def cmd_turnback(steps_of, step_lines, argv):
    import pathlib

    import kit_undo
    kit_undo.none("it only reads")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise desk.Fail("kit-golive turnback RUNBOOK")
    f = pathlib.Path(argv[0]).expanduser()
    if not f.is_file():
        raise desk.Fail(f"no file {argv[0]}")
    steps = steps_of(step_lines(f))
    if not steps:
        raise desk.Fail("no steps in that file (a numbered list, each with its time: \"3. Stop the feeds - 15m, rollback 10m\")")
    got = gates(steps)
    print(f"{f.name}: {desk.plural(len(steps), 'step')}, {desk.plural(len(got), 'one', 'ones')} with no way back.")
    for g in got:
        print(f"\nStep {g['n']}: {g['what']}")
        print(f"  Decide before it, once {'step ' + str(g['n'] - 1) + ' (' + g['before'] + ') is done' if g['before'] else 'nothing has begun'}, about {hm(g['at'])} in.")
        print(f"  Turning back there takes about {hm(g['undo'])}" + (f"; {desk.plural(g['unknown'], 'step')} before it {'has' if g['unknown'] == 1 else 'have'} no rollback time, so as long as it took" if g["unknown"] else "") + ".")
    blank = [n for n, s in enumerate(steps, 1) if s[2] is None and not s[3]]
    if blank:
        print(f"\nThe runbook doesn't say how to undo {'step' if len(blank) == 1 else 'steps'} {', '.join(map(str, blank))}. If one can't be, write \"point of no return\" on it.")
    if not got and not blank:
        print("Every step says how it's undone.")
    return 0


WATCH = 'kit-golive watch ["CHANGE" --sign "WHAT YOU\'D SEE" --who WHO --from "WHEN" [--until "WHEN"]] | watch N ok|bad ["WHAT YOU SAW"] | watch --all'


def cmd_watch(store, stamp, argv):
    path, prog = store("watches"), "kit-golive"
    now = kd.now() if hasattr(kd, "now") else dt.datetime.now()
    sign, who, first, until, every = desk.opt(argv, "--sign"), desk.opt(argv, "--who"), desk.opt(argv, "--from"), desk.opt(argv, "--until"), desk.flag(argv, "--all")
    d = desk.load(path, prog, {"rows": []}, bool(argv))
    if argv and argv[0].isdigit() and len(argv) >= 2:
        r = desk.find(d["rows"], argv[0], "change", "what")
        if argv[1] not in ("ok", "bad"):
            raise desk.Fail(WATCH)
        saw = " ".join(argv[2:])
        if argv[1] == "bad" and not saw:
            raise desk.Fail("say what you saw")
        r.update(over=argv[1], saw=saw[:300], on=now.isoformat(timespec="minutes"))
        desk.save(path, d, prog)
        print(f"{r['what']}: " + ("the sign was seen." if argv[1] == "ok" else f"it didn't go as it should: {saw}"))
        return 0
    if argv:
        gone = [n for n, v in (("--sign", sign), ("--who", who), ("--from", first)) if not v]
        if len(argv) != 1 or gone:
            raise desk.Fail(f"{WATCH}. Missing: {', '.join(gone)}" if gone else WATCH)
        a = stamp(first)
        z = stamp(until, a) if until else a + dt.timedelta(days=1)
        if z <= a:
            raise desk.Fail("--until is before --from")
        r = {"id": desk.new_id(d), "what": argv[0][:120], "sign": sign[:200], "who": who[:80], "from": a.isoformat(), "until": z.isoformat(), "over": "", "saw": ""}
        d["rows"].append(r)
        desk.save(path, d, prog)
        print(f"{r['id']}. {r['what']}: {r['who']} watches for \"{r['sign']}\", from {a:%a %d-%b %H:%M}.")
        return 0
    rows = [r for r in d["rows"] if every or not r["over"]]
    late = 0
    for r in sorted(rows, key=lambda r: r["from"]):
        a, z = dt.datetime.fromisoformat(r["from"]), dt.datetime.fromisoformat(r["until"])
        state = (f"{'worked' if r['over'] == 'ok' else 'DID NOT WORK: ' + r['saw']}" if r["over"] else f"nothing to see until {a:%a %d-%b %H:%M}" if now < a else
                 f"WATCH NOW, until {z:%a %d-%b %H:%M}" if now <= z else f"NOBODY SAID WHETHER IT WORKED (the time ended {z:%a %d-%b %H:%M})")
        late += not r["over"] and now > z
        print(f"{r['id']}. {r['what']}: {state}\n     the sign: {r['sign']} ({r['who']})")
    if not rows:
        print(f"Nothing to watch. {WATCH}")
    return 1 if late else 0
