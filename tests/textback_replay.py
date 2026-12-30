"""Replays made-up texts through kit-textback and writes down everything it did (1.9.13): each reply, each program it would have started, and
what it kept. The Messages app, the calendar, Mail, Claude, and Kit's own commands are stand-ins at subprocess.run, and the clock and the codes are fixed,
so the same texts always give the same account. test_1913_splits.py compares it with textback-answers.json, which was recorded from
kit-textback as it was in 1.9.12, before its parts moved to modules of their own. A change to what a text does on purpose records it again, and the
diff, a line a step, shows everything else it touched.

  python3 tests/textback_replay.py TOOL [--plugins FOLDER --texts FILE]     print the account of TOOL (a kit-textback), as JSON
"""
import base64
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import platform
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

START = 1796569200                     # Sun 06-Dec-2026 15:00 UTC
CLOCK = [float(START)]
PLUGIN = '''
def zap(args, ctx):
    return ctx["propose"]("zap", {"n": len(args)}, "Zap it?")
def do_zap(a, extra, ctx):
    return ("zapped %d %s" % (a["n"], " ".join(extra))).strip()
def ran(args, ctx):
    rc, out, err = ctx["run"](ctx["tool"]("kit-dates") + ["add", *args], timeout=9)
    ctx["log"]("the plug-in ran")
    return "%s %s %s %s" % (rc, out, sorted(ctx), ctx["kit"].name)
def boom(args, ctx):
    raise ValueError("a plug-in that breaks")
def today(ctx):
    return ["Zap: %s" % ctx["day"]]
COMMANDS = {"zap": zap, "zaps": zap, "ran": ran, "boom": boom, "dates": lambda a, c: "the plug-in's dates"}
ACTIONS = {"zap": do_zap}
'''
EVENTS = [{"id": "A|1", "title": "Dinner", "calendar": "DJ1|iCloud", "start": "2026-12-06 19:00", "end": "2026-12-06 20:30", "attendees": 0},
          {"id": "B|2", "title": "Board", "calendar": "DJ1|iCloud", "start": "2026-12-07 09:00", "end": "2026-12-07 10:00", "attendees": 3},
          {"id": "C|3", "title": " Holiday ", "calendar": "Home|iCloud", "start": "2026-12-08 00:00", "end": "2026-12-09 00:00", "all_day": True},
          {"id": "D|4", "title": "holiday", "calendar": "Other|iCloud", "start": "2026-12-08 00:00", "end": "2026-12-09 00:00", "all_day": True},
          {"id": "E|5", "title": "Weekly", "calendar": "Home|iCloud", "start": "2026-12-09 08:00", "end": "2026-12-09 09:00", "recurring": True}]
TODOS = "Alex (4)\n  1. Call the bank  (due 06-Dec-2026) (added 01-Dec-2026)  << today\n  2. Taxes (due 01-Dec-2026)  << OVERDUE\n  3. Paint\n  4. Mow (due 07-Dec-2026)\nKit (1)\n  5. Kit's own\n"
HITS = {"total": 7, "results": [{"id": 40 + n, "title": f"Paper {n}", "label": "Sermons", "ext": "docx", "modified": "2025-01-0%d" % n, "also": [{"ext": "pdf"}] if n == 1 else []}
                                for n in range(1, 6)]}


