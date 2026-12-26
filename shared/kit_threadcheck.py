"""kit_threadcheck: before a reply draft opens, a look at it against its thread (1.8.40).

kitmail draft runs it through kit_cooloff's gate, with the draft's own arguments: --to, --cc, --from, --subject, the
body (--body or --body-file), and Kit's --thread FILE (the thread as kitmail read or sent-dump prints it). It says:

  - who was on the thread's last message and isn't on the draft (left off), and who's on the draft and wasn't on the
    thread at all (added), leaving you out: your addresses and names in KITMAIL_ME, OWNER_NAME, and the draft's --from;
  - a question in the last message from someone else that the draft may not answer (one whose words the draft
    doesn't use);
  - an attachment the draft promises ("attached", "please find", "enclosed"): a Kit draft never carries one, so it's
    yours to add in the mail app before you send;
  - a weekday that doesn't fit its date ("Tuesday the 14th" when the 14th is a Monday), and a date the draft looks ahead
    to that has already passed (1.9.7, kit_saiddates). In your own words only, never the quoted thread.

crossed() (1.8.46) is for a reply you were writing when another message landed: what the new one answers, and which of
your paragraphs it may have put out of date (kit-cooloff crossed).

It never stops a draft: kitmail prints what it found and the draft opens as usual. Without --thread, only the
attachment is checked. THREADCHECK="off" in Kit's config turns it off. Text only; nothing is sent or stored.
"""
import datetime as dt
import os
import pathlib
import re
import kit_logs

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
CONFIG = KIT / ".install/shared/morning/config"
ADDR = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ATTACH = re.compile(r"(?i)\b(?:attached|attaching|the attachment|please find (?:the |my )?attach\w*|"
                    r"see (?:the )?attach\w*|enclosed)\b")
STOP = set("""the a an and or of to in on for with by from at as is are be it its this that these those than then
into over under not no all any each per via must should would could will can may also same both one two their our
your they them you we us me my i he she his her what when where which who why how does did do done have has had
been being was were there here just only still more less some such about please thanks thank let know""".split())
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def setting(key, default=""):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(CONFIG, key, default)


def own_words(text):
    """A message's own words: lines quoted with > and everything from "On ... wrote:" or an Outlook header block on
    are older messages."""
    out = []
    for ln in (text or "").splitlines():
        if re.match(r"^\s*>", ln):
            continue
        header = re.match(r"^\s*From:\s.+", ln) and out and not out[-1].strip()
        if re.match(r"^\s*On .{4,120} wrote:\s*$", ln) or re.match(r"^\s*-{2,}\s*Original Message\s*-{2,}", ln, re.I) \
                or header:
            break
        out.append(ln)
    return "\n".join(out)


def people(value):
    """[(name, address)] in a header value: "Doe, Jane <jane@example.com>, pat@example.com"."""
    out, last = [], 0
    for m in ADDR.finditer(value or ""):
        before = value[last:m.start()]
        name = re.sub(r"[<>\"']", "", before).strip(" ,;\t")
        out.append((name, m.group(0).lower()))
        last = m.end()
        if value[last:last + 1] == ">":
            last += 1
    return out


def norm_name(name):
    n = " ".join(re.sub(r"[^\w,' -]", " ", name or "").split())
    if "," in n:                       # "Doe, Jane" is Jane Doe
        last, _, first = n.partition(",")
        n = f"{first.strip()} {last.strip()}"
    return n.lower().strip()


def when(value):
    m = re.search(r"(\d{1,2})-([A-Z][a-z]{2})-(\d{4})(?:\s+(\d{1,2}):(\d{2}))?", value or "")
    if m and m.group(2) in MONTHS:
        try:
            return dt.datetime(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)),
                               int(m.group(4) or 0), int(m.group(5) or 0))
        except ValueError:
            return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2}))?", value or "")
    if m:
        try:
            return dt.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0),
                               int(m.group(5) or 0))
        except ValueError:
            return None
    return None


