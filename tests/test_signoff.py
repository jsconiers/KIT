#!/usr/bin/env python3
"""Tests for kit-signoff, the sign-off ledger: add (a preview first, then --write; the file's SHA-256 kept; the
document and version from the file name; no duplicates), require, status (approved, still needed, approved an older
version only, edited since approval), check (exactly an approved copy, an edited copy, an unapproved version, never
approved; exit codes), list, and a ledger edited by hand still read. Synthetic library; nothing is sent.

  python3 tests/test_signoff.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-signoff"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-signoff-"))
KIT = TMP / "kit"
LIB = TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
V2 = PROJ / "drafts/Payments hub IA v0.2.md"
V3 = PROJ / "drafts/Payments hub IA v0.3 2026-11-04.md"
V2.write_text("# IA v0.2\n")
V3.write_text("# IA v0.3\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-11-05", PYTHONDONTWRITEBYTECODE="1")
LEDGER = PROJ / "signoffs.md"


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("add", "payments-hub", "Payments hub IA v0.2.md", "--by", "Domain owner", "--how", "email")
ok(rc == 0 and "Domain owner approved Payments hub IA v0.2" in out and "nothing written" in out and not LEDGER.exists(),
   "add without --write shows the row and writes nothing", out + err)
rc, out, err = run("add", "payments-hub", "Payments hub IA v0.2.md", "--by", "Domain owner", "--how", "email",
                   "--date", "2026-10-20", "--evidence", "reply to the v0.2 review mail", "--write")
ok(rc == 0 and LEDGER.is_file(), "add --write records it in PROJECT/signoffs.md", out + err)
text = LEDGER.read_text()
ok("| 20-Oct-2026 | Payments hub IA | v0.2 | Domain owner | email | reply to the v0.2 review mail |" in text
   and "drafts/Payments hub IA v0.2.md" in text, "the row: date, document, version, role, how, evidence, file", text)
ok(len([ln for ln in text.splitlines() if "Payments hub IA | v0.2" in ln]) == 1, "one row")
rc, out, _ = run("add", "payments-hub", "Payments hub IA v0.2.md", "--by", "domain owner", "--how", "email", "--write")
ok("already in the ledger" in out, "the same sign-off isn't recorded twice", out)
ok(run("add", "payments-hub", "Payments hub IA v0.2.md", "--by", "x", "--how", "carrier pigeon")[0] == 2,
   "an unknown --how is refused")
ok(run("add", "payments-hub", "nope.md", "--by", "x")[0] == 2, "a file that isn't there is refused")

rc, out, _ = run("require", "payments-hub", "Domain owner", "ARB chair", "Security architect", "--write")
ok(rc == 0 and "Required: Domain owner, ARB chair, Security architect" in LEDGER.read_text(), "require sets the Required line")
run("add", "payments-hub", V3.name, "--by", "ARB chair", "--how", "arb", "--date", "2026-11-05", "--write")
run("add", "payments-hub", V3.name, "--by", "Domain owner", "--how", "meeting", "--date", "2026-11-05", "--write")
rc, out, _ = run("status", "payments-hub", "--json")
d = json.loads(out)["documents"][0]
ok(d["document"] == "Payments hub IA" and d["latest"] == "0.3", "status: the document and its latest version (the date "
   "in the file name isn't part of the document)", d)
ok(d["approved_latest_by"] == ["ARB chair", "Domain owner"] and d["still_needed"] == ["Security architect"]
   and not d["approved"], "status: who approved the latest, and who's still needed", d)
run("add", "payments-hub", V3.name, "--by", "Security architect", "--how", "chat", "--write")
d = json.loads(run("status", "payments-hub", "--json")[1])["documents"][0]
ok(d["approved"] and not d["still_needed"], "status: approved once everyone required has signed off", d)
rc, out, _ = run("status", "payments-hub")
ok("Payments hub IA v0.3: APPROVED" in out, "status text", out)

rc, out, _ = run("check", "payments-hub", V3.name)
ok(rc == 0 and "is exactly Payments hub IA v0.3 as signed off by ARB chair, Domain owner, Security architect" in out,
   "check: an approved copy, exit 0", out)
copy = TMP / "Payments hub IA v0.3 (sent to vendor).md"
shutil.copy(V3, copy)
ok(run("check", "payments-hub", copy)[0] == 0, "check: a copy elsewhere with the same bytes is still the approved one")
V3.write_text("# IA v0.3\nA sentence added after approval.\n")
rc, out, _ = run("check", "payments-hub", V3.name)
ok(rc == 1 and "NOT the approved copy" in out, "check: an edited copy is caught, exit 1", out)
d = json.loads(run("status", "payments-hub", "--json")[1])["documents"][0]
ok(d["latest_edited_since_approval"] and not d["approved"], "status: an edit after approval undoes it", d)
V4 = PROJ / "drafts/Payments hub IA v0.4.md"
V4.write_text("# IA v0.4\n")
rc, out, _ = run("check", "payments-hub", V4.name)
ok(rc == 1 and "hasn't been signed off" in out and "v0.2, v0.3" in out, "check: a version nobody approved", out)
d = json.loads(run("status", "payments-hub", "--json")[1])["documents"][0]
ok(d["latest"] == "0.4" and not d["approved_latest_by"] and "Domain owner" in d["approved_older_only"],
   "status: a newer draft needs its own sign-offs; earlier approvers are listed", d)
other = PROJ / "drafts/Payments hub GDS v1.0.md"
other.write_text("# GDS\n")
rc, out, _ = run("check", "payments-hub", other.name)
ok(rc == 1 and "No version of Payments hub GDS has been signed off" in out, "check: a document never approved", out)

# A ledger edited by hand (a row typed in, columns as written) is still read.
LEDGER.write_text(LEDGER.read_text() + "| 01-Nov-2026 | Payments hub GDS | v1.0 | Platform lead | meeting | typed by hand |  |  |\n")
rows = json.loads(run("list", "payments-hub", "--json")[1])
ok(any(r["document"] == "Payments hub GDS" and r["role"] == "Platform lead" for r in rows) and rows[0]["date"] == "05-Nov-2026",
   "list reads hand-typed rows, newest first", rows[:2])
ok("@" not in LEDGER.read_text(), "nothing like an address in the ledger")

# ---- 1.8.40: the decision evidence packet -------------------------------------------------------------------
LH = LIB / "artifacts/ledger-hub"
(LH / "drafts").mkdir(parents=True)
(LH / "meetings").mkdir()
IA = LH / "drafts/Ledger hub IA v1.0.md"
IA.write_text("# Ledger hub IA v1.0\n## 5 DR\nActive-passive across two zones.\n")
(LH / "meetings/2026-10-20 ARB minutes.md").write_text("# ARB minutes\n## Decisions\n| # | Decision |\n|---|---|\n"
                                                      "| 1 | Next meeting in two weeks |\n| 2 | Active-passive DR |\n")
(LIB / "decisions").mkdir()
(LIB / "decisions/ADR-0007-active-passive-dr.md").write_text(
    "<!-- kit-decisions: source=artifacts/ledger-hub/meetings/2026-10-20 ARB minutes.md#row2 -->\n"
    "# ADR-0007: Active-passive DR for the ledger hub\n\n| Field | Value |\n|---|---|\n| Status | accepted |\n"
    "| Date decided | 03-Nov-2026 |\n| Decided by | ARB chair |\n"
    "| Related documents | Ledger hub IA v1.0; Ledger hub GDS v0.9 |\n\n## Decision\n\n"
    "Run the ledger hub active-passive across two zones, as Ledger hub IA v1.0 section 5 sets out, over TLS v1.2.\n\n"
    "## Sources\n\n- Ledger hub IA v1.0\n")
run("require", "ledger-hub", "ARB chair", "CISO delegate", "--write")
run("add", "ledger-hub", IA.name, "--by", "ARB chair", "--how", "arb", "--date", "2026-11-03", "--write")
import hashlib  # noqa: E402
ia_sha = hashlib.sha256(IA.read_bytes()).hexdigest()
rc, out, err = run("packet", "ledger-hub", "ADR-0007")
ok(rc == 0 and out.startswith("# Decision evidence packet: ADR-0007: Active-passive DR for the ledger hub")
   and "| Status | accepted |" in out and "| Decided by | ARB chair |" in out
   and "> Run the ledger hub active-passive across two zones" in out
   and f"| Ledger hub IA | v1.0 | drafts/Ledger hub IA v1.0.md | {ia_sha} | ARB chair (the file matches) |" in out
   and "| 2026-10-20 ARB minutes.md | row 2 | artifacts/ledger-hub/meetings/2026-10-20 ARB minutes.md |" in out
   and "TLS" not in out.split("## The sources it cites")[1].split("## The reviewers")[0],
   "packet: the decision, each cited version with its SHA-256 and who signed it, the minutes; a product's version "
   "isn't a source", out + err)
ok("## The reviewers' verdicts" in out and "- Readiness: Not ready" in out and "- reviewer: no note" in out,
   "packet: the review loop's verdict, with the notes it has and hasn't", out)
ok(f"| 03-Nov-2026 | Ledger hub IA | v1.0 | ARB chair | arb | {ia_sha} |" in out and "Required: ARB chair, CISO delegate"
   in out, "packet: the sign-offs of the cited documents, with their hashes", out)
ok("- Ledger hub IA v1.0 still needs: CISO delegate" in out
   and "- Ledger hub GDS v0.9 is cited, but no file of that version is in the project" in out
   and "- Ledger hub GDS v0.9 has no sign-off" in out and "the review loop says: Not ready" in out,
   "packet: the gaps", out)
import re as _re  # noqa: E402
seal = _re.search(r"Packet SHA-256 \(everything above\): ([0-9a-f]{64})", out)
body = out.split("\nPacket SHA-256")[0]          # the body ends with its own line break
ok(seal and hashlib.sha256(body.encode("utf-8")).hexdigest() == seal.group(1) and "read-only; --write saves it" in out,
   "packet: sealed with its own SHA-256; read-only by default", out[-400:])
rc, out, err = run("packet", "ledger-hub", "7", "--write")
dest = LH / "decision-packets/ADR-0007-2026-11-05.md"
ok(rc == 0 and dest.is_file() and "wrote" in out, "packet --write: saved in the project", out + err)
IA.write_text("# Ledger hub IA v1.0\n## 5 DR\nActive-active after all.\n")
rc, out, err = run("packet", "ledger-hub", "ADR-0007", "--json")
d = json.loads(out)
ia = next(c for c in d["cited"] if c["document"] == "Ledger hub IA")
ok(rc == 0 and ia["edited_since"] and not ia["signed_hash_matches"]
   and any("was edited after it was signed off" in g for g in d["gaps"]) and len(d["packet_sha256"]) == 64,
   "packet --json: an edit after the sign-off is caught", out[:600])
rc, out, err = run("packet", "ledger-hub", "ADR-0099")
ok(rc == 2 and "no ADR-0099" in err, "packet: an ADR that isn't there", err)

# A library root reached through a symbolic link (a synced cloud folder, or /var -> /private/var on macOS) still
# records the file's path inside the project, and a project whose name starts another's doesn't claim its files.
REAL = TMP / "real-library"
(REAL / "artifacts/pay/drafts").mkdir(parents=True)
(REAL / "artifacts/payments/drafts").mkdir(parents=True)
LINK = TMP / "linked-library"
LINK.symlink_to(REAL, target_is_directory=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LINK}`\n")
(REAL / "artifacts/pay/drafts/Pay IA v1.0.md").write_text("# Pay IA\n")
rc, out, err = run("add", "pay", "Pay IA v1.0.md", "--by", "Domain owner", "--how", "email", "--write")
text = (REAL / "artifacts/pay/signoffs.md").read_text() if (REAL / "artifacts/pay/signoffs.md").exists() else ""
ok(rc == 0 and "| drafts/Pay IA v1.0.md |" in text, "a library root behind a symlink: the file column keeps drafts/",
   out + err + text)
(REAL / "artifacts/payments/drafts/Payments IA v1.0.md").write_text("# Payments IA\n")
rc, out, err = run("add", "pay", str(REAL / "artifacts/payments/drafts/Payments IA v1.0.md"), "--by", "Domain owner",
                   "--how", "email", "--write")
text = (REAL / "artifacts/pay/signoffs.md").read_text()
ok(rc == 0 and "| Payments IA v1.0.md |" in text and "payments/drafts" not in text and "../" not in text,
   "a file in a project whose name starts with this one's is recorded by name only", out + err + text)

# 1.8.46: the consent agenda
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
shutil.rmtree(LIB / "artifacts")


def paper(project, name, *votes, required=("CISO", "ARB chair")):
    f = LIB / "artifacts" / project / "drafts" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"# {name}\n")
    for role, how in votes:
        run("add", project, name, "--by", role, "--how", "email", "--evidence", how, "--write")
    if required:
        run("require", project, *required, "--write")
    return f


paper("clean-one", "Clean one IA v1.0.md", ("CISO", "email"))
paper("with-condition", "With condition IA v1.0.md", ("CISO", "approved with conditions"))
paper("open-vote", "Open vote IA v1.0.md", ("CISO", "email"), required=("CISO", "Data steward", "ARB chair"))
edited = paper("edited-since", "Edited since IA v1.0.md", ("CISO", "email"))
edited.write_text("# changed\n")
paper("new-version", "New version IA v1.0.md", ("CISO", "email"))
(LIB / "artifacts/new-version/drafts/New version IA v1.1.md").write_text("# newer\n")
paper("all-done", "All done IA v1.0.md", ("CISO", "email"), ("ARB chair", "meeting"))
paper("no-required", "No required IA v1.0.md", ("CISO", "email"), required=())
paper("has-finding", "Has finding IA v1.0.md", ("CISO", "email"))
(LIB / "artifacts/has-finding/reviews").mkdir()
(LIB / "artifacts/has-finding/reviews/review-notes-2026-12-20.md").write_text(
    "# Review\n\n| ID | Severity | Location | Finding | Fix |\n|---|---|---|---|---|\n"
    "| F-1 | must fix | 2 | No recovery target | Add one |\n")
rc, out, err = run("consent", "--json")
got = json.loads(out)
why = {r["project"]: "; ".join(r["why"]) for r in got["discuss"]}
ok(rc == 0 and [r["project"] for r in got["consent"]] == ["clean-one"], "consent: only the unchanged one, waiting on the "
   "board alone", got)
ok("with conditions" in why["with-condition"] and "votes still open: Data steward" in why["open-vote"]
   and "changed after it was signed" in why["edited-since"] and "v1.1 is new" in why["new-version"]
   and "no Required line" in why["no-required"] and "all-done" not in why, "the rest go to discussion, each with why", why)
ok("open review finding" in why.get("has-finding", ""), "an open must-fix finding keeps one off the consent list", why)
rc, out, err = run("consent", "clean-one", "--write")
ok(rc == 0 and "To approve together (1)" in out and list(LIB.glob("consent-agenda-*.md")), "--write saves it", out + err)
rc, out, err = run("consent", "clean-one", "--for", "Design council", "--json")
ok(not json.loads(out)["consent"], "for another board: not on its list", out)

# ---- an exceptions register that can't be read isn't an empty one (1.8.47)
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
sys.path.insert(0, str(REPO / "shared"))
ld = importlib.machinery.SourceFileLoader("so", str(REPO / "shared/bin/kit-signoff"))
so = importlib.util.module_from_spec(importlib.util.spec_from_loader("so", ld))
ld.exec_module(so)
real = subprocess.run


def fake(rc=0, text="", late=False):
    def f(*a, **k):
        if late:
            raise subprocess.TimeoutExpired("x", 60)
        return subprocess.CompletedProcess(a, rc, text, "")
    subprocess.run = f
    try:
        return so.exceptions_for(["p"])
    finally:
        subprocess.run = real


ok(all(x[0] == {} and x[1] for x in (fake(late=True), fake(rc=1), fake(text="{"), fake(text="[]"), fake(text='{"exceptions": 3}'),
                                     fake(text='{"exceptions": [], "exists": true, "readable": false}')))
   and fake(text='{"exceptions": [], "exists": true, "readable": true}') == ({}, ""),
   "too slow, stopped, damaged, or without its table: said, never read as empty")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-signoff tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
