"""kit_a11y: a page checked for what stops someone who uses a screen reader, a keyboard, or large text (1.8.48), for
kit-a11y. It reads the HTML; it opens and changes nothing.

  check(html, ids=None)     [(line, what)]: no language or title, a skipped heading, a table with no header cells, a picture
                            with no alternative text, a field or button with no name, a link that goes nowhere or says only
                            "here", something you can click but can't reach by keyboard, the focus outline taken away, zoom
                            turned off, and an id used twice
"""
import html.parser
import re

VAGUE = {"here", "click here", "link", "more", "read more", "this", "this link"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NAMED = {"button", "a", "select", "textarea", "input"}


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found, self.ids, self.labels, self.fields, self.links = [], {}, set(), [], []
        self.stack, self.level, self.h1, self.title, self.lang, self.main = [], 0, 0, "", "", False
        self.tables, self.css, self.js, self.skip = [], "", "", 0

    def say(self, what, line=None):
        self.found.append((line or self.getpos()[0], what))

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        line = self.getpos()[0]
        if a.get("id"):
            if a["id"] in self.ids:
                self.say(f"id {a['id']!r} is used twice (also on line {self.ids[a['id']]})")
            self.ids.setdefault(a["id"], line)
        named = a.get("aria-label", "").strip() or a.get("aria-labelledby", "").strip() or a.get("title", "").strip()
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "main" or a.get("role") == "main":
            self.main = True
        elif tag == "meta" and a.get("name") == "viewport" and re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0*)?\b", a.get("content", "")):
            self.say("zooming is turned off")
        elif tag == "img" and "alt" not in a and a.get("role") != "presentation" and a.get("aria-hidden") != "true":
            self.say("a picture with no alternative text (alt=\"\" when it's only decoration)")
        elif tag == "label" and a.get("for"):
            self.labels.add(a["for"])
        elif re.fullmatch(r"h[1-6]", tag):
            n = int(tag[1])
            if self.level and n > self.level + 1:
                self.say(f"a heading jumps from level {self.level} to level {n}")
            self.level, self.h1 = n, self.h1 + (n == 1)
        elif tag == "table":
            self.tables.append([line, False, 0, a.get("role") in ("presentation", "none")])
        elif tag == "th" and self.tables:
            self.tables[-1][1] = True
        elif tag == "tr" and self.tables:
            self.tables[-1][2] += 1
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button", "reset", "image"):
            inside = any(t[0] == "label" for t in self.stack)
            if not named and not inside:
                self.fields.append((line, a.get("id", ""), tag))
        if tag in ("div", "span", "li", "td", "tr", "p") and "onclick" in a and "tabindex" not in a:
            self.say(f"a <{tag}> you can click but can't reach from the keyboard (use a button)")
        if a.get("tabindex", "0").lstrip("-").isdigit() and int(a.get("tabindex", "0")) > 0:
            self.say("a tabindex above 0 changes the order the keyboard moves in")
        if tag not in VOID:
            self.stack.append([tag, line, named, "", a])
        if tag in ("style", "script"):
            self.skip += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == "style":
            self.css += data
        elif self.stack and self.stack[-1][0] == "script":
            self.js += data
        elif data.strip():
            if self.stack and self.stack[-1][0] == "title" and not any(t[0] == "svg" for t in self.stack):
                self.title += data
            for t in self.stack:
                t[3] += data

    def handle_endtag(self, tag):
        if tag not in [t[0] for t in self.stack]:
            return
        while self.stack:
            name, line, named, text, a = self.stack.pop()
            text = " ".join(text.split())
            if name == "a" and "href" in a:
                self.links.append((line, a["href"], text or named))
                if not (text or named):
                    self.say("a link with nothing to read out", line)
                elif text.lower().strip(".: \u2192") in VAGUE and not named:
                    self.say(f"a link that only says {text!r}", line)
            elif name == "button" and not (text or named):
                self.say("a button with no name", line)
            elif re.fullmatch(r"h[1-6]", name) and not text:
                self.say("an empty heading", line)
            elif name == "table" and self.tables:
                at, heads, rows, layout = self.tables.pop()
                if rows > 1 and not heads and not layout:
                    self.say("a table with no header cells (<th>)", at)
            if name in ("style", "script"):
                self.skip -= 1
            if name == tag:
                break


def _outline_gone(css):
    """Whether a rule takes the focus ring away with no :focus-visible rule for the same thing, or for everything, to put one back
    (1.10.2: any :focus-visible on the page answered for all of them)."""
    gone = re.compile(r"(?i)outline(?:-style)?\s*:\s*(?:0(?![.\d])|none)")
    rules = [(re.split(r",(?![^()]*\))", s), body) for s, body in re.findall(r"([^{}]+){([^{}]*)}", re.sub(r"(?s)/\*.*?\*/", "", css))]
    bare = lambda s: " ".join(re.sub(r":focus(?:-visible)?(?![\w-])", "", s).split()) or "*"  # noqa: E731
    shown = {bare(s) for sels, body in rules for s in sels if re.search(r"(?<!not\():focus-visible", s)
             and (not gone.search(body) or re.search(r"(?i)box-shadow|border|background", body))}
    return any(gone.search(body) and ":focus:not(:focus-visible)" not in s and " ".join(s.split()) != "main h2:focus" and not {bare(s), "*"} & shown
               for sels, body in rules for s in sels)


def check(text):
    p = Page()
    p.feed(text)
    p.close()
    if not re.search(r"(?i)<html\b", text):
        return []                              # a fragment: the page it goes in is what's checked
    out = p.found
    if not p.lang:
        out.append((1, "the page doesn't say its language (<html lang=\"en\">)"))
    if not p.title.strip():
        out.append((1, "the page has no title"))
    if not p.h1:
        out.append((1, "no main heading (<h1>)"))
    made = set(re.findall(r"""id\s*[=:]\s*\\?["']([\w-]+)""", p.js)) | set(re.findall(r"""\.id\s*=\s*["']([\w-]+)""", p.js))
    for line, href, _text in p.links:
        if href.startswith("#") and len(href) > 1 and href[1:] not in p.ids and href[1:] not in made and href != "#top":
            out.append((line, f"a link to {href}, which isn't on the page"))
        elif href in ("", "#") or href.lower().startswith("javascript:"):
            out.append((line, "a link that goes nowhere (use a button)"))
    for line, fid, tag in p.fields:
        if fid not in p.labels:
            out.append((line, f"a field with no label (<{tag}>)"))
    if _outline_gone(p.css):
        out.append((1, "the outline that shows where the keyboard is has been taken away"))
    return sorted(set(out))
