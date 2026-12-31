#!/usr/bin/env python3
"""1.10, the checks people rely on: a decision that isn't in force settles nothing, the worst peak decides a fallback, what a conversion keeps, a
fair trial of two versions, five small wrong answers, names in capitals, and the reviewers' rule. Invented data in throwaway Kits; no network.

Run: python3 tests/test_1110_checks.py"""
import csv
import datetime as dt
import io
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-checks-")).resolve()
for x in [x for x in os.environ if x.startswith("KIT_") or x == "XPC_SERVICE_NAME"]:
    del os.environ[x]
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(TMP / "main/kit"), KIT_TODAY="2026-12-28", KIT_NOW="2026-12-28T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return p


def kit(name):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n')
    put(k / "memory/context/library.md", f"- **Library root:** `{(TMP / name / 'lib').as_posix()}`\n")
    (TMP / name / "lib/artifacts").mkdir(parents=True)
    (k / ".install/state").mkdir(parents=True)
    return k


def run(k, name, *a, **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, env=dict(os.environ, KIT_DIR=str(k), **more), timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


K = kit("main")
LIB = TMP / "main/lib"
import kit_changed  # noqa: E402
import kit_discreet  # noqa: E402
import kit_filetypes  # noqa: E402
import kit_partsign  # noqa: E402
import kit_preview as kp  # noqa: E402
import kit_trialweek as kw  # noqa: E402
import kit_try  # noqa: E402

# ---------------------------------------------------------------- 214: only a decision in force settles a change
for s in ("accepted", "Approved", "Accepted 12-Dec-2026", "**Accepted** (12-Dec-2026)", "approved by the board, 12-Dec-2026", "Approved - Dec 2026", "decided on 1 May", "accepted and implemented", "in force", "Accepted."):
    ok(kit_changed.in_force(s), f"in force: {s}")
for s in ("", None, "not approved", "declined", "deferred", "pending", "under review", "on hold", "unapproved", "approved in principle", "accepted?", "approved for discussion", "approved pending funding", "accepted, superseded by ADR-0003",
          "approved by:", "final draft", "decided against", "approved by the board, subject to review", "no longer in force", "<proposed, accepted, or withdrawn>", "blessed"):
    ok(not kit_changed.in_force(s), f"not in force: {s!r}")
D = LIB / "artifacts/order-hub/drafts"
v1, v2 = put(D / "Order hub GDS v1.md", "# Recovery\n\nThe RTO is 4 hours.\n"), put(D / "Order hub GDS v2.md", "# Recovery\n\nThe RTO is 8 hours.\n")
for status, settled in (("accepted", True), ("not approved", False), ("", False), (None, False), ("deferred", False)):
    put(LIB / "decisions/ADR-0001-x.md", "# ADR-0001: Relax recovery\n\n| Field | Value |\n|---|---|\n" + ("" if status is None else f"| Status | {status} |\n") + "| Date decided | 12-Dec-2026 |\n| Project | order-hub |\n\n## Decision\n\nThe RTO moves from 4 hours to 8 hours.\n")
    rc, out, err = run(K, "kit-iadrift", "changed", v1, v2, "--json")
    row = json.loads(out)["changed"][0]
    ok(rc == (0 if settled else 1) and row["decision_found"] is settled and row["nearest"]["status"] == (status or ""), f"a decision marked {status!r} {'settles' if settled else 'does not settle'} it, and its status is its own", out + err)
ok("ADR-0001" in run(K, "kit-iadrift", "changed", v1, v2)[1], "and it's still shown as the nearest")
import kit_archdocs  # noqa: E402
for text, want in (("## Status\n\nAccepted\n", "Accepted"), ("## Status\n\n## Context\n", ""), ("**Status:** Approved\n", "Approved"), ("Status:\nDate: 1 May\n", ""), ("| Status |  |\n| Accepted by | the board |\n", "")):
    put(TMP / "adr/ADR-0001-x.md", "# ADR-0001: X\n\n" + text)
    ok(kit_archdocs.decisions(TMP / "adr")["ADR-0001"]["status"] == want, f"the status in {text!r}", kit_archdocs.decisions(TMP / "adr"))

# ---------------------------------------------------------------- 215: the worst peak decides, and a fallback of zero
PLAN = "# Load\n\n{}\n\n# DR\n\nThe standby is sized at 50% of peak load. It must serve a minimum of 75 requests per second.\n"


def judged(text):
    p = put(TMP / "plan.md", text)
    rc, out, err = run(K, "kit-recovery", "fallback", p, "--json")
    rows = json.loads(out)["rows"] if out.strip().startswith("{") else [{"verdict": "no answer", "why": err}]
    return rc, rows[0]["verdict"], rows[0]["why"]


A, B = "Peak load is 100 requests per second in 2026.", "Peak load is expected to be 200 requests per second in 2027."
for text in (A + " " + B, B + " " + A):
    rc, verdict, why = judged(PLAN.format(text))
    ok(rc == 1 and verdict == "depends" and "50 requests a second" in why and "100 requests a second" in why, "two peaks on either side of the line: it depends, both are shown, and it isn't a pass", (rc, verdict, why))
ok(judged(PLAN.format(A))[:2] == (1, "too small") and judged(PLAN.format(B))[:2] == (0, "big enough"), "one peak is judged as before")
ok(judged(PLAN.format(B + " Peak load was 160 requests per second."))[:2] == (0, "big enough"), "two peaks it's big enough for are a pass")
ok(judged(PLAN.format("Average load is 100 requests per second and peak load is 200 requests per second."))[:2] == (0, "big enough"), "an average in the same sentence isn't a peak")
for text, want in (("clears 0 orders an hour. It has to do 400 orders a day", "too small"), ("clears 0 orders an hour. It has to do 40 orders an hour", "too small"), ("clears 300 orders a day. It must do at least 0 orders an hour", "can't be told"),
                   ("clears 0 orders a day. It must do at least 0 orders an hour", "can't be told"), ("clears 25 orders an hour. It has to do 400 orders a day", "depends")):
    got = judged(f"# Fallback\n\nThe manual process {text}.\n")
    ok(got[:2] == (1, want), f"{text}: {want}", got)

# ---------------------------------------------------------------- 234: what a conversion really keeps
def lost(rows, sample, *more):
    with open(TMP / "m.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["Source field", "Target field", "Rule"]] + rows)
    s = put(TMP / ("s.csv" if isinstance(sample, str) else "s.json"), sample)
    rc, out, err = run(K, "kit-interface", "lost", TMP / "m.csv", s, "--json", *more)
    return rc, json.loads(out) if out.strip().startswith("{") else {}, err


ONE = [["order_id", "oid", "copy"]]
for sample in ("order_id,orderid\nA,B\n", "orderid,order_id\nB,A\n"):
    rc, got, err = lost(ONE, sample)
    ok(rc == 1 and len(got["fields"]) == 2 and got["records"][0]["rebuilt"] == "no" and got["records"][0]["why"][0]["field"] == "orderid", "two fields whose names differ by an underscore are two", (rc, got, err))
rc, got, err = lost([["Order ID", "oid", "copy"]], "order_id,orderid\nA,B\n")
ok(rc == 1 and "order_id, orderid" in err, "and a name that could be either is asked about", err)
ok(lost([["Order ID", "oid", "copy"]], "order_id\nA\n")[0] == 0, "a name written another way still finds its field")
rc, got, err = lost([["名前", "name", "copy"]], [{"名前": "A", "住所": "B"}])
ok(rc == 1 and len(got["fields"]) == 2 and got["records"][0]["why"][0]["field"] == "住所", "names with no a to z in them are told apart", (got, err))
rc, got, err = lost([["id", "oid", "copy"]], [42, None, {"id": "A"}])
ok(rc == 1 and [r["record"] for r in got["records"]] == [3] and [r["record"] for r in got["not_tried"]] == [1, 2] and "a number" in got["not_tried"][0]["why"], "entries that aren't records are said, and the rest keep their numbers", (rc, got, err))
rc, got, err = lost([["id", "oid", "copy"]], "id\nA\nB,C\n")
ok(rc == 1 and got["not_tried"][0]["record"] == 2, "so is a row longer than its headings", (got, err))
ok("more than one column named id" in lost([["id", "oid", "copy"]], "id,id\nA,B\n")[2], "two columns of one name are refused")
rc, got, err = lost([["code", "out", "copy"]], [{"code": x} for x in (12, "12", None, "", "z", 7)])
ok(rc == 1 and [r["rebuilt"] for r in got["records"]] == ["can't be told"] * 4 + ["yes"] * 2, "a number and its text, and null and blank, aren't called safe", (got, err))
rc, got, err = lost([["code", "out", "trim"]], [{"code": " a "}, {"code": "a"}])
ok(rc == 1 and [r["rebuilt"] for r in got["records"]] == ["no", "yes"] and got["come_out_the_same"] == [[1, 2]], "trimmed spaces are lost", (got, err))
rc, got, err = lost([["code", "out", "lower case"]], [{"code": "AB"}, {"code": "ab"}])
ok(rc == 1 and [r["rebuilt"] for r in got["records"]] == ["no", "yes"], "lower case loses the capitals", (got, err))
rc, got, err = lost(ONE, "order_id,order-id\nSECRET1,SECRET2\n", "--sensitive", "Order ID")
ok("SECRET" not in json.dumps(got) and got, "a sensitive name hides every field it could be", (got, err))

# ---------------------------------------------------------------- 235: five small wrong answers
import kit_author_layout as al  # noqa: E402
text, starts = al._joined(["He wrote again and", "again and again and again it went on"])
ok(al._found(text, starts, "again and again and again") == [1, 2], "a phrase that begins again inside itself, on the next page, is found twice", al._found(text, starts, "again and again and again"))
text, starts = al._joined(["again and again and again and again", "nothing here"])
ok(al._found(text, starts, "again and again and again") == [1], "and one run of it on one page is once", al._found(text, starts, "again and again and again"))
ok([round(x, 2) if isinstance(x, float) else x for x in al._size("4 in x 3 cm")] == [10.16, 3.0, "cm"] and al._size("4 x 3 in") == (4.0, 3.0, "in") and al._size("4 in x 3 in") == (4.0, 3.0, "in"), "each side of a picture in its own unit", al._size("4 in x 3 cm"))
pic = TMP / "pic.png"
pic.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 600, 450) + b"\x08\x02\0\0\0" + b"\0" * 4 + struct.pack(">I", 0) + b"IEND" + b"\0" * 4)
said, wrong = al._look({"file": str(pic), "size": "4 in x 3 cm", "dpi": 300})
ok("150 dpi at 4 in x 3 cm" in said and len(wrong) == 2, "so it's too small, and the wrong shape", (said, wrong))

