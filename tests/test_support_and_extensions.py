#!/usr/bin/env python3
"""Tests for the support bundle with made-up data (kit-sandbox bundle, kit_invent) and for your own commands checked
against a release's shared code (kit-schema extensions, kit_extensions), both 1.8.46. Made-up records only.

  python3 tests/test_support_and_extensions.py
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_invent  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-support-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1800]}"))


def run(tool, *args):
    env = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY="2026-12-21")
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True,
                       env=env, timeout=300)
    return r.returncode, r.stdout, r.stderr


# ---- made-up values with the real shape
QUEUE = """# Queue

## Sprint

## Zebulon

- [ ] **Order Quillfeather lamps** [work]: due 18-Dec-2026 ~45m (added 01-Dec-2026)
- [ ] **Order Quillfeather lamps** [work]: due 18-Dec-2026 ~45m (added 01-Dec-2026)
- [ ] **Pay Marguerite 1250 of 98,765**: due 22-Dec-2026

## Done
"""
inv = kit_invent.Inventor(kit_invent.words_of((REPO / "shared/kit_queue.py").read_text()))
inv.learn([QUEUE])
made = inv.text(QUEUE, "QUEUE.md")
rows = [ln for ln in made.splitlines() if ln.startswith("- [ ]")]
ok(not any(w in made.lower() for w in ("quillfeather", "zebulon", "marguerite", "lamps", "1250", "98,765")),
   "no value comes through", made)
ok(rows[0] == rows[1] and [len(a) for a in made.splitlines()] == [len(a) for a in QUEUE.splitlines()],
   "duplicates and lengths stay", made)
ok("## Sprint" in made and "## Done" in made and "due 18-Dec-2026" in made and "[work]" in made and "(added" in made,
   "the form and the dates stay", made)
nums = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]{2,}", re.sub(r"\d+-\w+-\d+", "", rows[2]))]
ok(len(nums) == 2 and nums[0] < nums[1] and 1000 <= nums[0] < 10000, "numbers keep their length and order", rows[2])
j = json.loads(inv.text(json.dumps({"state": "open", "Zebulon": ["Marguerite", 1250, True, None, 0.5]}), "x.json"))
ok(isinstance(j, dict) and "Zebulon" not in j and [type(v) for v in list(j.values())[-1]]
   == [str, int, bool, type(None), float], "JSON keeps its types", j)
ok(inv.text('{"a": ', "x.json").startswith('{"'), "damaged JSON stays damaged")

# ---- the bundle
(KIT / "errands.json").write_text('{"places": [{"name": "Quillfeather and Sons"')
rc, out, err = run("kit-sandbox", "bundle", "errands stops", "--run", "kit-errands list", "--file", "errands.json",
                   "--expect", "the list", "--write")
zips = list((KIT / "support").glob("*.zip"))
ok(rc == 0 and "It fails the same way." in out and len(zips) == 1 and (KIT / "support/.gitignore").exists(),
   "a damaged file fails the same way with made-up values", out + err)
if zips:
    z = zipfile.ZipFile(zips[0])
    everything = "\n".join(z.read(n).decode() for n in z.namelist())
    ok("Quillfeather" not in everything and str(TMP) not in everything and "Sons" not in everything,
       "nothing real, and no path of yours, in the zip", everything[:1500])
    readme = z.read("README.md").decode()
    ok("KIT_TODAY=2026-12-21 kit-errands list" in readme and "SHA-256" in readme and "the list" in readme
       and "files/errands.json" in z.namelist(), "the command, the versions, and what you expected", readme)
(KIT / "care").mkdir()
(KIT / "care/care-list.md").write_text("# Care list\n")
rc, out, err = run("kit-sandbox", "bundle", "x", "--run", "kit-errands", "--file", "care/care-list.md")
ok(rc != 0 and "is private" in err, "a private folder is refused, invented values or not", out + err)
rc, out, err = run("kit-sandbox", "bundle", "x", "--run", "rm -rf /")
ok(rc != 0 and "one of Kit's commands" in err, "only Kit's own commands are run", err)
(KIT / "errands.json").write_text(json.dumps({"places": [], "errands": []}))
rc, out, err = run("kit-sandbox", "bundle", "x", "--run", "kit-errands place remove Quillfeather", "--file", "errands.json")
ok(rc == 0 and "exit 1" in out and "Nothing saved" in out and "Quillfeather" not in out, "without --write: shown only", out + err)

# ---- what the 1.8.46 review found (1.8.47)
import kit_support  # noqa: E402
inv = kit_invent.Inventor({"note", "from"})
MIXED = "note: \u0418\u0432\u0430\u043d \u738b\u5c0f\u660e \u0645\u064f\u062d\u0645\u0651\u062f \u0905\u0928\u093f\u0932 Zo\u0065\u0301 " + "1234567890" * 2 + " " + "1234567890" + "123456789" + " 007\n"
inv.learn([MIXED])
made = inv.text(MIXED, "a.md")
ok(not kit_support.leftovers({"a.md": made}, [MIXED], inv) and made.startswith("note: ") and made.isascii(),
   "names in Cyrillic, Chinese, Arabic, Hindi, and accented letters are replaced, and 19 and 20 digit numbers", made)
ok([len(x) for x in re.findall(r"\d+", made)] == [20, 19, 3], "the numbers keep their lengths, a leading zero too", made)
ok(kit_support.leftovers({"README.md": "About \u0418\u0432\u0430\u043d"}, [MIXED], inv) == [("README.md", "\u0418\u0432\u0430\u043d")],
   "one left anywhere in the finished bundle is found")
ok(kit_support.made_args(["--from=Fictional", "--from", "Fictional", "-nFictional", "-v", "2026-12-21"], inv)[0]
   .startswith("--from=") and "Fictional" not in " ".join(kit_support.made_args(["--from=Fictional", "-nFictional"], inv)),
   "a value inside an option is replaced, and the option's name stays")
R = lambda e, o, err="": {"exit": e, "out": o, "err": err}  # noqa: E731
i2 = kit_invent.Inventor({"no", "records", "five", "matches", "stopped", "bad", "row"})
a = kit_support.outcome(R(0, "No records"), R(0, "Five matches"), i2)
ok(not a["same"] and not a["output"] and "ended normally" in a["why"], "two normal endings are no failure", a)
a = kit_support.outcome(R(0, "No records"), R(0, "Five matches"), i2, "No records")
ok(not a["same"] and "no longer prints" in a["why"], "--shows: gone with the made-up values", a)
ok(kit_support.outcome(R(0, "No records"), R(0, "No records"), i2, "no records")["same"]
   and kit_support.outcome(R(1, "", "stopped: bad row Ann"), R(1, "", "stopped: bad row Zug"), i2)["same"]
   and not kit_support.outcome(R(1, "", "stopped"), R(2, "", "stopped"), i2)["same"], "a failure that does match")
(KIT / "errands.json").write_text('{"places": [{"name": "\u0418\u0432\u0430\u043d Quillfeather"', encoding="utf-8")
before = len(list((KIT / "support").glob("*.zip")))
rc, out, err = run("kit-sandbox", "bundle", "it stops on Quillfeather", "--run", "kit-errands list", "--file", "errands.json", "--write")
ok(rc != 0 and "STILL IN IT" in out and "Quillfeather (in README.md)" in out and len(list((KIT / "support").glob("*.zip"))) == before,
   "a name you typed in the description stops the save", out[-900:] + err)
rc, out, err = run("kit-sandbox", "bundle", "it stops", "--run", "kit-errands add X --at=Quillfeather", "--file", "errands.json", "--write")
z = zipfile.ZipFile(sorted((KIT / "support").glob("*.zip"), key=lambda p: p.stat().st_mtime)[-1])
everything = "\n".join(n + "\n" + z.read(n).decode() for n in z.namelist())
ok(rc == 0 and "Quillfeather" not in everything and "\u0418\u0432\u0430\u043d" not in everything and "--at=" in everything,
   "the option's value isn't in the README either", out[-700:] + err)

# ---- your own commands against a release
own = KIT / ".install"
(own / "bin").mkdir()
(own / "brief.d").mkdir()
(own / "dryrun.d").mkdir()
rel = TMP / "release/shared"
(rel / "bin").mkdir(parents=True)
(rel / "kit_daily.py").write_text("def today():\n    return 1\n")
(rel / "kit_thing.py").write_text("LIMIT = 3\n\n\ndef load(path, *, desk, wait=1):\n    return path\n\n\ndef old(a, b=2):\n"
                                  "    return a\n\n\nclass Box:\n    def __init__(self, size):\n        self.size = size\n")
(rel / "bin/kit-tool").write_text("#!/usr/bin/env python3\nap.add_argument('--fast')\n")
(own / "bin/kit-good").write_text("""#!/usr/bin/env python3
import subprocess, sys
import kit_thing as kt
from kit_thing import Box
kt.load("x", desk="d")
kt.old(1)
print(kt.LIMIT, Box(2))
if hasattr(kt, "extra"):
    kt.extra()
