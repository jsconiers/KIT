"""kit_author_packet: a sample packet that needs no permission (kit-author packet "TITLE" MANUSCRIPT; 1.10.1). It takes the paragraphs the book's rights
log calls yours or cleared, leaves out the rest with a mark where each was, and says why. The manuscript and the log aren't changed, and nothing is sent.

What needs a look is found the way kit-author rights scan finds it: quotations of 25 words or more, songs and poems, images, and Scripture, and here a shorter
quotation with a name or a citation after it. A paraphrase, or a borrowed line with no quotation marks, can't be seen.
"""
import pathlib
import re
import tempfile

from kit_author_audio import chapter_pick
from kit_author_base import DIR, Fail, fmt, many, opt, slug, today, write
from kit_author_books import books, find_book
from kit_author_extras import flag, norm
from kit_author_freeze import labelled
from kit_author_rights import all_logs, bible_lines, grant_flags, rights_log, scan_rights, words_in

USAGE = 'packet "TITLE" MANUSCRIPT --chapter N [--chapter N]... | --words 3000 [--with 2.4]... [--write]'
SIGNED = re.compile(r"[\u201c\"]([^\u201c\u201d\"]{20,}?)[\u201d\"][.,]?\s*(?:[\u2014\u2013-]+\s*[A-Z][\w.]+|\((?![1-3]?\s?[A-Z][a-z]+\.?\s+\d+:)[A-Z][^()]{1,60}\d{1,4}[^()]*\))")
SAMPLE = re.compile(r"(?i)\b(?:sample|excerpt|promotion\w*|marketing|publicity|all uses|any use)\b")
WHY = {"to-check": "nobody has decided yet whether it needs permission", "needs-permission": "it needs permission, and none is noted", "requested": "permission was asked for, and no answer is noted",
       "fair-use": "you judged it fair use in the book, and a sample given away is another use", "removed": "it's marked removed, and it's still in this file", "not-in-it-now": "it was out of the book at the last scan, and it's in this file"}


def ruling(b, it, logs):
    """(whether it goes in, why not or what to check) for one quotation, poem, or image."""
    status, g = it.get("status", "to-check"), it.get("grant") or {}
    if status in ("own", "public-domain"):
        return True, ""
    if status not in ("granted", "licensed"):
        return False, WHY.get(status, status)
    bad = grant_flags(b, it, logs)
    if bad:
        return False, "; ".join(bad)
    if g.get("uses") and not SAMPLE.search(g["uses"]):
        return False, f"it's cleared for {g['uses']}, and a sample isn't named"
    return True, "cleared" + (f" by {g['from']}" if g.get("from") else "") + (f", until {fmt(g['expires'])}" if g.get("expires") else "") + ("" if g.get("uses") else ": no limit on its use is noted, so check that the letter covers a sample")


