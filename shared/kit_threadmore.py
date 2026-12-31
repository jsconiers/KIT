"""kit_threadmore: four looks at a mail thread, or at what you sent (1.10.0), for kit-threads. kit_threadread reads the mail; nothing is kept
or sent.

  kit-threads joined FILE|-            who came on late and who dropped off, and the decisions made before each one came that the message
                                       bringing them in didn't carry
  kit-threads woke FILE|- [--days 30] [--draft]
                                       a thread that went quiet and is back: the last thing asked before the break, what was promised and
                                       hasn't been seen since, and a reply to start from
  kit-threads copy FILE|- [--write]    a forwarded chain as a reading copy: each paragraph once, under who wrote it and when
  kit-threads told ["A" "B"] --sent FILE|- [--about "WORDS"]
                                       two people you told different dates or owners, in your sent mail, side by side

joined(msgs), woke(msgs, days), copy(msgs), and told(msgs, a, b, about) are the working, for a command or a run that has the messages already.
Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_day
import kit_desk as desk
import kit_promises as kp
import kit_threadcheck as tc
import kit_threadread as tr


def _when(m, clock=False):
    return (kd.fmt(m["when"].date()) + (f" {m['when']:%H:%M}" if clock and m["when"].time() != dt.time() else "")) if m["when"] else "no date"


_count = desk.plural


# ------------------------------------------------------------------ who joined the thread late (51)
def joined(msgs):
    """{"joined": [{"who", "at": the message that brought them in, "missed": [(message, sentence)], "had": n}], "left": [{"who", "after": message}]}.
    One who's quoted further back was there already. HAD counts the decisions that message quoted below it."""
    first, last, names = {}, {}, {}
    for i, m in enumerate(msgs):
        for a, n in m["people"].items():
            first.setdefault(a, i)
            last[a] = i
            names[a] = names.get(a) or n
        for q in tr.below(m):
            for a, n in list(q["people"].items()) + ([(q["addr"], q["who"])] if q["addr"] else []):
                names[a] = names.get(a) or n
                if a and (not q["when"] or not msgs[0]["when"] or q["when"] < msgs[0]["when"]):
                    first[a] = min(first.get(a, i), 0)               # they were on it before the first message here
    out = {"joined": [], "left": []}
    for a, i in sorted(first.items(), key=lambda x: (x[1], x[0])):
        if i == 0 or a not in last:
            continue
        carried = {tr.key(p) for q in tr.below(msgs[i]) for p in q["own"]}
        missed, had, seen = [], 0, set()
        for m in msgs[:i]:
            for src, p in [(m, p) for p in m["own"]] + [(q, p) for q in tr.below(m) for p in q["own"]]:
                for s in tr.decided(p):
                    if tr.key(s) in seen:
                        continue
                    seen.add(tr.key(s))
                    if any(tr.key(s) in c for c in carried):
                        had += 1
                    else:
                        missed.append((src, s))
        out["joined"].append({"who": names[a] or a, "at": msgs[i], "missed": missed, "had": had})
    for a, i in sorted(last.items(), key=lambda x: (x[1], x[0])):
        if i < len(msgs) - 1:
            out["left"].append({"who": names[a] or a, "after": msgs[i], "since": len(msgs) - 1 - i})
    return out


def cmd_joined(argv):
    import kit_undo
    kit_undo.none("it only reads")
    if len(argv) != 1:
        raise desk.Fail("kit-threads joined FILE|- (kitmail's text of the thread)")
    msgs = tr.load(argv[0])
    if len(msgs) < 2:
        print("One message, so nobody joined late. Give the whole thread, each message with its own From: and To: lines.")
        return 0
    got = joined(msgs)
    if not got["joined"] and not got["left"]:
        print(f"The same people were on all {len(msgs)} messages.")
    for r in got["joined"]:
        print(f"{r['who']} came on {_when(r['at'], True)}, with {tr.name(r['at'])}'s message.")
        for m, s in r["missed"]:
            print(f"  May have missed: {_when(m)}, {tr.name(m)}: {kd.clip(s, 160)}")
        if r["had"]:
            print(f"  {_count(r['had'], 'decision')} made before that {'was' if r['had'] == 1 else 'were'} in the text quoted below it.")
        if not r["missed"] and not r["had"]:
            print("  Nothing before that reads as a decision.")
    for r in got["left"]:
        print(f"{r['who']} isn't on the {_count(r['since'], 'message')} after {_when(r['after'], True)}: dropped, or left off by one reply.")
    if tr.undated(msgs):
        print(tr.undated(msgs))
    if any(r["missed"] for r in got["joined"]):
        print("It goes by the words, and can't see a call, a blind copy, or a message that isn't in the file.")
    return 0


