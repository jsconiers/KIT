#!/usr/bin/env python3
"""kit_permoffer: what an update brought for your Claude Code rules, offered and never taken (1.9.10). kit-permissions offer.

An install touches nothing in your settings. So after a few releases, some of Kit's ask rules (the ones that make a command that
writes ask first) aren't on your ask list, and some forms of its commands that only read still ask first. Until now each had its own
report and nothing said what was new.

  kit-permissions offer                  what's new since you were last shown: each rule, what it changes (before and after), the
                                         command it's for and whether that form writes. Numbered.
  kit-permissions offer --add N[,N...] [--yes]     add the ones you choose to ~/.claude/settings.json, after a copy of it. Without
                                         --yes it only shows them. Never in a scheduled run.
  kit-permissions offer --no N[,N...]    not these: kept as a no, and not offered again
  kit-permissions offer --declined       the ones you said no to, to look at again; offer --again N[,N...] puts one back on offer
  kit-permissions offer --all            everything that could be added, not only what's new
  kit-permissions offer --brief          one line when something is new, and nothing when not (for after an update)
  kit-permissions offer --json

What's been shown, added and refused is kept in .install/state/permission-offers.json, so a second update offers nothing twice.
A rule of your own that asks or denies is left alone, as are the ask rules you moved to allow yourself.

  state(kit), save(kit, st)     that record
  found(kit, settings)          [{"rule", "kind": "ask" | "reading", "command", "writes", "before", "after"}]: all that could be added
  new(rows, st)                 the ones never shown, added or refused
Standard library and Kit's own parts only.
"""
import json
import os
import pathlib

import kit_commands
import kit_day
import kit_permreading
import kit_policy_drift as pd
import kit_save

USAGE = ("kit-permissions offer [--all] [--json] [--brief] | offer --add N[,N...] [--yes] | offer --no N[,N...] | offer --declined | offer --again N[,N...]")
SHOWN = "permissions-offer"


def _file(kit):
    return pathlib.Path(kit) / ".install" / "state" / "permission-offers.json"


