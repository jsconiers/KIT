#!/bin/zsh
# Kit's scheduled runs, started by launchd:
#   run.sh          morning brief (weekdays 7:45, delivered by 8:00)
#   run.sh weekly   weekly review (Monday 6:30)
#   run.sh worklist proposed work list for the owner to approve (Monday to Thursday 9:00)
#   run.sh eod      end-of-day wrap (Monday to Thursday 17:30, Friday 15:30): kit-wrap, no model call
#                   (EOD_MODEL="on" uses Claude and prompt-eod.md instead; EOD="off" skips it)
# With DEMAND_REFRESH="on", the weekly review also has the demand tracker re-check the demands in
# its register (demand_refresh.py, prompt-demand-refresh.md); off by default.
# With TICKET_WATCH="on", the morning brief also has the gateway check your service-management tickets and
# reports what changed (ticket_watch.py, prompt-tickets.md, kit-tickets); off by default.
# With REG_WATCH="on", the first weekly review of each month also has the researcher write a
# monthly regulatory watch (reg_watch.py, prompt-reg-watch.md); off by default.
# With ARCH_DIGEST="on", the first weekly review of each month also has kit-digest draft last month's
# architecture digest for your edit (no model call); off by default.
# Nothing runs while Kit is paused (kit-pause). Before the morning and weekly runs, kit-outlook
# checks that Outlook answers, calendar included (set OUTLOOK_CHECK="off" in the config to skip it), and
# with OUTLOOK_RECOVER="restart" restarts a hung Outlook once a day; kit-calcache keeps a copy of the
# calendar for the mornings Outlook doesn't answer (CALENDAR_CACHE="off" to skip it).
# Every run records its estimated cost in .install/logs/cost.jsonl (kit-cost). With
# COST_BUDGET_MONTHLY set, runs other than COST_ESSENTIAL_MODES skip once COST_STOP_PCT of the
# budget is used, and the brief says how much is used from COST_WARN_PCT on.
#   run.sh open     post-open read (weekdays 9:45)               optional extra for a trading setup
#   run.sh journal  trade journal after the close (weekdays 16:20) optional extra for a trading setup
# The open and journal runs are optional: install their launchd jobs only if you trade.
#   run.sh NAME     a run of your own: its prompt is .install/prompts/prompt-NAME.md (kept out of the
#                   shared package), its short text briefs/NAME-text.txt, and its extra tools
#                   ALLOW_TOOLS_<NAME> in the config (any run's extra tools can go there, too).
# Before the morning brief and the weekly review, run.sh writes briefs/dates.txt (kit-dates),
# briefs/renewals.txt (kit-expiry brief) and, for the review, briefs/renewals-missing.txt, with no
# model call; the morning run also adds a to-do for each date or renewal that needs one. Each
# executable in .install/brief.d/ (your own hooks) prints a section to briefs/extra-<hook>.txt. A hook says who
# its section is for in a comment near its top (# kit-audience: work, mixed, personal, church, or care); one that
# doesn't say is left out of what's published for the phone while PUBLISH_PERSONAL is off (kit_audience, 1.8.25).
# To test a run without using up that day's run:
#   touch ~/Claude/Agents/kit/.install/platform/mac/morning/test-run
#   launchctl kickstart gui/$(id -u)/com.$USER.kit.morning      (or .open, .weekly)
# Settings live in .install/shared/morning/config: OWNER_NAME, SKIP_DAYS, BLOCK_TOOLS, and the
# delivery keys DELIVERY (local | outlook-drafts | outlook-review | imessage), or DELIVERY_PERSONAL
# and DELIVERY_WORK to split them, DELIVERY_EMAIL_TO, IMESSAGE_TO, IMESSAGE_TO_ALT. Change them
# with kit-settings. Delivery itself is shared/deliver.py; it never sends mail.
# Auto-retry (RETRY_ON, default on; RETRY_DELAY seconds, default 120): one retry after a failure that
# looks transient (overload, rate limit, network, an API 5xx or 529); never after a timeout or refusal.
# Run and cost alerts (RUN_ALERTS, default on): run_alerts.py, at the end of every run, raises and
# clears alerts for failing or overdue scheduled runs and for cost (see its header and kit-alerts).
# Degraded mode (DEGRADED_MODE, default on): at the budget's stop level, and whenever the morning
# model run fails or times out, kit-degraded writes the brief from Kit's files with no model call.
# Usage-limit guard (USAGE_LIMIT_GUARD, default on): when a run fails because Claude's usage limit is
# reached ("You will regain access on ..."), kit_limits.py records it in .install/logs/usage-limit.json;
# until the reset, model runs skip (one notice per lapse) and the morning brief is written by
# kit-degraded. A known reset clears itself; an unknown one is tested once a day by preflight.sh.
# Connection check (CONNECTION_CHECK, default on; CONNECTION_WAIT seconds, default 300): when the
# API can't be reached, wait for the network, then skip the model run instead of retrying for an
# hour. The morning run still writes its degraded brief, and the run is logged as failed.
# Permissions: each run gets its own list of allowed tools and a deny list from kit_permissions.py, which
# takes back what the owner's own Claude Code rules allow but the run's job doesn't need (Kit's memory and
# instructions never; the queue, STATUS.md, and the owner's records unless the run declares them; see
# kit-permissions explain). If the list can't be built, the run doesn't start: the morning brief is written by
# kit-degraded instead, and any other run sends a notice.
# Step record (1.8.8): the morning brief and the weekly review record what each step did (kit_steps.py, in
# .install/logs/steps/), and kit-replay reruns only the ones that failed or were skipped: `run.sh replay`, started by
# kit-replay with KIT_REPLAY_DATE, KIT_REPLAY_RUN, KIT_REPLAY_SHELL, and KIT_REPLAY_MODEL, reruns the runner's own
# steps and, when the model's part failed, one focused model run that writes only an addendum. It never delivers,
# never waits for the lock (it's skipped and reported), and gets the replayed run's own permission lists.
# A morning replay counts as essential at the budget's stop level, as the morning brief does (1.8.9). With
# KIT_REPLAY_RESEND=1 (kit-replay --resend) it redoes only a failed delivery from briefs/unsent-RUN.txt, with no
# model call, through deliver.py (which never sends mail); since 1.8.10 the text's work and personal versions are
# kept beside it, so each side gets its own text again.
# One run at a time: a run that finds another still going after RUN_LOCK_WAIT seconds is skipped and reported,
# never run alongside it (the morning brief comes from kit-degraded instead).
MODE="${1:-morning}"
KIT="$HOME/Claude/Agents/kit"
MACDIR="$KIT/.install/platform/mac/morning"   # mac runner assets (test-run marker)
SHAREDIR="$KIT/.install/shared/morning"        # shared prompts + config
LOGDIR="$KIT/.install/logs"                    # OS-neutral run logs
NOW=$(date +%Y-%m-%dT%H:%M:%S)                 # one look at the clock for the day, the weekday, and the hour (1.10)
TODAY="${NOW%%T*}"
LOG="$LOGDIR/$TODAY.log"
export KIT_SCHEDULED=1          # what these runs change is listed apart (kit-undo list --all)
export KIT_RUN_ID="$MODE-$(date +%Y%m%d-%H%M%S)"   # one name for all of this run's changes (kit-undo session --run; 1.9.3)
export PATH="$HOME/Claude/Agents/kit/.install/python:$HOME/.local/bin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
mkdir -p "$LOGDIR" "$KIT/briefs" "$KIT/journal"
# What Kit reads ahead and keeps overnight is a cache, and stays out of the folder's history (1.9.10): the run commits whatever isn't
# ignored, and the night's copies of the calendar and the inbox list had no ignore file of their own. New files only: what a
# history already holds isn't taken out of it here.
[ -d "$KIT/.install/cache" ] && [ ! -e "$KIT/.install/cache/.gitignore" ] && { print -r -- '*' > "$KIT/.install/cache/.gitignore"; } 2>/dev/null
[ -f "$SHAREDIR/config" ] && source "$SHAREDIR/config"
# What a run decides is decided in one place for this runner and Windows's (1.10; shared/kit_runner.py): the settings it goes by, whether it
# begins, what the budget means for it, and whether a failed try is made again. decide NAME ARG... asks, and leaves the answer in ANSWER.
# When that part is missing, breaks, takes over 20 seconds, or says something that isn't an answer, the log says so, and this run goes by
# the rules in own_start, own_budget, and own_retry below, which are 1.9.13's, for that and for everything after it.
RUNNER_PY="$KIT/.install/shared/kit_runner.py"; OWN_RULES=""
typeset -A ANSWER; NOTES=()
own_rules() {   # own_rules WHICH WHY: this run stops asking
  OWN_RULES=1; ANSWER=()
  echo "== $(date) kit_runner.py gave no answer this run can use ($1: $2), so the $MODE run goes by its own rules, as before 1.10" >> "$LOG"
  return 1
}
decide() {
  local out drc l told="$LOGDIR/.decide.$$"; local -a got
  ANSWER=(); NOTES=()
  [ -z "$OWN_RULES" ] || return 1
  if [ ! -f "$RUNNER_PY" ]; then own_rules "$1" "it isn't there"; return 1; fi
  out=$(perl -e 'alarm shift; exec @ARGV' "${KIT_TEST_DECIDE_LIMIT:-20}" python3 "$RUNNER_PY" "$@" 2> "$told"); drc=$?
  got=("${(@f)out}")
  if [ "$drc" -eq 0 ] && [ "${got[1]}" = "kit-runner 1 $1" ] && [ "${got[-1]}" = "end $(( ${#got} - 2 ))" ]; then
    for l in "${(@)got[2,-2]}"; do
      case "$l" in note$'\t'*) NOTES+=("${l#*$'\t'}") ;; *$'\t'*) ANSWER[${l%%$'\t'*}]="${l#*$'\t'}" ;; *) drc=bad ;; esac
    done
    if [ "$drc" = 0 ]; then rm -f "$told"; return 0; fi
  fi
  case "$drc" in 142) l="it took too long" ;; 0|bad) l="that isn't an answer" ;; *) l="exit $drc" ;; esac
  out=$(tail -n 1 "$told" 2>/dev/null | cut -c1-160); rm -f "$told"
  own_rules "$1" "$l${out:+, $out}"
}
SET_NUMBERS=(RUN_TIMEOUT RUN_TIMEOUT_WEEKLY RUN_TIMEOUT_WORKLIST RUN_TIMEOUT_EOD RUN_LOCK_WAIT RUN_LOCK_STALE RETRY_DELAY CONNECTION_WAIT
             CONNECTOR_CHECK_TIMEOUT CONNECTOR_FAIL_STREAK RUN_ALERTS_TIMEOUT CALENDAR_CACHE_TIMEOUT HOOK_TIMEOUT BRIEF_PREP_LIMIT)
SET_SWITCHES=(EOD RUN_TOGETHER RETRY_ON CONNECTION_CHECK DEGRADED_MODE USAGE_LIMIT_GUARD RUN_ALERTS OUTLOOK_CHECK CALENDAR_CACHE CONNECTOR_CHECK
              RUN_AWAKE EOD_MODEL QUIET_DAY AUDIO_BRIEF DEMAND_REFRESH TICKET_WATCH REG_WATCH)
settings_known() {   # every line of the answer is a setting this runner has, with a value it can have
  local k
  [ "${#ANSWER}" -gt 0 ] || return 1
  for k in "${(@k)ANSWER}"; do
    if (( ${SET_NUMBERS[(Ie)$k]} )); then [[ "${ANSWER[$k]}" == <-> ]] || return 1
    elif (( ${SET_SWITCHES[(Ie)$k]} )); then [[ "${ANSWER[$k]}" == (on|off) ]] || return 1
    else return 1; fi
  done
}
if decide settings --file "$SHAREDIR/config" --mode "$MODE"; then
  if settings_known; then
    for k in "${(@k)ANSWER}"; do typeset -g "$k=${ANSWER[$k]}"; done
    for k in "${NOTES[@]}"; do echo "== $(date) settings: $k" >> "$LOG"; done
  else own_rules settings "a setting it doesn't know"; fi
fi
# By its own rules a wait that isn't a number of seconds is the usual one: it never came to an end, so the run waited for good (1.10).
[[ -z "${RUN_LOCK_WAIT:-}" || "$RUN_LOCK_WAIT" == (|-)<-> ]] || RUN_LOCK_WAIT=1800
# Long-lived login (optional): a token from `claude setup-token`, stored in the login Keychain as
# "kit-claude-token" (security add-generic-password -U -s kit-claude-token -a "$USER" -w), keeps
# scheduled runs working when the interactive login lapses. preflight.sh uses it too.
if [ -z "${CLAUDE_CODE_OAUTH_TOKEN:-}" ]; then
  KIT_TOKEN=$(security find-generic-password -s kit-claude-token -w 2>/dev/null) \
    && [ -n "$KIT_TOKEN" ] && export CLAUDE_CODE_OAUTH_TOKEN="$KIT_TOKEN"
  unset KIT_TOKEN
fi

case "$MODE" in
  open)   PROMPT="$SHAREDIR/prompt-open.md";   TEXT="briefs/open-text.txt" ;;
  weekly) PROMPT="$SHAREDIR/prompt-weekly.md"; TEXT="briefs/weekly-text.txt" ;;
  journal) PROMPT="$SHAREDIR/prompt-journal.md"; TEXT="briefs/journal-text.txt" ;;
  worklist) PROMPT="$SHAREDIR/prompt-worklist.md"; TEXT="briefs/worklist-text.txt" ;;
  eod)    PROMPT="$SHAREDIR/prompt-eod.md"; TEXT="briefs/eod-text.txt" ;;
  replay) # kit-replay: rerun only what failed in a morning or weekly run; never delivers, never waits for the lock
          RR="${KIT_REPLAY_RUN:-}"; RD="${KIT_REPLAY_DATE:-}"
          PROMPT="$SHAREDIR/prompt-replay.md"; TEXT="briefs/replay-text.txt"; RUN_LOCK_WAIT=0 ;;
  *)      if [[ "$MODE" =~ ^[a-z][a-z0-9-]*$ ]] && [ -f "$KIT/.install/prompts/prompt-$MODE.md" ]; then
            PROMPT="$KIT/.install/prompts/prompt-$MODE.md"; TEXT="briefs/$MODE-text.txt"
          else
            MODE=morning; PROMPT="$SHAREDIR/prompt.md"; TEXT="briefs/latest-text.txt"
          fi ;;
