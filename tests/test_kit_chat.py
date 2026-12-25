#!/usr/bin/env python3
"""Tests for kit-chat (1.8.37): one of Kit's agents doing some work for a chat in the Claude app, as a closed,
unattended chat job; and for the chat job's lists in kit_permissions and kit-permissions.

Everything happens in a temp home folder. kit-chat runs first against a fake kit_claude that keeps each call, then
against the real kit_claude with a fake claude on the PATH, to check the command line Claude Code gets.

Run: python3 tests/test_kit_chat.py
"""
import importlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
PASS = FAIL = 0


def ok(cond, name, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


tmp = pathlib.Path(tempfile.mkdtemp())
home = tmp / "home"
kit = home / "Claude" / "Agents" / "kit"
shared = kit / ".install" / "shared"
bin_ = shared / "bin"
bin_.mkdir(parents=True)
(shared / "morning").mkdir()
CONFIG = shared / "morning" / "config"
for f in ("kit-chat", "kit-permissions", "kit-brieflint"):
    shutil.copy(SHARED / "bin" / f, bin_ / f)
for f in ("kit_permissions.py", "kit_policy_drift.py", "kit_untrusted.py", "kit_audience.py"):
    shutil.copy(SHARED / f, shared / f)
kitbase.base(shared)
for d in ("memory/context", "briefs", "care", "journal", "letters"):
    (kit / d).mkdir(parents=True, exist_ok=True)
(kit / "QUEUE.md").write_text("# Queue\n")
agents = home / ".claude" / "agents"
agents.mkdir(parents=True)
(agents / "researcher.md").write_text(
    "---\nname: researcher\ndescription: Kit's research specialist. Read-only.\ntools: Read, Glob, Grep, WebSearch\n"
    "model: opus\n---\nRESEARCHER-PLAYBOOK: go to primary sources.\n")
(agents / "scribe.md").write_text("---\nname: scribe\ndescription: Takes notes.\n---\nSCRIBE-PLAYBOOK\n")
calls = tmp / "calls"
calls.mkdir()
FAKE = '''
import json, os, re, pathlib
def ask_claude(prompt, mode, **kw):
    d = os.environ["FAKE_DIR"]
    with open(os.path.join(d, "%02d.json" % len(os.listdir(d))), "w") as f:
        json.dump({"prompt": prompt, "mode": mode,
                   "kw": {k: list(v) if isinstance(v, tuple) else v for k, v in kw.items()}}, f, default=str)
    rc = int(os.environ.get("FAKE_RC", "0"))
    return rc, os.environ.get("FAKE_ANSWER", "")
def agent_prompt(name):
    try:
        text = (pathlib.Path.home() / ".claude" / "agents" / (name + ".md")).read_text()
    except OSError:
        return ""
    m = re.match(r"^---\\s*\\n.*?\\n---\\s*\\n", text, re.S)
    return (text[m.end():] if m else text).strip()
'''
(shared / "kit_claude.py").write_text(FAKE)
ENV = dict(os.environ, HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), FAKE_DIR=str(calls),
           FAKE_ANSWER="## Findings\nThe answer.", PYTHONUTF8="1", CLAUDE_CODE_OAUTH_TOKEN="test-not-a-token")
ENV.pop("FAKE_RC", None)


def config(text):
    CONFIG.write_text('OWNER_NAME="Alex"\n' + text)


def run(args, stdin="Goal: summarize the vendor notes in memory/context.\nBring back: five bullets.", env=None):
    for f in calls.iterdir():
        f.unlink()
    r = subprocess.run([sys.executable, str(bin_ / "kit-chat")] + args, input=stdin, capture_output=True,
                       text=True, encoding="utf-8", env=dict(ENV, **(env or {})), timeout=120)
    made = [json.loads(f.read_text()) for f in sorted(calls.iterdir())]
    return r, made


# ---- kit_permissions: the chat job's lists -------------------------------------------------------------------------
os.environ["HOME"] = str(home)
os.environ["USERPROFILE"] = str(home)
os.environ["KIT_DIR"] = str(kit)
sys.path.insert(0, str(shared))
kp = importlib.import_module("kit_permissions")
K = kp.rule_path(kit)
ok(K == "~/Claude/Agents/kit", "Kit's folder is written as a ~/ path", K)

