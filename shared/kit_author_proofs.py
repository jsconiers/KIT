"""kit_author_proofs: proofreaders' corrections by location (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import json
import os
import pathlib
import re
import subprocess
import sys

from kit_author_base import SHARED_CODE, DIR, Fail, fmt, jload, opt, slug, today, write
from kit_author_books import books, find_book
from kit_author_audio import edition, manuscripts, read_text, the_manuscript
from kit_author_freeze import labelled, word_diff

def proofs_file(b):
    return DIR / "proofs" / f"{slug(b['title'], 40)}.json"


def cmd_proofs(argv):
    sys.path.insert(0, str(SHARED_CODE))
    import kit_proofs as kp
    argv = list(argv)
    file, name, save = opt(argv, "--file"), opt(argv, "--name"), "--write" in argv
    argv = [a for a in argv if a != "--write"]
    d = books()
    if not argv:
        shown = 0
        for b in d["books"]:
            pf = jload(proofs_file(b), {})
            for p in pf.get("proofs", []):
                shown += 1
                print(f"{b['title']}: {p['name']} ({fmt(p['date'])}), {len(p['fixes'])} corrections")
        if not shown:
            print('No proofs yet: kit-author proofs "TITLE" start --file PROOF.pdf')
        return 0
    b = find_book(d, argv.pop(0))
    f = proofs_file(b)
    pf = jload(f, {"proofs": []})
    keep = lambda: write(f, json.dumps(pf, ensure_ascii=False) + "\n", private=True)  # noqa: E731
    sub = argv.pop(0) if argv else "list"

    def pick():
        if not pf["proofs"]:
            raise Fail(f'start with the proof they read: kit-author proofs "{b["title"][:40]}" start --file PROOF')
        hit = [p for p in pf["proofs"] if not name or p["name"].lower() == name.lower()]
        if not hit:
            raise Fail(f"no proof {name!r} ({', '.join(p['name'] for p in pf['proofs'])})")
        return hit[-1]
    if sub == "start":
        if not file:
            raise Fail(f'kit-author proofs "{b["title"][:40]}" start --file PROOF [--name "proof 2"]')
        src = pathlib.Path(os.path.expanduser(file))
        if not src.is_file():
            raise Fail(f"no file {src}")
        try:
            paras = kp.pdf_paragraphs(src) if src.suffix.lower() == ".pdf" else [list(x) for x in labelled(src)]
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            raise Fail(str(e))
        if not paras:
            raise Fail(f"{src.name} has no words Kit can read" + (" (a scan?)" if src.suffix.lower() == ".pdf" else ""))
        name = name or f"proof {len(pf['proofs']) + 1}"
        if any(p["name"].lower() == name.lower() for p in pf["proofs"]):
            raise Fail(f"{name} is already there: give this one another --name")
        pf["proofs"].append({"name": name, "date": today().isoformat(), "file": src.name, "paragraphs": paras, "fixes": []})
        keep()
        waiting_ = len(pf["proofs"]) > 1 and sum(len(p["fixes"]) for p in pf["proofs"][:-1])
        print(f"{b['title']}: {name} is in ({len(paras):,} paragraphs)." + (
            f' kit-author proofs "{b["title"][:40]}" check says which of the {waiting_} corrections made it.' if waiting_ else ""))
        return 0
    if sub == "add":
        if len(argv) != 2:
            raise Fail(f'kit-author proofs "{b["title"][:40]}" add "READER" (FILE | -)')
        p, who = pick(), argv[0].strip()[:60]
        good, bad = kp.parse(sys.stdin.read() if argv[1] == "-" else read_text(argv[1]))
        number_of = manuscripts().number_of
        added, unsure = 0, []
        for c in good:
            i, why = kp.locate(p["paragraphs"], c, number_of)
            if any(x["at"] == c["at"] and x.get("para") == c.get("para") and x["old"] == c["old"] and x["new"] == c["new"]
                   and x["who"] == who for x in p["fixes"]):
                continue
            c.update(who=who, i=i, n=max([x["n"] for x in p["fixes"]] + [0]) + 1)
            p["fixes"].append(c)
            added += 1
            if i is None:
                unsure.append(f"- {c['n']}. {c['at']}" + (f", para {c['para']}" if c.get("para") else "") + f": {why}")
        keep()
        print(f"{b['title']}, {p['name']}: {added} correction{'s' if added != 1 else ''} from {who}.")
        if unsure:
            print("Not found where they say (fix the line and add it again, or it's checked by hand):")
            print("\n".join(unsure))
        if bad:
            print(f"{len(bad)} line{'s' if len(bad) != 1 else ''} Kit can't read (they look like \"p. 12, para 3: teh => the\"):")
            print("\n".join(f"- {x[:120]}" for x in bad))
        return 1 if unsure or bad else 0
    if sub == "drop":
        p = pick()
        ns = {int(a) for a in argv if a.isdigit()}
        if not ns or not ns <= {c["n"] for c in p["fixes"]}:
            raise Fail("drop N: the correction's number, from the list")
        p["fixes"] = [c for c in p["fixes"] if c["n"] not in ns]
        keep()
        print(f"Dropped {len(ns)}.")
        return 0

    def say(c):
        want = f"\u201c{c['old']}\u201d should be \u201c{c['new']}\u201d" if c["new"] else f"take out \u201c{c['old']}\u201d"
        return f"{c['at']}" + (f", para {c['para']}" if c.get("para") else "") + f": {want} ({c['who']})"
    if sub == "list":
        for p in pf["proofs"]:
            print(f"{p['name']} ({p['file']}, {fmt(p['date'])}): {len(p['fixes'])} corrections")
            for c in p["fixes"]:
                print(f"  {c['n']}. {say(c)}")
        if not pf["proofs"]:
            print(f'{b["title"]}: no proof yet (kit-author proofs "{b["title"][:40]}" start --file PROOF)')
        return 0
    if sub != "check" or argv:
        raise Fail("proofs TITLE start | add | check | drop N")
    if len(pf["proofs"]) < 2:
        raise Fail("check compares a proof's corrections with the next proof: start that one first")
    new, km = pf["proofs"][-1], manuscripts()
    out = {"made": [], "missing": [], "look": []}
    clash = []
    # Each proof's own corrections, followed from that proof to the newest one
    for p in pf["proofs"][:-1]:
        to = kp.follow(p["paragraphs"], new["paragraphs"], km.alike)
        spots = {}
        for c in p["fixes"]:
            spots.setdefault((c["i"], c["old"].lower()), []).append(c)
        for (i, _old), cs in spots.items():
            wants = {c["new"] for c in cs}
            if i is not None and len(wants) > 1:
                clash.append(f"{cs[0]['at']}: " + "; ".join(sorted({f"{c['who']} wants \u201c{c['new'] or 'nothing'}\u201d for "
                                                                    f"\u201c{c['old']}\u201d" for c in cs})))
        for c in p["fixes"]:
            j = to.get(c["i"]) if c["i"] is not None else None
            got = kp.status(p["paragraphs"][c["i"]][2], new["paragraphs"][j][2] if j is not None else None, c) \
                if c["i"] is not None else "look"
            line = say(c) if p is pf["proofs"][-2] else f"[{p['name']}] {say(c)}"
            if got == "missing":
                line += f"; still there, now {new['paragraphs'][j][0]}, para {new['paragraphs'][j][1]}"
            out[got].append(line)
    total = sum(len(v) for v in out.values())
    lines = [f"{b['title']}: {len(out['made'])} of {total} corrections are in {new['name']}; {len(out['missing'])} still missing, "
             f"{len(out['look'])} to look at yourself."]
    for title, rows in (("Still missing", out["missing"]), ("Look at these yourself (the passage changed, or wasn't found)", out["look"]),
                        ("Readers who want different things", clash)):
        if rows:
            lines += ["", f"## {title}"] + [f"- [ ] {r}" for r in rows]
    print("\n".join(lines))
    if save:
        dest = DIR / "proofs" / f"missing-{slug(b['title'], 40)}-{today().isoformat()}.md"
        write(dest, f"# Corrections against {new['name']}: {b['title']}\n\n" + "\n".join(lines) + "\n", private=True)
        print(f"Saved: {dest}")
    return 1 if out["missing"] or out["look"] or clash else 0


AUDIO_SUFFIXES = (".mp3", ".wav", ".m4a", ".m4b", ".aac", ".flac", ".aif", ".aiff")


def cmd_chapters(argv):
    argv = list(argv)
    file, milestone, heard, as_json = opt(argv, "--file"), opt(argv, "--milestone"), opt(argv, "--transcripts"), \
        "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if len(argv) < 2:
        raise Fail('chapters "TITLE" FILE...|FOLDER [--file MANUSCRIPT] [--transcripts FOLDER]')
    b = find_book(books(), argv[0])
    km = manuscripts()
    paras, name = the_manuscript(b, file, milestone)
    toc = [c for c in dict.fromkeys(c for c, _n, _t in paras) if c != "the opening"]
    if not toc:
        raise Fail(f"{name} has no chapters Kit can see (a heading, or a line that starts with Chapter)")
    files = []
    for a in argv[1:]:
        p = pathlib.Path(os.path.expanduser(a))
        if p.is_dir():
            files += [x for x in sorted(p.iterdir()) if x.suffix.lower() in AUDIO_SUFFIXES and not x.name.startswith(".")]
        elif p.is_file():
            files.append(p)
        else:
            raise Fail(f"no such file: {a}")
    if not files:
        raise Fail("no audio files there")
    files.sort(key=lambda p: km.natural(p.name))
    spoken = {}
    if heard:
        folder = pathlib.Path(os.path.expanduser(heard))
        for p in files:
            t = next((folder / (p.stem + s) for s in (".txt", ".srt", ".vtt") if (folder / (p.stem + s)).is_file()), None)
            if t:
                spoken[p.stem] = read_text(t)
    rep = km.chapter_order(toc, [p.stem for p in files], spoken)
    if heard and len(spoken) < len(files):
        rep["notes"].append(f"{len(files) - len(spoken)} file(s) with no transcript in {folder.name}: checked by name only")
    if as_json:
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        return 1 if rep["problems"] else 0
    print(f"{b['title']}: {len(files)} file(s) against the {len(toc)} chapters in {name}")
    for f, what in rep["rows"]:
        print(f"  {f}: {what}")
    for p in rep["problems"]:
        print(f"FIX   {p}")
    for p in rep["notes"]:
        print(f"note  {p}")
    if not rep["problems"]:
        print("The files are all there and in order.")
    return 1 if rep["problems"] else 0


def cmd_editions(argv):
    argv = list(argv)
    was, now, save, as_json = opt(argv, "--from"), opt(argv, "--to"), "--write" in argv, "--json" in argv
    argv = [a for a in argv if a not in ("--write", "--json")]
    if not argv or not was or not now:
        raise Fail('editions "TITLE" --from OLD --to NEW [--write] (a file, or a freeze\'s name)')
    b = find_book(books(), " ".join(argv))
    km = manuscripts()
    (old, old_name), (new, new_name) = edition(b, was), edition(b, now)
    rep = km.editions(old, new)
    if as_json:
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        return 0
    say = lambda t: "\u201c" + km.clip(t.split(), 12) + f"\u201d ({len(t.split())} words)"  # noqa: E731
    lines = [f"{b['title']}: {old_name} to {new_name}: {len(rep['corrected'])} corrected, {len(rep['rewritten'])} "
             f"rewritten, {len(rep['added'])} new, {len(rep['moved'])} moved, {len(rep['removed'])} taken out "
             "(paragraphs)."]
    for title, key in (("New chapters", "chapters_added"), ("Chapters taken out", "chapters_removed")):
        if rep[key]:
            lines.append(f"{title}: " + "; ".join(rep[key]))
    if rep["chapters_renamed"]:
        lines.append("Chapters renamed: " + "; ".join(f"{x} is now {y}" for x, y in rep["chapters_renamed"]))
    chapters = list(dict.fromkeys(c for c, _n, _t in new))
    for c in chapters:
        rows = [f"corrected, paragraph {n}: {word_diff(x, y)}" for ch, n, x, y in rep["corrected"] if ch == c] \
            + [f"rewritten, paragraph {n}: now {say(y)}" for ch, n, _x, y in rep["rewritten"] if ch == c] \
            + [f"new, paragraph {n}: {say(t)}" for ch, n, t in rep["added"] if ch == c] \
            + [f"moved here from {'earlier or later in it' if x == c else x}: {say(t)}" for x, y, t in rep["moved"] if y == c]
        if rows:
            lines += ["", f"## {c}"] + [f"- {r}" for r in rows]
    if rep["removed"]:
        lines += ["", "## Taken out"] + [f"- from {ch}: {say(t)}" for ch, _n, t in rep["removed"]]
    print("\n".join(lines))
    if save:
        guide = [f"# What's new in this edition of {b['title']}", "",
                 "_A draft from the two manuscripts. Say why in your own words, and take out what readers don't need._", ""]
        new_words = {}
        for ch, _n, t in rep["added"]:
            new_words[ch] = new_words.get(ch, 0) + len(t.split())
        for ch in rep["chapters_added"]:
            guide.append(f"- **New chapter: {ch}.** [What it adds.]")
        for ch, n in new_words.items():
            if ch not in rep["chapters_added"]:
                guide.append(f"- **New in {ch}:** about {n:,} words. [What they add.]")
        for x, y in rep["chapters_renamed"]:
            guide.append(f"- **{x}** is now called **{y}**.")
        for ch in dict.fromkeys(ch for ch, *_ in rep["rewritten"]):
            guide.append(f"- **Revised in {ch}:** {sum(1 for r in rep['rewritten'] if r[0] == ch)} passage(s). [What "
                         "changed, and why.]")
        for x, y in dict.fromkeys((x, y) for x, y, _t in rep["moved"]):
            guide.append("- **Moved:** " + (f"material within {y} is in a new order." if x == y else
                                             f"material from {x} is now in {y}."))
        for ch in dict.fromkeys(ch for ch, _n, _t in rep["removed"]):
            guide.append(f"- **Taken out of {ch}:** [what, and why].")
        if rep["corrected"]:
            guide.append(f"- **Corrections:** {len(rep['corrected'])} small ones, in "
                         + ", ".join(dict.fromkeys(ch for ch, *_ in rep["corrected"])) + ".")
        out = DIR / "editions" / f"{slug(b['title'], 40)}-{today().isoformat()}.md"
        write(out, "\n".join(guide) + "\n\n---\n\nFor you, not for readers:\n\n" + "\n".join(lines) + "\n", private=True)
        print(f"Saved: {out}")
    return 0


STYLES = DIR / "style"


def cmd_style(argv):
    argv = list(argv)
    if not argv:
        have = sorted(p.stem for p in STYLES.glob("*.json")) if STYLES.is_dir() else []
        print("Style sheets: " + (", ".join(have) if have else 'none yet (kit-author style SERIES set spelling "a=b")'))
        return 0
    series, sub, rest = argv[0], argv[1] if len(argv) > 1 else "show", argv[2:]
    path = STYLES / f"{slug(series)}.json"
    d = jload(path, {"series": series})
    if sub in ("set", "unset"):
        kind, value = (rest[0].lower() if rest else ""), " ".join(rest[1:]).strip()
        choices = {"numerals": r"words-under-\d+|digits|off", "scripture": "full|short|off", "range": "en|hyphen|off"}
        if kind == "spelling" and value:
            other, _, want = (x.strip() for x in value.partition("="))
            if sub == "unset":
                d.get("spelling", {}).pop(other, None)
            elif not other or not want or other == want:
                raise Fail('set spelling "the one to change=the one you use"')
            else:
                d.setdefault("spelling", {}).pop(want, None)
                d["spelling"][other] = want
        elif kind == "capital" and value:
            d["capitals"] = sorted({c for c in d.get("capitals", []) if c.lower() != value.lower()}
                                   | ({value} if sub == "set" else set()))
        elif kind in choices and sub == "set" and re.fullmatch(choices[kind], value):
            d[kind] = "" if value == "off" else value
        else:
            raise Fail('style SERIES set spelling "a=b" | capital "Words" | numerals words-under-100|digits|off | '
                       "scripture full|short|off | range en|hyphen|off")
        write(path, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        print(f"{series}: {kind} {'set' if sub == 'set' else 'taken off'}: {value}")
        return 0
    if sub == "check":
        save = "--write" in rest
        files = [f for f in rest if not f.startswith("--")]
        if not files:
            raise Fail("style SERIES check FILE... [--write]")
        if not path.exists():
            raise Fail(f'no style sheet for {series} yet: kit-author style {series} set spelling "a=b"')
        total, lines = 0, []
        for f in files:
            got = manuscripts().style_check(d, labelled(f))
            total += len(got)
            lines += ["", f"## {pathlib.Path(f).name}: {len(got)} to look at"]
            last = None
            for x in got:
                if x["chapter"] != last:
                    last = x["chapter"]
                    lines.append(f"{last}:")
                lines.append(f"- [ ] paragraph {x['para']}: \u201c{x['found']}\u201d \u2192 \u201c{x['want']}\u201d "
                             f"({x['why']}): \u2026{x['near']}\u2026")
        text = "\n".join(lines).strip()
        print(text)
        if save:
            out = STYLES / "checks" / f"{slug(series, 40)}-{today().isoformat()}.md"
            write(out, f"# Style check: {series}\n\n{text}\n", private=True)
            print(f"Saved: {out}")
        return 1 if total else 0
    if sub != "show":
        raise Fail("style SERIES [show] | set ... | unset ... | check FILE...")
    if not path.exists():
        print(f'No style sheet for {series} yet: kit-author style {series} set spelling "judgement=judgment"')
        return 0
    print(f"{series}: style sheet")
    for other, want in sorted((d.get("spelling") or {}).items()):
        print(f"  Spelling: {want}, not {other}")
    if d.get("capitals"):
        print("  Capitals: " + ", ".join(d["capitals"]))
    for k, name in (("numerals", "Numerals"), ("scripture", "Scripture references"), ("range", "Verse ranges")):
        if d.get(k):
            print(f"  {name}: {d[k].replace('-', ' ') if k == 'numerals' else d[k]}")
    return 0
