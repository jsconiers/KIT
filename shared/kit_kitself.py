"""kit_kitself: Kit looking after its own records (1.9.2).

  note_sync(kit, side, want, ticked)   the to-do sync's memory: which items came, went, or changed date, for `loops`
  paused(kit)                          the items the sync leaves alone
  cmd_loops(argv)                      kit-sync-doctor loops: an item two sides keep moving back and forth, and a pause for it
  cmd_sweep(argv)                      kit-retention sweep: desk records past their keep period, archived or deleted on your yes
  cmd_newdesk(argv)                    kit-commands desk: a new private desk from one command
  cmd_pack(argv)                       kit-project pack: a closed project that can still be read without Kit
"""
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
import pathlib
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # run by its path, isolated too
import kit_daily as kd  # noqa: E402
import kit_desk as desk  # noqa: E402
import kit_holds  # noqa: E402
import kit_ledger  # noqa: E402
import kit_logs  # noqa: E402
import kit_save  # noqa: E402
import kit_shown  # noqa: E402

SYNC = ".install/state/sync-history.json"
KEEP = 21                                   # days of the sync's memory


def _id(title):
    return hashlib.sha256(" ".join(title.lower().split()).encode("utf-8")).hexdigest()[:16]


def _sync(kit):
    p = pathlib.Path(kit) / SYNC
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return p, d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return p, {}


def paused(kit):
    return set(_sync(kit)[1].get("paused", []))


def note_sync(kit, side, want, ticked=()):
    """WANT: the items on the list now, [{"title", "due"}]; TICKED: titles checked off on the device. Titles are kept only as a
    digest. Never raises: the sync goes on without its memory."""
    try:
        p, d = _sync(kit)
        now, key = dt.datetime.now().isoformat(timespec="minutes"), side or "all"
        was = d.setdefault("now", {}).get(key)
        cur = {_id(x["title"]): x.get("due") or "" for x in want}
        ev = d.setdefault("events", [])
        if was is not None:
            ev += [[now, key, i, "came", cur[i]] for i in cur if i not in was]
            ev += [[now, key, i, "went", was[i]] for i in was if i not in cur]
            ev += [[now, key, i, f"date {was[i] or 'none'} to {cur[i] or 'none'}", cur[i]] for i in cur if i in was and was[i] != cur[i]]
        ev += [[now, key, _id(t), "checked off", ""] for t in ticked]
        if was == cur and not ticked:
            return
        cut = (dt.datetime.now() - dt.timedelta(days=KEEP)).isoformat(timespec="minutes")
        d["now"][key], d["events"] = cur, [e for e in ev if e[0] >= cut][-4000:]
        p.parent.mkdir(parents=True, exist_ok=True)
        kit_ledger.write_text(p, json.dumps(d) + "\n", keep_previous=False)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit):
        pass


def loops(d, days=7):
    """[(item, why, its last changes)]: came back three times, or its date went to and fro."""
    cut, by, out = (kd.now() - dt.timedelta(days=days)).isoformat(timespec="minutes"), {}, []
    for e in d.get("events", []):
        if e[0] >= cut:
            by.setdefault((e[1], e[2]), []).append(e)
    for (_side, i), es in by.items():
        came, dates = sum(1 for e in es if e[3] == "came"), [e[3] for e in es if e[3].startswith("date ")]
        fro = sum(1 for a in dates for b in dates if a != b and a[5:].split(" to ")[::-1] == b[5:].split(" to ")) // 2
        if came >= 3:
            out.append((i, f"came back {came} times", es[-6:]))
        elif len(dates) >= 3 and fro:
            out.append((i, f"its date went back and forth, {len(dates)} changes", es[-6:]))
    return out


def _titles():
    out = {}
    for line in kd.queue_lines():
        m = re.match(r"\s*- \[.\] \*\*(.+?)\*\*", line)
        if m:
            out[_id(m.group(1))] = m.group(1)
    return out


