#!/usr/bin/env python3
"""The mail and calendar commands' exclusion lists fail closed (1.8.7).

.install/mail/config.json lists the mail accounts Kit must never read, and .install/calendar/config.json the
calendars. Before 1.8.7 a file that didn't parse quietly meant no exclusions on both platforms. Now: no file is
still fine (nothing excluded); a file that can't be read, isn't JSON, or whose "exclude" isn't a list of names
stops the command, which reads nothing. Checks kit_schema's check, the Mac wrappers (kitmail and kitcal, run under
zsh with a throwaway home folder and no app, so nothing is read either way), and the Windows adapters' loaders.
Synthetic names only. Run: python3 tests/test_exclusions.py"""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_schema as ks  # noqa: E402

PASS = FAIL = 0
BAD = {
    "not JSON (a trailing comma)": '{"exclude": ["someone@example.com",]}',
    "exclude as one string": '{"exclude": "someone@example.com"}',
    "a list at the top": '["someone@example.com"]',
    "an empty name": '{"exclude": ["someone@example.com", " "]}',
    "a number in the list": '{"exclude": ["someone@example.com", 7]}',
}
GOOD = {"one account": '{"exclude": ["someone@example.com"]}', "no exclude key": "{}",
        "an empty list": '{"exclude": []}'}


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {str(detail)[:500]}" if detail else ""))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-exclusions-"))
    try:
        cfg = tmp / "config.json"
        # ---- kit_schema's check
        check("no file: nothing to leave out, and no problem",
              ks.exclusions_problem("mail", path=tmp / "none.json") is None)
        for what, text in GOOD.items():
            cfg.write_text(text, encoding="utf-8")
            check(f"schema check passes {what}", ks.exclusions_problem("mail", path=cfg) is None and
                  ks.exclusions_problem("calendar", path=cfg) is None)
        for what, text in BAD.items():
            cfg.write_text(text, encoding="utf-8")
            check(f"schema check refuses {what}", ks.exclusions_problem("mail", path=cfg) is not None and
                  ks.exclusions_problem("calendar", path=cfg) is not None)
        cfg.write_text('{"default": "Home", "secondary": "Family", "exclude": ["Work"]}', encoding="utf-8")
        check("the calendar config takes default and secondary", ks.exclusions_problem("calendar", path=cfg) is None)
        check("the mail config doesn't", ks.exclusions_problem("mail", path=cfg) is not None)
        cfg.write_text("{﻿", encoding="utf-8")
        r = subprocess.run([sys.executable, str(REPO / "shared/kit_schema.py"), "exclusions", "mail", "--file",
                            str(cfg)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        check("kit_schema.py exclusions exits 1 with the reason", r.returncode == 1 and "nothing is read" in r.stderr,
              r.stderr)

        # ---- the Mac wrappers, under zsh, with a home folder of their own
        zsh = shutil.which("zsh")
        py3 = pathlib.Path("/usr/bin/python3")
        if zsh and py3.exists() and os.name != "nt":
            home = tmp / "home"
            inst = home / "Claude/Agents/kit/.install"
            (inst / "shared").mkdir(parents=True)
            shutil.copy(REPO / "shared/kit_schema.py", inst / "shared/kit_schema.py")
            kitbase.base(inst / "shared")
            shutil.copytree(REPO / "shared/schema", inst / "shared/schema")
            for kind, tool in (("mail", "kitmail"), ("calendar", "kitcal")):
                wrapper = REPO / f"platform/mac/{kind}/{tool}"
                env = dict(os.environ, HOME=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), KITMAIL_FAST="off")
                conf = inst / kind / "config.json"
                conf.parent.mkdir(parents=True, exist_ok=True)

                def run(*args):
                    return subprocess.run([zsh, str(wrapper), *args], capture_output=True, text=True, env=env,
                                          timeout=60)
                for what, text in BAD.items():
                    conf.write_text(text, encoding="utf-8")
                    r = run("calendars" if kind == "calendar" else "accounts")
                    check(f"{tool} reads nothing with {what}",
                          r.returncode == 1 and f"no {kind} read" in r.stderr and "KitM" not in r.stderr
                          and "KitC" not in r.stderr, r.stderr)
                conf.write_text(GOOD["one account"], encoding="utf-8")
                r = run("calendars" if kind == "calendar" else "accounts")
                check(f"{tool} goes on to its app with a good list", f"no {kind} read" not in r.stderr, r.stderr)
                conf.unlink()
                r = run("calendars" if kind == "calendar" else "accounts")
                check(f"{tool} goes on to its app with no list at all", f"no {kind} read" not in r.stderr, r.stderr)
                conf.write_text(BAD["exclude as one string"], encoding="utf-8")
                r = run("help")
                check(f"{tool} help needs no list", f"no {kind} read" not in r.stderr, r.stderr)
                elsewhere = dict(env, KIT_DIR=str(tmp / "elsewhere"))
                r = subprocess.run([zsh, str(wrapper), "calendars" if kind == "calendar" else "accounts"],
                                   capture_output=True, text=True, env=elsewhere, timeout=60)
                check(f"{tool} checks the file its app reads, whatever KIT_DIR says",
                      r.returncode == 1 and f"no {kind} read" in r.stderr, r.stderr)
                (inst / "shared/kit_schema.py").rename(inst / "shared/kit_schema.py.away")
                conf.write_text(GOOD["one account"], encoding="utf-8")
                r = run("calendars" if kind == "calendar" else "accounts")
                check(f"{tool} reads nothing when it can't check the list (no kit_schema.py)",
                      r.returncode == 1 and f"no {kind} read" in r.stderr, r.stderr)
                (inst / "shared/kit_schema.py.away").rename(inst / "shared/kit_schema.py")
        else:
            print("skip the Mac wrappers: no zsh or /usr/bin/python3 here")

        # ---- the Windows adapters' loaders (no Outlook needed to read the config)
        mail = load(REPO / "platform/windows/mail/kitmail.py", "kitmail_t")
        cal = load(REPO / "platform/windows/calendar/kitcal.py", "kitcal_t")
        for mod, fn in ((mail, "load_exclude"), (cal, "load_config")):
            mod.CONFIG_PATH = str(cfg)
            for what, text in BAD.items():
                cfg.write_text(text, encoding="utf-8")
                try:
                    getattr(mod, fn)()
                    refused = False
                except SystemExit as e:
                    refused = e.code == 1
                check(f"Windows {fn} refuses {what}", refused)
            cfg.write_text(GOOD["one account"], encoding="utf-8")
            got = getattr(mod, fn)()
            check(f"Windows {fn} reads a good list",
                  got == ["someone@example.com"] if fn == "load_exclude" else got == (None, {"someone@example.com"}),
                  got)
            mod.CONFIG_PATH = str(tmp / "none.json")
            got = getattr(mod, fn)()
            check(f"Windows {fn} with no file leaves nothing out", got == [] if fn == "load_exclude" else
                  got == (None, set()), got)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nexclusion list tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
