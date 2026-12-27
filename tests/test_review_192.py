#!/usr/bin/env python3
"""The findings of the 1.9.2 review, one case each: a small invented input, and what should come of it."""
import json, pathlib, re, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import review_cases
from review_cases import Kit, case, missing, run_all

REVIEW = "1.9.2"


def ev(title, start, end, **more):
    return dict(title=title, start="2026-12-" + start, end="2026-12-" + end, **more)


def touch(k, *actions, session=""):
    """A command of Kit's that does what ACTIONS say, watched by its undo."""
    return k.code("import kit_undo, kit_save, os, subprocess\nkit_undo.watch()\n" + "\n".join(actions) + "\n", **({"CLAUDE_CODE_SESSION_ID": session} if session else {}))


def write(p, text):
    return f"open({str(p)!r}, 'w').write({text!r})"


OTHER = "subprocess.run([__import__('sys').executable, '-c', 'import sys; open(sys.argv[1], \"w\").write(sys.argv[2])', {0!r}, {1!r}])"   # another program's write


@case("S02", "Private command values in support archives")
def _():
    r = Kit().code("import kit_invent as i, kit_support as s\ninv = i.Inventor(i.words_of('the alex green light'), [], 1)\ninv.learn(['Alex Green'])\n"
                   "print(s.made_args(['--at', 'Alex Green', '--at=Alex Green'], inv, ''))")
    return r[0] == 0 and "Alex" not in r[1] and "Green" not in r[1] and "--at" in r[1], r


@case("N12", "Starting a queue timer without the delivered proposal")
def _():
    r = Kit().code("""m = cmd('kit-queue')
import datetime as dt
m.q.today = lambda: dt.date(2026, 12, 21)
(m.q.KIT / 'briefs/2026-12-21.md').write_text('H1 and H2 proposed')
m.went = lambda mode: ({'all'}, '2026-12-21T09')
m.sides_ids = lambda mode: {'all': [GOT]}
S = {'staged': {'k': {'title': 'T', 'id': 'H1', 'run': 'morning', 'at': '2026-12-21T08'}}, 'proposed': {}}
m.load_auto = lambda: S
m.save_auto = lambda s: None
GOT = 'H2'
print(m.promote('morning'))
GOT = 'H1'
print(m.promote('morning'))""")
    return r[1].split() == ["0", "1"], r


@case("R13", "Sent-text logging during expiry")
def _():
    k = Kit()
    p = k.put(".install/textback/sent-texts.jsonl", json.dumps({"t": int(time.time()), "source": "x", "text": "KEEPME"}) + "\n")
    r = k.code("""import kit_texts, pathlib
o, n = pathlib.Path.read_text, [0]
def once(self, *a, **kw):
    if self.name == 'sent-texts.jsonl' and not n[0]:
        n[0] = 1
        raise OSError('busy')
    return o(self, *a, **kw)
pathlib.Path.read_text = once
kit_texts.log_text('second')""")
    now = p.read_text(encoding="utf-8")
    return now.count("KEEPME") == 1 and now.count("second") <= 1, (r, now)


@case("S04", "Crediting a call to the wrong contact")
def _():
    r = Kit().code("m = cmd('kit-touch')\nd = {'people': [{'name': 'Alex Greenson'}]}\nprint(m.find(d, 'Alex Green', False))\nprint(m.find(d, 'alex greenson', False)['name'])")
    return "Greenson" not in r[1].split("\n")[0] and "Alex Greenson" in r[1], r


@case("S05", "Finding an uninterrupted opening")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **One** [unbroken 2 h] (firm) due 21-Dec-2026\n- [ ] **Two** [unbroken 2 h] (firm) due 21-Dec-2026\n")
    # Each meeting has people in it, and each profile is asked (1.9.9). With nobody else in it, the work profile reads a meeting as
    # time you set aside yourself, and the day as open; Windows starts in that profile, so the case failed there for that alone.
    f = k.put("c.json", [ev("Full", "21T07:00", "21T20:30", attendees=3), ev("Late", "22T11:00", "22T21:00", attendees=3)]
              + [ev("F", f"{d}T06:00", f"{d}T21:30", attendees=3) for d in range(23, 29)])
    got = [k.run("kit-meetload", "fit", "--json", f, "--profile", who) for who in ("personal", "work")]
    return all(r[1].count("Tue 22-Dec has it from") == 1 for r in got), got


