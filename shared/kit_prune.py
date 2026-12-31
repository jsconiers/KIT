"""kit_prune: which of Claude Code's allow rules nothing has used, and which let through more than they need (1.8.49).

  uses(root, since, until)      ({Bash command part: last day}, {other tool: last day}, the earliest day seen) from Claude Code's
                                session transcripts
  note(kit, rules, root, today) keep the last day each rule was used (.install/state/rule-use.json), so a rule's quiet months
                                still count once Claude Code has cleaned up its old transcripts. Returns the record
  unused(record, rules, days, today)   [(rule, last used or "")], and [] until the record goes back DAYS
  broad(rules, record_parts)    [(rule, why, [narrower rules that cover what was really run])]
  take_out(settings, manifest, rules, backup)   removes them from settings.json's allow list, after a copy; a rule Kit's
                                installer added is noted as declined, so an update doesn't put it back

Rules are matched the way kit_policy_drift models Claude Code's own matching. Commands are read to be matched, and only each
rule's last day is kept. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re

import kit_policy_drift as pd
import kit_read
import kit_save

STATE = ".install/state/rule-use.json"
OPEN = {"python3": "any Python program", "python": "any Python program", "node": "any Node program", "npx": "any package from the web", "bash": "any shell command",
        "sh": "any shell command", "zsh": "any shell command", "perl": "any Perl program", "ruby": "any Ruby program", "eval": "any shell command",
        "env": "any command", "xargs": "any command", "sudo": "any command, as the administrator", "ssh": "any command on another computer",
        "osascript": "any Mac automation", "powershell": "any PowerShell command", "pwsh": "any PowerShell command", "rm": "deleting any file",
        "curl": "sending anything to any site", "wget": "fetching from any site", "find": "deleting or running through find's own options",
        "git": "every git command, push and reset included", "gh": "every GitHub action", "docker": "every Docker action", "kubectl": "every cluster action",
        "aws": "every AWS action", "launchctl": "changing what runs by itself", "defaults": "changing the Mac's settings"}


def _json(path):
    return kit_read.json_file(path, {}).data


def uses(root, since, until):
    parts, tools, first = {}, {}, None
    root = pathlib.Path(root)
    floor = dt.datetime.combine(since, dt.time()).timestamp() - 86400
    for f in root.glob("*/*.jsonl") if root.is_dir() else []:
        try:
            if f.stat().st_mtime < floor:
                continue
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"tool_use"' not in line:
                    if first is None or '"timestamp"' in line and len(line) < 4000:
                        m = re.search(r'"timestamp"\s*:\s*"(\d{4}-\d{2}-\d{2})', line)
                        if m and (first is None or m.group(1) < first):
                            first = m.group(1)
                    continue
                try:
                    obj = json.loads(line)
                    day = str(obj.get("timestamp") or "")[:10]
                    content = obj["message"]["content"]
                except (ValueError, KeyError, TypeError):
                    continue
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                    continue
                first = min(first or day, day)
                if not since.isoformat() <= day <= until.isoformat():
                    continue
                for b in content if isinstance(content, list) else []:
                    if not isinstance(b, dict) or b.get("type") != "tool_use":
                        continue
                    given = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if b.get("name") == "Bash" and isinstance(given.get("command"), str):
                        for p in [given["command"].strip()] + [x.strip() for x in pd.parts(given["command"])]:
                            if p and len(p) < 4000:
                                parts[p] = max(parts.get(p, ""), day)
                    elif b.get("name"):
                        tools[str(b["name"])] = max(tools.get(str(b["name"]), ""), day)
    return parts, tools, first or ""


def _word(text):
    m = re.match(r"(?:[A-Za-z_]\w*=\S*\s+)*(\S+)", text)
    return m.group(1) if m else ""


def last_used(rules, parts, tools):
    """{rule: last day} for the rules something matched; a rule this can't judge (a file path, a site) gets None."""
    by, out = {}, {}
    for p in parts:
        by.setdefault(_word(p), []).append(p)
    for r in rules:
        pat = pd.bash_pattern(r)
        if pat is None:
            if r.startswith("mcp__") or re.fullmatch(r"[A-Za-z]+", r):
                rx = re.compile(re.escape(r).replace(r"\*", ".*") + ("(__.*)?" if r.count("__") == 1 else ""))
                out[r] = max((d for t, d in tools.items() if rx.fullmatch(t)), default="")
            else:
                out[r] = None
            continue
        head = _word(pat)
        pool = by.get(head, []) if head and "*" not in head and not head.endswith(":") and ":" not in head else parts
        rx = pd.pattern_regex(pat)
        out[r] = max((parts[p] for p in pool if rx.fullmatch(p)), default="")
    return out


def record(kit):
    d = kit_read.data(pathlib.Path(kit) / STATE, {}, what="so the record of when each rule was last used starts again from the sessions still on this computer", kit=kit)
    return {"from": str(d.get("from") or ""), "to": str(d.get("to") or ""), "last": d.get("last") if isinstance(d.get("last"), dict) else {},
            "since": d.get("since") if isinstance(d.get("since"), dict) else {}}


