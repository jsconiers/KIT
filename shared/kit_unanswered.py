"""kit_unanswered: a request with several parts, and which are still open after the latest replies (1.9.5), for kit-threads unanswered.

  asks(text)            the parts of a request: its questions, and the lines of a numbered or bulleted list
  look(thread, mine)    [{"ask", "state", "said", "who", "when"}] for your last message in it that asked for something:
      answered      a later reply takes it up by its number in a line that's about the same thing (it shares a word with it, or gives the
                    kind of thing asked for), quotes it and writes under it, or uses its words beside a figure, a date, a yes, or a no
      maybe         a later reply uses some of its words, with nothing that settles it, or answers with a pointer ("see page 3") or a question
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


NOT_NAMES = set("the a an i we it this that these those there here my our your his her their you he she they yes no not please sorry thanks thank ok okay "
                "see check refer look and but or so if when what which who how why as at in on for to of from with by also just still all some any each every both "
                "monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december "
                "mon tue tues wed thu thur thurs fri sat sun jan feb mar apr jun jul aug sep sept oct nov dec today tomorrow".split())


def _named(line):
    """True when a line names someone or something: a capitalized word that isn't a common one or a day, an address, or a phone number."""
    return bool(re.search(r"\S+@\S+\.\S+|\d{3}[-.\s]\d{4}", line)) or any(w.lower() not in NOT_NAMES for w in re.findall(r"\b[A-Z][A-Za-z'&-]+\b", line))


MONEY_ASK = re.compile(r"(?i)\bhow much\b|\bbudget\b|\bcost\b|\bprice\b|\bamount\b|\bestimate\b|\bquote\b")
MONEY = re.compile(r"(?i)[$€£]\s?\d|\d[\d,.]*\s?(?:k|m|usd|eur|gbp|dollars?|euros?|pounds?|percent|%)\b")
OTHER = re.compile(r"(?i)\b\d{1,2}[:/.-]\d{1,2}(?:[:/.-]\d{2,4})?\b|\b\d[\d,.]*\s?(?:days?|hours?|hrs?|weeks?|months?|years?|minutes?|mins?|people|persons?|"
                   r"am|pm|st|nd|rd|th|times?|rooms?|nights?|seats?|chairs?|tables?)\b|\b(?:mon|tue|wed|thu|fri|sat|sun|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,4}\b")
BARE = re.compile(r"(?i)(?:about|around|roughly|approx\.?|~|under|over|up to|at most|at least)?\s*[$€£]?\d[\d,.]*\s*(?:k|m)?\.?")


def _figure(line, asked=""):
    """True when a line gives the figure asked for (1.9.10, W12). For money, that's an amount with its sign or unit, or a number and
    nothing else; "I am out 3 days" has a number in it and says nothing about a budget. A count takes any number, as before."""
    if not re.search(r"\d", line):
        return False
    if not MONEY_ASK.search(asked) or MONEY.search(line) or BARE.fullmatch(line.strip()):
        return True
    return bool(re.search(r"\d", OTHER.sub(" ", line)))     # a number that isn't a count of days, a time or a date


KINDS = (("who or which", re.compile(r"(?i)\bwho(?:m|se)?\b|\bwhich\b|\bcontact\b|\bname\b"), _named),
         ("when", re.compile(r"(?i)\bwhen\b|\bwhat (?:time|day|date)\b|\bby when\b|\bdeadline\b|\bhow soon\b"),
          re.compile(r"(?i)\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b\d{1,2}(?::\d{2}|\s?[ap]m)\b|\b(?:today|tomorrow|tonight|next week|this week)\b|\b\d{1,2}/\d{1,2}\b").search),
         ("how much", re.compile(r"(?i)\bhow (?:much|many)\b|\bbudget\b|\bcost\b|\bprice\b|\bnumber of\b|\btotal\b|\bamount\b|\bestimate\b|\bquote\b"), _figure),
         ("yes or no", re.compile(r"(?i)^(?:can|could|will|would|is|are|do|does|did|should|have|has|may)\b"),
          re.compile(r"(?i)\b(?:yes|no|yep|nope|sure|agreed|approved|confirmed|declined|can't|cannot|won't|will do|not (?:yet|possible|needed))\b").search))