@case("S07", "One attendance confirmation covering two meetings")
def _():
    k = Kit()
    k.now = "2026-12-21T12:30:00"
    one = "BEGIN:VEVENT\r\nUID:1\r\nDTSTART:20261214T090000\r\nDTEND:20261214T100000\r\nRRULE:FREQ=WEEKLY\r\nSUMMARY:Board\r\nEND:VEVENT\r\n"
    two = "BEGIN:VEVENT\r\nUID:2\r\nDTSTART:20261221T160000\r\nDTEND:20261221T170000\r\nSUMMARY:Board\r\nEND:VEVENT\r\n"
    f = k.put("c.ics", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + one + two + "END:VCALENDAR\r\n")
    r = k.code(f"""m = cmd('kit-meetprep')
import datetime as dt
m.quorum_rules = lambda x: ({{'board': [(1, ['ciso'])]}}, {{}}, {{(dt.date(2026, 12, 21), '', 'board'): ['ciso']}})
class A: json = None; from_config = False; ics = {str(f)!r}; days = 1; brief = False; json_out = True
m.cmd_quorum(A)""")
    return '"ready": false' in r[1] and '"ready": true' not in r[1], r


@case("S08", "Fitting errands across separate openings")
def _():
    k = Kit()
    k.run("kit-errands", "place", "add", "Shop", "--hours", "Mon-Fri 9:00-10:00, 12:00-13:00")
    for what in ("one", "two"):
        k.run("kit-errands", "add", what, "--at", "Shop", "--minutes", "40")
    r = k.run("kit-errands", "plan", "--from", "08:00")
    return r[1].count("Shop") >= 2 and re.search(r"\b9:00|09:00", r[1]) and re.search(r"12:00", r[1]), r


@case("S12", "Comparing reproduced failures")
def _():
    r = Kit().code("import kit_support as s, kit_invent as i\nsay = lambda a, b: print(s.outcome({'exit': 1, 'err': '', 'out': a}, {'exit': 1, 'err': '', 'out': b}, i.Inventor(['missing', 'owner', 'bad', 'date']))['same'])\n"
                   "say('missing owner', 'bad: date!')\nsay('missing owner', 'missing owner')")
    return r[1].split() == ["False", "True"], r


@case("S13", "Keeping one queue item hides a second one")
def _():
    r = Kit().code("import kit_queue as q\nL = ['# Q', '## Pat', '- [ ] **T** note (5+2)*4', '- [ ] **T** note (5+2*4)']\nprint(len({q.row_identity(L, o)['core'] for o in q.open_items(L)}))")
    return r[1].strip() == "2", r


@case("N22", "Expired sent texts reach backups through undo")
def _():
    k = Kit()
    k.put(".install/textback/sent-texts.jsonl", json.dumps({"t": int(time.time()) - 60 * 86400, "source": "x", "text": "ZEBRAMARK"}) + "\n")
    r = touch(k, "import kit_texts", "kit_texts.expire()")
    skip = k.code("print('.install/undo' in cmd('kit-backup').SKIP_DIRS)")
    return not k.holds("ZEBRAMARK") and "True" in skip[1], (r, k.holds("ZEBRAMARK"), skip)


@case("T01", "Record cleanup ignores project holds")
def _():
    out = []
    for hold in ('{"DEMO":{}}', "{bad", '\ufeff{"all":{}}'):
        k = Kit()
        p = k.put("answers-asked.json", {"asked": [{"on": "2024-01-01", "q": "[DEMO] text", "project": "DEMO"}]})
        k.put("memory/context/legal-holds.json", hold)
        k.run("kit-retention", "sweep")
        out.append((k.run("kit-retention", "sweep", "1", "--yes"), "[DEMO]" in p.read_text(encoding="utf-8")))
    return all(there for _r, there in out), out


@case("T02", "The selected retention action can change after review")
def _():
    k = Kit()
    k.put("lent.json", {"things": [{"done": "2024-01-01", "what": "a"}]})
    later = k.put("threads/later.json", {"rows": [{"done": "2024-01-01", "what": "b"}]})
    k.run("kit-retention", "sweep")
    k.put("lent.json", {"things": []})
    r = k.run("kit-retention", "sweep", "1", "--yes")
    return '"b"' in later.read_text(encoding="utf-8"), r


