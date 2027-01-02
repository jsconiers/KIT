"""kit_labmore: small additions to the home lab desk (1.9.7), each a subcommand of kit-homelab. From what you measured and tried
yourself: nothing is fetched, and no machine is touched.

  kit-homelab draw [MACHINE --watts N [--idle N] [--db N]] [--circuit 15] [--volts 120] [--cooling BTU]
        what will it draw: the machines' power, heat, and noise against the room's circuit (and its cooling, when you know it)
  kit-homelab trial MODEL JOB good|ok|poor [--note TEXT] [--on DATE] | trials [JOB]
        a model for the job: which of your home models did best at each kind of work, by your own trials
  kit-homelab pays --kwh 0.17 [--month YYYY-MM] [--machine NAME]
        does the lab pay for itself (1.10.1): a month's jobs on the home lane, at what they'd have cost elsewhere, against the
        power to run them, with how your own trials marked the model at each job. Last month unless you say

Standard library only.
"""
import datetime as dt
import math

import kit_daily as kd
import kit_day
import kit_desk as desk

MARK = {"good": 2, "ok": 1, "poor": 0}
LEAST = 3


# ------------------------------------------------------------------ what will it draw? (o117)
def cmd_draw(hl, argv):
    watts, idle, db = desk.opt(argv, "--watts"), desk.opt(argv, "--idle"), desk.opt(argv, "--db")
    amps, volts, cooling = desk.number(desk.opt(argv, "--circuit", "15"), "--circuit", 5, 100), desk.number(desk.opt(argv, "--volts", "120"), "--volts", 100, 250), desk.opt(argv, "--cooling")
    d = hl.load(change=bool(argv))
    if argv:
        if len(argv) != 1 or not watts:
            raise desk.Fail("kit-homelab draw [MACHINE --watts AT-FULL-LOAD [--idle N] [--db N]] [--circuit 15] [--volts 120] [--cooling BTU-AN-HOUR]")
        m = hl.find(d, argv[0])
        m["draw"] = {"watts": desk.number(watts, "--watts", 1, 20000), "idle": desk.number(idle, "--idle", 0, 20000) if idle else (m.get("draw") or {}).get("idle"),
                     "db": desk.number(db, "--db", 0, 130) if db else (m.get("draw") or {}).get("db")}
        hl.save(d)
    rows = [(m["name"], m["draw"], m.get("status", "running")) for m in d["machines"] if m.get("draw") and m.get("status", "running") != "retired"]
    bare = [m["name"] for m in d["machines"] if not m.get("draw") and m.get("status", "running") != "retired"]
    if not rows:
        print("No machine has its power written down: kit-homelab draw MACHINE --watts 850 [--idle 120] [--db 45] (the supply's rating, or a meter at the wall).")
        return 0
    total = sum(r[1]["watts"] for r in rows)
    quiet = sum(r[1]["idle"] or 0 for r in rows)
    for name, r, status in rows:
        print(f"  {name}: {r['watts']:g} W at full load" + (f", {r['idle']:g} W idle" if r["idle"] is not None else "") + (f", {r['db']:g} dB" if r["db"] is not None else "") + ("  (planned)" if status == "planned" else ""))
    limit = amps * volts * 0.8
    over = total > limit
    print(f"Together at full load: {total:,.0f} W, {total / volts:.1f} A on a {amps:g} A, {volts:g} V circuit. For a load that runs for hours, the safe figure is 80% of the breaker: {limit:,.0f} W. "
          + (f"OVER IT by {total - limit:,.0f} W: a second circuit, or not all of them at full load at once." if over else f"{limit - total:,.0f} W to spare, with nothing else on that circuit."))
    heat = total * 3.412
    print(f"Heat: {heat:,.0f} BTU an hour at full load" + (f" ({quiet * 3.412:,.0f} idle)" if quiet else "") + f", about {total / 1500:.1f} of a 1,500 W space heater running in the room.")
    hot = False
    if cooling:
        cool = desk.number(cooling, "--cooling", 0, 500000)
        hot = heat > cool
        print(f"The room's cooling to spare: {cool:,.0f} BTU an hour. " + (f"SHORT by {heat - cool:,.0f}: the room will warm until something gives." if hot else "Enough."))
    dbs = [r[1]["db"] for r in rows if r[1]["db"] is not None]
    if dbs:
        both = 10 * math.log10(sum(10 ** (x / 10) for x in dbs))
        print(f"Noise: about {both:.0f} dB with {desk.plural(len(dbs), 'machine')} running" + (" (a conversation is about 60)" if both >= 50 else " (a quiet room is about 40)") + ".")
    if bare:
        print(f"Not counted, no power written down: {', '.join(bare)}.")
    return 1 if over or hot else 0


