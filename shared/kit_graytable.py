"""kit_graytable: a table whose color is the only thing that tells its rows apart, found before it's printed in black and white (kit-tables gray;
1.10.1). It reads the file and changes nothing.

  cmd(argv)            gray FILE... [--json]
  grids(path)          [{"where", "rows": [[{"text", "fill", "ink", "strong"}]]}] from a .docx, .pptx, or .html
  check(rows)          [{"what", "groups": [{"color", "rows", "gray"}], "same_gray"}]: colors that say something no word, bold, or italic in the table says
  gray(color)          how light the color prints, 0 (black) to 100 (white)

A heading row, stripes that only alternate, and a color whose rows all carry a word of their own ("Late") aren't faults. What a color means, the file
doesn't say, so Kit names the rows that need a symbol and never what the symbol stands for.
"""
import html.parser
import json
import pathlib
import re
import sys
import zipfile

import kit_doctext as doc

NAMED = {"yellow": "FFFF00", "green": "00FF00", "cyan": "00FFFF", "magenta": "FF00FF", "blue": "0000FF", "red": "FF0000", "darkblue": "00008B", "darkcyan": "008B8B", "darkgreen": "006400",
         "darkmagenta": "800080", "darkred": "8B0000", "darkyellow": "808000", "darkgray": "A9A9A9", "lightgray": "D3D3D3", "gray": "808080", "black": "000000", "white": "FFFFFF",
         "orange": "FFA500", "pink": "FFC0CB", "lightgreen": "90EE90", "lightblue": "ADD8E6", "lightyellow": "FFFFE0", "gold": "FFD700", "purple": "800080"}
HUES = ((15, "red"), (45, "orange"), (70, "yellow"), (165, "green"), (195, "blue-green"), (255, "blue"), (290, "purple"), (340, "pink"), (361, "red"))
APART = 15                                   # closer than this, two grays look the same on paper
KINDS = (".docx", ".pptx", ".potx", ".html", ".htm")


def _hex(c):
    """A color as six letters and figures, or None for none, white, and "automatic"."""
    c = (c or "").strip().lower()
    c = NAMED.get(c, c.lstrip("#"))
    m = re.match(r"rgb\((\d+)[,\s]+(\d+)[,\s]+(\d+)\)", c)
    c = "%02X%02X%02X" % tuple(min(255, int(x)) for x in m.groups()) if m else "".join(x * 2 for x in c) if re.fullmatch(r"[0-9a-f]{3}", c) else c
    return c.upper() if re.fullmatch(r"[0-9a-fA-F]{6}", c) and c.upper() != "FFFFFF" else None


def _rgb(c):
    return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def gray(c):
    lin = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in (v / 255 for v in _rgb(c))]
    y = .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]
    return 116 * y ** (1 / 3) - 16 if y > .008856 else 903.3 * y


def hue(c):
    r, g, b = _rgb(c)
    top, low = max(r, g, b), min(r, g, b)
    if top - low < 20:
        return "black" if top < 60 else "gray"
    h = (60 * ((g - b) / (top - low)) if top == r else 120 + 60 * (b - r) / (top - low) if top == g else 240 + 60 * (r - g) / (top - low)) % 360
    return next(name for edge, name in HUES if h < edge)


def _on(el):
    return el is not None and (el.get(doc.W + "val") or "1").lower() not in ("0", "false", "off", "none")


def _word(path):
    W, out = doc.W, []
    with zipfile.ZipFile(path) as z:
        body, styles, head, n = doc._part(z, "word/document.xml").find(doc.W + "body"), doc._styles(z), "", {}
        for el in list(body) if body is not None else []:
            if el.tag == W + "p":
                text = doc._ptext(el)
                if text and doc._heading_level(doc._pstyle(el, styles), text) is not None:
                    head = text
            elif el.tag == W + "tbl":
                rows = []
                for tr in el.findall(W + "tr"):
                    look, row = tr.find(W + "trPr"), []
                    for tc in tr.findall(W + "tc"):
                        shd, inks, strong, lit = tc.find(f"{W}tcPr/{W}shd"), set(), [], set()
                        for r in tc.iter(W + "r"):
                            if not "".join(t.text or "" for t in r.iter(W + "t")).strip():
                                continue
                            rp = r.find(W + "rPr")
                            get = (lambda k: rp.find(W + k)) if rp is not None else (lambda k: None)
                            inks.add(_hex(get("color").get(W + "val")) if get("color") is not None else None)
                            if _on(get("highlight")):
                                lit.add(_hex(get("highlight").get(W + "val")))
                            strong.append((_on(get("b")), _on(get("i"))))
                        row.append({"text": " ".join(doc._ptext(p) for p in tc.iter(W + "p")).strip(), "fill": (_hex(shd.get(W + "fill")) if shd is not None else None) or (lit.pop() if len(lit) == 1 else None),
                                    "ink": inks.pop() if len(inks) == 1 else None, "strong": strong[0] if strong and len(set(strong)) == 1 else (False, False)})
                    rows.append({"cells": row, "head": look is not None and _on(look.find(W + "tblHeader"))})
                n[head] = n.get(head, 0) + 1
                out.append({"where": (head or "the start") + (f", table {n[head]}" if n[head] > 1 else ""), "rows": rows})
    return out


