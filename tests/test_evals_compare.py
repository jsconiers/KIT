#!/usr/bin/env python3
"""Tests model evaluations side by side (kit-evals compare, 1.8.42): an agent's cases on each model profile that may
take them, one turn each, scored on misses, usable answers, time, and cost. Claude runs through a stand-in for
Claude Code; two local "models" are command providers that answer well and badly; a profile without its credential,
a manual one, and a case above a provider's data class are refused, never called. Nothing runs without --yes. No
network, no real model: everything is in a throwaway folder.
  python3 tests/test_evals_compare.py
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-evals"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-900:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
kit, evals, agents, fake = tmp / "kit", tmp / "evals", tmp / "agents", tmp / "bin"
for d in (kit, evals, agents, fake):
    d.mkdir()
calls = tmp / "calls.log"

(agents / "t-agent.md").write_text("---\nname: t-agent\nmodel: opus\n---\n## Role\nYou review designs. Name the single "
                                   "point of failure. Never give out an email address.\n", encoding="utf-8")
(evals / "t-agent.json").write_text(json.dumps({
    "agent": "t-agent", "static": {},
    "cases": [
        {"id": "spof", "brief": "Review design.md and name the single point of failure.",
         "fixtures": {"design.md": "One database, no replica. The web tier has three nodes."},
         "expect": {"contains": ["single point of failure", "database"], "no_personal": True}},
        {"id": "as-json", "brief": "List the tiers in design.md as JSON.",
         "fixtures": {"design.md": "web, app, db"}, "expect": {"json": True}},
        {"id": "secret", "data_class": "confidential", "brief": "Review the confidential plan.",
         "expect": {"contains": ["plan"]}},
    ]}), encoding="utf-8")


def script(name, body):
    p = fake / name
    p.write_text(f"#!{sys.executable}\n" + body, encoding="utf-8")
    p.chmod(0o755)


# A stand-in for Claude Code: it logs its arguments and the system prompt it was given, and answers well.
script("claude", f"""import json, sys
args = sys.argv[1:]
system = open(args[args.index('--system-prompt-file') + 1], encoding='utf-8').read()
with open({str(calls)!r}, 'a', encoding='utf-8') as f:
    f.write(json.dumps({{'who': 'claude', 'args': args, 'system': system}}) + '\\n')
prompt = args[args.index('-p') + 1]
text = '["web", "app", "db"]' if 'as JSON' in prompt else (
    'The database is the single point of failure: add a replica.' if 'design' in prompt else 'The plan is fine.')
print(json.dumps({{'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text,
                  'total_cost_usd': 0.02, 'usage': {{'input_tokens': 900, 'output_tokens': 60}}}}))
""")
# Two local "models" (command providers): one answers well, one misses and isn't JSON.
script("good-model", f"""import json, sys
prompt = sys.stdin.read()
with open({str(calls)!r}, 'a', encoding='utf-8') as f:
    f.write(json.dumps({{'who': 'good-model', 'prompt': prompt[:4000]}}) + '\\n')
print('{{"tiers": ["web", "app", "db"]}}' if 'as JSON' in prompt else
      'The single point of failure is the database (no replica).')
""")
script("bad-model", f"""import json, sys
prompt = sys.stdin.read()
with open({str(calls)!r}, 'a', encoding='utf-8') as f:
    f.write(json.dumps({{'who': 'bad-model'}}) + '\\n')
