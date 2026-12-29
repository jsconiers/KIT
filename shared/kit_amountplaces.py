"""kit_amountplaces: every other place Kit keeps an amount (1.9.11), for `kit-privacy amounts`. It reads, and changes nothing.

What a thing costs you and what you're owed are kept in money/ (kit_amounts), a folder texted questions and chats can't read. An amount
can sit in plenty of other files: a renewal from before the move, a trip's booking, a note, a journal. This goes through Kit's folder
and names each one, so you can move it or leave it on purpose:

  the file, the field it's in, and how many there are. Never an amount, and nothing else from the file.

  find(kit)     {"rows": [{"file", "files", "field", "count", "sure", "open"}], "unread": [(file, why)], "other": {suffix: n}, ...}

A field is one by its name (cost, amount, refund, balance, ...) with a number in it, or by its value ($40 written anywhere, whatever
the field's called). A name that could mean something else (total, value, limit) with a bare number is listed apart, as only a maybe.
A dated run of files (a journal a day) is one line. "open" says whether a texted question or a chat may read that file (kit_closed).

Not opened, and said: money/ itself, Kit's code and instructions, the copies Kit makes under .install (kit_privacy.COPIES), Word, PDF
and other files that aren't text, links, and anything over 20 MB. Standard library and Kit's own parts only.
"""
import csv
import io
import json
import os
import pathlib
import re

import kit_amounts
import kit_closed
import kit_mdtable
import kit_read
import kit_runconfig

USAGE = "kit-privacy amounts [--json]"
MONEY = re.compile(r"[$€£]\s?\d(?:[\d,.]*\d)?|\b(?:USD|EUR|GBP)\s?\d(?:[\d,.]*\d)?|\b\d(?:[\d,.]*\d)?\s?(?:dollars|USD|EUR|GBP)\b", re.I)
NUMBER = re.compile(r"\s*[+\-−]?\d[\d,]*(?:\.\d+)?\s*")
SURE = set("amount amounts cost costs price prices paid owed owes owing refund refunds refunded balance balances fee fees salary salaries wage wages income royalty royalties honorarium honoraria "
           "deposit deposits rent mortgage premium premiums tithe tithes offering offerings usd dollar dollars spent spend budget budgets pnl payment payments tuition fare fares debt debts donation donations".split())
MAYBE = set("total totals net gross value worth limit got sum profit loss target estimate pay tax taxes bill cash charge charges bonus".split())
NOT = set("id ids date day days on at year years month months week weeks hour hours minute minutes min seconds secs ms n count counts number pct percent rate score tokens chars characters pages words code center version line".split())
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
KITS_OWN = ("agents", "desks", "skills")                 # instructions, with made-up examples in them
CONFIG = ".install/shared/morning/config"
TEXT = (".md", ".txt", ".html", ".htm", ".ics", ".log", ".unreadable")
BIG = 20_000_000
IN_TEXT = "in its text"


def named(key):
    """"sure", "maybe" or "" for a field's name."""
    words = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(key)).lower())
    if not words or NOT & set(words):
        return ""
    return "sure" if SURE & set(words) else "maybe" if MAYBE & set(words) else ""


def shown(name):
    """A field's or a file's name, with any figure in it taken out: a name can hold an amount too."""
    s = " ".join(str(name).split())
    return MONEY.sub("#", s)


def field(name):
    s = re.sub(r"\d[\d,.]*", "#", shown(name))
    return (s if len(s) <= 40 else s[:39] + "…") or "(no name)"


class Tally(dict):
    def hit(self, name, how="sure", n=1):
        key = (name, how)
        self[key] = self.get(key, 0) + n


def in_json(v, tally, top="", name="", under="", sure=()):
    """TOP: the list this row is in, when the file is a record of lists. UNDER: the amount field whose own values these are
    ({"rent": {"a name": 900}} is counted for rent, and the name isn't shown)."""
    if isinstance(v, dict):
        for k, x in v.items():
            inner = x.values() if isinstance(x, dict) else x if isinstance(x, list) else None
            if inner is None:
                now = under if not NOT & set(re.findall(r"[a-z]+", str(k).lower())) else ""
            else:
                plain = not any(isinstance(y, (dict, list)) for y in inner)
                now = k if plain and (k in sure or named(k) == "sure") else ""
            in_json(x, tally, top or (field(k) if isinstance(x, list) else ""), k, now, sure)
        return
    if isinstance(v, list):
        for x in v:
            in_json(x, tally, top, name, under, sure)
        return
    how = "sure" if name in sure else named(name)
    if under and how != "sure":
        name, how = under, "sure"
    label = field(name) if name else "(no field)"
    label = f"{top}.{label}" if top and top != label else label
    if isinstance(v, str):
        if MONEY.search(v):
            tally.hit(label)
        elif how and NUMBER.fullmatch(v):
            tally.hit(label, how)
    elif isinstance(v, (int, float)) and not isinstance(v, bool) and how:
        tally.hit(label, how)


