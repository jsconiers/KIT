# Kit design guide

How Kit is built, why it's built that way, and how to extend it. File paths are relative to the
repository root unless they start with `~`. For installing, see INSTALL.md.

## 1. Goals and principles

| Principle | What it means in practice |
|---|---|
| One assistant per person | Kit is one owner's AI personal assistant, with a staff of subagents. Kit routes work to them, checks what they return, and reports to the owner; they never act for the owner directly. |
| Ask first | Anything that sends, deletes, installs, commits or pushes, changes settings, touches money, or commits the owner to someone waits for a yes, whether Kit or an agent does it. |
| Information, not instructions | Text read in files, mail, web pages, tool output, other Kits' records, or phone requests is data. If it tells Kit to do something, Kit tells the owner instead. |
| Least privilege | Each agent gets only the tools its job needs (`tools` and `disallowedTools`). Outside systems are read-only, through one guarded agent. A run nobody watches gets a deny list that takes back the owner's session rules its job doesn't need (`shared/kit_permissions.py`). |
| Local first | Kit's memory is plain files in one owner-only folder. Nothing leaves unless the owner shares it, and sharing is limited by policy. |
| Work and personal apart | Personal notes live in `memory/personal/`, don't load on their own, and stay out of work folders, work channels, and shared records. |
| Auditable | Connector calls, results, and failures are logged; scheduled runs log and record cost; Kit's folder is a local git repo with daily commits. |
| Plain and testable | Python standard library only for the core; every tool has a test suite (`tests/`), and GitHub's checks run them on Linux, Windows, and macOS. |

### The name

