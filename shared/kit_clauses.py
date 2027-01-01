"""kit_clauses: a new agreement beside your earlier ones, clause by clause (kit-pdfdiff clauses NEW EARLIER...; 1.10.1): what's new, missing, or changed.
It only reads, and it gives no legal advice: it can't say what a clause means, or whether to sign.

  clauses(path)            [(title, text)] of an agreement: a heading, "4. Termination. Either party ...", or "TERMINATION" on a line of its own
  pairs(new, old)          {place in NEW: place in OLD}: by title, then by what the title is about, then by the words
  cmd(argv)                the report

Names it knows a clause by (KINDS) only pair one agreement's "Ending this agreement" with another's "Termination"; the words decide what changed.
"""
import pathlib
import re

import kit_desk as desk
import kit_docdiff as dd
import kit_doctext as doc

USAGE = "kit-pdfdiff clauses NEW EARLIER [EARLIER ...] [--all]"
OPENING = "(before the first clause)"
KINDS = {"grant of rights": r"\bgrant\b|\brights? (?:granted|licensed)|\blicen[cs]e\b", "royalties": r"\broyalt", "advance": r"\badvance\b", "payment": r"\bpayment|\bfee\b|\bfees\b|\bhonorari|\bcompensation", "accounting": r"\baccount|\baudit|\bstatements?\b",
         "term": r"^(?:the )?term$|\bterm of\b|\bduration\b|\blength of\b", "termination": r"\bterminat|\bending\b|\bcancel", "reversion": r"\brever[st]|\bout of print\b", "territory": r"\bterritor", "competing work": r"\bcompet|\bexclusiv",
         "option": r"\boption\b|\bnext (?:book|work)\b|\bfirst refusal\b", "warranties": r"\bwarrant|\brepresentation", "indemnity": r"\bindemn|\bhold harmless|\bliabil", "copyright": r"\bcopyright|\bownership\b|\bintellectual property\b",
         "recording": r"\brecord(?:ing|ed)?\b|\bstream|\bvideo\b|\bphotograph", "travel": r"\btravel|\blodging|\bexpenses?\b|\baccommodation", "delivery": r"\bdeliver|\bmanuscript\b|\bdeadline", "editing": r"\bedit(?:s|ing|orial)?\b|\brevision|\bapproval",
         "disputes": r"\bdispute|\barbitrat|\bgoverning law\b|\bjurisdiction\b|\bapplicable law\b", "events beyond control": r"\bforce majeure\b|\bbeyond (?:\w+ ){0,2}control\b|\bacts? of god\b", "assignment": r"\bassign", "notices": r"^notices?$",
         "whole agreement": r"\bentire agreement\b|\bwhole agreement\b|\bamend|\bmodification", "confidentiality": r"\bconfiden", "materials": r"\bbooks? (?:sales|table)\b|\bmaterials?\b", "promotion": r"\bpromot|\bpublicity|\bmarketing"}
NUM = r"(?:(?:article|section|clause|paragraph)\s+)?(?:\d{1,2}(?:\.\d{1,2})*|[IVXLC]{1,5}|[A-Z])[.):]\s*|(?:article|section|clause)\s+(?:\d{1,2}|[IVXLC]{1,5})\s*[-\u2013\u2014:]?\s*"
RUN_IN = re.compile(rf"(?i:({NUM})?)([A-Z][\w ,&/'\u2019()-]{{2,60}}?)\s*[.:]\s+(\S.*)$", re.S)
ALONE = re.compile(rf"(?i:({NUM})?)([A-Z][\w ,&/'\u2019()-]{{2,70}}?)[.:]?$")
SMALL = set("a an and or of the to in for by on with".split())
FIGURE = re.compile(r"(?:[$\u20ac\u00a3]\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|percent\b|(?:business |calendar )?(?:days?|weeks?|months?|years?|hours?)\b|copies\b|words\b)?|\b(?:one|two|three|four|five|six|seven|ten|twelve|thirty|sixty|ninety)\s+(?:\(\d+\)\s+)?(?:business |calendar )?(?:days?|weeks?|months?|years?)\b", re.I)