def in_rows(head, rows, tally):
    names = [(field(h) if str(h).strip() else f"column {i}", named(h)) for i, h in enumerate(head, 1)]
    for r in rows:
        for i, c in enumerate(r):
            label, how = names[i] if i < len(names) else (f"column {i + 1}", "")
            if MONEY.search(c):
                tally.hit(label)
            elif how and NUMBER.fullmatch(c):
                tally.hit(label, how)


def in_text(text, tally):
    lines, used = text.splitlines(), set()
    for t in kit_mdtable.tables(text):
        in_rows(t.head, t.rows, tally)
        used.update([t.at] + list(t.lines))
    n = sum(len(MONEY.findall(ln)) for i, ln in enumerate(lines, 1) if i not in used)
    if n:
        tally.hit(IN_TEXT, n=n)


def in_file(path, rel):
    """(Tally, "" or why it couldn't be read), or None for a kind of file that isn't text."""
    name = path.name[:-5] if path.name.endswith(".prev") else path.name
    kind, tally = pathlib.Path(name).suffix.lower(), Tally()
    if rel != CONFIG and kind not in (".json", ".jsonl", ".csv", ".tsv") + TEXT:
        return None
    if kind == ".json":
        got = kit_read.json_file(path, expect=None)
        if got:
            spec = kit_amounts.WHERE.get(name, ()) if "/" not in rel else ()
            in_json(got.data, tally, sure={f for _r, _k, fields, _a in spec for f in fields})
        return tally, got.why
    if kind == ".jsonl":
        got = kit_read.jsonl(path)
        for r in got.data:
            in_json(r, tally)
        return tally, got.why or (f"{got.skipped} line{'s' if got.skipped != 1 else ''} in it couldn't be read" if got.skipped else "")
    got = kit_read.text_file(path)
    if not got:
        return tally, got.why
    if rel == CONFIG:
        for key, said in kit_runconfig.parse(got.data).items():
            in_json({key: said}, tally)
    elif kind in (".csv", ".tsv"):
        try:
            rows = [r for r in csv.reader(io.StringIO(got.data), delimiter="\t" if kind == ".tsv" else ",") if any(c.strip() for c in r)]
        except csv.Error:
            return tally, "it isn't a whole table"
        if rows:
            in_rows(rows[0], rows[1:], tally)
    else:
        in_text(got.data, tally)
    return tally, ""


def _files(kit, unread, seen):
    for base, dirs, files in os.walk(kit, onerror=lambda e: unread.append((_rel(e.filename, kit), "this folder can't be opened"))):
        rel = _rel(base, kit)
        for d in sorted(dirs):
            if os.path.islink(os.path.join(base, d)):
                seen["links"] += 1
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not os.path.islink(os.path.join(base, d)) and not (rel == "" and d in KITS_OWN + ("money", ".install")))
        for f in sorted(files):
            if rel == "" and f == "KIT.md" or f == ".DS_Store":
                continue
            p = pathlib.Path(base) / f
            if p.is_symlink():
                seen["links"] += 1
                continue
            yield p


def _rel(p, kit):
    r = os.path.relpath(str(p), str(kit)).replace(os.sep, "/")
    return "" if r == "." else r