esac
DONE="$LOGDIR/$TODAY.$MODE.done"
[ "$MODE" = "morning" ] && DONE="$LOGDIR/$TODAY.done"
# The step record (kit_steps.py): what each step of a morning or weekly run did, for kit-replay. A replay adds to
# the record of the run it replays. step_rec STEP STATUS [DETAIL]; it never fails the run.
STEPS_PY="$KIT/.install/shared/kit_steps.py"
REC_MODE="$MODE"; REC_DATE="$TODAY"; REC_FLAG=(); SELF_STEP="model"
if [ "$MODE" = "replay" ]; then REC_MODE="$RR"; REC_DATE="$RD"; REC_FLAG=(--replay); SELF_STEP="replay"; fi
# ESS_MODE: the mode the budget guard judges. A replay counts as the run it replays, so a morning replay is
# essential (COST_ESSENTIAL_MODES) like the morning brief. RESEND: kit-replay --resend (delivery only, no model).
ESS_MODE="$MODE"; RESEND=""
if [ "$MODE" = "replay" ]; then ESS_MODE="$RR"; [ "${KIT_REPLAY_RESEND:-}" = "1" ] && RESEND=1; fi
step_rec() {
  [[ "$REC_MODE" = (morning|weekly) ]] && [ -f "$STEPS_PY" ] || return 0
  python3 "$STEPS_PY" add --kit "$KIT" --mode "$REC_MODE" --date "$REC_DATE" --step "$1" --status "$2" \
    --detail "${3:-}" "${REC_FLAG[@]}" >/dev/null 2>> "$LOG" || true
}
# Whether this run begins (kit_runner.py start): Kit is paused, the run is switched off, a replay that wasn't asked for properly, the journal
# before the close, a test, a day in SKIP_DAYS, one of its kind done already today, a post-open read once it's stale.
TEST=""; START=""
own_start() {   # 1.9.13's rules
  # Kill switch: while kit-pause is on, no scheduled run starts (the test-run marker is left alone).
  if [ -f "$KIT/.install/PAUSED" ]; then
    echo "== $(date) $MODE run skipped: Kit is paused ($(head -1 "$KIT/.install/PAUSED")); kit-pause resume to restart" >> "$LOG"
    exit 0
  fi
  [ "$MODE" = "eod" ] && [ "${EOD:-on}" = "off" ] && exit 0
  if [ "$MODE" = "replay" ] && { [[ "$RR" != (morning|weekly) ]] || [[ "$RD" != [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] ]]; }; then
    echo "== $(date) replay run refused: KIT_REPLAY_RUN and KIT_REPLAY_DATE must be set (kit-replay sets them)" >> "$LOG"
    exit 2
  fi
  # The journal scores a finished session, so it never runs before the close, not even as a test.
  if [ "$MODE" = "journal" ] && [ $(date +%k) -lt 16 ]; then
    echo "== $(date) journal run skipped: before the close" >> "$LOG"
    exit 0
  fi
  if [ "$MODE" = "replay" ]; then
    :   # a replay is asked for in a session: no test marker, skip days, or once-a-day marker
  elif [ -f "$MACDIR/test-run" ]; then
    TEST="[Test] "
  else
    # Skip the days in SKIP_DAYS (date +%u: 1 = Monday ... 7 = Sunday); the weekly review keeps
    # its own schedule. One run of each kind a day, and no post-open read once it's stale.
    local d
    if [ "$MODE" != "weekly" ]; then
      for d in ${=SKIP_DAYS:-}; do [ "$(date +%u)" = "$d" ] && exit 0; done
    fi
    [ -f "$DONE" ] && exit 0
    if [ "$MODE" = "open" ] && [ $(date +%k) -ge 12 ]; then
      echo "== $(date) open run skipped: too late in the day" >> "$LOG"
      exit 0
    fi
  fi
}
start_known() {   # an answer that can be true: a skip says why, a test has its marker, and what's done today isn't begun again
  case "${ANSWER[do]:-}" in
    skip) [ -n "${ANSWER[say]:-}" ] ;;
    refuse) [ "$MODE" = "replay" ] && [ -n "${ANSWER[say]:-}" ] ;;
    run) if [ "$MODE" = "replay" ]; then [ "${ANSWER[test]:-}" = "no" ]
         elif [ -f "$MACDIR/test-run" ]; then [ "${ANSWER[test]:-}" = "yes" ]
         else [ "${ANSWER[test]:-}" = "no" ] && [ ! -f "$DONE" ]; fi ;;
    *) return 1 ;;
  esac
}
if decide start --kit "$KIT" --file "$SHAREDIR/config" --mode "$MODE" --now "$NOW"; then
  if start_known; then START="${ANSWER[do]}"; else own_rules start "it says ${ANSWER[do]:-nothing}, which can't be right"; fi
fi
case "$START" in
  skip)   echo "== $(date) ${ANSWER[say]}" >> "$LOG"; exit 0 ;;
  refuse) echo "== $(date) ${ANSWER[say]}" >> "$LOG"; exit 2 ;;
  run)    [ "${ANSWER[test]}" = "yes" ] && TEST="[Test] " ;;
  *)      own_start ;;
esac
[ -n "$TEST" ] && rm -f "$MACDIR/test-run"

# The rest day (REST_DAY, 1.8.18; kit-restday): a weekly review that starts during it waits for it to end, before
# taking the run lock (WEEKLY_AFTER_REST, on by default; a test run doesn't wait), and every run sends what was held
# during it as one text once it's over. Quiet hours (QUIET_HOURS, 1.8.23) hold texts the same way. No model call.
if { [ -n "${REST_DAY:-}" ] || [ -n "${QUIET_HOURS:-}" ]; } && [ -f "$KIT/.install/shared/bin/kit-restday" ] \
   && [ "$MODE" != "replay" ]; then
  if [ "$MODE" = "weekly" ] && [ -z "$TEST" ] && [ -n "${REST_DAY:-}" ]; then
    python3 "$KIT/.install/shared/bin/kit-restday" wait --max-hours 8 >> "$LOG" 2>&1 || true
  fi
  perl -e 'alarm shift; exec @ARGV' 120 python3 "$KIT/.install/shared/bin/kit-restday" release >> "$LOG" 2>&1 || true
fi

# The Mac stays awake while this run is going (1.10; RUN_AWAKE, on by default): caffeinate holds off sleep and ends when this run does, or after
# four hours. It can't hold a laptop whose lid is closed, or one running on its battery that is put to sleep by hand. What the Mac slept all
# the same is said in the log apart from the run's own time (slept, below), so a slow run isn't taken for one that waited on a sleeping Mac.
if [ "${RUN_AWAKE:-on}" != "off" ] && command -v caffeinate >/dev/null 2>&1; then
  caffeinate -i -s -t 14400 -w $$ >/dev/null 2>&1 &!
fi
MARK=""   # the Mac's two clocks as last read: one goes on while it sleeps, and one doesn't
slept() {
  if decide clock --since "$MARK"; then
    MARK="${ANSWER[mark]:-}"
    if [[ "${ANSWER[asleep]:-}" == <60-> ]]; then
      echo "== $(date) $MODE: asleep for $(( ANSWER[asleep] / 60 )) min while this run was going (${ANSWER[asleep]} s), which isn't counted as its work" >> "$LOG"
    fi
  else MARK=""; fi
}
slept

# Delivery is shared/deliver.py; the channels come from DELIVERY in the config (default local:
# a notification plus a dashboard rebuild). It never sends mail.
# Usage: deliver <text file> [nobrief]   (nobrief: send the text alone, as for a failure notice)
deliver() {
  local brief=""
  case "$MODE" in
    morning|open) brief="briefs/$TODAY.md" ;;
    weekly)       brief="briefs/weekly-$TODAY.md" ;;
    worklist)     brief="briefs/worklist-$TODAY.md" ;;
  esac
  local dargs=(--mode "$MODE" --text "$1")
  [ "${2:-}" != "nobrief" ] && [ -n "$brief" ] && [ -f "$brief" ] && dargs+=(--brief "$brief")
  [ -n "$TEST" ] && dargs+=(--test)
  if [ "${2:-}" != "nobrief" ]; then          # what went where, by side: this delivery's own, never an older one
    rm -f "$LOGDIR/delivery-$MODE.json"; dargs+=(--receipt "$LOGDIR/delivery-$MODE.json")
    # The delivery job (1.8.41): each side's text frozen before anything goes, kept until every side went, so a
    # resend from any door sends exactly what this run wrote (deliver.py removes it once nothing is left).
    dargs+=(--job "briefs/unsent-$MODE.job.json")
  fi
  # A text that waits for quiet hours to end lets go of the run lock first (1.9.2; deliver.py), so the next run doesn't wait
  # half an hour for a run whose work is done and then get skipped. .sending-MODE says this one is only waiting to send.
  local sending=()
  [ -n "${OWN_LOCK:-}" ] && sending=(KIT_RUN_LOCK="$LOCKDIR" KIT_RUN_LOCK_TOKEN="$LOCKTOKEN" KIT_RUN_SENDING="$LOGDIR/.sending-$MODE" KIT_RUN_PID="$$")
  local drc=0
  env "${sending[@]}" python3 "$KIT/.install/shared/deliver.py" "${dargs[@]}" || drc=$?
  rm -f "$LOGDIR/.sending-$MODE"
  return $drc
}
# A notice that's sent once: done when it went, and when it may have (exit 3: Messages didn't answer in time), so the next skipped
# run doesn't text it again (1.9.12). One that didn't go is tried again.
notice_once() { deliver "$1" nobrief >> "$LOG" 2>&1; local nrc=$?; [ $nrc -eq 0 ] || [ $nrc -eq 3 ]; }
# A notice that a run failed or was skipped: the log says it was sent only when it was (1.10.2). One that didn't go is kept, with the time it's
# from, and the next run that gets its own text out tries it again (send_kept). Usage: send_notice <text file> <what it is>
send_notice() {
  local nrc; deliver "$1" nobrief >> "$LOG" 2>&1; nrc=$?
  case $nrc in
    0) echo "== sent $2 notice" >> "$LOG"; return 0 ;;
    3) echo "== sent $2 notice, in part, or a side needs checking" >> "$LOG"; return 0 ;;
  esac
  local said="== $2 notice couldn't be sent (exit $nrc)"
  [ "$2" = "failure" ] && said="== delivery failed: the failure notice couldn't be sent (exit $nrc)"     # the words the health check looks for
  if [ -z "$TEST" ] && print -r -- "From $(date '+%a %d-%b %H:%M'), when it couldn't be sent: $(cat "$1")" > "$LOGDIR/unsent-notice-$MODE.txt"; then
    said+="; it's kept, and the next run that sends its text tries it again"
  fi
  echo "$said" >> "$LOG"
  return 1
}
send_kept() {
  [ -z "$TEST" ] || return 0
  local f try nrc
  for f in "$LOGDIR"/unsent-notice-*.txt(N); do
    try="$f.trying"
    mv -f "$f" "$try" 2>/dev/null || continue      # taken first, so two runs that end together don't both send it
    deliver "$try" nobrief >> "$LOG" 2>&1; nrc=$?
    if [ $nrc -eq 0 ] || [ $nrc -eq 3 ]; then echo "== an earlier notice went now (${f:t})" >> "$LOG"; rm -f "$try"
    elif [ -f "$f" ]; then rm -f "$try"            # a newer one came meanwhile
    else mv -f "$try" "$f"; fi
  done
}
# The dashboard, rebuilt. What it has to say, and that it couldn't be, goes in the log (1.10.2).
build_dashboard() {
  [ -f "$KIT/.install/shared/dashboard.py" ] || return 0
  local out dbrc
  out=$(python3 "$KIT/.install/shared/dashboard.py" 2>&1 >/dev/null); dbrc=$?
  [ -n "$out" ] && print -r -- "$out" | tail -3 >> "$LOG"
  [ $dbrc -eq 0 ] || echo "== $(date) the dashboard couldn't be rebuilt (exit $dbrc), so the page is an older one" >> "$LOG"
}
# A text that didn't go is kept for kit-replay --resend with its work and personal versions beside it (1.8.10:
# briefs/unsent-MODE-work.txt and -personal.txt), so a resend gives each side its own text, as the run would have:
# deliver.py finds them next to briefs/unsent-MODE.txt. A text that went clears all three.
keep_unsent() {
  local side
  cp "$1" "briefs/unsent-$MODE.txt"
  for side in work personal; do
    if [ -f "${1%.txt}-$side.txt" ]; then cp "${1%.txt}-$side.txt" "briefs/unsent-$MODE-$side.txt"
    else rm -f "briefs/unsent-$MODE-$side.txt"; fi
  done
  # The receipt goes with it (1.8.26): which side went, so kit-replay --resend sends only the one that didn't.
  if [ -f "$LOGDIR/delivery-$MODE.json" ]; then cp "$LOGDIR/delivery-$MODE.json" "briefs/unsent-$MODE.receipt.json"
  else rm -f "briefs/unsent-$MODE.receipt.json"; fi
}
clear_unsent() { rm -f "briefs/unsent-$MODE.txt" "briefs/unsent-$MODE-work.txt" "briefs/unsent-$MODE-personal.txt" \
                       "briefs/unsent-$MODE.receipt.json"; }   # deliver.py removes the job itself once every side went
