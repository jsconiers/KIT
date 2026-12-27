"""kit_permevidence: your allow list, beside what each command was seen to do (1.9.9), for `kit-permissions evidence`.

An allow rule lets a command run without Claude Code asking first. What the rule is trusting was, until now, the command's own
description. The table of what each command changes (shared/data/leaves.json, and your own desks' in .install/leaves.d) is made from
a full run of the tests with every one of Kit's programs listened to, and it keeps what each did by the words it was started with.
This sets each rule beside that:

  only read          the tests ran it that way, and it changed nothing but Kit's own logs and caches
  wrote its records  it changed files in Kit's folder or the library
  wrote elsewhere    it changed a file in your home folder, outside Kit's
  wrote where pointed   it wrote only where its own words pointed it: a file you name, a folder you give it
  can send           it started a program that can send something or reach another computer (osascript, curl, gh ...)
  not seen           the tests never ran it that way, so there's nothing to go by

  rules_of(allow, names)        [(rule, command, words)] for the Bash rules that are for one of Kit's commands
  seen(entry, words)            (kind, how many runs, the programs it started)
  could_be_one(rows)            [(rule, the rule of yours that already covers it)]
  no_such_form(rows, table, forms)   the rules for a way of asking that no command has now, by the registry and by the tests
  report(allow, table, registry)

It reads your settings and changes nothing: your allow list changes only on your yes, with `kit-permissions prune` and
`kit-permissions reading`. Standard library only.
"""
import json
import os
import pathlib
import re

import kit_leftbehind
import kit_policy_drift as pd

USAGE = "kit-permissions evidence [--json] [--all]"
SENDS = {"osascript": "AppleScript, which can drive Mail and Messages", "curl": "a request to another computer", "gh": "GitHub", "ssh": "another computer", "scp": "another computer",
         "rsync": "another computer", "sendmail": "mail", "mail": "mail", "deliver.py": "Kit's own delivery of a brief", "wget": "a request to another computer"}
ORDER = ("can send", "wrote elsewhere", "wrote its records", "wrote where pointed", "only read", "not seen")


def rules_of(allow, names):
    """[(rule, command, words)]: WORDS are what follows the command in the rule, up to the first wildcard."""
    out = []
    for rule in allow:
        pat = pd.bash_pattern(rule) if isinstance(rule, str) else None
        if not pat:
            continue
        parts = pat.replace(":*", " *").split()
        cmd = os.path.basename(parts[0].strip("*")) if parts else ""
        if cmd not in names:
            continue
        words = []
        for w in parts[1:]:
            if "*" in w or not re.fullmatch(r"[a-z][a-z0-9-]*", w):
                break
            words.append(w)
        out.append((rule, cmd, " ".join(words)))
    return out


def seen(entry, words):
    got = kit_leftbehind.did(entry or {}, words)
    senders = [p for p in got["ran"] if p in SENDS]
    kind = "not seen" if not got["runs"] else "can send" if senders else "wrote elsewhere" if got["outside"] else "wrote its records" if got["wrote"] \
        else "wrote where pointed" if got["named"] else "only read"
    return kind, got["runs"], got["ran"]


def could_be_one(rows):
    """A rule of yours that another of your rules for the same command already covers: the two could be one."""
    out = []
    for rule, cmd, words in rows:
        sample = cmd + (" " + words if words else "") + " kitprobe-arg"
        for other, ocmd, _w in rows:
            if other != rule and ocmd == cmd and pd.matches(pd.bash_pattern(other), sample) and not pd.matches(pd.bash_pattern(rule), cmd + " kitprobe-other kitprobe-arg"):
                out.append((rule, other))
                break
    return out


def forms_of(registry):
    """{command: the first words of every way of asking it that the registry lists}"""
    out = {}
    for e in registry:
        if not e.get("name"):
            continue
        s = e.get("session") or {}
        words = set()
        for key in ("allow", "ask", "reads"):
            for p in s.get(key) or []:
                if isinstance(p, str):
                    words.add(" ".join(w for w in p.replace("*", " ").split() if re.fullmatch(r"[a-z][a-z0-9-]*", w)))
        c = e.get("changes")
        words |= set(c) if isinstance(c, dict) else set()
        out[e["name"]] = words
    return out


