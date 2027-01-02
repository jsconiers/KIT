#!/usr/bin/env python3
"""Tests for a change that got no answer (1.10.1, item 332; shared/kit_change.py): it's looked for, said as made, refused, or not known, and never asked
again on its own. The calendar, mail, and PPM Express are stand-ins here: none is touched.

  python3 tests/test_1101_twice.py
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1101-twice-")).resolve()
os.environ.update(HOME=str(TMP), KIT_DIR=str(TMP / "kit"))
(TMP / "kit").mkdir()
sys.path.insert(0, str(HERE / "shared"))
import kit_change as kc  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print("ok  " if cond else "FAIL", name, "" if cond else str(detail)[:900])


# ---- the three answers
asked = []


def says(*answer):
    return lambda: asked.append(1) or answer


def looks(*seen):
    it = iter(seen)
    return lambda: next(it)


did = kc.change(says(0, "done", ""), looks(), wait=0)
ok(did and did.state == "made" and did.out == "done", "it said so: made, and nothing is looked for")
did = kc.change(says(3, "", "no such\ncalendar"), looks(), wait=0)
ok(not did and did.state == "refused" and did.said == "no such calendar", "it said no: refused, in its words", did.said)
did = kc.change(says(kc.SLOW, "", ""), looks(True), 90, "Calendar", 0)
ok(did and "Calendar didn't answer in 90 seconds, but it was done" in did.said, "no answer, and it's there: made", did.said)
did = kc.change(says(kc.SLOW, "", ""), looks(False, True), wait=0)
ok(did.state == "made", "no answer, and it's there a moment later: made")
did = kc.change(says(kc.SLOW, "", ""), looks(False, False), wait=0)
ok(did.state == "unsure" and "may still turn up" in did.said and not did, "no answer, and it isn't there: not known, and that's said", did.said)
for there in (looks(None), None):
    did = kc.change(says(kc.SLOW, "", ""), there, wait=0)
    ok(did.state == "unsure" and "may or may not have been done" in did.said, "no answer, and nowhere to look: not known", did.said)
ok(len(asked) == 7, "nothing is ever asked twice", asked)
ok(kc.ask([sys.executable, "-c", "import time; time.sleep(9)"], 0.3)[0] == kc.SLOW, "a command that runs out of time is told from one that failed")
ok(kc.ask([sys.executable, "-c", "import sys; sys.exit('no')"])[::2] == (1, "no") and kc.ask([str(TMP / "nothing")])[0] == 1, "and one that failed, or isn't there, from it")

# ---- looking for an event, with a calendar that answers, adds and then says nothing, or can't be read
fake = TMP / "kitcal.py"
fake.write_text("""import json, os, pathlib, sys, time
f = pathlib.Path(os.environ["HOME"]) / "cal.json"
rows = json.loads(f.read_text()) if f.exists() else []
how = (pathlib.Path(os.environ["HOME"]) / "how").read_text()
with open(f.with_name("asked"), "a") as a: a.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "events":
    sys.exit("denied") if "blind" in how else print(json.dumps(rows))
else:
    if "adds" in how:
        rows.append({"title": "Choir", "start": "2030-01-04 19:00", "calendar": "Home"}); f.write_text(json.dumps(rows))
    time.sleep(5)
