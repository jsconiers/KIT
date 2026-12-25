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
    subprocess.run([sys.executable, '-c', "import sys, os; sys.path.insert(0, {str(SHARED)!r}); import kit_formats as f, kit_save; r = kit_save.as_json\\n"
                    "kit_save.as_json = lambda p, *a, **k: os._exit(0) if str(p).endswith('formats.json') else r(p, *a, **k)\\nf.move({str(k.kit)!r}, None, True)"])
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


@case("LIST", "Every finding of the review that's been fixed has a case that can be run again")
def _():
    gone = [x for x in missing() if x[0] == REVIEW]
    return not gone, gone


if __name__ == "__main__":
    sys.exit(run_all())