def cmd_packet(argv):
    argv = list(argv)
    chapters, most, anyway, save = many(argv, "--chapter"), opt(argv, "--words"), many(argv, "--with"), flag(argv, "--write")
    if len(argv) != 2 or not (chapters or most) or most and not (most.isdigit() and int(most)):
        raise Fail(USAGE)
    d = books()
    b, path = find_book(d, argv[0]), argv[1]
    paras = labelled(path)
    toc = list(dict.fromkeys(c for c, _n, _t in paras))
    log, logs, scan = rights_log(b), all_logs(d), scan_rights(path)
    known = {it["fingerprint"]: it for it in log["items"]}
    items = [dict(it, **{k: v for k, v in known.get(it["fingerprint"], {"status": "to-check"}).items() if k in ("id", "status", "grant", "note")}) for it in scan["items"]]
    heads = [(norm(it["text"] if len(it["text"]) < 160 else it["text"].rsplit(" ", 1)[0]), it) for it in items if it["kind"] != "image"]
    picked = []
    for c in chapters:
        picked += [p for p in chapter_pick(paras, c) if p not in picked]
    body, left, check, used, sure, last, seen = [], [], [], 0, 0, None, set()
    for c, n, text in picked or paras:
        if most and used >= int(most):
            break
        mark, flat = f"{toc.index(c) + 1}.{n}", norm(text)
        here = [it for h, it in heads if h and f" {h} " in f" {flat} "] + [it for it in items if it["kind"] == "image" and it["where"] == f"{c}, paragraph {n}"]
        why, note = [], []
        for it in here:
            ok, said = ruling(b, it, logs)
            (note if ok else why).append((it["kind"], said))
        if "![" in text and not any(it["kind"] == "image" for it in here):
            why.append(("image", "it isn't in the scan, so nothing says whose it is"))
        # a cleared poem or block quotation covers the lines inside it, and nothing else in the paragraph does (1.10.2)
        whole = any(it["kind"] != "image" and ", paragraph " not in it["where"] for it in here)
        if not whole and any(words_in(m.group(1)) < 25 for m in SIGNED.finditer(text)):
            why.append(("short quotation", "somebody's name or a citation is on it, and the rights log keeps only the longer ones"))
        if c != last:
            body += [f"## {c}"]
            last = c
        if why and mark not in anyway:
            left.append((mark, c, n, text, why))
            body.append(f"[Left out here: {' and '.join(dict.fromkeys(k for k, _w in why))}]")
            continue
        seen |= {mark} if why else set()
        check += [(mark, c, n, k, w) for k, w in note if w] + [(mark, c, n, k, "in because you said so, though " + w) for k, w in why]
        sure += 1
        used += words_in(text)
        body.append(text)
    wrong = [x for x in anyway if x not in seen]
    if wrong:
        raise Fail(f"--with {wrong[0]}: nothing left out has that mark (it's the number before each one left out)")
    print(f"{b['title']}: {sure} paragraph{'s' if sure != 1 else ''}, {used:,} words, for a sample." + ("" if log["items"] or not items else " There's no rights log yet, so every quotation is left out: kit-author rights \"TITLE\" scan MANUSCRIPT --write, then set each."))
    if left:
        print("Left out:")
        for mark, c, n, text, why in left:
            print(f"  {mark}  {c}, paragraph {n}: \"{' '.join(text.split()[:10])}{' ...' if len(text.split()) > 10 else ''}\"\n       " + "; ".join(f"{k}: {w}" for k, w in why))
    if check:
        print("In it, and worth a look:")
        for mark, c, n, k, w in check:
            print(f"  {mark}  {c}, paragraph {n}: {k}, {w}")
    text = "\n\n".join(body)
    with tempfile.TemporaryDirectory() as t:               # Scripture is counted against the packet: a few verses can be a quarter of a short sample
        f = pathlib.Path(t) / "packet.md"
        f.write_text("\n\n".join(x for x in body if not x.startswith("[Left out")), encoding="utf-8")
        verses = bible_lines(scan_rights(f, scan["default"])["bible"], used)
    for urgent, ln in verses:
        print(f"  {'! ' if urgent else '  '}Scripture, {ln}")
    if str(path).lower().endswith(".docx") and any(it["kind"] == "image" for it in items):
        print("  Pictures in a Word file aren't carried over: none is in the packet.")
    print("Kit sees quotation marks, block quotations, images, and Scripture. A paraphrase or a borrowed line with no marks can't be seen, so read it once before it goes out.")
    if save:
        out = DIR / "samples" / f"{slug(b['title'], 40)}-packet-{today().isoformat()}.md"
        k = 1
        while out.exists() and out.read_text(encoding="utf-8", errors="replace") != f"# {b['title']}: a sample\n\n{text}\n":
            k += 1
            out = DIR / "samples" / f"{slug(b['title'], 40)}-packet-{today().isoformat()}-{k}.md"
        write(out, f"# {b['title']}: a sample\n\n{text}\n", private=True)
        print(f"Saved: {out}")
    return 1 if left or any(u for u, _l in verses) else 0
