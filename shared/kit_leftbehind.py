"""kit_leftbehind: what a command may leave behind, for `kit-commands leaves` (1.9.8).

The table (shared/data/leaves.json, and your own desks' in .install/leaves.d/*.json) says, for each command, the files it changed in
real runs of Kit's tests and how: put in place in one step, written over at its own name, added to at the end, or removed. A stop
halfway can only leave half a file where it was written in place; everywhere else it leaves the old file or the new one, whole.

  load(kit)                 {command: {"runs", "stopped", "files": [[path, [how...], "fails"?]]}}, the shared table first
  rows(entry)               its files, without Kit's own bookkeeping, the riskiest first
  halves(entry)             the ones a stop mid-write could leave half of: written in place, and not a copy of something still elsewhere
  gaps(entry)               (1.9.9) the ones that were missing or empty between two steps of one run: a stop there would have lost them
  lines(name, entry)        the screen
  unsaid(table, registry)   (1.9.9) the registered commands the table can't speak for: no row at all, or a row with no file in it
                            and nothing in the registry ("leaves": "nothing") that says it never writes. [(name, why)]
  did(entry, words)         (1.9.9) what the runs that began with WORDS did, for a rule that lets them through: {"runs", "wrote",
                            "outside", "named", "ran"}; runs 0 when the tests never asked that of it

Every step of every run is watched since 1.9.9 ("steps" in a row is how many): 1.9.8 stopped ten commands dead at each step by hand.
Made by .github/scripts/leaves.py from a listened-to run of the tests; tests/test_leaves_198.py and test_leaves_199.py hold it to
what real runs do. Standard library only.
"""
import json
import pathlib
import re

