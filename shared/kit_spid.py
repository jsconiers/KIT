"""kit_spid: what makes a document the same SharePoint (or OneDrive, or other synced) item before and after a write,
for kit-spcheck and kit-inplace (1.8.32).

The operating system's file ID (inode and device, or the NTFS file index) is weak proof for a synced file: a sync
client can replace the file on disk as it syncs, so the file ID changes while it stays the same item; and a copy put
in its place keeps the same Document ID inside. So an identity has three parts, strongest first:

  sync   the sync client's own ID for the item, and its state: on macOS any File Provider (OneDrive, iCloud Drive,
         Dropbox and others; read with `fileproviderctl evaluate`): the item ID, whether it's uploaded, whether
         it has an unresolved conflict, and whether this Mac has its newest version; on Windows the cloud files
         properties (System.StorageProviderFileIdentifier and the provider's ID, through the shell)
  file   the IDs SharePoint keeps inside an Office file: the Document ID (_dlc_DocId, with its URL) and the list
         item's GUID (_dlc_DocIdItemGuid), from the library's columns in customXml or the custom properties
  os     the file ID, and the size

compare(before, after) says "same", "different", or "unknown" (can't tell), and by what:
  - both have a sync item ID: they decide (a different file ID beside them is the sync client's doing);
  - otherwise IDs inside the file that differ mean a different document;
  - otherwise the file ID decides, as kit-inplace always did; a changed file ID with the same IDs inside is
    "unknown": a copy put in its place and the sync client's replacement look the same from here.
ready(identity) says what stops a write now: an unresolved conflict, or a newer version not yet on this computer.

Only names, IDs, and flags are read. KIT_SPID_SYNC_CMD (tests) is a command run with the path as its last argument,
printing what fileproviderctl or the Windows query would; "off" turns the sync part off.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from xml.etree import ElementTree as ET

SP_PROPS = "{http://schemas.microsoft.com/office/2006/metadata/properties}properties"
FPCTL = "/usr/bin/fileproviderctl"
WIN_KEYS = ("System.StorageProviderFileIdentifier", "System.StorageProviderId", "System.StorageProviderFileRemoteUri")
TIMEOUT = 30


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _parse(raw):
    if not raw:
        return None
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        return None


def file_ids(path):
    """{"doc_id", "doc_url", "item_guid"} from an Office file's SharePoint columns (customXml) and custom
    properties; {} for anything else."""
    out = {}
    try:
        z = zipfile.ZipFile(str(path))
    except (zipfile.BadZipFile, OSError):
        return out
    with z:
        names = z.namelist()
        cols = {}
        for n in names:
            if not re.fullmatch(r"customXml/item\d+\.xml", n):
                continue
            root = _parse(z.read(n))
            if root is None or root.tag != SP_PROPS:
                continue
            for block in root:
                if _local(block.tag) == "documentManagement":
                    for c in block:
                        cols.setdefault(re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)),
                                               _local(c.tag)), c)
        props = {}
        if "docProps/custom.xml" in names:
            root = _parse(z.read("docProps/custom.xml"))
            for prop in (root if root is not None else []):
                if prop.get("name"):
                    props[prop.get("name")] = "".join(t for c in prop for t in c.itertext()).strip()
    if "_dlc_DocId" in cols:
        out["doc_id"] = "".join(cols["_dlc_DocId"].itertext()).strip()
    if "_dlc_DocIdItemGuid" in cols:
        out["item_guid"] = "".join(cols["_dlc_DocIdItemGuid"].itertext()).strip()
    if "_dlc_DocIdUrl" in cols:
        el = cols["_dlc_DocIdUrl"]
        u = next((x for x in el.iter() if _local(x.tag) == "Url"), None)
        out["doc_url"] = ((u.text if u is not None else "".join(el.itertext())) or "").strip()
    out.setdefault("doc_id", (props.get("_dlc_DocId") or "").strip())
    out.setdefault("item_guid", (props.get("_dlc_DocIdItemGuid") or "").strip())
    out.setdefault("doc_url", (props.get("_dlc_DocIdUrl") or "").split(",")[0].strip())
    out["item_guid"] = out["item_guid"].strip("{}").lower()
    return {k: v for k, v in out.items() if v}


def parse_sync(text):
    """The sync part from fileproviderctl's or the Windows query's output: {"id", "provider", "uri", "parent",
    "uploaded", "conflict", "latest", "version"}, or None when the output names no item."""
    text = (text or "").strip()
    if not text:
        return None
    if text.startswith("{"):
        try:
            d = json.loads(text)
        except ValueError:
            return None
        if not isinstance(d, dict) or not d.get(WIN_KEYS[0]):
            return None
        return {"id": str(d[WIN_KEYS[0]]), "provider": str(d.get(WIN_KEYS[1]) or ""), "uri": str(d.get(WIN_KEYS[2]) or "")}

    def field(name):
        m = re.search(r"(?m)^\s*" + name + r'\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;\n]*));', text)
        if not m:
            return None
        return (m.group(1) if m.group(1) is not None else m.group(2)).strip()

    ident = field("itemIdentifier")
    if not ident:
        return None
    out = {"id": ident, "parent": field("parentItemIdentifier") or ""}
    for key, name in (("uploaded", "isUploaded"), ("conflict", "hasUnresolvedConflicts"),
                      ("latest", "isMostRecentVersionDownloaded"), ("uploading", "isUploading")):
        v = field(name)
        if v in ("0", "1"):
            out[key] = v == "1"
    v = field("versionIdentifier")
    if v:
        out["version"] = re.sub(r"\s+", " ", v)[:120]
    return out


def _win_query(path):
    lit = "'" + str(path).replace("'", "''") + "'"
    keys = ",".join("'" + k + "'" for k in WIN_KEYS)
    script = ("$ErrorActionPreference='Stop'; $p=" + lit + "; $s=New-Object -ComObject Shell.Application; "
              "$i=$s.Namespace([IO.Path]::GetDirectoryName($p)).ParseName([IO.Path]::GetFileName($p)); $o=@{}; "
              "foreach($k in @(" + keys + ")){ try { $v=$i.ExtendedProperty($k); if($v -ne $null -and \"$v\" -ne '')"
              "{ $o[$k]=\"$v\" } } catch {} }; $o | ConvertTo-Json -Compress")
    exe = shutil.which("powershell") or shutil.which("pwsh")
    return [exe, "-NoProfile", "-NonInteractive", "-Command", script] if exe else None


def sync_identity(path):
    """The sync client's ID and state for the item, or None (not synced, the tool isn't there, or it says nothing)."""
    override = os.environ.get("KIT_SPID_SYNC_CMD")
    if override and override.lower() == "off":
        return None
    if override:
        cmd = shlex.split(override) + [str(path)]
    elif sys.platform == "darwin" and os.path.exists(FPCTL):
        cmd = [FPCTL, "evaluate", str(path)]
    elif os.name == "nt":
        cmd = _win_query(path)
    else:
        cmd = None
    if not cmd:
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_sync(r.stdout)


def os_identity(path):
    st = os.stat(str(path))
    return {"ino": st.st_ino, "dev": st.st_dev, "size": st.st_size}


def identity(path):
    """All three parts for PATH, and its real path."""
    return {"path": os.path.realpath(str(path)), "os": os_identity(path), "file": file_ids(path),
            "sync": sync_identity(path), "whole": zipfile.is_zipfile(str(path))}


def compare(before, after):
    """{"verdict": "same"|"different"|"unknown", "by": what decided, "detail": a sentence, "notes": [...]}."""
    notes = []
    b_os, a_os = before.get("os") or {}, after.get("os") or {}
    os_same = (b_os.get("ino"), b_os.get("dev")) == (a_os.get("ino"), a_os.get("dev"))
    bs, as_ = before.get("sync") or {}, after.get("sync") or {}
    if bs.get("id") and as_.get("id"):
        if bs["id"] == as_["id"]:
            if not os_same:
                notes.append("its file ID changed, which the sync client does when it replaces a file as it syncs")
            return {"verdict": "same", "by": "the sync client's item ID",
                    "detail": f"the same synced item (item ID {as_['id']})", "notes": notes}
        return {"verdict": "different", "by": "the sync client's item ID",
                "detail": f"a different synced item: its item ID was {bs['id']}, now {as_['id']} (deleted and "
                          "recreated, or another file put in its place)", "notes": notes}
    if bool(bs.get("id")) != bool(as_.get("id")):
        return {"verdict": "unknown", "by": "the sync client's item ID",
                "detail": "the sync client named the item " + ("before but not now" if bs.get("id") else
                                                               "now but not before") +
                          " (moved in or out of a synced folder, or the sync client isn't answering)", "notes": notes}
    bf, af = before.get("file") or {}, after.get("file") or {}
    for key, label in (("item_guid", "SharePoint item GUID"), ("doc_id", "Document ID")):
        if bf.get(key) and af.get(key) and bf[key] != af[key]:
            return {"verdict": "different", "by": label,
                    "detail": f"a different document: its {label} was {bf[key]}, now {af[key]}", "notes": notes}
        if bf.get(key) and not af.get(key) and after.get("whole") is False:      # half written, or still syncing: its IDs can't be looked for (1.10)
            return {"verdict": "unknown", "by": label,
                    "detail": f"it can't be opened as an Office file just now, so its {label} couldn't be looked for. Try again when it has finished saving or syncing", "notes": notes}
        if bf.get(key) and not af.get(key):
            return {"verdict": "different", "by": label,
                    "detail": f"its {label} ({bf[key]}) is gone from the file", "notes": notes}
    if os_same:
        inside = " and the same IDs inside" if (bf.get("item_guid") or bf.get("doc_id")) else ""
        return {"verdict": "same", "by": "the file ID", "detail": f"the same file (the same file ID{inside})",
                "notes": notes}
    if bf.get("item_guid") or bf.get("doc_id"):
        return {"verdict": "unknown", "by": "the file ID",
                "detail": "its file ID changed, but the IDs SharePoint keeps inside it are the same: a sync client "
                          "replacing it as it synced and a copy put in its place look alike from here (no sync "
                          "client names the item). Check the item's version history in SharePoint", "notes": notes}
    return {"verdict": "different", "by": "the file ID",
            "detail": "its file ID changed (renamed, replaced, or copied over), and nothing else identifies it",
            "notes": notes}


def ready(ident):
    """[(level, reason)] that stop or caution a write now, from the sync part's state."""
    s = (ident or {}).get("sync") or {}
    out = []
    if s.get("conflict"):
        out.append(("stop", "the sync client has an unresolved conflict for it: resolve that first"))
    if s.get("latest") is False:
        out.append(("stop", "a newer version is in the cloud than on this computer: let it sync first, then begin again"))
    if s.get("uploading") or s.get("uploaded") is False:
        out.append(("warn", "its last change hasn't finished uploading"))
    return out


def show(ident):
    """Lines describing an identity, for a person."""
    s, f, o = ident.get("sync") or {}, ident.get("file") or {}, ident.get("os") or {}
    lines = []
    if s:
        state = ", ".join(x for x in (
            "uploaded" if s.get("uploaded") else ("not yet uploaded" if s.get("uploaded") is False else ""),
            "a conflict" if s.get("conflict") else "",
            "newest version here" if s.get("latest") else ("newer version in the cloud" if s.get("latest") is False
                                                             else "")) if x)
        lines.append(f"sync item ID: {s['id']}" + (f" ({s['provider']})" if s.get("provider") else "")
                     + (f"; {state}" if state else ""))
    else:
        lines.append("sync item ID: none (not in a synced folder, or no sync client names it)")
    lines.append("SharePoint IDs in the file: " + ("; ".join(
        f"{label} {f[k]}" for k, label in (("doc_id", "Document ID"), ("item_guid", "item GUID")) if f.get(k))
        or "none"))
    lines.append(f"file ID: {o.get('ino')} on device {o.get('dev')}, {o.get('size')} bytes")
    return lines
