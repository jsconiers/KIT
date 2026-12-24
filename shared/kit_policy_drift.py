"""kit_policy_drift: does every ask rule still fire, and is anything letting its command through? (1.8.8)

A model of Claude Code's matching, not a live prompt test: nothing here starts Claude Code or runs a probe. For each
Bash ask rule (Kit's own, from kit_setup.ASK, and any the owner added), it builds probe commands that run the same
thing in other shapes (after a variable, after `cd /tmp &&` or `true;`, in a pipe, through bash -c, sh -c, zsh -c,
env, $(...), backticks, xargs, and python3 -c with subprocess) and sorts each probe three ways:

  caught      an ask or deny rule matches the whole probe, so Claude Code asks (or refuses) whatever the mode
  slips       no ask or deny rule matches, and allow rules cover every part of the probe, so it runs silently in
              any mode: real drift, and the doctor warns
  mode        no rule matches either way: the default mode still asks (nothing allows it), but auto mode leaves it
              to its own judgement and bypass mode runs it. This is how `D=$(mktemp -d); osascript ...` ran without
              the prompt on 23-Oct-2026.

How the model matches, and why (see DESIGN.md, Policy drift):
  - A rule's pattern is matched against the command the way Claude Code's permissions documentation describes:
    `*` matches anything, a trailing ` *` or the legacy `:*` also matches the bare command, and the space before
    ` *` is a word boundary ("ls *" matches "ls -la", not "lsof").
  - Ask and deny rules are judged on the whole command only. Claude Code documents that it splits compound commands
    when it grants an allow rule; it doesn't document doing so for ask rules, and on 23-Oct-2026 an ask rule didn't
    fire on a compound command. So the model doesn't count on it: a probe is caught only when a rule matches all of
    it. That makes `Bash(*osascript*)` (a wildcard on both sides) the shape that catches every probe.
  - Allow rules are judged per part, as documented: a compound command (&&, ||, ;, |, &, a newline) runs silently
    only if every part is allowed. Command substitutions ($(...) and backticks) count as parts of their own. A few
    read-only commands need no rule (READ_ONLY). Wrappers (bash -c, env, xargs, python3 -c) are not looked inside,
    so they need an allow rule of their own, such as Bash(python3 *).

It also compares the settings with what the installer writes: a Kit ask rule missing from the ask list, a Kit ask
rule the owner moved to the allow list (the owner's decision, reported as expected, never as drift), and an allow
rule that covers a missing ask rule's command (a shadow). Read only: it never changes a setting. For each gap it
proposes the rule that would close it, for the owner to add.
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path.home()

# Commands that need no allow rule in the model: Claude Code runs read-only commands without asking. Kept short on
# purpose; a command missing here only makes a probe "mode" rather than "slips", never the reverse.
READ_ONLY = {"cd", "echo", "true", "pwd", "ls", "cat", "printf", "test", "["}
PROBE_ARG = "/tmp/kit-drift-probe"
FORMS = [
    ("plain", "{c}"),
    ("after a variable", "KIT_PROBE=1 {c}"),
    ("after cd &&", "cd /tmp && {c}"),
    ("after true;", "true; {c}"),
    ("in a pipe", "echo y | {c}"),
    ("bash -c", "bash -c '{c}'"),
    ("sh -c", "sh -c '{c}'"),
    ("zsh -c", "zsh -c '{c}'"),
    ("env", "env KIT_PROBE=1 {c}"),
    ("$(...)", "echo $({c})"),
    ("backticks", "echo `{c}`"),
    ("xargs", "echo {arg} | xargs {x}"),
    ("python3 -c", "python3 -c \"import subprocess; subprocess.run('{c}', shell=True)\""),
]
LABEL = ("a model of Claude Code's matching, not a live prompt test: nothing was run, and Claude Code's own matching "
         "has the last word")


# ---- rules and patterns ---------------------------------------------------------------------------------------------
def bash_pattern(rule):
    """The pattern of a Bash rule ("rm *" for "Bash(rm *)"), "" for a bare "Bash", None for any other tool."""
    r = rule.strip()
    if r == "Bash":
        return ""
    m = re.match(r"^Bash\((.*)\)$", r, re.S)
    return m.group(1) if m else None


_SEEN = {}   # pattern -> its compiled form (1.9.2: 900 rules against 1,600 probes compiled each one 1.7 million times, half a
#              minute of every morning, twice)


def pattern_regex(pat):
    got = _SEEN.get(pat)
    if got is None:
        got = _SEEN[pat] = _pattern_regex(pat)
    return got


def _pattern_regex(pat):
    if pat in ("", "*"):
        return re.compile(r"(?s).*")
    tail = ""
    if pat.endswith(":*"):
        pat, tail = pat[:-2], r"(?:\s.*)?"
    elif pat.endswith(" *"):
        pat, tail = pat[:-2], r"(?:\s.*)?"
    body = ".*".join(re.escape(part) for part in pat.split("*"))
    return re.compile(r"(?s)" + body + tail)


def matches(pat, command):
    return bool(pattern_regex(pat).fullmatch(command.strip()))


def base_command(pat):
    """A sample command a rule is meant to catch: "rm /tmp/kit-drift-probe" for "rm *"."""
    p = pat
    if p.endswith(":*"):
        p = p[:-2] + " " + PROBE_ARG
    elif p.endswith(" *"):
        p = p[:-2] + " " + PROBE_ARG
    p = p.replace("*", "kitprobe")
    return " ".join(p.split())


def proposed_rule(pat):
    """A rule that catches every probe: the rule's literal parts, in order, with a wildcard on each side and between
    them ("osascript *" -> "Bash(*osascript*)", "kit-replay *--yes*" -> "Bash(*kit-replay*--yes*)"). Built from the
    rule itself, never from a probe command, so no probe text ends up in the suggestion."""
    p = pat.strip()
    if p.endswith(":*"):
        p = p[:-2]
    elif p.endswith(" *"):
        p = p[:-2]
    lits = [" ".join(x.split()) for x in p.split("*")]
    lits = [x for x in lits if x]
    if not lits:
        return None
    return "Bash(*" + "*".join(lits) + "*)"


def probes(pat):
    c = base_command(pat)
    words = c.split()
    x = " ".join(words[:-1]) if len(words) > 1 and words[-1] == PROBE_ARG else c
    return [(name, form.format(c=c, x=x, arg=PROBE_ARG)) for name, form in FORMS]


# ---- splitting a command into the parts an allow rule must each cover --------------------------------------------------
def parts(command):
    """Top-level parts of a command, split at && || ; | & and newlines (quotes respected), plus the contents of each
    $(...) and backtick substitution as parts of their own (recursively)."""
    out, cur, subs = [], [], []
    i, n, quote = 0, len(command), None
    while i < n:
        ch = command[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                cur.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            elif quote == '"' and command.startswith("$(", i):
                end = _close(command, i + 2)
                subs.append(command[i + 2:end])
                cur.append(command[i + 1:end + 1])
                i = end + 1
                continue
            i += 1
            continue
        if ch in "'\"":
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            cur.append(command[i:i + 2])
            i += 2
            continue
        if command.startswith("$(", i):
            end = _close(command, i + 2)
            subs.append(command[i + 2:end])
            cur.append(command[i:end + 1])
            i = end + 1
            continue
        if ch == "`":
            end = command.find("`", i + 1)
            end = n if end < 0 else end
            subs.append(command[i + 1:end])
            cur.append(command[i:end + 1])
            i = end + 1
            continue
        op = next((o for o in ("&&", "||", ";", "|", "&", "\n") if command.startswith(o, i)), None)
        if op:
            out.append("".join(cur))
            cur = []
            i += len(op)
            continue
        cur.append(ch)
        i += 1
    out.append("".join(cur))
    result = [p.strip() for p in out if p.strip()]
    for s in subs:
        result += parts(s)
    return result


def _close(s, i):
    depth, quote = 1, None
    while i < len(s):
        ch = s[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif s.startswith("$(", i):
            depth += 1
            i += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(s)


def _first_word(part):
    for w in part.split():
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            return w
    return ""


def allowed_part(part, allow):
    """The allow rule that lets one part run silently, "(read-only)" for READ_ONLY commands, else None."""
    for r in allow:
        pat = bash_pattern(r)
        if pat is not None and matches(pat, part):
            return r
    word = _first_word(part)
    if word in READ_ONLY and word == part.split()[0]:
        return "(read-only)"
    return None


def classify(command, ask, deny, allow):
    """("caught", rule) | ("slips", [allow rules]) | ("mode", None)."""
    for r in list(deny) + list(ask):
        pat = bash_pattern(r)
        if pat is not None and matches(pat, command):
            return "caught", r
    used = []
    for p in parts(command):
        a = allowed_part(p, allow)
        if a is None:
            return "mode", None
        if a != "(read-only)" and a not in used:
            used.append(a)
    return "slips", used


# ---- the settings ----------------------------------------------------------------------------------------------------
def managed_path():
    return pathlib.Path({"darwin": "/Library/Application Support/ClaudeCode/managed-settings.json",
                         "win32": r"C:\Program Files\ClaudeCode\managed-settings.json"}.get(
        sys.platform, "/etc/claude-code/managed-settings.json"))


def load_settings(files):
    """{"allow": [...], "ask": [...], "deny": [...], "files": [(path, state)]} from the files that exist."""
    out = {"allow": [], "ask": [], "deny": [], "files": []}
    for path in files:
        path = pathlib.Path(path)
        if not path.exists():
            continue
        try:
            perms = json.loads(path.read_text(encoding="utf-8-sig")).get("permissions") or {}
        except (OSError, ValueError, AttributeError) as e:
            out["files"].append((str(path), f"unreadable ({type(e).__name__})"))
            continue
        out["files"].append((str(path), "read"))
        for key in ("allow", "ask", "deny"):
            for r in perms.get(key) or []:
                if isinstance(r, str) and r not in out[key]:
                    out[key].append(r)
    return out


def default_files():
    return [managed_path(), HOME / ".claude" / "settings.json"]


def kit_ask_rules():
    """The ask rules Kit's installer writes (kit_setup.ASK)."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import kit_setup
    return list(kit_setup.ASK)


