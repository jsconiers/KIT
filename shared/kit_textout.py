"""kit_textout: kit-textback's last part (1.9.13): sending replies.

  send(text, cfg)             text the owner, and only the owner: the text as sent, or None. send_file(path, cfg) the same for a file
  deliver(reply, st, cfg)     a finished reply; only one that went counts toward TEXTBACK_MAX_PER_HOUR
  resend_unsent(st, cfg)      the replies that didn't go, tried again as they were written: their commands aren't run again
  record_sent, sent_hashes    what Kit texted lately, so it never takes its own texts for commands
  held_key, clear_held        a page of held alerts leaves the hold only once it has gone
  PHONE                       the one thing here that reaches Messages (Phone). A test sets it to a stand-in
"""
import datetime as dt
import hashlib
import json
import subprocess
import time

import kit_logs
import kit_save  # a whole file in one step (1.9.8)
import kit_textbase as base

MAC_IMESSAGE = '''
on run argv
  tell application "Messages"
    set svc to 1st account whose service type = iMessage
    send (item 2 of argv) to participant (item 1 of argv) of svc
  end tell
end run
'''
MAC_IMESSAGE_FILE = '''
on run argv
  set theFile to POSIX file (item 2 of argv)
  tell application "Messages"
    set svc to 1st account whose service type = iMessage
    send theFile to participant (item 1 of argv) of svc
  end tell
end run
'''
RESEND_EVERY = 300          # seconds between tries of a reply that didn't send
RESEND_FOR = 12 * 3600      # how long such a reply keeps being tried, time paused not counted (1.9.12)


class Phone:
    """The last step: Messages itself. Each gives None once Messages took it, or the rest of a line for the log. A test sets PHONE to a stand-in
    with these two."""

    def text(self, to, msg):
        return self._messages(MAC_IMESSAGE, to, msg, 60)

    def file(self, to, path):
        return self._messages(MAC_IMESSAGE_FILE, to, str(path), 90)

    def _messages(self, script, to, what, limit):
        try:
            r = subprocess.run(["/usr/bin/osascript", "-", to, what], input=script, capture_output=True, text=True, timeout=limit)
        except (OSError, subprocess.SubprocessError) as e:
            return f": {e}"
        return None if r.returncode == 0 else f" to one handle: {(r.stderr or '').strip()[:160]}"


PHONE = Phone()


def answered_this_hour(st):
    return [t for t in st.get("answered", []) if time.time() - t < 3600]


def deliver(reply, st, cfg):
    """Send a finished reply. Only a delivered one counts toward TEXTBACK_MAX_PER_HOUR."""
    sent = send(reply, cfg)
    if sent:
        st["answered"] = answered_this_hour(st) + [time.time()]
    return sent


def resend_unsent(st, cfg):
    """Try again the replies that didn't send (st["unsent"]), oldest first, at most every RESEND_EVERY seconds
    each and for RESEND_FOR. The command that made a reply isn't run again: its finished text is sent."""
    waiting = st.get("unsent") or []
    now, keep, looked = time.time(), [], st.pop("paused_look", None)     # when Kit was last seen paused
    if base.PAUSED.exists():
        st["paused_look"] = now
    if not waiting:
        return
    for u in waiting if looked else []:
        u["first"] = u.get("first", now) + max(0, now - max(looked, u.get("first", now)))
    for at, u in enumerate(waiting):
        if now - u.get("first", now) > RESEND_FOR:
            base.log(f"gave up resending a reply after {RESEND_FOR // 3600} hours: {u.get('text', '')!r}")
            continue
        if base.PAUSED.exists() or now - u.get("last", 0) < RESEND_EVERY \
                or len(answered_this_hour(st)) >= base.max_per_hour(cfg):
            keep.append(u)
            continue
        u["last"], u["tries"] = now, u.get("tries", 1) + 1
        reply = u["reply"]
        if now - u.get("asked", now) > 600 and not reply.startswith("(Your text from"):
            asked = dt.datetime.fromtimestamp(u["asked"])
            reply = f"(Your text from {asked:%H:%M}) " + reply if now - u["asked"] < 20 * 3600 else f"(Your text from {asked:%d-%b %H:%M}) " + reply
        sent = deliver(reply, st, cfg)
        if sent:
            st["unsent"] = keep + waiting[at + 1:]
            base.save_state(st)               # it went: a stop from here on doesn't send it again (1.9.13)
            clear_held(u.get("held"))
            st["last_answer"] = {"time": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "text": u.get("text", ""),
                                 "reply": sent[:120], "sent": True}
            base.log(f"resent after {u['tries']} tries: {u.get('text', '')!r}")
        else:
            keep.append(u)
    st["unsent"] = keep
    base.save_state(st)


def record_sent(text, source="reply"):
    base.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(base.LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "h": base.digest(text)}) + "\n")
    try:   # a copy for the weekly sent-text audit (1.8.29; owner-only, SENT_TEXTS_DAYS days)
        import kit_texts
        kit_texts.log_text(text, source)
    except Exception:  # noqa: BLE001 - the copy never stops a reply
        kit_logs.note()
        pass


def sent_hashes(days=3):
    """Hashes of what Kit texted lately; trims the ledger to `days` days as it reads it."""
    if not base.LEDGER.exists():
        return set()
    cutoff = time.time() - days * 86400
    keep, hashes = [], set()
    for line in base.LEDGER.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("t", 0) >= cutoff:
            keep.append(line)
            hashes.add(row.get("h"))
    if len(keep) < 2000:
        kit_save.text(base.LEDGER, "\n".join(keep) + ("\n" if keep else ""))     # in one step (1.9.8): a stop halfway used to leave half the list of texts already answered
    return hashes


def send(text, cfg, dry=False):
    msg = text if text.startswith(base.PREFIX) else base.PREFIX + text
    if len(msg) > 1600:
        msg = msg[:1590].rstrip() + " ..."
    if dry or base.DRY:
        return msg
    for to in (cfg.get("IMESSAGE_TO", ""), cfg.get("IMESSAGE_TO_ALT", "")):
        if not to:
            continue
        why = PHONE.text(to, msg)
        if why is None:
            record_sent(msg)
            return msg
        base.log(f"send failed{why}")
    return None


def send_file(path, cfg):
    """Text a file to the owner (and only the owner). True if Messages took it."""
    if base.DRY:
        return True
    for to in (cfg.get("IMESSAGE_TO", ""), cfg.get("IMESSAGE_TO_ALT", "")):
        if not to:
            continue
        why = PHONE.file(to, path)
        if why is None:
            return True
        base.log(f"file send failed{why}")
    return False


def held_key(rec):
    return hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()


def clear_held(keys):
    """A page of held alerts went: those alerts, and no others, leave the hold."""
    if not keys:
        return
    import kit_restday as kr
    kr.clear([r for r in kr.held() if held_key(r) in keys])
    kr.set_pages_state(len(kr.held()))
