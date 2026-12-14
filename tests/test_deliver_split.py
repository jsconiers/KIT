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

print()
print("split delivery tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
