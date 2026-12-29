"""kit_author_thanks: who to thank in a book (kit-author thanks; 1.9.11), from the author's desk's own records, for an acknowledgments
page. Each name comes with the record it's from. The words are a draft, and they stay on this desk.

  cmd_thanks(argv)   thanks "TITLE" [add "NAME" --for "WHAT THEY GAVE" | leave "NAME" [--undo]] [--write]
  gather(b)          ([someone who gave something], [someone sent a copy, with nothing back noted]); each {"name", "gave": [(what, the record)]}

The records: proofreaders (proofs), readers' comments (concerns), the advance readers (readers), endorsements (blurbs), permissions
(rights), places that said yes (outreach), complimentary copies (courtesy), and those you add. What people knew and lent isn't in any
of them, so add is for that.
"""
import json
import re

from kit_author_base import DIR, Fail, fmt, jload, opt, setting, slug, today, write
from kit_author_books import books, find_book
from kit_author_extras import desk, flag, keep
from kit_author_print import name_key
from kit_author_proofs import proofs_file

RECORD = "readers/thanks"
HONORS = set("dr rev reverend pastor elder bishop prof professor mr mrs ms miss sister brother evangelist chaplain minister deacon deaconess".split())
ORDER = ("proof", "comments", "review", "endorsement", "permission", "place", "yours")


def person(name):
    """A name to compare: no capitals, stops, or title in front ("Dr. Ada Example" is Ada Example)."""
    words = name_key(name).split()
    while len(words) > 2 and words[0] in HONORS:
        words = words[1:]
    return " ".join(words)


def gather(b):
    title, people, sent = b["title"], {}, {}

    def put(into, name, kind, what, record):
        key = person(str(name or ""))
        if key:
            p = into.setdefault(key, {"name": " ".join(str(name).split()), "gave": []})
            if (kind, what, record) not in p["gave"]:
                p["gave"].append((kind, what, record))
    for p in jload(proofs_file(b), {}).get("proofs", []):
        for who in dict.fromkeys(f["who"] for f in p["fixes"]):
            n = sum(1 for f in p["fixes"] if f["who"] == who)
            put(people, who, "proof", f"{n} correction{'s' if n != 1 else ''} to {p['name']}", "proofs")
    notes = jload(desk("readers/concerns"), {}).get(title, [])
    for who in dict.fromkeys(r["reader"] for r in notes):
        n = sum(1 for r in notes if r["reader"] == who)
        put(people, who, "comments", f"{n} comment{'s' if n != 1 else ''} on the manuscript", "concerns")
    for r in jload(desk("readers/team"), {}).get("readers", []):
        st = r.get("books", {}).get(title)
        if st and st.get("reviewed"):
            put(people, r["name"], "review", f"read an advance copy and reviewed it, {fmt(st['reviewed'])}", "readers")
        elif st:
            put(sent, r["name"], "copy", f"sent an advance copy, {fmt(st['sent'])}", "readers")
    for a in jload(desk("blurbs/blurbs"), {}).get("asks", []):
        if a["book"] == title and a.get("quote"):
            put(people, a["name"], "endorsement", "an endorsement" + ("" if a["state"] == "approved" else " (not approved for use)"), "blurbs")
    for it in jload(DIR / "rights" / f"{slug(title)}.json", {}).get("items", []):
        if (it.get("grant") or {}).get("from") and it.get("status") not in ("removed", "not-in-it-now"):
            put(people, it["grant"]["from"], "permission", f"permission for {it['id']}, a {it.get('kind') or 'passage'} ({it.get('where') or 'no place noted'})", "rights")
    out = jload(desk("readers/outreach"), {})
    names = {p["id"]: p["name"] for p in out.get("places", [])}
    for a in out.get("asks", []):
        if a["book"] == title and a["state"] == "yes" and a["place"] in names:
            put(people, names[a["place"]], "place", "said yes to the book", "outreach")
    for r in jload(DIR / "sales" / "sales.json", {}).get("courtesy", []):
        if r["book"] == title:
            put(sent, r["to"], "copy", f"a complimentary copy: {r['why']}", "courtesy")
    mine = jload(desk(RECORD), {}).get(title, {})
    for r in mine.get("added", []):
        put(people, r["name"], "yours", r["for"], f"you, {fmt(r['on'])}")
    return people, {k: v for k, v in sent.items() if k not in people}, set(mine.get("left", []))


def maybe_one(people):
    """[(short, long)]: a first name alone beside one full name that starts with it. Two such, and nothing is said."""
    out = []
    for k, p in people.items():
        if " " not in k:
            hit = [q for j, q in people.items() if j != k and j.split()[0] == k]
            out += [(p["name"], hit[0]["name"])] if len(hit) == 1 else []
    return out


