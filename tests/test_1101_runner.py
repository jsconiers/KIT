#!/usr/bin/env python3
"""Tests for 1.10.1's last shared decisions (shared/kit_runner.py first, lock, send, sent; item 329): each against the rules the runners keep for when
it can't be asked, so the two can't drift apart, and the Mac's and Windows's runners with and without it. Throwaway folders and stand-ins only.

  python3 tests/test_1101_runner.py
"""
import concurrent.futures as cf
import contextlib
import datetime as dt
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent.parent
SHARED = HERE / "shared"
sys.path.insert(0, str(SHARED))
for k in [k for k in os.environ if k.startswith("KIT_")]:
    os.environ.pop(k)
import kit_runner as kr  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print("ok  " if cond else "FAIL", name, "" if cond else str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1101-runner-")).resolve()


def put(p, text=""):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def conf(name, text=""):
    return kr.Conf(put(TMP / name, text))


# ---- the first steps
steps = lambda mode, text="", platform="mac": dict(kr.first(kr.Conf(put(TMP / "c", text), platform), mode, platform))["steps"]      # noqa: E731
ok(steps("morning") == "outlook calendar health audit connectors alerts dates renewals hooks sections", "first: the morning's, in order", steps("morning"))
ok(steps("weekly") == "outlook calendar health audit alerts dates renewals missing hooks sections", "first: the weekly review's", steps("weekly"))
ok(steps("morning", platform="windows") == steps("morning").replace("outlook ", ""), "first: Windows has the same but the Outlook check")
ok(steps("morning", 'OUTLOOK_CHECK="off"\nCALENDAR_CACHE="OFF"\nCONNECTOR_CHECK="off"\n') == "health audit alerts dates renewals hooks sections", "first: without what's switched off")
ok([steps(m) for m in ("eod", "worklist", "replay", "mine")] == [""] * 4, "first: no other run has any")

# ---- what goes out, and what the sender's answer means
go = lambda text, **kw: dict(kr.send("weekly", kw.get("code", 0), kw.get("late", False), 3000, "RUN_TIMEOUT_WEEKLY", "THE LOG", text))      # noqa: E731
ok([go(t)["do"] for t in ("Hello\n", "MARKET CLOSED\n", "NO TEXT", "", " \n", "no text")] == ["text", "none", "none", "notice", "notice", "text"], "send: a text, nothing, or a notice")
ok(go("NO TEXT")["done"] == "yes" and go("")["done"] == "no", "send: a quiet day is done, and a run that wrote nothing isn't")
ok(go("", late=True)["notice"] == "Kit's weekly run hit its 50-minute limit and stopped before writing anything. Raise RUN_TIMEOUT_WEEKLY in the config if it keeps happening. Log: THE LOG"
   and go("", code=7)["notice"] == "Kit's weekly run didn't finish (rc=7). Log: THE LOG", "send: the notice says why, and what to change", go("", late=True))
got = {c: (dict(kr.sent("open", c))["done"], dict(kr.sent("open", c))["keep"]) for c in (0, 1, 2, 3, 124)}
ok(got == {0: ("yes", "no"), 1: ("no", "yes"), 2: ("no", "yes"), 3: ("yes", "yes"), 124: ("no", "yes")}, "sent: only a whole delivery lets the text go, and one in part is never run again", got)
ok("briefs\\unsent-open.txt" in dict(kr.sent("open", 1, "windows"))["detail"], "sent: Windows's path for Windows")

# ---- the locks: the shared answer beside each runner's own rules, over the same made-up locks
NOW = int(time.time())
DAY = dt.date.today().isoformat()
MAC = (HERE / "platform/mac/morning/run.sh").read_text(encoding="utf-8")
WIN = (HERE / "platform/windows/morning/run.ps1").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
gone = subprocess.Popen([sys.executable, "-c", ""])
gone.wait()
going = subprocess.Popen(["sh", "-c", "exec -a 'zsh run.sh weekly' sleep 300"] if shutil.which("bash") is None else ["bash", "-c", "exec -a 'zsh run.sh weekly' sleep 300"])
other = subprocess.Popen(["sleep", "300"])
time.sleep(1.2)
LIVE = dict(pid=going.pid, started=NOW + 1)
CASES = {
    "nothing there": ("morning", {}, "take"),
    "the same kind, going": ("weekly", {".run.lock": dict(LIVE, mode="weekly", shares="brief calendar")}, "wait"),
    "one that shares the brief": ("morning", {".run.lock": dict(LIVE, mode="weekly", shares="brief calendar")}, "wait"),
    "one that shares nothing": ("journal", {".run.lock": dict(LIVE, mode="weekly", shares="brief calendar")}, "take"),
    "the first name free, another going that shares nothing": ("journal", {".run.lock.weekly": dict(LIVE, mode="weekly", shares="brief calendar")}, "take"),
    "one that says nothing of what it shares": ("journal", {".run.lock": dict(LIVE, mode="weekly")}, "wait"),
    "a run of your own, listed nowhere": ("mine", {".run.lock": dict(LIVE, mode="journal", shares="journal")}, "wait"),
    "one whose run died": ("morning", {".run.lock": dict(pid=gone.pid, started=NOW - 60, mode="weekly", shares="brief")}, "take"),
    "two that died": ("morning", {".run.lock": dict(pid=gone.pid, started=NOW - 60, mode="weekly", shares="brief"), ".run.lock.journal": dict(pid=gone.pid, started=NOW - 9, mode="journal", shares="journal")}, "take"),
    "one just being made": ("morning", {".run.lock": dict(started=NOW, mode="weekly", shares="brief")}, "wait"),
    "one that never got its number": ("morning", {".run.lock": dict(started=NOW - 500, mode="weekly", shares="brief")}, "take"),
    "one whose number is another program's now": ("morning", {".run.lock": dict(pid=other.pid, started=NOW - 5000, mode="weekly", shares="brief")}, "take"),
    "an old one whose run is plainly going": ("morning", {".run.lock": dict(pid=going.pid, started=NOW + 1, mode="weekly", shares="brief")}, "wait"),
    "done while it waited": ("morning", {}, "nothing"),
    "one of its kind only waiting to send": ("weekly", {}, "nothing"),
    "a replay, of a day that's done": ("replay", {}, "take"),
}


def folder(name):
    mode, locks, want = CASES[name]
    kit = TMP / re.sub(r"\W+", "-", name)
    logs = kit / ".install/logs"
    logs.mkdir(parents=True)
    put(kit / ".install/shared/morning/config", "")
    for n in ("run-shares",):
        shutil.copy(SHARED / "morning" / n, kit / ".install/shared/morning" / n)
    for n in ("kit_runs.py", "kit_runconfig.py", "kit_runner.py"):
        shutil.copy(SHARED / n, kit / ".install/shared" / n)
    for d, files in locks.items():
        for f, text in files.items():
            put(logs / d / f, f"{text}\n")
    if "done" in name:
        put(logs / f"{DAY}.done")
    if "waiting to send" in name:
        put(logs / f".sending-{mode}", f"{other.pid}\n")
    return kit


def shared(name):
    kit, mode = folder(name), CASES[name][0]
    return dict(kr.lock(kit, kr.Conf(kit / ".install/shared/morning/config"), mode, dt.datetime.now(), 10800, os.getpid())), kit


for name, (mode, locks, want) in CASES.items():
    a, kit = shared(name)
    ok(a["do"] == want, f"lock: {name}: {want}", a)
    ok(sorted(a["clear"].split()) == sorted(d for d in locks if "died" in name or "never got" in name or "another program" in name), f"lock: {name}: and clears only what ended", a)
    shutil.rmtree(kit)
a, kit = shared("one that shares nothing")
ok(a["lock"] == ".run.lock.journal" and a["shares"] == "journal", "lock: beside another, it takes a name of its own", a)
off = dict(kr.lock(kit, conf("off", 'RUN_TOGETHER="off"\n'), "journal", dt.datetime.now(), 10800, 1))
ok((off["do"], off["shares"]) == ("wait", "all"), "lock: RUN_TOGETHER off: it waits for any", off)
shutil.rmtree(kit)


def own_mac(name):
    """What run.sh's own rules do with the same locks: its functions, run by themselves."""
    kit, mode = folder(name), CASES[name][0]
    body = MAC[MAC.index('LOCKDIR="$LOGDIR/.run.lock"\n'):MAC.index('while [ -n "$LOCK_GUARD_OK" ]; do')]
    script = put(kit / "own.sh", f'KIT="{kit}"; LOGDIR="$KIT/.install/logs"; SHAREDIR="$KIT/.install/shared/morning"; MODE={mode}; KIT_RUN_ID=x; OWN_RULES=1; TEST=""\n'
                 'decide() { return 1; }; own_rules() { return 1; }\n' + body + 'guarded lock_take; echo "$? ${LOCKDIR:t}"\n')
    r = subprocess.run(["zsh", str(script)], capture_output=True, text=True, timeout=60)
    return r.stdout.split(), sorted(p.name for p in (kit / ".install/logs").glob(".run.lock*") if p.is_dir()), r.stderr


if os.name != "nt" and shutil.which("zsh") and shutil.which("perl"):
    asked = [n for n in CASES if CASES[n][2] != "nothing"]
    with cf.ThreadPoolExecutor(4) as ex:
        got = dict(zip(asked, ex.map(own_mac, asked)))
    for name in asked:
        (code, lock), left, err = got[name]
        a, kit = shared(name) if not (TMP / re.sub(r"\W+", "-", name)).exists() else (None, None)
        if a is None:
            shutil.rmtree(TMP / re.sub(r"\W+", "-", name))
            a, kit = shared(name)
        ok(code == ("0" if a["do"] == "take" else "1") and lock == a["lock"], f"the Mac's own rules agree: {name}", (code, lock, a, err))
        shutil.rmtree(kit)
for p in (going, other):
    p.kill()
    p.wait()

# ---- both runners, whole: with the shared part, without it, and with one that answers only what it did in 1.10.0
STAND = {
    "shared/deliver.py": "import os, pathlib, sys\na = sys.argv\nk = pathlib.Path(__file__).resolve().parents[2]\nt = a[a.index('--text') + 1]\n"
                         "open(k / 'sent', 'a').write(t.replace(chr(92), '/').split('/')[-1] + ': ' + open(t, encoding='utf-8-sig').read().strip() + '\\n')\nsys.exit(int(os.environ.get('FAKE_SENT', '0')))\n",
    "shared/bin/kit-cost": "import sys\nprint('ok 10%') if sys.argv[1] == 'check' else None\n",
    "shared/kit_permissions.py": "import sys\nt = 'allow\\tRead\\ndeny\\tWrite\\n'\no = [a[6:] for a in sys.argv if a.startswith('--out=')]\nopen(o[0], 'w').write(t) if o else print(t, end='')\n"}
for n in ("shared/doctor.py", "shared/bin/kit-audit", "shared/bin/kit-calcache", "shared/morning/connector_health.py", "shared/morning/run_alerts.py", "shared/bin/kit-dates", "shared/bin/kit-expiry",
          "shared/bin/kit-hooks", "shared/bin/kit-briefprep"):
    STAND[n] = (f"import pathlib, sys\nk = pathlib.Path(__file__).resolve().parents[{len(n.split('/'))}]\nopen(k / 'order', 'a').write('{n.split('/')[-1]} ' + ' '.join(sys.argv[1:2]) + '\\n')\nprint('x')\n")
STAND["shared/bin/kit-wrap"] = "import pathlib\nk = pathlib.Path(__file__).resolve().parents[3]\n(k / 'briefs/eod-text.txt').write_text('Evening', encoding='utf-8')\n"
CLAUDE = """#!/bin/bash
K="$HOME/Claude/Agents/kit"
[ -n "$FAKE_TEXT" ] && { echo "$FAKE_TEXT" > "$K/briefs/latest-text.txt"; echo "$FAKE_TEXT" > "$K/briefs/weekly-text.txt"; }
echo '{"type":"result","result":"done"}'
"""
OLD = ("import pathlib, runpy, sys\nif sys.argv[1] in ('first', 'lock', 'send', 'sent'):\n    sys.exit('kit_runner.py: error: argument decision: invalid choice')\n"
       "sys.argv[0] = str(pathlib.Path(__file__).with_name('kit_runner_now.py'))\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
LIES = ("import pathlib, runpy, sys\nA = {'first': ['steps\\tdelete everything'], 'lock': ['do\\ttake', 'lock\\t../../briefs', 'shares\\tall', 'clear\\t../../briefs'],\n"
        "     'send': ['do\\tnone', 'detail\\tbecause', 'done\\tyes'], 'sent': ['done\\tyes', 'keep\\tno']}\n"
        "if sys.argv[1] in A and sys.argv[1] in sys.argv[0:2]:\n    r = A[sys.argv[1]]\n    print('\\n'.join(['kit-runner 1 ' + sys.argv[1]] + r + ['end ' + str(len(r))]))\n    sys.exit(0)\n"
        "sys.argv[0] = str(pathlib.Path(__file__).with_name('kit_runner_now.py'))\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")


def run(which, part="now", mode="morning", text="Hello", sent="0"):
    home = TMP / f"run-{which}-{part}-{mode}-{text or 'none'}-{sent}".replace(" ", "")
    kit = home / "Claude/Agents/kit"
    inst = kit / ".install"
    for n, t in STAND.items():
        put(inst / n, t)
    for n in ("prompt.md", "prompt-weekly.md"):
        put(inst / "shared/morning" / n, "Hello\n")
    shutil.copy(SHARED / "morning/run-shares", inst / "shared/morning/run-shares")
    for n in ("kit_runconfig.py", "kit_runs.py", "kit_runner.py"):
        shutil.copy(SHARED / n, inst / "shared" / n)
    if part != "now":
        (inst / "shared/kit_runner.py").rename(inst / "shared/kit_runner_now.py")
        if part != "none":
            put(inst / "shared/kit_runner.py", OLD if part == "old" else LIES)
    put(inst / "shared/morning/config", 'CONNECTION_CHECK="off"\nDEGRADED_MODE="off"\nRETRY_DELAY="0"\nRUN_AWAKE="off"\n')
    put(kit / "briefs/keep.txt", "here\n")
    for n in ("dates.json", "expiry.json"):
        put(kit / n, "{}")
    put(home / ".local/bin/claude", CLAUDE).chmod(0o755)
    put(home / ".local/bin/security", "#!/bin/bash\nexit 1\n").chmod(0o755)
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "ANTHROPIC_", "CLAUDE"))}
    e.update(HOME=str(home), USERPROFILE=str(home), PATH=f"{home}/.local/bin{os.pathsep}{e['PATH']}", PYTHONDONTWRITEBYTECODE="1", FAKE_TEXT=text, FAKE_SENT=sent)
    script = HERE / ("platform/mac/morning/run.sh" if which == "mac" else "platform/windows/morning/run.ps1")
    subprocess.run(["zsh", str(script), mode] if which == "mac" else ["pwsh", "-NoProfile", "-File", str(script), mode], env=e, capture_output=True, text=True, errors="replace", timeout=150,
                   stdin=subprocess.DEVNULL)
    read = lambda p: p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []      # noqa: E731
    return {"order": [x.strip() for x in read(kit / "order")], "sent": [x.replace(str(home), "HOME") for x in read(kit / "sent")], "done": len(list((inst / "logs").glob("*.done"))), "kept": (kit / f"briefs/unsent-{mode}.txt").is_file(),
            "safe": (kit / "briefs/keep.txt").is_file(), "lock": [p.name for p in (inst / "logs").glob(".run.lock*") if p.is_dir()], "log": "\n".join(read(inst / f"logs/{DAY}.log"))}


