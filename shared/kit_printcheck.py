"""kit_printcheck: a book's print PDF checked against KDP's and IngramSpark's rules before it's uploaded: the trim size
and the bleed, the margins for the page count, every font embedded, the images' resolution, the page count, a locked
file, and the spine width the cover needs. Python standard library, with Poppler's command-line tools (pdfinfo,
pdffonts, pdfimages, pdftotext); a check whose tool isn't installed is skipped, and the report says so.

  check(path, trim=None, paper="white", target="both", hardcover=False, cover=None) -> dict
  render(report) -> str          the report as text: FAIL, WARN, NOTE, and OK lines, then the spine and the cover
  spine(pages, paper) -> float   inches, by KDP's thickness for each page
  kdp_inside(pages) -> float     the inside (gutter) margin KDP asks for at that page count

FAIL is a rule the platform enforces (KDP's margins and trim sizes, fonts embedded, an unlocked file); WARN is what
they recommend or what prints badly (images under 300 ppi, IngramSpark's 0.5 in margins, color images in a black-
and-white interior); NOTE is worth knowing (PDF/X, IngramSpark's barcode page). The margins are measured from the
text on each page (headers and page numbers included); images and drawings aren't measured, so look at the pages
where pictures come near the edge. Odd pages are right-hand pages, so their inside margin is on the left.

The rules, as KDP and IngramSpark publish them (read 11 December 2026):
  KDP Help: "Set Trim Size, Bleed, and Margins" (inside margin by page count: 24 to 150 pages 0.375 in, 151 to 300
    0.5, 301 to 500 0.625, 501 to 700 0.75, 701 to 828 0.875; the other margins at least 0.25 in, or 0.375 in with
    bleed; bleed makes the page 0.125 in wider and 0.25 in taller), "Trim size" (G201834560: the sizes and each
    paper's page counts), "Create a Paperback Cover" (G201857950: the spine is the page count times 0.002252 in on
    white paper, 0.0025 on cream, 0.00235 on groundwood, 0.002347 for color; spine text only above 79 pages), and the
    paperback submission guidelines (fonts embedded, images at 300 DPI, no encryption, single pages)
  IngramSpark: the File Creation Guide and "Interior File Creation" (margins at least 0.5 in from the trim on every
    side, page numbers included; bleed 0.125 in on the top, bottom, and outside only; every font embedded; 300 ppi;
    grayscale images in a black-and-white interior; an even page count with the last page blank for the barcode)
"""
import json
import pathlib
import re
import shutil
import subprocess

PT = 72.0
BLEED_W, BLEED_H = 0.125, 0.25            # inches a bleed adds to the page: the outside edge, and the top and bottom
TOL = 0.005                               # inches of rounding forgiven in a margin or a size
PAPERS = {"white": 0.002252, "cream": 0.0025, "groundwood": 0.00235, "standard-color": 0.002252,
          "premium-color": 0.002347}
BW_PAPERS = ("white", "cream", "groundwood")
# KDP paperback trim sizes and the page counts each paper allows (min, max); None where KDP doesn't offer it, and a
# missing paper where KDP's table wasn't read (groundwood: the minimum is checked, the maximum isn't).
_A = {"white": (24, 828), "cream": (24, 776), "standard-color": (72, 600), "premium-color": (24, 828)}
_B = {"white": (24, 800), "cream": (24, 750), "standard-color": (72, 600), "premium-color": (24, 800)}
_C = {"white": (24, 590), "cream": (24, 550), "standard-color": (72, 600), "premium-color": (24, 590)}
_D = {"white": (24, 780), "cream": (24, 730), "standard-color": None, "premium-color": (24, 590)}
TRIMS = {(5, 8): _A, (5.06, 7.81): _A, (5.25, 8): _A, (5.5, 8.5): _A, (6, 9): _A, (6.14, 9.21): _A,
         (6.69, 9.61): _A, (7, 10): _A, (7.44, 9.69): _A, (7.5, 9.25): _A, (8, 10): _A,
         (8.25, 6): _B, (8.25, 8.25): _B, (8.5, 8.5): _C, (8.5, 11): _C, (8.27, 11.69): _D}
HARDCOVER = {(5.5, 8.5), (6, 9), (6.14, 9.21), (7, 10), (8.25, 11)}
HARDCOVER_PAGES = (75, 550)
KDP_INSIDE = ((150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75), (828, 0.875))


