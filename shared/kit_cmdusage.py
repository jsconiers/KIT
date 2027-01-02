"""kit_cmdusage: which of Kit's commands you actually used, and which you haven't (kit-commands usage).

Counts command names only, never their arguments, from two places:
  - Claude Code's session transcripts (~/.claude/projects/*/*.jsonl): every Bash command a session ran, Kit's
    unattended runs included when they ran through Claude Code
  - your own terminal's history, when it has times: zsh's extended history (": 1700000000:0;command", from
    setopt EXTENDED_HISTORY) or bash with HISTTIMEFORMAT ("#1700000000" lines). A history without times is
    skipped, since it can't say when

A command line is split at &&, ||, ;, |, and new lines, and each part's first word counts (after VAR=value
assignments, sudo, env, time, and an interpreter running a script: "python3 ~/.../kit-x" counts as kit-x). The
names counted are Kit's registered commands and any other kit-* command (your own private tools). Nothing else is
kept, and nothing is written: the report is printed. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import shlex

SPLIT = re.compile(r"&&|\|\||[;|\n]")
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
WRAPPERS = {"sudo", "env", "time", "nohup", "exec", "command", "builtin", "caffeinate", "timeout", "nice", "xargs"}
INTERPRETERS = re.compile(r"^(python3?(\.\d+)?|bash|zsh|sh|pwsh|powershell|node|perl)$")


def names_in(line):
    """The command names a shell line runs: the first word of each part, unwrapped."""
    out = []
    for part in SPLIT.split(line or ""):
        part = part.strip().lstrip("({!").strip()
        if not part:
            continue
        try:
            words = shlex.split(part, posix=True)
        except ValueError:
            words = part.split()
        i = 0
        while i < len(words) and (ASSIGN.match(words[i]) or words[i] in WRAPPERS
                                  or (i > 0 and words[i - 1] == "timeout" and re.fullmatch(r"[\d.]+[smh]?",
                                                                                          words[i]))):
            i += 1
        if i >= len(words):
            continue
        first = os.path.basename(words[i])
        if INTERPRETERS.match(first):
            shell, at = re.match(r"(?:ba|z)?sh$", first), i + 1
            while at < len(words) and re.match(r"[-+].", words[at]):       # an option, and the value that goes with it (1.10.2)
                w = words[at]
                if re.fullmatch(r"-[A-Za-z]*c" if shell else r"-[A-Za-z]*[cme]", w):      # code or a module, not a script
                    at = len(words)
                at += 2 if re.fullmatch(r"[-+][A-Za-z]*[oO]" if shell else r"-[A-Za-z]*[WX]", w) else 1
            if at < len(words):
                first = os.path.basename(words[at])
        out.append(first)
    return out


def _bash_commands(obj):
    """The Bash commands in one transcript line (an assistant message's tool_use blocks)."""
    msg = obj.get("message") if isinstance(obj, dict) else None
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list):
        return []
    return [b["input"]["command"] for b in content if isinstance(b, dict) and b.get("type") == "tool_use"
            and b.get("name") == "Bash" and isinstance(b.get("input"), dict)
            and isinstance(b["input"].get("command"), str)]


def _when(value):
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t.astimezone().date() if t.tzinfo else t.date()
    except ValueError:
        return None


def from_transcripts(root, since, until):
    """[(date, command line)] from Claude Code's transcripts, between SINCE and UNTIL (dates, inclusive)."""
    root = pathlib.Path(root)
    out = []
    if not root.is_dir():
        return out
    floor = dt.datetime.combine(since, dt.time()).timestamp() - 86400
    for f in root.glob("*/*.jsonl"):
        try:
            if f.stat().st_mtime < floor:
                continue
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"Bash"' not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    day = _when(obj.get("timestamp"))
                    if day and since <= day <= until:
                        out += [(day, c) for c in _bash_commands(obj)]
        except OSError:
            continue
    return out


def from_history(paths, since, until):
    """[(date, command line)] from shell histories that record times; the others are skipped."""
    out = []
    for p in paths:
        p = pathlib.Path(p)
        try:
            text = p.read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        stamp = None
        for line in text.splitlines():
            m = re.match(r"^: (\d{9,11}):\d+;(.*)$", line)          # zsh extended history
            if m:
                day = dt.date.fromtimestamp(int(m.group(1)))
                if since <= day <= until:
                    out.append((day, m.group(2)))
                continue
            m = re.match(r"^#(\d{9,11})$", line)                     # bash with HISTTIMEFORMAT
            if m:
                stamp = dt.date.fromtimestamp(int(m.group(1)))
                continue
            if stamp is not None:
                if since <= stamp <= until:
                    out.append((stamp, line))
                stamp = None
    return out


def report(registered, lines, private=()):
    """{"used": {name: {"times", "days"}}, "unused": [...], "own": {...}} from (date, line) pairs. REGISTERED
    are Kit's commands; PRIVATE (or any other kit-* name) count as your own."""
    reg = set(registered)
    used, own = {}, {}
    for day, line in lines:
        for name in names_in(line):
            bucket = used if name in reg else own if (name in private or name.startswith("kit-")) else None
            if bucket is None:
                continue
            rec = bucket.setdefault(name, {"times": 0, "days": set()})
            rec["times"] += 1
            rec["days"].add(day)
    shape = lambda d: {k: {"times": v["times"], "days": len(v["days"]), "last": max(v["days"]).isoformat()}  # noqa: E731
                       for k, v in sorted(d.items(), key=lambda kv: (-kv[1]["times"], kv[0]))}
    return {"used": shape(used), "own": shape(own), "unused": sorted(reg - set(used))}


def histories(home=None):
    home = pathlib.Path(home or pathlib.Path.home())
    env = os.environ.get("HISTFILE")
    return [p for p in ([pathlib.Path(env)] if env else []) + [home / ".zsh_history", home / ".bash_history"]
            if p.is_file()]
