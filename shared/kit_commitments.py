"""kit_commitments: find commitments you made in your own words (sent mail, meeting minutes) and
propose them as to-dos. It never adds anything to the queue: proposals go to
briefs/pending-commitments.md, the morning brief counts them, and you confirm or drop each one with
Kit in a session, the same way as meeting actions (briefs/pending-actions.md).

What counts: first-person promises in your own new text ("I'll send", "I will", "I can have",
"let me get back to you", "I'm going to"), with a due date when one is stated ("by Friday",
"tomorrow", "next week", "by 23-Oct", "by 10/23", "EOD"). Quoted replies below your text are
skipped. Counterparts are recorded by role (from a "Role:" line or --role), never by name, and
email addresses are masked.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import kit_save
import kit_logs
import kit_day

HOME = pathlib.Path.home()
KIT = pathlib.Path(os.environ.get("KIT_DIR", HOME / "Claude/Agents/kit")).expanduser()

PROMISE = re.compile(
    r"\b(I'?ll|I will|I can have|I can get|I'm going to|I am going to|I'll make sure to|let me|I'll get back|"
    r"I will get back|I'll follow up|I will follow up)\b\s*(.*)", re.I)
QUOTE_START = re.compile(r"^(>|-{2,}\s*Original Message|_{5,}|From:\s|On .+ wrote:|Sent from my )", re.I)
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                      "oct", "nov", "dec"], 1)}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
HEADER = ("# Pending commitments\n\n"
          "Promises found in your own sent mail or meeting minutes. Proposals only: confirm or drop each "
          "with Kit in a session. Confirmed ones become your to-dos; nothing is added on its own.\n\n"
          "| Id | Status | Action | Counterpart | Due | Source | Found |\n"
          "|---|---|---|---|---|---|---|\n")


def _fmt(d):
    return d.strftime("%d-%b-%Y")


def own_text(body):
    """The new text at the top of a message, without quoted replies or signatures below it."""
    out = []
    for line in body.splitlines():
        if QUOTE_START.match(line.strip()):
            break
        out.append(line)
    return "\n".join(out)


def parse_due(text, base):
    t = text.lower()
    if re.search(r"\b(eod|end of (the )?day|today|tonight)\b", t):
        return base
    if re.search(r"\btomorrow\b", t):
        return base + dt.timedelta(days=1)
    if re.search(r"\bnext week\b", t):
        return base + dt.timedelta(days=7 - base.weekday())
    if re.search(r"\b(end of (the )?week|eow|this week)\b", t):
        return base + dt.timedelta(days=(4 - base.weekday()) % 7)
    for i, wd in enumerate(WEEKDAYS):
        if re.search(rf"\b(by |on |this |next )?{wd}\b", t):
            ahead = (i - base.weekday()) % 7 or 7
            if re.search(rf"\bnext {wd}\b", t) and ahead < 7:
                ahead += 7
            return base + dt.timedelta(days=ahead)
    m = re.search(r"\b(\d{1,2})[- ]([a-z]{3})[a-z]*(?:[- ](\d{4}))?\b", t)
    if m and m.group(2) in MONTHS:
        y = int(m.group(3)) if m.group(3) else base.year
        try:
            d = dt.date(y, MONTHS[m.group(2)], int(m.group(1)))
            return d if m.group(3) or d >= base else d.replace(year=y + 1)
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m:
        y = int(m.group(3)) if m.group(3) else base.year
        y = y + 2000 if y < 100 else y
        try:
            d = dt.date(y, int(m.group(1)), int(m.group(2)))
            return d if m.group(3) or d >= base else d.replace(year=y + 1)
        except ValueError:
            pass
    return None


def _clean_action(phrase, rest):
    s = (phrase + " " + rest).strip()
    s = re.split(r"(?<=[.!?])\s", s, maxsplit=1)[0]
    s = EMAIL.sub("[address]", s).strip(" .;,")
    s = re.sub(r"(?i)^I can\s+", "", s)   # "I can have the draft ..." -> "have the draft ..."
    s = re.sub(r"(?i)^(I'?ll|I will|I'm going to|I am going to|let me)\s+", "", s)
    s = re.sub(r"(?i)^(make sure to|try to)\s+", "", s)
    return (s[:1].upper() + s[1:])[:160] if s else ""


def find(text, base=None, source="", role=""):
    """Commitments in one message or minutes text. Returns a list of dicts."""
    base = base or kit_day.today()
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", own_text(text)):
        m = PROMISE.search(sentence)
        if not m:
            continue
        action = _clean_action(m.group(1), m.group(2))
        if len(action.split()) < 2 or re.match(r"(?i)^(know|be|see|think|try)\b", action):
            continue   # "let me know", "I'll be out", "I'll see": not commitments
        due = parse_due(sentence, base)
        found.append({"action": action, "due": _fmt(due) if due else "no date",
                      "role": role or "recipient", "source": source or "text", "found": _fmt(base)})
    return found


def split_messages(raw):
    """Split kitmail-style output ('From:/Date:/Subject:' headers, a dashed line, then the body)
    or '=== message' separated text into (headers, body) pairs."""
    chunks = re.split(r"(?m)^=== message.*$", raw)
    out = []
    for c in chunks:
        if not c.strip():
            continue
        head, body = {}, c
        m = re.search(r"(?m)^-{20,}\s*$", c)
        if m:
            for line in c[:m.start()].splitlines():
                hm = re.match(r"^(From|Date|Subject|To|Cc|Role):\s*(.*)$", line.strip())
                if hm:
                    head[hm.group(1).lower()] = hm.group(2).strip()
            body = c[m.end():]
        out.append((head, body))
    return out


def _msg_date(head):
    s = head.get("date", "")
    for fmtx in ("%a %d-%b-%Y %H:%M", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmtx).date()
        except ValueError:
            continue
    return None


def _norm(s):
    return set(w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2)


def _similar(a, b):
    x, y = _norm(a), _norm(b)
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= 0.7


def pending_path(kit=None):
    return (pathlib.Path(kit) if kit else KIT) / "briefs/pending-commitments.md"


class Unsure(ValueError):
    """The table can't be changed safely: the row asked for is there twice, or can't be read."""


def _cells(line):
    """A row's seven cells, or None. A row written by hand with no spaces round its bars is a row all the same (1.9.10: it used to be
    skipped, and the next save, which wrote the table again from the rows it had read, dropped it)."""
    t = line.strip()
    if not (t.startswith("|") and t.endswith("|")):
        return None
    cells = [c.strip() for c in t[1:-1].split("|")]
    return cells if len(cells) == 7 and re.match(r"^C\d+$", cells[0]) and re.match(r"^\w+$", cells[1]) else None


def _line(r):
    return f"| {r['id']} | {r['status']} | {r['action']} | {r['role']} | {r['due']} | {r['source']} | {r['found']} |"


def _lines(kit=None):
    p = pending_path(kit)
    return p.read_text(encoding="utf-8").split("\n") if p.exists() else None


def _save(lines, kit=None):
    p = pending_path(kit)
    p.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(p, "\n".join(lines), 0o600)


def _locked(kit=None):
    """One writer of the table at a time, from its read to its save (1.9.10: two changes at once each read the table, and the second
    to save put back what the first had changed)."""
    import kit_lock
    p = pending_path(kit)
    return kit_lock.held(p.with_name(p.name + ".lock"), what="the list of promises")


def read_pending(kit=None):
    return [dict(zip(("id", "status", "action", "role", "due", "source", "found"), c)) for c in map(_cells, _lines(kit) or []) if c]


def write_pending(rows, kit=None):
    """Add to the table the rows it doesn't have. Every line already there stays as it is, byte for byte: a row is changed only by
    mark() and set_due(), one row at a time. A new row whose number another program took meanwhile gets the next free one, and the
    row handed in is told (its "id" changes)."""
    with _locked(kit):
        lines = _lines(kit)
        if lines is None:
            lines = HEADER.split("\n")
        while lines and lines[-1] == "":
            lines.pop()
        have = {c[0]: c for c in map(_cells, lines) if c}
        top = max([int(i[1:]) for i in have] or [0])
        added = False
        for r in rows:
            mine = have.get(r["id"])
            if mine is not None:
                if mine[2] == str(r["action"]).strip():
                    continue
                top += 1
                r["id"] = f"C{top}"
            top = max(top, int(r["id"][1:]))
            have[r["id"]] = _cells(_line(r)) or [r["id"]]
            lines.append(_line(r))
            added = True
        if added or not pending_path(kit).exists():
            _save(lines + [""], kit)


def _change(cid, kit, edit, decision, by):
    """Change one row where it stands and log the decision. The other lines aren't touched. If the log can't be written the row is
    put back as it was, so the table never says what the log doesn't (1.9.10)."""
    with _locked(kit):
        lines = _lines(kit) or []
        at = [i for i, ln in enumerate(lines) if (_cells(ln) or [""])[0].upper() == cid.upper()]
        if not at:
            if any(re.match(r"^\|\s*%s\s*\|" % re.escape(cid), ln, re.I) for ln in lines):
                raise Unsure(f"the row for {cid} in {pending_path(kit).name} can't be read (it should have seven cells); nothing was changed")
            raise KeyError(cid)
        if len(at) > 1:
            raise Unsure(f"{cid} is in {pending_path(kit).name} {len(at)} times; nothing was changed. Give each row a number of its own")
        was_line = lines[at[0]]
        r = dict(zip(("id", "status", "action", "role", "due", "source", "found"), _cells(was_line)))
        before = edit(r)
        lines[at[0]] = _line(r)
        _save(lines, kit)
        try:
            log = decisions_path(kit)
            log.parent.mkdir(parents=True, exist_ok=True)
            new = not log.exists()
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "id": r["id"], "decision": decision(r), "was": before, "action": r["action"], "by": by}) + "\n")
            if new and os.name != "nt":
                os.chmod(log, 0o600)
        except OSError as e:
            lines[at[0]] = was_line
            _save(lines, kit)
            raise OSError(f"the decision couldn't be logged ({e.strerror or e}), so {r['id']} was put back as it was")
        return r