def note(kit, rules, root, today, days=90, save=True):
    """(the record, the command parts read this time). SINCE holds the first day each rule was seen in the list."""
    rec = record(kit)
    fresh = not rec["to"] or any(r not in rec["since"] for r in rules)
    start = today - dt.timedelta(days=days) if fresh else dt.date.fromisoformat(rec["to"]) - dt.timedelta(days=1)
    parts, tools, first = uses(root, start, today)
    got = last_used(rules, parts, tools)
    for r, d in got.items():
        rec["since"].setdefault(r, today.isoformat())
        if d is None:
            rec["last"][r] = None
        elif d:
            rec["last"][r] = max(rec["last"].get(r) or "", d)
        else:
            rec["last"].setdefault(r, "")
    rec["last"] = {r: rec["last"][r] for r in rules}
    rec["since"] = {r: rec["since"][r] for r in rules}
    seen = max(first, start.isoformat()) if first else today.isoformat()
    rec["from"] = min(rec["from"] or seen, seen)
    rec["to"] = today.isoformat()
    if save:
        p = pathlib.Path(kit) / STATE
        p.parent.mkdir(parents=True, exist_ok=True)
        kit_read.keep(p, kit)                 # a damaged record is kept beside the new one, not written over (1.9.7)
        kit_save.text(p, json.dumps(rec, indent=1) + "\n")
    return rec, parts


def covered_days(rec, today):
    return (today - dt.date.fromisoformat(rec["from"])).days if rec["from"] else 0


def unused(rec, rules, days, today):
    floor = (today - dt.timedelta(days=days)).isoformat()
    if covered_days(rec, today) < days:
        return []
    return [(r, rec["last"].get(r) or "") for r in rules if rec["last"].get(r) is not None and (rec["last"].get(r) or "") < floor]


def broad(rules, parts, registry=()):
    out = []
    narrow = {e["name"]: e for e in registry}
    for r in rules:
        pat = pd.bash_pattern(r)
        if pat is None:
            continue
        head = _word(pat)
        why = ""
        if pat in ("", "*"):
            why = "it allows every command"
        elif head in OPEN and re.fullmatch(re.escape(head) + r"(?::\*|\s*\*)", pat):
            why = f"it allows {OPEN[head]}"
        elif head in narrow and re.fullmatch(re.escape(head) + r"(?::\*|\s*\*)", pat):
            e = narrow[head]
            s = e.get("session") if isinstance(e.get("session"), dict) else {}
            held = sorted(e["changes"]) if isinstance(e.get("changes"), dict) else []
            held += [x.split(" ")[0] for x in s.get("ask") or [] if x and "*" not in x.split(" ")[0]]
            if held and "*" not in (s.get("allow") or []):
                why = f"it also allows {', '.join(sorted(set(held)))}, which Kit has Claude Code ask about"
        if not why:
            continue
        rx, seen = pd.pattern_regex(pat), {}
        for p in parts:
            if rx.fullmatch(p):
                ws = p.split()
                i = next((i for i, w in enumerate(ws) if not re.match(r"[A-Za-z_]\w*=", w)), 0)
                key = " ".join(w for w in ws[i:i + 2] if re.fullmatch(r"[\w./:~@+-]+", w) and not w.startswith("-"))
                if key:
                    seen[key] = seen.get(key, 0) + 1
        top = [k for k, _n in sorted(seen.items(), key=lambda x: (-x[1], x[0]))[:6]]
        out.append((r, why, [f"Bash({k} *)" for k in top if k != head]))
    return out


def take_out(settings, manifest, rules, backup):
    settings = pathlib.Path(os.path.realpath(settings))
    was = settings.read_bytes()
    raw = was.decode("utf-8-sig")
    data = json.loads(raw)
    allow = data["permissions"]["allow"]
    gone = [r for r in rules if r in allow]
    if not gone:
        return []
    backup.parent.mkdir(parents=True, exist_ok=True)
    kit_save.data(backup, was)                            # the file as it was, byte for byte (1.9.9: its line ends and its first bytes used to be made over)
    os.chmod(backup, 0o600)
    data["permissions"]["allow"] = [r for r in allow if r not in gone]
    mode = settings.stat().st_mode & 0o777
    tmp = settings.with_name(f".{settings.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        json.loads(tmp.read_text(encoding="utf-8"))
        if settings.read_bytes() != was:
            raise ValueError("settings.json changed while this ran, so nothing was taken out: run it again")
        os.chmod(tmp, mode)
        os.replace(str(tmp), str(settings))
    finally:
        if tmp.exists():                                  # stopped before it was put in place (1.10): a copy of your settings isn't left behind
            tmp.unlink()
    man = _json(manifest)
    added = ((man.get("settings") or {}).get("added") or {}).get("allow") or []
    ours = [r for r in gone if r in added]
    if man and ours:
        s = man["settings"]
        s["added"]["allow"] = [r for r in added if r not in ours]
        s["declined"] = sorted(set(s.get("declined") or []) | set(ours))
        kit_save.text(manifest, json.dumps(man, indent=2) + "\n")
    return gone
