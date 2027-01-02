"""Read and change QUEUE.md: items, "updated" stamps, hygiene checks, and the sprint section.

Used by `todo`, `kit-queue`, and the dashboard. Standard library only.

Item lines look like `- [ ] **Title**: due DD-Mmm-YYYY (added DD-Mmm-YYYY, updated DD-Mmm-YYYY)`,
with detail and sub-items in lines indented two spaces. Sub-items are `  - [ ] text`.
"""
import contextlib
import datetime as dt
import hashlib
import math
import os
import pathlib
import re
import stat
import tempfile
import kit_day
import kit_lock

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
QUEUE = KIT / "QUEUE.md"
DATE = r"\d{2}-[A-Z][a-z]{2}-\d{4}"
POINTS = {"S": 1, "M": 3, "L": 5}
EMPTY_SPRINT = "No sprint running. Start one with `todo sprint start <name> <start> <end>`."


def today():
    return kit_day.today()


def fmt(d):
    return d.strftime("%d-%b-%Y")


def parse_date(s):
    return kit_day.whole(s)


# ---------------------------------------------------------------- structure

def heads(lines):
    return {ln[3:].strip(): i for i, ln in enumerate(lines) if ln.startswith("## ")}


# The sections every queue has besides the owner's own (which the installer names for the owner).
SECTIONS = ("Sprint", "Kit", "Waiting on others", "Someday", "Done")


def configured_owner(config_text):
    """OWNER_NAME from the text of the config (shared/morning/config), or None when it isn't set."""
    m = re.search(r'^OWNER_NAME="?([^"\n]+)"?', config_text or "", re.M)
    return m.group(1).strip() if m and m.group(1).strip() else None


def owner_section(lines, configured=None):
    """The owner's section of QUEUE.md: `configured` (OWNER_NAME) when the queue has a section by that name,
    otherwise the queue's own owner section, the first that isn't one of SECTIONS. A fresh install has one
    named for its owner before OWNER_NAME is set, and a copied config can name someone else. None when the
    queue has neither."""
    names = [ln[3:].strip() for ln in lines if ln.startswith("## ")]
    if configured and configured in names:
        return configured
    own = [n for n in names if n not in SECTIONS]
    if not own:
        return None
    first = (configured or "").split()[:1]
    for n in own:                         # "Alex" for OWNER_NAME="Alex Smith", in any case
        if first and n.split()[:1] and n.split()[0].lower() == first[0].lower():
            return n
    # Headings the owner added (## Projects, say) aren't the owner's section: that's the one the
    # installer put just before Kit's, so prefer it over the first heading that isn't one of Kit's.
    if "Kit" in names:
        before = names[names.index("Kit") - 1] if names.index("Kit") > 0 else None
        if before in own:
            return before
    return own[0]


def section_range(lines, name):
    h = heads(lines)
    if name not in h:
        return None
    end = min([i for i in h.values() if i > h[name]] + [len(lines)])
    return h[name], end


def blocks(lines, name, checked=False):
    """Items in a section as (start, end) line ranges, sub-lines included. Open items only, unless
    checked=True, which returns checked ones."""
    r = section_range(lines, name)
    if not r:
        return []
    mark = "- [x]" if checked else "- [ ]"
    found, i = [], r[0] + 1
    while i < r[1]:
        if lines[i].startswith(mark):
            j = i + 1
            while j < r[1] and lines[j].startswith("  "):
                j += 1
            found.append((i, j))
            i = j
        else:
            i += 1
    return found


def split_item(line):
    """(title, rest) from an item line, open or checked."""
    m = re.match(r"- \[[ x]\] \*\*(.+?)\*\*(.*)", line)
    if m:
        return m.group(1), m.group(2)
    return re.sub(r"^- \[[ x]\] ", "", line), ""


def dates_in(rest):
    added = re.search(r"added (" + DATE + ")", rest)
    updated = re.search(r"updated (" + DATE + ")", rest)
    done = re.search(r"(?:done|dropped) (" + DATE + ")", rest)
    return (parse_date(added.group(1)) if added else None,
            parse_date(updated.group(1)) if updated else None,
            parse_date(done.group(1)) if done else None)