""")
CAL = [sys.executable, str(fake)]


def add(how, rows=()):
    (TMP / "how").write_text(how)
    (TMP / "cal.json").write_text(json.dumps(list(rows)))
    there = kc.event(CAL, "Choir", "2030-01-04", "19:00", "Home|iCloud")
    return kc.change(lambda: kc.ask([*CAL, "add"], 1.5), there, 1.5, "Calendar", 0)


ONE = {"title": "Choir", "start": "2030-01-04 19:00", "calendar": "Home"}
ok(add("adds").state == "made", "an event that went in without a word is found")
ok(add("adds", [ONE]).state == "made" and add("says nothing", [ONE]).state == "unsure", "one of the same name that was there already isn't taken for it")
ok(add("adds, blind").state == "unsure", "a calendar that can't be read isn't read as an empty one")

# ---- PPM Express: an update that shows is made; anything else says what was seen, and nothing is sent again
from ppmx import client as px  # noqa: E402
from ppmx import tools as pt  # noqa: E402


class Client:
    def __init__(self, now, unsure=True):
        self.now, self.sent, self.unsure = now, 0, unsure

    def send(self, *a, **k):
        self.sent += 1
        raise px.PPMXError(504, "couldn't confirm PPM Express made the change", self.unsure)

    def get(self, *a, **k):
        if isinstance(self.now, Exception):
            raise self.now
        return self.now


def write(method, body, now, unsure=True):
    ctx = object.__new__(pt.Context)
    ctx.client, ctx.token, ctx.settings, ctx.owner = Client(now, unsure), "t", type("S", (), {"writes": True})(), True
    try:
        return ctx.write(method, "tasks", body), ctx.client.sent
    except px.PPMXError as e:
        return str(e), ctx.client.sent


new = {"updates": {"Status": "Done", "DueDate": "2030-01-04"}}
got, n = write("PATCH", new, {"id": "1", "Status": "Done", "DueDate": "2030-01-04T00:00:00Z"})
ok(isinstance(got, dict) and n == 1, "PPM Express: an update that shows is made, and sent once", (got, n))
got, n = write("PATCH", new, {"id": "1", "Status": "Open", "DueDate": "2030-01-04"})
ok("it shows the new DueDate, and the rest can't be told" in str(got) and n == 1, "one that shows in part says which", got)
got, n = write("POST", {"attributes": {"Name": "Book the room"}}, [{"id": "7", "Name": "book the room"}])
ok("the one of that name (7) was there before" in str(got) and n == 1, "a new one: one of its name that was there already is said to be that (1.10.2)", got)
got, n = write("POST", {"attributes": {"Name": "Book the room"}}, [])
ok("none of that name there yet" in str(got), "and none is said too", got)
got, n = write("PATCH", new, px.PPMXError(500, "down"))
ok("Kit couldn't look for it" in str(got) and n == 1, "when it can't be looked for, that's said", got)
got, n = write("PATCH", new, {"Status": "Done"}, unsure=False)
ok("Kit looked" not in str(got) and n == 1, "a plain refusal stays one", got)

# ---- by text: what you read
import kit_textbase as base  # noqa: E402
import kit_textdo as do  # noqa: E402
ok(base.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.3)[0] == kc.SLOW, "kit-textback's own caller tells too slow from no")
real, kc.change = kc.change, lambda run, there, limit, what="", wait=3, _c=kc.change: _c(run, None, limit, what, 0)
base.run = lambda cmd, timeout=60, **k: (kc.SLOW, "", "no answer")
event = {"title": "Choir", "date": "2030-01-04", "start": "19:00", "end": "20:00", "all_day": False, "cal": "Home", "location": "", "minutes": 60, "id": "A", "from": "2030-01-03 19:00"}
with contextlib.redirect_stderr(io.StringIO()):
    try:
        said = do.do_calendar_add(event, "", None)
    except KeyError as e:
        said = f"needs {e}"
ok("said no" not in said and "may or may not" in said and "before you ask again" in said, "a calendar that never answered isn't told as a no", said)
kc.change = real

# ---- the held texts of a rest day: marked, said, and never to two addresses
import kit_restday as kr  # noqa: E402
kr.HELD.parent.mkdir(parents=True, exist_ok=True)
rows = [{"text": "one", "at": "2030-01-05T10:00"}, {"text": "one", "at": "2030-01-05T10:00"}]
kr.HELD.write_text("".join(json.dumps(r) + "\n" for r in rows))
kr.maybe(rows[:1])
ok([bool(r.get("maybe")) for r in kr.held()] == [True, False], "a held text with no answer is marked, and only that one", kr.held())
kr.clear([r for r in kr.held() if r.get("maybe")])
ok(len(kr.held()) == 1, "and it can be taken out alone", kr.held())

# ---- kit-text: Messages that never answers
sh = HERE / "bin/kit-text"
if sh.is_file() and shutil.which("zsh"):
    text = sh.read_text(encoding="utf-8")
    ok('"(-1712)"' in text and "with timeout of 40 seconds" in text and '-z "$URGENT"' in text, "kit-text: an ordinary text that got no answer isn't tried again, an urgent one is")
    ok(subprocess.run(["zsh", "-n", str(sh)], capture_output=True).returncode == 0, "and it reads as a script")
with contextlib.suppress(OSError):
    shutil.rmtree(TMP)
print(f"{P} passed, {F} failed")
sys.exit(bool(F))
