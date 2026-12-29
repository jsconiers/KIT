#!/usr/bin/env python3
"""Low findings of the review of 27-Dec-2026, a case or more each: the connector guard's log when its settings break, a settings file of
the wrong shape, copies kept for undoing, the holding folder, the team inbox and a message to two Kits, kit-update with files of the
clone's own and a release that won't go, a restore that stops part-way and a ledger damaged before it, a model call interrupted, a
provider that fails oddly, a variable set to nothing, a tie between due fields, the caller's address, and a replay cut short.
Invented data in throwaway Kits; no network, no model.

Run: python3 tests/test_1912_lows.py"""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1912-lows-")).resolve()
os.environ["KIT_DIR"] = str(TMP / "none")
sys.path.insert(0, str(REPO / "shared"))
fails = []
POSIX = os.name != "nt"
ROOT = POSIX and os.geteuid() == 0                     # root reads and deletes what a mode forbids


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def case(what, fn):
    """One finding's checks: one that breaks is a failure of its own, and the rest still run."""
    try:
        fn()
    except Exception as e:  # noqa: BLE001 - said as a failure
        ok(False, f"{what}: the case ran to its end", f"{type(e).__name__}: {e}")


def env(home, **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith(("KIT_", "BACKUP_", "CLAUDE"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", **more)
    return e


def home(name):
    h = TMP / name
    (h / "Claude/Agents/kit/.install/shared/morning").mkdir(parents=True)
    return h, h / "Claude/Agents/kit"


def run(name, *a, e, stdin=""):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=120,
                       input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def tool(name):
    ld = importlib.machinery.SourceFileLoader(name.replace("-", "_") + "_1912", str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def guard():                                           # No. 9
    h, k = home("guard")
    conf, audit = h / "guard.json", h / "audit here"
    e = env(h, KIT_CONNECTOR_GUARD_CONFIG=str(conf))
    call = json.dumps({"tool_name": "mcp__jira__get_issue", "tool_use_id": "t1", "session_id": "s", "tool_input": {}, "tool_response": {"total": 3}})

    def rows(where):
        return [json.loads(x) for f in sorted(where.glob("connectors-*.jsonl")) for x in f.read_text(encoding="utf-8").splitlines()]
    conf.write_text(json.dumps({"audit_dir": str(audit), "allowed_servers": ["jira"]}))
    run("connector-guard", "pre", "gw", e=e, stdin=call)
    conf.write_text('{"audit_dir": ' + json.dumps(str(audit)) + ', "allowed_servers": ["jira"')
    r = run("connector-guard", "post", "gw", e=e, stdin=call)
    got = rows(audit)
    ok(len(got) == 2 and got[1]["event"] == "post" and got[1]["tool_use_id"] == "t1" and got[1]["result_total"] == 3 and "guard_error" in got[1] and "settings" in r[2],
       "the guard's settings broken after the call: its result is logged where they still say, and why", (got, r))
    run("connector-guard", "fail", "gw", e=e, stdin=call)
    run("connector-guard", "stop", "gw", e=e, stdin=call)
    ok([x["event"] for x in rows(audit)] == ["pre", "post", "post", "stop"], "a failed call and the end of the agent's run too", rows(audit))
    r = run("connector-guard", "pre", "gw", e=e, stdin=call)
    ok('"deny"' in r[1] and len(rows(audit)) == 4, "and the next call is still blocked", r)
    conf.unlink()
    run("connector-guard", "post", "gw", e=e, stdin=call)
    ok(len(rows(k / "audit")) == 1, "with no settings at all, it's in the usual folder", list(k.rglob("*.jsonl")))


def settings():                                        # No. 16
    import kit_permissions as kp
    h, k = home("perm")
    f = h / ".claude/settings.json"
    f.parent.mkdir()
    was, kp.HOME = kp.HOME, h
    try:
        for bad in ("[1, 2]", '"x"', '{"permissions": ["a"]}', '{"permissions": {"allow": 5}}', '{"permissions": {"allow": "Bash(x)"}}'):
            f.write_text(bad)
            r = run("kit-permissions", "explain", "morning", e=env(h))
            ok(r[0] == 0 and "Traceback" not in r[2] and "unreadable (not the shape of a settings file)" in r[1], f"kit-permissions explain says so of a settings file holding {bad}", r)
        f.write_text('{"permissions": {"allow": ["Bash(ls)", 7], "deny": null}}')
        ok([x for x, _ in kp.inherited(k)["allow"]] == ["Bash(ls)"], "a right one reads as it did")
        own = k / ".claude/settings.json"
        own.parent.mkdir()
        for bad in ('{"permissions": ["a"]}', '{"permissions": {"allow": 5}}'):
            own.write_text(bad)
            try:
                kp.chat_inherited(k)
                ok(False, "a chat job doesn't start on one")
            except kp.SettingsUnreadable:
                ok(True, "a chat job doesn't start on one")
    finally:
        kp.HOME = was


def undo():                                            # Nos. 19 and 21
    import kit_undo as ku
    h, k = home("undo")
    top = pathlib.Path(ku.folder(k))
    going = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        now = dt.datetime.now()
        stopped = subprocess.Popen([sys.executable, "-c", ""])
        stopped.wait()

        def copies(when, pid, age):
            d = top / f"{when:%Y%m%d-%H%M%S%f}-{pid}"
            d.mkdir(parents=True)
            (d / "0001").write_text("Zebulon was here")
            os.utime(d, (time.time() - age, time.time() - age))
            return d
        mine = copies(now + dt.timedelta(seconds=2), going.pid, 7 * 3600)     # begun with that program, and going for 7 hours by its folder
        reused = copies(now - dt.timedelta(hours=8), going.pid, 60)           # its number is another program's now
        gone = copies(now, stopped.pid, 60)
        ku.forget_orphans(["Zebulon"], kit=k)
        ok((mine / "0001").exists(), "a program still going keeps its copies, however long it has run")
        ok(not reused.exists(), "one whose number was given to another program since has ended")
        ok(not gone.exists(), "and so has one whose number is nobody's")
    finally:
        going.kill()
        going.wait()
    if ROOT or not POSIX:
        return
    shutil.rmtree(top)
    for n in (1, 2, 3):
        d = top / f"2026122{n}-101010000000-99999{n}"
        d.mkdir(parents=True)
        (d / "0001").write_text("x")
    os.chmod(d, 0o500)
    try:
        r = run("kit-undo", "forget", "all", e=env(h))
        ok(r[0] == 1 and "Dropped 2. 1 couldn't be deleted and is still in" in r[1] and d.exists(), "forget all counts only what's gone, and says what isn't", r)
    finally:
        os.chmod(d, 0o700)
    r = run("kit-undo", "forget", "all", e=env(h))
    ok(r[0] == 0 and r[1].strip() == "Dropped 1.", "and once it can go, it does", r)


def retention():                                       # No. 25
    h, k = home("ret")
    e = env(h)
    (k / "memory/context").mkdir(parents=True)
    (k / "briefs").mkdir()
    (k / "memory/context/retention.json").write_text(json.dumps({"rules": [{"name": "old", "root": "kit", "paths": ["briefs/*.md"], "older_than_days": 5, "action": "dispose"}]}))
    old = time.time() - 30 * 86400
    for words in ("first", "second", "third"):
        (k / "briefs/a.b.md").write_text(words)
        os.utime(k / "briefs/a.b.md", (old, old))
        run("kit-retention", "report", e=e)
        r = run("kit-retention", "dispose", "--yes", e=e)
    held = {p.name: p.read_text() for p in (k / ".install/retention-holding").rglob("a.b*")}
    ok(held == {"a.b.md": "first", "a.b-2.md": "second", "a.b-3.md": "third"}, "the same path disposed of again that day: every copy is kept", (held, r))
    if not ROOT and POSIX:
        for n in ("free", "shut"):
            (k / f"briefs/{n}.md").write_text("[orders] a note")
            os.utime(k / f"briefs/{n}.md", (old, old))
        (k / "memory/context/legal-holds.json").write_text('{"orders": {"since": "01-Dec-2026", "reason": "a matter"}}')
        os.chmod(k / "briefs/shut.md", 0)
        r = run("kit-retention", "report", e=e)
        ok("held      briefs/shut.md" in r[1] and "held      briefs/free.md" in r[1], "with a legal hold on, a file that can't be read counts as held", r)


def team():                                            # Nos. 57 and 59
    import kit_records as kr
    import kit_transport as kt
    schemas = kr.load_schemas()
    shared = TMP / "team"
    a, b = (kt.FolderTransport(shared, f"kit-{n}", "shared") for n in ("alpha", "bravo"))
    now = dt.datetime.now(dt.timezone.utc)

    def message(local, to, words="Which review is first?"):
        iso = lambda t: t.isoformat(timespec="seconds")  # noqa: E731
        return {"schema": "message", "schema_version": "1.0", "id": f"kit-alpha:message:{local}", "kit_id": "kit-alpha", "owner_role": "solutions architect",
                "project": "general", "created": iso(now), "updated": iso(now), "classification": "internal", "source": "kit:QUEUE.md",
                "body": {"kind": "info", "from_kit": "kit-alpha", "to": to, "subject": "Reviews", "text": words, "expires": iso(now + dt.timedelta(days=14))}}
    first = message("q-1", ["kit-bravo"])
    ok(not kr.validate(first, schemas), "(the made-up message is a right one)", kr.validate(first, schemas))
    a.send_message(first, schemas)
    (b.inbox_dir("kit-bravo") / "kit-alpha--message--q-0.json").mkdir()          # reads as an error whoever asks
    (b.inbox_dir("kit-bravo") / "kit-alpha--lesson--q-0--20261201T000000Z.json").mkdir()
    try:
        items, warnings = b.inbox(schemas)
    except OSError as e:
        items, warnings = [], [("", "", str(e))]
    ok([i["name"] for i in items] == ["kit-alpha--message--q-1.json"] and sum("can't be read" in w[2] for w in warnings) == 2,
       "one that can't be read is said, and the rest of the inbox is read", (items, warnings))
    clash = b.inbox_dir("kit-delta") / "kit-alpha--message--q-2.json"
    clash.parent.mkdir(parents=True)
    clash.write_text("another message")
    before = sorted(p for p in shared.rglob("*") if p.is_file())
    try:
        a.send_message(message("q-2", ["kit-charlie", "kit-delta"]), schemas)
        ok(False, "a clash is refused")
    except kt.TransportError as e:
        ok("nothing was sent" in str(e), "a clash is refused", e)
    ok(sorted(p for p in shared.rglob("*") if p.is_file()) == before, "and nothing was published or put in the other inbox")


def git(repo, *a):
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *a], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return r.stdout.strip()


def update():                                          # Nos. 63 and 66
    h, k = home("upd")
    hub, clone, side = h / "hub.git", h / "KIT", h / "side"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(hub)], check=True)
    clone.mkdir()
    git(clone, "init", "-q", "-b", "main")
    git(clone, "config", "core.autocrlf", "false")
    for n, words in (("VERSION", "1.0.0\n"), ("notes.txt", "one\n"), (".gitignore", "*.log\n"), ("Readme.md", "r\n"), ("old/x.txt", "x\n")):
        (clone / n).parent.mkdir(exist_ok=True)
        (clone / n).write_text(words)
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "one")
    git(clone, "remote", "add", "origin", str(hub))
    git(clone, "push", "-q", "origin", "main")
    subprocess.run(["git", "clone", "-q", str(hub), str(side)], check=True)
    (side / "added.txt").write_text("GitHub's\n")
    (side / "run.log").write_text("GitHub's\n")
    (side / "docs").mkdir()
    (side / "docs/a.txt").write_text("a\n")
    git(side, "mv", "Readme.md", "README.md")
    git(side, "rm", "-q", "old/x.txt")
    (side / "old").write_text("a file now\n")
    git(side, "add", "-Af")
    git(side, "commit", "-qm", "two")
    git(side, "push", "-q", "origin", "main")
    e = env(h, KIT_REPO=str(clone))
    (clone / "scratch.txt").write_text("mine\n")
    r = run("kit-update", e=e)
    ok(r[0] == 0 and "1 new commit(s) on GitHub" in r[1] and "1 file git doesn't have" in r[1] and "scratch.txt" in r[1], "a stray file in the clone doesn't stop it, and is named", r)
    for n in ("added.txt", "run.log", "docs", "old/mine.txt"):
        (clone / n).write_text("mine\n")
        r = run("kit-update", "--apply", "--yes", e=e)
        ok(r[0] == 1 and n in r[1] and "write over" in r[1] and (clone / n).read_text() == "mine\n" and git(clone, "log", "--format=%s") == "one",
           f"one the update would write over stops it ({n})", r)
        (clone / n).unlink()
    (clone / "notes.txt").write_text("edited\n")
    r = run("kit-update", e=e)
    ok(r[0] == 1 and "uncommitted changes" in r[1], "a change to a file git has still does", r)

    ku = tool("kit-update")
    ku.RELEASES = h / "releases"
    d = ku.RELEASES / "1.0.0-abc"
    (d / "shared").mkdir(parents=True)
    (d / "shared/a.py").write_text("x")
    (d / ku.MARKER).write_text('{"kept": "2026-01-01"}')
    real = ku.shutil.rmtree

    def part(p, **kw):                                 # a delete that takes what it can and stops at a folder
        for x in pathlib.Path(p).iterdir():
            if x.is_file():
                x.unlink()
        (pathlib.Path(p) / "stuck").mkdir(exist_ok=True)
    ku.shutil.rmtree = part
    try:
        ok(ku.remove_release(d) is False and [x for x, _ in ku.kept_releases()] == [d], "a release that won't all go is still known as Kit's")
    finally:
        ku.shutil.rmtree = real
    ok(ku.remove_release(d) and not d.exists(), "and goes the next time")


