"""kit_author_overview: the overview and the print and audio checks (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import os
import pathlib
import sys

from kit_author_base import SHARED_CODE, BIBLES, DIR, Fail, PRINT, fmt, opt, slug, today, write
from kit_author_books import books, checklist
from kit_author_royalties import ledger, other_money

def cmd_overview(argv):
    d = books()
    coming = [b for b in d["books"] if b.get("launch") and b["launch"] >= (today() - dt.timedelta(days=30)).isoformat()]
    for b in sorted(coming, key=lambda b: b["launch"]):
        open_ = [x for x in checklist(b) if not x[4]]
        nxt = open_[0] if open_ else None
        print(f"Launch {fmt(b['launch'])}: {b['title']}" + (f"; next: {nxt[2]} ({fmt(nxt[3])})" if nxt and nxt[3] else
                                                            "; the checklist is done"))
    if not coming:
        print('No launches coming: kit-author book add "TITLE" --launch DATE')
    have = sorted(p.stem for p in BIBLES.glob("*.json")) if BIBLES.is_dir() else []
    if have:
        print("Series bibles: " + ", ".join(have))
    last = (today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    month = [r for r in ledger()["rows"] if r["month"] == last]
    rows = [r for r in month if r["currency"] == "USD"]
    if month:
        print(f"Royalties, {dt.datetime.strptime(last, '%Y-%m'):%B}: ${sum(r['royalty'] for r in rows):,.2f} on "
              f"{sum(r['units'] for r in rows if r['format'] != 'kenp pages'):,.0f} units" + other_money(month))
    return 0


def cmd_audiocheck(argv):
    """kit-author audiocheck (1.8.42): kit_audiocheck over the files or folder named."""
    sys.path.insert(0, str(SHARED_CODE))
    import kit_audiocheck as ac
    argv = list(argv)
    as_json, save = "--json" in argv, "--write" in argv
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        raise Fail("audiocheck FILE...|FOLDER [--json] [--write]: the audiobook's MP3s (or WAV masters), or the "
                   "folder they're in")
    try:
        rep = ac.check(files)
    except ac.Fail as e:
        raise Fail(str(e))
    text = ac.render(rep)
    print(ac.as_json(rep) if as_json else text)
    if save:
        first = pathlib.Path(os.path.expanduser(files[0]))
        name = f"{slug(first.stem if first.is_file() else first.name) or 'audiobook'}-{today().isoformat()}.md"
        out = DIR / "audio" / name
        write(out, f"# Audiobook check: {first.name}\n\n```\n{text}\n```\n")
        if not as_json:
            print(f"Saved: {out}")
    return 1 if rep["fails"] else 0


def cmd_printcheck(argv):
    sys.path.insert(0, str(SHARED_CODE))
    import kit_printcheck as pc
    argv = list(argv)
    as_json, save, hard = "--json" in argv, "--write" in argv, "--hardcover" in argv
    trim, paper = opt(argv, "--trim"), opt(argv, "--paper", "white")
    target, cover = opt(argv, "--for", "both"), opt(argv, "--cover")
    files = [a for a in argv if not a.startswith("--")]
    if len(files) != 1:
        raise Fail("printcheck FILE.pdf [--trim 6x9] [--paper white|cream|groundwood|standard-color|premium-color] "
                   "[--for kdp|ingramspark|both] [--hardcover] [--cover COVER.pdf] [--json] [--write]")
    try:
        rep = pc.check(os.path.expanduser(files[0]), trim=trim, paper=paper, target=target, hardcover=hard,
                       cover=os.path.expanduser(cover) if cover else None)
    except pc.Fail as e:
        raise Fail(str(e))
    print(pc.as_json(rep) if as_json else pc.render(rep))
    if save:
        name = f"{slug(pathlib.Path(files[0]).stem)}-{today().isoformat()}.md"
        out = PRINT / name
        write(out, f"# Print check: {rep['file']}\n\n" + pc.render(rep) + "\n")
        if not as_json:
            print(f"Saved: {out}")
    return 1 if rep["fails"] else 0
