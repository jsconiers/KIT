"""kit_support: what goes in a support bundle, checked as it will be sent (1.8.47), for kit-sandbox bundle.

  made_args(words, inventor)     a command's words with their values replaced, inside --option=value and -xVALUE too
  leftovers(entries, originals, inventor)
                                 [(entry, word)]: every word or long number of the originals still in an entry, by any
                                 alphabet. ENTRIES are the finished files, name to text, the README among them: what's
                                 checked is what's written
  outcome(yours, made, inventor, shows)
                                 {"exit", "error", "output", "failed", "same", "why"}: which parts of the two results
                                 match, and whether that shows the failure

  smallest(files, test, limit)   the fewest rows of FILES that still make TEST true (1.9.2; every list looked at, 1.9.3)

Dates, times, and numbers under three digits are kept on purpose, and so are the words the command itself looks for.
Standard library only.
"""
import json
import re
import time

import kit_invent

OPTION = re.compile(r"^(--[A-Za-z][\w-]*)(?:=(.*))?$", re.S)


def declared(w, source, place=9):
    """Whether W is the command's own syntax and not something typed into it: a word its source has in quotes by itself, in small
    letters ("add", "bill"), or an ID like U1. Only the first two words can be a subcommand; further on, a word is a value."""
    return bool(re.fullmatch(r"[A-Za-z]{1,2}-?\d{1,2}", w) or place < 2 and re.fullmatch(r"[a-z][a-z-]*", w)
                and re.search(rf"[\"']{re.escape(w)}[\"']", source))


def typed(words, source):
    """The words of a command that are values, in small letters: they're replaced everywhere, even where the command has a word
    that's spelled the same (1.9.3: a name that also stood in the source stayed in what was saved)."""
    out, place, option = set(), 0, ""
    for w in words:
        m = OPTION.match(w)
        v = m.group(2) or "" if m else "" if re.match(r"^-[A-Za-z]$", w) else w[2:] if re.match(r"^-[A-Za-z]", w) else w
        if v and not (not m and declared(v, source, 0 if option and re.search(rf"[\"']{re.escape(v)}[\"']", source) else place)):
            out |= {x.lower() for x in re.findall(kit_invent.WORD, v)}
        place, option = place + (0 if m or w.startswith("-") else 1) if not option else place, w if m and m.group(2) is None else ""
    return out


def made_args(words, inv, source=""):
    out, place, option = [], 0, ""
    for w in words:
        m, was = OPTION.match(w), option
        option = w if m and m.group(2) is None else ""
        if m:
            out.append(m.group(1) + ("=" + inv.plain(m.group(2)) if m.group(2) is not None else ""))
        elif re.match(r"^-[A-Za-z]", w):
            out.append(w if len(w) == 2 or re.search(rf"[\"']{re.escape(w)}[\"']", source) else w[:2] + inv.plain(w[2:]))
        else:
            out.append(w if declared(w, source, 0 if was else place) else inv.plain(w))
            place += not was
    return out


def marks(texts, inv):
    """The words and the numbers of five digits or more that mustn't be in what goes out."""
    fine = inv.keep | inv.always
    words = {w.lower() for t in texts for w in re.findall(kit_invent.WORD, t)}
    return {w for w in words if w not in fine and (len(w) > 1 or ord(w[0]) > 0x2e7f)}, \
        {n.replace(",", "") for t in texts for n in re.findall(r"\d[\d,]*\d", re.sub(kit_invent.DATE, " ", t))
         if len(n.replace(",", "")) >= 5}


def names(words, source):
    """The small words among a command's values that are somebody's name there: "Will" anywhere, and another one written with a capital
    where a sentence wouldn't have it ("An Nguyen", "Pat So")."""
    out, place, option = set(), 0, ""
    for w in words:
        m = OPTION.match(w)
        v = m.group(2) or "" if m else "" if re.match(r"^-[A-Za-z]$", w) else w[2:] if re.match(r"^-[A-Za-z]", w) else w
        if v and not (not m and declared(v, source, 0 if option else place)):
            said = re.findall(kit_invent.WORD, v)
            for i, x in enumerate(said):
                if x.lower() in kit_invent.SMALL and (x == "Will" or x.lower() == "will" and len(said) == 1 or x[0].isupper() and x.lower() not in ("a", "the")
                                                      and (i or len(said) == 1 or said[1][0].isupper())):
                    out.add(x.lower())
        place, option = place + (0 if m or w.startswith("-") else 1) if not option else place, w if m and m.group(2) is None else ""
    return out


def points(texts):
    """{size: as written} of the numbers with a decimal point and four digits or more: 11.7891, 11.78910 and 1.17891e1 are one."""
    out = {}
    for t in texts:
        for n in re.findall(r"(?<![\w.])\d[\d,]*\.\d+(?:[eE][-+]?\d+)?(?!\w|\.\d)", re.sub(kit_invent.DATE, " ", t)):
            if len(re.sub(r"\D", "", re.split("[eE]", n)[0]).strip("0")) >= 4:
                out.setdefault(float(n.replace(",", "")), n)
    return out


