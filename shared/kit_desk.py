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
import html
import os
import pathlib
import re
import sys

import kit_args
import kit_daily as kd
import kit_ledger
import kit_day

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
CODEWORDS = re.compile(r"(?i)\b(?:pass(?:word|code|phrase)|pin|alarm code|gate code|door code|code|combination)\b(?:\s+(?:is|=)|\s*[:=])?\s*#?\d{3,}"
                    r"|\b(?:password|passphrase)\b\s*(?:is|[:=])\s*\S+")


class Fail(Exception):
    pass


def kit():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


opt = kit_args.taking(Fail, dashed=False)          # the value after NAME; one that begins with -- is refused, as the value forgotten


def many(argv, name):
    return kit_args.many(opt, argv, name)


taking, flag = kit_args.taking, kit_args.flag      # Kit's one opt for a command with its own kind of error, and its one flag (kit_args; 1.9.7)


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


def usd(n):
    """An amount in dollars: whole ones without cents, and any other with them, so a list adds up to its total as it's shown (1.9.12)."""
    n = round(float(n), 2)
    return f"{'-' if n < 0 else ''}${abs(n):,.{0 if n == int(n) else 2}f}"


def day_of(text, past=False):
    d = kit_day.read(text, kd.today(), past)
    if d is None:
        raise Fail(kit_day.no(text))
    return d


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
    """The one row named KEY: its whole name, or the start of or words in it. A number is the id a list prints beside the row, never
    the row's place in the list (1.9.3: once one was dropped, or the list was sorted or filtered, "2" was the row printed as 3)."""
    k = " ".join(str(key or "").lower().split())
    if not k:
        raise Fail(f"which {what}?")
    if k.isdigit() and any(isinstance(r.get("id"), int) for r in rows):
        hit = next((r for r in rows if r.get("id") == int(k)), None)
        if not hit:
            raise Fail(f"no {what} {k}")
        return hit
    for test in (lambda r: str(r.get("id", "")).lower() == k, lambda r: r[field].lower() == k,
                 lambda r: r[field].lower().startswith(k), lambda r: k in r[field].lower()):
        hits = [r for r in rows if test(r)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise Fail(f"{key!r} fits more than one {what}: " + "; ".join(r[field] for r in hits[:6]))
    raise Fail(f"no {what} {key!r}")


def new_id(d, key="rows"):
    """A number no record of this desk has had: once one is dropped, its number isn't given to another (1.9.3)."""
    d["last_id"] = max([r["id"] for r in d[key] if isinstance(r.get("id"), int)] + [d.get("last_id") or 0]) + 1
    return d["last_id"]


def drop(d, r, key="rows"):
    """Take R out of a desk, and keep its number from being given again."""
    d["last_id"] = max([x["id"] for x in d[key] if isinstance(x.get("id"), int)] + [d.get("last_id") or 0])
    d[key].remove(r)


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
