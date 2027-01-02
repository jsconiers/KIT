#!/bin/bash
# Tests the Windows runner (platform/windows/morning/run.ps1) under PowerShell 7 (pwsh) on this machine: the model hook
# (models.env), per-run time limits, the one-run-at-a-time lock (skipped and reported, never run alongside), the permission lists
# (kit_permissions.py), the kit-pause kill switch, the kit-cost budget guard, cost recording from JSON output, and the retry. The
# brief's own parts are in test_runps1_brief.sh, and the tasks, preflight and replay in test_runps1_replay.sh (1.10.1: one test of
# twenty minutes on GitHub's slowest way of running it; now three that run side by side). It uses a fake Kit and a fake claude in a
# throwaway folder. This exercises the script's logic, not Windows itself: Task Scheduler, NTFS, and the py launcher are still
# untested on a real Windows machine. Skips (passes) when pwsh or python isn't installed.
#   bash tests/test_runps1.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$HERE/tests/runps1_common.sh"

# ---- JSON output, cost recording, model hook --------------------------------------------------
printf 'DELIVERY="local"\n' > "$M/config"
fresh; run morning
grep -qx -- "json" "$S/claude-args.txt" && ok "asks claude for JSON output" || bad "json flag"
[ -s "$S/hits" ] && ok "connection check: the runs probe the local stand-in, not the internet" || bad "stand-in not probed"
grep -qx -- "--model" "$S/claude-args.txt" && bad "no models.env: no --model" || ok "no models.env: no --model flag"
[ -f "$LEDGER" ] && grep -q '"model": "claude-sonnet-5-5"' "$LEDGER" && ok "cost reaches the ledger, with the model" || bad "ledger"
grep -q "^done$" "$LOG" && grep -q "a warning on stderr" "$LOG" && ok "result text and stderr both reach the log" || bad "log text"
printf 'MODEL_MORNING=sonnet\n' > "$M/models.env"
# How long a run takes here with nothing in its way: EASY_M a morning run, EASY_W a worklist one. The limits below that say "at once"
# are counted from these, so a slow computer, or one where every call is being listened to, doesn't read as a run that waited
# (1.9.9: in GitHub's run with the network taken away a run of run.ps1 took 12 to 18 s, and three limits written for a quick one
# failed there).
fresh; start=$(date +%s); run morning; EASY_M=$(( $(date +%s) - start ))
grep -A1 -x -- "--model" "$S/claude-args.txt" | grep -qx sonnet && ok "models.env: morning gets --model sonnet" || bad "models.env"
rm -f "$M/models.env"

# ---- worklist mode -----------------------------------------------------------------------------
fresh; start=$(date +%s); run worklist; EASY_W=$(( $(date +%s) - start ))
grep -q "start worklist" "$LOG" && ok "worklist mode runs" || bad "worklist mode"

# ---- time limit ----------------------------------------------------------------------------------
printf 'DELIVERY="local"\nRUN_TIMEOUT_WORKLIST="3"\n' > "$M/config"
fresh; FAKE_SLEEP=8 run worklist
grep -q "worklist run hit its time limit" "$LOG" && ok "timeout: stopped at RUN_TIMEOUT_WORKLIST, logged" || bad "timeout log"
grep -q "limit and stopped before writing anything" "$KIT/.install/logs/failure-worklist.txt" 2>/dev/null \
  && ok "timeout: failure notice says it hit the limit" || bad "timeout notice"
pgrep -f "$S/bin/claude.*kit-worklist-" >/dev/null && bad "timeout: claude process still running" || ok "timeout: the claude process was stopped (found by run id)"
sleep 7
[ ! -f "$KIT/briefs/worklist-text.txt" ] && ok "timeout: no late text from the stopped run" || bad "timeout: late text"
! grep -q "== delivered" "$LOG" && ok "timeout: nothing delivered as if it succeeded" || bad "timeout delivered"

