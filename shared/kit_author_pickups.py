"""kit_author_pickups: a pickup sheet for the narrator (kit-author narration "TITLE" take, pickups; 1.10.1). A take is a chapter as it was read on the day; the
sheet is what has changed since, so only that is read again. The manuscript isn't changed.

  cmd_take(argv)           keeps the words a chapter was recorded from (author/audio/takes/, for you alone)
  cmd_pickups(argv)        the paragraphs changed since each take, with the words just before each, so the voice can match
"""
import difflib
import json
import pathlib

from kit_author_audio import chapter_pick, edition, manuscripts, the_manuscript
from kit_author_base import DIR, Fail, fmt, jload, opt, parse_day, slug, today, write
from kit_author_books import books, find_book
from kit_author_extras import flag
from kit_author_freeze import word_diff

TAKES = DIR / "audio" / "takes"


def takes_of(b):
    d = jload(TAKES / f"{slug(b['title'])}.json", {"takes": []})
    return d, {t["chapter"]: t for t in sorted(d.setdefault("takes", []), key=lambda t: t["on"])}      # the latest of each


def cmd_take(argv):
    argv = list(argv)
    file, milestone, chapter, on = opt(argv, "--file"), opt(argv, "--milestone"), opt(argv, "--chapter"), opt(argv, "--on")
    if len(argv) != 2 or not (file or milestone):
        raise Fail('narration "TITLE" take --file THE-MANUSCRIPT-AS-READ | --milestone M [--chapter N] [--on DATE]')
    b = find_book(books(), argv[0])
    day = parse_day(on) if on else today()
    if day > today():
        raise Fail("--on is the day it was recorded, and that one hasn't come")
    paras, name = edition(b, file or milestone)
    if chapter:
        paras = chapter_pick(paras, chapter)
    if not paras:
        raise Fail(f"{name} has no paragraphs in it")
    d, _latest = takes_of(b)
    chapters = list(dict.fromkeys(c for c, _n, _t in paras))
    for c in chapters:
        d["takes"] = [t for t in d["takes"] if (t["chapter"], t["on"]) != (c, day.isoformat())]
        d["takes"].append({"chapter": c, "on": day.isoformat(), "from": name, "paragraphs": [[n, t] for x, n, t in paras if x == c]})
    write(TAKES / f"{slug(b['title'])}.json", json.dumps(d, ensure_ascii=False) + "\n", private=True)
    print(f"{b['title']}: recorded {fmt(day)} from {name}: {'; '.join(chapters[:8])}{f'; and {len(chapters) - 8} more' if len(chapters) > 8 else ''}.")
    return 0


def match(takes, now):
    """{chapter now: its take}: by its name, else by the paragraphs they share, for a chapter that was renamed."""
    out = {c: takes[c] for c in now if c in takes}
    left = [t for c, t in takes.items() if c not in now]
    for c in now:
        if c not in out and left:
            mine = {t for _n, t in now[c]}
            best = max(left, key=lambda t: len(mine & {x for _n, x in t["paragraphs"]}))
            if 3 * len(mine & {x for _n, x in best["paragraphs"]}) >= max(1, len(best["paragraphs"])):
                out[c] = best
                left.remove(best)
    return out, left