class Fail(Exception):
    pass


def spine(pages, paper="white"):
    return round(pages * PAPERS[paper], 4)


def kdp_inside(pages):
    for top, inches in KDP_INSIDE:
        if pages <= top:
            return inches
    return KDP_INSIDE[-1][1]


def parse_trim(s):
    """'6x9', '6 x 9', '6.14X9.21' -> (6.0, 9.0); None if it isn't one."""
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*[xX×]\s*([0-9]+(?:\.[0-9]+)?)\s*(?:in)?\s*$", s or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def trim_name(t):
    return f"{t[0]:g} x {t[1]:g}"


def _run(args, timeout=180):
    try:
        p = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(f"{args[0]} didn't finish: {e.__class__.__name__}")
    if p.returncode != 0:
        raise Fail(f"{args[0]} couldn't read the PDF: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout


def have(tool):
    return shutil.which(tool) is not None


def info(path):
    """pdfinfo's facts: pages, encrypted, the PDF/X subtype, and each page's size, rotation, and boxes."""
    out = _run(["pdfinfo", str(path)])
    d = {"pages": 0, "encrypted": False, "subtype": ""}
    for line in out.splitlines():
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if k == "Pages":
            d["pages"] = int(v or 0)
        elif k == "Encrypted":
            d["encrypted"] = v.lower().startswith("yes")
        elif k == "PDF subtype":
            d["subtype"] = v
    sizes, rot, boxes = {}, {}, {}
    if d["pages"]:
        out = _run(["pdfinfo", "-f", "1", "-l", str(d["pages"]), "-box", str(path)])
        for line in out.splitlines():
            m = re.match(r"^Page\s+(\d+)\s+size:\s+([\d.]+)\s+x\s+([\d.]+)\s+pts", line)
            if m:
                sizes[int(m.group(1))] = (float(m.group(2)), float(m.group(3)))
                continue
            m = re.match(r"^Page\s+(\d+)\s+rot:\s+(\d+)", line)
            if m:
                rot[int(m.group(1))] = int(m.group(2)) % 360
                continue
            m = re.match(r"^Page\s+(\d+)\s+(MediaBox|CropBox|TrimBox|BleedBox):\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"
                         r"\s+([-\d.]+)", line)
            if m:
                boxes.setdefault(int(m.group(1)), {})[m.group(2)] = tuple(float(m.group(i)) for i in range(3, 7))
    for n, (w, h) in list(sizes.items()):
        if rot.get(n) in (90, 270):
            sizes[n] = (h, w)
    d["sizes"], d["rot"], d["boxes"] = sizes, rot, boxes
    return d


def _columns(dashes):
    """Column spans from a table's dashes line: [(start, end)]."""
    return [(m.start(), m.end()) for m in re.finditer(r"-+", dashes)]


def fonts(path):
    """pdffonts' table: [{name, type, emb}]."""
    lines = _run(["pdffonts", str(path)]).splitlines()
    dash = next((i for i, l in enumerate(lines) if l.startswith("---")), None)
    if dash is None:
        return []
    cols = _columns(lines[dash])
    out = []
    for line in lines[dash + 1:]:
        if not line.strip():
            continue
        cells = [line[a:(cols[i + 1][0] if i + 1 < len(cols) else len(line))].strip() for i, (a, _) in enumerate(cols)]
        if len(cells) >= 4:
            out.append({"name": cells[0], "type": cells[1], "emb": cells[3] == "yes"})
    return out


def images(path):
    """pdfimages -list: [{page, type, comp, bpc, ppi}] (ppi is the lower of x and y)."""
    lines = _run(["pdfimages", "-list", str(path)]).splitlines()
    out = []
    for line in lines[2:]:
        f = line.split()
        if len(f) < 14 or not f[0].isdigit():
            continue
        try:
            ppi = min(float(f[12]), float(f[13]))
        except ValueError:
            continue
        out.append({"page": int(f[0]), "type": f[2], "comp": int(f[6]) if f[6].isdigit() else 0,
                    "bpc": int(f[7]) if f[7].isdigit() else 0, "ppi": ppi})
    return out


def words(path):
    """pdftotext -bbox: {page: (width, height, [(xmin, ymin, xmax, ymax)])} in points, from the top left."""
    out = _run(["pdftotext", "-bbox", str(path), "-"], timeout=600)
    pages, n = {}, 0
    for m in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">|<word xMin="([-\d.]+)" yMin="([-\d.]+)" '
                         r'xMax="([-\d.]+)" yMax="([-\d.]+)">', out):
        if m.group(1):
            n += 1
            pages[n] = (float(m.group(1)), float(m.group(2)), [])
        elif n:
            box = tuple(float(m.group(i)) for i in range(3, 7))
            if box[2] > box[0] and box[3] > box[1]:
                pages[n][2].append(box)
    return pages


