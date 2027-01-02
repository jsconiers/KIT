#!/bin/bash
# The Windows runner, continued (see test_runps1.sh): the connector line, the weekly demand refresh, the end-of-day wrap, runs of
# your own, the dates, renewals, brief.d hooks, PPM Express pulse, and architecture digest sections, and the connection check's
# address and proxy.
#   bash tests/test_runps1_brief.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$HERE/tests/runps1_common.sh"

# ---- connector health line (morning only) -------------------------------------------------------
grep -q 'connector_health.py' "$HERE/platform/windows/morning/run.ps1" && grep -q 'CONNECTOR_CHECK' "$HERE/platform/windows/morning/run.ps1" \
  && ok "connectors: run.ps1 calls connector_health.py and honours CONNECTOR_CHECK" || bad "connector wiring"
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/morning/connector_health.py      # with what it loads, read from its own imports (1.9.9)
KC="$KIT/.install/shared/bin/kit-connect"
cat > "$KC" <<'KC'
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_KC_SLEEP", "0")))
assert sys.argv[1:] == ["test", "--json"], sys.argv
print(json.dumps({"read": False, "servers": [
    {"server": "tracker", "pass": True, "checks": []},
    {"server": "wiki", "pass": False, "checks": [{"check": "health", "pass": False, "detail": "Failed to connect"}]}]}))
KC
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; start=$(date +%s); run morning; EASY_C=$(( $(date +%s) - start ))      # with the connectors asked, and answering at once
grep -qF "Connectors: tracker PASS; wiki FAIL (health: Failed to connect)." "$S/claude-args.txt" \
  && ok "connectors: one PASS/FAIL line per server reaches the morning prompt" || bad "connector line"
printf 'OUTLOOK_CHECK="off"\nCONNECTOR_CHECK_TIMEOUT="2"\n' > "$M/config"
fresh; start=$(date +%s); FAKE_KC_SLEEP=20 run morning; took=$(( $(date +%s) - start ))
grep -qF "didn't finish in 2 s" "$S/claude-args.txt" && [ "$took" -lt $((EASY_C + 13)) ] && grep -q "start morning" "$LOG" \
  && ok "connectors: a hung kit-connect is stopped at the limit ($took s) and the run goes on" || bad "connector timeout ($took s, where a run whose connectors answered took $EASY_C)"
printf 'OUTLOOK_CHECK="off"\nCONNECTOR_CHECK="off"\n' > "$M/config"
fresh; run morning
! grep -q "Connector check" "$S/claude-args.txt" && ok "connectors: CONNECTOR_CHECK=off skips it" || bad "connector off"
rm -f "$KC" "$M/connector_health.py"

# ---- weekly demand refresh (DEMAND_REFRESH) -----------------------------------------------------
P="$HERE/platform/windows/morning/run.ps1" pwsh -NoProfile -Command '$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:P,[ref]$null,[ref]$e); exit $e.Count' \
  && ok "demands: run.ps1 parses" || bad "run.ps1 parse errors"
grep -q 'demand_refresh.py' "$HERE/platform/windows/morning/run.ps1" && grep -q '"DEMAND_REFRESH" "off"' "$HERE/platform/windows/morning/run.ps1" \
  && ok "demands: run.ps1 calls demand_refresh.py, off by default" || bad "demands wiring"
mkdir -p "$KIT/memory/context"
cp "$HERE/shared/morning/demand_refresh.py" "$HERE/shared/morning/prompt-demand-refresh.md" "$M/"
cp "$HERE/shared/bin/connector-guard" "$KIT/.install/shared/bin/"
printf '{"allowed_servers": ["tracker"], "allow_tools": ["mcp__tracker__get_demand", "mcp__tracker__create_demand"]}\n' \
  > "$KIT/memory/context/connector-guard.json"
ARGS="$S/claude-args.txt"
DCONF='OUTLOOK_CHECK="off"\nDEMAND_SERVER="tracker"\nDEMAND_REGISTER_DIR="~/library/demands"\n'
printf "$DCONF" > "$M/config"
fresh; run weekly
! grep -q "Demand refresh" "$ARGS" && ! grep -q "mcp__tracker" "$ARGS" && ok "demands: off by default" || bad "demands default off"
printf "${DCONF}DEMAND_REFRESH=\"on\"\n" > "$M/config"
fresh; run weekly
grep -q "Demand refresh (DEMAND_REFRESH is on)" "$ARGS" && grep -qxF "mcp__tracker__get_demand" "$ARGS" && grep -qxF "Agent" "$ARGS" \
  && grep -qxF "Edit(~/library/demands/**)" "$ARGS" && ! grep -q "create_demand" "$ARGS" \
  && ok "demands: on, the brief and only the read tools are added" || bad "demands on"
