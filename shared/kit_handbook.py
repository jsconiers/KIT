"""kit_handbook: the parts of KIT.md that belong to one desk, on that desk's own page (1.9.5), for kit-commands handbook.

KIT.md is read at the start of every session. What a session always needs stays in it: how you work, what to ask about first, what's
outside text, work and personal, the to-do list, the briefs, and memory. The rest goes to desks/PAGE.md, word for word, and KIT.md keeps
an index: each page, what's on it, and the commands it covers.

  split(text, had={})     (the shorter KIT.md, {page: text}, [(title, page)] that moved). HAD is the pages there already: a part moved
                          again takes the place of the one with its title, and one that's new to a page goes at its end
  parts(text)             [(title or "", block)] of the "What you keep" section
  problems(text, pages)   an index and its pages that don't agree: a page that's missing, a part in both, or a line of the index that
                          doesn't say what's on its page now

Nothing is reworded and nothing is dropped: `split` checks that itself. Standard library only.
"""
import re

SECTION = "## What you keep"
START, END = "<!-- kit:desks -->", "<!-- /kit:desks -->"
STAY = re.compile(r"(?i)^(?:queue|status \(|briefs? \(|dashboard|dates and renewals|texting kit|library and kit output|mail that pretends|undoing, stopping|"
                  r"several things at once|going back, and why|his mail style|her mail style|their mail style|connector sessions|history \(|memory \(|personal notes|decisions \(|"
                  r"lessons \(|preferences \(|untrusted text)")
# The first page whose words are in a part's title takes it. A title no page knows stays in KIT.md, and so does a part of your own.
PAGES = [
    ("care", "People in your care", r"care/|pastoral|chaplain|endorsement|weddings|grief|premarital"),
    ("church", "The churches and events", r"church|ministry|ministerial|conference reports|teaching, guests|speaking|visitor|clerk|prayer list|continuing education"),
    ("preaching", "Preaching and worship", r"preach|pronunciation|sermon|worship|illustration"),
    ("author", "Books and content", r"author|content \("),
    ("money", "Money, trading, and credit", r"trading|receipts|taxes|credit \(|subscriptions|pre-session"),
    ("home", "Home, career, and your own side", r"binder|entities|vehicles|career|house hunt|personal side|websites|small desks|desks|home lab|errands"),
    ("time", "Meetings and time", r"meeting|focus time|travel between|a day that fits|starting in time|voice memos|loose ends|quorum|end-of-day|pre-reads|time map|kit-heatmap"),
    ("people", "People and leave", r"feedback|keep in touch|team coverage|handoffs|reviews and leave|peers"),
    ("documents", "Documents, before and after they go out", r"consistency|shared documents|self-check|before a document|figures, glossary|glossary, conformance|publishing a version|reading time|"
     r"printed patches|setup questions|sign-offs|open questions|drift and open"),
    ("architecture", "Architecture work", r"vendor|cost-of-delay|digest|radar|technical debt|stakeholders|cmdb|recovery|fitness|principles|revisit|rehears|ppm express"),
    ("kit", "Kit itself", r"sandbox|health, reviews|readiness, agents|brief's own sections|second opinion|model lane|self-test|new connector tools"),
]
LEAST = 400            # characters a move has to save to be worth offering: about a hundred tokens
HEAD = ("# {about}\n\nPart of Kit's handbook, kept apart from KIT.md so it's read only when it's needed. Everything in KIT.md holds here too.\n\n")


def parts(text):
    """The blocks under "What you keep": a paragraph that opens with a bold title, and the plain ones after it."""
    a = text.index(SECTION)
    b = re.search(r"(?m)^## ", text[a + len(SECTION):])
    end = a + len(SECTION) + b.start() if b else len(text)
    blocks, out = [x for x in re.split(r"\n\n+", text[a + len(SECTION):end].strip("\n"))], []
    inside = False
    for x in blocks:
        inside = inside and END not in x or START in x
        m = re.match(r"\*\*(.+?)\*\*", x, re.S)
        if inside or END in x:
            out.append((None, x))
        elif m:
            out.append((" ".join(m.group(1).split()).rstrip("."), x))
        elif out and out[-1][0]:
            out[-1] = (out[-1][0], out[-1][1] + "\n\n" + x)
        else:
            out.append(("", x))
    return a + len(SECTION), end, out