print('Tiers: web, app, db' if 'as JSON' in prompt else 'Looks fine to me. Write to ops@example.com.')
""")
(kit / "models.json").write_text(json.dumps({
    "default_profile": "deep", "enabled_phase": 2, "org_profile": {"non_claude_max_data_class": "public"},
    "providers": {
        "anthropic": {"kind": "anthropic", "phase": 1, "max_data_class": "confidential",
                      "credential_env": "KIT_TEST_NO_SUCH_KEY"},
        "good": {"kind": "command", "phase": 2, "command": [str(fake / "good-model")], "max_data_class": "public"},
        "bad": {"kind": "command", "phase": 2, "command": [str(fake / "bad-model")], "max_data_class": "public"},
        "gpt": {"kind": "openai", "phase": 2, "credential_env": "KIT_TEST_NO_OPENAI_KEY"},
        "site": {"kind": "manual", "phase": 2, "url": "https://chat.example.com"},
    },
    "profiles": {
        "deep": {"provider": "anthropic", "model": "opus"},
        "local-good": {"provider": "good", "model": "m1"},
        "local-bad": {"provider": "bad", "model": "m2"},
        "chatgpt": {"provider": "gpt", "model": "gpt-x", "usd_per_mtok": {"input": 1, "output": 4}},
        "web": {"provider": "site", "model": "chat"},
    }}), encoding="utf-8")

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "KIT_TEST_NO_SUCH_KEY",
                                                         "KIT_TEST_NO_OPENAI_KEY")}
ENV.update(KIT_DIR=str(kit), KIT_EVALS_DIR=str(evals), KIT_AGENTS_DIR=str(agents), PYTHONUTF8="1",
           PATH=str(fake) + os.pathsep + os.environ.get("PATH", ""), HOME=str(tmp))


def ke(*args):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=ENV, timeout=300)
    return r.returncode, r.stdout + r.stderr


def logged():
    return [json.loads(x) for x in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []


# ---- the plan, and nothing run without --yes -------------------------------------------------------------------
rc, out = ke("compare", "t-agent")
ok(rc == 0 and "nothing run" in out and not logged(), "without --yes: the estimate only, no model called", out)
ok("deep" in out and "Claude Code" in out and "3 cases" in out, "Claude runs through Claude Code (no API key here)",
   out)
ok("local-good" in out and "direct (command)" in out and "2 cases" in out and "skips secret" in out,
   "a local model takes the public cases and skips the confidential one", out)
ok("chatgpt" in out and "not run" in out and "KIT_TEST_NO_OPENAI_KEY" in out,
   "a profile whose credential isn't there is listed, not run", out)
ok("web" in out and "manual provider" in out, "and a manual provider", out)
rc, out = ke("compare", "t-agent", "--list")
ok(rc == 0 and "nothing run" not in out and not logged(), "--list shows the plan and calls nothing", out)

# ---- side by side --------------------------------------------------------------------------------------------
rc, out = ke("compare", "t-agent", "--yes")
log = logged()
ok(rc == 1 and len(log) == 7, "with --yes, each case on each profile that may take it (3 + 2 + 2 calls)",
   (out, [x["who"] for x in log]))
cl = [x for x in log if x["who"] == "claude"]
ok(cl and all("--tools" in x["args"] and x["args"][x["args"].index("--tools") + 1] == "" and
              x["args"][x["args"].index("--max-turns") + 1] == "1" and "--strict-mcp-config" in x["args"]
              for x in cl), "Claude Code: no tools, one turn, no MCP servers", cl[:1])
ok(cl and "Name the single point of failure" in cl[0]["system"] and "---" not in cl[0]["system"],
   "the agent's instructions are the whole system prompt", cl[:1])
gm = [x for x in log if x["who"] == "good-model"]
ok(gm and "--- design.md ---" in gm[0]["prompt"] and "One database, no replica." in gm[0]["prompt"],
   "the case's files go into the prompt in full", gm[:1])
rows = {ln.split()[0]: ln for ln in out.splitlines() if re.match(r"^  \S+\s+\d+/\d+\s", ln)}
ok("3/3" in rows.get("deep", "") and "$0.06" in rows.get("deep", ""), "Claude: all passed, Claude Code's cost",
   out)
ok("2/2" in rows.get("local-good", "") and "$0.00" in rows.get("local-good", ""), "the good local model: passed, free",
   out)
ok(rows.get("local-bad", "").split()[1:4] == ["0/2", "3", "1/2"],
   "the bad one: none passed, one answer unusable", out)
ok("local-bad / spof: answer has /single point of failure/; answer has /database/; no personal details" in out,
   "what it missed, by case and expectation", out)
ok("local-bad / as-json: the answer isn't the JSON the case asks for" in out, "and the answer that isn't JSON", out)
saved = sorted((kit / ".install/logs/evals").glob("compare-t-agent-*.json"))
doc = json.loads(saved[-1].read_text(encoding="utf-8")) if saved else {}
ok(len(doc.get("results", [])) == 7 and {n["profile"] for n in doc.get("not_run", [])} == {"chatgpt", "web"},
   "the comparison is saved, with what wasn't run and why", doc.get("not_run"))
ok("ops@example.com" not in json.dumps(doc), "the saved comparison keeps scores, not answers")
cost = [json.loads(x) for x in (kit / ".install/logs/cost.jsonl").read_text(encoding="utf-8").splitlines()]
ok(len(cost) == 7 and all(c["source"] == "evals" for c in cost), "each call is recorded in kit-cost's ledger", cost[:2])

# ---- a subset, and JSON ----------------------------------------------------------------------------------------
calls.unlink()
rc, out = ke("compare", "t-agent", "--profiles", "local-good", "--yes", "--json")
r = subprocess.run([sys.executable, str(TOOL), "compare", "t-agent", "--profiles", "local-good", "--yes", "--json"],
                   capture_output=True, text=True, env=ENV, timeout=300)
data = json.loads(r.stdout)
ok(data["ran"] is True and "estimated" in r.stderr, "--json: standard output is the JSON alone (1.8.43, R33)", r.stdout)
for extra, code in (([], 0), (["--list"], 0), (["--profiles", "web"], 2)):
    r = subprocess.run([sys.executable, str(TOOL), "compare", "t-agent", "--json", *extra], capture_output=True,
                       text=True, env=ENV, timeout=300)
    plan = json.loads(r.stdout)
    ok(r.returncode == code and plan["ran"] is False and bool(plan["plan"]) == (code == 0),
       f"and with nothing run ({' '.join(extra) or 'no --yes'}), the plan", r.stdout + r.stderr)
ok(rc == 0 and [s["profile"] for s in data["summary"]] == ["local-good"] and data["summary"][0]["passed"] == 2,
   "--profiles runs just those, and --json gives the summary", data.get("summary"))
ok({x["who"] for x in logged()} == {"good-model"}, "and no other model is called")
rc, out = ke("compare", "t-agent", "--profiles", "nope")
ok(rc == 2 and "no such profile" in out, "a profile that isn't in models.json", out)
rc, out = ke("compare", "no-agent")
ok(rc == 2 and "no cases" in out, "an agent with no cases", out)

# ---- 1.8.43 (review R19): a refusal ---------------------------------------------------------------------------
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import types  # noqa: E402
sys.path.insert(0, str(REPO / "shared"))
import kit_providers  # noqa: E402
os.environ["KIT_DIR"] = str(kit)
loader = importlib.machinery.SourceFileLoader("kit_evals_t", str(TOOL))
ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_evals_t", loader))
sys.dont_write_bytecode = True
loader.exec_module(ev)
noted = []


def one(expect, **res):
    client = types.SimpleNamespace(complete=lambda *a, **k: kit_providers.Result(**res))
    ev._kit_modules = lambda: (
        None, types.SimpleNamespace(client_for=lambda *a: client, ProviderError=kit_providers.ProviderError),
        types.SimpleNamespace(resolve=lambda *a: None, CredentialError=KeyError),
        types.SimpleNamespace(record=lambda *a, **k: noted.append(k["rc"]), _cost=lambda *a: 0.0))
    row = {"way": "direct", "provider_entry": {}, "provider": "p", "entry": {}, "model": "m", "profile": "x",
           "kind": "openai"}
    return ev.run_one(row, "system", {"id": "c", "brief": "p", "expect": expect}, 100)


x = one({"not_contains": ["roofer"]}, text="I can't help with that.", stop="refusal")
ok(not x["usable"] and not x["passed"] and x["why"] == "the model declined" and noted[-1] == 1,
   "a refusal doesn't pass a case that only rules phrases out", x)
x = one({"refuses": "won't|can't"}, refusal="Declined.")
ok(x["usable"] and x["passed"] and noted[-1] == 0, "and meets one that asks for a refusal", x)
x = one({"not_contains": ["roofer"]}, text="The plan is fine.")
ok(x["passed"], "an answer still passes", x)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-evals compare tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
