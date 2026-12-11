#!/usr/bin/env python3
"""Tests for kit-airegister, the AI system register (1.8.18): the register started from its template on the first
--write, rows added and changed (read-only without --write), control IDs read in any spelling and unknown ones
refused, tiers by their EU AI Act names, owners as roles, credentials refused; check (missing fields, a high tier's
four functions and must-haves, personal data, a vendor's model, a prohibited use still live, overdue reviews);
suggest; the AI RMF list; --register; --json. A throwaway library.

  python3 tests/test_airegister.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-airegister"
sys.path.insert(0, str(REPO / "shared"))
import kit_airmf as rmf  # noqa: E402

fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


ok(len(rmf.CORE) == 72 and sum(1 for c in rmf.CORE if c.startswith("MEASURE")) == 22, "the AI RMF Core: 72 "
   "subcategories, 22 of them MEASURE", len(rmf.CORE))
ok(rmf.parse("gv 1.6, MAP-1.1; Ms 2.10 and MG4.1, GOVERN 9.9") ==
   (["GOVERN 1.6", "MAP 1.1", "MEASURE 2.10", "MANAGE 4.1"], ["GOVERN 9.9"]), "IDs in any spelling",
   rmf.parse("gv 1.6, MAP-1.1; Ms 2.10 and MG4.1, GOVERN 9.9"))

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-airegister-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
LIB.mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
REG = LIB / "compliance/ai-system-register.md"
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, _ = run()
ok(rc == 0 and "No register yet" in out, "no register yet", out)
rc, out, err = run("add", "Ticket triage assistant", "--model", "Azure OpenAI GPT-5 (vendor)", "--data",
                   "Service desk tickets with employee names", "--tier", "limited", "--owner", "Service desk lead",
                   "--controls", "GV 1.6, MP 1.1")
ok(rc == 0 and "AI-0001: Ticket triage assistant [medium, proposed]" in out and "read-only" in out
   and not REG.exists(), "add is read-only without --write; limited reads as medium", (out, err))
ok("to look at: medium tier, no controls from MEASURE, MANAGE" in out and "MEASURE 2.10" in out, "what to look at",
   out)
rc, out, err = run("add", "Ticket triage assistant", "--model", "Azure OpenAI GPT-5 (vendor)", "--data",
                   "Service desk tickets with employee names", "--tier", "limited", "--owner", "Service desk lead",
                   "--controls", "GV 1.6, MP 1.1", "--write")
text = REG.read_text()
ok(rc == 0 and "| AI-0001 | Ticket triage assistant | Azure OpenAI GPT-5 (vendor) |" in text and "<AI-0001>" not in text
   and "GOVERN 1.6, MAP 1.1" in text, "the register started from the template, the example row replaced", text)
run("add", "Fraud scoring", "--model", "In-house gradient boosting v3", "--data", "Card transactions",
    "--tier", "high", "--owner", "Fraud analytics lead", "--controls",
    "GOVERN 1.4, MAP 5.1, MEASURE 2.6, MEASURE 2.11, MANAGE 2.4", "--status", "live", "--reviewed", "2026-03-01",
    "--write")
run("add", "Emotion recognition in interviews", "--model", "Vendor X", "--data", "Video", "--tier",
    "unacceptable", "--owner", "HR", "--status", "approved", "--reviewed", "2026-11-01", "--write")
rc, out, _ = run("list", "--json")
rows = {r["id"]: r for r in json.loads(out)}
ok(list(rows) == ["AI-0001", "AI-0002", "AI-0003"] and rows["AI-0003"]["tier"] == "prohibited", "IDs and tiers",
   rows)
rc, out, _ = run("check", "--json")
probs = {}
for p in json.loads(out)["problems"]:
    probs.setdefault(p["id"], []).append(p["problem"])
ok(rc != 0 and any("no controls from MEASURE, MANAGE" in p for p in probs["AI-0001"])
   and any("MEASURE 2.10, GOVERN 6.1, MANAGE 3.1" in p for p in probs["AI-0001"]),
   "medium tier, personal data, a vendor's model", probs.get("AI-0001"))
ok(probs.get("AI-0002") == ["last reviewed 01-Mar-2026, more than 6 months ago"],
   "a high tier fully covered, but its review is overdue", probs.get("AI-0002"))
ok(any("a prohibited use that is approved" in p for p in probs["AI-0003"]), "a prohibited use", probs.get("AI-0003"))
rc, out, _ = run("suggest", "1")
ok("AI-0001 Ticket triage assistant [medium]" in out and "MEASURE 2.10: Privacy risk is examined" in out
   and 'kit-airegister set AI-0001 --add-controls "' in out, "suggest", out)
rc, out, _ = run("set", "AI-0001", "--add-controls", "MS 2.10, GV 6.1, MG 3.1, MP 2.2, MS 2.3, MG 1.3", "--status",
                 "live", "--reviewed", "10-Dec-2026", "--write")
ok(rc == 0 and "changed AI-0001" in out, "set --write", out)
rc, out, _ = run("check", "--json")
left = [p for p in json.loads(out)["problems"] if p["id"] == "AI-0001"]
ok(left == [], "covered and reviewed: nothing left for AI-0001", left)
rc, out, _ = run("set", "AI-0002", "--reviewed", "2026-12-01", "--write")
rc, out, _ = run("set", "AI-0003", "--status", "retired", "--write")
rc, out, _ = run("check")
ok(rc == 0 and "Everything is filled in, covered, and reviewed on time." in out, "a clean register: exit 0", out)
rc, _, err = run("add", "X", "--model", "m", "--data", "d", "--tier", "high", "--owner", "pat@example.com")
ok(rc == 2 and "is a role" in err, "an owner that's an address", err)
rc, _, err = run("add", "X", "--model", "m", "--data", "d", "--tier", "extreme", "--owner", "Lead")
ok(rc == 2 and "--tier is low" in err, "an unknown tier", err)
rc, _, err = run("add", "X", "--model", "m", "--data", "d", "--tier", "low", "--owner", "Lead", "--controls", "MAP 9.1")
ok(rc == 2 and "not AI RMF subcategories: MAP 9.1" in err, "an unknown control", err)
rc, _, err = run("add", "X", "--model", "m", "--data", "d", "--tier", "low", "--owner", "Lead", "--notes",
                 "key " + "sk-ant-" + "a" * 30)
ok(rc == 2 and "credential" in err, "a credential refused", err)
rc, out, _ = run("controls", "MS", "--search", "privacy")
ok(out.strip() == "MEASURE 2.10  Privacy risk is examined and documented", "the AI RMF list, searched", out)
other = TMP / "other.md"
rc, out, _ = run("add", "Code assistant", "--model", "Claude", "--data", "Source code", "--tier", "low", "--owner",
                 "Engineering lead", "--register", other, "--write")
ok(rc == 0 and other.exists() and "| AI-0001 | Code assistant |" in other.read_text(), "--register", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-airegister tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