def stamp(line, when=None):
    """Set or add "updated <date>" in an item line's trailing (added ...) note."""
    d = fmt(when or today())
    if re.search(r"updated " + DATE, line):
        return re.sub(r"updated " + DATE, f"updated {d}", line)
    # The last parenthesised note that mentions "added".
    m = None
    for m in re.finditer(r"\(([^()]*added " + DATE + r"[^()]*)\)", line):
        pass
    if m:
        return line[:m.end(1)] + f", updated {d}" + line[m.end(1):]
    return line.rstrip() + f" (updated {d})"


def open_items(lines, skip=("Done", "Sprint", "Someday")):
    """Every open item and sub-item, as dicts, in file order. Sections in skip are left out."""
    out = []
    for name, _ in sorted(heads(lines).items(), key=lambda kv: kv[1]):
        if name in skip:
            continue
        n = 0
        for (i, j) in blocks(lines, name):
            n += 1
            title, rest = split_item(lines[i])
            added, updated, _ = dates_in(rest)
            current = {"section": name, "n": n, "line": i, "end": j, "title": title, "rest": rest,
                       "added": added, "updated": updated, "parent": None, "sub": 0}
            out.append(current)
            s = 0
            for x in range(i + 1, j):
                sm = re.match(r"  - \[ \] (.+)", lines[x])
                if sm:
                    s += 1
                    out.append({"section": name, "n": n, "line": x, "end": x + 1, "title": sm.group(1).strip(),
                                "rest": "", "added": None, "updated": None, "parent": title, "sub": s})
    return out


def load(path=None):
    path = pathlib.Path(path or QUEUE)
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:  # a queue an older Kit wrote in the system's own encoding (Windows)
        return path.read_text().splitlines()


# ---------------------------------------------------------------- one writer at a time
# Every program that changes QUEUE.md (todo, the phone sync, kit-actions, kit-closure, kit-queue, the connector
# check) holds its lock from the read to the write, so two of them can't each save an edit made to the same old
# copy and lose one. The lock lives in the Kit folder's .install/tmp/locks, kept out of history. A process can
# take it again while it holds it (todo's functions save inside a command that already holds it); it must not
# hold it while it waits on another program that writes the queue (connector_health runs `todo` between locks).
_held = {}      # lock key -> depth, in this process
_after = []     # things to do once no lock is held (todo's dashboard refresh)
LOCK_WAIT = 60  # seconds a writer waits for another before giving up (KIT_LOCK_WAIT sets another)


def _lock_key(path):
    path = pathlib.Path(path or QUEUE)
    try:
        return str(path.resolve())
    except OSError:
        return str(path.absolute())


def _lock_file(key):
    # Beside the queue's own Kit folder, not KIT_DIR's: a program started with another KIT_DIR (connector_health
    # runs `todo` with the folder it was given) still meets the same lock.
    locks = pathlib.Path(key).parent / ".install" / "tmp" / "locks"
    try:
        locks.mkdir(parents=True, exist_ok=True)
        return open(locks / ("queue-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".lock"), "a+", encoding="utf-8")
    except OSError:
        return None  # no lock folder (a read-only Kit folder): the write still goes through its own temp file


Busy = kit_lock.Busy          # the to-do list stayed in another program's hands past the limit


def _acquire(f):
    """The same on a Mac as on Windows since 1.9.7: a limit, and a line on the screen after two seconds saying what's being waited for.
    On a Mac it used to wait as long as it took, with nothing said."""
    wait = kit_lock.limit(LOCK_WAIT)
    if not kit_lock.take(f, wait, "the to-do list (QUEUE.md)"):
        raise Busy(f"QUEUE.md has been locked by {kit_lock.who(f) or 'another Kit program'} for {wait:g} seconds, so nothing was changed. Try again in a moment")
    kit_lock.note(f)


def holding(path=None):
    """True while this process holds the queue's lock."""
    return bool(_held.get(_lock_key(path)))


@contextlib.contextmanager
def locked(path=None):
    """Hold QUEUE.md's lock from a read to its write: `with kit_queue.locked(): lines = load(); ...; write(lines)`."""
    key = _lock_key(path)
    if _held.get(key):
        _held[key] += 1
        try:
            yield
        finally:
            _held[key] -= 1
        return
    f = _lock_file(key)
    try:
        if f is not None:
            _acquire(f)
        _held[key] = 1
        try:
            yield
        finally:
            _held[key] = 0
    finally:
        if f is not None:
            f.close()  # closing releases the lock on both
        if not any(_held.values()):
            todo, _after[:] = list(_after), []
            for fn in todo:
                with contextlib.suppress(Exception):
                    fn()


def after_unlock(fn):
    """Run fn once no queue lock is held: now, or when the outermost lock is released."""
    if any(_held.values()):
        if fn not in _after:
            _after.append(fn)
    else:
        fn()


def write(lines, path=None):
    """Replace QUEUE.md through a temporary file of its own (two writers never share one), keeping its mode."""
    path = pathlib.Path(path or QUEUE)
    with locked(path):
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines).rstrip("\n") + "\n")
                f.flush()
                os.fsync(f.fileno())
            try:
                os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
            except OSError:
                os.chmod(tmp, 0o600)                 # yours alone, as the installer makes it (1.10.2)
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise


def queue_edit(change, path=None):
    """Lock QUEUE.md, read it again, apply change(lines), and write what it returns (None changes nothing).
    Returns what change returned."""
    path = pathlib.Path(path or QUEUE)
    with locked(path):
        new = change(load(path))
        if new is not None:
            write(new, path)
        return new


# ---------------------------------------------------------------- hygiene

STOP = set("""a an and the of for to in on with by at from into via or as is it its this that be
up out not no new set use using per each every all any first then than only also more most
item items merged merge done doc docs option options v1 v2 day days total phase eg e g i ie
one two three week weekly kit kits kit's""".split())


def tokens(text):
    text = re.sub(r"`[^`]*`", lambda m: m.group(0).replace("-", " ").replace("_", " "), text)
    text = re.sub(DATE, " ", text)
    toks = []
    for t in re.findall(r"[a-z][a-z0-9]*", text.lower()):
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        if t in STOP or len(t) < 3 or t.isdigit():
            continue
        toks.append(t)
    return set(toks)


def duplicates(items, ignore=(), threshold=0.85):
    """Likely duplicate or overlapping pairs, by IDF-weighted token overlap of their titles."""
    units = [(it, tokens(it["title"])) for it in items]
    df = {}
    for _, ts in units:
        for t in ts:
            df[t] = df.get(t, 0) + 1
    n = max(len(units), 1)
    idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}
    pairs = []
    for a in range(len(units)):
        for b in range(a + 1, len(units)):
            (ia, ta), (ib, tb) = units[a], units[b]
            if not ta or not tb:
                continue
            if ia["parent"] == ib["title"] or ib["parent"] == ia["title"]:
                continue  # an item and its own sub-item
            common = ta & tb
            if not common:
                continue
            wc = sum(idf[t] for t in common)
            wa, wb = sum(idf[t] for t in ta), sum(idf[t] for t in tb)
            contain = wc / min(wa, wb)          # how much of the shorter title the other covers
            jaccard = wc / (wa + wb - wc)        # how alike the two are overall
            # Enough shared weight, or words only these two items use.
            weighty = wc >= 2.0 or all(df[t] <= 2 for t in common)
            score = max(contain if weighty else 0, jaccard)
            # Flag when one title is (almost) inside the other, or the two mostly match.
            if (contain >= threshold and weighty) or jaccard >= 0.8:
                key = "||".join(sorted([ia["title"], ib["title"]]))
                if key in ignore:
                    continue
                pairs.append((round(score, 2), ia, ib, sorted(common)))
    pairs.sort(key=lambda p: -p[0])
    return pairs


# ---------------------------------------------------------------- duplicates at add time