def new_proposals(found, kit=None):
    """(rows with the new ones added, the new ones, how many skipped): commitments not already in QUEUE.md or
    proposed (or like one found earlier in FOUND). Writes nothing."""
    k = pathlib.Path(kit) if kit else KIT
    queue = (k / "QUEUE.md").read_text(encoding="utf-8") if (k / "QUEUE.md").exists() else ""
    titles = re.findall(r"\*\*(.+?)\*\*", queue)
    rows = read_pending(k)
    n = max([int(r["id"][1:]) for r in rows] or [0])
    new, skipped = [], 0
    for f in found:
        clean = {key: str(v).replace("|", "/") for key, v in f.items() if key in
                 ("action", "role", "due", "source", "found")}
        bare = re.sub(r"^\[work\]\s*", "", clean["action"])
        if any(_similar(bare, t) for t in titles) or any(_similar(bare, re.sub(r"^\[work\]\s*", "", r["action"]))
                                                        for r in rows):
            skipped += 1
            continue
        n += 1
        row = {"id": f"C{n}", "status": "proposed", **clean}
        rows.append(row)
        new.append(row)
    return rows, new, skipped


def add_proposals(found, kit=None):
    """Add new commitments as proposals, skipping ones already in QUEUE.md or already proposed.
    Returns (added, skipped)."""
    k = pathlib.Path(kit) if kit else KIT
    rows, new, skipped = new_proposals(found, k)
    write_pending(rows, k)
    return len(new), skipped