def cmd_loops(argv):
    prog, p = "kit-sync-doctor", desk.kit() / SYNC
    if argv[:1] and argv[0] in ("pause", "resume"):
        _p, d = _sync(desk.kit())
        hold = argv[0] == "pause"
        rows = [i for i, _w, _e in loops(d)] if hold else sorted(d.get("paused", []))
        if len(argv) != 2 or not argv[1].isdigit():
            raise desk.Fail(f"{prog} loops {argv[0]} N, by its number in the list (1 to {len(rows)})")
        seen = (kit_shown.last("sync-loops") or {}).get("rows") if hold else None
        if seen:                              # the item that was N when the list was last shown: the list is worked out again each time,
            if not 1 <= int(argv[1]) <= len(seen):                                 # and over the days you asked for then (1.9.7)
                raise desk.Fail(f"{prog} loops pause N, by its number in the list you were shown (1 to {len(seen)})")
            i = seen[int(argv[1]) - 1]
        elif not 1 <= int(argv[1]) <= len(rows):
            raise desk.Fail(f"{prog} loops {argv[0]} N, by its number in the list (1 to {len(rows)})")
        else:
            i = rows[int(argv[1]) - 1]
        d["paused"] = sorted(set(d.get("paused", [])) | {i}) if hold else [x for x in d.get("paused", []) if x != i]
        kit_ledger.write_text(p, json.dumps(d) + "\n", keep_previous=False)
        print(f"{'Paused' if hold else 'Resumed'}: {_titles().get(i, 'an item no longer on your list')}." + (" It stays in QUEUE.md and leaves the phone's list until you resume it." if hold else ""))
        return 0
    days = desk.number(desk.opt(argv, "--days", "7"), "--days", 1, KEEP, True)
    desk.done(argv, f"{prog} loops [--days 7] | loops pause N | loops resume N")
    _p, d = _sync(desk.kit())
    names, got = _titles(), loops(d, days)
    kit_shown.show("sync-loops", [i for i, _w, _e in got])                          # `loops pause N` goes by these numbers (1.9.7)
    for n, (i, why, es) in enumerate(got, 1):
        print(f"{n}. {names.get(i, 'an item no longer on your list')}: {why}" + (" (paused)" if i in d.get("paused", []) else ""))
        for e in es:
            print(f"     {e[0].replace('T', ' ')}  {e[3]}")
    if not got:
        print(f"No item has gone back and forth in the last {days} days." if d.get("events") or d.get("now") else "The sync has no memory yet; it starts with its next run.")
    else:
        print(f"Two sides are likely changing it. {prog} loops pause N leaves one out of the sync.")
    for n, i in enumerate(sorted(d.get("paused", [])), 1):
        print(f"Paused {n}. {names.get(i, 'an item no longer on your list')}")
    return 1 if got else 0


# ------------------------------------------------------------------ records past their keep period (17)
# [desk, file, list, the field that says it's over, the field its age counts from, days kept, what's proposed]
SWEEP = [
    ["kit-lent", "lent.json", "things", "done", "done", 365, "delete"],
    ["kit-triage later", "threads/later.json", "rows", "done", "done", 90, "delete"],
    ["kit-threads", "threads/threads.json", "requests", "closed", "closed", 730, "archive"],
    ["kit-answers, asked", "answers-asked.json", "asked", "on", "on", 365, "delete"],
    ["kit-wsjf waiting", "decisions/waiting.json", "rows", "done", "done", 730, "archive"],
    ["kit-author concerns", "author/readers/concerns.json", "*", "done", "done", 730, "archive"],
    ["kit-golive windows", "golive/windows.json", "windows", "until", "until", 180, "delete"],
]


