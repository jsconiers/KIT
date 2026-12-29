#!/usr/bin/env python3
"""Tests for connector-guard's live filter check (1.8.32; 1.8.35): a search whose result shows its filter was ignored
(a total as big as the whole table once its size is known; else a total far above its limit, or the same total
as a different query to the same table in the same agent run whose filter has nothing in common with it; or
more rows than its limit) gets feedback telling the agent to retry once with a narrower query; a second flag for
the tool in the agent run says to stop and report it. Logged as filter_flag, with counts only. Small totals, paged calls,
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


def call(tool, inp, resp, session="s1", agent_id=None):
    """A pre and a post for one call; the post's output (the feedback, if any) and its log record."""
    N[0] += 1
    tid = f"toolu_{N[0]}"
    base = {"session_id": session, "tool_name": tool, "tool_use_id": tid}
    if agent_id:                        # a subagent's own run, as Claude Code marks it
        base["agent_id"] = agent_id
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
ok("REQ-SECRET-ROW" not in log and "Jane" not in json.dumps(fb), "no result rows in the log; the feedback doesn't repeat the query")

fb, rec, err = call("mcp__tickets__search_records", {"query": "number=REQ1", "limit": 25}, text({"total": 3, "records": [{}] * 3}))
ok(fb is None and not rec.get("filter_flag"), "a 3-match result is left alone", (fb, rec))

fb, rec, err = call("mcp__tickets__find_assets", {"class": "server", "max_results": 5}, text({"items": [{"n": i} for i in range(51)]}))
ok(fb and "51 rows for a limit of 5" in fb["reason"], "more rows than the limit is flagged", (fb, err))

fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=alpha", "limit": 5000},
                    text({"total": 4120}), session="s2")
ok(fb is None, "a first 4,120-match query is fine", fb)
alpha_ids = {rec["tool_use_id"]}
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=alpha", "limit": 5000, "offset": 4120},
                    text({"total": 4120}), session="s2")
ok(fb is None, "the next page of the same query isn't 'a different query'", fb)
alpha_ids.add(rec["tool_use_id"])
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=beta", "limit": 5000},
                    text({"total": 4130}), session="s2")
ok(fb and "same as a different query" in fb["reason"] and "no condition in common" in fb["reason"],
   "a different query, with no condition in common, and the same total is flagged", (fb, err))
ok(fb and '(that call\'s filter: {"query": "assignment_group=alpha"})' in fb["reason"] and "(4,120 matches)" in fb["reason"]
   and rec.get("filter_match", {}).get("tool_use_id") in alpha_ids and "alpha" not in json.dumps(rec),
   "the flag names the earlier call it matched: its time and filter for the agent, its id in the log (no query)",
   (fb, rec))
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=gamma", "limit": 10},
                    text({"total": 9000}), session="s2")
ok(fb and "ignored the filter twice in this agent run: stop retrying" in fb["reason"],
   "the tool's second flag in an agent run says to stop retrying and report it", (fb, err))
fb, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=delta", "limit": 5000},
                    text({"total": 412}), session="s2b")
fb2, rec, err = call("mcp__tickets__search_records", {"query": "assignment_group=omega", "limit": 5000},
                     text({"total": 413}), session="s2b")
ok(fb is None and fb2 is None, "near totals under 1,000 (same_min) are left alone: too small to be a whole table",
   (fb, fb2))

# 1.8.35: the case a live check found. The table's whole size, once known, decides; overlapping filters
# are related; each agent run keeps its own history.
SV = "mcp__tickets__search_records"
fb, rec, err = call(SV, {"table": "assets", "limit": 1}, text({"total": 10000}), session="w1")
ok(fb is None and rec.get("result_total") == 10000,
   "a call with no filter isn't checked: it's how the table's size (10,000) is learned", (fb, rec))
fb, rec, err = call(SV, {"table": "assets", "query": "stateINopen", "limit": 300}, text({"total": 300}),
                    session="w1")
fb2, rec2, err = call(SV, {"table": "assets", "query": "stateINopen^ORstateINpending", "limit": 300},
                      text({"total": 303}), session="w1")
