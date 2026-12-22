"""kit_author_readers: the advance reader team (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import csv
import datetime as dt
import json

from kit_author_base import (
    FORMATS, Fail, READERS, REQUESTS, TEAM, WHERE, fmt, jload, opt, parse_day, setting, slug, today, write,
)
from kit_author_books import books, find_book

REQUEST = """Hi {first},

Thank you for reading an advance copy of {title}. If you have a few minutes now that it's out, an honest review
{where} helps more than you'd think: a sentence or two is plenty, and you don't have to like everything.
{link}
Thank you for being on the reader team.

{author}
"""


def team():
    d = jload(TEAM, {"readers": []})
    d.setdefault("readers", [])
    return d


def save_team(d):
    write(TEAM, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)


def find_reader(d, name):
    key = (name or "").strip().lower()
    if not key:
        raise Fail("which reader? Give their name (or the start of it)")
    hits = [r for r in d["readers"] if r["name"].lower() == key] or \
           [r for r in d["readers"] if r["name"].lower().startswith(key)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise Fail(f"{name!r} fits more than one reader: " + "; ".join(r["name"] for r in hits))
    raise Fail(f"no reader {name!r} on the team (kit-author readers)")


def book_title(title):
    """The book's title as kit-author knows it, or as given when it isn't one of the books yet."""
    try:
        return find_book(books(), title)["title"]
    except Fail:
        if not (title or "").strip():
            raise
        return title.strip()


def reader_state(r, title):
    return r.get("books", {}).get(title)


def waiting(d, title, nudge_days):
    """Readers who got TITLE, haven't reviewed it, and weren't asked in the last NUDGE_DAYS days."""
    out = []
    for r in d["readers"]:
        st = reader_state(r, title)
        if not st or st.get("reviewed") or r.get("paused"):
            continue
        asked = max(st.get("asked", []) or [""])
        if asked and (today() - dt.date.fromisoformat(asked)).days < nudge_days:
            continue
        out.append(r)
    return out


def team_titles(d):
    return sorted({t for r in d["readers"] for t in r.get("books", {})})


def nudge_days():
    try:
        return max(1, min(90, int(setting("READER_NUDGE_DAYS", "7"))))
    except ValueError:
        return 7


def cmd_readers(argv):
    argv = list(argv)
    sub = argv.pop(0) if argv and not argv[0].startswith("--") else ""
    d = team()
    if sub == "":
        if not d["readers"]:
            print('No reader team yet: kit-author readers add "NAME" [--contact EMAIL]')
            return 0
        print(f"Reader team: {len(d['readers'])} reader(s)")
        for title in team_titles(d):
            got = [r for r in d["readers"] if reader_state(r, title)]
            rev = [r for r in got if reader_state(r, title).get("reviewed")]
            print(f"  {title}: {len(got)} copies out, {len(rev)} review(s) in, "
                  f"{len(waiting(d, title, nudge_days()))} to ask")
        for r in sorted(d["readers"], key=lambda r: r["name"].lower()):
            bk = r.get("books", {})
            print(f"  {r['name']}" + (" (paused)" if r.get("paused") else "") +
                  (f": {len(bk)} book(s), {sum(1 for x in bk.values() if x.get('reviewed'))} reviewed" if bk else ""))
        return 0
    if sub == "add":
        contact, note = opt(argv, "--contact", ""), opt(argv, "--note", "")
        name = " ".join(argv).strip()
        if not name:
            raise Fail('readers add "NAME" [--contact EMAIL or phone] [--note TEXT]')
        if any(r["name"].lower() == name.lower() for r in d["readers"]):
            raise Fail(f"{name} is already on the team")
        d["readers"].append({"name": name[:80], "contact": contact[:120], "note": note[:200],
                             "joined": today().isoformat(), "books": {}})
        save_team(d)
        print(f"Added {name} to the reader team ({len(d['readers'])} now).")
        return 0
    if sub == "import":
        if not argv:
            raise Fail("readers import FILE.csv (columns: name, and email or contact)")
        added = 0
        with open(argv[0], newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
                name = row.get("name") or " ".join(x for x in (row.get("first name"), row.get("last name")) if x)
                if not name or any(r["name"].lower() == name.lower() for r in d["readers"]):
                    continue
                d["readers"].append({"name": name[:80], "contact": (row.get("email") or row.get("contact")
                                                                    or row.get("phone") or "")[:120],
                                     "note": "", "joined": today().isoformat(), "books": {}})
                added += 1
        save_team(d)
        print(f"Imported {added} reader(s); the team has {len(d['readers'])}.")
        return 0
    if sub in ("remove", "pause", "resume"):
        yes = "--yes" in argv
        argv = [a for a in argv if a != "--yes"]
        r = find_reader(d, " ".join(argv))
        if sub == "remove":
            if not yes:
                print(f"This takes {r['name']} and their record off the team. Add --yes to do it.")
                return 1
            d["readers"].remove(r)
            print(f"Removed {r['name']}.")
        else:
            r["paused"] = sub == "pause"
            print(f"{r['name']}: {'paused (no copies or requests)' if r['paused'] else 'back on the team'}.")
        save_team(d)
        return 0
    if sub in ("sent", "reviewed", "unreviewed"):
        if len(argv) < 2:
            raise Fail(f'readers {sub} "BOOK" NAME... ' + ("[--format ebook|paperback|...] [--date D]" if sub == "sent"
                                                          else "[--where amazon|goodreads|...] [--date D]"))
        fmt_, where, day = opt(argv, "--format", "ebook"), opt(argv, "--where", ""), parse_day(opt(argv, "--date", ""))
        if fmt_ not in FORMATS:
            raise Fail("--format is one of " + ", ".join(FORMATS))
        if where and where not in WHERE:
            raise Fail("--where is one of " + ", ".join(WHERE))
        title = book_title(argv[0])
        names = argv[1:]
        if names == ["all"]:
            rs = [r for r in d["readers"] if not r.get("paused")] if sub == "sent" else \
                 [r for r in d["readers"] if reader_state(r, title)]
        else:
            rs = [find_reader(d, n) for n in names]
        for r in rs:
            st = r.setdefault("books", {}).get(title)
            if sub == "sent":
                r["books"][title] = dict(st or {}, sent=day.isoformat(), format=fmt_)
            elif not st:
                raise Fail(f"{r['name']} hasn't been sent {title} (readers sent first)")
            elif sub == "reviewed":
                st.update(reviewed=day.isoformat(), where=where or st.get("where", ""))
            else:
                st.pop("reviewed", None)
        save_team(d)
        what = {"sent": f"sent {title} ({fmt_})", "reviewed": f"reviewed {title}" + (f" on {where}" if where else ""),
                "unreviewed": f"no review of {title} yet"}[sub]
        print(f"{len(rs)} reader(s) marked {what}.")
        return 0
    if sub == "status":
        if not argv:
            raise Fail('readers status "BOOK"')
        title = book_title(argv[0])
        got = [r for r in d["readers"] if reader_state(r, title)]
        if not got:
            print(f"No advance copies of {title} out yet (readers sent \"{title[:40]}\" NAME...).")
            return 0
        rev = [r for r in got if reader_state(r, title).get("reviewed")]
        print(f"{title}: {len(got)} copies out, {len(rev)} review(s) in")
        for r in sorted(got, key=lambda r: r["name"].lower()):
            st = reader_state(r, title)
            state = (f"reviewed {fmt(st['reviewed'])}" + (f" on {st['where']}" if st.get("where") else "")
                     if st.get("reviewed") else f"sent {fmt(st['sent'])}" +
                     (f", asked {len(st['asked'])} time(s), last {fmt(max(st['asked']))}" if st.get("asked") else ""))
            print(f"  {r['name']}: {state}")
        return 0
    if sub == "ask":
        if not argv:
            raise Fail('readers ask "BOOK" [--who NAME,NAME] [--link URL] [--where amazon] [--all]')
        who, link, where = opt(argv, "--who", ""), opt(argv, "--link", ""), opt(argv, "--where", "")
        every = "--all" in argv
        argv = [a for a in argv if a != "--all"]
        title = book_title(argv[0])
        if who:
            rs = [find_reader(d, n) for n in who.split(",") if n.strip()]
            rs = [r for r in rs if reader_state(r, title) and not reader_state(r, title).get("reviewed")]
        else:
            rs = waiting(d, title, 0 if every else nudge_days())
        if not rs:
            print(f"Nobody to ask about {title}: every reader who got it has reviewed it or was asked in the last "
                  f"{nudge_days()} days (--all asks them again).")
            return 0
        tmpl = REQUEST
        custom = READERS / "request-template.md"
        if custom.exists():
            tmpl = custom.read_text(encoding="utf-8", errors="replace")
        author = setting("AUTHOR_NAME") or setting("OWNER_NAME") or ""
        place = {"amazon": "on Amazon", "goodreads": "on Goodreads", "bookbub": "on BookBub"}.get(where, "where you "
                                                                                                  "buy books")
        out = [f"# Review requests: {title}", "",
               f"Drafts only: Kit never sends these. {len(rs)} reader(s), drafted {fmt(today())}.", ""]
        for r in sorted(rs, key=lambda r: r["name"].lower()):
            body = tmpl
            for k, v in {"first": r["name"].split()[0], "name": r["name"], "title": title, "link": link,
                         "where": place, "author": author}.items():
                body = body.replace("{" + k + "}", v)
            out += [f"## To {r['name']}" + (f" <{r['contact']}>" if r.get("contact") else ""), "", body.strip(), ""]
            reader_state(r, title).setdefault("asked", []).append(today().isoformat())
        path = REQUESTS / f"{slug(title)}-{today().isoformat()}.md"
        write(path, "\n".join(out), private=True)
        save_team(d)
        print(f"Drafted {len(rs)} review request(s) in {path} (never sent; copy them into your mail or texts).")
        return 0
    raise Fail("readers [add|import|remove|pause|resume|sent|reviewed|unreviewed|status|ask] (kit-author help)")


def readers_brief(mode):
    """Counts only: never a reader's name or contact."""
    d = team()
    lines = []
    for title in team_titles(d):
        got = [r for r in d["readers"] if reader_state(r, title)]
        rev = sum(1 for r in got if reader_state(r, title).get("reviewed"))
        ask = len(waiting(d, title, nudge_days()))
        try:
            b = find_book(books(), title)
        except Fail:
            b = {}
        launched = bool(b.get("launch")) and b["launch"] <= today().isoformat()
        if ask and launched:
            lines.append(f"Reader team, {title}: {ask} to ask for a review ({rev} of {len(got)} in). "
                         f"kit-author readers ask \"{title[:40]}\"")
        elif mode == "weekly" and got:
            lines.append(f"Reader team, {title}: {len(got)} copies out, {rev} review(s) in")
    return lines
