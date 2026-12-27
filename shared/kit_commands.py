"""kit_commands: Kit's command registry (shared/commands.json) and the lists written from it.

The registry has one entry per command in shared/bin, and a few help rows about other scripts:

  name        the command: a file in shared/bin
  row, of     a help row that isn't a command's own: its label as the README writes it, and the command (or the
              file, from the top of the repository) it's about
  usage       how the README names the command, when that's more than its name ("kit-360 NAME")
  area        the README table it's in (an id from "areas"), or "internal": the paragraph after the tables, for
              the commands Kit and the scheduled runs call rather than you
  platforms   where it works: ["mac", "windows"] (the default) or one of them
  path        whether the installers put it on the PATH: yes by default, no for internal commands
  help        what it does: the README's text
  session     the rules Kit's installer adds to Claude Code's settings for it. "allow": runs without asking;
              "ask": asks every time, even when a broader allow rule covers it. Each is a list of patterns for
              what follows the command: "" for the command alone, "*" for anything, "list *" for list and
              anything after it. "allow_why" and "ask_why" say why. An ask pattern that one of the command's own
              allow patterns also covers (kit-replay's "*--yes*" under its "*") is written with a wildcard on
              each side, Bash(*kit-replay*--yes*), so the ask rule matches the command however it's chained or
              wrapped and the allow rule can't let it through (kit-permissions drift; since 1.8.10).
              "retired_allow": allow rules earlier versions added that the installer takes out again (only
              where its install record shows it added them)
              "reads" (1.9.8): the forms of the command that only read: they change nothing but Kit's own logs, caches
              and the note of what a screen last showed. The installer adds no rule for them; `kit-permissions reading`
              shows the ones your allow list doesn't cover and adds the ones you say yes to. A test runs each one for
              real and fails when it writes anything else
  changes     what it changes, when Kit's unattended runs must never run it: a string for the whole command,
              or {"subcommand": "what"} for some of its subcommands. Each becomes a deny rule in every
              unattended run ("Bash(<command> *)"), whatever the owner's own allow rules say
  leaves      (1.9.9) "nothing" for a command that never writes a file of yours, or "only what you name" for one that writes
              only the file or folder its own words point at (an --out, a copy) and never a record of Kit's; a colon and a few
              words may follow ("nothing: it prints"). The table of what each command changes (shared/data/leaves.json) is
              made from what the tests make a command do, so a command with no file there either never writes or was never
              made to; this says which, and tests/test_leaves_199.py holds it to what the tests saw. `kit-commands leaves
              --missing` lists the commands with neither a row of files nor this line

Written from it, between ">>> kit-commands" and "<<< kit-commands" marker lines:

  README.md                     the command tables, and the paragraph on internal commands
  platform/mac/install.sh       the commands linked into ~/.local/bin
  platform/windows/install.ps1  the commands that get a shim
  shared/kit_setup.py           the command rules in ALLOW and ASK, and RETIRED_ALLOW
  shared/kit_permissions.py     RECORD_COMMANDS, the commands every unattended run is denied

The permission lists are written into the code rather than read from the registry when a run starts, so a
broken or missing registry can't change what a run may do. `kit-commands check`, which GitHub's checks run,
fails when a list has drifted from the registry, when a command in shared/bin isn't registered (or a
registered one is missing), when kit_setup.py has a rule for a registered command outside its generated
block, and when DEPENDENCIES.md doesn't mention a command. `kit-commands sync` rewrites the blocks.

Standard library only; Python 3.8.
"""
import json
import os
import re
import textwrap
from pathlib import Path

from kit_policy_drift import base_command, matches, proposed_rule  # the drift test's own model of the matching
import kit_save

HERE = Path(__file__).resolve().parent          # shared/
ROOT = HERE.parent                               # the repository (or Kit's .install copy of it)
REGISTRY = "shared/commands.json"
PLATFORMS = ("mac", "windows")
PLATFORM_NAMES = {"mac": "macOS", "windows": "Windows"}
INTERNAL = "internal"
ENTRY_KEYS = ("name", "row", "of", "usage", "area", "platforms", "path", "help", "session", "changes", "leaves")
SESSION_KEYS = ("allow", "allow_why", "ask", "ask_why", "retired_allow", "reads")
NAME = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
WORD = r"[A-Za-z0-9*._=-]+"
PATTERN = re.compile(rf"^(?:{WORD}(?: {WORD})*)?$")
SUBCOMMAND = re.compile(r"^[a-z][a-z0-9-]*$")
WIDTH = 118
GENERATED = "written by kit-commands sync from shared/commands.json; edit the registry, not"
BEGIN, END = ">>> kit-commands", "<<< kit-commands"


