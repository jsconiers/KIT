#!/usr/bin/env python3
"""Tests for kit-reportcard, agent report cards (1.8.17): each agent's month from Agent calls in Claude Code's
transcripts (finished, failed, in the background; the model; the agent's own transcript for its tokens, each message
once, priced at the ledger's rate), kit-run's log and the ledger, review notes and the review decisions (findings
accepted, changed, overturned, by Source), the brief linter's log, and the verdicts you mark; the model note; other
months left out; --agent; --json; mark without and with --write. Synthetic records only.

  python3 tests/test_reportcard.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-reportcard"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-reportcard-"))
KIT, LIB, CL = TMP / "kit", TMP / "library", TMP / "claude"
LOGS = KIT / ".install/logs"
LOGS.mkdir(parents=True)
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
PROJ = LIB / "artifacts/payments-hub"
for d in ("reviews", "red-team"):
    (PROJ / d).mkdir(parents=True)
proj = CL / "projects/-work"
(proj / "S1/subagents").mkdir(parents=True)

# The ledger: Opus at $0.000015 a weighted token; one kit-run call for the gateway agent.
(LOGS / "cost.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
    {"date": "2026-12-02T07:00:00", "mode": "morning", "cost_usd": 0.5,
     "models": {"claude-opus-5-5": {"cost_usd": 0.015, "input_tokens": 1000, "output_tokens": 0,
                                    "cache_read_tokens": 0, "cache_write_tokens": 0}}},
    {"date": "2026-12-03T09:00:00", "mode": "kit-run", "source": "kit-run:gateway", "cost_usd": 0.12,
     "input_tokens": 5000, "output_tokens": 500}]))
(LOGS / "kit-run-2026-12.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
    {"ts": "2026-12-03T09:00:00", "event": "start", "run": "r1", "agent": "gateway", "model": "claude-sonnet-5-5"},
    {"ts": "2026-12-03T09:01:00", "event": "tool", "run": "r1", "agent": "gateway"},
    {"ts": "2026-12-03T09:02:00", "event": "end", "run": "r1", "agent": "gateway", "rc": 0},
    {"ts": "2026-12-03T09:01:30", "event": "start", "run": "r2", "agent": "researcher", "parent_run": "r1"}]))


def call(i, agent, day, status="completed", error=False, aid=None, ms=40000):
    use = {"timestamp": f"2026-12-{day:02d}T10:00:00Z", "type": "assistant", "sessionId": "S1",
           "message": {"id": f"m{i}", "content": [{"type": "tool_use", "id": f"t{i}", "name": "Agent",
                                                    "input": {"subagent_type": agent, "description": "x",
                                                              "prompt": "secret brief text"}}]}}
    res = {"timestamp": f"2026-12-{day:02d}T10:01:00Z", "type": "user", "sessionId": "S1",
           "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "is_error": error,
                                                     "content": "done"}]},
           "toolUseResult": {"status": status, "agentId": aid or f"a{i}", "resolvedModel": "claude-opus-5-5",
                             "totalDurationMs": ms, "agentType": agent}}
    return [use, res]


lines = []
for i in range(6):
    lines += call(i, "trading-analyst", 5 + i, aid="a0" if i == 0 else None)
lines += call(10, "trading-analyst", 12, status="async_launched")
lines += call(11, "auditor", 13, error=True)
lines += call(12, "auditor", 14)
lines += call(14, "auditor", 15, error=True)
use, res = call(13, "auditor", 1)
use["timestamp"] = res["timestamp"] = "2026-11-28T10:00:00Z"            # last month: left out
lines += [use, res]
(proj / "S1.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
# The trading analyst's own transcript for call 0: two messages, one written on two lines.
sub = [{"type": "assistant", "agentId": "a0", "isSidechain": True, "timestamp": "2026-12-05T10:00:10Z",
        "message": {"id": "s1", "model": "claude-opus-5-5", "usage": {"input_tokens": 1000, "output_tokens": 200}}},
       {"type": "assistant", "agentId": "a0", "isSidechain": True, "timestamp": "2026-12-05T10:00:10Z",
        "message": {"id": "s1", "model": "claude-opus-5-5", "usage": {"input_tokens": 1000, "output_tokens": 200}}},
       {"type": "assistant", "agentId": "a0", "isSidechain": True, "timestamp": "2026-12-05T10:00:20Z",
        "message": {"id": "s2", "model": "claude-opus-5-5", "usage": {"cache_read_input_tokens": 10000,
                                                                      "output_tokens": 400}}}]
(proj / "S1/subagents/agent-a0.jsonl").write_text("".join(json.dumps(x) + "\n" for x in sub))

# Review notes and decisions.
(PROJ / "reviews/payments-hub-gds-review-v2-2026-12-04.md").write_text("# Review\n")
(PROJ / "reviews/payments-hub-red-team-v2-2026-12-04.md").write_text("# copy\n")
(PROJ / "red-team/payments-hub-red-team-v2-2026-12-04.md").write_text("# Red team\n")
(PROJ / "review-decisions-2026-12-06.md").write_text(
    "# Decisions\n\n| # | Rank | Source | ID | Location | Finding | Suggested fix | Decision | Notes |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
    + "".join(f"| {n} | must fix | reviewer | F-{n} | 3 | x | y | {d} | |\n"
              for n, d in enumerate(["accept", "accept", "change", "reject", ""], 1))
    + "".join(f"| {n} | major | red team | RT-{n} | 4 | x | y | {d} | |\n"
              for n, d in enumerate(["reject", "reject", "accepted", "reject", "rejected"], 6)))
(LOGS / "brieflint.jsonl").write_text(json.dumps({"date": "2026-12-07T10:00:00", "agent": "trading-analyst",
                                                  "decision": "ask", "rules": ["send"], "notes": []}) + "\n")
env = dict(os.environ, KIT_DIR=str(KIT), CLAUDE_CONFIG_DIR=str(CL), KIT_TODAY="2026-12-10", KIT_NOW="2026-12-10T09:00:00", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("mark", "trading-analyst", "edited", "--what", "the SPX plan")
ok(rc == 0 and "read-only" in out and not (LOGS / "agent-verdicts.jsonl").exists(), "mark: preview", (out, err))
run("mark", "trading-analyst", "accepted", "--write")
run("mark", "trading-analyst", "edited", "--what", "the SPX plan", "--write")
if os.name != "nt":
    ok((LOGS / "agent-verdicts.jsonl").stat().st_mode & 0o077 == 0, "the verdicts are readable only by you")

rc, out, err = run("--json")
res = json.loads(out) if rc == 0 else {}
cards = {c["agent"]: c for c in res.get("agents", [])}
ta = cards.get("trading-analyst", {})
ok(ta.get("runs") == 7 and ta.get("done") == 6 and ta.get("background") == 1 and ta.get("failed") == 0,
   "Agent calls from your sessions: finished and in the background", (ta, err))
ok(ta.get("tokens") == 11600 and abs(ta.get("cost", 0) - 0.075) < 1e-9 and ta.get("avg_seconds") == 40,
   "the agent's own transcript: each message once, priced", ta)
ok(ta.get("flagged") == 1 and ta.get("verdicts") == {"accepted": 1, "edited": 1}, "briefs flagged and your verdicts",
   ta)
ok("cheaper model" in ta.get("note", ""), "a steady agent on Opus: the note", ta.get("note"))
au = cards.get("auditor", {})
ok(au.get("runs") == 3 and au.get("failed") == 2 and "fails often" in au.get("note", ""),
   "a failed call, and last month's left out", au)
gw = cards.get("gateway", {})
ok(gw.get("kit_run_runs") == 1 and gw.get("done") == 1 and gw.get("cost") == 0.12 and gw.get("models") ==
   {"claude-sonnet-5-5": 1} and "researcher" not in cards, "kit-run's runs and cost (a run it briefed isn't "
   "counted twice)", (gw, list(cards)))
rv = cards.get("reviewer", {})
ok(rv.get("review_runs") == 1 and rv.get("findings") == {"accepted": 2, "changed": 1, "overturned": 1,
                                                         "undecided": 1}, "the reviewer's note and findings", rv)
rt = cards.get("red-team", {})
ok(rt.get("review_runs") == 1 and rt.get("findings", {}).get("overturned") == 4 and "overturned" in rt.get("note", ""),
   "the red team: 80% overturned, its playbook first", rt)
rc, out, _ = run()
ok(out.startswith("Agent report cards, December 2026") and "trading-analyst (7 runs)" in out
   and "  runs: 7 from your sessions: 6 finished, 0 failed, 1 in the background" in out
   and "  findings: 1 accepted, 4 overturned (80% overturned)" in out
   and "  your verdicts on its drafts: 1 accepted, 1 edited" in out and "secret brief text" not in out, "the report",
   out)
rc, out, _ = run("--agent", "auditor", "--json")
ok([c["agent"] for c in json.loads(out)["agents"]] == ["auditor"], "--agent", out[:300])
rc, out, _ = run("--month", "2026-11", "--json")
ok([c["agent"] for c in json.loads(out)["agents"]] == ["auditor"], "--month", out[:300])
rc, out, _ = run("--month", "2026-10")
ok("No agent runs" in out, "a month with nothing", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-reportcard tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