def messages(thread):
    """[{from, to, cc, date, body}] from kitmail's text: headers, then a dashed line or a blank line, then the body;
    several messages apart by "=== message" lines."""
    out = []
    for chunk in re.split(r"(?m)^=== message.*$", thread or ""):
        if not chunk.strip():
            continue
        head, body, in_body = {}, [], False
        for ln in chunk.splitlines():
            if in_body:
                body.append(ln)
                continue
            m = re.match(r"^(From|To|Cc|Date|Subject):\s*(.*)$", ln, re.I)
            if m:
                head[m.group(1).lower()] = m.group(2)
            elif re.match(r"^-{5,}\s*$", ln) or (not ln.strip() and head):
                in_body = True
        if head:
            out.append({"from": people(head.get("from", "")), "to": people(head.get("to", "")),
                        "cc": people(head.get("cc", "")), "date": when(head.get("date", "")), "body": "\n".join(body)})
    return out


def me(draft_from=""):
    """(your addresses, your names): KITMAIL_ME ("jane@example.com; Doe, Jane"), OWNER_NAME, the draft's --from."""
    addrs, names = set(), set()
    for part in setting("KITMAIL_ME").split(";"):
        part = part.strip()
        if not part:
            continue
        found = ADDR.findall(part)
        if found:
            addrs |= {a.lower() for a in found}
        else:
            names.add(norm_name(part))
    for n in (setting("OWNER_NAME"), setting("OWNER_FULL_NAME")):
        if n:
            names.add(norm_name(n))
    addrs |= {a.lower() for a in ADDR.findall(draft_from or "")}
    return addrs, {n for n in names if n}


def is_me(person, mine):
    name, addr = person
    addrs, names = mine
    if addr in addrs:
        return True
    n = norm_name(name)
    return bool(n) and any(n == x or (len(x.split()) == 1 and x in n.split()) for x in names)


def label(person):
    name, addr = person
    return f"{name} <{addr}>" if name else addr


def significant(text):
    return {w[:6] for w in re.findall(r"[a-z0-9][a-z0-9'-]+", (text or "").lower()) if len(w) >= 4 and w not in STOP}


def check(d):
    """[note] for a draft (kit_cooloff.parse_args's dict): who's left off or added, a question it may not answer, and
    an attachment it promises."""
    notes = []
    body = own_words(d.get("body", ""))
    if ATTACH.search(body):
        notes.append("it says something is attached, but a Kit draft carries no attachment: add it in the mail app "
                     "before you send")
    try:                                      # a weekday that doesn't fit its date, or a date that has passed (1.9.7)
        import kit_day
        import kit_saiddates
        notes += kit_saiddates.notes((d.get("subject") or "") + "\n" + body, kit_day.today())
    except Exception:  # noqa: BLE001 - a look at the dates never stops the other checks
        kit_logs.note()
    msgs = messages(d.get("thread", ""))
    if not msgs:
        return notes
    mine = me(d.get("from", ""))
    draft_people = [p for v in d.get("to", []) + d.get("cc", []) for p in people(v)]
    on_draft = {a for _n, a in draft_people}
    dated = [m for m in msgs if m["date"]]
    last = max(dated, key=lambda m: m["date"]) if len(dated) == len(msgs) else msgs[-1]
    everyone = {a for m in msgs for p in m["from"] + m["to"] + m["cc"] for a in [p[1]]}
    seen, left = set(), []
    for p in last["from"] + last["to"] + last["cc"]:
        if p[1] in seen or p[1] in on_draft or is_me(p, mine):
            continue
        seen.add(p[1])
        left.append(p)
    if left:
        notes.append("left off: " + ", ".join(label(p) for p in left[:5]) + (" and more" if len(left) > 5 else "")
                     + " " + ("was" if len(left) == 1 else "were") + " on the thread's last message and "
                     + ("isn't" if len(left) == 1 else "aren't") + " on the draft")
    added = [p for p in draft_people if p[1] not in everyone and not is_me(p, mine)]
    if added:
        notes.append("added: " + ", ".join(label(p) for p in added[:5]) + " " + ("wasn't" if len(added) == 1 else
                                                                                 "weren't") + " on the thread before")
    if last["from"] and not any(is_me(p, mine) for p in last["from"]):
        have = significant(body)
        asked = []
        for q in re.findall(r"[^.!?\n]*\?", own_words(last["body"])):
            q = " ".join(q.split())
            words = significant(q)
            if len(q.split()) < 4 or len(words) < 2:
                continue
            if len(words & have) * 3 < len(words):
                asked.append(q)
        if asked:
            notes.append(("a question in the thread may be unanswered: " if len(asked) == 1 else
                          f"{len(asked)} questions in the thread may be unanswered: ")
                         + "; ".join(f"\u201c{q[:120]}\u201d" for q in asked[:3]))
    return notes


