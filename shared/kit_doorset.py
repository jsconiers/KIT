"""kit_doorset: the settings of a Claude Code session behind the read-only door (1.9.12), for kit-permissions door.

  settings(kit)   (the settings, notes): what such a session may read, and everything it may not do
  cmd(argv)       kit-permissions door [--out FILE] [--json]

The door itself is kit_door, which the save helpers load; this loads them, so it's apart. Standard library only; Python 3.8 and later.
"""
TOOLS = ["Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Skill"]
AROUND = ["Bash(KIT_READ_ONLY*)", "Bash(*KIT_READ_ONLY=*)", "Bash(env *)", "Bash(export *)", "Bash(unset *)"]    # ways to take the switch away


def settings(kit, reg=None):
    """(the settings, notes): Claude Code's settings for a session behind the door. Allowed: reading files, and the forms of Kit's commands
    that run without asking in any session. Denied: changing a file, the closed folders and credential stores, and every allow rule of
    yours that isn't about reading or one of Kit's own commands, since your own rules are read as well."""
    import pathlib

    import kit_commands
    import kit_permissions as kp
    import kit_permreading
    reg = kit_commands.load() if reg is None else reg
    forms, notes = kit_permreading.known(kit, reg)
    k = kp.rule_path(kit)
    every = kit_commands.commands(reg)
    reads = {rule for _c, _p, rule in forms} | {kit_commands.rule(e["name"], p) for e in every for p in kit_commands.session(e).get("allow") or [] if isinstance(p, str)}
    reads = sorted(reads)                                 # what an install lets run without asking too: the switch holds those that save something
    allow = [f"Read({k}/**)", "Glob", "Grep"] + reads
    deny = TOOLS + AROUND + [f"Read({k}/{d}/**)" for d in kp.chat_closed(kit)] + list(kp.CHAT_SECRETS)
    names = set()                                         # the commands the switch holds: Kit's own on Python (a shell script or an app isn't one)
    for d in (pathlib.Path(__file__).resolve().parent / "bin", pathlib.Path(kit) / ".install" / "bin"):
        names |= {p.name for p in (d.iterdir() if d.is_dir() else ()) if p.is_file() and b"python" in p.read_bytes()[:60].split(b"\n")[0]}
    yours = kp.inherited(kit)
    notes += [f"{label} can't be read, so its allow rules aren't denied here" for label, _p, state in yours["files"] if state != "read"]
    for rule, _src in yours["allow"]:
        tool, spec = kp.split_rule(rule)
        if tool in ("Read", "Glob", "Grep") or tool == "Bash" and kp.chat_command_word(spec or "") in names or any(kp.covers(d, rule) for d in TOOLS):
            continue
        if any(kp.overlaps(a, rule) for a in allow):
            notes.append(f"your allow rule {rule} covers some reading too, so it stays: Kit's own switch is what holds there")
        else:
            deny.append(rule)
    return {"env": {"KIT_READ_ONLY": "1"}, "permissions": {"defaultMode": "dontAsk", "allow": allow, "deny": deny}}, notes


USAGE = "kit-permissions door [--out FILE] [--json]"


def cmd(argv):
    """kit-permissions door [--out FILE] [--json]"""
    import json
    import pathlib

    import kit_desk
    import kit_permissions as kp
    import kit_save
    argv = list(argv)
    out, as_json = kit_desk.opt(argv, "--out"), kit_desk.flag(argv, "--json")
    kit_desk.done(argv, USAGE)
    try:
        got, notes = settings(kp.KIT)
    except kp.HoldsUnreadable as e:
        raise kit_desk.Fail(f"the door can't be built while the list of held tools can't be read: {e}")
    p = got["permissions"]
    if out:
        at = pathlib.Path(out).expanduser().resolve()
        if ".claude" in at.parts or at.suffix != ".json":
            raise kit_desk.Fail("name a .json file of its own, outside .claude: this never goes in Claude Code's own settings")
        if at.exists():
            try:
                ours = json.loads(at.read_text(encoding="utf-8")).get("env") == got["env"]
            except (OSError, ValueError, AttributeError):
                ours = False
            if not ours:
                raise kit_desk.Fail(f"{out} is there already and isn't a door Kit wrote, so it was left alone")
        kit_save.as_json(at, got)
    if as_json:
        print(json.dumps(got, indent=1))
        return 0
    print("The read-only door: a session, or an agent in it, that can look at anything in Kit it may usually read, and change nothing.")
    print(f"  Allowed without asking: reading files in Kit's folder, and {len(p['allow']) - 3} forms of Kit's commands.")
    print(f"  Closed: changing any file, {len(kp.chat_closed(kp.KIT))} folders (care notes, money, and the rest), credentials, and whatever isn't on the list.")
    print("  Held in Kit's own code by KIT_READ_ONLY=1: every command refuses to save, delete, send, or start another program.")
    print("  Not stopped: a program that isn't Kit's and that a rule of yours lets run, and a connector, unless you leave them out as below.")
    for n in notes:
        print(f"  Note: {n}.")
    print()
    if out:
        print(f"It's in {out}. Start a session with it:\n  claude --settings {json.dumps(str(at))} --strict-mcp-config")
    else:
        print("Write it to a file of its own, then start a session with it:\n  kit-permissions door --out ~/kit-door.json\n  claude --settings ~/kit-door.json --strict-mcp-config")
    print("For one command, no file is needed: KIT_READ_ONLY=1 kit-dates\nYour own Claude Code settings aren't touched.")
    return 0
