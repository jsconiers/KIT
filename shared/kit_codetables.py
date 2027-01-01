"""kit_codetables: three tables of what Kit's commands do outside themselves, made from the code each time (1.10.1), for `kit-commands sweep`.

  calls      each call to an outside system: how long it may wait, whether it tries again, what asking twice would repeat, and the words
             for a failure. Python only: a shell script's own calls (kit-text, the runners) aren't in it
  guards     each command that can send, delete, or touch money, and what stops it now: the questions Claude Code asks, what unattended
             runs are denied, the yes its own options want, and the read-only door
  before     each command that removes, replaces, or sends, and what it writes down before it starts

They come from the code, the registry (shared/commands.json) and what the tests saw each command change (shared/data/leaves.json, and your
own desks' in .install/leaves.d), so there's no list to keep and nothing to go stale. A command of your own is in them only on a Kit that
has it. A trading tool (never_try in .install/guards.d) is read as text and never run.

What they can't say: whether a question is asked in a session whose own rules allow the command, what a program of its own that a command
starts goes on to do, and a way of sending this doesn't know the words of (POWERS). A part that several commands load isn't held against
each of them: only its own file, and the parts few others load. Read only. Standard library only.
"""
import ast
import json
import pathlib
import re

import kit_commands as kc
import kit_sweeps as ks

FEW = 3                                                   # a part this many commands load is theirs; more, and it's everybody's
YES = re.compile(r"--(?:yes|write|apply|confirm|really)\b")
SCRATCH = re.compile(r"^\.install/|\.prev$|\.gitignore$|\.lock$|\.tmp$")


def _words(call):
    return [x.value for x in ast.walk(call) if isinstance(x, ast.Constant) and isinstance(x.value, str)]


