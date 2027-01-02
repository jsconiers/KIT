"""kit_vendor_import: reading a vendor's answers out of the file they sent back (out of kit-vendors in 1.9.8): the tables in a workbook, a Word file, Markdown or CSV, the header row, and the question each row answers. Nothing is written here."""
import csv
import difflib
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

import kit_compliance as kc
from kit_vendor_base import die, norm_qid, words


# ------------------------------------------------------------------ reading tables from files
def local(tag):
    return tag.rsplit("}", 1)[-1]


def safe_xml(data, what):
    if len(data) > 50 * 1024 * 1024:
        die(f"{what} is too large to read")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        die(f"{what} has a document type declaration, which an Office file never needs; not read")
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        die(f"{what} isn't valid XML: {e}")


def zip_part(z, name, what):
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > 50 * 1024 * 1024:
        die(f"{what}: {name} is too large to read")
    return safe_xml(z.read(name), f"{what} ({name})")


def col_index(ref):
    m = re.match(r"([A-Z]+)", ref or "")
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_tables(path):
    """Each worksheet's rows, as lists of cell text."""
    what = path.name
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        die(f"{what} isn't a readable XLSX file ({e})")
    with z:
        shared = []
        sst = zip_part(z, "xl/sharedStrings.xml", what)
        if sst is not None:
            for si in sst:
                if local(si.tag) != "si":
                    continue
                parts = []
                for child in si:
                    if local(child.tag) == "t":
                        parts.append(child.text or "")
                    elif local(child.tag) == "r":
                        parts += [t.text or "" for t in child if local(t.tag) == "t"]
                shared.append("".join(parts))
        wb = zip_part(z, "xl/workbook.xml", what)
        rels = zip_part(z, "xl/_rels/workbook.xml.rels", what)
        if wb is None:
            die(f"{what} has no workbook; is it an XLSX file?")
        targets = {}
        for r in (rels if rels is not None else []):
            targets[r.get("Id")] = r.get("Target") or ""
        sheets = []
        for el in wb.iter():
            if local(el.tag) == "sheet":
                rid = next((v for k, v in el.attrib.items() if local(k) == "id"), None)
                t = targets.get(rid, "")
                if t:
                    sheets.append(posixpath.normpath(posixpath.join("/xl", t)).lstrip("/"))
        tables = []
        for name in sheets:
            sheet = zip_part(z, name, what)
            if sheet is None:
                continue
            rows = []
            for row in sheet.iter():
                if local(row.tag) != "row":
                    continue
                cells = {}
                for c in row:
                    if local(c.tag) != "c":
                        continue
                    i = col_index(c.get("r"))
                    i = len(cells) if i is None else i
                    kind = c.get("t")
                    v = next((x.text or "" for x in c if local(x.tag) == "v"), "")
                    if kind == "s":
                        try:
                            text = shared[int(v)]
                        except (ValueError, IndexError):
                            text = ""
                    elif kind == "inlineStr":
                        text = "".join(t.text or "" for t in c.iter() if local(t.tag) == "t")
                    elif kind == "b":
                        text = "TRUE" if v == "1" else "FALSE"
                    else:
                        text = v
                        if re.fullmatch(r"-?\d+\.0", text):
                            text = text[:-2]
                    cells[i] = text
                if cells:
                    rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
            tables.append(rows)
        return tables


def docx_tables(path):
    what = path.name
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        die(f"{what} isn't a readable DOCX file ({e})")
    with z:
        doc = zip_part(z, "word/document.xml", what)
    if doc is None:
        die(f"{what} has no document body; is it a DOCX file?")
    tables = []
    for tbl in doc.iter():
        if local(tbl.tag) != "tbl":
            continue
        rows = []
        for tr in tbl:
            if local(tr.tag) != "tr":
                continue
            cells = []
            for tc in tr:
                if local(tc.tag) != "tc":
                    continue
                paras = []
                for p in tc.iter():
                    if local(p.tag) == "p":
                        paras.append("".join(t.text or "" for t in p.iter() if local(t.tag) == "t"))
                cells.append("\n".join(x for x in paras if x.strip()))
                span = 1
                for el in tc.iter():
                    if local(el.tag) == "gridSpan":
                        val = next((v for k, v in el.attrib.items() if local(k) == "val"), "1")
                        span = int(val) if val.isdigit() else 1
                        break
                cells += [""] * (span - 1)
            rows.append(cells)
        tables.append(rows)
    return tables


