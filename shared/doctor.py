#!/usr/bin/env python3
"""Kit's health check.

  python3 ~/Claude/Agents/kit/.install/shared/doctor.py             full report
  python3 ~/Claude/Agents/kit/.install/shared/doctor.py --brief     problems only, one per line
  python3 ~/Claude/Agents/kit/.install/shared/doctor.py --servers   also start each MCP server (slow)
  python3 ~/Claude/Agents/kit/.install/shared/doctor.py --readiness [--json]
                                     agent readiness: no known limit, limits, blocked, and why by cause
                                     (the source for readiness figures in documents; KIT_DIR overrides
                                     the Kit folder). Read-only.
  python3 ~/Claude/Agents/kit/.install/shared/doctor.py --score [--json]
                                     the one-number health score on the dashboard's badge (0 to 100:
                                     connectors, runs, audit, setup) and where it lost points; it keeps
                                     today's score for the trend (--no-record: it doesn't)
  python3 ~/Claude/Agents/kit/.install/shared/doctor.py --trend [--days 30] [--json] [--brief]
                                     the score over the last 30 days and what moved it: each part's changes of
                                     2 points or more, with the problems that came or went (1.8.23)

Exits 1 when anything fails. Warnings don't fail the check.
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_logs  # noqa: E402
import kit_day  # noqa: E402
import kit_save  # noqa: E402
try:            # the configuration files' schemas (shared/schema/), beside this file
    import kit_schema
    SCHEMA_ERROR = ""
except Exception as _e:  # noqa: BLE001  (reported by check_config_files rather than stopping the health check)
    kit_schema, SCHEMA_ERROR = None, f"kit_schema.py can't be loaded ({type(_e).__name__}: {_e})"

HOME = pathlib.Path.home()
KIT = HOME / "Claude/Agents/kit"
MEM = KIT / "memory"
LOGS = KIT / ".install/logs"
LABELS = ["morning", "open", "weekly", "worklist", "eod", "meetprep", "backup", "sync", "scalper", "guard", "journal", "preflight", "catchup", "scorecard", "letters", "offsite", "selftest"]
ORDER_TOOLS = [
    "mcp__robinhood-local__rh_place_order", "mcp__tastytrade__place_order",
    "mcp__tastytrade__place_complex_order", "mcp__tastytrade__replace_order",
    "mcp__tastytrade__cancel_order", "mcp__tastytrade__cancel_all_orders",
    "mcp__tastytrade__cancel_complex_order", "mcp__alpaca",
]
SECRET_PATTERNS = [
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\bsk-[A-Za-z0-9_-]{20,}", "API key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS key"),
    (r"\bxox[abprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "Social Security number"),
    (r"\b\d{12,19}\b", "account or card number"),
]
results = []


def add(level, name, detail=""):
    results.append((level, name, detail))


def _secrets():
    """kit_secrets, beside this file: where a named credential is, by name only."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import kit_secrets
    return kit_secrets


def check(cond, name, good, bad, level="FAIL"):
    add("ok", name, good) if cond else add(level, name, bad)


def label(name):
    return f"com.{os.environ.get('USER', 'user')}.kit.{name}"


