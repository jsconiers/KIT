"""kit_pack: what the morning brief reads, put in one place before the model starts (1.10.1).

The model used to open some thirty small files, a few at a time, and wait on itself between each lot; the to-do list it opened
was nine parts finished items. Now Kit puts what the brief's steps read into one or two files under briefs/ahead/, and the
prompt tells the model to read those first and open nothing in them again.

  build(kit, hygiene, now)   write briefs/ahead/reading-1.md (and -2, -3: each small enough to be read in one go) and
                             briefs/ahead/reading-note.txt, the words added to the prompt. Returns (the files, what's in them,
                             what couldn't be read). HYGIENE is kit-queue hygiene's answer, or "" when it gave none
  clear(kit)                 take them away: a run that builds none must never find an older one
  open_items(text)           the to-do list without its finished part
  length(kit)                BRIEF_WORDS, the words the brief is asked to keep to (2000; 0 for no limit)
  over(kit, brief)           "" when BRIEF is within that length (and a tenth more), else a line for the log

Nothing is left out quietly: the finished part of the to-do list is named as left out, and a file that couldn't be read is named in
the note, so the model opens it itself. Two kinds of file are never copied here: the care list and the personal notes' index stay
where they are, and the note says to read them there. Mail and the calendar keep their mark as text from outside. Kit writes
STATUS.md afresh each morning, so that is read from its own file too. BRIEF_PACK="off" leaves the reading to the model, as before.
Standard library only; Python 3.8.
"""
import datetime as dt
import pathlib
import re

import kit_save
import kit_untrusted
from kit_day import today

PART = 45_000                  # characters in one file: what the model's reader gives back whole
MOST = 4 * PART                # one file longer than this stays where it is, and the note says so: a list gone wrong isn't the whole morning's reading
LINE = 1_500                   # and in one line, folded at a space
NOTE = "reading-note.txt"
WORDS = 2000
OWN = ("STATUS.md", "memory/personal/INDEX.md", "care/care-list.md")       # read where they are, never copied


def setting(kit, key, default=""):
    import kit_runconfig
    return kit_runconfig.at(pathlib.Path(kit) / ".install/shared/morning/config", key, default).strip()


def is_on(kit):
    return setting(kit, "BRIEF_PACK", "on").lower() not in ("off", "no", "0", "false")


def length(kit):
    raw = setting(kit, "BRIEF_WORDS", "")
    return int(raw) if raw.isdigit() and (raw == "0" or 300 <= int(raw) <= 20000) else WORDS


def folder(kit):
    return pathlib.Path(kit) / "briefs" / "ahead"


def clear(kit):
    for p in [*folder(kit).glob("reading-*.md"), folder(kit) / NOTE]:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def open_items(text):
    """(the to-do list up to its "Done" heading and after the next one, how many finished items that leaves out)."""
    keep, left, done = [], 0, False
    for ln in text.split("\n"):
        if re.match(r"##\s", ln):
            done = bool(re.match(r"##\s+Done\b", ln, re.I))
        if done:
            left += bool(re.match(r"\s*-\s*\[[xX]\]", ln))
        else:
            keep.append(ln)
    return "\n".join(keep).rstrip() + "\n", left