subprocess.run([sys.executable, str(BIN / "kit-tool"), "--fast", "--quiet" if 0 else "x"])
""")
(own / "bin/kit-stale").write_text("""#!/usr/bin/env python3
import kit_thing
import kit_gone
kit_thing.load("x")
kit_thing.load("x", desk="d", retries=3)
kit_thing.old(1, 2, 3)
kit_thing.removed()
""")
(own / "brief.d/10-hook").write_text("#!/bin/zsh\n# kit-audience: personal\n# kit-nothing is only named here\n"
                                     "kit-tool --fast | grep x\nif kit-tool --slow; then\n  kit-missing brief\nfi\n")
(own / "desk").mkdir()
(own / "desk/kit-desk").write_text("#!/usr/bin/env python3\nprint('report')\n")       # a tool in a folder of its own
with open(own / "brief.d/10-hook", "a") as f:
    f.write("kit-desk report\n")
(own / "dryrun.d/mine.json").write_text(json.dumps([{"name": "x", "run": ["kit-tool", "--gone"]}]))
rc, out, err = run("kit-schema", "extensions", "--against", TMP / "release", "--json")
got = {r["file"]: [p["what"] for p in r["problems"]] for r in json.loads(out)["files"]}
ok(rc == 1 and got["bin/kit-good"] == [], "what fits is left alone, a guarded name too", got)
ok(got["bin/kit-stale"] == ["there's no module kit_gone", "kit_thing.load now needs desk",
                            "kit_thing.load has no argument retries", "kit_thing.old takes 2 argument(s), and this gives 3",
                            "kit_thing has no removed"], "each thing that no longer fits, by line", got["bin/kit-stale"])
ok(got["brief.d/10-hook"] == ["kit-tool no longer has --slow", "there's no command kit-missing"],
   "a shell hook: the option and the command; a comment isn't a call", got["brief.d/10-hook"])
ok(got["dryrun.d/mine.json"] == ["kit-tool no longer has --gone"], "a preview", got)
z = TMP / "KIT-9.9.9.zip"
with zipfile.ZipFile(z, "w") as f:
    for p in rel.rglob("*"):
        if p.is_file():
            f.write(p, f"KIT-9.9.9/shared/{p.relative_to(rel).as_posix()}")
rc, out, err = run("kit-schema", "extensions", "--against", z)
ok(rc == 1 and "bin/kit-stale, line 3: there's no module kit_gone (and 4 more)" in out, "a release's zip, and the report", out + err)
rc, out, err = run("kit-schema", "extensions", "--against", TMP)
ok(rc == 2 and "isn't a Kit release" in err, "a folder that isn't one", err)
for f in ("bin/kit-stale", "brief.d/10-hook", "dryrun.d/mine.json", "bin/kit-good"):
    (own / f).unlink()
(own / "bin/kit-mine").write_text("#!/usr/bin/env python3\nimport kit_daily as kd\nprint(kd.today(), kd.fmt(kd.today()))\n")
rc, out, err = run("kit-schema", "extensions")
ok(rc == 0 and "everything fits" in out, "against what's installed", out + err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nsupport and extension tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
