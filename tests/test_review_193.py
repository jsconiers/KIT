#!/usr/bin/env python3
"""The findings of the 1.9.3 review, one case each: a small invented input, and what should come of it."""
import json, os, pathlib, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from review_cases import SHARED, Kit, case, missing, run_all

REVIEW = "1.9.3"
WIN = os.name == "nt"


def touch(k, *actions):
    return k.code("import kit_undo, os\nkit_undo.watch()\n" + "\n".join(actions) + "\n")


def write(p, text):
    return f"open({str(p)!r}, 'w').write({text!r})"


@case("S02", "Private command values in support archives")
def _():
    k = Kit()
    out = []
    for name in ("Will", "will", "An Nguyen"):
        r = k.code(f"""import kit_invent as i, kit_support as s
src = 'print("it will do", "add", "an item")'
words = ['add', '--name', {name!r}]
inv = i.Inventor(i.words_of(src) - s.typed(words, src), [], 1, names=s.names(words, src))
inv.learn([{name!r}, 'Ask {name} today'])
made = inv.text('Ask {name} today', 'a.md') + ' '.join(s.made_args(words, inv, src))
print(made)
print(s.leftovers({{'x': 'Ask {name} today'}}, [{name!r}], inv))
print(s.names(['add', 'The bank'], src) or 'plain')""")
        made, left, plain = (r[1].split("\n") + ["", "", ""])[:3]
        out.append((not any(w.lower() in made.lower().replace("--name", "").split() for w in name.split()) and "add" in made and left != "[]" and plain == "plain", r))
    return all(x[0] for x in out), out


@case("V12", "Exact decimal values survive support substitution")
def _():
    r = Kit().code("""import json, re, kit_invent as i, kit_support as s
was = {'coordinates': [11.7891, -88.2345, 0.00012345, 2.5, 100.25, 11.9], 'note': 'at 11.7891, $1,234.56, Kit 1.9.3, 10.0.0.12'}
t = json.dumps(was)
inv = i.Inventor(set(), [], 1)
inv.learn([t])
made = inv.text(t, 'a.json')
got = json.loads(made)
c = got[next(k for k, v in got.items() if isinstance(v, list))]
print(made)
print(all(str(x) not in made for x in (11.7891, 88.2345, 0.00012345, 100.25, 11.9, '1,234.56')), c[1] < 0 < c[2] < 1, c[3] == 2.5, c[0] != 11.7891 and 10 <= c[0] < 100, '1.9.3' in made)
print([n for _e, n in s.leftovers({'x': 'here 11.78910 and 1.17891e1'}, [t], inv)] != [], s.leftovers({'x': made}, [t], inv))""")
    lines = r[1].strip().split("\n")
    return lines[-2:] == ["True True True True True", "True []"], r


@case("T01", "Record cleanup ignores project holds")
def _():
    out = []
    for when in ("load", "save"):
        k = Kit()
        k.put("lent.json", {"things": [{"done": "2024-01-01", "what": "a [DEMO]"}], "loans": [{"done": "2024-01-01", "back": "2024-01-01", "what": "a [DEMO]"}]})
        k.run("kit-retention", "sweep")
        r = k.code(f"""import kit_ledger, kit_kitself as z, pathlib, json, sys
hold = pathlib.Path({str(k.kit / 'memory/context/legal-holds.json')!r})
real = kit_ledger.load
n = [0]
def load(p, *a, **kw):
    got = real(p, *a, **kw)
    if str(p).endswith('lent.json'):
        n[0] += 1
        if {when!r} == 'load':
            hold.parent.mkdir(parents=True, exist_ok=True); hold.write_text(json.dumps({{'DEMO': {{'reason': 'x'}}}}))
    return got
kit_ledger.load = load
if {when!r} == 'save':
    first = z._due
    def due(*a):
        got = first(*a)
        hold.parent.mkdir(parents=True, exist_ok=True); hold.write_text(json.dumps({{'DEMO': {{'reason': 'x'}}}}))
        return got
    z._due = due
z.kit_ledger.load = load
try: z.cmd_sweep(['1', '--yes'])
except Exception as e: print('stopped:', e)
print(n)""")
        kept = "[DEMO]" in (k.kit / "lent.json").read_text(encoding="utf-8")
        out.append((kept and "stopped" in r[1] and "[1]" in r[1], r))
    return all(x[0] for x in out), out


@case("T02", "The selected retention action can change after review")
def _():
    k = Kit()
    loan, talk = {"things": [{"done": "2024-01-01", "what": "a"}]}, {"rows": [{"done": "2024-01-01", "what": "b"}]}
    k.put("lent.json", loan)
    k.put("threads/later.json", talk)
    one = k.run("kit-retention", "sweep")[1]
    k.put("lent.json", {"things": []})
    two = k.run("kit-retention", "sweep")[1]
    k.put("lent.json", loan)
    bare = k.run("kit-retention", "sweep", "1", "--yes")
    names = [o.split("--plan ")[1].split()[0] for o in (one, two)]
    kept = "2024" in (k.kit / "threads/later.json").read_text(encoding="utf-8")
    first = k.run("kit-retention", "sweep", "1", "--plan", names[0], "--yes")
    lent, later = ("2024" in (k.kit / f).read_text(encoding="utf-8") for f in ("lent.json", "threads/later.json"))
    return bare[0] == 1 and kept and names[0] != names[1] and first[0] == 0 and [lent, later].count(False) == 1 and first[1].split(":")[0] in one.split("\n")[0], (one, two, bare, first)


@case("T04", "Undo can reverse another writer's completed change")
def _():
    k = Kit()
    f, flag = k.put("note.md", "A"), k.home / "flag"
    p = subprocess.Popen([sys.executable, "-c", f"import sys, time\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_undo\nkit_undo.watch()\n{write(f, 'B')}\n"
                          f"open({str(flag)!r}, 'w').close()\ntime.sleep(1)"], env=k.env())
    end = time.time() + 30
    while not flag.exists() and time.time() < end:
        time.sleep(.02)
    with open(f, "r+") as h:                            # the same file, written in place by something else
        h.write("C")
    p.wait()
    r = k.run("kit-undo", "last", "--yes")
    return f.read_text() == "C", (f.read_text(), r)


@case("T05", "Rebuilding an offline day removes owner files")
def _():
    k = Kit()
    cal = k.put("c.json", [])
    k.run("kit-offline", "make", "tomorrow", "--json", cal)
    day = next((k.kit / "offline").glob("2*"))
    (day / "day.html").write_text("MY EDIT")
    a = [k.run("kit-offline", "remove", day.name), k.run("kit-offline", "remove", day.name)]
    first = (day / "day.html").exists() and (day / "day.html").read_text() == "MY EDIT"
    k.run("kit-offline", "make", "tomorrow", "--json", cal)
    k.run("kit-offline", "make", "tomorrow", "--json", cal)
    still = "MY EDIT" in "".join(p.read_text(encoding="utf-8") for p in day.glob("*.html"))
    (day / ".kit-made.json").write_text("{half")
    k.run("kit-offline", "remove", day.name)
    return first and still and (day / "day.html").exists(), (a, still)


