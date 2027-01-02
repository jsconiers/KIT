"""kit_upkeepkit: Kit and its machines, looked after (1.9.1).

  cmd_speed, cmd_best      kit-homelab: which lab machine suits which model or job, from the speeds you've measured
  cmd_changed(ev, argv)    kit-evals changed: a model Kit uses got a new version; your cases on both, what got better or worse
  cmd_slow(rp, argv)       kit-replay slow: which step held up a brief, and the earliest a useful part was ready
"""
import datetime as dt
import json
import re

import kit_daily as kd
import kit_desk as desk
import kit_steps as ks
import kit_save

JOBS = ("chat", "code", "batch", "summarize", "embed", "vision")


# ------------------------------------------------------------------ which machine for which job
def cmd_speed(hl, argv):
    job, on, note = desk.opt(argv, "--job", "chat").lower(), desk.opt(argv, "--on"), desk.opt(argv, "--note", "")
    if len(argv) != 3:
        raise desk.Fail("kit-homelab speed MACHINE MODEL TOKENS_A_SECOND [--job chat|code|batch|summarize|embed|vision]")
    if job not in JOBS:
        raise desk.Fail(f"--job is one of: {', '.join(JOBS)}")
    d = hl.load()
    m = hl.find(d, argv[0])
    rows = m.setdefault("speeds", [])
    rows[:] = [r for r in rows if (r["model"].lower(), r["job"]) != (argv[1].lower(), job)] + [
        {"model": argv[1][:80], "job": job, "tps": desk.number(argv[2], "the speed", .01, 1e6), "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(), "note": note[:120]}]
    hl.save(d)
    print(f"{m['name']}: {argv[1]} for {job}, {float(argv[2]):g} tokens a second.")
    return 0


def cmd_best(hl, argv):
    as_json = desk.flag(argv, "--json")
    want = " ".join(argv).strip().lower()
    d = hl.load(change=False)
    rows = [dict(r, machine=m["name"], status=m.get("status", "running"), drivers=m.get("drivers") or {}, machine_=m) for m in d["machines"] for r in m.get("speeds", [])]
    if not rows:
        raise desk.Fail("no speeds measured yet: kit-homelab speed MACHINE MODEL TOKENS_A_SECOND")
    rows = [r for r in rows if not want or want == r["job"] or want in r["model"].lower()]
    if not rows:
        have = sorted({r["model"] for m in d["machines"] for r in m.get("speeds", [])})
        raise desk.Fail(f"nothing measured for {want!r}; measured: {', '.join(have)}")
    groups = {}
    for r in rows:
        groups.setdefault((r["model"].lower(), r["job"]), []).append(r)
    out = []
    for (_k, job), rs in sorted(groups.items()):
        rs.sort(key=lambda r: (r["status"] != "running", -r["tps"]))
        best, note = rs[0], []
        up = [s for s in (best["machine_"].get("services") or []) if isinstance(s, dict) and best["model"].lower() in " ".join(map(str, s.get("models") or [])).lower()]
        if best["status"] != "running":
            note.append(f"it's {best['status']}")
        if (kd.today() - dt.date.fromisoformat(best["on"])).days > 180:
            note.append(f"measured {kd.fmt(dt.date.fromisoformat(best['on']))}: measure it again")
        if not up and best["model"].lower() not in " ".join(map(str, best["machine_"].get("models") or [])).lower():
            note.append("the model isn't on its list (kit-homelab models)")
        out.append({"model": best["model"], "job": job, "machine": best["machine"], "tps": best["tps"], "notes": note,
                    "others": [{"machine": r["machine"], "tps": r["tps"]} for r in rs[1:]]})
    if as_json:
        print(json.dumps(out, indent=1))
        return 0
    for o in out:
        print(f"{o['model']}, {o['job']}: {o['machine']}, {o['tps']:g} tokens a second" + (f" ({'; '.join(o['notes'])})" if o["notes"] else ""))
        for r in o["others"]:
            print(f"    {r['machine']}: {r['tps']:g}" + (f", {round(100 * (1 - r['tps'] / o['tps']))}% slower" if r["tps"] < o["tps"] else ", faster but not running" if r["tps"] > o["tps"] else ""))
    if any(len(o["others"]) == 0 for o in out):
        print("Where only one machine is listed, no other has been measured.")
    return 0


# ------------------------------------------------------------------ a model changed
def model_states(ev):
    km, _kp, _ks, _ku = ev._kit_modules()
    cfg = km.load(ev.KIT)
    return {n: str(p.get("model") or "") for n, p in km.profiles(cfg).items() if p.get("model")}


def cmd_changed(ev, argv):
    yes, agents, was, out = desk.flag(argv, "--yes"), desk.opt(argv, "--agents"), desk.opt(argv, "--was"), desk.number(desk.opt(argv, "--max-output", "2048"), "--max-output", 100, 100000, True)
    brief, seen = argv[:1] == ["brief"], argv[:1] == ["seen"]
    argv = argv[1:] if brief or seen else argv
    desk.done(argv, "kit-evals changed [--agents a,b] [--was PROFILE=MODEL] [--yes] | changed seen | changed brief")
    path = desk.kit() / ".install" / "state" / "eval-models.json"
    try:
        now = model_states(ev)
    except Exception as e:  # noqa: BLE001 - models.json that doesn't read
        if brief:
            return 0
        raise desk.Fail(f"models.json can't be read: {str(e)[:160]}")
    d = desk.load(path, "kit-evals", {"models": {}}, write=True)
    before = dict(d["models"])
    if was:
        k, _, v = was.partition("=")
        if k not in now or not v:
            raise desk.Fail("--was is PROFILE=THE MODEL IT USED BEFORE")
        before[k] = v
    new = {k: v for k, v in now.items() if k not in before}
    moved = {k: (before[k], v) for k, v in now.items() if k in before and before[k] != v}
    if seen or not d["models"] and not was:
        d["models"] = now
        desk.save(path, d, "kit-evals")
        if not brief:
            print(f"Noted the {desk.plural(len(now), 'profile')} and the model each uses now. When one changes, this says so.")
        return 0
    if new and not brief:
        d["models"].update(new)
        desk.save(path, d, "kit-evals")
    if brief:
        if moved:
            print("A model Kit uses changed\n" + "\n".join(f"- {k}: {a} is now {b}. kit-evals changed compares them on your cases" for k, (a, b) in moved.items()))
        return 0
    if not moved:
        print("No model Kit uses has changed since you last looked.")
        return 0
    names = [a.strip() for a in agents.split(",") if a.strip()] if agents else ev.all_agents()
    adir, plans, total, unpriced = ev.agents_dir(), [], 0.0, False
    for k, (a, b) in moved.items():
        print(f"{k}: {a} is now {b}")
        for ag in names:
            spec = ev.load_spec(ag)
            f = adir / f"{ag}.md" if adir else None
            if not spec or not spec.get("cases") or not f or not f.exists():
                continue
            _cfg, rows, refused = ev.plan_compare(ag, spec, [k])
            if not rows:
                print(f"  {ag}: not run: {refused[0][1] if refused else 'no cases'}")
                continue
            system = ev.parse_agent(f)[2]
            for model, side in ((a, "before"), (b, "now")):
                row = dict(rows[0], model=model, entry=dict(rows[0]["entry"], model=model))
                est = ev._estimate(row, system)
                total, unpriced = total + (est or 0), unpriced or est is None
                plans.append((k, ag, side, row, system))
    if not plans:
        print("None of the cases may run on what changed.")
        return 2
    calls = sum(len(p[3]["cases"]) for p in plans)
    print(f"{desk.plural(calls, 'call')}, about ${total:.2f}" + (" plus the unpriced ones" if unpriced else "") + ".")
    if not yes:
        print("Nothing run. Add --yes to run your cases on both, or kit-evals changed seen to accept the new one as it is.")
        return 0
    got = {}
    for k, ag, side, row, system in plans:
        for c in row["cases"]:
            got.setdefault((k, ag, c["id"]), {})[side] = ev.run_one(row, system, c, out)
    better = worse = same = lost = 0
    for (k, ag, case), r in got.items():
        a, b = r.get("before"), r.get("now")
        if not a["usable"] or not b["usable"] and not a["passed"]:         # no answer misses nothing, so it counted as better (1.10.2)
            lost += 1
            print(f"  {ag} / {case}: can't compare: {a['why'] or b['why']}" + (" (the old model may be gone)" if not a["usable"] and b["usable"] else ""))
            continue
        gone, fresh = [m for m in a["misses"] if m not in b["misses"]], [m for m in b["misses"] if m not in a["misses"]]
        if a["passed"] and not b["passed"] or fresh and not gone:
            worse += 1
            print(f"  WORSE  {k}, {ag} / {case}: " + ("; ".join(fresh) if b["usable"] else b["why"]))
        elif b["passed"] and not a["passed"] or gone and not fresh:
            better += 1
            print(f"  better {k}, {ag} / {case}: " + "; ".join(gone or ["it passes now"]))
        elif gone and fresh:
            worse += 1
            print(f"  MIXED  {k}, {ag} / {case}: now misses {'; '.join(fresh)}; no longer misses {'; '.join(gone)}")
        else:
            same += 1
    print(f"{better} better, {worse} worse, {same} the same" + (f", {lost} not compared" if lost else "") + ".")
    log = ev.KIT / ".install" / "logs" / "evals" / f"changed-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(log, json.dumps([{"profile": k, "agent": ag, "case": c, **r} for (k, ag, c), r in got.items()], indent=1) + "\n")
    if not worse and not lost:
        d["models"] = now
        desk.save(path, d, "kit-evals")
    else:
        print("Kept as unsettled, so it's said again. When you're content with it: kit-evals changed seen")
    return 1 if worse else 0


# ------------------------------------------------------------------ a slow morning
STAMP = re.compile(r"^== (.+?) (start (?:morning|weekly))\b(.*)$")


def stamp(text):
    for f in ("%a %b %d %H:%M:%S %Y", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p"):
        try:
            return dt.datetime.strptime(re.sub(r"\s+", " ", re.sub(r"\s(?:AM|PM)?\s?[A-Z]{2,5}(?=\s\d{4}$)", "", text.strip())), f)
        except ValueError:
            continue
    return None


def cmd_slow(argv):
    run, as_json, late = desk.opt(argv, "--run", "morning"), desk.flag(argv, "--json"), desk.opt(argv, "--by")
    if run not in ("morning", "weekly"):
        raise desk.Fail("--run is morning or weekly")
    day = desk.day_of(argv.pop(0), past=True) if argv else kd.today()
    desk.done(argv, "kit-replay slow [DATE] [--run morning|weekly] [--by HH:MM]")
    kit = desk.kit()
    recs = [r for r in ks.load(kit, day.isoformat(), run) or [] if not r.get("replay") and r.get("ts")]
    if len(recs) < 2:
        raise desk.Fail(f"no record of a {run} run on {kd.fmt(day)} with enough steps in it")
    began = None
    for line in kd.read(kit / ".install" / "logs" / f"{day.isoformat()}.log").splitlines():
        m = STAMP.match(line)
        if m and m.group(2) == f"start {run}" and "test" not in m.group(3).lower():
            began = stamp(m.group(1)) or began
    rows, prev = [], None
    for r in recs:
        at = dt.datetime.fromisoformat(r["ts"])
        if ks.kind(r["step"]) == "model" and r["step"] != "model":
            continue                        # a section the model couldn't finish, not a step of its own
        if r["step"] == "model" and began and prev and prev < began < at:
            rows.append({"step": "your brief hooks and Kit's own sections", "status": "ok", "from": prev, "to": began})
            prev = began
        rows.append({"step": ks.describe(r["step"]).split(" (")[0], "status": r["status"], "from": prev, "to": at, "detail": r.get("detail") or ""})
        prev = at
    timed = [dict(r, secs=(r["to"] - r["from"]).total_seconds()) for r in rows if r["from"]]
    whole = (rows[-1]["to"] - rows[0]["to"]).total_seconds()
    slow = max(timed, key=lambda r: r["secs"])
    prep = [r for r in rows if r["step"] != ks.describe("model") and "delivery" not in r["step"]]
    ready = None
    if day == kd.today():
        ts = [f.stat().st_mtime for f in (kit / "briefs").glob("extra-*.txt")] + [f.stat().st_mtime for f in (kit / "briefs" / "dates.txt", kit / "briefs" / "renewals.txt") if f.exists()]
        ts = [dt.datetime.fromtimestamp(x) for x in ts]
        ts = [x for x in ts if rows[0]["to"] <= x <= rows[-1]["to"]]
        ready = min(ts) if ts else None
    ready = ready or (prep[-1]["to"] if prep else None)
    say = lambda s: f"{s / 60:.0f} min" if s >= 90 else f"{s:.0f} s"  # noqa: E731
    if as_json:
        print(json.dumps({"day": day.isoformat(), "run": run, "seconds": whole, "slowest": slow["step"], "useful_at": ready and ready.isoformat(timespec="seconds"),
                          "steps": [{"step": r["step"], "status": r["status"], "ended": r["to"].isoformat(), "seconds": (r["to"] - r["from"]).total_seconds() if r["from"] else None} for r in rows]}, indent=1))
        return 0
    print(f"The {run} run of {kd.fmt(day)}: from its first recorded step to its last, {say(whole)}, done at {rows[-1]['to']:%H:%M}.")
    for r in rows:
        secs = (r["to"] - r["from"]).total_seconds() if r["from"] else None
        bar = "#" * round(24 * secs / max(1, slow["secs"])) if secs else ""
        print(f"  {r['to']:%H:%M:%S}  {(say(secs) if secs is not None else 'first'):>7}  {r['step']}" + (f" [{r['status']}]" if r["status"] not in ("ok", "delivered") else "") + (f"  {bar}" if bar else ""))
    share = round(100 * slow["secs"] / whole) if whole else 0
    print(f"What held it up: {slow['step']}, {say(slow['secs'])}, {share}% of it" + (f" ({slow['detail']})" if slow.get("detail") else "") + ". The steps run one after another, so everything below it waited.")
    others = sorted((r for r in timed if r is not slow and r["status"] in ("timeout", "failed")), key=lambda r: -r["secs"])
    for r in others[:3]:
        print(f"Also: {r['step']} {'ran out of time' if r['status'] == 'timeout' else 'failed'} after {say(r['secs'])}.")
    if ready:
        print(f"A useful part was ready at {ready:%H:%M}" + (f", {say((rows[-1]['to'] - ready).total_seconds())} before the brief" if (rows[-1]["to"] - ready).total_seconds() >= 60 else "")
              + ": the sections Kit writes itself. `kit-degraded` makes a brief from those without a model.")
    if late:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", late)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise desk.Fail("--by is a time, like 06:30")
        first, last = rows[0]["to"], rows[-1]["to"]
        by = last.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0)
        by -= dt.timedelta(days=last.date() > first.date() and by.time() >= first.time())       # a run that went past midnight, and a time before it
        over = (last - by).total_seconds()
        print(f"To have it by {late}, " + (f"start it {say(over)} earlier." if over > 0 else "nothing needs to change: it was on time."))
    return 0
