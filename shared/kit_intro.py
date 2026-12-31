"""kit_intro: introductions asked for on both sides first, and who to thank this week, for kit-touch (1.9.1). Drafts only:
Kit never sends one. Kept in touch.json with the people you keep in touch with."""
import datetime as dt
import pathlib
import re

import kit_daily as kd
import kit_desk as desk

THANK = re.compile(r"\b(?i:thanks|thank you|kudos|shout[- ]?out|credit|grateful)\s+(?:goes\s+|go\s+)?to\s+(?P<who>[A-Z][\w.'-]+(?:\s+(?:and\s+)?[A-Z][\w.'-]+){0,3})"
                   r"(?:\s+(?:for|who)\s+(?P<what>[^.;|\n]{4,120}))?")
HELP = re.compile(r"(?P<who>[A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+)?)\s+(?P<what>(?:helped|covered|stepped in|volunteered|offered to|brought|set up|stayed late|filled in)"
                  r"[^.;|\n]{0,120})")
NOT_WHO = {"Kit", "We", "They", "He", "She", "I", "It", "The", "Everyone", "Someone", "Who", "This", "That", "Team"}


def first(name):
    words = name.split()
    return " ".join([words[0], words[-1]]) if len(words) > 1 and words[0].rstrip(".") in ("Elder", "Pastor", "Dr", "Mr", "Mrs", "Ms", "Rev", "Sister", "Brother") else words[0]


def _ask(to, other, why):
    return (f"Hi {first(to)},\n\nI know someone I think you'd be glad to meet: {other}. {why.rstrip('.')}.\n\nWould you be open to an introduction? "
            "If the time isn't right, that's completely fine, and I won't mention that I asked.\n\nThank you.\n")


def _sounds(d, a, b):
    """How each name sounds, where the person has told you (1.10.0; kit-touch say)."""
    import kit_callmore
    for ln in kit_callmore.said(d, a, b):
        print("  " + ln)


def cmd_intro(argv, load, save):
    d = load()
    rows = d.setdefault("intros", [])
    if argv and re.fullmatch(r"\d+", argv[0]):
        i = next((x for x in rows if x["id"] == int(argv[0])), None)
        if not i:
            raise desk.Fail(f"no introduction {argv[0]} (kit-touch intro)")
        word, rest = (argv[1].lower() if len(argv) > 1 else ""), " ".join(argv[2:]).lower()
        if word in ("made", "drop"):
            i["state"] = "made" if word == "made" else "dropped"
        elif word in ("yes", "no"):
            side = [s for s in ("a", "b") if rest and rest in (i[s].lower(), first(i[s]).lower())] or [s for s in ("a", "b") if rest and rest in i[s].lower()]      # Ann, beside Joanna (1.10)
            if len(side) != 1:
                raise desk.Fail(f"whose answer? kit-touch intro {i['id']} {word} {first(i['a'])}|{first(i['b'])}")
            if i["state"] != "asking":
                raise desk.Fail(f"introduction {i['id']} is {i['state']}")
            i["said"][side[0]] = word
            if word == "no":
                i["state"] = "declined"
        else:
            raise desk.Fail(f"kit-touch intro {i['id']} yes|no NAME, or made, or drop")
        if i["state"] == "asking" and i["said"].get("a") == i["said"].get("b") == "yes":
            i["state"] = "ready"
            save(d)
            f = desk.draft(f"intro-{i['id']}-introduction", f"# Introduction: {i['a']} and {i['b']}\n\nHi {first(i['a'])} and {first(i['b'])},\n\n"
                           f"You've each said you'd like to meet. {first(i['a'])}, this is {i['b']}. {first(i['b'])}, this is {i['a']}. {i['why'].rstrip('.')}.\n\n"
                           "I'll leave you to find a time that suits you both, and I'll step out of the thread from here.\n\n"
                           "_Kit never sends this. Send it yourself, or not._\n")
            print(f"Both said yes. The introduction is drafted: {f}. When you've sent it: kit-touch intro {i['id']} made")
            _sounds(d, i["a"], i["b"])
            return 0
        save(d)
        print({"declined": f"Noted. Introduction {i['id']} stops there; the other one needn't hear why.", "made": "Made.", "dropped": "Dropped."}.get(
            i["state"], f"Noted. Still waiting to hear from {i['b'] if i['said'].get('a') else i['a']}."))
        return 0
    why = desk.opt(argv, "--why")
    if not argv:
        live = [i for i in rows if i["state"] in ("asking", "ready")]
        for i in live:
            wait = [i[s] for s in ("a", "b") if not i["said"].get(s)]
            print(f"  {i['id']}. {i['a']} and {i['b']}, since {kd.fmt(dt.date.fromisoformat(i['on']))}: "
                  + ("both said yes: send the introduction" if i["state"] == "ready" else "waiting on " + " and ".join(wait)))
        print(end="" if live else 'No introductions under way: kit-touch intro "A" "B" --why "WHY THEY SHOULD MEET"\n')
        return 0
    if len(argv) != 2 or not why:
        raise desk.Fail('kit-touch intro "A" "B" --why "WHY THEY SHOULD MEET" (each name in quotes)')
    a, b = (" ".join(x.split())[:80] for x in argv)
    if not a or not b or a.lower() == b.lower():
        raise desk.Fail("two different people")
    if any(x["state"] in ("asking", "ready") and {x["a"].lower(), x["b"].lower()} == {a.lower(), b.lower()} for x in rows):
        raise desk.Fail("that introduction is already under way (kit-touch intro)")
    n = max([x["id"] for x in rows] or [0]) + 1
    rows.append({"id": n, "a": a, "b": b, "why": why[:300], "on": kd.today().isoformat(), "said": {}, "state": "asking"})
    save(d)
    for me, other, s in ((a, b, "1"), (b, a, "2")):
        f = desk.draft(f"intro-{n}-ask-{s}", f"# Asking {me} first\n\n{_ask(me, other, why)}\n_Kit never sends this. Send it yourself, or not. Nothing "
                       "goes to the other person until both have said yes._\n")
        print(f"Drafted: {f} (to {me})")
    print(f"When you hear back: kit-touch intro {n} yes {first(a)}, or no. The introduction itself is drafted once both say yes.")
    _sounds(d, a, b)
    return 0


