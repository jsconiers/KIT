"""kit_author_rights: rights and permissions, pace, signing, and the brief (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import sys
import zipfile

from kit_author_base import (
    SHARED_CODE, CHAPTER, CONFIG, DIR, Fail, MS_SUFFIXES, PACE, RIGHTS, SHARED, fmt, jload, opt, parse_day, slug, today, write,
)
from kit_author_books import books, checklist, find_book
from kit_author_royalties import ledger
from kit_author_readers import readers_brief
from kit_author_blurbs import blurbs_brief
from kit_author_audio import manuscripts, read_text, the_manuscript
from kit_author_freeze import labelled
import kit_logs

# Each translation's quotation limit without written permission, from the publisher's own notice, checked 21-Dec-2026:
# (verses, the share of the work's text it may reach, the publisher, the page). A notice changes (the ESV's and the
# NKJV's both went from 1,000 verses and half the work to 500 and a quarter), so check it before print;
# author/rights/limits.json may add a translation or override one: {"ABBR": {"verses": N, "share": 0.25, "by": "..."}}.
LIMITS = {
    "NIV": (500, 0.25, "Biblica", "biblica.com/permissions"),
    "ESV": (500, 0.25, "Crossway", "crossway.org/rights-and-permissions/esv"),
    "NKJV": (500, 0.25, "HarperCollins Christian (Thomas Nelson)", "harpercollinschristian.com/permissions"),
    "NLT": (500, 0.25, "Tyndale", "tyndale.com/permissions"),
    "MSG": (500, 0.25, "NavPress (through Tyndale)", "NavPress's notice, granted through Tyndale"),
    "NASB": (1000, 0.50, "The Lockman Foundation", "lockman.org, Permission to Quote"),
    "CSB": (1000, 0.50, "Holman Bible Publishers", "the CSB's own copyright page"),
}
PUBLIC_DOMAIN = {"KJV": "public domain in the US (Crown copyright in the UK, where Cambridge University Press's terms "
                        "apply)", "ASV": "public domain", "WEB": "public domain", "YLT": "public domain",
                 "DRA": "public domain", "BSB": "public domain (dedicated by its publisher)"}
TRANSLATION_NAMES = {"new international version": "NIV", "english standard version": "ESV",
                     "new king james version": "NKJV", "new living translation": "NLT", "the message": "MSG",
                     "new american standard bible": "NASB", "christian standard bible": "CSB",
                     "king james version": "KJV", "authorized version": "KJV", "american standard version": "ASV",
                     "new revised standard version": "NRSV", "revised standard version": "RSV",
                     "amplified bible": "AMP", "world english bible": "WEB", "berean standard bible": "BSB",
                     "legacy standard bible": "LSB", "new english translation": "NET"}
ABBRS = ("NIV|NIrV|NIRV|ESV|NKJV|KJV|NLT|MSG|NASB(?:1995|95|2020)?|CSB|HCSB|NRSVUE|NRSV|RSV|AMPC|AMP|NET|CEV|GNT|GNB|"
         "TLB|ASV|WEB|BSB|LSB|NCV|ERV|NABRE|NAB|NJB|JB|ISV|TPT|MEV|YLT|DRA|CJB|TEV|Phillips")
BOOKNAMES = """genesis gen ge gn exodus exod exo ex leviticus lev le lv numbers num nu nm deuteronomy deut dt joshua josh
jos judges judg jdg ruth ru samuel sam sa kings kgs ki chronicles chron chr ezra ezr nehemiah neh ne esther esth est
job jb psalms psalm ps psa pss proverbs prov pr prv ecclesiastes eccl eccles ecc qoh song songs sos isaiah isa is
jeremiah jer je lamentations lam la ezekiel ezek eze daniel dan da hosea hos ho joel jl amos am obadiah obad ob jonah
jon micah mic nahum nah habakkuk hab zephaniah zeph zep haggai hag zechariah zech zec malachi mal matthew matt mt
mark mk mr luke lk lu john jn jhn acts ac romans rom ro rm corinthians cor co galatians gal ga ephesians eph philippians
phil php colossians col thessalonians thess th timothy tim ti titus tit philemon philem phm hebrews heb james jas jm
peter pet pe pt jude jud revelation rev re""".split()
REF = re.compile(r"(?<![A-Za-z])((?:[1-3]|I{1,3})\s?)?([A-Z][a-z]{1,14})\.?(?:\s+of\s+Solomon)?\s+(\d{1,3}):(\d{1,3})"
                 r"(?:\s?[-\u2013\u2014]\s?(\d{1,3})(?::(\d{1,3}))?)?")
TAG = re.compile(r"^[\s,;(]*\b(" + ABBRS + r")\b", re.I)
RIGHTS_STATUS = ("to-check", "needs-permission", "requested", "granted", "public-domain", "fair-use", "own", "licensed",
                 "removed", "not-in-it-now")
CLEAR = ("granted", "public-domain", "fair-use", "own", "licensed", "removed", "not-in-it-now")
USE_OF = {"ebook": "ebook", "pdf": "ebook", "paperback": "print", "hardcover": "print", "audio": "audio"}


def limits():
    out = {k: {"verses": v, "share": sh, "by": by, "source": src} for k, (v, sh, by, src) in LIMITS.items()}
    mine = jload(RIGHTS / "limits.json", {})
    for k, v in (mine.items() if isinstance(mine, dict) else []):
        if isinstance(v, dict) and v.get("verses"):
            out[k.upper()] = {"verses": int(v["verses"]), "share": float(v.get("share") or 0.25),
                              "by": str(v.get("by") or "your limits.json"), "source": "author/rights/limits.json"}
    return out


def tag_of(raw):
    t = raw.upper()
    return {"NIRV": "NIrV", "NASB1995": "NASB", "NASB95": "NASB", "NASB2020": "NASB", "GNB": "GNT",
            "PHILLIPS": "Phillips"}.get(t, t)


def default_translation(text):
    m = re.search(r"(?i)scripture\s+(?:quotations?|taken|is taken|references?)[^.]{0,120}?(?:from|in)\s+(?:the\s+)?"
                  r"(?:holy\s+bible,?\s+)?([a-z ]{5,40}?(?:version|translation|bible|message))", text)
    if m:
        name = " ".join(m.group(1).lower().split())
        for full, ab in TRANSLATION_NAMES.items():
            if full in name:
                return ab
    m = re.search(r"(?i)unless otherwise (?:noted|indicated|marked)[^.]{0,80}?\b(" + ABBRS + r")\b", text)
    return tag_of(m.group(1)) if m else ""


def words_in(t):
    return len(re.findall(r"[A-Za-z0-9\u00c0-\u024f]+(?:['\u2019-][A-Za-z0-9\u00c0-\u024f]+)*", t))


def quoted_before(text, at):
    """The words of the quotation that closes just before position at in text, or None."""
    head = text[:at].rstrip(" (\u00a0\u2014\u2013-")
    if not head or head[-1] not in "\u201d\"'\u2019":
        if not (len(head) > 1 and head[-1] in ".,;!?" and head[-2] in "\u201d\""):
            return None
    close = head.rstrip(".,;!?")
    q = close[-1]
    opener = {"\u201d": "\u201c", "\u2019": "\u2018"}.get(q, q)
    start = close.rfind(opener, 0, len(close) - 1)
    if start < 0:
        return None
    return close[start + 1:-1]


def scan_rights(path, translation=""):
    """{"words", "default", "bible": {ABBR: {verses, refs, words, about}}, "items": [...]} from a manuscript."""
    import hashlib as _h
    path = pathlib.Path(os.path.expanduser(str(path)))
    paras = labelled(path)
    raw = path.read_text(encoding="utf-8", errors="replace") if path.suffix.lower() != ".docx" else \
        "\n\n".join(t for _, _, t in paras)
    total = sum(words_in(t) for _, _, t in paras)
    default = translation.upper() if translation else default_translation(raw)
    bible, items = {}, []
    names = set(BOOKNAMES)

    def item(kind, where, text, extra=""):
        fp = _h.sha1(re.sub(r"\W+", " ", text.lower()).strip().encode("utf-8")).hexdigest()[:16]
        if any(i["fingerprint"] == fp for i in items):
            return
        items.append({"kind": kind, "where": where, "text": " ".join(text.split())[:160], "words": words_in(text),
                      "fingerprint": fp, "attribution": extra})

    blocks = []
    if path.suffix.lower() != ".docx":            # block quotes (">" lines) keep their line breaks
        chapter = "the opening"
        for para in re.split(r"\n\s*\n", raw):
            lines = [ln for ln in para.strip().splitlines() if ln.strip()]
            if not lines:
                continue
            m = re.match(r"^#{1,6}\s+(.*)$", lines[0])
            if m or (len(lines[0]) <= 80 and CHAPTER.match(lines[0])):
                chapter = (m.group(1) if m else lines[0]).strip()[:80]
                continue
            if all(ln.lstrip().startswith(">") for ln in lines):
                blocks.append((chapter, [ln.lstrip()[1:].strip() for ln in lines]))
    block_text = {" ".join(" ".join(b).split()) for _, b in blocks}
    for chapter, n, text in paras:
        where = f"{chapter}, paragraph {n}"
        in_block = text.lstrip("> ").strip() in block_text or text.startswith(">")
        bible_spans = []
        for m in REF.finditer(text):
            name = m.group(2).lower()
            if name not in names:
                continue
            tag = TAG.match(text[m.end():m.end() + 14])
            quoted = quoted_before(text, m.start())
            if not (tag or quoted is not None or in_block):
                continue
            ab = tag_of(tag.group(1)) if tag else (default or "unknown")
            v1, v2, v3 = int(m.group(4)), m.group(5), m.group(6)
            about = False
            if v3:                      # across chapters: the verses of the last one, and one for the start
                verses, about = int(v3) + 1, True
            elif v2:
                verses = max(1, int(v2) - v1 + 1)
            else:
                verses = 1
            qw = words_in(quoted) if quoted is not None else (words_in(text) if in_block else 25 * verses)
            e = bible.setdefault(ab, {"verses": 0, "refs": 0, "words": 0, "about": False})
            e["verses"] += verses
            e["refs"] += 1
            e["words"] += qw
            e["about"] = e["about"] or about or quoted is None and not in_block
            bible_spans.append((m.start(), m.end()))
        if bible_spans:
            continue
        for m in re.finditer(r"[\u201c\"]([^\u201c\u201d\"]{40,}?)[\u201d\"]", text):
            q = m.group(1)
            if words_in(q) < 25:
                continue
            after = text[m.end():m.end() + 70]
            att = re.match(r"^\s*[\u2014\u2013-]+\s*([^.;\u201c\"]{3,60})", after)
            item("quotation", where, q, att.group(1).strip() if att else "")
    for chapter, lines in blocks:
        joined = " ".join(lines)
        if REF.search(joined) and any(x.group(2).lower() in names for x in REF.finditer(joined)):
            continue
        att = ""
        if lines and re.match(r"^[\u2014\u2013-]+\s*\S", lines[-1]):
            att, lines = lines[-1].lstrip("\u2014\u2013- ").strip(), lines[:-1]
        short = [ln for ln in lines if len(ln) <= 60]
        if len(lines) >= 2 and len(short) >= max(2, int(len(lines) * 0.75)):
            item("song or poem", chapter, " / ".join(lines), att)
        elif words_in(" ".join(lines)) >= 25:
            item("quotation", chapter, " ".join(lines), att)
    imgs = []
    if path.suffix.lower() == ".docx":
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            imgs = [(m.group(2) or m.group(1) or "an image") for m in
                    re.finditer(r'<wp:docPr[^>]*?name="([^"]*)"(?:[^>]*?descr="([^"]*)")?', xml)]
        except (KeyError, zipfile.BadZipFile, OSError):
            imgs = []
        for k, name in enumerate(imgs, 1):
            item("image", f"image {k}", html.unescape(name) + f" (image {k})")
    else:
        for chapter, n, text in paras:
            for m in re.finditer(r"!\[([^\]]*)\]\(([^)\s]+)", text):
                item("image", f"{chapter}, paragraph {n}", (m.group(1) or pathlib.Path(m.group(2)).name)
                     + f" ({pathlib.Path(m.group(2)).name})")
    return {"words": total, "default": default, "bible": bible, "items": items}


def rights_path(b):
    return RIGHTS / f"{slug(b['title'])}.json"


def rights_log(b):
    d = jload(rights_path(b), {})
    d.setdefault("items", [])
    d.setdefault("bible", {})
    return d


def bible_lines(bible, total):
    lim, out = limits(), []
    for ab, e in sorted(bible.items(), key=lambda kv: -kv[1]["verses"]):
        share = e["words"] / total if total else 0
        vv = f"{'about ' if e['about'] else ''}{e['verses']} verse{'s' if e['verses'] != 1 else ''}"
        if ab in PUBLIC_DOMAIN:
            out.append((False, f"{ab}: {vv} ({PUBLIC_DOMAIN[ab]})"))
        elif ab in lim:
            L = lim[ab]
            over = []
            if e["verses"] > L["verses"]:
                over.append(f"over {L['verses']} verses")
            if share >= L["share"]:
                over.append(f"{share:.0%} of the text, at or over its {L['share']:.0%}")
            note = (f"over its limit ({'; '.join(over)}): written permission from {L['by']} is needed" if over else
                    f"within {L['by']}'s limit of {L['verses']} verses and under {L['share']:.0%} of the text "
                    f"({share:.0%}); the copyright notice still goes on the copyright page")
            out.append((bool(over), f"{ab}: {vv}, {note}"))
        elif ab == "unknown":
            out.append((True, f"{vv} quoted with no translation named: tag them, or scan with --translation"))
        else:
            out.append((True, f"{ab}: {vv}, {share:.0%} of the text; its limit isn't in Kit's table: check the "
                              "publisher's notice (or add it to author/rights/limits.json)"))
    return out


def grant_flags(b, it, logs):
    """[why] a use outside the grant, or a grant missing for an item granted for another book."""
    out = []
    g = it.get("grant")
    if it.get("status") == "granted" and g:
        uses = {u.strip().lower() for u in (g.get("uses") or "").split(",") if u.strip()}
        if uses:
            need = {USE_OF.get(f, f) for f in b.get("formats") or []}
            missing = sorted(need - uses)
            if missing:
                out.append(f"the grant covers {', '.join(sorted(uses))}; the book is also {', '.join(missing)}")
        langs = {x.strip().lower() for x in (g.get("languages") or "").split(",") if x.strip()}
        lang = (b.get("language") or "English").lower()
        if langs and lang not in langs:
            out.append(f"the grant is for {g['languages']}; the book is in {b.get('language') or 'English'}")
        if g.get("edition") and b.get("edition") and g["edition"].lower() != b["edition"].lower():
            out.append(f"the grant is for the {g['edition']} edition; this is the {b['edition']}")
        exp = dt.date.fromisoformat(g["expires"]) if g.get("expires") else None
        if exp and exp < today():
            out.append(f"the grant expired {fmt(exp)}")
        elif exp and b.get("launch") and exp < dt.date.fromisoformat(b["launch"]):
            out.append(f"the grant expires {fmt(exp)}, before the launch {fmt(b['launch'])}")
    elif it.get("status") not in CLEAR:
        for title, other in logs:
            if title == b["title"]:
                continue
            for o in other["items"]:
                if o["fingerprint"] == it["fingerprint"] and o.get("status") == "granted":
                    out.append(f"granted for {title}, not for this book: a permission is for the book it names")
    return out


def all_logs(d):
    return [(b["title"], rights_log(b)) for b in d["books"] if rights_path(b).exists()]


def rights_summary(b, log, logs):
    """(lines, how many need attention)."""
    lines, n = [], 0
    for urgent, line in bible_lines(log["bible"], log.get("words") or 0):
        n += urgent
        lines.append(("! " if urgent else "  ") + line)
    for it in log["items"]:
        flags = grant_flags(b, it, logs)
        open_ = it.get("status", "to-check") not in CLEAR
        n += open_ or bool(flags)
        g = it.get("grant") or {}
        terms = ""
        if it.get("status") == "granted" and g:
            terms = " — from " + g.get("from", "?") + "".join(
                f"; {k} {g[k]}" for k in ("edition", "uses", "languages", "territory") if g.get(k)) + (
                f"; expires {fmt(g['expires'])}" if g.get("expires") else "")
        lines.append(f"{'! ' if open_ or flags else '  '}{it['id']} {it['kind']} ({it['where']}): "
                     f"\u201c{it['text'][:70]}{'…' if len(it['text']) > 70 else ''}\u201d"
                     + (f" — {it['attribution']}" if it.get("attribution") else "")
                     + f" [{it.get('status', 'to-check')}]{terms}")
        for f in flags:
            lines.append(f"      ! {f}")
    return lines, n


def cmd_rights(argv):
    argv = list(argv)
    if argv and argv[0] == "limits":
        lim = limits()
        print("Quotation limits without written permission (the publisher's notice; check it before print):")
        for ab, L in sorted(lim.items()):
            print(f"  {ab:<5} {L['verses']:>5} verses, under {L['share']:.0%} of the work's text, and not a whole book "
                  f"({L['by']}; {L['source']})")
        for ab, why in sorted(PUBLIC_DOMAIN.items()):
            print(f"  {ab:<5} {why}")
        return 0
    note, frm = opt(argv, "--note"), opt(argv, "--from")
    terms = {k: opt(argv, f"--{k}") for k in ("edition", "uses", "languages", "territory", "expires")}
    translation, wr = opt(argv, "--translation"), "--write" in argv
    argv = [a for a in argv if a != "--write"]
    d = books()
    logs = all_logs(d)
    if not argv:
        if not logs:
            print('No rights logs yet: kit-author rights "TITLE" scan MANUSCRIPT --write')
            return 0
        for title, log in logs:
            b = find_book(d, title)
            _lines, n = rights_summary(b, log, logs)
            print(f"{title}: {len(log['items'])} item(s), {len(log['bible'])} translation(s); "
                  + (f"{n} to clear" if n else "all clear") + (f" before the launch {fmt(b['launch'])}"
                                                               if n and b.get("launch") else ""))
        return 0
    acts = ("scan", "set", "grant")
    i = next((k for k, a in enumerate(argv) if a in acts), None)
    title = " ".join(argv[:i] if i is not None else argv)
    b = find_book(d, title)
    log = rights_log(b)
    if i is None:
        if not log["items"] and not log["bible"]:
            print(f'{b["title"]}: no rights log yet (kit-author rights "{b["title"][:40]}" scan MANUSCRIPT --write)')
            return 0
        lines, n = rights_summary(b, log, logs)
        sc = log.get("scanned", {})
        print(f"{b['title']}: rights and permissions" + (f" (scanned {fmt(sc['date'])} from {sc.get('file', '')}, "
                                                          f"{log.get('words', 0):,} words)" if sc else "")
              + (f"; {n} to clear" if n else "; all clear"))
        print("\n".join(lines))
        return 0
    act, rest = argv[i], argv[i + 1:]
    if act == "scan":
        if len(rest) != 1:
            raise Fail(f'kit-author rights "{b["title"][:40]}" scan MANUSCRIPT [--translation NIV] [--write]')
        found = scan_rights(rest[0], translation or "")
        old = {it["fingerprint"]: it for it in log["items"]}
        nxt = max([int(it["id"][1:]) for it in log["items"]] + [0])
        items, seen = [], set()
        for it in found["items"]:
            prev = old.get(it["fingerprint"])
            if prev:
                prev.update(where=it["where"], text=it["text"], words=it["words"])
                if prev.get("status") == "not-in-it-now":
                    prev["status"] = prev.get("was", "to-check")
                items.append(prev)
            else:
                nxt += 1
                items.append(dict(it, id=f"R{nxt}", status="to-check"))
            seen.add(it["fingerprint"])
        gone = [dict(it, was=it.get("status", "to-check"), status="not-in-it-now") for fp, it in old.items()
                if fp not in seen and it.get("status") != "not-in-it-now"]
        new_log = {"book": b["title"], "words": found["words"], "default": found["default"], "bible": found["bible"],
                   "items": items + gone + [it for fp, it in old.items() if fp not in seen
                                            and it.get("status") == "not-in-it-now"],
                   "scanned": {"file": pathlib.Path(rest[0]).name, "date": today().isoformat()}}
        lines, n = rights_summary(b, new_log, [(t, lg) for t, lg in logs if t != b["title"]] + [(b["title"], new_log)])
        print(f"{b['title']}: {found['words']:,} words; Scripture "
              + (f"in the {found['default']} unless tagged" if found["default"] else "translation not named")
              + f"; {len(found['items'])} quotation(s), song(s) or poem(s), and image(s)"
              + (f"; {len(gone)} no longer in it" if gone else ""))
        print("\n".join(lines))
        if wr:
            write(rights_path(b), json.dumps(new_log, indent=1, ensure_ascii=False) + "\n")
            print(f"Kept in {rights_path(b)}" + (f": {n} to clear." if n else "."))
        else:
            print("Read-only: --write keeps it in the rights log (a decision already made stays).")
        return 0
    if not rest:
        raise Fail(f'kit-author rights "{b["title"][:40]}" {act} ID ...')
    ident = rest[0].upper()
    it = next((x for x in log["items"] if x["id"] == ident), None)
    if it is None:
        raise Fail(f"no {ident} in {b['title']}'s rights log (kit-author rights \"{b['title'][:40]}\")")
    if act == "set":
        if len(rest) < 2 or rest[1].lower() not in RIGHTS_STATUS:
            raise Fail(f"set {ident} STATUS: one of {', '.join(RIGHTS_STATUS)}")
        if rest[1].lower() == "granted":
            raise Fail(f"a permission granted keeps its terms: kit-author rights \"{b['title'][:40]}\" grant {ident} "
                       "--from WHO [--uses print,ebook] [--expires DATE]")
        it["status"] = rest[1].lower()
        if note:
            it["note"] = note[:300]
    else:
        if not frm:
            raise Fail("grant needs --from (who granted it)")
        g = {"from": frm.strip()[:120], "date": today().isoformat()}
        for k, v in terms.items():
            if v:
                g[k] = parse_day(v).isoformat() if k == "expires" else v.strip()[:120]
        if note:
            g["note"] = note[:300]
        it["status"], it["grant"] = "granted", g
    write(rights_path(b), json.dumps(log, indent=1, ensure_ascii=False) + "\n")
    flags = grant_flags(b, it, all_logs(d))
    print(f"{b['title']}: {ident} {it['status']}" + "".join(f"\n  ! {f}" for f in flags))
    return 0


def rights_brief(mode):
    if mode != "weekly":
        return []
    d = books()
    logs = all_logs(d)
    out = []
    for title, log in logs:
        b = find_book(d, title)
        if not b.get("launch"):
            continue
        days = (dt.date.fromisoformat(b["launch"]) - today()).days
        if not 0 <= days <= 90:
            continue
        _lines, n = rights_summary(b, log, logs)
        if n:
            out.append(f"Rights to clear before print for {title}: {n} (kit-author rights \"{title[:40]}\")")
    return out


def pace_data():
    d = jload(PACE, {"goals": {}})
    d.setdefault("goals", {})
    return d


def count_manuscript(path):
    """(words, chapters found) in a manuscript file, or in a folder of chapter files (each one with 100 words or more
    is a chapter). Chapters in one file: headings or short lines that say "Chapter ...", else its top-level
    headings."""
    path = pathlib.Path(os.path.expanduser(str(path)))
    if path.is_dir():
        files = sorted(f for f in path.iterdir() if f.suffix.lower() in MS_SUFFIXES and not f.name.startswith(("~$", ".")))
        words = chapters = 0
        for f in files:
            w, _ = count_manuscript(f)
            words += w
            chapters += w >= 100
        return words, chapters
    if not path.is_file():
        raise Fail(f"the manuscript isn't there: {path}")
    if path.suffix.lower() == ".docx":
        sys.path.insert(0, str(SHARED))
        import kit_doctext
        blocks = [(b.kind, b.level, b.text) for b in kit_doctext.blocks(path)
                  if b.kind in ("para", "heading", "row", "caption")]
    else:
        blocks = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^(#{1,6})\s+(.*)$", ln)
            if m:
                blocks.append(("heading", len(m.group(1)), m.group(2).strip()))
            elif ln.strip():
                blocks.append(("para", None, ln.strip()))
    words = sum(len(re.findall(r"[A-Za-z0-9\u00c0-\u024f]+(?:['\u2019-][A-Za-z0-9\u00c0-\u024f]+)*", t))
                for _, _, t in blocks)
    named = [t for _, _, t in blocks if len(t) <= 80 and CHAPTER.match(t)]
    if named:
        return words, len(named)
    return words, sum(1 for k, lvl, _ in blocks if k == "heading" and lvl == 1)


def writing_days(start, end):
    """Days from start up to and including end that aren't the rest day."""
    rest = ""
    try:
        sys.path.insert(0, str(SHARED))
        import kit_restday
        rest = kit_restday.Settings(kit_restday.read_config(CONFIG)).day
    except Exception:  # noqa: BLE001 - no rest day set: every day counts
        kit_logs.note()
        rest = ""
    n, d = 0, start
    while d <= end:
        n += not (rest and d.strftime("%A").lower() == rest)
        d += dt.timedelta(days=1)
    return n