live, box = TMP / "try/kit", TMP / "try/box"
for name in ("edited.md", "gone.md", "still.md"):
    put(live / name, "First draft\n")
was, there, _linked = kit_try.copy(live, box)
for name in ("edited.md", "gone.md", "still.md"):
    (box / name).unlink()
time.sleep(.02)
put(live / "edited.md", "A different and longer draft\n")
(live / "gone.md").unlink()
got = {r["path"]: (r["how"], r["moved"]) for r in kit_try.compare(live, box, was, there)}
ok(got == {"edited.md": ("gone", True), "gone.md": ("gone", True), "still.md": ("gone", False)}, "a deletion says when the record changed meanwhile", got)

head = "| Request | Team | Received | First review |\n|---|---|---|---|\n"
for table, number in ((head + "| Relocate Example Team | Ops | soon | |\n", "row 1"), ("| Request | Number | Team | Received | First review |\n|---|---|---|---|---|\n| Relocate Example Team | DMND0000012 | Ops | soon | |\n", "DMND0000012"),
                      (head + "| REQ-14 | Ops | soon | |\n", "REQ-14"), (head + "| [REQ-14](https://example.com/x) | Ops | soon | |\n", "REQ-14")):
    reg = put(TMP / "REGISTER.md", table)
    out = "".join(run(K, "kit-wsjf", "intake", "--register", reg, *more)[1] for more in ((), ("--json",)))
    ok("Relocate" not in out and out.count(number) == 2, f"a request is named by its number or its row ({number}), never its title", out)

