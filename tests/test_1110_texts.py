#!/usr/bin/env python3
"""Texts and to-dos in 1.10.0: a number means the item on the list that reached you (212), two to-dos with one title are two (213), each
text goes once (220), the week by text (221), a pointer isn't an answer (224), and one identity for a row on a numbered list (174). The
phone, the inbox, and the calendar are stand-ins; nothing is sent. Throwaway folders only.

Run: python3 tests/test_1110_texts.py"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED, BIN = REPO / "shared", REPO / "shared/bin"
TMP = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix="kit-1110-texts-")))
HOME, KIT = TMP / "home", TMP / "home/Claude/Agents/kit"        # deliver.py finds its own under the home folder
QUEUE, SHOWN = KIT / "QUEUE.md", KIT / ".install/state/shown"
for d in (HOME, KIT / ".install/state", KIT / ".install/shared/morning", KIT / ".install/platform/mac/textback/KitMessages.app"):
    d.mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\nTEXTBACK="on"\nIMESSAGE_TO="me@example.com"\n', encoding="utf-8")
for k in [k for k in os.environ if k.startswith(("KIT_", "TEXTBACK", "REST", "QUIET")) or k == "XPC_SERVICE_NAME"]:
    os.environ.pop(k)
os.environ.update(HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), KIT_TODAY="2026-12-21", TZ="America/New_York", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", KIT_LOCK_WAIT="3")
if hasattr(time, "tzset"):
    time.tzset()
sys.path.insert(0, str(SHARED))
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{str(detail)[:700]}]" if not cond else ""))
    if not cond:
        fails.append(what)


A = "(added 01-Dec-2026)"


def queue(*items, fresh=True):
    if fresh:
        shutil.rmtree(SHOWN, True)
    QUEUE.write_text("# Queue\n\n## Alex\n\n" + "".join(f"- [ ] {i}\n" for i in items) + "\n## Kit\n\n## Waiting on others\n\n## Done\n", encoding="utf-8")


def left():
    return [ln[6:].replace("**", "").replace(" " + A, "") for ln in QUEUE.read_text(encoding="utf-8").split("## Kit")[0].splitlines() if ln.startswith("- [ ]")]


def run(name, *args, **env):
    r = subprocess.run([sys.executable, str(BIN / name), *args], capture_output=True, text=True, encoding="utf-8", timeout=60, env=dict(os.environ, **env), stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def todos():
    """Two to-dos with one title, and what a number means."""
    p18, p25, ren = f"**Permit**: due 18-Dec-2026 {A}", f"**Permit**: due 25-Dec-2026 {A}", f"**Renewal** {A}"
    queue(p18, p25, ren)
    run("todo")
    run("todo", "same", "2", "3")
    ok("id" not in QUEUE.read_text(encoding="utf-8").replace("Kit", ""), "no id is written in the list you read", QUEUE.read_text(encoding="utf-8"))
    ok(not [p for p in SHOWN.glob("ids-*") if "ermit" in p.read_text(encoding="utf-8")] and list(SHOWN.glob("ids-*")), "the ids are kept without the words of any item")
    r = run("todo", "done", "3")
    ok(left() == ["Permit: due 18-Dec-2026"] and "Done with it: Permit" in r[1], "finishing one finishes the one it's tied to, not the first with that title", (r, left()))
    queue(p18 + "\n  - Same as: Renewal", p25 + "\n  - Same as: Renewal", ren + "\n  - Same as: Permit")
    was = QUEUE.read_bytes()
    run("todo")
    r = run("todo", "done", "3")
    ok(r[0] and QUEUE.read_bytes() == was and "2 open ones have that title" in r[2], "an old tie that fits two is asked about, with nothing changed", r)
    run("todo", "same", "3", "2")
    r = run("todo", "done", "3")
    ok(left() == ["Permit: due 18-Dec-2026"], "and once you say which, it's that one", (r, left()))
    queue(p18, p25 + "\n  - Same as: Renewal", ren + "\n  - Same as: Permit")
    run("todo", "done", "3")
    ok(left() == ["Permit: due 18-Dec-2026"], "an old tie is settled by the one that says the same back", left())
    queue(p18, p25, ren)
    run("todo")
    run("todo", "same", "2", "3")
    text = QUEUE.read_text(encoding="utf-8")
    QUEUE.write_text(text.replace("- [ ] " + p25 + "\n  - Same as: Renewal\n", ""), encoding="utf-8")
    r = run("todo", "done", "3")
    ok(left() == ["Permit: due 18-Dec-2026"] and "Left open: Permit" in r[1], "the tied one gone, another with its title is left open, and said", (r, left()))
    queue(p18, p25, ren)
    run("todo")
    run("todo", "same", "2", "3")
    run("todo", "edit", "2", "Building permit")
    run("todo", "done", "3")
    ok(left() == ["Permit: due 18-Dec-2026"], "a tied one given a new title is still tied", left())

    for name, twin in (("undated", f"**Permit** {A}"), ("added another day", "**Permit**: due 18-Dec-2026 (added 02-Dec-2026)")):
        queue(p18, f"**Chairs** {A}", twin)
        run("todo")
        queue(f"**Chairs** {A}", twin, fresh=False)
        r = run("todo", "done", "1")
        ok(r[0] and len(left()) == 2 and "isn't on it any more" in r[2], f"a number whose to-do has gone finishes no other with its title ({name})", (r, left()))
    queue(f"**Alpha** {A}", f"**Beta** {A}")
    run("todo")
    text = QUEUE.read_text(encoding="utf-8")
    QUEUE.write_text(text.replace("**Alpha**", "**Alpha, by hand**"), encoding="utf-8")
    r, r2 = run("todo", "done", "1"), run("todo", "done", "2")
    ok(r[0] and "Nothing was changed" in r[2] and left() == ["Alpha, by hand"], "one reworded by hand is refused, and the others keep their numbers", (r, r2, left()))
    # two lists: what's changed at the keyboard is followed on the one that was texted
    queue(f"**Alpha** {A}", f"**Beta** {A}", f"**Beta** {A}")
    run("todo", KIT_SHOWN="text")
    run("todo")
    run("todo", "edit", "1", "Alpha, reworded")
    run("todo", "due", "1", "25-Dec-2026")
    run("todo", "done", "2")
    r = run("todo", "done", "2", KIT_SHOWN="text")
    ok(r[0] and "is finished" in r[2] and len(left()) == 2, "finished at the keyboard, its number in the text finishes no twin", (r, left()))
    r = run("todo", "done", "1", KIT_SHOWN="text")
    ok("Done: Alpha, reworded" in r[1] and left() == ["Beta"], "reworded and dated at the keyboard, its number in the text still finds it", (r, left()))
    # the ids lost, or damaged
    queue(f"**Alpha** {A}", f"**Beta** {A}")
    run("todo")
    f = next(SHOWN.glob("ids-todo-alex*.json"))
    f.write_text(f.read_text(encoding="utf-8")[:20], encoding="utf-8")
    r = run("todo", "done", "2")
    ok(left() == ["Alpha"] and list(SHOWN.glob("ids-todo-alex*.unreadable")), "with the ids damaged, a number goes by the words, and the damaged file is kept", (r, list(SHOWN.iterdir())))
    shutil.rmtree(SHOWN)
    r = run("todo", "done", "1")
    ok(left() == [], "and with nothing kept at all, it's a place in the list as before", r)
    queue(f"**Alpha** {A}")
    run("todo", KIT_READ_ONLY="1")
    ok(not SHOWN.exists(), "behind the read-only door the list keeps nothing")
    queue(f"**Alpha** {A}", f"**Beta** {A}")
    run("todo")
    run("todo", KIT_SHOWN_FOR="abc")
    ok(any(p.name.startswith("held.abc.") for p in SHOWN.iterdir()), "a list on its way is put by")
    import kit_shown
    run("todo", "done", "1")
    kit_shown.commit("abc", KIT)
    r = run("todo", "done", "1")
    ok(r[0] and left() == ["Beta"] and not kit_shown.holds("abc", KIT), "and one shown late doesn't bring a finished number back", (r, left()))


class Phone:
    def __init__(self, tb):
        self.got, self.works, self.tb = [], True, tb

    def text(self, to, msg):
        if self.works == "unsure":
            return self.tb.textout.Unsure(": timed out")
        if not self.works:
            return ": the phone is off"
        self.got.append(msg)
        return None

    def file(self, to, path):
        return self.text(to, str(path))


def textback():
    for p in ("state.json", "pending.json", "sent.jsonl"):
        if (KIT / ".install/textback" / p).exists():
            (KIT / ".install/textback" / p).unlink()
    ld = importlib.machinery.SourceFileLoader("kit_textback_1110", str(BIN / "kit-textback"))
    tb = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(tb)
    tb.textout.PHONE = phone = Phone(tb)
    inbox, n = [], [100]

    def fetch(since, chats, wait):
        m, inbox[:] = list(inbox), []
        return n[0], m, None

    def text(words):
        n[0] += 1
        inbox.append({"rowid": n[0], "date": time.time() - 30 * (200 - n[0]), "text": words, "service": "iMessage"})
        return look()

    def look():
        try:
            tb.one_look(tb.read_config(), 0)
        except Exception as e:  # noqa: BLE001 - what reaches the watcher is what's looked at
            return f"{type(e).__name__}: {e}"
        return phone.got[-1] if phone.got else ""

    def sooner():
        st = tb.base.load_state()
        for u in st.get("unsent", []):
            u["last"] = 0
        tb.base.save_state(st)
    tb.fetch, tb.text, tb.look, tb.sooner, tb.phone = fetch, text, look, sooner, phone
    tb.base.save_state({"last_rowid": 100, "since_time": 0})
    return tb


def shown_numbers():
    """212: the numbers are those of the last list that reached the phone."""
    three = [f"**{x}** {A}" for x in ("Alpha", "Beta", "Gamma")]
    queue(*three)
    held = lambda: {p: p.read_bytes() for p in KIT.rglob("*") if p.is_file() and not {"logs", "locks"} & set(p.parts)}  # noqa: E731
    was = held()
    for t in ("kit todo check printer", "kit todo 123", "kit todo find the keys", "kit todos", "kit today", "kit add list 3"):
        r = run("kit-textback", "test", t)
        now = held()
        ok(r[0] == 0 and now == was, f"test “{t}” changes nothing", (r, [str(p) for p in now if now[p] != was.get(p)]))

    def after(label, between, want, lists=1):
        queue(*three)
        tb = textback()
        tb.text("kit todos")
        queue(*three[1:], fresh=False)
        between(tb)
        said = tb.text("kit done 2")
        ok(left() == want, label, (said, left(), tb.phone.got))
        return tb, said
    after("“kit done 2” goes by the list that was texted", lambda tb: None, ["Gamma"])
    after("a test of the list in between changes nothing", lambda tb: run("kit-textback", "test", "kit todos"), ["Gamma"])

    def lost(tb):
        tb.phone.works = False
        tb.text("kit todos")
        tb.phone.works = True
    after("a list that never went doesn't count", lost, ["Gamma"])

    def late(tb):
        lost(tb)
        tb.sooner()
        tb.look()
        ok("(2)" in tb.phone.got[-1], "the list that failed goes on a later look", tb.phone.got)
    after("and once it has gone, its numbers do", late, ["Beta"])

    def maybe(tb):
        tb.phone.works = "unsure"
        tb.text("kit todos")
        tb.phone.works = True
    tb, said = after("after one that may have gone, Kit asks", maybe, ["Beta", "Gamma"])
    ok("can't tell whether it arrived" in said, "and says why", said)
    tb.text("kit todos")
    tb.text("kit done 2")
    ok(left() == ["Beta"], "a new list settles it", (left(), tb.phone.got))
    # the library's numbers go the same way
    tb = textback()
    hits = [{"id": 1, "title": "One", "label": "S", "ext": "pdf"}]
    tb.textdo.library = lambda a: ({"total": 1, "results": hits}, None)
    tb.text("kit find one")
    hits[0]["id"] = 2
    tb.phone.works = False
    tb.text("kit find two")
    st = tb.base.load_state()
    ok(st["last_ids"] == {"1": 1} and st["last_find"]["args"] == ["one"], "documents: a list that never went doesn't count", st)
    tb.phone.works = True
    tb.sooner()
    tb.look()
    st = tb.base.load_state()
    ok(st["last_ids"] == {"1": 2} and not st["unsent"], "and once it goes, it does", st)


def once():
    """220: each text once, and no code lost."""
    tb = textback()
    o, b = tb.textout, tb.base
    real = o.kit_texts.receipt

    def full(*a):
        raise OSError(28, "No space left on device")
    tb.phone.works = False
    tb.text("kit help")
    tb.phone.works, o.kit_texts.receipt = True, full
    try:
        said = []
        for _ in range(3):
            tb.sooner()
            said.append(tb.look())
        ok(len(tb.phone.got) == 1 and not any("Error" in str(x) for x in said) and not b.load_state()["unsent"], "a reply that went but couldn't be noted goes once, and the watcher stays up", (len(tb.phone.got), said))
        tb.phone.got.clear()
        said = [tb.text("kit help"), tb.look()]
        ok(len(tb.phone.got) == 1 and "Error" not in str(said), "and so does a first reply", said)
    finally:
        o.kit_texts.receipt = real
    tb.phone.works = False
    tb.text("kit help")
    tb.phone.works = True
    tb.phone.got.clear()
    tb.sooner()
    keep, b.save_state = b.save_state, full
    for _ in range(3):
        tb.look()
    ok(not tb.phone.got, "with a state that can't be saved, a waiting reply isn't sent at every look", tb.phone.got)
    b.save_state = keep

    class Stop(BaseException):
        pass

    def stops(to, msg):
        tb.phone.got.append(msg)
        raise Stop
    tb.phone.text = stops
    for _ in range(4):
        tb.sooner()
        try:
            tb.look()
        except Stop:
            pass
    ok(len(tb.phone.got) == 2 and not b.load_state()["unsent"], "stopped each time just after a send, it's tried once more and no more", tb.phone.got)

    import kit_texts
    ledger = b.LEDGER
    ledger.write_text(json.dumps({"t": 5, "h": "old"}) + "\n", encoding="utf-8")
    kit_texts.receipt(ledger, "first")
    real, others = kit_texts.kit_save.text, []

    def between(path, *a, _real=real, **k):
        others.append(threading.Thread(target=kit_texts.receipt, args=(ledger, "second")))
        others[-1].start()
        time.sleep(.2)
        return _real(path, *a, **k)
    kit_texts.kit_save.text = between
    try:
        kit_texts.receipts(ledger)
    finally:
        kit_texts.kit_save.text = real
    [t.join() for t in others]
    got = kit_texts.receipts(ledger)
    ok(len(others) == 1 and {b.digest("first"), b.digest("second")} == got, "a text noted while the list is trimmed isn't lost, and an old one goes", (others, got))
    env = dict(os.environ)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import deliver, kit_texts, contextlib\n"
            "took = []\nreal = kit_texts._receipts_turn\nkit_texts._receipts_turn = lambda *a: took.append(1) or real(*a)\n"
            "deliver.record_sent('from the brief', 'morning'); print(len(took))\n")
    r = subprocess.run([sys.executable, "-c", code, str(SHARED)], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    ok(r.stdout.strip() == "1" and b.digest("from the brief") in kit_texts.receipts(ledger), "deliver.py notes its texts in the same turn", r)

    rules, saves = tb.textrules, []
    code = lambda s: s.split("kit yes ")[1][:4]  # noqa: E731
    one = code(rules.propose("k", {}, "First"))
    real, two = rules.pending_save, []

    def slow(p):
        if not saves:
            saves.append(threading.Thread(target=lambda: two.append(run("kit-textback", "propose", "k", "{}", "Second", KIT_LOCK_WAIT="20")[1])))
            saves[0].start()
            time.sleep(1)
        return real(p)
    rules.pending_save = slow
    ctx = {"actions": {"k": lambda a, x, c: "Accepted"}}
    got = rules.cmd_yes([one], ctx)
    saves[0].join()
    rules.pending_save = real
    ok(got == "Accepted" and rules.cmd_yes([code(two[0])], ctx) == "Accepted", "a code made while another is confirmed works", (got, two))
    import secrets
    ours, letters = secrets.choice, list("AAAAAAAABBBB")
    secrets.choice = lambda s: letters.pop(0)
    try:
        a, c = code(rules.propose("k", {}, "x")), code(rules.propose("k", {}, "y"))
    finally:
        secrets.choice = ours
    ok((a, c) == ("AAAA", "BBBB") and set(rules.pending_load()) == {a, c}, "a code that's taken isn't given out again", (a, c))
    with b.turn("codes"):
        r = run("kit-textback", "propose", "k", "{}", "Third", KIT_LOCK_WAIT="0")
    ok(r[0] == 1 and "kit yes" not in r[1] and "no code" in r[2], "a request that can't be kept gives out no code", r)


def week():
    """221: the week and the day, by text."""
    tb = textback()
    tb.base.DRY, events = True, []
    real = tb.base.run
    tb.base.run = lambda cmd, **k: (0, json.dumps(events), "") if cmd[0] == "kitcal" else (1, "", "")

    def say(what, *evs):
        events[:] = [dict(zip(("title", "start", "end"), e[:3]), **e[3]) for e in evs]
        return tb.handle(what, tb.context(tb.read_config())).replace("\n", " / ")
    try:
        events_error = "couldn't read"
        for what in ("kit week", "kit today"):
            events[:] = [{"error": "timed out"}]
            got = tb.handle(what, tb.context(tb.read_config()))
            ok(events_error in got, f"{what}: an error from the calendar isn't a free day", got)
        ok("nothing on the calendar" in say("kit week") and "Calendar: nothing" in say("kit today"), "an empty calendar still reads as one")
        s, e = "2026-12-21 10:00", "2026-12-21 10:30"
        for what in ("kit week", "kit today"):
            got = say(what, ("Visit", s, e, {"id": "1", "calendar": "Home", "location": "Hillcrest, 80 Main St"}), ("Visit", s, e, {"id": "2", "calendar": "Home", "location": "Riverside"}))
            ok("10:00 Visit (Hillcrest); 10:00 Visit (Riverside)" in got, f"{what}: two visits at one time in two places both show", got)
            got = say(what, ("Call", s, e, {"id": "1", "organizer": "Pat <p@example.com>"}), ("Call", s, e, {"id": "2", "organizer": "Sam <s@example.com>"}))
            ok("10:00 Call (Pat); 10:00 Call (Sam)" in got, f"{what}: so do two calls two people set", got)
            got = say(what, ("Board", s, e, {"id": "1", "calendar": "Work"}), ("board", s, e, {"id": "2", "calendar": "Home"}), ("Holiday", "2026-12-21 00:00", "2026-12-22 00:00", {"all_day": True, "calendar": "A", "id": "3"}),
                      ("holiday", "2026-12-21 00:00", "2026-12-22 00:00", {"all_day": True, "calendar": "B", "id": "4"}))
            ok(got.lower().count("board") == 1 and got.lower().count("holiday") == 1, f"{what}: one event on two calendars shows once", got)
        got = say("kit week", ("Retreat", "2026-12-19 00:00", "2026-12-23 00:00", {"all_day": True}), ("Watch", "2026-12-20 22:00", "2026-12-21 06:00", {}), ("Over", "2026-12-20 22:00", "2026-12-21 00:00", {}))
        ok("Mon 21: all day Retreat; until 06:00 Watch" in got and "Over" not in got, "what began before today is still on today", got)
        got = say("kit week", ("Good", s, e, {}), ("Odd", "soon", "", {}))
        ok("10:00 Good" in got and "1 event I couldn't read the time of" in got, "one that can't be read is counted", got)
        if hasattr(time, "tzset"):
            got = say("kit week", ("Late", "2026-12-22T02:00:00Z", "2026-12-22T03:00:00Z", {}))
            ok("Mon 21: 21:00 Late" in got, "a time in another zone is on this computer's day", got)
    finally:
        tb.base.run = real


def pointers():
    """224: a pointer, or a question back, isn't an answer."""
    import kit_unanswered as ku
    money, who = {"n": "1", "text": "What is the budget for the retreat?"}, {"n": "1", "text": "Who is the contact at the hotel?"}
    quote = "> 1. What is the budget for the retreat?\n"
    for ask, body, want in ((money, "1. See page 3.", "maybe"), (money, "The retreat budget is on page 3.", "maybe"), (money, quote + "What is the budget for the retreat?", "maybe"), (money, quote + "How many are coming?", "maybe"),
                            (money, quote + "See my last email.", "maybe"), (who, "1. See page 3.", "maybe"), (money, "1. See page 3: $4,000", "answered"), (money, "1. The budget is 4000, see p. 3.", "answered"),
                            (money, quote + "About 4k. How many are coming?", "answered"), (money, quote + "Same as last year", "answered"), (who, "1. Pat Lee, see page 3.", "answered"),
                            ({"n": "1", "text": "Which room is it?"}, "1. Room 3", "answered"), ({"n": "1", "text": "How many tables do we need?"}, "1. 4 tables", "answered")):
        got = ku._reply_to(ask, body)
        ok(got[0] == want, f"{body.splitlines()[-1]!r}: {want}", got)


try:
    todos()
    pointers()
    if os.name == "nt":
        print("skip the texts: kit-textback is macOS only")
    else:
        shown_numbers()
        once()
        week()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed")
sys.exit(1 if fails else 0)