def join(names):
    return names[0] if len(names) == 1 else " and ".join(names) if len(names) == 2 else ", ".join(names[:-1]) + ", and " + names[-1]


def draft(b, people):
    by = {}
    for p in people:
        by.setdefault(min((g[0] for g in p["gave"]), key=ORDER.index), []).append(p)
    out = [f"# Acknowledgments: {b['title']}", "", f"A draft from Kit's records, {fmt(today())}. Check each name's spelling with the person, and ask before you print it.", ""]
    said = {"proof": "Thank you to {} for reading the proofs line by line.", "comments": "Thank you to {} for reading early and telling me the truth about it.",
            "review": "Thank you to {} for reading an advance copy and saying so in public.", "endorsement": "Thank you to {} for lending this book your good word.",
            "permission": "Thank you to {} for permission to use your work.", "place": "Thank you to {} for making room for this book."}
    for kind in ORDER[:-1]:
        if by.get(kind):
            out += [said[kind].format(join([p["name"] for p in by[kind]])), ""]
    for p in by.get("yours", []):
        out += [f"Thank you to {p['name']}: {'; '.join(g[1] for g in p['gave'])}.", ""]
    me = setting("AUTHOR_NAME") or setting("OWNER_NAME")
    return "\n".join(out + ([me, ""] if me else []))


def cmd_thanks(argv):
    argv = list(argv)
    save, undo, why = flag(argv, "--write"), flag(argv, "--undo"), opt(argv, "--for")
    usage = 'kit-author thanks "TITLE" [add "NAME" --for "WHAT THEY GAVE OR KNEW" | leave "NAME" [--undo]] [--write]'
    if not argv:
        raise Fail(usage)
    b, rest = find_book(books(), argv[0]), argv[1:]
    d = jload(desk(RECORD), {})
    if rest[:1] == ["add"] and len(rest) == 2 and why and person(rest[1]) and not undo:
        d.setdefault(b["title"], {}).setdefault("added", []).append({"name": " ".join(rest[1].split())[:80], "for": " ".join(why.split())[:200].rstrip("."), "on": today().isoformat()})
        keep(RECORD, d)
    elif rest[:1] == ["leave"] and len(rest) == 2 and not why:
        people, sent, _left = gather(b)
        key = person(rest[1])
        left = d.setdefault(b["title"], {}).setdefault("left", [])
        if key not in (left if undo else {**people, **sent}):
            raise Fail(f"{rest[1]} isn't {'left out' if undo else 'among them'}: give the name as it's listed")
        if undo:
            left.remove(key)
        elif key not in left:
            left.append(key)
        keep(RECORD, d)
    elif rest or why or undo:
        raise Fail(usage)
    people, sent, left = gather(b)
    hidden = sum(1 for k in {**people, **sent} if k in left)
    people, sent = ({k: v for k, v in x.items() if k not in left} for x in (people, sent))
    rows = sorted(people.values(), key=lambda p: (min(ORDER.index(g[0]) for g in p["gave"]), p["name"].lower()))
    if not rows and not sent:
        print(f"Nobody to thank in Kit's records of {b['title']}" + (f" besides the {hidden} you left out" if hidden else "") + ": no proofreader, comment, review, endorsement, permission, or place that said yes. "
              f'Someone they don\'t hold: kit-author thanks "{b["title"][:40]}" add "NAME" --for "WHAT THEY KNEW"')
        return 0
    print(f"To thank in {b['title']}: {len(rows)}.")
    for p in rows:
        print(f"  {p['name']}: " + "; ".join(f"{what} [{rec}]" for _k, what, rec in p["gave"]))
    if sent:
        print("Sent a copy, with nothing back noted (if one of them helped, add them):")
        for p in sorted(sent.values(), key=lambda p: p["name"].lower()):
            print(f"  {p['name']}: " + "; ".join(f"{what} [{rec}]" for _k, what, rec in p["gave"]))
    for a, z in maybe_one({**people, **sent}):
        print(f"{a} and {z} may be one person: both are listed.")
    if hidden:
        print(f"{hidden} left out, as you said.")
    if save and rows:
        path = DIR / "readers" / "thanks" / f"{slug(b['title'])}.md"
        text = draft(b, rows)
        if path.exists() and path.read_text(encoding="utf-8") != text:
            path = next(p for p in (path.with_name(f"{path.stem}-{n}.md") for n in range(2, 1000)) if not p.exists())       # never over one you've worked on
        write(path, text, private=True)
        print(f"Drafted: {path}")
    print("Kit knows only who its records name. Anyone who lent what they know and isn't here: add \"NAME\" --for \"WHAT\".")
    return 0
