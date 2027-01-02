"""kit_stale: a draft that went stale while it waited (1.9.13): "tomorrow", "this morning", a weekday, or a day it proposes, each
true on the day it was written and not on the day it goes.

  moved(text, written, base)   [{"said", "meant", "note"}]: the words that say something else now. Words like "tomorrow" are read from the
                               day the draft was written; a weekday or a date counts once its day has passed
  notes(text, written, base)   the same as lines, for the places drafts are listed (kit-cooloff list, show and release; kit-unsent)
  cmd_stale(argv)              kit-cooloff stale

Left alone: a weekday that was already behind when it was written ("thanks for Friday"), one that repeats ("on Fridays", "every
Friday"), the quoted thread, and a date that had passed the day it was written (kit-cooloff dates reads those). It goes by days, not
hours: "at 3" this afternoon isn't noticed. It changes nothing.
"""
import datetime as dt
import json
import pathlib
import re

import kit_daily as kd
import kit_day
import kit_saiddates as ks

DAY = "|".join(d.lower() for d in ks.DAYS)
NUM = dict(one=1, a=1, two=2, three=3, four=4, five=5, six=6, seven=7, ten=10)
# the words, and the day (or the week, or the month) they mean from the day they're written
REL = re.compile(r"(?i)\b(?:(?P<day>the day after tomorrow|the day before yesterday|tomorrow|yesterday|last night|today|tonight|this (?:morning|afternoon|evening))"
                 r"|(?P<which>this|next|last|the coming) (?P<span>weekend|week|month)|in (?P<n>\d{1,2}|" + "|".join(NUM) + r") (?P<unit>day|week)s?)\b(?!-)")
SHIFT = {"the day after tomorrow": 2, "the day before yesterday": -2, "tomorrow": 1, "yesterday": -1, "last night": -1}
LOOSE = re.compile(r"(?i)^['’]s\s+(?:world|age|culture|society|economy|market(?:place)?|youth|generation)\b")
WEEKDAY = re.compile(r"(?i)\b(?P<pre>(?:next|this|last|past|previous|every|each|most|on|by|before|until|till|for|good|black|ash|palm|easter|holy|maundy|cyber)\s+)?(?P<wd>" + DAY + r")\b(?!['’]s\s+school|\s+(?:school|nights\b|mornings\b|evenings\b|afternoons\b))")
SKIP = ("last", "past", "previous", "every", "each", "most", "good", "black", "ash", "palm", "easter", "holy", "maundy", "cyber")
BEHIND = re.compile(r"(?i)\b(?:thanks|thank you|thankful|grateful|sorry|was|were|had|met|spoke|talked|discussed|came|went|sent|saw|enjoyed|attended|since|left|missed|finished|completed|received|got)\b")


def _say(d):
    return ks._fmt(d)


def own(text):
    """The words that go: no quoted thread, and no address lines (the subject stays)."""
    return kd.own_text(re.sub(r"(?im)\A(?:(?:To|Cc|Bcc|From|Date|Subject):.*\n)+", lambda m: "".join(x + "\n" for x in m.group(0).splitlines() if x.lower().startswith("subject:")), text or ""))