def _power(c):
    """What one file can do beyond Kit's folder, by what it calls and the words it calls it with."""
    out = set()
    for n in ast.walk(c.tree):
        if isinstance(n, (ast.List, ast.Tuple, ast.Call)):
            w = [x.value for x in getattr(n, "elts", getattr(n, "args", [])) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
            if "kit-text" in w:
                out.add("sends you a text")
            if "push" in w and ("git" in w or "-q" in w):
                out.add("pushes to a git remote")
            if "gh" in w and {"create", "edit", "delete", "PATCH"} & set(w) or "release" in w and "create" in w:
                out.add("publishes on GitHub")
            if "kitmail" in w and "draft" in w:
                out.add("opens a mail draft")
        if isinstance(n, ast.Call):
            name = ks.dotted(n.func)
            if name.rsplit(".", 1)[-1] in ("ask_claude", "run_model") or name in ("kit_providers.ask", "kit_providers.chat"):
                out.add("asks a model, which costs money")
            if name.rsplit(".", 1)[-1] in ("send", "send_file") and name.split(".")[0] in ("textout", "kit_textout"):
                out.add("sends you a text")
            if name.rsplit(".", 1)[-1] in ("send_message", "for_publishing"):
                out.add("shares with your team's Kits")
            if any(k.arg == "method" and isinstance(k.value, ast.Constant) and k.value.value in ("POST", "PUT", "PATCH", "DELETE") for k in n.keywords):
                out.add("posts to an outside system (a model, or a connector's server)")

        if isinstance(n, ast.ImportFrom) and n.module == "ppmx.client":
            out.add("changes a record in an outside system")
    return out


SHELL = (("sends you a text", r'application "Messages"|\bkit-text +["$]'), ("pushes to a git remote", r"\bpush\("), ("copies to a folder that syncs", r"com~apple~CloudDocs|Mobile Documents"),
         ("asks a model, which costs money", r"(?m)^\s*(?:[^#\n]*\bclaude +-p\b)"), ("deletes files", r"(?m)^[^#\n]*\brm +-"))


def _shell(install, have):
    """The commands that aren't Python, by the words of their text: {name: [powers]}."""
    out = {}
    for top in ("shared/bin", "bin"):
        for p in sorted((install / top).glob("[a-z]*")) if (install / top).is_dir() else []:
            if p.is_file() and not p.suffix and p.name not in have:
                text = p.read_text(encoding="utf-8", errors="replace")
                if "sh" in text.split("\n", 1)[0]:
                    out[p.name] = (top != "shared/bin", sorted(what for what, rx in SHELL if re.search(rx, text)), "KIT_READ_ONLY" in text)
    return out


def _before(c):
    """What one file writes down before it starts."""
    out = set()
    if re.search(r"(?m)^(?!\s*#).*\bkit_halfway\.(?:begin|held)\(", c.text):
        out.add("its steps, and how far it got (kit_halfway)")
    if re.search(r"(?m)^(?!\s*#).*\bkit_job\.\w+\(", c.text):
        out.add("the job itself, frozen, with each part marked as it goes (kit_job)")
    for n in ast.walk(c.tree):
        if isinstance(n, ast.Constant) and n.value in ("sending", "going_back"):
            out.add(f"a mark that it's \"{n.value}\", saved first")
    return out


def _leaves(install):
    out = {}
    extra = install / "leaves.d"
    for f in [install / "shared/data/leaves.json"] + (sorted(extra.glob("*.json")) if extra.is_dir() else []):
        if f.is_file():
            out.update(json.loads(f.read_text(encoding="utf-8")).get("commands") or {})
    return out


def _trading(install):
    """The commands your own list says are trading tools: read as text only."""
    out, extra = {}, install / "guards.d"
    for f in sorted(extra.glob("*.json")) if extra.is_dir() else []:
        out.update({k: v for k, v in (json.loads(f.read_text(encoding="utf-8")).get("never_try") or {}).items() if "trading" in str(v)})
    return out


def gather(install):
    """{command: {"powers", "before", "removes", "changes", "asks", "denied", "yes", "door", "undo", "private"}}."""
    install = pathlib.Path(install)
    code = {n: ks.Code(n, x, t) for n, x, t in ks.files(install)}
    stem = {pathlib.PurePosixPath(n).stem: n for n in code if n.endswith(".py")}
    loads = {}
    for n, c in code.items():
        names = {a.name.split(".")[0] for x in ast.walk(c.tree) if isinstance(x, ast.Import) for a in x.names} | \
                {(x.module or "").split(".")[0] for x in ast.walk(c.tree) if isinstance(x, ast.ImportFrom)}
        loads[n] = {stem[m] for m in names if m in stem} - {n}
    top = [n for n in code if re.fullmatch(r"(?:shared/bin|bin)/[a-z][\w-]*", n)]
    users = {}
    for n in top:
        for m in loads[n]:
            users[m] = users.get(m, 0) + 1
    leaves, reg, trading, out = _leaves(install), kc.load(install), _trading(install), {}
    for n in top:
        name, mine = n.rsplit("/", 1)[-1], [code[n]] + [code[m] for m in sorted(loads[n]) if users[m] <= FEW and not m.endswith("/kit_codetables.py")]      # this file holds the words it looks for
        e = kc.find(reg, name) or {}
        seen = leaves.get(name) or {}
        how = {f[0]: set(f[1]) for f in seen.get("files") or [] if not SCRATCH.search(f[0])}
        doc = ast.get_docstring(code[n].tree) or ""
        out[name] = {"private": not n.startswith("shared/"), "powers": sorted(set().union(*map(_power, mine))), "before": sorted(set().union(*map(_before, mine))),
                     "removes": sorted(f for f, h in how.items() if "removed" in h), "changes": sorted(f for f, h in how.items() if h & {"replaced", "in place", "removed"}),
                     "asks": [p or "(alone)" for p in kc.session(e).get("ask") or []], "denied": [d for d, _w in kc.changes(e)],
                     "yes": sorted(set(YES.findall(doc))), "door": "kit_opts.ready(" in code[n].text, "undo": "kit_undo.watch(" in code[n].text}
    for name, (private, powers, door) in _shell(install, out).items():
        e = kc.find(reg, name) or {}
        out[name] = {"private": private, "powers": powers, "before": [], "removes": [], "changes": [], "asks": [p or "(alone)" for p in kc.session(e).get("ask") or []],
                     "denied": [d for d, _w in kc.changes(e)], "yes": [], "door": door, "undo": False}
    for name in trading:                                  # as text: these may not be Python, and are never loaded
        f = next((p for p in (install / "bin" / name, install / "shared/bin" / name) if p.is_file()), None)
        text = f.read_text(encoding="utf-8", errors="replace") if f else ""
        row = out.setdefault(name, {"private": True, "before": [], "removes": [], "changes": [], "asks": [], "denied": [], "yes": [], "undo": False})
        row.update(powers=["is a trading tool: it can act on real money"], door="KIT_READ_ONLY" in text or "kit_opts.ready(" in text, trading=True, here=bool(f),
                   live=sorted(set(re.findall(r"\b[A-Z_]+_ALLOW_LIVE\b", text))))
    return out


def guards(install):
    """[{"command", "can", "stops"}] for each command that can send, delete, or touch money."""
    out = []
    for name, r in sorted(gather(install).items()):
        can = list(r["powers"]) + ([f"deletes {len(r['removes'])} kind{'s' if len(r['removes']) != 1 else ''} of record ({', '.join(r['removes'][:3])}{', ...' if len(r['removes']) > 3 else ''})"] if r["removes"] else [])
        if not can:
            continue
        stops = (["Claude Code asks every time: " + ", ".join(r["asks"])] if r["asks"] else []) + (["unattended runs are denied " + ", ".join(r["denied"])] if r["denied"] else []) \
            + (["it wants " + " or ".join("--" + y for y in _bare(r["yes"]))] if r["yes"] else []) + (["shut by the read-only door"] if r["door"] else []) \
            + (["what it removes can be put back (kit-undo)"] if r["removes"] and r["undo"] else [])
        if r.get("trading"):
            stops += [f"{x} has to be set" for x in r["live"]]
            stops.append("its own program's stops are outside Kit's folder, and weren't read" if r["here"] else "its file isn't in this copy of Kit, so nothing of it was read")
        out.append({"command": name, "can": can, "stops": stops, "only_the_door": not (r["asks"] or r["denied"] or r["yes"] or r.get("trading"))})
    return out


def _bare(options):
    return [o[2:] for o in options]


def before(install):
    """[{"command", "does", "first"}] for each command that removes, replaces or sends."""
    out = []
    for name, r in sorted(gather(install).items()):
        sends = [p for p in r["powers"] if not p.startswith("asks a model")]
        if r.get("trading") or not (r["changes"] or sends):
            continue
        out.append({"command": name, "does": sends + ([f"changes {len(r['changes'])} kind{'s' if len(r['changes']) != 1 else ''} of record"] if r["changes"] else []),
                    "first": r["before"] + (["a copy of each file as it was (kit-undo)"] if r["undo"] and r["changes"] else []), "intent": bool(r["before"])})
    return out


TABLES = {"calls": "each call to an outside system", "guards": "each command that can send, delete, or touch money", "before": "what each command notes before it changes something"}


def cmd(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    kind = argv.pop(0)
    root = pathlib.Path(desk.opt(argv, "--root") or ks.HERE.parent).resolve()
    every, as_json = desk.flag(argv, "--all"), desk.flag(argv, "--json")
    desk.done(argv, ks.USAGE)
    try:
        rows = ks.calls(root) if kind == "calls" else guards(root) if kind == "guards" else before(root)
    except (OSError, ValueError, kc.RegistryError) as e:
        raise desk.Fail(f"the table can't be made: {e}") from None
    if as_json:
        print(json.dumps(rows, indent=1))
        return 0
    if kind == "calls":
        print(f"{len(rows)} calls to an outside system. {sum(not r['limit'] for r in rows)} with no limit of their own, {sum(r['again'] == 'yes' for r in rows)} that try again, "
              f"{sum(r['says'] == 'no' for r in rows)} that don't say when they were too slow, {sum(not r['twice'].startswith('nothing') for r in rows)} where asking twice could repeat something.")
        for r in rows if every else [r for r in rows if not r["limit"] or r["says"] == "no" or not r["twice"].startswith("nothing")]:
            print(f"  {r['file']}:{r['line']} {r['where']} asks {r['asks']}: limit {r['limit'] or 'none'}; tries again: {r['again']}; says it was too slow: {r['says']}\n    asked twice: {r['twice'] or 'not judged yet'}"
                  + "".join(f"\n    {what}: {r[k]}" for k, what in (("slow", "too slow"), ("failed", "an error")) if r[k]))
    elif kind == "guards":
        bare = [r for r in rows if r["only_the_door"]]
        print(f"{len(rows)} commands can send, delete, or touch money. {len(bare)} of them have no question, no denial and no yes of their own: Claude Code asks about those unless your rules allow them.")
        for r in rows if every else bare:
            print(f"  {r['command']}\n    can: {'; '.join(r['can'])}\n    stops it: {'; '.join(r['stops']) or 'nothing of its own'}")
    else:
        told = [r for r in rows if r["intent"]]
        print(f"{len(rows)} commands change a record or send something. {len(told)} write down what they're about to do; {sum(not r['intent'] and bool(r['first']) for r in rows)} more keep a copy of each file as it was; "
              f"{sum(not r['first'] for r in rows)} note nothing first.")
        for r in rows if every else told + [r for r in rows if not r["first"]]:
            print(f"  {r['command']}: {'; '.join(r['does'])}\n    first: {'; '.join(r['first']) or 'nothing'}")
    if not every:
        print("Every row: --all. Made from the code just now; nothing was run.")
    return 0