def sweep_rules():
    """Kit's own, then yours: memory/context/desk-retention.json, {"rules": [{"desk", "file", "list", "over", "since", "days",
    "action"}]}; one for the same file and list takes the place of Kit's, and "days": 0 turns it off."""
    out = {(r[1], r[2]): dict(zip(("desk", "file", "list", "over", "since", "days", "action"), r)) for r in SWEEP}
    for p in (desk.kit() / ".install" / "desk-retention.json", desk.kit() / "memory" / "context" / "desk-retention.json"):
        if not p.is_file():
            continue
        try:
            rows = json.loads(p.read_text(encoding="utf-8-sig"))["rules"]
            for r in rows:
                rel = pathlib.PurePosixPath(str(r["file"]))
                if rel.is_absolute() or ".." in rel.parts or r.get("action", "archive") not in ("archive", "delete") or int(r["days"]) < 0:
                    raise ValueError(r["file"])
                out[(r["file"], r["list"])] = {"desk": str(r.get("desk") or r["file"]), "file": r["file"], "list": r["list"], "over": r.get("over", ""), "since": r["since"], "days": int(r["days"]),
                                              "action": r.get("action", "archive")}
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise desk.Fail(f"{p.name} can't be used ({type(e).__name__}: {str(e)[:80]}): nothing is swept until it's fixed")
    return [r for r in out.values() if r["days"]]


def _day(v):
    m = re.match(r"\d{4}-\d{2}-\d{2}", str(v or ""))
    if m:
        try:
            return dt.date.fromisoformat(m.group(0))
        except ValueError:
            return None
    return kd.parse_date(str(v or "")) if v else None


def _lists(d, name):
    """The lists a rule means: one by its name ("a.b" goes inside), or "*" for every list of records in the file."""
    if name == "*":
        return [v for v in d.values() if isinstance(v, list)] if isinstance(d, dict) else [d] if isinstance(d, list) else []
    for k in name.split(".") if name else []:
        d = d.get(k) if isinstance(d, dict) else None
    if isinstance(d, dict):
        return [d]
    return [d] if isinstance(d, list) else []


def past(rule, d, today):
    """[(the list or mapping it's in, its key, the record)] past the rule's keep period."""
    out = []
    for box in _lists(d, rule["list"]):
        for k, r in list(box.items()) if isinstance(box, dict) else list(enumerate(box)):
            if not isinstance(r, dict) or rule["over"] and not r.get(rule["over"]):
                continue
            on = _day(r.get(rule["since"]))
            if on and (today - on).days > rule["days"]:
                out.append((box, k, r))
    return out


def _plan_file(kit):
    return kit / ".install" / "retention-sweep.json"


def _planned(r, gone):
    """What a line of the sweep stands for: the desk, what's done, and exactly which records (1.9.3)."""
    ids = sorted(hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16] for _b, _k, x in gone)
    return {"file": r["file"], "list": r["list"], "action": r["action"], "records": hashlib.sha256(" ".join(ids).encode()).hexdigest()[:20], "n": len(ids)}


def _due(r, d, today, holds):
    """(the records past their time that no hold covers, how many a hold keeps)."""
    got = past(r, d, today)
    folders = {p.lower() for p in holds} & {x.lower() for x in pathlib.PurePosixPath(r["file"]).parts[:-1]}
    free = [] if folders else [g for g in got if not kit_holds.on_record(g[2], holds)]
    return free, len(got) - len(free)


def _holds_now(kit):
    try:
        return kit_holds.read(kit)
    except kit_holds.Unreadable as e:
        raise desk.Fail(f"{e}, so nothing more is archived or deleted until it's mended")