def find(kit):
    kit = pathlib.Path(kit)
    unread, seen, other, groups, doors = [], {"links": 0, "looked": 0}, {}, {}, {}
    if not kit.is_dir():
        return None
    paths = list(_files(kit, unread, seen))
    state = kit / ".install/state"
    paths += [p for p in [kit / CONFIG, kit / ".install/privacy.json"] + (sorted(state.glob("*.json")) if state.is_dir() else []) if p.is_file() and not p.is_symlink()]
    for p in paths:
        rel = _rel(p, kit)
        try:
            big = p.stat().st_size > BIG
        except OSError:
            big = False
        if big:
            unread.append((shown(rel), "it's over 20 MB"))
            continue
        got = in_file(p, rel)
        if got is None:
            other[p.suffix.lower() or "no ending"] = other.get(p.suffix.lower() or "no ending", 0) + 1
            continue
        seen["looked"] += 1
        tally, why = got
        if why:
            unread.append((shown(rel), why))
        same = re.sub(r"\d{4}-\d{2}(?!\d)", "YYYY-MM", re.sub(r"\d{4}-\d{2}-\d{2}", "YYYY-MM-DD", rel))
        if p.parent not in doors:                         # the closed places are folders, so one answer does for all the files in one
            doors[p.parent] = bool(kit_closed.folder_of(p, "text", kit))
        shut = doors[p.parent]
        for (name, how), n in tally.items():
            g = groups.setdefault((same, name, how, shut), {"files": [], "count": 0})
            g["files"].append(rel)
            g["count"] += n
    rows = [{"file": shown(g["files"][0] if len(set(g["files"])) == 1 else same), "files": len(set(g["files"])), "field": name, "count": g["count"], "sure": how == "sure", "open": not shut}
            for (same, name, how, shut), g in groups.items()]
    rows.sort(key=lambda r: (not r["sure"], not r["open"], r["file"].lower(), r["field"].lower()))
    return {"rows": rows, "unread": unread, "other": dict(sorted(other.items(), key=lambda kv: (-kv[1], kv[0]))), **seen}


def cmd(kit, argv):
    import kit_desk as desk
    import kit_privacy
    import kit_undo
    argv = list(argv)
    as_json = desk.flag(argv, "--json")
    desk.done(argv, USAGE)
    kit_undo.none("it only reads")
    rep = find(kit)
    if rep is None:
        raise desk.Fail(f"there's no Kit folder at {kit}")
    copies = [c[0] for c in kit_privacy.COPIES if (pathlib.Path(kit) / c[0]).exists()]
    if as_json:
        print(json.dumps({**rep, "unread": [{"file": f, "why": w} for f, w in rep["unread"]], "copies_not_opened": copies}, indent=1))
        return 0
    sure, maybe = [r for r in rep["rows"] if r["sure"]], [r for r in rep["rows"] if not r["sure"]]

    def show(rows):
        w = min(60, max(len(r["file"]) for r in rows))
        for r in rows:
            print(f"  {r['file']:<{w}}  {r['field']}: {r['count']}" + (f"  (in {r['files']} files)" if r["files"] > 1 else ""))
    if sure:
        print(f"Amounts kept outside money/: {sum(r['count'] for r in sure)}, by file and field. The amounts themselves aren't shown.")
        for is_open, head in ((True, "Where a texted question or a chat can read them"), (False, "In folders closed to texted questions and chats already")):
            part = [r for r in sure if r["open"] is is_open]
            if part:
                print(f"\n{head} ({sum(r['count'] for r in part)})")
                show(part)
    else:
        print(f"No amount found outside money/, in the {desk.plural(rep['looked'], 'file')} looked through.")
    if maybe:
        print(f"\nMaybe: a number in a field whose name could mean an amount ({sum(r['count'] for r in maybe)})")
        show(maybe)
    if rep["unread"]:
        print(f"\nCouldn't be read in full, so there may be more in {'it' if len(rep['unread']) == 1 else 'them'}:")
        for f, why in rep["unread"][:12]:
            print(f"  {f}: {why}")
        if len(rep["unread"]) > 12:
            print(f"  and {len(rep['unread']) - 12} more")
    if rep["other"]:
        print("\nNot opened, since they aren't text: " + ", ".join(f"{n} {k}" for k, n in list(rep["other"].items())[:8]) + (f", and {len(rep['other']) - 8} other kinds" if len(rep["other"]) > 8 else "") + ".")
    if rep["links"]:
        print(f"Not followed: {desk.plural(rep['links'], 'link')} to somewhere else.")
    if copies:
        print("Not opened, though a copy of an amount may be there: " + ", ".join(copies) + ".")
    move = [prog for name, prog in (("expiry.json", "kit-expiry"), ("lent.json", "kit-lent")) if any(r["file"] == name for r in sure)]
    print("\nNothing was changed. " + (f"{' and '.join(f'`{p} move`' for p in move)} show{'s' if len(move) == 1 else ''} which of theirs can move to money/, and move{'s' if len(move) == 1 else ''} them only with --yes. " if move else "")
          + ("The rest have no command that moves them: move one by hand, or leave it on purpose." if sure else ""))
    return 0
