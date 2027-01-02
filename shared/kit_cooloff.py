"""kit_cooloff: drafts on heated threads wait a day before Kit offers them as final (1.8.33).

A draft kitmail is asked to open is scored for heat: its subject, its text, and the thread it answers (kitmail
draft --thread FILE, the message or messages it replies to). The cues are counted by kind, never quoted:

  anger         unacceptable, ridiculous, frustrated, disappointed, furious, fed up, appalled, ...
  blame         "you always", "you never", "per my last email", "as I already said", "how many times", ...
  escalation    escalate, your manager, HR, lawyer, legal action, formal complaint, "or else", final warning, ...
  shouting      words in capitals (acronyms aside), "!!", "?!", "??"
  sarcasm       "thanks for nothing", "with all due respect", "frankly", "seriously?", ...
  long thread   three or more RE: or FW: in the subject
  urgency       URGENT, ASAP, immediately, "right now" (counted once)

Each kind has a weight (a kind counts at most three times); the thread counts in full and the draft at one and a
half times (Kit's own heat matters most, but one stray word in it isn't enough). A total at or over COOLOFF_SCORE
(default 4) holds the draft: it's kept, owner-only, in .install/state/cooloff/ (out
of git by the folder's own .gitignore) until COOLOFF_HOURS (24) have passed, the morning brief says how many are
ready to reread, and `kit-cooloff release ID` opens it as a draft (never sends). COOLOFF="off" turns the hold off;
kitmail draft --now opens one at once (logged), --cooled is how a release reopens it.

gate(args) is what the kitmail tools call: 0 go ahead, 3 held (it says where and until when), 2 a bad --thread.
Standard library only; Python 3.8.
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # run by its path, isolated too
import kit_save  # noqa: E402
import kit_logs  # noqa: E402

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
STATE = KIT / ".install/state/cooloff"
LOG = KIT / ".install/logs/cooloff.jsonl"
CONFIG = KIT / ".install/shared/morning/config"
VALUE_FLAGS = ("--to", "--cc", "--subject", "--body", "--body-file", "--from", "--thread")
OUR_FLAGS = ("--cooled", "--now")

CUES = {
    "anger": (2, r"unacceptable|outrageous|ridiculous|absurd|frustrat\w*|disappoint\w*|furious|angry|upset|annoyed|"
                 r"fed up|appalled|disgust\w*|incompeten\w*|careless|sloppy|waste of (?:my|our) time|not acceptable|"
                 r"livid|infuriat\w*|insulting|unprofessional"),
    "blame": (2, r"you always|you never|every single time|per my (?:last|previous) (?:e-?mail|message|note)|"
                 r"as (?:i|we) (?:already |previously )?(?:said|stated|mentioned|explained)|as previously stated|"
                 r"how many times|for the (?:second|third|fourth|last) time|i have (?:already )?asked|"
                 r"why (?:hasn't|haven't|didn't|wasn't|weren't)|no one (?:bothered|told)|"
                 r"nobody (?:bothered|told|responded)|still waiting|you failed|your fault|dropped the ball"),
    "escalation": (3, r"escalat\w*|going over your head|(?:copy|copying|cc'?ing|loop(?:ing)? in) (?:your|my) "
                      r"(?:manager|boss|supervisor|director)|my (?:lawyer|attorney)|legal action|formal complaint|"
                      r"file a complaint|final warning|last chance|cancel (?:the|our|this) (?:contract|agreement)|"
                      r"breach of (?:contract|the agreement)|involve hr|report (?:this|you) to"),
    "sarcasm": (2, r"thanks for nothing|with all due respect|frankly|quite frankly|seriously\?|clearly you|"
                   r"obviously you|i'm sure you're busy|must be nice|good luck with that|not sure what part"),
}
URGENCY = r"\burgent\b|\basap\b|\bimmediately\b|\bright now\b"
ACRONYM_OK = re.compile(r"^[A-Z0-9]{2,5}$")          # ARB, GDS, SLA: capitals that aren't shouting
SHOUT_WORD = re.compile(r"\b[A-Z][A-Z']{5,}\b")
REPLY_CHAIN = re.compile(r"\b(?:re|fw|fwd)\s*:", re.I)


def setting(key, default):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(CONFIG, key, default)


def number(key, default):
    try:
        return max(0.0, float(setting(key, str(default))))
    except ValueError:
        return float(default)


def strip_quoted(text):
    """A reply's own words: lines quoted with > and everything from a "On ... wrote:" or an Outlook header block on
    are the older messages, which the thread file carries if Kit wants them counted."""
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


def cues(text):
    """{kind: count} for one piece of text."""
    found = {}
    low = (text or "").lower()
    for kind, (_, pat) in CUES.items():
        n = len(re.findall(pat, low))
        if n:
            found[kind] = n
    shout = [w for w in SHOUT_WORD.findall(text or "") if not ACRONYM_OK.match(w)]
    marks = len(re.findall(r"!{2,}|\?!|!\?|\?{2,}", text or ""))
    if len(shout) >= 2 or marks:
        found["shouting"] = len(shout) // 2 + marks
    if re.search(URGENCY, low):
        found["urgency"] = 1
    return found


def heat(subject="", draft="", thread=""):
    """(score, {kind: count}, [reasons]) for a draft, its subject, and the thread it answers."""
    weights = {k: w for k, (w, _) in CUES.items()}
    weights.update({"shouting": 2, "urgency": 1, "long thread": 1})
    total, kinds, reasons = 0.0, {}, []
    for where, text, factor in (("the thread", thread, 1.0), ("the draft", strip_quoted(draft), 1.5),
                                ("the subject", subject, 1.0)):
        for kind, n in cues(text).items():
            add = weights[kind] * min(n, 3) * factor
            total += add
            kinds[kind] = kinds.get(kind, 0) + n
            reasons.append(f"{kind} in {where} ({n})")
    chain = len(REPLY_CHAIN.findall(subject or ""))
    if chain >= 3:
        total += weights["long thread"]
        kinds["long thread"] = chain
        reasons.append(f"a long thread ({chain} replies and forwards in the subject)")
    return round(total, 1), kinds, reasons


def parse_args(args):
    """kitmail draft's arguments as a dict, with ours: to and cc lists, subject, body (from --body or --body-file),
    from, thread (the file's text), cooled, now."""
    d = {"to": [], "cc": [], "subject": "", "body": "", "body_file": "", "from": "", "thread": "", "thread_file": "",
         "cooled": False, "now": False}
    i = 0
    while i < len(args):
        a = args[i]
        v = args[i + 1] if i + 1 < len(args) else ""
        if a in ("--cooled", "--now"):
            d[a[2:]] = True
            i += 1
            continue
        if a == "--to":
            d["to"].append(v)
        elif a == "--cc":
            d["cc"].append(v)
        elif a == "--subject":
            d["subject"] = v
        elif a == "--body":
            d["body"] = v
        elif a == "--body-file":
            d["body_file"] = v
            try:
                d["body"] = pathlib.Path(v).read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        elif a == "--from":
            d["from"] = v
        elif a == "--thread":
            d["thread_file"] = v
            d["thread"] = pathlib.Path(v).read_text(encoding="utf-8", errors="replace")
        i += 2 if a in VALUE_FLAGS else 1
    return d


def clean_args(args):
    """The draft's arguments without ours (--thread FILE, --cooled, --now), for the mail tool itself."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a in OUR_FLAGS:
            i += 1
        elif a == "--thread":
            i += 2
        elif a in VALUE_FLAGS:
            out += [a, args[i + 1] if i + 1 < len(args) else ""]
            i += 2
        else:
            out.append(a)
            i += 1
    return out


def _private_dir():
    STATE.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(STATE, 0o700)
    except OSError:
        pass
    ign = STATE / ".gitignore"
    if not ign.exists():
        kit_save.text(ign, "# Drafts held to cool off: never in Kit's history.\n*\n")


def _write(path, data):
    kit_save.text(path, json.dumps(data, indent=1) + "\n", 0o600)


def log(event, **fields):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict({"at": dt.datetime.now().isoformat(timespec="seconds"), "event": event}, **fields))
                 + "\n")


def held():
    """Every held draft, oldest first."""
    out = []
    for p in sorted(STATE.glob("C*.json")) if STATE.exists() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(d)
    return sorted(out, key=lambda d: d.get("held_at", ""))


def unreadable():
    """The held drafts whose file can't be read, by file name: held() passes them over, so they're said (1.10.2)."""
    out = []
    for p in sorted(STATE.glob("C*.json")) if STATE.exists() else []:
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(p.name)
    return out


def next_id():
    n = 0
    for p in STATE.glob("C*.json") if STATE.exists() else []:
        m = re.match(r"C(\d+)\.json$", p.name)
        if m:
            n = max(n, int(m.group(1)))
    for p in [LOG] if LOG.exists() else []:
        for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.search(r'"id": "C(\d+)"', ln)
            if m:
                n = max(n, int(m.group(1)))
    return f"C{n + 1}"


def hold(d, score, reasons, app="mail"):
    _private_dir()
    now = dt.datetime.now().replace(microsecond=0)
    hours = number("COOLOFF_HOURS", 24)
    rec = {"id": next_id(), "held_at": now.isoformat(), "ready_at": (now + dt.timedelta(hours=hours)).isoformat(),
           "to": d["to"], "cc": d["cc"], "subject": d["subject"], "body": d["body"], "from": d["from"],
           "score": score, "reasons": reasons, "app": app}
    _write(STATE / f"{rec['id']}.json", rec)
    log("held", id=rec["id"], score=score, kinds=sorted({r.split(" in ")[0] for r in reasons}))
    return rec


def thread_check(d, out):
    """The draft against its thread before it opens (1.8.40, kit_threadcheck): who's left off or added, a question it
    may not answer, an attachment it promises. It only says so: the draft opens either way (0)."""
    try:
        import kit_threadcheck
        kit_threadcheck.report(d, out)
    except Exception:  # noqa: BLE001 - never stops a draft
        kit_logs.note()
        pass
    return 0


def gate(args, app="mail", out=sys.stdout, err=sys.stderr):
    """0 go ahead, 3 held, 2 a bad argument. Prints what it did when it holds a draft."""
    try:
        d = parse_args(args)
    except OSError as e:
        print(f"kitmail: can't read the thread file ({e.strerror or e}); nothing opened", file=err)
        return 2
    if d["cooled"]:
        return thread_check(d, out)
    score, kinds, reasons = heat(d["subject"], d["body"], d["thread"])
    if d["now"]:
        if score >= number("COOLOFF_SCORE", 4):
            log("opened at once", score=score, kinds=sorted(kinds))
        return thread_check(d, out)
    if setting("COOLOFF", "on").lower() == "off" or score < number("COOLOFF_SCORE", 4):
        return thread_check(d, out)
    rec = hold(d, score, reasons, app)
    ready = dt.datetime.fromisoformat(rec["ready_at"])
    print(f"kitmail: this draft answers a heated thread ({'; '.join(reasons[:4])}), so it waits to cool off: held as "
          f"{rec['id']} until {ready:%a %d-%b %H:%M}. Reread it then with `kit-cooloff show {rec['id']}`, and "
          f"`kit-cooloff release {rec['id']}` opens it as a draft (it never sends). `kitmail draft ... --now` "
          "opens one at once.", file=out)
    return 3


def main(argv):
    if argv[:1] == ["gate"]:
        return gate(argv[1:], app=os.environ.get("KIT_COOLOFF_APP", "mail"))
    if argv[:1] == ["clean"]:
        sys.stdout.write("\0".join(clean_args(argv[1:])))
        return 0
    print("usage: kit_cooloff.py gate DRAFT-ARGS... | clean DRAFT-ARGS...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