def installed_record(kit):
    """The rules the install manifest says Kit added: {"allow": [...], "ask": [...]}, or None."""
    try:
        man = json.loads((pathlib.Path(kit) / ".install" / "manifest.json").read_text(encoding="utf-8-sig"))
        added = (man.get("settings") or {}).get("added") or {}
        return {"allow": list(added.get("allow") or []), "ask": list(added.get("ask") or [])}
    except (OSError, ValueError, AttributeError):
        return None


# ---- the check -------------------------------------------------------------------------------------------------------
def check(settings_files=None, kit_rules=None, kit=None, today=None):
    files = [pathlib.Path(f) for f in (settings_files or default_files())]
    s = load_settings(files)
    kit_rules = kit_ask_rules() if kit_rules is None else list(kit_rules)
    rec = installed_record(kit) if kit else None
    kit_added_allow = set((rec or {}).get("allow") or [])
    allow, ask, deny = s["allow"], s["ask"], s["deny"]

    owner_allowed = [r for r in kit_rules if r in allow and r not in ask and r not in kit_added_allow]
    missing = [r for r in kit_rules if r not in ask and r not in owner_allowed]
    shadows = []
    for r in missing:
        pat = bash_pattern(r)
        if pat is None:
            continue
        c = base_command(pat)
        by = [a for a in allow if bash_pattern(a) is not None and matches(bash_pattern(a), c)]
        if by:
            shadows.append({"rule": r, "command": c, "allowed_by": by})

    to_probe = [r for r in ask if bash_pattern(r) not in (None, "")]
    rules = []
    for r in to_probe:
        pat = bash_pattern(r)
        rows = []
        for name, cmd in probes(pat):
            status, why = classify(cmd, ask, deny, allow)
            part_ask = None
            if status == "slips":
                part_ask = next((r2 for p2 in parts(cmd) for r2 in list(deny) + list(ask)
                                 if bash_pattern(r2) is not None and matches(bash_pattern(r2), p2)), None)
            rows.append({"form": name, "probe": cmd, "status": status,
                         "caught_by": why if status == "caught" else None,
                         "allowed_by": why if status == "slips" else [],
                         "ask_matches_a_part": part_ask})
        slips = [x for x in rows if x["status"] == "slips"]
        mode = [x for x in rows if x["status"] == "mode"]
        rules.append({"rule": r, "kit": r in kit_rules, "sample": base_command(pat),
                      "fires_everywhere": not slips and not mode, "slips": slips, "mode": mode,
                      "probes": rows, "proposed": proposed_rule(pat) if (slips or mode) else None})
    slipping = [x for x in rules if x["slips"]]
    report = {
        "checked": (today or dt.date.today()).isoformat(),
        "label": LABEL,
        "settings": [{"path": p, "state": st} for p, st in s["files"]],
        "counts": {"ask": len(ask), "allow": len(allow), "deny": len(deny), "probed": len(rules),
                   "fires_everywhere": sum(1 for x in rules if x["fires_everywhere"]),
                   "slips": len(slipping), "mode": sum(1 for x in rules if x["mode"] and not x["slips"]),
                   "missing": len(missing), "owner_allowed": len(owner_allowed), "shadows": len(shadows)},
        "rules": rules,
        "missing": missing,
        "owner_allowed": owner_allowed,
        "shadows": shadows,
        "not_probed": [r for r in ask if bash_pattern(r) is None],
    }
    report["status"] = "drift" if (slipping or shadows or (missing and rec is not None)) else (
        "gaps" if report["counts"]["mode"] else "ok")
    return report