# ------------------------------------------------------------------ the last exchange before a long break (63)
OWED = re.compile(r"(?i)\b(?:I'll|I will|we'll|we will|I'm going to|let me)\s+(?:\w+\s+){0,2}?(?:send|share|forward|attach|get you|mail|e-?mail|upload|write up|draft)\b|\b(?:please|can you|could you|would you|will you)\s+(?:\w+\s+){0,2}?(?:send|share|forward|attach|upload)\b")
DOC = re.compile(r"(?i)\b(?:documents?|docs?|files?|reports?|drafts?|quotes?|proposals?|contracts?|agreements?|forms?|invoices?|slides?|decks?|spreadsheets?|sheets?|lists?|minutes|notes|plans?|letters?|copy|copies|budgets?|schedules?|diagrams?|"
                 r"manuscripts?|chapters?|photos?|receipts?|agendas?|policy|policies|bylaws|statements?|designs?|specs?|numbers|figures|details|outline|summary|pdf)\b")
GAVE = re.compile(r"(?i)\b(?:attached|attaching|enclosed|here(?:'s| is| are)|I(?:'ve| have)? (?:just )?(?:sent|shared|uploaded|forwarded)|sent (?:it|them|the|you))\b")


def _asked(m):
    import kit_unanswered
    return [" ".join(a["text"].split()) for a in kit_unanswered.asks("\n\n".join(m["own"]))]


def woke(msgs, days=30):
    """{"before", "after": the messages on each side of the last break of DAYS or more, "gap": days, "asked": (message, [questions]) or None,
    "owed": [(message, sentence, who: "them", "you" or "")]}, or None when the thread has no such break."""
    breaks = [i for i in range(1, len(msgs)) if msgs[i]["when"] and msgs[i - 1]["when"] and (msgs[i]["when"] - msgs[i - 1]["when"]).days >= days]
    if not breaks:
        return None
    i = breaks[-1]
    before, after, mine = msgs[:i], msgs[i:], tc.me()
    asked = next(((m, _asked(m)) for m in reversed(before) if _asked(m)), None)
    owed = []
    for n, m in enumerate(before):
        for p in m["own"]:
            for s in tr.sentences(p):
                doc = DOC.search(s)
                if not doc or not OWED.search(s) or re.search(r"(?i)\b(?:won't|will not|can't|cannot|no need)\b", s):
                    continue
                word = doc.group(0).lower().rstrip("s")
                later = [x for y in msgs[n + 1:] for x in y["own"]] + [x for x in m["own"] if x != p]
                if any(GAVE.search(x) and (word in x.lower() or not DOC.search(x)) for x in later):
                    continue
                asks_you = re.search(r"(?i)\b(?:please|can you|could you|would you|will you)\b", s)
                me = tc.is_me((m["who"], m["addr"]), mine)
                owed.append((m, s, "" if not any(mine) else "you" if me != bool(asks_you) else "them"))
    return {"before": before, "after": after, "gap": (after[0]["when"] - before[-1]["when"]).days, "asked": asked, "owed": owed}


def reply(got):
    """A reply to start from: their words quoted, and a blank wherever the answer is yours to give."""
    mine = tc.me()
    to = next((m for m in reversed(got["after"]) if not tc.is_me((m["who"], m["addr"]), mine)), None)
    if to is None:
        return ""
    out = [f"Hello {tr.name(to).split()[0] if to['who'] else ''}".rstrip() + ",", "", f"Good to hear from you. We last wrote on {_when(got['before'][-1])}, so here is where it stood."]
    if got["asked"]:
        m, qs = got["asked"]
        me = tc.is_me((m["who"], m["addr"]), mine)
        out += ["", "I had asked:" if me else "You had asked:" if (m["addr"], m["who"]) == (to["addr"], to["who"]) else f"{tr.name(m)} had asked:"] + [f"- {q}" for q in qs[-3:]]
        out += [""] + (["Is that still open on your side?"] if me else ["[YOUR ANSWER]"])
    for _m, s, who in got["owed"]:
        out += ["", {"you": f"I still owe you this: \"{s}\" [SEND IT, OR SAY WHEN]", "them": f"I don't think I've had this yet: \"{s}\" Could you send it?"}.get(who, f"Still open, I think: \"{s}\"")]
    return "\n".join(out + ["", "Thank you.", ""])


