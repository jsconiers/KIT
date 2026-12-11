#!/usr/bin/env python3
"""Tests for kit-recovery, the recovery feasibility checker (1.8.18): targets read strictly (an RPO of zero next to a
15-minute RTO), the pattern and failover named, alternatives sections and rejected options ignored; the tests
(backups slower than the RPO, zero with asynchronous replication, replication lag, a stated restore or redeploy longer
than the RTO, a cold redeploy against a short RTO, a manual failover against 15 minutes, a single site, the monthly
downtime budget, a standby sized below the load); the IA's targets when the GDS has none; a project folder; --json,
--strict, and exit codes. Throwaway Markdown designs.

  python3 tests/test_recovery.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-recovery"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-recovery-"))
ENV = dict(os.environ, KIT_DIR=str(TMP / "kit"), PYTHONUTF8="1")


def doc(name, body):
    p = TMP / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
    return p


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def check(path, *extra):
    rc, out, err = run("--gds", path, "--json", *extra)
    try:
        return rc, json.loads(out), err
    except ValueError:
        return rc, {"findings": [], "targets": {}, "design": {}}, out + err


def has(res, level, text):
    return any(f["level"] == level and text in f["text"] for f in res["findings"])


g1 = doc("g1.md", """# Payments Gateway GDS

## Availability and recovery

The service targets 99.95% availability. The RTO is 4 hours and the RPO is 1 hour.

Recovery uses backup and restore into the second region. Database backups run nightly. A restore takes about 3 hours.

## Alternatives considered

We considered an active-active design with a pilot light but rejected it on cost.
""")
rc, res, err = check(g1)
ok(rc == 1 and res["design"]["pattern"] == "backup and restore", "backup and restore; the alternatives ignored",
   (res.get("design"), err))
ok(has(res, "FAIL", "RPO 1 hour, and recovery rests on backups taken every 1 day"), "nightly backups against a "
   "1-hour RPO", res["findings"])
ok(has(res, "RISK", "99.95% allows 21.9 minutes of downtime a month; one recovery (3 hours)"), "the downtime budget",
   res["findings"])
ok(has(res, "OK", "RTO 4 hours with backup and restore"), "a 3-hour restore inside a 4-hour RTO", res["findings"])

g2 = doc("g2.md", """# Ledger GDS

## Resilience

The ledger runs active-passive across two regions with asynchronous replication to the standby. The RPO is zero and
the RTO is 15 minutes. Failover is automatic.
""")
rc, res, _ = check(g2)
ok(res["targets"].get("RPO", {}).get("shown") == "zero" and res["targets"]["RTO"]["value"] == 15,
   "an RPO of zero next to a 15-minute RTO, read apart", res["targets"])
ok(rc == 1 and has(res, "FAIL", "an RPO of zero with asynchronous replication"), "zero with async", res["findings"])
ok(has(res, "OK", "RTO 15 minutes with active-passive (hot standby), automatic failover"), "hot standby, automatic",
   res["findings"])

g3 = doc("g3.md", """# Portal GDS

## Disaster recovery

The portal uses a warm standby in the DR region. Failover is manual: the on-call engineer declares a disaster and runs
the DR runbook. RTO 15 minutes. RPO 5 minutes, with synchronous replication of the session store.
""")
rc, res, _ = check(g3)
ok(rc == 1 and res["design"]["failover"] == "manual" and has(res, "FAIL", "RTO 15 minutes with a manual failover"),
   "a manual failover against 15 minutes", res["findings"])
ok(has(res, "OK", "RPO 5 minutes with synchronous replication"), "sync replication meets 5 minutes", res["findings"])

g4 = doc("g4.md", """# Search GDS

## Recovery

If the region is lost, the platform is redeployed from Terraform in the DR region; a redeploy takes about 3 hours.
The RTO is 2 hours and the RPO is 24 hours, with snapshots every 6 hours.
""")
rc, res, _ = check(g4)
ok(rc == 1 and res["design"]["pattern"] == "redeploy" and has(res, "FAIL", "RTO 2 hours, and the design says a "
   "redeploy takes 3 hours"), "a stated redeploy longer than the RTO", (res["design"], res["findings"]))
ok(has(res, "OK", "RPO 24 hours with backups every 6 hours"), "snapshots every 6 hours meet 24", res["findings"])

g5 = doc("g5.md", """# Quotes GDS

## Resilience

Quotes run active-active in two regions with synchronous replication. Each region is sized at 50% of peak load.
The service targets 99.99% availability, with an RTO of 5 minutes and an RPO of zero. Failover is automatic.
""")
rc, res, _ = check(g5)
ok(rc == 0 and not has(res, "FAIL", ""), "active-active, sync, zero RPO: no failure", res["findings"])
ok(has(res, "RISK", "each site is sized at 50%"), "half-sized sites", res["findings"])
rc, res, _ = check(g5, "--strict")
ok(rc == 1, "--strict counts the risk", rc)

g6 = doc("g6.md", """# Reports GDS

## Hosting

Reports run in a single region with nightly backups. The service targets 99.95% availability and an RTO of 1 hour.
""")
rc, res, _ = check(g6)
ok(rc == 1 and has(res, "FAIL", "no second site") and has(res, "RISK", "a single site can't hold that"),
   "a single site", res["findings"])

g7 = doc("g7.md", """# Batch GDS

## Recovery

The batch platform keeps a pilot light in the second region. Failover is automatic. The RTO is 30 minutes.
""")
rc, res, _ = check(g7)
ok(has(res, "RISK", "RTO 30 minutes with pilot light, which usually takes an hour or more"), "pilot light under an "
   "hour", res["findings"])

g8 = doc("g8.md", """# Cache GDS

## Resilience

The cache runs hot standby with asynchronous replication; replication lag is up to 2 minutes. RPO 30 seconds.
""")
rc, res, _ = check(g8)
ok(rc == 1 and has(res, "FAIL", "RPO 30 seconds, and replication can lag up to 2 minutes"), "lag against the RPO",
   res["findings"])

proj = TMP / "proj"
doc("proj/Orders GDS v1.2.md", """# Orders GDS

## Recovery

Orders run active-passive with automatic failover and synchronous replication.
""")
doc("proj/Orders IA v1.0.md", """# Orders IA

## Requirements

The RTO is 10 minutes and the RPO is 0 minutes.
""")
rc, out, err = run(proj)
ok(rc == 0 and "RTO 10 minutes (IA Requirements)" in out and "OK   RTO 10 minutes with active-passive" in out,
   "a project folder: the IA's targets when the GDS states none", out + err)
g9 = doc("g9.md", "# Empty GDS\n\n## Scope\n\nThis document covers the user interface only.\n")
rc, out, _ = run("--gds", g9)
ok(rc == 0 and "none stated" in out, "no targets: nothing to test", out)
rc, _, err = run("--gds", TMP / "missing.md")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-recovery tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