def _fold(text):
    out = []
    for ln in text.split("\n"):
        while len(ln) > LINE:
            cut = ln.rfind(" ", LINE // 2, LINE)
            cut = cut if cut > 0 else LINE
            out.append(ln[:cut])
            ln = ln[cut:]
        out.append(ln)
    return "\n".join(out)


def _wanted(kit, day, now):
    """[(path, kind)] in the order the brief's steps take them, for the ones that are there."""
    b, iso = kit / "briefs", day.isoformat()
    names = [(b / "health.txt", ""), (b / "audit.txt", "")]
    weekly = b / "audit-weekly.md"
    try:
        if (now - dt.datetime.fromtimestamp(weekly.stat().st_mtime)).days < 7:
            names.append((weekly, ""))
    except OSError:
        pass
    names += [(b / "kit-release-notes.md", "notes"), (kit / "QUEUE.md", "queue"), (kit / "letters/log.md", ""), (b / "dates.txt", ""), (b / "renewals.txt", "")]
    names += [(p, "") for p in sorted(b.glob("extra-*.txt"))]
    names += [(b / "ahead/calendar.txt", "calendar"), (b / "ahead/mail.txt", "mail")]
    names += [(b / n, "") for n in ("pending-actions.md", "requests.md", "phone-approvals.md", "pending-commitments.md", f"triage-{iso}.md", f"awaiting-{iso}.md")]
    names += [(p, "") for p in sorted((b / "meetprep").glob("*.md")) if iso in p.name]
    return [(p, k) for p, k in names if p.exists()]


def _page(path, kind):
    """(what the model reads of PATH, a word on what was left out), or None when the file has nothing for today."""
    text = path.read_text(encoding="utf-8")
    said = ""
    if kind == "notes" and text.lstrip().startswith("Shown in the brief"):
        return None
    if kind == "queue":
        text, left = open_items(text)
        said = f"{left} finished items left out" if left else ""
    elif kind in ("mail", "calendar"):                   # Kit's own first line says how old it is; the rest came from outside
        first, _, rest = text.partition("\n\n")
        text = first + "\n\n" + kit_untrusted.wrap(rest.strip(), "the inbox" if kind == "mail" else "the calendar", kind)
    elif kit_untrusted.marked(text):
        text = kit_untrusted.wrap_saved(text)
    return (text.strip(), said) if text.strip() else None


def build(kit, hygiene="", now=None):
    kit, now = pathlib.Path(kit), now or dt.datetime.now()
    clear(kit)
    pages, names, missed = [], [], []
    for path, kind in _wanted(kit, today(), now):
        rel = path.relative_to(kit).as_posix()
        try:
            got = _page(path, kind)
        except (OSError, ValueError) as e:
            missed.append(f"{rel} ({type(e).__name__})")
            continue
        if got and len(got[0]) > MOST:
            missed.append(f"{rel} ({len(got[0]):,} characters, too long to copy: take the part the step needs)")
        elif got:
            pages.append(f"===== {rel}" + (f" ({got[1]})" if got[1] else "") + "\n" + _fold(got[0]) + "\n")
            names.append(rel)
    if len(hygiene) > MOST:
        missed.append(f"the queue hygiene report ({len(hygiene):,} characters: run kit-queue hygiene, take its first 50 lines, and say in the brief how many items it lists)")
    elif hygiene.strip():
        pages.append("===== kit-queue hygiene --json, run just now\n" + _fold(hygiene.strip()) + "\n")
        names.append("the queue hygiene report")
    else:
        missed.append("the queue hygiene report (run kit-queue hygiene --json as step 2 says)")
    parts = [""]
    for page in pages:
        while page:
            room = PART - len(parts[-1])
            if len(page) <= room:
                parts[-1] += page + "\n"
                break
            if parts[-1] and len(page) <= PART:          # a page goes whole into the next file when it fits there
                parts.append("")
                continue
            cut = page.rfind("\n", 0, max(room, 1)) + 1
            if cut <= 0:
                parts.append("")
                continue
            parts[-1] += page[:cut]
            page = "===== (the same, continued)\n" + page[cut:]
            parts.append("")
    files = []
    for i, text in enumerate([p for p in parts if p.strip()], 1):
        p = folder(kit) / f"reading-{i}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        kit_save.text(p, text, 0o600)
        files.append(p.relative_to(kit).as_posix())
    kit_save.text(folder(kit) / NOTE, note(kit, files, names, missed, now), 0o600)
    return files, names, missed


def note(kit, files, names, missed, now):
    """The words added to the prompt."""
    own = [n for n in OWN if (kit / n).exists()]
    out = [f"What steps 1 and 2 read is already gathered (at {now:%H:%M}) in " + " and ".join(files) + ". In your first turn read "
           + ("it" if len(files) == 1 else "them all") + (", and " + ", ".join(own) + " from their own files," if own else "")
           + " together. Each part starts with ===== and the file it came from: " + ", ".join(names) + ". Don't open those files again, and don't "
           "list folders to look for more: a file the steps name that isn't there doesn't exist today or has nothing in it. The queue hygiene report "
           "is the answer to the command step 2 names, so don't run that again. Finished to-dos are left out of QUEUE.md's part; "
           "open the file itself only if a step needs one."]
    if missed:
        out.append("These couldn't be gathered, so read each yourself as the steps say: " + "; ".join(missed) + ".")
    out.append("Ask for everything else that doesn't wait on something in one turn: the trading tools together, and the messages you need to open "
               "together, each with the mail command and the message's id as the list gives it. The list already has every message's subject. To look "
               "further back for a subject, where the mail command has a search, make one search with all the words in it (kitmail search \"WORDS\" --also \"OTHER WORDS\"), "
               "not several: each one goes through the whole inbox.")
    return "\n\n".join(out) + "\n"


def asked(kit):
    """The line that asks for the brief's length, or "" when there's no limit."""
    n = length(kit)
    return "" if not n else (
        f"Keep the brief to about {n:,} words. Every alert, audit issue, deadline, overdue item and decision stays; "
        "shorten the reasons, say a thing once, and give the lower-priority to-dos a line each.")


def over(kit, brief):
    n = length(kit)
    if not n:
        return ""
    try:
        words = len(pathlib.Path(brief).read_text(encoding="utf-8").split())
    except (OSError, ValueError):
        return ""
    return f"the brief is {words:,} words, over the {n:,} it's asked to keep to (BRIEF_WORDS)" if words > n * 1.1 else ""