rc, out, err = run(K, "kit-formats", "files", "--check", "--json")
try:
    got = json.loads(out)
except ValueError:
    got = {}
ok(got.get("problems") is not None and rc == (1 if got["problems"] else 0) and got["all_listed"] == (not got["problems"]), "--check --json gives JSON", (out, err))
was_problems, kit_filetypes.problems = kit_filetypes.problems, lambda _i: ["x.py names .zzz"]
hold, sys.stdout = sys.stdout, io.StringIO()
try:
    rc = kit_filetypes.cmd_files(["--check", "--json"])
    out = sys.stdout.getvalue()
finally:
    sys.stdout, kit_filetypes.problems = hold, was_problems
ok(rc == 1 and json.loads(out)["problems"] == ["x.py names .zzz"], "and a format that isn't listed is in it", out)
ok(run(K, "kit-formats", "files", "pdf", "--check")[0] != 0, "--check with a format is refused, not half done")

# ---------------------------------------------------------------- 237: names in capitals
for s in ("Ruth BAKER: communion", "LI WU: a visit", "RUTH BAKER", "RUTH DE LA CRUZ: a call", "Ruth O'NEIL: a call", "BAKER Ruth: a call", "Mrs. BAKER: a call", "Call LI WU", "Sister Ruth BAKER", "ER: visit Ruth WU", "Ruth Baker"):
    ok(kit_discreet.last_names(s), f"a last name: {s}")