USAGE = "kit-commands leaves [NAME | --missing] [--json]"
BOOKKEEPING = re.compile(r"^\.install/(?:logs|undo|tmp|cache)/\*\*$|(?:^|/)\.gitignore$")
# Written in place and fine that way: a page or picture made again by asking; a copy of a file that's still where it came from (a
# backup kept before a change, the library's staging folder, an offline pack); the install's own files, which an update copies from a
# release and can go back from; and anywhere outside Kit's folder, which is a place you named (an export, a restore, a repository).
REMADE = re.compile(r"\.(?:html|pdf|png|jpg|jpeg|svg|drawio|vsdx|docx|pptx|xlsx|ics|zip|csv|tsv)$|(?:^|/)files/|^~/|^briefs/(?!pending-)|(?:^|/)drafts/|(?:^|/)answers/"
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


def gaps(entry):
    """[[path, ["gone" or "empty"...]]]: records that were there before a run and after it, and missing or empty between two of its
    steps. Pages and copies made again by asking aren't records."""
    return [g for g in entry.get("gaps") or [] if isinstance(g, list) and len(g) == 2 and not BOOKKEEPING.search(str(g[0])) and not REMADE.search(str(g[0]))]


def stopped(name, table=None, kit=None):
    """What's left if NAME is stopped part-way, in a sentence or two, for its own page (kit-commands show; 1.9.10), and the same as
    data: {"seen": runs watched, "half": [files a stop could leave half written], "between": [[file, how]], "words": [...]}."""
    table = load(kit) if table is None else table
    entry = table.get(name)
    if not entry:
        return {"seen": 0, "half": [], "between": [], "words": ["If it's stopped part-way: no run of it was watched when the tests ran, so what it would leave isn't known."]}
    got, half, between = rows(entry), halves(entry), gaps(entry)
    if not got:
        words = [f"If it's stopped part-way: nothing of yours is touched. In {entry['runs']} runs of the tests it changed only Kit's own logs and undo copies."]
    elif not half and not between:
        words = [f"If it's stopped part-way: each record is left as it was or as it would be, never half ({entry['runs']} runs of the tests were watched"
                 + (f", {entry['steps']} steps of writing" if entry.get("steps") else "") + "). What it writes: " + ", ".join(r[0] for r in got[:6]) + (f" and {len(got) - 6} more" if len(got) > 6 else "") + "."]
    else:
        words = ["If it's stopped part-way: " + "; ".join(([f"a stop mid-write could leave half of {', '.join(r[0] for r in half)}"] if half else [])
                                                           + [f"between two of its steps {g[0]} was {' or '.join(g[1])}, and a stop there would lose it" for g in between]) + "."]
    words.append(f"The whole list: kit-commands leaves {name}")
    return {"seen": entry["runs"], "half": [r[0] for r in half], "between": [[g[0], g[1]] for g in between], "words": words}


NOTHING, NAMED = "nothing", "only what you name"


def unsaid(table, registry):
    """[(command, why)] for the registered commands the table can't speak for. REGISTRY is commands.json's list of entries. A command's
    "leaves" line there is "nothing" (it never writes a file of yours) or "only what you name" (a file or folder its own words point
    at, never a record of Kit's); a line the tests contradict is listed too."""
    out = []
    for e in registry:
        name = e.get("name")
        if not name:
            continue
        line = str(e.get("leaves") or "")
        never, pointed = line.startswith(NOTHING), line.startswith(NAMED)
        row = table.get(name)
        if row is None:
            if not (never or pointed):
                out.append((name, "the tests never ran it where it could be listened to, and nothing says what it leaves"))
            continue
        files, named = rows(row), int(row.get("named") or 0)
        if files:
            if never or pointed:
                out.append((name, f"the registry says it leaves {NOTHING if never else NAMED}, and the tests saw it change " + ", ".join(r[0] for r in files[:3])))
        elif named:
            if never:
                out.append((name, f"the registry says it leaves nothing, and {named} of its runs wrote where they were pointed"))
            elif not pointed:
                out.append((name, f"{named} of its {row['runs']} runs wrote only where they were pointed, and nothing says that's all it writes"))
        elif not (never or pointed):
            out.append((name, f"in {row['runs']} runs of the tests it changed nothing, and nothing says whether it ever does"))
    return out


def did(entry, words):
    """What the runs that began with WORDS did (the whole command for ""): a sum over every use the table has that begins that way."""
    words = " ".join(str(words or "").split())
    got = {"runs": 0, "wrote": False, "outside": False, "named": False, "ran": set()}
    for use, u in (entry.get("uses") or {}).items():
        if not words or use == words or use.startswith(words + " "):
            got["runs"] += int(u.get("runs") or 0)
            for k in ("wrote", "outside", "named"):
                got[k] = got[k] or bool(u.get(k))
            got["ran"] |= set(u.get("ran") or [])
    got["ran"] = sorted(got["ran"])
    return got


def lines(name, entry):
    got = rows(entry)
    if not got:
        return [f"{name}: in {entry['runs']} runs of the tests it changed nothing but Kit's own logs and undo copies."]
    out = [f"{name}: what it changed in {entry['runs']} runs of the tests" + (f" ({entry['stopped']} of them ended with an error or a warning's exit)" if entry.get("stopped") else "") + ":"]
    for r in got:
        how = ", ".join(r[1])
        out.append(f"  {r[0]}: {how}" + ("; also in a run that stopped" if len(r) > 2 else ""))
    half, between = halves(entry), gaps(entry)
    if half:
        out.append(f"A stop mid-write could leave half of: {', '.join(r[0] for r in half)}.")
    for g in between:
        out.append(f"Between two of its steps {g[0]} was {' or '.join(g[1])}: a stop there would have lost it.")
    if not half and not between:
        out.append("A stop halfway leaves each record as it was or as it would be, never half: the ones written in place are pages and copies it makes again."
                   + (f" Each of its {entry['steps']} steps of writing was watched." if entry.get("steps") else ""))
    if entry.get("ran"):
        out.append("It started: " + ", ".join(entry["ran"]) + ".")
    return out


def registry():
    try:
        return json.loads((pathlib.Path(__file__).resolve().parent / "commands.json").read_text(encoding="utf-8")).get("commands") or []
    except (OSError, ValueError, AttributeError):
        return []


def cmd(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, missing = desk.flag(argv, "--json"), desk.flag(argv, "--missing")
    if len(argv) > 1 or (argv and argv[0].startswith("--")) or (missing and argv):
        raise desk.Fail(USAGE)
    table = load(desk.kit())
    if not table:
        raise desk.Fail("the table of what each command changes isn't here (shared/data/leaves.json)")
    if missing:
        got = unsaid(table, registry())
        if as_json:
            print(json.dumps([{"command": n, "why": w} for n, w in got], indent=1))
            return 1 if got else 0
        if not got:
            print("Every registered command has a row with what it changes, or a line that says it never writes.")
            return 0
        print(f"{len(got)} command{'' if len(got) == 1 else 's'} the table can't speak for:")
        for n, w in got:
            print(f"  {n}: {w}")
        print("Each needs a test that makes it write, or a line in shared/commands.json: \"leaves\": \"nothing\", or \"only what you name\".")
        return 1
    if not argv:
        risky = {n: halves(e) for n, e in sorted(table.items())}
        risky = {n: h for n, h in risky.items() if h}
        between = {n: gaps(e) for n, e in sorted(table.items()) if gaps(e)}
        steps = sum(int(e.get("steps") or 0) for e in table.values())
        if as_json:
            print(json.dumps({"commands": len(table), "steps": steps, "in_place": {n: [r[0] for r in h] for n, h in risky.items()},
                              "gaps": {n: [g[0] for g in b] for n, b in between.items()}}, indent=1))
            return 0
        print(f"{len(table)} programs were listened to as the tests ran them. {len(risky)} could leave half a file if stopped mid-write:" if risky
              else f"{len(table)} programs were listened to as the tests ran them. None writes a record in place: a stop halfway leaves the old file or the new one, whole.")
        for n, h in risky.items():
            print(f"  {n}: {', '.join(r[0] for r in h)}")
        if steps:
            print(f"{steps:,} steps of writing were watched, each as a stop there would have found it. " + (f"{len(between)} had a record missing or empty between two steps:" if between
                  else "No record was missing or empty between two of them."))
            for n, b in between.items():
                print(f"  {n}: {', '.join(g[0] + ' (' + ' or '.join(g[1]) + ')' for g in b)}")
        print("One command's rows: kit-commands leaves NAME. The commands the table can't speak for: kit-commands leaves --missing")
        return 0
    name = argv[0]
    said = next((str(e.get("leaves") or "") for e in registry() if e.get("name") == name), "")      # 1.9.9: what the registry says of a command that never writes
    if name not in table:
        if said:
            if as_json:
                print(json.dumps({name: {"leaves": said}}, indent=1))
                return 0
            print(f"{name}: the tests never ran it where it could be listened to. The registry says it leaves {said}.")
            return 0
        near = [n for n in table if name in n][:6]
        raise desk.Fail(f"no rows for {name!r}: the tests never ran it, or it's a shell script" + (f" (did you mean {', '.join(near)}?)" if near else ""))
    if as_json:
        print(json.dumps({name: dict(table[name], **({"leaves": said} if said else {}))}, indent=1))
        return 0
    print("\n".join(lines(name, table[name]) + ([f"The registry says it leaves {said}."] if said else [])))
    return 0