class RegistryError(Exception):
    """The registry can't be read (missing, not JSON, or not the expected shape)."""


# ---- reading -----------------------------------------------------------------------------------------------------
def load(root=None):
    """The registry from ROOT/shared/commands.json, as JSON. Raises RegistryError when it can't be read."""
    path = Path(root or ROOT) / REGISTRY
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise RegistryError(f"{REGISTRY}: can't read it ({e.strerror or e})")
    except ValueError as e:
        raise RegistryError(f"{REGISTRY}: not valid JSON ({e})")
    if not isinstance(data, dict) or not isinstance(data.get("commands"), list) or \
            not isinstance(data.get("areas"), list):
        raise RegistryError(f"{REGISTRY}: needs an \"areas\" list and a \"commands\" list")
    return data


def entries(reg):
    return [e for e in reg.get("commands", []) if isinstance(e, dict)]


def commands(reg):
    """The entries that are commands (files in shared/bin), in the registry's order."""
    return [e for e in entries(reg) if isinstance(e.get("name"), str)]


def find(reg, name):
    """The command entry NAME (or the command of "NAME subcommand ..."), or None."""
    first = (name or "").split()[0] if (name or "").split() else ""
    for e in commands(reg):
        if e["name"] == first:
            return e
    return None


def platforms(e):
    p = e.get("platforms")
    return [x for x in PLATFORMS if x in p] if isinstance(p, list) and p else list(PLATFORMS)


def on_path(e, platform=None):
    """Whether the installers put command E on the PATH (on PLATFORM, when given)."""
    if not isinstance(e.get("name"), str):
        return False
    wanted = e.get("path", e.get("area") != INTERNAL)
    return bool(wanted) and (platform is None or platform in platforms(e))


def path_list(reg, platform):
    return [e["name"] for e in commands(reg) if on_path(e, platform)]


def rule(name, pattern):
    return f"Bash({name})" if pattern == "" else f"Bash({name} {pattern})"


def session(e):
    s = e.get("session")
    return s if isinstance(s, dict) else {}


def rules(e, kind):
    """Command E's Claude Code rules of KIND (allow, ask, retired_allow). An ask pattern its own allow patterns
    cover is written with a wildcard on each side (see covered)."""
    pats = session(e).get(kind) or []
    return [proposed_rule(f"{e['name']} {p}") if kind == "ask" and covered(e, p) else rule(e["name"], p)
            for p in pats if isinstance(p, str)]


def covered(e, pattern):
    """Whether one of command E's allow patterns matches the command its ask PATTERN is there to catch. Then the
    plain ask rule would only catch the command on its own: chained after another command (cd /tmp && ...), the
    allow rule covers its part and the ask rule, judged on the whole command, doesn't match (kit-permissions
    drift). The wildcard on each side matches it in every shape. A reading form counts as an allow pattern here
    (1.9.9): it becomes one on your list when you say yes to it, and an option that makes it write (--write) has
    to go on asking."""
    sample = base_command(rule(e["name"], pattern)[len("Bash("):-1])
    return any(matches(rule(e["name"], a)[len("Bash("):-1], sample)
               for a in (session(e).get("allow") or []) + (session(e).get("reads") or []) if isinstance(a, str))


def asks_under(e, pattern):
    """The ask rules of command E that a rule for its reading form PATTERN would otherwise let through (1.9.9): a form that only
    reads until it's told to write. Whoever adds the reading rule to an allow list adds these to the ask list with it."""
    read = rule(e["name"], pattern)[len("Bash("):-1]
    out = []
    for p in session(e).get("ask") or []:
        if isinstance(p, str) and covered(e, p) and matches(read, base_command(rule(e["name"], p)[len("Bash("):-1])):
            out.append(proposed_rule(f"{e['name']} {p}"))
    return out


def changes(e):
    """[(command as denied, what it changes)] for command E: the whole command or some subcommands."""
    c = e.get("changes")
    if isinstance(c, str):
        return [(e["name"], c)]
    if isinstance(c, dict):
        return [(f"{e['name']} {sub}", what) for sub, what in c.items()]
    return []