@case("T06", "An unreadable review score can still permit consent")
def _():
    k = Kit()
    out = []
    for said, fine in (({"open": {}}, False), ({"open": {"must fix": 0}}, False), ([], False), ({"open": {"must fix": True, "should fix": 0}, "missing": [], "stale": []}, False),
                       ({"open": {"must fix": 0, "should fix": 0}, "missing": [], "stale": []}, True)):
        r = k.code(f"""import subprocess, json
m = cmd('kit-signoff')
class R: returncode, stdout = 0, {json.dumps(said)!r}
subprocess.run = lambda *a, **kw: R
print('unread' in m.verdicts('x'))""")
        out.append((r[1].strip() == str(not fine), r))
    return all(x[0] for x in out), out


@case("T14", "Undo numbers can move between preview and approval")
def _():
    k = Kit()
    a, b = k.put("old.txt", "1"), k.put("new.txt", "1")
    touch(k, write(a, "2"))
    seen = k.run("kit-undo", "show", "U1")
    time.sleep(.05)
    touch(k, write(b, "2"))
    r = k.run("kit-undo", "U1", "--yes")
    told = seen[1].strip().split("kit-undo ")[-1].split()
    s = k.run("kit-undo", *told)
    return r[0] == 1 and b.read_text() == "2" and a.read_text() == "1", (seen, r, s)


@case("V01", "The JSON launcher can run a command twice")
def _():
    k, out = Kit(), []
    for head, body in (("# --json", "print('warn'); sys.exit(1)"), ('"""kit-zz: x\n  kit-zz go [--json]\n"""', "print('text'); sys.exit(0)"), ("", "print('{\"a\": 1}'); sys.exit(4)"),
                       ("", "sys.exit(2)")):
        marks = k.home / "marks"
        marks.unlink() if marks.exists() else None
        p = k.put(".install/shared/bin/kit-zz", f"#!/usr/bin/env python3\n{head}\nimport sys\nopen({str(marks)!r}, 'a').write('x')\n{body}\n")
        r = k.code(f"m = cmd('kit')\nsys.exit(m.as_json([sys.executable, {str(p)!r}], 'kit-zz', ['go']))")
        want = int(body.split("exit(")[1].rstrip(")"))
        out.append((marks.read_text() == "x" and r[0] == want and json.loads(r[1]) is not None, r))
    r = k.run("kit", "--json", "commands", "list", "--json")
    return all(x[0] for x in out) and r[1].strip()[:1] in "[{", (out, r[1][:80])


PPMX = """import json, os, contextlib, io
os.environ.update(PPMX_TOKEN='t', PPMX_BASE_URL='https://x.example.com/@a/v1.0')
m = cmd('kit-ppmx')
sent = []
m.ready = lambda env: (None, 't')
m.tables_for = lambda s: None
m.made_task = lambda *a: None
def call(settings, token, tool, args, tables, via=''):
    sent.append(args['name'])
    return True, json.dumps({'id': 11 + len(sent)})
m.call = call
def lst(stem, *names):
    m.WORK_DIR.mkdir(parents=True, exist_ok=True)
    f = m.WORK_DIR / f'actions-{stem}.json'
    f.write_text(json.dumps({'from': stem, 'made': '2026-12-21T09:00:00', 'proposals': [
        {'n': i, 'action': n, 'kind': 'create', 'tool': 'create_task', 'args': {'project_id': 'p', 'name': n, 'fields': {}}, 'status': 'proposed', 'says': 'create ' + n}
        for i, n in enumerate(names, 1)]}))
    return f
def run(*a):
    o = io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
        rc = m.cmd_actions({}, list(a))
    return rc, o.getvalue()
"""


@case("V02", "A PPM Express preview can point to another proposal")
def _():
    r = Kit().code(PPMX + """lst('alpha', 'Alpha'); lst('beta', 'Beta')
m.CURRENT.write_text('actions-beta.json')
rc, o = run('show', '--file', 'alpha')
print(run('apply', '1')[0], sent)
told = o.split('kit-ppmx actions apply ')[1].split()
f = lst('alpha', 'Gamma')
print(run('apply', *told)[0], sent)
lst('alpha', 'Alpha')
print(run('apply', *told)[0], sent)""")
    return r[1].split("\n")[:3] == ["2 []", "2 []", "0 ['Alpha']"], r


@case("V03", "Two callers can create the same external task")
def _():
    r = Kit().code(PPMX + """import threading, time
lst('alpha', 'Alpha')
gate, real = threading.Event(), m.call
def slow(*a, **k):
    gate.wait(20)
    return real(*a, **k)
m.call = slow
got = []
t = threading.Thread(target=lambda: got.append(m.apply_proposal({}, 1, 'alpha')))
t.start(); time.sleep(.5)
second = m.apply_proposal({}, 1, 'alpha')
gate.set(); t.join()
print()
print(got, second, sent)""")
    return "[0] 2 ['Alpha']" in r[1], r


@case("V04", "Undo restores permission to repeat a completed PPM action")
def _():
    k = Kit()
    k.code(PPMX + "lst('alpha', 'Alpha')")
    a = k.code("import kit_undo\nkit_undo.watch()\n" + PPMX + "print(run('apply', '1', '--file', 'alpha')[0], sent)")
    u = k.run("kit-undo", "last", "--yes")
    back = '"proposed"' in next(k.kit.rglob("actions-alpha.json")).read_text()
    b = k.code(PPMX + "print(run('apply', '1', '--file', 'alpha'), sent)")
    return "0 ['Alpha']" in a[1] and back and "made already (12)" in b[1] and b[1].strip().endswith("[]"), (a, u, b)


@case("V05", "An unreadable pending delivery can be replaced")
def _():
    k = Kit()
    r = k.code(f"""import kit_job, pathlib
p = pathlib.Path({str(k.kit)!r}) / 'briefs/unsent-morning.job.json'
job = lambda t: dict(kit_job.new('morning'), sides={{'all': {{'state': 'failed', 'text': t, 'sha256': kit_job.sha(t)}}}})
kit_job.save(p, job('FIRST'))
o = pathlib.Path.read_text
def busy(s, *a, **kw):
    if s == p: raise PermissionError('busy')
    return o(s, *a, **kw)
pathlib.Path.read_text = busy
kept = kit_job.set_aside(p)
pathlib.Path.read_text = o
kit_job.save(p, job('SECOND'))
print(kit_job.load(kept)['sides']['all']['text'], kit_job.load(p)['sides']['all']['text'], kit_job.key_of(kept)[:8])
p.write_text('{{half')
print(kit_job.set_aside(p).read_text())
print(kit_job.set_aside(p))""")
    return r[1].split("\n")[:3] == ["FIRST SECOND morning@", "{half", "None"], r


