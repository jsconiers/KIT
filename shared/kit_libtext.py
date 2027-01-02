"""kit_libtext: reading the text out of a file, whatever made it (1.9.7). Moved out of kit-library, which was Kit's largest file and
is loaded by other commands for these functions alone: the pre-read, the rehearsal, the slides and the resume desks each need a
document's text and nothing else of the library.

  extract(path, ext)          (text, status) for anything but a PDF: plain text, Word, PowerPoint, Excel's words, OpenDocument, HTML,
                              EPUB, RTF and RTFD, a Scrivener project, and old Office files (through the Mac's textutil, or the runs
                              of readable text in them). Status: "ok", "no-text", "name-only" (a kind Kit catalogs by name), or
                              "error:WHY". NeedsApp when macOS won't let this program open the folder
  pdf_texts(paths, ...)       {path: (text, status)} for PDFs, through the kit-pdftext helper, in batches; a PDF that hangs is skipped
                              alone, and a scan can be read again with the Mac's text recognition ("ok-ocr")
  redact(text)                long numbers taken out (an SSN's shape, a card's, any run of nine digits or more): nothing that's
                              cataloged keeps one
  text_docx, text_pptx, text_xlsx, text_odf, text_html, text_epub, rtf_to_text, text_scriv, text_legacy, text_textutil, read_text
                              each kind by itself
  TEXT_EXTS ... DOC_EXTS      which endings are which; EXTRACT_EXTS are read, NAME_ONLY_EXTS are cataloged by name
  MAX_CHARS                   the most text kept from one file

kit-library keeps every one of these names, so a command that loads it finds them where they were. Standard library only.
"""
import codecs
import html
import json
import os
import pathlib
import re
import subprocess
import time
import zipfile

MACLIB = pathlib.Path(__file__).resolve().parent.parent / "platform" / "mac" / "library"
PDFTEXT = pathlib.Path(os.environ.get("KIT_PDFTEXT", MACLIB / "kit-pdftext"))
MAX_CHARS = 600_000
TEXT_EXTS = {".txt", ".text", ".md", ".markdown", ".csv", ".tsv", ".json"}
WORD_EXTS = {".docx", ".docm", ".dotx", ".dotm"}
PPTX_EXTS = {".pptx", ".pptm", ".ppsx", ".potx"}
ODF_EXTS = {".odt", ".ott", ".odp", ".ods"}
HTML_EXTS = {".html", ".htm", ".xhtml"}
TEXTUTIL_EXTS = {".doc", ".dot", ".webarchive", ".wordml"}
LEGACY_EXTS = {".ppt", ".pps", ".pot"}
NAME_ONLY_EXTS = {".pages", ".key", ".numbers", ".vellum", ".xls", ".xlsb", ".mobi", ".azw3"}
EXTRACT_EXTS = (TEXT_EXTS | WORD_EXTS | PPTX_EXTS | ODF_EXTS | HTML_EXTS | TEXTUTIL_EXTS | LEGACY_EXTS
                | {".rtf", ".pdf", ".epub", ".xlsx", ".xlsm", ".scriv", ".rtfd"})
DOC_EXTS = EXTRACT_EXTS | NAME_ONLY_EXTS
NUMBERS = [(re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[number]"),                    # SSN-shaped
           (re.compile(r"\b(?:\d{4}[ -]){2,4}\d{1,7}\b"), "[number]"),           # card-shaped groups
           (re.compile(r"\b\d{9,}\b"), "[number]")]                              # long digit runs


class NeedsApp(Exception):
    """A folder needs macOS permission this process doesn't have; KitLibrary.app has it."""


def redact(text):
    for rx, rep in NUMBERS:
        text = rx.sub(rep, text)
    return text


def xml_strip(x, breaks):
    """Text from Office/ODF XML: the closing tags in `breaks` end lines; every other tag goes."""
    for tag in breaks:
        x = x.replace(tag, "\n")
    x = re.sub(r"<[^>]+>", "", x)
    return html.unescape(x)


def text_docx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for part in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
            if part not in names:
                continue
            x = z.read(part).decode("utf-8", "replace")
            x = re.sub(r"<w:(delText|instrText)\b[^>]*>.*?</w:\1>", "", x, flags=re.S)
            x = re.sub(r"<w:tabs>.*?</w:tabs>", "", x, flags=re.S)
            x = re.sub(r"<w:tab\b[^>]*/>", "\t", x)
            x = re.sub(r"<w:(br|cr)\b[^>]*/>", "\n", x)
            out.append(xml_strip(x, ("</w:p>",)))
    return "\n".join(out)


def text_pptx(path):
    def num(n):
        m = re.search(r"(\d+)\.xml$", n)
        return int(m.group(1)) if m else 0
    out = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        slides = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=num)
        notes = sorted((n for n in names if re.match(r"ppt/notesSlides/notesSlide\d+\.xml$", n)), key=num)
        for n in slides + notes:
            x = re.sub(r"<a:br\b[^>]*/>", "\n", z.read(n).decode("utf-8", "replace"))
            out.append(xml_strip(x, ("</a:p>",)))
    return "\n".join(out)


