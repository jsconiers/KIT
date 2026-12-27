"""kit_coveredmore: what you may reuse, from the record, and cited the way the course asks (1.9.9), for `kit-library covered`.

1.9.8's `covered` tells what a piece of work is from where it's kept: a folder named "papers" reads as handed in, one named "books" as
in print. That is a guess from a name. Two records know better, and this asks them:

  the book ledger   kit-author's own list (author/books.json): a book that has launched is in print; one still being written, edited
                    or produced is not, wherever its chapters are kept
  your own desks    each a file in .install/covered.d/NAME.py that says what was really handed in or printed. A course desk is one.

      WHO = "the course desk"                       # how a line names it
      def records(kit):                             # each: title, what ("handed in" | "in print" | "not in print"), and, when known,
          return [{"title": "Paper 2: operations", "what": "handed in", "on": "2026-10-12", "where": "OPS-601", "file": "paper-2.docx"}]
      def style(kit, course=None):                  # optional: the citation style the syllabus names, as (style, the course), or None
          return ("APA 7", "OPS-601")

  books(kit, today)            the book ledger's rows, in the shape above
  desks(kit)                   (rows, [(who, style function)], [(file, what went wrong, "ask" or "rows")])
  match(hit, rows)             the row that is this piece of work, or None: its file's name, else its title (kit_same.titled, strict:
                               nothing else says they're one), else the book whose title its own title or folders carry
  settle(kind, word, row)      (kind, what decided it) once the record has spoken. It never moves a piece marked work, or someone else's
  also(words, rows, taken)     the record's rows on the subject that no piece in the library answered to
  me(text)                     {"cite me as", "school", "imprint", "style"} from reuse.md
  style_of(text)               ("apa" | "mla" | "chicago" | "harvard", the words to show), or (None, the words) for one Kit can't set
  from_file(path)              (author, year, title) when a reference's file is named as a reference manager names it; else nothing
  cite(key, src)               (the citation, [what was left blank]) for a book, a paper handed in, or another piece

A citation is filled from what the records hold and nothing else. What they don't hold is left blank and marked in square brackets,
never guessed. Titles stay as recorded. Read only; standard library and Kit's own readers only.
"""
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re

NOT_LAUNCHED = ("writing", "editing", "production")
WHATS = ("handed in", "in print", "not in print")
STYLES = {"apa": "APA", "mla": "MLA", "chicago": "Chicago", "harvard": "Harvard"}
SAME_SHAPE = {"turabian": "chicago", "sbl": "chicago", "cmos": "chicago", "cms": "chicago"}      # set in Chicago's shape
SMALL = {"a", "an", "and", "the", "of", "on", "in", "for", "to", "with", "about", "from", "my", "our", "is", "are", "at", "by", "or"}


