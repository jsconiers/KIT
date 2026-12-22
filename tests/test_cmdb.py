#!/usr/bin/env python3
"""Tests for kit-cmdb (1.8.40): a count a document cites, kept with its filter (a preview first, then --write); the
filter's forms (=, !=, ~, !~, * and | in a value, columns by name); snapshots of an export (a file, CMDB_EXPORT as a
folder, CMDB_EXPORT_CMD), the same export not kept twice, CMDB_KEEP; check (the count now, the change since the
document and since the last snapshot, a flag at CMDB_DRIFT_PCT, a column the snapshot lacks, exit 1); diff (added,
removed, changed by key, counts by a column); and the weekly line. Synthetic hosts only; nothing is sent.

  python3 tests/test_cmdb.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-cmdb"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-cmdb-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text("")
(LIB / "artifacts/ledger-hub").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-11-02", PYTHONDONTWRITEBYTECODE="1")
for k in ("CMDB_EXPORT", "CMDB_EXPORT_CMD", "CMDB_KEEP", "CMDB_DRIFT_PCT"):
    ENV.pop(k, None)


def run(*a, **extra):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True,
                       env=dict(ENV, **extra), timeout=60)
    return r.returncode, r.stdout, r.stderr


HEAD = "Name,Class,Operating System,Status,Environment\n"
WEEK1 = HEAD + "".join(f"host{n:02d},Server,{os_},{st},{env}\n" for n, os_, st, env in [
    (1, "Windows Server 2016", "Live", "prod"), (2, "Windows Server 2016", "Live", "prod"),
    (3, "Windows Server 2016", "Retired", "prod"), (4, "Windows Server 2019", "Live", "test"),
    (5, "Linux 8", "Live", "prod"), (6, "Linux 9", "Live", "prod"), (7, "Windows Server 2016", "Live", "test"),
    (8, "Windows Server 2022", "Live", "prod")])
WEEK2 = WEEK1.replace("host02,Server,Windows Server 2016", "host02,Server,Windows Server 2022") \
             .replace("host07,Server,Windows Server 2016,Live,test\n", "") + \
    "host09,Server,Windows Server 2016,Live,prod\nhost10,Server,Linux 9,Live,prod\n"
w1, w2 = TMP / "week1.csv", TMP / "week2.csv"
w1.write_text(WEEK1)
w2.write_text(WEEK2)

rc, o, e = run("cites")
ok(rc == 0 and "no counts cited yet" in o, "cites: none yet", o + e)
rc, o, e = run("cite", "ledger-hub", "Windows 2016 servers in service", "--count", "3", "--query",
               "class=Server; operating system~2016; status!=Retired", "--doc", "Ledger hub IA v1.0")
ok(rc == 0 and "Q1 Windows 2016 servers in service: 3 in Ledger hub IA v1.0" in o and "nothing written" in o
   and not (LIB / "artifacts/ledger-hub/cmdb-counts.json").exists(), "cite: a preview, nothing written", o + e)
run("cite", "ledger-hub", "Windows 2016 servers in service", "--count", "3", "--query",
    "class=Server; operating system~2016; status!=Retired", "--doc", "Ledger hub IA v1.0", "--write")
run("cite", "ledger-hub", "Production Linux", "--count", "2", "--query", "OperatingSystem=linux*; environment=prod",
    "--write")
run("cite", "ledger-hub", "Test servers", "--count", "2", "--query", "environment=test|staging", "--write")
rc, o, e = run("cite", "ledger-hub", "Production Linux", "--count", "3", "--query", "environment=prod", "--write")
ok(rc == 2 and "already cites" in e, "the same label twice is refused", e)
rc, o, e = run("cite", "ledger-hub", "Odd", "--count", "1", "--query", "environment")
ok(rc == 2 and "can't read the filter" in e, "a filter that can't be read is refused", e)

rc, o, e = run("snapshot", w1)
ok(rc == 0 and "8 rows; nothing written" in o, "snapshot: a preview by default", o)
rc, o, e = run("snapshot", w1, "--write")
snap1 = LIB / "cmdb/snapshots/2026-11-02.csv"
ok(rc == 0 and snap1.is_file() and "(8 rows)" in o, "snapshot --write keeps it in the library", o + e)
rc, o, e = run("snapshot", w1, "--write")
ok("is the same as the latest snapshot" in o, "the same export isn't kept twice", o)
rc, o, e = run("check")
ok(rc == 0 and "Q1 Windows 2016 servers in service: the document says 3 (Ledger hub IA v1.0); the CMDB now counts 3 (+0.0%)"
   in o and "Q2 Production Linux: the document says 2; the CMDB now counts 2" in o
   and "Q3 Test servers: the document says 2; the CMDB now counts 2" in o, "check: each count again, matching", o + e)

drop = TMP / "drop"
drop.mkdir()
shutil.copy(w2, drop / "export-2026-11-09.csv")
rc, o, e = run("snapshot", "--write", KIT_TODAY="2026-11-09", CMDB_EXPORT=str(drop))
ok(rc == 0 and (LIB / "cmdb/snapshots/2026-11-09.csv").is_file() and "(9 rows)" in o,
   "snapshot: CMDB_EXPORT names a folder; its newest CSV is used", o + e)
rc, o, e = run("check", KIT_TODAY="2026-11-09")
ok(rc == 1 and "! Q1 Windows 2016 servers in service: the document says 3 (Ledger hub IA v1.0); the CMDB now counts 2 "
   "(-33.3%); -1 since 2026-11-02: the document's figure is out of date" in o
   and "! Q2 Production Linux: the document says 2; the CMDB now counts 3 (+50.0%); +1 since 2026-11-02" in o
   and "! Q3 Test servers: the document says 2; the CMDB now counts 1" in o and "3 out of date by 5% or more" in o,
   "check: the drift since the document and since the last snapshot, flagged; exit 1", o + e)
rc, o, e = run("check", "ledger-hub", "--write", KIT_TODAY="2026-11-09", CMDB_DRIFT_PCT="60")
ok(rc == 0 and "!" not in o.split("ledger-hub:")[1] and (LIB / "artifacts/ledger-hub/cmdb-check-2026-11-09.md").is_file(),
   "CMDB_DRIFT_PCT sets the flag; --write saves the check in the project", o + e)
rc, o, e = run("diff", KIT_TODAY="2026-11-09")
ok(rc == 0 and "2026-11-02 to 2026-11-09, by Name: 8 rows to 9; 2 added, 1 removed, 1 changed" in o
   and "Added: host09, host10" in o and "Removed: host07" in o
   and "Changed host02: Operating System Windows Server 2016 -> Windows Server 2022" in o,
   "diff: rows added, removed, and changed by the key", o + e)
rc, o, e = run("diff", "--by", "Operating System", "--json", KIT_TODAY="2026-11-09")
d = json.loads(o)
by = {x["value"]: (x["was"], x["now"]) for x in d["by"]}
ok(rc == 0 and by == {"Windows Server 2016": (4, 3), "Windows Server 2022": (1, 2), "Linux 9": (1, 2)},
   "diff --by: the counts that moved", d)
rc, o, e = run("cite", "ledger-hub", "By region", "--count", "3", "--query", "region=east", "--write",
               KIT_TODAY="2026-11-09")
ok("has no column region" in o, "cite: says when the latest snapshot lacks a column", o)
rc, o, e = run("check", "--json", KIT_TODAY="2026-11-09")
d = json.loads(o)
q4 = next(r for r in d["projects"]["ledger-hub"] if r["id"] == "Q4")
ok(rc == 1 and q4["missing"] == ["region"] and q4["now"] is None, "check --json: a missing column reported", q4)
cmd = TMP / "export.py"
cmd.write_text(f"print(open({str(w1)!r}).read())\n")
rc, o, e = run("brief", KIT_TODAY="2026-11-16", CMDB_EXPORT_CMD=f"{sys.executable} {cmd}")
ok(o.startswith("CMDB counts to update [work]: ") and "ledger-hub" in o and "kit-cmdb check" in o
   and (LIB / "cmdb/snapshots/2026-11-16.csv").is_file(),
   "brief: takes the week's snapshot from CMDB_EXPORT_CMD, then the counts that drifted (work, counts only)", o + e)
rc, o, e = run("snapshot", w2, "--write", KIT_TODAY="2026-11-23", CMDB_KEEP="2")
ok(sorted(p.name for p in (LIB / "cmdb/snapshots").iterdir()) == ["2026-11-16.csv", "2026-11-23.csv"],
   "CMDB_KEEP: older snapshots go", list((LIB / "cmdb/snapshots").iterdir()))
rc, o, e = run("uncite", "ledger-hub", "Q4", "--write")
ok(rc == 0 and "took off Q4" in o, "uncite", o + e)
(KIT / "memory/context/library.md").write_text("# no root\n")
rc, o, e = run("brief")
ok(rc == 0 and o == "", "brief: no library here, nothing to say", o + e)

# 1.8.46 (R34): the same export with and without its last line ending is one snapshot
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
bare = TMP / "bare.csv"
for n, (day, end) in enumerate((("2026-12-01", ""), ("2026-12-02", ""), ("2026-12-03", "\n"), ("2026-12-04", "\r\n")), 1):
    bare.write_bytes(b"ID,Zone" + (end or "\n").encode() + b"1,A" + end.encode())
    rc, o, e = run("snapshot", bare, "--write", KIT_TODAY=day)
    ok((LIB / f"cmdb/snapshots/{day}.csv").exists() == (n == 1), f"snapshot {n} of the same data, ending {end!r}", o + e)
# 1.8.46 (R24): rows a key can't tell apart are never a clean report
a, b = TMP / "a.csv", TMP / "b.csv"
a.write_text("ID,Zone,OS\n10,A,x\n10,B,x\n11,A,x\n,Z,x\n")
b.write_text("ID,Zone,OS\n10,B,x\n10,C,x\n11,A,y\n,Z,x\n")
rc, o, e = run("diff", a, b)
ok("1 changed" in o and "2 key(s) on more than one row or blank" in o and "10: 1 row(s) gone or changed, 1 new" in o
   and "Changed 11" in o, "a repeated ID: the change is said", o + e)
d = json.loads(run("diff", a, b, "--json")[1])
ok(d["unresolved"] == [{"key": "(blank)", "rows": [1, 1], "gone": 0, "new": 0},
                       {"key": "10", "rows": [2, 2], "gone": 1, "new": 1}], "--json: unresolved", d)
b.write_text("ID,Zone,OS\n,Z,x\n11,A,x\n10,B,x\n10,A,x\n")
rc, o, e = run("diff", a, b)
ok("0 changed" in o and "their rows are the same in both" in o, "the same rows in another order: no change", o)
b.write_text("ID,Zone,OS\n10,A,x\n10,B,y\n11,A,x\n5,Z,x\n")
rc, o, e = run("diff", a, b, "--key", "ID, Zone")
ok("by ID + Zone" in o and "Changed 10 / B: OS x -> y" in o and "Added: 5 / Z" in o, "--key with two columns", o + e)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-cmdb tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
