#!/bin/bash
# Tests kit-oneonone (1:1 prep) with a fixture Kit in a throwaway folder.
#   bash tests/test_oneonone.sh
cd "$(dirname "$0")/.." || exit 1
exec python3 - "$PWD" <<'PY'
import os, pathlib, subprocess, sys, tempfile, shutil
repo = pathlib.Path(sys.argv[1]); tool = repo / "shared/bin/kit-oneonone"
tmp = pathlib.Path(tempfile.mkdtemp()); kit = tmp / "kit"
P = F = 0
def ok(c, n):
    global P, F
    if c: P += 1; print("ok  ", n)
    else: F += 1; print("FAIL", n)
(kit / "memory/context").mkdir(parents=True); (kit / "briefs").mkdir(); (kit / ".install/shared/morning").mkdir(parents=True)
(kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
shutil.copy(repo / "kit/memory/context/oneonone.md", kit / "memory/context/oneonone.md")
(kit / "memory/accomplishments.md").write_text("# Accomplishments\n\n- 01-Oct-2026 [Other] Old thing (queue)\n- 15-Oct-2026 [Decisions] ADR-0001 accepted: folder transport (ADR)\n")
(kit / "STATUS.md").write_text("# Status\n\n## Blocked, and on whom\n- Confluence token returns 401.\n\n## Next\n- later\n")
(kit / "QUEUE.md").write_text("""# Queue

## Alex
- [ ] **Decide the radar voters** [work]: due 22-Oct-2026 (added 10-Oct-2026)
- [ ] **Need budget for the lab** [work] (added 10-Oct-2026)
- [ ] **Read a book** (added 10-Oct-2026)

## Kit
- [ ] **Approve the SQL test plan**: due 01-Dec-2026 (added 10-Oct-2026)

## Waiting on others
- [ ] **Extra credits**: Prod Support, since 15-Oct-2026 (added 15-Oct-2026)

## Done
""")
env = dict(os.environ, KIT_DIR=str(kit), KIT_TODAY="2026-10-19")
run = lambda *a: subprocess.run([sys.executable, str(tool), *a], capture_output=True, text=True, env=env)
r = run("--print"); t = r.stdout
ok(r.returncode == 0 and "1:1 prep with the manager" in t, "default role is 'manager' when not set")
ok("ADR-0001" in t and "Old thing" not in t, "wins limited to the look-back window (14 days)")
ok("Confluence token returns 401" in t, "blockers from STATUS.md")
ok("Extra credits" in t, "waiting on others listed")
ok("22-Oct-2026: Decide the radar voters" in t and "01-Dec-2026" not in t, "deadlines within 14 days only")
ok("## Decisions I need" in t and "Decide the radar voters" in t.split("## Decisions I need")[1], "decision items")
ok("Need budget for the lab" in t.split("## Asks")[1], "asks listed")
ok("Read a book" not in t, "unrelated items left out")
s = (kit / "memory/context/oneonone.md").read_text().replace("- **Manager role:** not set.", "- **Manager role:** head of architecture.")
(kit / "memory/context/oneonone.md").write_text(s)
r = run(); out = kit / "briefs/oneonone-2026-10-19.md"
ok(out.exists() and "head of architecture" in out.read_text(), "writes the brief with the role")
r = run("--done")
ok("Last 1:1:** 19-Oct-2026" in (kit / "memory/context/oneonone.md").read_text(), "--done records the date")
env["KIT_TODAY"] = "2026-10-25"
r = run("--print")
ok("ADR-0001" not in r.stdout and "Covers 19-Oct-2026" in r.stdout, "next prep starts at the last 1:1")
ok("[address]" not in r.stdout and "@" not in r.stdout, "no addresses")

# 1.8.32: the one-page status for the manager, work only
(kit / "QUEUE.md").write_text("""# Queue

## Sprint
Sprint Q4: 12-Oct-2026 to 23-Oct-2026
- [ ] **Migrate the build agents [work]** (M) [in progress]
- [ ] **Personal errand** (S) [in progress]

## Alex
- [ ] **Decide the radar voters** [work]: due 28-Oct-2026 (added 10-Oct-2026, updated 22-Oct-2026)
- [ ] **Need budget for the lab** [work] (added 10-Oct-2026)
- [ ] **Book the dentist**: due 27-Oct-2026 (added 20-Oct-2026)

## Kit

## Waiting on others
- [ ] **Firewall change** [work]: Network team, since 15-Oct-2026 (added 15-Oct-2026)
- [ ] **Plumber quote**: since 10-Oct-2026 (added 10-Oct-2026)

## Done
- [x] **Ship the DR runbook** [work]: Alex, done 21-Oct-2026 (added 01-Oct-2026)
- [x] **Pay the gas bill**: Alex, done 22-Oct-2026 (added 20-Oct-2026)
""")
(kit / "memory/accomplishments.md").write_text("# Accomplishments\n\n- 23-Oct-2026 [Decisions] ADR-0002 accepted: folder transport (ADR)\n")
(kit / "STATUS.md").write_text("# Status\n\n## Blocked, and on whom\n- Jira token expired, on the platform team.\n- personal item\n")
r = run("status", "--print"); t = r.stdout
ok(r.returncode == 0 and t.startswith("# Status for the head of architecture, week ending 25-Oct-2026"),
   "status: titled for the manager's role, the week ending today")
ok("2 done, 2 in progress, 1 due in the next 7 days, 2 risks or blockers, 2 asks for you" in t,
   "status: a headline with the counts")
ok("ADR-0002 accepted" in t and "Ship the DR runbook" in t.split("## Done")[1], "status: done from the log and closed work items")
ok("Migrate the build agents (in progress)" in t and "Decide the radar voters" in t.split("## In progress")[1],
   "status: the sprint's work items and work items touched this week")
ok("28-Oct-2026: Decide the radar voters" in t and "Waiting 10 days: Firewall change" in t
   and "Jira token expired" in t, "status: next 7 days, blockers, and work waited on 5+ days")
ok("Need budget for the lab" in t.split("## What I need from you")[1], "status: asks for the manager")
ok(all(x not in t for x in ("Personal errand", "dentist", "Plumber", "gas bill", "personal item")),
   "status: nothing without the [work] tag, and no personal lines")
r = run("status", "--print", "--words", "60"); t2 = r.stdout
ok("left out to keep it to a page" in t2 and len(t2.split()) < len(t.split()), "status: trimmed to --words, and says so")
r = run("status")
ok((kit / "briefs/manager-status-2026-10-25.md").exists(), "status: writes briefs/manager-status-<date>.md")
shutil.rmtree(tmp)
print(f"kit-oneonone tests: {P} passed, {F} failed"); sys.exit(1 if F else 0)
PY
