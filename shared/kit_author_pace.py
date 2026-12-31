"""kit_author_pace: the writing pace toward a date (kit-author pace; out of kit_author_rights in 1.9.7). Its commands and files are kit-author's."""
import datetime as dt
import os
import pathlib
import re
import sys

from kit_author_base import (
    CHAPTER, CONFIG, Fail, MS_SUFFIXES, PACE, SHARED, fmt, opt, parse_day, today,
)
from kit_author_books import books, find_book
import kit_ledger
import kit_logs
import kit_save


def pace_data(change=False):
    """The goals. CHANGE holds the file until the command is done, so a goal set meanwhile isn't saved over (1.9.13)."""
    d = kit_ledger.load(PACE, {"goals": {}}, desk="kit-author", for_update=change)
    d.setdefault("goals", {})
    return d


def keep_pace(d):
    kit_ledger.save(PACE, d, mode=kit_save.mode_of(PACE, 0o644), desk="kit-author")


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
    d = pace_data(change=True)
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
        keep_pace(d)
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
        keep_pace(d)
        print(f"Removed the writing goal for {picked[0]}.")
        return 0
    if words and len(picked) != 1:
        raise Fail('--words goes with one goal: pace "TITLE" --words N')
    missed = 0
    for t in picked:
        try:
            r = pace_report(t, goals[t], int(words.replace(",", "")) if words else None)
        except Fail as e:                                 # one manuscript it can't read doesn't stop the others (1.10)
            if len(picked) == 1:
                raise
            print(f"{t}: {e}")
            missed += 1
            continue
        print(f"{t}: {pace_text(r)}")
    keep_pace(d)
    return 1 if missed else 0


def pace_brief(mode):
    """The weekly review's pace lines; the morning brief keeps the day's count, quietly. A manuscript that can't be
    read is a line in the weekly review, never a stop."""
    if not PACE.exists():
        return []
    d = pace_data()
    lines, counted = [], {}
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
        if g.get("file"):
            counted[title] = r["words"]
        if mode == "weekly":
            lines.append(f"Writing pace for {title}: {pace_text(r, short=True)} (kit-author pace)")
    if counted:                          # counting takes a while: the day's counts go into the goals as they are now (1.9.13)
        try:
            with kit_ledger.edit(PACE, {"goals": {}}, desk="kit-author", mode=kit_save.mode_of(PACE, 0o644)) as now:
                for title, words in counted.items():
                    if title in now.get("goals", {}):
                        pace_log(now["goals"][title], words)
        except kit_ledger.LedgerBusy:    # someone is setting a goal: that comes first, and tomorrow's count is kept instead
            kit_logs.note()
    return lines
