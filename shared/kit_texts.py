#!/usr/bin/env python3
"""kit_texts: Kit's texts, the ones that went and the ones that didn't (1.8.29). Standard library only.

  log_text(text, source)   a copy of each text Kit sends (deliver.py, kit-restday, kit-textback), kept for
                           SENT_TEXTS_DAYS (14) days in .install/textback/sent-texts.jsonl, readable only by you, for
                           the weekly audit. It never leaves this computer: backups leave it out, and it's trimmed
                           every day, not only when a text is written (1.8.40).
  sent(days)               the texts sent in the last `days` days: [{"t", "source", "text"}]
  receipt(ledger, text)    a mark for a text that went, in LEDGER (.install/textback/sent.jsonl), so text-back never takes it for a
                           command. receipts(ledger, days) the marks of the last DAYS days; older ones are trimmed. The two take
                           turns (1.10.0): a mark added while the list was being trimmed was lost
  unsent()                 every text Kit wrote but couldn't send, oldest first, each with its age and the command
                           that sends it: a run's text (briefs/unsent-MODE.txt), a text-back reply that didn't go
                           (text-back sends it again by itself every few minutes for 12 hours), and texts held for
                           the end of the rest day or quiet hours (pages waiting for "more" among them)
  audit(texts)             each text checked against Kit's rules for texts: no work content, no account numbers,
                           no amounts (but in the trading alerts), first names only for care and the pipeline. Each
                           slip comes back with the rule it broke and the guard that should have caught it, its
                           text masked (digits, the surname), so the audit never repeats what slipped.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_lock  # noqa: E402
import kit_logs  # noqa: E402
import kit_save  # noqa: E402

DAYS_DEFAULT = 14


def kit_dir():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def sent_log():
    return kit_dir() / ".install/textback/sent-texts.jsonl"


def mark(text):
    return hashlib.sha256(" ".join((text or "").split()).encode()).hexdigest()


def _receipts_turn(ledger, wait):
    return kit_lock.held(pathlib.Path(ledger).parent.parent / "tmp/locks/textback-sent.lock", kit_lock.limit(wait), "Kit's record of its texts")


def receipt(ledger, text):
    """OSError when it can't be written; the caller has sent the text by then, and says so its own way."""
    ledger = pathlib.Path(ledger)
    ledger.parent.mkdir(parents=True, exist_ok=True)

    def add():
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "h": mark(text)}) + "\n")
    try:
        with _receipts_turn(ledger, 10):
            add()
    except kit_lock.Busy:                     # its turn didn't come: added all the same, since without it the text might be answered
        add()


def receipts(ledger, days=3):
    ledger = pathlib.Path(ledger)
    if not ledger.exists():
        return set()
    cutoff = time.time() - days * 86400

    def look():
        lines, keep, marks = ledger.read_text(encoding="utf-8", errors="replace").splitlines(), [], set()
        for line in lines:
            try:
                row = json.loads(line)
                if row.get("t", 0) >= cutoff:
                    keep.append(line)
                    marks.add(row.get("h"))
            except (ValueError, AttributeError, TypeError):
                continue
        return lines, keep, marks
    lines, keep, marks = look()
    if len(keep) == len(lines):
        return marks
    try:
        with _receipts_turn(ledger, 5):       # read again now it's ours: one may have been added meanwhile
            lines, keep, marks = look()
            kit_save.text(ledger, "\n".join(keep) + ("\n" if keep else ""))     # in one step (1.9.8): a stop halfway used to leave half the list of texts already answered
    except OSError:                           # busy, or it can't be written: trimmed another time
        kit_logs.note()
    return marks


def setting(key, default=""):
    """KEY from the environment, then Kit's config (the first non-empty value), else the default."""
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(kit_dir() / ".install/shared/morning/config", key, default)


def keep_days():
    try:
        return max(1, min(90, int(setting("SENT_TEXTS_DAYS", str(DAYS_DEFAULT)))))
    except ValueError:
        return DAYS_DEFAULT


def log_text(text, source=""):
    """Keep a copy of a text that went (owner-only); trims what's older than SENT_TEXTS_DAYS. Never raises."""
    _rewrite({"id": uuid.uuid4().hex, "t": int(time.time()), "source": str(source or "")[:40], "text": str(text)})


