"""kit_choices: loose options turned into named choices to reply to, and a tally that never takes silence for a yes (1.10.2).

  kit-awaiting choices ask "QUESTION" --option "WORDS" --option "WORDS"... --to "Ana; Ben" [--by DAY]
  kit-awaiting choices ask "QUESTION" --from "Tuesday at 3, Wednesday morning, or skip it" --to "Ana; Ben" [--by DAY]
        each option gets a letter, and the message to send is drafted in briefs/drafts/. --from cuts loose words apart at their bullets,
        semicolons, commas, and "or": look at what it made of them
  kit-awaiting choices tally N FILE|-        the replies, from kitmail's text or a pasted chat, read for who chose what
  kit-awaiting choices said N "ANA" A|none   a reply you heard yourself; it stands over one that was read. none takes it back
  kit-awaiting choices [show N]              each question still open: the count, whose reply isn't clear, and who hasn't replied
  kit-awaiting choices drop N

  loose(text)               the options in loose words
  pick(text, options)       (the letter, "") for one clear choice, or ("", why it isn't clear)

Kept in threads/choices.json, for you alone. Nothing is sent: you send the message. Standard library only.
"""
import datetime as dt
import pathlib
import re
import sys

import kit_daily as kd
import kit_desk as desk

PROG, DATA = "kit-awaiting", "threads/choices.json"
LETTERS = "ABCDEFGH"
UNSURE = re.compile(r"(?i)\?|\b(?:not|no|never|none|neither|nor|except|but|unless|if|maybe|perhaps|either|any|anything|both|depends|might|can't|cannot|won't|don't|doesn't|isn't|wouldn't|rather|instead|probably|whatever|out|bad|wrong|against|conflicts?|busy|skip|before|until|first choice|second choice|prefer(?:ably)? .* (?:over|to|than))\b")