@case("T03", "Rollback can remove a working file when a backup is lost")
def _():
    out = []
    for harm in ("c.unlink()", "c.write_text('garbage')"):
        k = Kit()
        out.append(k.code(f"""import kit_targeted as kt, pathlib
K = pathlib.Path({str(k.kit)!r}); f = K / '.install/x.py'; f.write_text('old')
d = kt.apply([{{'path': 'x', 'to': str(f), 'kind': 'package', 'had': kt.sha(b'old'), 'new': b'new', 'exec': False, 'what': 'copy', 'why': ''}}], K)
c = next((K / kt.BACKUPS / d['backup']).glob('0*')); {harm}
try: kt.put_back(K)
except (Exception, SystemExit): pass
print(f.read_text() if f.exists() else 'GONE')"""))
    return all(r[1].strip().endswith("new") for r in out), out


@case("T04", "Undo can reverse another writer's completed change")
def _():
    k = Kit()
    f = k.put("note.md", "A")
    touch(k, write(f, "B"), OTHER.format(str(f), "C"))
    r = k.run("kit-undo", "last", "--yes")
    return f.read_text() == "C", (f.read_text(), r)


@case("U01", "Undoing a session can erase an edit made in between")
def _():
    k = Kit()
    f = k.put("note.md", "A")
    touch(k, write(f, "B"), session="s1")
    f.write_text("B plus the owner's own edit")
    time.sleep(0.05)
    touch(k, write(f, "D"), session="s1")
    k.run("kit-undo", "session", CLAUDE_CODE_SESSION_ID="s1")
    r = k.run("kit-undo", "session", "--yes", CLAUDE_CODE_SESSION_ID="s1")
    return f.read_text() != "A", (f.read_text(), r)


@case("U02", "What an undo puts back, however the writes fell")
def _():
    out = []
    for name, first, acts, want in (
            ("one write", "A", [write("F", "B")], "A"), ("two writes", "A", [write("F", "B"), "open('F', 'a').write('D')"], "A"),
            ("a whole-file save", "A", ["kit_save.text('F', 'B')"], "A"), ("a new file", None, [write("F", "B")], None),
            ("a new file, saved whole", None, ["kit_save.text('F', 'B')"], None), ("another program after it", "A", ["kit_save.text('F', 'B')", OTHER.format("F", "C")], "C"),
            ("another program between two", "A", ["kit_save.text('F', 'B')", OTHER.format("F", "C"), "kit_save.text('F', 'D')"], "D"),
            ("taken away", "A", ["os.remove('F')"], "A"), ("moved", "A", ["os.replace('F', 'F2')"], "A"),
            ("held open and added to", "A", ["g = open('F', 'w'); g.write('B'); g.flush()", "subprocess.run([__import__('sys').executable, '-c', ''])", "g.write('MORE'); g.close()"], "A")):
        k = Kit()
        f = k.kit / "n.md"
        if first is not None:
            f.write_text(first)
        r = touch(k, *[a.replace("'F2'", repr(str(f) + ".2")).replace("'F'", repr(str(f))) for a in acts])
        u = k.run("kit-undo", "last", "--yes")
        now = f.read_text() if f.exists() else None
        if now != want:
            out.append((name, now, want, r[2][-200:], u))
    return not out, out


@case("T05", "Rebuilding an offline day removes owner files")
def _():
    k = Kit()
    f = k.put("c.json", [])
    k.run("kit-offline", "make", "tomorrow", "--json", f)
    d = next((k.kit / "offline").glob("2*"))
    (d / "memo.txt").write_text("mine")
    r = k.run("kit-offline", "make", "tomorrow", "--json", f)
    return (d / "memo.txt").read_text() == "mine", r


CONSENT = """import pathlib
m = cmd('kit-signoff')
m.status = lambda p: (['ARB', 'Sec'], [{'document': 'D', 'latest': '1', 'latest_file': 'x', 'approved_latest_by': ['Sec'], 'approved_older_only': [], 'still_needed': ['ARB'],
                                      'latest_edited_since_approval': False, 'approved': False}])
m.read_ledger = lambda p: ([], [{'document': 'D', 'version': '1', 'role': 'Sec', 'sha256': 'a', 'how': '', 'evidence': ''}])
m.verdicts = lambda p: V
"""


