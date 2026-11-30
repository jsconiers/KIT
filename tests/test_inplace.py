#!/usr/bin/env python3
"""Tests for kit-inplace, the edit-in-place guard: begin (the archive copy's name, never over an existing copy, the
version from properties, the cover, a footer, or the Document History table, a refusal without one, other products'
versions ignored), write (the same file ID after, refused for a swapped file, a missing archive copy, a changed or
dropped Document ID, an Office lock file, a file changed since begin, no record), check (exit codes, version and
history warnings), status, and paths with spaces and Windows-style names. Synthetic .docx files built with zipfile;
nothing outside a temp folder is touched.

  python3 tests/test_inplace.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-inplace"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-inplace-"))
ENV = dict(os.environ, KIT_DIR=str(TMP / "kit"), KIT_INPLACE_STATE=str(TMP / "state"))
LIB = TMP / "Shared Library" / "NTLM to Kerberos"
LIB.mkdir(parents=True)

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def para(t):
    return f"<w:p><w:r><w:t xml:space=\"preserve\">{t}</w:t></w:r></w:p>"


def table(rows):
    out = "<w:tbl>"
    for r in rows:
        out += "<w:tr>" + "".join(f"<w:tc>{para(c)}</w:tc>" for c in r) + "</w:tr>"
    return out + "</w:tbl>"


def docx(path, body="", footer=None, core_version=None, doc_id="DOC-123-45", history=None, extra_custom=""):
    parts = {"[Content_Types].xml": "<Types/>"}
    b = body
    if history is not None:
        b += para("Document History") + table([["Version", "Date", "Author", "Changes"]] + history)
    parts["word/document.xml"] = f"<w:document {W}><w:body>{b}</w:body></w:document>"
    if footer:
        parts["word/footer1.xml"] = f"<w:ftr {W}>{para(footer)}</w:ftr>"
    cv = f"<cp:version>{core_version}</cp:version>" if core_version else ""
    parts["docProps/core.xml"] = ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
                                  f'metadata/core-properties">{cv}</cp:coreProperties>')
    props = extra_custom
    if doc_id:
        props += ('<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="_dlc_DocId">'
                  f'<vt:lpwstr>{doc_id}</vt:lpwstr></property>'
                  '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="_dlc_DocIdUrl">'
                  f'<vt:lpwstr>https://example.invalid/_layouts/DocIdRedir.aspx?ID={doc_id}, {doc_id}</vt:lpwstr>'
                  '</property>')
    parts["docProps/custom.xml"] = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
                                    'custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/'
                                    f'2006/docPropsVTypes">{props}</Properties>')
    with zipfile.ZipFile(str(path), "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    return path


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL)] + [str(a) for a in args], capture_output=True, text=True,
                       env=ENV, timeout=60)
    return r.returncode, r.stdout + r.stderr


def js(*args):
    code, out = run(*args, "--json")
    try:
        return code, json.loads(out)
    except ValueError:
        return code, {"raw": out}


try:
    # ---- begin: version from the cover, archive naming ----
    doc = docx(LIB / "NTLM IA.docx", body=para("NTLM to Kerberos") + para("Version: 0.5.4 DRAFT") +
               para("Built on the IA template version 26.01.14"),
               history=[["0.5.3", "19-Nov-2026", "Architect", "Pack"], ["0.5.4", "19-Nov-2026", "Architect", "Fixes"]])
    ino = os.stat(doc).st_ino
    code, out = js("begin", doc)
    ok(code == 0 and out["version"] == "0.5.4", "begin reads the cover's version", out)
    arch = LIB / "archive" / "NTLM IA v0.5.4.docx"
    ok(arch.is_file() and arch.read_bytes() == doc.read_bytes(), "archive copy named '<name> v<version>.docx'", out)
    ok(out.get("doc_id", {}).get("id") == "DOC-123-45", "Document ID recorded", out)

    # never over an existing copy
    arch.write_bytes(b"older copy")
    code, out = js("begin", doc)
    ok(code == 0 and arch.read_bytes() == b"older copy", "begin never overwrites an existing archive copy", out)
    ok(any("kept" in n for n in out.get("notes", [])), "begin says the existing copy was kept", out)
    shutil.copyfile(doc, arch)

    # Archive/ when that's the folder there
    lib2 = TMP / "lib2"
    (lib2 / "Archive").mkdir(parents=True)
    d2 = docx(lib2 / "GDS-42.docx", footer="GDS-42 | Version 1.6 | Internal")
    code, out = js("begin", d2)
    ok(code == 0 and out["version"] == "1.6" and pathlib.Path(out["archive"]).parent.name == "Archive"
       and (lib2 / "Archive" / "GDS-42 v1.6.docx").is_file(), "footer version, and an existing Archive/ folder used", out)

    # properties first, then the history table's last row
    d3 = docx(lib2 / "props.docx", core_version="2.1", body=para("Version 9.9"))
    ok(js("begin", d3)[1].get("version") == "2.1", "core properties version wins")
    d4 = docx(lib2 / "hist.docx", body=para("A design"),
              history=[["1.0", "01-Oct-2026", "A", "First"], ["1.1", "05-Oct-2026", "A", "Second"]])
    ok(js("begin", d4)[1].get("version") == "1.1", "Document History table's last row as a last resort")

    # refusal without a version; other products' versions ignored; --version overrides
    d5 = docx(lib2 / "nover.docx", body=para("Runs on Windows Server version 2016") + para("Template version 3"))
    code, out = run("begin", d5)
    ok(code == 1 and "--version" in out, "begin refuses without a version and asks for --version", out)
    code, out = js("begin", d5, "--version", "v0.2")
    ok(code == 0 and out["version"] == "0.2" and (lib2 / "Archive" / "nover v0.2.docx").is_file(),
       "--version gives the version (leading v dropped)", out)

    # ---- write: in place, same file ID ----
    scratch = TMP / "scratch.docx"
    docx(scratch, body=para("Version: 0.5.5 DRAFT") + para("Edited"),
         history=[["0.5.3", "x", "A", "Pack"], ["0.5.4", "x", "A", "Fixes"], ["0.5.5", "30-Nov-2026", "A", "More"]])
    code, out = js("write", doc, "--from", scratch)
    ok(code == 0, "write succeeds after begin", out)
    ok(os.stat(doc).st_ino == ino and doc.read_bytes() == scratch.read_bytes(), "same inode, scratch's content", out)
    ok(pathlib.Path(out.get("before_write", "")).is_file(), "content before the write kept", out)

    # check: all good
    code, out = js("check", doc)
    ok(code == 0 and not out["fail"] and not out["warn"], "check passes: version bumped, history row added", out)

    # a second write is allowed (the record follows the last write)
    docx(scratch, body=para("Version: 0.5.5 DRAFT") + para("Edited again"),
         history=[["0.5.4", "x", "A", "Fixes"], ["0.5.5", "30-Nov-2026", "A", "More"], ["0.5.5", "y", "A", "z"]])
    ok(run("write", doc, "--from", scratch)[0] == 0, "a second write after the first")

    # refused: changed since the last write
    with open(doc, "r+b") as f:
        f.seek(0, 2)
        f.write(b"\0")
    code, out = run("write", doc, "--from", scratch)
    ok(code == 1 and "changed since" in out, "write refuses a file changed since begin or the last write", out)

    # refused: Document ID dropped, Document ID changed
    run("begin", doc)
    noid = docx(TMP / "noid.docx", body=para("Version 0.5.6"), doc_id=None)
    code, out = run("write", doc, "--from", noid)
    ok(code == 1 and "lost the SharePoint Document ID" in out, "write refuses a scratch that dropped the Doc ID", out)
    other = docx(TMP / "other.docx", body=para("Version 0.5.6"), doc_id="DOC-999-1")
    code, out = run("write", doc, "--from", other)
    ok(code == 1 and "different Document ID" in out, "write refuses a different Doc ID", out)

    # refused: Office lock file
    lock = LIB / "~$NTLM IA.docx"
    lock.write_bytes(b"owner")
    code, out = run("write", doc, "--from", scratch)
    ok(code == 1 and "open in Office" in out, "write refuses while the document is open in Word", out)
    lock.unlink()
    lock2 = LIB / "~$LM IA.docx"  # Word drops leading characters for long names
    lock2.write_bytes(b"owner")
    ok(run("write", doc, "--from", scratch)[0] == 1, "write sees a shortened lock file name too")
    lock2.unlink()

    # refused: archive copy missing
    saved = arch.read_bytes()
    run("begin", doc)
    rec_arch = json.loads(run("status", doc, "--json")[1])["records"][0]["archive"]
    pathlib.Path(rec_arch).unlink()
    code, out = run("write", doc, "--from", scratch)
    ok(code == 1 and "archive copy" in out, "write refuses when the archive copy is missing", out)
    code, out = js("check", doc)
    ok(code == 1 and any("archive copy missing" in x for x in out["fail"]), "check fails without the archive copy", out)
    pathlib.Path(rec_arch).write_bytes(saved)

    # refused: swapped file (a new file under the same name)
    run("begin", doc)
    swap = TMP / "swap.docx"
    shutil.copyfile(doc, swap)
    os.replace(swap, doc)  # the way a scratch copy gets swapped in
    code, out = run("write", doc, "--from", scratch)
    ok(code == 1 and "isn't the same file" in out, "write refuses a swapped-in file (inode changed)", out)
    code, out = js("check", doc)
    ok(code == 1 and any("file ID changed" in x for x in out["fail"]), "check fails on a changed file ID", out)

    # refused: no record
    fresh = docx(TMP / "fresh.docx", body=para("Version 1.0"))
    code, out = run("write", fresh, "--from", scratch)
    ok(code == 1 and "begin" in out, "write refuses without begin", out)
    ok(run("check", fresh)[0] == 2, "check without a record is a usage problem (2)")

    # check warnings: no bump, no history row
    d6 = docx(lib2 / "warn.docx", body=para("Version 1.0"), history=[["1.0", "d", "A", "c"]])
    run("begin", d6)
    s6 = docx(TMP / "s6.docx", body=para("Version 1.0") + para("Edited"), history=[["1.0", "d", "A", "c"]])
    run("write", d6, "--from", s6)
    code, out = js("check", d6)
    ok(code == 3 and any("still 1.0" in w for w in out["warn"]) and any("History row" in w for w in out["warn"]),
       "check warns (exit 3) when the version wasn't bumped and no history row was added", out)

    # status
    code, out = js("status")
    ok(code == 0 and len(out["records"]) >= 5, "status lists the records", out)

    # Windows-style and unusual names: spaces, parentheses, '&', non-ASCII
    wdir = TMP / "Shared Team Site" / "Demo - PRD (MVP) & build"
    wdir.mkdir(parents=True)
    wd = docx(wdir / "Résumé GDS-42.docx", body=para("Version 1.1"))
    winode = os.stat(wd).st_ino
    code, out = js("begin", wd)
    ok(code == 0 and (wdir / "archive" / "Résumé GDS-42 v1.1.docx").is_file(), "begin on an unusual path", out)
    ws = docx(TMP / "ws.docx", body=para("Version 1.2"))
    code, out = run("write", wd, "--from", ws)
    ok(code == 0 and os.stat(wd).st_ino == winode, "write on an unusual path keeps the inode", out)

    # nothing written outside the temp folder: the state lives where KIT_INPLACE_STATE says
    ok(any((TMP / "state").glob("*.json")) and not (TMP / "kit").exists(), "records only in KIT_INPLACE_STATE")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
