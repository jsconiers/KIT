"""Runs a long list of kit-library commands over a made-up library and writes down what each printed, what it returned, and what was left on disk
(1.9.13). Every folder is a throwaway one, there is no KitLibrary.app, and Markdown is made into HTML here, not Word. test_1913_splits.py compares it
with library-answers.json, which was recorded from kit-library as it was in 1.9.12, before its parts moved to modules of their own. A change to what a
command does on purpose records it again, and the diff shows everything else it touched.

  python3 tests/library_replay.py TOOL     print the account of TOOL (a kit-library), as JSON
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

MD = """# The *long* table & a <tag>

A paragraph with **bold**, _slanted_ and `code`, over
two lines, and a [link](https://example.com/a?b=1&c=2). 2*3*4 and snake_case_name stay.

- one
* two **strong**
+ three

1. first
2) second

> said *once*

| Name | Say \\| so |
|:-----|----:|
| a | **b** |
| c |

***
###### Small
Last line
- a list right after
| a table right after |
"""


def docx(path, *paras):
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paras)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="x"><w:body>{body}</w:body></w:document>')


def world(top):
    """A sermon folder with a folder inside that is a collection of its own, a book folder, and a work folder."""
    s, b, w = top / "Sermons", top / "Books", top / "Work"
    for d in (s / "Old/2019", s / "Series", s / "Assurance.scriv/Files/Data/A1", b / "Forty Day Devotional", w, top / "out", top / "home", top / "kit/letters"):
        d.mkdir(parents=True)
    put = lambda p, t: p.write_text(t, encoding="utf-8")  # noqa: E731
    docx(s / "Be patient Psalm 27.docx", "Wait on the Lord: be of good courage.", "Read Isaiah 40:31 and Rom 8:28 together.", "Account 123456789012.")
    put(s / "Be patient Psalm 27.txt", "Wait on the Lord, the plain copy.")
    put(s / "Grace bullets.md", "# Grace\nJohn 3:16 says love. Amazing grace.")
    put(s / "Old/2019/faith.txt", "An old sermon about faith. Hebrews 11:1.")
    put(s / "Series/hope one.txt", "Hope, part one. Romans 5:5.")
    put(s / "Assurance.scriv/Files/Data/A1/content.rtf", r"{\rtf1 Blessed assurance\par}")
    put(s / ".hidden.txt", "secret")
    put(s / "~$lock.docx", "lock")
    (s / "photo.jpg").write_bytes(b"\xff\xd8")
    (s / "choir.mp3").write_bytes(b"ID3")
    put(b / "Forty Day Devotional/Day 1.txt", "Rahab hid the spies (Joshua 2:1).")
    put(w / "design.txt", "Work design notes about the cutover.")
    put(top / "kit/letters/bank.txt", "A letter to the bank.")
    put(top / "note.md", MD)
    put(top / "plain.txt", "A plain note.")
    put(top / "odd: name.txt", "An odd name.")


STEPS = [[], ["collections"], ["--check"], ["index"], ["search", "x"], ["add"], ["add", "sermons", "TOP/nowhere"],
         ["add", "sermons", "TOP/Sermons", "--tag", "sermon,Pulpit Notes", "--scripture", "--about", "What was preached"],
         ["add", "old", "TOP/Sermons/Old", "--label", "Old sermons", "--tag", "old"], ["add", "books", "TOP/Books", "--tag", "book"], ["add", "Work Docs", "TOP/Work", "--tag", "work"],
         ["add", "letters", "TOP/kit/letters"], ["add", "books", "TOP/Books", "--label", "The books", "--images"], ["--check"], ["collections"], ["index"], ["index"], ["index", "sermons", "--full"], ["index", "nobody"],
         ["collections"], ["collections", "--json"], ["tags"], ["tags", "--json"], ["search", "wait"], ["search", "wait", "--json"], ["search", "grace", "--in", "The books"], ["search", "--ref", "Romans 5"],
         ["search", "faith", "--tag", "old"], ["search", "design"], ["search", "design", "--safe"], ["search", "letter", "--safe"], ["show", "1"], ["show", "1", "--text", "--chars", "20"], ["show", "1", "--json"], ["show", "99"],
         ["rule", "sermons", "*bullet*", "outline, draft"], ["rule", "sermons", "series"], ["rule", "sermons", "series", "series"], ["rule", "sermons", "x", "--"], ["rules", "sermons"], ["rules", "books"], ["rules"],
         ["unrule", "sermons", "9"], ["unrule", "sermons", "2"], ["unrule", "sermons", "two"], ["tag", "sermons", "sunday, Best of"], ["untag", "sermons", "best of", "missing"], ["tag", "sermons"], ["tag", "nobody", "x"],
         ["define", "outline", "short", "form"], ["define", "x"], ["about", "books", "Every", "book"], ["about", "books"], ["tags"], ["search", "grace", "--tag", "outline"],
         ["exclude", "sermons", "Series"], ["exclude", "sermons", "*.mp3"], ["exclude", "sermons"], ["include", "sermons", "Nope"], ["include", "sermons", "Series"], ["collections"], ["index", "sermons"],
         ["remove", "sermons", "TOP/Books"], ["remove", "old", "TOP/Sermons/Old"], ["remove", "old"], ["remove"], ["index"], ["tags"],
         ["output"], ["output", "Reports"], ["output", "poems"], ["output", "--json"], ["outbox"], ["outbox", "--brief"], ["outbox", "now"], ["mirror"], ["flush"], ["flush", "--quiet"],
         ["deliver"], ["deliver", "TOP/gone.txt"], ["deliver", "TOP/plain.txt", "--kind", "poems"], ["deliver", "TOP/plain.txt", "--sub", "../out"], ["deliver", "TOP/plain.txt", "TOP/note.md", "--name", "x"],
         ["add", "kit-output", "TOP/out", "--tag", "kit-output"], "MIRROR", ["output"], ["mirror"], ["deliver", "TOP/plain.txt"], ["deliver", "TOP/plain.txt"], ["deliver", "TOP/plain.txt", "--replace"],
         ["deliver", "TOP/note.md", "TOP/odd: name.txt", "--as-md", "--kind", "research", "--sub", "A/B", "--no-date"], ["deliver", "TOP/note.md", "--as-md", "--name", "2026-01-02 Named"],
         ["deliver", "TOP/Work/design.txt", "--no-date"], ["deliver", "TOP/plain.txt", "--kind", "reports", "--no-date"], ["mirror"], ["mirror", "--quiet"], ["search", "plain", "--in", "kit-output"],
         ["fetch", "1"], ["fetch", "1", "--to-phone", "--json"], ["fetch", "design"], ["fetch"], ["fetch", "TOP/Work/design.txt", "--to-phone"], ["fetch", "TOP/Work/design.txt"], ["fetch", "TOP/Sermons/Assurance.scriv"],
         "WAITING", ["outbox"], ["--check"], ["status"], [], ["flush"], ["flush"], ["outbox"], ["index"], ["asks", "add", "good courage", "1"], ["asks"], ["remove", "books"], ["collections"], ["covered", "grace"], ["nonsense"],
         "DAMAGED", ["collections"], ["--check"], ["flush"]]


def account(tool):
    top = pathlib.Path(tempfile.mkdtemp(prefix="library-")).resolve()
    world(top)
    kit = top / "kit"
    cfg = kit / "library/collections.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "XPC_"))}
    env.update(HOME=str(top / "home"), USERPROFILE=str(top / "home"), KIT_DIR=str(kit), KIT_TODAY="2026-12-06", KIT_LIBRARY_APP=str(top / "no-app"), KIT_PDFTEXT=str(top / "no-pdf"),
               TZ="America/New_York", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", LC_ALL="C")

    def plain(s):
        s = s.replace(str(top), "TOP")
        s = re.sub(r"\b\d{4}-\d\d-\d\d \d\d:\d\d\t", "WHEN\t", s)
        s = re.sub(r"\b\d+(\.\d+)? ?(bytes|KB|MB)\b", "SIZE", s)
        s = re.sub(r"\b\d+s\b", "Ns", re.sub(r"\d\d-[A-Z][a-z]{2}-\d{4}( \d\d:\d\d)?", "DAY", s))
        s = re.sub(r'("(?:mtime|added|indexed|size|modified)": )("?[\d.\-]+"?)', r"\1N", s)
        s = re.sub(r"took \d+m Ns", "took N", re.sub(r"indexed \d+h ago", "indexed Nh ago", s))
        return re.sub(r"\d{8}-\d{6}-[0-9a-f]{6}", "JOB", re.sub(r"(untrusted-text-)[0-9a-f]+", r"\1ID", s))

    def left():
        """Every file that came to be: the settings whole, and the names of the rest."""
        got = {"collections.json": plain(cfg.read_text(encoding="utf-8")) if cfg.exists() else None}
        for d in ("out", "phone", "kit/.install/library"):
            got[d] = sorted(plain(p.relative_to(top).as_posix()) + ("" if p.suffix == ".db" or ".db-" in p.name else ": " + plain(p.read_text(encoding="utf-8", errors="replace"))[:200])
                            for p in (top / d).rglob("*") if p.is_file() and ".db-" not in p.name and p.suffix != ".lock")
        return {k: v for k, v in got.items() if v}

    out = []
    for step in STEPS:
        if step == "MIRROR":
            c = json.loads(cfg.read_text(encoding="utf-8"))
            c["output"].update(folder=str(top / "out"), mirror=str(top / "phone"), classification={"reports": "work"})
            cfg.write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")
            continue
        if step == "WAITING":
            for name, m in (("20261201-090000-aaaaaa", {"kind": "other", "dir": "Other", "files": [{"file": "a.txt", "as": "left behind.txt"}]}),
                            ("20261201-090000-bbbbbb", {"kind": "other", "dir": "../..", "files": [{"file": "a.txt", "as": "out.txt"}]}), ("20261201-090000-cccccc", None)):
                job = kit / ".install/library/outbox" / name
                job.mkdir(parents=True)
                (job / "a.txt").write_text("waiting " + name, encoding="utf-8")
                if m:
                    (job / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            continue
        if step == "DAMAGED":
            cfg.write_text("{", encoding="utf-8")
            continue
        r = subprocess.run([sys.executable, str(tool)] + [a.replace("TOP", str(top)) for a in step], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120, cwd=str(top))
        out.append({"asked": " ".join(step), "code": r.returncode, "said": plain(r.stdout).splitlines(), "err": plain(r.stderr).splitlines(), "left": left()})
    before = {}
    for o in out:                                    # what is on disk only where it changed, so a diff shows the step that did it
        now = o.pop("left")
        for k, v in now.items():
            if before.get(k) != v:
                o[k] = v
        before = now
    page = subprocess.run([sys.executable, "-c", "import importlib.machinery as m, importlib.util as u, sys\nl = m.SourceFileLoader('lib', sys.argv[1])\nx = u.module_from_spec(u.spec_from_loader('lib', l))\nl.exec_module(x)\n"
                           "print(x.md_to_html(open(sys.argv[2], encoding='utf-8').read(), 'A <title> & more'))", str(tool), str(top / "note.md")], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    out.append({"asked": "the page a Markdown file becomes", "code": page.returncode, "said": page.stdout.replace("><", ">\n<").splitlines(), "err": page.stderr.splitlines()})
    return out


def compared(tool, answers):
    """The steps whose account isn't the recorded one: [(what was asked, recorded, now)]."""
    old, new = json.loads(pathlib.Path(answers).read_text(encoding="utf-8")), account(tool)
    gone = [(a["asked"], a, b) for a, b in zip(old, new) if a != b]
    return gone + ([("how many", len(old), len(new))] if len(old) != len(new) else [])


if __name__ == "__main__":
    print(json.dumps(account(pathlib.Path(sys.argv[1]).resolve()), indent=1, ensure_ascii=False))
