"""kit_rowsin: a file, or text pasted in, as rows of cells (1.10.2), for the commands that read somebody else's list: a poll, an invoice and its
delivery notes, a folder of service reports.

  rows(path)          [[cell, ...], ...] from a .csv, .tsv, .txt, .md, .xlsx, .docx, or .pdf file, or "-" for what's pasted on standard
                      input. A line that isn't in a table is a row of one cell. Blank lines are left out. desk.Fail, with why, when it
                      can't be read
  cut(text)           the same for text: cut at its tabs, its | marks, its commas when it's a comma-separated list, or else wherever
                      two or more spaces stand together. A row cut at its spaces is a Spaced: an empty box leaves nothing behind in
                      it, so when it's shorter than its heading nobody can say which box was empty
  days(text)          every date with its year in a text, in order: 2027-01-14, 1/14/2027, 14-Jan-2027, January 14, 2027
  number(cell)        a plain number in a cell ("4", "1,200.50", "$35"), or None

It reads, and keeps nothing. Standard library only.
"""
import csv
import io
import pathlib
import re
import sys

import kit_day
import kit_desk as desk

KINDS = (".csv", ".tsv", ".txt", ".md", ".xlsx", ".docx", ".pdf")
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DAY = re.compile(rf"(?i)(?<![\w/-])(?:\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}}|\d{{1,2}}/\d{{1,2}}/(?:\d{{4}}|\d{{2}})|\d{{1,2}}(?:st|nd|rd|th)?[- ]{MON}[-, ]+\d{{4}}|{MON} \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}})(?![\w/])")
RULE = re.compile(r"^[\s|:+=_-]*$")


class Spaced(list):
    pass


def _flat(cells):
    return [" ".join(str(c or "").split()) for c in cells]


def cut(text):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if sum("\t" in ln for ln in lines) * 2 >= len(lines) > 0:
        return [_flat(ln.split("\t")) for ln in lines]
    wide = [r for r in csv.reader(io.StringIO("\n".join(lines))) if r]
    if len(wide) > 1 and len(wide[0]) > 1 and sum(len(r) == len(wide[0]) for r in wide) * 10 >= 9 * len(wide):
        return [_flat(r) for r in wide]
    out = []
    for ln in lines:
        if "|" in ln:
            if not RULE.match(ln):
                out.append(_flat(ln.strip().strip("|").split("|")))
        else:
            out.append(Spaced(_flat(re.split(r"\t|\s{2,}", ln.strip()))))
    return out


def rows(path):
    if str(path) == "-":
        got = cut(sys.stdin.read())
    else:
        p = pathlib.Path(path).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {path}")
        kind = p.suffix.lower()
        if kind not in KINDS:
            raise desk.Fail(f"{p.name}: Kit reads {', '.join(KINDS[:-1])}, or {KINDS[-1]} here")
        try:
            if kind == ".xlsx":
                import kit_vendor_import
                got = [_flat(r) for t in kit_vendor_import.xlsx_tables(p) for r in t]
            elif kind == ".docx":
                import kit_doctext
                got = [_flat(b.cells) if b.cells else [" ".join(b.text.split())] for b in kit_doctext.blocks(p)]
            elif kind == ".pdf":
                import kit_housebills
                got = cut("\n".join(kit_housebills.pdf_lines(p)))
            else:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
                first = text.partition("\n")[0]
                by = "\t" if kind == ".tsv" else ";" if first.count(";") > first.count(",") else ","
                got = [_flat(r) for r in csv.reader(io.StringIO(text), delimiter=by)] if kind in (".csv", ".tsv") else cut(text)
        except SystemExit as e:                              # the workbook reader ends its own command with its message
            raise desk.Fail(str(e).partition(": ")[2] or str(e)) from None
        except (OSError, ValueError, RuntimeError) as e:
            raise desk.Fail(f"can't read {p.name}: {str(e)[:160]}") from None
    return [r for r in got if any(r)]


def number(cell):
    m = re.fullmatch(r"\$?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)", str(cell or "").strip())
    return float(m.group(1).replace(",", "")) if m else None


def days(text):
    return [d for d in (kit_day.whole(m.group(0)) for m in DAY.finditer(text or "")) if d]
