"""kit_asking: what Kit wants to ask you, three a day and no more (1.9.6), for kit-approvals three and its lines in the brief.

  pick(groups, state, day, n)    the N to ask today: [(group, what, how)], and how many wait. The same ones all day, and one you've passed
                                 over three days running gives its place to the next, and comes back after a week

The most useful first: what's stopped until you answer, then what others wait on, then what only tidies Kit. A digest of each question
is kept, never its words. Standard library only.
"""
import datetime as dt
import hashlib
import json
import pathlib

ORDER = ["Ledgers Kit can't read", "Texts held or not sent", "Changes waiting for a text-back code", "Meeting actions", "Commitments to confirm", "Held times to settle",
         "Tools held from unattended runs", "Lessons to approve", "Brief tuning"]
STATE = ".install/state/asked-today.json"


def _id(group, what):
    return hashlib.sha256(f"{group}|{what}".encode("utf-8")).hexdigest()[:12]


def pick(groups, state, day, n=3):
    rank = {g: i for i, g in enumerate(ORDER)}
    rows = [(rank.get(g, len(ORDER)), i, g, w, h) for g, items in groups for i, (w, h) in enumerate(items)]
    rows.sort(key=lambda r: r[:2])
    ids = {_id(r[2], r[3]): r for r in rows}
    asked = {k: v for k, v in (state.get("asked") or {}).items() if k in ids}
    today = [k for k in state.get("today", []) if k in ids] if state.get("day") == day.isoformat() else []
    if state.get("day") != day.isoformat():
        def resting(k):
            a = asked.get(k)
            return a and a["times"] >= 3 and (day - dt.date.fromisoformat(a["last"])).days < 7
        for k in ids:
            if len(today) == n:
                break
            if not resting(k):
                today.append(k)
        for k in today:
            a = asked.get(k) or {"times": 0, "last": day.isoformat()}
            again = a["times"] >= 3
            asked[k] = {"times": 1 if again else a["times"] + 1, "last": day.isoformat()}
        state = {"day": day.isoformat(), "asked": asked, "today": today}
    return [ids[k][2:] for k in today], len(rows) - len(today), state


def load(kit):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def today_s(kit, groups, day, n=3, keep=True):
    import kit_save
    was = load(kit)
    rows, rest, state = pick(groups, was, day, n)
    if keep and state != was:
        kit_save.as_json(pathlib.Path(kit) / STATE, state, 0o600)
    return rows, rest
