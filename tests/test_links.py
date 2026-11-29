#!/usr/bin/env python3
"""kit-links: the cross-reference graph of projects, decisions (ADRs), documents, evidence, and tasks (1.8.6).

Builds a throwaway library and Kit (synthetic names only) and checks the summary, a project's graph, the
gaps, show, Mermaid, JSON, and --write; that personal queue items never appear; and that its own reports
don't feed back in. Run: python3 tests/test_links.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-links"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"ok   {name}")
    else:
        FAIL += 1; print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def docx(path, paragraphs):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{p}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
                   f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')


def adr(d, num, slug, title, status, project, extra="", related="none"):
    put(d / f"ADR-{num}-{slug}.md", f"{extra}# ADR-{num}: {title}\n\n| Field | Value |\n|---|---|\n"
        f"| Status | {status} |\n| Date decided | 12-Nov-2026 |\n| Decided by | architecture review board |\n"
        f"| Project | {project} |\n| Related ADRs | {related} |\n\n## Decision\n\nWe will {title.lower()}.\n")


def build(tmp):
    lib, kit = tmp / "lib", tmp / "kit"
    o = lib / "artifacts/orders-upgrade"
    put(o / "ia-v2.md", "# Impact assessment\n\nREQ-001 Orders fail over within 15 minutes.\n"
        "REQ-002 No order is lost.\nREQ-003 Operators see the failover.\n\nThe design follows ADR-0007.\n")
    docx(o / "gds-v2.docx", ["Design specification", "Section 4 addresses REQ-001 and REQ-002 (see ia-v2.md).",
                             "Decision ADR-0007 applies. The batch window still follows ADR-0003."])
    put(o / "test-plan.md", "# Test plan\n\nTC-1 covers REQ-001.\n")
    put(o / "meetings/2026-11-10-arb.md", "# ARB 10-Nov-2026\n\n## Decisions\n\n- Use active-passive DR.\n\n"
        "## Actions\n\n"
        "- [action] Book the DR test window | owner: owner | due: 10-Dec-2026 | project: orders-upgrade | source: [PM]\n"
        "- [action] Send the runbook to operations | owner: project manager | due: no date | project: orders-upgrade | source: [Transcript]\n"
        "- [action] Update the capacity model | owner: owner | due: 05-Dec-2026 | project: orders-upgrade | source: [Architect]\n"
        "- [action] Draft the cutover plan | owner: owner | due: 12-Dec-2026 | project: orders-upgrade | source: [Architect]\n")
    put(o / "meetings/LOG.md", "ADR-0099 in a log is ignored\n")
    put(o / "reviews/gds-v2-standards-2026-11-15.md", "# Conformance of gds-v2.docx\n\nADR-0007 conforms. REQ-001 verified.\n")
    put(o / "traceability/trace-2026-11-20.md", "| REQ-001 | REQ-002 | REQ-003 |\n")
    put(o / "diagrams/orders-dr.drawio", "<mxfile/>")
    p = lib / "artifacts/payments-poc"
    put(p / "poc-charter.md", "# POC-1 charter\n\nWe test the vendor under ADR-0012. Results go in test-plan.md.\n")
    put(p / "test-plan.md", "# Test plan\n\nTC-9 is the only test.\n")
    d = lib / "decisions"
    adr(d, "0003", "nightly-batch", "Run the batch nightly", "Superseded by ADR-0009", "orders-upgrade")
    adr(d, "0007", "active-passive-dr", "Use active-passive DR", "accepted", "orders-upgrade",
        extra="<!-- kit-decisions: source=artifacts/orders-upgrade/meetings/2026-11-10-arb.md#row1 -->\n")
    adr(d, "0009", "event-streaming", "Stream order events", "accepted", "orders-upgrade",
        related="supersedes ADR-0003")
    adr(d, "0010", "vendor-x", "Buy vendor X", "proposed", "billing-replatform")
    put(d / "INDEX.md", "Next number: ADR-0011\n")
    put(kit / "memory/context/library.md", f"- **Library root:** `{lib}`\n")
    put(kit / "memory/context/decisions.md", "- **Folder:** `decisions/` where the ADRs live.\n")
    put(kit / "QUEUE.md", "# Queue\n\n## Owner\n\n"
        "- [ ] **Book the DR test window** [work]: due 10-Dec-2026 (added 11-Nov-2026)\n"
        "- [ ] **Call the dentist about the crown**: due 03-Dec-2026 (added 20-Nov-2026)\n"
        "- [ ] **Review ADR-0009 with the ARB** [work] (added 20-Nov-2026)\n"
        "- [ ] **Renew the badge** [work] (added 20-Nov-2026)\n\n## Kit\n\n## Waiting on others\n\n"
        "- [ ] **Capacity numbers from ops for orders-upgrade** [work] (waiting since 21-Nov-2026)\n\n## Done\n")
    put(kit / "briefs/pending-actions.md",
        "- [action] Update the capacity model | owner: owner | due: 05-Dec-2026 | project: orders-upgrade | "
        "source: [Architect] | dropped 28-Nov-2026\n")
    put(kit / "memory/personal/INDEX.md", "ADR-0007 must never be read from here\n")
    return lib, kit


def run(kit, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
    env.update(KIT_DIR=str(kit), KIT_TODAY="2026-11-29", PYTHONUTF8="1")
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env,
                          encoding="utf-8")


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-links-test-"))
    try:
        lib, kit = build(tmp)
        r = run(kit)
        check("summary: both projects, a line each", r.returncode == 0 and "orders-upgrade:" in r.stdout
              and "payments-poc:" in r.stdout and "2 project(s)" in r.stdout, r.stdout + r.stderr)
        check("summary: counts what orders-upgrade holds",
              "orders-upgrade: 4 document(s), 1 minutes, 2 evidence" in r.stdout, r.stdout)

        r = run(kit, "orders-upgrade")
        out = r.stdout
        check("project: runs", r.returncode == 0 and out.startswith("# Links: orders-upgrade"), r.stderr[-400:])
        check("project: the ADR, with its status and date", "ADR-0007 Use active-passive DR (accepted, 12-Nov-2026)" in out, out)
        block = out.split("**ADR-0007")[1].split("\n- **")[0]
        check("project: ADR-0007 is named by the IA, the GDS (a .docx), and the review",
              "ia-v2.md" in block and "gds-v2.docx" in block and "reviews/gds-v2-standards-2026-11-15.md" in block, block)
        check("project: ADR-0007 was decided in the minutes kit-decisions drafted it from",
              "decided in: meetings/2026-11-10-arb.md" in block, block)
        check("project: a link isn't repeated as a plain mention (decided in, supersedes)",
              "names: meetings/2026-11-10-arb.md" not in block
              and "names: ADR-0009" not in out.split("**ADR-0003")[1].split("\n- **")[0], block)
        check("project: a superseded ADR shows what superseded it",
              "superseded by: ADR-0009" in out.split("**ADR-0003")[1].split("\n- **")[0], out)
        check("project: requirements listed as written (REQ-001 to REQ-003)", "REQ-001 to REQ-003" in out, out)
        check("project: a diagram is listed by name", "diagrams/orders-dr.drawio** (listed by name; not read)" in out, out)
        check("project: minutes actions are tasks, with owner and due",
              "Draft the cutover plan (action; owner: owner; due 12-Dec-2026)" in out, out)
        check("project: [work] queue items that name the project or its ADRs",
              "Review ADR-0009 with the ARB" in out and "Capacity numbers from ops for orders-upgrade" in out, out)
        check("project: a [work] queue item that is a meeting's action tracks it",
              "tracks: Book the DR test window (action; owner: owner; due 10-Dec-2026)" in out, out)
        check("project: personal queue items never appear", "dentist" not in out.lower(), out)
        check("project: a [work] item naming nothing in the library is left out", "Renew the badge" not in out, out)
        check("project: LOG.md isn't read", "ADR-0099" not in out, out)
        gaps = out.split("## Gaps")[1]
        check("gap: an accepted ADR no evidence names", "ADR-0009 (Stream order events) is accepted, but no review" in gaps, gaps)
        check("no gap for ADR-0007 (a review names it)", "ADR-0007 (Use active-passive DR) is accepted" not in gaps, gaps)
        check("gap: a superseded ADR still cited",
              "gds-v2.docx cites ADR-0003, which is superseded by ADR-0009" in gaps, gaps)
        check("gap: requirements in documents but in no evidence (a trace matrix doesn't count)",
              "REQ-002 to REQ-003 appear in orders-upgrade's documents but in none of its evidence" in gaps, gaps)
        check("gap: an action of yours not in the queue", "'Draft the cutover plan' (yours, from 2026-11-10-arb.md)" in gaps, gaps)
        check("no gap for an action already in the queue, one dropped, or someone else's",
              "Book the DR test window'" not in gaps and "Update the capacity model'" not in gaps
              and "Send the runbook" not in gaps, gaps)
        check("orders-upgrade has evidence, so no project-no-evidence gap", "has 3 document(s) and no evidence" not in gaps, gaps)

        r = run(kit, "gaps")
        check("gaps: a project with no evidence", "payments-poc has 2 document(s) and no evidence" in r.stdout, r.stdout)
        check("gaps: an ADR named but not in the decisions folder",
              "ADR-0012 is named in poc-charter.md, but it isn't in the decisions folder" in r.stdout, r.stdout)
        check("gaps: an ADR whose project has no folder",
              "ADR-0010 (Buy vendor X) names project 'billing-replatform', which has no folder" in r.stdout, r.stdout)

        r = run(kit, "show", "ADR-0007")
        check("show ADR-0007: what names it and where it was decided",
              r.returncode == 0 and "<- names ia-v2.md" in r.stdout and "decided in -> meetings/2026-11-10-arb.md" in r.stdout,
              r.stdout + r.stderr)
        r = run(kit, "show", "adr-7")
        check("show takes ADR-7 too", "ADR-0007 Use active-passive DR" in r.stdout, r.stdout)
        r = run(kit, "show", "REQ-2")
        check("show a requirement: the documents that name it", "REQ-002" in r.stdout and "<- names ia-v2.md" in r.stdout
              and "gds-v2.docx" in r.stdout, r.stdout)
        r = run(kit, "show", "poc-charter.md")
        check("show a file: a name in its own project wins over one elsewhere",
              "names -> test-plan.md" in r.stdout and "[orders-upgrade]" not in r.stdout, r.stdout)
        r = run(kit, "show", "dr test window")
        check("show words from a task", "Book the DR test window" in r.stdout, r.stdout)
        r = run(kit, "show", "nothing like this")
        check("show: nothing found says so and exits 1", r.returncode == 1 and "nothing called" in r.stdout, r.stdout)

        r = run(kit, "orders-upgrade", "--mermaid")
        check("mermaid: a flowchart with shaped nodes and labelled links",
              r.stdout.startswith("flowchart LR") and '{{"ADR-0007' in r.stdout and "-->|names|" in r.stdout
              and "classDef evidence" in r.stdout, r.stdout[:600])
        r = run(kit, "--json")
        data = json.loads(r.stdout)
        check("json: nodes, links, and gaps", {"nodes", "links", "gaps"} <= set(data) and data["links"], list(data))
        check("json: no personal item anywhere", "dentist" not in r.stdout.lower())
        check("json: memory/personal isn't read", "personal" not in r.stdout.lower(), r.stdout[:300])

        r = run(kit, "orders-upgrade", "--write")
        rep = lib / "artifacts/orders-upgrade/reviews/links-2026-11-29.md"
        check("write: saved in the project's reviews folder, with the Mermaid", r.returncode == 0 and rep.exists()
              and "```mermaid" in rep.read_text(encoding="utf-8"), r.stdout + r.stderr)
        r = run(kit, "orders-upgrade", "--write")
        check("write: an existing report is kept without --force", r.returncode != 0 and "--force" in r.stderr, r.stderr)
        r = run(kit, "orders-upgrade", "--write", "--force")
        check("write --force replaces it", r.returncode == 0, r.stderr)
        r = run(kit)
        check("its own report doesn't feed back in (still 2 evidence)", "1 minutes, 2 evidence" in r.stdout, r.stdout)
        before = sorted(str(p) for p in lib.rglob("*"))
        run(kit, "orders-upgrade"); run(kit, "gaps"); run(kit, "show", "ADR-0007")
        check("read-only without --write", sorted(str(p) for p in lib.rglob("*")) == before)
        r = run(kit, "no-such-project")
        check("an unknown project says so", r.returncode != 0 and "no project folder" in r.stderr, r.stderr)
        (kit / "memory/context/library.md").unlink()
        r = run(kit)
        check("no library root says how to set it", r.returncode != 0 and "Library root" in r.stderr, r.stderr)
        r = run(kit, "--root", str(lib))
        check("--root works without library.md", r.returncode == 0 and "orders-upgrade:" in r.stdout, r.stderr)
        sh = (REPO / "platform/mac/install.sh").read_text(encoding="utf-8")
        ps1 = (REPO / "platform/windows/install.ps1").read_text(encoding="utf-8")
        check("both installers put kit-links on the PATH", " kit-links" in sh.split("for tool in", 1)[1].split("; do", 1)[0]
              and '"kit-links"' in ps1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"links tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