def _close(a, b, tol=0.02):
    return abs(a - b) <= tol


def find_trim(w_in, h_in, hardcover=False):
    """The trim size a page of w x h inches is, with or without bleed: (trim, bleed) or (None, None)."""
    sizes = HARDCOVER if hardcover else TRIMS
    for t in sizes:
        if _close(w_in, t[0]) and _close(h_in, t[1]):
            return t, False
    for t in sizes:
        if _close(w_in, t[0] + BLEED_W) and _close(h_in, t[1] + BLEED_H):
            return t, True
    return None, None


def _pages_list(items, n=6, fmt=None):
    shown = ", ".join((fmt(x) if fmt else str(x)) for x in items[:n])
    return shown + (f", and {len(items) - n} more" if len(items) > n else "")


def _trim_edges(n, w, h, bleed, box):
    """The trim's edges on page n, in pdftotext's coordinates (points from the top left): left, top, right, bottom.
    A TrimBox smaller than the page is used as it is; otherwise the bleed is on the outside edge (the right of an odd
    page, the left of an even one) and on the top and bottom."""
    tb, cb = (box or {}).get("TrimBox"), (box or {}).get("CropBox") or (box or {}).get("MediaBox")
    if tb and cb and (abs(tb[2] - tb[0] - (cb[2] - cb[0])) > 1 or abs(tb[3] - tb[1] - (cb[3] - cb[1])) > 1):
        return tb[0] - cb[0], cb[3] - tb[3], tb[2] - cb[0], cb[3] - tb[1]
    if not bleed:
        return 0.0, 0.0, w, h
    bw, bh = BLEED_W * PT, BLEED_H / 2 * PT
    return (0.0, bh, w - bw, h - bh) if n % 2 else (bw, bh, w, h - bh)


def margins(pages_words, bleed, boxes):
    """Each page with text: {page: {inside, outside, top, bottom}} in inches (negative: text past the trim)."""
    out = {}
    for n, (w, h, ws) in pages_words.items():
        if not ws:
            continue
        left, top, right, bottom = _trim_edges(n, w, h, bleed, boxes.get(n))
        xmin, ymin = min(b[0] for b in ws), min(b[1] for b in ws)
        xmax, ymax = max(b[2] for b in ws), max(b[3] for b in ws)
        a, b = (xmin - left) / PT, (right - xmax) / PT
        out[n] = {"inside": a if n % 2 else b, "outside": b if n % 2 else a,
                  "top": (ymin - top) / PT, "bottom": (bottom - ymax) / PT}
    return out


def _asked(path, trim, paper, target):
    """(the file, the trim asked for or None), or Fail with what's wrong in the asking or missing on this computer."""
    path = pathlib.Path(path)
    if not path.is_file():
        raise Fail(f"no such file: {path}")
    if paper not in PAPERS:
        raise Fail(f"--paper is one of {', '.join(PAPERS)} (KDP's standard and premium color differ in thickness)")
    if target not in ("kdp", "ingramspark", "both"):
        raise Fail("--for is kdp, ingramspark, or both")
    want = parse_trim(trim) if trim else None
    if trim and not want:
        raise Fail(f"--trim is a width and height in inches, like 6x9 (not {trim})")
    if not have("pdfinfo"):
        raise Fail("the check needs Poppler (pdfinfo, pdffonts, pdfimages, pdftotext): brew install poppler on a Mac, "
                   "choco install poppler or scoop install poppler on Windows")
    return path, want


def _adder(found):
    """add(level, check, text, platform="both", pages=None): one finding onto FOUND."""
    def add(level, check_, text, platform="both", pages=None):
        found.append({"level": level, "check": check_, "platform": platform, "text": text, "pages": pages or []})
    return add


