"""kit_readable: a brief as a page a screen reader moves through easily (1.8.46), for kit-audio-brief screen.

  page(md, on, title)    HTML: one main heading and sections in order with no level skipped; "Go to" links at the top,
                         to what's overdue and what needs a decision first, then each section; every link says where it
                         goes; each table row is a sentence that names its columns; a to-do says whether it's done, and
                         when it's due in words. No symbols that read out as noise, no color that carries meaning.

Text only: the page has no script and loads nothing. Standard library only.
"""
import datetime as dt
import html
import re

MONTHS = "January February March April May June July August September October November December".split()
MON3 = [m[:3] for m in MONTHS]
DATE = re.compile(r"\b(\d{1,2})-(" + "|".join(MON3) + r")(?:-(\d{4}))?\b|\b(\d{4})-(\d{2})-(\d{2})\b")
DECIDE = re.compile(r"(?i)\b(?:decid\w*|decision\w*|approv\w*|choose|your call|say which|yes or no|sign[- ]off)\b")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)|(https?://[^\s<>)\]]+)")
SAY = (("\u2192", " to "), ("->", " to "), (" & ", " and "), ("~", "about "), (" @ ", " at "),
       ("\u2026", "..."), (" vs. ", " versus "), (" vs ", " versus "), ("w/ ", "with "))


def due_date(text, on):
    """The date after "due" in a line, or None. A day with no year is this year's, or next year's when it's long past."""
    m = re.search(r"(?i)\bdue:?\s+(?:[a-z]{3},?\s+)?", text)
    d = DATE.match(text, m.end()) if m else None
    if not d:
        return None
    try:
        if d.group(4):
            return dt.date(int(d.group(4)), int(d.group(5)), int(d.group(6)))
        day = dt.date(int(d.group(3) or on.year), MON3.index(d.group(2)) + 1, int(d.group(1)))
        return day.replace(year=on.year + 1) if not d.group(3) and (on - day).days > 180 else day
    except ValueError:
        return None


def in_words(m):
    try:
        if m.group(4):
            d = dt.date(int(m.group(4)), int(m.group(5)), int(m.group(6)))
            return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
        return f"{MONTHS[MON3.index(m.group(2))]} {int(m.group(1))}" + (f", {m.group(3)}" if m.group(3) else "")
    except ValueError:
        return m.group(0)


def link_name(url):
    """What a bare address opens, in words: "example.com, page budget review"."""
    m = re.match(r"(?i)https?://(?:www\.)?([^/?#]+)([^?#]*)", url)
    if not m:
        return url
    last = re.sub(r"\.\w{2,5}$", "", m.group(2).rstrip("/").rsplit("/", 1)[-1])
    last = " ".join(re.sub(r"[-_+%]|%20", " ", last).split())
    return m.group(1) + (f", page {last}" if last and re.search(r"[A-Za-z]{3}", last) and len(last) <= 60 else "")


def inline(text):
    """One line's text as HTML."""
    out, at = [], 0

    def plain(t):
        t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
        t = re.sub(r"(?<!\w)[*_](\S(?:.*?\S)?)[*_](?!\w)", r"\1", t).replace("`", "")
        t = re.sub(r"\[(work|personal)\]", r"(\1)", t, flags=re.I)
        t = re.sub(r"\s*\u00b7\s*", ", ", t)
        for a, b in SAY:
            t = t.replace(a, b)
        t = DATE.sub(in_words, t)
        return html.escape(re.sub(r"[ \t]{2,}", " ", t), quote=False)
    for m in LINK.finditer(text):
        out.append(plain(text[at:m.start()]))
        url = m.group(2) or m.group(3).rstrip(".,;:")
        words = m.group(1) or ""
        if not words or re.fullmatch(r"(?i)here|link|this|open|more|https?://\S+", words.strip()):
            words = link_name(url)
        if re.match(r"(?i)https?://", url):
            out.append(f'<a href="{html.escape(url)}">{html.escape(words, quote=False)}</a>')
        else:                                    # a file or a place in the page: its name is enough
            out.append(plain(words))
        at = m.end() - (len(m.group(3)) - len(url) if m.group(3) else 0)
    out.append(plain(text[at:]))
    return "".join(out)


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def blocks(md):
    """[("heading", level, text) | ("item", depth, state, text) | ("table", head, rows) | ("para", text)]."""
    out, lines, i = [], md.replace("\r\n", "\n").split("\n"), 0
    fence = False
    while i < len(lines):
        ln = lines[i]
        i += 1
        if re.match(r"^\s*(?:```|~~~)", ln):
            fence = not fence
            continue
        if not ln.strip() or re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", ln) or re.match(r"^\s*<!--.*-->\s*$", ln):
            out.append(("gap",))
            continue
        h = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", ln)
        if h:
            out.append(("heading", len(h.group(1)), h.group(2)))
            continue
        if not fence and ln.lstrip().startswith("|") and i < len(lines) and re.fullmatch(r"[\s|:-]+", lines[i]) \
                and "-" in lines[i]:
            head, rows = cells(ln), []
            i += 1
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            out.append(("table", head, rows))
            continue
        m = None if fence else re.match(r"^(\s*)(?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)$", ln)
        if m:
            state = "" if m.group(2) is None else "To do" if m.group(2) == " " else "Done"
            out.append(("item", len(m.group(1).expandtabs(4)) // 2, state, m.group(3)))
            continue
        ln = re.sub(r"^\s*>\s?", "", ln)
        if out and out[-1][0] in ("para", "item") and not fence:       # a wrapped line goes on with its own
            out[-1] = out[-1][:-1] + (out[-1][-1] + " " + ln.strip(),)
        else:
            out.append(("para", ln.strip()))
    return [b for b in out if b[0] != "gap"]


def page(md, on, title="Brief"):
    """The page's HTML for a brief's Markdown, for the day ON."""
    parts = blocks(md)
    if parts and parts[0][0] == "heading":
        title = re.sub(r"[*`]", "", parts.pop(0)[2]) or title
    levels = sorted({b[1] for b in parts if b[0] == "heading"})
    body, sections, overdue, decisions, n, depth, prev, refs = [], [], [], [], 0, 0, 1, 0

    def close(to=0):
        nonlocal depth
        while depth > to:
            body.append("</li></ul>")
            depth -= 1
    heading = ""
    for b in parts:
        if b[0] == "heading":
            close()
            level = min(levels.index(b[1]) + 2, prev + 1, 6)       # never a level skipped
            prev = level
            heading = b[2]
            n += 1
            sections.append((n, level, heading))
            body.append(f'<h{level} id="s{n}" tabindex="-1">{inline(heading)}</h{level}>')
        elif b[0] == "item":
            _k, d, state, text = b
            d = min(d, depth) + 1
            if d > depth:
                body.append("<ul><li")
                depth += 1
            else:
                close(d)
                body.append("</li><li")
            due = due_date(text, on) if state != "Done" else None
            late = bool(due and due < on) or bool(re.match(r"(?i)\W*overdue\b", text) and state != "Done")
            wants = state != "Done" and (DECIDE.search(text) or re.search(r"(?i)\bdecisions?\b", heading))
            ref = ""
            if late or wants:                    # one place in the page, in each list it belongs to (1.8.47)
                refs += 1
                ref = f"i{refs}"
                if late:
                    overdue.append((ref, text))
                if wants:
                    decisions.append((ref, text))
            days = (on - due).days if late and due else 0
            body.append((f' id="{ref}" tabindex="-1"' if ref else "") + ">" + (f"{state}: " if state else "")
                        + (f"Overdue by {days} day{'s' if days != 1 else ''}: " if days else "") + inline(text))
        elif b[0] == "table":
            close()
            head, rows = b[1], b[2]
            body.append(f"<p>A list of {len(rows)}, from a table with {len(head)} columns: "
                        + ", ".join(inline(h) for h in head if h) + ".</p><ol>")
            for r in rows:
                said = [f"{inline(h)}: {inline(c)}" if h else inline(c) for h, c in zip(head, r) if c and c not in ("-", "\u2013", "\u2014")]
                body.append("<li>" + ("; ".join(said) or "empty") + ".</li>")
            body.append("</ol>")
        else:
            close()
            ref = ""
            if DECIDE.search(b[1]) and re.search(r"(?i)\bdecisions?\b", heading):
                refs += 1
                ref = f"i{refs}"
                decisions.append((ref, b[1]))
            body.append(f"<p{f' id=' + chr(34) + ref + chr(34) + ' tabindex=' + chr(34) + '-1' + chr(34) if ref else ''}>"
                        f"{inline(b[1])}</p>")
    close()
    nav = ['<nav aria-label="Go to"><h2>Go to</h2><ul>']
    for name, rows in (("Overdue", overdue), ("Decisions", decisions)):
        if rows:
            nav.append(f"<li>{name}, {len(rows)}:<ul>" + "".join(
                f'<li><a href="#{r}">{re.sub("<[^>]*>", "", inline(t))[:90]}</a></li>' for r, t in rows) + "</ul></li>")
        else:
            nav.append(f"<li>{name}: none</li>")
    nav += [f'<li><a href="#s{i}">{re.sub("<[^>]*>", "", inline(t))}</a></li>' for i, lv, t in sections if lv == 2]
    nav.append("</ul></nav>")
    css = ("body{font:1.15rem/1.6 system-ui,sans-serif;max-width:42rem;margin:0 auto;padding:1rem;color:#111;"
           "background:#fff}a{color:#0645ad;text-decoration:underline}a:focus,[tabindex]:focus{outline:3px solid #0645ad;"
           "outline-offset:2px}li{margin:.35rem 0}@media(prefers-color-scheme:dark){body{color:#eee;background:#111}"
           "a{color:#9cc4ff}a:focus,[tabindex]:focus{outline-color:#9cc4ff}}")
    t = re.sub("<[^>]*>", "", inline(title))
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"><title>{t}</title><style>{css}</style></head>\n<body>\n<main>\n'
            f"<h1>{t}</h1>\n" + "\n".join(nav) + "\n" + "".join(
                x if x.startswith((" id=", ">")) else "\n" + x for x in body) + "\n</main>\n</body></html>\n")
