# preflight.ps1: before Kit's scheduled runs, check that Claude Code can run and that each connector
# named in PREFLIGHT_CONNECTORS (config) is signed in. Each problem reaches the owner once per lapse,
# through deliver.py, so there's time to fix it before the runs fail. Port of the Mac preflight.sh;
# register-tasks.ps1 registers it as "Kit Login Check" at 06:45 and 15:45.
#
# Not yet run on a real Windows machine (CI checks that it parses); try it by hand once before relying on it.
#
# Long-lived login (optional): put a token from `claude setup-token` in the user environment variable
# CLAUDE_CODE_OAUTH_TOKEN (setx CLAUDE_CODE_OAUTH_TOKEN "<token>"); run.ps1 and this check inherit it.

$KitHome  = Join-Path $env:USERPROFILE "Claude\Agents\kit"
$ShareDir = Join-Path $KitHome ".install\shared\morning"
$LogDir   = Join-Path $KitHome ".install\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "preflight.log"

function Write-Line([string]$msg) {
    Add-Content -LiteralPath $Log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm') $msg" -Encoding UTF8
}

# The same config file run.ps1 reads: KEY="value" lines.
$Cfg = @{}
$cfgPath = Join-Path $ShareDir "config"
if (Test-Path -LiteralPath $cfgPath) {
    foreach ($line in Get-Content -LiteralPath $cfgPath -Encoding UTF8) {
        if ($line -match '^\s*([A-Z_][A-Z0-9_]*)="?(.*?)"?\s*$') { $Cfg[$Matches[1]] = $Matches[2] }
    }
}

# Python runs in UTF-8 mode here too, as in run.ps1 and the command shims.
$env:PYTHONUTF8 = "1"
function Resolve-Python {
    if (Get-Command py -ErrorAction SilentlyContinue)     { return @{ Exe = "py";     Args = @("-3") } }
    if (Get-Command python -ErrorAction SilentlyContinue) { return @{ Exe = "python"; Args = @() } }
    return $null
}

# Deliver a message once per lapse; the state file marks it sent.
function Send-Notice([string]$stateFile, [string]$message) {
    if (Test-Path -LiteralPath $stateFile) { return }
    $py = Resolve-Python
    $deliver = Join-Path $KitHome ".install\shared\deliver.py"
    if ($null -eq $py -or -not (Test-Path -LiteralPath $deliver)) {
        Write-Line "can't deliver (Python or deliver.py not found): $message"
        return
    }
    $tmp = Join-Path $LogDir ".preflight-msg.txt"
    Set-Content -LiteralPath $tmp -Value $message -Encoding UTF8
    & $py.Exe @($py.Args + @($deliver, "--mode", "preflight", "--text", $tmp)) 2>&1 |
        ForEach-Object { Add-Content -LiteralPath $Log -Value "$_" -Encoding UTF8 }
    if ($LASTEXITCODE -eq 0) { Set-Content -LiteralPath $stateFile -Value (Get-Date) -Encoding UTF8 }
    Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue
}

# Run claude with a time limit in a background job; returns its output plus an "RC=<code>" line.
function Invoke-Claude([string[]]$ArgList, [int]$Seconds) {
    $job = Start-Job -ScriptBlock {
        param($a)
        Set-Location $env:TEMP
        $o = & claude @a 2>&1 | Out-String
        "$o`nRC=$LASTEXITCODE"
    } -ArgumentList (, $ArgList)
    if (Wait-Job $job -Timeout $Seconds) { $out = Receive-Job $job | Out-String }
    else { Stop-Job $job; $out = "timed out after $Seconds s`nRC=124" }
    Remove-Job $job -Force
    return $out
}