def cmd_woke(argv):
    days, draft = desk.number(desk.opt(argv, "--days", "30"), "--days", 2, 3650, True), desk.flag(argv, "--draft")
    if len(argv) != 1:
        raise desk.Fail("kit-threads woke FILE|- [--days 30] [--draft] (kitmail's text of the thread)")
    msgs = tr.load(argv[0])
    got = woke(msgs, days)
    if got is None:
        print(f"No break of {_count(days, 'day')} or more in that thread." + (f" {tr.undated(msgs)}" if tr.undated(msgs) else ""))
        return 0
    b, a = got["before"][-1], got["after"][0]
    print(f"Quiet for {_count(got['gap'], 'day')}: {tr.name(b)} wrote on {_when(b)}, then nothing until {tr.name(a)} on {_when(a)}.")
    if got["asked"]:
        m, qs = got["asked"]
        print(f"Last asked, by {tr.name(m)} on {_when(m)}:")
        for q in qs[-3:]:
            print(f"  {kd.clip(q, 200)}")
    else:
        print("Nothing was asked before the break that reads as a question.")
    for m, s, who in got["owed"]:
        print(f"Still owed{' by you' if who == 'you' else ' to you' if who == 'them' else ''}, it seems ({tr.name(m)}, {_when(m)}): {kd.clip(s, 200)}")
    if not got["owed"]:
        print("No document reads as promised or asked for and not sent.")
    text = reply(got)
    if not text:
        print("The last word is yours, so there's no reply to draft.")
    elif draft:
        print("Drafted: " + str(desk.draft("woke-" + kd.slug(tr.name(a)) + "-" + a["when"].date().isoformat(), text)))
    else:
        print("\nA reply to start from (--draft saves it):\n\n" + "\n".join("  " + ln if ln else "" for ln in text.rstrip().splitlines()) + "\n")
    print("Kit sees the words, never an attachment: look for the file in the thread before you ask for it. Nothing is sent.")
    return 0


# ------------------------------------------------------------------ a forwarded chain as a reading copy (69)
def _same(a, b):
    """Whether two copies are of one message: one writer, and a day apart at most (each mail program writes its own clock's time)."""
    if a["addr"] and b["addr"]:
        if a["addr"] != b["addr"]:
            return False
    elif not a["who"] or not b["who"] or tc.norm_name(a["who"]) != tc.norm_name(b["who"]):
        return False
    ka, kb = {tr.key(p) for p in a["own"]}, {tr.key(p) for p in b["own"]}
    if a["when"] and b["when"]:
        return abs((a["when"] - b["when"]).total_seconds()) <= 86400 and (bool(ka & kb) or abs((a["when"] - b["when"]).total_seconds()) < 60)
    return bool(ka & kb)


def copy(msgs):
    """([{"who", "when", "said", "own": [paragraphs], "quoted", "changed": [paragraphs only a later quote of it has]}], how many repeats were folded).
    The message itself is what stands; a quote of it adds only what the message doesn't say."""
    flat, folded, out = [], 0, []
    for m in msgs:
        flat.append(m)
    for m in msgs:
        flat += list(tr.below(m))
    for m in flat:
        if not m["own"]:
            continue
        old = next((x for x in out if _same(x, m)), None)
        if old is None:
            here = {tr.key(p) for x in out for p in x["own"]}
            if m["quoted"] and not (m["who"] or m["addr"]) and all(tr.key(p) in here for p in m["own"]):
                folded += len(m["own"])                          # lines marked > with no name, of something that's here already
                continue
            out.append(dict(m, own=list(m["own"]), changed=[]))
            continue
        have = [tr.key(p) for p in old["own"] + old["changed"]]
        whole = "".join(have)
        for p in m["own"]:
            if tr.key(p) in have or tr.key(p) in whole:
                folded += 1
            else:
                old["changed"].append(p)
    dated = all(m["when"] for m in out)
    if dated:
        out.sort(key=lambda m: m["when"])
    elif not any(m["when"] for m in out) or len(msgs) == 1:
        out.reverse()                                            # one mail with its chain below it: the oldest is the last in it
    return out, folded, dated