# deliver.py's exit 3: one side went and another didn't, or a side may have gone and needs checking (1.8.41). The run
# is done (running it again would send what went a second time), and what didn't go is kept for kit-replay --resend
# (1.8.26), in its delivery job. kit_runner.py says so for both runners (1.10.1); own_send and own_sent are the same rules, for
# when it can't be asked.
own_send() {
  local said="$(cat "$TEXT" 2>/dev/null)"
  if [ "$said" = "MARKET CLOSED" ] || [ "$said" = "NO TEXT" ]; then ANSWER=(do none say "$said: no delivery" step none detail "$said" done yes)
  elif [ -s "$TEXT" ]; then ANSWER=(do text)
  else
    ANSWER=(do notice say "sent failure notice" step none detail "no text, so a failure notice went instead" done no)
    if [ -n "$TIMED_OUT" ]; then said="hit its $((TIMEOUT / 60))-minute limit and stopped before writing anything. Raise $TIMEOUT_KEY in the config if it keeps happening."
    else said="didn't finish (rc=$rc)."; fi
    ANSWER[notice]="Kit's $MODE run $said Log: ~/Claude/Agents/kit/.install/logs/$TODAY.log"
  fi
}
own_sent() {
  case "$1" in
    0) ANSWER=(done yes keep no say "delivered" step delivered detail "") ;;
    3) ANSWER=(done yes keep yes say "delivered in part, or a side needs checking; what didn't go is kept for kit-replay --resend" step failed
               detail "delivered in part; the side that didn't go is kept in briefs/unsent-$MODE.txt") ;;
    *) ANSWER=(done no keep yes say "delivery failed" step failed detail "kept in briefs/unsent-$MODE.txt") ;;
  esac
}
send_known() {   # an answer that can be true: a text goes only when there is one, and a notice has words
  case "${ANSWER[do]}" in
    text) [ -s "$TEXT" ] && return 0 ;;
    none) [[ "${ANSWER[detail]}" = ("MARKET CLOSED"|"NO TEXT") ]] && return 0 ;;
    notice) [ -n "${ANSWER[notice]}" ] && [ "${ANSWER[done]}" = "no" ] && return 0 ;;
  esac
  own_rules send "an answer that can't be true"
}
sent_known() {   # a text that didn't go is never thrown away, and one that went never goes again
  case "$1" in
    0) [ "${ANSWER[done]}${ANSWER[keep]}" = "yesno" ] && return 0 ;;
    3) [ "${ANSWER[done]}${ANSWER[keep]}" = "yesyes" ] && return 0 ;;
    *) [ "${ANSWER[done]}${ANSWER[keep]}" = "noyes" ] && return 0 ;;
  esac
  own_rules sent "an answer that can't be true"
}

cd "$KIT" || exit 1
# Never resend an old text: a run clears its texts only once it may write them (holding the run lock, or as the
# morning's degraded brief while another kind of run holds it), never before it waits for the lock, so a second run
# of the same kind can't delete the texts of the one still going (1.8.26).
clear_text() { rm -f "$TEXT" "${TEXT%.txt}-work.txt" "${TEXT%.txt}-personal.txt"; }

# Run and cost alerts (run_alerts.py): from kit-reliability's run outcomes and kit-cost's ledger, a
# run type failing RUN_FAIL_STREAK times running (default 2) or overdue past its RUN_WINDOW_<MODE>,
# a month projected over the warning level, spend over the stop level, or (with no budget) a cost
# spike over COST_SPIKE_FACTOR x the 14-day median each get one [work] queue item for the owner and a
# red dashboard banner (briefs/alerts.json); the next success, or the month's end, clears them. It
# runs at the end of every run and before the morning and weekly model runs, is time-limited
# (RUN_ALERTS_TIMEOUT, default 60 s), never fails the run, and RUN_ALERTS="off" skips it.
run_alerts() {
  [ "${RUN_ALERTS:-on}" = "off" ] && return 0
  [ -f "$SHAREDIR/run_alerts.py" ] || return 0
  local arc
  [ "${1:-}" = "--out" ] && rm -f "$2"
  perl -e 'alarm shift; exec @ARGV' "${RUN_ALERTS_TIMEOUT:-60}" \
    python3 "$SHAREDIR/run_alerts.py" --kit "$KIT" --no-dashboard "$@" >/dev/null 2>> "$LOG"; arc=$?
  if [ "${1:-}" = "--out" ]; then
    case "$arc" in 0) step_rec alerts ok ;; 142) step_rec alerts timeout "over ${RUN_ALERTS_TIMEOUT:-60} s" ;;
                   *) step_rec alerts failed "exit $arc" ;; esac
  fi
  return 0
}

# Kit's private local history (never pushed). One that can't be saved is said in the log (1.10): a lock git left behind stopped it for good.
save_history() {
  [ -d "$KIT/.git" ] || return 0
  local why
  if why=$(git -C "$KIT" add -A 2>&1 >/dev/null); then
    git -C "$KIT" diff --cached --quiet >/dev/null 2>&1 && return 0          # nothing new
    why=$(git -C "$KIT" commit -qm "$1" 2>&1) && return 0
  fi
  echo "== $(date) the day's changes weren't saved to Kit's history: $(print -r -- "$why" | tr '\n' ' ' | cut -c1-200)" >> "$LOG"
}

# The runner's own steps for the morning brief and the weekly review, each recording its outcome (step_rec). A
# replay (kit-replay) reruns the same functions; it never adds to-dos (dates and renewals run without --queue).
rec_outlook() {
  case "$OUTLOOK_STATUS" in
    not-responding|hung|blocked|error) step_rec outlook failed "$(cut -d' ' -f4- briefs/outlook.txt 2>/dev/null)" ;;
    not-running) step_rec outlook skipped "Outlook wasn't running" ;;
    "") step_rec outlook failed "kit-outlook wrote no result" ;;
    *) step_rec outlook ok ;;
  esac
}
run_outlook() {   # a replay: the check, then the calendar copy if Outlook answers
  [ -f "$KIT/.install/shared/bin/kit-outlook" ] || { step_rec outlook skipped "kit-outlook isn't installed"; return; }
  python3 "$KIT/.install/shared/bin/kit-outlook" check --retry --recover --write briefs/outlook.txt >> "$LOG" 2>&1
  OUTLOOK_STATUS=$(cut -d' ' -f1 briefs/outlook.txt 2>/dev/null)
  echo "== $(date) Outlook check: $(cat briefs/outlook.txt 2>/dev/null)" >> "$LOG"
  rec_outlook
  case "$OUTLOOK_STATUS" in
    not-responding|hung|blocked|error|not-running|"") ;;
    *) [ "${CALENDAR_CACHE:-on}" != "off" ] && [ -f "$KIT/.install/shared/bin/kit-calcache" ] \
         && perl -e 'alarm shift; exec @ARGV' $(( ${CALENDAR_CACHE_TIMEOUT:-90} + 15 )) \
              python3 "$KIT/.install/shared/bin/kit-calcache" save >> "$LOG" 2>&1 ;;
  esac
}
# A check with a limit (1.10.2): a health check or an audit that hung held the brief for good. What it started is stopped with it. Exit 142 when it
# ran over, as with the other steps. Usage: limited SECONDS COMMAND...
CHECK_LIMIT=${KIT_TEST_CHECK_LIMIT:-300}
limited() {
  perl -e 'my $s = shift; my $p = fork; exit 127 unless defined $p; if (!$p) { setpgrp; exec @ARGV; exit 127 }
           $SIG{ALRM} = sub { kill "TERM", -$p; sleep 1; kill "KILL", -$p; exit 142 };
           alarm $s; waitpid $p, 0; exit($? & 127 ? 128 + ($? & 127) : $? >> 8)' "$@"
}
run_health() {
  [ -f "$KIT/.install/shared/doctor.py" ] || return 0
  limited "$CHECK_LIMIT" python3 "$KIT/.install/shared/doctor.py" --brief > briefs/health.txt 2>&1
  local hrc=$?
  if [ "$hrc" -eq 142 ]; then
    echo "WARN: Health check: it gave no answer in $CHECK_LIMIT seconds and was stopped, so nothing was checked today." > briefs/health.txt
    echo "== $(date) $MODE: the health check was stopped after $CHECK_LIMIT s; the run goes on without it" >> "$LOG"
    step_rec health timeout "over $CHECK_LIMIT s"; return 0
  fi
  [ -s briefs/health.txt ] && step_rec health ok || step_rec health failed "doctor.py --brief wrote nothing (exit $hrc)"
}
run_audit() {
  [ -f "$KIT/.install/shared/bin/kit-audit" ] || return 0
  local am=--daily arc; [ "$REC_MODE" = "weekly" ] && am=--weekly
  limited "$CHECK_LIMIT" python3 "$KIT/.install/shared/bin/kit-audit" "$am" >/dev/null 2>> "$LOG"; arc=$?
  if [ "$arc" -eq 142 ]; then
    echo "WARN: Audit: kit-audit $am gave no answer in $CHECK_LIMIT seconds and was stopped; briefs/audit.txt is from an earlier run." >> briefs/health.txt
    echo "== $(date) $MODE: the audit was stopped after $CHECK_LIMIT s; the run goes on without it" >> "$LOG"
    step_rec audit timeout "over $CHECK_LIMIT s"; return 0
  fi
  [ "$arc" -eq 0 ] && step_rec audit ok || step_rec audit failed "kit-audit $am exit $arc"
}
run_connectors() {
  [ -f "$SHAREDIR/connector_health.py" ] || return 0
  local crc
  rm -f briefs/connectors.txt
  perl -e 'alarm shift; exec @ARGV' $(( ${CONNECTOR_CHECK_TIMEOUT:-120} + 30 )) \
    python3 "$SHAREDIR/connector_health.py" --timeout "${CONNECTOR_CHECK_TIMEOUT:-120}" \
    --streak "${CONNECTOR_FAIL_STREAK:-2}" --out briefs/connectors.txt >/dev/null 2>> "$LOG"; crc=$?
  CONNECT_LINE=$(head -1 briefs/connectors.txt 2>/dev/null)
  [ -n "$CONNECT_LINE" ] && echo "== $(date) $CONNECT_LINE" >> "$LOG"
  if [ "$crc" -eq 142 ]; then step_rec connectors timeout "over ${CONNECTOR_CHECK_TIMEOUT:-120} s"
  elif [ -z "$CONNECT_LINE" ] && [ "$crc" -eq 0 ]; then step_rec connectors ok "none to check"      # (1.9.2: it said failed)
  elif [ -z "$CONNECT_LINE" ]; then step_rec connectors failed "no result (exit $crc)"
  else step_rec connectors ok "$CONNECT_LINE"; fi
}
run_dates() {
  [ -f "$KIT/dates.json" ] && [ -f "$KIT/.install/shared/bin/kit-dates" ] || return 0
  python3 "$KIT/.install/shared/bin/kit-dates" brief "$@" > briefs/dates.txt 2>> "$LOG" \
    && step_rec dates ok || step_rec dates failed "kit-dates brief failed"
}
run_renewals() {
  [ -f "$KIT/expiry.json" ] && [ -f "$KIT/.install/shared/bin/kit-expiry" ] || return 0
  python3 "$KIT/.install/shared/bin/kit-expiry" brief "$@" > briefs/renewals.txt 2>> "$LOG" \
    && step_rec renewals ok || step_rec renewals failed "kit-expiry brief failed"
}

# End-of-day wrap: kit-wrap writes it from Kit's files with no model call (what got done today, what
# moves to the next working day, and that day's first meeting and what it needs), so the budget guard,
# the connection check, and the run lock don't apply. EOD_MODEL="on" runs prompt-eod.md with Claude
# instead, as before.
if [ "$MODE" = "eod" ] && [ "${EOD_MODEL:-off}" != "on" ] && [ -f "$KIT/.install/shared/bin/kit-wrap" ]; then
  echo "== $(date) start eod (kit-wrap, no model) ${TEST}" >> "$LOG"
  clear_text
  perl -e 'alarm shift; exec @ARGV' "${RUN_TIMEOUT_EOD:-300}" python3 "$KIT/.install/shared/bin/kit-wrap" --write >> "$LOG" 2>&1
  rc=$?
  if [ "$rc" -eq 0 ] && [ -s "$TEXT" ]; then
    deliver "$TEXT" >> "$LOG" 2>&1; drc=$?
    if ! { decide sent --mode "$MODE" --code "$drc" && sent_known "$drc"; }; then own_sent "$drc"; fi
    if [ "${ANSWER[keep]}" = "yes" ]; then keep_unsent "$TEXT"; else clear_unsent; fi
    [ "${ANSWER[done]}" = "yes" ] && [ -z "$TEST" ] && touch "$DONE"
    echo "== ${ANSWER[say]}" >> "$LOG"
    [ "$drc" -eq 0 ] && send_kept
  else
    [ "$rc" -eq 0 ] && rc=1
    echo "Kit's end-of-day wrap didn't finish (rc=$rc). Log: ~/Claude/Agents/kit/.install/logs/$TODAY.log" > "$LOGDIR/failure-$MODE.txt"
    send_notice "$LOGDIR/failure-$MODE.txt" failure
  fi
  echo "== $(date) end eod rc=$rc" >> "$LOG"
  run_alerts
  save_history "auto: $MODE run $TODAY"
  build_dashboard
  exit 0
fi

