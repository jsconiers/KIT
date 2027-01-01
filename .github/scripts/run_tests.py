#!/usr/bin/env python3
"""Run every test in tests/: test_*.py with this Python and test_*.sh with the shell its first line names (bash or
zsh), each in its own process with a time limit, several at once. One line per test, the failures' output at the
end, and a summary. Exits 1 if any test failed or ran out of time.

  python3 .github/scripts/run_tests.py [--jobs N] [--timeout SECONDS] [--only NAME]... [--skip NAME]... [--list]
                                       [--as-scheduled] [--as-installed] [--no-network] [--changed [REF]] [--part K/N]

NAME is a test's file name (test_wrap.py) or its stem (test_wrap). The macOS job in .github/workflows/checks.yml runs
all of them, the way the Mac runs Kit; a test that needs something the machine lacks (pwsh, a 'python' command,
python-docx) says so and passes. Tests that check how long something took run one at a time, after the rest, so a
busy machine can't make them fail. Each run gets a temporary folder of its own that nobody else can open (1.9.1), as on a
Mac; Windows keeps its own. Standard library only.

--as-scheduled (1.9.3) gives each test the surroundings of a job the Mac starts by itself, not a Terminal's: a short PATH, no
language or terminal settings, no editor or shell of yours, the name launchd gives a job, and the root folder to start in. One
test failed only there, every night, and passed whenever anyone looked.

--as-installed (1.9.9) runs them the way a Kit that keeps its tests runs them each night: from a copy with no .git, .github, docs
or dist, and none of the files only the repository has. A test of 1.9.8 read one of those and failed there, after the release.
A test that needs the repository says so and passes.

--no-network (1.9.9; Linux, with unshare and strace) takes the network away before the tests start and listens to each one: a test
that reaches for an outside address, or looks a name up, fails with what it asked for. The dead address the other runs hand to the
one command that looks things up is left out here, so a test that leans on it shows itself. Git is told not to sign the commits the
tests make in their own throwaway repositories, since a signer that asks a service can't answer there. Proxy settings are taken out
of the tests' surroundings as well: a request handed to a proxy at this computer's own address isn't heard as one that left it, and
that hid a test's question on one computer until GitHub's, which has no proxy, heard it. Where strace can stop a test at its
connections only (--seccomp-bpf, strace 5.3 and later), it does: listening to every call made a test that starts PowerShell run
five times slower on GitHub, and three of its time limits failed there.

--part K/N (1.10.1) runs one of N parts of them: every test is in exactly one, so N jobs side by side run them all.

--changed [REF] (1.9.9) runs only what a build changed since REF (the newest tag when none is given): the tests that changed, and
the tests that name a command or module that did. .github/scripts/ways.py runs those each way a release is run.
"""
import argparse
import atexit
import concurrent.futures as cf
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
# They time a wait or a time limit, so they run alone.
SERIAL = {"test_runsh.sh", "test_runps1.sh", "test_runps1_brief.sh", "test_runps1_replay.sh", "test_run_alerts.sh", "test_connector_health.sh", "test_usage_limit.py",
          "test_kit_hook.py", "test_calendar_cache.py", "test_outlook_recover.py", "test_kitrun.sh",
          "test_kitrun_mcp.sh"}
# One test until 1.10.1, of twenty minutes on GitHub's slowest way of running it: three parts that share nothing and count their limits
# from how long a run takes at the time, so they run beside each other, and nothing else does.
BESIDE = ("test_runps1.sh", "test_runps1_brief.sh", "test_runps1_replay.sh")
# The longest ones, longest first, for --part: dealt out in turn, so no part gets them all.
LONGEST = ("test_1912_runs.py", "test_1912_guards.py", "test_1913_safe.py", "test_1110_runner.py", "test_memos_mail_and_rules.py", "test_review_196.py",
           "test_delivery_job.py", "test_1912_ideas.py", "test_1913_arch.py", "test_leaves_198.py", "test_reads_198.py", "test_1913_splits.py")