def record_commands(reg):
    out = []
    for e in commands(reg):
        out += changes(e)
    return out


def label(e):
    """The README's first cell for entry E."""
    if "row" in e:
        return e["row"]
    return f"`{e.get('usage') or e['name']}`"


def bin_files(root=None):
    """The command files in ROOT/shared/bin (regular files; no folders or dotfiles)."""
    d = Path(root or ROOT) / "shared" / "bin"
    try:
        return sorted(p.name for p in d.iterdir() if p.is_file() and not p.name.startswith("."))
    except OSError:
        return []


# ---- checking the registry itself --------------------------------------------------------------------------------
def problems(reg, root=None):
    """What's wrong with the registry itself, and with its match to shared/bin: [message]."""
    root = Path(root or ROOT)
    out = []
    if reg.get("version") != 1:
        out.append(f"{REGISTRY}: \"version\" must be 1")
    areas, titles = [], set()
    for i, a in enumerate(reg.get("areas", [])):
        if not (isinstance(a, dict) and isinstance(a.get("id"), str) and isinstance(a.get("title"), str)
                and a["id"] and a["title"]):
            out.append(f"area {i + 1}: needs an id and a title")
            continue
        if a["id"] in areas or a["id"] == INTERNAL:
            out.append(f"area {a['id']}: listed twice, or named \"{INTERNAL}\"")
        if a["title"] in titles:
            out.append(f"area {a['id']}: its title is another area's")
        areas.append(a["id"])
        titles.add(a["title"])
    seen = {}
    for i, e in enumerate(reg.get("commands", [])):
        where = f"entry {i + 1}"
        if not isinstance(e, dict):
            out.append(f"{where}: not an object")
            continue
        where = e.get("name") or e.get("row") or where
        for k in e:
            if k not in ENTRY_KEYS:
                out.append(f"{where}: unknown key \"{k}\"")
        has_name, has_row = "name" in e, "row" in e
        if has_name == has_row:
            out.append(f"{where}: needs either \"name\" (a command) or \"row\" (another help row), not both")
        if has_name:
            if not (isinstance(e["name"], str) and NAME.match(e["name"])):
                out.append(f"{where}: \"name\" must be a command's file name (lower case, digits, hyphens)")
            elif e["name"] in seen:
                out.append(f"{where}: registered twice")
            else:
                seen[e["name"]] = e
            for k in ("of",):
                if k in e:
                    out.append(f"{where}: \"{k}\" is for rows, not commands")
        if has_row:
            if not (isinstance(e["row"], str) and e["row"].startswith("`") and one_line(e["row"])):
                out.append(f"{where}: \"row\" must be the README's label on one line, starting with a backtick")
            if not isinstance(e.get("of"), str) or not e.get("of"):
                out.append(f"{where}: a row needs \"of\", the command or file it's about")
            for k in ("usage", "platforms", "path", "session", "changes", "leaves"):
                if k in e:
                    out.append(f"{where}: \"{k}\" is for commands, not rows")
        if "leaves" in e and has_name and not (isinstance(e["leaves"], str) and e["leaves"].startswith(("nothing", "only what you name")) and one_line(e["leaves"])):
            out.append(f"{where}: \"leaves\" is \"nothing\" or \"only what you name\", with a colon and a few words after it if you like, on one line")
        if "usage" in e and not (isinstance(e["usage"], str) and has_name and isinstance(e["name"], str)
                                 and e["usage"].startswith(e["name"] + " ") and one_line(e["usage"])):
            out.append(f"{where}: \"usage\" must start with the command's name and a space")
        area = e.get("area")
        if area != INTERNAL and area not in areas:
            out.append(f"{where}: \"area\" must be one of {', '.join(areas + [INTERNAL])}")
        if area == INTERNAL and has_row:
            out.append(f"{where}: rows go in a table, not with the internal commands")
        p = e.get("platforms")
        if p is not None and not (isinstance(p, list) and p and all(x in PLATFORMS for x in p)
                                  and len(set(p)) == len(p)):
            out.append(f"{where}: \"platforms\" must list some of {', '.join(PLATFORMS)}, once each")
        if "path" in e and not isinstance(e["path"], bool):
            out.append(f"{where}: \"path\" must be true or false")
        h = e.get("help")
        if not (isinstance(h, str) and h.strip() and one_line(h)):
            out.append(f"{where}: \"help\" must be text on one line")
        elif "|" in h:
            out.append(f"{where}: \"help\" can't have a | (it would split the README's table)")
        elif area == INTERNAL and (h.count("(") != h.count(")")):
            out.append(f"{where}: \"help\" has unbalanced brackets (the README puts it in brackets)")
        out += session_problems(where, e)
        c = e.get("changes")
        if c is not None:
            if isinstance(c, str):
                if not (c.strip() and one_line(c)):
                    out.append(f"{where}: \"changes\" must say what it changes, on one line")
            elif isinstance(c, dict) and c:
                for sub, what in c.items():
                    if not SUBCOMMAND.match(sub) or not (isinstance(what, str) and what.strip() and one_line(what)):
                        out.append(f"{where}: \"changes\" needs a subcommand and what it changes, for {sub!r}")
            else:
                out.append(f"{where}: \"changes\" must be text or an object of subcommands")
    for e in entries(reg):
        of = e.get("of")
        if "row" in e and isinstance(of, str) and of:
            if of not in seen and not (root / of).is_file():
                out.append(f"{e['row']}: \"of\" names {of}, which is neither a registered command nor a file")
    files = bin_files(root)
    for f in files:
        if f not in seen:
            out.append(f"shared/bin/{f}: not in the registry (add it to {REGISTRY}, then run kit-commands sync)")
    for name in seen:
        if name not in files:
            out.append(f"{name}: registered, but there's no shared/bin/{name}")
        elif os.name != "nt" and not os.access(root / "shared" / "bin" / name, os.X_OK):
            out.append(f"shared/bin/{name}: not executable")
    return out


