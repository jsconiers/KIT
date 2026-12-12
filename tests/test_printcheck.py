#!/usr/bin/env python3
"""Tests the print-ready check (shared/kit_printcheck.py, kit-author printcheck) on PDFs built here by hand: the trim
and bleed, KDP's margins for the page count on right- and left-hand pages, IngramSpark's half inch, fonts embedded,
the images' resolution and color, the page counts, mixed page sizes, a TrimBox, PDF/X, the barcode page, the spine
and the cover. Needs Poppler (pdfinfo, pdffonts, pdfimages, pdftotext); without it the test says so and passes.
python3 tests/test_printcheck.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_printcheck as pc  # noqa: E402

TOOL = REPO / "shared/bin/kit-author"
TMP = pathlib.Path(tempfile.mkdtemp())
P = F = 0
IN = 72.0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


def pdf(path, pages, info=b"/Producer (test)"):
    """A PDF from scratch: pages are dicts {w, h, content, trimbox, images: {name: (px_w, px_h, comp)}}. F3 is a
    Type 3 font (embedded: one glyph, A, half the size wide); FH is Helvetica, not embedded."""
    objs = []

    def add(o):
        objs.append(o)
        return len(objs)

    proc = b"0 0 m 500 0 l 500 700 l 0 700 l f"
    proc_obj = add(b"<< /Length %d >>\nstream\n" % len(proc) + proc + b"\nendstream")
    f3 = add(b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 500 700] /FontMatrix [0.001 0 0 0.001 0 0] "
             b"/CharProcs << /A %d 0 R >> /Encoding << /Type /Encoding /Differences [65 /A] >> "
             b"/FirstChar 65 /LastChar 65 /Widths [500] /Resources << >> >>" % proc_obj)
    fh = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    for pg in pages:
        xo = b""
        for name, (iw, ih, comp) in (pg.get("images") or {}).items():
            data = bytes([128]) * (iw * ih * comp)
            cs = b"/DeviceGray" if comp == 1 else b"/DeviceRGB"
            i = add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s /BitsPerComponent 8 "
                    b"/Length %d >>\nstream\n" % (iw, ih, cs, len(data)) + data + b"\nendstream")
            xo += b"/%s %d 0 R " % (name.encode(), i)
        c = add(b"<< /Length %d >>\nstream\n" % len(pg["content"]) + pg["content"] + b"\nendstream")
        tb = b"/TrimBox [%s] " % " ".join(repr(v) for v in pg["trimbox"]).encode() if pg.get("trimbox") else b""
        fonts = b"/F3 %d 0 R " % f3 + (b"/FH %d 0 R " % fh if b"/FH " in pg["content"] else b"")
        kids.append(add(b"<< /Type /Page /Parent PAGES 0 R /MediaBox [0 0 %s %s] %s/Contents %d 0 R "
                        b"/Resources << /Font << %s>> /XObject << %s>> >> >>"
                        % (repr(pg["w"]).encode(), repr(pg["h"]).encode(), tb, c, fonts, xo)))
    root = add(b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids)))
    cat = add(b"<< /Type /Catalog /Pages %d 0 R >>" % root)
    inf = add(b"<< %s >>" % info)
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for n, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % n + o.replace(b"PAGES 0 R", b"%d 0 R" % root) + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offs:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, inf, x)
    path.write_bytes(bytes(out))
    return path


def line(x, y, glyphs=10, size=10, font=b"F3"):
    return b"BT /%s %d Tf %s %s Td (%s) Tj ET\n" % (font, size, repr(float(x)).encode(), repr(float(y)).encode(),
                                                     b"A" * glyphs)


def book(path, n, w, h, bleed=False, inside=0.75, special=None, blank_last=True, info=b"/Producer (test)",
         sizes=None, trimbox=None):
    """n pages of two lines (a text line at the top and a page number at the bottom), each 0.75 in from the trim
    unless special[page] says otherwise: {"inside": inches, "font": b"FH", "images": {...}, "past": True}."""
    pages = []
    b9 = 9.0 if bleed else 0.0
    for i in range(1, n + 1):
        s = (special or {}).get(i, {})
        pw, ph = (sizes or {}).get(i, (w, h))
        if blank_last and i == n:
            pages.append({"w": pw, "h": ph, "content": b""})
            continue
        ins = s.get("inside", inside) * IN
        top_y = ph - b9 - 0.75 * IN - 9.5          # the word box's top is 9.5 pt above a 10 pt baseline
        foot_y = b9 + 0.75 * IN + 3.5              # and its bottom 3.5 pt below
        font = s.get("font", b"F3")
        if i % 2:                                  # a right-hand page: the inside is on the left
            x = ins
        else:                                      # a left-hand page: the inside is on the right
            x = pw - ins - 50
        c = line(x, top_y, font=font) + line(x, foot_y, glyphs=2)
        if s.get("past"):
            c += line(pw - b9 + 2 if i % 2 else b9 - 12, top_y - 40, glyphs=2)
        for name in (s.get("images") or {}):
            c += b"q 72 0 0 72 150 300 cm /%s Do Q\n" % name.encode()
        pages.append({"w": pw, "h": ph, "content": c, "images": s.get("images"), "trimbox": trimbox})
    return pdf(path, pages, info)


def kind(rep, level, check=None, platform=None):
    return [f for f in rep["findings"] if f["level"] == level and (check is None or f["check"] == check)
            and (platform is None or f["platform"] in (platform, "both"))]


def run(*args, env=None):
    e = dict(os.environ, KIT_DIR=str(TMP / "kit"), KIT_TODAY="2026-12-11")
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=e)


def main():
    if not all(shutil.which(t) for t in ("pdfinfo", "pdffonts", "pdfimages", "pdftotext")):
        print("skip: Poppler (pdfinfo, pdffonts, pdfimages, pdftotext) isn't installed")
        return 0
    PDFX = b"/GTS_PDFXVersion (PDF/X-1:2001) /GTS_PDFXConformance (PDF/X-1a:2001)"

    # The arithmetic.
    ok(pc.spine(300, "cream") == 0.75 and pc.spine(200, "white") == 0.4504 and pc.spine(100, "premium-color") == 0.2347
       and pc.spine(100, "groundwood") == 0.235, "the spine is the page count times KDP's thickness for the paper")
    ok([pc.kdp_inside(p) for p in (24, 150, 151, 300, 301, 500, 501, 700, 701, 828)]
       == [0.375, 0.375, 0.5, 0.5, 0.625, 0.625, 0.75, 0.75, 0.875, 0.875], "KDP's inside margin by page count")
    ok(pc.parse_trim("6x9") == (6.0, 9.0) and pc.parse_trim("6.14 X 9.21") == (6.14, 9.21) and not pc.parse_trim("6"),
       "trim sizes read as width x height")
    ok(pc.find_trim(6.125, 9.25) == ((6, 9), True) and pc.find_trim(6, 9) == ((6, 9), False)
       and pc.find_trim(6, 8) == (None, None), "a page size is a trim size with or without bleed")

    # A clean 6 x 9 book with no bleed: nothing to fix.
    good = book(TMP / "good.pdf", 30, 6 * IN, 9 * IN, info=PDFX, special={3: {"images": {"Im1": (300, 300, 1)}}})
    rep = pc.check(good)
    ok(rep["fails"] == 0 and rep["warns"] == 0, "a clean book has nothing to fix or look at",
       json.dumps([f for f in rep["findings"] if f["level"] in ("FAIL", "WARN")]))
    ok(rep["trim"] == "6 x 9" and rep["bleed"] is False and rep["pages"] == 30, "its trim, bleed, and page count")
    ok(rep["spine"]["inches"] == 0.0676 and rep["spine"]["cover"] == [12.3176, 9.25] and not rep["spine"]["spine_text"],
       "the spine and the full cover KDP's template asks for", json.dumps(rep.get("spine")))
    ok(any("PDF/X-1" in f["text"] for f in kind(rep, "OK", "pdf/x")), "a PDF/X file is recognized")
    ok(not kind(rep, "NOTE", "pages", "ingramspark"), "an even count with a blank last page needs no barcode note")
    ok(rep["blank_pages"] == [30], "the blank pages are listed")
    text = pc.render(rep)
    ok(text.startswith("Print check: good.pdf, 30 pages at 6 x 9 in (6 x 9)")
       and "Nothing that blocks an upload" in text,
       "the report says there's nothing that blocks an upload", text[:300])

    # Bleed, with an inside margin short on a right-hand page and a left-hand page, text past the trim, a font not
    # embedded, a low-resolution image, a color image, and an odd page count.
    bad = book(TMP / "bad.pdf", 41, 6.125 * IN, 9.25 * IN, bleed=True, blank_last=False, special={
        5: {"inside": 0.30}, 8: {"inside": 0.30}, 11: {"past": True}, 2: {"font": b"FH"},
        3: {"images": {"Lo": (150, 150, 1)}}, 4: {"images": {"Co": (300, 300, 3)}}})
    rep = pc.check(bad)
    ok(rep["trim"] == "6 x 9" and rep["bleed"] is True, "a page 0.125 wider and 0.25 taller is the trim with bleed")
    ins = [f for f in kind(rep, "FAIL", "margins", "kdp") if "inside" in f["text"]]
    ok(len(ins) == 1 and ins[0]["pages"] == [5, 8] and "0.300 in" in ins[0]["text"] and "0.375" in ins[0]["text"],
       "KDP's inside margin is short on the right-hand page 5 and the left-hand page 8", json.dumps(ins))
    ok(any(f["pages"] == [11] for f in kind(rep, "FAIL", "margins") if "past the trim" in f["text"]),
       "text past the trim is found")
    ok(not [f for f in kind(rep, "FAIL", "margins", "kdp") if "outside" in f["text"] or "top" in f["text"]
            or "bottom" in f["text"]], "the bleed isn't counted as margin: 0.75 in from the trim holds")
    ing = kind(rep, "WARN", "margins", "ingramspark")
    ok(ing and set(ing[0]["pages"]) == {5, 8}, "IngramSpark's half inch is short on the same pages")
    ok(any("Helvetica" in f["text"] for f in kind(rep, "FAIL", "fonts")), "a font not embedded fails")
    ok(any("150 ppi" in f["text"] for f in kind(rep, "WARN", "images")), "an image under 300 ppi is a warning")
    ok(any("color image" in f["text"] and f["pages"] == [4] for f in kind(rep, "WARN", "images")),
       "a color image in a black-and-white interior is a warning")
    ok(any("making 42" in f["text"] for f in kind(rep, "NOTE", "pages", "ingramspark")),
       "an odd page count gets IngramSpark's barcode page")
    ok(any("PDF/X-1a" in f["text"] for f in kind(rep, "NOTE", "pdf/x")), "a file not marked PDF/X gets a note")
    ok(rep["fails"] == 3, "three things to fix (the inside margin, the trim crossing, the font)", str(rep["fails"]))
    rep = pc.check(bad, paper="premium-color", target="kdp")
    ok(not [f for f in kind(rep, "WARN", "images") if "color image" in f["text"]]
       and not kind(rep, "WARN", "margins") and not kind(rep, "NOTE", "pages"),
       "premium color allows color images, and KDP alone has no IngramSpark findings")

    # An even count whose last page has text: IngramSpark adds two pages.
    rep = pc.check(book(TMP / "even.pdf", 40, 6 * IN, 9 * IN, blank_last=False), target="ingramspark")
    ok(any("making 42" in f["text"] for f in kind(rep, "NOTE", "pages")), "a last page with text means two more pages")

    # The trim size.
    six8 = book(TMP / "six8.pdf", 30, 6 * IN, 8 * IN)
    rep = pc.check(six8)
    ok(any("isn't a KDP paperback trim size" in f["text"] for f in kind(rep, "FAIL", "trim")),
       "a page that isn't a KDP trim fails for KDP")
    rep = pc.check(six8, target="ingramspark")
    ok(rep["fails"] == 0 and kind(rep, "NOTE", "trim"),
       "for IngramSpark alone it's a note: Kit doesn't hold its matrix")
    rep = pc.check(six8, trim="6x9")
    ok(any("isn't the 6 x 9 trim" in f["text"] for f in kind(rep, "FAIL", "trim")), "--trim that doesn't match fails")
    rep = pc.check(good, trim="6x9")
    ok(rep["fails"] == 0, "--trim that matches passes")

    # Mixed page sizes.
    rep = pc.check(book(TMP / "mixed.pdf", 30, 6 * IN, 9 * IN, sizes={2: (5.5 * IN, 8.5 * IN)}))
    ok(any(f["pages"] == [2] for f in kind(rep, "FAIL", "page size")), "a page of another size fails")

    # Page counts.
    rep = pc.check(book(TMP / "short.pdf", 20, 6 * IN, 9 * IN))
    ok(any("20 pages is outside KDP's 24 to 828" in f["text"] for f in kind(rep, "FAIL", "pages")),
       "under KDP's 24 pages fails")
    rep = pc.check(good, hardcover=True)
    ok(any("75 to 550" in f["text"] for f in kind(rep, "FAIL", "pages")) and "spine" not in rep,
       "a hardcover needs 75 to 550 pages, and its spine comes from KDP's calculator")
    rep = pc.check(good, paper="standard-color")
    ok(any("72 to 600" in f["text"] for f in kind(rep, "FAIL", "pages")), "standard color needs 72 pages")
    a4 = book(TMP / "a4.pdf", 30, 8.27 * IN, 11.69 * IN)
    rep = pc.check(a4, paper="standard-color")
    ok(any("doesn't print standard color" in f["text"] for f in kind(rep, "FAIL", "pages")),
       "a paper KDP doesn't offer at that trim fails")
    rep = pc.check(a4)
    ok(rep["trim"] == "8.27 x 11.69" and not kind(rep, "FAIL", "pages"), "A4 on white paper is fine")

    # A TrimBox smaller than the page is measured from.
    rep = pc.check(book(TMP / "trimbox.pdf", 30, 6 * IN, 9 * IN, trimbox=[36, 36, 396, 612]), target="kdp")
    ins = [f for f in kind(rep, "FAIL", "margins") if "inside" in f["text"]]
    ok(ins and "(0.250 in)" in ins[0]["text"], "a TrimBox sets the trim the margins are measured from",
       json.dumps(ins)[:300])

    # The cover.
    cover = pdf(TMP / "cover.pdf", [{"w": 12.3176 * IN, "h": 9.25 * IN, "content": b""}])
    rep = pc.check(good, cover=cover)
    ok(rep["cover"]["findings"][0]["level"] == "OK" and rep["fails"] == 0, "a cover at the template's size passes")
    small = pdf(TMP / "small.pdf", [{"w": 12.0 * IN, "h": 9.25 * IN, "content": b""}])
    rep = pc.check(good, cover=small)
    ok(rep["cover"]["findings"][0]["level"] == "FAIL" and rep["fails"] == 1 and "12.318" in pc.render(rep),
       "a cover of the wrong size fails, with the size it should be")

    # Errors.
    for args, what in (((TMP / "none.pdf",), "a missing file"), ((good,), "a paper Kit doesn't know")):
        try:
            pc.check(*args, paper="color" if what.startswith("a paper") else "white")
            ok(False, f"{what} is refused")
        except pc.Fail:
            ok(True, f"{what} is refused")

    # kit-author printcheck.
    r = run("printcheck", str(good), "--write")
    saved = TMP / "kit/author/print/good-2026-12-11.md"
    ok(r.returncode == 0 and "Nothing that blocks an upload" in r.stdout and saved.exists()
       and "# Print check: good.pdf" in saved.read_text(), "kit-author printcheck reports and saves",
       r.stdout + r.stderr)
    r = run("printcheck", str(bad), "--json")
    ok(r.returncode == 1 and json.loads(r.stdout)["fails"] == 3, "it exits 1 when something must be fixed")
    r = run("printcheck", str(good), "--paper", "color")
    ok(r.returncode == 1 and "standard-color" in r.stderr, "a bad option says what it takes", r.stderr)
    r = run("printcheck")
    ok(r.returncode == 1 and "printcheck FILE.pdf" in r.stderr, "no file says how to use it")
    r = run("--help")
    ok("printcheck FILE.pdf" in r.stdout, "the help lists printcheck")

    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{P} passed, {F} failed")
    return 1 if F else 0


if __name__ == "__main__":
    sys.exit(main())