def part_of(tests, k, n):
    """Part K of N: every test is in exactly one part, and the three that run beside each other stay together."""
    dealt = {name: i % n for i, name in enumerate(LONGEST)}
    rest = [p.name for p in tests if p.name not in dealt and p.name not in BESIDE]
    dealt.update({name: i % n for i, name in enumerate(rest)})
    dealt.update({name: n - 1 for name in BESIDE})
    return [p for p in tests if dealt[p.name] == k - 1]


# A Mac's own temporary folder is closed to everyone else, and /tmp isn't: a test that only passes in one of them is wrong.
PRIVATE_TMP = None if os.name == "nt" else tempfile.mkdtemp(prefix="kt-")
if PRIVATE_TMP:
    atexit.register(shutil.rmtree, PRIVATE_TMP, ignore_errors=True)


def shell_for(path):
    first = path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
    return "zsh" if first and "zsh" in first[0] else "bash"


def command(path):
    if path.suffix == ".py":
        return [sys.executable, str(path)]
    return [shell_for(path), str(path)]


def scheduled_env():
    e = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "SYSTEMROOT", "GITHUB_ACTIONS", "TZ") if k in os.environ}
    here = os.path.dirname(sys.executable)
    e["PATH"] = os.pathsep.join([here, os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    e["XPC_SERVICE_NAME"], e["XPC_FLAGS"] = "com.example.kit.selftest", "0x0"
    return e


SCHEDULED = False
NO_NETWORK = False
# What an install doesn't carry (the same rule a release is installed by): the repository's own folders, and its own top files.
NOT_INSTALLED = (".git/", ".github/", "docs/", "dist/")
REPO_ONLY = {"install.sh", "install.ps1", "LICENSE", ".gitignore", ".gitattributes"}


def as_installed():
    """A copy of this tree as an install has it, in a folder of its own; ROOT and TESTS then name the copy."""
    global ROOT, TESTS
    dest = pathlib.Path(tempfile.mkdtemp(prefix="kit-installed-"))
    atexit.register(shutil.rmtree, str(dest), ignore_errors=True)
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True)
    names = r.stdout.splitlines() if r.returncode == 0 and r.stdout.strip() else \
        [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    n = 0
    for name in names:
        if name.startswith(NOT_INSTALLED) or name in REPO_ONLY or not (ROOT / name).is_file():
            continue
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(ROOT / name), str(dest / name))
        n += 1
    ROOT, TESTS = dest, dest / "tests"
    return n


def _loopback_up():
    """Inside a network of its own, the computer's own address has to be switched on: tests talk to servers they start themselves."""
    import fcntl
    import socket
    import struct
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        req = struct.pack("16sH14s", b"lo", 0, b"")
        flags = struct.unpack("16sH14s", fcntl.ioctl(s.fileno(), 0x8913, req))[1]              # SIOCGIFFLAGS
        fcntl.ioctl(s.fileno(), 0x8914, struct.pack("16sH14s", b"lo", flags | 1, b""))         # SIOCSIFFLAGS, IFF_UP


OUTSIDE = re.compile(r"connect\(\d+, \{sa_family=AF_INET6?, sin6?_port=htons\((\d+)\),.*?(?:inet_addr\(\"([^\"]+)\"\)|inet_pton\(AF_INET6, \"([^\"]+)\")")


def reached(log):
    """What a test asked of the network, from strace's list of its connections: an address that isn't this computer's own, or a name."""
    out = []
    try:
        text = pathlib.Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for port, v4, v6 in OUTSIDE.findall(text):
        addr = v4 or v6
        own = addr.startswith("127.") or addr in ("::1", "0.0.0.0", "::", "::ffff:127.0.0.1")
        if port == "53":
            what = f"looked a name up (asked {addr})"
        elif not own:
            what = f"reached for {addr} port {port}"
        else:
            continue
        if what not in out:
            out.append(what)
    return out


PROXIES = ("http_proxy", "https_proxy", "ftp_proxy", "all_proxy", "no_proxy")       # in either case; curl, Python, git and PowerShell read them
LISTEN = ["strace", "-f", "-qq", "-e", "trace=connect"]


def listener():
    """(strace's command for hearing a test's connections, whether it's the light one). With --seccomp-bpf the kernel stops a test
    only at the calls being listened for. Without it every call of every program the test starts stops for strace, and on GitHub
    one run of run.ps1 took 12 to 18 s that way, where a few seconds is usual. It's used only where a trial shows that this strace
    takes it and still hears a connection, a program's own and one made by a program it started.
    The light one listens for set_robust_list too, which every new thread calls as it starts (1.10.1). strace stops a new thread at
    each call until its first one that's listened for, so a thread that never made a connection was stopped for all its life, and
    PowerShell is nearly all threads: one test took 167 s that way, 28 s this way, and 40 s with nobody listening."""
    light = LISTEN[:2] + ["--seccomp-bpf"] + LISTEN[2:-1] + [LISTEN[-1] + ",set_robust_list"]
    heard = os.path.join(PRIVATE_TMP or tempfile.gettempdir(), f"heard-trial-{os.getpid()}.txt")
    knock = "import socket\ns = socket.socket()\ns.settimeout(1)\ns.connect_ex(('127.0.0.1', %d))\ns.close()\n"
    trial = knock % 9 + f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {knock % 10!r}])\n"
    try:
        r = subprocess.run(light + ["-o", heard, sys.executable, "-c", trial], capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        text = pathlib.Path(heard).read_text(encoding="utf-8", errors="replace")
        works = r.returncode == 0 and "htons(9)" in text and "htons(10)" in text
    except (OSError, subprocess.TimeoutExpired):
        works = False
    try:
        os.unlink(heard)
    except OSError:
        pass
    return (light, True) if works else (LISTEN, False)


def unsigned(env):
    """With the network away, a commit can't be signed by anything that asks a service for the signature (a signing server, a key kept
    on another machine): git stops at the first commit, and every test that makes a commit in a throwaway repository fails for a reason
    that has nothing to do with it. In this way of running them git is told not to sign: two settings added after whatever the
    environment already hands git (GIT_CONFIG_COUNT). Nothing outside the tests' own repositories is committed here."""
    try:
        n = int(env.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        n = 0
    # With no email set anywhere, git looks up this computer's own name to make one up, whenever it clones, fetches or changes branch.
    # Where the computer doesn't list its own name, that asks the network (some of GitHub's don't). A repository's own setting still wins.
    out = {"GIT_CONFIG_COUNT": str(n + 2), "EMAIL": env.get("EMAIL") or "tests@example.com"}
    for i, key in enumerate(("commit.gpgsign", "tag.gpgsign")):
        out[f"GIT_CONFIG_KEY_{n + i}"], out[f"GIT_CONFIG_VALUE_{n + i}"] = key, "false"
    return out


def no_network(argv):
    """Start again inside a network with nothing in it but this computer's own address, or say why that can't be done here."""
    if not sys.platform.startswith("linux") or not shutil.which("unshare") or not shutil.which("strace"):
        print("--no-network needs Linux with unshare and strace: it takes the network away, and listens to what each test asks of it.")
        return 2
    cmd = ["unshare", "-n"] if os.geteuid() == 0 else ["unshare", "-r", "-n"]
    # Asked first, with nothing to run (1.9.9: on GitHub's newest Linux an ordinary user may not make a network of its own unless the
    # job allows it. unshare then ends with 1, the same as a run with a failed test, and one job read its refusal as tests that failed).
    try:
        can = subprocess.run(cmd + ["true"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        why = "" if can.returncode == 0 else (can.stderr.strip().splitlines() or [f"exit {can.returncode}"])[-1]
    except (OSError, subprocess.TimeoutExpired) as e:
        why = type(e).__name__
    if why:
        print(f"--no-network: unshare couldn't make a network of its own here ({why}); nothing was shown either way.")
        return 2
    r = subprocess.run(cmd + [sys.executable, os.path.abspath(__file__)] + argv, env=dict(os.environ, KIT_TESTS_NO_NETWORK="1"))
    if r.returncode not in (0, 1):
        print(f"--no-network: unshare couldn't make a network of its own here (exit {r.returncode}); nothing was shown either way.")
        return 2
    return r.returncode


def run_one(path, timeout):
    started = time.time()
    env = dict(scheduled_env() if SCHEDULED else os.environ, PYTHONUTF8="0" if os.environ.get("KIT_TEST_LOCALE") else "1", PYTHONDONTWRITEBYTECODE="1")
    cmd, heard = command(path), None
    env.setdefault("POWERSHELL_TELEMETRY_OPTOUT", "1")          # a test that starts PowerShell shouldn't have it report home (1.9.9: no test asks the network for anything)
    if NO_NETWORK:
        env.pop("KIT_OSV_URL", None)
        for k in [k for k in env if k.lower() in PROXIES]:        # a request sent to a proxy on this computer wouldn't be heard as one that left it
            del env[k]
        env.update(unsigned(env))
        heard = os.path.join(PRIVATE_TMP or tempfile.gettempdir(), f"heard-{path.name}-{os.getpid()}.txt")
        cmd = LISTEN + ["-o", heard] + cmd
    else:
        env["KIT_OSV_URL"] = "http://127.0.0.1:9"                # no test looks anything up
    if PRIVATE_TMP:
        env["TMPDIR"] = PRIVATE_TMP
    try:
        r = subprocess.run(cmd, cwd="/" if SCHEDULED else str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        rc, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        rc = 124
        out = ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
            + f"\n(stopped after {timeout} s)"
    if heard:
        asked = reached(heard)
        try:
            os.unlink(heard)
        except OSError:
            pass
        if asked:
            rc = rc or 1
            out += "\nFAIL it asked the network for something: " + "; ".join(asked[:8]) + "\n" + (f"asked the network: {asked[0]}" if rc else "")
    return path.name, rc, out, time.time() - started


def changed_since(ref):
    """(the tests a build changed since REF, why each): the test files that differ, and the ones that name a command or module that
    does. REF None is the newest tag."""
    def git(*a):
        r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else ""
    ref = ref or git("describe", "--tags", "--abbrev=0").strip()
    if not ref:
        return None, {}
    files = set((git("diff", "--name-only", ref) + git("ls-files", "--others", "--exclude-standard")).split())
    why = {}
    for f in sorted(files):
        name = os.path.basename(f)
        if f.startswith("tests/") and name.startswith("test_") and (ROOT / f).is_file():
            why[name] = "it changed"
    words = {}
    for f in files:
        stem = os.path.basename(f)
        stem = stem[:-3] if stem.endswith(".py") else stem
        if f.startswith(("shared/", "platform/", "kit/")) and re.fullmatch(r"(?:kit[_-][\w-]+|todo|_[a-z]\w+|[a-z]\w+_[a-z]\w+)", stem):
            words[stem] = f
        elif f.startswith("tests/") and f.endswith(".py") and not os.path.basename(f).startswith("test_"):
            words[stem] = f                                       # a part the tests share
    if words:
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![\w-])")
        for p in sorted(TESTS.glob("test_*")):
            if p.name in why or p.suffix not in (".py", ".sh"):
                continue
            m = rx.search(p.read_text(encoding="utf-8", errors="replace"))
            if m:
                why[p.name] = f"it names {m.group(1)}"
    return ref, why


def last_line(out):
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    return lines[-1][:110] if lines else ""


def skips_in(out):
    """[("" or " (all of it)", the skip)] of what a test printed. A skip starts with "skip"; "ok   skipped jobs are listed" is a check that
    passed (1.10, R51). One that's the last thing a test printed, with no check before it, is the whole test's."""
    lines = [ln for ln in out.splitlines() if ln.strip()]
    whole = bool(lines) and re.match(r"skip\b", lines[-1]) and not any(re.match(r"(?:ok|FAIL)\b", ln) for ln in lines)
    return [(" (all of it)" if whole else "", " ".join(ln.split())) for ln in lines if re.match(r"skip\b", ln)]


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=max(2, min(6, (os.cpu_count() or 2))))
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--as-scheduled", action="store_true")
    ap.add_argument("--as-installed", action="store_true")
    ap.add_argument("--no-network", action="store_true")
    ap.add_argument("--changed", nargs="?", const="", default=None, metavar="REF")
    ap.add_argument("--part", default="1/1", metavar="K/N")
    a = ap.parse_args(argv)
    m = re.fullmatch(r"([1-9])/([1-9])", a.part)
    if not m or int(m.group(1)) > int(m.group(2)):
        ap.error("--part is K/N, like 1/2")
    global SCHEDULED, NO_NETWORK, LISTEN
    if a.no_network and os.environ.get("KIT_TESTS_NO_NETWORK") != "1":
        return no_network(argv)
    light = False
    if a.no_network:
        _loopback_up()
        NO_NETWORK = True
        LISTEN, light = listener()
    SCHEDULED = a.as_scheduled and os.name != "nt"
    want = {x for x in a.only}
    if a.changed is not None:
        ref, why = changed_since(a.changed or None)
        if ref is None:
            print("--changed: there's no tag to compare with, and no REF was given.")
            return 2
        want |= set(why)
        print(f"Changed since {ref}: {len(why)} test{'' if len(why) == 1 else 's'}" + (":" if why and not a.list else "."))
        if not a.list:
            for name in sorted(why):
                print(f"  {name}: {why[name]}")
        if not why:
            return 0
    if a.as_installed:
        n = as_installed()
        print(f"As an install has them: {n} files, with no .git, .github, docs or dist, in {ROOT}")
    skip = {x for x in a.skip}
    tests = []
    for p in sorted(TESTS.glob("test_*")):
        if p.suffix not in (".py", ".sh") or not p.is_file():
            continue
        if want and p.name not in want and p.stem not in want:
            continue
        if p.name in skip or p.stem in skip:
            continue
        tests.append(p)
    if m.group(2) != "1":
        tests = part_of(tests, int(m.group(1)), int(m.group(2)))
    if a.list:
        print("\n".join(p.name for p in tests))
        return 0
    if not tests:
        print("No tests matched.")
        return 1
    print(f"Running {len(tests)} test{'' if len(tests) == 1 else 's'} ({a.jobs} at a time; the timed ones alone, after), {a.timeout} s limit each, "
          f"with {sys.executable} ({sys.version.split()[0]})")
    if NO_NETWORK:
        print("With the network taken away, and proxy settings with it. Each test is listened to, and stops only when it makes a connection." if light else
              "With the network taken away, and proxy settings with it. Each test is listened to at every call it makes (this strace can't stop "
              "at connections only), so they run several times slower.")
    started = time.time()
    results = []
    par = [p for p in tests if p.name not in SERIAL]
    ser = [p for p in tests if p.name in SERIAL]
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for fut in cf.as_completed([pool.submit(run_one, p, a.timeout) for p in par]):
            name, rc, out, took = fut.result()
            results.append((name, rc, out, took))
            print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:<34} {took:6.1f}s  {last_line(out)}", flush=True)
    for group in [[p for p in ser if p.name in BESIDE]] + [[p] for p in ser if p.name not in BESIDE]:
        with cf.ThreadPoolExecutor(max_workers=max(1, min(len(group), a.jobs))) as pool:
            for name, rc, out, took in pool.map(lambda p: run_one(p, a.timeout), group):
                results.append((name, rc, out, took))
                print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:<34} {took:6.1f}s  {last_line(out)}", flush=True)
    failed = [r for r in results if r[1] != 0]
    for name, rc, out, _ in sorted(failed):
        print(f"\n===== {name} (exit {rc}) =====")
        lines = out.strip().splitlines()
        shown = [ln for ln in lines if ln.startswith(("FAIL", "Traceback", "  File", "Error", "E ")) or "Error" in ln]
        print("\n".join((shown or lines)[-60:]))
    skipped = [(name + mark, said) for name, _rc, out, _ in sorted(results) for mark, said in skips_in(out)]
    print("\nWhat was skipped:" + ("" if skipped else " nothing"))              # skips.py seen reads these (1.9.13)
    for name, said in skipped:
        print(f"SKIPPED {name}: {said[:200]}")
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed, in {time.time() - started:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
