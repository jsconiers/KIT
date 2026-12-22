"""kit_docextras: small checks and short versions of a document (1.9.1).

  cmd_links(argv)       kit-links check FILE...: links that no longer open, or that point to an old version
  cmd_handout(argv)     kit-onepager handout DECK: a deck's points and notes on one page, nothing from hidden slides
  cmd_lengths(op, argv) kit-onepager lengths ADR: one decision as thirty seconds, a page, and the full record, same facts
  cmd_lesson(kp, argv)  kit-patterns lesson DOC: a signed-off design as a 20-minute talk for the team
"""
import html
import os
import pathlib
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from xml.etree import ElementTree as ET

import kit_daily as kd
import kit_desk as desk

REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
VER = re.compile(r"(?i)(?<![a-z0-9])v?(\d+(?:\.\d+)*)(?=[^0-9]*$)")
URL = re.compile(r"https?://[^\s<>\"')\]}|\\]+")


# ------------------------------------------------------------------ dead links
def links_of(path):
    """[(where it is, what it points to)] for a Word file, a deck, a workbook, a page, or a text file."""
    out, suf = [], path.suffix.lower()
    if suf in (".docx", ".pptx", ".xlsx"):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                m = re.search(r"(?:word|ppt/slides|ppt/notesSlides|xl/worksheets)/_rels/(\w+?)\.xml\.rels$", n)
                if not m:
                    continue
                where = re.sub(r"slide(\d+)$", r"slide \1", re.sub(r"notesSlide(\d+)$", r"the notes of slide \1", re.sub(r"^document$", "the document", m.group(1))))
                for r in ET.fromstring(z.read(n)).iter(REL):
                    if r.get("TargetMode") == "External" and r.get("Type", "").endswith("/hyperlink"):
                        out.append((where, r.get("Target") or ""))
            if suf == ".docx":
                x = z.read("word/document.xml").decode("utf-8", "replace")
                marks = set(re.findall(r'<w:bookmarkStart\b[^>]*w:name="([^"]+)"', x))
                out += [("the document", "#" + html.unescape(a)) for a in re.findall(r'<w:hyperlink\b[^>]*w:anchor="([^"]+)"', x) if a not in marks]
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            found = re.findall(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)", line) + [html.unescape(h) for h in re.findall(r"""href=["']([^"']+)["']""", line)]
            out += [(f"line {n}", u) for u in dict.fromkeys(found + [u.rstrip(".,;:") for u in URL.findall(line) if not any(u.rstrip(".,;:") in f for f in found)])]
    return out


def newer(p):
    """A later version of P beside it (gds-v3.docx for gds-v2.docx), or None."""
    m = VER.search(p.stem)
    if not m or not p.parent.is_dir():
        return None
    key = lambda s: tuple(int(x) for x in s.split("."))  # noqa: E731
    best = None
    for q in p.parent.iterdir():
        k = VER.search(q.stem)
        if q.suffix.lower() == p.suffix.lower() and k and q.stem[:k.start()].lower() == p.stem[:m.start()].lower() and key(k.group(1)) > key(best[0] if best else m.group(1)):
            best = (k.group(1), q)
    return best[1] if best else None


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def private_host(host):
    import ipaddress
    try:
        return any(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in socket.getaddrinfo(host, None))
    except (OSError, ValueError):
        return False


def ask(url, timeout):
    """(state, why): ok, moved, sign-in, dead, or unknown. Only the headers are asked for, and no cookie or password is sent."""
    opener = urllib.request.build_opener(_Stay)
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "Mozilla/5.0 (link check)", "Accept": "*/*"})
            with opener.open(req, timeout=timeout) as r:
                return "ok", str(r.status)
        except urllib.error.HTTPError as e:
            if e.code in (301, 308):
                return "moved", f"now at {urllib.parse.urljoin(url, e.headers.get('Location') or '')}"
            if e.code in (302, 303, 307):
                return "ok", "it sends you on, as sign-in pages and short links do"
            if e.code in (401, 403, 407):
                return "sign-in", f"it wants a sign-in, or won't answer a program ({e.code})"
            if e.code in (404, 410):
                if method == "HEAD":
                    continue
                return "dead", f"not found ({e.code})"
            if method == "HEAD":
                continue
            return "unknown", f"the site answered {e.code}"
        except urllib.error.URLError as e:
            if isinstance(e.reason, socket.gaierror):
                return "dead", "no such site"
            return "unknown", f"no answer ({str(e.reason)[:60]})"
        except (OSError, ValueError) as e:
            return "unknown", f"no answer ({str(e)[:60]})"
    return "unknown", "no clear answer"


def cmd_links(argv):
    net, timeout = desk.flag(argv, "--net"), desk.number(desk.opt(argv, "--timeout", "10"), "--timeout", 1, 60)
    if not argv or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-links check FILE... [--net]")
    bad = unsure = total = web = 0
    cache = {}
    for name in argv:
        p = pathlib.Path(name).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {name}")
        if p.suffix.lower() == ".pdf":
            raise desk.Fail(f"{p.name}: check the Word file or the deck it was made from")
        try:
            rows = links_of(p)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError) as e:
            raise desk.Fail(f"{p.name} can't be read ({type(e).__name__})")
        said = []
        for where, u in rows:
            total += 1
            if re.match(r"(?i)https?:", u):
                web += 1
                host = urllib.parse.urlparse(u).hostname or ""
                if not net:
                    continue
                if u not in cache:
                    cache[u] = ("unknown", "an address on a private network, so Kit didn't ask it") if private_host(host) else ask(u, timeout)
                st, why = cache[u]
                if st == "dead":
                    said.append((0, f"DEAD, {where}: {u}: {why}"))
                elif st == "moved":
                    said.append((1, f"moved, {where}: {u}: {why}"))
                elif st in ("sign-in", "unknown"):
                    said.append((2, f"check it yourself, {where}: {u}: {why}"))
            elif re.match(r"(?i)(?:mailto|tel|sms|callto|javascript|data):", u):
                continue
            elif u.startswith("#"):
                if p.suffix.lower() == ".docx":
                    said.append((0, f"DEAD, {where}: a link to a place in the document that's gone ({u})"))
                elif p.suffix.lower() in (".md", ".markdown"):
                    heads = {re.sub(r"[^\w\- ]", "", re.sub(r"[*_`]", "", h).strip().lower()).replace(" ", "-")
                             for h in re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*$", p.read_text(encoding="utf-8", errors="replace"))}
                    if u[1:].lower() not in heads and re.sub(r"-\d+$", "", u[1:].lower()) not in heads:
                        said.append((0, f"DEAD, {where}: no heading {u}"))
            else:
                raw = urllib.parse.unquote(re.sub(r"^file:/{2,3}(?=[A-Za-z]:|/)", "/" if os.name != "nt" else "", u.split("#")[0].split("?")[0])).replace("\\", "/")
                raw = re.sub(r"^//(?=[^/])", "//", re.sub(r"^/{2,}(?=[^/])", "/", raw)) if os.name != "nt" else raw
                q = pathlib.Path(raw)
                q = q if q.is_absolute() else p.parent / q
                if not raw:
                    continue
                if not q.exists():
                    n = newer(q)
                    said.append((0, f"DEAD, {where}: {raw}: the file isn't there" + (f"; {n.name} is" if n else "")))
                elif newer(q):
                    said.append((1, f"old version, {where}: {raw}: {newer(q).name} is beside it"))
        print(f"{p.name}: {desk.plural(len(rows), 'link')}" + ("" if said else ", nothing wrong found"))
        for rank, s in sorted(set(said)):
            bad += rank < 2
            unsure += rank == 2
            print(f"  - {s}")
    if web and not net:
        print(f"{desk.plural(web, 'web link')} not opened: add --net to ask each site (headers only; nothing of yours is sent).")
    elif unsure:
        print(f"{unsure} to check yourself.")
    return 1 if bad else 0


# ------------------------------------------------------------------ a deck on one page
def shown_slides(path):
    """[(number as shown, title, points, notes)] for the slides that aren't hidden, and how many are."""
    import kit_doctext as dtx
    out, hidden = [], 0
    with zipfile.ZipFile(path) as z:
        for n, part in enumerate(dtx.slide_parts(z), 1):
            root = ET.fromstring(z.read(part))
            if (root.get("show") or "1").lower() in ("0", "false"):
                hidden += 1
                continue
            title, points = "", []
            for sp in root.iter(dtx.PML + "sp"):
                cnv = sp.find(f"{dtx.PML}nvSpPr/{dtx.PML}cNvPr")
                if cnv is not None and (cnv.get("hidden") or "0").lower() in ("1", "true"):
                    continue                    # a shape that's hidden on the slide stays off the handout too
                ph = sp.find(f"{dtx.PML}nvSpPr/{dtx.PML}nvPr/{dtx.PML}ph")
                kind = ph.get("type") if ph is not None else None
                if kind in ("sldNum", "dt", "ftr"):
                    continue
                paras = [t for t in (dtx._apara(p) for p in sp.iter(dtx.DML + "p")) if t]
                if kind in ("title", "ctrTitle") and not title:
                    title = " ".join(paras)
                else:
                    points += paras
            out.append((n, title, points, dtx.slide_notes(z, part)))
    return out, hidden