# ---------- loose ends from your own Claude Code sessions (1.8.18) ----------

INTENT = re.compile(
    r"\b(remind me (?:to|about)|don'?t let me forget(?: to| about)?|I (?:still |really )?need to|I have to|"
    r"I've got to|I gotta|I must|to-?do:|add\s+(.{3,120}?)\s+to my (?:to-?do )?(?:list|to-?dos?|queue)|"
    r"I'?ll|I will|I'm going to|I am going to|let me)\b\s*(.*)", re.I)
ASKS_ME = re.compile(r"\b(?:you|your|please|can we|could we|let's)\b", re.I)
NOT_TODO = re.compile(r"(?i)^(?:know|be|see|think|try|understand|go|leave|sleep|wait|look|check if|make sure you|"
                      r"keep|stay|say|admit|agree|guess|bet|assume|mention|start|stop|continue|do it|do that|"
                      r"do this)\b")
SKIP_WORDS = ("patient", "diagnos", "medication", "prescription", "therapy", "therapist", "counsel", "divorce",
              "lawyer", "attorney", "court", "custody", "password", "passcode", " pin ", "ssn", "social security",
              "account number", "routing number", "card number")
WORK_WORDS = ("IA", "GDS", "ARB", "design review", "architecture", "architect", "PPM", "Jira", "ServiceNow",
              "SharePoint", "stakeholder", "deployment", "migration", "outage", "incident", "RTO", "RPO", "SRE", "1:1",
              "standup", "sprint", "change request", "steering committee")
TAGS = re.compile(r"<(system-reminder|command-[a-z-]+|local-command-[a-z-]+)>.*?</\1>", re.S)


