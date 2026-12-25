"""kit_mdtable: the one reader of Markdown tables (1.9.3). Thirteen functions each read them their own way, and most split a cell
in two at an escaped bar (\\|).

  cells(line, raw=False)     a row's cells, trimmed. A bar written \\| belongs to its cell, and is given back as |; RAW leaves it as
                             written, for a command that writes the row back
  is_rule(cells)             whether they're the line under a header (---, :--:)
  tables(text, strict=True)  [Table] in TEXT (or its lines), each with .head (as written), .names (lower case, one space, no *, _ or
                             backticks), .rows (cells, as many as the header has), .lines (each row's line number, from 1), .at
                             (the header's), .heading (the section it's under), and .dicts(). A table inside a ``` block isn't one.
                             STRICT wants the line under the header; without it a run of rows is a table whose first row is the header
  rows(text, **how)          every table's rows as {column name: cell}
  row(values)                a row to write: | a | b |, with a bar inside a cell escaped and line ends made spaces

Standard library only.
"""
import re

RULE = re.compile(r":?-+:?")


def cells(line, raw=False):
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    out = [c.strip() for c in re.split(r"(?<!\\)\|", s)]
    return out if raw else [c.replace("\\|", "|") for c in out]


def is_rule(cs):
    return bool(cs) and any(cs) and all(not c or RULE.fullmatch(c) for c in cs)


def name(cell):
    return " ".join(re.sub(r"[*_`]+(?=\S)|(?<=\S)[*_`]+", "", cell).split()).lower()


class Table:
    def __init__(self, head, at, heading):
        self.head, self.at, self.heading, self.names, self.rows, self.lines = head, at, heading, [name(c) for c in head], [], []

    def dicts(self):
        return [dict(zip(self.names, r)) for r in self.rows]


def tables(text, strict=True):
    lines = text.splitlines() if isinstance(text, str) else list(text)
    out, heading, fence, i = [], "", "", 0
    while i < len(lines):
        s = lines[i].strip()
        f = re.match(r"(```+|~~~+)", s)
        if f and (not fence or s.startswith(fence) and not s.strip(fence[0])):
            fence = "" if fence else f.group(1)
        elif not fence and s.startswith("#"):
            heading = s.lstrip("#").strip()
        elif not fence and s.startswith("|"):
            ruled = i + 1 < len(lines) and "-" in lines[i + 1] and lines[i + 1].strip().startswith("|") and is_rule(cells(lines[i + 1]))
            if ruled or not strict:
                t, i = Table(cells(s), i + 1, heading), i + 1
                while i < len(lines) and lines[i].strip().startswith("|"):
                    c = cells(lines[i])
                    if not is_rule(c):
                        t.rows.append((c + [""] * (len(t.head) - len(c)))[:max(len(t.head), 1)])
                        t.lines.append(i + 1)
                    i += 1
                out.append(t)
                continue
        i += 1
    return out


def rows(text, **how):
    return [d for t in tables(text, **how) for d in t.dicts()]


def row(values):
    return "| " + " | ".join(re.sub(r"(?<!\\)\|", r"\\|", " ".join(str(v).split())) for v in values) + " |"
