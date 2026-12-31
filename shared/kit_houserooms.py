"""kit_houserooms: a room's earlier names, so an old invoice is still found (kit-household renamed; 1.10).

  cmd_renamed(hh, argv)     renamed ["HOME OFFICE" --was "NURSERY" [--on WHEN]] | renamed drop N
  known(d, name)            every name the room called NAME has had, NAME first
  ways(kit, text)           TEXT said each way a room in it has been called, TEXT first: for a search
  fits(d, want, room)       whether ROOM is the one asked for, by any of its names

The names are kept with the house's own records (household/, private). No record or file is renamed.
"""
import pathlib
import re

import kit_daily as kd
import kit_desk as desk


def _flat(s):
    return " ".join(str(s or "").lower().split())


def known(d, name):
    """Newest first. A room renamed twice has all three, whichever is asked for."""
    out, more = [_flat(name)], True
    while more:
        more = False
        for r in d.get("renamed", []):
            pair = {_flat(r["now"]), _flat(r["was"])}
            if pair & set(out) and not pair <= set(out):
                out += sorted(pair - set(out))
                more = True
    return out


def fits(d, want, room):
    want, room = _flat(want), _flat(room)
    return want in room or any(n == room for r in d.get("renamed", []) if want in (_flat(r["now"]), _flat(r["was"])) for n in known(d, want))


def ways(kit, text):
    import kit_ledger
    f = pathlib.Path(kit) / "household" / "house.json"
    if not f.exists():
        return [text]
    d, out = kit_ledger.load(f, {}, desk="kit-household"), [_flat(text)]
    names = {_flat(x) for r in d.get("renamed", []) for x in (r["now"], r["was"])}
    for n in sorted(names, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", out[0]):
            out += [re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", lambda _m, o=o: o, out[0]) for o in known(d, n)[1:]]
            break
    return list(dict.fromkeys(out))


def cmd_renamed(hh, argv):
    argv = list(argv)
    was, on = desk.opt(argv, "--was"), desk.opt(argv, "--on", "")
    usage = 'kit-household renamed "HOME OFFICE" --was "NURSERY" [--on 2025-06] | renamed ["ROOM"] | renamed drop N'
    d = hh.load(bool(was) or argv[:1] == ["drop"])
    rows = d.setdefault("renamed", [])
    if argv[:1] == ["drop"]:
        if len(argv) != 2:
            raise desk.Fail(usage)
        row = next((r for r in rows if str(r["id"]) == argv[1].lstrip("#")), None)
        if not row:
            raise desk.Fail(f"no earlier name {argv[1]}")
        rows.remove(row)
        hh.save(d)
        print("Dropped.")
        return 0
    now = " ".join(" ".join(argv).split())[:60]
    if was:
        was = " ".join(was.split())[:60]
        if not now or not was or _flat(now) == _flat(was):
            raise desk.Fail(usage)
        if on and not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", on):
            on = desk.day_of(on, past=True).isoformat()
        if not any((_flat(r["now"]), _flat(r["was"])) == (_flat(now), _flat(was)) for r in rows):
            d["renamed_last"] = max([d.get("renamed_last", 0)] + [r["id"] for r in rows]) + 1
            rows.append({"now": now, "was": was, "on": on, "id": d["renamed_last"]})
            hh.save(d)
    mine = [r for r in rows if not now or _flat(now) in known(d, r["now"])]
    if not mine:
        print(f'No earlier name written down{" for " + now if now else ""}: kit-household renamed "Home office" --was "Nursery" --on 2025-06')
        return 0
    for r in mine:
        print(f"  {r['id']}. {r['now']}, once {r['was']}" + (f", until {kd.fmt(desk.day_of(r['on'], past=True)) if len(r['on']) == 10 else r['on']}" if r["on"] else ", no date noted"))
    again = sorted({r["was"] for r in rows if any(_flat(o["now"]) == _flat(r["was"]) for o in rows)})
    if again:
        print(f"  {', '.join(again)} is a room's name now and was a room's name before, so a search by it can find either: go by the paper's date.")
    if now:
        names = known(d, now)
        old = {}
        for key, word in (("things", "in the inventory"), ("finishes", "among the finishes")):
            for x in d.get(key, []):
                if _flat(x.get("room")) in names and _flat(x["room"]) != _flat(mine[0]["now"]):
                    old[f"{word} as {x['room']}"] = old.get(f"{word} as {x['room']}", 0) + 1
        for w, n in old.items():
            print(f"  {n} {w}: they're found by either name.")
        print("  Looking for a paper about it? Search each name: " + ", ".join(f'"{n}"' for n in names) + ".")
    return 0