def _page_size(d, add):
    """Page 1's (width, height) in inches; a FAIL when the pages aren't all that size."""
    sizes = d["sizes"]
    w0, h0 = sizes.get(1, (0, 0))
    odd = sorted(p for p, s in sizes.items() if abs(s[0] - w0) > 1 or abs(s[1] - h0) > 1)
    if odd:
        add("FAIL", "page size", f"The pages aren't all one size: page 1 is {w0 / PT:.3f} x {h0 / PT:.3f} in, but "
                                 f"pages {_pages_list(odd)} differ. Every page must be the same size.", pages=odd)
    return w0 / PT, h0 / PT


def _trim(w_in, h_in, want, hardcover, kdp, ing, add):
    """(the trim size, whether the page has bleed): by the trim asked for, else by KDP's sizes; and what each platform says of it."""
    t, bleed = find_trim(w_in, h_in, hardcover)
    if want:
        if _close(w_in, want[0]) and _close(h_in, want[1]):
            t, bleed = want, False
        elif _close(w_in, want[0] + BLEED_W) and _close(h_in, want[1] + BLEED_H):
            t, bleed = want, True
        else:
            add("FAIL", "trim", f"The page is {w_in:.3f} x {h_in:.3f} in, which isn't the {trim_name(want)} trim: that "
                                f"is {want[0]:g} x {want[1]:g} in without bleed, or {want[0] + BLEED_W:g} x "
                                f"{want[1] + BLEED_H:g} in with it.")
            t, bleed = want, (w_in > want[0] + BLEED_W / 2)
    book = "hardcover" if hardcover else "paperback"
    if t and kdp:
        known = (HARDCOVER if hardcover else TRIMS)
        if t not in known:
            add("FAIL", "trim", f"{trim_name(t)} in isn't one of KDP's {book} trim sizes.", "kdp")
        else:
            add("OK", "trim", f"{trim_name(t)} in is a KDP {book} trim size"
                              + (", with bleed (0.125 in on the outside edge, top, and bottom)." if bleed else
                                 ", without bleed."), "kdp")
    elif not t and not want:
        add("FAIL" if kdp else "NOTE", "trim",
            f"The page is {w_in:.3f} x {h_in:.3f} in, which isn't a KDP {book} trim size with or without bleed"
            + (" (give --trim if it's an IngramSpark size: Kit doesn't hold IngramSpark's matrix)." if ing else "."),
            "kdp" if kdp else "ingramspark")
    if t and ing:
        add("NOTE", "trim", "IngramSpark offers more trim sizes than KDP: check its trim size matrix for this one and "
                            "the paper.", "ingramspark")
    return t, bleed


def _page_count(n, t, paper, hardcover, add):
    """Whether KDP prints this many pages at this trim on this paper."""
    if hardcover:
        lo, hi = HARDCOVER_PAGES
        rng = (lo, hi)
    else:
        rng = TRIMS.get(t, {}).get(paper, "?") if t in TRIMS else "?"
    if rng is None:
        add("FAIL", "pages", f"KDP doesn't print {paper.replace('-', ' ')} at {trim_name(t)}.", "kdp")
    elif rng == "?":
        lo = 72 if paper == "standard-color" else 75 if hardcover else 24
        if n < lo:
            add("FAIL", "pages", f"{n} pages is under KDP's minimum of {lo}.", "kdp")
        elif paper == "groundwood":
            add("NOTE", "pages", f"{n} pages: check KDP's groundwood maximum for this trim size.", "kdp")
    elif not rng[0] <= n <= rng[1]:
        # A hardcover's page isn't always a size KDP knows (t is None): until 1.9.8 this line then stopped with a traceback.
        add("FAIL", "pages", f"{n} pages is outside KDP's {rng[0]} to {rng[1]}{' for ' + trim_name(t) if t else ''} on "
                             f"{paper.replace('-', ' ')} paper{' (hardcover)' if hardcover else ''}.", "kdp")
    else:
        add("OK", "pages", f"{n} pages is within KDP's {rng[0]} to {rng[1]} for this trim and paper.", "kdp")


