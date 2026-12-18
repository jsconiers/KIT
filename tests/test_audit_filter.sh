#!/bin/bash
# Tests kit-audit's filter check: a search whose result total is far above its limit, or the same
# total for different queries, is a warning; a small total isn't; a log with no totals is "not
# checkable". Uses a synthetic audit log in a throwaway folder; touches nothing in ~/Claude/Agents/kit.
#   bash tests/test_audit_filter.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AUDIT="$HERE/shared/bin/kit-audit"
S="$(mktemp -d)"; trap 'rm -rf "$S"' EXIT
pass=0; fail=0
ok()   { pass=$((pass+1)); echo "ok   $1"; }
bad()  { fail=$((fail+1)); echo "FAIL $1"; }

mkdir -p "$S/kit/memory/context" "$S/kit/agents" "$S/audit" "$S/out"
printf '{"audit_dir": "%s", "allowed_servers": ["tickets"]}\n' "$S/audit" > "$S/kit/memory/context/connector-guard.json"
export KIT_CONNECTOR_GUARD_CONFIG="$S/kit/memory/context/connector-guard.json"
NOW="2026-10-20T15:00:00+00:00"
LOG="$S/audit/connectors-2026-10.jsonl"

# fixture <name>: writes the audit log for one case. Each call is a pre record (with its input) and
# a post record; T is the minute past 14:00.
fixture() {
  python3 - "$LOG" "$1" <<'EOF'
import json, sys
path, case = sys.argv[1], sys.argv[2]
calls = {
  "big":     [("search_records", {"query": "caller=Jane Example", "limit": 25}, {"result_total": 7663})],
  "small":   [("search_records", {"query": "number=REQ1", "limit": 25}, {"result_total": 3})],
  "nototal": [("search_records", {"query": "number=REQ1", "limit": 25}, {})],
  "same":    [("search_records", {"query": "group=alpha", "limit": 500}, {"result_total": 4120}),
              ("search_records", {"query": "group=beta", "limit": 500}, {"result_total": 4130})],
  "smallsame": [("search_records", {"query": "group=alpha", "limit": 500}, {"result_total": 412}),
              ("search_records", {"query": "group=beta", "limit": 500}, {"result_total": 413})],
  "overlap": [("search_records", {"query": "stateINopen", "limit": 500}, {"result_total": 3000}),
              ("search_records", {"query": "stateINopen^ORstateINpending", "limit": 500},
               {"result_total": 3030})],
  "baseline": [("search_records", {"table": "assets", "limit": 1}, {"result_total": 10000}),
              ("search_records", {"table": "assets", "query": "stateINopen", "limit": 300},
               {"result_total": 300}),
              ("search_records", {"table": "assets", "query": "nameSTARTSWITHzz", "limit": 300},
               {"result_total": 10000})],
  "tables":  [("search_records", {"table": "projects", "query": "state=open", "limit": 5000}, {"result_total": 4120}),
              ("search_records", {"table": "assets", "query": "os=linux", "limit": 5000}, {"result_total": 4130})],
  "runs":    [("search_records", {"query": "group=alpha", "limit": 500, "_run": "a1"}, {"result_total": 4120}),
              ("search_records", {"query": "group=beta", "limit": 500, "_run": "a2"}, {"result_total": 4130})],
  "paged":   [("search_records", {"query": "group=alpha", "limit": 200, "offset": 0}, {"result_total": 412}),
              ("search_records", {"query": "group=alpha", "limit": 200, "offset": 200}, {"result_total": 412})],
  "getone":  [("get_record", {"id": "REQ1"}, {"result_total": 9000})],
}[case]
with open(path, "w") as f:
    for i, (tool, inp, post) in enumerate(calls):
        base = {"agent": "gateway", "session": "s1", "tool": f"mcp__tickets__{tool}", "tool_use_id": f"t{i}"}
        if "_run" in inp:                         # a subagent's own run: Claude Code's agent_id
            inp = dict(inp)
            base["agent_id"] = inp.pop("_run")
        f.write(json.dumps(dict(base, time=f"2026-10-20T14:{i:02d}:00+00:00", event="pre", decision="allow",
                                reason="read-only", input=inp)) + "\n")
        f.write(json.dumps(dict(base, time=f"2026-10-20T14:{i:02d}:05+00:00", event="post", result_bytes=900,
                                is_error=False, **post)) + "\n")
    f.write(json.dumps({"time": "2026-10-20T14:30:00+00:00", "event": "stop", "agent": "gateway", "session": "s1"}) + "\n")
EOF
}
audit() { rm -f "$S/out/"*; python3 "$AUDIT" --daily --log-dir "$S/audit" --kit-dir "$S/kit" --out-dir "$S/out" --now "$NOW" > "$S/out.txt" 2>&1; }
check() {  # check <python assertion over st (status) and txt (audit.txt)>
  python3 - "$S/out/audit-status.json" "$S/out/audit.txt" "$1" <<'EOF'
import json, sys
st = json.load(open(sys.argv[1])); txt = open(sys.argv[2]).read()
ff = [f for f in st["findings"] if f["check"] == "filter-ignored"]
assert eval(sys.argv[3]), (ff, st["notes"])
EOF
}

fixture big; audit
check 'len(ff) == 1 and ff[0]["severity"] == "warning" and "total 7,663, limit 25" in ff[0]["detail"]' \
  && ok "7,663-total search with limit 25 is a warning, with the total and limit" || bad "big total"
check '"mcp__tickets__search_records at" in ff[0]["detail"] and "WARNING: Searches that may have ignored their filter" in txt' \
  && ok "warning names the tool and time, and reaches audit.txt" || bad "tool and time"
check '"Jane" not in json.dumps(st) and "caller=" not in txt' \
  && ok "the query values never appear in the output" || bad "query leaked"

fixture small; audit
check 'not ff' && ok "3-total search is no warning" || bad "small total"

fixture nototal; audit
check 'not ff and any("not checkable" in n for n in st["notes"]) and "not checkable" in txt' \
  && ok "no totals in the log: says 'not checkable'" || bad "not checkable"

fixture same; audit
check 'len(ff) == 1 and ff[0]["count"] == 2 and "same total as a different query" in ff[0]["detail"]' \
  && ok "near-identical totals for different queries are a warning" || bad "same totals"

fixture smallsame; audit
check 'not ff' && ok "near-identical small totals (under 1,000) are no warning" || bad "small same totals"

fixture overlap; audit
check 'not ff' && ok "overlapping filters (one OR-wider than the other) with near totals are no warning" || bad "overlap"

fixture baseline; audit
check 'len(ff) == 1 and ff[0]["count"] == 1 and "as many as the whole table, 10,000" in ff[0]["detail"] and "total 10,000, limit 300" in ff[0]["detail"]' \
  && ok "with the table's size known: 300 of 10,000 is fine, 10,000 for a filter is a warning" || bad "baseline"

fixture tables; audit
check 'not ff' && ok "near totals from different tables are no warning" || bad "tables"

fixture runs; audit
check 'not ff' && ok "near totals in two different agent runs are no warning" || bad "runs"

fixture paged; audit
check 'not ff' && ok "pages of one query with the same total are no warning" || bad "paged flagged"

fixture getone; audit
check 'not ff' && ok "only search-type calls are checked" || bad "get flagged"

printf -- '- `filter_total_min: 10000`\n' > "$S/kit/memory/context/audit.md"
fixture big; audit
check 'not ff' && ok "threshold is configurable in audit.md" || bad "threshold"

echo "kit-audit filter tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