@case("T06", "An unreadable review score can still permit consent")
def _():
    r = Kit().code(CONSENT + "V = {'unread': 'the scores are damaged'}\nprint(m.consent(pathlib.Path('/x/p'), 'ARB', []))")
    return "'consent': False" in r[1] and "'consent': True" not in r[1], r


@case("T09", "Announcement edits can target another announcement")
def _():
    # The lookup that every desk of that kind uses: a number is the one printed beside the row, never its place in the list.
    r = Kit().code("""import kit_desk as d
rows = [{'id': 2, 'what': 'Beta'}, {'id': 3, 'what': 'Gamma'}]
for n in ('2', '3', '1'):
    try: print(d.find(rows, n, 'what', 'notice')['what'])
    except d.Fail: print('refused')""")
    return r[1].split() == ["Beta", "Gamma", "refused"], r


@case("T10", "Update conflicts overwrite a newer side file")
def _():
    k = Kit()
    r = k.code(f"""import kit_targeted as kt, pathlib
K = pathlib.Path({str(k.kit)!r}); f = K / '.install/x.md'; f.write_text('mine'); n = K / '.install/x.md.new'; n.write_text('OWNER EDIT')
kt.apply([{{'path': 'x', 'to': str(f), 'kind': 'package', 'had': kt.sha(b'mine'), 'new': b'release', 'exec': False, 'what': 'clash', 'why': ''}}], K)
print(n.read_text(), f.read_text(), sorted(x.name for x in f.parent.glob('x.md*')))""")
    return r[1].startswith("OWNER EDIT mine") and "x.md.new2" in r[1], r


@case("T11", "A locally edited binary can vanish from the update plan")
def _():
    k = Kit()
    r = k.code(f"""import kit_targeted as kt, pathlib
K = pathlib.Path({str(k.kit)!r}); (K / '.install/shared/x.bin').write_bytes(b'\\0mine')
kt._git = lambda *a, **kw: b'M\\0shared/x.bin\\0'
kt.blob = lambda r, ref, p: b'\\0old' if ref == 'base' else b'\\0new'
print([x['what'] for x in kt.plan('/r', K, {str(k.home)!r}, 'base')])""")
    return "clash" in r[1], r


@case("T12", "One interrupted archive operation leaves two pending jobs")
def _():
    k = Kit()
    r = k.code(f"""import kit_job, json, pathlib
L = pathlib.Path({str(k.kit)!r}) / '.install/logs'; L.mkdir(parents=True, exist_ok=True); p = L / 'unsent-morning.job.json'
p.write_text(json.dumps({{'mode': 'morning', 'made': '2026-12-21T08:00:00', 'sides': {{'all': {{'state': 'failed', 'text': 'hi', 'brief': ''}}}}}}))
kit_job.left = lambda j: ['all']
o = pathlib.Path.unlink
def stuck(self, *a, **kw):
    if self == p: raise OSError('busy')
    return o(self, *a, **kw)
pathlib.Path.unlink = stuck
try: kit_job.set_aside(p)
except OSError: pass
print(len(list(L.glob('*.job.json'))))""")
    return r[1].strip() in ("0", "1"), r


@case("T13", "A retry can update another run's receipt")
def _():
    k = Kit()
    k.put(".install/logs/delivery-morning.json", {"date": "DATE", "mode": "morning", "job": "later", "at": "10:20",
                                                  "sides": {"all": {"state": "failed", "channels": {}, "proposals": ["H2"]}}})
    r = k.code(f"""import datetime as dt, json, pathlib, deliver
deliver.SHARED = pathlib.Path({str(k.kit)!r}) / '.install/shared'
t = dt.date.today().isoformat(); p = pathlib.Path({str(k.kit)!r}) / '.install/logs/delivery-morning.json'
d = json.loads(p.read_text()); d['date'] = t; p.write_text(json.dumps(d))
deliver.later({{'id': 'early', 'mode': 'morning', 'made': t + 'T08:01:00', 'sides': {{'all': {{'state': 'sent', 'text': 'H5 is proposed', 'brief': ''}}}}}}, {{'all': {{'x/imessage': 'sent'}}}})
print(p.read_text())""")
    return '"H2"' in r[1] and "H5" not in r[1] and '"failed"' in r[1], r


