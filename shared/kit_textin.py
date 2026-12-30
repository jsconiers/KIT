"""kit_textin: kit-textback's first part (1.9.13): reading texts in.

  chat_ids(cfg)                  the conversation that is the owner's own, by every name Messages may keep it under. KitMessages.app is
                                 asked for these alone, so a text in any other conversation is never read
  fetch(since, chats, wait)      new messages from KitMessages.app: (max_rowid, messages, error)
  fresh(msgs, st, mine)          each (message, text) to answer, once: not a reaction, not from before Kit listened, not Kit's own, not
                                 the second copy of a text to yourself, and iMessage only. ST notes it before it's handed over
  for_kit(text)                  what follows "Kit", or None for a text that isn't for Kit
  body_text(b64)                 the words of a message Messages kept in its archived form
"""
import base64
import json
import os
import pathlib
import re
import subprocess
import tempfile
import time

import kit_textbase as base

TRIGGER = re.compile(r"^\s*kit\b[\s,:;.!-]*(.*)$", re.I | re.S)


def chat_ids(cfg):
    """The conversation ids that are the owner's own: IMESSAGE_TO and IMESSAGE_TO_ALT, as Messages
    may store them (a phone number with or without +1, an Apple ID in any case)."""
    out = []
    for h in (cfg.get("IMESSAGE_TO", ""), cfg.get("IMESSAGE_TO_ALT", "")):
        h = h.strip()
        if not h:
            continue
        if "@" in h:
            out += [h, h.lower()]
        else:
            digits = re.sub(r"\D", "", h)
            if len(digits) == 11 and digits.startswith("1"):
                digits = digits[1:]
            if len(digits) == 10:
                out += [f"+1{digits}", digits, f"1{digits}"]
            elif digits:
                out += [f"+{digits}", digits]
            out.append(h)
    return list(dict.fromkeys(out))


def body_text(b64):
    """Text from Messages' archived message body (an NSArchiver typedstream NSAttributedString)."""
    try:
        blob = base64.b64decode(b64)
    except ValueError:
        return ""
    i = blob.find(b"NSString")
    if i < 0:
        return ""
    j = blob.find(b"+", i)
    if j < 0 or j + 1 >= len(blob):
        return ""
    n, k = blob[j + 1], j + 2
    if n == 0x81:
        n, k = int.from_bytes(blob[k:k + 2], "little"), k + 2
    elif n == 0x82:
        n, k = int.from_bytes(blob[k:k + 4], "little"), k + 4
    return blob[k:k + n].decode("utf-8", "replace")


def for_kit(text):
    """The text after "Kit", or None if the text isn't for Kit. Kit's own texts start "Kit · "."""
    m = TRIGGER.match(text or "")
    if not m:
        return None
    rest = m.group(1).strip()
    if rest and not (rest[0].isalnum() or rest[0] == "?"):
        return None
    return rest


def fetch(since, chats, wait):
    """New messages from KitMessages.app: (max_rowid, messages, error)."""
    fd, out = tempfile.mkstemp(prefix="kit-messages-", suffix=".json")
    os.close(fd)
    os.unlink(out)
    try:
        subprocess.run(["/usr/bin/open", "-W", "-n", "-g", str(base.APP), "--args", "--out", out, "--since", str(since),
                        "--chats", ",".join(chats), "--wait", str(wait), "--every", "2"],
                       capture_output=True, timeout=wait + 60)
        data = json.loads(pathlib.Path(out).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return None, [], f"KitMessages gave no answer ({str(e)[:80]})"
    finally:
        if os.path.exists(out):
            os.unlink(out)
    if data.get("error"):
        return None, [], f"{data['error']}: {data.get('detail', '')}"
    return data.get("max_rowid"), data.get("messages", []), None


def fresh(msgs, st, mine):
    """The texts in MSGS to answer, as (message, text), one at a time: ST has noted each when it's handed over, so whoever saves ST before
    answering never answers it twice. MINE: hashes of what Kit sent (kit_textout.sent_hashes)."""
    seen = st.setdefault("recent", [])        # [hash, unix time] of texts already handled
    now = time.time()
    seen[:] = [s for s in seen if now - s[1] < 600]
    for m in msgs:
        st["last_rowid"] = max(st.get("last_rowid", 0), m["rowid"])
        if m.get("assoc") or m.get("item"):
            continue                          # reactions, renames, and other non-messages
        if m.get("date", 0) < st.get("since_time", 0):
            continue                          # from before Kit started listening
        text = m.get("text") if m.get("text") is not None else body_text(m.get("body", ""))
        text = (text or "").replace("\ufffc", "").strip()
        if not text or for_kit(text) is None:
            continue
        if m.get("service") and m["service"] != "iMessage":
            base.log(f"ignored a {m['service']} message (iMessage only)")
            continue
        h = base.digest(text)
        if h in mine:
            continue                          # Kit's own text
        if any(s[0] == h and abs(s[1] - m["date"]) < 20 for s in seen):
            continue                          # the other copy of a text to yourself
        seen.append([h, m["date"]])
        yield m, text
