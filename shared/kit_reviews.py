"""kit_reviews: how often each reviewer of Kit's code has been right (1.10.1), for `kit-commands reviews`, so the next review is read with the
right amount of doubt.

  rows(kit)                 [{"review", "of", "kind", "claimed", "held", "part", "note", "yours"}]: the ones that come with Kit (shared/data/reviews.json)
                            and yours (.install/state/code-reviews.json)
  rate(rows)                (how many held, in full or in part, how many were claimed)

  kit-commands reviews [--json]
  kit-commands reviews add "REVIEWER" --kind "KIND OF FAULT" --claimed N --held N [--part N] [--of VERSION] [--note "WHY"] [--write]
                            keeps one more line, or puts it in the place of yours for the same reviewer, version and kind

Counts a person settled by trying each finding, and nothing a reviewer wrote. A small count says little, and it's said when a count is small.
What it can't say: what a review missed. Standard library only.
"""
import json
import pathlib

import kit_desk as desk
import kit_ledger

HERE = pathlib.Path(__file__).resolve().parent
MINE = ".install/state/code-reviews.json"
FEW = 10
USAGE = 'kit-commands reviews [--json] | reviews add "REVIEWER" --kind "KIND" --claimed N --held N [--part N] [--of VERSION] [--note "WHY"] [--write]'


def rows(kit):
    ours = json.loads((HERE / "data" / "reviews.json").read_text(encoding="utf-8"))["reviews"]
    mine = kit_ledger.load(pathlib.Path(kit) / MINE, {}, desk="kit-commands").get("reviews") or []
    return [dict(r, yours=False) for r in ours] + [dict(r, yours=True) for r in mine]


def rate(some):
    return sum(r["held"] + r.get("part", 0) for r in some), sum(r["claimed"] for r in some)


def add(argv):
    import kit_undo
    o = {k: desk.opt(argv, "--" + k) for k in ("kind", "claimed", "held", "part", "of", "note")}
    write = desk.flag(argv, "--write")
    who = " ".join(argv.pop(0).split())[:60] if argv and not argv[0].startswith("-") else ""
    desk.done(argv, USAGE)
    if not (who and o["kind"] and o["claimed"] and o["held"]):
        raise desk.Fail(USAGE)
    n = {k: desk.number(o[k] or "0", "--" + k, 1 if k == "claimed" else 0, 100000, True) for k in ("claimed", "held", "part")}
    if n["held"] + n["part"] > n["claimed"]:
        raise desk.Fail(f"{n['held']} held and {n['part']} in part is more than the {n['claimed']} claimed")
    row = dict(review=who, of=(o["of"] or "").strip()[:20], kind=" ".join(o["kind"].split())[:60], **n)
    if o["note"]:
        row["note"] = " ".join(o["note"].split())[:200]
    said = f"{who}{', of ' + row['of'] if row['of'] else ''}, {row['kind']}: {n['held']} of {n['claimed']} held" + (f", {n['part']} more in part" if n["part"] else "")
    if not write:
        kit_undo.none("a look only")
        print(f"Would keep: {said}. Add --write.")
        return 0
    path = desk.kit() / MINE
    d = desk.load(path, "kit-commands", {"reviews": []}, True)
    key = lambda r: (r["review"].lower(), r.get("of", ""), r["kind"].lower())  # noqa: E731
    had = len(d["reviews"])
    d["reviews"] = [r for r in d["reviews"] if key(r) != key(row)]
    swapped = had != len(d["reviews"])
    d["reviews"].append(row)
    desk.save(path, d, "kit-commands")
    print(f"Kept: {said}" + (", in the place of what was there." if swapped else "."))
    return 0


def cmd(argv):
    argv = list(argv)
    if argv[:1] == ["add"]:
        return add(argv[1:])
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    desk.done(argv, USAGE)
    got = rows(desk.kit())
    if as_json:
        print(json.dumps(got, indent=1))
        return 0
    by = {}
    for r in got:
        by.setdefault(r["review"], []).append(r)
    for who, mine in by.items():
        good, all_ = rate(mine)
        print(f"{who}: {good:,} of {all_:,} held, {round(100 * good / all_)}%" + (f". Only {all_}, so this says little" if all_ < FEW else ""))
        for r in mine:
            g, a = rate([r])
            print(f"    {r['kind']}{' (' + r['of'] + ')' if r.get('of') else ''}: {g:,} of {a:,}, {round(100 * g / a)}%" + (f", {r['part']} of them in part" if r.get("part") else "")
                  + (f". {r['note'][0].upper() + r['note'][1:]}" if r.get("note") else "") + (" [yours]" if r["yours"] else ""))
    print("A finding is counted once somebody tried it on the code. What a review missed isn't here. To add one: " + USAGE.split(" | ")[1].join(("kit-commands ", "")))
    return 0
