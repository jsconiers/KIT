"""kit_releaseplan: what to look at before a release (1.10.1), for `kit-release interrupts`, `stages` and `plan`.

  kit-release interrupts [--json]
        what a release would start over or cut short: the mornings timed since the last one, an update whose first run is still to be
        judged, a version on trial beside this one; and how many ordinary days the last release has had (a weekday whose morning run
        ended well, with no install that day)
  kit-release stages PLAN [--json]
        each stage of a plan and when it says it's done, each part of that held against what's on record here. PLAN is the Word, markdown or
        text file you name. A stage is a paragraph with its points in it ("... (9 points)") under a release's heading ("1.10.1: 64 items"), and
        "Done when ..." in it says when. A part no program here can judge is said, with what would
  kit-release plan PLAN [--changelog FILE ...] [--earlier PLAN2] [--json]
        the plan's table of what's built (Was | What | Where it is) beside the changelog: a row whose commands the changelog never names, and
        a command the changelog adds that no row has. And the numbers: one used twice, one both open and built, and with --earlier, each
        "Was N" followed back to what N was there, and whether the words still match

The plan is information: nothing in it is run, and no file's place is kept. Read only. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_attempts
import kit_day
import kit_desk as desk
import kit_mornings

HERE = pathlib.Path(__file__).resolve().parent
VERSION = re.compile(r"^(\d+\.\d+(?:\.\d+)?)\b")
COMMAND = re.compile(r"(?<![\w-])(kit-[a-z0-9]+(?:-[a-z0-9]+)*|kitmail|kitcal|todo|vsdx-finish)(?![\w-])")
SMALL = set("a an and are as at be by for from has in is it its of on or that the this to what when where which who with you your".split())


# ------------------------------------------------------------------ what's on record
def now_version(kit):
    got = kit_attempts.releases(kit)
    return got[-1] if got else (None, "")


def ordinary(kit, since):
    """The weekdays from SINCE on whose morning run ended well, leaving out a day something was installed on."""
    installs = {(w.date() if isinstance(w, dt.datetime) else w) for w, _v in kit_attempts.releases(kit)}
    start = kit_attempts.began(since).isoformat(timespec="seconds")
    return [r["day"] for r in kit_mornings.mornings(kit, since.date() if isinstance(since, dt.datetime) else since)
            if r["ok"] and r["at"] >= start and dt.date.fromisoformat(r["day"]).weekday() < 5 and dt.date.fromisoformat(r["day"]) not in installs]


def interrupts(kit):
    """{"version", "since", "ordinary": [days], "rows": [(what, what a release would do to it)]}."""
    import kit_read
    import kit_firstrun
    kit = pathlib.Path(kit)
    since, version = now_version(kit)
    out = {"version": version, "since": str(since or ""), "ordinary": ordinary(kit, since) if since else [], "rows": []}
    if since:
        n = sum(1 for r in kit_mornings.mornings(kit, since.date() if isinstance(since, dt.datetime) else since) if r["ok"] and r["at"] >= kit_attempts.began(since).isoformat(timespec="seconds"))
        if n < 7:
            out["rows"].append([f"The mornings timed since {version}: {n} so far", "a comparison needs 3 on each side, and 7 make a week. The next release's count begins at 0" + ("" if n >= 3 else f", and {version}'s stays too short to say")])
    d = kit_read.json_file(kit / kit_firstrun.STATE, {})
    if d.unreadable:
        out["rows"].append(["The note of the last update's first run", f"it can't be read ({d.why}), so whether that run is still to come isn't known"])
    elif d.data:
        out["rows"].append([f"The first run after {d.data.get('version') or 'the last update'}", "it isn't judged yet. A release now takes its place, and nothing will say whether that version broke a part"])
    t = kit_read.json_file(kit / ".install/state/trials.json", {})
    if t.unreadable:
        out["rows"].append(["The list of trials", f"it can't be read ({t.why}), so a trial that's on isn't known"])
    for x in t.data.get("trials") or [] if isinstance(t.data, dict) else []:
        if isinstance(x, dict) and not x.get("done") and str(x.get("until") or "") > kit_day.today().isoformat():
            what = f"Kit {x['version']} beside this one" if x.get("version") else ", ".join(f"{k}={v}" for k, v in (x.get("changes") or {}).items())
            out["rows"].append([f"Trial {x.get('id')}: {what}, on until {x['until']}", "its days so far were held against this version, and the rest would be against the new one"])
    return out


def cmd_interrupts(argv):
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    desk.done(argv, "kit-release interrupts [--json]")
    r = interrupts(desk.kit())
    if as_json:
        print(json.dumps(r, indent=1))
        return 0
    if not r["version"]:
        print("This Kit has no record of when its version was installed (.install/VERSION.json), or it can't be read, so the days since aren't known.")
    else:
        n = len(r["ordinary"])
        print(f"Kit {r['version']}, installed {r['since'][:16]}, has had {desk.plural(n, 'ordinary day')}: weekdays whose morning run ended well, with no install on them" + (f" (the last {r['ordinary'][-1]})" if n else "") + ".")
    for what, then in r["rows"]:
        print(f"  {what}: {then}.")
    if not r["rows"]:
        print("  Nothing on record would start over.")
    return 0


# ------------------------------------------------------------------ the plan
def read(path):
    import kit_doctext
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"there's no file {p}")
    try:
        if p.suffix.lower() in (".md", ".txt", ".markdown"):   # the reader drops a list's own numbers, and a plan's are what it's known by
            got = kit_doctext._text(re.sub(r"(?m)^(\d{1,4})\. ", r"\1\\. ", p.read_text(encoding="utf-8-sig", errors="replace")))
        else:
            got = kit_doctext.blocks(p)
    except (OSError, ValueError) as e:
        raise desk.Fail(f"{p.name} can't be read: {e}") from None
    if not got:
        raise desk.Fail(f"{p.name} has no text Kit can read")
    return got


def stages(blocks):
    """[{"release", "stage", "done": [parts]}]. A rule for every stage ("Each stage ends the same way: a, b, and c.") is added to each."""
    out, release, each = [], "", []
    for b in blocks:
        text = " ".join(b.text.split())
        m = VERSION.match(text)
        if m and re.search(r"\bitems?\b", text) and len(text) < 80:
            release = m.group(1)
            continue
        if b.kind == "heading":
            release = ""
            continue
        m = re.search(r"(?i)\b(?:each|every) stage (?:ends|is done)[^:]*: ([^.]+)\.", text)
        if m:
            each = _parts(m.group(1))
        elif release and b.kind != "row" and re.search(r"\(\d+(?: to \d+)?(?:[^()]*, )?\s*\d* ?points?\)", text):
            d = re.search(r"(?i)\bdone when (.+?)\.(?:\s|$)", text)
            out.append({"release": release, "stage": re.split(r"(?<=[a-z)])[.:] |, | \(", text)[0][:90], "done": _parts(d.group(1)) if d else []})
    for s in out:
        s["each"] = list(each)
    return out


def _parts(text):
    return [p.strip() for p in re.split(r",\s+and\s+|,\s+|\s+and\s+(?=(?:the|it|every|each)\b)", text) if p.strip()]


def _installed(kit, v, _part):
    at, _next = kit_mornings.installed_at(kit, v)
    return ("yes", f"installed {str(at)[:16]}") if at else ("no", f"{v} isn't on the record of what's been installed here")


def _weekday(kit, v, _part):
    at, after = kit_mornings.installed_at(kit, v)
    if not at:
        return "no", f"{v} isn't installed here"
    days = [d for d in ordinary(kit, at) if after is None or d < str(after)[:10]]
    return ("yes", f"{desk.plural(len(days), 'ordinary day')}, the first {days[0]}") if days else ("no", "no weekday yet whose morning run ended well")


def _less_time(kit, v, part):
    at, after = kit_mornings.installed_at(kit, v)
    if not at:
        return "no", f"{v} isn't installed here"
    m = re.search(r"(\d+)\s*(?:%|percent)", part)
    want = .5 if "half" in part else 1 - int(m.group(1)) / 100 if m and "less" in part else None
    if want is None:
        return "can't tell", "how much less isn't said as half, or as N% less"
    c = kit_mornings.compare(kit, kit_mornings.mornings(kit), at, 7, after)
    if min(c["counted"]) < 3:
        return "can't tell", f"{c['counted'][0]} mornings timed before and {c['counted'][1]} after; 3 of each are needed"
    was, now = (sum(c["parts"][p][i] or 0 for p in ("before", "after")) for i in (0, 1))
    if not was:
        return "can't tell", "no time was kept for the steps before"
    return ("yes" if now <= was * want else "no"), f"Kit's own steps took {kit_mornings.hm(was)} before and {kit_mornings.hm(now)} after"


CHECKS = ((re.compile(r"(?i)\btests?\b.*\bpass"), lambda k, v, p: ("can't tell", f"to see: kit-release check --ref v{v}")),
          (re.compile(r"(?i)\binstalled\b"), _installed), (re.compile(r"(?i)\bordinary (?:week)?days?\b"), _weekday),
          (re.compile(r"(?i)\b(?:half the time|less time|% less|percent less|faster)\b"), _less_time),
          (re.compile(r"(?i)\bsays? the same\b"), lambda k, v, p: ("can't tell", "to see: kit-preview version FOLDER sets both versions' sections side by side for a week")),
          (re.compile(r"(?i)\bpublished\b"), lambda k, v, p: ("can't tell", f"to see: kit-release {v} --jobs")))


def judge(kit, version, part):
    for rx, fn in CHECKS:
        if rx.search(part):
            return fn(kit, version, part)
    return "can't tell", "nothing here can check this: a person has to, or say it as tests pass, installed, an ordinary weekday, or half the time"


def cmd_stages(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv, usage = list(argv), "kit-release stages PLAN [--json]"
    as_json = desk.flag(argv, "--json")
    if not argv:
        raise desk.Fail(usage)
    blocks = read(argv.pop(0))
    desk.done(argv, usage)
    rows = stages(blocks)
    for s in rows:
        s["parts"] = [dict(zip(("part", "state", "why"), (p, *judge(desk.kit(), s["release"], p)))) for p in s["done"] + s["each"]]
    if as_json:
        print(json.dumps(rows, indent=1))
        return 0
    if not rows:
        print('No stage found: one is a paragraph with its points in it, "... (9 points)", under a heading like "1.10.1: 64 items".')
        return 0
    for s in rows:
        state = "done" if s["parts"] and all(p["state"] == "yes" for p in s["parts"]) else "not done" if any(p["state"] == "no" for p in s["parts"]) else "can't tell"
        print(f"{s['release']}, {s['stage']}: {state}" + ("" if s["done"] else '. It has no "Done when" of its own'))
        for p in s["parts"]:
            print(f"    {p['state']:<10} {p['part']} ({p['why']})")
    return 0


def _words(t):
    return {w[:5] for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in SMALL and len(w) > 2}


def plan(blocks, log):
    """{"built": [...], "unsaid", "unlisted", "twice", "both", "items"} from the plan's blocks and the changelog's text."""
    heads, built, items = None, [], []
    for b in blocks:
        if b.kind == "row":
            cells = [c.strip() for c in b.cells] if b.cells else [c.strip() for c in b.text.split(" | ")]
            if [c.lower() for c in cells[:2]] == ["was", "what"]:
                heads = b.section
            elif heads is not None and b.section == heads and len(cells) >= 2 and re.match(r"\d+", cells[0]):
                built.append({"was": [int(n) for n in re.findall(r"\d+", cells[0])], "what": cells[1], "where": cells[2] if len(cells) > 2 else ""})
            continue
        m = re.match(r"(\d{1,4})\\?\. (.+?)[.:] (.+)", " ".join(b.text.split()))
        if m:
            w = re.search(r"\bWas (\d+)\b", m.group(3))
            items.append({"n": int(m.group(1)), "title": m.group(2), "was": int(w.group(1)) if w else None})
    low = log.lower()
    known = set(COMMAND.findall(log))
    lines = [_words(x) for x in re.split(r"\n(?=- |\*\*|#)", log)]
    unsaid = []
    for r in built:
        names = sorted(set(COMMAND.findall(r["where"])))
        w = _words(r["what"])
        gone = [n for n in names if n not in known]
        if gone:
            unsaid.append(dict(r, why=f"the changelog never names {', '.join(gone)}"))
        elif not names and r["what"].lower() not in low and not any(len(w & x) * 2 >= len(w) for x in lines):
            unsaid.append(dict(r, why="it names no command, and no line of the changelog has half its words"))
    have = {n for r in built for n in COMMAND.findall(r["what"] + " " + r["where"])}
    return {"built": built, "unsaid": unsaid, "items": items, "commands": have,
            "twice": sorted({i["n"] for i in items if sum(x["n"] == i["n"] for x in items) > 1}),
            "was_twice": sorted({i["was"] for i in items if i["was"] and sum(x["was"] == i["was"] for x in items) > 1}),
            "both": sorted({i["n"] for i in items} & {n for r in built for n in r["was"]})}


def added(log, versions):
    """[(version, the line's start, its commands)] for each line under "### Added" in the changelog's VERSIONS (None: all)."""
    out, v, part = [], "", ""
    for line in log.splitlines():
        m = re.match(r"## \[?([^\]\s]+)", line)
        if m:
            v, part = m.group(1), ""
        elif line.startswith("### "):
            part = line[4:].strip().lower()
        elif part == "added" and line.startswith("- ") and (versions is None or v in versions):
            out.append((v, line[2:110], set(COMMAND.findall(line))))
    return out


def _span(blocks, log):
    """The changelog's versions the built table's own heading names ("Built in 1.9.10 to 1.10.0"), or None."""
    order = re.findall(r"(?m)^## \[(\d[\w.]*)\]", log)
    for b in blocks:
        m = re.search(r"(?i)\bbuilt in (\d+\.\d+\.\d+) to (\d+\.\d+\.\d+)", b.section + " " + b.text if b.kind in ("row", "heading") else "")
        if m and m.group(1) in order and m.group(2) in order:
            a, z = sorted((order.index(m.group(1)), order.index(m.group(2))))
            return order[a:z + 1]
    return None


def cmd_plan(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv, usage = list(argv), "kit-release plan PLAN [--changelog FILE ...] [--earlier PLAN2] [--json]"
    as_json, earlier, logs = desk.flag(argv, "--json"), desk.opt(argv, "--earlier"), desk.many(argv, "--changelog")
    if not argv:
        raise desk.Fail(usage)
    blocks = read(argv.pop(0))
    desk.done(argv, usage)
    files = [pathlib.Path(f).expanduser() for f in logs] or [p for p in sorted(HERE.parent.glob("CHANGELOG*.md"))]
    try:
        log = "\n".join(p.read_text(encoding="utf-8") for p in files)
    except OSError as e:
        raise desk.Fail(f"the changelog can't be read: {e}") from None
    if not log.strip():
        raise desk.Fail("there's no changelog here: name it with --changelog FILE")
    r = plan(blocks, log)
    span = _span(blocks, log)
    r["unlisted"] = [{"version": v, "line": x, "commands": sorted(c)} for v, x, c in added(log, span) if c and not c & r["commands"]]
    r["followed"] = []
    if earlier:
        was = {}
        for i in plan(read(earlier), "")["items"]:
            was.setdefault(i["n"], []).append(i["title"])
        r["earlier_twice"] = sorted(n for n, ts in was.items() if len(ts) > 1)      # one kept only the second title (1.10.2)
        for i in r["items"]:
            if i["was"]:
                old = was.get(i["was"])
                r["followed"].append({"n": i["n"], "title": i["title"], "was": i["was"], "then": " / ".join(old) if old else None, "state": "gone" if not old else "same" if any(_words(t) & _words(i["title"]) for t in old) else "differs"})
    r["commands"] = sorted(r["commands"])
    if as_json:
        print(json.dumps(r, indent=1))
        return 0
    if not r["built"]:
        print("No table of what's built was found: its first row is Was | What | Where it is.")
    else:
        print(f"{desk.plural(len(r['built']), 'row')} of what's built, beside {', '.join(p.name for p in files)}: {len(r['built']) - len(r['unsaid'])} are in it, {len(r['unsaid'])} can't be found there.")
        for x in r["unsaid"]:
            print(f"  {', '.join(map(str, x['was']))}. {x['what']}: {x['why']}.")
        print(f"Added in {span[-1] + ' to ' + span[0] if span else 'the whole changelog'} with no command of theirs in the table: {len(r['unlisted'])}.")
        for x in r["unlisted"]:
            print(f"  {x['version']}: {x['line']}")
    carried = [i for i in r["items"] if i["was"]]
    print(f"{desk.plural(len(r['items']), 'open item')}, {len(carried)} with a number from an earlier list.")
    for what, ns in (("Used for two open items", r["twice"]), ("Two items say they were", r["was_twice"]), ("Both open and built", r["both"]), ("Used twice on the earlier list", r.get("earlier_twice"))):
        if ns:
            print(f"  {what}: {', '.join(map(str, ns))}.")
    if earlier:
        for x in r["followed"]:
            if x["state"] != "same":
                print(f"  {x['n']}. {x['title']}: was {x['was']}, which " + ("isn't on the earlier list." if x["state"] == "gone" else f"was \"{x['then']}\" there: no word in common."))
        print(f"  {sum(x['state'] == 'same' for x in r['followed'])} of {len(r['followed'])} followed back to the same thing by its words.")
    elif carried:
        print("  To follow those back: --earlier, with the plan that had those numbers.")
    print("Words and names only: a row that's here under another name shows as missing, and one that's found may say something else.")
    return 0