def session_problems(where, e):
    out = []
    s = e.get("session")
    if s is None:
        return out
    if not isinstance(s, dict) or not s:
        return [f"{where}: \"session\" must be an object with allow or ask rules"]
    for k in s:
        if k not in SESSION_KEYS:
            out.append(f"{where}: unknown session key \"{k}\"")
    for kind in ("allow", "ask", "retired_allow", "reads"):
        pats = s.get(kind)
        if pats is None:
            continue
        if not (isinstance(pats, list) and pats):
            out.append(f"{where}: session \"{kind}\" must be a list of patterns")
            continue
        for p in pats:
            if not (isinstance(p, str) and PATTERN.match(p)):
                out.append(f"{where}: session {kind} pattern {p!r} isn't plain words separated by single spaces")
        if len(set(map(str, pats))) != len(pats):
            out.append(f"{where}: session \"{kind}\" lists a pattern twice")
        if kind in ("allow", "reads"):
            # A wildcard anywhere but the end fits more than was meant (1.9.7): "* brief" was written for `ID brief`, and also let
            # `ID done --note brief` run without asking. Put what varies last, or leave the rule out and let it ask.
            out += [f"{where}: {kind} pattern {p!r} has its wildcard before the end, so it fits commands it wasn't written for; put what varies last"
                    for p in pats if isinstance(p, str) and "*" in p[:-1]]
        if kind == "reads":
            # A form that only reads can't be one the command's own rules ask about, or one its unattended runs are denied for changing
            # something (1.9.8): the two would say opposite things about the same words.
            asks = [a for a in s.get("ask") or [] if isinstance(a, str)] if isinstance(s.get("ask"), list) else []
            changed = e.get("changes")
            for p in [p for p in pats if isinstance(p, str)]:
                probe = base_command(rule(e.get("name") or "x", p)[len("Bash("):-1])
                hit = [a for a in asks if matches(rule(e.get("name") or "x", a)[len("Bash("):-1], probe)]
                if hit:
                    out.append(f"{where}: reads pattern {p!r} is a form the command's own ask rule {hit[0]!r} catches: a form that asks isn't one that only reads")
                if p in ("", "*") and isinstance(changed, str) and p == "*":
                    out.append(f"{where}: reads pattern '*' says every form only reads, and \"changes\" says the command changes {changed}")
                if isinstance(changed, dict) and p.split(" ")[0] in changed:
                    out.append(f"{where}: reads pattern {p!r} names {p.split(' ')[0]!r}, which \"changes\" says changes {changed[p.split(' ')[0]]}")
    for kind in ("allow", "ask"):
        if s.get(kind) and not (isinstance(s.get(kind + "_why"), str) and s[kind + "_why"].strip()
                                and one_line(s[kind + "_why"])):
            out.append(f"{where}: session \"{kind}\" needs \"{kind}_why\", one line on why")
        if s.get(kind + "_why") is not None and not s.get(kind):
            out.append(f"{where}: session \"{kind}_why\" without \"{kind}\" rules")
    allow = set(s.get("allow") or []) if isinstance(s.get("allow"), list) else set()
    for p in s.get("ask") or [] if isinstance(s.get("ask"), list) else []:
        if p in allow:
            out.append(f"{where}: {p!r} is both allowed and asked (ask wins, so the allow rule does nothing)")
    for p in s.get("retired_allow") or [] if isinstance(s.get("retired_allow"), list) else []:
        if p in allow:
            out.append(f"{where}: {p!r} is retired but still allowed (the installer would take it out and add it back)")
    if not (s.get("allow") or s.get("ask") or s.get("retired_allow") or s.get("reads")):
        out.append(f"{where}: \"session\" has no rules")
    return out