def cmd_handout(argv):
    write, words = desk.flag(argv, "--write"), desk.number(desk.opt(argv, "--words", "430"), "--words", 100, 900, True)
    if len(argv) != 1:
        raise desk.Fail("kit-onepager handout DECK.pptx [--write] [--words 430]")
    p = pathlib.Path(argv[0]).expanduser()
    if not p.is_file() or p.suffix.lower() != ".pptx":
        raise desk.Fail("a deck is a .pptx file")
    try:
        slides, hidden = shown_slides(p)
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise desk.Fail(f"{p.name} can't be read as a deck")
    if not slides:
        raise desk.Fail("every slide in it is hidden")
    name = slides[0][1] or p.stem
    body = [s for s in slides[1:] if s[1] or s[2] or s[3]] or slides
    body = [s for s in body if not re.match(r"(?i)^(?:agenda|contents|questions\??|q ?& ?a|thank you|thanks|appendix|discussion)\W*$", s[1] or "")] or body
    share = max(8, (words - 25) // max(1, len(body)))
    left, out = 0, []
    for n, title, points, notes in body:
        got, used = [], len((title or "").split())
        note = desk_sentences(notes)[:1]
        for t in points + note:
            t = " ".join(t.split())
            w = len(t.split())
            if used + w > share and got:
                left += 1
                continue
            if w > share:
                t = " ".join(t.split()[:max(6, share - used)]) + " ..."
                w = share
            if t not in got:
                got.append(t)
                used += w
        out.append((n, title or f"Slide {n}", got))
    md = [f"# {name}", ""]
    for n, title, got in out:
        md += [f"**{title}**" + (": " + "; ".join(g.rstrip(".;") for g in got) + "." if got else "")
               + f" (slide {n})", ""]
    md.append(f"_From {p.name}, {kd.fmt(kd.today())}._")
    text = "\n".join(md) + "\n"
    print(text, end="")
    note = [f"{desk.plural(hidden, 'hidden slide')} left out, notes and all" if hidden else "", f"{desk.plural(left, 'more point')} didn't fit" if left else "",
            "the first sentence of each slide's notes is on it: read it before you hand it out" if any(s[3] for s in body) else ""]
    print("\n(" + "; ".join(x for x in note if x) + ")" if any(note) else "", end="\n" if any(note) else "")
    if write:
        f = p.with_name(f"{p.stem}-handout.html")
        k = 1
        while f.exists():
            k += 1
            f = p.with_name(f"{p.stem}-handout-{k}.html")
        f.write_text(desk.page(name, "".join(f"<p><strong>{desk.esc(t)}</strong>{': ' + desk.esc('; '.join(g.rstrip('.;') for g in got)) + '.' if got else ''} "
                                             f'<span class="small">(slide {n})</span></p>' for n, t, got in out)
                               + f'<p class="small">From {desk.esc(p.name)}, {kd.fmt(kd.today())}.</p>', "body{font-size:11.5pt;line-height:1.35}p{margin:.35rem 0}@media print{body{font-size:11pt}}"),
                     encoding="utf-8")
        print(f"Saved {f.name} beside the deck.")
    return 0


def desk_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text or "") if s.strip()]


