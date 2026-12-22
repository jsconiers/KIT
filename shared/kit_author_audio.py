"""kit_author_audio: the audiobook, editions, and the style sheet (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import json
import os
import pathlib
import sys

from kit_author_base import SHARED_CODE, DIR, Fail, MS_SUFFIXES, opt, slug, today, write
from kit_author_books import books, find_book
from kit_author_freeze import freezes, labelled

def manuscripts():
    sys.path.insert(0, str(SHARED_CODE))
    import kit_manuscript
    return kit_manuscript


def edition(b, which):
    """(paragraphs, what it's called) of a manuscript file, or of a freeze by its milestone's name."""
    p = pathlib.Path(os.path.expanduser(which))
    if p.suffix.lower() in MS_SUFFIXES or p.is_file():
        return labelled(p), p.name
    hit = [fz for _f, fz in freezes(b) if fz["milestone"].lower() == which.strip().lower()]
    if not hit:
        raise Fail(f"{which!r} isn't a file, or a freeze of {b['title']}"
                   + (f" ({', '.join(fz['milestone'] for _f, fz in freezes(b))})" if freezes(b) else ""))
    return [tuple(x) for x in hit[-1]["paragraphs"]], f"the freeze {hit[-1]['milestone']}"


def the_manuscript(b, file, milestone):
    if file or milestone:
        return edition(b, file or milestone)
    have = freezes(b)
    if have:
        return edition(b, have[-1][1]["milestone"])
    raise Fail(f"which manuscript of {b['title']}? --file MANUSCRIPT (or freeze it first: kit-author freeze)")


def chapter_pick(paras, want):
    """The paragraphs of the chapters WANT names: a number, or words of the title."""
    km = manuscripts()
    toc = list(dict.fromkeys(c for c, _n, _t in paras))
    got = km.section_of(f"chapter {want}" if km.number_of(want) else want, toc)
    if not got or got[0] != "chapter":
        raise Fail(f"no chapter {want!r} ({'; '.join(toc[:12])})")
    return [p for p in paras if p[0] == toc[got[1]]]


def read_text(path):
    path = pathlib.Path(os.path.expanduser(path))
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        raise Fail(f"can't read {path} ({e.strerror or type(e).__name__})")


def cmd_narration(argv):
    argv = list(argv)
    file, milestone, chapter = opt(argv, "--file"), opt(argv, "--milestone"), opt(argv, "--chapter")
    save, as_json = "--write" in argv, "--json" in argv
    argv = [a for a in argv if a not in ("--write", "--json")]
    if len(argv) < 2:
        raise Fail('narration "TITLE" TRANSCRIPT... [--file MANUSCRIPT | --milestone M] [--chapter N] [--write]')
    b = find_book(books(), argv[0])
    km = manuscripts()
    paras, name = the_manuscript(b, file, milestone)
    if chapter:
        paras = chapter_pick(paras, chapter)
    heard = [w for f in argv[1:] for w in km.transcript_words(read_text(f))]
    if not heard:
        raise Fail("the transcript has no words in it")
    many_files = len(argv) > 2
    rep = km.narration(paras, heard)
    if as_json:
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        return 1 if rep["found"] else 0
    share = 100 * rep["matched"] / max(1, rep["words"])
    lines = [f"{b['title']}: the narration against {name}: {len(rep['found'])} to listen to; {share:.1f}% of the words "
             "line up."]
    if rep["matched"] * 5 < rep["words"] and not chapter:
        lines.append("Most of the book isn't in this transcript: for one chapter's recording, add --chapter N.")
    if rep["missing"]:
        lines.append("Not in the transcript: " + "; ".join(rep["missing"]))
    last = None
    for f in rep["found"]:
        if f["chapter"] != last:
            last = f["chapter"]
            lines += ["", f"## {last}"]
        when = f" [{km.clock(f['at'])}]" if f["at"] is not None and not many_files else ""
        what = {"left out": f"left out: {f['book']}", "read twice": f"read twice: \u201c{f['read']}\u201d",
                "extra": f"not in the book: \u201c{f['read']}\u201d",
                "substitution": f"the book has \u201c{f['book']}\u201d, the reader \u201c{f['read']}\u201d"}[f["kind"]]
        lines.append(f"- [ ]{when} paragraph {f['para']}: {what}")
    text = "\n".join(lines)
    print(text)
    if save:
        out = DIR / "audio" / f"pickups-{slug(b['title'], 40)}-{today().isoformat()}.md"
        write(out, f"# Pickup list: {b['title']}\n\n{text}\n", private=True)
        print(f"Saved: {out}")
    return 1 if rep["found"] or rep["missing"] and not chapter else 0