def _transcripts_root():
    return pathlib.Path(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude"))) / "projects"


def session_messages(days=7, today=None, root=None):
    """[(date, text, session)] for what you typed in your own Claude Code sessions over the last DAYS days: not
    Kit's scheduled runs (an SDK entry point), not subagents, not tool results or Claude Code's own notes."""
    import json
    today = today or kit_day.today()
    start = today - dt.timedelta(days=days)
    root = pathlib.Path(root) if root else _transcripts_root()
    out = []
    if not root.is_dir():
        return out
    floor = dt.datetime.combine(start, dt.time()).timestamp() - 86400
    for f in sorted(root.glob("*/*.jsonl")):
        try:
            if f.stat().st_mtime < floor:
                continue
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict) or o.get("type") != "user" or o.get("isSidechain") or o.get("isMeta"):
                    continue
                if str(o.get("entrypoint") or "").startswith("sdk") or o.get("userType") not in (None, "external"):
                    continue
                try:
                    t = dt.datetime.fromisoformat(str(o.get("timestamp")).replace("Z", "+00:00"))
                    d = (t.astimezone() if t.tzinfo else t).date()
                except (ValueError, AttributeError):
                    continue
                if not start <= d <= today:
                    continue
                c = (o.get("message") or {}).get("content")
                if isinstance(c, list):
                    c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
                text = TAGS.sub(" ", c or "").strip()
                if not text or text.startswith(("<", "Caveat:", "[Request interrupted")) or len(text) > 4000:
                    continue
                out.append((d, text, str(o.get("sessionId") or f.stem)))
    return out


def _setting(key):
    """A config value: the environment's, else Kit's config file's (kit_restday reads it)."""
    try:
        import kit_restday
        return kit_restday.setting(kit_restday.read_config(), key, "")
    except Exception:  # noqa: BLE001 - an install without it: the environment only
        kit_logs.note()
        return os.environ.get(key, "")


def is_work_text(text, extra=None):
    more = extra if extra is not None else _setting("LOOSE_ENDS_WORK_WORDS")
    words = list(WORK_WORDS) + [w.strip() for w in more.split(",") if w.strip()]
    return any(re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text, re.I if not w.isupper() else 0)
               for w in words)


def loose_ends(messages):
    """Things you said you'd do, in your own words, as commitments (counterpart "self")."""
    extra_skip = [w.strip().lower() for w in _setting("LOOSE_ENDS_SKIP").split(",") if w.strip()]
    work_words = _setting("LOOSE_ENDS_WORK_WORDS")
    found = []
    for d, text, _sid in messages:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", own_text(text)):
            s = sentence.strip()
            if not s or s.endswith("?") or re.match(r"(?i)^(?:if|when|whether|unless)\b", s):
                continue
            low = f" {s.lower()} "
            if any(w in low for w in SKIP_WORDS + tuple(extra_skip)):
                continue
            m = INTENT.search(s)
            if not m:
                continue
            asked_list = re.match(r"(?i)remind|don'?t let|add\s|to-?do", m.group(1))
            if not asked_list and ASKS_ME.search(s[:m.start()] + " " + s[m.start():m.start() + len(m.group(1)) + 12]):
                continue   # "I need you to", "can you", "please": a request to Claude, not a loose end
            rest = (m.group(2) or m.group(3) or "").strip()
            if ASKS_ME.search(rest.split(" ", 3)[0] if rest else "") or NOT_TODO.match(rest):
                continue
            action = _clean_action("", rest)
            if len(action.split()) < 2:
                continue
            if is_work_text(s, work_words):
                action = "[work] " + action
            due = parse_due(s, d)
            found.append({"action": action[:160], "due": _fmt(due) if due else "no date", "role": "self",
                          "source": f"Claude session {_fmt(d)}", "found": _fmt(d)})
    return found


# ---------- a promise with no date (1.9.9) ----------
def undated(kit=None, today=None):
    """The promises still standing (proposed or confirmed) that name no day, oldest first, each with a day to propose and a line
    that lets it go. The day: a week after it was found, or, once that has passed, the next working day. The line is yours to say
    or not: Kit sends nothing."""
    import kit_day
    today = today or kit_day.today()
    out = []
    for r in read_pending(kit):
        if r["status"] not in ("proposed", "confirmed") or r["due"].strip().lower() not in ("no date", "", "-"):
            continue
        found = None
        for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
            try:
                found = dt.datetime.strptime(r["found"].strip(), fmt).date()
                break
            except ValueError:
                continue
        day = (found + dt.timedelta(days=7)) if found else today
        if day <= today:
            day = today + dt.timedelta(days=1)
        while day.weekday() >= 5:
            day += dt.timedelta(days=1)
        action = re.sub(r"^\[work\]\s*", "", r["action"]).strip().rstrip(".")
        mine = r["role"].strip().lower() in ("self", "", "me")
        waits = action.lower().startswith("waiting on ")
        if not action:                                    # a row with no words: named by the caller, never drafted for (1.9.10: it stopped the whole list)
            out.append({"id": r["id"], "status": r["status"], "action": "", "role": r["role"], "source": r["source"], "found": r["found"], "age": (today - found).days if found else None,
                        "propose": day.isoformat(), "let_go": "", "theirs": False, "empty": True})
            continue
        said = action[0].lower() + action[1:] if action[:2] != "I " and not action[:1].isdigit() and not action[:2].isupper() else action
        line = "" if mine or waits else f"I said I'd {said}. I'm not going to get to it, and I'd rather tell you now than leave it open."
        out.append({"id": r["id"], "status": r["status"], "action": r["action"], "role": r["role"], "source": r["source"], "found": r["found"], "age": (today - found).days if found else None,
                    "propose": day.isoformat(), "let_go": line, "theirs": waits})
    return sorted(out, key=lambda x: (-(x["age"] if x["age"] is not None else -1), int(x["id"][1:])))


