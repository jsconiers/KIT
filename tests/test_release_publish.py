#!/usr/bin/env python3
"""Tests kit-release's one-step publishing (--publish, --publish-only): the scan of the commits going out, then the
branch, then the tag, then the GitHub release, each only after the one before succeeded. A throwaway repository, a
bare one as its remote, and a stand-in gh that records what it was asked. python3 tests/test_release_publish.py"""
import re
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-publish-"))
R = TMP / "KIT"
REMOTE = TMP / "remote.git"
BIN = TMP / "bin"
GHLOG = TMP / "gh.log"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:2500])


ENV = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="kit-test", GIT_COMMITTER_NAME="Test",
           GIT_COMMITTER_EMAIL="kit-test", PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1", HOME=str(TMP),
           KIT_DIR=str(TMP / "nokit"), PATH=f"{BIN}{os.pathsep}{os.environ['PATH']}", GH_LOG=str(GHLOG))
for k in ("RELEASE_SCAN_CMD", "RELEASE_PUSH_CMD", "RELEASE_SCAN_PATTERNS"):
    ENV.pop(k, None)


def sh(*a, cwd=R, env=None):
    return subprocess.run(list(map(str, a)), cwd=cwd, capture_output=True, text=True, env=env or ENV, timeout=120)


BIN.mkdir()
gh = BIN / "gh"
gh.write_text("#!/usr/bin/env python3\nimport os, sys\nopen(os.environ['GH_LOG'], 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
              "print('https://github.com/example/kit/releases/tag/' + sys.argv[3])\n")
gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
for d in ("kit", "shared/bin", "platform/mac", "platform/windows", "docs"):
    (R / d).mkdir(parents=True)
shutil.copy2(REPO / "shared/bin/kit-release", R / "shared/bin/kit-release")
shutil.copy2(REPO / "shared/kit_records.py", R / "shared/kit_records.py")
kitbase.base(R / "shared")
(R / "VERSION").write_text("1.0.0\n")
(R / "kit/KIT.md").write_text("# Kit\n")
(R / "platform/mac/install.sh").write_text("#!/bin/bash\n")
(R / "platform/windows/install.ps1").write_text("# install\n")
(R / ".gitignore").write_text("dist/\n")
(R / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n### Added\n- A thing.\n\n## [1.0.0] - 2026-01-01\n\n"
                                "### Added\n- The start.\n")
sh("git", "init", "-q", "-b", "main")
sh("git", "add", "-A")
sh("git", "commit", "-q", "-m", "start")
sh("git", "init", "-q", "--bare", REMOTE, cwd=TMP)
sh("git", "remote", "add", "origin", REMOTE)
sh("git", "push", "-q", "origin", "main")
TOOL = R / "shared/bin/kit-release"


def remote_has(ref):
    return sh("git", "--git-dir", REMOTE, "rev-parse", "-q", "--verify", ref, cwd=TMP).returncode == 0


def remote_has_commit(sha):
    return sh("git", "--git-dir", REMOTE, "cat-file", "-e", f"{sha}^{{commit}}", cwd=TMP).returncode == 0


def run(*args, env=None):
    return sh(sys.executable, TOOL, *args, env=env)


# a release cut and published in one step
r = run("1.0.1", "--date", "2026-12-11", "--publish")
ok(r.returncode == 0, "cut and published", r.stdout + r.stderr)
ok(re.search(r"scan: 1 commit\(s\) scanned \(origin/main\.\.[0-9a-f]{7,40}\), nothing found", r.stdout), "the scan covers what goes out", r.stdout)
ok(remote_has("refs/heads/main") and remote_has("refs/tags/v1.0.1")
   and sh("git", "--git-dir", REMOTE, "rev-parse", "main", cwd=TMP).stdout == sh("git", "rev-parse", "main").stdout,
   "the branch and the tag are on the remote")
log = GHLOG.read_text() if GHLOG.exists() else ""
zips = sorted((R / "dist").glob("KIT-1.0.1-*.zip"))
ok(log.startswith("release create v1.0.1 ") and zips and str(zips[0]) in log and ".zip.sha256" in log
   and "--title Kit 1.0.1" in log and "--verify-tag" in log, "the GitHub release with the zip and its SHA-256", log)
notes = R / "dist/notes-1.0.1.md"
ok(notes.exists() and notes.read_text() == "### Added\n- A thing.\n", "the notes are the release's CHANGELOG section",
   notes.read_text() if notes.exists() else "")
ok("released https://github.com/example/kit/releases/tag/v1.0.1" in r.stdout, "it says where the release is")

# a credential in the commits going out: nothing is pushed
(R / "CHANGELOG.md").write_text((R / "CHANGELOG.md").read_text().replace("# Changelog\n\n",
                                                                         "# Changelog\n\n## [Unreleased]\n\n- Fixed.\n\n"))