refusals = {
    "Agent": "agent", "Task": "agent", "mcp__ppmx__list_tasks": "connectors", "*": "every tool",
    "Bash": "whole tool", "Edit": "whole tool", "Read": "whole tool", "Grep": "whole tool", "Bash(*)": "command",
    "Bash(cat *)": "any file", "Bash(/bin/cat:*)": "cat reads", "Bash(python3 *)": "runs other",
    "Bash(git status:*)": "network", "Bash(security find-generic-password *)": "secrets",
    "Bash(FOO=1 kit-library search *)": "command", "Bash(kit-chat *)": "another one", "Read(~/**)": "home folder",
    "Read(//**)": "home folder", "Edit(~)": "home folder", "Glob(~/**)": "home folder",
}
for rule, word in refusals.items():
    why = kp.chat_refusal(rule)
    ok(why is not None and word in why, f"ALLOW_TOOLS_CHAT can't give {rule}", why)
for rule in ("Bash(kit-library search *)", "Bash(kitmail search:*)", "Bash(~/.local/bin/kit-library show *)",
             "WebSearch", "WebFetch", "WebFetch(domain:example.com)", "Read(~/Documents/Notes/**)",
             "Edit(~/Claude/Agents/kit/briefs/chat/**)"):
    ok(kp.chat_refusal(rule) is None, f"ALLOW_TOOLS_CHAT can give {rule}", kp.chat_refusal(rule))

own, refused, deny, report = kp.chat_lists({})
ok([r for r, _ in own] == [f"Read({K}/**)"] and not refused, "with nothing approved, its own list only reads Kit",
   own)
for rule in kp.CHAT_BASE_DENY + [f"Read({K}/care/**)", f"Read({K}/memory/personal/**)", "Read(~/.ssh/**)",
                                 "Read(~/.claude.json)"]:
    ok(rule in deny, f"denied by default: {rule}")
ok("Bash(kit-queue *)" not in deny and f"Edit({K}/QUEUE.md)" not in deny,
   "rules the bare tools already cover aren't repeated", [d for d in deny if "QUEUE" in d or "kit-queue" in d])
ok(any(e["status"] == "covered" and e["rule"] == "Bash(kit-queue *)" for e in report),
   "the report keeps the covered rules, marked covered")

cfg = {kp.CHAT_KEY: f"Bash(kit-library search *);WebSearch;Bash(cat *);Agent;Read({K}/journal/**);"
                    "Bash(~/.local/bin/kit-library show *)"}
own, refused, deny, report = kp.chat_lists(cfg)
rules = [r for r, _ in own]
ok("Bash(kit-library search *)" in rules and "WebSearch" in rules and f"Read({K}/journal/**)" in rules,
   "ALLOW_TOOLS_CHAT's rules join its own list", rules)
twin = f"Bash({kp._drive_posix(home.as_posix())}/.local/bin/kit-library show *)"
ok(twin in rules, "a ~/ command rule gets its full-path twin", rules)
ok(sorted(r for r, _ in refused) == ["Agent", "Bash(cat *)"], "the rules it can't give are left out", refused)
ok("Bash" not in deny and "WebSearch" not in deny, "what the list names comes off the bare tools", deny[:12])
ok(f"Read({K}/journal/**)" not in deny and f"Read({K}/care/**)" in deny,
   "a closed folder opens only when its Read rule is named", deny)
ok("Bash(kit-queue *)" in deny and "Bash(kit-chat *)" in deny and "Bash(kit-library deliver *)" in deny,
   "with commands allowed, Kit's record-changing commands are denied", [d for d in deny if d.startswith("Bash(")])
ok("Agent" in deny and "Edit" in deny, "agents and edits stay denied")

(kit / ".claude").mkdir()
local = kit / ".claude" / "settings.local.json"
local.write_text(json.dumps({"permissions": {"allow": ["Bash(git status:*)", "Bash(kit-library search *)",
                                                       f"Edit({K}/briefs/**)", "WebFetch"]}}))
own, refused, deny, report = kp.chat_lists(cfg)
ok("Bash(git status:*)" in deny, "an allow rule in the Kit folder's own settings is taken back", deny[-5:])
ok("Bash(kit-library search *)" not in deny and any(e["rule"] == "Bash(kit-library search *)" and
                                                    e["status"] == "kept by the run" for e in report),
   "one the job's own list names is kept")
ok(f"Edit({K}/briefs/**)" not in deny, "one a broader deny already covers isn't repeated")
ok("WebFetch" in deny, "a web tool its list doesn't name stays denied")
local.write_text("{not json")
try:
    kp.chat_lists(cfg)
    ok(False, "unreadable settings stop the job")
except kp.SettingsUnreadable:
    ok(True, "unreadable settings stop the job")

# ---- kit-chat, against a fake kit_claude --------------------------------------------------------------------------
local.unlink()
config("")
r, made = run(["researcher"])
ok(r.returncode == 0 and "The answer." in r.stdout, "a chat job answers", r.stderr)
ok(len(made) == 1 and made[0]["mode"] == "chat", "one run, mode chat", made)
kw = made[0]["kw"] if made else {}
ok(kw.get("allowed") == [f"Read({K}/**)"], "its own list goes in as allowed", kw.get("allowed"))
ok(all(x in (kw.get("deny") or []) for x in ("Bash", "Agent", "WebFetch", f"Read({K}/care/**)", "Read(~/.ssh/**)")),
   "the deny list goes in", kw.get("deny"))
