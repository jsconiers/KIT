#!/bin/bash
# Tests run.sh's per-run time limits, the one-run-at-a-time lock (skipped and reported, never run alongside, and
# never without its guard),
# the permission lists (kit_permissions.py: its own list, the deny list, and no run without them), the model hook
# (models.env), and the weekly demand refresh (DEMAND_REFRESH).
# Everything runs in a throwaway folder with a fake Kit and a fake claude; nothing real is touched.
#   bash tests/test_runsh.sh
set -u
# run.sh asks the API's address whether there's a connection before every model run (CONNECTION_CHECK). No test may ask a real
# address (1.9.9: the suite runs with the network taken away), so it's off for every run here but the part that
# tries the check itself, which stands a curl of its own in front of the real one.
export CONNECTION_CHECK=off
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
S="$(mktemp -d)"; trap 'kill $HOLDER 2>/dev/null; rm -rf "$S"' EXIT
HOLDER=""
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "ok   $1"; }
bad() { fail=$((fail+1)); echo "FAIL $1"; }
KIT="$S/home/Claude/Agents/kit"
M="$KIT/.install/shared/morning"
mkdir -p "$M" "$KIT/.install/logs" "$KIT/briefs" "$S/home/.local/bin"
cp "$HERE/shared/morning/prompt.md" "$HERE/shared/morning/prompt-worklist.md" "$HERE/shared/morning/prompt-weekly.md" "$M/"
cp "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs}.py "$HERE/shared/kit_permissions.py" "$KIT/.install/shared/"
[ -n "${OWN_RULES:-}" ] || cp "$HERE/shared/kit_runner.py" "$KIT/.install/shared/"      # OWN_RULES=1 runs all of this by the runner's own rules (1.10)
mkdir -p "$KIT/.install/shared/bin"   # the table of sections both platforms run from (1.9.0)
cp "$HERE/shared/bin/kit-briefprep" "$KIT/.install/shared/bin/"
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/bin/kit-briefprep      # with every part it loads, read from its own imports (1.9.10): three commands here stood without one, and each printed an error nobody read
cp "$HERE/shared/kit_producers.py" "$HERE/shared/kit_pool.py" "$HERE/shared/kit_power.py" "$HERE/shared/kit_audience.py" "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs,call,reuse,readtrace}.py "$HERE/shared/kit_apps.py" "$KIT/.install/shared/"
LOG="$KIT/.install/logs/$(date +%Y-%m-%d).log"
run() { HOME="$S/home" zsh "$HERE/platform/mac/morning/run.sh" "$1" >/dev/null 2>&1; }
# This Kit has no sender (deliver.py) but where a part puts one, so a notice is written and can't be sent: the log says that (1.10.2).
fresh() { rm -f "$KIT/.install/logs/"*.done "$LOG" "$S/claude-args.txt" "$KIT/briefs/"*-text*.txt; }

# Fake claude: records its arguments, sleeps FAKE_SLEEP seconds, then writes the short text the
# prompt asks for (so delivery has something to send) and prints a JSON result.
cat > "$S/home/.local/bin/claude" <<EOF
#!/bin/bash
printf "%s\\n" "\$@" > "$S/claude-args.txt"
[ -n "\${FAKE_EXEC:-}" ] && sh -c "\$FAKE_EXEC"
sleep \${FAKE_SLEEP:-0}
[ -n "\${FAKE_FAIL:-}" ] && exit 3
if [ -n "\${FAKE_FLAKY:-}" ]; then
  n=\$(cat "$S/flaky-count" 2>/dev/null || echo 0); n=\$((n+1)); echo \$n > "$S/flaky-count"
  if [ "\$n" -le "\$FAKE_FLAKY" ]; then echo "\${FAKE_ERRMSG:-API Error: 529 Overloaded}" >&2; exit 1; fi
fi
if [ -z "\${FAKE_TEXT_EARLY:-}" ]; then   # FAKE_TEXT_EARLY: the text was written early (by FAKE_EXEC), not here
  echo "Kit test" > "$KIT/briefs/latest-text.txt"
  echo "Kit test" > "$KIT/briefs/worklist-text.txt"
fi
echo '{"type":"result","result":"done","total_cost_usd":0.01,"usage":{}}'
EOF
chmod +x "$S/home/.local/bin/claude"

# ---- model hook ------------------------------------------------------------------------------
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; run morning
grep -qx -- "--model" "$S/claude-args.txt" && bad "no models.env: no --model flag" || ok "no models.env: no --model flag"
printf 'MODEL_MORNING=sonnet\nMODEL_WEEKLY=opus\n' > "$M/models.env"
# How long a run takes here with nothing in its way: EASY_M a morning run, EASY_W a worklist one. The limits below that say "at once"
# are counted from these, so a slow computer, or one where every call is being listened to, doesn't read as a run that waited
# (1.9.9: in GitHub's run with the network taken away a run of the Windows runner took 12 to 18 s, and three of its
# test's limits, written for a quick one, failed there; these are the same limits).
fresh; start=$(date +%s); run morning; EASY_M=$(( $(date +%s) - start ))
grep -A1 -x -- "--model" "$S/claude-args.txt" | grep -qx sonnet && ok "models.env: morning run gets --model sonnet" || bad "models.env morning"
fresh; start=$(date +%s); run worklist; EASY_W=$(( $(date +%s) - start ))
grep -qx -- "--model" "$S/claude-args.txt" && bad "models.env: worklist without a line gets no --model" \
  || ok "models.env: a run with no line gets no --model"
rm -f "$M/models.env"

# ---- ~/ rules get a full-path twin ----------------------------------------------------------
printf 'OUTLOOK_CHECK="off"\nALLOW_TOOLS="Bash(python3 ~/Claude/Agents/kit/.install/shared/bin/kit-x:*)"\n' > "$M/config"
fresh; run morning
grep -qF "Bash(python3 $S/home/Claude/Agents/kit/.install/shared/bin/kit-x:*)" "$S/claude-args.txt" \
  && ok "a ~/ Bash rule also gets a full-path twin" || bad "full-path twin missing"
[ "$(grep -cF 'kit-queue hygiene:*' "$S/claude-args.txt")" = "2" ] && ok "rules that already have a twin aren't doubled" || bad "twin duplicated"

# ---- time limit ------------------------------------------------------------------------------
printf 'OUTLOOK_CHECK="off"\nRUN_TIMEOUT_WORKLIST="2"\n' > "$M/config"
fresh; FAKE_SLEEP=6 run worklist
grep -q "worklist run hit its time limit" "$LOG" && ok "timeout: stopped at RUN_TIMEOUT_WORKLIST with a log line" || bad "timeout log line"
grep -q "rc=142" "$LOG" && ok "timeout: exit code 142 recorded" || bad "timeout rc"
grep -q "limit and stopped before writing anything" "$KIT/.install/logs/failure-worklist.txt" 2>/dev/null \
  && ok "timeout: failure notice says it hit the limit" || bad "timeout notice"
grep -q "Raise RUN_TIMEOUT_WORKLIST in the config" "$KIT/.install/logs/failure-worklist.txt" 2>/dev/null \
  && ok "timeout: failure notice names the real setting (RUN_TIMEOUT_WORKLIST)" || bad "timeout notice setting name"
grep -q 'RUN_TIMEOUT_\${(U)MODE}' "$HERE/platform/mac/morning/run.sh" && bad "run.sh still names RUN_TIMEOUT_<MODE>" \
  || ok "run.sh's notice never names a RUN_TIMEOUT_<MODE> setting that doesn't exist"