DUP_THRESHOLD = 0.8
DAY_WORDS = r"(?:today|tomorrow|mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?"
# Dates in any form an item carries: 04-Nov-2026, 04-Nov, 2026-11-04, Wed 04-Nov, 4 Nov.
ANY_DATE = (r"\b(?:\d{1,2}-[A-Za-z]{3}(?:-\d{4})?|\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]{2}(?: \d{4})?|"
            + DAY_WORDS + r")\b")


def dup_tokens(title):
    """The words that make an item what it is: no [work] tag, dates, weekdays, punctuation, or stop words."""
    t = re.sub(r"\[work\]", " ", title or "", flags=re.I)
    t = re.sub(r"\((?:added|updated|seen again)[^()]*\)", " ", t)
    t = re.sub(ANY_DATE, " ", t, flags=re.I)
    return tokens(t)


def dup_threshold(config_text=None, default=DUP_THRESHOLD):
    """QUEUE_DUP_THRESHOLD from the environment or the config text: a fraction (0.8), a percent (80), or
    "off"/0 to turn the check off (returns None)."""
    raw = os.environ.get("QUEUE_DUP_THRESHOLD")
    if raw is None and config_text:
        m = re.search(r'^QUEUE_DUP_THRESHOLD="?([^"\n]*)"?', config_text, re.M)
        raw = m.group(1) if m else None
    if raw is None or not raw.strip():
        return default
    if raw.strip().lower() in ("off", "no", "false", "0", "none"):
        return None
    try:
        v = float(raw)
    except ValueError:
        return default
    v = v / 100 if v > 1 else v
    return v if 0 < v <= 1 else default


def _idf(token_sets):
    df = {}
    for ts in token_sets:
        for t in ts:
            df[t] = df.get(t, 0) + 1
    n = max(len(token_sets), 1)
    return {t: math.log((n + 1) / (c + 0.5)) + 1.0 for t, c in df.items()}


def similarity(ta, tb, idf):
    """(score, how): IDF-weighted Jaccard, or 1.0 "contained" when every word of the shorter title (three
    or more words) is in the other."""
    if not ta or not tb:
        return 0.0, ""
    common = ta & tb
    if not common:
        return 0.0, ""
    w = lambda ts: sum(idf.get(t, 1.0) for t in ts)  # noqa: E731
    jac = w(common) / w(ta | tb)
    short = ta if len(ta) <= len(tb) else tb
    if len(short) >= 3 and short <= (tb if short is ta else ta):
        return 1.0, "contained"
    return round(jac, 2), "similar"


def find_duplicate(lines, section, title, threshold=DUP_THRESHOLD):
    """The open top-level item in `section` that `title` duplicates, as (item, score, how), or None.
    Sub-items are left out; so are other sections."""
    if threshold is None:
        return None
    new = dup_tokens(title)
    if not new:
        return None
    cands = [it for it in open_items(lines) if it["section"] == section and it["parent"] is None]
    sets = [dup_tokens(it["title"]) for it in cands]
    idf = _idf(sets + [new])
    best = None
    for it, ts in zip(cands, sets):
        score, how = similarity(new, ts, idf)
        if score >= threshold and (best is None or score > best[1]):
            best = (it, score, how)
    return best


def duplicate_pairs(lines, threshold=DUP_THRESHOLD):
    """Near-duplicate pairs among open top-level items, per section, best first: (score, how, a, b)."""
    if threshold is None:
        return []
    items_ = [it for it in open_items(lines) if it["parent"] is None]
    sets = [dup_tokens(it["title"]) for it in items_]
    idf = _idf(sets)
    out = []
    for a in range(len(items_)):
        for b in range(a + 1, len(items_)):
            if items_[a]["section"] != items_[b]["section"]:
                continue
            score, how = similarity(sets[a], sets[b], idf)
            if score >= threshold:
                out.append((score, how, items_[a], items_[b]))
    out.sort(key=lambda p: -p[0])
    return out