def text_xlsx(path):
    """A workbook's words: its table of shared ones, as Excel saves them, and those kept in the cells themselves (1.10), as Kit writes its own."""
    out = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "xl/sharedStrings.xml" in names:
            out += re.findall(r"<t[^>]*>([^<]*)</t>", z.read("xl/sharedStrings.xml").decode("utf-8", "replace"))
        sheets = [n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)]
        for n in sorted(sheets, key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1))):
            for cell in re.findall(r"<is>(.*?)</is>", z.read(n).decode("utf-8", "replace"), re.S):
                out.append("".join(re.findall(r"<t(?: [^>]*)?>([^<]*)</t>", cell)))      # one cell, though its words may be in several runs
    return "\n".join(html.unescape(t) for t in out)


def text_odf(path):
    with zipfile.ZipFile(path) as z:
        x = z.read("content.xml").decode("utf-8", "replace")
    x = re.sub(r"<text:tab\b[^>]*/>", "\t", x)
    x = re.sub(r"<text:line-break\b[^>]*/>", "\n", x)
    return xml_strip(x, ("</text:p>", "</text:h>"))


def text_html(s):
    s = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", "", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr|blockquote)>", "\n", s)
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def text_epub(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for n in sorted(z.namelist()):
            if n.lower().endswith((".xhtml", ".html", ".htm")):
                out.append(text_html(z.read(n).decode("utf-8", "replace")))
    return "\n".join(out)


RTF_SKIP = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "headerl", "headerr",
            "headerf", "footerl", "footerr", "footerf", "fldinst", "themedata", "colorschememapping", "latentstyles",
            "datastore", "xmlnstbl", "listtable", "listoverridetable", "rsidtbl", "generator", "mmathPr", "filetbl",
            "revtbl", "userprops", "expandedcolortbl", "pgdsctbl", "bkmkstart", "bkmkend", "operator", "author"}
RTF_CHARS = {"par": "\n", "line": "\n", "sect": "\n", "page": "\n", "row": "\n", "cell": "\t", "tab": "\t",
             "emdash": "\u2014", "endash": "\u2013", "bullet": "\u2022", "lquote": "\u2018", "rquote": "\u2019",
             "ldblquote": "\u201c", "rdblquote": "\u201d", "emspace": " ", "enspace": " ", "qmspace": " "}
RTF_TOKEN = re.compile(r"\\([a-zA-Z]{1,32})(-?\d{1,10})? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")


def rtf_to_text(s):
    out, stack = [], []
    skip, uc, pending = False, 1, 0
    for m in RTF_TOKEN.finditer(s):
        word, arg, hexc, sym, brace, run = m.groups()
        if brace:
            pending = 0
            if brace == "{":
                stack.append((skip, uc))
            elif stack:
                skip, uc = stack.pop()
        elif sym:
            pending = 0
            if sym == "*":
                skip = True
            elif not skip:
                out.append({"~": "\u00a0", "_": "-", "-": ""}.get(sym, sym if sym in "{}\\" else ""))
        elif word:
            pending = 0
            if word in RTF_SKIP:
                skip = True
            elif skip:
                continue
            elif word == "uc":
                uc = int(arg or 1)
            elif word == "u":
                code = int(arg or 0)
                out.append(chr(code + 0x10000 if code < 0 else code))
                pending = uc
            elif word in RTF_CHARS:
                out.append(RTF_CHARS[word])
        elif hexc:
            if pending:
                pending -= 1
            elif not skip:
                out.append(bytes.fromhex(hexc).decode("cp1252", "replace"))
        elif run:
            if pending:
                drop = min(pending, len(run))
                run, pending = run[drop:], pending - drop
            if not skip:
                out.append(run)
    return "".join(out)


def text_scriv(path):
    """A Scrivener project: every document in it, in folder order."""
    parts = []
    data = pathlib.Path(path) / "Files" / "Data"
    files = sorted(data.glob("*/content.rtf")) if data.exists() else sorted(pathlib.Path(path).rglob("*.rtf"))
    total = 0
    for f in files:
        try:
            t = rtf_to_text(f.read_text(encoding="latin-1"))
        except OSError:
            continue
        parts.append(t)
        total += len(t)
        if total > MAX_CHARS:
            break
    return "\n\n".join(parts)


def text_legacy(path):
    """Old binary Office files (.ppt): the runs of readable text in them, roughly."""
    with open(path, "rb") as f:
        data = f.read(60_000_000)
    out = [m.group().decode("utf-16-le") for m in re.finditer(rb"(?:[\x20-\x7e\xa0-\xff]\x00){4,}", data)]
    out += [m.group().decode("latin-1") for m in re.finditer(rb"[\x20-\x7e]{16,}", data) if m.group().count(b" ") >= 2]
    seen, keep = set(), []
    for line in out:
        line = line.strip()
        letters = sum(ch.isalpha() or ch == " " for ch in line)
        if (line and line not in seen and re.search(r"[A-Za-z]{3}", line) and letters >= 0.8 * len(line)
                and not re.search(r"(Times New Roman|Arial|Calibri|Helvetica|Microsoft|Office Theme|_PID_|"
                                  r"Click to edit|Default Design)", line)):
            seen.add(line)
            keep.append(line)
    return "\n".join(keep)


