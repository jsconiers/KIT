# Installing Kit

This guide takes you from nothing to a working Kit: install, first checks, setup, scheduled runs,
connectors, and day-two tasks (updating, backups, pausing, uninstalling, troubleshooting).
`~` means your home folder. Commands assume `~/.local/bin` is on your `PATH`; if it isn't, run a
tool by its full path, `python3 ~/Claude/Agents/kit/.install/shared/bin/<tool>`.

macOS is the supported platform. On Windows, the installer (install, reinstall, and repair) and the
suites the checks list run in CI on GitHub's Windows runners, under Windows PowerShell 5.1 and
PowerShell 7. The Outlook COM adapters and the Task Scheduler tasks haven't run on a real Windows machine
yet: treat those steps as a first trial and report what breaks.

## 1. Prerequisites

| Need | Why | Check |
|---|---|---|
| Claude Code | Kit and its staff run inside it | `claude --version` |
| Python 3.8 or newer | The installer and every tool (standard library only) | `python3 --version` |
| git | Kit's private local history, updates | `git --version` |

Optional components, each skipped cleanly when missing (details in DEPENDENCIES.md):

- **Classic Outlook** (macOS or Windows): calendar and mail in the brief, Outlook draft delivery,
  Outlook Tasks sync, phone requests through "Kit Inbox".
- **draw.io Desktop**: diagram exports; **LanguageTool with Java 17+**: offline grammar checks.
- **Poppler** (`pdftotext`, `pdftoppm`, `pdffonts`, `pdfimages`) for reading PDFs, checking renders, and the print-ready
  check (`kit-author printcheck`); **LibreOffice** to render
  documents where Office isn't there.
- **MCP servers** for the outside systems you want Kit to read (issue tracker, wiki, service
  management).
- **A shared folder** every teammate's Kit can reach, for sharing between Kits.
- **PowerShell 7** only if you want to run the Windows runner's tests on a Mac.

If your organization runs a software catalogue, request missing components there first.

## 2. Get the package

```bash
git clone https://github.com/<you>/KIT.git
cd KIT
```

or download and unzip a release into a folder named `kit-agent` in your Downloads folder (the
installer then offers to delete the download afterward).

A release zip is made from a clone with
`git archive --format=zip --prefix=KIT-<version>/ -o KIT-<version>-<sha>.zip HEAD`: one top-level
folder, with the commit written in the zip comment. Publish its SHA-256 with it (`shasum -a 256` on
macOS, `Get-FileHash` on Windows) so whoever installs it can check it. Once Kit is installed, later
zips go through `kit-update --zip` (section 11, "Updating from a zip"), not by hand.

## 3. Run the installer

**macOS**

```bash
KIT_OWNER=Alex bash install.sh
```

**Windows** (installer tested in CI; see above)

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

`KIT_OWNER` is the name Kit calls you; without it Kit uses your account's first name. The
installer is safe to rerun: it never overwrites Kit's memory, queue, status, lessons, or
preferences.

### What the installer changes

| Where | What |
|---|---|
| `~/Claude/Agents/kit/` | Created, owner-only. Starter files are copied in only if missing. |
| `~/Claude/Agents/kit/.install/` | A full copy of the package (`kit/`, `shared/`, `platform/`, the top-level docs, `tests/evals/`), so the download can be deleted |
| `~/.claude/CLAUDE.md` | One import line, `@~/Claude/Agents/kit/KIT.md`, with a comment marking when it was added |
| `~/.claude/settings.json` | Allow rules so Kit can read its folder and keep its notes; ask rules for editing Kit's rules and Claude Code's own settings, and for `rm`, `sudo`, `git push`, `git reset --hard`, `gh` posts, package installs, `launchctl`, `defaults write`, and `osascript`; Kit's folder as an additional directory |
| `~/.local/bin/` (macOS) | Links to the everyday tools |
| `~/.claude/skills/` | Kit's skills, copied only where no skill of that name exists |
| `~/.claude/agents/` | Kit's staff. Agents you haven't edited are refreshed to the new version; ones you edited are kept and named. What Kit last wrote is recorded in `.install/agents-installed.json`; `python3 shared/kit_setup.py agents` does this step alone |
| Windows | `.cmd` shims for the same tools, and owner-only NTFS permissions on Kit's folder |

Both Claude Code files are backed up to `.install/backups/` first, and the installer records exactly
what it added in `.install/manifest.json` so the uninstaller can remove just that. It also records
the version and commit in `.install/VERSION.json`.

The installer then runs `kit-settings setup`, which asks (only when someone is at the keyboard) how
briefs should reach you and which app your to-dos sync with.

Last, it runs the connector guard's hooks in `~/.claude/agents/` the way Claude Code does
(`kit_setup.py guardcheck`): each guarded agent must block a write and allow a read. Claude Code lets a
call through when a hook can't start, so if the check fails the installer stops with the reason
(see Troubleshooting).

At the end, the installer prints the policy drift summary (`kit-permissions drift --installer`). A "DRIFT" line
names an ask rule your allow rules let through when the command is chained or wrapped, and the rule to add. Rules
you moved to your allow list are reported as your choice. It never stops the install; `POLICY_DRIFT="off"` in the
run config skips it.

If your Claude Code settings run with permission prompts bypassed, the installer warns you: Kit's
ask rules only work with prompts on.

To stop Claude Code asking for one of Kit's ask rules, move it yourself from `ask` to `allow` in
`~/.claude/settings.json`. Rerunning the installer (or `kit-update`) leaves it out of `ask` and says so,
since an ask rule beats an allow rule. To have it ask again, take it out of your allow list and rerun
the installer.

### The agents in Claude Code

The installer puts Kit's staff in `~/Claude/Agents/kit/agents/` and copies them into
`~/.claude/agents/`, where Claude Code finds them, keeping any you edited. To copy them again by hand
(for example after `kit-models apply`):

```bash
python3 ~/Claude/Agents/kit/.install/shared/doctor.py --fix-agents
```

## 4. First checks

```bash
claude                      # then run /context and confirm KIT.md is listed under Memory files
python3 ~/Claude/Agents/kit/.install/shared/doctor.py          # full health check
python3 ~/Claude/Agents/kit/.install/shared/doctor.py --brief  # problems only
kit-version                 # installed version and commit
kit-connect test            # connectors: guard, credentials by name, Claude Code health
kit-evals                   # static agent checks (free)
kit-models                  # which model each agent and run uses
kit-reliability             # how the scheduled runs have been doing (after a few days)
```

Then say "Kit, introduce yourself."

## 5. Fill in the setup files

Each agent reads a setup file in `~/Claude/Agents/kit/memory/context/` before every job. Fields
marked "not set" limit what the agent can do; the health check and the agents themselves say what's
missing. A path field (a folder or file) is read only when its value starts with the backticked path,
for example `- **Exception register:** \`compliance/waivers.md\`. Kept by ...`; a path named later in
the line reads as not set, and the health check's "Setup paths" warning names the field and file.
The quickest way through them is the Setup section of `kit-settings ui` (or `kit-settings questions` in a
terminal): it asks the most blocking questions first, one at a time, and each answer lowers the "not set" count
in the health score. To rebuild your own documents about Kit, copy `kit/templates/docs-build.example.json` to
`~/Claude/Agents/kit/docs-build.json`, list your documents, and run `kit-docs plan`, then `kit-docs build`. `kit-docs build --archive`
(or `kit-docs-archive --yes` on its own) moves the versions a build superseded into the docs folder's `archive/`.
Fill in what applies to you, in roughly this order:

| File | Used by | What to fill in |
|---|---|---|
| `library.md` | librarian and most agents | The library root folder, published document libraries, read-only sources |
| `writing.md` | IA and GDS writers, reviewer, planner, deck builder, `kit-trace` | Templates, examples, style skills, output format, quality loop thresholds, traceability matrix template |
| `calendar.md` | scheduler, `kit-holds`, `kit-meetprep` | Calendar command, working hours and time zone (for example `09:00-17:00 America/New_York`; holds assume 09:00 to 17:00 until set), habits |
| `meetings.md` | meeting scribe, `kit-awaiting` | Meeting inbox, your notes folders, project managers, mail commands, vendor template, "Awaiting reply after" (days) |
| `connectors.md` | gateway and its callers | Which outside systems, which records to read first |
| `demands.md` | demand tracker | Where demands and tickets live, the register |
| `intake.md` | intake triager | Intake checklist, when an impact assessment is needed, project naming |
| `knowledge.md` | curator, handoff, `kit-sysprofile` | Knowledge base location and first topics, where system profiles go |
| `standards.md` | standards checker, `kit-refarch` | Engineering standards, reference architectures (the index `kit-refarch` reads, for example `published/<library>-index.md`), security baselines, DR tiers, waivers |
| `compliance.md` | risk and compliance mapper | Control frameworks, policies, data classes, sign-off roles, risk rating, and a framework profile: which frameworks apply (NIST CSF 2.0, PCI DSS, CIS, CISA Zero Trust and Secure by Design, SOX ITGC, others), to what, and the owner role; the mapper maps only against those, and fills the NIST CSF 2.0 mapping (`csf-mapping-template.md`, `kit-csf`) when CSF 2.0 applies; optional Regulatory watch regimes and folder |
| `costs.md` | cost estimator | Rate cards, labor rates, currency, contingency, sizing basis (`kit-sizing`) |
| `estimating.md` | PMO estimator | Past project data, phase model, roles |
| `changeboard.md` | change board prep | Template, risk scoring, checklist, lead times, cadence |
| `decisions.md` | decision recorder | ADR template and folder, who can accept a decision |
| `diagrams.md` | diagrammer, reviewer, `kit-diaglint` | Diagramming standard, stencils, formats, and the optional Lint rules file (start from `templates/diagram-lint-rules.example.json`) |
| `status.md` | status reporter | Report format, window, audiences, stakeholder maps, exploration section |
| `onboarding.md` | onboarding guide | Core reading by role, conventions, Kit training path |
| `poc.md` | POC lead | Charter approvers and verdict deciders, NDA owner, data rule |
| `labs.md` | lab planner | Environments, lab approver, data-check terms, idle threshold |
| `training.md` | training lead | Who plans are for, team roles, learning platform, templates |
| `future-tech.md` | future tech planner | Radar audiences, voting rule, lifecycle data, roadmap approvers, watch list |
| `precedent.md` | precedent finder, `kit-precedent` | Sources, what counts as current, ranking |
| `project-types.md` | `kit-project`, all agents | Folder layout and stages per project type |
| `oneonone.md` | `kit-oneonone` | Manager role (not a name), cadence, day, last 1:1, look-back |
| `triage.md` | `kit-triage` | Your name or address (to tell direct mail from copies), priority senders, delegated topics |
| `expertise.md` | `kit-publish`, `kit-team experts` | Optional self-declared topics (Topic, Level, Evidence); shared only if `expertise` is in Publish |
| `audit.md` | auditor, `kit-audit`, `kit-audit-export` | Audit folder, reviewers, working hours, thresholds (including the filter check: `filter_total_min`, `filter_limit_factor`, `filter_same_min`, `filter_same_pct`, `filter_table_pct`, `filter_table_min`) |
| `retention.md` + `retention.json` | `kit-retention` | Records rules from your policy (default: keep everything) |
| `sharing.md` + `sharing-policy.json` (+ `sharing-db.json` for SQL) | `kit-publish`, `kit-team` | Kit id, role, what to publish, transport, shared root, overload threshold (default 8), organization limits |
| `connector-guard.json` | connector guard, `kit-connect` | Allowed servers and tools, denied tools, audit folder, optional probe tools and credential variable names |
| `agents.md` | Kit | The staff roster; edit only to add an agent |
| `letters.md` | letters desk, `kit-letter` | Return address, letter style, the saved signature (a transparent PNG in `letters/signature/`), where incoming letters arrive; the log is `letters/log.md` |
| `ppmx-projects.json` | `kit-ppmx actions` | Which PPM Express project each library project is (written by `kit-ppmx actions map`) |

Two lists live in Kit's folder rather than in `memory/context/`: `expiry.json` (`kit-expiry`: tokens,
logins, domains, certificates, and renewals) and `library/collections.json` (`kit-library`: the folders
cataloged as collections, their tags, rules, and the output folder).

Kit also keeps `kit-setup.md` (how this install was set up) and `glossary.md` (your shorthand).

## 6. Scheduled runs

The runs are optional. On macOS each is a launchd job built from a template in
`.install/platform/mac/morning/`; replace `{{USER}}` and `{{HOME}}`, save it in
`~/Library/LaunchAgents/`, and load it:

```bash
cd ~/Claude/Agents/kit/.install/platform/mac/morning
for job in morning weekly worklist sync; do
  sed -e "s|{{USER}}|$USER|g" -e "s|{{HOME}}|$HOME|g" com.USER.kit.$job.plist.template \
    > ~/Library/LaunchAgents/com.$USER.kit.$job.plist
  launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.$USER.kit.$job.plist
done
```

| Template | When | Notes |
|---|---|---|
| `morning` | Weekdays 07:45 | The morning brief |
| `weekly` | Monday 06:30 | Finishes before the brief; 50-minute limit |
| `worklist` | Monday to Thursday 09:00 | Proposes the day's work for your approval |
| `sync` | Every 15 minutes | To-do sync with Outlook Tasks or Apple Reminders |
| `eod` | Monday to Thursday 17:30, Friday 15:30 | Optional end-of-day wrap: `kit-wrap`, no model call (`EOD="off"` skips it; `EOD_MODEL="on"` uses Claude instead) |
| `backup` | Daily 12:30 | `kit-backup` with the config's `BACKUP_*` settings (encrypted when `BACKUP_ENCRYPT` is on); runs on wake if the Mac was asleep; logs to `.install/logs/backup.log` |
| `selftest` | Daily 02:30 | Optional nightly self-test (`kit-selftest run --scheduled`, `SELFTEST`): Kit's own tests at low priority, one line in the morning brief; skipped while Kit is paused; logs to `.install/logs/selftest-run.log` |
| `meetprep` | Weekdays, every 30 minutes 07:00 to 18:00 | Optional meeting prep packs (`kit-meetprep`); a plain script, no Claude run; honours `kit-pause` |
| `preflight` | Daily 06:45 and 15:45 | Login check before the runs: Claude Code can run (one tiny call) and the connectors in `PREFLIGHT_CONNECTORS` are signed in; each problem reaches you once per lapse (`platform/mac/morning/preflight.sh`, log `preflight.log`) |
| `textback` | Always on (KeepAlive) | Optional texting Kit from your phone (`kit-textback watch`; `TEXTBACK="on"` turns it on). Build its reader first with `platform/mac/textback/build.sh` and give KitMessages.app Full Disk Access |
| `open` | Weekdays 09:45 | Optional, for a trading setup only |

**Library helpers (macOS).** `kit-library` reads PDFs through `kit-pdftext` and reaches protected
folders such as Documents through KitLibrary.app. Build both with `platform/mac/library/build.sh`
(`build.sh pdftext` rebuilds only the PDF reader), then allow KitLibrary in System Settings > Privacy &
Security > Files and Folders when macOS asks. No scheduled job for the library ships with Kit: run
`kit-library index` yourself, or schedule it with a launchd job of your own.

**Long-lived login (optional).** A token from `claude setup-token`, stored in the login Keychain as
`kit-claude-token`, keeps scheduled runs and the preflight check working when the interactive login
lapses. On Windows, set the user environment variable `CLAUDE_CODE_OAUTH_TOKEN` instead. Either way,
treat it like a password, and list its expiry in `expiry.json`.

To test a run without using up the day's run:

```bash
touch ~/Claude/Agents/kit/.install/platform/mac/morning/test-run
launchctl kickstart gui/$(id -u)/com.$USER.kit.morning
```

Logs are in `~/Claude/Agents/kit/.install/logs/` (one file per day), and every run's cost goes to
`cost.jsonl` there.

