#!/usr/bin/env python3
"""Kit's automated checks. GitHub Actions runs them on every push; they also run locally:

  python3 .github/scripts/checks.py

1. Shell: `zsh -n` or `bash -n` on every shell script (by shebang, or .sh).
2. Python: every .py file, and every script whose shebang is python, compiles.
3. PowerShell: every .ps1 and .psm1 parses (needs pwsh).
4. Job templates: every .plist and .plist.template parses, with its placeholders filled in.
5. JSON: every .json file parses.
6. Personal details: when SCAN_PATTERNS is set (a repository secret, one regular expression per
   line), no tracked file matches any of them. Matches are reported by file, line, and pattern
   number, never by the pattern itself. A match ending in ".md" is a Claude Code @-import of a
   file, not an address, and isn't counted. The copyright line in LICENSE, and in the license of
   each third-party file Kit ships (LICENSES below), names the copyright holder on purpose and isn't
   scanned; the rest of each license is. The fourth Gospel's name in a Bible
   reference (a chapter and verse, a numbered letter, or the name alone in quotes, as in the library's
   table of books) isn't a person's name and isn't counted either, as in export_public.py.
7. Command registry: `kit-commands check`: every command in shared/bin is registered in shared/commands.json,
   and the lists written from it (the README's command tables, the installers' command lists, kit_setup.py's
   rules, kit_permissions.py's RECORD_COMMANDS) are current; DEPENDENCIES.md mentions every command.

Exits 1 if anything fails.
"""
import ast
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True).stdout
FILES = [ROOT / f for f in listed.splitlines() if f and (ROOT / f).is_file()]
fails = []
counts = {}


def rel(p):
    return str(p.relative_to(ROOT))


def shebang(p):
    try:
        with open(p, "rb") as fh:
            first = fh.readline(200).decode(errors="ignore")
    except OSError:
        return ""
    return first if first.startswith("#!") else ""


shell, py, ps, plists, jsons = [], [], [], [], []
for p in FILES:
    sb, name = shebang(p), p.name
    if name.endswith((".ps1", ".psm1")):
        ps.append(p)
    elif name.endswith(".py") or "python" in sb:
        py.append(p)
    elif name.endswith(".sh") or re.search(r"\b(zsh|bash|sh)\b", sb):
        shell.append((p, "bash" if re.search(r"\b(bash|sh)\b", sb) and "zsh" not in sb else "zsh"))
    elif name.endswith((".plist", ".plist.template")):
        plists.append(p)
    elif name.endswith(".json"):
        jsons.append(p)

# 1. Shell
for p, sh in shell:
    if not shutil.which(sh):
        fails.append(f"{rel(p)}: {sh} isn't installed, so it wasn't checked")
        continue
    r = subprocess.run([sh, "-n", str(p)], capture_output=True, text=True)
    if r.returncode:
        fails.append(f"{rel(p)}: {r.stderr.strip()[:300]}")
counts["shell scripts"] = len(shell)

# 2. Python
for p in py:
    try:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    except SyntaxError as e:
        fails.append(f"{rel(p)}:{e.lineno}: {e.msg}")
counts["Python files"] = len(py)

# 3. PowerShell
if ps:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        fails.append("pwsh isn't installed, so the PowerShell files weren't checked")
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False) as tf:
            tf.write("$bad = 0\n"
                     "foreach ($f in $args) {\n"
                     "  $errs = $null\n"
                     "  [void][System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$null, [ref]$errs)\n"
                     "  foreach ($x in $errs) { Write-Output (\"{0}:{1}: {2}\" -f $f, $x.Extent.StartLineNumber, $x.Message); $bad = 1 }\n"
                     "}\n"
                     "exit $bad\n")
        r = subprocess.run([pwsh, "-NoProfile", "-File", tf.name, *map(str, ps)], capture_output=True, text=True)
        os.unlink(tf.name)
        for line in (r.stdout + r.stderr).splitlines():
            if line.strip():
                fails.append(line.replace(str(ROOT) + os.sep, "").strip()[:300])