def set_due(cid, day, kit=None, by="the owner, in a session"):
    """Give a promise its day (DD-Mmm-YYYY in the table, as the rest are), and log it beside the verdicts."""
    def edit(r):
        before, r["due"] = r["due"], _fmt(day)
        return before
    return _change(cid, kit, edit, lambda r: "due " + r["due"], by)


def decisions_path(kit=None):
    return (pathlib.Path(kit) if kit else KIT) / ".install" / "commitments" / "log.jsonl"


def mark(cid, status, kit=None, by="the owner, in a session"):
    """Record a verdict on a proposed commitment, and log it with who gave it (.install/commitments/log.jsonl).
    `kit-commitments mark` asks every time in a session, and Kit's unattended runs can't run it (1.8.27)."""
    if status not in ("confirmed", "dropped", "proposed"):
        raise ValueError("status is confirmed, dropped, or proposed")
    def edit(r):
        before, r["status"] = r["status"], status
        return before
    return _change(cid, kit, edit, lambda r: status, by)


def source_label(kind, head):
    when = _msg_date(head)
    subj = EMAIL.sub("[address]", head.get("subject", ""))[:60]
    tag = hashlib.sha1((head.get("subject", "") + head.get("date", "")).encode()).hexdigest()[:6]
    return f"{kind} {(_fmt(when) if when else '')} \"{subj}\" #{tag}".replace("  ", " ").strip()


# ---------- commitments in a pasted chat (1.8.32) ----------
# A chat copied out of Teams, Slack, or WhatsApp, or typed as "Name: text" lines. Yours: your own "I'll ..." and a
# request you said yes to ("can you send the deck by Friday?" - "will do"). Theirs: what someone else said they'd do
# for you, or a request of yours they said yes to. Speakers are kept by role, never by name: their names are taken
# out of the actions too.
TIME = r"\d{1,2}:\d{2}(?::\d{2})?(?:\s?[AaPp]\.?[Mm]\.?)?"
CHAT_DATE = r"\d{1,2}/\d{1,2}(?:/\d{2,4})?"
NAME = r"[A-Za-z\u00C0-\u024F][\w\u00C0-\u024F.'’-]*(?:,? [A-Za-z\u00C0-\u024F(][\w\u00C0-\u024F.'’()-]*){0,4}"
INLINE = [
    # WhatsApp: [16/12/2026, 10:32:01] Name: text   or   16/12/26, 10:32 - Name: text
    re.compile(r"^\[?(?P<date>" + CHAT_DATE + r"),?\s+(?P<time>" + TIME + r")\]?\s*(?:-\s*)?(?P<name>" + NAME
               + r"):\s+(?P<text>.+)$"),
    # [10:32] Name: text
    re.compile(r"^\[(?P<time>" + TIME + r")\]\s*(?P<name>" + NAME + r"):\s+(?P<text>.+)$"),
]
HEADERS = [
    # Teams: [16/12 10:32 AM] Name   (or [10:32 AM] Name)
    re.compile(r"^\[(?:(?P<date>" + CHAT_DATE + r")\s+)?(?P<time>" + TIME + r")\]\s+(?P<name>" + NAME + r")\s*$"),
    # Teams and Slack: Name  10:32 AM   /   Name, Yesterday 4:05 PM   /   Name  Today at 10:32
    re.compile(r"^(?P<name>" + NAME + r")(?:,|\s{2,}|\s)\s*(?P<day>Today|Yesterday|[A-Z][a-z]{2,8}day)?(?: at)?\s*"
               r"(?:(?P<date>" + CHAT_DATE + r")\s+)?(?P<time>" + TIME + r")\s*$"),
]
GENERIC = re.compile(r"^(?P<name>[A-Z][\w.'’-]*(?: [A-Z][\w.'’-]*){0,3}):\s+(?P<text>.+)$")
NOISE = re.compile(r"(?i)^(?:\(?edited\)?|\d+\s+(?:like|likes|heart|hearts|laugh|reaction|reactions)|has context menu|"
                   r"\d+ repl(?:y|ies)|view thread|reply|forwarded)$")
