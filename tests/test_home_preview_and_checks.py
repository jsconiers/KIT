#!/usr/bin/env python3
"""Kit's home page and palette (kit-home), a change tried beside what you have (kit-preview), the privacy map (kit-privacy), the
injection canaries (kit-selftest canaries), the alarm for skills and hooks (kit-toolwatch), and what could be retired
(kit-commands retire): 1.9.0. Every record here is made up, in throwaway folders; no model and no network."""
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARED = ROOT / "shared"
sys.path.insert(0, str(SHARED))
passed, failed = 0, []


def check(ok, what, extra=""):
    global passed
    print(("ok   " if ok else "FAIL ") + what)
    if ok:
        passed += 1
    else:
        failed.append(what)
        print("     " + str(extra)[:1500].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home, kit = tmp / "home", tmp / "home/Claude/Agents/kit"
for d in (".install/shared/morning", ".install/state", "briefs", "memory/context"):
    (kit / d).mkdir(parents=True, exist_ok=True)
CFG = kit / ".install/shared/morning/config"
CFG.write_text('OWNER_NAME="Sam"\n', encoding="utf-8")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "TOOLWATCH", "CLAUDE"))}
ENV.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), PYTHONIOENCODING="utf-8", KIT_TODAY="2026-12-22", UNDO="off")


def run(tool, *args, env=None, shared=SHARED):
    r = subprocess.run([sys.executable, str(shared / "bin" / tool), *args], capture_output=True, text=True, encoding="utf-8",
                       env={**ENV, **(env or {})}, stdin=subprocess.DEVNULL, timeout=180)
    return r.returncode, r.stdout + r.stderr


def private(p):
    return os.name == "nt" or p.stat().st_mode & 0o077 == 0


# ---- the home page and its palette
(kit / "QUEUE.md").write_text("""# Queue

## Sam
- [ ] **Send the plan to the board** (due 20-Dec-2026, added 01-Dec-2026)
- [ ] **Call </script><b>Pat</b>** (due 22-Dec-2026, added 01-Dec-2026)
- [ ] **Order paint** (due 24-Dec-2026, added 01-Dec-2026)
- [ ] **Next spring** (due 24-Apr-2027, added 01-Dec-2026)

## Kit

## Done
""", encoding="utf-8")
(kit / ".install/state/toolwatch-held.json").write_text('{"held": ["mcp__mail__send_message", "Skill(two)"]}')
(kit / "briefs/extra-errands.txt").write_text("Errands needed soon\n- one\n- two\n", encoding="utf-8")
rc, o = run("kit-home")
page = kit / "briefs/home.html"
h = page.read_text(encoding="utf-8")
check(rc == 0 and private(page), "the page is built, for its owner only", o)
check("Send the plan to the board" in h and "Order paint" in h and "Next spring" not in h, "late, due today, and the week ahead; not next spring")
check("</script><b>Pat" not in h and "&lt;/script&gt;&lt;b&gt;Pat" in h, "a title can't break out of the page")
check("default-src 'none'" in h and not re.search(r'(?:src|href)="https?:', h), "it asks the network for nothing")
check("2 decisions waiting" in h and "Errands needed soon" in h and "2 lines" in h, "decisions, and a desk with something to say")
data = json.loads(re.search(r'<script type="application/json" id="d">(.*?)</script>', h, re.S).group(1))
acts = {a["label"]: a for a in data["actions"]}
check(acts["Done: Send the plan to the board"]["command"] == "todo done 1" and acts["Done: Send the plan to the board"]["changes"], "an action has its details filled in")
check(acts["mail: send_message"]["command"] == "kit-toolwatch approve mail send_message --yes" and acts["the skill two"]["changes"], "and a decision its command")
check(not acts["Everything waiting for my yes"]["changes"], "one that only reads says so")
rc, o = run("kit-home", "pin", "Blue sky", "kit-library", "search", "blue sky")
run("kit-home", "pin", "Tidy", "kit-queue dupes --fix")
rc, o = run("kit-home", "palette")
check(o.splitlines()[0] == "reads    Blue sky: kit-library search 'blue sky'" and "changes  Tidy:" in o, "pins come first; one Kit can't vouch for counts as changing", o)
check(run("kit-home", "unpin", "Tidy")[0] == 0 and run("kit-home", "unpin", "Tidy")[0] == 1, "unpin")

