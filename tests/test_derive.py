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
import re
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
# The pushes' own record is kept where Kit keeps it by default, in this test's own Kit (1.9.9), so the listener sees it written there.
DSTATE = T / "kit" / ".install" / "state" / "derive"
ENV = dict(os.environ, KIT_DIR=str(T / "kit"), KIT_INPLACE_STATE=str(T / "inplace"),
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
    was = main_copy.read_bytes(), exec_copy.read_bytes()
    code, out = run("push", master, "--yes")
    ok(code == 1 and out.count("no record of what the last push wrote, so an edit made in it would be lost") == 2
       and was == (main_copy.read_bytes(), exec_copy.read_bytes()),
       "N27: a first push over a copy that differs waits for --force", out)
    code, out = run("push", master, "--yes", "--force")
    ok(code == 0 and "main: written in place" in out and "executive: written in place" in out, "push --yes --force", out)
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
    good_manifest = (LIB / "Payments GDS (master).derive.json").read_text()
    (LIB / "Payments GDS (master).derive.json").write_text("{}")
    code, out = run("plan", master)
    ok(code == 2 and "names no copies" in out, "a manifest with no copies", out)
    # ---- 1.8.40: a dropped section's comments, notes, and pictures stay out (N09); a heading used twice keeps its
    # place (N13); a damaged history stops the push (N27).
    import importlib.machinery
    import importlib.util
    ld = importlib.machinery.SourceFileLoader("kit_derive_mod", str(TOOL))
    kd = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(kd)
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' \
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    rich = LIB / "Rich (master).docx"
    package(rich, "2.0", "DOC-RICH", "Rich (master)")
    with zipfile.ZipFile(rich) as z:
        parts = {i.filename: z.read(i.filename) for i in z.infolist()}
    doc = parts["word/document.xml"].decode()
    doc = doc.replace(f"<w:document {W}>", f"<w:document {W} {R}>")
    doc = doc.replace("Vendor rate limits.</w:t></w:r>",
                      'Vendor rate limits.</w:t></w:r><w:commentRangeStart w:id="4"/><w:r><w:t>k</w:t></w:r>'
                      '<w:commentRangeEnd w:id="4"/><w:r><w:commentReference w:id="4"/></w:r>'
                      '<w:r><w:footnoteReference w:id="3"/></w:r>')
    doc = doc.replace("Thread pools sized at 64.</w:t></w:r>",
                      'Thread pools sized at 64.</w:t></w:r><w:commentRangeStart w:id="5"/><w:r><w:t>s</w:t></w:r>'
                      '<w:commentRangeEnd w:id="5"/><w:r><w:commentReference w:id="5"/></w:r>'
                      '<w:r><w:footnoteReference w:id="2"/></w:r>'
                      '<w:r><w:drawing><a:blip r:embed="rId9"/></w:drawing></w:r>')
    parts["word/document.xml"] = doc.encode()
    WNS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
          'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"'
    parts["word/comments.xml"] = (f'<w:comments {WNS}>'
                                  '<w:comment w:id="4" w:author="A"><w:p w14:paraId="0000AAAA"><w:r><w:t>KEPTCOMMENT</w:t>'
                                  '</w:r></w:p></w:comment><w:comment w:id="5" w:author="B"><w:p w14:paraId="0000BBBB">'
                                  '<w:r><w:t>SECRETCOMMENT about the pools</w:t></w:r></w:p></w:comment></w:comments>').encode()
    parts["word/commentsExtended.xml"] = ('<w15:commentsEx xmlns:w15="http://schemas.microsoft.com/office/word/2012/'
                                          'wordml"><w15:commentEx w15:paraId="0000AAAA" w15:done="0"/><w15:commentEx '
                                          'w15:paraId="0000BBBB" w15:done="0"/></w15:commentsEx>').encode()
    parts["word/footnotes.xml"] = (f'<w:footnotes {WNS}><w:footnote w:type="separator" w:id="-1"><w:p/></w:footnote>'
                                   '<w:footnote w:type="continuationSeparator" w:id="0"><w:p/></w:footnote>'
                                   '<w:footnote w:id="2"><w:p><w:r><w:t>SECRETFOOTNOTE</w:t></w:r></w:p></w:footnote>'
                                   '<w:footnote w:id="3"><w:p><w:r><w:t>KEPTFOOTNOTE</w:t></w:r></w:p></w:footnote>'
                                   '</w:footnotes>').encode()
    parts["word/media/image1.png"] = b"\x89PNG SECRETIMAGEBYTES"
    rels = parts["word/_rels/document.xml.rels"].decode().replace("</Relationships>", (
        '<Relationship Id="rId7" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
        '<Relationship Id="rId8" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>'
        '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
        '<Relationship Id="rId10" Type="http://schemas.microsoft.com/office/2011/relationships/commentsExtended" Target="commentsExtended.xml"/>'
        '</Relationships>'))
    parts["word/_rels/document.xml.rels"] = rels.encode()
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
        b"</Types>", b'<Default Extension="png" ContentType="image/png"/></Types>')
    with zipfile.ZipFile(rich, "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    data, kept, dropped = kd.build(rich, LIB / "nope.docx", {"drop": ["Appendix C*"]})
    with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
        got = {i.filename: z.read(i.filename) for i in z.infolist()}
    blob = b"".join(got.values())
    ok(dropped == ["Appendix C: Engineering notes"] and b"SECRETCOMMENT" not in blob and b"SECRETFOOTNOTE" not in blob
       and b"SECRETIMAGEBYTES" not in blob and "word/media/image1.png" not in got and b'Id="rId9"' not in blob
       and b'0000BBBB' not in got.get("word/commentsExtended.xml", b""),
       "N09: a dropped section's comment, footnote, and picture are nowhere in the copy's package", sorted(got))
    ok(b"KEPTCOMMENT" in got["word/comments.xml"] and b"KEPTFOOTNOTE" in got["word/footnotes.xml"]
       and b'w:type="separator"' in got["word/footnotes.xml"] and b"0000AAAA" in got["word/commentsExtended.xml"],
       "and what the kept sections use (a comment, a footnote, the separators) stays")
    ok(not kd.leftovers(got), "the copy passes the leftovers check", kd.leftovers(got))
    bad = dict(got)
    bad["word/footnotes.xml"] = got["word/footnotes.xml"].replace(b"</w:footnotes>",
                                                                  b'<w:footnote w:id="9"><w:p/></w:footnote></w:footnotes>')
    ok(kd.leftovers(bad) == ["footnote 9"], "a note nothing refers to is caught", kd.leftovers(bad))
    # 1.8.44 (N09): a dropped comment's own link, and the same comments under another prefix with single quotes
    HL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
    RNS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'

    def variant(swap):
        v = dict(parts)
        v["word/comments.xml"] = v["word/comments.xml"].replace(b"<w:comments ", f"<w:comments {RNS} ".encode()).replace(
            b"<w:r><w:t>SECRETCOMMENT", b'<w:hyperlink r:id="rId9"/><w:r><w:t>SECRETCOMMENT').replace(
            b"<w:r><w:t>KEPTCOMMENT", b'<w:hyperlink r:id="rId2"/><w:r><w:t>KEPTCOMMENT')
        v["word/_rels/comments.xml.rels"] = (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId9" Type="{HL}" Target="https://example.com/SECRETLINK" TargetMode="External"/>'
            f'<Relationship Id="rId2" Type="{HL}" Target="https://example.com/keptlink" TargetMode="External">'
            '</Relationship></Relationships>').encode()
        if swap:
            c = v["word/comments.xml"].decode().replace("<w:", "<x:").replace("</w:", "</x:").replace(" w:", " x:")
            v["word/comments.xml"] = re.sub(r'x:id="(\d+)"', r"x:id='\1'", c.replace("xmlns:w=", "xmlns:x=")).encode()
        path = LIB / f"rich{swap}.docx"
        with zipfile.ZipFile(path, "w") as z:
            for n, d in v.items():
                z.writestr(n, d)
        out, _k, _d = kd.build(path, LIB / "nope.docx", {"drop": ["Appendix C*"]})
        with zipfile.ZipFile(__import__("io").BytesIO(out)) as z:
            return {i.filename: z.read(i.filename) for i in z.infolist()}
    for swap in (0, 1):
        got2 = variant(swap)
        blob = b"".join(got2.values())
        ok(b"SECRET" not in blob and b"KEPTCOMMENT" in blob and b"keptlink" in blob and not kd.leftovers(got2),
           "N09: a dropped comment and its private link are nowhere in the copy, and a kept one's stays"
           + (" (another XML prefix, single quotes)" if swap else ""), [n for n in got2 if b"SECRET" in got2[n]])
    # N13: two sections with one heading
    twice = LIB / "Twice.docx"
    package(twice, "1", "DOC-T", "Twice", extra="")
    with zipfile.ZipFile(twice) as z:
        tparts = {i.filename: z.read(i.filename) for i in z.infolist()}

    def with_risks(first, second):
        d = tparts["word/document.xml"].decode().replace(
            p("Risks", "Heading1") + p("Vendor rate limits."),
            p("Risks", "Heading1") + p(first) + p("Operations", "Heading1") + p("Runbooks.") + p("Risks", "Heading1")
            + p(second))
        path = LIB / f"twice-{abs(hash((first, second)))}.docx"
        with zipfile.ZipFile(path, "w") as z:
            for n, v in tparts.items():
                z.writestr(n, d.encode() if n == "word/document.xml" else v)
        return path
    a = kd.section_hashes(with_risks("First risk.", "Second risk."))
    b = kd.section_hashes(with_risks("First risk, edited.", "Second risk."))
    second = "Risks" + kd.MARK + "2"
    ok("Risks" in a and second in a and kd.diff(a, b)[0] == ["Risks"] and kd.label(second) == "Risks (no. 2)",
       "N13: a heading used twice keeps its place, and an edit to the first is seen", (sorted(a), kd.diff(a, b)))

    # N13 (1.8.45): a heading really called "Risks #2" beside two called "Risks"
    def three(second_text, literal):
        d = tparts["word/document.xml"].decode().replace(
            p("Risks", "Heading1") + p("Vendor rate limits."),
            p("Risks", "Heading1") + p("First.") + p("Risks", "Heading1") + p(second_text)
            + p("Risks #2", "Heading1") + p(literal))
        path = LIB / "three.docx"
        with zipfile.ZipFile(path, "w") as z:
            for n, v in tparts.items():
                z.writestr(n, d.encode() if n == "word/document.xml" else v)
        return kd.section_hashes(path)
    base = three("Second.", "Literal.")
    ok(kd.diff(base, three("Second, edited.", "Literal."))[0] == [second]
       and kd.diff(base, three("Second.", "Literal, edited."))[0] == ["Risks #2"],
       "N13: an edit to either is seen, and told apart", sorted(base))
    old = {"sections": {"(cover)": "0", "Risks": "1", "Ops": "2", "Risks #2": "3", "Phase #2": "4"}}
    ok(list(kd.sections_of(old)) == ["(cover)", "Risks", "Ops", second, "Phase #2"],
       "a history from before 1.8.45 is read by its places", kd.sections_of(old))
    # N27 (1.8.45): a readable history without a baseline
    import json
    (LIB / "Payments GDS (master).derive.json").write_text(good_manifest)
    hist = next(DSTATE.glob("*.json"))
    kept_hist, kept_copy = hist.read_text(), exec_copy.read_bytes()
    with zipfile.ZipFile(exec_copy) as z:
        cparts = {i.filename: z.read(i.filename) for i in z.infolist()}
    cparts["word/document.xml"] = cparts["word/document.xml"].replace(b"Vendor rate limits.", b"Edited by hand.")
    with zipfile.ZipFile(exec_copy, "w") as z:
        for n, v in cparts.items():
            z.writestr(n, v)
    edited_copy = exec_copy.read_bytes()
    for bad, what in (("{}", "an empty record"), ('{"copies": {"executive": []}}', "a copy's record of another kind")):
        hist.write_text(bad)
        code, out = run("push", master, "--yes", "--only", "executive")
        ok(code == 2 and "can't be read" in out and exec_copy.read_bytes() == edited_copy, f"N27: {what} stops it", out)
    for bad in ({}, {"pushed": "2026-12-01"}, {"pushed": "2026-12-01", "sections": {}}):
        hist.write_text(json.dumps({"master": str(master), "copies": {"executive": bad}}))
        code, out = run("push", master, "--yes", "--only", "executive")
        ok(code == 1 and "executive: skipped: it differs" in out and exec_copy.read_bytes() == edited_copy,
           "N27: a copy's record without its sections: not overwritten", out)
        code, out = run("drift", master)
        ok(code == 1 and "executive: no record of what the last push wrote" in out, "and drift says so", out)
    exec_copy.write_bytes(kept_copy)
    hist.write_text(kept_hist)
    # R18 (1.8.45): the check on the filter: every picture a kept part refers to is there
    REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pic = {"word/document.xml": f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                                f'xmlns:r="{REL}"><a r:embed="rId5"/></w:document>'.encode(),
           "word/_rels/document.xml.rels": (f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                            f'relationships"><Relationship Id="rId5" Type="{REL}/image" '
                                            'Target="media/image%201.png"></Relationship></Relationships>').encode(),
           "word/media/image 1.png": b"x"}
    ok(not kd.broken_refs(pic), "R18: a picture that's there is fine, however its relationship is written",
       kd.broken_refs(pic))
    ok(kd.broken_refs({k: v for k, v in pic.items() if "media" not in k})
       and kd.broken_refs({k: v for k, v in pic.items() if "_rels" not in k}),
       "R18: a picture or a relationship that's gone is caught")
    # N27: a damaged history stops plan and push; save keeps the last good one
    stfiles = [f for f in DSTATE.glob("*.json")]
    ok(stfiles and all(f.with_name(f.name + ".prev").exists() for f in stfiles),
       "each save keeps the last good history beside it (.prev)", [f.name for f in DSTATE.iterdir()])
    (LIB / "Payments GDS (master).derive.json").write_text(good_manifest)
    for f in stfiles:
        f.write_text('{"copies": ')
    code, out = run("plan", master)
    ok(code != 0 and "can't be read" in out and ".prev" in out, "a damaged history: plan stops and names the good copy",
       out[-300:])
    before_exec = exec_copy.read_bytes()
    code, out = run("push", master, "--yes")
    ok(code != 0 and exec_copy.read_bytes() == before_exec, "and push writes nothing", out[-300:])
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-derive tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
