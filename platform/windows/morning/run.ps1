# run.ps1: Kit's scheduled runs on Windows, started by Task Scheduler.
#
#   run.ps1            morning brief (weekdays 7:45, delivered by ~8:00)
#   run.ps1 weekly     weekly review (Monday 6:30, so it finishes before the morning brief)
#   run.ps1 worklist   proposed work list for the owner to approve (Monday to Thursday 9:00)
#   run.ps1 eod        end-of-day wrap (Monday to Thursday 17:30, Friday 15:30): kit-wrap, no model call
#                      (EOD_MODEL="on" uses Claude and prompt-eod.md instead; EOD="off" skips it)
#   run.ps1 open       post-open read (weekdays 9:45)        optional extra for a trading setup
#   run.ps1 journal    trade journal after the close         optional extra for a trading setup
#                      (no delivery unless it fails)
#   run.ps1 replay     kit-replay's rerun of only the steps of a morning or weekly run that failed or were
#                      skipped (KIT_REPLAY_DATE, KIT_REPLAY_RUN, KIT_REPLAY_SHELL, KIT_REPLAY_MODEL): never
#                      delivers, never waits for the lock, and gets the replayed run's permission lists
#                      (1.8.9: a morning replay is essential at the budget's stop level; with
#                      KIT_REPLAY_RESEND=1 it redoes only a failed delivery, from briefs\unsent-RUN.txt and,
#                      since 1.8.10, its work and personal versions beside it)
#   run.ps1 NAME       a run of your own: its prompt is .install\prompts\prompt-NAME.md (kept out of the
#                      shared package), its short text briefs\NAME-text.txt, and its extra tools
#                      ALLOW_TOOLS_<NAME> in the config (any run's extra tools can go there, too).
#
# Before the morning brief and the weekly review, run.ps1 writes briefs\dates.txt (kit-dates),
# briefs\renewals.txt (kit-expiry brief) and, for the review, briefs\renewals-missing.txt, with no
# model call; the morning run also adds a to-do for each date or renewal that needs one. Each hook in
# .install\brief.d\ (.ps1, .py, .cmd, .bat, or .exe) prints a section to briefs\extra-<hook>.txt, and says who
# it's for in a comment near its top (# kit-audience: work, mixed, personal, church, or care; REM in a .cmd); one
# that doesn't say is left out of what's published for the phone while PUBLISH_PERSONAL is off (1.8.25). With
# PPMX_PULSE="on", PPMX_PULSE_DAY's morning brief gets the PPM Express pulse (kit-ppmx pulse); with
# ARCH_DIGEST="on", the first weekly review of each month drafts last month's architecture digest (kit-digest).
#
# Its logic is tested under PowerShell 7 against a fake claude (tests/test_runps1.sh), and CI checks that
# it parses; it hasn't yet been run on a real Windows machine: Task Scheduler starting it, the py launcher,
# and the Outlook COM calls the mail and calendar commands make during a run are untested there.
#
# Faithful PowerShell port of platform/mac/morning/run.sh (the authoritative behavior):
# same modes, skip-days, once-per-day ".done" markers, the kit-pause kill switch, the kit-cost
# budget guard (with degraded mode: at the stop level, or when the morning run fails or times out,
# kit-degraded writes the brief with no model call; DEGRADED_MODE="off" turns it off),
# and one automatic retry after a failure that looks transient (RETRY_ON, RETRY_DELAY),
# a headless `claude -p` run with JSON output (its cost goes to the kit-cost ledger),
# the model from models.env (kit-models apply), a time limit per kind of run, one run at a time
# (a lock), a short text file written by the agent, a pluggable delivery step, a dashboard
# refresh, and an auto-commit of the kit home when it is a git repo.
#
# Not ported: the Outlook check and restart before a run (kit-outlook is macOS-only and reports "skipped"
# here; OUTLOOK_RECOVER doesn't apply), so on Windows calendar and mail fail the old way if Outlook doesn't
# answer, but the degraded brief falls back to the saved calendar (kit-calcache).
#
# To test a run without using up that day's run (mirrors the Mac test-run marker):
#   New-Item -ItemType File "$env:USERPROFILE\Claude\Agents\kit\.install\platform\windows\morning\test-run"
#   powershell -ExecutionPolicy Bypass -NoProfile -File run.ps1 morning   (or open, weekly)
#
# Settings live in .install\shared\morning\config (shared with the Mac, KEY="value" lines):
#   OWNER_NAME, SKIP_DAYS, BLOCK_TOOLS, ALLOW_TOOLS, ALLOW_TOOLS_WEEKLY, ALLOW_TOOLS_<MODE>, the
#   end-of-day wrap (EOD, EOD_MODEL, RUN_TIMEOUT_EOD), the PPM Express pulse (PPMX_PULSE, PPMX_PULSE_DAY,
#   PPMX_PULSE_TIMEOUT), the monthly digest (ARCH_DIGEST, ARCH_DIGEST_WHEN, ARCH_DIGEST_TIMEOUT), the
#   connection check (CONNECTION_CHECK, CONNECTION_WAIT, CONNECTION_URL), the weekly demand refresh
#   (DEMAND_REFRESH, DEMAND_SERVER, DEMAND_TOOLS, DEMAND_REGISTER_DIR), the monthly regulatory watch
#   (REG_WATCH, REG_WATCH_WHEN, REG_WATCH_MIN_LEFT), the connector outage alert
#   (CONNECTOR_FAIL_STREAK), the run and cost alerts (RUN_ALERTS, RUN_ALERTS_TIMEOUT, RUN_FAIL_STREAK,
#   RUN_WINDOW_<MODE>, COST_ALERT_PROJECTION, COST_SPIKE_FACTOR; read by run_alerts.py), the time limits
#   RUN_TIMEOUT (1200 s), RUN_TIMEOUT_WEEKLY (3000), RUN_TIMEOUT_WORKLIST (900), RUN_LOCK_WAIT
#   (1800), the budget keys COST_BUDGET_MONTHLY, COST_STOP_PCT, COST_ESSENTIAL_MODES, and the
#   delivery keys:
#   DELIVERY (space-separated: local | outlook-drafts | outlook-review | sms), DELIVERY_EMAIL_TO,
#   and for the legacy sms hook DELIVERY_SMS_TO, DELIVERY_SMS_API_URL, DELIVERY_SMS_API_KEY_ENV.
#   Delivery itself is shared/deliver.py, which never sends mail. The older DELIVERY_CHANNEL
#   (toast|file|email|sms) still works when DELIVERY is unset: toast and file map to local,
#   email maps to outlook-review, sms to sms.

param(
    [string]$Mode = "morning"
)

# Don't let a single non-terminating error abort the whole run; we handle failures explicitly
# and this job must be resilient when unattended.
$ErrorActionPreference = "Continue"

