#!/usr/bin/env python3
"""Tests for kit-inplace, the edit-in-place guard: begin (the archive copy's name, never over an existing copy, the
version from properties, the cover, a footer, or the Document History table, a refusal without one, other products'
versions ignored), write (the same file ID after, refused for a swapped file, a missing archive copy, a changed or
dropped Document ID, an Office lock file, a file changed since begin, no record), check (exit codes, version and
history warnings), status, and paths with spaces and Windows-style names. From 1.8.10: SharePoint-shaped files (the
Document ID in customXml, SharePoint's and Office's own properties never taken for the version), a Document History
table inside a cover page or a layout table, only the cover, headers, and footers read for a Version line, a
disagreement refused, a deck's first slide as shown, another kind of document refused, another document's lock file,
the archive folder's spelling, a link, and records from before 1.8.10. Synthetic .docx and .pptx files built with
zipfile; nothing outside a temp folder is touched.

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
ENV = dict(os.environ, KIT_DIR=str(TMP / "kit"), KIT_INPLACE_STATE=str(TMP / "state"),
           KIT_SPID_SYNC_CMD="off")   # no sync client here: the file ID decides (tests/test_spcheck.py has the rest)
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


def heading(t):
    return f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{t}</w:t></w:r></w:p>'


PAGE_BREAK = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def cover_page(inner):
    """Word's cover page: a content control from the Cover Pages gallery."""
    return ('<w:sdt><w:sdtPr><w:docPartObj><w:docPartGallery w:val="Cover Pages"/><w:docPartUnique/></w:docPartObj>'
            f'</w:sdtPr><w:sdtContent>{inner}</w:sdtContent></w:sdt>')


def text_box(choice, fallback):
    """A paragraph anchoring a text box, with Office's fallback copy of it (which can be stale)."""
    mc = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    return (f'<w:p><w:r><mc:AlternateContent {mc}><mc:Choice Requires="wps"><w:drawing><w:txbxContent>{para(choice)}'
            f'</w:txbxContent></w:drawing></mc:Choice><mc:Fallback><w:pict><w:txbxContent>{para(fallback)}'
            '</w:txbxContent></w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>')


def prop(name, val, pid):
    return (f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{pid}" name="{name}">'
            f'<vt:lpwstr>{val}</vt:lpwstr></property>')


def sharepoint(doc_id, columns=""):
    """customXml/item1.xml the way SharePoint keeps a library's columns in a file, the Document ID among them."""
    ns = "0a1b2c3d-0000-4000-8000-000000000001"
    return ('<p:properties xmlns:p="http://schemas.microsoft.com/office/2006/metadata/properties" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><documentManagement>'
            f'<_dlc_DocId xmlns="{ns}">{doc_id}</_dlc_DocId><_dlc_DocIdUrl xmlns="{ns}"><Url>https://example.invalid/'
            f'_layouts/15/DocIdRedir.aspx?ID={doc_id}</Url><Description>{doc_id}</Description></_dlc_DocIdUrl>'
            f'{columns}</documentManagement></p:properties>')


