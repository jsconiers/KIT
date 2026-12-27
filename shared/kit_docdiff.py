"""kit_docdiff: what changed between two documents, section by section. Python standard library only (pdftotext is
used for a PDF when it's installed). Shared by kit-pdfdiff and kit-inplace diff (1.8.15).

  read(path, headings=None)  -> Doc     a .docx, .pptx, .pdf, .md, or .txt as sections of comparable units
  compare(a, b)              -> dict    sections paired by name (numbering ignored), each the same, changed, added,
                                        removed, or renamed, with its changes: added, removed, and changed units
                                        (a changed one has a word-level diff)
  text_report(result, ...)   -> str     for the terminal (and --write)
  html_report(result, ...)   -> str     a standalone page with deletions struck through and insertions marked

A unit is a sentence of a paragraph or a table row, so a paragraph split differently in a PDF still lines up.
Text is compared after tidying what a PDF changes without anyone editing: ligatures, curly quotes and dashes (unless
strict=True), hyphenation at a line end, runs of spaces, table bars, and the page headers, footers, and page numbers
that repeat on most pages. Section names are compared without their numbers ("3.2 Network design" and "Network
design" are one section), so Word's automatic numbering, which a PDF prints and the .docx text doesn't hold, isn't
a difference. Read-only.
"""
import difflib
import html
import pathlib
import re
import shutil
import subprocess
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_doctext as dtx  # noqa: E402
import kit_day  # noqa: E402

FRONT = "(before the first heading)"
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": ""}
QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"',
          "′": "'", "″": '"', "–": "-", "—": "-", "−": "-", "…": "...", " ": " ",
          " ": " ", " ": " "}
PAGE_NUM = re.compile(r"^\s*(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?\s*$", re.I)
PDF_NUMBERED = re.compile(r"^(\d+(?:\.\d+){0,3})\.?\s+([A-Z][^.]{1,80})$")


class Doc:
    """A document as [(section name, [unit])] in order; a unit is a dict with text (as written) and key (tidied).
    TITLE is Word's Title-style line, kept out of the sections (a PDF prints it as a running header)."""

    def __init__(self, path, sections, kind, title=""):
        self.path, self.sections, self.kind, self.title = pathlib.Path(path), sections, kind, title

    def headings(self):
        return [s for s, _ in self.sections if s != FRONT]

    def row_keys(self, strict=False):
        return {u["key"] for _, us in self.sections for u in us if u["kind"] == "row"}


def tidy(text, strict=False):
    t = unicodedata.normalize("NFKC", text or "")
    for k, v in LIGATURES.items():
        t = t.replace(k, v)
    if not strict:
        for k, v in QUOTES.items():
            t = t.replace(k, v)
    t = t.replace("|", " ")
    return " ".join(t.split()).strip()