def one_line(s):
    return isinstance(s, str) and "\n" not in s and "\r" not in s


# ---- what's written from it --------------------------------------------------------------------------------------
def pack(items, indent, width=WIDTH):
    """ITEMS joined by ", " into lines no wider than WIDTH where they fit, each starting with INDENT; every line
    but the last ends with a comma."""
    lines, cur = [], ""
    for it in items:
        add = it if not cur else cur + ", " + it
        if cur and len(indent) + len(add) + 1 > width:
            lines.append(indent + cur + ",")
            cur = it
        else:
            cur = add
    if cur:
        lines.append(indent + cur)
    return lines


def join_and(parts):
    """a, b, and c (a and b; a)."""
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + (", and " if len(parts) > 2 else " and ") + parts[-1]


def comment(text, indent, width=WIDTH):
    return textwrap.wrap(text, width=width - len(indent) - 2, initial_indent=indent + "# ",
                         subsequent_indent=indent + "# ", break_long_words=False, break_on_hyphens=False)


def readme_block(reg):
    lines = []
    for a in reg["areas"]:
        rows = [e for e in entries(reg) if e.get("area") == a["id"]]
        if not rows:
            continue
        if lines:
            lines.append("")
        lines += [f"**{a['title']}**", "", "| Tool | What it does |", "|---|---|"]
        lines += [f"| {label(e)} | {e['help']} |" for e in rows]
    internal = [e for e in commands(reg) if e.get("area") == INTERNAL]
    if internal:
        text = join_and([f"`{e['name']}` ({e['help']})" for e in internal])
        lines += ["", "Also in `shared/bin/`, called by Kit or the scheduled runs rather than by hand:"]
        lines += wrap_md(text + ".")
    notes = []
    mac_only = [e["name"] for e in commands(reg) if on_path(e) and platforms(e) == ["mac"]]
    win_only = [e["name"] for e in commands(reg) if on_path(e) and platforms(e) == ["windows"]]
    off_path = [e["name"] for e in commands(reg) if e.get("area") != INTERNAL and not on_path(e)]
    if mac_only:
        notes.append(f"{and_list(mac_only)} {'is' if len(mac_only) == 1 else 'are'} macOS only")
    if win_only:
        notes.append(f"{and_list(win_only)} {'is' if len(win_only) == 1 else 'are'} Windows only")
    if off_path:
        notes.append(f"{and_list(off_path)} {'stays' if len(off_path) == 1 else 'stay'} in the clone, not on the "
                     f"PATH")
    if notes:
        lines += [""] + wrap_md("; ".join(notes) + ". `kit-commands list` prints these tables, and "
                                "`kit-commands show NAME` one command's platforms, PATH, and permission rules.")
    return lines


def wrap_md(text, width=WIDTH):
    """TEXT wrapped for Markdown source, never inside a `code span`."""
    nb = "\u0000"
    parts = text.split("`")
    for i in range(1, len(parts), 2):
        parts[i] = parts[i].replace(" ", nb)
    lines = textwrap.wrap("`".join(parts), width=width, break_long_words=False, break_on_hyphens=False)
    return [ln.replace(nb, " ") for ln in lines]


def and_list(names):
    return join_and([f"`{n}`" for n in names])