def state(kit):
    try:
        d = json.loads(_file(kit).read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    return {k: dict(d.get(k) or {}) if isinstance(d.get(k), dict) else {} for k in ("shown", "added", "no")}


def save(kit, st):
    p = _file(kit)
    p.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(p, json.dumps(st, indent=1, sort_keys=True) + "\n", 0o600)


def found(kit, s, reg=None):
    """Everything Kit has that your settings don't: its ask rules missing from your ask list, and its reading forms that still ask."""
    reg = kit_commands.load() if reg is None else reg
    allow, ask, deny = s["allow"], s["ask"], s["deny"]
    rec = pd.installed_record(kit) or {}
    mine = set(rec.get("allow") or [])
    out = []
    for r in pd.kit_ask_rules():
        if r in ask or (r in allow and r not in mine):              # there already, or you moved it to allow yourself
            continue
        pat = pd.bash_pattern(r)
        if pat is None:
            continue
        cmd = pd.base_command(pat)
        how, by = pd.classify(cmd, list(ask), list(deny), list(allow))
        before = (f"asks already, by your rule {by}" if how == "caught" else f"runs without asking, under {', '.join(by) if isinstance(by, list) else by}" if how == "slips"
                  else "Claude Code decides each time; no rule of yours names it")
        if how == "caught":
            continue
        out.append({"rule": r, "kind": "ask", "command": cmd.split()[0], "writes": True, "before": before, "after": "always asks first"})
    forms, _bad = kit_permreading.known(kit, reg)
    try:
        declined = (json.loads((pathlib.Path(kit) / ".install" / "manifest.json").read_text(encoding="utf-8-sig")).get("settings") or {}).get("declined") or []
    except (OSError, ValueError, AttributeError):
        declined = []
    rep = kit_permreading.report(forms, allow, ask, deny, declined)
    name_of = {rule: name for name, _p, rule in forms}
    for r in rep["ask"]:
        with_it = kit_permreading.asks_with([r], forms, ask, reg)
        out.append({"rule": r, "kind": "reading", "command": name_of.get(r, ""), "writes": False, "before": "asks first, though it only reads",
                    "after": "runs without asking" + (f"; with it, {len(with_it)} ask rule{'s' if len(with_it) != 1 else ''} so the same command told to write still asks" if with_it else ""),
                    "with": with_it})
    return out


def new(rows, st):
    seen = set(st["shown"]) | set(st["added"]) | set(st["no"])
    return [r for r in rows if r["rule"] not in seen]


def _numbers(text, flag, desk):
    try:
        want = sorted({int(x) for x in str(text).split(",") if x.strip()})
    except ValueError:
        want = []
    if not want:
        raise desk.Fail(f"{flag} takes the numbers from the list: {flag} 1,4,7")
    return want


def cmd(argv):
    import datetime as dt

    import kit_desk as desk
    import kit_permissions as kp
    import kit_shown
    argv = list(argv)
    as_json, every, yes, brief, declined = (desk.flag(argv, x) for x in ("--json", "--all", "--yes", "--brief", "--declined"))
    add, no, again = desk.opt(argv, "--add"), desk.opt(argv, "--no"), desk.opt(argv, "--again")
    desk.done(argv, USAGE)
    kit = kp.KIT
    home = pathlib.Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(pathlib.Path.home()))
    f = home / ".claude" / "settings.json"
    got = pd.load_settings([pd.managed_path(), f])
    if not any(str(f) == p and how == "read" for p, how in got["files"]):
        if brief:
            return 0
        raise desk.Fail(f"{f} " + ("can't be read" if f.exists() else "isn't there") + ", so there's nothing to set Kit's rules against")
    st = state(kit)
    rows = found(kit, got)
    fresh = new(rows, st)
    today = kit_day.today().isoformat()
    if brief:
        if fresh:
            a, r = sum(x["kind"] == "ask" for x in fresh), sum(x["kind"] == "reading" for x in fresh)
            print("Since you last looked, Kit has " + " and ".join(p for p in (desk.plural(a, "ask rule") + " for commands that write" if a else "", desk.plural(r, "reading form") + " that still ask first" if r else "") if p)
                  + " your settings don't have. Nothing was added: kit-permissions offer shows each one.")
        return 0
    if declined or again:
        refused = sorted(st["no"])
        if again:
            for n in _numbers(again, "--again", desk):
                i = kit_shown.number(SHOWN + "-no", n, refused, "kit-permissions offer --declined", error=desk.Fail, kit=kit)
                st["no"].pop(refused[i], None)
                st["shown"].pop(refused[i], None)
                print(f"On offer again: {refused[i]}")
            save(kit, st)
            return 0
        kit_shown.show(SHOWN + "-no", refused, kit)
        if not refused:
            print("You've said no to none of them.")
        for i, r in enumerate(refused, 1):
            print(f"  {i}. {r}  (no, {st['no'][r]})")
        if refused:
            print("To have one offered again: kit-permissions offer --again N")
        return 0
    shown = rows if every else fresh
    names = [x["rule"] for x in shown]
    if add is not None or no is not None:
        if add is not None and no is not None:
            raise desk.Fail("--add or --no, one at a time")
        last = kit_shown.last(SHOWN, kit)
        listed = last["rows"] if last else names
        by_rule = {x["rule"]: x for x in rows}
        pick = []
        for n in _numbers(add if add is not None else no, "--add" if add is not None else "--no", desk):
            if not 1 <= n <= len(listed):
                raise desk.Fail(f"there's no number {n} in the list you were shown: kit-permissions offer")
            if listed[n - 1] not in by_rule:
                raise desk.Fail(f"number {n} ({listed[n - 1]}) isn't on offer any more: kit-permissions offer shows the list as it is now")
            pick.append(by_rule[listed[n - 1]])
        if no is not None:
            for x in pick:
                st["no"][x["rule"]] = today
                print(f"Not this one: {x['rule']}")
            save(kit, st)
            print("Kept as a no. kit-permissions offer --declined shows them again.")
            return 0
        if os.environ.get("KIT_SCHEDULED") or ".kit." in os.environ.get("XPC_SERVICE_NAME", ""):
            raise desk.Fail("a scheduled run doesn't change your settings: ask in a session")
        allow = [x["rule"] for x in pick if x["kind"] == "reading"]
        asks = [x["rule"] for x in pick if x["kind"] == "ask"]
        asks += [a for x in pick for a in x.get("with", []) if a not in asks]
        print(f"{'Adding' if yes else 'Would add'}:")
        for x in pick:
            print(f"  {x['rule']}\n      to your {'ask' if x['kind'] == 'ask' else 'allow'} list. Before: {x['before']}. After: {x['after']}.")
        if not yes:
            print("Nothing was changed. Add --yes to do it.")
            return 0
        import kit_undo
        kit_undo.none("the copy of settings.json it keeps is the way back")
        copy = kit / ".install" / "backups" / f"{dt.datetime.now():%Y%m%d-%H%M%S}-before-offer" / "settings.json"
        n = 2
        while copy.parent.exists():
            copy = copy.parent.with_name(f"{copy.parent.name.split('-before-offer')[0]}-before-offer-{n}") / "settings.json"
            n += 1
        try:
            done = kit_permreading.add(f, kit / ".install" / "manifest.json", allow, copy, asks)
        except (OSError, ValueError, KeyError) as e:
            raise desk.Fail(str(e))
        for x in pick:
            if x["rule"] in done:
                st["added"][x["rule"]] = today
        save(kit, st)
        print(f"Added {len(done)}. The file as it was: {copy}" if done else "They were all there already; nothing was changed.")
        return 0
    kit_shown.show(SHOWN, names, kit)
    for x in shown:                                           # shown now, so not new the next time
        st["shown"].setdefault(x["rule"], today)
    save(kit, st)
    if as_json:
        print(json.dumps({"new": len(fresh), "could_add": len(rows), "said_no": len(st["no"]), "offer": [dict(x, n=i) for i, x in enumerate(shown, 1)]}, indent=1))
        return 0
    if not shown:
        print("Nothing new for your settings since you last looked." + (f" {desk.plural(len(rows), 'rule')} could still be added (--all)" if rows else "")
              + (f"; you said no to {len(st['no'])} (--declined)." if st["no"] else "." if rows else ""))
        return 0
    print(f"{desk.plural(len(shown), 'rule')} Kit has that your settings don't" + ("" if every else ", new since you last looked") + ". Nothing is added until you say which.")
    for kind, head in (("ask", "For commands that write: an ask rule makes Claude Code ask first, every time"), ("reading", "For commands that only read: an allow rule lets them run without asking")):
        part = [(i, x) for i, x in enumerate(shown, 1) if x["kind"] == kind]
        if part:
            print(f"\n{head} ({len(part)})")
        for i, x in part:
            print(f"  {i}. {x['rule']}\n       {x['command']}, {'writes' if x['writes'] else 'only reads'}. Before: {x['before']}. After: {x['after']}.")
    print("\nkit-permissions offer --add N,N --yes adds the ones you choose (a copy of settings.json is kept first); --no N,N keeps a no; --declined shows those again.")
    return 0
