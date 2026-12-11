#!/usr/bin/env python3
"""Tests for the reference fact library in kit-facts (1.8.15): set (verified date, expiry from --valid-days or a year,
a change keeping the old value as superseded, --write), show with expired ones marked, due and the weekly review's
--brief line, remove, promote from a project's fact sheet, the library file from library.md's "Reference facts" line,
and check: a library fact checked in every project, a project's own fact winning, and a draft relying on an expired
fact reported as EXPIRED. Synthetic library only.

  python3 tests/test_facts_library.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-facts"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-reffacts-"))
KIT = TMP / "kit"
LIB = TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1")
SHEET = LIB / "reference/facts.md"


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


rc, out, _ = run("library", "show")
ok(rc == 0 and "No reference facts yet" in out, "an empty library says how to start", out)
rc, out, _ = run("library", "set", "Data centre count", "3", "--alias", "data centres; data centers", "--source",
                 "CMDB export 01-Dec-2026", "--by", "Infrastructure lead", "--verified", "2026-12-01")
ok(rc == 0 and "add Data centre count: 3, verified 01-Dec-2026, expires 01-Dec-2027" in out and "nothing written" in out
   and not SHEET.exists(), "set shows the row, a year's validity by default, and writes nothing without --write", out)
run("library", "set", "Data centre count", "3", "--alias", "data centres; data centers", "--source",
    "CMDB export 01-Dec-2026", "--by", "Infrastructure lead", "--verified", "2026-12-01", "--write")
rc, out, _ = run("library", "set", "Payment SLA availability", "99.95", "--unit", "%", "--source", "SLA catalogue v4",
                 "--verified", "2025-11-01", "--valid-days", "365", "--write")
ok("expires 01-Nov-2026" in out, "--valid-days sets the expiry", out)
run("library", "set", "Card BIN ranges", "12", "--source", "card scheme letter", "--verified", "2026-11-20",
    "--expires", "2026-12-31", "--scope", "cards", "--write")
text = SHEET.read_text()
ok("| Key | Value | Unit | Aliases | Source | Verified | By (role) | Superseded | Expires | Scope |" in text
   and "| Card BIN ranges | 12 |  |  | card scheme letter | 20-Nov-2026 |  |  | 31-Dec-2026 | cards |" in text,
   "the library table, with its expiry and scope", text)
rc, out, _ = run("library", "show")
ok("EXPIRED 01-Nov-2026" in out and "due 31-Dec-2026" in out and "until 01-Dec-2027" in out and "[scope: cards]" in out,
   "show marks expired and due facts", out)
rc, out, _ = run("library", "due")
ok(rc == 1 and out.splitlines()[0].startswith("EXPIRED 01-Nov-2026  Payment SLA availability")
   and "due     31-Dec-2026  Card BIN ranges" in out and "Data centre" not in out, "due lists expired, then due", out)
rc, out, _ = run("library", "due", "--brief")
ok(rc == 0 and out.startswith("Reference facts\n[work] Reference facts to verify again: 2 (1 expired): Payment SLA availability "
                              "expired 01-Nov-2026; Card BIN ranges due 31-Dec-2026."), "the weekly review's line", out)
rc, out, _ = run("library", "due", "--brief", "--days", "5")
ok(out.count("due 31-Dec") == 0 and "expired 01-Nov-2026" in out, "--days narrows what's due", out)
rc, out, _ = run("library", "set", "Data centre count", "4", "--source", "CMDB export 09-Dec-2026", "--write")
ok("change Data centre count: 4 (was 3)" in out and "| Data centre count | 4 |" in SHEET.read_text()
   and "| 3 | 09-Dec-2026" not in SHEET.read_text() and "| 3 |" in SHEET.read_text().split("Data centre count")[1]
   .split("\n")[0], "a change keeps the old value as superseded", SHEET.read_text())

# drafts checked against the library
(PROJ / "drafts/Payments hub IA v1.3.md").write_text(
    "# Scope\n\nThe hub runs in 3 data centres. Payment SLA availability is 99.95%.\n")
rc, out, err = run("check", "payments-hub", "Payments hub IA v1.3.md")
ok(rc == 1 and "checked against 3 fact(s), 3 of them from the reference library" in out,
   "a project with no fact sheet is still checked against the library", out + err)
ok("STALE    Data centre count: Scope, paragraph 1 still uses 3, superseded by 4" in out, "a superseded library value",
   out)
ok("EXPIRED  Payment SLA availability: the draft relies on a reference fact that expired 01-Nov-2026" in out,
   "a draft relying on an expired fact", out)
run("set", "payments-hub", "Data centre count", "3", "--alias", "data centres", "--write")
rc, out, _ = run("check", "payments-hub", "Payments hub IA v1.3.md")
ok("checked against 3 fact(s), 2 of them from the reference library" in out and "STALE    Data centre" not in out
   and "agrees:" in out and "Data centre count" in out.split("agrees:")[1], "the project's own fact wins", out)
rc, out, _ = run("check", "payments-hub", "Payments hub IA v1.3.md", "--json")
j = json.loads(out)
facts = {f["key"]: f for f in j[0]["facts"]}
ok(facts["Payment SLA availability"].get("reference") is True and facts["Payment SLA availability"]["expires"] ==
   "01-Nov-2026" and not facts["Data centre count"].get("reference"), "--json marks library facts", facts)

# promote and remove
rc, out, _ = run("library", "promote", "payments-hub", "Data centre count", "--valid-days", "180", "--write")
ok("change Data centre count: 3 (was 4)" in out and "expires 08-Jun-2027" in out, "promote copies a project fact in",
   out)
rc, out, _ = run("library", "remove", "Card BIN ranges", "--write")
ok("Card BIN ranges" not in SHEET.read_text(), "remove", out)

# the library file from library.md
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n- **Reference facts:** "
                                               f"`shared/verified-facts.md`\n")
run("library", "set", "Region count", "2", "--source", "architecture board", "--write")
ok((LIB / "shared/verified-facts.md").is_file(), "library.md's Reference facts line names the file")
rc, out, err = run("library", "set", "Owner", "x", "--by", "someone@example.com")
ok(rc == 2 and "by role" in err, "no addresses", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-facts library tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
