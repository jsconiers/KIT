"""kit_author_cited: one source, cited three ways (kit-author cited; 1.9.11): the same book with another year, edition, or spelling
in your papers and chapters. It reads the lists of references in the files you name and changes none of them.

  cmd_cited(argv)    cited FILE|FOLDER... [--all]
  entry(line)        {"who", "title", "sub", "year", "edition", "volume", "letter", "line"} from one reference, or None when it has no title Kit can find
  same(a, b)         whether two entries are one source
  sources(rows)      the entries, grouped by source

APA, MLA, Chicago, and Harvard set one book out differently; the order, the italics, and initials for a first name aren't counted as
a difference. Two sources are one when the first author's family name and the title agree, or nearly do; two volumes, or two subtitles
that disagree, are two.
"""
import difflib
import os
import pathlib
import re

from kit_author_base import CHAPTER, Fail
from kit_author_extras import flag

HEAD = re.compile(r"(?i)^\W*(?:references|reference list|works cited|bibliography|sources|further reading)\W*$")
YEAR = re.compile(r"(?<![\d-])((?:1[5-9]|20)\d\d)[a-z]?(?![\d-])")
PAREN = re.compile(r"\(\s*((?:1[5-9]|20)\d\d)[a-z]?\b[^)]*\)\s*[.,:]?\s*")
WORDS = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}
EDITION = re.compile(r"(?i)\b(?:(\d{1,2})\s*(?:st|nd|rd|th)|(" + "|".join(WORDS) + r")|(rev(?:ised)?\.?|updated|expanded|anniversary))\s+(?:and\s+\w+\s+)?ed(?:ition|n)?\b")
VOLUME = re.compile(r"(?i)\bvol(?:ume|\.)?\s*(\d+)")
SUFFIXES = (".docx", ".md", ".txt", ".pdf")


