"""kit_imposter: mail that pretends to be you (1.8.49). It works from the words and the addresses alone; no model reads it.

  mine(text)              {"names": [...], "addresses": [...]} from Kit's config text: OWNER_NAME, IMPOSTER_NAMES, and the
                          addresses in KITMAIL_ME and IMPOSTER_ADDRESSES
  parse(text)             {"name", "address", "reply_to", "subject", "body"} of a message: an .eml, kitmail's own print of
                          one, or a message pasted or forwarded with its From line
  poses(name, address, me)   how it uses your name from an address that isn't yours, or ""
  asks(text)              what it asks for that a con asks for: gift cards, money, codes, secrecy, a hurry, another number
  judge(msg, me)          {"level": "imposter" | "suspect" | "clear", "why": [...], "asks": [...]}

"clear" only means nothing here gave it away. Standard library only.
"""
import email
import email.policy
import re
import unicodedata

ADDRESS = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
TITLES = {"pastor", "rev", "reverend", "dr", "elder", "bishop", "minister", "chaplain", "mr", "mrs", "ms", "prof", "professor",
          "father", "fr", "deacon", "jr", "sr", "ii", "iii", "phd", "dmin", "md"}
ASKS = [
    ("gift cards", r"\bgift\s?-?cards?\b|\b(?:itunes|google play|steam|amazon|apple|visa|sephora|target) (?:gift )?cards?\b"),
    ("the codes off a card", r"\bscratch (?:off|the)\b|\b(?:codes?|pins?) (?:on|from|at) the back\b|\bpictures? of (?:the )?(?:cards?|codes?|back)\b"),
    ("money sent", r"\bwire (?:transfer|the|it)\b|\bbank transfer\b|\b(?:zelle|cash ?app|venmo|western union|moneygram|bitcoin|crypto)\b|"
                   r"\b(?:pay|settle) (?:an?|the|this) (?:outstanding |urgent )?invoice\b"),
    ("a favor, with no details", r"\bare you (?:available|free|there|around|busy)\b.{0,60}|\bneed (?:a|your) (?:quick |small |personal )?favou?r\b|"
                                 r"\bi need you to (?:run|handle|do) (?:an?|some)\b"),
    ("secrecy", r"\bkeep (?:this|it) (?:between us|confidential|private|a surprise|secret)\b|\bdon'?t (?:tell|mention|call)\b|\bsurprise for\b"),
    ("a hurry", r"\burgent(?:ly)?\b|\bas soon as possible\b|\basap\b|\bright (?:now|away)\b|\bimmediately\b"),
    ("no phone calls", r"\b(?:can'?t|cannot|unable to) (?:talk|take calls?|speak|call)\b|\bin a (?:meeting|conference|prayer session)\b.{0,60}(?:e-?mail|text|repl)"),
    ("another number or address", r"\b(?:text|whats?app|message) me (?:at|on)\b|\b(?:send|reply with) (?:me )?your (?:cell|mobile|phone) ?(?:number)?\b"),
    ("a payroll or bank change", r"\b(?:change|update) (?:my|our) (?:direct deposit|bank|payroll|account)\b"),
]
STRONG = {"gift cards", "the codes off a card", "money sent", "a payroll or bank change"}


def _value(text, key):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.parse(text).get(key, "").strip()


def words(name):
    """A name's own words, for comparing: no accents, look-alike letters evened out, no titles or initials."""
    t = unicodedata.normalize("NFKD", name or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).translate(str.maketrans("аеорсух", "aeopcyx")).lower()   # Cyrillic twins
    t = t.replace("0", "o").replace("1", "l")
    if "," in t:
        last, _, first = t.partition(",")
        t = first + " " + last
    return [w for w in re.findall(r"[a-z']+", t) if len(w) > 1 and w not in TITLES]


def mine(text):
    names = [n.strip() for n in [_value(text, "OWNER_NAME")] + _value(text, "IMPOSTER_NAMES").split(";") if n.strip()]
    said = _value(text, "KITMAIL_ME").replace(",", " , ") + " ; " + _value(text, "IMPOSTER_ADDRESSES")
    return {"names": names, "addresses": sorted({a.lower() for a in ADDRESS.findall(said)})}


def _who(line):
    m = re.match(r'\s*"?([^"<]*?)"?\s*<\s*([^>]+?)\s*>', line or "")
    if m:
        a = ADDRESS.search(m.group(2))
        return m.group(1).strip(), a.group(0).lower() if a else ""
    a = ADDRESS.search(line or "")
    name = re.sub(r"[<>()\[\]\"]", " ", (line or "").replace(a.group(0), "") if a else line or "")
    return re.sub(r"(?i)\bmailto:", "", " ".join(name.split())), a.group(0).lower() if a else ""


def _html(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    import html
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))