def note_seen_again(lines, item, when=None, source=""):
    """Mark an open item as asked for again: "(seen again DD-Mmm-YYYY[, source])" on its line, once a day,
    and stamp it updated. Returns the new lines."""
    d = fmt(when or today())
    line = lines[item["line"]]
    if f"seen again {d}" in line:
        return lines
    note = f"seen again {d}" + (f", {source}" if source else "")
    if re.search(r"\(seen again [^()]*\)", line):
        line = re.sub(r"\(seen again [^()]*\)", f"({note})", line)
    else:
        line = line.rstrip() + f" ({note})"
    lines = list(lines)
    lines[item["line"]] = stamp(line, when)
    return lines


def log_dup(kit, msg):
    """One line in .install/logs/queue-dupes.log. Best-effort."""
    try:
        p = pathlib.Path(kit) / ".install/logs/queue-dupes.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {msg}\n")
    except OSError:
        pass


def week_of(d):
    return d - dt.timedelta(days=d.weekday())


def trend(lines, weeks=6):
    """Added and closed counts per week (Monday start) for the last `weeks` weeks."""
    t = today()
    starts = [week_of(t) - dt.timedelta(weeks=k) for k in range(weeks - 1, -1, -1)]
    added = {s: 0 for s in starts}
    closed = {s: 0 for s in starts}
    for ln in lines:
        if not re.match(r"\s*- \[[ x]\] ", ln):
            continue
        a, _, c = dates_in(ln)
        if a and week_of(a) in added:
            added[week_of(a)] += 1
        if ln.startswith("- [x]") and c and week_of(c) in closed:
            closed[week_of(c)] += 1
    return [{"week": fmt(s), "added": added[s], "closed": closed[s]} for s in starts]


def ref(it):
    return {"section": it["section"], "title": it["title"], "parent": it["parent"]}


# ---------------------------------------------------------------- settled items (1.8.32)
# An open item that's already done another way: its own lines (not its title, not an open sub-item) carry the
# connector check's "Recovered <date>" note, or a "shipped"/"released" note with a version or date; and for the Kit
# section's items, a release made after the item was added whose changelog entry says the same thing in its lead.
# Hygiene lists them as "settled", proposing drop; kit-queue auto drops them once the brief has proposed it for
# QUEUE_AUTO_DAYS with no answer. An item with open sub-items is never settled.
_NOT = r"(?<![Nn]ot )(?<!n't )(?<![Nn]ever )(?<![Yy]et )"
RECOVERED = re.compile(_NOT + r"\b[Rr]ecovered\b[:,]?\s+(?:on\s+)?(" + DATE + ")")
SHIPPED = re.compile(_NOT + r"\b(?:[Ss]hipped|[Rr]eleased)\b[:,]?\s+(?:(?:in|as|with|on)\s+)?(?:[Kk]it\s+)?"
                     r"(v?\d+\.\d+(?:\.\d+)?\b|" + DATE + ")")
CHANGELOG_MIN_SHARED = 3      # words an item's title and a changelog lead must share
CHANGELOG_MIN_SHARE = 0.75    # ... as a share of the title's words


def changelog_releases(text):
    """[(version, date, [entry text, ...])] from a changelog's "## [V] - YYYY-MM-DD" sections."""
    out, cur = [], None
    for line in (text or "").splitlines():
        m = re.match(r"^## \[(\d+(?:\.\d+)+)\]\s*-\s*(\d{4}-\d{2}-\d{2})", line)
        if m:
            try:
                cur = (m.group(1), dt.date.fromisoformat(m.group(2)), [])
                out.append(cur)
            except ValueError:
                cur = None
            continue
        if line.startswith("## "):
            cur = None
        elif cur is not None and re.match(r"^\s{0,1}[-*] ", line):
            cur[2].append(re.sub(r"^\s*[-*] ", "", line).strip())
        elif cur is not None and cur[2] and line.startswith("  ") and line.strip():
            cur[2][-1] += " " + line.strip()
    return out


def entry_lead(text):
    """What a changelog entry is about: up to its first colon, or its first sentence (200 characters at most)."""
    m = re.search(r":\s", text)
    lead = text[:m.start()] if m and m.start() <= 160 else re.split(r"(?<=[.;])\s", text, maxsplit=1)[0]
    return lead[:200]