def leftovers(entries, originals, inv, fixed=""):
    """FIXED is the wording every bundle has: a small word that was typed as somebody's name isn't looked for in that."""
    words, numbers = marks(originals, inv)
    out, dots, ours = [], points(originals), {ln.strip() for ln in fixed.splitlines()}
    for name, text in entries.items():
        out += [(name, n) for x, n in sorted(points([text]).items()) if x in dots]
        text = "\n".join(ln for ln in text.split("\n") if ln.strip() not in ours)
        whole = name + "\n" + text
        have = {w.lower(): w for w in re.findall(kit_invent.WORD, whole)}
        out += [(name, have[w]) for w in sorted(set(have) & words)]
        nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*\d", whole)}
        out += [(name, n) for n in sorted(nums & numbers)]
    return out


def shape(text, inv):
    """A text's lines with their values left out: the command's own words and the marks, in no order."""
    rows = []
    for ln in text.splitlines():
        r = " ".join(w for w in re.findall(rf"{kit_invent.WORD}|[^\w\s]", ln) if w.lower() in inv.keep or not w[0].isalpha())
        if r:
            rows.append(r)
    return sorted(rows)


def evidence(r, inv):
    """What a result says went wrong that isn't one of your values: the command's own words, and an error's kind."""
    last = ([ln for ln in r["err"].splitlines() if ln.strip()] or [""])[-1]
    said = last + "\n" + r["out"]
    return {w.lower() for w in re.findall(kit_invent.WORD, said) if len(w) > 2 and w.lower() in inv.keep} | set(re.findall(r"(?m)^\w*(?:Error|Exception|Warning)\b", last))


def outcome(yours, made, inv, shows=""):
    last = lambda r: ([ln for ln in r["err"].splitlines() if ln.strip()] or [""])[-1]  # noqa: E731
    got = {"exit": yours["exit"] == made["exit"], "error": shape(last(yours), inv) == shape(last(made), inv),
           "output": shape(yours["out"], inv) == shape(made["out"], inv)}
    silent = not last(yours).strip() and not last(made).strip()           # what went wrong isn't on the error stream
    want = " ".join(shows.lower().split())
    seen = [bool(want) and want in " ".join((r["out"] + " " + r["err"]).lower().split()) for r in (yours, made)]
    got["failed"] = yours["exit"] != 0 or seen[0]
    if want and not seen[0]:
        got.update(same=False, why=f"--shows {shows!r} isn't in what the command printed with your own files")
    elif want and not seen[1]:
        got.update(same=False, why=f"with the made-up values it no longer prints {shows!r}")
    elif not got["exit"] or not got["error"]:
        got.update(same=False, why="")
    elif silent and got["failed"] and not want and not got["output"]:
        got.update(same=False, why="neither run says what went wrong on the error stream, and what they print differs. Name the part "
                                   "that shows the failure: --shows \"WORDS THE COMMAND PRINTS\"")
    elif got["failed"] and not want and not evidence(yours, inv) & evidence(made, inv):
        got.update(same=False, why="it can't be told whether that's the same failure: with your values left out, nothing is left of what it said. Name "
                                   "the part that shows it: --shows \"WORDS THE COMMAND PRINTS\"")
    elif not got["failed"]:
        got.update(same=False, why="both runs ended normally, so there's no failure to compare. If the output itself is "
                                   "what's wrong, name the part that shows it: --shows \"WORDS THE COMMAND PRINTS\"")
    else:
        got.update(same=True, why="")
    return got


def _lists(name, text):
    """[(rows, how to put fewer of them back)]: each list in a JSON file, the longest first, or the lines after a heading row."""
    if name.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        spots = []

        def walk(x, path):
            if isinstance(x, list) and x:
                spots.append((len(x), path))
            for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ()):
                walk(v, path + [k])
        walk(data, [])

        def spot(path):
            at = data
            for k in path:
                at = at[k]

            def back(rows):
                if not path:
                    return json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
                out = json.loads(text)
                into = out
                for k in path[:-1]:
                    into = into[k]
                into[path[-1]] = rows
                return json.dumps(out, indent=1, ensure_ascii=False) + "\n"
            return path, list(at), back
        if data is not None:
            return [spot(path) for _n, path in sorted(spots, key=lambda s: -s[0])]
    lines = text.splitlines(keepends=True)
    head = 1 if name.endswith((".csv", ".tsv")) and lines else 0
    return [([], lines[head:], lambda rows: "".join(lines[:head] + rows))]


def smallest(files, test, limit=120.0):
    """FILES, {name: text}, with as many rows taken out as possible while TEST(files) stays true: halves, then smaller pieces, then
    one at a time (delta debugging), in every list of every file, over again until a whole round takes nothing out. (files, tries,
    finished): not finished when LIMIT seconds ran out first."""
    t0, tries, cur = time.monotonic(), 0, dict(files)
    again = True
    while again:
        again = False
        for name in sorted(cur, key=lambda n: -len(cur[n])):
            done = set()
            while True:                                       # the lists change as rows go, so they're found again each time
                spot = next((s for s in _lists(name, cur[name]) if json.dumps(s[0]) not in done and s[1]), None)
                if not spot:
                    break
                done.add(json.dumps(spot[0]))
                _path, rows, back = spot
                size = max(1, len(rows) // 2)
                while rows:
                    i, cut = 0, False
                    while i < len(rows):
                        if time.monotonic() - t0 > limit:
                            return cur, tries, False
                        less = rows[:i] + rows[i + size:]
                        tries += 1
                        if test(dict(cur, **{name: back(less)})):
                            rows, cut, again = less, True, True
                            cur[name] = back(less)
                        else:
                            i += size
                    if size == 1 and not cut:
                        break
                    size = max(1, size // 2) if not cut or size > len(rows) else size
    return cur, tries, True
