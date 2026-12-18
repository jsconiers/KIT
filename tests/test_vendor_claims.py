#!/usr/bin/env python3
"""Tests for the vendor claims log (kit-vendors claims, 1.8.33): add (kind and due date worked out from the words: a
quarter, a month, a price, an SLA), list with the contract and roadmap, set (kept, slipped) with the check kept,
renewal, due (past due, a meeting with the vendor on the calendar, a renewal within 90 days, "not in the contract"),
extract from minutes (proposals, then --write), the brief's line, owner-only storage, and a credential scrubbed.

  python3 tests/test_vendor_claims.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-vendors"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-vclaims-"))
KIT, LIB = T / "kit", T / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
LIB.mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-17", HOME=str(T / "home"))


def v(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV,
                       timeout=60)
    return r.returncode, r.stdout + r.stderr


try:
    code, out = v("claims", "add", "Acme Storage", "Object lock will be GA in Q1 2027", "--source", "meeting 10-Dec-2026")
    ok(code == 0 and "VC-0001" in out and "(date, due 31-Mar-2027)" in out and "not in the contract yet" in out,
       "a quarter becomes a due date; the kind is date", out)
    code, out = v("claims", "add", "Acme Storage", "Renewal price stays at $42 per seat", "--contract",
                  "Order form 3.2: $42 per seat to 2027")
    ok(code == 0 and "VC-0002" in out and "(price" in out, "a price claim", out)
    code, out = v("claims", "add", "Globex", "99.95% uptime for the managed tier", "--due", "01-Dec-2026")
    ok(code == 0 and "(sla, due 01-Dec-2026)" in out, "an SLA claim with its own due date", out)
    code, out = v("claims", "add", "Acme Storage", "Support portal SSO by March")
    data = json.loads((LIB / "vendor-evaluations/claims.json").read_text())
    ok(data["claims"][-1]["due"] == "2027-03-31", "'by March' becomes the end of March", data["claims"][-1])
    ok(os.name == "nt" or oct((LIB / "vendor-evaluations/claims.json").stat().st_mode & 0o777) == "0o600", "owner-only")

    code, out = v("claims", "renewal", "Globex", "15-Feb-2027")
    ok(code == 0 and "15-Feb-2027" in out, "a renewal date", out)
    cal = T / "cal.json"
    cal.write_text(json.dumps([{"title": "Acme Storage quarterly review", "start": "2026-12-22T10:00:00"},
                               {"title": "Team lunch", "start": "2026-12-19T12:00:00"}]))
    code, out = v("claims", "due", "--calendar", cal, "--json")
    due = {d["id"]: d["why"] for d in json.loads(out)}
    ok(any("meeting 22-Dec-2026" in w for w in due.get("VC-0001", [])), "a meeting with the vendor soon", due)
    ok(any("past due 01-Dec-2026" in w for w in due.get("VC-0003", [])) and any("renewal 15-Feb-2027" in w for w in
                                                                                due["VC-0003"]),
       "past due, and the renewal within 90 days", due)
    code, out = v("claims", "due", "--calendar", cal)
    ok("(not in the contract)" in out.split("VC-0001")[1].split("\n")[0], "says when a claim isn't in the contract", out)

    code, out = v("claims", "set", "VC-0003", "--status", "slipped", "--note", "99.9% in November")
    data = json.loads((LIB / "vendor-evaluations/claims.json").read_text())
    c3 = next(c for c in data["claims"] if c["id"] == "VC-0003")
    ok(c3["status"] == "slipped" and c3["checks"][-1]["note"] == "99.9% in November", "set keeps the check", c3)
    code, out = v("claims", "due", "--calendar", cal, "--json")
    ok("VC-0003" not in out, "a settled claim isn't raised again", out)
    code, out = v("claims", "list", "Acme Storage")
    ok("VC-0001" in out and "VC-0002" in out and "contract: Order form 3.2" in out and "Globex" not in out,
       "list by vendor, with the contract beside it", out)

    minutes = T / "minutes.md"
    key = "sk-" + "a" * 24
    minutes.write_text("# Vendor sync\n\n- Initech said they will ship the CSV export by February 2027.\n"
                       f"- Initech's rep shared a key {key} by mistake.\n- We discussed lunch.\n"
                       "- Initech committed to a 10% discount on renewal.\n")
    code, out = v("claims", "extract", minutes, "--vendor", "Initech")
    ok(code == 0 and "CSV export" in out and "10% discount" in out and "lunch" not in out and "(2 proposed" in out,
       "extract proposes the promises", out)
    code, out = v("claims", "extract", minutes, "--vendor", "Initech", "--write")
    data = json.loads((LIB / "vendor-evaluations/claims.json").read_text())
    ok(code == 0 and sum(1 for c in data["claims"] if c["vendor"] == "Initech") == 2
       and key not in json.dumps(data), "--write adds them; no credential is kept", out)

    code, out = v("claims", "brief", "--calendar", cal)
    ok(out.startswith("Vendor claims to raise [work]:") and "Acme Storage" in out, "the weekly review's line", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nvendor claims tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