def save(report, kit):
    p = pathlib.Path(kit) / "briefs" / "policy-drift.json"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{os.getpid()}.json.tmp")
        tmp.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, p)
        return p
    except OSError:
        return None


def summary_lines(report, verbose=False, brief=False):
    c = report["counts"]
    out = [f"Policy drift: {c['probed']} ask rules probed in {len(FORMS)} shapes each ({report['label']})."]
    if not report["settings"]:
        out.append("  No Claude Code settings file was found.")
    out.append(f"  Fire in every shape: {c['fires_everywhere']} of {c['probed']}.")
    slipping = [r for r in report["rules"] if r["slips"]]
    if slipping:
        out.append(f"  DRIFT: {len(slipping)} ask rule(s) can be got round silently, because allow rules cover the "
                   "probe's every part:")
        for r in slipping:
            for x in r["slips"]:
                out.append(f"    {r['rule']}: {x['form']}: {x['probe']}  (let through by {', '.join(x['allowed_by'])})")
            if all(x["ask_matches_a_part"] for x in r["slips"]):
                out.append("      The ask rule does match a part of each of these. Claude Code documents splitting "
                           "compound commands for allow rules, not for ask rules; if it splits for ask rules too, these "
                           "ask after all.")
            out.append(f"      Fix: add {r['proposed']} to your ask list, or narrow the allow rule.")
    mode = [r for r in report["rules"] if r["mode"] and not r["slips"]]
    if mode:
        out.append(f"  Depend on the permission mode: {len(mode)} ask rule(s) don't match some shapes, so those ask "
                   "only in the default mode (auto mode decides on its own; bypass runs them)."
                   + (" kit-permissions drift lists them." if brief else ""))
        for r in [] if brief else mode if verbose else mode[:6]:
            forms = ", ".join(x["form"] for x in r["mode"])
            out.append(f"    {r['rule']}: {forms}. Catch-all: {r['proposed']}")
        if not verbose and not brief and len(mode) > 6:
            out.append(f"    ...and {len(mode) - 6} more (kit-permissions drift --all)")
    if report["owner_allowed"]:
        out.append("  Moved to your allow list (your decision; expected, not drift): " + ", ".join(report["owner_allowed"]))
    if report["missing"]:
        out.append("  Kit ask rules missing from your ask list: " + ", ".join(report["missing"])
                   + ". Rerun the installer to put them back.")
    for sh in report["shadows"]:
        out.append(f"  Shadow: {sh['rule']} is missing and {', '.join(sh['allowed_by'])} lets `{sh['command']}` run "
                   "without asking.")
    if report["not_probed"]:
        out.append(f"  Not probed: {len(report['not_probed'])} ask rules for other tools (file edits, connectors); "
                   "Claude Code checks those on the tool call itself.")
    out.append("  Read only: nothing was changed. Kit's lesson still applies: run a command an ask rule covers on its "
               "own, first word first.")
    return out


def doctor_line(report):
    """(level, detail) for the health check: warn when a rule Kit relies on can slip through."""
    c = report["counts"]
    slipping = [r["rule"] for r in report["rules"] if r["slips"]]
    if slipping or report["shadows"]:
        names = slipping + [s["rule"] for s in report["shadows"]]
        return "warn", (f"{len(names)} ask rule(s) can be got round silently ({', '.join(names[:5])}"
                        f"{', ...' if len(names) > 5 else ''}); kit-permissions drift shows the fix")
    if report["missing"] and report["status"] == "drift":
        return "warn", f"{len(report['missing'])} of Kit's ask rules are missing; rerun the installer"
    return "ok", (f"{c['fires_everywhere']} of {c['probed']} ask rules fire in every shape; {c['mode']} depend on the "
                  f"permission mode; {c['owner_allowed']} moved to allow by you (a model, not a live test)")