ACCEPT = re.compile(r"(?i)^\W*(?:sure|will do|on it|yes|yep|yeah|ok(?:ay)?|sounds good|can do|absolutely|"
                    r"no problem|happy to|consider it done|done|i can do that|i'?ll do it|i'?ll take (?:it|that))\b")
REQUEST = re.compile(r"(?i)\b(?:can|could|would|will) you(?: please)?\s+(.+?)(?:\?|$)|^\W*please\s+(.+?)(?:[.!?]|$)")
VAGUE = re.compile(r"(?i)^(?:do|take|handle|grab|own|look into|take care of|sort|cover|get)\s+(?:it|that|this|"
                   r"those|them|on it)\b")


def _chat_day(base, day, date):
    if date:
        parts = [int(x) for x in date.split("/")]
        y = parts[2] if len(parts) > 2 else base.year
        y = y + 2000 if y < 100 else y
        for m, d in ((parts[0], parts[1]), (parts[1], parts[0])):      # month first (US), else day first
            try:
                got = dt.date(y, m, d)
                if got <= base + dt.timedelta(days=1):
                    return got
            except ValueError:
                continue
    if day:
        if day.lower() == "yesterday":
            return base - dt.timedelta(days=1)
        if day.lower() != "today" and day.lower() in WEEKDAYS:
            return base - dt.timedelta(days=(base.weekday() - WEEKDAYS.index(day.lower())) % 7 or 7)
    return base


def parse_chat(raw, base=None):
    """[{"name", "day", "text"}] from a pasted chat, in order."""
    base = base or kit_day.today()
    lines = [ln.rstrip() for ln in (raw or "").replace("\r\n", "\n").split("\n")]
    has_headers = any(any(h.match(ln.strip()) for h in HEADERS) for ln in lines)
    out, cur = [], None
    for ln in lines:
        s = ln.strip()
        if not s or NOISE.match(s):
            continue
        m = next((p.match(s) for p in INLINE if p.match(s)), None)
        if m:
            cur = None
            out.append({"name": m.group("name").strip(), "day": _chat_day(base, None, m.groupdict().get("date")),
                        "text": m.group("text").strip()})
            continue
        m = next((h.match(s) for h in HEADERS if h.match(s)), None)
        if m:
            cur = {"name": m.group("name").strip().rstrip(","), "text": "",
                   "day": _chat_day(base, m.groupdict().get("day"), m.groupdict().get("date"))}
            out.append(cur)
            continue
        if not has_headers:
            m = GENERIC.match(s)
            if m:
                cur = {"name": m.group("name"), "day": base, "text": m.group("text").strip()}
                out.append(cur)
                continue
        if cur is not None:
            cur["text"] = (cur["text"] + "\n" + s).strip()
        elif out:
            out[-1]["text"] = (out[-1]["text"] + "\n" + s).strip()
    return [m for m in out if m["text"]]


def _is_me(name, me):
    n = name.lower().strip()
    if n in ("you", "me", "myself"):
        return True
    toks = n.replace(",", " ").split()
    for x in me:
        x = x.lower().strip()
        if x and (x == n or (" " not in x and toks and x == toks[0]) or
                  (", " in name and x == name.split(",")[-1].strip().lower().split(" ")[0])):
            return True
    return False


def _unname(text, names, role_of):
    """Each speaker's name (whole, or first or last name) in TEXT, replaced by their role."""
    for full in sorted(names, key=len, reverse=True):
        role = role_of(full)
        parts = [full] + [p for p in re.split(r"[\s,]+", full) if len(p) >= 3]
        for p in parts:
            text = re.sub(r"(?<![\w-])" + re.escape(p) + r"(?![\w-])", f"the {role}" if role != "chat" else "them",
                          text)
    return re.sub(r"\bthe the\b", "the", text)


def _request_action(text):
    m = REQUEST.search(text)
    if not m:
        return ""
    return _clean_action("", (m.group(1) or m.group(2) or "").strip())