# Budget guard (kit-cost): at the stop level only the essential runs go ahead; the others skip, with
# one notice a day. Without a budget, or without kit-cost, every run goes ahead.
COST_LEVEL="ok"; COST_PCT=""; COST_KNOWN="yes"; BUDGET_DO="run"; BUDGET_SAY=""; BUDGET_WHY=""; BUDGET_DEGRADE=""
own_budget() {   # 1.9.13's rules
  COST_LEVEL=${COST_LINE%% *}
  COST_PCT=$(print -r -- "$COST_LINE" | cut -d' ' -f2 | tr -d ';')
  case "$COST_LEVEL" in ok|warn|stop) ;; *) COST_KNOWN="no"; COST_LEVEL="ok" ;; esac
  if [ -z "$RESEND" ] && [ "$COST_LEVEL" = "stop" ] && [[ " ${COST_ESSENTIAL_MODES:-morning} " != *" $ESS_MODE "* ]]; then
    BUDGET_DO="skip"; BUDGET_WHY="$COST_PCT of the monthly budget used"
    BUDGET_SAY="$MODE run skipped: $BUDGET_WHY (stop at ${COST_STOP_PCT:-95}%)"
  elif [ "$ESS_MODE" = "morning" ] && [ "$COST_LEVEL" = "stop" ] && [ "${DEGRADED_MODE:-on}" != "off" ] && [ -f "$KIT/.install/shared/bin/kit-degraded" ]; then
    BUDGET_DEGRADE="$COST_PCT of this month's budget is used (stop at ${COST_STOP_PCT:-95}%)"
  fi
}
budget_known() {   # an answer that can be true: only the stop level skips a run or takes the model from it, and a skip says why
  case "${COST_LINE%% *}" in
    ok|warn|stop) [ "${ANSWER[level]:-}" = "${COST_LINE%% *}" ] && [ "${ANSWER[known]:-}" = "yes" ] || return 1 ;;
    *) [ "${ANSWER[level]:-}" = "ok" ] && [ "${ANSWER[known]:-}" = "no" ] || return 1 ;;
  esac
  case "${ANSWER[do]:-}" in
    run)  [ -z "${ANSWER[degrade]:-}" ] || [ "${ANSWER[level]}" = "stop" ] ;;
    skip) [ "${ANSWER[level]}" = "stop" ] && [ -z "$RESEND" ] && [ -n "${ANSWER[say]:-}" ] && [ -n "${ANSWER[why]:-}" ] ;;
    *) return 1 ;;
  esac
}
if [ -f "$KIT/.install/shared/bin/kit-cost" ]; then
  COST_LINE=$(python3 "$KIT/.install/shared/bin/kit-cost" check --mode "$MODE" 2>"$LOGDIR/.cost-check.$$"); COST_RC=$?
  BUDGET_ASKED=""; RESEND_FLAG=(); [ -n "$RESEND" ] && RESEND_FLAG=(--resend)
  if decide budget --kit "$KIT" --file "$SHAREDIR/config" --mode "$MODE" --for "$ESS_MODE" --line="$COST_LINE" --code "$COST_RC" "${RESEND_FLAG[@]}"; then
    if budget_known; then
      BUDGET_ASKED=1; COST_LEVEL="${ANSWER[level]}"; COST_PCT="${ANSWER[pct]:-}"; COST_KNOWN="${ANSWER[known]}"
      BUDGET_DO="${ANSWER[do]}"; BUDGET_SAY="${ANSWER[say]:-}"; BUDGET_WHY="${ANSWER[why]:-}"; BUDGET_DEGRADE="${ANSWER[degrade]:-}"
    else own_rules budget "it says ${ANSWER[level]:-nothing} and ${ANSWER[do]:-nothing}, which can't be right"; fi
  fi
  [ -n "$BUDGET_ASKED" ] || own_budget
  # 1.9.10 (review of 27-Dec-2026, No. 41): a budget check that gives no answer isn't a budget that's fine. It counted as "ok" and
  # nothing was written down. The run still goes ahead (a broken check mustn't stop the morning), and it's logged and said once a day.
  if [ "$COST_KNOWN" = "no" ]; then
    COST_WHY=$(head -c 160 "$LOGDIR/.cost-check.$$" 2>/dev/null | tr '\n' ' ')
    echo "== $(date) budget check: kit-cost gave no answer (exit $COST_RC${COST_WHY:+: $COST_WHY}); the $MODE run goes ahead unchecked" >> "$LOG"
    step_rec budget failed "kit-cost gave no answer (exit $COST_RC)"
    if [ "$MODE" != "replay" ] && [ ! -f "$LOGDIR/$TODAY.cost-check-notice" ]; then
      echo "Kit · Budget: the budget check itself failed (kit-cost gave no answer, exit $COST_RC), so Kit can't tell whether this month's budget is used up. Runs go ahead meanwhile. See: kit-cost" > "$LOGDIR/cost-check-notice.txt"
      notice_once "$LOGDIR/cost-check-notice.txt" && touch "$LOGDIR/$TODAY.cost-check-notice"
    fi
  fi
  rm -f "$LOGDIR/.cost-check.$$"
  if [ "$BUDGET_DO" = "skip" ]; then
    echo "== $(date) $BUDGET_SAY" >> "$LOG"
    step_rec "$SELF_STEP" skipped "$BUDGET_WHY"
    if [ "$MODE" != "replay" ] && [ ! -f "$LOGDIR/$TODAY.cost-notice" ]; then
      echo "Kit · Budget: $COST_PCT of this month's budget is used, so Kit skipped its $MODE run. The morning brief still runs. See: kit-cost" > "$LOGDIR/cost-notice.txt"
      notice_once "$LOGDIR/cost-notice.txt" && touch "$LOGDIR/$TODAY.cost-notice"
    fi
    run_alerts --only cost
    exit 0
  fi
fi
# Usage-limit guard (kit_limits.py): while Claude's usage limit holds, no model run can succeed, so
# the runs stand down (one notice per lapse) and the morning brief goes to kit-degraded instead.
LIMITS="$KIT/.install/shared/kit_limits.py"
LIMIT_REASON=""
limit_notice() {
  [ "$MODE" = "replay" ] && return 0   # kit-replay reports it in the session
  [ -f "$LOGDIR/usage-limit-notified" ] && return 0
  python3 "$LIMITS" notice > "$LOGDIR/usage-limit-notice.txt" 2>> "$LOG"
  [ -s "$LOGDIR/usage-limit-notice.txt" ] && notice_once "$LOGDIR/usage-limit-notice.txt" \
    && date > "$LOGDIR/usage-limit-notified"
}
if [ -z "$RESEND" ] && [ "${USAGE_LIMIT_GUARD:-on}" != "off" ] && [ -f "$LIMITS" ]; then
  LIMIT_LINE=$(python3 "$LIMITS" check --mode "$MODE" 2>> "$LOG")
  if [ "${LIMIT_LINE%% *}" = "limited" ]; then
    LIMIT_REASON="Claude usage limit reached; access returns $(python3 "$LIMITS" when 2>/dev/null)"
    echo "== $(date) $MODE: $LIMIT_REASON (${LIMIT_LINE#limited })" >> "$LOG"
    limit_notice
    if [ "$MODE" != "morning" ] || [ "${DEGRADED_MODE:-on}" = "off" ] || [ ! -f "$KIT/.install/shared/bin/kit-degraded" ]; then
      echo "== $(date) $MODE run skipped: usage limit (kit-cost limit)" >> "$LOG"
      step_rec "$SELF_STEP" skipped "$LIMIT_REASON"
      run_alerts
      exit 0
    fi
  fi
fi
# Degraded mode: at the stop level the morning brief is written from Kit's files, with no model call.
DEGRADED_REASON="${LIMIT_REASON:-$BUDGET_DEGRADE}"
# The end of every model run (and of a morning run the lock skipped): the degraded brief if no text was
# written, delivery or a failure notice, the alerts, Kit's private history, and the dashboard.
# A replay's end: what the model sections did, into the record of the run it replays. No delivery of any kind.
finish_replay() {
  local sec st why still="" sf="briefs/steps-$RD-$RR.txt"
  if [ -f "$sf" ]; then
    still=$(cut -f2 "$sf" | tr 'A-Z' 'a-z')
    [ -f "$STEPS_PY" ] && python3 "$STEPS_PY" import --kit "$KIT" --mode "$RR" --date "$RD" --file "$sf" --replay \
      >/dev/null 2>> "$LOG"
  fi
  for sec in "${(@s:; :)KIT_REPLAY_MODEL}"; do
    [ -n "$sec" ] || continue
    print -r -- "$still" | grep -qxF -- "$sec" && continue   # the model said it still couldn't: recorded above
    if [ -n "$DEGRADED_REASON" ]; then st=skipped; why="$DEGRADED_REASON"
    elif [ -n "$TIMED_OUT" ]; then st=timeout; why="the replay hit its $((TIMEOUT / 60))-minute limit"
    elif [ "$rc" -ne 0 ]; then st=failed; why="the replay's model run failed (exit $rc)"
    elif [ ! -s "${KIT_REPLAY_ADDENDUM:-}" ]; then st=failed; why="the replay wrote no addendum"
    else st=ok; why="rewritten in briefs/${KIT_REPLAY_ADDENDUM:t}"; fi
    step_rec "$sec" "$st" "$why"
  done
  rm -f "$TEXT"   # a replay never delivers a text, even one the model wrote by mistake
  echo "== $(date) replay of the $RR run of $RD finished" >> "$LOG"
  run_alerts
  save_history "auto: replay of the $RR run $RD"
  build_dashboard
  exit 0
}
finish() {
  [ "$MODE" = "replay" ] && finish_replay
  [ -s "$TEXT" ] && [[ "$(cat "$TEXT")" != *[^[:space:]]* ]] && : > "$TEXT"     # blank lines aren't a text (1.10.2)
  # Degraded fallback: if the morning run wrote no short text (it failed, timed out, or the budget
  # stopped it), kit-degraded writes the brief and texts from Kit's files so a brief still arrives.
  DR=""
  if [ "$MODE" = "morning" ] && [ "${DEGRADED_MODE:-on}" != "off" ] && [ -f "$KIT/.install/shared/bin/kit-degraded" ]; then
    DR="$DEGRADED_REASON"
    if [ -z "$DR" ] && { [ -n "$TIMED_OUT" ] || [ ! -s "$TEXT" ]; }; then
      if [ -n "$LIMIT_REASON" ]; then DR="$LIMIT_REASON"
      elif [ -n "$TIMED_OUT" ]; then DR="the model run hit its $((TIMEOUT / 60))-minute limit"
      elif [ "$rc" -ne 0 ]; then DR="the model run failed (exit $rc)"
      else DR="the model run finished without writing the brief"; fi
      rm -f "$TEXT" "${TEXT%.txt}-work.txt" "${TEXT%.txt}-personal.txt"   # never deliver a stopped run's text
    fi
    if [ -n "$DR" ]; then
      DARGS=(--reason "$DR")
      case "$OUTLOOK_STATUS" in not-responding|hung|blocked|error) DARGS+=(--no-calendar) ;; esac   # the saved copy fills in
      python3 "$KIT/.install/shared/bin/kit-degraded" "${DARGS[@]}" >> "$LOG" 2>&1 \
        && echo "== degraded brief written ($DR)" >> "$LOG"
    fi
  fi
  # The step record: the model run, the steps it says it couldn't finish, and (below) delivery.
  if [ -n "$DR" ]; then step_rec model degraded "$DR"
  elif [ -n "$DEGRADED_REASON" ]; then step_rec model skipped "$DEGRADED_REASON"
  elif [ -n "$TIMED_OUT" ]; then step_rec model timeout "hit its $((TIMEOUT / 60))-minute limit"
  elif [ "$rc" -ne 0 ]; then step_rec model failed "exit $rc"
  elif [ ! -s "$TEXT" ]; then step_rec model failed "finished without writing its text"
  else step_rec model ok; fi
  if [[ "$MODE" = (morning|weekly) ]] && [ -f "$STEPS_PY" ] && [ -f "briefs/steps-$TODAY-$MODE.txt" ]; then
    python3 "$STEPS_PY" import --kit "$KIT" --mode "$MODE" --date "$TODAY" --file "briefs/steps-$TODAY-$MODE.txt" \
      >/dev/null 2>> "$LOG"
  fi
  # 1.8.29 (kit-briefprep after-model): "Not in this brief" at the brief's end, with why each missing section is
  # missing, and the audience preview (briefs/preview-MODE.md): what each place is about to get.
  BP_BRIEF=""
  case "$MODE" in morning) BP_BRIEF="briefs/$TODAY.md" ;; weekly) BP_BRIEF="briefs/weekly-$TODAY.md" ;; esac
  if [ -n "$BP_BRIEF" ] && [ -s "$BP_BRIEF" ] && [ -f "$KIT/.install/shared/bin/kit-briefprep" ]; then
    perl -e 'alarm shift; exec @ARGV' 120 python3 "$KIT/.install/shared/bin/kit-briefprep" after-model "$MODE" \
      "$BP_BRIEF" >> "$LOG" 2>&1 || true
  fi

  # The audio brief (AUDIO_BRIEF="on"; off by default): kit-audio-brief reads today's personal text aloud (with
  # AUDIO_BRIEF_DETAIL="named", the personal to-dos, dates, and renewals by name too) into an audio file and, outside
  # a test run, puts it in Kit Output for the phone mirror. Never work items or pastoral care. No model call.
  if [ "$MODE" = "morning" ] && [ "${AUDIO_BRIEF:-off}" = "on" ] && [ -s "briefs/latest-text-personal.txt" ] \
     && [ -f "$KIT/.install/shared/bin/kit-audio-brief" ]; then
    AUDIO_ARGS=(--date "$TODAY")
    [ -z "$TEST" ] && AUDIO_ARGS+=(--deliver)
    if perl -e 'alarm shift; exec @ARGV' 180 python3 "$KIT/.install/shared/bin/kit-audio-brief" "${AUDIO_ARGS[@]}" \
         >> "$LOG" 2>&1; then
      echo "== audio brief made" >> "$LOG"
    else
      echo "== audio brief skipped (see above)" >> "$LOG"
    fi
  fi

  # What goes out, and what the sender's answer means (1.10.1; kit_runner.py send and sent).
  local sa=(--mode "$MODE" --code "$rc" --limit "${TIMEOUT:-0}" --key "${TIMEOUT_KEY:-RUN_TIMEOUT}" --log "~/Claude/Agents/kit/.install/logs/$TODAY.log")
  [ -n "$TIMED_OUT" ] && sa+=(--timed-out)
  if ! { decide send "${sa[@]}" "$TEXT" && send_known; }; then own_send; fi
  if [ "${ANSWER[do]}" = "text" ]; then
    deliver "$TEXT" >> "$LOG" 2>&1; drc=$?
    if ! { decide sent --mode "$MODE" --code "$drc" && sent_known "$drc"; }; then own_sent "$drc"; fi
    if [ "${ANSWER[keep]}" = "yes" ]; then keep_unsent "$TEXT"; else clear_unsent; fi
  elif [ "${ANSWER[do]}" = "notice" ]; then
    local words="${ANSWER[notice]}"
    [ -n "$DEGRADED_REASON" ] && words="${words/rc=0/$DEGRADED_REASON}"     # why there was no model run, when that's it
    print -r -- "$words" > "$LOGDIR/failure-$MODE.txt"
    send_notice "$LOGDIR/failure-$MODE.txt" failure || ANSWER[detail]="no text, and the failure notice couldn't be sent"
    ANSWER[say]=""
  fi
  [ "${ANSWER[done]}" = "yes" ] && [ -z "$TEST" ] && touch "$DONE"
  [ -n "${ANSWER[say]}" ] && echo "== ${ANSWER[say]}" >> "$LOG"
  step_rec delivery "${ANSWER[step]}" ${ANSWER[detail]:+"${ANSWER[detail]}"}
  [ "${ANSWER[step]}" = "delivered" ] && send_kept

  # The quiet-day state moves only with a brief that went (1.8.27): kit-quietday check saved today's state as a
  # candidate, and a run that failed or was canceled leaves the next brief comparing with the last one that went.
  if [ "$MODE" = "morning" ] && [ -z "$TEST" ] && [ -f "$DONE" ] && [ "${QUIET_DAY:-off}" = "on" ] \
     && [ -f "$KIT/.install/shared/bin/kit-quietday" ]; then
    python3 "$KIT/.install/shared/bin/kit-quietday" promote >> "$LOG" 2>&1
  fi

  # Once the brief went (1.8.29; kit-briefprep delivered): its sections are remembered for the next brief's "Not in
  # this brief", and the morning's state becomes the one the next brief's changes are measured from.
  if [[ "$MODE" = (morning|weekly) ]] && [ -z "$TEST" ] && [ -f "$DONE" ] \
     && [ -f "$KIT/.install/shared/bin/kit-briefprep" ]; then
    python3 "$KIT/.install/shared/bin/kit-briefprep" delivered "$MODE" >> "$LOG" 2>&1 || true
  fi

  # Two runs can end together (1.9.3): the alerts, the history, and the dashboard are one run's at a time.
  # When the other is still at it after three minutes, this one leaves them to the next run and says so (1.9.12: it went on beside it).
  local endfd
  if [ -n "$LOCK_GUARD_OK" ]; then
    : >> "$LOGDIR/.run.end.guard" 2>/dev/null
    if ! zsystem flock -t "${KIT_TEST_END_WAIT:-180}" -f endfd "$LOGDIR/.run.end.guard" 2>/dev/null; then
      echo "== $(date) $MODE: another run was still finishing, so the alerts, the history, and the dashboard are left to the next run" >> "$LOG"
      exit 0
    fi
  fi
  # Recompute the run and cost alerts with this run's outcome (the dashboard is rebuilt just below).
  run_alerts

  # The first run after an update (1.9.5; kit-update --first-run): parts that worked before it and fail now. Three or more, and
  # the version before is put back (UPDATE_UNDO), with a notice. This file is replaced whole, so this run goes on as it was.
  if [[ "$MODE" = (morning|weekly) ]] && [ -z "$TEST" ] && [ -f "$KIT/.install/state/first-run.json" ]; then
    rm -f "$LOGDIR/update-notice.txt"
    perl -e 'alarm shift; exec @ARGV' 300 python3 "$KIT/.install/shared/bin/kit-update" --first-run "$MODE" >> "$LOG" 2>&1 || true
    [ -s "$LOGDIR/update-notice.txt" ] && send_notice "$LOGDIR/update-notice.txt" update
  fi

  # Save the day's changes to Kit's private local history (never pushed), then refresh the dashboard.
  save_history "auto: $MODE run $TODAY"
  build_dashboard

  # A trial week (1.9.13; kit-preview version): the day's comparison, last of all, once the brief went. Both locks are let go first, so
  # nothing waits on it: it writes only its own record, and each version works on a throwaway copy.
  if [ "$MODE" = "morning" ] && [ -z "$TEST" ] && [ -f "$DONE" ] && grep -q '"version"' "$KIT/.install/state/trials.json" 2>/dev/null; then
    [ -n "$endfd" ] && zsystem flock -u "$endfd" 2>/dev/null
    [ -n "$OWN_LOCK" ] && guarded lock_release
    perl -e 'alarm shift; exec @ARGV' 420 python3 "$KIT/.install/shared/bin/kit-preview" version run >> "$LOG" 2>&1 || true
  fi
  exit 0
}