fresh; run morning
! grep -q "Demand refresh" "$ARGS" && ! grep -q "mcp__tracker" "$ARGS" && ok "demands: the morning run is unaffected" || bad "demands morning"
printf 'OUTLOOK_CHECK="off"\nDEMAND_REFRESH="on"\n' > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: DEMAND_SERVER isn't set" "$ARGS" && ! grep -q "mcp__" "$ARGS" && ok "demands: incomplete setup is skipped with a line" || bad "demands skip"
rm -f "$M/demand_refresh.py" "$M/prompt-demand-refresh.md" "$KIT/memory/context/connector-guard.json"

# ---- end-of-day wrap (eod): kit-wrap, no model call ------------------------------------------------
B="$KIT/.install/shared/bin"
cat > "$B/kit-wrap" <<'PY'
import os, pathlib, sys
if os.environ.get("FAKE_WRAP_FAIL"):
    sys.exit(2)
assert sys.argv[1:] == ["--write"], sys.argv
b = pathlib.Path(__file__).resolve().parents[3] / "briefs"
(b / "eod-text.txt").write_text("Kit wrap: 3 done\n", encoding="utf-8")
print("wrap written")
PY
cp "$HERE/shared/morning/prompt-eod.md" "$M/"
printf 'OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\n' > "$M/config"
fresh; run eod
grep -q "start eod (kit-wrap, no model)" "$LOG" && [ ! -f "$S/claude-args.txt" ] && grep -q "wrap written" "$LOG" \
  && ok "eod: kit-wrap writes the wrap, no model call" || bad "eod kit-wrap"
grep -q "== delivered" "$LOG" && [ -f "$KIT/.install/logs/$(date +%Y-%m-%d).eod.done" ] && ! grep -q "start morning" "$LOG" \
  && ok "eod: delivered, marked done, and no morning brief" || bad "eod delivered"
fresh; FAKE_WRAP_FAIL=1 run eod
grep -q "end-of-day wrap didn't finish (rc=2)" "$KIT/.install/logs/failure-eod.txt" 2>/dev/null && grep -q "the failure notice couldn't be sent, and is only in a file" "$LOG" \
  && ok "eod: a failed wrap sends a failure notice" || bad "eod failure"
printf 'OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nEOD="off"\n' > "$M/config"
fresh; run eod
! grep -q "start eod" "$LOG" 2>/dev/null && { [ -n "${OWN_RULES:-}" ] || grep -q "eod: nothing to do" "$LOG"; } && [ ! -f "$S/claude-args.txt" ] && ok "eod: EOD=off skips it, and says so (1.10)" || bad "eod off"
printf 'OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nEOD_MODEL="on"\n' > "$M/config"
fresh; run eod
EODLINE=$(grep -m1 -v '^\s*$' "$HERE/shared/morning/prompt-eod.md" | cut -c1-40)
grep -qF -- "$EODLINE" "$S/claude-args.txt" 2>/dev/null && grep -q "start eod" "$LOG" \
  && ok "eod: EOD_MODEL=on runs prompt-eod.md with Claude" || bad "eod model"
rm -f "$B/kit-wrap"

# ---- runs of your own (prompt-NAME.md, ALLOW_TOOLS_<NAME>) -----------------------------------------
mkdir -p "$KIT/.install/prompts"
echo "STANDUP PROMPT for {{OWNER}}" > "$KIT/.install/prompts/prompt-stand-up.md"
printf 'OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nOWNER_NAME="Robin"\nALLOW_TOOLS_STAND_UP="Bash(standup-tool:*)"\nALLOW_TOOLS="Bash(~/bin/kit-x:*)"\n' > "$M/config"
fresh; run stand-up
grep -q "STANDUP PROMPT for Robin" "$S/claude-args.txt" && grep -qxF "Bash(standup-tool:*)" "$S/claude-args.txt" \
  && grep -q "start stand-up" "$LOG" && ok "custom run: its prompt and ALLOW_TOOLS_<NAME>" || bad "custom run"
grep -qxF "Bash($S/home/bin/kit-x:*)" "$S/claude-args.txt" && grep -qxF "Bash(~/bin/kit-x:*)" "$S/claude-args.txt" \
  && ok "allowed tools: a ~/ Bash rule gets a full-path twin" || bad "~/ twin"
