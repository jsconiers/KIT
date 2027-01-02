"""kit_libword: Markdown to a web page, and that page to a Word file: textutil on a Mac, else python-docx, else Word itself on Windows (1.9.13; moved
out of kit-library, word for word). The other way, Word to text, is kit_libtext's. Nothing here knows about the library.
"""
import html
import os
import re
import subprocess

import kit_mdtable


def md_to_html(md, title):
    """Markdown to simple HTML, enough for textutil to make a tidy Word file."""
    out, para, table = [], [], []
    state = {"list": None}

    def inline(s):
        s = html.escape(s, quote=False)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
        s = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<i>\1</i>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m[2].replace(chr(34), "&quot;")}">{m[1]}</a>', s)

    def end_para():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    def end_list():
        if state["list"]:
            out.append(f"</{state['list']}>")
            state["list"] = None

    def end_table():
        if not table:
            return
        rows = [kit_mdtable.cells(r) for r in table
                if not re.match(r"^\s*\|?[\s:|-]+\|?\s*$", r)]
        cells = []
        for i, r in enumerate(rows):
            tag = "th" if i == 0 else "td"
            cells.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in r) + "</tr>")
        out.append('<table border="1" cellpadding="4" cellspacing="0">' + "".join(cells) + "</table>")
        table.clear()

    for raw in md.splitlines():
        s = raw.rstrip()
        if table and not s.lstrip().startswith("|"):
            end_table()
        if not s.strip():
            end_para()
            end_list()
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            end_para()
            end_list()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            continue
        if re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", s):
            end_para()
            end_list()
            out.append("<hr>")
            continue
        m = re.match(r"^\s*([-*+]|\d+[.)])\s+(.*)$", s)
        if m:
            end_para()
            kind = "ol" if m.group(1)[0].isdigit() else "ul"
            if state["list"] != kind:
                end_list()
                out.append(f"<{kind}>")
                state["list"] = kind
            out.append(f"<li>{inline(m.group(2))}</li>")
            continue
        if s.lstrip().startswith(">"):
            end_para()
            end_list()
            out.append(f"<blockquote><i>{inline(s.lstrip().lstrip('>').strip())}</i></blockquote>")
            continue
        if s.lstrip().startswith("|"):
            end_para()
            end_list()
            table.append(s)
            continue
        end_list()
        para.append(s.strip())
    end_para()
    end_list()
    end_table()
    style = ("body{font-family:Georgia,serif;font-size:12pt;line-height:1.35}"
             "h1,h2,h3,h4{font-family:Helvetica,Arial,sans-serif}th{background:#eee}")
    return (f"<html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title><style>{style}</style></head>"
            f"<body>{''.join(out)}</body></html>")


TEXTUTIL = "/usr/bin/textutil"
# Word itself, over COM, saves an HTML page as a .docx (16 = wdFormatXMLDocument). The paths come in through
# the environment, so no quoting is needed; Word is always quit, and nothing is shown.
WORD_COM = ("$ErrorActionPreference = 'Stop'; $w = New-Object -ComObject Word.Application; $w.Visible = $false; "
            "$w.DisplayAlerts = 0; try { $d = $w.Documents.Open($env:KIT_DOCX_IN, $false, $true); "
            "$d.SaveAs2($env:KIT_DOCX_OUT, 16); $d.Close($false) } finally { $w.Quit() }")


