#!/usr/bin/env python3
"""Is the light way of listening light? A program that makes 200,000 harmless calls, plain, listened to lightly, and at every call; and the same with threads, and under pwsh (1.10.1)."""
import os, re, subprocess, sys, tempfile, time
import run_tests as rt
CALLS = "import os\nfor _ in range(200000):\n    os.lstat('/')\n"
THREADS = "import os, threading\ndef f():\n    for _ in range(50000):\n        os.lstat('/')\nt = [threading.Thread(target=f) for _ in range(4)]\n[x.start() for x in t]\n[x.join() for x in t]\n"
PWSH = "foreach ($i in 1..40000) { [void][IO.File]::Exists('/etc/hostname') }"
NET = "foreach ($i in 1..3000000) { $x = $i * 2 }"
print(subprocess.run(["strace", "-V"], capture_output=True, text=True).stdout.splitlines()[0], "| kernel", os.uname().release)
way, light = rt.listener()
print("chosen:", " ".join(way), "light" if light else "every call")
env = dict(os.environ)
def t(front, cmd):
    b = time.time(); r = subprocess.run(front + cmd, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL); return time.time() - b, r.stderr.strip()[:300]
for name, cmd in (("python, 200,000 calls", [sys.executable, "-c", CALLS]), ("python, four threads", [sys.executable, "-c", THREADS]), ("pwsh, start only", ["pwsh", "-NoProfile", "-Command", "1"]),
                  ("pwsh, 40,000 file looks", ["pwsh", "-NoProfile", "-Command", PWSH]), ("pwsh, sums only", ["pwsh", "-NoProfile", "-Command", NET])):
    o = os.path.join(tempfile.gettempdir(), "x.txt"); base = ["strace", "-f", "-qq"]
    L = lambda tr: base + ["--seccomp-bpf", "-e", "trace=" + tr, "-o", o]
    for w, front in (("plain", []), ("light", way + ["-o", o]), ("light + set_robust_list", L("connect,set_robust_list")), ("light + rseq", L("connect,rseq")),
                     ("light + both", L("connect,rseq,set_robust_list")), ("light + exit", L("connect,rseq,set_robust_list,clone,clone3")), ("every call", ["strace", "-f", "-qq", "-e", "trace=connect", "-o", o])):
        s, err = t(front, cmd); print(f"{s:7.2f} s  {name}: {w}" + (f"   [{err}]" if err else ""), flush=True)
for w, front in (("plain", []), ("light", way + ["-o", os.devnull]), ("light + both", ["strace", "-f", "-qq", "--seccomp-bpf", "-e", "trace=connect,rseq,set_robust_list", "-o", os.devnull])):
    s, err = t(front, ["bash", "tests/test_runps1_replay.sh"]); print(f"{s:7.2f} s  the Windows runner's replay test: {w}", flush=True)
# what the kernel says of a program listened to lightly: is there a filter on it, and what does it cost against speculation
for front in ([], way + ["-o", os.devnull]):
    r = subprocess.run(front + [sys.executable, "-c", "print(open('/proc/self/status').read())"], capture_output=True, text=True)
    print("status", "light" if front else "plain", re.findall(r"(?:Seccomp\w*|Speculation\w*|TracerPid):\s*.*", r.stdout))
