"""kit_retire: the command retirement report (1.9.0): commands that look like they do the same job, commands nobody has called
lately, and hooks that have had nothing to say or point at nothing.

  alike(entries, floor)       [(score, a, b)]: pairs whose descriptions and subcommands overlap most, best first
  mentions(roots, names)      {name: {files}}: the code, hooks, prompts, and agents that call each command by name (not its own
                              file, the registry, or the manuals)
  quiet(entries, used, called)   the commands neither you, a session, nor Kit's own code has called
  hooks(kit, home, days)      [(hook, why)]: brief hooks turned off or empty every time, and session hooks whose program is gone
  report(...)                 all of it, each with what's proposed: keep the old name as an alias for a grace period, then remove it

It proposes; it changes nothing. Names and counts only. Standard library only.
"""
import collections
import datetime as dt
import json
import math
import os
import pathlib
import re
import kit_day

WORD = re.compile(r"[a-z]{4,}")
COMMON = set("""kit kits your with from that this what when each file files list lists show shows says name names the and for
only never reads writes read write brief morning weekly line lines json made make makes them they their which after before
nothing without into over than then also every one two last next date dates command commands works work anything""".split())


def _words(e):
    text = re.sub(r"\(1\.\d+\.\d+\)", " ", str(e.get("help", "")).lower())
    return collections.Counter(w for w in WORD.findall(text) if w not in COMMON)


def alike(entries, floor=0.32):
    docs = {e["name"]: _words(e) for e in entries}
    seen = collections.Counter(w for d in docs.values() for w in d)
    n = len(docs) or 1
    vec = {}
    for name, d in docs.items():
        v = {w: (1 + math.log(c)) * math.log(n / seen[w]) for w, c in d.items() if seen[w] < n / 4}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        vec[name] = {w: x / size for w, x in v.items()}
    names, out = sorted(vec), []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            s = sum(x * vec[b].get(w, 0) for w, x in vec[a].items())
            if s >= floor:
                out.append((round(s, 2), a, b))
    return sorted(out, reverse=True)


def mentions(roots, names):
    out = {n: set() for n in names}
    find = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?![\w-])")
    for root in roots:
        root = pathlib.Path(root)
        for p in sorted(root.rglob("*")) if root.is_dir() else []:
            if not p.is_file() or p.stat().st_size > 3_000_000 or p.name in ("commands.json", "contracts.json", "kit_permissions.py",
                                                                            "kit_setup.py", "kit_retire.py") \
                    or "tests" in p.parts or p.suffix in (".png", ".svg", ".woff2", ".pyc", ".json", ".html"):
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if p.suffix == ".py" or text.startswith("#!") and "python" in text.split("\n", 1)[0]:
                text = re.sub(r'(?s)^((?:#[^\n]*\n)*\s*)(?:"""|\'\'\').*?(?:"""|\'\'\')', r"\1", text, count=1)   # not its help
                text = re.sub(r"(?m)^\s*#[^\n]*$", "", text)
            for m in set(find.findall(text)):
                if p.name != m:
                    out[m].add(p.name)
    return out


def quiet(entries, used, called):
    return [e["name"] for e in entries if e["name"] not in used and not called.get(e["name"]) and e.get("area") != "internal"]


def hooks(kit, home=None, days=60, today=None):
    kit, home = pathlib.Path(kit), pathlib.Path(home or pathlib.Path.home())
    since = ((today or kit_day.today()) - dt.timedelta(days=days)).isoformat()
    ran = collections.defaultdict(collections.Counter)
    first = {}
    try:
        for line in (kit / ".install/logs/hooks.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            first.setdefault(r.get("hook"), str(r.get("at", ""))[:10])
            if str(r.get("at", "")) >= since:
                ran[r.get("hook")][r.get("status")] += 1
    except OSError:
        pass
    out = []
    d = kit / ".install/brief.d"
    for p in sorted(d.iterdir()) if d.is_dir() else []:
        if not p.is_file() or p.name.startswith(".") or p.suffix in (".md", ".json"):
            continue
        c = ran.get(p.name, {})
        if os.name != "nt" and not os.access(p, os.X_OK):
            out.append((p.name, "turned off"))
        elif c.get("empty", 0) >= 20 and not c.get("ok") and first.get(p.name, "9") <= since:      # one that only fails isn't a quiet one (1.10)
            out.append((p.name, f"nothing to say in {c['empty']} runs over {days} days"))
    for f in (home / ".claude/settings.json", kit / ".claude/settings.json"):
        try:
            groups = json.loads(f.read_text(encoding="utf-8-sig")).get("hooks") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for event, gs in groups.items():
            for h in (h for g in gs if isinstance(g, dict) for h in g.get("hooks") or [] if isinstance(h, dict)):
                for w in re.findall(r"(?:~|\$HOME|/)[^\s\"';|&]+", str(h.get("command", ""))):
                    p = pathlib.Path(os.path.expanduser(os.path.expandvars(w)))
                    if p.suffix in (".py", ".sh", ".js", ".mjs", ".zsh") or p.name.startswith("kit-"):
                        if not p.exists():
                            out.append((f"{event} hook", f"its program is gone: {p.name}"))
    return out


def report(kit, shared, entries, used, days, grace, home=None, own=(), today=None):
    today = today or kit_day.today()
    names = [e["name"] for e in entries]
    install = pathlib.Path(kit) / ".install"
    roots = [shared, install / "bin", install / "brief.d", install / "wrap.d", install / "life.d", install / "textback.d",
             install / "platform", pathlib.Path(kit) / "agents", pathlib.Path(kit) / "skills"]
    called = mentions(roots, names)
    until = (today + dt.timedelta(days=grace)).isoformat()
    same = []
    for score, a, b in alike([e for e in entries if e.get("area") != "internal"]):
        weight = {n: (used.get(n, {}).get("times", 0), len(called[n])) for n in (a, b)}
        keep, go = sorted((a, b), key=lambda n: weight[n], reverse=True)
        same.append({"keep": keep, "retire": go, "score": score, "until": until})
    idle = quiet(entries, used, called)
    return {"days": days, "same": same, "idle": idle, "hooks": [{"hook": h, "why": w} for h, w in hooks(kit, home, days, today)],
            "until": until}