def backup():                                          # Nos. 81 and 82
    h, k = home("bak")
    e = env(h, BACKUP_DIR=str(h / "bk"), BACKUP_ENCRYPT="off", BACKUP_REHEARSE_DAYS="off", KIT_POWER="ac")
    (k / "QUEUE.md").write_text("# Queue\n\n## Pat\n- [ ] One\n")
    for n, words in (("trips/a.json", '{"trips": []}'), ("trips/b.json", '{"trips": [')):
        (k / n).parent.mkdir(exist_ok=True)
        (k / n).write_text(words)
    r = run("kit-backup", e=e)
    (k / "trips/b.json").unlink()
    r = run("kit-backup", "rehearse", e=e)
    ok(r[0] == 0 and "1 was already damaged when backed up and is gone from your Kit since" in r[1] and "trips/b.json" in r[1] and "came back unreadable" not in r[1],
       "a ledger damaged before the backup and deleted since isn't laid to the restore", r)
    (k / "trips/b.json").write_text('{"trips": []}')
    r = run("kit-backup", "rehearse", e=e)
    ok(r[0] == 1 and "1 ledger came back unreadable" in r[1], "one that reads now and not in the backup still fails it", r)

    kb = tool("kit-backup")
    archive = sorted((h / "bk").glob("kit-backup-*.tar.gz"))[-1]
    dest, real, n = h / "back here", kb.shutil.copy2, []

    def copy(src, target):
        n.append(target)
        if len(n) == 3:
            raise stop
        return real(src, target)
    for stop, why in ((OSError(28, "No space left on device"), "No space left on device"), (KeyboardInterrupt(), "you stopped it")):
        n.clear()
        kb.shutil.copy2 = copy
        try:
            kb.restore(str(archive), str(dest))
            said = ""
        except SystemExit as x:
            said = str(x.code)
        except BaseException as x:  # noqa: BLE001 - what the old one let through
            said = f"{type(x).__name__}"
        finally:
            kb.shutil.copy2 = real
        ok(why in said and "2 of " in said and str(dest) in said and "To start again" in said and ".partial" in said and sum(p.is_file() for p in dest.rglob("*")) == 2,
           f"a restore stopped part-way ({why}) says how far it got and how to start again, and leaves what's there", said)
        shutil.rmtree(dest)
    with contextlib.redirect_stdout(io.StringIO()):
        ok(kb.restore(str(archive), str(dest)) == 0 and (dest / "QUEUE.md").exists(), "and started again, it comes back whole")