def mac_block(reg):
    return [f"for tool in {' '.join(path_list(reg, 'mac'))}; do"]


def windows_block(reg):
    mac_only = [e["name"] for e in commands(reg) if on_path(e, "mac") and "windows" not in platforms(e)]
    lines = []
    if mac_only:
        lines += comment(f"{and_list(mac_only).replace('`', '')} {'is' if len(mac_only) == 1 else 'are'} "
                         f"macOS-only, so {'it has' if len(mac_only) == 1 else 'they have'} no shim here.", "")
    names = [f'"{n}"' for n in path_list(reg, "windows")]
    body = pack(names, " " * len("$kitCommands = @("), width=WIDTH - 4)
    body[0] = "$kitCommands = @(" + body[0].lstrip()
    body[-1] += ")"
    return lines + body


def setup_block(reg):
    out = comment("Kit's own commands: what Claude Code runs without asking in a session (ALLOW), and what asks "
                  "every time (ASK), each command with its reason.", "")
    for var, kind in (("ALLOW", "allow"), ("ASK", "ask")):
        out.append(f"{var} += [")
        for e in commands(reg):
            r = rules(e, kind)
            if not r:
                continue
            out += comment(f"{e['name']}: {session(e)[kind + '_why']}", "    ")
            out += pack([json.dumps(x) for x in r], "    ")
            out[-1] += ","
        out.append("]")
    retired = []
    for e in commands(reg):
        retired += rules(e, "retired_allow")
    out += comment("Allow rules earlier versions added that now ask instead. Activate takes them out again, but "
                   "only where the install record shows Kit added them (an owner's own rule of the same text "
                   "stays).", "")
    if retired:
        lines = pack([json.dumps(x) for x in retired], " " * len("RETIRED_ALLOW = ["))
        lines[0] = "RETIRED_ALLOW = [" + lines[0].lstrip()
        lines[-1] += "]"
        out += lines
    else:
        out.append("RETIRED_ALLOW = []")
    return out


def permissions_block(reg):
    items = [f"({json.dumps(c)}, {json.dumps(what, ensure_ascii=False)})" for c, what in record_commands(reg)]
    return ["RECORD_COMMANDS = ["] + pack(items, "    ") + ["]"]


# file, comment style, block writer
TARGETS = [
    ("README.md", "md", readme_block),
    ("platform/mac/install.sh", "hash", mac_block),
    ("platform/windows/install.ps1", "hash", windows_block),
    ("shared/kit_setup.py", "hash", setup_block),
    ("shared/kit_permissions.py", "hash", permissions_block),
]


def markers(style, indent):
    if style == "md":
        return (f"{indent}<!-- {BEGIN}: {GENERATED} this section -->", f"{indent}<!-- {END} -->")
    return f"{indent}# {BEGIN}: {GENERATED} these lines", f"{indent}# {END}"


def find_block(lines, style):
    """(start, end) line indexes of the marker lines, or a message saying what's wrong."""
    lead = "<!-- " if style == "md" else "# "
    starts = [i for i, ln in enumerate(lines) if ln.strip().startswith(lead + BEGIN)]
    ends = [i for i, ln in enumerate(lines) if ln.strip().startswith(lead + END)]
    if len(starts) != 1 or len(ends) != 1:
        return f"needs exactly one \"{BEGIN}\" and one \"{END}\" marker line (has {len(starts)} and {len(ends)})"
    if ends[0] < starts[0]:
        return f"its \"{END}\" marker comes before its \"{BEGIN}\" marker"
    return starts[0], ends[0]


def read_text(path):
    """(text with \\n line ends, the file's own line end)."""
    raw = Path(path).read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), nl


def render(reg, root=None):
    """{file: (current text, text with the generated block brought up to date, line end)}; a message for a file
    whose block can't be found. Texts use \\n line ends."""
    root = Path(root or ROOT)
    out = {}
    for rel, style, writer in TARGETS:
        path = root / rel
        if not path.exists():
            out[rel] = f"{rel}: missing"
            continue
        text, nl = read_text(path)
        lines = text.split("\n")
        found = find_block(lines, style)
        if isinstance(found, str):
            out[rel] = f"{rel}: {found}"
            continue
        start, end = found
        indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
        begin, finish = markers(style, indent)
        body = [(indent + ln if ln else ln) for ln in writer(reg)]
        new = lines[:start] + [begin] + body + [finish] + lines[end + 1:]
        out[rel] = (text, "\n".join(new), nl)
    return out


