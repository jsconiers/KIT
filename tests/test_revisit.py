#!/usr/bin/env python3
"""Tests for kit-revisit (1.8.31): the conditions an ADR states (a "Revisit when" heading's bullets, a "Revisit when:"
line), each kind (a date, a vendor release, a threshold, one only you can check), a release fired by what you record
and by the radar's eol.json under another name, a threshold by the latest measure, conditions added in the ledger
(the ADR never changed), ack and a threshold that fires again only after falling back, the weekly review's section
(work, nothing when nothing fired), and bad input. Synthetic ADRs only.

  python3 tests/test_revisit.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-revisit"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-revisit-"))
KIT = TMP / "kit"
LIB = TMP / "lib"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
DEC = LIB / "decisions"
DEC.mkdir(parents=True)


def run(*a, today="2026-12-15"):
    env = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True, env=env, timeout=120)
    return r.returncode, r.stdout + r.stderr


rc, out = run()
ok(rc == 0 and "No revisit conditions yet" in out, "no conditions yet", out)
rc, out = run("brief")
ok(rc == 0 and out == "", "nothing fired: no section", out)
(DEC / "ADR-0012-ledger-database.md").write_text("""# Ledger database: Postgres

Date: 2026-03-02

## Decision
Use Postgres for the ledger.

## Revisit when
- PostgreSQL 17 is released
- orders per day > 50k
- 2027-06-30 (the contract renewal)
- the vendor drops on-prem support

## Consequences
- more ops work
""")
(DEC / "ADR-0013-queue.md").write_text("""# Message queue

**Revisit when:** Kafka 4 ships; storage used >= 80%
""")
(DEC / "ADR-0014-cache.md").write_text("# Cache\n\nNo conditions.\n")
before = (DEC / "ADR-0012-ledger-database.md").read_text()
rc, out = run()
ok(rc == 0 and "ADR-0012 Ledger database: Postgres" in out and "1. PostgreSQL 17 is released [waiting" in out
   and "2. orders per day > 50k [waiting: no measure recorded yet" in out and "3. 2027-06-30 [waiting: on 30-Jun-2027]" in out
   and "4. the vendor drops on-prem support [you check" in out, "the heading's bullets, each kind", out)
ok("ADR-0013 Message queue" in out and "1. Kafka 4 ships" in out and "2. storage used >= 80%" in out,
   "a Revisit when: line, split on semicolons", out)
ok("ADR-0014" not in out, "an ADR with no conditions isn't listed", out)
rc, out = run("seen", "PostgreSQL 17", "--on", "2026-12-10")
rc, out = run("measure", "Orders per day", "52,000")
rc, out = run("brief")
ok(out.startswith("Decisions to revisit\n") and "[work] 2 revisit conditions fired on 1 decision" in out
   and "- [work] ADR-0012 Ledger database: Postgres: PostgreSQL 17 is released (PostgreSQL 17 is out, recorded 10-Dec-2026)" in out
   and "orders per day > 50k (orders per day was 52,000 on 15-Dec-2026)" in out, "a recorded release and a measure fire",
   out)
rc, out = run("ack", "12", "--note", "looked again: stay")
ok(rc == 0 and "ADR-0012: revisited (1, 2)" in out, "ack the fired ones", out)
rc, out = run("brief")
ok(out == "", "acknowledged: no longer in the brief", out)
rc, out = run("--all")
ok("[revisited:" in out, "--all shows them as revisited", out)
rc, out = run("measure", "orders per day", "48000", today="2026-12-16")
rc, out = run("measure", "orders per day", "61000", today="2026-12-20")
rc, out = run("brief", today="2026-12-20")
ok("orders per day > 50k (orders per day was 61,000 on 20-Dec-2026)" in out and "PostgreSQL" not in out,
   "a threshold fires again after falling back; the release doesn't", out)
rc, out = run("brief", today="2027-06-30")
ok("2027-06-30 (30-Jun-2027 has come)" in out, "a date fires on the day", out)
radar = LIB / "radar"
radar.mkdir()
(radar / "eol.json").write_text(json.dumps([{"product": "Apache Kafka", "cycle": "4.0", "eol": "2028-01-01",
                                             "source": "x", "checked": "2026-12-01"}]))
rc, out = run("brief")
ok("ADR-0013 Message queue: Kafka 4 ships (Apache Kafka 4.0 is out, the radar's eol.json lists it)" in out,
   "the radar's eol.json fires a release under another name", out)
rc, out = run("add", "ADR-0014", "cache hit rate < 90")
ok(rc == 0 and 'ADR-0014: added "cache hit rate < 90" (a threshold)' in out, "add a condition in the ledger", out)
ok((DEC / "ADR-0012-ledger-database.md").read_text() == before and "cache hit rate"
   not in (DEC / "ADR-0014-cache.md").read_text(), "the ADR files are never changed")
rc, out = run("measure", "cache hit rate", "85")
rc, out = run("brief")
ok("ADR-0014 Cache: cache hit rate < 90" in out, "a ledger condition fires", out)
rc, out = run("drop", "ADR-0012", "1")
ok(rc == 2 and "in the ADR itself" in out, "an ADR's own condition can't be dropped here", out)
rc, out = run("drop", "ADR-0014", "1")
ok(rc == 0 and "dropped" in out, "drop a ledger condition", out)
rc, out = run("measure", "x", "lots")
ok(rc == 2 and "is a number" in out, "a measure is a number", out)
rc, out = run("seen", "Kafka")
ok(rc == 2, "seen needs a version", out)
rc, out = run("ack", "ADR-0099")
ok(rc == 2 and "nothing fired" in out, "nothing to acknowledge", out)
(DEC / "revisit-ledger.json").write_text("{broken")
rc, out = run("brief")
ok(rc != 0 and "revisit-ledger.json" in out, "an unreadable ledger stops the command", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-revisit tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
