"""kit_libvolumes: a volume missing from a set (kit-library volumes; 1.10.1). It reads the names in the catalog, opens no file, and changes nothing.

  cmd(lib, argv)       volumes [WORDS] [--in NAME] [--json]
  volume(title)        ("the set's name", [the volumes it holds], how many there are in all or None), or None when it names no volume
  sets(rows)           [{"name", "have": {number: [titles]}, "of", "missing", "under": [titles that may be one of them], "odd"}]

"Volumes 3-4" and "Vol. 3 & 4" are one book holding two volumes, so neither is missing. A volume may also be there under another name (a title with no
number in the same folder, or a set spelled nearly the same): those are named beside the gap for you to look at, never counted as filling it. Nothing in
a name says how long a set is unless it says "3 of 12", so a set that ends early looks whole from here, and the answer says that.
"""
import difflib
import json
import os
import re

import kit_desk as desk

ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
WORDS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
N = r"(?:\d{1,3}|[ivxlc]{1,7}|" + "|".join(WORDS) + r")"
MARK = re.compile(r"(?i)(?<![^\W_])(?:volumes?|vols?\.?|v\.|tomes?)\s*[#.]?\s*(" + N + r")(?![^\W_])((?:\s*(?:-|\u2013|&|,|\+|and|to|through)\s*(?:(?:volumes?|vols?\.?|v\.)\s*)?" + N + r"(?![^\W_]))*)"
                  r"(?:\s*(?:of|/)\s*(\d{1,3})(?!\d))?")
MOST = 150                                   # past this it's a magazine's year or a page count, not a set's volume


def _number(s):
    s = s.lower()
    if s.isdigit():
        return int(s)
    if s in WORDS:
        return WORDS[s]
    n = 0
    for a, b in zip(s, s[1:] + " "):
        n += -ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return n


def volume(title):
    m = MARK.search(title)
    if not m:
        return None
    got = [_number(m.group(1))]
    for join, n in re.findall(r"(?i)(-|\u2013|&|,|\+|\band\b|\bto\b|\bthrough\b)\s*(?:(?:volumes?|vols?\.?|v\.)\s*)?(" + N + r")(?![^\W_])", m.group(2)):
        n = _number(n)
        got += list(range(got[-1] + 1, n + 1)) if join.lower() in ("-", "\u2013", "to", "through") and n - got[-1] < MOST else [n]
    got = sorted({n for n in got if 0 < n <= MOST})
    of = int(m.group(3)) if m.group(3) and got and got[-1] <= int(m.group(3)) <= MOST else None
    return (" ".join(title[:m.start()].strip(" ,.;:-\u2013([").split()), got, of) if got else None


def _flat(s):
    return " ".join(w for w in re.findall(r"[^\W_]+", s.lower()) if w not in ("the", "a", "an"))


def sets(rows):
    """ROWS are (title, path). Files of one set are told by its name before the volume, or by the folder when the title begins with the volume."""
    groups, plain = {}, {}
    for title, path in rows:
        folder, v = os.path.dirname(path), volume(title)
        if not v:
            plain.setdefault(folder, []).append(title)
            continue
        name = v[0] or os.path.basename(folder)
        g = groups.setdefault(_flat(name), {"name": name, "have": {}, "of": None, "folders": set()})
        g["folders"].add(folder)
        g["of"] = max(g["of"] or 0, v[2] or 0) or None
        for n in v[1]:
            if title not in g["have"].setdefault(n, []):
                g["have"][n].append(title)
    out = []
    for key, g in sorted(groups.items()):
        top = max(list(g["have"]) + [g["of"] or 0])
        g["missing"] = [n for n in range(1, top + 1) if n not in g["have"]]
        g["under"] = []
        if g["missing"]:
            g["under"] = [t for f in sorted(g["folders"]) for t in sorted(set(plain.get(f, [])))
                          if set(_flat(t).split()) & set(w for w in key.split() if len(w) > 3) or len(g["have"]) > 2 and len(set(plain[f])) <= 3]
            for other, o in groups.items():                          # the same set under a name spelled another way
                if other != key and (difflib.SequenceMatcher(None, key, other).ratio() >= .85 or key and other and (key in other or other in key)):
                    g["under"] += [t for n in g["missing"] for t in o["have"].get(n, [])]
        out.append(g)
    return out


def _runs(ns):
    out = []
    for n in ns:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" if b > a + 1 else f"{a}, {b}" for a, b in out)


def cmd(lib, argv):
    argv = list(argv)
    as_json, coll, words = desk.flag(argv, "--json"), desk.opt(argv, "--in"), None
    if any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-library volumes [WORDS] [--in NAME] [--json]")
    words = _flat(" ".join(argv)).split()
    cfg, db = lib.load_config(), lib.connect(create=False)
    where, args = (" WHERE collection = ?", [lib.conf.collection(cfg, coll)["name"]]) if coll else ("", [])
    found = [g for g in sets(db.execute("SELECT title, path FROM docs" + where + " ORDER BY path", args)) if set(words) <= set(_flat(g["name"]).split())]
    alone = [g for g in found if len(g["have"]) == 1 and not g["of"]]
    judged = [g for g in found if g not in alone]
    gaps = [g for g in judged if g["missing"]]
    if as_json:
        print(json.dumps([{"name": g["name"], "have": sorted(g["have"]), "of": g["of"], "missing": g["missing"], "perhaps": g["under"]} for g in judged], indent=1, ensure_ascii=False))
        return 1 if gaps else 0
    if not found:
        print("No set in the catalog" + (" with those words" if words else "") + ": Kit goes by a title that says its volume (Vol. 3, Volume III, Vols. 3-4).")
        return 0
    out = []
    for g in gaps:
        both = sorted({t for ts in g["have"].values() for t in ts if len(volume(t)[1]) > 1})
        out.append(f"{g['name']}: no volume {_runs(g['missing'])}. You have {_runs(sorted(g['have']))}" + (f" of {g['of']}" if g["of"] else "") + ".")
        out += [f"   One book holds several: {t}" for t in both[:4]]
        out += [f"   It may be this one, under another name: {t}" for t in list(dict.fromkeys(g["under"]))[:4]]
    if out:
        print(lib.outside("\n".join(out), "the titles in your library", "document"))
    whole = [g for g in judged if not g["missing"]]
    print(f"{desk.plural(len(judged), 'set')} of two volumes or more: " + (f"{len(gaps)} with a gap, " if gaps else "no gap, ") + f"{len(whole)} with every number up to the last you have."
          + (f" {desk.plural(len(alone), 'title')} with one volume alone {'is' if len(alone) == 1 else 'are'} left out: that may be all you meant to own." if alone else ""))
    print("By the titles in the catalog, so a paper copy isn't counted, and a set whose last volumes are missing looks whole unless a title says \"3 of 12\".")
    return 1 if gaps else 0