def pptx(path, slides, order):
    """A deck: SLIDES are {part number: (slide text paragraphs, footer text)}; ORDER is the part numbers as shown."""
    p, a = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"', \
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    parts = {"[Content_Types].xml": "<Types/>"}
    ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{n}"/>' for i, n in enumerate(order))
    parts["ppt/presentation.xml"] = f"<p:presentation {p} {r}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>"
    rels = "".join(f'<Relationship Id="rId{n}" Type="slide" Target="slides/slide{n}.xml"/>' for n in slides)
    parts["ppt/_rels/presentation.xml.rels"] = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/'
                                                f'2006/relationships">{rels}</Relationships>')
    for n, (texts, footer) in slides.items():
        body = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in texts)
        sps = f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><p:txBody>{body}</p:txBody></p:sp>'
        if footer:
            sps += ('<p:sp><p:nvSpPr><p:nvPr><p:ph type="ftr"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r>'
                    f'<a:t>{footer}</a:t></a:r></a:p></p:txBody></p:sp>')
        parts[f"ppt/slides/slide{n}.xml"] = f"<p:sld {p} {a}><p:cSld><p:spTree>{sps}</p:spTree></p:cSld></p:sld>"
    with zipfile.ZipFile(str(path), "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    return path


def docx(path, body="", footer=None, core_version=None, doc_id="DOC-123-45", history=None, extra_custom="",
         custom_xml=None):
    parts = {"[Content_Types].xml": "<Types/>"}
    if custom_xml:
        parts["customXml/item1.xml"] = custom_xml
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

    # properties first (when nothing in the document disagrees), then the history table
    d3 = docx(lib2 / "props.docx", core_version="2.1", body=para("A design"))
    ok(js("begin", d3)[1].get("version") == "2.1", "core properties version used")
    d3b = docx(lib2 / "props-differ.docx", core_version="2.1", body=para("Version 9.9"))
    code, out = run("begin", d3b)
    ok(code == 1 and "2.1" in out and "9.9" in out and "--version" in out
       and not (lib2 / "Archive" / "props-differ v2.1.docx").exists(),
       "begin refuses when the document disagrees on its version, names both, and makes no archive copy", out)
    code, out = js("begin", d3b, "--version", "9.9")
    ok(code == 0 and out["version"] == "9.9" and any("2.1" in n for n in out.get("notes", [])),
       "--version settles a disagreement, and begin notes what the document says", out)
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

    # ---- 1.8.10: SharePoint documents, cover pages, and other places 1.8.8 misread ----
    lib3 = TMP / "Team Library"
    lib3.mkdir()
    hist2 = [["Version", "Date", "Author", "Changes"], ["0.9", "01-Oct-2026", "A", "Draft"],
             ["1.0", "05-Oct-2026", "A", "Approved"]]
    sp_props = (prop("ContentTypeId", "0x0101", 2)
                + prop("_dlc_DocIdItemGuid", "6f1d0000-0000-4000-8000-00000000000a", 3)
                + prop("_UIVersionString", "12.0", 4) + prop("owshiddenversion", "37", 5)
                + prop("VersionId", "4417203", 6) + prop("Document Version", "7.0", 7))
    sp = docx(lib3 / "Design Spec.docx", doc_id=None, extra_custom=sp_props,
              custom_xml=sharepoint("DOC-777-12", '<Document_x0020_Version xmlns="x">7.0</Document_x0020_Version>'),
              body=cover_page(para("Design Spec") + para("Document History") + table(hist2))
              + heading("Overview") + para("The queue runs Kafka version 3.6."))
    code, out = js("begin", sp)
    ok(code == 0 and out.get("version") == "1.0", "SharePoint's and Office's properties aren't the version "
       "(_UIVersionString, owshiddenversion, a VersionId, a library column), nor the body's text", out)
    ok(out.get("version_source") == "the Document History table"
       and (lib3 / "archive" / "Design Spec v1.0.docx").is_file(),
       "the Document History table inside the cover page is found, and names the archive copy", out)
    ok((out.get("doc_id") or {}).get("id") == "DOC-777-12", "the Document ID SharePoint keeps in customXml is read",
       out)
    s_noid = docx(TMP / "sp-noid.docx", doc_id=None, extra_custom=sp_props,
                  body=cover_page(para("Document History") + table(hist2 + [["1.1", "d", "A", "c"]])))
    code, out = run("write", sp, "--from", s_noid)
    ok(code == 1 and "lost the SharePoint Document ID (DOC-777-12)" in out,
       "write refuses a scratch without SharePoint's Document ID", out)
    s_other = docx(TMP / "sp-other.docx", doc_id=None, custom_xml=sharepoint("DOC-777-99"),
                   body=cover_page(para("Document History") + table(hist2 + [["1.1", "d", "A", "c"]])))
    code, out = run("write", sp, "--from", s_other)
    ok(code == 1 and "different Document ID (DOC-777-99)" in out, "write refuses a different SharePoint Document ID",
       out)
    s_good = docx(TMP / "sp-good.docx", doc_id=None, extra_custom=sp_props,
                  custom_xml=sharepoint("DOC-777-12", '<Document_x0020_Version xmlns="x">7.0</Document_x0020_Version>'),
                  body=cover_page(para("Design Spec") + para("Document History")
                                  + table(hist2 + [["1.1", "30-Nov-2026", "A", "Edited"]])) + heading("Overview"))
    ok(run("write", sp, "--from", s_good)[0] == 0, "write accepts a scratch that keeps the Document ID")
    code, out = js("check", sp)
    ok(code == 0 and any("DOC-777-12" in x for x in out["pass"]) and any("1.0 -> 1.1" in x for x in out["pass"])
       and any("row added" in x for x in out["pass"]),
       "check: Document ID kept, version bumped, history row added", out)

    # an author's own Version property counts when it agrees; an item number never does
    own_prop = docx(lib3 / "own.docx", extra_custom=prop("Version", "1.3", 9), body=para("Version 1.3"))
    code, out = js("begin", own_prop)
    ok(code == 0 and out["version"] == "1.3" and out["version_source"] == "document property 'Version'",
       "an author's Version property is read", out)
    item_no = docx(lib3 / "itemno.docx", extra_custom=prop("Version", "4417203", 9), body=para("A design"))
    code, out = run("begin", item_no)
    ok(code == 1 and "no version found" in out, "a 'version' that's an item number (4417203) isn't one", out)

    # only the cover and the headers and footers say the version, not the body
    body_only = docx(lib3 / "body.docx", body=para("Design") + PAGE_BREAK + para("Runs Kafka version 3.6."),
                     history=[["1.1", "d", "A", "c"]])
    ok(js("begin", body_only)[1].get("version") == "1.1", "a version in the body after a page break isn't read")
    after_h1 = docx(lib3 / "noncover.docx", body=heading("Overview") + para("Runs Kafka version 3.6."),
                    history=[["2.0", "d", "A", "c"]])
    ok(js("begin", after_h1)[1].get("version") == "2.0", "with no cover, nothing after the first Heading 1 is read")
    rendered = docx(lib3 / "rendered.docx", body=para("Design") + '<w:p><w:r><w:lastRenderedPageBreak/><w:t>Runs '
                    'Kafka version 3.6.</w:t></w:r></w:p>', history=[["1.4", "d", "A", "c"]])
    ok(js("begin", rendered)[1].get("version") == "1.4", "Word's mark of a laid-out page break ends the cover too")
    mid = docx(lib3 / "midbreak.docx", body='<w:p><w:r><w:t>Design</w:t></w:r><w:r><w:br w:type="page"/></w:r>'
               '<w:r><w:t>Runs Kafka version 3.6.</w:t></w:r></w:p>', history=[["1.5", "d", "A", "c"]])
    ok(js("begin", mid)[1].get("version") == "1.5", "the words after a page break inside a paragraph aren't the cover")
    boxed = docx(lib3 / "boxed.docx", body=text_box("Version 2.4", "Version 2.3"), history=[["2.4", "d", "A", "c"]])
    code, out = js("begin", boxed)
    ok(code == 0 and out.get("version") == "2.4", "a text box on the cover is read; Office's stale fallback copy isn't",
       out)

    # which table is the Document History table
    inventory = docx(lib3 / "inventory.docx", body=para("Design") + PAGE_BREAK + para("Components")
                     + table([["Component", "Version", "Release Date", "Description"],
                              ["Queue", "3.6", "01-Jan-2026", "Messaging"]]),
                     history=[["1.0", "d", "A", "c"], ["1.1", "d", "A", "c"]])
    ok(js("begin", inventory)[1].get("version") == "1.1",
       "a titled Document History table wins over a components table with a Version column")
    newest_first = docx(lib3 / "newest.docx", body=para("Design"),
                        history=[["1.2", "d", "A", "c"], ["1.1", "d", "A", "c"], ["1.0", "d", "A", "c"]])
    ok(js("begin", newest_first)[1].get("version") == "1.2", "newest-first history: the highest version")
    titled_row = docx(lib3 / "titlerow.docx", body=para("Design") + table(
        [["Revision History"], ["Rev.", "Date", "Description", "Author"], ["1", "d", "First", "A"],
         ["2", "d", "Second", "A"]]))
    ok(js("begin", titled_row)[1].get("version") == "2", "a title row inside the table, and a Rev. column")
    nested = docx(lib3 / "nested.docx", body=para("Design") + "<w:tbl><w:tr><w:tc>" + para("Document History")
                  + table([["Version", "Date", "Author", "Changes"], ["3.0", "d", "A", "c"], ["3.1", "d", "A", "c"]])
                  + "</w:tc></w:tr></w:tbl>")
    code, out = js("begin", nested)
    rec = json.loads((TMP / "state" / next(p.name for p in (TMP / "state").glob("*.json")
                                           if json.loads(p.read_text())["name"] == "nested.docx")).read_text())
    ok(code == 0 and out.get("version") == "3.1" and rec.get("history_rows") == 2,
       "a history table inside a layout table: its own rows only", (out, rec.get("history_rows")))

    # a deck: its first slide as shown (not slide1.xml), and its footers
    deck = pptx(lib3 / "Review Deck.pptx", {1: (["Queue sizing", "Runs Kafka version 3.6"], None),
                                           2: (["Review Deck", "Version 2.0"], None),
                                           3: (["Next steps"], "Review Deck | Version 2.0")}, order=[2, 1, 3])
    code, out = js("begin", deck)
    ok(code == 0 and out.get("version") == "2.0" and "first slide" in out.get("version_source", ""),
       "a deck's version from its first slide as shown, and its footers agree", out)
    code, out = run("write", sp, "--from", deck)
    ok(code == 1 and "a PowerPoint document" in out and "a Word one" in out,
       "write refuses a scratch of another kind (a deck into a Word document)", out)

    # --version takes a version, nothing else
    code, out = run("begin", d5, "--version", "1.2/../x")
    ok(code == 1 and "isn't a version" in out and not (lib2 / "Archive" / "x.docx").exists(),
       "--version refuses a path in the version", out)

    # another document's lock file that ends the same way isn't this one's
    other_lock, own_lock = lib3 / "~$cover.docx", lib3 / "~$ncover.docx"
    other_lock.write_bytes(b"owner")  # "cover.docx" is open in Word; "noncover.docx" isn't
    code, out = run("begin", after_h1)
    ok(code == 0, "another document's lock file whose name ends the same doesn't block begin", out)
    own_lock.write_bytes(b"owner")  # Word's lock file for "noncover.docx" (its first two characters dropped)
    code, out = run("begin", after_h1)
    ok(code == 1 and "open in Office" in out, "the document's own shortened lock file still does", out)
    own_lock.unlink()
    other_lock.unlink()

    # an archive folder spelled another way is used, not a second one
    lib4 = TMP / "lib4"
    (lib4 / "ARCHIVE").mkdir(parents=True)
    caps = docx(lib4 / "caps.docx", body=para("Version 1.0"))
    code, out = js("begin", caps)
    ok(code == 0 and (lib4 / "ARCHIVE" / "caps v1.0.docx").is_file()
       and [p.name for p in lib4.iterdir() if p.is_dir()] == ["ARCHIVE"], "an existing ARCHIVE folder is used", out)

    # check through a link to the file isn't a name change
    link = TMP / "link-to-caps.docx"
    try:
        os.symlink(caps, link)
    except (OSError, NotImplementedError):
        link = None
    if link:
        code, out = js("check", link)
        ok(not any("name changed" in x for x in out.get("fail", [])), "check through a link isn't a name change", out)

    # a record begun before 1.8.10 (no format): write asks for begin again; check says so without failing
    rp = next(p for p in (TMP / "state").glob("*.json") if json.loads(p.read_text())["name"] == "caps.docx")
    old = json.loads(rp.read_text())
    old.pop("format", None)
    old["doc_id"] = None
    rp.write_text(json.dumps(old))
    code, out = run("write", caps, "--from", docx(TMP / "caps2.docx", body=para("Version 1.1")))
    ok(code == 1 and "older kit-inplace" in out and "begin" in out, "write refuses a record from before 1.8.10", out)
    code, out = js("check", caps)
    ok(code == 3 and not out["fail"] and any("older kit-inplace" in w for w in out["warn"]),
       "check on a record from before 1.8.10 warns, without failing on what it couldn't read", out)
    ok(run("begin", caps)[0] == 0 and json.loads(rp.read_text()).get("format") == 2, "begin again renews the record")

    # nothing written outside the temp folder: the state lives where KIT_INPLACE_STATE says
    ok(any((TMP / "state").glob("*.json")) and not (TMP / "kit").exists(), "records only in KIT_INPLACE_STATE")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
