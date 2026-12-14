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
    base = base or dt.date.today()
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
                hm = re.match(r"^(From|Date|Subject|To|Role):\s*(.*)$", line.strip())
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


def read_pending(kit=None):
    p = pending_path(kit)
    rows = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\| (C\d+) \| (\w+) \| (.*?) \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|$", line)
            if m:
                rows.append(dict(zip(("id", "status", "action", "role", "due", "source", "found"), m.groups())))
    return rows


def write_pending(rows, kit=None):
    p = pending_path(kit)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"| {r['id']} | {r['status']} | {r['action']} | {r['role']} | {r['due']} | {r['source']} | {r['found']} |\n"
                   for r in rows)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(HEADER + body, encoding="utf-8")
    if os.name != "nt":
        os.chmod(tmp, 0o600)
    os.replace(tmp, p)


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
    today = today or dt.date.today()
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


def decisions_path(kit=None):
    return (pathlib.Path(kit) if kit else KIT) / ".install" / "commitments" / "log.jsonl"


def mark(cid, status, kit=None, by="the owner, in a session"):
    """Record a verdict on a proposed commitment, and log it with who gave it (.install/commitments/log.jsonl).
    `kit-commitments mark` asks every time in a session, and Kit's unattended runs can't run it (1.8.27)."""
    if status not in ("confirmed", "dropped", "proposed"):
        raise ValueError("status is confirmed, dropped, or proposed")
    rows = read_pending(kit)
    for r in rows:
        if r["id"].upper() == cid.upper():
            before = r["status"]
            r["status"] = status
            write_pending(rows, kit)
            log = decisions_path(kit)
            log.parent.mkdir(parents=True, exist_ok=True)
            new = not log.exists()
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "id": r["id"],
                                    "decision": status, "was": before, "action": r["action"], "by": by}) + "\n")
            if new and os.name != "nt":
                os.chmod(log, 0o600)
            return r
    raise KeyError(cid)


def source_label(kind, head):
    when = _msg_date(head)
    subj = EMAIL.sub("[address]", head.get("subject", ""))[:60]
    tag = hashlib.sha1((head.get("subject", "") + head.get("date", "")).encode()).hexdigest()[:6]
    return f"{kind} {(_fmt(when) if when else '')} \"{subj}\" #{tag}".replace("  ", " ").strip()