# ---- kill switch ---------------------------------------------------------------------------------
printf 'DELIVERY="local"\n' > "$M/config"
echo "testing" > "$KIT/.install/PAUSED"
fresh; run morning
grep -q "run skipped: Kit is paused (testing)" "$LOG" && [ ! -f "$S/claude-args.txt" ] && ok "kit-pause: run skipped, claude not called" || bad "pause"
rm -f "$KIT/.install/PAUSED"

# ---- budget guard ----------------------------------------------------------------------------------
echo "{\"date\":\"$(date +%Y-%m)-01T08:00:00\",\"mode\":\"morning\",\"cost_usd\":96}" > "$LEDGER"
printf 'DELIVERY="local"\nCOST_BUDGET_MONTHLY="100"\n' > "$M/config"
fresh; run worklist
grep -q "worklist run skipped:" "$LOG" && [ ! -f "$S/claude-args.txt" ] && ok "budget: worklist skips at the stop level" || bad "budget skip"
fresh; run morning
grep -q "Budget:" "$S/claude-args.txt" && ok "budget: morning runs with the budget line" || bad "budget morning"
rm -f "$LEDGER"; printf 'DELIVERY="local"\nRUN_LOCK_WAIT="15"\n' > "$M/config"

# ---- permission lists (kit_permissions.py) -------------------------------------------------------
printf 'DELIVERY="local"\nBLOCK_TOOLS="mcp__broker__place_order mcp__broker__cancel_order"\nUNATTENDED_PROTECT="Bash(kit-preach *);money"\n' > "$M/config"
fresh; run morning
deny | grep -qxF "Edit(~/Claude/Agents/kit/memory/**)" && deny | grep -qxF "Edit(~/Claude/Agents/kit/.install/**)" \
  && deny | grep -qxF "Edit(~/.claude/**)" && ok "deny list: Kit's memory, code, and Claude Code's settings" || { bad "deny list"; deny | head -5; }
own | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" && ! deny | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" \
  && deny | grep -qxF "Edit(~/Claude/Agents/kit/QUEUE.md)" && ok "morning: STATUS.md in its own list, QUEUE.md denied" || bad "STATUS and QUEUE"
own | grep -qxF "Edit(~/Claude/Agents/kit/briefs/**)" && own | grep -qF "kit-queue hygiene:*" \
  && ok "its own list: briefs/ (as ~/) and the queue hygiene report" || bad "own list"
deny | grep -qxF "mcp__broker__place_order" && deny | grep -qxF "Bash(kit-preach *)" && deny | grep -qxF "Edit(~/Claude/Agents/kit/money/**)" \
  && ok "BLOCK_TOOLS and UNATTENDED_PROTECT reach the deny list" || bad "BLOCK_TOOLS or UNATTENDED_PROTECT"
fresh; run worklist
deny | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" && ok "worklist: STATUS.md is denied" || bad "worklist STATUS"
mv "$KIT/.install/shared/kit_permissions.py" "$S/kit_permissions.saved"
fresh; run worklist
[ ! -f "$ARGS" ] && grep -q "worklist run skipped: its permission list couldn't be built" "$LOG" \
  && grep -q "never runs without one" "$KIT/.install/logs/failure-worklist.txt" 2>/dev/null \
  && [ ! -d "$KIT/.install/logs/.run.lock" ] && ok "no permission list: the run doesn't start, and the lock is released" \
  || bad "fail closed"
mv "$S/kit_permissions.saved" "$KIT/.install/shared/kit_permissions.py"
printf 'DELIVERY="local"\nRUN_LOCK_WAIT="15"\n' > "$M/config"

# ---- lock ------------------------------------------------------------------------------------------
mkdir -p "$KIT/.install/logs/.run.lock"; sleep 200 & HOLDER=$!; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"
echo weekly > "$KIT/.install/logs/.run.lock/mode"
fresh; start=$(date +%s); run worklist; took=$(( $(date +%s) - start ))
grep -q "waiting for another run (weekly) to finish" "$LOG" && ok "lock: waits while another run holds it, and names it" || bad "lock wait"
[ ! -f "$ARGS" ] && [ "$took" -ge 15 ] && grep -q "worklist run skipped: another run (weekly) was still going after" "$LOG" \
  && ok "lock: after RUN_LOCK_WAIT ($took s) it's skipped, never run alongside" || bad "lock skip ($took s)"