STEP = """import json
class S:
    pass
def up(t):
    d = json.loads(t); d['n'] += 1; return json.dumps(d)
def down(t):
    d = json.loads(t); d['n'] -= 1; return json.dumps(d)
from kit_formats import Step
STEPS = [Step(1000, '1.9.3', 'count up', ['desk.json'], up, down)]
"""


@case("V07", "Rollback can convert records before validating the backup")
def _():
    out = []
    for how in ("missing", "corrupt", "whole"):
        k = Kit()
        k.put(".install/formats.d/a.py", STEP)
        desk = k.put("desk.json", {"n": 0})
        k.put(".install/VERSION.json", {"version": "1.9.3", "previous": {"version": "1.9.2"}})
        k.run("kit-formats", "up", "--yes")
        k.code(f"""import kit_targeted as kt, pathlib
K = pathlib.Path({str(k.kit)!r}); f = K / '.install/x'; v = K / '.install/VERSION.json'
f.write_bytes(b'old')
row = lambda p, new: {{'path': '', 'to': str(p), 'kind': 'package', 'had': kt.sha(kt.read(p)), 'new': new, 'exec': False, 'what': 'copy', 'why': ''}}
v.write_text('{{"version": "1.9.2"}}')
kt.apply([row(f, b'new'), row(v, b'{{"version": "1.9.3"}}')], K)""")
        name = next((k.kit / ".install/backups").glob("update-*")).name
        if how == "corrupt":
            (k.kit / ".install/backups" / name / "0000").write_text("junk")
        # The command finds its Kit beside itself, so its folders are given here.
        r = k.code(f"""import pathlib
m = cmd('kit-update')
m.INSTALL, m.KIT = pathlib.Path({str(k.kit / '.install')!r}), pathlib.Path({str(k.kit)!r})
sys.exit(m.main(['--files-back', {'update-none' if how == 'missing' else name!r}]))""")
        n, f = json.loads(desk.read_text())["n"], (k.kit / ".install/x").read_text()
        out.append(((n, f, r[0]) == ((0, "old", 0) if how == "whole" else (1, "new", 1)), n, f, r))
    return all(x[0] for x in out), out


@case("V08", "A failed release read can become a deletion")
def _():
    k = Kit()
    r = k.code(f"""import kit_targeted as kt, pathlib
K = pathlib.Path({str(k.kit)!r}); f = K / '.install/shared/x.py'; f.write_bytes(b'old')
for mark, gone in (('M', 'new'), ('M', 'base'), ('A', 'new'), ('D', 'base'), ('D', 'new')):
    kt._git = lambda *a, **kw: mark.encode() + b'\\0shared/x.py\\0'
    kt.blob = lambda repo, ref, p: None if ref == gone else b'old' if ref == 'base' else b'new'
    try: print(mark, gone, [x['what'] for x in kt.plan('/r', K, {str(k.home)!r}, 'base', 'new')])
    except kt.Stop as e: print(mark, gone, 'stopped')""")
    return r[1].split("\n")[:5] == ["M new stopped", "M base stopped", "A new stopped", "D base stopped", "D new ['remove']"], r


@case("V09", "An edit made during installation can disappear")
def _():
    k = Kit()
    r = k.code(f"""import kit_targeted as kt, os, pathlib
K = pathlib.Path({str(k.kit)!r}); a, b = K / '.install/a', K / '.install/b'; a.write_text('o'); b.write_text('o')
row = lambda f: {{'path': f.name, 'to': str(f), 'kind': 'package', 'had': kt.sha(b'o'), 'new': b'new', 'exec': False, 'what': 'copy', 'why': ''}}
real = os.replace
def rep(x, y):
    real(x, y)
    if str(y) == str(a) and a.read_text() == 'new': b.write_text('OWNER')
os.replace = rep
try: kt.apply([row(a), row(b)], K)
except kt.Stop as e: print('stopped')
print(a.read_text(), b.read_text())""")
    return r[1].split() == ["stopped", "o", "OWNER"], r


@case("V10", "A failed conversion receipt allows a second conversion")
def _():
    k = Kit()
    k.put(".install/formats.d/a.py", STEP)
    k.put("desk.json", {"n": 0})
    r = k.code(f"""import kit_formats as f, kit_save, json, pathlib, os
K = pathlib.Path({str(k.kit)!r})
n = lambda: json.loads((K / 'desk.json').read_text())['n']
real = kit_save.as_json
def full(p, *a, **kw):
    if str(p).endswith('formats.json'): raise OSError('full')
    return real(p, *a, **kw)
kit_save.as_json = full
try: f.move(K, None, True)
except f.Fail: print('failed', n())
def cut(p, *a, **kw):
    if str(p).endswith('formats.json'): os._exit(0)          # the power goes
    return real(p, *a, **kw)
sys.stdout.flush()
if '--cut' in sys.argv or True:
    import subprocess
    subprocess.run([sys.executable, '-c', "import sys, os; sys.path.insert(0, {SHARED.as_posix()!r}); import kit_formats as f, kit_save; r = kit_save.as_json\\n"
                    "kit_save.as_json = lambda p, *a, **k: os._exit(0) if str(p).endswith('formats.json') else r(p, *a, **k)\\nf.move({k.kit.as_posix()!r}, None, True)"])
print('cut off', n())
kit_save.as_json = real
f.move(K, None, True)
print('done', n(), len(list((K / '.install/backups/formats').iterdir())))
f.move(K, None, True)
print(n(), (K / f.DOING).exists())""")
    return r[1].split("\n")[:4] == ["failed 0", "cut off 1", "done 1 3", "1 False"], r


@case("V11", "Asking for help can resume scheduled operations")
def _():
    k, out = Kit(), []
    mark = k.kit / ".install/PAUSED"
    for paused in (False, True):
        for words in (["resume", "--help"], ["-h", "resume"], ["trip", "--help"], ["trip", "-h", "--hard", "--yes"], ["--dry_run"], ["trip", "--dry_run"], ["trip", "--Yes"],
                      ["resume", "now"], ["resume", "--dry-run"], ["trip", "-x"]):
            mark.write_text("trip\n") if paused else mark.unlink() if mark.exists() else None
            r = k.run("kit-pause", *words)
            asked = {"-h", "--help"} & set(words)
            out.append((mark.exists() == paused and r[0] == (0 if asked else 2) and bool(asked) == ("Use it during an incident" in r[1]), words, r[0], r[2]))
    ok = k.run("kit-pause", "a", "trip")[0] == 0 and mark.exists() and k.run("kit-pause", "resume")[0] == 0 and not mark.exists()
    return ok and all(x[0] for x in out), [x for x in out if not x[0]]


