"""kit_selfmore: small additions about Kit itself (1.9.7), each one subcommand of a command that already exists.

  kit-commands meet                  one command a week you haven't used that fits something on your list, with the line to try
  kit-commands firstmonth | verdict  a new command's first month: its use, errors, and what was put back; then keep, change, or drop
  kit-commands word OLD NEW          one preferred word shown everywhere it would appear, before anything is renamed
  kit-version python                 the day Kit stops supporting Python 3.8, and what it would gain
  kit-selftest moved                 after an install has moved: what still points at the old place
  kit-release sure                   how sure is this release: tried, only imitated, and never tried, by what you do with Kit
  kit-backup behind                  what the backup hasn't got yet, by desk, oldest first (names and counts, never contents)
  kit-lane sent                      what went to the home model: the files, how much was cut to fit, and whether the answer was kept
  kit-approvals told                 one decision, every way it's told: text, JSON, the page, and out loud

Names, counts, and dates only: no command's arguments, and nothing from a file. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys

import kit_daily as kd
import kit_desk as desk
import kit_promises as kp
import kit_day
import kit_door

HERE = pathlib.Path(__file__).resolve().parent


def _state(name):
    return desk.kit() / ".install/state" / name


def _used(since, until):
    """{command name: times} from Claude Code's sessions and your shell's history: names only."""
    import kit_cmdusage as cu
    claude = pathlib.Path(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude"))) / "projects"
    out = {}
    for _day, line in cu.from_transcripts(claude, since, until) + cu.from_history(cu.histories(), since, until):
        for n in cu.names_in(line):
            out[n] = out.get(n, 0) + 1
    return out


def _try_line(name):
    """The first line of a command's own help that shows how it's run."""
    try:
        text = (HERE / "bin" / name).read_text(encoding="utf-8", errors="replace")[:6000]
    except OSError:
        return name
    m = re.search(r"(?m)^  (" + re.escape(name) + r"\b[^\n]{0,110}?)(?:\s{3,}.*)?$", text)
    return " ".join(m.group(1).split()) if m else name


# ------------------------------------------------------------------ commands you haven't met (n61)
def cmd_meet(argv):
    import kit_commands as kc
    brief, stop, start, nxt = desk.flag(argv, "--brief"), desk.flag(argv, "--stop"), desk.flag(argv, "--start"), desk.flag(argv, "--next")
    desk.done(argv, "kit-commands meet [--next] [--brief] | meet --stop | meet --start")
    path, t = _state("meet.json"), kd.today()
    d = desk.load(path, "kit-commands", {"off": False, "last": "", "shown": [], "now": ""}, True)
    if stop or start:
        d["off"] = stop
        desk.save(path, d, "kit-commands")
        print("No more of these until you say: kit-commands meet --start" if stop else "One a week again, in the weekly review.")
        return 0
    if d["off"]:
        if not brief:
            print("These are off (kit-commands meet --start turns them on).")
        return 0
    fresh = not d["last"] or (t - dt.date.fromisoformat(d["last"])).days >= 7 or nxt
    if fresh:
        lines = kd.queue_lines()
        recent = []
        for sec in kd.sections(lines):
            for it in kd.items(lines, sec):
                when = [kd.parse_date(x) for x in re.findall(r"(?:added|updated|done) (\d{1,2}-[A-Z][a-z]{2}-\d{4})", it["line"])]
                if any(w and 0 <= (t - w).days <= 7 for w in when):
                    recent.append(it["title"])
        used = _used(t - dt.timedelta(days=120), t)
        best = None
        for c in kc.commands(kc.load()):
            name = c.get("name") or ""
            if not name or name in used or name in d["shown"] or c.get("area") == "internal" or not (HERE / "bin" / name).is_file():
                continue
            hw = kp.words(c.get("help") or "")
            for title in recent:
                both = kp.words(title) & hw
                if len(both) >= 2 and (best is None or len(both) > best[0]):
                    best = (len(both), name, title, sorted(both))
        if best is None:
            d["last"] = t.isoformat() if recent else d["last"]
            d["now"] = ""
            if not kit_door.on():                             # read-only here (1.9.12): shown all the same
                desk.save(path, d, "kit-commands")
            if not brief:
                print("Nothing on your list this week reads like a job for a command you haven't used.")
            return 0
        d.update(last=t.isoformat(), now=best[1], why=best[2], shown=(d["shown"] + [best[1]])[-200:])
        if not kit_door.on():
            desk.save(path, d, "kit-commands")
    if not d.get("now"):
        if not brief:
            print("Nothing this week. (kit-commands meet --next looks again.)")
        return 0
    reg = {c["name"]: c for c in kc.commands(kc.load()) if c.get("name")}
    about = kd.clip(re.sub(r"`", "", (reg.get(d["now"], {}).get("help") or "").split(";")[0]), 150)
    head = "A command you haven't met" if brief else "A command you haven't met:"
    print(head)
    print(f"{'- ' if brief else ''}{d['now']}: {about}")
    print(f"{'- ' if brief else ''}It may fit something on your list this week (\"{kd.clip(d.get('why', ''), 60)}\"). Try: {_try_line(d['now'])}")
    if not brief:
        print("One a week. kit-commands meet --next for another now; --stop for no more.")
    return 0


# ------------------------------------------------------------------ a new command's first month (n66)
def _seen(names, write):
    path, t = _state("commands-seen.json"), kd.today().isoformat()
    d = desk.load(path, "kit-commands", {"first": {}, "verdicts": {}}, write)
    if not d["first"]:
        d["first"] = {n: "" for n in names}                # the ones that were here when the watch began aren't new
    else:
        for n in names:
            d["first"].setdefault(n, t)
    return path, d


def cmd_firstmonth(argv):
    import kit_commands as kc
    import kit_logs
    brief, as_json, root = desk.flag(argv, "--brief"), desk.flag(argv, "--json"), desk.opt(argv, "--root")
    desk.done(argv, "kit-commands firstmonth [--brief] [--json]")
    names = [c["name"] for c in kc.commands(kc.load(root)) if c.get("name")]
    path, d = _seen(names, True)
    desk.save(path, d, "kit-commands")
    t, rows = kd.today(), []
    noted = kit_logs.noted(desk.kit(), 45)
    try:
        undone = [json.loads(x).get("what", "") for x in (desk.kit() / ".install/logs/undone.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        undone = []
    for n, first in sorted(d["first"].items()):
        if not first or n in d["verdicts"] or n not in names:
            continue
        age = (t - dt.date.fromisoformat(first)).days
        rows.append({"name": n, "since": first, "days": age, "used": _used(dt.date.fromisoformat(first), t).get(n, 0),
                     "errors": sum(r.get("n", 1) for r in noted if re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", str(r.get("where", "")))), "put_back": sum(1 for w in undone if w == n), "ready": age >= 30})
    ready = [r for r in rows if r["ready"]]
    if as_json:
        print(json.dumps(rows, indent=1))
        return 1 if ready else 0
    if brief:
        if ready:
            print("A new command's first month is up")
            for r in ready[:5]:
                print(f"- {r['name']}: used {r['used']} time{'s' if r['used'] != 1 else ''}, {r['errors']} error{'s' if r['errors'] != 1 else ''}, {r['put_back']} put back. Keep it, change it, or drop it: kit-commands verdict {r['name']} keep|change|drop")
        return 0
    for r in rows:
        print(f"{r['name']}: new {kd.fmt(dt.date.fromisoformat(r['since']))} ({r['days']} days); used {r['used']}, {r['errors']} error{'s' if r['errors'] != 1 else ''}, {r['put_back']} put back"
              + (f". Its month is up: kit-commands verdict {r['name']} keep|change|drop" if r["ready"] else f". {30 - r['days']} days to go"))
    said = [(n, v) for n, v in sorted(d["verdicts"].items())]
    for n, v in said:
        print(f"{n}: you said {v['said']} on {kd.fmt(dt.date.fromisoformat(v['on']))}" + (f": {v['why']}" if v.get("why") else ""))
    if not rows and not said:
        print("No command is in its first month. (Each new one is watched from the day it arrives.)")
    return 1 if ready else 0


def cmd_verdict(argv):
    import kit_commands as kc
    if len(argv) < 2 or argv[1].lower() not in ("keep", "change", "drop"):
        raise desk.Fail('kit-commands verdict NAME keep|change|drop ["WHY"]')
    names = [c["name"] for c in kc.commands(kc.load()) if c.get("name")]
    if argv[0] not in names:
        raise desk.Fail(f"no command {argv[0]!r}")
    why = " ".join(argv[2:]).strip()
    desk.no_secret(why)
    path, d = _seen(names, True)
    d["verdicts"][argv[0]] = {"said": argv[1].lower(), "why": why[:200], "on": kd.today().isoformat()}
    desk.save(path, d, "kit-commands")
    print(f"{argv[0]}: {argv[1].lower()}." + {"keep": " It won't be asked about again.", "change": " Kept for the next release's list: say what to change in the queue too, so it's worked on.",
                                             "drop": " Kept for the next release's list. Nothing is removed now: a command goes only in a release."}[argv[1].lower()])
    return 0


# ------------------------------------------------------------------ try a new word (o5)
def cmd_word(argv):
    every, root = desk.flag(argv, "--all"), desk.opt(argv, "--root")
    if len(argv) != 2 or not argv[0].strip() or not argv[1].strip() or argv[0].lower() == argv[1].lower():
        raise desk.Fail('kit-commands word "THE WORD NOW" "THE WORD YOU\'D PREFER" [--all]')
    old, new = argv[0].strip(), argv[1].strip()
    top = pathlib.Path(root).expanduser() if root else HERE.parent
    rx = re.compile(r"(?i)(?<![A-Za-z0-9_-])" + r"[\s-]+".join(re.escape(w) for w in old.split()) + r"(s|es)?(?![A-Za-z0-9_-])")
    rx_new = re.compile(r"(?i)(?<![A-Za-z0-9_-])" + r"[\s-]+".join(re.escape(w) for w in new.split()) + r"(?:s|es)?(?![A-Za-z0-9_-])")

    def swap(m):
        w = new + (m.group(1) or "")
        return w.upper() if m.group(0).isupper() and len(m.group(0)) > 1 else w[0].upper() + w[1:] if m.group(0)[0].isupper() else w
    files = [p for pat in ("shared/bin/*", "shared/*.py", "kit/**/*.md", "*.md", "docs/**/*.md", "bin/*", "*.py") for p in sorted(top.glob(pat)) if p.is_file() and p.name != "CHANGELOG.md"]
    hits, already, seen = {}, 0, set()
    for f in files:
        if f in seen:
            continue
        seen.add(f)
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        already += len(rx_new.findall(text))
        rows = [(i, ln) for i, ln in enumerate(text.splitlines(), 1) if rx.search(ln) and (f.suffix == ".md" or re.search(r"[\"']|^\s*(?:#|[A-Za-z ]+:)|^  ", ln))]
        if rows:
            hits[f] = rows
    total = sum(len(v) for v in hits.values())
    if not total:
        print(f"{old!r} isn't in the words Kit shows you (its commands' help, its pages, and its handbook).")
        return 0
    for f, rows in sorted(hits.items(), key=lambda x: -len(x[1])):
        print(f"{f.relative_to(top).as_posix()} ({len(rows)})")
        for i, ln in rows if every else rows[:2]:
            print(f"  {i}: {kd.clip(rx.sub(swap, ln).strip(), 150)}")
    print(f"{old!r} appears on {desk.plural(total, 'line')} in {desk.plural(len(hits), 'file')}; each is shown as it would read with {new!r}. Nothing was changed."
          + (f" {new!r} is already used {already} time{'s' if already != 1 else ''}: check it doesn't mean something else there." if already else "")
          + ("" if every else " --all shows every line."))
    return 0


# ------------------------------------------------------------------ a newer oldest Python (o119)
GAINS = (("time zones from Python itself (zoneinfo)", r"zoneinfo|pytz|ZONES\s*=|utcoffset"), ("words trimmed with removeprefix and removesuffix", r"\[len\(|startswith\([^)]*\)\s*(?:else|and)"),
         ("two dictionaries joined with |", r"dict\([a-z_]+, \*\*"), ("plain list[str] and dict[str, int] in hints", r"\bfrom typing import|typing\.(?:List|Dict|Optional)"),
         ("a cache in one word (functools.cache)", r"lru_cache\(maxsize=None\)|lru_cache\(None\)"))


def cmd_python(argv):
    until, clear, as_json = desk.opt(argv, "--until"), desk.flag(argv, "--clear"), desk.flag(argv, "--json")
    desk.done(argv, "kit-version python [--until DAY | --clear] [--json]")
    path, t = _state("python-floor.json"), kd.today()
    d = desk.load(path, "kit-version", {"until": ""}, bool(until or clear))
    if until or clear:
        d["until"] = "" if clear else desk.day_of(until).isoformat()
        desk.save(path, d, "kit-version")
    marks, gains = 0, {g: 0 for g, _rx in GAINS}
    for f in sorted(HERE.glob("*.py")) + [p for p in sorted((HERE / "bin").glob("*")) if p.is_file()]:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        marks += len(re.findall(r"#[^\n]*\b3\.8\b", text))
        for g, rx in GAINS:
            gains[g] += len(re.findall(rx, text))
    mine = f"{sys.version_info[0]}.{sys.version_info[1]}"
    left = (dt.date.fromisoformat(d["until"]) - t).days if d["until"] else None
    if as_json:
        print(json.dumps({"oldest": "3.8", "this": mine, "until": d["until"] or None, "days_left": left, "marked_for_38": marks, "gains": gains}, indent=1))
        return 0
    print(f"Kit runs on Python 3.8 and newer; this computer has {mine}.")
    print("Python 3.8 is supported " + (f"until {kd.fmt(dt.date.fromisoformat(d['until']))} ({left} days)." if left is not None and left >= 0 else
                                         f"only until {kd.fmt(dt.date.fromisoformat(d['until']))}, which has passed: the next release may need 3.9." if left is not None else
                                         "with no end date set (kit-version python --until DAY sets one)."))
    print(f"What a newer oldest Python (3.9) would give: {desk.plural(marks, 'place')} in Kit's code marked as written the long way for 3.8, and by kind:")
    for g, n in gains.items():
        if n:
            print(f"  {g}: about {n} place{'s' if n != 1 else ''}")
    if (sys.version_info[0], sys.version_info[1]) < (3, 9) and left is not None:
        print("This computer is on the version that would stop: it needs a newer Python before that day.")
        return 1
    return 0


# ------------------------------------------------------------------ a folder with a strange name, moved once (o120)
KIT_AT = re.compile(r"[/\\]Claude[/\\]Agents[/\\]kit(?![A-Za-z0-9_.-])")
# Where a path may begin: a drive, or a ~ or a / that follows nothing, a space, a quote, or a mark a path is set off by (never the // of a link).
PATH_FROM = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[/\\]|(?<![^\s\"'`=:;,(\[<>|])(?:~|/(?!/))")
PATH_REST = re.compile(r"[^\s\"'`;,)(\]<>|]*")


def _strings(f, raw):
    """What a file says, a string at a time: a JSON file's own strings, and a scheduled job's (a plist's), read the way the file spells
    them, so a path written with \\u00fc or &amp; in it is the path itself. Any other file, or one that can't be read that way: its lines."""
    out = []

    def walk(v):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(k)
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
    try:
        if f.suffix == ".json":
            walk(json.loads(raw.decode("utf-8-sig")))
            return out
        if f.suffix == ".plist":
            import plistlib
            walk(plistlib.loads(raw))
            return out
    except Exception:                         # quiet: whatever is wrong with the file, it's still read, as plain lines
        pass
    return raw.decode("utf-8", "replace").splitlines()


def cmd_moved(argv):
    old = desk.opt(argv, "--from")
    desk.done(argv, "kit-selftest moved [--from THE-OLD-FOLDER]")
    kit, home = desk.kit().resolve(), pathlib.Path(os.path.expanduser("~"))
    olds = [str(pathlib.Path(old).expanduser())] if old else []
    out = []

    def same(p):
        try:
            return p.resolve() == kit or os.path.normcase(os.path.abspath(str(p))) == os.path.normcase(str(kit))
        except (OSError, RuntimeError, ValueError):
            return False

    def there(p):
        try:
            return p.exists()
        except (OSError, ValueError):
            return False

    def under(p):
        return any((os.path.normcase(str(p)) + os.sep).startswith(os.path.normcase(o).rstrip(os.sep) + os.sep) for o in olds)      # /Users/al isn't /Users/alex (1.10)

    def stale(s):
        """The paths in S that point at a Kit folder that isn't this one and isn't there (with --from: at the folder named). A path may
        have spaces in it, so every place it could begin is tried: when one of them is this Kit, or is there, nothing is said of it."""
        got = []
        for m in KIT_AT.finditer(s):
            head = s[:m.end()]
            begins = [head[x.start():] for x in PATH_FROM.finditer(head)]
            paths = [pathlib.Path(os.path.expanduser(b)) for b in begins]
            rest = PATH_REST.match(s, m.end()).group(0)
            if olds:
                got += [b + rest for b, p in zip(begins, paths) if under(p)][:1]
            elif begins and not any(same(p) or there(p) for p in paths):
                got.append(begins[-1] + rest)
        return got + [o for o in olds if re.search(re.escape(o) + r"(?![A-Za-z0-9_.-])", s) and not any(o in g for g in got)]

    def shown(f):
        try:
            return "~/" + f.relative_to(home).as_posix()
        except ValueError:
            return str(f)
    bindir = home / ".local/bin"
    for p in sorted(bindir.iterdir()) if bindir.is_dir() else []:
        if p.is_symlink() and (p.name.startswith("kit") or p.name in ("todo", "connector-guard", "vsdx-finish")):
            target = os.readlink(p)
            target = target[4:] if target.startswith("\\\\?\\") else target       # Windows hands a link's target back with this in front
            if not p.exists() or under(target):
                out.append((f"~/.local/bin/{p.name}", "a command's link", target))
    agents = home / "Library/LaunchAgents"
    for label, f in [("Claude Code's settings", home / ".claude/settings.json"), ("Kit's config", kit / ".install/shared/morning/config"), ("your shell's start-up file", home / ".zshrc"),
                     ("your shell's start-up file", home / ".bash_profile"), ("your shell's start-up file", home / ".bashrc")] \
            + [("a scheduled job", f) for f in (sorted(agents.glob("*.plist")) if agents.is_dir() else [])]:
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        for p in sorted({x for s in _strings(f, raw) for x in stale(s)}):
            out.append((shown(f), label, p))
    odd = [c for c in str(kit) if ord(c) > 127 or c in " '\"()&"]
    print(f"Kit is at {kit}" + (" (a name with spaces or letters outside plain ASCII: every one of Kit's own commands is tested under one like it)" if odd else "") + ".")
    for where, what, points in out:
        print(f"  {where} ({what}) still points at {points}")
    print((f"{desk.plural(len(out), 'place')} still point{'s' if len(out) == 1 else ''} at an old place. Run the installer's update from the new folder to rewrite the links and jobs; the settings lines are yours to change."
           if out else "Nothing Kit can see points at an old place.") + ("" if olds else " (--from OLD-FOLDER looks for one by name.)"))
    return 1 if out else 0


# ------------------------------------------------------------------ how sure is this release? (o4)
OUTSIDE = (("the mail app", r"kitmail|osascript.*Mail|Outlook"), ("the calendar", r"kitcal|kit_calread|EventKit|icalBuddy"), ("Claude", r"\bclaude\b.*-p|run_claude|kit_providers|\"claude\""),
           ("messages", r"imessage|iMessage|send_text|kit_texts"), ("the keychain", r"find-generic-password|kit_secrets|CredRead"), ("the scheduler", r"launchctl|schtasks"),
           ("the internet", r"urllib\.request|urlopen"), ("speech", r"\bsay\b.*-v|SAPI|afplay"))


def cmd_sure(argv):
    import kit_commands as kc
    as_json, root = desk.flag(argv, "--json"), desk.opt(argv, "--root")
    desk.done(argv, "kit-release sure [--json]")
    top = pathlib.Path(root).expanduser() if root else HERE.parent
    tests = top / "tests"
    if not tests.is_dir():
        raise desk.Fail(f"no tests folder at {tests}: this reads a clone of Kit, where the tests are")
    body = {}
    for f in sorted(tests.glob("test_*")):
        try:
            body[f.name] = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    reg = kc.load(top)
    areas = {a.get("id") or a.get("name"): a.get("title") or a.get("name") for a in reg.get("areas", []) if isinstance(a, dict)} if isinstance(reg.get("areas"), list) else dict(reg.get("areas") or {})
    out = {}
    for c in kc.commands(reg):
        name, area = c.get("name"), c.get("area") or "other"
        if not name:
            continue
        rx = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])")
        by = [t for t, text in body.items() if rx.search(text)]
        try:
            code = (top / "shared/bin" / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            code = ""
        edge = [what for what, pat in OUTSIDE if re.search(pat, code)]
        a = out.setdefault(area, {"title": areas.get(area) if isinstance(areas.get(area), str) else area, "commands": 0, "tried": 0, "imitated": [], "never": []})
        a["commands"] += 1
        a["tried"] += bool(by)
        if by and edge:
            a["imitated"].append((name, edge))
        if not by:
            a["never"].append(name)
    if as_json:
        print(json.dumps({k: dict(v, imitated=[{"name": n, "stands_in_for": e} for n, e in v["imitated"]]) for k, v in out.items()}, indent=1))
        return 1 if any(v["never"] for v in out.values()) else 0
    print(f"How sure is this release? {len(body)} test files, by what you do with Kit:")
    for k, v in out.items():
        print(f"  {v['title']}: {v['commands']} commands; {v['tried']} tried by a test, {len(v['imitated'])} of those with a stand-in at the edge; {len(v['never'])} never tried"
              + (": " + ", ".join(v["never"][:8]) + (" ..." if len(v["never"]) > 8 else "") if v["never"] else ""))
    kinds = {}
    for v in out.values():
        for _n, edge in v["imitated"]:
            for e in edge:
                kinds[e] = kinds.get(e, 0) + 1
    print("Only imitated: " + ("; ".join(f"{e} ({n} commands)" for e, n in sorted(kinds.items(), key=lambda x: -x[1])) or "nothing")
          + ". There the command's own working was tried, and the outside program was a stand-in: the first real run is the test.")
    never = sum(len(v["never"]) for v in out.values())
    print(f"{never} command{'s' if never != 1 else ''} no test names. By the names in the tests: a command tried only through another isn't counted.")
    return 1 if never else 0


# ------------------------------------------------------------------ what the backup hasn't got yet (n69)
def cmd_behind(bk, argv):
    """bk is kit-backup itself: which files a backup takes, and when the last good one was made."""
    as_json = "--json" in argv
    desk.done([a for a in argv if a != "--json"], "kit-backup behind [--json]")
    try:
        st = json.loads(bk.STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    made = None
    if isinstance(st, dict) and st.get("ok") and st.get("made"):
        try:
            made = dt.datetime.fromisoformat(st["made"])
        except ValueError:
            made = None
    files = bk.walk(bk.KIT, bk.backup_dir().resolve() if bk.backup_dir().exists() else None)
    by = {}
    for rel in files:
        try:
            m = dt.datetime.fromtimestamp((bk.KIT / rel).stat().st_mtime)
        except OSError:
            continue
        if made is None or m > made:
            desk_name = rel.split("/")[1] if rel.startswith(".install/") and rel.count("/") > 1 else rel.split("/")[0] if "/" in rel else pathlib.Path(rel).stem
            g = by.setdefault(desk_name, {"n": 0, "oldest": m})
            g["n"] += 1
            g["oldest"] = min(g["oldest"], m)
    rows = sorted(by.items(), key=lambda x: x[1]["oldest"])
    if as_json:
        print(json.dumps({"last_good": made.isoformat(timespec="seconds") if made else None, "behind": [{"desk": k, "records": v["n"], "oldest": v["oldest"].isoformat(timespec="seconds")} for k, v in rows]}, indent=1))
        return 1 if rows else 0
    print("The last good backup: " + (f"{made:%d-%b-%Y %H:%M}." if made else "none that checked out (kit-backup makes one)."))
    for k, v in rows:
        print(f"  {k}: {v['n']} record{'s' if v['n'] != 1 else ''} added or changed since, the oldest {v['oldest']:%d-%b %H:%M}")
    total = sum(v["n"] for _k, v in rows)
    print(f"{total} record{'s' if total != 1 else ''} in {desk.plural(len(rows), 'desk')} the backup hasn't got yet. Names and counts only." if rows else "By the files' dates, nothing has changed since. A file put back with an old date wouldn't show here: kit-backup makes a new one.")
    return 1 if rows else 0


# ------------------------------------------------------------------ what went to the home model (n70)
def cmd_sent(kl, argv):
    """kl is kit_lane: the lane's own log. One line a job: the files, the size, what was cut, and whether the answer was kept."""
    days, every, as_json = int(desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 366, True)), desk.flag(argv, "--all"), desk.flag(argv, "--json")
    desk.done(argv, "kit-lane sent [--days 7] [--all] [--json]")
    t, rows = kit_day.today(), []
    for month in sorted({(t - dt.timedelta(days=n)).strftime("%Y-%m") for n in range(days + 1)}):
        for r in kl.month_records(month):
            try:
                at = dt.datetime.fromisoformat(r["at"])
            except (KeyError, ValueError, TypeError):
                continue
            if 0 <= (t - at.date()).days <= days and (every or r.get("lane") == "personal"):
                rows.append(r)
    if as_json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in sorted(rows, key=lambda r: r["at"]):
        files = ", ".join(r.get("files") or []) or "(typed in, no file)"
        print(f"{r['at'][:16].replace('T', ' ')} {r.get('job', '?')} to {r.get('model', '?')} ({r.get('lane', '?')} lane): {files}; "
              + (f"{r['chars']:,} characters sent" if r.get("chars") is not None else "size not kept (an older job)") + (f", {r['cut']:,} cut to fit" if r.get("cut") else ", nothing cut")
              + f"; {'answered' if r.get('outcome') == 'ok' else 'failed'}" + (f", answer kept as {r['kept']}" if r.get("kept") else ", answer shown and not kept" if r.get("outcome") == "ok" else ""))
    print(f"{desk.plural(len(rows), 'job')} in the last {days} days" + ("" if every else " on your own server (the personal lane; --all for every lane)") + ". File names and sizes only: nothing that was in them.")
    return 0


# ------------------------------------------------------------------ one decision, every way it's told (o6)
def four(group, what, how, speak):
    """One waiting decision told four ways from the same words: a text, JSON, the page, and out loud."""
    return {"text": f"{what} ({group.lower()})", "json": {"status": "waiting", "group": group, "what": what, "how": how}, "page": f"- {what}: `{how}`",
            "aloud": speak(f"{group}: {what}.")}


def cmd_told(ap, argv):
    """ap is kit-approvals itself. Every waiting decision in its four tellings, with the ones whose words differ between them."""
    desk.done(argv, "kit-approvals told")
    import kit_spoken                          # how the audio brief says a line: Kit's one way of saying it aloud
    speak = lambda s: kit_spoken.speakable(s, kd.today())  # noqa: E731
    groups = ap.collect()
    tellings = (("the page", ap.page(groups)), ("the JSON", json.dumps({t: [{"what": w, "how": h} for w, h in items] for t, items in groups}, ensure_ascii=False)))
    n = bad = 0
    core = lambda s: re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split()  # noqa: E731
    for title, items in groups:
        for what, how in items:
            n += 1
            told = four(title, what, how, speak)
            miss = [name for name, text in tellings if what not in text and json.dumps(what, ensure_ascii=False)[1:-1] not in text]
            said = core(told["aloud"])
            lost = [w for w in core(what) if len(w) > 3 and not w.isdigit() and w not in said and not re.fullmatch(r"[a-z]\d+", w)]
            if miss or len(lost) > max(1, len(core(what)) // 3):
                bad += 1
            print(f"{title}: {what}")
            print(f"  text:     {told['text']}\n  JSON:     {json.dumps(told['json'], ensure_ascii=False)}\n  page:     {told['page']}\n  out loud: {told['aloud']}")
            if miss:
                print(f"  NOT THE SAME: {', '.join(miss)} doesn't carry these words")
            if len(lost) > max(1, len(core(what)) // 3):
                print(f"  NOT THE SAME: out loud loses {', '.join(lost[:6])}")
    print(f"{desk.plural(n, 'decision')} waiting, each told four ways from the same words" + (f"; {bad} where a telling differs." if bad else "; every telling carries the same words and the same status.") if n else "Nothing is waiting, so there's nothing to tell.")
    return 1 if bad else 0
