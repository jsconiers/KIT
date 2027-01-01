"""kit_author_nextbook: what readers asked of one book, against the next one's outline (kit-author questions "TITLE" QUESTIONS --next OUTLINE; 1.10.1).
Each question is answered (this book speaks to it), planned (the outline has it), or missing from both. By the words they share, for you to judge."""
import pathlib

from kit_author_audio import read_text
from kit_author_base import Fail, opt
from kit_author_extras import bag
from kit_author_guide import ASK, PLAIN, book_of, quote, weigh


def share(words, sets, idf):
    """(how much of the question's weight the best passage has, its place). A word the text never uses counts against it as much as its rarest does."""
    top = max(idf.values(), default=1)
    whole, best = sum(idf.get(w, top) for w in words), (0, None)
    for i, s in enumerate(sets):
        got = sum(idf[w] for w in words & s) / whole if whole else 0
        if got > best[0] and len(words & s) >= min(2, len(words)):
            best = (got, i)
    return best


def outline(path):
    """[(the line, with the heading it's under, the line alone)] of an outline."""
    import kit_doctext
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise Fail(f"no file {path}")
    out, head = [], ""
    for b in kit_doctext.blocks(p):
        out.append((f"{head} {b.text}" if b.kind != "heading" and head else b.text, b.text))
        head = b.text if b.kind == "heading" else head
    return out


def cmd_next(argv):
    argv = list(argv)
    plan = opt(argv, "--next")
    b, paras, name = book_of(argv)
    if len(argv) != 1:
        raise Fail('questions "TITLE" QUESTIONS.md --next OUTLINE.md [--file MANUSCRIPT]')
    asked = list(dict.fromkeys(m.group(1) for m in map(ASK.match, read_text(argv[0]).splitlines()) if m))
    if not asked:
        print(f"No questions in {pathlib.Path(argv[0]).name}: one to a line, each ending in a question mark.")
        return 0
    points = outline(plan)
    if not points:
        raise Fail(f"{pathlib.Path(plan).name} has nothing in it")
    sets, idf = weigh(paras)
    psets, pidf = weigh([("", i, t) for i, (t, _l) in enumerate(points)])
    groups = {"missing": [], "planned": [], "answered": []}
    for q in asked:
        words = bag(q) - PLAIN
        here, at = share(words, sets, idf)
        there, to = share(words, psets, pidf)
        said = ([f"this book, {paras[at][0]}, paragraph {paras[at][1]}: \"{quote(paras[at][2])}\""] if here >= .6 else []) + ([f"the outline: \"{quote(points[to][1])}\""] if there >= .6 else [])
        if not words:
            said = ["too few words of its own for Kit to match: yours to place"]
        elif not said and max(here, there) >= .34:
            said = ["nearest, and maybe not the same thing: " + (f"this book, {paras[at][0]}, paragraph {paras[at][1]}" if here >= there else f"the outline, \"{quote(points[to][1])}\"")]
        groups["planned" if there >= .6 else "answered" if here >= .6 else "missing"].append((q, said))
    for key, title in (("missing", "Missing from both:"), ("planned", "Planned in the next book:"), ("answered", "Answered in this book, and not in the outline:")):
        if groups[key]:
            print(title)
            for q, said in groups[key]:
                print("\n".join([f"  {q}"] + [f"      {x}" for x in said]))
    print(f"{b['title']} ({name}), against {pathlib.Path(plan).name}: {len(asked)} questions: {len(groups['answered'])} answered, {len(groups['planned'])} planned, {len(groups['missing'])} missing. "
          "By the words they share: a passage can use a question's words and not answer it, and an answer in other words isn't found.")
    return 1 if groups["missing"] else 0
