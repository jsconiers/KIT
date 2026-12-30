"""kit_holds: is this under a legal hold? One answer for the files kit-retention moves and the records it takes out of a desk (1.9.3:
the second had a reader of its own, which knew only a hold on everything, and went on when the list couldn't be read).

  read(kit)                    {project: {...}}. No file is no holds; one that's there and can't be read raises Unreadable
  on_file(path, rel, holds)    the hold covering a file: its folder has the project's name, or its text the project's [tag], however
                               large the file is, and in a Word, PDF, or other document too (1.9.13). A document whose text can't be
                               read (a scan, a password, a file kind Kit has no reader for) is a Doubt: the reason it may be held
  on_record(record, holds)     the hold covering a record in a desk: the project's name anywhere in it, as a tag, a field, or a word

A doubt counts as a hold: what's kept can go another day. Standard library only.
"""
import json
import pathlib
import re
import shutil
import subprocess
import zipfile

FILES = ("legal-holds.json", "holds.json")
WHERE = "memory/context/legal-holds.json"                    # held (kit_ledger.hold) by whoever changes it, and while a sweep goes on
PACKED = (".zip", ".7z", ".rar", ".tar", ".tgz", ".gz", ".bz2", ".xz", ".msg", ".one")      # there may be documents inside, and Kit doesn't open them


class Unreadable(Exception):
    pass


class Doubt(str):
    """Why a file may be under a hold: it couldn't be looked into. It counts as one."""


def read(kit, names=FILES):
    out = {}
    for name in names:
        p = pathlib.Path(kit) / "memory" / "context" / name
        try:
            raw = p.read_bytes()
        except FileNotFoundError:
            continue
        except OSError as e:
            raise Unreadable(f"{p.name} can't be read ({e.strerror or type(e).__name__})") from None
        try:
            got = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(got, dict):
                raise ValueError
        except ValueError:
            raise Unreadable(f"{p.name} is damaged: it isn't a list of holds any more") from None
        out.update(got)
    return out


def on_file(path, rel, holds):
    if not holds:
        return None
    if "all" in holds:
        return "all"
    parts = set(pathlib.PurePosixPath(rel).parts[:-1])
    for project in holds:
        if project in parts:
            return project
    try:
        return _tagged(path, path.suffix.lower(), list(holds))
    except (OSError, ValueError, RuntimeError, ImportError, EOFError, KeyError, NotImplementedError, zipfile.BadZipFile, subprocess.SubprocessError):
        return Doubt("it couldn't be read, so whether it's tagged can't be told")


def _tag(text, names):
    joined = text.replace("\n", "")                          # a tag can run over the end of a line
    return next((p for p in names if f"[{p}]" in text or f"[{p}]" in joined), None)


def _in_bytes(path, names):
    """The first of NAMES whose [tag] is in a file as it stands, read a piece at a time so its size doesn't matter."""
    tags = [(f"[{p}]".encode(enc), p) for p in names for enc in ("utf-8", "utf-16-le", "utf-16-be")]
    keep, tail = max(len(t) for t, _p in tags), b""
    with open(path, "rb") as f:
        while True:
            piece = f.read(1 << 20)
            if not piece:
                return None
            tail += piece
            for t, p in tags:
                if t in tail:
                    return p
            tail = tail[-keep:]


def _in_parts(path, names):
    """The same for a document that's a zip of pages (Word, PowerPoint, Excel, OpenDocument, EPUB): its headers, comments and notes too.
    A tag typed in two goes is in two pieces inside the file, so each part's marks are taken out first."""
    import kit_libtext
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.lower().endswith((".xml", ".xhtml", ".html", ".htm")):
                got = _tag(kit_libtext.xml_strip(z.read(n).decode("utf-8", "replace"), ("</w:p>", "</a:p>", "</text:p>", "</si>")), names)
                if got:
                    return got
    return None


def _pdf(path):
    """A PDF's whole text, or None when it has none, there's more than the reader gives, or there's nothing to read it with."""
    import kit_libtext
    text, status = kit_libtext.pdf_texts([str(path)])[str(path)]
    if status == "error:no-pdf-helper" and shutil.which("pdftotext"):
        r = subprocess.run([shutil.which("pdftotext"), str(path), "-"], capture_output=True, timeout=120)
        text, status = r.stdout.decode("utf-8", "replace"), "ok" if r.returncode == 0 else "error"
        return text if status == "ok" and text.strip() else None
    if len(text) >= kit_libtext.MAX_CHARS * 0.8:             # it stops there: what's past it hasn't been looked at, unless the tag was found
        return text + "\0"
    return text if status == "ok" else None


def _tagged(path, ext, names):
    import kit_libtext as lt
    if ext == ".pdf":
        text = _pdf(path)
        got = _tag(text or "", names)
        if got:
            return got
        if text is None:
            return Doubt("its text can't be read (a scan, a password, or no PDF reader here), so whether it's tagged can't be told")
        return Doubt("it's longer than Kit reads, so whether it's tagged can't be told") if text.endswith("\0") else None
    if ext in lt.WORD_EXTS | lt.PPTX_EXTS | lt.ODF_EXTS | {".xlsx", ".xlsm", ".epub"}:
        return _in_parts(path, names)
    if ext in (".rtf", ".wordml", ".webarchive"):
        return _in_bytes(path, names) or _tag(lt.rtf_to_text(path.read_text(encoding="latin-1")) if ext == ".rtf" else lt.text_textutil(path), names)
    if ext in (".doc", ".dot"):
        return _in_bytes(path, names) or _tag(lt.text_textutil(path), names)
    if ext in lt.LEGACY_EXTS | lt.NAME_ONLY_EXTS or ext in PACKED:      # only roughly readable, or not at all: a tag found counts, and none found says nothing
        return _in_bytes(path, names) or Doubt(f"Kit can't read all of a {ext} file, so whether it's tagged can't be told")
    return _in_bytes(path, names)


def on_record(record, holds):
    if "all" in holds:
        return "all"
    text = json.dumps(record, ensure_ascii=False)
    return next((p for p in holds if re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", text, re.I)), None)