def page_of(title):
    if not title or STAY.search(title):
        return ""
    for name, _about, rx in PAGES:
        if re.search(rf"(?i){rx}", title):
            return name
    return ""


def read_page(text):
    """[(title, block)] of a page."""
    body = re.split(r"\n\n+", text.strip("\n"))
    out = []
    for x in body:
        m = re.match(r"\*\*(.+?)\*\*", x, re.S)
        if m:
            out.append((" ".join(m.group(1).split()).rstrip("."), x))
        elif out:
            out[-1] = (out[-1][0], out[-1][1] + "\n\n" + x)
    return out


def index(pages, owner):
    out = [START, f"**Desks (`desks/`).** The rest of this handbook is on a page for each kind of work. Before you use a command below, or when what {owner} "
           "says is about its subject, read that page first: it says when to offer something, what to ask, and what never leaves the desk. Until you have, treat "
           "what the desk keeps as private and change nothing on it. A scheduled run goes by its own prompt."]
    lines = []
    for name, about, _rx in PAGES:
        if name not in pages:
            continue
        rows = read_page(pages[name])
        names, seen = [], set()
        for t, block in rows:
            short = re.sub(r"\s*\(.*?\)\s*$", "", t)
            cmds = [c for c in re.findall(r"`(kit-[a-z0-9-]+)", block) if not (c in seen or seen.add(c))]
            names.append(short + (f" ({', '.join(cmds[:12])}" + (", ..." if len(cmds) > 12 else "") + ")" if cmds else ""))
        lines.append(f"- **`desks/{name}.md`** {about}: " + "; ".join(names) + ".")
    return "\n\n".join(out) + "\n" + "\n".join([""] + lines) + "\n\n" + END


def split(text, had=None, owner="{{OWNER}}"):
    had = dict(had or {})
    a, end, rows = parts(text)
    stay, moved, pages = [], [], {k: read_page(v) for k, v in had.items()}
    for title, block in rows:
        if title is None:
            continue                                  # the old index: written again below
        p = page_of(title)
        if not p:
            stay.append(block)
            continue
        moved.append((title, p))
        mine = pages.setdefault(p, [])
        i = next((i for i, (t, _b) in enumerate(mine) if t == title), None)
        if i is None:
            mine.append((title, block))
        else:
            mine[i] = (title, block)
    about = {n: x for n, x, _r in PAGES}
    texts = {n: HEAD.format(about=about.get(n, n.capitalize())) + "\n\n".join(b for _t, b in rs) + "\n" for n, rs in pages.items() if rs}
    if not texts:
        return text, {}, []
    short = text[:a] + "\n\n" + "\n\n".join(stay) + "\n\n" + index(texts, owner) + "\n\n" + text[end:].lstrip("\n")
    whole = short + "".join(texts.values())
    lost = [t for t, b in rows if t is not None and b not in whole]
    if lost:
        raise ValueError(f"these would be lost, so nothing was split: {', '.join(lost[:4])}")
    return short, texts, moved