def _fonts(path, add, skipped):
    """Every font embedded, as both platforms need."""
    if not have("pdffonts"):
        skipped.append("pdffonts isn't installed: the fonts weren't checked")
        return
    fs = fonts(path)
    bad = sorted({f["name"] or "(unnamed)" for f in fs if not f["emb"]})
    if bad:
        add("FAIL", "fonts", f"{len(bad)} font{'s' if len(bad) != 1 else ''} not embedded: {', '.join(bad[:8])}"
                             f"{', ...' if len(bad) > 8 else ''}. Both need every font embedded: export the PDF "
                             "with fonts embedded (PDF/X-1a does it).")
    elif fs:
        add("OK", "fonts", "The one font is embedded." if len(fs) == 1 else f"All {len(fs)} fonts are embedded.")
    else:
        add("NOTE", "fonts", "The PDF has no fonts: every page is a picture, so the text can't be checked.")


def _images(path, paper, ing, add, skipped):
    """The pictures in the file (returned, for the margins' blank pages): their resolution, and color in a black-and-white interior."""
    if not have("pdfimages"):
        skipped.append("pdfimages isn't installed: the images weren't checked")
        return []
    pics = [p for p in images(path) if p["type"] == "image" and p["ppi"] > 0]
    low = [p for p in pics if p["ppi"] < 300 - 0.5]
    if low:
        shown = _pages_list(low, fmt=lambda p: "%d (%.0f ppi)" % (p["page"], p["ppi"]))
        add("WARN", "images", f"{len(low)} image{'s' if len(low) != 1 else ''} under 300 ppi, which can print "
                              f"soft: page {shown}.", pages=sorted({p["page"] for p in low}))
    art = [p for p in pics if p["bpc"] == 1 and 300 <= p["ppi"] < 600 - 0.5]
    if art and ing:
        add("WARN", "images", f"{len(art)} line-art image{'s' if len(art) != 1 else ''} (one bit) under the 600 "
                              f"ppi IngramSpark asks for: page {_pages_list(art, fmt=lambda p: str(p['page']))}.",
            "ingramspark", sorted({p["page"] for p in art}))
    color = [p for p in pics if p["comp"] >= 3]
    if color and paper in BW_PAPERS:
        one = len(color) == 1
        add("WARN", "images", f"{len(color)} color image{'' if one else 's'} in a black-and-white interior: "
                              f"{'it' if one else 'they'}'ll print in gray (IngramSpark asks for grayscale images "
                              f"there; convert {'it' if one else 'them'} to see how {'it' if one else 'they'}'ll "
                              "look). Page "
                              f"{_pages_list(sorted({p['page'] for p in color}))}.",
            pages=sorted({p["page"] for p in color}))
    if pics and not low and not (art and ing):
        add("OK", "images", "The one image is at least 300 ppi." if len(pics) == 1 else
            f"All {len(pics)} images are at least 300 ppi.")
    return pics


def _kdp_margins(m, n, bleed, past, add):
    """KDP's margins, measured page by page: the inside one by the page count, the others by whether there's bleed."""
    inside = kdp_inside(n)
    edge = 0.375 if bleed else 0.25
    rules = (("inside", inside, f"the inside margin is under {inside} in (what KDP asks for {n} pages)"),
             ("outside", edge, f"the outside margin is under {edge} in"),
             ("top", edge, f"the top margin is under {edge} in"),
             ("bottom", edge, f"the bottom margin is under {edge} in"))
    short = False
    for side, need, words_ in rules:
        pages_ = sorted(p for p, v in m.items() if -TOL <= v[side] < need - TOL)
        if pages_:
            short = True
            add("FAIL", "margins", f"KDP: {words_} on {len(pages_)} page{'s' if len(pages_) != 1 else ''}: "
                                   f"{_pages_list(pages_, fmt=lambda p: f'{p} ({m[p][side]:.3f} in)')}.",
                "kdp", pages_)
    if m and not short and not past:
        add("OK", "margins", f"KDP's margins hold on every page with text (inside {inside} in for {n} pages, "
                             f"the others {edge} in{' with bleed' if bleed else ''}).", "kdp")