def expire():
    """Trim the log to SENT_TEXTS_DAYS with nothing added (1.8.40): it was trimmed only when the next text was
    written, so a quiet fortnight kept old texts on. unsent() and sent() call it, and the morning run reads unsent().
    Never raises."""
    _rewrite(None)


def _rewrite(add):
    """The trim and the append as one change, under one lock (1.8.46): a text logged while another run trimmed was
    lost with the old copy that run wrote back. A text whose turn doesn't come waits in a file of its own beside
    the log (1.8.48: it was put at the end of the log, which the run that held the lock then replaced); every reader
    counts it, and the next one to hold the lock takes it in."""
    try:
        import kit_ledger
        path = sent_log()
        if add is None and not path.exists() and not _waiting(path):
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with kit_ledger.locked(path, kit=kit_dir(), desk="kit_texts", wait=10):
                _rewrite_held(path, add)
        except (kit_ledger.LedgerBusy, OSError):             # busy, or it couldn't be read just now: nothing in it is touched
            if add is not None:
                fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".sent-texts-", suffix=".part")
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        f.write(json.dumps(add) + "\n")
                    os.replace(tmp, tmp[:-len(".part")] + WAITING)      # whole before a reader can see it
                except OSError:
                    os.unlink(tmp)                  # nothing reads or trims a .part, and it holds the text (1.10)
                    raise
    except Exception:  # noqa: BLE001 - keeping a copy never stops a text
        kit_logs.note()
        pass


WAITING = ".waiting"


def _waiting(path):
    return sorted(path.parent.glob(".sent-texts-*" + WAITING)) if path.parent.is_dir() else []


def _rewrite_held(path, add):
    tmp = None
    try:
        waited, held = [], []                # one that can't be read stays where it is for the next time, and the rest go in (1.9.13)
        for w in _waiting(path):
            try:
                held += _must_read(w)
                waited.append(w)
            except OSError:
                kit_logs.note()
        if add is None and not path.exists() and not waited:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - keep_days() * 86400
        rows = sorted(_once(_must_read(path) + held), key=lambda r: r.get("t", 0))
        keep = [r for r in rows if r.get("t", 0) >= cutoff]
        if add is None and len(keep) == len(rows) and not waited:
            return
        if add is not None:
            keep.append(add)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".sent-texts-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in keep))
        os.replace(tmp, path)
        tmp = None
        if os.name != "nt":
            os.chmod(path, 0o600)
        for w in waited:                     # in the log now
            try:
                w.unlink()
            except OSError:
                kit_logs.note()              # known by its id the next time
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def _once(rows):
    """Each text once: one whose waiting file couldn't be taken away is in the log too, and it's the same text."""
    once = {}
    for r in rows:
        once.setdefault(r.get("id") or (r.get("t"), r.get("source"), r["text"]), r)
    return list(once.values())


def _must_read(path):
    """The texts in a file; none when it isn't there. One that can't be read is tried again, and then says so (1.9.3: it counted as
    empty, and what was in it was written over)."""
    for n in range(3):
        try:
            return _rows(path)
        except FileNotFoundError:
            return []
        except OSError:
            if n == 2:
                raise
            time.sleep(.05)


def _rows(path):
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("text"):
            out.append(r)
    return out


def _read(path):
    try:
        return _rows(path)
    except OSError:
        return []


def sent(days=7):
    expire()
    cutoff = time.time() - days * 86400
    rows = _once(_read(sent_log()) + [r for w in _waiting(sent_log()) for r in _read(w)])
    return [r for r in sorted(rows, key=lambda r: r.get("t", 0)) if r.get("t", 0) >= cutoff]


# ------------------------------------------------------------------ what didn't go
def age(seconds):
    s = max(0, int(seconds))
    if s < 3600:
        return f"{s // 60} min"
    if s < 2 * 86400:
        return f"{s // 3600} h"
    return f"{s // 86400} days"