grep -q 'RUN_TIMEOUT_WEEKLY:-3000' "$HERE/platform/mac/morning/run.sh" && ok "weekly default limit is 50 minutes" || bad "weekly default"

# ---- permission lists (kit_permissions.py) ----------------------------------------------------
ARGS="$S/claude-args.txt"
# The rules after --allowedTools (own) or --disallowedTools (deny), up to the next option.
own()  { awk '$0=="--allowedTools"{on=1;next} /^--/{on=0} on' "$ARGS"; }
deny() { awk '$0=="--disallowedTools"{on=1;next} /^--/{on=0} on' "$ARGS"; }
printf 'OUTLOOK_CHECK="off"\nBLOCK_TOOLS="mcp__broker__place_order mcp__broker__cancel_order"\nUNATTENDED_PROTECT="Bash(kit-preach *);money"\n' > "$M/config"
fresh; run morning
deny | grep -qxF "Edit(~/Claude/Agents/kit/memory/**)" && deny | grep -qxF "Edit(~/Claude/Agents/kit/KIT.md)" \
  && deny | grep -qxF "Edit(~/Claude/Agents/kit/.install/**)" && deny | grep -qxF "Edit(~/.claude/**)" \
  && ok "deny list: Kit's memory, instructions, code, and Claude Code's settings" || { bad "deny list: never rules"; deny | head -5; }
deny | grep -qxF "Edit(~/Claude/Agents/kit/QUEUE.md)" && ! deny | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" \
  && own | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" \
  && ok "morning: STATUS.md is in its own list, QUEUE.md is denied" || bad "morning STATUS and QUEUE"
! deny | grep -q "/briefs/\|/journal/" && own | grep -qxF "Edit(~/Claude/Agents/kit/briefs/**)" \
  && ok "briefs/ and journal/ stay in every run's own list" || bad "briefs or journal denied"
deny | grep -qxF "mcp__broker__place_order" && deny | grep -qxF "mcp__broker__cancel_order" \
  && ok "BLOCK_TOOLS reach the deny list" || bad "BLOCK_TOOLS"
deny | grep -qxF "Bash(kit-preach *)" && deny | grep -qxF "Edit(~/Claude/Agents/kit/money/**)" \
  && deny | grep -qxF "Bash(kit-feedback *)" && ok "UNATTENDED_PROTECT and Kit's record-changing commands are denied" \
  || bad "UNATTENDED_PROTECT"
fresh; run worklist
deny | grep -qxF "Edit(~/Claude/Agents/kit/STATUS.md)" && deny | grep -qxF "Edit(~/Claude/Agents/kit/QUEUE.md)" \
  && ok "worklist: STATUS.md and QUEUE.md are both denied (it only proposes)" || bad "worklist STATUS"
mkdir -p "$KIT/.install/prompts"
printf 'A run of my own. Write NO TEXT to briefs/notes-text.txt.\n' > "$KIT/.install/prompts/prompt-notes.md"
printf 'OUTLOOK_CHECK="off"\nALLOW_TOOLS_NOTES="Edit(~/Claude/Agents/kit/money/**);Bash(kit-preach:*)"\nUNATTENDED_PROTECT="Bash(kit-preach *);money"\n' > "$M/config"
fresh; run notes
own | grep -qxF "Edit(~/Claude/Agents/kit/money/**)" && ! deny | grep -qF "/money/" && ! deny | grep -qxF "Bash(kit-preach *)" \
  && ok "a run of its own keeps what its ALLOW_TOOLS_ line declares" || bad "custom run's declared area"
fresh; run morning
deny | grep -qxF "Edit(~/Claude/Agents/kit/money/**)" && ok "...and the other runs don't" || bad "money not denied for morning"
rm -f "$KIT/.install/prompts/prompt-notes.md"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
mv "$KIT/.install/shared/kit_permissions.py" "$S/kit_permissions.saved"
fresh; run worklist
[ ! -f "$ARGS" ] && grep -q "worklist run skipped: its permission list couldn't be built" "$LOG" \
  && grep -q "never runs without one" "$KIT/.install/logs/failure-worklist.txt" 2>/dev/null \
  && [ ! -f "$KIT/.install/logs/$(date +%Y-%m-%d).worklist.done" ] \
  && ok "no permission list: the run doesn't start; it's logged and noticed" || bad "fail closed"
printf 'import sys\nsys.exit(1)\n' > "$KIT/.install/shared/kit_permissions.py"
fresh; run worklist
[ ! -f "$ARGS" ] && grep -q "permission list couldn't be built" "$LOG" && ok "a failing kit_permissions.py: the same" || bad "fail closed on rc"
mv "$S/kit_permissions.saved" "$KIT/.install/shared/kit_permissions.py"

# ---- lock ------------------------------------------------------------------------------------
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="15"\n' > "$M/config"
mkdir -p "$KIT/.install/brief.d"
printf '#!/bin/sh\ntouch "%s/hook-ran"\necho Hook\n' "$S" > "$KIT/.install/brief.d/40-marker"; chmod +x "$KIT/.install/brief.d/40-marker"
mkdir -p "$KIT/.install/logs/.run.lock"; sleep 200 & HOLDER=$!; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"
echo weekly > "$KIT/.install/logs/.run.lock/mode"
fresh; rm -f "$S/hook-ran"; start=$(date +%s); run morning; took=$(( $(date +%s) - start ))
grep -q "waiting for another run (weekly) to finish" "$LOG" && ok "lock: waits while another run holds it, and names it" || bad "lock wait line"
[ ! -f "$ARGS" ] && [ "$took" -ge 15 ] && grep -q "morning run skipped: another run (weekly) was still going after" "$LOG" \
  && ok "lock: after RUN_LOCK_WAIT ($took s) it's skipped, never run alongside" || bad "lock skip ($took s)"
[ ! -f "$S/hook-ran" ] && ok "lock: taken before the brief's pre-steps (a hook didn't run while the other run held it)" \
  || bad "pre-steps ran without the lock"
grep -q "Kit never runs two at once" "$KIT/.install/logs/skipped-morning.txt" 2>/dev/null && grep -q "skip notice couldn't be sent" "$LOG" \
  && [ ! -f "$KIT/.install/logs/$(date +%Y-%m-%d).done" ] \
  && ok "lock: the skip is noticed, and no done marker, so it can run again" || bad "skip notice or done marker"
[ "$(cat "$KIT/.install/logs/.run.lock/pid" 2>/dev/null)" = "$HOLDER" ] && [ "$(cat "$KIT/.install/logs/.run.lock/mode")" = "weekly" ] \
  && ok "lock: a skipped run leaves the other run's lock alone" || bad "lock taken over or removed"
fresh; run worklist
grep -q "worklist run skipped: another run (weekly)" "$LOG" && [ ! -f "$ARGS" ] && ok "lock: the same for the other runs" \
  || bad "worklist lock skip"
# Runs that share nothing go together (1.9.3): mine writes essays, the one going writes the brief.
echo "brief calendar" > "$KIT/.install/logs/.run.lock/shares"
printf 'A run of my own. Write NO TEXT to briefs/mine-text.txt.\n' > "$KIT/.install/prompts/prompt-mine.md"
printf 'mine: essays\nworklist: brief\n' > "$KIT/.install/run-shares"
fresh; start=$(date +%s); run mine; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_W + 10)) ] && [ -f "$ARGS" ] && ! grep -q "waiting for another run" "$LOG" && [ "$(cat "$KIT/.install/logs/.run.lock/pid")" = "$HOLDER" ] \
  && [ ! -e "$KIT/.install/logs/.run.lock.mine" ] && ok "lock: a run that shares nothing with the one going runs beside it, and each lets go of its own" || bad "side by side ($took s)"