def _month(d, step):
    n = d.year * 12 + d.month - 1 + step
    return dt.date(n // 12, n % 12 + 1, 1)


def _ago(base, d):
    n = (base - d).days
    return f"{n} day{'s' if n != 1 else ''} ago"


def _behind(text, at):
    """Whether the words before it, in its own sentence, speak of something already done."""
    before = re.split(r"[.!?;\n]\s*", text[max(0, at - 90):at])[-1]
    return bool(BEHIND.search(before)) and not re.search(r"(?i)\b(?:will|shall|can|could|would|let's|see you|by|until|before)\b[^.]*$", before)


def moved(text, written, base):
    if written >= base:
        return []
    text, out, seen, days = own(text), [], set(), (base - written).days

    def add(said, meant, note):
        if said.lower() not in seen:
            seen.add(said.lower())
            out.append({"said": said, "meant": meant.isoformat(), "note": note})
    for m in REL.finditer(text):
        said, day, span = " ".join(m.group(0).split()), " ".join((m.group("day") or "").lower().split()), (m.group("span") or "").lower()
        if day:
            if LOOSE.match(text[m.end():]):
                continue
            off = SHIFT.get(day, 0)
            meant = written + dt.timedelta(days=off)
            add(said, meant, f'"{said}" meant {_say(meant)}' + (f"; read today, it means {_say(base + dt.timedelta(days=off))}" if off else ""))
        elif span:
            step = {"next": 1, "last": -1}.get(m.group("which").lower(), 0)
            if span == "month":
                a, b = (_month(x, step) for x in (written, base))
                if a != b:
                    add(said, a, f'"{said}" meant {kit_day.MONTHS[a.month - 1].title()} {a.year}')
                continue
            a, b = (x - dt.timedelta(days=x.weekday()) + dt.timedelta(days=7 * step) for x in (written, base))
            if a != b:
                add(said, a, f'"{said}" meant the {span} of {_say(a + dt.timedelta(days=5 if span == "weekend" else 0))}')
        else:
            n = m.group("n").lower()
            meant = written + dt.timedelta(days=(int(n) if n.isdigit() else NUM[n]) * (7 if m.group("unit").lower() == "week" else 1))
            add(said, meant, f'"{said}" meant {_say(meant)}' + (", which has passed" if meant < base else f"; read today, it means {_say(meant + dt.timedelta(days=days))}"))
    taken = []
    for start, end, said, w, meant, _year, _near in ks.dates(text, written):
        taken.append((start, end))
        if meant is None or not written <= meant < base or w is not None and meant.weekday() != w or _behind(text, start):
            continue                                      # one whose weekday doesn't fit is `kit-cooloff dates`' to say
        add(said, meant, f'"{said}" has passed ({_ago(base, meant)})')
    for m in WEEKDAY.finditer(text):
        pre = (m.group("pre") or "").strip().lower()
        if pre in SKIP or any(a < m.end() and m.start() < b for a, b in taken) or _behind(text, m.start()):
            continue
        # "next Tuesday", and a "Friday" written on a Friday, are read as the later day they can mean, so neither is called passed too soon
        meant = kit_day.read(("next " if pre == "next" else "") + m.group("wd"), written, today_counts=False)
        if meant and meant < base:
            said = (m.group("pre") if pre in ("next", "this", "by", "on") else "") + m.group("wd")
            add(" ".join(said.split()), meant, f'"{" ".join(said.split())}" meant {_say(meant)}, which has passed ({_ago(base, meant)})')
    return out


def notes(text, written, base, most=3):
    rows = moved(text, written, base)
    return [r["note"] for r in rows[:most]] + ([f"and {len(rows) - most} more"] if len(rows) > most else [])


def held_text(d):
    return f"Subject: {d.get('subject') or ''}\n\n{d.get('body') or ''}"


def held_notes(d, most=3):
    """A held draft's stale words (kit-cooloff's own record of one)."""
    try:
        return notes(held_text(d), dt.date.fromisoformat(str(d.get("held_at", ""))[:10]), kd.today(), most)
    except ValueError:
        return []


# ------------------------------------------------------------------ kit-cooloff stale
def opened_in_mail(kit, since):
    """(kitmail's own copies of the drafts it opened, from SINCE on; how many couldn't be read)."""
    out, bad = [], 0
    for f in sorted((kit / ".install/state/drafts").glob("*/*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            made = dt.date.fromisoformat(d["made"][:10])
            if made >= since:
                out.append((f"opened in mail: {kd.clip(str(d.get('subject') or 'no subject'), 60)}", made, held_text(d)))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            bad += 1
    return out, bad


def _file(p, written=None):
    return p.name, written or dt.date.fromtimestamp(p.stat().st_mtime), p.read_text(encoding="utf-8", errors="replace")


def cmd_stale(argv):
    import kit_cooloff
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    base, day, opened, days = kd.today(), desk.opt(argv, "--written"), desk.flag(argv, "--opened"), desk.opt(argv, "--days")
    if days and not opened:
        raise desk.Fail("--days goes with --opened")
    back = desk.number(days or 14, "--days", 1, 365, True)
    files = [a for a in argv if not a.startswith("--")]
    desk.done([a for a in argv if a.startswith("--")], "kit-cooloff stale [FILE FILE ...] [--written DATE] [--opened [--days N]]")
    if day and not files:
        raise desk.Fail("--written is the day a FILE you name was written")
    written = desk.day_of(day, past=True) if day else None
    if written and written > base:
        raise desk.Fail(f"--written is a day that has come, not {_say(written)}")
    docs, bad = [], 0
    if files:
        for f in files:
            p = pathlib.Path(f).expanduser()
            if not p.is_file():
                raise desk.Fail(f"no file {f}")
            docs.append(_file(p, written))
    else:
        d = desk.kit() / "briefs" / "drafts"
        for p in sorted(d.glob("*.md")) + sorted(d.glob("*.txt")) if d.is_dir() else []:
            try:
                docs += [_file(p)] if p.stat().st_size < 200_000 else []
            except FileNotFoundError:             # taken away since the folder was listed
                continue
            except OSError:
                bad += 1
        for h in kit_cooloff.held():
            try:
                docs.append((f"held draft {h.get('id', '')}: {kd.clip(str(h.get('subject') or ''), 50)}", dt.date.fromisoformat(str(h.get("held_at", ""))[:10]), held_text(h)))
            except ValueError:
                bad += 1
        if opened:
            more, n = opened_in_mail(desk.kit(), base - dt.timedelta(days=back))
            docs, bad = docs + more, bad + n
    if bad:
        print(f"{desk.plural(bad, 'draft')} couldn't be read, and {'was' if bad == 1 else 'were'} left out.")
    if not docs:
        print("No drafts waiting." + ("" if opened else " kit-cooloff stale --opened reads the ones kitmail opened in your mail app."))
        return 0
    hits = 0
    for name, when, text in docs:
        rows = moved(text, when, base)
        hits += bool(rows)
        if rows:
            print(f"{name} (written {_say(when)}, {_ago(base, when)})")
            for r in rows:
                print(f"  {r['note']}")
    print(f"{desk.plural(len(docs), 'draft')} read; " + (f"{hits} {'says' if hits == 1 else 'say'} a day that has moved on. Nothing was changed." if hits else "none says a day that has moved on."))
    if hits and not written:
        print("Written is the day a held or opened draft was made, or a file was last changed" + ("; --written says otherwise." if files else "."))
    if opened:
        print("Kit can't see whether a draft it opened has gone: skip the ones you sent.")
    return 1 if hits else 0