@case("T14", "Undo numbers can move between preview and approval")
def _():
    k = Kit()
    a, b = k.put("old.txt", "1"), k.put("new.txt", "1")
    touch(k, write(a, "2"))
    k.run("kit-undo", "U1")
    time.sleep(0.05)
    touch(k, write(b, "2"))
    r = k.run("kit-undo", "U1", "--yes")
    return b.read_text() == "2", r


@case("T15", "The privacy map can report a false history result")
def _():
    k = Kit()
    (k.kit / ".git").mkdir()
    r = k.code(f"""import kit_privacy as p, pathlib
K = pathlib.Path({str(k.kit)!r})
print(p._ignored(K, ['threads']))
class R: stdout = b'a/b/x/demo.txt\\0'; returncode = 0
p.subprocess.run = lambda *a, **kw: R
print(p._ignored(K, ['a/b/y']))""")
    a, b = (r[1].split("\n") + ["", ""])[:2]
    return r[0] == 0 and "left out" not in a and "in history" not in b, r


@case("T16", "Conversation restrictions can miss an attendee")
def _():
    r = Kit().code("""m = cmd('kit-touch')
d = {'people': [], 'topics': [{'name': 'Alex Green', 'what': 'secret', 'alone': False, 'not_with': ['Casey Blue'], 'work': False},
                              {'name': 'Alex Green', 'what': 'solo', 'alone': True, 'not_with': [], 'work': False}]}
print([x[2] for x in m.topics_for(d, [{'title': 'Alex Green check-in', 'start': '2026-12-21T10:00', 'attendees': ['Alex Green', 'Casey Blue', 'Pat']}])])
print([x[2] for x in m.topics_for(d, [{'title': 'Alex Green check-in', 'start': '2026-12-21T10:00', 'attendees': ['Alex Green', 'Pat']}])])""")
    return r[0] == 0 and "secret" not in r[1].split("\n")[0] and "solo" not in r[1].split("\n")[0], r


@case("T17", "Document approval can disagree with the current file")
def _():
    k = Kit()
    r = k.code(f"""import pathlib
m = cmd('kit-signoff'); p = pathlib.Path({str(k.kit)!r}) / 'pj'; p.mkdir()
row = lambda s: dict(date='21-Dec-2026', document='Design', version='1', role='ARB', how='', evidence='', sha256=s, file='x')
m.read_ledger = lambda q: (['ARB'], [row('a' * 64)]); print(m.status(p)[1][0]['approved'])
f = p / 'Design-v1.md'; f.write_text('now'); m.read_ledger = lambda q: (['ARB'], [row('a' * 64)]); print(m.status(p)[1][0]['approved'])
m.read_ledger = lambda q: (['ARB'], [row('a' * 64), row(m.sha256(f))]); d = m.status(p)[1][0]; print(d['approved'], d['latest_edited_since_approval'])""")
    return r[1].split() == ["False", "False", "True", "False"], r


@case("T18", "An unavailable calendar can look like an empty day")
def _():
    k = Kit()
    f = k.put("cal.py", "import sys\nsys.exit('no')\n")
    k.put(".install/shared/morning/config", f'CALENDAR_JSON_CMD="{sys.executable} {f}"\n')
    r = k.code("""m = cmd('kit-meetprep')
m.quorum_rules = lambda x: ({'review board': [(1, ['CISO'])]}, {}, {})
class A: json = None; from_config = True; ics = None; days = 7; brief = False; json_out = True
print('exit', m.cmd_quorum(A))""")
    return "exit 0" not in r[1], r


@case("T19", "Some support datasets can exhaust all replacement numbers")
def _():
    t = time.time()
    r = Kit().code("import kit_invent as i, random\ntry: i._distinct(random.Random(1), 4, 4501, {str(x) for x in range(1000, 5501)}); print('gave some')\nexcept i.Crowded: print('said so')")
    return "said so" in r[1] and time.time() - t < 30, r   # stopwatch: the finding is that it never ended; half a minute is far more than it takes now


