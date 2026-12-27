"""kit_permreading: the reading commands that still ask first, for `kit-permissions reading` (1.9.8).

Claude Code asks before it runs a command no allow rule covers. A command of Kit's whose rule lists its words one by one asks for every
word added since, and so does a command with no rule at all, though what the word does is read a list. The registry now says which
forms of a command only read ("reads" under "session" in shared/commands.json; your own commands' in .install/reads.d/*.json). This
sets them against your allow list:

  known(kit)                          [(command, pattern, rule)]: every form Kit knows only reads, the registry's first, then yours
  report(forms, allow, ask, deny, declined)
                                      {"ask": [rule...], "covered": n, "yours": [(rule, the ask or deny rule of yours that catches it)],
                                       "declined": [rule...], "forms": n}
  add(settings, manifest, rules, backup, asks=())
                                      the rules added to settings.json's allow list (a copy of the file kept first), and noted in the
                                      install record as Kit's, so removing Kit takes them out again. ASKS go on the ask list with
                                      them (1.9.9): the rules that still ask when a reading form is told to write
  asks_with(rules, forms, have)       those ask rules, for the reading rules about to be added: a form that only reads until it's
                                      given --write gets a rule that lets it read and a rule that asks when it would write

A form only reads when it changes nothing but Kit's own logs, caches and the list of what a screen last showed; the tests hold each
one to that with a real run. Whether a rule covers a form is judged with the drift check's model of Claude Code's matching, and
your own ask and deny rules win: a form one of them catches is left alone, and named. Nothing is added without `--yes`, in a session,
by you: never from a scheduled run. Standard library only.
"""
import json
import os
import pathlib

import kit_commands
import kit_policy_drift as pd
import kit_save

USAGE = "kit-permissions reading [--json] [--all] | reading --add N[,N...] [--yes] | reading --add-all [--yes]"
PROBE = "kitprobe-arg"


def yours(kit):
    """{command: [patterns]} from .install/reads.d/*.json, and the files that couldn't be read."""
    got, bad = {}, []
    folder = pathlib.Path(kit) / ".install" / "reads.d"
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8-sig"))
            rows = d.get("reads") if isinstance(d, dict) else None
            if not isinstance(rows, dict):
                raise ValueError('no "reads" table')
            for name, pats in rows.items():
                if not (isinstance(name, str) and kit_commands.NAME.match(name) and isinstance(pats, list) and all(isinstance(p, str) and kit_commands.PATTERN.match(p) and "*" not in p[:-1] for p in pats)):
                    raise ValueError(f"{name!r} isn't a command with a list of plain patterns")
                got.setdefault(name, [])
                got[name] += [p for p in pats if p not in got[name]]
        except (OSError, ValueError) as e:
            bad.append((f.name, str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) else type(e).__name__))
    return got, bad


def known(kit, reg=None):
    reg = kit_commands.load() if reg is None else reg
    out = []
    for e in kit_commands.commands(reg):
        out += [(e["name"], p, kit_commands.rule(e["name"], p)) for p in kit_commands.session(e).get("reads") or [] if isinstance(p, str)]
    mine, bad = yours(kit)
    have = {r for _c, _p, r in out}
    for name in sorted(mine):
        out += [(name, p, kit_commands.rule(name, p)) for p in mine[name] if kit_commands.rule(name, p) not in have]
    return out, bad


def sample(name, pattern):
    """A command the form stands for: the word alone, or with something after it."""
    if pattern in ("", "*"):
        return name if pattern == "" else f"{name} {PROBE}"
    return f"{name} {pattern[:-2]} {PROBE}" if pattern.endswith(" *") else f"{name} {pattern}"


def report(forms, allow, ask=(), deny=(), declined=()):
    out = {"ask": [], "covered": 0, "yours": [], "declined": [], "forms": len(forms)}
    for name, pattern, rule in forms:
        how, by = pd.classify(sample(name, pattern), list(ask), list(deny), list(allow))
        if how == "caught":
            out["yours"].append((rule, by))
        elif how == "slips":
            out["covered"] += 1
        elif rule in declined:
            out["declined"].append(rule)
        else:
            out["ask"].append(rule)
    return out