# One scheduled run at a time. The lock is taken before anything that writes the brief's shared files (the Outlook
# check, the dates and renewals, the hooks' sections), so two runs never interleave. A run that finds another
# still going waits up to RUN_LOCK_WAIT seconds (default 1800); then it's skipped and reported, never run alongside
# the other: the morning brief is written by kit-degraded with no model call, and any other run sends a notice and
# leaves no done marker, so it can be run again. A lock whose run has died, or older than RUN_LOCK_STALE seconds
# (default 10800, longer than any run, so its pid was reused), is cleared, and so is one whose pid is plainly another program's.
# Taking the lock, clearing a stale one, and releasing one happen only under a guard: an OS lock on
# .run.lock.guard (zsystem flock), held for the moment it takes to look at the lock and change it, and dropped by
# the system if the process dies, so the guard can't go stale itself. Under it a run looks at the lock again before
# it clears it, so two runs clearing the same stale lock can't remove the one the other has just taken, and a run
# fills in its lock before anyone else can look. A run removes a lock only while it carries its own token.
# No guard, no run (1.8.6): if this zsh can't load zsh/system (zsystem flock), the run doesn't start. The morning
# brief is written by kit-degraded with the reason, any other run sends a notice, and the health check says how to
# fix it. Before 1.8.6 such a zsh ran without the guard, so two runs clearing a stale lock could race again.
# Runs that share nothing go together (1.9.3; shared/morning/run-shares says what each writes, and .install/run-shares does for your
# own). Each run going has a lock of its own, .run.lock or .run.lock.MODE, whose "shares" file says what it writes; a run waits
# only for one that shares something with it. One that isn't listed shares "all", and goes alone, as every run did before.
LOCKDIR="$LOGDIR/.run.lock"
SHARES=$(cat "$KIT/.install/run-shares" "$SHAREDIR/run-shares" 2>/dev/null | awk -F: -v m="$MODE" '$1 == m { print $2; exit }')
SHARES="${${=SHARES}:-all}"; [ "${RUN_TOGETHER:-on}" = "off" ] && SHARES="all"
LOCKGUARD="$LOGDIR/.run.lock.guard"
LOCKTOKEN="$$.$(date +%s).$RANDOM"
waited=0; OWN_LOCK=""; LOCK_REASON=""; HMODE=""; NOTHING=""; got=1
zmodload zsh/system 2>/dev/null && zsystem supports flock 2>/dev/null && LOCK_GUARD_OK=1 || LOCK_GUARD_OK=""
[ -n "${KIT_TEST_NO_ZSYSTEM:-}" ] && LOCK_GUARD_OK=""   # tests: act as a zsh that can't load zsh/system
lock_stale() {
  local pid started now
  now=$(date +%s)
  pid=$(cat "$LOCKDIR/pid" 2>/dev/null)
  started=$(cat "$LOCKDIR/started" 2>/dev/null)
  [ -z "$started" ] && started=$(perl -e 'my @s = stat shift; print $s[9] || 0' "$LOCKDIR" 2>/dev/null)
  [[ "$started" == <-> ]] || started=$now
  if [ -z "$pid" ]; then
    [ $(( now - started )) -gt 120 ]; return      # it died between taking the lock and writing its pid
  fi
  kill -0 "$pid" 2>/dev/null || return 0           # the run that held it is gone
  if [ $(( now - started )) -gt "${RUN_LOCK_STALE:-10800}" ]; then      # old by the clock, which may have been put forward (1.10): kept while the run itself is plainly going
    perl -e 'alarm shift; exec @ARGV' 20 python3 "$KIT/.install/shared/kit_runs.py" held "$LOCKDIR" 2>/dev/null && return 1
    return 0
  fi
  # Its number is another program's now (1.9.7): one that started after the run took the lock, by kit_runs' count, which kit-tasks
  # and the missed-run check use too. Any doubt, a slow answer, or no python, and the lock stays.
  perl -e 'alarm shift; exec @ARGV' 20 python3 "$KIT/.install/shared/kit_runs.py" reused "$LOCKDIR" 2>/dev/null
}
guarded() {   # run "$@" holding the guard; status 3 if the guard couldn't be had in 30 seconds, 4 with no guard
  [ -n "$LOCK_GUARD_OK" ] || return 4               # never unguarded (1.8.6)
  local gfd rc
  : >> "$LOCKGUARD" 2>/dev/null
  zsystem flock -t 30 -f gfd "$LOCKGUARD" 2>/dev/null || return 3
  "$@"; rc=$?
  zsystem flock -u $gfd 2>/dev/null
  return $rc
}
lock_shared() {   # does the lock at $LOCKDIR share anything with this run?
  local theirs s
  [ "$(cat "$LOCKDIR/mode" 2>/dev/null)" = "$MODE" ] && return 0
  theirs=(${=$(cat "$LOCKDIR/shares" 2>/dev/null)}); [ "${#theirs}" -eq 0 ] && return 0
  [[ "${theirs[(r)all]}" = all || " $SHARES " = *" all "* ]] && return 0
  for s in ${=SHARES}; do [[ "${theirs[(r)$s]}" = "$s" ]] && return 0; done
  return 1
}
lock_known() {   # an answer that can be true: names of locks and nothing else, since what it says to clear is removed
  local d
  [[ "${ANSWER[do]}" = (take|wait|nothing) ]] && [ -n "${ANSWER[shares]}" ] && [[ "${ANSWER[lock]}" =~ '^\.run\.lock(\.[A-Za-z0-9_-]+)?$' ]] || return 1
  for d in ${=ANSWER[clear]}; do [[ "$d" =~ '^\.run\.lock(\.[A-Za-z0-9_-]+)?$' ]] && [ -d "$LOGDIR/$d" ] || return 1; done
  [ "${ANSWER[do]}" != "wait" ] || [ -d "$LOGDIR/${ANSWER[lock]}" ]
}
lock_take() {   # under the guard: take a lock if no run going shares anything with this one (kit_runner.py lock, 1.10.1)
  local d
  if decide lock --kit "$KIT" --file "$SHAREDIR/config" --mode "$MODE" --now "$(date +%Y-%m-%dT%H:%M:%S)" --limit "${RUN_LOCK_STALE:-10800}" --pid "$$" ${TEST:+--test}; then
    if lock_known; then
      for d in ${=ANSWER[clear]}; do rm -rf "$LOGDIR/$d" || return 1; done
      LOCKDIR="$LOGDIR/${ANSWER[lock]}"; SHARES="${ANSWER[shares]}"
      case "${ANSWER[do]}" in wait) return 1 ;; nothing) NOTHING="${ANSWER[say]}"; return 0 ;; esac
      lock_fill; return
    fi
    own_rules lock "a lock it doesn't know"
  fi
  own_take
}
own_take() {   # 1.10.0's rules
  local d mine="$LOGDIR/.run.lock"
  for d in "$LOGDIR"/.run.lock(N/) "$LOGDIR"/.run.lock.*(N/); do
    LOCKDIR="$d"
    if lock_stale; then rm -rf "$d" || return 1; continue; fi
    lock_shared && return 1                          # LOCKDIR is the one in the way, so what's said names it
    [ "$d" = "$LOGDIR/.run.lock" ] && mine="$LOGDIR/.run.lock.$MODE"
  done
  LOCKDIR="$mine"
  lock_fill
}
lock_fill() {   # filled in before the guard is let go
  mkdir "$LOCKDIR" 2>/dev/null || return 1
  print -r -- "$SHARES" > "$LOCKDIR/shares"
  print -r -- "$LOCKTOKEN" > "$LOCKDIR/token"; echo $$ > "$LOCKDIR/pid"; print -r -- "$MODE" > "$LOCKDIR/mode"
  date +%s > "$LOCKDIR/started"; print -r -- "$KIT_RUN_ID" > "$LOCKDIR/run"
  # One with no number or token in it (a full disk) would be cleared under this run, or never let go (1.10).
  [ "$(cat "$LOCKDIR/token" 2>/dev/null)" = "$LOCKTOKEN" ] && [ -s "$LOCKDIR/pid" ] && [ -s "$LOCKDIR/started" ] && return 0
  rm -rf "$LOCKDIR"; return 1
}
lock_release() {   # under the guard: remove the lock only while it's this run's
  [ "$(cat "$LOCKDIR/token" 2>/dev/null)" = "$LOCKTOKEN" ] && rm -rf "$LOCKDIR"
  return 0
}
while [ -n "$LOCK_GUARD_OK" ]; do
  guarded lock_take; got=$?
  if [ "$got" -eq 0 ] && [ -n "$NOTHING" ]; then echo "== $(date) $MODE: $NOTHING" >> "$LOG"; exit 0; fi
  if [ "$got" -eq 0 ]; then OWN_LOCK=1; break; fi
  HMODE=$(cat "$LOCKDIR/mode" 2>/dev/null)
  if [ "$waited" -ge "${RUN_LOCK_WAIT:-1800}" ]; then
    [ "$waited" -ge 120 ] && wtxt="$((waited / 60)) minutes" || wtxt="${waited} seconds"
    if [ "$got" -eq 3 ]; then LOCK_REASON="its lock couldn't be checked for $wtxt (logs/.run.lock.guard was held)"
    else LOCK_REASON="another run (${HMODE:-unknown}) was still going after $wtxt"; fi
    break
  fi
  if [ "$waited" -eq 0 ]; then
    if [ "$got" -eq 3 ]; then echo "== $(date) $MODE: waiting: the lock guard (logs/.run.lock.guard) is held" >> "$LOG"
    else echo "== $(date) $MODE: waiting for another run (${HMODE:-unknown}) to finish" >> "$LOG"; fi
  fi
  sleep 15; waited=$((waited + 15))
done
SKIP_WHY="and Kit never runs two at once"
if [ -z "$LOCK_GUARD_OK" ]; then
  got=4; HMODE=$(cat "$LOCKDIR/mode" 2>/dev/null)   # only looked at: without the guard the lock isn't touched
  LOCK_REASON="its lock guard can't work (this zsh, ${ZSH_VERSION:-unknown}, can't load zsh/system for zsystem flock)"
  SKIP_WHY="and Kit doesn't run without its lock guard, so two runs can't overlap; the health check (doctor.py) says how to fix it"