def _deck(path):
    D, out = doc.DML, []
    with zipfile.ZipFile(path) as z:
        theme = {}
        name = next((x for x in sorted(z.namelist()) if re.fullmatch(r"ppt/theme/theme\d+\.xml", x)), None)
        if name:
            for c in next(iter(doc._part(z, name).iter(D + "clrScheme")), []):
                v = next(iter(c), None)
                theme[c.tag.replace(D, "")] = _hex(v.get("lastClr") or v.get("val")) if v is not None else None
            theme.update(bg1=theme.get("lt1"), tx1=theme.get("dk1"), bg2=theme.get("lt2"), tx2=theme.get("dk2"))

        def color(el):
            fill = el.find(D + "solidFill") if el is not None else None
            c = next(iter(fill), None) if fill is not None else None
            return None if c is None else _hex(c.get("val")) if c.tag == D + "srgbClr" else theme.get(c.get("val"))

        for n, part in enumerate(doc.slide_parts(z), 1):
            for t, tbl in enumerate(doc._part(z, part).iter(D + "tbl"), 1):
                pr, rows = tbl.find(D + "tblPr"), []
                for i, tr in enumerate(tbl.findall(D + "tr")):
                    row = []
                    for tc in tr.findall(D + "tc"):
                        runs = [r for r in tc.iter(D + "r") if "".join(x.text or "" for x in r.iter(D + "t")).strip()]
                        inks = {color(r.find(D + "rPr")) for r in runs}
                        bold = {((r.find(D + "rPr").get("b") if r.find(D + "rPr") is not None else None) == "1", (r.find(D + "rPr").get("i") if r.find(D + "rPr") is not None else None) == "1") for r in runs}
                        row.append({"text": " ".join(doc._apara(p) for p in tc.iter(D + "p")).strip(), "fill": color(tc.find(D + "tcPr")), "ink": inks.pop() if len(inks) == 1 else None,
                                    "strong": bold.pop() if len(bold) == 1 else (False, False)})
                    rows.append({"cells": row, "head": i == 0 and pr is not None and pr.get("firstRow") == "1"})
                out.append({"where": f"Slide {n}" + (f", table {t}" if t > 1 else ""), "rows": rows})
    return out


class _Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.open, self.head, self.h = [], None, "", None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        look = dict((k.strip().lower(), v.strip()) for k, _c, v in (x.partition(":") for x in (a.get("style") or "").split(";")) if v)
        fill, ink = _hex(look.get("background-color") or look.get("background") or a.get("bgcolor")), _hex(look.get("color") or a.get("color"))
        if tag in ("h1", "h2", "h3", "h4"):
            self.h = ""
        elif tag == "table":
            self.out.append({"where": self.head or "the start", "rows": []})
        elif tag == "tr" and self.out:
            self.out[-1]["rows"].append({"cells": [], "head": False, "fill": fill, "ink": ink})
        elif tag in ("td", "th") and self.out and self.out[-1]["rows"]:
            row = self.out[-1]["rows"][-1]
            self.open = {"text": "", "fill": fill or row["fill"], "ink": ink or row["ink"], "strong": (False, False)}
            row["cells"].append(self.open)
            row["head"] = tag == "th" and len(row["cells"]) == 1 or row["head"] and tag == "th"
        elif self.open is not None and tag in ("b", "strong", "i", "em"):
            self.open["strong"] = (True, self.open["strong"][1]) if tag in ("b", "strong") else (self.open["strong"][0], True)
        elif self.open is not None and ink:
            self.open["ink"] = ink

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.open = None
        elif tag in ("h1", "h2", "h3", "h4") and self.h is not None:
            self.head, self.h = " ".join(self.h.split()), None

    def handle_data(self, data):
        if self.open is not None:
            self.open["text"] = " ".join((self.open["text"] + data).split())
        elif self.h is not None:
            self.h += data


def grids(path):
    p = pathlib.Path(path)
    if p.suffix.lower() == ".docx":
        return _word(p)
    if p.suffix.lower() in (".pptx", ".potx"):
        return _deck(p)
    page = _Page()
    page.feed(p.read_text(encoding="utf-8-sig", errors="replace"))
    return page.out


def _told(marks, texts):
    """Whether TEXTS alone would sort the rows the way the colors do: every color's rows say one thing, and no other color's rows say it.
    A figure doesn't tell a reader what a color does, even when it happens to differ."""
    if any(isinstance(t, str) and re.fullmatch(r"[-+($\u20ac\u00a3]*[\d.,]+\s*[%)]*", t) for t in texts):
        return False
    by = {}
    for m, t in zip(marks, texts):
        by.setdefault(m, set()).add(t)
    return all(len(v) == 1 for v in by.values()) and len(set.union(*by.values())) == len(by)


def _stripes(marks):
    return len(marks) > 2 and len(set(marks)) == 2 and all(a != b for a, b in zip(marks, marks[1:]))


