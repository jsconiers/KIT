"""kit_aboutyou: what Kit's notes say about you, on one page, the oldest first (1.9.5), for kit-facts mine.

  notes(kit, personal=False)      [{"id", "file", "line", "text", "day", "of"}]: each point in memory/, preferences/, and lessons/, with the day
                                  it was last written (Kit's private history knows it by the line; else the file's own date)
  fix(kit, row, text)             the point says TEXT instead
  cross_out(kit, row)             the point is taken out

memory/personal is left out unless you ask, and never part of a brief or a text. A point is changed only while the file still says
what the list showed. Standard library only, plus git.
"""
import datetime as dt
import hashlib
import pathlib
import re
import subprocess
import kit_day

FOLDERS = ("memory", "preferences", "lessons")
SKIP = {"INDEX.md", "commands.md"}                              # lists Kit writes itself
POINT = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(\S.*)$")


def files(kit, personal=False):
    kit, out = pathlib.Path(kit), []
    for d in FOLDERS:
        for p in sorted((kit / d).rglob("*.md")) if (kit / d).is_dir() else []:
            rel = p.relative_to(kit).as_posix()
            if p.name in SKIP or p.is_symlink() or (rel.startswith("memory/personal/") and not personal):
                continue
            out.append(p)
    return out


def blame(kit, p):
    """{line number: the day it was written}, from Kit's private history; {} without one."""
    try:
        r = subprocess.run(["git", "-C", str(kit), "blame", "--line-porcelain", "--", str(p.relative_to(kit))], capture_output=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return {}
    out, n = {}, 0
    for ln in r.stdout.splitlines() if r.returncode == 0 else []:
        m = re.match(r"^[0-9a-f]{40} \d+ (\d+)", ln)
        if m:
            n = int(m.group(1))
        elif ln.startswith("author-time "):
            out[n] = dt.date.fromtimestamp(int(ln.split()[1]))
    return out


def _id(rel, text, head="", nth=0):
    """A note's number: from its file, its heading, its line, and how many lines above it under that heading read the same (1.9.7). The
    file and the line alone gave "Prefers email" under two headings one number, so a fix could reach the wrong one."""
    return hashlib.sha256(f"{rel}\n{head}\n{text}\n{nth}".encode("utf-8")).hexdigest()[:5]


def notes(kit, personal=False):
    kit, out = pathlib.Path(kit), []
    for p in files(kit, personal):
        rel = p.relative_to(kit).as_posix()
        try:
            text = p.read_text(encoding="utf-8")
            old = dt.date.fromtimestamp(p.stat().st_mtime)
        except (OSError, UnicodeDecodeError):
            continue
        days, head, fence, matter, had = blame(kit, p), "", False, text.startswith("---\n"), {}
        for n, ln in enumerate(text.splitlines(), 1):
            if matter:
                matter = not (n > 1 and ln.strip() == "---")
                continue
            if ln.lstrip().startswith("```"):
                fence = not fence
            h = re.match(r"^#+\s+(.*)", ln)
            head = h.group(1).strip() if h and not fence else head
            m = POINT.match(ln)
            if fence or not m or m.group(2).startswith("<!--") or not re.search(r"[A-Za-z]{2}", m.group(2)):
                continue
            had[(head, ln)] = had.get((head, ln), -1) + 1
            out.append({"id": _id(rel, ln, head, had[(head, ln)]), "file": rel, "line": n, "raw": ln, "text": m.group(2), "day": min(days.get(n, old), kit_day.today()), "of": head})
    return sorted(out, key=lambda r: (r["day"], r["file"], r["line"]))


def change(kit, r, text):
    """TEXT for the point, or None to take it out. The rest of the file stays as it is, byte for byte."""
    import kit_save
    p = pathlib.Path(kit) / r["file"]
    raw = p.read_bytes().decode("utf-8")
    lines = raw.splitlines(keepends=True)
    if len(lines) < r["line"] or lines[r["line"] - 1].rstrip("\r\n") != r["raw"]:
        raise ValueError("the file changed since the list was made; look again")
    ln = lines[r["line"] - 1]
    end = ln[len(ln.rstrip("\r\n")):]
    i = r["line"]
    pad = len(POINT.match(r["raw"]).group(1))
    while i < len(lines) and lines[i].strip() and not POINT.match(lines[i]) and re.match(rf"^ {{{min(2, pad)},}}\S", lines[i]):
        i += 1                                                       # the lines the point runs on to go with it
    lines[r["line"] - 1:i] = [] if text is None else [POINT.match(r["raw"]).group(1) + text + end]
    kit_save.data(p, "".join(lines).encode("utf-8"))


def cmd(argv):
    """kit-facts mine [--personal] [--all] [--about WORDS] [--write] | mine ID "NEW WORDS" | mine ID --cross-out"""
    import kit_daily as kd
    import kit_desk as desk
    kit = desk.kit()
    personal, every, page, out = desk.flag(argv, "--personal"), desk.flag(argv, "--all"), desk.flag(argv, "--write"), desk.flag(argv, "--cross-out")
    about = desk.opt(argv, "--about")
    rows = notes(kit, personal or bool(argv))
    if argv:
        hits = [x for x in rows if x["id"] == argv[0]]
        if not hits:
            raise desk.Fail(f"no note {argv[0]!r} (its file may have changed; list them again)")
        if len(hits) > 1:                # rare, and the first one was taken without a word (1.9.13)
            raise desk.Fail(f"{len(hits)} notes have the number {argv[0]} ({', '.join(x['file'] for x in hits)}); nothing was changed. Change that line in its file")
        r = hits[0]
        new = " ".join(" ".join(argv[1:]).split())
        if bool(new) == out:
            raise desk.Fail('kit-facts mine ID "WHAT IT SHOULD SAY", or mine ID --cross-out')
        desk.no_secret(new)
        try:
            change(kit, r, None if out else new)
        except (ValueError, OSError) as e:
            raise desk.Fail(str(e))
        print(f"{'Taken out of' if out else 'Changed in'} {r['file']}: {r['text'][:120]}" + ("" if out else f"\n  now: {new}") + "\n`kit-undo` puts it back.")
        return 0
    if about:
        want = about.lower().split()
        rows = [r for r in rows if all(w in f"{r['text']} {r['of']} {r['file']}".lower() for w in want)]
    if page:
        body, last = "", None
        for r in rows:
            if r["day"].strftime("%B %Y") != last:
                last = r["day"].strftime("%B %Y")
                body += ("</ul>" if body else "") + f"<h2>{last}</h2><ul>"
            body += f"<li>{desk.esc(r['text'])} <span class=\"small\">({desk.esc(r['of'] or r['file'])}; {r['id']})</span></li>"
        p = desk.write_private(kit / "briefs" / "drafts" / "about-you.html", desk.page("What Kit has noted", body + ("</ul>" if body else "<p>Nothing yet.</p>")))
        print(f"{desk.plural(len(rows), 'note')} on {p.relative_to(kit)}. It stays on this computer.")
        return 0
    most = len(rows) if every or about else 25
    print(f"{desk.plural(len(rows), 'note')}, the oldest first" + ("" if personal else "; memory/personal is left out (--personal)") + ":")
    for r in rows[:most]:
        print(f"  {r['id']}  {kd.fmt(r['day'])}  {r['text'][:150]}  ({r['file']}" + (f", under {r['of']}" if r["of"] and sum(1 for x in rows if x["text"] == r["text"] and x["file"] == r["file"]) > 1 else "") + ")")
    if len(rows) > most:
        print(f"  and {len(rows) - most} newer (--all, or --write for a page)")
    print('To fix one: kit-facts mine ID "WHAT IT SHOULD SAY". To take one out: kit-facts mine ID --cross-out.')
    return 0