def section_key(name):
    """A section name without its number or slide label, lowercase: "3.2 Network Design" -> "network design"."""
    s = tidy(name).lower()
    s = re.sub(r"^(slide\s+\d+\s*:?\s*)", "", s)
    s = re.sub(r"^(section\s+)?(\d+(\.\d+)*|[ivx]+|[a-z])[.)]?\s+", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def units_of(texts, kinds, strict=False):
    out = []
    for text, kind in zip(texts, kinds):
        if kind == "row":
            parts = [text]
        else:
            parts = dtx.sentences(text) or [text]
        for p in parts:
            p = p.strip()
            k = tidy(p, strict)
            if k:
                out.append({"text": " ".join(p.split()), "key": k, "kind": kind})
    return out


def _furniture(pages):
    """Lines that repeat on at least half the pages (running headers and footers), tidied, when there are 3+ pages."""
    if len(pages) < 3:
        return set()
    seen = {}
    for pg in pages:
        for ln in {tidy(re.sub(r"\d+", "#", ln)) for ln in pg.splitlines() if ln.strip()}:
            seen[ln] = seen.get(ln, 0) + 1
    return {ln for ln, n in seen.items() if n >= max(2, len(pages) // 2) and len(ln) < 120}


def pdf_lines(path):
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("reading a PDF needs pdftotext (poppler), which isn't installed")
    r = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext couldn't read {pathlib.Path(path).name}: {r.stderr.strip()[:200]}")
    pages = r.stdout.split("\f")
    skip = _furniture(pages)
    lines = []
    for pg in pages:
        for ln in pg.splitlines():
            s = ln.strip()
            if not s:
                lines.append("")
                continue
            if PAGE_NUM.match(s) or tidy(re.sub(r"\d+", "#", s)) in skip:
                continue
            lines.append(re.sub(r"\s{2,}", " | ", s))     # columns of a laid-out table
        lines.append("")
    # hyphenation at a line end: "infra-" + "structure" -> "infrastructure"
    out = []
    for ln in lines:
        if out and out[-1] and ln and re.search(r"[a-z]-$", out[-1]) and re.match(r"[a-z]", ln):
            out[-1] = out[-1][:-1] + ln
        else:
            out.append(ln)
    return out


def read_pdf(path, headings=None, strict=False, rows=None):
    """A PDF as sections. A line is a heading when it is numbered like one ("3.2 Network design") or, without its
    number, matches a heading of the other document (HEADINGS), so the two line up. A line is a table row when its
    columns are spaced apart or it matches a row of the other document (ROWS, tidied)."""
    known = {section_key(h): h for h in (headings or []) if section_key(h)}
    rows = set(rows or ())
    sections, cur, buf, kinds = [], FRONT, [], []
    para = []

    def flush_para():
        if para:
            buf.append(" ".join(para))
            kinds.append("para")
            para.clear()

    def close():
        flush_para()
        sections.append((cur, units_of(buf, kinds, strict)))

    for ln in pdf_lines(path):
        s = ln.strip()
        plain = s.replace(" | ", " ")
        m = PDF_NUMBERED.match(plain)
        key = section_key(plain)
        if s and len(plain) <= 90 and ((m and not plain.endswith(".")) or (key and key in known)):
            close()
            cur, buf, kinds = (plain if m or key not in known else known[key]), [], []
            continue
        if not s:
            flush_para()
        elif " | " in s or tidy(s, strict) in rows:
            flush_para()
            buf.append(s)
            kinds.append("row")
        else:
            para.append(s)
    close()
    return Doc(path, [(n, u) for n, u in sections if n != FRONT or u], "pdf")


def read(path, headings=None, strict=False, rows=None):
    p = pathlib.Path(path)
    if p.suffix.lower() == ".pdf":
        return read_pdf(p, headings, strict, rows)
    order = [[FRONT, [], []]]                  # [name, texts, kinds]; a repeated heading gets " (2)"
    seen = {FRONT: 1}
    title = ""
    for b in dtx.blocks(p):
        if b.kind == "heading" and b.level == 0 and not title:
            title = b.text                      # Word's Title style: the document's name, not a section
            continue
        if b.kind == "heading":
            name = b.text
            seen[name] = seen.get(name, 0) + 1
            order.append([name if seen[name] == 1 else f"{name} ({seen[name]})", [], []])
            continue
        order[-1][1].append(b.text)
        order[-1][2].append(b.kind)
    sections = [(n, units_of(t, k, strict)) for n, t, k in order]
    kind = "deck" if p.suffix.lower() in dtx.DECK_SUFFIXES else "document"
    return Doc(p, [(n, u) for n, u in sections if n != FRONT or u], kind, title)


# ---------------------------------------------------------------- comparing
def word_diff(a, b):
    """[(op, text)] with op "=", "-", "+", at word level. Changes separated only by a space are joined, so
    "Two risks" -> "One risk" reads as one change, not two."""
    wa, wb = re.findall(r"\S+|\s+", a), re.findall(r"\S+|\s+", b)
    raw = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            raw.append(("=", "".join(wa[i1:i2])))
        else:
            if i2 > i1:
                raw.append(("-", "".join(wa[i1:i2])))
            if j2 > j1:
                raw.append(("+", "".join(wb[j1:j2])))
    out, dele, ins = [], "", ""

    def flush():
        nonlocal dele, ins
        if dele:
            out.append(("-", dele))
        if ins:
            out.append(("+", ins))
        dele = ins = ""
    for i, (op, t) in enumerate(raw):
        if op == "=":
            nxt = raw[i + 1][0] if i + 1 < len(raw) else "="
            if dele and ins and not t.strip() and nxt != "=":
                dele += t
                ins += t
                continue
            flush()
            out.append(("=", t))
        elif op == "-":
            dele += t
        else:
            ins += t
    flush()
    return out


def _ratio(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def diff_units(old, new):
    """[{op: added|removed|changed, old, new, words}] for two lists of units."""
    ka, kb = [u["key"] for u in old], [u["key"] for u in new]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        a, b = old[i1:i2], new[j1:j2]
        used = set()
        for x in a:                      # pair each old unit with its closest new one, if close enough
            best, score = None, 0.0
            for j, y in enumerate(b):
                if j in used:
                    continue
                r = _ratio(x["key"], y["key"])
                if r > score:
                    best, score = j, r
            if best is not None and score >= 0.55:
                used.add(best)
                out.append({"op": "changed", "old": x["text"], "new": b[best]["text"],
                            "words": word_diff(x["text"], b[best]["text"]), "kind": x["kind"]})
            else:
                out.append({"op": "removed", "old": x["text"], "new": "", "kind": x["kind"]})
        for j, y in enumerate(b):
            if j not in used:
                out.append({"op": "added", "old": "", "new": y["text"], "kind": y["kind"]})
    return out


def compare(a, b):
    """Pair A's and B's sections by name (numbers ignored; a close name is a rename) and diff each pair."""
    akeys = [(section_key(n) or n, n, u) for n, u in a.sections]
    bkeys = [(section_key(n) or n, n, u) for n, u in b.sections]
    bleft = {i for i in range(len(bkeys))}
    pairs = []
    for ka_, na, ua in akeys:
        j = next((j for j in sorted(bleft) if bkeys[j][0] == ka_), None)
        if j is None:
            cands = [(_ratio(ka_, bkeys[j][0]), j) for j in bleft]
            cands = [c for c in cands if c[0] >= 0.8]
            j = max(cands)[1] if cands else None
        if j is None:
            pairs.append((na, None, ua, None))
        else:
            bleft.discard(j)
            pairs.append((na, bkeys[j][1], ua, bkeys[j][2]))
    sections = []
    for na, nb, ua, ub in pairs:
        if nb is None:
            sections.append({"name": na, "old_name": na, "status": "removed", "changes": [
                {"op": "removed", "old": u["text"], "new": "", "kind": u["kind"]} for u in ua]})
            continue
        ch = diff_units(ua, ub)
        renamed = section_key(na) != section_key(nb)
        status = "changed" if ch else ("renamed" if renamed else "same")
        sections.append({"name": nb, "old_name": na, "status": status, "renamed": renamed, "changes": ch})
    # B's sections A doesn't have go after the section they follow in B
    for j in sorted(bleft):
        nb, ub = bkeys[j][1], bkeys[j][2]
        entry = {"name": nb, "old_name": None, "status": "added", "changes": [
            {"op": "added", "old": "", "new": u["text"], "kind": u["kind"]} for u in ub]}
        prev = bkeys[j - 1][1] if j else None
        at = next((i + 1 for i, s in enumerate(sections) if prev and s["name"] == prev), len(sections) if j else 0)
        sections.insert(at, entry)
    if a.title and b.title and tidy(a.title) != tidy(b.title):
        sections.insert(0, {"name": "Title", "old_name": "Title", "status": "changed", "renamed": False, "changes": [
            {"op": "changed", "old": a.title, "new": b.title, "words": word_diff(a.title, b.title), "kind": "para"}]})
    counts = {k: sum(1 for s in sections if s["status"] == k) for k in ("same", "changed", "renamed", "added",
                                                                        "removed")}
    return {"a": str(a.path), "b": str(b.path), "title_a": a.title, "title_b": b.title, "sections": sections,
            "counts": counts,
            "units": {"added": sum(1 for s in sections for c in s["changes"] if c["op"] == "added"),
                      "removed": sum(1 for s in sections for c in s["changes"] if c["op"] == "removed"),
                      "changed": sum(1 for s in sections for c in s["changes"] if c["op"] == "changed")}}


def identical(result):
    return not any(s["status"] != "same" for s in result["sections"])


# ---------------------------------------------------------------- reporting
def inline(words):
    """A changed unit with [-deleted-] and {+inserted+} words."""
    return "".join(t if op == "=" else (f"[-{t}-]" if op == "-" else f"{{+{t}+}}") for op, t in words)


def clip(s, n=300):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def headline(result):
    c, u = result["counts"], result["units"]
    if identical(result):
        return "No differences in the text."
    parts = [f"{c['changed']} section{'s' if c['changed'] != 1 else ''} changed"]
    if c["added"]:
        parts.append(f"{c['added']} added")
    if c["removed"]:
        parts.append(f"{c['removed']} removed")
    if c["renamed"]:
        parts.append(f"{c['renamed']} renamed")
    parts.append(f"{c['same']} the same")
    return (", ".join(parts) + f". Sentences and rows: {u['changed']} changed, {u['added']} added, "
            f"{u['removed']} removed.")


def text_report(result, title, label_a="A", label_b="B", limit=40, show_same=False):
    out = [title, headline(result), ""]
    for s in result["sections"]:
        if s["status"] == "same" and not show_same:
            continue
        name = s["name"] if s["status"] != "removed" else s["old_name"]
        tag = {"changed": "changed", "added": f"only in {label_b}", "removed": f"only in {label_a}",
               "renamed": "renamed", "same": "the same"}[s["status"]]
        if s.get("renamed") and s["status"] != "added":
            tag += f"; was \"{s['old_name']}\""
        out.append(f"## {name} ({tag})")
        for c in s["changes"][:limit]:
            if c["op"] == "changed":
                out.append(f"  ~ {clip(inline(c['words']), 400)}")
            elif c["op"] == "added":
                out.append(f"  + {clip(c['new'])}")
            else:
                out.append(f"  - {clip(c['old'])}")
        if len(s["changes"]) > limit:
            out.append(f"  ... and {len(s['changes']) - limit} more")
        out.append("")
    out.append("Key: ~ changed ([-removed words-] {+added words+}), + added, - removed. Compared as text: layout, "
               "images, and formatting aren't checked.")
    return "\n".join(out).rstrip() + "\n"


def html_report(result, title, label_a="A", label_b="B"):
    e = html.escape
    rows = [f"<h1>{e(title)}</h1>", f"<p class='lead'>{e(headline(result))}</p>"]
    for s in result["sections"]:
        if s["status"] == "same":
            continue
        name = s["name"] if s["status"] != "removed" else s["old_name"]
        tag = {"changed": "changed", "added": f"only in {label_b}", "removed": f"only in {label_a}",
               "renamed": "renamed"}[s["status"]]
        rows.append(f"<h2>{e(name)} <span class='tag {s['status']}'>{e(tag)}</span></h2><ul>")
        for c in s["changes"]:
            if c["op"] == "changed":
                inner = "".join(e(t) if op == "=" else (f"<del>{e(t)}</del>" if op == "-" else f"<ins>{e(t)}</ins>")
                                for op, t in c["words"])
                rows.append(f"<li class='chg'>{inner}</li>")
            elif c["op"] == "added":
                rows.append(f"<li class='add'><ins>{e(c['new'])}</ins></li>")
            else:
                rows.append(f"<li class='rem'><del>{e(c['old'])}</del></li>")
        rows.append("</ul>")
    style = ("body{font:15px/1.5 -apple-system,Segoe UI,Arial,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;"
             "color:#1b1b1b}h1{font-size:1.4rem}h2{font-size:1.05rem;margin-top:1.6rem;border-bottom:1px solid #ddd}"
             ".lead{color:#444}ul{padding-left:1.2rem}li{margin:.35rem 0}del{background:#fde2e1;color:#8a1c1c}"
             "ins{background:#dff3e3;color:#14532d;text-decoration:none}.tag{font-size:.75rem;font-weight:600;"
             "padding:.1rem .45rem;border-radius:.6rem;background:#eee;color:#333;margin-left:.4rem}"
             ".tag.added{background:#dff3e3}.tag.removed{background:#fde2e1}.tag.changed{background:#fff2cc}"
             "@media print{body{margin:0}}")
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(title)}</title>"
            f"<style>{style}</style></head><body>{''.join(rows)}<p class='lead'>Compared as text: layout, images, "
            f"and formatting aren't checked.</p></body></html>\n")


# ---------------------------------------------------------------- a "what changed" deck (1.8.15)
def _short_section(name):
    if name == FRONT:
        return "Before the first heading"
    return re.sub(r"^Slide\s+\d+\s*:\s*", "", name or "").strip() or name


def deck_template():
    """The slide template the Decks line in writing.md names (a .potx or .pptx), or None."""
    import os
    kit = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
    f = kit / "memory/context/writing.md"
    try:
        text = f.read_text(errors="ignore", encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^- \*\*Decks:\*\*(.*?)(?=^- \*\*|\Z)", text, re.S | re.M)
    if not m:
        return None
    for ref in re.findall(r"`([^`]+\.(?:potx|pptx))`", m.group(1)):
        p = pathlib.Path(os.path.expanduser(ref))
        if not p.is_absolute():
            lib = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`",
                            (kit / "memory/context/library.md").read_text(errors="ignore", encoding="utf-8")
                            if (kit / "memory/context/library.md").exists() else "")
            p = pathlib.Path(os.path.expanduser(lib.group(1))) / ref if lib else p
        if p.is_file():
            return p
    return None


def build_deck(result, doc_title, label_a, label_b, out, template=None, extra=None, max_slides=8, today=None,
               report=None):
    """A short PowerPoint deck of what changed: a title slide, a summary, a slide per changed section (up to
    MAX_SLIDES), the removed sections, and a closing slide. EXTRA: more summary bullets (version, history row)."""
    import kit_pptx
    today = today or kit_day.today()
    day = f"{today.day:02d}-{today.strftime('%b')}-{today.year}"
    deck = kit_pptx.Deck(template=template, title=f"What changed: {doc_title}")
    deck.title(f"What changed: {clip(doc_title, 80)}", f"{clip(label_a, 50)} → {clip(label_b, 50)} · {day}")
    secs = [s for s in result["sections"] if s["status"] in ("changed", "added")]
    removed = [s for s in result["sections"] if s["status"] == "removed"]
    renamed = [s for s in result["sections"] if s["status"] == "renamed"]
    summary = [headline(result)]
    summary += [(0, x) for x in (extra or [])]
    if secs:
        summary.append("Sections with changes:")
        summary += [(1, clip(_short_section(s["name"]), 70)) for s in secs[:5]]
        if len(secs) > 5:
            summary.append((1, f"and {len(secs) - 5} more"))
    deck.bullets("Summary", summary)
    for s in secs[:max_slides]:
        items, used = [], 0
        for c in s["changes"]:
            need = 2 if c["op"] == "changed" else 1
            if used + need > kit_pptx.BULLETS_MAX - 1:
                break
            if c["op"] == "changed":
                items += [(0, clip(c["new"], 130)), (1, "was: " + clip(c["old"], 110))]
            elif c["op"] == "added":
                items.append((0, "Added: " + clip(c["new"], 125)))
            else:
                items.append((0, "Removed: " + clip(c["old"], 120)))
            used += need
        shown = sum(1 for _ in items if _[0] == 0)
        if len(s["changes"]) > shown:
            items.append((0, f"and {len(s['changes']) - shown} more change{'s' if len(s['changes']) - shown != 1 else ''} "
                             "in this section"))
        tag = " (new)" if s["status"] == "added" else ""
        deck.bullets(clip(_short_section(s["name"]), 70) + tag, items)
    if len(secs) > max_slides:
        deck.bullets("Other sections with changes",
                     [clip(_short_section(s["name"]), 90) for s in secs[max_slides:max_slides + 6]]
                     + ([f"and {len(secs) - max_slides - 6} more"] if len(secs) > max_slides + 6 else []))
    if removed or renamed:
        deck.bullets("Removed and renamed sections",
                     [f"Removed: {clip(_short_section(s['old_name']), 90)}" for s in removed[:5]]
                     + [f"Renamed: {clip(_short_section(s['old_name']), 45)} → {clip(_short_section(s['name']), 45)}"
                        for s in renamed[:2]])
    closing = ["Compared as text: layout, images, and formatting aren't checked."]
    if report:
        closing.insert(0, f"Full comparison: {pathlib.Path(report).name}")
    closing.append(f"Made by Kit on {day}: check it before you share it.")
    deck.bullets("About this deck", closing)
    return deck.save(out)