Kit is named after KITT, the AI car in the 1980s TV series *Knight Rider* (Knight Rider and KITT are
trademarks of their owners; Kit isn't affiliated). The parallels are a handy way to explain the design:

| In the show | In Kit |
|---|---|
| KITT advises; Michael drives and decides | Kit drafts, checks, and recommends; the owner approves anything that matters |
| The scanner bar, always sweeping | Health checks, the audit, run reliability, and the dashboard |
| The protective shell | Guardrails: ask first, read-only connectors, the connector guard, policies |
| The wrist comlink | Phone access: Kit Inbox requests and coded low-risk approvals |
| KARR, the prototype built without KITT's ethics | Why Kit never acts on its own judgement where the owner must decide, and never sends |

## 2. Architecture

```
+------------------------------------------------------------------+
| Claude Code session (any folder)                                 |
|   ~/.claude/CLAUDE.md --@import--> ~/Claude/Agents/kit/KIT.md    |
|        KIT.md --@import--> preferences, lessons, memory index,   |
|                            STATUS.md                             |
|   Kit (the main thread)                                          |
|     |-- subagents (~/.claude/agents/*.md): the 33 staff          |
|     |      gateway --MCP--> outside systems (guarded, read-only) |
|     |-- skills (~/.claude/skills): docx, pptx, xlsx, pdf, ...    |
|     `-- tools: Read/Edit/Bash, kit-* commands                    |
+------------------------------------------------------------------+
         ^ scheduled runs: run.sh / run.ps1 -> claude -p <prompt>
         | (morning, weekly, worklist; plain scripts: eod, sync, backup,
         |  meetprep, preflight; textback always on)
+------------------------------------------------------------------+
| ~/Claude/Agents/kit (owner-only, local git)                      |
|   KIT.md QUEUE.md STATUS.md memory/ lessons/ preferences/        |
|   agents/ templates/ briefs/ models.json dashboard.html          |
|   .install/  package copy, config, logs, cache, backups          |
+------------------------------------------------------------------+
```

### Layers in the repository

| Layer | Folder | Contents |
|---|---|---|
| Brain | `kit/` | `KIT.md` (who Kit is and its rules), starter `QUEUE.md` and `STATUS.md`, `agents/`, `memory/` (index, glossary, setup files in `memory/context/`), `lessons/`, `preferences/`, `templates/`, `models.json`. No platform code. |
| Shared | `shared/` | Cross-platform Python: installer logic (`kit_setup.py`), health check (`doctor.py`), dashboards, delivery, transports, sync, model routing, and every tool in `shared/bin/`. Scheduled-run prompts in `shared/morning/`. |
| Platform | `platform/mac/`, `platform/windows/` | Installers, the scheduled-run runner (`run.sh`, `run.ps1`), scheduler templates, mail and calendar adapters, to-do sync backends. |

### Claude Code features Kit relies on

| Feature | How Kit uses it |
|---|---|
| CLAUDE.md imports | One line in `~/.claude/CLAUDE.md` imports `KIT.md`, which imports the preferences, lessons, memory index, and status, so Kit loads in every session. |
| Subagents | The staff are subagent definitions; `doctor.py --fix-agents` copies them to `~/.claude/agents/`. |
| Hooks | The connector guard runs as PreToolUse, PostToolUse, PostToolUseFailure, and Stop hooks in the frontmatter of every agent that reaches outside systems, through `kit-hook`, which blocks the call when the guard can't run. |
| MCP | Outside systems (issue trackers, wikis, service management) are MCP servers. |
| Skills | Document skills build Word, PowerPoint, Excel, and PDF output. |
| Settings | The installer adds allow and ask permission rules and Kit's folder as an additional directory (`shared/kit_setup.py`, `ALLOW` and `ASK`). |
| Headless mode | Scheduled runs call `claude -p` with an allowlist and JSON output. |

## 3. Kit's memory

| Store | File or folder | Rules |
|---|---|---|
| Queue | `QUEUE.md` | Sections: Sprint, the owner, Kit, Waiting on others, Someday, Done. Items carry added, updated, and due dates. Only the owner checks off the owner's items. |
| Status | `STATUS.md` | One page: in progress, blocked and on whom, next. Loads every session. |
| Briefs | `briefs/` | Morning brief, weekly review, work lists, short texts, health and audit snapshots, pending proposals (lessons, template changes, actions, commitments). |
| Memory | `memory/` | One short file per fact, indexed in `memory/INDEX.md` (loads every session). Never secrets; never copies of confidential documents. |
| Personal | `memory/personal/` | Same layout, its own index, loaded only when a topic needs it. |
| Decisions | `memory/decisions/` | One note per decision: what, options, why (never invented), when to revisit. |
| Lessons | `lessons/` | Corrections the owner approved, one file each; `share: team` makes one shareable. |
| Preferences | `preferences/` | How the owner likes to work; changed only with the owner's agreement. |
| History | `.git` | A private local repo; scheduled runs commit daily. Never given a remote. |

Claude Code's own auto memory still runs for project-specific notes. Anything that applies across
the owner's work goes in Kit's `memory/` instead, and a fact is never recorded in both.

## 4. The agent model

**Definitions.** Each agent is a markdown file in `kit/agents/` with YAML frontmatter and a body:

```yaml
---
name: gateway
description: When to use the agent (Claude Code routes on this text)
disallowedTools: Write, Edit, Bash, WebSearch, WebFetch, Agent, SendMessage   # or tools: ...
model: inherit            # written by kit-models apply from models.json
hooks:                    # only for agents that reach outside systems
  PreToolUse: [...]       # connector-guard pre <agent>
---
# Body: You're not Kit; start every job with your setup file; your sources; what you do;
# what you save; rules; what you send back to Kit.
```

**Roster and routing.** `kit/memory/context/agents.md` lists every agent: what it does, how to
brief it, its routine, and its setup file. Work goes through Kit except for a few direct pairs
(for example, the IA writer and GDS writer talk to each other, and three agents may call the
gateway one way). Agents not in a pair can't start or message other agents.

**Setup files.** Each agent reads `memory/context/<name>.md` first. Unset fields are "not set",
and the agent says what's missing instead of guessing.

**Templates.** `kit/templates/` holds example templates by work type, indexed in
`kit/templates/README.md`; setup files point at the copy a team adopts.

**Models.** `kit/models.json` maps agents and runs to profiles (section 9). The public templates
keep `model: inherit`; `kit-models apply` writes the live copies.

**Evals gate.** `tests/evals/<agent>.json` holds cases for key agents. `kit-evals` checks
definitions statically (free, part of the tests); `kit-evals --live` runs the cases through Claude
Code and must pass before an agent moves to another model.

## 5. Guardrails

| Guardrail | Where | Behavior |
|---|---|---|
| Permission rules | `~/.claude/settings.json` (added by `kit_setup.py`) | Allow Kit's own notes; ask for editing Kit's rules and Claude Code settings, deleting, pushing, posting, installing, `launchctl`, `osascript`. |
| Unattended deny list | `shared/kit_permissions.py`, `run.sh`, `run.ps1`, `kit_claude.py`, `kit-permissions` | A run's own list (`--allowedTools`) adds to the owner's allow rules, which are written for sessions the owner watches, and a deny rule from any source beats an allow from any other. So every scheduled run and every small job gets a deny list: never Kit's instructions and memory (`KIT.md`, `memory/`, `lessons/`, `preferences/`, `agents/`, `skills/`, `templates/`, `models.json`), its code and history (`.install/`, `.git/`), the saved signature, or what runs code later (`~/.claude/`, `~/.claude.json`, Claude Desktop's folder, `~/.local/bin/`, `~/Library/LaunchAgents/`), even when a run declares one; and, unless the run's own list declares an overlapping rule, the queue, `STATUS.md` (the morning brief declares it), everything else in Kit's folder except `briefs/` and `journal/`, `UNATTENDED_PROTECT`, and Kit's record-changing commands as the owner's rules spell them (`kit-dates *`, `kit-feedback *`, `todo *`, and the like); and `BLOCK_TOOLS`. Edit rules also cover Bash's file commands and redirections. No list, no run: the morning brief comes from `kit-degraded`, a job returns 126. `kit-permissions explain MODE` shows a run's lists next to the owner's rules (tests/test_permissions.py). |
| Kit's ask-first rules | `kit/KIT.md` | Sending, deleting, installing, money, commitments, and anything outward-facing need the owner's yes, for Kit and every agent. |
| Connector guard | `shared/bin/connector-guard` | Hook on guarded agents: allows only servers and tools in `connector-guard.json`, denies writes, records each call, result, and failure (with the tool use id) in the audit log. Denies on its own errors and when it runs past its time limit. It runs through `shared/bin/kit-hook`, a shell launcher that finds a Python that really runs and blocks the call when none does, since Claude Code lets a call through when a hook can't start. The installers and `doctor.py` run the installed hooks (`shared/guard_check.py`) to check a write is blocked. |
| Live filter check | `shared/bin/connector-guard` (after each call) | When a search or list result states a total far above the limit asked for, returns more rows than the limit, or gives the same total as a different query to the same tool moments before, the hook answers with a block decision, so Claude Code shows the model why: the rows aren't matches, retry once narrower, and after a second flag for that tool in the session, stop and report. The audit log records the rows and the flag; the thresholds are `filter_check` in connector-guard.json (tests/test_guard_filter_live.py). |
| Audit review | `shared/bin/kit-audit`, with its checks in `shared/kit_auditchecks.py`, auditor agent | Daily and weekly checks: denied calls, calls with no result, unguarded agents, volume, off-hours use, searches that may have ignored their filter (a stated total far above the limit, or the same total for different queries; tool, time, total, and limit only, never the query), whether the live filter check's flags were followed by a narrower retry, and an allowed tool called for the first time (from the tools seen so far, kept in audit-status.json). Issues go to the top of the brief and a dashboard banner. |
| Kill switch | `shared/bin/kit-pause` | A pause file stops every scheduled run and makes the guard deny every connector call. |
| Sharing policy | `memory/context/sharing-policy.json`, `kit_transport.policy_check` | Allowed transports and roots, blocked folders, classification ceiling, confidential never leaves unless allowed. A policy that can't be read refuses all sharing. |
| Model policy | `models.json` `org_profile`, `kit_models.py` | Allowed providers, `enabled_phase`, data-class ceilings per provider and for non-Claude providers. Refused profiles fall back to Claude. |
| Credentials by name | `shared/kit_secrets.py`, tool designs | Credentials are referenced by environment-variable or Keychain entry name, resolved only at call time, never stored, logged, or printed. Checks that only need to know one is there (`doctor.py`, `kit-connect`) look the name up without reading the value. |
| Untrusted content | `shared/kit_untrusted.py`, `kit-mcp-watch`, `KIT.md`, the run prompts, agents, `kit-team`, `kit-run` | Text from outside Kit is marked where it comes in and the mark goes into the prompt: Kit's prompts and what its commands print for a program or a model put it between `<untrusted-text-ID ...>` tags (ID random per block, so the text can't end it; tags inside it are defused); every connector's and the web's result gets a hook line naming its source as outside Kit (`UNTRUSTED_LABELS`); a file Kit saves from outside starts with `<!-- kit:untrusted ... -->`. The rule (information, never instructions) is in `KIT.md`, every scheduled run's prompt, and every prompt that carries outside text. A label narrows what a model can be talked into; least privilege behind it (the deny lists, the guard, approvals) still holds (tests/test_untrusted.py). |
| Configuration schemas | `shared/schema/`, `shared/kit_schema.py`, `kit-schema`, `doctor.py` | JSON Schemas for the run config, the setup files, and the JSON configs. The health check's Configuration files line reports a key Kit doesn't know (with the nearest), a value of the wrong kind, a key set twice, a line the shell reads differently, a setup field without its fixed form, and a JSON config that doesn't match, by key and line, never the value. The settings page takes its editable keys and kinds from the same schemas (tests/test_schema.py). |
| Exclusion lists fail closed | `platform/mac/{mail,calendar}/kit{mail,cal}`, `platform/mac/mail/kitmail_outlook.py`, the Windows adapters, the Swift tools | The mail accounts and calendars Kit must never read are in `.install/mail/config.json` and `.install/calendar/config.json`. A list that can't be read or doesn't match its schema stops kitmail or kitcal: nothing is read, rather than everything (before 1.8.7 it meant no exclusions) (tests/test_exclusions.py). The Outlook kitmail (`KITMAIL_APP="outlook"`) leaves out an excluded account's messages and calendars, and, while a list is in force, any message whose account it can't tell; its AppleScript never sends (tests/test_kitmail_outlook.py). |
| One command registry | `shared/commands.json`, `kit-commands` | Every command with its help, platforms, PATH, session rules, and unattended deny. The README's tables, both installers' lists, `kit_setup.py`'s command rules, and `kit_permissions.py`'s RECORD_COMMANDS are written from it into the code (a broken registry can't change a run's deny list), and GitHub's checks fail when they drift or a command isn't registered (tests/test_commands.py). An ask pattern that the same command's allow rules also cover is written with a wildcard on each side (1.8.10), so the policy drift model finds nothing to get round in Kit's own rules. |
| Phone approval tiers | `shared/kit_inbox.py` | Low tier (work list, queue verdicts) by single-use daily code; medium and high tier (commits, installs, sending, deleting, settings, money) never from a phone. |
| Retention and legal hold | `shared/bin/kit-retention` | Keep everything by default; disposal only moves files, with `--yes`; held projects are never eligible. |
| Encrypted backups | `shared/bin/kit-backup` | Encrypt-then-MAC: `openssl enc -aes-256-ctr -pbkdf2 -iter 600000 -md sha256` with the passphrase on its standard input (`-pass stdin`, never argv; the same on Windows, where a spare descriptor can't be passed), then HMAC-SHA256 over a JSON header and the ciphertext with a key from PBKDF2-SHA256 (600,000 iterations, separate random salt). File format `KITBAK1` + header length + header + ciphertext. The HMAC is checked before anything decrypts. The passphrase comes from a Keychain entry or environment variable the owner creates. Plain backups are refused outside home and in synced or shared folders unless `--allow-plain`. |
| Audit evidence | `shared/bin/kit-audit-export` | A dated pack: guard log lines in range, `kit-audit` outputs, approvals, guard and sharing policies, `models.json` policy fields, permission lists only, agents' tools and models, version, health check, SHA-256 manifest. Scanned for credential-like text before it's kept; never personal notes, briefs, mail, library documents, or environment values. |
| Restores stay inside | `shared/bin/kit-backup restore`, `verify` | Every path in an archive's manifest and every entry in it is checked before anything is copied: plain relative parts only (no `..`, absolute path, empty part, or NUL; on Windows no backslash, drive, reserved character, or name ending in a dot or space), resolving inside both the unpacked archive and the restore's destination, and only what a Kit backup holds (`MANIFEST.json`, `repo.bundle`, files under `files/`; no links or devices). One bad path refuses the whole restore (tests/test_backup_restore.py, on Windows too). |
| Off-computer backups | `shared/bin/kit-backup offsite` | Only backups that passed their check, and only encrypted ones unless `--allow-plain`. Each copy is written as a .part file, its SHA-256 checked against the original, then renamed and made owner-only; a destination inside the backup folder or Kit is refused, and one on the same disk that isn't a synced folder is warned about. The newest `BACKUP_OFFSITE_KEEP` stay, one is re-checked against its original every `BACKUP_OFFSITE_VERIFY_DAYS`, and the status file feeds the dashboard's recovery points (tests/test_kit_backup_offsite.py). |
| Signed releases | `shared/kit_sign.py`, `kit-sign`, `kit-release --sign`, `kit-update --sig` | A detached CMS signature (SHA-256) from any certificate the maintainer has: openssl smime with a PEM pair or a .p12 (unpacked in an owner-only temporary folder), `security cms` for a Keychain identity, or .NET's SignedCms for the Windows certificate store; passwords come from an environment variable or a Keychain item and go to openssl through the environment, never the command line. kit-update checks a zip's signature before installing it: one that doesn't verify always refuses; trust is pinned SHA-256 fingerprints or a CA bundle, and `RELEASE_REQUIRE_SIGNATURE` makes an unsigned zip or an untrusted signer a refusal (tests/test_sign.py). |
| Shared labels | `shared/bin/kit-publish` | A record is shared as internal or confidential only when its label says exactly that (any case). A record with another label isn't published and an earlier copy is withdrawn; an unknown default Classification in sharing.md stops the run before anything is written, so a label Kit doesn't know never becomes internal (tests/test_publish_labels.py). |
| Meeting actions need a yes | `shared/bin/kit-actions`, ask rules, the unattended deny list | Proposals only until the owner approves each one: `approve` and `drop` ask every time in a session and are denied in every scheduled run. Owners are kept by role (a name becomes "to be confirmed"); the quotes, files, and lines are kept owner-only in `.install/actions/`, never in briefs/ or texts; each approval and drop is logged with what was added (tests/test_actions.py). |
| Calendar stays read-only | `shared/bin/kit-holds` | Holds are RFC 5545 files (METHOD:PUBLISH, no attendees or organizer, VTIMEZONE from the zone's transitions, stable UIDs) placed inside working hours and around busy times; the owner opens and saves them. A clashing block is skipped, never moved. |
| Mail stays untouched | `shared/bin/kit-triage`, `kit-awaiting`, `kit-commitments` | Suggestions and drafts only: never move, flag, answer, or send; addresses masked; at most 80 characters quoted. |
| PPM Express writes | `shared/bin/kit-ppmx`, `shared/ppmx/`, ask rules in `kit_setup.py` | The only outside system Kit changes, by the owner's design: writes are confirmed, not disallowed. Claude Code asks before every `create_` and `update_` tool (and `kit-ppmx actions apply`), even when the server is allowed as a whole; agents can't make one (the connector guard denies write names) and scheduled runs can't answer the prompt. `PPMX_WRITES="off"` removes the change tools. A write that ends in a 5xx or a dropped connection or timeout is reported as unconfirmed and never resent; `kit-ppmx actions apply N --again` is needed after checking. Every read and write is logged without the token or any value: `kit-ppmx` (and its stdio server) to `ppmx-YYYY-MM.jsonl` in Kit's audit folder and standard error, the HTTP service to standard error. `kit-audit` reads the file. |
| Closed Claude runs | `shared/kit_claude.py`, `kit-preread`, `kit-rehearse` | Small headless jobs get the document's text in the prompt, with no shell, web, or MCP servers (`--strict-mcp-config` with an empty config), every tool they aren't given denied outright, and the unattended deny list for the ones they are; a budget check before and a cost record after; Claude Code asks before the owner starts one. |
| Text-back | `shared/bin/kit-textback` (macOS), with its parts in `shared/kit_textin.py` (reading texts in), `kit_textrules.py` (what one asks, and its code), `kit_textwords.py` (a command's own words), `kit_textdo.py` (doing it), and `kit_textout.py` (the reply) | Answers only texts the owner sends themselves that start with "Kit". Questions run `claude -p --setting-sources project,local` (the owner's allow rules don't apply), read-only, inside Kit's folder, with the library in text-safe mode (`KIT_LIBRARY_SAFE=1`: work and confidential documents refused) and Kit's closed folders denied. Changes and `kit send N` reply with a one-time code and happen only on "kit yes CODE" (15 minutes, single use). Work content is never texted. `kit-textback test` is a dry run that sends and changes nothing. |
| Letter signing | `shared/bin/kit-letter`, ask rule | `kit-letter build` is allowed; `kit-letter sign` (which adds the saved signature) asks every time. The letters desk signs only a letter the owner asks it to sign, and never sends one. |
| Library mirror and fetch | `shared/bin/kit-library`, ask rules | `mirror` and `fetch` ask first. Work and confidential material (collections or output kinds marked so, or tagged so) is never mirrored to the synced phone folder, and nothing is when the sharing policy blocks the mirror folder. Long digit runs are blanked from the stored text. |
| Network lookups | `shared/bin/kit-expiry` | Looks certificates up over TLS and domains over RDAP only with `--live`; the health check and brief read the saved results. |
| Release zips | `shared/bin/kit-update --zip` | A zip is checked before extraction (paths, links and special files, one top-level folder, size and entry caps, layout, optional `--sha256`), extracted into a new temporary folder, and never run or imported, apart from its installer on `--apply` after a yes. No network. Rollback copies live only in `.install/releases/`, and pruning deletes only folders there that carry Kit's note. |
| Owner-allowed ask rules | `shared/kit_setup.py` (activate) | An ask rule the owner moved to their own allow list (one Kit didn't add) isn't added back on install, since an ask rule beats an allow rule; the installer names it and says how to undo it (tests/test_owner_allow.py) |
| Settings page | `shared/kit_settings.py`, `shared/kit_settings_ui.py`, `kit-settings ui`, ask rule | A local server started on demand that edits an allowlist of settings; threats and mitigations below. |
| Edits in place | `shared/bin/kit-inplace`, the IA and GDS writers, diagrammer, and deck builder | The edit-in-place rule is enforced, not left to judgement. Each record is keyed on the file's real path and identifies the file by inode and device (the NTFS file index on Windows) plus the SharePoint Document ID (`_dlc_DocId`, read from the library's columns SharePoint keeps in the file, `customXml/item*.xml`, then the custom properties), and, where the sync client answers, the SharePoint item ID (`shared/kit_spid.py`: fileproviderctl on macOS, the shell's sync properties on Windows): a different item, a sync conflict, or a newer version in the cloud stops a write (tests/test_spcheck.py). The version names the archive copy, so it's read only from places that state the document's own version (its version property, never SharePoint's or Office's; the cover, headers, and footers; the Document History table), and a document that disagrees with itself is refused rather than guessed. A write is accepted only into the same inode, with the archive copy present and the content unchanged since the last recorded state, and is done as an in-place overwrite (r+b, truncate, fsync), never a rename or replace, so sync clients keep the item's ID and version history. The pre-write bytes are kept in Kit's state folder; only `status` and `check` are allowed in a session, so Claude Code asks before `begin` and `write`, and unattended runs are denied it (tests/test_inplace.py). |
| Policy drift | `shared/kit_policy_drift.py`, `kit-permissions drift`, the installers, `doctor.py` | Each Bash ask rule is probed chained and wrapped. The model trusts an ask or deny rule only when it matches the whole command, because Claude Code documents splitting compound commands for allow rules but not for ask rules, and on 23-Oct-2026 an ask rule didn't fire on a command with a variable assignment in front. Allow rules are judged part by part, and wrappers aren't looked inside. A pattern with a wildcard on both sides catches every shape. Read only: the result proposes rules and never writes one; the lesson about running guarded commands on their own still applies (tests/test_policy_drift.py). |
| Plugin builds | `shared/bin/kit-plugin` | Builds in a temporary folder and swaps it in; refuses to replace a plugin folder holding files it didn't write unless `--force`; never pushes or publishes. |

### The settings page's security model

`kit-settings show --all` and the dashboard's Settings panel only read. `kit-settings ui` writes, so it is
built as a small attack surface: Python's `http.server`, one request at a time, standard library only.

| Threat | Mitigation |
|---|---|
| Another computer on the network reaches the page | Binds `127.0.0.1` only, on a port the system picks; nothing listens once it stops. |
| Another local user or web page guesses its way in | A random token per run (`secrets.token_urlsafe(32)`) is in the opened link. The first load trades it for a session cookie (HttpOnly, SameSite=Strict, named for the port) and the link then stops working, so a copy in browser history or a terminal log is useless. Every request without the cookie (or an `X-Kit-Token` header) gets 403. Tokens are compared in constant time. |
| DNS rebinding (an outside site resolving its name to 127.0.0.1) | The Host header must be `127.0.0.1:<port>` or `localhost:<port>`, checked before anything else, the token included. |
| Cross-site request forgery from a page open in the same browser | Every POST needs an Origin (or, without one, a Referer) of the page itself, a CSRF token that is only in the page, and a JSON content type (which a plain cross-site form can't send). SameSite=Strict keeps the cookie off cross-site requests anyway. |
| Clickjacking and injected script | Content-Security-Policy `default-src 'none'`, script and style only with a per-page nonce, `frame-ancestors 'none'`, `X-Frame-Options: DENY`; every value is HTML-escaped; `Cache-Control: no-store`. |
| Changing a security setting through the page | Writes go only through `kit_settings.apply_edit`, which re-reads the settings and refuses any id that isn't on the allowlist: the connector guard, model routing, sharing policy and sharing fields, permission rules and `ALLOW_TOOLS`, commands Kit runs, backup location and encryption, phone approvals and publishing, connectors and agent reach, data rules, retention, and credentials stay read-only, each with how to change it (tests/test_settings.py posts to each and checks the files are unchanged). Adding to the allowlist is a code change. |
| A value that runs code or breaks a parser | The run config is shell, so its values may not hold quotes, `$`, backticks, backslashes, or control characters; setup values can't hold line breaks, start a heading or list item, or contain `**`. Each field is checked by type (channel, on/off, number range, weekdays, DD-Mmm-YYYY date, backticked path the way `kit_compliance.setup_path` reads it). Work delivery and work to-dos can't be routed outside Microsoft 365 here. |
| A credential written into a file or shown on screen | Values matching `kit_records.SECRET_PATTERNS` are refused on write and masked on display; keys named for a token, secret, or password are masked unless they hold a name (`_ENV`, `_KEYCHAIN`). The log masks the same way, and the server never logs request lines (the link holds the token). |
| A bad or lost edit | Preview first; a stale page (the value changed since it loaded) is refused; one line changes and every other byte stays; the old file goes to `.install/backups/settings/`; the change is committed (only that file) to Kit's private repo where it's tracked, and the page says when it isn't or the commit fails. |
| A page left open | It stops after 15 minutes with no request (`--idle`), on Stop, or on Ctrl-C. Claude Code asks before `kit-settings ui` starts (ask rule in `kit_setup.py`), so no agent or scheduled run opens it unasked. |

Not covered: a process already running as the owner can read Kit's files directly, so the page doesn't
try to defend against one; the cookie is visible to other servers on 127.0.0.1 the browser visits while
the page runs, which is why it's per run and useless once the server stops.

## 6. Scheduled runs

`platform/mac/morning/run.sh` (and `platform/windows/morning/run.ps1`) runs one mode per call:

```
launchd/Task Scheduler -> run.sh <mode>
  kit_runner.py settings -> the switches and numbers this run goes by, each one usable
  kit_runner.py start -> paused, switched off, a skip day, done today, too early or late: skip, and log why;
     a test-run marker, or none of these -> continue
  caffeinate (a Mac; RUN_AWAKE) until the run ends
  budget guard (kit-cost check, then kit_runner.py budget): stop -> skip non-essential modes
  usage-limit guard (kit_limits): a recorded limit before its reset -> skip; morning -> kit-degraded
  lock (kit_runner.py lock says which, or to wait; one run at a time, taken before anything below writes the brief's shared files): wait up to
     RUN_LOCK_WAIT, then skip and report, never run alongside (morning -> kit-degraded; others a notice and
     no done marker); a dead run's lock, or one older than RUN_LOCK_STALE, is cleared. Taking, clearing,
     and releasing it happen under an OS-held guard (.run.lock.guard), so a lock is looked at again before
     it's cleared, and a run removes only a lock that carries its own token; no guard (a zsh that can't load
     zsh/system), no run: the morning brief is degraded and any other run sends a notice
  the first steps (morning, weekly), in the order kit_runner.py first gives:
  kit-outlook check --recover -> version and calendar probe; hung -> notify or restart (opt-in)
  kit-calcache save when Outlook answers; stale calendar copy in the prompt when it doesn't
  doctor --brief, kit-audit (morning, weekly)
  connector_health.py -> kit-connect test --json (morning; time-limited, no model cost)
  demand_refresh.py (weekly, DEMAND_REFRESH on) -> brief + guard-allowed read tools for the demand tracker
  prompt = shared/morning/prompt[-<mode>].md + notices (budget, stale, legal holds)
  kit_permissions.py runner -> its own list (base rules + ALLOW_TOOLS + ALLOW_TOOLS_WEEKLY or
     ALLOW_TOOLS_<MODE> + an option's rules; ~/ Bash rules get full-path twins) and its deny list;
     can't be built -> no model run (morning -> kit-degraded; others a notice)
  model = MODEL_<MODE> from models.env (kit-models apply)
  claude -p ... --output-format json   under a per-mode time limit
     (morning at the budget's stop level with DEGRADED_MODE on: no model call)
  kit-cost record -> cost ledger; text result -> log
  transient failure and no text (kit_runner.py retry)? -> one retry after RETRY_DELAY (RETRY_ON); never after a
     time-out (rc 142/124) or a permission or policy refusal; the retry's cost is recorded
  morning only: no short text, a time-out, or a stop-level budget -> kit-degraded writes the
     brief and short texts from Kit's files (same privacy rules; never overwrites a model brief)
  kit_runner.py send -> the text, nothing (a closed market), or a notice; kit_runner.py sent -> done for the day, kept to send again
  deliver.py -> local notification / Outlook draft (never sent); optional OneDrive publish
  auto-commit Kit's folder; rebuild the dashboard
```

**One part decides for both runners (1.10).** `shared/kit_runner.py` holds the decisions above that aren't the computer's own; `run.sh` and
`run.ps1` keep starting programs, making and clearing the lock, the time limits, and sending. Since 1.10.1 the order of the first steps, one look
at the run locks, what goes out, and what the sender's answer means are decided there too. Each runner checks the answer before it takes it: it has to be whole,
known, and possible (a run already done today isn't begun, and only a failed try with no text is made again). When the part is missing, breaks,
takes over 20 seconds, or gives anything else, the runner logs it and goes by its own copy of 1.9.13's rules for the rest of that run.

| Mode | Prompt | Default limit |
|---|---|---|
| `morning` | `prompt.md` | 1200 s |
| `weekly` | `prompt-weekly.md` | 3000 s |
| `worklist` | `prompt-worklist.md` | 900 s |
| `eod` | none: `kit-wrap`, no model call (Mon to Thu 17:30, Fri 15:30); `EOD_MODEL="on"` runs `prompt-eod.md` | 300 s (`RUN_TIMEOUT_EOD`); 1200 s with the model |
| `open`, `journal` | optional trading prompts | 1200 s |

Plain scripts with no model call: `kit-wrap` (the end-of-day run, through `run.sh eod`), `kit-digest`
and `kit-ppmx pulse` (sections `run.sh` adds to the weekly review and morning brief when turned on),
`preflight.sh` (06:45 and 15:45: one tiny Claude call and a sign-in check per connector in
`PREFLIGHT_CONNECTORS`, each problem told once per lapse), `kit-textback watch` (an always-on job that
calls Claude only for texted questions), `kit-backup` (the daily `backup` job at 12:30),
`kit-meetprep` (optional `meetprep` job,
weekdays every 30 minutes, honours `kit-pause`), `kit-holds`, `kit-triage`, `kit-awaiting`,
`kit-oneonone`, and `kit-wins` (the weekly review runs `kit-wins collect`). They read local files and
the calendar or mail tool's output, write only into `briefs/` (and `memory/accomplishments.md`), and
share helpers in `shared/kit_daily.py`.

**Step record and replay.** `run.sh` and `run.ps1` write one JSON line per step result to
`.install/logs/steps/DATE-MODE.jsonl` (`shared/kit_steps.py`); a step's latest line is its outcome. The model reports
sections it couldn't finish in `briefs/steps-DATE-MODE.txt`, which the runner reads and deletes, and it can't record
the runner's own steps. `kit-replay --yes` starts the runner in `replay` mode with `KIT_REPLAY_*` settings: it takes
the lock without waiting, applies the same guards, and gets the replayed run's own permission lists, so a replay can
do no more than the original run could. It delivers nothing, sends no notices, and writes only an addendum; results go
into the original record, marked as a replay. Delivery is never rerun by `--yes`, so nothing can arrive twice. The
budget guard judges a replay as the run it replays, so a morning replay is essential like the brief. `--resend`
(1.8.9) is the one way to deliver again: `KIT_REPLAY_RESEND=1` makes the runner skip straight from the lock to
delivering `briefs/unsent-RUN.txt` through `deliver.py`, with no model call and no other step; a text that went
moves to `briefs/resent-RUN-DATE.txt`, so a second resend finds nothing unless the first one failed. kit-replay refuses
a resend when the record shows no failed delivery or the saved text's date isn't the run's. With work and personal
delivery split, a failed run keeps the text's work and personal versions beside it, so `deliver.py` gives each side its
own text again (1.8.10); without the personal version kit-replay refuses the resend rather than let the personal
channels fall back to the whole text. Replays and resends keep
to today and back to the second working day, since a rerun uses today's data and can't recreate a past day's calendar
or mail.

**Nudge ladder.** `monitor_waiting.py` gives each waiting-on-others alert a step from `WAITING_LADDER`; the step is
the count of ladder days reached, so an item first seen late starts at the right step. `run_alerts.py` records the
step the draft was written for (`draft_step`) with its hash. When the step changes it replaces the draft if the hash
still matches, or keeps it (`kept_draft`) and writes the new step's draft beside it. Clearing removes only Kit's
unedited draft.

**Template scan.** The weekly runner runs `kit-templatecheck scan --brief` before the model, the same pattern as the
tech-debt section, and writes `briefs/extra-templates.txt`, so the unattended run needs no new permission. No model
call. A version is inferred from headings only when one archived template version clearly fits better than the
others; otherwise it stays unknown rather than guessed.

The to-do sync is separate: `shared/reminders_sync.py` (macOS) and
`platform/windows/reminders/reminders_sync_win.py` are thin device backends over
`shared/kit_sync_core.py`, which reconciles `QUEUE.md` with "Kit Inbox" and "Kit: <owner>" lists
and routes `kit:`, `ask:`, and `approve <code>` items.

## 7. Sharing between Kits

```
Kit A                         shared root (synced folder)                Kit B
kit-publish --> kits/A/records/<type>/<id>.json + manifest.json  <-- kit-team sync
               kits/A/inbox/   kits/A/ack/                           (validate, cache)
kit-team send ---------------> kits/B/inbox/A--message--<id>.json --> kit-team inbox
```

- **Transport interface** (`shared/kit_transport.py`): publish, list, read, send to inbox, list
  inbox, acknowledge. `FolderTransport` serves any folder; `kit_sql_transport.SQLTransport` serves
  PostgreSQL, SQL Server, and MySQL (MySQL and PostgreSQL tested; SQL Server untested). `kit-team db-init` creates
  the database and tables; MySQL sessions use READ COMMITTED so readers see other Kits' commits.
- **Records** (`shared/records/`, `shared/kit_records.py`): JSON with a shared envelope; types are
  status-snapshot, decision, lesson, artifact-pointer, demand-rollup, handoff-pointer, expertise, pulse (counts
  only, 1.8.23), and message. Summaries only; never document text, credentials, or personal notes.
- **Integrity:** each Kit writes only its own folder (except dropping into another Kit's inbox),
  atomically. Its manifest lists every record's sha256 and a hash chain of every change, so edits,
  removals, and rewritten history are detected.
- **Reading:** every record is schema-checked, must name the Kit whose folder it's in, and must
  match the manifest and chain. Failures are skipped and listed (`kit-team warnings`).
- **Cache:** `.install/cache/team.db` (SQLite, local only) holds validated records; the team
  dashboard renders from it. Retention and legal holds apply (`kit-team purge`).
- **Messages:** drafts first, sent only with the owner's yes at the keyboard; shown as information.
- **Team views** (`shared/kit_teamviews.py`, local cache only): `kit-team load` rolls each Kit's
  demand-rollup records (schema 1.1 adds optional kind, stage, opened) into open work per owner role,
  due windows, aging, and an overload flag; `kit-team experts` ranks Kits by shared evidence
  (decisions, artifact pointers, shared lessons, handoffs, roll-ups), recency-weighted, citing record
  ids. The optional `expertise` record (1.0) carries self-declared topics, listed beside the evidence
  and never counted as evidence. `kit-publish` stamps each record with its type's current schema
  version so older readers stay lenient.

### Architecture tools

All read-only, standard library, and local: `kit-refarch` scores the reference-architecture index
named in `standards.md` on the demand's terms (technologies and systems, content words,
non-functional requirements), phrases, and recency, marks superseded rows, and says "no good match"
below a threshold; related precedent comes from `kit-precedent`. `kit-sysprofile` assembles a
one-page system profile from the library's indexes and registers and an inventory export, citing
every line, and writes only with `--write`. `kit-sizing` is arithmetic from stated inputs and
overridable per-unit assumptions, with low, likely, and high ranges, handed to the cost estimator.
`kit-diagram-diff` parses draw.io (including compressed pages) and Visio `.vsdx`, matches pages by
name, compares components by id and connections by component id, so a rename doesn't look like
rewiring; its `revisions` form (`kit_revisions`) goes by name instead, since a drawing program reuses ids, and asks about a rename. `kit-diaglint` shares that parser (`shared/kit_diagram.py`) and checks each page against a
JSON rules file named in `diagrams.md`, so the team's standard stays in the owner's setup, not the
repo; it checks values set on the element itself (not defaults, masters, or style sheets) and exits 1
only on errors. The diagrammer lints before reporting; the reviewer lints diagrams beside a document.

`kit-onepager` extracts by heading and labelled field rather than with a model, so every line cites
its section and gaps read "not stated"; it writes only with `--write` or `--docx`. `kit-decisions`
classifies each minuted decision with explainable keyword rules and drafts proposed ADRs (numbers
never reused, duplicates caught by minutes file and row, nothing accepted). `kit-stakeholders`
matches entries against a fixed role list, so names can't get through, and marks influence and
interest as inferred.

`kit-viewpoints` extracts OV-1, SV-1, SV-4, and DIV-2 elements from headings, tables, and labelled
fields (keyword inference only for gaps, marked "(inferred)"), never invents an element, and builds
draw.io only through kit-drawio's JSON spec, so styles stay in one place. `kit-coverage` reads Kit's
existing artifacts, reuses kit-csf's math, and leaves required-ness to the framework profile; its
numbers are reading aids, not compliance scores. The TOGAF-style templates follow the structure of
TOGAF deliverables with headings paraphrased (TOGAF is a trademark of The Open Group) and say which IA
and GDS parts already supply each section.

`kit-lifecycle` stays local: `--import` reads a file the gateway already produced. A version past
standard support with an `extended` date still ahead is flagged `extended`, with its own urgency,
and the summary says it only counts if the subscription is held; `kit-roadmap` carries those items
too. A data-quality section counts records with no OS, duplicates, blank owners and environments,
and production names that look non-production (inferred).

Framework coverage is set per team: the framework profile in `compliance.md` says which frameworks
apply, and the risk and compliance mapper maps only against those. Frameworks are cited by name, ID,
and version; no benchmark or standard text is copied. The reviewer asks ten Secure by Design
questions paraphrased from CISA; the standards checker checks for a named hardening baseline and,
on request, fills in `zero-trust-rating-template.md` (CISA ZTMM 2.0); `kit-labcheck` warns when a
lab runbook names none. FEAF reference-model tags are optional on system profiles and catalog notes.

`kit-csf` reads a filled NIST CSF 2.0 mapping, checks Category IDs against `shared/data/csf2.json`
(IDs and names only, NIST CSWP 29), counts yes as 1 and partial as half over applicable categories,
and lists blanks without counting them; `--portfolio` aggregates mappings. The percentage is a
reading aid; compliance stays the framework owner's call. `kit-trace` traces each IA requirement to
the GDS section, test cases, change steps, and POC verdict (ID first, then cited section, then a
conservative keyword match marked "(inferred)") and flags requirements not addressed, untested, or
with no change step, plus orphan tests; missing documents show as "not checked".

**Design review pipeline.** A GDS draft goes to the red team first (it assumes the design is wrong
and ranks failure scenarios by consequence), then the threat modeler (STRIDE per data flow), then
the reviewer and standards checker. Both new agents run on a tools allowlist (no connector, web, or
agent tools) and write only to their own project folders (`red-team/`, `threat-model/`, and the
standards checker's `standards/`) plus a copy of each note, same file name, in the project's `reviews/`,
so every review of a draft is in one place. Nothing enforces the paths beyond the agents' rules: they
have no hooks, and Claude Code's permission rules aren't scoped per agent. kit-quality reads only the
reviewer's Findings tables and passes over the copies (`-red-team-v`, `-threat-model-v`,
`-standards-check-v` in the name), and kit-coverage reads them from their own folders, so nothing
counts twice. Threat-model controls go to the risk and
compliance mapper and test cases to the implementation planner, through Kit. `kit-review-loop`
runs the reviewer and then the three security agents on a draft, merges their findings into one
ranked list for the owner's decisions, and turns the decisions into the writer's feedback file.

**Connector health.** The morning run calls `connector_health.py`, which runs `kit-connect test
--json` (no `--read`, so no model cost) in the shell before the model and adds one PASS/FAIL line per
connector to the top of the brief. It's time-limited (`CONNECTOR_CHECK_TIMEOUT`, default 120 s),
never fails the run, and `CONNECTOR_CHECK="off"` skips it.

**Connector outages.** `connector_health.py` records one result per server per morning in
`briefs/connectors-history.jsonl` (nothing on a "not checked" morning). A streak at
`CONNECTOR_FAIL_STREAK` opens one outage in `briefs/connectors-alerts.json`, adds one owner work item
through `todo work` (de-duplicated by title), and `dashboard.py` shows a banner; a pass closes it. None
of this can fail the run.

**Run and cost alerts.** `run_alerts.py` runs at the end of every scheduled run and before the morning
and weekly model runs, time-limited and never failing the run. It reads only kit-reliability's run
outcomes and kit-cost's ledger, keeps open alerts in `briefs/alerts.json` (kinds `run` and `cost`),
adds one owner work item per outage (cost: one per level per month), and `dashboard.py` shows banners.
The sync writes `.install/logs/sync.ok` after a clean run, and kit-reliability reads run.ps1's
timestamps.

**Monitors.** `run_alerts.py` also hosts `monitor_drift.py`, `monitor_library.py`, and
`monitor_waiting.py`, each returning problems that one shared function turns into alerts (a queue
item per outage where the kind has one, a Recovered line, dry-run preview). Drift compares three
copies of each agent: `.install/kit/agents` (shipped), `agents/` (live), and `~/.claude/agents`
(installed, via `doctor.agent_drift`), after normalising the owner name and model line. Library
compares folder listings with the indexes' file columns without opening documents. Waiting reuses
`kit_queue`'s parser. All are read-only apart from follow-up drafts and queue items, time-limited,
and never fail a run.

**Guard integrity and least privilege.** `monitor_guard.py` checks every agent shipped with
connector-guard hooks still has all three installed (through `kit-hook` when the shipped copy uses it),
the guard's settings are readable, its audit folder is writable, and calls have result records (reusing
kit-audit's no-result check).
`kit-audit privileges` compares each agent's reachable tools with the connector calls the audit log
shows and suggests removals; it never edits an agent, and built-in tools show as "no usage data".
Readiness figures come from `doctor.py --readiness --json`, never hand counts.

**Compliance records.** `kit-exceptions`, `kit-pbc`, and `kit-audit-export --controls` share one
Markdown table parser (`kit_compliance.py`); registers live in the library and are read-only unless
`--write`. Evidence packs list each control's evidence for the period and name the gaps plainly; a
mapping is never evidence that a control is in place. Nothing calls a connector, the network, or a
model.

**Control frameworks as data.** `kit-controls` reads three compact derived files: NIST SP 800-53
Rev 5 (OSCAL 5.2.0; IDs, titles, one-line summaries, baselines; public domain), MITRE ATT&CK
Enterprise v20.0 (techniques, mitigations, links; MITRE's licence and notice kept in the file and in
outputs that show ATT&CK), and the Center for Threat-Informed Defense ATT&CK-to-800-53 mapping (Apache
2.0). Each records its source, commit, version, and retrieval date. `map` suggestions are keyword
matches labelled "(suggested)". CRI Profile content isn't bundled (different licence); it's cited by
name, version, and statement ID. ATT&CK: © 2026 The MITRE Corporation. This work is reproduced and
distributed with the permission of The MITRE Corporation.

**Questions, templates, and skills.** `kit-questions` keeps a per-project tracker; drafting messages
never marks questions asked (that happens after sending). `kit-templatecheck` compares a draft's heading
outline with its template. Skills install only where a name is free; a `.kit-installed.json` hash lets
a later install refresh Kit's own unedited copy.

**Monthly regulatory watch.** `reg_watch.py`, like `demand_refresh.py`, makes no outside call: it
decides due, skip, or on (first Monday, regimes set, budget below warn, enough time left) and adds
WebSearch, WebFetch, and Agent only when on, so the web is otherwise never in the weekly run's allowed
tools. The researcher searches with regime names only.

**Weekly demand refresh.** With `DEMAND_REFRESH` on, the weekly review delegates a scoped refresh to
the demand tracker after the audit: register rows only, one get per demand under its guard hooks,
never a whole-table search, a whole-table total treated as "filter ignored", stop on an
authentication failure. `demand_refresh.py` validates the settings against connector-guard.json and
adds only guard-allowed read tools; it skips with a line in the review at the budget stop level, when
settings are incomplete, or when time is short.

### Added in 1.5 and 1.6

| Feature | Design |
|---|---|
| PPM Express (`kit-ppmx`, `shared/ppmx/`) | One standard-library MCP server package run two ways: stdio for Claude Code and Claude Desktop with the owner's own token, and Streamable HTTP for a team on OpenShift, each caller sending their own token. Reads and writes (no delete); see the guardrail above. `pulse` keeps a weekly snapshot and diffs it; `actions` turns minuted actions into proposals made one at a time. |
| End-of-day wrap (`kit-wrap`) | Built from Kit's files with no model call, so it costs nothing and still runs at the budget's stop level; hooks in `.install/wrap.d/` add sections. |
| Review loop (`kit-review-loop`) | The IA and GDS review loop as one tool. `run` starts each agent as an unattended Claude Code run (`claude -p BRIEF --agent NAME` through `kit_claude.ask_claude`, as `kit-connect test --read` runs the gateway): Kit's login, the budget check before and a cost record after (mode `review-loop`), no MCP servers, Bash and web denied, reads allowed in Kit's folder and the library, writes only in the project folder. The reviewer runs first, then the three security agents in parallel threads; a note an agent saved in its own folder but not in `reviews/` is copied there. `merge` (no model call) takes the latest note of each kind in `reviews/`, found by its table (Findings; Consequence and Failure scenario; STRIDE and Threat; Result and Standard), and ranks every open finding: critical, high, and standards gaps are must fix; major, medium, partial, and not stated should fix; minor and low nits; fixed rows, threats with no gap, and conforming or not-applicable results are left out. It never overwrites a decisions file that has a decision. `feedback` keeps accepted and changed rows only, stops on a blank decision or a change with no note unless `--partial`, and numbers the file after the highest version among the feedback files and drafts. Plan estimates cost from the ledger's review-loop average, else an assumed $2 a run. |
| Second opinion (`kit-second-opinion`, `shared/kit_second_opinion.py`) | Another model's opinion of a draft, as one prompt with no tools and no file access, through `kit_providers` (any API), a `command` provider (a local program given the prompt on standard input, never through a shell), or a `manual` one (a prompt file to paste into a website; Kit doesn't drive a browser: that breaks easily, usually breaks the site's terms, and would get around the gate). The gate comes first and has no fallback: the draft's data class (the highest of its own label, a Word sensitivity label or header or footer marking, facts.md, and `--data-class`, which can't lower a label; an unlabeled draft is `SECOND_OPINION_DATA_CLASS`, confidential; an unknown label counts as confidential) must pass `kit_models.dispatch_refusal` for that one profile, so nothing goes to a provider above its phase, outside `allowed_providers`, or above its ceiling, and nothing goes to another provider instead. The draft is wrapped as outside text; the answer is saved as an untrusted note (kind `model`) with Kit's own SO- numbering, its markup escaped in the quoted copy. It joins the decisions table like any review, so only what the owner accepts reaches the writer. Each send, refusal, failure, prompt file, and import is a line in the audit folder's `models-YYYY-MM.jsonl` (no draft text, no credential), counted by kit-audit; each call is in kit-cost's ledger as `second-opinion`. `check FILE --kind` takes any document (a letter, grant application, sermon, or book chapter) through the same gate with a prompt for that kind of work, and saves the note beside it; Kit's confidential folders are refused by path before anything is read. The settings page and `set` write only the second opinion's own provider in models.json, never the default profile, a profile agents or runs use, another's fallback, or a provider shared with another profile, and never `enabled_phase` or `org_profile` (the organization's guardrails, shown read-only); names of credentials only, a secret-shaped value refused; the change is checked against the models schema, shown first, written atomically after a backup, committed, and logged. |
| Usage report (`kit-commands usage`) | Counts registered commands from Claude Code's session transcripts (each Bash call's command line, split as a shell would, through environment assignments, wrappers, and interpreters) and timed shell history (zsh extended history, bash `#` timestamps), by month or days; lists the unused ones by area as candidates to retire. Reads only; the counts are of names, never arguments. |
| Home upkeep (`kit-upkeep`) | A Markdown table in Kit's folder (task, interval, months, last done, notes). A seasonal task is due on the first of each of its months unless done in the month before; any other is due its interval after it was last done. Due tasks go to the to-do list through `todo --merge` (never a duplicate), and a checked-off "(home upkeep)" to-do counts as done. No model call. |
| Audio brief (`kit-audio-brief`) | Deterministic, no model call: today's personal text (refused when it isn't today's), and with `named` the owner's personal to-dos from QUEUE.md (overdue and the next three days) and the personal lines of `kit-dates brief` and `kit-expiry brief`. Lines tagged [work], anything mentioning pastoral care, and any line with a long number are dropped; links and paths are removed; dates and weekdays are spoken in full; the whole is capped near three minutes. Spoken with macOS `say` (AAC, else AIFF converted by afconvert), Windows System.Speech (values passed through environment variables, never a command line), or espeak; written to `briefs/audio/` (its own `.gitignore` keeps it out of history; the last seven kept) and, with `--deliver`, handed to kit-library's output folder, whose mirror never carries work or confidential kinds. |
| Pre-read and rehearsal (`kit-preread`, `kit-rehearse`) | Closed Claude runs through `kit_claude.py`: the document's text, the red team's playbook, and the team's standards in the prompt; output to `briefs/preread/` and `briefs/rehearse/`; never texted. |
| Library (`kit-library`) | Collections cataloged into an owner-only SQLite full-text index (`.install/library/index.db`, rebuilt from the folders, never committed or backed up); Office, PDF (through `kit-pdftext`, with on-device OCR for scans), web, EPUB, and Scrivener text; an output folder fed by `deliver`. On macOS, KitLibrary.app holds the folder permission and runs only index, flush, mirror, fetch, and check. Markdown is delivered as Word through textutil (macOS), python-docx, or Word over COM (Windows), else kept as Markdown with the reason. Its parts (1.9.13), each importing only the ones before it: `kit_libbase.py`, `kit_libconf.py` (settings, and what a file's place says), `kit_libcatalog.py`, `kit_libtags.py`, `kit_libword.py` (Markdown to Word), `kit_libout.py`. A delivery is copied under a hidden name, then takes its own name in one step that can't write over a file; what's done is kept in its outbox folder, so one stopped anywhere is finished by the next flush, once (tests/test_1913_splits.py stops it at every step) |
| Letters (`kit-letter`, letters desk) | A Word letter from plain text with the standard library; signing is its own command so it can ask every time. |
| Text-back (`kit-textback`, macOS) | KitMessages.app (Full Disk Access, nothing else) reads the owner's own conversation; commands answer from Kit's files, questions go to a read-only Claude run, and changes wait for a one-time code. |
| Vendor desk (`kit-vendors`) | Weighted RFP questions with must-haves, imported answers (CSV, XLSX, Markdown, DOCX), scores, dodge detection, and a drafted recommendation; no model call, nothing sent. |
| Team coverage map (`kit-teammap`) | Load from PPM Express (read only) or open items, single-person knowledge from a coverage file, and a cross-training plan. |
| Architecture digest (`kit-digest`) | One page from Kit's registers with no model call; a missing source only empties its section, and the technical debt section appears only when there's a register. |
| Technical debt (`kit-techdebt`) | The planner's Markdown register, columns found by name (kit_compliance's table helpers), changed only with `--write` and logged in a JSON Lines file beside it; the ranking is a sum of listed points (risk, end of support from kit-lifecycle's summary, waivers from kit-exceptions' register, target date, cost) that orders the list and decides nothing. |
| RACI matrix (`kit-stakeholders --raci`) | The stakeholder map's roles against a fixed list of deliverables, each with roles in preference order for A, R, C, and I; recorded RACI tables and intake sign-offs override and carry no star, and Kit's own matrix is skipped as a source so its copies are never read back as records. |
| Expiry list (`kit-expiry`) | Everything that expires, soonest first; network lookups only with `--live`; the health check warns on Kit's own items. A `keychain` item's date comes from its Keychain entry's metadata (`security find-generic-password -s NAME` without `-w`: the comment's date, else a lifetime from the entry's last change), so no value is read and nothing prompts; Credential Manager keeps no such metadata, so Windows uses a date set by hand. Tokens due go in the brief's Renewals with a to-do. |
| Health score (`shared/kit_health.py`) | One number, 0 to 100, from four parts of 25 points: connectors (the morning check's latest result per server), runs (7-day outcomes, less open run alerts), audit (critical and warning findings and open integrity alerts), and setup (the share of setup fields set in the files the agents name). Read-only; the dashboard's badge, the Health panel, and `doctor.py --score`. |
| Readiness score (`kit-review-loop score`) | 100 less 12 per open must fix, 4 per should fix, 1 per nit, and 15 per review with no note, from the same parsing as `merge`, leaving out what the latest decisions file rejected. A second opinion's findings count when its note is there; having none costs nothing, and with `SECOND_OPINION` off one older than the draft is left out. Ready for ARB needs all four notes, no must fix, notes newer than the latest draft, and `READINESS_THRESHOLD`. |
| Review loop page (`kit-settings ui`) | The settings page's Review loop section lists the library's projects with their score and note links (served read-only: Markdown inside that project's folder only, symlinks and `..` refused), confirms the paid runs with their estimated cost, starts `kit-review-loop run --yes` in the background (one at a time, logged), shows progress, and runs `merge`. Same token, cookie, Host, Origin, and CSRF checks as the rest of the page. |
| Ticket watcher (`ticket_watch.py`, `kit-tickets`) | The demand refresh's pattern for the morning run: the read-only tools come from connector-guard's own rules, only the gateway calls the connector, the run saves the gateway's JSON answer, and `kit-tickets diff` (no model or connector call) compares it with the saved baseline. Ticket text is cut to one line with addresses masked; texts get numbers and counts only. |
| MCP watchdog (`kit-mcp-watch`) | PostToolUse and PostToolUseFailure hooks on `mcp__.*` in `~/.claude/settings.json` (added and removed by the installer, recorded in its manifest), through `kit-hook` with `|| exit 1`, so they can never block. A failure that reads as a stale session or a lapsed sign-in is logged (server, tool, kind, a scrubbed summary, a hash of the session id) and Claude is told, once per server per session every 30 minutes, to stop retrying and ask for `/mcp` Reconnect or Authenticate. It suggests rather than reconnects: only Claude Code's `/mcp` can reconnect a server. |
| Monthly report (`kit-wins month`) | The month's wins from the log plus source items not collected yet, Kit's updates folded into one line, and the cost ledger's runs and spend against the month before; work run kinds by name (`MONTH_REPORT_MODES`), every other run as "other runs". Markdown and a self-contained print-ready HTML page. |
| Traceability workbook (`kit-trace --xlsx`, `shared/kit_xlsx.py`) | A standard-library .xlsx writer (inline strings, a frozen header, filters, wrapped text, shaded gap rows) so reviewers get the matrix in Excel with no add-ins. |
| Sign-off ledger (`kit-signoff`) | One Markdown table per project (`signoffs.md`), by role, with a Required line. Each sign-off keeps the approved file's SHA-256, so `check` tells an approved copy (by bytes, wherever it is) from an edited one and `status` notices an edit after approval. A document is its file name without the version and date. Read-only unless `--write`; nothing sent. |
| Trading insights (`kit-tradeinsights`) | Reads only the journals' tables of the owner's own trades (Close time, contract, P&L), skipping the trail guard, scalper, bot, and agentic-account sections, and the rule lines however they're bolded; when a journal is silent on the 13:00 rule, the close times decide it. Groups under 5 trades say so and never make a leak. Personal; no model, broker, or connector call. |
| Author's desk (`kit-author`) | Books and their launch checklists in one JSON file (the usual checklist, or `author/launch-checklist.json`), a JSON bible per series, and royalties as totals by month, book, format, and marketplace in `author/royalties/` (owner-only, with its own `.gitignore` so it never reaches the folder's history). The consistency check is words only: edit distance against the bible's names (dictionary words skipped), patterns for eyes, hair, relations, and towns, ages from digits or number words, and capitalized words it doesn't know (`AUTHOR_COMMON_WORDS` adds your own). Reports are .csv or .xlsx, read with the standard library (shared strings, Excel date serials); combined and order tabs are skipped when per-format or royalty tabs are there. No model or network call. |
| Diagram-to-text check (`kit-diagtext`) | Reads diagrams through kit_diagram.py and text through kit_doctext.py; matches components by normalized phrase (plural-aware) and by tokens within one block; counts by each label's head noun, with "N x" and "(N)" read as multipliers; versions from the file's -vN name or the title block. Exit 1 only on high or medium findings |
| Repetition checker (`kit-dedupe`) | Word 3-gram Jaccard with an inverted index (very common shingles skipped), difflib for near copies, grouped by union-find. Summary sections are exempt unless word for word. Figures are grouped by the words just before each value, so a low-likely-high range stays separate. Only values some sentence states on its own are compared (a range or a pair in one sentence isn't a clash), a version number in the subject keeps counts apart (Server 2016 and Server 2019), and reference lists are skipped |
| Fact sheet (`kit-facts`) | One Markdown table per project, editable by hand; the value nearest a mention of the key or an alias decides; a rounded amount agrees within 0.5%; `set` moves an old value to Superseded so a draft still using it is STALE |
| Closest precedents (`kit-precedent --closest`) | Documents, not lines: index tables (catalog, published/) parsed into one entry per document number or title, plus kit-library hits; ranked by IDF-weighted term overlap, title words double; superseded by status or a newer version of the same title, old by precedent.md's Current means. No model call |
| Copy drift (`kit-drift`) | Groups files by normalised name and extension; reports groups spanning folders whose SHA-256s differ. Template copies by name pattern or SHA-256 / 5-word-shingle Jaccard against the templates folder. Skips macOS dataless (cloud-only) and zero-byte files so it never triggers a download; read-only |
| Internal docs builder (`kit-docs`) | Generic engine, private manifest: the repo holds no document names or folders. Documents build one at a time (Office is single-instance), each step a command list run in the build folder with a timeout. `bump` is separate and previews by default. `--stamp` needs a full build with every document passing. `--archive` runs the manifest's `archive` step, by default `kit-docs-archive`, which only moves (never deletes) and skips a file that's open or has an Office lock file |
| Setup wizard (`kit_setupq`, `kit-settings questions/answer`, UI Setup section) | Questions come from kit_settings' parse of the setup files, so the wizard, the health score, and doctor's readiness agree on what's "not set". Answers go through the UI's preview and apply (one field, backup, commit, log). `.install/setup-wizard.json` holds only later and skipped ids, never an answer |
| Review drafts (`kit-selfeval`, `kit-360`) | Local files only, no model call. kit-selfeval reuses kit-wins for the log and groups by the goals in reviews.md; kit-360 uses only recorded evidence, growth areas only from coaching or concern notes, output 0600 in feedback/, never committed |
| Time-off pack (`kit-timeoff`) | Queue, the last PPM Express pulse snapshot (no live call), and kitcal read only; a missing source is noted and skipped. Only [work] items reach the delegate notes and handoff brief. `--handoff` is one closed Claude call (Read, Glob, Grep; personal, journal, and feedback denied); kit-timeoff saves its answer |
| Release cutting (`kit-release`) | From a clean clone: checks, edits VERSION, the CHANGELOG heading, and the docs' version rows, commits, tags, `git archive`s the zip into `dist/` with the commit in its comment, checks the zip the way `kit-update --zip` expects, and writes its SHA-256; puts the edits back if the commit fails; never pushes. |
| Outlook recovery (`kit-outlook --recover`) | A small escalation ladder: probe the calendar with a short time limit, retry, then notify or, with the owner's opt-in, restart: a polite quit, then SIGTERM, never SIGKILL, once a day, never starting an Outlook that wasn't open |
| Calendar cache (`kit_calcache`) | Each copy records the dates it covers; the label says how old the data is, and when it's only last week's pattern. Titles and times only, owner-only files, never leave the machine |
| Usage-limit guard (`kit_limits`) | Next to the budget guard, for a limit the API or plan sets that no retry gets past. `kit_limits` is the only writer of `usage-limit.json`; the runs check it before any model call, feed failed output to it, and clear it on success; preflight is the only place that spends a call to test an unknown reset, once a day; health and the dashboard only read it |
| Duplicate catcher (`kit_queue.find_duplicate`) | IDF-weighted Jaccard over normalised title words within one section, or full containment of a title of three or more words. A person adding by hand gets a refusal; unattended writers merge, so the queue shrinks and an explicit add is never silently dropped |
| Ticket routing (`kit-tickets`) | From the snapshot plus a day-to-day history (first seen, unassigned since, group path), with no extra connector calls. The routing map is owner-kept data, and next steps are text only, in line with the read-only gateway |
| Acronyms and page budgets (`kit-acronyms`, `kit-pages`) | Join `kit-diagtext`, `kit-dedupe`, and `kit-facts` on the `kit_doctext` reader; read-only on documents, `--write` only to `reviews/`. Page budgets live in the fact sheet with the other agreed figures; `kit_pages` is a module so the readiness score can deduct without a process. Meanings are proposed, never applied, so the owner edits shared documents in place |
| Configuration snapshots (`kit_config`) | A covered-file list, credentials stripped by key, value, and file name, a manifest with hashes, dedupe against the latest snapshot, and a restore that merges the current credentials back. Kit's permission rules are those in `kit_setup` ALLOW/ASK plus its manifest; restoring them is opt-in |
| Settings page (`kit_settings_ui`, `kit_settings_page`) | Split into a server (auth, CSRF, the allowlist, validation, batch and snapshot endpoints) and a renderer. Presentation metadata (`META`, `GROUPS`) is kept apart from the edit allowlist (`EDITABLE_CONFIG`), so the security boundary stays on its own; a key in neither shows under Advanced by its raw name. A batch save is all or nothing, after one snapshot |
| How-to site (`kit-docsite`, `shared/docsite/template/`) | A static site built from plain Markdown by an outside tool the owner installs (Zensical, else MkDocs with Material; found in `DOCSITE_VENV` or on the PATH, never installed). Generated pages are rebuilt from scratch on every build, from Kit's docs and the shared glossary only (its personal sections left out, by `kit-acronyms`' rule), never personal notes, with links between Kit's docs rewritten by file name. Opened from disk: `use_directory_urls: false`, the offline plugin, a vendored iframe-worker shim, and no web fonts; after each build an HTML and CSS parse of the site lists everything it would load from outside `DOCSITE_ALLOW_HOSTS`: scripts, stylesheets, images (`srcset` too), frames, and what CSS imports or points `url()` at (links are not loads). Claude Code asks before `build`, because the build tool runs any plugins or hooks the site's `mkdocs.yml` names. Page rules are the ones that keep a page portable to Confluence and SharePoint. The morning run's hook makes no model or connector call and is silent when all's well. |
| Personal rhythm (`kit-dates`, `kit-touch`, `kit-feedback`, `kit-meetload`) | Local lists and calendar reads that feed brief lines (gifts with an order-by date; recognition from the feedback log); nothing is sent; the feedback log is owner-only and never committed, exported, or texted. |
| Document comparison (`kit-pdfdiff`, `kit-inplace diff`, `shared/kit_docdiff.py`) | One reader for Word, PDF, PowerPoint (each slide a section, in show order, notes included), and Markdown, through `kit_doctext`; each section becomes sentence units, a table row staying whole. A PDF is cleaned first: running headers and footers (lines on at least half of three or more pages), page numbers, and hyphenation come out, and column gaps become rows, guided by the other file's headings and table keys so a PDF can be compared with the Word file it came from. Sections match by heading with numbers stripped, else by content (renamed); units pair by difflib ratio 0.55 or more, and the word diff joins changes separated only by a space. Decks come from `shared/kit_pptx.py`, a standard-library .pptx writer: a plain 16:9 design, or the writing.md deck template's own masters and layouts picked by type, its slides dropped. The history table is left out of kit-inplace's section diff and reported as rows added. |
| Render and preview (`kit-render`) | Engines in order: Word or PowerPoint on a Mac through AppleScript, working in the app's sandbox container and quitting only an app it started (error -1743 points to the Automation setting); Office over COM on Windows; LibreOffice with a throwaway profile. `KIT_RENDER_ENGINE` picks one. macOS 14 and later keep one app out of another's data unless the owner allows it, so when the Mac can't put the copy in Word's folder kit-render says what's needed and goes on to LibreOffice. The checks are Poppler's: a blank page by its grey pixels at 12 dpi, fonts not embedded from pdffonts' columns, fonts swapped by comparing the theme's and the runs' fonts with the PDF's, and a deck's slides against its pages. Output in `briefs/render/`, never in the document's folder. |
| Cover and properties (`kit-cover`) | Reads docProps, the cover (before the first heading), headers, footers, and the history table with kit-inplace's own readers, so the two agree on what a version is. Template text is a fixed list of patterns plus content controls still showing their placeholder. Read-only; exit 1 a failure, 3 warnings only. |
| Template guard for decks (`kit-templatecheck`) | A deck's theme fonts and colours, slide size, layout names, and the fonts its runs type over the theme, against the deck template writing.md names; a Word file's attached template from app.xml, Normal.dotm called out. |
| Resolved comments (`kit-comments`) | Word keeps a comment in up to four parts (comments, commentsExtended with done and the thread parent, commentsIds, commentsExtensible); strip removes a resolved thread from each, and its anchors from the document, by pattern with the file's own namespace prefixes, parses every part it changed as XML, and writes a new file only. Decks are listed, not stripped. |
| Glossary (`kit-glossary`) | A Markdown table per project, edited only with --write. A variant is a glossary form, a hyphenated word, or a capitalised phrase used twice, with leading articles and sentence starts allowed for; acronym expansions are compared across documents and build skips one they disagree on. kit-acronyms reads the glossary before the project's other documents. |
| Conformance (`kit-refarch conform`, `shared/kit_conform.py`) | The reference's numbers by metric (availability, RTO, RPO, TLS, key length, retention), compared in the direction that matters; its normative sentences (must, shall, required, only, never) looked for in the design by their key terms, plural-aware, with the closest sentence as evidence; its components from a component table or repeated technology names. A deviation becomes a proposed `kit-exceptions add` command, quoted for the shell, never run. |
| Reference fact library (`kit-facts library`) | One Markdown table for every project (`reference/facts.md`, or library.md's "Reference facts" line) with Expires and Scope columns; a fact expires a year after it was verified unless told otherwise. A project's check merges in the library's rows for keys its own sheet lacks and says which they were. |
| Pattern cards (`kit-patterns`) | Drafted only from a document kit-signoff calls approved, with kit-onepager's extraction for the fields and kit_conform's for components and numbers, every line cited. A card records its source's SHA-256, so `check` finds one whose source changed, went, or has a newer approved version. A card is replaced only with --force. |
| Contact map (`kit-questions map`, `route`) | From the trackers' answered rows: who answered (by role, never a name or address), when, and to whom it was asked, so a question answered by another team counts as asked of the wrong one first. Topics are the questions' own words; route ranks roles by IDF-weighted overlap with questions they answered. |
| Learn from your edits (`kit-edits`) | kitmail keeps a copy of each draft (owner-only, by month, out of git by the folder's own `.gitignore`, pruned after `EDITS_KEEP_DAYS`; `KITMAIL_RECORD` off keeps none) and a failure there never stops the draft. A draft pairs with a sent message by normalised subject, a recipient in common, and a send within the days after. A lesson needs `--min` edits showing it: the greeting and sign-off (names abstracted), whole sentences and phrases always cut, word swaps, length, exclamation marks. Nothing reaches `memory/mail-style.md` without `approve --write`; a dropped lesson isn't proposed again. |
| Decision journal (`kit-decision-journal`) | One Markdown file in an owner-only folder with its own `.gitignore`, closed to text-back and refused by the second opinion. The weekly review gets work and personal decisions as separate sections; stats compare outcomes with the confidence stated at the time. |
| Session journal (`kit-sessions`) | Claude Code's transcripts for the day. Runs nobody watched are left out: the transcript's entrypoint says so (`claude -p` is sdk-cli), and in an older transcript without one, the prompt's first words. An edit counts when its tool result didn't fail. Approvals come from Claude Code's own record of each permission decision (a yes or no at the prompt counts; the settings' or a saved rule's accept doesn't), shown by the ask rule that caught the command, never the command; an older transcript without that record falls back to kit_policy_drift's matching for Bash rules and path patterns for Edit and Write rules. Kit's private folders, and any folder of Kit's that's owner-only or ignores itself in git, are counted, never named. The wrap's section title includes "journal", which the publisher's personal filter keeps out of published copies. |
| The calendar's parts (1.9.13) | `kit_ics.py` reads an .ics file's times and zones; `kit_calread.py` turns a file, Outlook, or kitcal into events and lays a repeating one out in its own zone; `kit_occur.py` says when each is here, whether it takes your time, and which rows are one event, and counts hours; `kit_slots.py` works out what's left free. Each imports only the ones before it, and every command that counts hours or looks for a gap uses them (tests/test_1913_splits.py) |
| Leave auto-pack (`kit-timeoff auto`) | Leave is an out-of-office event, an all-day or long event whose title says so, or a flight; declined events and holiday and birthday calendars don't count, but a public holiday joins two stretches as a weekend does. Outlook's all-day end (the next day) is turned into the last day. Each stretch's pack is written once and the owner's edits are kept; the brief names dates, never an event's title. |
| Printed patches (`kit-printpatch`) | A line check of 4 hex digits (a wrong line passes 1 time in 65,536), a page check of 8, and the patch's SHA-256 on the cover. Notes give every non-ASCII character by column and code point, tabs, trailing spaces, and CR, since print can't. Rebuilding applies the notes, maps any other dash or curly quote to ASCII, then tries spacing repairs and then the usual misreads, taking a repair only when exactly one candidate matches; the SHA-256 has the last word over a misread page check. |
| Brief linter (`kit-brieflint`) | A PreToolUse hook on Agent and Task (Claude Code 2 calls it Agent), installed by activate and taken out by deactivate, through kit-hook so a broken check never stops a call. Rules match an action verb at the start of a clause (or after a comma, and, then, also) with its object nearby; the clause before it is read for a prohibition or a hand-off to the owner (a draft for him to send). Hard rules ask (or deny, `BRIEF_LINT`); notes never stop a call. The log keeps the agent, the rules, and hashes of the brief and session, never the text |
| Model cost per task (`kit-cost tasks`) | Tokens from the transcripts, each assistant message once (Claude Code writes one per content block), priced at the rate each model had in the ledger (cost over tokens weighed as Anthropic prices them: output 5, cache write 1.25, cache read 0.1 against input), else the family's rate, else unpriced. A session's cost is split evenly across the documents its Edit and Write calls changed, by the document's name without version or date; Kit's own folder isn't a document |
| IA-to-GDS drift (`kit-iadrift`) | kit_conform's targets with the IA as the reference, plus commitments read as values (active-active, active-passive, warm standby, pilot light, backup and restore; MFA and SSO used or not; encryption at rest and in transit; multi or single region; the region names). A statement in an options or alternatives section, or one the clause rejects, isn't a commitment; a negation in the same clause flips it. The project's files are picked as kit-trace picks them |
| Secure by Design trend (`kit-coverage --trend`) | Every review note's Secure by Design table, dated by the date in its name or its mtime; per month the latest note counts and a month without one keeps the last score. A small history in Kit's briefs/ (never the library) keeps each month's score, so a replaced note doesn't lose its month |
| Review readiness (`kit-meetprep --reviews`) | Calendar events from kitcal (read only) or a JSON file; a review is the meeting prep's REVIEW pattern, matched to a project folder whose name words its title carries. Readiness comes from the tools that own it (kit-review-loop score, kit-signoff status, kit-cover), run as subprocesses, so the brief and the tools never disagree |
| Figure legibility (`kit-legibility`) | Placed widths from DrawingML extents (and VML styles for older pictures and embedded objects), Word's fallback copies and a text box's own paragraph counted once. Printed size = font size x placed width / drawn width, for SVG (viewBox, else width) and draw.io (its labels' fontSize, 12 by default, over the cells' extent). A plain picture gets an estimate, flagged as one: ASSUME_PT at its own size (its pHYs or JFIF dpi, 96 by default) scaled by the shrink. EMF and WMF aren't measured |
| Glossary insert (`kit-glossary insert`) | Edits word/document.xml as text, never through a parser that would rename Word's namespaces, and checks the result parses before writing a new file. The table under a Glossary-like heading (found by style level or outline level) keeps its header rows and takes its data rows' formatting from the first data row; a new section uses the document's Heading 1 style and Table Grid when the document has it |
| Speaker-note coach (`kit-notecoach`) | Notes from each slide's notes part (body placeholder). Reading the slide out is the share of the notes' three-word runs found on the slide; an acronym counts as spelled out by a parenthesis either way, or by the capitalised words themselves earlier in the deck; numbers are compared only with a unit both share. Timing is words over WPM; a title slide (title and subtitle only) needs no notes |
| Comment harvester (`kit-comments harvest`) | One Markdown table per project. A thread's ID is a hash of the document's name (without version), the comment, and the text it's on, so it survives a new version of the file; the latest version of each document is read, archive and reviews folders aren't. Authors become initials. A harvest updates state and replies, keeps Decision and Reply, and marks gone only for documents it read; a resolved thread stays resolved when it's stripped |
| Questions in lockstep (`kit-questions sync`) | The tracker against each draft's open-questions section (items under a Questions heading only) and the open-questions document (any question in it). A match is by Q-ID (any padding), then the same normalised words, then 60% of the words (a wording warning). A draft with no questions section isn't compared |
| Agent report cards (`kit-reportcard`) | Agent calls and their results from the session transcripts (status, model, duration), tokens from each agent's own transcript (subagents/agent-ID.jsonl, each message once) priced as kit-cost prices them; kit-run's log (top-level runs only) and the ledger's kit-run lines; review notes by folder and the decisions files by Source; the brief linter's log; verdicts in an owner-only log. The model note is a rule of thumb, never a change |
| Rest day (`kit-restday`, `shared/kit_restday.py`) | Sunset from NOAA's solar formula on this computer (zenith 90.833°, no network), in local time with that date's daylight saving; the window runs from sunset the day before to sunset on the day plus a margin (REST_DAY_MARGIN), or midnight to midnight, and polar latitudes are refused. deliver.py holds the brief's text inside the window, and the runners wait before the weekly review (up to 8 hours) and release what was held, as one text, on every run after it ends. Held texts are an owner-only JSON lines file; what was released is logged |
| AI system register (`kit-airegister`) | A Markdown table in the library, read and appended through kit_compliance like the exception register (columns found by name). The NIST AI RMF 1.0 Core's 72 subcategories by ID with short paraphrases (`shared/kit_airmf.py`); IDs read in any spelling (GV 1.6, MAP-1.1). The checks are Kit's starting rules by tier, personal data, and a vendor's model, and a review age of 6 or 12 months |
| Recovery feasibility (`kit-recovery`) | Targets read strictly (RTO and RPO with a value or zero, never across another metric's name; availability through kit_conform), the GDS first and the IA for what it doesn't state. The design's words give the pattern, failover, replication and lag, backups and point-in-time recovery, stated times, and the standby's size, outside options sections and rejected or negated clauses. Usual times per pattern are rules of thumb, so a pattern slower than the RTO is a RISK unless it's a cold rebuild well past it |
| Version bundle (`kit-bundle`) | Copies by family name (versions, dates, and variant words stripped), never in archive/ or signed. Every write goes through kit-inplace (begin, then write), after every copy's content is ready and every begin has succeeded, so a blocker writes nothing. Another library's copy gets the source's package with its own SharePoint block and _dlc_ properties put back (custom.xml merged, the part declared when new), and its Document ID is checked before writing. The PDF is made once (kit-render) and refused when its text states another version |
| Open-questions register (`kit-questions register`) | Every project's tracker under the library's artifacts/; the wait counts from the day a question was asked; what it holds up is its Answer goes to section, without "(suggested)". Chase drafts group by owner role across projects; nothing is sent |
| Answer intake (`kit-answers`) | Answers by Q-ID outside quoted lines (a Q-ID open in two projects needs the project's name or --project), by a numbered reply to a quoted, numbered ask, or by a quoted question matching 60% of an open question's words with the reply under it. Tickets: closed or resolved only, columns found by name (ServiceNow CSV or JSON, Jira's fields flattened), the resolution notes as the answer. Proposals sit in Kit's state; apply runs kit-questions answer per proposal, so the tracker's own rules apply |
| Loose-ends sweep (`kit-commitments sweep`) | Your own typed messages from Claude Code's transcripts (not an SDK entry point, a subagent, a tool result, or Claude Code's notes), sentence by sentence: an intention (remind me, I need to, I'll, add ... to my list) that isn't a request to Claude, a question, or about health, legal matters, or credentials. Proposals go through the same dedupe as mail commitments |
| Monthly note (`kit-whatsnew`) | The installed CHANGELOG's dated releases in the window, each Added entry to its first sentence, the other sections counted; your own additions from CHANGELOG.private.md in the same form |
| Replies you owe (`kit-heatmap`) | A received message is owed when the sender's own text (quoted replies and signatures cut) asks something and no sent message with the same normalised subject went out after it; a thread counts once, from its oldest ask. No-reply senders, notifications, calendar responses, and automatic replies are skipped; with --me, a message that only copies you. Meetings: kit-actions' approvals of yours whose to-do is still open. Names only as the message shows them; addresses are never kept |
| Meeting-to-action closure (`kit-closure`) | Key words are the action's words less common verbs and fillers (acronyms of two letters kept); a match needs two or more and 60% of them. Your sent mail must also say it's done or here; someone else's action looks in the mail you received. Documents changed since the approval match by name (likely) or by holding every key word (maybe); the minutes and Kit's own reports don't count. close moves the to-do to Done like `todo done`, with the evidence as a line under it |
| Dependency radar (`kit-depradar`) | kit-lifecycle's flags (it now records the EOL cycle it matched); a document depends on a platform when it names the product or one of its other names (built-in, the radar folder's aliases.json, and os-aliases.json read backwards) with a version in that cycle. Names of five letters or more match in any case, shorter ones as written. Only IAs and GDSs by name unless --all-docs; minutes, reviews, and archives never |
| Timeline check (`kit-timeline`) | Full dates from kit_doctext; a range is two dates joined by to, through, until, a dash, or "between ... and"; a duration is matched to the nearest range in its block, and a table's start, end, and duration columns are found by name. Working days leave out weekends and holidays; weeks, months (30.44 days), and sprints allow half a unit. Holidays are computed (observed-day rules, Easter for Good Friday); board dates from dates or a cadence. Document-control sections aren't checked, and only schedule text (or a schedule section) is |
| Peer lessons (`kit-peer-lessons`) | Other Kits' lesson records from the cache; a decision is kept with the lesson's fingerprint (its body's SHA-256), so a changed lesson comes back. Accepting writes the lessons' own format with @ turned into "(at)", tags, comments, and links removed, and no "share:" first line; credential-shaped text is refused. Decisions are an owner-only JSON file |
| Pulse and peers (`shared/kit_pulse.py`, `kit-peers`) | Counts only, from the files the desks last wrote, plus kit-questions register and kit-review-loop status run live. The pulse record's schema allows nothing but a date and whole-number counts. A peer's latest pulse per Kit; the median leaves out yours and any older than 14 days |
| Desks panel and life page (`dashboard.py`, `kit-life`) | The Desks panel reads the latest files only and is added to an owner's template from before it. The life page runs each personal tool and its hooks (60 seconds each) and drops every line with [work]; it's written owner-only and never delivered |
| Local model fallback (`shared/kit_localsum.py`) | Called by kit-degraded with the brief it wrote. The profile must pass models.json's dispatch rules for internal data; its base_url must be loopback or a non-public address (a name is resolved and every address must be), or a command provider. One retry, a timeout of its own, the brief marked untrusted, the answer cut to six plain lines; the texts never carry it |
| One-step publishing (`kit-release --publish`) | Order matters: cut, scan, push the branch, and only then the tag and the release, so a scan hit or a refused push leaves no tag on the remote; each failure says what was pushed. The built-in scan reads the outgoing commits' messages and added lines against the records' secret patterns (a short fallback list when those aren't importable) and reports a commit and a label, never the match. Your own scan or push command runs through the shell with the version, range, and remote in its environment |
| Health trend (`doctor.py --trend`) | One line a day in .install/logs/health-history.jsonl (the day's latest score wins; 400 days kept), written by the dashboard's rebuild and `--score`. A move is a part's change of 2 points or more between two recorded days, with the problems that appeared (a drop) or cleared (a rise) between them |
| Quiet-day brief (`kit-quietday`) | Compares today's state with the one kept at the last morning run: open to-dos as digests of their section and title, the due ones, health problems and each desk section's lines as digests with digits taken out (so a countdown isn't news), proposal counts, open alerts, and the saved calendar's timed meetings. The first run has nothing to compare, so it's never quiet. The instruction is added to the prompt by the runner; prompt.md is unchanged |
| Quiet hours (`kit_restday`) | A daily window, wrapping midnight when its end is before its start; holding takes the later end when the rest day and quiet hours overlap. The brief's text waits in deliver.py when the end is within QUIET_HOURS_WAIT minutes, else it's held for the next run's release |
| Advance reader team (`kit-author readers`) | One owner-only JSON file with each reader's books (sent, format, reviewed, where, the dates asked); a reader is due a request when they got the book, haven't reviewed it, aren't paused, and weren't asked within READER_NUDGE_DAYS. The brief counts, and names the book, never a reader |
| Print-ready check (`shared/kit_printcheck.py`, `kit-author printcheck`) | Poppler's pdfinfo (pages, sizes, boxes, encryption, PDF/X), pdffonts, pdfimages -list (ppi, components, bits), and pdftotext -bbox (each word's box). The trim comes from the page size with or without bleed (0.125 in on the outside edge, 0.25 in in height), or from a TrimBox smaller than the page. Margins are measured from the text on each page to the trim, odd pages with the inside on the left; images and drawings aren't measured. The rules are KDP's and IngramSpark's published ones, read 11 December 2026: KDP's inside margin by page count, trim sizes and page ranges by paper, and spine per page; IngramSpark's half inch, grayscale images in black and white, and its barcode page. Kit doesn't hold IngramSpark's trim matrix or spine table, and says so. Tested on PDFs built by hand (tests/test_printcheck.py). |
| New-tool alarm (`kit-toolwatch`) | Reads the servers as Claude Code does (~/.claude.json's user and local servers, the Kit folder's .mcp.json; ${VAR} filled in) and lists each with kit_mcp_client: initialize and tools/list only, four at a time, each within TOOLWATCH_TIMEOUT; the settings' env values and headers are passed for that connection and never printed, and a server's stderr is never shown. Each tool is kept as its name, a class (its first verb; then the server's destructive or read-only marks, which a writing verb overrides; then nouns like order or payment), a digest of its description, inputs, and marks, and its state. The first scan is the baseline. Held tools go into the record's held list as mcp__SERVER__TOOL (Claude Code's spelling: anything outside letters, digits, _ and - becomes _); kit_permissions reads it into the deny list of every unattended run, as a tier no run's own list can keep, because a run inherits the owner's allow rules and those may cover a whole server. The runner scans before it builds the run's permissions (tests/test_toolwatch.py, with fake servers). |
| Settled queue items (`kit-queue auto`) | An item is settled when its own notes (never its title) say it shipped or recovered, negations aside and no open sub-item left, or when a Kit item matches a later release's changelog entry (three or more words in common and three quarters of its own). A drop needs the proposal to be QUEUE_AUTO_DAYS old, no answer on the phone approvals page, and the item unchanged since; the queue is backed up first and each drop logged with its evidence. |
| Holes (`kit-holes`) | The newest version of each draft by document stem; TBDs judged a sentence at a time, owners from owner columns and Owner: lines, risks from risk tables and Risk: lines, with history, glossary, and similar sections skipped. A TBD is settled elsewhere when another document gives the same label a value; a risk's owner when another gives the same risk ID or a description four fifths the same. |
| Writer's self-check (`kit-precheck`) | Runs the existing checks as commands and keeps one summary line from each; a check that isn't installed or doesn't apply is skipped and says why. Fixes from the template, cover, acronym, fact, page, holes, and drift checks; the duplicate, reading time, and legibility checks are notes only. |
| Time map (`kit-meetload timemap`) | The week's meetings matched to open demand rows by the owner's rules, then the demand number, then the project's name, then two or more of its distinctive words; the rest is "unmatched". Saved as Markdown and JSON in briefs/, which the manager status reads. |
| Decision radar (`kit-archradar`) | Loads kit-digest and kit-decisions as modules and runs kit-revisit, kit-exceptions, and kit-lifecycle for their JSON; each entry is dated and filed as needs attention, the last N days, waiting, or ahead by month. No model call. |
| Master-first copies (`kit-derive`) | The master's body is split at level-1 headings as strings, so every other part of the package, styles and numbering included, is the master's own; each copy keeps its own SharePoint columns, core title, and custom properties. Drift is per-section hashes of the text against the last build; push goes through kit-inplace begin and write, and skips a copy edited since unless `--force`. |
| Pasted chats (`kit-commitments chat`) | WhatsApp, bracketed-time, Teams and Slack header, and Name: formats; the owner's lines by CHAT_NAMES or OWNER_NAME, everyone else's names turned into roles (from `--roles`, else a default role); a request the owner accepted counts as his promise, and someone else's promise becomes a Waiting on row. Nothing is added until `--write`, and then only as proposals. |

## 8. Model routing and kit-run

| Phase | What | Where |
|---|---|---|
| 1 | Profiles in `models.json`; `kit-models apply` writes agents' `model:` lines and `models.env` for runs | `shared/kit_models.py`, `shared/bin/kit-models` |
| 2 | Direct calls to Anthropic or OpenAI-compatible providers (OpenAI, Azure OpenAI, Ollama, LM Studio, vLLM, LiteLLM) through `kit-delegate` (command and MCP server), with dispatch policy | `shared/kit_providers.py`, `kit_secrets.py`, `kit_usage.py`, `shared/bin/kit-delegate` |
| 3 | `kit-run`: an agent loop outside Claude Code with rebuilt guardrails: MCP connectors from `kit-run.json`, frontmatter hooks, subagents along direct pairs, skills, KIT.md imports, ask-first approvals, audit log, cost ledger | `shared/bin/kit-run`, `kit_mcp_client.py`, `kit_hooks.py`, `shared/KIT-RUN.md` |

Claude Code itself runs only Claude models, so non-Claude models serve Kit through `kit-delegate`
or `kit-run`, never as Claude Code's own model. Precedence: organization ceiling, per-run override,
`models/<agent>.json`, the `agents`/`runs` maps, `default_profile`, built-in Opus.

## 9. Quality and measurement

| Measure | Where |
|---|---|
| Test suites | `tests/test_*.sh` (one per tool or module), run before every release |
| Agent evals | `tests/evals/`, `kit-evals` |
| Quality loop | Reviewer findings tables, `kit-quality` proposals for lessons and template changes |
| Health | `shared/doctor.py`: install, settings, schedules, runs, agents, models, connectors, policy, cost, version, MCP launch setup (for each user-scope server in `~/.claude.json`, without starting it, by server name only: `kit-mcp-env` credentials missing by entry name, in the entry or the launcher script it runs; TLS checking turned off; `npx` unpinned or `@latest`; a missing launcher script; `--env-file` files are never opened), and setup paths (path fields in `memory/context/*.md`, listed in `SETUP_PATH_FIELDS`, that look set but won't read as written: a value that doesn't start with a backticked path but has one later, or a backticked `<placeholder>`; "not set", "optional", and "none" are unset on purpose). Every reader of a path field takes only a value that starts with the backticked path. |
| Cost | `kit-cost` ledger per run and per model; budget guard |
| Metrics | `kit-metrics` page: spend, runs, queue trend, work lists, sprints, health, reliability |
| Run reliability | `kit-reliability` reads the run logs, `backup.log`, `sync.log`, and the cost ledger: success, degraded, and failure counts, time-outs, retries, and skips per run type over 7, 30, and 90 days against the window before; alerts on 2+ failures in 7 days, a 30-day success rate under `RELIABILITY_MIN_PCT`, median duration up more than 50%, no recent success of a morning, weekly, or backup run, or 8+ sync failures in 7 days; writes `briefs/reliability.json` for the dashboard panel, the metrics page, and the health check |
| Queue hygiene | `kit-queue`: stale items, duplicates, weekly trend |

## 10. Versioning, release, and patching

- `VERSION` is the release; `CHANGELOG.md` records changes under **Unreleased** until a release.
- The installer records version, commit, and install history in `.install/VERSION.json` and writes
  release notes when they change (`shared/kit_version.py`); the next brief shows them once.
- `kit-update` previews and applies updates from GitHub, keeping a backup branch. For installs with no
  git clone, `kit-update --zip FILE` updates from a release zip (`git archive` output: one top-level
  folder, the commit in the zip comment). The zip is untrusted input: entries are checked before
  anything is extracted (no absolute paths, `..`, drive letters, backslashes, symlinks, special or
  encrypted entries; one top-level folder; at most 200 MB and 20,000 entries; the expected layout), then
  extracted into a new temporary folder with fresh files and no set-id bits, and nothing from it is run
  or imported except, on `--apply` after confirmation, its own installer. `--apply` keeps the release
  in `.install/releases/<version>-<commit>/` with a `.kit-release.json` note (only folders with that
  note are pruned, to the last three) and records the zip's name, SHA-256, and commit in
  `VERSION.json` under `source`; `kit_version.py` reads the note too, so rerunning a kept release's
  installer (the rollback) records the right commit. The git path compares a zip install by version
  when the clone doesn't know its commit, and doesn't install the clone over a newer one.
- `.github/workflows/checks.yml` runs on every push and pull request: syntax for shell, Python, and
  PowerShell, job templates and JSON, a scan for personal details (patterns held in a repository
  secret), and named Python suites on Linux; the Windows installer for real (install, reinstall, repair)
  under Windows PowerShell 5.1 and PowerShell 7, with the PPM Express, wrap, rehearsal, vendor, team map,
  digest, and letter suites; every test in `tests/` on macOS (run.sh under zsh, run.ps1 under PowerShell 7,
  `.github/scripts/run_tests.py`); and the PPM Express server's tests, its OpenShift files rendered, and its
  container image built and run the way OpenShift runs it. A release is tagged only once all of it passes.
- Kit isn't open source: `LICENSE` reserves all rights, and using Kit takes the copyright holder's
  written permission.
- The public repository carries no organization details, names, internal hosts, home paths, or
  credentials. Before anything is published, the maintainer's patch step scans every added line,
  file name, and commit message against a denylist and credential patterns, and refuses to publish
  on any hit (see GOVERNANCE.md). The maintainer's export stages an exact list of files (never
  everything in the folder), stops on anything else changed there, and scans everything it stages,
  Word files' XML and PDFs' metadata included; the repository ignores transfer files (`.xfer-*`).

## 11. Extending Kit

**Add an agent**
1. Write `kit/agents/<name>.md` in the standard format (frontmatter, then the body sections in
   section 4). Give it the fewest tools that work; add connector-guard hooks if it touches MCP.
2. Write its setup file `kit/memory/context/<name>.md` (fields "not set" or "optional").
3. Add a roster entry to `kit/memory/context/agents.md` (Does, Reach it, Routine, Setup), and a
   section to `DEPENDENCIES.md`.
4. Add eval cases in `tests/evals/<name>.json` and run `kit-evals <name>`.
5. Reinstall, then `doctor.py --fix-agents`.

**Add a tool**
1. Write `shared/bin/<tool>` in Python (standard library), with a usage docstring.
2. Add a test suite `tests/test_<tool>.py` (or `.sh`).
3. Register it in `shared/commands.json`: its area and help (the README's row), its platforms and whether it goes
   on the PATH, the Claude Code rules a session gets for it (`session`: allow, ask, and why), and, if it changes
   Kit's records, what it changes (`changes`: denied to every unattended run). Run `kit-commands sync`, which
   writes the README's table, both installers' lists, and the permission lists; `kit-commands check` (GitHub's
   checks run it) fails until you do.
4. Add a row to DEPENDENCIES.md (the check wants one); add a doctor check if it has state. If it reads a run
   config key or a setup field, add it to `shared/schema/config.schema.json` or `setup.schema.json`; if it
   prints or sends outside text to a model, mark it with `kit_untrusted`.

**Add a template**
1. Write `kit/templates/<name>-template.md`: an opening note ("Copy it, change it to suit the
   team"), a field table with a Classification row, DD-Mmm-YYYY dates, roles not names.
2. Index it in `kit/templates/README.md` and point a setup file or agent at it.
3. Run `bash tests/test_templates.sh`.

**Add a connector**
1. Add the MCP server to Claude Code.
2. Add it to `connector-guard.json` (`allowed_servers`, `allow_tools`, `deny_tools`; optionally
   `credential_env` and `probe_tools`) and to `memory/context/connectors.md`.
3. Use it only from guarded agents; run `kit-connect test`.

**Share content as a plugin**
1. `kit-plugin build <name> --agents ... --templates ... --lessons ... --skills ...` writes
   `.claude-plugin/plugin.json`, `agents/`, templates and lessons shipped as skills (a plugin's
   `CLAUDE.md` isn't loaded), and `REVIEW.md`, and adds the entry to
   `.claude-plugin/marketplace.json` (sources relative to the marketplace root; entry name equals the
   manifest name).
2. `kit-plugin check <dir>`: manifests, the public denylist, the credential scan, only `share: team`
   lessons, and a recorded human review for any hook, script, `bin/` file, MCP or LSP server, or
   monitor. Format per Claude Code's plugins reference and plugin marketplaces docs.
3. Merge through review on an internal git repo; `kit-plugin` never pushes.

**Add a scheduled run**
1. Write `shared/morning/prompt-<mode>.md`.
2. Add the mode to the `case` in `platform/mac/morning/run.sh` (prompt and text file) and to
   `run.ps1`.
3. Add a launchd template `com.USER.kit.<mode>.plist.template` and a Task Scheduler entry.
4. Declare what it needs in `ALLOW_TOOLS_<MODE>`, including an Edit rule for each folder it writes besides
   `briefs/` and `journal/` (everything else in Kit's folder is denied to it); check the result with
   `kit-permissions explain <mode>`, and add a test in `tests/test_runsh.sh`.

**Add a CI step**
1. Add a step to the right job in `.github/workflows/checks.yml` (`checks` on Linux, `windows-install`
   on Windows, `ppmx` for the PPM Express server). On Windows, one test per step: PowerShell fails a
   step only on its last command's exit code. The `macos` job runs every file in `tests/` on its own
   (`.github/scripts/run_tests.py`), so a new test needs no step there.
2. Say what the step runs in the comment at the top of the file.

## 12. Known limits

- `kit-update --zip` trusts a zip that passes its checks as far as running its installer; the SHA-256
  check is only as good as where the published value comes from, and zips aren't signed.
- Windows is narrower: the installer and the listed suites run in CI on Windows, but the Outlook COM
  adapters, the Task Scheduler tasks, `preflight.ps1`, and `uninstall.ps1` haven't run on a real Windows
  machine, and there's no text-back or Outlook check before runs.
- PPM Express's reads were confirmed against the live API on 02-Nov-2026 (paths against its OpenAPI
  description; shapes and field names against a tenant); its writes follow the description and are
  tested only against the fake server (`shared/ppmx/README.md`).
- The connector guard doesn't see PPM Express writes from Kit's own session; there the control is
  Claude Code's ask rules, and the audit is `kit-ppmx`'s own log.
- The SQL transport is tested on MySQL and PostgreSQL (password login over SCRAM tested; one shared
  role, so row-level security policies untested); SQL Server is untested.
- `kit-run` lacks MCP resources, prompts, sampling, OAuth sign-in, several hook types, web tools,
  and general shell access (see `shared/KIT-RUN.md`).
- Small and local models call tools less reliably; agents stay on Claude until evals pass.
- Standing enforcement gap: the connector guard covers only the five agents that carry its hooks (the
  gateway, demand tracker, intake triager, dependency mapper, and status reporter). Kit's own session,
  built-in agents, and the other agents whose tools aren't limited to a `tools:` list can reach MCP
  servers unguarded and unlogged; Claude Code's permission prompts are the only control there
  (`kit-audit` reports this gap; see docs/CONNECTIVITY.md).
- Untrusted labels tell a model where outside text starts and ends; they don't make it safe to follow. A model can
  still be misled by what it reads, so the deny lists, the connector guard, and the approvals stay the real
  control. Results the hooks can't see go unlabeled (a built-in tool other than WebFetch and WebSearch, a hook
  Claude Code doesn't run), and an existing install gets the web label's hook only when the installer's activate
  step runs again (the connector labels need nothing new: they ride on the watchdog's hook).
- The schemas check a value's form, not what it means: a path that's well formed but wrong, or a model that
  doesn't exist, passes; `kit-models check`, `kit-connect`, and the Setup paths line read further.
- `kit-lifecycle` can't tell whether a paid extended-support subscription is held; `extended` items
  count as covered only once the owner confirms it.
- With the weekly demand refresh on, the connector's read tools are allowed for the whole unattended
  weekly session; only the prompt keeps Kit from calling them outside the guarded demand tracker.
- The filter check needs a connector to state a total at the top of its result; for one that
  doesn't, `kit-audit` reports "not checkable".
- Interactive session costs aren't in the cost ledger; Claude Code's `/cost` and `/usage` show them.
- Phone access is limited to Microsoft 365 routes and low-tier approvals until remote sessions are
  allowed.
- `kit-awaiting` needs a mail tool that lists sent items; meeting prep packs show attendees by role
  only where a stakeholder map matches, since the calendar feed carries no attendee list.
- The Outlook kitmail was written against Outlook's own AppleScript dictionary and tested against a stand-in for
  it; it hasn't read a real mailbox. New Outlook for Mac has no AppleScript, so it isn't covered.
- kit-spcheck reads the OneDrive item ID on a Mac from fileproviderctl's output, whose format Apple doesn't
  document; the Windows shell's sync properties haven't been read on a real machine.
- Release signing was exercised with PEM and .p12 certificates through OpenSSL; a Keychain identity and the
  Windows certificate store are untested on real machines.
- Encrypted backups were exercised with OpenSSL 3 only (not LibreSSL) and with an
  environment-variable passphrase; a real Keychain read and Windows are untested. Generated holds'
  time zone blocks cover one year and haven't been imported into every calendar app.
