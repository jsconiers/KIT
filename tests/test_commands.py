#!/usr/bin/env python3
"""kit-commands: the command registry and the lists written from it (1.8.7).

Checks the real repository (the registry, shared/bin, and the five generated lists agree; kit_setup.py's command
rules and kit_permissions.py's RECORD_COMMANDS are exactly the registry's), then works on a throwaway copy: an
unregistered command, a new command registered and synced into the README, both installers, kit_setup.py, and
kit_permissions.py, a rule written by hand outside the block, mistakes in the registry (each reported, nothing
written), a missing marker, CRLF files, --dry-run, sync refusing Kit's installed copy, and list and show.
Synthetic names only. Run: python3 tests/test_commands.py"""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-commands"
sys.path.insert(0, str(REPO / "shared"))
import kit_commands as kc  # noqa: E402

PASS = FAIL = 0
ENV = dict(os.environ, PYTHONUTF8="1")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {str(detail)[:600]}" if detail else ""))


def run(*args, root=None):
    cmd = [sys.executable, str(TOOL if root is None else root / "shared/bin/kit-commands"), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV,
                          timeout=120)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod


def mac_list(text):
    return text.split("\nfor tool in ", 1)[1].split("; do", 1)[0].split()


def windows_list(text):
    return re.findall(r'"([a-z0-9-]+)"', text.split("$kitCommands = @(", 1)[1].split(")", 1)[0])


def read(p):
    return p.read_text(encoding="utf-8")


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def copy_repo(dest):
    for rel in ("README.md", "DEPENDENCIES.md", "platform/mac/install.sh", "platform/windows/install.ps1",
                "shared/kit_setup.py", "shared/kit_permissions.py", "shared/kit_commands.py", "shared/commands.json",
                "shared/kit_policy_drift.py", "shared/doctor.py", "shared/kit_version.py", "shared/kit_config.py"):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        if rel == "DEPENDENCIES.md" and not (REPO / rel).exists():
            # Kit's installed copy has no DEPENDENCIES.md: a stand-in with a row for every registered command, as
            # the repository's has, so the checks below run the same from either
            names = [e["name"] for e in kc.commands(kc.load(REPO))]
            write(dest / rel, "| Command | Needs | Platforms | Changes |\n|---|---|---|---|\n"
                  + "".join(f"| `{n}` | Python 3.8 | both | Nothing |\n" for n in names))
            continue
        shutil.copy2(REPO / rel, dest / rel)
    kitbase.base(dest / "shared")
    shutil.copytree(REPO / "shared/bin", dest / "shared/bin", ignore=shutil.ignore_patterns("__pycache__"))


