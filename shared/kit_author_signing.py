"""kit_author_signing: the recording studio's pace and a signing table's stock (kit-author studio, sign; out of kit_author_rights in 1.9.7). Its commands and files are kit-author's."""
import json
import math
import re
import sys

from kit_author_base import (
    SHARED_CODE, DIR, Fail, fmt, jload, opt, slug, today, write,
)
from kit_author_books import books, find_book
from kit_author_audio import manuscripts, read_text, the_manuscript


SIGNING = DIR / "signing"
SIGN_FILE = SIGNING / "signing.json"
STUDIO = DIR / "audio" / "pace.json"


def _length(text):
    """Minutes from "4:05" (minutes and seconds), "4m30s", "12 min", or "1h 10m"."""
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(\d+):([0-5]\d)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*h[a-z]*)?\s*(?:(\d+(?:\.\d+)?)\s*m[a-z]*)?\s*(?:(\d+)\s*s[a-z]*)?", s)
    n = sum(float(x or 0) * k for x, k in zip(m.groups(), (60, 1, 1 / 60))) if m and any(m.groups()) else 0
    if n <= 0:
        raise Fail(f"not a length of time: {text!r} (like 4:05, 12m, or 1h 10m)")
    return n


def _share(text, name, top):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", (text or "").strip())
    if not m or float(m.group(1)) > top:
        raise Fail(f"{name} is a percentage from 0 to {top}")
    return float(m.group(1)) / 100


def cmd_studio(argv):
    argv = list(argv)
    sample, words, took = opt(argv, "--sample"), opt(argv, "--words"), opt(argv, "--took")
    retakes, rest, every = opt(argv, "--retakes"), opt(argv, "--break"), opt(argv, "--every")
    session, file, milestone = opt(argv, "--session"), opt(argv, "--file"), opt(argv, "--milestone")
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if not argv:
        raise Fail('studio "TITLE" (--sample FILE | --words N) --took 4:05 [--retakes 25%] [--break 10m --every 50m]')
    b = find_book(books(), " ".join(argv))
    km = manuscripts()
    kept = jload(STUDIO, {})
    if took:
        if sample:
            n = len(km.words(read_text(sample)))
        elif words and words.replace(",", "").isdigit():
            n = int(words.replace(",", ""))
        else:
            raise Fail("--took needs what was read: --sample FILE, or --words N")
        if n < 100:
            raise Fail(f"{n} words is too short a sample: read for three minutes or more")
        kept = {**kept, "wpm": round(n / _length(took), 1), "words": n, "took": took, "day": today().isoformat()}
    elif sample or words:
        raise Fail("how long did the sample take? --took 4:05")
    for key, val, get in (("retakes", retakes, lambda v: _share(v, "--retakes", 400)), ("break", rest, _length),
                          ("every", every, _length)):
        if val:
            kept[key] = get(val)
    if not kept.get("wpm"):
        raise Fail("no reading pace yet: read a page or two aloud, then --sample FILE --took 4:05")
    if not 60 <= kept["wpm"] <= 260:
        raise Fail(f"{kept['wpm']:.0f} words a minute isn't a reading pace: check the words and the time")
    paras, name = the_manuscript(b, file, milestone)
    per = {}
    for chapter, _n, text in paras:
        per[chapter] = per.get(chapter, 0) + len(km.words(text))
    write(STUDIO, json.dumps(kept, indent=1) + "\n", private=True)
    again, pause, run = kept.get("retakes", 0.25), kept.get("break", 10), kept.get("every", 50)
    rows, breaks = [], lambda m: pause * max(0, math.ceil(m / run - 1e-9) - 1)  # noqa: E731
    for chapter, n in per.items():
        read = n / kept["wpm"]
        rows.append({"chapter": chapter, "words": n, "finished": read, "retakes": read * again,
                     "breaks": breaks(read * (1 + again))})
    hm = lambda m: f"{int(round(m)) // 60}h {int(round(m)) % 60:02d}m" if round(m) >= 60 else f"{int(round(m))}m"  # noqa: E731
    total = {k: sum(r[k] for r in rows) for k in ("words", "finished", "retakes")}
    long = _length(session) if session else 0
    work = total["finished"] + total["retakes"]
    if as_json:
        print(json.dumps({"wpm": kept["wpm"], "chapters": rows, "total": total}, indent=1, ensure_ascii=False))
        return 0
    print(f"{b['title']}: studio time from {name}, at {kept['wpm']:.0f} words a minute ({kept['words']:,} words in "
          f"{kept['took']}, {fmt(kept['day'])}).")
    for r in rows:
        print(f"  {r['chapter']}: {r['words']:,} words; finished {hm(r['finished'])}, retakes {hm(r['retakes'])}"
              + (f", breaks {hm(r['breaks'])}" if r["breaks"] else "")
              + f": {hm(r['finished'] + r['retakes'] + r['breaks'])}")
    print(f"The book: {total['words']:,} words, about {hm(total['finished'])} finished, {hm(total['retakes'])} of "
          f"retakes ({again:.0%}), and a {hm(pause)} break after every {hm(run)}.")
    if long:
        useful = long - breaks(long)
        print(f"In sessions of {hm(long)}: about {math.ceil(work / max(1, useful))}.")
    print("Setting up, editing, and mastering aren't in it. After the first chapter, give its own time for a better pace.")
    return 0


