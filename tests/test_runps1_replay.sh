#!/bin/bash
# The Windows runner, continued (see test_runps1.sh): the scheduled tasks, preflight, the step record and replay mode (kit-replay),
# and Kit's own parts of the brief (kit-briefprep).
#   bash tests/test_runps1_replay.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$HERE/tests/runps1_common.sh"

# ---- Task Scheduler: the end-of-day task ------------------------------------------------------------------
RT="$HERE/platform/windows/morning/register-tasks.ps1"
grep -q '"Kit End of Day"' "$RT" && grep -q '"Kit End of Day"' "$HERE/platform/windows/morning/unregister-tasks.ps1" \
  && ok "tasks: the end-of-day task is registered and removed" || bad "eod task"
grep -A6 '"Kit End of Day"' "$RT" | grep -q '5:30pm' && grep -A6 '"Kit End of Day"' "$RT" | grep -q '3:30pm' \
  && grep -A6 '"Kit End of Day"' "$RT" | grep -q '"eod"' && ok "tasks: eod at 17:30 Mon-Thu and 15:30 Fri" || bad "eod task times"

# ---- Task Scheduler: register-tasks.ps1 run against stand-in ScheduledTasks cmdlets -------------------------
mkdir -p "$KIT/.install/platform/windows/morning"; touch "$KIT/.install/platform/windows/morning/run.ps1"
cat > "$S/fake-tasks.ps1" <<'PS'
$global:KitTasks = [System.Collections.Generic.List[object]]::new()
function New-ScheduledTaskPrincipal { [pscustomobject]@{} }
function New-ScheduledTaskSettingsSet { [pscustomobject]@{ ExecutionTimeLimit = "" } }
function New-ScheduledTaskAction { param($Execute, $Argument, $WorkingDirectory) [pscustomobject]@{ Argument = $Argument } }
function New-ScheduledTaskTrigger {
    param([switch]$Weekly, [switch]$Daily, [switch]$Once, [switch]$AtLogOn, $DaysOfWeek, $At, $RepetitionInterval, $RepetitionDuration)
    [pscustomobject]@{ Days = (@($DaysOfWeek) -join ","); At = "$At"
        Repetition = [pscustomobject]@{ Interval = "$RepetitionInterval"; Duration = "$RepetitionDuration" } }
}
function Unregister-ScheduledTask { }
function Register-ScheduledTask {
    param($TaskName, $TaskPath, $Action, $Trigger, $Principal, $Settings, $Description)
    $global:KitTasks.Add([pscustomobject]@{ Name = $TaskName; Argument = $Action.Argument
        Triggers = @($Trigger | ForEach-Object { "$($_.Days)@$($_.At) every $($_.Repetition.Interval) for $($_.Repetition.Duration)" }) })
}
& $env:RT | Out-Null
$global:KitTasks | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $env:OUT -Encoding UTF8
PS
USERPROFILE="$S/home" RT="$HERE/platform/windows/morning/register-tasks.ps1" OUT="$S/tasks.json" pwsh -NoProfile -File "$S/fake-tasks.ps1" >/dev/null 2>&1
python3 - "$S/tasks.json" "$S/meetprep-cmd.txt" > "$S/tasks-check.txt" <<'PY'
import json, sys
t = {x["Name"]: x for x in json.load(open(sys.argv[1], encoding="utf-8-sig"))}
mp, eod = t.get("Kit Meeting Prep", {}), t.get("Kit End of Day", {})
print("meetprep-trigger", mp.get("Triggers"))
print("eod-trigger", eod.get("Triggers"))
arg = mp.get("Argument", "")
open(sys.argv[2], "w").write(arg.split("-Command ", 1)[-1])
print("meetprep-arg", arg)
PY
grep -qF "meetprep-trigger ['Monday,Tuesday,Wednesday,Thursday,Friday@7:00am every 00:30:00 for 11:01:00']" "$S/tasks-check.txt" \
  && ok "tasks: meeting prep runs weekdays every 30 min from 07:00 to 18:00" || bad "meetprep trigger: $(grep meetprep-trigger "$S/tasks-check.txt")"
grep -qF "eod-trigger ['Monday,Tuesday,Wednesday,Thursday@5:30pm every  for ', 'Friday@3:30pm every  for ']" "$S/tasks-check.txt" \
  && ok "tasks: the end-of-day task's triggers, as registered" || bad "eod triggers: $(grep eod-trigger "$S/tasks-check.txt")"
grep -q "kit-meetprep' --from-config --minutes 45" "$S/tasks-check.txt" && grep -q "PAUSED" "$S/tasks-check.txt" \
  && ok "tasks: meeting prep runs kit-meetprep --from-config --minutes 45, unless paused" || bad "meetprep action"
