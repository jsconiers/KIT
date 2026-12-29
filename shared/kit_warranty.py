"""kit_warranty: a warranty about to end, with something wrong (1.9.11): the warranties Kit has on record, set against the repairs that
aren't done, for kit-household claims. A desk of your own can use its parts.

  on_lists(kit, prog)            the warranties on kit-expiry's two lists (what expires, and benefits), as [{"what", "ends", "from"}];
                                 "ends" is a day, or None when none is written down. A list that can't be read stops the command
  label(name)                    what a warranty's name says it's on: "Warranty R-1: kettle (Shop)" is a kettle
  left(ends)                     "15 days left", "ends today", or "OVER since ..."
  cmd_claims(hh, argv)           kit-household claims [--days 60]

A match by name says what a note is about, never that the warranty covers it: Kit doesn't read the terms. Reads only. Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_desk as desk
import kit_ledger
import kit_same

SOON = 60


def day(text):
    """A day as a ledger keeps it, or None for none, or one that isn't a day."""
    try:
        return dt.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def label(name):
    s = re.sub(r"(?i)^\s*warranty\s+[\w-]*\d[\w-]*\s*:\s*(.*?)(?:\s*\([^()]*\))?\s*$", r"\1", str(name or ""))
    s = re.sub(r"(?i)\b(?:(?:extended|limited|manufacturer'?s?)\s+)*(?:warranty|warranties|guarantee|protection plan|service plan)\b(?:\s*(?::|\b(?:on|for)\b(?:\s+the\b)?))?", " ", s)
    return " ".join(s.split()).strip(" -:,")


def on_lists(kit, prog):
    out = []
    for r in kit_ledger.load(kit / "expiry.json", {"items": []}, desk=prog).get("items") or []:
        if isinstance(r, dict) and (str(r.get("kind") or "").lower() == "warranty" or re.search(r"(?i)\bwarranty\b", str(r.get("name") or ""))):
            out.append({"what": label(r.get("name")), "ends": day(r.get("expires")), "from": "kit-expiry"})
    for r in kit_ledger.load(kit / "money" / "benefits.json", {"rows": []}, desk=prog).get("rows") or []:
        if isinstance(r, dict) and r.get("kind") == "warranty" and not r.get("done"):
            out.append({"what": label(r.get("what")), "ends": day(r.get("last")), "from": "kit-expiry benefits"})
    return [w for w in out if w["what"]]


def left(ends):
    n = (ends - kd.today()).days
    return "ends today" if not n else f"{desk.plural(n, 'day')} left" if n > 0 else f"OVER since {kd.fmt(ends)}"


def days_opt(argv):
    return desk.number(desk.opt(argv, "--days", str(SOON)), "--days", 1, 3650, True)


def about(repair, wars):
    """[(warranty, "yes" or "maybe")] for the ones a repair may be on. What's being fixed names the thing; where it is only suggests it
    ("the cabinet under the dishwasher"). Of two that fit, the fuller name wins ("water heater" over "heater"); two of one name in two
    rooms are told apart by the room, or asked about."""
    fit = [(w, kit_same.named(w["what"], repair["what"]) or ("maybe" if kit_same.named(w["what"], repair.get("where")) else "")) for w in wars]
    fit = [(w, how) for w, how in fit if how]
    sure = [w for w, how in fit if how == "yes"]
    if not sure:
        return fit
    words = lambda w: set(kit_same.names(w["what"]))  # noqa: E731
    sure = [w for w in sure if not any(words(w) < words(o) for o in sure)]
    said = f"{repair['what']} {repair.get('where') or ''}"
    here = [w for w in sure if w.get("room") and kit_same.named(w["room"], said) == "yes"]
    if here:
        sure = [w for w in sure if w in here or not w.get("room")]
    one = len({w["id"] for w in sure if w.get("id")}) <= 1
    return [(w, "yes" if one else "maybe") for w in sure]


def cmd_claims(hh, argv):
    argv = list(argv)
    within = days_opt(argv)
    desk.done(argv, "kit-household claims [--days 60]")
    t, d = kd.today(), hh.load()
    repairs = [r for r in d.get("repairs", []) if not r.get("done")]
    if not repairs:
        print('No repair is written down that isn\'t done, so there\'s nothing to claim for. Write one: kit-household repair "WHAT\'S BEING FIXED" --on DAY')
        return 0
    wars = []
    for x in d["things"]:
        m = x.get("manual") or {}
        if m.get("until") or m.get("terms"):
            wars.append({"what": x["thing"], "room": x.get("room", ""), "id": x["id"], "ends": day(m.get("until")), "from": "kit-household manuals", "terms": m.get("terms", ""),
                         "serial": bool(x.get("serial"))})
    for w in on_lists(desk.kit(), hh.PROG):
        if not any(set(kit_same.names(w["what"])) == set(kit_same.names(o["what"])) and w["ends"] == o["ends"] for o in wars):     # one warranty on two lists is said once
            wars.append(w)
    if not wars:
        print(f"{desk.plural(len(repairs), 'repair')} not done, and no warranty on record: kit-household manual \"THING\" --warranty-until DAY")
        return 0
    now, ask, undated, later, over, bare = [], [], [], 0, 0, []
    for r in sorted(repairs, key=lambda r: r.get("on") or ""):
        fit = about(r, wars)
        if not fit:
            bare.append(r)
        for w, how in fit:
            thing = w["what"] + (f" ({w['room']})" if w.get("room") else "")
            note = f"repair {r['id']}, \"{r['what']}\""
            if w["ends"] is None:
                undated.append(f"- {thing}: a warranty with no end date" + (f" ({w['terms']})" if w.get("terms") else "") + f", and {note}" + ("" if how == "yes" else ", if that's what it's about") + ": find the date before it's fixed.")
                continue
            n = (w["ends"] - t).days
            if n < 0:
                over += 1
                continue
            if n > within:
                later += 1
                continue
            on, visit = day(r.get("on")), ""
            if on:
                visit = (f", with a visit on {kd.fmt(on)}" + (", AFTER THE WARRANTY ENDS" if on > w["ends"] else "") if on >= t else f", whose visit was {kd.fmt(on)} and isn't marked done")
            tail = f"warranty to {kd.fmt(w['ends'])}, {left(w['ends'])}" + (f" ({w['terms']})" if w.get("terms") else "") + f", from {w['from']}"
            if how == "yes":
                now.append((w["ends"], f"- {thing}: {tail}. Open: {note}{visit}. Claim first, before anyone else works on it."
                            + ("" if w.get("serial", True) else " No serial number is written down, and a claim asks for it.")))
            else:
                ask.append((w["ends"], f"- Is {note} about the {thing}? Its {tail}{visit}. If it is, claim first."))
    for head, rows in (("Claim first:", now), ("Kit can't tell:", ask)):
        if rows:
            print("\n".join([head] + [ln for _d, ln in sorted(rows, key=lambda x: x[0])]))
    if undated:
        print("\n".join(["No end date:"] + undated))
    if not (now or ask):
        print(f"No open repair is on something whose warranty ends within {desk.plural(within, 'day')}" + (", as far as the dates written down say." if undated else "."))
    if later:
        print(f"{later} more on a warranty that runs longer than that (--days N looks further).")
    if over:
        print(f"{over} on a warranty that's already over.")
    if bare:
        print("No warranty on record for: " + "; ".join(f"{r['id']}. {r['what']}" for r in bare) + ".")
    if now or ask:
        print("Kit matches by name and doesn't read the terms: check that the warranty covers it.")
    return 1 if now or ask else 0