def asks_with(rules, forms, have=(), reg=None):
    """The registry's ask rules that the reading RULES would otherwise let through, less the ones already on the ask list (HAVE)."""
    reg = kit_commands.load() if reg is None else reg
    by = {e["name"]: e for e in kit_commands.commands(reg)}
    form = {rule: (name, pattern) for name, pattern, rule in forms}
    out = []
    for x in rules:
        name, pattern = form.get(x, ("", ""))
        if name in by:
            out += [a for a in kit_commands.asks_under(by[name], pattern) if a and a not in have and a not in out]
    return out


def add(settings, manifest, rules, backup, asks=()):
    settings = pathlib.Path(os.path.realpath(settings))
    raw = settings.read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("permissions", {}), dict) or not isinstance(data.get("permissions", {}).get("allow", []), list):
        raise ValueError("settings.json's permissions aren't the lists Claude Code keeps, so nothing was added")
    allow = data.setdefault("permissions", {}).setdefault("allow", [])
    new = [r for r in dict.fromkeys(rules) if r not in allow]
    if not isinstance(data["permissions"].get("ask", []), list):
        raise ValueError("settings.json's ask list isn't a list, so nothing was added")
    ask = data["permissions"].setdefault("ask", []) if asks else data["permissions"].get("ask", [])
    new_asks = [r for r in dict.fromkeys(asks) if r not in ask]
    if not new and not new_asks:
        return []
    backup.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(backup, raw)
    os.chmod(backup, 0o600)
    allow += new
    ask += new_asks
    mode = settings.stat().st_mode & 0o777
    tmp = settings.with_name(f".{settings.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    json.loads(tmp.read_text(encoding="utf-8"))
    if settings.read_text(encoding="utf-8-sig") != raw:
        tmp.unlink()
        raise ValueError("settings.json changed while this ran, so nothing was added: run it again")
    os.chmod(tmp, mode)
    os.replace(str(tmp), str(settings))
    try:
        man = json.loads(pathlib.Path(manifest).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        man = None
    if isinstance(man, dict) and isinstance(man.get("settings"), dict):
        s = man["settings"]
        mine = s.setdefault("added", {}).setdefault("allow", [])
        mine += [r for r in new if r not in mine]
        if new_asks:
            theirs = s.setdefault("added", {}).setdefault("ask", [])
            theirs += [r for r in new_asks if r not in theirs]
        if s.get("declined"):
            s["declined"] = [r for r in s["declined"] if r not in new]
        kit_save.text(manifest, json.dumps(man, indent=2) + "\n")
    return new + new_asks


def cmd(argv):
    """kit-permissions reading ..."""
    import datetime as dt

    import kit_desk as desk
    import kit_permissions as kp
    import kit_shown
    argv = list(argv)
    as_json, every, yes, add_all = desk.flag(argv, "--json"), desk.flag(argv, "--all"), desk.flag(argv, "--yes"), desk.flag(argv, "--add-all")
    which = desk.opt(argv, "--add")
    desk.done(argv, USAGE)
    home = pathlib.Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(pathlib.Path.home()))
    f = home / ".claude" / "settings.json"
    got = pd.load_settings([pd.managed_path(), f])
    if not any(str(f) == p and state == "read" for p, state in got["files"]):
        raise desk.Fail(f"{f} " + ("can't be read" if f.exists() else "isn't there") + ", so there's no allow list to set these against")
    forms, bad = known(kp.KIT)
    record = pd.installed_record(kp.KIT) or {}
    try:
        declined = (json.loads((kp.KIT / ".install" / "manifest.json").read_text(encoding="utf-8-sig")).get("settings") or {}).get("declined") or []
    except (OSError, ValueError, AttributeError):
        declined = []
    r = report(forms, got["allow"], got["ask"], got["deny"], declined)
    rows = r["ask"]
    if which is not None or add_all:
        import kit_undo
        if os.environ.get("KIT_SCHEDULED") or ".kit." in os.environ.get("XPC_SERVICE_NAME", ""):
            raise desk.Fail("a scheduled run doesn't change your allow list: ask in a session")
        if which is not None and add_all:
            raise desk.Fail("--add N,N or --add-all, not both")
        pick = list(rows)
        if which is not None:
            try:
                want = sorted({int(x) for x in which.split(",") if x.strip()})
            except ValueError:
                raise desk.Fail("--add takes the numbers from the list: --add 1,4,7")
            if not want:
                raise desk.Fail("--add takes the numbers from the list: --add 1,4,7")
            pick = [rows[kit_shown.number("permissions-reading", n, rows, "kit-permissions reading", error=desk.Fail, kit=kp.KIT)] for n in want]
        if not pick:
            print("Nothing to add: every reading command Kit knows already runs without asking.")
            return 0
        print(f"{'Adding' if yes else 'Would add'} {desk.plural(len(pick), 'allow rule')} to {len(got['allow'])}:")
        for x in pick:
            print(f"  {x}")
        asks = asks_with(pick, forms, got["ask"])
        if asks:
            print(f"And with {'it' if len(pick) == 1 else 'them'}, {desk.plural(len(asks), 'ask rule')}, so that one told to write still asks first:")
            for x in asks:
                print(f"  {x}")
        if not yes:
            print("Nothing was changed. Add --yes to do it; each lets a command that only reads run without asking.")
            return 0
        kit_undo.none("the copy of settings.json it keeps is the way back")
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        copy = kp.KIT / ".install" / "backups" / f"{stamp}-before-reading" / "settings.json"
        try:
            new = add(f, kp.KIT / ".install" / "manifest.json", pick, copy, asks)
        except (OSError, ValueError, KeyError) as e:
            raise desk.Fail(str(e))
        print(f"Added {len(new)}. The file as it was: {copy}" if new else "They were all there already; nothing was changed.")
        return 0
    kit_shown.show("permissions-reading", rows, kp.KIT)
    if as_json:
        print(json.dumps({"forms": r["forms"], "covered": r["covered"], "ask": [{"n": i, "rule": x} for i, x in enumerate(rows, 1)],
                          "yours": [{"rule": a, "caught_by": b} for a, b in r["yours"]], "declined": r["declined"], "unreadable": [n for n, _w in bad]}, indent=1))
        return 0
    del record
    if not r["forms"]:
        print("Kit's registry names no reading forms on this computer.")
        return 0
    print(f"{desk.plural(r['forms'], 'form')} of Kit's commands only read. Your allow list covers {r['covered']}; {len(rows)} would ask first in a session.")
    last, most = None, 10 ** 6 if every else 60
    for i, x in enumerate(rows[:most], 1):
        name = x[len("Bash("):-1].split()[0]
        if name != last:
            print(f"\n{name}")
            last = name
        print(f"  {i}. {x}")
    if len(rows) > most:
        print(f"\n  and {len(rows) - most} more (--all)")
    if r["yours"]:
        print(f"\nLeft alone, since a rule of your own asks or denies ({len(r['yours'])}):")
        for a, b in r["yours"][:most if every else 8]:
            print(f"  {a}  (caught by {b})")
        if len(r["yours"]) > 8 and not every:
            print(f"  and {len(r['yours']) - 8} more (--all)")
    if r["declined"]:
        print(f"\nNot offered again: {desk.plural(len(r['declined']), 'rule')} you took out with kit-permissions prune.")
    for name, why in bad:
        print(f"\n.install/reads.d/{name} couldn't be used ({why}).")
    if rows:
        print("\nNothing was changed. `kit-permissions reading --add 1,2 --yes` adds some, `--add-all --yes` all of them; a copy of settings.json is kept first.")
    return 0