# The task's command itself, run with a stand-in py: it runs kit-meetprep, and nothing while Kit is paused.
printf '#!/bin/bash\nprintf "%%s\\n" "$@" > "%s/py-args.txt"\n' "$S" > "$S/bin/py"; chmod +x "$S/bin/py"
rm -f "$S/py-args.txt"; PATH="$S/bin:$PATH" pwsh -NoProfile -Command "$(cat "$S/meetprep-cmd.txt")" >/dev/null 2>&1
grep -qx -- "--from-config" "$S/py-args.txt" 2>/dev/null && grep -qx -- "-3" "$S/py-args.txt" && ok "tasks: the meeting prep command runs (py -3)" || bad "meetprep command run"
echo testing > "$KIT/.install/PAUSED"; rm -f "$S/py-args.txt"
PATH="$S/bin:$PATH" pwsh -NoProfile -Command "$(cat "$S/meetprep-cmd.txt")" >/dev/null 2>&1
[ ! -f "$S/py-args.txt" ] && ok "tasks: the meeting prep command does nothing while Kit is paused" || bad "meetprep while paused"
rm -f "$KIT/.install/PAUSED" "$S/bin/py"
grep -q '"Kit Meeting Prep"' "$HERE/platform/windows/morning/unregister-tasks.ps1" && ok "tasks: unregister-tasks.ps1 removes meeting prep" || bad "meetprep unregister"

# ---- preflight.ps1: its paid login check asks for JSON and goes in the cost ledger -----------------------
mkdir -p "$S/pfbin"
cat > "$S/pfbin/claude" <<'SH'
#!/bin/bash
printf "%s\n" "$@" > "$PF_ARGS"
if [ -n "${PF_LOGGED_OUT:-}" ]; then echo "Not logged in · Please run /login" >&2; exit 1; fi
echo '{"type":"result","result":"OK","total_cost_usd":0.0004,"usage":{},"modelUsage":{"claude-haiku-4":{"costUSD":0.0004,"inputTokens":12,"outputTokens":2}}}'
SH
chmod +x "$S/pfbin/claude"
PFLOG="$KIT/.install/logs/preflight.log"
pf() { USERPROFILE="$S/home" KIT_DIR="$KIT" PF_ARGS="$S/pf-args.txt" PATH="$S/pfbin:$PATH" pwsh -NoProfile -File "$HERE/platform/windows/morning/preflight.ps1" >/dev/null 2>&1; }
rm -f "$LEDGER" "$PFLOG"; printf 'DELIVERY="local"\n' > "$M/config"
pf
grep -A1 -x -- "--output-format" "$S/pf-args.txt" | grep -qx json && ok "preflight: the login check asks for JSON output" || bad "preflight json"
grep -q '"mode": "preflight"' "$LEDGER" 2>/dev/null && ok "preflight: its paid check is in the cost ledger" || bad "preflight ledger"
grep -q "login ok" "$PFLOG" 2>/dev/null && ok "preflight: still reads the OK from the JSON" || bad "preflight ok: $(tail -1 "$PFLOG" 2>/dev/null)"
! grep -qi "kit-catalog" "$HERE/platform/windows/morning/preflight.ps1" && ok "preflight: no kit-catalog call" || bad "preflight kit-catalog"
PF_LOGGED_OUT=1 pf
grep -q "LOGGED OUT: Not logged in" "$PFLOG" 2>/dev/null && ok "preflight: a lapsed login is still caught" || bad "preflight logged out: $(tail -1 "$PFLOG" 2>/dev/null)"
ls "$KIT/.install/logs/".preflight-* >/dev/null 2>&1 && bad "preflight: temp files left" || ok "preflight: no temp files left"
rm -f "$LEDGER" "$KIT/.install/logs/login-lapsed"

# ---- the step record and kit-replay's runner mode (run.ps1 replay) ------------------------------------------
cp "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs}.py "$HERE/shared/kit_steps.py" "$KIT/.install/shared/"
cp "$HERE/shared/morning/prompt-replay.md" "$M/"
printf 'DELIVERY="local"\nRUN_ALERTS="off"\n' > "$M/config"
TD=$(date +%Y-%m-%d); REC="$KIT/.install/logs/steps/$TD-morning.jsonl"
rm -f "$REC"; fresh; run morning
grep -q '"step": "model", "status": "ok"' "$REC" 2>/dev/null && grep -q '"step": "delivery"' "$REC" \
  && ok "steps: the morning run records the model run and delivery" || bad "steps record: $(cat "$REC" 2>/dev/null)"