# --- Paths -----------------------------------------------------------------------------------
$KitHome  = Join-Path $env:USERPROFILE "Claude\Agents\kit"
$WinDir   = Join-Path $KitHome ".install\platform\windows\morning"  # windows runner assets (test-run marker)
$ShareDir = Join-Path $KitHome ".install\shared\morning"            # shared prompts + config
$LogDir   = Join-Path $KitHome ".install\logs"                      # OS-neutral run logs
$Now      = Get-Date                                                # one look at the clock for the day, the weekday, and the hour (1.10)
$Today    = $Now.ToString("yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture)      # the same day whatever calendar Windows shows
$Log      = Join-Path $LogDir "$Today.log"

New-Item -ItemType Directory -Force -Path $LogDir, (Join-Path $KitHome "briefs"), (Join-Path $KitHome "journal") | Out-Null
# What Kit reads ahead and keeps overnight is a cache, and stays out of the folder's history (1.9.10; as run.sh does).
$cacheDir = Join-Path $KitHome ".install\cache"
if ((Test-Path -LiteralPath $cacheDir) -and -not (Test-Path -LiteralPath (Join-Path $cacheDir ".gitignore"))) {
    try { [System.IO.File]::WriteAllText((Join-Path $cacheDir ".gitignore"), "*`n") } catch { }
}

function Write-Log([string]$msg) {
    # Append a line to the day's log; best-effort so a logging failure never aborts a run.
    try { Add-Content -LiteralPath $Log -Value $msg -Encoding UTF8 } catch {}
}

# What a program says of an error goes in the log, and the rest goes on (1.10.2). Use: & program ... 2>&1 | Out-Said
filter Out-Said { if ($_ -is [System.Management.Automation.ErrorRecord]) { Write-Log "   $_" } else { $_ } }

# --- Config ----------------------------------------------------------------------------------
# The config is shared with the Mac and written as shell assignments (KEY="value"). PowerShell
# can't source that, so parse KEY=VALUE lines ourselves, stripping optional quotes and comments.
function Read-Config([string]$path) {
    # A setting's name counts letter for letter, as in the shell and in kit_runconfig (1.10, W20): @{} took skip_days for SKIP_DAYS.
    $cfg = New-Object System.Collections.Hashtable ([System.StringComparer]::Ordinal)
    if (-not (Test-Path -LiteralPath $path)) { return $cfg }
    foreach ($line in Get-Content -LiteralPath $path -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $eq = $t.IndexOf("=")
        if ($eq -lt 1) { continue }
        $key = ($t.Substring(0, $eq).Trim() -replace '^export\s+', '')
        $val = $t.Substring($eq + 1).Trim()
        # The rules every reader of this file follows (shared/kit_runconfig.py; 1.9.7): a quoted value is what's between
        # the quotes, and anything after the closing quote is a note; a value with no quotes ends at a note (a # with a
        # space before it). A note after a quoted value used to leave the quotes, and the note, in the value.
        if ($val.Length -ge 1 -and ($val[0] -eq '"' -or $val[0] -eq "'")) {
            $end = $val.IndexOf($val[0], 1)
            $val = if ($end -gt 0) { $val.Substring(1, $end - 1) } else { $val.Substring(1) }
        } elseif ($val.StartsWith("#")) {
            $val = ""          # KEY= # note: nothing was set, and the note isn't the value (1.9.10, W20; as kit_runconfig reads it)
        } else {
            $val = ($val -split '\s+#', 2)[0].Trim()
        }
        $cfg[$key] = $val
    }
    return $cfg
}

$Config = Read-Config (Join-Path $ShareDir "config")
function Cfg([string]$key, [string]$default = "") {
    if ($Config.ContainsKey($key) -and $Config[$key] -ne "") { return $Config[$key] }
    return $default
}

# A setting that's a number, or its usual one when it isn't (1.10): the run used to end there, halfway, with nothing sent.
function CfgInt([string]$key, [int]$default) {
    $n = 0
    if ([int]::TryParse((Cfg $key "$default"), [ref]$n)) { return $n }
    Write-Log "== $(Get-Date) settings: $key isn't a number, so it's $default"
    return $default
}

$OwnerName  = Cfg "OWNER_NAME" "the owner"
$SkipDays   = Cfg "SKIP_DAYS" ""
$BlockTools = Cfg "BLOCK_TOOLS" ""
$AllowTools = Cfg "ALLOW_TOOLS" ""
# Delivery channels for shared/deliver.py. DELIVERY wins; otherwise map the legacy
# DELIVERY_CHANNEL (toast -> local, file -> local, email -> outlook-review, sms -> sms).
$Delivery   = (Cfg "DELIVERY" "").ToLower()
if ($Delivery.Trim() -eq "") {
    switch ((Cfg "DELIVERY_CHANNEL" "").ToLower()) {
        "email" { $Delivery = "outlook-review" }
        "sms"   { $Delivery = "sms" }
        default { $Delivery = "local" }   # toast, file, or unset
    }
}

# --- Locate Python (prefer the "py -3" launcher; fall back to "python") ----------------------
# Every Python this run starts, and the Kit tools Claude starts during it, run in UTF-8 mode: Kit's files are
# UTF-8, and before Python 3.15 Windows reads and writes text in the ANSI code page (as the command shims do).
$env:PYTHONUTF8 = "1"
$env:KIT_RUN_ID = "$Mode-$(Get-Date -Format yyyyMMdd-HHmmss)"   # one name for all of this run's changes (kit-undo session --run; 1.9.3)
$env:KIT_SCHEDULED = "1"      # what these runs change is listed apart (kit-undo list --all)
function Resolve-Python {
    if (Get-Command py -ErrorAction SilentlyContinue)     { return @{ Exe = "py";     Args = @("-3") } }
    if (Get-Command python -ErrorAction SilentlyContinue) { return @{ Exe = "python"; Args = @() } }
    return $null
}

# Run one program with a time limit (the Mac's `perl -e 'alarm ...'`): its output goes to $OutFile (raw
# bytes, so a tool's UTF-8 stays UTF-8) or to the log, its errors to the log. Returns its exit code, or 124
# when it was stopped at the limit. Never throws.
function ConvertTo-ArgString([string[]]$list) {
    # Start-Process joins its arguments with spaces, so quote each one the way Windows programs split them.
    ($list | ForEach-Object {
        $a = "$_"
        if ($a -ne "" -and $a -notmatch '[\s"]') { $a }
        else { '"' + (($a -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"' }
    }) -join " "
}
function Invoke-Timed([string]$Exe, [string[]]$ArgList, [int]$Limit, [string]$OutFile = "") {
    $tag = [guid]::NewGuid().ToString("N").Substring(0, 8)
    $out = if ($OutFile -ne "") { $OutFile } else { Join-Path $LogDir ".timed-$PID-$tag.out" }
    $err = Join-Path $LogDir ".timed-$PID-$tag.err"
    $code = 1
    try {
        $sp = @{ FilePath = $Exe; NoNewWindow = $true; PassThru = $true
                 RedirectStandardOutput = $out; RedirectStandardError = $err }
        if ($ArgList.Count -gt 0) { $sp.ArgumentList = (ConvertTo-ArgString $ArgList) }
        $p = Start-Process @sp
        $null = $p.Handle   # keeps the exit code readable once it ends (Windows PowerShell 5.1)
        if ($p.WaitForExit($Limit * 1000)) {
            $p.WaitForExit()
            $code = $p.ExitCode
        } else {
            if ($IsWindows -or $env:OS -eq "Windows_NT") { & taskkill /PID $p.Id /T /F 2>&1 | Out-Null }
            else { try { $p.Kill() } catch {} }
            $what = @($ArgList | Where-Object { "$_" -match '[\\/]' } | Select-Object -First 1)
            $what = if ($what.Count) { Split-Path -Leaf $what[0] } else { $Exe }
            Write-Log "== $(Get-Date) $what stopped after $Limit s"
            $code = 124
            if ($OutFile -ne "") { Remove-Item -LiteralPath $OutFile -Force -ErrorAction SilentlyContinue }   # half an answer isn't one (1.10)
        }
    } catch {
        Write-Log "== $(Get-Date) couldn't run ${Exe}: $($_.Exception.Message)"
    }
    if ($OutFile -eq "" -and (Test-Path -LiteralPath $out)) {
        Get-Content -LiteralPath $out -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Write-Log "$_" }
        Remove-Item -LiteralPath $out -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $err) {
        Get-Content -LiteralPath $err -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Write-Log "$_" }
        Remove-Item -LiteralPath $err -Force -ErrorAction SilentlyContinue
    }
    if ($null -eq $code) { $code = 1 }
    return [int]$code
}
# A Kit Python tool, with a time limit (see Invoke-Timed).
function Invoke-KitPy([string]$Tool, [string[]]$ToolArgs, [int]$Limit, [string]$OutFile = "") {
    $py = Resolve-Python
    if ($null -eq $py) { Write-Log "== $(Get-Date) no Python found for $(Split-Path -Leaf $Tool)"; return 1 }
    return (Invoke-Timed $py.Exe @($py.Args + @($Tool) + $ToolArgs) $Limit $OutFile)
}
function Test-NonEmpty([string]$path) {
    (Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path).Length -gt 0)
}

# What a run decides is decided in one place for this runner and the Mac's (1.10; shared\kit_runner.py): the settings it goes by, whether it
# begins, what the budget means for it, and whether a failed try is made again. Get-Decision NAME ARGS asks, and returns the answer (KEY ->
# value; its notes in $script:Notes), or $null. When that part is missing, breaks, takes over 20 seconds, or says something that isn't an
# answer, the log says so, and this run goes by its own rules below, which are 1.9.13's, for that and for everything after it.
$RunnerPy = Join-Path $KitHome ".install\shared\kit_runner.py"
$ConfigFile = Join-Path $ShareDir "config"
$script:OwnRules = $false
$script:Notes = @()
function Set-OwnRules([string]$which, [string]$why) {   # this run stops asking
    $script:OwnRules = $true
    Write-Log "== $(Get-Date) kit_runner.py gave no answer this run can use (${which}: $why), so the $Mode run goes by its own rules, as before 1.10"
}
function Get-Decision([string]$which, [string[]]$more) {
    $script:Notes = @()
    if ($script:OwnRules) { return $null }
    if (-not (Test-Path -LiteralPath $RunnerPy)) { Set-OwnRules $which "it isn't there"; return $null }
    $limit = 20
    if ("$env:KIT_TEST_DECIDE_LIMIT" -match '^\d+$') { $limit = [int]$env:KIT_TEST_DECIDE_LIMIT }
    $file = Join-Path $LogDir ".decide-$PID.txt"
    $code = Invoke-KitPy $RunnerPy (@($which) + $more) $limit $file
    $got = @()
    if ($code -eq 0) { $got = @(Get-Content -LiteralPath $file -Encoding UTF8 -ErrorAction SilentlyContinue) }
    Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
    if ($code -ne 0) { Set-OwnRules $which $(if ($code -eq 124) { "it took too long" } else { "exit $code" }); return $null }
    $answer = New-Object System.Collections.Hashtable ([System.StringComparer]::Ordinal)
    $whole = $got.Count -ge 2 -and $got[0] -ceq "kit-runner 1 $which" -and $got[$got.Count - 1] -ceq "end $($got.Count - 2)"
    for ($i = 1; $whole -and $i -lt $got.Count - 1; $i++) {
        $tab = $got[$i].IndexOf("`t")
        if ($tab -lt 1) { $whole = $false; break }
        $k = $got[$i].Substring(0, $tab); $v = $got[$i].Substring($tab + 1)
        if ($k -ceq "note") { $script:Notes += $v } else { $answer[$k] = $v }
    }
    if (-not $whole) { Set-OwnRules $which "that isn't an answer"; return $null }
    return $answer
}
$SetNumbers = @("RUN_TIMEOUT", "RUN_TIMEOUT_WEEKLY", "RUN_TIMEOUT_WORKLIST", "RUN_TIMEOUT_EOD", "RUN_LOCK_WAIT", "RUN_LOCK_STALE", "RETRY_DELAY",
                "CONNECTION_WAIT", "CONNECTOR_CHECK_TIMEOUT", "CONNECTOR_FAIL_STREAK", "RUN_ALERTS_TIMEOUT", "CALENDAR_CACHE_TIMEOUT", "HOOK_TIMEOUT",
                "BRIEF_PREP_LIMIT")
$SetSwitches = @("EOD", "RUN_TOGETHER", "RETRY_ON", "CONNECTION_CHECK", "DEGRADED_MODE", "USAGE_LIMIT_GUARD", "RUN_ALERTS", "OUTLOOK_CHECK",
                 "CALENDAR_CACHE", "CONNECTOR_CHECK", "RUN_AWAKE", "EOD_MODEL", "QUIET_DAY", "AUDIO_BRIEF", "DEMAND_REFRESH", "TICKET_WATCH", "REG_WATCH")
$Answer = Get-Decision "settings" @("--platform=windows", "--file=$ConfigFile", "--mode=$Mode")
if ($null -ne $Answer) {
    # Every line has to be a setting this runner has, with a value it can have.
    $odd = @($Answer.Keys | Where-Object { -not (($SetNumbers -ccontains $_ -and $Answer[$_] -match '^[0-9]{1,9}$') -or
                                                 ($SetSwitches -ccontains $_ -and $Answer[$_] -cin @("on", "off"))) })
    if ($Answer.Count -eq 0 -or $odd.Count -gt 0) { Set-OwnRules "settings" "a setting it doesn't know" }
    else {
        foreach ($k in @($Answer.Keys)) { $Config[$k] = $Answer[$k] }
        foreach ($k in $script:Notes) { Write-Log "== $(Get-Date) settings: $k" }
    }
}

# --- Mode -> prompt + text file --------------------------------------------------------------
# A run of your own (run.ps1 NAME, lowercase letters, digits, and hyphens) uses its prompt in
# .install\prompts\prompt-NAME.md; anything else is the morning brief.
$CustomPrompt = Join-Path $KitHome ".install\prompts\prompt-$Mode.md"
switch -CaseSensitive ($Mode) {
    "open"    { $Prompt = Join-Path $ShareDir "prompt-open.md";    $TextRel = "briefs\open-text.txt" }
    "weekly"  { $Prompt = Join-Path $ShareDir "prompt-weekly.md";  $TextRel = "briefs\weekly-text.txt" }
    "journal" { $Prompt = Join-Path $ShareDir "prompt-journal.md"; $TextRel = "briefs\journal-text.txt" }
    "worklist" { $Prompt = Join-Path $ShareDir "prompt-worklist.md"; $TextRel = "briefs\worklist-text.txt" }
    "eod"     {
        $Prompt = Join-Path $ShareDir "prompt-eod.md"; $TextRel = "briefs\eod-text.txt"
    }
    "replay"  {
        # kit-replay: rerun only what failed in a morning or weekly run; never delivers, never waits for the lock
        $RR = "$env:KIT_REPLAY_RUN"; $RD = "$env:KIT_REPLAY_DATE"
        $Prompt = Join-Path $ShareDir "prompt-replay.md"; $TextRel = "briefs\replay-text.txt"
    }
    default   {
        if ($Mode -cmatch '^[a-z][a-z0-9-]*$' -and $Mode -ne "morning" -and (Test-Path -LiteralPath $CustomPrompt)) {
            $Prompt = $CustomPrompt; $TextRel = "briefs\$Mode-text.txt"
        } else {
            $Mode = "morning"; $Prompt = Join-Path $ShareDir "prompt.md"; $TextRel = "briefs\latest-text.txt"
        }
    }
}
$Text = Join-Path $KitHome $TextRel

# Once-per-day marker: morning uses the bare date, the others suffix the mode (matches run.sh).
$Done = if ($Mode -eq "morning") { Join-Path $LogDir "$Today.done" }
        else                     { Join-Path $LogDir "$Today.$Mode.done" }

# The step record (kit_steps.py): what each step of a morning or weekly run did, for kit-replay. A replay adds to
# the record of the run it replays. Add-Step STEP STATUS [DETAIL]; it never fails the run.
$StepsPy = Join-Path $KitHome ".install\shared\kit_steps.py"
$RecMode = $Mode; $RecDate = $Today; $RecFlag = @(); $SelfStep = "model"
if ($Mode -eq "replay") { $RecMode = $RR; $RecDate = $RD; $RecFlag = @("--replay"); $SelfStep = "replay" }
# EssMode: the mode the budget guard judges. A replay counts as the run it replays, so a morning replay is
# essential (COST_ESSENTIAL_MODES) like the morning brief. Resend: kit-replay --resend (delivery only, no model).
$EssMode = $Mode; $Resend = $false
if ($Mode -eq "replay") { $EssMode = $RR; if ("$env:KIT_REPLAY_RESEND" -eq "1") { $Resend = $true } }
function Add-Step([string]$step, [string]$status, [string]$detail = "") {
    if ($RecMode -notin @("morning", "weekly") -or -not (Test-Path -LiteralPath $StepsPy)) { return }
    $spy = Resolve-Python
    if ($null -eq $spy) { return }
    try {
        & $spy.Exe @($spy.Args + @($StepsPy, "add", "--kit", $KitHome, "--mode", $RecMode, "--date", $RecDate,
            "--step", $step, "--status", $status, "--detail=$detail") + $RecFlag) 2>&1 | ForEach-Object { Write-Log "$_" }
    } catch { }
}

# Whether this run begins (kit_runner.py start): Kit is paused, the run is switched off, a replay that wasn't asked for properly, the journal
# before the close, a test, a day in SKIP_DAYS, one of its kind done already today, a post-open read once it's stale.
$TestMarker = Join-Path $WinDir "test-run"
$PausedFile = Join-Path $KitHome ".install\PAUSED"
$Test = ""
$Start = ""
$Answer = Get-Decision "start" @("--platform=windows", "--kit=$KitHome", "--file=$ConfigFile", "--mode=$Mode",
    "--now=$($Now.ToString('yyyy-MM-ddTHH:mm:ss', [Globalization.CultureInfo]::InvariantCulture))")
if ($null -ne $Answer) {
    # An answer that can be true: a skip says why, a test has its marker, and what's done today isn't begun again.
    $marked = $Mode -ne "replay" -and (Test-Path -LiteralPath $TestMarker)
    $fits = switch -CaseSensitive ("$($Answer['do'])") {
        "skip"   { "$($Answer['say'])" -ne "" }
        "refuse" { $Mode -eq "replay" -and "$($Answer['say'])" -ne "" }
        "run"    { "$($Answer['test'])" -ceq $(if ($marked) { "yes" } else { "no" }) -and ($marked -or $Mode -eq "replay" -or -not (Test-Path -LiteralPath $Done)) }
        default  { $false }
    }
    if ($fits) { $Start = $Answer["do"] } else { Set-OwnRules "start" "it says $($Answer['do']), which can't be right" }
}
if ($Start -eq "skip") { Write-Log "== $(Get-Date) $($Answer['say'])"; exit 0 }
if ($Start -eq "refuse") { Write-Log "== $(Get-Date) $($Answer['say'])"; exit 2 }
if ($Start -eq "run") {
    if ($Answer["test"] -eq "yes") { $Test = "[Test] " }
} else {   # 1.9.13's rules
    if ($Mode -eq "eod" -and (Cfg "EOD" "on") -eq "off") { exit 0 }
    if ($Mode -eq "replay" -and ($RR -notin @("morning", "weekly") -or $RD -notmatch '^\d{4}-\d{2}-\d{2}$')) {
        Write-Log "== $(Get-Date) replay run refused: KIT_REPLAY_RUN and KIT_REPLAY_DATE must be set (kit-replay sets them)"
        exit 2
    }
    $dow = [int]$Now.DayOfWeek      # Sunday = 0 ... Saturday = 6
    $IsoDow = if ($dow -eq 0) { 7 } else { $dow }      # 1 = Monday ... 7 = Sunday (matches `date +%u`)
    $Hour = $Now.Hour
    # Kill switch: while kit-pause is on, no scheduled run starts (the test-run marker is left alone).
    if (Test-Path -LiteralPath $PausedFile) {
        $why = (Get-Content -LiteralPath $PausedFile -TotalCount 1 -ErrorAction SilentlyContinue)
        Write-Log "== $(Get-Date) $Mode run skipped: Kit is paused ($why); kit-pause resume to restart"
        exit 0
    }
    # The journal scores a finished session, so it never runs before the close, not even as a test.
    if ($Mode -eq "journal" -and $Hour -lt 16) {
        Write-Log "== $(Get-Date) journal run skipped: before the close"
        exit 0
    }
    if ($Mode -eq "replay") {
        # a replay is asked for in a session: no test marker, skip days, or once-a-day marker
    } elseif (Test-Path -LiteralPath $TestMarker) {
        $Test = "[Test] "
    } else {
        # Skip the days listed in SKIP_DAYS; the weekly review keeps its own schedule.
        if ($Mode -ne "weekly" -and $SkipDays.Trim() -ne "") {
            foreach ($d in ($SkipDays -split '\s+')) {
                if ($d -ne "" -and $d -eq "$IsoDow") { exit 0 }
            }
        }
        # One run of each kind a day.
        if (Test-Path -LiteralPath $Done) { exit 0 }
        # No post-open read once it's stale.
        if ($Mode -eq "open" -and $Hour -ge 12) {
            Write-Log "== $(Get-Date) open run skipped: too late in the day"
            exit 0
        }
    }
}
if ($Test -ne "") { Remove-Item -LiteralPath $TestMarker -Force -ErrorAction SilentlyContinue }

# --- Delivery (shared/deliver.py, with a file fallback) --------------------------------------
# deliver.py handles every channel (see its header): local notification + dashboard, Outlook
# drafts (saved, or opened for review; never sent), and the legacy sms hook. If it can't run or
# no channel works, the message is written to a file so it is never lost. Send-Brief returns
# $false only when even the file fallback failed; the caller then keeps the unsent copy and does
# NOT mark the day done, so it retries.
function Invoke-FileFallback([string]$message, [string]$reason) {
    try {
        $stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
        $path  = Join-Path $KitHome ("briefs\delivered-$Mode-$stamp.txt")
        Set-Content -LiteralPath $path -Value $message -Encoding UTF8
        $script:OnlyToFile = $true
        Write-Log "== delivery: file fallback ($reason) -> $path"
        return $true
    } catch {
        Write-Log "== delivery: file fallback FAILED: $($_.Exception.Message)"
        return $false
    }
}

function Send-Brief([string]$textFile, [bool]$withBrief = $true) {
    $script:OnlyToFile = $false
    $script:DeliveredInPart = $false
    $message = Get-Content -LiteralPath $textFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
    if ($null -eq $message) { $message = "" }
    $py = Resolve-Python
    $deliver = Join-Path $KitHome ".install\shared\deliver.py"
    if ($null -eq $py -or -not (Test-Path -LiteralPath $deliver)) {
        return (Invoke-FileFallback "$Test$message" "Python or deliver.py not found")
    }
    $dargs = @($deliver, "--mode", $Mode, "--text", $textFile)
    # With DELIVERY_PERSONAL / DELIVERY_WORK set, deliver.py routes each side itself.
    if ((Cfg "DELIVERY_PERSONAL" "") -eq "" -and (Cfg "DELIVERY_WORK" "") -eq "") {
        $dargs += @("--channels", $Delivery)
    }
    if ($withBrief) {
        $briefName = switch ($Mode) {
            "morning"  { "$Today.md" }      # morning and open share the day's brief
            "open"     { "$Today.md" }
            "weekly"   { "weekly-$Today.md" }
            "worklist" { "worklist-$Today.md" }
            default    { "" }               # journal, eod, and runs of your own send the text alone
        }
        if ($briefName -ne "") {
            $briefPath = Join-Path $KitHome "briefs\$briefName"
            if (Test-Path -LiteralPath $briefPath) { $dargs += @("--brief", $briefPath) }
        }
    }
    if ($Test -ne "") { $dargs += "--test" }
    $receipt = Join-Path $LogDir "delivery-$Mode.json"   # what went where, by side: this delivery's own
    if ($withBrief) {
        Remove-Item -LiteralPath $receipt -Force -ErrorAction SilentlyContinue
        $dargs += @("--receipt", $receipt)
        # The delivery job (1.8.41): each side's text frozen before anything goes, kept until every side went, so a
        # resend from any door sends exactly what this run wrote (deliver.py removes it once nothing is left).
        $dargs += @("--job", (Join-Path $KitHome "briefs\unsent-$Mode.job.json"))
    }
    & $py.Exe @($py.Args + $dargs) 2>&1 | ForEach-Object { Write-Log "   $_" }
    if ($LASTEXITCODE -eq 0) { return $true }
    if ($LASTEXITCODE -eq 3) {
        # One side went and another didn't (1.8.26), or a side may have gone and needs checking (1.8.41): no file
        # fallback for the whole text; the caller keeps what didn't go for kit-replay --resend (in its delivery job),
        # and the run counts as done so what went never goes twice.
        $script:DeliveredInPart = $true
        return $false
    }
    Write-Log "== delivery: deliver.py found no working channel (exit $LASTEXITCODE)"
    return (Invoke-FileFallback "$Test$message" "channels '$Delivery' unavailable")
}

# A notice that's sent once: done when it went, and when it may have (deliver.py's exit 3), so the next skipped run doesn't
# send it again (1.9.12). One that didn't go is tried again.
function Send-NoticeOnce([string]$textFile) { return ((Send-Brief $textFile $false) -or $script:DeliveredInPart) }

# A notice that a run failed or was skipped: the log says it was sent only when it was (1.10.2). One that didn't go, or went only to a file, is
# kept with the time it's from, and the next run that gets its own text out tries it again (Send-Kept), as in run.sh.
function Send-Notice([string]$textFile, [string]$what) {
    $went = Send-Brief $textFile $false
    if ($script:DeliveredInPart) { Write-Log "== sent $what notice, in part, or a side needs checking"; return $true }
    if ($went -and -not $script:OnlyToFile) { Write-Log "== sent $what notice"; return $true }
    $said = if ($what -eq "failure") { "== delivery failed: the failure notice couldn't be sent" } else { "== $what notice couldn't be sent" }
    if ($script:OnlyToFile) { $said += ", and is only in a file" }
    if ($Test -eq "") {
        try {
            $words = "$(Get-Content -LiteralPath $textFile -Raw -Encoding UTF8 -ErrorAction Stop)".Trim()
            Set-Content -LiteralPath (Join-Path $LogDir "unsent-notice-$Mode.txt") -Encoding UTF8 -ErrorAction Stop `
                -Value "From $(Get-Date -Format 'ddd dd-MMM HH:mm'), when it couldn't be sent: $words"
            $said += "; it's kept, and the next run that sends its text tries it again"
        } catch { }
    }
    Write-Log $said
    return $false
}
function Send-Kept {
    if ($Test -ne "") { return }
    foreach ($f in @(Get-ChildItem -LiteralPath $LogDir -Filter "unsent-notice-*.txt" -File -ErrorAction SilentlyContinue)) {
        $try = "$($f.FullName).trying"
        try { Move-Item -LiteralPath $f.FullName -Destination $try -Force -ErrorAction Stop } catch { continue }   # taken first, so two runs don't both send it
        $went = Send-Brief $try $false
        if ($script:DeliveredInPart -or ($went -and -not $script:OnlyToFile)) {
            Write-Log "== an earlier notice went now ($($f.Name))"
            Remove-Item -LiteralPath $try -Force -ErrorAction SilentlyContinue
        } elseif (Test-Path -LiteralPath $f.FullName) { Remove-Item -LiteralPath $try -Force -ErrorAction SilentlyContinue }   # a newer one came meanwhile
        else { Move-Item -LiteralPath $try -Destination $f.FullName -Force -ErrorAction SilentlyContinue }
    }
}

# A text that didn't go is kept for kit-replay --resend with its work and personal versions beside it (1.8.10:
# briefs\unsent-MODE-work.txt and -personal.txt), so a resend gives each side its own text, as the run would have:
# deliver.py finds them next to briefs\unsent-MODE.txt. A text that went clears all three.
function Save-Unsent([string]$textFile) {
    Copy-Item -LiteralPath $textFile -Destination (Join-Path $KitHome "briefs\unsent-$Mode.txt") -Force -ErrorAction SilentlyContinue
    foreach ($side in @("work", "personal")) {
        $src = $textFile -replace '\.txt$', "-$side.txt"
        $dest = Join-Path $KitHome "briefs\unsent-$Mode-$side.txt"
        if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination $dest -Force -ErrorAction SilentlyContinue }
        else { Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue }
    }
    # The receipt goes with it (1.8.26): which side went, so kit-replay --resend sends only the one that didn't.
    $receipt = Join-Path $LogDir "delivery-$Mode.json"
    $keptReceipt = Join-Path $KitHome "briefs\unsent-$Mode.receipt.json"
    if (Test-Path -LiteralPath $receipt) { Copy-Item -LiteralPath $receipt -Destination $keptReceipt -Force -ErrorAction SilentlyContinue }
    else { Remove-Item -LiteralPath $keptReceipt -Force -ErrorAction SilentlyContinue }
    # Delivered in part: the run is done, so the side that went never goes twice.
    if ($script:DeliveredInPart -and $Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
}

function Clear-Unsent {
    # deliver.py removes the job itself once every side went (1.8.44).
    foreach ($name in @("unsent-$Mode.txt", "unsent-$Mode-work.txt", "unsent-$Mode-personal.txt", "unsent-$Mode.receipt.json")) {
        Remove-Item -LiteralPath (Join-Path $KitHome "briefs\$name") -Force -ErrorAction SilentlyContinue
    }
}

# --- The run ---------------------------------------------------------------------------------
Set-Location -LiteralPath $KitHome
# Never resend an old text: a run clears its texts (and the split ones) only once it may write them (holding the run
# lock, or as the morning's degraded brief while another kind of run holds it), never before it waits for the lock,
# so a second run of the same kind can't delete the texts of the one still going (1.8.26).
function Clear-Text {
    Remove-Item -LiteralPath $Text -Force -ErrorAction SilentlyContinue
    foreach ($side in @("work", "personal")) {
        Remove-Item -LiteralPath ($Text -replace '\.txt$', "-$side.txt") -Force -ErrorAction SilentlyContinue
    }
}

# Run and cost alerts (run_alerts.py): from kit-reliability's run outcomes and kit-cost's ledger, a
# run type failing RUN_FAIL_STREAK times running (default 2) or overdue past its RUN_WINDOW_<MODE>,
# a month projected over the warning level, spend over the stop level, or (with no budget) a cost
# spike over COST_SPIKE_FACTOR x the 14-day median each get one [work] queue item for the owner and a
# red dashboard banner (briefs\alerts.json); the next success, or the month's end, clears them. It
# runs at the end of every run and before the morning and weekly model runs, is stopped after
# RUN_ALERTS_TIMEOUT seconds (default 60), never fails the run, and RUN_ALERTS="off" skips it.
function Invoke-RunAlerts([string[]]$extra = @()) {
    $script:RunAlertsResult = ""
    if ((Cfg "RUN_ALERTS" "on") -eq "off") { return }
    $raPy = Join-Path $ShareDir "run_alerts.py"
    $py = Resolve-Python
    if ($null -eq $py -or -not (Test-Path -LiteralPath $raPy)) { return }
    try {
        $limit = (CfgInt "RUN_ALERTS_TIMEOUT" 60)
        $argList = @($py.Args + @("`"$raPy`"", "--kit", "`"$KitHome`"", "--no-dashboard") + $extra)
        $errFile = Join-Path $LogDir ".run-alerts-$PID.err"
        $p = Start-Process -FilePath $py.Exe -ArgumentList $argList -NoNewWindow -PassThru `
            -RedirectStandardOutput (Join-Path $LogDir ".run-alerts-$PID.out") -RedirectStandardError $errFile
        if (-not $p.WaitForExit($limit * 1000)) {
            try { $p.Kill() } catch {}
            Write-Log "== $(Get-Date) run alerts stopped after $limit s"
            $script:RunAlertsResult = "timeout"
        } elseif ($p.ExitCode -eq 0) { $script:RunAlertsResult = "ok" } else { $script:RunAlertsResult = "failed" }
        if (Test-Path -LiteralPath $errFile) {
            Get-Content -LiteralPath $errFile -ErrorAction SilentlyContinue | ForEach-Object { Write-Log "$_" }
        }
        Remove-Item -LiteralPath $errFile, (Join-Path $LogDir ".run-alerts-$PID.out") -Force -ErrorAction SilentlyContinue
    } catch {
        Write-Log "== run alerts skipped: $($_.Exception.Message)"
    }
}

# The runner's own steps for the morning brief and the weekly review, each recording its outcome (Add-Step). A
# replay (kit-replay) reruns the same functions; it never adds to-dos (dates and renewals run without --queue).
# The health check and the audit have a limit (1.10.2): one that hung held the brief for good.
$CheckLimit = 300
if ("$env:KIT_TEST_CHECK_LIMIT" -match '^\d+$') { $CheckLimit = [int]$env:KIT_TEST_CHECK_LIMIT }
function Invoke-StepHealth {
    $spy = Resolve-Python
    $doctor = Join-Path $KitHome ".install\shared\doctor.py"
    if ($null -eq $spy -or -not (Test-Path -LiteralPath $doctor)) { return }
    $out = Join-Path $KitHome "briefs\health.txt"
    $hrc = Invoke-KitPy $doctor @("--brief") $CheckLimit $out
    if ($hrc -eq 124) {
        Set-Content -LiteralPath $out -Encoding UTF8 -Value "WARN: Health check: it gave no answer in $CheckLimit seconds and was stopped, so nothing was checked today."
        Add-Step "health" "timeout" "over $CheckLimit s"
        return
    }
    if (Test-NonEmpty $out) { Add-Step "health" "ok" } else { Add-Step "health" "failed" "doctor.py --brief wrote nothing (exit $hrc)" }
}
function Invoke-StepAudit {
    $spy = Resolve-Python
    $audit = Join-Path $KitHome ".install\shared\bin\kit-audit"
    if ($null -eq $spy -or -not (Test-Path -LiteralPath $audit)) { return }
    $am = if ($RecMode -eq "weekly") { "--weekly" } else { "--daily" }
    $auditOut = Join-Path $LogDir ".audit-$PID.out"      # what it prints isn't kept: it writes briefs\audit.txt itself
    $arc = Invoke-KitPy $audit @($am) $CheckLimit $auditOut
    Remove-Item -LiteralPath $auditOut -Force -ErrorAction SilentlyContinue
    if ($arc -eq 124) {
        Add-Content -LiteralPath (Join-Path $KitHome "briefs\health.txt") -Encoding UTF8 -Value "WARN: Audit: kit-audit $am gave no answer in $CheckLimit seconds and was stopped; briefs\audit.txt is from an earlier run."
        Add-Step "audit" "timeout" "over $CheckLimit s"
    }
    elseif ($arc -eq 0) { Add-Step "audit" "ok" } else { Add-Step "audit" "failed" "kit-audit $am exit $arc" }
}
function Invoke-StepConnectors {
    $connHealth = Join-Path $ShareDir "connector_health.py"
    if (-not (Test-Path -LiteralPath $connHealth)) { return }
    $connOut = Join-Path $KitHome "briefs\connectors.txt"
    $script:ConnectLine = ""
    $crc = 1
    try {
        Remove-Item -LiteralPath $connOut -Force -ErrorAction SilentlyContinue
        $connPy = Resolve-Python
        if ($null -ne $connPy) {
            & $connPy.Exe @($connPy.Args + @($connHealth, "--timeout", (Cfg "CONNECTOR_CHECK_TIMEOUT" "120"),
                "--streak", (Cfg "CONNECTOR_FAIL_STREAK" "2"), "--kit", $KitHome, "--out", $connOut)) *> $null
            $crc = $LASTEXITCODE
        }
        if (Test-Path -LiteralPath $connOut) {
            $script:ConnectLine = ((Get-Content -LiteralPath $connOut -TotalCount 1) -join "").Trim()
        }
    } catch {
        $script:ConnectLine = ""
    }
    if ($script:ConnectLine -ne "") { Write-Log "== $(Get-Date) $($script:ConnectLine)"; Add-Step "connectors" "ok" $script:ConnectLine }
    elseif ("$crc" -eq "0") { Add-Step "connectors" "ok" "none to check" }      # (1.9.2: it said failed)
    else { Add-Step "connectors" "failed" "no result (exit $crc)" }
}
function Invoke-StepAlerts {
    $alertsOut = Join-Path $KitHome "briefs\alerts.txt"
    Remove-Item -LiteralPath $alertsOut -Force -ErrorAction SilentlyContinue
    Invoke-RunAlerts @("--out", "`"$alertsOut`"")
    switch ($script:RunAlertsResult) {
        "ok"      { Add-Step "alerts" "ok" }
        "timeout" { Add-Step "alerts" "timeout" "over $(Cfg 'RUN_ALERTS_TIMEOUT' '60') s" }
        "failed"  { Add-Step "alerts" "failed" "run_alerts.py failed" }
    }
    $script:AlertLines = ""
    if (Test-Path -LiteralPath $alertsOut) {
        $script:AlertLines = ((Get-Content -LiteralPath $alertsOut -Encoding UTF8 -ErrorAction SilentlyContinue) -join "`n").Trim()
    }
}
function Invoke-StepDates([string[]]$flag = @()) {
    $flag = @($flag | Where-Object { "$_" -ne "" })   # an empty list can arrive as one empty string
    $kd = Join-Path $KitHome ".install\shared\bin\kit-dates"
    if (-not ((Test-Path -LiteralPath (Join-Path $KitHome "dates.json")) -and (Test-Path -LiteralPath $kd))) { return }
    $drc = Invoke-KitPy $kd (@("brief") + $flag) 300 (Join-Path $KitHome "briefs\dates.txt")
    if ($drc -eq 0) { Add-Step "dates" "ok" } else { Add-Step "dates" "failed" "kit-dates brief failed" }
}
function Invoke-StepRenewals([string[]]$flag = @()) {
    $flag = @($flag | Where-Object { "$_" -ne "" })   # an empty list can arrive as one empty string
    $ke = Join-Path $KitHome ".install\shared\bin\kit-expiry"
    if (-not ((Test-Path -LiteralPath (Join-Path $KitHome "expiry.json")) -and (Test-Path -LiteralPath $ke))) { return }
    $erc = Invoke-KitPy $ke (@("brief") + $flag) 300 (Join-Path $KitHome "briefs\renewals.txt")
    if ($erc -eq 0) { Add-Step "renewals" "ok" } else { Add-Step "renewals" "failed" "kit-expiry brief failed" }
}
# The dashboard, rebuilt. That it couldn't be, and what it has to say, goes in the log (1.10.2).
function Update-Dashboard {
    $dashboard = Join-Path $KitHome ".install\shared\dashboard.py"
    $py = Resolve-Python
    if ($null -eq $py -or -not (Test-Path -LiteralPath $dashboard)) { return }
    $null = @(& $py.Exe @($py.Args + @($dashboard)) 2>&1 | Out-Said)
    if ($LASTEXITCODE -ne 0) { Write-Log "== $(Get-Date) the dashboard couldn't be rebuilt (exit $LASTEXITCODE), so the page is an older one" }
}
function Save-History {
    # Save the day's changes to Kit's private local history (never pushed), then refresh the dashboard.
    if (Test-Path -LiteralPath (Join-Path $KitHome ".git")) {
        try {
            $why = @(& git -C $KitHome add -A 2>&1)
            $grc = $LASTEXITCODE
            $msg = if ($Mode -eq "replay") { "auto: replay of the $RR run $RD" } else { "auto: $Mode run $Today" }
            if ($grc -eq 0) {
                & git -C $KitHome diff --cached --quiet 2>&1 | Out-Null
                if ($LASTEXITCODE -ne 0) { $why = @(& git -C $KitHome commit -qm $msg 2>&1); $grc = $LASTEXITCODE }
            }
            if ($grc -ne 0) { Write-Log "== $(Get-Date) the day's changes weren't saved to Kit's history: $(($why -join ' ').Trim())" }
        } catch { Write-Log "== git auto-commit skipped: $($_.Exception.Message)" }
    }
    Update-Dashboard
}

function Get-OwnSent([int]$code) {
    $where = "briefs\unsent-$Mode.txt"
    if ($code -eq 0) { return @{ done = "yes"; keep = "no"; say = "delivered"; step = "delivered"; detail = "" } }
    if ($code -eq 3) {
        return @{ done = "yes"; keep = "yes"; step = "failed"; detail = "delivered in part; the side that didn't go is kept in $where"
                  say = "delivered in part, or a side needs checking; what didn't go is kept for kit-replay --resend" }
    }
    return @{ done = "no"; keep = "yes"; say = "delivery failed"; step = "failed"; detail = "kept in $where" }
}
# Send the run's text and act on what the sender's answer means (kit_runner.py sent), for a run with a model and for the wrap without one.
function Send-Judged {
    $code = if (Send-Brief $Text) { 0 } elseif ($script:DeliveredInPart) { 3 } else { 1 }
    $a = Get-Decision "sent" @("--mode=$Mode", "--code=$code", "--platform=windows")
    if ($null -ne $a -and "$($a["done"])$($a["keep"])" -cne $(switch ($code) { 0 { "yesno" } 3 { "yesyes" } default { "noyes" } })) {
        Set-OwnRules "sent" "an answer that can't be true"; $a = $null     # a text that didn't go is never thrown away, and one that went never goes again
    }
    if ($null -eq $a) { $a = Get-OwnSent $code }
    if ($a["keep"] -eq "yes") { Save-Unsent $Text } else { Clear-Unsent }
    return $a
}

# End-of-day wrap: kit-wrap writes it from Kit's files with no model call (what got done today, what
# moves to the next working day, and that day's first meeting and what it needs), so the budget guard,
# the connection check, and the run lock don't apply. EOD_MODEL="on" runs prompt-eod.md with Claude
# instead, as before.
$kitWrap = Join-Path $KitHome ".install\shared\bin\kit-wrap"
if ($Mode -eq "eod" -and (Cfg "EOD_MODEL" "off") -ne "on" -and (Test-Path -LiteralPath $kitWrap)) {
    Write-Log "== $(Get-Date) start eod (kit-wrap, no model) $Test"
    Clear-Text
    $rc = Invoke-KitPy $kitWrap @("--write") ((CfgInt "RUN_TIMEOUT_EOD" 300))
    if ($rc -eq 0 -and (Test-NonEmpty $Text)) {
        $a = Send-Judged
        $sentAll = -not $script:OnlyToFile
        if ($a["done"] -eq "yes" -and $Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
        Write-Log "== $($a["say"])"
        if ($a["step"] -eq "delivered" -and $sentAll) { Send-Kept }
    } else {
        if ($rc -eq 0) { $rc = 1 }
        $failFile = Join-Path $LogDir "failure-$Mode.txt"
        Set-Content -LiteralPath $failFile -Encoding UTF8 -Value "Kit's end-of-day wrap didn't finish (rc=$rc). Log: $Log"
        $null = Send-Notice $failFile "failure"
    }
    Write-Log "== $(Get-Date) end eod rc=$rc"
    Invoke-RunAlerts
    Save-History
    exit 0
}

# Budget guard (kit-cost): at the stop level only the essential runs go ahead; the others skip, with
# one notice a day. Without a budget, or without kit-cost, every run goes ahead.
$CostLevel = "ok"; $CostPct = ""
$BudgetDo = "run"; $BudgetSay = ""; $BudgetWhy = ""; $BudgetDegrade = ""
$kitCost = Join-Path $KitHome ".install\shared\bin\kit-cost"
$pyc = Resolve-Python
if ($null -ne $pyc -and (Test-Path -LiteralPath $kitCost)) {
    $costOut = @(& $pyc.Exe @($pyc.Args + @($kitCost, "check", "--mode", $Mode)) 2>$null)      # all of it, or its exit code is never known (1.10)
    $costRc = $LASTEXITCODE
    $costLine = "$($costOut | Select-Object -First 1)"
    $costSaid = "$(($costLine -split ' ')[0])"
    $costKnown = $costSaid -cin @("ok", "warn", "stop")
    $ask = @("--platform=windows", "--kit=$KitHome", "--file=$ConfigFile", "--mode=$Mode", "--for=$EssMode", "--line=$costLine", "--code=$costRc")
    if ($Resend) { $ask += "--resend" }
    $Answer = Get-Decision "budget" $ask
    if ($null -ne $Answer) {
        # An answer that can be true: only the stop level skips a run or takes the model from it, and a skip says why.
        $lv = "$($Answer['level'])"
        $fits = $lv -ceq $(if ($costKnown) { $costSaid } else { "ok" }) -and "$($Answer['known'])" -ceq $(if ($costKnown) { "yes" } else { "no" })
        if ($fits) {
            $fits = switch -CaseSensitive ("$($Answer['do'])") {
                "run"   { "$($Answer['degrade'])" -eq "" -or $lv -eq "stop" }
                "skip"  { $lv -eq "stop" -and -not $Resend -and "$($Answer['say'])" -ne "" -and "$($Answer['why'])" -ne "" }
                default { $false }
            }
        }
        if (-not $fits) { Set-OwnRules "budget" "it says $lv and $($Answer['do']), which can't be right"; $Answer = $null }
    }
    if ($null -ne $Answer) {
        $CostLevel = $Answer["level"]; $CostPct = "$($Answer['pct'])"
        $BudgetDo = $Answer["do"]; $BudgetSay = "$($Answer['say'])"; $BudgetWhy = "$($Answer['why'])"; $BudgetDegrade = "$($Answer['degrade'])"
    } else {   # 1.9.13's rules
        if ($costKnown) { $CostLevel = $costSaid }
        $parts = $costLine -split ' '
        if ($parts.Count -gt 1) { $CostPct = $parts[1].TrimEnd(';') }
        $essential = (Cfg "COST_ESSENTIAL_MODES" "morning") -split '\s+'
        if (-not $Resend -and $CostLevel -eq "stop" -and $essential -notcontains $EssMode) {
            $BudgetDo = "skip"; $BudgetWhy = "$CostPct of the monthly budget used"
            $BudgetSay = "$Mode run skipped: $BudgetWhy (stop at $(Cfg 'COST_STOP_PCT' '95')%)"
        } elseif ($EssMode -eq "morning" -and $CostLevel -eq "stop" -and (Cfg "DEGRADED_MODE" "on") -ne "off" -and
                  (Test-Path -LiteralPath (Join-Path $KitHome ".install\shared\bin\kit-degraded"))) {
            $BudgetDegrade = "$CostPct of this month's budget is used (stop at $(Cfg 'COST_STOP_PCT' '95')%)"
        }
    }
    if (-not $costKnown) {
        # 1.9.10 (review of 27-Dec-2026, No. 41): a budget check that gives no answer isn't a budget that's fine. The run goes
        # ahead, and it's logged and said once a day.
        Write-Log "== $(Get-Date) budget check: kit-cost gave no answer (exit $costRc); the $Mode run goes ahead unchecked"
        Add-Step "budget" "failed" "kit-cost gave no answer (exit $costRc)"
        $checkMark = Join-Path $LogDir "$Today.cost-check-notice"
        if ($Mode -ne "replay" -and -not (Test-Path -LiteralPath $checkMark)) {
            $checkNote = Join-Path $LogDir "cost-check-notice.txt"
            Set-Content -LiteralPath $checkNote -Encoding UTF8 -Value "Kit budget: the budget check itself failed (kit-cost gave no answer, exit $costRc), so Kit can't tell whether this month's budget is used up. Runs go ahead meanwhile. See: kit-cost"
            if (Send-NoticeOnce $checkNote) { New-Item -ItemType File -Force -Path $checkMark | Out-Null }
        }
    }
    if ($BudgetDo -eq "skip") {
        Write-Log "== $(Get-Date) $BudgetSay"
        Add-Step $SelfStep "skipped" $BudgetWhy
        $noticeMark = Join-Path $LogDir "$Today.cost-notice"
        if ($Mode -ne "replay" -and -not (Test-Path -LiteralPath $noticeMark)) {
            $notice = Join-Path $LogDir "cost-notice.txt"
            Set-Content -LiteralPath $notice -Encoding UTF8 -Value "Kit budget: $CostPct of this month's budget is used, so Kit skipped its $Mode run. The morning brief still runs. See: kit-cost"
            if (Send-NoticeOnce $notice) { New-Item -ItemType File -Force -Path $noticeMark | Out-Null }
        }
        Invoke-RunAlerts @("--only", "cost")
        exit 0
    }
}

# Usage-limit guard (kit_limits.py, USAGE_LIMIT_GUARD, default on): while Claude's usage limit holds, no
# model run can succeed, so the runs stand down (one notice per lapse) and the morning brief goes to
# kit-degraded instead. A known reset clears itself; an unknown one is tested once a day by preflight.ps1.
$kitDegraded = Join-Path $KitHome ".install\shared\bin\kit-degraded"
$DegradedOn = (Cfg "DEGRADED_MODE" "on") -ne "off"
$kitLimits = Join-Path $KitHome ".install\shared\kit_limits.py"
$LimitGuard = (Cfg "USAGE_LIMIT_GUARD" "on") -ne "off"
$LimitReason = ""
function Get-LimitWhen {
    return "$(& $pyc.Exe @($pyc.Args + @($kitLimits, 'when')) 2>$null | Select-Object -First 1)"
}
function Send-LimitNotice {
    if ($Mode -eq "replay") { return }   # kit-replay reports it in the session
    $mark = Join-Path $LogDir "usage-limit-notified"
    if (Test-Path -LiteralPath $mark) { return }
    $n = Join-Path $LogDir "usage-limit-notice.txt"
    $msg = "$(& $pyc.Exe @($pyc.Args + @($kitLimits, 'notice')) 2>$null | Select-Object -First 1)"
    if ($msg.Trim() -eq "") { return }
    Set-Content -LiteralPath $n -Encoding UTF8 -Value $msg
    if (Send-NoticeOnce $n) { Set-Content -LiteralPath $mark -Encoding ASCII -Value "$(Get-Date)" }
}
if (-not $Resend -and $LimitGuard -and $null -ne $pyc -and (Test-Path -LiteralPath $kitLimits)) {
    $limitLine = "$(& $pyc.Exe @($pyc.Args + @($kitLimits, 'check', '--mode', $Mode)) 2>$null | Select-Object -First 1)"
    if ($limitLine.StartsWith("limited")) {
        $LimitReason = "Claude usage limit reached; access returns $(Get-LimitWhen)"
        Write-Log "== $(Get-Date) ${Mode}: $LimitReason"
        Send-LimitNotice
        if ($Mode -ne "morning" -or -not $DegradedOn -or -not (Test-Path -LiteralPath $kitDegraded)) {
            Write-Log "== $(Get-Date) $Mode run skipped: usage limit (kit-cost limit)"
            Add-Step $SelfStep "skipped" $LimitReason
            Invoke-RunAlerts
            exit 0
        }
    }
}

# Degraded mode: at the stop level the morning brief is written from Kit's files, with no model call.
$DegradedReason = $LimitReason
if ($DegradedReason -eq "") { $DegradedReason = $BudgetDegrade }

# The end of every model run (and of a morning run the lock skipped): the degraded brief if no text was
# written, delivery or a failure notice, the alerts, and Kit's private history. A function, so the lock's
# skip can end the same way; what it sets stays inside it.
# A replay's end: what the model sections did, into the record of the run it replays. No delivery of any kind.
function Complete-Replay {
    $sf = Join-Path $KitHome "briefs\steps-$RD-$RR.txt"
    $still = @()
    if (Test-Path -LiteralPath $sf) {
        $still = @(Get-Content -LiteralPath $sf -Encoding UTF8 | ForEach-Object { (("$_" -split "`t")[1] + "").Trim().ToLower() })
        $spy = Resolve-Python
        if ($null -ne $spy -and (Test-Path -LiteralPath $StepsPy)) {
            & $spy.Exe @($spy.Args + @($StepsPy, "import", "--kit", $KitHome, "--mode", $RR, "--date", $RD, "--file", $sf,
                "--replay")) *> $null
        }
    }
    $addendum = "$env:KIT_REPLAY_ADDENDUM"
    foreach ($sec in @("$env:KIT_REPLAY_MODEL" -split '; ')) {
        if ($sec.Trim() -eq "" -or $still -contains $sec) { continue }
        if ($DegradedReason -ne "") { $st = "skipped"; $why = $DegradedReason }
        elseif ($TimedOut) { $st = "timeout"; $why = "the replay hit its $([int]($Timeout / 60))-minute limit" }
        elseif ($rc -ne 0) { $st = "failed"; $why = "the replay's model run failed (exit $rc)" }
        elseif ($addendum -eq "" -or -not (Test-NonEmpty $addendum)) { $st = "failed"; $why = "the replay wrote no addendum" }
        else { $st = "ok"; $why = "rewritten in briefs\$(Split-Path -Leaf $addendum)" }
        Add-Step $sec $st $why
    }
    Remove-Item -LiteralPath $Text -Force -ErrorAction SilentlyContinue   # a replay never delivers a text
    Write-Log "== $(Get-Date) replay of the $RR run of $RD finished"
    Invoke-RunAlerts
    Save-History
}
# The same rules as kit_runner.py's send and sent, for when it can't be asked (1.10.1).
function Get-OwnSend {
    $said = if (Test-Path -LiteralPath $Text) { "$(Get-Content -LiteralPath $Text -Raw -Encoding UTF8 -ErrorAction SilentlyContinue)".Trim() } else { "" }
    if ($said -cin @("MARKET CLOSED", "NO TEXT")) { return @{ do = "none"; say = "${said}: no delivery"; step = "none"; detail = $said; done = "yes" } }
    if ($said -ne "") { return @{ do = "text" } }
    $why = if ($TimedOut) { "hit its $([math]::Floor($Timeout / 60))-minute limit and stopped before writing anything. Raise $TimeoutKey in the config if it keeps happening." }
           else { "didn't finish (rc=$rc)." }
    return @{ do = "notice"; say = "sent failure notice"; step = "none"; detail = "no text, so a failure notice went instead"; done = "no"
              notice = "Kit's $Mode run $why Log: $Log" }
}
function Test-SendKnown($a) {   # an answer that can be true: a text goes only when there is one, and a notice has words
    switch ($a["do"]) {
        "text"   { return (Test-NonEmpty $Text) }
        "none"   { return ($a["detail"] -cin @("MARKET CLOSED", "NO TEXT")) }
        "notice" { return ("$($a["notice"])" -ne "" -and $a["done"] -ceq "no") }
    }
    return $false
}
function Complete-Run {
    if ($Mode -eq "replay") { Complete-Replay; return }
    if ((Test-NonEmpty $Text) -and "$(Get-Content -LiteralPath $Text -Raw -Encoding UTF8 -ErrorAction SilentlyContinue)".Trim() -eq "") {
        Remove-Item -LiteralPath $Text -Force -ErrorAction SilentlyContinue      # blank lines aren't a text (1.10.2)
    }
    # Degraded fallback: if the morning run wrote no short text (it failed, timed out, or the budget
    # stopped it), kit-degraded writes the brief and texts from Kit's files so a brief still arrives.
    $dr = ""
    if ($Mode -eq "morning" -and $DegradedOn -and (Test-Path -LiteralPath $kitDegraded)) {
        $dr = $DegradedReason
        $hasText = (Test-Path -LiteralPath $Text) -and ((Get-Item -LiteralPath $Text).Length -gt 0)
        if ($dr -eq "" -and ($TimedOut -or -not $hasText)) {
            if ($LimitReason -ne "") { $dr = $LimitReason }
            elseif ($TimedOut) { $dr = "the model run hit its $([int]($Timeout / 60))-minute limit" }
            elseif ($rc -ne 0) { $dr = "the model run failed (exit $rc)" }
            else { $dr = "the model run finished without writing the brief" }
            foreach ($f in @($Text, ($Text -replace '\.txt$', '-work.txt'), ($Text -replace '\.txt$', '-personal.txt'))) {
                Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue   # never deliver a stopped run's text
            }
        }
        if ($dr -ne "" -and $null -ne $pyc) {
            & $pyc.Exe @($pyc.Args + @($kitDegraded, "--reason", $dr)) 2>&1 | ForEach-Object { Write-Log "$_" }
            if ($LASTEXITCODE -eq 0) { $Degraded = $true; Write-Log "== degraded brief written ($dr)" }
        }
    }

    # The step record: the model run, the steps it says it couldn't finish, and (below) delivery.
    $hasTextNow = Test-NonEmpty $Text
    if ($dr -ne "") { Add-Step "model" "degraded" $dr }
    elseif ($DegradedReason -ne "") { Add-Step "model" "skipped" $DegradedReason }
    elseif ($TimedOut) { Add-Step "model" "timeout" "hit its $([int]($Timeout / 60))-minute limit" }
    elseif ($rc -ne 0) { Add-Step "model" "failed" "exit $rc" }
    elseif (-not $hasTextNow) { Add-Step "model" "failed" "finished without writing its text" }
    else { Add-Step "model" "ok" }
    $sfile = Join-Path $KitHome "briefs\steps-$Today-$Mode.txt"
    if ($Mode -in @("morning", "weekly") -and (Test-Path -LiteralPath $sfile) -and (Test-Path -LiteralPath $StepsPy)) {
        $spy = Resolve-Python
        if ($null -ne $spy) {
            & $spy.Exe @($spy.Args + @($StepsPy, "import", "--kit", $KitHome, "--mode", $Mode, "--date", $Today, "--file", $sfile)) *> $null
        }
    }
    # 1.8.29 (kit-briefprep after-model): "Not in this brief" at the brief's end, with why each missing section is
    # missing, and the audience preview (briefs\preview-MODE.md): what each place is about to get.
    $bpBrief = switch ($Mode) { "morning" { Join-Path $KitHome "briefs\$Today.md" } "weekly" { Join-Path $KitHome "briefs\weekly-$Today.md" } default { "" } }
    $kitBriefprepAfter = Join-Path $KitHome ".install\shared\bin\kit-briefprep"
    if ($bpBrief -ne "" -and (Test-NonEmpty $bpBrief) -and (Test-Path -LiteralPath $kitBriefprepAfter)) {
        [void](Invoke-KitPy $kitBriefprepAfter @("after-model", $Mode, $bpBrief) 120)
    }

    # The audio brief (AUDIO_BRIEF="on"; off by default): kit-audio-brief reads today's personal text aloud (with
    # AUDIO_BRIEF_DETAIL="named", the personal to-dos, dates, and renewals by name too) into a .wav and, outside a
    # test run, puts it in Kit Output for the phone mirror. Never work items or pastoral care. No model call.
    $kitAudio = Join-Path $KitHome ".install\shared\bin\kit-audio-brief"
    $personalText = Join-Path $KitHome "briefs\latest-text-personal.txt"
    if ($Mode -eq "morning" -and (Cfg "AUDIO_BRIEF" "off") -eq "on" -and (Test-NonEmpty $personalText) -and
        (Test-Path -LiteralPath $kitAudio)) {
        $audioArgs = @("--date", $Today)
        if (-not $Test) { $audioArgs += "--deliver" }
        $arc = Invoke-KitPy $kitAudio $audioArgs 180
        if ($arc -eq 0) { Write-Log "== audio brief made" } else { Write-Log "== audio brief skipped (exit $arc)" }
    }

    # --- What goes out, and what the sender's answer means (1.10.1; kit_runner.py send and sent, as run.sh asks) ---
    $sendArgs = @("--mode=$Mode", "--code=$rc", "--limit=$([int]$Timeout)", "--key=$TimeoutKey", "--log=$Log")
    if ($TimedOut) { $sendArgs += "--timed-out" }
    $a = Get-Decision "send" ($sendArgs + @($Text))
    if ($null -ne $a -and -not (Test-SendKnown $a)) { Set-OwnRules "send" "an answer that can't be true"; $a = $null }
    if ($null -eq $a) { $a = Get-OwnSend }
    if ($a["do"] -eq "text") {
        $a = Send-Judged
    } elseif ($a["do"] -eq "notice") {
        $failFile = Join-Path $LogDir "failure-$Mode.txt"
        $words = "$($a["notice"])"
        if ($DegradedReason -ne "") { $words = $words.Replace("rc=0", $DegradedReason) }     # why there was no model run, when that's it
        Set-Content -LiteralPath $failFile -Encoding UTF8 -Value $words
        if (-not (Send-Notice $failFile "failure")) { $a["detail"] = "no text, and the failure notice couldn't be sent" }
        $a["say"] = ""
    }
    $sentAll = -not $script:OnlyToFile
    if ($a["done"] -eq "yes" -and $Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
    if ("$($a["say"])" -ne "") { Write-Log "== $($a["say"])" }
    Add-Step "delivery" $a["step"] "$($a["detail"])"
    if ($a["step"] -eq "delivered" -and $sentAll) { Send-Kept }

    # The quiet-day state moves only with a brief that went (1.8.27): kit-quietday check saved today's state as a
    # candidate, and a run that failed or was canceled leaves the next brief comparing with the last one that went.
    $kitQuietdayDone = Join-Path $KitHome ".install\shared\bin\kit-quietday"
    if ($Mode -eq "morning" -and $Test -eq "" -and (Test-Path -LiteralPath $Done) -and
        (Cfg "QUIET_DAY" "off") -eq "on" -and (Test-Path -LiteralPath $kitQuietdayDone)) {
        [void](Invoke-KitPy $kitQuietdayDone @("promote") 60)
    }

    # Once the brief went (1.8.29; kit-briefprep delivered): its sections are remembered for the next brief's "Not in
    # this brief", and the morning's state becomes the one the next brief's changes are measured from.
    $kitBriefprepDone = Join-Path $KitHome ".install\shared\bin\kit-briefprep"
    if ($Mode -in @("morning", "weekly") -and $Test -eq "" -and (Test-Path -LiteralPath $Done) -and
        (Test-Path -LiteralPath $kitBriefprepDone)) {
        [void](Invoke-KitPy $kitBriefprepDone @("delivered", $Mode) 60)
    }

    # Two runs can end together: the alerts, the history, and the dashboard are one run's at a time, as in run.sh (1.9.13). The file is
    # held open by this process alone, so a run that dies lets it go. When the other is still at it after three minutes, this one
    # leaves them to the next run and says so.
    $endGuard = $null
    $endWait = 180
    if ("$env:KIT_TEST_END_WAIT" -match '^\d+$') { $endWait = [int]$env:KIT_TEST_END_WAIT }
    $endBy = [DateTime]::UtcNow.AddSeconds($endWait)
    while ($null -eq $endGuard) {
        try {
            $endGuard = [System.IO.File]::Open((Join-Path $LogDir ".run.end.guard"), [System.IO.FileMode]::OpenOrCreate,
                [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
        } catch {
            if ([DateTime]::UtcNow -ge $endBy) {
                Write-Log "== $(Get-Date) ${Mode}: another run was still finishing, so the alerts, the history, and the dashboard are left to the next run"
                return
            }
            Start-Sleep -Milliseconds 200
        }
    }
    try { Complete-Shared } finally { $endGuard.Dispose() }
}

function Complete-Shared {   # the parts of a run's end that every run shares; only Complete-Run calls it, holding .run.end.guard
    # Recompute the run and cost alerts with this run's outcome (the dashboard is rebuilt just below).
    Invoke-RunAlerts

    # The first run after an update (1.9.5; kit-update --first-run): parts that worked before it and fail now. Three or
    # more, and the version before is put back (UPDATE_UNDO), with a notice.
    $kitFirstRun = Join-Path $KitHome ".install\shared\bin\kit-update"
    if ($Mode -in @("morning", "weekly") -and $Test -eq "" -and (Test-Path -LiteralPath $kitFirstRun) -and
        (Test-Path -LiteralPath (Join-Path $KitHome ".install\state\first-run.json"))) {
        $firstNotice = Join-Path $LogDir "update-notice.txt"
        Remove-Item -LiteralPath $firstNotice -Force -ErrorAction SilentlyContinue
        [void](Invoke-KitPy $kitFirstRun @("--first-run", $Mode) 300)
        if (Test-NonEmpty $firstNotice) { [void](Send-Notice $firstNotice "update") }
    }

    # --- Save the day's changes to Kit's private local history, then refresh the dashboard --------
    Save-History
}

# The rest day (REST_DAY, 1.8.18; kit-restday): a weekly review that starts during it waits for it to end, before
# taking the run lock (WEEKLY_AFTER_REST, on by default; a test run doesn't wait), and every run sends what was held
# during it as one text once it's over (a Mac's Messages only; on Windows they stay listed in kit-restday list).
# Quiet hours (QUIET_HOURS, 1.8.23) hold texts the same way.
$kitRestday = Join-Path $KitHome ".install\shared\bin\kit-restday"
if (((Cfg "REST_DAY" "") -ne "" -or (Cfg "QUIET_HOURS" "") -ne "") -and (Test-Path -LiteralPath $kitRestday) -and
    $Mode -ne "replay") {
    if ($Mode -eq "weekly" -and $Test -eq "" -and (Cfg "REST_DAY" "") -ne "") {
        [void](Invoke-KitPy $kitRestday @("wait", "--max-hours", "8") 30000)
    }
    [void](Invoke-KitPy $kitRestday @("release") 120)
}

# One scheduled run at a time. The lock is taken before anything that writes the brief's shared files (the health
# check, the calendar cache, the dates and renewals, the hooks' sections), so two runs never interleave. A run that
# finds another still going waits up to RUN_LOCK_WAIT seconds (default 1800); then it's skipped and reported, never
# run alongside the other: the morning brief is written by kit-degraded with no model call, and any other run sends
# a notice and leaves no done marker, so it can be run again. A lock whose run has died, or older than
# RUN_LOCK_STALE seconds (default 10800, longer than any run, so its process id was reused), is cleared.
# Taking the lock, clearing a stale one, and releasing one happen only under a guard: .run.lock.guard held open by
# this process alone (FileShare.None) for the moment it takes to look at the lock and change it, and closed by the
# system if the process dies, so the guard can't go stale itself. Under it a run looks at the lock again before it
# clears it, so two runs clearing the same stale lock can't remove the one the other has just taken; New-Item's
# check-then-create can't let two runs both take it; and a run fills in its lock before anyone else can look. A run
# removes a lock only while it carries its own token.
# Runs that share nothing go together (1.9.3): each run going has a lock of its own, .run.lock or .run.lock.MODE, whose "shares"
# file says what it writes (shared/morning/run-shares, and .install/run-shares for your own runs), and a run waits only for one
# that shares something with it. One that isn't listed shares "all", and goes alone, as every run did before.
$LockDir = Join-Path $LogDir ".run.lock"
$Shares = @("all")
if ((Cfg "RUN_TOGETHER" "on") -ne "off") {
    foreach ($sf in @((Join-Path $KitHome ".install/run-shares"), (Join-Path $KitHome ".install/shared/morning/run-shares"))) {
        $sl = @(Get-Content -LiteralPath $sf -ErrorAction SilentlyContinue | Where-Object { $_ -match "^$([regex]::Escape($Mode)):\s*(.+)$" })
        if ($sl.Count -gt 0) { $Shares = @(($sl[0] -replace "^[^:]+:\s*", "").Trim() -split "\s+"); break }
    }
}
$LockGuard = Join-Path $LogDir ".run.lock.guard"
$LockToken = "$PID.$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()).$(Get-Random)"
$LockWait = if ($Mode -eq "replay") { 0 } else { (CfgInt "RUN_LOCK_WAIT" 1800) }
$LockStale = (CfgInt "RUN_LOCK_STALE" 10800)
$OwnLock = $false
$waited = 0
$LockReason = ""
$HolderMode = ""
function Get-LockFile([string]$name) {
    "$(Get-Content -LiteralPath (Join-Path $LockDir $name) -TotalCount 1 -ErrorAction SilentlyContinue)".Trim()
}
function Test-LockStale {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $started = 0L
    if (-not [long]::TryParse((Get-LockFile "started"), [ref]$started)) {
        try { $started = ([DateTimeOffset](Get-Item -LiteralPath $LockDir -ErrorAction Stop).LastWriteTimeUtc).ToUnixTimeSeconds() }
        catch { $started = $now }
    }
    $holder = Get-LockFile "pid"
    if ($holder -eq "") { return (($now - $started) -gt 120) }   # it died between taking the lock and writing its id
    $hp = 0
    if (-not [int]::TryParse($holder, [ref]$hp)) { return $true }
    if (-not (Get-Process -Id $hp -ErrorAction SilentlyContinue)) { return $true }   # the run that held it is gone
    $runsPy = Join-Path $KitHome ".install\shared\kit_runs.py"
    $rpy = Resolve-Python
    $ask = $null -ne $rpy -and (Test-Path -LiteralPath $runsPy)
    if (($now - $started) -gt $LockStale) {      # old by the clock, which may have been put forward (1.10): kept while the run itself is plainly going
        if ($ask) { try { & $rpy.Exe @($rpy.Args + @($runsPy, "held", $LockDir)) 2>$null | Out-Null; if ($LASTEXITCODE -eq 0) { return $false } } catch { } }
        return $true
    }
    # Its number is another program's now (1.9.7): one that started after the run took the lock, by kit_runs' count, which
    # kit-tasks and the missed-run check use too. Any doubt, or no python, and the lock stays.
    if ($ask) {
        try { & $rpy.Exe @($rpy.Args + @($runsPy, "reused", $LockDir)) 2>$null | Out-Null; if ($LASTEXITCODE -eq 0) { return $true } } catch { }
    }
    return $false
}
function Invoke-LockGuarded([scriptblock]$Body) {
    # 0 when $Body returns true, 1 when it returns false, 3 when the guard couldn't be had in 30 seconds.
    $deadline = [DateTime]::UtcNow.AddSeconds(30)
    $guard = $null
    while ($null -eq $guard) {
        try {
            $guard = [System.IO.File]::Open($LockGuard, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite,
                [System.IO.FileShare]::None)
        } catch {
            if ([DateTime]::UtcNow -ge $deadline) { return 3 }
            Start-Sleep -Milliseconds 200
        }
    }
    try { if (& $Body) { return 0 } else { return 1 } } finally { $guard.Dispose() }
}
function Test-LockShared {   # does the lock at $LockDir share anything with this run?
    if ((Get-LockFile "mode") -eq $Mode) { return $true }
    $theirs = @((Get-LockFile "shares") -split "\s+" | Where-Object { $_ })
    if ($theirs.Count -eq 0 -or $theirs -contains "all" -or $Shares -contains "all") { return $true }
    return @($Shares | Where-Object { $theirs -contains $_ }).Count -gt 0
}
$script:Nothing = ""
function Test-LockKnown($a) {   # an answer that can be true: names of locks and nothing else, since what it says to clear is removed
    if ($a["do"] -cnotin @("take", "wait", "nothing") -or "$($a["shares"])" -eq "" -or $a["lock"] -cnotmatch '^\.run\.lock(\.[A-Za-z0-9_-]+)?$') { return $false }
    foreach ($d in @("$($a["clear"])" -split "\s+" | Where-Object { $_ })) {
        if ($d -cnotmatch '^\.run\.lock(\.[A-Za-z0-9_-]+)?$' -or -not (Test-Path -LiteralPath (Join-Path $LogDir $d) -PathType Container)) { return $false }
    }
    return ($a["do"] -cne "wait" -or (Test-Path -LiteralPath (Join-Path $LogDir $a["lock"]) -PathType Container))
}
function Enter-RunLock {   # under the guard: take a lock if no run going shares anything with this one (kit_runner.py lock, 1.10.1)
    $ask = @("--platform=windows", "--kit=$KitHome", "--file=$ConfigFile", "--mode=$Mode", "--now=$(Get-Date -Format 'yyyy-MM-ddTHH:mm:ss')",
             "--limit=$LockStale", "--pid=$PID")
    if ($Test -ne "") { $ask += "--test" }
    $a = Get-Decision "lock" $ask
    if ($null -ne $a) {
        if (Test-LockKnown $a) {
            foreach ($d in @("$($a["clear"])" -split "\s+" | Where-Object { $_ })) {
                $gone = Join-Path $LogDir $d
                Remove-Item -LiteralPath $gone -Recurse -Force -ErrorAction SilentlyContinue
                if (Test-Path -LiteralPath $gone) { return $false }
            }
            $script:LockDir = Join-Path $LogDir $a["lock"]
            $script:Shares = @("$($a["shares"])" -split "\s+")
            if ($a["do"] -ceq "wait") { return $false }
            if ($a["do"] -ceq "nothing") { $script:Nothing = $a["say"]; return $true }
            return (Write-RunLock)
        }
        Set-OwnRules "lock" "a lock it doesn't know"
    }
    return (Enter-OwnLock)
}
function Enter-OwnLock {   # 1.10.0's rules
    $first = Join-Path $LogDir ".run.lock"
    $mine = $first
    foreach ($d in @(Get-ChildItem -LiteralPath $LogDir -Directory -Force -Filter ".run.lock*" -ErrorAction SilentlyContinue)) {
        $script:LockDir = $d.FullName
        if (Test-LockStale) {
            Remove-Item -LiteralPath $d.FullName -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $d.FullName) { return $false }
            continue
        }
        if (Test-LockShared) { return $false }     # LockDir is the one in the way, so what's said names it
        if ($d.Name -eq ".run.lock") { $mine = "$first.$Mode" }
    }
    $script:LockDir = $mine
    return (Write-RunLock)
}
function Write-RunLock {   # filled in before the guard is let go
    try { $null = New-Item -ItemType Directory -Path $LockDir -ErrorAction Stop } catch { return $false }
    try {      # a lock with no number or token in it would be cleared under this run, or never let go (1.10)
        Set-Content -LiteralPath (Join-Path $LockDir "shares") -Value ($Shares -join " ") -Encoding ASCII -ErrorAction Stop
        Set-Content -LiteralPath (Join-Path $LockDir "token") -Value $LockToken -Encoding ASCII -ErrorAction Stop
        Set-Content -LiteralPath (Join-Path $LockDir "pid") -Value $PID -Encoding ASCII -ErrorAction Stop
        Set-Content -LiteralPath (Join-Path $LockDir "mode") -Value $Mode -Encoding ASCII -ErrorAction Stop
        Set-Content -LiteralPath (Join-Path $LockDir "started") -Value ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -Encoding ASCII -ErrorAction Stop
        Set-Content -LiteralPath (Join-Path $LockDir "run") -Value $env:KIT_RUN_ID -Encoding ASCII -ErrorAction Stop
    } catch {
        Remove-Item -LiteralPath $LockDir -Recurse -Force -ErrorAction SilentlyContinue
        return $false
    }
    return $true
}
function Exit-RunLock {   # under the guard: remove the lock only while it's this run's
    if ((Get-LockFile "token") -eq $LockToken) { Remove-Item -LiteralPath $LockDir -Recurse -Force -ErrorAction SilentlyContinue }
    return $true
}
$got = 1
while ($true) {
    $got = Invoke-LockGuarded { Enter-RunLock }
    if ($got -eq 0 -and $script:Nothing -ne "") { Write-Log "== $(Get-Date) ${Mode}: $script:Nothing"; exit 0 }
    if ($got -eq 0) { $OwnLock = $true; break }
    $HolderMode = Get-LockFile "mode"
    if ($HolderMode -eq "") { $HolderMode = "unknown" }
    if ($waited -ge $LockWait) {
        $wtxt = if ($waited -ge 120) { "$([math]::Floor($waited / 60)) minutes" } else { "$waited seconds" }
        if ($got -eq 3) { $LockReason = "its lock couldn't be checked for $wtxt (logs/.run.lock.guard was held)" }
        else { $LockReason = "another run ($HolderMode) was still going after $wtxt" }
        break
    }
    if ($waited -eq 0) {
        if ($got -eq 3) { Write-Log "== $(Get-Date) ${Mode}: waiting: the lock guard (logs/.run.lock.guard) is held" }
        else { Write-Log "== $(Get-Date) ${Mode}: waiting for another run ($HolderMode) to finish" }
    }
    Start-Sleep -Seconds 15
    $waited += 15
}
if ($OwnLock) {
    # Enter-RunLock filled in the lock (token, process id, mode, start) under the guard. While this run waited,
    # another of its kind may have finished: then there's nothing to do, and its texts stay.
    if ($Test -eq "" -and $Mode -ne "replay" -and (Test-Path -LiteralPath $Done)) {
        Write-Log "== $(Get-Date) ${Mode}: another $Mode run finished while this one waited for the lock; nothing to do"
        $null = Invoke-LockGuarded { Exit-RunLock }
        exit 0
    }
    Clear-Text
} elseif ($Mode -eq "replay") {
    Write-Log "== $(Get-Date) replay skipped: $LockReason (Kit never runs two at once)"
    Add-Step "replay" "skipped" $LockReason
    exit 0
} elseif ($Mode -eq "morning" -and $HolderMode -ne "morning" -and $DegradedOn -and (Test-Path -LiteralPath $kitDegraded)) {
    # The other run's lock is left alone. The brief still comes, from Kit's files.
    if ($Test -eq "" -and (Test-Path -LiteralPath $Done)) {
        Write-Log "== $(Get-Date) ${Mode}: another $Mode run finished while this one waited; nothing to do"
        exit 0
    }
    Clear-Text
    Write-Log "== $(Get-Date) start $Mode $Test"
    Write-Log "== $(Get-Date) ${Mode}: $LockReason; it never runs alongside another"
    $DegradedReason = $LockReason; $rc = 0; $TimedOut = $false; $Timeout = 0; $TimeoutKey = "RUN_TIMEOUT"
    Write-Log "== $(Get-Date) ${Mode}: no model run ($DegradedReason); writing a degraded brief"
    Write-Log "== $(Get-Date) end $Mode rc=$rc"
    Complete-Run
    exit 0
} else {
    Write-Log "== $(Get-Date) $Mode run skipped: $LockReason (Kit never runs two at once)"
    Add-Step "model" "skipped" $LockReason
    $skipFile = Join-Path $LogDir "skipped-$Mode.txt"
    Set-Content -LiteralPath $skipFile -Encoding UTF8 -Value "Kit · Skipped: the $Mode run didn't start because $LockReason, and Kit never runs two at once. Log: $Log"
    $null = Send-Notice $skipFile "skip"
    Invoke-RunAlerts
    exit 0
}
# From here on the lock is this run's; the finally at the end releases it.
$Ending = $false; $rc = 0; $TimedOut = $false; $Degraded = $false; $Timeout = 0; $TimeoutKey = "RUN_TIMEOUT"
try {
# kit-replay --resend: redo only the delivery of a run whose delivery failed, from the text it kept
# (briefs\unsent-RUN.txt, with its work and personal versions beside it), through deliver.py (with the file
# fallback) as a run does. No model call, no other step; deliver.py never sends mail. The record gets the result; a
# text that went moves to briefs\resent-RUN-DATE.txt (its versions to resent-RUN-DATE-work.txt and -personal.txt).
if ($Resend) {
    $u = Join-Path $KitHome "briefs\unsent-$RR.txt"
    $rb = Join-Path $KitHome $(if ($RR -eq "weekly") { "briefs\weekly-$RD.md" } else { "briefs\$RD.md" })
    Write-Log "== $(Get-Date) resend of the $RR run of $RD"
    $kept = (Test-Path -LiteralPath $u) -and (Get-Item -LiteralPath $u).Length -gt 0
    if (-not $kept -and -not (Test-Path -LiteralPath (Join-Path $KitHome "briefs\unsent-$RR.job.json"))) {   # (the job alone is enough, 1.8.44)
        Add-Step "delivery" "failed" "resend: no saved text in briefs\unsent-$RR.txt"
    } else {
        $ok = $false
        $part = $false
        $check = $false
        $py = Resolve-Python
        $deliver = Join-Path $KitHome ".install\shared\deliver.py"
        $keptJob = Join-Path $KitHome "briefs\unsent-$RR.job.json"
        if ($null -ne $py -and (Test-Path -LiteralPath $deliver)) {
            if (Test-Path -LiteralPath $keptJob) {
                # The run's delivery job (1.8.41): its frozen texts, to the sides that never went, through the
                # channels configured now: the same deliver.py --resend as every other door.
                $dargs = @($deliver, "--mode", $RR, "--resend", $keptJob, "--keep-sent", (Join-Path $KitHome "briefs\resent-$RR-$RD"))
                if ("$env:KIT_REPLAY_UNCERTAIN" -eq "1") { $dargs += "--include-uncertain" }
            } else {
                $dargs = @($deliver, "--mode", $RR, "--text", $u)
                if ((Cfg "DELIVERY_PERSONAL" "") -eq "" -and (Cfg "DELIVERY_WORK" "") -eq "") { $dargs += @("--channels", $Delivery) }
                if (Test-Path -LiteralPath $rb) { $dargs += @("--brief", $rb) }
                # Only the side that didn't go, when the run kept a receipt (1.8.26); the one that went never goes twice.
                $keptReceipt = Join-Path $KitHome "briefs\unsent-$RR.receipt.json"
                if (Test-Path -LiteralPath $keptReceipt) { $dargs += @("--only-failed", $keptReceipt) }
            }
            & $py.Exe @($py.Args + $dargs) 2>&1 | ForEach-Object { Write-Log "   $_" }
            $ok = ($LASTEXITCODE -eq 0)
            $part = ($LASTEXITCODE -eq 3)
            $check = ($LASTEXITCODE -eq 4)
        }
        if (-not $ok -and -not $part -and -not $check -and -not (Test-Path -LiteralPath $keptJob)) {
            $message = Get-Content -LiteralPath $u -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
            $ok = Invoke-FileFallback "$message" "resend: channels '$Delivery' unavailable"
        }
        if ($ok) {
            # The texts first, then the record of which side went (1.10): one that can't be moved keeps its record, and is said.
            $stuck = @()
            foreach ($side in @("", "-work", "-personal")) {
                $su = Join-Path $KitHome "briefs\unsent-$RR$side.txt"
                if (Test-Path -LiteralPath $su) {
                    Move-Item -LiteralPath $su -Destination (Join-Path $KitHome "briefs\resent-$RR-$RD$side.txt") -Force -ErrorAction SilentlyContinue
                    if (Test-Path -LiteralPath $su) { $stuck += "unsent-$RR$side.txt" }
                }
            }
            if ($stuck.Count -gt 0) { Write-Log "== resent, but still in briefs: $($stuck -join ', ') (open in another program?). It went: delete it, or it can be sent again" }
            else {
                Remove-Item -LiteralPath (Join-Path $KitHome "briefs\unsent-$RR.receipt.json") -Force -ErrorAction SilentlyContinue
                Remove-Item -LiteralPath $keptJob -Force -ErrorAction SilentlyContinue
            }
            Add-Step "delivery" "delivered" "resent by kit-replay"
            Write-Log "== resent"
        } elseif ($part) {
            # One side went this time (1.8.40): deliver.py marked it in the job (or the kept receipt) before it
            # returned, so the next resend sends only what's still waiting, and what went never goes twice.
            Add-Step "delivery" "failed" "resent in part; the rest is still waiting in briefs\unsent-$RR.txt"
            Write-Log "== resent in part"
        } elseif ($check) {
            Add-Step "delivery" "failed" "nothing resent: what's left needs checking (it may have gone); kit-unsent confirm $RR if it arrived"
            Write-Log "== nothing resent: needs checking"
        } else {
            Add-Step "delivery" "failed" "resend failed; the text is still in briefs\unsent-$RR.txt"
            Write-Log "== resend failed"
        }
    }
    Update-Dashboard
    exit 0
}
# The runner's own steps before the model, each a function here, in the order kit_runner.py first gives both runners (1.10.1): the calendar's
# copy, the health check, the audit, the connectors, the alerts, the dates and renewals, your hooks, and Kit's own sections.
function Invoke-FirstCalendar {
    $py = Resolve-Python
    # Calendar cache (CALENDAR_CACHE, default on): keep a copy of the calendar while it answers, so
    # kit-degraded still has one (labelled "may be stale") when Outlook doesn't. kit-calcache stops the
    # calendar command after CALENDAR_CACHE_TIMEOUT seconds (90) and never fails the run. There's no
    # Outlook check or restart on Windows (kit-outlook is macOS only).
    $calcache = Join-Path $KitHome ".install\shared\bin\kit-calcache"
    if ($null -ne $py -and (Test-Path -LiteralPath $calcache)) {
        try {
            & $py.Exe @($py.Args + @($calcache, "save")) 2>&1 | ForEach-Object { Write-Log "$_" }
        } catch {
            Write-Log "== calendar cache not saved: $_"
        }
    }
}
function Invoke-FirstHooks {
    # Hooks: each file in .install\brief.d\ is run with the mode and up to 60 seconds; what it prints
    # becomes briefs\extra-<file name>.txt. Windows has no executable bit, so the kind of file decides
    # how it runs: .ps1 with PowerShell, .py with Python, .cmd, .bat, and .exe as they are.
    $hookDir = Join-Path $KitHome ".install\brief.d"
    if (Test-Path -LiteralPath $hookDir) {
        $psHost = [System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
        # What each hook did goes to briefs\sections-MODE.tsv (1.8.29), so the brief can say why a section is missing.
        # kit-hooks (1.8.42) runs them and times each one, so a hook that keeps running over can run on its own while
        # the brief keeps its last good result; the loop below is the same run without it.
        $secTsv = Join-Path $briefsDir "sections-$Mode.tsv"
        Set-Content -LiteralPath $secTsv -Value "" -NoNewline -Encoding UTF8
        $kitHooks = Join-Path $binDir "kit-hooks"
        $hooksDone = $false
        if (Test-Path -LiteralPath $kitHooks) {
            $hookArgs = @("run", $Mode, "--by-kind", "--ps-host", $psHost)
            if ($Test -ne "") { $hookArgs += "--test" }
            if ((Invoke-KitPy $kitHooks $hookArgs 3600) -eq 0) { $hooksDone = $true }
            else {
                Write-Log "== $(Get-Date) kit-hooks didn't finish; the hooks run without it"
                Set-Content -LiteralPath $secTsv -Value "" -NoNewline -Encoding UTF8
            }
        }
        $hookFiles = if ($hooksDone) { @() } else { @(Get-ChildItem -LiteralPath $hookDir -File -ErrorAction SilentlyContinue | Sort-Object Name) }
        foreach ($hook in $hookFiles) {
            $out = Join-Path $briefsDir "extra-$($hook.Name).txt"
            $hrc = switch ($hook.Extension.ToLower()) {
                ".ps1"  { Invoke-Timed $psHost @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $hook.FullName, $Mode) 60 $out }
                ".py"   { Invoke-KitPy $hook.FullName @($Mode) 60 $out }
                { $_ -in @(".cmd", ".bat", ".exe") } { Invoke-Timed $hook.FullName @($Mode) 60 $out }
                default { $null }
            }
            if ($null -eq $hrc) { Add-Content -LiteralPath $secTsv -Value "$($hook.Name)`toff`t" -Encoding UTF8; continue }
            if ($hrc -eq 124) { $st = "timeout`t" }
            elseif ($hrc -ne 0) { $st = "failed`texit $hrc" }
            elseif (-not (Test-NonEmpty $out)) { $st = "empty`t" }
            else { $st = "ok`t" }
            Add-Content -LiteralPath $secTsv -Value "$($hook.Name)`t$st" -Encoding UTF8
            if ($hrc -ne 0 -or -not (Test-NonEmpty $out)) { Remove-Item -LiteralPath $out -Force -ErrorAction SilentlyContinue }
        }
    }
}
function Invoke-FirstSections {
    # Kit's own sections after your hooks: connectors that lapsed, home upkeep, reviews not ready, decisions due a look
    # back, new tools held, and the rest, each on by its own setting. One table for the Mac and Windows since 1.9.0
    # (shared\kit_producers.py; kit-settings desks lists it). No model call. Each has its own time limit, and one that
    # fails is logged and left out.
    $kitParts = Join-Path $binDir "kit-briefprep"
    if (Test-Path -LiteralPath $kitParts) {
        $partArgs = @("sections", $Mode)
        if ($Test) { $partArgs += "--test" }
        $prc = Invoke-KitPy $kitParts $partArgs 5400
        if ($prc -ne 0) { Write-Log "== $(Get-Date) kit-briefprep sections didn't finish (exit $prc)" }
    }
}
# Connector health (morning only): kit-connect test, with no read call and so no model cost, gives
# one PASS/FAIL line per server for the top of the brief. connector_health.py stops it after
# CONNECTOR_CHECK_TIMEOUT seconds (default 120) and never fails the run; CONNECTOR_CHECK="off" skips it.
# It keeps a history (briefs\connectors-history.jsonl), and when a server fails CONNECTOR_FAIL_STREAK
# mornings running (default 2) it adds one [work] queue item for the owner and raises the dashboard's
# connector-outage banner (briefs\connectors-alerts.json); a passing check clears it.
$ConnectLine = ""; $AlertLines = ""
$connHealth = Join-Path $ShareDir "connector_health.py"
$FirstKnown = @("calendar", "health", "audit", "connectors", "alerts", "dates", "renewals", "missing", "hooks", "sections")
function Get-OwnFirst {   # the same order, for when it can't be asked
    return @($FirstKnown | Where-Object {
        -not (($_ -eq "calendar" -and (Cfg "CALENDAR_CACHE" "on") -eq "off") -or ($_ -eq "missing" -and $Mode -eq "morning") -or
              ($_ -eq "connectors" -and ($Mode -eq "weekly" -or (Cfg "CONNECTOR_CHECK" "on") -eq "off"))) })
}
if ($Mode -eq "morning" -or $Mode -eq "weekly") {
    $FirstSteps = @()
    $Answer = Get-Decision "first" @("--platform=windows", "--file=$ConfigFile", "--mode=$Mode")
    if ($null -ne $Answer) {
        # Only steps this runner has, each once, with the ones no brief goes without.
        $FirstSteps = @("$($Answer["steps"])" -split "\s+" | Where-Object { $_ })
        if (@($FirstSteps | Where-Object { $FirstKnown -cnotcontains $_ }).Count -gt 0 -or @($FirstSteps | Select-Object -Unique).Count -ne $FirstSteps.Count -or
            @(@("health", "dates", "sections") | Where-Object { $FirstSteps -cnotcontains $_ }).Count -gt 0) {
            Set-OwnRules "first" "a step it doesn't know"; $FirstSteps = @()
        }
    }
    if ($FirstSteps.Count -eq 0) { $FirstSteps = @(Get-OwnFirst) }
    $briefsDir = Join-Path $KitHome "briefs"
    $datesTxt = Join-Path $briefsDir "dates.txt"
    $renewTxt = Join-Path $briefsDir "renewals.txt"
    $missingTxt = Join-Path $briefsDir "renewals-missing.txt"
    Remove-Item -LiteralPath $datesTxt, $renewTxt, $missingTxt -Force -ErrorAction SilentlyContinue
    Get-ChildItem -LiteralPath $briefsDir -Filter "extra-*.txt" -File -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    # The morning run (not a test) also adds a to-do for each date or renewal that needs one.
    $queueFlag = if ($Mode -eq "morning" -and $Test -eq "") { @("--queue") } else { @() }
    $binDir = Join-Path $KitHome ".install\shared\bin"
    $kitDates = Join-Path $binDir "kit-dates"
    $kitExpiry = Join-Path $binDir "kit-expiry"
    foreach ($st in $FirstSteps) {
        switch ($st) {
            "calendar"   { Invoke-FirstCalendar }
            "health"     { if ($null -ne (Resolve-Python)) { Invoke-StepHealth } }
            "audit"      { if ($null -ne (Resolve-Python)) { Invoke-StepAudit } }
            "connectors" { if (Test-Path -LiteralPath $connHealth) { Invoke-StepConnectors } }
            "alerts"     { Invoke-StepAlerts }
            "dates"      { Invoke-StepDates $queueFlag }
            "renewals"   { Invoke-StepRenewals $queueFlag }
            "missing"    {
                if ((Test-Path -LiteralPath (Join-Path $KitHome "expiry.json")) -and (Test-Path -LiteralPath $kitExpiry)) {
                    $null = Invoke-KitPy $kitExpiry @("missing") 300 $missingTxt
                }
            }
            "hooks"      { Invoke-FirstHooks }
            "sections"   { Invoke-FirstSections }
        }
    }
    foreach ($f in @($datesTxt, $renewTxt, $missingTxt)) {
        if (-not (Test-NonEmpty $f)) { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue }
    }
}

if ($Mode -eq "replay") {
    Write-Log "== $(Get-Date) replay of the $RR run of ${RD}: $env:KIT_REPLAY_SHELL (model: $env:KIT_REPLAY_MODEL)"
    foreach ($st in @("$env:KIT_REPLAY_SHELL" -split '\s+')) {
        switch ($st) {
            ""           { }
            "health"     { Invoke-StepHealth }
            "audit"      { Invoke-StepAudit }
            "connectors" { Invoke-StepConnectors }
            "alerts"     { Invoke-StepAlerts }
            "dates"      { Invoke-StepDates }
            "renewals"   { Invoke-StepRenewals }
            default      { Write-Log "== $(Get-Date) replay: no such step on Windows: $st" }
        }
    }
    $rc = 0; $TimedOut = $false; $Timeout = 0
    if ("$env:KIT_REPLAY_MODEL".Trim() -eq "") { $Ending = $true; Complete-Run; exit 0 }
}
# Build the prompt (substitute {{OWNER}}) and the claude argument list.
$promptText = (Get-Content -LiteralPath $Prompt -Raw) -replace '\{\{OWNER\}\}', $OwnerName
# Reads that don't depend on each other go in one turn (1.9.2): fewer turns, so a sooner brief.
if ((Cfg "PARALLEL" "auto") -ne "off") {
    $promptText += "`n`nWork on independent things together: when several files or connector reads don't depend on each other, ask for them in one turn, not one at a time."
}
if ($Mode -eq "replay") {
    $rb = if ($RR -eq "weekly") { "briefs\weekly-$RD.md" } else { "briefs\$RD.md" }
    $rp = Join-Path $ShareDir $(if ($RR -eq "weekly") { "prompt-weekly.md" } else { "prompt.md" })
    $late = if ($RD -ne $Today) { " It's no longer that day: say at the top of the addendum that it uses today's data." } else { "" }
    $human = try { ([datetime]::ParseExact($RD, "yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture)).ToString("dd-MMM-yyyy", [Globalization.CultureInfo]::InvariantCulture) } catch { $RD }
    $promptText = $promptText.Replace("{{RUN}}", $RR).Replace("{{DATE}}", $human).Replace("{{ISODATE}}", $RD)
    $promptText = $promptText.Replace("{{SECTIONS}}", "$env:KIT_REPLAY_MODEL").Replace("{{PROMPT}}", $rp).Replace("{{BRIEF}}", $rb)
    $promptText = $promptText.Replace("{{ADDENDUM}}", "briefs\$(Split-Path -Leaf "$env:KIT_REPLAY_ADDENDUM")").Replace("{{LATE}}", $late)
}
if ($Mode -eq "morning" -or $Mode -eq "weekly") {
    # Records retention: show active legal holds at the top of the brief.
    $retention = Join-Path $KitHome ".install\shared\bin\kit-retention"
    if ($null -ne $pyc -and (Test-Path -LiteralPath $retention)) {
        $holds = ((& $pyc.Exe @($pyc.Args + @($retention, "holds", "--brief")) 2>$null) -join " ").Trim()
        $hrc = $LASTEXITCODE
        if ($hrc -ne 0) {      # it read as none in force (1.10)
            Write-Log "== $(Get-Date) ${Mode}: the legal holds couldn't be read (kit-retention holds, exit $hrc); the brief says so"
            $promptText += "`n`nLegal holds: they couldn't be read before this run. Put this line, as written, near the top of the brief: `"Legal holds: couldn't be checked today; run kit-retention holds.`" Don't say there are none."
            $holds = ""
        }
        if ($holds -ne "") {
            $promptText += "`n`nActive legal holds (nothing in these projects may be deleted, moved, or rewritten; list them in a `"Legal holds`" section near the top of the brief, by project name only): $holds"
        }
    }
    if ($AlertLines -ne "") {
        $promptText += "`n`nOpen alerts (kit-alerts): put each of these lines, as written, near the top of the brief (below the connector line, if there is one), and add `"Alerts: `" plus the number open to the health problems at the top of the text:`n$AlertLines"
    }
    if ($ConnectLine -ne "") {
        $promptText += "`n`nConnector check before this run (kit-connect test): put this line, as written, at the top of the brief (below the Audit issue section, if there is one), and if any server says FAIL, add `"Connectors: `" plus the failing server names to the health problems at the top of the text: $ConnectLine"
    }
}
# Kit's own parts of the brief (1.8.29; kit-briefprep before): what changed since the last brief that went, texts
# that didn't go, decisions waiting for your yes, brief tuning proposals (the first morning brief of the month that
# has any), and on the weekly review the sent-text audit, each as a section; and what you said yes to in brief tuning
# goes into the prompt (briefs\brief-tuning.txt). No model call.
$kitBriefprep = Join-Path $KitHome ".install\shared\bin\kit-briefprep"
if ($Mode -in @("morning", "weekly") -and (Test-Path -LiteralPath $kitBriefprep)) {
    $bpArgs = @("before", $Mode)
    if ($Test -ne "") { $bpArgs += "--test" }
    # Its own limit, and a minute more before this one stops it (1.9.2: it was 240 for the weekly review too).
    $bpOwn = if ($Mode -eq "weekly") { 900 } else { 220 }     # and what a mistyped one falls back to (1.9.12)
    $bpSaid = Cfg "BRIEF_PREP_LIMIT" "$bpOwn"
    $bpLimit = 0
    if (-not [int]::TryParse($bpSaid, [ref]$bpLimit) -or $bpLimit -lt 30 -or $bpLimit -gt 7200) { $bpLimit = $bpOwn }
    $bpLimit += 60
    [void](Invoke-KitPy $kitBriefprep $bpArgs $bpLimit)
    $tuneTxt = Join-Path $KitHome "briefs\brief-tuning.txt"
    if (Test-NonEmpty $tuneTxt) {
        $promptText += "`n`n" + ((Get-Content -LiteralPath $tuneTxt -Raw -Encoding UTF8).Trim())
    }
    # What the brief reads, gathered (1.10.1; kit_pack), and the length it keeps to.
    $readNote = Join-Path $KitHome "briefs\ahead\reading-note.txt"
    if ($Mode -eq "morning" -and (Test-NonEmpty $readNote)) {
        $promptText += "`n`n" + ((Get-Content -LiteralPath $readNote -Raw -Encoding UTF8).Trim())
    }
}
# The quiet-day brief (QUIET_DAY, 1.8.23; kit-quietday): when nothing changed in Kit's files since the last morning
# brief, ask for the short form (the model still writes the usual brief when its own steps find something new). A
# test run doesn't keep today's state. No model call.
$kitQuietday = Join-Path $KitHome ".install\shared\bin\kit-quietday"
$quietTxt = Join-Path $KitHome "briefs\quiet-day.txt"
if ($Mode -eq "morning" -and (Cfg "QUIET_DAY" "off") -eq "on" -and (Test-Path -LiteralPath $kitQuietday)) {
    $qdArgs = @("check", "--write")
    if ($Test -ne "") { $qdArgs += "--no-save" }
    if ((Invoke-KitPy $kitQuietday $qdArgs 60) -ne 0) {
        Remove-Item -LiteralPath $quietTxt -Force -ErrorAction SilentlyContinue
    }
    if (Test-NonEmpty $quietTxt) {
        $promptText += "`n`n" + ((Get-Content -LiteralPath $quietTxt -Raw -Encoding UTF8).Trim())
    }
}
# Usage-limit early warning (USAGE_LIMIT_MONTHLY_USD): kit-cost prints one line when this month's spend
# or its projection nears the per-user API limit.
if ($null -ne $pyc -and (Test-Path -LiteralPath $kitCost)) {
    $limitOut = @(& $pyc.Exe @($pyc.Args + @($kitCost, "limit", "--brief")) 2>&1 | Out-Said)
    if ($LASTEXITCODE -ne 0) { Write-Log "== $(Get-Date) ${Mode}: the usage limit couldn't be checked (kit-cost), so the run has no warning of it"; $limitOut = @() }
    $limitWarn = "" + ($limitOut | Select-Object -First 1)
    if ($limitWarn.Trim() -ne "") {
        $promptText += "`n`nUsage limit: add this line, as written, to the health section of what you write and to the health problems at the top of the text: $limitWarn"
    }
}
if ($CostLevel -eq "warn" -or $CostLevel -eq "stop") {
    $promptText += "`n`nBudget: $CostPct of this month's budget for Kit's scheduled runs is used. Add the line `"Budget: $CostPct used`" to the health section of what you write and as the last line before the closing line of every short text."
    if ($Mode -eq "weekly") {
        $promptText += " Keep this run lean: skip the horizon scan's researcher call (list the due items only) and the optional parts of the monthly retrospective (keep only the three most important points)."
    }
}
# Time limit for this run, in seconds. The weekly review does the most, so it gets longer.
$Timeout = switch ($RecMode) {
    "weekly"   { (CfgInt "RUN_TIMEOUT_WEEKLY" 3000) }
    "worklist" { (CfgInt "RUN_TIMEOUT_WORKLIST" 900) }
    default    { (CfgInt "RUN_TIMEOUT" 1200) }
}
# The setting that applies, for the failure notice.
$TimeoutKey = switch ($RecMode) { "weekly" { "RUN_TIMEOUT_WEEKLY" } "worklist" { "RUN_TIMEOUT_WORKLIST" } default { "RUN_TIMEOUT" } }

# Weekly demand refresh (DEMAND_REFRESH="on" in the config; off by default): the weekly review has
# the demand tracker re-check the demands in its register through its connector, read-only and under
# its connector-guard hooks. demand_refresh.py (no connector or model call) checks DEMAND_SERVER,
# DEMAND_TOOLS (or the server's allow_tools in connector-guard.json, kept only if the guard would
# allow them), and DEMAND_REGISTER_DIR, and gives the prompt text plus the extra allowed tools. It's
# skipped, with a line in the review, at the budget's stop level or if the settings are incomplete.
$demandRules = @()
if ($Mode -eq "weekly" -and (Cfg "DEMAND_REFRESH" "off") -eq "on") {
    $demandOut = Join-Path $LogDir ".demand-refresh-$PID.txt"
    $demandPy = Join-Path $ShareDir "demand_refresh.py"
    $demandLines = @()
    if ($null -ne $pyc -and (Test-Path -LiteralPath $demandPy)) {
        # --key=value keeps an empty setting from being dropped as an argument.
        $demandLines = @(& $pyc.Exe @($pyc.Args + @($demandPy,
            "--server=$(Cfg 'DEMAND_SERVER' '')", "--tools=$(Cfg 'DEMAND_TOOLS' '')",
            "--register-dir=$(Cfg 'DEMAND_REGISTER_DIR' '')", "--timeout=$Timeout", "--cost-level=$CostLevel",
            "--max=$(Cfg 'DEMAND_REFRESH_MAX' '25')", "--min-left=$(Cfg 'DEMAND_REFRESH_MIN_LEFT' '10')",
            "--owner=$OwnerName", "--home=$($env:USERPROFILE)",
            "--prompt=$(Join-Path $ShareDir 'prompt-demand-refresh.md')", "--out=$demandOut")) 2>&1 | Out-Said)
    }
    if ($demandLines.Count -gt 0 -and "$($demandLines[0])".Trim() -eq "on") {
        $demandRules = @($demandLines | Select-Object -Skip 1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne "" })
        Write-Log "== $(Get-Date) weekly: demand refresh on ($(Cfg 'DEMAND_SERVER' ''), $($demandRules.Count) allowed-tool rules added)"
    } else {
        $why = if ($demandLines.Count -gt 0) { "$($demandLines[0])".Trim() } else { "skip (demand_refresh.py failed)" }
        Write-Log "== $(Get-Date) weekly: demand refresh $why"
    }
    $demandText = ""
    if (Test-Path -LiteralPath $demandOut) { $demandText = "$(Get-Content -LiteralPath $demandOut -Raw)".TrimEnd() }
    if ($demandText -ne "") {
        $promptText += "`n`n" + $demandText
    } else {
        $promptText += "`n`nDemand refresh: skipped this week (its setup check failed). Add a `"Demands: what changed`" section to the review with only the line `"Refresh skipped: setup check failed.`" Don't call the demand tracker or any connector for it."
    }
    Remove-Item -LiteralPath $demandOut -Force -ErrorAction SilentlyContinue
}
# Ticket watcher (TICKET_WATCH="on" in the config; off by default): the morning brief has the gateway search the
# service-management connector (TICKET_SERVER) read-only, under its connector-guard hooks, for your own tickets
# (TICKET_QUERY), and kit-tickets diff reports what changed since yesterday in a "Your tickets" section.
# ticket_watch.py (no connector or model call) picks the read-only tools the way the demand refresh does.
$ticketRules = @()
$ticketPy = Join-Path $ShareDir "ticket_watch.py"
if ($Mode -eq "morning" -and (Cfg "TICKET_WATCH" "off") -eq "on" -and $null -ne $pyc -and (Test-Path -LiteralPath $ticketPy)) {
    Remove-Item -LiteralPath (Join-Path $KitHome "briefs\tickets-today.json") -Force -ErrorAction SilentlyContinue
    $ticketOut = Join-Path $LogDir ".ticket-watch-$PID.txt"
    # --key=value keeps an empty setting from being dropped as an argument.
    $ticketLines = @(& $pyc.Exe @($pyc.Args + @($ticketPy,
        "--server=$(Cfg 'TICKET_SERVER' '')", "--tools=$(Cfg 'TICKET_TOOLS' '')", "--query=$(Cfg 'TICKET_QUERY' '')",
        "--max=$(Cfg 'TICKET_MAX' '40')", "--days=$(Cfg 'TICKET_DAYS' '14')", "--timeout=$Timeout",
        "--cost-level=$CostLevel", "--owner=$OwnerName", "--home=$($env:USERPROFILE)", "--python=python",
        "--prompt=$(Join-Path $ShareDir 'prompt-tickets.md')", "--out=$ticketOut")) 2>&1 | Out-Said)
    $first = if ($ticketLines.Count -gt 0) { "$($ticketLines[0])".Trim() } else { "skip (ticket_watch.py failed)" }
    if ($first -eq "on") {
        $ticketRules = @($ticketLines | Select-Object -Skip 1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne "" })
        Write-Log "== $(Get-Date) morning: ticket watcher on ($(Cfg 'TICKET_SERVER' ''), $($ticketRules.Count) allowed-tool rules added)"
    } else {
        Write-Log "== $(Get-Date) morning: ticket watcher $first"
    }
    if ($ticketLines.Count -eq 0) { $promptText += "`n`nTicket watcher: its setup check failed. Add a `"Your tickets`" section to the brief with only the line `"Not checked: the setup check failed.`"" }
    if (Test-Path -LiteralPath $ticketOut) {
        $ticketText = "$(Get-Content -LiteralPath $ticketOut -Raw)".TrimEnd()
        if ($ticketText -ne "") { $promptText += "`n`n" + $ticketText }
    }
    Remove-Item -LiteralPath $ticketOut -Force -ErrorAction SilentlyContinue
}
# Monthly regulatory watch (REG_WATCH="on" in the config; off by default): on the first weekly review
# of each month (first Monday; REG_WATCH_WHEN="every-run" for every weekly review), the researcher
# writes a cited brief on last month's public changes to the regimes in compliance.md's "Regulatory
# watch" field, saved in the library, with three lines in the review. reg_watch.py (no web, connector,
# or model call) checks the date, the setup, the budget (skipped at warn or stop), and the time left
# (REG_WATCH_MIN_LEFT minutes), and gives the prompt text plus the tools it needs: Agent, WebSearch,
# and WebFetch, which are allowed only when the watch is on and due, and Edit on its folder.
$regWatchRules = @()
$regWatchPy = Join-Path $ShareDir "reg_watch.py"
if ($Mode -eq "weekly" -and (Cfg "REG_WATCH" "off") -eq "on" -and $null -ne $pyc -and (Test-Path -LiteralPath $regWatchPy)) {
    $regWatchOut = Join-Path $LogDir ".reg-watch-$PID.txt"
    # --key=value keeps an empty setting from being dropped as an argument.
    $regWatchLines = @(& $pyc.Exe @($pyc.Args + @($regWatchPy,
        "--when=$(Cfg 'REG_WATCH_WHEN' 'first-monday')", "--cost-level=$CostLevel", "--timeout=$Timeout",
        "--min-left=$(Cfg 'REG_WATCH_MIN_LEFT' '15')", "--owner=$OwnerName", "--home=$($env:USERPROFILE)",
        "--prompt=$(Join-Path $ShareDir 'prompt-reg-watch.md')", "--out=$regWatchOut")) 2>&1 | Out-Said)
    $first = if ($regWatchLines.Count -gt 0) { "$($regWatchLines[0])".Trim() } else { "skip (reg_watch.py failed)" }
    if ($first -eq "on") {
        $regWatchRules = @($regWatchLines | Select-Object -Skip 1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne "" })
        Write-Log "== $(Get-Date) weekly: regulatory watch on ($($regWatchRules.Count) allowed-tool rules added)"
    } elseif ($first -ne "not-due") {
        Write-Log "== $(Get-Date) weekly: regulatory watch $first"
    }
    if ($regWatchLines.Count -eq 0) { $promptText += "`n`nRegulatory watch: its setup check failed. Add a `"Regulatory watch`" section to the review with only the line `"Not checked: the setup check failed.`"" }
    if (Test-Path -LiteralPath $regWatchOut) {
        $regWatchText = "$(Get-Content -LiteralPath $regWatchOut -Raw)".TrimEnd()
        if ($regWatchText -ne "") { $promptText += "`n`n" + $regWatchText }
    }
    Remove-Item -LiteralPath $regWatchOut -Force -ErrorAction SilentlyContinue
}
# Tools the unattended run may use, and what it may not: kit_permissions.py builds both from the config (ALLOW_TOOLS,
# ALLOW_TOOLS_WEEKLY or ALLOW_TOOLS_<MODE>, BLOCK_TOOLS, UNATTENDED_PROTECT) and the rules an option adds for this run
# (the same lists run.sh gets). Its own list gets the basics (date, briefs\, journal\, the queue hygiene report, and
# STATUS.md for the morning brief), and each ~/ Bash rule a twin with the home folder spelled out. The deny list takes
# back what the owner's Claude Code rules allow but this run doesn't declare: Kit's instructions, memory, code, and
# settings always; the queue, STATUS.md, the owner's records, and Kit's record-changing commands unless the run
# declares them; and BLOCK_TOOLS. kit-permissions explain MODE shows both. If they can't be built, the run doesn't
# start. (--key=value keeps an empty setting from being dropped as an argument; the lists come back in a UTF-8 file.)
# A replay gets the lists of the run it replays, so it can do no more than that run could.
$PermMode = if ($Mode -eq "replay") { $RR } else { $Mode }
$modeToolsKey = if ($PermMode -eq "weekly") { "ALLOW_TOOLS_WEEKLY" } else { "ALLOW_TOOLS_" + ($PermMode.ToUpper() -replace '-', '_') }
$permPy = Join-Path $KitHome ".install\shared\kit_permissions.py"
$permOut = Join-Path $LogDir ".permissions-$PID.txt"
$allowed = @(); $denied = @(); $PermFail = ""
if ($null -ne $pyc -and (Test-Path -LiteralPath $permPy)) {
    Remove-Item -LiteralPath $permOut -Force -ErrorAction SilentlyContinue
    $permArgs = @("runner", "--mode=$PermMode", "--platform=windows", "--home=$($env:USERPROFILE)", "--kit=$KitHome",
                  "--allow-tools=$AllowTools", "--mode-tools=$(Cfg $modeToolsKey '')", "--block-tools=$BlockTools",
                  "--protect=$(Cfg 'UNATTENDED_PROTECT' '')", "--out=$permOut")
    foreach ($r in @($demandRules + $regWatchRules + $ticketRules)) { if ("$r".Trim() -ne "") { $permArgs += "--extra=$r" } }
    & $pyc.Exe @($pyc.Args + @($permPy) + $permArgs) 2>&1 | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $permOut)) {
        foreach ($line in @(Get-Content -LiteralPath $permOut -Encoding UTF8)) {
            $tab = $line.IndexOf("`t")
            if ($tab -lt 1) { continue }
            $kind = $line.Substring(0, $tab)
            if ($kind -eq "allow") { $allowed += $line.Substring($tab + 1) }
            elseif ($kind -eq "deny") { $denied += $line.Substring($tab + 1) }
        }
    }
    Remove-Item -LiteralPath $permOut -Force -ErrorAction SilentlyContinue
}
if ($allowed.Count -eq 0 -or $denied.Count -eq 0) {
    $PermFail = "its permission list couldn't be built (kit_permissions.py)"
    Write-Log "== $(Get-Date) ${Mode}: $PermFail"
    if ($Mode -eq "morning" -and $DegradedOn -and (Test-Path -LiteralPath $kitDegraded)) {
        if ($DegradedReason -eq "") { $DegradedReason = $PermFail }
    } elseif ($Mode -eq "replay") {
        $DegradedReason = $PermFail   # Complete-Replay records the model sections as skipped
    } else {
        Add-Step "model" "skipped" $PermFail
        Write-Log "== $(Get-Date) $Mode run skipped: $PermFail"
        $failFile = Join-Path $LogDir "failure-$Mode.txt"
        Set-Content -LiteralPath $failFile -Encoding UTF8 -Value "Kit's $Mode run didn't start: $PermFail, and it never runs without one. Log: $Log"
        $null = Send-Notice $failFile "failure"
        Invoke-RunAlerts
        $null = Invoke-LockGuarded { Exit-RunLock }   # this run's lock
        $OwnLock = $false
        exit 0
    }
}
# A run id tags this run's claude process, so a run that hits its time limit can be found and
# stopped (stopping the PowerShell job alone leaves the claude process running).
$RunId = "kit-$Mode-" + [guid]::NewGuid().ToString("N")
$promptText += "`n`nRun commands with the Bash tool when you have it, not the PowerShell tool."
# JSON output carries the text result plus the run's estimated cost; kit-cost writes the text to
# the log and the cost to the ledger.
# The id is on the command line, where the time limit looks for it; the prompt itself goes in on stdin (Invoke-ClaudeOnce).
$claudeArgs  = @("-p", "--append-system-prompt", "Run id: $RunId. Ignore this line.", "--output-format", "json", "--allowedTools") + $allowed + @("--disallowedTools") + $denied
# Model for this run: kit-models apply writes MODEL_<MODE> lines to models.env (for example
# MODEL_WEEKLY=sonnet). Without it, the run uses Claude Code's default model.
$ModelsEnv = Read-Config (Join-Path $ShareDir "models.env")
$modelKey = "MODEL_" + $PermMode.ToUpper()
if ($ModelsEnv.ContainsKey($modelKey) -and $ModelsEnv[$modelKey] -ne "") {
    $claudeArgs += @("--model", $ModelsEnv[$modelKey])
}


function Invoke-ClaudeOnce {
    # One claude attempt with the time limit; logs stderr and records the attempt's cost.
    Remove-Item -LiteralPath $RunOut, $RunErr -Force -ErrorAction SilentlyContinue
    $job = Start-Job -ScriptBlock {
        # The prompt goes in on stdin: Windows PowerShell 5.1 doesn't escape the double quotes in an argument, so claude got it only up to the
        # first one. And 5.1's own "1> file" writes UTF-16, which kit-cost can't read as JSON, so the files are written as UTF-8 here (1.9.13).
        param($claudeArgs, $workDir, $outFile, $errFile, $promptText)
        Set-Location -LiteralPath $workDir
        $utf8 = New-Object System.Text.UTF8Encoding $false
        $OutputEncoding = $utf8
        try { [Console]::OutputEncoding = $utf8 } catch { }
        [System.IO.File]::WriteAllText($outFile, "", $utf8)      # there from the start, so a run that's stopped is still recorded
        $said = $promptText | & claude @claudeArgs 2> $errFile
        $code = $LASTEXITCODE
        [System.IO.File]::WriteAllText($outFile, ((@($said) -join "`n") + "`n"), $utf8)
        if (Test-Path -LiteralPath $errFile) { [System.IO.File]::WriteAllText($errFile, "$(Get-Content -LiteralPath $errFile -Raw)", $utf8) }
        $code   # the job's only output: a job's own "exit N" never reaches the script that started it
    } -ArgumentList $claudeArgs, $KitHome, $RunOut, $RunErr, $promptText
    # Note: -ArgumentList unrolls one level, so the claudeArgs array arrives intact as param 1.

    if (Wait-Job $job -Timeout $Timeout) {
        # claude's own exit code; no code (claude never started, or the job broke) is a failure (1.9.12: every run was rc=0).
        $got = Receive-Job $job -ErrorAction SilentlyContinue | Select-Object -Last 1
        $script:rc = if ("$got" -match '^-?\d+$') { [int]"$got" } else { 1 }
        if ($job.State -eq "Failed") { $script:rc = 1 }
    } else {
        Stop-Job $job -ErrorAction SilentlyContinue
        # Stop the claude process itself, found by the run id in its command line.
        if ($IsWindows -or $env:OS -eq "Windows_NT") {
            Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
                Where-Object { $_.CommandLine -and $_.CommandLine.Contains($RunId) } |
                ForEach-Object { & taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }
        } else {
            & pkill -f $RunId 2>&1 | Out-Null
        }
        $script:rc = 124   # conventional timeout exit code
        $script:TimedOut = $true
        $limit = if ($Timeout -ge 60) { "$([int]($Timeout / 60)) min" } else { "$Timeout s" }
        Write-Log "== $(Get-Date) $Mode run hit its time limit ($limit) and was stopped"
    }
    Remove-Job $job -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $RunErr) {
        Get-Content -LiteralPath $RunErr -ErrorAction SilentlyContinue | ForEach-Object { Write-Log "$_" }
    }
    if ($null -ne $pyc -and (Test-Path -LiteralPath $kitCost) -and (Test-Path -LiteralPath $RunOut)) {
        & $pyc.Exe @($pyc.Args + @($kitCost, "record", "--mode", $Mode, "--rc", "$rc", "--json-file", $RunOut, "--log", $Log)) 2>&1 |
            ForEach-Object { Write-Log "$_" }
    } elseif (Test-Path -LiteralPath $RunOut) {
        Get-Content -LiteralPath $RunOut -ErrorAction SilentlyContinue | ForEach-Object { Write-Log "$_" }
    }
    # A usage-limit failure is recorded so the next runs stand down instead of failing in turn.
    $isErr = (Test-Path -LiteralPath $RunOut) -and ((Get-Content -LiteralPath $RunOut -Raw -ErrorAction SilentlyContinue) -match '"is_error":\s*true')
    if ($LimitGuard -and $null -ne $pyc -and (Test-Path -LiteralPath $kitLimits) -and -not $script:TimedOut -and ($rc -ne 0 -or $isErr)) {
        $hits = @(& $pyc.Exe @($pyc.Args + @($kitLimits, 'detect', '--source', $Mode, $RunErr, $RunOut)) 2>$null)      # all of it, or its exit code is never known (1.10)
        $hit = "$($hits | Select-Object -First 1)"
        if ($LASTEXITCODE -eq 0 -and $hit -ne "") {
            Write-Log "== $(Get-Date) ${Mode}: Claude usage limit reached ($hit); later runs stand down until it resets"
            $script:LimitReason = "Claude usage limit reached; access returns $(Get-LimitWhen)"
        }
    }
}
function Get-TransientReason {
    # Auto-retry only for failures that look transient; never for refusals over permission or policy.
    $blob = ""
    foreach ($f in @($RunErr, $RunOut)) {
        if (Test-Path -LiteralPath $f) { $blob += (Get-Content -LiteralPath $f -Raw -ErrorAction SilentlyContinue) + "`n" }
    }
    if ($blob -match '(?i)permission|not allowed|denied|refus|policy') { return "" }
    if ($script:LimitReason -ne "") { return "" }   # a usage limit doesn't lift in two minutes
    foreach ($p in @('overload(ed)?', 'rate.?limit(ed)?', 'too many requests', '(?<![0-9])(429|500|502|503|504|529)(?![0-9])',
                     'service unavailable', 'temporarily unavailable', 'ECONNRESET|ECONNREFUSED|ETIMEDOUT|ENOTFOUND',
                     'network (error|is unreachable)', 'connection (reset|refused|error)', 'api error')) {
        $m = [regex]::Match($blob, "(?i)$p")
        if ($m.Success) { return $m.Value.Trim() }
    }
    return ""
}

function Get-RetryReason {   # why the run is tried once more, or "" (kit_runner.py retry). Never one that ended well, whatever is said (1.10, as on the Mac)
    $may = $script:rc -ne 0 -and -not $script:TimedOut -and -not (Test-NonEmpty $Text)
    $ask = @("--platform=windows", "--file=$ConfigFile", "--code=$($script:rc)")
    if ($script:TimedOut) { $ask += "--timed-out" }
    if (Test-NonEmpty $Text) { $ask += "--text" }
    if ($script:LimitReason -ne "") { $ask += "--limited" }
    $a = Get-Decision "retry" ($ask + @($RunErr, $RunOut))
    if ($null -ne $a) {
        if ($a["do"] -ceq "no") { return "" }
        if ($a["do"] -ceq "retry" -and $may -and "$($a['why'])" -ne "") { return $a["why"] }
        Set-OwnRules "retry" "it says $($a['do']), which can't be right"
    }
    if ($may -and (Cfg "RETRY_ON" "on") -ne "off") { return (Get-TransientReason) }      # 1.9.13's rules
    return ""
}

Write-Log "== $(Get-Date) start $Mode $Test"

# Run claude headless with the time limit via a background job (mirrors the Mac `alarm`).
# stdout (the JSON result) and stderr go to separate files so the JSON stays parseable.
$RunOut = Join-Path $LogDir ".run-$Mode-$PID.json"
$RunErr = Join-Path $LogDir ".run-$Mode-$PID.err"
$rc = 0
$TimedOut = $false
$Degraded = $false
# Connection check (CONNECTION_CHECK, default on; CONNECTION_WAIT seconds, default 300): when the API
# can't be reached, check every 30 seconds, then skip the model run instead of letting it retry for an
# hour. The morning run still writes its degraded brief, and the run is logged as failed. It checks the
# address claude itself uses: CONNECTION_URL from the config, else ANTHROPIC_BASE_URL (a gateway or proxy
# endpoint), else https://api.anthropic.com. A proxy in HTTPS_PROXY (or HTTP_PROXY) is used the way
# claude uses it, with your Windows sign-in for a proxy that asks for one, unless NO_PROXY names the
# host; without one, the system proxy settings apply.
function Get-ProbeProxy([string]$url) {
    $proxy = @($env:HTTPS_PROXY, $env:https_proxy, $env:HTTP_PROXY, $env:http_proxy) |
        Where-Object { $_ } | Select-Object -First 1
    if (-not $proxy) { return "" }
    try { $probeHost = ([uri]$url).Host } catch { return $proxy }
    $noProxy = @($env:NO_PROXY, $env:no_proxy) | Where-Object { $_ } | Select-Object -First 1
    foreach ($n in @("$noProxy" -split '[,\s]+' | Where-Object { $_ })) {
        if ($n -eq "*") { return "" }
        $n = $n.TrimStart('*').TrimStart('.')
        if ($n -ne "" -and ($probeHost -eq $n -or $probeHost.EndsWith(".$n"))) { return "" }
    }
    return $proxy
}
$Offline = $false
if ($DegradedReason -eq "" -and (Cfg "CONNECTION_CHECK" "on") -ne "off") {
    $netWait = 0
    $netLimit = (CfgInt "CONNECTION_WAIT" 300)
    $netUrl = Cfg "CONNECTION_URL" ""
    if ($netUrl -eq "") { $netUrl = if ($env:ANTHROPIC_BASE_URL) { $env:ANTHROPIC_BASE_URL } else { "https://api.anthropic.com" } }
    # Windows PowerShell 5.1 may offer only old TLS versions by default; the API needs TLS 1.2.
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}
    $probe = @{ Uri = $netUrl; Method = "Head"; TimeoutSec = 10; UseBasicParsing = $true }
    $netProxy = Get-ProbeProxy $netUrl
    if ($netProxy -ne "") {
        $probe.Proxy = $netProxy
        $probe.ProxyUseDefaultCredentials = $true
    } else {
        try { [System.Net.WebRequest]::DefaultWebProxy.Credentials = [System.Net.CredentialCache]::DefaultNetworkCredentials } catch {}
    }
    while ($true) {
        $reached = $false
        try { Invoke-WebRequest @probe | Out-Null; $reached = $true }
        catch { if ($_.Exception.Response) { $reached = $true } }   # any HTTP answer means the network is up
        if ($reached) { break }
        if ($netWait -ge $netLimit) {
            Write-Log "== $(Get-Date) ${Mode}: no internet connection after ${netWait}s ($netUrl); skipping the model run"
            $DegradedReason = "the computer had no internet connection"
            $Offline = $true
            break
        }
        Start-Sleep -Seconds 30
        $netWait += 30
    }
}
if ($DegradedReason -ne "") {
    Write-Log "== $(Get-Date) ${Mode}: no model run ($DegradedReason); writing a degraded brief"
} else {
Invoke-ClaudeOnce
$why = Get-RetryReason
if ($why -ne "") {
    Write-Log "== $(Get-Date) retrying $Mode after transient failure ($why)"
    Start-Sleep -Seconds ([math]::Max(0, (CfgInt "RETRY_DELAY" 120)))
    Invoke-ClaudeOnce
}
}
Remove-Item -LiteralPath $RunOut, $RunErr -Force -ErrorAction SilentlyContinue
if ($Offline) { $rc = 1 }
if ($null -ne $pyc -and (Test-Path -LiteralPath $kitLimits)) {
    $limitFile = Join-Path $LogDir "usage-limit.json"
    if ($DegradedReason -eq "" -and $rc -eq 0 -and $LimitReason -eq "" -and (Test-Path -LiteralPath $limitFile)) {
        & $pyc.Exe @($pyc.Args + @($kitLimits, "success", "--source", $Mode)) 2>$null | Out-Null
        Write-Log "== $(Get-Date) usage limit cleared (the $Mode run succeeded)"
    } elseif ($LimitReason -ne "" -and $DegradedReason -eq "") {
        Send-LimitNotice
    }
}

Write-Log "== $(Get-Date) end $Mode rc=$rc"

$Ending = $true
Complete-Run

# A trial week (1.9.13; kit-preview version): the day's comparison, last of all, once the brief went. The run's lock is let go first, so
# nothing waits on it: it writes only its own record, and each version works on a throwaway copy.
$trials = Join-Path $KitHome ".install\state\trials.json"
if ($Mode -eq "morning" -and $Test -eq "" -and (Test-Path -LiteralPath $Done) -and (Test-Path -LiteralPath $trials) -and
    (Select-String -LiteralPath $trials -SimpleMatch '"version"' -Quiet)) {
    if ($OwnLock) { $null = Invoke-LockGuarded { Exit-RunLock }; $OwnLock = $false }
    [void](Invoke-KitPy (Join-Path $KitHome ".install\shared\bin\kit-preview") @("version", "run") 420)
}
} catch {
    # A fault of the runner's own used to end the run here with nothing said (1.10). It's logged, and the run ends as a failed one does: the
    # brief from Kit's files, or a notice. Nothing is sent twice: once a run has begun to end, only the log is told.
    Write-Log "== $(Get-Date) ${Mode}: the runner stopped on a fault of its own: $($_.Exception.Message) ($($_.InvocationInfo.ScriptLineNumber))"
    if (-not $Ending -and -not $Resend) {
        $Ending = $true; $rc = 1
        Write-Log "== $(Get-Date) end $Mode rc=$rc"
        try { Complete-Run } catch { Write-Log "== $(Get-Date) ${Mode}: and it couldn't finish: $($_.Exception.Message)" }
    }
} finally {
    # Release the lock only if this run took it, and only while it's still this run's.
    if ($OwnLock) { $null = Invoke-LockGuarded { Exit-RunLock } }
}

exit 0
