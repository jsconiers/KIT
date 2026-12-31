"""kit_author_books: titles, launches, and checklists (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import json
import re

import kit_read
from kit_author_base import BOOKS, CHECKLIST, Fail, LAUNCH, STATUSES, fmt, jload, opt, parse_day, today, write

def books():
    d = jload(BOOKS, {"books": []})
    d.setdefault("books", [])
    return d


def save_books(d):
    write(BOOKS, json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def find_book(d, title):
    key = (title or "").strip().lower()
    if not key:
        raise Fail("which book? Give its title (or the start of it)")
    hits = [b for b in d["books"] if b["title"].lower() == key] or \
           [b for b in d["books"] if b["title"].lower().startswith(key)] or \
           [b for b in d["books"] if key in b["title"].lower()]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise Fail(f"{title!r} fits more than one book: " + "; ".join(b["title"] for b in hits))
    raise Fail(f"no book {title!r} (kit-author books)")


def launch_items():
    """The launch checklist: yours from author/launch-checklist.json when it has any items, else the usual one."""
    data = kit_read.json_file(CHECKLIST, None, expect=None).data      # only read here, never saved: a damaged one means the usual list
    items = []
    for x in data if isinstance(data, list) else []:
        if isinstance(x, dict):
            o, t = x.get("offset"), x.get("item")
        elif isinstance(x, list) and len(x) == 2:
            o, t = x
        else:
            continue
        if isinstance(o, int) and not isinstance(o, bool) and -3650 <= o <= 3650 and isinstance(t, str) and t.strip():
            items.append((o, t.strip()[:200]))
    return items or list(LAUNCH)


def checklist(b):
    """[(n, offset, item, due date or None, done)] for the book's launch."""
    launch = dt.date.fromisoformat(b["launch"]) if b.get("launch") else None
    items = launch_items() + [(x["offset"], x["item"]) for x in b.get("extra", [])]
    items.sort(key=lambda x: x[0])
    done = b.get("done", {})
    return [(n, o, t, (launch + dt.timedelta(days=o)) if launch else None, done.get(t))
            for n, (o, t) in enumerate(items, 1)]


def cmd_book(argv):
    argv = list(argv)
    sub = argv.pop(0) if argv else ""
    series, launch, formats = opt(argv, "--series"), opt(argv, "--launch"), opt(argv, "--formats")
    platform, status = opt(argv, "--platform"), opt(argv, "--status")
    edition, language = opt(argv, "--edition"), opt(argv, "--language")
    d = books()
    if sub == "add":
        title = " ".join(argv).strip()
        if not title:
            raise Fail('kit-author book add "TITLE" [--series S] [--launch DATE]')
        if any(b["title"].lower() == title.lower() for b in d["books"]):
            raise Fail(f"{title} is already on the list")
        if platform and platform.lower() not in ("kdp", "ingramspark", "both"):
            raise Fail("--platform is kdp, ingramspark, or both")
        b = {"title": title[:200], "series": (series or "").strip(), "status": "production" if launch else "writing",
             "launch": parse_day(launch).isoformat() if launch else "",
             "formats": [f.strip().lower() for f in (formats or "ebook,paperback").split(",") if f.strip()],
             "platform": (platform or "kdp").lower(), "done": {}, "extra": []}
        d["books"].append(b)
        save_books(d)
        print(f"Added {b['title']}" + (f" ({b['series']})" if b["series"] else "") +
              (f", launching {fmt(b['launch'])}: kit-author launch \"{b['title'][:30]}\"" if b["launch"] else "."))
        return 0
    if sub == "set":
        b = find_book(d, " ".join(argv))
        if launch:
            b["launch"] = parse_day(launch).isoformat()
        if series is not None:
            b["series"] = series.strip()
        if status:
            if status.lower() not in STATUSES:
                raise Fail(f"--status is one of: {', '.join(STATUSES)}")
            b["status"] = status.lower()
        if formats:
            b["formats"] = [f.strip().lower() for f in formats.split(",") if f.strip()]
        if edition is not None:
            b["edition"] = edition.strip()[:60]
        if language is not None:
            b["language"] = language.strip()[:40]
        save_books(d)
        print(f"{b['title']}: {b['status']}" + (f", launching {fmt(b['launch'])}" if b.get("launch") else "") + ".")
        return 0
    raise Fail('kit-author book add "TITLE" ... | book set "TITLE" ...')


def cmd_books(argv):
    d = books()
    if not d["books"]:
        print('No books yet: kit-author book add "TITLE" --series S --launch DATE')
        return 0
    for b in sorted(d["books"], key=lambda b: (b.get("launch") or "9999", b["title"])):
        cl = checklist(b)
        done = sum(1 for x in cl if x[4])
        print(f"{b['title']}" + (f" [{b['series']}]" if b.get("series") else "") + f": {b['status']}"
              + (f", launch {fmt(b['launch'])}" if b.get("launch") else "") + f"; launch checklist {done} of {len(cl)}")
    return 0


def cmd_launch(argv):
    argv = list(argv)
    offset = opt(argv, "--offset")
    d = books()
    for verb in ("done", "undo", "add"):
        if verb in argv:
            i = argv.index(verb)
            b = find_book(d, " ".join(argv[:i]))
            rest = argv[i + 1:]
            cl = checklist(b)
            if verb == "add":
                item = " ".join(rest).strip()
                if not item or offset is None or not re.fullmatch(r"-?\d+", offset):
                    raise Fail('kit-author launch "TITLE" add "ITEM" --offset -14 (days from the launch)')
                if any(c[2].lower() == item[:200].lower() for c in cl):      # done is kept by an item's words (1.10): two alike were ticked together
                    raise Fail(f"{item[:200]} is on the checklist already: word this one differently")
                b.setdefault("extra", []).append({"item": item[:200], "offset": int(offset)})
                save_books(d)
                print(f"Added to {b['title']}'s launch: {item} ({int(offset):+d} days).")
                return 0
            if not rest:
                raise Fail(f'kit-author launch "TITLE" {verb} N...')
            names = []
            for n in rest:
                if not n.isdigit() or not 1 <= int(n) <= len(cl):
                    raise Fail(f"the checklist has items 1 to {len(cl)}")
                item = cl[int(n) - 1][2]
                if verb == "done":
                    b.setdefault("done", {})[item] = today().isoformat()
                else:
                    b.get("done", {}).pop(item, None)
                names.append(item)
            save_books(d)
            print(("Done: " if verb == "done" else "Not done: ") + "; ".join(names))
            return 0
    b = find_book(d, " ".join(argv))
    print(f"Launch: {b['title']}" + (f", {fmt(b['launch'])}" if b.get("launch") else " (no launch date yet: kit-author "
                                                                                       "book set TITLE --launch DATE)"))
    for n, o, item, due, done in checklist(b):
        mark = "x" if done else ("!" if due and due < today() else " ")
        print(f"{n:>3}. [{mark}] {item}" + (f" ({fmt(due)}, {o:+d} days)" if due else f" ({o:+d} days)")
              + (f" done {fmt(done)}" if done else ""))
    return 0