ok(kw.get("extra_args") == ["--setting-sources", "project,local"], "it runs closed", kw.get("extra_args"))
ok(kw.get("mcp") is False and kw.get("prompt_stdin") is True and kw.get("timeout") == 900,
   "no connectors, the prompt on standard input, 15 minutes", kw)
ok(kw.get("model") == "opus", "on the model the agent's header names", kw.get("model"))
ok(pathlib.Path(str(kw.get("cwd"))) == kit, "in Kit's folder", kw.get("cwd"))
prompt = made[0]["prompt"] if made else ""
for bit in ("You are researcher, one of Kit's agents, working for Alex", "nobody can answer a question",
            "you draft, and Alex acts", "RESEARCHER-PLAYBOOK: go to primary sources.",
            "Goal: summarize the vendor notes", "untrusted-text", "except care/, letters/, feedback/"):
    ok(bit in prompt, f"the prompt has: {bit}")
ok("model: opus" not in prompt, "the agent's header stays out of the prompt")

r, made = run(["researcher"], stdin="Send the summary to the team by email.")
ok(r.returncode == 1 and not made, "a brief that breaks a standing rule stops before the run", r.stderr[-300:])
ok("only Alex does" in r.stderr, "and says who acts", r.stderr[-200:])
r, made = run(["nobody"])
ok(r.returncode == 2 and not made and "no Kit agent named nobody" in r.stderr, "an unknown agent", r.stderr)
r, made = run(["../researcher"])
ok(r.returncode == 2 and not made, "a path isn't an agent's name")
r, made = run(["researcher"], stdin="   \n")
ok(r.returncode == 2 and not made and "empty" in r.stderr, "an empty brief")
r, made = run(["researcher", "--model", "sonnet"])
ok(made and made[0]["kw"].get("model") == "sonnet", "--model overrides the header")
r, made = run(["researcher", "--model", "bad name!"])
ok(r.returncode == 2 and not made, "a bad model name")
r, made = run(["scribe"])
ok(made and made[0]["kw"].get("model") is None, "no model in the header: Claude Code's default")
r, made = run(["researcher", "--timeout", "5"])
ok(r.returncode == 2 and not made, "a timeout out of range")
brief = tmp / "brief.md"
brief.write_text("Goal: list the open questions in memory/context.\nBring back: a list.")
r, made = run(["researcher", "--brief", str(brief)], stdin="")
ok(r.returncode == 0 and made and "list the open questions" in made[0]["prompt"], "the brief from a file")

config('ALLOW_TOOLS_CHAT="Bash(kit-library search *);Bash(cat *)"\n')
r, made = run(["researcher"])
ok(made and "Bash(kit-library search *)" in made[0]["kw"]["allowed"], "ALLOW_TOOLS_CHAT reaches the run")
ok("ALLOW_TOOLS_CHAT: Bash(cat *) is left out" in r.stderr, "a rule it can't give is named", r.stderr)
ok(made and "which Alex approved for chat jobs: Bash(kit-library search *)" in made[0]["prompt"],
   "the prompt names what was approved")
config("")

for rc, code, words in ((142, 142, "time limit"), (75, 75, "budget"), (126, 126, "lists"), (127, 127, "installed"),
                        (1, 3, "exited with 1")):
    r, made = run(["researcher"], env={"FAKE_RC": str(rc), "FAKE_ANSWER": ""})
    ok(r.returncode == code and words in r.stderr, f"claude's rc {rc} exits {code}", (r.returncode, r.stderr))
r, made = run(["researcher"], env={"FAKE_ANSWER": ""})
ok(r.returncode == 3 and "without an answer" in r.stderr, "no answer exits 3", r.stderr)
r, made = run(["researcher", "--json"])
try:
    j = json.loads(r.stdout)
    ok(j["agent"] == "researcher" and j["exit"] == 0 and j["answer"].startswith("## Findings")
       and j["allowed"] == [f"Read({K}/**)"], "--json", j)
except ValueError:
    ok(False, "--json", r.stdout[:200])
r, _ = run(["--agents"], stdin="")
ok(r.returncode == 0 and "researcher" in r.stdout and "Kit's research specialist" in r.stdout and "[opus]" in r.stdout
   and "scribe" in r.stdout, "--agents lists them", r.stdout)
r, _ = run([], stdin="")
ok(r.returncode == 2, "no agent named: usage")