put(K / "memory/context/who.json", json.dumps({"churches": {"ROL": {"name": "River of Life"}}, "places": {"Mercy": "Mercy Hospital"}}))
kit_discreet._own_short.cache_clear()
for s in ("NG: communion", "ROL: visit Ruth", "Ruth at ROL", "ER visit", "Ruth: ER visit", "Ruth ER visit", "Visit Ruth ICU", "Take Ruth to the ICU", "NG Elders", "Ruth TODAY", "CALL RUTH", "Ruth NEEDS a ride", "CPR Training", "Ruth DNR", "TAKE SAM THE BULLETIN", "Ruth II"):
    ok(not kit_discreet.last_names(s), f"not one: {s}", kit_discreet.last_names(s))

# ---------------------------------------------------------------- 233: a fair trial of two versions
put(K / "QUEUE.md", "# Queue\n")
put(K / "content/note.md", "a note\n")
big = K / "recording.m4a"
with open(big, "wb") as f:
    f.truncate(kp.MAX_FILE + 1)
most, kp.MAX_ALL = kp.MAX_ALL, kp.MAX_FILE // 2           # the recording alone is more than the whole
try:
    left = []
    kp.mirror(K, TMP / "mir", skipped=left)
finally:
    kp.MAX_ALL = most
ok((TMP / "mir/QUEUE.md").exists() and (TMP / "mir/content/note.md").exists() and not (TMP / "mir/recording.m4a").exists(), "a file too large to copy takes no room from the others")
ok([x[0] for x in left] == ["recording.m4a"] and "recording.m4a" in kp.left_out(left) and kp.left_out([]) == "", "and it's said", left)
left = []
ok("recording.m4a" not in kp.inputs(K, "read content/big.md", skipped=left) and not left, "nothing's said of a file no prompt names")
ok(kp.both_stopped("(it stopped: exit 1)", "(it didn't run: OSError)") and not kp.both_stopped("(it stopped: exit 1)", "three waiting") and not kp.both_stopped("", ""), "a desk that stopped on both sides is no match")