# 1. Claude Code: one tiny headless call, the same path the scheduled runs use. It's a paid call, so it
# asks for JSON output and goes in the cost ledger (kit-cost, mode "preflight") like every scheduled run.
# While a usage limit is recorded (kit_limits.py), the call is skipped until the reset; when the reset
# time is unknown, it runs once a day to test whether access is back (check --probe).
$kitLimits = Join-Path $KitHome ".install\shared\kit_limits.py"
$limitOn = ("" + $Cfg["USAGE_LIMIT_GUARD"]) -ne "off"
$limitMark = Join-Path $LogDir "usage-limit-notified"
$pyl = Resolve-Python
$limitState = "ok"
if ($limitOn -and $null -ne $pyl -and (Test-Path -LiteralPath $kitLimits)) {
    $limitState = (("" + (& $pyl.Exe @($pyl.Args + @($kitLimits, "check", "--probe")) 2>$null | Select-Object -First 1)) -split ' ')[0]
}
if ($limitState -eq "limited") {
    $when = "" + (& $pyl.Exe @($pyl.Args + @($kitLimits, "when")) 2>$null | Select-Object -First 1)
    Write-Line "login check skipped: Claude usage limit recorded (access returns $when)"
    $msg = "" + (& $pyl.Exe @($pyl.Args + @($kitLimits, "notice")) 2>$null | Select-Object -First 1)
    if ($msg.Trim() -ne "") { Send-Notice $limitMark $msg }
} else {
$outFile = Join-Path $LogDir ".preflight-$PID.json"
$errFile = Join-Path $LogDir ".preflight-$PID.err"
$job = Start-Job -ScriptBlock {
    param($a, $o, $e)
    Set-Location ([System.IO.Path]::GetTempPath())
    # Written as UTF-8 here: Windows PowerShell 5.1's own "1> file" writes UTF-16, which kit-cost can't read as JSON (1.9.13).
    $utf8 = New-Object System.Text.UTF8Encoding $false
    try { [Console]::OutputEncoding = $utf8 } catch { }
    $said = & claude @a 2> $e
    $code = $LASTEXITCODE
    [System.IO.File]::WriteAllText($o, ((@($said) -join "`n") + "`n"), $utf8)
    if (Test-Path -LiteralPath $e) { [System.IO.File]::WriteAllText($e, "$(Get-Content -LiteralPath $e -Raw)", $utf8) }
    $code
} -ArgumentList @("-p", "Reply with the single word OK.", "--model", "haiku", "--max-turns", "1",
                  "--output-format", "json"), $outFile, $errFile
$rc = 124
if (Wait-Job $job -Timeout 120) {
    $got = Receive-Job $job | Select-Object -Last 1
    $rc = if ("$got" -match '^-?\d+$') { [int]"$got" } else { 1 }
} else {
    Stop-Job $job
}
Remove-Job $job -Force
$kitCost = Join-Path $KitHome ".install\shared\bin\kit-cost"
$pyc = Resolve-Python
if ($null -ne $pyc -and (Test-Path -LiteralPath $kitCost) -and (Test-Path -LiteralPath $outFile)) {
    & $pyc.Exe @($pyc.Args + @($kitCost, "record", "--mode", "preflight", "--rc", "$rc", "--json-file", $outFile)) 2>&1 |
        Out-Null
}
$out = ""
foreach ($f in @($outFile, $errFile)) {
    if (Test-Path -LiteralPath $f) { $out += (Get-Content -LiteralPath $f -Raw -Encoding UTF8 -ErrorAction SilentlyContinue) + "`n" }
}
if ($rc -eq 124) { $out += "timed out after 120 s`n" }
$out += "RC=$rc"
$limitHit = ""
if ($limitOn -and $null -ne $pyl -and (Test-Path -LiteralPath $kitLimits) -and $rc -ne 0) {
    $limitHit = "" + (& $pyl.Exe @($pyl.Args + @($kitLimits, "detect", "--source", "preflight", $outFile, $errFile)) 2>$null | Select-Object -First 1)
}
Remove-Item -LiteralPath $outFile, $errFile -Force -ErrorAction SilentlyContinue
$first = (($out -split "`r?`n") | Where-Object { $_ -and $_ -notmatch '^RC=' } | Select-Object -First 1)
$lapsed = Join-Path $LogDir "login-lapsed"
if ($limitHit -ne "") {
    Write-Line "Claude usage limit reached ($limitHit): scheduled runs stand down until it resets"
    $msg = "" + (& $pyl.Exe @($pyl.Args + @($kitLimits, "notice")) 2>$null | Select-Object -First 1)
    if ($msg.Trim() -ne "") { Send-Notice $limitMark $msg }
} elseif ($rc -eq 0 -and $out -match "\bOK\b") {
    Write-Line "login ok"
    if ($null -ne $pyl -and (Test-Path -LiteralPath $kitLimits) -and (Test-Path -LiteralPath (Join-Path $LogDir "usage-limit.json"))) {
        & $pyl.Exe @($pyl.Args + @($kitLimits, "success", "--source", "preflight")) 2>$null | Out-Null
        Write-Line "usage limit cleared"
    }
    if (Test-Path -LiteralPath $lapsed) { Remove-Item -LiteralPath $lapsed; Write-Line "login restored" }
} elseif ($out -match "(?i)not logged in|/login|oauth|invalid api key|authenticat") {
    Write-Line "LOGGED OUT: $first"
    Send-Notice $lapsed ("Kit · Claude Code is logged out, so Kit's scheduled runs will fail. " +
                         "To fix it at the computer: open a terminal, run claude, and type /login.")
} else {
    Write-Line "login check inconclusive: $first"
}
}

# 2. Connectors that need the owner's sign-in now and then (OAuth), from PREFLIGHT_CONNECTORS.
$names = ("" + $Cfg["PREFLIGHT_CONNECTORS"]) -split '\s+' | Where-Object { $_ }
foreach ($c in $names) {
    $st = Invoke-Claude @("mcp", "get", $c) 60
    $state = Join-Path $LogDir "signin-$c"
    if ($st -match "(?i)needs authentication") {
        Write-Line "$c connector needs sign-in"
        Send-Notice $state ("Kit · The $c connector needs you to sign in. At the computer: run claude, " +
                            "type /mcp, choose $c, and authenticate.")
    } elseif ($st -match "(?i)connected") {
        Remove-Item -LiteralPath $state -ErrorAction SilentlyContinue
    }
}

# Kit's own heavy jobs that waited while this computer was on battery (kit-power; 1.8.48): run now that it's plugged in,
# apart from this check. Nothing when none waited, or it's still on battery.
$kitPower = Join-Path $KitHome ".install\shared\bin\kit-power"
$powerState = Join-Path $KitHome ".install\state\power.json"
if ((Test-Path -LiteralPath $powerState) -and (Test-Path -LiteralPath $kitPower)) {
    $py = Resolve-Python
    if ($py) { Start-Process -FilePath $py.Exe -ArgumentList (@($py.Args) + @("`"$kitPower`"", "resume")) -WindowStyle Hidden | Out-Null }
}
exit 0
