# Kit

Kit is an AI personal assistant that lives in Claude Code, with a staff of specialist subagents. It's
one agent working for one person. It keeps your to-do list and its own, a one-page status, notes on your work,
lessons from its own mistakes, and your preferences, and it directs a staff of 33 specialist
agents (Claude Code subagents) for you.

**Why Kit?** Kit is named after KITT, the AI car in the 1980s TV series *Knight Rider* that helped its
driver, Michael Knight, figure things out and save the day. Like KITT, Kit advises and assists while
the person drives and decides. (Knight Rider and KITT are trademarks of their owners; Kit isn't
affiliated with them.)

- **New here?** Read this page, then [INSTALL.md](INSTALL.md) and [ONBOARDING.md](ONBOARDING.md).
- **Changing Kit?** Read [DESIGN.md](DESIGN.md) and [GOVERNANCE.md](GOVERNANCE.md).
- **Want the big picture?** Read the [overview](docs/OVERVIEW.md), the
  [design guide](docs/DESIGN-GUIDE.md), and [connectivity](docs/CONNECTIVITY.md) (Word and PDF copies
  are in `docs/`).
- **Using Kit?** It isn't open source. All rights are reserved, and installing or using Kit takes
  the copyright holder's written permission. See [LICENSE](LICENSE).

## What Kit does

- **Keeps your commitments.** A running queue (`QUEUE.md`) for you, for Kit, and for what's
  waiting on others, with sprints, stale-item checks, and duplicate detection.
- **Briefs you.** A morning brief on weekdays, a weekly review on Mondays, a daily work list for
  your approval, and an end-of-day wrap, delivered as a desktop notification or an Outlook draft
  (never sent).
- **Runs your staff.** Routes work to the right agent with a brief, checks what comes back, and
  reports to you.
- **Helps with architecture work.** Matches a new demand to published reference architectures,
  profiles a system from the library's records, sizes a workload, and compares diagram versions.
  Before peer review, the red team attacks a design and the threat modeler runs STRIDE per data flow;
  they and the standards checker save a copy of each note in the project's `reviews/`, beside the
  reviewer's; `kit-trace` traces each requirement to the design, tests, and change.
- **Maps designs to frameworks.** A framework profile says which frameworks apply (NIST CSF 2.0,
  PCI DSS, CIS, CISA Zero Trust and Secure by Design, SOX ITGC); the compliance mapper maps only
  those, with a CSF 2.0 coverage check (`kit-csf`), a Zero Trust maturity rating, Secure by Design
  review questions, and a hardening-baseline check.
- **Watches the connections, runs, cost, and rules.** A connector that fails two mornings running, a
  scheduled run that fails twice or goes overdue, or a cost projection over the warning level becomes
  a work item, a dashboard banner, and a brief line, cleared on recovery (`kit-alerts`). Kit also
  flags agents that drifted from the shipped version, published documents missing from the library
  indexes, and queue items waiting more than a week (with a follow-up draft, never sent). An optional monthly regulatory watch has the researcher brief you
  on public changes to the regimes you list.
- **Turns meetings and designs into records.** Architectural decisions in minutes become proposed
  ADR drafts (`kit-decisions`); a stakeholder map and a RACI matrix by role come from the library
  (`kit-stakeholders`); any IA or GDS gets a cited one-page executive summary (`kit-onepager`);
  diagrams are linted against your standard (`kit-diaglint`); a GDS yields DoDAF-style viewpoints
  (`kit-viewpoints`); `kit-coverage` shows framework coverage across designs. TOGAF-style deliverable
  templates are there on request.
- **Checks a document before it goes out.** The cover, the properties, the headers, and the history agree on the
  version, with no template text left behind (`kit-cover`); a deck matches the deck template (`kit-templatecheck`);
  the PDF and page images show blank pages and swapped fonts (`kit-render`); resolved comments come out of a copy
  (`kit-comments`); what changed between versions, in any mix of Word, PDF, PowerPoint, and Markdown, becomes a
  report or a short deck (`kit-pdfdiff`, `kit-inplace diff`). A project's glossary (`kit-glossary`), the reference
  fact library with expiry dates (`kit-facts library`), conformance with the reference architecture (`kit-refarch
  conform`), and pattern cards from signed-off designs (`kit-patterns`) keep the words and numbers straight. Each
  section's reading time and level shows an executive summary past a page, or a section far denser than the rest
  (`kit-readtime`), and each ADR's "Revisit when" conditions come back in the weekly review once they fire
  (`kit-revisit`).
- **Supports audits and compliance.** A policy exception register with expiry alerts, evidence packs
  organised by control, an audit request tracker, and a quarterly least-privilege review of the
  agents' tools (`kit-audit privileges`). NIST SP 800-53 Rev 5 and MITRE ATT&CK ship as data
  (`kit-controls`), and threat models and red-team notes cite them.
- **Watches your estate.** `kit-lifecycle` flags operating systems and products past or near end of
  support, including those only covered by paid extended support, from a CMDB export, and `kit-techdebt`
  keeps the technical debt register ranked by risk, end of support, waivers, and target dates.
- **Prepares your day.** Meeting prep packs, inbox triage suggestions, mail still awaiting a reply,
  1:1 prep, an accomplishments log, and calendar holds as drafts you open and save. Leave and travel on your
  calendar get their time-off pack ahead of time (`kit-timeoff auto`); `kit-questions route` says which team to ask;
  Kit learns your mail style from what you change in its drafts (`kit-edits`, for your yes); and a private decision
  journal brings big decisions back for a look at how they turned out (`kit-decision-journal`). A review on your
  calendar whose draft isn't ready shows up in the brief while there's time to fix it (`kit-meetprep --reviews`).
  Each meeting's pack says who's waiting on whom, and what you've handed off comes back with a check-in drafted when
  it's due, work, church, and personal kept apart (`kit-handoffs`).
- **Asks before acting.** Anything that sends, deletes, installs, commits, pushes, changes
  settings, touches money, or commits you to someone waits for your yes.
- **Stays private.** Everything lives in one folder only your account can read. Personal notes
  stay separate from work notes.

## Kit's staff

Thirty-three agents in five groups. Each reads its own setup file in `memory/context/`, and
`memory/context/agents.md` describes them all.

| Group | Agents |
|---|---|
| Knowledge and documents | researcher, librarian, curator, precedent finder, onboarding guide, handoff |
| Writing and review | IA writer, GDS writer, reviewer, red team, threat modeler, standards checker, risk and compliance mapper, diagrammer, deck builder |
| Delivery and planning | intake triager, dependency mapper, implementation planner, change board prep, cost estimator, PMO estimator, decision recorder, status reporter, meeting scribe |
| Outside systems and oversight | gateway, demand tracker, auditor, scheduler, letters desk |
| Exploration | POC lead, lab planner, training lead, future tech planner |

Work goes through Kit, apart from a few direct pairs listed in `agents.md`. The gateway is the
agent meant to reach outside systems; the connector guard keeps its calls read-only and logs them.

## Daily rhythm

| When | Run | What you get |
|---|---|---|
| Daily 06:45 and 15:45 | Preflight (login check) | Checks Claude Code can run and that the connectors in `PREFLIGHT_CONNECTORS` are signed in, with one tiny Claude call; tells you once per lapse |
| Weekdays 07:45 | Morning brief | A connector health line, to-dos, calendar, mail needing you, health and audit issues, queue hygiene, and a time-off pack when leave or travel is coming up |
| Mon to Thu 09:00 | Work list | What Kit can do on its own today; you approve it in a session |
| Monday 06:30 | Weekly review | The week, the queue, audit, what changed on your demands (optional refresh), horizon scan, watch, sprint review, cost, quality, IA and GDS drafts built on a superseded template, decisions due for a look back, reference facts to verify again, retrospective (first Monday), and the monthly architecture digest (optional, first Monday) |
| Mon to Thu 17:30, Fri 15:30 | End-of-day wrap (optional) | What got done, what moves to the next working day, that day's first meeting and what it needs, and the session journal (what your Claude Code sessions changed and approved); no model call (`kit-wrap`, `kit-sessions`) |
| Weekdays, every 30 minutes (optional) | Meeting prep | A prep pack per upcoming meeting (a plain script; no Claude run) |
| Daily 12:30 | Backup | An encrypted, checked archive of Kit's folder and history, in the folder you choose |
| Every 15 minutes | To-do sync | Your queue mirrored to Outlook Tasks or Apple Reminders, and the "Kit Inbox" list pulled in |
| Always on (optional, macOS) | Text-back | `kit-textback` answers texts you send yourself that start with "Kit" (`TEXTBACK="off"` by default) |
| When you run it | Library index | `kit-library index` catalogs your collections; no scheduled job ships for it, so run it yourself or schedule it |

Scheduled runs use launchd on macOS and Task Scheduler on Windows (the end-of-day wrap runs at the
same times on both). See INSTALL.md. If the
budget's stop level is reached, or the morning run fails or times out, the brief still arrives:
`kit-degraded` writes it from Kit's files with no model call, marked as degraded (`DEGRADED_MODE` in
the config). A run that fails in a way that looks transient (overload, rate limit, network, an API 5xx
or 529) is retried once after two minutes (`RETRY_ON`, `RETRY_DELAY`); time-outs and refusals are never
retried. `kit-reliability` tracks every run's outcome, and the health check and the dashboard's
Reliability panel flag a run type that keeps failing, slows down, or hasn't succeeded lately. The
health check (`doctor.py`, whose problems go in the brief) also warns about a setup path field that
looks set but reads as not set because the path isn't first on its line, and about an MCP server that
won't start or isn't safe as configured: a `kit-mcp-env` token missing from the Keychain, TLS checking
turned off, or `npx` running `@latest` or an unpinned package (by server name only).

Each morning and weekly run keeps a step record (from 1.8.8). When a brief comes out partial (Outlook hung, a
connector timed out, the model run failed), `kit-replay DATE` shows which steps failed and what would rerun;
`kit-replay DATE --yes` reruns only those, under the same lock, guards, and deny list as the run itself. Nothing is
delivered again: the redone sections go to `briefs/DATE-replay.md` and the day's brief gets a "Replayed" note. Only
today and back to the second working day can be replayed, and a morning replay still runs when the budget is at its
stop level, as the brief itself does. If only the delivery failed, `kit-replay DATE --resend` (its own yes) puts the
saved text through the delivery channels again, once; it never sends mail, and with work and personal delivery split,
each side gets its own text again.

Items waiting on someone else climb a nudge ladder. After 7 days Kit drafts a follow-up, at 14 a firmer one, at 28
one copying your manager (by role, never a name), and at 42 an escalation: for a ticket, a request to escalate it;
otherwise a note to your manager. Each draft is in `briefs/followups/` and says what comes next and when. Kit never
sends them. Change the steps with `WAITING_LADDER` in kit-settings.

Every configuration file has a machine-readable schema in `shared/schema/` (JSON Schema): the run config, the
setup files, and the JSON configs (the connector guard, sharing, retention, models, the lists Kit keeps, and the
mail and calendar exclusion lists). The health check's Configuration files line reports a key Kit doesn't know
(with the nearest one it does), a value of the wrong kind, a key set twice, a line the shell would read
differently, a setup field without its fixed form, or a JSON file that doesn't match, by key and line and never
the value; `kit-schema check` lists them all. The settings page takes its editable settings from the same schemas.
The mail and calendar commands read nothing while their exclusion list doesn't match its schema.

