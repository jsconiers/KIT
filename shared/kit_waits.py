"""kit_waits: a decision to do nothing, kept as one (1.9.12), for `kit-revisit wait`. Work: the waits are in the revisit ledger.

A wait has an owner, what has to stay true for waiting to be right, and what reopens it: an event or a date. All three are required, since
one without them is only something nobody got to. It's due to be looked at again when a condition stops holding or the event comes. Kit
says so, with why, and leaves the wait as it is until you say what was decided.

  cmd_wait(rv, argv)     RV is kit-revisit itself: its conditions, its measures and releases, its ledger
  due(rv)                [(the wait, [why])] for the weekly review

A condition or an event written the way an ADR's trigger is gets checked by itself: "orders per day < 50000" against the last measure, a
date, a vendor release. Anything else is yours to mark: `wait gone`, `wait happened`.
"""
import datetime as dt

import kit_daily as kd
import kit_desk as desk
import kit_ledger

PROG = "kit-revisit"
ADD = f'{PROG} wait add "WHAT ISN\'T BEING DONE" --owner ROLE --while "WHAT HAS TO STAY TRUE" [--while ...] --until "WHAT REOPENS IT, OR A DATE" [--why TEXT]'
USAGE = f'{PROG} wait [due | --all] | add | gone N ["CONDITION"] | happened N | again N --until "EVENT OR DATE" [--while "CONDITION"] | end N --decided "WHAT"'


def holds(rv, text, data, today, rel):
    """(True, False, or None when it's yours to say; why) for something that has to stay true."""
    c = rv.parse(text)
    if c["kind"] == "threshold":
        hit, why = rv.check(c, data, today, rel)
        return (None if why.startswith("no measure") else hit), why
    if c["kind"] == "date":
        d = dt.date.fromisoformat(c["date"])
        return d >= today, f"good until {kd.fmt(d)}" if d >= today else f"{kd.fmt(d)} has passed"
    return None, "yours to check"


def came(rv, text, data, today, rel):
    c = rv.parse(text)
    return rv.check(c, data, today, rel) if c["kind"] != "watch" else (None, "yours to mark")


def whys(rv, w, data, today, rel):
    """Why a wait is due, or [] while it stands."""
    out = [f"no longer holds: {c['text']} (marked {kd.fmt(dt.date.fromisoformat(c['gone']))}{', ' + c['note'] if c.get('note') else ''})" for c in w["while"] if c.get("gone")]
    for c in w["while"]:
        ok, why = holds(rv, c["text"], data, today, rel)
        if ok is False and not c.get("gone"):
            out.append(f"no longer holds: {c['text']} ({why})")
    if w.get("happened"):
        return out + [f"it happened: {w['until']} (marked {kd.fmt(dt.date.fromisoformat(w['happened']))}{', ' + w['note'] if w.get('note') else ''})"]
    hit, why = came(rv, w["until"], data, today, rel)
    return out + ([f"it happened: {w['until']} ({why})"] if hit else [])


def due(rv, data=None):
    data, today = data or rv.load(), kd.today()
    live = [w for w in data.get("waits") or [] if not w.get("ended")]
    if not live:
        return []
    rel = rv.radar_releases()
    return [(w, y) for w in live for y in [whys(rv, w, data, today, rel)] if y]


def _find(d, key):
    k = str(key or "").strip().upper()
    w = next((w for w in d.get("waits") or [] if w["id"] == (k if k.startswith("W") else "W" + k)), None)
    if not w:
        raise desk.Fail(f"no wait {key!r} ({PROG} wait lists them)" if key else "which wait? Its number")
    if w.get("ended"):
        raise desk.Fail(f"{w['id']} ended on {kd.fmt(dt.date.fromisoformat(w['ended']))}: {w['decided']}")
    return w


def _new(rv, d, whiles, until):
    """What the wait rests on, checked: one that has already failed isn't a reason to wait."""
    today, rel = kd.today(), rv.radar_releases()
    for x in whiles + [until]:
        if not rv.parse(x):
            raise desk.Fail("a condition is empty")
    for x in whiles:
        ok, why = holds(rv, x, d, today, rel)
        if ok is False:
            raise desk.Fail(f"\"{x}\" doesn't hold now ({why}), so it can't be the reason to wait")
    hit, why = came(rv, until, d, today, rel)
    if hit:
        raise desk.Fail(f"\"{until}\" has already come ({why}), so it can't be what reopens this")


def _by_itself(rv, w):
    mine = [c["text"] for c in w["while"] if rv.parse(c["text"])["kind"] not in ("threshold", "date")]
    return ((f"Kit can't see for itself whether this still holds: {'; '.join(mine)}. When it doesn't: {PROG} wait gone {w['id']}.\n" if mine else "")
            + (f"Kit can't see for itself when this happens: {w['until']}. When it does: {PROG} wait happened {w['id']}.\n" if rv.parse(w["until"])["kind"] == "watch" else "")).rstrip()


