"""Version claims between Kits (1.8.33): a Kit claims a version number before it builds it, so two Kits that
release from the same history can't both cut a different 1.8.10.

A claim is a ref on a shared git remote, refs/kit-claims/vVERSION, pointing at a small commit with an empty tree
whose message names the Kit that claimed it, when, and an optional note. A claim is pushed without force: when
another Kit already has that ref, git refuses the push, so of two Kits claiming the same number at the same moment
exactly one wins. Kits that share a folder instead of a remote can keep their claims there (RELEASE_CLAIMS_DIR), one
file per claim, created only when it isn't there yet.

  store(repo, remote=None)        the claim store: RELEASE_CLAIMS_DIR's folder, else the git remote
                                  RELEASE_CLAIMS_REMOTE names, else REMOTE (default origin)
  kit_id(kit=None)                this Kit's id: KIT_ID (environment, then Kit's config), else Kit id in sharing.md,
                                  else "host-" and a hash of the computer's name (never the name itself)
  claims(st)                      {version: {"kit", "claimed", "note"}}
  claim(st, version, kid, note)   (True, None), or (False, the claim that's there)
  unclaim(st, version)            deletes the claim
  remote_tags(repo, remote)       the versions tagged on the remote
  next_free(repo, st, remote)     (the next version no Kit has tagged or claimed, why)
  check(repo, remote, version, kid, mode)
                                  the cut's and the publish's check: (ok, message). Refuses a version another Kit
                                  claimed, or one the remote has a tag for; with mode "require", also one that isn't
                                  claimed, or claims that can't be read. Mode "off" skips it

What's pushed: "Kit claim vX.Y.Z", the Kit id, the date, and the note, by "Kit <kit@example.com>"; never your git
identity, your computer's name, or a path. The note is checked for credentials before it goes.
Standard library and git only.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import socket
import subprocess

PREFIX = "refs/kit-claims/"
SEEN = "refs/kit-claims-seen/"
IDENT = {"GIT_AUTHOR_NAME": "Kit", "GIT_AUTHOR_EMAIL": "kit@example.com",
         "GIT_COMMITTER_NAME": "Kit", "GIT_COMMITTER_EMAIL": "kit@example.com"}
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
KIT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")
STALE_DAYS = 30


class ClaimError(Exception):
    def __init__(self, said=""):        # what git said, without a sign-in or a token from the remote's URL (1.8.45)
        super().__init__(re.sub(r"(://[^\s?#]*)[?#]\S*", r"\1", re.sub(r"://[^/\s]+@", "://", str(said))))


def vt(v):
    m = SEMVER.match((v or "").strip().lstrip("v"))
    return tuple(int(x) for x in m.groups()) if m else None


def _git(repo, *args, env=None, check=True, timeout=120, stdin=None):
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", **(env or {})), input=stdin)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ClaimError(f"git {args[0]} didn't finish: {e}")
    if check and r.returncode != 0:
        raise ClaimError((r.stderr or r.stdout).strip()[-300:] or f"git {args[0]} failed")
    return r


def setting(name, kit=None):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(kit_runconfig.path(kit), name, "")


def kit_id(kit=None):
    kid = setting("KIT_ID", kit).lower()
    if not kid:
        kit = pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
        try:
            for ln in (kit / "memory/context/sharing.md").read_text(encoding="utf-8").splitlines():
                m = re.match(r"^\s*[-*]?\s*\**Kit id\**\s*:?\**\s*:?\s*`?([A-Za-z0-9-]+)`?", ln, re.I)
                if m:
                    kid = m.group(1).lower()
                    break
        except OSError:
            pass
    if kid and KIT_ID.match(kid):
        return kid
    return "host-" + hashlib.sha256(socket.gethostname().lower().encode()).hexdigest()[:8]


# ------------------------------------------------------------------ the two stores
class GitStore:
    """Claims as refs on a git remote (a remote's name or its URL)."""

    def __init__(self, repo, remote):
        self.repo, self.remote = pathlib.Path(repo), remote
        self.where = remote
        self.seen = SEEN + re.sub(r"[^A-Za-z0-9._-]", "_", remote)[:60] + "/"

    def list(self):
        r = _git(self.repo, "ls-remote", self.remote, PREFIX + "*", check=False, timeout=60)
        if r.returncode != 0:
            raise ClaimError(f"can't read the claims on {self.remote}: {(r.stderr or r.stdout).strip()[-200:]}")
        refs = {}
        for ln in r.stdout.splitlines():
            sha, _, ref = ln.partition("\t")
            if ref.startswith(PREFIX) and vt(ref[len(PREFIX):]):
                refs[ref[len(PREFIX):].lstrip("v")] = sha.strip()
        if refs:
            _git(self.repo, "fetch", "-q", "--prune", "--no-tags", self.remote, f"+{PREFIX}*:{self.seen}*",
                 timeout=120)
        out = {}
        for ver, sha in refs.items():
            body = _git(self.repo, "cat-file", "commit", sha, check=False).stdout
            out[ver] = parse(body.split("\n\n", 1)[1] if "\n\n" in body else "")
        return out

    def claim(self, version, message):
        tree = _git(self.repo, "mktree", stdin="").stdout.strip()
        sha = _git(self.repo, "commit-tree", tree, "-m", message, env=IDENT).stdout.strip()
        r = _git(self.repo, "push", "-q", "--no-verify", self.remote, f"{sha}:{PREFIX}v{version}", check=False,
                 timeout=120)
        if r.returncode == 0:
            return True
        said = (r.stderr or r.stdout)
        if re.search(r"rejected|fetch first|non-fast-forward|already exists|stale info", said):
            return False
        raise ClaimError(f"the claim couldn't be pushed to {self.remote}: {said.strip()[-200:]}")

    def unclaim(self, version):
        _git(self.repo, "push", "-q", "--no-verify", self.remote, f":{PREFIX}v{version}", timeout=120)


class FolderStore:
    """Claims as files in a folder the Kits share: VERSION.json, created only if it isn't there."""

    def __init__(self, folder):
        self.dir = pathlib.Path(os.path.expanduser(folder))
        self.where = str(self.dir)

    def list(self):
        if not self.dir.is_dir():
            raise ClaimError(f"the claims folder {self.dir} isn't there")
        out = {}
        for p in sorted(self.dir.glob("v*.json")):
            ver = p.stem.lstrip("v")
            if not vt(ver):
                continue
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            out[ver] = {"kit": str(d.get("kit") or "?"), "claimed": str(d.get("claimed") or ""),
                        "note": str(d.get("note") or "")}
        return out

    def claim(self, version, message):
        if not self.dir.is_dir():
            raise ClaimError(f"the claims folder {self.dir} isn't there")
        d = parse(message)
        try:
            fd = os.open(str(self.dir / f"v{version}.json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            return False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
                f.write("\n")
        except BaseException:                 # an empty file would read as another Kit's claim for good (1.10.2)
            try:
                (self.dir / f"v{version}.json").unlink()
            except OSError:
                pass
            raise
        return True

    def unclaim(self, version):
        try:
            (self.dir / f"v{version}.json").unlink()
        except FileNotFoundError:
            raise ClaimError(f"v{version} isn't claimed in {self.dir}")


def store(repo, remote=None, kit=None):
    folder = setting("RELEASE_CLAIMS_DIR", kit)
    if folder:
        return FolderStore(folder)
    return GitStore(repo, setting("RELEASE_CLAIMS_REMOTE", kit) or remote or "origin")


# ------------------------------------------------------------------ claims
def message(version, kid, note="", when=None):
    when = when or dt.datetime.now().astimezone().replace(microsecond=0)
    note = re.sub(r"\s+", " ", note or "").strip()[:200]
    return f"Kit claim v{version}\n\nkit: {kid}\nclaimed: {when.isoformat()}\n" + (f"note: {note}\n" if note else "")


def parse(text):
    d = {"kit": "?", "claimed": "", "note": ""}
    for ln in (text or "").splitlines():
        m = re.match(r"^(kit|claimed|note):\s*(.*)$", ln.strip())
        if m:
            d[m.group(1)] = m.group(2).strip()
    return d


def claims(st):
    return st.list()


def claim(st, version, kid, note="", scan=None):
    """(True, None) when this Kit now holds the claim (or already did), else (False, the claim that's there)."""
    if not vt(version):
        raise ClaimError(f"{version!r} isn't a version like 1.8.34")
    if not KIT_ID.match(kid or ""):
        raise ClaimError(f"{kid!r} isn't a Kit id (3 to 40 letters, digits, and dashes)")
    msg = message(version, kid, note)
    if scan:
        hit = scan(msg)
        if hit:
            raise ClaimError(f"the claim's note looks like it has {hit} in it; nothing was pushed")
    if st.claim(version, msg):
        return True, None
    have = st.list().get(version)
    if have and have.get("kit") == kid:
        return True, None
    return False, have or {"kit": "?", "claimed": "", "note": ""}


def unclaim(st, version, kid, theirs=False):
    have = st.list().get(version)
    if not have:
        raise ClaimError(f"v{version} isn't claimed on {st.where}")
    if have.get("kit") != kid and not theirs:
        raise ClaimError(f"v{version} is Kit {have.get('kit')}'s claim, not this Kit's ({kid}); --theirs removes it "
                         "anyway")
    st.unclaim(version)
    return have


def remote_tags(repo, remote):
    r = _git(repo, "ls-remote", "--tags", remote, check=False, timeout=60)
    if r.returncode != 0:
        raise ClaimError(f"can't read the tags on {remote}: {(r.stderr or r.stdout).strip()[-200:]}")
    out = set()
    for ln in r.stdout.splitlines():
        ref = ln.partition("\t")[2].strip()
        if ref.startswith("refs/tags/v") and not ref.endswith("^{}") and vt(ref[len("refs/tags/v"):]):
            out.add(ref[len("refs/tags/v"):])
    return out


def remote_tag_commit(repo, remote, version):
    """The commit REMOTE's tag vVERSION points to (peeled), or None when it has no such tag (1.8.41)."""
    r = _git(repo, "ls-remote", remote, f"refs/tags/v{version}", f"refs/tags/v{version}^{{}}", check=False,
             timeout=60)
    if r.returncode != 0:
        raise ClaimError(f"can't read the tags on {remote}: {(r.stderr or r.stdout).strip()[-200:]}")
    plain = peeled = None
    for ln in r.stdout.splitlines():
        sha, _, ref = ln.partition("\t")
        if ref.strip().endswith("^{}"):
            peeled = sha.strip()
        elif ref.strip():
            plain = sha.strip()
    return peeled or plain


def local_tags(repo):
    r = _git(repo, "tag", "--list", "v*", check=False)
    return {t[1:] for t in r.stdout.split() if vt(t[1:])}


def next_free(repo, st, remote, have=None):
    """(version, why): one patch above the highest version in VERSION, the tags here and on the remote, and the
    claims."""
    repo = pathlib.Path(repo)
    seen, unread = {}, ""
    try:
        cur = (repo / "VERSION").read_text(encoding="utf-8").strip()
        if vt(cur):
            seen[cur] = "VERSION"
    except OSError:
        pass
    for t in local_tags(repo):
        seen.setdefault(t, "a tag here")
    try:
        for t in remote_tags(repo, remote):
            seen.setdefault(t, f"a tag on {remote}")
    except ClaimError:
        unread = f"; the tags on {remote} couldn't be read, so another Kit may have gone further"
    have = st.list() if have is None else have
    for v, c in have.items():
        seen[v] = f"claimed by Kit {c.get('kit')}"
    if not seen:
        raise ClaimError("no version to start from (no VERSION file, tags, or claims)")
    top = max(seen, key=vt)
    a, b, c = vt(top)
    return f"{a}.{b}.{c + 1}", f"the highest is {top} ({seen[top]}){unread}"


def stale(c, days=STALE_DAYS):
    try:
        when = dt.datetime.fromisoformat(c.get("claimed", ""))
    except ValueError:
        return False
    now = dt.datetime.now(when.tzinfo) if when.tzinfo else dt.datetime.now()
    return (now - when).days > days


def check(repo, remote, version, kid, mode="check", kit=None, commit=None):
    """(ok, message) for cutting or publishing VERSION here. COMMIT (a publish, 1.8.41): a tag REMOTE already has at
    this very commit is this release's, from a publish that stopped part way, so it isn't another Kit's."""
    mode = (mode or "check").lower()
    if mode == "off":
        return True, ""
    st = store(repo, remote, kit)
    try:
        have = st.list()
    except ClaimError as e:
        if mode == "require":
            return False, f"{e}; RELEASE_CLAIMS=require needs them"
        return True, f"{e}; going on without the claims check"
    resumed = False
    try:
        if version in remote_tags(repo, remote):
            there = remote_tag_commit(repo, remote, version) if commit else None
            if not commit or there != commit:
                return False, (f"{remote} already has a tag v{version}"
                               + (f" at {there[:7]}, not this release's {commit[:7]}" if commit and there else "")
                               + ": another Kit released it (kit-release next)")
            resumed = True
    except ClaimError:
        pass
    c = have.get(version)
    if c and c.get("kit") != kid:
        nxt, _ = next_free(repo, st, remote, have)
        when = c.get("claimed", "")[:10]
        return False, (f"v{version} is claimed by Kit {c.get('kit')}" + (f" ({when})" if when else "")
                       + (f": {c['note']}" if c.get("note") else "") + f"; the next free version is {nxt} "
                       f"(kit-release claim {nxt})")
    if not c and mode == "require":
        return False, f"v{version} isn't claimed: kit-release claim {version} first (RELEASE_CLAIMS=require)"
    if resumed:
        return True, (f"{remote} has v{version} at this release's commit already: the publish picks up where it "
                      "stopped")
    if not c:
        return True, (f"v{version} isn't claimed on {st.where}; kit-release claim {version} keeps another Kit from "
                      "building it too")
    return True, f"v{version} is this Kit's claim ({kid})"
