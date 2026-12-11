#!/usr/bin/env python3
"""Tests for kit-patterns (1.8.15): a pattern card drawn only from a document kit-signoff records as approved (or with
--force, marked NOT APPROVED), each part cited to its section ("not stated" where the source is silent), components,
targets, decisions, when to use, risks, tags, where it came from (version, approver role, SHA-256), --write into the
patterns folder (not over a card without --force), list, find, and check (a source edited since, or gone). Synthetic
library only.

  python3 tests/test_patterns.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-patterns"
SIGNOFF = REPO / "shared/bin/kit-signoff"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-patterns-"))
KIT = TMP / "kit"
LIB = TMP / "library"
PROJ = LIB / "artifacts/streaming"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1")


def run(*a, tool=TOOL):
    r = subprocess.run([sys.executable, str(tool), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=120)
    return r.returncode, r.stdout, r.stderr


GDS = PROJ / "drafts/Streaming GDS v1.0.md"
GDS.write_text("""# Event Streaming GDS

| Field | Value |
|---|---|
| Version | 1.0 |

## 1 Purpose

Give every team one way to publish and consume business events in near real time. Replace point-to-point file drops.

## 2 Scope

All payment and ledger events. Batch files stay out of scope.

## 3 Solution overview

A managed Kafka cluster in two regions, with Schema Registry for contracts and Kafka Connect for the ledger.

| Component | Purpose |
|---|---|
| Kafka | The broker cluster |
| Schema Registry | Message schemas |
| Kafka Connect | Integration with the ledger |

## 4 Non-functional requirements

Availability is 99.95%. The RTO is 2 hours and the RPO is 5 minutes. Connections use TLS 1.2.

## 5 Key design decisions

- ADR-0004: Kafka over RabbitMQ for event streaming.
- ADR-0007: one topic per event type.

## 6 Risks

| ID | Risk | Rating | Mitigation |
|---|---|---|---|
| R-1 | Cost grows with retention | Medium | 7-day default retention |
| R-2 | Schema changes break consumers | High | Compatibility checks in CI |
""")

rc, out, err = run("draft", GDS)
ok(rc == 1 and "isn't an approved document (no version of it is signed off)" in err and "--force" in err,
   "a document nobody approved: refused", err)
run("add", "streaming", GDS, "--by", "ARB chair", "--how", "arb", "--date", "2026-12-02", "--write", tool=SIGNOFF)
rc, out, err = run("draft", GDS)
ok(rc == 0 and out.startswith("# Pattern: Event Streaming"), "an approved document: a card, named without GDS",
   out + err)
ok("| Approved | yes: v1.0 signed off by ARB chair (kit-signoff) |" in out and "| Drawn from | Streaming GDS v1.0.md "
   "(GDS, version 1.0) |" in out and "| Source SHA-256 | " in out, "where it came from and who approved it", out)
ok("- Give every team one way to publish and consume business events in near real time. [§1 Purpose]" in out,
   "the problem, cited", out)
ok("- Kafka Connect: Integration with the ledger [§3 Solution overview]" in out
   and out.count("Kafka Connect: Integration") == 1, "components from the component table, listed once", out)
ok("- RTO: 2 hours [§4 Non-functional requirements]" in out and "- availability: 99.95%" in out, "targets", out)
ok("- ADR-0004: Kafka over RabbitMQ for event streaming. [§5 Key design decisions]" in out, "decisions", out)
ok("## When to use it, and when not\n\n- Not stated in the source." in out, "a part the source doesn't have", out)
risks = out.split("## Known risks")[1]
ok(risks.index("Schema changes") < risks.index("Cost grows"), "risks highest rating first", risks)
ok("kafka" in out.split("| Tags |")[1].split("|")[0] and "field" not in out.split("| Tags |")[1].split("|")[0],
   "tags from the components and products, not table words", out)
ok("(not saved; --write saves it" in out and not (LIB / "patterns").exists(), "nothing saved without --write")
rc, out, _ = run("draft", GDS, "--write")
card = LIB / "patterns/event-streaming.md"
ok(rc == 0 and card.is_file(), "--write saves it in the patterns folder", out)
rc, out, err = run("draft", GDS, "--write")
ok(rc == 2 and "already there; --force replaces it" in err, "not over an existing card", err)

rc, out, _ = run("list")
ok("Event Streaming: from Streaming GDS v1.0.md (GDS, version 1.0), approved" in out, "list", out)
rc, out, _ = run("find", "an", "event", "platform", "on", "Kafka", "--json")
j = json.loads(out)
ok(j and j[0]["name"] == "Event Streaming" and "kafka" in j[0]["matched"], "find ranks the cards for a demand", j)
rc, out, _ = run("find", "payroll", "reporting")
ok(rc == 1 and "No pattern card fits" in out, "find with nothing fitting", out)
rc, out, _ = run("check")
ok(rc == 0 and "Every card matches its source." in out, "check: the source is unchanged", out)

GDS.write_text(GDS.read_text() + "\n## 7 Notes\n\nEdited after approval.\n")
rc, out, _ = run("check")
ok(rc == 1 and "has changed since the card was drawn" in out, "check: the source changed", out)
rc, out, err = run("draft", GDS)
ok(rc == 1 and "it changed after it was signed off" in err, "an edited copy isn't the approved one", err)
rc, out, _ = run("draft", GDS, "--force", "--name", "Streaming draft")
ok(rc == 0 and "NOT APPROVED (the file changed after it was signed off); drawn with --force" in out
   and out.startswith("# Pattern: Streaming draft"), "--force draws one, marked NOT APPROVED, with --name", out)
GDS.unlink()
rc, out, _ = run("check")
ok(rc == 1 and "isn't in the library any more" in out, "check: the source is gone", out)

outside = TMP / "loose.md"
outside.write_text("# Loose design\n\n## Purpose\n\nA thing.\n")
rc, out, err = run("draft", outside)
ok(rc == 1 and "isn't in a project with a sign-off ledger" in err, "a file outside any project: refused", err)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-patterns tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