asked = []


def day(answers, date="2026-12-28"):
    """kw.day with made-up answers: ANSWERS[(side, mode)]."""
    asked.clear()
    real = kw.ask

    def ask(kit_, at, _seconds, mode, _day):
        asked.append((pathlib.Path(kit_), (pathlib.Path(kit_) / "STATUS.md").read_text(encoding="utf-8")))
        put(K / "STATUS.md", f"changed {len(asked)}\n")   # as a to-do ticked in that minute would
        return dict({"said": {}, "stopped": {}, "about": {"tools": "New tools"}, "not": {}}, **answers[at, mode])
    kw.ask = ask
    try:
        return kw.day(K, "now", {"version": "9.9"}, "new", 50, dt.date.fromisoformat(date))
    finally:
        kw.ask = real


def say(x):
    return {"said": {"tools": x}}


put(K / "STATUS.md", "Waiting\n")
got = day({("now", "morning"): say("a"), ("new", "morning"): say("a"), ("now", "weekly"): say("b"), ("new", "weekly"): say("c")})
ok(got["same"] == ["tools"] and got["differ"] == {"tools (weekly)": ["b", "c"]} and got["about"]["tools (weekly)"] == "New tools, in the weekly review", "Monday's weekly answer has its own line", got)
ok({s for _k, s in asked} == {"Waiting\n"} and all(k != K for k, _s in asked) and not asked[0][0].exists(), "every run is given the records as they were at the start, and that copy goes", asked)
ok("recording.m4a" in got["left_out"], "what was left out for its size is kept with the day", got["left_out"])
got = day({("now", "morning"): say("a"), ("new", "morning"): say("a"), ("now", "weekly"): say("b"), ("new", "weekly"): {"not": {"tools": "it took too long"}}})
ok(got["same"] == ["tools"] and got["not"] == {"tools (weekly)": "it took too long"}, "a weekly part that ran out of time isn't a match, and the morning's stands", got)
got = day({("now", "morning"): say("a"), ("new", "morning"): say("a"), ("now", "weekly"): say("b"), ("new", "weekly"): {"not": {"(all of it)": "no"}}})
ok(got["same"] == ["tools"] and list(got["not"]) == ["(the weekly part)"], "nor does a weekly run that said nothing undo the morning's", got)
got = day({("now", "morning"): {"stopped": {"tools": "exit 1"}}, ("new", "morning"): {"stopped": {"tools": "exit 1"}}}, "2026-12-29")
ok(got["same"] == [] and "both sides" in got["not"]["tools"], "the same failure on both sides is no match", got)
got = day({("now", "morning"): {"stopped": {"tools": "exit 1"}}, ("new", "morning"): say("a")}, "2026-12-29")
ok(got["differ"] == {"tools": ["(it stopped: exit 1)", "a"]}, "on one side it's a difference", got)
got = day({("now", "morning"): {"not": {"(all of it)": "no"}}, ("new", "morning"): say("a")}, "2026-12-29")
ok(got["not"] == {"(all of it)": "what's installed: no"}, "one side that said nothing at all is no comparison", got)

# a real section that's slow, and one that fails, in the held part
inst = TMP / "inst"
shutil.copytree(REPO / "shared", inst / "shared", symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "config"))
put(inst / "VERSION", "9.9.9\n")
with open(inst / "shared/kit_producers.py", "a", encoding="utf-8") as f:
    f.write("\nPRODUCERS = (P('slow', 'A slow desk', ['kit-slowly'], timeout=2), P('broken', 'A desk that stops', ['kit-broken']), P('fine', 'A desk that works', ['kit-fine']))\n")
for name, body in (("kit-slowly", "import time\nprint('late')\ntime.sleep(40)\n"), ("kit-broken", "raise SystemExit(3)\n"), ("kit-fine", "print('all well')\n"), ("kit-degraded", "print('a brief')\n")):
    put(inst / "shared/bin" / name, "#!/usr/bin/env python3\n" + body)
