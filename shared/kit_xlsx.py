"""kit_xlsx: write a small .xlsx workbook, and read one's rows, with the standard library only (no openpyxl, no Excel needed).

  kit_xlsx.write(path, [Sheet("Matrix", header, rows, widths=[...], flag_col=6), ...], title="...")
  kit_xlsx.read(path, usual) [(sheet name, [(row number, [each cell's words])])] (1.10.2). A date is given as 04-Jan-2027: a workbook keeps it as a
                          count of days, and only the cell's format says it's a date. A formula nobody has worked out yet reads NOT_WORKED_OUT

Each sheet gets a bold, shaded header row that stays put when you scroll (a frozen pane), a filter on every
column, wrapped text, and the column widths given (in characters; otherwise worked out from the text). A row
whose flag_col cell isn't empty or "none" is shaded light red, so gaps stand out. Cells are text or numbers,
written inline (no shared-strings table); characters XML can't hold are dropped. The file opens in Excel,
Numbers, LibreOffice, and Google Sheets.
"""
import datetime as dt
import os
import re
import zipfile
from xml.sax.saxutils import escape

BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
MAX_CELL = 32000                     # Excel's limit is 32,767 characters per cell
NOT_WORKED_OUT = "(a formula with no answer saved)"
DATE_FORMATS = {14, 15, 16, 17, 22, *range(27, 37), *range(50, 59)}      # Excel's own, by number; the ones from 18 to 21 and 45 to 47 are times alone


class Sheet:
    def __init__(self, name, header, rows, widths=None, flag_col=None):
        self.name = re.sub(r"[\[\]:*?/\\]", "-", name)[:31] or "Sheet"
        self.header = list(header)
        self.rows = [list(r) for r in rows]
        self.widths = widths
        self.flag_col = flag_col


def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref, v, style):
    if isinstance(v, bool):
        v = "yes" if v else "no"
    if isinstance(v, (int, float)):
        return f'<c r="{ref}" s="{style}"><v>{v}</v></c>'
    text = BAD_XML.sub("", "" if v is None else str(v))[:MAX_CELL]
    return (f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>')


def _widths(sheet):
    if sheet.widths:
        return sheet.widths
    out = []
    for i, h in enumerate(sheet.header):
        longest = max([len(str(h))] + [len(str(r[i])) if i < len(r) and r[i] is not None else 0 for r in sheet.rows])
        out.append(max(8, min(60, longest + 2)))
    return out


def _sheet_xml(sheet):
    n = len(sheet.header)
    last = col_name(max(n, 1) - 1)
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(_widths(sheet)))
    rows = ['<row r="1">' + "".join(_cell(f"{col_name(i)}1", h, 1) for i, h in enumerate(sheet.header)) + "</row>"]
    for r_i, row in enumerate(sheet.rows, start=2):
        row = row + [""] * (n - len(row))
        flagged = (sheet.flag_col is not None and str(row[sheet.flag_col] or "").strip().lower() not in ("", "none"))
        style = 3 if flagged else 2
        rows.append(f'<row r="{r_i}">' + "".join(_cell(f"{col_name(i)}{r_i}", v, style) for i, v in enumerate(row))
                    + "</row>")
    ref = f"A1:{last}{len(sheet.rows) + 1}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<dimension ref="{ref}"/>'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
            'state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
            f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>'
            + (f'<autoFilter ref="{ref}"/>' if sheet.rows else "")
            + '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
            '<pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
          '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
          '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFDCE6F0"/><bgColor indexed="64"/></patternFill></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFFBE3E4"/><bgColor indexed="64"/></patternFill></fill>'
          '</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">'
          '<alignment vertical="top" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
          '<alignment vertical="top" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1" applyAlignment="1">'
          '<alignment vertical="top" wrapText="1"/></xf></cellXfs>'
          '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def _filters(names, sheets):
    """The hidden names Excel keeps for each sheet's filter range."""
    items = "".join(
        f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
        f"'{escape(n.replace(chr(39), chr(39) * 2))}'!$A$1:${col_name(len(s.header) - 1)}${len(s.rows) + 1}</definedName>"
        for i, (n, s) in enumerate(zip(names, sheets)) if s.rows)
    return f"<definedNames>{items}</definedNames>" if items else ""


def write(path, sheets, title="", author="Kit"):
    """Write SHEETS (a list of Sheet) to PATH, replacing it atomically."""
    import pathlib
    path = pathlib.Path(path)
    names, seen = [], set()
    for s in sheets:                                       # sheet names must be unique, case-insensitively
        base, n = s.name, 2
        while s.name.lower() in seen:
            s.name = f"{base[:28]} {n}"
            n += 1
        seen.add(s.name.lower())
        names.append(s.name)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                    for i in range(1, len(sheets) + 1))
          + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{escape(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                    for i, n in enumerate(names, 1))
          + '</sheets>' + _filters(names, sheets) + '</workbook>')
    wbrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                        f'relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
              + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
              'relationships/styles" Target="styles.xml"/></Relationships>')
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{escape(title)}</dc:title><dc:creator>{escape(author)}</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<Application>Kit</Application></Properties>')
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/styles.xml", STYLES)
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app)
        for i, s in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(s))
    if os.name != "nt":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