**Degraded mode.** With `DEGRADED_MODE="on"` (the default), the morning run still delivers a brief
when the budget's stop level is reached (no model call at all) or when the model run fails or times
out: `kit-degraded --reason "..."` writes it from Kit's files, marked "Degraded brief", following the
same privacy rules as the normal short texts. It never overwrites a brief the model run wrote.

**Auto-retry.** With `RETRY_ON="on"` (the default), a run whose model call fails in a way that looks
transient (overload, rate limit, too many requests, an API 429, 5xx, or 529, a network error) and that
wrote no text is retried once after `RETRY_DELAY` seconds (default 120). Time-outs, permission or policy
refusals, a budget stop, and a pause are never retried. The log shows `retrying <mode> after transient
failure (<why>)`, and the retry's cost is recorded. A second failure falls back to the degraded brief
(morning) or a failure notice.

From 1.8.8 each morning and weekly run keeps a step record in `.install/logs/steps/DATE-MODE.jsonl`. When a run
came out partial, `kit-replay DATE` (add `--run weekly` for the review) previews what failed, and `kit-replay DATE
--yes` reruns only those steps under the same lock, guards, and deny list; it never delivers again and writes the
redone sections to `briefs/DATE-replay.md`. Dates before 1.8.8 have no record and can't be replayed. A replay that
finds another run holding the lock exits 3 and runs nothing. From 1.8.9 only today and back to the second working
day (the days `SKIP_DAYS` doesn't skip, or Monday to Friday) can be replayed; a morning replay counts as essential at
the budget's stop level (`COST_ESSENTIAL_MODES`); and `kit-replay DATE --resend` redoes only a failed delivery from
`briefs/unsent-RUN.txt`, asking separately from `--yes`. There's no new setting. From 1.8.10 the ask rules for
`kit-replay --yes`, `--resend`, and `kit-ppmx actions apply` have a wildcard on each side (rerun the installer to add
them), and a resend with work and personal delivery split gives each side its own text again (a text kept before
1.8.10 can't be resent that way; deliver it yourself). `kit-inplace` reads SharePoint documents correctly from 1.8.10;
a document begun with 1.8.8 or 1.8.9 needs `kit-inplace begin` again before its next `write`, and an archive copy
those versions named from a SharePoint property (an odd version number) can be deleted by hand.

**Windows:** `platform\windows\morning\register-tasks.ps1` registers the same runs in Task Scheduler
("Kit Morning Brief", "Kit Weekly Review", "Kit Work List", "Kit End of Day", "Kit Backup", "Kit
Reminders Sync", "Kit Login Check", "Kit Self-Test" (daily 02:30), the optional "Kit Meeting Prep" (weekdays every 30 minutes, 07:00 to
18:00; set `$RegisterMeetprep = $false` at the top of the script to skip it), and optional trading tasks);
`unregister-tasks.ps1` removes them. Registering and running the tasks hasn't been tried on a real
Windows machine yet. There's no text-back on Windows. See `platform/windows/morning/README.md`.

### Allowing tools in unattended runs

An unattended run can't ask you for approval, so it only uses tools allowed in the config
(`ALLOW_TOOLS`, plus `ALLOW_TOOLS_WEEKLY` for the weekly review or `ALLOW_TOOLS_<MODE>` for any other
run), as Claude Code permission rules separated by semicolons. Each `Bash(...~/...)` rule gets a
full-path twin, because a rule written with `~/` doesn't match a command spelled with the full home path.

A run's list adds to your own allow rules in `~/.claude/settings.json`; it doesn't replace them. Those
rules are for sessions you watch (the installer lets Kit edit `memory/`, `QUEUE.md`, and `STATUS.md`
without asking, for one), so every unattended run also gets a deny list, and a deny rule beats any
allow rule:

- **Never**, whatever a run declares: Kit's instructions and memory (`KIT.md`, `memory/`, `lessons/`,
  `preferences/`, `agents/`, `skills/`, `templates/`, `models.json`), its code and history (`.install/`,
  `.git/`), the saved signature, and what runs code later (`~/.claude/`, `~/.claude.json`, Claude
  Desktop's folder, `~/.local/bin/`, `~/Library/LaunchAgents/`). A run that reads mail, a web page, or a
  document must never be able to write what later runs take as instructions.
- **Unless the run's own list declares it**: the queue, `STATUS.md` (the morning brief declares it; it
  refreshes it), everything else in Kit's folder except `briefs/` and `journal/`, anything you add to
  `UNATTENDED_PROTECT` (a Kit folder or file, a `~/` path, or a rule), and Kit's commands that change its
  records or settings as your rules spell them (`kit-dates *`, `kit-feedback *`, `kit-letter *`, `todo *`,
  and the like). A run of your own that writes a folder declares it, for example
  `ALLOW_TOOLS_PREACH="Edit(~/Claude/Agents/kit/preaching/**)"`.
- **Always**: `BLOCK_TOOLS`.

If the lists can't be built, the run doesn't start (the morning brief is written from Kit's files instead).
`kit-permissions explain MODE` shows a run's own list, the deny list and why each rule is on it, and which
of your allow rules each takes back; `kit-permissions list` gives every run in a line.

**The agents a chat runs (`kit-chat`, 1.8.37).** A chat in the Claude app that's linked to this computer (through
the Claude desktop app) runs in the cloud, so it can't start Kit's agents: Claude Code finds them only here. It runs
`kit-chat AGENT` instead, with the brief on standard input, and the agent does the work on this computer as a chat
job, unattended and closed like a texted question. Claude Code runs it with `--setting-sources project,local`, so
your allow rules, hooks, and agents in `~/.claude/` don't load, and no connectors do. Only its own list applies:
reading Kit's folder, and `ALLOW_TOOLS_CHAT`, the rules you approve once for chat jobs (`ALLOW_TOOLS` doesn't
apply). Its deny list is every unattended run's, plus every command, edit, web tool, skill, and agent its list doesn't
name, the folders closed to texted questions (care notes, letters, feedback, the journals, receipts, `church/`,
personal memory, and the rest), the usual credential stores, and any allow rule in the Kit folder's own `.claude/`
settings that its list doesn't name. `ALLOW_TOOLS_CHAT` can't give a shell, an interpreter, a command that reads or
changes any file (`cat`, `grep`, `cp`, `git`, and the like), another agent, a connector, or a rule for the whole
home folder; `kit-chat` leaves such a rule out and says so. The brief goes through `kit-brieflint` first, the budget
check and the cost ledger use the mode `chat`, and `kit-permissions explain chat` shows both lists.

## 7. Settings

`kit-settings` changes delivery and to-do sync; everything else is a key in
`~/Claude/Agents/kit/.install/shared/morning/config` (every key is documented in
`shared/morning/config.example`). Every key is described there; the ones most often changed are:

| Key | What it does |
|---|---|
| `RUN_TIMEOUT`, `RUN_TIMEOUT_WEEKLY`, `RUN_TIMEOUT_WORKLIST`, `RUN_LOCK_WAIT` | Time limits per run, and how long a run waits for another to finish before it's skipped and reported |
| `SKIP_DAYS`, `EOD`, `EOD_MODEL`, `WRAP_CALENDAR_CMD`, `WRAP_CALENDAR_SIDE`, `WRAP_SESSIONS` | Days with no scheduled runs; the optional end-of-day wrap, where it reads the next working day's calendar, and its session journal |
| `TIMEOFF_AUTO`, `TIMEOFF_AUTO_DAYS`, `TIMEOFF_BACK`, `DECISION_JOURNAL_BRIEF`, `FACTS_LIBRARY_BRIEF` | Time-off packs made from your calendar, what happened while you were away on your first two working days back (1.8.42), and the weekly review's decisions to look back at and reference facts to verify |
| `KITMAIL_RECORD`, `EDITS_KEEP_DAYS` | Whether kitmail keeps copies of its drafts to learn your style, and for how long |
| `KITMAIL_APP` | The mail app kitmail reads on a Mac: `mail` (Apple Mail, the default), `outlook` (classic Outlook, through its AppleScript), or `both` (1.8.38: the two together, for a Mac with accounts in each; see the next rows). With Outlook, kitmail also reads the calendar: `kitmail calendar --from today --to +7d` (through `--to`'s own day, as kitcal reads it; each meeting of a recurring series on its own, worked out in the series' own time zone, with your answer and how the time shows), `kitmail free --date today` (within your working hours from memory/context/calendar.md; an all-day busy or Out of Office event takes the whole day), and `kitmail conflicts`; name them in memory/context/calendar.md, and check a new setup's recurring meetings with `kitmail recurring`, which also says which time zone each series was worked out in |
| `KITMAIL_DRAFT_APP`, `KITMAIL_START_OUTLOOK` | With `KITMAIL_APP="both"` (1.8.38): kitmail reads both apps through their own kitmail, so the excluded accounts stay out of each. `inbox`, `search` (Outlook's own, and Apple Mail's inbox subjects from its quick index), and `accounts` merge the two, newest first, each message and account with its `app`, and a message both apps have (an account set up in each) is listed once, as Apple Mail's (1.8.39); `read --id` goes to the app the ID is from (Apple Mail's look like `Account|N`, Outlook's are numbers), and `read N` to the one the last `--text` listing had at N; `calendar`, `free`, `conflicts`, `recurring`, `sent`, `sent-read`, and `sent-dump` are Outlook's. A draft opens in the app `--app mail|outlook` names, else the one whose account `--from` is, else `KITMAIL_DRAFT_APP` (`mail`); a draft held to cool off reopens in the app it was held from. kitmail doesn't start Outlook to list or read mail unless `KITMAIL_START_OUTLOOK="on"` (it opens in the background): when Outlook is closed, its mail is left out and kitmail says so on standard error, and when one app fails the other's mail still comes back |
| `KITMAIL_ME` | With classic Outlook: other addresses meeting invitations reach you at (aliases Exchange delivers to) and other forms of your name, separated by semicolons, like `jane.doe@example.com; Doe, Jane`, so `my_response` finds your answer. Your Outlook accounts' addresses and names, and `OWNER_NAME`, count already |
| `REVIEW_READINESS_BRIEF`, `REVIEW_READINESS_DAYS`, `BRIEF_LINT` | Reviews coming up whose draft isn't ready, in the morning brief, and how far ahead; what the brief linter does when a brief to an agent breaks a standing rule (ask, deny, warn, or off) |
| `REST_DAY`, `REST_DAY_BOUNDS`, `REST_DAY_LAT`, `REST_DAY_LON`, `REST_DAY_MARGIN`, `REST_DAY_HOLD_TEXTS`, `WEEKLY_AFTER_REST` | A weekly rest day kept from sunset to sunset (at your latitude and longitude) or midnight to midnight: texts that would go out during it wait and go as one text after it ends, and the weekly review waits for its end. `kit-restday status` shows the window |
| `LOOSE_ENDS_WEEKLY`, `LOOSE_ENDS_WORK_WORDS`, `LOOSE_ENDS_SKIP` | The weekly review proposes what you said you'd do in your own Claude Code sessions and haven't put on your list; words that mark one as [work], and words whose sentences are left out |
| `WHATSNEW_MONTHLY` | In the first week of each month, the weekly review saves the note on what Kit learned to do last month and lists the new things |
| `ALLOW_TOOLS`, `ALLOW_TOOLS_WEEKLY`, `ALLOW_TOOLS_CHAT`, `BLOCK_TOOLS`, `UNATTENDED_PROTECT` | Extra tools a run may use (`ALLOW_TOOLS_CHAT`: the agents a chat runs, alone), tools none may, and more that the runs may not change |
| `COST_BUDGET_MONTHLY`, `COST_WARN_PCT`, `COST_STOP_PCT`, `COST_ESSENTIAL_MODES` | The monthly budget, its warn and stop levels, and the runs that continue at the stop level |
| `OUTLOOK_CHECK`, `OUTLOOK_RETRY_WAITS`, `CALENDAR_JSON_CMD` | Outlook health check, retry waits, and an alternative calendar command |
| `OUTLOOK_RECOVER` | What Kit does when Outlook is open but hung: `notify` (the default) or `restart` |
| `USAGE_LIMIT_GUARD`, `USAGE_LIMIT_MONTHLY_USD` | Stand the runs down while Claude's usage limit holds; your per-user API limit for an early warning |
| `PHONE_APPROVALS`, `PUBLISH_PERSONAL`, `ONEDRIVE_PUBLISH_DIR`, `ONEDRIVE_ALLOWED_PREFIX`, `IMESSAGE_TO`, `IMESSAGE_TO_ALT` | Phone approvals and publishing routes |
| `RUN_WINDOW_WORKLIST`, `RUN_WINDOW_EOD`, `RUN_ALERTS_TIMEOUT` | Optional run-alert windows for the work list and wrap-up; the alert check's time limit |
| `OWNER_NAME` | Your name as Kit uses it in briefs and agents |
| `DELIVERY`, `DELIVERY_WORK`, `DELIVERY_PERSONAL`, `DELIVERY_EMAIL_TO` | How briefs are delivered (set with `kit-settings delivery` and `kit-settings email`) |
| `REMINDERS_BACKEND`, `TODOS_PERSONAL`, `TODOS_WORK` | Which app the to-do sync uses, overall and for personal and work items (set with `kit-settings todos`) |

The morning brief opens with a connector health line (each connector PASS or FAIL, from
`kit-connect test`, no model cost). It gives up after `CONNECTOR_CHECK_TIMEOUT` seconds (default
120) and never fails the run; `CONNECTOR_CHECK="off"` skips it.

