#!/usr/bin/env python3
"""Tests for kit-glossary (1.8.15): a project's IA (.docx), GDS (.md), and deck (.pptx) read together: an acronym
spelled out two ways, a term written two ways ("failover" and "fail-over", "Zero Trust" and "zero trust"), forms the
glossary says to avoid, acronyms not in the glossary yet, terms nobody uses; build (adds what the documents agree on,
skips what they don't), add, change, remove, show, the paste-ready table for one document, kit-acronyms reading the
same glossary, --write, --json, and exit codes. Synthetic project only.

  python3 tests/test_glossary.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-glossary"
ACRONYMS = REPO / "shared/bin/kit-acronyms"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-glossary-"))
KIT = TMP / "kit"
LIB = TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(PROJ / "reviews").mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1")


def run(*a, tool=TOOL):
    r = subprocess.run([sys.executable, str(tool), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=120)
    return r.returncode, r.stdout, r.stderr


F.docx(PROJ / "drafts/Payments hub IA v1.3.docx", [
    ("h1", "Purpose"), ("p", "Keys live in the Key Management Service (KMS). Failover is automatic."),
    ("h1", "Security"), ("p", "We follow Zero Trust. The KMS rotates keys. A fail-over test runs monthly.")])
(PROJ / "drafts/Payments hub GDS v0.5.md").write_text(
    "# Design\n\nThe Key Management System (KMS) holds keys. The zero trust model applies.\n\nFailover takes 15 "
    "minutes; the fail-over runbook is in the library. The Zero Trust review is due.\n\n# Network\n\nTraffic goes "
    "through the API gateway (APIG). The SIEM collects logs.\n")
F.pptx(PROJ / "drafts/Payments hub deck.pptx", [("Payments hub", []), ("Design", ["Zero Trust everywhere",
                                                                                 "Failover in 15 minutes",
                                                                                 "KMS for keys"])])
(PROJ / "reviews/old-review.md").write_text("# Old\n\nThe fail-over and the Key Management Store (KMS).\n")

rc, out, err = run("check", "payments-hub")
ok(rc == 1 and "(0 terms, 3 documents)" in out, "check reads the three documents, not reviews/", out + err)
ok("KMS: drafts/Payments hub GDS v0.5.md: Key Management System; drafts/Payments hub IA v1.3.docx: Key Management "
   "Service" in out, "an acronym spelled out two ways, document by document", out)
ok("\"failover\" 3x" in out and "\"fail-over\" 2x" in out and "Use \"failover\" (not in the glossary" in out,
   "a hyphenated and a joined form; the commoner proposed", out)
ok("\"Zero Trust\" 2x" in out and "\"zero trust\" 1x" in out, "a capitalised term written in lower case too", out)
ok("SIEM" in out and "APIG: API gateway" in out, "acronyms not in the glossary yet, with a meaning when one is given",
   out)
ok("Store" not in out, "reviews/ isn't read", out)

rc, out, _ = run("build", "payments-hub")
ok("skip KMS: the documents spell it out differently" in out and "add APIG: API gateway" in out
   and "nothing written" in out and not (PROJ / "glossary.md").exists(),
   "build adds what the documents agree on, skips what they don't, and writes nothing without --write", out)
run("build", "payments-hub", "--write")
rc, out, _ = run("add", "payments-hub", "failover", "Switching to the standby site", "--avoid", "fail-over",
                 "--write")
run("add", "payments-hub", "KMS", "Key Management Service", "--source", "IA v1.3", "--write")
run("add", "payments-hub", "Zero Trust", "Never trust, always verify", "--write")
run("add", "payments-hub", "Landing zone", "The account baseline", "--write")
text = (PROJ / "glossary.md").read_text()
ok("| KMS | Key Management Service |  |  | IA v1.3 |" in text and "| failover | Switching to the standby site |  | "
   "fail-over |" in text, "the glossary table", text)
rc, out, _ = run("add", "payments-hub", "KMS", "Key Management Services")
ok("change KMS: Key Management Services (was: Key Management Service)" in out and "Nothing written" in out,
   "a change says what it was", out)

rc, out, err = run("check", "payments-hub")
ok(rc == 1 and "KMS: glossary: Key Management Service; drafts/Payments hub GDS v0.5.md: Key Management System" in out,
   "a document that spells it out unlike the glossary", out + err)
ok("\"fail-over\" (use \"failover\") in drafts/Payments hub GDS v0.5.md, 1x: Design" in out
   and "\"fail-over\" (use \"failover\") in drafts/Payments hub IA v1.3.docx, 1x: Security" in out,
   "forms to avoid, with the document and section", out)
ok("\"zero trust\" 1x" in out and "Use \"Zero Trust\"" in out and "not in the glossary" not in
   out.split("zero trust")[1].split("\n")[0], "the glossary settles which form to use", out)
ok("In the glossary but in no document: Landing zone" in out, "terms nobody uses", out)
rc, out, _ = run("check", "payments-hub", "--json", "--write")
j = json.loads(out)
ok(len(j["findings"]["avoid"]) == 2 and j["findings"]["unused"] == ["Landing zone"] and j["written"].endswith(
   "payments-hub-glossary-check-2026-12-10.md"), "--json and --write", j.get("written"))

rc, out, _ = run("table", "payments-hub", "Payments hub deck.pptx")
ok(out.splitlines()[:2] == ["| Term | Meaning |", "|---|---|"] and "| KMS | Key Management Service |" in out
   and "| Zero Trust |" in out and "APIG" not in out and "Landing zone" not in out,
   "the table for one document holds only the terms it uses", out)
rc, out, _ = run("show", "payments-hub")
ok("failover: Switching to the standby site (avoid fail-over)" in out, "show", out)
rc, out, _ = run("remove", "payments-hub", "Landing zone", "--write")
ok("Landing zone" not in (PROJ / "glossary.md").read_text(), "remove", out)

# kit-acronyms proposes the glossary's meaning
(PROJ / "drafts/new.md").write_text("# Scope\n\nThe SIEM and the KMS are in scope.\n")
rc, out, _ = run("check", "payments-hub", "new.md", tool=ACRONYMS)
ok("Key Management Service" in out and "project glossary.md" in out, "kit-acronyms reads the same glossary", out)

rc, out, err = run("check", "no-such-project")
ok(rc == 2 and "no project folder" in err, "an unknown project: exit 2", err)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-glossary tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
