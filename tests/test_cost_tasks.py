#!/usr/bin/env python3
"""Tests kit-cost tasks, model cost per task (1.8.17): tokens read from Claude Code's transcripts (a message Claude
Code wrote on several lines counted once), priced at the rate the ledger shows for each model; each session's cost
split across the documents it wrote and grouped by document (its name without version) and project; Kit's own
files and failed writes not counted; your sessions that wrote nothing; Kit's runs from the ledger; a model with no
rate listed, not guessed; --project, --days, --json. Synthetic transcripts only.

  python3 tests/test_cost_tasks.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-cost"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-cost-tasks-"))
kit = tmp / "kit"
(kit / ".install/logs").mkdir(parents=True)
(kit / "memory/context").mkdir(parents=True)
lib = tmp / "library"
(lib / "artifacts/payments-hub/drafts").mkdir(parents=True)
(lib / "artifacts/payments-hub/reviews").mkdir(parents=True)
(lib / "artifacts/ledger/drafts").mkdir(parents=True)
(kit / "memory/context/library.md").write_text(f"**Library root:** `{lib.as_posix()}`\n")
claude = tmp / "claude"
proj = claude / "projects/-work"
proj.mkdir(parents=True)

# The ledger: Kit's runs, with what Claude Code reported per model. Opus at $0.000015 a weighted token.
ledger = [
    {"date": "2026-12-02T07:00:00", "mode": "morning", "cost_usd": 0.6,
     "models": {"claude-opus-5-5": {"cost_usd": 0.015, "input_tokens": 1000, "output_tokens": 0,
                                    "cache_read_tokens": 0, "cache_write_tokens": 0}}},
    {"date": "2026-12-09T17:00:00", "mode": "eod", "cost_usd": 0.25, "models": {}},
    {"date": "2026-11-20T07:00:00", "mode": "morning", "cost_usd": 9.0, "models": {}},
]
(kit / ".install/logs/cost.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))

IA3 = (lib / "artifacts/payments-hub/drafts/Payments hub IA v0.3.docx").as_posix()
IA4 = (lib / "artifacts/payments-hub/drafts/Payments hub IA v0.4 2026-12-08.docx").as_posix()
GDS = (lib / "artifacts/payments-hub/drafts/Payments hub GDS v0.2.docx").as_posix()
REV = (lib / "artifacts/payments-hub/reviews/reviewer 2026-12-08.md").as_posix()
LED = (lib / "artifacts/ledger/drafts/Ledger IA v1.0.docx").as_posix()
KITFILE = (kit / "memory/context/notes.md").as_posix()


def session(name, day, entry, turns, mtime_day=None):
    lines = []
    for i, t in enumerate(turns):
        stamp = f"{day}T12:{10 + i:02d}:00Z"
        base = {"sessionId": name, "timestamp": stamp, "entrypoint": entry}
        usage = {"input_tokens": t.get("in", 0), "output_tokens": t.get("out", 0),
                 "cache_creation_input_tokens": t.get("cw", 0), "cache_read_input_tokens": t.get("cr", 0)}
        content = [{"type": "text", "text": "Working on it."}]
        if t.get("write"):
            content.append({"type": "tool_use", "id": f"{name}-t{i}", "name": t.get("tool", "Write"),
                            "input": {"file_path": t["write"], "content": "x"}})
        msg = {"id": f"{name}-m{i}", "model": t.get("model", "claude-opus-5-5"), "content": content, "usage": usage}
        lines.append(dict(base, type="assistant", message=msg))
        if t.get("dup"):
            lines.append(dict(base, type="assistant", message=dict(msg, content=[{"type": "text", "text": "more"}])))
        if t.get("write"):
            lines.append(dict(base, type="user", message={"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": f"{name}-t{i}", "content": "ok",
                 "is_error": bool(t.get("fails"))}]}))
    f = proj / f"{name}.jsonl"
    f.write_text("".join(json.dumps(x) + "\n" for x in lines))
    stamp = dt.datetime.fromisoformat((mtime_day or day) + "T16:00:00").timestamp()
    os.utime(f, (stamp, stamp))


# A: you, two documents, one message written on two lines: 2000 + 3000 weighted = $0.075, half to each.
session("A", "2026-12-08", "cli", [{"in": 1000, "out": 200, "write": IA3},
                                   {"out": 400, "cr": 10000, "dup": True, "write": GDS, "tool": "Edit"}])
# B: one of Kit's runs, the IA again at a new version: $0.03.
session("B", "2026-12-09", "sdk-cli", [{"in": 2000, "write": IA4}])
# C: you, only Kit's own files: $0.015, a session with no document.
session("C", "2026-12-09", "cli", [{"in": 1000, "write": KITFILE}])
# D: you, a write that failed: $0.015, no document.
session("D", "2026-12-10", "cli", [{"in": 1000, "write": LED, "fails": True}])
# E: last month, left out.
session("E", "2026-11-20", "cli", [{"in": 50000, "write": IA3}])
# F: a model the ledger has never priced, on another project; and a review note.
session("F", "2026-12-10", "cli", [{"in": 4000, "model": "claude-fable-5-1", "write": LED},
                                   {"in": 1000, "write": REV}])

env = dict(os.environ, KIT_DIR=str(kit), CLAUDE_CONFIG_DIR=str(claude), KIT_COST_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True, env=env, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("tasks", "--json")
j = json.loads(out) if rc == 0 else {}
docs = {d["document"]: d for d in j.get("documents", [])}
ok(rc == 0 and set(docs) == {"Payments hub IA", "Payments hub GDS", "Ledger IA", "Review notes"},
   "the documents sessions wrote, by name without version", (out, err))
ia = docs.get("Payments hub IA", {})
ok(abs(ia.get("cost", 0) - 0.0675) < 1e-6 and ia.get("sessions") == 2 and ia.get("runs") == 1
   and ia.get("versions") == ["0.3", "0.4"], "the IA: half of A, all of B, two versions, one of them a run", ia)
ok(abs(docs.get("Payments hub GDS", {}).get("cost", 0) - 0.0375) < 1e-6,
   "a message on two lines counted once", docs.get("Payments hub GDS"))
# F's priced message (1000 Opus tokens, $0.015) is split between its two documents; its unpriced tokens add nothing.
ok(abs(docs.get("Ledger IA", {}).get("cost", 0) - 0.0075) < 1e-6 and j.get("unpriced_models") == ["claude-fable-5-1"],
   "a model with no rate: no cost guessed, named instead", (docs.get("Ledger IA"), j.get("unpriced_models")))
ok(abs(docs.get("Review notes", {}).get("cost", 0) - 0.0075) < 1e-6, "review notes counted under the project",
   docs.get("Review notes"))
ok(abs(j.get("projects", {}).get("payments-hub", 0) - 0.1125) < 1e-6, "by project", j.get("projects"))
other = j.get("your_other_sessions", {})
ok(other.get("sessions") == 2 and abs(other.get("cost", 0) - 0.03) < 1e-6,
   "your sessions with no document (Kit's own files, a failed write)", other)
ok(j.get("runs") == {"morning": 0.6, "eod": 0.25}, "Kit's runs this month from the ledger", j.get("runs"))
rc, out, _ = run("tasks")
ok(rc == 0 and "Payments hub IA (v0.3, v0.4): 2 sessions, 1 of them Kit's runs [payments-hub]" in out
   and "Not priced" in out and "Your other sessions" in out, "the report", out)
rc, out, _ = run("tasks", "--project", "ledger", "--json")
j2 = json.loads(out)
ok([d["document"] for d in j2["documents"]] == ["Ledger IA"] and not j2["runs"]
   and not j2["your_other_sessions"]["sessions"], "--project", out)
rc, out, _ = run("tasks", "--days", "2", "--json")
ok({d["document"] for d in json.loads(out)["documents"]} == {"Payments hub IA", "Ledger IA", "Review notes"},
   "--days", out)
rc, out, _ = run("tasks", "--month", "2026-11", "--json")
j3 = json.loads(out)
ok(j3["documents"] and j3["documents"][0]["document"] == "Payments hub IA" and j3["runs"] == {"morning": 9.0},
   "--month", out)
env["CLAUDE_CONFIG_DIR"] = str(tmp / "none")
rc, out, _ = run("tasks")
ok(rc == 0 and "No session wrote a document" in out, "no transcripts", out)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-cost tasks tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