got = kw.ask(K, inst, 30, "morning", "2026-12-29")
ok(got["not"] == {"slow": "it took too long"} and got["stopped"] == {"broken": "exit 3"} and got["said"].get("fine") == "all well", "a slow section is stopped, and the ones after it still answer", got)

# the door: a program may stop what it started, and nothing else
other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
CHILD = put(TMP / "held/.install/shared/sleeper.py", "import time\ntime.sleep(60)\n")
HEAD = f"import os, signal, subprocess, sys\nsys.path.insert(0, {str(REPO / 'shared')!r})\nimport kit_door\n"
TAIL = f"""
p = subprocess.Popen([sys.executable, {str(CHILD)!r}])
def no(f):
    try:
        f()
        return False
    except kit_door.ReadOnly:
        return True
other = {other.pid}
forged = subprocess.Popen.__new__(subprocess.Popen)
forged.__dict__.update(p.__dict__, pid=other)
got = [no(lambda: os.kill(other, signal.SIGTERM)), no(lambda: os.kill(os.getppid(), signal.SIGTERM))]
if os.name != "nt":
    no(forged.kill)                                       # refused, or never sent: the other one is looked at below
forged.returncode = 0
if os.name != "nt":
    got += [no(lambda: os.kill(0, signal.SIGTERM)), no(lambda: os.kill(-1, signal.SIGTERM)), no(lambda: os.kill(-p.pid, signal.SIGTERM)), no(lambda: os.killpg(os.getpgid(other), signal.SIGTERM)), no(lambda: os.kill(1, signal.SIGTERM))]
got.append(not no(p.kill))
got.append(p.wait(20) != 0)
print(got)
"""
try:
    for label, shut, more in (("the read-only door", "kit_door.shut()", {"KIT_READ_ONLY": "1"}), ("kit-try's hold", f"kit_door.hold({str(TMP / 'held')!r}, {str(TMP / 'held-refused')!r})",
                                                                                                  {"KIT_TRY_ROOT": str(TMP / "held"), "PYTHONPATH": str(TMP / "held")})):
        r = subprocess.run([sys.executable, "-c", HEAD + shut + "\n" + TAIL], capture_output=True, encoding="utf-8", env=dict(os.environ, KIT_DIR=str(TMP / "held"), **more), timeout=60, stdin=subprocess.DEVNULL)
        ok(r.stdout.strip().startswith("[") and "False" not in r.stdout and other.poll() is None, f"{label}: its own child may be stopped, and no other program, group, or forged one", r.stdout + r.stderr[-600:])
    if os.name != "nt" and hasattr(os, "waitid"):         # a Mac's own Python has no waitid, and asks ps
        r = subprocess.run([sys.executable, "-c", HEAD + "del os.waitid\nkit_door.shut()\n" + TAIL], capture_output=True, encoding="utf-8", env=dict(os.environ, KIT_DIR=str(TMP / "held"), KIT_READ_ONLY="1"), timeout=60, stdin=subprocess.DEVNULL)
        ok(r.stdout.strip().startswith("[") and "False" not in r.stdout and other.poll() is None or not os.path.exists("/bin/ps"), "the same with no waitid", r.stdout + r.stderr[-600:])
finally:
    other.kill()
    other.wait()

# a week's trial of a setting: the records copied once
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
ld = importlib.machinery.SourceFileLoader("kit_preview_cmd", str(REPO / "shared/bin/kit-preview"))
cmd = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
ld.exec_module(cmd)
put(K / "STATUS.md", "Waiting\n")
real_mirror, real_ask, seen = kp.mirror, kp.ask_desks, []


def mirror(*a, **b):
    got = real_mirror(*a, **b)
    put(K / "STATUS.md", "Done\n")
    return got


def ask_desks(names, box, **_more):
    seen.append(((box / "STATUS.md").read_text(encoding="utf-8"), 'X_DAYS="3"' in (box / kp.CONFIG).read_text(encoding="utf-8")))
    return {n: "(it stopped: exit 1)" for n in names}