def found_in(text, src, day):
    out = []
    for line in text.splitlines():
        for rx in (THANK, HELP):
            for m in rx.finditer(line):
                who = m.group("who").strip()
                if who.split()[0] in NOT_WHO:
                    continue
                what = " ".join((m.group("what") or "").strip(" ,:-*").split())
                out.append({"who": who, "what": what, "from": src, "on": day.isoformat()})
    return out


def _recent(days):
    lib, t = kd.library_root(), kd.today()
    places = [(desk.kit() / "meetings", "*.md")]
    if lib:
        places.append((pathlib.Path(lib) / "artifacts", "*/meetings/*.md"))
    for top, pat in places:
        for p in sorted(top.glob(pat)) if top.is_dir() else []:
            day = kd.parse_date(p.stem) or dt.date.fromtimestamp(p.stat().st_mtime)
            if 0 <= (t - day).days <= days:
                yield p, day


def cmd_thanks(argv, load, save):
    d = load()
    rows = d.setdefault("thanks", [])
    word = argv.pop(0) if argv else "list"
    have = {(r["who"].lower(), r["what"].lower()) for r in rows}

    def add(who, what, src, day):
        if (who.lower(), what.lower()) in have:
            return False
        have.add((who.lower(), what.lower()))
        rows.append({"id": max([r["id"] for r in rows] or [0]) + 1, "who": who[:80], "what": what[:200], "from": src, "on": day, "state": "open"})
        return True
    if word == "add":
        what, on = desk.opt(argv, "--for"), desk.opt(argv, "--on")
        who = " ".join(argv).strip()
        if not who or not what:
            raise desk.Fail('kit-touch thanks add NAME --for "WHAT THEY DID"')
        new = add(who, what, "you", (desk.day_of(on, past=True) if on else kd.today()).isoformat())
        save(d)
        print(f"On the list: thank {who}." if new else "That's already on the list.")
        return 0
    if word == "scan":
        files, days = desk.many(argv, "--file"), desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 90, True)
        desk.done(argv, "kit-touch thanks scan [--file FILE] [--days 7]")
        src = [(pathlib.Path(f).expanduser(), kd.today()) for f in files] or list(_recent(days))
        new = 0
        for p, day in src:
            if not p.is_file():
                raise desk.Fail(f"no file {p}")
            new += sum(add(r["who"], r["what"], p.name, r["on"]) for r in found_in(kd.read(p), p.name, day))
        save(d)
        print(f"Read {desk.plural(len(src), 'file')}: {desk.plural(new, 'new name')}." + (" Look them over: kit-touch thanks" if new else ""))
        return 0
    if word in ("done", "drop"):
        for n in argv or [""]:
            r = next((r for r in rows if str(r["id"]) == n and r["state"] == "open"), None)
            if not r:
                raise desk.Fail(f"no open thank-you {n!r} (kit-touch thanks)")
            r["state"] = word
        save(d)
        print("Done." if word == "done" else "Dropped.")
        return 0
    if word == "write":
        live = [r for r in rows if r["state"] == "open"]
        if not live:
            print("Nobody is waiting for a thank-you.")
            return 0
        f = desk.draft(f"thank-yous-{kd.today().isoformat()}", "# Thank-yous to send\n\n" + "\n".join(f"## {r['who']}\n\n{note(r)}\n" for r in live)
                       + "\n_Kit never sends these. Change them so they sound like you._\n")
        print(f"Drafted {desk.plural(len(live), 'note')}: {f}")
        return 0
    if word != "list":
        raise desk.Fail("kit-touch thanks [add | scan | write | done N | drop N]")
    live = [r for r in rows if r["state"] == "open"]
    for r in live:
        print(f"  {r['id']}. {r['who']}" + (f": {r['what']}" if r["what"] else "") + f" ({r['from']}, {kd.fmt(dt.date.fromisoformat(r['on']))})")
        print("     " + note(r).replace("\n", "\n     "))
    print(end="" if live else "Nobody is waiting for a thank-you. kit-touch thanks scan reads this week's notes for names.\n")
    return 0


def note(r):
    what = re.sub(r"^(?:for|who)\s+", "", r["what"]).rstrip(".")
    lead = f"Thank you, {first(r['who'])}" + (f". You {what}, and I noticed." if r["what"] and re.match(r"(?i)(?:helped|covered|stepped|volunteered|offered|brought|set|stayed|filled)", what)
                                               else f", for {what}." if what else ", for your help this week.")
    return lead + "\nIt made a difference, and I didn't want the week to end without saying so."
