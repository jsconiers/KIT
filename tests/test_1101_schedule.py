#!/usr/bin/env python3
"""One schedule, every format (1.10.1): the same made-up schedule from each file type in tests/fixtures/schedule, read by what reads a schedule from that
type, with one result expected. which.json there says which command that is, which types have none, and the answers known to be wrong.
A known one that changes fails here too, so its line comes off. Made up; no network; a PDF is read only where pdftotext is.

Run: python3 tests/test_1101_schedule.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared")]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1101s-")).resolve()
for name in [n for n in os.environ if n.startswith("KIT_")] + ["XPC_SERVICE_NAME"]:
    os.environ.pop(name, None)
os.environ.update(KIT_DIR=str(TMP / "kit"), HOME=str(TMP), USERPROFILE=str(TMP), KIT_TODAY="2026-12-30", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
(TMP / "kit/.install").mkdir(parents=True)
import kit_calread  # noqa: E402
import kit_doctext  # noqa: E402

SAMPLES = REPO / "tests/fixtures/schedule"
W = json.loads((SAMPLES / "which.json").read_text(encoding="utf-8"))
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


ld = importlib.machinery.SourceFileLoader("s1101_timeline", str(REPO / "shared/bin/kit-timeline"))
tl = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
ld.exec_module(tl)


def spans(path):
    """The start and end of each line of the schedule, as kit-timeline has them: from a table's two columns, or from the words."""
    blocks, out = kit_doctext.blocks(path), []
    for header, rows in tl.tables(blocks):
        a, z = tl.col(header, "start"), tl.col(header, "end")
        out += [(tl.one_date(b.cells[a]), tl.one_date(b.cells[z])) for b in rows]
    for b in blocks:
        out += [(a, z) for a, z, _at in tl.text_ranges(b.text)] if b.kind != "row" else []
    return [[str(a), str(z)] for a, z in out]


ok({p.name for p in SAMPLES.iterdir()} == set(W["files"]) | {"which.json"}, "every sample is in which.json, and every line there has its sample", sorted(p.name for p in SAMPLES.iterdir()))
for name, row in W["files"].items():
    path = SAMPLES / name
    if name.startswith("calendar."):
        js, ics = (path, None) if name.endswith(".json") else (None, path)
        got = [[e["title"], e["start"][:10], str(dt.date.fromisoformat(e["end"][:10]) - dt.timedelta(days=1))] for e in kit_calread.read(dt.date(2027, 1, 1), dt.date(2027, 2, 1), js, ics)]
        ok(got == W["expected"], f"{name}: the three jobs, each with its first and last day", got)       # an all-day event ends at the next day's midnight
        continue
    if row.get("needs") and not shutil.which(row["needs"]):
        print(f"     {name} not read: no {row['needs']} here")
        continue
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-timeline"), str(path), "--json"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    try:
        got = [f["say"] for f in json.loads(r.stdout)["findings"]]
    except ValueError:
        got = [(r.stderr or r.stdout).strip()]
    known = row.get("differs") or row.get("none")
    if known:
        ok(got == row["findings"] and got != W["findings"], f"{name}: a known difference, still as which.json says ({known.split('(')[0].strip()[:90]})", got)
    else:
        ok(got == W["findings"], f"{name}: the wrong duration and the Saturday, and nothing else", (got, r.stderr))
        ok(spans(path) == [[a, z] for _t, a, z in W["expected"]], f"{name}: each start beside its end", spans(path))
print(f"{len(fails)} failed" if fails else "all passed")
sys.exit(1 if fails else 0)
