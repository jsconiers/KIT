#!/usr/bin/env python3
"""Tests for kit-derive (1.8.32): copies built from a master document (sections kept or dropped by heading), each
keeping its own identity (its SharePoint columns and Document ID, its title), the master's own Document ID never
carried across, Word's prefixes left as they were, the contents list set to update; plan, push through kit-inplace
(in place: the same file), and drift (the master changed, a copy edited directly, which push then skips unless
--force). Synthetic Word packages in a throwaway folder.

  python3 tests/test_derive.py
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
TOOL = REPO / "shared/bin/kit-derive"
sys.path.insert(0, str(REPO / "shared"))
import kit_doctext  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:2000])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-derive-"))
LIB = T / "Team Library"
LIB.mkdir()
ENV = dict(os.environ, KIT_DIR=str(T / "kit"), KIT_INPLACE_STATE=str(T / "inplace"), KIT_DERIVE_STATE=str(T / "derive"),
           KIT_SPID_SYNC_CMD="off")
W = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
     'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
     'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14"')


def p(text, style=None):
    sp = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p w14:paraId="1A2B3C4D">{sp}<w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def body(version, risks="Vendor rate limits.", extra=""):
    return (p("Payments GDS", "Title") + p(f"Version: {version}") + p("Contents")
            + p("Executive summary", "Heading1") + p("We tokenise card numbers at the edge.")
            + p("Design", "Heading1") + p("Two regions, active-active." + extra)
            + p("Risks", "Heading1") + p(risks)
            + p("Appendix C: Engineering notes", "Heading1") + p("Thread pools sized at 64.")
            + '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr>')


def package(path, version, doc_id, title, risks="Vendor rate limits.", extra="", custom_props=True):
    ns = "0a1b2c3d-0000-4000-8000-000000000001"
    parts = {
        "[Content_Types].xml": ('<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                '<Default Extension="xml" ContentType="application/xml"/>'
                                '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                                '<Override PartName="/customXml/itemProps1.xml" ContentType="application/vnd.openxmlformats-officedocument.customXmlProperties+xml"/>'
                                '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                                + ('<Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>' if custom_props else "")
                                + '</Types>'),
        "_rels/.rels": ('<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                        + ('<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/>' if custom_props else "")
                        + '</Relationships>'),
        "word/document.xml": f'<?xml version="1.0"?><w:document {W}><w:body>{body(version, risks, extra)}</w:body></w:document>',
        "word/styles.xml": ('<?xml version="1.0"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                            '<w:style w:styleId="Title"><w:name w:val="Title"/></w:style>'
                            '<w:style w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>'),
        "word/settings.xml": '<?xml version="1.0"?><w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:zoom w:percent="100"/></w:settings>',
        "word/_rels/document.xml.rels": ('<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                                         '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
                                         '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml" Target="../customXml/item1.xml"/>'
                                         '</Relationships>'),
        "customXml/item1.xml": ('<p:properties xmlns:p="http://schemas.microsoft.com/office/2006/metadata/properties"><documentManagement>'
                                f'<_dlc_DocId xmlns="{ns}">{doc_id}</_dlc_DocId><_dlc_DocIdItemGuid xmlns="{ns}">{doc_id}-guid</_dlc_DocIdItemGuid>'
                                '</documentManagement></p:properties>'),
        "customXml/itemProps1.xml": '<ds:datastoreItem xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml" ds:itemID="{AAAA}"/>',
        "customXml/_rels/item1.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXmlProps" Target="itemProps1.xml"/></Relationships>',
        "docProps/core.xml": ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                              f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{title}</dc:title></cp:coreProperties>'),
    }
    if custom_props:
        parts["docProps/custom.xml"] = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
                                        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                                        f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="2" name="Owner note"><vt:lpwstr>{title}</vt:lpwstr></property></Properties>')
    with zipfile.ZipFile(str(path), "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    return path


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV, timeout=600)
    return r.returncode, r.stdout + r.stderr


def zread(path, name):
    with zipfile.ZipFile(str(path)) as z:
        return z.read(name).decode("utf-8")


def text(path):
    return " ".join(b.text for b in kit_doctext.blocks(path))


try:
    master = package(LIB / "Payments GDS (master).docx", "1.1", "DOC-MASTER", "Payments GDS (master)",
                     risks="Vendor rate limits. Key rotation outage.")
    main_copy = package(LIB / "Payments GDS.docx", "1.0", "DOC-MAIN", "Payments GDS")
    exec_copy = package(LIB / "Payments GDS - executive.docx", "1.0", "DOC-EXEC", "Payments GDS: executive summary",
                        custom_props=False)
    (LIB / "Payments GDS (master).derive.json").write_text(json.dumps({"copies": {
        "main": {"file": "Payments GDS.docx", "drop": ["Engineering notes"]},
        "executive": {"file": "Payments GDS - executive.docx", "keep": ["Executive summary", "Risks"],
                      "title": "Payments GDS: executive summary"}}}))
    ino = {n: os.stat(f).st_ino for n, f in (("main", main_copy), ("exec", exec_copy))}

    code, out = run("plan", master)
    ok(code == 0 and "main: Payments GDS.docx" in out and "leaving out Appendix C: Engineering notes" in out
       and "a push changes: (cover), Risks" in out, "plan: what each copy gets, and which sections a push changes", out)
    ok("executive" in out and "leaving out Design, Appendix C: Engineering notes" in out,
       "keep: only the sections named (and the cover)", out)

    code, out = run("build", master, "executive", "--out", T / "exec-preview.docx")
    prev = T / "exec-preview.docx"
    doc = zread(prev, "word/document.xml")
    ok(code == 0 and "Executive summary" in doc and "Risks" in doc and "Two regions" not in doc
       and "Thread pools" not in doc and "Version: 1.1" in doc and "<w:sectPr>" in doc,
       "build: the cover, the kept sections, and the page setup; nothing else", out)
    ok('mc:Ignorable="w14"' in doc and 'w14:paraId=' in doc and "ns0:" not in doc, "Word's prefixes kept as they were",
       doc[:300])
    cx = zread(prev, "customXml/item1.xml")
    ok("DOC-EXEC" in cx and "DOC-MASTER" not in cx, "the copy keeps its own Document ID; the master's isn't carried", cx)
    core = zread(prev, "docProps/core.xml")
    ok("<dc:title>Payments GDS: executive summary</dc:title>" in core, "the manifest's title", core)
    with zipfile.ZipFile(prev) as z:
        names = z.namelist()
    ok("docProps/custom.xml" not in names and "custom-properties" not in zread(prev, "_rels/.rels")
       and "/docProps/custom.xml" not in zread(prev, "[Content_Types].xml"),
       "the master's own custom properties don't go to a copy that has none", names)
    ok('<w:updateFields w:val="true"/>' in zread(prev, "word/settings.xml"), "the contents list updates on open")
    rels = zread(prev, "word/_rels/document.xml.rels")
    ok(rels.count("relationships/customXml") == 1 and "styles.xml" in rels, "one customXml relationship, the rest kept",
       rels)
    code, out = run("build", master, "main", "--out", main_copy)
    ok(code == 2 and "must be a new file" in out, "build never writes over a copy", out)

    code, out = run("push", master)
    ok(code == 0 and "nothing written" in out and "Version: 1.0" in text(main_copy), "push without --yes writes nothing",
       out)
    code, out = run("push", master, "--yes")
    ok(code == 0 and "main: written in place" in out and "executive: written in place" in out, "push --yes", out)
    ok("Version: 1.1" in text(main_copy) and "Key rotation outage" in text(main_copy)
       and "Thread pools" not in text(main_copy), "the main copy has the master's change, without the dropped section")
    ok(os.stat(main_copy).st_ino == ino["main"] and os.stat(exec_copy).st_ino == ino["exec"],
       "written in place: the same files")
    ok("DOC-MAIN" in zread(main_copy, "customXml/item1.xml") and "Payments GDS</dc:title>" in zread(main_copy,
                                                                                                    "docProps/core.xml"),
       "each copy keeps its identity after the push")
    ok(list((LIB / "archive").glob("Payments GDS v1.0.docx")), "kit-inplace kept an archive copy first",
       list((LIB / "archive").glob("*")) if (LIB / "archive").exists() else None)
    code, out = run("drift", master)
    ok(code == 0 and "main: in step" in out and "executive: in step" in out, "drift right after a push: in step", out)

    package(master, "1.2", "DOC-MASTER", "Payments GDS (master)", risks="Vendor rate limits. Key rotation outage.",
            extra=" Failover in 4 minutes.")
    code, out = run("drift", master)
    ok(code == 1 and "main: master changed; the master changed: (cover), Design" in out and "executive: master changed"
       in out, "drift: the master changed, by section", out)
    # Someone edits the executive copy directly (in place, keeping its identity).
    data = zread(exec_copy, "word/document.xml").replace("Vendor rate limits.", "Vendor rate limits (edited by hand).")
    tmp = T / "x.docx"
    with zipfile.ZipFile(exec_copy) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for i in zin.infolist():
            zout.writestr(i, data if i.filename == "word/document.xml" else zin.read(i.filename))
    with open(exec_copy, "r+b") as f:
        f.write(tmp.read_bytes())
        f.truncate()
    code, out = run("drift", master)
    ok("executive: both changed" in out and "edited directly: Risks" in out, "drift: a copy edited directly", out)
    code, out = run("push", master, "--yes")
    ok(code == 1 and "executive: skipped: edited directly since the last push (Risks)" in out
       and "main: written in place" in out, "push skips a copy edited directly, and writes the rest", out)
    ok("(edited by hand)" in text(exec_copy), "the hand edit is still there")
    code, out = run("push", master, "--yes", "--force", "--only", "executive")
    ok(code == 0 and "(edited by hand)" not in text(exec_copy), "--force overwrites it, for the copy named", out)

    code, out = run("plan", master, "--only", "nobody")
    ok(code == 2 and "no copy named 'nobody'" in out, "an unknown copy name: usage problem", out)
    (LIB / "Payments GDS (master).derive.json").write_text("{}")
    code, out = run("plan", master)
    ok(code == 2 and "names no copies" in out, "a manifest with no copies", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-derive tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