ok(fb is None and fb2 is None, "300, then 303 for an OR-wider filter: both plainly filtered against 10,000", (fb, fb2))
fb, rec, err = call(SV, {"table": "assets", "query": "nameSTARTSWITHzz", "limit": 300}, text({"total": 10000}),
                    session="w1")
ok(fb and "as many as the whole assets table (10,000 with no filter at " in fb["reason"]
   and "Retry once with a narrower query" in fb["reason"], "a filtered query that gets the whole table is flagged",
   (fb, err))
fb, rec, err = call(SV, {"table": "assets", "query": "x=1", "limit": 300}, text({"total": 10001}), session="w1")
ok(fb and "stop retrying" in fb["reason"], "a second whole-table answer in the run: stop retrying", fb)
g("stop", {"session_id": "w1"})
fb, rec, err = call(SV, {"table": "assets", "query": "stateINopen^ORstateINpending", "limit": 300},
                    text({"total": 303}), session="w1")
ok(fb is None, "a fresh run in the same session: 303 again is fine", fb)
fb, rec, err = call(SV, {"table": "assets", "query": "y=2", "limit": 300}, text({"total": 10000}), session="w1")
ok(fb and "Retry once" in fb["reason"] and "stop retrying" not in fb["reason"],
   "a fresh run doesn't inherit the earlier run's flags: retry once, not stop", fb)

fb, rec, err = call(SV, {"query": "stateINopen", "limit": 5000}, text({"total": 3000}), "w2", "A1")
fb2, rec, err = call(SV, {"query": "stateINopen^ORstateINpending", "limit": 5000}, text({"total": 3030}),
                     "w2", "A1")
ok(fb is None and fb2 is None, "no table size known: 3,000 and 3,030 for overlapping filters aren't look-alikes",
   (fb, fb2))
fb, rec, err = call(SV, {"query": "state is open", "limit": 5000}, text({"total": 3000}), "w2", "A2")
fb2, rec, err = call(SV, {"query": "state is open or pending", "limit": 5000}, text({"total": 3030}), "w2", "A2")
ok(fb is None and fb2 is None, "the same in words: one query's words all among the other's", (fb, fb2))
fb, rec, err = call(SV, {"table": "projects", "query": "state=open", "limit": 5000}, text({"total": 4120}), "w2", "A3")
fb2, rec, err = call(SV, {"table": "hosts", "query": "os=linux", "limit": 5000}, text({"total": 4130}), "w2", "A3")
ok(fb is None and fb2 is None, "near totals from different tables of one tool aren't compared", (fb, fb2))
fb, rec, err = call(SV, {"table": "hosts", "query": "os=aix", "limit": 5000}, text({"total": 4125}), "w2", "A4")
ok(fb is None, "a fresh helper agent in the same session starts clean (agent_id)", fb)
fb, rec, err = call(SV, {"table": "hosts", "query": "os=hpux", "limit": 5000}, text({"total": 4128}), "w2", "A3")
ok(fb and "same as a different query" in fb["reason"] and rec.get("agent_id") == "A3",
   "within one helper's run, a different filter with the same total is still flagged", (fb, rec))
with open(LOG, "a", encoding="utf-8") as f:
    f.write(json.dumps({"event": "stop", "session": "w2", "agent_id": "A3", "agent": "gateway"}) + "\n")
fb, rec, err = call(SV, {"table": "hosts", "query": "os=solaris", "limit": 5000}, text({"total": 4127}), "w2", "A3")
ok(fb and "same as a different query" in fb["reason"], "a helper resumed under its own id after a stop keeps its earlier queries", fb)

fb, rec, err = call("mcp__tickets__get_record", {"id": "REQ1"}, text({"total": 90000}))
ok(fb is None and not rec.get("filter_flag"), "only search-type tools are checked", fb)
fb, rec, err = call("mcp__tickets__search_records", {"limit": 5}, {"isError": True, "content": text({"total": 90000})})
ok(fb is None, "an error result is left alone (and its count is no table's size)", fb)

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
