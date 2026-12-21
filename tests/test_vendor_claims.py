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
    # 1.8.40: a claim as a proposed acceptance test
    code, out = v("claims", "test", "VC-0003")
    ok(code == 0 and "Pass condition: the measured figure is at least 99.95% over the 30 days." in out
       and "Judged by: the service owner (never the vendor)." in out and "our monitoring export" in out
       and "read-only; --write keeps it on VC-0003" in out, "test: an SLA claim measured by us, with its pass mark", out)
    code, out = v("claims", "test", "VC-0002", "--judge", "Acme Storage account team")
    ok(code == 1 and "the judge can't be the vendor" in out, "the vendor can't judge its own claim", out)
    code, out = v("claims", "test", "VC-0002", "--write")
    data = json.loads((LIB / "vendor-evaluations/claims.json").read_text())
    c2 = next(c for c in data["claims"] if c["id"] == "VC-0002")
    ok(code == 0 and "the quoted price is no more than $42 per seat" in out and "Judged by: procurement" in out
       and "The contract: Order form 3.2" in out and c2.get("test", {}).get("judge") == "procurement",
       "test --write: a price claim against a written quote, kept on the claim", out)
    code, out = v("claims", "test", "VC-0001", "--days", "45")
    ok("generally available (not beta or preview) on or before 31-Mar-2027" in out
       and "the claim isn't in it yet: put the pass condition in it" in out, "test: a date claim", out)
    code, out = v("claims", "list", "Acme Storage")
    ok("acceptance test: the quoted price is no more than $42 per seat" in out, "list shows the test kept", out)

    # 1.8.40: the exit-plan register
    code, out = v("exits")
    ok(code == 0 and "no exit plans yet" in out, "exits: none yet", out)
    code, out = v("exits", "add", "Globex", "--platform", "managed database", "--data-out",
                  "nightly export to our bucket, CSV and a SQL dump", "--switching-cost",
                  "about three months of two engineers; no exit fee")
    ok(code == 0 and "Globex (managed database): renewal (claims log) 15-Feb-2027; never reviewed" in out
       and "! the renewal (claims log) is 15-Feb-2027, in 60 days: review the exit plan before it" in out,
       "exits add: the claims log's renewal is the contract end; a quarter before it, flagged", out)
    code, out = v("exits", "add", "Acme Storage", "--contract-end", "2028-06-30", "--reviewed", "2026-01-10")
    ok(code == 0 and "how the data gets out isn't written down" in out and "switching cost isn't written down" in out
       and "!" not in out, "exits add: what's missing said, nothing urgent", out)
    code, out = v("exits", "add", "Globex")
    ok(code == 1 and "already has an exit plan" in out, "exits add twice is refused", out)
    code, out = v("exits", "set", "Acme Storage", "--data-out", "api key sk-" + "b" * 24)
    ok(code == 1 and "looks like a credential" in out, "credential-like text refused", out)
    code, out = v("exits", "due")
    ok(code == 0 and "Globex" in out and "Acme Storage" not in out, "exits due: only the one ending within a quarter",
       out)
    code, out = v("exits", "brief")
    ok(out.startswith("Exit plans to review [work]: 1 (Globex): a contract ends within 91 days"), "the weekly line",
       out)
    code, out = v("exits", "reviewed", "Globex")
    code, out = v("exits", "due")
    ok("no exit plan needs a look" in out, "reviewed within the quarter: no longer flagged", out)
    code, out = v("exits", "set", "Acme Storage", "--contract-end", "2026-12-01")
    ok("! the contract end 01-Dec-2026 has passed: set the new one" in out, "a contract end passed is flagged", out)
    code, out = v("exits", "--json")
    rows = json.loads(out)
    ok({r["vendor"]: r["urgent"] for r in rows} == {"Globex": False, "Acme Storage": True}
       and next(r for r in rows if r["vendor"] == "Globex")["contract_end_used"] == "2027-02-15", "exits --json", out)
    ok(os.name == "nt" or oct((LIB / "vendor-evaluations/exits.json").stat().st_mode & 0o777) == "0o600",
       "the register is owner-only")
    code, out = v("exits", "remove", "Acme Storage")
    ok("removed" in out and "Acme Storage" not in v("exits")[1], "exits remove", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nvendor claims tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