# ---------------------------------------------------------------- reading one (1.10.2)
def _date_styles(raw):
    """The cell styles that show a date: {style number}."""
    import xml.etree.ElementTree as ET
    root, own, out = ET.fromstring(raw), {}, set()
    for el in root.iter():
        if el.tag.endswith("}numFmt"):
            code = re.sub(r'"[^"]*"|\\.|[_*].|\[[^\]]*\]', "", (el.get("formatCode") or "").split(";")[0]).lower()
            own[el.get("numFmtId")] = bool(re.search(r"[dy]", code)) and "general" not in code
    xfs = next((el for el in root.iter() if el.tag.endswith("}cellXfs")), None)
    for i, xf in enumerate(xfs if xfs is not None else []):
        n = xf.get("numFmtId") or "0"
        if own.get(n, n.isdigit() and int(n) in DATE_FORMATS):
            out.add(i)
    return out


def _day(v, from_1904):
    """A count of days as 04-Jan-2027, or None when it isn't one. Excel's first calendar counts a 29-Feb-1900 that never was."""
    try:
        n = int(float(v))
        if n < 1 and not from_1904:
            return None
        d = (dt.date(1904, 1, 1) if from_1904 else dt.date(1899, 12, 30 if n > 60 else 31)) + dt.timedelta(days=n)
    except (ValueError, OverflowError):
        return None
    return _said(d)


def _said(d):
    return f"{d.day:02d}-{'JanFebMarAprMayJunJulAugSepOctNovDec'[d.month * 3 - 3:d.month * 3]}-{d.year}"


def _col(ref):
    n = 0
    for c in re.match(r"[A-Z]*", ref or "").group():
        n = n * 26 + ord(c) - 64
    return n - 1 if n else None


def read(path, usual=bytes):
    """Every sheet's rows that hold anything, in the workbook's order, hidden sheets too. A file that isn't a whole workbook raises what
    zipfile and ElementTree raise; kit_doctext.blocks says it in words. USUAL is its reading of a "Strict Open XML" part, given here so that neither needs the other."""
    import posixpath
    import xml.etree.ElementTree as ET
    out = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())

        def part(name):
            return ET.fromstring(usual(z.read(name)))

        def words(el):                                       # not the reading aid Japanese names carry, which is beside the name
            aside = {t for ph in el.iter() if ph.tag.endswith("}rPh") for t in ph.iter()}
            return "".join(t.text or "" for t in el.iter() if t.tag.endswith("}t") and t not in aside)
        shared = [words(si) for si in part("xl/sharedStrings.xml") if si.tag.endswith("}si")] if "xl/sharedStrings.xml" in names else []
        dated = _date_styles(usual(z.read("xl/styles.xml"))) if "xl/styles.xml" in names else set()
        book = part("xl/workbook.xml")
        pr = next((el for el in book.iter() if el.tag.endswith("}workbookPr")), None)
        from_1904 = pr is not None and pr.get("date1904") in ("1", "true")
        where = {r.get("Id"): r.get("Target") or "" for r in part("xl/_rels/workbook.xml.rels")}
        for sh in (el for el in book.iter() if el.tag.endswith("}sheet")):
            target = where.get(next((v for k, v in sh.attrib.items() if k.endswith("}id")), None), "")
            name = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            if name not in names or "worksheets/" not in name:       # a chart kept as a sheet has no rows
                continue
            rows, at = [], 0
            for row in (el for el in part(name).iter() if el.tag.endswith("}row")):
                at = int(row.get("r")) if (row.get("r") or "").isdigit() else at + 1
                cells = {}
                for c in (el for el in row if el.tag.endswith("}c")):
                    i = _col(c.get("r"))
                    i = max(cells, default=-1) + 1 if i is None else i
                    kind, v = c.get("t"), next((x.text or "" for x in c if x.tag.endswith("}v")), "")
                    if kind == "s":
                        text = shared[int(v)] if v.isdigit() and int(v) < len(shared) else ""
                    elif kind == "inlineStr":
                        text = words(c)
                    elif kind == "b":
                        text = "TRUE" if v == "1" else "FALSE"
                    elif kind == "d":
                        try:
                            text = _said(dt.date.fromisoformat(v[:10]))
                        except ValueError:
                            text = v
                    else:
                        style = c.get("s") or "0"
                        text = kind is None and style.isdigit() and int(style) in dated and _day(v, from_1904) or re.sub(r"(?<=\d)\.0+$", "", v)
                    if not v and not text and any(x.tag.endswith("}f") for x in c):
                        text = NOT_WORKED_OUT
                    if text.strip():
                        cells[i] = " ".join(text.split())
                if cells:
                    rows.append((at, [cells.get(i, "") for i in range(max(cells) + 1)]))
            out.append((sh.get("name") or name, rows))
    return out