def parse(text):
    text = (text or "").replace("\ufeff", "").replace("\r\n", "\n")
    head = re.split(r"\n\s*\n|\n-{20,}\s*\n", text, maxsplit=1)[0]
    if re.search(r"(?m)^(?:Received|Message-ID|MIME-Version|Return-Path):", head, re.I):
        msg = email.message_from_string(text, policy=email.policy.default)
        name, address = _who(str(msg.get("From", "")))
        part = msg.get_body(preferencelist=("plain", "html"))
        try:
            body = part.get_content() if part else ""
        except (LookupError, ValueError):
            body = ""
        if part is not None and part.get_content_type() == "text/html":
            body = _html(body)
        out = {"name": name, "address": address, "reply_to": _who(str(msg.get("Reply-To", "")))[1], "subject": str(msg.get("Subject", "")),
               "body": body, "auth": " ".join(str(v) for v in msg.get_all("Authentication-Results", []))}
        inner = _forwarded(body)
        return dict(inner, auth="") if inner and re.match(r"(?i)\s*(?:fw|fwd)\s*:", out["subject"]) else out
    got = _forwarded(text)
    return dict(got or {"name": "", "address": "", "reply_to": "", "subject": "", "body": text}, auth="")


def _forwarded(text):
    """The message inside: the last From line's block (a member forwards the con with their own words above it)."""
    at = [m for m in re.finditer(r"(?mi)^[>\s*]*From:\**\s*(.+)$", text or "")]
    if not at:
        return None
    m = at[-1]
    rest = (text or "")[m.end():]
    lines, body, got = rest.lstrip("\n").split("\n"), [], {}
    for i, ln in enumerate(lines):
        h = re.match(r"(?i)^[>\s*]*(Subject|Reply-To|To|Cc|Date|Sent|Role):\**\s*(.*)$", ln)
        if h and len(body) == 0:
            got[h.group(1).lower()] = h.group(2).strip()
        elif i and (body or ln.strip()) or ln.strip():
            body.append(re.sub(r"^>\s?", "", ln))
    name, address = _who(m.group(1))
    return {"name": name, "address": address, "reply_to": _who(got.get("reply-to", ""))[1], "subject": got.get("subject", ""),
            "body": "\n".join(body)}


def poses(name, address, me):
    if not address or address.lower() in me["addresses"]:
        return ""
    said = words(name)
    for n in me["names"]:
        own = words(n)
        if not own or not said:
            continue
        if len(own) > 1 and own[0] in said and own[-1] in said or len(own) == 1 and own == said:
            return f"it's signed {name.strip()}, but {address} isn't one of your addresses"
        if len(own) > 1 and said == [own[-1]] and re.search(r"(?i)\b(?:pastor|rev|reverend|dr|elder|minister|chaplain|bishop)\b", name):
            return f"it's signed {name.strip()}, but {address} isn't one of your addresses"
    local = re.sub(r"[^a-z]", "", address.split("@")[0].lower())
    for n in me["names"]:
        own = words(n)
        if len(own) > 1 and own[0] in local and own[-1] in local:
            return f"{address} is made to look like you, and isn't one of your addresses"
    return ""


SERVICE = re.compile(r"(?i)\bvia\b|\((?:google|slack|linkedin|zoom|microsoft|docusign|dropbox|canva|github)\b")
ROBOT = re.compile(r"(?i)^(?:[\w.+-]*no-?_?reply|notifications?|invitations?|calendar-notification|mailer-daemon|support|billing|receipts?)[\w.+-]*@")


def service(name, address):
    """A program writing on your behalf ("Sam Lee via DocuSign", a calendar invitation), which is how many real ones look."""
    return bool(SERVICE.search(name or "") or ROBOT.match(address or ""))


def asks(text):
    flat = " ".join((text or "").replace("\u2019", "'").split())
    return [what for what, rx in ASKS if re.search(rx, flat, re.I)]


def judge(msg, me):
    why, wants = [], asks(msg.get("subject", "") + ". " + msg.get("body", ""))
    as_you = poses(msg.get("name", ""), msg.get("address", ""), me)
    if as_you and service(msg.get("name", ""), msg.get("address", "")) and not set(wants) & STRONG:
        as_you = ""
    if as_you:
        why.append(as_you)
    own = msg.get("address", "").lower() in me["addresses"]
    reply = msg.get("reply_to", "")
    if reply and reply not in me["addresses"] and reply != msg.get("address") and (own or as_you):
        why.append(f"a reply would go to {reply}")
        own = own and not (set(wants) & STRONG or re.search(r"(?i)\b(?:spf|dkim|dmarc)=fail", msg.get("auth", "")))
    if msg.get("address", "").lower() in me["addresses"] and re.search(r"(?i)\bdmarc=fail", msg.get("auth", "")):
        why.append("it uses your own address, but the mail server says it didn't come from there (DMARC failed)")
        own = False
    signed = any(re.search(r"(?m)^\W*" + r"\W+(?:\w\W+)?".join(map(re.escape, words(n))) + r"\W*$", (msg.get("body") or "").lower())
                 for n in me["names"] if len(words(n)) > 1)
    if not as_you and signed and not own and msg.get("address"):
        why.append(f"it's signed with your name at the end, from {msg['address']}")
        as_you = "signed"
    if own or not why:
        return {"level": "clear", "why": [], "asks": wants}
    return {"level": "imposter" if set(wants) & STRONG or len(wants) > 1 or "DMARC" in " ".join(why) else "suspect", "why": why, "asks": wants}