def settled(lines, it, releases=()):
    """{"how": "recovered"|"shipped", "text": evidence} when an open top-level item is already done another way."""
    if it["parent"]:
        return None
    detail = [ln for ln in lines[it["line"] + 1:it["end"]] if not re.match(r"^\s+- \[ \]", ln)]
    if len(detail) != it["end"] - it["line"] - 1:
        return None                      # open sub-items: not done
    text = "\n".join([it["rest"]] + detail)
    m = RECOVERED.search(text)
    if m:
        return {"how": "recovered", "text": f"recovered {m.group(1)}"}
    m = SHIPPED.search(text)
    if m:
        return {"how": "shipped", "text": f"shipped {m.group(1)}"}
    if it["section"] == "Kit" and it["added"] and releases:
        want = dup_tokens(it["title"])
        best = None
        if len(want) >= CHANGELOG_MIN_SHARED:
            for ver, day, entries in releases:
                if day < it["added"]:
                    continue
                for e in entries:
                    lead = entry_lead(e)
                    shared = want & tokens(lead)
                    share = len(shared) / len(want)
                    if len(shared) >= CHANGELOG_MIN_SHARED and share >= CHANGELOG_MIN_SHARE and (
                            best is None or share > best[0]):
                        best = (share, ver, day, lead)
        if best:
            lead = re.sub(r"[`*]", "", best[3]).strip()
            return {"how": "shipped", "text": f"the {best[1]} release ({fmt(best[2])}) lists it: "
                                              f"\"{lead[:80] + ('…' if len(lead) > 80 else '')}\""}
    return None


def row_identity(lines, it, items=None):
    """{"occurrence", "digest"} for an item: which of the open items with its section, title, and parent it is, and
    a hash of its own lines (1.8.40), so kit-queue auto drops that row and no other with the same title. ITEMS is open_items(LINES)
    when the caller has it: read again for each item, a long list took a minute (1.10.1)."""
    import hashlib
    same = [o for o in (open_items(lines) if items is None else items) if (o["section"], o["title"], o["parent"]) == (it["section"], it["title"],
                                                                                         it["parent"])]
    text = "\n".join(lines[it["line"]:it["end"] if not it["parent"] else it["line"] + 1])
    return {"occurrence": next((k for k, o in enumerate(same, 1) if o["line"] == it["line"]), 1),
            "of": len(same), "digest": hashlib.sha1(text.encode("utf-8")).hexdigest()[:16],
            "core": hashlib.sha1(re.sub(r" \(updated " + DATE + r"\)|, updated " + DATE + r"(?=\))", "", text).encode("utf-8")
                                 ).hexdigest()[:16],
            # as it was worked out before 1.9.3, without any bracket at all: for a key kept then
            "core_was": hashlib.sha1(re.sub(r"(?: \(|, )updated " + DATE + r"\)?", "", text.replace(")", "")).encode("utf-8")
                                     ).hexdigest()[:16], "work": "[work]" in lines[it["line"]].lower()}


def exact_row(lines, r):
    """The open item a settled entry's ref names, by its identity (row_identity): the one row with the section,
    title, parent, and the same lines; None when there's none, or more than one alike (ambiguous: leave them)."""
    same = [o for o in open_items(lines) if (o["section"], o["title"], o["parent"]) == (r.get("section"), r["title"],
                                                                                         r.get("parent"))]
    if not r.get("digest"):
        return same[0] if len(same) == 1 else None
    hits = [o for o in same if row_identity(lines, o, same)["digest"] == r["digest"]]
    return hits[0] if len(hits) == 1 else None


def settled_key(r):
    """The key a kept verdict was remembered by before 1.8.48: the title, whichever row it was."""
    return "settled||" + "||".join([r.get("section") or "", r.get("parent") or "", r["title"]])


def keep_key(e):
    """The key a kept verdict is remembered by (1.8.48): this row and the evidence that it's done. Its "updated" stamp
    doesn't count (keeping it adds one); new evidence, or a change to what it says, asks again."""
    return _kept(e, "core")


def _kept(e, which):
    return "kept||" + "||".join([settled_key(e["item"]), e["item"].get(which) or "", e.get("evidence") or ""])


