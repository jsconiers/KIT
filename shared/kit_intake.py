"""kit_intake: a fairness check for project intake (1.9.13), for `kit-wsjf intake`.

  items(text, day)       [{"number", "team", "kind", "days", "waiting", "why_not"}] from the demand register's tables
  group(rows, by)        [{"name", "n", "waiting", "median", "at_least", "low", "high", "still", "mostly"}], the longest median first

The days from the date a request came in to its first review, by team and by kind. One still waiting counts as waiting so far, so its
number can only grow; where that could move a median, the median says "at least". One closed with no review, or whose dates can't be
read, is counted apart. It reads only the team, the kind, the status, the number, and the two dates: never a requester, an owner, or a
title. A number is shown only when it reads as one ("DMND0001234"): a column called Request may hold the title, and then it's the row's place in the
table (1.10). A difference isn't proof of unfairness: it doesn't know how hard a request was or what was asked back. Read only.
"""
import json
import re

import kit_daily as kd
import kit_desk as desk
import kit_mdtable

PERSON = re.compile(r"(?i)\b(?:requester|requestor|requested by|submitter|owner|contact|name|assignee|reviewer|manager|lead|by)\b")
HEADS = {
    "team": re.compile(r"(?i)\b(?:team|group|department|dept|division|business unit|unit|business area|org(?:anization)?)\b"),
    "kind": re.compile(r"(?i)\b(?:kind|type|category|class)\b"),
    "came": re.compile(r"(?i)\b(?:received|submitted|raised|opened|created|requested|logged|came in|request date|intake date|date in)\b"),
    "seen": re.compile(r"(?i)\b(?:first review(?:ed)?|review(?:ed)?|triaged?|first looked?(?: at)?|first response|assessed)\b"),
    "status": re.compile(r"(?i)^(?:status|state)$"),
    "number": re.compile(r"(?i)^(?:#|no\.?|number|id|demand|ticket|request)(?: (?:#|no\.?|number|id))?$"),
}
NUMBER = re.compile(r"\[?((?:[A-Za-z]{1,10}[-_#]?|#)?\d[\d.-]*[A-Za-z]?)\]?(?:\([^)]*\))?")          # an identifier, or a link to one; never words
CLOSED = re.compile(r"(?i)^(?:closed|resolved|cancell?ed|completed?|done|rejected|withdrawn|declined)\b")
NONE = re.compile(r"(?i)^(?:|-+|–|—|n/?a|none|no|not yet|pending|waiting|tbd|to come|open)$")


def items(text, day):
    """The register's requests; and whether a table has both dates."""
    out, seen = [], False
    for t in kit_mdtable.tables(text):
        at = {}
        for k in ("status", "number", "seen", "came", "team", "kind"):
            at[k] = next((i for i, h in enumerate(t.head) if HEADS[k].search(h.strip(" *`")) and i not in at.values() and (k in ("seen", "came", "number") and not re.search(r"(?i)\bby\b", h) or not PERSON.search(h))), None)
        if at["came"] is None or at["seen"] is None:
            continue
        seen = True
        named = [i for i, h in enumerate(t.head) if HEADS["number"].search(h.strip(" *`")) and i not in [n for k, n in at.items() if k != "number"]]
        at["number"] = next((i for i in named if any(NUMBER.fullmatch(cells[i].strip(" *`")) for cells in t.rows)), None)
        for i, cells in enumerate(t.rows, 1):
            if not any(c.strip() for c in cells):
                continue
            c = {k: cells[n].strip(" *`[]") if n is not None else "" for k, n in at.items()}
            number = NUMBER.fullmatch(cells[at["number"]].strip(" *`")) if at["number"] is not None else None
            came, first = kd.parse_date(c["came"]), kd.parse_date(c["seen"])
            r = {"number": number.group(1) if number else f"row {i}", "team": c["team"] or "no team given", "kind": c["kind"] or "no kind given", "days": None, "waiting": False, "why_not": ""}
            if not came:
                r["why_not"] = "no date it came in that Kit can read"
            elif came > day:
                r["why_not"] = "the date it came in is still ahead"
            elif first and first < came:
                r["why_not"] = "its first review is dated before it came in"
            elif first and first <= day:
                r["days"] = (first - came).days
            elif not first and not NONE.match(c["seen"]):
                r["why_not"] = "its first review isn't a date Kit can read"
            elif CLOSED.match(c["status"]):
                r["why_not"] = "closed with no first review recorded"
            else:
                r["days"], r["waiting"] = (day - came).days, True
            out.append(r)
    return out, seen