def cmd_pickups(argv):
    argv = list(argv)
    file, milestone, chapter, lead, save = opt(argv, "--file"), opt(argv, "--milestone"), opt(argv, "--chapter"), opt(argv, "--lead", "12"), flag(argv, "--write")
    if len(argv) != 2 or not lead.isdigit() or not 3 <= int(lead) <= 60:
        raise Fail('narration "TITLE" pickups [--file MANUSCRIPT | --milestone M] [--chapter N] [--lead 12] [--write]; --lead is 3 to 60 words')
    b = find_book(books(), argv[0])
    _d, takes = takes_of(b)
    if not takes:
        print(f'{b["title"]}: no take noted yet, so Kit can\'t tell what was read: kit-author narration "{b["title"][:40]}" take --file THE-MANUSCRIPT-AS-READ --on DATE')
        return 0
    paras, name = the_manuscript(b, file, milestone)
    picked = {c for c, _n, _t in chapter_pick(paras, chapter)} if chapter else None
    now, km = {}, manuscripts()
    for c, n, t in paras:
        now.setdefault(c, []).append((n, t))
    heard = lambda t: tuple(k for k, _w in km.words(t))  # noqa: E731 - what the ear gets: commas and capitals aren't in it
    pairs, gone = match(takes, now)
    read = {heard(t): tk["chapter"] for tk in takes.values() for _n, t in tk["paragraphs"] if len(heard(t)) > 5}
    anywhere = {heard(t) for rows in now.values() for _n, t in rows}
    lines, unread, n_read, n_words, silent, cuts = [], [], 0, 0, 0, 0
    for c, rows in now.items():
        if picked is not None and c not in picked:
            continue
        tk = pairs.get(c)
        if not tk:
            unread.append(c)
            continue
        old = tk["paragraphs"]
        here, last = [], None
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [heard(t) for _n, t in old], [heard(t) for _n, t in rows], autojunk=False).get_opcodes():
            if op == "equal":
                silent += sum(old[i1 + k][1] != rows[j1 + k][1] for k in range(i2 - i1))
                continue
            spare = list(range(i1, i2))                    # the paragraphs as read that nothing now stands in for
            for k in range(j1, j2):
                n, t = rows[k]
                if not heard(t):
                    continue
                if heard(t) in read:
                    here.append(f"- [ ] Paragraph {n}, moved: it was read already, in {read[heard(t)]}. Use that audio; nothing to read: \"{' '.join(t.split()[:10])} ...\"")
                    continue
                before = "" if last == k - 1 and last is not None else f"\n      lead in: \"... {' '.join(rows[k - 1][1].split()[-int(lead):])}\"" if k else "\n      lead in: the chapter's title"
                near = max(((difflib.SequenceMatcher(None, heard(old[i][1]), heard(t), autojunk=False).ratio(), -i) for i in spare), default=(0, 0))
                was = old[-near[1]][1] if near[0] >= .4 else ""
                if was:
                    spare.remove(-near[1])
                here.append(f"- [ ] Paragraph {n}, {'changed: ' + word_diff(was, t) if was else 'new'}{before}\n      READ: {t}")
                last, n_read, n_words = k, n_read + 1, n_words + len(heard(t))
            for i in spare:
                if heard(old[i][1]) and heard(old[i][1]) not in anywhere:
                    cuts += 1
                    here.append(f"- [ ] Cut from the audio, paragraph {old[i][0]} as read: \"{' '.join(old[i][1].split()[:12])} ...\"")
        if here:
            lines += ["", f"## {c} (recorded {fmt(tk['on'])}" + (f", as {tk['chapter']}" if tk["chapter"] != c else "") + ")"] + here
    for tk in gone if not chapter else []:
        lines += ["", f"## {tk['chapter']} (recorded {fmt(tk['on'])}): not in {name} now. Its audio comes out, unless it was renamed and rewritten."]
    head = (f"{b['title']}: {n_read} paragraph{'s' if n_read != 1 else ''} to read again, {n_words:,} words, against {pathlib.Path(name).name}." if n_read or lines
            else f"{b['title']}: nothing to read again; every chapter recorded is as it was read.")
    lines = [head] + lines
    if silent or unread:
        lines.append("")
    if silent:
        lines.append(f"{silent} paragraph{'s' if silent != 1 else ''} changed only in punctuation or capitals, which isn't on the sheet: a comma can still move a pause.")
    if unread:
        lines.append("No take noted for: " + "; ".join(unread[:20]) + (f"; and {len(unread) - 20} more" if len(unread) > 20 else "") + ".")
    text = "\n".join(lines)
    print(text)
    if save and len(lines) > 1:
        out = DIR / "audio" / f"pickup-sheet-{slug(b['title'], 40)}-{today().isoformat()}.md"
        write(out, f"# Pickup sheet: {b['title']}\n\n{text}\n", private=True)
        print(f"Saved: {out}")
    return 1 if n_read or cuts or gone and not chapter or any("moved:" in x for x in lines) else 0