def run(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def check_import():
    p = HOME / ".claude/CLAUDE.md"
    t = p.read_text(encoding="utf-8") if p.exists() else ""
    check("@~/Claude/Agents/kit/KIT.md" in t, "Kit loads in Claude Code",
          "import line present", "import line missing from ~/.claude/CLAUDE.md; re-run the installer")


def configured_servers():
    """The names of the MCP servers set up in ~/.claude.json, for you or for one project; None when that can't be told."""
    try:
        d = json.loads((HOME / ".claude.json").read_text(encoding="utf-8-sig"))
        return {n for part in [d, *(d.get("projects") or {}).values()] for n in (part.get("mcpServers") or {})}
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def order_tools_open(perm, servers):
    """The order tools with nothing to stop them (1.9.13): the server is set up here, and neither the tool nor its whole server is on ask or
    deny, which is stronger still. With the servers unknown (None), every one counts."""
    held = set(perm.get("ask") or []) | set(perm.get("deny") or [])
    out = []
    for t in ORDER_TOOLS:
        server = t.split("__")[1]
        if (servers is None or server in servers) and not held & {t, f"mcp__{server}", f"mcp__{server}__*"}:
            out.append(t)
    return out


def check_settings():
    p = HOME / ".claude/settings.json"
    try:
        s = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as e:  # noqa: BLE001
        add("FAIL", "Claude Code settings", f"can't read {p}: {e}")
        return
    perm = s.get("permissions", {})
    allow = perm.get("allow", [])
    check(any(r.startswith("Read(") and "Claude/Agents/kit" in r for r in allow),
          "Kit can read its notes", "allowed", "no Read rule for Kit's folder")
    check(any(r.startswith("Edit(") and "Claude/Agents/kit/memory" in r for r in allow),
          "Kit can save notes", "allowed", "no Edit rule for Kit's memory")
    loose = [t for t in ORDER_TOOLS if t in allow]
    check(not loose, "Order tools ask first", "none pre-approved",
          "pre-approved without asking: " + ", ".join(loose))
    missing = order_tools_open(perm, configured_servers())
    if missing:
        add("warn", "Order tools on ask", "no explicit ask rule for: " + ", ".join(missing))


def _run_config():
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return dict(kit_runconfig.read(KIT / ".install/shared/morning/config"))


def check_policy_drift(files=None):
    """The policy drift test (kit_policy_drift, also kit-permissions drift): warn when an ask rule can be got round
    silently. A model of Claude Code's matching; read only (kit-permissions drift refreshes the health score's copy)."""
    if _run_config().get("POLICY_DRIFT", "on").strip().lower() == "off":
        add("ok", "Ask rules fire when chained or wrapped", "not checked (POLICY_DRIFT is off)")
        return
    import kit_policy_drift as pd
    report = pd.check(files, kit=KIT)
    level, detail = pd.doctor_line(report)
    add(level, "Ask rules fire when chained or wrapped", detail)


def check_index():
    problems, orphans = [], []
    listed = set()
    for ix in [MEM / "INDEX.md", MEM / "personal/INDEX.md"]:
        if not ix.exists():
            if ix.parent.name == "personal":     # optional until there are personal notes to index
                add("warn", "Personal notes index", "memory/personal/INDEX.md is missing; re-run the installer "
                    "to add it")
            else:
                problems.append(f"{ix.relative_to(KIT).as_posix()} missing")
            continue
        for path in re.findall(r"^- `([^`]+)`", ix.read_text(encoding="utf-8"), re.M):
            listed.add(path)
            if not (MEM / path).exists():
                problems.append(f"{path} is indexed but missing")
    for f in MEM.rglob("*.md"):
        rel = f.relative_to(MEM).as_posix()
        if rel not in listed and rel not in ("INDEX.md", "personal/INDEX.md"):
            orphans.append(rel)
    check(not problems, "Memory index", "every indexed note exists", "; ".join(problems))
    if orphans:
        add("warn", "Unindexed notes", ", ".join(sorted(orphans)))


def check_jobs():
    if os.name == "nt":
        return check_tasks()
    if sys.platform != "darwin":
        return                                   # launchd is macOS only
    uid = os.getuid()
    for name in LABELS:
        plist = HOME / f"Library/LaunchAgents/{label(name)}.plist"
        if not plist.exists():
            continue
        code, _ = run(["launchctl", "print", f"gui/{uid}/{label(name)}"])
        check(code == 0, f"Scheduled {name} run", "loaded",
              f"not loaded; run: launchctl bootstrap gui/$(id -u) {plist}")


def check_lock_guard(zsh="/bin/zsh"):
    """macOS: the runner takes its one-run-at-a-time lock under zsystem flock, from zsh/system. Since 1.8.6 a run
    whose zsh can't load it doesn't start (the morning brief is written without a model), so say so here. The
    check starts zsh the way launchd does (it reads /etc/zshenv and ~/.zshenv, as run.sh does)."""
    if sys.platform != "darwin" and not os.environ.get("KIT_TEST_LOCK_GUARD"):
        return
    if not os.path.exists(zsh):
        add("FAIL", "Run lock guard", f"{zsh} is missing, so the scheduled runs can't start")
        return
    code, out = run([zsh, "-c", "zmodload zsh/system && zsystem supports flock"], timeout=15)
    check(code == 0, "Run lock guard", "zsh/system loads (zsystem flock)",
          f"{zsh} can't load zsh/system (zsystem flock), so scheduled runs don't start and the morning brief is "
          "written without a model. Check that it's Apple's zsh (zsh --version) and that ~/.zshenv doesn't change "
          "module_path" + (f" ({out.strip().splitlines()[-1][:120]})" if out.strip() else ""))


def check_tasks():
    """Windows: Kit's scheduled tasks (Task Scheduler folder \\Kit\\, from register-tasks.ps1); a disabled one warns."""
    import csv
    import io
    code, out = run(["schtasks", "/Query", "/FO", "CSV", "/NH"])
    if code != 0:
        return
    for row in csv.reader(io.StringIO(out)):
        if len(row) >= 3 and row[0].startswith("\\Kit\\"):
            name, status = row[0].rsplit("\\", 1)[-1], row[2].strip()
            check(status.lower() != "disabled", f"Scheduled task {name}", status or "ready",
                  "disabled; enable it in Task Scheduler (folder Kit), or run "
                  "platform\\windows\\morning\\register-tasks.ps1 again", "warn")


def check_runs():
    now = dt.datetime.now()
    issues = []
    for back in range(0, 4):
        day = (now - dt.timedelta(days=back)).date()
        log = LOGS / f"{day:%Y-%m-%d}.log"
        if not log.exists():
            continue
        mode = None
        for line in log.read_text(errors="ignore", encoding="utf-8").splitlines():
            m = re.match(r"== .* start (\w+)?\s*(\[Test\])?", line)
            e = re.match(r"== .* end (\w+) rc=", line)
            if m:
                mode = (m.group(1) or "morning") + (" test" if m.group(2) else "")
            elif e:
                # Delivery lines follow the run that just ended; runs can overlap, so the end line,
                # not the last start line, says whose delivery comes next.
                mode = e.group(1)
            elif line.startswith("== text failed") and mode:
                issues.append(f"{day:%a %d-%b} {mode}: text didn't send")
            elif line.startswith(("== sent failure notice", "== delivery failed: the failure notice")) and mode:
                issues.append(f"{day:%a %d-%b} {mode}: run didn't finish")
            elif line.startswith("== delivered") and mode:
                # A later run of the same kind that day succeeded, so drop that day's failure for it.
                issues = [i for i in issues if i != f"{day:%a %d-%b} {mode}: run didn't finish"]
    check(not issues, "Recent runs", "texts delivered", "; ".join(issues[:4]), level="warn")
    unsent = sorted((KIT / "briefs").glob("unsent-*.txt"))
    if unsent:
        add("warn", "Unsent texts", ", ".join(p.name for p in unsent))
    if now.weekday() < 5 and now.hour * 60 + now.minute > 8 * 60 + 15:
        today = LOGS / f"{now:%Y-%m-%d}.log"
        ran = today.exists() and re.search(r"start (morning|\s)", today.read_text(errors="ignore", encoding="utf-8"))
        check(bool(ran), "Today's morning run", "ran", "hasn't run yet; was the computer asleep?", "warn")


def check_tokens():
    tok = HOME / ".etrade/tokens.pickle"
    if tok.exists():
        midnight = dt.datetime.combine(kit_day.today(), dt.time())
        fresh = dt.datetime.fromtimestamp(tok.stat().st_mtime) >= midnight
        check(fresh, "E*TRADE login", "renewed today",
              "token is from before midnight, so the SPX print stays down until you renew it",
              "warn")


def check_expiry():
    """kit-expiry --check --health: Kit's own items in ~/Claude/Agents/kit/expiry.json (logins, tokens,
    keys, domains, certificates) that have expired or are close. Personal and work renewals (licenses,
    documents, policies) go in the brief's Renewals section instead (kit-expiry brief)."""
    import subprocess, sys as _sys
    tool = KIT / ".install/shared/bin/kit-expiry"
    if not tool.exists() or not (KIT / "expiry.json").exists():
        return
    try:
        r = subprocess.run([_sys.executable, str(tool), "--check", "--health"], capture_output=True, text=True, timeout=180)
        out = r.stdout
    except subprocess.TimeoutExpired:
        add("warn", "Expiry list", "lookups timed out")
        return
    rows = [l for l in out.splitlines() if l.split() and l.split()[0] in ("EXPIRED", "SOON", "UNKNOWN")]
    short = lambda l: " ".join(l.split()[1:]).split("  renew:")[0][:110]
    expired = [short(l) for l in rows if l.startswith("EXPIRED")]
    soon = [short(l) for l in rows if not l.startswith("EXPIRED")]
    if expired:
        add("FAIL", "Expired", "; ".join(expired[:3]) + " (see: kit-expiry)")
    if soon:
        add("warn", "Expiring soon", "; ".join(soon[:3]) + " (see: kit-expiry)")
    if not rows and r.returncode:                          # a list it couldn't read isn't one with nothing due (1.10)
        add("warn", "Expiry list", "couldn't be checked (see: kit-expiry --check)")
    elif not rows:
        add("ok", "Expiry list", "nothing expiring soon")


def check_textback():
    """When texting Kit back is on (TEXTBACK in the config), its reader needs Full Disk Access and its
    loop should have checked for texts in the last few minutes."""
    import json as _json
    cfg = KIT / ".install/shared/morning/config"
    if not cfg.exists() or not re.search(r'^TEXTBACK="?on"?\s*$', cfg.read_text(errors="ignore", encoding="utf-8"), re.M):
        return
    try:
        st = _json.loads((KIT / ".install/textback/state.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        add("warn", "Texting Kit", "hasn't run yet (see: kit-textback status)")
        return
    if st.get("access_problem"):
        add("warn", "Texting Kit", "KitMessages needs Full Disk Access (System Settings > Privacy & Security)")
        return
    if not isinstance(st.get("last_check"), (int, float)) or not st["last_check"]:      # it was said as millions of minutes ago (1.10)
        add("warn", "Texting Kit", "hasn't run yet (see: kit-textback status)")
        return
    age = dt.datetime.now().timestamp() - st["last_check"]
    check(age < 900, "Texting Kit", "listening", f"no check for {int(age // 60)} min (see: kit-textback status)", "warn")


# Path-type setup fields and what reads them. Every reader takes a value only when it starts with a
# backticked path ("- **Field:** `path` ..."): a line that names the path later ("the register at
# `x.md`") reads as not set, and a backticked placeholder (`<library root>/...`) is read as it stands.
def _schema_path_fields():
    """[(file, field, who reads it)] for the setup files' path fields the schema names a reader for
    (setup.schema.json: x-kit value kind "path" and "read_by")."""
    try:
        defs = kit_schema.load("setup").get("$defs") or {}
    except Exception:  # noqa: BLE001  (no schema: check_config_files says so)
        kit_logs.note()
        return ()
    out = []
    for fname, spec in defs.items():
        for field, fs in (spec.get("properties") or {}).items():
            x = kit_schema.xkit(fs)
            if (x.get("value") or {}).get("kind") == "path" and x.get("read_by"):
                out.append((fname, field, x["read_by"]))
    return tuple(out)


SETUP_PATH_FIELDS = _schema_path_fields() if kit_schema else ()
# A value that starts like this is unset on purpose (the shipped "optional. ... Default: `...`" lines).
SETUP_UNSET = re.compile(r"^[_*`]*(?:not set|optional|none)\b", re.I)


def setup_path_problems(context=None):
    """[(file, field, problem)] for path fields in the setup files that look set but won't be read the way
    they're written: a value that doesn't start with a backticked path but has one later (read as not set),
    or one that starts with a backticked <placeholder> (read literally). Values that start with "not set",
    "optional", or "none" are unset on purpose and pass."""
    context = pathlib.Path(context or MEM / "context")
    out = []
    for name, field, reader in SETUP_PATH_FIELDS:
        text = _read(context / name)
        m = re.search(r"^- \*\*" + re.escape(field) + r":\*\*[ \t]*(.*)$", text or "", re.M)
        if not m:
            continue
        value = m.group(1).strip()
        if not value or SETUP_UNSET.match(value):
            continue
        first = re.match(r"`([^`]*)`", value)
        if first:
            if re.match(r"\s*<[^>]+>", first.group(1)):
                out.append((name, field, f"starts with the placeholder `{first.group(1)[:60]}`, which {reader} "
                            "reads as it stands; write the real path (relative to the library root, or in full)"))
        elif "`" in value:
            out.append((name, field, f"doesn't start with a backticked path, so {reader} reads it as not set; "
                        f"put the path first: - **{field}:** `path`"))
    return out


def check_setup_paths(context=None):
    problems = setup_path_problems(context)
    if problems:
        add("warn", "Setup paths", "; ".join(f"{n} {f}: {p}" for n, f, p in problems))
    else:
        add("ok", "Setup paths", "every path field set in memory/context reads as written")


def check_config_files():
    """The run config, the setup files, and the JSON configs against their schemas (shared/schema/); `kit-schema check`
    lists every finding. Keys and fields only, never a value."""
    if kit_schema is None:
        add("warn", "Configuration files", f"not checked: {SCHEMA_ERROR}")
        return
    found = kit_schema.check(KIT)
    if not found:
        add("ok", "Configuration files", f"{len(kit_schema.checked_files(KIT))} match their schemas (the run config, "
            "the setup files, and the JSON configs)")
        return
    shown = "; ".join(kit_schema.describe(p) for p in found[:4])
    more = f"; and {len(found) - 4} more" if len(found) > 4 else ""
    add("warn", "Configuration files", f"{len(found)} problem(s): {shown}{more} (kit-schema check lists them)")


def check_library():
    """When collections are set up (kit-library), the catalog should be fresh, its PDF reader built, and
    nothing stuck waiting to be delivered to the output folder."""
    import subprocess, sys as _sys
    tool = KIT / ".install/shared/bin/kit-library"
    if not tool.exists() or not (KIT / "library/collections.json").exists():
        return
    try:
        out = subprocess.run([_sys.executable, str(tool), "--check"], capture_output=True, text=True,
                             timeout=60).stdout.strip()
    except subprocess.TimeoutExpired:
        add("warn", "Library", "the catalog check timed out")
        return
    level, _, detail = out.partition(" ")
    if level == "ok":
        add("ok", "Library", detail)
    else:
        add("FAIL" if level == "fail" else "warn", "Library", (detail or "no answer from kit-library") + " (see: kit-library)")


def check_feedback():
    """The team feedback log (kit-feedback) must stay readable only by you."""
    import subprocess, sys as _sys
    tool = KIT / ".install/shared/bin/kit-feedback"
    if not tool.exists() or not (KIT / "feedback").exists():
        return
    try:
        out = subprocess.run([_sys.executable, str(tool), "--check"], capture_output=True, text=True,
                             timeout=60).stdout.strip()
    except subprocess.TimeoutExpired:
        add("warn", "Feedback log", "the check timed out")
        return
    level, _, detail = out.partition(" ")
    add("ok" if level == "ok" else "warn", "Feedback log", detail or "no answer from kit-feedback")


def check_mail_index():
    """kitmail's quick inbox reads Mail's own index through KitMessages.app (Full Disk Access). It falls
    back to asking Mail, which can take minutes, so say when the quick way isn't working."""
    log = LOGS / "mail.log"
    if not log.exists():
        return
    lines = log.read_text(errors="ignore", encoding="utf-8").splitlines()[-20:]
    recent = [l for l in lines if l[:10] >= (kit_day.today() - dt.timedelta(days=2)).isoformat()]
    if not recent:
        return
    last = recent[-1]
    if "unavailable" in last:
        why = "Full Disk Access for KitMessages" if "no-access" in last else last.split("(", 1)[-1].split(")")[0][:90]
        add("warn", "Mail, quick inbox", f"not working, so mail checks are slow: {why}")


def check_offsite():
    """When off-computer backup copies are set up, the newest copy should be recent. Since 1.8.27 the check goes by
    the newest copy's own date (newest_made, from its name), not by when the copying last ran, so copies that stop
    getting newer show; and the weekly recheck of a copy against its original shouldn't be overdue."""
    import json as _json
    st = LOGS / "backup-offsite.json"
    if not st.exists():
        return
    try:
        data = _json.loads(st.read_text(encoding="utf-8-sig"))
        made = data.get("newest_made") or ""
        newest = dt.datetime.fromisoformat(made) if made else dt.datetime.fromisoformat(data["last_ok"])
        ran = dt.datetime.fromisoformat(data["last_ok"])
    except Exception:  # noqa: BLE001
        kit_logs.note()
        add("warn", "Off-computer backup", "its status file can't be read")
        return
    now = dt.datetime.now()
    age, idle = (now - newest).days, (now - ran).days
    if idle > 2:
        add("warn", "Off-computer backup", f"the copying hasn't worked for {idle} days (see .install/logs/backup-offsite.log)")
        return
    if age > 2:
        add("warn", "Off-computer backup", f"the newest copy, {data.get('newest', '?')}, is {age} days old: no newer "
            "backup has been made or copied (see .install/logs/backup-offsite.log)")
        return
    verified = data.get("verified")
    if made and verified is not None:
        try:
            checked = dt.date.fromisoformat(verified) if verified else None
        except ValueError:
            checked = None
        if checked is None or (now.date() - checked).days > 14:
            add("warn", "Off-computer backup", "no copy has been checked against its original in two weeks "
                "(see .install/logs/backup-offsite.log)")
            return
    add("ok", "Off-computer backup", f"{data.get('copies', '?')} copies, newest {data.get('newest', '?')}"
        + (f"; {data['repaired']} was copied again after it stopped matching" if data.get("repaired") else ""))


def check_secrets():
    hits = []
    targets = sorted(MEM.rglob("*.md")) + [KIT / "QUEUE.md", KIT / "STATUS.md"]
    for f in targets:
        if not f.exists():
            continue
        for n, line in enumerate(f.read_text(errors="ignore", encoding="utf-8").splitlines(), 1):
            for pat, what in SECRET_PATTERNS:
                if re.search(pat, line):
                    hits.append(f"{f.relative_to(KIT)}:{n} looks like a {what}")
    check(not hits, "No secrets in Kit's notes", "clean", "; ".join(hits[:5]))


def check_permissions():
    if os.name == "nt":
        return check_acl()
    mode = KIT.stat().st_mode & 0o777
    check(mode & 0o077 == 0, "Kit's folder is private", "only you can read it",
          f"permissions are {oct(mode)}; run: chmod 700 ~/Claude/Agents/kit", "warn")


def acl_entries(text, folder):
    """The access entries in icacls output for one folder: [(who, rights)]."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("successfully processed"):
            continue
        if line.lower().startswith(str(folder).lower()):
            line = line[len(str(folder)):].strip()
        who, sep, rights = line.rpartition(":(")
        if sep and who:
            out.append((who.strip(), "(" + rights))
    return out


def check_acl():
    """Windows: file modes don't show who can open a folder (Python reports 0o777 for every one), so read its
    access list. The installer leaves exactly one entry, your own account, inherited by everything inside.
    Accounts are compared by SID (Get-Acl, and your SID from Windows itself), since a name can differ from
    USERNAME, as with Microsoft Entra accounts (AzureAD\\JohnSmith for jsmith); icacls names are the fallback."""
    fix = ("re-run the installer (it locks the folder to your account), or run: icacls "
           "\"%USERPROFILE%\\Claude\\Agents\\kit\" /inheritance:r /grant:r \"%USERNAME%\":(OI)(CI)F")
    path = str(KIT).replace("'", "''")   # no double quotes in the script, so it survives the command line
    script = ("$ErrorActionPreference = 'Stop'; "
              "'ME ' + [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
              f"$acl = Get-Acl -LiteralPath '{path}'; "
              "foreach ($r in $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])) { "
              "$n = try { $r.IdentityReference.Translate([System.Security.Principal.NTAccount]).Value } "
              "catch { $r.IdentityReference.Value }; "
              "'ACE ' + $r.IdentityReference.Value + [char]9 + $r.IsInherited + [char]9 + $r.AccessControlType + [char]9 + $n }")
    code, out = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    lines = out.splitlines() if code == 0 else []
    me = next((ln[3:].strip() for ln in lines if ln.startswith("ME ")), "")
    aces = [ln[4:].split("\t") for ln in lines if ln.startswith("ACE ")]
    aces = [a for a in aces if len(a) >= 4]
    if me and aces:
        allow = [a for a in aces if a[2].strip().lower() == "allow"]
        others = sorted({a[3].strip() or a[0].strip() for a in allow if a[0].strip().upper() != me.upper()})
        inherited = any(a[1].strip().lower() == "true" for a in aces)
    else:
        code, out = run(["icacls", str(KIT)])
        entries = acl_entries(out, KIT) if code == 0 else []
        if not entries:
            add("warn", "Kit's folder is private", f"couldn't read its access list ({out.strip()[:120]})")
            return
        me = os.environ.get("USERNAME", "").lower()
        others = sorted({who for who, _ in entries if who.lower().rsplit("\\", 1)[-1] != me})
        inherited = any("(I)" in rights for _, rights in entries)
    check(not others and not inherited, "Kit's folder is private", "only your account can open it",
          ("others can open it: " + ", ".join(others[:4]) if others else "it takes its access from the folder above")
          + "; " + fix, "warn")


def agent_drift(kit=None, home=None):
    """Live agents (kit/agents) missing from or different in ~/.claude/agents, sorted. None when
    Kit has no agents folder. Shared with the drift monitor (shared/morning/monitor_drift.py)."""
    src = pathlib.Path(kit or KIT) / "agents"
    if not src.exists():
        return None
    drift = []
    for f in src.glob("*.md"):
        dest = pathlib.Path(home or HOME) / ".claude/agents" / f.name
        if not dest.exists() or dest.read_text(encoding="utf-8") != f.read_text(encoding="utf-8"):
            drift.append(f.stem)
    return sorted(drift)


def check_agents():
    drift = agent_drift()
    if drift is None:
        return
    check(not drift, "Kit's staff installed", "all subagents current",
          "out of date in ~/.claude/agents: " + ", ".join(drift)
          + " (run: python3 ~/Claude/Agents/kit/.install/shared/doctor.py --fix-agents)", "warn")


def check_connector_hooks(agents_dir=None, env=None):
    """Run the connector guard's hooks in ~/.claude/agents the way Claude Code does (guard_check.py):
    each guarded agent must block a write and allow a read. Claude Code lets a call through when a
    hook can't start, so a broken Python would leave connector calls unguarded and unlogged."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import guard_check
    res, skipped = guard_check.check_all(agents_dir or HOME / ".claude/agents", env)
    name = "Connector guard hooks"
    if skipped:
        add("warn", name, f"not checked: {skipped}")
    elif not res:
        return
    elif any(r["problems"] for r in res):
        add("FAIL", name, "; ".join(guard_check.summary(res)[1]) + " (see INSTALL.md, Troubleshooting)")
    elif any(r["notes"] for r in res):
        add("warn", name, "; ".join(guard_check.grouped(res, "notes")) + " (copy the shipped agents: doctor.py --fix-agents)")
    else:
        add("ok", name, f"{len(res)} guarded agent{'s' if len(res) != 1 else ''} block a write and allow a read")


def check_delivery():
    """How briefs and to-dos are routed (kit-settings), and anything that would stop them."""
    import importlib.machinery, importlib.util
    path = KIT / ".install/shared/bin/kit-settings"
    if not path.exists():
        return
    loader = importlib.machinery.SourceFileLoader("kit_settings", str(path))
    spec = importlib.util.spec_from_loader("kit_settings", loader)
    ks = importlib.util.module_from_spec(spec)
    loader.exec_module(ks)
    cfg = ks.read()
    p, w, split = ks.delivery(cfg)
    tp, tw, tsplit = ks.todos(cfg)
    add("ok", "Delivery", f"personal {p}, work {w}" if split else p)
    add("ok", "To-do sync", f"personal {tp}, work {tw}" if tsplit else tp)
    for msg in ks.problems(cfg):
        add("warn", "Settings", msg + " (see: kit-settings)")


def check_paused():
    marker = KIT / ".install/PAUSED"
    if marker.exists():
        why = (marker.read_text(errors="ignore", encoding="utf-8").splitlines() or ["no reason given"])[0]
        add("warn", "Kit paused", f"{why}; scheduled runs and connector calls are stopped (kit-pause resume)")


def check_logs():
    """A log growing by 10 MB a day or more (1.9.3): one did for a month, to 492 MB, and nothing said so."""
    for name, size, rate in kit_logs.growth(KIT, LOGS, save=False)[:3]:
        add("warn", "Logs", f"{name} grows about {rate / 1e6:.0f} MB a day ({size / 1e6:.0f} MB now); kit-logs")


def check_formats():
    """Numbered changes to the shape of Kit's records that haven't been done (1.9.3)."""
    import kit_formats
    n = sum(1 for _s, d in kit_formats.status(KIT) if not d)
    if n:
        add("warn", "Records", f"{n} change(s) to their shape not done yet; kit-formats up")


def check_outbox():
    """Documents Kit finished that never reached the library's folder (1.9.3)."""
    old = kit_logs.stuck(KIT)
    if old:
        add("warn", "Deliveries waiting", f"{len(old)}, the oldest {old[0][1]} days: {old[0][0]}; kit-library outbox")


def check_ledgers():
    """Desk ledgers Kit couldn't read (kit_ledger notes them; 1.8.25): the desk stops until the file is fixed
    or its copy from the save before (NAME.prev) is put back, so it's named here and in the brief's health lines."""
    try:
        import kit_ledger
    except Exception:  # noqa: BLE001  (an older install without it: nothing to report)
        kit_logs.note()
        return
    for p in kit_ledger.problems(os.environ.get("KIT_DIR") or KIT):
        desk = f"{p['desk']} " if p.get("desk") else ""
        add("warn", "Ledger", f"{p['path']} {p['why']}; {desk}stops until it's fixed or its .prev copy is put back"
            + (f" (since {p['since']})" if p.get("since") else ""))


def check_outlook():
    """The result of the last Outlook check a run made (kit-outlook writes briefs/outlook.txt)."""
    f = KIT / "briefs/outlook.txt"
    if not f.exists():
        return
    parts = f.read_text(errors="ignore", encoding="utf-8").strip().split(" ", 3)
    if len(parts) < 4:
        return
    status, day, msg = parts[0], parts[1], parts[3]
    if day != kit_day.today().isoformat():
        return   # only today's check counts
    if status in ("ok", "skipped", "not-running"):
        add("ok", "Outlook", msg)
    else:
        add("warn", "Outlook", msg)


def check_holds():
    f = KIT / "memory/context/legal-holds.json"
    try:
        holds = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}
    except Exception:  # noqa: BLE001
        kit_logs.note()
        add("warn", "Legal holds", f"{f} can't be read; treat every project as held until it's fixed")
        return
    if holds:
        add("ok", "Legal holds", "active: " + ", ".join(sorted(holds)) + " (kit-retention holds)")


def check_cost():
    """Scheduled-run spend this month against the budget (kit-cost reads .install/logs/cost.jsonl)."""
    tool = KIT / ".install/shared/bin/kit-cost"
    if not tool.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(tool), "check", "--json"], capture_output=True, text=True, timeout=30)
        st = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        kit_logs.note()
        add("warn", "Cost", "kit-cost check didn't run")
        return
    spend = f"${st['spend_usd']:.2f} this month over {st['runs']} scheduled run(s), projected ${st['projection_usd']:.2f}"
    if st.get("budget_usd"):
        level = "ok" if st["level"] == "ok" else "warn"
        extra = " (non-essential runs are skipping)" if st["level"] == "stop" else ""
        add(level, "Cost", f"{spend}; {st['pct_used']}% of ${st['budget_usd']:.0f} budget{extra} (kit-cost)")
    else:
        add("ok", "Cost", f"{spend}; no budget set (kit-cost)")