@case("V13", "A stale run lock can point to an unrelated process")
def _():
    k = Kit()
    d = k.kit / ".install/logs/.run.lock"
    d.mkdir(parents=True)
    out = []
    script = k.put("run.sh", "import time\ntime.sleep(60)\n")
    for what, name, ago, ok in (([sys.executable, "-c", "import time; time.sleep(60)"], "another program", 5, False), ([sys.executable, str(script)], "a run, its number reused", 86400 * 365, False),
                                ([sys.executable, str(script)], "a run", 0, True)):
        p = subprocess.Popen(what)
        for f, v in (("mode", "morning"), ("pid", p.pid), ("started", int(time.time()) - ago), ("shares", "all")):
            (d / f).write_text(f"{v}\n")
        time.sleep(.3)
        r = k.run("kit-tasks", "stop")
        out.append(((r[0] == 0) == ok and p.poll() is None and ("Nothing was stopped" in r[1] + r[2]), name, r))
        p.kill()
        p.wait()
    return all(x[0] for x in out), out


@case("V14", "A missing undo copy leaves a partly restored group")
def _():
    out = []
    for how in ("gone", "damaged", "full"):
        k = Kit()
        a, b = k.put("a.md", "A"), k.put("b.md", "A")
        touch(k, write(a, "B"), write(b, "B"))
        kept = sorted(p for p in (k.kit / ".install/undo").rglob("*") if p.is_file() and p.read_bytes() == b"A")
        if how == "gone":
            kept[-1].unlink()
        elif how == "damaged":
            kept[-1].write_text("zz")
        if how == "full":
            r = k.code(f"""import kit_undo as u, os
real = os.replace
def rep(x, y):
    if str(y).endswith('b.md'): raise OSError(28, 'No space left')
    real(x, y)
os.replace = rep
print(u.put_back({str(k.kit)!r}, u.entries({str(k.kit)!r})[0]))""")
        else:
            r = k.run("kit-undo", "last", "--yes")
        out.append((a.read_text() == b.read_text() == "B" and "Traceback" not in r[2], how, r))
    return all(x[0] for x in out), out


@case("V15", "The confirmation for a selected run drops its mode")
def _():
    k = Kit()
    a, b = k.put("w.md", "1"), k.put("m.md", "1")
    for mode, f in (("weekly", a), ("morning", b)):
        k.code("import kit_undo\nkit_undo.watch()\n" + write(f, "2") + "\n", KIT_RUN_ID=f"{mode}-20261221-060000", KIT_SCHEDULED="1")
        time.sleep(.05)
    seen = k.run("kit-undo", "session", "--run", "weekly")
    told = seen[1].strip().split("put it back: kit-undo ")[-1].split()
    r = k.run("kit-undo", *told)
    return "weekly" in told and r[0] == 0 and a.read_text() == "1" and b.read_text() == "2", (seen, r)


@case("V16", "An update can report success after a conversion fails")
def _():
    k = Kit()
    k.put(".install/shared/bin/kit-formats", f"import pathlib, sys\np = pathlib.Path({str(k.home / 'bad')!r})\nif p.exists():\n    print('conversion failed'); sys.exit(1)\nprint('step 1 changed 1 file')\n")
    (k.home / "bad").write_text("x")
    code = f"""import pathlib
m = cmd('kit-update')
m.INSTALL = pathlib.Path({str(k.kit / '.install')!r})
m.plan = lambda: ('current', 'the clone is up to date')
m.installed_version = lambda: {{'version': '1.9.3', 'commit': 'abc'}}
m.known = lambda c: True
m.git = lambda *a, **kw: 'abc'
sys.exit(m.main(['--files', '--apply', '--yes']))"""
    a = k.code(code)
    (k.home / "bad").unlink()
    b = k.code(code)
    return a[0] == 3 and "INCOMPLETE" in a[1] and b[0] == 0 and "step 1 changed" in b[1], (a, b)


# ---- those fixed in 1.9.4 -------------------------------------------------------------------------------------------------------------

def lib(k):
    d = k.home / "lib"
    (d / "artifacts/Atlas").mkdir(parents=True)
    (d / "operations").mkdir()
    k.put("memory/context/library.md", f"**Library root:** `{d}`\n")
    return d


def mail(at, words):
    return f"From: News <n@example.com>\nTo: Pat <p@example.com>\nDate: Mon 21-Dec-2026 {at}\nSubject: FYI: notes\n" + "-" * 40 + "\n" + "word " * words + "\n"


@case("N12", "Starting a queue timer without the delivered proposal")
def _():
    r = Kit().code("""m = cmd('kit-queue')
import datetime as dt
m.q.today = lambda: dt.date(2026, 12, 21)
(m.q.KIT / 'briefs/2026-12-21.md').write_text('H1 proposed')
m.went = lambda mode: ({'work'}, '2026-12-21T09')
S = {'staged': {'k': {'title': '[work] T', 'id': 'H1', 'run': 'morning', 'at': '2026-12-21T08'}}, 'proposed': {}}
m.load_auto = lambda: S
m.save_auto = lambda s: None
m.sides_ids = lambda mode: {'work': [], 'personal': ['H1']}
print(m.promote('morning'))
m.sides_ids = lambda mode: {'work': None}
print(m.promote('morning'))
import deliver
print(deliver.receipt_sides({'sides': {'work': {'state': 'sent', 'text': 'nothing'}}}, {})['work']['proposals'])""")
    return r[1].split() == ["0", "1", "[]"], r


@case("S04", "Crediting a call to the wrong contact")
def _():
    k = Kit()
    r = k.code("""m = cmd('kit-touch')
d = {'people': [{'name': 'Pat Red', 'aliases': ['Alex Green']}, {'name': 'Alex Green'}, {'name': 'Lee Gray', 'aliases': ['Coach']}, {'name': 'Sam Tan', 'aliases': ['Coach']}]}
print(m.find(d, 'Alex Green')['name'])
try: m.find(d, 'Coach')
except m.Fail as e: print('stopped', e)""")
    k.run("kit-touch", "add", "Pat Red", "--alias", "Alex Green")
    a = k.run("kit-touch", "add", "Alex Green")
    k.run("kit-touch", "add", "Lee Gray")
    return r[1].startswith("Alex Green\nstopped more than one") and a[0] == 1 and "already Pat Red's" in a[2], (r, a)


@case("S05", "Finding an uninterrupted opening")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Later** [unbroken 3 h] (firm) due 22-Dec-2026\n- [ ] **Now** [unbroken 2 h] due 21-Dec-2026\n")
    # Meetings with people in them, asked of each profile (1.9.9): see the same case in test_review_192.py.
    full = [{"title": "F", "start": "2026-12-21T07:00", "end": "2026-12-21T19:00"}, {"title": "F", "start": "2026-12-22T06:00", "end": "2026-12-22T14:00"}, {"title": "F", "start": "2026-12-22T16:00", "end": "2026-12-22T21:30"}]
    full += [{"title": "F", "start": f"2026-12-{d}T06:00", "end": f"2026-12-{d}T21:30"} for d in range(23, 30)]
    f = k.put("c.json", [dict(e, attendees=3) for e in full])
    got = [k.run("kit-meetload", "fit", "--json", f, "--as-json", "--profile", who) for who in ("personal", "work")]
    return all("2026-12-22T14" not in r[1] and '"to": "2026-12-22"' not in r[1] and r[1].strip().startswith("{") for r in got), got