def html_to_docx(page, dest):
    """md_to_html's page as a Word file, with python-docx (ImportError when it isn't installed)."""
    import docx  # noqa: F401  (python-docx)
    from docx.shared import Pt
    from html.parser import HTMLParser

    d = docx.Document()
    d.styles["Normal"].font.name = "Georgia"
    d.styles["Normal"].font.size = Pt(12)

    def add_runs(par, runs):
        for text, fmt in runs:
            r = par.add_run(text)
            r.bold = "b" in fmt or None
            r.italic = "i" in fmt or None
            r.underline = "a" in fmt or None
            if "code" in fmt:
                r.font.name = "Consolas"

    class Page(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.runs, self.block, self.fmt, self.lists = None, None, [], []
            self.table = self.row = None
            self.title, self.where = "", None

        def start_block(self, kind):
            self.block, self.runs = kind, []

        def end_block(self):
            if self.runs is None:
                return
            kind, runs = self.block, self.runs
            self.block = self.runs = None
            if kind.startswith("h"):
                par = d.add_heading(level=int(kind[1]))
            elif kind == "li":
                par = d.add_paragraph(style="List Number" if self.lists and self.lists[-1] == "ol" else "List Bullet")
            elif kind == "blockquote":
                par = d.add_paragraph(style="Quote")
            else:
                par = d.add_paragraph()
            add_runs(par, runs)

        def handle_starttag(self, tag, attrs):
            if tag in ("title", "style"):
                self.where = tag
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote"):
                self.end_block()
                self.start_block(tag)
            elif tag in ("ul", "ol"):
                self.lists.append(tag)
            elif tag == "hr":
                d.add_paragraph("\u2014" * 3)
            elif tag == "table":
                self.table = []
            elif tag == "tr" and self.table is not None:
                self.row = []
                self.table.append(self.row)
            elif tag in ("td", "th") and self.row is not None:
                self.runs = []
                self.row.append((tag, self.runs))
            elif tag in ("b", "strong", "i", "em", "code", "a"):
                self.fmt.append({"strong": "b", "em": "i"}.get(tag, tag))

        def handle_endtag(self, tag):
            if tag in ("title", "style"):
                self.where = None
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote"):
                self.end_block()
            elif tag in ("ul", "ol") and self.lists:
                self.lists.pop()
            elif tag in ("td", "th"):
                self.runs = None
            elif tag == "tr":
                self.row = None
            elif tag == "table" and self.table is not None:
                rows, self.table = [r for r in self.table if r], None
                if rows:
                    t = d.add_table(rows=len(rows), cols=max(len(r) for r in rows))
                    t.style = "Table Grid"
                    for i, r in enumerate(rows):
                        for j, (kind, runs) in enumerate(r):
                            par = t.cell(i, j).paragraphs[0]
                            add_runs(par, [(x, f | ({"b"} if kind == "th" else set())) for x, f in runs])
            elif tag in ("b", "strong", "i", "em", "code", "a"):
                want = {"strong": "b", "em": "i"}.get(tag, tag)
                if want in self.fmt:
                    del self.fmt[len(self.fmt) - 1 - self.fmt[::-1].index(want)]

        def handle_data(self, data):
            if self.where == "title":
                self.title += data
            elif self.where is None and self.runs is not None and data:
                self.runs.append((data, set(self.fmt)))

    parser = Page()
    parser.feed(page)
    parser.close()
    parser.end_block()
    d.core_properties.title = parser.title.strip()
    tmp = dest.with_name(dest.name + ".part")
    d.save(str(tmp))
    tmp.replace(dest)


def md_to_docx(md, title, dest):
    """Markdown as a Word file at dest: textutil on macOS; elsewhere python-docx when it's installed, else Word
    itself over COM (Windows). (True, "") once the file is there, else (False, why not)."""
    page = md_to_html(md, title)
    why = []
    tmp = dest.with_name(".page.html")
    if os.path.exists(TEXTUTIL):
        try:
            tmp.write_text(page, encoding="utf-8")
            r = subprocess.run([TEXTUTIL, "-convert", "docx", "-output", str(dest), str(tmp)], capture_output=True,
                               timeout=120)
            if r.returncode == 0 and dest.exists():
                return True, ""
            why.append(f"textutil exit {r.returncode}")
        except (OSError, subprocess.SubprocessError) as e:
            why.append(f"textutil: {type(e).__name__}")
        finally:
            tmp.unlink(missing_ok=True)
    try:
        html_to_docx(page, dest)
        return True, ""
    except ImportError:
        why.append("python-docx isn't installed")
    except Exception as e:  # noqa: BLE001
        why.append(f"python-docx: {type(e).__name__}: {str(e)[:80]}")
    if os.name == "nt":
        try:
            tmp.write_text(page, encoding="utf-8")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WORD_COM],
                               env=dict(os.environ, KIT_DOCX_IN=str(tmp), KIT_DOCX_OUT=str(dest)),
                               capture_output=True, timeout=180)
            if r.returncode == 0 and dest.exists():
                return True, ""
            why.append("Word didn't save it (is desktop Word installed?)")
        except (OSError, subprocess.SubprocessError) as e:
            why.append(f"Word: {type(e).__name__}")
        finally:
            tmp.unlink(missing_ok=True)
    return False, "; ".join(why) or "no converter"