grep -q "Kit never runs two at once" "$KIT/.install/logs/skipped-worklist.txt" 2>/dev/null && grep -q "skip notice couldn't be sent, and is only in a file" "$LOG" \
  && [ ! -f "$KIT/.install/logs/$(date +%Y-%m-%d).worklist.done" ] \
  && ok "lock: the skip is noticed, and no done marker, so it can run again" || bad "skip notice or done marker"
[ "$(cat "$KIT/.install/logs/.run.lock/pid" 2>/dev/null)" = "$HOLDER" ] \
  && ok "lock: a skipped run leaves the other run's lock alone" || bad "lock taken over or removed"
# Runs that share nothing go together (1.9.3).
echo "brief calendar" > "$KIT/.install/logs/.run.lock/shares"; mkdir -p "$KIT/.install/prompts"
echo "MY OWN RUN for {{OWNER}}" > "$KIT/.install/prompts/prompt-mine.md"; echo "mine: essays" > "$KIT/.install/run-shares"
fresh; run mine
[ -f "$ARGS" ] && ! grep -q "waiting for another run" "$LOG" && [ "$(cat "$KIT/.install/logs/.run.lock/pid")" = "$HOLDER" ] \
  && [ ! -e "$KIT/.install/logs/.run.lock.mine" ] && ok "lock: a run that shares nothing with the one going runs beside it, and lets go of its own" || bad "side by side"
rm -rf "$KIT/.install/prompts" "$KIT/.install/run-shares" "$KIT/.install/logs/.run.lock/shares"
date +%s | awk '{print $1 - 20000}' > "$KIT/.install/logs/.run.lock/started"
fresh; start=$(date +%s); run worklist; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_W + 10)) ] && [ -f "$ARGS" ] && ! grep -q "waiting for another run" "$LOG" \
  && ok "lock: one older than RUN_LOCK_STALE is cleared at once, even with a live process id" || bad "stale by age ($took s, where a run with nothing in its way took $EASY_W)"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""
mkdir -p "$KIT/.install/logs/.run.lock"; echo 999999 > "$KIT/.install/logs/.run.lock/pid"
fresh; start=$(date +%s); run morning; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_M + 10)) ] && ! grep -q "waiting for another run" "$LOG" && ok "lock: a dead run's lock is cleared at once" || bad "stale lock ($took s, where a run with nothing in its way took $EASY_M)"
[ ! -d "$KIT/.install/logs/.run.lock" ] && ok "lock: released when the run ends" || bad "lock not released"

# A second morning run started while the first is going (1.8.26): it clears no texts before it has the lock, and once
# it has it, it sees the first one finished and does nothing. Before, it deleted the first run's text as it started.
printf 'DELIVERY="local"\nRUN_LOCK_WAIT="60"\n' > "$M/config"
fresh; rm -f "$S/calls" "$KIT/.install/logs/failure-morning.txt"
(FAKE_TEXT_EARLY=1 FAKE_SLEEP=8 FAKE_EXEC="echo x >> '$S/calls'; echo 'NO TEXT' > '$KIT/briefs/latest-text.txt'" \
  USERPROFILE="$S/home" KIT_DIR="$KIT" PATH="$S/bin:$PATH" \
  pwsh -NoProfile -File "$HERE/platform/windows/morning/run.ps1" morning >/dev/null 2>&1 &)
sleep 4
FAKE_TEXT_EARLY=1 FAKE_EXEC="echo x >> '$S/calls'; echo 'NO TEXT' > '$KIT/briefs/latest-text.txt'" run morning
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do [ -d "$KIT/.install/logs/.run.lock" ] || break; sleep 1; done
grep -q "NO TEXT" "$LOG" && [ ! -f "$KIT/.install/logs/failure-morning.txt" ] \
  && ok "a second morning run leaves the first one's text alone while it waits" || bad "the first run lost its text"
