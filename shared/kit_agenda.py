"""kit_agenda: one agenda at more than one length (1.8.48), for kit-meetprep --lengths.

An agenda is a list: "- Choose the vendor ~10m [must] (Dana, Lee)". The minutes are what you give it (5 without any), [must]
is what the meeting is for, and the names are who that item can't go without. Lines that aren't list items are left alone;
the first heading is the title.

  read(text)        (title, [{"what", "minutes", "said", "must", "who"}])
  fit(items, n)     {"minutes", "close", "now", "later", "who", "free", "over"}: what's done in N minutes, in the order given,
                    the musts first when it's short; two minutes (three from 45 up) kept to close; who's needed, and who isn't
  lines(plan)       the plan as Markdown
"""
import re

TIME = re.compile(r"(?i)(?:~\s*|\(\s*)?\b(\d{1,3})\s*(?:m|min|mins|minutes)\b\)?")
MUST = re.compile(r"(?i)\[(must|decide|decision)\]")
WHO = re.compile(r"\(([^()]*[A-Za-z][^()]*)\)\s*$")


def read(text):
    title, items = "", []
    for ln in text.splitlines():
        h = re.match(r"^#{1,6}\s+(.*?)\s*$", ln)
        if h and not title:
            title = h.group(1)
        m = re.match(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?(.+?)\s*$", ln)
        if not m:
            continue
        s, t = m.group(1), TIME.search(m.group(1))
        what = TIME.sub("", MUST.sub("", s)).strip()
        w = WHO.search(what)
        who = [x.strip() for x in re.split(r",|\band\b|&", w.group(1)) if x.strip()] if w else []
        what = re.sub(r"\s{2,}", " ", WHO.sub("", what) if w else what).strip(" :,-")
        if what:
            items.append({"what": what, "minutes": max(1, int(t.group(1))) if t else 5, "said": bool(t), "must": bool(MUST.search(s)), "who": who})
    if not items:
        raise ValueError('no agenda items: a list like "- Choose the vendor ~10m [must] (Dana, Lee)"')
    return title, items


def fit(items, n):
    close = 3 if n >= 45 else 2
    room, take = n - close, []
    for i, x in sorted(enumerate(items), key=lambda p: (not p[1]["must"], p[0])):
        if x["minutes"] <= room:
            take.append(i)
            room -= x["minutes"]
    now = [x for i, x in enumerate(items) if i in take]
    later = [x for i, x in enumerate(items) if i not in take]
    who = list(dict.fromkeys(w for x in now for w in x["who"]))
    everyone = list(dict.fromkeys(w for x in items for w in x["who"]))
    return {"minutes": n, "close": close, "now": now, "later": later, "who": who, "free": [w for w in everyone if w not in who], "over": room,
            "short": [x["what"] for x in later if x["must"]]}


def lines(p):
    out, at = [f"## {p['minutes']} minutes", ""], 0
    for x in p["now"]:
        out.append(f"- {at:02d}-{at + x['minutes']:02d}  {x['what']}" + (" (must)" if x["must"] else "") + (f": {', '.join(x['who'])}" if x["who"] else "")
                   + ("" if x["said"] else " (no time given: 5 min)"))
        at += x["minutes"]
    out.append(f"- {at:02d}-{at + p['close']:02d}  Who does what, by when")
    if p["over"]:
        out.append(f"- {p['over']} min to spare: end early")
    if p["who"]:
        out.append("\nNeeded: " + ", ".join(p["who"]) + (f". Not needed at this length: {', '.join(p['free'])}" if p["free"] else "") + ".")
    if p["short"]:
        out.append(f"\nToo short for what it's for: {'; '.join(p['short'])} won't fit.")
    if p["later"]:
        out.append("\nMoves to later or to mail: " + "; ".join(f"{x['what']} ({x['minutes']} min)" for x in p["later"]) + ".")
    return out