@case("T20", "An unrelated guard hides an extension compatibility error")
def _():
    k = Kit()
    out = []
    for extra in ("", "def b(o):\n    return hasattr(o, 'gone')\n", "def c(kit_x):\n    return kit_x\n"):
        out.append(k.code(f"""import ast, kit_extensions as e
class M: names = {{'here'}}; open = False; calls = {{}}
class R:
    commands = {{}}
    def module(self, n): return M if n == 'kit_x' else None
    def __getattr__(self, n): return lambda *a, **kw: None
print(e.python_file(R(), ast.parse({'import kit_x' + chr(10) + 'def a():' + chr(10) + '    return kit_x.gone(1)' + chr(10) + extra!r}), set()))"""))
    return all("gone" in r[1] for r in out), out


@case("T21", "An empty first table cell can change the spoken meaning")
def _():
    r = Kit().code("import datetime as dt, re, kit_readable as r\nfor row in ('| | Backup | 29-Dec |', '|| Backup | 29-Dec |'):\n    h = r.page('| Owner | Task | Due |\\n|---|---|---|\\n' + row + '\\n', dt.date(2026, 12, 21))\n"
                   "    print(re.findall('<li>.*?</li>', h)[-1])")
    return "Owner: Backup" not in r[1] and r[1].count("Backup") == 2, r


@case("T27", "The gap finder can offer time inside a meeting")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Long thing** (90 min)\n")
    r = k.run("kit-meetload", "gap", "--json", k.put("c.json", [ev("Now", "21T08:30", "21T11:00")]), "--as-json")
    got = json.loads(r[1] or "{}")
    return got.get("from", "")[-5:] >= "11:00" or got.get("minutes") == 0, r


@case("T28", "Undated tasks can bypass an uninterrupted minimum")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Deep work** (10 min) [unbroken 90 min]\n")
    r = k.run("kit-meetload", "gap", "--minutes", "15")
    return "Deep work" not in r[1], r


def cmdb(k, sub, text, *more):
    lib = k.home / "lib/artifacts"
    lib.mkdir(parents=True, exist_ok=True)
    k.put("memory/context/library.md", f"**Library root:** `{lib.parent}`\n")
    return k.run("kit-cmdb", "domains", sub, k.put("d.csv", text), *more)


@case("T33", "An owner-name column can collapse several domains")
def _():
    out = []
    for text in ("Owner Name,Domain,DCs\nOps,corp.example.com,2\nWeb,lab.example.com,5\n", "Domain,DCs,Owner Name\ncorp.example.com,2,Ops\nlab.example.com,5,Web\n"):
        k = Kit()
        out.append((cmdb(k, "from", text), k.run("kit-cmdb", "domains")[1]))
    same = {re.sub(r", from .*", "", o) for _r, o in out}
    return all("corp.example.com: Ops" in o and "lab.example.com: Web" in o for _r, o in out) and len(same) == 1, out


@case("T34", "A rejected domain import can leave partial changes")
def _():
    k = Kit()
    out = [cmdb(k, "from", t) for t in ("Domain,Owner,DCs\ncorp.example.com,Ops,2\nlab.example.com,Ops,many\n", "Domain,Owner\ncorp.example.com,Ops\ncorp.example.com,Web\n",
                                        "Region,Owner\nEast,Ops\n")]
    return all(r[0] != 0 for r in out) and "from d.csv" not in k.run("kit-cmdb", "domains")[1], out


def drawn(k, *cells):
    rows = "".join(f'<mxCell id="{n}" value="{c}" vertex="1" parent="1"><mxGeometry x="{n * 200}" y="0" width="120" height="60" as="geometry"/></mxCell>' for n, c in enumerate(cells, 2))
    return k.put("d.drawio", f'<mxfile><diagram name="P"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{rows}</root></mxGraphModel></diagram></mxfile>')


@case("T35", "Diagram comparison can miss a site difference")
def _():
    k = Kit()
    f = k.put("i.csv", "Name,Site\nOrders database,Toledo\n")
    a = k.run("kit-cmdb", "diagram", drawn(k, "Orders database&lt;br&gt;Dayton"), "--export", f)
    b = k.run("kit-cmdb", "diagram", drawn(k, "Orders database&lt;br&gt;Active, Primary"), "--export", f)
    return a[0] == 1 and "Dayton" in a[1] and "Toledo" in a[1] and b[0] == 0, (a, b)


