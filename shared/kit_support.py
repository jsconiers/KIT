"""kit_support: what goes in a support bundle, checked as it will be sent (1.8.47), for kit-sandbox bundle.

  made_args(words, inventor)     a command's words with their values replaced, inside --option=value and -xVALUE too
  leftovers(entries, originals, inventor)
                                 [(entry, word)]: every word or long number of the originals still in an entry, by any
                                 alphabet. ENTRIES are the finished files, name to text, the README among them: what's
                                 checked is what's written
  outcome(yours, made, inventor, shows)
                                 {"exit", "error", "output", "failed", "same", "why"}: which parts of the two results
                                 match, and whether that shows the failure

Dates, times, and numbers under three digits are kept on purpose, and so are the words the command itself looks for.
Standard library only.
"""
import re

import kit_invent

OPTION = re.compile(r"^(--[A-Za-z][\w-]*)(?:=(.*))?$", re.S)


def value(w, inv):
    """A value as it goes in the command: the command's own words and the dates stay, and the rest is replaced."""
    return inv.plain(w, form=True)


def made_args(words, inv, source=""):
    out = []
    for w in words:
        m = OPTION.match(w)
        if m:
            out.append(m.group(1) + ("=" + value(m.group(2), inv) if m.group(2) is not None else ""))
        elif re.match(r"^-[A-Za-z]", w):
            out.append(w if len(w) == 2 or re.search(rf"[\"']{re.escape(w)}[\"']", source) else w[:2] + value(w[2:], inv))
        else:
            out.append(value(w, inv))
    return out


def marks(texts, inv):
    """The words and the numbers of five digits or more that mustn't be in what goes out."""
    fine = inv.keep | inv.always
    words = {w.lower() for t in texts for w in re.findall(kit_invent.WORD, t)}
    return {w for w in words if w not in fine and (len(w) > 1 or ord(w[0]) > 0x2e7f)}, \
        {n.replace(",", "") for t in texts for n in re.findall(r"\d[\d,]*\d", re.sub(kit_invent.DATE, " ", t))
         if len(n.replace(",", "")) >= 5}


def leftovers(entries, originals, inv):
    words, numbers = marks(originals, inv)
    out = []
    for name, text in entries.items():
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


def outcome(yours, made, inv, shows=""):
    last = lambda r: ([ln for ln in r["err"].splitlines() if ln.strip()] or [""])[-1]  # noqa: E731
    got = {"exit": yours["exit"] == made["exit"], "error": shape(last(yours), inv) == shape(last(made), inv),
           "output": shape(yours["out"], inv) == shape(made["out"], inv)}
    want = " ".join(shows.lower().split())
    seen = [bool(want) and want in " ".join((r["out"] + " " + r["err"]).lower().split()) for r in (yours, made)]
    got["failed"] = yours["exit"] != 0 or seen[0]
    if want and not seen[0]:
        got.update(same=False, why=f"--shows {shows!r} isn't in what the command printed with your own files")
    elif want and not seen[1]:
        got.update(same=False, why=f"with the made-up values it no longer prints {shows!r}")
    elif not got["exit"] or not got["error"]:
        got.update(same=False, why="")
    elif not got["failed"]:
        got.update(same=False, why="both runs ended normally, so there's no failure to compare. If the output itself is "
                                   "what's wrong, name the part that shows it: --shows \"WORDS THE COMMAND PRINTS\"")
    else:
        got.update(same=True, why="")
    return got
