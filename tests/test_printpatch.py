#!/usr/bin/env python3
"""Tests for kit-printpatch, self-checking printed patches (1.8.15): print (the cover: SHA-256, lines, newline at the
end, commits with their subjects decoded, files with blob hashes and pages; rows with line checks; notes for tabs,
characters outside ASCII by code point, trailing spaces, and CR; long lines wrapped never beside a space; notes
wrapped; pages that hold whole lines; HTML and text), and rebuild from a transcript with the usual misreads (a tab
typed as ->, dashes and curly quotes typed plain, an em dash as --, a no-break space as a space, trailing spaces
dropped or typed as dots, a lost leading space, a doubled space, 1 read as l, a wrapped line), byte for byte, with
git apply --check. Then what it refuses: a line it can't resolve, a missing line, a wrong SHA-256, a page whose
check fails, and --force. Synthetic repositories only.

  python3 tests/test_printpatch.py
"""
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-printpatch"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-printpatch-"))
G = TMP / "repo"
G.mkdir()


def git(*a):
    return subprocess.run(["git", "-C", str(G), *a], capture_output=True, text=True, check=True).stdout


git("init", "-q")
git("config", "user.email", "test@example.com")
git("config", "user.name", "Test")
git("config", "core.autocrlf", "false")
(G / "a.py").write_bytes("def f(x):\n\treturn x\n\nprint(\"plain\")\n".encode("utf-8"))      # LF, on Windows too
(G / "win.txt").write_bytes(b"Line one\r\nLine two\r\n")
git("add", ".")
git("commit", "-qm", "init")
(G / "a.py").write_bytes(("def f(x):\n\treturn x  # en – and em — dashes, ‘quotes’ and "
                         "“double”\n\nprint(\"plain\")   \nprint(\"no break\")\nversion = \"1.0.1\"\n"
                         "x = '" + "word " * 40 + "'\n").encode("utf-8"))
(G / "win.txt").write_bytes(b"Line one\r\nLine 2 changed\r\n")
git("commit", "-qam", "Change things — with an em dash")
git("format-patch", "-1", "-o", str(TMP / "out"), "-q")
PATCH = next((TMP / "out").glob("*.patch"))
DATA = PATCH.read_bytes()
git("reset", "-q", "--hard", "HEAD~1")              # so the patch applies again

rc, out, err = run("print", PATCH, "--text", "-o", TMP / "p.txt", "--rows", "30")
txt = (TMP / "p.txt").read_text(encoding="utf-8")
lines = DATA.decode("utf-8").split("\n")[:-1]
ok(rc == 0 and f"{len(lines)} lines on 2 pages after the cover" in out, "print --text", out + err)
ok("SHA-256 of the patch: " + " ".join(hashlib.sha256(DATA).hexdigest()[i:i + 8] for i in range(0, 64, 8)) in txt
   and f"Lines: {len(lines)} · Bytes: {len(DATA)} · Ends with a newline: yes" in txt, "the cover's hash and counts",
   txt[:600])
ok("Change things — with an em dash" in txt and re.search(r"  a\.py  [0-9a-f]{7}\.\.[0-9a-f]{7}  p\. 1", txt)
   and re.search(r"win\.txt  [0-9a-f]{7}\.\.[0-9a-f]{7}  p\. 2", txt), "commits decoded, files with blobs and pages",
   txt[:900])
row = next(r for r in txt.split("\n") if r.startswith(tuple(f"{n:05d} " for n in range(1, 99))) and "en –" in r)
n = int(row[:5])
ok(row[6:10] == hashlib.sha256(lines[n - 1].encode()).hexdigest()[:4] and "+→return x" in row,
   "a row: number, check, and a tab shown as an arrow", row)
after = txt.split(row, 1)[1].split("\n")[1:4]
ok(after[0].strip() == "note | col 2 TAB; col 18 U+2013 EN DASH; col 27 U+2014 EM DASH"
   and after[1].strip().startswith("note | col 37 U+2018 LEFT SINGLE QUOTATION MARK"), "notes, by column, wrapped",
   after)
ok('+print("plain")···' in txt and "note | end 3 spaces" in txt and "note | end CR" in txt
   and "+print(\"no◊break\")" in txt and "note | col 11 U+00A0 NO-BREAK SPACE" in txt,
   "trailing spaces, CR, and a character you can't see", txt)
conts = [r for r in txt.split("\n") if r.strip().startswith("cont |")]
ok(len(conts) == 2 and all(not r.endswith(" ") for r in txt.split("\n") if "| x = 'word" in r)
   and all(not c.split("| ", 1)[1].startswith(" ") for c in conts), "long lines wrap, never beside a space", conts)
pages = [p for p in txt.split("\f")[1:]]
ok(all(len([r for r in p.split("\n") if re.match(r"^\s*(\d{5} [0-9a-f]{4}|cont|note) ", r)]) <= 30 for p in pages)
   and re.search(r"Page 1 of 2 · page check [0-9a-f]{8} · lines 1-\d+", txt), "pages of whole lines, within --rows")
rc, out, _ = run("print", PATCH, "-o", TMP / "p.html")
h = (TMP / "p.html").read_text(encoding="utf-8")
ok(rc == 0 and h.startswith("<!doctype html>") and "page-break-after:always" in h and "<span class=\"note\">" in h,
   "print as HTML", h[:300])

# ---- a transcript with the usual misreads --------------------------------------------------------------------------
num = {}
for r in txt.split("\n"):
    m = re.match(r"^(\d{5}) [0-9a-f]{4} \|", r)
    if m:
        num[int(m.group(1))] = r


def which(snippet):
    return next(k for k, r in num.items() if snippet in r)