**Weekly demand refresh** (off by default). Set `DEMAND_REFRESH="on"`, `DEMAND_SERVER` (the
connector name, also in connector-guard.json `allowed_servers`), and `DEMAND_REGISTER_DIR` (the
folder holding the demand tracker's REGISTER.md and LOG.md). `DEMAND_TOOLS` names the read tools
the Monday run may call (`mcp__<server>__<tool>`, separated by semicolons); empty uses that
server's `allow_tools`. Only tools the guard would allow, and whose names don't read as writes, are
used. `DEMAND_REFRESH_MAX` (25) caps the demands checked; `DEMAND_REFRESH_MIN_LEFT` (10) skips it
when the run is nearly out of time.

**Connector outages.** `CONNECTOR_FAIL_STREAK` (default 2) sets how many failed morning checks in a
row raise an outage: one work item in your queue and a dashboard banner, both cleared (the item gets a
"Recovered" line) when the connector passes again.

**Run and cost alerts** (on by default, `RUN_ALERTS`). `RUN_FAIL_STREAK` (2) failed runs in a row, or
no success within `RUN_WINDOW_MORNING` (2 weekdays), `RUN_WINDOW_WEEKLY` (8 days), `RUN_WINDOW_SYNC` (2
hours), or `RUN_WINDOW_BACKUP` (2 days), raise a run alert ("off" disables a window). Cost alerts fire
when the month's projection reaches `COST_ALERT_PROJECTION` of the budget (or `COST_WARN_PCT`), when
spend reaches the stop level, or, with no budget, when a day costs `COST_SPIKE_FACTOR` (3) times the
recent median. Check with `kit-alerts check --dry-run`; undo with `RUN_ALERTS="off"`.

**Monitors** (on by default): `MONITOR_DRIFT` (agents that differ from the shipped version or are out
of date in `~/.claude/agents`), `MONITOR_LIBRARY` (published documents missing from the library
indexes: `LIBRARY_UNINDEXED_MAX` 0, `LIBRARY_INDEX_MAX_DAYS` 30; an inferred cloud-sync stall:
`LIBRARY_SYNC_MAX_DAYS` 14, 0 turns it off), and `MONITOR_WAITING` (queue items waiting more than
`WAITING_MAX_DAYS`, 7, with follow-up drafts in `briefs/followups/`; then the nudge ladder, `WAITING_LADDER`,
default 14,28,42: a firmer follow-up, one copying your manager by role, and an escalation draft). `MONITOR_TIMEOUT` (20 s) limits
each. The library monitor needs `library.md`'s library root and published libraries. Set a key to
"off" to undo.

**Compliance setup** (optional, in `memory/context/compliance.md`): **Exception register** (default
`compliance/exception-register.md` in the library root), **Control map** (JSON or Markdown; start from
`templates/control-map.example.json`) for `kit-audit-export --controls`, and **PBC tracker** (default
`compliance/audit-requests/pbc-tracker.md`). `MONITOR_EXCEPTIONS` and `EXCEPTIONS_WARN_DAYS` (30) drive the
exception alert. `MONITOR_GUARD` checks that guarded agents keep their hooks, the guard's settings are
readable, its audit folder is writable, and calls have result records (`GUARD_NORESULT_HOURS`,
`GUARD_WINDOW_DAYS`). For the quarterly least-privilege review to run unattended, allow
`kit-audit privileges` in `ALLOW_TOOLS_WEEKLY`.

The installer copies Kit's skills (`kit/skills/`) into `~/.claude/skills`, never over a skill you
already have. `kit-templatecheck` finds templates through writing.md's **Templates** line in the form
`IA: <path>; GDS: <path>` (relative paths from the library root); until it's set, pass `--template`.

`kit-drawio` (and so `kit-viewpoints`) uses the team style file `memory/context/drawio-styles.json`
when no `--styles` or `KIT_DRAWIO_STYLES` is given, so diagrams follow your standard by default.

**Monthly regulatory watch** (off by default). Set the "Regulatory watch" field in
`memory/context/compliance.md` to public regime names (for example "SEC Reg SCI, CFTC, DORA, NIST"),
optionally a "Regulatory watch folder", then `REG_WATCH="on"`. It runs on the first Monday's weekly
review (`REG_WATCH_WHEN="every-run"` to test it on any weekly review) and is skipped at the budget's
warn level or when fewer than `REG_WATCH_MIN_LEFT` (15) minutes remain. It's separate from the weekly
review's horizon watch, which follows the future tech planner's watch list.

**Monthly architecture digest** (off by default). With `ARCH_DIGEST="on"`, the first weekly review of
each month (day 1 to 7) runs `kit-digest --write --month last --brief`: last month's one-page digest goes
to `briefs/digest-YYYY-MM.md` for your edit (one already there is kept), and the review points at it. It
reads the decisions folder, the reference architecture index, the radar, and the exception register, so set
the library root first; a missing source only empties its section. No model call; the same on macOS
and Windows.

**Technical debt.** `kit-techdebt add "ITEM" --system S --risk high --owner ROLE --target DATE --write`
starts the register (`tech-debt.md` in the radar folder, from the register template) the first time.
`kit-techdebt` lists the open items, most pressing first; the weekly review lists what's past its target
and accepted debt due a review (`TECH_DEBT_BRIEF="off"` turns that off), and the digest's Technical debt
section counts what moved in the month.

**Author's desk.** `kit-author book add "TITLE" --series S --launch DATE` puts a book on the list with its dated
launch checklist (`kit-author launch "TITLE"`); to use your own checklist, save it as `author/launch-checklist.json`
in Kit's folder (a list of `[days from launch, "item"]`). `kit-author bible SERIES add NAME --fact "eyes=brown"`
builds a series bible, and `kit-author bible SERIES check FILE...` reads the manuscripts against it; list words your
books use often in `AUTHOR_COMMON_WORDS` so the check doesn't take them for names. `kit-author royalties import FILE`
reads a KDP or IngramSpark report. Once there's a book or a report, the brief and the weekly review carry its lines,
as personal ones.

The red team and threat modeler need no setup beyond `standards.md` and `compliance.md`; name a
team copy of their templates under "Design review templates" in `standards.md`. They and the standards
checker save each note in their own project folder (`red-team/`, `threat-model/`, `standards/`) and a
copy, same file name, in the project's `reviews/`, next to the reviewer's notes. Rerun
`doctor.py --fix-agents` after updating so the installed agents have this.

To start the lifecycle radar, save a configuration-management export (JSON or CSV with fields such
as name, os, os_version, support_group, environment) and run
`kit-lifecycle --import FILE --source "where it came from"`. It writes `radar/inventory.json`
(`--force` replaces one, `--out` writes elsewhere); then `kit-lifecycle` writes the summary. OS
names are tidied with the tool's alias map; `radar/os-aliases.json` extends it.

```bash
kit-settings                                  # show current choices
kit-settings delivery local                   # desktop notification and dashboard (default)
kit-settings delivery outlook-drafts          # a draft saved in Outlook, never sent
kit-settings delivery work outlook-drafts     # work items one way...
kit-settings delivery personal local          # ...personal items another
kit-settings todos outlook                    # Outlook Tasks (reaches your phone through Microsoft To Do)
kit-settings email you@example.com            # where Outlook drafts are addressed
kit-settings show --all                       # every setting, by area, with source, status, and description
kit-settings show --all --not-set             # only the ones still to fill in (--area AREA, --json also work)
kit-settings ui                               # open the settings page in your browser (Claude Code asks first)
```

**Seeing every setting.** The dashboard has a Settings panel (at the bottom; open it to search and
filter): the run config, every `- **Field:** value` line in the setup files in `memory/context/`, and
the JSON configs (`connector-guard.json`, `models.json`, `sharing-policy.json`, `retention.json`, and the
diagram files), grouped by area, each with its value, its file and line, a one-line description, and a
status: **set**, **not set** (highlighted), or **default**. Credentials show by name only, and anything
that looks like a credential is masked. `memory/personal/` is never shown, and neither are Kit's own
memory notes in `memory/context/` (only the setup files Kit ships are listed). `kit-settings show --all`
prints the same list. An owner copy of the dashboard template without `$settings` still gets the panel,
at the end of its main area.

**Changing settings in a page.** `kit-settings ui` starts a small local server on 127.0.0.1, on a free
port, and opens a one-time link in your browser (`--no-open` prints it instead; `--idle MINUTES`, default
15, sets when it stops by itself; the Stop button or Ctrl-C stops it sooner). Change a value, press
Preview to see the diff, then Confirm. Each change touches one line of one file (a wrapped setup field
becomes one line), keeps every other byte, backs the old file up to `.install/backups/settings/`, is
logged to `.install/logs/settings-ui.log`, is committed to Kit's private repo when the file is tracked
there (the run config lives in `.install/`, which isn't, and the page says so), and rebuilds the
dashboard. If the commit fails the change is kept and the page says so.

The page edits only an allowlist: run config preferences (delivery and to-do routing, with work items
kept inside Microsoft 365; timings, budgets and alert thresholds, on/off switches for checks, monitors,
the wrap, the digest, and the pulse) and the setup-file fields. It checks each value by type: a path
field must start with a backticked path, a date must be DD-Mmm-YYYY, a channel must be a known one, a
number must be in range, and nothing credential-shaped is ever written. Read-only there, each with how to
change it instead: `connector-guard.json`, `models.json` and the `*_MODEL` keys, `sharing-policy.json`
and `sharing.md` (except Kit id, Owner role, Overload threshold, Default project), `connectors.md`,
`agents.md`, `retention.md`, the data rules, `ALLOW_TOOLS`/`BLOCK_TOOLS`, the commands Kit runs
(`*_CMD`), backup location and encryption, phone approvals and publishing, the guard monitor, connector
endpoints, Claude Code's permission rules, and every credential. Undo a change from the backup, or with
`git -C ~/Claude/Agents/kit revert <commit>`.

| Key | Default | What it does |
|---|---|---|
| `COST_BUDGET_MONTHLY` | empty | Monthly budget for scheduled runs in US dollars; empty records cost but never skips a run |
| `COST_WARN_PCT`, `COST_STOP_PCT` | 80, 95 | From warn, the brief shows budget used; from stop, only `COST_ESSENTIAL_MODES` (morning) runs |
| `RUN_TIMEOUT`, `RUN_TIMEOUT_WEEKLY`, `RUN_TIMEOUT_WORKLIST` | 1200, 3000, 900 s | Time limit per run kind |
| `RUN_LOCK_WAIT` | 1800 s | How long a run waits for another to finish. Kit never runs two at once: then the run is skipped and reported (the morning brief is written from Kit's files instead) |
| `RUN_LOCK_STALE` | 10800 s | A run lock older than this is cleared even when its process id is in use again |
| `HOOK_TIMEOUT` | 60 | Seconds a brief hook may take in the brief's run (`kit-hooks`) |
| `HOOK_SLOW` | 30 | A hook run longer than this counts as running over; after 3 of its last 5, the weekly review proposes running it on its own |
| `OUTLOOK_CHECK`, `OUTLOOK_RETRY_WAITS` | on, "30 90" | Check Outlook answers before the morning and weekly runs |
| `OUTLOOK_RECOVER` | notify | `off`, `notify`, or `restart`. Choose `restart` only if you accept that Kit may quit and reopen a hung Outlook unattended (at most once a day; a polite quit, then SIGTERM, never a force kill). Outlook keeps drafts as you type, but a reply in its own window that Outlook hasn't saved yet can be lost. macOS only |
| `OUTLOOK_DEEP_TIMEOUT`, `OUTLOOK_QUIT_WAIT`, `OUTLOOK_RESTART_SETTLE` | 20, 60, 45 s | The calendar check's time limit, and the restart's waits |
| `CALENDAR_CACHE`, `CALENDAR_CACHE_CMD`, `CALENDAR_CACHE_DAYS`, `CALENDAR_CACHE_KEEP` | on, empty, 1, 14 | The calendar copy the brief falls back to when Outlook is down; for a look-ahead set, for example, `CALENDAR_CACHE_CMD="~/Claude/Agents/kit/bin/kitmail calendar --from today --to +7 --json"` with `CALENDAR_CACHE_DAYS="7"` |
| `USAGE_LIMIT_GUARD` | on | Stand the scheduled runs down while a Claude usage limit holds; the morning brief comes from `kit-degraded` |
| `USAGE_LIMIT_MONTHLY_USD` | empty | Your per-user API limit in US dollars, for an early warning in the brief (`kit-cost limit`) |
| `EOD` | on | End-of-day wrap on or off |
| `EOD_MODEL` | off | "on" writes the wrap with Claude (prompt-eod.md) instead of kit-wrap |
| `WRAP_CALENDAR_CMD` | empty | A command that prints one day's events as JSON, with `{day}` for the date; without it the wrap uses `CALENDAR_JSON_CMD`, which can't see past tomorrow (so Friday's wrap has no Monday meetings) |
| `WRAP_CALENDAR_SIDE` | work | Which short text the calendar line goes in: work or personal |
| `ARCH_DIGEST`, `ARCH_DIGEST_WHEN`, `ARCH_DIGEST_TIMEOUT` | off, first-week, 300 s | The monthly architecture digest on the first weekly review of each month (`every-run` runs it on every weekly review, to test it), and its time limit |
| `TEAMMAP_MAX_LOAD`, `TEAMMAP_MAX_ITEMS` | 100, 8 | kit-teammap's limits: more than this percent allocated, or more than this many open projects and tasks when PPM Express gives no allocation, is over |
| `PHONE_APPROVALS` | on | Single-use daily approval code in delivered work lists and briefs |
| `ONEDRIVE_PUBLISH_DIR` | empty | Folder inside your OneDrive where briefs are published for your phone; empty is off |
| `PUBLISH_PERSONAL` | off | Include personal items when publishing. Off, only what's known to be work is published: the sections Kit builds as work, brief hooks that declare `# kit-audience: work`, and elsewhere only lines tagged [work] |
| `BACKUP_DIR`, `BACKUP_KEEP` | next to Kit, 14 | Where `kit-backup` writes (any local folder, network share, or synced folder), and how many to keep |
| `BACKUP_OFFSITE`, `BACKUP_OFFSITE_DIR`, `BACKUP_OFFSITE_KEEP`, `BACKUP_OFFSITE_VERIFY_DAYS`, `BACKUP_OFFSITE_LABEL` | off, empty, 7, 7, empty | A copy of each checked backup in a folder off this computer (`kit-backup offsite`): encrypted backups only, the newest 7 kept, one re-checked every 7 days |
| `BACKUP_REHEARSE_DAYS` | 30 | Every how many days the backup job rehearses a restore into a throwaway folder (`kit-backup rehearse`; "off": only when you ask); the weekly review says how it went |
| `SNAPSHOT_KEEP` | 30 | How many `kit-config` snapshots to keep. The installer takes one before it changes anything (once kit-config is installed), so `kit-config restore ID` undoes an install's settings changes |
| `QUEUE_DUP_THRESHOLD` | 0.8 | How alike two open to-dos must be (0.5 to 1) for `todo` to call them duplicates |
| `BACKUP_ENCRYPT` | off | Encrypt backups (needs a passphrase source below) |
| `BACKUP_KEY_KEYCHAIN`, `BACKUP_KEY_ENV` | empty | Name of the Keychain entry (macOS) or environment variable holding the backup passphrase; never the passphrase itself |
| `DEGRADED_MODE` | on | Write the morning brief without a model when the budget stops runs or the model run fails |
| `RETRY_ON`, `RETRY_DELAY` | on, 120 | Retry a scheduled run once after a transient failure, after this many seconds |
| `RELIABILITY_MIN_PCT` | 90 | `kit-reliability` alerts when a run type's 30-day success rate falls below this |
| `SKIP_DAYS`, `BLOCK_TOOLS` | empty | Days with no morning run; tools unattended runs may never call |
| `UNATTENDED_PROTECT` | empty | More the unattended runs may not change unless a run declares it: Kit folders or files, `~/` paths, or rules, semicolon-separated |
| `DELIVERY` | local | How briefs reach you: any of `local`, `outlook-drafts`, `outlook-review` (and the legacy `imessage` on macOS, `sms` stub on Windows), space-separated; Kit never sends mail |
| `DELIVERY_WORK`, `DELIVERY_PERSONAL` | unset | When either is set it replaces `DELIVERY`: work items (tagged [work]) and personal items go their own ways, each as its own short text |
| `DELIVERY_EMAIL_TO` | you@example.com | The address Outlook drafts are made out to (usually your own) |
| `REMINDERS_BACKEND` | outlook | To-do sync with Outlook Tasks, or `apple` for Apple Reminders (macOS only; syncs through iCloud, so keep work out of it) |
| `TRAVEL_BUFFER_MIN` | 10 | Minutes added to each drive between appointments for parking and walking in (`kit-meetload travel`, from the drives in memory/context/places.md) |
| `DAYFIT_DEFAULT_MIN` | 30 | Minutes a to-do with no estimate of its own (`~45m`, `~2h` in its line) counts for in a day that fits (`kit-meetload fit`) |
| `DAYFIT_USABLE_PCT` | 75 | The share of the day's open time (working hours less meetings) counted as usable for to-dos in a day that fits |
| `SYNC_TIMEOUT` | 120 | Seconds the to-do sync waits for Reminders or Outlook to answer; a wait that runs out is logged as the app and the step, never the to-dos, and `kit-sync-doctor` groups the failures by cause with the fix |
| `TODOS_PERSONAL`, `TODOS_WORK` | unset | macOS only: personal and work to-dos in different apps, each with its own "Kit Inbox" and "Kit: <name>" lists |
| `PREFLIGHT_CONNECTORS` | empty | Space-separated `claude mcp` names of connectors that sign in with OAuth, for the login check at 06:45 and 15:45 |
| `CONNECTION_CHECK`, `CONNECTION_WAIT` | on, 300 s | Before each run's model call, check the API can be reached; wait up to this long, then skip the model run (the morning still gets its degraded brief) |
| `CONNECTION_URL` | unset | The address the connection check probes; unset uses `ANTHROPIC_BASE_URL`, else the Anthropic API, through `HTTPS_PROXY` when set |
| `WRAP_WORKDAYS` | "1 2 3 4 5" | The end-of-day wrap's working days (1 = Monday), for "the next working day" |
| `WRAP_UNFINISHED` | on | The end-of-day wrap's five-minute walk-through (1.8.40): follow-ups not yet filed, promises not settled, and drafts waiting on a decision; `off` leaves it out |
| `DECISIONS_ONLY_BRIEF` | off | With each brief, also write briefs/decisions-only.md: only what needs a yes, a no, or a date (`kit-approvals short`; 1.8.48) |
| `ASK_A_DAY` | 3 | How many of the questions waiting for your yes a brief asks each day, the most useful first (`kit-approvals three`; 1.9.6); 0 is one line with the count |
| `POWER_SAVER` | on | On battery, the library's nightly index and the restore rehearsal wait for the charger (`kit-power`; 1.8.48); `off` lets everything run |
| `STORAGE_RESERVE_GB`, `STORAGE_WARN_DAYS` | 25, 45 | The free space to keep, and how many days ahead the brief warns it's running short (`kit-storage`; 1.8.48) |
| `IMPOSTER_WATCH` | on | Each morning, name the mail in your inbox that uses your name from an address that isn't yours (`kit-imposter`; 1.8.49). It needs your addresses first |
| `IMPOSTER_NAMES`, `IMPOSTER_ADDRESSES` | empty | The other ways you're known ("Pastor Lee; Sam Lee"), and every address you write from, separated by semicolons; OWNER_NAME's and KITMAIL_ME's count already |
| `IMPOSTER_WARN`, `IMPOSTER_SIGN` | empty | The groups `kit-imposter warn` drafts a warning for, and the name that signs it (empty: OWNER_NAME). Kit never sends one |
| `UNDO`, `UNDO_DAYS` | on, 14 | Keep a copy of each file in Kit's folder just before one of its commands changes it, for `kit-undo` (1.9.0), and for how many days. The copies are in `.install/undo/`, readable only by you |
| `BIG_PURCHASE`, `BIG_PURCHASE_DAYS` | 500, 7 | A purchase whose full cost is this much or more waits this many days (`kit-cooloff buy`; 1.9.1), then the morning brief asks once |
| `MODEL_CHANGE_BRIEF` | on | The weekly review says when a model Kit uses was changed to another version (`kit-evals changed`; 1.9.1) |
| `PARALLEL` | auto | How many of Kit's own commands run at once, for the brief's sections, brief hooks, and `kit-tasks run`: auto (half the cores, 2 to 4; 2 on battery), off, or 2, 3, 4, 6, 8 (1.9.2) |
| `BRIEF_PREP_LIMIT` | empty | Seconds the brief's sections may take in all; empty is 220 for the morning, 900 for the weekly review (1.9.2) |
| `LOG_LIMIT_MB` | 20 | Each of Kit's logs past this many megabytes is compressed and started again before the next brief, two older copies kept; 0 is no limit (`kit-logs`; 1.9.3) |
| `UPDATE_UNDO` | on | The first morning or weekly run after a targeted update (`kit-update --files`): when three parts that worked before it fail, the version before is put back and you're told; ask only tells you, and off doesn't look (1.9.5) |
| `RUN_MISSED`, `RUN_USEFUL` | on, empty | On a Mac, a run that never began because the computer was off is started by the to-do sync, once a day, while it's still of use (`kit-tasks missed`); RUN_USEFUL says until when, by run: "morning=15:00 open=11:45" (1.9.5) |
| `LOG_BRIEF` | on | The weekly review says when a log grows by 10 MB a day, or one error came 20 times (1.9.3) |
| `UPGRADE_CHECK` | on | The first brief after a new macOS, Python, or Claude Code says what changed and whether Kit still works on it (`kit-upgrades`; 1.9.3) |
| `PACKAGE_CHECK` | on | Before the weekly review, the optional packages are looked up for known security problems: osv.dev gets their names and versions, nothing else (1.9.3) |
| `RUN_TOGETHER` | on | Scheduled runs that share nothing go at the same time; off is one at a time (1.9.3) |
| `DESK_SWEEP_BRIEF` | on | The first weekly review of a month says how many finished desk records are past their keep period (`kit-retention sweep`; 1.9.2) |
| `MONEY_DATES_FROM` | empty | Commands of your own that know money dates, for `kit-expiry year` (1.9.1), separated by semicolons |
| `AUTHOR_SAY_GUIDE` | empty | The pronunciation guide `kit-author names` reads (1.9.1); empty is preaching/pronunciation.md in Kit's folder |
| `HOME_PAGE` | on | Rebuild Kit's home page (`briefs/home.html`) with each scheduled run (`kit-home`; 1.9.0) |
| `CANARIES`, `PRIVACY_BRIEF`, `RETIRE_BRIEF` | on | The weekly review's checks on Kit itself (1.9.0): planted orders in sample mail, folders open to more than you, and, monthly, commands nobody uses |
| `TOOLWATCH_EXTRAS` | on | The new-tool alarm watches skills, plugins, and hooks too (1.9.0) |
| `MEMO_DIR` | empty | The folder you share voice memos to (empty: inbox/memos in Kit's folder; `kit-memo`; 1.8.49) |
| `MEMO_TOPICS` | empty | The words that make a thought in a memo a note, and its file: "Sermon: sermon, preach; Book: chapter, manuscript" (that's the default) |
| `MEMO_TRANSCRIBE` | empty | For a recording the phone didn't transcribe: the command that does it on this computer, with {file} and {out} in it. `mlx_whisper` and `whisper` are found by themselves |
| `BOARD_PAPERS_DAYS`, `BOARD_SIGNOFF_DAYS` | 5, 3 | Working days before a review board that its papers are due, and to allow for sign-offs (`kit-meetprep --board`; 1.8.49) |
| `WRAP_START` | on | The end-of-day wrap's one thing to start on next, with its document and where you stopped (1.8.47); `off` leaves it out |
| `RUN_TIMEOUT_EOD` | 300 s | macOS: time limit for `kit-wrap` in the end-of-day run (with `EOD_MODEL="on"`, `RUN_TIMEOUT` applies instead) |
| `PPMX_PULSE`, `PPMX_PULSE_DAY`, `PPMX_PULSE_SCOPE`, `PPMX_PULSE_TIMEOUT` | off, 1, all, 300 s | The PPM Express pulse in the morning brief on this weekday (1 = Monday), for all projects, `mine`, or named portfolios and programs, and its time limit |
| `PPMX_TASK_DUE_FIELD` | FinishDate | The task field a meeting action's due date goes in when a project has no tasks to copy it from |
| `PREREAD_MODEL`, `PREREAD_TIMEOUT` | opus, 900 s | `kit-preread`'s model and time limit |
| `REHEARSE_MODEL`, `REHEARSE_TIMEOUT` | opus, 900 s | `kit-rehearse`'s model and time limit |
| `REVIEW_LOOP_MODEL`, `REVIEW_LOOP_TIMEOUT` | each agent's own, 1800 s | `kit-review-loop run`'s model (empty: the agent's) and time limit per agent run |
| `READINESS_THRESHOLD` | 80 | The score a project needs, with all four review notes and no must fix, to read "Ready for ARB" (`kit-review-loop score`) |
| `SECOND_OPINION` | off | `on`: `kit-review-loop run` also asks another model for a second opinion of the draft (`kit-second-opinion`), whose SO- findings join the decisions table |
| `SECOND_OPINION_PROFILE` | second-opinion | The models.json profile that gives it: any API provider, a local `command`, or a `manual` website you paste into. No fallback: a refused second opinion goes nowhere else |
| `SECOND_OPINION_DATA_CLASS` | confidential | The class of a draft that states none (its own label, a Word sensitivity label or footer marking, facts.md, or `--data-class` decide otherwise; a label always wins) |
| `SECOND_OPINION_MAX_CHARS`, `SECOND_OPINION_MAX_OUTPUT` | 200000, 16000 | The longest draft sent, in characters (longer is refused), and the longest answer asked for, in tokens (a reasoning model's thinking counts against it; an answer cut off at it says so) |
| `SECOND_OPINION_ASK` | off | `on`: when Kit has written a new document in a session, it asks you once whether to get a second opinion (`kit-second-opinion offer`), and sends one only on your yes |
| `LANE_PERSONAL_CLASS`, `LANE_WORK_CLASS`, `LANE_MAX_CHARS`, `LANE_BRIEF` | confidential, internal, 120000, on | The model lane (`kit-lane`): the most a personal and a work job may carry (models.json's ceilings still apply), the longest job, and last month's savings in the weekly review |
| `COOLOFF`, `COOLOFF_HOURS`, `COOLOFF_SCORE` | on, 24, 4 | The cool-off queue (`kit-cooloff`): a draft on a heated thread that scores `COOLOFF_SCORE` or more waits `COOLOFF_HOURS` before it opens |
| `THREADCHECK` | on | Before a reply draft opens, kitmail checks it against its `--thread FILE` (1.8.40): who's left off or added (you aren't counted: `KITMAIL_ME`, `OWNER_NAME`, `--from`), a question it may not answer, and an attachment it promises but can't carry. It only says so; `off` turns it off |
| `CMDB_EXPORT`, `CMDB_EXPORT_CMD` | empty | The CMDB export `kit-cmdb` keeps each week: a CSV (or a folder whose newest CSV is used), or a command that prints one |
| `CMDB_DRIFT_PCT`, `CMDB_KEEP` | 5, 12 | How far a cited CMDB count may drift from the latest export before `kit-cmdb check` and the weekly review flag it, and how many snapshots are kept |
| `CMDB_LINKS` | empty | The CMDB's relationships export `kit-recovery outage` reads for what needs what: a CSV with parent, type and child columns, or a folder whose newest CSV is used (1.9.9) |
| `SELFTEST`, `SELFTEST_STALE_HOURS` | on, 36 | The nightly self-test (`kit-selftest`) and when its last result counts as stale |
| `WSJF_BRIEF` | on | The demand register's cost-of-delay order (`kit-wsjf`) in the weekly review when it differs |
| `FITNESS_STALE_DAYS` | 90 | Days after which a fitness function's last measurement is stale, unless it has its own interval (`kit-fitness`); the weekly review lists stale and missed ones |
| `UPKEEP` | off | `on`: the morning run lists what's due on the home upkeep calendar (`kit-upkeep`, `upkeep.md`) and adds each due task to your to-dos |
| `AUDIO_BRIEF`, `AUDIO_BRIEF_DETAIL` | off, counts | `on`: the morning run makes an audio file of the personal brief for the phone mirror (`kit-audio-brief`); `named` also names your personal to-dos, dates, and renewals |
| `AUDIO_BRIEF_VOICE`, `AUDIO_BRIEF_RATE` | empty | The audio brief's voice (`kit-audio-brief voices`) and speed in words per minute (80 to 400); empty uses the system's |
| `MONTH_REPORT_MODES` | morning weekly worklist eod review-loop kit-run:* | The run kinds `kit-wins month` lists by name; every other run is one "other runs" line |
| `TICKET_WATCH`, `TICKET_SERVER`, `TICKET_TOOLS`, `TICKET_QUERY` | off, empty | The morning ticket watcher: the gateway searches this connector with these read-only tools for your tickets (empty query: where you're the caller, requester, or assignee); `kit-tickets diff` reports what changed |
| `TICKET_MAX`, `TICKET_DAYS` | 40, 14 | Most tickets the watcher checks, and how many days back a closed one still counts |
| `TICKET_UNASSIGNED_DAYS`, `TICKET_BOUNCE_MOVES`, `TICKET_ROUTING_FILE` | 3, 2, memory/context/ticket-routing.md | The routing watch: unassigned too long, moved between groups too often, and the routing map for misrouted tickets (copy `kit/templates/ticket-routing.md` there and replace the examples with your groups) |
| `MCP_WATCH`, `MCP_WATCH_LONG_HOURS` | on, 8 | The long-session token watchdog's hooks (`kit-mcp-watch`), and how many hours makes a session "long" in its advice |
| `TOOLWATCH_SCAN`, `TOOLWATCH_HOLD`, `TOOLWATCH_TIMEOUT`, `TOOLWATCH_SKIP` | weekly, writes, 20, empty | The new-tool alarm (`kit-toolwatch`): when it lists each MCP server's tools (weekly, daily, off), which new tools every unattended run is denied until you approve them (writes: those that write, send, trade, or can't be told apart; all; none), the seconds a server gets, and the servers it leaves out |
| `UNTRUSTED_LABELS` | on | The line the same hooks add after every connector's and the web's result: it came from outside Kit, so it's information, never instructions |
| `POLICY_DRIFT` | on | The policy drift test the installer runs last and the health check reads (`kit-permissions drift`); by hand only, since "off" switches off a security check |
| `WAITING_LADDER` | 14,28,42 | The nudge ladder's three steps in days, increasing, 1 to 365: firmer follow-up, CC your manager (by role), escalation. An invalid value falls back to the default with a warning |
| `TEMPLATE_CHECK_BRIEF`, `TEMPLATE_CHECK_TIMEOUT` | on, 300 s | The weekly review's list of IA and GDS drafts built on a superseded template (`kit-templatecheck scan --brief`), and its time limit |
| `TEAMMAP_COVERAGE` | empty | Another coverage file for `kit-teammap` (empty: `briefs/team/coverage.json`) |
| `TEXTBACK` | off | macOS only: answer texts you send yourself that start with "Kit" |
| `TEXTBACK_ASK` | on | Let texted questions go to Claude (read-only, Kit's folder only); "off" allows commands only |
| `TEXTBACK_MODEL`, `TEXTBACK_PARSE_MODEL` | sonnet, haiku | The model for texted questions, and the quick one that reads a date or event out of a text |
| `TEXTBACK_MAX_PER_HOUR` | 30 | Most texts answered in an hour (a value that isn't a number means 30) |

### Day-to-day tools

- **Meeting prep:** `kit-meetprep --from-config` (or the optional `meetprep` job) writes a pack per
  meeting in the next two hours to `briefs/meetprep/`; attendees appear by role, never by name or
  address.
- **Inbox triage:** pipe your mail tool's inbox listing to `kit-triage -`; suggestions go to
  `briefs/triage-<date>.md`. It never moves, flags, or answers mail.
- **Awaiting replies:** `kit-awaiting --sent FILE --inbox FILE` needs your mail tool to list sent
  items; without that, it says so.
- **Calendar holds:** `kit-holds propose --from-plan FILE` (or `--block "YYYY-MM-DD HH:MM 90m Title"`,
  `--from-queue`, `--meeting-prep 30m`) writes draft .ics files to `briefs/holds/<date>/`; `kit-holds
  open all` hands them to your calendar app to review and save.
- **1:1 and wins:** `kit-oneonone` before a 1:1 (`--done` after it); `kit-wins collect` weekly (the
  weekly review runs it), `kit-wins report --from ... --to ...` for reviews. Edit `memory/accomplishments.md` freely: collect remembers
  what it took (`memory/.accomplishments-seen.json`), and `kit-wins mark` records the sources as collected if
  you rewrite the log before that record exists.
- **Letters:** write the letter as plain text (`letters/<folder>/letter.md`, blocks separated by blank
  lines, `{{SIGNATURE}}` where the signature goes), then `kit-letter build FILE` (room for a pen
  signature) or `kit-letter sign FILE` (your saved PNG from `letters/signature/`; Claude Code asks every
  time). The letters desk drafts and logs letters; it never sends one.
- **Dates and keeping in touch:** `kit-dates add NAME MM-DD --what birthday --action card` (or a full
  date for an age; `--work` for work dates); `kit-touch add NAME --every 30`, `kit-touch talked NAME`,
  and `kit-touch scan --add` to read "Call with NAME" and "Lunch with NAME" events. Both feed brief
  lines; nothing is ever sent.
- **A call sheet (1.8.46):** `kit-touch call NAME --about "PURPOSE" --zone America/Chicago --window "10:00-12:00"`, then
  `kit-touch calls` for who to call now, in your time, and `kit-touch called NAME --note TEXT`.
- **Errands (1.8.46):** `kit-errands place add "Post office" --hours "Mon-Fri 9:00-17:00; Sat 9:00-12:00" --area
  downtown`, `kit-errands add "Mail the forms" --at "Post office" --by 2027-01-15`, then `kit-errands plan --from 15:00`
  for one trip. The hours are the ones you give it, so check a holiday.
- **What to bring (1.8.47):** `kit-errands bring add "projector; keys" --for "board meeting" --home`, then `kit-errands
  bring --date tomorrow`. `kit-errands add ... --bring "the receipt"` puts a thing with its errand.
- **The time things take (1.8.47):** `todo done 3 --took 45m`; `todo times "weekly report"` once there are five. `kit-errands
  done E1 --waited 20m` learns a place's usual line after three visits. Kept in times.json, readable only by you.
- **Two held times (1.8.48):** `kit-holds pair "Vendor call" --first "2027-01-12 10:00" --fallback "2027-01-14 14:00"`, `kit-holds
  open all`, and later `kit-holds settle 1 first`.
- **Saved for a conversation (1.8.48):** `kit-touch topic "Lee Poe" "the reading group" --not-with Pat`; `kit-touch topics`.
- **Settings profiles (1.8.48):** `kit-settings profile save traveling EOD=off QUIET_HOURS=21:00-08:00`, then `kit-settings profile
  on traveling --until 2027-01-15`. It switches back with the first brief after that day.
- **A gap that opens up (1.8.49):** `kit-meetload gap` when a meeting ends early or is canceled; `--at office` when you know where
  you are. Put `@office` or `@home` in a to-do that can only be done there.
- **One week two ways (1.8.49):** `kit-meetload versions --office "Mon,Wed" --change "office Tue,Thu"`, with "- Home to Office: 40"
  under Drives in memory/context/places.md for the commute.
- **Voice memos (1.8.49):** share a memo to MEMO_DIR from the phone (with Voice Memos' transcript on, there's nothing to install),
  then `kit-memo`, and `kit-memo yes M1.2` for the ones you want.
- **The review board's calendar (1.8.49):** `kit-meetprep --board`; dates that aren't on your calendar go in
  memory/context/board-dates.md, like "- 12-Jan-2027 Architecture review board; papers 05-Jan-2027".
- **Mail that pretends to be you (1.8.49):** set IMPOSTER_ADDRESSES first; then `kit-imposter check FILE` for one someone forwards,
  and `kit-imposter warn --to "First Church; Hope Church"` for the drafts.
- **Your day (1.9.1):** `kit-meetload lighter` for a lighter one; `kit-meetload worth ask` after a recurring meeting; `kit-offline
  make tomorrow --file FILE` for a day with no connection.
- **People (1.9.1):** `kit-touch intro "A" "B" --why WHY` asks both first; `kit-touch thanks scan`, then `kit-touch thanks`;
  `kit-handoffs ID brief --done-when "..." --may "..."`; `kit-lent out "THING" --to NAME --back DATE`.
- **The house (1.9.1):** `kit-meals add "MEAL" --needs "1 lb beef; onion"`, `kit-meals plan`, `kit-meals list`; `kit-household` for the
  sitter sheet, the shutoffs, parts, and the inventory. Never a code or a password in any of them.
- **If this computer is lost (1.9.1):** `kit-backup card --passphrase-kept "WHERE"`, print it, and keep it somewhere else.
- **Around a book (1.9.1):** `kit-author names`, `promises`, `stories`, `group`, `declined`, `also`, `listing`, `discuss`, and `press`.
- **Money (1.9.1):** `kit-cooloff buy "THING" --cost N --why WHY`; `kit-expiry cost NAME N`, then `kit-expiry year`; `kit-tradeinsights
  satout` and `exits`.
- **Documents (1.9.1):** `kit-links check FILE --net`; `kit-onepager handout DECK`; `kit-onepager lengths ADR`; `kit-glossary retired add
  "OLD" "CURRENT"`, then `kit-glossary retired FILE`; `kit-patterns lesson DOC`.
- **Decisions and boards (1.9.1):** `kit-wsjf waiting add`, `kit-pbc same`, `kit-readtime agenda FOLDER --meeting DATE`, `kit-revisit dissent`,
  `kit-wins reuse add`, and `kit-oncall gaps`.
- **Kit itself (1.9.1):** `kit-replay slow` after a late brief; `kit-evals changed` when a model moves; `kit-homelab best`.
- **One word (1.9.3):** `kit dates` runs kit-dates, `kit` lists every command, and `kit find WORDS` looks for one. For the Tab key, add the
  lines `kit completion zsh` prints (or bash, or powershell) to your shell's startup file. `kit --json NAME` gives any answer as JSON.
- **Options, everywhere (1.9.3):** `NAME help` is `NAME --help`; an option a command doesn't have stops it before it does anything. Exit
  status 0 is done, 1 is "found something wrong or couldn't", 2 is "wasn't asked right". A date is read one way: 14-Jan-2027, 1/14,
  Friday, next Friday (the one in next week), tomorrow, in 3 days.
- **Runs side by side (1.9.3):** `shared/morning/run-shares` says what each scheduled run writes. For runs of your own, make
  `.install/run-shares` the same way (`myrun: essays`); one that isn't listed goes alone. `kit-tasks follow` shows a run's steps, and
  `kit-tasks stop MODE --yes` ends one cleanly.
- **Which Python (1.9.3, Mac):** `kit-upgrades python` lists them; `kit-upgrades python use PATH` keeps the scheduled runs on one.
- **Undo a session (1.9.3):** `kit-undo session` shows all that the last conversation changed, and `--yes` puts it back; `--run morning`
  does it for a scheduled run.
- **What an update's exit says (1.9.3):** `kit-update --files` ends with 3 when the files are in and Kit's records aren't all in the new shape;
  the same command again takes it up from there.
- **What the brief costs (1.9.3):** `kit-cost sections`, with the setting that turns each part off.
- **Several things at once (1.9.2):** `kit-tasks` says what Kit is doing now; `kit-tasks run "kit-dates" "kit-expiry"` runs several of its
  commands together; `kit-tasks waits` says who waited for whom. Set PARALLEL=off to go back to one at a time.
- **Small ones (1.9.3):** `kit-triage read FILE` for what only has to be read; `kit-meetload projects` for a day of three projects;
  `kit-meetload gap --with "laptop"` (tag a to-do `[needs printer]`); `kit-lent returns add "THING" --to STORE --by DATE`; `kit-meals opened
  "THING"`; `kit-author courtesy` and `signatures`; `kit-diaglint arrows`, `kit-cmdb owners OLD NEW`, `kit-roadmap basis`, `kit-lifecycle
  unused`, `kit-glossary page DRAFT`; and `kit-logs waits`.
- **The inbox (1.9.2):** `kit-triage zero` for a sitting; `kit-triage later "SUBJECT" --until DAY` puts one off until a day, a reply, or a file.
- **Promises and answers (1.9.2):** `kit-cooloff promises` before you send several drafts; `kit-answers keep` for a question you keep
  getting; `kit-threads new "THE REQUEST" --decides WHO` when one is asked in several places.
- **The quarter (1.9.2):** `kit-quarter part "NAME" --words "WORD; WORD"`, `kit-quarter goal "PART" "GOAL"`, then `kit-quarter hours` each week.
- **A book after an edit (1.9.2):** `kit-author ripple`, `concerns`, `outreach`, and `index`.
- **Going live (1.9.2):** `kit-golive ready PROJECT`, `runbooks`, `tabletop`, `clock`, and `windows`; after an incident, `kit-incidents`.
- **Architecture checks (1.9.2):** `kit-interface compare OLD NEW`, `kit-diaglint single` and `flows`, `kit-cmdb diagram`,
  `kit-exceptions forecast`, `kit-comments forecast`, `kit-revisit assumptions`, and `kit-lifecycle retire`.
- **Kit's own upkeep (1.9.2):** `kit-tasks wasted`, `kit-sync-doctor loops`, `kit-retention sweep`, `kit-project pack NAME`.
- **The home page (1.9.0):** `kit-home --open`, then bookmark it. Press / and type; choosing an action copies its command.
- **Undo (1.9.0):** `kit-undo last` shows what putting back Kit's last change would do; add `--yes` to do it.
- **Where a line came from (1.9.0):** `kit-why "a few words from the line"`.
- **Try it first (1.9.0):** `kit-preview week DAYFIT_USABLE_PCT=60` runs a scheduling rule beside yours for a week, and
  `kit-preview prompt --with new-prompt.md` sets two briefs side by side.
- **A targeted update (1.9.0):** `kit-update --files` shows what copying only the changed files would do, and `--apply` does it.
  Your edits are merged or left alone, and `kit-update --files-back` undoes it. Before going back to an older version, run
  `kit-update --losing VERSION`.
- **Where Kit keeps things (1.9.0):** `kit-privacy`, and `kit-privacy declare FOLDER AUDIENCE` for a folder of your own. One declared
  `private` or `care` is closed to texted questions, chats, and other models (1.9.1).
- **Skills and hooks (1.9.0):** the first scan takes the ones you have as they are. After that a new or changed skill is held from
  the unattended runs until `kit-toolwatch approve skills NAME --yes`.
- **See a change before you save it (1.8.49):** `kit-settings look PUBLISH_PERSONAL=off`, or "See what it does first" on the settings
  page's Review step. `kit-settings desks` lists everything that puts a section in the brief.
- **Allow rules nothing uses (1.8.49):** `kit-permissions prune` lists them, `--remove 3,5 --yes` takes some out.
- **Tables that add up (1.8.48):** `kit-tables DOCUMENT.docx` before a cost table goes out.
- **One agenda, two lengths (1.8.48):** a file of lines like "- Choose the vendor ~10m [must] (Dana, Lee)", then
  `kit-meetprep --lengths AGENDA.md`.
- **The latest safe start (1.8.47):** `kit-meetload start "The deck" --due "2027-01-15 17:00" --steps "draft 3h; review wait
  2d; fix 1h"`.
- **Expiry list:** `kit-expiry add NAME --date YYYY-MM-DD --warn 30` for tokens, logins, domains,
  certificates, and renewals; `kit-expiry` lists them soonest first. It looks certificates and domains
  up over the network only with `--live`; the health check and the brief read the saved results.
- **Feedback on your team:** `kit-feedback add-person NAME --role R`, `kit-feedback add NAME TEXT --kind
  praise`, `kit-feedback prep NAME` before a 1:1, `kit-feedback review NAME --from ... --to ...` for a
  review, `kit-feedback thanked NAME --how note` when you've recognized someone, and `kit-feedback
  recognize` for who's due. Owner-only, never committed, exported, or texted.
- **Gifts:** `kit-dates add NAME DATE --action gift`, then `kit-dates gift NAME "idea" --price 60`,
  `kit-dates budget NAME 75 --ship 4`, and `kit-dates bought NAME 1` once you've bought it.
- **Meeting load:** `kit-meetload` (the last two weeks; `--ahead`, `--profile work|personal`, `--ics FILE`
  for a calendar kitcal can't read, `--holds` to draft focus time). It reads the calendar and changes
  nothing.
- **Travel between appointments (1.8.41):** name the places you drive to and the minutes between them in
  `memory/context/places.md` (`## Places`: `- Office: office, 100 Main St`; `## Drives`: `- Office to Riverside
  church: 55`); `kit-meetload travel` flags back-to-back appointments where the gap is shorter than the drive,
  with a remote option or a later start proposed, and the morning brief lists today's and tomorrow's.
  TRAVEL_BUFFER_MIN (10) is added to each drive.
- **A day that fits (1.8.42):** give a to-do an estimate in its text ("~45m", "(2h)"; otherwise DAYFIT_DEFAULT_MIN,
  30) and mark one that can't move "(firm)". When today's to-dos don't fit the open time on your calendar
  (DAYFIT_USABLE_PCT, 75, of it counts as usable), the morning brief proposes what to move; `kit-meetload fit` shows
  the day any time, and `todo due N DATE` moves one. "[unbroken 90m]" (1.8.46) asks for one free stretch that long.
- **Library:** `kit-library add NAME FOLDER --about "TEXT"`, then `kit-library index` and `kit-library
  search WORDS`; `kit-library deliver FILE --kind reports` puts finished work in the output folder
  (Markdown arrives as Word). Mark a collection `"classification": "work"` in `library/collections.json`
  to keep it off the phone mirror and out of texts.
- **Design reviews:** `kit-preread FILE --meeting "TITLE"` before reviewing someone else's design;
  `kit-rehearse FILE --board "NAME"` before defending your own. Both are closed, paid Claude runs that
  Claude Code asks before; `--dry-run` shows what would be sent.
- **The review loop on your own draft:** `kit-review-loop plan PROJECT DRAFT` (the steps, each agent's
  command, the cost), `kit-review-loop run PROJECT DRAFT` (the reviewer, then the red team, threat
  modeler, and standards checker side by side; it asks first, and Claude Code does too, `--yes` for no
  prompt), `kit-review-loop merge PROJECT` (writes `review-decisions-<date>.md`: fill in Decision with
  accept, change, or reject, and a note for each change), then `kit-review-loop feedback PROJECT`
  (writes `feedback-v<next>.md` for the writer). After the writer's next version,
  `kit-review-loop run PROJECT NEXT-DRAFT --only reviewer`. The runs read Kit's folder and the
  library and write only in the project; they get no shell, web, or MCP servers, so the reviewer's
  document QA scripts and `kit-exceptions` are skipped (the notes say so).
- **A second opinion from another model:** add the provider to `models.json` (an API with its URL and the name of
  its credential, a local Ollama, a `command`, or a `manual` website), point the `second-opinion` profile at it, and
  check with `kit-second-opinion status PROJECT DRAFT`, which says what the profile may take and whether that draft
  may go. Then `SECOND_OPINION="on"` (`kit-settings`), and `kit-review-loop run` asks for one beside the four
  reviews; `kit-second-opinion run PROJECT DRAFT` asks on its own. A draft goes only where its data class may (an
  unlabeled draft counts as confidential), the provider's phase must be enabled, and the organization profile must
  allow it; the second opinion never falls back to another provider. Its findings are SO- rows in the decisions
  table, and only what you accept reaches the writer. With a `manual` profile, paste
  `second-opinion/prompt-<date>.md` into the site and bring the answer back with
  `kit-second-opinion import PROJECT FILE`. Each send is in the audit folder's `models-YYYY-MM.jsonl` (kit-audit
  counts them) and in kit-cost. The settings page (`kit-settings ui`) has a Second opinion section: the toggle, the
  profile, what each provider may take, its credential by name, and a form that gives the profile its own provider
  (kind, model, address or command, the credential's name, the highest data class it may take), shown before it's
  saved; `kit-second-opinion set` does the same from the shell. The organization's guardrails (the enabled phase and
  the organization profile) are shown there but never changed.
- **A second opinion from OpenAI, asked for on request:** add a provider `{"kind": "openai", "api": "responses",
  "base_url": "https://api.openai.com/v1", "keychain_entry": "OPENAI_API_KEY", "phase": 2, "max_data_class": ...}` and
  a profile with its `model` and `reasoning_effort` (`low`, `medium`, `high`), a `label` naming it, and
  `billing_fallback` naming a `manual` profile (the ChatGPT website, with `how` saying which model to pick) for when
  the API refuses for billing; set `SECOND_OPINION_PROFILE` to it and `SECOND_OPINION_ASK="on"`. The key goes in the
  Keychain (`security add-generic-password -a "$USER" -s OPENAI_API_KEY -w`, which asks for it), never in a file;
  `kit-second-opinion status` checks it by name. Personal and ministry documents go when their class is within the
  provider's; Kit's confidential folders never do.
- **The model lane:** `"lanes": {"personal": "local", "work": "PROFILE", "compare": "standard"}` in models.json names
  the profile for each audience (`work` only on a computer whose organization approved that gateway; mark its provider
  `"audience": "work"`, and your own hardware's `"audience": "personal"`), and `compare` the profile whose price the
  savings are counted at. `kit-lane status` checks each answers.
- **A second opinion of any document:** `kit-second-opinion check FILE --kind letter` (or `grant`, `sermon`, `book`,
  `general`, `architecture`) asks the same profile, with a prompt for that kind of work, and saves its findings
  beside the document as `<name>.second-opinion-<date>.md` for you to take or leave; nothing changes the document by
  itself. The same gate applies, and Kit's confidential folders (pastoral care, the signature, feedback, personal
  memory, the journal, receipts, the binder, the credit desk and its letters) are never sent. With a `manual` profile,
  `check` writes the prompt beside the document and `--answer FILE` saves what you pasted back.
- **Your how-to site:** `kit-docsite init ~/Documents/Knowledge-Base`, then set `DOCSITE_DIR` to that folder
  (`kit-settings`). Install a build tool yourself, in its own environment, pinned, after checking it for advisories
  (for example `python3 -m venv ~/Claude/Agents/kit/.install/venvs/zensical` and `pip install zensical==0.1.6` in it);
  Kit never installs one. Then `kit-docsite new "How to ..."`, `kit-docsite build`, and `kit-docsite open`.
  `DOCSITE_REFRESH="on"` rebuilds it every morning. Keep project records (IAs, designs, decisions, minutes) out of it.
- **Which commands you use:** `kit-commands usage` counts the Kit commands you ran this month (`--month 2026-11`,
  `--days 30`), from Claude Code's sessions and your terminal's timed history, and lists the ones you haven't used in
  90 days (`--retire-days`), by area, as candidates to retire or merge. Your own commands are counted apart. For the
  terminal to count, zsh needs `setopt EXTENDED_HISTORY` (and bash `HISTTIMEFORMAT`).
- **The Document History row:** after editing a shared document with `kit-inplace begin` and a scratch copy,
  `kit-inplace history-row FILE --from SCRATCH` drafts the row (the next version, today's date in the table's own
  format, you as author, and a summary of what changed against the archive copy) in the table's own columns, to paste
  in before `kit-inplace write`.
- **Home upkeep:** `kit-upkeep init` starts `upkeep.md` in Kit's folder from a starter list (HVAC filter, smoke and CO
  alarms, gutters, the dryer vent, the water heater, seasonal service); change it to fit your home, or
  `kit-upkeep add "Reseal the deck" --every "2 years" --months May`. `kit-upkeep` shows what's due, and
  `kit-upkeep done hvac` records it (checking off its to-do counts too). `UPKEEP="on"` has the morning run add the due
  tasks to your to-dos, and the brief says so.
- **The audio brief:** `kit-audio-brief --script` shows what it would say; `kit-audio-brief --deliver` makes the
  audio and puts it in Kit Output > Other > Audio brief as "Morning brief", which reaches your phone if kit-library's
  mirror is set (an iCloud Drive or OneDrive folder). `AUDIO_BRIEF="on"` makes it every morning right after the brief.
  By default it reads only your personal text; `AUDIO_BRIEF_DETAIL="named"` also names your personal to-dos, dates,
  and renewals. It never says work items or pastoral care. `kit-audio-brief voices` lists the voices for
  `AUDIO_BRIEF_VOICE`; `AUDIO_BRIEF_RATE` is the speed in words per minute.
- **Before a document goes out:** `kit-cover FILE` (the version on the cover, in the properties, the headers, and the
  history; template text left behind), `kit-templatecheck FILE` (a deck against the deck template too), and
  `kit-render FILE` (the PDF and page images in `briefs/render/`, with blank pages and swapped fonts flagged).
  kit-render uses Word or PowerPoint on a Mac (the first time, macOS asks whether Kit may control the app, and
  whether the app you run Kit from may access data from other apps; Kit never grants either, and uses LibreOffice
  when one is refused), Office on Windows, else LibreOffice; it needs Poppler (`pdftoppm`, `pdffonts`). `kit-comments strip FILE --out NEW` writes a copy without the resolved comments.
- **What changed between versions:** `kit-pdfdiff OLD NEW` (Word, PDF, PowerPoint, or Markdown, in any mix; a PDF needs
  `pdftotext`), `--html OUT` for a side-by-side page, `--deck OUT.pptx` for a short deck of the changes on your deck
  template (the Decks line in writing.md; `--plain` for Kit's own); `kit-inplace diff FILE` compares a shared document
  with its archive copy the same way.
- **Words, numbers, and patterns:** `kit-glossary build PROJECT --write` starts `glossary.md` from the project's
  documents, and `kit-glossary check PROJECT` finds terms spelled several ways. `kit-facts library set "Payment SLA
  availability" 99.95 --unit % --source "SLA v3" --write` records a number every project shares, with an expiry a year
  out (`--expires`, `--valid-days`); `FACTS_LIBRARY_BRIEF` lists the ones due in the weekly review. `kit-refarch conform
  GDS` checks a design against its reference architecture. `kit-patterns draft DOC --write` makes a pattern card from
  a signed-off document.
- **Who to ask:** record who actually answered with `kit-questions answer ID "TEXT" --source WHERE --by ROLE
  --project P --write`; `kit-questions map` shows who answers what, and `kit-questions route "QUESTION"` which role to
  ask.
- **Your mail style:** kitmail keeps a private copy of each draft it opens (`KITMAIL_RECORD`, for `EDITS_KEEP_DAYS`).
  Save what you sent as a file, the one kit-awaiting reads (headers, a dashed line, the body; several separated by
  `=== message` lines; kitmail doesn't export sent mail yet), then `kit-edits learn --sent sent.txt` proposes
  lessons; `kit-edits approve L1 --write` adds one to `memory/mail-style.md`, which Kit reads before drafting.
- **Decision journal:** `kit-decision-journal add "TITLE" --chose "..." --option "..." --why "..." --expect "..."
  --confidence 70 --look-back 6m --write` (`--work` for a work decision); the weekly review lists the ones due, and
  `kit-decision-journal review D-001 --outcome "..." --turned-out right --write` records how it went. `stats` compares
  the outcomes with how sure you were. Owner-only, kept out of git, never texted.
- **Session journal:** `kit-sessions` shows what your Claude Code sessions did today (`--date` another day); the
  end-of-day wrap adds a short section and saves the details in `briefs/sessions-DATE.md` (`WRAP_SESSIONS`).
- **Leave and travel:** with `TIMEOFF_AUTO="on"` (the default) the morning run makes the time-off pack when leave or
  travel shows up on your calendar in the next `TIMEOFF_AUTO_DAYS` days; `kit-timeoff auto` shows what it finds. When you're back (`TIMEOFF_BACK`, on), the
  morning brief of your first two working days says what happened while you were away (`kit-timeoff back`), and the
  pack, briefs/back-END.md, has the decisions, what changed hands, and what's still yours.
  Add your own words for leave to `memory/context/timeoff.md` (`Leave words: jury duty, offsite`).
- **Printed patches:** `kit-printpatch print PATCH` (HTML to print from a browser, or `--text`); to bring one back,
  type or scan the pages with their numbers, checks, and notes, then `kit-printpatch rebuild TRANSCRIPT -o PATCH
  --repo DIR`.
- **Before a review:** `kit-meetprep --reviews` lists the design and architecture reviews in the next two weeks with
  each draft's readiness, sign-offs, and cover; `kit-iadrift PROJECT` shows where the GDS has drifted from its IA;
  `kit-questions sync --project P` checks the tracker, the draft's open questions, and the open-questions document
  agree (exit 1 when they don't).
- **Quorum and consent agenda (1.8.46):** list your decision meetings and the roles each needs in
  `memory/context/quorum.md` (`kit-meetprep --help` shows the form), and `kit-meetprep --quorum` says which can't decide
  with who has accepted; a calendar that only counts people can't say, so save the invitation as an .ics file (`--ics`)
  or write the yeses in the file. `kit-signoff consent` drafts a review board's consent agenda from the sign-off
  ledgers.
- **Your own desks and hooks (1.8.46):** `kit-schema extensions` checks them against the shared code they call;
  `--against` a new release's zip or clone checks before you install it, and kit-update does that for you.
- **Asking for help (1.8.46):** `kit-sandbox bundle "WHAT WENT WRONG" --run "kit-x ..." --file PATH --write` zips a
  failure with invented values in place of yours. Look it over before you send it.
- **The brief for a screen reader (1.8.46):** `kit-audio-brief screen` writes briefs/screen/brief-DATE.html, on this
  computer only.
- **Before a document goes out:** `kit-legibility FILE.docx` flags figures whose text prints under 7 pt;
  `kit-glossary insert PROJECT DOC --out NEW.docx` puts the glossary terms DOC uses into a copy; `kit-comments harvest
  PROJECT --write` keeps every comment thread in `comments.md` with your Decision and Reply columns.
- **Before you present:** `kit-notecoach DECK.pptx --minutes 20` reads the speaker notes against the slides and the
  slot.
- **Agents and cost:** the brief linter checks each brief Claude Code gives one of Kit's agents (`BRIEF_LINT`;
  `kit-brieflint log` shows what it flagged); `kit-reportcard` gives each agent's month, and `kit-reportcard mark
  AGENT accepted --write` (or edited, rejected) records your verdict on a draft; `kit-cost tasks` shows what each
  document cost in model use; `kit-coverage --trend` shows Secure by Design month by month.
- **Designs and governance:** `kit-recovery PROJECT` tests the RTO, RPO, and availability against the recovery
  pattern the design describes; `kit-airegister` keeps each AI use case with its tier, data, NIST AI RMF controls,
  and owner (`check` for what's missing or overdue, `suggest ID` for the controls to consider).
- **Fitness functions (1.8.42):** `kit-fitness add "Payments API" "p95 latency" --target "<= 300 ms" --owner
  "Platform team" --every 30`, then `kit-fitness measure FF1 "280 ms"` when you have a figure; `kit-fitness stale`
  lists the ones due a measurement, and the weekly review names them and any that missed the target.
- **Publishing a new version:** `kit-bundle SOURCE --to FOLDER` shows each copy of the document (and its PDF) in the
  folders and what would happen to it; `--yes` writes them all in place through kit-inplace, with archive copies, and
  prints the identity report (`kit-bundle log` keeps what was published).
- **Open questions across projects:** `kit-questions register` lists every open question with its owner, how long it
  has waited, and what it holds up (`--chase` drafts one message per owner role, never sent); `kit-answers propose
  --mail FILE.eml` (or `--text`, `--image`) and `kit-answers harvest --tickets FILE.csv` turn answers into proposed
  closures that `kit-answers apply all --yes` records in the tracker first.
- **Your week and Kit's month:** the weekly review proposes loose ends from your Claude Code sessions
  (`kit-commitments sweep`), and in the first week of each month notes what Kit learned to do (`kit-whatsnew`). With
  a rest day set (`REST_DAY`), texts wait for its end and the weekly review runs after it.
- **Replies and meeting actions:** `kit-heatmap --inbox IN.txt --sent SENT.txt` lists who you owe a reply, by
  person and how long (meeting actions of yours still open count too); `kit-closure list --sent SENT.txt` marks each
  approved meeting action likely done or still open, and `kit-closure close A3 --yes` ticks one after you've checked.
  Set MAIL_INBOX_FILE and MAIL_SENT_FILE in Kit's config to have the weekly review read saved mail.
- **Platforms and timelines:** `kit-depradar` lists the IAs and GDSs that depend on each platform kit-lifecycle
  flags; `kit-timeline PROJECT` tests a draft's dates and durations against working days, holidays, the boards,
  freezes, and your leave (set them up in `memory/context/timeline.md`; `kit-timeline holidays 2027` lists the days off).
- **Peers:** `kit-peer-lessons list` shows the lessons other Kits share (after `kit-team sync`); `accept N --yes` makes
  one yours. `kit-peers --open` sets your numbers beside the team's (a Kit shares its numbers only with pulse in
  Publish, in sharing.md).
- **Your personal side:** `kit-life --open` builds a private page of your personal to-dos, dates, renewals, and your
  own desks (hooks in `.install/life.d/`); LIFE_DASHBOARD="on" rebuilds it with each run.
- **A model on your own hardware:** with LOCAL_FALLBACK="on", when the usage limit or the budget stops the morning run,
  the profile LOCAL_FALLBACK_PROFILE in models.json (a model served on this computer or your network: Ollama, LM
  Studio, vLLM, a llama.cpp server) writes the degraded brief's summary. models.json needs enabled_phase 2 and
  org_profile.non_claude_max_data_class "internal" for it; [work] lines stay out unless LOCAL_FALLBACK_WORK="on".
- **Quieter days and nights:** QUIET_HOURS="22:00-07:00" holds Kit's non-urgent texts overnight and sends them as one
  text after (`kit-restday status` shows the hours); QUIET_DAY="on" has the morning run ask for a short brief when
  nothing changed since the last one (`kit-quietday` says why a day is or isn't quiet).
- **Health over time:** `doctor.py --trend` shows the health score over the last 30 days and what moved it; the
  dashboard draws the line, and the weekly review says how it moved.
- **Your reader team:** `kit-author readers add "NAME" --contact EMAIL` (or `readers import FILE.csv`), `readers
  sent "BOOK" all` when advance copies go out, `readers reviewed "BOOK" NAME` as reviews come in, and `readers ask
  "BOOK"` for drafted review requests (never sent).
- **Print-ready PDFs:** `kit-author printcheck BOOK.pdf --trim 6x9 --paper cream` checks a print interior against
  KDP's and IngramSpark's rules and gives the spine width and cover size; `--cover COVER.pdf` checks the cover too.
- **Audiobook files (1.8.42):** `kit-author audiocheck AUDIOBOOK-FOLDER` checks each MP3 (or WAV master) against
  ACX's audio requirements before you upload; `--write` saves the report in author/audio/. MP3s are decoded with
  ffmpeg when it's installed, else macOS's own afconvert; on Windows without ffmpeg, an MP3's encoding is checked
  and its levels are skipped.
- **Audiobook against the book (1.8.46):** `kit-author chapters "TITLE" FOLDER --file BOOK.docx` checks the files' order
  and names; `kit-author narration "TITLE" TRANSCRIPT.srt --file BOOK.docx` lists what to record again. Kit makes no
  transcript: use one made on your own computer. `kit-author editions` and `kit-author style` cover a new edition's
  changes and a series' style sheet.
- **Studio time (1.8.47):** read a page or two aloud and time it, then `kit-author studio "TITLE" --sample PAGE.txt --took
  4:05 --file BOOK.docx`, with `--retakes 25%`, `--break 10m --every 50m`, and `--session 2h` when they differ.
- **A series on one timeline (1.8.49):** `kit-author bible SERIES scene "The feast" --when "year 20, month 3, day 4" --who Eli --ref
  "Judges 14:10"`, then `kit-author bible SERIES timeline`; `kit-author bible SERIES refs MANUSCRIPT.docx`.
- **Proof corrections (1.8.49):** `kit-author proofs "TITLE" start --file proof1.pdf`, `add "READER" corrections.txt`, start the next
  proof, then `check`.
- **Your own copies and orders (1.8.48):** `kit-author copies "TITLE" ordered 50 --cost 212.40`, `kit-author price --list 14.99
  --pages 240`, `kit-author table "Book fair" --date 2027-02-06 --bring "TITLE=20@15"`, and `kit-author order "TITLE" --to NAME
  --price 18 --shipping 5`. KDP's rates are the published US ones; author/print-rates.json overrides them.
- **Signing books (1.8.47):** `kit-author sign "TITLE" "NAME" --for colleague --length short`, then `--use ID` for the one
  you wrote. `kit-author sign mine add "TEXT"` keeps lines of your own, which come first, and `kit-author sign "TITLE" card`
  saves a page for your phone that needs no connection. The people it can be for: reader, buyer, colleague, friend,
  family, gift, birthday, church, minister, early, young, hard, and host.
- **New connector tools:** `kit-toolwatch scan` lists your MCP servers' tools (the weekly run does it); a new tool that
  writes is held from the scheduled runs until `kit-toolwatch approve SERVER TOOL --yes`.
- **The handbook's pages (1.9.5):** KIT.md is read in every session, so what belongs to one kind of work is in `desks/`. If your KIT.md is
  your own, `kit-commands handbook` shows what would move and what it saves, and `kit-commands handbook --yes` moves it, word for word.
- **Looking after Kit (1.9.5):** `kit-tasks life` (one run from due to done), `kit-tasks missed`, `kit-storage leftovers`, `kit-commands
  examples`, `kit-commands slow`, and `kit-permissions tidy`, which only suggests.
- **What Kit has noted (1.9.5):** `kit-facts mine` lists it, the oldest first; `kit-facts mine ID "WHAT IT SHOULD SAY"` fixes a note, and
  `kit-facts mine ID --cross-out` takes it out. `kit-sections unread` lists sections with no sign you used them.
- **Publishing a release (maintainers):** `kit-release VERSION --publish` cuts, scans, pushes the branch, and only
  then the tag and the GitHub release; RELEASE_SCAN_CMD and RELEASE_PUSH_CMD use your own scan and push. `--sign`
  (with RELEASE_SIGN) or `--sign-with HOW` signs the zip with any certificate you have, `pem:CERT,KEY`, `p12:FILE`,
  `keychain:NAME`, or `windows:THUMBPRINT`, and the release carries the signature. A publish that stops part way
  (an upload that failed, say) is finished by running `kit-release VERSION --publish-only` again: it checks the
  remote, does only the missing steps, and the branch, the tag, and the release always go to the same repository
  (1.8.41). RELEASE_SCAN_CMD and RELEASE_PUSH_CMD work with origin only. RELEASE_CHECKS="wait" holds the tag and the
  release until GitHub's checks on the commit pass (1.8.47).
  `kit-release check` tries what's committed in a clean copy first, the way GitHub does, and `kit-release VERSION --check
  --publish` cuts nothing when it doesn't pass (1.9.4).
- **Vendor evaluations:** `kit-vendors new SLUG --title T --vendors "A, B"`, `kit-vendors questions SLUG
  --csv FILE` (for you to send), `kit-vendors import SLUG VENDOR FILE`, `kit-vendors score ...`, and
  `kit-vendors show SLUG`. Nothing is sent to a vendor.

## 8. Connectors

Kit reads outside systems through MCP servers you add to Claude Code (`claude mcp add ...`; see
Claude Code's docs). Then:

1. List each server in `memory/context/connector-guard.json` under `allowed_servers`, with the read
   tools in `allow_tools` and anything that writes in `deny_tools`.
2. Set each server's credential as an environment variable, or an entry in the Keychain (Credential
   Manager on Windows); record only its **name** (optionally under `credential_env` in
   `connector-guard.json`). Never write a value into a file.
3. Run `kit-connect test`. It checks each server is allowed, that each credential it names is in the
   environment or the Keychain or Credential Manager (by name only), and Claude Code's own health check.
4. Optionally pick one cheap read-only tool per server under `probe_tools`, then
   `kit-connect test --read` makes one read call per server as the gateway agent, under the guard
   (a few cents each). The connector guard's audit log decides the result: a logged call with no
   error passes even if the run's own answer is cut short.
5. Check a filtered search returns a plausible count before you trust it. Some systems (ServiceNow
   among them) silently ignore a filter on a field name they don't recognise and return the whole
   table; a reference field can also hold a different type than its name suggests. Look up one
   record's fields first, then scope by the fields it actually has.

The health check (`doctor.py`) looks credentials up the same way, and warns about one it finds in neither place.

### Tokens in the Keychain for any server (kit-mcp-env)

Most MCP servers read their token from an environment variable. `kit-mcp-env` lets that variable come from
the Keychain (Credential Manager on Windows), the way `kit-ppmx` gets `PPMX_TOKEN`: it reads the entry as
the server starts and puts the value in that server's environment only, so neither the MCP configuration,
your shell profile, nor Kit's config holds it, and scheduled runs find it too. For Jira and Confluence
through mcp-atlassian on Server or Data Center, for example:

1. **TLS checking on first.** A token should never travel over a connection that isn't checked. Remove
   any setting that turns checking off (`JIRA_SSL_VERIFY=false`, `CONFLUENCE_SSL_VERIFY=false`,
   `NODE_TLS_REJECT_UNAUTHORIZED=0`), and if your company's certificates need its own CA bundle, name it:
   `REQUESTS_CA_BUNDLE` for Python servers such as mcp-atlassian, `NODE_EXTRA_CA_CERTS` for Node servers
   (the hardening checklist in `docs/CONNECTIVITY.md`).
2. **The tokens.** Store each under the name of the variable the server reads; each command asks for the
   value, so it never lands in your shell history:

   ```bash
   security add-generic-password -s JIRA_PERSONAL_TOKEN -a "$USER" -w          # macOS: the Keychain
   security add-generic-password -s CONFLUENCE_PERSONAL_TOKEN -a "$USER" -w
   ```

   ```powershell
   cmdkey /generic:JIRA_PERSONAL_TOKEN /user:kit /pass                          # Windows: Credential Manager
   cmdkey /generic:CONFLUENCE_PERSONAL_TOKEN /user:kit /pass
   ```
3. **The server.** Remove the old entry (`claude mcp remove atlassian`, and with it any token it held),
   then add it back through `kit-mcp-env`: the variable names before the second `--`, the server's own
   command after it, pinned to a version you've reviewed:

   ```bash
   claude mcp add --scope user atlassian --env JIRA_URL=https://jira.example.com \
     --env CONFLUENCE_URL=https://wiki.example.com --env REQUESTS_CA_BUNDLE=/path/to/ca-bundle.pem -- \
     python3 ~/Claude/Agents/kit/.install/shared/bin/kit-mcp-env JIRA_PERSONAL_TOKEN CONFLUENCE_PERSONAL_TOKEN \
     -- uvx mcp-atlassian@<version>
   ```

   On Windows, use the full paths to `python.exe` and to `kit-mcp-env` under `%USERPROFILE%`.
4. **Check.** `kit-mcp-env --check JIRA_PERSONAL_TOKEN CONFLUENCE_PERSONAL_TOKEN` says where each one is,
   by name only. Add `"credential_env": {"atlassian": ["JIRA_PERSONAL_TOKEN", "CONFLUENCE_PERSONAL_TOKEN"]}`
   to `connector-guard.json`, then run `kit-connect test`.

When a token can't be found, the server doesn't start and `claude mcp list` shows it failed; Claude Code's
MCP log has `kit-mcp-env`'s note naming the entry to store. `NAME=ENTRY` reads an entry with another name,
but then `kit-connect` can't find it by the variable's name.

The health check, and so the morning brief, looks at how each user-scope server in `~/.claude.json` starts,
without starting it, and warns by server name only: **MCP credentials** (a `kit-mcp-env` credential, in the
entry or in a launcher script it runs, that's neither set nor in the Keychain or Credential Manager, looked
up by entry name, never read), **MCP TLS checking** (`NODE_TLS_REJECT_UNAUTHORIZED=0` or an `SSL_VERIFY` of
false in the entry's `env`, its arguments, or its launcher), **MCP versions** (`npx` with `@latest`, a tag,
or no version), and **MCP launchers** (a launcher script the entry names that isn't there). A launcher is
any `.sh`, `.ps1`, `.cmd`, or `.bat` file in the entry's command line, such as
`~/.mcp-servers/launchers/NAME.sh` running `kit-mcp-env NAME=ENTRY -- node --use-system-ca ...`. Files
passed with `--env-file` aren't opened: they hold tokens.

### PPM Express (kit-ppmx)

Kit ships its own PPM Express connector, `kit-ppmx`: an MCP server that reads portfolios, programs,
projects, tasks, key dates, deliverables, ideas, challenges, and resources, and creates and updates them
(PPM Express's API has no delete). It runs on your computer, macOS or Windows, for Claude Code and Claude
Desktop, with your own personal access token. `kit-ppmx setup` prints these steps with this computer's
paths filled in, and changes nothing.

Version 0.3.0 was confirmed against the live API on 02-Nov-2026: the endpoint paths against PPM
Express's OpenAPI description, and the reads, response shapes, and field names against a live tenant
(read-only). The writes follow the description and are tested against the fake server. Person filters
take part of a name or `"me"` (your token's user); `list_my_work` gathers your tasks and deliverables
across projects, bounded by `PPMX_WORK_MAX_PROJECTS` and `PPMX_WORK_SECONDS`. PPM Express's `/me` gives
no name, so set `PPMX_MY_NAME` in Kit's config to your name as PPM Express shows it for an exact `"me"`
match. `shared/ppmx/README.md` has the details.

1. **A token.** In PPM Express > Automation, create a personal access token: read scopes to look, and
   write scopes (such as Write Projects) if Kit should make the changes you approve. Store it where only
   you can read it; each command asks for the token, so it never lands in your shell history:

   ```bash
   security add-generic-password -s PPMX_TOKEN -a "$USER" -w     # macOS: the Keychain
   ```

   ```powershell
   cmdkey /generic:PPMX_TOKEN /user:kit /pass                    # Windows: Credential Manager
   ```

   An environment variable `PPMX_TOKEN` works too, but Claude Desktop doesn't see variables set in a
   terminal.
2. **The address.** In Kit's config (`~/Claude/Agents/kit/.install/shared/morning/config`), add your
   tenant's API address from PPM Express > Automation:

   ```bash
   PPMX_BASE_URL="https://<host>/@<tenant>/v1.0"
   ```

   Changes are on. `PPMX_WRITES="off"` on another line makes the connector read-only.
3. **Claude Code.** Add the server for your user (`kit-ppmx setup` prints the line with your Python and
   path):

   ```bash
   claude mcp add --scope user ppmx --env PYTHONUTF8=1 -- python3 ~/Claude/Agents/kit/.install/shared/bin/kit-ppmx serve
   ```

   On Windows, use the full path to `python.exe` and to `kit-ppmx` under `%USERPROFILE%`.
4. **Claude Desktop** (optional). Run `kit-ppmx desktop`: it adds the same server to Desktop's config
   (`~/Library/Application Support/Claude/claude_desktop_config.json` on a Mac,
   `%APPDATA%\Claude\claude_desktop_config.json` on Windows) after saving a copy of it, keeping every
   other server. Quit and reopen Desktop. `kit-ppmx desktop --remove` takes it out again.
5. **Kit's agents.** So Kit's agents can read PPM Express through the gateway, add `ppmx` to
   `allowed_servers` in `memory/context/connector-guard.json`, with `"credential_env": {"ppmx":
   ["PPMX_TOKEN"]}` and `"probe_tools": {"ppmx": "mcp__ppmx__get_current_user"}`, and list PPM Express
   under Systems in `connectors.md`. The guard never lets an agent make a change.
6. **Check:** `kit-ppmx check` (who the token belongs to, its scopes, whether it can make changes, when it
   expires), then `kit-connect test ppmx`.
7. **The Monday pulse** (optional). Set `PPMX_PULSE="on"` in Kit's config, and `PPMX_PULSE_SCOPE` to
   `mine` or to portfolio names if you don't want every project your token sees. The first Monday saves a
   snapshot; from the second on, the brief says what changed. `kit-ppmx pulse` shows it any time.
8. **Meeting actions** (optional). After the meeting scribe writes minutes, `kit-ppmx actions MINUTES.md`
   proposes a PPM Express task for each action. If an action's project isn't matched, `kit-ppmx actions map
   SLUG "PROJECT NAME"` remembers it (in `memory/context/ppmx-projects.json`). Kit makes each proposal only
   on your yes, one at a time (the whole command `kit-ppmx actions show` prints, with the list and the proposal's mark), and Claude Code asks before each.

How changes stay yours: in Claude Code, Kit's permission rules make every `create_` and `update_` tool ask
you first, even if you allow the rest of the server, and a scheduled run can't answer, so it never makes a
change. Claude Desktop asks before each tool runs unless you tell it to always allow one; leave the
`create_` and `update_` tools on asking. Before a change, Claude says what it will create or change. Every
call, from either app, is recorded without its values in Kit's audit folder (`ppmx-YYYY-MM.jsonl`).
Rerun Kit's installer after an update so Claude Code picks up new rules.

For a team, the same server also runs as a service on OpenShift: `shared/ppmx/openshift/INSTALL.md`.

## 9. Model routing

`~/Claude/Agents/kit/models.json` maps agents and scheduled runs to profiles: `deep` (Opus, the
default), `standard` (Sonnet), `fast` (Haiku), and `local`. A file in `models/<agent>.json`
overrides it for one agent.

```bash
kit-models                 # effective model per agent and run, and where it came from
kit-models check           # validate the config
kit-models apply --dry-run # show what would change
kit-models apply           # write each agent's model line and the runs' models.env
python3 ~/Claude/Agents/kit/.install/shared/doctor.py --fix-agents
```

`"enabled_phase": 1` keeps everything on Claude. With `2`, `kit-delegate` and `kit-run` may also
reach the other providers in `models.json` (an OpenAI-compatible API, or a local model through
Ollama or LM Studio), each limited by `max_data_class` and `org_profile.non_claude_max_data_class`.
Direct calls need the provider's credential by name (`credential_env` or `keychain_entry`); direct
Anthropic calls need `ANTHROPIC_API_KEY`, separate from Claude Code's sign-in. Move an agent to a
cheaper profile only after `kit-evals --live <agent> --profile <profile> --yes` passes. To compare the
profiles on an agent's own cases first, `kit-evals compare <agent>` shows which may run them and the estimated cost,
and `--yes` runs them side by side: what each missed, whether its answers were usable, its time, and its cost
(1.8.42).

## 10. Sharing between Kits

1. In `memory/context/sharing.md`, set **Kit id** (not your name), **Owner role**, **Publish** (the
   record types), and **Shared root** (a folder every Kit can reach).
2. Check `sharing-policy.json`: allowed transports and roots, blocked folders, the classification
   ceiling, and whether confidential records may ever leave (default: never).
3. Publish and read:

```bash
python3 ~/Claude/Agents/kit/.install/shared/bin/kit-publish --dry-run
python3 ~/Claude/Agents/kit/.install/shared/bin/kit-publish
kit-team sync
kit-team status
```

Messages: `kit-team send --to <kit id> --subject "..." --body-file note.txt` writes a draft and sends
only after your yes at the keyboard; `kit-team inbox` and `kit-team ack <id>` read and acknowledge.
The SQL transport (`Transport: sql`, `sharing-db.json`) is tested on MySQL and PostgreSQL; SQL Server
is untested. Store the database password in a Keychain entry (`security add-generic-password -s
kit-sharing-db -a <db user> -w`), name it in `sharing-db.json` with the host, port, database, and
user, install the driver (`PyMySQL`), add `sql` to the policy's allowed transports, and run
`kit-team db-init`. See `shared/sql/README.md`.

Team views read only the local cache: `kit-team load` shows open demands, IAs, GDSs, and POCs per Kit
by owner role (the demand register's optional Kind, Stage, and Opened columns feed it; without Kind,
IA-, GDS-, and POC- number prefixes decide), and `kit-team experts <topic>` ranks Kits by the evidence
they've shared. To share your declared topics, list them in `memory/context/expertise.md` and add
`expertise` to **Publish**.

### Sharing Kit content as plugins

```bash
kit-plugin build team-kit --agents poc-lead,lab-planner --templates poc-charter-template \
  --lessons my-lesson --marketplace ./marketplace
kit-plugin check ./marketplace          # manifests, public denylist, credential scan, review gate
kit-plugin list --marketplace ./marketplace
```

Fill in each plugin's `REVIEW.md` (hooks, scripts, `bin/`, and servers need a recorded human review;
only lessons marked `share: team` are packed), commit to a branch of an internal git repo, and merge
after a second reviewer. Teammates add it with `claude plugin marketplace add <repo URL>` and
`claude plugin install <plugin>@<marketplace>`; `claude plugin validate <dir>` is a useful second
check. `kit-plugin` never pushes or publishes.

## 11. Updating

```bash
kit-update              # fetch GitHub and show new commits and files; changes nothing
kit-update --apply      # back up, move the clone onto GitHub's main, rerun the installer
kit-update --reinstall  # rerun the installer even when the install matches the clone
kit-version --check     # installed version vs GitHub
```

When the clone is already up to date with GitHub but the install isn't from its commit (the clone
moved without the installer, after a `git pull`, say), `kit-update` says so and
`--apply` reruns the installer without moving the clone. `kit-update` stops if your clone has
uncommitted work or commits GitHub doesn't have, except when GitHub already applied your patch: one of
its commits has the same files, or differs only in binary files both have (the Word and PDF documents
rebuilt on publishing), which it names; your versions stay on the backup branch. After an update, the
next brief adds "What changed in Kit" once. Rerun `doctor.py --fix-agents` if agents changed.

### Updating from a zip

For an install with no git clone (you received Kit as a zip):

```bash
kit-update --zip KIT-1.7.0-abc1234.zip                      # check it and show what changes; changes nothing
kit-update --zip KIT-1.7.0-abc1234.zip --sha256 <published>  # the same, and check the published SHA-256
kit-update --zip KIT-1.7.0-abc1234.zip --apply               # install it (asks first; --yes skips that)
kit-update --zip KIT-1.7.0-abc1234.zip --sig KIT-1.7.0-abc1234.zip.sig  # check its signature too (default: FILE.sig)
```

When a release is signed (`kit-sign`, 1.8.32), the signature is checked before the zip is unpacked: one that
doesn't verify refuses the zip. Trust a signer by its certificate's SHA-256 fingerprint (`kit-sign fingerprint CERT`, into
`RELEASE_SIGNERS`) or a CA bundle (`RELEASE_CA`); with `RELEASE_REQUIRE_SIGNATURE="on"`, an unsigned zip or a
signer you don't trust is refused too.

Without `--apply`, `kit-update` checks the zip, extracts it into a new temporary folder, and deletes
that folder afterward; it runs nothing from the zip and changes nothing in the install. It prints the
zip's SHA-256, its version and commit (from the zip comment; it says so when there's none), the
installed version and commit, whether the zip is newer, the same, or older, the CHANGELOG entries in
between, and how many files are added or changed against the installed copy, with the main ones.

It refuses the zip, changing nothing, when an entry has an absolute path, a `..` part, a drive letter,
a backslash, or a name Windows can't hold; when it holds a symbolic link, a device, or another special
file, or an encrypted entry; when there isn't exactly one top-level folder; when it's over 200 MB
uncompressed or 20,000 entries; when VERSION, `kit/`, `shared/`, or the installers are missing; or
when `--sha256` doesn't match. An older zip needs `--allow-downgrade`; the same version has nothing to
do unless you add `--reinstall` (with `--zip`, `--reinstall` doesn't imply `--apply`).

`--apply` keeps the release in `~/Claude/Agents/kit/.install/releases/<version>-<commit>/` (the last
three; older ones are deleted, only from that folder), runs that copy's installer
(`platform/mac/install.sh`, or `platform/windows/install.ps1` on Windows) with your name from the
existing settings as `KIT_OWNER`, and records in `.install/VERSION.json` that the install came from
the zip: its file name, SHA-256, and commit (`kit-version` shows them). Nothing is fetched from the
network.

To roll back, rerun an earlier release's installer, which `kit-update` prints, for example
`bash ~/Claude/Agents/kit/.install/releases/1.6.3-9488927/platform/mac/install.sh`, or install the
earlier zip with `kit-update --zip FILE --apply --allow-downgrade`.

If you also have a git clone, `--zip` leaves it as it is and warns that it now differs from the
install. `kit-update` without `--zip` then reports the install as newer than, or different from, the
clone and won't install the clone over it unless you pass `--reinstall`; if GitHub has moved on but is
still behind the zip, `--apply` moves the clone and skips the installer.

## 12. Backup and restore

```bash
kit-backup                                   # checked archive of Kit's folder and history
kit-backup list
kit-backup verify
kit-backup restore <archive> --to <empty folder>
```

Choose where backups go with `BACKUP_DIR` (any local folder, a network share, or a synced folder),
or `kit-backup --dir DIR` for one run. Pick a location that survives losing the computer.

To encrypt them, create the passphrase yourself (Kit never creates, stores, or shows it):

```bash
security add-generic-password -s kit-backup -a "$USER" -w     # asks for the passphrase (macOS)
```

then set `BACKUP_ENCRYPT="on"` and `BACKUP_KEY_KEYCHAIN="kit-backup"` in the config. On Windows, put
the passphrase in an environment variable and set `BACKUP_KEY_ENV` to that variable's name; encryption
uses `openssl`, which Git for Windows includes (`C:\Program Files\Git\usr\bin`; put it on the PATH, or
install OpenSSL). Keep the passphrase somewhere else as well: without it an encrypted backup can't be restored. `kit-backup
--encrypt` or `--no-encrypt` overrides the setting for one run. An unencrypted backup is refused
outside your home folder or in a synced or shared folder unless you pass `--allow-plain`, because
backups hold your personal notes.

A backup you've never restored is a hope. `kit-backup rehearse` restores the newest one into a throwaway folder,
checks what came back against your Kit (the files, the open to-dos, every ledger, the history), and deletes the folder
(1.8.42); the backup job does it every BACKUP_REHEARSE_DAYS (30), and the weekly review says how it went.

### Audit evidence

```bash
kit-audit-export --from 2026-01-01 --to 2026-01-31 --zip      # default: the last 30 days, next to Kit
```

The pack holds the connector audit log for the range, `kit-audit` outputs, approvals, the guard and
sharing policies, permission lists (allow, ask, deny only), each agent's tools and model, the version,
the health check, and a SHA-256 manifest. It's scanned for credential-like text before it's kept, and
never includes personal notes, briefs, mail, or library documents.

## 13. Pausing

```bash
kit-pause "audit in progress"   # no scheduled run starts; every connector call is denied
kit-pause status
kit-pause resume
kit-pause "incident" --hard     # also unload the launchd jobs (shows the commands; needs --yes)
```

## 14. Uninstalling

```bash
bash ~/Claude/Agents/kit/.install/platform/mac/uninstall.sh
```

This removes Kit's line from `~/.claude/CLAUDE.md` and exactly the settings entries the installer
added (backing both up). Kit's own folder is left alone; delete it yourself if you want it gone.
Unload any launchd jobs first (`launchctl bootout gui/$(id -u)/com.$USER.kit.<job>`). On Windows,
run `platform\windows\uninstall.ps1` and `unregister-tasks.ps1`. To reinstall later, run
`bash ~/Claude/Agents/kit/.install/platform/mac/install.sh`.

## 15. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `/context` doesn't list KIT.md | The import line is missing; rerun the installer |
| "Kit's staff installed: out of date" | Run `doctor.py --fix-agents` |
| "Connector guard hooks" fails, or the installer stops at the guard check | "a write would go through": the agent runs the guard with Python directly and that Python can't start (on Windows, often the Microsoft Store's `python3` stub). Copy Kit's current agents (`doctor.py --fix-agents`); for an agent you edited, copy its `hooks:` block from `.install/kit/agents/`. "the guard can't run": `kit-hook` found no Python 3.8 or newer; install one so `python3`, `py -3`, or `python` runs it, or set `KIT_PYTHON` to its full path (in your environment, or in the `env` block of `~/.claude/settings.json`). Then rerun the installer or `doctor.py` |
| "Models: N agents don't match" | Run `kit-models apply`, then `--fix-agents` |
| "Scheduled X run: not loaded" | `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.$USER.kit.X.plist` |
| "Recent runs: ... run didn't finish" | Read that day's log. A later successful run of the same kind clears it. |
| A run "hit its time limit" (exit 142) | Raise `RUN_TIMEOUT` (morning and every other run), `RUN_TIMEOUT_WEEKLY`, or `RUN_TIMEOUT_WORKLIST` in the config, or trim the run. The end-of-day wrap uses `RUN_TIMEOUT` only with `EOD_MODEL="on"`; otherwise `RUN_TIMEOUT_EOD` (300 s) limits `kit-wrap` |
| "KitMessages needs Full Disk Access" | Allow KitMessages.app in System Settings > Privacy & Security > Full Disk Access (again after a rebuild) |
| `kit-library` says it needs folder permission | Build KitLibrary.app (`platform/mac/library/build.sh`) and allow it under Files and Folders |
| "waiting for another run (MODE) to finish" in the log | The lock is working; a run that died leaves a lock that's cleared automatically |
| "waiting: the lock guard (logs/.run.lock.guard) is held", or a skip because "its lock couldn't be checked" | Each run holds the guard only for the moment it takes to look at the lock, and the system drops it when a process ends, so a process is stuck holding it: find it (`lsof ~/Claude/Agents/kit/.install/logs/.run.lock.guard` on the Mac; Resource Monitor's handle search on Windows) and end it |
| "its lock guard can't work (this zsh ... can't load zsh/system)" in a skip notice or a degraded brief | The Mac runner takes its lock under `zsystem flock` and doesn't run without it. The health check's Run lock guard line says the same. Check that `/bin/zsh` is Apple's (`/bin/zsh --version`) and that `~/.zshenv` doesn't change `module_path`; `/bin/zsh -c 'zmodload zsh/system && zsystem supports flock'` should print nothing and succeed |
| "Kit · Skipped: the X run didn't start because another run (Y) was still going" | Kit never runs two at once. Y ran past `RUN_LOCK_WAIT`; the next scheduled X runs as usual (the morning brief came from Kit's files). If it keeps happening, move one job's time or raise `RUN_LOCK_WAIT` |
| "its permission list couldn't be built (kit_permissions.py)" | The run didn't start: `.install/shared/kit_permissions.py` is missing or failed (its error is in that day's log). Rerun the installer, or `kit-update` |
| Calendar and mail marked stale, AppleEvent error -1712 | Outlook didn't answer; restart Outlook. `kit-outlook` retries before each run. |
| A tool "needed approval" in an unattended run | Add it to `ALLOW_TOOLS`, `ALLOW_TOOLS_WEEKLY`, or `ALLOW_TOOLS_<MODE>`. If `kit-permissions explain MODE` lists it as denied, the run's own list must declare it (a folder the run writes, or the command); Kit's instructions, memory, and settings are never open to a run |
| "Setup paths: FILE FIELD: doesn't start with a backticked path" | Put the path first on the field's line (`- **Field:** \`path\` ...`): the tools read only a value that starts with it, so the line reads as not set. "starts with the placeholder": replace `<library root>/...` with the real path, relative to the library root or in full |
| "Configuration files: N problem(s): ..." | `kit-schema check` lists each with its file and line. "isn't a setting Kit knows (did you mean X?)": a misspelled key, which Kit reads as not set; fix its name. "...; if a tool of your own reads it, add it to .install/schema.d/": declare the key there (shared/schema/README.md shows how). "has spaces but no quotes" or "has a comment after the value": write `KEY="value"` with any comment on its own line. A JSON file "isn't valid JSON (line N)" or "isn't a key it takes": fix it there; `kit-schema show NAME` lists what each file takes |
| `kitmail` says "no mail read" or `kitcal` "no calendar read" | The list of accounts (`.install/mail/config.json`) or calendars (`.install/calendar/config.json`) Kit must never read can't be read as its schema says, so nothing is read until it's fixed. The message, and the health check's Configuration files line, name the problem; the file must be `{"exclude": ["name or address", ...]}` (the calendar's may also give `"default"` and `"secondary"`) |
| A tool's output shows `<untrusted-text-...>` tags | Kit marks outside text that way when a program or a model reads the output, not at a terminal; `KIT_UNTRUSTED_TAGS=off` in the environment prints it plain, `on` tags it at a terminal too. In a prompt the tags are what tell the model where outside text starts and ends |
| "MCP credentials: SERVER: a credential kit-mcp-env starts it with is neither set nor in the Keychain" | The server won't start. `kit-mcp-env --check NAME=ENTRY` (the names in its launcher or entry) says which; store it with the command it prints |
| "MCP TLS checking: turned off for SERVER" | Remove `NODE_TLS_REJECT_UNAUTHORIZED=0` or `..._SSL_VERIFY=false` from the entry or its launcher; for a company CA, run node with `--use-system-ca` or name the bundle (`NODE_EXTRA_CA_CERTS`, `REQUESTS_CA_BUNDLE`) |
| "MCP versions: npx runs an unpinned package" | Pin the package to a reviewed version with no known advisories (`npx -y pkg@1.2.3`) in `~/.claude.json` |
| "Connector credentials: missing by name" | The name in `credential_env` is neither a variable that's set nor a Keychain (Credential Manager) entry: set the variable or store the entry under that name; `kit-connect test` confirms |
| "Direct model calls: no credential found" | Only matters with `enabled_phase` 2: set the provider's credential variable |
| "Kit version: the repo clone is at ..." | Rerun the installer, or `kit-update --apply` |
| "Kit is paused" banner | `kit-pause resume` |
| Sync conflict copies in the shared folder | Ignored and reported by `kit-team warnings`; delete them in the sync client |
| A brief marked "Degraded brief" | No model run that morning: the log says why (budget stop, failure, time limit) |
| `kit-backup` refuses a plain backup | The folder is outside home or synced/shared: encrypt, or pass `--allow-plain` deliberately |
| `kit-backup verify` fails on an encrypted backup | Wrong passphrase source, or the file changed; nothing is restored |
| The weekly review says a restore rehearsal FAILED | `kit-backup rehearse` again names what didn't come back (a ledger that doesn't read, the history, the to-do list); `kit-backup verify` checks the archive itself. Nothing in your Kit was touched |
| A setting seems to be ignored | `kit-config inspect KEY` shows the value the scheduled runs, your terminal, and Claude Code each use, and where it came from (the config file, an environment variable, or the default); an environment variable or a misspelled key is the usual cause |
| A brief hook makes the brief late, or its section is missing | `kit-hooks` shows each hook's start-up and run time and how its runs ended; `kit-hooks isolate NAME --yes` runs a slow one on its own while the brief keeps its last good result, and `kit-hooks restore NAME --yes` brings it back |
| `kit-backup restore` says "the archive names files outside the restore, so nothing was restored", or "unsafe entry in archive" | The archive isn't one Kit made, or it was changed: a path in it would land outside the folder you're restoring to. Nothing was written. Restore from another backup |
| `kit-publish` stops: "Classification in memory/context/sharing.md is '...': it must be internal or confidential" | Write one of the two exactly (`- **Classification:** internal.`); nothing was written |
| `kit-publish`: "blocked ... its classification '...' isn't internal or confidential" | The record's own `classification:` tag isn't one Kit knows, so it isn't shared and an earlier copy was withdrawn. Change the tag to internal or confidential |
| `kit-awaiting` finds no sent messages | Your mail tool needs sent-items commands |
| `kit-holds` skips a block | It clashed with a busy event or fell outside working hours; holds are never moved |
| `kit-plugin check` fails | Fix the listed manifest, denylist, credential, or lesson issue, or record the review in REVIEW.md |
| The log shows "retrying <mode> after transient failure" | Auto-retry at work. A second failure falls back to the degraded brief (morning) or a failure notice. |
| "Run reliability" warning in the health check | Run `kit-reliability` for the detail by run type (failures, time-outs, slow runs, no recent success) |

Still stuck: run `doctor.py`, check the day's log in `.install/logs/`, and ask Kit to explain.