def _margins(path, n, pics, bleed, boxes, kdp, ing, add, skipped):
    """(the blank pages, whether the last page has anything on it or None when it couldn't be read): the margins, from the
    text on each page."""
    if not have("pdftotext"):
        skipped.append("pdftotext isn't installed: the margins weren't measured")
        if ing and not n % 2:
            skipped.append(f"pdftotext isn't installed: whether the last page (page {n}) is blank for IngramSpark's barcode wasn't checked")
        return [], None
    pw = words(path)
    with_pics = {p["page"] for p in pics}
    blank = [p for p in range(1, n + 1) if not pw.get(p, (0, 0, []))[2] and p not in with_pics]
    last_has_text = bool(pw.get(n, (0, 0, []))[2]) or n in with_pics
    m = margins(pw, bool(bleed), boxes)
    past = sorted(p for p, v in m.items() if min(v.values()) < -TOL)
    if past:
        add("FAIL", "margins", f"Text runs past the trim, where it's cut off, on page {_pages_list(past)}.",
            pages=past)
    if kdp:
        _kdp_margins(m, n, bleed, past, add)
    if ing:
        pages_ = sorted(p for p, v in m.items() if -TOL <= min(v.values()) < 0.5 - TOL)
        if pages_:
            add("WARN", "margins", f"IngramSpark asks for 0.5 in from the trim on every side (page numbers too); "
                                   f"{len(pages_)} page{'s come' if len(pages_) != 1 else ' comes'} closer: "
                                   f"{_pages_list(pages_, fmt=lambda p: f'{p} ({min(m[p].values()):.3f} in)')}.",
                "ingramspark", pages_)
        elif m and not past:
            add("OK", "margins", "IngramSpark's 0.5 in margins hold on every page with text.", "ingramspark")
    return blank, last_has_text


def _last_page_and_standard(n, last_has_text, subtype, ing, add):
    """IngramSpark's barcode page, and whether the file says it is PDF/X."""
    if ing:
        if n % 2:
            add("NOTE", "pages", f"{n} pages is odd: IngramSpark adds a page for its barcode, making {n + 1}; size "
                                 "IngramSpark's cover for that count.", "ingramspark")
        elif last_has_text:
            add("NOTE", "pages", f"The last page (page {n}) isn't blank: IngramSpark prints its barcode on a blank "
                                 f"last page, so it adds two, making {n + 2}; size IngramSpark's cover for that count.",
                "ingramspark")
    if not subtype.upper().startswith("PDF/X"):
        add("NOTE", "pdf/x", "The file isn't marked PDF/X-1a, which both prefer (it flattens transparency and embeds "
                             "the fonts); a standard PDF is accepted when the rest holds.")
    else:
        add("OK", "pdf/x", f"The file is {subtype}.")


def check(path, trim=None, paper="white", target="both", hardcover=False, cover=None):
    """The report on a print PDF. One step for each thing looked at since 1.9.8 (the trim, the page count, the fonts, the
    images, the margins, the last page), in the order the report prints them."""
    path, want = _asked(path, trim, paper, target)
    kdp, ing = target in ("kdp", "both"), target in ("ingramspark", "both")
    found, skipped = [], []
    add = _adder(found)
    d = info(path)
    n = d["pages"]
    if not n:
        raise Fail("the PDF has no pages")
    if d["encrypted"]:
        add("FAIL", "locked", "The PDF is locked (encrypted): KDP and IngramSpark need it without a password or "
                              "restrictions. Save it again without security.")
    w_in, h_in = _page_size(d, add)
    t, bleed = _trim(w_in, h_in, want, hardcover, kdp, ing, add)
    if kdp:
        _page_count(n, t, paper, hardcover, add)
    _fonts(path, add, skipped)
    pics = _images(path, paper, ing, add, skipped)
    blank, last_has_text = _margins(path, n, pics, bleed, d["boxes"], kdp, ing, add, skipped)
    _last_page_and_standard(n, last_has_text, d["subtype"], ing, add)

    rep = {"file": path.name, "pages": n, "page_size": [round(w_in, 4), round(h_in, 4)],
           "trim": trim_name(t) if t else None, "bleed": bool(bleed), "paper": paper, "for": target,
           "hardcover": hardcover, "blank_pages": blank, "findings": found, "skipped": skipped}
    # The spine and the cover KDP's template will ask for.
    if t and not hardcover:
        s = spine(n, paper)
        rep["spine"] = {"inches": s, "per_page": PAPERS[paper], "spine_text": n > 79,
                        "cover": [round(BLEED_W * 2 + t[0] * 2 + s, 4), round(t[1] + BLEED_H, 4)]}
    if cover:
        rep["cover"] = check_cover(cover, rep)
    cover_fails = sum(1 for f in rep.get("cover", {}).get("findings", []) if f["level"] == "FAIL")
    rep["fails"] = sum(1 for f in found if f["level"] == "FAIL") + cover_fails
    rep["warns"] = sum(1 for f in found if f["level"] == "WARN")
    return rep