def cmd_sweep(argv):
    yes, brief = desk.flag(argv, "--yes"), desk.flag(argv, "--brief")
    kit, today = desk.kit(), kd.today()
    try:
        holds = kit_holds.read(kit)
    except kit_holds.Unreadable as e:
        if brief:
            print(f"Records past their keep period\n- Not looked at: {e}")
            return 0
        raise desk.Fail(f"{e}, so nothing is archived or deleted until it's mended")
    if "all" in holds and not brief:
        raise desk.Fail("there's a legal hold on everything: nothing is archived or deleted until it's released (kit-retention holds)")
    found, kept = [], 0
    for r in sweep_rules():
        p = kit / r["file"]
        if not p.is_file():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            if not brief:
                print(f"{r['desk']}: its file can't be read, so nothing in it is looked at")
            continue
        gone, held = _due(r, d, today, holds)
        kept += held
        if gone:
            found.append((r, gone))
    if brief:
        if found:
            print(f"Records past their keep period\n- {desk.plural(sum(len(g) for _r, g in found), 'record')} in {desk.plural(len(found), 'desk')}: kit-retention sweep")
        return 0
    plan, which = _plan_file(kit), desk.opt(argv, "--plan")
    try:                                                 # every list looked at today, each by its own name (1.9.3)
        seen = json.loads(plan.read_text(encoding="utf-8"))
        seen = dict(seen["plans"]) if seen["on"] == today.isoformat() else {}
    except (OSError, ValueError, KeyError, TypeError):
        seen = {}
    if not yes:
        desk.done(argv, "kit-retention sweep [N ... --plan ID --yes]")
        lines = [_planned(r, g) for r, g in found]
        name = hashlib.sha256(json.dumps(lines, sort_keys=True).encode()).hexdigest()[:6]
        for i, (r, g) in enumerate(found, 1):
            print(f"{i}. {r['desk']}: {desk.plural(len(g), 'record')} finished more than {desk.plural(r['days'], 'day')} ago; {r['action']}")
        if kept:
            print(f"{desk.plural(kept, 'record')} past the time, kept by a hold (kit-retention holds).")
        print(f"Nothing was changed. kit-retention sweep N [N ...] --plan {name} --yes does the ones you name. Archived ones go to .install/archive/desks, for you alone; deleted ones are gone from Kit "
              "(a backup may still have them until it ages out)." if found else "No desk has a record past its keep period.")
        seen.pop(name, None)
        if lines:
            seen[name] = lines
        kit_save.as_json(plan, {"on": today.isoformat(), "plans": dict(list(seen.items())[-20:])}, 0o600)
        return 0
    if not seen:
        raise desk.Fail("look at the list first, today: kit-retention sweep")
    if which and which not in seen:
        raise desk.Fail(f"no list {which} was shown today: kit-retention sweep")
    if not which and len(seen) > 1:
        raise desk.Fail("the list has been shown more than one way today, so say which you mean by its --plan, as it was printed. Nothing was changed")
    lines = seen[which or next(iter(seen))]
    if not argv or not all(a.isdigit() and 1 <= int(a) <= len(lines) for a in argv):
        raise desk.Fail(f"which ones? kit-retention sweep N [N ...] --yes, by number (1 to {len(lines)})")
    # No hold can be put on or let go while this goes on (kit-retention hold waits its turn), and the list of them is read again once
    # every file is held, and once more before each is saved. Each file is held and read again, and what it would lose is compared with what you saw, before any is changed.
    kit_ledger.hold(kit / kit_holds.WHERE, desk="kit-retention holds")
    todo, files, rules = [], {}, {(r["file"], r["list"], r["action"]): r for r in sweep_rules()}
    for i in sorted({int(a) for a in argv}):
        want = lines[i - 1]
        r = rules.get((want["file"], want.get("list"), want["action"]))
        if want["file"] not in files:
            files[want["file"]] = kit_ledger.load(kit / want["file"], {}, desk="kit-retention", for_update=True)
            holds = _holds_now(kit)
        d = files[want["file"]]
        gone = _due(r, d, today, holds)[0] if r else []
        if not r or _planned(r, gone) != want:
            raise desk.Fail(f"{i} isn't what you looked at any more, so nothing was changed. See the list again: kit-retention sweep")
        todo.append((r, d, gone))
    for n, (r, d, gone) in enumerate(todo):
        p, holds = kit / r["file"], _holds_now(kit)
        if len(_due(r, d, today, holds)[0]) != len(gone):
            raise desk.Fail(f"a hold was put on while this was going, so {r['desk']} wasn't touched" + (" (the ones above were done)" if n else "") + ". See the list again: kit-retention sweep")
        if r["action"] == "archive":
            a = kit / ".install" / "archive" / "desks" / f"{re.sub(r'[^a-z0-9]+', '-', r['file'].lower()).strip('-')}-{today.year}.json"
            a.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            had = kit_ledger.load(a, {"records": []}, desk="kit-retention", for_update=True)
            had["records"] += [{"desk": r["desk"], "archived": today.isoformat(), "record": x} for _b, _k, x in gone]
            kit_ledger.save(a, had, desk="kit-retention")
        for box, k, x in gone:
            at = k if isinstance(box, dict) else next((i for i, y in enumerate(box) if y is x), None)
            if at is not None:
                box.pop(at)
        kit_ledger.save(p, d, desk="kit-retention")
        prev = kit_ledger.previous(p)
        if r["action"] == "delete" and prev.is_file():
            prev.unlink()                                   # the copy one save back still had them
        print(f"{r['desk']}: {desk.plural(len(gone), 'record')} {'archived' if r['action'] == 'archive' else 'deleted'}.")
    plan.unlink()
    try:
        import kit_undo
        kit_undo.forget(*[r["file"] for r, _d, _g in todo if r["action"] == "delete"])
    except Exception:  # noqa: BLE001 - undo's copies age out by themselves
        kit_logs.note()
        pass
    return 0