def no_such_form(rows, table, forms):
    """The rules whose words no command answers to now: the registry lists no such way of asking, and the tests never ran one."""
    out = []
    for rule, cmd, words in rows:
        if not words:
            continue
        listed = any(f == words or f.startswith(words + " ") or words.startswith(f + " ") for f in forms.get(cmd, ()) if f)
        ran = kit_leftbehind.did(table.get(cmd) or {}, words)["runs"]
        if not listed and not ran and table.get(cmd, {}).get("runs"):
            out.append(rule)
    return out


def report(allow, table, registry):
    names = set(table) | {e["name"] for e in registry if e.get("name")}
    rows = rules_of(allow, names)
    out = {"rules": len([r for r in allow if isinstance(r, str)]), "kits": len(rows), "by": {k: [] for k in ORDER}}
    for rule, cmd, words in rows:
        kind, runs, ran = seen(table.get(cmd), words)
        out["by"][kind].append({"rule": rule, "command": cmd, "words": words, "runs": runs, "started": ran})
    out["could_be_one"] = [{"rule": a, "covered_by": b} for a, b in could_be_one(rows)]
    out["no_such_form"] = no_such_form(rows, table, forms_of(registry))
    return out


def cmd(argv):
    """kit-permissions evidence [--json] [--all]"""
    import kit_desk as desk
    import kit_permissions as kp
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, every = desk.flag(argv, "--json"), desk.flag(argv, "--all")
    desk.done(argv, USAGE)
    home = pathlib.Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(pathlib.Path.home()))
    f = home / ".claude" / "settings.json"
    got = pd.load_settings([pd.managed_path(), f])
    if not any(str(f) == p and state == "read" for p, state in got["files"]):
        raise desk.Fail(f"{f} " + ("can't be read" if f.exists() else "isn't there") + ", so there's no allow list to set beside the table")
    table = kit_leftbehind.load(kp.KIT)
    if not table:
        raise desk.Fail("the table of what each command was seen to do isn't here (shared/data/leaves.json)")
    r = report(got["allow"], table, kit_leftbehind.registry())
    if as_json:
        print(json.dumps(r, indent=1))
        return 0
    by = r["by"]
    print(f"{r['kits']} of your {r['rules']} allow rules are for Kit's own commands. Beside what the tests saw each do when it was run that way:")
    said = {"can send": "started a program that can send something or reach another computer", "wrote elsewhere": "changed a file in your home folder, outside Kit's",
            "wrote its records": "changed files in Kit's folder or the library", "wrote where pointed": "wrote only where their own words pointed them (a file you name)",
            "only read": "changed nothing but Kit's own logs and caches",
            "not seen": "were never run that way by the tests, so there's nothing to go by"}
    for kind in ORDER:
        rows = by[kind]
        if not rows:
            continue
        print(f"\n{kind.capitalize()} ({len(rows)}): {said[kind]}.")
        show = rows if every or kind in ("can send", "wrote elsewhere") else rows[:8]
        for x in show:
            extra = ", ".join(p for p in x["started"] if p in SENDS) if kind == "can send" else ""
            print(f"  {x['rule']}" + (f": {desk.plural(x['runs'], 'run')}" if x["runs"] else "") + (f", started {extra}" if extra else ""))
        if len(show) < len(rows):
            print(f"  ... and {len(rows) - len(show)} more (--all)")
    if r["could_be_one"]:
        print(f"\n{desk.plural(len(r['could_be_one']), 'rule')} another rule of yours already covers, so the two could be one:")
        for x in r["could_be_one"] if every else r["could_be_one"][:8]:
            print(f"  {x['rule']}  is inside  {x['covered_by']}")
        if not every and len(r["could_be_one"]) > 8:
            print(f"  ... and {len(r['could_be_one']) - 8} more (--all)")
    if r["no_such_form"]:
        print(f"\n{desk.plural(len(r['no_such_form']), 'rule')} for a way of asking that no command has now (the registry lists none, and the tests never ran one): from before the forms were listed, in 1.9.7.")
        for x in r["no_such_form"] if every else r["no_such_form"][:8]:
            print(f"  {x}")
        if not every and len(r["no_such_form"]) > 8:
            print(f"  ... and {len(r['no_such_form']) - 8} more (--all)")
    print("\nNothing was changed: your allow list changes only on your yes (kit-permissions prune takes rules out, kit-permissions reading adds the ones that only read).")
    return 0
