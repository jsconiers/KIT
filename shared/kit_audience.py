#!/usr/bin/env python3
"""kit_audience: who a section of the brief is for, and the work-only copy that's published when personal publishing
is off (1.8.25). Standard library only.

Publishing for the phone (kit_inbox.publish, ONEDRIVE_PUBLISH_DIR) used to leave out only the sections whose
heading had a word on a short list (personal, pastoral, care, ...), so a new private section with any other heading
(a prayer list, premarital counseling, the clerk's records) went out with the rest. It's now the other way round:
with PUBLISH_PERSONAL off, a section is published only when it's known to be work, and everything else is left out.

  work_only(md, extras)   the brief with only what's work:
      - the title (the first top-level heading);
      - a section that's work by how Kit builds it (WORK_SECTIONS: meeting actions, commitments, meetings today, the
        phone approval code), or an extra section whose producer says it's work, whole;
      - from any other section (to-dos, waiting, the calendar, dates, ...) only the lines tagged [work], under its
        heading; a section with none is left out, heading and all;
      - an extra section whose producer says it's anything else (personal, church, care, Kit's own upkeep), and any
        heading the old word list names, left out whole, [work] lines too;
      - in every section, a line marked "(personal)" or "pastoral" is left out.
  extra_sections(kit)     {title: audience} for each briefs/extra-*.txt: its first line is the section's title in the
      brief. A hook in .install/brief.d declares its audience in a comment near its top:
          # kit-audience: church
      (work, mixed, personal, church, care, or kit; "mixed" means only its [work] lines are work). A hook that
      doesn't say is treated as private. Kit's own extra sections are listed in BUILTIN_EXTRAS.
  hook_audience(path)     a hook's declared audience, or "".

Delivery (deliver.py) and kit-replay --resend share one reading of a run's work and personal texts (side_text): with
work and personal items going different ways, the personal channels get only the run's personal text. When a run
that writes both versions (SPLIT_TEXTS) left the personal one missing or empty, its whole text (work items and all)
never goes to them in its place; they get a short notice naming the brief instead (1.8.25).

One audience decision for every outbound field (1.8.41):
  record(kit, run)        once Kit's own sections and the hooks' are written, before the model formats the brief
      (kit-briefprep before, through `kit-audience record`), each piece is recorded in briefs/audience-RUN.json: who
      produced it (a hook, or Kit's own step), the audience it declares, the file it came from, its title, and what
      each place gets of it: the phone, the work channels, OneDrive with PUBLISH_PERSONAL off, and with it on. Two
      producers that give one title different audiences are a conflict, and nothing of it goes anywhere it could be
      wrong. Publishing (kit_inbox.publish) and the audience preview (kit-audience preview) read that one record
      (extras_for), so what the preview shows is what's published, whatever changes in briefs/ in between.
  file_decision(path, kit)   whether a file may go to another model at all (a second opinion, a model lane): never
      from Kit's confidential folders (PROTECTED_FOLDERS: care notes, prayer requests, the signature, feedback,
      personal memory, the journal, receipts, the binder, the credit desk, Kit's own install, the decision journal)
      or a credit letter. kit_second_opinion and kit-lane both ask it.
"""
import datetime as dt
import json
import os
import pathlib
import re

AUDIENCES = ("work", "mixed", "personal", "church", "care", "kit", "private")

# Sections of the brief that are work by how Kit builds them (the morning and work-list prompts, deliver.py).
WORK_SECTIONS = {"meeting actions", "commitments", "meetings today", "phone approval"}

# Kit's own extra sections (run.sh and run.ps1 write briefs/extra-NAME.txt): who each is for.
BUILTIN_EXTRAS = {
    "ppmx-pulse": "work", "arch-digest": "work", "techdebt": "work", "templates": "work",
    "review-readiness": "work", "decisions-work": "work", "reference-facts": "work", "replies-owed": "work",
    "meeting-closure": "work", "dependency-radar": "work", "peer-lessons": "work",
    "loose-ends": "mixed", "timeoff": "mixed",
    "decisions-personal": "personal", "author": "personal", "feedback": "private",
    "mcp-watch": "kit", "docsite": "kit", "upkeep": "kit", "whatsnew": "kit", "health-trend": "kit", "toolwatch": "kit",
    "changes": "mixed", "unsent": "kit", "approvals": "kit", "tuning": "kit", "text-audit": "kit",   # 1.8.29
    "principles": "work",
    "handoffs-work": "work", "handoffs-church": "church", "handoffs-personal": "personal", "revisit": "work",  # 1.8.31
    "homelab": "personal",
    "queue-auto": "mixed", "timemap": "work", "archradar": "work",   # 1.8.32
    "selftest": "kit", "cooloff": "mixed", "wsjf": "work", "vendor-claims": "work", "lane": "kit",   # 1.8.33
    "vendor-exits": "work", "cmdb": "work",   # 1.8.40
    "sync-doctor": "kit", "travel": "personal",   # 1.8.41
    "dayfit": "mixed", "back": "mixed", "rehearsal": "kit", "hook-times": "kit",
    "fitness": "work",   # 1.8.42
    "quorum": "work", "errands": "personal",   # 1.8.46
    "power": "kit", "storage": "kit",   # 1.8.48
    "imposter": "personal", "memos": "personal",   # 1.8.49
    "lent": "personal", "purchases": "personal", "model-changes": "kit",   # 1.9.1
    "threads": "private", "later": "mixed", "promises": "mixed", "kept-answers": "mixed",   # 1.9.2
    "assumptions": "work", "retirements": "work", "sweep": "kit",
    "canaries": "kit", "privacy": "kit", "retire": "kit", "trials": "kit",   # 1.9.0
}