counts["PowerShell files"] = len(ps)

# 4. Job templates
for p in plists:
    text = p.read_text(encoding="utf-8").replace("{{USER}}", "runner").replace("{{HOME}}", "/Users/runner")
    try:
        plistlib.loads(text.encode())
    except Exception as e:  # noqa: BLE001
        fails.append(f"{rel(p)}: doesn't parse ({e})")
counts["job templates"] = len(plists)

# 5. JSON
for p in jsons:
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        fails.append(f"{rel(p)}: {e}")
counts["JSON files"] = len(jsons)

# 5a. Errors caught without a word (1.9.3): in the shared code, a handler for every kind of error says so (kit_logs.note()), prints,
# raises, uses the error, or has "quiet:" and a reason beside it. A brief section that quietly came back empty hid behind one.
def says_nothing(node, lines):
    if not (node.type is None or ast.unparse(node.type) in ("Exception", "BaseException")):
        return False
    body = [x for y in node.body for x in ast.walk(y)]
    if node.name and any(isinstance(x, ast.Name) and x.id == node.name for x in body) or any(isinstance(x, ast.Raise) for x in body):
        return False
    text = "\n".join(lines[node.lineno - 1:node.end_lineno])
    return not re.search(r"kit_logs\.note\(|\bprint\(|sys\.exit|exc_info|quiet: \w", text)


TREES = {}
if sys.version_info >= (3, 9):                 # (ast.unparse)
    for p in py:
        if rel(p).startswith("shared/"):
            text = p.read_text(encoding="utf-8")
            TREES[rel(p)] = tree = ast.parse(text)
            for n in ast.walk(tree):
                if isinstance(n, ast.ExceptHandler) and says_nothing(n, text.split("\n")):
                    fails.append(f"{rel(p)}:{n.lineno}: this catches every error and says nothing; call kit_logs.note(), or put 'quiet:' and why beside it")

# 5c. What Python 3.8 doesn't have (1.9.3): the oldest Kit promises to run on. A line that asks sys.version_info first is fine.
NEWER = {"is_relative_to": "3.9", "removeprefix": "3.9", "removesuffix": "3.9", "with_stem": "3.9", "randbytes": "3.9", "lcm": "3.9",
         "readlink": "3.9 on a path", "hardlink_to": "3.10", "pairwise": "3.10", "bit_count": "3.10", "batched": "3.12"}
for f, tree in TREES.items():
    lines = (ROOT / f).read_text(encoding="utf-8").split("\n")
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and "version_info" not in lines[n.lineno - 1]:
            name, owner = n.func.attr, getattr(n.func.value, "id", "")
            if name in NEWER and not (name == "readlink" and owner == "os"):
                fails.append(f"{f}:{n.lineno}: {name}() needs Python {NEWER[name]}, and Kit runs on 3.8")
            if name == "write_text" and any(k.arg == "newline" for k in n.keywords):
                fails.append(f"{f}:{n.lineno}: write_text(newline=) needs Python 3.10, and Kit runs on 3.8; use kit_save.text()")

# 5b. One list written out twice (1.9.3): a list of Kit's commands, sections, or folders in two files that share most of their
# names, so a name added to one and not the other goes unseen. TWICE names the pairs that are meant, with why.
TWICE = {
    ("kit-briefprep", "kit_audience.py"): "one is a test run's options for a few sections, the other who every section is for",
    ("kit_closed.py", "kit_privacy.py"): "one is the folders closed to texted questions and other models, the other what every folder holds and who may see it",
    ("kit_permissions.py", "kit_privacy.py"): "one is what no unattended run may change, the other what each file holds and who may see it",
}


def known_names():
    d = json.loads((ROOT / "shared/commands.json").read_text(encoding="utf-8"))
    names = {c["name"] for c in d["commands"] if "name" in c}
    names |= set(re.findall(r'^    P\("([a-z0-9-]+)"', (ROOT / "shared/kit_producers.py").read_text(encoding="utf-8"), re.M))
    names |= set(re.findall(r'^    "([a-z][\w./-]*)": \(', (ROOT / "shared/kit_privacy.py").read_text(encoding="utf-8"), re.M))
    return names | {n + "/" for n in names}