fresh; run nosuch
grep -q "start morning" "$LOG" && ! grep -q "STANDUP" "$S/claude-args.txt" && ok "an unknown mode is the morning brief" || bad "unknown mode"
fresh; run morning
! grep -qxF "Bash(standup-tool:*)" "$S/claude-args.txt" && ok "ALLOW_TOOLS_<NAME> stays with its run" || bad "mode tools leak"
rm -rf "$KIT/.install/prompts"

# ---- dates, renewals, brief.d hooks, PPM Express pulse, architecture digest ---------------------------
cp "$HERE/shared/bin/kit-briefprep" "$B/"        # the table of sections both platforms run from (1.9.0)
cp "$HERE/shared/kit_producers.py" "$HERE/shared/kit_pool.py" "$HERE/shared/kit_power.py" "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs,call,reuse,readtrace}.py "$HERE/shared/kit_audience.py" "$KIT/.install/shared/"
for t in kit-dates kit-expiry kit-ppmx kit-digest; do
  printf 'import sys\nprint("%s " + " ".join(sys.argv[1:]))\nprint("caf\\u00e9 line")\n' "$t" > "$B/$t"
done
echo '{}' > "$KIT/dates.json"; echo '{}' > "$KIT/expiry.json"
mkdir -p "$KIT/.install/brief.d"
printf 'import sys\nprint("Hook section")\nprint("mode " + sys.argv[1])\n' > "$KIT/.install/brief.d/good.py"
printf 'import sys\nprint("half")\nsys.exit(1)\n' > "$KIT/.install/brief.d/broken.py"
printf 'import sys\n' > "$KIT/.install/brief.d/quiet.py"
printf 'param($m)\nWrite-Output "PS section"\nWrite-Output "mode $m"\n' > "$KIT/.install/brief.d/pshook.ps1"
echo "notes" > "$KIT/.install/brief.d/README.txt"
DOW=$(date +%u); OTHER=$(( DOW % 7 + 1 ))
printf "OUTLOOK_CHECK=\"off\"\nCONNECTION_CHECK=\"off\"\nPPMX_PULSE=\"on\"\nPPMX_PULSE_DAY=\"$DOW\"\nARCH_DIGEST=\"on\"\nARCH_DIGEST_WHEN=\"every-run\"\n" > "$M/config"
fresh; run morning
grep -qx "kit-dates brief --queue" "$KIT/briefs/dates.txt" 2>/dev/null && grep -qx "kit-expiry brief --queue" "$KIT/briefs/renewals.txt" 2>/dev/null \
  && ok "dates and renewals: written before the morning brief, with --queue" || bad "dates/renewals morning"
grep -qx "café line" "$KIT/briefs/dates.txt" 2>/dev/null && ok "dates: the tool's UTF-8 output stays UTF-8" || bad "dates utf-8"
[ ! -f "$KIT/briefs/renewals-missing.txt" ] && ok "renewals: no missing list in the morning" || bad "missing in morning"
grep -qx "mode morning" "$KIT/briefs/extra-good.py.txt" 2>/dev/null && grep -qx "mode morning" "$KIT/briefs/extra-pshook.ps1.txt" 2>/dev/null \
  && ok "brief.d: .py and .ps1 hooks write their sections" || bad "hooks"
[ ! -f "$KIT/briefs/extra-broken.py.txt" ] && [ ! -f "$KIT/briefs/extra-quiet.py.txt" ] && [ ! -f "$KIT/briefs/extra-README.txt.txt" ] \
  && ok "brief.d: failing, silent, and non-program hooks leave nothing" || bad "hook cleanup"
T="$KIT/briefs/sections-morning.tsv"
TAB=$(printf '\t')                     # a literal tab: macOS's grep has no -P
grep -q "^good\.py${TAB}ok${TAB}" "$T" && grep -q "^broken\.py${TAB}failed${TAB}exit 1\$" "$T" \
  && grep -q "^quiet\.py${TAB}empty${TAB}" "$T" \
  && grep -q "^pshook\.ps1${TAB}ok${TAB}" "$T" && grep -q "^README\.txt${TAB}off${TAB}" "$T" \
  && ok "1.8.29: each hook's outcome is recorded (ok, failed, empty, off)" || { bad "hook outcomes"; cat "$T"; }