def chat_commitments(messages, me, roles=None, default_role="chat participant", work=None):
    """(mine, theirs): commitment dicts from parsed chat messages. roles maps a speaker's name (lower case) to a
    role; work is True/False to tag every one, or None to tag the work-sounding ones."""
    given = dict(roles or {})
    roles = {k.lower().strip(): v for k, v in given.items()}
    names = sorted({m["name"] for m in messages if not _is_me(m["name"], me)} | set(given))

    def role_of(name):
        n = name.lower().strip()
        return roles.get(n) or next((v for k, v in roles.items() if k and k.split()[0] == n.split()[0]), "") \
            or default_role

    mine, theirs = [], []
    chat_is_work = work if work is not None else is_work_text("\n".join(m["text"] for m in messages))

    def add(bucket, action, sentence, day, role, src_text):
        action = _unname(EMAIL.sub("[address]", action), names, role_of).strip()
        action = re.sub(r"(?i)^(?:also|then|just|definitely|certainly|quickly)\s+", "", action)
        action = action[:1].upper() + action[1:]
        if len(action.split()) < 2 or re.match(r"(?i)^(?:know|be|see|think|try)\b", action):
            return
        tag = chat_is_work
        if tag and not action.startswith("[work]"):
            action = "[work] " + action
        due = parse_due(sentence, day)
        bucket.append({"action": action[:160], "due": _fmt(due) if due else "no date", "role": role,
                       "source": f"chat {_fmt(day)}", "found": _fmt(day)})

    for i, m in enumerate(messages):
        mine_now = _is_me(m["name"], me)
        prev = next((p for p in reversed(messages[:i]) if _is_me(p["name"], me) != mine_now), None)
        first = m["text"].strip().split("\n")[0]
        if prev and ACCEPT.match(first) and len(first.split()) <= 12:
            req = _request_action(prev["text"])
            if req:
                if mine_now:
                    add(mine, req, prev["text"], m["day"], role_of(prev["name"]), prev["text"] + " " + m["text"])
                else:
                    add(theirs, req, prev["text"], m["day"], role_of(m["name"]), prev["text"] + " " + m["text"])
                continue
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", m["text"]):
            pm = PROMISE.search(sentence)
            if not pm or sentence.strip().endswith("?"):
                continue
            action = _clean_action(pm.group(1), pm.group(2))
            if VAGUE.match(action) and prev:
                req = _request_action(prev["text"])
                if not req:
                    continue
                action, sentence = req, prev["text"] + " " + sentence
            if mine_now:
                add(mine, action, sentence, m["day"], role_of(prev["name"]) if prev else default_role, m["text"])
            else:
                add(theirs, action, sentence, m["day"], role_of(m["name"]), m["text"])
    for t in theirs:
        t["action"] = re.sub(r"^(\[work\] )?", lambda x: (x.group(1) or "") + f"Waiting on {t['role']}: ", t["action"],
                             count=1)
    return mine, theirs


# ---------- a promise you made for someone else (1.9.8) ----------
# "Sam will send it Friday", written by you to a third person: Sam now owes something Sam may never have heard of. For each such
# line in your own sent mail: was the person on the message (To or Cc), and if not, have you written to them since? Kit reads the
# words; it can't know what you said in the hallway. Names are shown on the screen and nowhere else: a proposal keeps the role.
_CAP = r"[A-Z][a-z\u00C0-\u024F'’-]{1,20}"
_DOING = (r"(?:send|call|share|get|have|bring|follow up|reach out|prepare|draft|review|email|reply|confirm|set up|schedule|update|provide|"
          r"look into|take care of|handle|finish|deliver|write|post|fix|check|book|arrange|forward|circulate|present|meet|join|sign|"
          r"approve|pay|order|ship|drop off|pick up|cover|lead|host|run|make|give|submit|file|upload|test|deploy|build|publish|"
          r"print|collect|return|contact|let you know|be in touch|walk you through|take you through)")
FOR_OTHER = [
    re.compile(rf"(?<![\w-])(?P<name>{_CAP})(?: (?P<last>{_CAP}))?(?:,? (?:our|my|the) [a-z -]{{2,30}},)? (?:will|is going to|'ll|’ll|has agreed to|agreed to|is happy to) "
               rf"(?P<act>{_DOING}\b.*)"),
    re.compile(rf"\bI(?:'ll|’ll| will| can|'m going to| am going to) (?:have|ask|get) (?P<name>{_CAP})(?: (?P<last>{_CAP}))? (?:to )?(?P<act>{_DOING}\b.*)"),
]
NOT_A_PERSON = set("""it this that these those there he she we they you everyone everybody someone somebody anyone anybody nobody who what which the our my
your their his her if when then please thanks thank hopefully otherwise each all both monday tuesday wednesday thursday friday saturday sunday january february
march april may june july august september october november december today tomorrow tonight legal finance support sales marketing procurement security
engineering operations hr it kit one two no nothing something everything next this's that's here also and but or so now later soon still maybe perhaps team
management leadership payroll accounting facilities reception dispatch admin corporate""".split())


def recipients(head):
    """The people a message went to: [(display name, address)] from its To and Cc lines."""
    out = []
    for key in ("to", "cc"):
        for part in re.split(r"[;,](?![^<]*>)", head.get(key, "")):
            part = part.strip()
            if not part:
                continue
            m = re.match(r"^(.*?)<([^>]*)>\s*$", part)
            name, addr = (m.group(1).strip(" \"'"), m.group(2).strip()) if m else ("", part) if "@" in part else (part.strip(" \"'"), "")
            out.append((name, addr))
    return out