class Now(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(CLOCK[0], tz)


class Today(dt.date):
    @classmethod
    def today(cls):
        return cls.fromtimestamp(CLOCK[0])


class World:
    """The stand-ins, and the account of what was asked of them."""

    def __init__(self, kit, home):
        self.kit, self.home, self.account = kit, home, []
        self.inbox, self.app, self.phone, self.claude = [], None, True, []

    def tidy(self, s):
        s = str(s)
        for real, said in ((str(self.kit), "KIT"), (str(self.home), "HOME"), (os.path.realpath(sys.executable), "PYTHON"), (sys.executable, "PYTHON"), (tempfile.gettempdir(), "TMP")):
            s = s.replace(real, said)
        ku = sys.modules.get("kit_untrusted")
        s = s.replace(ku.RULE, "THE RULE ON OUTSIDE TEXT") if ku else s
        s = re.sub(r"\bgui/\d+/", "gui/UID/", s)
        s = re.sub(r"(untrusted-text-)[0-9a-f]+|\b[0-9a-f]{32}\b", lambda m: (m.group(1) or "") + "ID", re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d( claude \()", r"WHEN\1", s))
        return re.sub(r"(kit-(?:messages|draft|textback)-)[^./\s]+", r"\1X", re.sub(r"\S*/(shared/bin/)", r"\1", s))

    def run(self, cmd, **kw):
        cmd = [str(c) for c in cmd]
        name = os.path.basename(cmd[1] if cmd[0] == sys.executable else cmd[0])
        rest = cmd[2:] if cmd[0] == sys.executable else cmd[1:]
        note = {"ran": [name] + [self.tidy(c) for c in rest]}
        env = kw.get("env") or {}
        kept = {k: v for k, v in env.items() if k in ("KIT_SHOWN", "KIT_SHOWN_KEEP", "KIT_LIBRARY_SAFE")}
        if env.get("PATH", "").startswith(str(self.home)):
            kept["PATH"] = "Kit's"
        if kept:
            note["env"] = kept
        note["limit"] = kw.get("timeout")
        if "--body-file" in rest:
            note["body"] = pathlib.Path(rest[rest.index("--body-file") + 1]).read_text(encoding="utf-8")
        if name == "osascript":
            note["script"] = "file" if "POSIX file" in kw["input"] else "text"
        rc, out, err = 0, "", ""
        if name == "claude":                     # its closed folders are kit_closed's and kit_permissions' to say, and they grow
            stop = rest.index("--disallowedTools") if "--disallowedTools" in rest else len(rest)
            note["ran"] = [name] + [self.tidy(c) for c in rest[:stop]] + rest[stop:stop + 3]
            if kw.get("cwd"):
                note["cwd"] = self.tidy(kw["cwd"])
            got = self.claude.pop(0) if self.claude else {"result": "An answer."}
            if got == "slow":
                self.account.append(note)
                raise subprocess.TimeoutExpired(cmd, 1)
            kw["stdout"].write(json.dumps(got))
        elif name == "open":
            a = dict(zip(rest[rest.index("--args") + 1::2], rest[rest.index("--args") + 2::2]))
            if self.app is not None:
                pathlib.Path(a["--out"]).write_text(self.app, encoding="utf-8")
            else:
                msgs = [m for m in self.inbox if m["rowid"] > int(a["--since"])]
                pathlib.Path(a["--out"]).write_text(json.dumps({"max_rowid": max([m["rowid"] for m in self.inbox] or [100]), "messages": msgs if a["--since"] != "-1" else []}), encoding="utf-8")
        elif name == "osascript":
            rc, err = (0, "") if self.phone is True or (self.phone == "second" and rest[1] == "alt@example.com") else (1, "no such service")
        elif name == "security":
            rc = 1
        elif name in ("kitcal", "todo", "kit-library", "kit-dates", "kit-expiry", "kit-touch", "kitmail", "kit-cost", "kit-ppmx", "launchctl") or name.startswith("kit-"):
            rc, out, err = self.kit_says(name, rest)
        self.account.append(note)
        return subprocess.CompletedProcess(cmd, rc, out, err)

    def kit_says(self, name, a):
        first = a[0] if a else ""
        if name == "kitcal":
            return 0, json.dumps([e for e in EVENTS if a[2] <= e["start"][:10] <= a[4]] if first == "events" else {}), ""
        if name == "todo":
            if first == "done":
                return (0, f"Done: {a[1]}", "") if a[1] == "1" else (1, "", f"No item {a[1]}") if a[1] == "9" else (1, "", "The list has moved. Nothing was changed: look again")
            if first == "--force" or a:
                return (1, "", "Not added: it matches 3. Paint\nmore") if a == ["paint"] else (0, "Added: " + " ".join(a), "")
            return 0, TODOS, ""
        if name == "kit-library":
            if first == "search" and "nothing" in a:
                return 0, json.dumps({"total": 0, "results": []}), ""
            if first == "search" and "--ref" in a and "grace" in a:
                return 1, "", "kit-library: not a Bible reference: grace"
            if first == "search":
                return 0, json.dumps(HITS), ""
            if first == "show":
                return (1, "", "kit-library: #43 is closed to texts (work)") if a[1] == "43" else (0, json.dumps({"id": int(a[1]), "title": f"Paper {a[1]}"}), "")
            if first == "fetch":
                return 0, "copied\n" + json.dumps({"id": int(a[1]), "title": f"Paper {a[1]}", "path": f"/x/{a[1]}.docx", "phone": "iCloud Drive > Kit"}), ""
        if name == "kit-dates":
            return 0, json.dumps([{"date": "2026-12-06", "label": "Blake's birthday", "action": "card"}]) if "--json" in a else "06-Dec Blake's birthday", ""
        if name == "kit-expiry" and "--json" in a:
            return 0, json.dumps([{"name": n, "state": s, "date": d, "health": h} for n, s, d, h in (("passport", "SOON", "2026-12-20", False), ("license", "NODATE", None, False),
                                                                                                    ("domain", "ok", "2027-05-01", False), ("flu shot", "SOON", "2026-12-20", True))]), ""
        if name == "kit-touch" and not a:
            return 0, "OVERDUE  Sam    40 days\nDUE  Pat [work]  2 days\nok  Lee", ""
        if name == "kitmail" and first == "inbox":
            return 0, json.dumps([{"from": f"\"Person {n}\" <p{n}@example.com>", "subject": f"Subject {n}"} for n in range(8)]), ""
        if name == "kit-cost" and first == "check":
            return 0, "ok", ""
        return 0, f"{name} {' '.join(a)}: done", ""


def message(rowid, words, **more):
    m = {"rowid": rowid, "guid": f"g{rowid}", "text": words, "date": CLOCK[0], "service": "iMessage", "assoc": 0, "item": 0}
    m.update(more)
    return m


def archived(text):
    """A message's body as Messages archives it."""
    raw = text.encode("utf-8")
    size = bytes([len(raw)]) if len(raw) < 128 else b"\x81" + len(raw).to_bytes(2, "little")
    return base64.b64encode(b"\x04\x0bstreamtyped\x81NSMutableString\x00NSString\x01\x94\x84\x01+" + size + raw + b"\x86").decode()


LUNCH = {"result": json.dumps({"title": "Lunch", "date": "2026-12-11", "start": "12:30", "end": None, "all_day": False, "location": "Olive Garden", "calendar": "DJ1", "notes": ""})}
MOVE = {"result": json.dumps({"id": "A|1", "date": "2026-12-12", "start": "20:00", "end": None})}
MOVE_INVITED = {"result": json.dumps({"id": "B|2", "date": "2026-12-12", "start": "20:00", "end": None})}
MOVE_REPEATS = {"result": json.dumps({"id": "E|5", "date": "2026-12-12", "start": "20:00", "end": None})}
DRAFT = {"result": json.dumps({"to": ["mike@example.com", "not an address"], "subject": "Thank you", "body": "Mike,\nthank you."})}
# Each command, and each way of asking for one. What follows a text is what Claude says when it's asked.
TEXTS = [
    ("Kit",), ("kit help",), ("Kit ?",), ("kit commands",), ("Kit today",), ("KIT: today!",), ("kit agenda",), ("kit tomorrow",), ("kit week",), ("Kit, what's on today?",), ("kit what's on for tomorrow",),
    ("kit my week",), ("kit my day",), ("kit todos",), ("kit list",), ("kit queue",), ("kit todo call the bank fri",), ("kit add to buy milk",), ("kit remind me to call Pat",), ("kit todo",),
    ("kit todo paint",), ("kit todo force paint",), ("kit done",), ("kit done 1",), ("kit done 9",), ("kit done 3",), ("kit done one",), ("kit status",), ("kit brief",), ("kit dates",),
    ("kit date Blake 11-14 birthday card",), ("kit date Sam Rivera 2021-03-01 work anniversary note",), ("kit date 11-14",), ("kit birthday Lee 3/4",), ("kit date add Kim 4-Jan call work",),
    ("kit renewals",), ("kit renew passport 05/12/2031",), ("kit renew",), ("kit renewed car registration",), ("kit renewed",), ("kit touch",), ("kit touch add Sam every 30 days",),
    ("kit touch snooze Sam 14",), ("kit talked to Mike yesterday",), ("kit spoke to Lee",), ("kit called Mom",), ("kit texted Mike friday",), ("kit find",), ("kit find more",), ("kit send 2",),
    ("kit find prodigal son in sermons",), ("kit find more",), ("kit send 2",), ("kit send 3",), ("kit send 99",), ("kit send",), ("kit search \"living water\"",), ("kit find nothing",),
    ("kit sermons on Luke 15",), ("kit sermons grace",), ("kit preached",), ("kit sermons nothing",), ("kit mail",), ("kit email 48",), ("kit inbox",), ("kit approve",), ("kit approve K7QD2M 1,3",),
    ("kit event",), ("kit event Lunch with Mike Friday 12:30 at Olive Garden", LUNCH), ("kit schedule nothing", {"result": "{\"error\": \"no date\"}"}), ("kit event garbage", {"result": "no json here"}),
    ("kit move",), ("kit move dinner to Saturday 8pm", MOVE), ("kit reschedule board", MOVE_INVITED), ("kit move weekly", MOVE_REPEATS), ("kit move x", {"result": "{\"error\": \"which one?\"}"}),
    ("kit draft",), ("kit draft to mike@example.com thanking him", DRAFT), ("kit draft to Mike", {"result": json.dumps({"to": ["Mike"], "subject": "x", "body": "y"})}),
    ("kit yes",), ("kit no",), ("kit cancel",), ("kit more",), ("kit more calendar",), ("kit skip upkeep",), ("kit skipped trading",), ("kit less mail",), ("kit less",),
    ("kit zap a b",), ("kit zaps",), ("kit ran Lee 1-2",), ("kit boom",), ("Kit, when is the letter due?",), ("kit something slow", "slow"), ("kit nothing said", {"result": ""}),
    ("kit find \"unclosed",), ("kit todo 'quotes' \"and\" \\back $(whoami) `x` ; rm -rf ~",), ("kit todo caf\u00e9 \u2014 na\u00efve \U0001f600 \u202e\u200b x",), ("kit\u00a0today",), ("kit todo line one\nline two\ttab",),
    ("Kit todo nul \x00 in it",), ("kit todo " + "long " * 500,), ("kit todo --force x",), ("kit done -1",), ("kit done \u0663",), ("kit yes \u0661\u0662\u0663\u0664",)]
# Texts that are nobody's command: not for Kit, Kit's own, or not a message.
NOT = ["hello", "kitchen sink", "Kit's run didn't finish", "Kit \u00b7 Mon 05-Oct", "Kit (hi)", "", "   ", "\ufffc", "ask Kit today", "kits today", "Kit -", "Kit \u2014 today", "\u041a\u0456t today", "kit\u200btoday", "\"kit today\""]


@contextlib.contextmanager
def stand_ins(world):
    platform.processor()          # some Pythons start uname to answer this, once: that's Python's own program, and not one of Kit's
    real = subprocess.run, time.time, secrets.choice, dt.datetime, dt.date, time.sleep
    dice = random.Random(7)
    subprocess.run, time.time, secrets.choice = world.run, lambda: CLOCK[0], lambda s: s[dice.randrange(len(s))]
    dt.datetime, dt.date, time.sleep = Now, Today, lambda s: None
    try:
        yield
    finally:
        subprocess.run, time.time, secrets.choice, dt.datetime, dt.date, time.sleep = real


class Replay:
    def __init__(self, tool, plugins=None):
        self.top = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix="kit-replay-")))
        self.kit, home = self.top / "kit", self.top / "home"
        inst = self.kit / ".install"
        for d in ("shared/morning", "calendar", "textback.d", "platform/mac/textback/KitMessages.app", "state"):
            (inst / d).mkdir(parents=True)
        (self.kit / "briefs").mkdir()
        home.mkdir()
        (self.kit / "STATUS.md").write_text("# Status\n\nAll well.\n" + "- a line of it\n" * 90, encoding="utf-8")
        (self.kit / "briefs/latest-text.txt").write_text("The brief.\n", encoding="utf-8")
        (inst / "calendar/config.json").write_text(json.dumps({"default": "DJ1|iCloud", "secondary": "Home|iCloud"}), encoding="utf-8")
        (inst / "shared/morning/config").write_text("TEXTBACK=\"on\"\nIMESSAGE_TO=\"(555) 010-1234\"\nIMESSAGE_TO_ALT=\"Alt@example.com\"\nTEXTBACK_MAX_PER_HOUR=\"900\"\n", encoding="utf-8")
        (inst / "textback.d/zap.py").write_text(PLUGIN, encoding="utf-8")
        (inst / "textback.d/broken.py").write_text("raise RuntimeError('broken')\n", encoding="utf-8")
        for p in sorted(pathlib.Path(plugins).glob("*.py")) if plugins else []:
            if p.name != "trade.py":             # the trading one stays out of every test
                shutil.copy(p, inst / "textback.d" / p.name)
        for k in [k for k in os.environ if k.startswith("KIT_") or k in ("RESTDAY", "QUIET_HOURS", "REST_DAY", "XPC_SERVICE_NAME")]:
            os.environ.pop(k)
        os.environ.update(KIT_DIR=str(self.kit), HOME=str(home), USERPROFILE=str(home), USER="alex", TZ="UTC", CLAUDE_CODE_OAUTH_TOKEN="made-up")
        time.tzset()
        self.world, self.tool, self.plugins, self.row, self.out, self.last = World(self.kit, home), str(tool), plugins, 100, {}, None
        shared = str(pathlib.Path(tool).resolve().parent.parent)
        sys.path.insert(0, shared)
        sys.dont_write_bytecode = True

    def load(self):
        ld = importlib.machinery.SourceFileLoader("kit_textback_replay", self.tool)
        tb = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
        ld.exec_module(tb)
        return tb

    def kept(self):
        """What's in Kit's folder now that a text could have changed."""
        d, out = self.kit / ".install/textback", {}
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            if p.name == ".look.lock":
                continue
            s = p.read_text(encoding="utf-8", errors="replace")
            out[re.sub(r"\.unreadable.*", ".unreadable", p.name)] = {"mode": oct(p.stat().st_mode & 0o777), "text": json.loads(s) if p.suffix == ".json" and s.startswith("{") and s.endswith("}") else s.splitlines()[-6:]}
        return out

    def step(self, name, fn, keep=True):
        log = self.kit / ".install/logs/textback.log"
        was = len(log.read_text(encoding="utf-8")) if log.exists() else 0
        self.world.account = []
        said, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            try:
                got = fn()
            except Exception as e:  # noqa: BLE001 - what it raises is part of the account
                got = f"{type(e).__name__}: {e}"
        rec = {"gave": self.world.tidy(got) if got is not None else None, "did": self.world.account}
        if said.getvalue() or err.getvalue():
            rec["said"], rec["err"] = self.world.tidy(said.getvalue()), self.world.tidy(err.getvalue())
        if log.exists():
            rec["log"] = self.world.tidy(log.read_text(encoding="utf-8")[was:]).splitlines()
        if keep:
            now = json.loads(self.world.tidy(json.dumps(self.kept())))
            rec["kept"], self.last = "as it was" if now == self.last else now, now
        while name in self.out:
            name += " (again)"
        self.out[name] = rec
        return rec

    def text(self, tb, words, name=None, wait=61, keep=False, **more):
        CLOCK[0] += wait
        self.row += 1
        self.world.inbox.append(message(self.row, words, **more))
        return self.step(name or repr(words)[:90], lambda: tb.main(["once"]), keep)

    def codes(self):
        p = self.kit / ".install/textback/pending.json"
        return list(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else []

    def code(self):
        return self.codes()[-1]

    def dry(self, texts):
        """Each text as a dry run, first: nothing may be sent or kept."""
        tb = self.load()
        for t in texts:
            self.world.claude = list(t[1:])
            CLOCK[0] += 5
            self.step("test " + repr(t[0])[:90], lambda: tb.main(["test", t[0]]))
        tb.DRY = False
        (self.kit / ".install/textback.d/broken.py").unlink()

    def live(self, texts, confirm=False):
        tb = self.load()
        self.step("the first look", lambda: tb.main(["once"]))
        for t in texts:
            self.world.claude = list(t[1:])
            was = self.codes()
            self.text(tb, t[0])
            for c in [c for c in self.codes() if c not in was and confirm]:
                self.text(tb, f"kit yes {c}", f"yes to {t[0]!r}")
        self.step("after them all", lambda: None)

    def rules(self):
        """Who may command Kit, the codes, and never answering twice."""
        tb, w = self.load(), self.world
        for words in NOT:
            self.text(tb, words, "not for Kit: " + ascii(words))
        for name, more in (("SMS", {"service": "SMS"}), ("no service said", {"service": ""}), ("a reaction", {"assoc": 2001}), ("a rename", {"item": 2}), ("before Kit listened", {"date": 5}),
                           ("from its archived body", {"text": None, "body": archived("kit todo from the body")}), ("a long archived body", {"text": None, "body": archived("kit todo " + "w " * 100)}),
                           ("an unreadable body", {"text": None, "body": "%%%"}), ("a late one", {"date": CLOCK[0] - 3000}), ("an object mark", {"text": "\ufffcKit todo with a picture"})):
            self.text(tb, "kit todos", name, **more)
        self.text(tb, "kit todo twice", "once")
        self.row += 1
        w.inbox.append(message(self.row, "kit todo twice", date=CLOCK[0] + 3))
        self.step("its other copy, three seconds on", lambda: tb.main(["once"]))
        self.text(tb, "kit todo twice", "the same words a minute later")
        w.inbox += [message(self.row + 3, "kit todo later"), message(self.row + 1, "kit todo earlier"), message(self.row + 2, "KIT  todo   later")]
        self.row += 3
        self.step("three at once, out of order", lambda: tb.main(["once"]), True)
        self.step("nothing new", lambda: tb.main(["once"]))
        self.step("a text Kit sent", lambda: tb.main(["sent", "Kit budget: 96% used"]))
        self.text(tb, "Kit budget: 96% used", "Kit's own text coming back")
        st = json.loads((self.kit / ".install/textback/state.json").read_text(encoding="utf-8"))
        st["last_rowid"] -= 3
        (self.kit / ".install/textback/state.json").write_text(json.dumps(st), encoding="utf-8")
        self.step("the last messages handed over a second time", lambda: tb.main(["once"]))
        # ---- codes
        self.text(tb, "kit zap a b", "a change is proposed", keep=True)
        c = self.code()
        self.text(tb, "kit yes ZZZZ", "a wrong code", keep=True)
        self.text(tb, "kit yes " + c[:3], "a short code")
        self.text(tb, "kit yes " + c.lower() + " now home", "the right one, small letters, more words", keep=True)
        self.text(tb, "kit yes " + c, "used twice")
        self.text(tb, "kit zap", "another")
        c = self.code()
        self.text(tb, "ok " + c, "a code without Kit's name")
        self.text(tb, "kit yes " + c, "by SMS", service="SMS")
        self.text(tb, "Kit confirm " + " ".join(c), "a code in pieces")
        self.text(tb, "kit zap 1", "a third")
        c = self.code()
        self.text(tb, "kit yes " + c, "too late by then", wait=901, keep=True)
        self.text(tb, "kit zap 1", "two waiting, one")
        a = self.code()
        self.text(tb, "kit zap 2 3", "two waiting, two")
        b = self.code()
        self.text(tb, "kit no " + a.lower() + ".", "drops the first", keep=True)
        self.text(tb, "kit yes " + a, "which is gone")
        self.text(tb, "kit yes " + b + "!", "the second still works")
        self.text(tb, "kit zap", "one more")
        self.text(tb, "kit no", "drops them all", keep=True)
        for words, said in (("kit event Lunch Friday 12:30", LUNCH), ("kit move dinner to Saturday", MOVE), ("kit draft to mike@example.com", DRAFT), ("kit send 2", None)):
            if said is None:
                self.text(tb, "kit find x")
            w.claude = [said] if said else []
            self.text(tb, words, "asks: " + words)
            self.text(tb, f"kit yes {self.code()} home", "confirms: " + words)
        self.step("a job's own proposal", lambda: tb.main(["propose", "gone-kind", '{"x": 1}', "Do a thing?"]))
        self.text(tb, "kit yes " + self.code(), "a kind that isn't there now")
        self.step("a proposal that isn't JSON", lambda: tb.main(["propose", "zap", "{", "x"]))
        self.step("a proposal cut short", lambda: tb.main(["propose", "zap"]))
        pend = self.kit / ".install/textback/pending.json"
        self.text(tb, "kit zap", "one more, before the list is damaged")
        c = self.code()
        pend.write_text(pend.read_text(encoding="utf-8")[:30], encoding="utf-8")
        self.text(tb, "kit yes " + c, "the list of codes is damaged", keep=True)
        for p in pend.parent.glob("pending.json.unread*"):
            p.unlink()

    def trouble(self):
        """A phone that doesn't answer, a pause, a limit, and records that can't be read."""
        tb, w = self.load(), self.world
        state, paused, cfg = self.kit / ".install/textback/state.json", self.kit / ".install/PAUSED", self.kit / ".install/shared/morning/config"
        (self.kit / ".install/state/restday-held.jsonl").write_text("".join(json.dumps({"held": "2026-12-05T09:00:00", "until": "2026-12-05T18:00:00", "kind": "rest day", "source": "test",
                                                                                        "text": f"Alert {i}: sample"}) + "\n" for i in (1, 2)), encoding="utf-8")
        w.phone = False
        self.text(tb, "kit todo while the phone is off", "a reply that doesn't go", keep=True)
        self.text(tb, "kit more", "held texts, and the phone is off", keep=True)
        w.phone = "second"
        self.step("too soon to try again", lambda: tb.main(["once"]))
        CLOCK[0] += 301
        self.step("tried again, to the second address", lambda: tb.main(["once"]), True)
        w.phone = False
        self.text(tb, "kit zap", "a proposal that doesn't go")
        c = self.code()
        self.text(tb, "kit yes " + c, "its yes, whose answer doesn't go", keep=True)
        paused.write_text("", encoding="utf-8")
        CLOCK[0] += 4000
        self.step("paused", lambda: tb.main(["once"]), True)
        w.phone = True
        self.text(tb, "kit todo while paused", "a text while paused")
        self.text(tb, "kit todo while paused too", "and another", keep=True)
        paused.unlink()
        self.step("resumed: each kept answer goes once", lambda: tb.main(["once"]), True)
        self.step("and not again", lambda: tb.main(["once"]))
        self.text(tb, "kit yes " + c, "and its code is spent")
        w.phone = False
        self.text(tb, "kit todo never", "one that never goes")
        CLOCK[0] += 13 * 3600
        self.step("given up on", lambda: tb.main(["once"]), True)
        w.phone = True
        keep = cfg.read_text(encoding="utf-8")
        cfg.write_text(keep.replace('"900"', "2"), encoding="utf-8")
        for n in range(4):
            self.text(tb, f"kit todo number {n}", f"two an hour: {n + 1}", keep=n > 1)
        cfg.write_text(keep.replace('"900"', '"lots"'), encoding="utf-8")
        self.text(tb, "kit todo x", "a limit that isn't a number", wait=4000)
        cfg.write_text(keep, encoding="utf-8")
        for name, app in (("no access", json.dumps({"error": "no-access", "detail": "authorization denied"})), ("still no access", json.dumps({"error": "no-access"})), ("half an answer", '{"max_ro')):
            w.app = app
            self.text(tb, "kit todo unseen: " + name, name, keep=True)
        w.app = None
        self.step("access again", lambda: tb.main(["once"]), True)
        state.write_text(state.read_text(encoding="utf-8")[:40], encoding="utf-8")
        self.text(tb, "kit todo as the state broke", "the state is damaged", keep=True)
        self.text(tb, "kit todo after it", "after it", keep=True)
        for conf in ("TEXTBACK=\"on\"\n", "TEXTBACK=\"on\"\nIMESSAGE_TO=\"+1 555 010 1234\"\n", "TEXTBACK=\"on\"\nIMESSAGE_TO=\"+44 20 7946 0000\"\nIMESSAGE_TO_ALT=\"Me@example.com\"\nTEXTBACK_ASK=\"off\"\n"):
            cfg.write_text(conf, encoding="utf-8")
            self.text(tb, "kit whose texts are these", "whose texts: " + repr(conf))
        self.step("status", lambda: tb.main(["status"]))
        self.step("log 3", lambda: tb.main(["log", "3"]))
        self.step("help", lambda: tb.main(["help"]) if "kit-textback watch" in tb.__doc__ else 9, False)
        self.out["help"].pop("said")              # the manual's own words may change

    def account(self, texts=None, rules=True):
        texts = texts or TEXTS
        try:
            with stand_ins(self.world):
                self.dry(texts)
                self.live(texts, confirm=not rules)
                if rules:
                    self.rules()
                    self.trouble()
        finally:
            shutil.rmtree(self.top, ignore_errors=True)
        return self.out


def compared(tool, answers, *more):
    """The steps whose account isn't the one kept in ANSWERS: [(step, what was, what is)]."""
    r = subprocess.run([sys.executable, __file__, str(tool), *map(str, more)], capture_output=True, text=True, encoding="utf-8", timeout=300)
    if r.returncode:
        return [("the replay itself", "", r.stderr[-1500:])]
    was, now = json.loads(pathlib.Path(answers).read_text(encoding="utf-8")), json.loads(r.stdout)
    return [(k, json.dumps(was.get(k))[:1500], json.dumps(now.get(k))[:1500]) for k in list(dict.fromkeys([*was, *now])) if was.get(k) != now.get(k)]


def written(account):
    """The account as it's kept: a line for each step, so a change shows which."""
    return "{\n" + ",\n".join(json.dumps(k) + ": " + json.dumps(v, sort_keys=True) for k, v in account.items()) + "\n}"


def main(argv):
    tool, opts = argv[0], dict(zip(argv[1::2], argv[2::2]))
    texts = [tuple(t) for t in json.loads(pathlib.Path(opts["--texts"]).read_text(encoding="utf-8"))] if "--texts" in opts else None
    print(written(Replay(tool, opts.get("--plugins")).account(texts, rules=not texts)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