# ------------------------------------------------------------------ one decision, three lengths
PARTS = (("context", ("context", "problem", "background", "issue", "situation")), ("decision", ("decision", "decision outcome", "we decided", "outcome")),
         ("options", ("options", "alternatives", "considered options", "options considered")), ("why", ("rationale", "decision drivers", "justification", "reasons")),
         ("cons", ("consequences", "implications", "trade-offs", "tradeoffs", "impact")), ("revisit", ("revisit when", "review date", "revisit")))


def adr_facts(op, path):
    lines = op.read_doc(path)
    secs = op.sections(lines, path.suffix.lower() not in (".md", ".markdown", ".docx"))
    pairs = op.kv_pairs(secs)
    ti = op.title_index(secs)
    title = secs[ti].label if ti is not None else path.stem
    out, used = {}, {ti} if ti is not None else set()
    for key, words in PARTS:
        idx = next((i for w in words for i, s in enumerate(secs) if i not in used and re.sub(r"^[\d.\s]+", "", s.label).strip().lower().startswith(w)), None)
        out[key] = op.items(op.with_children(secs, idx), 8) if idx is not None else []
        if idx is not None:
            used.add(idx)
        elif op.kv_get(pairs, list(words)):
            out[key] = [op.clean(op.kv_get(pairs, list(words))[0])]
    st = op.kv_get(pairs, ["status"])
    si = next((i for i, s in enumerate(secs) if s.label.strip().lower() == "status"), None)
    out["status"] = op.clean(st[0]) if st else (op.items(op.with_children(secs, si), 1) or [""])[0] if si is not None else ""
    when = op.kv_get(pairs, ["date", "decided", "decision date"])
    out["date"] = op.clean(when[0]) if when else ""
    return title, out