kp.mirror, kp.ask_desks = mirror, ask_desks
try:
    t = {"id": "V1", "changes": {"X_DAYS": "3"}, "desks": ["privacy"], "until": "2027-01-04"}
    t["left_out"] = cmd.compare(t)
finally:
    kp.mirror, kp.ask_desks = real_mirror, real_ask
ok(seen == [("Waiting\n", False), ("Waiting\n", True)], "a setting's trial reads one set of records, with the change in one copy only", seen)
ok("stopped on both sides on 1" in cmd.said(t) and "no difference on any" not in cmd.said(t) and "recording.m4a" in cmd.said(t), "a desk that failed on both sides isn't called no difference, and what was left out is said", cmd.said(t))

# ---------------------------------------------------------------- 177: a decision table for sign-off
ROW = {"section": "Risks", "version": "1", "why": "a date", "then": ["Risks (approved)", "Costs (returned)"]}
for found, want, words in (((("ARB", True, "approved"), ("CISO", True, "approved")), "approved", ""), ((("ARB", True, "approved"), ("CISO", True, "new")), "unresolved", "CISO hasn't ruled on it"),
                           ((("ARB", True, "approved"), ("CISO", True, "conflict")), "unresolved", "can't be told"), ((("ARB", True, "new"), ("CISO", True, "unfixed")), "discuss", "returned it for: a date; not a word"),
                           ((("ARB", True, "changed"),), "discuss", "as it was in v1"), ((("ARB", True, "fixed"),), "discuss", "look at it now"), ((("ARB", True, "approved"), ("PMO", False, "unfixed")), "discuss", "isn't on the Required line"),
                           ((("ARB", True, "approved"), ("PMO", False, "conflict")), "unresolved", "isn't on the Required line"), ((("ARB", True, "approved"), ("PMO", False, "new"), ("QA", False, "changed")), "approved", ""), ((), "unresolved", "")):
    verdict, why = kit_partsign.decide([(*f, ROW) for f in found])
    ok(verdict == want and words in "; ".join(why) and bool(why) == (want != "approved" and bool(found)), f"{[f[1:] for f in found]}: {want}", (verdict, why))
kinds = {"approved", "changed", "fixed", "unfixed", "conflict", "new"}
ok({k for k, need in kit_partsign.RULE if need} == kinds and kinds | {"gone"} == set(kit_partsign.stand([], [], "", "")), "every way a ruling can stand has a line in the table")

P = LIB / "artifacts/pay-hub"
one = put(P / "drafts/Pay hub GDS v1.md", "# Risks\n\nSame words.\n\n# Costs\n\nSame words.\n\n# Scope\n\nThe scope.\n\n# Plan\n\nThe plan.\n")
run(K, "kit-signoff", "part", "pay-hub", one.name, "--by", "ARB", "--approve", "Risks", "--approve", "Scope", "--return", "Costs", "--why", "a total", "--write")
two = put(P / "drafts/Pay hub GDS v2.md", "# Money\n\nSame words.\n\n# Scope\n\nThe scope.\n")
rc, out, err = run(K, "kit-signoff", "consent", "--by-section", "pay-hub", "--json")
got = json.loads(out) if out.strip().startswith("{") else {"documents": [{}]}
ok(got["documents"][0].get("consent") == ["Scope"] and [(x["section"], x["verdict"]) for x in got["documents"][0]["discuss"]] == [("Money", "unresolved")] and got["unresolved"] == 1, "the agenda says which are unresolved", out + err)
out = run(K, "kit-signoff", "consent", "--by-section", "pay-hub")[1]
ok("- Money: ARB ruled on these words under more than one heading" in out and "unresolved (1)" in out and out.count("Money") == 2, "and why", out)
rc, out, err = run(K, "kit-signoff", "part", "pay-hub", two.name)
ok(rc == 1 and "Every section is approved as it is" not in out, "a document with a section like that isn't approved as it is", (rc, out, err))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
