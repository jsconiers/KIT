#!/usr/bin/env python3
"""Tests for kit-audit's first-use check and its count of live filter flags (1.8.32): a connector tool name
no earlier call used is a warning (tool, agent, time), once; with no history yet the check only builds its
list; the list survives in audit-status.json, so pruned logs don't make tools new again; a denied call isn't
"used"; searches the connector guard flagged as they happened are counted, with whether they were retried.
Synthetic audit logs in a throwaway folder.

  python3 tests/test_audit_firstuse.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
AUDIT = REPO / "shared/bin/kit-audit"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


S = pathlib.Path(tempfile.mkdtemp(prefix="kit-audit-first-"))
(S / "kit/memory/context").mkdir(parents=True)
(S / "kit/agents").mkdir()
(S / "audit").mkdir()
(S / "out").mkdir()
guard = S / "kit/memory/context/connector-guard.json"
guard.write_text(json.dumps({"audit_dir": str(S / "audit"), "allowed_servers": ["tickets"]}))
LOG = S / "audit/connectors-2026-10.jsonl"


def call(day, hh, tool, decision="allow", agent="gateway", session="s1", tid="t", post=None, mm=0):
    base = {"agent": agent, "session": session, "tool": f"mcp__tickets__{tool}", "tool_use_id": tid}
    rows = [dict(base, time=f"2026-10-{day:02d}T{hh:02d}:{mm:02d}:00+00:00", event="pre", decision=decision,
                 reason="read-only" if decision == "allow" else "looks like a write", input={"limit": 5})]
    if decision == "allow":
        rows.append(dict(base, time=f"2026-10-{day:02d}T{hh:02d}:{mm:02d}:05+00:00", event="post", result_bytes=200,
                         is_error=False, **(post or {})))
    return rows


def write(rows):
    LOG.write_text("".join(json.dumps(r) + "\n" for r in rows))


def audit(now="2026-10-20T15:00:00+00:00", keep=False):
    if not keep:
        for f in (S / "out").iterdir():
            f.unlink()
    r = subprocess.run([sys.executable, str(AUDIT), "--daily", "--log-dir", str(S / "audit"), "--kit-dir",
                        str(S / "kit"), "--out-dir", str(S / "out"), "--now", now], capture_output=True, text=True,
                       env=dict(os.environ, KIT_CONNECTOR_GUARD_CONFIG=str(guard)), timeout=120)
    st = json.loads((S / "out/audit-status.json").read_text())
    return st, [f for f in st["findings"] if f["check"] == "first-use"], r


history = []
for d in range(10, 17):                               # a week of history: one tool, every working day
    history += call(d, 10, "search_records", tid=f"h{d}")
rows = history + call(20, 14, "search_records", tid="a") + call(20, 14, "get_audit_log", tid="b")
write(rows)
st, ff, r = audit()
ok(len(ff) == 1 and ff[0]["severity"] == "warning" and "mcp__tickets__get_audit_log by gateway at" in ff[0]["detail"]
   and ff[0]["count"] == 1, "a tool name never called before is a warning, with the agent and time", (ff, r.stderr))
ok("search_records" not in ff[0].get("detail", ""), "a tool called before isn't flagged", ff)
seen = st["state"]["tools_seen"]
ok(seen.get("mcp__tickets__get_audit_log") == "2026-10-20" and seen.get("mcp__tickets__search_records") == "2026-10-10",
   "the tools seen so far are kept, each with the day it was first seen", seen)
st, ff, r = audit(keep=True)
ok(not ff, "the next run doesn't flag it again", ff)
write(call(20, 14, "get_audit_log", tid="c") + call(20, 15, "list_queues", tid="d"))   # older logs pruned
st, ff, r = audit(now="2026-10-20T16:00:00+00:00", keep=True)
ok(len(ff) == 1 and "list_queues" in ff[0]["detail"] and "get_audit_log" not in ff[0]["detail"],
   "after the old logs are pruned, the kept list still knows the earlier tools", ff)
write(call(20, 14, "delete_record", decision="deny", tid="e") + history)
st, ff, r = audit(keep=True, now="2026-10-20T17:00:00+00:00")
ok(not ff, "a denied call isn't a first use", ff)
shutil.rmtree(S / "out")
(S / "out").mkdir()
write(call(20, 14, "search_records", tid="f") + call(20, 14, "get_record", tid="g"))
st, ff, r = audit()
ok(not ff and any("building its list of known tools" in n for n in st["notes"]),
   "with no history yet, it only builds its list", (ff, st["notes"]))
st, ff, r = audit(now="2026-10-21T15:00:00+00:00", keep=True)
write(call(20, 14, "search_records", tid="f") + call(21, 14, "get_record", tid="h") + call(21, 14, "find_assets", tid="i"))
st, ff, r = audit(now="2026-10-21T15:00:00+00:00", keep=True)
ok(len(ff) == 1 and "find_assets" in ff[0]["detail"], "once the list exists, a new tool is flagged", ff)

# Live filter flags: one retried (the tool called again in the same agent run), one not.
rows = history + call(20, 14, "search_records", tid="j", post={"filter_flag": "total 7,663 for a limit of 25",
                                                               "result_total": 7663})
rows += call(20, 14, "search_records", tid="k", mm=10)
rows += call(20, 14, "search_records", session="s2", tid="l", post={"filter_flag": "51 rows for a limit of 5"}, mm=20)
write(rows)
shutil.rmtree(S / "out")
(S / "out").mkdir()
st, ff, r = audit()
live = [f for f in st["findings"] if f["check"] == "filter-live"]
ok(len(live) == 1 and live[0]["severity"] == "warning" and live[0]["count"] == 2
   and "1 retried with another query in the same agent run, 1 not retried" in live[0]["detail"],
   "live filter flags are counted, with the ones retried", live)
ok("7,663" not in json.dumps(live), "the flag's own detail stays in the log", live)

shutil.rmtree(S, ignore_errors=True)
print(f"\nkit-audit first-use tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