def copy_text(rows, folded, dated):
    lines = ["# Reading copy", "", f"{_count(len(rows), 'message')}, the oldest first; {_count(folded, 'repeated paragraph')} folded away. Times are as each mail gave them, whatever its zone.", ""]
    for m in rows:
        lines += [f"## {tr.name(m)}, {_when(m, True) if m['when'] else m['said'] or 'no date'}" + (" (from a quote)" if m["quoted"] else ""), ""]
        for p in m["own"]:
            lines += [p, ""]
        for p in m["changed"]:
            lines += [f"[Only in a later quote of this message, so check who wrote it:] {p}", ""]
    if not dated:
        lines += ["Some of these give no date Kit can read, so the order is the chain's own.", ""]
    return "\n".join(lines)


def cmd_copy(argv):
    write = desk.flag(argv, "--write")
    if len(argv) != 1:
        raise desk.Fail("kit-threads copy FILE|- [--write] (kitmail's text of the message or the thread)")
    rows, folded, dated = copy(tr.load(argv[0]))
    if not rows:
        print("There are no words in that but headers.")
        return 0
    text = copy_text(rows, folded, dated)
    import kit_untrusted                                         # other people's words, whole: marked, on the screen and in the file
    if write:
        text = kit_untrusted.header("a forwarded mail thread", "mail") + "\n" + text
        print("Saved: " + str(desk.draft(f"reading-copy-{kd.today().isoformat()}-{kd.slug(tr.name(rows[0]), 24)}", text)))
    else:
        print(kit_untrusted.for_output(text, "a forwarded mail thread", "mail").rstrip("\n"))
    return 0


# ------------------------------------------------------------------ what you told one person and not the other (60)
OWNER = re.compile(r"\b(?P<a>[A-Z][\w'-]+(?: [A-Z][\w'-]+)?)\s+(?:will (?:own|lead|run|handle|take|do|write|send)|is (?:the owner|leading|running|handling|taking|doing|writing|owning|responsible)|owns|has (?:the lead|it))\b|"
                   r"\b(?:owner is|owned by|assigned to|led by|handled by|goes to|responsible is)\s+(?P<b>[A-Z][\w'-]+(?: [A-Z][\w'-]+)?)")
NOT_OWNER = set("I We You They He She It This That The Who What There Monday Tuesday Wednesday Thursday Friday Saturday Sunday Everyone Someone Nobody Team".split())
WEEKDAY = re.compile(r"(?i)\b(?:(next)\s+)?(today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b")


def said_dates(s, base):
    """The days a sentence names, counted from the day it was sent: "Friday" in a mail of the 3rd is the 5th, whenever it's read."""
    out = []
    for m in kp.DATE.finditer(s):
        d = kp.date_of(m.group(0), base)
        if d and d not in out:
            out.append(d)
    if out:                                                      # "Tuesday, January 12": the date says it
        return out
    for m in WEEKDAY.finditer(s):
        d = kit_day.read(m.group(2).lower(), base)
        if d and not m.group(1) and d not in out:                # "next Friday" is one of two days, so it isn't taken as either
            out.append(d)
    return out


def _owners(s):
    return [n for m in OWNER.finditer(s) for n in [m.group("a") or m.group("b")] if n.split()[0] not in NOT_OWNER]


def _about(s):
    s = WEEKDAY.sub(" ", kp.DATE.sub(" ", s))
    for n in _owners(s):
        s = s.replace(n, " ")
    return kp.words(s) - {"will", "own", "owner", "lead", "handl", "tak", "is", "due", "date", "send", "mov", "day"}


