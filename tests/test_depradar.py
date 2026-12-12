#!/usr/bin/env python3
"""Tests kit-depradar (the IAs and GDSs that depend on a flagged platform) against a synthetic library.
  python3 tests/test_depradar.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures  # noqa: E402

TOOL = REPO / "shared/bin/kit-depradar"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
LIB = TMP / "library"
RADAR = LIB / "radar"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`.\n")
RADAR.mkdir(parents=True)
(RADAR / "inventory.csv").write_text(
    "Product,Version,System,Owner,Environment\nPostgres,12.4,db-01,Database engineering,prod\n"
    "Postgres,16.2,db-02,Database engineering,prod\nJava,8u391,batch-03,Platform team,uat\n"
    "Red Hat Linux,7.9,app-01,Platform team,prod\nKafka,3.6.1,events-01,Messaging team,prod\n")
(RADAR / "eol.json").write_text(json.dumps([
    {"product": "Postgres", "cycle": "12", "eol": "2024-11-14", "source": "https://example.org/pg", "checked": "2026-10-01"},
    {"product": "Postgres", "cycle": "16", "eol": "2028-11-09", "source": "https://example.org/pg", "checked": "2026-10-01"},
    {"product": "Java", "cycle": "8", "eol": "2027-06-30", "source": "https://example.org/j", "checked": "2026-10-01"},
    {"product": "Red Hat Linux", "cycle": "7", "eol": "2024-06-30", "extended": "2028-06-30",
     "source": "https://example.org/r", "checked": "2026-10-01"},
    {"product": "Kafka", "cycle": "3.6", "eol": "2030-01-01", "source": "https://example.org/k", "checked": "2026-10-01"}]))
(RADAR / "aliases.json").write_text(json.dumps({"Kafka": ["Event Hub Classic"]}))
orders = LIB / "artifacts/orders"
(orders / "drafts").mkdir(parents=True)
(orders / "meetings").mkdir()
(orders / "drafts/orders-IA-v1.md").write_text("# Orders IA\n\n## 4 Data\n\nThe ledger stays on PostgreSQL 12.9 until Q3.\n"
                                               "Batch jobs run on Java 8 (JDK 8u391).\n")
docfixtures.docx(orders / "drafts/orders-GDS-v2.docx", [("h1", "5 Platform"),
                                                         ("p", "Hosts run RHEL 7.9 with the vendor's agent."),
                                                         ("p", "Reporting uses Postgres 16.")])
(orders / "meetings/2026-12-01-sync.md").write_text("We still run Postgres 12 here.\n")
(orders / "notes.md").write_text("Postgres 12 is mentioned in a plain note.\n")
billing = LIB / "artifacts/billing"
billing.mkdir(parents=True)
(billing / "Billing Impact Assessment.md").write_text("# Billing\n\nThe service uses Postgres for state.\n"
                                                      "Each node runs java tooling.\n")
(billing / "billing-solution-design.md").write_text("Streams through Event Hub Classic 3.6.\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-10-19")


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV)


r = run("--json")
ok(r.returncode == 0, "runs", r.stderr)
res = json.loads(r.stdout or "{}")
plat = {f"{p['product']} {p['version']}": p for p in res.get("platforms", [])}
ok(set(plat) == {"Postgres 12", "Red Hat Linux 7", "Java 8"}, "the flagged platforms (16 and Kafka 3.6 are fine)", plat.keys())
pg = plat["Postgres 12"]
ok([(d["project"], d["kind"], d["file"]) for d in pg["documents"]] == [("orders", "IA", "drafts/orders-IA-v1.md")],
   "PostgreSQL 12.9 in an IA depends on Postgres 12", pg["documents"])
ok(pg["documents"][0]["section"] == "4 Data" and "PostgreSQL 12.9" in pg["documents"][0]["words"], "the section and words")
ok(not any(d["file"] == "drafts/orders-GDS-v2.docx" for d in pg["documents"]), "Postgres 16 isn't Postgres 12")
ok([d["file"] for d in pg["unversioned"]] == ["Billing Impact Assessment.md"], "a mention with no version, to check",
   pg["unversioned"])
ok(not any("meetings" in d["file"] or d["file"] == "notes.md" for d in pg["documents"] + pg["unversioned"]),
   "minutes and other documents aren't read by default")
rh = plat["Red Hat Linux 7"]
ok(rh["flag"] == "extended" and [d["file"] for d in rh["documents"]] == ["drafts/orders-GDS-v2.docx"],
   "RHEL 7.9 in a GDS (.docx) depends on Red Hat Linux 7, in extended support", rh)
jv = plat["Java 8"]
ok([d["file"] for d in jv["documents"]] == ["drafts/orders-IA-v1.md"] and not jv["unversioned"],
   "Java 8 found; lower-case \"java\" in a sentence isn't the product", jv)
r = run("--json", "--levels", "past")
ok({p["product"] for p in json.loads(r.stdout)["platforms"]} == {"Postgres"}, "--levels past")
r = run("--json", "--all-docs")
pg = {f"{p['product']} {p['version']}": p for p in json.loads(r.stdout)["platforms"]}["Postgres 12"]
ok("notes.md" in [d["file"] for d in pg["documents"]] and not any("meetings" in d["file"] for d in pg["documents"]),
   "--all-docs reads other documents, still not the minutes")
(RADAR / "eol.json").write_text((RADAR / "eol.json").read_text().replace('"2030-01-01"', '"2027-01-01"'))
r = run("--json")
kf = {p["product"]: p for p in json.loads(r.stdout)["platforms"]}.get("Kafka", {})
ok([d["file"] for d in kf.get("documents", [])] == ["billing-solution-design.md"],
   "aliases.json adds a product's other names; cycle 3.6 matches 3.6", kf)
r = run("--write")
md = RADAR / "lifecycle/dependency-radar.md"
ok(r.returncode == 0 and md.exists() and (RADAR / "lifecycle/dependency-radar.json").exists(), "--write saves both", r.stderr)
t = md.read_text()
ok("[work]" in t.splitlines()[0] and "| Postgres 12 | past end of support |" in t, "the report's table", t[:700])
ok("Names it without a version" in t, "the unversioned list")
r = run("--brief")
lines = r.stdout.strip().splitlines()
ok(lines[0] == "Dependency radar" and all(x.startswith("[work] ") for x in lines[1:]), "brief lines are [work]", lines)
ok("reach 3 IA and GDS document(s)" in r.stdout and "Postgres 12 (past end of support, 1)" in r.stdout, "brief counts",
   r.stdout)
(KIT / "memory/context/library.md").write_text("nothing set\n")
r = run("--brief")
ok(r.returncode == 0 and not r.stdout.strip(), "no library: the brief says nothing")
r = run()
ok(r.returncode == 2 and "no library root" in r.stderr, "no library: says so")
shutil.rmtree(TMP)
print(f"\nkit-depradar tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
