# Kit dependencies

What Kit, its shared tools, and each agent on its staff need to work, on macOS and Windows, and
what happens when something is missing. Paths use `~` for your home folder. Setup files are in
`~/Claude/Agents/kit/memory/context/` once Kit is installed (templates in `kit/memory/context/`).

Support levels used below:

- **Supported**: built and used on that platform.
- **Tested in CI**: run for real on GitHub's runners for that platform (Windows: Windows PowerShell
  5.1 and PowerShell 7), but not yet on a real machine in daily use.
- **Untested adapter**: an adapter exists for that platform but hasn't been run on it yet.
- **Not supported**: no adapter; the feature is skipped or unavailable.
- **Same code**: pure Python or a Claude Code feature with no platform-specific part; expected
  to work; exercised on macOS, and on Windows where the CI suites cover it.

For installing and configuring, see INSTALL.md; for how the pieces fit, see DESIGN.md.

## 1. Platform requirements

### Both platforms

| Requirement | Why | Notes |
|---|---|---|
| Claude Code (`claude` on the PATH) | Kit and its staff run inside it; subagents, hooks, skills, and MCP connectors are Claude Code features | The installer warns but continues if `claude` isn't on the PATH yet |
| Python 3.8 or newer | The installer (`kit_setup.py`), every shared tool, and the connector guard hook | Standard library only, except the optional extras in section 4 |
| git | Kit's private local history (`~/Claude/Agents/kit/.git`), `protect_folder.py` (adds its file to a repo's ignore list), the health check's history age | Kit's own repo must never get a remote |
| A Claude Code account with subagent support | The 33 agents in `kit/agents/` | The installer copies them into `~/.claude/agents/` (`doctor.py --fix-agents` does it again) |

### Kit's command-line tools

