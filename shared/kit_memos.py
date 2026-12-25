"""kit_memos: what a voice memo says, turned into things to do (1.8.49).

  embedded(path)          the transcript the phone already put inside the recording (Voice Memos keeps one in the file since
                          iOS 18), or "". Nothing is transcribed again when it's there
  tool()                  (name, command) of a speech program on this computer, for the ones with none, or None
  propose(text, topics)   [{"kind": todo | call | note, "text", "who", "by", "work", "topic", "said"}], one for each thing the
                          memo asks for. The rules are plain words ("remind me to", "call", "for the sermon"); no model guesses
  clean(text)             a transcript with the ums and repeats taken out, for reading

Nothing here leaves the computer. Standard library only.
"""
import json
import os
import re
import shutil
import struct
import kit_day

BOXES = {b"moov", b"trak", b"udta", b"meta", b"mdia", b"minf"}


def _find(f, end, want, depth=0):
    while f.tell() + 8 <= end:
        at = f.tell()
        size, kind = struct.unpack(">I4s", f.read(8))
        body = at + 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            body = at + 16
        elif size == 0:
            size = end - at
        if size < 8 or at + size > end:
            return None
        if kind == want:
            f.seek(body)
            return f.read(min(at + size - body, 40_000_000))
        if kind in BOXES and depth < 8:
            f.seek(body + (4 if kind == b"meta" else 0))
            got = _find(f, at + size, want, depth + 1)
            if got is not None:
                return got
        f.seek(at + size)
    return None


def embedded(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            end = f.tell()
            f.seek(0)
            raw = _find(f, end, b"tsrp")
        if not raw:
            return ""
        d = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1].decode("utf-8", "replace"))
    except (OSError, ValueError, struct.error, UnicodeDecodeError):
        return ""
    s = d.get("attributedString") if isinstance(d, dict) else None
    runs = s.get("runs") if isinstance(s, dict) else s
    return " ".join("".join(x for x in runs if isinstance(x, str)).split()) if isinstance(runs, list) else ""


def tool():
    said = os.environ.get("MEMO_TRANSCRIBE", "")
    if said:
        return "your own command", said
    for name, cmd in (("mlx_whisper", "mlx_whisper {file} --output-dir {out} --output-format txt"),
                      ("whisper", "whisper {file} --model small --output_dir {out} --output_format txt")):
        if shutil.which(name):
            return name, cmd
    return None


FILLER = re.compile(r"(?i)\b(?:um+|uh+|er+m?|you know|i mean|like,)\b,?\s*")
SPLIT = re.compile(r"(?<=[.!?])\s+|\s+(?=(?:and |also,? |then |oh,? |okay,? |ok,? |so,? )?(?:remind me to|i need to|i have to|i(?:'ve| have) got to|"
                   r"don'?t let me forget to|note to self|remember to|make sure (?:i|to)|next,? )\b)", re.I)
LEAD = re.compile(r"(?i)^(?:(?:and|also|then|oh|okay|ok|so|next|please|hey kit|kit|number \w+|first|second|third)[,:]?\s+)*")
DO = re.compile(r"(?i)^(?:remind me (?:to|that i need to)|i (?:really )?(?:need|have|want|ought) to|i(?:'ve| have) got to|i(?:'ve)? gotta|i should|"
                r"i must|don'?t (?:let me )?forget to|(?:a )?note to self[,:]?(?: to)?|remember to|make sure (?:i|to)|let'?s|to-?do[,:]?|"
                r"add (?:to|on) (?:my|the) list[,:]?(?: to)?|we need to|put (?:this )?on my list[,:]?(?: to)?)\s+")
VERBS = set("buy get pick order return drop send mail email write call text pay book schedule check fix finish review draft print ask tell "
            "talk meet bring take cancel renew sign file submit update clean wash order register look find move confirm prepare read reply "
            "follow set order make visit".split())
CALL = re.compile(r"^(?:[Cc]all|[Pp]hone|[Rr]ing|[Gg]ive)\s+((?:[A-Z][\w'-]+)(?:\s+[A-Z][\w'-]+){0,2}|[Mm]y \w+)(?:\s+a (?:call|ring))?(?:\s+back)?\b[,:]?\s*(.*)$")
EMPTY = re.compile(r"(?i)^(?:and|also|then|oh|okay|ok|so|next|please|hey|kit|well|right|um+|uh+|that'?s it|that'?s all|testing|one|two|\W)*$")
NOTE = re.compile(r"(?i)^(?:for|about|in|on) (?:the |my |this |next )?(?:\w+ )?(sermon|message|book|chapter|lesson|talk|series)\b[,:]?\s*|"
                  r"^(?:sermon|book|lesson) (?:note|idea|illustration)s?[,:]?\s*|^(?:here'?s )?(?:an? )?(?:idea|thought|illustration)\b[,:]?\s*(?:for\b)?")
WHEN = re.compile(r"(?i)\s*\b(?:by|on|before|this|due)?\s*(today|tomorrow|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|next week|"
                  r"(?:the )?\d{1,2}(?:st|nd|rd|th)? of (?:january|february|march|april|may|june|july|august|september|october|november|december)|"
                  r"(?:january|february|march|april|may|june|july|august|september|october|november|december) \d{1,2}(?:st|nd|rd|th)?)\b[,]?")


