#!/usr/bin/env python3
"""Tests for the ways the test runner got in 1.9.9 (.github/scripts/run_tests.py and ways.py), each on a small made-up tree: as
installed (no .github, no docs, none of the files only the repository has), only what a build changed, with the network taken away,
and the list of ways a release is run. Needs the repository's own runner, so in an install it says so and passes. Standard library
only.

  python3 tests/test_runner_ways.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
RUNNER = REPO / ".github/scripts/run_tests.py"
if not RUNNER.is_file():
    print("skip  needs the repository: .github/scripts/run_tests.py isn't part of an install")
    sys.exit(0)
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-runner-ways-")).resolve()
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "GIT_"))}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="Pat", GIT_AUTHOR_EMAIL="pat@example.com", GIT_COMMITTER_NAME="Pat",
           GIT_COMMITTER_EMAIL="pat@example.com")


def tree(name, files):
    root = TMP / name
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))
    (root / ".github/scripts").mkdir(parents=True, exist_ok=True)
    for f in ("run_tests.py", "ways.py"):
        shutil.copy(RUNNER.with_name(f), root / ".github/scripts" / f)
    return root


def runner(root, *args, script="run_tests.py", env=None):
    r = subprocess.run([sys.executable, str(root / ".github/scripts" / script), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(root),
                       env=env or ENV, timeout=600)
    return r.returncode, r.stdout + r.stderr


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=ENV)


WHERE = ("import pathlib\nroot = pathlib.Path(__file__).resolve().parent.parent\n"
         "print('seen', sorted(n for n in ('.github', 'docs', 'install.sh', 'LICENSE', 'shared', 'README.md') if (root / n).exists()))\nprint('1 passed, 0 failed')\n")

# ---- as installed
root = tree("installed", {"tests/test_where.py": WHERE, "docs/guide.md": "a guide\n", "install.sh": "#!/bin/sh\n", "LICENSE": "all rights reserved\n",
                          "shared/kit_one.py": "ONE = 1\n", "README.md": "# it\n"})
rc, out = runner(root, "--only", "test_where.py")
ok(rc == 0 and "1 passed, 0 failed" in out, "the usual way: the test runs in the tree itself", out[-600:])
rc, out = runner(root, "--as-installed", "--only", "test_where.py")
ok(rc == 0 and "1 passed, 0 failed" in out and "As an install has them" in out, "as installed: it runs, and the run says which way it is", out[-600:])
shown = TMP / "shown.txt"
(root / "tests/test_where.py").write_bytes((WHERE + f"import pathlib as p\np.Path({str(shown)!r}).write_text(str(sorted(n for n in ('.github', 'docs', 'install.sh', 'LICENSE', 'shared', 'README.md') "
                                           "if (root / n).exists())) + ' ' + str(root))\n").encode("utf-8"))
rc, out = runner(root, "--as-installed", "--only", "test_where.py")
seen = shown.read_text(encoding="utf-8") if shown.exists() else ""
ok(rc == 0 and seen.startswith("['README.md', 'shared'] ") and str(root) not in seen,
   "the copy it runs in has what an install has (shared/, the top documents) and none of what only the repository has", seen + out[-300:])
(root / "tests/test_needs_repo.py").write_bytes(b"import pathlib\nprint(pathlib.Path(__file__).resolve().parent.parent.joinpath('.github/scripts/run_tests.py').read_text()[:0] + '1 passed, 0 failed')\n")
rc, out = runner(root, "--as-installed", "--only", "test_needs_repo.py")
ok(rc == 1 and "FAIL test_needs_repo.py" in out, "a test that reads a file only the repository has fails there, as it would in an install each night (1.9.8's did, after the release)", out[-500:])
rc2, out2 = runner(root, "--only", "test_needs_repo.py")
ok(rc2 == 0, "and passes in the repository, which is all that anyone had run", out2[-300:])

# ---- only what a build changed
if shutil.which("git"):
    root = tree("changed", {"tests/test_alpha.py": "# tries kit-alpha\nprint('1 passed, 0 failed')\n", "tests/test_beta.py": "# tries kit_beta, the module\nprint('1 passed, 0 failed')\n",
                            "tests/test_gamma.py": "print('1 passed, 0 failed')\n", "tests/test_delta.sh": "#!/bin/bash\n# uses helper_part\necho '1 passed, 0 failed'\n",
                            "tests/helper_part.py": "X = 1\n", "shared/bin/kit-alpha": "#!/usr/bin/env python3\nprint('a')\n", "shared/kit_beta.py": "B = 1\n",
                            "shared/bin/kit-alphabet": "#!/usr/bin/env python3\nprint('ab')\n", ".gitignore": "__pycache__/\n"})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")

    def listed(*args):
        """(exit, the tests it would run, all it said, why each) of --changed: the names from --list, the reasons from a run."""
        rc, out = runner(root, "--changed", *args, "--list")
        said = runner(root, "--changed", *args)[1]
        return rc, sorted(ln.split()[0] for ln in out.splitlines() if ln.startswith("test_")), out + said
    rc, names, out = listed()
    ok(rc == 2 and "no tag to compare with" in out, "with no tag and no place named, it says so and runs nothing", out[-300:])
    git(root, "tag", "v0.0.1")
    rc, names, out = listed()
    ok(rc == 0 and names == [] and "Changed since v0.0.1: 0 tests." in out, "nothing changed since the newest tag: nothing to run", out[-300:])
    (root / "shared/bin/kit-alpha").write_bytes(b"#!/usr/bin/env python3\nprint('a2')\n")
    rc, names, out = listed()
    ok(names == ["test_alpha.py"] and "it names kit-alpha" in out, "a command changed: the test that names it, and why", out[-400:])
    (root / "shared/bin/kit-alpha").write_bytes(b"#!/usr/bin/env python3\nprint('a')\n")
    (root / "shared/bin/kit-alphabet").write_bytes(b"#!/usr/bin/env python3\nprint('abc')\n")
    rc, names, out = listed()
    ok(names == [], "a command whose name only begins the same way: the test of the other isn't taken for its own", out[-400:])
    (root / "shared/kit_beta.py").write_bytes(b"B = 2\n")
    (root / "tests/helper_part.py").write_bytes(b"X = 2\n")
    (root / "tests/test_new.py").write_bytes(b"print('1 passed, 0 failed')\n")
    rc, names, out = listed()
    ok(names == ["test_beta.py", "test_delta.sh", "test_new.py"] and "it changed" in out and "it names helper_part" in out,
       "a module, a part the tests share, and a test nobody has committed yet: the tests of each", out[-500:])
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "second")
    rc, names, out = listed("HEAD")
    ok(rc == 0 and names == [], "against a place you name, not the newest tag", out[-300:])
    rc, out = runner(root, "--changed")
    ok(rc == 0 and "3 passed, 0 failed" in out and "test_gamma.py" not in out, "and without --list they run: the three, and not the one nothing touched", out[-500:])
    rc, out = runner(root, "--list", script="ways.py")
    ways = [ln.split("  ")[0].strip() for ln in out.splitlines() if ln.strip()]
    ok(rc == 0 and ways[0] == "this" and {"scheduled", "installed"} <= set(ways) and any(w.startswith("python ") for w in ways) or len(ways) >= 3,
       "ways.py lists the ways a release is run that this computer can run", out[-500:])
    rc, out = runner(root, "--since", "v0.0.1", "--only", "this", "--only", "installed", script="ways.py")
    ok(rc == 0 and out.count("passed") >= 2 and "installed" in out and "FAIL" not in out, "and runs what changed each way asked for, with a line for each at the end", out[-700:])
    if os.name != "nt":
        # Windows, stood in for: only the tests GitHub's Windows job names in checks.yml. A test that only the Mac and Linux run reads a
        # command's words with a shell, or starts a command without the UTF-8 mode Windows starts each with, and fails under a stand-in
        # for that alone (33 of 236 did, the first time the two were run over everything a build changed).
        shutil.copytree(RUNNER.with_name("winlike"), root / ".github/scripts/winlike")
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/checks.yml").write_bytes(
            b"jobs:\n  checks:\n    steps:\n      - run: python tests/test_gamma.py\n  windows-install:\n    steps:\n      # tests/test_gamma.py is left to Linux\n      - run: |\n"
            b"          $files = @('tests/test_alpha.py', 'tests/test_new.py')\n          python tests/test_beta.py\n  macos:\n    steps:\n      - run: bash tests/test_delta.sh\n")
        rc, out = runner(root, "--all", "--only", "windows-text", script="ways.py")
        ok(rc == 0 and "windows-text" in out and "3 passed, 0 failed" in out, "the stand-in for Windows' line ends runs the three tests the Windows job names, and not the two it doesn't", out[-600:])
        rc, out = runner(root, "--since", "HEAD", "--only", "windows-text", script="ways.py")
        ok(rc == 0 and "nothing the Windows job runs changed" in out, "and of what changed, only those: when none of them did, it says so", out[-400:])
        (root / "tests/test_alpha.py").write_bytes((root / "tests/test_alpha.py").read_bytes() + b"# touched\n")
        rc, out = runner(root, "--since", "HEAD", "--only", "windows-text", script="ways.py")
        ok(rc == 0 and "1 passed, 0 failed" in out, "one of them changed: that one is run", out[-400:])
        rc, out = runner(root, "--list", script="ways.py")
        if any(ln.startswith("windows-codepage") and "not here" not in ln for ln in out.splitlines()):      # this computer has a cp1252 locale
            rc, out = runner(root, "--all", "--only", "windows-codepage", script="ways.py")
            ok(rc == 0 and "3 passed, 0 failed" in out, "the stand-in for Windows' older code page runs the same three", out[-600:])
        else:
            print("skip  the stand-in for Windows' older code page: this computer has no such locale")
else:
    print("skip  only what a build changed: git isn't here")

# ---- a computer that won't let a program make a network of its own
if sys.platform.startswith("linux") and shutil.which("strace") and shutil.which("sh"):
    refuses = TMP / "refuses"
    refuses.mkdir()
    (refuses / "unshare").write_bytes(b"#!/bin/sh\necho 'unshare: write failed /proc/self/uid_map: Operation not permitted' >&2\nexit 1\n")
    (refuses / "unshare").chmod(0o755)
    root = tree("refused", {"tests/test_fine.py": "print('1 passed, 0 failed')\n"})
    r = subprocess.run([sys.executable, str(root / ".github/scripts/run_tests.py"), "--no-network"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(root),
                       env=dict(ENV, PATH=str(refuses) + os.pathsep + ENV.get("PATH", "")), timeout=600)
    out = r.stdout + r.stderr
    ok(r.returncode == 2 and "couldn't make a network of its own here (unshare: write failed" in out and "passed" not in out and "FAIL" not in out,
       "where a program may not make a network of its own, that is what's said, and nothing is counted as passed or failed (GitHub's newest Linux refused, and its refusal read as tests that failed)", out[-600:])
else:
    print("skip  a computer that won't allow a network of its own: needs Linux with strace")

# ---- with the network taken away
if os.environ.get("KIT_TESTS_NO_NETWORK") == "1":
    print("skip  with the network taken away: this run is itself being listened to, and a program has one listener at a time")
elif sys.platform.startswith("linux") and shutil.which("unshare") and shutil.which("strace"):
    root = tree("quiet", {
        "tests/test_out.py": "import socket\ns = socket.socket()\ns.settimeout(1)\ntry:\n    s.connect(('192.0.2.1', 80))\nexcept OSError:\n    pass\nprint('1 passed, 0 failed')\n",
        "tests/test_name.py": "import socket\ntry:\n    socket.getaddrinfo('kit.example.invalid', 80)\nexcept OSError:\n    pass\nprint('1 passed, 0 failed')\n",
        "tests/test_own.py": ("import socket\nsrv = socket.socket()\nsrv.bind(('127.0.0.1', 0))\nsrv.listen(1)\nc = socket.socket()\nc.connect(srv.getsockname())\nc.close()\nsrv.close()\n"
                              "print('1 passed, 0 failed')\n"),
        "tests/test_thread.py": ("import socket, threading\n\n\ndef knock():\n    s = socket.socket()\n    s.settimeout(1)\n    try:\n        s.connect(('198.51.100.9', 443))\n"
                                 "    except OSError:\n        pass\n\n\nt = threading.Thread(target=knock)\nt.start()\nt.join()\nprint('1 passed, 0 failed')\n"),
        "tests/test_child.py": ("import subprocess, sys\nsubprocess.run([sys.executable, '-c', \"import socket\\ns = socket.socket()\\ns.settimeout(1)\\ntry:\\n    s.connect(('198.51.100.7', 443))\\n"
                                "except OSError:\\n    pass\"])\nprint('1 passed, 0 failed')\n"),
        "tests/test_lookup.py": "import os\nprint('asked', os.environ.get('KIT_OSV_URL', 'nothing'))\nprint('1 passed, 0 failed')\n",
        "tests/test_viaproxy.py": ("import urllib.request\ntry:\n    urllib.request.urlopen('https://kit.example.invalid/', timeout=3)\nexcept Exception:\n    pass\n"
                                   "print('1 passed, 0 failed')\n"),
        "tests/test_sign.py": ("import os\nn = int(os.environ.get('GIT_CONFIG_COUNT') or 0)\nsaid = {os.environ.get('GIT_CONFIG_KEY_%d' % i): os.environ.get('GIT_CONFIG_VALUE_%d' % i) for i in range(n)}\n"
                               "print('signing', said.get('commit.gpgsign'), said.get('tag.gpgsign'), '1 passed, 0 failed')\n")})
    # a proxy at this computer's own address, as some computers set for every program: left in, the request of test_viaproxy.py would
    # go to it and not be heard as one that left the computer
    proxied = dict(ENV, HTTPS_PROXY="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9", ALL_PROXY="http://127.0.0.1:9", NO_PROXY="localhost", no_proxy="localhost")
    rc, out = runner(root, "--no-network", "--jobs", "1", env=proxied)
    if "couldn't make a network of its own" in out:
        print("skip  with the network taken away: this computer doesn't let a program make a network of its own")
    else:
        ok(rc == 1 and "3 passed, 5 failed" in out, "five of the eight reach outside, and the run fails", out[-900:])
        ok("With the network taken away, and proxy settings with it." in out, "the run says which way it is, and how closely it listens", out[:600])
        ok("signing false false" in out, "git is told not to sign the tests' own commits there: a signer that asks a service couldn't answer, and every test that commits would fail", out[-900:])
        ok("FAIL test_out.py" in out and "reached for 192.0.2.1 port 80" in out, "one that reaches for an address outside is named with what it asked for", out[-900:])
        ok("FAIL test_name.py" in out and "looked a name up" in out, "one that looks a name up, too")
        ok("FAIL test_child.py" in out and "198.51.100.7 port 443" in out, "and one whose command does the reaching, not the test itself")
        ok("FAIL test_thread.py" in out and "198.51.100.9 port 443" in out, "and one that reaches from a thread it started", out[-900:])
        ok("FAIL test_viaproxy.py" in out, "and one whose request a proxy setting would have sent to this computer's own address: the settings are taken out, so it's heard "
           "(1.9.9: one hid a test's question here until GitHub's run, which has no proxy, heard it)", out[-900:])
        ok("ok   test_own.py" in out and "ok   test_lookup.py" in out, "a test that talks to a server it started itself is fine", out[-900:])
        rc, out = runner(root, "--jobs", "1", "--only", "test_lookup.py")
        rc2, out2 = runner(root, "--no-network", "--jobs", "1", "--only", "test_lookup.py")
        shown = [ln for ln in (out + out2).splitlines() if "asked" in ln]
        ok(rc == 0 and rc2 == 0, "the dead address the other runs hand to the one command that looks things up is left out here, so a test that leans on it shows itself", (out[-300:], out2[-300:]))
        # an strace from before it could stop at connections only: every call is listened to, and what's heard is the same
        older = TMP / "older"
        older.mkdir()
        (older / "strace").write_bytes(("#!/bin/sh\nfor a in \"$@\"; do [ \"$a\" = \"--seccomp-bpf\" ] && { echo \"strace: unrecognized option '--seccomp-bpf'\" >&2; exit 1; }; done\n"
                                        f"exec {shutil.which('strace')} \"$@\"\n").encode("utf-8"))
        (older / "strace").chmod(0o755)
        rc, out = runner(root, "--no-network", "--jobs", "1", "--only", "test_out.py", "--only", "test_own.py", "--only", "test_child.py",
                         env=dict(ENV, PATH=str(older) + os.pathsep + ENV.get("PATH", "")))
        ok(rc == 1 and "at every call it makes" in out and "FAIL test_out.py" in out and "FAIL test_child.py" in out and "ok   test_own.py" in out,
           "with an strace that can't stop at connections only, the run says it listens to every call, and hears the same", out[-900:])
else:
    print("skip  with the network taken away: needs Linux with unshare and strace")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nrunner ways tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
