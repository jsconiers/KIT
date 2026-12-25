"""kit_unanswered: a request with several parts, and which are still open after the latest replies (1.9.5), for kit-threads unanswered.

  asks(text)            the parts of a request: its questions, and the lines of a numbered or bulleted list
  look(thread, mine)    [{"ask", "state", "said", "who", "when"}] for your last message in it that asked for something:
      answered      a later reply takes it up by its number, quotes it and writes under it, or uses its words beside a figure, a date, a yes, or a no
      maybe         a later reply uses some of its words, with nothing that settles it
      open          nothing in a later reply touches it

It goes by words, so "maybe" and "open" are for you to read. A thread is read from kitmail's text and nothing is kept. Standard
library only.
"""
import re

import kit_threadcheck as tc

ITEM = re.compile(r"^\s{0,6}(?:(\d{1,2}|[a-h])[.)]|[-*•])\s+(\S.*)$")
SETTLES = re.compile(r"(?i)\b(?:yes|no|yep|nope|agreed|approved|confirmed|declined|done|sure|correct|works|will|won't|can't|cannot|attached|sent|not (?:yet|needed|possible))\b|\d")
ASKING = re.compile(r"(?i)^(?:please|can|could|would|will|do|does|did|is|are|when|what|who|where|which|why|how|send|confirm|let me know|tell|share|review)\b")
DEFER = re.compile(r"(?i)\b(?:get back to you|let you know|look into|check (?:on|with|and)|find out|not sure|will (?:check|ask|see))\b")


def asks(text):
    out, seen = [], set()
    lines = tc.own_words(text).splitlines()
    listed = [ITEM.match(ln) for ln in lines]
    wanted = any(ln.rstrip().endswith((":", "?")) for ln in lines if ln.strip())
    for m in listed:
        if m and (m.group(1) or m.group(2).endswith("?") or ASKING.match(m.group(2)) or wanted):
            t = " ".join(m.group(2).split())
            if len(t.split()) >= 2 and t.lower() not in seen:
                seen.add(t.lower())
                out.append({"n": m.group(1), "text": t})
    rest = "\n".join("." if m or not ln.strip() else re.sub(r":\s*$", ".", ln) for ln, m in zip(lines, listed))
    for q in re.findall(r"[^.!?\n]+(?:\n[^.!?\n]+)*\?", rest):
        q = " ".join(q.split())
        if len(q.split()) >= 3 and q.lower() not in seen:
            seen.add(q.lower())
            out.append({"n": None, "text": q})
    return out


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _reply_to(ask, body):
    """(state, the words that say so) in one reply."""
    want = tc.significant(ask["text"])
    lines = body.splitlines()
    for i, ln in enumerate(lines):                              # written under the quoted line
        if re.match(r"^\s*>", ln) and want and len(tc.significant(ln) & want) * 2 >= len(want):
            after = []
            for x in lines[i + 1:]:
                if re.match(r"^\s*>", x):
                    if after:
                        break
                    continue
                if x.strip():
                    after.append(x.strip())
                elif after:
                    break
            if after:
                said = " ".join(after)
                return ("maybe" if DEFER.search(said) else "answered"), said
    own = tc.own_words(body)
    if ask["n"]:
        m = re.search(rf"(?m)^\s*{re.escape(ask['n'])}[.):]\s*(\S.*)$", own)
        if m and m.group(1).strip().lower() != ask["text"].lower():
            return ("maybe" if DEFER.search(m.group(1)) else "answered"), m.group(1).strip()
    best = ("open", "")
    parts = _sentences(own)
    for i, s in enumerate(parts):
        hit = tc.significant(s) & want
        if not hit or s.endswith("?"):
            continue
        near = " ".join(parts[i:i + 2]) if len(s.split()) < 4 else s
        if len(hit) * 2 >= len(want) or len(hit) >= 2:
            if SETTLES.search(near) and not DEFER.search(near):
                return "answered", near
            best = ("maybe", near)
        elif best[0] == "open" and len(want) <= 3:
            best = ("maybe", near)
    return best


def look(thread, mine):
    msgs = tc.messages(thread)
    if all(m["date"] for m in msgs):
        msgs = sorted(msgs, key=lambda m: m["date"])
    at = next((i for i in range(len(msgs) - 1, -1, -1) if any(tc.is_me(p, mine) for p in msgs[i]["from"]) and asks(msgs[i]["body"])), None)
    if at is None:
        return None, []
    later = [m for m in msgs[at + 1:] if not any(tc.is_me(p, mine) for p in m["from"])]
    order, out = {"open": 0, "maybe": 1, "answered": 2}, []
    for a in asks(msgs[at]["body"]):
        got = {"ask": a["text"], "state": "open", "said": "", "who": "", "when": None}
        for m in later:                                             # a later reply's word stands over an earlier one's, unless it says less
            state, said = _reply_to(a, m["body"])
            if order[state] >= order[got["state"]] and state != "open":
                name = tc.label(m["from"][0]) if m["from"] else ""
                got.update(state=state, said=said[:200], who=re.sub(r"\s*<[^>]*>", "", name), when=m["date"])
        out.append(got)
    return dict(msgs[at], later=len(later)), out


def cmd(argv):
    """kit-threads unanswered FILE|-"""
    import pathlib
    import sys

    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    if len(argv) != 1:
        raise desk.Fail("kit-threads unanswered FILE|- (kitmail's text of the thread)")
    try:
        text = sys.stdin.read() if argv[0] == "-" else pathlib.Path(argv[0]).expanduser().read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise desk.Fail(f"can't read {argv[0]}: {e.strerror}")
    if not tc.messages(text):
        raise desk.Fail("no messages in that (kitmail read, with its From: and Date: lines)")
    mine = tc.me()
    if not any(mine):
        raise desk.Fail("Kit doesn't know which messages are yours: set KITMAIL_ME or OWNER_NAME (kit-settings ui)")
    msg, rows = look(text, mine)
    if msg is None:
        print("None of your messages in it asks for anything.")
        return 0
    n = {s: sum(r["state"] == s for r in rows) for s in ("open", "maybe", "answered")}
    print(f"You asked {desk.plural(len(rows), 'thing')}" + (f" on {msg['date']:%d-%b}" if msg["date"] else "") + f"; {desk.plural(msg['later'], 'reply', 'replies')} since. "
          + f"Open: {n['open']}. Maybe: {n['maybe']}. Answered: {n['answered']}.")
    for s in ("open", "maybe", "answered"):
        for r in rows:
            if r["state"] == s:
                print(f"  {s}: {r['ask'][:140]}" + (f"\n      {r['who'] + ': ' if r['who'] else ''}{r['said'][:160]}" if r["said"] else ""))
    if n["open"] + n["maybe"]:
        print("It goes by the words, so read those two kinds before you write back.")
    return 0