def _day(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _fmt(d):
    return d.strftime("%d-%b-%Y")


# ------------------------------------------------------------------ the records
def books(kit, today=None):
    """The book ledger as rows: a launched book is in print from its launch day; the rest are not in print yet."""
    import kit_day
    today = today or kit_day.today()
    try:
        data = json.loads((pathlib.Path(kit) / "author" / "books.json").read_text(encoding="utf-8"))
        rows = data.get("books", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        return []
    out = []
    for b in rows:
        if not isinstance(b, dict) or not str(b.get("title") or "").strip():
            continue
        status, launch = str(b.get("status") or "").lower(), _day(b.get("launch") or "")
        out_now = status == "launched" and not (launch and launch > today)
        out.append({"title": str(b["title"]).strip(), "what": "in print" if out_now else "not in print", "on": launch.isoformat() if launch and out_now else "", "where": str(b.get("series") or "").strip(),
                    "who": "the book ledger", "status": status or "not said", "book": True})
    return out


def desks(kit):
    """What your own desks say, from .install/covered.d/*.py. A desk that can't be asked is named and left out: the rest still answer."""
    rows, styles, unread = [], [], []
    folder = pathlib.Path(kit) / ".install" / "covered.d"
    for p in sorted(folder.glob("*.py")) if folder.is_dir() else []:
        try:
            spec = importlib.util.spec_from_file_location(f"kit_covered_{p.stem}", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            who = " ".join(str(getattr(m, "WHO", "") or p.stem).split())[:60]
            got = m.records(kit) if hasattr(m, "records") else []
            n = 0
            for r in got if isinstance(got, list) else []:
                if not isinstance(r, dict) or not str(r.get("title") or "").strip() or r.get("what") not in WHATS:
                    continue
                day = _day(r.get("on") or "")
                rows.append({"title": " ".join(str(r["title"]).split())[:200], "what": r["what"], "on": day.isoformat() if day else "", "where": " ".join(str(r.get("where") or "").split())[:80],
                             "file": os.path.basename(str(r.get("file") or "")).lower(), "who": who, "book": False})
                n += 1
            if isinstance(got, list) and n < len(got):
                unread.append((p.name, f"{len(got) - n} of its rows had no title, or a \"what\" that isn't one of {', '.join(WHATS)}", "rows"))
            if callable(getattr(m, "style", None)):
                styles.append((who, m.style))
        except Exception as e:  # noqa: BLE001 - a desk of your own is your code: whatever it raises, the library's answer still comes
            unread.append((p.name, f"{type(e).__name__}: {str(e)[:120]}", "ask"))
    return rows, styles, unread


def _words(text):
    return [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if w not in SMALL]


def _carries(text, title):
    """Does TEXT carry a book's TITLE: its words in order, as whole words? The part before a colon is enough ("Forty Days: a devotional")."""
    for t in (title, title.split(":")[0]):
        want = _words(t)
        if len(want) >= 2 or (len(want) == 1 and len(want[0]) >= 5):
            between = r"[\W_]+(?:(?:" + "|".join(sorted(SMALL)) + r")[\W_]+)*"          # the small words a title drops in a file's name
            if re.search(r"(?<![a-z0-9])" + between.join(re.escape(w) for w in want) + r"(?![a-z0-9])", str(text or "").lower()):
                return True
    return False


def match(hit, rows):
    """(the row, why they're one) for the record's row that is this piece of work, or (None, "")."""
    import kit_same
    name = os.path.basename(str(hit.get("path") or "")).lower()
    for r in rows:
        if r.get("file") and r["file"] == name:
            return r, "the file it names"
    best = (0.0, None, "")
    for r in rows:
        if r["book"]:
            continue
        score, why = kit_same.titled(hit.get("title") or "", r["title"], strict=True)
        if score > best[0]:
            best = (score, r, why)
    if best[1] is not None:
        return best[1], best[2]
    where = " ".join([str(hit.get("title") or "")] + re.split(r"[\\/]+", os.path.dirname(str(hit.get("path") or "")))[-3:])
    for r in sorted((r for r in rows if r["book"]), key=lambda r: -len(r["title"])):
        if _carries(where, r["title"]):
            return r, "its title or folder carries the book's"
    return None, ""


def settle(kind, word, row):
    """(kind, what decided it, True when the record decided). WORD is the word of its place that 1.9.8 went by."""
    if row is None or kind in ("work", "someone else's"):
        return kind, word, False
    when = f" {_fmt(_day(row['on']))}" if _day(row["on"]) else ""
    if row["what"] == "handed in":
        return "handed in", f"{row['who']}: handed in{when}" + (f" for {row['where']}" if row["where"] else ""), True
    if row["what"] == "in print":
        return "published", f"{row['who']}: {row['title']}" + (f", launched{when}" if when else " is in print" if row["book"] else ", in print"), True
    if kind != "published":                               # not in print changes only a piece its place called printed
        return kind, word, False
    return "yours", f"{row['who']}: {row['title']} " + (f"is still in {row['status']}" if row.get("status") in NOT_LAUNCHED else "isn't in print yet"), True          # a chapter of a book that hasn't launched is yours


def also(words, rows, taken):
    """The record's rows on the subject that the library had no piece for: every word of the subject is in the row's title."""
    want = set(_words(words))
    if not want:
        return []
    return [r for r in rows if id(r) not in taken and r["what"] != "not in print" and want <= set(_words(r["title"]))]


# ------------------------------------------------------------------ cited the way the course asks
ME_KEYS = {"cite me as": "cite me as", "cite as": "cite me as", "my name": "cite me as", "school": "school", "university": "school", "institution": "school", "imprint": "imprint",
           "publisher": "imprint", "style": "style", "citation style": "style"}


def me(text):
    """What reuse.md says about citing: "- cite me as: Rivera, Pat A.", "- school: ...", "- imprint: ...", "- style: APA 7"."""
    out = {}
    for ln in (text or "").splitlines():
        m = re.match(r"^\s*[-*]\s*(.+?)\s*:\s*(.+?)\s*$", ln)
        key = ME_KEYS.get(m.group(1).lower().strip("*_ ")) if m else None
        if key:
            out[key] = " ".join(m.group(2).split())[:120]
    return out


def style_of(text):
    """The style's own name stands when it's all that was said ("apa" is APA); one set in another's shape says so."""
    said = " ".join(str(text or "").split())
    low = said.lower()
    for key in ("apa", "mla", "chicago", "harvard", "turabian", "sbl", "cmos", "cms"):
        if re.search(r"(?<![a-z])" + key + r"(?![a-z])", low):
            real = SAME_SHAPE.get(key, key)
            if low == key:
                said = STYLES[real] if real == key else {"turabian": "Turabian", "sbl": "SBL", "cmos": "Chicago", "cms": "Chicago"}[key]
            return real, said + (" (set in Chicago's shape)" if key in ("turabian", "sbl") else "")
    return None, said


def _name(text):
    """A name as each style writes it. "Rivera, Pat A." or "Pat A. Rivera"; a family name alone stays as it is."""
    text = " ".join(str(text or "").split()).rstrip(".")
    if not text:
        return None
    if "," in text:
        last, given = [x.strip() for x in text.split(",", 1)]
    else:
        parts = text.split()
        last, given = parts[-1], " ".join(parts[:-1])
    first = [w[0].upper() for w in re.findall(r"[^\W\d_][\w'\u2019-]*", given)]
    return {"last": last, "full": f"{last}, {given}" if given else last, "apa": (f"{last}, " + " ".join(i + "." for i in first)) if first else last,
            "harvard": (f"{last}, " + "".join(i + "." for i in first)) if first else last}


def from_file(path):
    """(author, year, title) when a reference's file is named the way a reference manager names it: "Rivera - 2019 - Title",
    "Rivera (2019) Title", "Rivera_2019_Title". Anything else gives ("", None, ""): Kit doesn't guess whose work a file is."""
    stem = os.path.splitext(os.path.basename(str(path or "")))[0]
    m = re.match(r"^([^\W\d_][\w'\u2019-]+(?:(?:,? (?:and|&) | )[^\W\d_][\w'\u2019.-]+){0,3}?(?: et al\.?)?)\s*(?:[-_]\s*|\(\s*|\s)((?:19|20)\d\d)[a-z]?\s*(?:\)\s*[-_.]?\s*|[-_]\s*)(\S.*)$", stem)
    return (m.group(1).strip(), int(m.group(2)), " ".join(m.group(3).replace("_", " ").split())) if m else ("", None, "")


def _stop(text):
    return text if text[-1:] in ".?!" else text + "."


def cite(key, src):
    """SRC: {"kind": "book" | "paper" | "other", "author", "year", "title", "publisher", "course", "school"}; a part Kit doesn't hold is
    None or "". Returns (the citation, [the parts left blank])."""
    blank = []

    def part(name, mark):
        v = src.get(name)
        if not v:
            blank.append(mark)
            return f"[{mark}]"
        return str(v)
    who = _name(src.get("author"))
    if not who:
        blank.append("your name" if src.get("mine") else "author")
    a_full, a_apa, a_h = (who["full"], who["apa"], who["harvard"]) if who else ((f"[{blank[-1]}]",) * 3)
    year, title = part("year", "year"), str(src.get("title") or "").strip() or "[title]"
    t_stop = title if title[-1:] in "?!" else title + "."
    if src["kind"] == "paper":
        course = f"{src['course']}, " if src.get("course") else ""
        school = part("school", "school")
        text = {"apa": f"{a_apa.rstrip('.')}. ({year}). *{title}* [Unpublished manuscript]. {course}{school}.",
                "mla": f"{a_full.rstrip('.')}. \"{t_stop}\" {year}. {course}{school}. Unpublished paper.",
                "chicago": f"{a_full.rstrip('.')}. \"{t_stop}\" Unpublished paper, {course}{school}, {year}.",
                "harvard": f"{a_h} ({year}) *{title}*. Unpublished paper. {course}{school}."}[key]
    else:
        pub = part("publisher", "publisher")
        text = {"apa": f"{a_apa.rstrip('.')}. ({year}). *{title}*{'' if title[-1:] in '?!' else '.'} {pub}.",
                "mla": f"{a_full.rstrip('.')}. *{title}*{'' if title[-1:] in '?!' else '.'} {pub}, {year}.",
                "chicago": f"{a_full.rstrip('.')}. *{title}*{'' if title[-1:] in '?!' else '.'} {pub}, {year}.",
                "harvard": f"{a_h} ({year}) *{title}*{'' if title[-1:] in '?!' else '.'} {pub}."}[key]
    return _stop(text), list(dict.fromkeys(blank))


def source(row_out, record, mine):
    """What Kit's records hold for one piece to cite: ROW_OUT is covered's own row, RECORD the record's row for it (or None), MINE what
    reuse.md says about you."""
    kind = row_out["kind"]
    if kind == "someone else's":
        who, year, rest = from_file(row_out["path"])
        return {"kind": "other", "author": who, "year": year, "title": rest or row_out["title"], "publisher": "", "mine": False, "read": bool(who)}
    day = _day(record["on"]) if record else None
    if kind == "handed in":
        return {"kind": "paper", "author": mine.get("cite me as", ""), "year": day.year if day else None, "title": record["title"] if record and not record["book"] else row_out["title"],
                "course": record["where"] if record else "", "school": mine.get("school", ""), "mine": True}
    return {"kind": "book", "author": mine.get("cite me as", ""), "year": day.year if day else None, "title": record["title"] if record and record["book"] else row_out["title"],
            "publisher": mine.get("imprint", ""), "mine": True}


def which_style(asked, course, styles, mine, kit):
    """(key, the words, where it came from, a problem). --style first, then the course's desk, then reuse.md."""
    if asked:
        key, words = style_of(asked)
        return key, words, "--style", "" if key else f"Kit sets APA, MLA, Chicago (Turabian and SBL in its shape) and Harvard, not {asked!r}"
    for who, fn in styles:
        try:
            got = fn(kit, course) if course else fn(kit)
        except Exception as e:  # noqa: BLE001 - your own desk's code
            return None, "", who, f"{who} couldn't say ({type(e).__name__}: {str(e)[:80]})"
        if got:
            words, of = (got[0], got[1]) if isinstance(got, (list, tuple)) and len(got) >= 2 else (str(got), course or "")
            key, words = style_of(words)
            return key, words, f"the style {of + chr(39) + 's syllabus' if of else 'the syllabus'} names ({who})", "" if key else f"{who} names {words!r}, which Kit can't set: --style apa, mla, chicago or harvard"
    if course and styles:
        return None, "", "", f"{styles[0][0]} names no style for {course}"
    if mine.get("style"):
        key, words = style_of(mine["style"])
        return key, words, "reuse.md", "" if key else f"reuse.md names {words!r}, which Kit can't set: --style apa, mla, chicago or harvard"
    return None, "", "", ("no desk of yours names a course's style, and reuse.md has none: " if not styles else f"{styles[0][0]} names no one style for the courses you're in: --course CODE, or ") \
        + "--style apa (or mla, chicago, harvard), or a line \"- style: APA 7\" in memory/context/reuse.md"
