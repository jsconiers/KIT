#!/usr/bin/env python3
"""Tests for kit-refarch conform (1.8.15, shared/kit_conform.py): a GDS against the reference architecture kit-refarch
ranks first (found beside its index) or one given with --refarch; targets the same, stricter, weaker, different, or not
stated; normative sentences met, partly met, or not found, with the closest sentence cited; components missing and
added; a proposed kit-exceptions entry per deviation that runs as written (and adds nothing); --write, --json, --all;
a design that conforms exits 0; and the refusals. Synthetic library only.

  python3 tests/test_conform.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-refarch"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-conform-"))
KIT = TMP / "kit"
LIB = TMP / "library"
DRAFTS = LIB / "artifacts/payments-hub/drafts"
(KIT / "memory/context").mkdir(parents=True)
(LIB / "published").mkdir(parents=True)
DRAFTS.mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), PYTHONDONTWRITEBYTECODE="1")
(LIB / "published/gds-index.md").write_text(
    "| Accession | Number | Title | Version | Modified | File | Notes |\n|---|---|---|---|---|---|---|\n"
    "| LIB-1 | DS-101 | Kafka Event Streaming Platform | 2.0 | 08-Apr-2026 | `Kafka Event Streaming @ DS-101.md` | "
    "event streaming, Kafka |\n| LIB-2 | DS-103 | Payroll Reporting | 1.1 | 02-Feb-2026 | `Payroll @ DS-103.md` | |\n")
REF = LIB / "published/Kafka Event Streaming @ DS-101.md"
REF.write_text("""# Kafka Event Streaming Platform

## Targets

The platform availability is 99.95% or better. The RTO is 4 hours or less and the RPO is 15 minutes. Connections use
TLS 1.2 or later.

## Requirements

Producers must use idempotent writes. Topics must be encrypted at rest with AES-256. Consumers shall commit offsets
only after processing. Every topic must have an owner and a retention period. Retention must not exceed 30 days for
payment events.

## Components

| Component | Purpose |
|---|---|
| Kafka | The broker cluster |
| Schema Registry | Message schemas |
| Kafka Connect | Integration |
""")
GDS = DRAFTS / "Payments hub GDS v0.5.md"
GDS.write_text("""# Payments hub GDS

## Overview

The payments hub streams payment events on Kafka, with Kafka Connect for the ledger. A RabbitMQ queue feeds the legacy
batch; RabbitMQ stays until 2027.

## Resilience

Availability is 99.9%. The RTO is 8 hours; recovery is a cold redeploy.

## Security

Producers use idempotent writes. Topics are encrypted at rest with AES-256. All connections use TLS 1.3. Retention is
45 days.
""")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), "conform", *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=120)
    return r.returncode, r.stdout, r.stderr


rc, out, err = run(GDS, "--today", "2026-12-10")
ok(rc == 1 and "against \"Kafka Event Streaming Platform (DS-101 v2.0)\"" in out and "picked by kit-refarch" in out,
   "kit-refarch's first pick, found beside its index", out + err)
ok("availability: 99.9% in the design (Resilience); the reference: 99.95%. WEAKER" in out, "a weaker availability",
   out)
ok("RTO: 8 hours in the design (Resilience); the reference: 4 hours. WEAKER" in out, "a weaker RTO", out)
ok("RPO: NOT STATED in the design; the reference: 15 minutes" in out, "an unstated RPO", out)
ok("TLS version: 1.3 in the design (Security); the reference: 1.2. stricter" in out and "AES key length: 256 in the "
   "design (Security); the reference: 256. same" in out, "stricter and same targets", out)
ok("retention: 45 days in the design (Security); the reference: 30 days. DIFFERENT" in out, "a different retention",
   out)
ok("NOT MET \"Consumers shall commit offsets only after processing.\"" in out and "shall," not in out,
   "a requirement not found, without its modal words as missing terms", out)
ok("partly  \"Every topic must have an owner and a retention period.\"" in out and "Not in the design: owner, period"
   in out and "closest in the design: \"Topics are encrypted at rest with AES-256.\" (Security)" in out,
   "a requirement partly met, with the closest sentence cited (plurals match)", out)
ok("and 1 met (--all lists them)" in out, "met requirements counted", out)
ok("in the reference, not in the design: Schema Registry" in out and "in both: Kafka, Kafka Connect" in out
   and "in the design, not named by the reference: RabbitMQ" in out, "components: missing, shared, and added", out)
props = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("kit-exceptions add")]
ok(len(props) == 7 and all("--policy \"Reference architecture: Kafka Event Streaming Platform (DS-101 v2.0)\" --system "
                           "\"Payments hub\"" in x for x in props), "one proposed exception per deviation", props)
r = subprocess.run(["bash", "-c", props[-1].replace("kit-exceptions", f"{sys.executable} "
                                                     f"{REPO / 'shared/bin/kit-exceptions'}", 1)],
                   capture_output=True, text=True, env=ENV, timeout=60)
ok(r.returncode == 0 and "Schema Registry" in r.stdout and not any((LIB / "compliance").glob("*"))
   if (LIB / "compliance").exists() else r.returncode == 0 and "Schema Registry" in r.stdout,
   "a proposed entry runs as written and adds nothing without --write", r.stdout + r.stderr)
rc, out, _ = run(GDS, "--all", "--today", "2026-12-10")
ok("met     \"Producers must use idempotent writes.\"" in out, "--all lists the met ones", out)
rc, out, _ = run(GDS, "--json", "--write", "--today", "2026-12-10")
j = json.loads(out)
ok(j["counts"] == {"met": 1, "partly": 1, "not_found": 1, "deviations": 7} and j["system"] == "Payments hub",
   "--json", j.get("counts"))
ok(j["written"].endswith("artifacts/payments-hub/reviews/payments-hub-gds-v0-5-conformance-2026-12-10.md")
   and pathlib.Path(j["written"]).is_file(), "--write saves in the project's reviews/", j.get("written"))

good = DRAFTS / "Streaming GDS v1.0.md"
good.write_text("""# Streaming GDS

## Design

The platform runs Kafka with Schema Registry and Kafka Connect. Availability is 99.99%. The RTO is 2 hours and the RPO
is 5 minutes. Connections use TLS 1.2. Producers use idempotent writes; topics are encrypted at rest with AES-256.
Consumers commit offsets after processing. Each topic has an owner and a retention period; retention is 30 days.
""")
rc, out, err = run(good, "--refarch", REF)
ok(rc == 0 and "No deviations found" in out and "picked by --refarch" in out and "Proposed exception" not in out,
   "a design that conforms: exit 0", out + err)

outside = TMP / "notes/GDS draft.md"
outside.parent.mkdir()
outside.write_text(GDS.read_text())
rc, out, _ = run(outside, "--refarch", REF, "--write", "--today", "2026-12-10")
ok((KIT / "briefs/conformance/gds-draft-conformance-2026-12-10.md").is_file(),
   "outside a project: the report goes in Kit's briefs/conformance/", out)

(LIB / "published/Kafka Event Streaming @ DS-101.md").rename(LIB / "published/moved.md")
rc, out, err = run(GDS)
ok(rc == 2 and "isn't in the library; give --refarch" in err, "the first pick's file missing: says so", err)
other = DRAFTS / "Canteen menu.md"
other.write_text("# Canteen\n\nLunch is served at noon.\n")
rc, out, err = run(other)
ok(rc == 2 and "no reference architecture in the index fits" in err, "nothing fits: exit 2", err)
rc, out, err = run(TMP / "nope.md")
ok(rc == 2 and "no such file" in err, "a missing design: exit 2", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-refarch conform tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
