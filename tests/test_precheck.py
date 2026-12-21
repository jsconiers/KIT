#!/usr/bin/env python3
"""Tests for kit-precheck (1.8.32): Kit's mechanical checks on one draft as one checklist, fix and note results from
each command's exit status, checks that don't apply skipped with the reason, the GDS's IA found for the drift and
hole checks, --write saving it in reviews/, and exit 1 only when something must be fixed. A throwaway project.

  python3 tests/test_precheck.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-precheck"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:2000])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-precheck-"))
LIB = T / "library"
PROJ = LIB / "artifacts/ledger"
(PROJ / "drafts").mkdir(parents=True)
KIT = T / "kit"
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT))

CLEAN = """# Ledger design

## Overview
The ledger service keeps every posting for seven years. Failover takes four hours at most.

## Resilience
Recovery time objective (RTO): 4 hours.
"""
HOLEY = CLEAN + """
Owner: Sam Sample

## Risks
Risk: the nightly batch overlaps month-end close.
The archive tier is TBD.
"""


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV,
                       timeout=600)
    return r.returncode, r.stdout, r.stderr


try:
    (PROJ / "drafts/Ledger IA v1.0.md").write_text("# Ledger impact assessment\n\n## Targets\nRecovery time objective (RTO): 4 hours.\n")
    (PROJ / "drafts/Ledger GDS v0.1.md").write_text(CLEAN)
    code, out, err = run("ledger", "Ledger GDS v0.1.md", "--json")
    d = json.loads(out)
    res = {c["check"]: c for c in d["checks"]}
    ok(code == 0 and d["ready_for_review"] and d["type"] == "GDS" and d["ia"].endswith("Ledger IA v1.0.md"),
       "a clean GDS: nothing blocks review, exit 0; its IA found in the project", (out, err))
    ok(res["holes"]["result"] == "pass" and res["IA drift"]["result"] == "pass" and res["acronyms"]["result"] == "pass",
       "holes, drift from the IA, and acronyms pass", res)
    ok(res["cover"]["result"] == "skipped" and res["cover"]["detail"] == "Word and decks only"
       and res["facts"]["detail"] == "no facts.md in the project" and res["figures"]["result"] == "skipped",
       "checks that don't apply are skipped, with the reason", res)

    (PROJ / "drafts/Ledger GDS v0.2.md").write_text(HOLEY)
    (PROJ / "facts.md").write_text("# Facts\n\n| Key | Value | Unit | Aliases | Source | Date | Agreed by |\n"
                                   "|---|---|---|---|---|---|---|\n| RTO | 2 | hours | recovery time objective | IA "
                                   "| 01-Dec-2026 | architecture board |\n")
    code, out, err = run("ledger")
    ok(code == 1 and "Ledger GDS v0.2.md" in out and "to fix before review" in out,
       "the newest draft by default; holes make it exit 1", (out, err))
    ok("FIX   holes" in out and "For the detail, run:" in out and "kit-holes" in out.split("For the detail, run:")[1],
       "the holes are a fix, with the command that shows them", out)
    code, out, err = run("ledger", "--json")
    res = {c["check"]: c for c in json.loads(out)["checks"]}
    ok(res["facts"]["result"] in ("fix", "pass", "skipped") and res["pages"]["detail"] == "no page budget in facts.md",
       "with a facts sheet, the facts check runs; no page budget, the page check is skipped", res)
    code, out, err = run("ledger", "--write")
    saved = list((PROJ / "reviews").glob("ledger-gds-v0-2-precheck-*.md"))
    ok(saved and saved[0].read_text().startswith("# Self-check of Ledger GDS v0.2.md"), "--write saves it in reviews/",
       (out, err, list((PROJ / "reviews").iterdir()) if (PROJ / "reviews").exists() else None))
    code, out, err = run("ledger", "Ledger IA v1.0.md", "--json")
    res = {c["check"]: c for c in json.loads(out)["checks"]}
    ok(json.loads(out)["type"] == "IA" and res["IA drift"]["detail"] == "not a GDS", "an IA isn't checked for drift",
       res)
    code, out, err = run("nowhere")
    ok(code == 2 and "no project folder" in err, "an unknown project: exit 2", (out, err))
    # 1.8.40 (N26): a blocking check that applies but couldn't run leaves the draft not ready.
    import contextlib
    import importlib.machinery
    import importlib.util
    import io
    os.environ.update(ENV)
    ld = importlib.machinery.SourceFileLoader("kit_precheck_n26", str(TOOL))
    pc = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(pc)
    real_run = pc.run
    pc.run = lambda args: (None, f"{args[0]} took more than 300s") if args[0] == "kit-templatecheck" else real_run(args)
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        rc = pc.main(["ledger", "Ledger GDS v0.1.md", "--json"])
    d = json.loads(said.getvalue())
    res = {c["check"]: c for c in d["checks"]}
    ok(rc == 1 and d["ready_for_review"] is False and d["complete"] is False and d["unavailable"] == 1
       and res["template"]["result"] == "unavailable" and res["cover"]["result"] == "skipped",
       "a timed-out template check: not ready, not complete, exit 1; a check that doesn't apply still skipped", d)
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        pc.main(["ledger", "Ledger GDS v0.1.md"])
    ok("couldn't run, so it isn't ready yet" in said.getvalue() and "N/A" in said.getvalue(),
       "and the checklist says so", said.getvalue())
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-precheck tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