def _on_message(first, last, people):
    f, la = first.lower(), (last or "").lower()
    for name, addr in people:
        words = re.findall(r"[a-z\u00C0-\u024F'’-]+", name.lower())
        local = addr.split("@")[0].lower()
        if f in words and (not la or la in words or len(words) == 1):
            return True
        if not name and (re.split(r"[._-]", local)[0] == f or local == f + la or (la and local in (f[0] + la, f + "." + la, f + "_" + la))):
            return True
    return False


def for_others(messages, me=(), today=None, days=14):
    """MESSAGES: [(head, body)] of your own sent mail, as split_messages() gives them (now with To and Cc). Returns
    [{"who", "last", "action", "due", "said", "source", "copied", "since", "sentence"}]: each thing you said someone else will do,
    whether they were on that message, and (when they weren't) the first message you sent them afterwards, within DAYS."""
    today = today or kit_day.today()
    dated = [(h, b, _msg_date(h)) for h, b in messages]
    mine = {w for x in me for w in [x.strip().lower().split(" ")[0], x.strip().lower().split(",")[-1].strip().split(" ")[0]] if w}
    rows, seen = [], set()
    for head, body, when in dated:
        people = recipients(head)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", own_text(body)):
            for rx in FOR_OTHER:
                m = rx.search(sentence)
                if not m:
                    continue
                first, last = m.group("name"), m.groupdict().get("last") or ""
                if first.lower() in NOT_A_PERSON or first.lower() in mine:
                    continue                              # a weekday, a team, or you, speaking of yourself by name
                if last.lower() in NOT_A_PERSON or last.lower() in ("will", "is", "has", "agreed"):
                    last = ""
                action = re.split(r"(?<=[.!?])\s", m.group("act"), maxsplit=1)[0]
                action = EMAIL.sub("[address]", action).strip(" .;,!?")[:160]
                if len(action.split()) < 2:
                    continue
                key = (first.lower(), _fmt(when) if when else "", " ".join(sorted(_norm(action))))
                if key in seen:
                    continue
                seen.add(key)
                due = parse_due(sentence, when or today)
                copied = _on_message(first, last, people)
                since = None
                if not copied:
                    later = [(w, h) for h, _b, w in dated if h is not head and _on_message(first, last, recipients(h))
                             and (when is None or w is None or when <= w <= when + dt.timedelta(days=days))]
                    later.sort(key=lambda x: x[0] or dt.date.max)
                    if later:
                        w, h = later[0]
                        since = {"on": _fmt(w) if w else "", "subject": EMAIL.sub("[address]", h.get("subject", ""))[:60]}
                rows.append({"who": first, "last": last, "action": action, "due": _fmt(due) if due else "no date", "said": _fmt(when) if when else "",
                             "source": source_label("sent mail", head), "copied": copied, "since": since,
                             "sentence": EMAIL.sub("[address]", " ".join(sentence.split()))[:200]})
                break
    return rows


def others_line(r):
    who = r["who"]
    if r["copied"]:
        state = f"{who} was on the message"
    elif r["since"]:
        state = (f"{who} wasn't on it; you wrote to {who} " + (f"on {r['since']['on']}" if r["since"]["on"] else "afterwards")
                 + (f' ("{r["since"]["subject"]}")' if r["since"]["subject"] else "") + ": check that it said so")
    else:
        state = f"{who} wasn't on it, and nothing you sent since went to {who}"
    return f'{who}: "{r["sentence"]}"' + (f" (said {r['said']}" + (f", due {r['due']}" if r["due"] != "no date" else "") + ")" if r["said"] else "") + f"\n      {state}."


def others_proposals(rows, roles=None, work=None):
    """The ones nobody has told: a to-do each, the person kept by role."""
    out = []
    roles = roles or {}
    for r in rows:
        if r["copied"] or r["since"]:
            continue
        full = f"{r['who']} {r['last']}".strip()
        named = next((v for k, v in roles.items() if _is_me(full, [k]) or k.lower() == r["who"].lower()), "")
        role = named or "the person you promised for"
        # Few words of Kit's own around the promise: two different promises must not read as one (new_proposals goes by shared words).
        action = f"Tell {named or 'them'}: {_unname(r['action'], [full], lambda _n: (named or 'them').replace('the ', '', 1))}"
        is_work = work if work is not None else is_work_text(r["sentence"])
        out.append({"action": ("[work] " if is_work else "") + action[:180], "due": r["due"], "role": role, "source": r["source"], "found": r["said"] or _fmt(kit_day.today())})
    return out