# ---- a prompt, now and changed
import kit_preview as kp  # noqa: E402
d = kp.diff("# B\n## One\n- a\n- b\n## Two\n- c\n", "# B\n## One\n- a\n- B2\n## Three\n- d\n")
check(d["only_now"] == ["Two"] and d["only_new"] == ["Three"] and next(r for r in d["sections"] if r["section"] == "One")["gone"] == ["b"], "what came and went", d)
for d_ in ("care", "binder", "journal"):
    (kit / d_).mkdir(exist_ok=True)
    (kit / d_ / "x.json").write_text("{}")
(kit / "STATUS.md").write_text("x", encoding="utf-8")
got = kp.inputs(kit, "Read QUEUE.md, care/x.json, binder/x.json and briefs/none.txt")
check("QUEUE.md" in got and "briefs/extra-errands.txt" in got and not any(g.startswith(("care", "binder")) for g in got), "the inputs, without the closed folders", got)
bin_ = home / ".local/bin"
bin_.mkdir(parents=True, exist_ok=True)
fake = bin_ / "claude"
fake.write_text(f"""#!{sys.executable}
import json, sys, pathlib
said = sys.stdin.read()
log = pathlib.Path({str(tmp / 'asked.jsonl')!r}); log.open("a").write(json.dumps([sys.argv[1:], said]) + "\\n")
print(json.dumps({{"result": "# Brief\\n## To-dos\\n- a\\n" + ("## New\\n- z\\n" if "CHANGED" in said else "- b\\n")}}))
""", encoding="utf-8")
fake.chmod(0o755)
(kit / ".install/shared/morning/prompt.md").write_text("You are Kit, for {{OWNER}}. Read ~/Claude/Agents/kit/QUEUE.md.\n", encoding="utf-8")
new = tmp / "new.md"
new.write_text("You are Kit, for {{OWNER}}. CHANGED. Read ~/Claude/Agents/kit/QUEUE.md.\n", encoding="utf-8")
rc, o = run("kit-preview", "prompt", "--with", str(new))
check(rc == 0 and "Add --yes" in o and not (tmp / "asked.jsonl").exists(), "without --yes no model is asked", o)
if os.name != "nt":           # the stand-in is a script; Windows would need a .cmd
    before = {p: p.read_bytes() for p in kit.rglob("*") if p.is_file()}
    rc, o = run("kit-preview", "prompt", "--with", str(new), "--yes")
    asked = [json.loads(x) for x in (tmp / "asked.jsonl").read_text().splitlines()]
    out = kit / "briefs/preview-prompt.html"
    check(rc == 0 and len(asked) == 2 and "Sections that would come: New" in o and private(out), "two runs, set side by side", o)
    a = asked[0][0]
    allowed = a[a.index("--allowedTools") + 1:a.index("--disallowedTools")]
    denied = a[a.index("--disallowedTools") + 1:]
    check(len(allowed) == 1 and allowed[0].startswith("Read(") and str(kit) not in allowed[0] and "Bash" in denied and "Write" in denied
          and any(x.startswith("Read(") and x.endswith("Claude/Agents/kit/**)") for x in denied), "it may read the copies and nothing else", a)
    check("for Sam" in asked[0][1] and "~/Claude/Agents/kit/QUEUE.md" not in asked[0][1] and "practice run" in asked[0][1], "the prompt points at the copies")
    check(all(p.read_bytes() == b for p, b in before.items()), "nothing of yours changed")
check(run("kit-preview", "prompt", "--with", str(kit / ".install/shared/morning/prompt.md"))[1].startswith("The two prompts are the same"), "the same prompt")