def problems(text, pages):
    out = []
    named = set(re.findall(r"`desks/([a-z-]+)\.md`", text))
    out += [f"KIT.md names desks/{n}.md, which isn't there" for n in sorted(named - set(pages))]
    out += [f"desks/{n}.md isn't in KIT.md's index" for n in sorted(set(pages) - named)]
    try:
        here = {t for t, _b in parts(text)[2] if t}
    except ValueError:
        return out + ['KIT.md has no "What you keep" section']
    for n, body in sorted(pages.items()):
        out += [f"{t!r} is in KIT.md and in desks/{n}.md" for t, _b in read_page(body) if t in here]
    line = lambda t: {m.group(1): ln for ln in t.splitlines() for m in [re.match(r"- \*\*`desks/([a-z-]+)\.md`\*\*", ln)] if m}  # noqa: E731
    now, want = line(text), line(index({n: b for n, b in pages.items() if n in {x for x, _a, _r in PAGES}}, "x"))
    out += [f"KIT.md's line for desks/{n}.md doesn't say what's on that page now" for n in sorted(now) if n in want and now[n] != want[n]]    # 1.9.7
    return out


def cmd(argv):
    """kit-commands handbook [--yes] [--root DIR]"""
    import pathlib

    import kit_desk as desk
    import kit_save
    root, yes = desk.opt(argv, "--root"), desk.flag(argv, "--yes")
    desk.done(argv, "kit-commands handbook [--yes] [--root DIR]")
    base = pathlib.Path(root).resolve() / "kit" if root else desk.kit()
    f = base / "KIT.md"
    try:
        text = f.read_text(encoding="utf-8")
    except OSError as e:
        raise desk.Fail(f"can't read {f}: {e.strerror}")
    had = {p.stem: p.read_text(encoding="utf-8") for p in sorted((base / "desks").glob("*.md"))} if (base / "desks").is_dir() else {}
    m = re.search(r"You are Kit, (\S+?)'s", text)
    try:
        short, pages, moved = split(text, {k: v for k, v in had.items() if k in {n for n, _a, _r in PAGES}}, m.group(1) if m else "the owner")
    except ValueError as e:
        raise desk.Fail(str(e) if "lost" in str(e) else 'KIT.md has no "## What you keep" section, so there is nothing to split')
    if short == text and all(had.get(k) == v for k, v in pages.items()):
        bad = problems(text, had)
        print("\n".join(bad) if bad else f"KIT.md is {len(text) / 1000:.0f} KB, and its {desk.plural(len(had), 'page')} match it.")
        return 1 if bad else 0
    by = {}
    for t, p in moved:
        by.setdefault(p, []).append(t)
    saved = len(text) - len(short)
    if saved < LEAST:
        # A move that saves nothing isn't offered (1.9.7): a part as short as the line the index gains for it, or only the index written
        # again. It was offered all the same, as "about 0,000 tokens less in every session".
        if moved:
            print(f"KIT.md is {len(text) / 1000:.0f} KB. {desk.plural(len(moved), 'part')} could go to a desk's page ({'; '.join(re.sub(r' *[(].*', '', t) for t, _p in moved[:6])}), "
                  f"but KIT.md would be {'no shorter' if saved <= 0 else f'only {saved} characters shorter'} for it, so nothing is moved.")
            return 0
        bad = problems(text, had)
        if not bad:
            print(f"KIT.md is {len(text) / 1000:.0f} KB, and nothing in it belongs on a desk's page.")
            return 0
        print("Nothing in KIT.md belongs on a desk's page, but its list of the pages is behind them:\n  " + "\n  ".join(bad))
        if not yes:
            print("Nothing was changed. --yes writes the list again; nothing moves.")
            return 1
    else:
        print(f"KIT.md: {len(text) / 1000:.0f} KB now, {len(short) / 1000:.0f} KB after, about {saved / 4:,.0f} tokens less in every session.")
    for p, ts in by.items():
        print(f"  desks/{p}.md: " + "; ".join(re.sub(r"\s*\(.*", "", t) for t in ts))
    if not yes:
        print("Nothing was changed. --yes moves them, word for word; kit-undo puts it back.")
        return 0
    for p, body in pages.items():
        kit_save.text(base / "desks" / f"{p}.md", body, 0o600 if not root else None)
    kit_save.text(f, short)
    print("Done. A session that's open keeps what it read when it started.")
    return 0