def text_textutil(path):
    r = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(path)], capture_output=True,
                       timeout=90)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[:120] or f"textutil exit {r.returncode}")
    return r.stdout.decode("utf-8", "replace")


def read_text(path, limit=8_000_000):
    with open(path, "rb") as f:
        raw = f.read(limit)
    first = raw[:4096]
    half, low, high = len(first) // 2, first[1::2].count(0), first[::2].count(0)
    wide = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le" if low > half * .4 and high < half * .1 else "utf-16-be" if high > half * .4 and low < half * .1 else ""
    if wide and half:                                     # by its mark, or the empty half of each letter: any even number of bytes reads as it (1.10.2)
        return raw.decode(wide, "replace")
    try:
        return codecs.getincrementaldecoder("utf-8")().decode(raw, len(raw) < limit)      # one cut at the limit may end inside a letter
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def extract(path, ext):
    """(text, status) for anything but PDFs, which go through pdf_texts in batches."""
    try:
        if ext in TEXT_EXTS:
            t = read_text(path)
        elif ext in WORD_EXTS:
            t = text_docx(path)
        elif ext in PPTX_EXTS:
            t = text_pptx(path)
        elif ext in (".xlsx", ".xlsm"):
            t = text_xlsx(path)
        elif ext in ODF_EXTS:
            t = text_odf(path)
        elif ext in HTML_EXTS:
            t = text_html(read_text(path))
        elif ext == ".epub":
            t = text_epub(path)
        elif ext == ".rtf":
            t = rtf_to_text(read_text(path))
        elif ext == ".rtfd":
            inner = pathlib.Path(path) / "TXT.rtf"
            t = rtf_to_text(read_text(inner)) if inner.exists() else ""
        elif ext == ".scriv":
            t = text_scriv(path)
        elif ext in TEXTUTIL_EXTS:
            try:
                t = text_textutil(path)
            except (RuntimeError, subprocess.SubprocessError, OSError):
                t = text_legacy(path)
        elif ext in LEGACY_EXTS:
            t = text_legacy(path)
        else:
            return "", "name-only"
    except (zipfile.BadZipFile, KeyError) as e:
        return "", f"error:unreadable ({type(e).__name__})"
    except PermissionError:
        raise NeedsApp(str(path))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        return "", f"error:{type(e).__name__}"
    t = t.replace("\r\n", "\n").replace("\r", "\n")       # a file written on Windows ends its lines \r\n: read as the same lines everywhere
    t = re.sub(r"[ \t\u00a0]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return redact(t[:MAX_CHARS]), ("ok" if t.strip() else "no-text")


def pdf_texts(paths, batch=10, ocr=None, deadline=None):
    """{path: (text, status)} for PDFs, through kit-pdftext; a PDF that hangs is skipped alone. With
    ocr={"max_pages": N}, a PDF with no text layer (a scan) is read again with the Mac's text
    recognition, one at a time: status "ok-ocr", or "no-text-ocr" when even that finds nothing. Past the
    deadline the scans are left as "no-text", for the next run."""
    if not paths:
        return {}
    if not PDFTEXT.exists():
        return {p: ("", "error:no-pdf-helper") for p in paths}
    results = {p: ("", "error:a line break in its name") for p in paths if "\n" in p or "\r" in p}      # the helper takes one name a line
    paths = [p for p in paths if p not in results]

    def run(group, timeout, extra=()):
        try:
            r = subprocess.run([str(PDFTEXT), "--max-chars", str(MAX_CHARS), *extra], input="\n".join(group) + "\n",
                               capture_output=True, text=True, timeout=timeout)
            stdout = r.stdout
        except subprocess.TimeoutExpired as e:
            stdout = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        for line in stdout.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            p = row.get("path")
            if p in group:
                if row.get("error"):
                    results[p] = ("", f"error:{row['error']}")
                else:
                    t = re.sub(r"\n{3,}", "\n\n", row.get("text", "")).strip()
                    status = "ok" if t else "no-text"
                    if extra:
                        status = "ok-ocr" if t else "no-text-ocr"
                    results[p] = (redact(t[:MAX_CHARS]), status)

    for i in range(0, len(paths), batch):
        group = paths[i:i + batch]
        run(group, 60 + 20 * len(group))
        for p in group:
            if p not in results:
                run([p], 120)
            if p not in results:
                results[p] = ("", "error:timeout")
    if ocr and ocr.get("pdf", True):
        pages = int(ocr.get("max_pages", 60))
        for p in [p for p, (_, s) in results.items() if s == "no-text"]:
            if deadline and time.time() > deadline:
                break
            del results[p]
            run([p], 90 + 5 * pages, ("--ocr", "--ocr-max-pages", str(pages)))
            results.setdefault(p, ("", "no-text"))
    return results