@case("T36", "Repeated titles can make book inventory negative")
def _():
    r = Kit().code("""import kit_author_stock as s
s.books = lambda: []; s.find_book = lambda b, t: {'title': 'Sample Title'}
D = {'stock': {}, 'tables': [{'name': 'Fair', 'date': '2026-12-21', 'bring': [['Sample Title', 5, 15.0]], 'pay': '', 'sold': [], 'follow': []}]}
n = [5]
s.sales = lambda: D; s._left = lambda d, t: {'left': n[0]}; s.save_sales = lambda d: None; s.table_line = lambda t: 'x'
def move(d, t, k, q, **kw): n[0] -= q
s._move = move
try: s.cmd_table(['Fair', '--sold', 'Sample=3; Sample Title=3'])
except s.Fail: print('refused', n[0], D['tables'][0]['sold'])
s.cmd_table(['Fair', '--sold', 'Sample=3; Sample Title=2']); print('left', n[0])""")
    return "refused 5 []" in r[1] and "left 0" in r[1], r


@case("T37", "Rollback leaves a broken link for a new command")
def _():
    k = Kit()
    r = k.code(f"""import kit_targeted as kt, os, pathlib
K, H = pathlib.Path({str(k.kit)!r}), pathlib.Path({str(k.home)!r}); f = K / '.install/shared/bin/kit-example'
d = kt.apply([{{'path': 'x', 'to': str(f), 'kind': 'package', 'had': None, 'new': b'#!x', 'exec': True, 'what': 'copy', 'why': 'new'}}], K)
kt.links(K, H, ['kit-example'], d['backup']); l = H / '.local/bin/kit-example'; print(os.path.lexists(l))
kt.put_back(K); print(os.path.lexists(l))""")
    return r[1].split()[-1:] == ["False"], r


@case("T38", "Example reduction can finish without testing another list")
def _():
    r = Kit().code("import json, kit_support as s\nsay = lambda got: print(json.loads(got[0]['a.json']))\nsay(s.smallest({'a.json': json.dumps({'a': [1, 2, 3], 'b': [8, 9]})}, lambda f: json.loads(f['a.json'])['a'] == [1, 2, 3]))\n"
                   "say(s.smallest({'a.json': json.dumps({'a': [1], 'b': [8]})}, lambda f: True))")
    return r[1].split("\n")[:2] == ["{'a': [1, 2, 3], 'b': []}", "{'a': [], 'b': []}"], r


@case("T39", "A personal conversation topic can hide a work topic")
def _():
    r = Kit().code("""m = cmd('kit-touch')
t = lambda what, work: {'name': 'Alex Green', 'what': what, 'alone': False, 'not_with': [], 'work': work}
m.load = lambda: {'people': [], 'topics': [t('budget', True), t('lunch', False)]}
m.calendar_events = lambda a, b: [{'title': 'Alex Green', 'start': '2026-12-21T10:00', 'attendees': 2}]
m.calls_due = lambda d: []
m.cmd_brief([])""")
    lines = [x for x in r[1].split("\n") if "budget" in x or "lunch" in x]
    return len(lines) == 2 and "[work]" in lines["budget" in lines[1]] and "[work]" not in lines["lunch" in lines[1]], r


@case("T40", "A short gap can break JSON output")
def _():
    r = Kit().run("kit-meetload", "gap", "--minutes", "5", "--as-json")
    return r[0] == 0 and isinstance(json.loads(r[1]), dict), r


@case("T41", "A chain of close starts hides a scheduling conflict")
def _():
    r = Kit().code("import kit_schedule as s\nd = s.WEEK[0]\nj = lambda n, at: {'name': n, 'times': [{'at': at, 'days': [d]}]}\nprint(s.clashes([j('a', '10:00'), j('b', '10:04'), j('c', '10:07')]))")
    return "'b'" in r[1] and "'c'" in r[1], r


@case("LIST", "Every finding of the review has a case that can be run again")
def _():
    gone = [x for x in missing() if x[0] == REVIEW]
    return not gone and len(review_cases.CASES) > 40, gone


if __name__ == "__main__":
    sys.exit(run_all())
