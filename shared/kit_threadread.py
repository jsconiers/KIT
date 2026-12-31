"""kit_threadread: a mail thread read once, for every command that looks at how it went (1.10.0): who wrote what, when, and what each message
carried below it from before.

  load(path)              a thread from a file, or "-" for standard input: [{"who", "addr", "when", "said", "people", "own", "under", "quoted"}],
                          oldest first when every message has its day. OWN is the paragraphs that person wrote there, UNDER the messages
                          quoted below, PEOPLE {address: name} for everyone on it. Fail when it holds no message with a From: line
  parts(body)             (own paragraphs, [quoted messages]) of one message's text: "On ... wrote:", an Outlook header block, "Original
                          Message", "Forwarded message", and lines marked with >, each as deep as it goes. Words written under a > quote
                          are the writer's own
  day_said(text)          the day and time a header gives, or None when it can't be told
  key(paragraph)          its letters and numbers only, so one that was wrapped again is still the same paragraph
  name(message)           the name to show, or the address
  decided(paragraph)      the sentences that say something was settled; a question, a condition ("once approved"), and a "not yet" don't
  sentences(paragraph)    its sentences

kit_threadcheck still answers who's you and what a draft leaves out; this stands on its messages. It goes by the words and the headers as
they're written, reads what it's given, and keeps nothing. Standard library only.
"""
import datetime as dt
import pathlib
import re
import sys

import kit_threadcheck as tc
from kit_desk import Fail

MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
WROTE = re.compile(r"^\s*On\s(.{4,200}?)\swrote:\s*$", re.S)
RULE = re.compile(r"(?i)^\s*(?:-{2,}\s*(?:original message|forwarded message|forwarded by.*?)\s*-{2,}|begin forwarded message:|_{8,})\s*$")
FIELD = re.compile(r"(?i)^\s*\*?(from|sent|date|to|cc|subject)\s*:\*?\s*(.*)$")
DECIDED = re.compile(r"(?i)\b(?:(?:we|i|they|the \w+|it)(?:'ve| have| has|'s| was| is| were)?\s+(?:decided|agreed|approved|settled on|signed off|chose|chosen|picked|rejected|declined)|(?:is|are|was|were|has been|have been|been)\s+(?:approved|decided|agreed|"
                     r"rejected|settled|signed off|cancel+ed|confirmed)|(?:we'll|we will|let's|we're) (?:go|going) (?:ahead )?with|the decision is|decision:|decided:|agreed:|approved:|we (?:won't|will not) (?:be )?(?:renew|us|buy|fund|extend|mov|proceed|go|hir|build|support|chang)\w*)")
NOT_YET = re.compile(r"(?i)\b(?:if|once|when|until|unless|before|after|whether|pending|should|could|would|might|may|not (?:yet )?(?:been )?(?:decided|agreed|approved|settled|confirmed)|(?:hasn't|haven't|isn't|aren't|wasn't) (?:been )?(?:decided|agreed|approved|settled|confirmed)|"
                     r"to be (?:decided|agreed|approved|confirmed)|nothing (?:is|was|has been))\b")


def key(text):
    return "".join(re.findall(r"\w+", (text or "").lower()))


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join((text or "").split())) if s.strip()]


def decided(text):
    return [s for s in sentences(text) if not s.endswith("?") and DECIDED.search(s) and not NOT_YET.search(s)]


def day_said(text):
    s = " ".join((text or "").replace("\u202f", " ").replace("\u00a0", " ").split())
    got = tc.when(s)
    if got:
        return got
    t = re.search(r"(?i)\b(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap])?\.?m?\b", s)
    m = re.search(r"(?i)\b([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", s)
    d = re.search(r"(?i)\b(\d{1,2})\s+([a-z]{3})[a-z]*\.?,?\s+(\d{4})\b", s)
    n = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", s)
    if m and m.group(1).lower() in MON:
        y, mo, day = int(m.group(3)), MON.index(m.group(1).lower()) + 1, int(m.group(2))
    elif d and d.group(2).lower() in MON:
        y, mo, day = int(d.group(3)), MON.index(d.group(2).lower()) + 1, int(d.group(1))
    elif n:                                                      # month first, as every date typed to Kit is read
        y, mo, day = int(n.group(3)) + (2000 if len(n.group(3)) == 2 else 0), int(n.group(1)), int(n.group(2))
    else:
        return None
    h = int(t.group(1)) if t else 0
    if t and t.group(3):
        h = h % 12 + (12 if t.group(3).lower() == "p" else 0)
    try:
        return dt.datetime(y, mo, day, h, int(t.group(2)) if t else 0)
    except ValueError:
        return None


def _who(text):
    """(name, address) in "Dana Poe <dana@example.com>", "Poe, Dana", or a bare address."""
    got = tc.people(text or "")
    if got:
        return got[0][0].strip(" ,;[]"), got[0][1]
    return re.sub(r"[<>\"\[\]]", " ", text or "").strip(" ,;"), ""


