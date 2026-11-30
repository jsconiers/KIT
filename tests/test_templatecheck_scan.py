#!/usr/bin/env python3
"""kit-templatecheck scan: IA and GDS drafts built on a superseded template, across folders.

Synthetic library in a temp dir: current templates (IA v3.1 in Markdown, GDS v2 as .docx) with an older IA
template (v2.0) in templates/archive/, and drafts that are superseded, current, ahead, inferred from their
outline, unknown, in archive/ (skipped), Office lock files (skipped), and template copies (skipped). Checks
the text report, --json, --type, --since, --brief (nothing when all is current, always exit 0), the
exit codes, the roots from library.md, and that the single-draft usage is unchanged. Standard library only.

Run: python3 tests/test_templatecheck_scan.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE.parent / "shared" / "bin" / "kit-templatecheck"
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)
        if detail:
            print("     " + str(detail).replace("\n", "\n     ")[:3000])


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def docx(path, paras):
    """paras: [(style or '', text)]."""
    body = "".join(
        f'<w:p><w:pPr><w:pStyle w:val="{st}"/></w:pPr><w:r><w:t>{tx}</w:t></w:r></w:p>' if st else
        f"<w:p><w:r><w:t>{tx}</w:t></w:r></w:p>" for st, tx in paras)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>")


IA_V3 = ["Business driver", "Scope", "Requirements", "Impact on existing systems", "Risks", "Rollback"]
IA_V2 = ["Background", "Scope", "Requirements", "Dependencies", "Risks", "Approvals"]


def md(path, version_line, sections, title="Impact Assessment"):
    lines = [f"# {title}", ""]
    if version_line:
        lines += [version_line, ""]
    for n, s in enumerate(sections, 1):
        lines += [f"## {n} {s}", "", "Text.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(args, env):
    p = subprocess.run([sys.executable, str(TOOL)] + args, capture_output=True, text=True, env=env, timeout=60)
    return p.returncode, p.stdout + p.stderr


with tempfile.TemporaryDirectory() as td:
    T = pathlib.Path(td)
    K, L = T / "kit", T / "lib"
    (K / "memory/context").mkdir(parents=True)
    (L / "templates/archive").mkdir(parents=True)
    proj = L / "projects"
    for d in ("payments", "ledger", "payments/archive", "notes"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    (K / "memory/context/library.md").write_text(f"- **Library root:** `{L}`.\n", encoding="utf-8")
    (K / "memory/context/writing.md").write_text(
        "# Writing setup\n\n- **Templates:** IA: `templates/ia-template.md`; GDS: `templates/gds-template.docx`.\n",
        encoding="utf-8")
    env = dict(os.environ, KIT_DIR=str(K), HOME=str(T))

    # Templates: IA current v3.1 (Markdown), IA v2.0 in archive/, GDS v2 (.docx, version in its own field).
    md(L / "templates/ia-template.md", "Template version: 3.1", IA_V3, "Impact Assessment Template")
    md(L / "templates/archive/ia-template-v2.0.md", "Template version: 2.0", IA_V2, "Impact Assessment Template")
    docx(L / "templates/gds-template.docx",
         [("Title", "General Design Specification"), ("", "Template version: 2"),
          ("Heading1", "Overview"), ("Heading1", "Design"), ("Heading1", "Operations")])

    # Drafts.
    md(proj / "payments/payments-ia.md", "Template version: 2.0", IA_V2)                 # superseded (claims)
    md(proj / "ledger/IA-42 ledger.md", "Template version: 3.1", IA_V3)                 # current
    md(proj / "ledger/ledger IA ahead.md", "Template version: 4", IA_V3)                 # ahead
    md(proj / "notes/old impact assessment.md", "", IA_V2)                               # inferred v2.0 -> superseded
    md(proj / "notes/notes_ia_draft.md", "", ["Odd", "Sections", "Entirely"])            # unknown
    md(proj / "payments/archive/payments-ia-v1.md", "Template version: 1.0", IA_V2)      # archive: skipped
    (proj / "payments/~$payments-ia.md").write_text("lock", encoding="utf-8")            # lock file: skipped
    md(proj / "payments/IA template copy.md", "Template version: 1.0", IA_V2)            # template copy: skipped
    md(proj / "notes/meeting notes.md", "Template version: 1.0", IA_V2)                  # not an IA/GDS by name
    docx(proj / "ledger/GDS-42 ledger.docx",
         [("Title", "Ledger GDS"), ("", "Template: GDS template v1"),
          ("Heading1", "Overview"), ("Heading1", "Design")])                              # superseded GDS (.docx)
    docx(proj / "payments/Payments GDS.docx",
         [("Title", "Payments GDS"), ("", "Template version: 2"), ("Heading1", "Overview")])  # current GDS
    old = time.time() - 40 * 86400
    os.utime(proj / "payments/payments-ia.md", (old, old))

    # ---- text report, roots from library.md (the library root) ----
    rc, out = run(["scan"], env)
    check("scan exits 1 when a draft is superseded", rc == 1, f"rc={rc}\n{out}")
    check("roots come from the library root", "(library root)" in out, out)
    check("superseded section lists the claiming draft", "payments-ia.md [IA]: claims v2.0, current v3.1" in out, out)
    check("superseded GDS from 'Template: GDS template v1'", "GDS-42 ledger.docx [GDS]: claims v1, current v2" in out, out)
    check("inferred version from archived template outline",
          "old impact assessment.md [IA]: matches v2.0 (inferred from its sections), current v3.1" in out, out)
    check("ahead reported", "Ahead of the template: 1" in out and "ledger IA ahead.md" in out, out)
    check("unknown reported with the reason", "notes_ia_draft.md [IA]: claims no version (the draft names no "
          "template version)" in out, out)
    check("current counted, not listed", "Current: 2" in out and "IA-42 ledger.md" not in out, out)
    check("archive folder skipped", "payments-ia-v1.md" not in out, out)
    check("lock file skipped", "~$" not in out, out)
    check("template copies skipped", "IA template copy.md" not in out, out)
    check("non-IA/GDS names skipped", "meeting notes.md" not in out, out)
    check("archived template versions named", "older in archive: v2.0" in out, out)
    sup_pos = out.find("On a superseded template")
    unk_pos = out.find("Version unknown")
    check("superseded listed before unknown", 0 <= sup_pos < unk_pos, out)

    # ---- JSON ----
    rc, out = run(["scan", "--json"], env)
    try:
        j = json.loads(out)
    except ValueError:
        j = {}
    check("--json parses", bool(j), out)
    if j:
        by = {pathlib.Path(r["draft"]).name: r for r in j["drafts"]}
        check("json: counts", j["counts"]["superseded"] == 3 and j["counts"]["current"] == 2
              and j["counts"]["ahead"] == 1 and j["counts"]["unknown"] == 1, j.get("counts"))
        check("json: inferred field", by.get("old impact assessment.md", {}).get("inferred") == "2.0", by.keys())
        check("json: template versions", j["templates"]["IA"]["version"] == "3.1"
              and j["templates"]["GDS"]["version"] == "2", j.get("templates"))
        check("json: superseded first", j["drafts"][0]["status"] == "superseded", j["drafts"][:1])

    # ---- --type, --since ----
    rc, out = run(["scan", "--type", "GDS"], env)
    check("--type GDS shows only GDS drafts", "GDS-42" in out and "payments-ia.md" not in out, out)
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - 5 * 86400))
    rc, out = run(["scan", "--since", since, "--json"], env)
    names = [pathlib.Path(r["draft"]).name for r in json.loads(out)["drafts"]] if rc in (0, 1) else []
    check("--since drops older drafts", "payments-ia.md" not in names and "IA-42 ledger.md" in names, out)
    rc, out = run(["scan", "--since", "yesterday"], env)
    check("--since with a bad date exits 2", rc == 2, out)

    # ---- --brief ----
    rc, out = run(["scan", "--brief"], env)
    check("--brief exits 0 even with findings", rc == 0, out)
    check("--brief first line is the section title", out.splitlines()[0] == "Drafts on a superseded template", out)
    check("--brief lines tagged [work]", all(l.endswith("[work]") for l in out.splitlines()[1:]), out)
    check("--brief leaves out unknown and current", "notes_ia_draft" not in out and "IA-42" not in out, out)

    # ---- explicit roots; a folder where everything is current ----
    rc, out = run(["scan", str(proj / "ledger"), "--type", "IA"], env)
    check("explicit root: only that folder (ahead, current) and exit 0", rc == 0 and "(arguments)" in out
          and "payments-ia.md" not in out and "Current: 1" in out, f"rc={rc}\n{out}")
    rc, out = run(["scan", str(proj / "ledger"), "--type", "IA", "--brief"], env)
    check("--brief prints nothing when nothing is superseded", rc == 0 and out.strip() == "", out)

    # ---- Drift roots win over the library root ----
    (K / "memory/context/library.md").write_text(
        f"- **Library root:** `{L}`.\n- **Drift roots:**\n  - `{proj / 'payments'}`\n", encoding="utf-8")
    rc, out = run(["scan", "--json"], env)
    j = json.loads(out) if rc in (0, 1) else {}
    check("Drift roots used when set", j.get("where") == "Drift roots"
          and all("/payments/" in r["draft"] for r in j.get("drafts", [])), out)
    (K / "memory/context/library.md").write_text(f"- **Library root:** `{L}`.\n", encoding="utf-8")

    # ---- no template configured ----
    (K / "memory/context/writing.md").write_text("- **Templates:** not set.\n", encoding="utf-8")
    rc, out = run(["scan"], env)
    check("no template: exit 2 with a reason", rc == 2 and "not set" in out, out)
    rc, out = run(["scan", "--brief"], env)
    check("no template: --brief exits 0 and prints nothing to stdout", rc == 0, out)
    (K / "memory/context/writing.md").write_text(
        "# Writing setup\n\n- **Templates:** IA: `templates/ia-template.md`; GDS: `templates/gds-template.docx`.\n",
        encoding="utf-8")

    # ---- the single-draft usage is unchanged ----
    rc, out = run([str(proj / "payments/payments-ia.md")], env)
    check("single draft: still reports the version as behind", "draft claims 2.0, current is 3.1 (behind)" in out, out)
    check("single draft: still reports the section drift (renamed by number), exit 0",
          rc == 0 and "Renamed: 3" in out, f"rc={rc}\n{out}")
    rc, out = run([str(proj / "ledger/IA-42 ledger.md")], env)
    check("single draft: clean draft exits 0", rc == 0 and "(current)" in out, f"rc={rc}\n{out}")
    rc, out = run([str(proj / "ledger/IA-42 ledger.md"), "--json"], env)
    check("single draft: --json unchanged shape", rc == 0 and json.loads(out)["version"]["status"] == "current", out)
    rc, out = run([str(T / "missing.md")], env)
    check("single draft: missing file exits 2", rc == 2, out)

print(f"\n{'FAILED' if fails else 'passed'}: kit-templatecheck scan, {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
