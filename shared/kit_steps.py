#!/usr/bin/env python3
"""kit_steps.py: what each step of a morning or weekly run did, one record per run, for kit-replay.

  python3 kit_steps.py add --kit DIR --mode MODE --date YYYY-MM-DD --step STEP --status STATUS [--detail TEXT] [--replay]
  python3 kit_steps.py import --kit DIR --mode MODE --date YYYY-MM-DD --file FILE [--replay]
  python3 kit_steps.py show --kit DIR --mode MODE --date YYYY-MM-DD [--json]

The record is .install/logs/steps/YYYY-MM-DD-MODE.jsonl in Kit's folder: one JSON line per step result, appended
as the run goes (run.sh and run.ps1 write it; a replay appends to the record of the run it replays, marked
"replay": true). A step's latest line is its outcome.

Statuses: ok, failed, timeout, skipped (didn't run because something was wrong, such as a usage limit or a held
lock; a step turned off in the config isn't recorded at all), stale (ran on saved data, as the calendar from its
cache when Outlook hung), degraded (the morning brief was written by kit-degraded with no model call), and for
delivery: delivered, failed, or none (a quiet run).

`import` reads the sections the model run says it couldn't finish: the prompt asks it to write
briefs/steps-YYYY-MM-DD-MODE.txt, one line each, "STATUS<TAB>SECTION<TAB>REASON" (STATUS skipped, failed, or
stale; SECTION in a few words, such as "horizon scan" or "calendar"). They're recorded as model sections, and the
file is removed. Standard library only; every write is UTF-8, so Windows and the Mac read the same record.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys

STATUSES = {"ok", "failed", "timeout", "skipped", "stale", "degraded", "delivered", "none"}
RERUN = {"failed", "timeout", "skipped", "stale", "degraded"}
MODES = ("morning", "weekly")

# Steps the runner records, in the order a run takes them. kind: shell (kit-replay reruns the command),
# model (kit-replay reruns it as a section of a focused model run), never (never rerun).
STEPS = {
    "outlook": ("shell", "Outlook check (kit-outlook), then the calendar copy (kit-calcache save) when it answers"),
    "health": ("shell", "health check for the brief (doctor.py --brief)"),
    "audit": ("shell", "the auditor's daily or weekly check (kit-audit)"),
    "connectors": ("shell", "connector check (connector_health.py, kit-connect test)"),
    "alerts": ("shell", "run and cost alerts (run_alerts.py)"),
    "budget": ("shell", "the budget check before a run (kit-cost check; 1.9.10: recorded when it gives no answer)"),
    "dates": ("shell", "dates for the brief (kit-dates brief; a replay never adds to-dos)"),
    "renewals": ("shell", "renewals for the brief (kit-expiry brief; a replay never adds to-dos)"),
    "model": ("model", "the model run that writes the brief"),
    "delivery": ("never", "delivery of the brief and texts (never repeated)"),
    "replay": ("never", "a replay that didn't start (another run held the lock, or a guard stopped it)"),
}


def kit_dir(arg=None):
    return pathlib.Path(arg or os.environ.get("KIT_DIR") or os.path.expanduser("~/Claude/Agents/kit"))


def record_path(kit, date, mode):
    return kit_dir(kit) / ".install" / "logs" / "steps" / f"{date}-{mode}.jsonl"


def kind(step):
    return STEPS.get(step, ("model", ""))[0]


def describe(step):
    return STEPS.get(step, ("model", "a section of the brief the model run couldn't finish"))[1]


def norm_step(s):
    return " ".join(re.sub(r"[^a-z0-9 /&-]", " ", (s or "").lower()).split())[:60]


def add(kit, date, mode, step, status, detail="", replay=False, now=None):
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    step = norm_step(step)
    if not step:
        raise ValueError("no step name")
    p = record_path(kit, date, mode)
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": (now or dt.datetime.now()).strftime("%Y-%m-%dT%H:%M:%S"), "mode": mode, "step": step,
           "status": status, "detail": " ".join(str(detail or "").split())[:300]}
    if replay:
        rec["replay"] = True
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def load(kit, date, mode):
    p = record_path(kit, date, mode)
    if not p.exists():
        return None
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("step") and r.get("status") in STATUSES:
            out.append(r)
    return out


def latest(records):
    """{step: its latest record}, in the order steps first appeared."""
    out = {}
    for r in records or []:
        if r["step"] in out:
            out.pop(r["step"])
        out[r["step"]] = r
    return out


def import_file(kit, date, mode, path, replay=False):
    p = pathlib.Path(path)
    if not p.exists():
        return 0
    n, odd = 0, []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [x.strip() for x in line.split("\t")]
        if len(parts) < 2:
            parts = [x.strip() for x in re.split(r"\s*\|\s*", line)]
        step = norm_step(parts[1]) if len(parts) > 1 else ""
        status = parts[0].lower()
        if status not in {"skipped", "failed", "stale"} or not step or kind(step) != "model" or step == "model":
            if line.strip():
                odd.append(line.strip()[:120])
            continue   # a model can't speak for the runner's own steps
        add(kit, date, mode, step, status, parts[2] if len(parts) > 2 else "", replay)
        n += 1
    if odd:                                # said in the run's log (1.10): the file goes, and what it said went with it
        print(f"kit_steps: {len(odd)} line(s) in {p.name} weren't recorded: " + "; ".join(odd[:5]), file=sys.stderr)
    try:
        p.unlink()
    except OSError:
        pass
    return n


def main(argv):
    ap = argparse.ArgumentParser(prog="kit_steps.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("add", "import", "show"):
        s = sub.add_parser(name)
        s.add_argument("--kit")
        s.add_argument("--mode", required=True)
        s.add_argument("--date", required=True)
        if name == "add":
            s.add_argument("--step", required=True)
            s.add_argument("--status", required=True)
            s.add_argument("--detail", default="")
        if name == "import":
            s.add_argument("--file", required=True)
        if name in ("add", "import"):
            s.add_argument("--replay", action="store_true")
        if name == "show":
            s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.mode not in MODES or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        print(f"kit_steps.py: mode must be {' or '.join(MODES)} and the date YYYY-MM-DD", file=sys.stderr)
        return 2
    if a.cmd == "add":
        try:
            add(a.kit, a.date, a.mode, a.step, a.status, a.detail, a.replay)
        except ValueError as e:
            print(f"kit_steps.py: {e}", file=sys.stderr)
            return 2
        return 0
    if a.cmd == "import":
        print(import_file(a.kit, a.date, a.mode, a.file, a.replay))
        return 0
    recs = load(a.kit, a.date, a.mode)
    if recs is None:
        print("no record", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(recs, indent=2, ensure_ascii=False))
    else:
        for step, r in latest(recs).items():
            print(f"{step}\t{r['status']}\t{r.get('detail', '')}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    sys.exit(main(sys.argv[1:]))