def model_call():                                      # No. 92
    import kit_claude as kc
    spot = TMP / "calls"
    spot.mkdir()
    was = tempfile.tempdir, kc.subprocess.run, kc.budget_stopped, kc.environment
    seen = []

    def interrupted(cmd, stdout=None, **kw):
        stdout.write("half an answer")
        stdout.flush()
        seen.extend(spot.iterdir())
        raise KeyboardInterrupt
    tempfile.tempdir, kc.subprocess.run, kc.budget_stopped, kc.environment = str(spot), interrupted, lambda m: False, dict
    try:
        kc.ask_claude("x", mode="test")
        ok(False, "an interrupted call is interrupted")
    except KeyboardInterrupt:
        ok(len(seen) == 1 and not list(spot.iterdir()), "a model call interrupted leaves no output behind", (seen, list(spot.iterdir())))
    finally:
        tempfile.tempdir, kc.subprocess.run, kc.budget_stopped, kc.environment = was


def delegate():                                        # No. 93
    kd = tool("kit-delegate")
    noted = []

    class Client:
        def complete(self, *a, **kw):
            if odd:
                raise odd
            return type("R", (), {"text": "fine", "usage": {}})()
    kd.kit_models.load = lambda kit=None: {}
    kd.kit_models.resolve_dispatch = lambda cfg, **kw: {"provider": {}, "provider_name": "p", "model": "m", "profile": "fast"}
    kd.kit_secrets.resolve = lambda *a: None
    kd.kit_providers.client_for = lambda *a: Client()
    kd.kit_usage.record = lambda *a, rc=None, **kw: noted.append(rc)
    for odd in (KeyError("choices"), kd.kit_providers.ProviderError("down"), None):
        try:
            kd.delegate("fast", "x")
        except Exception:  # noqa: BLE001 - what's looked at is what was noted
            pass
    ok(noted == [1, 1, 0], "a provider that fails in any way is noted as a failure, and an answer as one", noted)


