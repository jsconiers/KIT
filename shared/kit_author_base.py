"""kit_author_base: what every part of the author's desk shares: its files, dates, and money (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import json
import os
import pathlib
import re

SHARED_CODE = pathlib.Path(__file__).resolve().parent      # where Kit's shared code is

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
DIR = KIT / "author"
BOOKS = DIR / "books.json"
BIBLES = DIR / "bible"
ROYAL = DIR / "royalties"
LEDGER = ROYAL / "ledger.json"
CHECKLIST = DIR / "launch-checklist.json"
READERS = DIR / "readers"
TEAM = READERS / "team.json"
REQUESTS = READERS / "requests"
PRINT = DIR / "print"
BLURBS = DIR / "blurbs"
BLURB_FILE = BLURBS / "blurbs.json"
BLURB_DRAFTS = BLURBS / "drafts"
PACE = DIR / "pace.json"
FREEZE = DIR / "freeze"
RIGHTS = DIR / "rights"
CHAPTER = re.compile(r"^\s*(?:chapter|ch\.)\s+([0-9]+|[ivxlcdm]+|[a-z]+(?:-[a-z]+)?)\b", re.I)
MS_SUFFIXES = (".docx", ".md", ".txt")
FORMATS = ("ebook", "paperback", "hardcover", "audio", "pdf")
WHERE = ("amazon", "goodreads", "bookbub", "barnes-noble", "apple", "kobo", "blog", "other")
SHARED = KIT / ".install" / "shared"
CONFIG = SHARED / "morning" / "config"
STATUSES = ("writing", "editing", "production", "launched")
KINDS = ("character", "place", "thing", "term")
LAUNCH = [
    (-90, "Final manuscript locked: every edit in"),
    (-75, "Cover final: front, spine, and back, with the back-cover copy"),
    (-60, "ISBNs assigned for each print format (and the ebook, if you use one)"),
    (-60, "Book description, seven keywords, and the categories chosen"),
    (-45, "Author bio and photo current"),
    (-45, "Interior formatted for print, and the ebook file made"),
    (-30, "Proof copy ordered"),
    (-30, "Advance copies out to reviewers"),
    (-21, "Pre-order set up for the ebook"),
    (-21, "Launch team and the announcements planned (your list, your community, events)"),
    (-14, "Proof approved; the files final"),
    (-14, "Website and Amazon Author Central updated"),
    (-7, "Launch posts scheduled and the email to the list drafted"),
    (-5, "Uploads in, staggered when several titles launch the same week (KDP limits new titles a week)"),
    (0, "Launch day: live in every format and marketplace; share the links"),
    (3, "Ask the launch team for their reviews"),
    (7, "The first week's numbers (kit-author royalties)"),
    (14, "A+ content and the series page linked"),
    (30, "Decide on a price promotion or ads"),
]
ATTRS = {"eyes": r"eyes", "hair": r"hair", "father": r"father", "mother": r"mother", "wife": r"wife",
         "husband": r"husband", "tribe": r"tribe", "town": r"(?:town|village|hometown|city)", "home": r"home"}
COLORS = ("brown", "blue", "green", "gray", "grey", "hazel", "black", "dark", "amber", "golden", "red", "white",
          "silver", "auburn", "blond", "blonde")
WORDNUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                      "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDNUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90})
COMMON = set("""The A An And But Or For Nor So Yet He She It They We You I His Her Its Their Our Your My This That These
Those Then There Here When Where While After Before Because If As At By In On Of To From With Into Over Under Out Up
Down Not No Yes Lord God Jesus Christ Spirit Holy Father Son Israel Scripture Bible Chapter Day Days Amen Oh Now Let
What Who Why How All Some Many One Two Three Even Still Only Just Every Each Today Tomorrow Yesterday Psalm
Psalms Mr Mrs Ms Dr Saint St Prayer Reflection Read Reading Week""".split())


class Fail(Exception):
    pass


def setting(key, default=""):
    if os.environ.get(key):
        return os.environ[key]
    try:
        for line in CONFIG.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(rf"^\s*{key}=(.*)$", line)
            if m and m.group(1).strip().strip("\"'"):
                return m.group(1).strip().strip("\"'")
    except OSError:
        pass
    return default


def common_words():
    """Capitalized words that are never a name: the usual ones, and AUTHOR_COMMON_WORDS."""
    return COMMON | {w for w in re.split(r"[\s,]+", setting("AUTHOR_COMMON_WORDS")) if w}


def today():
    s = os.environ.get("KIT_TODAY")
    return dt.date.fromisoformat(s) if s else dt.date.today()


def opt(argv, name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise Fail(f"{name} needs a value")
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return default


def many(argv, name):
    out = []
    while name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise Fail(f"{name} needs a value")
        out.append(argv[i + 1])
        del argv[i:i + 2]
    return out


def parse_day(s):
    s = (s or "").strip().lower().rstrip(".,")
    if s in ("", "today"):
        return today()
    for f in ("%Y-%m-%d", "%d-%b-%Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    for f in ("%d-%b", "%m/%d", "%b %d"):
        try:
            d = dt.datetime.strptime(f"{s} {today().year}", f + " %Y").date()
            return d if d >= today() - dt.timedelta(days=60) else d.replace(year=d.year + 1)
        except ValueError:
            pass
    raise Fail(f"not a date: {s!r} (2027-02-17, 17-Feb, today)")


def fmt(d):
    d = d if isinstance(d, dt.date) else dt.date.fromisoformat(d)
    return f"{d:%a %d-%b-%Y}"


def slug(s, n=48):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n].strip("-") or "book"


def write(path, text, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if private:
        os.chmod(path.parent, 0o700)
        for top in (ROYAL, READERS, BLURBS, FREEZE, DIR / "signing", DIR / "sales", DIR / "audio", DIR / "editions", DIR / "proofs", DIR / "style" / "checks"):
            if (path.parent == top or top in path.parent.parents) and not (top / ".gitignore").exists():
                # Keeps the royalties, the reader team, and the endorsements out of Kit's folder history, whatever
                # the folder's own .gitignore says.
                top.mkdir(parents=True, exist_ok=True)
                os.chmod(top, 0o700)
                (top / ".gitignore").write_text("*\n", encoding="utf-8")
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    if private:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def jload(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads(json.dumps(default))