# ------------------------------------------------------------------ a new desk (18)
DESK = '''#!/usr/bin/env python3
"""kit-@NAME@: @ABOUT@ (a desk of yours, made with kit-commands desk).

  kit-@NAME@                     what's open
  kit-@NAME@ add "@FIRST@"@OPTS@
  kit-@NAME@ done N              finished
  kit-@NAME@ remove N
  kit-@NAME@ brief               the brief's lines: how many are open, and those due in a week

Its records are @NAME@/@NAME@.json in Kit's folder, for you alone and out of Kit's history.
"""
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path.home() / "Claude/Agents/kit/.install/shared"))
here = pathlib.Path(__file__).resolve().parent.parent
for p in (here / "shared", here):
    if (p / "kit_desk.py").is_file():
        sys.path.insert(0, str(p))
import kit_daily as kd  # noqa: E402
import kit_desk as desk  # noqa: E402

PROG, DATA, FIELDS = "kit-@NAME@", desk.kit() / "@NAME@" / "@NAME@.json", @FIELDS@


def load(write=False):
    return desk.load(DATA, PROG, {"rows": []}, write)


def cmd_list(argv):
    desk.done(argv, PROG)
    rows = [r for r in load()["rows"] if not r["done"]]
    for r in rows:
        print(f"{r['id']}. {r['what']}" + "".join(f"; {f}: {kd.fmt(dt.date.fromisoformat(r[f])) if f in ('due', 'date') else r[f]}" for f in FIELDS if r.get(f)))
    if not rows:
        print("Nothing open.")
    return 0


def cmd_add(argv):
    got = {f: desk.opt(argv, "--" + f, "") for f in FIELDS}
    what = " ".join(argv).strip()
    if not what:
        raise desk.Fail("what? " + PROG + ' add "..."')
    desk.no_secret(what, *got.values())
    for f in ("due", "date"):
        if got.get(f):
            got[f] = desk.day_of(got[f]).isoformat()
    d = load(True)
    d["rows"].append(dict(got, id=desk.new_id(d), what=what[:300], added=kd.today().isoformat(), done=""))
    desk.save(DATA, d, PROG)
    print(f"{d['rows'][-1]['id']}. {what}")
    return 0


def cmd_done(argv):
    d = load(True)
    r = desk.find(d["rows"], " ".join(argv), "one", "what")
    r["done"] = kd.today().isoformat()
    desk.save(DATA, d, PROG)
    print(f"Done: {r['what']}")
    return 0


def cmd_remove(argv):
    d = load(True)
    r = desk.find(d["rows"], " ".join(argv), "one", "what")
    d["rows"].remove(r)
    desk.save(DATA, d, PROG)
    print(f"Removed: {r['what']}")
    return 0


def cmd_brief(argv):
    rows = [r for r in load()["rows"] if not r["done"]]
    soon = [r for r in rows if r.get("due") and r["due"] <= (kd.today() + dt.timedelta(days=7)).isoformat()]
    if soon:
        print(f"@TITLE@ (personal)\\n- {desk.plural(len(soon), 'one')} due within a week, {len(rows)} open: " + PROG)
    return 0


if __name__ == "__main__":
    try:
        import kit_undo
        kit_undo.watch()
    except ImportError:
        pass
    sys.exit(desk.run(PROG, __doc__, {"add": cmd_add, "done": cmd_done, "remove": cmd_remove, "brief": cmd_brief}, cmd_list, sys.argv[1:]))
'''
TEST = '''#!/usr/bin/env python3
"""kit-@NAME@ on a Kit of its own, with made-up records. Run: python3 test_@FILE@.py"""
import os
import pathlib
import stat
import subprocess
import sys
import tempfile

TOOL = pathlib.Path(__file__).resolve().parent.parent / "bin" / "kit-@NAME@"
tmp = pathlib.Path(tempfile.mkdtemp())
(tmp / "kit").mkdir()
ENV = dict(os.environ, KIT_DIR=str(tmp / "kit"), HOME=str(tmp), KIT_TODAY="2027-01-04", UNDO="off", 
           PYTHONPATH=os.pathsep.join([str(pathlib.Path(__file__).resolve().parent.parent / "shared"), os.environ.get("PYTHONPATH", "")]))
bad = 0


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


def ok(cond, what):
    global bad
    bad += not cond
    print(("ok   " if cond else "FAIL ") + what)


ok(run("add", "A made-up one")[0] == 0 and "A made-up one" in run()[1], "add and list")
f = tmp / "kit/@NAME@/@NAME@.json"
ok(os.name == "nt" or not f.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO), "its records are for you alone")
ok(run("add", "the password is hunter22")[0] == 1, "a password is refused")
ok(run("done", "1")[0] == 0 and "Nothing open" in run()[1], "done")
ok(run("brief") == (0, ""), "nothing due, nothing said")
sys.exit(1 if bad else 0)
'''