def loose(text):
    lines = [re.sub(r"^\s*(?:[-*\u2022]|\d+[.)]|[A-Ha-h][.)])\s+", "", ln).strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        got = lines
    elif ";" in text:
        got = text.split(";")
    else:
        got = re.split(r"\s*,?\s+or\s+", text)
        if len(got) > 1:
            got = [p for part in got[:-1] for p in part.split(",")] + got[-1:]       # commas before the last "or" part the options too
    clean = [re.sub(r"(?i)^(?:or|either|maybe|we could|we can|how about|what about)\s+", "", " ".join(x.split())).strip(" ,;.?") for x in got]
    return [x for x in clean if x]


def _flat(text):
    return " ".join(re.findall(r"[\w:]+", text.lower()))


def pick(text, options):
    """A letter standing for a choice: alone, after "option" or "choice", or before words that settle it. "A" that begins a sentence
    ("A good idea") is only a word."""
    own = " ".join(text.split())
    if not own:
        return "", "it has no words of its own"
    last = LETTERS[len(options) - 1]
    found = set()
    for m in re.finditer(rf"(?i:\b(?:option|choice|letter|answer|vote(?: is| for)?|pick|choose|go with|going with)\s*:?\s*)\(?([A-{last}a-{last.lower()}])\)?(?![\w'])", own):
        found.add(m.group(1).upper())
    for m in re.finditer(rf"(?<![\w'.])\(?([A-{last}])\)?(?=\s*(?:$|[^\w\s'\u2019&-]|(?:is|works|please|for me|sounds|suits|it is|thanks|thank you|and|or)\b))", own):
        found.add(m.group(1))
    if re.match(rf"(?i)^\(?[a-{last.lower()}]\)?[.!]*$", own):
        found.add(own.strip("().! ").upper())
    for m in re.finditer(rf"(?i)(?<![\w'])([a-{last.lower()}])\s*(?:,|/|&|\+|,?\s*\b(?:or|and|then)\b)\s*([a-{last.lower()}])(?![\w'])", own):       # "a or b", however it's written
        found |= {m.group(1).upper(), m.group(2).upper()}
    words = f" {_flat(own)} "
    named = {LETTERS[i] for i, o in enumerate(options) if _flat(o) and f" {_flat(o)} " in words}
    whole = {n for n in named if not any(m != n and f" {_flat(options[LETTERS.index(n)])} " in f" {_flat(options[LETTERS.index(m)])} " for m in named)}       # "Tuesday" inside "Tuesday at 3"
    found |= whole
    if not found:
        return "", "it names none of the choices"
    if len(found) > 1:
        return "", "it names " + " and ".join(sorted(found))
    letter = found.pop()
    rest = re.sub(re.escape(options[LETTERS.index(letter)]), " ", own, flags=re.I)
    if UNSURE.search(rest):
        return "", f"it names {letter}, with a condition, a question, or a no beside it"
    return letter, ""


def _who(name, addr, people):
    """The one person asked that this is from, or ""."""
    n, box = _flat(name), _flat(re.sub(r"[._-]", " ", (addr or "").partition("@")[0]))
    for test in (lambda p: _flat(p) == n or (addr or "").lower() == p.lower(), lambda p: bool(n) and (set(_flat(p).split()) <= set(n.split()) or set(n.split()) <= set(_flat(p).split())),
                 lambda p: not n and _flat(p) == box):
        hits = [p for p in people if test(p)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            return ""
    return ""


def _messages(path):
    """[(name, address, day and time or None, own words, subject)] from kitmail's text or a pasted chat."""
    try:
        raw = sys.stdin.read() if path == "-" else pathlib.Path(path).expanduser().read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        raise desk.Fail(f"can't read {path}: {e.strerror}")
    import kit_threadread as tr
    if re.search(r"(?m)^From:\s", raw):
        chunks = [c for c in re.split(r"(?m)^=== message.*$", raw) if c.strip()]
        out = []
        for c in chunks:
            subject = re.search(r"(?im)^Subject:\s*(.*)$", c)
            for m in tr.read(c):
                out.append((m["who"], m["addr"], m["when"], "\n".join(m["own"]), subject.group(1).strip() if subject else ""))
        return out
    import kit_commitments
    got = kit_commitments.parse_chat(raw)
    if not got:
        raise desk.Fail("no replies in that: Kit reads messages as kitmail prints them (with their From: lines), or a pasted chat (Name: words)")
    return [(m["name"], "", None, kd.own_text(m["text"]), "") for m in got]


def _load(write=False):
    return desk.load(desk.kit() / DATA, PROG, {"rows": []}, write)


def _save(d):
    p = desk.kit() / DATA
    if not (p.parent / ".gitignore").exists():
        desk.write_private(p.parent / ".gitignore", "*\n")
    desk.save(p, d, PROG)


def _signed(text):
    """Without a name signed under it, so "Ben" under "B" isn't read as more of the reply."""
    return re.sub(r"(?is)\n\s*(?:thanks|thank you|best|regards|cheers|sent from my)\b.*$", "", text.strip())


def tally(r):
    """({letter: [names]}, [(name, why)] not clear, [names] with no reply)."""
    by, unclear, none = {LETTERS[i]: [] for i in range(len(r["options"]))}, [], []
    for p in r["to"]:
        got = r["replies"].get(p)
        if not got:
            none.append(p)
        elif got.get("pick") in by:
            by[got["pick"]].append(p)
        else:
            unclear.append((p, got))
    return by, unclear, none


def show(r):
    by, unclear, none = tally(r)
    late = r["by"] and r["by"] < kd.today().isoformat()
    print(f"{r['id']}. {r['question']} (asked {kd.fmt(dt.date.fromisoformat(r['asked']))}" + (f", by {kd.fmt(dt.date.fromisoformat(r['by']))}" + (", now past" if late else "") if r["by"] else "") + ")")
    for i, o in enumerate(r["options"]):
        names = by[LETTERS[i]]
        print(f"  {LETTERS[i]}. {o}: {len(names)}" + (f" ({'; '.join(names)})" if names else ""))
    for p, got in unclear:
        print(f"  Not clear, so not counted: {p}: {got['why']}." + (f" \"{kd.clip(got['said'], 90)}\"" if got.get("said") else ""))
    if none:
        print(f"  No reply, which isn't a yes: {'; '.join(none)}")
    top = max(len(v) for v in by.values())
    lead = [k for k, v in by.items() if len(v) == top]
    open_ = len(none) + len(unclear)
    if not top:
        print("  Nobody has clearly chosen yet.")
    elif len(lead) > 1:
        print(f"  Tied so far: {' and '.join(lead)}, with {top} each of {len(r['to'])} asked.")
    else:
        next_ = max([len(v) for k, v in by.items() if k != lead[0]])
        print(f"  {lead[0]} has the most, {top} of {len(r['to'])} asked" + (f"; the {open_} still open could change that." if open_ >= top - next_ and open_ else "; nobody is still open." if not open_ else f"; the {open_} still open can't pass it."))


def cmd_ask(argv):
    usage = 'kit-awaiting choices ask "QUESTION" --option "WORDS" --option "WORDS"... | --from "LOOSE WORDS" --to "Ana; Ben" [--by DAY]'
    options, words, to, by = desk.many(argv, "--option"), desk.opt(argv, "--from"), desk.opt(argv, "--to"), desk.opt(argv, "--by")
    if len(argv) != 1 or argv[0].startswith("--") or not to or bool(options) == bool(words):
        raise desk.Fail(usage)
    options = [" ".join(o.split())[:160] for o in (loose(words) if words else options) if o.strip()]
    if not 2 <= len(options) <= len(LETTERS):
        raise desk.Fail((f"that reads as {desk.plural(len(options), 'option')}" + (f" ({options[0]})" if options else "") + ": " if words else "") + f"it takes two to {len(LETTERS)} options; give each with --option \"WORDS\"")
    if len({_flat(o) for o in options}) < len(options):
        raise desk.Fail("two of the options say the same thing, so a reply couldn't be told apart")
    people = list(dict.fromkeys(" ".join(p.split())[:80] for p in to.split(";") if p.strip()))
    if len(people) == 1 and "," in people[0]:
        raise desk.Fail('--to is their names with semicolons between them: "Ana; Ben"')
    day, question = desk.day_of(by).isoformat() if by else "", " ".join(argv[0].split())[:200]
    desk.no_secret(question, *options)
    text = f"Subject: {question}\n\n{question}\n\n" + "\n".join(f"{LETTERS[i]}. {o}" for i, o in enumerate(options)) + f"\n\nPlease reply with one letter{' by ' + kd.fmt(dt.date.fromisoformat(day)) if day else ''}. If none of them works, say so. I won't take no reply as a yes.\n"
    d = _load(True)
    r = {"id": desk.new_id(d), "question": question, "options": options, "to": people, "asked": kd.today().isoformat(), "by": day, "replies": {}}
    d["rows"].append(r)
    _save(d)
    where = desk.draft(f"choices-{r['id']}-{kd.slug(question, 30)}", text)
    print(text.rstrip())
    print(f"\nKept as {r['id']}, for {'; '.join(people)}. The draft is in {where.as_posix()}; you send it. When they answer: kit-awaiting choices tally {r['id']} FILE")
    return 0


def _find(d, key):
    return desk.find(d["rows"], key, "question", "question")


def cmd_tally(argv):
    if len(argv) != 2 or argv[0].startswith("--"):
        raise desk.Fail("kit-awaiting choices tally N FILE|-")
    d = _load(True)
    r, msgs = _find(d, argv[0]), _messages(argv[1])
    notes, got, older = [], {}, 0
    asked = set(kd.words(r["question"]))
    for name, addr, when, text, subject in msgs:
        who = _who(name, addr, r["to"])
        label = name or addr or "someone it doesn't name"
        if not who:
            if pick(_signed(text), r["options"])[0]:
                notes.append(f"{label} chose too, and isn't one of the people you asked (or fits more than one): not counted")
            continue
        if when and when.date().isoformat() < r["asked"]:
            older += 1
            continue
        letter, why = pick(_signed(text), r["options"])
        if letter and kd.norm_subject(subject) and not asked & set(kd.words(subject)):
            letter, why = "", f"it reads as {letter}, under another subject ({kd.clip(subject, 50)})"
        got.setdefault(who, []).append((when, letter, why, " ".join(_signed(text).split())[:160]))
    for who, all_ in got.items():
        if (r["replies"].get(who) or {}).get("hand"):
            notes.append(f"{who}: you gave their answer yourself, so the message wasn't used")
            continue
        picks = [x for x in all_ if x[1]]
        last = max(all_, key=lambda x: x[0]) if all(x[0] for x in all_) else all_[-1]
        when, letter, why, said = last
        if not letter and picks and why == "it names none of the choices":       # "B", and then "Thanks!"
            when, letter, why, said = max(picks, key=lambda x: x[0]) if all(x[0] for x in picks) else picks[-1]
        if len({x[1] for x in picks}) > 1 and letter:
            if all(x[0] for x in all_):
                notes.append(f"{who} changed their answer: the last one counts")
            else:
                letter, why = "", "they gave more than one answer, and nothing says which came last"
        old = (r["replies"].get(who) or {}).get("pick")
        if old and not letter and why == "it names none of the choices":
            continue                                            # a later "thanks" doesn't take a clear answer away
        r["replies"][who] = {"pick": letter, "why": why, "said": said, "on": when.date().isoformat() if when else ""}
    _save(d)
    show(r)
    if older:
        notes.append(f"{desk.plural(older, 'message')} from before you asked: not read as a reply")
    for n in notes:
        print(f"  {n}.")
    if not got:
        print("  Nobody you asked is in that file, so nothing changed.")
    return 0


def cmd_said(argv):
    if len(argv) != 3:
        raise desk.Fail('kit-awaiting choices said N "ANA" A|none')
    d = _load(True)
    r, letter = _find(d, argv[0]), argv[2].strip().upper()
    who = _who(argv[1], "", r["to"])
    if not who:
        raise desk.Fail(f"{argv[1]} isn't one of the people asked, or fits more than one: {'; '.join(r['to'])}")
    if letter == "NONE":
        r["replies"].pop(who, None)
    elif len(letter) == 1 and letter in LETTERS[:len(r["options"])]:
        r["replies"][who] = {"pick": letter, "why": "", "said": "", "on": kd.today().isoformat(), "hand": True}
    else:
        raise desk.Fail(f"the choices are {', '.join(LETTERS[:len(r['options'])])}, or none")
    _save(d)
    show(r)
    return 0


def cmd_choices(argv):
    sub, rest = (argv[0], argv[1:]) if argv else ("", [])
    if sub in ("ask", "tally", "said"):
        return {"ask": cmd_ask, "tally": cmd_tally, "said": cmd_said}[sub](rest)
    if sub == "drop" and len(rest) == 1:
        d = _load(True)
        r = _find(d, rest[0])
        desk.drop(d, r)
        _save(d)
        print(f"Dropped: {r['question']}")
        return 0
    if sub and (sub != "show" or len(rest) != 1):
        raise desk.Fail("kit-awaiting choices [show N] | choices ask ... | choices tally N FILE | choices said N NAME LETTER | choices drop N")
    rows = _load()["rows"]
    if sub:
        rows = [_find({"rows": rows}, rest[0])]
    for r in rows:
        show(r)
    if not rows:
        print('No question is out for a choice. kit-awaiting choices ask "QUESTION" --option "WORDS" --option "WORDS" --to "Ana; Ben" drafts one.')
    return 0