fresh; run worklist
grep -q "worklist run skipped: another run (weekly)" "$LOG" && [ ! -f "$ARGS" ] && ok "lock: one that shares the brief still waits" || bad "sharing run went alongside"
printf 'mine: essays\n' > "$KIT/.install/run-shares"; printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="1"\nRUN_TOGETHER="off"\n' > "$M/config"
fresh; run mine; [ ! -f "$ARGS" ] && grep -q "mine run skipped" "$LOG" && ok "lock: RUN_TOGETHER off is one at a time" || bad "RUN_TOGETHER off"
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="15"\n' > "$M/config"
rm -f "$KIT/.install/prompts/prompt-mine.md" "$KIT/.install/run-shares" "$KIT/.install/logs/.run.lock/shares"
date +%s | awk '{print $1 - 20000}' > "$KIT/.install/logs/.run.lock/started"
fresh; start=$(date +%s); run worklist; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_W + 10)) ] && [ -f "$ARGS" ] && ! grep -q "waiting for another run" "$LOG" \
  && ok "lock: one older than RUN_LOCK_STALE is cleared at once, even with a live pid (reused)" || bad "stale by age ($took s, where a run with nothing in its way took $EASY_W)"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""
# A lock whose number is plainly another program's now (1.9.7): it started after the run took the lock. kit_runs says so, the same
# answer kit-tasks and the missed-run check get; one that could still be the run holds.
cp "$HERE"/shared/kit_{runs,runconfig}.py "$KIT/.install/shared/"
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="1"\n' > "$M/config"
mkdir -p "$KIT/.install/logs/.run.lock"; sleep 200 & HOLDER=$!; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"; echo weekly > "$KIT/.install/logs/.run.lock/mode"
date +%s | awk '{print $1 - 900}' > "$KIT/.install/logs/.run.lock/started"
fresh; start=$(date +%s); run worklist; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_W + 10)) ] && [ -f "$ARGS" ] && ! grep -q "waiting for another run" "$LOG" \
  && ok "lock: one whose number is another program's now (it started after the lock was taken) is cleared at once" || bad "reused number ($took s, where a run with nothing in its way took $EASY_W)"
mkdir -p "$KIT/.install/logs/.run.lock"; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"; echo weekly > "$KIT/.install/logs/.run.lock/mode"
date +%s > "$KIT/.install/logs/.run.lock/started"
fresh; run worklist
grep -q "worklist run skipped: another run (weekly)" "$LOG" && [ ! -f "$ARGS" ] && [ -d "$KIT/.install/logs/.run.lock" ] \
  && ok "lock: one whose program could be the run still holds" || bad "a lock that could be live was cleared"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""; rm -rf "$KIT/.install/logs/.run.lock"
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="15"\n' > "$M/config"
# stale lock (dead pid) is cleared
mkdir -p "$KIT/.install/logs/.run.lock"; echo 999999 > "$KIT/.install/logs/.run.lock/pid"
fresh; start=$(date +%s); run morning; took=$(( $(date +%s) - start ))
[ "$took" -lt $((EASY_M + 10)) ] && ! grep -q "waiting for another run" "$LOG" && ok "lock: a dead run's lock is cleared at once" || bad "stale lock ($took s, where a run with nothing in its way took $EASY_M)"
[ ! -d "$KIT/.install/logs/.run.lock" ] && ok "lock: released when the run ends" || bad "lock not released"
grep -q "start morning" "$LOG" && [ -f "$S/hook-ran" ] && ok "lock: run proceeds after clearing, pre-steps and all" || bad "run after stale lock"
fresh; (FAKE_SLEEP=4 HOME="$S/home" zsh "$HERE/platform/mac/morning/run.sh" worklist >/dev/null 2>&1 &); sleep 2
[ "$(cat "$KIT/.install/logs/.run.lock/mode" 2>/dev/null)" = "worklist" ] && [ -s "$KIT/.install/logs/.run.lock/started" ] \
  && [ -s "$KIT/.install/logs/.run.lock/pid" ] && [ -s "$KIT/.install/logs/.run.lock/token" ] \
  && ok "lock: a running run records its pid, mode, start, and token" || bad "lock contents"
for _ in 1 2 3 4 5 6 7 8; do [ -d "$KIT/.install/logs/.run.lock" ] || break; sleep 1; done

# A second morning run started while the first is going (1.8.26): it clears no texts before it has the lock, and once
# it has it, it sees the first one finished and does nothing. Before, it deleted the first run's text as it started.
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="60"\n' > "$M/config"
fresh; rm -f "$S/calls" "$KIT/.install/logs/failure-morning.txt"
(FAKE_TEXT_EARLY=1 FAKE_SLEEP=6 FAKE_EXEC="echo x >> '$S/calls'; echo 'NO TEXT' > '$KIT/briefs/latest-text.txt'" \
  HOME="$S/home" zsh "$HERE/platform/mac/morning/run.sh" morning >/dev/null 2>&1 &)
sleep 2
FAKE_TEXT_EARLY=1 FAKE_EXEC="echo x >> '$S/calls'; echo 'NO TEXT' > '$KIT/briefs/latest-text.txt'" run morning
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -d "$KIT/.install/logs/.run.lock" ] || break; sleep 1; done
grep -q "== NO TEXT: no delivery" "$LOG" && [ ! -f "$KIT/.install/logs/failure-morning.txt" ] \
  && ok "a second morning run leaves the first one's text alone while it waits" || bad "the first run lost its text"
grep -q "another morning run finished while this one waited for the lock; nothing to do" "$LOG" \
  && [ "$(wc -l < "$S/calls" 2>/dev/null | tr -d ' ')" = "1" ] \
  && ok "once it has the lock it sees the first one finished, and runs nothing" \
  || bad "the second run ran again ($(wc -l < "$S/calls" 2>/dev/null) model calls)"

# A delivery where one side went and the other didn't (deliver.py exit 3, 1.8.26): the run is done (it isn't run
# again, so the side that went never goes twice), and the text and its receipt are kept for kit-replay --resend.
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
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
printf 'import sys\nsys.exit(0)\n' > "$KIT/.install/shared/deliver.py"
fresh; run morning
[ ! -f "$KIT/briefs/unsent-morning.txt" ] && [ ! -f "$KIT/briefs/unsent-morning.receipt.json" ] \
  && ok "a delivery that goes clears the kept text and its receipt" || bad "kept files not cleared"
rm -f "$KIT/.install/shared/deliver.py"

# The guard (1.8.5): taking, clearing, and releasing the lock happen under an OS lock on .run.lock.guard.
L="$KIT/.install/logs/.run.lock"; G="$KIT/.install/logs/.run.lock.guard"
rm -rf "$L"
fresh; FAKE_EXEC="echo someone-else > '$L/token'" run worklist
[ -f "$ARGS" ] && [ "$(cat "$L/token" 2>/dev/null)" = "someone-else" ] \
  && ok "lock: a run leaves a lock that's no longer its own when it ends (taken over mid-run)" || bad "foreign lock released"
