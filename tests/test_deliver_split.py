#!/usr/bin/env python3
"""deliver.py with work and personal items going different ways (1.8.25): the personal channels never get the
run's whole text in place of a personal text it should have written. A missing personal text, an empty one, and an
explicit nothing (NO TEXT); a run with one text only (a failure notice), which still goes as it is; and kit-replay's
resend check, which reads a run's personal text the same way. Channels are stubs that record what they'd send.

Run: python3 tests/test_deliver_split.py
"""
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
sys.path.insert(0, str(SHARED))
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
os.environ["HOME"] = str(tmp)
briefs = tmp / "briefs"
briefs.mkdir()
cfg = tmp / "config"
cfg.write_text('DELIVERY_PERSONAL="stub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
import deliver  # noqa: E402

sent = []


def stub(ctx):
    sent.append((ctx.get("side"), ctx["text"]))
    return True


deliver.CHANNELS["stub"] = stub
WHOLE = "Kit · Mon 14-Dec\nTo-dos: WORKMARK review the ADR; PERSONALMARK call the roofer\nFull brief: briefs/2026-12-14.md"


def deliver_run(name="latest-text.txt", personal=None, work="Kit · Mon 14-Dec\nWORKMARK review the ADR\nFull brief"):
    for f in briefs.glob("*"):
        f.unlink()
    text = briefs / name
    text.write_text(WHOLE)
    stem = text.with_suffix("")
    if work is not None:
        pathlib.Path(f"{stem}-work.txt").write_text(work)
    if personal is not None:
        pathlib.Path(f"{stem}-personal.txt").write_text(personal)
    sent.clear()
    rc = deliver.main(["--mode", "morning", "--text", str(text), "--brief", str(briefs / "2026-12-14.md"),
                       "--config", str(cfg)])
    return rc, dict(sent)


rc, got = deliver_run(personal=None)
check("WORKMARK" not in got.get("personal", "") and "PERSONALMARK" not in got.get("personal", ""),
      "no personal text: the whole text never goes to the personal channel", got.get("personal", ""))
check("personal text wasn't written" in got.get("personal", "") and "briefs/2026-12-14.md" in got.get("personal", ""),
      "it gets a short notice naming the brief instead", got.get("personal", ""))
check(got.get("work", "").startswith("Kit · Mon 14-Dec\nWORKMARK"), "the work side gets its own text")
rc, got = deliver_run(personal="   \n")
check("WORKMARK" not in got.get("personal", "") and "wasn't written" in got.get("personal", ""),
      "an empty personal text: the same notice, not the whole text")
rc, got = deliver_run(personal="NO TEXT")
check("personal" not in got and "work" in got, "NO TEXT for the personal side: nothing goes there")
rc, got = deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer\nFull brief")
check(got.get("personal", "").startswith("Kit · Mon 14-Dec\nPERSONALMARK"), "a personal text goes as written")
rc, got = deliver_run(name="eod-text.txt", personal=None, work=None)
check("WORKMARK" not in got.get("personal", "") and "wasn't written" in got.get("personal", ""),
      "a run whose prompt writes both (the end of day) gets the notice even with no work text either")
rc, got = deliver_run(name="failure-morning.txt", personal=None, work=None)
check(got.get("personal") == WHOLE and "work" not in got,
      "a text with no versions at all (a failure notice) still goes to the personal side as it is")

# One side goes and the other doesn't (1.8.26): exit 3, a receipt per side and channel, and a resend of that side only.
def badstub(ctx):
    sent.append((ctx.get("side"), "FAILED:" + ctx["text"]))
    return False


deliver.CHANNELS["badstub"] = badstub
import json  # noqa: E402
cfg2 = tmp / "config2"
cfg2.write_text('DELIVERY_PERSONAL="badstub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
receipt = tmp / "receipt.json"


def deliver_part(conf, *extra):
    sent.clear()
    return deliver.main(["--mode", "morning", "--text", str(briefs / "latest-text.txt"), "--config", str(conf),
                         "--receipt", str(receipt), *extra])


deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer\nFull brief")
rc = deliver_part(cfg2)
r = json.loads(receipt.read_text()) if receipt.exists() else {}
check(rc == 3, "work goes, personal fails: exit 3 (in part), not 0", rc)
check(r.get("sides", {}).get("work", {}).get("state") == "sent"
      and r.get("sides", {}).get("personal", {}).get("state") == "failed"
      and r["sides"]["personal"]["channels"] == {"badstub": False} and r["sides"]["work"]["channels"] == {"stub": True},
      "the receipt has each side and each channel", r)
check("WORKMARK" not in receipt.read_text() and "PERSONALMARK" not in receipt.read_text(), "the receipt holds no text")
rc = deliver_part(cfg, "--only-failed", str(receipt))
got = dict(sent)
check(rc == 0 and "work" not in got and got.get("personal", "").startswith("Kit · Mon 14-Dec\nPERSONALMARK"),
      "a resend with the receipt sends only the personal side", (rc, got))
r2 = json.loads(receipt.read_text())
check(r2["sides"]["work"]["state"] == "sent before" and r2["sides"]["personal"]["state"] == "sent",
      "and its own receipt says the work side went before", r2)
cfg3 = tmp / "config3"
cfg3.write_text('DELIVERY_PERSONAL="badstub"\nDELIVERY_WORK="badstub"\nPHONE_APPROVALS="off"\n')
check(deliver_part(cfg3) == 1, "nothing goes: exit 1")
check(deliver.main(["--mode", "morning", "--text", str(briefs / "latest-text.txt"), "--channels", "badstub stub",
                    "--config", str(cfg)]) == 0, "one audience, one of two channels works: exit 0, as before")

# kit-replay reads a run's kept personal text the same way.
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
loader = importlib.machinery.SourceFileLoader("kit_replay", str(SHARED / "bin" / "kit-replay"))
spec = importlib.util.spec_from_loader("kit_replay", loader)
kr = importlib.util.module_from_spec(spec)
loader.exec_module(kr)
kit = tmp / "kit"
(kit / "briefs").mkdir(parents=True)
split_cfg = {"DELIVERY_PERSONAL": "imessage", "DELIVERY_WORK": "local"}
check(kr.resend_refusal(kit, split_cfg, "morning") is not None, "replay: no kept personal text, no resend")
(kit / "briefs/unsent-morning-personal.txt").write_text("")
check(kr.resend_refusal(kit, split_cfg, "morning") is not None, "replay: an empty one, no resend")
(kit / "briefs/unsent-morning-personal.txt").write_text("NO TEXT")
check(kr.resend_refusal(kit, split_cfg, "morning") is None, "replay: NO TEXT is a text (nothing goes, as at first)")
(kit / "briefs/unsent-morning-personal.txt").write_text("Kit · personal")
check(kr.resend_refusal(kit, split_cfg, "morning") is None, "replay: a kept personal text can be resent")
(kit / "briefs/unsent-morning-personal.txt").unlink()
(kit / "briefs/unsent-morning.receipt.json").write_text(json.dumps(
    {"sides": {"personal": {"state": "sent"}, "work": {"state": "failed"}}}))
check(kr.failed_sides(kit, "morning") == {"work"} and kr.resend_refusal(kit, split_cfg, "morning") is None,
      "replay: when the personal side went, only the work side is resent, with no personal version needed")
(kit / "briefs/unsent-morning.receipt.json").write_text(json.dumps(
    {"sides": {"personal": {"state": "failed"}, "work": {"state": "sent"}}}))
check(kr.resend_refusal(kit, split_cfg, "morning") is not None,
      "replay: when the personal side is the one to resend, its version is still required")

print()
print("split delivery tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
