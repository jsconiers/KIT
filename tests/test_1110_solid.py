#!/usr/bin/env python3
"""Answers that don't turn on where, how or by whom a command is started (items 182 to 185 and 263 to 266), a case or more each: what's kept
and for how long, a folder's order, a refusal's code, the current folder, a label that changes, a reader that leaves, a no, and one word for
one action. Invented data in throwaway Kits; no network, no mail, no model.

Run: python3 tests/test_1110_solid.py"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
import kit_examples  # noqa: E402
import kit_kept  # noqa: E402
import kit_listen  # noqa: E402
import kit_order  # noqa: E402
import kit_refusals as kr  # noqa: E402

fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-solid-")).resolve()
CODE = sorted(p for d in ("shared", "shared/bin", "shared/morning", "shared/ppmx") for p in (REPO / d).glob("*")
              if p.is_file() and (p.suffix == ".py" or not p.suffix and p.read_bytes()[:40].startswith(b"#!/usr/bin/env python3")))


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def load(path, name):
    ld = importlib.machinery.SourceFileLoader(name, str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))
    ld.exec_module(m)
    return m


# ---- 182: what's kept, and until when
# Kept between calls, and not an answer used again: what a command has open, said, or been asked to do.
STATE = {"kit-backup:DIR_OVERRIDE", "kit-briefprep:KEPT", "kit-links:SHOWN", "kit_amounts:_SEEN", "kit_closed:_HELD", "kit_door:_said", "kit_door:_shut", "kit_door:_scratch", "kit_door:_to",
         "kit_door:_root", "kit_ledger:_READ", "kit_ledger:_HELD", "kit_ledger:_SINCE", "kit_ledger:_SAVING", "kit_queue:_held", "kit_queue:_after", "kit_readtrace:_on", "kit_readtrace:_real",
         "kit_textbase:LISTED", "kit_textout:UNSURE", "kit_undo:_run", "kit_unreplied:JOINED", "team_dashboard:TEMPLATE_ARG"}
found = set().union(*(kit_kept.kept_in(p) for p in CODE))
ok(len(found) > 20 and not found - STATE - set(kit_kept.MEMORY), "every list a command keeps between calls is declared in kit_kept.MEMORY, or is no answer (STATE here)",
   sorted(found - STATE - set(kit_kept.MEMORY)))
ok(not set(kit_kept.MEMORY) - found, "and nothing's declared that isn't kept any more", sorted(set(kit_kept.MEMORY) - found))
probe = put(TMP / "kit_new.py", "import functools\n_seen = {}\n\n\n" "@functools.lru_cache(None)\ndef a():\n    return 1\n\n\ndef b(k, held={}):\n    _seen[k] = 1\n")
ok(kit_kept.kept_in(probe) == {"kit_new:_seen", "kit_new:a", "kit_new:held"}, "a new one is seen, whichever way it's kept", kit_kept.kept_in(probe))
files = set()
for p in CODE:
    files |= {"cache/" + m for m in re.findall(r"""(?:\.install|\.install/)?["' /]*\bcache["']?\s*/\s*f?["']?([a-z][a-z0-9-]*(?:\.[a-z]+)?)""", p.read_text(encoding="utf-8")) if "-" in m or "." in m or m in ("ahead", "hooks")}
declared = {w.split("*")[0] for w, *_r in kit_kept.FILES} | set(kit_kept.NOTES)
loose = sorted(f for f in files if not any(f.startswith(d.rstrip("/")) or d.startswith(f) for d in declared))
ok(len(files) >= 8 and not loose, "every file Kit keeps in .install/cache is declared", loose)

with kit_listen.Kit(REPO) as k:
    code, out, err, _h = k.run(["kit-storage", "kept"])
    ok(code == 0 and all(f".install/{w}" in out for w, *_r in kit_kept.FILES) and "Read afresh every time" in out, "kit-storage kept prints the table", out + err)
    # a certificate's date belongs to the site it was looked up for
    os.environ["KIT_DIR"] = str(k.kit)
    ex = load(REPO / "shared/bin/kit-expiry", "solid_expiry")
    ex.cert_expiry = lambda host: ex.dt.date(2027, 6, 1)
    item, day = {"name": "site certificate", "check": "cert", "host": "old.example.org"}, ex.dt.date(2026, 12, 1)
    ex.rows_for({"items": [item]}, day, live=True)
    kept = ex.rows_for({"items": [item]}, day, live=False)[0]["date"]
    moved = ex.rows_for({"items": [dict(item, host="new.example.org")]}, day, live=False)[0]
    ok(kept == ex.dt.date(2027, 6, 1) and moved["date"] is None and "not looked up yet" in moved["note"], "a looked-up date is used until the next lookup, but not for another site", f"{kept} {moved}")
    put(k.kit / ".install/logs/expiry-cache.json", {"site certificate": "2027-06-01"})
    ok(ex.rows_for({"items": [item]}, day, live=False)[0]["date"] == kept, "a date kept by the Kit before this one, by the item's name alone, still shows")
    del os.environ["KIT_DIR"]
    # a document that's changed since it was cataloged
    doc = put(k.lib / "artifacts/Alpha/plan.md", "# Plan\n\nThe first words, about a heron.\n")
    put(k.kit / "library/collections.json", {"collections": [{"name": "work", "label": "Work", "folders": [str(k.lib / "artifacts")]}]})
    k.run(["kit-library", "index"])
    code, out, err, _h = k.run(["kit-library", "show", str(doc), "--text"])
    before = "heron" in out and "Note:" not in out
    put(doc, "# Plan\n\nThe second words, about a kingfisher and its nest.\n")
    os.utime(doc, (1790000000, 1790000000))
    code, after, err, _h = k.run(["kit-library", "show", str(doc), "--text"])
    ok(before and "kingfisher" in after and "heron" not in after and "read again" in after, "a cataloged document that's changed is read again, and says so", out + after + err)
    doc.unlink()
    code, gone, err, _h = k.run(["kit-library", "show", str(doc), "--text"])
    ok("isn't there now" in gone, "one that's gone says its words are from before", gone + err)

# ---- 183 and 185: the same answer from any folder, in any language, whatever order the disk lists files in
ORDER = '''import functools as _f
import os as _o
if _o.environ.get("SOLID_ORDER"):
    _back, _sd, _ld = _o.environ["SOLID_ORDER"] == "back", _o.scandir, _o.listdir

    class _S:
        def __init__(self, p):
            with _sd(p) as i:
                self.r = iter(sorted(i, key=lambda e: e.name, reverse=_back))

        def __iter__(self):
            return self

        def __next__(self):
            return next(self.r)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def close(self):
            pass
    _o.scandir = _f.partial(lambda p=".": _S(p))               # partial: pathlib before Python 3.11 keeps these two in a class, where a function would be a method
    _o.listdir = _f.partial(lambda p=".": sorted(_ld(p), reverse=_back))
'''
NAMES = ["Zebra v1.0.md", "apple v2.0.md", "\u00c9clair v1.0.md", "\u00e9clair v3.0-b.md", "IA-Foo-v1.2.md", "IA-Foo-v1.10.md", "GDS-Foo-v1.2.md", "GDS-Foo-v1.10.md", "item 10.md", "item 2.md"]
FORMS = [["kit-360", "alpha"], ["kit-project", "quiet", "alpha"], ["kit-project", "list"], ["kit-links", "alpha"], ["kit-trace", "alpha"], ["kit-questions", "list", "alpha"], ["kit-signoff", "status", "alpha"],
         ["kit-review-loop", "status", "alpha"], ["kit-lent"], ["kit-drift"], ["kit-expiry"], ["kit-logs"], ["kit-commands", "list"], ["kit-dates"], ["kit-techdebt"]]
WAYS = {"as it is": ("empty", {"SOLID_ORDER": "on", "LC_ALL": "C", "LANG": "C"}), "listed backwards, in Swedish": ("empty", {"SOLID_ORDER": "back", "LC_ALL": "sv_SE.UTF-8", "LANG": "sv_SE.UTF-8"}),
        "from the project's folder, in Turkish": ("project", {"SOLID_ORDER": "on", "LC_ALL": "tr_TR.UTF-8", "LANG": "tr_TR.UTF-8"}), "from Kit's own code": ("code", {"SOLID_ORDER": "on", "LC_ALL": "C"})}
got = {}


def every(way):
    where, more = WAYS[way]
    with kit_listen.Kit(REPO) as k:
        for proj in ("alpha", "Beta", "\u00c9toile"):
            for sub in ("", "reviews", "minutes", "decisions"):
                for i, n in enumerate(NAMES):
                    f = put(k.lib / "artifacts" / proj / sub / n, f"# {n}\n\n**Status:** draft\n\n- RTO of 4 hours for system {proj} {i}.\n- Open question: who owns it?\n\nREQ-{i:03d} must encrypt.\n")
                    os.utime(f, (1796000000, 1796000000))
        (k.home / "empty").mkdir()
        site = k.root / "site/sitecustomize.py"
        put(site, ORDER + site.read_text(encoding="utf-8"))
        cwd = {"empty": k.home / "empty", "project": k.lib / "artifacts/alpha", "code": k.kit / ".install"}[where]
        for f in FORMS:
            code, out, err, _h = k.run(f, cwd=cwd, **more)
            got[way, " ".join(f)] = (code, re.sub(r"\S*kit-throwaway-\w+", "ROOT", out + err))


runs = [threading.Thread(target=every, args=(w,)) for w in WAYS]
[t.start() for t in runs]
[t.join() for t in runs]
first = next(iter(WAYS))
for way in list(WAYS)[1:]:
    other = [f"{f}: {got[first, f][1][:300]!r} / {got[way, f][1][:300]!r}" for f in (" ".join(x) for x in FORMS) if got[first, f] != got[way, f]]
    ok(not other, f"{len(FORMS)} questions have the same answer {way}", other)
ok(sum(1 for f in FORMS if "alpha" in got[first, " ".join(f)][1]) >= 5, "and they had something to list")

# ---- 263: numbers by their value, and dates as kept
ids = ["G10", "G9", "v1.10", "v1.9", "TD-2", "TD-11"]
ok(sorted(ids, key=kit_order.natural) == ["G9", "G10", "TD-2", "TD-11", "v1.9", "v1.10"], "a label's number goes by its value", sorted(ids, key=kit_order.natural))
so = load(REPO / "shared/bin/kit-signoff", "solid_signoff")
rows = [{"date": "30-Dec-2026", "document": "GDS Foo", "version": v, "role": "Architect", "how": "", "evidence": "", "sha256": "", "file": "", "note": ""} for v in ("1.10", "1.9", "1.2")]
rows += [dict(rows[0], date="02-Jan-2027", document="A renamed one", version="1.0")]
(TMP / "Foo").mkdir()
try:
    so.write_ledger(TMP / "Foo", [], rows)
    said = "".join(p.read_text(encoding="utf-8") for p in (TMP / "Foo").glob("*.md"))
except KeyError as e:
    said = f"no {e}"
at = [said.find(x) for x in ("1.2", "1.9", "1.10", "A renamed one")]
ok(-1 not in at and at == sorted(at), "the sign-offs go by day, then by version, whatever the document is called now", said)
gr = load(REPO / "shared/bin/kit-grammar", "solid_grammar")
for v in ("6.9", "6.10", "5.0"):
    (TMP / "lt" / f"LanguageTool-{v}").mkdir(parents=True)
ok([pathlib.Path(p).name for p in gr._newest(str(TMP / "lt/LanguageTool*"))][0] == "LanguageTool-6.10", "the newest LanguageTool is 6.10, not 6.9")

# ---- 184: a refusal's code
PINNED = {"K01": "kit-lent: lent.json isn't valid JSON (line 3). Nothing was changed. Fix the file, or put back lent.json.prev", "K02": "lent.json is in use by another Kit command (kit-lent), waited 120 s",
          "K03": "lent.json was changed by another Kit command after this one read it", "K04": "Kit is read-only here, so this wasn't saved", "K05": "kit-replay: Kit is paused (kit-pause), so nothing is rerun",
          "K06": "Kit's monthly budget is used up, so the plan wasn't drafted", "K07": "a scheduled run doesn't move a record: say it in a session", "K08": "remove X? add --yes",
          "K09": "that looks like a card or account number: Kit doesn't keep those", "K10": "nobody has said what kit-new may read", "K11": "kit-onepager: pdftotext isn't installed, so PDFs can't be read",
          "K12": "no Keychain entry 'kit-x' (or access was refused)", "K13": "Reminders didn't answer within 40 seconds", "K14": "kit-lent: no option --frm. Did you mean --from?", "K15": "--to needs a value",
          "K16": "kit-errands: not sure what frob is (kit-errands carry [--date DAY])", "K17": "not a date: 31-Feb (2026-11-10)", "K18": "--days takes a number of days", "K19": "'al' fits more than one: Alpha, Alps",
          "K20": "kit-a11y: no such file or folder: x.md", "K21": "x.md is already there: name a new file, or --force to replace it", "K22": "no label \"X\""}
ok([r[0] for r in kr.KINDS] == sorted(PINNED), "the codes are the ones 1.10 gave out: one that goes is never given to another kind", [r[0] for r in kr.KINDS])
wrong = {c: (kr.kind_of(w) or ("none",))[0] for c, w in PINNED.items() if (kr.kind_of(w) or ("none",))[0] != c}
ok(not wrong, "each kind of refusal keeps its code", wrong)
ok(kr.kind_of("the end is before the start") is None and kr.find("k3")[0] == "K03" and kr.find("K99") is None and kr.find("no") is None, "a command's own answer has no code, and a code is found as it's typed")
ok(all(len(r[3]) < 160 and "\n" not in r[3] for r in kr.KINDS), "each way out is one short line")
with kit_listen.Kit(REPO) as k:
    plain = k.run(["kit-lent", "out", "Rake", "--frm", "Sam"])
    coded = k.run(["kit-lent", "out", "Rake", "--frm", "Sam"], KIT_CODES="on")
    ok(plain[0] == coded[0] != 0 and "K14" not in plain[2] and coded[2].startswith(plain[2].rstrip("\n")) and "(K14, " in coded[2], "the message is as it was, and the code is added only where it's asked for", plain[2] + coded[2])
    ok("K14" in k.run(["kit-logs", "refusal", plain[2].strip()])[1] and "K02" in k.run(["kit-logs", "refusal", "k02"])[1], "kit-logs refusal knows one by its words or its code")
    ok(len(re.findall(r"(?m)^K\d\d  ", k.run(["kit-logs", "refusal"])[1])) == len(kr.KINDS), "and lists them all")
    if os.name != "nt":
        code, screen, _e, _h = k.run(["kit-lent", "out", "Rake", "--frm", "Sam"], keyboard=True)
        ok("(K14, " in screen, "on a screen of your own the code comes under the message", screen)

# ---- 264: a reader that stops reading
    env = k.env()
    long = [sys.executable, str(k.command("kit-commands")), "list"]
    p = subprocess.Popen(long, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=str(k.home))
    p.stdout.read(20)
    p.stdout.close()
    err = p.stderr.read().decode("utf-8", "replace")
    p.stderr.close()
    ok(p.wait(60) == 0 and not err, "a long answer closed early ends quietly, with status 0", f"{p.returncode} {err}")
    p = subprocess.Popen([sys.executable, str(k.command("kit-lent")), "out", "Folding table", "--to", "Sam"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=str(k.home))
    p.stdout.close()                                      # gone before it said a word
    err = p.stderr.read().decode("utf-8", "replace")
    p.stderr.close()
    ok(p.wait(60) == 0 and not err and "Folding table" in k.run(["kit-lent"])[1], "a command that saves has saved, though nobody read its answer", f"{p.returncode} {err}")
    p = subprocess.Popen([sys.executable, str(k.command("kit-logs")), "quiet", "--", sys.executable, "-c", "while True: print('a line'); print('another')"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                         cwd=str(k.home))
    p.stdout.read(8)
    p.stdout.close()
    try:
        p.wait(30)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
    err = p.stderr.read().decode("utf-8", "replace")
    p.stderr.close()
    ok(p.returncode is not None and p.returncode >= 0 and "kit-logs: " not in err, "a program that would print for ever is stopped with its reader, not left running", f"{p.returncode} {err}")

# ---- 265: a no isn't an error
    if os.name != "nt":
        p = subprocess.Popen([sys.executable, "-c", "import sys, time; sys.argv = ['kit-x']; import kit_opts; kit_opts.ready(); print('on', flush=True); time.sleep(30)"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=dict(os.environ, PYTHONPATH=str(REPO / "shared")))
        p.stdout.readline()
        p.send_signal(signal.SIGINT)
        out, err = p.communicate(timeout=30)
        ok(err.decode().strip() == "kit-x: stopped" and p.returncode in (130, -signal.SIGINT), "Ctrl-C says it stopped, in one line, and ends as a stopped program does", f"{p.returncode} {err}")
        k.run(["kit-feedback", "add-person", "Robin"])
        k.run(["kit-feedback", "add", "Robin", "Ran the review well"])
        for answer, what in (("n\n", "a no"), ("\n", "an empty line"), ("\x04", "Ctrl-D")):
            code, out, _e, _h = k.run(["kit-feedback", "remove-person", "Robin", "--forget"], inp=answer, keyboard=True)
            ok(code == 5 and "Kept." in out and "Ran the review well" in k.run(["kit-feedback", "show", "Robin"])[1], f"{what} at a question ends with status 5, and nothing's changed", f"{code} {out}")
        code, out, err, _h = k.run(["kit-feedback", "remove-person", "Robin", "--forget"])
        ok(code not in (0, 5), "no keyboard to ask at is still a refusal, not a no", f"{code} {out}{err}")
        code, out, _e, _h = k.run(["kit-feedback", "remove-person", "Robin", "--forget"], inp="y\n", keyboard=True)
        ok(code == 0, "and a yes is done", f"{code} {out}")
for p in CODE:
    text = p.read_text(encoding="utf-8")
    if "[y/N]" in text and p.name != "kit_setup.py":      # the installer's one question comes after its work, which is done either way
        ok("kit_args.NO" in text and ("kit_args.agreed(" in text or p.name == "kit-update"), f"{p.name}: each question of yours that takes a no ends the one way")

# ---- 266: one word for one action
rows = kit_examples.spoken([REPO / "shared/bin", REPO / "bin"], CODE)
rows = [r for r in rows if (REPO / "bin").is_dir() or "isn't a command here" not in r["why"]]
ok(not rows, "no help, error or question names a command, or a word of one, that isn't there", [f"{r['file']}:{r['line']} {r['why']}" for r in rows])
stale = put(TMP / "kit-new", '"""kit-new: a made-up one.\n\n  kit-new          the list\n  kit-lent borrow THING   an old word\n"""\nPROG = "kit-new"\nraise SystemExit(f"{PROG}: no such row (kit-lent lend it first)")\n'
            'x = f"`kit-oldname show` has it"\n')
why = sorted(r["why"] for r in kit_examples.spoken([REPO / "shared/bin"], [stale]))
ok(why == ["kit-lent never names 'borrow'", "kit-lent never names 'lend'", "kit-oldname isn't a command here"], "an old word in a help, an error or a hint is found", why)

shutil.rmtree(TMP, ignore_errors=True)
print("PASS" if not fails else f"{len(fails)} failed: " + "; ".join(fails))
sys.exit(1 if fails else 0)
