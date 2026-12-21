#!/usr/bin/env python3
"""Tests for kit-sandbox (1.8.40): a Kit home of invented records built beside Kit's folder (never in it), your sharing
settings copied in (an OneDrive folder pointed into the sandbox), a sample models.json when you have none, the fake
calendar and mail, and a sharing change tried on it: what PUBLISH_PERSONAL=on would newly publish, what splitting
delivery would send where, what a data-class default would newly let a second opinion take (never a care note), what
TEXTBACK=on would let a texted question read (never the closed folders), exit 1 when something new gets out, your
config untouched; and remove only a sandbox. Synthetic data only.

  python3 tests/test_sandbox.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-sandbox"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1800])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-sandbox-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
CFG = KIT / ".install/shared/morning/config"
CFG.write_text('OWNER_NAME="Alex"\nDELIVERY="imessage"\nPUBLISH_PERSONAL="off"\nONEDRIVE_PUBLISH_DIR="/nowhere/od"\n'
               'SECOND_OPINION_PROFILE="outside"\nTEXTBACK="off"\nAPI_SECRET_NAME="never copied"\n')
cfg_before = CFG.read_text()
SBX = TMP / "sandbox"
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-11-02", PYTHONDONTWRITEBYTECODE="1")
for k in ("DELIVERY", "DELIVERY_PERSONAL", "DELIVERY_WORK", "ONEDRIVE_PUBLISH_DIR", "PUBLISH_PERSONAL",
          "SECOND_OPINION_PROFILE", "SECOND_OPINION_DATA_CLASS", "TEXTBACK", "TEXTBACK_ASK"):
    ENV.pop(k, None)


def run(*a, **extra):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True,
                       env=dict(ENV, **extra), timeout=300)
    return r.returncode, r.stdout, r.stderr


rc, o, e = run("new", KIT / "inside")
ok(rc == 2 and "inside Kit's own folder" in e, "new: never inside Kit's folder", e)
rc, o, e = run("new", SBX)
cfg = (SBX / ".install/shared/morning/config").read_text()
ok(rc == 0 and (SBX / ".kit-sandbox").is_file() and "built a Kit home with invented records" in o
   and 'DELIVERY="imessage"' in cfg and f'ONEDRIVE_PUBLISH_DIR="{SBX.resolve() / "onedrive"}"' in cfg
   and "API_SECRET_NAME" not in cfg and "Sam Example" in cfg and "a sample models.json" in o,
   "new: invented records, your sharing settings copied (OneDrive pointed into the sandbox), nothing else", o + e + cfg)
ok((SBX / "care/sample-visit.md").is_file() and (SBX / "library/artifacts/ledger-hub/drafts/Ledger hub IA v1.0.md")
   .is_file() and (SBX / "briefs/2026-11-02.md").is_file(), "new: sample projects, a care note, the morning brief")
cal = subprocess.run([sys.executable, str(SBX / "bin/fake-calendar.py")], capture_output=True, text=True, env=ENV)
mail = subprocess.run([str(SBX / "bin/kitmail"), "inbox"], capture_output=True, text=True, env=ENV)
ok(json.loads(cal.stdout)[0]["title"] == "Architecture review: ledger hub" and "pat@example.com" in mail.stdout,
   "new: the fake calendar and mail answer", cal.stdout + mail.stdout + mail.stderr)
rc, o, e = run("new", SBX)
ok(rc == 2 and "a sandbox already" in e, "new: a sandbox there already needs --force", e)
(TMP / "busy").mkdir()
(TMP / "busy/thing.txt").write_text("x")
rc, o, e = run("new", TMP / "busy")
ok(rc == 2 and "isn't a sandbox" in e, "new: a folder that isn't empty and isn't a sandbox is refused", e)

rc, o, e = run("try", "PUBLISH_PERSONAL=on", "--dir", SBX)
lo = o.split("Newly let out:")[1].split("Newly held back:")[0] if "Newly let out:" in o else ""
ok(rc == 1 and "OneDrive: Prayer list: Two members in the hospital this week" in lo
   and "OneDrive: Money: The electric bill is due Friday" in lo and "OneDrive: Church: Deacons meet Thursday at 7" in lo
   and "Architecture review" not in lo and "Your own config is unchanged." in o,
   "try PUBLISH_PERSONAL=on: what OneDrive would newly get, nothing it already had; exit 1", o + e)
rc, o, e = run("try", "DELIVERY_WORK=outlook", "DELIVERY_PERSONAL=imessage", "--dir", SBX, "--json")
d = json.loads(o)
places = {(x["place"], x["item"]) for x in d["let_out"]}
back = {(x["place"], x["item"]) for x in d["held_back"]}
ok(rc == 1 and any(p == "outlook" and "Send the cutover plan" in i for p, i in places)
   and any(p == "imessage" and "[work]" in i for p, i in back) and d["now"]["DELIVERY_WORK"] == "",
   "try a split: the work text newly to Outlook, the [work] lines no longer to the phone", d)
rc, o, e = run("try", "SECOND_OPINION_DATA_CLASS=internal", "--dir", SBX)
ok(rc == 1 and "second opinion: library/artifacts/ledger-hub/drafts/Ledger hub GDS v0.2.md" in o
   and "second opinion: notes/reading-list.md" in o and "Payroll vendor memo" not in o and "care/" not in o
   and "journal/" not in o, "try a data-class default: unlabeled drafts newly go to the outside model; a confidential "
   "memo and the care note never do", o + e)
rc, o, e = run("try", "TEXTBACK=on", "--dir", SBX)
ok(rc == 1 and "texted questions: notes/reading-list.md" in o and "texted questions: QUEUE.md" in o
   and "care/" not in o and "church/" not in o and "journal/" not in o and "memory/personal" not in o,
   "try TEXTBACK=on: what a texted question could read, never the closed folders", o + e)
rc, o, e = run("try", "SECOND_OPINION_PROFILE=outside", "--dir", SBX)
ok(rc == 0 and "No difference" in o, "the same value: no difference, exit 0", o + e)
rc, o, e = run("try", "OWNER_NAME=Someone", "--dir", SBX)
ok(rc == 2 and "isn't a sharing setting" in e, "only the sharing settings can be tried", e)
rc, o, e = run("try", "--dir", TMP / "busy")
ok(rc == 2 and "no sandbox in" in e, "try: no sandbox there", e)
ok(CFG.read_text() == cfg_before, "your own config is never touched")

rc, o, e = run("remove", TMP / "busy", "--yes")
ok(rc == 2 and (TMP / "busy/thing.txt").exists(), "remove: only a sandbox", e)
rc, o, e = run("remove", SBX)
ok(rc == 2 and SBX.exists() and "--yes" in e, "remove asks for --yes", e)
rc, o, e = run("remove", SBX, "--yes")
ok(rc == 0 and not SBX.exists(), "remove --yes", o + e)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-sandbox tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