def sign_data():
    d = jload(SIGN_FILE, {})
    for key in ("used", "mine"):
        d.setdefault(key, [])
    return d


def cmd_sign(argv):
    sys.path.insert(0, str(SHARED_CODE))
    import kit_inscribe as ki
    argv, d = list(argv), sign_data()
    who, length, about = opt(argv, "--for"), opt(argv, "--length"), opt(argv, "--about", "")
    event, use, n = opt(argv, "--at"), opt(argv, "--use"), opt(argv, "--choices", "4")
    ref = None
    if "--verse" in argv:
        i = argv.index("--verse")
        ref = argv[i + 1] if i + 1 < len(argv) and re.search(r"\d+:\d+", argv[i + 1]) else ""
        del argv[i:i + (2 if ref else 1)]
    kind = ki.who_is(who) if who else None
    if who and not kind:
        raise Fail(f"--for is one of: {', '.join(ki.WHO)}")
    if length and length not in ki.LENGTHS:
        raise Fail("--length is line, short, or half")
    if argv[:1] == ["mine"]:
        if argv[1:2] == ["add"] and len(argv) == 3:
            text = argv[2].strip()
            d["mine"].append({"text": text, "who": kind or "", "length": length or ("line" if len(text.split()) < 14 else "short")})
            write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
            print(f"Kept as yours ({len(d['mine'])}); it comes up first.")
        elif argv[1:2] == ["remove"] and len(argv) == 3 and argv[2].isdigit() and 1 <= int(argv[2]) <= len(d["mine"]):
            print(f"Removed: {d['mine'].pop(int(argv[2]) - 1)['text']}")
            write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        elif len(argv) == 1:
            for i, m in enumerate(d["mine"], 1):
                print(f"{i}. ({m.get('who') or 'anyone'}, {m['length']}) {m['text']}")
            if not d["mine"]:
                print('None yet: sign mine add "TEXT" [--for WHO] [--length line|short|half]')
        else:
            raise Fail('sign mine | sign mine add "TEXT" [--for WHO] [--length L] | sign mine remove N')
        return 0
    if not argv:
        if not d["used"]:
            raise Fail('sign "TITLE" "NAME" [--for WHO] [--length line|short|half] [--about "..."] [--verse [REF]]')
        for u in d["used"][-20:]:
            print(f"{fmt(u['day'])}  {u['book']}: {u['name'] or '(no name)'}, {ki.WHO[u['who']][0]}" + (f", {u['at']}" if u.get("at") else ""))
        return 0
    b = find_book(books(), argv[0])
    if argv[1:] == ["card"]:
        out = SIGNING / f"messages-{slug(b['title'], 40)}.html"
        write(out, ki.cards(b["title"], d["mine"]), private=True)
        print(f"Saved: {out}\nIt works with no connection: open it on a phone, or print it. It has no one's name in it.")
        return 0
    name = " ".join(" ".join(argv[1:]).split())
    kind, length = kind or "reader", length or "short"
    if not n.isdigit() or not 1 <= int(n) <= 12:
        raise Fail("--choices is a number from 1 to 12")
    today_s = today().isoformat()
    here = [u["id"] for u in reversed(d["used"]) if u.get("at", "") == event] if event else \
        [u["id"] for u in reversed(d["used"]) if u["day"] == today_s]
    rest = [u["id"] for u in reversed(d["used"]) if u["id"] not in here]
    verse = None
    if ref is not None:
        verse = next(((r, w) for r, w in ki.VERSES if ref and r.lower() == ref.lower()), (ref, "") if ref else ki.VERSES[len(d["used"]) % len(ki.VERSES)])
    got = ki.choices(kind, length, b["title"], name, about, verse, d["mine"], list(dict.fromkeys(here + rest)), int(n) if not use else 99)
    if use:
        hit = next((g for g in got if g["id"] == use), None)
        if not hit:
            raise Fail(f"no message {use} for that person and length")
        d["used"].append({"id": use, "book": b["title"], "name": name, "who": kind, "day": today_s, **({"at": event} if event else {})})
        write(SIGN_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        print("Kept: it won't come up again until the others have.")
        return 0
    if name:
        print(f"Check the spelling:  {ki.spelled(name)}\n")
    for i, g in enumerate(got, 1):
        print(f"{i}. [{g['id']}]" + (" (yours)" if g["own"] else "") + (" (used before)" if g["id"] in here + rest else ""))
        print("\n".join("   " + ln if ln else "" for ln in g["text"].splitlines()) + "\n")
    if verse and not verse[1]:
        print(f"Look up {verse[0]} and write the words yourself: Kit has only a few verses.")
    print('You write it and sign it. To keep it from coming up again, run the same command with --use ID.')
    return 0