def cmd_newdesk(argv):
    yes, about = desk.flag(argv, "--yes"), desk.opt(argv, "--about")
    fields = [f.strip().lower() for f in (desk.opt(argv, "--fields", "due, note") or "").split(",") if f.strip()]
    if len(argv) != 1 or not re.fullmatch(r"[a-z][a-z0-9-]{2,24}", argv[0]) or not about:
        raise desk.Fail('kit-commands desk NAME --about "WHAT IT KEEPS" [--fields "who, due, note"] [--yes] (NAME: lowercase letters, 3 to 25)')
    if not all(re.fullmatch(r"[a-z][a-z_]{1,14}", f) and f not in ("id", "what", "added", "done") for f in fields) or len(fields) > 6:
        raise desk.Fail('--fields is up to six words, like "who, due, note"')
    name, kit = argv[0], desk.kit()
    cmd = f"kit-{name}"
    shared = pathlib.Path(__file__).resolve().parent
    known = {c.get("name") for c in json.loads((shared / "commands.json").read_text(encoding="utf-8"))["commands"]}
    if cmd in known or (kit / ".install" / "bin" / cmd).exists() or (shared / "bin" / cmd).exists():
        raise desk.Fail(f"there's a {cmd} already")
    if (kit / name).exists():
        raise desk.Fail(f"Kit's folder has {name}/ already; pick another name")
    fill = {"@NAME@": name, "@ABOUT@": " ".join(about.split()).replace('"""', "'").replace("\\", "/")[:160], "@FIRST@": "WHAT", "@OPTS@": "".join(f" [--{f} {'DAY' if f in ('due', 'date') else 'TEXT'}]" for f in fields),
            "@FIELDS@": repr(tuple(fields)) if fields else "()", "@TITLE@": name.replace("-", " ").capitalize(), "@FILE@": name.replace("-", "_")}

    def made(t):
        for k, v in fill.items():
            t = t.replace(k, v)
        return t
    hooks = sorted(int(m.group(1)) for p in (kit / ".install" / "brief.d").glob("*") for m in [re.match(r"(\d+)-", p.name)] if m) if (kit / ".install" / "brief.d").is_dir() else []
    num = next((n for n in range(70, 100) if n not in hooks), 99)
    hook = (kit / ".install" / "brief.d" / (f"{num}-{name}.py" if os.name == "nt" else f"{num}-{name}"))
    files = [(kit / ".install" / "bin" / cmd, made(DESK), 0o755, "the command"),
             (kit / ".install" / "tests" / f"test_{fill['@FILE@']}.py", made(TEST), 0o755, "its test"),
             (hook, "#!/usr/bin/env python3\n# kit-audience: personal\nimport pathlib\nimport subprocess\nimport sys\nk = pathlib.Path(__file__).resolve().parent.parent\n"
                    f"sys.exit(subprocess.run([sys.executable, str(k / \"bin\" / \"{cmd}\"), \"brief\"]).returncode)\n", 0o700, "its line in the brief, for you alone"),
             (kit / name / ".gitignore", "*\n", 0o600, "its folder, for you alone and out of Kit's history")]
    print(f"{cmd}: {fill['@ABOUT@']}")
    for p, _t, _m, what in files:
        print(f"  {p.relative_to(kit)}: {what}")
    print(f"  .install/privacy.json: {name}/ declared private, so texts, chats, and other models never read it")
    if os.name != "nt":
        print(f"  ~/.local/bin/{cmd}: the link you run it by")
    print("The encrypted backup takes all of Kit's folder, this desk with it.")
    if not yes:
        print("Nothing was written. Add --yes to make it.")
        return 0
    for p, text, mode, _w in files:
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if p.parent == kit / name else 0o777)
        p.write_text(text, encoding="utf-8", newline="\n") if sys.version_info >= (3, 10) else p.write_bytes(text.encode("utf-8"))
        if os.name != "nt":
            os.chmod(p, mode)
    pf = kit / ".install" / "privacy.json"
    d = kit_ledger.load(pf, {}, desk="kit-commands", for_update=True)
    d.setdefault("folders", {})[name] = {"audience": "private", "what": fill["@ABOUT@"][:80]}
    kit_ledger.save(pf, d, desk="kit-commands")
    kit_ledger.release()
    if os.name != "nt":
        link = pathlib.Path.home() / ".local" / "bin" / cmd
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists() and not link.is_symlink():
            link.symlink_to(kit / ".install" / "bin" / cmd)
    import subprocess
    r = subprocess.run([sys.executable, str(files[1][0])], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(shared)))
    print("Made. Its test: " + ("passed." if r.returncode == 0 else "FAILED:\n" + r.stdout[-600:] + r.stderr[-600:]))
    return r.returncode