fi
if [ -n "$OWN_LOCK" ]; then
  trap 'guarded lock_release' EXIT
  # One of its kind may have written everything and only be waiting to send it (1.9.2): then there's nothing to do either.
  sending_pid=$(cat "$LOGDIR/.sending-$MODE" 2>/dev/null)
  if [ "$MODE" != "replay" ] && [[ "$sending_pid" == <2-> ]] && [ "$sending_pid" != "$$" ] && kill -0 "$sending_pid" 2>/dev/null; then
    echo "== $(date) $MODE: another $MODE run is waiting for quiet hours to end to send its text; nothing to do" >> "$LOG"
    exit 0
  fi
  # While this run waited, another of its kind may have finished: then there's nothing to do, and its texts stay.
  if [ -z "$TEST" ] && [ "$MODE" != "replay" ] && [ -f "$DONE" ]; then
    echo "== $(date) $MODE: another $MODE run finished while this one waited for the lock; nothing to do" >> "$LOG"
    exit 0
  fi
  clear_text
elif [ "$MODE" = "morning" ] && [ "$HMODE" != "morning" ] && [ "${DEGRADED_MODE:-on}" != "off" ] \
     && [ -f "$KIT/.install/shared/bin/kit-degraded" ]; then
  # The other run's lock is left alone. The brief still comes, from Kit's files.
  if [ -z "$TEST" ] && [ -f "$DONE" ]; then
    echo "== $(date) $MODE: another $MODE run finished while this one waited; nothing to do" >> "$LOG"
    exit 0
  fi
  clear_text
  echo "== $(date) start $MODE ${TEST}" >> "$LOG"
  echo "== $(date) $MODE: $LOCK_REASON; it never runs alongside another" >> "$LOG"
  DEGRADED_REASON="$LOCK_REASON"; rc=0; TIMED_OUT=""
  echo "== $(date) $MODE: no model run ($DEGRADED_REASON); writing a degraded brief" >> "$LOG"
  echo "== $(date) end $MODE rc=$rc" >> "$LOG"
  finish
elif [ "$MODE" = "replay" ]; then
  echo "== $(date) replay skipped: $LOCK_REASON (Kit never runs two at once)" >> "$LOG"
  step_rec replay skipped "$LOCK_REASON"
  exit 0
else
  echo "== $(date) $MODE run skipped: $LOCK_REASON (Kit never runs two at once)" >> "$LOG"
  step_rec model skipped "$LOCK_REASON"
  echo "Kit · Skipped: the $MODE run didn't start because $LOCK_REASON, $SKIP_WHY. Log: ~/Claude/Agents/kit/.install/logs/$TODAY.log" > "$LOGDIR/skipped-$MODE.txt"
  send_notice "$LOGDIR/skipped-$MODE.txt" skip
  run_alerts
  exit 0
fi
# kit-replay --resend: redo only the delivery of a run whose delivery failed, from the text it kept
# (briefs/unsent-RUN.txt, with its work and personal versions beside it), through deliver.py as a run does. No model
# call, no other step. deliver.py never sends mail (Outlook channels save or open a draft). The record of the run gets
# the result; a text that went is moved to briefs/resent-RUN-DATE.txt (its versions to resent-RUN-DATE-work.txt and
# -personal.txt), so it can't go twice unless a resend fails again.
if [ -n "$RESEND" ]; then
  U="briefs/unsent-$RR.txt"; RB="briefs/$RD.md"; [ "$RR" = "weekly" ] && RB="briefs/weekly-$RD.md"
  echo "== $(date) resend of the $RR run of $RD" >> "$LOG"
  if [ ! -s "$U" ] && [ ! -f "briefs/unsent-$RR.job.json" ]; then   # (the job alone is enough, 1.8.44)
    step_rec delivery failed "resend: no saved text in $U"
  else
    if [ -f "briefs/unsent-$RR.job.json" ]; then
      # The run's delivery job (1.8.41): its frozen texts, to the sides that never went, the same from every door.
      dargs=(--mode "$RR" --resend "briefs/unsent-$RR.job.json" --keep-sent "briefs/resent-$RR-$RD")
      [ "${KIT_REPLAY_UNCERTAIN:-}" = "1" ] && dargs+=(--include-uncertain)
    else
      dargs=(--mode "$RR" --text "$U"); [ -f "$RB" ] && dargs+=(--brief "$RB")
      # Only the side that didn't go, when the run kept a receipt (1.8.26); the one that went never goes twice.
      [ -f "briefs/unsent-$RR.receipt.json" ] && dargs+=(--only-failed "briefs/unsent-$RR.receipt.json")
    fi
    rrc=0; python3 "$KIT/.install/shared/deliver.py" "${dargs[@]}" >> "$LOG" 2>&1 || rrc=$?
    if [ "$rrc" = 0 ]; then
      [ -f "$U" ] && mv -f "$U" "briefs/resent-$RR-$RD.txt"
      for side in work personal; do
        if [ -f "briefs/unsent-$RR-$side.txt" ]; then mv -f "briefs/unsent-$RR-$side.txt" "briefs/resent-$RR-$RD-$side.txt"; fi
      done
      rm -f "briefs/unsent-$RR.receipt.json" "briefs/unsent-$RR.job.json"
      step_rec delivery delivered "resent by kit-replay"
      echo "== resent" >> "$LOG"
    elif [ "$rrc" = 3 ]; then
      # One side went this time (1.8.40): deliver.py marked it in the job (or the kept receipt) before it returned,
      # so the next resend sends only what's still waiting, and what went never goes twice.
      step_rec delivery failed "resent in part; the rest is still waiting in $U"
      echo "== resent in part" >> "$LOG"
    elif [ "$rrc" = 4 ]; then
      step_rec delivery failed "nothing resent: what's left needs checking (it may have gone); kit-unsent confirm $RR if it arrived"
      echo "== nothing resent: needs checking" >> "$LOG"
    else
      step_rec delivery failed "resend failed; the text is still in $U"
      echo "== resend failed" >> "$LOG"
    fi
  fi
  build_dashboard
  exit 0
