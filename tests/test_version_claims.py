#!/usr/bin/env python3
"""Version claims between Kits (kit-release claim, 1.8.33), with two clones of one local bare remote standing in
for two Kits: next (VERSION, tags here and on the remote, claims), claim (the next free one, or a version), a claim
another Kit holds refused with the next free number, claims (mine, released, stale), the cut refused for another
Kit's claim and allowed for this Kit's, RELEASE_CLAIMS=require and off, a remote tag that collides, unclaim (another
Kit's only with --theirs), a credential in the note refused before anything is pushed, the claim's identity ("Kit",
never the git identity or the computer's name), the Kit id from sharing.md and the hashed fallback, and the shared
folder store. Synthetic data only.

  python3 tests/test_version_claims.py
"""
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-release"
sys.path.insert(0, str(REPO / "shared"))
import kit_claims  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-claims-"))
BASE = dict(os.environ, GIT_AUTHOR_NAME="Test Person", GIT_AUTHOR_EMAIL="person@example.com",
            GIT_COMMITTER_NAME="Test Person", GIT_COMMITTER_EMAIL="person@example.com", KIT_DIR=str(T / "nokit"),
            GIT_CONFIG_GLOBAL=str(T / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", HOME=str(T / "home"))
(T / "gitconfig").write_text("[init]\n\tdefaultBranch = main\n[protocol \"file\"]\n\tallow = always\n")
for k in ("RELEASE_CLAIMS", "RELEASE_CLAIMS_DIR", "RELEASE_CLAIMS_REMOTE", "KIT_ID", "RELEASE_SCAN_PATTERNS",
          "RELEASE_SCAN_CMD", "RELEASE_PUSH_CMD", "RELEASE_SIGN"):
    BASE.pop(k, None)


def sh(*args, cwd=None, env=None):
    r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env or BASE, timeout=120)
    if r.returncode != 0:
        raise SystemExit(f"setup failed: {args}: {r.stderr}")
    return r.stdout.strip()


def rel(kit, *args, **env):
    e = dict(BASE, KIT_ID=kit, **env)
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=e, timeout=180)
    return r.returncode, r.stdout + r.stderr