def check_version():
    """Installed Kit version, and whether the install matches the repo clone's commit."""
    import json as _json
    try:
        v = dict(_json.loads((KIT / ".install/VERSION.json").read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError):
        import kit_attempts
        broken = kit_attempts.fault(KIT)
        add("warn", "Kit version", f"{broken} (the next install keeps it aside and starts a new one)" if broken else "not recorded yet (rerun the installer)")
        return
    label = f"{v.get('version')} ({(v.get('commit') or 'unknown')[:7]}), installed {v.get('installed')}"
    repo = pathlib.Path(os.environ.get("KIT_REPO", HOME / "KIT")).expanduser()
    if (repo / ".git").exists():
        code, out = run(["git", "-C", str(repo), "rev-parse", "HEAD"])
        head = out.strip() if code == 0 else ""
        if head and v.get("commit") not in ("unknown", head):
            add("warn", "Kit version", label + f"; the repo clone is at {head[:7]} "
                "(rerun the installer, or kit-update --apply)")
            return
    add("ok", "Kit version", label)


def check_models():
    """Model config (kit-models): valid, and the installed agents match it."""
    import importlib.util
    path = KIT / ".install/shared/kit_models.py"
    if not path.exists():
        return
    spec = importlib.util.spec_from_file_location("kit_models", str(path))
    km = importlib.util.module_from_spec(spec); spec.loader.exec_module(km)
    try:
        cfg = km.load(KIT)
    except km.ConfigError as e:
        add("warn", "Models", f"{e} (see: kit-models check)"); return
    names = sorted(p.stem for p in (KIT / "agents").glob("*.md"))
    errors, warnings = km.check(cfg, names)
    if errors:
        add("warn", "Models", f"{len(errors)} config error(s) (run: kit-models check)"); return
    drift = []
    for n in names:
        want = km.resolve_agent(cfg, n)["model"]
        line = next((l for l in (KIT / "agents" / f"{n}.md").read_text(encoding="utf-8").split("\n") if l.startswith("model:")), "")
        if line.split(":", 1)[-1].strip() != want:
            drift.append(n)
    if drift:
        add("warn", "Models", f"{len(drift)} agent(s) don't match models.json (run: kit-models apply)")
    else:
        add("ok", "Models", f"default {cfg.get('default_profile', 'built-in opus')}; "
            f"{len(names)} agents match{'; ' + str(len(warnings)) + ' warning(s)' if warnings else ''}")


def check_direct_models():
    """Phase 2 and 3: which providers direct calls may reach, and whether their credentials are named."""
    import importlib.util
    path = KIT / ".install/shared/kit_models.py"
    if not path.exists():
        return
    spec = importlib.util.spec_from_file_location("kit_models", str(path))
    km = importlib.util.module_from_spec(spec); spec.loader.exec_module(km)
    try:
        cfg = km.load(KIT)
    except km.ConfigError:
        return
    phase = km.enabled_phase(cfg)
    reach = [n for n, p in (cfg.get("providers") or {}).items()
             if int(p.get("phase", 1 if p.get("kind") == "anthropic" else 2)) <= phase]
    missing = [n for n in reach if (cfg["providers"][n].get("kind") not in ("ollama", "lmstudio", "local")
               and cfg["providers"][n].get("credential_required", True)
               and not (os.environ.get(cfg["providers"][n].get("credential_env") or "")
                        or cfg["providers"][n].get("keychain_entry")))]
    # Missing credentials matter only once phase 2 is on; in phase 1 nothing calls a provider directly
    # unless someone runs kit-delegate or kit-run by hand.
    add("warn" if missing and phase >= 2 else "ok", "Direct model calls",
        f"enabled_phase {phase}; reachable: {', '.join(reach) or 'none'}"
        + (f"; no credential found for {', '.join(missing)} (kit-delegate and kit-run only)" if missing else ""))


def check_sharing_policy():
    """The organization profile for sharing between Kits (sharing-policy.json)."""
    import importlib.util
    path = KIT / ".install/shared/kit_transport.py"
    if not path.exists():
        return
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("kit_transport", str(path))
    kt = importlib.util.module_from_spec(spec); spec.loader.exec_module(kt)
    pol = kt.load_policy(KIT)
    add("warn" if pol.get("_broken") else "ok", "Sharing policy", kt.describe_policy(pol))


def check_connectors_quick():
    """Connector credentials by name (no claude call, no network): which allowed servers name a
    credential (credential_env) that's neither an environment variable that's set nor an entry in the
    Keychain or Credential Manager, as kit-connect looks them up. Values are never read. The full
    check is: kit-connect test."""
    try:
        cfg = json.loads((KIT / "memory/context/connector-guard.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    ks = _secrets()
    places = "the environment" + (f" or the {ks.STORE}" if ks.STORE else "")
    named = [(s, v) for s in cfg.get("allowed_servers") or [] for v in (cfg.get("credential_env") or {}).get(s, [])]
    missing = [f"{s} ({v})" for s, v in named if not ks.where(v)]
    add("warn" if missing else "ok", "Connector credentials",
        (f"missing by name: {', '.join(missing)}: not in {places} (run: kit-connect test)") if missing
        else f"every named credential is in {places} (full check: kit-connect test)")


def check_phone():
    """Phone and remote access phase 1: publishing folder and pending requests/approvals."""
    import importlib.util
    path = KIT / ".install/shared/kit_inbox.py"
    if not path.exists():
        return
    spec = importlib.util.spec_from_file_location("kit_inbox", str(path))
    ki = importlib.util.module_from_spec(spec); spec.loader.exec_module(ki)
    cfg = {}
    conf = KIT / ".install/shared/morning/config"
    if conf.exists():
        for line in conf.read_text(encoding="utf-8").splitlines():
            m = re.match(r'^(\w+)="?([^"]*)"?', line.strip())
            if m:
                cfg[m.group(1)] = m.group(2)
    target, why = ki.check_publish_dir(cfg)
    if why and why.startswith("refused"):
        add("warn", "Phone publishing", why)
    else:
        add("ok", "Phone publishing", str(target) if target else why)


def check_reliability():
    """Scheduled-run reliability (kit-reliability): warn on any alert."""
    path = KIT / ".install/shared/bin/kit-reliability"
    if not path.exists():
        return
    import kit_reliability as mod                 # the command's working parts, from their own module (1.9.8)
    rep = mod.analyse()
    alerts = rep["alerts"]
    w = rep["windows"]["7"]
    ok_runs = sum(s["success"] for s in w.values())
    all_runs = sum(s["runs"] for s in w.values())
    if alerts:
        add("warn", "Run reliability", "; ".join(alerts[:3]) + (f" (+{len(alerts) - 3} more)" if len(alerts) > 3 else "")
            + " (see: kit-reliability)")
    else:
        add("ok", "Run reliability", f"{ok_runs} of {all_runs} scheduled runs succeeded in 7 days")


def fix_agents():
    dest = HOME / ".claude/agents"
    dest.mkdir(parents=True, exist_ok=True)
    for f in (KIT / "agents").glob("*.md"):
        kit_save.text(dest / f.name, f.read_text(encoding="utf-8"))
    print("Copied Kit's staff into ~/.claude/agents")


def check_git():
    if not (KIT / ".git").exists():
        add("warn", "Kit's history", "no local git repo in ~/Claude/Agents/kit")
        return
    code, out = run(["git", "-C", str(KIT), "log", "-1", "--format=%ct"])
    if code == 0 and out.strip().isdigit():
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(int(out.strip()))).days
        check(age <= 3, "Kit's history", f"last saved {age} day(s) ago",
              f"last saved {age} days ago", "warn")


def check_mail():
    tool = HOME / ".local/bin/kitmail"
    if not tool.exists() or run(["pgrep", "-x", "Mail"])[0] != 0:
        return  # don't open Mail just to check it
    code, out = run([str(tool), "accounts"], timeout=60)
    try:
        ok = code == 0 and len(json.loads(out)) > 0
    except Exception:  # noqa: BLE001
        kit_logs.note()
        ok = False
    check(ok, "Mail access", "kitmail can read Mail", "kitmail can't read Mail: " + out.strip()[:120], "warn")


def check_calendar():
    tool = HOME / ".local/bin/kitcal"
    if not tool.exists():
        return
    code, out = run([str(tool), "calendars"], timeout=60)
    try:
        ok = code == 0 and len(json.loads(out)) > 0
    except Exception:  # noqa: BLE001
        kit_logs.note()
        ok = False
    check(ok, "Calendar access", "kitcal can read your calendars",
          "kitcal can't read your calendars: " + out.strip()[:120], "warn")


def check_grammar():
    """Optional: LanguageTool and Java for the reviewer's grammar pass. Missing is fine, never a warning."""
    tool = pathlib.Path(__file__).resolve().parent / "bin" / "kit-grammar"
    if not tool.exists():
        return
    code, out = run([sys.executable, str(tool), "--where"], timeout=60)
    found = code == 0 and "not found" not in out
    add("ok", "Grammar check", "LanguageTool and Java found: " + " | ".join(out.split("\n")[:2]).strip()
        if found else "LanguageTool or Java not installed; optional, reviews skip the grammar pass")


# ---- MCP servers' launch setup (user scope, ~/.claude.json) ----------------------------------------------
# A server whose launch is broken fails silently: Claude Code just shows it as failed, and nothing in the
# brief says so. This looks at how each one starts, without starting it, reading any value, or printing
# anything but the server's name: kit-mcp-env credentials missing from the environment and the credential
# store (by name), TLS checking turned off, and npx packages that aren't pinned to a version.
SCRIPT_SUFFIXES = (".sh", ".bash", ".zsh", ".command", ".ps1", ".cmd", ".bat")
TLS_OFF = (re.compile(r"NODE_TLS_REJECT_UNAUTHORIZED[\"']?\s*[:=]\s*[\"']?0(?![0-9])"),
           re.compile(r"\b(?:[A-Z][A-Z0-9_]*_)?SSL_VERIFY[\"']?\s*[:=]\s*[\"']?(?:false|0|no|off)\b", re.I))
NPX_FLAGS = {"-y", "--yes", "-q", "--quiet", "--no-install", "--prefer-offline", "--prefer-online", "-s", "--silent"}


def _script_text(path):
    """A launcher script's commands: continuation lines joined (sh \\, PowerShell `, cmd ^), comments dropped."""
    text = _read(path) or ""
    text = re.sub(r"[\\`^][ \t]*\r?\n", " ", text)
    keep = [ln for ln in text.splitlines()
            if not re.match(r"\s*(?:#|::|rem\b|REM\b)", ln)]
    return "\n".join(keep)


def _words(line):
    import shlex
    try:
        return shlex.split(line, posix=os.name != "nt")
    except ValueError:
        return line.split()


def _base(word):
    return re.split(r"[\\/]", word.strip("\"'"))[-1].lower()


def _mcp_env_specs(words):
    """[(NAME, ENTRY)] from a kit-mcp-env command line: the names between kit-mcp-env and "--"."""
    out = []
    for i, w in enumerate(words):
        if _base(w) in ("kit-mcp-env", "kit-mcp-env.py", "kit-mcp-env.cmd"):
            for spec in words[i + 1:]:
                if spec == "--":
                    break
                if spec.startswith("-"):
                    continue
                name, _, entry = spec.partition("=")
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    out.append((name, entry or name))
    return out


def _npx_problem(words):
    """"@latest" or "no version" for an npx command whose package isn't pinned, else ""."""
    for i, w in enumerate(words):
        if _base(w) not in ("npx", "npx.cmd", "npx.exe"):
            continue
        pkgs, rest = [], iter(words[i + 1:])
        for a in rest:
            if a in ("-p", "--package"):
                pkgs.append(next(rest, ""))
            elif a.startswith("--package="):
                pkgs.append(a.split("=", 1)[1])
            elif a in NPX_FLAGS or (a.startswith("-") and not pkgs):
                continue
            else:
                if not pkgs:
                    pkgs.append(a)
                break
        for p in pkgs:
            if not p or re.match(r"^(?:\.|/|~|[A-Za-z]:[\\/]|file:|git[+:]|https?:)", p):
                continue
            name, _, ver = (p[1:].partition("@") if p.startswith("@") else p.partition("@"))
            if ver.lower() == "latest":
                return "@latest"
            if not re.match(r"v?\d", ver):
                return "no version" if not ver else f"@{ver[:20]} (a tag, not a version)"
    return ""


def mcp_launch_problems(home=None, env=None):
    """{"credentials": [server], "tls": [server], "unpinned": [(server, why)], "launcher": [server]} for the
    user-scope MCP servers in HOME/.claude.json, and how many were checked; None when there's no config."""
    home = pathlib.Path(home or HOME)
    env = os.environ if env is None else env
    try:
        servers = json.loads((home / ".claude.json").read_text(encoding="utf-8-sig")).get("mcpServers") or {}
    except (OSError, ValueError, AttributeError):
        return None
    ks = _secrets()
    found = {"credentials": [], "tls": [], "unpinned": [], "launcher": [], "checked": 0}
    for name, s in sorted(servers.items()):
        if not isinstance(s, dict):
            continue
        found["checked"] += 1
        words = [str(s.get("command") or "")] + [str(a) for a in s.get("args") or []]
        senv = {str(k): str(v) for k, v in (s.get("env") or {}).items()}
        lines = [words]
        texts = [" ".join(f"{k}={v}" for k, v in senv.items() if "TLS" in k.upper() or "SSL" in k.upper()),
                 " ".join(words)]
        for w in words:
            if w.lower().endswith(SCRIPT_SUFFIXES):
                p = pathlib.Path(os.path.expanduser(w))
                if not p.is_absolute():
                    p = home / p
                if not p.is_file():
                    found["launcher"].append(name)
                    continue
                text = _script_text(p)
                texts.append(text)
                lines += [_words(ln) for ln in text.splitlines() if ln.strip()]
        if any(r.search(t) for t in texts for r in TLS_OFF):
            found["tls"].append(name)
        specs = [sp for ws in lines for sp in _mcp_env_specs(ws)]
        if specs and ks.STORE is not None:
            if any(not (env.get(n) or senv.get(n)) and not ks.stored(e, env.get("PATH")) for n, e in specs):
                found["credentials"].append(name)
        why = next((p for p in (_npx_problem(ws) for ws in lines) if p), "")
        if why:
            found["unpinned"].append((name, why))
    return found


def check_mcp_launch(home=None, env=None):
    found = mcp_launch_problems(home, env)
    if not found or not found["checked"]:
        return
    store = _secrets().STORE or "credential store"
    if found["launcher"]:
        add("warn", "MCP launchers", "launcher script missing: " + ", ".join(found["launcher"]))
    if found["credentials"]:
        add("warn", "MCP credentials", ", ".join(found["credentials"]) + f": a credential kit-mcp-env starts it with "
            f"is neither set nor in the {store}, so it won't start (kit-mcp-env --check NAME=ENTRY says which)")
    if found["tls"]:
        add("warn", "MCP TLS checking", "turned off for " + ", ".join(found["tls"]) + " (NODE_TLS_REJECT_UNAUTHORIZED=0 "
            "or an SSL_VERIFY of false; use node --use-system-ca instead, INSTALL.md section 8)")
    if found["unpinned"]:
        add("warn", "MCP versions", "npx runs an unpinned package: " + ", ".join(f"{n} ({w})" for n, w in found["unpinned"])
            + "; pin a version with no known advisories (package@1.2.3)")
    if not any(found[k] for k in ("launcher", "credentials", "tls", "unpinned")):
        add("ok", "MCP launch setup", f"{found['checked']} server(s): credentials present by name, TLS checked, "
            "npx versions pinned")


def check_servers():
    code, out = run([str(HOME / ".local/bin/claude"), "mcp", "list"], timeout=180)
    bad = [ln.split(":")[0] for ln in out.splitlines() if "✗" in ln or "Failed" in ln]
    last = next((ln.strip() for ln in reversed(out.splitlines()) if ln.strip()), "it said nothing")
    check(code == 0 and not bad, "MCP servers", "all connected", "not connecting: " + ", ".join(bad) if bad else
          f"`claude mcp list` failed (exit {code}), so which ones connect isn't known: {last[:160]}", "warn")


def check_guard():
    import json as _json
    import plistlib as _plistlib
    cfgp = HOME / "Claude/MCP/scalper-bot/guard.json"
    if not cfgp.exists():
        return
    cfg = _json.loads(cfgp.read_text(encoding="utf-8-sig"))
    armed = False
    try:
        with open(HOME / f"Library/LaunchAgents/{label('guard')}.plist", "rb") as f:
            armed = (_plistlib.load(f).get("EnvironmentVariables") or {}).get("TRAIL_GUARD_ALLOW_LIVE") == "1"
    except Exception:  # noqa: BLE001
        kit_logs.note()
        pass
    accts = cfg.get("live_accounts") or []
    live = cfg.get("mode") == "live" and armed and accts
    add("ok", "Trail guard", ("LIVE for " + ", ".join("..." + a[-4:] for a in accts)) if live
        else "shadow mode, no orders")
    logs = sorted((HOME / "Claude/MCP/scalper-bot/logs").glob("guard-2*.log"))
    if logs:
        last = logs[-1]
        fails = sum(1 for line in last.read_text(errors="ignore", encoding="utf-8").splitlines()
                    if "check failed" in line or ": error " in line)
        if fails >= 3:
            add("warn", "Trail guard errors", f"{fails} in {last.name}; run: trail-guard log {last.stem[6:]}")


# ---- agent readiness (doctor.py --readiness) ------------------------------------------------------
# The source of Kit's agent-readiness figures: how many agents have no known limit, have limits, or are
# blocked, and why, by cause. Computed from what each agent reads and needs, never from notes:
#   setup      fields in the setup files the agent names (memory/context/<file>) whose value is "not set"
#              ("- **Field:** not set"); a limit. A named setup file that's missing blocks the agent.
#   library    agents that name library.md need the library root it names to exist; blocks.
#   connector  agents with connector-guard hooks, or that name connectors.md and can reach a connector or the
#              gateway (no explicit tools list, or one with mcp__ tools or Agent), need connector-guard.json and
#              working connectors. A server fails when the morning check has an open outage for it
#              (briefs/connectors-alerts.json), else when its latest result in connectors-history.jsonl
#              failed, else when a credential it names (credential_env) is neither a variable that's set
#              nor in the Keychain or Credential Manager (by name only; values are never read). Some
#              failing: a limit; all failing, none configured, or settings unreadable: blocked.
#   tool       a kit-* tool the agent names that isn't in .install/shared/bin; a limit.
#   command    an outside command the agent names in backticks, alone or with arguments (`drawio`,
#              `soffice --headless ...`; drawio, soffice, pdftotext, java), that isn't on the PATH; a limit.
READINESS_COMMANDS = ("drawio", "soffice", "pdftotext", "java")
NOT_SET = re.compile(r"^\s*[-*]\s+\*\*([^*\n]+?)\*\*\s*:?\s*[`_]*not set\b", re.M | re.I)
CAUSES = {"setup": "setup fields not set", "setup-missing": "setup file missing", "library": "library root missing",
          "connector": "connectors not working", "tool": "Kit tool missing", "command": "outside command missing"}


def _read(path):
    try:
        return pathlib.Path(path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def not_set_fields(text):
    return [m.group(1).strip().rstrip(":") for m in NOT_SET.finditer(text or "")]


def _connector_state(kit, env):
    """(problem blocking everything or None, {server: reason failing}, [servers])."""
    path = env.get("KIT_CONNECTOR_GUARD_CONFIG") or str(kit / "memory/context/connector-guard.json")
    if not os.path.exists(path):
        return "connector-guard.json missing", {}, []
    try:
        cfg = json.loads(_read(path) or "")
        servers = list(cfg.get("allowed_servers") or [])
    except (ValueError, AttributeError):
        return "connector-guard.json unreadable", {}, []
    if not servers:
        return "no connectors configured (allowed_servers is empty)", {}, []
    alerts = {}
    try:
        alerts = json.loads(_read(kit / "briefs/connectors-alerts.json") or "{}")
    except ValueError:
        pass
    latest = {}
    for line in (_read(kit / "briefs/connectors-history.jsonl") or "").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("server") and str(rec.get("date", "")) >= str(latest.get(rec["server"], {}).get("date", "")):
            latest[rec["server"]] = rec
    failing = {}
    for s in servers:
        if isinstance(alerts, dict) and s in alerts:
            failing[s] = "outage since " + str((alerts[s] or {}).get("since", "?"))
        elif s in latest:
            if not latest[s].get("pass"):
                failing[s] = f"failed the check on {latest[s].get('date', '?')}"
        else:
            ks = _secrets()
            miss = [v for v in (cfg.get("credential_env") or {}).get(s, []) if not ks.where(v, env)]
            if miss:
                failing[s] = "credential not set: " + ", ".join(miss)
    return None, failing, servers


def readiness(kit=None, env=None):
    """{"total", "counts", "by_cause", "agents", ...} for the live agents (kit/agents)."""
    import shutil
    kit = pathlib.Path(kit or os.environ.get("KIT_DIR") or KIT).expanduser()
    env = os.environ if env is None else env
    ctx = kit / "memory/context"
    names = {p.name for p in ctx.glob("*") if p.is_file()} if ctx.is_dir() else set()
    names |= {p.name for p in (kit / ".install/kit/memory/context").glob("*") if p.is_file()}
    names.discard("INDEX.md")
    bindir = kit / ".install/shared/bin"
    lib_text = _read(ctx / "library.md") or ""
    m = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`", lib_text)
    lib_root = pathlib.Path(os.path.expanduser(m.group(1))) if m else None
    conn = None
    agents = {}
    for path in sorted((kit / "agents").glob("*.md")):
        text = _read(path) or ""
        fm = re.match(r"---\s*\n(.*?)\n---", text, re.S)
        front = fm.group(1) if fm else ""
        name = (re.search(r"^name:\s*(\S+)", front, re.M) or [None, path.stem])[1]
        body = text[fm.end():] if fm else text
        files = sorted(n for n in names if re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", body))
        limits = []
        for f in files:
            t = _read(ctx / f)
            if t is None:
                limits.append({"cause": "setup-missing", "blocking": True, "detail": f"{f} missing"})
                continue
            unset = not_set_fields(t) if f.endswith(".md") else []
            if unset:
                limits.append({"cause": "setup", "blocking": False,
                               "detail": f"{f}: " + ", ".join(unset) + " not set"})
        if "library.md" in files and (ctx / "library.md").exists() and (lib_root is None or not lib_root.is_dir()):
            limits.append({"cause": "library", "blocking": True,
                           "detail": "library root not set" if lib_root is None else f"library root {lib_root} missing"})
        guarded = bool(re.search(r"connector-guard\S*\"?\s+pre\b", front))
        tl = re.search(r"^tools:[ \t]*(.+)$", front, re.M)
        can_reach = tl is None or bool(re.search(r"mcp__|\bAgent\b", tl.group(1)))
        if guarded or ("connectors.md" in files and can_reach):
            if conn is None:
                conn = _connector_state(kit, env)
            whole, failing, servers = conn
            if whole:
                limits.append({"cause": "connector", "blocking": True, "detail": whole})
            elif failing:
                detail = "; ".join(f"{s} ({why})" for s, why in sorted(failing.items()))
                limits.append({"cause": "connector", "blocking": len(failing) == len(servers),
                               "detail": ("all connectors failing: " if len(failing) == len(servers) else "") + detail})
        if bindir.is_dir():
            missing = sorted({t for t in re.findall(r"\bkit-[a-z][a-z-]*[a-z]\b", body) if not (bindir / t).exists()})
            if missing:
                limits.append({"cause": "tool", "blocking": False, "detail": ", ".join(missing) + " not installed"})
        cmds = sorted({c for c in READINESS_COMMANDS if re.search(rf"`{c}(?:`|\s[^`\n]*`)", body) and not shutil.which(c, path=env.get("PATH", os.defpath))})
        if cmds:
            limits.append({"cause": "command", "blocking": False, "detail": ", ".join(cmds) + " not on the PATH"})
        status = "blocked" if any(x["blocking"] for x in limits) else ("limited" if limits else "ready")
        agents[name] = {"status": status, "setup_files": files, "limits": limits}
    counts = {k: sum(a["status"] == k for a in agents.values()) for k in ("ready", "limited", "blocked")}
    by_cause = {}
    for name, a in agents.items():
        for x in a["limits"]:
            c = by_cause.setdefault(x["cause"], {"label": CAUSES[x["cause"]], "agents": [], "blocking": []})
            if name not in c["agents"]:
                c["agents"].append(name)
            if x["blocking"] and name not in c["blocking"]:
                c["blocking"].append(name)
    for c in by_cause.values():
        c["count"] = len(c["agents"])
    return {"generated": dt.datetime.now().isoformat(timespec="minutes"), "kit": str(kit), "total": len(agents),
            "counts": counts, "by_cause": dict(sorted(by_cause.items(), key=lambda kv: -kv[1]["count"])),
            "agents": agents,
            "summary": readiness_line(len(agents), counts),
            "method": "doctor.py --readiness: setup fields marked 'not set' in the setup files each agent names, "
                      "missing setup files, the library root, connector state (outages, last check, credential "
                      "names), and named Kit tools and commands. A limit the files don't record isn't seen."}


def readiness_line(total, counts):
    return (f"{total} agents: {counts['ready']} with no known limit, {counts['limited']} with limits, "
            f"{counts['blocked']} blocked")


def render_readiness(r):
    out = [f"Agent readiness, {kit_day.today():%d-%b-%Y}: {r['summary']}.", "",
           "By cause (agents affected; an agent can have more than one):"]
    for cause, c in r["by_cause"].items():
        blk = f", blocking {len(c['blocking'])}" if c["blocking"] else ""
        out.append(f"  {c['label']}: {c['count']}{blk} ({', '.join(c['agents'])})")
    if not r["by_cause"]:
        out.append("  none")
    out += ["", "By agent:"]
    label = {"ready": "no known limit", "limited": "limited", "blocked": "BLOCKED"}
    for name, a in r["agents"].items():
        out.append(f"  {name:<24} {label[a['status']]}")
        for x in a["limits"]:
            out.append(f"      {x['cause']}{' (blocks)' if x['blocking'] else ''}: {x['detail']}")
    out += ["", r["method"]]
    return "\n".join(out)


def check_readiness():
    r = readiness(KIT)
    if r["total"]:
        causes = ", ".join(f"{c['label']} {c['count']}" for c in r["by_cause"].values())
        add("ok", "Agent readiness", r["summary"] + (f" (by cause: {causes}; doctor.py --readiness)" if causes else ""))


def main(argv):
    if "--fix-agents" in argv:
        fix_agents()
        return 0
    if "--score" in argv:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import kit_health
        res = kit_health.score(os.environ.get("KIT_DIR") or KIT)
        if "--no-record" not in argv:
            kit_health.record(res, os.environ.get("KIT_DIR") or KIT)       # today's point on the trend (1.8.23)
        print(json.dumps(res, indent=1) if "--json" in argv else kit_health.render(res))
        return 0
    if "--trend" in argv:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import kit_health
        days = 30
        if "--days" in argv and argv.index("--days") + 1 < len(argv):
            try:
                days = max(2, min(400, int(argv[argv.index("--days") + 1])))
            except ValueError:
                pass
        t = kit_health.trend(os.environ.get("KIT_DIR") or KIT, days)
        if "--json" in argv:
            print(json.dumps(t, indent=1))
        else:
            text = kit_health.render_trend(t, brief="--brief" in argv)
            if text:
                print(text)
        return 0
    if "--readiness" in argv:
        r = readiness()
        print(json.dumps(r, indent=1) if "--json" in argv else render_readiness(r))
        return 0
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv[:-1] else None        # some of them, by name (1.9.3)
    for fn in (check_import, check_settings, check_policy_drift, check_index, check_setup_paths, check_config_files, check_jobs, check_lock_guard, check_runs, check_tokens, check_expiry, check_offsite, check_textback, check_library, check_feedback, check_mail_index,
               check_secrets, check_permissions, check_agents, check_connector_hooks, check_git, check_calendar, check_mail,
               check_guard, check_grammar, check_delivery, check_paused, check_outlook, check_holds, check_ledgers,
               check_cost, check_version, check_models, check_direct_models, check_sharing_policy,
               check_connectors_quick, check_mcp_launch, check_phone, check_reliability, check_readiness, check_logs, check_outbox, check_formats):
        if only and fn.__name__ not in only:
            continue
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            add("warn", fn.__name__, f"check crashed: {e}")
    if "--servers" in argv:
        check_servers()
    if only and "--json" in argv:
        print(json.dumps(results))
        return 1 if any(r[0] == "FAIL" for r in results) else 0
    if "--brief" in argv:
        for level, name, detail in results:
            if level != "ok":
                print(f"{level.upper()}: {name}: {detail}")
    else:
        for level, name, detail in results:
            print(f"  {level:<4}  {name}: {detail}")
    return 1 if any(r[0] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