n_before=$(wc -l < "$REC" | tr -d ' '); rm -f "$S/claude-args.txt" "$KIT/.install/logs/"*.done
printf 'import sys\nprint("kit-dates " + " ".join(sys.argv[1:]))\n' > "$KIT/.install/shared/bin/kit-dates"; echo '{}' > "$KIT/dates.json"
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="dates" KIT_REPLAY_MODEL="" run replay
tail -n +$((n_before + 1)) "$REC" | grep -q '"step": "dates".*"replay": true' && ok "replay: reruns a runner step into the run's record" \
  || bad "replay dates: $(tail -2 "$REC")"
grep -qx "kit-dates brief" "$KIT/briefs/dates.txt" 2>/dev/null && ok "replay: dates rerun without --queue, so no to-dos twice" \
  || bad "replay dates flag: $(cat "$KIT/briefs/dates.txt" 2>/dev/null)"
[ ! -f "$S/claude-args.txt" ] && ok "replay: no model run when only the runner's steps are asked for" || bad "replay ran claude"
tail -n +$((n_before + 1)) "$REC" | grep -q '"step": "delivery"' && bad "replay delivered" || ok "replay: delivers nothing"
ls "$KIT/.install/logs/"*.done >/dev/null 2>&1 && bad "replay left a done marker" || ok "replay: leaves no done marker"
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="" KIT_REPLAY_MODEL="model" \
  KIT_REPLAY_ADDENDUM="$KIT/briefs/$TD-replay.md" run replay
grep -qx -- "--disallowedTools" "$S/claude-args.txt" 2>/dev/null && grep -q "Steps to redo: model" "$S/claude-args.txt" \
  && ok "replay: the model's part runs with the deny list and the replay prompt" || bad "replay model args"
tail -1 "$REC" | grep -q '"step": "model", "status": "failed".*no addendum.*"replay": true' \
  && ok "replay: a model run that writes no addendum is recorded as failed" || bad "replay model record: $(tail -1 "$REC")"
mkdir -p "$KIT/.install/logs/.run.lock"; echo $$ > "$KIT/.install/logs/.run.lock/pid"; echo weekly > "$KIT/.install/logs/.run.lock/mode"
date +%s > "$KIT/.install/logs/.run.lock/started"
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="health" KIT_REPLAY_MODEL="" run replay
tail -1 "$REC" | grep -q '"step": "replay", "status": "skipped"' && ok "replay: skipped and recorded while another run holds the lock" \
  || bad "replay lock: $(tail -1 "$REC")"
rm -rf "$KIT/.install/logs/.run.lock" "$KIT/dates.json" "$KIT/.install/shared/bin/kit-dates"
# 1.8.9: at the budget's stop level a morning replay still runs (essential, like the morning brief); a weekly one is
# skipped. A resend (KIT_REPLAY_RESEND=1) redoes only the delivery, from briefs/unsent-RUN.txt, with no model call.
echo "{\"date\":\"$(date +%Y-%m)-01T08:00:00\",\"mode\":\"morning\",\"cost_usd\":96}" > "$LEDGER"
printf 'DELIVERY="local"\nRUN_ALERTS="off"\nCOST_BUDGET_MONTHLY="100"\n' > "$M/config"
printf 'import sys\nprint("kit-dates " + " ".join(sys.argv[1:]))\n' > "$KIT/.install/shared/bin/kit-dates"; echo '{}' > "$KIT/dates.json"
n_before=$(wc -l < "$REC" | tr -d ' ')
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="dates" KIT_REPLAY_MODEL="" run replay
tail -n +$((n_before + 1)) "$REC" | grep -q '"step": "dates", "status": "ok".*"replay": true' \
  && ok "replay: a morning replay still runs at the budget's stop level" || bad "replay at stop: $(tail -2 "$REC")"
WREC="$KIT/.install/logs/steps/$TD-weekly.jsonl"; rm -f "$WREC"
KIT_REPLAY_RUN=weekly KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="dates" KIT_REPLAY_MODEL="" run replay
grep -q '"step": "replay", "status": "skipped".*budget' "$WREC" 2>/dev/null && ! grep -q '"step": "dates"' "$WREC" \
  && ok "replay: a weekly replay is skipped at the stop level" || bad "weekly replay at stop: $(cat "$WREC" 2>/dev/null)"
printf 'Kit unsent text\n' > "$KIT/briefs/unsent-morning.txt"; rm -f "$S/claude-args.txt"
printf 'Kit unsent, work side\n' > "$KIT/briefs/unsent-morning-work.txt"
printf 'Kit unsent, personal side\n' > "$KIT/briefs/unsent-morning-personal.txt"
n_before=$(wc -l < "$REC" | tr -d ' ')
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="" KIT_REPLAY_MODEL="" KIT_REPLAY_RESEND=1 run replay
tail -n +$((n_before + 1)) "$REC" | grep -q '"step": "delivery", "status": "delivered".*resent.*"replay": true' \
  && [ ! -f "$KIT/briefs/unsent-morning.txt" ] && [ -f "$KIT/briefs/resent-morning-$TD.txt" ] \
  && ok "resend: delivers the saved text, records it, and moves it aside" || bad "resend: $(tail -2 "$REC")"
