"""kit_daily: shared helpers for Kit's daily-workflow tools (kit-wins, kit-oneonone, kit-meetprep,
kit-triage, kit-awaiting).

Paths come from KIT_DIR (default ~/Claude/Agents/kit). Everything here reads local files only;
nothing reaches outside this computer, sends, or moves mail.
"""
import codecs
import datetime as dt
import os
import pathlib
import re
import sys
import kit_save
import kit_day
import kit_mdtable

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
CONTEXT = KIT / "memory/context"
BRIEFS = KIT / "briefs"
CONFIG = KIT / ".install/shared/morning/config"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
STOP = set("""a an and are as at be by for from has have in is it of on or re fw fwd the to with
our your you we i me my this that will can not meeting call sync update weekly review""".split())


def today():
    return kit_day.today()                    # Kit's one today (1.9.7)


def now():
    return kit_day.now()                      # and its one now (1.9.9)


def fmt(d):
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}" if d else ""


def parse_date(s):
    """DD-Mmm-YYYY, YYYY-MM-DD, 'Mon 19-Oct-2026 09:00', or an ISO datetime. None if none found."""
    return kit_day.within(s)


def _older(e):
    """A byte an older Kit on Windows wrote in the system's own encoding (1.9.3): the letter it was, not a hole."""
    return e.object[e.start:e.start + 1].decode("cp1252" if os.name == "nt" else "ascii", "ignore"), e.start + 1


codecs.register_error("kit-older", _older)


def read(path):
    """A file's text, "" when it can't be read. UTF-8 on every system: on Windows it was read in the system's encoding, so "\u00a7" came
    back as two letters, and was saved that way (1.9.3)."""
    try:
        return pathlib.Path(path).read_text(encoding="utf-8", errors="kit-older")
    except OSError:
        return ""


def write(path, text):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(path, text, 0o600)
    return path


def setting(text, field):
    """The value of a '- **Field:** value' line in a setup file, or ''."""
    m = re.search(r"^- \*\*" + re.escape(field) + r":\*\*\s*(.+?)\s*$", text, re.M)
    return m.group(1).strip() if m else ""


def owner():
    m = re.search(r'^OWNER_NAME="?([^"\n]+)"?', read(CONFIG), re.M)
    return m.group(1).strip() if m else "Owner"


