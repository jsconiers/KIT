#!/usr/bin/env python3
"""Tests for kit-holes (1.8.32): a TBD with no question, an owner with no role, and a risk with no owner, in Markdown
and Word, one document or a project's newest drafts; across documents, a TBD another document settles and a risk
owner another names. Synthetic documents in a throwaway project.

  python3 tests/test_holes.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-holes"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-holes-"))
PROJ = T / "library/artifacts/payments"
(PROJ / "drafts").mkdir(parents=True)
KIT = T / "kit"
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{T / 'library'}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT))

GDS = """# Payments GDS

## 1. Overview
The service runs in two regions. Failover time is TBD.
The DR site is TBD (Q-14 with the infrastructure team).
Capacity is to be confirmed: can the DBA team share last quarter's peak?
Cutover date: TBD. Asked the release manager on 12-Dec.

## 2. Resilience
RTO: TBD

| Item | Value | Owner |
|---|---|---|
| Backup window | TBD | Jane Example |
| Patch cadence | Monthly | Platform team |
| Cert rotation | 90 days | Raj (security) |

Owner: Sam Sample

## 3. Risks

| ID | Risk | Mitigation | Owner |
|---|---|---|---|
| R-1 | Vendor API rate limits | Caching | |
| R-2 | Key rotation outage | Runbook | Security operations |
| R-3 | Region capacity shortfall | Reserve | TBD |

Risk: the batch window overlaps month-end close.

## Document History

| Version | Date | Author | Changes |
|---|---|---|---|
| 0.3 | 01-Dec-2026 | Jane Example | TBD |
"""
IA = """# Payments IA

## Targets
RTO: 4 hours

## Risks

| Risk | Owner |
|---|---|
| R-1 Vendor API rate limits | Integration lead |
| Region capacity shortfall | Capacity manager |
"""


def docx(path, paras, rows):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    def p(t, style=None):
        sp = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f"<w:p>{sp}<w:r><w:t xml:space=\"preserve\">{t}</w:t></w:r></w:p>"
    body = "".join(p(t, s) for t, s in paras)
    body += "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{p(c)}</w:tc>" for c in r) + "</w:tr>" for r in rows) + "</w:tbl>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
    return path


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV, timeout=120)
    return r.returncode, r.stdout, r.stderr


try:
    old = PROJ / "drafts/Payments GDS v0.2.md"
    old.write_text(GDS.replace("Failover time is TBD.", "Failover time is TBD. Owner: Old Person"))
    t0 = time.time() - 86400
    os.utime(old, (t0, t0))
    (PROJ / "drafts/Payments GDS v0.3.md").write_text(GDS)
    (PROJ / "drafts/Payments IA v1.0.md").write_text(IA)

    code, out, err = run("payments", "--json")
    d = json.loads(out)
    gds = d["documents"].get("Payments GDS v0.3.md", [])
    ok(code == 1 and set(d["documents"]) == {"Payments GDS v0.3.md", "Payments IA v1.0.md"},
       "a project: the newest version of each document (v0.2 left out); holes found: exit 1", (out, err))
    tbd = [f for f in gds if f["kind"] == "tbd"]
    ok([f["text"] for f in tbd] == ["Failover time is TBD.", "RTO: TBD", "Backup window | TBD | Jane Example"],
       "TBDs with no question; ones with a Q-ID, a question, or 'Asked ...' after them are left alone", tbd)
    ok(any("Payments IA v1.0.md has it: RTO: 4 hours" in e for f in tbd for e in f.get("elsewhere", [])),
       "a TBD another document settles says where", tbd)
    own = [f for f in gds if f["kind"] == "owner"]
    ok(len(own) == 2 and all("has no role" in f["detail"] for f in own)
       and not any("Raj" in f["detail"] or "Platform" in f["detail"] for f in own),
       "owners with only a name are flagged; 'Platform team' and 'Raj (security)' aren't", own)
    risk = [f for f in gds if f["kind"] == "risk"]
    ok(len(risk) == 3 and any("R-1" in f["text"] and any("Integration lead" in e for e in f.get("elsewhere", []))
                              for f in risk)
       and any("Region capacity" in f["text"] and any("Capacity manager" in e for e in f.get("elsewhere", []))
               for f in risk) and any("batch window" in f["text"] for f in risk),
       "risks with no owner: an empty cell, a TBD owner, a 'Risk:' line; owners found in the IA by ID and by words",
       risk)
    ok(not any("R-3" in f["text"] for f in tbd), "a risk whose owner is TBD is said once, as the risk", tbd)
    ok(not any("Document History" in f["where"] for f in gds), "the Document History table is left alone", gds)
    ok(d["documents"]["Payments IA v1.0.md"] == [], "the IA has no holes")

    code, out, err = run(PROJ / "drafts/Payments IA v1.0.md")
    ok(code == 0 and "no holes" in out, "one clean document: exit 0", out)
    code, out, err = run("payments", "--write")
    saved = list((PROJ / "reviews").glob("payments-holes-*.md"))
    ok(code == 1 and saved and "Risks with no owner:" in saved[0].read_text(), "--write saves the report in reviews/",
       (out, err))

    w = docx(T / "Spec.docx", [("Spec", "Heading1"), ("The vendor is TBD.", None), ("Owner: Alex Morgan", None),
                               ("Risks", "Heading2")],
             [["Risk", "Likelihood"], ["Data loss on failover", "Low"], ["Licence audit", "Medium"]])
    code, out, err = run(w, "--json")
    d = json.loads(out)["documents"]["Spec.docx"]
    ok(code == 1 and any(f["kind"] == "tbd" and "vendor" in f["text"] for f in d)
       and any(f["kind"] == "owner" for f in d)
       and any(f["kind"] == "risk" and "no owner column (2 risks)" in f["detail"] for f in d),
       "Word: a TBD, a bare-name owner, and a risk table with no owner column", d)
    code, out, err = run(T / "nothing.md")
    ok(code == 2, "a file that isn't there: exit 2", (out, err))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-holes tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
