#!/usr/bin/env python3
"""Tests for kit-wsjf (1.8.33): the cost-of-delay order of a demand register: value from a Value column or the
priority, time from the date, risk from the words, size from a size column in any of its forms (a guess when there's
none), closed rows left out, your adjustments winning with their reason, explain, the movers against the register's
own priority, the brief's lines, the register untouched, and nothing without a register.

  python3 tests/test_wsjf.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-wsjf"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-wsjf-"))
KIT, LIB = T / "kit", T / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(LIB / "demands").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
REG = LIB / "demands/REGISTER.md"
REG.write_text("""# Demand register

| # | Title | Status | Priority | Due | Project | Size | Note |
|---|---|---|---|---|---|---|---|
| DM-101 | Log retention change for the audit | In progress | P2 | 10-Jan-2027 | Records | S | |
| DM-102 | New dashboard theme | Open | P1 | 30-Jun-2027 | Portal | XL | |
| DM-103 | Patch the TLS certificate expiry on the gateway | Open | P3 | 20-Dec-2026 | Edge | 2d | |
| DM-104 | Retire the old file share | Closed | P1 | 01-Dec-2026 | Storage | M | |
| DM-105 | Capacity plan refresh | Open | | | Infra | | blocks DM-106 |
| DM-106 | Migrate reporting jobs | Open | Low | 15-Mar-2027 | Reporting | 13 | |
""")
before = REG.read_text()
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-17")
ENV.pop("WSJF_BRIEF", None)


def w(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=dict(ENV, **env),
                       timeout=60)
    return r.returncode, r.stdout + r.stderr


try:
    code, out = w("--json")
    items = json.loads(out)
    by = {e["number"]: e for e in items}
    ok(code == 0 and "DM-104" not in by and len(items) == 5, "closed rows are left out", list(by))
    e = by["DM-103"]
    ok(e["time"] == 8 and e["risk"] == 8 and e["value"] == 2 and e["size"] == 4 and e["wsjf"] == 4.5,
       "a P3 certificate fix due in three days, two days' work: (2 + 8 + 8) / 4", e)
    ok([x["number"] for x in items] == ["DM-101", "DM-103", "DM-105", "DM-102", "DM-106"],
       "small, urgent, risky work outranks a big P1 nice-to-have", [(x["number"], x["wsjf"]) for x in items])
    ok(by["DM-101"]["risk"] == 8 and "audit" in by["DM-101"]["why"]["risk"], "risk words are named", by["DM-101"])
    ok(by["DM-105"]["size_guess"] and by["DM-105"]["value"] == 3 and by["DM-105"]["risk"] == 5,
       "no size: a guess, marked; 'blocks' counts as unblocking others", by["DM-105"])
    ok(by["DM-106"]["size"] == 13 and by["DM-106"]["value"] == 2, "story points and a Low priority", by["DM-106"])
    ok(by["DM-102"]["was"] == 1 and by["DM-102"]["moved"] == -3 and by["DM-105"]["was"] == 5
       and by["DM-105"]["moved"] == 2, "how far each moved from the register's own priority order",
       [(x["number"], x["was"], x["moved"]) for x in items])

    (KIT / "memory/context/wsjf.md").write_text("# My adjustments\n\n- DM-102: value 10, size 3 (the board asked for it)\n")
    code, out = w("explain", "DM-102")
    ok("value 10: your adjustment (the board asked for it)" in out and "size 3: your adjustment" in out
       and "WSJF (10 + 1 + 1) / 3 = 4" in out, "your adjustments win, with their reason", out)

    code, out = w("--write")
    saved = KIT / "briefs/wsjf-2026-12-17.md"
    ok(code == 0 and saved.exists() and "| 1 | DM-101 |" in saved.read_text() and "[work]" in saved.read_text()
       and "Sizes guessed" in saved.read_text(), "--write saves the table, tagged work", out[-400:])
    ok(REG.read_text() == before, "the register is never changed")

    code, out = w("brief")
    ok(out.startswith("Cost-of-delay order [work]: DM-101 (9), DM-103 (4.5)") and "DM-102 down 1" not in out,
       "the weekly review's lines", out)
    code, out = w("brief", WSJF_BRIEF="off")
    ok(out == "", "WSJF_BRIEF off: nothing", out)
    REG.unlink()
    code, out = w("brief")
    ok(code == 0 and out == "", "no register: nothing in the brief", out)
    code, out = w()
    ok(code == 1 and "no demand register" in out, "and the command says so", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-wsjf tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