@case("S07", "One attendance confirmation covering two meetings")
def _():
    k = Kit()
    out = []
    for key, names, want in (("''", "AB", 0), ("'11:00'", "AB", 0), ("''", "A", 1), ("'11:00'", "AA", 2)):
        f = k.put("c.json", [{"title": f"Board {n}", "start": "2026-12-21T11:00", "end": "2026-12-21T12:00"} for n in names])
        r = k.code(f"m = cmd('kit-meetprep')\nimport datetime as dt\nm.quorum_rules = lambda x: ({{'board': [(1, ['ciso'])]}}, {{}}, {{(dt.date(2026, 12, 21), {key}, 'board'): ['ciso']}})\n"
                   f"class A: json={str(f)!r}; from_config=False; ics=None; days=1; brief=False; json_out=True\nm.cmd_quorum(A)")
        out.append((r[1].count('"ready": true') == want, key, names, r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("S12", "Comparing reproduced failures")
def _():
    r = Kit().code("""import kit_invent as i, kit_support as s
inv = i.Inventor({'date', 'after'}, [], 1)
f = lambda out='', err='': {'exit': 1, 'out': out, 'err': err}
print([s.outcome(f(a), f(b), inv)['same'] for a, b in (('missing owner', 'bad quzz'), ('date after', 'date after'))],
      s.outcome(f(err="ValueError: zork"), f(err="ValueError: blip"), inv)['same'], s.outcome(f(err="ValueError: zork"), f(err="KeyError: blip"), inv)['same'],
      s.outcome(f('missing owner'), f('bad owner'), inv, 'owner')['same'])""")
    return r[1].strip() == "[False, True] True False True", r


@case("T13", "A retry can update another run's receipt")
def _():
    k = Kit()
    r = k.code(f"""import deliver as d, json, pathlib, threading, time
p = pathlib.Path({str(k.kit)!r}) / '.install/logs/delivery-morning.json'
d.KIT = pathlib.Path({str(k.kit)!r})
d.write_receipt(p, {{'job': 'A', 'sides': {{'work': {{'state': 'failed'}}}}}})
real = json.loads
def slow(*a, **kw):
    got = real(*a, **kw)
    if threading.current_thread() is not threading.main_thread():
        time.sleep(.6)
    return got
json.loads = slow
t = threading.Thread(target=lambda: d.merge_receipt(p, {{'work': {{'state': 'sent', 'channels': {{}}, 'proposals': ['H5']}}}}, 'A'))
t.start(); time.sleep(.2)
d.write_receipt(p, {{'job': 'B', 'sides': {{'work': {{'state': 'failed', 'proposals': ['H2']}}}}}})
t.join()
print(real(p.read_text()))
print(d.merge_receipt(p, {{'work': {{'state': 'sent', 'channels': {{}}}}}}, 'A'), real(p.read_text())['sides']['work'])""")
    a, b = (r[1].split("\n") + ["", ""])[:2]
    return "'job': 'B'" in a and "H2" in a and "sent" not in a and b.startswith("False") and "H2" in b, r


@case("T15", "The privacy map can report a false history result")
def _():
    k = Kit()

    def g(*a):
        return subprocess.run(["git", "-C", str(k.kit), "-c", "user.name=t", "-c", "user.email=t@example.com", *a], capture_output=True, env=k.env())
    g("init", "-q")
    g("commit", "-q", "--allow-empty", "-m", "a")
    g("checkout", "-q", "-b", "other")
    k.put("threads/dummy", "x")
    g("add", "-f", "threads/dummy")
    g("commit", "-q", "-m", "b")
    g("checkout", "-q", "-")
    r = k.code(f"import kit_privacy as p, pathlib\nprint(p._ignored(pathlib.Path({str(k.kit)!r}), ['threads', 'care']))")
    return "'threads': 'in older history'" in r[1] and "'care': 'left out'" in r[1], r


@case("T16", "Conversation restrictions can miss an attendee")
def _():
    r = Kit().code("""m = cmd('kit-touch')
d = {'people': [{'name': 'Casey Blue', 'aliases': ['CB Boss']}], 'topics': [{'name': 'Alex Green', 'what': 'secret', 'alone': False, 'not_with': ['Casey Blue'], 'work': False}]}
for who in (['Alex Green', 'Blue, Casey <c@example.com>', 'Pat Tan'], ['Alex Green', 'casey.blue@example.com', 'Pat Tan'], ['Alex Green', 'CB Boss', 'Pat Tan'], ['Alex Green', 'Casey', 'Pat Tan'],
            ['Alex Green', 'x77@example.com', 'Pat Tan'], ['Alex Green', 'Dana Wu', 'Pat Tan']):
    print([x['what'] for e, n, fit, k in m.topics_for(d, [{'title': 'Alex Green check-in', 'start': '2026-12-21T10:00', 'attendees': who}]) for x in fit])""")
    return r[1].split("\n")[:6] == ["[]"] * 5 + ["['secret']"], r


@case("T17", "Document approval can disagree with the current file")
def _():
    k = Kit()
    p = lib(k) / "artifacts/Atlas"
    (p / "Design-v1.md").write_text("x")
    k.run("kit-signoff", "add", "Atlas", "Design-v1.md", "--by", "ARB", "--write")
    good = k.run("kit-signoff", "status", "Atlas", "--json")
    led = next(f for f in p.iterdir() if f.name.lower().startswith("sign"))
    import hashlib
    led.write_text(led.read_text().replace(hashlib.sha256(b"x").hexdigest(), ""))
    (p / "Design-v1.md").write_text("edited")
    r = k.run("kit-signoff", "status", "Atlas", "--json")
    a, b = (json.loads(x[1])["documents"][0] for x in (good, r))
    return a["approved"] and not b["approved"] and b["no_digest"] == ["ARB"], (a, b)


@case("T18", "An unavailable calendar can look like an empty day")
def _():
    out = []
    for said, rc, checked in (({"events": [{"title": "Board", "start": "bad"}]}, 1, False), ({"oops": 1}, 1, False), ([], 0, True), ({"events": []}, 0, True)):
        r = Kit().code(f"""import json
m = cmd('kit-meetprep')
m.calendar_command = lambda k: ['kitcal']
class R: returncode, stdout = 0, {json.dumps(said)!r}
m.subprocess.run = lambda *a, **kw: R
m.quorum_rules = lambda x: ({{'board': [(1, ['CISO'])]}}, {{}}, {{}})
class A: json=None; from_config=False; ics=None; days=1; brief=False; json_out=True
rc = m.cmd_quorum(A)
print('exit', rc)""")
        out.append((f"exit {rc}" in r[1] and f'"checked": {str(checked).lower()}' in r[1], r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("T20", "An unrelated guard hides an extension compatibility error")
def _():
    r = Kit().code("""import ast, kit_extensions as e
class M: names = {'here'}; open = False; calls = {}
class R:
    def module(self, n): return M if n == 'kit_x' else None
    def __getattr__(self, n): return lambda *a, **k: None
use = 'import kit_x\\ndef a():\\n    return kit_x.gone(1)\\n'
for more in ('def b(kit_x):\\n    kit_x.gone = 1\\n', 'kit_x.gone = 1\\n'):
    print('gone' in str(e.python_file(R(), ast.parse(use + more), set())))""")
    return r[1].split() == ["True", "False"], r


@case("T27", "The gap finder can offer time inside a meeting")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **X** (10 min)\n")
    ev = [{"subject": "A", "start": "2026-12-21T08:30", "end": "2026-12-21T09:15"}, {"subject": "B", "start": "2026-12-21T08:30", "end": "2026-12-21T11:15"}]
    ev += [{"title": "Same", "start": "2026-12-21T08:40", "end": "2026-12-21T09:00"}, {"title": "Same", "start": "2026-12-21T08:40", "end": "2026-12-21T11:15"}]
    out = [k.run("kit-meetload", "gap", "--json", k.put("c.json", x), "--as-json") for x in (ev, ev[::-1])]
    return all('"from": "11:15"' in r[1] for r in out), out


@case("T33", "An owner-name column can collapse several domains")
def _():
    k = Kit()
    lib(k)
    twice = k.run("kit-cmdb", "domains", "from", k.put("a.csv", "Domain,Domain,DCs\na.example.com,b.example.com,2\n"))
    group = k.run("kit-cmdb", "domains", "from", k.put("b.csv", "Domain Group,DCs\nEast,2\n"))
    good = k.put("c.csv", "Domain,Owner Name,DCs\na.example.com,Ops,2\n")
    look = k.run("kit-cmdb", "domains", "from", good, "--check")
    none = k.run("kit-cmdb", "domains")
    kept = k.run("kit-cmdb", "domains", "from", good)
    return twice[0] == 1 and "more than one column called Domain" in twice[2] and group[0] == 1 and look[0] == 0 and "name from 'Domain'" in look[1] and "No domains yet" in none[1] and kept[0] == 0, (twice, group, look, none, kept)


@case("T35", "Diagram comparison can miss a site difference")
def _():
    k = Kit()
    lib(k)
    box = '<mxfile><diagram name="P"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="2" value="Toledo Orders{}" vertex="1" parent="1"><mxGeometry x="0" y="0" width="120" height="60" as="geometry"/></mxCell></root></mxGraphModel></diagram></mxfile>'
    f = k.put("i.csv", "Name,Site\nToledo Orders,Toledo\nBilling,Dayton\n")
    out = [k.run("kit-cmdb", "diagram", k.put("d.drawio", box.format(x)), "--export", f) for x in ("&lt;br&gt;Site: Dayton", "&lt;br&gt;Site: Akron", "&lt;br&gt;Site: Toledo")]
    return "the diagram says Dayton" in out[0][1] and "Akron" in out[1][1] and "the diagram says" not in out[2][1], out


@case("V17", "A cost log can contain the opening sentence of a private section")
def _():
    k = Kit()
    k.put("briefs/extra-private.txt", "ZORKMARK is the first thing it says. And more of it.\n")
    k.put("briefs/extra-ok.txt", "## Weather\n- cold today\n")
    b = k.put("briefs/2026-12-21.md", "## Weather\ncold\n")
    r = k.code(f"import kit_sectioncost as s\ns.keep({str(k.kit)!r}, 'morning', {str(b)!r}, '2026-12-21')\nprint(open({str(k.kit)!r} + '/' + str(s.LOG)).read())")
    return "ZORK" not in r[1] and "(private)" in r[1] and "weather" in r[1].lower(), r


@case("V18", "Section costs can exceed the recorded run cost")
def _():
    k = Kit()
    for n in "ab":
        k.put(f"briefs/extra-{n}.txt", f"## Part {n}\n" + "word " * 100 + "\n")
    b = k.put("briefs/2026-12-21.md", "## Part a\nshort one\n\n## Part b\nshort two\n")
    r = k.code(f"""import kit_sectioncost as s
s.keep({str(k.kit)!r}, 'morning', {str(b)!r}, '2026-12-21')
rows, tot = s.table({str(k.kit)!r}, [{{'mode': 'morning', 'date': '2026-12-21', 'cost_usd': 1.0, 'input_tokens': 140, 'output_tokens': 10}}])
print(round(sum(x['usd'] for x in rows), 4) <= 1.0, round(tot['usd'], 4))""")
    return r[1].split() == ["True", "1.0"], r


@case("V19", "A second brief can take credit for the first brief's costs")
def _():
    k = Kit()
    for n in "AB":
        b = k.put("briefs/2026-12-21.md", f"## Part {n}\nsome words here\n")
        k.code(f"import kit_sectioncost as s\ns.keep({str(k.kit)!r}, 'morning', {str(b)!r}, '2026-12-21')", KIT_RUN_ID=f"morning-{n}")
    r = k.code(f"""import kit_sectioncost as s
run = lambda i, usd: {{'mode': 'morning', 'date': '2026-12-21', 'cost_usd': usd, 'output_tokens': 10, 'input_tokens': 10, **({{'run_id': i}} if i else {{}})}}
f = lambda *a: {{x['section'].lower() for x in s.table({str(k.kit)!r}, list(a))[0]}}
print(sorted(f(run('morning-A', 1))), sorted(f(run('morning-B', 1))), f(run('', 1)))""")
    return r[1].strip() == "['part a'] ['part b'] set()", r


@case("V20", "Log rotation can lose a concurrent append")
def _():
    k = Kit()
    logs = k.kit / ".install/logs"
    r = k.code(f"""import kit_logs, gzip, pathlib, subprocess, threading, time
logs = pathlib.Path({str(logs)!r}); logs.mkdir(parents=True, exist_ok=True)
for how in (False,):
    p = logs / f'x{{how}}.log'
    p.write_text('')
    stop, n = [False], [0]
    def write():
        f = open(p, 'a') if how is not False else None
        while not stop[0]:
            line = f'{{n[0]:08d}} ' + 'z' * 90 + '\\n'
            if f: f.write(line); f.flush()
            else:
                try:
                    with open(p, 'a') as g: g.write(line)
                except PermissionError:               # Windows, for the moment the log is being moved: the writer tries the line again,
                    time.sleep(.001); continue        # where until 1.9.9 it stopped at the first, and the rest of the case tried nothing
            n[0] += 1
    kit_logs.held = lambda q, how=how: how
    t = threading.Thread(target=write); t.start()
    while p.stat().st_size < 300_000: time.sleep(.01)
    for _ in range(3): kit_logs.trim(logs, 100_000, keep=9); time.sleep(.03)
    stop[0] = True; t.join()
    text = ''.join(gzip.open(q, 'rt').read() for q in logs.glob(f'x{{how}}.log.*.gz')) + p.read_text()
    got = sorted(int(x[:8]) for x in text.splitlines())
    print(how, got == list(range(n[0])), [q.name for q in logs.glob('.*')])""")
    s = k.code(f"""import kit_logs, os, pathlib, gzip
logs = pathlib.Path({str(logs)!r}); p = logs / 'held.log'; p.write_text('a' * 200_000 + chr(10))
kit_logs.held = lambda q: True
real, n = os.fstat, [0]
def look(fd):                                       # a line comes in just as the end is looked at
    n[0] += 1
    if n[0] <= 3:
        with open(p, 'a') as f: f.write(f'late {{n[0]}}' + chr(10))
    return real(fd)
kit_logs.os.fstat = look
kit_logs.trim(logs, 100_000)
os.fstat = real
print(p.read_text().split(), len(p.read_text()))""")       # its letters, not its bytes: Windows ends each of the three lines with two (1.9.9)
    return r[1].startswith("False True []") and s[1].strip() == "['late', '1', 'late', '2', 'late', '3'] 21", (r, s)


@case("V21", "A failed log rotation looks like a clean scan")
def _():
    k = Kit()
    p = k.put(".install/logs/big.log", "x" * 1_100_000)
    r = k.code("""m = cmd('kit-logs')
def full(*a, **kw): raise OSError(28, 'No space left on device')
m.kit_logs._pack = full
sys.exit(m.cmd_trim(['--limit', '1']))""")
    return r[0] == 1 and "NOT trimmed (No space left on device)" in r[1] and "No log is past" not in r[1] and p.stat().st_size == 1_100_000 and len(list(p.parent.glob("*big*"))) == 1, r


@case("V22", "Following a run can hide the newest step")
def _():
    k = Kit()
    r = k.code("""m = cmd('kit-tasks')
import datetime as dt, json, pathlib, time
logs = m.LOGS; (logs / 'steps').mkdir(parents=True)
now = dt.datetime.now(); day = now.date().isoformat()
class Run: mode, since, run = 'morning', time.time() - 60, 'morning-2'
S, L = logs / 'steps' / f'{day}-morning.jsonl', logs / f'{day}.log'
st = lambda n, at, run: json.dumps({'ts': at.isoformat(timespec='seconds'), 'step': n, 'status': 'ok', 'detail': '', 'run': run}) + '\\n'
S.write_text(st('earlier', now - dt.timedelta(minutes=30), 'morning-1'))
L.write_text(f"== {now:%a %b %d %H:%M:%S} EST {now:%Y} start morning\\n")
a, seen = m.steps_since(Run, {})
with open(S, 'a') as f: f.write(st('newest', now, 'morning-2'))
b, seen = m.steps_since(Run, seen)
with open(L, 'a') as f: f.write(f"== {now:%a %b %d %H:%M:%S} EST {now:%Y} end morning\\n")
c, seen = m.steps_since(Run, seen)
print([x[7:] for x in a], [x[7:] for x in b], [x[7:] for x in c])""")
    return r[1].strip() == "['start morning'] ['newest: ok'] ['end morning']", r


@case("V23", "Stopping one run attributes other runs' edits to it")
def _():
    k = Kit()
    a, b = k.put("morning.txt", "1"), k.put("journal.txt", "1")
    for f, run in ((a, "morning-20261221-060000"), (b, "journal-20261221-060000")):
        k.code("import kit_undo\nkit_undo.watch()\n" + write(f, "2") + "\n", KIT_RUN_ID=run, KIT_SCHEDULED="1")
    out = []
    for name in ("morning-20261221-060000", ""):
        r = k.code(f"""m = cmd('kit-tasks')
import time
class Run: mode, since, run, pid, folder = 'morning', time.time() - 600, {name!r}, '99999999', m.KIT / 'none'
m.one_run = lambda *a: Run
m.kit_runs.whose = lambda r: ''
m.family = lambda p: []
m.LOGS.mkdir(parents=True, exist_ok=True)
m.cmd_stop(['--yes'])""")
        out.append(("morning.txt" in r[1] and "journal.txt" not in r[1], r))
    return all(x[0] for x in out), out


@case("V24", "The shared save helper removes a temporary file it did not create")
def _():
    k = Kit()
    r = k.code(f"""import kit_save, os, pathlib, time
time.monotonic_ns = lambda: 5
d = pathlib.Path({str(k.kit)!r}); t = d / f'.n.{{os.getpid()}}.5.tmp'; t.write_text('theirs')
kit_save.text(d / 'n', 'x')
print(t.read_text(), (d / 'n').read_text(), len(list(d.glob('.n.*'))))""")
    return r[1].split() == ["theirs", "x", "1"], r


@case("V25", "An audit write failure can suppress an HTTP response")
def _():
    r = Kit().code("""from ppmx.server_http import make_app
from ppmx.config import Settings
import io, json
def bad(x): raise OSError('full')
app = make_app(Settings({'PPMX_BASE_URL': 'https://x.example.com/@t/v1.0'}), log=bad)
b = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}).encode(); got = []
out = app({'PATH_INFO': '/mcp', 'REQUEST_METHOD': 'POST', 'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(b)), 'wsgi.input': io.BytesIO(b)}, lambda s, h: got.append(s))
print(got, b''.join(out))""")
    return "200" in r[1] and '"id"' in r[1] and "audit log couldn't be written" in r[2], r


@case("V26", "Repeated service names hide ownership changes")
def _():
    k = Kit()
    lib(k)
    out = []
    for one in ("Orders,Red\nOrders,Blue\n", "Orders,Blue\nOrders,Red\n"):
        for two in ("Orders,Green\nOrders,Blue\n", "Orders,Blue\nOrders,Green\n"):
            r = k.run("kit-cmdb", "owners", k.put("a.csv", "Service,Owner\n" + one), k.put("b.csv", "Service,Owner\n" + two))
            out.append((r[0] == 1 and "Orders: Red to Green" in r[1] and "2 rows" in r[1], r))
    same = k.run("kit-cmdb", "owners", k.put("a.csv", "Service,Owner\nOrders,Red\nOrders,Blue\n"), k.put("b.csv", "Service,Owner\nOrders,Blue\nOrders,Red\n"))
    return all(x[0] for x in out) and same[0] == 0, (out, same)


@case("V27", "Adoption can be credited to a future standard")
def _():
    k = Kit()
    lib(k)
    k.run("kit-lifecycle", "standards", "moved", "Log", "1", "--on", "2024-01-01")
    k.run("kit-lifecycle", "standards", "moved", "Log", "2", "--on", "2025-01-01")
    use = lambda on: k.run("kit-lifecycle", "used", "Log", "--project", "A", "--owner", "B", "--on", on)  # noqa: E731
    a, none, early = use("2024-12-31"), k.run("kit-lifecycle", "unused"), use("2023-05-01")
    b = use("2025-01-01")
    return "Log 1:" in a[1] and none[0] == 1 and "NO USE RECORDED" in none[1] and early[0] == 1 and "wasn't adopted" in early[2] and "Log 2:" in b[1] and k.run("kit-lifecycle", "unused")[0] == 0, (a, none, early, b)


@case("V28", "Unsupported duration units distort future estimates")
def _():
    r = Kit().code("""import kit_archlists as a, kit_desk
out = []
for t in ('5minutes', '5monkeys', '3 dayz', '', '40d', '2 weeks', '1 wk', '3 months', '1.5w'):
    try: out.append(a.days_of(t))
    except kit_desk.Fail: out.append(None)
print(out)""")
    return r[1].strip() == "[None, None, None, None, 40.0, 10.0, 5.0, 63.0, 7.5]", r


@case("V29", "Glossary exports can replace owner files and leave stale output")
def _():
    k = Kit()
    f = lib(k) / "artifacts/Atlas/brief.md"
    term = "# B\n\nThe Recovery Time Objective (RTO) is set.\n"
    f.write_text(term)
    g = f.with_name("brief-glossary.html")
    g.write_text("MINE")
    a = k.run("kit-glossary", "page", f, "--write")
    mine = g.read_text() == "MINE"
    g.unlink()
    k.run("kit-glossary", "page", f, "--write")
    again = k.run("kit-glossary", "page", f, "--write")
    f.write_text("# B\n\nPlain.\n")
    k.run("kit-glossary", "page", f, "--write")
    gone = not g.exists()
    f.write_text(term)
    k.run("kit-glossary", "page", f, "--write")
    g.write_text(g.read_text().replace("Terms used", "My terms"))
    f.write_text("# B\n\nPlain.\n")
    b = k.run("kit-glossary", "page", f, "--write")
    return a[0] == 1 and mine and again[0] == 0 and gone and g.exists() and "left alone" in b[1], (a, mine, again, gone, b)


@case("V34", "Distinct recipients can share an empty name key")
def _():
    r = Kit().code("""import kit_author_print as p
k = p.name_key
print(k('王伟') != k('李娜'), k('王伟') == k(' 王伟 '), k('José Núñez') == k('jose\\u0301 nu\\u0301n\\u0303ez'), k('Jose') != k('José'), k('...') == '')""")
    return r[1].split() == ["True"] * 5, r


@case("V40", "A signed document can immediately appear missing")
def _():
    k = Kit()
    p = lib(k) / "artifacts/Atlas"
    (p / "Design.md").write_text("x")
    k.run("kit-signoff", "add", "Atlas", "Design.md", "--by", "ARB", "--version", "1", "--write")
    a = json.loads(k.run("kit-signoff", "status", "Atlas", "--json")[1])["documents"][0]
    (p / "Design.md").write_text("y")
    b = json.loads(k.run("kit-signoff", "status", "Atlas", "--json")[1])["documents"][0]
    return a["approved"] and not a["file_missing"] and not b["approved"] and b["latest_edited_since_approval"], (a, b)


@case("V41", "A second reading item can be silently marked read")
def _():
    k = Kit()
    k.run("kit-triage", "read", k.put("m", mail("08:00", 230)))
    k.run("kit-triage", "read", "done", "1")
    r = k.run("kit-triage", "read", k.put("m", mail("12:00", 1040)))
    again = k.run("kit-triage", "read", k.put("m", mail("12:00", 1040) + "=== message 2\n" + mail("08:00", 230)))
    rows = json.loads(next(k.kit.rglob("inbox-reading.json")).read_text())["rows"]
    return "Nothing" not in r[1] and len(rows) == 2 and [x["state"] for x in rows].count("to read") == 1, (r, again, rows)


@case("V42", "The available-tools filter accepts partial names")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Sign it** (10 min) [needs pen]\n- [ ] **Print it** (10 min) [needs laptop, printer]\n")
    gap = lambda w: k.run("kit-meetload", "gap", "--minutes", "30", "--with", w)[1]  # noqa: E731
    a, b, c, d = gap("pencil"), gap("pens"), gap("work laptop"), gap("the laptop and a printer")
    return "Sign it (" not in a and "Sign it (" in b and "Print it (" not in c and "Print it (" in d, (a, b, c, d)


@case("V43", "Two empty planning results break the JSON contract")
def _():
    k = Kit()
    out = [k.run("kit-meetload", *a) for a in (("projects", "--json"), ("fit", "--as-json"))]
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **One** [Atlas] due 21-Dec-2026\n")
    cal = k.put("c.json", [])
    more = [k.run("kit-meetload", *a) for a in (("projects", "--json"), ("fit", "--as-json", "--json", cal))]
    lost = [set(json.loads(b[1])) - set(json.loads(a[1])) for a, b in zip(out, more)]
    return all(r[0] == 0 for r in out) and not any(lost), (lost, out, more)


@case("V44", "A reading item can get stuck halfway through task creation")
def _():
    out = []
    for fail_at in (1, 2):
        k = Kit()
        k.run("kit-triage", "read", k.put("m", mail("08:00", 1)))
        k.code(f"""import kit_dayparts, kit_desk
m = cmd('kit-triage')
real, n = kit_desk.save, [0]
def save(*a):
    n[0] += 1
    if n[0] == {fail_at}: raise OSError('full')
    return real(*a)
kit_desk.save = save
try: kit_dayparts.cmd_read(m, ['act', '1', 'Finish', 'it'])
except OSError: print('failed')""")
        r = k.run("kit-triage", "read", "act", "1", "Finish it")
        rows = json.loads(next(k.kit.rglob("inbox-reading.json")).read_text())["rows"]
        out.append((r[0] == 0 and (k.kit / "QUEUE.md").read_text().count("Finish it") == 1 and rows[0]["state"] == "to do", r, rows))
    return all(x[0] for x in out), out


@case("V45", "The shared date reader can choose the second date")
def _():
    r = Kit().code("import kit_day as d\nprint(*[d.within(t) for t in ('21-Dec-2026 through 2027-01-15', '2027-01-15 to 21-Dec-2026', 'v 2026-99-99, due 02-Feb-2027', 'none')])")
    return r[1].split() == ["2026-12-21", "2027-01-15", "2027-02-02", "None"], r


@case("V46", "Selecting a missing review test reports a pass")
def _():
    here = pathlib.Path(__file__).resolve()
    out = [subprocess.run([sys.executable, str(here), *a], capture_output=True, text=True) for a in (["NOPE"], ["V45", "NOPE"], ["V45"])]
    return [r.returncode for r in out] == [2, 2, 0] and "1 case(s), 0 failed" in out[2].stdout, [(r.returncode, r.stdout, r.stderr) for r in out]


@case("LIST", "Every finding of the review that's been fixed has a case that can be run again")
def _():
    gone = [x for x in missing() if x[0] == REVIEW]
    return not gone, gone


if __name__ == "__main__":
    sys.exit(run_all())