def titled(t, numbered):
    """Whether words read as a clause's title: short, and in capitals or title case unless a number stands before them."""
    ws = [w for w in re.findall(r"[^\W\d_][\w'\u2019]*", t)]
    return bool(ws) and len(ws) <= 8 and (numbered and len(ws) <= 6 or t.isupper() or len(ws) <= 5 and all(w[0].isupper() or w in SMALL for w in ws) and ws[0].lower() not in ("the", "this", "a", "an", "if", "in", "no", "each", "it"))


def clauses(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    if p.suffix.lower() not in doc.READABLE:
        raise desk.Fail(f"{p.name}: an agreement is .docx, .pdf, .md, or .txt")
    try:
        blocks = [("heading" if b.kind == "heading" else "para", b.text, b.level) for b in doc.blocks(p)]
    except Exception as e:  # noqa: BLE001 - a file that can't be read is said plainly
        raise desk.Fail(f"can't read {p.name} ({getattr(e, 'why', None) or type(e).__name__})")
    out = [[OPENING, []]]
    for kind, text, _level in blocks:
        bare = re.sub(rf"^(?i:{NUM})(?=[A-Z])", "", text).strip(" .:")
        m, a = RUN_IN.match(text), ALONE.match(text)
        if kind == "heading":
            out.append([bare or text, []])
        elif m and titled(m.group(2), bool(m.group(1))):
            out.append([m.group(2).strip(), [m.group(3)]])
        elif a and titled(a.group(2), False) and (a.group(1) or text.isupper()):
            out.append([a.group(2).strip(), []])
        else:
            out[-1][1].append(text)
    if len(out) > 2 and re.search(r"(?i)\b(?:agreement|contract)$", out[1][0]):      # the document's own name, and who it's between
        out[0][1] += out.pop(1)[1]
    rows = [(t.title() if t.isupper() else t, " ".join(" ".join(x).split())) for t, x in out]
    rows = [r for r in rows if r[1]]
    if not rows:
        raise desk.Fail(f"{p.name} has no words Kit can read (a scan?)")
    return rows


def kind_of(title):
    return {k for k, rx in KINDS.items() if re.search(rx, title, re.I)}


def bag(text):
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in ("shall", "will", "this", "that", "with", "from", "such", "agreement", "author", "publisher", "speaker", "party", "parties")}


def alike(a, b):
    """0 to 1: how much of the two clauses' words they share."""
    x, y = bag(a), bag(b)
    return len(x & y) / len(x | y) if x | y else 0


def pairs(new, old):
    scored = []
    for i, (t, x) in enumerate(new):
        for j, (u, y) in enumerate(old):
            if (t == OPENING) != (u == OPENING):
                continue
            s = alike(x, y) + (1 if dd.section_key(t) == dd.section_key(u) else .5 if kind_of(t) & kind_of(u) else 0)
            if s >= .5:
                scored.append((s, i, j))
    out, used = {}, set()
    for s, i, j in sorted(scored, key=lambda r: (-r[0], r[1], r[2])):
        if i not in out and j not in used:
            out[i] = j
            used.add(j)
    return out


def same(a, b):
    return doc.norm(dd.tidy(a)) == doc.norm(dd.tidy(b))


def figures(text):
    return list(dict.fromkeys(" ".join(m.group(0).lower().split()) for m in FIGURE.finditer(text)))


def changes(old, new, limit=6):
    """What changed in a clause, a line for each sentence."""
    units = lambda t: dd.units_of([t], ["para"])  # noqa: E731
    got = dd.diff_units(units(old), units(new))
    say = {"added": lambda c: "+ " + dd.clip(c["new"]), "removed": lambda c: "- " + dd.clip(c["old"]), "changed": lambda c: "~ " + dd.clip(dd.inline(c["words"]), 420)}
    return [say[c["op"]](c) for c in got[:limit]] + ([f"and {len(got) - limit} more"] if len(got) > limit else [])