FAKE = "sk-" + "abcdefghijklmnopqrstuvwxyz" + "123456"   # built here, so this file never holds a key-shaped string
(R / "kit/notes.md").write_text(f"api_key = {FAKE}\n")
sh("git", "add", "-A")
sh("git", "commit", "-q", "-m", "oops")
GHLOG.write_text("")
r = run("1.0.2", "--date", "2026-12-11", "--publish")
ok(r.returncode == 1 and "the scan stopped it: nothing was pushed" in r.stderr and "API key" in r.stdout,
   "a credential stops it before anything is pushed", r.stdout + r.stderr)
ok(not remote_has("refs/tags/v1.0.2") and GHLOG.read_text() == ""
   and sh("git", "--git-dir", REMOTE, "rev-parse", "main", cwd=TMP).stdout != sh("git", "rev-parse", "main").stdout,
   "the remote has neither the branch nor the tag; no release")
ok(FAKE[:9] not in r.stdout + r.stderr, "the scan never prints what it found")

# --publish-only, after the problem is fixed: the bad commit taken out, and 1.0.2 cut again
sh("git", "tag", "-d", "v1.0.2")
sh("git", "reset", "-q", "--hard", "origin/main")


def cut(version, text):
    log = (R / "CHANGELOG.md").read_text().replace("# Changelog\n\n", f"# Changelog\n\n## [Unreleased]\n\n- {text}\n\n", 1)
    (R / "CHANGELOG.md").write_text(log)
    (R / "kit/notes.md").write_text(f"{text}\n")
    sh("git", "add", "-A")
    sh("git", "commit", "-q", "-m", text)
    return run(version, "--date", "2026-12-11")


r = cut("1.0.2", "nothing secret")
ok(r.returncode == 0 and "nothing was pushed" in r.stdout, "1.0.2 cut again, not pushed", r.stdout + r.stderr)
words = TMP / "words.txt"
words.write_text("# never public\n\\bsecretname\\b\n")
env = dict(ENV, RELEASE_SCAN_PATTERNS=str(words))
GHLOG.write_text("")
r = run("1.0.2", "--publish-only", "--dry-run", env=env)
ok(r.returncode == 0 and "would push the branch: git" in r.stdout and "would create the release" in r.stdout
   and not remote_has("refs/tags/v1.0.2") and GHLOG.read_text() == "",
   "--publish-only --dry-run scans and shows the commands, pushing nothing", r.stdout + r.stderr)
sh("git", "tag", "-d", "v1.0.2")
sh("git", "reset", "-q", "--hard", "origin/main")
r = cut("1.0.2", "mentions secretname here")
r = run("1.0.2", "--publish-only", env=env)
ok(r.returncode == 1 and "a pattern in RELEASE_SCAN_PATTERNS" in r.stdout and not remote_has("refs/tags/v1.0.2"),
   "RELEASE_SCAN_PATTERNS adds your own words", r.stdout + r.stderr)
marker = TMP / "pushed-by-cmd"
env = dict(ENV, RELEASE_SCAN_CMD="echo checked by the exporter; exit 0",
           RELEASE_PUSH_CMD=f"git push -q origin main && echo done > {marker}")
r = run("1.0.2", "--publish-only", env=env)
ok(r.returncode == 0 and marker.exists() and remote_has("refs/tags/v1.0.2"),
   "RELEASE_SCAN_CMD decides, and RELEASE_PUSH_CMD pushes the branch", r.stdout + r.stderr)
ok("RELEASE_SCAN_CMD (exit 0) over" in r.stdout and "checked by the exporter" in r.stdout, "its report is shown")
ok(any((R / "dist").glob("KIT-1.0.2-*.zip")), "the zip for the release is there")
r = cut("1.0.3", "another change")
env = dict(ENV, RELEASE_SCAN_CMD="echo found a name; exit 3")
r = run("1.0.3", "--publish-only", env=env)
ok(r.returncode == 1 and "RELEASE_SCAN_CMD (exit 3)" in r.stdout and not remote_has("refs/tags/v1.0.3"),
   "a failing RELEASE_SCAN_CMD stops it", r.stdout + r.stderr)
env = dict(ENV, RELEASE_PUSH_CMD="exit 7")
r = run("1.0.3", "--publish-only", env=env)
ok(r.returncode == 1 and "the branch failed (exit 7)" in r.stderr and "nothing was pushed" in r.stderr
   and not remote_has("refs/tags/v1.0.3"), "a failed branch push: the tag isn't pushed", r.stderr)
(TMP / "nokit/.install/shared/morning").mkdir(parents=True)
(TMP / "nokit/.install/shared/morning/config").write_text('RELEASE_PUSH_CMD="exit 9"\n')
r = run("1.0.3", "--publish-only")
ok(r.returncode == 1 and "the branch failed (exit 9)" in r.stderr, "the settings can come from Kit's config", r.stderr)
r = run("9.9.9", "--publish-only")
ok(r.returncode == 1 and "there's no tag v9.9.9" in r.stderr, "no tag: says so")