[ ! -f "$KIT/briefs/unsent-morning-work.txt" ] && [ ! -f "$KIT/briefs/unsent-morning-personal.txt" ] \
  && [ -f "$KIT/briefs/resent-morning-$TD-work.txt" ] && [ -f "$KIT/briefs/resent-morning-$TD-personal.txt" ] \
  && ok "resend: moves the text's work and personal versions aside with it (1.8.10)" \
  || bad "resend split copies: $(ls "$KIT/briefs" | grep sent-morning | tr '\n' ' ')"
[ ! -f "$S/claude-args.txt" ] && ok "resend: no model call, even at the budget's stop level" || bad "resend ran claude"
n_before=$(wc -l < "$REC" | tr -d ' ')
KIT_REPLAY_RUN=morning KIT_REPLAY_DATE="$TD" KIT_REPLAY_SHELL="" KIT_REPLAY_MODEL="" KIT_REPLAY_RESEND=1 run replay
tail -n +$((n_before + 1)) "$REC" | grep -q '"step": "delivery", "status": "failed".*no saved text' \
  && ok "resend: with no saved text it records a failure and delivers nothing" || bad "resend no text: $(tail -1 "$REC")"
rm -f "$LEDGER" "$WREC" "$KIT/briefs/resent-morning-$TD.txt" "$KIT/briefs/resent-morning-$TD-work.txt" \
  "$KIT/briefs/resent-morning-$TD-personal.txt" "$KIT/dates.json" "$KIT/.install/shared/bin/kit-dates"

# ---- 1.8.29: Kit's own parts of the brief (kit-briefprep) ------------------------------------------------------------
printf 'OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\n' > "$M/config"
rm -rf "$KIT/.install/brief.d"; mkdir -p "$KIT/.install/brief.d"
# with what they load, read from their own imports
python3 "$HERE/tests/kitbase.py" copy "$KIT/.install" shared/bin/{kit-briefprep,kit-sections,kit-unsent,kit-approvals,kit-changes,kit-tuning,kit-textaudit,kit-audience,kit-hooks} \
  shared/kit_{producers,pool,power,reuse,readtrace,call,pack,untrusted}.py
printf 'import sys\nsys.exit(4)\n' > "$KIT/.install/brief.d/broken.py"
printf 'An evening text that failed\n' > "$KIT/briefs/unsent-eod.txt"
printf 'import sys\nsys.exit(0)\n' > "$KIT/.install/shared/deliver.py"
rm -f "$KIT/.install/platform/windows/morning/test-run"
TD=$(date +%Y-%m-%d)
fresh; FAKE_EXEC="printf '# Morning brief\\n\\n## Calendar\\n\\n- standup\\n' > '$KIT/briefs/$TD.md'" run morning
[ -s "$KIT/.install/logs/hooks.jsonl" ] && grep -q '"hook": "broken.py"' "$KIT/.install/logs/hooks.jsonl" \
  && ok "1.8.42: kit-hooks ran them (by their kind), and timed each one" || bad "kit-hooks timings"
grep -q "Texts that didn't go" "$KIT/briefs/extra-unsent.txt" 2>/dev/null \
  && ok "1.8.29: before the model, Kit's own sections are written (texts that didn't go)" || bad "briefprep before"
grep -q "^## Not in this brief" "$KIT/briefs/$TD.md" && grep -q "broken.py: its hook failed (exit 4)" "$KIT/briefs/$TD.md" \
  && ok "1.8.29: after the model, the brief says what's missing and why" || { bad "not in this brief"; cat "$KIT/briefs/$TD.md"; }
[ -f "$KIT/briefs/preview-morning.md" ] && ok "1.8.29: the audience preview is written before delivery" || bad "preview"
[ -f "$KIT/.install/state/sections-last-morning.json" ] \
  && ok "1.8.29: once the brief went, its sections are kept for the next one" || bad "sections kept"
rm -rf "$KIT/.install/brief.d" "$KIT/briefs/unsent-eod.txt" "$KIT/.install/shared/deliver.py"
for f in kit-briefprep kit-sections kit-unsent kit-approvals kit-changes kit-tuning kit-textaudit kit-audience kit-hooks; do
  rm -f "$KIT/.install/shared/bin/$f"; done

echo "run.ps1 tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
