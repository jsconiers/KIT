"""kit_author_shortcite: a shortened reference that fits two works (kit-author cited FILE... --short; 1.10). It reads each file's own list of
references and the text above it, and changes nothing.

  pairs(rows)          [(kind, year, [groups])]: the works in one list that a short form can't tell apart. "year" is one name and one year;
                       "name" is one name whatever the year, which a form with no year ("Marlowe 45") can't tell apart
  uses(body, who, year, groups)  the short forms in the text that name WHO and that YEAR with no letter, as they're written
  bare(body, who, groups)        the short forms that name WHO and a page and no year

A list is one file's: two chapters that each have a list of their own don't confuse each other.
"""
import re

from kit_author_cited import _flat, _names, files_of, read, sources

AND = r"(?:,?\s+(?:and|&)\s+(?P<other>[^\W\d][\w'\u2019-]+)|,?\s+et\s+al\.?)?"
SMALL = ("", "the", "a", "an", "of", "and", "in", "on", "to", "for")


def _tell(groups):
    """The fewest words of each title, from its start, that no other of them starts with."""
    titles = [g[0]["title"] for g in groups]
    out = []
    for i, t in enumerate(titles):
        words = t.split()
        n = next((n for n in range(1, len(words) + 1) if _flat(words[n - 1]) not in SMALL
                  and not any(_flat(o).startswith(_flat(" ".join(words[:n]))) for j, o in enumerate(titles) if j != i)), len(words))
        out.append(" ".join(words[:n]).rstrip(",.:;"))
    return out


def pairs(rows):
    by = {}
    for g in sources(rows):
        by.setdefault(_flat(g[0]["who"]), []).append(g)
    out = []
    for _who, groups in sorted(by.items()):
        if len(groups) < 2:
            continue
        years = {}
        for g in groups:
            for y in {e["year"] for e in g if e["year"]}:
                years.setdefault(y, []).append(g)
        out += [("year", y, gs) for y, gs in sorted(years.items()) if len(gs) > 1]
        out.append(("name", None, groups))
    return out


def _others(g):
    """The names in a reference before its title: who else wrote it."""
    line = g[0].get("line", "")
    at = line.find(g[0]["title"])
    return {_flat(w) for w in re.findall(r"[^\W\d_][\w'\u2019-]+", line[:at] if at > 0 else "")}


def _open(m, groups):
    """Whether the short form in M could still be more than one of GROUPS: a second author's name can settle it."""
    other = m.groupdict().get("other")
    return not other or sum(1 for g in groups if _flat(other) in _others(g)) != 1


def uses(body, who, year, groups):
    pat = re.compile(rf"(?<!\w){re.escape(who)}{AND}(?:['\u2019]s)?,?\s*\(?\s*{year}(?![\da-z])")
    said = [" ".join(m.group(0).split()) for m in pat.finditer(body) if _open(m, groups)]
    return [x + ")" if "(" in x else x for x in said]


def bare(body, who, groups):
    pat = re.compile(rf"\(\s*(?:see\s+)?{re.escape(who)}{AND},?\s+(?:pp?\.\s*)?(?!(?:1[5-9]|20)\d\d\b)\d{{1,4}}(?:\s*[-\u2013]\s*\d{{1,4}})?\s*\)")
    return [" ".join(m.group(0).split()) for m in pat.finditer(body) if _open(m, groups)]


def _count(found):
    seen = {}
    for x in found:
        seen[x] = seen.get(x, 0) + 1
    return "; ".join(f"\"{x}\"" + (f" ({n} times)" if n > 1 else "") for x, n in list(seen.items())[:6]) + (f"; and {len(seen) - 6} more" if len(seen) > 6 else "")


def cmd_short(argv):
    """kit-author cited FILE|FOLDER... --short. 1 when a short form could be two works, or a file couldn't be read."""
    files = files_of([a for a in argv if a not in ("--short", "--all")])
    found, unread, no_list, lost, works = 0, [], [], 0, 0
    for f in files:
        try:
            body, rows, n, had = read(f)
        except Exception as e:  # noqa: BLE001 - one file that can't be read is named, and the rest are still read
            unread.append(f"{f.name} ({type(e).__name__}: {str(e)[:80]})")
            continue
        lost += n
        if not had:
            no_list.append(f)
            continue
        works += len(sources(rows))
        for kind, year, groups in pairs(rows):
            who = groups[0][0]["who"]
            at = uses(body, who, year, groups) if kind == "year" else bare(body, who, groups)
            letters = [g[0]["letter"] for g in groups]
            lettered = kind == "year" and all(letters) and len(set(letters)) == len(letters)
            if not at and (kind == "name" or lettered):
                continue                                   # nothing in the text is unclear, and the list already tells them apart
            found += 1
            print(f"{_names([f], files)}: {who}" + (f", {year}" if year else "") + f", fits {len(groups)} works:")
            for g, s in zip(groups, _tell(groups)):
                e = g[0]
                print(f"  {e['title']}" + (f" ({e['year']}{e['letter']})" if e["year"] else " (no year)") + (f": cite it as {year}{e['letter']}" if lettered else f": tell it by \"{s}\""))
            print("  In the text: " + (_count(at) if at else "no short form Kit can read uses it yet") + ".")
            if kind == "year" and not lettered:
                print(f"  Where the style cites a year, letter them in the list and the text ({year}a, {year}b); otherwise add the short title.")
            elif kind == "name":
                print("  The short title settles each one.")
    if unread:
        print("Couldn't read: " + "; ".join(unread))
    if no_list:
        print("No list of references (a line by itself that says References, Works Cited, or Bibliography) in: " + _names(no_list, files))
    if lost:
        print(f"{lost} line{'s' if lost != 1 else ''} in the lists had no author and title Kit could find: look at those yourself.")
    print(f"{works} work{'s' if works != 1 else ''} read: " + (f"{found} short form{'s' if found != 1 else ''} could be more than one of them." if found else "no short form found that fits two of them." if works else "nothing to compare.")
          + " By the words of each list and the citations Kit can read in the text; footnotes and \"ibid.\" aren't read. No file was changed.")
    return 1 if found or unread else 0