grep -qx "kit-ppmx pulse --brief --save" "$KIT/briefs/extra-ppmx-pulse.txt" 2>/dev/null && ok "ppmx pulse: on its day, in the morning brief" || bad "pulse"
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: not in the morning brief" || bad "digest in morning"
touch "$KIT/.install/platform/windows/morning/test-run" 2>/dev/null || { mkdir -p "$KIT/.install/platform/windows/morning"; touch "$KIT/.install/platform/windows/morning/test-run"; }
fresh; run morning
grep -qx "kit-dates brief" "$KIT/briefs/dates.txt" 2>/dev/null && ok "dates: a test run adds no to-dos (no --queue)" || bad "test run --queue"
fresh; run weekly
grep -qx "kit-expiry missing" "$KIT/briefs/renewals-missing.txt" 2>/dev/null && grep -qx "kit-dates brief" "$KIT/briefs/dates.txt" 2>/dev/null \
  && ok "weekly: dates, renewals, and the missing renewals list" || bad "weekly dates"
grep -qx "kit-digest --write --month last --brief" "$KIT/briefs/extra-arch-digest.txt" 2>/dev/null && [ ! -f "$KIT/briefs/extra-ppmx-pulse.txt" ] \
  && ok "digest: in the weekly review (ARCH_DIGEST on); no pulse there" || bad "digest weekly"
printf "OUTLOOK_CHECK=\"off\"\nCONNECTION_CHECK=\"off\"\nPPMX_PULSE=\"on\"\nPPMX_PULSE_DAY=\"$OTHER\"\n" > "$M/config"
fresh; run morning
[ ! -f "$KIT/briefs/extra-ppmx-pulse.txt" ] && ok "ppmx pulse: not on other days" || bad "pulse other day"
fresh; run weekly
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: off by default" || bad "digest default"
rm -rf "$KIT/.install/brief.d" "$KIT/dates.json" "$KIT/expiry.json"
for t in kit-dates kit-expiry kit-ppmx kit-digest kit-briefprep; do rm -f "$B/$t"; done

# ---- connection check: ANTHROPIC_BASE_URL, proxies -----------------------------------------------------
printf 'OUTLOOK_CHECK="off"\nCONNECTION_WAIT="0"\n' > "$M/config"
fresh; : > "$S/hits"; ANTHROPIC_BASE_URL="http://127.0.0.1:$PORT/gw" run worklist
grep -q "/gw" "$S/hits" && grep -q "start worklist" "$LOG" && [ -f "$S/claude-args.txt" ] \
  && ok "connection: probes ANTHROPIC_BASE_URL and goes ahead" || bad "connection base url"
fresh; ANTHROPIC_BASE_URL="http://127.0.0.1:1" run worklist
grep -q "no internet connection after 0s (http://127.0.0.1:1)" "$LOG" && [ ! -f "$S/claude-args.txt" ] \
  && ok "connection: an unreachable ANTHROPIC_BASE_URL skips the model run" || bad "connection unreachable"
printf 'OUTLOOK_CHECK="off"\nCONNECTION_WAIT="0"\nCONNECTION_URL="http://kit-probe.invalid/ping"\n' > "$M/config"
fresh; : > "$S/hits"; HTTPS_PROXY="http://127.0.0.1:$PORT" run worklist
grep -q "kit-probe.invalid/ping" "$S/hits" && [ -f "$S/claude-args.txt" ] \
  && ok "connection: goes through HTTPS_PROXY (CONNECTION_URL wins over the default)" || bad "connection proxy"
# Whether the probe goes round the proxy for a host NO_PROXY names is one function's answer, so it's asked of the function, with no
# network at all. Until 1.9.9 the probe was let go round it and look kit-probe.invalid up: the one thing this test asked of the network.
PP=$(RUNPS1="$HERE/platform/windows/morning/run.ps1" HTTPS_PROXY="http://proxy.example.test:8080" NO_PROXY="localhost,.invalid" pwsh -NoProfile -Command '
  $src = Get-Content -Raw $env:RUNPS1
  $m = [regex]::Match($src, "(?s)function Get-ProbeProxy.*?\n}\r?\n")
  Invoke-Expression $m.Value
  "[" + (Get-ProbeProxy "http://kit-probe.invalid/ping") + "][" + (Get-ProbeProxy "http://other.example.test/ping") + "]"' 2>/dev/null)
[ "$PP" = "[][http://proxy.example.test:8080]" ] && ok "connection: NO_PROXY bypasses the proxy for its hosts" || bad "connection no_proxy ($PP)"

echo "run.ps1 tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
