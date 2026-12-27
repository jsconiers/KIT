#!/usr/bin/env python3
"""Tests for the personal-details scan in .github/scripts/checks.py: the copyright line of Kit's LICENSE and of the
third-party license kit-docsite's template ships is skipped on purpose, and nothing else is. The rest of those
licenses, a copyright line in any other file, and a look-alike license file elsewhere are still scanned, and the
patterns are never printed. Runs checks.py in a throwaway repository with a pattern for email addresses in
SCAN_PATTERNS. The addresses and the pattern are put together at run time, so this file has none for the scan to find.

  python3 tests/test_checks_scan.py
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
CHECKS = REPO / ".github/scripts/checks.py"
if not CHECKS.is_file():                  # an install keeps Kit's tests and not the repository's own checks (1.9.9: it failed there)
    print("skip  needs the repository: .github/scripts/checks.py isn't part of an install")
    sys.exit(0)
SHIM_LICENSE = "shared/docsite/template/docs/assets/javascripts/iframe-worker-LICENSE.txt"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


AT = "@"
ADDR = "author" + AT + "mail.test"
EMAIL = r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-checks-scan-"))
(TMP / ".github/scripts").mkdir(parents=True)
shutil.copy(CHECKS, TMP / ".github/scripts/checks.py")
shutil.copy(CHECKS.with_name("leaves.py"), TMP / ".github/scripts/leaves.py")          # the reader of every write, which the checks ask (1.9.9)
FILES = {
    "LICENSE": f"Copyright (c) 2026 Example Author <{ADDR}>\n\nPermission is hereby granted.\nWrite to {ADDR}.\n",
    SHIM_LICENSE: f"Copyright (c) 2020-2022 Example Author <{ADDR}>\n\nPermission is hereby granted.\n"
                  f"Write to {ADDR}.\n",
    "shared/other/thing-LICENSE.txt": f"Copyright (c) 2026 Someone <{ADDR}>\n",
    "notes.md": f"Copyright (c) 2026 Someone <{ADDR}>\nA plain line.\n",
    "docs/guide.md": f"Ask {ADDR} for help.\nSee @memory/context.md for more.\n",
}
for rel, text in FILES.items():
    (TMP / rel).parent.mkdir(parents=True, exist_ok=True)
    (TMP / rel).write_text(text)
subprocess.run(["git", "init", "-q", str(TMP)], check=True)
subprocess.run(["git", "-C", str(TMP), "add", "-A"], check=True)


def scan(patterns):
    env = dict(os.environ, SCAN_PATTERNS=patterns)
    r = subprocess.run([sys.executable, str(TMP / ".github/scripts/checks.py")], capture_output=True, text=True,
                       env=env, cwd=str(TMP))
    out = r.stdout + r.stderr
    hits = set()
    for line in out.splitlines():
        m = re.match(r"\s*(.+):(\d+): matches personal-details pattern #(\d+)$", line)
        if m:
            hits.add((m.group(1).replace(os.sep, "/"), int(m.group(2))))
    return out, hits


out, hits = scan(EMAIL + "\n")
ok((SHIM_LICENSE, 1) not in hits, "the shim license's copyright line isn't reported", sorted(hits))
ok(("LICENSE", 1) not in hits, "LICENSE's copyright line isn't reported, as before", sorted(hits))
ok((SHIM_LICENSE, 4) in hits and ("LICENSE", 4) in hits, "the rest of each license is still scanned", sorted(hits))
ok(("notes.md", 1) in hits, "a copyright line in any other file is scanned", sorted(hits))
ok(("shared/other/thing-LICENSE.txt", 1) in hits, "a license file that isn't listed is scanned", sorted(hits))
ok(("docs/guide.md", 1) in hits and ("docs/guide.md", 2) not in hits,
   "an address anywhere else is found, and an @-import of a file isn't an address", sorted(hits))
ok(hits == {("LICENSE", 4), (SHIM_LICENSE, 4), ("shared/other/thing-LICENSE.txt", 1), ("notes.md", 1),
            ("docs/guide.md", 1)}, "nothing else is reported", sorted(hits))
ok(EMAIL not in out and ADDR not in out, "neither the pattern nor what it matched is printed", out[-600:])
ok("files scanned for personal details" in out, "the scan ran", out[-600:])

out, hits = scan("")
ok(not hits and "Personal-details scan skipped" in out, "with no patterns, the scan is skipped", out[-400:])

real = (REPO / SHIM_LICENSE)
ok(real.is_file() and real.read_text().startswith("Copyright "),
   "the exempted license is where checks.py expects it, with its copyright line first")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nchecks scan tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