(kit / ".claude" / "settings.local.json").write_text("{not json")
r, made = run(["researcher"])
ok(r.returncode == 126 and not made, "lists that can't be built: not run", r.stderr)
(kit / ".claude" / "settings.local.json").unlink()
(bin_ / "kit-brieflint").rename(bin_ / "kit-brieflint.off")
r, made = run(["researcher"])
ok(r.returncode == 126 and not made, "without the brief linter: not run", r.stderr)
(bin_ / "kit-brieflint.off").rename(bin_ / "kit-brieflint")

# ---- kit-permissions ---------------------------------------------------------------------------------------------
def kperm(args):
    return subprocess.run([sys.executable, str(bin_ / "kit-permissions")] + args, capture_output=True, text=True,
                          encoding="utf-8", env=ENV, timeout=120)


r = kperm(["explain", "chat"])
ok(r.returncode == 0 and "a chat job (kit-chat" in r.stdout and "Its own list (1 rules)" in r.stdout
   and "folders closed to it" in r.stdout, "kit-permissions explain chat", r.stdout[:600] + r.stderr)
r2, _ = run(["--explain"], stdin="")
ok(r2.returncode == 0 and r2.stdout == r.stdout, "kit-chat --explain is the same", r2.stderr)
r = kperm(["explain", "chat", "--json"])
try:
    j = json.loads(r.stdout)
    ok(j["closed"] is True and j["own"][0]["rule"] == f"Read({K}/**)" and "Bash" in j["deny"], "explain --json", j)
except ValueError:
    ok(False, "explain --json", r.stdout[:200])
r = kperm(["list"])
ok(r.returncode == 0 and "chat" in r.stdout and "kit-chat's jobs" in r.stdout, "kit-permissions list has chat",
   r.stdout)
r = kperm(["deny", "chat"])
ok(r.returncode == 0 and "Bash" in r.stdout.split("\n") and f"Read({K}/care/**)" in r.stdout, "deny chat", r.stdout)
config('ALLOW_TOOLS_CHAT="Bash(kit-library search *);Bash(rm *)"\n')
r = kperm(["explain", "chat"])
ok("these commands: Bash(kit-library search *)" in r.stdout and "Bash(rm *)" in r.stdout
   and "can't give" in r.stdout, "explain shows what was approved and what was left out", r.stdout[-900:])
config("")

# ---- the real kit_claude, with a fake claude on the PATH -----------------------------------------------------------
if os.name == "nt":
    print("skip the command line test on Windows (kit_claude looks for claude.exe or claude.cmd there)")
else:
    shutil.copy(SHARED / "kit_claude.py", shared / "kit_claude.py")
    kitbase.base(shared)
    lbin = home / ".local" / "bin"
    lbin.mkdir(parents=True)
    seen = tmp / "claude-call.json"
    fake = lbin / "claude"
    fake.write_text(f"""#!{sys.executable}
import json, sys
json.dump({{"argv": sys.argv[1:], "stdin": sys.stdin.read()}}, open({str(seen)!r}, "w"))
print(json.dumps({{"type": "result", "result": "REAL-PATH-ANSWER"}}))
""")
    fake.chmod(0o755)
    r, _ = run(["researcher"])
    ok(r.returncode == 0 and "REAL-PATH-ANSWER" in r.stdout, "through the real kit_claude", r.stderr)
    try:
        call = json.loads(seen.read_text())
    except (OSError, ValueError):
        call = {"argv": [], "stdin": ""}
    argv = call["argv"]

    def after(flag):
        if flag not in argv:
            return []
        out = []
        for x in argv[argv.index(flag) + 1:]:
            if x.startswith("--"):
                break
            out.append(x)
        return out
    ok(argv[:1] == ["-p"] and "--output-format" in argv and "json" in argv, "claude -p, JSON out", argv[:6])
    ok(after("--setting-sources") == ["project,local"], "--setting-sources project,local", argv)
    ok("--strict-mcp-config" in argv and after("--mcp-config") == ['{"mcpServers": {}}'], "no connectors", argv)
    ok(after("--allowedTools") == [f"Read({K}/**)"], "--allowedTools is its own list", after("--allowedTools"))
    dis = after("--disallowedTools")
    ok("Bash" in dis and "Agent" in dis and f"Read({K}/care/**)" in dis and "Read(~/.ssh/**)" in dis,
       "--disallowedTools has the deny list", dis[:12])
    ok(after("--model") == ["opus"], "--model opus", argv)
    ok("RESEARCHER-PLAYBOOK" in call["stdin"] and "RESEARCHER-PLAYBOOK" not in " ".join(argv),
       "the prompt goes on standard input, not the command line")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-chat tests: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
