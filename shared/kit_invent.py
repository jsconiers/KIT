"""kit_invent: a file's shape with invented values (1.8.46), for kit-sandbox bundle: what a failure needs to show
itself to someone else, and none of what the file says.

  Inventor(keep, seed).text(s, name)   the same text with every word that isn't part of the form replaced by one of the
                                       same length and case, the same word always by the same one, so duplicates,
                                       order, and line lengths stay; numbers of three digits or more replaced by ones
                                       of the same length in the same order of size, one with a decimal point as a
                                       whole; dates and times as they are

KEEP is the words that are part of the form: those the command itself looks for (words_of its source), and only where
a form word can be: a heading, a label before a colon, a table's header row, a JSON key, a [tag], a (word) alone in
brackets. Everywhere else only small words stay. Standard library only.
"""
import ast
import itertools
import json
import random
import re
import unicodedata

SMALL = set("""a an and are as at be by due for from has have in is it no not of on or per so than that the then this to
was were will with yes added updated done open today tomorrow none true false null http https www com org md json txt csv""".split())


def _marks():
    """The combining marks, as ranges for a character class: a letter's vowel signs and accents go with it."""
    out, start, last = [], None, None
    for c in range(0x300, 0xfe30):
        if unicodedata.category(chr(c))[0] == "M":
            if start is None:
                start = c
            last = c
        elif start is not None:
            out.append(f"{chr(start)}-{chr(last)}")
            start = None
    return "".join(out + ([f"{chr(start)}-{chr(last)}"] if start is not None else []))