def _wrote(line):
    """What "On Tue, Dec 1, 2026 at 3:04 PM Dana Poe <dana@example.com> wrote:" says: (name, address, when, the words)."""
    m = WROTE.match(line)
    if not m:
        return None
    said = " ".join(m.group(1).split())
    end = max([x.end() for x in re.finditer(r"(?i)\b\d{1,2}:\d{2}(?::\d{2})?[\s\u202f]*(?:[ap]\.?m\.?)?(?:\s+(?:UTC|GMT|[ECMP][SD]?T|CES?T|BST|[+-]\d{4})(?=[\s,]))?|\b(?:19|20)\d{2}\b", said)] or [0])
    name, addr = _who(said[end:].lstrip(" ,"))
    return name, addr, day_said(said), said


def _paras(lines):
    out, cur = [], []
    for ln in list(lines) + [""]:
        bullet = re.match(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+\S", ln)
        if cur and (not ln.strip() or bullet):
            out.append("\n".join(cur))
            cur = []
        if ln.strip():
            cur.append(ln.strip())
    return out


def _header(lines, i):
    """(fields, the line after them) for a header block that starts at line I with From:, or None. It needs a second field."""
    m = FIELD.match(lines[i])
    if not m or m.group(1).lower() != "from":
        return None
    got, last, j = {}, "", i
    while j < len(lines) and lines[j].strip():
        m = FIELD.match(lines[j])
        if m:
            last = m.group(1).lower()
            got[last] = m.group(2).strip()
        elif last in ("to", "cc") and (lines[j][:1].isspace() or got[last].endswith((",", ";"))):
            got[last] += " " + lines[j].strip()                  # a long list of people, carried on to the next line
        else:
            break
        j += 1
    return (got, j) if len(got) > 1 else None


def parts(body, depth=0):
    lines, own, under, i = (body or "").splitlines(), [], [], 0
    while i < len(lines) and depth < 40:
        ln = lines[i]
        if RULE.match(ln):
            i += 1
            continue
        head = _header(lines, i)
        if head:
            f, j = head
            name, addr = _who(f["from"])
            people = {a: n for v in (f["from"], f.get("to", ""), f.get("cc", "")) for n, a in tc.people(v)}
            when = f.get("sent") or f.get("date") or ""
            own2, under2 = parts("\n".join(lines[j:]), depth + 1)
            under.append({"who": name, "addr": addr, "when": day_said(when), "said": when, "people": people, "own": own2, "under": under2, "quoted": True})
            break                                                # a header block's message runs to the end
        said, step = None, 1
        if re.match(r"^\s*On\s", ln):
            for step in (1, 2, 3):                               # a long line is broken in two or three
                said = _wrote(" ".join(x.strip() for x in lines[i:i + step]))
                if said or not ln.strip():
                    break
        if said or re.match(r"^\s*>", ln):
            j = i + (step if said else 0)
            while said and j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^\s*>", lines[j]):
                k = j
                while k < len(lines) and (re.match(r"^\s*>", lines[k]) or not lines[k].strip() and any(re.match(r"^\s*>", x) for x in lines[k + 1:k + 2])):
                    k += 1
                inner = "\n".join(re.sub(r"^\s*> ?", "", x) for x in lines[j:k])
            else:                                                # not marked, so where the quote ends can't be told: it runs to the end
                k, inner = len(lines), "\n".join(lines[j:])
            own2, under2 = parts(inner, depth + 1)
            name, addr, when, words = said or ("", "", None, "")
            under.append({"who": name, "addr": addr, "when": when, "said": words, "people": {addr: name} if addr else {}, "own": own2, "under": under2, "quoted": True})
            i = k
            own.append("")
            continue
        own.append(ln)
        i += 1
    return _paras(own), under


def read(text):
    out = []
    for m in tc.messages(text):
        if not m["from"]:
            continue
        name_, addr = m["from"][0]
        own, under = parts(m["body"])
        out.append({"who": name_, "addr": addr, "when": m["date"], "said": f"{m['date']:%d-%b-%Y %H:%M}" if m["date"] else "", "people": {a: n for k in ("from", "to", "cc") for n, a in m[k]},
                    "own": own, "under": under, "quoted": False})
    if out and all(m["when"] for m in out):
        out.sort(key=lambda m: m["when"])
    return out


def load(path):
    try:
        text = sys.stdin.read() if path == "-" else pathlib.Path(path).expanduser().read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        raise Fail(f"can't read {path}: {e.strerror}")
    got = read(text)
    if not got:
        raise Fail("no messages in that (the thread as kitmail prints it, with its From: and Date: lines)")
    return got


def name(m):
    return re.sub(r"^(\w[\w'-]*), (\w.*)$", r"\2 \1", m["who"]) if m["who"] else m["addr"] or "someone the quote doesn't name"


def below(m):
    """Every message quoted under M, at any depth."""
    for u in m["under"]:
        yield u
        yield from below(u)


def undated(msgs):
    """A line for whoever reads the order, or ""."""
    n = sum(1 for m in msgs if not m["when"])
    return f"{n} of the messages {'gives' if n == 1 else 'give'} no date Kit can read, so they're in the order the file has them." if n else ""
