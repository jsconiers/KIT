#!/usr/bin/env python3
"""Time the brief's own steps on a made-up Kit, this code against the release before, and fail when one got slower (1.9.3).

  python3 .github/scripts/speed.py [--against TAG] [--tries 5] [--json]

Each step runs in turn on both, on the same made-up Kit with a year of logs, a settings file the size a real one grows to, and
invented to-dos; the quickest of the tries counts. A step fails when it takes a fifth longer than before and more than a third of a
second longer. For a month the health check and the dashboard each spent half a minute of every morning doing one thing over and
over, and no test could tell: they all passed. No model, no network. Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
STEPS = [("the health check", ["doctor.py", "--brief"]), ("the dashboard", ["dashboard.py"]), ("what changed", ["bin/kit-changes", "brief", "--no-save"]),
         ("the morning's sections", ["bin/kit-briefprep", "before", "morning", "--test"]), ("the weekly sections", ["bin/kit-briefprep", "before", "weekly", "--test"]),
         ("the to-do list", ["bin/todo", "list"]), ("run history", ["bin/kit-reliability"]), ("costs", ["bin/kit-cost", "report"])]
MORE, LEAST = 1.2, 0.35


def made_up(home, shared):
    """A Kit home with nothing real in it, big enough that a slow step shows."""
    kit, r, today = home / "Claude/Agents/kit", random.Random(7), dt.date.today()
    (kit / ".install").mkdir(parents=True)
    shutil.copytree(shared, kit / ".install/shared", ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("briefs", "journal", "memory/context", ".install/logs/steps", "library"):
        (kit / d).mkdir(parents=True, exist_ok=True)
    cfg = (shared / "morning/config.example").read_text(encoding="utf-8")
    (kit / ".install/shared/morning/config").write_text(cfg, encoding="utf-8")
    todo = "".join(f"- [ ] **Made-up item {i}**{' [work]' if i % 2 else ''} (added {today - dt.timedelta(days=i % 60):%d-%b-%Y})\n" for i in range(150))
    (kit / "QUEUE.md").write_text(f"# Queue\n\n## Alex\n\n{todo}\n## Kit\n\n## Waiting on others\n\n## Done\n\n", encoding="utf-8")
    cost = []
    for back in range(365, 0, -1):
        day = today - dt.timedelta(days=back)
        stamp, log = f"{day:%a %b %d}", []
        for mode in ("morning", "open", "worklist"):
            log += [f"== {stamp} 06:0{r.randint(0, 9)}:00 EST {day.year} start {mode} "] + [f"note {i} of a made-up run" for i in range(60)] + [f"== {stamp} 06:2{r.randint(0, 9)}:00 EST {day.year} end {mode} rc=0"]
            cost.append(json.dumps({"date": day.isoformat(), "mode": mode, "cost_usd": round(r.uniform(.5, 3), 4), "output_tokens": 9000}))
        (kit / f".install/logs/{day}.log").write_text("\n".join(log) + "\n", encoding="utf-8")
        if back <= 90:
            (kit / f"briefs/{day}.md").write_text(f"# Brief\n\n## Today\n\n{todo[:3000]}\n", encoding="utf-8")
    (kit / ".install/logs/cost.jsonl").write_text("\n".join(cost) + "\n", encoding="utf-8")
    names = [f"kit-{a}" for a in "dates queue vendors library author tasks links decisions revisit golive triage answers".split()]
    allow = [f"Bash({n} {w}{i} *)" for i in range(25) for n in names for w in ("show", "list", "check")]
    (home / ".claude").mkdir()
    (home / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": allow, "ask": [f"Bash(*{n}*--yes*)" for n in names * 4], "deny": [f"Read(~/made-up/{i}/**)" for i in range(80)]}}, indent=1), encoding="utf-8")
    return kit


def once(home, kit, step):
    env = {"HOME": str(home), "USERPROFILE": str(home), "KIT_DIR": str(kit), "PATH": os.environ["PATH"], "TZ": "UTC", "PYTHONUTF8": "1", "CONNECTION_CHECK": "off", "UNDO": "off", "KIT_OSV_URL": "http://127.0.0.1:9"}
    t = time.perf_counter()
    subprocess.run([sys.executable, str(kit / ".install/shared" / step[0])] + step[1:], env=env, cwd=str(kit), capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    return time.perf_counter() - t


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--against")
    ap.add_argument("--tries", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    def git(*x):
        return subprocess.run(["git", "-C", str(ROOT), *x], capture_output=True, text=True, check=True).stdout
    here = git("rev-parse", "HEAD").strip()
    tags = [t for t in git("tag", "--sort=-v:refname", "--merged", "HEAD").split() if git("rev-parse", f"{t}^{{commit}}").strip() != here or git("status", "--porcelain", "--", "shared").strip()]
    before = a.against or (tags[0] if tags else "")
    if not before:
        print("No earlier release to compare with.")
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-speed-")).resolve()
    try:
        old = tmp / "old"
        old.mkdir()
        tar = subprocess.run(["git", "-C", str(ROOT), "archive", before, "shared"], capture_output=True, check=True).stdout
        subprocess.run(["tar", "x", "-C", str(old)], input=tar, check=True)
        kits = {}
        for name, shared in (("old", old / "shared"), ("new", ROOT / "shared")):
            home = tmp / f"home-{name}"
            home.mkdir()
            kits[name] = (home, made_up(home, shared))
        rows, bad = [], []
        for title, step in STEPS:
            best = {"old": 9e9, "new": 9e9}
            for _ in range(a.tries):
                for name in ("old", "new"):
                    best[name] = min(best[name], once(*kits[name], step))
            slow = best["new"] > best["old"] * MORE and best["new"] - best["old"] > LEAST
            rows.append({"step": title, "before": round(best["old"], 2), "now": round(best["new"], 2), "slower": slow})
            bad += [title] if slow else []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if a.json:
        print(json.dumps({"against": before, "steps": rows}, indent=1))
    else:
        print(f"Against {before}, in seconds (the quickest of {a.tries}):")
        for r in rows:
            print(f"  {r['step']:<24} {r['before']:>6.2f} then {r['now']:>6.2f}" + ("   SLOWER" if r["slower"] else ""))
    if bad:
        print(f"Slower by a fifth or more: {', '.join(bad)}.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