grep -q "another morning run finished while this one waited for the lock; nothing to do" "$LOG" \
  && [ "$(wc -l < "$S/calls" 2>/dev/null | tr -d ' ')" = "1" ] && [ ! -d "$KIT/.install/logs/.run.lock" ] \
  && ok "once it has the lock it sees the first one finished, runs nothing, and lets the lock go" \
  || bad "the second run ran again ($(wc -l < "$S/calls" 2>/dev/null) model calls)"
printf 'DELIVERY="local"\nRUN_LOCK_WAIT="15"\n' > "$M/config"

# A delivery where one side went and the other didn't (deliver.py exit 3, 1.8.26): the run is done, and the text and
# its receipt are kept for kit-replay --resend, with no file fallback for the whole text.
cat > "$KIT/.install/shared/deliver.py" <<'PYEOF'
import json, sys
a = sys.argv
r = a[a.index("--receipt") + 1] if "--receipt" in a else None
if r:
    open(r, "w").write(json.dumps({"sides": {"work": {"state": "sent"}, "personal": {"state": "failed"}}}))
sys.exit(3)
PYEOF
fresh; rm -f "$KIT/briefs/unsent-morning"*; run morning
[ -f "$KIT/.install/logs/$(date +%Y-%m-%d).done" ] && grep -q "delivered in part" "$LOG" \
  && ok "delivered in part: the run is done, so the side that went never goes twice" || bad "part delivery not done"
[ -s "$KIT/briefs/unsent-morning.txt" ] && grep -q '"personal": {"state": "failed"}' "$KIT/briefs/unsent-morning.receipt.json" 2>/dev/null \
  && ok "and the text is kept with its receipt for kit-replay --resend" || bad "part delivery: nothing kept"
rm -f "$KIT/.install/shared/deliver.py" "$KIT/briefs/unsent-morning"*

# The guard (1.8.5): taking, clearing, and releasing the lock happen with .run.lock.guard held open alone.
L="$KIT/.install/logs/.run.lock"; G="$KIT/.install/logs/.run.lock.guard"
rm -rf "$L"
fresh; FAKE_EXEC="cat '$L/token' > '$S/token-seen'; echo someone-else > '$L/token'" run worklist
[ -s "$S/token-seen" ] && [ "$(cat "$L/token" 2>/dev/null)" = "someone-else" ] && [ -f "$G" ] \
  && ok "lock: a run's lock carries its token, and a lock taken over mid-run is left when it ends" || bad "foreign lock released"
rm -rf "$L" "$S/token-seen"
# Two runs clearing the same stale lock: the test holds the guard (flock, as .NET does for FileShare.None) while the
# lock is stale, then swaps in a live run's lock before letting go.
printf 'DELIVERY="local"\nRUN_LOCK_WAIT="0"\n' > "$M/config"
mkdir -p "$L"; echo 999999 > "$L/pid"; echo dead > "$L/token"; echo weekly > "$L/mode"
rm -f "$G.held"
python3 -c '
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)
fcntl.flock(fd, fcntl.LOCK_EX)
open(sys.argv[1] + ".held", "w").close()
time.sleep(8)' "$G" & GH=$!
for _ in $(seq 50); do [ -f "$G.held" ] && break; sleep 0.1; done
fresh; rm -f "$S/guarded-done"
( run worklist; touch "$S/guarded-done" ) &
sleep 5
[ "$(cat "$L/token" 2>/dev/null)" = "dead" ] && [ ! -f "$ARGS" ] \
  && ok "lock: a stale lock isn't cleared while another process holds the guard" || bad "stale lock cleared without the guard"
sleep 60 & HOLDER=$!
rm -rf "$L"; mkdir "$L"; echo $HOLDER > "$L/pid"; echo live > "$L/token"; echo weekly > "$L/mode"; date +%s > "$L/started"
wait $GH
for _ in $(seq 60); do [ -f "$S/guarded-done" ] && break; sleep 0.5; done
[ "$(cat "$L/token" 2>/dev/null)" = "live" ] && [ ! -f "$ARGS" ] && grep -q "worklist run skipped: another run (weekly)" "$LOG" \
  && ok "lock: with the guard, a run looks again and leaves the lock a live run has just taken" || bad "guard re-check"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""