def check_cover(path, rep):
    """The cover PDF: one page, at the size KDP's template gives for this trim, page count, and paper, with its fonts
    embedded."""
    path = pathlib.Path(path)
    if not path.is_file():
        raise Fail(f"no such cover file: {path}")
    d = info(path)
    out = {"file": path.name, "findings": []}
    w, h = d["sizes"].get(1, (0, 0))
    w, h = w / PT, h / PT
    out["size"] = [round(w, 4), round(h, 4)]
    if d["pages"] != 1:
        out["findings"].append({"level": "FAIL", "text": f"The cover has {d['pages']} pages: it's one page, the back, "
                                                         "spine, and front together."})
    exp = (rep.get("spine") or {}).get("cover")
    if exp and rep["for"] in ("kdp", "both"):
        if abs(w - exp[0]) <= 0.0625 and abs(h - exp[1]) <= 0.0625:
            out["findings"].append({"level": "OK", "text": f"The cover is {w:.3f} x {h:.3f} in; KDP's template for "
                                                           f"{rep['pages']} pages is {exp[0]:.3f} x {exp[1]:.3f}."})
        else:
            paper = rep["paper"].replace("-", " ")
            out["findings"].append({"level": "FAIL", "text": f"The cover is {w:.3f} x {h:.3f} in, but KDP's template "
                                                             f"for {rep['pages']} pages on {paper} paper is "
                                                             f"{exp[0]:.3f} x {exp[1]:.3f} in (spine "
                                                             f"{rep['spine']['inches']:.3f} in)."})
    if d["encrypted"]:
        out["findings"].append({"level": "FAIL", "text": "The cover PDF is locked (encrypted)."})
    if have("pdffonts"):
        bad = sorted({f["name"] or "(unnamed)" for f in fonts(path) if not f["emb"]})
        if bad:
            out["findings"].append({"level": "FAIL", "text": f"Cover fonts not embedded: {', '.join(bad[:8])}."})
    return out


def render(rep):
    t = rep["trim"] or "an unknown trim"
    who = {"kdp": "KDP", "ingramspark": "IngramSpark", "both": "KDP and IngramSpark"}[rep["for"]]
    pw, ph = rep["page_size"]
    lines = [f"Print check: {rep['file']}, {rep['pages']} pages at {pw:g} x {ph:g} in "
             f"({t}{' with bleed' if rep['bleed'] else ''}), {rep['paper'].replace('-', ' ')} paper"
             f"{', hardcover' if rep['hardcover'] else ''}, for {who}"]
    order = {"FAIL": 0, "WARN": 1, "NOTE": 2, "OK": 3}
    for f in sorted(rep["findings"], key=lambda f: order[f["level"]]):
        lines.append(f"{f['level']:<5} {f['text']}")
    for s in rep["skipped"]:
        lines.append(f"SKIP  {s}")
    sp = rep.get("spine")
    if sp:
        lines.append(f"Spine: {sp['inches']:.4f} in ({rep['pages']} pages x {sp['per_page']} in on "
                     f"{rep['paper'].replace('-', ' ')} paper); KDP's full cover with bleed is {sp['cover'][0]:.4f} x "
                     f"{sp['cover'][1]:.4f} in. Spine text: {'yes' if sp['spine_text'] else 'no (79 pages or fewer)'}. "
                     "KDP's cover calculator gives the template.")
    elif rep["hardcover"]:
        lines.append("Spine: KDP's hardcover spine comes from its cover calculator (it isn't one thickness a page).")
    if rep["for"] in ("ingramspark", "both"):
        lines.append("IngramSpark's spine and cover come from its cover template generator, for the page count it "
                     "reports.")
    cv = rep.get("cover")
    if cv:
        for f in cv["findings"]:
            lines.append(f"{f['level']:<5} Cover: {f['text']}")
    verdict = (f"{rep['fails']} to fix before uploading" if rep["fails"] else "Nothing that blocks an upload") + \
              (f"; {rep['warns']} to look at." if rep["warns"] else ".")
    lines.append(verdict)
    return "\n".join(lines)


def as_json(rep):
    return json.dumps(rep, indent=2)
