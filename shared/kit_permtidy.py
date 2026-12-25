"""kit_permtidy: your allow list read over, for `kit-permissions tidy` (1.9.5). It only suggests: nothing here can change a rule.

  report(rules, ask, known, servers)   {"same", "gone", "widen", "after"}:
      same    rules that change nothing if they're taken out: another rule already lets through every call they do. Claude Code reads
              `X:*` as `X *`, and `X *` as X alone too, so one of the three is enough
      gone    rules for a command of Kit's that isn't on this computer any more
      widen   many rules one could stand for, each with what that one would let through that asks today. A choice, never a tidy-up
      after   how many rules would be left when `same` and `gone` are out

An allow rule is matched as Claude Code's own documentation says; a rule with a * inside it is only ever compared with its own
twin. Your ask and deny rules win over every allow rule, whatever this says. Standard library only.
"""
import re

import kit_permissions as kp

BASH = re.compile(r"(?s)Bash\((.*)\)")


def shape(rule):
    """(the command's words, True when anything may follow), or None for a rule this can't compare."""
    m = BASH.fullmatch(rule)
    if not m:
        return None
    s = m.group(1)
    open_end = s.endswith(":*") or s.endswith(" *")
    s = s[:-2] if open_end else s
    return None if "*" in s or not s.strip() else (s.strip(), open_end)


def stands_for(a, b):
    """True when rule A lets through every call B does (A and B different)."""
    x, y = shape(a), shape(b)
    if x and y:
        return x[0] == y[0] and (x[1] or not y[1]) or x[1] and y[0].startswith(x[0] + " ")
    if a.startswith("mcp__") and b.startswith("mcp__"):
        server = re.fullmatch(r"(mcp__.+?)(?:__\*)?", a).group(1)
        return a.count("__") == 1 and b.startswith(server + "__") or a.endswith("__*") and (b == server or b.startswith(server + "__"))
    return False


def same(rules):
    """[(rule, the one that stands for it)]. Of two that say the same, the one written `X *` stays, or the first."""
    out, seen = [], {}
    keep = []
    for r in rules:                                        # the very same line twice, and X:* beside X *
        s = shape(r)
        key = s if s else r
        if key in seen:
            a = seen[key]
            if r != a and r.endswith(" *)") and a.endswith(":*)"):
                keep[keep.index(a)] = r
                seen[key], a, r = r, r, a
            out.append((r, a))
        else:
            seen[key] = r
            keep.append(r)
    kept = []
    for r in keep:
        by = next((a for a in keep if a != r and stands_for(a, r)), None)
        if by:
            out.append((r, by))
        else:
            kept.append(r)
    top = {r: by for r, by in out}

    def last(r):
        while r in top and top[r] != r:
            r = top[r]
        return r
    return [(r, last(by)) for r, by in out], kept


def gone(rules, known):
    """The rules for a kit- command that's neither Kit's nor yours any more."""
    out = []
    for r in rules:
        m = re.match(r"Bash\((kit-[a-z0-9-]+|todo)\b", r)
        if m and known and m.group(1) not in known:
            out.append((r, m.group(1)))
    return out


def widen(rules, ask, least=5):
    """[{"one", "for": [rules], "asks": [ask rules that would still ask], "risk"}]: the most rules first."""
    by, out = {}, []
    for r in rules:
        s = shape(r)
        if s:
            by.setdefault(("Bash", s[0].split()[0]), []).append(r)
        elif re.fullmatch(r"mcp__.+?__.+", r) and not r.endswith("__*"):
            by.setdefault(("mcp", re.match(r"mcp__(.+?)__", r).group(1)), []).append(r)
    asks = [(a, shape(a)) for a in ask]
    for (kind, name), rs in by.items():
        if len(rs) < least:
            continue
        if kind == "mcp":
            out.append({"one": f"mcp__{name}__*", "for": rs, "asks": [a for a in ask if a.startswith(f"mcp__{name}__")],
                        "risk": "every other tool of that connector, and any it adds later, writing ones too"})
        else:
            still = [a for a, s in asks if s and s[0].split()[0] == name]
            out.append({"one": f"Bash({name} *)", "for": rs, "asks": still,
                        "risk": "every other way to call it, unless an ask rule names it"})
    return sorted(out, key=lambda x: (-len(x["for"]), x["one"]))


def report(rules, ask=(), known=()):
    rules = [r for r in rules if isinstance(r, str)]
    away = gone(rules, set(known))
    left = [r for r in rules if r not in {x for x, _n in away}]
    twins, kept = same(left)
    return {"rules": len(rules), "same": twins, "gone": away, "widen": widen(kept, list(ask)), "after": len(kept)}


def cmd(argv):
    """kit-permissions tidy [--all] [--json]"""
    import json
    import os
    import pathlib

    import kit_commands
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    every, as_json = desk.flag(argv, "--all"), desk.flag(argv, "--json")
    desk.done(argv, "kit-permissions tidy [--all] [--json]")
    home = pathlib.Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(pathlib.Path.home()))
    f = home / ".claude" / "settings.json"
    try:
        p = json.loads(f.read_text(encoding="utf-8-sig")).get("permissions") or {}
        allow, ask = p.get("allow") or [], p.get("ask") or []
    except (OSError, ValueError, AttributeError) as e:
        raise desk.Fail(f"{f} can't be read ({type(e).__name__})")
    here = pathlib.Path(__file__).resolve().parent
    known = {c["name"] for c in kit_commands.commands(kit_commands.load()) if c.get("name")} | {"todo"}
    for d in (here / "bin", kp.KIT / ".install" / "bin", kp.KIT / ".install" / "shared" / "bin"):
        known |= {x.name for x in d.iterdir() if x.is_file()} if d.is_dir() else set()
    r = report(allow, ask, known)
    if as_json:
        print(json.dumps(r, indent=1))
        return 0
    print(f"{r['rules']} allow rules. {r['after']} would let through exactly what they do now.")
    most = 10 ** 6 if every else 12
    if r["same"]:
        print(f"\nAlready covered by another rule ({len(r['same'])}); nothing would change without them:")
        for x, by in r["same"][:most]:
            print(f"  {x}  ({'twice' if x == by else 'covered by ' + by})")
        if len(r["same"]) > most:
            print(f"  and {len(r['same']) - most} more (--all)")
    if r["gone"]:
        print(f"\nFor a command that isn't here any more ({len(r['gone'])}):")
        for x, _n in r["gone"][:most]:
            print(f"  {x}")
        if len(r["gone"]) > most:
            print(f"  and {len(r['gone']) - most} more (--all)")
    if r["widen"]:
        print("\nMany that one could stand for. Each is a choice, since the one lets through more than they do:")
        for x in r["widen"][:most]:
            print(f"  {x['one']} for {len(x['for'])} rules: it would also let through {x['risk']}" + (f" ({len(x['asks'])} still would ask)" if x["asks"] else ""))
        if len(r["widen"]) > most:
            print(f"  and {len(r['widen']) - most} more (--all)")
    print("\nNothing was changed, and this command can't change anything. `kit-permissions prune` shows what hasn't been used.")
    return 0