def gives(asked, line):
    """True when LINE holds the kind of thing ASKED is after: a name for who or which, a day for when, a figure for how much, a yes or a
    no for a question that takes one."""
    return any(q.search(asked) and (a(line, asked) if a is _figure else a(line)) for _kind, q, a in KINDS)


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


REF = (r"(?:(?:pages?|pp?\.|sections?|sec\.|slides?|tabs?|sheets?|lines?|rows?|items?|tables?|figures?|fig\.|chapters?|paragraphs?|attachments?|exhibits?|questions?)\s*#?\d+(?:\.\d+)*(?:\s*(?:-|\u2013|to|and|,)\s*\d+)*"
       r"|(?:appendix|exhibit|attachment)\s+\w\b)")
POINT = re.compile(r"(?i)\b(?:(?:please\s+)?(?:see|check|refer to|look (?:at|on|in))\s+(?:above|below|(?:on\s+|in\s+)?(?:my|the|your|our|his|her|their)\s+(?:\w+\s+){0,3}?(?:e-?mail|note|message|thread)\b"
                   r"|(?:on\s+|in\s+)?(?:the\s+)?" + REF + r")|(?:(?:on|in|at|under|per)\s+)?(?:the\s+)?" + REF + ")")
WORDS = re.compile(SETTLES.pattern.replace(r"|\d", ""))


def _beside(ask, said):
    """1.10.0 (W12): "See page 3" says where to look, and "How many are coming?" asks back; neither is the answer, though both sit where one
    would. None when SAID does neither, and the rules as they were hold. Otherwise whether what's left without them settles it."""
    parts = _sentences(said)
    own = " ".join(x for x in parts if not x.endswith("?"))
    rest = " ".join(POINT.sub(" ", own).split())
    if len(own) == len(" ".join(parts)) and rest == own:
        return None
    return bool(gives(ask["text"], rest) or WORDS.search(rest) or re.search(r"\d", rest) and not MONEY_ASK.search(ask["text"]))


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
                return ("maybe" if DEFER.search(said) or _beside(ask, said) is False else "answered"), said
    own = tc.own_words(body)
    best = ("open", "")
    if ask["n"]:
        m = re.search(rf"(?m)^\s*{re.escape(ask['n'])}[.):]\s*(\S.*)$", own)
        if m and m.group(1).strip().lower() != ask["text"].lower():
            line = m.group(1).strip()
            # The number counts only when the line is about the same thing (1.9.7): a reply with a numbered list of its own, about
            # something else, used to mark every request answered. Otherwise it's a maybe, and the reply's other words are still read.
            # 1.9.10 (W12): and a question back isn't an answer, whatever number it sits under; nor is a figure about something else.
            about = tc.significant(line) & want
            if MONEY_ASK.search(ask["text"]) and re.search(r"\d", line) and not _figure(line, ask["text"]) and len(about) * 2 < len(want):
                about = set()
            if (about or gives(ask["text"], line)) and not DEFER.search(line) and not line.rstrip().endswith("?") and _beside(ask, line) is not False:
                return "answered", line
            best = ("maybe", line)
    parts = _sentences(own)
    for i, s in enumerate(parts):
        hit = tc.significant(s) & want
        if not hit or s.endswith("?"):
            continue
        near = " ".join(parts[i:i + 2]) if len(s.split()) < 4 else s
        kind = gives(ask["text"], near)                       # it shares a word and holds the kind of thing asked for: a name, a day, a figure
        if len(hit) * 2 >= len(want) or len(hit) >= 2 or kind:
            if (SETTLES.search(near) or kind) and not DEFER.search(near) and _beside(ask, near) is not False:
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