def clean(text):
    t = FILLER.sub("", " ".join((text or "").split()))
    return re.sub(r"(?i)\b(\w+)( \1\b)+", r"\1", t).strip()


def day_of(by, today):
    """The date BY means ("friday", "tomorrow", "january 3rd"), or None."""
    return kit_day.read(by, today, today_counts=False)


def topics_of(text):
    """{"Sermon": ["sermon", "preach"]} from MEMO_TOPICS ("Sermon: sermon, preach; Book: chapter")."""
    out = {}
    for part in (text or "").split(";"):
        name, _, ws = part.partition(":")
        if name.strip() and ws.strip():
            out[name.strip()] = [w.strip().lower() for w in ws.split(",") if w.strip()]
    return out


# "I told Casey I'd send the deck by Friday", "I promised to call Sam", "I said I would look at it" (1.9.6)
TOLD = re.compile(r"(?i:^(?:i|we)(?:'ve| have)? (?:just )?(?:told|promised|assured|owe|agreed with)) ((?:my |the )?[A-Z][\w'-]+(?: [A-Z][\w'-]+)?|(?i:my \w+|the \w+(?: \w+)?|him|her|them))"
                  r",?(?: that)? (?:(?i:i|we)(?:'d|'ll| would| will)(?: be)?|(?i:to|a|an)) (.+)$")
SAID = re.compile(r"(?i)^(?:i|we)(?:'ve| have)? (?:just )?(?:said|promised|agreed|offered)(?: that)?,? (?:(?:i|we)(?:'d|'ll| would| will)|to) (.+)$")


def promised(s):
    """(what, to whom) when the words tell of a promise, or None."""
    m = TOLD.match(s)
    if m and not re.match(r"(?i)^(?:about|that|how|why|what)\b", m.group(2)):
        return m.group(2), m.group(1)
    m = SAID.match(s)
    if not m:
        return None
    what = m.group(1)
    to = re.search(r"\b(?:to|for|with) ((?:my )?[A-Z][\w'-]+(?: [A-Z][\w'-]+)?)\b", what) or re.match(r"(?i:call|text|email|send|give|show|tell|meet|visit|help)\s+([A-Z][\w'-]+)\b", what)
    return what, to.group(1) if to else ""


def propose(text, topics=None):
    out, note = [], None
    topics = topics or {"Sermon": ["sermon", "preach"], "Book": ["book", "chapter", "manuscript"]}
    for raw in SPLIT.split(clean(text)):
        s = LEAD.sub("", raw.strip()).strip(" ,.;")
        if len(s) < 3 or EMPTY.match(s.replace(" ", "")) or EMPTY.match(s):
            continue
        word = promised(s)
        if word:                                       # a promise is a promise, whatever else it mentions
            note, body = None, word[0].strip(" ,.;")
            when = WHEN.search(body)
            plain = " ".join((body[:when.start()] + " " + body[when.end():]).split()).strip(" ,.;") if when else body
            if plain:
                out.append({"kind": "promise", "text": plain[0].upper() + plain[1:], "who": word[1], "by": when.group(1).lower() if when else "",
                            "work": bool(re.search(r"(?i)\b(?:for|at) work\b", plain)), "topic": "", "said": raw.strip()})
                continue
        topic = next((t for t, ws in topics.items() if any(re.search(rf"(?i)\b{re.escape(w)}", s) for w in ws)), "")
        said = DO.match(s)
        body = s[said.end():].strip() if said else s
        first = re.match(r"[A-Za-z'-]+", body)
        order = bool(said) or bool(first and first.group(0).lower() in VERBS)
        if not order:
            if NOTE.match(s) or topic:
                note = {"kind": "note", "text": s[0].upper() + s[1:], "topic": topic or "Notes", "who": "", "by": "", "work": False, "said": raw.strip()}
                out.append(note)
            elif note is not None:                       # the thought goes on
                note["text"] += ". " + s[0].upper() + s[1:]
            else:
                out.append({"kind": "note", "text": s[0].upper() + s[1:], "topic": "Notes", "who": "", "by": "", "work": False, "said": raw.strip()})
                note = out[-1]
            continue
        note = None
        when = WHEN.search(body)
        by = when.group(1).lower() if when else ""
        plain = " ".join((body[:when.start()] + " " + body[when.end():]).split()).strip(" ,.;") if when else body
        work = bool(re.search(r"(?i)\b(?:for|at) work\b", plain))
        plain = re.sub(r"(?i)\s*\b(?:for|at) work\b", "", plain).strip(" ,") if work else plain
        c = CALL.match(plain)
        if not plain:
            continue
        row = {"kind": "call" if c else "todo", "text": plain[0].upper() + plain[1:], "who": c.group(1) if c else "", "by": by, "work": work,
               "topic": "", "said": raw.strip()}
        if c:
            row["text"] = re.sub(r"(?i)^(?:about|to|and|regarding)\s+", "", c.group(2)).strip(" ,.") or "a call you said to make"
        out.append(row)
    return out
