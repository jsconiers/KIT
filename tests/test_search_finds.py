#!/usr/bin/env python3
"""Does search find it? (1.9.7) Common questions with their right answers, asked of a library of invented documents, so a change to
the index or to the search that loses one is seen by every release; and the questions you save yourself (kit-library asks), which
every index tries on your own library.

Run: python3 tests/test_search_finds.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE.parent / "shared/bin/kit-library"
n, fails = 0, []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-finds-")).resolve()
home = tmp / "home"
kit = home / "Claude/Agents/kit"
(kit / "library").mkdir(parents=True)
(kit / ".install/shared/morning").mkdir(parents=True)
(kit / ".install/shared/morning/config").write_text("")
sermons, work, notes = tmp / "sermons", tmp / "work", tmp / "notes"
for d in (sermons, work, notes):
    d.mkdir()
LONG = "123456" + "789012"          # a long number, put together here so no file of the repo holds one
DOCS = {
    sermons / "The Well at Noon.txt": "A sermon on John 4:5-14. The woman came to draw water at noon. Living water, and the thirst nothing else answers.\n",
    sermons / "Grace Enough.txt": "A sermon on grace. 2 Corinthians 12:9: My grace is sufficient. Paul's thorn, and strength made perfect in weakness.\n",
    sermons / "Running the Race.md": "# Running the Race\n\nHebrews 12:1-2. Runners lay aside every weight. Endurance, and the cloud of witnesses.\n",
    sermons / "Running the Race.rtf": "{\\rtf1 Hebrews 12:1-2. Runners lay aside every weight. Endurance, and the cloud of witnesses.}",
    work / "Payments cutover plan.md": "# Payments cutover\n\nThe cutover to the second region happens in March. Rollback takes forty minutes. Owner: the platform team.\n",
    work / "DR test results.txt": "Disaster recovery test, autumn. Failover of the ledger database took 12 minutes. Two runbooks were out of date.\n",
    work / "Vendor review - Northwind.txt": "Northwind's renewal: the contract ends in June. Their uptime claim was 99.95 percent and the measured figure was lower.\n",
    notes / "Café menu ideas.txt": "Crème brûlée, jalapeño cornbread, and a naïve attempt at soufflé.\n",
    notes / "O'Brien visit.txt": "Notes from the O'Brien visit: the roof, the gutters, and a quote for both.\n",
    notes / "Budget 2027.txt": "The budget for 2027: travel, books, and a new laptop. Account " + LONG + " is not to be found.\n",
}


def named(p, text):
    """A file whose name is Unicode on the disk, whatever this process's locale. Windows always keeps names that way. Elsewhere Python
    writes a name in the locale's bytes, and the commands below, which run with UTF-8, couldn't read "Café" back when the locale isn't."""
    if os.name == "nt":
        p.write_text(text, encoding="utf-8")
    else:
        with open(os.fsencode(str(p.parent)) + b"/" + p.name.encode("utf-8"), "wb") as f:
            f.write(text.encode("utf-8"))


for p, text in DOCS.items():
    named(p, text)
(kit / "library/collections.json").write_text(json.dumps({"version": 1, "output": {"folder": str(home / "Kit Output")}, "collections": [
    {"name": "sermons", "folders": [str(sermons)], "scripture": True, "weight": 1.2}, {"name": "work", "folders": [str(work)]}, {"name": "notes", "folders": [str(notes)]}]}))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
ENV.update(HOME=str(home), KIT_DIR=str(kit), KIT_LIBRARY_APP=str(tmp / "no-app"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1200].replace("\n", "\n     "))


def lib(*args):
    """The command runs with UTF-8 (ENV), so its words are read as UTF-8, and what it's asked reaches it as UTF-8 too: Windows hands
    a program its arguments in Unicode, and anywhere else they go as this process's locale would write them."""
    said = list(args) if os.name == "nt" else [a.encode("utf-8", "surrogateescape") for a in args]
    r = subprocess.run([sys.executable, str(LIB), *said], capture_output=True, encoding="utf-8", errors="replace", env=ENV, timeout=180)
    return r.returncode, r.stdout, r.stderr


def find(*args):
    rc, out, err = lib("search", *args, "--json")
    return [h["title"] for h in json.loads(out)["results"]] if rc == 0 and out.strip().startswith("{") else [f"(rc {rc}: {err.strip()[:200]})"]


rc, out, err = lib("index", "--quiet")
check(rc == 0, "the library is cataloged", out + err)

# ---- the questions, and the document each must find first (or among the first three)
FIRST = [
    (("living water",), "The Well at Noon", "two words from the middle of a sermon"),
    (("thirst",), "The Well at Noon", "one word"),
    (("grace sufficient",), "Grace Enough", "words that aren't side by side"),
    (('"strength made perfect"',), "Grace Enough", "a phrase in quotes"),
    (("runner",), "Running the Race", "a word in another form (runners)"),
    (("witness",), "Running the Race", "the singular of a plural"),
    (("cutover",), "Payments cutover plan", "a word in the title and the text"),
    (("roll*",), "Payments cutover plan", "the start of a word, with a star"),
    (("failover ledger",), "DR test results", "two words of a work document"),
    (("northwind uptime",), "Vendor review - Northwind", "a vendor's name and a word"),
    (("Northwind's",), "Vendor review - Northwind", "a name with an apostrophe s"),
    (("O'Brien",), "O'Brien visit", "a name with an apostrophe in it"),
    (("obrien gutters OR roof",), "O'Brien visit", "OR between two words"),
    (("creme brulee",), "Café menu ideas", "accents left off"),
    (("café",), "Café menu ideas", "an accent typed"),
    (("jalapeno",), "Café menu ideas", "ñ typed as n"),
    (("budget 2027",), "Budget 2027", "a year as a word"),
    (("--ref", "John 4:10"), "The Well at Noon", "a verse inside the passage a sermon cites"),
    (("--ref", "2 Cor 12:9"), "Grace Enough", "a book's short name"),
    (("--ref", "Hebrews 12"), "Running the Race", "a chapter alone"),
    (("weight", "--in", "sermons"), "Running the Race", "words within one collection"),
    (("--in", "work", "--type", "md"), "Payments cutover plan", "a collection and a kind of file, with no words"),
]
for args, want, what in FIRST:
    got = find(*args)
    check(got[:1] == [want], f"{what}: {' '.join(args)} finds {want} first", got)