def unsent(now=None):
    """[{"kind", "what", "since" (epoch), "age", "how"}], oldest first. A run's text says how each of its sides stands
    when its delivery job (kit_job, 1.8.41) or receipt says: confirmed, never started, or needs checking."""
    expire()
    kit, now = kit_dir(), now or time.time()
    out = []
    briefs = kit / "briefs"
    modes = {p.stem[len("unsent-"):] for p in briefs.glob("unsent-*.txt")}
    modes |= {p.name[len("unsent-"):-len(".job.json")] for p in briefs.glob("unsent-*.job.json")}
    # A mode like morning@2026-12-21-070112 is an earlier run's, set aside when a later one started (1.8.44).
    for mode in sorted(m for m in modes if not m.endswith(("-work", "-personal"))):
        p = briefs / f"unsent-{mode}.txt"
        job, unread = _job(briefs / f"unsent-{mode}.job.json")
        try:
            text = p.read_text(encoding="utf-8", errors="replace").strip()
            since = p.stat().st_mtime
        except OSError:
            text, since = "", None
        if job is not None:
            if not _job_left(job):
                continue
            since = since or _epoch(job.get("made")) or now
        elif not text:
            if unread:                           # it may hold a message that never went, so it's said, not skipped (1.9.13)
                p = briefs / f"unsent-{mode}.job.json"
                try:
                    since = p.stat().st_mtime
                except OSError:
                    continue
                out.append({"kind": "unread", "what": f"the {mode.split('@')[0]} run's delivery job, which can't be read", "since": since, "mode": mode, "path": str(p),
                            "how": f"look in briefs/{p.name} for a message that never went, then delete the file"})
            continue
        day = (job or {}).get("date") or dt.date.fromtimestamp(since).isoformat()
        sides, check = "", []
        if job is not None:
            sides = f"{' from ' + day if '@' in mode else ''} ({_job_summary(job)})"
            check = [s for s, v in job["sides"].items() if v.get("state") in ("uncertain", "sending")]
        else:
            try:
                rec = json.loads((briefs / f"unsent-{mode}.receipt.json").read_text(encoding="utf-8"))
                failed = [s for s, v in (rec.get("sides") or {}).items() if isinstance(v, dict)
                          and v.get("state") == "failed"]
                sides = (f" (the {' and '.join(sorted(failed))} side{'s' if len(failed) > 1 else ''} didn't go)"
                         if failed and failed != ["all"] else "")
            except (OSError, ValueError, AttributeError):
                pass
        how = (f"kit-replay {day} --resend" + ("" if mode == "morning" else f" --run {mode}")
               if mode in ("morning", "weekly") else f"kit-unsent resend {mode} --yes")
        if check:
            how += (f"; what needs checking may have gone: kit-unsent confirm {mode} if it arrived, or resend with "
                    "--include-uncertain if it didn't")
        out.append({"kind": "run", "what": f"the {mode.split('@')[0]} run's text{sides}", "since": since, "how": how,
                    "mode": mode, "path": str(p), "day": day, "check": bool(check)})
    try:
        st = json.loads((kit / ".install/textback/state.json").read_text(encoding="utf-8-sig"))
        for u in st.get("unsent") or []:
            since = float(u.get("asked") or now)
            out.append({"kind": "reply", "what": "a text-back reply" + (f" to \"{_short(u.get('text'))}\""
                                                                         if u.get("text") else ""),
                        "since": since, "how": "text-back sends it again by itself every few minutes for 12 hours"})
    except (OSError, ValueError, AttributeError):
        pass
    held = _held(kit)
    if held:
        pages = _pages_state(kit)
        first = min(_epoch(r.get("held")) or now for r in held)
        how = ("text Kit \"more\" for the next page, or kit-restday release --all" if pages else
               "it goes when the rest day or quiet hours end (kit-restday release)")
        out.append({"kind": "held", "what": f"{len(held)} held text{'s' if len(held) != 1 else ''}"
                    + (" (pages waiting for \"more\")" if pages else ""), "since": first, "how": how})
    for r in out:
        r["age"] = age(now - r["since"])
    return sorted(out, key=lambda r: r["since"])


def _job(path):
    """(the job or None, whether there's one that can't be read)"""
    try:
        import kit_job
    except ImportError:
        return None, False
    try:
        return kit_job.load(path, strict=True), False
    except kit_job.Unreadable:
        return None, True


def _job_left(job):
    import kit_job
    return kit_job.left(job)


def _job_summary(job):
    import kit_job
    return kit_job.summary(job)


def _short(s, n=40):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 3].rstrip() + "..."


def _epoch(iso):
    try:
        return dt.datetime.fromisoformat(str(iso)).timestamp()
    except (TypeError, ValueError):
        return None


def _held(kit):
    return _read(kit / ".install/state/restday-held.jsonl")