def main():
    reg = kc.load(REPO)

    # ---- the real repository --------------------------------------------------------------------------------------
    r = run("check")
    check("kit-commands check passes on the repository", r.returncode == 0, r.stderr or r.stdout)
    check("the registry has no mistakes", kc.problems(reg, REPO) == [], kc.problems(reg, REPO))
    files = kc.bin_files(REPO)
    names = [e["name"] for e in kc.commands(reg)]
    check("every command in shared/bin is registered, once", sorted(names) == files,
          sorted(set(files) ^ set(names)))
    setup = load_module(REPO / "shared/kit_setup.py", "kit_setup_t")
    perm = load_module(REPO / "shared/kit_permissions.py", "kit_permissions_t")
    want_allow = [x for e in kc.commands(reg) for x in kc.rules(e, "allow")]
    want_ask = [x for e in kc.commands(reg) for x in kc.rules(e, "ask")]
    cmd_rule = re.compile(r"^Bash\(\*?(" + "|".join(map(re.escape, names)) + r")[ )*]")   # also Bash(*name*...)
    check("kit_setup's command allow rules are exactly the registry's",
          [x for x in setup.ALLOW if cmd_rule.match(x)] == want_allow)
    check("kit_setup's command ask rules are exactly the registry's",
          [x for x in setup.ASK if cmd_rule.match(x)] == want_ask)
    check("kit_setup still has its own rules (Kit's folder, rm, git push, PPM Express changes)",
          'Read(~/Claude/Agents/kit/**)' in setup.ALLOW and "Bash(rm *)" in setup.ASK
          and "Bash(git push *)" in setup.ASK and "mcp__ppmx__update_task" in setup.ASK)
    check("RETIRED_ALLOW is the registry's", setup.RETIRED_ALLOW ==
          [x for e in kc.commands(reg) for x in kc.rules(e, "retired_allow")], setup.RETIRED_ALLOW)
    check("no rule is both allowed and asked", not set(setup.ALLOW) & set(setup.ASK), set(setup.ALLOW) & set(setup.ASK))
    # 1.8.10: an ask pattern its own command's allow rule covers gets a wildcard on each side, so it still asks
    # when the command is chained after another; one the allow rules don't cover stays a plain rule
    covered = {"name": "kit-x", "session": {"allow": ["*"], "allow_why": "w", "ask": ["apply *", "*--yes*"],
                                            "ask_why": "w"}}
    plain = {"name": "kit-x", "session": {"allow": ["status *"], "allow_why": "w", "ask": ["apply *"], "ask_why": "w"}}
    check("an ask pattern the command's own allow rule covers gets a wildcard on each side",
          kc.rules(covered, "ask") == ["Bash(*kit-x apply*)", "Bash(*kit-x*--yes*)"], kc.rules(covered, "ask"))
    check("... and one its allow rules don't cover stays a plain rule",
          kc.rules(plain, "ask") == ["Bash(kit-x apply *)"], kc.rules(plain, "ask"))
    check("RECORD_COMMANDS is the registry's", perm.RECORD_COMMANDS == kc.record_commands(reg), perm.RECORD_COMMANDS)
    empty_kit = pathlib.Path(tempfile.mkdtemp(prefix="kit-commands-kit-"))
    try:
        deny, _ = perm.decide([], empty_kit, "", "")
    finally:
        shutil.rmtree(empty_kit, ignore_errors=True)
    check("every record command is in an unattended run's deny list",
          all(f"Bash({c} *)" in deny for c, _ in kc.record_commands(reg)), deny)
    check("the meeting actions' approve and drop, and the queue, are denied unattended",
          {"kit-actions approve", "kit-actions drop", "todo"} <= {c for c, _ in perm.RECORD_COMMANDS})
    sh, ps1 = read(REPO / "platform/mac/install.sh"), read(REPO / "platform/windows/install.ps1")
    check("install.sh links the registry's Mac commands", mac_list(sh) == kc.path_list(reg, "mac"))
    check("install.ps1 shims the registry's Windows commands", windows_list(ps1) == kc.path_list(reg, "windows"))
    check("the macOS-only commands get no Windows shim",
          not {"kit-outlook", "kit-textback"} & set(windows_list(ps1)) and
          {"kit-outlook", "kit-textback"} <= set(mac_list(sh)))
    check("kit-audit is a command on both platforms now", "kit-audit" in mac_list(sh) and "kit-audit" in windows_list(ps1))
    check("kit-release stays off the PATH", "kit-release" not in mac_list(sh) + windows_list(ps1))
    check("kit-commands itself is on the PATH on both", "kit-commands" in mac_list(sh) and
          "kit-commands" in windows_list(ps1))
    readme = read(REPO / "README.md")
    for e in kc.commands(reg):
        if e.get("area") == kc.INTERNAL:
            ok = f"`{e['name']}` (" in " ".join(readme.split())
        else:
            ok = f"| {kc.label(e)} | " in readme
        if not ok:
            check(f"the README has {e['name']}", False)
            break
    else:
        check("the README has every command, in its table or the internal paragraph", True)
    check("kit-commands' session rules read only (sync asks)",
          "Bash(kit-commands check)" in setup.ALLOW and not any("kit-commands sync" in x for x in setup.ALLOW))

    # ---- a throwaway copy -----------------------------------------------------------------------------------------
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-commands-test-"))
    try:
        root = tmp / "repo"
        copy_repo(root)
        r = run("check", root=root)
        check("the copy checks clean", r.returncode == 0, r.stderr)

        fake = root / "shared/bin/kit-fake"
        write(fake, "#!/usr/bin/env python3\nprint('fake')\n")
        os.chmod(fake, 0o755)
        r = run("check", root=root)
        check("an unregistered command fails the check, by name",
              r.returncode == 1 and "shared/bin/kit-fake: not in the registry" in r.stderr, r.stderr)
        r = run("sync", root=root)
        check("sync won't write from a registry that's missing a command",
              r.returncode == 1 and "nothing written" in r.stderr, r.stderr)

        regp = root / "shared/commands.json"
        data = json.loads(read(regp))
        data["commands"].insert(1, {"name": "kit-fake", "area": "day", "platforms": ["mac"],
                                    "help": "A made-up list for the test; `status` reads it",
                                    "session": {"allow": ["status", "status *"], "allow_why": "It only reads.",
                                                "ask": ["wipe *"], "ask_why": "Wiping asks."},
                                    "changes": "the fake list"})
        write(regp, kc.dumps(data))
        r = run("check", root=root)
        out_of_date = [ln for ln in r.stderr.splitlines() if "out of date" in ln]
        check("registering it leaves all five lists out of date", r.returncode == 1 and len(out_of_date) == 5,
              r.stderr)
        before = {rel: read(root / rel) for rel, _, _ in kc.TARGETS}
        r = run("sync", "--dry-run", root=root)
        check("--dry-run names the files and changes none",
              r.returncode == 0 and "would change" in r.stdout and
              all(read(root / rel) == before[rel] for rel in before), r.stdout + r.stderr)
        r = run("sync", root=root)
        check("sync writes the five lists", r.returncode == 0 and r.stdout.count(", ") == 4, r.stdout + r.stderr)
        r = run("sync", root=root)
        check("a second sync changes nothing", r.returncode == 0 and "nothing" in r.stdout, r.stdout)
        r = run("check", root=root)
        check("the check then wants only a DEPENDENCIES.md row",
              r.returncode == 1 and r.stderr.strip().splitlines() ==
              ["kit-commands: DEPENDENCIES.md: doesn't mention kit-fake (add a row for what it needs)"], r.stderr)
        deps = root / "DEPENDENCIES.md"
        write(deps, read(deps).replace("| `kit-commands` |", "| `kit-fake` | Python 3.8 | macOS | Nothing |\n"
                                                             "| `kit-commands` |", 1))
        r = run("check", root=root)
        check("and passes with one", r.returncode == 0, r.stderr)

        setup2 = load_module(root / "shared/kit_setup.py", "kit_setup_t2")
        perm2 = load_module(root / "shared/kit_permissions.py", "kit_permissions_t2")
        check("kit_setup allows kit-fake status, and asks for wipe",
              {"Bash(kit-fake status)", "Bash(kit-fake status *)"} <= set(setup2.ALLOW)
              and "Bash(kit-fake wipe *)" in setup2.ASK and "Bash(kit-fake wipe *)" not in setup2.ALLOW)
        check("the unattended runs are denied it", ("kit-fake", "the fake list") in perm2.RECORD_COMMANDS)
        sh2, ps2 = read(root / "platform/mac/install.sh"), read(root / "platform/windows/install.ps1")
        check("install.sh links it", "kit-fake" in mac_list(sh2))
        check("install.ps1 makes no shim for it, and says why",
              "kit-fake" not in windows_list(ps2) and re.search(r"# [^\n]*kit-fake[^\n]*macOS-only", ps2), ps2[:0])
        rd = read(root / "README.md")
        check("the README has its row in Your queue and day, after todo",
              "| `todo` |" in rd and rd.index("| `kit-fake` | A made-up list") > rd.index("| `todo` |")
              and rd.index("| `kit-fake` |") < rd.index("**Architecture work**"))
        check("and lists it as macOS only", "`kit-fake`" in rd.split("macOS only")[0].rsplit("\n\n", 1)[-1], rd[-900:])
        check("the README outside the block is untouched",
              rd.split("<!-- >>> kit-commands")[0] == before["README.md"].split("<!-- >>> kit-commands")[0]
              and rd.split("<!-- <<< kit-commands -->")[1] == before["README.md"].split("<!-- <<< kit-commands -->")[1])
        r = subprocess.run(["bash", "-n", str(root / "platform/mac/install.sh")], capture_output=True, text=True) \
            if shutil.which("bash") and os.name != "nt" else None
        if r is not None:
            check("install.sh still parses", r.returncode == 0, r.stderr)

        # a rule written by hand, outside the block
        sp = root / "shared/kit_setup.py"
        good = read(sp)
        write(sp, good.replace('    "Bash(rm *)", "Bash(rmdir *)", "Bash(sudo *)",',
                               '    "Bash(rm *)", "Bash(rmdir *)", "Bash(sudo *)", "Bash(kit-dates list)",', 1))
        r = run("check", root=root)
        check("a command rule outside the generated block fails the check, with its line",
              r.returncode == 1 and re.search(r"shared/kit_setup\.py:\d+: a rule for kit-dates outside", r.stderr),
              r.stderr)
        write(sp, good)

        # mistakes in the registry: each reported, nothing written
        bad_cases = [
            ("an unknown key", lambda e: e.update(colour="blue"), 'unknown key "colour"'),
            ("a pattern with brackets", lambda e: e["session"].update(allow=["status(x)"]), "isn't plain words"),
            ("a rule both allowed and asked", lambda e: e["session"].update(ask=["status"]), "both allowed and asked"),
            ("a retired rule still allowed", lambda e: e["session"].update(retired_allow=["status"]),
             "retired but still allowed"),
            ("an unknown area", lambda e: e.update(area="garden"), '"area" must be one of'),
            ("a | in the help", lambda e: e.update(help="a | b"), "can't have a |"),
            ("a bad subcommand in changes", lambda e: e.update(changes={"Wipe All": "x"}), '"changes" needs'),
            ("allow rules without a why", lambda e: e["session"].pop("allow_why"), 'needs "allow_why"'),
            ("an unknown platform", lambda e: e.update(platforms=["linux"]), '"platforms" must list'),
            ("a usage that isn't the command's", lambda e: e.update(usage="other NAME"), '"usage" must start'),
        ]
        clean = read(regp)
        for what, change, msg in bad_cases:
            d = json.loads(clean)
            e = next(x for x in d["commands"] if x.get("name") == "kit-fake")
            change(e)
            write(regp, json.dumps(d))
            snap = {rel: read(root / rel) for rel, _, _ in kc.TARGETS}
            r1, r2 = run("check", root=root), run("sync", root=root)
            check(f"the check reports {what}", r1.returncode == 1 and msg in r1.stderr, r1.stderr)
            check(f"sync writes nothing with {what}, and says what the check says",
                  r2.returncode == 1 and all(read(root / rel) == snap[rel] for rel in snap) and msg in r2.stderr and "Traceback" not in r2.stderr, r2.stderr)
        d = json.loads(clean)
        d["commands"].append(dict(d["commands"][0]))
        write(regp, json.dumps(d))
        r = run("check", root=root)
        check("a command registered twice is reported", r.returncode == 1 and "registered twice" in r.stderr, r.stderr)
        d = json.loads(clean)
        d["commands"].append({"row": "`nothing.py --x`", "of": "shared/nothing.py", "area": "ops", "help": "x"})
        write(regp, json.dumps(d))
        r = run("check", root=root)
        check("a row about a file that isn't there is reported",
              r.returncode == 1 and "neither a registered command nor a file" in r.stderr, r.stderr)
        write(regp, "{ not json")
        r = run("check", root=root)
        check("a registry that isn't JSON is reported", r.returncode == 1 and "not valid JSON" in r.stderr, r.stderr)
        r = run("list", root=root)
        check("list says so too", r.returncode == 1 and "not valid JSON" in r.stderr, r.stderr)
        write(regp, clean)

        # a missing marker
        rdp = root / "README.md"
        rgood = read(rdp)
        write(rdp, rgood.replace("<!-- <<< kit-commands -->\n", ""))
        r1, r2 = run("check", root=root), run("sync", root=root)
        check("a missing end marker is reported", r1.returncode == 1 and 'README.md: needs exactly one' in r1.stderr,
              r1.stderr)
        check("and sync won't guess where the block ends", r2.returncode == 1 and read(rdp) == rgood.replace(
            "<!-- <<< kit-commands -->\n", ""), r2.stderr)
        write(rdp, rgood)

        # CRLF files keep their line ends
        psp = root / "platform/windows/install.ps1"
        psp.write_bytes(read(psp).replace("\n", "\r\n").encode("utf-8"))
        r = run("check", root=root)
        check("a CRLF copy of a list still checks clean", r.returncode == 0, r.stderr)
        d = json.loads(clean)
        next(x for x in d["commands"] if x.get("name") == "kit-fake")["platforms"] = ["mac", "windows"]
        write(regp, kc.dumps(d))
        r = run("sync", root=root)
        raw = psp.read_bytes()
        check("sync keeps a CRLF file CRLF", r.returncode == 0 and b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""),
              r.stderr)
        check("and the shim list gained kit-fake", "kit-fake" in windows_list(raw.decode("utf-8")))

        # not executable
        if os.name != "nt":
            os.chmod(fake, 0o644)
            r = run("check", root=root)
            check("a command that isn't executable is reported", r.returncode == 1 and "not executable" in r.stderr,
                  r.stderr)
            os.chmod(fake, 0o755)

        # Kit's installed copy: sync refuses
        inst = tmp / "kit" / ".install"
        copy_repo(inst)
        r = run("sync", root=inst)
        check("sync refuses Kit's installed copy", r.returncode == 2 and "run it in a clone" in r.stderr, r.stderr)
        r = run("check", root=inst)
        check("check works on it", r.returncode == 0, r.stderr)

        # list and show
        r = run("list")
        check("list prints every area's title", r.returncode == 0 and all(a["title"] in r.stdout for a in reg["areas"])
              and "Called by Kit or the scheduled runs" in r.stdout, r.stdout[:400])
        r = run("list", "--platform", "windows")
        check("list --platform windows leaves out the macOS-only commands",
              r.returncode == 0 and "kit-textback" not in r.stdout and "kit-ppmx" in r.stdout)
        r = run("list", "--area", "garden")
        check("list --area checks the area", r.returncode == 2, r.stderr)
        r = run("list", "--json")
        try:
            listed = json.loads(r.stdout)
        except ValueError:
            listed = []
        check("list --json is the whole registry", len(listed) == len(kc.entries(reg)))
        r = run("show", "kit-library", "deliver")
        check("show kit-library deliver: runs without asking, denied unattended",
              r.returncode == 0 and 'For "kit-library deliver": runs without asking' in r.stdout
              and "denied: Bash(kit-library deliver *)" in r.stdout, r.stdout)
        r = run("show", "kit-actions", "approve")
        check("show kit-actions approve: asks every time", 'For "kit-actions approve": asks every time' in r.stdout,
              r.stdout)
        r = run("show", "kit-ppmx", "actions", "apply", "3")
        check("show kit-ppmx actions apply 3: the narrower ask rule wins",
              'asks every time' in r.stdout.split('For "kit-ppmx actions apply 3":', 1)[-1], r.stdout)
        r = run("show", "kit-timeoff", "--json")
        try:
            shown = json.loads(r.stdout)
        except ValueError:
            shown = {}
        check("show --json: no rules and no deny for kit-timeoff",
              shown.get("session") == {"allow": [], "ask": []} and shown.get("unattended_deny") == [], r.stdout)
        r = run("show", "kit-textback")
        check("show names a macOS-only command's platform", "Works on: macOS." in r.stdout, r.stdout)
        r = run("show", "doctor.py")
        check("show doctor.py gives both of its rows", r.returncode == 0 and "--readiness" in r.stdout
              and "--score" in r.stdout, r.stdout)
        r = run("show", "kit-nothing")
        check("show an unknown command: exit 2", r.returncode == 2 and "isn't a registered command" in r.stderr)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nkit-commands tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
