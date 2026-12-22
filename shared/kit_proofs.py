"""kit_proofs: each proofreader's corrections by location, checked against the next proof (1.8.49).

  paragraphs(path)        [[page or chapter, paragraph number in it, text]] of a proof: a PDF by page (Poppler's pdftotext),
                          a .docx, .md, or .txt by chapter (the caller reads those)
  parse(text)             ([corrections], [lines it can't read]). A line gives the place, then the words as they are and as
                          they should be: "p. 12, para 3: teh => the", "ch 4 para 2: \u201cwas\u201d -> \u201cwere\u201d",
                          "p. 9: delete very", "p. 31, para 2: insert \u201cnot\u201d after \u201cdid\u201d"
  locate(paras, c)        the paragraph a correction is about: (index, "") or (None, why not)
  status(old, new, c)     "made", "missing", or "look" for one correction, from the paragraph before and after
  follow(old, new)        for each old paragraph, the one it became in the next proof (or None)

Nothing here changes a file. Standard library only.
"""
import re
import shutil
import subprocess

QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})


def flat(s):
    return " ".join((s or "").translate(QUOTES).split())


def pdf_paragraphs(path):
    tool = shutil.which("pdftotext")
    if not tool:
        raise RuntimeError("a PDF proof needs Poppler's pdftotext (it comes with Poppler)")
    r = subprocess.run([tool, "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=300)
    if r.returncode:
        raise RuntimeError(f"pdftotext can't read it ({r.stderr.decode('utf-8', 'replace').strip()[:120]})")
    out = []
    for page, text in enumerate(r.stdout.decode("utf-8", "replace").split("\f"), 1):
        lines = [ln.rstrip() for ln in text.splitlines()]
        full = [len(ln) - len(ln.lstrip()) for ln in lines if ln.strip()]
        margin = min(full) if full else 0
        n, cur = 0, []

        def close():
            nonlocal n, cur
            said = " ".join(cur)
            cur = []
            if said and not re.fullmatch(r"[\divxlc]+", said.strip()):          # a page number on its own
                n += 1
                out.append([f"p. {page}", n, " ".join(said.split())])
        for ln in lines:
            if not ln.strip():
                close()
                continue
            if cur and len(ln) - len(ln.lstrip()) >= margin + 2:                 # an indented line starts a paragraph
                close()
            if cur and re.search(r"[A-Za-z]-$", cur[-1]) and re.match(r"\s*[a-z]", ln):
                cur[-1] = cur[-1][:-1] + ln.split()[0]                           # a word broken across two lines
                cur += ln.split()[1:]
            else:
                cur.append(ln.strip())
        close()
    return out


PLACE = re.compile(r"(?i)^\s*(?:[-*]\s*)?(?:(p(?:age|g)?|ch(?:apter|ap)?)\.?\s*(\w[\w-]*))\s*,?\s*(?:(?:par(?:a|agraph)?|\u00b6)\.?\s*(\d+))?\s*[:\u2014-]\s*(.+)$")
ARROW = re.compile(r"\s*(?:=>|->|\u2192)\s*")


def _bare(s):
    s = s.strip().translate(QUOTES)
    if len(s) > 1 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    return s


def parse(text):
    good, bad = [], []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = PLACE.match(line)
        if not m:
            bad.append(line)
            continue
        kind, at, para, rest = m.groups()
        c = {"at": ("p. " if kind[0].lower() == "p" else "ch ") + at, "para": int(para) if para else None}
        halves = ARROW.split(rest)
        cut = re.fullmatch(r"(?i)(?:delete|cut|take out|remove)\s+(.+)", rest)
        put = re.fullmatch(r"(?i)(?:insert|add)\s+(.+?)\s+(after|before)\s+(.+)", rest)
        if len(halves) == 2 and halves[0].strip():
            c["old"], c["new"] = _bare(halves[0]), _bare(halves[1])
        elif cut:
            c["old"], c["new"] = _bare(cut.group(1)), ""
        elif put:
            word, side, by = _bare(put.group(1)), put.group(2).lower(), _bare(put.group(3))
            glue = "" if re.fullmatch(r"[,.;:!?'\"]+", word) and side == "after" else " "
            c["old"], c["new"] = by, by + glue + word if side == "after" else word + " " + by
        else:
            bad.append(line)
            continue
        c["old"], c["new"] = flat(c["old"]), flat(c["new"])
        if not c["old"] or c["old"] == c["new"]:
            bad.append(line)
            continue
        good.append(c)
    return good, bad


def count(what, text):
    if not what:
        return 0
    a = r"(?<!\w)" if re.match(r"\w", what) else ""
    b = r"(?!\w)" if re.search(r"\w$", what) else ""
    return len(re.findall(a + re.escape(what) + b, flat(text)))


def _here(at, label, number_of):
    if at.startswith("p. "):
        return label == at
    want, low = at[3:].lower(), label.lower()
    n = number_of(want) if number_of else None
    return n is not None and number_of(re.sub(r"(?i)^chapter\s+", "", low)) == n or low == want


def locate(paras, c, number_of=None):
    spot = [i for i, (label, _n, _t) in enumerate(paras) if _here(c["at"], label, number_of)]
    if not spot:
        return None, f"no {c['at']} in this proof"
    if c.get("para"):
        spot = [i for i in spot if paras[i][1] == c["para"]] or spot
    hits = [i for i in spot if count(c["old"], paras[i][2])]
    if c.get("para") and not hits:                      # a paragraph miscounted by one or two is still that page
        hits = [i for i, (label, _n, t) in enumerate(paras) if _here(c["at"], label, number_of) and count(c["old"], t)]
    if len(hits) == 1:
        return hits[0], ""
    if not hits:
        return None, f"\u201c{c['old']}\u201d isn't at {c['at']}" + (f", paragraph {c['para']}" if c.get("para") else "")
    return None, f"\u201c{c['old']}\u201d is in {len(hits)} paragraphs at {c['at']}: say which (para N)"


def status(old, new, c):
    if new is None:
        return "look"
    was, now = count(c["old"], old), count(c["old"], new)
    was_new, now_new = count(c["new"], old), count(c["new"], new)
    if not c["new"]:
        return "made" if now < was else "missing"
    if count(c["old"], c["new"]):                       # an insertion keeps the old words
        return "made" if now_new > was_new else "missing" if now >= was else "look"
    if now < was:
        return "made" if now_new > was_new else "look"
    return "missing"


def follow(old, new, alike):
    """{index in OLD: index in NEW}: the same paragraph in the next proof. The same words first, then the most alike one
    between the neighbors already matched."""
    import difflib
    a, b = [flat(t) for _l, _n, t in old], [flat(t) for _l, _n, t in new]
    out = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.update({i1 + k: j1 + k for k in range(i2 - i1)})
            continue
        used = set()
        for i in range(i1, i2):
            best = max(((alike(a[i], b[j]), -abs((i - i1) - (j - j1)), j) for j in range(j1, j2) if j not in used), default=None)
            if best and (best[0] >= 0.5 or len(a[i].split()) < 6 and i2 - i1 == j2 - j1):
                out[i] = best[2]
                used.add(best[2])
    return out
