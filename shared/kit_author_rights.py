"""kit_author_rights: rights and permissions, and the author's brief (kit-author, in parts since 1.9.0; pace and signing have their own parts since 1.9.7). Its commands and files are kit-author's."""
import datetime as dt
import html
import json
import os
import pathlib
import re
import zipfile

from kit_author_base import (
    CHAPTER, Fail, RIGHTS, fmt, jload, opt, parse_day, slug, today, write,
)
from kit_author_books import books, checklist, find_book
from kit_author_royalties import ledger, other_money
from kit_author_readers import readers_brief
from kit_author_blurbs import blurbs_brief
from kit_author_freeze import labelled

from kit_author_pace import pace_brief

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


def goes_with(text, quote, start, end, before):
    """Whether the quotation (a match) is the one the reference at START to END is for: it closes just BEFORE it or, when none does, it's the
    first to open after it in the same sentence (1.10.2: every other quotation in the paragraph was passed over too)."""
    if quote.end() <= start:
        return not re.search(r"[\u201c\u201d\"]", text[quote.end():start]) and not re.search(r"[.!?]\s", text[quote.end():start])
    return not before and not re.search(r"[\u201c\"]|[.!?]\s", text[end:quote.start()])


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
            bible_spans.append((m.start(), m.end(), quoted is not None))
        if bible_spans and in_block:
            continue
        for m in re.finditer(r"[\u201c\"]([^\u201c\u201d\"]{40,}?)[\u201d\"]", text):
            q = m.group(1)
            if words_in(q) < 25 or any(goes_with(text, m, *x) for x in bible_spans):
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
        month = [r for r in ledger()["rows"] if r["month"] == last]
        rows = [r for r in month if r["currency"] == "USD"]
        if month:
            lines.append(f"Royalties, {dt.datetime.strptime(last, '%Y-%m'):%B}: ${sum(r['royalty'] for r in rows):,.2f}{other_money(month)} "
                         f"(kit-author royalties)")
    lines += readers_brief(mode)
    lines += blurbs_brief(mode)
    lines += pace_brief(mode)
    lines += rights_brief(mode)
    if lines:
        print("Author (personal)")                  # "(personal)" keeps it out of OneDrive with PUBLISH_PERSONAL off
        print("\n".join(lines))
    return 0