def was_kept(e, ignore):
    """Whether an entry was kept. A key from before 1.9.3, or before 1.8.48, counts only while one open row has that title."""
    return keep_key(e) in ignore or e["item"].get("of", 1) == 1 and (_kept(e, "core_was") in ignore or settled_key(e["item"]) in ignore)


def notice_key(e):
    """The key a settled entry's notice is remembered by (kit-queue auto): this row, as it reads now, and the evidence
    that it's done (1.8.44, N04). Another item with the same title, or this one once edited, gets its own notice and
    its own days of waiting."""
    return "||".join([settled_key(e["item"]), e["item"].get("digest") or "", e.get("evidence") or ""])


def hygiene(lines, stale_days=7, ignore=(), changelog=None):
    items = open_items(lines)
    t = today()
    releases = changelog_releases(changelog) if changelog else []
    entries, k, seen = [], 0, {}

    def row(it):                                         # one row can be in many pairs: who it is, worked out once (1.10.1)
        if it["line"] not in seen:
            seen[it["line"]] = dict(ref(it), **row_identity(lines, it, items))
        return dict(seen[it["line"]])
    for it in items:
        if it["parent"]:
            continue
        known = [d for d in (it["updated"], it["added"]) if d]
        last = max(known) if known else None
        ev = settled(lines, it, releases)
        entry = ev and {"item": row(it), "evidence": ev["text"]}
        if ev and not was_kept(entry, ignore):
            k += 1
            entries.append({"id": f"H{k}", "kind": "settled", "item": entry["item"],
                            "how": ev["how"],
                            "evidence": ev["text"], "proposed": "drop", "auto": True,
                            "days": (t - last).days if last else None,
                            "last_touched": fmt(last) if last else None, "verdict": None})
            continue
        if not known:
            continue
        age = (t - last).days
        if age >= stale_days:
            k += 1
            entries.append({"id": f"H{k}", "kind": "stale", "item": row(it), "days": age,
                            "last_touched": fmt(last), "verdict": None})
    for score, a, b, common in duplicates(items, ignore):
        k += 1
        entries.append({"id": f"H{k}", "kind": "duplicate", "a": row(a),
                        "b": row(b), "score": score,
                        "common": common, "verdict": None})
    top = [i for i in items if not i["parent"]]
    size = {}
    for i in items:
        s = size.setdefault(i["section"], {"items": 0, "sub_items": 0})
        s["sub_items" if i["parent"] else "items"] += 1
    return {"date": fmt(t), "stale_days": stale_days, "entries": entries, "trend": trend(lines),
            "size": size, "open_items": len(top), "open_sub_items": len(items) - len(top)}


