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
"""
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


def work_only(md, extras=None):
    """The brief with only what's known to be work (see the module's notes)."""
    out, kind, pending, titled = [], "lines", None, False
    for line in md.splitlines():
        h = HEADING.match(line)
        if h:
            level, title = len(h.group(1)), h.group(2)
            if level == 1 and not titled:
                out += [line, ""]
                titled = True
                kind, pending = "lines", None
                continue
            if level <= 2 or kind == "lines" or pending is not None:
                kind = section_kind(title, extras)
                pending = None
                if kind == "whole":
                    out += ["", line] if out and out[-1].strip() else [line]
                elif kind == "lines":
                    pending = line             # shown only above a [work] line
                continue
            if kind == "whole":                # a sub-heading inside a work section
                out.append(line)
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


def writes_both(text_path, work_state):
    """Whether the run behind TEXT_PATH writes a work and a personal version: its work version is there, or it's
    one of the runs whose prompt writes both. (A failure notice, or a run with one text only, writes neither.)"""
    return work_state != "missing" or pathlib.Path(text_path or "").name in SPLIT_TEXTS
