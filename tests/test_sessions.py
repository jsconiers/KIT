#!/usr/bin/env python3
"""Tests for kit-sessions, the session journal (1.8.15): the day's sessions from Claude Code's transcripts (another
day's lines left out), Kit's unattended runs counted and left out, files changed with edit counts, a file in one of
Kit's private folders (named, readable only by you, or kept out of git) counted and never named, Kit commands by
name only, approvals by the rule that caught them (Bash and Edit, Kit's folder moved by KIT_DIR), what you said no
to, what a rule refused (not counted as your no), phone approvals, decisions (journal entries made that day, ADRs
changed), --json, --write, and kit-wrap's Session journal section (WRAP_SESSIONS="off", nothing in the short texts).
Synthetic transcripts only.

  python3 tests/test_sessions.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = REPO / "shared/bin"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-sessions-"))
KIT = TMP / "kit"
CL = TMP / "claude"
for d in (KIT / ".install/shared/morning", KIT / "briefs", KIT / "desk", CL / "projects/-kit"):
    d.mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
(KIT / "desk/.gitignore").write_text("*\n")          # a private desk of the owner's own
(KIT / "vault").mkdir()
(KIT / ".gitignore").write_text("briefs/\n.install/logs/\nvault/\n*.tmp\n")   # another, kept out by Kit's .gitignore
(KIT / "QUEUE.md").write_text("# Queue\n\n## Alex\n\n## Done\n")
k = str(KIT)


def line(sid, ts, typ, content):
    return json.dumps({"sessionId": sid, "timestamp": ts, "type": typ, "cwd": k,
                       "message": {"role": typ, "content": content}})


def use(sid, ts, uid, name, inp, result="ok", error=False):
    r = {"type": "tool_result", "tool_use_id": uid, "content": result}
    if error:
        r["is_error"] = True
    return [line(sid, ts, "assistant", [{"type": "tool_use", "id": uid, "name": name, "input": inp}]),
            line(sid, ts, "user", [r])]


A = [line("A", "2026-12-10T09:05:00Z", "user", "Tidy the queue and draft the note to Sam")]
A += use("A", "2026-12-10T09:06:00Z", "t1", "Edit", {"file_path": k + "/QUEUE.md"})
A += use("A", "2026-12-10T09:07:00Z", "t2", "Edit", {"file_path": k + "/QUEUE.md"})
A += use("A", "2026-12-10T09:08:00Z", "t3", "Write", {"file_path": k + "/care/sam.md"})
A += use("A", "2026-12-10T09:09:00Z", "t4", "Write", {"file_path": k + "/desk/plan.md"})
A += use("A", "2026-12-10T09:09:30Z", "t4b", "Write", {"file_path": k + "/vault/deed.md"})
A += use("A", "2026-12-10T09:09:40Z", "t4c", "Write", {"file_path": k + "/briefs/notes.md"})
A += use("A", "2026-12-10T09:10:00Z", "t5", "Bash", {"command": "python3 ~/Claude/Agents/kit/.install/shared/bin/"
                                                                "kit-queue list && kit-inplace check a.docx"})
A += use("A", "2026-12-10T09:11:00Z", "t6", "Bash", {"command": "kitmail draft --to sam@example.com --subject Hi "
                                                                "--body Hello"})
A += use("A", "2026-12-10T09:12:00Z", "t7", "Bash", {"command": "rm -rf /tmp/old"},
         "The user doesn't want to proceed with this tool use. The tool use was rejected", True)
A += use("A", "2026-12-10T09:13:00Z", "t8", "Bash", {"command": "curl https://example.com"},
         "Permission to use Bash with command curl https://example.com has been denied.", True)
A += use("A", "2026-12-10T09:14:00Z", "t9", "Write", {"file_path": "/lib/arch/decisions/ADR-0012-cache.md"})
A += use("A", "2026-12-10T09:15:00Z", "t10", "Edit", {"file_path": k + "/KIT.md"})
A += use("A", "2026-12-10T09:16:00Z", "t11", "Edit", {"file_path": k + "/STATUS.md"}, "String not found", True)
A += use("A", "2026-12-09T16:00:00Z", "t0", "Edit", {"file_path": k + "/YESTERDAY.md"})
B = [line("B", "2026-12-10T16:30:00Z", "user", [{"type": "text", "text": "Now the diagram"}])]
B += use("B", "2026-12-10T16:40:00Z", "b1", "Bash", {"command": "kit-queue add 'Diagram' && kit-queue list"})
R = [line("R", "2026-12-10T11:00:00Z", "user", "You are Kit, on your unattended weekday morning run. Read KIT.md.")]
R += use("R", "2026-12-10T11:01:00Z", "r1", "Write", {"file_path": k + "/briefs/2026-12-10.md"})
R += use("R", "2026-12-10T11:02:00Z", "r2", "Bash", {"command": "kit-queue hygiene --json"})
(CL / "projects/-kit/a.jsonl").write_text("\n".join(A) + "\n")
(CL / "projects/-kit/b.jsonl").write_text("\n".join(B) + "\n")
(CL / "projects/-kit/r.jsonl").write_text("\n".join(R) + "\n")
(CL / "settings.json").write_text(json.dumps({"permissions": {"ask": ["Bash(kitmail draft:*)", "Bash(rm *)",
                                                                     "Edit(~/Claude/Agents/kit/KIT.md)"],
                                                             "deny": ["Bash(curl *)"]}}))
(KIT / "briefs/phone-approvals.md").write_text("# Phone approvals\n\n- [ ] 10-Dec-2026 08:05 accepted (queue): "
                                               "approve 1,3\n- 10-Dec-2026 08:30 refused: code expired\n"
                                               "- [ ] 09-Dec-2026 08:05 accepted (queue): approve 2\n")
ENV = dict(os.environ, KIT_DIR=k, KIT_TODAY="2026-12-10", KIT_NOW="2026-12-10T17:30:00", CLAUDE_CONFIG_DIR=str(CL),
           TZ="UTC", PYTHONUTF8="1")
for key in ("WRAP_SESSIONS", "WRAP_CALENDAR_CMD", "CALENDAR_JSON_CMD"):
    ENV.pop(key, None)


def run(tool, *a, **extra):
    r = subprocess.run([sys.executable, str(BIN / tool), *map(str, a)], capture_output=True, text=True,
                       env=dict(ENV, **extra), timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


subprocess.run([sys.executable, str(BIN / "kit-decision-journal"), "add", "Cache the rates", "--chose", "Redis",
                "--work", "--write"], env=ENV, capture_output=True)
subprocess.run([sys.executable, str(BIN / "kit-decision-journal"), "add", "Rent near the office", "--chose",
                "Rent for a year", "--write"], env=ENV, capture_output=True)

rc, out, err = run("kit-sessions", "--json")
j = json.loads(out)
ok(rc == 0 and j["sessions"] == 2 and j["unattended_runs"] == 1 and j["from"] == "09:05" and j["to"] == "16:40",
   "two sessions of yours, the unattended run counted apart", j)
paths = {f["path"].replace("\\", "/"): f["edits"] for f in j["files"]}     # a temp folder may be under ~ (Windows)


def edits_of(name):
    return next((n for p, n in paths.items() if p.endswith("/" + name)), None)


ok(edits_of("QUEUE.md") == 2 and edits_of("KIT.md") == 1 and "/lib/arch/decisions/ADR-0012-cache.md" in paths,
   "files changed, with edit counts", paths)
ok(not any("YESTERDAY" in p or "STATUS" in p or "briefs/2026-12-10" in p for p in paths),
   "another day, a failed edit, and the unattended run's files are left out", paths)
ok(j["private_files"] == 3 and not any("care" in p or "desk" in p or "vault" in p for p in paths),
   "private folders (care, a desk that ignores itself, one Kit's .gitignore keeps out) are counted, not named", j)
ok(edits_of("notes.md") == 1, "briefs/, though kept out of history, isn't private", paths)
ok(j["commands"] == {"kit-queue": 3, "kit-inplace": 1}, "Kit commands by name and count", j["commands"])
ok(j["approved"] == {"Bash(kitmail draft:*)": 1, "Edit(~/Claude/Agents/kit/KIT.md)": 1},
   "approvals by the rule that caught them (Bash and Edit)", j["approved"])
ok(j["said_no"] == 1, "your no is counted; a rule's refusal isn't", j["said_no"])
ok(j["phone_approvals"] == 1, "phone approvals on the day", j)
ok([d["id"] for d in j["decisions"]] == ["D-001", "D-002"] and j["decisions"][0]["work"]
   and not j["decisions"][1]["work"], "decision journal entries made that day", j["decisions"])
ok(j["decisions_changed"] == ["/lib/arch/decisions/ADR-0012-cache.md"], "ADRs changed", j)
ok("sam@example.com" not in out and "Hello" not in out and "rm -rf" not in out,
   "never the commands themselves", out)

rc, out, _ = run("kit-sessions")
ok(out.startswith("# Session journal, Thu 10-Dec-2026") and "2 sessions, 09:05 to 16:40; 1 run without you left out"
   in out and "- 3 files in Kit's private folders (not named here)" in out and "- 2 ran after your yes" in out
   and "- 1 you said no to" in out and "- 1 accepted from your phone" in out
   and "- D-002 Rent near the office: chose Rent for a year (personal)" in out
   and "- D-001 Cache the rates: chose Redis [work]" in out, "the journal", out)
rc, out, _ = run("kit-sessions", "--date", "2026-12-08")
ok("No Claude Code sessions of yours on this day." in out, "a day without sessions", out)
rc, out, err = run("kit-sessions", "--date", "10/12/2026")
ok(rc == 2 and "YYYY-MM-DD" in err, "a bad date", err)
rc, out, _ = run("kit-sessions", "--write")
f = KIT / "briefs/sessions-2026-12-10.md"
ok(rc == 0 and f.exists() and "## Files changed (7)" in f.read_text(), "--write saves the journal", out)
if os.name != "nt":
    ok(f.stat().st_mode & 0o077 == 0, "readable only by you")

rc, out, _ = run("kit-wrap", "--no-calendar")
sec = out.split("## Session journal", 1)[1].split("_Information only", 1)[0] if "## Session journal" in out else ""
ok("- 2 Claude sessions, 09:05 to 16:40; 7 files changed; Kit commands: kit-queue (3), kit-inplace (1)" in sec
   and "- Approvals: 2 ran after your yes, 1 you said no to, 1 from your phone" in sec
   and "- Decided: D-001 Cache the rates [work]" in sec and "- Decided: D-002 Rent near the office (personal)" in sec
   and "- Details: briefs/sessions-2026-12-10.md" in sec, "kit-wrap's Session journal section", out)
f.unlink()
rc, out, _ = run("kit-wrap", "--no-calendar", "--write")
texts = "".join((KIT / "briefs" / n).read_text() for n in ("eod-text.txt", "eod-text-work.txt",
                                                            "eod-text-personal.txt"))
ok(f.exists() and "session" not in texts.lower() and "D-00" not in texts, "--write saves it too; never in the texts",
   texts)
rc, out, _ = run("kit-wrap", "--no-calendar", WRAP_SESSIONS="off")
ok("Session journal" not in out, "WRAP_SESSIONS=off leaves it out")

# ---- the transcripts Claude Code 2.1 writes: entrypoint, and its own record of each permission decision ----------
def line2(sid, ts, typ, content, entry, **extra):
    d = {"sessionId": sid, "timestamp": ts, "type": typ, "cwd": k, "entrypoint": entry, "userType": "external",
         "message": {"role": typ, "content": content}}
    d.update(extra)
    return json.dumps(d)


def use2(sid, ts, uid, name, inp, entry, decision, result="ok", error=False):
    r = {"type": "tool_result", "tool_use_id": uid, "content": result}
    if error:
        r["is_error"] = True
    return [line2(sid, ts, "assistant", [{"type": "tool_use", "id": uid, "name": name, "input": inp}], entry),
            line2(sid, ts, "user", [r], entry, permissionDecision=decision,
                  **({"toolDenialKind": "user-rejected"} if error else {}))]


RULE = {"decision": "accept", "source": "config", "reasonType": "rule", "ruleSource": "userSettings"}
SAVED = {"decision": "accept", "source": "user_permanent", "reasonType": "rule", "ruleSource": "userSettings"}
YES = {"decision": "accept", "source": "user_temporary"}
NO = {"decision": "reject", "source": "user_temporary"}
MISS = {"decision": "reject", "source": "config", "reasonCode": "bashMiss:no-rule-match"}
C = [line2("P", "2026-12-11T06:45:00Z", "user", "Reply with the single word OK", "sdk-cli")]   # the login check
C += [line2("Q", "2026-12-11T09:45:00Z", "user", "Review the draft and save notes", "sdk-cli")]  # a review run
C += use2("Q", "2026-12-11T09:46:00Z", "q1", "Write", {"file_path": k + "/notes.md"}, "sdk-cli", SAVED)
C += use2("Q", "2026-12-11T09:47:00Z", "q2", "Bash", {"command": "rm -rf /tmp/x"}, "sdk-cli", MISS,
          "Permission to use Bash has been denied.", True)
C += [line2("S", "2026-12-11T17:03:00Z", "user", "Tidy my queue", "cli")]                      # yours
C += use2("S", "2026-12-11T17:04:00Z", "s1", "Bash", {"command": "kit-queue list"}, "cli", RULE)
C += use2("S", "2026-12-11T17:05:00Z", "s2", "Bash", {"command": "kitmail draft --to a@example.com --subject X "
                                                                 "--body Y"}, "cli", YES, "opened")
C += use2("S", "2026-12-11T17:06:00Z", "s3", "Bash", {"command": "make release"}, "cli", YES)
C += use2("S", "2026-12-11T17:07:00Z", "s4", "Bash", {"command": "rm -rf /tmp/old"}, "cli", NO,
          "The user doesn't want to proceed with this tool use.", True)
C += use2("S", "2026-12-11T17:08:00Z", "s5", "Bash", {"command": "curl https://example.com"}, "cli", MISS,
          "Permission to use Bash has been denied.", True)
C += use2("S", "2026-12-11T17:09:00Z", "s6", "Edit", {"file_path": k + "/QUEUE.md"}, "cli", SAVED)
(CL / "projects/-kit/c.jsonl").write_text("\n".join(C) + "\n")
rc, out, _ = run("kit-sessions", "--json", "--date", "2026-12-11", KIT_TODAY="2026-12-11")
j2 = json.loads(out)
ok(j2["sessions"] == 1 and j2["unattended_runs"] == 2 and j2["from"] == "17:03",
   "runs Claude Code made without you (claude -p) aren't your sessions", j2)
ok(not any("notes.md" in f["path"] for f in j2["files"]) and any(f["path"].endswith("QUEUE.md") for f in j2["files"]),
   "and what they changed is left out", j2["files"])
ok(j2["approved"] == {"Bash(kitmail draft:*)": 1, "a prompt you answered": 1},
   "your yes at the prompt counts, by the rule when one caught it; a rule's or saved rule's accept doesn't", j2["approved"])
ok(j2["said_no"] == 1, "your no counts; a rule's refusal doesn't", j2)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-sessions tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