def handwritten_rules(reg, root=None):
    """kit_setup.py rules for registered commands outside its generated block: [message]."""
    root = Path(root or ROOT)
    path = root / "shared/kit_setup.py"
    try:
        lines = read_text(path)[0].split("\n")
    except (OSError, UnicodeDecodeError):
        return []
    found = find_block(lines, "hash")
    inside = range(found[0], found[1] + 1) if not isinstance(found, str) else range(0)
    names = {e["name"] for e in commands(reg)}
    out = []
    for i, ln in enumerate(lines):
        if i in inside:
            continue
        for m in re.finditer(r"Bash\(\*?([a-z0-9-]+)[ )*]", ln):    # also a wildcard-on-each-side rule
            if m.group(1) in names:
                out.append(f"shared/kit_setup.py:{i + 1}: a rule for {m.group(1)} outside the generated block "
                           f"(put it in the registry's session rules)")
    return out


def dependency_gaps(reg, root=None):
    """Commands DEPENDENCIES.md never mentions (skipped where there's no DEPENDENCIES.md, as in an install)."""
    path = Path(root or ROOT) / "DEPENDENCIES.md"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [f"DEPENDENCIES.md: doesn't mention {e['name']} (add a row for what it needs)"
            for e in commands(reg) if not re.search("`" + re.escape(e["name"]) + r"[` ]", text)]


def check(root=None):
    """Everything wrong: the registry, shared/bin, the generated blocks, rules outside them, DEPENDENCIES.md."""
    root = Path(root or ROOT)
    try:
        reg = load(root)
    except RegistryError as e:
        return [str(e)]
    out = problems(reg, root)
    if out:
        return out              # the blocks would be written from a broken registry: fix it first
    for rel, r in render(reg, root).items():
        if isinstance(r, str):
            out.append(r)
        elif r[0] != r[1]:
            out.append(f"{rel}: out of date with the registry (run kit-commands sync)")
    return out + handwritten_rules(reg, root) + dependency_gaps(reg, root)


def is_installed_copy(root):
    return Path(root).resolve().name == ".install"


def sync(root=None, dry_run=False):
    """Rewrite the generated blocks. ([files changed], [problems]); nothing is written when there are problems."""
    root = Path(root or ROOT)
    try:
        reg = load(root)
    except RegistryError as e:
        return [], [str(e)]
    bad = problems(reg, root)
    if bad:
        return [], bad          # the blocks would be written from a broken registry: fix it first, as check does (1.9.9: this went on to
    rendered = render(reg, root)                          # write them out, and a rule with no reason beside it ended in a traceback)
    bad = [r for r in rendered.values() if isinstance(r, str)]
    if bad:
        return [], bad
    changed = [rel for rel, (old, new, _) in rendered.items() if old != new]
    if not dry_run:
        for rel in changed:
            _, new, nl = rendered[rel]
            path = root / rel
            kit_save.text(path, new.replace("\n", nl))
    return changed, []


# ---- the registry file's own layout ------------------------------------------------------------------------------
def dumps(reg):
    """REG as JSON laid out for reading: one key per line, short lists on one line."""
    def val(v, indent):
        if isinstance(v, dict):
            inner = indent + "  "
            items = [f'{inner}{json.dumps(k)}: {val(x, inner)}' for k, x in v.items()]
            return "{\n" + ",\n".join(items) + "\n" + indent + "}"
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            one = json.dumps(v, ensure_ascii=False)
            if len(indent) + len(one) <= WIDTH:
                return one
            body = pack([json.dumps(x, ensure_ascii=False) for x in v], indent + "  ")
            return "[\n" + "\n".join(body) + "\n" + indent + "]"
        return json.dumps(v, ensure_ascii=False)
    parts = []
    for k, v in reg.items():
        if k == "areas":
            body = ",\n".join("    " + json.dumps(a, ensure_ascii=False) for a in v)
            parts.append(f'  "areas": [\n{body}\n  ]')
        elif k == "commands":
            body = ",\n".join("    " + val(e, "    ") for e in v)
            parts.append(f'  "commands": [\n{body}\n  ]')
        else:
            parts.append(f"  {json.dumps(k)}: {val(v, '  ')}")
    return "{\n" + ",\n".join(parts) + "\n}\n"