# ------------------------------------------------------------------ a closed project you can still read (20)
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>@TITLE@</title>
<style>body{font:17px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#111;background:#fff}input{font:inherit;width:100%;padding:.5rem;box-sizing:border-box}
li{margin:.6rem 0}mark{background:#ffe08a;color:#111}.small{color:#444;font-size:.9rem}a{color:#0b4f8a}</style></head>
<body><main><h1>@TITLE@</h1><p>@GUIDE@</p><label for="q">Search every document</label><input id="q" type="search" autocomplete="off">
<p id="n" class="small" role="status"></p><ol id="out"></ol><noscript><p>The search needs JavaScript. files.csv lists every document.</p></noscript></main>
<script>
const docs=@DATA@;const $=i=>document.getElementById(i);
function show(){const words=$("q").value.toLowerCase().split(/\\s+/).filter(Boolean);const out=$("out");out.textContent="";let n=0;
for(const d of docs){const low=(d.p+" "+d.t).toLowerCase();if(words.length&&!words.every(w=>low.includes(w)))continue;n++;if(n>200)continue;
const li=document.createElement("li"),a=document.createElement("a");a.href="files/"+d.p.split("/").map(encodeURIComponent).join("/");a.textContent=d.p;li.append(a);
const s=document.createElement("div");s.className="small";const at=words.length?Math.max(0,d.t.toLowerCase().indexOf(words[0])-80):0;const bit=d.t.slice(at,at+260);
if(words.length){const i=bit.toLowerCase().indexOf(words[0]);if(i>=0){s.append(bit.slice(0,i));const m=document.createElement("mark");m.textContent=bit.slice(i,i+words[0].length);s.append(m,bit.slice(i+words[0].length));}else s.textContent=bit;}else s.textContent=d.w;
li.append(s);out.append(li);}$("n").textContent=n+(n===1?" document":" documents")+(n>200?", the first 200 shown":"");}
$("q").addEventListener("input",show);show();
</script></body></html>
"""
SKIP = re.compile(r"(?:^|/)(?:\.git|\.DS_Store|node_modules|__pycache__|~\$[^/]*|Thumbs\.db)(?:/|$)")


def cmd_pack(argv):
    yes, why = desk.flag(argv, "--yes"), desk.opt(argv, "--about", "")
    root = kd.library_root()
    if not root:
        raise desk.Fail("no library root yet (memory/context/library.md)")
    if len(argv) != 1:
        raise desk.Fail('kit-project pack SLUG [--about "ONE SENTENCE"] [--yes]')
    src = pathlib.Path(root) / "artifacts" / argv[0]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", argv[0]) or not src.is_dir():
        raise desk.Fail(f"no project {argv[0]!r} in the library")
    import kit_doctext
    rows, size = [], 0
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src).as_posix()
        if SKIP.search(rel) or p.is_symlink() or not p.is_file():
            continue
        rows.append((rel, p))
        size += p.stat().st_size
    if not rows:
        raise desk.Fail("that project has no files")
    out = pathlib.Path(root) / "archive" / f"{argv[0]}-closed-{kd.today().isoformat()}.zip"
    print(f"{argv[0]}: {desk.plural(len(rows), 'file')}, {size / 1e6:.1f} MB, into {out.relative_to(root)}\n  README.txt: what it was, what's in it, and how to read it\n  index.html: a page that searches every document, "
          "with no connection and no Kit\n  files.csv: each file, its size, its date, and its SHA-256\n  files/: the project as it is")
    if not yes:
        print("Nothing was written. Add --yes to pack it. The project's own folder stays where it is.")
        return 0
    if out.exists():
        raise desk.Fail(f"{out.name} is there already")
    docs, listing, latest = [], io.StringIO(), []
    w = csv.writer(listing)
    w.writerow(["file", "bytes", "changed", "sha256"])
    for rel, p in rows:
        w.writerow(["'" + rel if rel[:1] in "=+-@" else rel, p.stat().st_size, f"{dt.datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d}", hashlib.sha256(p.read_bytes()).hexdigest()])
        text = ""
        if p.suffix.lower() in (".docx", ".md", ".txt", ".pdf", ".pptx", ".csv", ".json", ".html"):
            try:
                text = " ".join(b.text for b in kit_doctext.blocks(p)) if p.suffix.lower() in (".docx", ".md", ".txt", ".pdf", ".pptx") else p.read_text(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001 - a file Kit can't read is still packed, and still listed
                kit_logs.note()
                text = ""
        text = " ".join(text.split())[:200_000]
        docs.append({"p": rel, "t": text, "w": kd.clip(text, 240) if text else "(no text to search)"})
        if re.search(r"(?i)(?:^|/)(?:final|published|approved|baseline)", rel) or re.search(r"(?i)\bv?1\.0\b", rel):
            latest.append(rel)
    guide = " ".join(why.split()) or f"The closed project {argv[0]}."
    readme = "\n".join([argv[0], "=" * len(argv[0]), "", guide, "", f"Packed {kd.fmt(kd.today())}. Nothing here needs Kit, a connection, or an account.", "", "To find something: open index.html in any browser and type a word.",
                        "To see everything: files.csv opens in any spreadsheet.", "The documents are in files/, in the folders the project used.", ""] + (["Start with:"] + [f"  files/{x}" for x in latest[:10]] + [""] if latest else [])
                       + ["To check that a file is the one that was packed, compare its SHA-256 with the one in files.csv.", ""])
    data = json.dumps(docs, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")
    page = PAGE.replace("@TITLE@", html.escape(argv[0])).replace("@GUIDE@", html.escape(guide)).replace("@DATA@", data)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("README.txt", readme.replace("\n", "\r\n"))
            z.writestr("index.html", page)
            z.writestr("files.csv", "\ufeff" + listing.getvalue())
            for rel, p in rows:
                z.write(p, "files/" + rel)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip():
                raise desk.Fail("the zip didn't check out; nothing was kept")
        os.replace(tmp, out)
    finally:
        tmp.unlink() if tmp.exists() else None
    print(f"Packed: {out} ({out.stat().st_size / 1e6:.1f} MB). The project's own folder is unchanged.")
    return 0
