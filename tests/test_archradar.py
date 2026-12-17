#!/usr/bin/env python3
"""Tests for kit-archradar (1.8.32): one timeline of ADRs decided and waiting, revisit conditions fired and coming,
reference architectures changed and due for review, exceptions expiring and expired, and end of support ahead and
passed, split into what needs attention now, the window behind, and the months ahead; the weekly review's lines;
--write; missing sources named, never fatal. A fake Kit and library in a temp folder.

  python3 tests/test_archradar.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-archradar"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:2500])


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-archradar-"))
kit, lib = tmp / "kit", tmp / "library"
for p in ("memory/context", "briefs", ".install/shared/morning"):
    (kit / p).mkdir(parents=True)
for p in ("decisions", "published", "radar", "compliance"):
    (lib / p).mkdir(parents=True)
(kit / "memory/context/library.md").write_text(f"- **Library root:** `{lib}`.\n")
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
env = {k: v for k, v in os.environ.items() if k not in ("KIT_TODAY", "ARCH_RADAR", "ARCH_RADAR_WAIT_DAYS")}
env.update(KIT_DIR=str(kit), KIT_TODAY="2026-11-02", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

(lib / "decisions/INDEX.md").write_text(
    "# Architecture decision records\n\n"
    "| ADR | Title | Status | Date | Project | File |\n|---|---|---|---|---|---|\n"
    "| ADR-0001 | Use Kafka for events | accepted | 14-Oct-2026 | payments | ADR-0001-kafka.md |\n"
    "| ADR-0002 | Retire the FTP gateway | proposed | 20-Oct-2026 | integration | |\n"
    "| ADR-0003 | An older choice | accepted | 02-Sep-2026 | core | |\n"
    "| ADR-0004 | Move the wiki | proposed | 15-Aug-2026 | core | |\n", encoding="utf-8")
(lib / "decisions/ADR-0001-kafka.md").write_text(
    "# ADR-0001: Use Kafka for event streaming\n\n| Field | Value |\n|---|---|\n| Status | accepted |\n"
    "| Date decided | 15-Oct-2026 |\n| Project | payments |\n\n## Revisit when\n\n- After 25-Oct-2026\n"
    "- After 15-Dec-2026\n", encoding="utf-8")
(lib / "published/gds-index.md").write_text(
    "| Accession | Number | Title | Version | Modified | Status | Next review | Notes |\n"
    "|---|---|---|---|---|---|---|---|\n"
    "| LIB-1 | DS-101 | Kafka Event Streaming Platform | 2.0 | 08-Oct-2026 | approved | 08-Apr-2027 | |\n"
    "| LIB-2 | DS-102 | RabbitMQ Messaging | 1.1 | 2026-10-21 | | | superseded by DS-101 |\n"
    "| LIB-3 | DS-103 | Payroll Reporting | 1.1 | 02-Feb-2026 | approved | 01-Oct-2026 | |\n", encoding="utf-8")
(lib / "radar/inventory.csv").write_text(
    "Product,Version,System,Owner,Environment\nJava,8u391,batch-01,Platform team,prod\nJava,8u402,batch-02,Platform "
    "team,prod\nPostgres,12.4,db-01,Database engineering,prod\nWindows Server,2016,app-01,Platform team,prod\n"
    "Kafka,3.6.1,events-01,Messaging team,prod\n")
(lib / "radar/eol.json").write_text(json.dumps([
    {"product": "Java", "cycle": "8", "eol": "2027-03-31", "source": "https://example.org/j", "checked": "2026-10-01"},
    {"product": "Postgres", "cycle": "12", "eol": "2026-10-20", "source": "https://example.org/p", "checked": "2026-10-01"},
    {"product": "Windows Server", "cycle": "2016", "eol": "2022-01-11", "extended": "2027-01-12",
     "source": "https://example.org/w", "checked": "2026-10-01"},
    {"product": "Kafka", "cycle": "3.6", "eol": "2027-09-01", "source": "https://example.org/k", "checked": "2026-10-01"}]))
(lib / "compliance/exception-register.md").write_text(
    "| ID | Policy | System | Reason | Compensating controls | Owner | Approver | Granted | Expiry | Review frequency | "
    "Last reviewed | Status |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n"
    "| EXC-0001 | Encryption at rest | Legacy CRM | vendor limit | isolation | platform lead | CISO | 01-Jan-2026 | "
    "15-Dec-2026 | quarterly | 01-Oct-2026 | granted |\n"
    "| EXC-0002 | MFA | Old portal | migration | VPN | app lead | CISO | 01-Jan-2026 | 20-Oct-2026 | annual | "
    "01-Jan-2026 | granted |\n"
    "| EXC-0003 | Logging | Batch | x | y | ops | CISO | 01-Jan-2026 | 01-Jun-2027 | annual | 01-Jan-2026 | granted |\n")


def run(*args, **extra):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                       timeout=600, env=dict(env, **extra))
    return r.returncode, r.stdout, r.stderr


def part(text, title):
    s = text.split(f"## {title}", 1)
    return s[1].split("\n## ", 1)[0] if len(s) == 2 else ""


try:
    rc, out, err = run()
    ok(rc == 0 and out.startswith("# Architecture decision radar, 02-Nov-2026 [work]"), "the radar, tagged [work]",
       (out, err))
    now = part(out, "Needs attention now")
    ok("ADR-0001 Use Kafka for event streaming: \"After 25-Oct-2026\" fired" in now, "a fired revisit needs attention",
       now)
    ok("EXC-0002 MFA on Old portal: expired, still open" in now, "an expired exception needs attention", now)
    ok("Postgres 12" in now and "past end of support" in now, "end of support passed with instances left", now)
    ok("DS-103" in now and "review overdue" in now, "a reference architecture's review date passed", now)
    ok("ADR-0004 Move the wiki: proposed, waiting 79 days" in now, "a proposal waiting past 30 days", now)
    behind = part(out, "The last 30 days")
    ok("15-Oct-2026  decided" in behind and "ADR-0001" in behind and "ADR-0003" not in behind,
       "decided in the window behind; older ones left out", behind)
    ok("DS-101 Kafka Event Streaming Platform v2.0: approved" in behind and "DS-102" in behind
       and "superseded or withdrawn" in behind, "standards approved or changed behind", behind)
    wait = part(out, "Waiting for a decision")
    ok("ADR-0002 Retire the FTP gateway: proposed, waiting 13 days" in wait, "a recent proposal waits", wait)
    ahead = out.split("## Ahead", 1)[1]
    ok("### December 2026" in ahead and "15-Dec-2026  exception" in ahead and "15-Dec-2026  revisit" in ahead,
       "the months ahead: an exception expiring and a revisit date", ahead)
    ok("12-Jan-2027  end of support" in ahead and "extended support ends" in ahead
       and "31-Mar-2027  end of support" in ahead and "Java 8" in ahead, "end of support ahead, extended included",
       ahead)
    ok("EXC-0003" not in out and "Kafka 3.6" not in out, "past the --ahead window: left out", out)
    rc, out2, err = run("--ahead", "300")
    ok("EXC-0003" in out2 and "01-Jun-2027" in out2, "--ahead widens the window", out2[-800:])

    rc, out, err = run("--brief")
    ok(rc == 0 and out.startswith("Architecture radar\n[work] 5 need attention now") and "- [work]" in out
       and "in the next 30 days" in out, "brief: work lines, what needs attention and the next 30 days", out)
    rc, out, err = run("--brief", ARCH_RADAR="off")
    ok(rc == 0 and out == "", "ARCH_RADAR=off: no brief lines")
    rc, out, err = run("--write")
    ok((kit / "briefs/archradar-2026-11-02.md").exists() and
       json.loads((kit / "briefs/archradar-2026-11-02.json").read_text())["entries"], "--write saves .md and .json")
    rc, out, err = run("--json")
    d = json.loads(out)
    ok({e["kind"] for e in d["entries"]} >= {"decided", "waiting", "revisit", "standard", "exception", "end of support"},
       "--json: every kind", d)

    shutil.rmtree(lib / "compliance")
    shutil.rmtree(lib / "radar")
    rc, out, err = run()
    ok(rc == 0 and "Not read:" in out and "ADR-0001" in out, "missing sources are named and the rest still shows",
       out[-600:])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nkit-archradar tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