def _pages_state(kit):
    try:
        return json.loads((kit / ".install/state/restday-pages.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ the audit
WORK_TAG = re.compile(r"(?i)\[work\]")
ACCOUNT_WORD = re.compile(r"(?i)\b(?:account|acct|card|routing|policy|member|ssn|tax ?id|ein|vin)\b[^\d\n]{0,12}\d[\d -]{3,}")
LONG_NUMBER = re.compile(r"(?<![\d.])\d(?:[ -]?\d){8,}(?![\d.])")
PHONE = re.compile(r"^(?:\(?\d{3}\)?[ -]\d{3}-\d{4}|\d{3}-\d{3}-\d{4})$")
AMOUNT = re.compile(r"(?i)(?:\$\s?\d[\d,]*(?:\.\d{1,2})?\b|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:dollars|usd)\b)")
HONORIFICS = {"mr", "mrs", "ms", "miss", "mx", "dr", "sister", "sis", "brother", "bro", "elder", "pastor", "deacon",
              "deaconess", "rev", "reverend", "prof", "jr", "sr", "ii", "iii"}
RULES = {
    "work": ("No work content in a text: work items stay in the work channels.",
             "the work and personal texts are written apart, and the phone gets only the personal one "
             "(kit_audience.side_text)"),
    "account": ("No account, card, or ID numbers in a text.",
                "Kit's writers never put numbers in a text; the desks keep them out of their own files"),
    "amount": ("No amounts in a text (finance, royalties, speaking fees, balances): totals stay in the briefs.",
               "the desks give totals only in the brief and nothing for the Text: line"),
    "name": ("First names only for the care list and the pipeline.",
             "the care and pipeline desks give first names in briefs and texts"),
}


def name_sources():
    """Surnames to watch for, from the care list and the pipeline (TEXT_AUDIT_NAMES: files in Kit's folder)."""
    kit, out = kit_dir(), set()
    files = [f.strip() for f in setting("TEXT_AUDIT_NAMES", "care/care-list.md,church/pipeline/people.json").split(",")
             if f.strip()]
    for rel in files:
        p = kit / rel
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        names = []
        if p.suffix == ".json":
            try:
                names = _json_names(json.loads(text))
            except ValueError:
                names = []
        else:
            names = [m.group(1) for m in re.finditer(r"^#{2,4}\s+([^(:\n]+)", text, re.M)]
        for n in names:
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", n) if w.lower().strip(".") not in HONORIFICS]
            if len(words) >= 2 and len(words[-1]) >= 3:
                out.add(words[-1])
    return out


def _json_names(data):
    out = []
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "name" and isinstance(v, str):
                out.append(v)
            else:
                out += _json_names(v)
    elif isinstance(data, list):
        for v in data:
            out += _json_names(v)
    return out


def mask(text, surnames=()):
    t = re.sub(r"\d", "#", text)
    for s in surnames:
        t = re.sub(rf"\b{re.escape(s)}\b", s[0] + ".", t)
    return _short(t, 90)


def audit(texts=None, days=7):
    """[{"when", "source", "rule", "said", "guard", "snippet"}] for each slip in the texts (sent(days) by default)."""
    texts = sent(days) if texts is None else texts
    work_terms = [w.strip() for w in setting("WORK_TERMS", "").split(",") if w.strip()]
    amount_ok = {s.strip().lower() for s in setting("TEXT_AUDIT_AMOUNT_SOURCES", "alert,alerts,trading").split(",")
                 if s.strip()}
    surnames = name_sources()
    slips = []
    for r in texts:
        text, source = str(r.get("text") or ""), str(r.get("source") or "")
        found = []
        if WORK_TAG.search(text) or any(re.search(rf"(?i)\b{re.escape(w)}\b", text) for w in work_terms):
            found.append("work")
        numbers = [m.group(0) for m in LONG_NUMBER.finditer(text) if not PHONE.match(m.group(0).strip())]
        if numbers or ACCOUNT_WORD.search(text):
            found.append("account")
        if AMOUNT.search(text) and source.lower() not in amount_ok:
            found.append("amount")
        hit = sorted(s for s in surnames if re.search(rf"\b[A-Z][a-z]+\s+{re.escape(s)}\b", text))
        if hit:
            found.append("name")
        for rule in found:
            said, guard = RULES[rule]
            slips.append({"when": dt.datetime.fromtimestamp(r.get("t", 0)).strftime("%a %d-%b %H:%M"),
                          "source": source or "a text", "rule": rule, "said": said, "guard": guard,
                          "snippet": mask(text, hit)})
    return slips