def _finding(what, marks, numbers):
    groups = {}
    for m, n in zip(marks, numbers):
        groups.setdefault(m, []).append(n)
    out = []
    for (fill, ink), rows in sorted(groups.items(), key=lambda g: g[1][0]):
        said = " ".join(([hue(fill) if fill else ""] if fill else []) + ([hue(ink) + " letters"] if ink and hue(ink) != "black" else [])) or "no color"
        out.append({"color": said, "rows": rows, "gray": round(gray(fill or "FFFFFF")), "ink": round(gray(ink or "000000"))})
    close = [(a, b) for i, a in enumerate(out) for b in out[i + 1:] if abs(a["gray"] - b["gray"]) < APART and abs(a["ink"] - b["ink"]) < APART]
    return {"what": what, "groups": out, "same_gray": bool(close)}


def check(rows):
    """A whole row's color first; then, a column at a time, cells colored on their own."""
    body = [(n, r["cells"]) for n, r in enumerate(rows, 1) if not r["head"] and r["cells"]]
    if body and not any(r["head"] for r in rows) and body[0][0] == 1:
        body = body[1:]                                      # the first row is taken as the heading
    wide = max((len(c) for _n, c in body), default=0)
    body = [(n, c) for n, c in body if len(c) == wide]       # a row with merged cells can't be set beside the others
    if len(body) < 2:
        return []
    numbers, look = [n for n, _c in body], lambda c: (c["fill"], c["ink"])
    columns = [[c[i]["text"].lower() for _n, c in body] for i in range(wide)]
    whole = [max({look(x) for x in c}, key=lambda m: (sum(look(x) == m for x in c), str(m))) for _n, c in body]
    whole = [m if sum(look(x) == m for x in c) > wide / 2 else None for m, (_n, c) in zip(whole, body)]
    out, row_wide = [], None not in whole and len(set(whole)) > 1
    if row_wide:
        strong = [tuple(x["strong"] for x in c) for _n, c in body]
        if not _stripes(whole) and not any(_told(whole, t) for t in columns + [strong]):
            out.append(_finding("rows", whole, numbers))
    for i in range(wide):
        marks = [look(c[i]) for _n, c in body]
        if row_wide and sum(a == b for a, b in zip(marks, whole)) * 2 > len(marks) or len(set(marks)) < 2 or _stripes(marks):
            continue
        if not any(_told(marks, t) for t in columns + [[c[i]["strong"] for _n, c in body]]):
            name = rows[0]["cells"][i]["text"] if len(rows[0]["cells"]) > i else ""
            out.append(_finding(f"column {i + 1}" + (f' ("{name}")' if name else ""), marks, numbers))
    return out


def cmd(argv):
    argv = list(argv)
    as_json = "--json" in argv
    files = [pathlib.Path(a).expanduser() for a in argv if a != "--json"]
    if not files:
        print("kit-tables gray FILE... [--json]   (.docx, .pptx, or .html)", file=sys.stderr)
        return 2
    every = []
    for p in files:
        if not p.is_file() or p.suffix.lower() not in KINDS:
            print(f"kit-tables: {p.name}: " + ("no such file" if not p.is_file() else "its colors aren't kept in the file, or Kit can't read them: give a Word file, a deck, or a web page"), file=sys.stderr)
            return 2
        try:
            every.append((p.name, [dict(where=t["where"], rows=len(t["rows"]), found=check(t["rows"])) for t in grids(p)]))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, doc.ET.ParseError) as e:
            print(f"kit-tables: {p.name} can't be read ({type(e).__name__})", file=sys.stderr)
            return 2
    bad = sum(len(t["found"]) for _n, ts in every for t in ts)
    if as_json:
        print(json.dumps([{"file": n, "tables": ts} for n, ts in every], indent=1, ensure_ascii=False))
        return 1 if bad else 0
    for name, ts in every:
        n = sum(1 for t in ts if t["found"])
        print(f"{name}: " + ("no table" if not ts else f"{len(ts)} table{'s' if len(ts) != 1 else ''}; " + (f"{n} where color alone tells rows apart" if n else "none where color alone tells rows apart")))
        for t in ts:
            for f in t["found"]:
                print(f"  {t['where']}, {'whole rows' if f['what'] == 'rows' else f['what']}: " + "; ".join(f"{g['color']}: row{'s' if len(g['rows']) != 1 else ''} {', '.join(map(str, g['rows']))}" for g in f["groups"]))
                plain = max(f["groups"], key=lambda g: (g["color"] == "no color", len(g["rows"])))
                need = [g for g in f["groups"] if g is not plain]
                print("    In black and white " + ("some of these look the same." if f["same_gray"] else "these are different grays, with nothing to say what each means.")
                      + " Put a symbol or a word in " + "; ".join(f"row{'s' if len(g['rows']) != 1 else ''} {', '.join(map(str, g['rows']))} ({g['color']})" for g in need) + ", and say what it means under the table.")
    if any(ts for _n, ts in every):
        print("Rows are counted from the top, the heading included. A table style's own shading, and what a color means, aren't in the table, so Kit can't tell you either.")
    return 1 if bad else 0