def mcp_env():                                         # No. 96
    me = tool("kit-mcp-env")
    me.kit_secrets.resolve = lambda provider, name="": me.kit_secrets.Credential("stored", "keychain")
    got = [me.server_env([("A", "A")], {"A": v})[0]["A"] for v in ("", "  ", "mine")]
    ok(got == ["stored", "stored", "mine"] and "set to nothing" in me.__doc__, "a variable set to nothing counts as not set, and the help says so", got)


def ppmx():                                            # Nos. 100 and 102
    from ppmx import actions
    from ppmx.config import Settings
    from ppmx.server_http import make_app
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from ppmx import actions as a\n"
            "a.pick = lambda t, role: (t['k'], ''); a.find_project = lambda *x: ({'id': 1}, ''); a.propose_one = lambda *x: x[5]\n"
            "ctx = type('C', (), {'rows': lambda s, kind, **k: [{'id': 1}] if kind == 'projects' else [{'k': k} for k in ('Zed', 'Due', 'Alpha', 'Zed', 'Due', 'Alpha')]})()\n"
            "act = [{'status': '', 'project': 'x'}]\nprint(a.propose(ctx, act, due_key=sys.argv[2])[0])")
    for due, want in (("Other", "Alpha"), ("Due", "Due")):
        got = {subprocess.run([sys.executable, "-c", code, str(REPO / "shared"), due], capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=str(n))).stdout.strip()
               for n in range(8)}
        ok(got == {want}, f"due fields used equally often: always the same one ({want})", got)
    ok(callable(actions.propose), "(the module is the one looked at)")

    def address(proxies, peer, forwarded):
        lines = []
        with contextlib.redirect_stderr(io.StringIO()) as err:
            app = make_app(Settings({"PPMX_BASE_URL": "https://example.com/@t/v1.0", "PPMX_TRUSTED_PROXIES": proxies}), log=lines.append)
        body = b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}'
        e = {"PATH_INFO": "/mcp", "REQUEST_METHOD": "POST", "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body),
             "REMOTE_ADDR": peer, "HTTP_X_PPMX_TOKEN": "made-up-token-1234567890"}
        if forwarded:
            e["HTTP_X_FORWARDED_FOR"] = forwarded
        app(e, lambda *a: None)
        said.append((lines[0], err.getvalue()))
        return lines[0]["ip"]
    said = []
    ok(address("", "203.0.113.9", "198.51.100.1") == "203.0.113.9", "with no proxy named, a caller's claim isn't believed", said)
    ok(address("10.0.0.0/8", "203.0.113.9", "198.51.100.1") == "203.0.113.9", "nor when it doesn't come from the proxy", said)
    ok(address("10.0.0.0/8", "10.1.2.3", "1.1.1.1, 198.51.100.7, 10.9.9.9") == "198.51.100.7", "from the proxy, the last address that isn't one, never what the caller wrote before it", said)
    ok(address("10.0.0.0/8", "10.1.2.3", "198.51.100.7, nonsense") == "10.1.2.3" and address("10.0.0.0/8", "10.1.2.3", "") == "10.1.2.3", "with nothing to go by, the proxy's own", said)
    ok(address("rubbish, 10.1.2.3", "10.1.2.3", "2001:db8::5") == "2001:db8::5" and "rubbish" in said[-1][1], "a name that isn't an address is said and trusts nobody", said[-1])
    ok("made-up-token" not in json.dumps([s[0] for s in said]) and said[0][0]["user"].startswith("u:") and len(said[0][0]["user"]) == 14, "the caller's token is only ever a short one-way hash", said[0])