[ -f "$G" ] && ok "lock: the guard file is in the logs folder" || bad "no guard file"
rm -rf "$L"
# Two runs clearing the same stale lock: the test holds the guard while the lock is stale, then swaps in a live
# run's lock before letting go. The run can't clear the stale lock without the guard, and once it has the guard it
# looks again and leaves the live one alone. (Before 1.8.5 it removed whatever lock was there by then.)
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="0"\n' > "$M/config"
mkdir -p "$L"; echo 999999 > "$L/pid"; echo dead > "$L/token"; echo weekly > "$L/mode"
rm -f "$G.held"
python3 -c '
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)
fcntl.lockf(fd, fcntl.LOCK_EX)
open(sys.argv[1] + ".held", "w").close()
time.sleep(6)' "$G" & GH=$!
for _ in $(seq 50); do [ -f "$G.held" ] && break; sleep 0.1; done
fresh; rm -f "$S/guarded-done"
( HOME="$S/home" zsh "$HERE/platform/mac/morning/run.sh" worklist >/dev/null 2>&1; touch "$S/guarded-done" ) &
sleep 3
[ "$(cat "$L/token" 2>/dev/null)" = "dead" ] && [ ! -f "$ARGS" ] \
  && ok "lock: a stale lock isn't cleared while another process holds the guard" || bad "stale lock cleared without the guard"
sleep 60 & HOLDER=$!
rm -rf "$L"; mkdir "$L"; echo $HOLDER > "$L/pid"; echo live > "$L/token"; echo weekly > "$L/mode"; date +%s > "$L/started"
wait $GH
for _ in $(seq 40); do [ -f "$S/guarded-done" ] && break; sleep 0.5; done
[ "$(cat "$L/token" 2>/dev/null)" = "live" ] && [ ! -f "$ARGS" ] && grep -q "worklist run skipped: another run (weekly)" "$LOG" \
  && ok "lock: with the guard, a run looks again and leaves the lock a live run has just taken" || bad "guard re-check"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""
rm -rf "$L" "$G.held" "$S/guarded-done"
# No guard, no run (1.8.6): a zsh that can't load zsh/system used to run without the guard.
rm -f "$KIT/.install/logs/skipped-worklist.txt"
fresh; start=$(date +%s); KIT_TEST_NO_ZSYSTEM=1 run worklist; took=$(( $(date +%s) - start ))
[ ! -f "$ARGS" ] && grep -q "worklist run skipped: its lock guard can't work" "$LOG" \
  && grep -q "doesn't run without its lock guard" "$KIT/.install/logs/skipped-worklist.txt" 2>/dev/null \
  && grep -q "skip notice couldn't be sent" "$LOG" && [ ! -f "$KIT/.install/logs/$(date +%Y-%m-%d).worklist.done" ] \
  && ok "no lock guard: the run doesn't start; it's logged and noticed, with no done marker" || bad "unguarded run"
[ ! -d "$L" ] && [ "$took" -lt $((EASY_W + 10)) ] && ! grep -q "waiting" "$LOG" \
  && ok "no lock guard: the lock isn't taken or waited on ($took s)" || bad "no-guard lock ($took s)"
mkdir -p "$L"; echo 999999 > "$L/pid"; echo dead > "$L/token"; echo weekly > "$L/mode"
fresh; KIT_TEST_NO_ZSYSTEM=1 run worklist
[ "$(cat "$L/token" 2>/dev/null)" = "dead" ] && [ ! -f "$ARGS" ] \
  && ok "no lock guard: even a dead run's lock is left alone (clearing it needs the guard)" || bad "no-guard stale clear"
rm -rf "$L"
fresh; run worklist
[ -f "$ARGS" ] && ok "with the guard back, the run goes ahead" || bad "guarded run after"
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="15"\n' > "$M/config"
rm -f "$KIT/.install/brief.d/40-marker" "$S/hook-ran"

# ---- degraded mode ---------------------------------------------------------------------------
rm -rf "$KIT/.install/logs/.run.lock"
mkdir -p "$KIT/.install/shared/bin"
cp "$HERE/shared/bin/kit-degraded" "$KIT/.install/shared/bin/"; cp "$HERE/shared/kit_daily.py" "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs}.py "$HERE/shared/kit_calcache.py" "$KIT/.install/shared/"
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/bin/kit-degraded
BRIEF="$KIT/briefs/$(date +%Y-%m-%d).md"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; FAKE_FAIL=1 run morning
grep -q "Degraded brief: written without a model because the model run failed (exit 3)" "$BRIEF" 2>/dev/null \
  && grep -q "degraded brief written" "$LOG" && ok "degraded: a failed morning run still produces a brief" || bad "degraded after failure"
[ -s "$KIT/briefs/latest-text.txt" ] && grep -q "Degraded brief (no model)" "$KIT/briefs/latest-text.txt" \
  && ok "degraded: short text written for delivery" || bad "degraded short text"
! grep -q "failure notice" "$LOG" && ok "degraded: no failure-only notice when a brief exists" || bad "failure notice still sent"
printf 'OUTLOOK_CHECK="off"\nRUN_TIMEOUT="2"\n' > "$M/config"
fresh; rm -f "$BRIEF"; FAKE_SLEEP=6 run morning
grep -q "hit its 0-minute limit\|hit its .*-minute limit" "$BRIEF" 2>/dev/null && grep -q "Degraded brief (no model)" "$KIT/briefs/latest-text.txt" \
  && ok "degraded: a timed-out morning run still produces a brief" || bad "degraded after timeout"
cat > "$KIT/.install/shared/bin/kit-cost" <<'KC'
import sys
if sys.argv[1:2] == ["check"]:
    print("stop 97%; budget 100")
    sys.exit(2)
KC
printf 'OUTLOOK_CHECK="off"\nCOST_STOP_PCT="95"\n' > "$M/config"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "because 97% of this month's budget is used" "$BRIEF" 2>/dev/null \
  && ok "degraded: at the budget stop level the morning brief is written without calling claude" || bad "stop-level degraded"
fresh; rm -f "$BRIEF"; run worklist
[ ! -f "$S/claude-args.txt" ] && grep -q "worklist run skipped" "$LOG" && [ ! -f "$BRIEF" ] \
  && ok "degraded: other runs still skip at the stop level" || bad "worklist at stop"
printf 'OUTLOOK_CHECK="off"\nDEGRADED_MODE="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; run morning
[ -f "$S/claude-args.txt" ] && [ ! -f "$BRIEF" ] && ok "degraded: DEGRADED_MODE=off keeps the old behaviour (claude runs)" || bad "degraded off"
rm -f "$KIT/.install/shared/bin/kit-cost"
# A budget check that crashes isn't a budget that's fine (1.9.10; review of 27-Dec-2026, No. 41): the run goes ahead, and it's written down and said.
cat > "$KIT/.install/shared/bin/kit-cost" <<'KC'
import sys
if sys.argv[1:2] == ["check"]:
    sys.exit("the ledger can't be read")
KC
printf 'OUTLOOK_CHECK="off"\nDELIVERY="local"\n' > "$M/config"
fresh; rm -f "$KIT/.install/logs/"*.cost-check-notice; run worklist
[ -f "$S/claude-args.txt" ] && grep -q "budget check: kit-cost gave no answer (exit 1: the ledger can't be read" "$LOG" && grep -q "worklist run goes ahead unchecked" "$LOG" \
  && ok "budget: a check that gives no answer is logged, and the run still goes ahead" || bad "budget check crash"
grep -q "the budget check itself failed" "$KIT/.install/logs/cost-check-notice.txt" 2>/dev/null \
  && ok "budget: and a notice of it is written for delivery" || bad "budget check notice"