L_TAB, L_DASH, L_DEF = which("-→return"), which("en –"), which("|  def f")
L_TRAIL, L_NBSP, L_VER, L_IDX = which('plain")·'), which("no◊"), which('version = "1.0.1"'), which("index ")
L_STAT = which("files changed")
out_rows = []
for r in txt.split("\n"):
    k = int(r[:5]) if re.match(r"^\d{5} ", r) else None
    if k in (L_TAB, L_DASH):
        r = (r.replace("→", "->").replace("–", "-").replace("—", "--").replace("‘", "'")
             .replace("’", "'").replace("“", '"').replace("”", '"'))
    elif k == L_DEF:
        r = r.replace("|  def", "| def")
    elif k == L_TRAIL:
        r = r.replace("···", "...")
    elif k == L_NBSP:
        r = r.replace("◊", " ")
    elif k == L_VER:
        r = r.replace("1.0.1", "1.0.l")
    elif k == L_STAT:
        r = r.replace("changed, ", "changed,  ")
    out_rows.append(r)
tr = "\n".join(out_rows).replace("·\nnote", "\nnote")
(TMP / "t.txt").write_text(tr, encoding="utf-8")
rc, out, err = run("check", TMP / "t.txt")
ok(rc == 0 and "Every line checks out (4 repaired), and the SHA-256 matches the cover's" in out,
   "check: every misread resolved", out + err)
ok(f"fixed line {L_DEF} " in out and f"fixed line {L_TRAIL} " in out and f"fixed line {L_VER} " in out
   and f"fixed line {L_STAT} " in out and f"line {L_DASH} " not in out, "repairs are listed; notes need none", out)
rc, out, err = run("rebuild", TMP / "t.txt", "-o", TMP / "rebuilt.patch", "--repo", G)
ok(rc == 0 and (TMP / "rebuilt.patch").read_bytes() == DATA, "rebuild: byte for byte", out + err)
ok("it applies cleanly" in out and "nothing was applied" in out and git("status", "--porcelain") == "",
   "git apply --check, and nothing applied", out)

# ---- what it refuses -----------------------------------------------------------------------------------------------
bad = tr.replace(num[L_IDX][11:], num[L_IDX][11:].replace("index", "lndcx").replace("..", ". ."))
(TMP / "bad.txt").write_text(bad, encoding="utf-8")
rc, out, err = run("rebuild", TMP / "bad.txt", "-o", TMP / "bad.patch")
ok(rc == 1 and f"FAIL  line {L_IDX} " in out and "not written" in err and not (TMP / "bad.patch").exists(),
   "a line it can't resolve: nothing written", out + err)
rc, out, err = run("rebuild", TMP / "bad.txt", "-o", TMP / "bad.patch", "--force")
ok(rc == 1 and "UNVERIFIED" in out and (TMP / "bad.patch").exists(), "--force writes it, marked unverified", out)
gone = "\n".join(r for r in tr.split("\n") if not r.startswith(f"{L_NBSP:05d} "))
(TMP / "gone.txt").write_text(gone, encoding="utf-8")
rc, out, _ = run("check", TMP / "gone.txt")
ok(rc == 1 and f"MISSING lines {L_NBSP}" in out and "incomplete" in out, "a missing line", out)
sha = hashlib.sha256(DATA).hexdigest()
wrong = tr.replace(" ".join(sha[i:i + 8] for i in range(0, 64, 8)), " ".join(("0" * 8,) * 8))
(TMP / "wrong.txt").write_text(wrong, encoding="utf-8")
rc, out, err = run("rebuild", TMP / "wrong.txt", "-o", TMP / "wrong.patch")
ok(rc == 1 and "doesn't match the cover's" in out and not (TMP / "wrong.patch").exists(), "a wrong SHA-256", out)
pc = re.search(r"Page 1 of 2 · page check ([0-9a-f]{8})", tr).group(1)
(TMP / "page.txt").write_text(tr.replace(pc, "deadbeef"), encoding="utf-8")
rc, out, _ = run("check", TMP / "page.txt")
ok(rc == 0 and "note  page 1: its page check doesn't match, but the whole patch's SHA-256 does" in out,
   "a misread page check, with the SHA-256 to vouch for the lines", out)
nosha = re.sub(r"SHA-256 of the patch:[^\n]*\n", "", tr.replace(pc, "deadbeef"))
(TMP / "nosha.txt").write_text(nosha, encoding="utf-8")
rc, out, err = run("rebuild", TMP / "nosha.txt", "-o", TMP / "nosha.patch")
ok(rc == 1 and "FAIL  page 1: page check fails" in out and not (TMP / "nosha.patch").exists(),
   "without the SHA-256, a page check that fails stops the rebuild", out + err)
(TMP / "nosha2.txt").write_text(re.sub(r"SHA-256 of the patch:[^\n]*\n", "", tr), encoding="utf-8")
rc, out, _ = run("check", TMP / "nosha2.txt")
ok(rc == 0 and "the cover's SHA-256 wasn't found" in out, "without the SHA-256, the page checks vouch", out)
rc, out, err = run("check", TMP / "nothing.txt")
ok(rc == 2 and "no such file" in err, "a missing transcript", err)
(TMP / "junk.txt").write_text("hello\n")
rc, out, err = run("check", TMP / "junk.txt")
ok(rc == 2 and "no numbered rows" in err, "not a transcript", err)
(TMP / "bin.patch").write_bytes(b"\xff\xfe\x00bad")
rc, out, err = run("print", TMP / "bin.patch")
ok(rc == 2 and "isn't UTF-8" in err, "a patch that isn't UTF-8", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-printpatch tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