def md_tables(text):
    tables, cur, lines = [], None, text.splitlines()
    for i, ln in enumerate(lines):
        cs = kc.cells(ln)
        if cs is None:
            cur = None
            continue
        if kc.is_sep(cs):
            continue
        if cur is None:
            cur = []
            tables.append(cur)
        cur.append([c.replace("\\|", "|").replace("<br>", "\n").replace("<br/>", "\n") for c in cs])
    return tables


def csv_tables(path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if rows and len(rows[0]) <= 1 and dialect is not csv.excel:
        rows = list(csv.reader(io.StringIO(text)))
    return [rows]


def tables_in(path):
    if not path.is_file():
        die(f"no such file: {path}")
    ext = path.suffix.lower()
    if ext in (".csv", ".tsv", ".txt"):
        return csv_tables(path)
    if ext in (".xlsx", ".xlsm"):
        return xlsx_tables(path)
    if ext == ".docx":
        return docx_tables(path)
    if ext in (".md", ".markdown"):
        return md_tables(path.read_text(encoding="utf-8-sig", errors="replace"))
    die(f"can't read {path.name}: use CSV, XLSX, a Markdown table, or a DOCX table")


def head_norm(h):
    return " ".join(re.sub(r"[^a-z0-9#/]+", " ", (h or "").lower()).split())


COLS = {
    "id": re.compile(r"^(q(uestion)?\s*)?(id|ref|reference|no|number|#)$|^(req(uirement)?|item|q)\s*(id|no|#|ref)$"),
    "question": re.compile(r"question|requirement|criteri|description"),
    "answer": re.compile(r"answer|response|reply"),
    "compliance": re.compile(r"complian|comply|meets|supported|y\s*/\s*n|yes\s*/\s*no"),
    "comment": re.compile(r"comment|note|explanation|detail|remark"),
    "score": re.compile(r"^score|rating|points|^mark"),
}


def header_map(row, wanted):
    found = {}
    for i, h in enumerate(row):
        hn = head_norm(h)
        if not hn:
            continue
        for key in wanted:
            if key in found:
                continue
            if key == "question" and COLS["id"].match(hn):
                continue
            if COLS[key].search(hn):
                found[key] = i
                break
    # With no Answer or Response column, a "Description" column the question didn't take is the vendor's text
    # (Ref | Requirement | Compliance (Y/N) | Description). Next to a Response column it describes the question.
    if "comment" in wanted and "answer" not in found and "comment" not in found:
        for i, h in enumerate(row):
            if i not in found.values() and re.search(r"descri", head_norm(h)):
                found["comment"] = i
                break
    return found


def find_rows(tables, need_any, wanted):
    """The data rows of every table with a header that has an ID or a question column and one of
    need_any, as dicts of the wanted columns."""
    out = []
    for rows in tables:
        for hi, row in enumerate(rows[:30]):
            cols = header_map(row, wanted)
            if ("id" in cols or "question" in cols) and any(k in cols for k in need_any):
                for r in rows[hi + 1:]:
                    rec = {k: (r[i].strip() if i < len(r) else "") for k, i in cols.items()}
                    if any(rec.values()):
                        out.append(rec)
                break
    return out


def match_question(data, rec, taken):
    """(question, how) for one row: by ID, else by the question's text."""
    if rec.get("id"):
        want = norm_qid(rec["id"])
        for q in data["questions"]:
            if norm_qid(q["id"]) == want:
                return q, "id"
    text = " ".join(words(rec.get("question")))
    if not text:
        return None, None
    best, best_r = None, 0.0
    for q in data["questions"]:
        if q["id"] in taken:
            continue
        qt = " ".join(words(q["text"]))
        if qt == text:
            return q, "text"
        sm = difflib.SequenceMatcher(None, qt, text)
        if sm.quick_ratio() >= 0.8:
            r = sm.ratio()
            if r > best_r:
                best, best_r = q, r
    return (best, "text") if best_r >= 0.8 else (None, None)