HAVE = [w for w, need in (("mac", ("zsh", "perl", "python3")), ("windows", ("pwsh", "python"))) if os.name != "nt" and all(shutil.which(n) for n in need)]
if not HAVE:
    print("skip  the runners' own runs: they need zsh, or pwsh, on macOS or Linux")
plan = [(w, p, m, t, s) for w in HAVE for p, m, t, s in [("now", "morning", "Hello", "0"), ("old", "morning", "Hello", "0"), ("none", "morning", "Hello", "0"), ("lies", "morning", "Hello", "0"),
        ("now", "weekly", "Hello", "0"), ("old", "weekly", "Hello", "0"), ("now", "morning", "Hello", "3"), ("old", "morning", "Hello", "3"), ("lies", "morning", "Hello", "1"),
        ("now", "morning", "", "0"), ("old", "morning", "", "0"), ("now", "morning", "MARKET CLOSED", "0"), ("old", "morning", "MARKET CLOSED", "0"),
        *((p, "eod", "", c) for p in ("now", "old", "lies") for c in "013")]]
with cf.ThreadPoolExecutor(4) as ex:
    out = dict(zip(plan, ex.map(lambda a: run(*a), plan)))
SAME = ("order", "sent", "done", "kept", "safe", "lock")
for w in HAVE:
    x = out[w, "now", "morning", "Hello", "0"]
    want = ["kit-calcache save", "doctor.py --brief", "kit-audit --daily", "connector_health.py --timeout", "run_alerts.py --kit", "kit-dates brief", "kit-expiry brief", "kit-hooks run", "kit-briefprep sections"]
    ok(x["order"][:9] == want if w == "mac" else [y for y in x["order"] if y in want][:9] == want or x["order"][:7] == want[:7], f"{w}: the first steps run, each once, in that order", x["order"])
    ok((x["sent"], x["done"], x["kept"], x["lock"]) == (["latest-text.txt: Hello"], 1, False, []) and "goes by its own rules" not in x["log"], f"{w}: one brief, sent, and the day done", x)
    for a, b in [(("now", "morning", "Hello", "0"), p) for p in (("old", "morning", "Hello", "0"), ("none", "morning", "Hello", "0"), ("lies", "morning", "Hello", "0"))] + [
            (("now", "weekly", "Hello", "0"), ("old", "weekly", "Hello", "0")), (("now", "morning", "Hello", "3"), ("old", "morning", "Hello", "3")),
            (("now", "morning", "", "0"), ("old", "morning", "", "0")), (("now", "morning", "MARKET CLOSED", "0"), ("old", "morning", "MARKET CLOSED", "0"))]:
        one, two = out[(w, *a)], out[(w, *b)]
        ok(all(one[k] == two[k] for k in SAME) and two["log"].count("goes by its own rules") == 1, f"{w}: {b[1]}, {b[2] or 'no text'}, sender says {b[3]}: the same without it ({b[0]}), and said once", (one, two))
    x = out[w, "now", "morning", "Hello", "3"]
    ok((x["done"], x["kept"]) == (1, True), f"{w}: delivered in part: done, and what didn't go is kept", x)
    x = out[w, "now", "morning", "", "0"]
    ok(x["done"] == 0 and len(x["sent"]) == 1 and "didn't finish (rc=0)" in x["sent"][0], f"{w}: nothing written: one notice, and the day isn't done", x)
    x = out[w, "now", "morning", "MARKET CLOSED", "0"]
    ok(x["done"] == 1 and x["sent"] == [], f"{w}: a closed market sends nothing and is done", x)
    x = out[w, "lies", "morning", "Hello", "1"]
    went = w == "windows"                     # there, a text no channel would take is left as a file, which counts as gone
    ok(x["safe"] and (x["done"], x["kept"]) == (int(went), not went) and (not went or "file fallback" in x["log"]), f"{w}: an answer that can't be true removes nothing, and a text that didn't go is kept", x)
    for p, code in [(p, c) for p in ("now", "old", "lies") for c in "013"]:          # the evening wrap sends with no model, by the same rules
        x = out[w, p, "eod", "", code]
        want = (1, False) if code == "0" or code == "1" and went else (0, True) if code == "1" else (1, True)
        ok((x["done"], x["kept"]) == want and x["sent"] == ["eod-text.txt: Evening"] and "end eod rc=0" in x["log"] and "not found" not in x["log"],
           f"{w}: the evening wrap, sender says {code} ({p}): sent once, and done or kept as it should be", x)
with contextlib.suppress(OSError):
    shutil.rmtree(TMP)
print(f"{P} passed, {F} failed")
sys.exit(bool(F))