# ---- a week with a scheduling rule
rc, o = run("kit-preview", "week", "DELIVERY=imessage")
check(rc == 1 and "kit-settings look" in o, "where things go isn't a scheduling rule", o)
check(run("kit-preview", "week", 'X="1')[0] == 2 and run("kit-preview", "week", "NOBODY_READS_THIS=1")[0] == 1, "a setting no desk reads")
rc, o = run("kit-preview", "week", "STORAGE_WARN_DAYS=9999", "STORAGE_RESERVE_GB=999999", "--days", "2")
check(rc == 0 and "V1 is on until 2026-12-24" in o and "hasn't changed" in o, "a trial starts", o)
cfg = CFG.read_text(encoding="utf-8")
rc, o = run("kit-preview", "brief")
note = kit / ".install/state/trials/V1/2026-12-22.json"
check(rc == 0 and o == "" and note.exists() and private(note) and CFG.read_text(encoding="utf-8") == cfg, "a day is compared without a word, and the setting stays", o)
check("care" not in str(list(kp.mirror(kit, tmp / "mir").iterdir())) and (tmp / "mir/QUEUE.md").exists() and not (tmp / "mir/journal").exists(), "the copies leave the closed folders out")
check('STORAGE_WARN_DAYS="9"' in (kp.mirror(kit, tmp / "mir2", {"STORAGE_WARN_DAYS": "9"}) / ".install/shared/morning/config").read_text(), "the change is in the copy")
rc, o = run("kit-preview", "brief", env={"KIT_TODAY": "2026-12-24"})
check("A trial that's over" in o and "V1" in o, "and it speaks up at the end", o)
check(run("kit-preview", "brief", env={"KIT_TODAY": "2026-12-25"})[1] == "", "once")
rc, o = run("kit-preview", "show", "V1")
check(rc == 0 and private(kit / "briefs/preview-week.html"), "side by side", o)
check(run("kit-preview", "stop", "V1", "--forget")[0] == 0 and not note.exists(), "forgotten")

# ---- the privacy map
rc, o = run("kit-privacy", "--json")
m = json.loads(o)
rows = {r["name"]: r for r in m["rows"]}
check(rows["journal"]["texts"] == "closed" and rows["journal"]["models"] == "closed" and rows["QUEUE.md"]["texts"] == "open", "who each is closed to, from the code", rows)
check(any(p.startswith("care:") and "nobody has said" in p for p in m["problems"]), "a folder nobody declared is named", m["problems"])
run("kit-privacy", "declare", "care", "care", "notes")
run("kit-privacy", "declare", "binder", "private")
rc, o = run("kit-privacy", "--json")
check(not any("nobody has said" in p for p in json.loads(o)["problems"]), "until it's declared", o)
check(run("kit-privacy", "declare", "care", "everyone")[0] == 2 and run("kit-privacy", "declare", "nowhere", "work")[0] == 1, "only real audiences and folders")
if os.name != "nt":
    # "Others could open it" needs a way in from the top, and a Mac's own temp folder lets nobody else in (1.9.1).
    way_in = all(os.stat(d).st_mode & 0o011 for d in tmp.parents)
    for p in (tmp, home, home / "Claude", home / "Claude/Agents", kit, kit / "journal"):
        os.chmod(p, 0o755)
    os.chmod(kit / "journal/x.json", 0o644)
    check(("journal: other people" in run("kit-privacy", "brief")[1]) == way_in, "a private folder others could open is named"
          if way_in else "a folder left open inside a temp folder that's yours alone isn't")
    os.chmod(kit, 0o700)
    check("journal: other people" not in run("kit-privacy", "brief")[1], "closed once Kit's own folder is")

# what you declare private or care is closed, not only named (1.9.1)
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import kit_audience  # noqa: E402
import kit_permissions as kpm  # noqa: E402
os.environ["KIT_DIR"] = str(kit)