SETTLED = re.compile(r"(?i)\b(?:no longer|already|resolved|sorted(?: out)?|cancel+ed|never ?mind|disregard|ignore my|"
                     r"moved to|now (?:on|at|due|planned)|instead|has been|have been|is done|completed|approved|declined|"
                     r"withdrawn|postponed|rescheduled|update[d:])\b")
FIGURE = re.compile(r"\b\d[\d,.:/%-]*\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|"
                    r"sep|oct|nov|dec)[a-z]*\b", re.I)


def crossed(draft, thread, since):
    """What arrived on the thread after SINCE, from anyone but you, against a reply you were writing (1.8.46):
    {"new": how many messages, "answered": [(your question, their words)], "outdated": [(paragraph number, how it
    starts, their words, why)]}. By the words they share: for you to read again, not a verdict."""
    mine = me()
    fresh = [m for m in messages(thread) if m["date"] and m["date"] > since
             and not (m["from"] and all(is_me(p, mine) for p in m["from"]))]
    body = own_words(draft)
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", body) if p.strip()]
    said = []
    for m in fresh:
        for s in re.split(r"(?<=[.!?])\s+|\n\s*\n", own_words(m["body"])):
            s = " ".join(s.split())
            if len(s.split()) >= 3 and not s.endswith("?"):
                said.append(s)
    answered, outdated, asked = [], [], set()
    for p in paras:
        for q in re.findall(r"[^.!?]*\?", p):
            q = q.strip()
            words = significant(q)
            best = max(((len(words & significant(s)), s) for s in said), default=(0, ""))
            if len(words) >= 2 and best[0] * 2 >= len(words) and best[0] >= 2:
                answered.append((q, best[1]))
                asked.add(q)
    for n, p in enumerate(paras, 1):
        words = significant(re.sub(r"[^.!?]*\?", "", p))
        for s in said:
            both = words & significant(s)
            if len(both) < 2 or len(both) * 4 < min(len(words), len(significant(s))):
                continue
            theirs, yours = ({x.lower() for x in FIGURE.findall(t)} for t in (s, p))
            why = ("it gives another date or figure" if theirs - yours and yours - theirs else
                   "it says something changed" if SETTLED.search(s) and not SETTLED.search(p) else "")
            if why:
                outdated.append((n, " ".join(p.split()[:9]), s, why))
                break
    return {"new": len(fresh), "answered": answered, "outdated": outdated}


def last_mine(thread):
    """When you last wrote on the thread, or None."""
    mine = me()
    dates = [m["date"] for m in messages(thread) if m["date"] and any(is_me(p, mine) for p in m["from"])]
    return max(dates, default=None)


def report(d, out):
    """Prints the notes for a draft (nothing when there are none, or with THREADCHECK off). Never raises."""
    try:
        if setting("THREADCHECK", "on").lower() == "off":
            return []
        notes = check(d)
    except Exception:  # noqa: BLE001 - a check that fails never stops the draft
        kit_logs.note()
        return []
    if notes:
        print("kitmail: before you send this draft, check:", file=out)
        for n in notes:
            print(f"  - {n}", file=out)
    return notes
