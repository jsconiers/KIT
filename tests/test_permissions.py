#!/usr/bin/env python3
"""kit_permissions and kit-permissions: the deny list Kit's unattended runs get. Never-rules (instructions, memory,
code, settings, schedules) stay denied even when a run declares them; the rest of Kit's folder except briefs/ and
journal/, UNATTENDED_PROTECT, and Kit's record-changing commands are denied unless the run's own list overlaps them
(the morning brief keeps STATUS.md; no run keeps QUEUE.md); BLOCK_TOOLS always. The runner's output, the small
jobs' list (unattended_deny), the overlap rules, and kit-permissions explain, deny, and list. A fake home only.

Run: python3 tests/test_permissions.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
TOOL = SHARED / "bin" / "kit-permissions"
MOD = SHARED / "kit_permissions.py"
tmp = pathlib.Path(tempfile.mkdtemp())
home = tmp / "home"
kit = home / "Claude" / "Agents" / "kit"
for d in ("briefs", "journal", "memory", "care", "church", "letters/signature", "preaching/sabbath-school",
          ".install/shared/morning", ".install/prompts", ".git"):
    (kit / d).mkdir(parents=True, exist_ok=True)
for f in ("QUEUE.md", "STATUS.md", "KIT.md", "sites.json", ".DS_Store"):
    (kit / f).write_text("x\n")
(kit / ".install/prompts/prompt-preach.md").write_text("A run of my own.\n")
(home / ".claude").mkdir()
(home / ".claude" / "settings.json").write_text(json.dumps({"permissions": {
    "allow": ["Read(~/Claude/Agents/kit/**)", "Edit(~/Claude/Agents/kit/memory/**)", "Edit(~/Claude/Agents/kit/QUEUE.md)",
              "Edit(~/Claude/Agents/kit/STATUS.md)", "Edit(~/Claude/Agents/kit/briefs/**)",
              "Edit(~/Claude/Agents/kit/care/**)", "Bash(kit-dates *)", "Bash(kit-dates:*)", "Bash(kitcal events:*)",
              "Bash(kit-library search *)", "Bash(kit-library *)", "Bash(kit-feedback *)", "mcp__notes__read_note",
              "Bash(kitmail draft --to me:*)", "Bash(guard arm now:*)"],
    "ask": ["Edit(~/Claude/Agents/kit/KIT.md)", "Bash(rm *)", "Bash(kitmail draft:*)"],
    "deny": ["Bash(guard arm:*)"]}}))
CONFIG = kit / ".install/shared/morning/config"
CONFIG.write_text('# a comment\nBLOCK_TOOLS="mcp__broker__place_order mcp__broker"\n'
                  'ALLOW_TOOLS_PREACH="Agent;Edit(~/Claude/Agents/kit/preaching/**);Bash(kit-preach:*)"\n'
                  "UNATTENDED_PROTECT='Bash(kit-preach *);~/Documents/Records;money;ledger.json'\n")
os.environ.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1")
os.environ.pop("KIT_DIR", None)
sys.path.insert(0, str(SHARED))
import kit_permissions as kp  # noqa: E402

fails = []
K = "~/Claude/Agents/kit"


def check(cond, what, extra=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if extra:
            print("     " + str(extra)[:1500].replace("\n", "\n     "))


def run(*args, script=MOD, **env):
    e = dict(os.environ, **env)
    r = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, env=e, timeout=120,
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def runner(mode, *extra, **env):
    rc, o, e = run("runner", "--mode", mode, "--platform", env.pop("platform", "mac"), *extra, **env)
    allow = [ln[6:] for ln in o.splitlines() if ln.startswith("allow\t")]
    deny = [ln[5:] for ln in o.splitlines() if ln.startswith("deny\t")]
    return rc, allow, deny, e


# ---------------------------------------------------------------- the runner's lists
rc, allow, deny, err = runner("morning", "--block-tools", "mcp__broker__place_order  mcp__broker",
                              "--protect", "Bash(kit-preach *)")
check(rc == 0 and allow[:3] == ["Bash(date:*)", f"Edit({K}/briefs/**)", f"Edit({K}/journal/**)"],
      "morning: the runner's basics come first", allow)
check(f"Edit({K}/STATUS.md)" in allow and f"Edit({K}/STATUS.md)" not in deny,
      "morning: STATUS.md is in its own list and not denied (it refreshes it)", (allow, deny))
check(f"Bash(python3 {K}/.install/shared/bin/kit-queue hygiene:*)" in allow
      and f"Bash(python3 {home.as_posix()}/Claude/Agents/kit/.install/shared/bin/kit-queue hygiene:*)" in allow,
      "morning: the queue hygiene rule and its full-path twin", allow)
for r in (f"Edit({K}/memory/**)", f"Edit({K}/KIT.md)", f"Edit({K}/lessons/**)", f"Edit({K}/.install/**)",
          f"Edit({K}/.git/**)", f"Edit({K}/letters/signature/**)", "Edit(~/.claude/**)", "Edit(~/.claude.json)",
          "Edit(~/.local/bin/**)", "Edit(~/Library/LaunchAgents/**)"):
    check(r in deny, f"never: {r} is denied", deny)
for r in (f"Edit({K}/QUEUE.md)", f"Edit({K}/care/**)", f"Edit({K}/church/**)", f"Edit({K}/letters/**)",
          f"Edit({K}/sites.json)", f"Edit({K}/outbox/**)", f"Edit({K}/dates.json)"):
    check(r in deny, f"protected: {r} is denied (it exists, or is protected before it does)", deny)
check(not any("/briefs" in r or "/journal" in r or ".DS_Store" in r for r in deny),
      "briefs/, journal/, and .DS_Store are never in the deny list", deny)
check("Bash(kit-dates *)" in deny and "Bash(kit-feedback *)" in deny and "Bash(todo *)" in deny
      and "Bash(kit-queue *)" in deny, "Kit's record-changing commands are denied by name", deny)
check(deny[-2:] == ["mcp__broker__place_order", "mcp__broker"], "BLOCK_TOOLS, split on spaces, come last", deny[-4:])
check(len(deny) == len(set(deny)) and len(allow) == len(set(allow)), "no rule twice")
check("Bash(kit-preach *)" in deny, "--protect adds a rule the run doesn't declare", deny)

rc, allow, deny, err = runner("worklist")
check(f"Edit({K}/STATUS.md)" in deny and f"Edit({K}/STATUS.md)" not in allow,
      "worklist: STATUS.md is protected (only the morning brief declares it)", allow)
check(f"Edit({K}/QUEUE.md)" in deny, "worklist: QUEUE.md is denied: no run declares it")

rc, allow, deny, err = runner("preach", "--mode-tools", "Agent;Edit(~/Claude/Agents/kit/preaching/**);Bash(kit-preach:*)",
                              "--protect", "Bash(kit-preach *)")
check(f"Edit({K}/preaching/**)" in allow and f"Edit({K}/preaching/**)" not in deny and "Bash(kit-preach *)" not in deny,
      "a run of its own keeps the folder and the command it declares", deny)
rc, allow, deny, err = runner("sslesson", "--mode-tools",
                              "Edit(~/Claude/Agents/kit/preaching/sabbath-school/**);Bash(kit-preach --json:*)",
                              "--protect", "Bash(kit-preach *)")
check(f"Edit({K}/preaching/**)" not in deny and "Bash(kit-preach *)" not in deny,
      "a narrower declaration inside a protected folder, or of one subcommand, keeps it (a deny can't carve it)",
      deny)
rc, allow, deny, err = runner("journal", "--protect", "Bash(kit-preach *)")
check(f"Edit({K}/preaching/**)" in deny and "Bash(kit-preach *)" in deny,
      "other runs still have the folder and the command denied", deny)

rc, allow, deny, err = runner("morning", "--allow-tools", "Edit(~/Claude/Agents/kit/memory/context/**);Bash(kit-dates list:*)")
check(f"Edit({K}/memory/**)" in deny and "memory/context" in err and "stays denied" in err,
      "a never path stays denied when a run declares it, with a warning", err)
check("Bash(kit-dates *)" not in deny, "a declared subcommand keeps its Kit command (the owner's choice)", deny)

rc, allow, deny, err = runner("morning", "--allow-tools", "Bash(python3 ~/bin/x:*);Bash(date:*)",
                              "--extra", "mcp__tracker__get_demand", "--extra", "Edit(~/library/demands/**)")
check(allow.count("Bash(date:*)") == 1 and f"Bash(python3 {home.as_posix()}/bin/x:*)" in allow
      and "mcp__tracker__get_demand" in allow and "Edit(~/library/demands/**)" in allow,
      "ALLOW_TOOLS and an option's extras join the list; a ~/ Bash rule gets its twin; nothing doubles", allow)

rc, allow, deny, err = runner("weekly", platform="windows")
fwd = kit.as_posix()
check(f"Bash(python {fwd}/.install/shared/bin/kit-queue hygiene:*)" in allow
      and f"Bash(py -3 {fwd}/.install/shared/bin/kit-queue hygiene:*)" in allow
      and f"Edit({K}/briefs/**)" in allow and f"Edit({fwd}/briefs/**)" in allow,
      "windows: python and py -3 forms, and briefs/ both as ~/ and as earlier versions spelled it", allow)
check(f"Edit({K}/memory/**)" in deny, "windows: the same deny list", deny)

rc, o, e = run("runner", "--mode", "Bad Mode")
check(rc == 2 and o == "", "a bad mode name: rc 2 and no rules", o + e)
other = tmp / "elsewhere" / "kit"
(other / "briefs").mkdir(parents=True)
if os.name != "nt":
    rc, allow, deny, err = runner("morning", KIT_DIR=str(other))
    check(f"Edit(/{other.as_posix()}/briefs/**)" in allow and f"Edit(/{other.as_posix()}/memory/**)" in deny,
          "a Kit folder outside the home folder is written //absolute", (allow[:3], deny[:2]))

# ---------------------------------------------------------------- UNATTENDED_PROTECT's forms
prot = kp.protections(kit, "Bash(kit-preach *);~/Documents/Records;money;ledger.json", "")
rules = [r for r, _t, _w in prot]
check("Edit(~/Documents/Records/**)" in rules and f"Edit({K}/money/**)" in rules and f"Edit({K}/ledger.json)" in rules
      and "Bash(kit-preach *)" in rules, "UNATTENDED_PROTECT: a ~/ path, a Kit folder, a Kit file, and a rule", rules)

# ---------------------------------------------------------------- overlap and coverage
ov = kp.overlaps
check(ov("Bash(kit-preach:*)", "Bash(kit-preach *)") and ov("Bash(kit-preach --json:*)", "Bash(kit-preach *)")
      and ov("Bash(kit-preach)", "Bash(kit-preach *)") and not ov("Bash(kit-preachx *)", "Bash(kit-preach *)")
      and not ov(f"Bash(python3 {K}/.install/shared/bin/kit-queue hygiene:*)", "Bash(kit-queue *)")
      and ov("Bash", "Bash(kit-dates *)"), "overlaps: Bash prefixes, word boundaries, other spellings, bare Bash")
check(ov(f"Edit({K}/preaching/x/**)", f"Edit({K}/preaching/**)") and ov(f"Edit({K}/**)", f"Edit({K}/care/**)")
      and not ov(f"Edit({K}/briefs/**)", f"Edit({K}/care/**)") and ov(f"Write({K}/content/**)", f"Edit({K}/content/**)")
      and not ov(f"Edit({K}/care2/**)", f"Edit({K}/care/**)"), "overlaps: Edit paths, Write counts as Edit")
check(ov("mcp__broker", "mcp__broker__place_order") and ov("mcp__broker__*", "mcp__broker__get_quote")
      and not ov("mcp__broker__get_quote", "mcp__broker__place_order") and not ov("mcp__a__x", "mcp__b__x"),
      "overlaps: MCP servers and tools")
cv = kp.covers
check(cv("Bash(kit-library *)", "Bash(kit-library deliver *)") and not cv("Bash(kit-library deliver *)", "Bash(kit-library *)")
      and cv(f"Edit({K}/memory/**)", f"Edit({K}/memory/x.md)") and not cv(f"Edit({K}/memory/x.md)", f"Edit({K}/memory/**)")
      and cv("Bash(kit-dates *)", "Bash(kit-dates:*)"), "covers: one rule inside another")

# ---------------------------------------------------------------- the small jobs (kit_claude)
DENY = ["Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent"]
extra = kp.unattended_deny(["Read(~/Claude/Agents/kit/receipts/**)"], DENY)
check(not any(r.startswith("Edit(") or r.startswith("Bash(") for r in extra) and "mcp__broker" in extra,
      "a job that denies every edit and command gets no Edit or Bash rule, but gets BLOCK_TOOLS", extra)
extra = kp.unattended_deny([f"Edit({K}/content/**)", f"Write({K}/content/**)"], ["Bash", "WebFetch"])
check(f"Edit({K}/memory/**)" in extra and f"Edit({K}/content/**)" not in extra and f"Edit({K}/QUEUE.md)" in extra
      and not any(r.startswith("Bash(") for r in extra),
      "a job that may edit its own folder: protected everywhere else, its folder kept", extra)
extra = kp.unattended_deny(["Bash(kit-dates list *)"], ["Edit"])
check("Bash(kit-dates *)" not in extra and "Bash(kit-feedback *)" in extra and not any(r.startswith("Edit(") for r in extra),
      "a job that declares a command keeps it; the other record commands are denied", extra)

# ---------------------------------------------------------------- kit_claude.ask_claude passes it on
if os.name != "nt":
    import kit_claude  # noqa: E402
    fake = home / ".local" / "bin" / "claude"
    fake.parent.mkdir(parents=True, exist_ok=True)
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{tmp}/args.txt"\necho \'{{"result": "fine"}}\'\n')
    fake.chmod(0o755)
    rc, text = kit_claude.ask_claude("hello", mode="test", allowed=[f"Edit({K}/content/**)"], deny=["Bash", "WebFetch"])
    got = (tmp / "args.txt").read_text().splitlines() if (tmp / "args.txt").exists() else []
    dis = got[got.index("--disallowedTools") + 1:] if "--disallowedTools" in got else []
    check(rc == 0 and text == "fine" and f"Edit({K}/memory/**)" in dis and f"Edit({K}/QUEUE.md)" in dis
          and f"Edit({K}/content/**)" not in dis and "Bash" in dis and not any(d.startswith("Bash(") for d in dis),
          "ask_claude: a job that may edit its folder gets the deny list, its folder kept, Bash still bare", got)
    (tmp / "args.txt").unlink()
    rc, text = kit_claude.ask_claude("hello", mode="test", allowed=["Read"])
    got = (tmp / "args.txt").read_text().splitlines()
    dis = got[got.index("--disallowedTools") + 1:]
    check(rc == 0 and "Edit" in dis and not any(d.startswith("Edit(") for d in dis),
          "ask_claude: a read-only job needs no Edit rules (it denies every edit)", dis)
    sys.modules.pop("kit_permissions", None)
    blocker = tmp / "blocker"
    blocker.mkdir()
    (blocker / "kit_permissions.py").write_text("raise ImportError('broken on purpose')\n")
    sys.path.insert(0, str(blocker))
    (tmp / "args.txt").unlink()
    log = tmp / "job.log"
    rc, text = kit_claude.ask_claude("hello", mode="test", allowed=[f"Edit({K}/content/**)"], log=log)
    check(rc == 126 and not (tmp / "args.txt").exists() and "deny list couldn't be built" in log.read_text(),
          "ask_claude: no deny list, no run (rc 126, logged)", (rc, log.read_text() if log.exists() else ""))
    sys.path.remove(str(blocker))
    sys.modules.pop("kit_permissions", None)
    sys.modules["kit_permissions"] = kp

# ---------------------------------------------------------------- the config
cfg = kp.read_config(kit)
check(cfg.get("UNATTENDED_PROTECT", "").startswith("Bash(kit-preach *)") and cfg.get("BLOCK_TOOLS", "").endswith("mcp__broker"),
      "read_config: quotes of either kind, comments skipped", cfg)

# ---------------------------------------------------------------- kit-permissions
rc, o, e = run("explain", "morning", script=TOOL)
check(rc == 0 and "Its own list" in o and "STATUS.md" in o and "kept, because this run's own list declares them" in o,
      "explain morning: its own list, and STATUS.md kept", o[:1500] + e)
taken = o.split("taken back:", 1)[1].split("\n  ", 1)[1].split("\n  partly", 1)[0] if "taken back:" in o else ""
check(f"Edit({K}/memory/**)" in taken and f"Edit({K}/QUEUE.md)" in taken and f"Edit({K}/care/**)" in taken
      and "Bash(kit-dates *)" in taken and f"Edit({K}/STATUS.md)" not in taken,
      "explain: the owner's allow rules this run takes back", taken)
check("partly taken back: 1" in o and "Bash(kit-library *)" in o, "explain: a broad allow is partly taken back", o[-1800:])
mine = o.split("Your allow rules", 1)[-1]
check("asks, so refused (a run can't answer): 1" in mine and "denied by your own settings: 1" in mine,
      "explain: an allow rule an ask rule covers is refused; one the owner's deny covers is denied", mine)
check("ask rules work as deny rules here" in o, "explain: says an unattended run can't answer an ask rule", o)
rc, o, e = run("explain", "preach", "--json", script=TOOL)
j = json.loads(o) if rc == 0 else {}
kept = [x["rule"] for x in j.get("report", []) if x["status"] == "kept by the run"]
check(rc == 0 and f"Edit({K}/preaching/**)" in kept and "Bash(kit-preach *)" in kept
      and any(x["rule"] == "Agent" for x in j["own"]), "explain --json: a run of its own, from its ALLOW_TOOLS_ line", kept)
CONFIG.write_text(CONFIG.read_text() + 'ALLOW_TOOLS_WORKLIST="Edit(~/Claude/Agents/kit/memory/context/**)"\n')
rc, o, e = run("explain", "worklist", script=TOOL)
left = o.split("free to edit:", 1)[-1]
check(rc == 0 and "memory" not in left and "doesn't count here" in o,
      "explain: a never path a run declares is shown as not counting, and not as free to edit", left + o[-600:])
CONFIG.write_text(CONFIG.read_text().replace('ALLOW_TOOLS_WORKLIST="Edit(~/Claude/Agents/kit/memory/context/**)"\n', ""))
rc, o, e = run("deny", "worklist", script=TOOL)
rc2, _a, deny, _e = runner("worklist", "--block-tools", kp.read_config(kit)["BLOCK_TOOLS"],
                           "--protect", kp.read_config(kit)["UNATTENDED_PROTECT"])
check(rc == 0 and o.split("\n")[:-1] == deny, "deny JOB prints what the runner passes, rule for rule",
      (o[:400], deny[:5]))
rc, o, e = run("list", script=TOOL)
check(rc == 0 and "morning" in o and "preach" in o and "(your own run)" in o, "list: the built-in runs and your own", o)
rc, o, e = run("explain", "nosuchrun", script=TOOL)
check(rc == 2 and "no run named" in e, "explain: an unknown run is refused, not shown as the morning brief", e)
CONFIG.write_text('EOD_MODEL="off"\n')
rc, o, e = run("explain", "eod", script=TOOL)
check(rc == 0 and "no model call" in o, "explain eod: says the wrap makes no model call unless EOD_MODEL is on", o[:400])
(home / ".claude" / "settings.json").write_text("{not json")
rc, o, e = run("explain", "worklist", script=TOOL)
check(rc == 0 and "unreadable" in o, "explain: a settings file it can't read is named, and the rest still shows", o[:900] + e)

shutil.rmtree(tmp)
print(f"\n{'FAILED' if fails else 'passed'}: kit_permissions and kit-permissions, {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
