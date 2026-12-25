"""kit_radar: shared helpers for the future tech planner's tools (kit-lifecycle, kit-roadmap).

Finds the library root and the radar folder from Kit's setup files, and reads the markdown tables
the planner keeps (RADAR.md, tech-debt.md, poc/INDEX.md). Read-only; nothing here reaches outside
this computer.
"""
import os
import pathlib
import re
import kit_day
import kit_mdtable

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
CONTEXT = KIT / "memory/context"


def expand(p):
    return pathlib.Path(os.path.expanduser(p.strip().strip("`")))


def library_root():
    """The library root that memory/context/library.md names, or None."""
    f = CONTEXT / "library.md"
    if not f.exists():
        return None
    m = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`", f.read_text(errors="ignore", encoding="utf-8"))
    return expand(m.group(1)) if m else None


def radar_dir(root):
    """The radar folder: future-tech.md's Folder line if it names another place, else radar/."""
    f = CONTEXT / "future-tech.md"
    if f.exists():
        m = re.search(r"\*\*Folder:\*\*\s*`([^`]+)`", f.read_text(errors="ignore", encoding="utf-8"))
        if m and m.group(1).strip("/") and not m.group(1).startswith("radar"):
            p = expand(m.group(1))
            return p if p.is_absolute() else root / p
    return root / "radar"


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def tables(text):
    """Every markdown table in text, as (header names lower-cased, list of row dicts)."""
    return [(t.names, t.dicts()) for t in kit_mdtable.tables(text)]


def pick(row, *names):
    """The first non-empty cell whose header contains one of names."""
    for n in names:
        for k, v in row.items():
            if n in k and v and not v.startswith("<"):
                return v
    return ""


def rows_with(text, *needed):
    """Rows of every table whose header has a column containing each name in needed."""
    out = []
    for head, rows in tables(text):
        if all(any(n in h for h in head) for n in needed):
            out.extend(r for r in rows if any(v and not v.startswith("<") for v in r.values()))
    return out


DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%Y/%m/%d", "%Y-%m")


def parse_date(s):
    m = re.fullmatch(r"(\d{4})-(\d{2})", (s or "").strip())
    return kit_day.whole(s if not m else s.strip() + "-01")


def fmt(d):
    return d.strftime("%d-%b-%Y") if d else ""