try:
    bare = T / "remote.git"
    sh("git", "init", "-q", "--bare", str(bare))
    seed = T / "seed"
    seed.mkdir()
    sh("git", "init", "-q", str(seed))
    for d in ("kit", "shared", "docs"):
        (seed / d).mkdir()
        (seed / d / ".keep").write_text("")
    (seed / "VERSION").write_text("1.0.0\n")
    (seed / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n### Added\n- A thing.\n\n## [1.0.0] - 2026-01-01\n")
    sh("git", "add", "-A", cwd=seed)
    sh("git", "commit", "-q", "-m", "start", cwd=seed)
    sh("git", "remote", "add", "origin", str(bare), cwd=seed)
    sh("git", "push", "-q", "origin", "main", cwd=seed)
    A, B = T / "kit-a", T / "kit-b"
    sh("git", "clone", "-q", str(bare), str(A))
    sh("git", "clone", "-q", str(bare), str(B))

    code, out = rel("kit-a", "next", "--repo", A)
    ok(code == 0 and out.startswith("1.0.1"), "next: one above VERSION", out)
    code, out = rel("kit-a", "claim", "--repo", A, "--note", "the sprint")
    ok(code == 0 and "v1.0.1 is claimed for Kit kit-a" in out, "claim: the next free version", out)
    code, out = rel("kit-a", "claim", "1.0.1", "--repo", A)
    ok(code == 0, "claiming your own again is fine", out)
    code, out = rel("kit-b", "claim", "1.0.1", "--repo", B)
    ok(code == 1 and "already claimed by Kit kit-a" in out and "next free version is 1.0.2" in out,
       "another Kit's claim is refused, with the next free number", out)
    code, out = rel("kit-b", "next", "--repo", B)
    ok(out.startswith("1.0.2") and "claimed by Kit kit-a" in out, "next counts the claims", out)
    code, out = rel("kit-b", "claim", "--repo", B)
    ok(code == 0 and "v1.0.2 is claimed for Kit kit-b" in out, "the other Kit takes the next one", out)

    code, out = rel("kit-b", "claims", "--repo", B, "--json")
    rows = {r["version"]: r for r in json.loads(out)}
    ok(rows["1.0.1"]["kit"] == "kit-a" and rows["1.0.1"]["note"] == "the sprint" and not rows["1.0.1"]["mine"]
       and rows["1.0.2"]["mine"] and not rows["1.0.2"]["released"], "claims: whose, the note, mine", rows)
    log = sh("git", "--git-dir", str(bare), "log", "-1", "--format=%an <%ae>%n%B", "refs/kit-claims/v1.0.1")
    ok(log.startswith("Kit <kit@example.com>") and "kit: kit-a" in log and "person@example.com" not in log
       and socket.gethostname() not in log, "the claim carries Kit's identity, not yours or the computer's", log)

    code, out = rel("kit-b", "1.0.1", "--repo", B, "--no-zip")
    ok(code == 1 and "claimed by Kit kit-a" in out and not sh("git", "tag", "--list", "v1.0.1", cwd=B)
       and sh("git", "status", "--porcelain", cwd=B) == "", "the cut refuses another Kit's claim; nothing changed", out)
    code, out = rel("kit-a", "1.0.1", "--repo", A, "--no-zip")
    ok(code == 0 and "is this Kit's claim (kit-a)" in out and sh("git", "tag", "--list", "v1.0.1", cwd=A) == "v1.0.1",
       "the cut goes ahead on this Kit's claim", out)
    sh("git", "push", "-q", "origin", "main", "v1.0.1", cwd=A)

    code, out = rel("kit-b", "next", "--repo", B)
    ok(out.startswith("1.0.3"), "next: past the remote's tag and the claims", out)
    code, out = rel("kit-b", "claims", "--repo", B)
    ok("v1.0.1" in out and "released" in out and "kit-b (this Kit)" in out, "claims shows released ones", out)

    (B / "CHANGELOG.md").write_text((B / "CHANGELOG.md").read_text())
    code, out = rel("kit-b", "1.0.3", "--repo", B, "--no-zip", "--dry-run", RELEASE_CLAIMS="require")
    ok(code == 1 and "isn't claimed" in out, "RELEASE_CLAIMS=require refuses an unclaimed version", out)
    code, out = rel("kit-b", "1.0.3", "--repo", B, "--no-zip", "--dry-run")
    ok(code == 0 and "isn't claimed on origin" in out, "by default an unclaimed version is a note", out)
    code, out = rel("kit-b", "1.0.1", "--repo", B, "--no-zip", "--dry-run", RELEASE_CLAIMS="off")
    ok("claims:" not in out, "RELEASE_CLAIMS=off skips the check", out)
    sh("git", "fetch", "-q", "origin", cwd=B)
    ok(not kit_claims.check(B, "origin", "1.0.1", "kit-b")[0]
       and "already has a tag v1.0.1" in kit_claims.check(B, "origin", "1.0.1", "kit-b")[1],
       "a version the remote has a tag for is refused", kit_claims.check(B, "origin", "1.0.1", "kit-b"))

    at = sh("git", "rev-parse", "v1.0.1^{commit}", cwd=A).strip()
    good = kit_claims.check(A, "origin", "1.0.1", "kit-a", commit=at)
    ok(good[0] and "picks up where it stopped" in good[1],
       "1.8.41: the remote's tag at this release's own commit is a publish to finish, not another Kit's", good)
    bad = kit_claims.check(A, "origin", "1.0.1", "kit-a", commit="0" * 40)
    ok(not bad[0] and f"at {at[:7]}, not this release's 0000000" in bad[1], "at another commit it's refused", bad)
    theirs = kit_claims.check(B, "origin", "1.0.1", "kit-b", commit=at)
    ok(not theirs[0] and "claimed by Kit kit-a" in theirs[1], "and another Kit's claim still stops it", theirs)
    ok(kit_claims.remote_tag_commit(A, "origin", "1.0.1") == at and kit_claims.remote_tag_commit(A, "origin", "7.7.7")
       is None, "remote_tag_commit: the tag's commit, peeled; None without the tag")

    code, out = rel("kit-b", "unclaim", "1.0.1", "--repo", B, "--yes")
    ok(code == 1 and "--theirs" in out, "another Kit's claim isn't given back without --theirs", out)
    code, out = rel("kit-b", "unclaim", "1.0.2", "--repo", B)
    ok(code == 1 and "--yes" in out, "unclaim asks for --yes", out)
    code, out = rel("kit-b", "unclaim", "1.0.2", "--repo", B, "--yes")
    ok(code == 0 and "given back" in out and "refs/kit-claims/v1.0.2" not in
       sh("git", "--git-dir", str(bare), "for-each-ref", "refs/kit-claims/"), "unclaim", out)

    key = "gh" + "p_" + "A" * 30
    code, out = rel("kit-b", "claim", "1.0.4", "--repo", B, "--note", f"token {key}")
    ok(code == 1 and "GitHub token" in out and key not in out and "refs/kit-claims/v1.0.4" not in
       sh("git", "--git-dir", str(bare), "for-each-ref", "refs/kit-claims/"), "a credential in the note: nothing pushed",
       out)

    kit = T / "kit-c"
    (kit / "memory/context").mkdir(parents=True)
    (kit / "memory/context/sharing.md").write_text("# Sharing\n\n- **Kit id:** `desk-seven`\n")
    old = os.environ.get("KIT_DIR"), os.environ.pop("KIT_ID", None)
    os.environ["KIT_DIR"] = str(kit)
    ok(kit_claims.kit_id() == "desk-seven", "the Kit id from sharing.md", kit_claims.kit_id())
    os.environ["KIT_DIR"] = str(T / "nowhere")
    hid = kit_claims.kit_id()
    ok(hid.startswith("host-") and socket.gethostname().lower() not in hid, "no id: a hash, not the name", hid)
    if old[0] is None:
        os.environ.pop("KIT_DIR", None)
    else:
        os.environ["KIT_DIR"] = old[0]

    shared = T / "shared-claims"
    shared.mkdir()
    code, out = rel("kit-a", "claim", "2.0.0", "--repo", A, RELEASE_CLAIMS_DIR=str(shared))
    ok(code == 0 and (shared / "v2.0.0.json").exists() and json.loads((shared / "v2.0.0.json").read_text())["kit"]
       == "kit-a", "a shared folder holds the claims instead", out)
    code, out = rel("kit-b", "claim", "2.0.0", "--repo", B, RELEASE_CLAIMS_DIR=str(shared))
    ok(code == 1 and "claimed by Kit kit-a" in out, "the folder refuses a second claim", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nversion claims tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
