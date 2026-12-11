#!/usr/bin/env python3
"""Tests for kit-iadrift, IA-to-GDS drift (1.8.17): targets weaker or not stated in the design; commitments the design
contradicts (resilience, MFA, regions named), says both ways, or doesn't state; options considered and rejected not
counted as commitments; agreeing documents; a deviation entry and an IA update offered for each drift; picking the
latest IA and GDS from a project folder; Word files; --json; exit codes; nothing written. Synthetic documents only.

  python3 tests/test_iadrift.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-iadrift"
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as fx  # noqa: E402

fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-iadrift-"))
kit = tmp / "kit"
(kit / "memory/context").mkdir(parents=True)
env = dict(os.environ, KIT_DIR=str(kit), PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env,
                       timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


IA = """# Payments hub IA

## 3. Non-functional requirements

The platform must run active-active across us-east-1 and us-west-2.
Availability must be at least 99.95%.
RTO is 1 hour and RPO is 15 minutes.
All administrator access requires MFA.
Data is encrypted at rest with AES-256.
Traffic is encrypted in transit with TLS 1.2 or later.
Users sign in with single sign-on.

## 4. Options considered

Active-passive was considered and rejected.
"""
GDS = """# Payments hub GDS

## 4. Deployment

The service runs active-passive, with us-east-1 primary and us-east-2 as the standby.
Availability target: 99.9%.
RTO is 4 hours; RPO is 15 minutes.
Administrators sign in without MFA from the jump host.
Data is encrypted at rest using AES-256.
Users sign in with SSO.

## 9. Alternatives

We considered active-active but chose active-passive to save cost.
"""
ia, gds = tmp / "ia.md", tmp / "gds.md"
ia.write_text(IA)
gds.write_text(GDS)
before = {p: p.read_bytes() for p in (ia, gds)}
rc, out, err = run("--ia", ia, "--gds", gds, "--json")
ok(rc == 1, "exit 1 when something has drifted", (rc, err))
res = json.loads(out)
by = {i["what"]: i for i in res["items"]}
ok(by["Resilience"]["status"] == "contradicts" and by["Resilience"]["ia"] == "active-active"
   and by["Resilience"]["gds"] == "active-passive", "resilience contradicted (the options sections don't count)",
   by.get("Resilience"))
ok(by["Multi-factor authentication"]["status"] == "contradicts"
   and by["Multi-factor authentication"]["gds"] == "not used", "MFA dropped (\"without MFA\")",
   by.get("Multi-factor authentication"))
ok(by["Regions named"]["status"] == "contradicts" and "us-west-2" in by["Regions named"]["note"]
   and "us-east-2" in by["Regions named"]["note"], "a region dropped and one added", by.get("Regions named"))
ok(by["availability"]["status"] == "weaker" and by["RTO"]["status"] == "weaker" and by["RPO"]["status"] == "agrees",
   "targets: weaker and the same", [by[k]["status"] for k in ("availability", "RTO", "RPO")])
ok(by["TLS version"]["status"] == "not stated" and by["Encryption in transit"]["status"] == "not stated",
   "not stated in the design", [by[k]["status"] for k in ("TLS version", "Encryption in transit")])
ok(by["Encryption at rest"]["status"] == "agrees" and by["Single sign-on"]["status"] == "agrees",
   "commitments that agree, worded differently (single sign-on and SSO)",
   [by[k]["status"] for k in ("Encryption at rest", "Single sign-on")])
dev = by["Resilience"]["ways_out"]["deviation"]
ok(dev.startswith("kit-exceptions add --policy \"Impact assessment: Payments hub IA\" --system \"Payments hub\"")
   and "active-passive in the design; the IA commits to active-active" in dev
   and "update the IA at 3. Non-functional requirements" in by["Resilience"]["ways_out"]["update_ia"],
   "a deviation entry and an IA update offered", by["Resilience"]["ways_out"])
ok("state_it" in by["TLS version"]["ways_out"] and "State TLS version in the design" in
   by["TLS version"]["ways_out"]["state_it"], "what isn't stated: state it in the design", by["TLS version"])
rc, out, _ = run("--ia", ia, "--gds", gds)
ok("The design contradicts the IA" in out and "Weaker targets" in out and "Not stated in the design" in out
   and "Agree" not in out.split("\n\n")[-2], "the report", out)
rc, out, _ = run("--ia", ia, "--gds", gds, "--all")
ok("\nAgree\n" in out and "Encryption at rest" in out, "--all lists what agrees", out)
ok(all(p.read_bytes() == b for p, b in before.items()), "nothing written")

# The design says it both ways.
both = tmp / "both.md"
both.write_text("# Payments hub GDS\n\n## 4. Access\n\nAll administrators use MFA.\n"
                "Break-glass accounts sign in without MFA.\n")
rc, out, _ = run("--ia", ia, "--gds", both, "--json")
m = {i["what"]: i for i in json.loads(out)["items"]}["Multi-factor authentication"]
ok(m["status"] == "also says otherwise" and m["gds"] == "not used", "said both ways", m)

rc, out, _ = run("--ia", ia, "--gds", ia)
ok(rc == 0 and "No drift found" in out, "no drift: exit 0", (rc, out))

# A project folder: the latest IA and GDS, in Word.
proj = tmp / "lib/artifacts/payments-hub"
(proj / "drafts").mkdir(parents=True)
fx.docx(proj / "drafts/Payments hub IA v0.3.docx", [("title", "Payments hub IA"), ("h1", "3. Requirements"),
                                                     ("p", "The platform runs active-passive.")])
fx.docx(proj / "drafts/Payments hub IA v0.4.docx", [("title", "Payments hub IA"), ("h1", "3. Requirements"),
                                                     ("p", "The platform runs active-active in two regions."),
                                                     ("p", "RTO is 30 minutes.")])
fx.docx(proj / "drafts/Payments hub GDS v0.2.docx", [("title", "Payments hub GDS"), ("h1", "5. Deployment"),
                                                      ("p", "The platform runs active-active in two regions."),
                                                      ("p", "The RTO is 2 hours.")])
(kit / "memory/context/library.md").write_text(f"**Library root:** `{(tmp / 'lib').as_posix()}`\n")
rc, out, err = run("payments-hub", "--json")
r = json.loads(out) if out.strip().startswith("{") else {}
st = {i["what"]: i["status"] for i in r.get("items", [])}
ok(r.get("ia", "").endswith("Payments hub IA v0.4.docx") and st.get("Resilience") == "agrees"
   and st.get("RTO") == "weaker" and st.get("Regions") == "agrees", "a project: the latest IA, Word files", (st, err))
rc, out, err = run("nowhere")
ok(rc == 2 and "no project folder" in err, "an unknown project", err)
rc, out, err = run("--ia", tmp / "missing.md", "--gds", gds)
ok(rc == 2 and "no such file" in err, "a missing file", err)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-iadrift tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
