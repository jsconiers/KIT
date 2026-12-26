"""kit_formdiff: this form and last year's (1.9.7), a subcommand of kit-pdfdiff. Before last year's answers are used again: the fields
that were added or dropped, the instructions that changed, and what the form asks you to attach, set against what you have.

  kit-pdfdiff form LAST-YEAR THIS-YEAR [--have "W-2; photo ID" | --folder DIR]

It reads the words of the two files (.pdf with pdftotext, .docx, .md, .txt): a scanned form with no text can't be read, and a field
that is only a box on the page with no label beside it isn't seen. Read-only. Standard library only.
"""
import difflib
import pathlib
import re

import kit_desk as desk
import kit_doctext as doc

BLANK = re.compile(r"_{3,}|\[\s?\]|\u2610|\.{5,}")
NUMBERED = re.compile(r"^\s*(?:line\s+)?(\d{1,3}[a-z]?)[.):]\s+(.+)$", re.I)
CUE = re.compile(r"(?i)\b(must|attach|enclose|include|required?|do not|don't|no later than|deadline|sign|submit|mail|upload|fee|notari[sz]ed|original|cop(?:y|ies)|within \d+ days|by [A-Z][a-z]+ \d{1,2})\b|\$\s?\d")
ATTACH = re.compile(r"(?i)\b(?:attach|enclose|include|submit|provide|upload)\b\s+(?:with (?:this|your) \w+\s+)?((?:a |an |the |your |one |two |\d+ )?(?:(?:cop(?:y|ies)|proof|photo(?:copy)?|statement|letter|certificate)s? of )?[^.;:()]{3,80})")
SKIP = set("a an the your of for each any all and or to with this that copy copies proof form forms page pages one two".split())


def _lines(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        out = []
        for b in doc.blocks(p):
            out += [x.strip() for x in b.text.split("\n") if x.strip()] if b.kind != "row" else [" ".join(c for c in b.cells if c.strip())]
        return out
    except Exception as e:  # noqa: BLE001 - a file that can't be read is said plainly
        raise desk.Fail(f"can't read {p.name} ({type(e).__name__}: {str(e)[:80]})")


def _key(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def fields(lines):
    """{key: the label as printed} for the lines that are a field to fill in."""
    out = {}
    for ln in lines:
        m = NUMBERED.match(ln)
        label = ""
        if BLANK.search(ln):
            label = BLANK.split(ln)[0].strip(" :\t") or BLANK.sub(" ", ln).strip(" :\t")
        elif ln.rstrip().endswith(":") and len(ln.split()) <= 8:
            label = ln.strip(" :\t")
        elif m and len(m.group(2).split()) <= 10 and not m.group(2).rstrip().endswith("."):
            label = m.group(2).strip(" :\t")
        label = re.sub(r"^\s*(?:line\s+)?\d{1,3}[a-z]?[.):]\s+", "", label, flags=re.I).strip()
        if label and len(label) >= 2 and _key(label):
            out.setdefault(_key(label), label)
    return out


def instructions(lines, field_keys):
    out = []
    for ln in lines:
        if BLANK.search(ln) or _key(re.sub(r"^\s*(?:line\s+)?\d{1,3}[a-z]?[.):]\s+", "", ln.strip(" :"), flags=re.I)) in field_keys:
            continue
        out += [s for s in doc.sentences(ln) if len(s.split()) >= 4]
    return out


def attachments(sentences):
    out = []
    for s in sentences:
        for m in ATTACH.finditer(s):
            what = re.sub(r"(?i)\s+(?:with|to|when|if|before|by|for each|as)\b.*$", "", m.group(1)).strip(" ,")
            what = re.sub(r"(?i)^(?:a|an|the|your)\s+", "", what)
            if len(what) >= 3 and _key(what) not in {_key(x) for x in out} and not re.match(r"(?i)(?:it|them|this|these|only|all)\b", what):
                out.append(what)
    return out


def cmd(argv):
    have, folder = desk.opt(argv, "--have"), desk.opt(argv, "--folder")
    if len(argv) != 2:
        raise desk.Fail('kit-pdfdiff form LAST-YEAR THIS-YEAR [--have "W-2; photo ID" | --folder DIR-OF-WHAT-YOU-HAVE]')
    old, new = _lines(argv[0]), _lines(argv[1])
    fo, fn = fields(old), fields(new)
    if not fn and not fo:
        raise desk.Fail("Kit found no field labels in either file: a label with a blank after it, a line ending in a colon, or a numbered line")
    added, gone = [fn[k] for k in fn if k not in fo], [fo[k] for k in fo if k not in fn]
    so, sn = instructions(old, set(fo)), instructions(new, set(fn))
    before = {_key(s): s for s in so}
    changed, fresh = [], []
    for s in sn:
        if _key(s) in before or not CUE.search(s):
            continue
        close = difflib.get_close_matches(_key(s), list(before), n=1, cutoff=0.6)
        (changed if close else fresh).append((before[close[0]], s) if close else s)
    asks = attachments(sn)
    mine = None
    if folder:
        f = pathlib.Path(folder).expanduser()
        if not f.is_dir():
            raise desk.Fail(f"no folder {folder}")
        mine = [p.stem for p in f.iterdir() if p.is_file() and not p.name.startswith(".")]
    elif have is not None:
        mine = [x.strip() for x in have.split(";") if x.strip()]
    print(f"{pathlib.Path(argv[1]).name} against {pathlib.Path(argv[0]).name}: {desk.plural(len(fn), 'field')} this year, {len(fo)} last year.")
    if added:
        print(f"Fields added ({len(added)}): " + "; ".join(added[:20]))
    if gone:
        print(f"Fields gone ({len(gone)}): " + "; ".join(gone[:20]))
    for was, now in changed[:12]:
        print(f"Instruction changed:\n    was: {was}\n    now: {now}")
    for s in fresh[:12]:
        print(f"New instruction: {s}")
    missing = []
    if asks:
        print(f"It asks you to attach ({len(asks)}): " + "; ".join(asks))
        if mine is not None:
            words = [set(_key(x).split()) - SKIP for x in mine]
            for a in asks:
                want = set(_key(a).split()) - SKIP
                if want and not any(len(want & w) * 2 >= len(want) for w in words):
                    missing.append(a)
            print("    Not among what you gave: " + "; ".join(missing) if missing else "    Each is among what you gave.")
        else:
            print("    To check them against what you have: --have \"W-2; photo ID\" or --folder DIR")
    n = len(added) + len(changed) + len(fresh)
    print((f"Last year's answers don't carry over as they are: {desk.plural(len(added), 'added field')}, {desk.plural(len(changed) + len(fresh), 'instruction')} changed or new."
           if n else "The fields and the instructions that matter read the same as last year.") + (f" {desk.plural(len(gone), 'field')} you answered last year isn't asked now." if gone else ""))
    return 1 if n or gone or missing else 0