# ------------------------------------------------------------------ a model for the job (o118)
def cmd_trial(hl, argv):
    note, on = desk.opt(argv, "--note", ""), desk.opt(argv, "--on")
    if len(argv) != 3 or argv[2] not in MARK:
        raise desk.Fail("kit-homelab trial MODEL JOB good|ok|poor [--note TEXT] [--on DATE]   (JOB is a word of yours: code, summarize, letters, sermon-notes)")
    import kit_compliance
    desk.no_secret(note, argv[0])
    if kit_compliance.cred_hits(f"{argv[0]} {note}"):
        raise desk.Fail("that looks like a key or a password. Kit doesn't keep those here: note what it got wrong, not how it was reached")
    d = hl.load()
    rows = d.setdefault("trials", [])
    rows.append({"model": argv[0][:80], "job": argv[1].strip().lower()[:30], "mark": argv[2], "note": " ".join(note.split())[:200], "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat()})
    hl.save(d)
    print(f"Kept: {argv[0]} for {rows[-1]['job']}, {argv[2]}.")
    return 0


def cmd_trials(hl, argv):
    want = " ".join(argv).strip().lower()
    rows = [r for r in hl.load(change=False).get("trials", []) if not want or r["job"] == want or want in r["model"].lower()]
    if not rows:
        print("No trials kept" + (f" for {want!r}" if want else "") + ": after you try one, kit-homelab trial MODEL JOB good|ok|poor --note \"what it got wrong\"")
        return 0
    jobs = {}
    for r in rows:
        jobs.setdefault(r["job"], {}).setdefault(r["model"], []).append(r)
    for job, models in sorted(jobs.items()):
        scored = sorted(((sum(MARK[r["mark"]] for r in rs) / len(rs), len(rs), m, rs) for m, rs in models.items()), key=lambda x: (-x[0], -x[1], x[2].lower()))
        enough = [s for s in scored if s[1] >= LEAST]
        best = (enough or scored)[0]
        print(f"{job}: {best[2]} did best" + ("" if enough else f" so far (fewer than {LEAST} trials each: too few to settle it)"))
        for avg, n, m, rs in scored:
            when = max(r["on"] for r in rs)
            said = next((r["note"] for r in reversed(sorted(rs, key=lambda r: r["on"])) if r["note"]), "")       # the latest thing you noted about it
            tally = ", ".join(f"{sum(1 for r in rs if r['mark'] == k)} {k}" for k in MARK if any(r["mark"] == k for r in rs))
            print(f"    {m}: {desk.plural(n, 'trial')} ({tally}), last {kd.fmt(dt.date.fromisoformat(when))}" + (f": {said}" if said else ""))
    print("By your own trials, as you marked them. Speed is another question: kit-homelab best.")
    return 0


# ------------------------------------------------------------------ does it pay for itself? (1.10.1)
def cmd_pays(hl, argv):
    import kit_lane
    import kit_undo
    kit_undo.none("it only reads")
    kwh, month, name = desk.opt(argv, "--kwh"), desk.opt(argv, "--month"), desk.opt(argv, "--machine")
    if argv or not kwh:
        raise desk.Fail("kit-homelab pays --kwh 0.17 [--month YYYY-MM] [--machine NAME] (--kwh: the price of a kilowatt-hour on your electric bill, in dollars)")
    price = desk.number(kwh, "--kwh", 0, 5)
    first = kd.today().replace(day=1)
    if month:
        try:
            a = dt.datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise desk.Fail("--month is like 2026-11")
    else:
        a = (first - dt.timedelta(days=1)).replace(day=1)
    if a > first:
        raise desk.Fail("that month hasn't come")
    z = (a + dt.timedelta(days=32)).replace(day=1)
    now = kit_day.now()
    hours = 24 * ((min(z, kd.today()) if a == first else z) - a).days + (now.hour + now.minute / 60 if a == first and now.date() == kd.today() else 0)      # today so far, too (1.10.2)
    d = hl.load(change=False)
    ran = [r for r in kit_lane.month_records(f"{a:%Y-%m}") if r.get("lane") == "personal"]
    rows = [r for r in ran if r.get("outcome") == "ok"]
    if not rows:
        print(f"{a:%B %Y}: no job went through the home lane, so there's nothing to set the power against.")
        return 0
    ms = [hl.find(d, name)] if name else [m for m in d["machines"] if m.get("status", "running") == "running"]
    drawn = [m for m in ms if m.get("draw")]
    secs, saved = sum(r.get("seconds") or 0 for r in ran), sum(r["saved_usd"] for r in rows if r.get("saved_usd") is not None)
    bare = sum(1 for r in rows if r.get("saved_usd") is None)
    print(f"{a:%B %Y}: {desk.plural(len(rows), 'job')} at home, {secs / 3600:.1f} hours of work" + (" so far" if a == first else "") + (f", the {len(ran) - len(rows)} that failed included" if len(ran) > len(rows) else "") + ".")
    print(f"  Elsewhere: ${saved:,.2f} for the {len(rows) - bare} with a price" + (f"; {bare} had no price to compare, and aren't in it (kit-lane report)" if bare else "") + ".")
    if not drawn:
        print("  Power: no running machine has its watts written down: kit-homelab draw MACHINE --watts 850 --idle 120.")
        return 0
    cost = lambda wh: wh / 1000 * price  # noqa: E731
    busy = sorted(cost((m["draw"]["watts"] - (m["draw"].get("idle") or 0)) * secs / 3600) for m in drawn)
    idle = [m for m in drawn if m["draw"].get("idle") is None]
    span = f"${busy[0]:,.2f}" if len(busy) == 1 or f"{busy[0]:.2f}" == f"{busy[-1]:.2f}" else f"${busy[0]:,.2f} to ${busy[-1]:,.2f}"
    print(f"  The power the work added: {span}, at ${price:g} a kWh" + (", by which machine did it: Kit's log doesn't say, so --machine names it" if len(drawn) > 1 else f" ({drawn[0]['name']}, at full load for those hours)") + ".")
    left = cost(sum((m["draw"].get("idle") or 0) for m in drawn) * hours)
    if len(idle) < len(drawn):
        print(f"  Left on all month, idle: ${left:,.2f} more" + (f", for the {len(drawn) - len(idle)} with an idle figure" if idle else "") + ".")
    if idle:
        print(f"  No idle watts for {', '.join(m['name'] for m in idle)}, so what it costs just to be on isn't known, and all its full load is counted to the work.")
    unseen = [m["name"] for m in ms if not m.get("draw")]
    if unseen:
        print(f"  Not counted, no power written down: {', '.join(unseen)}.")
    if bare == len(rows):
        print("  No job had a price elsewhere, so which is cheaper can't be told.")
    else:
        say = lambda c: "it paid for its power" if saved > c else "it didn't pay for its power"  # noqa: E731
        one, other = say(busy[-1]), say(busy[-1] + left)
        few = "" if not bare else " on the priced jobs alone"
        print(f"  If it would have been on anyway, {one}{few}." + (f" If it was on only for this, {other}{few}." if left else ""))
    marks = {}
    for t in d.get("trials", []):
        marks.setdefault((t["job"], t["model"].lower()), []).append(t["mark"])
    by = {}
    for r in rows:
        by.setdefault((str(r.get("job") or "?"), str(r.get("model") or "?")), []).append(r)
    for (job, model), rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        got = marks.get((job.lower(), model.lower()), [])
        worth = sum(r.get("saved_usd") or 0 for r in rs)
        print(f"    {job} on {model}: {len(rs)}, ${worth:,.2f} elsewhere; " + ("your trials: " + ", ".join(f"{got.count(k)} {k}" for k in MARK if k in got) + ("; a poor answer saves nothing if you had to do it over" if "poor" in got else "") if got else "no trial of yours to say how good"))
    print("It takes the personal lane to be a model on your own machines (models.json), and leaves transcribing out, since that's never priced. The machines' price, their cooling, and your time aren't in this.")
    return 0
