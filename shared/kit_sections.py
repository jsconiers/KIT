#!/usr/bin/env python3
"""kit_sections: why a section of the brief is missing (1.8.29). Standard library only.

The runner records what each of your brief hooks did (briefs/sections-MODE.tsv: the hook, ok / empty / failed /
timeout / off, and a detail), and Kit's step record (kit_steps) has what each of the runner's steps and the model run
did. After the model has written the brief, append() adds a short block at its end, "Not in this brief", with a
line for each section that's missing and why:

  - a hook's section that was in the last brief that went (keep() remembers those) and isn't now: nothing to report
    today, its hook failed or took too long, it's turned off (not executable), or the hook is gone;
  - a hook that failed or took too long, even if its section is new;
  - a step that failed, timed out, was skipped, or ran degraded: a connector that didn't answer (Outlook and the
    calendar), the health check, the dates, or a section the model run says it couldn't finish.

Nothing is added when nothing is missing. The block carries no [work] tag, so the work-only copy leaves it out.
"""
import datetime as dt
import json
import os
import pathlib
import re

import kit_save

WHY = {"empty": "nothing to report today", "failed": "its hook failed", "timeout": "its hook ran out of time",
       "off": "turned off (its hook isn't executable)", "gone": "its hook is gone from .install/brief.d",
       "isolated": "its hook runs on its own while it's slow, with no recent result (kit-hooks)"}   # 1.8.42
STEP_WHY = {"failed": "failed", "timeout": "took too long", "skipped": "skipped", "stale": "used an old copy",
            "degraded": "ran without the model"}
NAMES = {"outlook": "Calendar (Outlook)", "health": "Health check", "audit": "The auditor's check",
         "connectors": "Connectors", "alerts": "Run and cost alerts", "dates": "Dates", "renewals": "Renewals",
         "model": "The brief's model run"}


def kit_dir():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def title_of(kit, name):
    try:
        first = (kit / "briefs" / f"extra-{name}.txt").read_text(encoding="utf-8", errors="replace").strip()
        first = first.splitlines()[0]
    except (OSError, IndexError):
        return ""
    return re.sub(r"^[#\s*]+|[:*\s]+$", "", first).strip()[:80]


def read_run(mode, kit=None):
    """{hook: {"status", "detail", "title"}} from this run's briefs/sections-MODE.tsv."""
    kit = kit or kit_dir()
    out = {}
    try:
        lines = (kit / "briefs" / f"sections-{mode}.tsv").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0].strip():
            continue
        name, status = parts[0].strip(), parts[1].strip()
        if status not in ("ok", "empty", "failed", "timeout", "off", "isolated"):
            continue
        out[name] = {"status": status, "detail": (parts[2].strip() if len(parts) > 2 else "")[:120],
                     "title": title_of(kit, name) if status == "ok" else ""}
    return out


def baseline_path(mode, kit=None):
    return (kit or kit_dir()) / ".install/state" / f"sections-last-{mode}.json"


def load_baseline(mode, kit=None):
    import kit_read                           # damaged isn't the same as none (1.9.7)
    return kit_read.data(baseline_path(mode, kit), {}, what="so this brief's sections aren't compared with the last one's", kit=kit or kit_dir())


def keep(mode, kit=None):
    """After a brief went: the hooks whose sections it had, with their titles, for the next brief's comparison."""
    kit = kit or kit_dir()
    run = read_run(mode, kit)
    if not run:
        return 0
    hooks = {n: (r["title"] or n) for n, r in run.items() if r["status"] == "ok"}
    p = baseline_path(mode, kit)
    p.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(p, json.dumps({"date": dt.date.today().isoformat(), "hooks": hooks}, indent=1) + "\n")      # in one step (1.9.8)
    return len(hooks)


def step_issues(mode, date=None, kit=None):
    """[(name, why)] for the steps of today's run that didn't go right (not delivery: that's after the brief)."""
    kit = kit or kit_dir()
    try:
        import kit_steps as ks
    except ImportError:
        return []
    recs = ks.load(kit, (date or dt.date.today()).isoformat(), mode) or []
    out = []
    for step, r in ks.latest(recs).items():
        if step in ("delivery", "replay") or r["status"] not in STEP_WHY:
            continue
        name = NAMES.get(step) or step[:1].upper() + step[1:]
        detail = f": {r['detail']}" if r.get("detail") else ""
        out.append((name, f"{STEP_WHY[r['status']]}{detail}"))
    return out


def missing(mode, date=None, kit=None):
    """[(section, why)]: what's missing from this run's brief, and why."""
    kit = kit or kit_dir()
    run, base = read_run(mode, kit), load_baseline(mode, kit).get("hooks", {})
    out = []
    for name, title in base.items():
        r = run.get(name)
        if r is None:
            if run:                                   # this run recorded its hooks, and this one wasn't among them
                out.append((title, WHY["gone"]))
        elif r["status"] != "ok":
            why = WHY[r["status"]] + (f" ({r['detail']})" if r["detail"] and r["status"] in ("failed", "timeout")
                                      else "")
            out.append((title, why))
    for name, r in run.items():
        if name not in base and r["status"] in ("failed", "timeout", "isolated"):
            out.append((name, WHY[r["status"]] + (f" ({r['detail']})" if r["detail"] else "")))
    return out + step_issues(mode, date, kit)


def block(mode, date=None, kit=None):
    rows = missing(mode, date, kit)
    if not rows:
        return ""
    return "## Not in this brief\n\n" + "\n".join(f"- {s}: {w}." for s, w in rows) + "\n"


def append(mode, brief_path, date=None, kit=None):
    """Add the block to the end of the brief (once). Returns the number of lines added."""
    text = block(mode, date, kit)
    p = pathlib.Path(brief_path)
    if not text or not p.exists():
        return 0
    body = p.read_text(encoding="utf-8", errors="replace")
    if "\n## Not in this brief\n" in "\n" + body:
        return 0
    kit_save.text(p, body.rstrip("\n") + "\n\n" + text, kit_save.mode_of(p))      # the whole brief again, in one step, readable by whoever could read it (1.9.8): a stop mid-write left half a brief
    return text.count("\n- ")
