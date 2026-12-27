"""kit_leftbehind: what a command may leave behind, for `kit-commands leaves` (1.9.8).

The table (shared/data/leaves.json, and your own desks' in .install/leaves.d/*.json) says, for each command, the files it changed in
real runs of Kit's tests and how: put in place in one step, written over at its own name, added to at the end, or removed. A stop
halfway can only leave half a file where it was written in place; everywhere else it leaves the old file or the new one, whole.

  load(kit)                 {command: {"runs", "stopped", "files": [[path, [how...], "fails"?]]}}, the shared table first
  rows(entry)               its files, without Kit's own bookkeeping, the riskiest first
  halves(entry)             the ones a stop mid-write could leave half of: written in place, and not a copy of something still elsewhere
  lines(name, entry)        the screen

Made by .github/scripts/leaves.py from a listened-to run of the tests; tests/test_leaves_198.py holds it to what real runs do.
Standard library only.
"""
import json
import pathlib
import re

USAGE = "kit-commands leaves [NAME] [--json]"
BOOKKEEPING = re.compile(r"^\.install/(?:logs|undo|tmp|cache)/\*\*$|(?:^|/)\.gitignore$")
# Written in place and fine that way: a page or picture made again by asking; a copy of a file that's still where it came from (a
# backup kept before a change, the library's staging folder, an offline pack); the install's own files, which an update copies from a
# release and can go back from; and anywhere outside Kit's folder, which is a place you named (an export, a restore, a repository).
REMADE = re.compile(r"\.(?:html|pdf|png|jpg|jpeg|svg|docx|pptx|xlsx|ics|zip|csv|tsv)$|(?:^|/)files/|^~/|^briefs/(?!pending-)|(?:^|/)drafts/"
                    r"|^\.install/(?:backups|library|kit|platform|shared|releases|agents|tests)/|^\.install/(?:[A-Z]+\.md|VERSION(?:\.json)?)$|^offline/")
ORDER = {"in place": 0, "appended": 1, "made": 2, "removed": 3, "database": 4, "replaced": 5}


def load(kit=None):
    here = pathlib.Path(__file__).resolve().parent
    out = {}
    files = [here / "data" / "leaves.json"]
    extra = pathlib.Path(kit) / ".install" / "leaves.d" if kit else None
    files += sorted(extra.glob("*.json")) if extra and extra.is_dir() else []
    for f in files:
        try:
            got = json.loads(f.read_text(encoding="utf-8")).get("commands") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for name, entry in got.items():
            if isinstance(entry, dict) and isinstance(entry.get("files"), list):
                out.setdefault(name, entry)
    return out


def rows(entry):
    got = [r for r in entry["files"] if isinstance(r, list) and len(r) >= 2 and not BOOKKEEPING.search(str(r[0]))]
    return sorted(got, key=lambda r: (min(ORDER.get(h, 9) for h in r[1]) if r[1] else 9, r[0]))


def halves(entry):
    return [r for r in rows(entry) if "in place" in r[1] and not REMADE.search(r[0])]


def lines(name, entry):
    got = rows(entry)
    if not got:
        return [f"{name}: in {entry['runs']} runs of the tests it changed nothing but Kit's own logs and undo copies."]
    out = [f"{name}: what it changed in {entry['runs']} runs of the tests" + (f" ({entry['stopped']} of them ended with an error or a warning's exit)" if entry.get("stopped") else "") + ":"]
    for r in got:
        how = ", ".join(r[1])
        out.append(f"  {r[0]}: {how}" + ("; also in a run that stopped" if len(r) > 2 else ""))
    half = halves(entry)
    if half:
        out.append(f"A stop mid-write could leave half of: {', '.join(r[0] for r in half)}.")
    else:
        out.append("A stop halfway leaves each record as it was or as it would be, never half: the ones written in place are pages and copies it makes again.")
    return out


def cmd(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    if len(argv) > 1 or (argv and argv[0].startswith("--")):
        raise desk.Fail(USAGE)
    table = load(desk.kit())
    if not table:
        raise desk.Fail("the table of what each command changes isn't here (shared/data/leaves.json)")
    if not argv:
        risky = {n: halves(e) for n, e in sorted(table.items())}
        risky = {n: h for n, h in risky.items() if h}
        if as_json:
            print(json.dumps({"commands": len(table), "in_place": {n: [r[0] for r in h] for n, h in risky.items()}}, indent=1))
            return 0
        print(f"{len(table)} programs were listened to as the tests ran them. {len(risky)} could leave half a file if stopped mid-write:" if risky
              else f"{len(table)} programs were listened to as the tests ran them. None writes a record in place: a stop halfway leaves the old file or the new one, whole.")
        for n, h in risky.items():
            print(f"  {n}: {', '.join(r[0] for r in h)}")
        print("One command's rows: kit-commands leaves NAME")
        return 0
    name = argv[0]
    if name not in table:
        near = [n for n in table if name in n][:6]
        raise desk.Fail(f"no rows for {name!r}: the tests never ran it, or it's a shell script" + (f" (did you mean {', '.join(near)}?)" if near else ""))
    if as_json:
        print(json.dumps({name: table[name]}, indent=1))
        return 0
    print("\n".join(lines(name, table[name])))
    return 0