# 1.8.25: what's scanned is what's pushed; the notes come from the tag; the files are bound in release-VERSION.json.
(TMP / "nokit/.install/shared/morning/config").unlink()
r = run("1.0.3", "--publish-only")
ok(r.returncode == 0 and remote_has("refs/tags/v1.0.3"), "1.0.3 published", r.stdout + r.stderr)
r = cut("1.0.4", "fourth change")
(R / "kit/later.md").write_text(f"api_key = {FAKE}\n")       # a commit after the tag, which no scan of v1.0.4 sees
sh("git", "add", "-A")
sh("git", "commit", "-q", "-m", "after the tag")
later = sh("git", "rev-parse", "HEAD").stdout.strip()
tagged = sh("git", "rev-parse", "v1.0.4^{commit}").stdout.strip()
env = dict(ENV, RELEASE_PUSH_CMD="git push -q origin main")
r = run("1.0.4", "--publish-only", env=env)
ok(r.returncode == 1 and "1 commit(s) after v1.0.4" in r.stderr and "nothing pushed" in r.stderr
   and not remote_has("refs/tags/v1.0.4") and not remote_has_commit(later),
   "the branch moved past the tag and RELEASE_PUSH_CMD pushes the branch: it stops, nothing pushed",
   f"rc={r.returncode} tag={remote_has('refs/tags/v1.0.4')} later={remote_has_commit(later)} " + r.stderr)
r = run("1.0.4", "--publish-only")
remote_main = sh("git", "--git-dir", REMOTE, "rev-parse", "main", cwd=TMP).stdout.strip()
ok(r.returncode == 0 and remote_main == tagged and not remote_has_commit(later) and "only the tag's commit is pushed" in r.stdout,
   "without it, exactly the tag's commit goes: the later commit stays here",
   f"rc={r.returncode} main={remote_main} tagged={tagged} later={remote_has_commit(later)} " + r.stdout + r.stderr)
sh("git", "reset", "-q", "--hard", "v1.0.4")
r = cut("1.0.5", "fifth change")
log = (R / "CHANGELOG.md").read_text()
(R / "CHANGELOG.md").write_text(log.replace("- fifth change", "- fifth change\n- PRIVATEWORD added after the tag", 1))
env = dict(ENV, RELEASE_SCAN_CMD='echo "notes: $(head -c 300 "$RELEASE_NOTES" | tr "\n" " ") commit: $(printf %.7s "$RELEASE_COMMIT")"')
r = run("1.0.5", "--publish-only", env=env)
notes = (R / "dist/notes-1.0.5.md").read_text()
ok(r.returncode == 0 and "PRIVATEWORD" not in notes and "fifth change" in notes,
   "the notes come from the tag, not an edit to the working tree after it", notes)
ok("notes: - fifth change" in r.stdout and "commit: " + sh("git", "rev-parse", "--short=7", "v1.0.5^{commit}").stdout.strip()
   in r.stdout, "RELEASE_SCAN_CMD gets the notes file and the commit to scan", r.stdout)
import json  # noqa: E402
m = json.loads((R / "dist/release-1.0.5.json").read_text())
z = R / "dist" / m["zip"]
import hashlib  # noqa: E402
ok(m["commit"] == sh("git", "rev-parse", "v1.0.5^{commit}").stdout.strip() and m["notes_from"] == "v1.0.5:CHANGELOG.md"
   and hashlib.sha256(z.read_bytes()).hexdigest() == m["zip_sha256"]
   and hashlib.sha256((R / "dist/notes-1.0.5.md").read_bytes()).hexdigest() == m["notes_sha256"],
   "release-1.0.5.json binds the commit, the zip, its SHA-256, and the notes", m)
sh("git", "checkout", "-q", "--", "CHANGELOG.md")
words.write_text("\\bfifthword\\b\n")
r = cut("1.0.6", "sixth change")
sh("git", "push", "-q", "origin", "main")              # the commit is already out; only the notes are new to scan
log = (R / "CHANGELOG.md").read_text()
r = run("1.0.6", "--publish-only", env=dict(ENV, RELEASE_SCAN_PATTERNS=str(words)))
ok(r.returncode == 0 and "the release notes" not in r.stdout, "notes with nothing in them go", r.stdout + r.stderr)
sh("git", "remote", "set-url", "origin", str(TMP / "nowhere.git"))
r = cut("1.0.7", "seventh change")
r = run("1.0.7", "--publish-only")
ok(r.returncode == 1 and "fetch" in r.stderr and "failed" in r.stderr, "a fetch that fails stops it", r.stderr)
sh("git", "remote", "set-url", "origin", str(REMOTE))
shutil.rmtree(TMP)
print(f"\nkit-release publishing tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