def told(msgs, a="", b="", about=""):
    """[(what they share, (person, message, sentence, value), (the other), "date" or "owner")]: for each pair of people, the newest thing you told
    each about one subject, where the two don't agree. Someone told the first thing and later the second has the second."""
    want, by = kp.words(about), {}
    for m in msgs:
        if not m["when"]:
            continue
        for s in [s for p in m["own"] for s in tr.sentences(p)]:
            if s.endswith("?"):
                continue
            got = [("date", {kd.fmt(d) for d in said_dates(s, m["when"].date())}), ("owner", {n for n in _owners(s)})]
            words = _about(s)
            if want and not want <= words:
                continue
            for kind, v in got:
                for addr in m["to"] if v else ():
                    by.setdefault(addr, []).append({"kind": kind, "v": v, "words": words, "said": s, "m": m, "who": m["people"].get(addr) or addr})

    def fits(addr, name):
        n = tc.norm_name(name)
        return n in (addr, tc.norm_name(by[addr][0]["who"])) or n and n in tc.norm_name(by[addr][0]["who"]).split()

    def one(name):
        hit = [x for x in by if fits(x, name)]
        if len(hit) > 1:
            raise desk.Fail(f"more than one person fits {name!r}: " + ", ".join(sorted(by[x][0]["who"] for x in hit)))
        return hit
    people = sorted(by) if not a else one(a) + one(b)
    if a and len(people) != 2:
        return None

    def alike(x, y):
        both = x["words"] & y["words"]
        return both if x["kind"] == y["kind"] and (len(both) >= 2 and 2 * len(both) >= min(len(x["words"]), len(y["words"])) or want and both) else set()

    def agree(x, y):
        return any(u == v or x["kind"] == "owner" and set(u.split()) & set(v.split()) for u in x["v"] for v in y["v"])      # "Dana" is Dana Poe
    # what each was told last about it: someone told the first day and later the second has the second
    stands = {p: [x for x in by[p] if not any(alike(x, z) and z["m"]["when"] > x["m"]["when"] for z in by[p])] for p in people}
    out, seen = [], set()
    for i, p in enumerate(people):
        for q in people[i + 1:]:
            for x in stands[p]:
                for y in stands[q]:
                    both = alike(x, y)
                    if any(alike(z, y) and agree(z, y) for z in stands[p]) or any(alike(z, x) and agree(z, x) for z in stands[q]):
                        continue                                 # each heard the other's too: two steps of one thing, not two answers
                    if both and not agree(x, y) and (p, q, x["said"], y["said"]) not in seen:
                        seen.add((p, q, x["said"], y["said"]))
                        out.append((sorted(both), x, y, x["kind"]))
    return out


def cmd_told(argv):
    import kit_undo
    kit_undo.none("it only reads")
    path, about = desk.opt(argv, "--sent"), desk.opt(argv, "--about", "")
    usage = 'kit-threads told ["A" "B"] --sent FILE|- [--about "WORDS"] (kitmail sent-dump\'s output)'
    if not path or len(argv) not in (0, 2):
        raise desk.Fail(usage)
    mine = tc.me()
    msgs = [dict(m, to=[a for a in m["people"] if a != m["addr"] and not tc.is_me((m["people"][a], a), mine)]) for m in tr.load(path)]
    if any(mine):
        msgs = [m for m in msgs if tc.is_me((m["who"], m["addr"]), mine)]
        if not msgs:
            raise desk.Fail("none of the messages in that are from you (KITMAIL_ME or OWNER_NAME says who you are)")
    a, b = argv or ("", "")
    got = told(msgs, a, b, about)
    if got is None:
        print(f"Your sent mail in that file doesn't give both {a} and {b} a date or an owner, so there's nothing to set side by side.")
        return 0
    if not got:
        print("Nobody was told a different date or owner for the same thing, in the mail in that file.")
        return 0
    for both, x, y, kind in got:
        print(f"Two {kind}s for one thing ({', '.join(both[:4])}):")
        for r in (x, y):
            print(f"  {r['who']}, {_when(r['m'])}: {' and '.join(sorted(r['v']))}. \"{kd.clip(r['said'], 180)}\"")
    print("Matched by their words, so read both before you write to anyone. A call, a text, or mail that isn't in the file isn't seen.")
    return 1
