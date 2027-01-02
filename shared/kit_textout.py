"""kit_textout: kit-textback's last part (1.9.13): sending replies.

  send(text, cfg)             text the owner, and only the owner: the text as sent, or None. send_file(path, cfg) the same for a file
  deliver(reply, st, cfg)     a finished reply; only one that went counts toward TEXTBACK_MAX_PER_HOUR
  resend_unsent(st, cfg)      the replies that didn't go, tried again as they were written: their commands aren't run again
  settle(st, kept)            what an answer listed counts as shown once it went (1.10.0); unsure_list(st) when one may have gone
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
import kit_shown
import kit_textbase as base
import kit_texts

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


class Unsure(str):
    """Messages had it and never answered: it may have gone."""


class Phone:
    """The last step: Messages itself. Each gives None once Messages took it, or the rest of a line for the log (Unsure when it may have gone). A test sets PHONE to a stand-in
    with these two."""

    def text(self, to, msg):
        return self._messages(MAC_IMESSAGE, to, msg, 60)

    def file(self, to, path):
        return self._messages(MAC_IMESSAGE_FILE, to, str(path), 90)

    def _messages(self, script, to, what, limit):
        try:
            r = subprocess.run(["/usr/bin/osascript", "-", to, what], input=script, capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired as e:
            return Unsure(f": {e}")
        except (OSError, subprocess.SubprocessError) as e:
            return f": {e}"
        return None if r.returncode == 0 else f" to one handle: {(r.stderr or '').strip()[:160]}"


PHONE = Phone()
UNSURE = [False]            # whether the last text send() couldn't send may have gone all the same


def answered_this_hour(st):
    return [t for t in st.get("answered", []) if time.time() - t < 3600]


def settle(st, kept):
    """An answer went, so what it listed is what you've been shown: its to-do numbers (put by under a word) and its documents are the ones
    "done 2" and "send 2" go by from now (1.10.0). KEPT: {"shown": the word, "listed": {...}}, either or neither."""
    st.update(kept.get("listed") or {})
    if not kept.get("shown"):
        return
    try:
        kit_shown.commit(kept["shown"], base.KIT)
        st["listed_at"] = time.time()
    except OSError as e:
        base.log(f"the numbers of the list that was just sent couldn't be kept ({type(e).__name__}): the ones from before still count")


def unsure_list(st):
    """A list that may have reached you, or may not: until it's sent again, a number could be from it or from the one before."""
    return any(u.get("shown") and u.get("maybe") and u.get("made", u.get("first", 0)) > st.get("listed_at", 0) for u in st.get("unsent") or [])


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
        late = max(0, now - max(looked, u.get("first", now)))
        if late and u.get("maybe"):
            u.setdefault("made", u.get("first", now))     # when it was written (1.10.2): "first" moves with the pause, past a list you've been shown since
        u["first"] = u.get("first", now) + late
    for at, u in enumerate(waiting):
        if now - u.get("first", now) > RESEND_FOR:
            base.log(f"gave up resending a reply after {RESEND_FOR // 3600} hours: {u.get('text', '')!r}")
            kit_shown.drop(u.get("shown", ""), base.KIT)
            continue
        if u.get("going", 0) > 1:             # twice Kit stopped between sending it and noting that it went
            base.log(f"not sent again, since it may have gone twice already: {u.get('text', '')!r}")
            settle(st, u)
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
        u["going"] = u.get("going", 0) + 1
        base.save_state(st)                   # before it's sent (1.10.0): a state that can't be saved sends nothing, where it sent this at every look
        sent = deliver(reply, st, cfg)
        u.pop("going")
        if sent:
            settle(st, u)
            st["unsent"] = keep + waiting[at + 1:]
            base.save_state(st)               # it went: a stop from here on doesn't send it again (1.9.13)
            clear_held(u.get("held"))
            st["last_answer"] = {"time": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "text": u.get("text", ""),
                                 "reply": sent[:120], "sent": True}
            base.log(f"resent after {u['tries']} tries: {u.get('text', '')!r}")
        else:
            if UNSURE[0]:
                u["maybe"] = True
            keep.append(u)
    st["unsent"] = keep
    base.save_state(st)


def record_sent(text, source="reply"):
    """The text has gone by now, so nothing here may fail (1.10.0): an error reached the watcher, which began again and sent the reply again."""
    try:
        kit_texts.receipt(base.LEDGER, text)
    except OSError as e:
        kit_logs.note()
        base.log(f"a text went, but it couldn't be noted in {base.LEDGER.name} ({type(e).__name__}); it isn't sent again")
    try:   # a copy for the weekly sent-text audit (1.8.29; owner-only, SENT_TEXTS_DAYS days)
        kit_texts.log_text(text, source)
    except Exception:  # noqa: BLE001 - the copy never stops a reply
        kit_logs.note()
        pass


def sent_hashes(days=3):
    """Hashes of what Kit texted lately; trims the ledger to `days` days as it reads it."""
    return kit_texts.receipts(base.LEDGER, days)


def send(text, cfg, dry=False):
    msg = text if text.startswith(base.PREFIX) else base.PREFIX + text
    if len(msg) > 1600:
        msg = msg[:1590].rstrip() + " ..."
    if dry or base.DRY:
        return msg
    UNSURE[0] = False
    for to in (cfg.get("IMESSAGE_TO", ""), cfg.get("IMESSAGE_TO_ALT", "")):
        if not to:
            continue
        why = PHONE.text(to, msg)
        if why is None:
            record_sent(msg)
            return msg
        UNSURE[0] |= isinstance(why, Unsure)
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
