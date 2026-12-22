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
$Today    = Get-Date -Format "yyyy-MM-dd"
$Log      = Join-Path $LogDir "$Today.log"

New-Item -ItemType Directory -Force -Path $LogDir, (Join-Path $KitHome "briefs"), (Join-Path $KitHome "journal") | Out-Null

function Write-Log([string]$msg) {
    # Append a line to the day's log; best-effort so a logging failure never aborts a run.
    try { Add-Content -LiteralPath $Log -Value $msg -Encoding UTF8 } catch {}
}

# --- Config ----------------------------------------------------------------------------------
# The config is shared with the Mac and written as shell assignments (KEY="value"). PowerShell
# can't source that, so parse KEY=VALUE lines ourselves, stripping optional quotes and comments.
function Read-Config([string]$path) {
    $cfg = @{}
    if (-not (Test-Path -LiteralPath $path)) { return $cfg }
    foreach ($line in Get-Content -LiteralPath $path -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $eq = $t.IndexOf("=")
        if ($eq -lt 1) { continue }
        $key = $t.Substring(0, $eq).Trim()
        $val = $t.Substring($eq + 1).Trim()
        # Strip a single pair of surrounding quotes (double or single).
        if ($val.Length -ge 2 -and
            (($val.StartsWith('"') -and $val.EndsWith('"')) -or
             ($val.StartsWith("'") -and $val.EndsWith("'")))) {
            $val = $val.Substring(1, $val.Length - 2)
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
function Resolve-Python {
    if (Get-Command py -ErrorAction SilentlyContinue)     { return @{ Exe = "py";     Args = @("-3") } }
    if (Get-Command python -ErrorAction SilentlyContinue) { return @{ Exe = "python"; Args = @() } }
    return $null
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
        if ((Cfg "EOD" "on") -eq "off") { exit 0 }
        $Prompt = Join-Path $ShareDir "prompt-eod.md"; $TextRel = "briefs\eod-text.txt"
    }
    "replay"  {
        # kit-replay: rerun only what failed in a morning or weekly run; never delivers, never waits for the lock
        $RR = "$env:KIT_REPLAY_RUN"; $RD = "$env:KIT_REPLAY_DATE"
        if ($RR -notin @("morning", "weekly") -or $RD -notmatch '^\d{4}-\d{2}-\d{2}$') {
            Write-Log "== $(Get-Date) replay run refused: KIT_REPLAY_RUN and KIT_REPLAY_DATE must be set (kit-replay sets them)"
            exit 2
        }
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

# ISO day-of-week: 1 = Monday ... 7 = Sunday (matches `date +%u`).
$dow = [int](Get-Date).DayOfWeek      # Sunday = 0 ... Saturday = 6
$IsoDow = if ($dow -eq 0) { 7 } else { $dow }
$Hour = (Get-Date).Hour

# Kill switch: while kit-pause is on, no scheduled run starts (the test-run marker is left alone).
$PausedFile = Join-Path $KitHome ".install\PAUSED"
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

# --- Test-run marker vs. skip-days / once-per-day guards --------------------------------------
$TestMarker = Join-Path $WinDir "test-run"
$Test = ""
if ($Mode -eq "replay") {
    # a replay is asked for in a session: no test marker, skip days, or once-a-day marker
} elseif (Test-Path -LiteralPath $TestMarker) {
    $Test = "[Test] "
    Remove-Item -LiteralPath $TestMarker -Force -ErrorAction SilentlyContinue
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
        Write-Log "== delivery: file fallback ($reason) -> $path"
        return $true
    } catch {
        Write-Log "== delivery: file fallback FAILED: $($_.Exception.Message)"
        return $false
    }
}

function Send-Brief([string]$textFile, [bool]$withBrief = $true) {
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
    $script:DeliveredInPart = $false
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
        Write-Log "== delivered in part, or a side needs checking; what didn't go is kept for kit-replay --resend"
        return $false
    }
    Write-Log "== delivery: deliver.py found no working channel (exit $LASTEXITCODE)"
    return (Invoke-FileFallback "$Test$message" "channels '$Delivery' unavailable")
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
        $limit = [int](Cfg "RUN_ALERTS_TIMEOUT" "60")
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
# The runner's own steps for the morning brief and the weekly review, each recording its outcome (Add-Step). A
# replay (kit-replay) reruns the same functions; it never adds to-dos (dates and renewals run without --queue).
function Invoke-StepHealth {
    $spy = Resolve-Python
    $doctor = Join-Path $KitHome ".install\shared\doctor.py"
    if ($null -eq $spy -or -not (Test-Path -LiteralPath $doctor)) { return }
    $out = Join-Path $KitHome "briefs\health.txt"
    & $spy.Exe @($spy.Args + @($doctor, "--brief")) *> $out
    $hrc = $LASTEXITCODE
    if (Test-NonEmpty $out) { Add-Step "health" "ok" } else { Add-Step "health" "failed" "doctor.py --brief wrote nothing (exit $hrc)" }
}
function Invoke-StepAudit {
    $spy = Resolve-Python
    $audit = Join-Path $KitHome ".install\shared\bin\kit-audit"
    if ($null -eq $spy -or -not (Test-Path -LiteralPath $audit)) { return }
    $am = if ($RecMode -eq "weekly") { "--weekly" } else { "--daily" }
    & $spy.Exe @($spy.Args + @($audit, $am)) *> $null
    if ($LASTEXITCODE -eq 0) { Add-Step "audit" "ok" } else { Add-Step "audit" "failed" "kit-audit $am exit $LASTEXITCODE" }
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
function Save-History {
    # Save the day's changes to Kit's private local history (never pushed), then refresh the dashboard.
    if (Test-Path -LiteralPath (Join-Path $KitHome ".git")) {
        try {
            & git -C $KitHome add -A 2>&1 | Out-Null
            $msg = if ($Mode -eq "replay") { "auto: replay of the $RR run $RD" } else { "auto: $Mode run $Today" }
            & git -C $KitHome commit -qm $msg 2>&1 | Out-Null
        } catch { Write-Log "== git auto-commit skipped: $($_.Exception.Message)" }
    }
    $dashboard = Join-Path $KitHome ".install\shared\dashboard.py"
    if (Test-Path -LiteralPath $dashboard) {
        $py = Resolve-Python
        if ($null -ne $py) { & $py.Exe @($py.Args + @($dashboard)) *> $null }
    }
}

# End-of-day wrap: kit-wrap writes it from Kit's files with no model call (what got done today, what
# moves to the next working day, and that day's first meeting and what it needs), so the budget guard,
# the connection check, and the run lock don't apply. EOD_MODEL="on" runs prompt-eod.md with Claude
# instead, as before.
$kitWrap = Join-Path $KitHome ".install\shared\bin\kit-wrap"
if ($Mode -eq "eod" -and (Cfg "EOD_MODEL" "off") -ne "on" -and (Test-Path -LiteralPath $kitWrap)) {
    Write-Log "== $(Get-Date) start eod (kit-wrap, no model) $Test"
    Clear-Text
    $rc = Invoke-KitPy $kitWrap @("--write") ([int](Cfg "RUN_TIMEOUT_EOD" "300"))
    if ($rc -eq 0 -and (Test-NonEmpty $Text)) {
        if (Send-Brief $Text) {
            if ($Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
            Clear-Unsent
            Write-Log "== delivered"
        } else {
            Save-Unsent $Text
            Write-Log "== delivery failed; kept unsent copy"
        }
    } else {
        if ($rc -eq 0) { $rc = 1 }
        $failFile = Join-Path $LogDir "failure-$Mode.txt"
        Set-Content -LiteralPath $failFile -Encoding UTF8 -Value "Kit's end-of-day wrap didn't finish (rc=$rc). Log: $Log"
        $null = Send-Brief $failFile $false
        Write-Log "== sent failure notice"
    }
    Write-Log "== $(Get-Date) end eod rc=$rc"
    Invoke-RunAlerts
    Save-History
    exit 0
}

# Budget guard (kit-cost): at the stop level only the essential runs go ahead; the others skip, with
# one notice a day. Without a budget, or without kit-cost, every run goes ahead.
$CostLevel = "ok"; $CostPct = ""
$kitCost = Join-Path $KitHome ".install\shared\bin\kit-cost"
$pyc = Resolve-Python
if ($null -ne $pyc -and (Test-Path -LiteralPath $kitCost)) {
    $costLine = (& $pyc.Exe @($pyc.Args + @($kitCost, "check", "--mode", $Mode)) 2>$null | Select-Object -First 1)
    if ($costLine) {
        $parts = "$costLine" -split ' '
        if ($parts[0] -in @("ok", "warn", "stop")) { $CostLevel = $parts[0] }
        if ($parts.Count -gt 1) { $CostPct = $parts[1].TrimEnd(';') }
    }
    $essential = (Cfg "COST_ESSENTIAL_MODES" "morning") -split '\s+'
    if (-not $Resend -and $CostLevel -eq "stop" -and $essential -notcontains $EssMode) {
        Write-Log "== $(Get-Date) $Mode run skipped: $CostPct of the monthly budget used (stop at $(Cfg 'COST_STOP_PCT' '95')%)"
        Add-Step $SelfStep "skipped" "$CostPct of the monthly budget used"
        $noticeMark = Join-Path $LogDir "$Today.cost-notice"
        if ($Mode -ne "replay" -and -not (Test-Path -LiteralPath $noticeMark)) {
            $notice = Join-Path $LogDir "cost-notice.txt"
            Set-Content -LiteralPath $notice -Encoding UTF8 -Value "Kit budget: $CostPct of this month's budget is used, so Kit skipped its $Mode run. The morning brief still runs. See: kit-cost"
            if (Send-Brief $notice $false) { New-Item -ItemType File -Force -Path $noticeMark | Out-Null }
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
    if (Send-Brief $n $false) { Set-Content -LiteralPath $mark -Encoding ASCII -Value "$(Get-Date)" }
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
if ($DegradedReason -eq "" -and $EssMode -eq "morning" -and $CostLevel -eq "stop" -and $DegradedOn -and (Test-Path -LiteralPath $kitDegraded)) {
    $DegradedReason = "$CostPct of this month's budget is used (stop at $(Cfg 'COST_STOP_PCT' '95')%)"
}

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
function Complete-Run {
    if ($Mode -eq "replay") { Complete-Replay; return }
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

    # --- Decide what to deliver (mirrors run.sh's QUIET / non-empty / empty branches) ------------
    $quiet = ""
    if (Test-Path -LiteralPath $Text) { $quiet = (Get-Content -LiteralPath $Text -Raw -ErrorAction SilentlyContinue) }
    if ($null -eq $quiet) { $quiet = "" }
    $quietTrim = $quiet.Trim()

    if ($TimedOut -and -not $Degraded) { $quietTrim = "" }   # a stopped run's partial text is never delivered
    if ($quietTrim -eq "MARKET CLOSED" -or $quietTrim -eq "NO TEXT") {
        Write-Log "== ${quietTrim}: no delivery"
        Add-Step "delivery" "none" $quietTrim
        if ($Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
    } elseif ($quietTrim -ne "") {
        if (Send-Brief $Text) {
            if ($Test -eq "") { New-Item -ItemType File -Force -Path $Done | Out-Null }
            Clear-Unsent
            Write-Log "== delivered"
            Add-Step "delivery" "delivered"
        } else {
            Save-Unsent $Text
            Write-Log "== delivery failed; kept unsent copy"
            Add-Step "delivery" "failed" "kept in briefs\unsent-$Mode.txt"
        }
    } else {
        Add-Step "delivery" "none" "no text, so a failure notice went instead"
        $failFile = Join-Path $LogDir "failure-$Mode.txt"
        if ($TimedOut) {
            Set-Content -LiteralPath $failFile -Encoding UTF8 -Value "Kit's $Mode run hit its $([int]($Timeout / 60))-minute limit and stopped before writing anything. Raise $TimeoutKey in the config if it keeps happening. Log: $Log"
        } else {
            Set-Content -LiteralPath $failFile -Value "Kit's $Mode run didn't finish (rc=$rc). Log: $Log" -Encoding UTF8
        }
        $null = Send-Brief $failFile $false
        Write-Log "== sent failure notice"
    }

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

    # Recompute the run and cost alerts with this run's outcome (the dashboard is rebuilt just below).
    Invoke-RunAlerts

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
$LockDir = Join-Path $LogDir ".run.lock"
$LockGuard = Join-Path $LogDir ".run.lock.guard"
$LockToken = "$PID.$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()).$(Get-Random)"
$LockWait = if ($Mode -eq "replay") { 0 } else { [int](Cfg "RUN_LOCK_WAIT" "1800") }
$LockStale = [int](Cfg "RUN_LOCK_STALE" "10800")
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
    return (($now - $started) -gt $LockStale)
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
function Enter-RunLock {   # under the guard: take the lock if it's free or stale, filled in before the guard is let go
    if (Test-Path -LiteralPath $LockDir) {
        if (-not (Test-LockStale)) { return $false }
        Remove-Item -LiteralPath $LockDir -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $LockDir) { return $false }
    }
    try { $null = New-Item -ItemType Directory -Path $LockDir -ErrorAction Stop } catch { return $false }
    Set-Content -LiteralPath (Join-Path $LockDir "token") -Value $LockToken -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $LockDir "pid") -Value $PID -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $LockDir "mode") -Value $Mode -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $LockDir "started") -Value ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -Encoding ASCII
    return $true
}
function Exit-RunLock {   # under the guard: remove the lock only while it's this run's
    if ((Get-LockFile "token") -eq $LockToken) { Remove-Item -LiteralPath $LockDir -Recurse -Force -ErrorAction SilentlyContinue }
    return $true
}
$got = 1
while ($true) {
    $got = Invoke-LockGuarded { Enter-RunLock }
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
    $null = Send-Brief $skipFile $false
    Write-Log "== sent skip notice"
    Invoke-RunAlerts
    exit 0
}
# From here on the lock is this run's; the finally at the end releases it.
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
                $dargs = @($deliver, "--mode", $RR, "--resend", $keptJob)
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
            Remove-Item -LiteralPath (Join-Path $KitHome "briefs\unsent-$RR.receipt.json") -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath $keptJob -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $u) { Move-Item -LiteralPath $u -Destination (Join-Path $KitHome "briefs\resent-$RR-$RD.txt") -Force }
            foreach ($side in @("work", "personal")) {
                $su = Join-Path $KitHome "briefs\unsent-$RR-$side.txt"
                if (Test-Path -LiteralPath $su) {
                    Move-Item -LiteralPath $su -Destination (Join-Path $KitHome "briefs\resent-$RR-$RD-$side.txt") -Force
                }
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
    $dash = Join-Path $KitHome ".install\shared\dashboard.py"
    $dpy = Resolve-Python
    if ($null -ne $dpy -and (Test-Path -LiteralPath $dash)) { & $dpy.Exe @($dpy.Args + @($dash)) *> $null }
    exit 0
}
if ($Mode -eq "morning" -or $Mode -eq "weekly") {
    $py = Resolve-Python
    if ($null -ne $py) {
        Invoke-StepHealth
        Invoke-StepAudit
        # Calendar cache (CALENDAR_CACHE, default on): keep a copy of the calendar while it answers, so
        # kit-degraded still has one (labelled "may be stale") when Outlook doesn't. kit-calcache stops the
        # calendar command after CALENDAR_CACHE_TIMEOUT seconds (90) and never fails the run. There's no
        # Outlook check or restart on Windows (kit-outlook is macOS only).
        $calcache = Join-Path $KitHome ".install\shared\bin\kit-calcache"
        if ((Cfg "CALENDAR_CACHE" "on") -ne "off" -and (Test-Path -LiteralPath $calcache)) {
            try {
                & $py.Exe @($py.Args + @($calcache, "save")) 2>&1 | ForEach-Object { Write-Log "$_" }
            } catch {
                Write-Log "== calendar cache not saved: $_"
            }
        }
    }
}

# Connector health (morning only): kit-connect test, with no read call and so no model cost, gives
# one PASS/FAIL line per server for the top of the brief. connector_health.py stops it after
# CONNECTOR_CHECK_TIMEOUT seconds (default 120) and never fails the run; CONNECTOR_CHECK="off" skips it.
# It keeps a history (briefs\connectors-history.jsonl), and when a server fails CONNECTOR_FAIL_STREAK
# mornings running (default 2) it adds one [work] queue item for the owner and raises the dashboard's
# connector-outage banner (briefs\connectors-alerts.json); a passing check clears it.
$ConnectLine = ""
$connHealth = Join-Path $ShareDir "connector_health.py"
if ($Mode -eq "morning" -and (Cfg "CONNECTOR_CHECK" "on") -ne "off" -and (Test-Path -LiteralPath $connHealth)) {
    Invoke-StepConnectors
}
# Open run and cost alerts for the top of the morning brief and the weekly review (recomputed now).
$AlertLines = ""
if ($Mode -eq "morning" -or $Mode -eq "weekly") {
    Invoke-StepAlerts
}

# Dates, renewals, and your own brief hooks, for their sections of the brief and the review: no model
# call. The morning run (not a test) also adds a to-do for each date or renewal that needs one.
if ($Mode -eq "morning" -or $Mode -eq "weekly") {
    $briefsDir = Join-Path $KitHome "briefs"
    $datesTxt = Join-Path $briefsDir "dates.txt"
    $renewTxt = Join-Path $briefsDir "renewals.txt"
    $missingTxt = Join-Path $briefsDir "renewals-missing.txt"
    Remove-Item -LiteralPath $datesTxt, $renewTxt, $missingTxt -Force -ErrorAction SilentlyContinue
    Get-ChildItem -LiteralPath $briefsDir -Filter "extra-*.txt" -File -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    $queueFlag = if ($Mode -eq "morning" -and $Test -eq "") { @("--queue") } else { @() }
    $binDir = Join-Path $KitHome ".install\shared\bin"
    $kitDates = Join-Path $binDir "kit-dates"
    $kitExpiry = Join-Path $binDir "kit-expiry"
    Invoke-StepDates $queueFlag
    Invoke-StepRenewals $queueFlag
    if ($Mode -eq "weekly" -and (Test-Path -LiteralPath (Join-Path $KitHome "expiry.json")) -and (Test-Path -LiteralPath $kitExpiry)) {
        $null = Invoke-KitPy $kitExpiry @("missing") 300 $missingTxt
    }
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
    # Connector sessions (MCP_WATCH, default on): kit-mcp-watch brief lists connectors whose session went stale or
    # whose sign-in lapsed in your Claude Code sessions in the last day, with how to reconnect. Nothing when all's well.
    $kitWatch = Join-Path $binDir "kit-mcp-watch"
    if ((Cfg "MCP_WATCH" "on") -ne "off" -and (Test-Path -LiteralPath $kitWatch)) {
        $watchTxt = Join-Path $briefsDir "extra-mcp-watch.txt"
        $wrc = Invoke-KitPy $kitWatch @("brief") 60 $watchTxt
        if ($wrc -ne 0 -or -not (Test-NonEmpty $watchTxt)) { Remove-Item -LiteralPath $watchTxt -Force -ErrorAction SilentlyContinue }
    }
    # Your how-to site (DOCSITE_REFRESH="on"; off by default): the morning run rebuilds it with kit-docsite, with no
    # model or connector call. The brief gets a line only when the build fails or the check finds something.
    $kitDocsite = Join-Path $binDir "kit-docsite"
    if ($Mode -eq "morning" -and (Cfg "DOCSITE_REFRESH" "off") -eq "on" -and (Test-Path -LiteralPath $kitDocsite)) {
        $docsiteTxt = Join-Path $briefsDir "extra-docsite.txt"
        $null = Invoke-KitPy $kitDocsite @("build", "--brief") 300 $docsiteTxt
        if (-not (Test-NonEmpty $docsiteTxt)) { Remove-Item -LiteralPath $docsiteTxt -Force -ErrorAction SilentlyContinue }
    }
    # Home upkeep (UPKEEP="on"; off by default): kit-upkeep lists what's due (filters, alarms, gutters, seasonal
    # checks) for the brief and, outside a test run, adds each due item to the to-do list. No model call.
    $kitUpkeep = Join-Path $binDir "kit-upkeep"
    if ($Mode -eq "morning" -and (Cfg "UPKEEP" "off") -eq "on" -and (Test-Path -LiteralPath $kitUpkeep)) {
        $upkeepTxt = Join-Path $briefsDir "extra-upkeep.txt"
        $upkeepArgs = @("due", "--brief")
        if (-not $Test) { $upkeepArgs += "--todos" }
        $null = Invoke-KitPy $kitUpkeep $upkeepArgs 60 $upkeepTxt
        if (-not (Test-NonEmpty $upkeepTxt)) { Remove-Item -LiteralPath $upkeepTxt -Force -ErrorAction SilentlyContinue }
    }
    # PPM Express pulse (PPMX_PULSE="on"; off by default): on PPMX_PULSE_DAY's morning brief (1, Monday, by
    # default), kit-ppmx pulse adds what changed in PPM Express since last week: projects that turned At Risk
    # or Critical, key dates that slipped, are overdue, or come due, and what else changed. Read only, no
    # model call, every line [work]. Time-limited by PPMX_PULSE_TIMEOUT (seconds, default 300).
    $kitPpmx = Join-Path $binDir "kit-ppmx"
    if ($Mode -eq "morning" -and (Cfg "PPMX_PULSE" "off") -eq "on" -and "$IsoDow" -eq (Cfg "PPMX_PULSE_DAY" "1") -and
        (Test-Path -LiteralPath $kitPpmx)) {
        $pulseTxt = Join-Path $briefsDir "extra-ppmx-pulse.txt"
        $prc = Invoke-KitPy $kitPpmx @("pulse", "--brief", "--save") ([int](Cfg "PPMX_PULSE_TIMEOUT" "300")) $pulseTxt
        if ($prc -ne 0 -or -not (Test-NonEmpty $pulseTxt)) { Remove-Item -LiteralPath $pulseTxt -Force -ErrorAction SilentlyContinue }
    }
    # Monthly architecture digest (ARCH_DIGEST="on"; off by default): on the first weekly review of each month
    # (day 1 to 7; ARCH_DIGEST_WHEN="every-run" runs it on every weekly review, for a test), kit-digest writes last
    # month's digest to briefs\digest-YYYY-MM.md for your edit (one already there is kept), and the review gets a
    # line pointing at it. No model call, [work]. Time-limited by ARCH_DIGEST_TIMEOUT (seconds, default 300).
    $kitDigest = Join-Path $binDir "kit-digest"
    if ($Mode -eq "weekly" -and (Cfg "ARCH_DIGEST" "off") -eq "on" -and (Test-Path -LiteralPath $kitDigest) -and
        ((Cfg "ARCH_DIGEST_WHEN" "first-week") -eq "every-run" -or (Get-Date).Day -le 7)) {
        $digestTxt = Join-Path $briefsDir "extra-arch-digest.txt"
        $drc = Invoke-KitPy $kitDigest @("--write", "--month", "last", "--brief") ([int](Cfg "ARCH_DIGEST_TIMEOUT" "300")) $digestTxt
        if ($drc -ne 0 -or -not (Test-NonEmpty $digestTxt)) { Remove-Item -LiteralPath $digestTxt -Force -ErrorAction SilentlyContinue }
    }
    # Technical debt (TECH_DEBT_BRIEF, default on): on the weekly review, when the library has a tech debt register,
    # kit-techdebt brief lists what's past its target date, accepted debt due a review, and the most pressing open
    # item. Nothing when nothing's due. No model call, [work].
    $kitDebt = Join-Path $binDir "kit-techdebt"
    if ($Mode -eq "weekly" -and (Cfg "TECH_DEBT_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitDebt)) {
        $debtTxt = Join-Path $briefsDir "extra-techdebt.txt"
        $trc = Invoke-KitPy $kitDebt @("brief", "weekly") 120 $debtTxt
        if ($trc -ne 0 -or -not (Test-NonEmpty $debtTxt)) { Remove-Item -LiteralPath $debtTxt -Force -ErrorAction SilentlyContinue }
    }
    # Template versions (TEMPLATE_CHECK_BRIEF, default on): on the weekly review, kit-templatecheck scan --brief lists
    # IA and GDS drafts built on a superseded template (the templates writing.md names; the Drift roots, else the
    # library root). Nothing when every draft is current or no template is set. Read-only, no model call, [work].
    $kitTpl = Join-Path $binDir "kit-templatecheck"
    if ($Mode -eq "weekly" -and (Cfg "TEMPLATE_CHECK_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitTpl)) {
        $tplTxt = Join-Path $briefsDir "extra-templates.txt"
        $tprc = Invoke-KitPy $kitTpl @("scan", "--brief") ([int](Cfg "TEMPLATE_CHECK_TIMEOUT" "300")) $tplTxt
        if ($tprc -ne 0 -or -not (Test-NonEmpty $tplTxt)) { Remove-Item -LiteralPath $tplTxt -Force -ErrorAction SilentlyContinue }
    }
    # Team feedback log (kit-feedback brief), when it has people on it: today's 1:1s with the prep command, who has
    # had no note in a while, and praise still to pass on once it's RECOGNIZE_AFTER_DAYS old; the weekly review adds
    # who hasn't been recognized in RECOGNIZE_EVERY_DAYS. Names and counts, every line [work], no "Text:" line.
    $kitFeedback = Join-Path $binDir "kit-feedback"
    if ((Test-Path -LiteralPath (Join-Path $KitHome "feedback\people.json")) -and (Test-Path -LiteralPath $kitFeedback)) {
        $fbTxt = Join-Path $briefsDir "extra-feedback.txt"
        $frc = Invoke-KitPy $kitFeedback @("brief", $Mode) 60 $fbTxt
        if ($frc -ne 0 -or -not (Test-NonEmpty $fbTxt)) { Remove-Item -LiteralPath $fbTxt -Force -ErrorAction SilentlyContinue }
    }
    # The author's desk (kit-author brief), when there are books or royalties on file: launch tasks due in the next
    # three days or overdue; the weekly review adds launches in the next 60 days and last month's royalties. Personal:
    # titled "(personal)", never [work], no "Text:" line. No model call.
    $kitAuthor = Join-Path $binDir "kit-author"
    $hasBooks = (Test-Path -LiteralPath (Join-Path $KitHome "author\books.json")) -or
                (Test-Path -LiteralPath (Join-Path $KitHome "author\royalties\ledger.json"))
    if ($hasBooks -and (Test-Path -LiteralPath $kitAuthor)) {
        $authorTxt = Join-Path $briefsDir "extra-author.txt"
        $arc = Invoke-KitPy $kitAuthor @("brief", $Mode) 60 $authorTxt
        if ($arc -ne 0 -or -not (Test-NonEmpty $authorTxt)) { Remove-Item -LiteralPath $authorTxt -Force -ErrorAction SilentlyContinue }
    }
    # Leave and travel (TIMEOFF_AUTO, default on; 1.8.15): on the morning run, kit-timeoff auto finds leave and travel
    # on your calendar in the next TIMEOFF_AUTO_DAYS (21) days and makes each one's time-off pack in briefs\ once
    # (drafts only: nothing is sent or set), and the brief says so; a reminder comes when the leave is 3 days off.
    # Dates only, never an event's title. Read-only on the calendar, no model call, [work].
    $kitTimeoff = Join-Path $binDir "kit-timeoff"
    if ($Mode -eq "morning" -and (Cfg "TIMEOFF_AUTO" "on") -ne "off" -and (Test-Path -LiteralPath $kitTimeoff)) {
        $toTxt = Join-Path $briefsDir "extra-timeoff.txt"
        $torc = Invoke-KitPy $kitTimeoff @("auto", "--write", "--brief") 180 $toTxt
        if ($torc -ne 0 -or -not (Test-NonEmpty $toTxt)) { Remove-Item -LiteralPath $toTxt -Force -ErrorAction SilentlyContinue }
    }
    # Review readiness (REVIEW_READINESS_BRIEF, default on; 1.8.17): on the morning run, the design and architecture
    # reviews on your calendar in the next REVIEW_READINESS_DAYS (14) days whose document isn't ready: its "ready for
    # ARB" score, the sign-offs still needed, and the cover check (kit-meetprep --reviews --brief). Nothing when every
    # review is ready. Read-only on the calendar and the library, no model call, [work].
    $kitMeetprep = Join-Path $binDir "kit-meetprep"
    if ($Mode -eq "morning" -and (Cfg "REVIEW_READINESS_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitMeetprep)) {
        $rrTxt = Join-Path $briefsDir "extra-review-readiness.txt"
        $rrrc = Invoke-KitPy $kitMeetprep @("--reviews", "--brief", "--days", (Cfg "REVIEW_READINESS_DAYS" "14")) 240 $rrTxt
        if ($rrrc -ne 0 -or -not (Test-NonEmpty $rrTxt)) { Remove-Item -LiteralPath $rrTxt -Force -ErrorAction SilentlyContinue }
    }
    # Meeting quorum (kit-meetprep --quorum, once memory\context\quorum.md names your decision meetings; 1.8.46): on the
    # morning run, the ones in the next week where a role the decision needs hasn't accepted. Roles only, never names.
    # Nothing when every one can decide. Read-only on the calendar, no model call, [work].
    if ($Mode -eq "morning" -and (Test-Path -LiteralPath (Join-Path $KitHome "memory\context\quorum.md")) -and
        (Test-Path -LiteralPath $kitMeetprep)) {
        $quTxt = Join-Path $briefsDir "extra-quorum.txt"
        $qurc = Invoke-KitPy $kitMeetprep @("--quorum", "--brief", "--days", "7") 120 $quTxt
        if ($qurc -ne 0 -or -not (Test-NonEmpty $quTxt)) { Remove-Item -LiteralPath $quTxt -Force -ErrorAction SilentlyContinue }
    }
    # Errands (kit-errands brief, once there are some; 1.8.46): on the morning run, the ones needed by today or tomorrow,
    # and any whose place won't open again before it's needed. Personal, never [work], no "Text:" line. No model call.
    $kitErrands = Join-Path $binDir "kit-errands"
    if ($Mode -eq "morning" -and (Test-Path -LiteralPath (Join-Path $KitHome "errands.json")) -and
        (Test-Path -LiteralPath $kitErrands)) {
        $erTxt = Join-Path $briefsDir "extra-errands.txt"
        $errc = Invoke-KitPy $kitErrands @("brief") 60 $erTxt
        if ($errc -ne 0 -or -not (Test-NonEmpty $erTxt)) { Remove-Item -LiteralPath $erTxt -Force -ErrorAction SilentlyContinue }
    }
    # Decision journal (DECISION_JOURNAL_BRIEF, default on; 1.8.15): on the weekly review, the decisions whose look-back
    # date has come: work ones ([work]) and personal ones ("(personal)") in sections of their own. No model call.
    $kitDj = Join-Path $binDir "kit-decision-journal"
    if ($Mode -eq "weekly" -and (Cfg "DECISION_JOURNAL_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitDj) -and
        (Test-Path -LiteralPath (Join-Path $KitHome "decision-journal\journal.md"))) {
        foreach ($side in @("work", "personal")) {
            $djTxt = Join-Path $briefsDir "extra-decisions-$side.txt"
            $djrc = Invoke-KitPy $kitDj @("due", "--brief", $side) 60 $djTxt
            if ($djrc -ne 0 -or -not (Test-NonEmpty $djTxt)) { Remove-Item -LiteralPath $djTxt -Force -ErrorAction SilentlyContinue }
        }
    }
    # Reference facts (FACTS_LIBRARY_BRIEF, default on; 1.8.15): on the weekly review, the reference library's facts
    # past their expiry or due within 30 days (kit-facts library due). Nothing when none are. No model call, [work].
    $kitFacts = Join-Path $binDir "kit-facts"
    if ($Mode -eq "weekly" -and (Cfg "FACTS_LIBRARY_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitFacts)) {
        $rfTxt = Join-Path $briefsDir "extra-reference-facts.txt"
        $rfrc = Invoke-KitPy $kitFacts @("library", "due", "--brief") 60 $rfTxt
        if ($rfrc -ne 0 -or -not (Test-NonEmpty $rfTxt)) { Remove-Item -LiteralPath $rfTxt -Force -ErrorAction SilentlyContinue }
    }
    # Loose ends (LOOSE_ENDS_WEEKLY, default on; 1.8.18): on the weekly review, kit-commitments sweep reads what you
    # typed in your own Claude Code sessions over the last week and proposes the things you said you'd do that aren't
    # on your list yet (in briefs\pending-commitments.md, for your yes in a session); the review lists the new ones.
    # Work ones are marked [work]. Never texted, no model call.
    $kitCommit = Join-Path $binDir "kit-commitments"
    if ($Mode -eq "weekly" -and (Cfg "LOOSE_ENDS_WEEKLY" "on") -ne "off" -and (Test-Path -LiteralPath $kitCommit)) {
        $env:LOOSE_ENDS_WORK_WORDS = Cfg "LOOSE_ENDS_WORK_WORDS" ""
        $env:LOOSE_ENDS_SKIP = Cfg "LOOSE_ENDS_SKIP" ""
        $leTxt = Join-Path $briefsDir "extra-loose-ends.txt"
        $lerc = Invoke-KitPy $kitCommit @("sweep", "--days", "7", "--write", "--brief") 120 $leTxt
        if ($lerc -ne 0 -or -not (Test-NonEmpty $leTxt)) { Remove-Item -LiteralPath $leTxt -Force -ErrorAction SilentlyContinue }
    }
    # What Kit can do now (WHATSNEW_MONTHLY, default on; 1.8.18): on the weekly review in the first week of the month,
    # kit-whatsnew writes last month's note to briefs\whatsnew-YYYY-MM.md, and the review lists the new things by
    # name. No model call.
    $kitNew = Join-Path $binDir "kit-whatsnew"
    if ($Mode -eq "weekly" -and (Cfg "WHATSNEW_MONTHLY" "on") -ne "off" -and (Get-Date).Day -le 7 -and
        (Test-Path -LiteralPath $kitNew)) {
        $wnTxt = Join-Path $briefsDir "extra-whatsnew.txt"
        $wnrc = Invoke-KitPy $kitNew @("--month", "last", "--write", "--brief") 60 $wnTxt
        if ($wnrc -ne 0 -or -not (Test-NonEmpty $wnTxt)) { Remove-Item -LiteralPath $wnTxt -Force -ErrorAction SilentlyContinue }
    }
    # Replies you owe (REPLIES_OWED_WEEKLY, default on; 1.8.23): on the weekly review, kit-heatmap lists who you owe a
    # reply, by person and how long: your approved meeting actions still open, and, when MAIL_INBOX_FILE and
    # MAIL_SENT_FILE name saved mail, messages that asked you something with no reply. Never texted, no model call,
    # [work].
    $mailIn = (Cfg "MAIL_INBOX_FILE" "") -replace '^~', $HOME
    $mailOut = (Cfg "MAIL_SENT_FILE" "") -replace '^~', $HOME
    $kitHeat = Join-Path $binDir "kit-heatmap"
    if ($Mode -eq "weekly" -and (Cfg "REPLIES_OWED_WEEKLY" "on") -ne "off" -and (Test-Path -LiteralPath $kitHeat)) {
        $hmTxt = Join-Path $briefsDir "extra-replies-owed.txt"
        $hmArgs = @()
        if ($mailIn -ne "" -and $mailOut -ne "") { $hmArgs = @("--inbox", $mailIn, "--sent", $mailOut) }
        $env:HEATMAP_HOT_DAYS = Cfg "HEATMAP_HOT_DAYS" "7"
        $hmrc = Invoke-KitPy $kitHeat ($hmArgs + @("--write", "--brief")) 120 $hmTxt
        if ($hmrc -ne 0 -or -not (Test-NonEmpty $hmTxt)) { Remove-Item -LiteralPath $hmTxt -Force -ErrorAction SilentlyContinue }
    }
    # Meeting actions done or open (MEETING_CLOSURE_WEEKLY, default on; 1.8.23): kit-closure marks each approved
    # meeting action likely done or still open from the saved mail and the project's documents. Nothing is ticked.
    $kitClose = Join-Path $binDir "kit-closure"
    $actLog = Join-Path $KitHome ".install\actions\log.jsonl"
    if ($Mode -eq "weekly" -and (Cfg "MEETING_CLOSURE_WEEKLY" "on") -ne "off" -and (Test-NonEmpty $actLog) -and
        (Test-Path -LiteralPath $kitClose)) {
        $mcTxt = Join-Path $briefsDir "extra-meeting-closure.txt"
        $mcArgs = @("list")
        if ($mailOut -ne "") { $mcArgs += @("--sent", $mailOut) }
        if ($mailIn -ne "") { $mcArgs += @("--inbox", $mailIn) }
        $mcrc = Invoke-KitPy $kitClose ($mcArgs + @("--write", "--brief")) 180 $mcTxt
        if ($mcrc -ne 0 -or -not (Test-NonEmpty $mcTxt)) { Remove-Item -LiteralPath $mcTxt -Force -ErrorAction SilentlyContinue }
    }
    # Dependency radar (DEPENDENCY_RADAR_BRIEF, default on; 1.8.23): the IAs and GDSs that depend on a platform
    # kit-lifecycle flags. Read-only, no model call, [work].
    $kitRadar = Join-Path $binDir "kit-depradar"
    if ($Mode -eq "weekly" -and (Cfg "DEPENDENCY_RADAR_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $kitRadar)) {
        $drTxt = Join-Path $briefsDir "extra-dependency-radar.txt"
        $drrc = Invoke-KitPy $kitRadar @("--write", "--brief") 300 $drTxt
        if ($drrc -ne 0 -or -not (Test-NonEmpty $drTxt)) { Remove-Item -LiteralPath $drTxt -Force -ErrorAction SilentlyContinue }
    }
    # Peer lessons (PEER_LESSONS_BRIEF, default on; 1.8.23): how many lessons other Kits share wait for your yes or no.
    $kitPeerL = Join-Path $binDir "kit-peer-lessons"
    $teamDb = Join-Path $KitHome ".install\cache\team.db"
    if ($Mode -eq "weekly" -and (Cfg "PEER_LESSONS_BRIEF" "on") -ne "off" -and (Test-Path -LiteralPath $teamDb) -and
        (Test-Path -LiteralPath $kitPeerL)) {
        $plTxt = Join-Path $briefsDir "extra-peer-lessons.txt"
        $plrc = Invoke-KitPy $kitPeerL @("brief") 60 $plTxt
        if ($plrc -ne 0 -or -not (Test-NonEmpty $plTxt)) { Remove-Item -LiteralPath $plTxt -Force -ErrorAction SilentlyContinue }
    }
    # Health trend (HEALTH_TREND_WEEKLY, default on; 1.8.23): the health score over the last 30 days and what moved it.
    $doctorPy = Join-Path $KitHome ".install\shared\doctor.py"
    if ($Mode -eq "weekly" -and (Cfg "HEALTH_TREND_WEEKLY" "on") -ne "off" -and (Test-Path -LiteralPath $doctorPy)) {
        $htTxt = Join-Path $briefsDir "extra-health-trend.txt"
        $htrc = Invoke-KitPy $doctorPy @("--trend", "--brief") 60 $htTxt
        if ($htrc -ne 0 -or -not (Test-NonEmpty $htTxt)) { Remove-Item -LiteralPath $htTxt -Force -ErrorAction SilentlyContinue }
    }
    # New-tool alarm (TOOLWATCH_SCAN, default weekly; 1.8.24): kit-toolwatch lists each MCP server's tools (never calling
    # one); a new tool that writes, sends, trades, or can't be told apart is held from every unattended run until you
    # approve it (kit-toolwatch approve). The permission list below reads the held tools. No model call.
    $kitTw = Join-Path $binDir "kit-toolwatch"
    $twScan = Cfg "TOOLWATCH_SCAN" "weekly"
    if ($twScan -ne "off" -and (Test-Path -LiteralPath $kitTw)) {
        if ($Mode -eq "weekly" -or $twScan -eq "daily") {
            $twrc = Invoke-KitPy $kitTw @("scan", "--quiet") 300
            if ($twrc -ne 0) { Write-Log "== $(Get-Date) kit-toolwatch scan failed (exit $twrc)" }
        }
        $twTxt = Join-Path $briefsDir "extra-toolwatch.txt"
        $twbrc = Invoke-KitPy $kitTw @("brief", $Mode) 60 $twTxt
        if ($twbrc -ne 0 -or -not (Test-NonEmpty $twTxt)) { Remove-Item -LiteralPath $twTxt -Force -ErrorAction SilentlyContinue }
    }
    # Personal-life page (LIFE_DASHBOARD, default off; 1.8.23): the morning and weekly runs rebuild life.html (kit-life).
    $kitLife = Join-Path $binDir "kit-life"
    if ((Cfg "LIFE_DASHBOARD" "off") -eq "on" -and (Test-Path -LiteralPath $kitLife)) {
        $lrc = Invoke-KitPy $kitLife @() 300
        if ($lrc -ne 0) { Write-Log "== $(Get-Date) kit-life failed (exit $lrc)" }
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
    if ("$env:KIT_REPLAY_MODEL".Trim() -eq "") { Complete-Run; exit 0 }
}
# Build the prompt (substitute {{OWNER}}) and the claude argument list.
$promptText = (Get-Content -LiteralPath $Prompt -Raw) -replace '\{\{OWNER\}\}', $OwnerName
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
    [void](Invoke-KitPy $kitBriefprep $bpArgs 240)
    $tuneTxt = Join-Path $KitHome "briefs\brief-tuning.txt"
    if (Test-NonEmpty $tuneTxt) {
        $promptText += "`n`n" + ((Get-Content -LiteralPath $tuneTxt -Raw -Encoding UTF8).Trim())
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
    $limitWarn = "" + (& $pyc.Exe @($pyc.Args + @($kitCost, "limit", "--brief")) 2>$null | Select-Object -First 1)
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
    "weekly"   { [int](Cfg "RUN_TIMEOUT_WEEKLY" "3000") }
    "worklist" { [int](Cfg "RUN_TIMEOUT_WORKLIST" "900") }
    default    { [int](Cfg "RUN_TIMEOUT" "1200") }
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
            "--prompt=$(Join-Path $ShareDir 'prompt-demand-refresh.md')", "--out=$demandOut")) 2>$null)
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
        "--prompt=$(Join-Path $ShareDir 'prompt-tickets.md')", "--out=$ticketOut")) 2>$null)
    $first = if ($ticketLines.Count -gt 0) { "$($ticketLines[0])".Trim() } else { "skip (ticket_watch.py failed)" }
    if ($first -eq "on") {
        $ticketRules = @($ticketLines | Select-Object -Skip 1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne "" })
        Write-Log "== $(Get-Date) morning: ticket watcher on ($(Cfg 'TICKET_SERVER' ''), $($ticketRules.Count) allowed-tool rules added)"
    } else {
        Write-Log "== $(Get-Date) morning: ticket watcher $first"
    }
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
        "--prompt=$(Join-Path $ShareDir 'prompt-reg-watch.md')", "--out=$regWatchOut")) 2>$null)
    $first = if ($regWatchLines.Count -gt 0) { "$($regWatchLines[0])".Trim() } else { "skip (reg_watch.py failed)" }
    if ($first -eq "on") {
        $regWatchRules = @($regWatchLines | Select-Object -Skip 1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne "" })
        Write-Log "== $(Get-Date) weekly: regulatory watch on ($($regWatchRules.Count) allowed-tool rules added)"
    } elseif ($first -ne "not-due") {
        Write-Log "== $(Get-Date) weekly: regulatory watch $first"
    }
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
        $null = Send-Brief $failFile $false
        Write-Log "== sent failure notice"
        Invoke-RunAlerts
        $null = Invoke-LockGuarded { Exit-RunLock }   # this run's lock
        $OwnLock = $false
        exit 0
    }
}
# A run id tags this run's claude process, so a run that hits its time limit can be found and
# stopped (stopping the PowerShell job alone leaves the claude process running).
$RunId = "kit-$Mode-" + [guid]::NewGuid().ToString("N")
$promptText += "`n`n(Run id: $RunId. Ignore this line.)"
# JSON output carries the text result plus the run's estimated cost; kit-cost writes the text to
# the log and the cost to the ledger.
$claudeArgs  = @("-p", $promptText, "--output-format", "json", "--allowedTools") + $allowed + @("--disallowedTools") + $denied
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
        param($claudeArgs, $workDir, $outFile, $errFile)
        Set-Location -LiteralPath $workDir
        & claude @claudeArgs 1> $outFile 2> $errFile
        exit $LASTEXITCODE
    } -ArgumentList $claudeArgs, $KitHome, $RunOut, $RunErr
    # Note: -ArgumentList unrolls one level, so the claudeArgs array arrives intact as param 1.

    if (Wait-Job $job -Timeout $Timeout) {
        $null = Receive-Job $job -ErrorAction SilentlyContinue
        $script:rc = if ($null -ne $job.ChildJobs[0].JobStateInfo.Reason) { 1 } else { 0 }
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
        $hit = "$(& $pyc.Exe @($pyc.Args + @($kitLimits, 'detect', '--source', $Mode, $RunErr, $RunOut)) 2>$null | Select-Object -First 1)"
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
    $netLimit = [int](Cfg "CONNECTION_WAIT" "300")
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
$hasText1 = (Test-Path -LiteralPath $Text) -and ((Get-Item -LiteralPath $Text).Length -gt 0)
if (-not $script:TimedOut -and -not $hasText1 -and (Cfg "RETRY_ON" "on") -ne "off") {
    $why = Get-TransientReason
    if ($why -ne "") {
        Write-Log "== $(Get-Date) retrying $Mode after transient failure ($why)"
        Start-Sleep -Seconds ([int](Cfg "RETRY_DELAY" "120"))
        Invoke-ClaudeOnce
    }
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

Complete-Run
} finally {
    # Release the lock only if this run took it, and only while it's still this run's.
    if ($OwnLock) { $null = Invoke-LockGuarded { Exit-RunLock } }
}

exit 0
