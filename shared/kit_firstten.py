"""kit_firstten: the one thing you'll need first tomorrow, left tonight (1.9.6), for kit-wrap first.

  leave(kit, what, open_, day)   kept in .install/state/first-ten.json, owner-only: one at a time, for one day
  waiting(kit, day)              it, while DAY hasn't passed, or None
  lines(row)                     how the wrap and the morning brief say it

It's yours alone: never in a text, and never on a page that's published. Standard library only.
"""
import datetime as dt
import json
import pathlib

STATE = ".install/state/first-ten.json"


def leave(kit, what, open_, day):
    import kit_desk as desk
    import kit_save
    desk.no_secret(what, open_)
    kit_save.as_json(pathlib.Path(kit) / STATE, {"what": what, "open": open_, "for": day.isoformat()}, 0o600)


def waiting(kit, day):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("what") and dt.date.fromisoformat(d["for"]) >= day else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def lines(d):
    return [f"**{d['what']}** (you left this)"] + ([f"Open: {d['open']}"] if d.get("open") else [])


def cmd(next_day, argv):
    """kit-wrap first ["WHAT" [--open "FILE, LINK, OR NUMBER"] [--for DAY]] | first --clear | first --brief"""
    import kit_daily as kd
    import kit_day
    import kit_desk as desk
    kit = desk.kit()
    open_, on = desk.opt(argv, "--open", ""), desk.opt(argv, "--for")
    clear, brief = desk.flag(argv, "--clear"), desk.flag(argv, "--brief")
    what = " ".join(" ".join(argv).split())
    if what.startswith("--"):
        raise desk.Fail('kit-wrap first "WHAT" [--open "FILE, LINK, OR NUMBER"] [--for DAY]')
    t = kd.today()
    if brief:
        d = waiting(kit, t)
        if d and d["for"] == t.isoformat():
            print("Start with this\n- " + lines(d)[0] + "".join(f"\n  - {x}" for x in lines(d)[1:]))
        return 0
    if clear:
        try:
            (kit / STATE).unlink()
            print("Cleared.")
        except OSError:
            print("Nothing was left.")
        return 0
    if not what:
        d = waiting(kit, t)
        print(f"For {kd.fmt(dt.date.fromisoformat(d['for']))}: " + "; ".join(lines(d)).replace("**", "") if d else 'Nothing left for the morning: kit-wrap first "WHAT" --open "FILE, LINK, OR NUMBER"')
        return 0
    day = kit_day.read(on, t, False) if on else next_day
    if not day or day < t:
        raise desk.Fail(kit_day.no(on) if not day else "that day has passed")
    leave(kit, what[:160], open_[:300], day)
    print(f"Left for {kd.fmt(day)}, on top of the brief: {what}" + (f" ({open_})" if open_ else ""))
    return 0