rm -rf "$L" "$G.held" "$S/guarded-done"
printf 'DELIVERY="local"\nRUN_LOCK_WAIT="15"\n' > "$M/config"

# ---- degraded mode ---------------------------------------------------------------------------
rm -rf "$KIT/.install/logs/.run.lock"
cp "$HERE/shared/bin/kit-degraded" "$KIT/.install/shared/bin/"; cp "$HERE/shared/kit_daily.py" "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs}.py "$HERE/shared/kit_apps.py" "$KIT/.install/shared/"
BRIEF="$KIT/briefs/$(date +%Y-%m-%d).md"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; FAKE_FAIL=1 run morning
grep -q "Degraded brief: written without a model" "$BRIEF" 2>/dev/null && grep -q "degraded brief written" "$LOG" \
  && ok "degraded: a failed morning run still produces a brief" || bad "degraded after failure"
grep -q "Degraded brief (no model)" "$KIT/briefs/latest-text.txt" 2>/dev/null && ok "degraded: short text written" || bad "degraded text"
printf 'OUTLOOK_CHECK="off"\nDEGRADED_MODE="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; FAKE_FAIL=1 run morning
[ ! -f "$BRIEF" ] && grep -q "the failure notice couldn't be sent, and is only in a file" "$LOG" && ok "degraded: DEGRADED_MODE=off keeps the failure notice" || bad "degraded off"
# The morning brief still comes when another run holds the lock: from kit-degraded, with no model call.
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="0"\n' > "$M/config"
mkdir -p "$KIT/.install/logs/.run.lock"; sleep 30 & HOLDER=$!; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"
echo weekly > "$KIT/.install/logs/.run.lock/mode"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "another run (weekly) was still going" "$BRIEF" 2>/dev/null \
  && grep -q "degraded brief written" "$LOG" && [ "$(cat "$KIT/.install/logs/.run.lock/pid")" = "$HOLDER" ] \
  && ok "degraded: a morning run the lock skips still writes its brief, and leaves the lock alone" || bad "morning lock skip"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""; rm -rf "$KIT/.install/logs/.run.lock"
mv "$KIT/.install/shared/kit_permissions.py" "$S/kit_permissions.saved"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "permission list couldn't be built" "$BRIEF" 2>/dev/null \
  && ok "degraded: no permission list, no model run; the morning brief comes from kit-degraded" || bad "morning fail closed"
mv "$S/kit_permissions.saved" "$KIT/.install/shared/kit_permissions.py"
rm -f "$KIT/.install/shared/bin/kit-degraded"

# ---- auto-retry -------------------------------------------------------------------------------
calls() { cat "$S/flaky-count" 2>/dev/null || echo 0; }
printf 'OUTLOOK_CHECK="off"\nRETRY_DELAY="0"\n' > "$M/config"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 run worklist
grep -q "retrying worklist after transient failure (Overloaded)" "$LOG" && [ "$(calls)" = "2" ] \
  && ok "retry: an overload is retried once" || bad "retry after overload ($(calls) calls)"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=2 run worklist
[ "$(grep -c "retrying worklist" "$LOG")" = "1" ] && [ "$(calls)" = "2" ] && ok "retry: only one retry" || bad "one retry ($(calls))"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 FAKE_ERRMSG="Error: permission denied" run worklist
! grep -q "retrying" "$LOG" && ok "retry: a refusal is not retried" || bad "refusal retried"
printf 'OUTLOOK_CHECK="off"\nRETRY_DELAY="0"\nRETRY_ON="off"\n' > "$M/config"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 run worklist
! grep -q "retrying" "$LOG" && [ "$(calls)" = "1" ] && ok "retry: RETRY_ON=off turns it off" || bad "RETRY_ON off"
rm -f "$S/flaky-count"

echo "run.ps1 tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