def fit(items, words):
    got, n = [], 0
    for t in items:
        for s in desk_sentences(t):
            w = len(s.split())
            if n + w > words and got:
                return got
            got.append(s if w <= words else " ".join(s.split()[:words]) + " ...")
            n += w
    return got


def cmd_lengths(op, argv):
    write = desk.flag(argv, "--write")
    if len(argv) != 1:
        raise desk.Fail("kit-onepager lengths ADR.md [--write]")
    p = pathlib.Path(argv[0]).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {argv[0]}")
    title, f = adr_facts(op, p)
    if not f["decision"]:
        raise desk.Fail(f"{p.name} has no Decision section to work from")
    gaps = [n for n, k in (("why it was needed (Context)", "context"), ("the consequences", "cons"), ("the options considered", "options")) if not f[k]]
    end = lambda t: t if re.search(r"[.!?]$|\.\.\.$", t) else t + "."  # noqa: E731
    say = [" ".join(end(s) for s in fit(f[k], n)) for k, n in (("context", 26), ("decision", 30), ("cons", 22)) if f[k]]
    short = " ".join(say)
    secs = max(5, round(len(short.split()) / 2.5))
    page = [f"## A page: {title}", ""]
    if f["status"] or f["date"]:
        page += [", ".join(x for x in (f"Status: {f['status']}" if f["status"] else "", f["date"]) if x), ""]
    for head, k, n in (("Why it came up", "context", 90), ("What we decided", "decision", 90), ("Why this one", "why", 70), ("What else we looked at", "options", 70),
                       ("What it means", "cons", 90), ("When we'd look again", "revisit", 40)):
        if f[k]:
            page += [f"**{head}.** " + " ".join(end(s) for s in fit(f[k], n)), ""]
    text = "\n".join([f"# {title}, at three lengths", "", f"## Thirty seconds (about {secs} s aloud)", "", short, ""] + page + ["## The full record", "", f"[{p.name}]({urllib.parse.quote(p.name)})", ""])
    print(text, end="")
    if gaps:
        print(f"(The record doesn't state {', '.join(gaps)}, so the short versions don't either.)")
    if write:
        out = p.with_name(f"{p.stem}-three-lengths.md")
        if out.exists():
            raise desk.Fail(f"{out.name} is already there; move it first")
        out.write_text(text, encoding="utf-8")
        print(f"Saved {out.name} beside it.")
    return 0