fi
# The runner's own steps before the model, each a function here, in the order kit_runner.py first gives both runners (1.10.1): Outlook, the
# calendar's copy, the health check, the audit, the connectors, the alerts, the dates and renewals, your hooks, and Kit's own sections.
first_outlook() {
  # Outlook self-recovery: check Outlook answers, calendar included, retrying if it's slow. It never starts
  # Outlook; with OUTLOOK_RECOVER="restart" (the owner's opt-in) it restarts a hung Outlook, at most once a
  # day (see kit-outlook --help). If it still doesn't answer, the brief marks calendar and mail stale.
  if [ -f "$KIT/.install/shared/bin/kit-outlook" ]; then
    python3 "$KIT/.install/shared/bin/kit-outlook" check --retry --recover --write briefs/outlook.txt >> "$LOG" 2>&1
    OUTLOOK_STATUS=$(cut -d' ' -f1 briefs/outlook.txt 2>/dev/null)
    echo "== $(date) Outlook check: $(cat briefs/outlook.txt 2>/dev/null)" >> "$LOG"
    rec_outlook
  fi
}
first_calendar() {
  # Calendar cache (CALENDAR_CACHE, default on): while the calendar answers, keep a copy for the mornings it
  # doesn't (kit-calcache; .install/cache/, owner-only, 14 days). When Outlook is hung, the cached events
  # go to the model run (and kit-degraded) labelled "may be stale" instead of no calendar.
  if [ -f "$KIT/.install/shared/bin/kit-calcache" ]; then
    case "$OUTLOOK_STATUS" in
      not-responding|hung|blocked|error)
        python3 "$KIT/.install/shared/bin/kit-calcache" brief > briefs/calendar-cache.txt 2>> "$LOG"
        [ -s briefs/calendar-cache.txt ] || rm -f briefs/calendar-cache.txt
        [ -s briefs/calendar-cache.txt ] && step_rec outlook stale "Outlook $OUTLOOK_STATUS; the calendar came from Kit's saved copy" ;;
      not-running) ;;
      *)
        perl -e 'alarm shift; exec @ARGV' $(( ${CALENDAR_CACHE_TIMEOUT:-90} + 15 )) \
          python3 "$KIT/.install/shared/bin/kit-calcache" save >> "$LOG" 2>&1 ;;
    esac
  fi
}
first_hooks() {
  local hook hrc out f
  # What each hook did goes to briefs/sections-MODE.tsv (1.8.29), so the brief can say why a section is missing.
  # kit-hooks (1.8.42) runs them and times each one (start-up, run time, outcome) so a hook that keeps running over
  # can run on its own while the brief keeps its last good result; the loop below is the same run without it.
  : > "briefs/sections-$MODE.tsv"
  HOOKS_DONE=""
  if [ -f "$KIT/.install/shared/bin/kit-hooks" ]; then
    python3 "$KIT/.install/shared/bin/kit-hooks" run "$MODE" ${TEST:+--test} 2>> "$LOG" && HOOKS_DONE=1 \
      || { echo "== $(date) kit-hooks didn't finish; the hooks run without it" >> "$LOG"; : > "briefs/sections-$MODE.tsv"; }
  fi
  [ -n "$HOOKS_DONE" ] || for hook in "$KIT"/.install/brief.d/*(N); do
    [ -f "$hook" ] || continue
    if [ ! -x "$hook" ]; then printf '%s\toff\t\n' "${hook:t}" >> "briefs/sections-$MODE.tsv"; continue; fi
    out="briefs/extra-${hook:t}.txt"
    perl -e 'alarm shift; exec @ARGV' "${HOOK_TIMEOUT:-60}" "$hook" "$MODE" > "$out" 2>> "$LOG"
    hrc=$?
    if [ "$hrc" -eq 142 ]; then rm -f "$out"; printf '%s\ttimeout\t\n' "${hook:t}" >> "briefs/sections-$MODE.tsv"
    elif [ "$hrc" -ne 0 ]; then rm -f "$out"; printf '%s\tfailed\texit %s\n' "${hook:t}" "$hrc" >> "briefs/sections-$MODE.tsv"
    elif [ ! -s "$out" ]; then rm -f "$out"; printf '%s\tempty\t\n' "${hook:t}" >> "briefs/sections-$MODE.tsv"
    else printf '%s\tok\t\n' "${hook:t}" >> "briefs/sections-$MODE.tsv"; fi
  done
}
first_sections() {
  # Kit's own sections after your hooks: connectors that lapsed, home upkeep, reviews not ready, decisions due a look back,
  # new tools held, and the rest, each on by its own setting. One table for the Mac and Windows since 1.9.0
  # (shared/kit_producers.py; kit-settings desks lists it). No model call. Each has its own time limit, and one that fails
  # is logged and left out.
  python3 "$KIT/.install/shared/bin/kit-briefprep" sections "$MODE" ${TEST:+--test} >> "$LOG" 2>&1 \
    || echo "== $(date) kit-briefprep sections didn't finish" >> "$LOG"
}
first_missing() {
  [ -f "$KIT/expiry.json" ] && [ -f "$KIT/.install/shared/bin/kit-expiry" ] \
    && python3 "$KIT/.install/shared/bin/kit-expiry" missing > briefs/renewals-missing.txt 2>> "$LOG"
}
# Connector health (morning only): kit-connect test, with no read call and so no model cost, gives
# one PASS/FAIL line per server for the top of the brief. It's time-limited (CONNECTOR_CHECK_TIMEOUT,
# default 120 s) and never fails the run; CONNECTOR_CHECK="off" skips it. It keeps a history
# (briefs/connectors-history.jsonl), and when a server fails CONNECTOR_FAIL_STREAK mornings running
# (default 2) it adds one [work] queue item for the owner and raises the dashboard's connector-outage
# banner (briefs/connectors-alerts.json); a passing check clears it.
# The dates and renewals: no model call. The morning run (not a test) also adds a to-do for each that needs one.
OUTLOOK_STATUS=""; CONNECT_LINE=""; ALERT_LINES=""
own_first() {   # 1.10.0's order
  FIRST_STEPS=(outlook calendar health audit connectors alerts dates renewals missing hooks sections)
  [ "${OUTLOOK_CHECK:-on}" = "off" ] && FIRST_STEPS=("${(@)FIRST_STEPS:#outlook}")
  [ "${CALENDAR_CACHE:-on}" = "off" ] && FIRST_STEPS=("${(@)FIRST_STEPS:#calendar}")
  { [ "$MODE" = "weekly" ] || [ "${CONNECTOR_CHECK:-on}" = "off" ]; } && FIRST_STEPS=("${(@)FIRST_STEPS:#connectors}")
  [ "$MODE" = "morning" ] && FIRST_STEPS=("${(@)FIRST_STEPS:#missing}")
  return 0
}
first_known() {   # only steps this runner has, each once, with the ones no brief goes without
  local st; local -A seen
  FIRST_STEPS=(${=ANSWER[steps]})
  for st in "${FIRST_STEPS[@]}"; do
    [[ "$st" = (outlook|calendar|health|audit|connectors|alerts|dates|renewals|missing|hooks|sections) ]] && [ -z "${seen[$st]}" ] || return 1
    seen[$st]=1
  done
  [ -n "${seen[health]}" ] && [ -n "${seen[dates]}" ] && [ -n "${seen[sections]}" ]
}
if [ "$MODE" = "morning" ] || [ "$MODE" = "weekly" ]; then
  if decide first --file "$SHAREDIR/config" --mode "$MODE"; then
    first_known || { own_rules first "a step it doesn't know"; own_first; }
  else own_first; fi
  rm -f briefs/calendar-cache.txt briefs/dates.txt briefs/renewals.txt briefs/renewals-missing.txt briefs/extra-*.txt(N)
  QUEUE_FLAG=()
  [ "$MODE" = "morning" ] && [ -z "$TEST" ] && QUEUE_FLAG=(--queue)
  for st in "${FIRST_STEPS[@]}"; do
    case "$st" in
      outlook) first_outlook ;;
      calendar) first_calendar ;;
      health) run_health ;;
      audit) run_audit ;;
      connectors) run_connectors ;;
      alerts) run_alerts --out briefs/alerts.txt; ALERT_LINES=$(cat briefs/alerts.txt 2>/dev/null) ;;
      dates) run_dates "${QUEUE_FLAG[@]}" ;;
      renewals) run_renewals "${QUEUE_FLAG[@]}" ;;
      missing) first_missing ;;
      hooks) first_hooks ;;
      sections) first_sections ;;
    esac
  done
  for f in briefs/dates.txt briefs/renewals.txt briefs/renewals-missing.txt; do [ -s "$f" ] || rm -f "$f"; done
fi
if [ "$MODE" = "replay" ]; then
  echo "== $(date) replay of the $RR run of $RD: ${KIT_REPLAY_SHELL:-} ${KIT_REPLAY_MODEL:+(model: $KIT_REPLAY_MODEL)}" >> "$LOG"
  for st in ${=KIT_REPLAY_SHELL:-}; do
    case "$st" in
      outlook) run_outlook ;;
      health) run_health ;;
      audit) run_audit ;;
      connectors) run_connectors ;;
      alerts) run_alerts --out briefs/alerts.txt ;;
      dates) run_dates ;;
      renewals) run_renewals ;;
      *) echo "== $(date) replay: no such step: $st" >> "$LOG" ;;
    esac
  done
  rc=0; TIMED_OUT=""
  [ -z "${KIT_REPLAY_MODEL:-}" ] && finish
fi
PROMPT_TEXT=$(sed "s/{{OWNER}}/${OWNER_NAME:-the owner}/g" "$PROMPT")
# Reads that don't depend on each other go in one turn (1.9.2): fewer turns, so a sooner brief.
[ "${PARALLEL:-auto}" = "off" ] || PROMPT_TEXT+=$'\n\n'"Work on independent things together: when several files or connector reads don't depend on each other, ask for them in one turn, not one at a time."
if [ "$MODE" = "replay" ]; then
  RB="briefs/$RD.md"; RP="$SHAREDIR/prompt.md"
  [ "$RR" = "weekly" ] && RB="briefs/weekly-$RD.md" && RP="$SHAREDIR/prompt-weekly.md"
  RLATE=""
  [ "$RD" != "$TODAY" ] && RLATE=" It's no longer that day: say at the top of the addendum that it uses today's data."
  PROMPT_TEXT=${PROMPT_TEXT//\{\{RUN\}\}/$RR}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{DATE\}\}/$(date -j -f %Y-%m-%d "$RD" +%d-%b-%Y 2>/dev/null || print -r -- "$RD")}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{ISODATE\}\}/$RD}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{SECTIONS\}\}/$KIT_REPLAY_MODEL}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{PROMPT\}\}/$RP}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{BRIEF\}\}/$RB}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{ADDENDUM\}\}/briefs/${KIT_REPLAY_ADDENDUM:t}}
  PROMPT_TEXT=${PROMPT_TEXT//\{\{LATE\}\}/$RLATE}
fi
if [ "$MODE" = "morning" ] || [ "$MODE" = "weekly" ]; then
  case "$OUTLOOK_STATUS" in
    not-responding|hung|blocked|error)
      PROMPT_TEXT+=$'\n\n'"Outlook check before this run: $(cut -d' ' -f4- briefs/outlook.txt). Don't call the Outlook calendar or mail commands. In the brief, put this line under both the Calendar and the Mail headings: \"Stale: $(cut -d' ' -f4- briefs/outlook.txt)\" Add \"Outlook: restart it\" as the second line of every short text."
      if [ -s briefs/calendar-cache.txt ]; then
        PROMPT_TEXT+=" For the Calendar section, use these events from Kit's saved copy of the calendar (briefs/calendar-cache.txt) instead of calling the calendar: list them under the Stale line, keep their label as written, and count them in the short texts as \"Meetings (saved calendar, may be stale)\":"$'\n'"$(cat briefs/calendar-cache.txt)"
      fi ;;
  esac
  # Records retention: show active legal holds at the top of the brief.
  if [ -f "$KIT/.install/shared/bin/kit-retention" ]; then
    HOLDS=$(python3 "$KIT/.install/shared/bin/kit-retention" holds --brief 2>/dev/null); HRC=$?
    if [ "$HRC" -ne 0 ]; then      # it read as none in force (1.10)
      echo "== $(date) $MODE: the legal holds couldn't be read (kit-retention holds, exit $HRC); the brief says so" >> "$LOG"
      PROMPT_TEXT+=$'\n\n'"Legal holds: they couldn't be read before this run. Put this line, as written, near the top of the brief: \"Legal holds: couldn't be checked today; run kit-retention holds.\" Don't say there are none."
      HOLDS=""
    fi
    [ -n "$HOLDS" ] && PROMPT_TEXT+=$'\n\n'"Active legal holds (nothing in these projects may be deleted, moved, or rewritten; list them in a \"Legal holds\" section near the top of the brief, by project name only): $HOLDS"
  fi
  [ -n "$ALERT_LINES" ] && PROMPT_TEXT+=$'\n\n'"Open alerts (kit-alerts): put each of these lines, as written, near the top of the brief (below the connector line, if there is one), and add \"Alerts: \" plus the number open to the health problems at the top of the text:"$'\n'"$ALERT_LINES"
  [ -n "$CONNECT_LINE" ] && PROMPT_TEXT+=$'\n\n'"Connector check before this run (kit-connect test): put this line, as written, at the top of the brief (below the Audit issue section, if there is one), and if any server says FAIL, add \"Connectors: \" plus the failing server names to the health problems at the top of the text: $CONNECT_LINE"
fi
# Kit's own parts of the brief (1.8.29; kit-briefprep before): what changed since the last brief that went, texts
# that didn't go, decisions waiting for your yes, brief tuning proposals (the first morning brief of the month that
# has any), and on the weekly review the sent-text audit, each as a section; and what you said yes to in brief tuning
# goes into the prompt (briefs/brief-tuning.txt). No model call.
if [[ "$MODE" = (morning|weekly) ]] && [ -f "$KIT/.install/shared/bin/kit-briefprep" ]; then
  BP_TEST=(); [ -n "$TEST" ] && BP_TEST=(--test)
  # Its own limit, and 30 seconds more before this one stops it (1.9.2: it was 240 for the weekly review too, whose
  # sections may take 10 minutes, and one that ran over took every later one with it).
  BP_LIMIT=${BRIEF_PREP_LIMIT:-$([ "$MODE" = "weekly" ] && echo 900 || echo 220)}
  [[ "$BP_LIMIT" == <30-7200> ]] || BP_LIMIT=$([ "$MODE" = "weekly" ] && echo 900 || echo 220)   # a mistyped one is the run's own (1.9.12)
  BP_LIMIT=$((BP_LIMIT + 60))
  perl -e 'alarm shift; exec @ARGV' "$BP_LIMIT" python3 "$KIT/.install/shared/bin/kit-briefprep" before "$MODE" "${BP_TEST[@]}" \
    >> "$LOG" 2>&1 || true
  [ -s briefs/brief-tuning.txt ] && PROMPT_TEXT+=$'\n\n'"$(cat briefs/brief-tuning.txt)"
  # What the brief reads, gathered (1.10.1; kit_pack), and the length it keeps to.
  [ "$MODE" = "morning" ] && [ -s briefs/ahead/reading-note.txt ] && PROMPT_TEXT+=$'\n\n'"$(cat briefs/ahead/reading-note.txt)"
fi
# The quiet-day brief (QUIET_DAY, 1.8.23; kit-quietday): when nothing changed in Kit's files since the last morning
# brief, ask for the short form (the model still writes the usual brief when its own steps find something new). A
# test run doesn't keep today's state. No model call.
if [ "$MODE" = "morning" ] && [ "${QUIET_DAY:-off}" = "on" ] && [ -f "$KIT/.install/shared/bin/kit-quietday" ]; then
  QD_SAVE=(); [ -n "$TEST" ] && QD_SAVE=(--no-save)
  perl -e 'alarm shift; exec @ARGV' 60 python3 "$KIT/.install/shared/bin/kit-quietday" check --write "${QD_SAVE[@]}" \
    >> "$LOG" 2>&1 || rm -f briefs/quiet-day.txt
  [ -s briefs/quiet-day.txt ] && PROMPT_TEXT+=$'\n\n'"$(cat briefs/quiet-day.txt)"
fi
# Usage-limit early warning (USAGE_LIMIT_MONTHLY_USD): kit-cost prints one line when this month's spend
# or its projection nears the per-user API limit.
if [ -f "$KIT/.install/shared/bin/kit-cost" ]; then
  LIMIT_WARN=$(python3 "$KIT/.install/shared/bin/kit-cost" limit --brief 2>> "$LOG") \
    || echo "== $(date) $MODE: the usage limit couldn't be checked (kit-cost), so the run has no warning of it" >> "$LOG"
  [ -n "$LIMIT_WARN" ] && PROMPT_TEXT+=$'\n\n'"Usage limit: add this line, as written, to the health section of what you write and to the health problems at the top of the text: $LIMIT_WARN"
fi
case "$COST_LEVEL" in
  warn|stop)
    PROMPT_TEXT+=$'\n\n'"Budget: $COST_PCT of this month's budget for Kit's scheduled runs is used. Add the line \"Budget: $COST_PCT used\" to the health section of what you write and as the last line before the closing line of every short text."
    if [ "$MODE" = "weekly" ]; then
      PROMPT_TEXT+=" Keep this run lean: skip the horizon scan's researcher call (list the due items only) and the optional parts of the monthly retrospective (keep only the three most important points)."
    fi ;;
esac
# Time limit for this run, in seconds. The weekly review does the most (auditor, horizon scan,
# sprint review, cost, retrospective), so it gets longer. Override with RUN_TIMEOUT_WEEKLY,
# RUN_TIMEOUT_WORKLIST, or RUN_TIMEOUT (every other run) in the config; TIMEOUT_KEY names the one
# that applies, for the failure notice.
case "$REC_MODE" in
  weekly)   TIMEOUT=${RUN_TIMEOUT_WEEKLY:-3000}; TIMEOUT_KEY=RUN_TIMEOUT_WEEKLY ;;
  worklist) TIMEOUT=${RUN_TIMEOUT_WORKLIST:-900}; TIMEOUT_KEY=RUN_TIMEOUT_WORKLIST ;;
  *)        TIMEOUT=${RUN_TIMEOUT:-1200}; TIMEOUT_KEY=RUN_TIMEOUT ;;
esac

# Weekly demand refresh (DEMAND_REFRESH="on" in the config; off by default): the weekly review has
# the demand tracker re-check the demands in its register through its connector, read-only and under
# its connector-guard hooks. demand_refresh.py (no connector or model call) checks DEMAND_SERVER,
# DEMAND_TOOLS (or the server's allow_tools in connector-guard.json, kept only if the guard would
# allow them), and DEMAND_REGISTER_DIR, and gives the prompt text plus the extra allowed tools. It's
# skipped, with a line in the review, at the budget's stop level or if the settings are incomplete.
DEMAND_RULES=()
if [ "$MODE" = "weekly" ] && [ "${DEMAND_REFRESH:-off}" = "on" ]; then
  DEMAND_OUT="$LOGDIR/.demand-refresh-$$.txt"
  DEMAND_LINES=("${(@f)$(python3 "$SHAREDIR/demand_refresh.py" --server "${DEMAND_SERVER:-}" \
      --tools "${DEMAND_TOOLS:-}" --register-dir "${DEMAND_REGISTER_DIR:-}" --timeout "$TIMEOUT" \
      --cost-level "$COST_LEVEL" --max "${DEMAND_REFRESH_MAX:-25}" --min-left "${DEMAND_REFRESH_MIN_LEFT:-10}" \
      --owner "${OWNER_NAME:-the owner}" --home "$HOME" --prompt "$SHAREDIR/prompt-demand-refresh.md" \
      --out "$DEMAND_OUT" 2>> "$LOG")}")
  if [ "${DEMAND_LINES[1]:-}" = "on" ]; then
    DEMAND_RULES=("${(@)DEMAND_LINES[2,-1]}")
    echo "== $(date) weekly: demand refresh on (${DEMAND_SERVER}, ${#DEMAND_RULES} allowed-tool rules added)" >> "$LOG"
  else
    echo "== $(date) weekly: demand refresh ${DEMAND_LINES[1]:-skip (demand_refresh.py failed)}" >> "$LOG"
  fi
  if [ -s "$DEMAND_OUT" ]; then
    PROMPT_TEXT+=$'\n\n'"$(cat "$DEMAND_OUT")"
  else
    PROMPT_TEXT+=$'\n\n'"Demand refresh: skipped this week (its setup check failed). Add a \"Demands: what changed\" section to the review with only the line \"Refresh skipped: setup check failed.\" Don't call the demand tracker or any connector for it."
  fi
  rm -f "$DEMAND_OUT"
fi
# Ticket watcher (TICKET_WATCH="on" in the config; off by default): the morning brief has the gateway search the
# service-management connector (TICKET_SERVER) read-only, under its connector-guard hooks, for your own tickets
# (TICKET_QUERY), and kit-tickets diff reports what changed since yesterday in a "Your tickets" section.
# ticket_watch.py (no connector or model call) picks the read-only tools the way the demand refresh does and gives
# the prompt text plus the extra allowed tools. It's skipped, with a line in the brief, at the budget's stop level or
# if the settings are incomplete.
TICKET_RULES=()
if [ "$MODE" = "morning" ] && [ "${TICKET_WATCH:-off}" = "on" ] && [ -f "$SHAREDIR/ticket_watch.py" ]; then
  rm -f "$KIT/briefs/tickets-today.json"
  TICKET_OUT="$LOGDIR/.ticket-watch-$$.txt"
  TICKET_LINES=("${(@f)$(python3 "$SHAREDIR/ticket_watch.py" --server "${TICKET_SERVER:-}" \
      --tools "${TICKET_TOOLS:-}" --query "${TICKET_QUERY:-}" --max "${TICKET_MAX:-40}" --days "${TICKET_DAYS:-14}" \
      --timeout "$TIMEOUT" --cost-level "$COST_LEVEL" --owner "${OWNER_NAME:-the owner}" --home "$HOME" \
      --prompt "$SHAREDIR/prompt-tickets.md" --out "$TICKET_OUT" 2>> "$LOG")}")
  if [ "${TICKET_LINES[1]:-}" = "on" ]; then
    TICKET_RULES=("${(@)TICKET_LINES[2,-1]}")
    echo "== $(date) morning: ticket watcher on (${TICKET_SERVER}, ${#TICKET_RULES} allowed-tool rules added)" >> "$LOG"
  else
    echo "== $(date) morning: ticket watcher ${TICKET_LINES[1]:-skip (ticket_watch.py failed)}" >> "$LOG"
  fi
  [ -z "${TICKET_LINES[1]:-}" ] && PROMPT_TEXT+=$'\n\n'"Ticket watcher: its setup check failed. Add a \"Your tickets\" section to the brief with only the line \"Not checked: the setup check failed.\""
  [ -s "$TICKET_OUT" ] && PROMPT_TEXT+=$'\n\n'"$(cat "$TICKET_OUT")"
  rm -f "$TICKET_OUT"
fi
# Monthly regulatory watch (REG_WATCH="on" in the config; off by default): on the first weekly review
# of each month (first Monday; REG_WATCH_WHEN="every-run" for every weekly review), the researcher
# writes a cited brief on last month's public changes to the regimes in compliance.md's "Regulatory
# watch" field, saved in the library, with three lines in the review. reg_watch.py (no web, connector,
# or model call) checks the date, the setup, the budget (skipped at warn or stop), and the time left
# (REG_WATCH_MIN_LEFT minutes), and gives the prompt text plus the tools it needs: Agent, WebSearch,
# and WebFetch, which are allowed only when the watch is on and due, and Edit on its folder.
REGWATCH_RULES=()
if [ "$MODE" = "weekly" ] && [ "${REG_WATCH:-off}" = "on" ] && [ -f "$SHAREDIR/reg_watch.py" ]; then
  REGWATCH_OUT="$LOGDIR/.reg-watch-$$.txt"
  REGWATCH_LINES=("${(@f)$(python3 "$SHAREDIR/reg_watch.py" --when "${REG_WATCH_WHEN:-first-monday}" \
      --cost-level "$COST_LEVEL" --timeout "$TIMEOUT" --min-left "${REG_WATCH_MIN_LEFT:-15}" \
      --owner "${OWNER_NAME:-the owner}" --home "$HOME" --prompt "$SHAREDIR/prompt-reg-watch.md" \
      --out "$REGWATCH_OUT" 2>> "$LOG")}")
  case "${REGWATCH_LINES[1]:-}" in
    on)
      REGWATCH_RULES=("${(@)REGWATCH_LINES[2,-1]}")
      echo "== $(date) weekly: regulatory watch on (${#REGWATCH_RULES} allowed-tool rules added)" >> "$LOG" ;;
    not-due) ;;
    *) echo "== $(date) weekly: regulatory watch ${REGWATCH_LINES[1]:-skip (reg_watch.py failed)}" >> "$LOG" ;;
  esac
  [ -z "${REGWATCH_LINES[1]:-}" ] && PROMPT_TEXT+=$'\n\n'"Regulatory watch: its setup check failed. Add a \"Regulatory watch\" section to the review with only the line \"Not checked: the setup check failed.\""
  [ -s "$REGWATCH_OUT" ] && PROMPT_TEXT+=$'\n\n'"$(cat "$REGWATCH_OUT")"
  rm -f "$REGWATCH_OUT"
fi
# Tools the unattended run may use, and what it may not: kit_permissions.py builds both from the config (ALLOW_TOOLS,
# ALLOW_TOOLS_WEEKLY or ALLOW_TOOLS_<MODE>, BLOCK_TOOLS, UNATTENDED_PROTECT) and the rules an option adds for this run.
# Its own list gets the basics (date, briefs/, journal/, the queue hygiene report, and STATUS.md for the morning
# brief), and each ~/ Bash rule a twin with the home folder spelled out. The deny list takes back what the owner's
# Claude Code rules allow but this run doesn't declare: Kit's instructions, memory, code, and settings always; the
# queue, STATUS.md, the owner's records, and Kit's record-changing commands unless the run declares them; and
# BLOCK_TOOLS. kit-permissions explain MODE shows both. If they can't be built, the run doesn't start.
# A replay gets the lists of the run it replays, so it can do no more than that run could.
PERM_MODE="$MODE"; [ "$MODE" = "replay" ] && PERM_MODE="$RR"
if [ "$PERM_MODE" = "weekly" ]; then
  MODE_TOOLS="${ALLOW_TOOLS_WEEKLY:-}"
else
  MODE_TOOLS_VAR="ALLOW_TOOLS_${(U)PERM_MODE//-/_}"; MODE_TOOLS="${(P)MODE_TOOLS_VAR:-}"
fi
PERM_ARGS=(runner --mode "$PERM_MODE" --platform mac --allow-tools "${ALLOW_TOOLS:-}" --mode-tools "$MODE_TOOLS"
           --block-tools "${BLOCK_TOOLS:-}" --protect "${UNATTENDED_PROTECT:-}")
for r in "${DEMAND_RULES[@]}" "${REGWATCH_RULES[@]}" "${TICKET_RULES[@]}"; do [ -n "$r" ] && PERM_ARGS+=(--extra "$r"); done
ALLOWED=(); DENIED=(); PERM_FAIL=""
if [ -f "$KIT/.install/shared/kit_permissions.py" ]; then
  PERM_LINES=("${(@f)$(perl -e 'alarm shift; exec @ARGV' 60 python3 "$KIT/.install/shared/kit_permissions.py" "${PERM_ARGS[@]}" 2>> "$LOG")}")
  for l in "${PERM_LINES[@]}"; do
    case "${l%%$'\t'*}" in
      allow) ALLOWED+=("${l#*$'\t'}") ;;
      deny)  DENIED+=("${l#*$'\t'}") ;;
    esac
  done
fi
if [ ${#ALLOWED} -eq 0 ] || [ ${#DENIED} -eq 0 ]; then
  PERM_FAIL="its permission list couldn't be built (kit_permissions.py)"
  echo "== $(date) $MODE: $PERM_FAIL" >> "$LOG"
  if [ "$MODE" = "morning" ] && [ "${DEGRADED_MODE:-on}" != "off" ] && [ -f "$KIT/.install/shared/bin/kit-degraded" ]; then
    DEGRADED_REASON="${DEGRADED_REASON:-$PERM_FAIL}"
  elif [ "$MODE" = "replay" ]; then
    DEGRADED_REASON="$PERM_FAIL"   # finish_replay records the model sections as skipped
  else
    step_rec model skipped "$PERM_FAIL"
    echo "== $(date) $MODE run skipped: $PERM_FAIL" >> "$LOG"
    echo "Kit's $MODE run didn't start: $PERM_FAIL, and it never runs without one. Log: ~/Claude/Agents/kit/.install/logs/$TODAY.log" > "$LOGDIR/failure-$MODE.txt"
    send_notice "$LOGDIR/failure-$MODE.txt" failure
    run_alerts
    exit 0
  fi
fi
args=(-p "$PROMPT_TEXT" --output-format json --allowedTools "${ALLOWED[@]}" --disallowedTools "${DENIED[@]}")
# Model for this run: kit-models apply writes MODEL_<MODE> lines to models.env (for example
# MODEL_WEEKLY=sonnet). Without it, the run uses Claude Code's default model.
[ -f "$SHAREDIR/models.env" ] && source "$SHAREDIR/models.env"
RUN_MODEL_VAR="MODEL_${(U)PERM_MODE}"
[ -n "${(P)RUN_MODEL_VAR:-}" ] && args+=(--model "${(P)RUN_MODEL_VAR}")

slept
echo "== $(date) start $MODE ${TEST}" >> "$LOG"
# JSON output carries the text result plus the run's estimated cost and token counts. kit-cost
# writes the text to the log and the cost to the ledger; if the output isn't JSON it logs it as is.
RUNOUT="$LOGDIR/.run-$MODE-$$.json"
RUNERR="$LOGDIR/.run-$MODE-$$.err"
rc=0; TIMED_OUT=""
# One claude attempt: output to RUNOUT, stderr to RUNERR (and the log); then record its cost.
run_claude() {
  : > "$RUNERR"
  perl -e 'alarm shift; exec @ARGV' "$TIMEOUT" claude "${args[@]}" > "$RUNOUT" 2> "$RUNERR"
  rc=$?
  cat "$RUNERR" >> "$LOG"
  [ "$rc" -eq 142 ] && TIMED_OUT=1 && echo "== $(date) $MODE run hit its time limit ($((TIMEOUT / 60)) min) and was stopped" >> "$LOG"
  # A usage-limit failure is recorded so the next runs stand down instead of failing in turn.
  if [ -f "$LIMITS" ] && [ "${USAGE_LIMIT_GUARD:-on}" != "off" ] && [ -z "$TIMED_OUT" ] \
     && { [ "$rc" -ne 0 ] || grep -qE '"is_error": *true' "$RUNOUT" 2>/dev/null; }; then
    if LIMIT_HIT=$(python3 "$LIMITS" detect --source "$MODE" "$RUNERR" "$RUNOUT" 2>> "$LOG"); then
      echo "== $(date) $MODE: Claude usage limit reached ($LIMIT_HIT); later runs stand down until it resets" >> "$LOG"
      LIMIT_REASON="Claude usage limit reached; access returns $(python3 "$LIMITS" when 2>/dev/null)"
    fi
  fi
  if [ -f "$KIT/.install/shared/bin/kit-cost" ]; then
    python3 "$KIT/.install/shared/bin/kit-cost" record --mode "$MODE" --rc "$rc" --json-file "$RUNOUT" --log "$LOG" 2>> "$LOG" \
      || cat "$RUNOUT" >> "$LOG"
  else
    cat "$RUNOUT" >> "$LOG"
  fi
}
# Auto-retry (RETRY_ON, default on; kit_runner.py retry): retry once, after RETRY_DELAY seconds (default 120), when the
# run failed in a way that looks transient (overload, rate limit, network, a 5xx or 529 from the
# API) and wrote no text. Never after a timeout, or a refusal over permissions or policy.
may_retry() { [ "$rc" -ne 0 ] && [ -z "$TIMED_OUT" ] && [ ! -s "$TEXT" ]; }   # whatever is said, nothing else is ever run twice
own_retry() {   # 1.9.13's rules: WHY is the reason to try again, or empty
  WHY=""
  if may_retry && [ "${RETRY_ON:-on}" != "off" ]; then WHY=$(transient_reason); fi
}
try_again() {   # sets WHY
  local a=(); [ -n "$TIMED_OUT" ] && a+=(--timed-out); [ -s "$TEXT" ] && a+=(--text); [ -n "$LIMIT_REASON" ] && a+=(--limited)
  if decide retry --file "$SHAREDIR/config" --code "$rc" "${a[@]}" "$RUNERR" "$RUNOUT"; then
    case "${ANSWER[do]:-}" in
      no) WHY=""; return ;;
      retry) if may_retry && [ -n "${ANSWER[why]:-}" ]; then WHY="${ANSWER[why]}"; return; fi ;;
    esac
    own_rules retry "it says ${ANSWER[do]:-nothing}, which can't be right"
  fi
  own_retry
}
transient_reason() {
  local blob p hit; blob="$(cat "$RUNERR" "$RUNOUT" 2>/dev/null)"
  [ -n "$LIMIT_REASON" ] && return 1   # a usage limit doesn't lift in two minutes
  print -r -- "$blob" | grep -qiE 'permission|not allowed|denied|refus|policy' && return 1
  # Most specific first, so the log names the actual cause.
  for p in 'overload(ed)?' 'rate.?limit(ed)?' 'too many requests' '(^|[^0-9])(429|500|502|503|504|529)([^0-9]|$)' \
           'service unavailable' 'temporarily unavailable' 'ECONNRESET|ECONNREFUSED|ETIMEDOUT|ENOTFOUND' \
           'network (error|is unreachable)' 'connection (reset|refused|error)' 'api error'; do
    hit=$(print -r -- "$blob" | grep -oiE "$p" | head -1 | sed -E 's/^[^A-Za-z0-9]+//; s/[^A-Za-z0-9]+$//')
    [ -n "$hit" ] && { print -r -- "$hit"; return 0; }
  done
  return 1
}
# Connection check: when the API can't be reached, check every 30 seconds for up to CONNECTION_WAIT
# seconds, then skip the model run rather than let it retry for an hour.
OFFLINE=""
if [ -z "$DEGRADED_REASON" ] && [ "${CONNECTION_CHECK:-on}" != "off" ]; then
  netwait=0
  # Probe the API Claude Code will use (ANTHROPIC_BASE_URL when set), through the proxy when one is set.
  PROBE_URL="${CONNECTION_URL:-${ANTHROPIC_BASE_URL:-https://api.anthropic.com}}"
  PROXY_ARGS=()
  PROBE_PROXY="${HTTPS_PROXY:-${https_proxy:-}}"
  [ -n "$PROBE_PROXY" ] && PROXY_ARGS=(--proxy "$PROBE_PROXY")
  until curl -s -o /dev/null --max-time 10 "${PROXY_ARGS[@]}" "$PROBE_URL"; do
    if [ "$netwait" -ge "${CONNECTION_WAIT:-300}" ]; then
      echo "== $(date) $MODE: no internet connection after ${netwait}s; skipping the model run" >> "$LOG"
      DEGRADED_REASON="the Mac had no internet connection"; OFFLINE=1
      break
    fi
    sleep 30; netwait=$((netwait + 30))
  done
fi
if [ -n "$DEGRADED_REASON" ]; then
  echo "== $(date) $MODE: no model run ($DEGRADED_REASON); writing a degraded brief" >> "$LOG"
  : > "$RUNOUT"
else
  run_claude
  try_again
  if [ -n "$WHY" ]; then
    echo "== $(date) retrying $MODE after transient failure ($WHY)" >> "$LOG"
    sleep "${RETRY_DELAY:-120}"
    run_claude
  fi
fi
rm -f "$RUNOUT" "$RUNERR"
[ -n "$OFFLINE" ] && rc=1
if [ -f "$LIMITS" ]; then
  if [ -z "$DEGRADED_REASON" ] && [ "$rc" -eq 0 ] && [ -z "$LIMIT_REASON" ] && [ -s "$LOGDIR/usage-limit.json" ]; then
    python3 "$LIMITS" success --source "$MODE" 2>> "$LOG" && echo "== $(date) usage limit cleared (the $MODE run succeeded)" >> "$LOG"
  elif [ -n "$LIMIT_REASON" ] && [ -z "$DEGRADED_REASON" ]; then
    limit_notice
  fi
fi
slept
echo "== $(date) end $MODE rc=$rc" >> "$LOG"

finish
