"""kit_shouldcall: a run of texts that should have been a call (1.10.0), for kit-touch shouldcall.

  kit-touch shouldcall [--days 7] [--each 6]

  bursts(db, now, days, each)   [{"who", "start", "end", "mine", "theirs", "asks": [(whose, the question)]}]: one-to-one threads with EACH
                                texts or more from both sides inside one hour that ended with a question still open. ASKS is the last two
                                nobody answered

The questions are shown on this screen only: they aren't kept, put in the brief, or texted. Messages' own file is opened to read. A group,
a short code, and a thread with a one-time code in it are left out. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re
import sqlite3

import kit_daily as kd
import kit_desk as desk
import kit_unreplied as ku

HOUR = dt.timedelta(hours=1)
SETTLED = re.compile(r"(?i)^\W*(?:ok(?:ay)?|perfect|great|sounds good|deal|done|agreed|got it|works for me|that works|see you (?:then|there|at)|will do|all set|settled|let's do (?:it|that)|yes,? let's)\b")
SHORT = re.compile(r"(?i)^\W*(?:yes|yeah|yep|no|nope|sure|maybe|\d)")


def _open(rows):
    """The questions in ROWS [(mine, when, text)] nobody answered: the other side said nothing after it that isn't a question back."""
    out = []
    for i, (mine, _t, s) in enumerate(rows):
        for q in re.findall(r"[^.!?\n]*\?", s):
            later = [x for m, _w, x in rows[i + 1:] if m != mine]
            words = {w for w in re.findall(r"[a-z]{4,}", q.lower())} - {"what", "when", "where", "which", "would", "could", "should", "have", "does", "your", "that", "this", "with", "about", "will"}
            said = [x for x in later if not x.strip().endswith("?")]
            if any(SHORT.match(x) for x in said[:1]) or any(words & set(re.findall(r"[a-z]{4,}", x.lower())) for x in said):
                continue
            if len(q.split()) > 1:
                out.append(("you" if mine else "they", " ".join(q.split())))
    return out


def bursts(db, now, days=7, each=6):
    since = now - dt.timedelta(days=days)
    skew = now - dt.datetime.fromtimestamp(now.timestamp(), dt.timezone.utc).replace(tzinfo=None)      # Messages keeps UTC
    con = sqlite3.connect(f"file:{pathlib.Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        chats = con.execute("SELECT c.ROWID, (SELECT COUNT(*) FROM chat_handle_join h WHERE h.chat_id = c.ROWID), "
                            "(SELECT h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id WHERE j.chat_id = c.ROWID LIMIT 1) FROM chat c").fetchall()
        one = {}
        for cid, people, who in chats:
            if people == 1 and who and not re.fullmatch(r"\+?\d{3,6}", who):
                one.setdefault(ku.key(who), []).append((cid, who))
        out = []
        for theirs in one.values():
            rows = {}
            for cid, _w in theirs:
                for rid, mine, at, text, blob, kind in con.execute("SELECT m.ROWID, m.is_from_me, m.date, m.text, m.attributedBody, m.associated_message_type FROM message m "
                                                                   "JOIN chat_message_join j ON j.message_id = m.ROWID WHERE j.chat_id = ? ORDER BY m.date DESC LIMIT 2000", (cid,)):
                    t = ku.when(at) + skew
                    if not kind and since <= t <= now:                      # a tap on a text isn't a text
                        rows[rid] = (bool(mine), t, ku.body(text, blob).strip())
            rows = sorted(rows.values(), key=lambda r: r[1])
            if any(ku.CODES.search(s) for _m, _t, s in rows):
                continue
            best, i = None, 0
            for j in range(len(rows)):
                while rows[j][1] - rows[i][1] > HOUR:
                    i += 1
                run = rows[i:j + 1]
                mine = sum(1 for r in run if r[0])
                if mine >= each and len(run) - mine >= each:
                    best = (i, j)                                           # the latest hour with that many each way
            if not best:
                continue
            i, j = best
            while j + 1 < len(rows) and rows[j + 1][1] - rows[j][1] <= HOUR:       # and what was said straight after it
                j += 1
            run, asks = rows[i:j + 1], _open(rows[i:])
            last = [s for _m, _t, s in rows[-2:]]
            if not asks or any(SETTLED.search(s) and "?" not in s for s in last):
                continue
            mine = sum(1 for r in run if r[0])
            out.append({"who": theirs[0][1], "start": run[0][1], "end": run[-1][1], "mine": mine, "theirs": len(run) - mine, "asks": asks[-2:]})
    finally:
        con.close()
    return sorted(out, key=lambda b: b["end"], reverse=True)


def cmd(argv):
    """kit-touch shouldcall [--days 7] [--each 6]"""
    import kit_undo
    kit_undo.none("it only reads")
    days = desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 30, True)
    each = desk.number(desk.opt(argv, "--each", "6"), "--each", 3, 100, True)
    desk.done(argv, "kit-touch shouldcall [--days 7] [--each 6]")
    db = pathlib.Path(os.path.expanduser(os.environ.get("KIT_MESSAGES_DB", "~/Library/Messages/chat.db")))
    book = pathlib.Path(os.path.expanduser(os.environ.get("KIT_CONTACTS", "~/Library/Application Support/AddressBook")))
    if not db.parent.is_dir():
        raise desk.Fail("this computer has no Messages history (it reads the Mac's own)")
    try:
        got = bursts(db, kd.now(), days, each)
    except (sqlite3.Error, OSError):
        raise desk.Fail("Messages can't be read from here. macOS asks for Full Disk Access for the app this runs in (System Settings, Privacy & Security). That's yours to give, or not")
    if not got:
        print(f"No thread in the last {desk.plural(days, 'day')} had {each} texts or more each way in an hour and ended with a question open.")
        return 0
    who = ku.names(book)
    for b in got:
        h = b["who"]
        name = who.get(ku.key(h)) or ("a number ending " + ku.key(h)[-4:] if "@" not in h else "an address that isn't in your contacts")
        print(f"{name}: {b['mine']} texts from you and {b['theirs']} from them, {kd.fmt(b['start'].date())} {b['start']:%H:%M} to {b['end']:%H:%M}, and still open. A call would answer:")
        for whose, q in b["asks"]:
            print(f"  {'You' if whose == 'you' else 'They'} asked: {kd.clip(q, 160)}")
    print("On this screen only: nothing is kept. An answer given by phone or in person isn't seen here.")
    return 0