# ------------------------------------------------------------------ a lesson from a finished design
def cmd_lesson(kp, argv):
    write, force, change = desk.flag(argv, "--write"), desk.flag(argv, "--force"), desk.many(argv, "--change")
    if len(argv) != 1:
        raise desk.Fail('kit-patterns lesson DOC [--change "WHAT YOU\'D DO DIFFERENTLY"]... [--write]')
    doc = pathlib.Path(argv[0]).expanduser()
    if not doc.is_file():
        raise desk.Fail(f"no file {argv[0]}")
    ok = (kp.approval(doc) or {}).get("verdict") == "approved"
    if not ok and not force:
        raise desk.Fail(f"{doc.name} isn't recorded as signed off (kit-signoff); --force makes the talk anyway, marked so")
    try:
        card = kp.build(doc, None)
    except SystemExit as e:
        raise desk.Fail(str(e))
    f = card["fields"]

    def points(*keys, n=4):
        rows = [f"- {t} [§{s}]" for k in keys for t, s in f.get(k) or []][:n]
        return rows or ["- (the document doesn't say: tell it from memory, or leave it out)"]
    plan = [("0:00", 3, "The problem", points("problem", "context"), "Start with who it hurt, before any design."),
            ("3:00", 3, "What we had to meet", points("targets", n=5), "Pick the one number that shaped everything."),
            ("6:00", 6, "The choice", points("decisions", "solution", n=5), "Say what you turned down, and the moment you knew."),
            ("12:00", 3, "What could still go wrong", points("risks"), "One risk, told honestly, is worth more than the list."),
            ("15:00", 2, "What I'd change", [f"- {c}" for c in change] or ["- (yours to say: --change \"WHAT YOU'D DO DIFFERENTLY\")"], "Nobody else in the room can tell this part."),
            ("17:00", 3, "Questions", ["- Where would this design be the wrong answer?", "- What would you have asked us at the review?"], "")]
    out = [f"# {card['name']}: a 20-minute talk for the team", "", f"From {doc.name}" + (f", version {card['version']}" if card["version"] else "") + (", signed off" if ok else ", NOT recorded as signed off") + ".", ""]
    for at, mins, head, rows, tip in plan:
        out += [f"## {at}  {head} ({mins} min)", ""] + rows + ([f"\n_{tip}_"] if tip else []) + [""]
    out.append("Every line with a section mark is the document's own. One slide a part is plenty.")
    text = "\n".join(out) + "\n"
    print(text, end="")
    if write:
        path = doc.with_name(f"{doc.stem}-team-talk.md")
        if path.exists():
            raise desk.Fail(f"{path.name} is already there; move it first")
        path.write_text(text, encoding="utf-8")
        print(f"Saved {path.name} beside it.")
    return 0