NEVER = [((LONG,), "a long number in a document's text"), (("cutover", "--in", "sermons"), "a word that's only in another collection"), (("--ref", "John 5:1"), "a verse outside what's cited"),
         (("zzyzx",), "a word in no document"), (('"water living"',), "a phrase in the wrong order")]
for args, what in NEVER:
    got = find(*args)
    check(got == [], f"{what}: {' '.join(args)} finds nothing", got)
got = find("endurance")
check(got == ["Running the Race"], "a sermon kept as Markdown and as RTF is one hit, not two", got)
rc, out, err = lib("search", "endurance", "--json")
check([a["ext"] for a in json.loads(out)["results"][0]["also"]] in (["rtf"], ["md"]), "with the other named beside it", out)
for odd in ('"', "AND", "OR OR", "* *", "--", "(", "NEAR(", "title:", "a" * 300):
    rc, out, err = lib("search", odd)
    check(rc == 0 and "Traceback" not in err and "problem" not in err, f"what can't be a search ({odd[:12]!r}) is answered, not an error", out + err)

# ---- a file whose name isn't text: bytes that aren't UTF-8, which a disk outside macOS and Windows will keep
if os.name != "nt":
    raw = os.fsencode(str(notes)) + b"/Caf\xe9 from the old machine.txt"
    try:
        with open(raw, "wb") as f:
            f.write(b"A menu from the old machine: quenelles.\n")
        made = True
    except OSError:                           # this disk won't take such a name (a Mac's): there's nothing to try
        made = False
    if made:
        named(notes / "Tea list.txt", "Assam, oolong, and a smoky lapsang.\n")
        rc, out, err = lib("index")
        check(rc == 0 and "Traceback" not in err and "left out: 1 file whose name has bytes this computer can't read as text" in out, "one file with such a name is left out and said; the index goes on", out + err)
        check(find("lapsang")[:1] == ["Tea list"] and find("quenelles") == [] and find("living water")[:1] == ["The Well at Noon"], "the files beside it are read, and what was there is still found", find("lapsang"))
        os.remove(raw)
        (notes / "Tea list.txt").unlink()
        lib("index", "--quiet")

# ---- the questions you save, tried after every index
rc, out, err = lib("asks")
check(rc == 0 and "No questions saved" in out, "none saved yet", out + err)
rc, out, err = lib("search", "living water", "--json")
well = str(json.loads(out)["results"][0]["id"])
rc, out, err = lib("search", "cutover", "--json")
plan = str(json.loads(out)["results"][0]["id"])
check(lib("asks", "add", "living water", well)[0] == 0 and lib("asks", "add", "cutover rollback", plan)[0] == 0 and lib("asks", "add", "living water", well)[0] == 0, "two questions saved (one twice: it's kept once)")
check(len(json.loads((kit / "library/asks.json").read_text(encoding="utf-8"))["asks"]) == 2, "kept in library/asks.json", (kit / "library/asks.json").read_text(encoding="utf-8"))
rc, out, err = lib("asks")
check(rc == 0 and '1. "living water" should find The Well at Noon: found, 1st' in out and "2 of 2 still find their document" in out, "both found, and where", out + err)
check(lib("asks", "add", "!!!", well)[0] == 1 and lib("asks", "add", "x", "99999")[0] == 1, "a question with no word, or no such document, isn't saved")
for i in range(6):                            # six newer sermons that say it more: the saved one slips
    (sermons / f"Living Water {i}.txt").write_text("Living water. " * 12 + f"Sermon {i}.\n", encoding="utf-8")
rc, out, err = lib("index", "--quiet")
check(rc == 0 and "1 of your 2 saved questions no longer finds its document: kit-library asks" in out, "an index that changes what's found says so", out + err)
rc, out, err = lib("asks")
check(rc == 1 and '"living water" should find The Well at Noon: NOT in the first 5 (it\'s ' in out and "1 of 2 still find" in out, "and asks says which, and where it is now", out + err)
(work / "Payments cutover plan.md").rename(work / "Old plan.md.bak")
lib("index", "--quiet")
rc, out, err = lib("asks", "--json")
got = {g["q"]: g for g in json.loads(out)}
check(rc == 1 and got["cutover rollback"]["there"] is False and got["cutover rollback"]["place"] == 0, "a document that's gone from the catalog is told apart from one that's only lower down", out)
rc, out, err = lib("asks")
check("isn't in the catalog any more" in out, "in words too", out)
rc, out, err = lib("asks", "remove", "2")
check(rc == 0 and 'Removed: "cutover rollback"' in out and len(json.loads((kit / "library/asks.json").read_text(encoding="utf-8"))["asks"]) == 1, "one taken off by its number", out + err)
(kit / "library/asks.json").write_text('{"asks": [{"q": "broken')
rc, out, err = lib("index", "--quiet", "--full")
check(rc == 0 and "Kit couldn't read library/asks.json" in err and "weren't tried" in err, "saved questions that can't be read are said, not taken for none", out + err)

shutil.rmtree(str(tmp), ignore_errors=True)
print(f"\nsearch finds: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
