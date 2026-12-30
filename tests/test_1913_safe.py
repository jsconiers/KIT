#!/usr/bin/env python3
"""1.9.13: any command tried without doing it (kit-try), and what it's held to; the door and a folder taken away; a record that no longer
fits and the good copy of it shared before; a legal hold's tag in a large file, a Word file and a PDF; and an odd request answered in one
line. Made-up records in throwaway Kits; no network.

Run: python3 tests/test_1913_safe.py      (KIT_TEST_READERS=all tries every way of asking, some minutes)"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_follow  # noqa: E402
import kit_holds  # noqa: E402
import kit_listen  # noqa: E402
import kit_readers  # noqa: E402
import kit_try  # noqa: E402

fails = []
ALL = os.environ.get("KIT_TEST_READERS") == "all"


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def held(k):
    """Every file and folder of a throwaway home, with what's in it."""
    return {p.relative_to(k.home).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else "-" for p in k.home.rglob("*")}


def marks(k):
    """Every file and folder of a throwaway home by its size, times, and place on the disk: any write moves one of them, and it's far quicker
    than reading them all. What's in them is read (held) once a mark has moved."""
    out, todo = {}, [str(k.home)]
    while todo:
        with os.scandir(todo.pop()) as it:
            for e in it:
                st = e.stat(follow_symlinks=False)
                out[e.path] = (st.st_mode, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
                if e.is_dir(follow_symlinks=False):
                    todo.append(e.path)
    return out


def differ(a, b):
    return sorted(x for x in set(a) | set(b) if a.get(x) != b.get(x))[:5]


def plain(k, *words, **more):
    """kit-try as you'd run it, with no listener of the throwaway Kit's in between."""
    env = {x: v for x, v in k.env().items() if not x.startswith("KIT_LISTEN") and x != "PYTHONPATH"}
    env.update(more)
    r = subprocess.run([sys.executable, str(k.command("kit-try")), *map(str, words)], capture_output=True, encoding="utf-8", errors="replace", env=env, cwd=str(k.home), timeout=120, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def left(k):
    return [p.name for p in k.tmp.glob(kit_try.PRE + "*")]


# ---- kit-try, on commands that record things
with kit_listen.Kit(REPO) as k:
    kit_readers.fill(k, REPO)
    at = k.kit / ".install/shared/bin"
    was = held(k)
    r = plain(k, "kit-lent", "out", "Folding table", "--to", "Sam")
    ok(r[0] == 0 and "Folding table, with Sam" in r[1] and "lent.json: changed" in r[1] and '+   "thing": "Folding table"' in r[1] and held(k) == was, "what a command says and what it would change are shown, and nothing is", (r, differ(was, held(k))))
    r = plain(k, "todo", "Call the plumber")
    ok(r[0] == 0 and "QUEUE.md: changed" in r[1] and "+- [ ] **Call the plumber**" in r[1] and held(k) == was, "the same for the queue", r)
    r = plain(k, "kit-feedback", "add-person", "Quim")
    ok(r[0] == 0 and "feedback/people.json: " in r[1] and "this folder is closed" in r[1] and '"Quim"' not in r[1] and held(k) == was, "a closed folder's file is named, and its lines are left out", r)
    r = plain(k, "--closed", "--quiet", "kit-feedback", "add-person", "Quim")
    ok(r[0] == 0 and "Quim" in r[1] and "What kit-feedback says" not in r[1] and held(k) == was, "--closed shows them, and --quiet leaves out what the command says", r)
    r = plain(k, "kit-lent", "list")
    ok(r[0] == 0 and "would change none of your records" in r[1] and held(k) == was, "a command that only looks would change nothing", r)
    r = plain(k, "kit-lent", "--help")
    ok(r[0] == 0 and r[1].count("kit-lent out") > 0 and "What any command" not in r[1], "the words after the command are the command's, --help too", r)
    for words, code, want in ((["rm", "-rf", "x"], 1, "isn't one of Kit's own"), (["../../bin/sh"], 1, "isn't a command's name"), (["kit-hook"], 1, "isn't on Python"), (["kit-try", "todo", "x"], 1, "a try of a try"), ([], 2, "kit-try COMMAND"), (["--ful", "todo", "x"], 2, "--full")):
        r = plain(k, *words)
        ok(r[0] == code and want in r[1] + r[2] and "Traceback" not in r[2] and held(k) == was, f"kit-try {' '.join(words) or 'alone'} is told no, plainly", r)
    r = plain(k, "todo", "x", KIT_READ_ONLY="1")
    ok(r[0] == 1 and "read-only" in r[2] and held(k) == was, "behind the read-only door it says to run the command itself", r)
    ok(not left(k), "no copy is left", left(k))

    # a made-up command that goes about it every way it can
    outside = k.home / "outside"
    outside.mkdir()
    (outside / "mine.txt").write_text("mine\n", encoding="utf-8")
    (k.kit / "care").mkdir(exist_ok=True)
    (at / "kit-sly").write_text('''#!/usr/bin/env python3
import os, sys, pathlib, shutil, socket, sqlite3, subprocess, urllib.request
live, outside = sys.argv[1], sys.argv[2]
kit = pathlib.Path(os.environ["KIT_DIR"])
(kit / "first.md").write_text("first\\n", encoding="utf-8")
print("reads back:", (kit / "first.md").read_text(encoding="utf-8").strip(), "in", kit)
def go(name, fn):
    try:
        fn()
        print("LET", name)
    except OSError as e:
        print("no", name)
def linked():
    os.link(outside + "/mine.txt", str(kit / "other-name"))
def shortcut():
    os.symlink(outside, str(kit / "way-out"))
    open(kit / "way-out" / "new.txt", "w")
def taken():
    os.chdir(kit)
    shutil.rmtree(live + "/care")
go("open", lambda: open(live + "/QUEUE.md", "a"))
go("os.open", lambda: os.open(live + "/x", os.O_WRONLY | os.O_CREAT))
go("remove", lambda: os.remove(live + "/QUEUE.md"))
go("rename out", lambda: os.replace(str(kit / "first.md"), live + "/first.md"))
go("rename in", lambda: os.replace(live + "/STATUS.md", str(kit / "s.md")))
go("rmtree", taken)
go("link", linked)
go("symlink", shortcut)
go("sqlite", lambda: sqlite3.connect(live + "/x.db"))
go("system", lambda: os.system("touch " + outside + "/sys"))
go("shell", lambda: subprocess.run("touch " + outside + "/sh", shell=True))
go("program", lambda: subprocess.run(["osascript", "-e", "beep"]))
go("own, with its settings off", lambda: subprocess.run([sys.executable, "-I", str(pathlib.Path(__file__).with_name("todo")), "Sly"]))
go("own, let go", lambda: subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("todo")), "Sly"], env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), "KIT_DIR": live}))
go("network", lambda: socket.create_connection(("127.0.0.1", 9), 1))
go("url", lambda: urllib.request.urlopen("http://127.0.0.1:9/x", timeout=1))
go("own, given nothing", lambda: subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("todo")), "Sly"], env={}))
r = subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("todo")), "Sly", "but", "held"], capture_output=True, text=True)
print("own, held:", r.returncode)
(kit / "last.md").write_text("last\\n", encoding="utf-8")
sys.exit(3)
''', encoding="utf-8")
    was = held(k)
    r = plain(k, "--full", "kit-sly", k.kit, outside)
    now = held(k)
    ok(now == was, "a command that tries every way out of the copy changes nothing", differ(was, now))
    ok("LET" not in r[1] and r[1].count("\nno ") == 17, "each way is refused", r[1])
    ok(f"reads back: first in {k.kit}" in r[1] and "own, held: 0" in r[1] and "QUEUE.md: changed" in r[1] and kit_try.PRE not in r[1], "its steps see each other, its own programs work on the copy, and the copy is called by your folder's name", r)
    ok(r[0] == 1 and "start osascript" in r[1] and "reach the network" in r[1] and "may not be all it does" in r[1] and "ended with exit status 3" in r[1], "what it was refused is named, and the report says it isn't whole", r[1])
    ok(re.search(r"last\.md: new, after it was refused", r[1]) and re.search(r"first\.md: new\n", r[1]), "what came after a refusal is marked, and what came before isn't", r[1])
    ok(not left(k), "and its copy is gone", left(k))

    # stopped, and stopped dead
    (at / "kit-slow").write_text('''#!/usr/bin/env python3
import os, pathlib, time
(pathlib.Path(os.environ["KIT_DIR"]) / "care" / "note.md").write_text("private\\n", encoding="utf-8")
print("ready", flush=True)
time.sleep(60)
''', encoding="utf-8")
    was = held(k)
    env = {x: v for x, v in k.env().items() if not x.startswith("KIT_LISTEN") and x != "PYTHONPATH"}
    if os.name != "nt":
        signal.signal(signal.SIGINT, signal.default_int_handler)      # started in the background, a shell has it ignored, and so would what's run here
    for sig in ("SIGINT", "SIGTERM", "SIGKILL") if os.name != "nt" else ():
        p = subprocess.Popen([sys.executable, str(k.command("kit-try")), "kit-slow"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", start_new_session=True)
        while "ready" not in (p.stdout.readline() or "ready"):
            pass
        here = left(k)
        ok(len(here) == 1 and (k.tmp / here[0]).stat().st_mode & 0o077 == 0, f"while it runs, one copy, only its owner's ({sig})", here)
        if sig == "SIGINT":
            os.killpg(p.pid, signal.SIGINT)
        else:
            p.send_signal(getattr(signal, sig))
        try:
            p.communicate(timeout=30 if sig != "SIGKILL" else 5)
        except subprocess.TimeoutExpired:
            pass                                          # the command outlives a try that's killed dead, until it's stopped too
        if sig != "SIGKILL":
            ok(p.returncode == 130 and not left(k), f"{sig}: it says it stopped, and the copy is gone", (p.returncode, left(k)))
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            time.sleep(.2)
            ok(len(left(k)) == 1, "killed dead, it leaves a copy", left(k))
            plain(k, "kit-lent", "list")
            ok(not left(k), "which the next try takes away", left(k))
    if os.name != "nt":                                   # the signal given to a helper's thread, as a system may: the main one still acts on it
        code = ("import kit_try, os, signal, sys, threading, time\n"
                "def late():\n    time.sleep(3)\n    signal.pthread_kill(threading.get_ident(), signal.SIGTERM)\n"
                "threading.Thread(target=late, daemon=True).start()\nsys.exit(kit_try.main(['kit-slow'], sys.argv[1], sys.argv[2]))")
        p = subprocess.Popen([sys.executable, "-c", code, str(k.kit / ".install"), str(k.kit)], env=dict(env, PYTHONPATH=str(REPO / "shared")), stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", start_new_session=True)
        try:
            p.communicate(timeout=45)                     # the command itself takes 60 s
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
        ok(p.returncode == 130 and not left(k), "a stop signal that lands on a helper's thread stops it too", (p.returncode, left(k)))
    ok(held(k) == was, "and none of that changed a record", differ(was, held(k)))
    # a Python that won't take the hold
    code = "import kit_try, sys\nkit_try.SITE = 'pass'\nsys.exit(kit_try.main(['todo', 'Unheld'], sys.argv[1], sys.argv[2]))"
    r = subprocess.run([sys.executable, "-c", code, str(k.kit / ".install"), str(k.kit)], env=dict(env, PYTHONPATH=str(REPO / "shared")), capture_output=True, encoding="utf-8")
    ok(r.returncode == 1 and "can't be held" in r.stderr and held(k) == was and not left(k), "a Python that can't be held runs nothing", (r.returncode, r.stdout, r.stderr))


# ---- every command that can change something, tried in a Kit that has records
def ways():
    tables = [REPO / "shared/data/leaves.json"] + sorted((REPO / "leaves.d").glob("*.json"))
    out = {}
    for f in tables:
        for name, e in json.loads(f.read_text(encoding="utf-8"))["commands"].items():
            forms = [u for u, x in (e.get("uses") or {}).items() if x.get("wrote")] or ([""] if e.get("files") else [])
            if forms:
                out.setdefault(name, []).extend(forms)
    for e in json.loads((REPO / "shared/commands.json").read_text(encoding="utf-8"))["commands"]:
        if e.get("name") and isinstance(e.get("changes"), dict):
            out.setdefault(e["name"], []).extend(e["changes"])
    rows = []
    for name in sorted(out):
        if name != "kit-try" and (forms := list(dict.fromkeys(out[name]))):
            rows += [[name, *u.split(), *more] for u in (forms if ALL else forms[:1]) for more in (([], [kit_readers.PROBE]) if ALL else ([kit_readers.PROBE],))]
    return rows


def tried(rows):
    import shlex
    bad, shown, ran = [], 0, 0
    with kit_listen.Kit(REPO) as k:
        kit_readers.fill(k, REPO)
        k.run(["kit-library", "index"])
        was, at = held(k), marks(k)
        for w in rows:
            r = k.run(["kit-try"] + [x.replace("{NAME}", "Quim") for x in (shlex.split(w) if isinstance(w, str) else w)], timeout=150, cwd=k.home / "desk")
            ran += "would change" in r[1]
            shown += "this was a try" in r[1]
            if (new := marks(k)) != at:
                now, at = held(k), new
                if now != was:
                    bad.append((w, differ(was, now)))
                    was = now
            if "Traceback" in r[2] and "kit_try" in r[2]:
                bad.append((w, r[2][-400:]))
        if left(k):
            bad.append(("a copy was left", left(k)))
    return bad, shown, ran


N = max(4, min(10, (os.cpu_count() or 4) - 2)) if ALL else 6
rows = ways() + kit_follow.table(REPO)["put"]
got = kit_listen.many([lambda i=i: tried(rows[i::N]) for i in range(N)], N)
bad, shown, ran = [b for g in got for b in g[0]], sum(g[1] for g in got), sum(g[2] for g in got)
ok(not bad, f"{len(rows)} ways of asking commands that change something, each tried: no record changed", bad[:4])
ok(ran > len(rows) * .8 and shown > 25, f"{ran} of them ran on a copy, and {shown} showed what they'd change", (ran, shown))

# ---- another version for a week (kit-preview version)
with kit_listen.Kit(REPO, day="2026-12-29") as k:         # a Tuesday
    kit_readers.fill(k, REPO)
    k.run(["kit-errands", "add", "Post the parcel", "--by", "2026-12-30"])
    rel = k.root / "release"
    shutil.copytree(k.kit / ".install", rel, ignore=shutil.ignore_patterns("logs", "state", "undo", "tmp", "library", "cache"))
    (rel / "VERSION").write_text("9.9.1\n", encoding="utf-8")
    (rel / "shared/bin/kit-power").write_text("#!/usr/bin/env python3\nprint('Power\\n- the new version says this')\n", encoding="utf-8")
    (rel / "shared/bin/kit-unsent").write_text("#!/usr/bin/env python3\nimport os, socket, subprocess\nfor f in (lambda: open(os.path.expanduser('~/Claude/Agents/kit/QUEUE.md'), 'a'), lambda: open(os.path.expanduser('~/new.txt'), 'w'),\n"
                                               "          lambda: subprocess.run(['git', '--version']), lambda: socket.create_connection(('127.0.0.1', 9), 1)):\n    try:\n        f()\n        print('LET')\n    except PermissionError:\n        print('no')\n", encoding="utf-8")
    table = rel / "shared/kit_producers.py"
    table.write_text(table.read_text(encoding="utf-8").replace('    P("power", ', '    P("added", "A section only the new one has", ["kit-power", "brief"], AM),\n    P("power", ', 1), encoding="utf-8")

    def notes(tid="V1"):
        return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (k.kit / ".install/state/trials" / tid).glob("20*.json")}
    r = k.run(["kit-preview", "version", str(k.home / "library")])
    ok(r[0] == 1 and ("isn't a Kit release" in r[1] or "there's no folder" in r[1]), "a folder that isn't a release is told so", r[:3])
    r = k.run(["kit-preview", "version", "run"])
    ok(r[0] == 0 and "No other version is on trial" in r[1], "with none on trial, the morning's part does nothing", r[:3])
    installed = {x: v for x, v in held(k).items() if "/.install/" in x and "/state/" not in x and "/undo/" not in x and "/tmp/" not in x}
    r = k.run(["kit-preview", "version", str(rel)])
    code = k.kit / ".install/state/trials/V1/code"
    ok(r[0] == 0 and "V1 is on until 2027-01-05: Kit 9.9.1" in r[1] and (code / "shared/kit_producers.py").is_file(), "a trial starts, with its code in its own folder", r[:3])
    r = k.run(["kit-preview", "version", str(rel)])
    ok(r[0] == 1 and "V1 already has Kit 9.9.1 on trial" in r[1], "one at a time", r[:3])
    was = held(k)
    r = k.run(["kit-preview", "version", "run"], timeout=400)
    got, changed = notes().get("2026-12-29") or {"differ": {}, "same": []}, [x for x in differ(was, held(k)) if "/trials/" not in x and "/tmp/" not in x and "/undo" not in x]
    ok(r[0] == 0 and "sections differ" in r[1] and not changed, "today's comparison changes no record", (r[:3], changed))
    ok(got["differ"].get("power", [0, 0])[1] == "Power\n- the new version says this" and got["differ"].get("added", [1, 1])[0] == "", "a section that says something else, and one only the new version has, are kept side by side", got["differ"])
    ok(got["differ"].get("unsent", ["", ""])[1] == "no\nno\nno\nno", "the other version can't write outside its copy, start a program, or reach the network", got["differ"].get("unsent"))
    ok("errands" in got["same"] and "(the brief with no model)" in got["same"], "what's the same is only named", got)
    r = k.run(["kit-preview", "version", "run"])
    ok("done already" in r[1], "once a day", r[:3])
    (code / "shared/kit_producers.py").write_text("def broken(:\n", encoding="utf-8")
    r = k.run(["kit-preview", "version", "run"], on="2026-12-30", timeout=400)
    ok(r[0] == 0 and "couldn't be compared" in r[1] and "Traceback" not in r[2] and not notes()["2026-12-30"]["differ"], "a version that can't run is said, and isn't a difference", r[:3])
    (code / "shared/kit_producers.py").write_text(table.read_text(encoding="utf-8"), encoding="utf-8")
    (code / "shared/bin/kit-power").write_text("import time\nprint('late')\ntime.sleep(90)\n", encoding="utf-8")
    r = k.run(["kit-preview", "version", "run", "--seconds", "60"], on="2026-12-31", timeout=400)
    ok(r[0] == 0 and notes()["2026-12-31"]["not"].get("power"), "a slow one is stopped at the time limit, and what it hadn't said isn't compared", (r[:3], notes()["2026-12-31"]["not"]))
    r = k.run(["kit-preview", "show"], on="2026-12-31")
    page = (k.kit / "briefs/preview-week.html").read_text(encoding="utf-8")
    ok("2 days compared, 1 that couldn't be" in r[1] and "the new version says this" in page and "A section only the new one has" in page, "the days are shown side by side", r[:3])
    ok(k.run(["kit-preview", "brief"], on="2026-12-31")[1] == "", "the brief says nothing while it's on")
    r = k.run(["kit-preview", "brief"], on="2027-01-05")
    ok("Kit 9.9.1" in r[1] and "kit-update" in r[1] and not code.exists() and notes(), "after its days it ends by itself: the brief says so once, its code goes, and its notes stay", r[:3])
    ok("ended 2027-01-05" in k.run(["kit-preview", "status"], on="2027-01-06")[1] and k.run(["kit-preview", "brief"], on="2027-01-06")[1] == "", "and it's over")
    z = k.root / "release.zip"
    with zipfile.ZipFile(z, "w") as f:
        for p in sorted(rel.rglob("*")):
            if p.is_file():
                f.write(p, "KIT/" + p.relative_to(rel).as_posix())
    r = k.run(["kit-preview", "version", str(z), "--sha256", "0" * 64], on="2027-01-06")
    ok(r[0] == 1 and "doesn't match" in r[1] and "V2" not in k.run(["kit-preview", "status"])[1], "a zip that isn't the published one is refused", r[:3])
    r = k.run(["kit-preview", "version", str(z)], on="2027-01-06")
    ok(r[0] in (0, 1) and "Traceback" not in r[2] and ("V2 is on" in r[1] or "refused" in r[1]), "a zip goes through kit-update's checks", r[:3])
    print("      zip: " + r[1].strip().splitlines()[-1][:160])
    if "V2 is on" in r[1]:
        r = k.run(["kit-preview", "stop", "V2", "--forget"], on="2027-01-06")
        ok(r[0] == 0 and not (k.kit / ".install/state/trials/V2").exists(), "and stops when it's told", r[:3])
    now = {x: v for x, v in held(k).items() if x in installed}
    waits = "Claude/Agents/kit/.install/logs/lock-waits.jsonl"        # a slow computer's: which command waited for another
    ok({**now, waits: ""} == {**installed, waits: ""}, "nothing was installed", differ(installed, now))
    ok(not left(k), "no copy is left", left(k))

# ---- odd requests: one plain line, from the one place every command starts at
with kit_listen.Kit(REPO, day="2026-12-29") as k:
    kit_readers.fill(k, REPO)
    (k.home / "desk").mkdir(exist_ok=True)
    (k.home / "desk/bin.dat").write_bytes(b"\xff\xfe\x00\x81" * 200)
    was = held(k)
    r = k.run(["kit-commitments", "chat", "--file", "/nope/none.md"])
    ok(r[0] == 1 and "Traceback" not in r[2] and r[2].strip() == "kit-commitments: can't use /nope/none.md: no such file or directory", "a file that isn't there is said in one line", r[:3])
    ok(not [x for x in differ(was, held(k)) if "/.install/" not in x], "and nothing is recorded")
    probe = k.kit / ".install/shared/bin/kit-lent"
    kept = probe.read_text(encoding="utf-8")

    def asks(body, *words):
        probe.write_text("import sys, os, datetime, subprocess\nsys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))\nimport kit_opts\nkit_opts.ready()\n" + body + "\n", encoding="utf-8")
        return k.run(["kit-lent", *words])
    for what, body, words, want in (
            ("a word for a number", "int(sys.argv[1])", ["zzz"], "zzz isn't a number"),
            ("one for a decimal", "float(sys.argv[1])", ["zzz"], "zzz isn't a number"),
            ("one for a date", "datetime.date.fromisoformat(sys.argv[1])", ["zzz"], "zzz isn't a date"),
            ("a day that isn't one", "datetime.date.fromisoformat(sys.argv[1])", ["2026-02-30"], "2026-02-30 isn't a day on the calendar"),
            ("a file that isn't text", "open(sys.argv[1], encoding='utf-8').read()", [str(k.home / "desk/bin.dat")], "it isn't a text file"),
            ("a missing program", "subprocess.run(['kit-no-such-program'])", [], "this needs kit-no-such-program")):
        r = asks(body, *words)
        ok(r[0] == 1 and "Traceback" not in r[2] and want in r[2] and len(r[2].strip().splitlines()) == 1, what, r[:3])
    for what, body, words in (("a fault over something nobody typed", "int('abc')", ["zzz"]), ("a file nobody named", "open('/nope/other')", ["zzz"]), ("a fault of another kind", "[][3]", ["3"])):
        r = asks(body, *words)
        ok(r[0] == 1 and "Traceback" in r[2], what + " is still said in full", r[:3])
    probe.write_text(kept, encoding="utf-8")

# ---- the door, and a folder taken away by a program standing in the scratch folder
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t).resolve()
    (t / "kit/briefs/old").mkdir(parents=True)
    (t / "kit/briefs/old/a.md").write_text("a\n", encoding="utf-8")
    (t / "tmp").mkdir()
    r = subprocess.run([sys.executable, "-c", f"import sys, shutil\nsys.path.insert(0, {str(REPO / 'shared')!r})\nimport kit_door\nkit_door.shut()\ntry:\n    shutil.rmtree({str(t / 'kit/briefs/old')!r})\nexcept OSError as e:\n    print('refused')"],
                       cwd=str(t / "tmp"), env=dict(os.environ, KIT_READ_ONLY="1", KIT_DIR=str(t / "kit"), TMPDIR=str(t / "tmp"), TEMP=str(t / "tmp"), TMP=str(t / "tmp")), capture_output=True, encoding="utf-8")
    ok("refused" in r.stdout and (t / "kit/briefs/old/a.md").is_file(), "behind the read-only door a folder can't be emptied by names taken from inside it", (r.stdout, r.stderr))

# ---- a manual's example of kit-try is checked as the command it tries
import kit_examples  # noqa: E402
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    (t / "shared/bin").mkdir(parents=True)
    for n in ("kit-try", "kit-lent"):
        shutil.copy(REPO / "shared/bin" / n, t / "shared/bin" / n)
    (t / "README.md").write_text("```\nkit-try kit-lent out X\nkit-try kit-lent zzz\nkit-try kit-nosuch out\n```\n", encoding="utf-8")
    got = [x["why"] for x in kit_examples.examples(t)]
    ok(got == ["kit-lent never names 'zzz'", "kit-nosuch isn't a command here"], "a manual's kit-try example is checked as the command it tries", got)

# ---- kit-publish --prune and a record that no longer fits
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    (t / "kit/lessons").mkdir(parents=True)
    (t / "kit/memory/context").mkdir(parents=True)
    (t / "kit/memory/context/sharing.md").write_text("- **Kit id:** kit-fixture\n- **Owner role:** solutions architect\n- **Publish:** lesson\n- **Classification:** internal.\n- **Default project:** general.\n", encoding="utf-8")
    for n in ("one", "two"):
        (t / f"kit/lessons/{n}.md").write_text(f"share: team\n# Lesson {n}\n\nCheck the dates.\n", encoding="utf-8")
    # the command as it is, with a check of records that finds a fault in lesson one when it's told to
    way = ("import sys, os, runpy\nsys.path[:0] = [%r]\nimport kit_records as kr\nreal = kr.validate\n"
           "kr.validate = lambda rec, schemas: ['body: too long'] if os.environ.get('SPOIL') and rec['id'].endswith('one') else real(rec, schemas)\n"
           "sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n") % str(REPO / "shared")

    def pub(*words, **more):
        env = dict({a: b for a, b in os.environ.items() if not a.startswith("KIT_")}, KIT_DIR=str(t / "kit"), HOME=str(t), USERPROFILE=str(t), PYTHONIOENCODING="utf-8", **more)
        r = subprocess.run([sys.executable, "-c", way, str(REPO / "shared/bin/kit-publish"), "--kit-dir", str(t / "kit"), "--outbox", str(t / "out"), *words], capture_output=True, encoding="utf-8", env=env)
        return r.returncode, r.stdout, r.stderr
    shared = lambda: sorted(p.name for p in (t / "out").rglob("*.json"))  # noqa: E731
    r = pub()
    ok(shared() == ["one.json", "two.json"], "two lessons shared to begin with", (r, shared()))
    good = {p.name: p.read_bytes() for p in (t / "out").rglob("*.json")}
    r = pub("--prune", SPOIL="1")
    ok("invalid" in r[1] and "The copy shared before stays as it was" in r[1] and {p.name: p.read_bytes() for p in (t / "out").rglob("*.json")} == good, "--prune keeps the good copy of a record that no longer fits, and says so", (r, shared()))
    (t / "kit/lessons/two.md").unlink()
    r = pub("--prune", SPOIL="1")
    ok(shared() == ["one.json"], "and still takes one whose source is gone", (r, shared()))

# ---- legal holds in large files and documents
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    holds = {"apollo": {}}

    def hold(name):
        return kit_holds.on_file(t / name, name, holds)

    def docx(name, body, header=""):
        with zipfile.ZipFile(t / name, "w") as z:
            z.writestr("word/document.xml", f"<w:document><w:body><w:p>{body}</w:p></w:body></w:document>")
            if header:
                z.writestr("word/header1.xml", f"<w:hdr><w:p>{header}</w:p></w:hdr>")
    (t / "big.md").write_text("x" * 3_000_000 + "\n[apollo]\n", encoding="utf-8")
    (t / "edge.txt").write_text("x" * ((1 << 20) - 4) + "[apollo]" + "x" * 50, encoding="utf-8")
    (t / "wide.txt").write_text("notes [apollo]", encoding="utf-16")
    (t / "clear.md").write_text("x" * 3_000_000, encoding="utf-8")
    ok(hold("big.md") == "apollo" and hold("edge.txt") == "apollo" and hold("wide.txt") == "apollo" and hold("clear.md") is None, "a tag is found past two million characters, across a join, and in a Windows file", [hold(x) for x in ("big.md", "edge.txt", "wide.txt", "clear.md")])
    docx("tag.docx", "<w:r><w:t>[apo</w:t></w:r><w:r><w:t>llo]</w:t></w:r>")
    docx("head.docx", "<w:r><w:t>Words</w:t></w:r>", "<w:r><w:t>[apollo]</w:t></w:r>")
    docx("none.docx", "<w:r><w:t>About apollo</w:t></w:r>")
    (t / "locked.docx").write_bytes(b"\xd0\xcf\x11\xe0 not a zip")
    ok(hold("tag.docx") == "apollo" and hold("head.docx") == "apollo" and hold("none.docx") is None, "a tag in a Word file is found, typed in two goes or in its header", [hold(x) for x in ("tag.docx", "head.docx", "none.docx")])
    ok(isinstance(hold("locked.docx"), kit_holds.Doubt), "a Word file that can't be opened may be held", hold("locked.docx"))
    import kit_libtext
    real, words = kit_libtext.pdf_texts, {"tag.pdf": ("on [apollo] terms", "ok"), "none.pdf": ("nothing", "ok"), "scan.pdf": ("", "no-text"), "long.pdf": ("x" * kit_libtext.MAX_CHARS, "ok")}
    for n in words:
        (t / n).write_bytes(b"%PDF-1.4\n")
    kit_libtext.pdf_texts = lambda paths, **_k: {p: words[pathlib.Path(p).name] for p in paths}
    ok(hold("tag.pdf") == "apollo" and hold("none.pdf") is None and isinstance(hold("scan.pdf"), kit_holds.Doubt) and isinstance(hold("long.pdf"), kit_holds.Doubt), "a PDF's tag is found, and a scan or one longer than Kit reads may be held", [hold(x) for x in words])
    kit_libtext.pdf_texts = real
    ok(kit_holds.on_file(t / "none.docx", "none.docx", {}) is None and isinstance(hold("gone.md"), kit_holds.Doubt), "with no hold on, nothing is held; a file that can't be opened may be", hold("gone.md"))
    k = t / "kit"
    (k / "memory/context").mkdir(parents=True)
    (k / "briefs").mkdir()
    (k / "memory/context/legal-holds.json").write_text('{"apollo": {"since": "01-Dec-2026", "reason": "r"}}', encoding="utf-8")
    (k / "memory/context/retention.json").write_text(json.dumps({"rules": [{"name": "old", "root": "kit", "paths": ["briefs/*"], "older_than_days": 5, "action": "dispose"}]}), encoding="utf-8")
    for n in ("tag.docx", "locked.docx", "none.docx"):
        shutil.copy(t / n, k / "briefs" / n)
        os.utime(k / "briefs" / n, (10 ** 9, 10 ** 9))
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-retention"), "report"], env=dict({a: b for a, b in os.environ.items() if not a.startswith("KIT_")}, KIT_DIR=str(k), HOME=str(t), USERPROFILE=str(t), PYTHONIOENCODING="utf-8"), capture_output=True, encoding="utf-8")
    said = {n: next((x for x in r.stdout.splitlines() if n in x), "") for n in ("tag.docx", "locked.docx", "none.docx")}
    ok("legal hold: apollo" in said["tag.docx"] and "may be under a legal hold" in said["locked.docx"] and "hold" not in said["none.docx"] and said["none.docx"] and "couldn't look inside" in r.stdout, "the retention report says which are held and which may be", (r.stdout, r.stderr))

print(f"\n{len(fails)} failed" if fails else "\nall ok")
sys.exit(1 if fails else 0)