names, lists = known_names() if (ROOT / "shared/commands.json").is_file() else set(), []
for f, tree in TREES.items():
    for n in ast.walk(tree):
        items = n.elts if isinstance(n, (ast.Tuple, ast.List, ast.Set)) else n.keys if isinstance(n, ast.Dict) else []
        got = {x.value.rstrip("/") for x in items if isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value in names}
        if len(got) >= 6:
            lists.append((f, n.lineno, got))
for i, (f, a, x) in enumerate(lists):
    for g, b, y in lists[i + 1:]:
        if f != g and len(x & y) >= 6 and len(x & y) >= .7 * min(len(x), len(y)):
            pair = tuple(sorted((os.path.basename(f), os.path.basename(g))))
            if pair not in TWICE:
                fails.append(f"{f}:{a} and {g}:{b}: {len(x & y)} of the same names in both ({', '.join(sorted(x & y)[:4])}, ...); keep one list, or say why in TWICE")
counts["lists compared"] = len(lists)

# 5d. Text read or written without saying UTF-8 (1.9.3): Windows uses another encoding, and a file read that way and saved again is garbled.
# kit_queue.py's one is on purpose: a list an older Kit wrote there.
for f, tree in TREES.items():
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and str(f).startswith("shared/") and not str(f).endswith("kit_queue.py"):
            said = {k.arg for k in n.keywords} & {"encoding", None}
            if not said and (n.func.attr == "read_text" and not n.args or n.func.attr == "write_text" and len(n.args) < 2):
                fails.append(f'{f}:{n.lineno}: {n.func.attr} without encoding="utf-8"')

# 6. Personal details
# The fourth Gospel and its letters in Bible references, not a person: a chapter and verse after the name,
# a numbered letter, or the name alone in quotes (the library's table of books). Spelled in two parts so
# this line doesn't match the scan itself.
GOSPEL = "Jo" + "hn"
BIBLE = re.compile(rf'\b[123]\s+{GOSPEL}\b|\b{GOSPEL}(?=\s+\d)|(?<="){GOSPEL}(?=")|(?<=\'){GOSPEL}(?=\')')
patterns = [line for line in os.environ.get("SCAN_PATTERNS", "").splitlines() if line.strip()]
# Licenses whose copyright line names the holder on purpose: Kit's own, and the license of each third-party file Kit
# ships (kit-docsite's offline-search shim, iframe-worker, MIT). Only that line is skipped, only in these files.
LICENSES = {"LICENSE", "shared/docsite/template/docs/assets/javascripts/iframe-worker-LICENSE.txt"}
if patterns:
    rxs = [re.compile(x) for x in patterns]
    scanned = 0
    for p in FILES:
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for n, line in enumerate([rel(p)] + lines):
            if rel(p).replace(os.sep, "/") in LICENSES and line.startswith("Copyright "):
                continue   # names the copyright holder on purpose
            line = BIBLE.sub("BIBLE-BOOK", line)
            for i, rx in enumerate(rxs, 1):
                if any(not m.group(0).endswith(".md") for m in rx.finditer(line)):
                    fails.append(f"{rel(p)}:{n}: matches personal-details pattern #{i}")
    counts["files scanned for personal details"] = scanned
else:
    print("Personal-details scan skipped: SCAN_PATTERNS isn't set.")

# 7. Command registry
reg_check = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-commands"), "check", "--root", str(ROOT)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
if reg_check.returncode != 0:
    fails += [ln.strip()[:300] for ln in (reg_check.stderr or reg_check.stdout).splitlines() if ln.strip()] or \
        [f"kit-commands check failed (exit {reg_check.returncode})"]
else:
    counts["command registry (kit-commands check)"] = 1

for what, n in counts.items():
    print(f"checked {n} {what}")
if fails:
    print(f"\n{len(fails)} problem(s):")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("\nAll checks passed.")
