"""kit_author_freeze: the editorial freeze (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import json
import os
import pathlib
import re
import sys

from kit_author_base import CHAPTER, FREEZE, Fail, MS_SUFFIXES, SHARED, fmt, jload, opt, slug, today, write
from kit_author_books import books, find_book

def labelled(path):
    """[(chapter, paragraph number in it, text)] of a manuscript: a heading or a "Chapter ..." line starts a chapter."""
    path = pathlib.Path(os.path.expanduser(str(path)))
    if not path.is_file():
        raise Fail(f"the manuscript isn't there: {path}")
    if path.suffix.lower() not in MS_SUFFIXES:
        raise Fail(f"{path.name}: a manuscript is .docx, .md, or .txt")
    blocks = []
    if path.suffix.lower() == ".docx":
        sys.path.insert(0, str(SHARED))
        import kit_doctext
        for b in kit_doctext.blocks(path):
            if b.kind in ("para", "heading", "row", "caption") and b.text.strip():
                blocks.append((b.kind == "heading", b.text.strip()))
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            m = re.match(r"^#{1,6}\s+(.*)$", para)
            blocks.append((bool(m), (m.group(1) if m else para).strip()))
    out, chapter, n = [], "the opening", 0
    for heading, text in blocks:
        if heading or (len(text) <= 80 and CHAPTER.match(text)):
            chapter, n = text[:80], 0
            continue
        n += 1
        out.append((chapter, n, " ".join(text.split())))
    return out


def freeze_dir(b):
    return FREEZE / slug(b["title"])


def freezes(b):
    out = []
    for f in sorted(freeze_dir(b).glob("*.json")) if freeze_dir(b).is_dir() else []:
        d = jload(f, {})
        if d.get("paragraphs") is not None:
            out.append((f, d))
    return sorted(out, key=lambda t: (t[1].get("date", ""), t[1].get("milestone", "")))


def word_diff(a, b):
    """A short '…context [-old-]{+new+} context…' for the first changes between two paragraphs."""
    import difflib
    wa, wb = a.split(), b.split()
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    bits = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        pre = " ".join(wa[max(0, i1 - 3):i1])
        post = " ".join(wa[i2:i2 + 3])
        old = " ".join(wa[i1:i2])
        new = " ".join(wb[j1:j2])
        mid = (f"[-{old[:80]}-]" if old else "") + (f"{{+{new[:80]}+}}" if new else "")
        bits.append(f"…{pre} {mid} {post}…".replace("  ", " "))
        if len(bits) == 2:
            break
    more = sum(1 for op in sm.get_opcodes() if op[0] != "equal") - len(bits)
    return "; ".join(bits) + (f" (and {more} more)" if more > 0 else "")


def freeze_changes(old, new):
    """[(chapter, line)] of every paragraph changed, added, or removed from old to new ([(chapter, n, text)])."""
    import difflib
    ta, tb = [t for _, _, t in old], [t for _, _, t in new]
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    out = []

    def snip(t):
        w = t.split()
        return "\u201c" + " ".join(w[:12]) + ("…" if len(w) > 12 else "") + f"\u201d ({len(w)} words)"

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        pairs = min(i2 - i1, j2 - j1) if tag == "replace" else 0
        for k in range(pairs):
            ch, n, t = new[j1 + k]
            out.append((ch, n, f"paragraph {n}, changed: {word_diff(ta[i1 + k], t)}"))
        for k in range(i1 + pairs, i2):
            ch, n, t = old[k]
            out.append((ch, n, f"paragraph {n} (as frozen), removed: {snip(t)}"))
        for k in range(j1 + pairs, j2):
            ch, n, t = new[k]
            out.append((ch, n, f"paragraph {n}, added: {snip(t)}"))
    return out


def cmd_freeze(argv):
    argv = list(argv)
    file, milestone, wr = opt(argv, "--file"), opt(argv, "--milestone"), "--write" in argv
    argv = [a for a in argv if a != "--write"]
    d = books()
    if not argv:
        any_ = False
        for b in d["books"]:
            for _f, fz in freezes(b):
                any_ = True
                print(f"{b['title']}: frozen {fz['milestone']} ({fmt(fz['date'])}), {fz.get('words', 0):,} words")
        if not any_:
            print('No freezes yet: kit-author freeze "TITLE" --file MANUSCRIPT --milestone "after copyediting"')
        return 0
    changes = len(argv) > 1 and argv[-1] == "changes"
    b = find_book(d, " ".join(argv[:-1] if changes else argv))
    if changes:
        have = freezes(b)
        if not have:
            raise Fail(f'{b["title"]} has no freeze yet: kit-author freeze "{b["title"][:40]}" --file MANUSCRIPT')
        if milestone:
            pick = [t for t in have if t[1]["milestone"].lower() == milestone.strip().lower()]
            if not pick:
                raise Fail(f"no freeze {milestone!r} for {b['title']} (" + ", ".join(t[1]["milestone"] for t in have) + ")")
            _f, fz = pick[-1]
        else:
            _f, fz = have[-1]
        src = file or fz.get("file")
        new = labelled(src)
        old = [tuple(x) for x in fz["paragraphs"]]
        found = freeze_changes(old, new)
        words = sum(len(t.split()) for _, _, t in new)
        head = (f"{b['title']}: {len(found)} change{'s' if len(found) != 1 else ''} since it was frozen "
                f"{fz['milestone']} ({fmt(fz['date'])}); {fz.get('words', 0):,} words then, {words:,} now.")
        lines = [f"# {b['title']}: changes since the freeze ({fz['milestone']})", "", head]
        if found:
            lines += ["", "Decide which need a second proof:"]
            last = None
            for ch, _n, line in found:
                if ch != last:
                    lines += ["", f"## {ch}"]
                    last = ch
                lines.append(f"- [ ] {line}")
        text = "\n".join(lines) + "\n"
        if wr:
            stem = f"changes-{slug(fz['milestone'], 40)}-{today().isoformat()}"
            dest, n = freeze_dir(b) / f"{stem}.md", 1
            while dest.exists() and dest.read_text(encoding="utf-8", errors="replace") != text:      # an earlier list may have its boxes ticked (1.10)
                n += 1
                dest = freeze_dir(b) / f"{stem}-{n}.md"
            write(dest, text, private=True)
            print(head + f" Saved: {dest}")
        else:
            print(text.split("\n", 2)[2].rstrip())
        return 0
    if not file:
        if milestone:
            raise Fail(f'freeze "{b["title"][:40]}" --file MANUSCRIPT --milestone "{milestone}"')
        have = freezes(b)
        if not have:
            print(f'{b["title"]}: no freeze yet (kit-author freeze "{b["title"][:40]}" --file MANUSCRIPT --milestone '
                  '"after copyediting")')
        for _f, fz in have:
            print(f"{b['title']}: frozen {fz['milestone']} ({fmt(fz['date'])}), {fz.get('words', 0):,} words, from "
                  f"{pathlib.Path(fz.get('file', '')).name}")
        return 0
    paras = labelled(file)
    if not paras:
        raise Fail(f"{pathlib.Path(file).name} has no paragraphs to freeze")
    name = (milestone or "the freeze").strip()[:60]
    dest = freeze_dir(b) / f"{slug(name, 40)}.json"
    if dest.exists():
        was = jload(dest, {})
        raise Fail(f"{b['title']} was already frozen {was.get('milestone', name)} "
                   f"({fmt(was.get('date', today().isoformat()))}): name another milestone")
    data = {"book": b["title"], "milestone": name, "date": today().isoformat(),
            "file": str(pathlib.Path(os.path.expanduser(file)).resolve()),
            "words": sum(len(t.split()) for _, _, t in paras), "paragraphs": [list(x) for x in paras]}
    write(dest, json.dumps(data, ensure_ascii=False) + "\n", private=True)
    print(f"{b['title']}: frozen {name} ({fmt(today())}): {len(paras):,} paragraphs, {data['words']:,} words. "
          f'kit-author freeze "{b["title"][:40]}" changes lists what changes from here.')
    return 0