def pace_log(g, words):
    t = today().isoformat()
    log = [x for x in g.get("log", []) if x.get("on") != t]
    log.append({"on": t, "words": int(words)})
    g["log"] = sorted(log, key=lambda x: x["on"])[-400:]


def per_day(g, now_words, days, strict=False):
    """Words a day over the last N days, from the kept counts: None until a count at least two days old is there
    (strict: until there's a count from N days ago or before)."""
    t = today()
    past = [x for x in g.get("log", []) if x["on"] < t.isoformat()]
    if not past:
        return None
    since = (t - dt.timedelta(days=days)).isoformat()
    base = [x for x in past if x["on"] <= since]
    if strict and not base:
        return None
    ref = base[-1] if base else past[0]
    span = (t - dt.date.fromisoformat(ref["on"])).days
    if span < 2:
        return None
    return (now_words - ref["words"]) / span


def pace_report(title, g, words=None, log=True):
    """The pace for one goal, counting the manuscript (or taking WORDS) and keeping today's count."""
    found = None
    if words is None and g.get("file"):
        words, found = count_manuscript(g["file"])
    if words is None:
        last = (g.get("log") or [{}])[-1]
        words = last.get("words")
    if words is None:
        raise Fail(f"no count for {title} yet: give --file when you set the goal, or --words N")
    if log:
        pace_log(g, words)
    t, deadline = today(), dt.date.fromisoformat(g["deadline"])
    left = max(0, int(g["target"]) - int(words))
    days = writing_days(t, deadline) if deadline >= t else 0
    need = (left / days) if days else None
    week, month = per_day(g, words, 7), per_day(g, words, 28, strict=True)
    finish = None
    lately = week if week is not None else month
    if lately and lately > 0 and left:
        finish = t + dt.timedelta(days=int(-(-left // lately)))
    chapters = int(g.get("chapters") or 0)
    return {"title": title, "words": int(words), "target": int(g["target"]), "left": left, "deadline": deadline,
            "days": days, "need": need, "week": week, "month": month, "finish": finish,
            "chapters": chapters, "found": found, "chapters_left": max(0, chapters - found) if chapters and found is not
            None else None, "on_pace": (lately is not None and need is not None and lately >= need) if left else True}


def pace_text(r, short=False):
    pct = (r["words"] / r["target"] * 100) if r["target"] else 0
    bits = [f"{r['words']:,} of {r['target']:,} words ({pct:.0f}%)"]
    if r["chapters"] and r["found"] is not None:
        bits.append(f"{r['found']} of {r['chapters']} chapters" + (f", {r['chapters_left']} left" if r["chapters_left"]
                                                                  else ""))
    lately = r["week"] if r["week"] is not None else r["month"]
    if not r["left"]:
        bits.append("the goal is reached")
    elif r["deadline"] < today():
        bits.append(f"the date ({fmt(r['deadline'])}) has passed with {r['left']:,} words to go")
    else:
        bits.append((f"lately {lately:,.0f} words a day, " if lately is not None else "not enough days counted yet, ")
                    + f"{r['need']:,.0f} a day needed over {r['days']} writing day{'s' if r['days'] != 1 else ''} to "
                    f"make {fmt(r['deadline'])}" + ("" if lately is None else " (on pace)" if r["on_pace"] else " (behind)"))
        if not short and r["finish"]:
            bits.append(f"at the recent pace it's done about {fmt(r['finish'])}")
    if not short and r["week"] is not None and r["month"] is not None:
        bits.append(f"{r['week']:,.0f} a day over 7 days, {r['month']:,.0f} over 28")
    return "; ".join(bits)


def cmd_pace(argv):
    argv = list(argv)
    target, deadline, path, chapters = opt(argv, "--target"), opt(argv, "--deadline"), opt(argv, "--file"), \
        opt(argv, "--chapters")
    words, clear = opt(argv, "--words"), "--clear" in argv
    argv = [a for a in argv if a != "--clear"]
    d = pace_data()
    title = " ".join(argv).strip()
    if target or deadline or path or chapters:
        if not title:
            raise Fail('kit-author pace "TITLE" --target WORDS --deadline DATE [--file PATH] [--chapters N]')
        try:
            title = find_book(books(), title)["title"]
        except Fail:
            pass                                    # a manuscript needn't be on the book list yet
        g = d["goals"].get(title, {})
        if target:
            if not re.fullmatch(r"\d[\d,]*", target) or int(target.replace(",", "")) <= 0:
                raise Fail("--target is a number of words (80000)")
            g["target"] = int(target.replace(",", ""))
        if deadline:
            g["deadline"] = parse_day(deadline).isoformat()
        if path:
            pp = pathlib.Path(os.path.expanduser(path))
            if not pp.exists():
                raise Fail(f"the manuscript isn't there: {pp}")
            g["file"] = str(pp)
        if chapters:
            if not chapters.isdigit():
                raise Fail("--chapters is a number")
            g["chapters"] = int(chapters)
        if not g.get("target") or not g.get("deadline"):
            raise Fail("a writing goal needs --target and --deadline")
        d["goals"][title] = g
        r = pace_report(title, g, int(words.replace(",", "")) if words else None) if (g.get("file") or words) else None
        write(PACE, json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        print(f"Writing goal for {title}: {g['target']:,} words by {fmt(g['deadline'])}"
              + (f", {g['chapters']} chapters" if g.get("chapters") else "") + ".")
        if r:
            print(pace_text(r))
        return 0
    goals = d["goals"]
    if not goals:
        print('No writing goals yet: kit-author pace "TITLE" --target 80000 --deadline DATE --file MANUSCRIPT.docx')
        return 0
    picked = list(goals)
    if title:
        key = title.lower()
        picked = [t for t in goals if t.lower() == key] or [t for t in goals if t.lower().startswith(key)]
        if len(picked) != 1:
            raise Fail(f"no single writing goal for {title!r}: " + ", ".join(goals))
    if clear:
        if not title:
            raise Fail('pace "TITLE" --clear')
        goals.pop(picked[0])
        write(PACE, json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        print(f"Removed the writing goal for {picked[0]}.")
        return 0
    if words and len(picked) != 1:
        raise Fail('--words goes with one goal: pace "TITLE" --words N')
    for t in picked:
        r = pace_report(t, goals[t], int(words.replace(",", "")) if words else None)
        print(f"{t}: {pace_text(r)}")
    write(PACE, json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    return 0


def pace_brief(mode):
    """The weekly review's pace lines; the morning brief keeps the day's count, quietly. A manuscript that can't be
    read is a line in the weekly review, never a stop."""
    if not PACE.exists():
        return []
    d = pace_data()
    lines = []
    t = today()
    for title, g in d["goals"].items():
        try:
            deadline = dt.date.fromisoformat(g["deadline"])
        except (KeyError, ValueError):
            continue
        if deadline < t - dt.timedelta(days=14):
            continue
        try:
            r = pace_report(title, g, log=bool(g.get("file")))
        except Fail as e:
            if mode == "weekly":
                lines.append(f"Writing pace for {title}: {e}")
            continue
        if mode == "weekly":
            lines.append(f"Writing pace for {title}: {pace_text(r, short=True)} (kit-author pace)")
    write(PACE, json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    return lines


def cmd_brief(argv):
    mode = argv[0] if argv and argv[0] in ("morning", "weekly") else "morning"
    d = books()
    lines = []
    for b in d["books"]:
        if not b.get("launch") or (b.get("status") == "launched"
                                   and b["launch"] < (today() - dt.timedelta(days=31)).isoformat()):
            continue
        late, soon = [], []
        for n, o, item, due, done in checklist(b):
            if done or not due:
                continue
            if due < today() and (today() - due).days <= 30:
                late.append((due, item))
            elif 0 <= (due - today()).days <= 3:
                soon.append((due, item))
        lines += [f"Due {('today' if due == today() else fmt(due))} for {b['title']}: {item}" for due, item in soon]
        if len(late) > 3:
            lines.append(f"Overdue for {b['title']}: {len(late)} items, the oldest \"{late[0][1]}\" (was due "
                         f"{fmt(late[0][0])}). kit-author launch \"{b['title'][:40]}\"")
        else:
            lines += [f"Overdue for {b['title']}: {item} (was due {fmt(due)})" for due, item in late]
    if mode == "weekly":
        soon = [b for b in d["books"] if b.get("launch") and 0 <= (dt.date.fromisoformat(b["launch"]) - today()).days <= 60]
        for b in sorted(soon, key=lambda b: b["launch"]):
            cl = checklist(b)
            lines.append(f"Launching {fmt(b['launch'])}: {b['title']} (checklist {sum(1 for x in cl if x[4])} of {len(cl)})")
        last = (today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
        rows = [r for r in ledger()["rows"] if r["month"] == last and r["currency"] == "USD"]
        if rows:
            lines.append(f"Royalties, {dt.datetime.strptime(last, '%Y-%m'):%B}: ${sum(r['royalty'] for r in rows):,.2f} "
                         f"(kit-author royalties)")
    lines += readers_brief(mode)
    lines += blurbs_brief(mode)
    lines += pace_brief(mode)
    lines += rights_brief(mode)
    if lines:
        print("Author (personal)")                  # "(personal)" keeps it out of OneDrive with PUBLISH_PERSONAL off
        print("\n".join(lines))
    return 0


SIGNING = DIR / "signing"
SIGN_FILE = SIGNING / "signing.json"
STUDIO = DIR / "audio" / "pace.json"


def _length(text):
    """Minutes from "4:05" (minutes and seconds), "4m30s", "12 min", or "1h 10m"."""
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(\d+):([0-5]\d)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*h[a-z]*)?\s*(?:(\d+(?:\.\d+)?)\s*m[a-z]*)?\s*(?:(\d+)\s*s[a-z]*)?", s)
    n = sum(float(x or 0) * k for x, k in zip(m.groups(), (60, 1, 1 / 60))) if m and any(m.groups()) else 0
    if n <= 0:
        raise Fail(f"not a length of time: {text!r} (like 4:05, 12m, or 1h 10m)")
    return n


def _share(text, name, top):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", (text or "").strip())
    if not m or float(m.group(1)) > top:
        raise Fail(f"{name} is a percentage from 0 to {top}")
    return float(m.group(1)) / 100


def cmd_studio(argv):
    argv = list(argv)
    sample, words, took = opt(argv, "--sample"), opt(argv, "--words"), opt(argv, "--took")
    retakes, rest, every = opt(argv, "--retakes"), opt(argv, "--break"), opt(argv, "--every")
    session, file, milestone = opt(argv, "--session"), opt(argv, "--file"), opt(argv, "--milestone")
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if not argv:
        raise Fail('studio "TITLE" (--sample FILE | --words N) --took 4:05 [--retakes 25%] [--break 10m --every 50m]')
    b = find_book(books(), " ".join(argv))
    km = manuscripts()
    kept = jload(STUDIO, {})
    if took:
        if sample:
            n = len(km.words(read_text(sample)))
        elif words and words.replace(",", "").isdigit():
            n = int(words.replace(",", ""))
        else:
            raise Fail("--took needs what was read: --sample FILE, or --words N")
        if n < 100:
            raise Fail(f"{n} words is too short a sample: read for three minutes or more")
        kept = {**kept, "wpm": round(n / _length(took), 1), "words": n, "took": took, "day": today().isoformat()}
    elif sample or words:
        raise Fail("how long did the sample take? --took 4:05")
    for key, val, get in (("retakes", retakes, lambda v: _share(v, "--retakes", 400)), ("break", rest, _length),
                          ("every", every, _length)):
        if val:
            kept[key] = get(val)
    if not kept.get("wpm"):
        raise Fail("no reading pace yet: read a page or two aloud, then --sample FILE --took 4:05")
    if not 60 <= kept["wpm"] <= 260:
        raise Fail(f"{kept['wpm']:.0f} words a minute isn't a reading pace: check the words and the time")
    paras, name = the_manuscript(b, file, milestone)
    per = {}
    for chapter, _n, text in paras:
        per[chapter] = per.get(chapter, 0) + len(km.words(text))
    write(STUDIO, json.dumps(kept, indent=1) + "\n", private=True)
    again, pause, run = kept.get("retakes", 0.25), kept.get("break", 10), kept.get("every", 50)
    rows, breaks = [], lambda m: pause * max(0, math.ceil(m / run - 1e-9) - 1)  # noqa: E731
    for chapter, n in per.items():
        read = n / kept["wpm"]
        rows.append({"chapter": chapter, "words": n, "finished": read, "retakes": read * again,
                     "breaks": breaks(read * (1 + again))})
    hm = lambda m: f"{int(round(m)) // 60}h {int(round(m)) % 60:02d}m" if round(m) >= 60 else f"{int(round(m))}m"  # noqa: E731
    total = {k: sum(r[k] for r in rows) for k in ("words", "finished", "retakes")}
    long = _length(session) if session else 0
    work = total["finished"] + total["retakes"]
    if as_json:
        print(json.dumps({"wpm": kept["wpm"], "chapters": rows, "total": total}, indent=1, ensure_ascii=False))
        return 0
    print(f"{b['title']}: studio time from {name}, at {kept['wpm']:.0f} words a minute ({kept['words']:,} words in "
          f"{kept['took']}, {fmt(kept['day'])}).")
    for r in rows:
        print(f"  {r['chapter']}: {r['words']:,} words; finished {hm(r['finished'])}, retakes {hm(r['retakes'])}"
              + (f", breaks {hm(r['breaks'])}" if r["breaks"] else "")
              + f": {hm(r['finished'] + r['retakes'] + r['breaks'])}")
    print(f"The book: {total['words']:,} words, about {hm(total['finished'])} finished, {hm(total['retakes'])} of "
          f"retakes ({again:.0%}), and a {hm(pause)} break after every {hm(run)}.")
    if long:
        useful = long - breaks(long)
        print(f"In sessions of {hm(long)}: about {math.ceil(work / max(1, useful))}.")
    print("Setting up, editing, and mastering aren't in it. After the first chapter, give its own time for a better pace.")
    return 0


def sign_data():
    d = jload(SIGN_FILE, {})
    for key in ("used", "mine"):
        d.setdefault(key, [])
    return d


def cmd_sign(argv):
    sys.path.insert(0, str(SHARED_CODE))
    import kit_inscribe as ki
    argv, d = list(argv), sign_data()
    who, length, about = opt(argv, "--for"), opt(argv, "--length"), opt(argv, "--about", "")
    event, use, n = opt(argv, "--at"), opt(argv, "--use"), opt(argv, "--choices", "4")
    ref = None
    if "--verse" in argv:
        i = argv.index("--verse")
        ref = argv[i + 1] if i + 1 < len(argv) and re.search(r"\d+:\d+", argv[i + 1]) else ""
        del argv[i:i + (2 if ref else 1)]
    kind = ki.who_is(who) if who else None
    if who and not kind:
        raise Fail(f"--for is one of: {', '.join(ki.WHO)}")
    if length and length not in ki.LENGTHS:
        raise Fail("--length is line, short, or half")
    if argv[:1] == ["mine"]:
        if argv[1:2] == ["add"] and len(argv) == 3:
            text = argv[2].strip()
            d["mine"].append({"text": text, "who": kind or "", "length": length or ("line" if len(text.split()) < 14 else "short")})
            write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
            print(f"Kept as yours ({len(d['mine'])}); it comes up first.")
        elif argv[1:2] == ["remove"] and len(argv) == 3 and argv[2].isdigit() and 1 <= int(argv[2]) <= len(d["mine"]):
            print(f"Removed: {d['mine'].pop(int(argv[2]) - 1)['text']}")
            write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        elif len(argv) == 1:
            for i, m in enumerate(d["mine"], 1):
                print(f"{i}. ({m.get('who') or 'anyone'}, {m['length']}) {m['text']}")
            if not d["mine"]:
                print('None yet: sign mine add "TEXT" [--for WHO] [--length line|short|half]')
        else:
            raise Fail('sign mine | sign mine add "TEXT" [--for WHO] [--length L] | sign mine remove N')
        return 0
    if not argv:
        if not d["used"]:
            raise Fail('sign "TITLE" "NAME" [--for WHO] [--length line|short|half] [--about "..."] [--verse [REF]]')
        for u in d["used"][-20:]:
            print(f"{fmt(u['day'])}  {u['book']}: {u['name'] or '(no name)'}, {ki.WHO[u['who']][0]}" + (f", {u['at']}" if u.get("at") else ""))
        return 0
    b = find_book(books(), argv[0])
    if argv[1:] == ["card"]:
        out = SIGNING / f"messages-{slug(b['title'], 40)}.html"
        write(out, ki.cards(b["title"], d["mine"]), private=True)
        print(f"Saved: {out}\nIt works with no connection: open it on a phone, or print it. It has no one's name in it.")
        return 0
    name = " ".join(" ".join(argv[1:]).split())
    kind, length = kind or "reader", length or "short"
    if not n.isdigit() or not 1 <= int(n) <= 12:
        raise Fail("--choices is a number from 1 to 12")
    today_s = today().isoformat()
    here = [u["id"] for u in reversed(d["used"]) if u.get("at", "") == event] if event else \
        [u["id"] for u in reversed(d["used"]) if u["day"] == today_s]
    rest = [u["id"] for u in reversed(d["used"]) if u["id"] not in here]
    verse = None
    if ref is not None:
        verse = next(((r, w) for r, w in ki.VERSES if ref and r.lower() == ref.lower()), (ref, "") if ref else ki.VERSES[len(d["used"]) % len(ki.VERSES)])
    got = ki.choices(kind, length, b["title"], name, about, verse, d["mine"], list(dict.fromkeys(here + rest)), int(n) if not use else 99)
    if use:
        hit = next((g for g in got if g["id"] == use), None)
        if not hit:
            raise Fail(f"no message {use} for that person and length")
        d["used"].append({"id": use, "book": b["title"], "name": name, "who": kind, "day": today_s, **({"at": event} if event else {})})
        write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        print("Kept: it won't come up again until the others have.")
        return 0
    if name:
        print(f"Check the spelling:  {ki.spelled(name)}\n")
    for i, g in enumerate(got, 1):
        print(f"{i}. [{g['id']}]" + (" (yours)" if g["own"] else "") + (" (used before)" if g["id"] in here + rest else ""))
        print("\n".join("   " + ln if ln else "" for ln in g["text"].splitlines()) + "\n")
    if verse and not verse[1]:
        print(f"Look up {verse[0]} and write the words yourself: Kit has only a few verses.")
    print('You write it and sign it. To keep it from coming up again, run the same command with --use ID.')
    return 0