def replay():                                          # Nos. 103, 105, and 107
    import kit_steps as ks
    if not shutil.which("zsh") or not POSIX:
        print("ok   skipped: no zsh here (run.sh needs it)")
        return
    h, k = home("rep")
    sh = k / ".install/platform/mac/morning/run.sh"
    sh.parent.mkdir(parents=True)
    sh.write_bytes((f'[ -n "$FAKE_KILL" ] && NOT="audit"\nfor s in ${{=KIT_REPLAY_SHELL}}; do [ "$s" = "$NOT" ] && kill -9 $$; [ "$s" = budget ] && continue\n'
                  f'"{sys.executable}" "{REPO}/shared/kit_steps.py" add --kit "$KIT_DIR" --mode $KIT_REPLAY_RUN --date $KIT_REPLAY_DATE --step $s --status ok --replay; done\n'
                  f'[ -n "$KIT_REPLAY_RESEND" ] && "{sys.executable}" "{REPO}/shared/kit_steps.py" add --kit "$KIT_DIR" --mode $KIT_REPLAY_RUN --date $KIT_REPLAY_DATE '
                  '--step delivery --status delivered --replay\nexit 0\n').encode("utf-8"))      # zsh takes no \r\n, whatever this computer writes
    b, today = k / "briefs", dt.date.today()
    b.mkdir()
    day = today.isoformat()
    for s in ("health", "audit", "connectors", "budget"):
        ks.add(k, day, "morning", s, "failed")
    r = run("kit-replay", "--yes", e=env(h, FAKE_KILL="1"))
    note = b / f"{day}-replay-note.md"
    ok(r[0] == 1 and "audit" in r[1].split("...", 1)[1] and "connectors       no result" in r[1] and "budget  " not in r[1], "a replay killed part-way names the steps it never got to, and fails", r)
    ok(not (b / f"{day}.md").exists() and note.exists() and "- connectors: no result" in note.read_text() and note.name in r[1], "with no brief that day, the note is kept apart and none is made", (r, list(b.iterdir())))
    (b / f"{day}.md").write_text("# Brief\n")
    r = run("kit-replay", "--yes", e=env(h))
    ok(r[0] == 0 and "no result" not in r[1] and "## Replayed" in (b / f"{day}.md").read_text(), "run to its end, it goes in the brief", r)

    y = today - dt.timedelta(days=1)
    unsent = b / "unsent-morning.txt"
    unsent.write_text("Kit: the text\n")               # its date is today's: someone opened it and saved it
    ks.add(k, y.isoformat(), "morning", "delivery", "failed", "kept in briefs/unsent-morning.txt")
    ks.add(k, day, "morning", "delivery", "failed", "kept in briefs/unsent-morning.txt")
    r = run("kit-replay", "yesterday", "--resend", e=env(h))
    ok(r[0] == 2 and "is from " + today.strftime("%d-%b-%Y") in r[2], "a text a later run's failure replaced is refused", r)
    ks.record_path(k, day, "morning").unlink()
    ks.add(k, day, "morning", "health", "ok")
    r = run("kit-replay", "yesterday", "--resend", e=env(h))
    ok(r[0] == 2, "nor is it sent when today's run was cut off before it could say", r)
    ks.record_path(k, day, "morning").unlink()
    r = run("kit-replay", "yesterday", "--resend", e=env(h))
    ok(r[0] == 0 and "delivered" in r[1], "a kept text that was edited since goes by the day the run wrote down", r)
    receipt = b / "unsent-morning.receipt.json"
    receipt.write_text(json.dumps({"mode": "morning", "date": day, "sides": {}}))
    ks.add(k, y.isoformat(), "morning", "delivery", "failed")
    r = run("kit-replay", "yesterday", "--resend", e=env(h))
    ok(r[0] == 2 and "is from " + today.strftime("%d-%b-%Y") in r[2], "and by its receipt's date when it has one", r)


try:
    for fn in (guard, settings, undo, retention, team, update, backup, model_call, delegate, mcp_env, ppmx, replay):
        case(fn.__name__, fn)
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
