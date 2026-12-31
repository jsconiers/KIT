"""kit_cue: a cue sheet for one phone call (1.9.6), for kit-touch cue: the number to call, the reference, what they said last time, what you
promised, and the exact question, on one page that clears itself.

  page(kit, row, hours)     briefs/drafts/call-NAME-NUMBER.html, owner-only: the words are gone from the screen after HOURS, and the file at the
                            next look (any kit-touch, and the morning brief runs one)
  sweep(kit, now)           the pages whose time is up, deleted; how many

A reference number is fine. An account, card, or Social Security number isn't: ten digits or more in the reference are refused, and so is a
number shaped like a card's or a Social Security number anywhere but in --number, which is the phone's (1.9.13).
Standard library only.
"""
import datetime as dt
import pathlib
import re

import kit_desk as desk

CARD_OR_SSN = re.compile(r"(?<!\d)(?:\d(?:[ -]?\d){12,18}|\d{3}([ -])\d{2}\1\d{4})(?!\d)")
MARK = re.compile(r'<meta name="kit-gone-after" content="([^"]+)">')


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "call"


def file_name(name, now):
    """call-NAME-NUMBER.html: the number comes from the whole name and the minute (1.9.7). A name with no Latin letters shortened to
    "call", so two people's sheets were one file, and so were two calls to one person."""
    import hashlib
    return f"call-{slug(name)}-{hashlib.sha256(f'{name}|{now.isoformat()}'.encode('utf-8')).hexdigest()[:6]}.html"


def page(kit, row, hours, now):
    gone = now + dt.timedelta(hours=hours)
    rows = [("Call", row["name"] + (f", {row['number']}" if row.get("number") else "")), ("How to say it", row.get("sounds")), ("Reference", row.get("ref")), ("It's about", row.get("about")),
            ("Last time", row.get("said")), ("You promised", row.get("promised"))]
    body = "".join(f"<h2>{desk.esc(k)}</h2><p>{desk.esc(v)}</p>" for k, v in rows if v)
    body += f'<h2>Ask</h2><p style="font-size:1.5rem"><strong>{desk.esc(row["ask"])}</strong></p>'
    body += "<h2>What they say</h2>" + '<p style="border-bottom:1px solid #767676;height:2rem"></p>' * 4
    body += f'<p class="small">This page clears itself on {gone:%a %d-%b} at {gone:%H:%M}.</p>'
    text = desk.page(f"Call {row['name']}", f'<div id="c">{body}</div>'
                     f"<script>setInterval(function(){{if(Date.now()>{int(gone.timestamp() * 1000)}){{document.getElementById('c').textContent='This page has cleared itself.'}}}},15000)</script>")
    text = text.replace("<title>", f'<meta name="kit-gone-after" content="{gone.isoformat(timespec="seconds")}"><title>', 1)
    p = desk.write_private(pathlib.Path(kit) / "briefs" / "drafts" / file_name(row["name"], now), text)
    return p, gone


def sweep(kit, now=None):
    n, now = 0, now or dt.datetime.now()
    for p in (pathlib.Path(kit) / "briefs" / "drafts").glob("call-*.html"):
        try:
            m = MARK.search(p.read_text(encoding="utf-8", errors="replace")[:2000])
            if m and dt.datetime.fromisoformat(m.group(1)) <= now:
                p.unlink()
                n += 1
        except (OSError, ValueError):
            continue
    return n


def cmd(sheet, argv):
    """kit-touch cue NAME --ask "THE QUESTION" [--ref R] [--number N] [--said "LAST TIME"] [--promised P] [--about A] [--hours 24]
    SHEET is what the call sheet and the person's notes already say."""
    import kit_daily as kd
    import kit_undo
    kit = desk.kit()
    got = {k: desk.opt(argv, f"--{k}", "") for k in ("ask", "ref", "number", "said", "promised", "about")}
    hours = desk.number(desk.opt(argv, "--hours", "24"), "--hours", 1, 168)
    name = " ".join(argv)
    if not name or name.startswith("--") or not got["ask"]:
        raise desk.Fail('kit-touch cue NAME --ask "THE EXACT QUESTION" [--ref REFERENCE] [--number PHONE] [--said "WHAT THEY SAID LAST TIME"]')
    if len(re.sub(r"\D", "", got["ref"])) >= 10:
        raise desk.Fail("that reference looks like an account or a card number. Kit doesn't keep those: leave it off, and read it from the card")
    if any(CARD_OR_SSN.search(v) for v in [name] + [v for k, v in got.items() if k != "number"]):
        raise desk.Fail("that has a card or a Social Security number in it. Kit doesn't keep those: leave it off, and read it from the card")
    desk.no_secret(*got.values())
    kit_undo.none("a page that clears itself keeps no copy")
    old = sheet(name)
    row = dict(old, name=old.get("name") or name, **{k: v for k, v in got.items() if v})
    now = kd.now() if hasattr(kd, "now") else dt.datetime.now()
    p, gone = page(kit, row, hours, now)
    print(f"{p.relative_to(kit)}: open it before you dial. It clears itself {gone:%a %d-%b %H:%M}.")
    for k, label in (("said", "what they said last time (--said)"), ("ref", "a reference (--ref)")):
        if not row.get(k):
            print(f"  It has no {label}.")
    return 0
