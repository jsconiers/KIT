#!/usr/bin/env python3
"""Tests for kit-spcheck and kit-inplace's same-item check (1.8.32): the sync client's item ID decides when there is
one (a file replaced on disk as it syncs is still the same item; a new item ID is a different one), then the IDs
SharePoint keeps inside the file, then the file ID; a conflict or a newer version in the cloud stops begin and
write. A stand-in for the sync client (fileproviderctl's output, and the Windows query's JSON); throwaway files.

  python3 tests/test_spcheck.py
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
SPCHECK = REPO / "shared/bin/kit-spcheck"
INPLACE = REPO / "shared/bin/kit-inplace"
sys.path.insert(0, str(REPO / "shared"))
import kit_spid  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-spcheck-"))
LIB = T / "Library"
LIB.mkdir()
FAKE = T / "fake-fpctl.py"
IDS = T / "ids"
IDS.mkdir()
# The stand-in: prints what `fileproviderctl evaluate PATH` prints, from ids/<name>.json, or "No item".
FAKE.write_text('''import json, pathlib, sys
p = pathlib.Path(sys.argv[-1]); f = pathlib.Path(sys.argv[1]) / (p.name + ".json")
if not f.exists():
    print("No item for URL file://" + str(p)); sys.exit(0)
d = json.loads(f.read_text())
print("Evaluating actions against {\\n    fileproviderItems =     (\\n                {")
print("            capabilities = 805306495;")
print('            displayName = "%s";' % p.name)
print("            hasUnresolvedConflicts = %d;" % d.get("conflict", 0))
print("            isMostRecentVersionDownloaded = %d;" % d.get("latest", 1))
print("            isUploaded = %d;" % d.get("uploaded", 1))
print("            isUploading = 0;")
print("            itemIdentifier = %s;" % d["id"])
print("            parentItemIdentifier = n423;")
print("            versionIdentifier = {length = 36, bytes = 0x0a043231 32331215 };")
print("        }\\n    );\\n}")
''')
SYNC = f"{sys.executable} {FAKE} {IDS}"
ENV = dict(os.environ, KIT_DIR=str(T / "kit"), KIT_INPLACE_STATE=str(T / "inplace"), KIT_SPCHECK_STATE=str(T / "sp"),
           KIT_SPID_SYNC_CMD=SYNC)


def sync_id(name, ident, **flags):
    (IDS / (name + ".json")).write_text(json.dumps(dict({"id": ident}, **flags)))


def docx(path, version="1.0", doc_id="DOC-42-7", guid="{6F1D0000-0000-4000-8000-00000000000A}", extra=""):
    ns = "0a1b2c3d-0000-4000-8000-000000000001"
    cx = ('<p:properties xmlns:p="http://schemas.microsoft.com/office/2006/metadata/properties"><documentManagement>'
          + (f'<_dlc_DocId xmlns="{ns}">{doc_id}</_dlc_DocId>' if doc_id else "")
          + (f'<_dlc_DocIdItemGuid xmlns="{ns}">{guid}</_dlc_DocIdItemGuid>' if guid else "")
          + '</documentManagement></p:properties>')
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(str(path), "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("customXml/item1.xml", cx)
        z.writestr("word/document.xml", f'<w:document {w}><w:body><w:p><w:r><w:t>Version {version}</w:t></w:r></w:p>'
                                        f'<w:p><w:r><w:t>{extra}</w:t></w:r></w:p></w:body></w:document>')
    return path


def run(tool, *args, env=None):
    r = subprocess.run([sys.executable, str(tool)] + [str(a) for a in args], capture_output=True, text=True,
                       env=env or ENV, timeout=120)
    return r.returncode, r.stdout + r.stderr


def replace_on_disk(path):
    """What a sync client does: the same bytes, a new file on disk (a new file ID)."""
    tmp = path.with_name(path.name + ".sync-tmp")
    shutil.copyfile(path, tmp)
    os.replace(tmp, path)


try:
    # ---- parsing ----
    s = kit_spid.parse_sync('itemIdentifier = "01ABCDEF!123";\n hasUnresolvedConflicts = 0;\n isMostRecentVersionDownloaded = 0;')
    ok(s and s["id"] == "01ABCDEF!123" and s["latest"] is False and s["conflict"] is False,
       "fileproviderctl's output: a quoted item ID and the state flags", s)
    ok(kit_spid.parse_sync("No item for URL file:///x") is None, "'No item' means not synced")
    w = kit_spid.parse_sync(json.dumps({"System.StorageProviderFileIdentifier": "AQMk-x", "System.StorageProviderId":
                                        "OneDrive!S-1-5", "System.StorageProviderFileRemoteUri": "https://e.invalid/d"}))
    ok(w and w["id"] == "AQMk-x" and w["provider"].startswith("OneDrive"), "the Windows query's JSON", w)
    ok(kit_spid.parse_sync("{}") is None, "an empty Windows answer names no item")
    ids = kit_spid.file_ids(docx(T / "ids.docx"))
    ok(ids == {"doc_id": "DOC-42-7", "item_guid": "6f1d0000-0000-4000-8000-00000000000a"},
       "the Document ID and item GUID inside the file (GUID braces and case normalised)", ids)

    # ---- kit-spcheck: show, before/after ----
    d = docx(LIB / "Design.docx")
    sync_id("Design.docx", "f481")
    code, out = run(SPCHECK, d)
    ok(code == 0 and "sync item ID: f481" in out and "Document ID DOC-42-7" in out and "ready for a write" in out,
       "kit-spcheck FILE shows the sync item ID and the IDs inside, and says it's ready", out)
    sync_id("Design.docx", "f481", conflict=1)
    code, out = run(SPCHECK, d)
    ok(code == 3 and "unresolved conflict" in out, "an unresolved conflict: not ready (exit 3)", out)
    sync_id("Design.docx", "f481", latest=0)
    code, out = run(SPCHECK, d, "--json")
    ok(code == 3 and "newer version is in the cloud" in json.loads(out)["issues"][0], "a newer version in the cloud: not ready", out)
    sync_id("Design.docx", "f481")
    code, out = run(SPCHECK, "before", d)
    ok(code == 0 and "recorded Design.docx" in out, "before records it", out)
    replace_on_disk(d)
    code, out = run(SPCHECK, "after", d)
    ok(code == 0 and "the same item, by the sync client's item ID" in out and "file ID changed" in out,
       "replaced on disk by the sync client: the same item, the new file ID only noted", out)
    sync_id("Design.docx", "f999")
    code, out = run(SPCHECK, "after", d)
    ok(code == 1 and "NOT the same item" in out and "was f481, now f999" in out, "a new item ID: a different item", out)

    env_off = dict(ENV, KIT_SPID_SYNC_CMD="off")
    d2 = docx(LIB / "Plain.docx")
    run(SPCHECK, "before", d2, env=env_off)
    code, out = run(SPCHECK, "after", d2, env=env_off)
    ok(code == 0 and "by the file ID" in out, "no sync client, file untouched: the same file", out)
    replace_on_disk(d2)
    code, out = run(SPCHECK, "after", d2, env=env_off)
    ok(code == 3 and "can't tell" in out and "version history" in out,
       "no sync client, new file ID, same IDs inside: can't tell (exit 3)", out)
    docx(LIB / "Plain.docx", guid="{11111111-0000-4000-8000-000000000000}")
    code, out = run(SPCHECK, "after", d2, env=env_off)
    ok(code == 1 and "item GUID" in out, "a different item GUID inside: a different document", out)
    code, out = run(SPCHECK, "after", LIB / "nothing.docx")
    ok(code == 2, "no such file: exit 2", out)

    # ---- kit-inplace with a sync client ----
    doc = docx(LIB / "Spec.docx", version="1.0")
    sync_id("Spec.docx", "f500", latest=0)
    code, out = run(INPLACE, "begin", doc)
    ok(code == 1 and "newer version is in the cloud" in out, "begin refuses while a newer version is in the cloud", out)
    sync_id("Spec.docx", "f500")
    code, out = run(INPLACE, "begin", doc)
    ok(code == 0, "begin records the item", out)
    rec = json.loads(next((T / "inplace").glob("*.json")).read_text())
    ok(rec.get("sp", {}).get("sync", {}).get("id") == "f500" and rec["sp"]["file"]["doc_id"] == "DOC-42-7",
       "the record keeps the sync item ID and the IDs inside", rec.get("sp"))
    replace_on_disk(doc)
    scratch = docx(T / "scratch.docx", version="1.1", extra="Edited")
    code, out = run(INPLACE, "write", doc, "--from", scratch)
    ok(code == 0 and "the same synced item (item ID f500)" in out and "file ID changed" in out,
       "write goes ahead after the sync client replaced the file on disk (same item ID)", out)
    code, out = run(INPLACE, "check", doc)
    ok(code in (0, 3) and "same item as at begin" in out, "check: the same item", out)
    run(INPLACE, "begin", doc)
    sync_id("Spec.docx", "f501")
    code, out = run(INPLACE, "write", doc, "--from", scratch)
    ok(code == 1 and "isn't the same file" in out and "was f500, now f501" in out,
       "write refuses a different item (a new sync item ID)", out)
    run(INPLACE, "begin", doc)
    sync_id("Spec.docx", "f501", conflict=1)
    code, out = run(INPLACE, "write", doc, "--from", scratch)
    ok(code == 1 and "unresolved conflict" in out, "write refuses while the sync client has a conflict", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-spcheck tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