def _nth(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _flat(text):
    return " ".join(re.findall(r"[^\W_]+", (text or "").lower().replace("'", "").replace("\u2019", "").replace("&", " and ")))


def entry(line):
    ln = " ".join(line.split())
    ln = re.sub(r"^(?:[-*+\u2022]\s+|\[?\d{1,3}[.)\]]\s*)", "", ln)
    ln = re.sub(r"https?://\S+|\bdoi:\s*\S+|(?i:\b(?:retrieved|accessed)\b[^.]*\.?)", " ", ln)
    who = re.match(r"\W*([^\W\d][\w'\u2019-]*(?:\s+(?![A-Z]\.)[^\W\d][\w'\u2019-]*){0,3}?)(?=[,.(]|\s+(?:and|&|[A-Z]\.)|\s*$)", ln)
    if not who:
        return None
    paren, marked = PAREN.search(ln), re.search("[\u201c\"]([^\u201c\u201d\"]{3,250})[\u201d\"]", ln) or re.search(r"(?<![\w*_])(\*\*|[*_])(?=\S)(.{2,250}?)(?<=\S)\1(?![\w*_])", ln)
    rest = None
    if marked:
        title = marked.group(marked.lastindex)
    else:
        if paren and paren.end() < len(ln) and paren.start() > 1:
            rest = ln[paren.end():]
        else:                                              # the authors end at the first stop that isn't an initial's
            cut = re.search(r"(?<!\b[A-Z])(?<!\b[A-Z][a-z])\.\s+", ln)
            rest = ln[cut.end():] if cut else None
            rest = re.sub(r"^(?:1[5-9]|20)\d\d[a-z]?\.\s+", "", rest) if rest else None        # Chicago's author and date
        if not rest:
            return None
        title = re.split(r"\s*[(\[]|[.](?:\s|$)|(?<=[?!])\s|,\s+(?=(?:\d{1,2}(?:st|nd|rd|th)|vol\b|rev\b))", rest, maxsplit=1)[0]
    title = title.strip(" *_.,;")
    if not _flat(title) or len(title) < 2:
        return None
    ed, vol = EDITION.search(ln.replace(title, " ", 1)), VOLUME.search(ln)
    years = [int(y) for y in YEAR.findall(ln.replace(title, " ", 1))]
    main, _colon, sub = title.partition(":")
    letter = re.search(r"(?<![\d-])(?:1[5-9]|20)\d\d([a-z])\b", ln.replace(title, " ", 1))
    edition = "" if not ed else _nth(int(ed.group(1)) if ed.group(1) else WORDS[ed.group(2).lower()]) if ed.group(1) or ed.group(2) else "revised" if ed.group(3).lower().startswith("rev") else ed.group(3).lower()
    return {"who": who.group(1), "title": main.strip(), "sub": sub.strip(), "year": int(paren.group(1)) if paren else max(years) if years else None,
            "edition": edition, "volume": vol.group(1) if vol else "", "letter": letter.group(1) if letter else "", "line": ln}


def _near(a, b, least):
    return a == b or re.findall(r"\d+", a) == re.findall(r"\d+", b) and min(len(a), len(b)) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= least


def same(a, b):
    if a["volume"] and b["volume"] and a["volume"] != b["volume"]:
        return False
    if a["sub"] and b["sub"] and not _near(_flat(a["sub"]), _flat(b["sub"]), .6):
        return False
    return _near(_flat(a["who"]), _flat(b["who"]), .8) and _near(_flat(a["title"]), _flat(b["title"]), .88)


def sources(rows):
    out = []
    for r in rows:
        hit = next((g for g in out if any(same(r, x) for x in g)), None)
        if hit is None:
            out.append([r])
        else:
            hit.append(r)
    return out


def _lines(path):
    """[(is a heading, text)], a reference that runs onto the next line put back together."""
    if path.suffix.lower() in (".docx", ".pdf"):
        import kit_doctext
        return [(b.kind == "heading", b.text) for b in kit_doctext.blocks(path)]
    out, open_ = [], False
    for ln in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        s = ln.strip()
        head = re.match(r"#{1,6}\s+(.*)", s)
        if head or not s:
            out += [(True, head.group(1))] if head else []
            open_ = False
        elif open_ and re.match(r"\s{2,}\S|[a-z]|https?:", ln):
            out[-1] = (False, out[-1][1] + " " + s)
        else:
            out.append((False, s))
            open_ = True
    return out


def read(path):
    """(the text outside the lists, [entries], how many lines of a list Kit couldn't read, whether it has a list)."""
    body, rows, lost, on, had = [], [], 0, False, False
    for heading, text in _lines(path):
        if HEAD.match(text):
            on = had = True
        elif heading or CHAPTER.match(text) and len(text) <= 80:
            on = False                                     # a chapter's own list ends where the next chapter starts
        elif not on:
            body.append(text)
        elif len(text) >= 15:
            e = entry(text)
            lost += e is None
            rows += [dict(e, file=path)] if e else []
    return "\n".join(body), rows, lost, had


def _way(e):
    """What can differ: the year, the edition, and how the name and the title are spelled."""
    return (e["year"], e["edition"], _flat(e["who"]), _flat(e["title"]))


def _say(w, e):
    return f"{w[0] or 'no year'}, {w[1] + ' ed.' if w[1] else 'no edition named'}, {e['who']}, {e['title']}"


def _names(files, every):
    twice = {f.name for f in every if sum(1 for x in every if x.name == f.name) > 1}
    return ", ".join(f"{f.parent.name}/{f.name}" if f.name in twice else f.name for f in files)


def files_of(argv):
    """The papers and chapters named, a folder's own among them, each once."""
    files = []
    for a in argv:
        p = pathlib.Path(os.path.expanduser(a))
        if not p.exists():
            raise Fail(f"no file or folder {a}")
        files += sorted(x for x in p.rglob("*") if x.suffix.lower() in SUFFIXES and x.is_file() and not x.name.startswith(("~$", "."))) if p.is_dir() else [p]
    files = list(dict.fromkeys(f.resolve() for f in files))
    if not files:
        raise Fail("cited FILE|FOLDER... [--all]: your papers and chapters, each with its list of references" if not argv else "no .docx, .md, .txt, or .pdf there")
    return files


def cmd_cited(argv):
    argv = list(argv)
    show_all = flag(argv, "--all")
    files = files_of(argv)
    from kit_authormore import cites
    rows, body, bare, unread, lost = [], {}, [], [], 0
    for f in files:
        try:
            body[f], got, n, had = read(f)
        except Exception as e:  # noqa: BLE001 - one file that can't be read is named, and the rest are still compared
            unread.append(f"{f.name} ({type(e).__name__}: {str(e)[:80]})")
            continue
        rows, lost = rows + got, lost + n
        bare += [] if had else [f]
    found = 0
    groups = sources(rows)
    for g in sorted(groups, key=lambda g: (_flat(g[0]["who"]), _flat(g[0]["title"]))):
        ways = {}
        for e in g:
            ways.setdefault(_way(e), []).append(e)
        where = lambda es: list(dict.fromkeys(e["file"] for e in es))  # noqa: E731
        ranked = sorted(ways.items(), key=lambda kv: (-len(where(kv[1])), -(kv[0][0] or 0), kv[0][1] == "", kv[0]))
        if len(ways) == 1:
            if show_all:
                print(f"{g[0]['title']} ({g[0]['who']}): one way, in {_names(where(g), files)}")
            continue
        found += 1
        print(f"{ranked[0][1][0]['title']} ({ranked[0][1][0]['who']}): cited {len(ways)} ways")
        for n, (w, es) in enumerate(ranked, 1):
            print(f"  {n}. {_say(w, es[0])}: {_names(where(es), files)}")
        differ = [name for i, name in enumerate(("the year", "the edition", "the author's name", "the title's spelling")) if len({w[i] for w in ways}) > 1]
        keep, tied = ranked[0], len(where(ranked[0][1])) == len(where(ranked[1][1]))
        print(f"  They differ in {' and '.join(differ) if len(differ) < 3 else ', '.join(differ[:-1]) + ', and ' + differ[-1]}. "
              + ("No way is used most, so 1 is only the newest: pick one from the copy you own." if tied else f"Most of them say 1. Pick one: keep 1, and change {_names([f for f in where(g) if f not in where(keep[1]) or any(e['file'] == f and _way(e) != keep[0] for e in g)], files)}."))
        uses = []
        for w, es in ranked[1:]:
            for f in where(es):
                n = sum(1 for who, y in cites(body[f]) if _flat(who) == w[2].split()[0] and y == str(w[0]))
                uses += [f"{_names([f], files)} ({n})"] if n else []
        if uses:
            print(f"  The text cites the others too, so change it there as well: {', '.join(uses)}.")
        if len({w[1] for w in ways}) > 1 or len({w[0] for w in ways}) > 1:
            print("  Another edition has other page numbers: check each page you cite before you change it.")
    if unread:
        print("Couldn't read: " + "; ".join(unread))
    if bare:
        print("No list of references (a line by itself that says References, Works Cited, or Bibliography) in: " + _names(bare, files))
    if lost:
        print(f"{lost} line{'s' if lost != 1 else ''} in the lists had no author and title Kit could find: look at those yourself.")
    print(f"{len(files) - len(unread)} file{'s' if len(files) - len(unread) != 1 else ''}, {len(groups)} source{'s' if len(groups) != 1 else ''}: "
          + (f"{found} cited more than one way." if found else "none cited more than one way." if groups else "nothing to compare.") + " By the words of each entry, for you to judge; no file was changed.")
    return 1 if found or unread else 0
