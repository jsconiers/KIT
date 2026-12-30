#!/usr/bin/env python3
"""Tests for kit-render (1.8.15): a PDF and page images for a Word file or a deck, a contact sheet with checks (page
count, a blank page, fonts swapped), the default output folder in briefs/render/ (never beside the file), the file
itself left as it was, the Mac path through Word's sandbox folder (with a stand-in osascript: the copy goes in and
comes out, the PDF is copied back), a .pdf used as given, LibreOffice when it's installed, and the usage errors.
Synthetic files only; the page images need pdftoppm and say so when it's missing.

  python3 tests/test_render.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-render"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-render-"))
KIT = TMP / "kit"
KIT.mkdir()
HOME = TMP / "home"
HOME.mkdir()
BASE = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1")
PAGES = [["1 Purpose", "Retire the legacy transfer host.", "It runs on Server 2012."], [],
         ["2 Network design", "A firewall pair sits in each region."]]
pdf = F.pdf(TMP / "fixture.pdf", PAGES)
doc = F.docx(TMP / "Payments hub IA v1.3.docx", [("h1", "Purpose"), ("p", "Retire the legacy transfer host.")])
before = hashlib.sha256(doc.read_bytes()).hexdigest()


def run(*a, env=None):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True,
                       env=env or BASE, timeout=600)
    return r.returncode, r.stdout, r.stderr


fake = dict(BASE, KIT_RENDER_ENGINE="fake", KIT_RENDER_FAKE_PDF=str(pdf))
rc, out, err = run(doc, env=fake)
dest = KIT / "briefs/render/payments-hub-ia-v1-3"
ok(rc == 0 and (dest / "Payments hub IA v1.3.pdf").is_file(), "the PDF goes in briefs/render/<name>/", out + err)
ok("3 pages, made with fake" in out, "it says how many pages and how it was made", out)
ok(hashlib.sha256(doc.read_bytes()).hexdigest() == before and sorted(p.name for p in TMP.iterdir()
   if p.is_file()) == ["Payments hub IA v1.3.docx", "fixture.pdf"], "the file is left as it was; nothing beside it")
if shutil.which("pdftoppm"):
    imgs = sorted((dest / "pages").glob("page-*.png"))
    ok(len(imgs) == 3, "an image of every page", imgs)
    sheet = (dest / "contact.html").read_text()
    ok("pages/page-1.png" in sheet and "3 pages" in sheet and "made with fake" in sheet, "the contact sheet", sheet[:400])
    ok("pages that look blank: 2" in out and "looks blank" in sheet, "a blank page is pointed out", out)
else:
    print("skip the page images (pdftoppm not installed)")
rc, out, err = run(doc, "--json", "--out", TMP / "out", env=fake)
j = json.loads(out)
ok(rc == 0 and j["pages"] == 3 and j["pdf"].endswith("out/Payments hub IA v1.3.pdf") and j["engine"] == "fake",
   "--json and --out", j)
rc, out, err = run(doc, "--pdf-only", "--out", TMP / "pdfonly", env=fake)
ok(rc == 0 and not (TMP / "pdfonly/pages").exists() and (TMP / "pdfonly/Payments hub IA v1.3.pdf").is_file(),
   "--pdf-only makes no images", out + err)

# a PDF is used as given
rc, out, err = run(pdf, "--out", TMP / "given")
ok(rc == 0 and "made with the PDF as given" in out and (TMP / "given/fixture.pdf").is_file(), "a .pdf as given", out + err)

# two files: a folder each
deck = F.pptx(TMP / "Status deck.pptx", [("Status", ["Green"]), ("Next", ["Review"])])
rc, out, err = run(doc, deck, "--out", TMP / "two", env=fake)
ok(rc == 0 and (TMP / "two/payments-hub-ia-v1-3").is_dir() and (TMP / "two/status-deck").is_dir(),
   "several files: one folder each", out + err)
ok("the deck has 2 slides but the PDF 3 pages" in out, "a deck whose PDF has a different page count is pointed out",
   out)

# the Mac path: through Word's sandbox folder, with a stand-in osascript
fakebin = TMP / "bin"
fakebin.mkdir()
(fakebin / "osascript").write_text(f"""#!/bin/sh
# argv: -e SCRIPT IN OUT
echo "$4" > "{TMP}/osascript-args"
ls "$(dirname "$3")" > "{TMP}/sandbox-during"
cp "{pdf}" "$4"
""")
(fakebin / "osascript").chmod(0o755)
mac = dict(BASE, KIT_RENDER_ENGINE="mac-office", HOME=str(HOME), PATH=f"{fakebin}:{os.environ['PATH']}")
rc, out, err = run(doc, "--out", TMP / "mac", env=mac)
box = HOME / "Library/Containers/com.microsoft.Word/Data/kit-render"
ok(rc == 0 and "made with Microsoft Word (through its sandbox folder)" in out and (TMP / "mac/Payments hub IA v1.3.pdf")
   .is_file(), "Word saves the PDF in its sandbox folder and it's copied out", out + err)
during = (TMP / "sandbox-during").read_text() if (TMP / "sandbox-during").exists() else ""
ok("Payments hub IA v1.3-" in during and ".docx" in during and str(box) in (TMP / "osascript-args").read_text(),
   "the copy and the PDF are in Word's own container", during)
ok(box.is_dir() and not any(box.iterdir()), "the copies are removed afterwards", list(box.iterdir()) if box.is_dir() else "")
rc, out, err = run(deck, "--out", TMP / "mac2", "--pdf-only", env=mac)
ok(rc == 0 and (HOME / "Library/Containers/com.microsoft.Powerpoint/Data/kit-render").is_dir(),
   "a deck goes through PowerPoint's container", out + err)
(fakebin / "osascript").write_text("#!/bin/sh\necho 'execution error: Not authorized to send Apple events to "
                                   "Microsoft Word. (-1743)' >&2\nexit 1\n")
rc, out, err = run(doc, "--out", TMP / "mac3", env=mac)
ok(rc == 1 and "didn't let Kit control Microsoft Word" in err and "Privacy & Security > Automation" in err,
   "when macOS says no, it says where to allow it", err)

# from a throwaway home the real Word is never asked: it can't read a copy there, and shows "Grant Access" to whoever's at the screen (1.9.13)
if sys.platform == "darwin":
    (TMP / "apps/Microsoft Word.app").mkdir(parents=True)
    (fakebin / "osascript").write_text(f"#!/bin/sh\necho asked >> '{TMP}/word-asked'\nexit 1\n")
    plain = {k: v for k, v in mac.items() if k != "KIT_RENDER_ENGINE"}
    plain["KIT_RENDER_APPS"] = str(TMP / "apps")
    run(doc, "--out", TMP / "throwaway", "--pdf-only", env=plain)
    ok(not (TMP / "word-asked").exists(), "Word isn't asked to open a file from a throwaway home")
    rc, out, err = run(doc, "--out", TMP / "throwaway2", "--pdf-only", env=dict(plain, KIT_RENDER_ENGINE="office"))
    ok(rc == 1 and "throwaway home" in err and not (TMP / "word-asked").exists(), "asked for Office there, it says why not", err)

# LibreOffice, when it's here
if shutil.which("soffice") or shutil.which("libreoffice"):
    rc, out, err = run(doc, "--out", TMP / "lo", "--pdf-only", env=dict(BASE, KIT_RENDER_ENGINE="libreoffice"))
    ok(rc == 0 and "made with LibreOffice" in out and (TMP / "lo/Payments hub IA v1.3.pdf").is_file(),
       "LibreOffice makes the PDF", out + err)
else:
    print("skip LibreOffice (not installed)")
rc, out, _ = run("--engines")
ok(rc in (0, 1) and out.strip(), "--engines lists what this computer has", out)

# usage
rc, out, err = run(TMP / "missing.docx")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)
(TMP / "sheet.xlsx").write_text("x")
rc, out, err = run(TMP / "sheet.xlsx")
ok(rc == 2 and "can't render .xlsx" in err, "an unsupported kind: exit 2", err)
NOAPPS = TMP / "no-apps"                 # an Applications folder without Office, whatever this computer has
NOAPPS.mkdir()
rc, out, err = run(doc, env=dict(BASE, KIT_RENDER_ENGINE="office", KIT_RENDER_APPS=str(NOAPPS), HOME=str(HOME)))
ok(rc == 1 and "isn't installed" in err and "Traceback" not in err, "asked for Office where there's none: it says so",
   err)

# macOS keeping Kit out of Word's folder (App Data protection): a clear message, never a traceback
BLOCKED = TMP / "blocked-home"
(BLOCKED / "Library/Containers/com.microsoft.Word").mkdir(parents=True)
(BLOCKED / "Library/Containers/com.microsoft.Word/Data").write_text("not a folder")   # so making kit-render/ fails
rc, out, err = run(doc, "--out", TMP / "blocked", env=dict(mac, HOME=str(BLOCKED)))
ok(rc == 1 and "didn't let Kit put a copy where Microsoft Word can open it" in err and "Full Disk Access" in err
   and "KIT_RENDER_ENGINE=libreoffice" in err and "Traceback" not in err,
   "Word's folder out of reach: it says why and what to do", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-render tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