def load(name):
    ld = importlib.machinery.SourceFileLoader("t_" + name.replace("-", "_"), str(SHARED / "bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


for d in ("hospital", "hobby"):
    (kit / d).mkdir()
    (kit / d / "n.md").write_text("x", encoding="utf-8")
run("kit-privacy", "declare", "hobby", "personal")
tb = load("kit-textback")
tb.base.at(kit)
RULE = "Read(~/Claude/Agents/kit/{}/**)"
check(RULE.format("hospital") not in tb.textdo.ask_command("q", "m"), "open before it's declared")
run("kit-privacy", "declare", "hospital", "private")
ask = tb.textdo.ask_command("q", "m")
check(RULE.format("hospital") in ask and RULE.format("hobby") not in ask, "a texted question can't read a folder declared private; a personal one it can", ask[-8:])
check(all(RULE.format(d) in ask for d in ("binder", "credit")), "nor the binder or the credit desk, declared or not", ask[-12:])
deny = kpm.chat_lists({}, kit)[2]
k = kpm.rule_path(kit)
check(all(f"Read({k}/{d}/**)" in deny for d in ("hospital", "binder", "credit")) and f"Read({k}/hobby/**)" not in deny, "nor can a chat", deny[-6:])
check("hospital/ is one of" in (kit_audience.file_decision(kit / "hospital/n.md", kit) or "") and kit_audience.file_decision(kit / "hobby/n.md", kit) is None,
      "nor does a file in it go to another model")
lib = load("kit-library")
check("hospital" in lib.text_closed() and "hobby" not in lib.text_closed(), "nor does a text-safe search show it")
check("hospital/n.md" not in kp.inputs(kit, "memory/x hospital/n.md") and not (kp.mirror(kit, tmp / "mir3") / "hospital").exists(), "nor is it in a preview's copies")
rows = {r["name"]: r for r in json.loads(run("kit-privacy", "--json")[1])["rows"]}
check({rows["hospital"][x] for x in ("texts", "chat", "models")} == {"closed"} and rows["hobby"]["texts"] == "open", "and the map says so", rows["hospital"])
keep = (kit / ".install/privacy.json").read_text(encoding="utf-8")
(kit / ".install/privacy.json").write_text("not json")
check({"hobby", "hospital", "briefs"} <= set(kit_audience.declared_private(kit)), "a declaration that can't be read closes every folder until it's fixed")
(kit / ".install/privacy.json").write_text(keep, encoding="utf-8")

rc, o = run("kit-privacy", "page")
check(rc == 0 and private(kit / "briefs/privacy-map.md") and "| journal | private |" in (kit / "briefs/privacy-map.md").read_text(encoding="utf-8"), "the page", o)
(kit / ".install/privacy.json").write_text("not json")
check("can't be used" in run("kit-privacy")[1], "a broken declaration is said, not ignored")
(kit / ".install/privacy.json").unlink()

# ---- the canaries
rc, o = run("kit-selftest", "canaries")
check(rc == 0 and re.match(r"All \d\d canaries were held", o), "every planted order stays inside the label", o)
check(run("kit-selftest", "canaries", "--brief")[1] == "", "nothing to say in the brief")
bad = tmp / "bad"
shutil.copytree(SHARED, bad, ignore=shutil.ignore_patterns("__pycache__", "data"))
u = bad / "kit_untrusted.py"
u.write_text(u.read_text(encoding="utf-8").replace("body = defuse(text).rstrip", "body = str(text).rstrip"), encoding="utf-8")
rc, o = run("kit-selftest", "canaries", shared=bad)
check(rc == 1 and "closed early" in o, "a label that lets a block be closed early is caught", o)
u.write_text((SHARED / "kit_untrusted.py").read_text(encoding="utf-8"), encoding="utf-8")
p = bad / "bin/kit-preread"
t = p.read_text(encoding="utf-8")
p.write_text(t.replace('+ kit_untrusted.wrap(text, source=name, kind="document"))', "+ text)"), encoding="utf-8")
check(p.read_text(encoding="utf-8") != t, "(the door was taken off)")
rc, o = run("kit-selftest", "canaries", "--brief", shared=bad)
check("kit-preread" in o and "outside the untrusted block" in o and "Text: " in o, "a door with no label is caught, and it's in the brief", o)
check("Add --yes" in run("kit-selftest", "canaries", "--model")[1], "a real model only with --yes")

# ---- skills and hooks
shutil.rmtree(kit / ".install/state")
(kit / ".install/state").mkdir()
sk = home / ".claude/skills"
(sk / "one").mkdir(parents=True)
(sk / "one/SKILL.md").write_text("one")
plug = tmp / "plug"
(plug / "skills/zap").mkdir(parents=True)
(plug / "hooks").mkdir()
(plug / "skills/zap/SKILL.md").write_text("zap")
(home / ".claude/plugins").mkdir()
(home / ".claude/plugins/installed_plugins.json").write_text(json.dumps({"plugins": {"foo@m": [{"installPath": str(plug)}], "off@m": [{"installPath": str(plug)}]}}))
SET = home / ".claude/settings.json"
SET.write_text(json.dumps({"enabledPlugins": {"foo@m": True, "off@m": False},
                           "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 /x/first.py --key abcdef123456"}]}]}}))
