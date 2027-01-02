"""kit_unreplied: personal messages with a question in them that you haven't answered (1.9.6), for kit-touch unanswered. Names only, and
how long; never a word of a message, and nothing is kept.

  threads(db, now, days)     [(handle, when, how many)]: one-to-one threads whose last word is theirs, asks something, and is DAYS old or
                             more (30 at most). Groups, short codes, and one-time codes are left out. A person's threads are read
                             as one, by their number
  names(folder)              {the last ten digits, or an address: a name}, from this Mac's contacts

Messages' own file is opened to read and never copied. Without the permission macOS asks for, it says which one and stops: granting it
is yours to do. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re
import sqlite3

import kit_desk as desk
import kit_same
from kit_same import person as key  # a number or an address as the one person it reaches (kit_same since 1.9.8)

APPLE = dt.datetime(2001, 1, 1)
ASKS = re.compile(r"(?i)\?|\b(?:let me know|call me|text me|when you (?:can|get)|can you|could you|are you|do you|did you|will you|what time|please)\b")
MACHINE = re.compile(r"(?i)\b(?:verification|one[- ]time|security|login|passcode)\b.*\bcode\b|\breply stop\b|\bunsubscribe\b")      # whoever sends these is a program
CODES = re.compile(MACHINE.pattern + r"|\bcode is\b")      # and "the gate code is 4821" can be a friend: that message is passed over, not the rest (1.10.2)


def body(text, blob):
    if text:
        return text
    if not blob:                                      # newer Messages keeps the words only in a packed form
        return ""
    raw = bytes(blob)
    i = raw.find(b"NSString")
    if i < 0:
        return ""
    raw = raw[i + 8:]
    j = raw.find(b"+")
    if j < 0 or j + 2 >= len(raw):
        return ""
    n, k = raw[j + 1], j + 2
    if n == 0x81:
        n, k = int.from_bytes(raw[j + 2:j + 4], "little"), j + 4
    elif n == 0x82:
        n, k = int.from_bytes(raw[j + 2:j + 6], "little"), j + 6
    return raw[k:k + n].decode("utf-8", "replace")


def when(v):
    v = v or 0
    return APPLE + dt.timedelta(seconds=v / 1e9 if v > 1e11 else v)


def threads(db, now, days=2, most=30):
    con = sqlite3.connect(f"file:{pathlib.Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        chats = con.execute("SELECT c.ROWID, (SELECT COUNT(*) FROM chat_handle_join h WHERE h.chat_id = c.ROWID), "
                            "(SELECT h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id WHERE j.chat_id = c.ROWID LIMIT 1) FROM chat c").fetchall()
        out, one = {}, {}
        for cid, people, who in chats:
            if people != 1 or not who or re.fullmatch(r"\+?\d{3,6}", who):
                continue
            one.setdefault(key(who), []).append((cid, who))
        # A person's one-to-one conversations are read together (1.9.7): someone with both an SMS and an iMessage thread was listed as
        # waiting when your reply went in the other one.
        for _person, theirs_chats in one.items():
            who = theirs_chats[0][1]
            rows = []
            for cid, _w in theirs_chats:
                rows += con.execute("SELECT m.is_from_me, m.date, m.text, m.attributedBody, m.associated_message_type FROM message m JOIN chat_message_join j ON j.message_id = m.ROWID "
                                    "WHERE j.chat_id = ? ORDER BY m.date DESC LIMIT 12", (cid,)).fetchall()
            rows = sorted(rows, key=lambda x: x[1] or 0, reverse=True)[:12]
            theirs = []
            for mine, at, text, blob, kind in rows:
                if mine:                              # your reply, or your tap on one of theirs, is an answer
                    break
                if kind:
                    continue
                theirs.append((when(at) + (now - dt.datetime.fromtimestamp(now.timestamp(), dt.timezone.utc).replace(tzinfo=None)), body(text, blob)))
            asked = [(t, s) for t, s in theirs if ASKS.search(s) and not CODES.search(s)]
            if not asked or any(MACHINE.search(s) for _t, s in theirs):
                continue
            first = min(t for t, _s in asked)
            age = (now - first).total_seconds() / 86400
            if days <= age <= most and (who not in out or first < out[who][0]):
                out[who] = (first, len(theirs))
                handles = sorted({w for _c, w in theirs_chats})
                JOINED[who] = (len(theirs_chats), kit_same.people(handles[0], handles[-1]) if len(theirs_chats) > 1 else "")
    finally:
        con.close()
    return sorted(((w, t, n) for w, (t, n) in out.items()), key=lambda r: r[1])


JOINED = {}        # handle: (how many conversations were read as one, why), from the last threads() (1.9.8: the screen says why)




def names(folder):
    out = {}
    for db in [pathlib.Path(folder) / "AddressBook-v22.abcddb"] + sorted(pathlib.Path(folder).glob("Sources/*/AddressBook-v22.abcddb")):
        if not db.is_file():
            continue
        try:
            con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=5)
            for table, col in (("ZABCDPHONENUMBER", "ZFULLNUMBER"), ("ZABCDEMAILADDRESS", "ZADDRESS")):
                for a, b, org, v in con.execute(f"SELECT r.ZFIRSTNAME, r.ZLASTNAME, r.ZORGANIZATION, t.{col} FROM {table} t JOIN ZABCDRECORD r ON r.Z_PK = t.ZOWNER"):
                    if v and (a or b or org):
                        out.setdefault(key(v), " ".join(x for x in (a, b) if x) or org)
            con.close()
        except sqlite3.Error:
            continue
    return out


def cmd(argv):
    """kit-touch unanswered [--days 2]"""
    import kit_daily as kd
    import kit_undo
    kit_undo.none("it only reads")
    days = desk.number(desk.opt(argv, "--days", "2"), "--days", 0, 30)
    desk.done(argv, "kit-touch unanswered [--days 2]")
    db = pathlib.Path(os.path.expanduser(os.environ.get("KIT_MESSAGES_DB", "~/Library/Messages/chat.db")))
    book = pathlib.Path(os.path.expanduser(os.environ.get("KIT_CONTACTS", "~/Library/Application Support/AddressBook")))
    if not db.parent.is_dir():
        raise desk.Fail("this computer has no Messages history (it reads the Mac's own)")
    now = kd.now() if hasattr(kd, "now") else dt.datetime.now()
    try:
        rows = threads(db, now, days)
    except (sqlite3.Error, OSError):
        raise desk.Fail("Messages can't be read from here. macOS asks for Full Disk Access for the app this runs in (System Settings, Privacy & Security). That's yours to give, or not")
    who = names(book)
    if not rows:
        print(f"Nobody has waited {days:g} days for an answer to a text.")
        return 0
    print(f"Waiting for an answer from you ({len(rows)}):")
    for h, t, _n in rows:
        name = who.get(key(h)) or ("a number ending " + key(h)[-4:] if "@" not in h else "an address that isn't in your contacts")
        n, same = JOINED.get(h, (1, ""))
        print(f"  {name}: {desk.plural(max(1, int((now - t).total_seconds() // 86400)), 'day')}" + (f" ({n} conversations read as one: {same})" if n > 1 and same else ""))
    print("Names only. What they asked stays in Messages.")
    return 0