rm -f "$KIT/.install/shared/bin/kit-cost" "$KIT/.install/logs/"*.cost-check-notice
# The morning brief still comes when another run holds the lock: from kit-degraded, with no model call.
printf 'OUTLOOK_CHECK="off"\nRUN_LOCK_WAIT="0"\n' > "$M/config"
mkdir -p "$KIT/.install/logs/.run.lock"; sleep 30 & HOLDER=$!; echo $HOLDER > "$KIT/.install/logs/.run.lock/pid"
echo weekly > "$KIT/.install/logs/.run.lock/mode"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "another run (weekly) was still going" "$BRIEF" 2>/dev/null \
  && grep -q "degraded brief written" "$LOG" && [ -s "$KIT/briefs/latest-text.txt" ] \
  && [ "$(cat "$KIT/.install/logs/.run.lock/pid")" = "$HOLDER" ] \
  && ok "degraded: a morning run the lock skips still delivers a brief, and leaves the lock alone" || bad "morning lock skip"
echo morning > "$KIT/.install/logs/.run.lock/mode"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$BRIEF" ] && grep -q "morning run skipped: another run (morning)" "$LOG" \
  && ok "degraded: not when the other run is a morning brief itself (it's writing the brief)" || bad "morning holds morning"
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=""; rm -rf "$KIT/.install/logs/.run.lock"
fresh; rm -f "$BRIEF"; KIT_TEST_NO_ZSYSTEM=1 run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "its lock guard can't work" "$BRIEF" 2>/dev/null \
  && grep -q "degraded brief written" "$LOG" && [ ! -d "$KIT/.install/logs/.run.lock" ] \
  && ok "no lock guard: the morning brief still comes, from kit-degraded, saying why" || bad "morning without the guard"
mv "$KIT/.install/shared/kit_permissions.py" "$S/kit_permissions.saved"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; rm -f "$BRIEF"; run morning
[ ! -f "$S/claude-args.txt" ] && grep -q "permission list couldn't be built" "$BRIEF" 2>/dev/null \
  && ok "degraded: no permission list, no model run; the morning brief comes from kit-degraded" || bad "morning fail closed"
mv "$S/kit_permissions.saved" "$KIT/.install/shared/kit_permissions.py"

# ---- auto-retry -------------------------------------------------------------------------------
calls() { cat "$S/flaky-count" 2>/dev/null || echo 0; }
printf 'OUTLOOK_CHECK="off"\nRETRY_DELAY="0"\n' > "$M/config"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 run worklist
grep -q "retrying worklist after transient failure (Overloaded)" "$LOG" && [ "$(calls)" = "2" ] && grep -q "end worklist rc=0" "$LOG" \
  && ok "retry: an overload is retried once and the second attempt succeeds" || bad "retry after overload ($(calls) calls)"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 FAKE_ERRMSG="HTTP 503 from upstream" run worklist
grep -q "retrying worklist after transient failure (503)" "$LOG" && ok "retry: an API 503 is retried" || bad "retry after 503"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 FAKE_ERRMSG="Error: rate limit exceeded" run worklist
grep -q "retrying worklist after transient failure (rate limit" "$LOG" && ok "retry: a rate limit is retried" || bad "retry after rate limit"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=2 run worklist
[ "$(grep -c "retrying worklist" "$LOG")" = "1" ] && [ "$(calls)" = "2" ] && grep -q "the failure notice couldn't be sent" "$LOG" \
  && ok "retry: only one retry; a second failure sends the failure notice" || bad "second failure ($(calls) calls)"
fresh; rm -f "$S/flaky-count" "$BRIEF"; FAKE_FLAKY=2 run morning
grep -q "retrying morning" "$LOG" && grep -q "degraded brief written" "$LOG" \
  && ok "retry: a morning run that fails twice falls back to the degraded brief" || bad "morning fails twice"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 FAKE_ERRMSG="Error: permission denied for tool" run worklist
! grep -q "retrying" "$LOG" && [ "$(calls)" = "1" ] && ok "retry: a permission refusal is not retried" || bad "refusal retried"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 FAKE_ERRMSG="something odd happened" run worklist
! grep -q "retrying" "$LOG" && ok "retry: an unrecognised failure is not retried" || bad "unknown failure retried"
printf 'OUTLOOK_CHECK="off"\nRETRY_DELAY="0"\nRUN_TIMEOUT_WORKLIST="2"\n' > "$M/config"
fresh; rm -f "$S/flaky-count"; FAKE_SLEEP=6 run worklist
! grep -q "retrying" "$LOG" && grep -q "hit its time limit" "$LOG" && ok "retry: a timeout is not retried" || bad "timeout retried"
printf 'OUTLOOK_CHECK="off"\nRETRY_DELAY="0"\nRETRY_ON="off"\n' > "$M/config"
fresh; rm -f "$S/flaky-count"; FAKE_FLAKY=1 run worklist
! grep -q "retrying" "$LOG" && [ "$(calls)" = "1" ] && ok "retry: RETRY_ON=off turns it off" || bad "RETRY_ON off"
rm -f "$S/flaky-count"

# ---- connector health line (morning only) -------------------------------------------------------
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/morning/connector_health.py      # with what it loads, read from its own imports (1.9.9)
KC="$KIT/.install/shared/bin/kit-connect"
cat > "$KC" <<'KC'
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_KC_SLEEP", "0")))
if os.environ.get("FAKE_KC_BROKEN"):
    print("Traceback: something broke", file=sys.stderr); sys.exit(1)
assert sys.argv[1:] == ["test", "--json"], sys.argv   # never --read: no model run, no cost
print(json.dumps({"read": False, "servers": [
    {"server": "tracker", "pass": True, "checks": [{"check": "health", "pass": True, "detail": "Connected"}]},
    {"server": "wiki", "pass": False, "checks": [{"check": "guard", "pass": True, "detail": "ok"},
                                                 {"check": "health", "pass": False, "detail": "Failed to connect"}]}]}))
sys.exit(1)
KC
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; start=$(date +%s); run morning; EASY_C=$(( $(date +%s) - start ))      # with the connectors asked, and answering at once
grep -qF "Connectors: tracker PASS; wiki FAIL (health: Failed to connect)." "$S/claude-args.txt" \
  && ok "connectors: one PASS/FAIL line per server reaches the morning prompt" || bad "connector line"
grep -qF "Connectors: tracker PASS" "$LOG" && grep -q "end morning rc=0" "$LOG" && ok "connectors: line logged, run goes on" || bad "connector log"
fresh; run worklist
! grep -q "Connector check" "$S/claude-args.txt" && ok "connectors: not checked on other runs" || bad "connector line on worklist"
printf 'OUTLOOK_CHECK="off"\nCONNECTOR_CHECK_TIMEOUT="2"\n' > "$M/config"
fresh; start=$(date +%s); FAKE_KC_SLEEP=20 run morning; took=$(( $(date +%s) - start ))
grep -qF "Connectors: not checked (kit-connect didn't finish in 2 s)." "$S/claude-args.txt" && [ "$took" -lt $((EASY_C + 13)) ] \
  && grep -q "end morning rc=0" "$LOG" && ok "connectors: a hung kit-connect is stopped at the limit ($took s) and the run goes on" || bad "connector timeout ($took s, where a run whose connectors answered took $EASY_C)"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; FAKE_KC_BROKEN=1 run morning
grep -qF "Connectors: not checked (Traceback: something broke)." "$S/claude-args.txt" && grep -q "end morning rc=0" "$LOG" \
  && ok "connectors: a kit-connect error becomes 'not checked' and the run goes on" || bad "connector error"
printf 'OUTLOOK_CHECK="off"\nCONNECTOR_CHECK="off"\n' > "$M/config"
fresh; run morning
! grep -q "Connector check" "$S/claude-args.txt" && ok "connectors: CONNECTOR_CHECK=off skips it" || bad "connector off"
rm -f "$KC" "$M/connector_health.py"

# ---- weekly demand refresh (DEMAND_REFRESH) -----------------------------------------------------
mkdir -p "$KIT/memory/context" "$KIT/.install/shared/bin"
cp "$HERE/shared/morning/demand_refresh.py" "$HERE/shared/morning/prompt-demand-refresh.md" "$M/"
cp "$HERE/shared/bin/connector-guard" "$KIT/.install/shared/bin/"
cat > "$KIT/memory/context/connector-guard.json" <<'GJ'
{"audit_dir": "~/Claude/Agents/kit/audit", "allowed_servers": ["tracker"],
 "allow_tools": ["mcp__tracker__get_demand", "mcp__tracker__create_demand", "mcp__wiki__get_page"],
 "deny_tools": []}
GJ
ARGS="$S/claude-args.txt"
has() { grep -qxF -- "$1" "$ARGS"; }
DCONF='OUTLOOK_CHECK="off"\nDEMAND_SERVER="tracker"\nDEMAND_REGISTER_DIR="~/library/demands"\n'
printf "$DCONF" > "$M/config"
fresh; run weekly
! grep -q "Demand refresh" "$ARGS" && ! grep -q "mcp__tracker" "$ARGS" && ! has "Agent" \
  && ok "demands: off by default (no prompt text, no connector tools, no Agent)" || bad "demands default off"
printf "${DCONF}DEMAND_REFRESH=\"on\"\n" > "$M/config"
fresh; run weekly
grep -q "Demand refresh (DEMAND_REFRESH is on)" "$ARGS" && grep -q "Never search or list the whole table" "$ARGS" \
  && grep -q "filter ignored" "$ARGS" && grep -q "Demands: what changed" "$ARGS" \
  && ok "demands: on, the weekly prompt carries the refresh brief" || bad "demands prompt"
grep -qF "$S/home/library/demands/REGISTER.md" "$ARGS" && ok "demands: the brief names the register folder" || bad "demands register path"
has "mcp__tracker__get_demand" && has "Agent" && has "Edit(~/library/demands/**)" \
  && ok "demands: on, the read tool, Agent, and Edit on the register are allowed" || bad "demands allowed tools"
! has "mcp__tracker__create_demand" && ! has "mcp__wiki__get_page" \
  && ok "demands: write tools and other servers' tools are never allowed" || bad "demands write/other tool allowed"
grep -q "weekly: demand refresh on (tracker" "$LOG" && ok "demands: logged" || bad "demands log"
printf "${DCONF}DEMAND_REFRESH=\"on\"\nALLOW_TOOLS_WEEKLY=\"Agent\"\n" > "$M/config"
fresh; run weekly
[ "$(grep -cx "Agent" "$ARGS")" = "1" ] && ok "demands: Agent isn't doubled when ALLOW_TOOLS_WEEKLY has it" || bad "Agent doubled"
printf "${DCONF}DEMAND_REFRESH=\"on\"\nDEMAND_TOOLS=\"mcp__tracker__fetch_demand;mcp__tracker__update_demand;mcp__wiki__get_page\"\n" > "$M/config"
fresh; run weekly
has "mcp__tracker__fetch_demand" && ! has "mcp__tracker__get_demand" && ! has "mcp__tracker__update_demand" && ! has "mcp__wiki__get_page" \
  && ok "demands: DEMAND_TOOLS replaces allow_tools, and is filtered the same way" || bad "DEMAND_TOOLS"
printf 'OUTLOOK_CHECK="off"\nDEMAND_REFRESH="on"\nDEMAND_SERVER="wiki"\nDEMAND_REGISTER_DIR="~/library/demands"\n' > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: 'wiki' isn't in connector-guard.json's allowed_servers" "$ARGS" && ! grep -q "mcp__" "$ARGS" && ! has "Agent" \
  && ok "demands: a server the guard doesn't allow is skipped, with a line in the review" || bad "demands unguarded server"
printf 'OUTLOOK_CHECK="off"\nDEMAND_REFRESH="on"\nDEMAND_SERVER="tracker"\n' > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: DEMAND_REGISTER_DIR isn't set" "$ARGS" && ! grep -q "mcp__" "$ARGS" \
  && ok "demands: no register folder, skipped with a line" || bad "demands no register"
printf "${DCONF}DEMAND_REFRESH=\"on\"\n" > "$M/config"
fresh; run morning
! grep -q "Demand refresh" "$ARGS" && ! grep -q "mcp__tracker" "$ARGS" && ! has "Agent" \
  && ok "demands: the morning run is unaffected" || bad "demands leaked into morning"
cat > "$KIT/.install/shared/bin/kit-cost" <<'KC'
import sys
if sys.argv[1:2] == ["check"]:
    print("stop 97%; budget 100")
KC
printf "${DCONF}DEMAND_REFRESH=\"on\"\nCOST_ESSENTIAL_MODES=\"morning weekly\"\n" > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: the monthly budget is at its stop level" "$ARGS" && ! grep -q "mcp__tracker" "$ARGS" \
  && ok "demands: skipped at the budget's stop level" || bad "demands budget"
rm -f "$KIT/.install/shared/bin/kit-cost"
printf "${DCONF}DEMAND_REFRESH=\"on\"\nRUN_TIMEOUT_WEEKLY=\"300\"\n" > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: the run's time limit is too short" "$ARGS" && ok "demands: skipped when the time limit is too short" || bad "demands timeout"
rm -f "$KIT/.install/shared/bin/connector-guard"
printf "${DCONF}DEMAND_REFRESH=\"on\"\n" > "$M/config"
fresh; run weekly
grep -q "Refresh skipped: connector-guard can't be loaded" "$ARGS" && ! grep -q "mcp__" "$ARGS" \
  && ok "demands: fails closed without the connector guard" || bad "demands no guard"
rm -f "$M/demand_refresh.py" "$M/prompt-demand-refresh.md" "$KIT/memory/context/connector-guard.json"

# ---- end-of-day wrap: kit-wrap, no model call, unless EOD_MODEL="on" ----------------------------------
cp "$HERE/shared/bin/kit-wrap" "$HERE/shared/bin/kit-meetprep" "$KIT/.install/shared/bin/"; cp "$HERE/shared/kit_firstten.py" "$KIT/.install/shared/"
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/bin/kit-wrap shared/bin/kit-meetprep
cp "$HERE/shared/morning/prompt-eod.md" "$M/"
printf '# Queue\n\n## Alex\n\n- [ ] **Send the report** [work]: due %s (added 01-Oct-2026)\n\n## Done\n' "$(date +%d-%b-%Y)" > "$KIT/QUEUE.md"
EOD="$KIT/briefs/eod-$(date +%Y-%m-%d).md"
printf 'OUTLOOK_CHECK="off"\nOWNER_NAME="Alex"\n' > "$M/config"
fresh; rm -f "$EOD"; run eod
[ ! -f "$S/claude-args.txt" ] && grep -q "Send the report" "$EOD" 2>/dev/null && [ -s "$KIT/briefs/eod-text.txt" ] \
  && ok "eod: kit-wrap writes the wrap and its texts with no model call" || bad "eod wrap"
grep -q "start eod (kit-wrap, no model)" "$LOG" && grep -q "end eod rc=0" "$LOG" \
  && ok "eod: logged as a run, for the reliability report" || bad "eod log lines"
cat > "$KIT/.install/shared/bin/kit-cost" <<'KC'
import sys
if sys.argv[1:2] == ["check"]:
    print("stop 97%; budget 100")
KC
fresh; rm -f "$EOD"; run eod
[ -f "$EOD" ] && ! grep -q "eod run skipped" "$LOG" && ok "eod: the wrap still comes at the budget's stop level (it costs nothing)" \
  || bad "eod at stop level"
rm -f "$KIT/.install/shared/bin/kit-cost"
printf 'OUTLOOK_CHECK="off"\nEOD_MODEL="on"\n' > "$M/config"
fresh; rm -f "$EOD"; run eod
[ -f "$S/claude-args.txt" ] && grep -q "end-of-day wrap-up" "$S/claude-args.txt" && ok "eod: EOD_MODEL=on runs Claude with prompt-eod.md" \
  || bad "eod model run"
printf 'OUTLOOK_CHECK="off"\nEOD="off"\n' > "$M/config"
fresh; run eod
[ ! -f "$S/claude-args.txt" ] && ! grep -q "start eod" "$LOG" 2>/dev/null && ok "eod: EOD=off skips it" || bad "eod off"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
mv "$KIT/.install/shared/bin/kit-wrap" "$S/kit-wrap.saved"
printf 'raise SystemExit(4)\n' > "$KIT/.install/shared/bin/kit-wrap"
fresh; run eod
grep -q "end eod rc=4" "$LOG" && grep -q "the failure notice couldn't be sent" "$LOG" && ok "eod: a failed wrap is logged and noticed" || bad "eod failure"
mv "$S/kit-wrap.saved" "$KIT/.install/shared/bin/kit-wrap"
grep -q '<integer>5</integer><key>Hour</key><integer>15</integer>' "$HERE/platform/mac/morning/com.USER.kit.eod.plist.template" \
  && ok "eod: Friday's wrap is at 15:30 in the job template" || bad "eod Friday time"

# ---- PPM Express pulse on the chosen day's morning brief -------------------------------------------------
cat > "$KIT/.install/shared/bin/kit-ppmx" <<'KP'
import sys
print("PPM Express pulse")
print("[work] args: " + " ".join(sys.argv[1:]))
KP
printf 'OUTLOOK_CHECK="off"\nPPMX_PULSE="on"\nPPMX_PULSE_DAY="%s"\n' "$(date +%u)" > "$M/config"
fresh; run morning
grep -q "args: pulse --brief --save" "$KIT/briefs/extra-ppmx-pulse.txt" 2>/dev/null \
  && ok "pulse: on its day, the morning brief gets kit-ppmx pulse --brief --save" || bad "pulse on its day"
printf 'OUTLOOK_CHECK="off"\nPPMX_PULSE="on"\nPPMX_PULSE_DAY="%s"\n' "$(( $(date +%u) % 7 + 1 ))" > "$M/config"
fresh; rm -f "$KIT/briefs/extra-ppmx-pulse.txt"; run morning
[ ! -f "$KIT/briefs/extra-ppmx-pulse.txt" ] && ok "pulse: not on other days" || bad "pulse on another day"
printf 'OUTLOOK_CHECK="off"\nPPMX_PULSE_DAY="%s"\n' "$(date +%u)" > "$M/config"
fresh; rm -f "$KIT/briefs/extra-ppmx-pulse.txt"; run morning
[ ! -f "$KIT/briefs/extra-ppmx-pulse.txt" ] && ok "pulse: off unless PPMX_PULSE=on" || bad "pulse default off"

# ---- the team feedback log's lines, when it has people on it -----------------------------------------------
cat > "$KIT/.install/shared/bin/kit-feedback" <<'KF'
import sys
print("Team feedback")
print("[work] args: " + " ".join(sys.argv[1:]))
KF
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; run morning
[ ! -f "$KIT/briefs/extra-feedback.txt" ] && ok "feedback: nothing without a feedback log" || bad "feedback without a log"
mkdir -p "$KIT/feedback"; echo '{"people": {}}' > "$KIT/feedback/people.json"
fresh; run morning
grep -q "args: brief morning" "$KIT/briefs/extra-feedback.txt" 2>/dev/null \
  && ok "feedback: the morning brief gets kit-feedback brief morning" || bad "feedback in the morning brief"
fresh; run weekly
grep -q "args: brief weekly" "$KIT/briefs/extra-feedback.txt" 2>/dev/null \
  && ok "feedback: the weekly review gets kit-feedback brief weekly" || bad "feedback in the weekly review"
rm -rf "$KIT/feedback" "$KIT/.install/shared/bin/kit-feedback"

# ---- the author's desk, when there are books on file -------------------------------------------------------
cat > "$KIT/.install/shared/bin/kit-author" <<'KA'
import sys
print("Author (personal)")
print("args: " + " ".join(sys.argv[1:]))
KA
fresh; run morning
[ ! -f "$KIT/briefs/extra-author.txt" ] && ok "author: nothing without books" || bad "author without books"
mkdir -p "$KIT/author"; echo '{"books": []}' > "$KIT/author/books.json"
fresh; run weekly
grep -q "args: brief weekly" "$KIT/briefs/extra-author.txt" 2>/dev/null \
  && ok "author: the weekly review gets kit-author brief weekly" || bad "author in the weekly review"
rm -rf "$KIT/author" "$KIT/.install/shared/bin/kit-author"
# ---- errands and the meeting quorum, each once its own file is there (1.8.46) --------------------------------
printf 'import sys\nprint("Errands (personal)")\nprint("args: " + " ".join(sys.argv[1:]))\n' > "$KIT/.install/shared/bin/kit-errands"
had_mp=""; [ -f "$KIT/.install/shared/bin/kit-meetprep" ] && { had_mp=1; cp "$KIT/.install/shared/bin/kit-meetprep" "$KIT/.mp-kept"; }
printf 'import sys\nprint("Quorum [work]")\nprint("args: " + " ".join(sys.argv[1:]))\n' > "$KIT/.install/shared/bin/kit-meetprep"
fresh; run morning
{ [ ! -f "$KIT/briefs/extra-errands.txt" ] && [ ! -f "$KIT/briefs/extra-quorum.txt" ]; } \
  && ok "errands and quorum: nothing without a list" || bad "errands or quorum without a list"
mkdir -p "$KIT/memory/context"; echo '{}' > "$KIT/errands.json"; echo '## Meetings' > "$KIT/memory/context/quorum.md"
fresh; run morning
{ grep -q "args: brief" "$KIT/briefs/extra-errands.txt" && grep -q "args: --quorum --brief --days 7" "$KIT/briefs/extra-quorum.txt"; } 2>/dev/null \
  && ok "errands and quorum: the morning brief gets both" || bad "errands or quorum in the morning brief"
rm -f "$KIT/errands.json" "$KIT/memory/context/quorum.md" "$KIT/.install/shared/bin/kit-errands" "$KIT/.install/shared/bin/kit-meetprep"
[ -n "$had_mp" ] && mv "$KIT/.mp-kept" "$KIT/.install/shared/bin/kit-meetprep"
rm -f "$KIT/.install/shared/bin/kit-ppmx"

# ---- Monthly architecture digest on the first weekly review of the month ---------------------------------------------
cat > "$KIT/.install/shared/bin/kit-digest" <<'KD'
import sys
print("Architecture digest, last month")
print("[work] args: " + " ".join(sys.argv[1:]))
KD
printf 'OUTLOOK_CHECK="off"\nARCH_DIGEST="on"\nARCH_DIGEST_WHEN="every-run"\n' > "$M/config"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; run weekly
grep -q "args: --write --month last --brief" "$KIT/briefs/extra-arch-digest.txt" 2>/dev/null \
  && ok "digest: the weekly review gets kit-digest --write --month last --brief" || bad "digest on a weekly review"
# The day of the month comes from a stand-in date (run.sh puts ~/.local/bin first on its PATH).
cat > "$S/home/.local/bin/date" <<'FD'
#!/bin/bash
[ "$1" = "+%d" ] && [ -n "${FAKE_DAY:-}" ] && { echo "$FAKE_DAY"; exit 0; }
exec /bin/date "$@"
FD
chmod +x "$S/home/.local/bin/date"
printf 'OUTLOOK_CHECK="off"\nARCH_DIGEST="on"\n' > "$M/config"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; KIT_TODAY=2026-12-03 FAKE_DAY=03 run weekly
[ -s "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: on the first weekly review of the month (day 3)" || bad "digest in the first week"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; KIT_TODAY=2026-12-08 FAKE_DAY=08 run weekly
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: not after the month's first week (day 8)" || bad "digest after the first week"
rm -f "$S/home/.local/bin/date"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; run morning
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: never in the morning brief" || bad "digest in the morning brief"
printf 'OUTLOOK_CHECK="off"\nARCH_DIGEST_WHEN="every-run"\n' > "$M/config"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; run weekly
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && ok "digest: off unless ARCH_DIGEST=on" || bad "digest default off"
printf 'raise SystemExit(3)\n' > "$KIT/.install/shared/bin/kit-digest"
printf 'OUTLOOK_CHECK="off"\nARCH_DIGEST="on"\nARCH_DIGEST_WHEN="every-run"\n' > "$M/config"
fresh; rm -f "$KIT/briefs/extra-arch-digest.txt"; run weekly
[ ! -f "$KIT/briefs/extra-arch-digest.txt" ] && grep -q "start weekly" "$LOG" \
  && ok "digest: a failed digest leaves no section and the review still runs" || bad "digest failure"
rm -f "$KIT/.install/shared/bin/kit-digest"

# ---- connection check: probes ANTHROPIC_BASE_URL, through HTTPS_PROXY ---------------------------
printf '#!/bin/bash\nprintf "%%s\\n" "$@" > "%s/curl-args.txt"\nexit 0\n' "$S" > "$S/home/.local/bin/curl"
chmod +x "$S/home/.local/bin/curl"
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
fresh; CONNECTION_CHECK=on ANTHROPIC_BASE_URL="https://llm-gateway.example.test" HTTPS_PROXY="http://proxy.example.test:8080" run morning
grep -qx "https://llm-gateway.example.test" "$S/curl-args.txt" && ok "connection check probes ANTHROPIC_BASE_URL" \
  || { bad "probe URL"; cat "$S/curl-args.txt"; }
grep -A1 -x -- "--proxy" "$S/curl-args.txt" | grep -qx "http://proxy.example.test:8080" \
  && ok "connection check goes through HTTPS_PROXY" || bad "probe proxy"
fresh; env -u ANTHROPIC_BASE_URL -u HTTPS_PROXY -u https_proxy CONNECTION_CHECK=on HOME="$S/home" zsh "$HERE/platform/mac/morning/run.sh" morning >/dev/null 2>&1
grep -qx "https://api.anthropic.com" "$S/curl-args.txt" && ! grep -qx -- "--proxy" "$S/curl-args.txt" \
  && ok "with neither set: api.anthropic.com, no proxy" || { bad "default probe"; cat "$S/curl-args.txt"; }
rm -f "$S/home/.local/bin/curl"

# ---- 1.8.29: what each brief hook did, and Kit's own parts of the brief (kit-briefprep) ------------------------------
printf 'OUTLOOK_CHECK="off"\n' > "$M/config"
rm -rf "$KIT/.install/brief.d"; mkdir -p "$KIT/.install/brief.d" "$KIT/.install/shared/bin"
for f in kit-briefprep kit-sections kit-unsent kit-approvals kit-changes kit-tuning kit-textaudit kit-audience kit-hooks; do
  cp "$HERE/shared/bin/$f" "$KIT/.install/shared/bin/"; done
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/bin/kit-briefprep shared/bin/kit-sections shared/bin/kit-unsent shared/bin/kit-approvals shared/bin/kit-changes shared/bin/kit-tuning shared/bin/kit-textaudit shared/bin/kit-audience shared/bin/kit-hooks
for f in kit_sections.py kit_texts.py kit_tuning.py kit_audience.py kit_daily.py kit_calcache.py kit_commitments.py kit_promisestore.py \
         kit_ledger.py kit_job.py; do cp "$HERE/shared/$f" "$KIT/.install/shared/"; done
printf '#!/bin/sh\necho "Good hook"\necho "- a line"\n' > "$KIT/.install/brief.d/10-good"
printf '#!/bin/sh\nexit 0\n' > "$KIT/.install/brief.d/20-empty"
printf '#!/bin/sh\nexit 4\n' > "$KIT/.install/brief.d/30-broken"
printf '#!/bin/sh\necho off\n' > "$KIT/.install/brief.d/40-off"
chmod +x "$KIT/.install/brief.d/10-good" "$KIT/.install/brief.d/20-empty" "$KIT/.install/brief.d/30-broken"
printf 'An evening text that failed\n' > "$KIT/briefs/unsent-eod.txt"
printf 'import sys\nsys.exit(0)\n' > "$KIT/.install/shared/deliver.py"     # a delivery that goes
TD=$(date +%Y-%m-%d)
fresh; FAKE_EXEC="printf '# Morning brief\\n\\n## Calendar\\n\\n- standup\\n' > '$KIT/briefs/$TD.md'" run morning
T="$KIT/briefs/sections-morning.tsv"
TAB=$(printf '\t')                     # a literal tab: macOS's grep has no -P
grep -q "^10-good${TAB}ok${TAB}" "$T" && grep -q "^20-empty${TAB}empty${TAB}" "$T" \
  && grep -q "^30-broken${TAB}failed${TAB}exit 4\$" "$T" \
  && grep -q "^40-off${TAB}off${TAB}" "$T" && ok "1.8.29: each hook's outcome is recorded (ok, empty, failed, off)" \
  || { bad "hook outcomes"; cat "$T"; }
[ -s "$KIT/.install/logs/hooks.jsonl" ] && grep -q '"hook": "10-good"' "$KIT/.install/logs/hooks.jsonl" \
  && ok "1.8.42: kit-hooks ran them, and timed each one" || bad "kit-hooks timings"
grep -q "Texts that didn't go" "$KIT/briefs/extra-unsent.txt" 2>/dev/null \
  && ok "1.8.29: before the model, Kit's own sections are written (texts that didn't go)" || bad "briefprep before"
grep -q "^## Not in this brief" "$KIT/briefs/$TD.md" && grep -q "30-broken: its hook failed (exit 4)" "$KIT/briefs/$TD.md" \
  && ok "1.8.29: after the model, the brief says what's missing and why" || { bad "not in this brief"; cat "$KIT/briefs/$TD.md"; }
[ -f "$KIT/briefs/preview-morning.md" ] && ok "1.8.29: the audience preview is written before delivery" || bad "preview"
[ -f "$KIT/.install/state/sections-last-morning.json" ] && grep -q '"10-good"' "$KIT/.install/state/sections-last-morning.json" \
  && ok "1.8.29: once the brief went, its sections are kept for the next one" || bad "sections kept"
rm -rf "$KIT/.install/brief.d" "$KIT/briefs/unsent-eod.txt" "$KIT/.install/shared/deliver.py"
for f in kit-briefprep kit-sections kit-unsent kit-approvals kit-changes kit-tuning kit-textaudit kit-audience kit-hooks; do
  rm -f "$KIT/.install/shared/bin/$f"; done

echo "run.sh tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