def library_root():
    m = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`", read(CONTEXT / "library.md"))
    return pathlib.Path(os.path.expanduser(m.group(1))) if m else None


def mask(s):
    """Replace email addresses so they never land in a brief."""
    return EMAIL.sub("[address]", s or "")


def clip(s, n):
    s = " ".join(mask(s).split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def slug(s, n=48):
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return (s[:n].rstrip("-") or "item")


def words(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) > 2 and w not in STOP}


STATUS_AT_END = re.compile(r"\b(confirmed|dropped)\b(?:\s+(?:on\s+)?[\w(),/.-]+){0,2}\s*$", re.I)


def proposal_status(line):
    """proposed, confirmed, or dropped for a proposal line in briefs/pending-*.md, or None when the line isn't one.
    A table row goes by its cells (one that is exactly the status). A "- [action]" line goes by what follows the
    action except its fields ("confirmed 29-Nov-2026", "dropped"), by its status: field, and by a status written at
    the end of the line ("source: [PM] dropped"), so an owner or a due date "to be confirmed", or an action about
    "dropped packets", doesn't decide it (1.8.6)."""
    s = (line or "").strip()
    if s.startswith("|"):
        if re.fullmatch(r"[|\s:-]+", s):
            return None
        cells = [c.lower() for c in kit_mdtable.cells(s)]
        return next((st for st in ("dropped", "confirmed", "proposed") if st in cells), None)
    m = re.match(r"[-*]\s*\[action\]\s*(.+)$", s, re.I)
    if not m:
        return None
    parts = [p.strip() for p in m.group(1).split("|")][1:]
    end = STATUS_AT_END.search(re.sub(r"\bto be confirmed\b", "", parts[-1], flags=re.I)) if parts else None
    judged = [end.group(1)] if end else []          # "source: [PM] dropped": marked at the end of the line
    for part in parts:
        key, sep, value = part.partition(":")
        key = key.strip().lower()
        if sep and re.fullmatch(r"[a-z][a-z ]{0,20}", key):
            if key == "status":
                judged.append(value)
            elif key in ("confirmed", "dropped"):
                judged.append(key)
        else:
            judged.append(part)
    text = re.sub(r"\bto be confirmed\b", "", " ".join(judged), flags=re.I)
    if re.search(r"\bdropped\b", text, re.I):
        return "dropped"
    return "confirmed" if re.search(r"\bconfirmed\b", text, re.I) else "proposed"


def norm_subject(s):
    s = (s or "").strip()
    while True:
        t = re.sub(r"^\s*(re|fw|fwd|aw|wg|tr)\s*(\[\d+\])?\s*:\s*", "", s, flags=re.I)
        t = re.sub(r"^\s*\[(external|ext)\]\s*", "", t, flags=re.I)
        if t == s:
            break
        s = t
    return " ".join(s.lower().split())


def is_reply(subject):
    return bool(re.match(r"^\s*(re|aw)\s*(\[\d+\])?\s*:", subject or "", re.I))


# kitmail inbox listing: "*  3  19-Oct 09:12  Sender name (28 wide)  Subject"
LISTING = re.compile(r"^(?P<flag>[ *])\s*(?P<n>\d+)\s{2}(?P<when>\d{2}-[A-Z][a-z]{2} \d{2}:\d{2}|\s{12})\s{2}"
                     r"(?P<sender>.{28})\s{2}(?P<subject>.*)$")


def parse_listing(text, base=None):
    """Messages from `kitmail inbox`-style lines: unread, n, when (datetime or None), sender, subject."""
    base = base or today()
    out = []
    for line in (text or "").splitlines():
        m = LISTING.match(line)
        if not m:
            continue
        when = None
        if m["when"].strip():
            d, t = m["when"].split()
            day, mon = d.split("-")
            if mon in MONTHS:
                for year in (base.year, base.year - 1):          # a day that isn't one gives no time, and the line is kept (1.10)
                    try:
                        cand = dt.datetime(year, MONTHS.index(mon) + 1, int(day), *map(int, t.split(":")))
                    except (ValueError, TypeError):
                        continue
                    if cand.date() <= base + dt.timedelta(days=1):
                        when = cand
                        break
        out.append({"unread": m["flag"] == "*", "n": int(m["n"]), "when": when,
                    "sender": m["sender"].strip(), "subject": m["subject"].strip(), "body": "", "head": {}})
    return out


def parse_messages(text):
    """Messages from `kitmail read` / `sent-read` / `sent-dump` output (headers, dashed line, body),
    separated by '=== message' lines when there are several."""
    chunks = re.split(r"(?m)^=== message.*$", text or "")
    out = []
    for c in chunks:
        if not c.strip():
            continue
        m = re.search(r"(?m)^-{20,}\s*$", c)
        if not m:
            continue
        head = {}
        for line in c[: m.start()].splitlines():
            hm = re.match(r"^(From|To|Cc|Date|Subject|Role):\s*(.*)$", line.strip())
            if hm:
                head[hm.group(1).lower()] = hm.group(2).strip()
        when = None
        dm = re.search(r"(\d{1,2})-([A-Z][a-z]{2})-(\d{4})(?:\s+(\d{2}):(\d{2}))?", head.get("date", ""))
        if dm and dm[2] in MONTHS:
            try:
                when = dt.datetime(int(dm[3]), MONTHS.index(dm[2]) + 1, int(dm[1]),
                                   int(dm[4] or 0), int(dm[5] or 0))
            except ValueError:                   # 31-Feb: the message is kept without a time (1.10)
                pass
        sender = re.sub(r"\s*<[^>]*>", "", head.get("from", "")).strip()
        out.append({"unread": False, "n": len(out) + 1, "when": when, "sender": sender,
                    "subject": head.get("subject", ""), "body": c[m.end():], "head": head})
    return out


def parse_mail(text, base=None):
    """Either format: full messages if the text has header blocks, else listing lines."""
    msgs = parse_messages(text)
    return msgs if msgs else parse_listing(text, base)


def own_text(body):
    """The part of a message body the writer typed: stops at quoted replies and signatures."""
    out = []
    for line in (body or "").splitlines():
        if re.match(r"^(>|-{2,}\s*Original Message|_{5,}|From:\s|On .+ wrote:|Sent from my )", line.strip(), re.I):
            break
        out.append(line)
    return "\n".join(out)


def queue_lines():
    return read(KIT / "QUEUE.md").splitlines()


def section(lines, name):
    """Lines of '## name' up to the next '## '."""
    out, on = [], False
    for ln in lines:
        if ln.startswith("## "):
            on = ln[3:].strip() == name
            continue
        if on:
            out.append(ln)
    return out


def sections(lines):
    return [ln[3:].strip() for ln in lines if ln.startswith("## ")]


def owner_section(lines):
    skip = {"Sprint", "Kit", "Waiting on others", "Someday", "Done"}
    for name in sections(lines):
        if name not in skip:
            return name
    return None


ITEM = re.compile(r"^(?P<indent>\s*)- \[(?P<x>[ xX])\] (?:\*\*(?P<title>.+?)\*\*)?(?P<rest>.*)$")


def items(lines, name):
    """Open and checked items of a section: dicts with title, rest, done, sub (bool), parent."""
    out, parent = [], None
    for ln in section(lines, name):
        m = ITEM.match(ln)
        if not m:
            continue
        sub = len(m["indent"]) >= 2
        title = (m["title"] or m["rest"]).strip()
        it = {"title": title, "rest": m["rest"] if m["title"] else "", "done": m["x"].lower() == "x",
              "sub": sub, "parent": parent if sub else None, "line": ln}
        if not sub:
            parent = title
        out.append(it)
    return out


def due_of(text):
    m = re.search(r"due (\d{1,2}-[A-Z][a-z]{2}-\d{4})", text or "")
    return parse_date(m.group(1)) if m else None
