#!/usr/bin/env python3
"""Tests for errands by opening hours (kit-errands), the call sheet (kit-touch call, calls, called), and the brief as a
page for a screen reader (kit-audio-brief screen), all 1.8.46: hours read and refused, a trip in closing order, an
errand whose place won't open before it's needed, the rest day and closed days left out; calls by the other person's
hours and time zone; headings with no level skipped, tables as sentences, links that say where they go, and links to
what's overdue and to decide. Made-up names; nothing is sent.

  python3 tests/test_errands.py
"""
import html.parser
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = REPO / "shared/bin"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-errands-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.write_text('OWNER_NAME="Sam"\nREST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\n')
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, now="2026-12-21T15:30:00"):
    env = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY=now[:10], KIT_NOW=now, TZ="America/New_York")
    r = subprocess.run([sys.executable, str(BIN / tool), *args], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout, r.stderr


# ---- errands (21-Dec-2026 is a Monday)
def e(*a, **k):
    return run("kit-errands", *a, **k)


rc, o, err = e("add", "Mail the parcel", "--at", "post")
ok(rc == 1 and "no place 'post'" in err and "--hours" in err, "a place Kit doesn't know: it says how to add it", err)
rc, o, err = e("place", "add", "Post office", "--hours", "Mon-Fri 9:00-17:00; Sat 9:00-12:00", "--area", "Downtown")
ok(rc == 0 and "Post office (Downtown)" in o, "place add", o + err)
e("place", "add", "Tailor", "--hours", "Tue-Fri 10-18; Sat 9:00-15:00", "--area", "Downtown")
e("place", "add", "Bank", "--hours", "Mon-Thu 9 am - 3 pm", "--area", "North", "--closed", "24-Dec-2026")
for bad in ("Mon-Fri", "Someday 9:00-17:00", "Mon 17:00-9:00", "Mon 9:00-25:00"):
    rc, o, err = e("place", "add", "X", "--hours", bad)
    ok(rc == 1 and err.startswith("kit-errands: "), f"hours it can't read are refused: {bad}", o + err)
e("add", "Mail the parcel", "--at", "post", "--by", "12/22")
e("add", "Pick up the suit", "--at", "tailor", "--by", "tomorrow")
rc, o, err = e("add", "Deposit", "--at", "bank", "--by", "today", "--minutes", "20")
ok("opens Tue 22-Dec 09:00, closes 15:00; AFTER it's needed" in o, "closed for the day, and needed today: said", o + err)
rc, o, err = e("plan")
ok(rc == 1 and "Post office (closes 17:00): E1 Mail the parcel" in o and "These wait:" in o
   and o.index("E1") < o.index("These wait") < o.index("E2"), "plan: what's open now, then what waits", o + err)
rc, o, err = e("plan", "--date", "tomorrow", "--from", "9:00", "--to", "18:00")
ok(o.index("Bank (closes 15:00)") < o.index("Post office (closes 17:00)")
   < o.index("Tailor (opens 10:00, closes 18:00)") and "About 50 min" in o,
   "plan: the area that closes first, then by closing time", o + err)
rc, o, err = e("plan", "--date", "tomorrow", "--from", "9:00", "--to", "9:30")
ok("Tailor" in o.split("These wait:")[1], "a place that opens after the trip waits", o)
rc, o, err = e("brief")
ok(o.startswith("Errands (personal)\n") and "E3 Deposit" in o and "[work]" not in o, "the brief", o + err)
e("place", "add", "Saturday market", "--hours", "Sat 8:00-13:00")
rc, o, err = e("add", "Honey", "--at", "market")
ok("no opening in the next 21 days" in o, "open only on the rest day: no opening", o + err)
rc, o, err = e("add", "Cash", "--at", "bank", now="2026-12-24T10:00:00")
ok("opens Mon 28-Dec 09:00" in o, "a closed day is skipped", o)
rc, o, err = e("place", "remove", "Bank")
ok(rc == 1 and "still has open errands" in err, "a place in use isn't removed", err)
rc, o, err = e("done", "e1")
ok(rc == 0 and "Done: Mail the parcel." in o and "E1" not in e()[1], "done", o + err)
ok(oct((KIT / "errands.json").stat().st_mode & 0o777) == "0o600", "the list is yours only")


# ---- the call sheet
def t(*a, **k):
    return run("kit-touch", *a, **k)


t("add", "Pat Doe", "--every", "30", "--note", "asked about the lamp")
t("talked", "Pat Doe", "--date", "2026-12-01")
rc, o, err = t("call", "Pat Doe", "--about", "the spring date", "--promised", "two dates", "--zone", "UTC-8", "--window",
               "9:00-11:00", "--by", "friday")
ok(rc == 0 and "good Tue 22-Dec 12:00-14:00 your time" in o and "you promised: two dates" in o
   and "last call 20 days ago: asked about the lamp" in o and "by Fri 25-Dec" in o,
   "a call: their hours in your time, the promise, the last note", o + err)
t("call", "Lee Poe", "--about", "the invoice", "--by", "today")
t("call", "Dana Roe", "--about", "the audit", "--window", "14:00-16:00", "--work")
rc, o, err = t("calls")
ok(re.search(r"Call now:\n  Lee Poe.*\n  \[work\] Dana Roe: the audit; good until 16:00 your time\nLater:\n  Pat Doe", o),
   "calls: who's in their hours now, the one due first; the rest later", o + err)
ok("Dana" not in t("calls", "--personal")[1] and "Lee" not in t("calls", "--work")[1], "each side by itself")
rc, o, err = t("brief")
ok("Call to make: Lee Poe: the invoice." in o and "Text:" not in o, "the brief: a call due today", o + err)
rc, o, err = t("called", "Pat", "--note", "sent both dates")
people = json.loads((KIT / "touch.json").read_text())
ok(rc == 0 and people["people"][0]["last"] == "2026-12-21" and "You promised: two dates" in o
   and "Pat" not in t("calls")[1], "called: off the sheet, and the last contact noted", o + err)
rc, o, err = t("call", "Pat Doe", "--about", "thanks")
ok("good " in o, "their hours are kept for next time", o)
rc, o, err = t("call", "Kim Joe", "--about", "x", "--zone", "Mars/Base")
ok(rc == 1 and "time zone" in err or "time zones" in err, "a zone it doesn't know is refused", o + err)

# ---- the brief for a screen reader
(KIT / "briefs").mkdir(exist_ok=True)
(KIT / "briefs/2026-12-21.md").write_text("""# Kit \u00b7 Mon 21-Dec-2026

## To do
- [ ] **Pay the fee**: due 18-Dec-2026 (see https://example.com/fees/annual-fee.html)
  - [ ] Find the letter
- [x] Post the card: due 01-Dec-2026
- [ ] Decide on the venue [work] \u2192 by Friday, <b>please</b>

#### Lent out
| Item | Owner | When |
|---|---|---|
| Lamp | Sam | 22-Dec |
| Oil | - | |

## Decisions
Approve the budget [here](https://example.com/budget).
""", encoding="utf-8")
rc, o, err = run("kit-audio-brief", "screen")
page = KIT / "briefs/screen/brief-2026-12-21.html"
text = page.read_text(encoding="utf-8") if page.exists() else ""
ok(rc == 0 and oct(page.stat().st_mode & 0o777) == "0o600" and (KIT / "briefs/screen/.gitignore").exists(),
   "screen: the page is saved for you only", o + err)


class Look(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.levels, self.links, self.ids, self.open, self.bad, self.words = [], [], set(), [], [], ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            self.levels.append(int(tag[1]))
        if "id" in a:
            self.ids.add(a["id"])
        if tag not in ("meta", "link", "br"):
            self.open.append(tag)
        if tag == "a":
            self.links.append([a["href"], ""])

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.bad.append(tag)

    def handle_data(self, data):
        if self.open and self.open[-1] == "a":
            self.links[-1][1] += data


look = Look()
look.feed(text)
ok(not look.bad and not look.open, "every tag closes in its place", (look.bad, look.open))
ok(look.levels[0] == 1 and look.levels.count(1) == 1 and all(b - a <= 1 for a, b in zip(look.levels, look.levels[1:])),
   "one main heading, and no level skipped", look.levels)
ok(all(h[1:] in look.ids for h, _t in look.links if h.startswith("#")), "every link in the page lands somewhere", look.links)
ok("<li>Overdue, 1:" in text and "<li>Decisions, 2:" in text and "Overdue by 3 days: Pay the fee" in text,
   "links to what's overdue and what to decide", text[:900])
out = [t_ for h, t_ in look.links if h.startswith("http")]
ok(out == ["example.com, page annual fee", "example.com, page budget"], "a link says where it goes, not \"here\"", out)
ok("<table" not in text and "Item: Lamp; Owner: Sam; When: December 22." in text and "Item: Oil." in text,
   "a table is sentences", text)
ok("Done: Post the card" in text and "To do: Find the letter" in text and "\u2192" not in text and "&lt;b&gt;" in text,
   "to-dos say so in words; arrows and markup don't leak", text)
# ---- what the 1.8.46 review found (1.8.47)
import datetime as dt  # noqa: E402
sys.path.insert(0, str(REPO / "shared"))
import kit_readable  # noqa: E402
page = kit_readable.page("# Brief\n\n## Decisions\n\n- [ ] Approve the plan: due 18-Dec-2026\n- [ ] Approve the budget: due 30-Dec-2026\n"
                         "- [x] Approve the old one: due 01-Dec-2026\n", dt.date(2026, 12, 21))
ok("<li>Overdue, 1:" in page and "<li>Decisions, 2:" in page and page.count(' id="i') == 2 and page.count('href="#i1"') == 2,
   "an overdue decision is in both lists, with one place in the page; a done one is in neither", page)
D2 = TMP / "errand-kit"
D2.mkdir()


def er(*args, now="2026-12-21T09:00:00"):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-errands"), *args], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, KIT_DIR=str(D2), HOME=str(D2), KIT_TODAY=now[:10], KIT_NOW=now))
    return r.returncode, r.stdout, r.stderr


er("place", "add", "Shop", "--hours", "Mon-Fri 9:00-10:00")
er("place", "add", "Bank", "--hours", "Mon-Fri 9:00-10:00")
er("add", "First", "--at", "Shop", "--minutes", "40", "--by", "2026-12-20")
rc, o, err = er("plan")
ok(rc == 1 and "First (by Sun 20-Dec, LATE)" in o, "one that fits but is past its day says so, and counts", o + err)
er("add", "Second", "--at", "Shop", "--minutes", "40", "--by", "2026-12-21")
er("add", "Third", "--at", "Bank", "--minutes", "20")
rc, o, err = er("plan")
ok("About 60 min" in o and "These wait:" in o and "Second" in o.split("These wait:")[1] and "AFTER it's needed" in o
   and "Third" in o.split("These wait:")[0], "the hour is spent once, across two places", o)
d3 = {"calls": [{"name": "Alex Green"}]}
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
ld = importlib.machinery.SourceFileLoader("kt", str(REPO / "shared/bin/kit-touch"))
kt = importlib.util.module_from_spec(importlib.util.spec_from_loader("kt", ld))
ld.exec_module(kt)
try:
    kt.find_call(d3, "Alex Blue")
    ok(False, "another person's full name doesn't take a call off the sheet")
except kt.Fail:
    ok(kt.find_call(d3, "alex")["name"] == "Alex Green", "another person's full name takes nobody off; a first name alone does")
import kit_slots as sl  # noqa: E402
T0 = dt.datetime(2026, 12, 21, 9)
H = lambda a, b: (T0 + dt.timedelta(hours=a), T0 + dt.timedelta(hours=b))  # noqa: E731
got, left = sl.take([H(0, 1), H(2, 5)], 120)
ok(got == H(2, 4) and left == [H(0, 1), H(4, 5)] and sl.take([H(0, 1), H(2, 3)], 90)[0] is None
   and sl.minutes(sl.take_pieces([H(0, 1), H(2, 3)], 90)[0]) == 90 and sl.take_back([H(0, 1), H(2, 5)], 210)[0][0][0] == H(0.5, 1)[0],
   "kit_slots: one stretch, pieces, and working back", (got, left))

rc, o, err = run("kit-audio-brief", "screen", "--date", "2026-12-20")
ok(rc == 1 and "no brief at" in err, "no brief that day: said", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nerrands, calls, and screen tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