| Tool | Needs | Platforms | If missing or failing |
|---|---|---|---|
| `kit-pause` | Python 3.8 | Same code; `--hard` is macOS launchd only (Windows: disable the tasks in Task Scheduler) | No kill switch; stop jobs by hand |
| `kit-backup` | Python 3.8, git; for `offsite`, a folder that isn't only on this disk (BACKUP_OFFSITE_DIR); for `rehearse` (1.8.42), room in the temporary folder for one restored copy of Kit, deleted after; for `gone` (1.10), macOS's `tmutil`, to ask Time Machine for its newest backup | Same code; permissions set on macOS only | No backups; BACKUP_DIR unset means a folder next to Kit, which doesn't survive a lost computer; no off-computer copy unless BACKUP_OFFSITE is on |
| `kit-retention` | Python 3.8 | Same code | Everything is kept (the default anyway) |
| `kit-outlook` | `osascript`, `pgrep`, classic Outlook | macOS; reports "skipped" elsewhere | run.sh skips the check; calendar and mail fail the old way |
| `kit-team` | Python 3.8 (sqlite3 is in the standard library); for Transport sql (MySQL with PyMySQL and PostgreSQL with psycopg 3 tested; SQL Server UNTESTED), the dialect's driver: psycopg 3, pyodbc (with ODBC Driver 18) or pymssql, PyMySQL or mysql-connector-python | Same code; owner-only permissions on macOS only | No team view; kit-publish still writes records |
| `kit-precedent` | Python 3.8 | Same code | The precedent finder searches the indexes by hand |
| `kit-cost` | Python 3.8; Claude Code with `--output-format json` (uses its `modelUsage` for cost by model); `tasks` reads Claude Code's transcripts | Same code; run.sh guard is macOS (the Windows runner doesn't record cost yet) | No ledger or budget guard; runs go ahead as before |
| `kit-queue` | Python 3.8 | Same code | No hygiene report; the brief falls back to listing items untouched for seven days |
| `kit-version` | Python 3.8; git for the GitHub comparison | Same code | No version report; `.install/VERSION.json` still records each install |
| `kit-models` | Python 3.8 | Same code | Every agent keeps the model in its file (inherit by default) and runs use Claude Code's default |
| `kit-labcheck` | Python 3.8 | Same code | The lab planner reads requests and runbooks against the data rule by hand |
| `kit-metrics` | Python 3.8 | Same code (opens the page with the platform's opener) | No metrics page; the data files are still kept |
| `kit-project` | Python 3.8 | Same code | Create project folders by hand from `memory/context/project-types.md` |
| `kit-delegate` | Python 3.8; a provider's API reachable, and its credential by env-var or credential-store name | Same code; the Keychain on macOS, Credential Manager on Windows | No delegate tool; Claude Code agents keep their own model |
| `kit-chat` | Python 3.8; Claude Code (headless, on the claude login Kit's runs use); kit-brieflint; one of Kit's agents in `~/.claude/agents` | Same code; on Windows, claude.exe or claude.cmd on the PATH | Without it a chat can't start Kit's agents: it works through the agent's playbook itself, or the work moves to a Claude Code session |
| `kit-run` | Python 3.8; as kit-delegate; for connectors, each MCP server's own runtime (for example node), named in kit-run.json | Same code; experimental; hooks run with `/bin/sh`, or Git Bash on Windows, as in Claude Code | Agents run only inside Claude Code |
| `kit-lifecycle` | Python 3.8; an inventory export and eol.json in the radar folder | Same code | The planner joins inventory and dates by hand |
| `kit-roadmap` | Python 3.8 | Same code | The planner drafts the roadmap by hand from the template |
| `kit-connect` | Python 3.8; Claude Code (`claude mcp list`; `claude -p --agent gateway` for --read) | Same code; credential names checked in the Keychain on macOS and in Credential Manager on Windows | No connector report; check with `claude mcp list` by hand |
| `kit-ppmx` | Python 3.8; a PPM Express tenant's API address (`PPMX_BASE_URL`) and a personal access token (read scopes to read, write scopes to make changes), from an environment variable or the credential store, by name; Claude Code or Claude Desktop for `serve` | Same code; the token in the Keychain on macOS, Credential Manager on Windows; its tests run on Windows in GitHub's checks | No PPM Express connector; use PPM Express in its own web app |
| `kit-mcp-env` | Python 3.8; each token stored in the Keychain (macOS) or Credential Manager (Windows) under the name of the variable the server reads, or set in the environment; the MCP server's own command | Same code; tested against the real Credential Manager in GitHub's Windows checks | A server started through it doesn't start (Claude Code shows it failed, and the note names the entry to store); start that server with its token in the environment instead |
| `kit-evals` | Python 3.8; Claude Code for --live; for `compare` (1.8.42), the models.json profiles' providers (Claude through Claude Code when its provider has no API key) | Same code | Agent changes and model moves go unchecked |
| `kit-commitments` | Python 3.8; Claude Code's transcripts (`~/.claude/projects`, or CLAUDE_CONFIG_DIR) for `sweep`; a pasted chat (a file or standard input) for `chat` | Same code | Commitments aren't proposed; add them with `todo` yourself |
| `kit-actions` | Python 3.8 | Same code | Copy the minutes' actions into `briefs/pending-actions.md` and add the ones you approve with `todo work` yourself |
| `kit-quality` | Python 3.8 | Same code | Recurring findings are spotted by hand |
| `kit-refarch` | Python 3.8; a reference-architecture index in the library | Same code | Match by hand with kit-precedent |
| `kit-sysprofile` | Python 3.8; the library root | Same code | Assemble profiles by hand |
| `kit-links` | Python 3.8; the library root; pdftotext only to read a PDF | Same code | Follow the ADR and requirement IDs through the documents by hand |
| `kit-trace` | Python 3.8; the project's IA (Markdown or .docx), plus its GDS, test plan, and change request when they exist; `--xlsx` uses `shared/kit_xlsx.py` (standard library) | Same code | Trace requirements by hand in the template |
| `kit-signoff` | Python 3.8; the library root (or a project path) | Same code | Keep approvals in a table by hand and compare files yourself |
| `kit-inplace` | Python 3.8 (standard library only); write access to the document's folder | Same code (file ID from os.stat works on NTFS) | Copy the file to archive/ by hand, edit it in Word, and compare its Document ID before and after |
| `kit-tradeinsights` | Python 3.8; the trade journal run's `journal/` files | Same code | Read the journals and the monthly scorecard by hand |
| `kit-diagtext` | Python 3.8; pdftotext only for a PDF document | Same code | Compare figures with the text by eye |
| `kit-dedupe` | Python 3.8; pdftotext only for a PDF | Same code | Read for repeats and disagreeing figures by hand |
| `kit-facts` | Python 3.8; the library root (or a project path) | Same code | Keep the agreed numbers in a table and search drafts yourself |
| `kit-acronyms` | Python 3.8; pdftotext only for a PDF | Same code | Search the draft for capitals and check each first use by hand |
| `kit-pages` | Python 3.8; pdfinfo or qpdf optional (a PDF's own page tree otherwise); LibreOffice only for --render | Same code | Read the page count in Word or a PDF viewer |
| `kit-docsite` | Python 3.8; Zensical (or MkDocs with Material) in DOCSITE_VENV or on the PATH, installed by you (pinned; Kit never installs it) | Same code | Keep how-tos as Markdown files and read them in an editor |
| `kit-precedent --closest` | Python 3.8; library root; kit-library catalog optional | Same code | Search the indexes by hand |
| `kit-drift` | Python 3.8; synced folders on disk | Same code (no dataless flag; zero-byte placeholders still skipped) | Compare file names and dates by hand |
| `kit-docs` | Python 3.8; a manifest; your build scripts; optional qpdf and pdfinfo; git (status) | Same code | Run each build script and convert the PDFs by hand |
| `kit-settings questions` / `answer` | Python 3.8; the setup files | Same code | Edit the setup files by hand |
| `kit-selfeval` | Python 3.8; memory/accomplishments.md | Same code | Write it from the kit-wins report |
| `kit-360` | Python 3.8; feedback/ notes and the library root | Same code | Draft from your own notes |
| `kit-timeoff` | Python 3.8; QUEUE.md; optional kitcal, a kit-ppmx pulse snapshot, and Claude Code for --handoff; for `back` (1.8.42), the time-off packs in briefs/ (else kitcal), kit-decisions, handoffs/, and the commitments log | Same code (kitcal via Outlook COM) | List due items and draft the out-of-office by hand |
| `kit-release` | Python 3.8; git; a clone of the repository; gh, signed in, for `--publish` and RELEASE_CHECKS; for `check`, ruff, a python3.8 (or KIT_PY38, or uv's) and the `locale` command, each said when it's missing | Same code | Bump VERSION, the changelog, and the docs by hand, then `git archive` and `shasum -a 256` (INSTALL.md) |
| `kit-tickets`, `ticket_watch.py` | Python 3.8; the gateway agent and a service-management connector (MCP server) in connector-guard.json for the morning run | Same code | No "Your tickets" section; ask the gateway in a session |
| `kit-mcp-watch` | Python 3.8; `kit-hook`; Claude Code hooks in `~/.claude/settings.json` (the installer adds them) | Same code (hooks run in Git Bash on Windows) | Stale connector sessions show up only as failing calls; reconnect with `/mcp` |
| `kit-toolwatch` | Python 3.8 (standard library only); `shared/kit_mcp_client.py`; the MCP servers in `~/.claude.json` and Kit's `.mcp.json`; `shared/kit_permissions.py` reads its held list | Same code | Read each server's tools in Claude Code (`/mcp`) and add a deny rule for any new one that writes |
| `kit_health.py` (`doctor.py --score`) | Python 3.8; kit-reliability | Same code | No health badge; read the Health panel's checks |
| `kit-controls` | Python 3.8; `shared/data/nist-800-53r5.json` (NIST, public domain), `mitre-attack-enterprise.json` (MITRE ATT&CK, MITRE licence and notice), `attack-to-800-53.json` (CTID Mappings Explorer, Apache 2.0) | Same code | Look up controls in the published catalogs by hand |
| `kit-exceptions` | Python 3.8; compliance.md's Exception register (or the default location) | Same code | Keep the register by hand from the template |
| `kit-pbc` | Python 3.8; compliance.md's PBC tracker; kit-audit-export for gather | Same code | Track requests by hand from the template |
| `kit-templatecheck` | Python 3.8; writing.md's Templates line, or --template | Same code | Compare the draft's headings with the template by eye |
| `kit-alerts` | Python 3.8; kit-reliability and kit-cost data; the monitors read `.install/kit/agents`, `library.md` and the synced published folders (listing only), and `QUEUE.md` | Same code | Check kit-reliability and kit-cost by hand |
| `kit-coverage` | Python 3.8; the library's artifacts; compliance.md's framework profile | Same code | Read each project's CSF, Zero Trust, standards, and threat-model files by hand |
| `kit-questions` | Python 3.8; the project's IA or GDS draft or intake note (Markdown or .docx); every project's tracker for `map`, `route`, and `register` | Same code | Keep the question tracker template by hand |
| `kit-csf` | Python 3.8; `shared/data/csf2.json` | Same code | Count the mapping's rows by hand |
| `kit-decisions` | Python 3.8; meeting minutes with a Decisions section; decisions.md | Same code | The decision recorder drafts ADRs by hand |
| `kit-principles` | Python 3.8; the library's decisions folder (ADR files, through kit-decisions' setup) and a principles list (memory/context/principles.md or PRINCIPLES_FILE) | Same code | Tag the ADRs and count the waivers by hand |
| `kit-revisit` | Python 3.8; kit-principles beside it (the decisions folder and its ADR files); kit-depradar beside it and the radar folder's eol.json (optional: a release it lists fires a condition) | Same code | Keep each decision's revisit conditions in the ADR and check them by hand |
| `kit-diaglint` | Python 3.8; a rules file named in diagrams.md | Same code | Check diagrams against the standard by eye |
| `kit-onepager` | Python 3.8; pdftotext for PDFs (optional) | Same code; pdftotext optional | Write the one-pager from the template |
| `kit-settings` | Python 3.8 | Same code | Edit `.install/shared/morning/config` by hand |
| `kit-stakeholders` | Python 3.8; the demand register, minutes, status reports, intake notes; for `--prep`, kit-questions, kit-digest, and kit-decisions beside it | Same code | Fill the stakeholder map template by hand |
| `kit-update` | Python 3.8; git and the repo clone (`--zip`: a release zip, no git; checking its signature needs kit_sign.py and openssl, or PowerShell on Windows) | Same code | Rerun the installer from the repo, or unzip a release and run its installer |
| `kit` | Python 3.8 (standard library only); zsh, bash, or PowerShell for the Tab key | Same code | Use the full names |
| `kit-formats` | Python 3.8 (standard library only) | Same code | None needed until a release brings a step |
| `kit-viewpoints` | Python 3.8; kit-drawio; pdftotext for PDFs (optional) | Same code | Draw the viewpoints by hand |
| `kit-sizing` | Python 3.8 | Same code | Size by hand from the template |
| `kit-diagram-diff` | Python 3.8 | Same code | Compare diagrams by eye |
| `kit-wins` | Python 3.8; kit-cost's ledger for `month` | Same code | Wins collected by hand |
| `kit-oneonone` | Python 3.8; for `status`, the work items in QUEUE.md, kit-actions' log, handoffs, and the week's time map (kit-meetload timemap) when there is one | Same code | Prep by hand |
| `kit-meetprep` | Python 3.8; a calendar JSON command (kitmail calendar --json); for `--reviews`, kitcal and kit-review-loop, kit-signoff, and kit-cover beside it | Same code; launchd template macOS only | No prep packs |
| `kit-triage` | Python 3.8; kitmail inbox output | Same code | No triage suggestions |
| `kit-awaiting` | Python 3.8; kitmail sent-items commands (not yet in kitmail) | Same code | No awaiting-reply list |
| `kit-plugin` | Python 3.8; optional `claude` for `check --claude` (claude plugin validate) | Same code | Plugins are assembled and reviewed by hand |
| `kit-backup` (encrypted) | Python 3.8; `openssl` with `enc -pbkdf2` (macOS ships OpenSSL 3 or LibreSSL); macOS Keychain or an env var for the passphrase | Same code; Keychain on macOS only | Encrypted backups unavailable; plain backups stay inside the home folder |
| `kit-audit-export` | Python 3.8 | Same code | Gather evidence by hand |
| `kit-holds` | Python 3.8 (3.9+ for time zones via zoneinfo; older Pythons write floating local times) | Same code; `open` on macOS, the default app on Windows | Holds are created by hand |
| `kit-degraded` | Python 3.8 | Same code | A failed or budget-stopped morning run sends only a failure notice |
| `kit-wrap` | Python 3.8; a calendar JSON command for the meetings (`WRAP_CALENDAR_CMD` or `CALENDAR_JSON_CMD`) | Same code; the end-of-day job is a launchd template on macOS | No end-of-day wrap, or the older Claude one with `EOD_MODEL="on"` |
| `kit-rehearse` | Python 3.8; Claude Code; kit-preread and kit-library (to read the document) | Same code | Rehearse by hand: list the board's hard questions and check the document for each |
| `kit-boardasks` | Python 3.8; library root (the questions are kept in its operations/ folder) | Same code | Keep the board's questions in your own notes |
| `kit-vendors` | Python 3.8; the library root, or a full path for Vendor evaluations in decisions.md | Same code | Evaluate vendors by hand in a spreadsheet |
| `kit-teammap` | Python 3.8; the coverage file it keeps; for loads, kit-ppmx's PPM Express address and token (read only); for expertise, the kit-team cache | Same code | Keep who knows what by hand; without PPM Express the map has no loads |
| `kit-digest` | Python 3.8; the library's decisions folder, reference architecture index, radar, and exception register, through kit-decisions, kit-refarch, kit-lifecycle, and kit-exceptions; a calendar JSON file (optional) | Same code; the monthly section runs in run.sh and run.ps1 | Assemble the digest by hand; a missing source only empties its section |
| `kit-reliability` | Python 3.8 | Same code | No reliability view; read the run logs by hand |
| `kit-replay` (`kit_steps.py`, `kit_job.py`) | Python 3.8; the scheduled runner (`run.sh` with zsh, or `run.ps1`) and its step record (`.install/logs/steps/`, from Kit 1.8.8); a run's delivery job (`briefs/unsent-MODE.job.json`, from Kit 1.8.41) for a resend | Same code (`run.ps1 replay`; no Outlook check on Windows) | Rerun the whole run by hand with the test-run marker (it delivers again) |
| `kit-letter` | Python 3.8 (standard library); for `sign`, a transparent PNG in `letters/signature/` | Same code; tested on Linux and Windows in CI | Write letters in Word by hand |
| `kit-expiry` | Python 3.8; `expiry.json`; network (TLS to the host, RDAP) only with `--live` | Same code | No expiry list; the health check skips it |
| `kit-dates` | Python 3.8; `dates.json` | Same code | No date reminders in the brief |
| `kit-upkeep` | Python 3.8 (standard library); `upkeep.md` in Kit's folder (`kit-upkeep init` starts it) | Same code | Keep a maintenance list and add the due tasks to your to-dos by hand |
| `kit-audio-brief` | Python 3.8; a speech engine: macOS `say` (with `afconvert` for an .m4a), Windows' built-in speech (System.Speech, a .wav), or espeak; kit-library for `--deliver`; the morning brief's personal text | Same code; `say` on macOS, System.Speech on Windows | Read the personal text on your phone |
| `kit-textback` | Python 3.8; Messages; KitMessages.app built with `platform/mac/textback/build.sh`, with Full Disk Access; Claude Code for questions | macOS only (no Windows command) | No texting Kit; use a session |
| `kit-library` | Python 3.8 (SQLite full-text search). macOS: `kit-pdftext` (PDFKit, with Apple Vision OCR for scans) and KitLibrary.app for protected folders (Files and Folders permission), built with `platform/mac/library/build.sh`; textutil to deliver Markdown as Word. Windows: python-docx, else Word over COM, to deliver Markdown as Word | Same code; PDF text and OCR on macOS only; on Windows with neither python-docx nor Word, deliveries stay Markdown with the reason | No catalog; agents read documents directly |
| `kit-preread` | Python 3.8; Claude Code; kit-library (to read the document) | Same code | Read the document and draft review questions by hand |
| `kit-readtime` | Python 3.8; `shared/kit_doctext.py` (Word, PowerPoint, Markdown, text); pdftotext only for a PDF | Same code | Use Word's readability statistics, a section at a time |
| `kit-review-loop` | Python 3.8; Claude Code and the reviewer, red-team, threat-modeler, and standards-checker agents for `run`; the library root (or a project path); for the second opinion, as kit-second-opinion | Same code | Brief each agent by hand and merge their findings in a table yourself; `plan`, `merge`, and `feedback` need no Claude Code |
| `kit-second-opinion` | Python 3.8; a profile in models.json: a provider's API reachable and its credential by env-var or credential-store name, or a local command line tool (`command`), or a website you paste into (`manual`); pdftotext for a PDF draft | Same code; the Keychain on macOS, Credential Manager on Windows | Paste the draft into another model yourself, and add what it finds to the decisions table by hand |
| `kit-touch`, `kit-feedback`, `kit-meetload` | Python 3.8; a calendar command (kitcal) for calendar reads, or `--json`/`--ics` files for kit-meetload; the demand register for `timemap`; your places and drives in memory/context/places.md for `travel`; QUEUE.md for `fit` (1.8.42) | Same code | No keep-in-touch, feedback, meeting-load, or travel lines |
| `kit-tables` | Python 3.8 (standard library only) | Same code | Add up a document's tables by hand |
| `kit-a11y` | Python 3.8 (standard library only) | Same code | Try the page with a screen reader and the Tab key |
| `kit-memo` | Python 3.8 (standard library only) for a recording the phone transcribed; `mlx_whisper` or `whisper`, a command of yours (MEMO_TRANSCRIBE), or the lane's speech model for one it didn't | Same code | Share the memo's text as a .txt |
| `kit-imposter` | Python 3.8 (standard library only); `kitmail` for `scan` | Same code | `check` a message you save or paste |
| `kit-undo` | Python 3.8 (standard library only) | Same code | Copy a file back from `.install/undo/`, or from the backup |
| `kit-why` | Python 3.8 (standard library only) | Same code | Read the pieces in `briefs/extra-*.txt` beside the brief |
| `kit-home` | Python 3.8 (standard library only); a browser with JavaScript for the palette | Same code | `kit-home palette` prints the same actions; the dashboard |
| `kit-preview` | Python 3.8 (standard library only); Claude Code for `prompt --yes` | Same code | Run the changed prompt by hand on copies of the day's files |
| `kit-try` | Python 3.8 (standard library only); on a Mac, the disk's own quick copy when it has one | Same code | Copy Kit's folder by hand and run the command with `KIT_DIR` set to the copy |
| `kit-try` | Python 3.8 (standard library only) | Same code; where folders can't be linked, nothing large is linked in | Copy Kit's folder and run the command with `KIT_DIR` set to the copy |
| `kit-privacy` | Python 3.8 (standard library only); git, to say what's in Kit's history | Same code | GOVERNANCE.md, and the folder's own .gitignore |
| `kit-power` | Python 3.8; `pmset` on a Mac (part of macOS) | Same code, through Windows' own power status | Set POWER_SAVER to off: everything runs on battery too |
| `kit-storage` | Python 3.8 (standard library only) | Same code | Look at the disk's free space now and then |
| `kit-errands` | Python 3.8 (standard library only); your own list of places and hours in errands.json; for `bring`, the calendar as kit-meetload reads it (`--no-calendar` without) | Same code | Keep the list on paper: no other part of Kit needs it |
| `kit-offline` | Python 3.8 (standard library only); the calendar as kit-meetload reads it; Poppler (`pdftotext`), if it's there, to look for links in a PDF | Same code | Print the day's calendar and copy the files yourself |
| `kit-lent` | Python 3.8 (standard library only); your own list in lent.json | Same code | Keep the list on paper |
| `kit-meals` | Python 3.8 (standard library only); your own meals in meals.json; the calendar as kit-meetload reads it | Same code | `kit-meals set` plans by hand with no calendar |
| `kit-household` | Python 3.8 (standard library only); your own records in household/; a browser to print from | Same code | The pages it has printed |
| `kit-oncall` | Python 3.8 (standard library only); time zones by name need Python 3.9 (and, on Windows, the `tzdata` package), else an offset such as UTC-5; your own list in oncall.json | Same code | Compare the two schedules by hand in one time zone |
| `kit-threads` | Python 3.8 (standard library only); the conversations you link yourself (Kit reads no mail for it) | Same code | Keep the answers in a note |
| `kit-quarter` | Python 3.8 (standard library only); the calendar as kit-meetload reads it; a browser to print from | Same code | `kit-quarter add` counts hours by hand |
| `kit-golive` | Python 3.8 (standard library only); python-docx for a Word design; time zones by name need Python 3.9 (and, on Windows, the `tzdata` package) | Same code | Save the design as Markdown; give windows in one offset |
| `kit-incidents` | Python 3.8 (standard library only); the notes and exports you give it; time zones as `kit-golive` | Same code | Give times in UTC |
| `kit-interface` | Python 3.8 (standard library only); PyYAML only to read a .yaml file | Same code | Save the file as JSON |
| `kit-tasks` | Python 3.8 (standard library only); Kit's own logs; your Claude Code settings, to know what may run | Same code; the next start is read from Task Scheduler where it can be | Run the commands one at a time |
| `kit-upgrades` | Python 3.8 (standard library only); the health check (doctor.py); osv.dev for `packages --online` only | Same code; `python use` is the Mac's alone (Windows has py.ini) | Run doctor.py by hand after an upgrade |
| `kit-logs` | Python 3.8 (standard library only); Kit's logs folder | Same code | Remove an old log by hand |
| `kit-author` | Python 3.8; Kit's `author/` folder; the manuscripts as Markdown, Word, or text for the series bible check (`shared/kit_doctext.py`); Poppler (`pdfinfo`, `pdffonts`, `pdfimages`, `pdftotext`) for `printcheck` (`shared/kit_printcheck.py`); for `audiocheck` (1.8.42, `shared/kit_audiocheck.py`), ffmpeg or macOS's own afconvert to decode MP3s (WAV masters are read as they are; with neither, an MP3's encoding is still checked and its levels skipped); numpy only makes it faster | Same code; tested on Windows in CI | Keep the launch checklist, the series facts, and the royalty totals by hand; check the print PDF with KDP's and IngramSpark's own previewers |
| `kit-techdebt` | Python 3.8; the library root (the register is `tech-debt.md` in the radar folder, started from the template); kit-lifecycle's summary and kit-exceptions' register for the ranking (optional) | Same code; tested on Windows in CI | Keep the register by hand from `templates/tech-debt-register-template.md` |
| `kit-calcache` | Python 3.8; a calendar JSON command (`CALENDAR_CACHE_CMD` or `CALENDAR_JSON_CMD`) to save a copy | Same code | The brief has no calendar when Outlook doesn't answer |
| `kit-config` | Python 3.8 | Same code | No configuration snapshots; a settings change is undone by hand |
| `kit-docs-archive` | Python 3.8; the docs folder (`KIT_DOCS_DIR`, or `docs_dir` in kit-docs' manifest) | Same code | Move superseded versions into `archive/` by hand |
| `kit-permissions` | Python 3.8; the run config | Same code | Read the deny list in `shared/kit_permissions.py` and the run config by hand |
| `kit-publish` | Python 3.8; `sharing.md` (the outbox, Kit id, and record types) | Same code | No shareable records; the team dashboard has nothing new from this Kit |
| `kit-schema` | Python 3.8; `shared/schema/` | Same code | Read the configuration files against `shared/morning/config.example` and the setup file templates by hand |
| `kit-commands` | Python 3.8; `shared/commands.json` | Same code; its check runs on Linux and Windows in GitHub's checks | The README's command tables, the installers' command lists, and the permission lists are kept by hand, with nothing to catch them drifting apart |
| `kit-pdfdiff` | Python 3.8; pdftotext (Poppler) for a PDF; Word, PowerPoint, and Markdown are read directly (`shared/kit_docdiff.py`, `shared/kit_doctext.py`); `--deck` uses `shared/kit_pptx.py` (standard library) | Same code | Compare the two versions in Word (Review > Compare) or by eye |
| `kit-render` | Python 3.8; Poppler (pdftoppm, pdffonts, pdfinfo) for the checks and page images; one engine: Word and PowerPoint on a Mac (AppleScript; allow Automation the first time) or Windows (COM), else LibreOffice (`soffice`) | Same code; the Office engine differs by platform | Open the file and save it as PDF yourself, then look through the pages |
| `kit-cover` | Python 3.8 (standard library only); kit-inplace beside it for the version and history reading | Same code | Check the cover, File > Properties, the headers, and the history table by hand |
| `kit-comments` | Python 3.8 (standard library only) | Same code | Review > Delete All Resolved Comments in Word, on a copy |
| `kit-glossary` | Python 3.8; kit-acronyms beside it; pdftotext only for a PDF | Same code | Keep the glossary table by hand |
| `kit-patterns` | Python 3.8; kit-signoff and kit-onepager beside it; pdftotext only for a PDF | Same code | Write the pattern card from the approved document by hand |
| `kit-edits` | Python 3.8; the kitmail wrapper keeps the draft copies (KITMAIL_RECORD); a sent-mail export (kitmail's text) for learn | Same code; the Windows kitmail keeps copies too | No style lessons; tell Kit how you write in memory/mail-style.md yourself |
| `kit-decision-journal` | Python 3.8 (standard library only) | Same code; owner-only permissions on macOS | Keep a decision log by hand |
| `kit-handoffs` | Python 3.8 (standard library only) | Same code; owner-only permissions on macOS | Keep a list of what you've handed off and check in by hand |
| `kit-sessions` | Python 3.8; Claude Code's transcripts (`~/.claude/projects`, or CLAUDE_CONFIG_DIR) and settings | Same code | No session journal; the wrap leaves the section out |
| `kit-printpatch` | Python 3.8 (standard library only); git only for `rebuild --repo`; a browser to print the HTML | Same code | Print the patch as plain text and compare the rebuilt file's SHA-256 by hand |
| `kit-brieflint` | Python 3.8 (standard library only); Claude Code's PreToolUse hook (added by the installer, removed by deactivate) | Same code; the hook runs through kit-hook on both | No check of a brief before an agent gets it; read briefs yourself |
| `kit-iadrift` | Python 3.8; the project's IA and GDS (Word, Markdown, text; pdftotext only for a PDF); kit-trace and `shared/kit_conform.py` beside it | Same code | Read the IA's commitments against the GDS by hand |
| `kit-legibility` | Python 3.8 (standard library only); `shared/kit_diagram.py` for draw.io diagrams | Same code | Print the page and look at each figure |
| `kit-notecoach` | Python 3.8 (standard library only); `shared/kit_doctext.py` to read the deck | Same code | Read the notes against the slides and time a run-through |
| `kit-reportcard` | Python 3.8; Claude Code's transcripts (`~/.claude/projects`, or CLAUDE_CONFIG_DIR), kit-run's log, kit-cost's ledger, the library's review decisions | Same code | No report cards; judge each agent from its runs by hand |
| `kit-restday` | Python 3.8 (standard library only); sunset worked out on this computer (NOAA's formula, no network); kit-text or Messages to send what was held (macOS) | Same code; the Windows runner waits and releases too | No rest day: the weekly review runs at its hour and texts go out when sent |
| `kit-quietday` | Python 3.8 (standard library only); QUEUE.md, Kit's briefs folder, and the saved calendar (kit-calcache) when there is one | Same code | Read yesterday's brief and today's queue yourself |
| `kit-changes`, `kit-approvals`, `kit-sections`, `kit-tuning`, `kit-unsent`, `kit-textaudit`, `kit-audience`, `kit-briefprep` | Python 3.8 (standard library only); Kit's own files: QUEUE.md, the saved calendar (kit-calcache), the step record, the brief hooks' outcomes, the copies of sent texts (.install/textback/sent-texts.jsonl), and the desks' ledgers | Same code; run.sh and run.ps1 call kit-briefprep | The brief has no "Changed since the last brief", "Decisions waiting", "Not in this brief", tuning, unsent-texts, or text-audit sections; nothing else changes |
| `kit-shortcuts` | Python 3.8; Apple's Shortcuts app on the phone, with Kit Inbox in Reminders (the phone sync reads it) | Same code (the recipes are for an iPhone) | File to-dos, prayer requests, and trade notes by hand |
| `kit-airegister` | Python 3.8 (standard library only); `shared/kit_airmf.py` (the AI RMF Core) and `shared/kit_compliance.py` beside it; the library root in library.md | Same code | Keep the AI register as a table by hand |
| `kit-recovery` | Python 3.8; the project's GDS and IA (Word, Markdown, text; pdftotext only for a PDF); kit-trace and `shared/kit_conform.py` beside it | Same code | Test the targets against the design by hand, or in a recovery test |
| `kit-fitness` | Python 3.8 (standard library only); the register in fitness/register.json | Same code | Keep each system's targets and measurements in a table by hand; nothing flags the stale ones |
| `kit-bundle` | Python 3.8; kit-inplace beside it for every write; kit-render to make the PDF (Word, PowerPoint, or LibreOffice), or `--pdf FILE`; pdftotext (poppler) to read a PDF's version | Same code | Update each copy with kit-inplace, one at a time |
| `kit-answers` | Python 3.8 (standard library only); kit-questions beside it; tesseract only for a screenshot | Same code | Record each answer with kit-questions answer |
| `kit-whatsnew` | Python 3.8 (standard library only); the installed CHANGELOG.md | Same code | Read the CHANGELOG |
| `kit-heatmap` | Python 3.8 (standard library only); mail files you save (or `kitmail read` output) for the mail part; kit-actions' log and QUEUE.md for meetings | Same code | Go through the inbox for unanswered asks by hand |
| `kit-closure` | Python 3.8; kit-actions' log and QUEUE.md; the mail files kit-awaiting reads; the library's project folders (Word through `shared/kit_doctext.py`; pdftotext only for a PDF) | Same code | Check each meeting action against your sent mail and the project's documents by hand |
| `kit-depradar` | Python 3.8; kit-lifecycle beside it (its inventory and eol.json); the library's IAs and GDSs (Word through `shared/kit_doctext.py`; pdftotext only for a PDF) | Same code | Search the documents for each flagged platform by hand |
| `kit-homelab` | Python 3.8 (standard library only); your lab's model services on your own network (OpenAI-compatible `/v1/models`, or Ollama's `/api/tags`); network access to GitHub only for `drivers refresh` | Same code; owner-only permissions on macOS | Keep the lab list by hand and check each service in a browser |
| `kit-lane` | Python 3.8 (standard library only); `shared/kit_lane.py`, `kit_models.py`, and `kit_providers.py`; a profile in models.json's "lanes" (your own model server, OpenAI-compatible or Ollama, or your organization's gateway) with enabled_phase 2; for `transcribe`, a speech model behind an OpenAI-style `/audio/transcriptions` | Same code | The jobs go to Claude as before |
| `kit-selftest` | Python 3.8; Kit's tests (`.github/scripts/run_tests.py`'s list, in the install's tests folder); the selftest job (launchd on macOS, the "Kit Self-Test" task on Windows) | Same code; the Windows task registered by register-tasks.ps1 | Run the tests by hand: python3 .github/scripts/run_tests.py |
| `kit-cooloff` | Python 3.8 (standard library only); `shared/kit_cooloff.py`, which the kitmail wrapper (macOS) and kitmail.py (Windows) call for each draft, and `shared/kit_threadcheck.py` (1.8.40), which that gate runs on each draft and its `--thread FILE` | Same code; the gate in each platform's kitmail | Drafts open at once, as before; reread heated replies yourself, and check the recipients, the questions, and any attachment against the thread by eye |
| `kit-wsjf` | Python 3.8 (standard library only); the demand register Kit reads (DEMAND_REGISTER_DIR or the library) | Same code | Order the register by hand |
| `kit-cmdb` | Python 3.8 (standard library only); the library root (memory/context/library.md); a CSV export of the CMDB you save (or CMDB_EXPORT, or CMDB_EXPORT_CMD to print one) | Same code | Recount the figures a document cites by hand from each export |
| `kit-sandbox` | Python 3.8 (standard library only); Kit's own kit-audience, kit_second_opinion, and kit-textback for `try`; for `dryrun`, the commands whose previews it runs (Kit's, and your desks' named in .install/dryrun.d) | Same code (previews marked posix-only are skipped on Windows) | Change a sharing setting and read the next brief, OneDrive, and the second opinion's refusals to see what it let out; run a preview by hand on a copy of Kit's folder and compare the files |
| `kit-sync-doctor` | Python 3.8 (standard library only); the to-do sync's own logs (.install/logs/sync.log, sync.err, sync.ok) | Same code (the Windows sync writes the same log) | Read sync.log's "sync failed" lines yourself; the sync itself is unaffected |
| `kit-hooks` | Python 3.8 (standard library only); your hooks in .install/brief.d (on Windows, .ps1 with PowerShell, .py, .cmd, .bat, .exe) | Same code (the kind of file decides how it runs, as run.ps1 did) | run.sh and run.ps1 run the hooks themselves, as before 1.8.42: no timings, no running on its own |
| `kit-timeline` | Python 3.8 (standard library only); `shared/kit_doctext.py` to read the document; holidays worked out on this computer (no network) | Same code | Count the working days and check the boards' dates by hand |
| `kit-peer-lessons` | Python 3.8 (standard library only); the team cache kit-team sync fills | Same code | Read peers' lessons with kit-team search and copy the ones you want by hand |
| `kit-peers` | Python 3.8 (standard library only); `shared/kit_pulse.py`; the team cache, with peers' pulse records | Same code | Compare numbers by hand |
| `kit-life` | Python 3.8 (standard library only); the personal tools beside it (kit-dates, kit-touch, kit-expiry, kit-upkeep, kit-author, kit-decision-journal); hooks in `.install/life.d/` | Same code (a hook can be .py, .cmd, .bat, or .ps1 on Windows) | Read each personal tool on its own |
| `kit-spcheck` | Python 3.8 (standard library only); `shared/kit_spid.py`; on a Mac, `/usr/bin/fileproviderctl` (part of macOS) for the OneDrive item ID; on Windows, PowerShell for the shell's sync properties | Same code; the sync client's ID through fileproviderctl on macOS and the shell's properties on Windows | Compare the Document ID inside the file before and after by hand, and check the file's version history in SharePoint |
| `kit-derive` | Python 3.8 (standard library only); `shared/kit_doctext.py`; kit-inplace beside it for `push` | Same code | Copy the master's sections into each copy by hand, then update each with kit-inplace |
| `kit-holes` | Python 3.8 (standard library only); `shared/kit_doctext.py` to read Word and Markdown drafts; pdftotext only for a PDF | Same code | Search the drafts for TBD, owners, and risks by hand |
| `kit-precheck` | Python 3.8; the document checks beside it (kit-templatecheck, kit-cover, kit-acronyms, kit-facts, kit-pages, kit-holes, kit-iadrift, kit-dedupe, kit-readtime, kit-legibility); a check that's missing is reported as skipped | Same code | Run each check on its own |
| `kit-archradar` | Python 3.8 (standard library only); the library's registers through kit-digest, kit-decisions, kit-revisit, kit-exceptions, and kit-lifecycle beside it | Same code; the weekly section runs in run.sh and run.ps1 | Read each register on its own; a missing one only empties its part |
| `kit-sign` | Python 3.8; `openssl` (smime) for PEM and .p12 certificates and for checking; `security cms` for a macOS Keychain identity; PowerShell (SignedCms) for the Windows certificate store; the certificate and key are yours | Same code; Keychain on macOS only, the certificate store on Windows only | Unsigned releases; check the published SHA-256 instead |
| `preflight.sh`, `preflight.ps1` | Claude Code; `claude mcp` for the connectors in `PREFLIGHT_CONNECTORS`; `deliver.py` | macOS (launchd `preflight` job); Windows ("Kit Login Check" task, not yet run on a real machine) | Sign-in lapses show up only when a run fails |

### macOS

| Requirement | Used by | Notes |
|---|---|---|
| `python3` (Xcode Command Line Tools or a package-manager Python) | Installer, all tools | `install.sh` stops if it's missing or older than 3.8 and suggests `xcode-select --install` |
| `osascript` (built in) | Reminders sync (JXA), Messages delivery of the morning brief | First run asks for Automation permission |
| `launchctl` (built in) | Scheduled runs (morning, weekly, worklist, eod, sync, backup, meetprep, preflight, textback, open) from the plist templates | Optional; `doctor.py` checks each job only if its plist is installed |
| `swiftc` (Xcode Command Line Tools) | Building `kitmail` (Apple Mail), `kitcal` (EventKit), `kit-pdftext` and KitLibrary.app (`platform/mac/library/build.sh`), and KitMessages.app (`platform/mac/textback/build.sh`) | Optional; only for the tools that use them. KitMessages needs Full Disk Access; KitLibrary needs Files and Folders access; a rebuild asks again |
| `chmod` (built in) | Owner-only folder privacy | Applied by the installer |

### Windows

| Requirement | Used by | Notes |
|---|---|---|
| Python 3.8+ through the `py -3` launcher or `python` | Installer and all tools | `install.ps1` prefers `py -3`. The connector guard's hooks run through `kit-hook` in Git Bash, which uses `python3`, `py -3`, or `python`, whichever really runs (never the Microsoft Store's `python3` stub), and blocks connector calls when none does; the installer checks that |
| PowerShell 5.1 or 7 | `install.ps1`, `run.ps1`, task registration | Run with `-ExecutionPolicy Bypass -File` for the installer only. The installer is tested in CI under both |
| `icacls` (built in) | Owner-only NTFS permissions on Kit's folder | Applied by `install.ps1` |
| Task Scheduler (built in) | Scheduled runs (`register-tasks.ps1`) | Untested adapter |
| Classic desktop Outlook | Mail, calendar, and reminders adapters (COM) | The new Outlook and Outlook on the web have no COM interface. `install.ps1` warns when it isn't registered |
| `pywin32` | Mail, calendar, and reminders adapters (`win32com.client`) | Install with pip, pinned to a version with no known advisories |
| BurntToast PowerShell module | Toast delivery of the morning brief | Optional; without it, delivery falls back to a file |

## 2. Shared tools

| Tool | What it needs | Optional? | macOS | Windows |
|---|---|---|---|---|
| `shared/kit_setup.py` (install, activate, deactivate) | Python 3.8+ stdlib | Required | Supported | Tested in CI (called by `install.ps1`: install, reinstall, and repair) |
| `shared/doctor.py` (health check) | Python stdlib; `git`; `launchctl` for job checks; `claude` for `--servers`; `kit-grammar` for the grammar line | Recommended | Supported | Partly: job checks use `launchctl` and `os.getuid`, so they report a crashed check on Windows |
| `shared/dashboard.py` | Python stdlib; `open`, `xdg-open`, or `os.startfile` to open the page | Optional | Supported | Same code (uses `os.startfile`) |
| `shared/bin/todo` | Python stdlib; rebuilds the dashboard | Recommended | Supported | Same code |
| `shared/reminders_sync.py` | `osascript` and Apple Reminders | Optional | Supported | Not supported; Windows uses `platform/windows/reminders/reminders_sync_win.py` (Outlook Tasks over COM, untested adapter) |
| `shared/protect_folder.py` | Python stdlib; `git` when the folder is a repo | Recommended for work folders | Supported | Same code |
| `shared/bin/connector-guard` | Python stdlib; runs as a Claude Code hook | Required for agents that reach outside systems | Supported | Tested in CI: the installer and `doctor.py` run the installed hooks through `kit-hook` in Git Bash |
| `shared/ppmx/` (the PPM Express MCP server) | Python stdlib for Kit's connector (stdio). The standalone service adds gunicorn, pinned in `shared/ppmx/requirements.txt` and installed only in its container image (a UBI Python 3.12 base), built with podman or docker (from macOS, Linux, or Windows) and run on OpenShift: `shared/ppmx/openshift/INSTALL.md` | Optional | Supported (stdio) | Same code (stdio), tested on Windows |
| `shared/bin/vsdx-finish` | Python stdlib; a `.vsdx` made from a stencil with title-block and legend masters; settings in `vsdx-finish.json` | Optional (diagrammer) | Supported | Same code; pass `--author`, since the default uses the POSIX `id` command |
| `shared/bin/kit-drawio` | Python stdlib for JSON specs; `python-pptx` only for PowerPoint input | Optional (diagrammer) | Supported | Same code |
| `shared/bin/kit-grammar` | LanguageTool (folder with `languagetool-commandline.jar`) and Java (17+ for LanguageTool 6+); `pdftotext` for PDFs | Optional (reviewer) | Supported | Same code (looks in Program Files, AppData, and Scoop) |
| `shared/bin/kit-publish` | Python stdlib; `kit_records.py`; `sharing.md` settings | Optional (off until a Kit id and record types are set) | Supported | Same code |
| `shared/team_dashboard.py` | Python stdlib; `kit_records.py`; one or more outbox folders | Optional | Supported | Same code |
| `shared/kit_records.py` | Python stdlib; `shared/records/schema/` | Library for the two above | Supported | Same code |
| `shared/research/run_ta.py`, `platform/mac/research/kit-research` | An external TradingAgents checkout run with `uv`, and an API key in that project's own environment | Optional, author-specific | Supported | Not supported |
| Mail tool | macOS: `kitmail.swift` (Apple Mail, built with `swiftc`), or with `KITMAIL_APP="outlook"` `kitmail_outlook.py` (classic Outlook through its AppleScript; new Outlook has none), or with `KITMAIL_APP="both"` `kitmail_both.py`, which reads the two together through them (1.8.38). Windows: `kitmail.py` (classic Outlook over COM, `pywin32`) | Optional; the scheduler and meeting scribe use whatever mail command their setup files name | Supported (Apple Mail) | Untested adapter |
| Calendar tool | macOS: `kitcal.swift` (EventKit). Windows: `kitcal.py` (classic Outlook over COM) | Optional; the scheduler works from Kit's brief without one | Supported (EventKit) | Untested adapter |
| Scheduled runs | macOS: `run.sh` + launchd plists, Messages for delivery. Windows: `run.ps1` + Task Scheduler, toast or file delivery | Optional | Supported | Untested adapter (`run.ps1`'s logic is tested under PowerShell 7 against a fake claude; the tasks haven't run on a real machine) |

A mail or calendar that lives only in a desktop client the macOS tools don't cover needs its own local tool;
name it in `calendar.md` and `meetings.md`. Classic Outlook for Mac is covered by `KITMAIL_APP="outlook"`:
kitmail then reads its mail and calendar (`kitmail calendar`) through Outlook's own AppleScript, honours the
same exclusion lists, and only opens drafts. It runs on the system's Python; Python 3.9 or newer (macOS's own is) has
the time zone data a recurring series set in another zone is worked out with; an older one keeps Outlook's offset at
the series' start.

## 3. Agents

Every agent needs Claude Code, its setup file(s), and Kit's install at `~/Claude/Agents/kit`. Most
agents write into the **library root** named in `library.md`, so that folder must exist and be
writable. "Requests" means the agent asks Kit to route the need to another agent.

Tools are from each agent's frontmatter. "All except ..." means every tool Claude Code offers the
session, including MCP connectors, minus the ones listed.

### gateway

| | |
|---|---|
| Setup | `connectors.md`, `connector-guard.json` |
| Tools | All except Write, Edit, NotebookEdit, Bash, WebSearch, WebFetch, Agent, SendMessage, Skill (so: read tools and MCP connectors) |
| Hooks | `connector-guard` pre, post, fail, and stop on every `mcp__*` call, through `kit-hook` |
| Skills | None |
| Outside systems | The connectors `connectors.md` lists (service management, issue tracker, wiki), read-only, each with its own credential |
| Commands | `/bin/sh` (Git Bash on Windows) and Python 3.8+, for the hook |
| Other agents | None; answers Kit and the direct callers `connectors.md` names |
| If missing | Either setup file missing: stops. Connector not listed or not read-only: the guard denies the call. Sign-in fails: stops after the first failure and reports it |

### librarian

| | |
|---|---|
| Setup | `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | Document skills (pdf, docx, pptx, xlsx) to read Office and PDF files |
| Outside systems | Published libraries, reached only the way `library.md` says (for example a synced folder) |
| Commands | None required |
| Other agents | None; answers Kit and the curator |
| Optional | A synced copy of each published library |
| If missing | `library.md` missing or incomplete: stops. A published library unreachable: reports what's missing and doesn't work around it |

### curator

| | |
|---|---|
| Setup | `library.md`, `knowledge.md` |
| Tools | Read, Glob, Grep, Write, Edit, Agent, SendMessage, Skill |
| Skills | Document skills, as needed |
| Outside systems | None |
| Other agents | Librarian (direct) |
| If missing | Either setup file missing: stops. No librarian: reads the catalog itself and lists what it couldn't check |

### researcher

| | |
|---|---|
| Setup | None |
| Tools | Read, Glob, Grep, WebSearch, WebFetch |
| Skills | None |
| Outside systems | The public web |
| Other agents | Librarian and curator, through Kit (Requests) |
| If missing | No web access: answers from what Kit supplies and says so |

### ia-writer and gds-writer

| | |
|---|---|
| Setup | `writing.md`, `library.md`; the review-lessons file `writing.md` names |
| Tools | All except WebSearch, WebFetch |
| Skills | The style and brand skills `writing.md` names; docx |
| Outside systems | None |
| Commands | The skills Python (`~/.claude/skills/.venv`) for the docx skill's scripts |
| Other agents | Each other (direct, two rounds at most); the GDS writer also answers the implementation planner; librarian, curator, researcher, reviewer, and diagrammer through Kit |
| Optional | An organization-specific document generator, only if `writing.md` names one |
| If missing | `writing.md` incomplete: reports what's missing. No template: can't follow the template. No review-lessons file: says it doesn't exist yet. Without the docx skill's dependencies: can't build `.docx` files |

### reviewer

| | |
|---|---|
| Setup | `writing.md`, `library.md`; the review-lessons file |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | The QA skill and style skills `writing.md` names |
| Commands | The QA skill's script with the skills Python; `kit-grammar` |
| Other agents | Librarian, curator, and the writers through Kit |
| Optional | LanguageTool + Java (grammar pass); Poppler (`pdftotext`) for PDFs; a browser for auth-gated links |
| If missing | QA skill missing: skips the scan and says so; never installs anything. LanguageTool or Java missing: `kit-grammar` prints `skipped:` and the review carries on |
| Quality loop | Writes review notes with a Findings table that kit-quality reads |

### diagrammer

| | |
|---|---|
| Setup | `diagrams.md`, `library.md`; optional `drawio-styles.json`, `vsdx-finish.json` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | draw.io skill (with local reference copies) |
| Commands | `kit-drawio`, `vsdx-finish`; the draw.io desktop CLI for PNG/SVG export; any Mermaid-to-Visio converter `diagrams.md` names |
| Other agents | None directly |
| Optional | draw.io desktop; Visio or OmniGraffle to check the source of record; the team's stencils |
| If missing | `kit-drawio` not installed: skips the `.drawio` copy and says so. No draw.io CLI: no rendered previews. No Visio/OmniGraffle: can't verify the source file; says so |

### deck-builder

| | |
|---|---|
| Setup | `writing.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | pptx; the brand skill `writing.md` names |
| Commands | The skills Python with `python-pptx` |
| Other agents | Diagrammer (images) and librarian through Kit |
| Optional | LibreOffice for slide previews; `pptxgenjs` (Node) for decks without a template |
| If missing | No deck template: plain structure. No LibreOffice: no previews; reads the deck back with python-pptx and says previews weren't available. Missing diagram: labeled placeholder |

### scheduler

| | |
|---|---|
| Setup | `calendar.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Commands | The calendar and mail commands `calendar.md` names (read and draft only) |
| Other agents | Librarian through Kit |
| If missing | No calendar tool: says so and works only from Kit's brief. Mail client not running: reports it and doesn't launch it |

### demand-tracker

| | |
|---|---|
| Setup | `demands.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage (no connector-guard hook today) |
| Outside systems | Service-management and issue-tracker connectors, read-only, when `demands.md` lists them |
| Commands | Mail search command, as a fallback source |
| Other agents | Librarian through Kit |
| If missing | Connectors not ready: uses mail, folder names, the catalog, and Kit's brief, and says which sources it used |

### intake-triager

| | |
|---|---|
| Setup | `intake.md`, `connectors.md`, `library.md` |
| Tools | All except WebSearch, WebFetch; connector-guard hooks on `mcp__*` |
| Skills | xlsx (if the checklist is a spreadsheet) |
| Outside systems | Service-management records and configuration records, through the gateway (or directly, guarded) |
| Commands | The skills Python (`openpyxl`) to read a spreadsheet checklist; mail search as a fallback |
| Other agents | Gateway (direct); librarian and curator through Kit |
| If missing | `intake.md` incomplete: says what's missing and continues. No record: works from Kit's brief and says why |

### dependency-mapper

| | |
|---|---|
| Setup | `connectors.md`, `library.md`, `diagrams.md` |
| Tools | All except WebSearch, WebFetch; connector-guard hooks on `mcp__*` |
| Skills | The connectivity-map skill `connectors.md` names, if any |
| Outside systems | Configuration-management records, through the gateway (or directly, guarded) |
| Other agents | Gateway (direct); librarian, curator, and diagrammer through Kit |
| Optional | Connectivity exports Kit provides |
| If missing | Connectivity-map skill not installed: says so and continues. No configuration records: only what documents and exports say, with the gaps listed |

### status-reporter

| | |
|---|---|
| Setup | `status.md`, `connectors.md`, `library.md` |
| Tools | All except WebSearch, WebFetch; connector-guard hooks on `mcp__*` |
| Outside systems | Issue tracker, service management, and wiki, through the gateway |
| Other agents | Gateway (direct); others through Kit |
| If missing | Connectors not ready: reports from the library (catalog, log, demand register, minutes) and names the single-source risk |

### meeting-scribe

| | |
|---|---|
| Setup | `meetings.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx (to read notes) |
| Commands | The mail search and draft commands `meetings.md` names |
| Other agents | None directly; Kit has the librarian and curator file the output |
| If missing | No mail tool: uses the inbox folder and Kit's brief only |

### handoff

| | |
|---|---|
| Setup | `library.md`, `knowledge.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Other agents | Any, through Kit (for example a fresh status report) |
| If missing | Missing register, minutes, or status reports: notes the gap in the brief |

### implementation-planner

| | |
|---|---|
| Setup | `writing.md`, `library.md` |
| Tools | All except WebSearch, WebFetch |
| Skills | The skills `writing.md` names; docx |
| Other agents | GDS writer (direct, one way); dependency mapper, reviewer, librarian, and curator through Kit |
| If missing | No change-request template: plain structure, and says so |

### change-board-prep

| | |
|---|---|
| Setup | `changeboard.md`, `writing.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | The skills `writing.md` names |
| Other agents | Implementation planner, deck builder, writers through Kit |
| If missing | `changeboard.md` "not set": plain structure, reasoned risk rating without a matrix, missing items listed |

### cost-estimator

| | |
|---|---|
| Setup | `costs.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | xlsx |
| Commands | The skills Python (`openpyxl`) |
| Other agents | Writers, PMO estimator, librarian through Kit |
| If missing | `costs.md` "not set": every price marked assumed; no contingency line without a rule |

### decision-recorder

| | |
|---|---|
| Setup | `decisions.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx (to read sources) |
| If missing | Either setup file missing: stops. No template: uses its default ADR layout |

### pmo-estimator

| | |
|---|---|
| Setup | `estimating.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, xlsx, pptx (to read past projects) |
| Outside systems | Issue-tracker work logs, through Kit and the gateway |
| If missing | No actuals or comparables: says there are too few and widens the range. No phase model: default phases |

### onboarding-guide

| | |
|---|---|
| Setup | `onboarding.md`, `library.md`, `knowledge.md` |
| Tools | Read, Glob, Grep (read-only, saves nothing) |
| If missing | `onboarding.md` missing: stops |

### standards-checker

| | |
|---|---|
| Setup | `standards.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | Document skills (to read the design) |
| Other agents | Librarian and curator through Kit |
| If missing | `standards.md` "not set": checks only what Kit's brief supplies and lists what's missing |

### red-team

| | |
|---|---|
| Setup | `standards.md`, `writing.md`, `library.md` |
| Tools | Read, Glob, Grep, Bash, Write, Edit, Skill (no connectors, web, or agent tools) |
| Skills | Document skills (to read the draft and the IA) |
| Templates | `red-team-review-template.md` |
| Other agents | Writers, librarian, and threat modeler through Kit |
| If missing | `standards.md` "not set": judges the design against what it claims for itself and says so. No IA: asks for it in Requests |

### threat-modeler

| | |
|---|---|
| Setup | `compliance.md`, `standards.md`, `diagrams.md`, `library.md` |
| Tools | Read, Glob, Grep, Bash, Write, Edit, Skill (no connectors, web, or agent tools) |
| Skills | Document skills (to read the design) |
| Templates | `threat-model-template.md` |
| Other agents | Red team (abuse paths), risk and compliance mapper (controls), implementation planner (test cases), all through Kit |
| If missing | No risk scale in `compliance.md`: likelihood x impact (1 to 3 each), rule shown. No diagram specs: decomposes from the text alone |

### risk-compliance-mapper

| | |
|---|---|
| Setup | `compliance.md`, `writing.md`, `library.md` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | The skills `writing.md` names |
| Outside systems | Records (for example vendor risk), through Kit and the gateway |
| If missing | `compliance.md` "not set": maps only to what the brief supplies and lists what's missing |

### auditor

| | |
|---|---|
| Setup | `audit.md`, `connectors.md`, `connector-guard.json`, `library.md` |
| Tools | Read, Glob, Grep, Bash, Write, Edit (no web, cannot start or message other agents, no connector calls) |
| Skills | None |
| Outside systems | None. Reads the connector audit log in the library's audit folder |
| Commands | `python3` with `shared/bin/kit-audit` (`--daily`, `--weekly`) |
| Other agents | None; reports to Kit, and the weekly review asks it for the weekly audit |
| If missing | No audit log: reports "no audit logs" as a warning. Guard settings missing: a critical finding. `kit-audit` missing: says so and reviews the log by hand |

### poc-lead

| | |
|---|---|
| Setup | `poc.md`, `library.md`; `standards.md` for the security baseline |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx, xlsx, pdf (to read sources and vendor material) |
| Templates | `templates/poc-charter-template.md`, `poc-test-plan-template.md`, `poc-scorecard-template.md` |
| Other agents | Meeting scribe (vendor claims to verify), librarian, curator, decision recorder, IA writer, all through Kit |
| If missing | `poc.md` missing or approvers and NDA owner "not set": drafts only, marked "approvers not set". No templates: uses its default layout. Vendor POC without a confirmed NDA: stops before the test plan |

### training-lead

| | |
|---|---|
| Setup | `training.md`, `library.md`; `labs.md` when a plan uses labs |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx, xlsx, pdf (to read sources) |
| Other agents | Researcher (outside material), lab planner (lab steps), deck builder (slides), scheduler (study blocks), librarian, all through Kit |
| If missing | `training.md` missing: plans for {{OWNER}} only, no team view. No learning platform: plans kept in the library |

### future-tech-planner

| | |
|---|---|
| Setup | `future-tech.md`, `library.md`; `standards.md` for standards impact |
| Commands | `python3` with `shared/bin/kit-lifecycle` and `shared/bin/kit-roadmap` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx, xlsx, pdf (to read sources) |
| Templates | `templates/radar-ballot-template.md`, `tech-lifecycle-review-template.md`, `strategy-brief-template.md` |
| Outside systems | None directly. Configuration-management data comes from the gateway through Kit |
| Other agents | Gateway, researcher, training lead, deck builder, curator, decision recorder, librarian, all through Kit |
| If missing | `future-tech.md` missing or voting rule "not set": drafts ballots and reviews marked "voting rule not set", records no placements. No templates: uses its default layout |

### lab-planner

| | |
|---|---|
| Setup | `labs.md`, `library.md`; `standards.md` for the security baseline |
| Commands | `python3` with `shared/bin/kit-labcheck` |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx, xlsx, pdf (to read sources) |
| Templates | `templates/lab-runbook-template.md` |
| Other agents | Researcher (vendor steps), POC lead (charter and test plan), librarian, all through Kit |
| If missing | `labs.md` missing or approver "not set": drafts runbooks marked "approver not set". No template: uses its default layout |

### letters-desk

| | |
|---|---|
| Setup | `letters.md` |
| Tools | Read, Write, Edit, Glob, Grep, Bash (no web, connectors, or other agents) |
| Skills | None |
| Commands | `python3` with `shared/bin/kit-letter` (`build`; `sign` asks every time) |
| Files | `letters/` in Kit's folder: `log.md`, one folder per letter, `signature/` |
| Outside systems | None. Never sends anything |
| If missing | Return address "not set": drafts with a placeholder and says so. No saved signature: builds letters for a pen signature only |

### precedent-finder

| | |
|---|---|
| Setup | `precedent.md`, `library.md`; `standards.md` for what counts as a standard |
| Tools | All except WebSearch, WebFetch, Agent, SendMessage |
| Skills | docx, pptx, xlsx, pdf (to confirm a hit in a document) |
| Commands | `python3` with `shared/bin/kit-precedent` |
| Other agents | Intake triager and POC lead (precedents through Kit), librarian, curator, writers, all through Kit |
| If missing | No library root: stops. `precedent.md` missing: `kit-precedent` uses its default sources. A source missing: reported and skipped. `kit-precedent` missing: searches the indexes by hand |

## 4. Optional components

Install with a package manager already on the machine, pinned to a version with no known
advisories. Don't pipe downloaded scripts into a shell. If your organization runs a software
catalogue, request the component there first; the commands below are for machines where a package
manager is allowed.

| Component | Used for | macOS | Windows |
|---|---|---|---|
| LanguageTool + Java 17+ | `kit-grammar`, the reviewer's grammar pass | `brew install languagetool` (pulls in OpenJDK) | `winget install EclipseAdoptium.Temurin.21.JRE` for Java; LanguageTool from Chocolatey or Scoop if your catalogue carries it, then set `KIT_LANGUAGETOOL` to the folder holding `languagetool-commandline.jar` |
| draw.io desktop | PNG/SVG/PDF export without a window; opening `.drawio` files | `brew install --cask drawio` | `winget install JGraph.Draw` |
| Poppler (`pdftotext`, `pdftoppm`) | `kit-grammar` on PDFs; the pdf skill's page images (`pdf2image`) | `brew install poppler` | `choco install poppler` or `scoop install poppler` |
| LibreOffice (`soffice`) | Slide and document previews, format conversion in the document skills | `brew install --cask libreoffice` | `winget install TheDocumentFoundation.LibreOffice` |
| Microsoft Office | Opening and checking `.docx`/`.pptx` output; desktop Outlook for the Outlook-based mail and calendar tools | Your organization's catalogue | Your organization's catalogue |
| Visio or OmniGraffle | Verifying the diagram source of record, if your standard requires one | Catalogue | Catalogue |
| Skills Python venv | The document skills and the QA skill, kept apart from your base Python | `python3 -m venv ~/.claude/skills/.venv`, then `~/.claude/skills/.venv/bin/pip install` with pinned versions of `python-pptx`, `openpyxl`, `pypdf`, `pdfplumber`, `pdf2image`, `lxml`, `defusedxml`, `Pillow`, `XlsxWriter` | `py -3 -m venv %USERPROFILE%\.claude\skills\.venv`, then `...\.venv\Scripts\pip install` the same pinned packages |
| `python-docx` | Optional alternative for reading `.docx` | Same venv | Same venv |
| Node.js + `pptxgenjs` / `docx` | The document skills' from-scratch builders | `brew install node`, then a pinned `npm install` | `winget install OpenJS.NodeJS.LTS`, then a pinned `npm install` |
| `pywin32` | Windows mail, calendar, reminders adapters | n/a | `py -3 -m pip install pywin32==<pinned>` |
| BurntToast | Windows toast delivery | n/a | `Install-Module BurntToast -Scope CurrentUser -RequiredVersion <pinned>` |

### SQL server and driver (optional; MySQL and PostgreSQL tested, SQL Server UNTESTED)

Transport sql for sharing between Kits: DDL and grants in shared/sql/. MySQL 8.0 (PyMySQL) and
PostgreSQL 17 (psycopg 3, SCRAM login) passed the live test; SQL Server and per-Kit row security
are untested.

### OneDrive sync client (optional)

Publishing briefs for the phone (ONEDRIVE_PUBLISH_DIR): the folder must be inside the synced
OneDrive (or ONEDRIVE_ALLOWED_PREFIX). The Mac and Windows to-do syncs share one implementation
(shared/kit_sync_core.py), so Windows routes "kit:", "ask:", and "approve <code>" too (tested over a
fake COM layer; untested on real Windows).

### Shared folder for team sharing (optional)

| Requirement | Used by | Notes |
|---|---|---|
| A shared folder every Kit can reach | kit-publish, kit-team, team dashboard | Synced SharePoint/OneDrive library, network share, or synced Dropbox/Google Drive where policy allows. Each Kit needs write access to its own `kits/<kit id>/` folder and read access to the rest |

## 5. Credentials and access (names only)

Kit never stores credentials in its notes, and the gateway never asks for, reads, or repeats them.

| What | How it's referenced | Used by |
|---|---|---|
| MCP connector tokens | Environment variables referenced from the Claude Code MCP config as `${VAR_NAME}` (one per connector, for example `<TRACKER>_MCP_TOKEN`, `<WIKI>_MCP_TOKEN`) | Gateway, and the guarded direct callers |
| Service accounts for local MCP servers | The server's own env file or the OS credential store (Keychain / Credential Manager), never Kit's notes | Gateway |
| Network access | Corporate network or VPN for internal connectors | Gateway |
| Mail and calendar | The signed-in desktop client; macOS Automation permission for the terminal | Scheduler, meeting scribe, Kit |
| Messages / Reminders | macOS Automation permission on first run | Scheduled runs, reminders sync |
| Synced document libraries | The signed-in sync client | Librarian, curator, writers |
| Git hosting | Your git credential helper | Publishing the public repo only |
| `KIT_CONNECTOR_GUARD_CONFIG`, `KIT_LANGUAGETOOL`, `JAVA_HOME` | Optional path overrides, not secrets | connector-guard, kit-grammar |

A failed sign-in can count against a shared account: the gateway stops after one failure.

- `ANTHROPIC_API_KEY` (environment variable name), only for direct calls by kit-delegate and
  kit-run on the Anthropic provider; Claude Code's own sign-in is separate.
- A provider's `credential_env` or `keychain_entry`, as named in models.json.
- The sharing database's `credential_env` or `keychain_entry`, as named in
  memory/context/sharing-db.json (Transport sql).
- The backup passphrase's Keychain entry name (BACKUP_KEY_KEYCHAIN) or environment variable name
  (BACKUP_KEY_ENV).
- A PPM Express personal access token: the environment variable `PPMX_TOKEN` (or the name in
  `PPMX_TOKEN_ENV`), or the entry `PPMX_TOKEN` (or the name in `PPMX_TOKEN_KEYCHAIN`) in the Mac
  Keychain or Windows Credential Manager (`cmdkey /generic:PPMX_TOKEN /user:kit /pass`). The standalone
  service holds none: each caller sends their own with every request.
- Any `keychain_entry` (models.json, sharing-db.json, kit-ppmx) is read from Windows Credential Manager on
  Windows: a generic credential with that name.

## 6. Check it

Run `python3 ~/Claude/Agents/kit/.install/shared/doctor.py` (add `--servers` to start each MCP
server, `--brief` for problems only).

### What `doctor.py` checks today

- Kit's import line in `~/.claude/CLAUDE.md`.
- Claude Code permission rules for Kit's notes, and that order-placing tools aren't pre-approved
  (author-specific tool list).
- Every note in the memory indexes exists; unindexed notes (warning).
- Scheduled jobs loaded in launchd (only for installed plists) and recent run logs.
- No credential-shaped strings in Kit's notes, queue, or status.
- Kit's folder is private (POSIX mode).
- Agents in `~/.claude/agents/` match Kit's copies (`--fix-agents` copies them).
- Connector guard hooks: each guarded agent's hooks in `~/.claude/agents/`, run the way Claude Code
  runs them (`/bin/sh`, or Git Bash on Windows) with a throwaway guard setting, must block a write and
  allow a read (FAIL otherwise; a warning for an agent that runs the guard with Python directly instead
  of through `kit-hook`). The installers run the same check last and stop if it fails.
- Kit's git history saved in the last three days.
- Calendar (`~/.local/bin/kitcal`) and Apple Mail (`~/.local/bin/kitmail`, only when Mail is running).
- LanguageTool and Java for `kit-grammar` (informational; absence is never a problem).
- With `--servers`: every MCP server connects.
- Author-specific checks (a trading token, a trading guard) that are skipped when absent.
- Kit paused (warn while `kit-pause` is on).
- Outlook: today's result from `kit-outlook` (warn if not responding, blocked, or an error).
- Legal holds: lists active holds (ok; warn if the holds file can't be read).
- Cost: this month's scheduled-run spend and projection, and the share of the budget used (warn
  at the warning level or above).
- Kit version: the installed version and commit, and a warning when the repo clone is at a
  different commit than the install.
- Agent readiness: how many agents have no known limit, have limits, or are blocked, and why by cause
  (`doctor.py --readiness [--json]` is the source for readiness figures in the docs).
- Expiry: Kit's own items in `expiry.json` that have expired or are close (from the saved results; no
  network).
- Texting Kit (when `TEXTBACK` is on), the library catalog, the feedback log's privacy, kitmail's quick
  inbox, and the off-computer backup copy, each only when it's set up.
- Models: models.json is valid and the agents' `model:` lines match it (warn on drift).
- Direct model calls: enabled_phase, which providers kit-delegate and kit-run may reach, and
  whether each one's credential is named (never reads a Keychain value).
- Sharing policy: the organization profile (warn if it can't be read).
- Connector credentials: a credential named in `connector-guard.json` that's neither a variable that's set nor
  an entry in the Keychain or Credential Manager (by name only, as `kit-connect` looks).
- Phone publishing: the OneDrive publishing folder, or why it's refused.
- Run reliability: warn on any kit-reliability alert.
- Windows: Kit's scheduled tasks in Task Scheduler (a disabled one warns) and the folder's access list,
  compared by SID.

Related checks outside `doctor.py`: `kit-alerts check` runs the monitors (runs, cost, connectors,
connector-guard integrity, agent drift, library indexes, items waiting too long, policy exceptions);
`kit-audit privileges` is the quarterly least-privilege review of the agents' tools.

### Gaps it doesn't check

- Python version (the connector guard's hooks are checked by running them, as above).
- Each agent's setup file exists, and how many fields are still "not set".
- The library root in `library.md` exists and is writable; published library folders are reachable.
- `connector-guard.json` is valid, its `audit_dir` is writable, and every agent that can reach
  connectors carries the guard hooks (the demand tracker doesn't today).
- Environment variables referenced by the MCP config (`${VAR}`) are set (existence only).
- A server that "connects" may still fail to sign in; `--servers` doesn't make a read call.
- Skills and plugins that setup files name are installed (QA, style, brand, draw.io,
  connectivity-map), and versioned paths in setup files match what's installed.
- The skills venv exists and imports its packages.
- Optional CLIs: draw.io, Poppler, LibreOffice, any diagram converter.
- `vsdx-finish.json` and `drawio-styles.json` are valid JSON.
- Mail and calendar tools other than the Apple ones (for example an Outlook-based tool), and
  whether the desktop client is the scriptable classic version.
- Windows: there's no `pywin32` or classic Outlook check.

### Fails open or closed

The connector guard blocks the call if it hits an internal error or takes longer than
`KIT_GUARD_TIMEOUT` seconds (20 by default). Claude Code treats a hook that can't start as a
non-blocking error and lets the call through, so the hooks run through `kit-hook`: it uses a Python
that really runs (`KIT_PYTHON`, then `python3`, `py -3`, and `python`, passing over the Microsoft
Store's `python3` stub) and exits 2, blocking the call, when none does or the guard fails. The pre
hook's `|| exit 2` blocks the call even when `kit-hook` itself is missing. The post, fail, and stop
hooks never exit 2 (a Stop hook that did would keep the agent from finishing); their `|| exit 1` holds
even when the shell can't open `kit-hook`, which some shells report with exit 2. What's left open: a
hook Claude Code itself gives up on (after its own timeout, 600 seconds by default) goes ahead.

- connector-guard while paused: closed (every connector call denied).
- kit-retention: closed (no rules, an unreadable file, or a held project means nothing is eligible;
  an unreadable text file counts as held).
- kit-backup: an archive that fails its check is kept, but older backups aren't pruned.
- kit-team and the team dashboard: closed per record (a record that fails its schema, names the
  wrong Kit, sits under the wrong name, or doesn't match its Kit's manifest is skipped and listed
  in `kit-team warnings`); open per Kit with no manifest yet (shown, marked unverified).
- Budget guard: open (no budget, an unreadable ledger, or kit-cost missing means every run goes
  ahead; output that isn't JSON is logged as is and no cost is recorded).
- kit-queue apply: closed (only H numbers from the saved briefs/hygiene.json, matched by title; a
  missing item is skipped and reported; QUEUE.md is backed up before any change).
- kit-models apply: closed (any config error means nothing is written; refused profiles fall back to
  a Claude profile, never to an unapproved provider).
- kit-labcheck: a first-pass check, not a guarantee; it fails open on wording it doesn't know
  (add terms in `labs.md`) and exits 2 if a file can't be read.
- kit-delegate and kit-run policy: closed (a provider above enabled_phase, outside
  allowed_providers, or below the request's data class is refused; the fallback chain ends in
  Claude, or the request is refused).
- kit-run tools: closed (no send, delete, or install tools; writes and skill scripts only with the
  owner's yes; with no one at the keyboard they're refused; connector tools only from kit-run.json's
  allow_tools, and by default only for agents guarded by a PreToolUse hook; a tool the agent wasn't
  offered is refused before any hook runs; a hook can block a call but never loosen kit-run's rules).
- kit-run hooks: as Claude Code: exit 2 or a deny decision blocks; any other non-zero exit is a
  non-blocking error and the call goes ahead (so a hook that crashes fails open, except the
  connector guard, which denies on its own errors and, through `kit-hook`, when it can't run).
- run.ps1 time limit: closed for delivery (a stopped run's text is never delivered; a failure
  notice goes out instead); the claude process is ended by its run id.
- kit-lifecycle: closed for unsourced dates (an EOL entry with no source counts as unknown) and never
  reaches outside the computer; the inventory never leaves.
- Sharing policy: closed (a policy file that can't be read refuses all sharing).
- kit-connect --read: off by default; one read-only tool per server, run as the gateway under the guard.
- kit-ppmx and the PPM Express server: closed (no address or no token means no call; redirects aren't
  followed, so a token goes only to `PPMX_BASE_URL`; a token in Kit's config is ignored; tokens are never
  stored, printed, or logged; the HTTP server refuses browser origins not listed in
  `PPMX_ALLOWED_ORIGINS`). Changes: `PPMX_WRITES=off` refuses them before anything is sent; in Claude
  Code every create and update asks (Kit's rules), so a scheduled run never makes one; the connector
  guard denies them to Kit's agents; a change that ends in a server error, a time-out, or a dropped
  connection is marked unconfirmed and never resent without `--again`; every read and write is audited
  without the token or values (`ppmx-YYYY-MM.jsonl`, read by `kit-audit`).
- Phone approvals: closed (unknown, expired, used, or wrong-scope codes and any payload naming a
  medium- or high-tier action are refused and recorded; a code is single-use and works only on the
  day it's issued).
- OneDrive publishing: closed on the path (a folder outside OneDrive or inside Kit is refused;
  nothing from memory/personal is published) and open on delivery (a publishing failure never
  fails the delivery).
- Messages: closed (sending needs the owner's yes at the keyboard; a message that fails its schema,
  names the wrong sender, isn't addressed to this Kit, or doesn't match the sender's manifest and
  intact hash chain is rejected and listed).
- Hash chain: closed per Kit (a broken chain skips that Kit's records and messages); a manifest
  without a chain (older Kit) is read with a warning.
- kit-team purge: closed (no team_cache rule means keep everything; held projects never purged;
  nothing deleted).
- SQL transport: MySQL and PostgreSQL tested, SQL Server UNTESTED; TLS required unless the database is on this computer; credentials named,
  never stored.
- kit-quality: proposals only (never writes lessons/ or templates); notes without a Findings table
  are skipped and counted.
- kit-triage and kit-awaiting: suggestions only (never move, flag, answer, or send); addresses masked;
  at most 80 characters quoted.
- kit-plugin check: closed (any manifest problem, denylist or credential hit, unmarked lesson, or
  hook, script, or server without a recorded review fails the check); it never publishes or pushes.
- Expertise finder: evidence only from what Kits chose to share; self-declared levels never count as
  evidence; "no evidence" is said plainly.
- Encrypted backups: closed (no passphrase source, an empty variable, a wrong passphrase, or a changed
  file means nothing is written or restored; the HMAC is checked before decrypting).
- Plain backups: closed outside the home folder and in synced or shared folders unless --allow-plain.
- kit-audit-export: closed (credential-like text anywhere in the pack removes the pack).
- kit-holds: never writes to the calendar or adds attendees; a requested block that clashes or falls
  outside working hours is skipped, never moved.
- Degraded mode: open for delivery (a brief still arrives without a model); never overwrites a brief
  or short text the model run wrote; personal to-dos counted, never named.
- Auto-retry: at most one retry, only for transient-looking failures, never after a timeout or
  refusal; kit-reliability is read-only.
