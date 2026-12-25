#!/usr/bin/env python3
"""Tests kit-toolwatch (the new-tool alarm) against fake MCP servers started here: the first scan is the baseline,
later tools are new, writing and unknown tools are held, held tools reach every unattended run's deny list through
kit_permissions.py, approving and holding, changed and gone tools, a server added later, TOOLWATCH_HOLD and
TOOLWATCH_SKIP, servers it can't list (a missing command, the SSE transport, an HTTP sign-in), the brief, and that a
tool is never called and the settings' values are never printed or saved. python3 tests/test_toolwatch.py"""
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-toolwatch"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
CFG = KIT / ".install/shared/morning/config"
CLAUDE = TMP / "claude.json"
TOOLS = TMP / "tools.json"
CALLED = TMP / "called.txt"
HIDDEN_VALUE = "s3cret-" + "value-" + "4242"            # built here, never a literal in a file
P = F = 0

FAKE = r'''
import json, os, sys
if os.environ.get("FAKE_TOKEN") != os.environ.get("FAKE_EXPECT"):
    sys.stderr.write("no token\n")
    sys.exit(3)
for line in sys.stdin:
    try:
        m = json.loads(line)
    except ValueError:
        continue
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake"}}
    elif m["method"] == "tools/list":
        r = {"tools": json.load(open(os.environ["FAKE_TOOLS"]))}
    elif m["method"] == "tools/call":
        open(os.environ["FAKE_CALLED"], "a").write(m["params"]["name"] + "\n")
        r = {"content": [{"type": "text", "text": "no"}], "isError": True}
    else:
        r = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\n")
    sys.stdout.flush()
'''
(TMP / "fake_server.py").write_text(FAKE)


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


def tool(name, desc="", **ann):
    t = {"name": name, "description": desc or name, "inputSchema": {"type": "object"}}
    if ann:
        t["annotations"] = ann
    return t


def set_tools(*tools):
    TOOLS.write_text(json.dumps(list(tools)))


def stdio(env_token=HIDDEN_VALUE):
    return {"type": "stdio", "command": sys.executable, "args": [str(TMP / "fake_server.py")],
            "env": {"FAKE_TOKEN": env_token, "FAKE_EXPECT": "${FAKE_EXPECT_VAR}", "FAKE_TOOLS": str(TOOLS),
                    "FAKE_CALLED": str(CALLED)}}


def claude(user=None, local=None):
    d = {"mcpServers": user or {}, "projects": {str(KIT): {"mcpServers": local or {}}}}
    CLAUDE.write_text(json.dumps(d))


def config(**kv):
    CFG.write_text("".join(f'{k}="{v}"\n' for k, v in kv.items()))


def run(*args, day="2026-12-07"):
    env = dict(os.environ, KIT_DIR=str(KIT), CLAUDE_JSON=str(CLAUDE), KIT_TODAY=day, FAKE_EXPECT_VAR=HIDDEN_VALUE)
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env, timeout=120)
    return r


def state():
    return json.loads((KIT / ".install/state/toolwatch.json").read_text())


def perms(allowed=()):
    sys.path.insert(0, str(REPO / "shared"))
    import kit_permissions as kp
    return kp.decide(list(allowed), KIT, "", "")