def cmd(argv):
    argv = list(argv)
    every = desk.flag(argv, "--all")
    if len(argv) < 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail(USAGE)
    new, olds = clauses(argv[0]), [(pathlib.Path(f).name, clauses(f)) for f in argv[1:]]
    if len(new) < 2:
        print(f"{pathlib.Path(argv[0]).name}: Kit found no clause titles in it, so it can't be set beside the others by clause. Two versions of one document: kit-pdfdiff A B.")
        return 1
    matched = [pairs(new, old) for _n, old in olds]
    fresh, changed, plain = [], [], []
    for i, (title, text) in enumerate(new):
        if title == OPENING:
            continue
        have = [(alike(text, olds[k][1][m[i]][1]) + same(text, olds[k][1][m[i]][1]), k, olds[k][1][m[i]]) for k, m in enumerate(matched) if i in m]
        if not have:
            fresh.append(f"  {title}: \"{dd.clip(text, 260)}\"")
            continue
        _s, k, (was, words) = max(have, key=lambda h: (h[0], -h[1]))
        where = olds[k][0] + (f", where it's \"{was}\"" if dd.section_key(was) != dd.section_key(title) else "")
        if same(text, words):
            plain.append(f"  {title}: as in {where}")
            continue
        a, b = figures(words), figures(text)
        gone, came = [x for x in a if x not in b], [x for x in b if x not in a]
        changed.append("\n".join([f"  {title}, against {where}:"] + ([f"      numbers: {', '.join(gone) or 'none'} before; {', '.join(came) or 'none'} now"] if gone or came else []) + [f"      {x}" for x in changes(words, text)]))
    whole, missing, moved, seen = doc.norm(" ".join(x for _t, x in new)), [], [], []
    for k, (name, old) in enumerate(olds):
        for j, (title, text) in enumerate(old):
            if title == OPENING or j in matched[k].values():
                continue
            if any(dd.section_key(title) == dd.section_key(t) or kind_of(title) & kind_of(t) and alike(text, x) >= .5 for t, x in seen):
                continue
            seen.append((title, text))
            ss = [s for s in doc.sentences(text) if len(s.split()) > 4]
            kept = [s for s in ss if doc.norm(s) in whole]
            also = [n for q, (n, o) in enumerate(olds) if q != k and any(dd.section_key(title) == dd.section_key(t) for t, _x in o)]
            if ss and 2 * len(kept) >= len(ss):
                home = next((t for t, x in new if doc.norm(kept[0]) in doc.norm(x)), "another clause")
                moved.append(f"  {title} ({name}): {len(kept)} of its {len(ss)} sentence{'s' if len(ss) != 1 else ''} {'are' if len(kept) != 1 else 'is'} in this one, under {home}")
            else:
                missing.append(f"  {title} ({', '.join([name] + also)}): \"{dd.clip(text, 260)}\"")
    for title, rows in (("New here, in none of the earlier ones:", fresh), ("Missing here, and in an earlier one:", missing), ("Changed, against the earlier one it's closest to:", changed),
                        ("No clause of its own here, and its words are:", moved), ("The same:", plain if every else [])):
        if rows:
            print("\n".join([title] + rows))
    print(f"{pathlib.Path(argv[0]).name} beside {desk.plural(len(olds), 'earlier agreement')}: {len(fresh)} new, {len(missing)} missing, {len(changed)} changed, {len(plain)} the same.")
    print("Paired by their titles and their words, so read any pair that looks wrong in the agreements themselves. This isn't legal advice: what a clause means, and whether to sign, is for you and a lawyer.")
    return 1 if fresh or missing or changed or moved else 0
