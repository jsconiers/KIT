"""kit_desk: what Kit's small desks share (1.9.1): reading a command's words, a day from what you typed, one way to run a
command and say what went wrong, drafts, and a page to print.

  opt(argv, "--name", default)   takes the option and its value out of ARGV; flag(argv, "--x") takes a switch out;
                                 many(argv, "--file") takes every one; done(argv) refuses what's left over
  day_of(text)                   today, tomorrow, yesterday, a weekday (the next one), or a date; one with no year is the
                                 next one, or the last one with past=True
  run(prog, doc, cmds, default, argv)   the command's main(): --help, an unknown word, and a Fail said plainly
  call(prog, fn, argv)           one function the same way, for a command that has its own main()
  page(title, body)              a whole page to print: large text, no color needed, nothing loaded from anywhere
  draft(kit, name, text)         briefs/drafts/NAME.md, never over one you've changed; its place in Kit's folder

Standard library only. Works the same on macOS and Windows.
"""
import datetime as dt
import html
import os
import pathlib
import re
import sys

import kit_daily as kd
import kit_ledger

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
CODEWORDS = re.compile(r"(?i)\b(?:pass(?:word|code|phrase)|pin|alarm code|gate code|door code|code|combination)\b(?:\s+(?:is|=)|\s*[:=])?\s*#?\d{3,}"
                    r"|\b(?:password|passphrase)\b\s*(?:is|[:=])\s*\S+")


class Fail(Exception):
    pass


def kit():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def opt(argv, name, default=None):
    if name not in argv:
        return default
    i = argv.index(name)
    if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
        raise Fail(f"{name} needs a value")
    v = argv[i + 1]
    del argv[i:i + 2]
    return v


def many(argv, name):
    out = []
    while name in argv:
        out.append(opt(argv, name))
    return out


def flag(argv, name):
    had = name in argv
    while name in argv:
        argv.remove(name)
    return had


def done(argv, usage):
    if argv:
        raise Fail(f"not sure what {' '.join(argv)!r} is ({usage})")


def number(text, what, low=0, high=None, whole=False):
    try:
        n = float(str(text).replace(",", "").lstrip("$"))
    except ValueError:
        raise Fail(f"{what} is a number, not {text!r}")
    if n != n or n in (float("inf"), float("-inf")) or n < low or high is not None and n > high or whole and n != int(n):
        raise Fail(f"{what} is {'a whole number ' if whole else ''}from {low:g}" + (f" to {high:g}" if high is not None else " up"))
    return int(n) if whole else n


def day_of(text, past=False):
    s, t = (text or "").strip().lower(), kd.today()
    if s in ("today", "tomorrow", "yesterday"):
        return t + dt.timedelta(days={"today": 0, "tomorrow": 1, "yesterday": -1}[s])
    if len(s) >= 3 and any(d.startswith(s) for d in DAYS):
        want = next(i for i, d in enumerate(DAYS) if d.startswith(s))
        return t - dt.timedelta(days=(t.weekday() - want) % 7) if past else t + dt.timedelta(days=(want - t.weekday()) % 7)
    d = kd.parse_date(s.title())
    if d:
        return d
    for f in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    years = (t.year, t.year - 1, t.year - 2, t.year - 3, t.year - 4) if past else tuple(range(t.year, t.year + 9))
    for f in ("%m/%d", "%d-%b", "%d %b", "%b %d", "%B %d"):
        for y in years:                       # 29 February finds the next (or the last) leap year
            try:
                d = dt.datetime.strptime(f"{s} {y}", f + " %Y").date()
            except ValueError:
                continue
            if (d <= t) if past else (d >= t):
                return d
    raise Fail(f"not a date: {text!r} (like 14-Jan-2027, 01/14, Friday, or tomorrow)")


def no_secret(*texts):
    for t in texts:
        if t and CODEWORDS.search(t):
            raise Fail("that looks like a code or a password. Kit doesn't keep those here: say who has it, or where to ask")


def call(prog, fn, argv):
    try:
        return fn(list(argv)) or 0
    except (Fail, kit_ledger.LedgerError) as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - a command's own Fail or Stop is said the same way; anything else is a bug, and shown
        if type(e).__name__ not in ("Fail", "Stop"):
            raise
        print(f"{prog}: {e}", file=sys.stderr)
        return 1


def run(prog, doc, cmds, default, argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    argv = list(argv)
    if argv and argv[0] in ("-h", "--help", "help"):
        print(doc)
        return 0
    if not argv or argv[0].startswith("--"):
        return call(prog, default, argv)
    if argv[0] not in cmds:
        print(f"{prog}: no command {argv[0]!r} ({prog} --help)", file=sys.stderr)
        return 2
    return call(prog, cmds[argv[0]], argv[1:])


def load(path, desk, default, write=False):
    d = kit_ledger.load(path, {}, desk=desk, for_update=write)
    for k, v in default.items():
        d.setdefault(k, type(v)(v))
    return d


def save(path, d, desk):
    path = pathlib.Path(path)
    if not path.parent.exists():
        path.parent.mkdir(parents=True, mode=0o700 if os.name != "nt" else 0o777)
    kit_ledger.save(path, d, desk=desk)


def find(rows, key, what, field="name"):
    """The one row named KEY: its number (from 1), its id, its whole name, or the start of or words in it."""
    k = " ".join(str(key or "").lower().split())
    if not k:
        raise Fail(f"which {what}?")
    if k.isdigit() and 1 <= int(k) <= len(rows):
        return rows[int(k) - 1]
    for test in (lambda r: str(r.get("id", "")).lower() == k, lambda r: r[field].lower() == k,
                 lambda r: r[field].lower().startswith(k), lambda r: k in r[field].lower()):
        hits = [r for r in rows if test(r)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise Fail(f"{key!r} fits more than one {what}: " + "; ".join(r[field] for r in hits[:6]))
    raise Fail(f"no {what} {key!r}")


def esc(s):
    return html.escape(str(s), quote=True)


CSS = """body{font:17px/1.5 Georgia,serif;color:#111;background:#fff;max-width:48rem;margin:2rem auto;padding:0 1.2rem}
h1{font-size:1.7rem;line-height:1.2;margin:0 0 .3rem}h2{font-size:1.2rem;margin:1.5rem 0 .4rem;border-bottom:1px solid #767676}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #767676;padding:.35rem .5rem;text-align:left;vertical-align:top}
ul,ol{padding-left:1.4rem}li{margin:.25rem 0}img{max-width:100%;height:auto}.small{font-size:.88rem;color:#444}
.card{break-inside:avoid;border:1px solid #767676;padding:.6rem .9rem;margin:.8rem 0}
@media print{body{margin:0;max-width:none;font-size:12pt}}"""


def page(title, body, css=""):
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{esc(title)}</title><style>{CSS}{css}</style></head>\n<body><main><h1>{esc(title)}</h1>\n{body}\n</main></body></html>\n")


def write_private(path, text):
    path = pathlib.Path(path)
    if not path.parent.exists():
        path.parent.mkdir(parents=True, mode=0o700 if os.name != "nt" else 0o777)
    kit_ledger.write_text(path, text, keep_previous=False)
    return path


def draft(name, text):
    import kit_drafts
    p = kit() / "briefs" / "drafts" / f"{name}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    return kit_drafts.save(kit(), p, text).relative_to(kit())


def plural(n, one, many_=None):
    return f"{n} {one if n == 1 else many_ or one + 's'}"