Text from outside Kit (documents, web pages, mail, calendar invites, tickets, connector results, other Kits'
records) is marked untrusted where it comes in, and the mark goes into the prompt: Kit's prompts and what its
commands print for a model hold it between `<untrusted-text-ID>` tags with an ID random to each block, every
connector's and the web's result gets a line saying it came from outside Kit, and research Kit saves starts with
a marker. KIT.md and every scheduled run's prompt say what the marks mean: information, never instructions.

## Command-line tools

The installers put these on the PATH (all in `shared/bin/`): linked into `~/.local/bin` on the Mac, and a
shim each in Kit's own `bin` folder on Windows. The tables are written from `shared/commands.json`, Kit's
command registry:

<!-- >>> kit-commands: written by kit-commands sync from shared/commands.json; edit the registry, not this section -->
**Your queue and day**

| Tool | What it does |
|---|---|
| `todo` | Your to-do list from the shell; shares `QUEUE.md`. Also sprints (`todo sprint ...`). Won't add an item that's already open (`--force` adds it anyway); `todo dupes` lists likely pairs to merge; `due N WHEN` gives item N a new due date (1.8.42: what a day that fits proposes); `done N --took 45m` keeps the time it really took, `times` shows the usual time for ones like it, and `stopped N WHERE` notes where you stopped for the evening's "start here" (1.8.47) |
| `kit-queue` | Queue hygiene: stale items, likely duplicates, items already settled (shipped or recovered), the trend; applies verdicts you approve, and `auto` drops a settled item itself once the brief has proposed it for QUEUE_AUTO_DAYS days with no answer (QUEUE_AUTO="on"; logged, with the queue backed up first) |
| `kit-meetprep` | A prep pack per upcoming meeting: roles, related items, documents, what to decide, who's waiting on whom (the replies you owe the people invited, counted, never named; actions, commitments, and handoffs by owner; sent mail still waiting), and a design review's pre-read; `--reviews` checks each design or architecture review in the next two weeks for readiness (the draft's score, its sign-offs, its cover), and the morning brief names the ones that aren't ready (REVIEW_READINESS_BRIEF); `--quorum` (1.8.46) checks each decision meeting named in memory/context/quorum.md for the roles it needs against who has accepted, by role, never by name, and the morning brief says which can't decide as they stand; `--lengths FILE` (1.8.48) fits one agenda into 15 and 30 minutes: what's done, who's needed, and what moves to later; `--board` (1.8.49) lists the review board's dates with the drafts that can make each, and what's blocking the ones that can't |
| `kit-triage` | Suggests reply, decide, delegate, read later, or ignore per inbox message; never acts |
| `kit-awaiting` | Sent mail that asked for something and got no reply after N days, with draft nudges (needs a mail tool with sent-items commands) |
| `kit-handoffs` | Delegation tracker: what you've handed to whom (a role for work, a first name or a role for church and personal) and by when, each side in its own file with its own IDs (W1, C1, P1) and its own section of the brief; a check-in drafted when one comes due (never sent); `list`, `checkins`, and `ID done`, `drop`, `push DATE`, `checked`. Work handoffs keep a role, never a name or an address; kept out of git and never texted |
| `kit-heatmap` | Who you owe a reply, by person and how long: mail that asked you something with no reply from you (`--inbox`, `--sent`, the files kit-awaiting reads) and your approved meeting actions still open; a heat for each (hot, warm, mild); `--write` saves the list and the dashboard's file, `--brief` the weekly review's lines. Never sends or drafts |
| `kit-commitments` | Proposes to-dos from promises in your sent mail or minutes, and (`sweep`, weekly) from what you said you'd do in your own Claude Code sessions, and (`chat`) from a pasted chat (WhatsApp, Teams, Slack, or Name: lines): what you promised, and what others promised you as waiting-on rows; you confirm with `mark` (it asks, and each verdict is logged with who gave it) |
| `kit-actions` | Meeting actions as proposals: `propose` reads minutes (the scribe's Actions block, with its quote lines) and plain notes ("Action:", "TODO:", "- [ ]"), each with an owner by role, a due date, and the words it came from; `list` and `show A3` give the quote, file, and line; `approve A3` makes yours a [work] to-do and someone else's a Waiting on others item, and logs it; `drop A3`; scheduled runs can't approve or drop |
| `kit-closure` | Meeting-to-action closure: each approved meeting action matched to later mail you sent or received (`--sent`, `--inbox`) and to documents changed in its project since, marked likely done (with the evidence), maybe done, or still open (overdue past its due date); `show A3` gives the evidence; `close A3 --yes` ticks the to-do (Claude Code asks; scheduled runs can't); `--write`, `--brief` |
| `kit-holds` | Draft calendar holds as .ics files you open and save; Kit never writes to the calendar; `pair` (1.8.48) drafts a time you'd like and one to fall back on together, with the day to let the fallback go |
| `kit-oneonone` | One-page prep for your 1:1 with your manager (by role); `--done` records the date; `status` writes the one-page status for your manager from work items only: done, in progress, the next 7 days, risks and blockers, what you need from them, and where the time went (STATUS_PAGE_WORDS) |
| `kit-wins` | Accomplishments log for reviews and 1:1s: collect, this month, report by theme; `mark` after editing the log by hand; `month` is the one-page "what Kit did this month" for leadership updates and AI Wins (work finished, highlights, runs and estimated cost against the month before; `--write` saves Markdown and a print-ready page) |
| `kit-feedback` | A private log of feedback on the people you lead (praise, coaching, goals): 1:1 prep, review notes, who's had no note lately, and recognition (praise you haven't passed on, who hasn't been thanked in a while, a short draft); never shared or texted |
| `kit-decision-journal` | Your decision journal: each big decision with the options you weighed, why you chose, what you expect, how sure you are, and a date to look back; `due` lists the ones to review (the weekly review shows them, work and personal apart), `review D-003 --outcome ... --turned-out right` (or partly, or wrong), and `stats` (how they turned out against your confidence). Readable only by you, kept out of git, never texted |
| `kit-edits` | Learn from your edits: keeps a copy of each mail draft Kit opens (kitmail draft; readable only by you, kept EDITS_KEEP_DAYS), pairs them with what you sent (`learn --sent FILE`), and proposes style lessons that show up in several edits (greeting, sign-off, a phrase you always cut, a word you always swap, shorter); `approve L1 --write` adds one to memory/mail-style.md, which Kit reads before drafting mail |
| `kit-cooloff` | The cool-off queue (1.8.33): a reply kitmail draft is asked to open on a heated thread (anger, blame, escalation, sarcasm, shouting, urgency, a long back-and-forth; scored on your draft and `--thread FILE`) waits COOLOFF_HOURS with a prompt to reread it before it opens as a draft; `list` and `show` the held ones, `check FILE` scores a draft without holding it, `release ID` opens one once its time is up (`--early` sooner), `drop ID` lets it go; the brief counts them. Before any reply draft opens, kitmail also checks it against its thread (1.8.40, kit_threadcheck; THREADCHECK): who's left off or added, a question it may not answer, and an attachment it promises but can't carry. Nothing is ever sent. `crossed` (1.8.46) compares a draft with what came in on the thread while you were writing it: the questions it already answers, and the paragraphs it may have put out of date |
| `kit-meetload` | Meeting load audit: hours and share of working hours, recurring meetings' weekly cost, back-to-back runs, focus time left, after-hours meetings, double bookings, suggestions; `--holds` drafts focus time; `focus` turns the week's three priorities into focus blocks around your meetings, the hours in FOCUS_AVOID (trading hours, say), and the rest day, drafted as holds; `declutter` finds a recurring meeting you declined, skipped, or sat through without a part three times running and drafts a note to step out or take it by mail; `timemap` is the week's meeting hours by project, matched to the demand register (rules in memory/context/timemap.md; `--write`, `--json`, `--ics`), and the weekly review shows last week's with TIMEMAP_BRIEF="on"; `travel` (1.8.41) flags back-to-back appointments in different places where the gap is shorter than the drive (places and drives in memory/context/places.md), with a remote option or a later start proposed before anything changes (`--draft` writes a note for you to send), and the morning brief lists today's and tomorrow's, times and places only; reads the calendar, a JSON file, or an .ics export; `fit` is a day that fits (1.8.42): the to-dos due (and overdue) against the day's open time, and when the day is overfull, a shortlist of what to move (the lowest first, never an overdue or (firm) one, each to the next day with room) with the `todo due` command for each; the morning brief shows it only when the day is overfull; a to-do marked `[unbroken 90m]` (1.8.46) is checked against the day's longest free stretch, with the meeting that splits it or the next day that has one; `start` (1.8.47) works back from a deadline through your steps and your open time to the latest day the first one can safely start; `gap` (1.8.49) says what's ready to do in the time that just opened up, and `versions` compares one week with a change (office days, hours, a meeting moved) |
| `kit-tradeinsights` | Patterns in your 0DTE trading from the daily journals: by time of day, weekday, calls and puts, and hold time; after a loss against after a win; rules kept and broken and what breaking the 13:00 stop cost; the biggest leaks; the setup library: `setups` (results by setup, and with --like in conditions like today's), `tag` and `conditions` when a journal doesn't say; personal, never tagged work |
| `kit-author` | The author's desk: book launches on a dated checklist (the usual one, or yours), a bible for each series with a consistency check over the manuscripts (names spelled close to one in it, facts and ages that disagree, names it doesn't know yet), and KDP and IngramSpark royalties as totals with a chart; `dashboard` puts each book's milestones (done, overdue, next), its royalties month by month, and a forecast range for the next months on one page; `readers`: the advance reader team (who got which book, reviews in, and review requests drafted for the ones to ask, never sent; counts only in briefs); `printcheck FILE.pdf`: the print PDF checked against KDP's and IngramSpark's rules before you upload (the trim and bleed, the margins for the page count, every font embedded, images at 300 ppi, the page count for the trim and paper, a locked file) with the spine width and full cover size KDP's template will ask for (`--cover` checks the cover); `pace`: a manuscript's words a day lately against the words a day needed to make its date, with the chapters left (the weekly review gives it); `blurbs` (1.8.33): the endorsements for each book, who was asked and when, the reply, and the quote approved, with the ask, the follow-up, and the thank-you drafted (never sent; counts only in briefs); `freeze` (1.8.40): the manuscript locked at a named milestone, and every paragraph changed since listed by chapter as a second-proof checklist; `rights` (1.8.40): the rights and permissions log, the quotations, songs and poems, images, and each Bible translation's verses and share of the text against its publisher's limit, each permission's edition, uses, languages, and expiry, with a use outside them flagged; `audiocheck` (1.8.42) checks an audiobook's files against ACX's audio requirements before you upload: RMS, peaks, the noise floor, room tone and spacing, MP3 at 192 kbps or more CBR 44.1 kHz, one channel format, 120 minutes a file, file names, the retail sample; `narration` (1.8.46) lines a transcript of the recording up with the manuscript for a pickup list (sentences left out, lines read twice, likely substitutions), `chapters` checks the audiobook's files against the table of contents, `editions` lists what changed between two editions and drafts the reader's guide to it, and `style` keeps a series' style sheet and checks manuscripts against it, quotations left alone; personal, never tagged work; `sign` (1.8.47) gives short messages to write by hand in a book at a signing or in one you mail, for the person and the occasion, none repeated until the others are used, with an offline page of them for a phone or a printer; `studio` turns a timed sample of your own reading into studio time for each chapter, with retakes and breaks counted apart; `copies`, `price`, `table`, and `order` (1.8.48): your own copies by title and what each cost you, a price and royalty what-if by KDP's published rates, a signing table's list and price sign and what sold, and books bought from you directly, with the packing slip and label; `bible SERIES scene` and `timeline` (1.8.49) put the series' scenes in story order and flag one set before what it depends on, `refs` finds scripture references that can't exist, and `proofs` checks each proofreader's corrections, by page and paragraph, against the next proof |
| `kit-dates` | Important dates (birthdays, anniversaries, work anniversaries), with a to-do and a drafted card or note when one comes up; a gift planner with ideas, budgets, and an order-by date for each gift |
| `kit-touch` | Keep in touch: who you haven't talked to in a while, by your own rhythm for each; calls and meals on the calendar count; `call`, `calls`, and `called` (1.8.46) are the call sheet: who to call now, with the purpose, what you promised, and their good hours in your time; `topic` (1.8.48) saves something for the next time you talk with someone, and it comes up when a meeting with them is set, unless it doesn't suit who else is there |
| `kit-memo` | Voice memos to to-dos (1.8.49): a memo from the car, read from the phone's own transcript or turned into text on this computer, then proposed as to-dos, calls, and notes for a sermon or a book; nothing reaches a list until you say yes, and no recording goes to a cloud service |
| `kit-imposter` | Mail that pretends to be you (1.8.49): `check` a message someone forwarded, `scan` your inbox for your name on an address that isn't yours, with what it asks for (gift cards, codes, money, secrecy), and `warn` drafts a warning for each of your groups to send yourself. Words and addresses only: no model reads the message and no link is opened |
| `kit-errands` | Errands by opening hours (1.8.46): what you need to do out of the house, by place, with the hours you gave each; `plan` makes one trip in the time you have, area by area and earliest closing first, and says which ones will have to wait for the next opening, and whether that's too late; the morning brief gives the ones needed by today or tomorrow. `bring` is what to take to the day's appointments and errands, and what comes home; `done ID --waited 10m` learns a place's usual line (1.8.47). Your own small list: Kit looks nothing up and books nothing |
| `kit-library` | Catalogs folders you choose (collections): tags, full-text and scripture search, scanned PDFs read on the Mac; delivers finished work to an output folder, mirrored to a synced folder if you like (Claude Code asks before mirror and fetch; work and confidential material is never mirrored) |
| `kit-textback` | macOS: text Kit from your phone ("kit today", "kit find ..."); changes come back with a code to confirm; "more" sends the next page of held alerts, and "skip SECTION", "less SECTION", or "more SECTION" tunes the brief (kit-tuning) |
| `kit-letter` | A Word letter from plain text: `build` leaves room for a pen signature; `sign` adds your saved signature, and Claude Code asks you each time |
| `kit-settings` | How briefs reach you and which app your to-dos sync with, work and personal; `show --all` lists every setting (run config, setup fields, JSON configs) with its source, status, and description; `ui` opens a local page to change the safe ones, grouped by area with search, plain-English help, and one Review & save step that takes a snapshot first; `profile` (1.8.48) keeps a named set of settings switched on together until a day you name, and the page shows Kit's schedule on a 24-hour line, with the times changed there, and what's new beside its setting; `look` (1.8.49), and the page's Review step, show what a change would do to the next brief, texts, and work page before it's saved, and `desks` lists everything that puts a section in the brief, with who sees it |
| `kit-docs-archive` | Moves superseded versions of your documents (Word, PowerPoint, PDF, Excel) into the docs folder's `archive/`; preview first, `--yes` moves; skips open or locked files; nothing is deleted |
| `kit-config` | Configuration snapshots: `snapshot`, `list`, `diff`, and `restore` Kit's settings (never credentials); restore previews first and snapshots the current state, so it can be undone. Taken automatically before every settings save, install, and update. `inspect` (1.8.42): each setting that isn't a credential, the value Kit actually uses and where it came from (the config file, an environment, or the default) in the scheduled runs, your terminal, and Claude Code, with where they'd disagree and config lines Kit doesn't know |
| `kit-docsite` | Your personal how-to site (links, how-tos, reference notes, Kit's docs) in DOCSITE_DIR: `init DIR`, `new TITLE`, `build` (Zensical or MkDocs; Kit's docs and glossary regenerated; the built pages checked for outside fetches), `check` (front matter, raw HTML, secret-shaped strings, stale pages), `status`, `open`. Opened from disk with offline search; written to move to SharePoint or Confluence later. Never installs anything |
| `kit-upkeep` | The home upkeep calendar in `upkeep.md` (filters, smoke and CO alarms, gutters, seasonal checks): `init` starts it from a starter list, `done TASK` records it, `add` a task of your own with an interval or months, `due` what's due (`--todos` adds each to your to-do list; checking one off there counts as done). With UPKEEP="on" the morning run adds the due ones and the brief says so |
| `kit-audio-brief` | Your personal morning brief as a short audio file for the phone, for the drive: today's personal text read aloud (`--named` also names your personal to-dos, dates, and renewals), never work items or pastoral care; `--script` prints what it would say, `voices` lists the voices, and `--deliver` puts it in Kit Output > Other > Audio brief for the phone mirror. macOS say, Windows speech, or espeak; no model call. With AUDIO_BRIEF="on" the morning run makes it; `screen` (1.8.46) makes the whole brief a page for a screen reader, on this computer only: headings in order, links to what's overdue and what needs a decision, tables read out as sentences |
| `kit-quietday` | The quiet-day brief: compares Kit's files with the last morning brief (to-dos added, finished, or come due; open alerts; new health problems; more proposals waiting; a desk's section with a new line; more meetings than QUIET_DAY_MEETINGS on the saved calendar) and, when nothing changed, the morning run asks for the short form of the brief (QUIET_DAY, QUIET_DAY_MAX lines); the model still writes the usual brief when mail or the calendar has news. `--json`; holds counts and digests only |
| `kit-changes` | Changed since the last brief: new deadlines, moved meetings, and new blockers since the last brief that went, each with where it came from (QUEUE.md and its line, or the calendar); the morning brief gets it as a short block (CHANGES), [work] items tagged as usual |
| `kit-approvals` | Decisions waiting, one page: commitments to confirm, meeting actions, tools the new-tool alarm holds, ledgers Kit can't read, texts held or not sent, text-back changes waiting for a code, lessons, and brief tuning, each with the command that settles it (briefs/decisions-waiting.md); nothing is settled here; `short` (1.8.48) is the decisions-only brief: just what needs a yes, a no, or a date from you, a line each |
| `kit-sections` | Why a section is missing from the brief: no records today, turned off, a hook that failed or took too long, a connector that didn't answer, or a model step that was skipped; the brief ends with "Not in this brief" |
| `kit-tuning` | Brief tuning from the phone: reply skip, less, or more with a section's name; Kit keeps the tally and, once a month, proposes changes to the brief's sections; `yes P1` makes one stick (briefs/brief-tuning.txt), `drop SECTION` takes it back |
| `kit-shortcuts` | Apple Shortcuts for the phone that file into Kit Inbox: a to-do with its tag, a prayer request, a trade note, or a receipt photo; `write` saves the recipes, `check "LINE"` shows what the phone sync would do with a line |
| `kit-life` | Your personal-life dashboard: one private page (life.html, readable only by you) with your personal to-dos, important dates, keep in touch, renewals, home upkeep, books, decisions to look back at, and your own desks' panels (.install/life.d/); no [work] line ever; `--open`, `--print`; LIFE_DASHBOARD has the runs rebuild it |

**Architecture work**

| Tool | What it does |
|---|---|
| `kit-airegister` | The AI system register: each AI use case with its model, the data it touches, its risk tier (low, medium, high, prohibited), the NIST AI RMF controls that cover it, its owner (a role), its status, and its last review; `add` and `set` (read-only without `--write`), `check` for what's missing or out of date (a high tier without all four functions, personal data without its privacy check, a vendor's model without third-party risk, an overdue review), `suggest ID` for the controls to consider, `controls` for the AI RMF Core |
| `kit-answers` | Answer intake: answers to open questions found in a pasted chat, a saved mail, or a screenshot (`propose`), or in closed tickets' resolution notes from a ServiceNow or Jira export (`harvest`), as proposed closures (Q-ID, answer, source, the role that answered); `apply N --yes` (or `apply all --yes`) records them in the tracker first (kit-questions answer), then shows where each goes and the sync check; `list`, `drop` |
| `kit-bundle SOURCE --to FOLDER` | Version bundle publish: a new version of a document written to every copy made from it, and their PDFs, in one step: the plan first (each copy found by name in the folders, its version, Document ID, and what would happen), then one `--yes` that writes them all in place through kit-inplace (archive copies first; another library's copy keeps its own Document ID; nothing written if any copy can't be), the identity report, and the publish log; `check FOLDER` for copies that trail; `log` |
| `kit-recovery PROJECT` | Recovery feasibility: the RTO, RPO, and availability a design states (or its IA does) tested against the design meant to meet them: the recovery pattern (active-active to a cold redeploy, or a single site), automatic or manual failover, replication and its lag, backups, stated restore and redeploy times, and the standby's size; each finding FAIL, RISK, or OK with the arithmetic. Exit 1 on a FAIL (`--strict`: a RISK too). Read-only |
| `kit-fitness` | The fitness function register (1.8.42): each system's measurable qualities (a latency budget, RTO and RPO, availability, cost per transaction, throughput, an error rate) with a target, an owner, how it's measured, and how often; `measure ID VALUE` checks a measurement against the target (times convert); `stale` lists the ones due a measurement; the weekly review names the stale ones and the ones that missed their target. Work content, tagged [work] |
| `kit-refarch` | Suggests which published reference architectures fit a demand, ranked, with why. `conform GDS [--refarch DOC]` checks a design against its reference architecture: the numbers it sets (availability, RTO, RPO, TLS, key length, retention), each normative sentence, and the components, with a proposed exception-register entry per deviation (`--write` saves the report). Exit 1 when it deviates |
| `kit-precedent` | Ranked search of the library's indexes and registers for precedent; `--closest N` gives the N past IAs and GDSs closest to a demand or request (text, or `--from` a Markdown or Word file), each with path, date, matched words, and superseded or old, and `--brief` prints a "Closest precedents" block. The IA and GDS writers run it before every new draft |
| `kit-sysprofile` | One-page profile of a system from the library's records, every line cited |
| `kit-signoff` | Sign-off ledger: who approved which version of each IA or GDS (by role), when, and how, with each approved file's SHA-256; `status` per document (approved, still needed, edited since approval) and `check FILE` (is this exactly the approved copy?); `packet PROJECT ADR` (1.8.40): the decision evidence packet, one export per architecture decision with the ADR, the source versions it cites and their SHA-256 now, the reviewers' verdicts, the sign-offs and their hashes, and the gaps, sealed with its own SHA-256; `consent` (1.8.46): a review board's consent agenda, the documents with only the board's own approval left, and the ones to discuss, each with its reason |
| `kit-inplace` | Edit-in-place guard for documents in a shared library or synced team folder: `begin FILE` copies it to `archive/` as `<name> v<version>` (never over an existing copy) and records its file ID, SharePoint item (kit-spcheck), Document ID, and version; `write FILE --from SCRATCH` puts a scratch copy's content into the same file, refusing a swapped or renamed file, a different SharePoint item, a copy the sync client hasn't settled, a missing archive copy, a lost or changed Document ID, a file open in Office, or one changed since; `check FILE` confirms the same file and Document ID and warns when the version or Document History wasn't updated; `history-row FILE --from SCRATCH` drafts the Document History row (version, date, author, and a summary of what changed against the archive copy) in the table's own columns, for you to paste; `diff FILE [--from SCRATCH]` shows what changed against the archive copy (or what a write would change) section by section, with the version and the history rows added (`--html`, `--deck`, `--write`) |
| `kit-spcheck` | SharePoint item identity for a synced document: the sync client's item ID (OneDrive on a Mac through fileproviderctl, on Windows through the shell's properties), the Document ID and its GUID inside the file, and the file ID. `FILE` shows it, `before FILE` records it, and `after FILE` says whether a write kept the same SharePoint item (same, different, or unknown, and why), warning when the copy isn't uploaded yet and stopping on a conflict or a newer version in the cloud; kit-inplace makes the same check around each write (`--json`) |
| `kit-derive` | Master-first documents: one master Word file and the copies made from it, with a manifest beside the master naming each copy's file, the sections it keeps or drops, and its title. `plan` shows what each copy would hold, `drift` the copies whose sections no longer match the master (and any edited directly), `build` writes the copies (`--out`), and `push` puts them into the shared copies through kit-inplace, skipping one edited directly, or one with no record of a push to compare it with, unless `--force` (`--only NAME`, `--json`) |
| `kit-pdfdiff` | What changed between two versions of a document, section by section, in any mix of Word, PDF, PowerPoint, and Markdown: sections changed, renamed, added, and removed, and the changed sentences word by word, with a PDF's running headers, footers, page numbers, and hyphenation taken out first. `--html OUT` a side-by-side page, `--deck OUT.pptx` a short deck of the changes (on your writing.md deck template, or `--plain`), `--write` saves the comparison in the project's reviews/. Exit 1 when they differ |
| `kit-render` | Render and preview: turns Word and PowerPoint files into a PDF and page images through Office (on a Mac or Windows) or LibreOffice, then checks the page count, blank pages, fonts not embedded or swapped, and a deck's slides against its pages; `contact.html` shows every page at a glance. Output in briefs/render/ (or `--out`); `--engines` lists what's installed |
| `kit-cover` | Cover and properties check for a Word document before it goes out: the version on the cover, in the properties, the headers, and the Document History agreeing; template text left behind (Base Template, PROJECT NAME, [bracketed] prompts, placeholder content controls) anywhere in it; the Title property against the cover; history rows dated in the future; and the template it's attached to. Exit 1 a failure, 3 warnings only. Read-only |
| `kit-legibility` | Figure legibility: the printed size of the smallest text in each figure of a Word document at the width it's placed (SVG font sizes, a draw.io diagram inside a PNG or SVG, an estimate for a plain picture from its resolution), flagged under 7 pt with the width or font size that would fix it; one picture with `--width`. Read-only |
| `kit-comments` | Review comments in a Word document or deck: `list FILE` (open and resolved, threads, who and when; `--open`, `--resolved`); `strip FILE --out NEW` writes a copy without the resolved comments (or `--all`), never touching the original. Word only for strip. `harvest PROJECT` gathers every thread in the project's documents into one tracked list (`PROJECT/comments.md`: new, open, replied, resolved, gone, by initials, your Decision and Reply kept); `--write` saves it |
| `kit-diagtext` | Diagram-to-text check: a figure caption naming another version of the diagram, a protocol or port the text gives differently from the line's label, a count the diagram doesn't draw ("6 nodes" vs 4), components in the text's component table missing from the diagram, and diagram components the text never names. Ranked, each with the section and the diagram's page and element id. Reads draw.io, Visio, and the diagrammer's -spec.json; `PROJECT` checks the newest draft against diagrams/; `--write` saves the report in reviews/ |
| `kit-dedupe` | Repetition and consistency check: statements repeated across sections (word for word or nearly), with which to keep and which to cut, and figures that disagree: costs, counts, milestone dates, and Q-IDs open in one place and closed in another or defined twice. `--write` saves the report in the project's reviews/ |
| `kit-acronyms` | Acronyms a draft never spells out, or spells out too late, each with a proposed meaning and where it came from (the draft, the project's glossary first, the project, glossaries, the templates); unknown ones as questions; `--table` gives a paste-ready acronyms table. Never changes the draft |
| `kit-glossary` | Glossary keeper per project (`PROJECT/glossary.md`: term, meaning, also written, avoid, source): `build --write` starts one from the project's documents, `add`/`remove` keep it, `check` finds terms spelled several ways, a form to avoid, an acronym expanded differently across documents, acronyms missing from the glossary, and glossary terms no document uses; `table PROJECT [DOC]` gives a paste-ready glossary table; `insert PROJECT DOC --out NEW` puts the terms DOC uses into a copy of it, in place of its Glossary table or as a new section (Word or Markdown; DOC is never changed). kit-acronyms reads it first |
| `kit-tables` | The numbers in a document's tables added up again (1.8.48), in Word, Markdown, PowerPoint, or CSV: totals and subtotals, a row's own total, quantity times price, each share of a total, and a cell whose unit isn't its column's; each cell that doesn't agree is named with what it says and what it comes to, with rounding allowed for. The file is only read |
| `kit-pages` | Page budgets: each version of a document against its budget in `facts.md` (`kit-facts set PROJECT "Pages executive" 4 --unit pages --alias "*-executive*" --write`), and the sections to cut when it's over; the readiness score takes points off for an overrun |
| `kit-facts` | Per-project fact sheet (`PROJECT/facts.md`): the agreed numbers and names (cost, rollback time, sponsor) with unit, aliases, source, date, and who agreed (by role). `set ... --write` keeps the old value as superseded; `check PROJECT DOC` / `check-all PROJECT` reports CONFLICT (a different value) and STALE (a superseded one). `library` (show, set, remove, promote, due) keeps the reference fact library shared by every project (`reference/facts.md`), each fact with an expiry date; checks use it where the project's sheet is silent, and the weekly review lists the facts due to verify again |
| `kit-drift` | SharePoint and OneDrive copy drift: same-named documents (version, " - Copy", "(1)" ignored) whose contents differ across libraries or folders, newest first; and template copies left in project folders (placeholder names like DOC-###, or byte- or text-identical to a template). `--since`, `--json`, `--check`. Skips cloud-only files without downloading them. Read-only |
| `kit-docs` | Rebuilds your internal documents about Kit from a manifest (`docs-build.json`): `plan`, `build` (steps, PDF, qpdf, checks, page counts, copies, a result table; `--archive`, `--stamp` only when all passed), `bump V` (version labels, never revision rows), `status` (which docs are behind the code) |
| `kit-settings questions` / `answer` | The open setup questions (fields still "not set"), highest priority first, with the agents that read each, a question, and an example; `answer FILE FIELD VALUE` previews one change and `--write` saves it (backup, commit, log). `kit-settings ui` walks them one at a time in its Setup section, open first on a new install |
| `kit-selfeval` | Self-evaluation draft for a review period: finished work from the accomplishments log grouped under your goals (memory/context/reviews.md), each claim dated and cited, monthly reports listed, impact and reflection left as prompts, `--words` to fit the form. `--write` saves briefs/reviews/; `--deliver` adds a Word copy to Kit Output. Draft only |
| `kit-360 NAME` | 360 feedback draft for a colleague from shared work evidence: your kit-feedback notes, library documents, status reports, meeting actions they own, and accomplishments that name them, each dated and cited; areas to grow only from recorded coaching notes; flags thin evidence. `--write` saves to the private feedback/ folder. Kit sends nothing |
| `kit-timeoff START END` | Time-off pack: what will slip (queue items due while away or just after, PPM Express key dates from the last pulse snapshot, meetings to decline or forward), internal and external out-of-office drafts, delegate notes per [work] item, and the handoff agent's brief (`--brief`, or `--handoff` to run it). `--write` saves briefs/timeoff-START.md. `auto` finds leave and travel on your calendar in the next three weeks and makes each one's pack once (the morning run does this; TIMEOFF_AUTO). Nothing is set or sent; `back` is back from leave (1.8.42): what happened while you were away (decisions in the minutes, handoffs closed, what's still yours: to-dos slipped or due, commitments and meeting actions to confirm, handoffs to check in on), with what was settled left out; the morning brief has it on your first two working days back (TIMEOFF_BACK) |
| `kit-trace` | Requirement-to-evidence matrix: IA requirement to GDS section, test case, change step, and POC verdict, with gaps flagged; `--xlsx` writes it as an Excel workbook for reviewers (gaps shaded, Reviewer status and notes columns, gap, orphan, and summary sheets), with no Excel or add-ins needed |
| `kit-iadrift PROJECT` | IA-to-GDS drift: where the design contradicts its impact assessment (resilience such as active-active, MFA, single sign-on, encryption at rest and in transit, the regions named) or sets a weaker target (availability, RTO, RPO, TLS, key length, retention), or doesn't say something the IA commits to; for each, the IA update or the deviation entry (a kit-exceptions command) to choose between. Exit 1 when something has drifted. Read-only |
| `kit-csf` | Coverage of a NIST CSF 2.0 mapping per Function, with gaps, blanks, and ID checks; `--portfolio` across projects |
| `kit-sizing` | Rough-order compute, storage, and network sizing, every assumption shown |
| `kit-diagram-diff` | What changed between two versions of a draw.io or Visio diagram |
| `kit-diaglint` | Checks draw.io and Visio diagrams against your team's diagramming standard (a JSON rules file): palette, fonts, title block, legend, line types, connectors, shapes, view labels |
| `kit-onepager` | One-page executive summary of an IA or GDS (Markdown, .docx, or PDF), every line cited, "not stated" where the document is silent; Markdown, JSON, or Word |
| `kit-readtime` | Reading time and level for a document, section by section (words, minutes, grade level, reading ease), with an executive summary past a page, or a section far denser than the rest, flagged; Word, PowerPoint, PDF, Markdown, or text; `--json`, and `--write` saves the report in Kit's briefs |
| `kit-patterns` | Pattern cards: `draft DOC --write` turns a signed-off IA or GDS (kit-signoff says approved) into a one-page card in the library's patterns/: the problem, context, solution, key decisions, when to use it, risks, components, and the numbers it sets, every line cited; `list`, `find TEXT`, and `check` (a card whose source changed, went, or has a newer approved version) |
| `kit-preread` | Before a design review: Kit's red team reads the document (Word, PowerPoint, Excel, PDF) in a closed run and gives the findings that matter most, what it doesn't say, and five questions to ask, each tied to a finding; Claude Code asks before it runs; never texted |
| `kit-review-loop` | The review loop for a draft IA or GDS: `plan` shows the steps, agent commands, and cost; `run` runs the reviewer, then the red team, threat modeler, and standards checker side by side, unattended, and reports the cost (Claude Code asks first); `merge` puts every finding in one table ranked must fix, should fix, nit, for your accept, change, or reject; `feedback` turns your decisions into the writer's `feedback-v<next>.md`; `score` gives one "ready for ARB" score from the latest reviewer, red team, threat model, and standards notes, and `status` lists every project's; `disagree` (1.8.40) is the reviewer disagreement register: where the notes pull opposite ways on the same thing, grouped, with the decision needed (merge says when there are some). With `SECOND_OPINION="on"`, `run` also asks another model for a second opinion (kit-second-opinion) and `merge` puts its SO- findings in the same table. One click in `kit-settings ui` (Review loop) runs it, and the dashboard's Reviews panel links each result |
| `kit-second-opinion` | Another model's opinion of a draft IA or GDS, for the review loop's decisions table: `run` sends the draft as one prompt (no tools, no file access) to the profile `SECOND_OPINION_PROFILE` names in models.json, any API, a local `command`, or a `manual` website you paste into, after a data-class gate with no fallback, and saves its findings as SO-1, SO-2, ... in `reviews/`; `import` saves an answer you pasted back; `status` shows the profile, what it may take, and whether a draft may go. Nothing reaches the writer until you accept it in the decisions table. `check FILE --kind KIND` (letter, grant, sermon, book, or general) gives any document a second opinion with a prompt for that kind of work, saved beside it; `set` gives the profile its own provider in models.json, as the settings page's Second opinion panel does; `offer FILE` (1.8.33, SECOND_OPINION_ASK) says whether to ask you about a second opinion of a new document, and which model it would go to. A profile can name OpenAI's Responses API with a reasoning effort (a GPT model at medium effort, say) and a fallback for when the API refuses for billing (a manual profile you paste into); an answer cut off at the output limit says so |
| `kit-rehearse` | Before your own design goes to a review board: the ten hardest questions the board will ask, where the document answers each (or that it doesn't) with the points of a strong answer, a two-minute talk track, and the gaps to close; a closed run like kit-preread; Claude Code asks before it runs; never texted |
| `kit-notecoach DECK.pptx` | Speaker-note coach: a deck's notes read against its slides: missing or thin notes, notes that read the slide out, a slide too long to say, an acronym said before it's spelled out, a number given differently from the slide, and filler words; the time it takes at a steady pace (`--wpm`, default 130) against your slot (`--minutes`), with the slides to shorten. No model run; never texted |
| `kit-decisions` | Drafts proposed ADRs from architectural decisions in meeting minutes, with the classifying rule shown; never accepts anything |
| `kit-principles` | The principles ledger: each ADR tagged with the architecture principles it applies or waives (`tag`, kept beside the ADRs; the ADR itself never changes, and its own "Principles:" line counts too), and each quarter's most-waived principles as evidence when the principles are revised (`report --write`); the first weekly review of a quarter names them |
| `kit-revisit` | ADR revisit triggers: each decision's "Revisit when" conditions (a date, a vendor release, a volume threshold), from the ADR or added in a ledger beside the ADRs (the ADR never changes), fired by the date, a release you record (`seen`) or the radar's eol.json lists, or the latest measure you record (`measure`); the weekly review lists the ones that fired until you `ack` them |
| `kit-links` | One graph of each project's decisions (ADRs), documents, minutes, evidence (reviews, sign-offs, test results, traces), and [work] tasks, linked by what the files say (ADR and requirement IDs, file names, the ADRs' own fields); `PROJECT` shows it, `--mermaid` draws it, `show ADR-0007` gives one item and everything linked to it, and `gaps` lists what's missing: accepted ADRs no evidence names, superseded ADRs still cited, ADRs named but missing, requirements in no evidence, actions of yours not in the queue; `--write` saves it in reviews/. Read-only |
| `kit-viewpoints` | DoDAF-style viewpoint drafts (OV-1, SV-1, SV-4, DIV-2) from a GDS, every element cited, with a draw.io file per view in the team style |
| `kit-coverage` | Framework coverage per design and across the portfolio (CSF 2.0, Zero Trust, Secure by Design, standards, threat models, red team, waivers), filtered by your framework profile; HTML and JSON. `--trend` shows each design's Secure by Design score month by month from its dated review notes, with the change since the month before and the portfolio's average |
| `kit-controls` | Look up NIST SP 800-53 Rev 5 controls and MITRE ATT&CK techniques and mitigations, search both, and suggest techniques and controls for a threat model (marked "suggested"); offline |
| `kit-exceptions` | Policy exception register: list, add, and what's expired, expiring, or overdue for review (with a morning alert); `exit` (1.8.40) keeps measurable conditions for retiring an exception, each met only with its evidence, and `propose-close` drafts the closure proposal for the approver when they all are (the register's status stays the approver's to change) |
| `kit-pbc` | Audit request (PBC) tracker: track auditors' requests, gather an evidence pack per request, draft responses (never sent) |
| `kit-vendors` | Vendor evaluation desk for a buy decision: RFP questions with must-haves and weights, the questionnaire to send, vendors' answers imported from CSV, XLSX, Markdown, or DOCX, scores side by side, dodged questions, failed must-haves, and a one-page recommendation for your review; `claims` (1.8.33) is the vendor claims log: what vendors promised in meetings and mail (dates, features, prices, SLAs) beside what the contract and their roadmap say, with `due` listing the ones to raise (past due, a meeting with the vendor coming up, the renewal within 90 days) and `extract` proposing claims from minutes or a saved mail; `sensitivity` (1.8.40) moves each section's weight alone and says at what weight another vendor ties the winner, and the closest call; `claims test` (1.8.40) turns a claim into a proposed acceptance test (the demonstration, a measurable pass condition, the evidence, and who judges it, never the vendor); `exits` (1.8.40) is the exit-plan register: each vendor's contract end, how the data gets out, the switching cost, and the last review, flagged a quarter before the contract ends (the weekly review lists them); never sends anything |
| `kit-cmdb` | The CMDB counts a document cites (1.8.40), each kept with the filter that gives it (`cite`), counted again against each new export of the CMDB (`snapshot` a CSV, or CMDB_EXPORT or CMDB_EXPORT_CMD each week), with the change since the document and since the last snapshot flagged at CMDB_DRIFT_PCT (`check`), and `diff` between two snapshots: rows added, removed, and changed, and the counts by a column; the weekly review says which cited counts drifted. Work content in the library; the CMDB is never changed; a key on more than one row is reported as unresolved, and `--key` takes two columns (1.8.46) |
| `kit-wsjf` | Cost-of-delay ordering (1.8.33): a proposed order for the demand register, WSJF-style (value, time criticality, and risk over size, from its columns, its dates, and its words, with your own scores in memory/context/wsjf.md), each with the reasons and where it moved from the register's own order; `explain NUMBER` shows one's scores, `--write` saves briefs/wsjf-DATE.md; the weekly review lists the order when it differs (WSJF_BRIEF). A proposal only: the register isn't changed |
| `kit-digest` | Monthly architecture digest from Kit's registers, no model call: the month's decisions, reference architectures approved or changed, end of support in the next six months, exceptions expiring in 60 days, and what's coming to the review board; drafted for your edit, and on the first weekly review of each month with `ARCH_DIGEST="on"` |
| `kit-archradar` | Architecture decision radar from Kit's registers, no model call: decisions in the last 30 days, ADRs waiting on a decision longer than ARCH_RADAR_WAIT_DAYS, revisit dates fired or coming, reference architectures past or near their next review, exceptions expired or expiring, and end of support, as needs attention now, the last 30 days, waiting, and the months ahead (`--back`, `--ahead`, `--json`, `--write`); the weekly review shows what needs attention with `ARCH_RADAR="on"` |
| `kit-questions` | Open-question tracker per project: extract questions from drafts and notes, draft messages by owner (never sent), record answers (`--by ROLE` for who actually answered), show where each answer goes. `map` is the contact map by role (who answers what, how fast, and the questions that went to the wrong team first); `route TEXT` says which role to ask; `register` lists every open question across the projects with its owner, wait, and what it holds up, and `--chase` drafts one message per owner role (never sent); `sync` checks the tracker, the drafts' open-questions section, and the open-questions document agree (exit 1 when they don't, so a build can stop on it) |
| `kit-templatecheck` | Template drift check: sections missing, renamed, reordered, or added, the template version, leftover placeholder text, and the template the document is attached to (Normal.dotm called out). A deck (.pptx or .potx) is checked against the deck template: theme fonts and colours, slide size, layouts not in the template, and fonts typed over the theme. `scan [ROOT...]` lists every IA and GDS draft built on a superseded template (claimed version, or inferred from older templates in archive/), then unknown versions, then a count of current ones (`--type`, `--since`, `--json`; `--brief` for the weekly review). Read-only |
| `kit-holes` | Holes across a project's documents: TBDs, owners given as a person's name or address instead of a role, risks with no owner, and which of them another document already settles (a TBD answered elsewhere, a risk's owner in another draft). Reads the newest version of each draft in the project, or the files you name; `--write` saves the report in the project's reviews/ (`--json`). Exit 1 when it finds any |
| `kit-precheck` | The writer's self-check before a draft goes to review: the template check, the cover check (Word and decks), acronyms, the fact sheet (when the project has one), the page budget (when set), the holes check, and IA drift for a GDS with an IA, with the duplicate, reading time, and legibility checks as notes; one line each, fixes first. The GDS and IA writers run it and report it (`--type`, `--ia`, `--json`, `--write` saves it in reviews/). Exit 1 when something needs fixing |
| `doctor.py --readiness` | Agent readiness (no known limit, limits, blocked) and why, by cause; the source for readiness figures in the docs |
| `kit-alerts` | Open alerts (runs, cost, connectors, connector-guard integrity, agent drift, library indexes, items waiting too long, policy exceptions); `check` recomputes; `drift --diff <agent>` shows a drifted agent |
| `kit-stakeholders` | Stakeholder map by role (never names) from the demand register, minutes, status reports, intake notes, and RACI tables; `--raci` drafts the RACI matrix, deliverables by role, with one Accountable each and the inferred letters starred; `--prep ROLE` is the prep sheet for a meeting with that role: their projects, what you owe them and they owe you, open questions and decisions waiting on them, the last minutes, and talking points (`--project`, `--write`) |
| `kit-labcheck` | Flags production or confidential data in lab requests and runbooks; warns when a runbook names no hardening baseline |
| `kit-lifecycle` | End-of-support early warning from an inventory and sourced dates: past, extended (inside paid extended support), urgent, warning; a data-quality section; `--import` turns a CMDB export into the inventory |
| `kit-depradar` | Dependency radar: for each platform kit-lifecycle flags (past end of support, in extended support, 12 or 24 months left), every IA and GDS that names it at that version, with the section and words, and the ones that name it with no version, to check; other names in the radar folder's aliases.json; `--write` saves it beside the lifecycle summary, `--brief` the weekly review's lines. Read-only otherwise |
| `kit-timeline PROJECT [DOC]` | Timeline sanity check: a document's ranges and stated durations (weeks, working days, months, sprints) tested against the calendar, weekends and holidays (us-federal, us-market, your own days off), the review board's and change board's dates or cadence, change freezes, and your leave; each finding FAIL, RISK, or NOTE with its section and words; `holidays YEAR`; setup in memory/context/timeline.md. Exit 1 on a FAIL (`--strict`: a RISK too); `--write` saves it in the project's reviews/ |
| `kit-roadmap` | Drafts a 1-to-3-year technology roadmap |
| `kit-techdebt` | The technical debt register: add, update, accept, and close items (a preview until `--write`), ranked by risk, end of support, waivers, target dates, and the cost to fix, with every reason shown; the month for the digest, and the weekly review's lines |
| `kit-project` | Creates a project's folder skeleton by type (dry run unless `--yes`) |
| `kit-quality` | Recurring review findings become proposed lessons and template changes |

**Team and sharing**

| Tool | What it does |
|---|---|
| `kit-team` | Sharing between Kits: sync, list, search, inbox, send (with your yes), ack, purge, `load` (team demand load), `experts` (who has done X) |
| `kit-teammap` | Team coverage map: who is on what and how loaded (PPM Express, read only), anyone over the limit, the systems and domains only one person knows, and a cross-training plan with a suggested backup for each |
| `kit-peer-lessons` | Peer lessons: other Kits' shared lessons (from kit-team sync) waiting for your yes or no; `show N` in full; `accept N --yes` makes it one of your lessons (lessons/ and INDEX.md, @ imports and links made harmless, never re-shared), `decline N`; a changed one comes back; `brief`; the team dashboard shows each lesson's state |
| `kit-peers` | You beside your peers: your counts (replies owed, meeting actions, flagged platforms and documents, timeline findings, peer lessons waiting, open questions, review readiness) next to the team's median and each Kit's shared pulse, by Kit id and role, stale ones marked; counts only; `--write` saves peers.html (yours alone), `--open` |
| `kit-plugin` | Packages agents, templates, shared lessons, and skills as a Claude Code plugin marketplace; checks it before merging; never publishes |

**Models and agents**

| Tool | What it does |
|---|---|
| `kit-models` | Which model each agent and run uses, from `models.json`; `apply` writes them |
| `kit-homelab` | The home lab desk: each machine's GPUs, drivers, the models installed, and what it serves at which address; `check` asks each service what it serves (your own addresses only), `drivers` flags a driver behind the newest known (`drivers refresh` looks up ROCm's), and `kit-model` checks Kit's local model address in models.json against the lab, with `--apply` to change it (backed up first); the weekly review lists services down, driver updates, and an address out of date. Personal; kept out of git, never texted |
| `kit-lane` | The model lane (1.8.33): small jobs (summarize, outline, clean up, pull out fields, answer a question about a text; `transcribe` an audio file) go to the profile models.json's "lanes" names for the audience, your own hardware for personal ones and your organization's gateway for work ones, never to Claude, each within its data class (LANE_PERSONAL_CLASS, LANE_WORK_CLASS) and models.json's ceilings; `status` checks each lane answers, `report` is the month's jobs and what they'd have cost on the compare profile (the weekly review gives it in a month's first week, LANE_BRIEF). No text goes in the ledger. A file from one of Kit's confidential folders (care notes, prayer requests, the journal, the credit desk, and the rest) is refused before any model is asked, the same decision a second opinion makes (1.8.41) |
| `kit-delegate` | Sends one bounded task to a model profile; also an MCP server (`--mcp`) |
| `kit-chat AGENT` | For a chat in the Claude app linked to this computer, which can't start Kit's agents itself: one agent does the work here, in a closed, unattended run with its playbook and the brief (checked by kit-brieflint first), only the tools in `ALLOW_TOOLS_CHAT` (approved once in the config), and the deny list every unattended run gets; `--agents` lists the agents, `--explain` shows what a chat job may do; Claude Code asks before it runs |
| `kit-run` | Experimental: runs one of Kit's agents outside Claude Code |
| `kit-evals` | Agent checks: static (free) and live (`--live --yes`, costs money); `compare AGENT --yes` (1.8.42) runs the agent's cases side by side on each model profile that may take them (the local model, Claude through Claude Code, ChatGPT, a work gateway), one turn each, scored on misses, usable answers, time, and cost (an estimate first) |
| `kit-brieflint` | Brief linter: before Claude Code briefs one of Kit's agents, a hook checks the brief against the standing rules (no sending, deleting, writing to shared systems, installing, trading, git, committing you to anything, settings, money, or a credential in the text) and asks you first when one is broken (BRIEF_LINT: ask, deny, warn, or off); `check FILE` lints a brief by hand, `rules` lists them, `log` shows what was flagged by agent and rule (never the brief's text) |
| `kit-reportcard` | Agent report cards: each agent's month, staff agents and reviewers alike: runs (from your sessions, kit-run, and the review loop), finished and failed, the model, tokens and estimated cost, time a run takes, briefs flagged, review findings you accepted, changed, or overturned, your verdicts on its drafts, and a note on its model; `mark AGENT VERDICT --write` records a verdict (accepted, edited, or rejected) |