# A word in any alphabet (1.8.47: only the Latin one was replaced).
WORD = rf"[^\W\d_](?:[^\W\d_]|[{_marks()}])*"
DATE = (r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?|\d{1,2}-(?:Jan|Feb|Mar|Apr|May|"
        r"Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:-\d{4})?|\d{1,2}:\d{2}(?::\d{2})?|\d{8}T\d{6}Z?|"
        r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b")
DEC = r"(?<![\d.])(?:\d{1,3}(?:,\d{3})+|\d+)\.\d+(?!\d|\.\d)"         # a version or an address has two points, and isn't one
PIECE = re.compile(rf"(?P<date>{DATE})|(?P<dec>{DEC})|(?P<num>\d[\d,]*\d|\d)|(?P<word>{WORD})")
CONS, VOW = "bcdfghklmnprstvz", "aeiou"


class Crowded(Exception):
    """There aren't enough numbers of one length to replace all of these with others that were never in the files."""


def words_of(source):
    """The words a command's own source looks for or prints, lower case: its headings, labels, tags, and keys are among them. SOURCE is
    a file's text, or a list of them. What's only in its help and comments, or in quotes in an example, isn't: a name used to show how
    a command is typed says nothing about what its files hold (1.9.3)."""
    out = set()
    for text in [source] if isinstance(source, str) else source:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            out |= {w.lower() for w in re.findall(r"[A-Za-z]{2,}", text)}
            continue
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                out |= {w.lower() for w in re.findall(r"[A-Za-z]{2,}", re.sub(r"[\"\u201c][^\"\u201c\u201d]{2,60}[\"\u201d]", " ", n.value))}
    return out


def _distinct(rng, size, n, avoid):
    """N different numbers of SIZE digits, none of them in AVOID when there's room, in order."""
    lo, hi = 10 ** (size - 1), 10 ** size
    free = hi - lo - sum(1 for x in avoid if lo <= int(x) < hi)
    if free < n and size <= 3:
        return sorted(rng.sample(range(lo, hi), n)) if hi - lo >= n else list(range(lo, lo + n))
    if free < n:
        raise Crowded(f"{n:,} different {size}-digit numbers: there are only {free:,} others to put in their place")
    if hi - lo <= 1_000_000:
        return sorted(rng.sample([x for x in range(lo, hi) if str(x) not in avoid], n))
    got = set()
    while len(got) < n:                  # one at a time: a range this wide can't be counted (1.8.47)
        x = rng.randrange(lo, hi)
        if str(x) not in avoid:
            got.add(x)
    return sorted(got)


def _digits(n):
    return len(re.sub(r"\D", "", n.partition("e")[0]).lstrip("0"))


def _floats(text):
    """The numbers with a decimal point in JSON text as Python reads them: 1.10 and 1.1 are one, and so are 5e-06 and 0.000005."""
    out = []
    if text.lstrip()[:1] not in ("[", "{"):
        return out
    try:
        json.loads(text, parse_float=lambda s: out.append(float(s)))
    except ValueError:
        for ln in text.splitlines():
            try:
                json.loads(ln, parse_float=lambda s: out.append(float(s)))
            except ValueError:
                continue
    return [x for x in out if x == x and abs(x) != float("inf")]


class Inventor:
    def __init__(self, keep=(), always=(), seed=0, names=()):
        """NAMES are words typed as somebody's: a small word that's also a name ("Will") goes like any other."""
        self.keep, self.always = set(keep) - set(names), {w.lower() for w in always} | (SMALL - set(names))
        self.dec = {}
        self.rng = random.Random(seed)
        self.words, self.used, self.nums, self.real = {}, set(), {}, set()

    def learn(self, texts):
        """The numbers in all the files, replaced together so their order by size stays, and the words, so that none is
        made up again."""
        texts = list(texts)
        self.real |= {w.lower() for t in texts for w in re.findall(WORD, t)}
        self.decimals({m.group("dec").replace(",", "") for t in texts for m in PIECE.finditer(t) if m.group("dec")}
                      | {repr(abs(x)) for t in texts for x in _floats(t)})
        by_len = {}
        for t in texts:
            for m in PIECE.finditer(t):
                n = (m.group("num") or "").replace(",", "")
                if len(n) >= 3:
                    by_len.setdefault(len(n), set()).add(n)
        for size, have in by_len.items():
            self.nums.update(zip(sorted(have), map(str, _distinct(self.rng, size, len(have), have))))

    def decimals(self, have):
        """Every number with a decimal point and three digits or more gets another one: as many digits on each side of the point, and
        in the same order by size among those written alike."""
        have, by = [d for d in have if d not in self.dec and _digits(d) >= 3], {}
        taken = {float(d) for d in [*have, *self.dec, *self.dec.values()]}
        for d in have:
            whole, _p, part = d.partition(".")
            by.setdefault((len(whole), whole == "0", len(part.partition("e")[0]), part.partition("e")[2]), []).append((float(d), d))
        for (size, zero, places, power), rows in sorted(by.items()):
            lo, hi, made = 0 if zero else 10 ** (size - 1), 1 if zero else 10 ** size, []
            for _r in rows:
                for _t in range(2000):
                    new = f"{self.rng.uniform(lo, hi):.{places}f}" if places else str(self.rng.randrange(lo, hi))
                    new += f"e{power}" if power else ""
                    if float(new) not in taken and len(new.partition(".")[0].partition("e")[0]) == size:
                        break
                else:
                    raise Crowded(f"more numbers like {'9' * size}.{'9' * places} than there are others to put in their place")
                taken.add(float(new))
                made.append((float(new), new))
            self.dec.update((d, new) for (_x, d), (_y, new) in zip(sorted(rows), sorted(made)))

    def decimal(self, n):
        plain = n.replace(",", "")
        if _digits(plain) < 3:
            return n
        if plain not in self.dec:
            self.decimals({plain})
        whole, _p, part = self.dec[plain].partition(".")
        return f"{int(whole):,}.{part}" if "," in n else self.dec[plain]

    def word(self, w):
        k = w.lower()
        if k not in self.words:
            for tries in itertools.count():                       # one of the same length, and a longer one only when 200 of those were taken (1.10.2)
                made = "".join((CONS if (i + tries) % 2 == 0 else VOW)[self.rng.randrange(16 if (i + tries) % 2 == 0 else 5)]
                               for i in range(len(k) + tries // 200))
                if made not in self.used and made not in self.real and made != k and made not in self.always:
                    break
            self.used.add(made)
            self.words[k] = made
        made = self.words[k]
        return made.upper() if w.isupper() and len(w) > 1 else made.capitalize() if w[0].isupper() else made

    def number(self, n):
        plain = n.replace(",", "")
        if len(plain) < 3:
            return n
        if plain not in self.nums:
            self.nums[plain] = str(_distinct(self.rng, len(plain), 1, set(self.nums) | {plain})[0])
        out, digits = "", iter(self.nums[plain])
        for c in n:
            out += c if c == "," else next(digits)
        return out

    def plain(self, s, form=False):
        def one(m):
            if m.group("date"):
                return m.group(0)
            if m.group("dec"):
                return self.decimal(m.group(0))
            if m.group("num"):
                return self.number(m.group(0))
            w = m.group(0)
            return w if w.lower() in self.always or (form and w.lower() in self.keep) else self.word(w)
        return PIECE.sub(one, s)

    def line(self, ln):
        """One line of Markdown, a config file, or plain text."""
        m = re.match(r"^(\s*(?:#{1,6}|[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?)(.*)$", ln, re.S)
        head, rest = (m.group(1), m.group(2)) if m else ("", ln)
        if head.lstrip().startswith("#"):
            return head + self.plain(rest, form=True)
        # the pieces a program reads by name: LABEL: at the start, KEY=, [tag], (word)
        out, at = [], 0
        for p in re.finditer(r"^\*{0,2}[A-Za-z][\w /-]{0,40}:(?=\*{0,2}(?:\s|$))|^[A-Z][A-Z0-9_]+(?==)|\[[a-z -]{2,20}\]|"
                             r"\([a-z]{2,20}\)", rest):
            out += [self.plain(rest[at:p.start()]), self.plain(p.group(0), form=True)]
            at = p.end()
        return head + "".join(out) + self.plain(rest[at:])

    def data(self, x):
        if isinstance(x, dict):
            return {(k if k.lower() in self.keep else self.plain(k, form=True)): self.data(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.data(v) for v in x]
        if isinstance(x, str):
            return x if x.lower() in self.keep and re.fullmatch(r"[a-z_-]{2,20}", x) else self.plain(x)
        if isinstance(x, bool) or x is None:
            return x
        if isinstance(x, int):
            return (-1 if x < 0 else 1) * int(self.number(str(abs(x))))
        if isinstance(x, float):
            n = repr(abs(x))
            return (float(self.decimal(n)) if re.fullmatch(r"\d+(?:\.\d+)?(?:e-?\d+)?", n) else x) * (-1 if x < 0 else 1)
        return x

    def text(self, s, name=""):
        if name.endswith((".json", ".jsonl")):
            try:
                if name.endswith(".json"):
                    return json.dumps(self.data(json.loads(s)), indent=1, ensure_ascii=False) + "\n"
                return "".join(json.dumps(self.data(json.loads(ln)), ensure_ascii=False) + "\n" for ln in s.splitlines()
                               if ln.strip())
            except ValueError:
                pass                     # a damaged file may be the failure: it goes on as text, damage and all
        out, table = [], False
        lines = s.split("\n")
        for i, ln in enumerate(lines):
            row = ln.lstrip().startswith("|") or name.endswith((".csv", ".tsv"))
            first = row and not table
            table = row
            out.append(self.plain(ln, form=True) if first else self.line(ln))
        return "\n".join(out)

    def kept(self, texts):
        """The words in the invented files that came through as they were, for the owner to look over."""
        made = set(self.words.values())
        have = {w.lower() for t in texts for w in re.findall(WORD, t)}
        return sorted(w for w in have if w not in made and w not in SMALL and len(w) > 1)
