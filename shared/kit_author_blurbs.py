"""kit_author_blurbs: endorsements (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import json
import pathlib
import re

from kit_author_base import (
    BLURBS, BLURB_DRAFTS, BLURB_FILE, Fail, fmt, jload, opt, parse_day, setting, slug, today, write,
)
from kit_author_books import books, find_book
from kit_author_readers import book_title

BLURB_STATES = ("asked", "yes", "no", "maybe", "received", "approved", "declined-to-use")


def blurb_data():
    d = jload(BLURB_FILE, {"asks": []})
    d.setdefault("asks", [])
    return d


def save_blurbs(d):
    write(BLURB_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)


def blurb_find(d, title, name):
    """The ask for this book: the whole name, the start of it, or the start of a word in it ("Ada" finds
    "Dr. Ada Example")."""
    key = (name or "").strip().lower()
    mine = [a for a in d["asks"] if a["book"] == title]
    hits = [a for a in mine if a["name"].lower() == key] or \
           [a for a in mine if a["name"].lower().startswith(key)] or \
           [a for a in mine if key and re.search(r"(?<![a-z0-9])" + re.escape(key), a["name"].lower())]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise Fail(f"{name!r} matches more than one person asked for {title}")
    raise Fail(f"{name!r} wasn't asked for an endorsement of {title} (kit-author blurbs \"{title[:30]}\")")


def blurb_followup_days():
    try:
        return max(1, int(setting("BLURB_FOLLOWUP_DAYS", "14")))
    except ValueError:
        return 14


def blurb_due(d, title=None):
    """Asks with no reply after BLURB_FOLLOWUP_DAYS, and yeses with no quote by the book's blurb date (the launch
    less 60 days, or BLURB_NEEDED_BY), not followed up in that time."""
    out = []
    days = blurb_followup_days()
    for a in d["asks"]:
        if title and a["book"] != title:
            continue
        last = parse_day(a.get("followed_up") or a.get("asked") or "") or today()
        if a["state"] in ("asked", "maybe") and (today() - last).days >= days:
            out.append((a, f"no reply in {(today() - last).days} days"))
        elif a["state"] == "yes" and not a.get("quote") and (today() - last).days >= days:
            out.append((a, f"said yes; no quote in {(today() - last).days} days"))
    return out


BLURB_TEXT = {
    "ask": ("Dear {first},\n\nI'm writing to ask whether you'd consider reading {title} and, if it speaks to you, "
            "writing a short endorsement for the cover and the book's page. {role_line}I'd be glad to send you the "
            "manuscript in whatever form suits you, and I'd need the endorsement by {by}.\n\nThank you for "
            "considering it.\n\n{author}"),
    "follow-up": ("Dear {first},\n\nI wanted to follow up on my note about {title}. I know your time is precious; if "
                  "you're able to read it and write a line or two, I'd need it by {by}. If it isn't a good time, I "
                  "understand completely.\n\nWith gratitude,\n{author}"),
    "thanks": ("Dear {first},\n\nThank you so much for your endorsement of {title}. Your words mean a great deal, "
               "and I'm grateful for the time you gave the book.\n\nWith gratitude,\n{author}"),
}
TITLES = {"dr", "rev", "reverend", "pastor", "elder", "bishop", "prof", "professor", "mr", "mrs", "ms", "miss",
          "sister", "brother", "evangelist", "chaplain", "minister", "deacon", "deaconess", "apostle", "judge", "hon"}


def salutation(name):
    """"Dear Ada" for Ada Example; "Dear Dr. Example" for Dr. Ada Example (a title keeps the family name)."""
    words = name.split()
    if len(words) > 1 and words[0].lower().rstrip(".") in TITLES:
        return f"{words[0]} {words[-1]}"
    return words[0] if words else name


def blurb_draft(a, kind, by):
    custom = BLURBS / f"{kind}-template.md"
    tpl = custom.read_text(encoding="utf-8") if custom.exists() else BLURB_TEXT[kind]
    author = setting("AUTHOR_NAME") or setting("OWNER_NAME") or ""
    text = tpl.format(first=salutation(a["name"]), name=a["name"], title=a["book"], by=by,
                      role_line=(f"Your work as {a['role']} is why I thought of you. " if a.get("role") else ""),
                      author=author)
    path = BLURB_DRAFTS / f"{today().isoformat()}-{slug(a['book'], 30)}-{slug(a['name'], 30)}-{kind}.md"
    write(path, text + "\n", private=True)
    return path


def needed_by(title):
    try:
        b = find_book(books(), title)
    except Fail:
        b = {}
    if setting("BLURB_NEEDED_BY"):
        d = parse_day(setting("BLURB_NEEDED_BY"))
        if d:
            return fmt(d)
    if b.get("launch"):
        return fmt(dt.date.fromisoformat(b["launch"]) - dt.timedelta(days=60))
    return "a date we can agree on"


def cmd_blurbs(argv):
    argv = list(argv)
    o = {k: opt(argv, "--" + k) for k in ("role", "contact", "via", "date", "text", "file", "use", "kind")}
    flags = {f for f in ("draft", "yes", "no", "maybe", "approved", "thanks") if f"--{f}" in argv}
    argv = [a for a in argv if a.lstrip("-") not in flags or not a.startswith("--")]
    bad = [a for a in argv if a.startswith("--")]
    if bad:
        raise Fail(f"blurbs: unknown option {bad[0]}")
    sub = argv.pop(0) if argv and argv[0] in ("ask", "reply", "quote", "approve", "followed", "draft", "due",
                                              "remove") else ""
    d = blurb_data()
    if sub in ("ask", "reply", "quote", "approve", "followed", "draft", "remove"):
        if len(argv) < 2:
            raise Fail(f'blurbs {sub} "BOOK" "NAME"')
        title, name = book_title(argv[0]), argv[1].strip()
        if sub == "ask":
            if any(a["book"] == title and a["name"].lower() == name.lower() for a in d["asks"]):
                raise Fail(f"{name} was already asked for {title}")
            if o["via"] and o["via"] not in ("mail", "text", "letter", "call", "in-person"):
                raise Fail("--via mail, text, letter, call, or in-person")
            when = parse_day(o["date"]) if o["date"] else today()
            a = {"book": title, "name": name[:80], "role": (o["role"] or "")[:120],
                 "contact": (o["contact"] or "")[:120], "asked": when.isoformat(), "state": "asked",
                 "via": o["via"] or "", "quote": "", "followed_up": ""}
            d["asks"].append(a)
            save_blurbs(d)
            msg = f"Asked {name} for an endorsement of {title} ({fmt(when)})."
            if "draft" in flags:
                msg += f" Draft: {blurb_draft(a, 'ask', needed_by(title))} (Kit never sends it)"
            print(msg)
            return 0
        a = blurb_find(d, title, name)
        if sub == "reply":
            ans = [x for x in ("yes", "no", "maybe") if x in flags]
            if len(ans) != 1:
                raise Fail("reply needs one of --yes, --no, or --maybe")
            a["state"] = ans[0]
            a["replied"] = (parse_day(o["date"]) if o["date"] else today()).isoformat()
            save_blurbs(d)
            print(f"{a['name']} said {ans[0]} for {title}.")
            return 0
        if sub == "quote":
            text = o["text"]
            if not text and o["file"]:
                text = pathlib.Path(o["file"]).expanduser().read_text(encoding="utf-8").strip()
            if not text:
                raise Fail('quote needs --text "..." or --file FILE')
            a["quote"], a["state"], a["received"] = text[:2000], "received", today().isoformat()
            if "approved" in flags:
                a["state"], a["approved"] = "approved", today().isoformat()
            save_blurbs(d)
            print(f"Quote from {a['name']} for {title} kept ({len(text.split())} words, {a['state']}).")
            if "thanks" in flags:
                print(f"Thank-you draft: {blurb_draft(a, 'thanks', needed_by(title))} (Kit never sends it)")
            return 0
        if sub == "approve":
            if not a.get("quote"):
                raise Fail(f"no quote from {a['name']} yet (blurbs quote)")
            if o["use"] and o["use"] not in ("cover", "page", "both"):
                raise Fail("--use cover, page, or both")
            a["state"], a["approved"] = "approved", today().isoformat()
            if o["use"]:
                a["use"] = o["use"]
            save_blurbs(d)
            print(f"{a['name']}'s endorsement of {title} is approved" + (f" for the {a['use']}" if a.get("use")
                                                                          and a["use"] != "both" else
                                                                          " for the cover and the page"
                                                                          if a.get("use") else "") + ".")
            return 0
        if sub == "followed":
            a["followed_up"] = (parse_day(o["date"]) if o["date"] else today()).isoformat()
            save_blurbs(d)
            print(f"Noted: you followed up with {a['name']} on {fmt(a['followed_up'])}.")
            return 0
        if sub == "draft":
            kind = o["kind"]
            if not kind:
                fresh = (a["state"] == "asked" and not a.get("followed_up")
                         and (today() - dt.date.fromisoformat(a["asked"])).days < blurb_followup_days())
                kind = "thanks" if a.get("quote") else "ask" if fresh else "follow-up"
            if kind not in BLURB_TEXT:
                raise Fail("--kind ask, follow-up, or thanks")
            print(f"Draft: {blurb_draft(a, kind, needed_by(title))} (Kit never sends it)")
            return 0
        if sub == "remove":
            if "yes" not in flags:
                raise Fail(f"this deletes {a['name']}'s record for {title}: add --yes")
            d["asks"].remove(a)
            save_blurbs(d)
            print(f"Removed {a['name']} from {title}'s endorsements.")
            return 0
    if sub == "due":
        items = blurb_due(d, book_title(argv[0]) if argv else None)
        if not items:
            print("No endorsements to follow up.")
            return 0
        for a, why in items:
            line = f"{a['book']}: {a['name']} ({why})"
            if "draft" in flags:
                line += f"; draft {blurb_draft(a, 'follow-up', needed_by(a['book'])).name}"
            print(line)
        return 0
    if argv and not sub and argv[0] in ("list",):
        argv.pop(0)
    title = book_title(argv[0]) if argv else None
    asks = [a for a in d["asks"] if not title or a["book"] == title]
    if not asks:
        print('No endorsements asked yet: kit-author blurbs ask "BOOK" "NAME" [--role "..."] [--draft]')
        return 0
    for t in sorted({a["book"] for a in asks}):
        rows = [a for a in asks if a["book"] == t]
        n = {st: sum(1 for a in rows if a["state"] == st) for st in BLURB_STATES}
        print(f"{t}: {len(rows)} asked, {n['yes'] + n['received'] + n['approved']} yes, {n['no']} no, "
              f"{n['received'] + n['approved']} quote(s) in, {n['approved']} approved; needed by {needed_by(t)}")
        for a in sorted(rows, key=lambda a: a["asked"]):
            q = a.get("quote") or ""
            q = f'  "{q[:70]}..."' if len(q) > 70 else (f'  "{q}"' if q else "")
            print(f"  {a['name']:<28} {a['state']:<9} asked {fmt(a['asked'])}{q}")
    return 0


def blurbs_brief(mode):
    """Counts only: never a name or a quote."""
    d = blurb_data()
    lines = []
    due = blurb_due(d)
    by_book = {}
    for a, _ in due:
        by_book[a["book"]] = by_book.get(a["book"], 0) + 1
    for t, n in sorted(by_book.items()):
        lines.append(f"Endorsements, {t}: {n} to follow up. kit-author blurbs due --draft")
    if mode == "weekly":
        for t in sorted({a["book"] for a in d["asks"]} - set(by_book)):
            rows = [a for a in d["asks"] if a["book"] == t]
            got = sum(1 for a in rows if a["state"] in ("received", "approved"))
            lines.append(f"Endorsements, {t}: {got} of {len(rows)} quotes in, "
                         f"{sum(1 for a in rows if a['state'] == 'approved')} approved")
    return lines
