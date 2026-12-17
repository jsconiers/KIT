#!/usr/bin/env python3
"""Tests for connector-guard's live filter check (1.8.32): a search whose result shows its filter was ignored
(a total far above its limit, more rows than its limit, or the same total as a different query in the same
session) gets feedback telling the agent to retry once with a narrower query; a second flag for the tool in
the session says to stop and report it. Logged as filter_flag, with counts only. Small totals, paged calls,
non-search tools, errors and non-connector tools are left alone; "off" and thresholds come from
connector-guard.json's filter_check. A throwaway audit folder; no real connector.

  python3 tests/test_guard_filter_live.py
"""
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
GUARD = REPO / "shared/bin/connector-guard"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


S = pathlib.Path(tempfile.mkdtemp(prefix="kit-guard-live-"))
(S / "kit/.install").mkdir(parents=True)
CFG = S / "connector-guard.json"
LOG = S / f"audit/connectors-{datetime.date.today():%Y-%m}.jsonl"


def config(**extra):
    CFG.write_text(json.dumps(dict({"audit_dir": str(S / "audit"), "allowed_servers": ["tickets"]}, **extra)))


def g(event, data):
    r = subprocess.run([sys.executable, str(GUARD), event, "gateway"], input=json.dumps(data), capture_output=True,
                       text=True, timeout=60, env=dict(os.environ, KIT_CONNECTOR_GUARD_CONFIG=str(CFG),
                                                       KIT_DIR=str(S / "kit")))
    return r.stdout.strip(), r.stderr.strip()


N = [0]


def call(tool, inp, resp, session="s1"):
    """A pre and a post for one call; the post's output (the feedback, if any) and its log record."""
    N[0] += 1
    tid = f"toolu_{N[0]}"
    base = {"session_id": session, "tool_name": tool, "tool_use_id": tid}
    g("pre", dict(base, tool_input=inp))
    out, err = g("post", dict(base, tool_input=inp, tool_response=resp))
    recs = []
    for line in LOG.read_text().splitlines():
        try:
            recs.append(json.loads(line))
        except ValueError:
            continue
    rec = [r for r in recs if isinstance(r, dict) and r.get("tool_use_id") == tid and r["event"] == "post"][-1]
    return (json.loads(out) if out else None), rec, err


def text(obj):
    return [{"type": "text", "text": json.dumps(obj)}]


config()
fb, rec, err = call("mcp__tickets__search_records", {"query": "caller=Jane Example", "limit": 25},
                    text({"totalCount": 7663, "records": [{"number": "REQ-SECRET-ROW"}] * 25}))
ok(fb and fb.get("decision") == "block" and "looks unfiltered" in fb["reason"] and "7,663" in fb["reason"]
   and "at most 25" in fb["reason"] and "Retry once with a narrower query" in fb["reason"],
   "a 7,663-match result for a limit of 25 gets feedback to retry narrower", (fb, err))
ok(rec.get("filter_flag") and "7,663" in rec["filter_flag"] and rec.get("result_rows") == 25,
   "the log records the flag and the row count", rec)
log = LOG.read_text()
ok("REQ-SECRET-ROW" not in log and "Jane" not in json.dumps(fb), "no result rows in the log, no query in the feedback")

fb, rec, err = call("mcp__tickets__search_records", {"query": "number=REQ1", "limit": 25}, text({"total": 3, "records": [{}] * 3}))
ok(fb is None and not rec.get("filter_flag"), "a 3-match result is left alone", (fb, rec))

fb, rec, err = call("mcp__tickets__find_assets", {"class": "server", "max_results": 5}, text({"items": [{"n": i} for i in range(51)]}))
ok(fb and "51 rows for a limit of 5" in fb["reason"], "more rows than the limit is flagged", (fb, err))

fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=alpha", "limit": 1000}, text({"total": 412}), session="s2")
ok(fb is None, "a first 412-match query is fine", fb)
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=alpha", "limit": 1000, "offset": 412},
                    text({"total": 412}), session="s2")
ok(fb is None, "the next page of the same query isn't 'a different query'", fb)
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=beta", "limit": 1000}, text({"total": 413}), session="s2")
ok(fb and "same as a different query" in fb["reason"], "a different query with the same total is flagged", (fb, err))
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=gamma", "limit": 10},
                    text({"total": 9000}), session="s2")
ok(fb and "ignored the filter twice in this session: stop retrying" in fb["reason"],
   "the tool's second flag in a session says to stop retrying and report it", (fb, err))

fb, rec, err = call("mcp__tickets__get_record", {"id": "REQ1"}, text({"total": 90000}))
ok(fb is None and not rec.get("filter_flag"), "only search-type tools are checked", fb)
fb, rec, err = call("mcp__tickets__search_records", {"limit": 5}, {"isError": True, "content": text({"total": 90000})})
ok(fb is None, "an error result is left alone", fb)

config(filter_check={"total_min": 50000})
fb, rec, err = call("mcp__tickets__search_records", {"query": "x", "limit": 25}, text({"total": 7663}), session="s3")
ok(fb is None, "the threshold comes from connector-guard.json", fb)
config(filter_check={"off": True})
fb, rec, err = call("mcp__tickets__search_records", {"query": "y", "limit": 25}, text({"total": 99999}), session="s4")
ok(fb is None and not rec.get("filter_flag") and rec.get("result_total") == 99999, "'off' turns it off; the total is still logged", rec)

config()
with LOG.open("a") as f:
    f.write("not json\n{\"broken\": \n")
fb, rec, err = call("mcp__tickets__search_records", {"query": "z", "limit": 25}, text({"total": 8000}), session="s5")
ok(fb and "8,000" in fb["reason"] and not err, "a damaged log line doesn't stop the check", (fb, err))
out, err = g("post", {"session_id": "s5", "tool_name": "Read", "tool_response": {"total": 99999}})
ok(out == "", "a tool that isn't a connector is never checked", out)

shutil.rmtree(S, ignore_errors=True)
print(f"\nconnector-guard live filter tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