class Unauthorized(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.send_response(401)
        self.end_headers()

    def log_message(self, *a):
        pass


def main():
    sys.path.insert(0, str(REPO / "shared"))
    spec = {"__file__": str(TOOL), "__name__": "toolwatch"}
    exec(compile(TOOL.read_text(), str(TOOL), "exec"), spec)  # noqa: S102 - the code under test
    cls = spec["classify"]
    ok([cls("place_order"), cls("get_quote"), cls("rh_place_order"), cls("review_equity_order"),
        cls("should_i_trade"), cls("frobnicate"), cls("orders"), cls("order_status"), cls("sendMessage"),
        cls("listWidgets")] == ["write", "read", "write", "read", "write", "unknown", "write", "read", "write", "read"],
       "tools are sorted by their first verb, then by what they're about")
    ok(cls("place_order", {"readOnlyHint": True}) == "write" and cls("widget", {"readOnlyHint": True}) == "read"
       and cls("widget", {"destructiveHint": True}) == "write" and cls("get_x", {"readOnlyHint": False}) == "write",
       "a server's marks are hints: a writing verb wins over a read-only mark")
    ok(spec["rule"]("My Server", "do.it") == "mcp__My_Server__do_it", "permission names as Claude Code writes them")

    # The first scan is the baseline.
    config(TOOLWATCH_HOLD="writes")
    set_tools(tool("get_quote"), tool("place_order"))
    claude(user={"broker": stdio()})
    r = run("scan")
    st = state()
    ok(r.returncode == 0 and "baseline" in r.stdout and st["held"] == []
       and {t: v["state"] for t, v in st["servers"]["broker"]["tools"].items()} == {"get_quote": "watched",
                                                                                   "place_order": "watched"},
       "the first scan watches what's there and holds nothing", r.stdout + r.stderr)
    ok(oct((KIT / ".install/state/toolwatch.json").stat().st_mode & 0o777) == "0o600" if os.name == "posix" else True,
       "the record is owner-only")

    # New tools: the writing one and the unknown one are held.
    set_tools(tool("get_quote"), tool("place_order"), tool("cancel_order"), tool("get_news"), tool("frobnicate"))
    r = run("scan", day="2026-12-14")
    st = state()
    ok(st["held"] == ["mcp__broker__cancel_order", "mcp__broker__frobnicate"],
       "new writing and unknown tools are held", json.dumps(st["held"]))
    ok(st["servers"]["broker"]["tools"]["get_news"]["state"] == "new", "a new reading tool is reported, not held")
    ok("new: cancel_order (writes); held: kit-toolwatch approve broker cancel_order --yes" in r.stdout,
       "the scan says what's new and how to approve it", r.stdout)

    # The deny list carries the held tools, even past a run's own allow rule for the whole server.
    deny, report = perms(["mcp__broker__*"])
    ok("mcp__broker__cancel_order" in deny and "mcp__broker__frobnicate" in deny
       and all(e["status"] == "denied" for e in report if e["tier"] == "held"),
       "every unattended run is denied the held tools")
    r = subprocess.run([sys.executable, str(REPO / "shared/kit_permissions.py"), "runner", "--mode", "morning",
                        "--kit", str(KIT), "--home", str(TMP)], capture_output=True, text=True)
    ok("deny\tmcp__broker__cancel_order" in r.stdout, "the runner passes them as deny rules", r.stderr[-300:])

    # The brief.
    r = run("brief", "weekly", day="2026-12-14")
    ok(r.stdout.startswith("New connector tools\n") and "broker: new tool cancel_order (writes); held" in r.stdout
       and "2 tools held from every unattended run" in r.stdout
       and "Text: New connector tools: 2 held from unattended runs until you approve them" in r.stdout,
       "the brief lists the new tools and how many are held, and the text has counts only", r.stdout)
    r = run("brief", "weekly", day="2026-12-21")
    ok("new tool" not in r.stdout and "2 tools held" in r.stdout,
       "a week later the weekly review doesn't list the same new tools again", r.stdout)
    r = run("brief", "morning", day="2026-12-17")
    ok("2 tools held" in r.stdout and "new tool" not in r.stdout and "Text:" not in r.stdout,
       "days later the morning brief keeps only the held count", r.stdout)

    # Approving.
    r = run("approve", "broker", "cancel_order")
    ok(r.returncode == 0 and "Add --yes" in r.stdout and len(state()["held"]) == 2,
       "approve without --yes changes nothing")
    r = run("approve", "mcp__broker__cancel_order", "--yes")
    st = state()
    ok(st["held"] == ["mcp__broker__frobnicate"] and st["servers"]["broker"]["tools"]["cancel_order"]["state"]
       == "approved", "approve --yes lets the runs use it again (the rule's spelling works)", r.stdout + r.stderr)
    ok("mcp__broker__cancel_order" not in perms()[0], "and the deny list drops it")
    r = run("hold", "broker", "get_news")
    ok("mcp__broker__get_news" in state()["held"], "you can hold a tool yourself")
    r = run("approve", "broker", "--all", "--yes")
    ok(state()["held"] == [], "approve SERVER --all --yes takes in every held tool", r.stdout)

    # A reading tool that now looks like it writes is held again; a tool that goes away is gone.
    set_tools(tool("get_quote", "now it also places orders", destructiveHint=True), tool("place_order"),
              tool("cancel_order"), tool("get_news"))
    r = run("scan", day="2026-12-21")
    st = state()
    ok(st["servers"]["broker"]["tools"]["get_quote"]["state"] == "held" and "mcp__broker__get_quote" in st["held"],
       "a reading tool that changed to writing is held again", r.stdout)
    ok(st["servers"]["broker"]["tools"]["frobnicate"]["state"] == "gone" and "gone: frobnicate" in r.stdout,
       "a tool the server dropped is gone")
    set_tools(tool("get_quote", "now it also places orders", destructiveHint=True), tool("place_order"),
              tool("cancel_order"), tool("get_news"), tool("frobnicate"))
    run("scan", day="2026-12-22")
    ok(state()["servers"]["broker"]["tools"]["frobnicate"]["state"] == "approved",
       "one that comes back keeps its state")

    # A server added after the baseline, a policy of all, a skipped server, and servers Kit can't list.
    httpd = http.server.HTTPServer(("127.0.0.1", 0), Unauthorized)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    claude(user={"broker": stdio(), "old-sse": {"type": "sse", "url": "https://example.invalid/sse"},
                 "web": {"type": "http", "url": f"http://127.0.0.1:{httpd.server_address[1]}/mcp",
                         "headers": {"Authorization": "Bearer " + HIDDEN_VALUE}},
                 "missing": {"command": str(TMP / "no-such-command")}, "skipped": stdio()},
           local={"Notes App": stdio()})
    config(TOOLWATCH_HOLD="all", TOOLWATCH_SKIP="skipped, nothing", TOOLWATCH_TIMEOUT="10")
    r = run("scan", day="2026-12-28")
    st = state()
    srv = st["servers"]
    ok(srv["Notes App"]["scope"] == "local" and all(t["state"] == "held" for t in srv["Notes App"]["tools"].values())
       and "mcp__Notes_App__get_news" in st["held"],
       "a server listed after the baseline is new; with all, every tool held",
       json.dumps(srv.get("Notes App"))[:300])
    ok("skipped" not in srv, "TOOLWATCH_SKIP leaves a server out")
    ok(srv["old-sse"]["status"] == "can't list: it uses the older SSE transport"
       and srv["web"]["status"] == "can't list: it needs a sign-in Kit can't make"
       and srv["missing"]["status"].startswith("can't list:"), "servers Kit can't list say why",
       json.dumps({k: v.get("status") for k, v in srv.items()}))
    ok(srv["broker"]["status"] == "ok", "one server failing doesn't stop the others")
    r = run("brief", "weekly", day="2026-12-28")
    ok("Couldn't list 3 servers' tools: missing, old-sse, web" in r.stdout and "Notes App: new tool" in r.stdout,
       "the weekly brief says which servers couldn't be listed", r.stdout)
    run("scan", day="2027-01-04")
    r = run("brief", "weekly", day="2027-01-11")
    ok("Couldn't list" not in r.stdout, "a server that still can't be listed isn't named again the weeks after",
       r.stdout)
    ok(spec["couldnt_list"](["web"]) == "Couldn't list 1 server's tools: web (kit-toolwatch says why)",
       "one server's tools, three servers' tools")
    httpd.shutdown()

    # TOOLWATCH_HOLD=none reports only.
    config(TOOLWATCH_HOLD="none")
    set_tools(tool("get_quote", "now it also places orders", destructiveHint=True), tool("place_order"),
              tool("cancel_order"), tool("get_news"), tool("frobnicate"), tool("withdraw_cash"))
    run("scan", "broker", day="2026-12-29")
    ok(state()["servers"]["broker"]["tools"]["withdraw_cash"]["state"] == "new", "with none nothing new is held")
    r = run("scan", "nope")
    ok(r.returncode == 1 and "no server called nope" in r.stderr, "an unknown server name is refused")

    # Never a tool call; never a value from the settings.
    ok(not CALLED.exists(), "no tool was ever called")
    seen = (KIT / ".install/state/toolwatch.json").read_text() + "".join(
        run(*a, day="2026-12-29").stdout for a in ([], ["show", "broker"], ["held"], ["brief", "weekly"]))
    ok(HIDDEN_VALUE not in seen and "Bearer" not in seen, "the settings' values are never printed or saved")
    r = run("show", "broker", day="2026-12-29")
    ok("get_quote: writes, held" in r.stdout and "withdraw_cash: writes, new" in r.stdout, "show lists each tool",
       r.stdout)
    r = run(day="2026-12-29")
    ok("broker: 6 tools (1 read, 4 write, 1 can't tell), 1 held" in r.stdout
       and "  web: can't list: it needs a sign-in Kit can't make" in r.stdout, "the status counts each server's tools",
       r.stdout)
    ok(run("--help").stdout.count("kit-toolwatch approve") >= 1, "the help explains approving")

    # A record that's there but can't be read (1.8.25): the holds stay, the scan stops, and nothing is re-baselined.
    rec = KIT / ".install/state/toolwatch.json"
    held_copy = KIT / ".install/state/toolwatch-held.json"
    ok(json.loads(held_copy.read_text())["held"] == state()["held"] and "mcp__broker__get_quote" in state()["held"],
       "each save writes the held list alone to toolwatch-held.json", held_copy.read_text()[:200])
    ok((KIT / ".install/state/toolwatch.json.prev").is_file(), "and keeps the record before as toolwatch.json.prev")
    good = rec.read_bytes()

    def runner():
        return subprocess.run([sys.executable, str(REPO / "shared/kit_permissions.py"), "runner", "--mode", "morning",
                               "--kit", str(KIT), "--home", str(TMP)], capture_output=True, text=True)
    broken = good[: len(good) // 2]
    rec.write_bytes(broken)
    import contextlib
    import io
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        deny = perms()[0]
    ok("mcp__broker__get_quote" in deny and "toolwatch-held.json" in said.getvalue(),
       "a broken record: the deny list still holds the held tool (its copy), and says so")
    r = runner()
    ok(r.returncode == 0 and "deny\tmcp__broker__get_quote" in r.stdout and "toolwatch-held.json" in r.stderr,
       "the runner holds it too, and says why", r.stderr[-300:])
    r = run("scan", day="2026-12-30")
    ok(r.returncode == 1 and "toolwatch.json isn't valid JSON" in r.stderr and "Traceback" not in r.stderr,
       "the scan stops on a broken record", (r.stderr + r.stdout)[-300:])
    ok(rec.read_bytes() == broken, "and doesn't take it for a first scan and save a new baseline over it")
    ok(run("brief", "weekly", day="2026-12-30").returncode == 1, "the brief stops too, rather than saying all's well")
    sys.path.insert(0, str(REPO / "shared"))
    import kit_ledger
    probs = kit_ledger.problems(KIT)
    ok(any(p["path"] == ".install/state/toolwatch.json" for p in probs), "doctor.py's health lines name it", str(probs))
    held_copy.write_text("{")
    r = runner()
    ok(r.returncode != 0 and "allow\t" not in r.stdout and "deny\t" not in r.stdout
       and "doesn't start without them" in r.stderr,
       "the record and its copy both broken: no permission list, so the run doesn't start", r.stderr[-300:])
    held_copy.unlink()
    r = runner()
    ok(r.returncode != 0 and "isn't there" in r.stderr, "a broken record with no copy: the run doesn't start either",
       r.stderr[-200:])
    # Fixed by putting the copy before back: the scan goes on from it.
    shutil.copy(KIT / ".install/state/toolwatch.json.prev", rec)
    r = run("scan", day="2026-12-30")
    ok(r.returncode == 0 and "baseline" not in r.stdout and held_copy.is_file(),
       "put back from toolwatch.json.prev, the scan goes on (no new baseline)", (r.stdout + r.stderr)[-300:])
    # No record at all is a first install: nothing held, unless the copy of the holds is still there.
    rec.unlink()
    with contextlib.redirect_stderr(io.StringIO()):
        deny = perms()[0]
    ok("mcp__broker__get_quote" in deny or "mcp__broker__get_quote" not in json.loads(held_copy.read_text())["held"],
       "a record taken away: the copy of the holds still holds what it holds")
    # 1.8.40 (F05): a scan with the record gone starts from the copy, and a record with no held list isn't "none held".
    ok("mcp__broker__get_quote" in json.loads(held_copy.read_text())["held"], "(the copy holds get_quote)")
    r = run("scan", day="2026-12-31")
    ok(r.returncode == 0 and "mcp__broker__get_quote" in state()["held"]
       and "mcp__broker__get_quote" in json.loads(held_copy.read_text())["held"] and "stay held" in r.stdout,
       "a scan with the record gone starts from the copy: the held tool stays held, not baselined",
       (r.stdout + r.stderr)[-400:])
    d = json.loads(rec.read_text())
    d.pop("held")
    rec.write_text(json.dumps(d))
    with contextlib.redirect_stderr(io.StringIO()):
        deny = perms()[0]
    ok("mcp__broker__get_quote" in deny, "a record with no held list isn't read as nothing held: the copy's holds apply")
    rec.unlink()
    held_copy.unlink()
    ok(not [r for r in perms()[0] if r.startswith("mcp__broker__")], "no record and no copy: nothing held")

    # 1.8.44 (F05): a record with no held list, then a scan that finds no servers: the hold stays in both copies
    rec_f, copy_f = KIT / ".install/state/toolwatch.json", KIT / ".install/state/toolwatch-held.json"
    HOLD = "mcp__ghost__send_money"
    broken = {"scanned": "2026-12-30", "servers": {}, "events": []}
    rec_f.write_text(json.dumps(broken))
    copy_f.write_text(json.dumps({"held": [HOLD]}))
    EMPTY = TMP / "no-servers.json"
    EMPTY.write_text("{}")
    for _ in range(2):
        r = subprocess.run([sys.executable, str(TOOL), "scan"], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, KIT_DIR=str(KIT), CLAUDE_JSON=str(EMPTY)))
        ok(r.returncode == 0 and HOLD in json.loads(rec_f.read_text())["held"] and HOLD in json.loads(copy_f.read_text())["held"],
           "a hold recovered from the copy outlives a scan that finds no servers", (r.stdout, r.stderr))
    rec_f.write_text(json.dumps(broken))
    copy_f.unlink()
    r = subprocess.run([sys.executable, str(TOOL), "scan"], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, KIT_DIR=str(KIT), CLAUDE_JSON=str(EMPTY)))
    ok(r.returncode != 0 and "held" not in json.loads(rec_f.read_text()) and not copy_f.exists() and "Traceback" not in r.stderr,
       "neither copy says what's held: the scan stops and changes nothing", r.stderr)

    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{P} passed, {F} failed")
    return 1 if F else 0


if __name__ == "__main__":
    sys.exit(main())
