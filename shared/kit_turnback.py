"""kit_turnback: before a change, and after it (1.9.6), for kit-golive turnback and watch. Kit runs none of the steps.

  gates(steps)        [{"n", "what", "before", "at", "undo", "unknown"}]: each step with no way back, the decision just before it, how far in
                      it comes, and what undoing everything up to there would take
  put_back(steps)     {n: m}: step N takes something away for now (off, stopped, bypassed) and the later step M puts it back (1.10.1), so the
                      way back is in the runbook. They go together only by an opposite verb and the same thing named
  watch               for each change: the sign it worked, who's watching, and when there's first something to see

STEPS are kit-golive's own, read from the runbook: (what, minutes, minutes to undo, no way back). Standard library only.
"""
import datetime as dt
import re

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


AWAY = (("disable", "enable|re-?enable"), ("turn off|switch off", "turn on|switch on|turn back on|switch back on"), ("stop|shut down|halt", "start|restart|start up|bring up|bring back"), ("pause|suspend|hold", "resume|restart|release|unpause"),
        ("bypass|skip|work around", "restore|re-?enable|resume|remove the bypass|take out the bypass"), ("block", "unblock|allow"), ("disconnect|unplug|detach", "reconnect|connect|plug in|attach"), ("freeze|lock", "unfreeze|thaw|unlock"),
        ("remove|take out|pull", "put back|restore|add back|return"), ("redirect|reroute|divert|fail over|point", "point back|redirect back|route back|switch back|fail back|divert back"), ("open", "close"), ("raise", "lower"), ("lower", "raise"))
PARTED = re.compile(r"(?i)^((?:turn|switch|shut|put|bring|point|plug|route|redirect|divert|fail|take|add|start)) (.+?) (back on|back up|off|on|down|back|up|in|out)(?= |$)")
PLAIN = set("the a an all any its their our this that and or of for to from in on at with by until while back again now first then after before when once".split())


def _verb(what, verbs):
    """The words after the verb WHAT opens with, when it's one of VERBS; "" when it isn't. "Turn the alerts off" is "turn off the alerts"."""
    s = " ".join(re.sub(r"[^\w\s-]", " ", what).split())
    m = PARTED.match(s)
    for t in (s, f"{m.group(1)} {m.group(3)} {m.group(2)} {s[m.end():]}" if m else ""):
        g = re.match(rf"(?i)(?:then |now |temporarily |manually )?(?:{verbs})\b\s+(.+)", t)
        if g:
            return g.group(1)
    return ""


def put_back(steps):
    from kit_same import stem
    named = lambda s: {stem(w) for w in re.findall(r"[a-z0-9]{2,}", s.lower()) if w not in PLAIN}  # noqa: E731
    out = Pairs()
    for whole in (True, False):                              # the same thing by name first; then one whose name is part of the other's (1.10.2)
        for n, step in enumerate(steps, 1):
            for away, back in AWAY if n not in out else ():
                thing = named(_verb(step[0], away))
                if not thing:
                    continue
                for m, later in enumerate(steps[n:], n + 1):
                    other = named(_verb(later[0], back))
                    if other and m not in out.values() and (thing == other if whole else thing <= other or other <= thing):
                        out[n] = m
                        if not whole:
                            out.near.add(n)
                        break
                if n in out:
                    break
    return out


class Pairs(dict):
    """{n: m}, and in .near the ones that only look like a pair: one names more than the other."""
    def __init__(self):
        super().__init__()
        self.near = set()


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
    pairs = put_back(steps)
    back = {n: m for n, m in sorted(pairs.items()) if steps[n - 1][2] is None and not steps[n - 1][3]}
    for n, m in back.items():
        if n in pairs.near:
            print(f"\nStep {n} ({steps[n - 1][0]}) looks like it's put back by step {m} ({steps[m - 1][0]}): is that the same thing?")
            continue
        print(f"\nStep {n} ({steps[n - 1][0]}) is put back by step {m} ({steps[m - 1][0]}). Turn back before step {m}, and that one is still to do.")
    blank = [n for n, s in enumerate(steps, 1) if s[2] is None and not s[3] and n not in back and n not in back.values()]
    if blank:
        print(f"\nThe runbook doesn't say how to undo {'step' if len(blank) == 1 else 'steps'} {', '.join(map(str, blank))}. If one can't be, write \"point of no return\" on it.")
    if not got and not blank and not back:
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