def cmd_wait(rv, argv):
    sub = argv.pop(0) if argv and argv[0] in ("add", "gone", "happened", "again", "end", "due") else "list"
    if sub in ("list", "due"):
        every = desk.flag(argv, "--all")
        desk.done(argv, USAGE)
        return show(rv, sub == "due", every)
    whiles, until = [" ".join(x.split())[:300] for x in desk.many(argv, "--while")], " ".join((desk.opt(argv, "--until") or "").split())[:300]
    owner, why, note, decided = desk.opt(argv, "--owner", ""), desk.opt(argv, "--why", ""), desk.opt(argv, "--note", ""), desk.opt(argv, "--decided", "")
    if any(a.startswith("--") for a in argv):
        raise desk.Fail(USAGE)
    today = kd.today().isoformat()
    if sub == "add":
        what = " ".join(" ".join(argv).split())
        short = [n for n, v in (("what isn't being done", what), ("--owner, who answers for it", owner.strip()), ("--while, at least one thing that has to stay true", [x for x in whiles if x]),
                                ("--until, the event or the date that reopens it", until)) if not v]
        if short:
            raise desk.Fail("a wait needs " + "; ".join(short) + f". Nothing was written down.\n  {ADD}")
        with rv.edit_ledger() as d:
            _new(rv, d, whiles, until)
            w = {"id": kit_ledger.next_id(d, "W", "waits", "last_wait"), "what": what[:300], "owner": owner.strip()[:80], "why": why[:600], "on": today,
                 "while": [{"text": x} for x in whiles], "until": until}
            d.setdefault("waits", []).append(w)
        print(f"{w['id']}: waiting, on purpose: {w['what']}. {w['owner']} answers for it. It's looked at again when {until}, or when this stops being true: {'; '.join(whiles)}.")
        more = _by_itself(rv, w)
        print(more) if more else None
        return 0
    key = argv.pop(0) if argv else ""
    with rv.edit_ledger() as d:
        w = _find(d, key)
        if sub == "gone":
            c = _which(w, " ".join(argv))
            if c.get("gone"):
                raise desk.Fail(f"that was marked already, on {kd.fmt(dt.date.fromisoformat(c['gone']))}: {c['text']}")
            c.update(gone=today, note=note[:300])
            said = f"{w['id']}: marked: no longer holds: {c['text']}. It's due to be looked at again by {w['owner']}: {w['what']}."
        elif argv:
            raise desk.Fail(USAGE)
        elif sub == "happened":
            if w.get("happened"):
                raise desk.Fail(f"that was marked already, on {kd.fmt(dt.date.fromisoformat(w['happened']))}")
            w.update(happened=today, note=note[:300])
            said = f"{w['id']}: marked: it happened: {w['until']}. It's due to be looked at again by {w['owner']}: {w['what']}."
        elif sub == "end":
            if not decided.strip():
                raise desk.Fail(f'{PROG} wait end {w["id"]} --decided "WHAT WAS DECIDED"')
            w.update(ended=today, decided=decided.strip()[:600])
            said = f"{w['id']}: the wait is over: {w['decided']}"
        else:
            if not until:
                raise desk.Fail(f'{PROG} wait again {w["id"]} --until "WHAT REOPENS IT NOW, OR A DATE" [--while "WHAT HAS TO STAY TRUE"]')
            keep = whiles or [c["text"] for c in w["while"] if not c.get("gone")]
            if not keep:
                raise desk.Fail("nothing it rested on still holds: say what does, with --while")
            _new(rv, d, keep, until)
            w.setdefault("before", []).append({"until": w["until"], "while": w["while"], "happened": w.pop("happened", ""), "note": w.pop("note", ""), "looked": today})
            w.update({"while": [{"text": x} for x in keep], "until": until})
            said = f"{w['id']}: looked at again, and still waiting: {w['what']}. Next: {until}."
    print(said)
    return 0


def _which(w, words):
    rows = w["while"]
    if not words:
        if len(rows) == 1:
            return rows[0]
        raise desk.Fail("which one no longer holds? " + "; ".join(f"{i}. {c['text']}" for i, c in enumerate(rows, 1)))
    if words.isdigit():
        if not 1 <= int(words) <= len(rows):
            raise desk.Fail(f"{w['id']} has {desk.plural(len(rows), 'condition')}")
        return rows[int(words) - 1]
    hits = [c for c in rows if words.lower() in c["text"].lower()]
    if len(hits) != 1:
        raise desk.Fail(f"{len(hits) or 'no'} condition{'s' if len(hits) != 1 else ''} of {w['id']} match{'es' if len(hits) == 1 else ''} {words!r}: " + "; ".join(f"{i}. {c['text']}" for i, c in enumerate(rows, 1)))
    return hits[0]


def show(rv, only_due, every):
    data, today = rv.load(), kd.today()
    late = {w["id"]: y for w, y in due(rv, data)}
    rows = [w for w in data.get("waits") or [] if (every or not w.get("ended")) and (not only_due or w["id"] in late)]
    if not rows:
        print("No wait is due to be looked at again." if only_due else f"No decision to wait is written down.\n  {ADD}")
        return 0
    rel = rv.radar_releases()
    for w in sorted(rows, key=lambda w: (bool(w.get("ended")), w["id"] not in late, w["on"])):
        print(f"{w['id']}. {w['what']}\n     {w['owner']}, waiting since {kd.fmt(dt.date.fromisoformat(w['on']))}" + (f": {w['why']}" if w["why"] else ""))
        if w.get("ended"):
            print(f"     over, {kd.fmt(dt.date.fromisoformat(w['ended']))}: {w['decided']}")
            continue
        for x in late.get(w["id"], []):
            print(f"     DUE, {x}")
        for i, c in enumerate(w["while"], 1):
            ok, why = holds(rv, c["text"], data, today, rel)
            if not c.get("gone") and ok is not False:
                print(f"     while {i}. {c['text']} ({why})")
        if not any(x.startswith("it happened") for x in late.get(w["id"], [])):
            print(f"     until {w['until']} ({came(rv, w['until'], data, today, rel)[1]})")
    if late:
        print(f"{desk.plural(len(late), 'wait')} to look at again. What happens next is yours: {PROG} wait end N --decided \"WHAT\", or wait again N --until \"EVENT OR DATE\".")
    return 1 if only_due else 0