def median(rows):
    """(the median days, whether it can only be a floor): a request still waiting may yet pass the middle."""
    v = sorted((r["days"], r["waiting"]) for r in rows)
    n = len(v)
    mid = (v[(n - 1) // 2][0] + v[n // 2][0]) / 2
    return mid, any(w and d <= v[n // 2][0] for d, w in v)


def group(rows, by):
    out, other = [], "kind" if by == "team" else "team"
    names = {}
    for r in rows:
        if r["days"] is not None:
            names.setdefault(" ".join(r[by].lower().split()), []).append(r)
    for g in names.values():
        mid, floor = median(g)
        most = {}
        for r in g:
            most[r[other]] = most.get(r[other], 0) + 1
        top = max(sorted(most), key=lambda k: most[k])
        high = max(g, key=lambda r: (r["days"], r["waiting"]))
        out.append({"name": g[0][by], "n": len(g), "waiting": sum(r["waiting"] for r in g), "median": mid, "at_least": floor, "low": min(r["days"] for r in g), "high": high["days"], "still": high["waiting"],
                    "mostly": f"{most[top]} of {len(g)} {top}" if most[top] * 2 > len(g) and not top.startswith("no ") else ""})
    return sorted(out, key=lambda g: (-g["median"], g["name"].lower()))


def _line(g):
    return (f"{g['name']}: {desk.plural(g['n'], 'request')}, median {'at least ' if g['at_least'] else ''}{desk.plural(g['median'], 'day') if g['median'] != int(g['median']) else desk.plural(int(g['median']), 'day')}, "
            f"range {g['low']} to {g['high']}{' so far' if g['still'] else ''}" + (f", {g['waiting']} still waiting" if g["waiting"] else "") + (f" ({g['mostly']})" if g["mostly"] else ""))


def cmd_intake(argv, register_path):
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    path = register_path(desk.opt(argv, "--register"))
    under = desk.opt(argv, "--under") or "5"
    if argv or not under.isdigit() or int(under) < 2:
        raise desk.Fail("kit-wsjf intake [--register FILE] [--under N, 2 or more] [--json]")
    under = int(under)
    if not path or not path.exists():
        raise desk.Fail("no demand register (demands/REGISTER.md in the library root, or the Register line in memory/context/demands.md; --register FILE)")
    rows, seen = items(kd.read(path), kd.today())
    if not seen:
        raise desk.Fail(f"{path.name} has no table with both dates: a column for when a request came in (Received, Submitted, Opened) and one for its first review (First review, Triaged). Team and Kind columns say who and what")
    good, bad = [r for r in rows if r["days"] is not None], [r for r in rows if r["days"] is None]
    found = {by: group(rows, by) for by in ("team", "kind")}
    apart = {}
    for r in bad:
        apart.setdefault(r["why_not"], []).append(r)
    if as_json:
        for by in found:
            for g in found[by]:
                g["ranked"] = g["n"] >= under
        print(json.dumps({"as_of": kd.today().isoformat(), "requests": len(good), "still_waiting": sum(r["waiting"] for r in good), "under": under, "by_team": found["team"], "by_kind": found["kind"],
                          "not_counted": {why: [r["number"] for r in g] for why, g in apart.items()}}, indent=1, ensure_ascii=False))
        return 0
    if not good:
        print("No request in the register has dates to count.")
    else:
        everyone = dict(group([dict(r, team="All") for r in rows], "team")[0], mostly="")
        print(f"Days from a request to its first review, as of {kd.fmt(kd.today())}. {_line(everyone)}.")
        for by in ("team", "kind"):
            big, small = [g for g in found[by] if g["n"] >= under], [g for g in found[by] if g["n"] < under]
            print(f"By {by}, the longest median first:" if big else f"By {by}:")
            for i, g in enumerate(big, 1):
                print(f"  {i}. {_line(g)}")
            if small:
                print(f"  Fewer than {under}, so not ranked:")
                for g in sorted(small, key=lambda g: g["name"].lower()):
                    print(f"     {_line(g)}")
    for why, g in apart.items():
        print(f"Not counted, {why}: {len(g)} ({', '.join(r['number'] for r in g[:12])}{', ...' if len(g) > 12 else ''})")
    if good:
        print("Calendar days; a request still waiting counts as waiting so far. A longer wait isn't proof of unfairness: the register doesn't say how hard a request was or what was asked back.")
    return 0
