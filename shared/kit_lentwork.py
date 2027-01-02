"""kit_lentwork: work lent out, with a day back (1.10), for `kit-handoffs`. Some work isn't given away: it's yours again on a day, with the
choices that were put off until then.

  kit-handoffs add "WHAT" --to WHO --by DATE --work|--church|--personal --back DAY [--choices "THIS; THAT"]
  kit-handoffs ID lent --back DAY [--choices "THIS; THAT"]     the same on one you've already listed; --back never takes it off
  kit-handoffs back [--work|--church|--personal]               what comes back to you, when, and what you'll have to decide then

  kept(day, choices)     the two fields as they're kept on the handoff: {"back": day, "choices": [...]}
  note(h, t)             ", back with you DAY, with 2 choices", or ""
  due(rows, t, days)     the open ones that come back by DAYS from today, soonest first

Kept on the handoff itself. Kit gives nothing back and tells nobody: it only shows the day.
"""
import datetime as dt

import kit_daily as kd


def kept(ho, back, choices, had=None):
    out = {}
    if back and back.strip().lower() == "never":
        if (choices or "").strip():
            raise ho.Stop("--choices are what comes back with the work, and --back never says it doesn't: leave one of them out")
        return {"back": "", "choices": []}
    if back:
        day = ho.parse_day(back, "--back")
        if day < kd.today():
            raise ho.Stop("--back is today or later")
        out["back"] = day.isoformat()
    if choices is not None:
        if not back and not (had or {}).get("back"):
            raise ho.Stop("--choices are what comes back with the work, so say when: --back DAY")
        import kit_desk
        try:
            kit_desk.no_secret(choices)
        except kit_desk.Fail as e:
            raise ho.Stop(str(e)) from None
        out["choices"] = [" ".join(c.split())[:200] for c in choices.split(";") if c.strip()][:10]
    return out


def note(h, t=None):
    if not h.get("back"):
        return ""
    day, n = dt.date.fromisoformat(h["back"]), len(h.get("choices") or [])
    return f"; back with you {kd.fmt(day)}" + (" (passed)" if day < (t or kd.today()) else "") + (f", with {n} choice{'s' if n != 1 else ''} to make" if n else "")


def due(rows, t, days):
    return sorted((h for h in rows if h.get("back") and h.get("status") not in ("done", "dropped") and dt.date.fromisoformat(h["back"]) <= t + dt.timedelta(days=days)), key=lambda h: h["back"])


def cmd_lent(ho, ident, a):
    if not a.back and a.choices is None:
        raise ho.Stop(f'{ident} lent --back DAY [--choices "THIS; THAT"]')

    def fn(h):
        if h.get("status") in ("done", "dropped"):
            raise ho.Stop(f"{h['id']} is {h['status']}")
        h.update(kept(ho, a.back, a.choices, h))
        return f"{h['id']}{note(h) or ': it stays with ' + h['to']}.".replace(f"{h['id']}; ", f"{h['id']}: ")
    print(ho.change(ident, fn))
    return 0


def cmd_back(ho, a):
    t, n = kd.today(), 0
    for side in [ho.side_of(a)] if ho.side_of(a) else list(ho.SIDES):
        rows = due(ho.load(side)["handoffs"], t, 3660)
        if rows:
            print(f"{side.capitalize()}:")
        for h in rows:
            n += 1
            day = dt.date.fromisoformat(h["back"])
            late = " (that day has passed: is it back?)" if day < t else ""
            print(f"  {kd.fmt(day)}  {h['id']} {kd.clip(h['what'], 80)}, from {h['to']}{late}")
            for c in h.get("choices") or ["(no choice is listed with it)"]:
                print(f"    {c}")
            if h["by"] > h["back"]:
                print(f"    It's due {kd.fmt(dt.date.fromisoformat(h['by']))}, after it comes back, so the end of it is yours.")
    if not n:
        print("No work is lent with a day back. kit-handoffs ID lent --back DAY marks one.")
    return 0


def brief(rows, t, weekly, work):
    """The brief's lines: back by tomorrow, or in the weekly review by the end of the week."""
    got = due(rows, t, 7 if weekly else 1)
    tag = "[work] " if work else ""
    return [f"{tag}Coming back to you: {len(got)}"] + [f"- {tag}{h['id']} {kd.clip(h['what'], 80)}, from {kd.clip(h['to'], 40)}, {kd.fmt(dt.date.fromisoformat(h['back']))}"
                                                       + (f"; to decide: {kd.clip('; '.join(h['choices']), 120)}" if h.get("choices") else "") for h in got] if got else []
