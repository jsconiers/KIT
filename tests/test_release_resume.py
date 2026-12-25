#!/usr/bin/env python3
"""Tests kit-release's one release plan that can resume (1.8.41): the destination is resolved once and the release is
made in the same repository as the branch and the tag (gh gets --repo); release-VERSION.json records the destination,
the refs, and each step's result; a publish that stopped part way picks up where it stopped, doing only the missing
steps, and finishes a draft an upload left behind; a tag on the remote at another commit, a remote gh can't name, a
push or scan command with a remote other than origin, and a record for another destination all stop it with nothing
pushed. The remote looks like GitHub (ssh://github.com/acme/kit.git) but a stand-in ssh serves it from a bare
repository here, and a stand-in gh keeps its releases in a file. python3 tests/test_release_resume.py"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-resume-"))
R = TMP / "KIT"
REMOTE = TMP / "remote.git"
MIRROR = TMP / "mirror.git"
OTHER = TMP / "other.git"
BIN = TMP / "bin"
GHLOG = TMP / "gh.log"
GHSTATE = TMP / "gh.json"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:2500])


BIN.mkdir()
fake_ssh = BIN / "fake-ssh"
fake_ssh.write_text(
    "#!/usr/bin/env python3\n"
    "import json, os, shlex, sys\n"
    "cmd = shlex.split(sys.argv[-1])\n"
    "where = json.loads(os.environ['FAKE_SSH_MAP'])[cmd[1].lstrip('/')]\n"
    "os.execvp('git', ['git', cmd[0][4:], where])\n")
gh = BIN / "gh"
gh.write_text(r'''#!/usr/bin/env python3
import hashlib, json, os, pathlib, sys
args = sys.argv[1:]
with open(os.environ["GH_LOG"], "a") as f:
    f.write(" ".join(os.path.basename(a) if os.path.isfile(a) else a for a in args) + "\n")
state = pathlib.Path(os.environ["GH_STATE"])
st = json.loads(state.read_text()) if state.exists() else {}
if args[0] == "api":
    n = pathlib.Path(os.environ["GH_STATE"] + ".checks")
    turn = int(n.read_text()) if n.exists() else 0
    n.write_text(str(turn + 1))
    plan = os.environ.get("GH_CHECKS", "").split(",")
    now = plan[min(turn, len(plan) - 1)]
    runs = [] if now == "none" else [{"name": "checks", "status": "completed", "conclusion": "success"}, {
        "name": "windows", "status": "in_progress" if now == "running" else "completed",
        "conclusion": {"running": None, "bad": "failure"}.get(now, "success")}]
    print(json.dumps({"total_count": len(runs), "check_runs": runs}))
    sys.exit(0)
repo = None
if "--repo" in args:
    i = args.index("--repo")
    repo = args[i + 1]
    del args[i:i + 2]
if os.environ.get("GH_WANT_REPO") and repo != os.environ["GH_WANT_REPO"]:
    print(f"wrong repository: {repo}", file=sys.stderr)
    sys.exit(4)
fail = os.environ.get("GH_FAIL", "")
key = f"{repo}:{args[2]}" if len(args) > 2 else ""
files = []
for a in args[3:]:
    if a.startswith("--"):
        break
    files.append(a)
def asset(path):
    b = open(path, "rb").read()
    return {"size": len(b), "sha": hashlib.sha256(b).hexdigest(), "data": b.hex()}
def body():
    return open(args[args.index("--notes-file") + 1]).read() if "--notes-file" in args else None
def save():
    state.write_text(json.dumps(st))
if args[:2] == ["release", "view"]:
    if key not in st:
        print("release not found", file=sys.stderr)
        sys.exit(1)
    kept = st[key]["assets"]
    print(json.dumps({"isDraft": st[key]["draft"], "body": st[key].get("body", ""), "assets": [dict(
        {"name": n, "size": a["size"]}, **({} if os.environ.get("GH_NO_DIGEST") else {"digest": "sha256:" + a["sha"]}))
        for n, a in kept.items()]}))
    sys.exit(0)
if args[:2] == ["release", "download"] and key in st:
    a = st[key]["assets"][args[args.index("--pattern") + 1]]
    with open(os.path.join(args[args.index("--dir") + 1], args[args.index("--pattern") + 1]), "wb") as f:
        f.write(bytes.fromhex(a["data"]))
    sys.exit(0)
if args[:2] == ["release", "create"]:
    if fail == "create":
        print("HTTP 502: upload failed (https://user" + ":hidden" + "@github.com)", file=sys.stderr)
        sys.exit(1)
    st[key] = {"draft": True, "assets": {}, "body": body()}
    for n, f in enumerate(files):
        if fail == "partial" and n == 1:
            save()
            print("HTTP 502: upload of the second file failed; cleaning up the draft failed", file=sys.stderr)
            sys.exit(1)
        st[key]["assets"][os.path.basename(f)] = asset(f) if fail != "badupload" else dict(asset(f), sha="0" * 64)
    st[key]["draft"] = False
    save()
    print(f"https://github.com/{repo}/releases/tag/{args[2]}")
    sys.exit(0)
if args[:2] == ["release", "upload"] and key in st:
    for f in files:
        st[key]["assets"][os.path.basename(f)] = asset(f) if fail != "badupload" else dict(asset(f), sha="0" * 64)
    save()
    sys.exit(0)
if args[:2] == ["release", "edit"] and key in st:
    if body() is not None:
        st[key]["body"] = body()
    if "--draft=false" in args:
        st[key]["draft"] = False
    save()
    sys.exit(0)
sys.exit(3)
''')
for f in (fake_ssh, gh):
    f.chmod(f.stat().st_mode | stat.S_IEXEC)

ENV = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="kit-test", GIT_COMMITTER_NAME="Test",
           GIT_COMMITTER_EMAIL="kit-test", PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1", HOME=str(TMP),
           KIT_DIR=str(TMP / "nokit"), KIT_ID="kit-test", PATH=f"{BIN}{os.pathsep}{os.environ['PATH']}",
           GH_LOG=str(GHLOG), GH_STATE=str(GHSTATE), GH_WANT_REPO="acme/kit",
           GIT_SSH_COMMAND=f'"{sys.executable}" "{fake_ssh}"', GIT_SSH_VARIANT="simple",
           FAKE_SSH_MAP=json.dumps({"acme/kit.git": str(REMOTE), "acme/mirror.git": str(MIRROR),
                                    "someone/kit.git": str(OTHER)}))
for k in ("RELEASE_SCAN_CMD", "RELEASE_PUSH_CMD", "RELEASE_SCAN_PATTERNS", "RELEASE_CLAIMS", "RELEASE_CLAIMS_DIR",
          "GH_FAIL", "GIT_ASKPASS", "SSH_ASKPASS", "GITHUB_TOKEN", "GH_TOKEN", "GH_HOST", "GH_REPO"):
    ENV.pop(k, None)
for k in [k for k in ENV if k.startswith("GIT_CONFIG_") or k == "GIT_CONFIG_PARAMETERS"]:
    ENV.pop(k)          # no git settings from outside: an insteadOf there could send these pushes to the real GitHub
(TMP / "gitconfig").write_text("")
ENV.update(GIT_CONFIG_GLOBAL=str(TMP / "gitconfig"), XDG_CONFIG_HOME=str(TMP / ".config"), GIT_TERMINAL_PROMPT="0")
os.environ.clear()
os.environ.update(ENV)  # the same for what this test runs in its own process


def sh(*a, cwd=R, env=None):
    return subprocess.run(list(map(str, a)), cwd=cwd, capture_output=True, text=True, env=env or ENV, timeout=180)


def refs(bare):
    return sh("git", "--git-dir", bare, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/tags",
              cwd=TMP).stdout


def gh_calls():
    return GHLOG.read_text().splitlines() if GHLOG.exists() else []


def releases():
    return json.loads(GHSTATE.read_text()) if GHSTATE.exists() else {}


def record(version):
    return json.loads((R / "dist" / f"release-{version}.json").read_text())


for d in ("kit", "shared/bin", "platform/mac", "platform/windows", "docs"):
    (R / d).mkdir(parents=True)
shutil.copy2(REPO / "shared/bin/kit-release", R / "shared/bin/kit-release")
for m in ("kit_records.py", "kit_claims.py"):
    shutil.copy2(REPO / "shared" / m, R / "shared" / m)
kitbase.base(R / "shared")
(R / "VERSION").write_text("1.0.0\n")
(R / "kit/KIT.md").write_text("# Kit\n")
(R / "platform/mac/install.sh").write_text("#!/bin/bash\n")
(R / "platform/windows/install.ps1").write_text("# install\n")
(R / ".gitignore").write_text("dist/\n")
(R / "CHANGELOG.md").write_text("# Changelog\n\n## [1.0.0] - 2026-01-01\n\n### Added\n- The start.\n")
sh("git", "init", "-q", "-b", "main")
sh("git", "add", "-A")
sh("git", "commit", "-q", "-m", "start")
for bare in (REMOTE, MIRROR, OTHER):
    sh("git", "init", "-q", "--bare", "-b", "main", bare, cwd=TMP)
sh("git", "remote", "add", "origin", "ssh://github.com/acme/kit.git")
if sh("git", "remote", "get-url", "--push", "origin").stdout.strip() != "ssh://github.com/acme/kit.git":
    print("FAIL a git setting rewrites the test's remote; stopping before anything could leave this computer")
    shutil.rmtree(TMP)
    sys.exit(1)
r = sh("git", "push", "-q", "origin", "main")
ok(r.returncode == 0 and "refs/heads/main" in refs(REMOTE), "the stand-in GitHub remote takes a push", r.stderr)
TOOL = R / "shared/bin/kit-release"


def run(*args, **env):
    return sh(sys.executable, TOOL, *args, env=dict(ENV, **env))


def cut(version, text):
    log = (R / "CHANGELOG.md").read_text().replace("# Changelog\n\n", f"# Changelog\n\n## [Unreleased]\n\n- {text}\n\n", 1)
    (R / "CHANGELOG.md").write_text(log)
    (R / "kit/notes.md").write_text(f"{text}\n")
    sh("git", "add", "-A")
    sh("git", "commit", "-q", "-m", text)
    return run(version, "--date", "2026-12-21")


# the destination, as gh names it
spec = importlib.util.spec_from_loader("kit_release", importlib.machinery.SourceFileLoader("kit_release", str(TOOL)))
kr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kr)
WITH_USER = "https://someone" + ":tok" + "@github.com/acme/kit.git"   # built here: no credential-shaped text
SCP = "git" + "@" + "github.com:acme/kit.git"                         # nor anything shaped like an address
named = {u: (kr.HOSTED.match(u) and kr.HOSTED.match(u).groups()) for u in (
    "https://github.com/acme/kit.git", SCP, "ssh://github.com:22/acme/kit",
    WITH_USER, "https://ghe.example.com/team/kit.git", "/tmp/remote.git",
    "file:///tmp/remote.git", "../remote.git")}
ok(named["https://github.com/acme/kit.git"] == ("github.com", "acme", "kit")
   and named[SCP] == ("github.com", "acme", "kit")
   and named["ssh://github.com:22/acme/kit"] == ("github.com", "acme", "kit")
   and named[WITH_USER] == ("github.com", "acme", "kit")
   and named["https://ghe.example.com/team/kit.git"] == ("ghe.example.com", "team", "kit")
   and not named["/tmp/remote.git"] and not named["file:///tmp/remote.git"] and not named["../remote.git"],
   "the repository is read from https, scp-style, and ssh URLs; a path has none", named)
d = kr.destination(R, "origin")
ok(d == {"remote": "origin", "url": "ssh://github.com/acme/kit.git", "repo": "acme/kit"}, "origin's destination", d)
ok(kr.redact("fatal: https://someone" + ":tok" + "@github.com/x failed") == "fatal: https://github.com/x failed",
   "a failure's detail keeps no user name or token")

# 1. the release step fails after the branch and the tag are pushed
r = cut("1.0.1", "first change")
ok(r.returncode == 0, "1.0.1 cut", r.stdout + r.stderr)
commit1 = sh("git", "rev-parse", "v1.0.1^{commit}").stdout.strip()
r = run("1.0.1", "--publish-only", GH_FAIL="create")
ok(r.returncode == 1 and "the release failed (exit 1)" in r.stderr and "the branch and the tag are pushed" in r.stderr
   and "kit-release 1.0.1 --publish-only picks up from here" in r.stderr, "a failed release says where it stopped",
   r.stdout + r.stderr)
ok("refs/tags/v1.0.1" in refs(REMOTE) and "acme/kit:v1.0.1" not in releases(), "the tag is there, the release isn't")
m = record("1.0.1")
ok(m.get("destination") == {"remote": "origin", "url": "ssh://github.com/acme/kit.git", "repo": "acme/kit"}
   and m.get("refs") == {"branch": "main", "tag": "v1.0.1", "commit": commit1}
   and m["steps"]["the branch"]["state"] == "done" and m["steps"]["the tag"]["state"] == "done"
   and m["steps"]["the release"]["state"] == "failed" and "upload failed" in m["steps"]["the release"]["detail"]
   and "hidden" not in json.dumps(m), "release-1.0.1.json: the destination, the refs, and each step's result", m)
ok(all("--repo acme/kit" in c for c in gh_calls()), "every gh call names the repository", gh_calls())

# 2. the retry does only the release
before = refs(REMOTE)
GHLOG.write_text("")
r = run("1.0.1", "--publish-only")
calls = gh_calls()
ok(r.returncode == 0 and "on acme/kit already: the branch, the tag; still to do: the release" in r.stdout
   and "the branch: on acme/kit already" in r.stdout and "the tag: on acme/kit already" in r.stdout
   and "released https://github.com/acme/kit/releases/tag/v1.0.1" in r.stdout, "the retry picks up at the release",
   r.stdout + r.stderr)
ok("picks up where it stopped" in r.stdout and "another Kit released it" not in r.stdout,
   "the claims check knows its own tag at this commit", r.stdout)
ok(refs(REMOTE) == before, "nothing pushed again")
ok([c.split()[:2] for c in calls] == [["release", "view"], ["release", "create"]] and "--verify-tag" in calls[1]
   and f"KIT-1.0.1-{commit1[:7]}.zip" in calls[1], "gh: a look, then the release with the zip", calls)
rel = releases().get("acme/kit:v1.0.1", {})
ok(rel.get("draft") is False and len(rel.get("assets", {})) == 2, "the release is public with its two files", rel)
m = record("1.0.1")
ok(all(m["steps"][s]["state"] == "done" for s in ("the branch", "the tag", "the release"))
   and m["steps"]["the release"].get("detail", "").endswith("/v1.0.1"), "the record shows all three done", m["steps"])

# 3. again: nothing to do
GHLOG.write_text("")
r = run("1.0.1", "--publish-only")
ok(r.returncode == 0 and "is published on acme/kit already: the branch, the tag, and the release" in r.stdout
   and [c.split()[:2] for c in gh_calls()] == [["release", "view"]] and refs(REMOTE) == before,
   "a published release: nothing to do", r.stdout + r.stderr)

# 4. an upload that left a draft with one file: the retry uploads the rest and makes it public
r = cut("1.0.2", "second change")
r = run("1.0.2", "--publish-only", GH_FAIL="partial")
ok(r.returncode == 1 and releases().get("acme/kit:v1.0.2", {}).get("draft") is True, "a draft left part way",
   r.stdout + r.stderr)
GHLOG.write_text("")
r = run("1.0.2", "--publish-only")
calls = gh_calls()
rel = releases().get("acme/kit:v1.0.2", {})
ok(r.returncode == 0 and "finished the release v1.0.2 on acme/kit" in r.stdout and rel.get("draft") is False
   and len(rel.get("assets", {})) == 2, "the draft is finished", r.stdout + r.stderr + str(rel))
ok([c.split()[:2] for c in calls] == [["release", "view"], ["release", "upload"], ["release", "view"],
                                      ["release", "edit"]]
   and ".zip.sha256" in calls[1] and ".zip " not in calls[1] + " " and "--draft=false" in calls[3],
   "only the missing file is uploaded, the draft read back, then made public", calls)
ok(record("1.0.2")["steps"]["the release"].get("detail") == "finished: 1 file(s) uploaded, made public",
   "the record says what finishing did", record("1.0.2")["steps"])

# 5. a dry run on a publish that stopped shows only what's left
r = cut("1.0.3", "third change")
run("1.0.3", "--publish-only", GH_FAIL="create")
GHLOG.write_text("")
r = run("1.0.3", "--publish-only", "--dry-run")
ok(r.returncode == 0 and "the branch: on acme/kit already" in r.stdout and "would create the release: " in r.stdout
   and "would push the branch" not in r.stdout and "dry run; nothing was pushed" in r.stdout
   and [c.split()[:2] for c in gh_calls()] == [["release", "view"]], "--dry-run shows only the missing step",
   r.stdout + r.stderr)
run("1.0.3", "--publish-only")

# 6. the remote's tag at another commit: refused, nothing pushed
r = cut("1.0.4", "fourth change")
mine = sh("git", "rev-parse", "v1.0.4^{commit}").stdout.strip()
B = TMP / "kit-b"
sh("git", "clone", "-q", "ssh://github.com/acme/kit.git", B, cwd=TMP)
(B / "kit/other.md").write_text("another Kit's change\n")
sh("git", "add", "-A", cwd=B)
sh("git", "commit", "-q", "-m", "theirs", cwd=B)
sh("git", "tag", "-a", "v1.0.4", "-m", "Kit 1.0.4", cwd=B)
sh("git", "push", "-q", "origin", "v1.0.4", cwd=B)
before = refs(REMOTE)
GHLOG.write_text("")
r = run("1.0.4", "--publish-only")
ok(r.returncode == 1 and f"not this release's {mine[:7]}" in r.stdout + r.stderr and refs(REMOTE) == before
   and not gh_calls(), "a tag at another commit: refused, nothing pushed, no release", r.stdout + r.stderr)
r = run("1.0.4", "--publish-only", RELEASE_CLAIMS="off")
ok(r.returncode == 1 and f"not this release's {mine[:7]}: nothing pushed" in r.stderr and refs(REMOTE) == before,
   "the plan refuses it too, with the claims check off", r.stdout + r.stderr)

# 7. two remotes
sh("git", "tag", "-d", "v1.0.4")
sh("git", "reset", "-q", "--hard", "HEAD~1")
r = cut("1.0.5", "fifth change")
sh("git", "remote", "add", "local", MIRROR)
r = run("1.0.5", "--publish-only", "--remote", "local")
ok(r.returncode == 1 and "isn't a repository gh can name" in r.stderr and refs(MIRROR) == "",
   "a remote gh can't name: refused before anything is pushed", r.stdout + r.stderr)
sh("git", "remote", "add", "mirror", "ssh://github.com/acme/mirror.git")
r = run("1.0.5", "--publish-only", "--remote", "mirror", RELEASE_PUSH_CMD="git push -q mirror main")
ok(r.returncode == 1 and "work with origin only" in r.stderr and refs(MIRROR) == "",
   "RELEASE_PUSH_CMD with another remote: refused, nothing pushed", r.stdout + r.stderr)
r = run("1.0.5", "--publish-only", "--remote", "mirror", RELEASE_SCAN_CMD="exit 0")
ok(r.returncode == 1 and "work with origin only" in r.stderr and refs(MIRROR) == "",
   "RELEASE_SCAN_CMD with another remote: refused too", r.stdout + r.stderr)
r = run("1.0.1", "--publish-only", "--remote", "mirror", GH_WANT_REPO="acme/mirror")
ok(r.returncode == 1 and "an earlier publish of this version already pushed" in r.stderr and "acme/kit" in r.stderr
   and refs(MIRROR) == "", "a record of a publish elsewhere: refused, nothing pushed", r.stdout + r.stderr)
GHLOG.write_text("")
r = run("1.0.5", "--publish-only", "--remote", "mirror", GH_WANT_REPO="acme/mirror")
ok(r.returncode == 0 and "refs/tags/v1.0.5" in refs(MIRROR) and "refs/tags/v1.0.5" not in refs(REMOTE)
   and "acme/mirror:v1.0.5" in releases() and all("--repo acme/mirror" in c for c in gh_calls())
   and record("1.0.5")["destination"]["repo"] == "acme/mirror",
   "publishing to another GitHub remote: the branch, the tag, and the release all go there", r.stdout + r.stderr)
sh("git", "remote", "add", "upstream", "ssh://github.com/someone/kit.git")
r = cut("1.0.6", "sixth change")
r = run("1.0.6", "--publish-only")
ok(r.returncode == 0 and "acme/kit:v1.0.6" in releases() and "someone/kit:v1.0.6" not in releases()
   and refs(OTHER) == "", "with an upstream remote too, origin's release still goes to origin", r.stdout + r.stderr)

# 8. what's there must be this release's files and notes, byte for byte (1.8.45, R09)
KEY = "acme/kit:v1.0.6"
ZIP6 = next(n for n in releases()[KEY]["assets"] if n.endswith(".zip"))
good = GHSTATE.read_text()


def there(change):
    st = json.loads(good)
    change(st[KEY])
    GHSTATE.write_text(json.dumps(st))
    GHLOG.write_text("")


def altered(rel, size=None):
    b = bytes.fromhex(rel["assets"][ZIP6]["data"])
    b = b"" if size == 0 else b[:-1] + bytes([b[-1] ^ 1])
    rel["assets"][ZIP6] = {"size": len(b), "sha": hashlib.sha256(b).hexdigest(), "data": b.hex()}


def only_views():
    return all(c.split()[1] in ("view", "download") for c in gh_calls())


for what, change in (("an empty zip", lambda r: altered(r, 0)), ("a zip of the same size", altered)):
    for extra in ({}, {"GH_NO_DIGEST": "1"}):
        there(change)
        r = run("1.0.6", "--publish-only", **extra)
        ok(r.returncode == 1 and "but not as this release" in r.stderr and ZIP6 in r.stderr and only_views(),
           f"a published release with {what}{' (gh gives no SHA-256)' if extra else ''}: refused, nothing replaced",
           r.stdout + r.stderr + str(gh_calls()))
there(lambda rel: rel.update(body="Other notes"))
r = run("1.0.6", "--publish-only")
ok(r.returncode == 1 and "its notes aren't the changelog's" in r.stderr and only_views(), "other notes: refused",
   r.stdout + r.stderr)
there(lambda rel: rel.update(body=rel["body"].replace("\n", "\r\n")))
ok(run("1.0.6", "--publish-only").returncode == 0, "the same notes with Windows line endings: fine")
there(lambda rel: (altered(rel), rel.update(draft=True, body="Other notes")))
r = run("1.0.6", "--publish-only")
rel = releases()[KEY]
ok(r.returncode == 0 and rel["draft"] is False and rel["assets"] == json.loads(good)[KEY]["assets"]
   and rel["body"] == json.loads(good)[KEY]["body"], "a draft with a same-size wrong zip and other notes: put right, "
   "then made public", r.stdout + r.stderr + str(gh_calls()))
there(lambda rel: (altered(rel), rel.update(draft=True)))
r = run("1.0.6", "--publish-only", GH_FAIL="badupload")
ok(r.returncode == 1 and "still doesn't match" in r.stderr and releases()[KEY]["draft"] is True,
   "a draft that still doesn't match after the upload stays a draft", r.stdout + r.stderr)
there(lambda rel: (rel["assets"].update({"other.zip": {"size": 1, "sha": "1" * 64, "data": "00"}}),
                   rel.update(draft=True)))
r = run("1.0.6", "--publish-only")
ok(r.returncode == 1 and "also holds other.zip" in r.stderr and releases()[KEY]["draft"] is True and only_views(),
   "a draft holding another file: not made public", r.stdout + r.stderr)

# 9. a preview changes nothing in the release folder (R15): missing, partial, and complete
DIST = R / "dist"


def folder():
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in DIST.iterdir()}


rec6 = DIST / "release-1.0.6.json"
for state, change in (("complete", lambda st: None), ("partial", lambda st: st[KEY].update(draft=True)),
                      ("missing", lambda st: st.pop(KEY))):
    st = json.loads(good)
    change(st)
    GHSTATE.write_text(json.dumps(st))
    m = json.loads(rec6.read_text())
    m["steps"] = {k: {"state": "to do"} for k in m["steps"]}
    rec6.write_text(json.dumps(m, indent=1) + "\n")
    was = folder()
    r = run("1.0.6", "--publish-only", "--dry-run")
    ok(r.returncode == 0 and folder() == was and json.loads(rec6.read_text())["steps"]["the tag"]["state"] == "to do",
       f"--dry-run of a {state} release leaves every file as it was", r.stdout + r.stderr)
    ok("kit-release-" not in r.stdout, "and it names the real folder", r.stdout)
GHSTATE.write_text(good)
shutil.move(str(DIST), str(DIST) + ".aside")
r = run("1.0.6", "--publish-only", "--dry-run")
ok(r.returncode == 0 and not DIST.exists(), "nor does it make the folder", r.stdout + r.stderr)
shutil.move(str(DIST) + ".aside", str(DIST))

# 10. one name, two repositories (R14): refused; two addresses of one repository: fine
r = cut("1.0.7", "seventh change")
sh("git", "push", "-q", "ssh://github.com/acme/kit.git", "HEAD:refs/heads/main", "v1.0.7")
sh("git", "remote", "set-url", "--push", "origin", "ssh://github.com/acme/mirror.git")
before = refs(MIRROR)
r = run("1.0.7", "--publish-only", GH_WANT_REPO="acme/mirror")
ok(r.returncode == 1 and "reads from acme/kit but pushes to acme/mirror" in r.stderr and refs(MIRROR) == before,
   "a remote that reads from one repository and pushes to another: refused", r.stdout + r.stderr)
sh("git", "remote", "set-url", "--push", "origin", "ssh://github.com/acme/kit.git")
sh("git", "remote", "set-url", "--add", "--push", "origin", "ssh://github.com/acme/mirror.git")
r = run("1.0.7", "--publish-only")
ok(r.returncode == 1 and "pushes to more than one repository" in r.stderr and refs(MIRROR) == before,
   "and one that pushes to two", r.stdout + r.stderr)
sh("git", "config", "--unset-all", "remote.origin.pushurl")

# 11. a sign-in in the remote's URL stays out of the record, the messages, and the push command's settings (R08)
MARKER = "fabricated" + "marker"
sh("git", "config", "remote.origin.url", "ssh://" + MARKER + ":pw" + MARKER + "@github.com/acme/kit.git")
seen = TMP / "push-env.txt"
r1 = run("1.0.7", "--publish-only", GH_FAIL="create",
         RELEASE_PUSH_CMD=f'env > "{seen}"; git push -q origin main')
r2 = run("1.0.7", "--publish-only")
kept = "".join(p.read_text() for p in DIST.glob("*1.0.7*") if p.suffix in (".json", ".md"))
ok(MARKER not in r1.stdout + r1.stderr + r2.stdout + r2.stderr + kept and "ssh://github.com/acme/kit.git" in kept,
   "a URL's sign-in is in no message and no record", r1.stderr + r2.stderr)
ok(not seen.exists() or MARKER not in seen.read_text(), "nor in RELEASE_PUSH_CMD's settings")
for u, want in (("https://" + "tok" + "@h.example.com/a/b.git?key=1", "https://h.example.com/a/b.git"),
                ("/tmp/a" + "@b/c", "/tmp/a" + "@b/c"), (SCP, SCP), ("tok" + "@h.example.com:a/b.git",
                                                                      "h.example.com:a/b.git")):
    ok(kr.no_sign_in(u) == want, "no_sign_in", (u, kr.no_sign_in(u)))

# the checks before the release (1.8.47): the branch goes up, and the tag waits for them
def checks(version, plan, **more):
    n = pathlib.Path(str(GHSTATE) + ".checks")
    if n.exists():
        n.unlink()
    return run(version, "--publish-only", RELEASE_CHECKS="wait", RELEASE_CHECKS_EVERY="0.05", RELEASE_CHECKS_MIN="0.02",
               GH_CHECKS=plan, **more)


r = cut("1.0.90", "ninetieth change")
ok(r.returncode == 0, "1.0.90 cut", r.stdout + r.stderr)
r = checks("1.0.90", "running,bad")
ok(r.returncode == 1 and "checks failed: windows" in r.stderr and "refs/tags/v1.0.90" not in refs(REMOTE)
   and "acme/kit:v1.0.90" not in releases(), "a Windows check that fails: no tag, no release", r.stdout + r.stderr)
r = checks("1.0.90", "none")
ok(r.returncode == 1 and "no checks ran on this commit" in r.stderr and "refs/tags/v1.0.90" not in refs(REMOTE),
   "no checks at all stops it too", r.stdout + r.stderr)
r = checks("1.0.90", "running")
ok(r.returncode == 1 and "still running (windows)" in r.stderr, "still running at the limit: said", r.stdout + r.stderr)
r = checks("1.0.90", "none,running,good")
ok(r.returncode == 0 and "2 checks passed" in r.stdout and "refs/tags/v1.0.90" in refs(REMOTE)
   and "acme/kit:v1.0.90" in releases(), "passed: the tag and the release follow", r.stdout + r.stderr)

shutil.rmtree(TMP)
print(f"\nkit-release resume tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