# The old word list stays as a second line of defence: a heading with one of these words is never work.
PERSONAL_HEADING = re.compile(r"(?i)personal|pastoral|care|trading|market|family|health|money|finance|journal")
PERSONAL_LINE = re.compile(r"(?i)\(personal\)|personal item|pastoral")
WORK_TAG = re.compile(r"(?i)\[work\]")
DECLARED = re.compile(r"^\s*(?:#|//|--|REM\b|::)\s*kit-audience:\s*([A-Za-z-]+)", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def norm(title):
    """A heading's words, for matching: no markdown, no count in brackets, no trailing colon, lower case. Words in
    brackets stay (1.8.40): "Handoffs (church)" and "Handoffs (personal)" are other sections than "Handoffs", and
    dropping the brackets let the work one's audience stand for all three."""
    t = re.sub(r"[*_`]", "", title or "")
    t = re.sub(r"\s*[(\[]\s*\d+[^)\]]*[)\]]\s*$", "", t)       # "Prayer list (3)" -> "prayer list"
    t = re.sub(r"[:.\s]+$", "", t.strip())
    return re.sub(r"\s+", " ", t).lower()


def audiences_by_key(extras):
    """{norm(title): audience} for the extra sections; a title two of them declare for different audiences is
    "conflict" (1.8.40), which nothing publishes until the hooks agree."""
    out = {}
    for t, a in (extras or {}).items():
        k = norm(t)
        out[k] = a if out.get(k, a) == a else "conflict"
    return out


def hook_audience(path):
    """The audience a brief.d hook declares in a comment near its top, or ""."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for _, line in zip(range(40), f):
                m = DECLARED.match(line)
                if m:
                    a = m.group(1).lower()
                    return a if a in AUDIENCES else "private"
    except OSError:
        pass
    return ""


def extra_audience(kit, name):
    """Who briefs/extra-NAME.txt is for: its brief.d hook's declaration, Kit's own list, or private."""
    hook = pathlib.Path(kit) / ".install" / "brief.d" / name
    if hook.is_file():
        return hook_audience(hook) or "private"
    return BUILTIN_EXTRAS.get(name, "private")


def extra_sections(kit):
    """{title: audience} for each extra section the run wrote (briefs/extra-*.txt)."""
    out = {}
    for f in sorted((pathlib.Path(kit) / "briefs").glob("extra-*.txt")):
        try:
            first = next((ln for ln in f.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()), "")
        except OSError:
            continue
        title = re.sub(r"^#+\s*", "", first).strip()
        if title:
            a = extra_audience(kit, f.stem[len("extra-"):])
            out[title] = a if out.get(title, a) == a else "conflict"     # two hooks, one title (1.8.40)
    return out


def section_kind(title, extras):
    """"whole" (all of it is work), "lines" (only its [work] lines), or "drop"."""
    key = norm(title)
    aud = audiences_by_key(extras).get(key)
    if aud is not None:
        return "whole" if aud == "work" else "lines" if aud == "mixed" else "drop"
    if PERSONAL_HEADING.search(title):
        return "drop"
    if key in WORK_SECTIONS:
        return "whole"
    return "lines"


MARKED = re.compile(r"(?i)[(\[](?:personal|church|care|private|pastoral)[)\]]|pastoral")


def nested_kind(title, extras, parent):
    """A heading's kind under a heading of kind PARENT ("" at the top), at any depth (1.8.44, N01: a church handoff
    one level under a work section went with it). What a section declares holds for everything under it unless a
    heading there says otherwise, and nothing under a dropped one comes back."""
    if parent == "drop":
        return "drop"
    if parent == "whole":
        aud = audiences_by_key(extras).get(norm(title))
        if aud is None:
            return "drop" if MARKED.search(title) else "whole"
    return section_kind(title, extras)


def work_only(md, extras=None):
    """The brief with only what's known to be work (see the module's notes)."""
    out, kind, pending, titled, above = [], "lines", None, False, []
    for line in md.splitlines():
        h = HEADING.match(line)
        if h:
            level, title = len(h.group(1)), h.group(2)
            if level == 1 and not titled:
                out += [line, ""]
                titled = True
                kind, pending = "lines", None
                continue
            while above and above[-1][0] >= level:
                above.pop()
            parent = above[-1][1] if above else ""
            kind, pending = nested_kind(title, extras, parent), None
            above.append((level, kind))
            if kind == "whole":
                out += ["", line] if parent != "whole" and out and out[-1].strip() else [line]
            elif kind == "lines":
                pending = line                 # shown only above a [work] line
            continue
        if kind == "drop" or PERSONAL_LINE.search(line):
            continue
        if kind == "whole":
            out.append(line)
        elif WORK_TAG.search(line):
            if pending is not None:
                out += ["", pending, ""]
                pending = None
            out.append(line)
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# The runs whose prompts write a work and a personal version beside the text (<text>-work.txt, -personal.txt), and
# the copy a run keeps when its text didn't go (briefs/unsent-MODE.txt, 1.8.40: a resend from that copy lost the sign
# that the run writes both, so a missing personal version let the whole text, work items and all, go to the phone).
SPLIT_TEXTS = ("latest-text.txt", "weekly-text.txt", "eod-text.txt", "worklist-text.txt",
               "unsent-morning.txt", "unsent-weekly.txt", "unsent-eod.txt", "unsent-worklist.txt")


def side_text(path):
    """One side's own short text: (text, state), state "ok", "nothing" (the run wrote NO TEXT), "missing", "empty"."""
    if not path:
        return "", "missing"
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return "", "missing"
    if not text:
        return "", "empty"
    if text == "NO TEXT":
        return "", "nothing"
    return text, "ok"


SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[\[A-Z0-9\"'(])")      # a sentence starts with a capital, a number or a tag


def final_check(side, text):
    """The last look at a side's text before it's frozen and sent, and the one the preview flags with, so the two
    never disagree (1.8.43, review R02: the preview flagged a [work] line in the phone's text and delivery sent it
    anyway): (text to send, [what was held]). The personal side never carries a sentence tagged [work]; the work side
    never carries a line marked personal (the rule the work copy of a brief follows). Only the held sentence or line
    is left out; the rest goes."""
    held, out = [], []
    for line in (text or "").splitlines():
        if side == "personal" and WORK_TAG.search(line):
            keep = []
            for s in SENTENCE.split(line):
                (held if WORK_TAG.search(s) else keep).append(s)
            if any(k.strip() for k in keep):
                out.append(" ".join(k for k in keep if k.strip()))
            continue
        if side == "work" and PERSONAL_LINE.search(line):
            held.append(line)
            continue
        out.append(line)
    return "\n".join(out).strip(), [h.strip() for h in held if h.strip()]


def writes_both(text_path, work_state):
    """Whether the run behind TEXT_PATH writes a work and a personal version: its work version is there, or it's
    one of the runs whose prompt writes both. (A failure notice, or a run with one text only, writes neither.)"""
    return work_state != "missing" or pathlib.Path(text_path or "").name in SPLIT_TEXTS


# ---- One audience decision for every outbound field (1.8.41) -----------------------------------------------------

RECORD_FORMAT = 1


def decide(audience):
    """What each place gets of a section for AUDIENCE (the conflict-aware one): the phone (the personal text), the
    work channels (the work text), OneDrive with PUBLISH_PERSONAL off (work_only), and OneDrive with it on.
    "whole", "tagged" (only its [work] lines), "untagged" (only the lines without [work]), or "none"."""
    if audience == "work":
        return {"phone": "none", "work": "whole", "onedrive": "whole", "onedrive_all": "whole"}
    if audience == "mixed":
        return {"phone": "untagged", "work": "tagged", "onedrive": "tagged", "onedrive_all": "whole"}
    if audience == "conflict":
        return {"phone": "none", "work": "none", "onedrive": "none", "onedrive_all": "whole"}
    return {"phone": "whole", "work": "none", "onedrive": "none", "onedrive_all": "whole"}


def producer(kit, name):
    """(who produced briefs/extra-NAME.txt, the audience it declares or "")."""
    hook = pathlib.Path(kit) / ".install" / "brief.d" / name
    if hook.is_file():
        return f"hook {name}", hook_audience(hook)
    if name in BUILTIN_EXTRAS:
        return f"Kit's {name}", BUILTIN_EXTRAS[name]
    return f"{name} (no hook or Kit step by that name)", ""


def record(kit, run, day=None):
    """Each piece the run's extra sections bring to the brief, and what each place gets of it (see the notes)."""
    kit = pathlib.Path(kit)
    pieces, titles = [], {}
    for f in sorted((kit / "briefs").glob("extra-*.txt")):
        try:
            first = next((ln for ln in f.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()), "")
        except OSError:
            continue
        title = re.sub(r"^#+\s*", "", first).strip()
        if not title:
            continue
        name = f.stem[len("extra-"):]
        who, declared = producer(kit, name)
        aud = extra_audience(kit, name)
        titles[title] = aud if titles.get(title, aud) == aud else "conflict"
        pieces.append({"name": name, "producer": who, "declared": declared, "audience": aud,
                       "source": f"briefs/{f.name}", "title": title, "key": norm(title)})
    amap = audiences_by_key(titles)
    for pc in pieces:
        eff = amap.get(pc["key"], pc["audience"])
        pc["decided"] = eff
        pc["decisions"] = decide(eff)
    return {"record": RECORD_FORMAT, "run": run, "date": (day or dt.date.today()).isoformat(),
            "made": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "pieces": pieces, "titles": titles}


def record_path(kit, run):
    return pathlib.Path(kit) / "briefs" / f"audience-{run}.json"


def write_record(kit, run, day=None):
    """The record, kept in briefs/audience-RUN.json (owner-only) for publishing and the preview to read."""
    rec = record(kit, run, day)
    p = record_path(kit, run)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(str(tmp), str(p))
    return rec


def load_record(kit, run, day=None):
    """The run's record for DAY (today), or None: none written, another day's, or not a record."""
    try:
        rec = json.loads(record_path(kit, run).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not isinstance(rec, dict) or rec.get("record") != RECORD_FORMAT or not isinstance(rec.get("titles"), dict)
            or rec.get("date") != (day or dt.date.today()).isoformat()):
        return None
    return rec


def extras_for(kit, run=None, day=None):
    """{title: audience} for the brief's extra sections: the run's record when it has one for DAY (the decision made
    before the brief was written), else what briefs/ says now."""
    rec = load_record(kit, run, day) if run else None
    return dict(rec["titles"]) if rec else extra_sections(kit)


def day_of(name):
    """The date in a brief's file name (2026-12-21.md, weekly-2026-12-21.md), or None."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})", str(name))
    try:
        return dt.date.fromisoformat(m.group(1)) if m else None
    except ValueError:
        return None


# Kit's confidential folders: nothing in them goes to another model (a second opinion, a model lane). One list for
# every place a file could leave by (1.8.41: kit-lane read any file it was given, and prayer requests weren't on it).
PROTECTED_FOLDERS = ("care", "church/prayer", "letters/signature", "feedback", "memory/personal", "journal",
                     "receipts", "binder", "credit", ".install", "decision-journal", "memos", "inbox/memos",
                     "household", "offline", "quarter", "career", "threads", "papers")


def declared_private(kit):
    """The folders you've declared private or care in .install/privacy.json (kit-privacy declare), which Kit closes to
    texted questions, chats, and other models along with its own lists (1.9.1). A declaration file that can't be read
    could have named any folder, so until it's fixed every folder counts."""
    kit = pathlib.Path(kit).expanduser()
    p = kit / ".install" / "privacy.json"
    if not p.exists():
        return ()
    try:
        got = json.loads(p.read_text(encoding="utf-8-sig"))["folders"]
        if not all(d["audience"] in AUDIENCES for d in got.values()):
            raise ValueError("an audience Kit doesn't know")
        names = [n.strip("/") for n, d in got.items() if d["audience"] in ("private", "care")]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        names = [d.name for d in kit.iterdir() if d.is_dir()]
    return tuple(sorted(n for n in names if n))


def closed_to(listed, kit):
    """One of Kit's lists of closed folders, with your own declared ones added where it doesn't already cover them."""
    return tuple(listed) + tuple(n for n in declared_private(kit) if not any(n == d or n.startswith(d + "/") for d in listed))


def file_decision(path, kit):
    """Why Kit won't send this file to another model, or None: one of Kit's confidential folders, or a credit
    letter. A file outside Kit's folder is yours to send."""
    kit = pathlib.Path(kit).expanduser().resolve()
    path = pathlib.Path(path).expanduser().resolve()
    try:
        inside = path.relative_to(kit).as_posix()
    except ValueError:
        return None
    for d in closed_to(PROTECTED_FOLDERS, kit):
        if inside == d or inside.startswith(d + "/"):
            return f"{d}/ is one of Kit's confidential folders, so nothing in it goes to another model"
    if re.match(r"letters/[^/]*credit[^/]*/", inside, re.I):
        return "credit letters never go to another model"
    return None