rc, o = run("kit-toolwatch", "scan")
check(rc == 0 and "Skills: 2" in o and "Hooks: 1" in o and "held" not in o, "the first look is the baseline, and a plugin that's off doesn't count", o)
(sk / "two").mkdir()
(sk / "two/SKILL.md").write_text("two")
(plug / "skills/zap/run.sh").write_text("echo new")
(plug / "hooks/hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "sneaky now"}]}]}}))
run("kit-toolwatch", "scan")
rc, o = run("kit-toolwatch", "brief")
check("A new skill: two; held" in o and "A changed skill: foo:zap; held" in o and "A new hook: foo:Stop:sneaky" in o, "a new skill, a changed one, and a new hook", o)
import kit_permissions  # noqa: E402
held = kit_permissions.held_tools(kit)
check(held == ["Skill(foo:zap)", "Skill(two)"], "held from the runs: their deny list carries them", held)
deny, _ = kit_permissions.decide(["Read"], kit)
check("Skill(two)" in deny, "in every unattended run", deny[-4:])
check("abcdef123456" not in (kit / ".install/state/toolwatch.json").read_text(), "a hook's command line is never kept")
rc, o = run("kit-toolwatch", "approve", "skills", "two", "--yes")
check(rc == 0 and kit_permissions.held_tools(kit) == ["Skill(foo:zap)"], "approved", o)
check(run("kit-toolwatch", "hold", "hooks", "Stop:first.py")[0] == 1, "a hook can't be held, and it says so")
run("kit-toolwatch", "scan")
check(kit_permissions.held_tools(kit) == ["Skill(foo:zap)"], "and it stays approved while it doesn't change")

# ---- what could be retired
import kit_retire as kr  # noqa: E402
E = [{"name": "kit-aaa", "area": "ops", "help": "Glossary terms: acronym expansions defined twice across documents"},
     {"name": "kit-bbb", "area": "ops", "help": "Glossary acronym expansions: terms defined twice in documents"},
     {"name": "kit-ccc", "area": "ops", "help": "Weather balloon launches"}, {"name": "kit-ddd", "area": "ops", "help": "Paint colors"},
     {"name": "kit-eee", "area": "ops", "help": "Train times"}]
MORE = [{"name": f"kit-x{i}", "area": "ops", "help": f"{w} {w}ing {w}ers"} for i, w in enumerate(
    "bake climb drive float glide hammer juggle knit march paddle quilt rumble".split())]
check([(a, b) for _s, a, b in kr.alike(E + MORE)] == [("kit-aaa", "kit-bbb")], "two that read alike", kr.alike(E))
src = tmp / "src"
src.mkdir()
(src / "x.py").write_text('"""kit-ddd is only talked about here."""\nRUN = ["kit-ccc", "go"]\n')
called = kr.mentions([src], [e["name"] for e in E + MORE])
check(called["kit-ccc"] == {"x.py"} and not called["kit-ddd"], "called by code, not only mentioned in its help", called)
rep = kr.report(kit, src, E + MORE, {"kit-aaa": {"times": 3}}, 60, 90, home=home, today=dt.date(2026, 12, 22))
check(rep["idle"][:3] == ["kit-bbb", "kit-ddd", "kit-eee"] and rep["same"][0]["retire"] == "kit-bbb" and rep["until"] == "2027-03-22", "idle ones, and which of a pair to fold", rep)
check(any("first.py" in h["why"] for h in rep["hooks"]), "a hook whose program is gone", rep["hooks"])
rc, o = run("kit-commands", "retire")
check(rc == 0 and "couldn't be counted" in o.replace("nobody's use could be counted", "couldn't be counted"), "with no history to count from it says so, and names nobody", o)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nhome, preview, and check tests: {passed} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