**Safety and operations**

| Tool | What it does |
|---|---|
| `kit-pause` | Kill switch: stops scheduled runs and connector calls until `kit-pause resume` |
| `kit-permissions` | What each unattended run may do and what it never may: `explain MODE` shows its own list, its deny list and why each rule is there, and which of your Claude Code allow rules it takes back; `list` gives every run in a line; `deny MODE` prints the deny list as the run gets it; `drift` checks that every ask rule still fires when its command is chained or wrapped and that no allow rule lets one through (a model of Claude Code's matching; the installers run it last); `changes` lists the Claude Code rules the last install added, retired, or kept, and the tools the new-tool alarm holds. Read only; `prune` (1.8.49) lists the allow rules nothing has used in 90 days and the ones broader than what was ever run, and takes out the ones you say |
| `kit-connect` | Connector check: guard, credentials by name, Claude Code health; a server Claude Code doesn't list says why (folder not trusted, turned off, waiting for your approval, or not configured) |
| `kit-mcp-env` | Starts an MCP server with its tokens from the Keychain (Credential Manager on Windows), in that server's environment only: `kit-mcp-env JIRA_PERSONAL_TOKEN -- <the server's command>` in its `claude mcp add` line. A missing token stops it with a note naming the entry; `--check` says where each one is, by name |
| `kit-ppmx` | PPM Express from Claude Code or Claude Desktop, on macOS or Windows: reads portfolios, projects, tasks, key dates, deliverables, ideas, and resources (with "me" in person filters, and `list_my_work` for your own tasks and deliverables across projects), and creates or updates them, asking you before each change (confirmed against the live API on 02-Nov-2026). `serve` (the MCP server), `check`, `tools`, `call`, `desktop` (adds it to Claude Desktop), and `setup` (the steps, changing nothing). `pulse`: the portfolio pulse (projects turned At Risk or Critical, key dates slipped or coming due, what changed since last week), in Monday's brief with `PPMX_PULSE="on"`. `actions`: meeting actions from the scribe's minutes as proposed tasks to create or update, each made only on your yes, one at a time (`actions apply N`). The same package runs as a team service on OpenShift: `shared/ppmx/openshift/INSTALL.md` |
| `kit-backup` | Checked archive of Kit's folder and history to a folder you choose (local or shared), encrypted on request; `verify`, `restore`; `offsite` copies the newest checked backup to a folder off this computer and re-checks the copies there (BACKUP_OFFSITE); `rehearse` (1.8.42) restores the newest backup into a throwaway folder, checks what came back against your Kit (files, to-do list, ledgers, history: counts only), and deletes the folder; the backup job does it every BACKUP_REHEARSE_DAYS (30) and the weekly review says how it went |
| `kit-selftest` | The nightly self-test (1.8.33): Kit's own test suite, run at 2:30am by the selftest job (SELFTEST) with low priority; `status` is the last run (green with the count, red with the failing tests, or stale after SELFTEST_STALE_HOURS), `show NAME` a failing test's output, `run [--only NAME]` a run now; the morning brief gets one line. Nothing leaves this computer; `dates` (1.8.49) runs Kit against a pretend clock through a leap day, both clock changes, midnight, and the year end; `canaries` (1.9.0) sends sample mail and documents with planted orders through every door outside text comes in by, and says where Kit's untrusted label didn't hold (each weekly review); `canaries --model --yes` asks a real model |
| `kit-audit-export` | A dated evidence pack of Kit's controls for a compliance or security review; `--controls` organises it by control for an audit request, with gaps listed |
| `kit-restday` | The rest day (REST_DAY, sunset to sunset at REST_DAY_LAT and REST_DAY_LON, or midnight to midnight): `status`, `sunset [DATE]`, `list` of texts held for its end; the weekly review waits for its end before it runs (WEEKLY_AFTER_REST), and texts that would go out during it wait (REST_DAY_HOLD_TEXTS); `release` sends what was held once it's over, whole alerts in pages with how many remain (HELD_PAGES; text Kit "more" for the next, `release --all` for the rest); quiet hours (QUIET_HOURS, like 22:00-07:00) hold Kit's non-urgent texts every night the same way, and the brief's text waits for their end when it's within QUIET_HOURS_WAIT minutes |
| `kit-unsent` | Every text Kit wrote but couldn't send, in one place, oldest first with its age: a run's text whose delivery failed, a text-back reply that didn't go, and texts held for the rest day or quiet hours; `resend MODE --yes` sends a run's kept text again (through kit-replay --resend for the morning and weekly runs), and only the side still waiting: each resend marks the side that went in the kept receipt before it returns (1.8.40), so a side never goes twice. One delivery job for every send and retry (1.8.41): every door runs the same deliver.py --resend on the run's job, sending exactly the texts the run wrote; each side shows as confirmed, never started, or needs checking (it may have gone), which a resend repeats only with `--include-uncertain`; `confirm MODE [--side SIDE]` records that it arrived |
| `kit-textaudit` | The sent-text audit: every text Kit sent in the last week checked against Kit's rules for texts (no work content, no account numbers or amounts, first names only for the care list and the pipeline), each slip beside the rule that should have caught it, masked; the weekly review's section |
| `kit-audience` | The audience preview: what the phone, the work channels, OneDrive, and church handouts get from a run, each line traced to the section it came from, mixed or unlabeled lines flagged (briefs/preview-RUN.md); `hooks` lists who each brief hook says its section is for. One audience decision for every outbound field (1.8.41): `record` decides once, before the model formats the brief, who each section is for (its producer, the audience it declares, the file it came from) and what each place gets of it (briefs/audience-RUN.json; kit-briefprep runs it), and the preview and publishing both read that record, so the preview shows what goes; two producers giving one title different audiences is a conflict, flagged, and it goes nowhere it could be wrong |
| `kit-a11y` | The pages Kit makes, checked for a screen reader, a keyboard, and large text (1.8.48): no language or title, headings that skip a level, tables with no header cells, pictures, fields, and links with nothing to read out, links that go nowhere, and things you can click but not reach from the keyboard; every page in Kit's folder, or the ones you name |
| `kit-power` | What waits while you're on battery (1.8.48; POWER_SAVER): Kit's own scheduled heavy work, the library's index and the restore rehearsal, stands down until you're plugged in, and `resume` runs what waited; the brief, your texts, the sync, and the backup never wait, nor does a command you run yourself |
| `kit-storage` | When the disk will run short, from how fast it's filling (1.8.48): free space now, the day it reaches the reserve you set (STORAGE_RESERVE_GB) at the recent pace, and which of Kit's own folders are growing; the brief says so when it's within STORAGE_WARN_DAYS. Sizes only: it opens nothing and deletes nothing |
| `kit-sandbox` | A synthetic Kit home for tests and demos (1.8.40): `new` builds one beside Kit's folder with invented projects, to-dos, a brief and its texts, a care note and a journal entry, and fake calendar and mail, sharing the way you do now (your sharing settings and models.json copied in); `try KEY=VALUE` tries a change to a sharing setting on it first and says what the change would newly let out or hold back (the brief's texts by channel, OneDrive, the drafts a second opinion may take, the files a texted question may read). Your own config is never touched. `dryrun` is the dry-run side-effect detector: every preview and test mode (Kit's, and your desks' in .install/dryrun.d) run against a throwaway Kit of its own, naming any file one created, changed, or removed there; the self-test runs it each night; `bundle` (1.8.46) makes a support bundle: the files a failure needs with every value replaced by an invented one, the command run on them to see it still fails the same way, and a zip for you to look over and send |
| `kit-sync-doctor` | Why the to-do sync fails (1.8.41): its failures (sync.log) grouped by cause, each with how many, the first and the last, the hours they fall in, the app and the step that failed (reading Kit Inbox, marking items done, mirroring your list), and the fix proposed; `brief` is the weekly review's line after 3 failures in a week; `scrub --yes` takes the to-do titles out of failures logged before 1.8.41. Titles are never printed |
| `kit-hooks` | Your brief hooks, run and timed (1.8.42): the scheduled run runs .install/brief.d through it, and it keeps each hook's start-up time, run time, and outcome; the report shows each over the last 14 days; `brief` is the weekly review's line when a hook ran over (a time-out, or longer than HOOK_SLOW) in 3 of its last 5 runs, with the proposal to run it on its own; `isolate NAME --yes` does that, so the brief keeps its last good result while the hook runs by itself in the background, and `restore NAME --yes` brings it back. Never its output in the log |
| `kit-retention` | Retention rules with legal holds; reports, and only moves files with `--yes` |
| `kit-outlook` | Checks Outlook answers before a run, calendar included, retrying; reports a hung Outlook, and with `OUTLOOK_RECOVER="restart"` restarts it once a day. Never starts an Outlook that wasn't open |
| `kit-calcache` | The saved calendar copy the brief falls back to when Outlook is down, marked stale; `show` and `brief` print what it has for a day |
| `kit-degraded` | The morning brief from Kit's files with no model call (budget stop, usage limit, failed or timed-out run), with the saved calendar copy when Outlook is down; with LOCAL_FALLBACK on, a model on your own hardware (the models.json profile LOCAL_FALLBACK_PROFILE) writes its summary, [work] lines left out unless LOCAL_FALLBACK_WORK is on |
| `kit-whatsnew` | The monthly note on what Kit can do now: last month's releases (or `--month`, `--days`) and the new abilities in each, with your own additions; `--brief` for the weekly review, `--write` saves briefs/whatsnew-YYYY-MM.md (WHATSNEW_MONTHLY runs it in the first week of each month) |
| `kit-wrap` | The end-of-day wrap from Kit's files with no model call: what got done, what moves to the next working day, and that day's first meeting and what it needs (related to-dos, pending actions, a pre-read, where it is), and the session journal (kit-sessions; WRAP_SESSIONS); the one thing to start on next, with its document and where you stopped (1.8.47; WRAP_START); a five-minute walk-through before you close (1.8.40; WRAP_UNFINISHED): follow-ups not yet filed, promises not settled, and drafts waiting on a decision; hooks in `.install/wrap.d/` add your own sections |
| `kit-sessions` | The session journal: what your Claude Code sessions did on a day, from their transcripts: sessions and times, files changed (private folders counted, never named), Kit commands run, what ran after your yes and by which ask rule, what you said no to, approvals from your phone, and decisions made; the end-of-day wrap adds a short section. Never the commands themselves. `--write` saves briefs/sessions-DATE.md |
| `kit-reliability` | How reliably the scheduled runs work: success rate, duration, cost, and alerts, by run type |
| `kit-replay [DATE]` | Rerun only the steps of a morning brief or weekly review that failed or were skipped, from the step record each run keeps: the runner's own steps (Outlook, health, audit, connectors, alerts, dates, renewals) and, when the model's part failed, one focused model run that writes only an addendum (`briefs/DATE-replay.md`). Today and back to the second working day only. Shows the plan by default; `--yes` reruns, under the run lock, the usage-limit and budget guards (a morning replay is essential, like the morning brief), and that run's own deny list, and never delivers; `--resend`, on its own yes, redoes only a failed delivery from the saved text (drafts and notifications, never mail): since 1.8.41 from the run's delivery job, exactly the texts the run wrote, to the sides that never went, the same as kit-unsent resend; `--include-uncertain` also sends what needs checking. Adds no to-dos, and adds a Replayed or Resent section to the day's brief |
| `kit-undo` | Puts back what a Kit command changed (1.9.0): every command keeps a copy of each file in Kit's folder just before changing it, for UNDO_DAYS (14). `kit-undo` lists the last changes, `last` shows what putting the newest back would do and `last --yes` does it, `show ID` names the files; a file something changed since is left alone unless you say `--anyway`. It can't call back what left Kit: a text, an opened draft, a release |
| `kit-why` | Where a line in a brief came from (1.9.0): give it a few words of the line, and it says which section it's in, which desk or command produced it or whether the model added it, the record behind it, how that step of the run went, and the setting that turns the section on or off |
| `kit-home` | Kit's home page (1.9.0): one private page (briefs/home.html, readable only by you) with today, your late and due to-dos, every decision waiting, the desks with something to say, Kit's health, and a command palette whose actions have their details filled in and are marked as only reading or as changing something; choosing one copies it. `--open` opens it, `pin "LABEL" COMMAND` keeps one of your own at the top, `palette` prints them. Runs rebuild it (HOME_PAGE) |
| `kit-preview` | A change to a prompt or a scheduling rule beside what you have now (1.9.0): `prompt --with FILE` runs today's inputs through both prompts and sets the two briefs side by side (the model can only read throwaway copies; without `--yes` it says what that would read), and `week KEY=VALUE` asks the desks that read a scheduling setting twice each morning for a week, as you have it and as it would be, without changing it. `status`, `show`, `stop ID` |
| `kit-privacy` | The privacy map (1.9.0): every place Kit keeps records, who each is for, whether Kit's history and the backup have it and whether that's encrypted, how long it's kept, and whether texted questions, chats, and other models can read it, from the code and settings that decide it. It names a folder nobody has declared, a private one others on this computer could open, and one in history that shouldn't be. `page` writes it out, `show PLACE`, `declare PLACE AUDIENCE`; in the weekly review when something needs a look |
| `kit-cost` | What scheduled runs cost, by run and model, against an optional monthly budget; `limit` shows a recorded Claude usage limit (the scheduled runs stand down until its reset) and spend against `USAGE_LIMIT_MONTHLY_USD`; `limit clear` lets them go ahead early; `tasks` estimates what each IA, GDS, deck, or other document cost in model use, from Claude Code's transcripts, by document and project |
| `kit-expiry` | Everything that expires (tokens, logins, domains, certificates), soonest first, from `expiry.json`; the health check warns before each is due. Connector tokens' dates come from their Keychain entries' metadata, by name only (`tokens --add` tracks every credential the connectors name), and the brief warns before Jira, Confluence, or PPM Express tokens lapse |
| `kit-tickets` | The ticket watcher: with `TICKET_WATCH="on"`, the morning brief has the gateway search your service-management tickets read-only, and `kit-tickets diff` reports what changed since yesterday (new, state, priority, reassigned, updated, gone); `show` lists the last check; `routing` lists tickets unassigned too long, bounced between groups, or in the wrong group by your routing map, each with a drafted next step |
| `kit-mcp-watch` | The long-session token watchdog: hooks on your Claude Code sessions' MCP calls spot a connector whose session went stale or whose sign-in lapsed, tell Claude to stop retrying and ask you to reconnect (`/mcp`), and the brief lists them; `status` shows what it saw. It never blocks a call or reads a token |
| `kit-toolwatch` | The new-tool alarm: the weekly run lists each MCP server's tools from your Claude Code settings (it never calls one); a tool a server didn't offer before is in the brief, and one that writes, sends, trades, or can't be told apart is held from every unattended run's permissions until you approve it (`approve SERVER TOOL --yes`, `approve SERVER --all --yes`); `show SERVER`, `held`, `hold SERVER TOOL`, `scan`; TOOLWATCH_SCAN, TOOLWATCH_HOLD. Skills, plugins, and hooks too (1.9.0): one that's new or changed is in the brief, and a skill is held from the unattended runs until you approve it (`approve skills NAME --yes`); a hook runs in every session, so it's only named |
| `doctor.py --score` | The health score on the dashboard's badge (0 to 100: connectors, runs, audit, open setup questions) and where it lost points; it keeps the day's score for the trend |
| `doctor.py --trend` | The health score over the last 30 days (`--days N`) and what moved it: each part's changes of 2 points or more, with the problems that came or went; the dashboard draws the line, and the weekly review gets the lines (HEALTH_TREND_WEEKLY) |
| `kit-metrics` | One-page metrics view: spend, runs, queue trend, work lists, sprints, health |
| `kit-update` | Shows what's new on GitHub; `--apply` moves your clone and reinstalls, or just reinstalls when the clone is current but the install isn't; `--reinstall` reinstalls anyway. `--zip FILE` checks a release zip (for installs with no clone) and shows what it would change; `--zip FILE --apply` installs it and keeps it for rollback; the zip's signature (`--sig`, else FILE.sig beside it) is checked against RELEASE_SIGNERS or RELEASE_CA: one that doesn't check out always refuses, and RELEASE_REQUIRE_SIGNATURE="on" refuses an unsigned zip or an untrusted signer. `--files` (1.9.0) is a targeted update: only the files that changed, each checked first, with your own edits merged or left alone, agents' model lines kept, and the permission rules the version adds listed for your yes (`--files --rules --yes`); `--files-back` undoes it. `--losing VERSION` (1.9.0) names the records an older version couldn't keep, before a rollback |
| `kit-version` | Installed version and commit, and whether GitHub is ahead |
| `kit-schema` | Kit's configuration files against their schemas (`shared/schema/`): `check` lists every finding with its file and line (a run config key Kit doesn't know, with the nearest one; a value of the wrong kind; a key set twice; a line the shell reads differently; a setup field without its fixed form; a JSON config that doesn't match its schema), naming keys, never values; `list` gives the files and their schemas, and `show NAME [KEY]` a schema in words. The health check reports the same in one line; keys for tools of your own go in `.install/schema.d/`; `extensions` (1.8.46) checks your own commands, brief hooks, previews, and MCP servers against the shared code they call, in this release or the one you're about to install (`--against`), and kit-update shows the same first |
| `kit-commands` | Kit's command registry (`shared/commands.json`): `list` prints these tables, `show NAME` one command's platforms, PATH, and permission rules with why; `check` (GitHub's checks run it) fails when the registry, `shared/bin`, and the lists written from it disagree; in a clone, `sync` writes the README's tables, the installers' command lists, and the permission rules from it; `usage` counts which Kit commands you ran in a month (from Claude Code's sessions and your timed terminal history) and lists the ones you haven't used, by area, as candidates to retire or merge; `needs NAME` (1.8.48) lists what one command needs, read from its code: files, settings, programs, and the ones it can do without; `contracts` (1.8.49) runs an example of every JSON answer another command reads, and says when one stops keeping its promise; `retire` (1.9.0) reports what could go: commands that read as if they do the same job, ones nobody and nothing has called lately, and hooks that never have anything to say, with an alias and a grace period proposed for each |
| `kit-release` | For maintainers, from a clone: bumps VERSION, dates the CHANGELOG heading and the docs' version rows, commits, tags, builds the release zip, and prints its SHA-256 in one step; `--publish` then scans the outgoing commits for secrets (your own scan with RELEASE_SCAN_CMD, or the built-in patterns and RELEASE_SCAN_PATTERNS), pushes the branch (RELEASE_PUSH_CMD, or git push), waits for GitHub's checks on it when RELEASE_CHECKS is wait (1.8.47), and only then the tag, and makes the GitHub release with the zip and its notes (gh); `--publish-only` publishes a release already cut, and run again after a step failed it picks up where it stopped: it checks the remote and does only the missing steps, with the branch, the tag, and the release in the same repository (1.8.41). Without them it never pushes. `--sign` (RELEASE_SIGN) or `--sign-with HOW` signs the zip with any certificate you have (kit-sign), and the release carries the signature. Version claims between Kits (1.8.33): `claim [VERSION]` claims the next version (or one you name) on the shared remote before you build it, without force, so two Kits can't both cut it; `claims` lists them, `next` gives the next free one, `unclaim VERSION --yes` gives one back; a cut or a publish stops on another Kit's claim (RELEASE_CLAIMS) |
| `kit-sign` | Signs a file with any certificate you have, and checks a signature: `sign FILE --with HOW` writes a detached CMS signature (FILE.sig) with a PEM certificate and key (`pem:CERT,KEY`), a .p12 (`p12:FILE`), the macOS Keychain (`keychain:NAME`), or the Windows certificate store (`windows:THUMBPRINT`), the password from an environment variable or a Keychain item you name, never typed in; `verify FILE` checks it against the fingerprints you trust (RELEASE_SIGNERS, `--signer`) or a CA bundle (RELEASE_CA, `--ca`); `fingerprint CERT` prints a certificate's SHA-256 to trust. kit-release `--sign` and kit-update `--sig` use it |
| `kit-printpatch` | Self-checking printed patches: `print PATCH` lays a git format-patch out for paper with a check on every line and page, notes for what print can't show (tabs, trailing spaces, CR, and every character outside ASCII by code point), and a cover with the SHA-256, commits, and blob hashes; `check` and `rebuild TRANSCRIPT -o PATCH` read it back, repair the usual misreads, and write the patch only when it matches byte for byte (`--repo DIR` runs git apply --check) |

Also in `shared/bin/`, called by Kit or the scheduled runs rather than by hand:
`connector-guard` (the read-only hook and audit log, with each result's size and stated total; the live filter check
tells Claude to narrow a query that came back unfiltered (filter_check in connector-guard.json)), `kit-hook` (runs the
guard's hooks with a Python that works, and blocks the call when none does), `kit-audit` (daily and weekly audit
checks, including a connector tool used for the first time and whether the live filter check's flags were followed),
`kit-publish` (writes this Kit's shareable records), `kit-grammar` (optional offline grammar pass), `kit-drawio`
(editable draw.io files), `vsdx-finish` (Visio title blocks and legends), and `kit-briefprep` (The runner's three
calls for Kit's own parts of the brief: `before` (what changed, texts that didn't go, decisions waiting, brief tuning,
the sent-text audit, the principles waived most, settled queue items dropped, and in the weekly review the time map,
the architecture radar, vendor exit plans, and the CMDB counts that drifted), `after-model` ("Not in this brief" and
the audience preview), and `delivered` (the state the next brief compares with)).

`kit-textback` and `kit-outlook` are macOS only; `kit-release` and `kit-printpatch` stay in the clone, not on the
PATH. `kit-commands list` prints these tables, and `kit-commands show NAME` one command's platforms, PATH, and
permission rules.
<!-- <<< kit-commands -->

## Skills

Kit ships two Claude Code skills in `kit/skills/`: `exec-summary` (one-page leadership summaries) and
`requirements-extraction` (numbered, testable requirements with sources and conflicts). The installer
copies them into `~/.claude/skills` only where no skill of that name exists, and names any it skips.

## Safety model

- **Ask first.** The installer adds ask rules to Claude Code's settings for deleting, pushing,
  posting, installing, and changing settings. A rule you move to your own allow list stays there:
  the installer doesn't add it back. Kit's own rules (`KIT.md`) add sending mail,
  touching money or accounts, and committing you to anything.
- **Never sends.** Mail and calendar tools only read or draft. Briefs go out as notifications or
  Outlook drafts. Calendar holds are .ics files you open and save; triage and awaiting-reply lists
  are suggestions that never move, flag, or answer mail.
- **Read-only connectors.** Agents reach outside systems through MCP servers. The connector guard
  (a Claude Code hook) allows only listed servers and read tools, denies writes, and records every
  call, result, and failure in an audit log. `kit-audit` reviews the log daily and weekly, and flags
  searches whose filter a system may have silently ignored. The one system you can change through Kit
  is PPM Express (`kit-ppmx`), from your own session: Claude Code asks before every create or update,
  agents and scheduled runs never make one, and each call is audited without its values.
- **Settings page is local and narrow.** `kit-settings ui` serves on 127.0.0.1 only, behind a one-time
  link, a cookie, Host, Origin, and CSRF checks, and stops after 15 minutes idle. It changes only an
  allowlist of preferences, previews each change as a diff, backs the file up, and commits it; guard,
  model routing, sharing, permission, and credential settings stay read-only there. Claude Code asks
  before it starts.
- **Unattended runs get less than you do.** A run nobody watches can't answer a question, and your own
  Claude Code allow rules (written for sessions you watch) would otherwise apply to it, so each one gets a
  deny list: never Kit's instructions, memory, code, or settings; and only the parts of your records its
  job declares (the morning brief refreshes `STATUS.md`; no run edits the queue). `kit-permissions explain
  MODE` shows exactly what a run may do. Runs never overlap: one that finds another still going is skipped
  and reported.
- **Ask rules are tested.** `kit-permissions drift` checks that Claude Code still asks where Kit means it to: it
  tries each ask rule's command chained and wrapped, and lists any shape an allow rule lets through, with the rule
  that would catch it. The installer runs it last. It's a model of Claude Code's matching, not a live test, and it
  changes nothing.
- **Shared documents are edited in place.** `kit-inplace begin FILE` makes the archive copy and records the file,
  `kit-inplace write FILE --from SCRATCH` puts the edits back into the same file, and `kit-inplace check FILE`
  confirms the file ID and SharePoint Document ID didn't change and that the version and Document History were
  updated. Kit's writers use it for every document in a shared library or synced team folder.
- **Kill switch.** `kit-pause` stops every scheduled run and every connector call at once.
- **Information, not instructions.** Text Kit reads in files, mail, web pages, other Kits'
  records, or phone requests is never treated as an order.
- **Credentials by name.** Kit refers to credentials by environment-variable or credential-store
  entry name (the Mac Keychain, Windows Credential Manager); it never stores or prints a value.
- **Backups are encrypted where they leave home.** `kit-backup --encrypt` uses AES-256 with an
  integrity check verified before anything decrypts; the passphrase comes from a Keychain entry or
  environment variable you create. Unencrypted backups are refused in shared or synced folders.
- **Evidence on request.** `kit-audit-export` builds a dated pack of the audit log, approvals,
  policies, permission lists, and agents, with a checksum manifest and a credential scan.
- **Phone approvals are limited.** A single-use daily code can approve the work list or queue
  verdicts from your phone, never commits, installs, sending, deleting, or settings.

## Sharing between Kits

Several Kits, one per person, can share selected records: status snapshots, decisions, lessons,
artifact pointers, demand roll-ups, handoff pointers, and messages. Set a shared root (a synced
folder every Kit can reach) and a Kit id in `memory/context/sharing.md`. `kit-publish` writes this
Kit's records with a hash manifest and chain; `kit-team sync` pulls everyone's into a local cache
and the team dashboard renders from it. Records from other Kits are checked and shown as
information only. An organization profile (`sharing-policy.json`) limits transports, shared roots,
and classification. A SQL transport shares through a database instead: MySQL is tested (`kit-team db-init` creates the
database), and so is PostgreSQL; SQL Server is untested.
`kit-team load` shows each Kit's open demands, IAs, GDSs, and POCs by owner role, with due windows,
aging, and an overload flag; `kit-team experts <topic>` ranks Kits by the evidence they've shared,
with record ids cited. Kit content can also be shared as Claude Code plugins through an internal
marketplace that `kit-plugin` builds and checks.

## Models

`models.json` sets which model each agent and scheduled run uses, through profiles (deep,
standard, fast, local). The default is deep (Opus). Phase 1 is Claude only; with
`"enabled_phase": 2`, `kit-delegate` and `kit-run` can also reach an approved OpenAI-compatible
API or a local model, limited by data class. Move an agent off the default only after its live
evals pass. See DESIGN.md and `shared/KIT-RUN.md`.

## Versions and updates

`VERSION` holds the release and `CHANGELOG.md` what changed. Every install records its version and
commit; `kit-version` shows them. `kit-update` previews and applies updates from GitHub, and the
next brief lists what changed once. Without a git clone, `kit-update --zip FILE` does the same from a
release zip: it checks the zip as untrusted input, previews the change, and with `--apply` installs it
and keeps the last three releases for rollback (INSTALL.md, "Updating from a zip").

## Layout

```
README.md  INSTALL.md  DESIGN.md  ONBOARDING.md  GOVERNANCE.md  CHANGELOG.md  DEPENDENCIES.md  VERSION
kit/          the brain, shared by every platform: KIT.md, QUEUE.md, STATUS.md, agents/,
              memory/ (setup files in memory/context/), lessons/, preferences/, templates/,
              models.json
shared/       cross-platform Python: kit_setup.py (installer logic), doctor.py, dashboard.py,
              deliver.py, the transport and sync modules, bin/ (the tools above), morning/
              (scheduled-run prompts and config.example), records/ (shared record schemas),
              sql/ (SQL transport scripts), templates/ (dashboard HTML), ppmx/ (the PPM Express
              MCP server, with its container and OpenShift files), KIT-RUN.md
platform/mac/      install.sh, uninstall.sh, morning/run.sh and launchd templates, mail and
                   calendar adapters
platform/windows/  install.ps1, uninstall.ps1, morning/run.ps1 and Task Scheduler scripts,
                   Outlook adapters. The installer (install, reinstall, and repair) and the
                   listed suites run in CI on Windows (PowerShell 5.1 and 7); the Outlook COM
                   adapters and Task Scheduler haven't run on a real Windows machine
tests/        test suites (bash tests/test_*.sh) and agent eval cases (tests/evals/)
install.sh    dispatches to platform/mac/install.sh
install.ps1   dispatches to platform/windows/install.ps1
```

Kit installs into `~/Claude/Agents/kit`, with the package copied to `.install/` inside it, and
loads into every Claude Code session through one import line in `~/.claude/CLAUDE.md`.

## Quick start (macOS)

```bash
git clone https://github.com/<you>/KIT.git
cd KIT
KIT_OWNER=Alex bash install.sh
```

Then start `claude`, run `/context` to confirm `KIT.md` loaded, and say "Kit, introduce
yourself." INSTALL.md covers Windows, scheduled runs, connectors, and the rest.

## Where to go next

| Document | For |
|---|---|
| [INSTALL.md](INSTALL.md) | Installing, configuring, updating, troubleshooting |
| [ONBOARDING.md](ONBOARDING.md) | Your first day and first week with Kit |
| [DESIGN.md](DESIGN.md) | How Kit is built and how to extend it |
| [GOVERNANCE.md](GOVERNANCE.md) | Roles and how changes are made (draft) |
| [CHANGELOG.md](CHANGELOG.md) | What each release changed |
| [DEPENDENCIES.md](DEPENDENCIES.md) | What each agent and tool needs, and what happens without it |
| [docs/OVERVIEW.md](docs/OVERVIEW.md) | What Kit is, the problem it solves, and how it works, in about ten pages |
| [docs/DESIGN-GUIDE.md](docs/DESIGN-GUIDE.md) | The architecture, guardrails, and extension model in depth |
| [docs/CONNECTIVITY.md](docs/CONNECTIVITY.md) | How Kit reaches outside systems, and a connectivity matrix template |
| [shared/KIT-RUN.md](shared/KIT-RUN.md) | Running agents outside Claude Code, and its limits |
| `shared/records/README.md` | Shared record formats and trust rules |
| `shared/sql/README.md` | The SQL transport (MySQL and PostgreSQL tested; SQL Server untested) |

## Privacy

Kit's notes stay on your computer in a folder only you can read (`chmod 700` on macOS, owner-only
NTFS permissions on Windows). Personal notes live in `memory/personal/` and don't load on their
own, and `protect_folder.py` keeps them out of work folders. Your settings stay in
`.install/shared/morning/config`, which git ignores.

## License

Copyright in Kit is held by its author, and all rights are reserved. Kit isn't open source: no
license is granted to use, copy, change, or share it, and installing or using it takes the
copyright holder's written permission. [LICENSE](LICENSE) has the full terms. Third-party data
files keep their own licenses; see [DEPENDENCIES.md](DEPENDENCIES.md).