def ages(lines, weeks=3):
    """How old the open items are, and whether closing has slowed (1.10.1): a few very old ones and a list that's getting slower look the
    same in an average. By the day each was added; one with no such day is counted apart. The week now running is left out."""
    t, top = today(), [i for i in open_items(lines) if not i["parent"]]
    rows = sorted(({"title": i["title"], "section": i["section"], "days": (t - i["added"]).days} for i in top if i["added"]), key=lambda r: -r["days"])
    mid = lambda v: (sorted(v)[(len(v) - 1) // 2] + sorted(v)[len(v) // 2]) / 2 if v else None  # noqa: E731
    half = mid([r["days"] for r in rows])
    old = [r for r in rows if r["days"] >= 30 and r["days"] > 3 * half] if rows else []
    wk = trend(lines, 2 * weeks + 1)[:-1]
    was, now = wk[:weeks], wk[weeks:]
    count = lambda ws, k: sum(w[k] for w in ws)  # noqa: E731
    took = []
    for ln in lines:
        a, _u, c = dates_in(ln) if ln.startswith("- [x]") else (None, None, None)
        if a and c and c >= a:
            took.append((c, (c - a).days))
    edge = week_of(t) - dt.timedelta(weeks=weeks)
    late, early = [d for c, d in took if edge <= c < week_of(t)], [d for c, d in took if edge - dt.timedelta(weeks=weeks) <= c < edge]
    return {"open": len(top), "undated": len(top) - len(rows), "middle": half, "old": old, "middle_without": mid([r["days"] for r in rows if r not in old]), "weeks": weeks,
            "closed_before": count(was, "closed"), "closed_lately": count(now, "closed"), "added_before": count(was, "added"), "added_lately": count(now, "added"),
            "days_to_close_before": mid(early), "days_to_close_lately": mid(late),
            "slower": count(was, "closed") >= 3 and count(now, "closed") * 2 <= count(was, "closed") or len(early) >= 3 and len(late) >= 3 and mid(late) >= 2 * max(mid(early), 1)}


# ---------------------------------------------------------------- finding and moving items

def find(lines, r):
    """Line index of the item a ref names, or None. Matches by section, title, and parent."""
    for it in open_items(lines):
        if it["title"] == r["title"] and it["section"] == r["section"] and it["parent"] == r.get("parent"):
            return it
    return None


def block_of(lines, it):
    if it["parent"]:
        return it["line"], it["line"] + 1
    return it["line"], it["end"]


def to_done(lines, title, note, sub_lines=()):
    h = heads(lines)
    if "Done" not in h:
        lines += ["", "## Done"]
        h = heads(lines)
    at = h["Done"] + 1
    lines[at:at] = [f"- [x] **{title}**: {note}"] + list(sub_lines)


def parent_line(lines, it):
    """Index of the top-level item line a sub-item belongs to."""
    i = it["line"]
    while i > 0 and lines[i].startswith("  "):
        i -= 1
    return i


# ---------------------------------------------------------------- sprint

def sprint(lines):
    """The sprint section: {'name','start','end','items':[...],'carry':[...]} or None if absent."""
    r = section_range(lines, "Sprint")
    if not r:
        return None
    out = {"name": None, "start": None, "end": None, "items": [], "carry": [], "range": r}
    in_carry = False
    for i in range(r[0] + 1, r[1]):
        ln = lines[i]
        m = re.match(r"Sprint (.+?): (" + DATE + ") to (" + DATE + ")", ln)
        if m:
            out.update(name=m.group(1), start=parse_date(m.group(2)), end=parse_date(m.group(3)))
            continue
        if ln.startswith("Carry-over"):
            in_carry = True
            continue
        im = re.match(r"- \[([ x])\] \*\*(.+?)\*\* \(([SML])\)(?: \[([^\]]*)\])?(.*)", ln)
        if im:
            item = {"line": i, "done": im.group(1) == "x", "title": im.group(2), "size": im.group(3),
                    "status": (im.group(4) or ("done" if im.group(1) == "x" else "open")).strip(),
                    "tail": im.group(5)}
            (out["carry"] if in_carry else out["items"]).append(item)
    return out


def sprint_points(sp):
    total = sum(POINTS[i["size"]] for i in sp["items"])
    done = sum(POINTS[i["size"]] for i in sp["items"] if i["done"])
    return total, done


def sprint_line(title, size, status, done=False, tail=""):
    return f"- [{'x' if done else ' '}] **{title}** ({size}) [{status}]{tail}"


def ensure_sprint_section(lines):
    """Add an empty ## Sprint section after the title block, before the first ## section."""
    if section_range(lines, "Sprint"):
        return lines
    h = heads(lines)
    at = min(h.values()) if h else len(lines)
    lines[at:at] = ["## Sprint", "", EMPTY_SPRINT, ""]
    return lines


def plain_group(title):
    """A roadmap's title as it's kept beside a sprint item: without the brackets that would end the note it's in."""
    return re.sub(r"[()\[\]]", "", str(title or "")).strip()


def roadmap_subitems(lines):
    """Open sub-items of every Kit item whose title mentions "roadmap" (one roadmap, or a roadmap
    split into groups such as "Roadmap A: Connections"), in queue order, numbered from 1."""
    items = open_items(lines)
    groups = [it["title"] for it in items
              if not it["parent"] and it["section"] == "Kit" and "roadmap" in it["title"].lower()]
    return [s for g in groups for s in items if s["parent"] == g]
