# Changelog

What changed in each Kit release. The installed version is in
`~/Claude/Agents/kit/.install/VERSION.json` (`kit-version` prints it). After an update, the next
morning brief summarizes the new entries once. Format: [Keep a Changelog](https://keepachangelog.com),
versions follow [semantic versioning](https://semver.org).

## [1.10.2] - 2027-01-02

New commands for the house, the car, meetings, suppliers, and trading reviews, tables that fit the screen, and the largest round of repairs so far: two reviews by
other models read all of Kit's code, each finding was checked before anything changed, and the ones that were real are fixed.

**To know before you update.** Several commands that ended quietly when they couldn't read a calendar, a list, or a file now say so and exit 1 (`kit-meetprep`,
`kit-release check`, `kit-audit privileges --out`, `kit-teammap duties drop`, and others under Changed). A script that goes by the exit status may need a look.

### Added
- **Dates in Excel and CSV schedules.** `kit-timeline` reads the dates in an Excel workbook or a CSV file, each row's start against its end and its stated length. Dates written in figures go by what the file itself shows (a 22nd can't be a month); when nothing tells day from month, they're said and not guessed.
- **A lesson its Kit changed.** `kit-peer-lessons accept` on a lesson you took before shows yours beside the new one, and `--yes` replaces it. The old one is kept. One you've edited, or one taken before Kit kept track, also needs `--over-mine`; `--name` keeps both.
- **Who has heard.** `kit-threads heard N "WHO"` (or `all`) says an outcome reached someone. A draft isn't counted as told any more.
- **Tables that fit the screen.** At a terminal, a table too wide for it is laid out again: the widest columns fold between words, and on a very narrow screen each row becomes one field a line. Every command's own help folds the same way. No word or figure is cut, and what goes to a file, a pipe, a text, or the brief is as it was.
- `briefs/audit-status.json` has a `checks` list: each of `kit-audit`'s 19 checks, and whether it passed, failed (it found something to look at), or wasn't run, with why. Nothing printed changes for it, `--json` included.
- **A poll's last votes.** `kit-meetload poll FILE` gives what each choice has and the fewest replies still to come that could change the winner. A tie shows as a tie, "if need be" is counted apart, and who hasn't answered is named only where the file or `--invited` names them. It doesn't count anyone changing their mind.
- **Moved meetings left behind.** `kit-meetload strays` finds a date of a repeating meeting that was moved by itself and stayed there when the series got a new invitation. An `.ics` export says most. What the series was before is known only from `--before` with an older export, or the copies Kit keeps, and when neither shows it, it says so.
- **A room change, everywhere.** `kit-meetload oldroom "MEETING"` lists where the old room is still written: the calendar's places and notes, your to-dos, briefs, drafts, coming meeting papers, and the files you name with `--in`. It goes by the room's own words, and ends with what wasn't looked at.
- **Named choices to reply to.** `kit-awaiting choices ask` turns loose options into lettered ones in a message for you to send, and `choices tally` counts the replies. No reply is never a yes, and a reply with a condition, a question, or two letters in it is shown as unclear. Kept in `threads/choices.json`. Kit sends nothing.
- **One invoice, several deliveries.** `kit-household deliveries INVOICE DELIVERY...` names each line still waiting for goods, a part of one too, even when the totals agree. It goes by what the notes say came, and a line it can't match for certain is named.
- **Support hours you're owed.** `kit-vendors support` sets the hours a contract includes in each period beside the supplier's dated service reports. A report with no clear date or total, or that can't be read, is named and not counted. It can't tell covered work from work billed apart.
- **Paint, room by room.** `kit-household paint` shows each wall's finish, sheen, formula and batch, where it was touched up, and which of your cans match, may match, or don't. The same paint from another batch is said, and so is the same code in another sheen. It goes by what's written on each, not by the color on the wall.
- **A damaged parcel, in order.** `kit-household damaged` keeps a parcel's notices, photos and letters by their days, and prints them as one sheet. One with no day goes last and says so. The same photo twice, or on two parcels, is pointed out.
- **A storage map by season.** `kit-household bin` and `bins` keep what's in each bin, its shelf, and the months it's wanted: what to bring down this month and next, and what can go back up. A bin with no month is named and never guessed at.
- **The same photo, later.** `kit-household repair N photo "WHAT" --angle "FROM WHERE" --on DAY --file FILE` sets a later photo of a repair beside the earlier one of the same thing from the same angle. The pairs go by the words you give. Kit says nothing of what a photo shows.
- **Outages over the calendar.** `kit-household outage` keeps an announced water, power or internet outage, and `outages` lists what's on the calendar in those hours. What you marked as needing it "needs" it; the rest only "may". It never says an appointment is off.
- **The car, in the right place.** `kit-meetload car --drives "WORDS IN THE TITLE=WHO"` says when a shared car ends a trip where the next driver isn't. Who drives, and where the next driver is (`--at "WHO=PLACE"`), are asked for and not kept. It takes it there's one car.
- **The lab's night shift.** `kit-homelab night` queues slow jobs, reading scanned files and transcribing, and lists what would run in your quiet hours and what wouldn't fit, by your own guesses of the minutes. Nothing starts unless `LAB_NIGHT` is on and you run `kit-homelab night run` in those hours (`LAB_NIGHT_HOURS`, 22:00-06:00), off battery. Nothing schedules it, and it takes no command line of your own.
- **A partial reimbursement, reconciled.** `kit-lent claims` keeps what you claimed line by line, what has come, and what's still owed, when one payment covers several claims or part of one. `claims paid AMOUNT --to 1.1=300 --to 2` places a payment; what you don't place is said, and never placed for you. A line they refuse stays on the claim with the reason. Kept in `money/`, which texts and chats can't read.
- **A timesheet cross-check.** `kit-timeoff timesheet FILE` sets the hours you recorded beside the time off you say was approved (`--off`), the leave on your calendar, and each other: overlaps, entries twice, hours on a day off. It changes nothing; each correction is yours. Leave on a calendar is marked as not known to be approved.
- **Cancelled orders, kept.** `kit-tradeinsights steps from FILE` reads the broker's orders you saved and shows the cancelled, replaced, rejected, and expired ones beside the fill they came before; `--write` keeps them in `journal/orders.json`, apart from the journals. Where the record doesn't link two orders, it says it went by the contract and the clock. What came first, not why. Kit places, changes, and cancels no orders.
- **A report in the units of its time.** `kit-glossary measure` keeps each measure's definition and the day it changed, in the project's `measures.md`. `measure check PROJECT DOC` marks a sentence, or a table's row or column, that compares across the change, with both definitions and a note to put beside it. Nothing is converted, and a fiscal year is said to be one Kit can't date.

### Changed
- `kit-meetprep` ends with 1 when the calendar couldn't be read, for a pack, `--reviews`, `--board`, and `--quorum`. It used to end with 0 and no meetings.
- Both runners stop the health check and the audit after 300 seconds each. There's no setting for it.
- Your name comes from one place, `OWNER_NAME` in Kit's settings. A new install on the Mac or Windows writes it there and no longer says Alex. A name you set is never changed; an unchanged "Alex" is asked about.
- A table in a PDF is kept as rows when Kit is certain of its columns. When it isn't, `kit-timeline` says which page to check by eye. PDFs with no table read as they did.
- `kit-ppmx pulse --scope mine` keeps its own snapshots, so the full pulse is compared with the last full one. Each create makes one more read first, so an older item of the same name isn't offered as the new one.
- `kit-commands list` fits a screen as narrow as 40 characters.
- `kit-release check` ends with 1 when nothing it was asked to try could be tried here (`--only ways` in a copy with no `ways.py`, say). It said "passes; not tried here" and ended with 0.
- `kit-audit privileges --out FILE` ends with 1 when the file couldn't be written. The report is still printed.
- `kitcal events --details` also gives each event's notes, its series, and the date a changed one stands for. Without it, the answer is as it was. On a Mac, the calendar app has to be rebuilt (`platform/mac/calendar/build.sh`) before it gives them, and macOS may ask again whether it can use the calendar; until then `strays` and `oldroom` say what they couldn't see.
- Scheduled runs can't use `kit-awaiting choices`.
- `kit-household finish` takes `--sheen`, `--formula` and `--batch`.
- `kit-homelab night run` is on the list of commands Claude Code asks about.
- `kit-cost tasks` counts a document once for each session, however many versions of it the session wrote. Figures it printed before for such sessions change: fewer of Kit's runs, and a smaller share of the cost for that document.
- `kit-meetload`'s time map counts only time inside your working hours in a project's share of them. The hours themselves are as they were.
- `kit-holes`, and `kit-diagtext` on a project, read a document's highest version, not the file saved last: a copy or a restore gives an old draft today's time.
- `kit-preview prompt` runs without your own Claude Code allow rules, and with the same folders closed as `kit-preread`.
- A new pattern card says which file it was drawn from, and `kit-patterns check` goes by that file, not by a copy of it elsewhere.
- `kit-exceptions exit --unmet` keeps the old evidence in the checklist, marked as earlier evidence.
- `kit-quality` remembers what it proposed, in `briefs/quality-proposed.json`. A lesson or template change you turned down by deleting it isn't proposed again; take its key out of that file to have it back. A damaged list stops the command and is kept.
- `kit-questions answer` with no `--by` credits the question's owner, and says so when someone else gave the answer before. With no owner it credits nobody.
- `kit-sections --run` and `kit-settings` refuse what they can't use: a run name that isn't one, and a value with a double quote or a line break.
- `kit-teammap duties drop` and `skills drop` say when nothing fits, and exit 1. They said "0 dropped".
- Old pages in the OneDrive publish folder: Kit clears only the older work pages. One with personal items, or one it has no record of, stays until you take it out.
- A promise about before and one about after (or here and there) are two questions. They were one, and the second answer replaced the first.
- `kit-tradeinsights rule`, `rule tracked` and `opens` refuse `--days` beside `--from` or `--month`: both say where to begin, and `--days` won without a word. `--to` with `--days` still counts back from that day.
- `kit-vendors claims add` and `claims set` refuse a `--due` or `--promised` that isn't a date. `set --due "end of Q3"` took the date on record away.
- `kit-update --files --rules` says when the rules couldn't be worked out, and exits 1. It said Claude Code already had every one.
- The to-do sync says when Outlook on the Mac wouldn't make, change or delete a to-do in its list, and that sync counts as failed. It said "in sync". What you ticked there is still checked off first, and the next sync tries again.
- `reg_watch.py --date` refuses a date that isn't one. It used today's.

### Fixed
- **Three that read wrong.** `kit-refarch conform` found "storage" inside "restoration", so a rule could read as partly met; a word is now found by its start. Support stated as 00:00 to 24:00 is all day, the same answer as 24x7. A PNG cut off inside its size tag no longer stops `kit-author figures`.
- A snapshot of Kit's settings leaves out everything under a credential's own key, in a list or a level down. A restore keeps the ones in place.
- `kit-revisit`: a product whose cycle is blank in the end-of-life list goes by its version. It read "None".
- GitHub's checks no longer fall back to installing a package without its checksum when the checksum is what failed.
- **A failure shown as nothing there.** A calendar, a to-do list, a schedule, an inbox, or a list of questions that couldn't be read looked like an empty one. Prep packs, reviews coming up, the end-of-day wrap, answers by text, a stakeholder's page, the dependency radar, the settings page, `kit-tasks`, and `kitmail` now say it couldn't be read, and why. `kitmail free` and `conflicts` stop when any calendar couldn't be read, since the answer would be wrong without it.
- **A research run that stopped at once.** `kit-research` looked for one of Kit's own parts before it knew where they were, so every run ended there. It begins now, and one that can't begin sends a notice saying so.
- **A mail search that stops short.** When a search of Apple Mail read only the newest 2,000 messages, it says how far back that goes. A list cut at its limit says so in every kind of search, and one that just fills it isn't called cut.
- **A notice that didn't go.** The log said a failure or skip notice was sent whether or not it was. It says when it couldn't be sent, keeps the notice with the time it's from, and the next run that gets its own text out sends it too. On Windows, a notice that went only to a file counts as not sent.
- **A health check that hangs.** One that hung, or an audit that did, held the morning brief for good. It's stopped, with what it started, the brief goes on, and the brief and the log say so.
- **An off-computer backup taken for the right one.** `kit-backup offsite` took any file of the same name and size for the copy. Each is read and matched once now, and copied again when it isn't this backup. A backup with an impossible date in its name no longer counts as the newest.
- **A self-test that hangs** keeps what it had printed.
- **The dashboard on a failed morning** says there's no brief yet today above the older ones, and that the morning run ended without one. A page that couldn't be rebuilt says so across its top, and the run's log does too.
- **A budget check that gives no answer.** Runs still go ahead, and it's said now: in the job's log and in a banner on the dashboard.
- Smaller: a text of blank lines isn't sent as the brief; a run with no model says why in its notice, not `rc=0`; a ticket watcher or regulatory watch whose setup check crashed is named in the brief; the usage limit that couldn't be checked is in the log; a schedule change says when launchd didn't let go of the old time, and two in one second each keep a copy; one damaged held draft no longer hides the others in the wrap; `kitmail read --id 5 7` no longer passes over the 7; an Outlook subject with a line break is one line; the Windows installer says when switched-off commands came back on.
- `kit-timeline` said every date held up when it had found none. It says nothing was checked, and exits 2.
- `kit-plugin check` scans every file of a marketplace, the ones beside the plugins too, and names any it can't scan. More kinds of script wait for a person's review.
- A sample packet says a short signed quotation even beside a longer one that's cleared.
- `kit-holds` lists each hold at its own time with its whole title, and a pair drafted twice is one pair. A refused pair leaves nothing in the list.
- `kit-threads` asks whose answer it is when two people wrote under one subject.
- A resend with a damaged receipt sends nothing and says so. It sent the side that had gone a second time.
- No unattended run starts when the record of held connector tools is gone and its copy is damaged.
- A damaged line among the texts held for the rest day is said and kept beside the file. It was dropped without a word.
- `kit-privacy places remove` says when an address isn't on your list. It said removed, and the real one stayed.
- `kit-interface compare`: a narrower answer no longer counts as a break, and a field that's sometimes a number and sometimes text is said as both.
- `kit-tables` and `kit-templatecheck scan` carry on past a missing file or folder and exit 2.
- `kit-tradeinsights` counts a trade after one that broke even as neither after a win nor after a loss.
- Smaller ones, in `kit-homelab`, `kit-library` (index, show, withdrawn, passage, marks), `kit-offline`, `kit-oncall`, `kit-pdfdiff`, `kit-release`, `kit-reportcard`, `kit-timeoff`, `kit-update`, `kit-logs one`, `kit-golive turnback`, `kit-undo`, `todo sprint`, the health check, the installers and the PPM Express connector.
- A design set against a reference that gives two retention figures (`kit-refarch check`) was called the same or different by which figure the reference gave first. Any figure one side gives and the other doesn't is a difference now.
- Three figures a hair apart (30, 30.5 and 31 days) were one answer or two by the order they were read in, when projects are compared. Order no longer decides.
- `kit-library asks add` and `remove` dropped what a later Kit had put in the same file. It stays now.
- `kit-feedback` stopped with a Python error when its list of people couldn't be read. It says which file and changes nothing.
- **Checks that read as passed and weren't made.** In `kit-release check`: git not able to say what isn't committed; a round that ran no test file; a server folder with no modules (now "not tried"); one of the other ways that gave no answer, which was left out of the list. A check that stops part way is FAILED with why, and the ones after it still run; it used to end the whole command.
- **A release that waited for the wrong thing.** When GitHub's list of runs gave no answer or was empty, a release waiting for its checks went on as if the workflow it needs had passed. It keeps waiting, then stops and says so.
- **One odd record hid the whole audit.** A single record with no tool's name, or a size that isn't a number, stopped `kit-audit`, so a write that went through or a log cut short wasn't reported. That one check is named as not finished now, and the rest say what they found.
- **An audit that had nothing to go by.** A damaged record of the last run was read as no last run, so a log made smaller or gone wasn't noticed; an agent file that couldn't be read was read as one with nothing in it. Both are warnings.
- **An audit that never ended.** "Direct callers:" in `connectors.md` with a blank line and ordinary text after it could keep `kit-audit` busy for good.
- **A missing audit log not noticed** when its folder had been written another way (a slash or a dot more) at the last run.
- **A cancelled order was read as a fill.** `kit-tradeinsights opens from` took a cancelled, replaced, or rejected row of a broker's CSV for a fill when it had a State or Status column. Those rows are passed over now.
- **The part of a cancelled order that filled was lost.** In the broker's JSON, an order cancelled after some of it filled was passed over whole. Its fills are read now.
- **A broker's CSV with dates like 12/21/2026.** With the date in one column and the time in another, `opens from` read no rows. It reads them now.
- `kit-acronyms` and `kit-glossary`: an acronym that stands first in an ordinary table's row is a use, and the next cell (an owner, a version) isn't its meaning.
- Files that couldn't be read were passed over in silence. `kit-comments harvest`, `kit-glossary build`, `kit-diaglint` and the brief's CMDB counts name them, `kit-glossary check` says how many it didn't reach, and `kit-cover` goes on to the other files and exits 2.
- `kit-precheck` lists a check that couldn't read the draft as not done, so the draft isn't ready. It said skipped.
- `kit-exceptions exit` and `propose-close` say when the register can't be read. They said there were no exceptions.
- The feedback part of the brief says when the calendar didn't answer. It left the day's 1:1s out.
- `kit-precedent`: an old draft with a version number no longer supersedes a later document without one.
- `kit-legibility` leaves out sizes in an SVG's comments, metadata and unused style rules, and works out em and % in draw.io labels.
- `kit-meals have onion` takes onions off the list too.
- `kit-bundle` doesn't count a copy that failed its check after the write as published, and exits 1.
- `kit-diagtext` names the damaged diagram, not the document.
- `kit-hooks`: a brief hook that is slow and failing is said to be failing.
- `kit-cooloff`: a held draft whose file gives no time stays held, and the list still works.
- `kit-facts --valid-days` under 1, `kit-golive tabletop --seed` that isn't a number, `kit-cost --month 2024-13`, `kit-principles tag` with nothing to tag, and `kit-privacy declare` on a place outside Kit's folder are refused in words.
- `kit-golive clock`: 23:50 after a step that ended at 00:10 is the night before.
- Smaller ones, in `kit-answers`, `kit-audit-export`, `kit-commitments`, `kit-coverage`, `kit-cover`, `kit-derive`, `kit-docsite`, `kit-expiry`, `kit-fitness`, `kit-inplace`, `kit-lane`, `kit-letter`, `kit-lifecycle`, `kit-mcp-watch`, `kit-metrics`, `kit-onepager` and `kit-outlook`.
- `kit-timeline`: your last day off on this Mac's calendar counts as leave, a phase with no length isn't judged by another phase's, and "first Tuesday; last Friday" gives both days.
- `kit-run` loads a plugin's skill only from the plugin named. A plugin whose name held the one asked for could answer. A fault inside one of its tools is logged as a failure, not a refusal.
- `kit-triage`: an address in its setup isn't cut at the first dot, so mail you're only copied on isn't offered for a reply.
- `kit-signoff packet` says when a sign-off has no SHA-256 to match, and when the reviewers' verdicts couldn't be read.
- `kit-meetprep unreviewed`: a review for another project that shares a word in its name doesn't count for this one.
- `kit-meetload routine` flags a holiday's day off as well as the holiday.
- `kit-author`: a long quotation beside a cited verse is listed for permission; last month's royalties name other currencies; a royalty that can't be read is said; shipping more copies than are on hand is said; two manuscripts of one name are two.
- `kit-author audiocheck`: a file with no audio in it fails, a clip under half a second isn't failed for its noise floor, and six channels aren't stereo.
- `kit-retention dispose`: when a move fails, what moved is in the log and the file that stopped it is named. The report is kept to go on from.
- `kit-touch resume NAME --done` asks which when two people share a first name.
- `kit-cooloff` names a held draft whose file can't be read.
- `kit-release next` says when the remote's tags couldn't be read.
- `kit-wsjf` ranks on 29 February.
- `vsdx-finish` puts the title block and legend in the page's corner, not at their own right edge. Tried on an invented page, not yet on a real stencil.
- `kit-a11y` checks each rule that takes the focus ring away, not the page as a whole.
- Smaller ones, in `kit-project left` (a line with "pending" in its other half), `kit-exceptions normal`, `kit-project`, `kit-recovery`, `kit-refarch`, `kit-rehearse`, `kit-review-loop`, `kit-revisit`, `kit-roadmap`, `kit-sizing`, `kit-storage`, `kit-sync-doctor`, `kit-tickets`, `kit-toolwatch`, `kit-touch talked`, `kit-trace`, `kit-tradeinsights`, `kit-tuning`, `kit-viewpoints`, `kit-whatsnew`, `kit-wins`, the command counts and the release's contract check.
- A document made from work material, held back from the phone copy, could still go to iCloud by `kit-library fetch --to-phone`, and its words could be read by text. Both are refused now. When the list of those documents can't be read, nothing goes.
- A second document of the same name sent to the phone no longer replaces the first. A delivery still being written isn't picked up half done.
- `kit-settings` hides everything under a credential's own key, in a list or a level down. The names of where a key is kept still show.
- The settings page says when Kit's page has stopped, keeps your review when a save got no answer, and says when only one of two times is filled in. Each JSON setting and each problem is given its own line.
- A setting you changed after turning a profile on isn't put down to the profile. An undo with a copy missing puts nothing back. A change the settings log couldn't keep is said.
- Two publishes at once to a shared database no longer break the chain of records, and a message sent again is there once.
- A new usage limit doesn't take an old one's reset time, and a reset on a day that doesn't exist (Feb 30) no longer stops the run.
- A log that grows fast and is trimmed every day is named. It never was.
- A budget check that failed is logged, and the job goes ahead.
- Documents from older Windows programs, and UTF-16 ones, read as written.
- A skill's big files are read in full for changes. One with more than 20 MB or 400 files shows as changed once.
- `kit-facts source` reads a big folder's newest 400 documents and says how many it left out. It read the first 400 by name.
- `kit-touch shouldcall` gives the right hour for texts from before the clocks changed.
- Travel holds escape commas, semicolons, and line breaks, so a place's name can't break the calendar file.
- A second opinion's table with no outer bars is read, and a billing refusal says why the fallback wasn't used.
- Smaller ones, in `kit-author`, `kit-backup`, `kit-expiry`, `kit-formats`, `kit-handoffs`, `kit-household`, `kit-interface`, `kit-lane`, `kit-offline`, `kit-pages`, `kit-permissions`, `kit-privacy follow`, `kit-sandbox`, signing, slides, Visio files, connectors that answer with a web page, and ledgers that are links.
- `kit-tradeinsights size`: a trade after one that broke even has its own line. It was counted as after a loss, and could set off "larger than you set".
- `kit-tradeinsights meetings`: a conference of several days is on the calendar for each of them, not its first day alone.
- `kit-touch unanswered`: a friend who also sent "the gate code is 4821" is still listed. A verification code or "Reply STOP" still leaves the sender out.
- `kit-vendors claims`: a month with no year counts from the day it was promised, and a calendar that can't be read is said, where it passed for no meetings.
- `kit-evals changed`: a new model that gave no answer isn't counted as better on a case the old one missed, so it can't be accepted that way.
- Texting Kit: after a pause, "done 2" goes by the list you were shown last, and isn't refused for an older reply.
- `kit-ppmx still` says beside each project when the saved tickets couldn't be read.
- Smaller ones, in `kit-cooloff stale` (a draft that can't be read), `kit-replay slow --by` (a run that went past midnight), `kit-sections unread` ("more" of one section was a sign for others), the notes on a command that hung (the newest twenty are kept), a day's fills written two ways, and a vendor's workbook whose sheets are listed from the folder above.
- `protect_folder.py`: a folder typed in another case, or with a `.claude` that's a link, is kept out of git. It stopped with an error after writing the rules, so the personal settings file could be committed. In a folder inside a repo, the checks for a file already tracked or ignored look in the right place.
- `kit-alerts`, exceptions: a register whose table can't be read leaves the open alerts as they are and says so in the run's log. It cleared them as renewed or closed.
- `kit-alerts`, waiting: two items whose titles start with the same 60 characters each get an alert and a follow-up draft.
- `kit-alerts`, drift: an agent file that can't be read isn't called different or missing.
- `run_alerts.py --only KIND` prints and writes that kind alone.
- `kit-life`: a hook that fails after printing something says so beside it, and one that runs out of time is named.
- `kit-meetload stop` counts every time a standing task has come due. It said one fewer.
- PPM Express: `null` in the code tables' file turns a field's labels off, as its notes say.
- `kitcal` and `kitmail` say when their app ends without an answer.
- The early check logs a connector that gave no status, and the optional meeting-pack job runs on the same Python as Kit's other jobs.

### Tests
- `test_1102_lead.py`: those, and the snapshot.
- `test_runsh.sh`, `test_runps1.sh`, and `test_runps1_brief.sh` expected "sent failure notice" from a Kit with no sender; they now expect that it couldn't be sent.
- The Windows runner was tried under PowerShell 7 on a Mac: Task Scheduler, `taskkill`, and Windows PowerShell 5.1 weren't. Nor was the Windows installer's note. Outlook's scripts were compiled against its dictionary, and not run against a real mailbox.
- `shared/data/sweeps.json`: the entries for `kit_claude.py:budget_stopped`, `dashboard.py:state_banners`, `kit_schedule.py:_windows`, and Windows `kitmail.py:record_draft` are gone (fixed), and so is the limit entry for `run_ta.py:notify` (it has one). The stream `minor` edits the same file, and has the two entries about `deliver.py` and `kit-restday`.
- test_1101_twice, test_sprint_192 and test_memos_mail_and_rules follow the new behavior.
- Every JSON record named in the code is saved by its own command, read back, saved again with a later Kit's fields in it, and cut short, or has a reason it isn't. A new one with neither fails the check. It goes by file name; Markdown registers are covered only for the queue, the care list and the care log.
- A design's evidence in 40 other orders gives the same answer, word for word. Page and picture checks give their evidence with nothing saved, and one place in them saves.
- Nine commands on a terminal 40, 80 and 120 across. `python3 tests/widths.py` tries every reading form.
- `test_1102_parts.py` (public).
- Code moved with no change in what it does: a text command's own words are read in `shared/kit_textwords.py`, which needs nothing of Kit's, and `kit_textdo.py` does the work; `kit-audit`'s checks are in `shared/kit_auditchecks.py`, and `kit-audit` counts, writes and prints; `kit_releasecheck.py` has a method for each check, and the report prints how each ended.
- `shared/data/sweeps.json`: the entries for `kit-audit` and `kit_releasecheck.py:run` moved with their code; the "empty" one for `Audit.__init__` is gone (fixed).
- Left as they are: `kit-release`'s checks before a cut or a publish, which stop at the first failure and so have no list to report; `kit-audit privileges`, whose comparing and printing were apart already.
- The Mac calendar app's change was typechecked, and not built or run against a calendar. Windows' was run with a made-up Outlook item.
- Records: every new record is an extra key in a file that was there (`household/house.json`, `homelab/lab.json`, `house/house.json`, `trips/trips.json`).
- tests/test_1102_fix1.py: a case or more for each, by command.
- tests/test_1102_fix2.py: a case or more for each finding but three changed messages (161.2, 187.4, 217.3).
- tests/test_1102_fix3.py: a case or more for each fault a person could meet. Nothing in bin/ changed.
- tests/test_1102_fix4.py: a case or more for each of the eighteen that were real. On the code before, 30 of its 55 checks fail. The trading files are read over made-up journals only.
- tests/test_1102_fix5.py: a case or more for each finding fixed. The Mac's scripts run with stand-ins for `open` and `claude`, and only on a Mac.

## [1.10.1] - 2027-01-01

A morning brief that starts sooner and reads the whole day's mail, a passage you half remember, and new checks for books, tables, threads, and a release. The
Mac's runner and Windows' now share every rule that isn't the computer's own. Kit's own code was swept for the faults two reviews kept finding, and what it found is fixed.

**To know before you update.** When the calendar, mail, or PPM Express does not answer in time, Kit now says "may or may not" where it said no: look before you ask again.

### Added
- **A trial month before a command goes.** `kit-commands retire try NAME` switches a name off for a month: typing it says how to get it back, and is counted. `retire back NAME` returns it
  at once, and only after the month can it be taken off for good. Its program stays where it is, and a name Kit's own code uses is refused.
- **One reading for the brief.** Before the model starts, Kit gathers what the morning brief reads into one or two files, so the model doesn't open some thirty. The finished to-dos
  are left out and that's said, and a file that couldn't be read is named so the model opens it itself. `BRIEF_PACK="off"` leaves it to the model, as before.
- **A length for the brief.** `BRIEF_WORDS` (2,000 when empty, 0 for no limit) is the length the morning brief is asked to keep to, and the log says when it ran over.
- **A passage you half remember.** `kit-library passage "WORDS IN ORDER"` finds it from a few words in the order you remember them, with some wrong or left out, and
  gives the passage and its document. A number is never taken for another. Page numbers aren't in the catalog, so it gives the words around it, not the page.
- **Your marks in the new edition.** `kit-library marks OLD NEW` looks for your highlights and margin comments in a revised edition: still there, reworded, moved, or
  gone. Marks made in a PDF can't be read; list them in a file and use `--marks`.
- **Missing volumes.** `kit-library volumes` lists the gaps in the multivolume works you have. A combined edition fills both its places, and a book that may be the
  missing one under another name is put beside the gap. It can't know how long a set is unless a title says so.
- **A table in black and white.** `kit-tables gray FILE` finds the cells told apart by color alone in Word, PowerPoint, and web tables. Shading that comes from a table
  style isn't seen.
- **Resting on a withdrawn document.** `kit-library withdrawn PUBLICATION` finds the passages that name, link to, or cite a document since withdrawn, by its tag, its
  name or folder, its first lines, or your list. Where a current version has the same name it says both readings are open.
- **Explained too late.** `kit-author explained MANUSCRIPT` lists the terms used before the book explains them, or explained only in a note. It goes by the shape of the
  sentences, so an explanation put another way is missed.
- **A pickup sheet for the narrator.** `kit-author narration "TITLE" take --file AS-READ` keeps the words a chapter was recorded from, and `narration "TITLE"
  pickups` lists the paragraphs changed since, each with the last words before it to lead in on. A paragraph that only moved isn't read again, and a change
  only in commas or capitals is counted, not listed. A chapter with no take noted is named.
- **Every place the book is sold.** `kit-author listing "TITLE" store "STORE"` keeps a store's price, description, cover, and categories as you type them or
  from a page you saved; `listing "TITLE" stores` says where they differ, and a description cut short. Two currencies aren't compared. Kit opens no store.
- **This contract and your last ones.** `kit-pdfdiff clauses NEW EARLIER...` sets a new publishing or speaking agreement beside your earlier ones: what's new,
  missing, or changed, the numbers first. A clause renamed, or folded into another, isn't called missing. It gives no legal advice.
- **What the launch plan moved.** `kit-author launch "TITLE" sales` puts each launch task beside that month's sales and the next one's. A month with no report
  is "not known", never none, and no task is given the credit. For you alone: never in a text.
- **Readers' questions, and the next book.** `kit-author questions "TITLE" QUESTIONS.md --next OUTLINE.md` sorts what readers asked into missing, planned,
  and answered, each with its passage or its line in the outline.
- **A sample that needs no permission.** `kit-author packet "TITLE" MANUSCRIPT --chapter N` takes the paragraphs your rights log calls yours or cleared, and
  says what it left out, where, and why. Cleared for the book isn't cleared for a sample unless the grant says so. A borrowed line with no quotation marks
  can't be seen, and it says that.
- **Index entries worth their place.** `kit-author index "TITLE" worth --index FILE` finds the terms that point only to a passing mention, and gives the real
  references by chapter.
- **A glossary before translation.** `kit-author glossary MANUSCRIPT` lists the special words, names, and recurring phrases with the sentences they come from;
  `--write` drafts the table for the translator.
- **A spoiler check.** `kit-author spoilers MANUSCRIPT --fact "..." --against FILE` finds where a fact is first told, and the guide, summary, or promotion
  that gives it away sooner. A guide with chapter headings is read by chapter.
- **When a rule breaks.** `kit-tradeinsights rule breaks` takes the rules in `journal/rules.md`, or one you type, and counts the breaks by the hour and by what came
  just before: a loss, a win, a larger trade. Each count stands beside all the trades of that kind. It says when there are too few to be a habit, and gives no cause.
- **Tables that ask.** `kit-tables` now asks about three things, without calling any of them wrong: a total that changes with when it was rounded, and the lines
  that did it; one cost that may be counted under two subtotals; and a total that adds month-end balances like activity. Tables only: a chart isn't read.
- **Does the lab pay?** `kit-homelab pays --kwh PRICE` sets a month's jobs on the home lane, at what they'd have cost elsewhere, against the power to run them, both
  if the machine would have been on anyway and if it was on only for this, with your own trials of the model at each job.
- **Asked of you, or only quoted.** `kit-threads actions FILE` splits a forwarded list into yours, other people's, and the ones whose owner can't be told, and why.
- **How old the queue is.** `kit-queue age` tells a few very old items apart from a general slowdown. An item with no day added is counted apart.
- **What test data leaves out.** `kit-interface untried FIELDS SAMPLES` lists the allowed values never used, and the fields with no blank, none at the longest, or
  none at a limit. It never shows a sample's value.
- **Call whom?** `kit-oncall call RUNBOOK --for SERVICE` takes the escalation steps that name a role and gives the open hours when no team by that name is on.
- **Filters that interchange.** `kit-household swaps` groups the filters and parts with one size or model, and `part ... --fits MODEL` keeps one you've proved.
- **One fault, looked for everywhere.** `kit-commands sweep` reads Kit's code for five patterns behind past faults: a program's failure nobody looks at, a length worked out across two clocks, a damaged file read as an empty one, a file format taken apart outside Kit's one reader, and a call to an outside system with no time limit. Each place known to be fine has its reason in `shared/data/sweeps.json`, and a new one is named with its line and ends with exit status 1. `--all` lists what's known and left.
- **What Kit asks of other systems.** `kit-commands sweep calls` lists each call to the web, a calendar, a mail app, GitHub or a model: its time limit, whether it tries again, what asking twice would repeat, and the words for a failure. It reads the Python code, not the shell scripts.
- **What can send, delete or spend, and what stops it.** `kit-commands sweep guards` sets each such command beside the questions, denials, yeses and read-only door in front of it. `kit-commands sweep before` says what each command writes down before it changes something. Both are made from the code each time.
- **How often a reviewer was right.** `kit-commands reviews` keeps what each review of Kit's code claimed beside what held up when it was tried, by kind of fault. `reviews add` shows the line, and keeps it with `--write`.
- **What broke into an ordinary day.** `kit-release interrupts` measures two ordinary days of a release from Kit's own records, leaving out the install's day, rest days and mornings that failed.
- **A release plan, held to its word.** `kit-release stages PLAN` lists each stage's "Done when" and which stages have none. `kit-release plan PLAN` sets the plan beside the changelog: built and not written up, written up and not in the plan, and old numbers that can't be followed. It matches by words, so what it can't match is for you to look at.
- **One schedule, every format.** The same made-up schedule is kept as a calendar file, Word, Markdown, PowerPoint, PDF, text, CSV and Excel, with the command that reads each and one answer expected of them all. No command reads a schedule from CSV or Excel, and the list says so.

### Changed
- **The runners' last rules in one place.** What runs before the model and in what order, which run waits for which, what goes out at the end, and what the sender's answer means are
  decided by `shared/kit_runner.py` for the Mac and Windows alike. When it can't be asked, each runner goes by its own copy of the rules, as before.
- **On Windows, a text written before a run hit its time limit is sent,** as it was on a Mac, and the calendar is saved before the health check.
- **A change that got no answer isn't taken for a refusal.** When the calendar, mail, Outlook or PPM Express doesn't answer in time, Kit looks for what it asked for and says it was done, or
  that it may have been and where to look. It isn't asked again on its own.
- The sections before the brief that don't wait on each other run together, and adding a to-do no longer waits for the dashboard to be made.
- `kit-queue hygiene` reads the to-do list once. It read it again for every pair that looked alike, and 150 items took a minute.
- Commands that asked a slow or shared disk the same thing many times ask once: `kit-sections unread` asks half as often, with the same answer.
- Mornings are counted on past a release, each marked with its version, so the timings no longer start over with every update.
- **Search in a very large library.** In a made-up library of 50,000 documents, a search inside one collection took 12 seconds, or minutes with part of a word, and now takes about a tenth of a second; a texted
  search went from 33 seconds to 1.4; and an ordinary one keeps only the page it shows, in under half the memory. The documents, their order, and the counts are the same.
- `kit-golive turnback` counts a later step that puts a workaround back as its way back, and names both steps.
- `kit-plugin` and `kit-ppmx actions` stop at a damaged list of their own and leave it as it was, where they began an empty one.

### Fixed
- **The morning's inbox stopped at 50 messages** and read as the whole day. It's now asked for up to 400, and any mail list that was cut says so.
- On Windows, an evening wrap that went to one side only is kept as sent in part, so it isn't sent a second time.
- A morning brief written without the model, because another run was going, no longer counts as a quick good morning in the timings.
- `kit-reliability` gave a run on the night the clocks go back a length below nothing.
- A damaged record of installed versions is said, where every run's version was blank.
- A meeting joined from two copies says why whenever they differ, and a grouping rule no longer depends on the order.
- `kit-tables` called a total wrong when it was the last of a column of dated balances. It no longer does.
- A program that failed is no longer taken for one with nothing to say: `kit-wrap` and `kit-connect` say the calendar or the connector list failed, the dashboard shows a health check that said nothing as failed, `kit-holds open` says when a file didn't open, and `kit-grammar` and `kit-offline` when a PDF couldn't be read.
- An update could write the example's name, "Alex", into new lines of the handbook where `OWNER_NAME` had never been set. It now uses the name the installer used.
- When a new schedule is refused and the old one can't be put back either, Kit says neither is set.
- Damaged records are named, and kept as they are, in `kit-360`, `kit-timeoff`, `kit-meetprep`, `kit-stakeholders`, `kit-drift`, `kit-templatecheck`, `kit-depradar`, `kit-peer-lessons`, `kit-queue` and the checks that read projects, places and profiles.
- How long a backup or a research run took no longer gains or loses an hour when the clocks change, and `kit-logs one` keeps the two 1:30s of that night apart.

### Tests
- `test_1101_runner.py` holds both runners' own rules to the shared ones, over the same made-up locks, endings and first steps, and with the shared part missing, older, or wrong.
- `test_1101_twice.py`, `test_1101_speed.py`, `test_1101_trial.py` and `test_1101_timing.py` cover the rest. The Windows runner's test is three that run beside each other.
- The tests with no network finish sooner. `strace` stopped each new thread at every call for as long as it never made a connection, and
  PowerShell is nearly all threads. The listener now also listens for a call each thread makes as it starts: one Windows runner's test
  went from 167 seconds to 28. `listen_cost.py` measures it, and a branch named `measure/...` runs that on GitHub.

## [1.10.0] - 2026-12-31

One log of what Kit did, and one search over what it knows. New checks for mail threads, meetings, designs, projects, and books. A morning run that
keeps the Mac awake, and is started again if it's cut off. The Mac's runner and Windows' go by one set of rules, and updates, promises, open times, and
to-dos each have one place in the code that owns them. The rest is what two reviews of 1.9.13 found that held up when it was tried.

**To know before you update.** `kit-storage leftovers --clear --yes` with nothing named removes nothing now. `kit-library deliver` and `flush` end with an
error when a document didn't arrive. `kit-derive build --out` needs `--force` to replace a file. Open times kept wrong before (01:05 for 1:05 pm) aren't
mended for you: `kit-tradeinsights opens` lists them, and `opens set` puts one right. Answering no to a
question ends with exit status 5, for a script of yours that looks.

### Added
- **The evening wrap says where the day went,** from the same count as `kit-meetload went`. It isn't in the text it sends, and `--no-calendar` leaves it out.
- **One log.** `kit-logs one` puts what ran, what it touched, what it sent or asked an outside system, and what failed in one list, in the order it
  happened, each line with where its record is. It reads the records Kit already keeps; nothing that writes them moved. A text's, a record's, or a
  request's words are never shown, nor the name of a file in a folder. A damaged line is said, and it exits 1.
- **Find it anywhere.** `kit-library everywhere WORDS` searches Kit's records, its drafts, and your documents at once. The closed desks are held shut
  where a file is opened, and the answer always says that some were left out, in the same words whether or not they'd have matched. A draft from a closed
  desk, or one Kit has no note of the maker of, stays out too. A scheduled run, a job one starts, a texted question, and a folder protected for work are
  refused and keep the searches they had.
- **A correction becomes a preference.** `kit-edits saw DESK` notes the few words you changed in one piece, from two files or as you say them. The third
  piece with the same change brings an offer, with an example. `kit-edits keep ID` shows the whole page; it's kept only with the mark it was shown with,
  and `kit-edits no ID` ends it. A change with a last name, a long number, or a password in it isn't noted.
- **Say it once.** `kit-edits rule "THE RULE"` shows the desks its words belong to, what's kept already that's close to it, and the one page that would
  hold for them all. Kept only with its mark, as a preference, or a lesson with `--lesson`. `kit-undo last` takes it back.
- **If this computer were gone.** `kit-backup gone` says what's backed up where, when each copy was last checked, where each password is kept, never the
  password, and the first hour on a new computer. A date Kit has no note of is "not known". `--write` saves the dated page to print, and the weekly
  review asks for a new one after six months.
- **Who joined a thread late.** `kit-threads joined FILE` says who came on and who dropped off, and the decisions made before each one came that the
  message bringing them in didn't carry.
- **A quiet thread that's back.** `kit-threads woke FILE` gives the last thing asked before the break, the document still owed, and a reply to start from.
- **A forwarded chain as a reading copy.** `kit-threads copy FILE` has each paragraph once, under who wrote it and when. One that's only in a later quote
  of a message is marked, since somebody may have changed it.
- **What you told one person and not the other.** `kit-threads told --sent FILE` sets two dates or owners for one thing side by side. Someone who has had the
  newer one since isn't listed.
- **Texts that should have been a call.** `kit-touch shouldcall` finds many texts each way in an hour with a question still open, and the last two nobody
  answered, on your screen only.
- **When you'll both be there.** `kit-touch both NAME --theirs FILE` finds the next time two calendars put you in one named place, both free. Without their
  calendar it says where you'll meet, and that it can't tell whether they're free.
- **What's behind a crowded week.** `kit-meetload crowded` lists the optional meetings, your own blocks, and the loose dates, each with the decision or
  promise on record that put it there, or that there's none.
- **The week you said you'd have.** `kit-meetload three set "A; B; C"` on Monday; `kit-meetload three` shows the hours each got and what took the rest.
- **Before you say yes.** `kit-meetload before "REQUEST" --takes 3h` weighs it against the open time, names the to-dos it would push out, and the role it
  draws from.
- **Where the day went.** `kit-meetload went` sets the blocks on the morning's copy of the calendar beside what it says now, with the one given away most
  this month.
- **Three things to stop.** `kit-meetload stop` names a meeting, a part of the brief, and a standing task, by your own answers, hours, and use, with what
  each costs to keep. A safety check is never one of them.
- **The price of moving a meeting.** `kit-meetload moving "TITLE" --to "wed 14:00"`: the preparation, the room, the drive, and what's there already.
- **A week across time zones.** `kit-meetload zones --away "America/Chicago from DAY HH:MM to DAY HH:MM"` gives each hour at home and there, and the moment the
  clock changes.
- **Decisions before someone goes on leave.** `kit-timeoff before` lists what only they can settle, each with the request it came from.
- **Office hours.** `kit-meetprep office` gathers topics and minutes, like ones together and private ones apart. On `--sheet`, the one to share, a private
  topic is only its minutes.
- **The same topic, a third time.** `kit-meetprep third` finds what was on three meetings' minutes with no decision, and what each said was missing.
- **Where you were when the phone rang.** `kit-touch rang FILE` gives the document, the section, and what came next, from the place Word saved.
- **A call that was cut off.** `kit-touch cut NAME --agenda FILE --at N` keeps the last point reached and the next open question; `resume` starts there.
- **How a name sounds.** `kit-touch say NAME "SPELLING"` keeps it as the person gave it, and shows it before an introduction, on a cue sheet, and when a call
  resumes. Kit never guesses one.
- **A brief by listening time.** `kit-audio-brief --minutes 2` (or 5, or 10) says the decisions first and lists what didn't fit.
- **A reading queue for a poor connection.** `kit-offline queue --in FOLDER --for 90m` orders documents by the decision each is for, at your own pace, and says
  which won't open.
- **Waiting on something in the mail.** `kit-errands parcel` ties a delivery to the jobs that need it: what's late if it slips, and what can go on.
- **A startup that can't start.** `kit-recovery circle` finds the smallest group of services that each wait on another, from your runbooks, diagrams,
  the CMDB's links, and the lines of depends.md, with the longer circles after it.
- **Two runbooks, one first hour.** `kit-recovery together RUNBOOK RUNBOOK` lists the backup, link, role, or system both need in their first hour, for
  the night both have to be run, and what both rest on further down.
- **Where to start reading.** `kit-sysprofile reading "SERVICE"` puts the documents about a service in order, each after the ones it cites, and marks
  the ones that cite each other and what's cited but isn't in the library.
- **One unit for a capacity review.** `kit-sizing units DOCUMENT` sets every quantity by the second, minute, hour, or day to one unit beside its own words.
- **Peak or average.** `kit-sizing loads DOCUMENT` says what each load figure measures and over what window, and where a peak is set against an average.
- **When a backlog clears.** `kit-recovery backlog` works out from arrivals, an outage's length, and the catch-up rate when work is normal again, or
  that it never is.
- **Does maintenance count?** `kit-recovery maintenance DOCUMENT` finds what the wording says, and works the target out both ways when it says nothing.
- **The last file that makes the cutoff.** `kit-timeline cutoff` gives the latest arrival that still reaches each batch, for certain and with luck.
- **Two retention clocks.** `kit-iadrift clocks A B` finds records kept from creation in one document and from closing in the other, and the days between.
- **A design's promises, dated.** `kit-timeline promises DOCUMENT` lists every "by the second quarter", "before go-live", and "within thirty days" with
  its owner, the ones already past first. A year or an event's day the design doesn't give is said, not guessed.
- **Handoffs between teams.** `kit-timeline handoffs` shows what one team promises another as windows, and the ones that land when the receiver is away.
- **The same specialist, twice.** `kit-teammap weeks` finds the weeks when several projects have dated work for one role, beside how many people hold it.
- **The cost of keeping both.** `kit-lifecycle overlap` shows, month by month, what running an old service beside its replacement costs, and what's in the
  way of its end.
- **Access left behind.** `kit-project left` lists what a closed project asked for with no record that it was removed or returned: accounts, test systems,
  shared folders, vendor logins, samples, borrowed devices, and paper approvals.
- **Work lent, with a day back.** `kit-handoffs ID lent --back DAY --choices "THIS; THAT"` keeps when work is yours again and what you'll decide then.
  `kit-handoffs back` lists it, and the brief says so the day before.
- **One example through a design.** `kit-trace example` keeps a made-up input, the answer expected, and the rules it rests on, and says which of those
  rules a later version changed. The new answer is yours to give.
- **A retiring field's last user.** `kit-interface field NAME PATH` follows a field through saved mappings, under each new name, into queries, reports,
  documents, and sample payloads.
- **Whose five o'clock?** `kit-cooloff clock DRAFT --to ZONE` gives a time of day on both clocks when the draft doesn't say whose it is.
- **The version you promised.** `kit-cooloff version DRAFT --attach FILE` catches a draft that promises version four and attaches three.
- **The first real reply window.** `kit-meetload window` gives the working hours someone has open before a deadline, and the ones you both do. No title
  from their calendar is shown.
- **Enough sittings, not just hours.** `kit-meetload sittings` says whether a task that needs four sittings has four openings left.
- **Large print, estimated.** `kit-author large SAMPLE` takes one chapter and says about how many pages it needs at 14, 16, 18, and 20 point (`--sizes`), and which tables need another layout at which size. `--book-words N` carries it to the whole book. An estimate, from an average book face and margins; pictures aren't counted.
- **A citation that fits two works.** `kit-author cited FILE --short` finds a shortened reference that could be either of two works in the file's own list, where the text uses it, and the fewest words that tell them apart. Footnotes and "ibid." aren't read, and no file is changed.
- **Permissions before a reprint.** `kit-author rights "TITLE" reprint --on DATE --territory "US, Canada"` lists each permission that ends before the next printing, or doesn't cover where it will be sold. An end date or a territory nobody noted is said to be missing, never taken to be none.
- **The form's own word count.** `kit-readtime form FILE --limit N --leave-out "headings, references"` counts by the form's rules, says what it still counted in, and with `--section "Need=500"` puts the section nearest its limit first.
- **Utilities by the day at home.** `kit-household use "Electric" 412 kWh --from DAY --to DAY`, with `--away "DAY to DAY"`, gives the use for each day somebody was home, so a long trip isn't taken for a saving. It doesn't know the weather.
- **A bill that changed its unit.** `kit-household bills OLD NEW` says which lines went from hours to half-days, or from each to a box, before it compares a price. How many of one are in the other is yours to give (`--is "box=12 each"`); it's never guessed.
- **A room's old names.** `kit-household renamed "Home office" --was "Nursery"` keeps a room's earlier names beside the new one. The inventory and the finishes find it by any of them, and it says which names to look for on an old invoice.
- **`kit-release check` puts a release in four ways and holds them to match.** Fresh, twice over, as an upgrade from the release before with `kit-update --files`, and with the installer over it. Every file is compared, and a difference no line explains fails the check. It takes under a minute, on a Mac.
- **Choosing what to clean, apart from removing it.** `kit-storage leftovers --clear` on its own now removes nothing: it sorts what's there into what
  looks spare, what holds something the real file doesn't, and what couldn't be opened, and gives the command with the spare ones named.
  Only the ones you name are removed, and only with `--yes`. `--clear --yes` with none named removes nothing and says so.
- **A promises store of its own.** `kit_promisestore` is now the only code that writes `briefs/pending-commitments.md` and the log of what you decided. It keeps every line it wasn't asked to change byte for byte: your notes, a damaged row, and the file's own line ends, Windows' included. Finding promises stays in `kit_commitments`, which writes nothing.
- **`kit-tradeinsights opens from FILE --write --plan ID`** keeps exactly the open times you looked at. The list prints the ID; if the journals or the kept times have changed since, nothing is kept. `--write` alone works as before.
- **Fills nobody used are said.** `opens from FILE` names the opening fills no journal trade took, and counts the trades the record fits in more than one way. `--json` has them as `unused_fills`, `unsure`, and `plan`.
- **One identity for a to-do, wherever it was listed.** Kit keeps an id for each open to-do beside the list, never in `QUEUE.md`, and with none of its words. Reword or date
  one with `todo` and its number still finds it, in the list on the screen and in the one texted to you; finish it in one place and its number in
  the other says it's finished. One you reword or date by hand is a new to-do to Kit: its old number is refused, and `todo` shows its new one.
- **A decision table for sign-off.** `kit-signoff consent --by-section` brings each section to approved, discuss, or unresolved, each with its reason.
  Unresolved is a section a required role hasn't ruled on, or one where it can't be told which ruling is its own. The rule is one table in the code, apart
  from how a ruling follows its words to a new heading.
- **One part decides for both runners.** Which settings a run goes by, whether it begins, what the budget means for it, and whether a failed try is
  made again are decided in one place (`shared/kit_runner.py`) for the Mac and Windows. When that part is missing, breaks, takes over 20 seconds, or
  gives an answer that can't be right, the runner says so in the day's log and goes by its own copy of the old rules for the rest of that run.
- **A run keeps the Mac awake** until it ends (`RUN_AWAKE`, on by default). It can't hold a laptop whose lid is closed. What the Mac slept all the
  same is said in the log, and `kit-tasks life` and the morning times count it apart from the run's own work.
- **A run that was cut off is started again**, as a missed one is: once a day, ten minutes after it's noticed, while it's still of use, and within
  the budget. One you stopped, one whose text had begun to go, and the end-of-day wrap aren't. `kit-tasks missed` lists it.
- **What Kit may use again.** `kit-storage kept` lists every answer Kit keeps (the calendar's copy, the library's words, looked-up dates), how long each
  may be used, and what's read afresh every time.
- **A refusal has a code.** Twenty-two kinds of refusal have a lasting code (K01 to K22) and a one-line way out. On a screen of your own both come under the
  message; `kit-logs refusal` lists them, or finds one by its code or its words. The messages themselves are as they were, and most have no code because
  they say what to do.

### Changed
- Claude Code asks before `kit-edits saw`, `keep`, `no`, and `rule`, and before `kit-backup gone --write`. `kit-library everywhere` is allowed in a session
  and denied to a run nobody watches.
- Kit notes which command made each draft, by the draft's name, and a small job Kit starts carries KIT_UNATTENDED.
- An `.ics` file's optional guests are read as optional.
- **One part of Kit owns an update from its first file to its check.** Each file is read again once it's written, and each of Kit's programs has to still be a program; if not, everything goes back. A note stands until the last step is done.
- **An update that was cut off is started again whole.** `kit-update --files --apply` puts back what it had written and begins anew, so going back later goes all the way.
- **`kit-library deliver` and `flush` say when a document didn't arrive.** Each one still waiting is named with why, and the command ends with an error;
  `deliver` goes by its own document, not an older one that's stuck. Two files that would arrive under one name with `--replace` are refused.
- **A promise's number is counted before its row is read.** A number that two rows share is refused even when one of them is damaged, and a damaged row's number is never given to a new promise.
- **The open times are three modules.** `kit_tradefills` reads the broker's record, `kit_tradematch` says which fill is whose and touches no file, and `kit_tradekept` is the only writer of `journal/opens.json`.
- **An event with no end to go by is counted as an hour.** One with no end, a word for one, or an end before its start took no time at all, so a meeting
  went uncounted and its evening looked free. The reports name it and say their count is short: `kit-meetload` and its `roles`, `roles --quiet`,
  `fit`, and `focus`. `roles --quiet` offers no evening on a day when something began and gave no end.
- A weekly repeat rule that also names a day of the month is one Kit doesn't know, since the standard doesn't allow the two together: its first date
  is counted, and that's said.
- `kit today` and `kit tomorrow` by text say an event once when two calendars have it, as `kit week` did, and show one that began earlier and is
  still going ("until 06:00"). `kit week` does too.
- `todo edit` on an item tied to another with `todo same` gives the other its new title too.
- `kit-threads unanswered`: a reply that only points somewhere ("See page 3") or only asks back is "maybe", for you to read.
- `kit-interface lost` compares values as text and says so. Where the samples hold a value both as a number and as text, or both blank and null, those
  records "can't be told" instead of safe. It exits 1 when an entry in the file wasn't tried.
- `kit-recovery fallback` calls a least of 0 "can't be told": it asks nothing of the fallback.
- `kit-formats files --check` takes no format, since it always looked at every one.
- A run with nothing to do (a skip day, done already, the wrap switched off) says so in the day's log. It used to end without a word.
- `off` in capitals is off on the Mac too, as it was on Windows, and so are the names in `COST_ESSENTIAL_MODES`.
- On Windows a model run that ended well and wrote no text isn't run again because its output mentions an overload. The Mac never did.
- `RUN_TIMEOUT="0"` is the usual limit, and the log says so. On the Mac it meant no limit at all.
- Answering no to a question ends with exit status 5, in every command that asks. It was 0, 1, or 3, depending on the command. Ctrl-D and an empty line
  are a no too.
- Ctrl-C ends a command with one line in place of a traceback.
- `kit-holds` and `kit-meetprep` give an event with no end, a word for one, or an end before its start an hour, as the other calendar commands do. A hold
  could be drafted over it, and `kit-meetprep` passed over one whose end was a word. A prep pack says when the calendar gives no end.
- **A mail listing keeps a message whose date is impossible.** One line dated 31-Feb stopped the whole listing. The message is kept, with no time. A `Date:` header that can't be
  a date is taken the same way.
- `kit-meetload worth N --on DATE` with a number off the list is refused. `--on` was passed over without a word.
- A code you text or type after it ran out is told that it expired. After a day or so it was told there was no such code.
- **A setting with a credential deep inside it is masked.** `kit-settings` looked at the first two levels of a JSON setting, so a password a level further down was
  shown on the page, the dashboard, and the list. The whole setting is masked now.
- A repeating event whose rule has a part written wrong (`BYDAY=MO,XX`, month 13) is one Kit can't read, and that's said. The bad part was left out and
  the rest gave other dates.

### Fixed
- `kit-threads conflicts` counts a day such as "Friday" from the day it was written, not from today, so a thread read a week later isn't a week out.
- A church's or a place's short name kept off shared pages comes from your own list of places. The list had been written into the code.
- **An update stopped after its version was recorded said the old version was still on record,** and running it again found nothing to copy. It says what's true, and both ways on work. Going back from it takes the version number back too.
- **`kit-update --files-back` left Kit waiting for the first run of the version it had just taken off,** and the next brief announced it. Both go with it.
- **Files were put back, or an update begun, with nowhere to note it.** Kit stops before the first file and says so.
- **One command that couldn't be linked stopped an update and left broken links.** It's named, and the update finishes.
- **The tenth update in one second counted as older than the ninth,** so the wrong one was put back or cleared away.
- **Going back that was cut off finished without asking again what the older version can't read.** It asks, and waits for you when something would be lost.
- **After an update, one failed part and three with no record was "Everything else ran".** Kit names both and keeps watching, for up to three runs, until it has seen every part.
- **An update gave an ordinary install the tests that had changed,** without the rest it needs to run them.
- **A test run in the morning hid that the real one was missed.** Only the run itself counts.
- **A damaged time in the list of missed runs stopped the catching up,** for every run when it was a number. It's counted from now, and said once.
- **The Windows runner took `skip_days` for `SKIP_DAYS`.** A setting's name counts letter for letter, as everywhere else.
- **The slowest sections of the morning counted a failed first try and test runs.** Each section's time names its run, and only the good morning's count.
- **A release passed when GitHub had skipped its checks, or had run only some other workflow.** The Checks workflow itself has to have succeeded on that commit.
- **The list of what tests skip counted a failed test, one out of time, and a step that died as having run.** Only a test that ended and passed counts, and a check about skipping isn't taken for a skip.
- **A clock put forward made a run that had just begun look hours old, so a second could start beside it.** An old lock is kept while its own run is plainly going, on both computers.
- **A clock put back held up the next try at a missed run,** and a run that waited over the hour in November waited -50 minutes.
- **A retried delivery could take your old file for the new one.** With `--replace`, a delivery that stopped partway could be called done, and its waiting
  copy dropped, while the old file was still there. A waiting document now goes only when the bytes in the folder are the bytes that were sent. After a change
  of folder, no hidden half copy is left in the old one, and a name that was taken but couldn't be filled is given back.
- **One damaged job no longer holds up the rest of the outbox.**
- **Two backups at once.** They take turns. A file renamed or added while the backup runs is picked up, the archive just made is never the one retention
  removes, and the status shows the backup just made even when the clock went back.
- **Leftovers in another encoding.** A half-made file is read in the encoding it was saved in. One that can't be read is listed as that, never called half
  written, and never removed. Two kept in the same second no longer land on one name.
- **"Strict Open XML" files in the commands with readers of their own.** `kit-comments`, `kit-templatecheck`, `kit-legibility`, `kit-inplace`, a deck's
  handout, and the check for a classification before a second opinion read a Word file or deck saved that way the same as any other; before, they found
  nothing in it. `kit-derive` now refuses one and says how to save it: when the file's heading styles had other IDs (Word in another
  language, say), a section it was told to leave out stayed in the copy.
- **Searching workbooks that keep their words in the cells**, as Kit's own do. `kit-library search` finds them; the workbooks already cataloged are read once
  more at the next index. `kit-inplace` finds a version line there too.
- **A promise typed in an editor while Kit was saving was lost without a word.** Kit now looks again just before it saves. When another program changed the table meanwhile, nothing is saved or logged, and it says to run the command again.
- **The promises log was made with default permissions and closed afterwards.** It's readable only by you from the moment it's made. It's opened before the table is touched, and a disk that fills halfway leaves the table and the log as they were.
- **A promises table that isn't UTF-8, or one in use,** is one line from `kit-commitments`, not a traceback.
- **A renewal's cost stayed readable beside the list after it was moved to the closed folder.** The copy from the save before is cleaned too, a move that was stopped is finished by the next read, and a second row of the same name no longer takes the first one's cost. A list or an amounts file of the wrong shape stops the command and is kept.
- **Two open times set at once lost one of them.** A writer holds the ledger from its read to its save.
- **"1:05 pm" was kept as 01:05, 09:75 as 10:15, and a 10:60 close matched 11:00.** One strict reader takes every time of day: typed, in the broker's record, in the ledger, and in the journal's own table. A time that isn't one is refused.
- **SPY and XSP at one strike swapped times on import.** A time goes by symbol and expiration too, from the broker's JSON as well. When the record has two that fit and the journal's row doesn't say which, neither is guessed.
- **A fill already used for one trade was given to another.** A trade of two uses both its fills, a minute apart or not.
- **Two trades of one contract that closed in the same minute swapped times when their rows were turned round.** Each kept time carries a mark of its trade's size and result.
- **A failed import said it was written.** `--json` says `"written": true` only once it was saved.
- **A damaged row in the list of open times** is named and stops a change; it was a traceback, or was saved over.
- **A month before your first journal got "Every market day has its journal."** It now says there's no day to check, and why. A blank journal, a folder with a journal's name, and a link to nothing count as missing.
- **Calendar sums that don't depend on order.** An event on two calendars went to the role whose calendar was read first. Now the first line of
  roles.md that names either calendar has it, whichever came first. Copies of a meeting are joined the same way in any order.
- **Old invitations in a file.** With `--json` or `--ics`, only what's on in the days asked for is read. `kit-meetprep purpose` listed last year's
  invitations as next week's.
- **A repeat rule with an end date that isn't one** (`UNTIL=oops`, 31 February) stopped the report with a programmer's error. The event's first date is counted,
  and the report names it. An event in an .ics file whose start or end can't be read is named too.
- "Every day that's the 13th" gave every day.
- **The nights the clocks change.** A role's largest meeting is counted in the hours that really pass, as its total is, so it can't be more than the
  total. In November, an event in the hour that comes twice keeps its length.
- `kit-tradeinsights meetings` and the Windows free-time search read a day by the same rules as every other calendar command.
- **A number by text means the list that reached you.** "Kit done 2" went by the last list Kit made, even one from `kit-textback test` or one that
  never sent, and could finish the wrong to-do. A list counts once it has gone, on a later try too. After one that may have gone, Kit asks for a new
  list. The same for "kit send 2" and the library's lists.
- `kit-textback test` added a real to-do when its title began with a word like "check" or "find", or was only a number.
- **Two to-dos with one title.** Finishing a to-do tied to another finished the first with that title; now it's the one you tied. When an old tie fits
  two, Kit names them and changes nothing. A number whose to-do has gone no longer finishes another with its title and a different date, or none.
- **Each text once.** When a text went and couldn't be noted (a full disk), the same reply could go again and again; it goes once. A reply that Kit
  stopped just after sending is tried one more time and no more. A text noted while the list of sent texts was being trimmed is kept, those of the
  brief among them.
- A confirmation code made while you confirmed another one vanished. A code already waiting isn't given out twice.
- The week and the day by text: a calendar that answers with an error is said to be unreadable, not free (the day showed an empty line). Two events
  with one title and time in two places, or from two people, both show, with which is which. A time in another zone goes under the right day.
- **Only a decision in force settles a change.** `kit-iadrift changed` took a decision marked declined, deferred, "not approved", or with no status as
  the reason a target changed. Now the status has to say accepted, approved, decided, or the like, with nothing that takes it back; any other decision is
  shown as the nearest, and the change stays on the list. A blank Status cell was read as the next row's label.
- **The worst peak decides.** `kit-recovery fallback` judged a standby sized as a share of peak load by whichever peak was written last. With two peaks on
  either side of the line it says it depends, shows both figures, and exits 1. A fallback of 0 an hour ended in an error.
- **What a conversion really keeps.** `kit-interface lost` took two fields as one when their names differed only by punctuation, or weren't in Latin letters;
  counted trimmed spaces, and capitals lost to lower case, as nothing lost; and skipped entries that aren't records without a word. Two columns with one
  name are refused.
- **A fair trial of two versions.** `kit-preview version` hid Monday's weekly results behind the morning's, and counted two sections that both failed as a
  match. A record that changed during the trial looked like a difference in the code: now the records are copied once for both sides, for a trial of a setting
  too. One large file could empty the copy; now it takes no room, and what's left out for its size is said.
- **A slow section can be stopped.** Behind the read-only door and in `kit-try`, a program couldn't stop even one it had started itself, so a time limit
  did nothing. It may now stop its own, and still no other program or group.
- `kit-author pages` finds a repeated phrase that begins again inside itself on the next page, so it no longer moves that reference as certain.
- `kit-author figures` reads "4 in x 3 cm" with each side in its own unit.
- `kit-try` says when a record a command would delete was changed by something else meanwhile.
- `kit-wsjf intake` names a request by its number or its row, never by a title kept in a column called Request.
- `kit-formats files --check --json` prints JSON.
- `kit-signoff part` said every section was approved when one had two rulings that disagreed.
- **Last names in capitals** ("Ruth BAKER", "LI WU") are caught on a page other people read. ER, ICU, and the like still pass.
- `kit-letter sign` uses the signature in the Kit it's run for. With a second Kit under the same account (KIT_DIR), it had signed that person's letter with the first's.
- `vsdx-finish` reads its settings from the Kit it's run for, not always from the usual folder.
- **A setting that isn't a number.** `RUN_LOCK_WAIT="abc"` made a Mac run wait for good, and on Windows a mistyped `RUN_TIMEOUT` or `RETRY_DELAY`
  ended the run with nothing sent. Each is now the usual number, and the log names it. The same for the weekly review's `BRIEF_PREP_LIMIT`.
- Windows: a fault in the runner itself ended the run with nothing said. It's logged, and you get the brief from Kit's files or a notice, once.
- Legal holds that couldn't be read were taken as none. The log and the brief say they couldn't be checked.
- A day's changes that can't be saved to Kit's history are said in the log.
- A run lock that couldn't be filled in (a full disk) isn't taken, and isn't left in the way of the next run.
- Windows: a text sent again by `kit-replay --resend` that can't be moved out of the way keeps its record, and the log says it went.
- `kit-briefprep`'s last steps get only the time that's left. A settings file saved twice in the same moment is read again.
- A command whose long answer was closed early (`| head -3`) could end with nothing saved, or half of it. It now finishes what it was doing. One that
  goes on by itself (`kit-tasks follow`, `kit-logs quiet`) stops.
- `kit-library show --text` read a document's old words after the file had changed. It reads the file again and says so; a PDF, or a file that's gone,
  is shown with the date its words are from.
- `kit-expiry`: an item pointed at another site or domain went on showing the old one's date until the next lookup.
- Lists that took a folder's files in whatever order the disk gave them now come in one order, in any language.
- Numbered labels go by their value: G9 before G10, v1.9 before v1.10, and LanguageTool 6.10 is newer than 6.9.
- Sign-offs from one day are listed by version in number order.
- **Files saved as "Strict Open XML".** `kit-onepager`, `kit-trace`, `kit-questions`, and `kit-author royalties` read them as they read any other.
  `kit-glossary` writes its table into one whatever name the file gives Word's terms. `kit-bundle` stops, and says what to do, when the content and the copy aren't in the
  same format: it built a file with one format's properties in the other.
- **Yearly repeat rules with no month.** "The 20th Monday of the year" and "every Friday the 13th" looked only at the first date's own month.
- **A backup dated ahead of today**, made while the clock was wrong, stayed "the newest" by its name, and kept the real newest ones off the other copy
  (`kit-backup offsite`).
- `kit-wrap` counts a promise typed into the table with no spaces round its bars, and says when the list can't be read.
- `kit-signoff`'s help says a section can come out "unresolved" in `consent --by-section`.
- `todo sprint start` and `close` keep the lines you wrote in the section, and a carried item keeps the roadmap it came from. A second sprint of one name no
  longer writes over the first one's summary. `todo --anywhere` shows no piece of a path with spaces, a Windows path, or a bare file name.
- `kit-signoff part`: a blank line in the ledger's table made the next ruling the headings, and the rulings after it were lost at the next save. The later
  ruling is the one with the later date, wherever it's written.
- `kit-precedent assume` doesn't take another target's figure for the one you asked about ("the RTO is agreed later, and the RPO is 4 hours").
  `kit-lifecycle standards moved` doesn't count "5" to "Rev. 5" as a move. `kit-techdebt interest` names the latest cost by its date.
- `kit-iadrift` quotes both places when an IA says two things. `kit-wsjf` says a size under 0.5 counts as 0.5, and `WSJF_BRIEF` off counts in any capitals.
- **The installer.** What it adds to Claude Code's settings is on record before it's added. A skill whose copy stopped halfway isn't lost or taken for yours. A
  starter file you saved in another encoding is kept as yours, where it stopped the install.
- `kit-release`: an earlier publish's record that can't be read stops the next one with nothing pushed. A documents build that fails leaves none of its new
  files behind, which had blocked the next try. `claim` and `claims` say when the remote's tags couldn't be read.
- A sent text is listed once while its waiting copy is still there, and one that couldn't be set aside leaves no copy behind.
- A record that can't be read is said and left alone, not read as empty and written over: the principles ledger (`kit-principles tag`), your own setup tags
  (`kit-tradeinsights tag` and `conditions`), the tickets' last check (`kit-tickets diff`), a project's question tracker (`kit-questions`, a row typed in with no Q-ID too),
  the decision journal, and lines of the feedback log and of `kit-bundle log`. `kit-inplace status` leaves out one bad record instead of stopping.
- What didn't happen is said: a sandbox preview that didn't run (`kit-sandbox try` had said nothing would get out), an exception register with no table, folders `kit-templatecheck scan`
  couldn't find, a lifecycle summary `kit-roadmap` couldn't read, package checks answered only in part (`kit-upgrades`), a domain lookup the network stopped (`kit-expiry`), slides
  `kit-notecoach` couldn't read, documents `kit-depradar` couldn't, and a threshold in audit.md that isn't a number.
- `kit-restday wait` goes by the clock, so a Mac that slept doesn't hold the weekly review past the end of the rest day.
- `kit-derive build --out FILE` no longer replaces a file that's there without `--force`, and `push` leaves no scratch copy of the document behind.
- `kit-lent brief` asks about a refund that hasn't come for a few days every week, not for three days only.
- `kit-revisit`: of two measures on one day, the later one counts. `kit-oneonone --done` changes the day and keeps what you wrote after it.
- Names match whole: `kit-stakeholders` doesn't take "repayments" for "payments", `kit-awaiting` doesn't take ann@ for joann@, `kit-heatmap` keeps one thread under a long subject, and
  `kit-oncall` keeps a service's support when it's entered again in other capitals.
- `kit-incidents add` keeps the marks you made when a source is added again. `kit-links` links an ADR to its own project's minutes.
- `kit-diagram-diff` and `kit-diagtext` read shapes and lines in either of draw.io's wrappers, and `kit-drawio` names a place that isn't a number.
- `kit-readtime --write` gives two files of one name a page each. `kit-rehearse --deliver` delivers today's rehearsal when it's already made.
- `kit-printpatch` rebuilds a patch with no last newline when that line of the cover wasn't read. `kit-toolwatch brief` names a tool that came back.
- `kit-docsite build` clears only the pages it made from its folder.
- When a model provider reports its own cost for a call, Kit records that figure, not its estimate.
- A link with a quotation mark in its address no longer breaks the web page or the Word file made from it.
- A delivered document's folder is checked to be inside Kit Output before any folder is made for it, and tidying the send folder no longer stops at a folder or a file it can't remove.
- A damaged file stops the command and stays as it is: kit-actions' list, kit-holds' pairs, kit-timeline's saved report, and a kit-ppmx proposals file. The first three were read as empty and saved over.
- `kit-facts` keeps the columns and words you added to a fact sheet by hand; it rewrote the table without them.
- `kit-run`: an agent whose write folders came to nothing is refused, two saves in one second keep two copies, and an audit log that can't be written is said (kit-ppmx says so too).
- `kit-ppmx`: a sent record with a part missing still counts as sent, so the same change isn't offered as new.
- `kit-interface compare` matches a consumer's fields by whole names ("id" isn't in "customer_id") and sees a field go when what held it goes; `consumer` without `--uses` keeps the fields it had.
- `kit-recovery`: "no second region" isn't a second region. `kit-trace`: v1.10 comes after v1.9. `kit-triage`: your address isn't found inside someone else's. `kit-touch`: UTC-0:30 is behind UTC, and UTC+99 is refused.
- `kit-render`, `kit-holes`: two files with one name are two. `kit-render` checks every name first, and a font or blank-page check that failed isn't a clean one.
- `--write` and `--out` save with `--json` too (kit-pages, kit-precheck, kit-lane).
- What failed is said, and the exit shows it: a page that didn't open (kit-metrics), a delivery that failed (kit-selfeval), a hook that failed (kit-wrap, kit-hooks), a to-do that didn't get on the list (kit-upkeep), a CMDB export that couldn't be read (kit-cmdb), a vendor sheet that couldn't (kit-vendors), and an eval with no answer (kit-evals).
- `kit-audio-brief` keeps the day's audio until there's a new one, and a long brief ends at a sentence. `kit-chat` refuses a playbook over its limit; it ran without the last rules.
- `kit-review-loop`: a second red-team or threat note the same day takes the place of the first one's copy. `kit-peer-lessons accept` that stopped halfway can be finished another day.
- `kit-touch call --promised ""` and `--by ""`, and `kit-glossary add --also ""`, take the value off. `kit-quality --min 0` is taken as given. `kit-sizing` refuses a fraction of a day; it cut it.
- `kit-memo said` reads what you just said, `kit-offline list` puts back a day left half moved, and `kit-meetload start` leaves room before a long wait given in hours.
- A damaged file or a job with no time gets a message, not a traceback (kit-legibility, kit-lifecycle, kit-letter, kit-spcheck, kit-power, kit-pbc). A calendar kit-timeline can't read stops the check, which said nothing was found. `kit-privacy page --out` with no file, `kit-cost tasks` for a month to come, and a bad address in `kit-settings email` are refused in words.
- **Two meetings with one title and one start, ending at different times, lost one of them** in the Outlook calendar read. Both are kept now, and a true copy is still dropped.
- **One approval code could be accepted twice** when two replies carrying it were read in the same instant. The code is checked and marked used under a lock.
- **Heavy jobs that stood down together on battery lost one another.** Two that wrote the list of waiting jobs at once kept only one, so the other never ran when power came back.
- **A calendar's own zone was wrong for dates after its rule ended.** The zone stays where the last change left it.
- **The dashboard isn't stopped by one bad file.** An event with an odd time, a staff file that isn't UTF-8, or a desk with an audience it doesn't know is shown as it is, and the rest
  still comes. A damaged sprint history is left as it is and said, not started over.
- **`kit-tradeinsights rule`: two trades alike in one minute were counted as one,** so a rule could keep or drop both when it should have judged each.
- **`kit-cost`: a limit written with a sign after it, such as `50$`, is read,** and a limit that isn't a number is said. It was taken for no limit.
- **`kit-refarch conform` hid a second figure that disagrees** behind a first that matched. The one that differs is reported.
- `kit-iadrift` says when a subjects file is there but can't be read. It was passed over.
- `kit-diaglint env clear NAME` passes over that name only. Clearing DNS also hid a box called ADNS. A suppliers list that can't be read is said, and one written as a line is read as
  a list.
- `kit-household repair` no longer takes a word inside another for a shutoff, and `kit-household turn` asks when a short name fits two people.
- `kit-meetload roles quiet` says when your rest day or the evenings you've set aside couldn't be checked. It offered the evening as clear.
- A thread that says "back on 14 December", read the week after, means this December and not next.
- `kit-author`: a dashboard that wasn't delivered isn't reported as delivered; an item already on a launch checklist isn't added twice; the audiobook check says when a file's length
  or a decoded copy's levels are why it can't be sure, and takes a decoder's path as it's written.
- `kit-boardasks` counts one design as one, whatever capitals its name is typed in.
- `kit-permissions prune` leaves no copy of your settings behind when it's stopped part way.
- `kit-commands` doesn't suggest retiring a hook that only fails. `kit-toolwatch` lists a plugin command it can't open, and goes on to the rest.
- `kit-second-opinion` keeps the rest of its record when one line is damaged, and says when a line couldn't be written.
- `kit-ppmx`: a token added after the server started is found without a restart, and a scan that the rate limit stopped on the last project says it isn't complete.
- The home page and the settings page: a tool that fails is shown as failed, an odd byte in the settings file doesn't stop the page, and a button that failed can be pressed again.
- The connector health check looks at every hook the guard needs. One that couldn't run was hidden by another that could.
- Windows: the installer adds Kit's command folder to the PATH when only a longer folder with the same beginning is there, and prints what went wrong when it can't lock Kit's folder.
- **Files that can't be read aren't empty ones.** A locked or damaged PDF read as a document with nothing in it. `kit-recovery outage` took a to-do list it couldn't
  read for one with nothing due, and said nothing of a CMDB export with no links it knows. A published folder Kit isn't let into cleared the open library alert. The
  health check passed over a setup file it couldn't read, and said nothing was expiring when the expiry list couldn't be checked. Each is said now.
- **An exclusions file that's a link to nothing** stops the mail and calendar commands. It was taken for no exclusions.
- A saved state file that holds the wrong kind of JSON is kept beside the new one, as other damaged ones are, and the line that keeps such copies out of Kit's history
  no longer runs into the one before it.
- **A restore of Kit's settings that stops part way** names what was written, and the snapshot that puts it back.
- `kit-author`: a book sold at a table with no price given isn't put down as sold for $0; a shipped order can't be cancelled, nor a cancelled one shipped;
  one manuscript that can't be read doesn't stop `pace` for the others; a second `freeze ... changes --write` on the same day doesn't write over the first, with its
  boxes ticked; a reader who says "don't cut it, I loved it" counts as loving it; `bible ... check` no longer crashes on an age that
  disagrees; `sample` catches a sentence that begins with a figure the sample doesn't have.
- `kit-expiry benefits used --amount` on a benefit with no worth noted leaves it open and says how much is used. What ran out last year isn't counted with this year's.
- `kit-spcheck` and `kit-inplace` say they can't tell when a file is caught half saved. They called it a different document.
- `kit-meetprep unreviewed` finds the review of a project with a short name, such as HR. `kit-meetload routine` compares all forty of the old meetings.
- `kit-tradeinsights hours` no longer calls Sunday Saturday, or stops when a weekend half hour is the one that cost the most.
- On Windows, `kitcal` leaves an event alone when Outlook won't say whether it has attendees, refuses a move that ends before it starts, and says so when `--alert` isn't
  a number of minutes.
- Smaller ones: `kit-wins goal drop --role`; a wait settled on `kit-wsjf` is never less than none; `kit-touch intro 1 yes Ann` with a Joann beside; `kit-selftest moved --from`
  with a folder whose name only begins the same; `kit-commands firstmonth` counting another command's errors; field names in the PPM Express codes file in any case;
  dates such as 14-jan-2027; `kit-research status` on a ticker with a dash.
- `kit-release check` holds an upgraded Kit to a fresh install: rules in any order, your own settings kept, and scripts an update marks as programs aren't differences.

### Tests
- `test_1110_feat_kit.py`: the five on made-up records, with a word planted in every closed place that must never appear, and each refusal: a scheduled
  run, a job, a texted question, a work folder, a wrong mark, a damaged ledger, and a passphrase given in place of where it's kept.
- `tests/test_1110_feat-people.py`: each of the twenty-two, with the ordinary case, nothing to show, and the one most likely to mislead.
- `tests/test_1110_feat_work.py` covers each of these with an ordinary case, nothing to show, and the case most likely to mislead.
- `tests/test_1110_updates.py`: updates cut off after three different steps, both ways on; first runs, missed runs, section times, release checks, and made-up clocks.
- `test_1110_files.py` and `test_1110_files_office.py`: deliveries, backups, leftovers, strict files, and workbooks. The delivery test for a disk without links no longer
  lets an empty placeholder pass, and the library's recorded answers have the two `flush` steps that now say what didn't arrive.
- `tests/test_1110_ledgers.py`: 106 checks.
- `tests/test_1110_texts.py`: the list that was texted, tested, lost, sent late, or maybe sent; ties between to-dos with one title; a disk that's full
  after a send; receipts and codes from two programs at once; the week and the day; pointers. `textback-answers.json` was recorded again: one step
  changed, a holiday on two calendars said once.
- `test_1110_checks.py`: each fault above, on made-up records, with real programs held by the door (its own child stopped, every other refused).
- `tests/test_1110_runner.py`: the decisions, by the table recorded from both of 1.9.13's runners; both runners with the shared part missing, broken,
  slow, talking nonsense, cut short, and wrong; runs that were cut off; time asleep; the findings. `OWN_RULES=1` runs `test_runsh.sh` and
  `test_runps1.sh` by the runners' own rules.
- `tests/test_1110_solid.py`: fifteen questions asked in four settings (two languages besides English, two folder orders, three starting folders); every
  kept answer declared; each code pinned; readers that leave; a no, an empty line, and Ctrl-D; old command names in what the code says.
- `test_1110_night_cmd1.py` (public): 46 checks on made-up records; each fails on 1.9.13.
- `test_docsite.py`: its leftover page carries kit-docsite's own banner, since a page without one is now left alone.
- `test_1110_night_cmd2.py`: 71 checks, a few seconds, all on made-up records.
- `test_1110_night_lib2.py`: a case for these, each seen to fail with that file as it was in 1.9.13.

## [1.9.13] - 2026-12-30

Two ways to try something before it's done (any one command, and another version for a week), new checks and sheets for documents,
projects, and books, the small faults the overnight review found that held up, and what the first real Windows computer to run Kit's schedule
turned up. Texting Kit, the library, and the calendar are in smaller parts, with the same answers as before.

### Added
- **`kit-try`: any command, without doing it.** Put it in front: `kit-try kit-lent out "Rake" --to Sam`. The command runs, every step, on a
  private copy of your records, and each file it would change is shown with the lines that come and go; then the copy is taken away, after a
  failure or a Ctrl-C too. What a copy can't hold (a text, mail, the calendar, the network, another program, a file outside Kit's folder) is
  stopped and named, and what the command did after that is marked. A closed folder's files are counted, not shown, unless you say `--closed`.
  A command it can't hold is refused by name. It asks first, since it can run anything Kit has.
- **`kit-preview version`: another version beside this one for a week.** Give it a clone, an unpacked release, or a release zip. It isn't
  installed: its code sits in the trial's own folder. `kit-preview version run`, once the brief is out, asks both versions for the brief's
  sections from throwaway copies of the same records, with no model and nothing sent, and keeps where they differ; `kit-preview show` sets
  the days side by side. It ends by itself after seven days. It can't show sections from closed folders, or any that need the network, mail,
  or a calendar.
- **Two reviewers who ask for opposite things.** `kit-comments opposed FILE` puts comments side by side when one asks for what another asks
  to undo (add and remove, or two numbers for the same thing), each with who said it and where. `--role "INITIALS=ROLE"` names the roles.
- **A target that changed, and no decision that says why.** `kit-iadrift changed OLD NEW` lists each target (recovery times, availability,
  throughput, and the like) that differs between two versions, both values with where each is stated, and the nearest decision that mentions
  it, or "no decision found". 4 hours and 240 minutes are the same.
- **A draft that went stale while it waited.** `kit-cooloff stale` finds words in a waiting draft that time has overtaken ("tomorrow", a
  date now past). The list, `show`, `release`, and `kit-unsent` say it too. It goes by days, not hours.
- **Is the fallback big enough?** `kit-recovery fallback DOCUMENT` sets what the backup path can carry against the normal and peak load the
  design states, with the sentence each came from, and says what isn't stated.
- **What a conversion throws away.** `kit-interface lost MAPPING SAMPLES` runs sample records through a field mapping (CSV, or a table in Word
  or Markdown): the fields dropped, shortened, or merged, which records can be rebuilt from the output and which can't, and why. A rule it
  can't run is named, not guessed. Values of sensitive fields aren't shown.
- **The manual work nobody draws.** `kit-diagtext manual DOC [DIAGRAM ...]` counts the retyping, spreadsheets carried over, files sent by
  e-mail, and checks by phone that one transaction goes through, each with its sentence, and says whether the diagram draws it. What happens
  only in some cases, or once for a batch, is counted apart.
- **A fairness check for project intake.** `kit-wsjf intake` gives the days from a request to its first review, by team and by kind: count,
  median, and range. A group under five (`--under N`) is listed and not ranked, and one still waiting counts as waiting so far. The register
  needs a Received and a First review column. No person or title is printed.
- **Every outside file format.** `kit-formats files` says which commands read and make each kind of file (Word, PDF, calendar, and the rest)
  and which versions the tests read from a kept sample. `--check` fails when Kit's code names a format that isn't listed.
- **Page references after a new layout.** `kit-author pages "TITLE"` keeps a few words with each page reference, and `check NEW-LAYOUT`
  finds the page they're on now, in a PDF or in text with page breaks: the ones that moved, the ones found twice, and the ones that aren't
  there. Your manuscript isn't changed.
- **An illustration sheet for the designer.** `kit-author figures "TITLE"` lists each figure's source file, caption, and wanted size, the
  pixels and dpi its file says it has (PNG and JPEG), and marks the files that are missing or too small for the size. `--write` drafts the
  sheet with captions and file names, and nothing else of the book.
- **Why a journal day is missing.** `kit-tradeinsights missing` takes each market day with no journal and says why: a market holiday, a
  day off by the saved calendar, a day you noted sitting out, a run that failed, a missing file, or "can't tell". The insights page says it
  ahead of its totals. It reads Kit's own journals, logs, and saved calendar, and asks no broker.
- `kit-commands loops [MODULE]`: which of Kit's modules import each other in a circle, and what a module's change reaches.
- The release check keeps this Mac awake while it runs, and says when the computer slept anyway: a part that failed in a sleep says to run it again.
- `run.ps1`: two runs that end together take turns at the alerts, the history, and the dashboard, as on the Mac.

### Changed
- **The demand register** has two more columns, Received and First review, for `kit-wsjf intake`. The demand tracker fills them from the
  record and never guesses a date.
- **A request that can't be done as typed gets one line**, whichever command it's put to: a file that isn't there or isn't text, a word where a
  number or a date goes, a program this computer doesn't have. It was a Python traceback in more than forty commands. A fault of Kit's own is
  still said in full.
- **A legal hold's tag is looked for in the whole of a file**, whatever its size, and in Word, PDF, and other documents. One whose text can't be
  read (a scan, one with a password) may be held while any hold is on, so `kit-retention` keeps it and says why.
- `kit-cooloff` and `kit-unsent` lists, and their `--json`, mark a draft or a text that has gone stale.
- `kit-tradeinsights --json` has `no_journal`, the days above.
- **`kit-textback`, `kit-library`, and the calendar are in parts.** Texting Kit is five modules (`kit_textbase`, `kit_textin`, `kit_textrules`,
  `kit_textdo`, `kit_textout`), the library six (`kit_libbase`, `kit_libconf`, `kit_libcatalog`, `kit_libtags`, `kit_libword`, `kit_libout`), each
  importing only the ones before it. The commands, their options, and the library's index are as they were.
- **One reading of the calendar.** `kit_occur` says when an event is here, whether it takes your time, and which rows are one event, and counts
  hours; `kit_slots` finds what's left free. `kit-meetload`, `kit-meetprep`, `kit-quarter`, `kit-holds`, `kit-depradar`, and `kit-timeoff` use them.
- **`kit-holds`** says when the calendar couldn't be read, so its holds don't keep clear of your meetings. It drafted them without a word.
- "Kit ?" by text is the help. It went to Claude as a question.
- **`kit-privacy places`**: an address you allow is that address only. A subdomain of it asks for itself (`allow api.example.org`).
- **`kit-pause resume --hard`** without `--yes` shows the commands and leaves Kit paused; it used to lift the pause and load nothing. A job that didn't
  load is named, and the command ends with an error.
- **`kit-touch scan`** clears a planned call in the next three weeks that's no longer on the calendar.
- **`kit-lane transcribe`**: a recording with [work] in its name is work, and `--audience personal` on it is refused.
- **`kit-run --no-fallback`** holds for a profile chosen in models.json, and for the agents a run asks.
- **`kit-touch cue`** refuses a card or Social Security number in any field; it checked only the reference. `--number` is still for a phone.

### Fixed
- **Kit's scheduled runs on Windows.** Found by setting them up on a real Windows computer. Windows PowerShell 5.1 passed the run's
  instructions only up to their first double quote, so a run got part of its prompt; they go in on stdin now. The answer was saved in
  UTF-16, so no cost was recorded; it's UTF-8. The sync task was refused by Task Scheduler (a repeat with no end), and asked for an
  administrator (a logon trigger for every user). The backup and self-test tasks called `python` where only the `py` launcher may be there.
- **A run's rules cover the PowerShell tool on Windows.** Claude Code there can run a command with PowerShell, which no Bash rule covers. Each
  rule a run is given, allowed or denied, has a PowerShell twin.
- **The health check on order tools** names only the trading tools set up on this computer, and counts a deny rule as well as an ask rule.
- **A file rewritten during a backup** no longer fails the whole backup: what's checked is what went in.
- **Word asked for access to a file, again and again.** One of Kit's own checks opened a document in your real Word from a throwaway folder
  Word isn't allowed to read. A check never opens Word or PowerPoint now.
- **A Word file saved as "Strict Open XML"** read as empty, with no warning, in most of Kit's commands. It's read like any other.
- The read-only door let a program standing in the scratch folder empty one of Kit's folders: names taken from inside a folder were looked up
  from where the program stood.
- `kit-publish --prune` took back the good shared copy of a record that no longer fits its form. The copy stays, and it says so.
- `kit-tradeinsights` wrote `$+28.48`; it's `+$28.48`.
- `kit-quality --today`, `kit-tradeinsights --to`, `kit-timeline holidays`, and `kit-update --losing` with something that isn't a date, a year,
  or a version say so.
- 99.9% and 99.99% were read as the same figure when two documents were compared. A percentage, a count, or a version now has to match exactly;
  only lengths of time and the like may differ by a little.
- `kit-comments harvest` kept no decision or reply for a comment its reviewer had reworded. It carries them to the new wording when the
  reviewer, the document, and the words it's on are the same.
- An empty comment in a Word file could swallow the one after it.
- **Calendar files (.ics)**: a zone by its Windows name, or one the file carries the rules for, was read as your own; an event with a length
  and no end was taken for an hour; an alarm's words replaced the event's; a date left out of a series by its day alone wasn't left out; a series
  in another zone ended an hour off across a clock change; a repeating event that began the evening before the first day was missed.
- **Times with a zone** (`Z`, `-05:00`) were read as the time here by `kit-holds` and `kit-meetprep`.
- **`kit-meetload`** counted what ran past midnight on the first day only, so the next morning looked free; `fit` missed an event of 12 hours
  or more that wasn't on at noon; `travel` and `car` took two events at one hour in two places for one; hours over a clock change were an hour off.
- **`kit-quarter hours`** counted declined events, those marked free, and a meeting on two calendars twice.
- **`kit-holds`** wouldn't put a hold over an event marked free.
- **Windows calendar**: moving one date of a repeating event to another calendar (`update --cal`) is refused before anything is changed. What
  Outlook does with the rest of the series isn't settled.
- **`kit-library deliver`**: a delivery stopped partway could arrive twice, or in half, or go unlogged. Each file is copied whole under a hidden name and
  takes its own in one step, never over a file that's there; the next flush finishes it, once. One delivery that's refused no longer holds up the rest.
- **`kit-library index`** forgot the documents of a folder inside a collection when it couldn't be read. It keeps them, and names the folder.
- **KitLibrary.app**: an error was reported as success when the run had printed anything else.
- **`kit-textback`**: a reply kept for later and then sent could go a second time if Kit stopped just after.
- kit-release: the range RELEASE_SCAN_CMD is given ends at the commit being pushed, not at a tag that could move.
- The no-network tests give git an email, so it doesn't look up the computer's own name.
- **Texts held or waiting.** A text held while the day's held ones were being cleared could be lost, and two held with the same words were cleared as
  one. One waiting text file that can't be read no longer keeps the others out of the log.
- **A delivery that can't be read** was thrown away after a week without a word. `kit-unsent` lists it and it's kept until you delete it.
- **`kit-author pace`**: the brief's count could write over a goal set while it was counting.
- **`kit-homelab`** held its list while it waited for each machine to answer, so another command had to wait too.
- **`kit-inplace`**: a write that fails half way puts the document back as it was, and names the copy.
- **`kit-techdebt`** puts the register back when its log can't be written.
- **`kit-bundle`** says which copies are at the new version when one of them failed.
- **`kit-answers apply`**: an answer that starts with a dash is recorded, and one that times out no longer loses track of those already recorded.
- **`kit-config restore`** puts a credential back by its place among the others when lines were added or moved, and says when one has no place left.
- **`kit-sandbox remove`** never removes Kit's own folder or one that holds it, or a folder whose sandbox mark is empty.
- **`kit-facts mine`**: a number that two notes share is refused, and both files are named.
- **`todo done`** finishes everything marked the same, not only the first pair.
- **`kit-wins collect`** added a long item twice when its list of seen items was gone.
- **`kit-glossary insert`** put a second table in a document whose glossary table sits in a content control.
- **`kit-trace`** took the first date in a test case as the day of its result; it takes the one by the verdict.
- **The connector watchdog** took a ticket about a login error for a lapsed sign-in.
- **The library search** stopped counting at 400 documents.
- **`kit-vendors`** copies a vendor's answers readable only by you from the start.
- **`kit-author dashboard --deliver`** says when it wasn't delivered.
- **`kitmail draft`** says so when the words piped to it came too late and the draft opened empty.
- **A records upgrade that stops** gives the reason it stopped as well as the file it couldn't put back.
- **Release zips**: a file with a colon in its name isn't unpacked.
- **The Windows login check** goes by the exit code, not by words in the answer.

### Tests
- `test_1913_windows.py` (the runner's own lines under PowerShell 7, the tasks, the rules, the health check), `test_1913_backup.py`, and
  `test_1913_strict.py`. The trial week is run at the end of both runners.
- `test_1913_safe.py` tries every way of asking the registry says can change something behind `kit-try`, on made-up records, and finds no
  record changed; and a week of another version, start to end.
- `test_1913_arch.py` covers the above, with a sample of each file format in `tests/fixtures/formats`.
- `test_1913_splits.py`: made-up texts and library commands replayed against answers recorded from 1.9.12
  (`textback_replay.py`, `library_replay.py`); the calendar over both clock changes; a delivery stopped at each of its steps.
- `test_1913_lows.py`: the low findings of the overnight review that held up.
- GitHub's Windows computers put the real scheduled tasks in Task Scheduler and do one whole run under Windows PowerShell 5.1, with a stand-in
  for Claude: the whole prompt has to arrive, the run's rules have to cover both shells, and its cost has to be recorded.

## [1.9.12] - 2026-12-29

What two reviews of the code left open: the nine findings of the overnight review rated medium when checked, the 29 low ones of
the review of 1.9.9, and a few small faults found since. Three guards: where a record goes, who reads a closed folder, and a session that can
look and change nothing. And two additions. The overnight review's other low findings, and those nobody has checked, are still open.

### Added
- **`kit-privacy follow`: where one record goes.** It puts an invented person in a throwaway Kit, runs the commands, and looks for the name in
  every file: the dashboard, the search index, the logs, the undo copies. Each place it turns up has to be one that's written down, with what
  clears it. Your own Kit isn't touched.
- **`kit-privacy readers`: who opens a closed folder.** The table of which command may read which closed folder, and `--run` checks it by
  running the reading commands in a throwaway Kit and listening to what each one opens. The release round runs all of them.
- **A read-only door.** With `KIT_READ_ONLY=1`, no Kit command writes, moves, or deletes one of its files, or starts a program that could. The
  connector guard's audit log is still written.
  `kit-permissions door` shows the settings for a Claude Code session that only looks; `--out FILE` saves them, and asks first.
- **A diagram through its revisions.** `kit-diagram-diff revisions` takes every revision of a drawing, the oldest first (draw.io, Visio, or
  a diagram's -spec.json), and says what each one changed: named boxes added, removed, or moved, arrows added, removed, or turned round,
  and a box that went and came back. A whole drawing shifted by one amount isn't a move, and a box that may have been renamed is a
  question for you.
- **A decision to do nothing, recorded.** `kit-revisit wait add` keeps a deliberate wait with who answers for it, what has to stay true,
  and what reopens it; it won't take one without all three. When a condition stops holding or the event comes, the weekly review lists it
  with why. A measure, a date, or a vendor release is checked by itself; anything else you mark. What happens next is yours to say.
- **`kit-author royalties import FILE --whole`** says a report is everything for its months, so every earlier total in them is replaced.
- **`kit-publish --prune --off`** also removes the shared records of each type `sharing.md`'s Publish line has turned off.
- **Whose address the PPM Express service logs.** `PPMX_TRUSTED_PROXIES` names the proxies in front of the standalone server (addresses or
  networks). None is trusted unless you name it.

### Changed
- **`kit-dates remove`** says when gift ideas or gifts bought are still kept for that person; `--gifts` takes them out too.
- **Amounts with cents show their cents** in `kit-lent`, `kit-expiry`, `kit-household inventory`, and the big purchases, so a list adds up to its
  total. A whole-dollar amount looks as it did.
- A list and its amounts (`kit-expiry`, `kit-lent`) are planned, written down, saved, and recovered as one operation, with every recovery
  copy inside money/. If the list or its amounts changed in between, neither file is touched and you're told to run it again.
- **`kit-publish --prune`** removes only records whose source it read this run and no longer found. A type left out by `--types` or turned off,
  a library, catalog, or register that couldn't be read, and a record under a legal hold are left, and it says how many. To take out a type
  you've turned off, add `--off`.
- **One reader for every try at a run.** `shared/kit_attempts.py` lists each time a run began on a day: when it started and ended, how it came
  out, which release it ran on, and its own steps. It writes nothing. The mornings' timing and the check for missed runs both use it.
- **`kit-tasks missed`** names an entry of `RUN_USEFUL` it can't use, and so does the catch-up, once.
- **`kit-update` and files of your own in the clone.** A file git doesn't have no longer stops an update: it's left as it is, and named. One
  the update would write over still stops it, even one git ignores, and nothing is changed.
- **The PPM Express service's audit log** records the address that connected, and believes `X-Forwarded-For` only from a proxy you named. On
  OpenShift that means the router's address until `PPMX_TRUSTED_PROXIES` is set.
- **`kit-mcp-env --help`** says what it does with a variable set to nothing: it counts as not set, and the stored secret is used.
- **The release check tells the truth here.** `kit-release check` runs the code checker at the version GitHub's job names (a ruff on the PATH,
  or the copy uv keeps; it downloads nothing), and its stand-in for Windows uses Windows' own code page, so four tests that pass there no
  longer fail here.

### Fixed
- **A deleted document's words** stayed in the library's search file after `kit-library` dropped it. They're cleared now.
- **`kit-feedback remove-person --forget`** left the prep, review, and 360 pages about the person, and dropped the undo copies even when you
  answered no. The pages go with the notes, and a no changes nothing.
- **Team feedback in Kit's history.** `kit-feedback`'s folder has a `.gitignore` of its own now. In a Kit folder with git history and no ignore
  list, the daily commit took the notes in. Notes already committed stay in that history.
- **`kit-facts source`** read closed folders when it was given a folder above Kit's, and stopped with an error when a Word file was beside
  the document.
- **`kit-exceptions normal`** says how many exceptions it left out as only proposed or revoked, so its count and the list's agree.
- A `kit-expiry` or `kit-lent` command run at the moment another was saving could take that save for one that had been stopped, and put the
  old amounts back under it: a new renewal kept its date and lost its cost. A read now waits for the save to finish.
- A save stopped part way is settled only once its list can be read. A damaged list used to end the recovery, with the wrong amounts left
  behind it when the list was put back.
- `kit-expiry move --yes`, stopped part way, no longer leaves a copy of the costs outside the closed folder once the move is done.
- **A second report for the same month.** `kit-author royalties import` replaces only the totals the new report has, and lists what it replaced
  and what it kept. A report of page reads alone used to take the month's sales with it.
- **Two projects' minutes with one name.** `kit-decisions` tells them apart by their folders, so the second project's decisions are drafted.
  An older ADR that recorded only a file's name is matched by its project or its title. A project folder with a space in its name no longer
  has its decisions drafted again on every run.
- **The consent agenda by section** keeps a section for discussion when any role has returned it, one that isn't on the Required line included.
- **The hour that comes twice.** Calendar times in that autumn hour were an hour late in London, Paris, Berlin, Sydney, and others. They're right
  now, as is a time the clocks skip in spring.
- **A damaged file isn't read as an empty one.** `kit-coverage` (its month-by-month history), `kit-wins` (what it has taken), and
  `kit-imposter` (the ones caught) stop and leave the file as it was, and an imposter is still named. `kit-expiry` goes on without its
  saved lookups when they can't be read, where the list, the brief, and the check all stopped.
- **A stopped run and the one after it** are kept apart. A test run's end is no longer taken for the end of a run that stopped, an earlier
  try's steps aren't shown as the later one's, and another run's time limit isn't put down to the morning.
- **One bad time in `RUN_USEFUL`** (09:75, say) no longer stops the missed-run check for every run: that run keeps its usual time, and the
  others keep theirs.
- **A task ticked in Outlook** stays until the to-do is checked off here, on the Mac and on Windows, as in Apple Reminders since 1.9.11. A
  separator character in a task's name no longer breaks the sync on the Mac.
- **`kitmail read` on Windows** opens nothing when the account in the id isn't there any more, and never a message kept in an account you've
  left out.
- **A run that failed on Windows** is recorded as failed. Claude's exit code was lost inside its job, and the log said 0.
- **A resend** from the delivery's own record alone leaves the usual copy of what went (`briefs/resent-...`).
- **The budget and usage-limit notices** aren't sent again by the next skipped run when the first may have gone.
- **Two runs that end together (Mac).** One that waits three minutes for the other leaves the alerts, the history, and the dashboard to the
  next run, and says so in the log. It used to go on beside it.
- **`BRIEF_PREP_LIMIT`**, mistyped, gives the weekly review its own 900 seconds and not the morning's 220.
- **Texting Kit.** A reply waiting to go isn't dropped for the time Kit was paused, and one that's a day old says its date. A damaged list of
  codes is said in the log and kept. `kit-textback once` beside the watcher does nothing and says so. A question Claude couldn't be started
  for leaves no temporary file.
- **`kitmail` with both apps** says when it couldn't tell which accounts are in both, since a message may be listed twice, and two listings at
  once no longer share a temporary file (Outlook alone too).
- **A replay cut short.** `kit-replay` names the steps it never got to and ends as a failure. With no brief that day, its note goes in
  `briefs/DATE-replay-note.md`, not in a brief made of nothing else.
- **`kit-replay --resend`** goes by the day the run wrote down for a text kept without a delivery job, so one you opened and saved since can
  still be sent.
- **`kit-backup restore`** that stops part-way says how many files are in, leaves them, and gives the commands to start again.
- **`kit-backup rehearse`** says apart a record that was damaged before the backup and deleted since; it no longer fails the rehearsal.
- **`kit-retention dispose`** keeps both copies when the same file is disposed of twice in a day: the second gets -2 on its name.
- **`kit-undo forget`** counts only the copies that are gone, and says what couldn't be deleted. When details are forgotten, a program still
  running keeps its copies however long it has run.
- **Team messages.** One file in the inbox that can't be read is passed over with a warning, and the rest are read. A message to several
  Kits checks every inbox before it's published, so a clash sends nothing.
- **The connector guard** logs a call's result even when its settings broke after the call was let through. The next call is still blocked.
- **`kit-permissions explain`** says which settings file isn't the right shape, where it stopped with an error.
- **An old release that wouldn't all delete** is still known as Kit's, so `kit-update` tries again.
- **Smaller ones.** An interrupted model call leaves no output file behind; `kit-delegate` records any failure of a provider as one; and
  `kit-ppmx actions` picks the same due field every time when two are used equally often.
- **PPM Express, a change answered 503** isn't sent again: a proxy may say 503 after the change was taken, and a second one would make the
  record twice. Kit says it couldn't confirm it and to check there.

### Tests
- `test_1912_guards.py` and `test_1912_guards_desks.py`: the walk, the readers, the door, and the summaries of about two dozen commands made again from
  the rows they sum. `kit_listen.py` runs a command in a throwaway Kit and says what it opened, wrote, and started.
- The tests that copy part of `shared/` copy `kit_door.py` too, and `test_small_ideas_197_desks2.py` expects cents where there are some.
- tests/test_1912_ideas.py: seven changes to a list and its amounts, each killed before and after every rename and removal and read back by
  another program; a save raced by another command; conflicts; a damaged list; a diagram's revisions in three formats; waits.
- tests/test_1912_ideas_desks.py: what a car costs to keep.
- `tests/test_1912_fixes.py`, `tests/test_1912_fixes_desks.py` (private). Changed because what it checked changed: `test_author.py` (a report for part of a
  month no longer replaces the rest without `--whole`).
- `tests/test_1912_runs.py`: each of the above against the old behaviour, with both runners (run.ps1 under PowerShell 7) and stand-ins for
  Outlook, Messages, and Claude.
- `test_1912_lows.py`: a case or more for each of these, all in throwaway Kits. `test_replay.py`'s case of a text from another day now has the
  later run's own record, since that's what the date is read from.
- `tests/test_1912_release.py`.

## [1.9.11] - 2026-12-28

Nine more additions from the list made from the two reviews of 1.9.9, and what an overnight review of the code found, each finding
checked against the code before it was fixed.

### Added
- **One source, cited three ways.** `kit-author cited` reads the reference lists in your papers and chapters and finds one source cited with
  different years, editions, or spellings. It shows each way with the files it's in and the one most of them use, and warns that another
  edition has other page numbers. You pick; no file is changed.
- **Launch day, hour by hour.** `kit-author launch "TITLE" day` lists launch day by the clock: each post, mail, and price change on your
  clock and on your readers', with the date when it's another day there. A time the clocks skip or repeat that day is said, and a launch
  that moves is worked out again. Kit posts nothing, sends nothing, and changes no price.
- **Nobody left out of the thanks.** `kit-author thanks` gathers everyone your records say helped with a book, from proofreaders to a
  library that said yes, and shows which record each name is from. Someone sent a copy with nothing back is listed apart, and you can add
  a person or leave one out. `--write` drafts the acknowledgments page for you to finish.
- **What fees took.** `kit-tradeinsights fees` sets fees against gross, by month and for each round trip, from the totals your journals
  already hold. A day whose journal gives no fees, gives an estimate, or whose figures don't go together is left out and named, with why.
- **Trades during meetings.** `kit-tradeinsights meetings` lists the trades you opened during a meeting you'd accepted, and what they made
  beside the others. A meeting you declined, answered tentative, or never answered isn't counted, and a trade with no open time, or on a
  day with no calendar, is said to be one it can't judge. Times only, never a meeting's title.
- **Amounts kept anywhere else.** `kit-privacy amounts` names every file outside money/ with an amount in it: the file, the field, and how
  many, never the amount. What a texted question or a chat could read comes first. It changes nothing.
- **A warranty about to end, with something wrong.** `kit-household claims` sets each repair that isn't done against the warranties you've
  written down, and says to claim first when one ends within 60 days. A near match is a question. It never reads a warranty's terms.
- **The wrong model for the job.** `kit-lane jobs` shows which jobs your home model did poorly by your own trials (three or more, over half
  of them poor), and where each could run instead. `kit-lane jobs move JOB --to PROFILE --yes` moves one, for personal files you name;
  `jobs back` undoes it. Only in a session. Work content is never moved, and a model that may not take personal content is never offered.
- **A day with the car spoken for.** `kit-meetload car` finds two appointments that both need the one car, the certain clashes apart from
  the ones that might be. An .ics file's own locations are read now, here and in `kit-meetload travel`.

### Fixed
- **The AI register.** `kit-airegister add` no longer replaces a register whose heading it doesn't know with an empty template: it stops,
  and nothing is changed. `set` keeps a column of your own, and the cells you didn't change, as they were.
- **The author's desk** stops on a damaged file (royalties, pace, readers, and the rest) in place of reading it as empty and saving over it.
- **A reminder ticked on the phone** stays ticked until the to-do is checked off here, so a sync stopped part-way can't lose it (Apple
  Reminders).
- **`kit-actions approve`** says an action was approved, and logs it, only once it's saved; one wrong number among them does nothing.
- **`kit-edits`** proposals keep their numbers after one is approved or dropped, so the next number you give is the one you read.
- **`kit-plugin`** looks for keys in every text file, whatever its name, and flags an environment file.
- **The backup** leaves out the texting helper's own state file, which changes while the backup reads it and failed the check.

### Tests
- `tests/test_1911_fixes.py`, `test_1911_money.py`, `test_1911_home.py`, `test_1911_books.py`. Changed because what they checked changed: `test_edits.py`
  (a proposal's number).

## [1.9.10] - 2026-12-28

Items 1 to 31 of the list made from the two reviews of 1.9.9 (27-Dec-2026): the findings of both, grouped by fix, and seven additions.

### Added
- **What an update brought for your settings, offered.** An install touches nothing in your settings, so Kit's newer ask rules and the
  reading forms that still ask first were left for you to find. `kit-permissions offer` shows the ones new since you last looked, each with
  what it changes (before and after), the command it's for, and whether that form writes. `offer --add N --yes` adds the ones you choose,
  after a copy of settings.json; `--no N` keeps a no, `--declined` shows the no's again, and nothing is offered twice. The note after an
  update points to it. Never in a scheduled run.
- **What changed for you.** `kit-whatsnew --for-you` sets the newest release against the commands you used in the month before it: what
  changed an answer first, the most used command first, and a count of the changes for commands you didn't use.
- **GitHub's runs before main.** `kit-release VERSION --try` pushes a release already cut to a branch of its own, `--jobs` says what
  GitHub's runs made of that commit, and publishing refuses while any failed or is still going (`RELEASE_JOBS_FIRST="on"` refuses unless
  all passed). 1.9.9's first push failed four jobs with main already moved.
- **The same question from two people.** `kit-answers match "..." --from NAME` notes who asked, and says when somebody else asked much the
  same this week: one answer for both, and an offer to keep it. `kit-answers twice` lists them.
- **Travel time, as holds.** `kit-meetload travel --holds` gives each drive as a hold, out and back when places.md names a Home, and marks
  one that won't fit. `--draft` writes them as a calendar file to open yourself. Kit puts nothing on a calendar.
- **The answer changed.** `kit-precedent keep-answers` keeps this month's answers; `kit-precedent answers --moved` sets a later month
  against them: each question whose answers moved, and the document that moved them.
- **Still fine, by portfolio.** `kit-ppmx still --line`: how many projects haven't moved, and the portfolio and the manager with the most
  of them. Monday's pulse carries the line.
- **The slowest twenty, and why.** `kit-commands slow --top 20` adds the three parts that cost each command most to load.
- **What a command leaves.** `kit-commands show NAME` says what's left if the command is stopped part-way: never half, half of which
  file, nothing of yours, or not known.

### Changed
- **A phone number keeps its country.** Two numbers in two countries that end in the same ten digits were one person, so a reply to one
  hid a question from the other. A number written without a country code is read as the home country's.
- **Who sent an invitation is their address.** Two people who show one name were one sender, and the second got no question.
- **A don't covers its own part of a sentence.** `kit-brieflint` passed "Don't touch the shared drive, and send the summary to the team".
- **Mistakes on purpose, counted by how each ended.** Noticed, missed, no test to run against, timed out, invalid and untried are counted
  apart and add up to the plan. A night's run gives them four hours (`mutate.py --hours`).
- **Every step of GitHub's first two jobs runs** whatever the step before it did, so one failure no longer hides the next.
- **A cache is kept out of your Kit folder's history.** The runner gives `.install/cache` an ignore file before it commits anything. What a
  history already holds stays in it.

### Fixed
Records that could be lost or doubled:
- A promise's row is changed in place, under a lock, and put back if the change can't be logged; a row with no words is shown.
- A list and its amounts are saved as one change, rolled back if the second half fails; rows that share a name keep their own amounts.
- When a trade opened: a damaged record is said, not read as empty, and two trades in one contract keep their own times.
- An update checks each file again before it replaces or restores it, keeps a file you changed, and says so. Two updates, two backups,
  or two copies of the settings made in the same second no longer share a name.
- A rollback that was cut off isn't retried once `UPDATE_UNDO` is off; parts that left no record aren't taken as working.
- `kit-backup`: the newest off-computer copy is re-checked too; an old backup that can't be removed no longer stops the copy and the
  rehearsal; `restore FILE --to` with no folder restores nothing.
- Team sync keeps a Kit's cached records when its folder wasn't read in full, and never drops one on legal hold. When this Kit's own
  history is damaged, the owner is told and the damaged file kept.
- A half-made file whose rows are whole but which ends without a line break is "can't be told", never cleared in bulk; a line from a
  folder you declared private isn't printed.

The calendar:
- An evening inside a sixteen-hour shift, an overnight shift or a block of days is no longer free. `kit-meetload roles --ahead` works.
- A series written in UTC or another zone follows that zone's clock through a daylight-saving change.
- A rule with a day of the month and a weekday means both. Parts of a rule Kit can't work out are said as not known.
- An error handed back inside the calendar's list stops the read; an event with a field that can't be read is counted as far as it goes,
  and said. A meeting is a meeting whichever copy of it is read first.
- Two visits at one hour in two places are both counted; hours after midnight go to the day they fall on.

Which one is meant:
- A to-do's number is the one you were last texted: what's due today goes under those numbers, a number said twice checks nothing else
  off, and a reminder with the same title and another date is another reminder.
- A numbered reply about something else, or a question back, doesn't settle a budget.
- One section with the words of two that were ruled on differently carries neither ruling to the consent agenda.

The runs:
- A missed run that used up its tries no longer keeps a later one from starting. A budget check that gives no answer is logged and
  said, and the run goes ahead.
- A morning begun again is timed from its last start; the morning before an evening install belongs to the old release.
- `run.ps1` reads `KEY= # note` as empty, as the Mac's runner does.

### Tests
- `tests/test_review_1910.py`: one section for each group above. `.github/scripts/listen_cost.py` times one test plain and listened to.
- The listener hears a program a test starts with a module path of its own. The Mac runner's test stands its commands up with every
  part they load. Five lines at the edge of a day have a test each.
- Changed because what they checked changed: `test_sprint_198.py` (a number's key, a sender's key, the kept list's name),
  `test_settle_199.py` (the hour of an install, the wording of the mistakes part, one line's ending), `test_review_196.py` (one row added
  to the settings table).

## [1.9.9] - 2026-12-27

### Added
- **A promise with no date.** `kit-commitments undated` lists the promises still standing that name no day, the oldest first. Each has a
  day to propose (a week after it was found, or the next working day once that has passed) and, for one you made to someone, a line
  that lets it go. `kit-commitments due ID DAY` gives one its day; it asks first, and a scheduled run can't. Kit sends nothing.
- **Who is still waiting on a quiet project.** `kit-project quiet "WORDS" --waiting` lists the people a project left with something open:
  the ones you promised something, the ones who promised you, and the ones holding a handoff of yours, by the role your records give.
  Each has what's open between you and one line on where it stands. `--write` keeps the lines as one draft; nothing is sent.
- **A role that got no hours.** `kit-meetload roles --quiet` names each role in `roles.md` with nothing on the calendar three weeks running,
  and the one evening in the next two weeks that could take it: clear, not one you've set aside, and outside the rest day. A role you
  give 0 hours is left out. Kit adds nothing to the calendar.
- **What needs what, from the diagrams too.** `kit-recovery outage` knew only what a runbook told it. It now also reads the arrows of the
  diagrams in your projects' `diagrams/` folders and the CMDB's own links (`CMDB_LINKS`, and the link columns of the newest snapshot),
  and says what it read and what it left out. `--diagram`, `--links`, `--no-diagrams` and `--no-cmdb` choose.
- **An outage, rehearsed on paper.** `kit-recovery tabletop "SERVICE"` is one packet for a tabletop: what counted on the service that week,
  whether its runbook starts anywhere and who does each step, the first-hour card, and the questions each gap puts to the table.
  `--write` drafts it. Roles only: no name is in it.
- **A runbook step with no owner.** `kit-recovery order RUNBOOK --owners` adds the steps that name no role, and the roles the runbook names
  that nobody on the team map holds.
- **Your own questions for the disagreement check.** `kit-iadrift two` and `kit-precedent answers` read eleven subjects. A line in
  `memory/context/subjects.md` adds one of yours, with the words that mark it and what marks its answer: a unit, a percentage, a number, a
  time of day, a place, or a choice ("- patch window: patch window, maintenance window: clock"). `kit-precedent answers --subjects` lists
  them all.
- **A consent agenda by section.** `kit-signoff consent --by-section`: in each document signed off by section, the sections every required
  role has approved as they are now go on the consent list, and only the rest are discussed, each with why.
- **Sections that keep coming back.** `kit-signoff part --returned`: across every sign-off by section, the sections returned most, in how
  many documents, and the reasons given, as a change to propose to the template.
- **How close was the rehearsal, and what the board asks most.** `kit-boardasks close REHEARSAL` sets the questions the board really asked of
  a design beside the ten its rehearsal wrote: had, nearly had, missed, and the rehearsed ones nobody asked. `kit-boardasks most` is the kept
  questions by theme (cost, recovery, security, running it, delivery, or your own in `memory/context/board-themes.md`) with the share each
  takes, then the words they keep coming back to and the questions asked of more than one design. No model is asked for either.
- **The board's questions, read without a paid run's question.** `kit-boardasks` is `kit-rehearse asked` under a name of its own. Claude Code
  asks before every form of `kit-rehearse`, since a rehearsal is a paid run; under this name the list is read without asking, and it
  still asks before it writes. `kit-signoff part` and `kit-commitments others` are listed the same way: they read until `--write`.
- **An open time for every trade.** The journal's table says when a trade closed. `kit-tradeinsights opens from FILE` reads when each one
  opened from the broker's own record that you saved (orders, fills, or round trips; CSV or JSON), shows what it found, and with `--write`
  keeps it beside the journals in `journal/opens.json`. A rule about entries can then be judged. Kit asks the broker nothing and places
  no orders. `opens` shows which trades have a time and from where; `opens set` and `opens drop` are yours.
- **Two rules at once, and both sides of what a rule stops.** `kit-tradeinsights rule A + B` runs two of your rules together and shows each
  alone, the two together, and what each adds to the other. Every `rule` report now ends with the winning trades the rule would have
  stopped beside the losing ones; `--stopped` lists each. A review only.
- **Rules written, rules kept.** `kit-tradeinsights rule tracked` sets `journal/rules.md` beside what each day's journal says was kept or
  broken: a rule you wrote that no journal tracks, and one the journals track that you never wrote down.
- **A day your own rules skip.** `kit-tradeinsights rule today` says whether today's weekday or conditions are ones a written rule of yours
  sits out; `--brief` is one line for the morning checklist, and nothing on any other day. It never says what to trade.
- **What you may reuse, from the record.** `kit-library covered` told what a piece is from the name of the folder it's kept in. It now asks
  the record first: the book ledger (`kit-author`) for what is in print, and any desk of your own in `.install/covered.d/` for what was
  really handed in. Each line says which decided it, and what the record holds that the library doesn't is listed too. A chapter kept
  under "published" whose book hasn't launched is yours again. `--no-record` goes by where a piece is kept alone.
- **Cited the way the course asks.** `kit-library covered "SUBJECT" --cite` gives each piece to cite its citation in the style the course's
  syllabus names (asked of the course's desk, or `--style apa|mla|chicago|harvard`, or "- style:" in `reuse.md`). It is filled from Kit's
  records; what they don't hold is left blank and marked, never guessed.
- **A week of mornings, timed.** `kit-reliability mornings` sets the mornings before a release was installed beside the mornings from it on,
  part by part (before the model, reading ahead, the model, after it), and says whether the model's part got shorter and what to try
  if it didn't. It is how 1.9.8's quicker morning is checked on your own Mac.
- **Your allow list, from evidence.** `kit-permissions evidence` sets each rule for one of Kit's commands beside what that command did when
  the tests ran it that way with every program listened to: only read, wrote its own records, wrote elsewhere, started a program that
  can send, or never seen. It lists the rules another already covers. It changes nothing: your allow list changes only on your yes.
- **Mistakes on purpose, each release.** `kit-release mistakes` puts small mistakes into what the release changed, for a set number of
  minutes, and lists the ones no test noticed; `--write` puts that list in the release's notes. Each mistake is tried first against
  the tests the release itself added and the ones that name the function it's in; a test is tried once in the unchanged copy and
  not again for every file; and how a saved file is laid out is no place for a mistake.
- **Every optional program, each night.** A nightly GitHub job takes each optional program away in turn and runs what should still work.
  The table of what Kit does without each one is kept beside the release (`tests/WITHOUT.md`).

### Changed
- **A record moves only when you're there.** 1.9.8 moved what you paid out of two lists and into a closed folder the first time either
  command ran. An update that moves where a record is kept now shows the move in a session and waits: `kit-expiry move` and `kit-lent move`
  show what would move, `--yes` moves it, and a scheduled run leaves it where it is. `kit-update --moves` lists every move still waiting.
  An amount a list still keeps stays readable there until you say yes.
- **Each job's way, and an install's, before a push.** The test runner can run the tests the way an installed Kit runs them each night
  (`--as-installed`: no repository folders), with the network taken away (`--no-network`), and only what a build changed (`--changed`).
  `.github/scripts/ways.py` runs what changed each way a release is run: the oldest and newest Python, a scheduled Mac job, an
  install, no network, and two stand-ins for Windows' text, which run the tests GitHub's Windows job runs. The release check asks
  for that round before a cut.
- **A row for every command.** The table of what each command may leave behind spoke only for commands a test made write. Every
  registered command now has rows, or a line in the registry saying it leaves nothing, or only what you name, and the listening run must
  not contradict it. `kit-commands leaves NAME` shows either.
- **Halfway stops, for every command.** 1.9.8 stopped ten commands dead before each write. The listener now watches every step of every
  run of every command and records what a stop there would find: a record missing or empty between two steps is a gap, and a test fails
  on one.
- **Records written in place that no test reaches.** `leaves.py writes` reads every place in Kit that writes a whole file at its own name.
  Each record among them is saved in one step now; a page or a copy that is made again by asking says so beside it, and Kit's checks
  fail on a new one.
- **One way to call a program, the rest.** The connector check, Outlook's script runner and the alerts call other programs through the same
  one caller as the rest of Kit, with one way to stop a program and everything it started.
- **Today, asked one way.** The to-do list's own module asked the clock for the date, so `kit-queue hygiene` printed the real day on a
  made-up one. It asks Kit's one today, and Kit's checks refuse another that doesn't.
- **Tests that copy what they need.** A test that copies one command into a throwaway Kit takes the list of that command's parts from the
  command's own imports. Two such lists went stale in 1.9.8 when a module was split.
- **The last sameness rule.** The course desk's own rule for two titles being the same has joined the shared one (`kit_same.titled`).
- **Kit's checks refuse four more things.** A test that sets a file's date from the real clock against a made-up day; a test that shows
  two things ran together by how long they took; the way of joining two dicts that Python 3.8 doesn't have; and a function that is
  kept to be called later reading a name its maker then uses for something else (the fault under "An error of a command's own").

### Fixed
- **A reader that left, on Windows.** A command whose reader has gone (`kit-x | more`, closed early) ended with one line on Windows, since
  it couldn't tell which pipe had closed. It asks the pipe itself now and ends without a word, as on the Mac.
- **Three review cases on Windows.** S05, T37 and V20 from the earlier reviews still failed there, each for a reason of its own: meetings
  with nobody in them read as time set aside, a link's target that Windows hands back with a prefix, and a log counted in bytes where
  Windows ends a line with two. Each is fixed: both of GitHub's Windows jobs show all three passing, and the list of cases known to
  fail there is empty.
- **Tests that reached for the network.** Six tests ran the scheduled runner without turning off its connection check, which asks the
  API's address whether there's a connection before every model run. Each turns it off now, or stands a `curl` of its own in front. A
  seventh let the weekly brief ask whether Kit's packages have known problems; GitHub's run heard it, where a proxy setting at this
  computer's own address had hidden the question, so `--no-network` takes proxy settings away as well. The whole suite passes with
  the network taken away (`run_tests.py --no-network`, which GitHub runs on every push).
- **A listener that slowed what it listened to.** With the network taken away each test is listened to, and every call a test made
  stopped for the listener. On GitHub the Windows runner's test ran five times slower that way, and three of its time limits failed.
  The listener stops a test only at its connections now, where the computer's `strace` can, and says which it's doing. The limits in
  both runners' tests that say "at once" are counted from how long a run takes on the computer with nothing in its way.
- **Two tests that left a server running.** The model lane's test and one of the second opinion's started their stand-in model server
  again partway through and stopped only the first, so every run left a small program behind, and a run that waits for everything a
  test started (the one with the network taken away) never ended. Each stops what it starts.
- **An error of a command's own, said twice over.** Since 1.9.8 each command gives Python a function of its own to say errors with, so
  that one whose reader has gone can end quietly. That function lost hold of the way errors were said before it. A command that failed
  with an error of its own printed "'list' object is not callable" and a traceback of Kit's in front of the real one. The real error
  was still shown under it and the exit status was right, so nothing was hidden from you. It was hidden from the tests' listener,
  which was never told that a command had crashed and wrote it down as ended well. With the listener told, the tests' 8,000 runs of
  Kit's commands held one crash it had missed: `kit-tradeinsights --month 2026-13` ended in a traceback, which its test took for a
  refusal. One more was in its notes all along, unread: `kit-commands sync` went on to write its lists from a registry with a
  mistake in it. Each says what's wrong in a sentence now. Making the table says every run that ended that way
  (`leaves.py crashes LOG` does too), so one can't sit in a log unread, and the table of what Kit does without each optional
  program was made again with the listener told: still no crash and no hang.
- **The copy kept before a rule is taken out.** `kit-permissions prune --remove N --yes` keeps your settings file as it was before it
  takes a rule out. The copy was written from the file's text, so a file Windows had saved came back with other line ends and without
  its first bytes. The copy is the file's own bytes now.
- **A 1.9.8 test that failed where Kit is installed.** `tests/test_sprint_198.py` read one of the repository's own check scripts, which an
  install doesn't have, so the nightly self-test of an installed Kit called that file failed. It leaves the one check out there, as
  the 1.9.3 test of the same script does. Nothing Kit does was affected.
- **A stopwatch in an old test.** A 1.9.2 test showed that the brief's hooks run together by timing the run, and a slow machine once took
  1.71 seconds against its limit of 1.7. The hooks show it themselves now: one that finds another still going says so, and the one
  that asked to run alone counts who else is. The test of the lanes beneath them goes by each task's own times in the same way.

### Mistakes on purpose

32 small mistakes put into the lines changed since v1.9.8, one at a time, for 30 minutes: a test noticed 22. 647 more weren't tried in the time.

No test noticed these 11: either the line doesn't matter, or nothing checks what it does.

- `shared/bin/kit-depradar` line 344: False became True (`kit_save.text(out / "dependency-radar.json", json.dumps(res, indent=1, ensure_ascii=False) + "\n")`)
- `shared/bin/kit-inplace` line 1066: 1 became 2 (`kit_save.text(out, page.replace("</h1>", "</h1>" + info, 1))`)
- `shared/bin/kit-plugin` line 257: True became False (`kit_save.text(bp, json.dumps(builds, indent=2, sort_keys=True) + "\n")`)
- `shared/bin/kit-ppmx` line 258: <= became < (`print(f"  note: the token expires {'today' if expires <= kit_day.today() else 'within two weeks'}; "`)
- `shared/bin/kit-publish` line 496: 30 became 31 (`body = {"as_of": kit_day.today().isoformat(), "topics": topics[:30]}`)
- `shared/bin/kit-tasks` line 195: 0 became 1 (`days = [first.date() + dt.timedelta(days=i) for i in range(max(0, (kit_day.today() - first.date()).d`)
- `shared/bin/kit-touch` line 376: == became != (`done = day < today() or (day == today() and (kit_day.made_up()`)
- `shared/deliver.py` line 624: or became and (`if job.get("test") or json.loads(p.read_text(encoding="utf-8")).get("date") != kit_day.today().isofo`)
- `shared/doctor.py` line 413: 2 became 3 (`recent = [l for l in lines if l[:10] >= (kit_day.today() - dt.timedelta(days=2)).isoformat()]`)
- `shared/kit_archmore.py` line 468: 0 became 1 (`name = pathlib.Path(argv[0]).stem`): no test names this file
- `shared/kit_calcache.py` line 138: or became and (`day = day or kit_day.today()`)

## [1.9.8] - 2026-12-26

### Added
- **The new reading commands, without asking, on your yes.** The registry now says which forms of a command only read (`reads`), and a
  test runs each one and fails if it writes anything of yours. `kit-permissions reading` lists the ones your allow list doesn't cover
  yet, and `reading --add 1,4 --yes` (or `--add-all --yes`) adds the ones you choose, after a copy of `settings.json` is kept. An install
  adds none: it says how many would still ask, and where the list is. A scheduled run can't add one.
- **A quicker morning.** A section of the brief that read nothing that has changed since its last run keeps its answer for the day
  (`BRIEF_REUSE`; `kit-briefprep reuse` shows which, and why one was read again). The calendar and the inbox are read by the runner before
  the model starts, both at once, with a copy from the night's run to fall back on, and the brief says when each part was read
  (`BRIEF_AHEAD`, `AHEAD_SECONDS`; `kit-briefprep reads`). A calendar that answers this morning wins over the night's copy.
- **A promise you made for someone else.** `kit-commitments others` finds lines in your sent mail such as "Sam will send it Friday",
  says whether Sam was on the message or copied, and proposes telling them, by role and never by name.
- **The project that went quiet.** `kit-project quiet "WORDS"`: where it stood, its last document and status note, what was still
  waiting (to-dos, handoffs, promises), and its last decision, when a message brings back something from months ago.
- **Reported fine, and nothing moved.** `kit-ppmx still`: projects whose status, progress, and dates haven't changed for weeks, set
  beside your own folder, to-dos, and tickets for the same weeks. From the saved pulse snapshots; it reads PPM Express no more than
  the pulse already did.
- **Hours by role.** `kit-meetload roles` counts the calendar's hours by the roles you name in `memory/context/roles.md`, each against
  its own target, with the one thing that could move from the role furthest over.
- **Does the runbook start anywhere?** `kit-recovery order RUNBOOK` reads each step for what it brings up and what it only uses: a step
  that needs something a later step brings up, a system nothing brings up, a system nobody named, and the first step that could really
  be first. `kit-recovery outage "SERVICE"` takes a service away for a week and lists the go-lives, rehearsals, demos, to-dos, and
  dated lines in your projects' documents that counted on it, or on something that needs it.
- **Two documents that disagree.** `kit-iadrift two FIRST SECOND` sets any two documents side by side: the recovery targets, support
  hours, regions, retention, and backups both state, each with its passage, and which they state differently. `kit-precedent answers`
  does the same across the library: the questions two of your documents answer differently, each answer with the documents that give
  it. Ninety days and three months are one answer; a value the sentence rejects, or gives as how it used to be, isn't counted.
- **What you've already written about it.** `kit-library covered "SUBJECT" --for assignment|chapter|sermon`: the library's search,
  sorted into yours to reuse, to cite (in print, handed in once, or someone else's), and written for work, by where each piece is kept.
  `memory/context/reuse.md` takes your own words for each kind.
- **What the rule would have done.** `kit-tradeinsights rule "no trades after 12:30"` (or a rule by its number in `journal/rules.md`) runs
  one of your own rules over past journal days: the trades it would have left alone, the ones it would have stopped and what they made
  or lost, and the ones it can't judge because the journal has no open time, size, setup, or price for them. It reviews what happened
  and suggests nothing.
- **Accept part of it.** `kit-signoff part PROJECT FILE --by ROLE --approve "SECTION" --return "SECTION" --why "..."` rules on a document
  by section, each noted with the SHA-256 of its own words. Given the next version, it shows what still stands word for word, which
  returned sections changed and which didn't, and which approved ones changed; `--carry` records the approvals that hold.
- **What the review board will ask.** `kit-rehearse asked` keeps the questions your board has really asked, each with the name and
  commonest words of the design it was asked of. A rehearsal of a design like one of them is given the closest twelve as a source,
  and says how many it used. Kept in the library, never in Kit's folder.
- `kit-commands leaves [NAME]`: what each command leaves behind if it's stopped part-way, from a run of the whole test suite with
  every program of Kit's listened to.
- What to carry tomorrow is in the evening wrap on the days there's something to take (`WRAP_CARRY`).

### Changed
- **Prices behind the closed folder.** What you paid for a renewal, and what a store owes you back, were kept beside the lists, where a
  chat can read them. They're in `money/amounts.json` now, which texts and chats can't read; the lists keep everything else. The first
  run of `kit-expiry` or `kit-lent` moves them and says so once.
- A machine's note in `kit-homelab` refuses anything shaped like a key, a token, or a password, as a model trial's note already did.
- **One answer to "are these the same thing?"** Texts, vehicle notes, bookings, and invitations are told apart by one module, first by a
  thing's own number, then by time, people, and place, and the screens that join two things now say why.
- **One way to call another program**, with one time limit and one idea of a bad answer, for the morning's reads, the calendar cache,
  the evening wrap, leave, and the night's checks. An install counts the reading forms by asking `kit-permissions` as a command.
- Parts that were inside large command files are modules of their own: `kit-vendors`, `kit-meetload`, the Outlook reader, and
  `kit-reliability`. Five long functions were taken apart, each proved against the old one on thousands of invented inputs: the print
  check, the credit report reader, `kit-team`, and the update from a zip among them. No shared module loads `kit-meetload` or
  `kit-timeoff` as if it were a module any more.

### Fixed
- **Records written in place.** A run of every test with each of Kit's programs listened to found records that were written over
  themselves, so a stop in the middle left half a file: the principles ledger and its page, the quality lessons, a peer lesson and its
  index, the ledger of texts sent, the pause marker, the retention report, and the brief's record of what each section said last.
  Each is now written beside itself and swapped in one step. `tests/halfway.py` stops a command dead before each of its writes and
  checks that every record is the old one or the new one.
- **A reader that leaves early.** Every command ended with a traceback when what it was piped into stopped reading
  (`kit-commands list | head -1`). A command whose reader has gone now ends quietly, with nothing on the screen.
- **The settings page opens sooner.** To show what each brief section keeps, it read every shared module once for each command that
  loads it. Each file is read once for each version of it, and a command's answer is kept while none of its files has changed: on
  Python 3.8 the page took nine seconds to open and takes under four, and under half a second each time after. `kit-commands needs`
  and `kit-commands cost` are quicker the same way.
- `kit-iadrift`, `kit-refarch conform`, and `kit-recovery` skipped a target in a short table row ("RTO | 8 hours"), and took a value
  the sentence rejects ("rather than an RPO of 1 hour") or gives as the past ("the RTO was 4 hours in the first draft") for the
  design's own.
- The print check stopped with a traceback for a hardcover at a size KDP doesn't know when the page count was out of range.
- `kit-publish` and six other places passed a count to `re.split` by position, which newer Pythons warn about on every run. Kit's
  checks refuse a new one.
- A test of 1.9.6's (a missed run started by hand) set a file's date from the real clock against a made-up day, and has failed since
  the morning of 26-Dec-2026. It uses a fixed date.

### Tests
- **Do the tests notice?** `.github/scripts/mutate.py` puts one small mistake at a time into a copy of Kit (an `==` for `!=`, an `or`
  for `and`, a 2 for 3) and lists the ones no test fails on. `tests/test_notice_198.py` holds the checks written for the ones that
  mattered, and `tests/MUTATIONS.md` keeps the runs and the ones left as harmless.
- **When something optional is missing.** `.github/scripts/without.py` takes each optional program off the PATH in turn (pdftotext,
  git, zip, sqlite3, and the rest), runs the tests that name it, and reports any program of Kit's that ended in a traceback.
- **What a failure may leave.** `.github/scripts/leaves.py` listens to every program of Kit's through a run of the tests and writes
  the table `kit-commands leaves` reads.

## [1.9.7] - 2026-12-25

### Fixed
The 1.9.6 review's findings that are in the public Kit. Each has a case in `tests/test_review_196.py`, and each case is also tried in the
neighboring commands that do the same job (`tests/review-beside.json`): the review found eleven fixes that had skipped a neighbor.
- **A number means the list you saw.** `todo done 3`, a texted "done 3", and every other numbered choice go by the list that was last
  shown, and are refused when it has changed since. A sprint item keeps its roadmap beside its title.
- **A meeting on the second Tuesday** was read as the same date each month from a calendar file. Calendar files and Outlook share one set
  of rules for repeating meetings, and a rule Kit doesn't know is named, not guessed.
- Two meetings are the same only by the calendar's own number, or by title, start, end, and organizer, so the longer of two no longer
  disappears. Invitations with one title from different organizers are counted apart, and a row says how many dates it stands for.
- A calendar that answers with an error page, or not at all, gives the same plain message as a command that failed.
- Clearing leftovers held nothing back: a file newer than the one it was left for is now kept and named, with the lines only it has.
- A missed run that couldn't be started is tried again (three times, ten minutes apart) while it's still of use, and a run that has ended
  no longer blocks one. One function says whether a run is going, ended, or can't be told, and every caller asks it.
- Updates: a going-back that fails is said, and finished by the next run. A record saved while formats were being converted was lost; each
  file is looked at again just before it's written. Stopping an update undoes it, and a power loss leaves a mark the next command finds.
- The to-do list could wait forever with no message. Its lock has a limit, and says what it's waiting for after two seconds.
- **One setting, read one way.** 96 readers of Kit's settings in 90 files went by slightly different rules for quotes, notes, and a line
  given twice. They go through one reader now, on the Mac and on Windows, and Kit's checks refuse a new one.
- Texts: a person's SMS and iMessage conversations are put together before Kit looks for your reply, so one you answered isn't listed as
  waiting; a matching number counts as an answer only when the line is about your question.
- A quoted `1,200` in a CSV file stays whole. Two people's call sheets can't share a file. Two notes with the same words get their own
  numbers. A section's name has to match as a whole word to count as read. A time is rounded before it's split into hours and minutes.
- **An allow rule let through more than it said.** `kit-handoffs ID brief` put the ID first, so its rule matched any handoff command
  ending in "brief". The page is also `kit-handoffs brief-for ID`, the old rule is taken out at install, and a release refuses any rule
  with a wildcard before its end.
- `kit-commands handbook` no longer offers a move that would save nothing, and a stale line in the handbook's index is said and rewritten.
- `kit-library index` stopped with a traceback at one file whose name had bytes that aren't text (a file from an older system, on a disk
  that keeps such names). That file is left out and named, and the rest are read.
- On Windows a lock never said which program had it. Windows lets nobody else read the part of a file that's locked, and the holder's
  name was in that part; what's locked there is now one byte far past the name. A wait with a second left says "1 second".
- `kit-library` read a text file saved on Windows, whose lines end differently, with its runs of blank lines left in. It reads as the same
  text on every system.
- `kit-selftest moved`, new in this release, showed only the end of an old path that had a space in it, could take this Kit's own folder
  for an old one, and with `--from` missed a settings line when the old folder's name had an accented letter. A path is read whole;
  the settings file and scheduled jobs are read the way they spell their own text; Windows paths are read; a link on the web isn't a folder.
- GitHub's Windows job counted only the last test file of one of its steps (the step has been that way since 1.9.3), so four cases
  from the earlier reviews fail on Windows and nobody saw: `S05`, `T37`, `V10`, and `V20`. Every file of that step counts now. The
  four aren't fixed yet: `tests/review_cases.py` names them, they still run there and show as open, and anything else that fails
  there fails the job. This release's own step stopped at its first failing file; it runs all eleven and names each that failed.

### Changed
Parts that many commands had each written for themselves are now written once.
- One set of command-line helpers and one "today" (60 copies of today, 44 of reading an option, and 14 of reading a flag are gone). A
  flag given twice is taken once.
- One lock, with a limit and a message, for the to-do list, the records, the library's index, and the cost ledger.
- One check before anything private is printed or texted. A hook's `Text:` line in the evening wrap that says why (a diagnosis) or where
  (a room, an address), or carries a long number, is kept out of the text and named on the wrap's page.
- **Closed folders are held shut in code.** One function answers whether a folder is closed to texts, chats, or other models, and the
  readers ask it. A link into a closed folder is closed where it leads, and other capitals in a folder's name don't open it.
- Reading a file says what happened: missing, empty, damaged, or not yours to read, each in plain words, with the file left as it was.
  `kit-dates`, `kit-expiry`, and `kit-touch` keep their records the way the other desks do, readable only by you. A file saved on
  Windows with a mark at its start reads the same as one without.
- `kit-library` comes apart: reading text out of files and searching are modules other commands can call, as `kit-cost`'s sums now
  are. `kit-author` and `kit-vendors` each lose a part to a module of its own, and how a line is said aloud is one module.
- **Layers that point one way.** Kit's shared modules load only what's below them, and Kit's checks fail on a loop, on a bottom-layer
  module that reaches up, or on a module that loads a command as if it were one.
- A document with the same heading twice says which one ("Applicant (2nd)"), and a section's second table says so.

### Added
- **Named places on the internet.** `kit-privacy places` is every address Kit's own code may reach, on one list: the few public
  services it names, your own network, the addresses in your settings, and the ones you allow. A request to any other stops and gives the
  line that would allow it.
- **What it was doing when it stopped answering.** A command that passes its usual time saves what it was waiting on in
  `.install/logs/stuck/`, and says so in a session. It never stops the command.
- **Finish what was stopped.** `kit-tasks stopped` is every job of Kit's that ended halfway, in any desk: what it had done, what's left,
  and the command that finishes it or puts it back.
- `kit-settings changed`: each setting that isn't as Kit ships it, since when, and why (`kit-settings why KEY "REASON"`), and the settings
  nothing reads any more. `kit-library asks`: questions you save with the document each should find, tried at every index.
- **Your day.** `todo --for WORDS` (the open items that name the file in front of you), `todo same A B` (one chore, two reminders),
  `todo plan N` (a short plan and a long one, and where to stop), and `todo anywhere` (what's safe on a borrowed computer).
  `kit-meetload back` (the two meetings that would give a full day the most time back), `evening` (an evening you've set aside),
  `routine` (try a change to a recurring day), and `waitlist` (who'd take an earlier slot). `kit-meetprep where` (a room or a link that
  changed), `aim` (the one thing you need from a meeting), and `twice` (someone you'll see twice in a week). `kit-errands carry` is
  what to carry tomorrow, gathered the evening before.
- **People and messages.** `kit-awaiting agenda` (what's waiting on each person); a nudge is held while their automatic reply says
  they're away. `kit-touch hears` (how each person likes to hear scheduling, urgent news, and reviews). `kit-threads no` (what you said
  no to, shown when it comes back in new words). `kit-timeoff handed` (a stand-in who hasn't said yes). `kit-dates use` (was the reminder
  any use; two alike move its lead time). `kit-cooloff dates` finds "Tuesday the 14th" when the 14th is a Monday, and a date a draft looks
  ahead to that has passed; the draft check says the same before a reply opens.
- **Architecture.** `kit-holes quiet` (what the old system did that the requirements never mention), `kit-diaglint env` (a test label on
  a production drawing), `kit-vendors rests` (two options, one supplier), `kit-facts rests` (the number everything rests on),
  `kit-recovery card` (the first hour of an outage, on a page), `kit-trace --untested` (requirements nobody tested), `kit-exceptions
  normal` (the exception that became normal), `kit-depradar --decade` (a design in ten years), `kit-onepager cfo` (say it to the CFO),
  `kit-rehearse practice` (a practice round for a new architect), and `kit-decisions unclear` (a decision, or a suggestion?).
- **Projects.** `kit-answers faq` (before they ask twice), `kit-lifecycle reports` (does anyone use this report?), `kit-handoffs ID
  reopened` and `missed` (what the handoff left out), `kit-project alias` and `slipped` (one project's many names; what always slips to
  the next phase), `kit-quality ask` (one question for feedback, by kind of deliverable), `kit-decision-journal closed` (what a
  decision closed off, and what going back would cost), and `kit-meetprep unreviewed` (a milestone with no design review booked).
- **Kit itself.** `kit-commands meet` (one command a week you haven't met), `firstmonth` and `verdict` (a new command's first month, then
  your verdict), and `word` (try a new word across Kit's help). `kit-release sure` (how sure is this release, by what you do with Kit),
  `kit-backup behind` (what the backup hasn't got yet), `kit-selftest moved` (what still points at the old place after a move),
  `kit-version python` (a day to stop supporting Python 3.8, and what it would gain), `kit-lane sent` (what went to the home model:
  names and sizes), and `kit-approvals told` (one decision as a text, as JSON, on the page, and out loud, from the same words).
- **Books and reading.** `kit-author sample` (does an excerpt stand alone), `corrections` (which edition has each correction, and an
  errata slip), `places` (copies at home, on consignment, and at events, against the ledger), `front` (the title page, spine, edition
  line, and catalog sheet against each other), `waste` (what printing wasted), `rows` ("the third row" of a table that has changed),
  `openings` (every chapter's first sentence, side by side), `mentions` (what saved reviews praise and miss), `posts` (six posts from a
  chapter, drafted, never posted), `concerns TITLE rank` (where readers' comments pile up), and `leans` (the stretches of a draft that
  rest on one source). `kit-readtime pace` is your real reading pace, from readings you timed.
- **Money.** `kit-tradeinsights passed` (the trade you didn't take), `size` (does your size follow your rules), and `near` (the rule you
  almost broke): reviews of what you did, none of which suggests a trade. `kit-expiry lumps` (a year of income that comes in lumps,
  over the year's dated bills) and `benefits` (what runs out this year unused), both kept in `money/`, which is closed to texts and
  chats. `kit-lent owed` (the refund that never came).
- **The house.** `kit-household repair` (ready for a repair visit), `finish` (which paint was it), `room` (a furnished room, handed
  over), `ready` (when can we use the room), `storm` (before a storm, from what you own), `seller` (what the last owner knew), `manual`
  (manuals and warranties, and a missing serial number), `leaving` (the order of things around a flight), `turn` (whose turn is it;
  only the last time is kept), and `album` (where a scanned photo came from). `kit-lent returns by` (returns by carrier, with the
  labels to print) and `terms` (what went with a loan, looked at again when it's back). `kit-errands around` (errands around a
  delivery window). `kit-meals guests` (dinner for who's coming, in the sizes the store sells). `kit-expiry trip` (papers still good
  on the day you return). `kit-pdfdiff form` (this form and last year's). `kit-homelab draw` (power, heat, and noise against the room's
  circuit) and `trial` (a model for the job, by your own trials).
- Tests that break things on purpose: every desk's records damaged, emptied, and saved to a full disk (`tests/brokenfiles.py`); awkward
  documents; questions the library's search has to keep answering; and every shared module loaded with nothing else around it.

## [1.9.6] - 2026-12-25

### Added
- **Three questions a day, not all of them.** `kit-approvals three` is the three most useful: what's stopped until you answer, then what
  others wait on. They stay the same all day, and one you pass over three days running lets the next one in. A brief asks these on its one
  line, with a work one counted and never named (`ASK_A_DAY`; 0 is the count, as before).
- `kit-wrap first "WHAT" --open FILE`: the one thing you'll need first tomorrow, on top of the next working day's brief. Never in a text.
- `kit-memo said "..."`: a minute after a meeting, what you told someone you'd do. A promise needs your yes and a date
  (`kit-memo promises`).
- `kit-touch unanswered`: who asked you something by text and hasn't heard back, by name and days, never a word of it. It reads the Mac's own
  Messages, and only when you've allowed that. `kit-touch cue NAME --ask "..."` is a page for one phone call that clears itself; it
  refuses an account or card number.
- `kit-meetprep purpose`: invitations that don't say why, with a note to each organizer drafted.
- `kit-golive turnback`: each step of a runbook with no way back, the decision before it, and what turning back there takes.
  `kit-golive watch`: the sign that a change worked, who looks for it, and when; one nobody answered for is said.
- `kit-questions sections`: which parts of a design can't be finished yet, and whose answer each waits for.
- `kit-facts source DOC`: the file and the date each figure came from, the ones a newer source disagrees with, and the ones with none.
- `kit-author questions` ties a reading group's questions to their passages, and says which chapters have none and which question gives away
  the ending. `kit-author promise` finds the chapter that keeps each promise on the back cover.
- `kit-tradeinsights hours`: your trades by half hour and weekday, and the stretch that costs you the most.

## [1.9.5] - 2026-12-25

### Added
- **An update that turns out bad undoes itself.** The first morning or weekly run after `kit-update --files` is looked at: when three parts
  that worked before it fail, the version before is put back and you're told. One or two are only said, and it never goes back when that
  would lose sight of a record. A run the network or a limit stopped is no judge. `UPDATE_UNDO`; `kit-update --first-run`.
- **A run that never began.** When the Mac was off at its time, the to-do sync starts it ten minutes after it's noticed, once a day, while
  it's still of use (`kit-tasks missed`; `RUN_MISSED`, `RUN_USEFUL`). `kit-tasks life` is one run from due to done.
- `kit-permissions tidy` reads your allow list over: rules another one already covers, rules for a command that's gone, and many that one
  could stand for, with what that one would also let through. It can't change a rule.
- `kit-commands examples` holds every command in the manuals against the command itself, and nothing is run. It found two; Kit's tests run it.
- `kit-commands slow` times what each command does before it can answer `--help`, and says which got slower.
- `kit-storage leftovers`: files a stopped program left half made, which of them are whole, and a way to save one.
- `kit-facts mine`: what Kit has noted about you, the oldest first, to fix or cross out.
- `kit-sections unread`: the sections that keep speaking with no sign you used them.
- `kit-threads unanswered`: a request of yours with several parts, and which are still open after the replies.

### Changed
- **KIT.md is 27 KB, from 68.** It's read in every session. What belongs to one kind of work is on its own page in `desks/`, word for word,
  and KIT.md keeps an index of them. `kit-commands handbook` does the same for a KIT.md of your own, shown first. No unattended run may
  change a page.
- One reader for the calendar (`kit_calread`): seven commands each went their own way, and a calendar that couldn't be read could look like a
  day with nothing on it. A texted "kit today" now says it couldn't read it.
- `kit-meetload` is 400 lines shorter: reading the calendar and comparing two versions of a week are files of their own.

## [1.9.4] - 2026-12-25

### Added
- **`kit-release check`** tries what's committed the way GitHub does, in a clean copy, before anything is pushed: the checks, the PPM Express
  server by itself, and every test on this Python, on 3.8, and as Windows reads text. What can't be tried is said, never counted as passed.
  `kit-release VERSION --check --publish` is the whole release in one command, and nothing is cut when it doesn't pass.
- `kit-cmdb domains from FILE --check` shows which column is read as what, and takes nothing in.

### Fixed
- **Meetings and time.** `gap` never offers time inside the longer of two meetings that start together; `fit` counts firm work that has no
  opening yet before it offers one; `[needs pen]` isn't met by a pencil. A quorum yes for one of two boards at the same hour counts for
  neither, and a calendar whose entries can't be read is said, never shown as an empty day. `fit` and `projects` answer in JSON when empty.
- **People.** Somebody's own name comes before anybody's alias, and two people can't share one. A topic kept from someone waits when they're
  invited as "Blue, Casey", by an address, or by an alias, and when an invitation doesn't say who somebody is.
- **What was sent.** A retry can't write in the receipt of a run that began meanwhile, and a side that was offered nothing starts no timer.
- **Runs.** Following a run shows each new step once and none from an earlier run; stopping one lists only what it changed. Each run's costs
  go to that run, its sections never add up to more than it cost, and a section with no heading is named by its file, never by what it says.
- **Logs.** A line that comes in while a log is rotated isn't lost, and one that couldn't be is named, with exit 1.
- **Documents.** An approval with no SHA-256 counts for nothing, everywhere it's shown; one signed as version 1 is found though its name has
  no version. `kit-glossary page` leaves a page it didn't write, or that you changed, and takes its own away when no term is left.
- **Architecture.** Two services with one name are both compared; a use before a standard's date goes to the version of that day; "5minutes"
  isn't five months; a list with two columns of one name is refused; and what a box says is its site comes before a place in its own name.
- **Reading and books.** Two messages with one subject on one day are two; one half-made into a to-do is finished, not refused; and names in
  any alphabet are told apart in the complimentary-copy list.
- The first date in a sentence is the first, however it's written. Saving a file never takes away another program's. The PPM Express server
  answers though its audit log is full. The privacy map looks at every branch. The extension check isn't satisfied by a local of the same name.
- A support example with nothing left to compare says it can't tell, and the saved zip is read back and checked once more.
- A review's case that doesn't exist is an error, not a pass.

## [1.9.3] - 2026-12-24

### Added
- **`kit`**, one word for every command: `kit dates`, `kit quarter goal`, `kit find runbook`, Tab completion for zsh, bash, and PowerShell,
  and `kit --json NAME` for any answer as JSON.
- **`kit-undo session`** puts back all that one conversation changed, or with `--run` one scheduled run.
- **Runs that share nothing go together.** A run used to wait for any other. `run-shares` says what each writes, and only two that write the
  same thing take turns. `kit-tasks follow` shows a run's steps as they finish; `kit-tasks stop` ends one and all it started.
- **`kit-logs`**: a size limit for every log, with two compressed copies kept; a line when one grows fast; the errors commands went on from
  without a word; and `quiet`, which folds a program's repeated lines to a count.
- **`kit-upgrades`**: a check the first day macOS, Python, or Claude Code is new; which Python the scheduled runs use; and the optional
  packages, now listed with versions and checksums in `packages.txt` and looked up each week for known security problems.
- **`kit-formats`**: numbered changes to the shape of Kit's records, each able to run backward, done by an update and undone before going back.
- **`kit-cost sections`**: about what each part of the brief costs, with the setting that turns it off.
- **`kit-library outbox`**, and a line in the brief when a finished document hasn't arrived in a day.
- **A day and an inbox.** `kit-meetload gap --with "laptop, printer"` offers only what the tools at hand can do, and `projects` shows a day of
  three projects at most, with what that puts off. `kit-triage read` counts what only has to be read, in minutes, and moves one to your list
  when it turns out to want something.
- **Architecture.** `kit-diaglint arrows` (no purpose, direction, or interface named), `kit-cmdb owners` (services that changed hands, and the
  documents that still name who had them), `kit-roadmap basis` and `finished` (what each estimate rests on), `kit-lifecycle used` and `unused`
  (a standard's first real use), and `kit-glossary page` (only the terms one draft uses).
- **Books and the house.** `kit-author signatures` (blank pages and left-hand chapter openings at each trim) and `courtesy` (complimentary
  copies, with a second one to the same person stopped); `kit-lent returns` (the last day, the box, the receipt, the refund); `kit-meals
  opened` (the meals that use an opened package come first).
- **Kit itself.** `kit-logs waits` (which commands waited for another, and how long), `kit-commands cost` (what a command takes to keep), and
  `tests/review_cases.py`: every finding of a code review as a case that can be run again, and the ones with none.
- The overnight self-test says how much of a long run was sleep, or waiting.

### Changed
- One reader for dates, one for Markdown tables, one way to save a file, and one list of closed folders, where there were about thirty,
  thirteen, forty, and four. A bar inside a table cell no longer splits it, "next Friday" is the one in next week everywhere, and 29
  February finds its next leap year.
- Every command takes `help`, and stops at an option it doesn't have. Ten used to pass over one and go ahead, `kit-pause` among them.
- The brief's sections that usually take longest start first.
- Going back to an older Kit is compared in a second, not twelve.
- GitHub's checks run on Python 3.8 and 3.15 too, in the surroundings of a scheduled job on macOS, with a code checker (Ruff), a speed
  limit against the release before, pinned build steps, and a monthly map of what no test reaches.

### Fixed
- **Second review.** `kit --json` runs a command once, whatever it answers. `--help` anywhere on a command's line is only a question, and
  `kit-pause` changes nothing over an option it doesn't have.
- **PPM Express.** The command a list prints names the list and the proposal's own mark, so another one is never sent in its place; two
  applies at once send one; and what was made is kept where undo can't take it back, so it isn't made twice.
- **An update** never takes a file it couldn't read for one the release dropped, keeps an edit made while it's going, looks at the whole
  backup before it turns a record back, and says INCOMPLETE (exit 3) when the records didn't all change shape. A change of shape that was cut
  off is put back before it's tried again.
- **A message that never went** isn't written over when its file can't be read for a moment.
- **`kit-tasks stop`** checks that the program a lock names is really the run.
- **Undo, all or none.** Every copy is looked at before the first file is touched. The number you saw with `show` is the one `--yes` does, and a
  write by another program is told from Kit's own as each file is closed.
- **`kit-retention sweep`** gives each list it shows a name (`--plan`), and no hold can be put on or lifted while it works.
- **A support example** replaces numbers with a decimal point whole, and a name that's also a small word, like Will.
- An edited offline page stays yours however often the folder is made or removed, and a new record never gets a dropped one's number.
- **Undo** puts back only what Kit wrote. A change another program or you made after Kit's, or in between, is left alone and named (`--anyway`
  puts it back too). `--yes` does the change you were shown, even when there's a newer one, and texts sent never get into undo's copies or
  the backup.
- **Going back from an update** checks every saved copy first and stops whole when one is missing or damaged; a link it made is taken away
  again; a file you changed is never lost to a second `.new`, and a program or picture you changed is in the plan too.
- **Clearing old records** respects a project's hold, stops when the holds can't be read, and does only what you were shown.
- **A number is the one printed beside a row.** About twenty commands took "2" as the second in the list, so once one was dropped it was
  another row.
- **What was sent.** A retry can't change another run's receipt, an interrupted one leaves one job and not two, a queue timer starts only for a
  proposal that arrived, a sent text isn't lost when its log is busy, and two items that differ only in punctuation are two.
- **Approvals.** One counts only for the file as it is now, and never when the document or the reviewer's scores can't be read.
- **Your time.** `gap` never offers time inside a meeting or part of a stretch a task needs whole; `fit` gives each hour once; errands are
  matched to the opening they fit; a calendar that can't be read is said, never shown as a free day; a chain of close starts is all listed;
  one confirmation covers one meeting.
- **People.** A call is credited to a whole name, never part of one; a topic kept from someone is kept back when they're in the meeting; and
  work and personal topics for one person are both shown, apart.
- **Imports.** A list of domains is read by its headings, checked whole, and saved once or not at all; a diagram's place that the inventory
  doesn't know is named; a book sold twice in one line is counted together.
- **A support example** never holds a name or a value you typed, says so when it can't make one up, shrinks every list, and matches only the
  same failure. The extension check isn't satisfied by a guard somewhere else, and the privacy map says when it couldn't look.
- Making the offline folder again keeps what you put in it.
- On Windows, a file with symbols or accented letters was garbled when Kit saved it again. Everything is read and written as UTF-8 now, and a
  check stops a new one that doesn't say so.
- The standalone PPM Express server starts again without the rest of Kit beside it, and takes in a request before it refuses it, so the answer
  always arrives on Windows. On Python 3.8 a damaged backup is reported.
- Kit's own checks look at files not committed yet, too.
- Nine commands never found Kit's shared code as they started, so what they changed couldn't be undone (`kit-permissions`, `kit-settings`,
  `kit-cost`, and `kit-update` among them).
- `kit-printpatch print` and one line of `kit-sysprofile` needed a newer Python than the 3.8 Kit promises; a check now looks for such calls.
- 110 places that caught every error and said nothing now leave a line; a check keeps new ones out, and lists kept in two places.

## [1.9.2] - 2026-12-24

### Added
- **Several things at once.** The brief's sections and your brief hooks run side by side (PARALLEL: half the cores, 2 to 4, and 2 on
  battery), and still appear in the same order. A hook with `# kit-alone` runs by itself. `kit-tasks` shows what's running now, runs several
  commands you already allow together, says which runs waited for others, and names what runs often and says nothing.
- **Inbox and answers.** `kit-triage zero` (a sitting at a time) and `later` (a thread that comes back when a person replies, a file
  arrives, or a day comes); `kit-answers keep` and `match` (answers you've reviewed, with a date to check them again); `kit-threads` (one
  decision asked about in several conversations); `kit-cooloff promises` (two drafts that promise different things).
- **The longer view.** `kit-quarter` (goals and real hours on one page) and `kit-wins goal` (a role's requirements against your work).
- **Books.** `kit-author ripple` (what an edit touches), `concerns` (what several readers tripped on), `outreach` (pitches, drafted), and
  `index` (each entry against the proof).
- **Going live.** `kit-golive`: a checklist from the design, runbooks their systems have left behind, a tabletop exercise, a cutover clock
  with the last safe moment to turn back, and shared maintenance windows. `kit-incidents`: one timeline, and lessons taken back to designs.
- **Architecture.** `kit-interface compare`; `kit-diaglint single` and `flows`; `kit-cmdb diagram` and `domains`; `kit-comments forecast`;
  `kit-exceptions forecast`; `kit-precedent assume`; `kit-revisit superseded` and `assumptions`; `kit-techdebt interest`; `kit-roadmap
  estimates`; `kit-lifecycle standards` and `retire`; `kit-teammap duties` and `skills`; `kit-reportcard calibrate`.
- **Kit itself.** `kit-sync-doctor loops`, `kit-retention sweep`, `kit-commands desk`, `kit-sandbox bundle --smallest`, `kit-project pack`.

### Changed
- The model is told to read independent things together, not one after another.
- New folders `quarter/`, `career/`, `threads/`, and `papers/` are closed to texted questions, chats, and other models.

### Fixed
- The health check and the dashboard each spent about half a minute of every morning compiling the same permission patterns again.
- A run waiting for quiet hours to end before it sent its text kept the run lock, so the next scheduled run was skipped. It lets go first.
- Five brief sections added in 1.9.0 and 1.9.1 never ran, because the brief kept a second list of its own. There's one list now.
- `kit-library` could wait ten minutes for the library app; it stops after three and keeps the document for the next try.
- Two runs writing one file at the same moment could collide on its temporary name.
- With no connectors to check, the brief called the connector check failed.
- One of Kit's tests failed only when launchd ran it.

## [1.9.1] - 2026-12-22

### Added
- **Your day.** `kit-meetload lighter`: when you ask for a lighter day, the appointments that have to stay, and the simple work grouped.
  `kit-meetload worth`: one word after a recurring meeting, and each quarter the ones that aren't earning their hour. `kit-offline`: a
  day's details and the files you pick, to carry with no connection.
- **People.** `kit-touch intro` asks both sides before an introduction; `kit-touch thanks` is who to thank this week; `kit-handoffs ID
  brief` says what done looks like, by when, and what they may decide alone; `kit-lent` keeps what's lent and borrowed. All drafts.
- **The house.** `kit-meals`: the week's meals against the evenings you're out, and one list by aisle. `kit-household`: the sitter sheet,
  the shutoffs, parts by device, and a home inventory. `kit-backup card`: one printed page for the day this computer is lost.
- **Books.** `kit-author names` (to practice before recording), `promises` (each cover claim tied to the book), `stories` (told twice),
  `group` (a reading plan), `declined` (edits you turned down), `also` (one series page for every book), `listing` (the store page against
  your copy), `discuss` (a discussion guide), and `press` (a press page).
- **Money.** `kit-tradeinsights satout` and `exits` (reviews only), `kit-cooloff buy` (a big purchase waits, then Kit asks once), and
  `kit-expiry year` (a year of money dates).
- **Documents.** `kit-links check` (dead links, and ones to an old version), `kit-onepager handout` (a deck on one page, nothing from
  hidden slides), `kit-onepager lengths` (one decision, three lengths), `kit-glossary retired` (old names in a new document), and
  `kit-patterns lesson` (a finished design as a 20-minute talk).
- **Architecture.** `kit-wsjf waiting` (what a blocked decision costs a week), `kit-pbc same` (one document, several requests), `kit-oncall`
  (service hours against support cover), `kit-readtime agenda` (a board pack's reading load), `kit-revisit dissent` (a minority opinion
  kept with the decision), and `kit-wins reuse` (what reuse saved).
- **Kit itself.** `kit-homelab best` (which machine for which job), `kit-evals changed` (your cases on a model's old and new versions), and
  `kit-replay slow` (a slow morning explained).

### Changed
- A folder you declare private or care (`kit-privacy declare`) is now closed to texted questions, chats, and other models, where before
  the privacy map only said it was open. If the declarations can't be read, every folder is closed until they're fixed.

### Fixed
- The binder and the credit desk were closed to other models but not to texted questions or chats. They're closed to all three.
- Three of Kit's tests failed on computers where Kit was right: one on a Mac whose temp folder is yours alone, one on Python 3.12.4, whose
  `inspect.Signature.bind` takes a call that Python refuses, and one on a laptop running on battery. The test runner now gives each run a private temp folder.

## [1.9.0] - 2026-12-22

### Added
- Undo (`kit-undo`): Kit's commands keep a copy of each file in Kit's folder just before changing it, for 14 days. `kit-undo last`
  shows what putting the newest change back would do, and `--yes` does it. It can't call back a text that was sent.
- Where a line in the brief came from (`kit-why "a few words"`): the section, the desk or command behind it or whether the model
  added it, the record it rests on, and the setting that turns it off.
- Kit's home page (`kit-home`): one private page with today, your late to-dos, every decision waiting, the desks, Kit's health, and
  a command palette. The actions have their details filled in and say whether they change anything; choosing one copies it.
- Try a change first (`kit-preview`): a changed prompt beside the one you have, on copies of today's files, or a scheduling rule run
  beside yours for a week. Your settings don't change.
- The privacy map (`kit-privacy`): every place Kit keeps records, who it's for, whether history and the backup have it, how long
  it's kept, and where it may go, from the code that decides it. A folder nobody has declared is named.
- The new-tool alarm watches skills, plugins, and hooks too: a new or changed skill is held from unattended runs until you approve
  it, and a hook, which can't be held, is named.
- Injection canaries (`kit-selftest canaries`): each weekly review sends sample mail and documents with orders planted in them
  through every door outside text comes in by, to see that Kit's untrusted label holds.
- What could be retired (`kit-commands retire`): commands that read alike, ones nothing calls, and hooks that never speak, with an
  alias and a grace period proposed for each. It changes nothing.
- Targeted updates (`kit-update --files`): only the files that changed are copied, each checked first. Your edits are merged or left
  alone, agents keep their model lines, new permission rules wait for your yes, and `--files-back` undoes it.
- What going back would lose (`kit-update --losing VERSION`): the records an older version couldn't keep, by desk and count.

### Changed
- One table and one coordinator now run the brief's sections on macOS and Windows (`kit-briefprep sections`), where each runner had
  its own copy.
- The author's desk is in parts by subject, and the ways to the calendar and the mail are in one place. Commands, files, and answers
  are the same: old and new were run side by side on the same records.

### Fixed
- On Windows, `kit-cmdb` runs the export command in CMDB_EXPORT_CMD when it has a path in it. GitHub's Windows checks now stop at
  the first test that fails in a group, which is how this one had been missed.
- Two of Kit's own tests looked for documents that only a clone has, so they failed in an installed Kit's nightly self-test.

## [1.8.49] - 2026-12-22

### Added
- Mail that pretends to be you (`kit-imposter`): `check` a message someone forwards, and each morning Kit names the ones in your
  inbox that use your name from an address that isn't yours, with what they ask for. `warn` drafts a warning for each of your
  groups; you send it. Set IMPOSTER_ADDRESSES first. No model reads the message, and no link in it is opened.
- Voice memos to to-dos (`kit-memo`): share a memo to Kit's folder, and Kit reads the phone's own transcript, or makes one on this
  computer, and proposes to-dos, calls, and notes. Nothing reaches a list until you say yes.
- For authors: a series' scenes on one timeline (`kit-author bible SERIES scene` and `timeline`), with a scene set before what it
  depends on, after its deadline, or with someone in two places flagged; `refs`, which finds scripture references that can't
  exist; and `proofs`, each proofreader's corrections by page and paragraph, checked against the next proof.
- A use for a gap that opens up (`kit-meetload gap`): the ready to-dos that fit the time and the place, an overdue one first with
  its document.
- One week two ways (`kit-meetload versions`): other office days, other hours, or a meeting moved, with the open time, the
  driving, and the deadlines that stop fitting.
- The review board's calendar (`kit-meetprep --board`): which drafts can make which date, and what's blocking the rest.
- See a settings change before you save it (`kit-settings look`, and "See what it does first" on the settings page): what the phone,
  the work channels, and the published page would get, beside today's.
- Your desks (`kit-settings desks`, and the settings page): everything that puts a section in the brief, on or off, who sees it, and
  when it last had something to say. Counts and dates only.
- Allow rules nothing uses (`kit-permissions prune`): the ones no session has needed in 90 days and the ones broader than what was
  ever run, taken out only when you say. One of Kit's own that you take out stays out through updates.
- Output contracts (`kit-commands contracts`): every JSON answer another command reads has an example that Kit's tests run, so a
  change that would break a reader shows before release.
- A run of awkward dates (`kit-selftest dates`): Kit against a pretend clock through a leap day, both clock changes, midnight, and
  the year end, with any scheduled run a clock change would skip or repeat.

### Changed
- `memos/`, the memo inbox, and `author/proofs/` are closed to texted questions, chats, and other models, like Kit's other
  private folders.

## [1.8.48] - 2026-12-22

### Added
- For authors: `kit-author copies` counts your own copies by title (ordered, sold, given, mailed, left) with what each cost
  you; `price` shows what a title earns by format at a price you're thinking of, by KDP's published rates; `table` makes
  the list and the price sign for a signing, then takes what sold off your copies; and `order` keeps books bought from
  you directly: who, paid or not, the packing slip and label, and the day it went.
- Two times held at once (`kit-holds pair`): the one you'd like and one to fall back on, with the day to let the fallback
  go. The decisions list asks when that day comes.
- A conversation saved for later (`kit-touch topic`): it comes up in the morning brief when a meeting with that person is on
  the calendar, unless it doesn't suit who else will be there.
- The decisions-only brief (`kit-approvals short`): just what needs a yes, a no, or a date from you, one line each.
  DECISIONS_ONLY_BRIEF="on" writes it with every brief.
- One agenda at two lengths (`kit-meetprep --lengths`): what fits in 15 minutes and in 30, who's needed at each, and what
  moves to later.
- `kit-tables` adds up the numbers in a document's tables again (totals, quantity times price, shares, units) and names each
  cell that doesn't agree.
- Settings profiles (`kit-settings profile`): a named set, such as traveling, switched on together until a day you give. A
  setting you change in the meantime stays the way you left it.
- On the settings page: Kit's schedule on a 24-hour line, with quiet hours shaded, runs that start together marked, and
  their times changed right there; and what's new in the last releases, beside the setting it belongs to.
- On battery, the library's nightly index and the restore rehearsal wait for the charger (`kit-power`; POWER_SAVER="off"
  stops that). The brief, your texts, and the backup never wait.
- `kit-storage` says when the disk will reach the free space you want to keep (STORAGE_RESERVE_GB), and which of Kit's own
  folders are growing. The brief says so when it's within STORAGE_WARN_DAYS.
- `kit-a11y` checks the pages Kit makes for what stops a screen reader, a keyboard, or large text.
- `kit-commands needs NAME` lists what a command reads, writes, and calls, and which programs it can do without.

### Changed
- `kit-approvals` lists a pair of held times once it's time to choose.

### Fixed
- `kit-meetload fit` proposes moving a to-do that needs one stretch only to a day that has it, after what's due that day. It
  went by the minutes alone, so two free hours in pieces counted.
- Keeping a finished-looking to-do (`kit-queue apply "H1 keep"`) no longer hides another with the same title, and Kit asks
  again when what it goes by changes.
- `kit-queue apply` merges into a finished-looking item instead of stopping with an error, and won't merge one into itself.
- A work item Kit proposes to drop starts its days of waiting only once the work side of the brief has gone. A personal text
  that went was enough. When the work side goes later, on a resend, the count starts then.
- A text logged while the log is being trimmed is kept, even when its turn doesn't come in time.
- A restore rehearsal that runs past a day keeps its folder; Kit goes by a lock now, not by age.
- `kit-cmdb diff` with two key columns no longer mixes up two rows whose keys read alike when joined.
- `kit-schema extensions` catches an argument given twice, and one given by name that can only go by place.

## [1.8.47] - 2026-12-21

### Added
- Messages for signing books (`kit-author sign`): say who it's for (a reader, a colleague, a friend, a gift, a birthday,
  someone who bought it from you) and how long, and get a few to choose from, with a verse if you like and the name
  spelled out to check. None comes up again until the others have been used. `sign "TITLE" card` makes a page of them
  for your phone or a printer that works with no connection. You write and sign them.
- Studio time (`kit-author studio`): read a page or two aloud, time it, and get each chapter's hours for the audiobook,
  with retakes and breaks counted apart.
- The latest safe start (`kit-meetload start`): the deadline, your steps, and the reviews you'll wait for, worked back
  through your open time to the last day the first step can begin. It says so when that day has passed.
- What to bring (`kit-errands bring`): one list before you leave, from the day's appointments and errands, and another
  of what has to come home. The morning brief carries it.
- The time things really take: `todo done 3 --took 45m`. After five alike, `kit-meetload fit` uses their usual time for a
  to-do with no estimate, and says when an estimate is well short of it. `kit-errands done E1 --waited 20m` learns a
  place's usual line, apart from the drive.
- Start here: the evening wrap ends with the one thing to start on next, its document, and where you stopped
  (`todo stopped 3 "after the second table"`). WRAP_START="off" leaves it out.
- The settings page: search in everyday words ("stop texting me at night"), quiet hours and run days set with clocks and
  buttons, related settings side by side, undo for the last change, and pages that show who sees what, which model
  each job uses, and what Kit may do without asking. `kit-settings find WORDS` searches the same way.
- For maintainers: RELEASE_CHECKS="wait" has `kit-release` hold the tag and the release until GitHub's checks on the
  commit pass, the Windows ones too.

### Changed
- The settings page has a new look, with a start page, topics inside each group, light and dark, and room for a tablet.

### Fixed
- A support bundle (`kit-sandbox bundle`) no longer lets a made-up value stand where a real one still shows: names in any
  alphabet, long numbers, and names used as labels are replaced too, the finished zip is checked, and the note
  inside it says what was compared. It said "fails the same way" for a failure that wasn't the same.
- `kit-errands plan` gives each errand its own time. Two could be promised the same half hour. It counts one that's
  past its day as late.
- `kit-signoff consent` puts a document up for discussion when the exceptions register can't be read, instead of
  treating it as having none.
- `kit-meetprep --quorum` counts every delegate and a "yes" that gives the meeting's time, and asks which meeting when
  two are held that day.
- A reply sent again from the outbox keeps the time it was first set aside.
- `kit-touch called` asks when two people share the name instead of taking the first.
- `kit-audio-brief screen` reads out both lists when a section has two.
- `kit-settings` works on the Kit that KIT_DIR names. It used to open your own.
- `kit-schema extensions` finds a command of your own that lives in its own folder in `.install`. It said there was no
  such command.

## [1.8.46] - 2026-12-21

### Added
- `kit-errands`: errands by opening hours. You give each place its hours once; `kit-errands plan` makes one trip in the
  time you have, area by area and earliest closing first, and says which errands will have to wait, and whether
  that's too late. The morning brief lists the ones needed by today or tomorrow.
- A to-do that needs one stretch: "[unbroken 90m]" in its line. When the day has the hours but not in one piece,
  `kit-meetload fit` and the brief name the meeting that splits them, or the next day with the stretch.
- A call sheet (`kit-touch call`, `calls`, `called`): who to call now, why, what you promised, and their good hours in
  your time.
- Crossed replies (`kit-cooloff crossed`): what came in on the thread while you were writing, beside the questions in
  your draft it already answers and the paragraphs it may have put out of date.
- Meeting quorum (`kit-meetprep --quorum`): the roles each decision meeting needs, from memory/context/quorum.md,
  against who has accepted. The morning brief names one that can't decide as it stands, by role, never by name.
- A consent agenda for a review board (`kit-signoff consent`): the documents that need only the board's approval, and
  the ones to discuss, each with its reason.
- For authors: `kit-author narration` compares an audiobook's transcript with the manuscript and lists what to record
  again; `chapters` checks its files against the table of contents; `editions` lists what changed between two
  editions and drafts the reader's guide to it; `style` keeps a series' style sheet and checks manuscripts against it,
  quotations left alone.
- The brief as a page for a screen reader (`kit-audio-brief screen`): headings in order, links to what's overdue and
  what needs a decision, and tables read out as sentences.
- A support bundle with made-up data (`kit-sandbox bundle`): the files a failure needs with every value replaced, run to
  see that it still fails the same way, and zipped for you to look over and send.
- `kit-schema extensions` checks your own commands, brief hooks, previews, and MCP servers against the shared code they
  call, in this release or the one you're about to install. `kit-update` shows the same before it installs.

### Changed
- With mail from both Apple Mail and Outlook, when Kit can't tell which account is which it shows a message twice
  instead of dropping one as a copy. Two different accounts called "Exchange" could lose one.
- `kit-sandbox dryrun` reports a preview that stopped with an error as not run. It counted as having changed nothing. A
  preview of your own can say which exit statuses are right for it ("exits") and what it prints ("says").

### Fixed
- `kit-changes` sees a meeting whose end time alone changed, and tells the days of a repeating meeting apart. Its first
  run after this update takes a new baseline.
- A text logged while old ones are being cleared from the text log is kept.
- The travel check no longer misses a drive you can't make because an online meeting sits between the two places, and
  counts that meeting's time.
- `kit-cmdb diff` says when a key is on more than one row instead of comparing only the last of them, and takes two
  columns as a key. An export that differs only in line endings or a byte-order mark is the same snapshot.

## [1.8.45] - 2026-12-21

### Changed
- `kit-derive push` waits for `--force` when a copy differs from the master and there's no record of what the last push
  wrote (its first push, say). It used to overwrite the copy, and any edit made in it, without a word.
- `kit-release` checks what's published against what was built: a release counts as done only when each file is the
  same byte for byte and the notes are the changelog's. A draft with wrong files or notes is put right and read back
  before it's made public, and a published release that differs stops it. It counted a release with the right file
  names as done.
- `kit-templatecheck` exits 4 when the draft or its template is missing or can't be read, and 2 only when there's no
  template to compare with.

### Fixed
- `kit-release` leaves a remote URL's sign-in out of `release-VERSION.json`, its messages, and `RELEASE_URL`.
- A remote that reads from one repository and pushes to another, or pushes to several, is refused before a publish.
- `kit-release --publish-only --dry-run` changes nothing in the release folder.
- `kit-derive` tells a second "Risks" section from one called "Risks #2", so an edit to either is seen.
- `kit-derive` stops when a copy would refer to a picture or part it no longer has, however the file writes its links,
  and when its history is readable but isn't a derive record.
- `kit-precheck`: a template that's named but missing or damaged leaves the draft not ready. It counted as a check that
  doesn't apply.

## [1.8.44] - 2026-12-21

### Changed
- `kit-queue apply` acts on exactly the row the hygiene list showed. One that changed since, or that another row
  matches word for word, is skipped, and it says so. It went by the title, so a verdict could close another item with
  the same one.
- A work handoff with no weekday left before it's due gets its check-in on the next day that isn't the rest day
  (Sunday, for one made on Saturday and due Monday), and `kit-handoffs` says why. It was the rest day itself.

### Fixed
- A private heading nested under a work section (a church handoff under Commitments, say) stays out of the work copy,
  at any depth, and the work after it comes back.
- `kit-derive`: a comment left out of a copy takes its web links with it, and comments written with another XML prefix
  or single quotes are left out too. Each part's links are checked on their own before the copy is written.
- When publishing goes back to work items only, older pages with personal items are no longer linked from the index.
  The delivery log and `kit-audience` name them; you delete them, never Kit.
- `kit-toolwatch`: a tool held in the backup list stays held when the main record has lost its held list, even after a
  scan that finds no servers. When neither can be read, the scan stops and changes nothing.
- A delivery cut off part way can be sent again even when the run never recorded a failure (`kit-replay --resend`, from
  the delivery's own job).
- A new run no longer writes over an earlier run's unfinished delivery, or removes it when it has nothing to send. The
  earlier one is set aside for a week with its texts and attempts, and `kit-unsent` lists it with how to send or
  confirm it.
- Held alerts sent page by page leave the hold only once their page has gone. A page that never went took them with it
  after 12 hours.
- Queue cleanup's notice belongs to one row and its evidence, so an item that settles later never uses the notice of
  another with the same title.
- And its days of waiting start only when the run that proposed it delivered a brief that names it: not after a run
  with nothing to send, another run's brief, or a text that didn't reach you.
- A backup that failed its check and is already in the off-computer folder is set aside there (.failed), so it no
  longer counts as a kept copy and pushes out a good one.
- `kit-meetload travel --draft` names each note for its meeting and never writes over one you changed.

## [1.8.43] - 2026-12-21

### Fixed
- `kit-config inspect` counts a Kit's own settings (its .install/schema.d additions) and a run's own
  (ALLOW_TOOLS_<RUN>) as settings, where it listed them as config lines Kit doesn't know.
- The brief hooks' timing test no longer depends on Python's output buffering: it failed on macOS and Ubuntu, where
  a hook's output reaches kit-hooks only when the hook flushes it.
- The sync doctor's test no longer fails between midnight and about 1:17 a.m.: it logged today's 1:07 a.m. failure
  even when that time hadn't come yet, so the sync looked still failing.
- A day that fits puts each move on its own line. Several shared one line, so on an overfull day a personal to-do's
  title could go into the work copy along with a [work] one.
- And it moves nothing to a day an all-day event takes: one that shows as busy or out of office, or that reads as leave
  (`kit-timeoff`'s rule, your Leave words included). One that shows as free still takes no time.
- Delivery takes a last look at each side's text before anything is sent: a sentence tagged [work] is held from the
  phone's text, and a line marked personal from the work text; the rest goes. `kit-audience` flagged such a line in
  its preview, and delivery sent it anyway; both now go by the same check, and so does a resend.
- `kit-lane` reads the question, the fields, and the file's name for the [work] tag, not only the text, so a work
  question about a plain document goes to the work model. With `--audience personal` it's refused and nothing is sent.
- A brief hook that runs on its own: what an earlier version of it said is never used after the hook changes (it was
  filed under the audience the new version declares), and a good run with nothing to say clears what it said before.
- `kit-evals compare`: a model that declines doesn't pass a case, unless the case expects it to, and `--json` prints
  the JSON alone, with the plan when nothing was run.
- `kit-fitness` judges the last measurement against the target as it is now. After a target changed, the list and the
  weekly review went by the old one. A measurement that can't be judged is marked "?" with the reason, not "ok", and
  the weekly review names it.
- A restore rehearsal clears only its own leftover folders, and never one still in use: it went by a name that
  `kit-rehearse` and the ledger check use too.

## [1.8.42] - 2026-12-21

### Added
- A day that fits: each morning, `kit-meetload fit` sets the effort of what's due today (an estimate in the to-do,
  like "~45m" or "(2h)", else DAYFIT_DEFAULT_MIN, 30) against the open time on the calendar, of which
  DAYFIT_USABLE_PCT (75) counts as usable. When the day is overfull, the brief proposes what to move to the next day
  with room, the lowest first: never an overdue item or one marked "(firm)", and never a [work] item to a weekend or
  the rest day. `todo due N DATE` moves one when you say so.
- Back from leave: on your first two working days after leave (from its time-off pack, else your calendar), the
  morning brief says what happened while you were away: decisions in the minutes, work you handed off that was
  closed, and what's still yours (to-dos that slipped or come due, commitments and meeting actions to confirm,
  handoffs to check in on), with what was settled while you were away left out. `kit-timeoff back` shows it any day,
  and the pack is briefs/back-END.md. TIMEOFF_BACK (on).
- Restore rehearsal: `kit-backup rehearse` restores the newest backup into a throwaway folder and checks what came
  back against your Kit: how many files, the open to-dos, every ledger readable and the same as now or changed
  since, and the history and how far behind today's it is. Counts only, and the folder is deleted after, even when
  it's stopped part way. The backup job rehearses every BACKUP_REHEARSE_DAYS (30; "off" for only when you ask), the
  weekly review says how it went (a failed one each week until one passes), and the dashboard's Recovery points shows
  the last one.
- Audiobook check: `kit-author audiocheck FOLDER` checks each file against ACX's audio requirements before you
  upload: RMS between -23 and -18 dB, peaks under -3 dB, the noise floor under -60 dB, room tone at the head and tail
  and no spacing over 5 seconds, MP3 at 192 kbps or more with a constant bit rate at 44.1 kHz, every file mono or
  every file stereo, 120 minutes a file at most, plain file names, and the retail sample 5 minutes at most. MP3s are
  decoded with ffmpeg when it's installed, else macOS's own afconvert; WAV masters are read as they are. The files
  are only read.
- Model evaluations side by side: `kit-evals compare AGENT --yes` runs an agent's cases on each model profile that
  may take them (the local model, Claude through Claude Code, ChatGPT, a work gateway), one turn each with the case's
  files in the prompt, and scores each on what it missed, whether its answer was usable, its time, and its cost. An
  estimate comes first; a profile the policy refuses is listed with the reason and never called; each call is
  recorded in kit-cost.
- Hook time limits: the scheduled runs run your brief hooks through `kit-hooks`, which times each one (its start-up,
  to the first output, and its whole run) and keeps the outcome. When a hook runs over (stopped at HOOK_TIMEOUT, 60
  seconds, or longer than HOOK_SLOW, 30) in 3 of its last 5 runs, the weekly review proposes running it on its own:
  `kit-hooks isolate NAME --yes` has the brief use its last good result, marked with when it's from, while the hook
  runs by itself in the background. A hook stopped at its limit is stopped with everything it started.
- Configuration inspector: `kit-config inspect` shows, for each setting that isn't a credential, the value Kit
  actually uses and where it came from (the config file, an environment, or the default) in the scheduled runs, your
  terminal, and Claude Code; first where they'd disagree, then the settings set in an environment, then config lines
  that aren't a setting Kit knows. On Windows it also shows where run.ps1 and the commands it starts would read a
  setting differently.
- Fitness function register: `kit-fitness` keeps each system's measurable qualities (a latency budget, RTO and RPO,
  availability, cost per transaction, throughput, an error rate) with a target, an owner, how it's measured, and how
  often. `measure ID VALUE` checks a measurement against the target (times convert), and the weekly review names the
  ones due a measurement (FITNESS_STALE_DAYS, 90) and the ones that missed their target. Work content.

### Changed
- "Not in this brief" gives a hook's own time limit when it ran out of time, and says when a hook that runs on its
  own has no recent result.
- Claude Code may run `kit-config inspect`, `list`, `show`, and `diff`, `kit-hooks`' report, `show`, and `brief`, and
  `kit-fitness`' register, `show`, `stale`, and `brief` without asking: they only read.

## [1.8.41] - 2026-12-21

### Fixed
- The morning brief's "What changed in Kit" section appears once after an update, as it should. The unattended morning
  run couldn't move the release notes aside (that needs approval), so the same notes came back every morning; now,
  once the brief is delivered, Kit keeps a dated copy in briefs/ and marks the notes shown itself
  (`kit-version notes-shown`).
- The to-do sync's logs no longer carry to-do titles: a failure names the app and the step ("Reminders didn't answer
  within 120 seconds (mirroring 20 to-dos to Kit: Owner)"), never the items. A wait that ran out used to be logged
  with the whole command, titles and all.
- Three checks failed on Windows: the author tests checked a POSIX-only file mode, and three tests read a tool with
  the system's default encoding instead of UTF-8 (one tool had curly quotes in its code).
- A text to the phone that Messages took but didn't answer for within its minute was tried again, and again over
  the next 20 minutes, so it could arrive more than once. Now it's tried once: it needs checking, and nothing sends
  it again unless you say so.
- The model lane (`kit-lane run --input FILE`, `kit-lane transcribe`) read any file it was given, a care note or a
  prayer request included, and a second opinion didn't count prayer requests among Kit's confidential folders. Both
  now ask one decision (kit_audience.file_decision) with one list of folders, prayer requests on it, and refuse
  before any model is asked.
- A resend rebuilt what it sent from the files beside the kept text: an edit to them since the run went out, and a
  resend of the end of the day's text could carry the morning brief to an Outlook draft. It sends what the run wrote.

### Added
- `kit-sync-doctor`: the to-do sync's failures grouped by cause (the app didn't answer in time, wasn't running,
  wasn't allowed, the list is missing, the queue, Outlook) with the fix for each, the last clean run, and how many
  log lines still carry titles; `brief` adds a "To-do sync" section to the weekly review when there were three or
  more failures in a week; `scrub --yes` rewrites the older lines without the titles (keeping a copy). SYNC_TIMEOUT
  (120) is how long the sync waits for Reminders or Outlook.
- Travel time between appointments: `kit-meetload travel` reads the places and drives in
  memory/context/places.md and flags back-to-back appointments where the gap is shorter than the drive plus
  TRAVEL_BUFFER_MIN (10), proposing to join the earlier one remotely, leave early, or start the later one late;
  `--draft` writes the note asking for a later start. The morning brief lists today's and tomorrow's.
- One audience decision for every outbound field: once a run's sections are written, before the model formats the
  brief, `kit-audience record` (run by kit-briefprep) decides once who each section is for, recording its producer
  (a hook or Kit's own step), the audience it declares, the file it came from, its title, and what each place gets
  of it (the phone, the work channels, OneDrive with PUBLISH_PERSONAL off and on) in briefs/audience-RUN.json.
  Publishing and the audience preview both read that record, so the preview shows exactly what's published, even if
  briefs/ changes in between; two producers giving one title different audiences is a conflict the preview flags,
  and it goes nowhere it could be wrong.
- One delivery job for every send and retry: a run's delivery writes its job (briefs/unsent-MODE.job.json) before
  anything goes: the text each side gets, frozen with its SHA-256, each side's state, and every attempt (when, which
  side, which channel, what happened, who tried). Every door that resends (kit-replay --resend through run.sh or
  run.ps1, kit-unsent resend) runs the same `deliver.py --resend` on it, sending exactly those texts to the sides
  that never went; a kept text that changed isn't sent. kit-unsent and kit-replay show each side as confirmed,
  never started, or needs checking (it may have gone: Messages didn't answer in time, or a delivery stopped part
  way); a resend repeats one that needs checking only with `--include-uncertain`, and `kit-unsent confirm MODE`
  records that it arrived. The job is removed once nothing is left.
- One release plan that can resume: `kit-release --publish` resolves the destination once and passes gh the
  repository (`--repo`), so the branch, the tag, and the release always land in the same place, even with an
  upstream remote. release-VERSION.json records the destination, the refs, and each step's result. Run
  `--publish-only` again after a step failed and it checks the remote and does only what's missing: a tag already at
  the release's commit counts as pushed (the claims check knows it's this release's), and a release an upload left
  as a draft is finished, never replaced. A tag at another commit, a remote gh can't name, RELEASE_PUSH_CMD or
  RELEASE_SCAN_CMD with a remote other than origin, or a record of a publish elsewhere stops it, nothing pushed.

## [1.8.40] - 2026-12-21

### Fixed
- A second opinion checks every file it would send before reading any: a supporting IA (`--ia`) from one of Kit's
  confidential folders is refused like a draft from one, where it used to be read and sent.
- A refusal or an empty answer isn't a result. A model's refusal (Anthropic's `stop_reason`, OpenAI's `refusal`) or an
  empty answer leaves no second opinion saved and no note claiming zero findings; the model lane logs it as failed,
  with no savings counted, and says which profile and provider refused.
- The model lane reads the whole input for `[work]`, not its first lines, and refuses `--audience personal` on text
  tagged work (exit 2).
- A handoff's section keeps its side: a work, church, and personal section with the same title, or a title with a
  count in brackets, are told apart, and two producers of one title mark it a conflict rather than one winning.
- Personal texts never carry work on a retry: in split delivery a personal Outlook draft gets the personal text, and
  the unsent morning, weekly, end-of-day, and work-list texts are split like the rest.
- Text-back's test mode changes nothing: `more` doesn't clear what's held and `tune` doesn't count; each says what it
  would have done.
- `kit-release --build-docs` commits only the documents it built, and stops when `docs/` has files it didn't make.
- The new-tool alarm's holds survive a missing or partial record: a tool held before stays held after its record is
  rebuilt, instead of being taken as the new baseline.
- A derived Word copy leaves out the comments, footnotes, and endnotes of the sections it omits, and stops when
  anything still points at them.
- The sent-texts log stays on this computer and expires on time: it's left out of backups and pruned whenever it's
  read.
- Queue cleanup closes the exact item: each settled entry keeps which open item it was (its place among same-titled
  ones and a fingerprint), the brief's proposals become settled only once the brief went (`kit-queue promote`), and two
  open items with one title are both kept and named.
- A backup that fails its check is kept as `.failed` (the newest three), never replaces a good copy, and the off-site
  copy skips it; a check-only run writes no status.
- `kit-precheck` waits for every blocking check: a check that couldn't run (timed out, not installed) leaves the draft
  not ready (exit 1), shown as N/A.
- `kit-selftest --only` runs keep their own diagnostics (`show --partial`), so a partial run can't overwrite the
  nightly run's.
- A damaged derive history stops `kit-derive` instead of starting over (it names the `.prev` copy to restore).
- `kit-changes` matches repeated calendar titles one by one, saying a move only when it's certain, and the derive
  history keys a repeated heading by its place.
- With `KITMAIL_APP="both"`, two different messages with the same subject and time aren't merged: only Outlook's copy
  of the same account's message is (accounts matched by address), and searching sent mail says it's Outlook's alone.
- The handoff planner's check-in moves to the next allowed day when the ideal one has passed (never the rest day).
- A prayer request's raw text from the phone is kept out of Kit's history (`.install/inbox/` ignored).
- A resend picks up from what the last one did: when both sides of a run's text failed and a resend got only the work
  side out, a second resend sent work again. Each resend now marks the side that went in the kept receipt before it
  returns, whichever runner called it (run.sh, run.ps1, `kit-unsent`), so the next sends only the personal text; the
  run's record says "resent in part".
- One change to a desk's records at a time. A desk command that read its ledger and saved it later could lose another
  command's change made in between, or give two additions the same ID. Now each desk command holds its ledger from
  the read to the end of the command (the desk's commands take turns): a second one waits up to two minutes
  (`KIT_LEDGER_WAIT`), then reads what the first saved, so two additions made at once both stay, each with its own ID.
  And every save checks that the file is still the one the command read: a change made since, by a command that
  didn't hold it, is never saved over (the command says so and saves nothing; run it again). The phone sync files
  inbox items one sync at a time too.
- A prayer request that arrives from the phone while the prayer desk files the others is no longer lost: the desk
  claims the inbox as one batch under the lock the phone sync writes under, so a new arrival starts a fresh inbox for
  the next intake; each line carries the phone item's ID, so a request written twice, or a batch left by an intake
  that stopped part way, is filed once.

### Added
- The dry-run side-effect detector (`kit-sandbox dryrun`): every preview and test mode (a text-back test, an offsite
  check, a resend without --yes, the audience preview, a writer's self-check, an exception or project shown before
  it's made, and your own desks' previews listed in `.install/dryrun.d`) run against a throwaway Kit of its own with
  its own home, delivering only to a file inside it, and every file compared before and after: any change to a
  queue, a vote, a draft, a receipt, a log, or a status file is named (the path, never the content). The nightly
  self-test runs it (`test_dryrun`). Against 1.8.39 it catches the text-back test that cleared held alerts and counted
  a tuning vote, and the offsite check that wrote a failure status.
- A rehearsal of the desk change on copies (`kit_ledger.py rehearse --all`): each ledger Kit has saved is copied,
  read and saved through the new path in a scratch folder, and compared with what it held before (records per list,
  ID counters, links between records, balance figures, and a digest of the whole), the ledgers themselves untouched
  and nothing in them printed.
- `kit-sandbox`: a synthetic Kit home for tests and demos, built beside Kit's folder (`new`) from invented records
  (projects, to-dos, a brief and its texts, a care note, a journal entry) with a fake calendar and mail, sharing the way
  you do now. `try KEY=VALUE` tries a sharing change on it first (DELIVERY, DELIVERY_PERSONAL, DELIVERY_WORK,
  ONEDRIVE_PUBLISH_DIR, PUBLISH_PERSONAL, SECOND_OPINION_PROFILE, SECOND_OPINION_DATA_CLASS, TEXTBACK, TEXTBACK_ASK)
  and says what it would newly let out or hold back: the brief's texts by channel, OneDrive, the drafts a second
  opinion may take, the files a texted question may read (exit 1 when something new gets out). Your config is never
  touched.
- The end-of-day wrap's five-minute walk-through, "Before you close": the follow-ups not yet filed (meeting actions,
  loose ends noted, and what you said in today's sessions), the promises you made that aren't settled (the ones due by
  the next working day marked), and the drafts waiting on a decision; the combined text counts them
  (`WRAP_UNFINISHED`).
- The draft-to-thread check (`shared/kit_threadcheck.py`): before a reply draft opens, kitmail checks it against its
  `--thread FILE`: someone on the last message left off, someone added who wasn't on the thread, a question it may
  not answer, and an attachment it promises (a Kit draft never carries one). It only says so (`THREADCHECK`); you're
  never counted (`KITMAIL_ME`, `OWNER_NAME`, `--from`).
- `kit-signoff packet PROJECT ADR`: the decision evidence packet, one export per architecture decision with the ADR,
  the document versions it cites and their SHA-256 now, the minutes, the reviewers' verdicts (kit-review-loop), the
  sign-offs and their hashes, and the gaps, sealed with its own SHA-256 (`--write` saves it in
  `decision-packets/`).
- `kit-review-loop disagree PROJECT`: the reviewer disagreement register, where the latest notes pull opposite ways on
  the same thing (increase against reduce, 365 days against 90, synchronous against asynchronous), grouped with the
  decision needed; `merge` says when there are some.
- `kit-author freeze`: a manuscript locked at a named milestone, and every paragraph changed, added, or removed since
  listed by chapter as a second-proof checklist (the frozen text is owner-only and out of Kit's history).
- `kit-author rights`: the rights and permissions log. A scan finds Bible references with their translation (the
  copyright page's default, or tagged), quotations of 25 words or more, block-quoted songs and poems, and images; each
  translation's verses and share of the text are checked against its publisher's current notice (NIV, ESV, NKJV, NLT,
  and The Message: 500 verses and under a quarter of the text; NASB and CSB: 1,000 and under half; KJV public domain
  in the US; `author/rights/limits.json` adds or overrides). Decisions and permissions keep their terms (edition,
  uses, languages, territory, expiry), and a use outside them is flagged: a format the grant doesn't cover, another
  language or edition, an expiry before the launch, an item granted for another book. The weekly review counts what's
  left to clear for a book launching within 90 days. `kit-author book set` takes `--edition` and `--language`.
- `kit-exceptions exit`: measurable conditions for retiring a policy exception, each met only with its evidence, in a
  checklist beside the register the team may edit; `propose-close ID` drafts the closure proposal for the approver when
  they're all met, and `due` names the ones ready.
- `kit-vendors sensitivity SLUG`: each section's weight moved alone, with the weight at which another vendor ties the
  winner, the side it wins on, and the closest call.
- `kit-vendors claims test ID`: a claim turned into a proposed acceptance test (the demonstration, a measurable pass
  condition, the evidence to collect, and who judges it, never the vendor); `--write` keeps it on the claim.
- `kit-vendors exits`: the exit-plan register, each major vendor's contract end (else its renewal in the claims log),
  how the data gets out, the switching cost, and the last review, flagged a quarter before the contract ends; the
  weekly review lists them.
- `kit-cmdb`: the CMDB counts a document cites, each kept with the filter that gives it, counted again against each
  week's export (`CMDB_EXPORT`, `CMDB_EXPORT_CMD`), with drift flagged at `CMDB_DRIFT_PCT`; `diff` shows the rows
  added, removed, and changed between two exports and the counts that moved by a column. The weekly review says which
  cited counts drifted.

## [1.8.39] - 2026-12-18

### Fixed
- `KITMAIL_APP="both"` lists a message both apps have once, as Apple Mail's: an account set up in Apple Mail and in
  Outlook got each message twice in `inbox` and `search`. Outlook's copy is the one with the same sender and subject
  (case and spacing aside), received within two minutes of Apple Mail's; when Apple Mail's half is missing, Outlook's
  messages all stay.

## [1.8.38] - 2026-12-18

### Added
- kitmail reads Apple Mail and classic Outlook together on a Mac with accounts in each: `KITMAIL_APP="both"`
  (`platform/mac/mail/kitmail_both.py`). It asks each app through its own kitmail (Apple Mail's quick inbox
  included), so the accounts in `.install/mail/config.json` stay out of both and drafts are only opened, never sent.
  - `inbox`, `search`, and `accounts` merge the two, newest first, each message and account with its `app`. Search is
    Outlook's own and, for the inbox, the subjects in Apple Mail's quick index; `--text` prints the Outlook kitmail's
    listing lines, and `read N` takes its numbers.
  - `read --id` goes to the app the ID is from (Apple Mail's look like `Account|N`, Outlook's are numbers);
    `calendar`, `free`, `conflicts`, `recurring`, `sent`, `sent-read`, and `sent-dump` are Outlook's.
  - A draft opens in the app `kitmail draft --app mail|outlook` names, else the one whose account `--from` is, else
    `KITMAIL_DRAFT_APP` (`mail`), with the cool-off check and kit-edits' copy as before; a held draft reopens in the
    app it was held from (`kit-cooloff release` now says which, whatever `KITMAIL_APP` is).
  - kitmail doesn't start Outlook to list or read mail unless `KITMAIL_START_OUTLOOK="on"`, which opens it in the
    background. When it's closed, or one app fails, the other's mail still comes back and kitmail says what's missing
    on standard error (the JSON stays a plain list); when neither answers, it exits 1.

## [1.8.37] - 2026-12-17

### Added
- `kit-chat AGENT`: a chat in the Claude app that's linked to this computer can have one of Kit's agents do some
  work. The chat runs in the cloud, so it can't start Kit's agents itself (Claude Code finds them only on this
  computer); through the Claude desktop app it runs `kit-chat`, with the brief on standard input, and gets the
  agent's answer back. The work runs here as a chat job, a new kind of unattended run:
  - Closed, like a texted question: Claude Code runs with `--setting-sources project,local`, so your allow rules,
    hooks, and agents in `~/.claude/` don't load, and no connectors do. Only its own list applies: reading Kit's
    folder, and `ALLOW_TOOLS_CHAT` in the config, the rules you approve once for chat jobs.
  - Its deny list is every unattended run's (Kit's instructions, memory, code, and settings never; your records and
    Kit's record-changing commands; `BLOCK_TOOLS`; the tools the new-tool alarm holds), plus every command, edit, web
    tool, skill, and agent its list doesn't name, the folders closed to texted questions, the usual credential stores,
    and any allow rule in the Kit folder's own `.claude/` settings that its list doesn't name. When a list can't be
    built, the job doesn't run.
  - `ALLOW_TOOLS_CHAT` can't give a shell, an interpreter, a command that reads or changes any file, another agent
    (or another `kit-chat`), a connector, or a rule for the whole home folder; `kit-chat` leaves such a rule out and
    says why.
  - The brief goes through `kit-brieflint` first and stops there when it asks the agent to do what only you do. The
    prompt carries the standing rules (the agent drafts, you act), the untrusted-text rule, the agent's playbook from
    `~/.claude/agents/`, and the brief; it runs on the model the agent's header names. Kit's budget is checked first
    and the run is recorded in `kit-cost` under the mode `chat`.
  - `kit-chat --agents` lists the agents; `kit-chat --explain` and `kit-permissions explain chat` show what a chat job
    may do, and `kit-permissions list` and `deny chat` include it. Sessions ask before running `kit-chat` (a paid run),
    and unattended runs never run it.

## [1.8.36] - 2026-12-17

### Fixed
- The Outlook kitmail's all-day events start and end at midnight on their own days. Outlook can give an all-day
  event as midnight UTC, which read as 19:00 the evening before in New York, so an all-day Out of Office ended at
  19:00 on its last day (`free` showed the evening open), showed under the day before, and a recurring all-day
  series from Outlook's record landed on the wrong weekday. Local midnight stays as it is, UTC midnight is read
  as its own date, and an all-day event made in another time zone goes to the nearest midnight.

## [1.8.35] - 2026-12-17

### Fixed
- The connector guard's live filter check (and kit-audit's after-the-fact one) no longer stops a filtered query
  as unfiltered because another query got a similar total. A live check found two overlapping filters with near
  totals flagged on a table whose size the session already knew, and a fresh helper told to stop:
  - Once the table's whole size is known (a call with no filter, or a result that states it as `table_total`), a
    result is flagged only when it comes close to that size (`table_pct`, 2%); 300 of 10,000 plainly was filtered.
    A query with no filter isn't checked at all: it's how the size is learned.
  - Without the size, a look-alike total is flagged only for totals that could be a whole table (`same_min` is
    now 1,000, was 100), and only against a query whose filter has no condition in common with this one: filters
    that overlap, like an OR-wider form of the same conditions, may match nearly the same records.
  - History is per agent run and per table, not per Claude Code session: Claude Code's `agent_id` gives each
    helper its own run (else the session and agent, up to its stop), and queries to different tables of one tool
    (`table`, `entity`, `collection`, `index`, `path`; `table_keys` adds more) are never compared. "Stop
    retrying" counts flags within that one run.
  - A look-alike flag names the earlier call it matched: the agent is told its time and filter; the log keeps its
    id and time (`filter_match`), never the query.
  - An error's count is never taken for a table's size.
- connector-guard.json's schema takes `filter_check`, documented there since 1.8.32: the health check refused a
  guard settings file that set any of its thresholds.

## [1.8.34] - 2026-12-17

### Fixed
- The Outlook kitmail's calendar (`KITMAIL_APP="outlook"`), from a live check against Outlook and the copy it replaces:
  - It ran at all: a variable named `st` is an ordinal suffix to AppleScript (as in 1st), so the calendar script
    didn't compile. Renamed; a test now fails on any AppleScript word used as a variable or handler name, and, on a
    Mac with Outlook, compiles every script against Outlook's own dictionary (without opening Outlook).
  - A recurring series set in another time zone shows at the right time on each date: its meetings are worked out in
    the series' own zone (an IANA or Windows zone name, else the VTIMEZONE rules in its iCalendar data, else Outlook's
    own time zone for the series) and turned into this computer's time date by date, so a meeting at 18:00 India
    time is 08:30 in New York in August and 07:30 in December, not 08:30 all year. A zone is used only when it puts
    the series' first meeting where Outlook does. `kitmail recurring` says which zone each series used.
  - `my_response` finds your answer when the invitation went to an alias: by any of your addresses (your accounts',
    and the aliases in the new `KITMAIL_ME`) or your name (your accounts' names, `OWNER_NAME`, and names in
    `KITMAIL_ME`; "Doe, Jane" and "Jane Doe" match). Accepted meetings had shown "none".
  - `free` and `conflicts`: an all-day event shown as busy or Out of Office takes the whole day, including one that
    began the day before (the calendar now reads every event that overlaps the window, as kitcal does), and a
    meeting during it is a conflict; an all-day event shown as free, like a holiday, takes nothing. `free`'s day is
    your working hours from memory/context/calendar.md ("Working hours and time zone"), else 08:00 to 21:00.
  - `--to` includes its own day, as kitcal reads it (`calendar --to +7d` stopped the day before); with no `--to`,
    `calendar` is `--from`'s day alone, as before. `conflicts --text` names the day of each clash.
  - Outlook's recurrence record (used when a series has no iCalendar rule) is read with its week of the month as a
    number, the way Outlook's dictionary gives it (5 is the last), and its month number.

## [1.8.33] - 2026-12-17

### Added
- The nightly self-test (`kit-selftest`): Kit runs its own test suite at 2:30am at low priority (the selftest job on
  macOS, the "Kit Self-Test" task on Windows; `SELFTEST`, on by default) and puts one line in the morning brief:
  green with the count, red with the failing tests' names, or stale when the job didn't run (`SELFTEST_STALE_HOURS`).
  `kit-selftest show NAME` has a failing test's output; nothing leaves the computer.
- The cool-off queue (`kit-cooloff`): `kitmail draft ... --thread FILE` scores a reply on a heated thread (anger,
  blame, escalation, sarcasm, shouting, urgency, a long back-and-forth) and, at `COOLOFF_SCORE` or more, holds the
  draft for `COOLOFF_HOURS` (24) with a prompt to reread it before it opens; `kit-cooloff list`, `show`, `release ID
  [--early]`, and `drop`. The brief counts the held drafts. Nothing is ever sent.
- Cost-of-delay ordering (`kit-wsjf`): a proposed order for the demand register, WSJF-style (value, time
  criticality, and risk over size, from its columns, dates, and words, with your own scores in
  `memory/context/wsjf.md`), with the reasons and where each moved; the weekly review lists it when it differs from
  the register's own order (`WSJF_BRIEF`).
- The vendor claims log (`kit-vendors claims`): what vendors promised (dates, features, prices, SLAs) beside what the
  contract and their roadmap say; `due` lists the ones to raise (past due, a meeting with the vendor coming up, the
  renewal within 90 days), `extract` proposes claims from minutes or a saved mail, and the weekly review names the
  vendors. Owner-only, beside the evaluations.
- Endorsements (`kit-author blurbs`): for each book, who was asked, when, the reply, and the quote, with the ask, the
  follow-up (`BLURB_FOLLOWUP_DAYS`), and the thank-you drafted for you to send, and the quote used only once you
  approve it. Names and quotes stay in `author/blurbs/`; the brief carries counts.
- Version claims between Kits (`kit-release claim`): a Kit claims the next version number on the shared remote before
  it builds it (a ref, `refs/kit-claims/vVERSION`, pushed without force, so of two Kits claiming at once exactly one
  wins), and a cut or a publish stops on another Kit's claim or a tag the remote already has (`RELEASE_CLAIMS`:
  check, require, or off). `kit-release next`, `claims`, and `unclaim`; a folder the Kits share works too
  (`RELEASE_CLAIMS_DIR`). A claim carries the Kit id (`KIT_ID`), the date, and a note checked for credentials, by
  "Kit", never your git identity.
- The model lane (`kit-lane`): small jobs (summarize, outline, clean up, pull out fields, a question about a text,
  `transcribe`) go to the profile models.json's new `lanes` names for the audience: your own hardware for personal
  jobs, your organization's gateway for work ones, never Claude, within `LANE_PERSONAL_CLASS` and `LANE_WORK_CLASS`
  and models.json's ceilings. A provider can be marked for one audience (`audience`); `kit-lane report` counts what
  the jobs would have cost at the `compare` profile's price, and the weekly review gives last month's in the first
  week (`LANE_BRIEF`). The ledger keeps no text.
- A second opinion on request (`kit-second-opinion offer`, `SECOND_OPINION_ASK`): when Kit has written a new
  document, it asks you once whether to get another model's opinion, and sends it only on your yes. A provider can
  use OpenAI's Responses API (`"api": "responses"`) with a reasoning effort (`reasoning_effort`, on the provider or
  the profile), and a profile can fall back to another (`billing_fallback`, a manual profile you paste into) when the
  API refuses for billing. `label` and `how` say which model and how to set it up.
- The Outlook kitmail's calendar (macOS): each meeting of a recurring series on its own, worked out from the series'
  rule (its iCalendar RRULE with EXDATE and moved or cancelled meetings, else Outlook's recurrence record; a rule that
  can't be read in full is left as Outlook gave it, never guessed), so a series that started before the window shows;
  `my_response` (organizer, accepted, tentative, declined) and `i_organize` from the invitation, and `free_busy` beside
  `show_as`; `kitmail free` (kitcal's answer for a day), `kitmail conflicts` (overlapping meetings, with the minutes
  shared), and `kitmail recurring` (how each series was read, to check against Outlook). Excluded calendars are now
  skipped before they're read. `+7d`, `+2w`, and `yesterday` work as days, `--json` is accepted everywhere, `calendar
  --text` prints a day list, `sent --text` shows who each message went to, and a draft's body can be piped in
  (`--body-file -`, or text piped in with no body given; the wrapper hands it on as a file).

### Changed
- A second opinion's longest answer (`SECOND_OPINION_MAX_OUTPUT`) is 16000 tokens by default (was 4096), since a
  reasoning model's thinking counts against it, and an answer cut off at the limit now says so in its note and the
  audit log instead of passing for a whole one.
- Texted questions (kit-textback) and the library's text-safe mode no longer read `money/`, `trading/`, or the
  author's royalties, reader team, and endorsements.

## [1.8.32] - 2026-12-17

### Added
- The live filter check (`connector-guard`): when a search or list call's result shows its filter was ignored (a
  total far past the limit asked for, more rows than the limit, or the same total as a different query a moment
  before), Claude is told at once not to treat the rows as matches and to retry once, narrower; after a second time in
  the session, to stop and report the connector instead. Each flag is in the audit log, and the thresholds are
  `filter_check` in connector-guard.json.
- First use of a connector tool (`kit-audit`): the daily audit warns when an allowed tool is called for the first
  time, from the tools seen so far (it builds that list quietly at first), and reports whether the live filter check's
  flags were followed by a narrower retry.
- Settled queue items (`kit-queue auto`): hygiene proposes dropping an item whose notes say it shipped or recovered,
  or whose Kit item a later release's changelog names. The morning run drops it itself once the brief has proposed it
  for `QUEUE_AUTO_DAYS` days (3) with no answer and nobody has touched it, and the brief says from which day; the queue
  is backed up first, each drop is logged with its evidence, and keeping an item once ends the proposal.
  `QUEUE_AUTO="off"` leaves them as proposals.
- SharePoint item identity (`kit-spcheck`): a synced document's item ID from the sync client (OneDrive on a Mac
  through fileproviderctl, on Windows through the shell's properties), with the Document ID inside the file and the
  file ID. `before` and `after` say whether a write kept the same SharePoint item; kit-inplace now makes the same
  check at `begin` and around each `write` (instead of the file ID alone), and stops on a sync conflict or a newer
  version in the cloud.
- A copy off this computer (`kit-backup offsite`): with `BACKUP_OFFSITE="on"`, each backup that checks out is copied
  to `BACKUP_OFFSITE_DIR` (a synced folder, a share, a disk you take away), checked by its SHA-256 on arrival, the
  newest `BACKUP_OFFSITE_KEEP` kept and one re-checked every `BACKUP_OFFSITE_VERIFY_DAYS`. Only encrypted backups go
  unless you ask for a plain one; the dashboard's recovery points show the last copy and a failed try.
- Commitments in a pasted chat (`kit-commitments chat`): WhatsApp, Teams, Slack, or "Name: message" lines; what you
  promised becomes a proposed to-do, and what others promised you a "Waiting on" row by role, never by name
  (`CHAT_NAMES` says which names are yours).
- Holes across a project's documents (`kit-holes`): TBDs, owners given as a person instead of a role, risks with no
  owner, and which of them another document in the project already settles.
- The writer's self-check (`kit-precheck`): the template, cover, acronym, fact sheet, page budget, holes, and IA drift
  checks in one pass before a draft goes to review, fixes first. The GDS and IA writers run it and report the result.
- The one-page manager status (`kit-oneonone status`): done, in progress, the next 7 days, risks and blockers, what
  you need from your manager, and where the time went, from work items only, cut to `STATUS_PAGE_WORDS` (450).
- The weekly time map (`kit-meetload timemap`): the week's meeting hours by project, matched to the demand register
  by your own rules, the demand number, or the project's name; with `TIMEMAP_BRIEF="on"` the weekly review shows last
  week's and saves it, and the manager status uses it.
- The architecture decision radar (`kit-archradar`): decisions made, ADRs waiting on a decision, revisit dates,
  reference architecture reviews, exceptions, and end of support, as what needs attention now, the last 30 days, what's
  waiting, and the months ahead. The weekly review shows what needs attention (`ARCH_RADAR`, on).
- Stakeholder meeting prep (`kit-stakeholders --prep ROLE`): the role's projects, what you owe them and they owe you,
  open questions and decisions waiting on them, the last minutes, and talking points.
- Signing with any certificate (`kit-sign`): a detached CMS signature from a PEM certificate and key, a .p12, a macOS
  Keychain identity, or the Windows certificate store, with the password from an environment variable or a Keychain
  item, never typed in. `kit-release --sign` signs the release zip and publishes the signature; `kit-update --zip`
  checks it against the fingerprints you trust (`RELEASE_SIGNERS`) or a CA (`RELEASE_CA`), refuses one that doesn't
  check out, and with `RELEASE_REQUIRE_SIGNATURE="on"` refuses an unsigned zip.
- Master-first documents (`kit-derive`): one master Word file and the copies made from it, named in a manifest beside
  the master with the sections each keeps. `plan`, `drift` (copies out of step, or edited directly), `build`, and
  `push` (into the shared copies through kit-inplace, skipping one edited directly unless `--force`).
- Classic Outlook for Mac in kitmail (`KITMAIL_APP="outlook"`): inbox, search, sent items, read, sent-dump, the
  calendar, and drafts through Outlook's own AppleScript, with the same exclusion lists failing closed, text from
  messages marked as someone else's, and drafts only ever opened, never sent.

### Changed
- `kit-connect` says why Claude Code doesn't list a server: the folder isn't trusted, the server is turned off, it's
  waiting for your approval, or it isn't configured.
- The gateway agent believes the live filter check: it retries once narrower and stops when told.

## [1.8.31] - 2026-12-15

### Added
- Delegation tracker (`kit-handoffs`): what you've handed to whom and by when, work, church, and personal kept apart
  (each side has its own file, its own IDs, W1, C1, P1, and its own section of the brief). A work handoff keeps a role,
  never a person's name or an address. The check-in date defaults to two days before the by-date (a weekday for work,
  never the rest day); when one comes due, the brief lists it and a check-in note is drafted in handoffs/drafts (never
  sent). `ID done`, `drop`, `push DATE`, and `checked` close or move it; the weekly review adds what's due in the next
  seven days.
- Who's waiting on whom, in each meeting's prep pack (`kit-meetprep`): the replies you owe the people invited (counted
  from kit-heatmap's saved result, never named), the related actions split into yours and a role's, your related
  commitments, what you've handed off to a role, and the related sent mail still waiting for a reply.
- ADR revisit triggers (`kit-revisit`): each decision's "Revisit when" conditions, a date, a vendor release, or a
  volume threshold, from the ADR itself or added in a ledger beside the ADRs (the ADR never changes). A release fires
  when you record it (`seen`) or the radar's eol.json lists it (under the dependency radar's other names too), a
  threshold when the latest measure you record passes it; the weekly review lists the ones that fired until you `ack`
  them, and an acknowledged threshold fires again only after falling back.
- Recovery points on the dashboard: when the newest backup was made, when it was last checked, and when a copy of it
  left the computer (from the off-computer copier's status), each marked late after two days. `kit-backup` notes the
  newest archive and its check in .install/logs/backup-status.json.
- Writing pace (`kit-author pace`): a manuscript's goal (words by a date, the chapters planned) and the count from the
  manuscript itself (Word, Markdown, or text, or a folder of chapter files): words written, the words a day over the
  last 7 and 28 days, the chapters done and left, the words a day needed over the writing days left (not the rest
  day), and when it would be done at the recent pace. The morning brief keeps each day's count quietly; the weekly
  review gives the pace.
- Reading time and level (`kit-readtime`): a document's reading time and grade level, section by section, with an
  executive summary that runs past a page (`READTIME_PAGE_WORDS`, 500) or a section far denser than the rest flagged.
  Word, PowerPoint, PDF, Markdown, or text; no model call.
- The home lab desk (`kit-homelab`): each machine's GPUs, drivers, the models installed, and what it serves at which
  address. `check` asks each service what it serves (OpenAI-compatible or Ollama, at your own addresses only), driver
  versions are compared with the newest known (`drivers latest`, or `drivers refresh` for ROCm), and `kit-model`
  checks Kit's local model address in models.json against the lab, with `--apply` to change it (models.json backed up
  first). The weekly review lists services down, driver updates, and an address out of date.

### Changed
- Text-back never reads handoffs/ or homelab/, like the other private folders.

### Fixed
- Settings that Kit's commands read but the configuration schema didn't list (`FOCUS_AVOID`, `FOCUS_HOURS`,
  `MEETLOAD_BUFFER_MIN`, `MEETLOAD_FOCUS_MIN`, `SENT_TEXTS_DAYS`, `TUNING_MIN`, `WORK_TERMS`, `CHANGES`,
  `CHURCH_HANDOUTS`, the phone shortcuts' and the text audit's settings, and 1.8.31's own) no longer show in the
  health check as settings Kit doesn't know, and the settings page lists them.

## [1.8.30] - 2026-12-15

### Fixed
- The 1.8.29 checks of each brief hook's outcome (`test_runsh.sh`, `test_runps1.sh`) on macOS: they matched tabs with
  `grep -P`, which macOS's grep doesn't have, so they failed there though run.sh and run.ps1 record the outcomes
  correctly. They match a literal tab now.

## [1.8.29] - 2026-12-15

### Added
- Texts that didn't go, in one place (`kit-unsent`): a run's text whose delivery failed, a text-back reply that didn't
  go, and texts held for the rest day or quiet hours, oldest first with each one's age. `resend MODE --yes` sends a
  run's kept text again (the morning and weekly runs through `kit-replay --resend`, which sends only the side that
  didn't go). The brief has a "Texts that didn't go" line when anything is waiting.
- Held alerts come back in pages: after the rest day or quiet hours, whole alerts in a text at a time with how many
  remain, and a reply of "more" (text-back) sends the next page; `kit-restday release --all` sends the rest
  (`HELD_PAGES`, on by default).
- "Not in this brief": the brief ends with each section it had last time that's missing, and why: nothing to report,
  turned off, a hook that failed or took too long, a connector that didn't answer, or a model step that was skipped
  (`kit-sections`; the runners record each brief hook's outcome).
- Decisions waiting, one page (`kit-approvals`, briefs/decisions-waiting.md): commitments to confirm, meeting
  actions, tools the new-tool alarm holds, ledgers Kit can't read, texts held or not sent, text-back changes waiting
  for a code, lessons, and brief tuning, each with the command that settles it; the brief gives the count.
- Shortcuts for the phone (`kit-shortcuts`): Apple Shortcuts recipes that file a to-do with its tag, a prayer request,
  a trade note, or a receipt photo into Kit Inbox. The phone sync reads "todo: TEXT #tag" (#work tags it [work], #kit
  makes it Kit's), keeps "pray: ..." for a prayer desk (owner-only, never a to-do), and puts "trade: ..." in
  journal/phone-notes.md with the time it arrived.
- The sent-text audit (`kit-textaudit`): once a week, every text Kit sent is checked against Kit's rules for texts (no
  work content, no account numbers or amounts outside the trading alerts, first names only for the care list and the
  pipeline), each slip beside the rule that should have caught it, masked. Kit keeps owner-only copies of what it
  sent for `SENT_TEXTS_DAYS` (14) days.
- Changed since the last brief (`kit-changes`): new deadlines, moved meetings, and new blockers since the last morning
  brief that went, each with where it came from; a brief that fails never moves the state it's measured from.
- The audience preview (`kit-audience preview`): what the phone, the work channels, OneDrive, and church handouts get
  from a run, each line traced to its section, with mixed and unlabeled lines flagged; the runner writes it before
  delivery (briefs/preview-RUN.md). `kit-audience hooks` lists who each brief hook says its section is for.
- Brief tuning from the phone (`kit-tuning`): reply skip, less, or more with a section's name; once a month the brief
  proposes changes to its sections from the tally, and only `kit-tuning yes P1` makes one stick.
- Focus time (`kit-meetload focus`): the week's three priorities (given, or the first three in the Sprint section)
  become focus blocks around your meetings, the hours in `FOCUS_AVOID`, and the rest day, drafted as holds you open
  and save.
- Meeting series declutter (`kit-meetload declutter`): a recurring meeting you declined, skipped (the minutes' attendee
  list doesn't name you), or sat through without a part three times running, with a note drafted to step out or take
  it by mail (`--write`; nothing is sent).
- The principles ledger (`kit-principles`): each ADR tagged with the architecture principles it applies or waives (the
  ADR's own "Principles:" line, or `tag`, kept beside the ADRs), and each quarter's most-waived principles as evidence
  when the principles are revised (`report --write`); the first weekly review of a quarter names them.
- The setup library (`kit-tradeinsights setups`, `tag`, `conditions`): each trade's setup and each day's conditions,
  results by setup, and with `--like` only in conditions like today's. The journal run adds a Conditions line and a
  Setup column when trade notes from the phone name a setup.
- Claude Code's rules on upgrade: each install records the rules it added, retired, or kept as they were, and the ones
  left to your own allow list; `kit-permissions changes` and the release notes' "Claude Code's rules" section list
  them, with the tools the new-tool alarm still holds.

## [1.8.28] - 2026-12-14

### Fixed
- `test_publish_labels.py` and `test_team_chain_empty.py` on a machine with Kit installed: they set `KIT_DIR` to a
  throwaway folder before kit_transport is imported, as the other transport tests do, instead of checking against
  the live Kit's organization profile (`sharing-policy.json`), which refused their temporary shared root.

## [1.8.27] - 2026-12-14

### Fixed
- `kit-commitments mark` (your verdict on a proposed commitment) asks every time in a session, Kit's unattended runs
  can't run it, and each verdict is logged with who gave it (`.install/commitments/log.jsonl`). The allow rule earlier
  versions added for it is taken out on upgrade, only where Kit's install record shows Kit added it.
- A calendar command that fails (exits non-zero, prints nothing, or prints something that isn't a list of events) is
  never shown as a day with no meetings: the dashboard shows the saved calendar with its age, or says the calendar is
  unavailable and why, and the degraded brief uses the saved copy (`kit_calcache.run_calendar`).
- The health check's off-computer backup line goes by the newest copy's own date, so copies that stop getting newer
  show even when the copying runs every day; it also warns when the copying stopped, or when no copy has been checked
  against its original in two weeks.
- Rerunning `kit-questions register --chase --write` the same day leaves a chase draft you've edited as it is and
  writes a numbered new one beside it (`questions-chase-DATE-2.md`), saying so.
- A brief that waits for quiet hours to end checks every hold again when it wakes: quiet hours that end as a
  midnight-bounded rest day begins hold it for the rest day's end instead of sending it then.
- The quiet-day check keeps today's state as a candidate, and only a morning brief that went makes it the state the
  next brief is compared with (`kit-quietday promote`, which the runners call). A run that fails or is canceled no
  longer moves it, so what changed before it is still news the next morning.

## [1.8.26] - 2026-12-14

### Fixed
- QUEUE.md has one writer at a time. `todo`, the phone sync, `kit-actions approve`, `kit-closure close`,
  `kit-queue apply`, and the connector check each hold the queue's lock (in `.install/tmp/locks`) from their read to
  their write, and every write goes through a temporary file of its own, so two of them at once can't lose an edit.
  `kit_queue.queue_edit()` does a locked read, change, and write in one step.
- The phone inbox (Kit Inbox, on Apple Reminders, Outlook for Mac, or Outlook on Windows) is read without marking
  anything done; each item is filed first (to QUEUE.md, or as a request or an approval), its device ID noted in
  `.install/state/inbox-seen.json`, and only then is it marked done on the device. A sync that stops part way loses
  nothing and files nothing twice, and an item with nowhere to go (QUEUE.md has no section for it) stays in the
  inbox and is named in the sync log, where it used to be marked done and dropped.
- A backup stops, and keeps every older backup, when part of Kit's folder can't be read, instead of leaving that
  part out of the archive and its check.
- `kit-publish --prune` leaves the team messages this Kit sent, as the SQL transport already did; they keep their
  own retention.
- A PPM Express create is marked "sending" (with an attempt ID) before it's sent. A run that stops after PPM Express
  took it, before the result was saved, leaves it unconfirmed rather than ready to send again, and `--again` looks
  for the task in its project before it creates another.
- A second run of the same kind (two morning runs, say) clears no texts until it holds the run lock, and once it has
  it, it stops if the first one finished meanwhile. It used to delete the first run's text as it started.
- A team sync with a Kit that had published nothing compares that empty history with the starting point instead of
  failing (or, once that Kit published, warning that its history was replaced).
- A text-back reply that doesn't send is kept and sent again at the next polls for up to 12 hours, without running
  its command again, and only replies that went count toward `TEXTBACK_MAX_PER_HOUR`.
- After the rest day or quiet hours, held texts go out whole, packed into texts of up to 1,500 characters ("Held
  during the rest day (1-9 of 30): ..."), and each text's entries are cleared only once it's sent. Before, one text
  was cut at 1,500 characters, the entries past it were lost, and all of them were cleared.
- With work and personal items going different ways, a delivery where one side went and the other didn't exits 3,
  not 0: the run counts as done (so the side that went never goes twice), its text and a receipt of what went where
  (`briefs/unsent-MODE.receipt.json`, sides and channels only) are kept, and `kit-replay --resend` sends only the side
  that didn't go. `deliver.py --receipt FILE` writes the receipt; `--only-failed RECEIPT` resends from one.
- `kit-closure close` finds an action's to-do by the action's ID on its From line, so another to-do with the same
  title, in another project or section, is never ticked in its place. A to-do with no ID is matched by its title only
  when one open item fits; when two do, close leaves them alone and says so.

## [1.8.25] - 2026-12-14

### Added
- `shared/kit_ledger.py`, one strict way to read and save a desk's JSON ledger: a missing file is a new ledger, and
  one Kit can't read (bad JSON, empty, the wrong kind of value, or unreadable) stops the command with one message
  naming the file and the copy to go back to, and is never saved over. Each save goes through a unique temporary
  file and keeps the copy before as NAME.prev (a folder with no .gitignore of its own gets one for `*.prev`); IDs
  come from a counter that never goes down; `python3 kit_ledger.py check FILE...` says which files read. doctor.py
  names a ledger that can't be read in the brief's health lines until it reads again.
- `shared/kit_audience.py`: who each section of the brief is for. A brief hook says so in a comment near its top
  (`# kit-audience: work`, `mixed`, `personal`, `church`, or `care`); Kit's own extra sections are listed in it.

### Fixed
- Publishing for the phone with `PUBLISH_PERSONAL` off publishes only what's known to be work: the sections Kit
  builds as work (meeting actions, commitments, meetings today, the approval code), extra sections whose hook says
  they're work, and elsewhere only the lines tagged [work]. Any other section, a new one included, is left out; it
  used to be left out only when its heading had a word on a short list, so a new private section went out. The
  summary page lists Kit's items and the waiting ones only when they're tagged [work].
- With work and personal items going different ways, the personal channels never get a run's whole text in place
  of a personal text it should have written (the morning brief, the weekly review, the end of day, the work list):
  they get a short notice that names the brief. A failure notice, or a run with one text only, still goes as it is.
  `kit-replay --resend` reads a run's kept personal text the same way.
- The degraded brief keeps the [work] tag on waiting items, and with `LOCAL_FALLBACK_WORK` off the local model sees
  neither the calendar nor the sprint, which can hold work without a tag on each line.
- An encrypted backup's plain archive is made in a private temporary folder on this computer, never in the backup
  folder, which can be a synced one: only the encrypted file reaches it.
- The new-tool alarm: a record that's there but can't be read stops the scan (it's never taken for a first scan and
  saved over); a run's permission list then holds what `toolwatch-held.json`, the copy of the held list each save
  writes, holds, and when that can't be read either the run doesn't start. Each save keeps the record before as
  `toolwatch.json.prev`.
- `kit-answers` stops on a pending list it can't read instead of starting again at proposal 1.
- `kit-release --publish`: what's scanned is what's pushed. The tag's commit is resolved once, the scan covers the
  commits up to it and the release notes, and the branch goes up to exactly that commit: when it has moved past
  the tag only the tag's commit is pushed, and with `RELEASE_PUSH_CMD` publishing stops. A fetch that fails stops
  it. The notes come from the tag's CHANGELOG.md, never the working tree, and `release-VERSION.json` beside the zip
  binds the commit, the zip, its SHA-256, and the notes, checked again just before the release is made. The scan
  and push commands get `RELEASE_COMMIT` and `RELEASE_NOTES`.
- The new-tool alarm's weekly review names a server it can't list (one that needs a sign-in, say) in the week that
  starts, not every week, and says "1 server's tools" for one.
- The new-tool alarm's weekly review no longer lists again what the review a week before listed (a Saturday's scan
  is in that Saturday's review only).

## [1.8.24] - 2026-12-11

### Added
- The print-ready check, `kit-author printcheck FILE.pdf`: a book's print PDF checked against KDP's and
  IngramSpark's rules before you upload: the trim size and bleed, the margins for the page count (measured from the
  text on every page, right- and left-hand pages each with the inside on its own side), every font embedded, images
  at 300 ppi (and color images in a black-and-white interior), the page count for the trim and paper, a locked file,
  PDF/X, and IngramSpark's barcode page; then the spine width and the full cover KDP's template will ask for, and
  `--cover COVER.pdf` checks the cover against that size. FAIL for what a platform enforces, WARN for what prints
  badly or a platform only recommends; `--trim`, `--paper`, `--for kdp|ingramspark|both`, `--hardcover`, `--json`,
  `--write` (author/print/). Needs Poppler.
- The new-tool alarm, `kit-toolwatch`: the weekly run (`TOOLWATCH_SCAN`) starts each MCP server in your Claude Code
  settings, lists its tools, and stops it, never calling one. A tool a server didn't offer before is in the brief,
  and one that writes, sends, trades, or can't be told apart is held (`TOOLWATCH_HOLD`): every unattended run's deny
  list carries it until you approve it in a session (`kit-toolwatch approve SERVER TOOL --yes`, which asks). A reading
  tool that changes to look like a writing one is held again. `show SERVER`, `held`, `hold`; a server Kit can't list
  (one that needs a sign-in, or speaks the older SSE transport) is named in the weekly review. The first scan is the
  baseline; the settings' environment values and headers go to the server only, never printed or kept.

### Changed
- The unattended runs' deny list has a fourth tier, the tools the new-tool alarm holds; `kit-permissions explain`
  lists them.
- kit_mcp_client takes environment and header values from its caller for one connection (kit-toolwatch passes the
  ones in Claude Code's settings); kit-run's own config still names them by environment variable.

## [1.8.23] - 2026-12-11

### Added
- Replies you owe, `kit-heatmap`: who you owe a reply, by person and how long, from mail that asked you something
  with no reply from you (`--inbox` and `--sent`, the files kit-awaiting reads) and your approved meeting actions
  still open, each person hot, warm, or mild (`HEATMAP_HOT_DAYS`); the weekly review lists it
  (`REPLIES_OWED_WEEKLY`, with `MAIL_INBOX_FILE` and `MAIL_SENT_FILE` for saved mail). Never sends or drafts.
- Meeting-to-action closure, `kit-closure`: each approved meeting action matched to later mail you sent or received
  and to documents changed in its project since, marked likely done (with the evidence), maybe done, or still open,
  overdue past its due date; `show A3`, and `close A3 --yes` to tick the to-do after you've checked (Claude Code
  asks; scheduled runs can't). The weekly review lists them (`MEETING_CLOSURE_WEEKLY`).
- The dependency radar, `kit-depradar`: for each platform kit-lifecycle flags, every IA and GDS that names it at that
  version, with the section and words, and the ones that name it without a version; other names in the radar
  folder's `aliases.json`. In the weekly review (`DEPENDENCY_RADAR_BRIEF`).
- The timeline check, `kit-timeline PROJECT [DOC]`: a document's ranges and stated durations tested against the
  calendar, weekends and holidays (us-federal, us-market, your own days off), the review board's and change board's
  dates or cadence, change freezes, and your leave, each finding FAIL, RISK, or NOTE; `holidays YEAR`; set up in
  `memory/context/timeline.md`.
- Peer lessons, `kit-peer-lessons`: other Kits' shared lessons wait for your yes or no; `accept N --yes` makes one
  yours (in `lessons/` and `INDEX.md`, with @ imports, tags, and links made harmless, never re-shared), `decline N`
  says no, and a lesson changed after you decided comes back. The team dashboard shows each lesson's state, and the
  weekly review how many wait (`PEER_LESSONS_BRIEF`).
- You beside your peers, `kit-peers`: your counts next to the team's median and each Kit's, from a new shared record,
  `pulse` (counts only, published only when you put `pulse` in Publish in sharing.md); `--write` saves `peers.html`,
  yours alone.
- Your personal-life page, `kit-life`: one private page (`life.html`) with your personal to-dos, important dates,
  keep in touch, renewals, home upkeep, books, and decisions to look back at, plus a panel for each of your own desks'
  hooks in `.install/life.d/`; no [work] line ever. The runs rebuild it with `LIFE_DASHBOARD="on"`.
- A model on your own hardware for the brief without a model: with `LOCAL_FALLBACK="on"`, when the usage limit, the
  budget, or a failed run leaves the morning brief to kit-degraded, the models.json profile
  `LOCAL_FALLBACK_PROFILE` (Ollama, LM Studio, vLLM, a llama.cpp server) writes its summary. Only an address on this
  computer or your network, only within models.json's own rules, [work] lines left out unless
  `LOCAL_FALLBACK_WORK="on"`, and never in a text.
- One-step publishing: `kit-release VERSION --publish` cuts the release, scans the outgoing commits for secrets
  (your own scan with `RELEASE_SCAN_CMD`, or the built-in patterns plus `RELEASE_SCAN_PATTERNS`), pushes the branch
  (`RELEASE_PUSH_CMD`, or git push), and only then pushes the tag and makes the GitHub release with the zip and its
  notes; `--publish-only` publishes a release already cut. A hit stops it before anything is pushed, by commit and
  label only.
- The health trend, `doctor.py --trend`: the health score over the last 30 days (`--days N`) and what moved it, each
  part's changes of 2 points or more with the problems that came or went. Each run keeps the day's score; the
  dashboard draws the line under the health badge, and the weekly review says how it moved (`HEALTH_TREND_WEEKLY`).
- The quiet-day brief, `kit-quietday`: when nothing changed in Kit's files since the last morning brief (to-dos added,
  finished, or come due; alerts; new health problems; proposals; a desk's section with a new line; more than
  `QUIET_DAY_MEETINGS` meetings on the saved calendar), the morning run asks for the short form, at most
  `QUIET_DAY_MAX` lines (`QUIET_DAY="on"`). The model still writes the usual brief when mail or the calendar has news.
- Quiet hours for nudges: `QUIET_HOURS="22:00-07:00"` holds Kit's non-urgent texts every night like the rest day,
  sent as one text by the first run after they end; urgent texts and replies to yours never wait, and the brief's
  text waits for the end when it's within `QUIET_HOURS_WAIT` minutes. `kit-restday status` shows them.
- The advance reader team, `kit-author readers`: who's on it (`add`, `import FILE.csv`, `pause`, `remove --yes`),
  who got which book (`sent`), whose review is up (`reviewed`), and `ask` drafts a review request for each reader who
  got the book, hasn't reviewed it, and wasn't asked in `READER_NUDGE_DAYS` (never sent). Owner-only and out of Kit's
  history; briefs carry counts only, and once a book is out, the morning brief says how many to ask.

### Changed
- The dashboard has a Desks panel: replies you owe, meeting actions likely done or open, the dependency radar,
  timeline checks, peer lessons waiting, and how the last brief without a model went. An owner's template from
  before gets it too.
- kit-lifecycle's summary records the EOL cycle each version matched.

## [1.8.22] - 2026-12-11

### Fixed
- `test_answers.py` on a Mac with tesseract and Pillow: the screenshot check fell back to Pillow's small bitmap font
  when DejaVu Sans was missing (macOS has none), and tesseract read "Q-003" as "(0.003". It now uses a system font
  (Arial or Helvetica on a Mac, Arial on Windows) or Pillow's scalable font, and skips, saying what tesseract read,
  when tesseract can't read the test image, so only a fault in kit-answers fails it.

## [1.8.21] - 2026-12-11

### Fixed
- The installer's allow list now covers `kit-questions register` and `kit-commitments sweep` and `mark` (1.8.18
  left them out, so each prompted). All three write only Kit's own files.

## [1.8.20] - 2026-12-11

### Fixed
- `test_batch2_tools.sh` on a Mac whose files carry extended attributes: the backup it tampers with is packed again
  without macOS's "._" files (COPYFILE_DISABLE), which kit-backup rejects as unsafe before it gets to the checksums.

## [1.8.19] - 2026-12-11

### Fixed
- `kit-bundle` without pdftotext (poppler): the publish report says the PDF's version wasn't checked, and `check`
  notes that PDFs' versions come from their names only, instead of flagging every PDF; its test skips the checks
  that need pdftotext.
- `kitmail` and `kitcal` make their temporary files from a template that both macOS's and GNU's mktemp accept.
- Tests that failed outside a Mac or as root: `test_batch2_tools.sh` sets USER when it's unset and runs kit-outlook's
  checks anywhere (its fakes stand in for Outlook), with launchd's check on macOS only; `test_connector_health.sh` and
  `test_guard_monitor.sh` skip the unreadable-file and unwritable-folder checks as root, which ignores file modes.

## [1.8.18] - 2026-12-11

### Added
- The rest day, `kit-restday`: a weekly day kept from sunset to sunset (worked out on this computer from your
  latitude and longitude, `REST_DAY`, `REST_DAY_LAT`, `REST_DAY_LON`) or midnight to midnight. Texts that would go out
  during it, the brief's included, wait and go out as one text after it ends (`REST_DAY_HOLD_TEXTS`), and the weekly
  review waits for its end before it runs (`WEEKLY_AFTER_REST`); `status`, `sunset`, `list`, and `release`.
- The AI system register, `kit-airegister`: each AI use case with its model, the data it touches, its risk tier, the
  NIST AI RMF controls that cover it, its owner (a role), its status, and its last review, in a table in the
  library; `check` for what's missing or out of date (a high tier without all four functions, personal data without
  its privacy check, a vendor's model without third-party risk, an overdue review), `suggest ID`, and `controls` for
  the AI RMF Core.
- Recovery feasibility, `kit-recovery PROJECT`: the RTO, RPO, and availability a design states (or its IA does)
  tested against the design meant to meet them: its recovery pattern, failover, replication and lag, backups, stated
  restore and redeploy times, and the standby's size, each finding FAIL, RISK, or OK with the arithmetic.
- Version bundle publish, `kit-bundle SOURCE --to FOLDER`: a new version written to every copy made from it, and
  their PDFs, in one step: the plan and identity report first, then one `--yes` that writes every copy in place
  through kit-inplace (archive copies first; another library's copy keeps its own Document ID; nothing is written if
  any copy can't be), and a publish log; `check FOLDER` finds copies that trail.
- The open-questions register, `kit-questions register`: every open question across the projects with its owner,
  how long it has waited, whether it's past due, and what it holds up; `--chase` drafts one message per owner role
  (never sent), and `--write` saves both in Kit's briefs.
- Answer intake, `kit-answers`: answers in a pasted chat, a saved mail, or a screenshot (`propose`), and in closed
  tickets' resolution notes from a ServiceNow or Jira export (`harvest`), become proposed closures (Q-ID, answer,
  source, the role that answered); `apply --yes` records them in the tracker first, then shows the sections they
  go to and the sync check.
- The loose-ends sweep, `kit-commitments sweep`: what you said you'd do in your own Claude Code sessions in the last
  week ("remind me to", "I need to", "I'll ...") and haven't put on your list, proposed in the weekly review for your
  yes (`LOOSE_ENDS_WEEKLY`, `LOOSE_ENDS_WORK_WORDS`, `LOOSE_ENDS_SKIP`).
- The monthly note, `kit-whatsnew`: what Kit learned to do last month, from the release notes and your own
  additions, saved in the first week of each month and listed in the weekly review (`WHATSNEW_MONTHLY`).

## [1.8.17] - 2026-12-11

### Added
- The brief linter, `kit-brieflint`: before Claude Code briefs one of Kit's agents, a hook reads the brief against the
  standing rules (no sending, deleting, writing to a shared system, installing, trading, git, committing you to a
  meeting or an approval, changing settings, paying, or a credential in the text) and asks you first when one is
  broken, naming the rule and the words. The same words in a prohibition ("don't send"), a draft for you to send,
  an answer format, or an edit to a draft pass. Notes, never a stop: a private folder named, an address, nothing to
  bring back. `BRIEF_LINT` (ask, deny, warn, or off); `check FILE` by hand; `log` by agent and rule, never the brief.
- Model cost per task, `kit-cost tasks`: what each IA, GDS, deck, or other document cost in model use this month (or
  `--month`, `--days`), by document (its name without version or date) and project, from Claude Code's transcripts:
  each session's cost split across the documents it wrote, priced at the rates Claude Code reported for Kit's runs.
  Your sessions that wrote none, and Kit's runs by kind, follow.
- IA-to-GDS drift, `kit-iadrift PROJECT`: where the design contradicts its impact assessment (active-active against
  active-passive, MFA dropped, single sign-on, encryption at rest and in transit, a region named in one and not the
  other), sets a weaker target (availability, RTO, RPO, TLS, key length, retention), or doesn't say what the IA
  commits to; options considered and rejected don't count. For each, the IA update and the deviation entry (a
  kit-exceptions command) to choose between. Exit 1 when something has drifted.
- The Secure by Design trend, `kit-coverage --trend`: each design's score month by month (yes and half of partial,
  from every dated review note), the change since the month before, and the portfolio's average; each run keeps this
  month in `briefs/coverage-history.json` so a replaced note keeps its month.
- Review-invite readiness, `kit-meetprep --reviews`: each design or architecture review on your calendar in the next
  two weeks, matched to its project, with the draft's ready-for-ARB score, its sign-offs, and its cover check; a
  review meeting's prep pack carries the same. The morning brief names the reviews that aren't ready, while there's
  time to fix them (`REVIEW_READINESS_BRIEF`, `REVIEW_READINESS_DAYS`).
- Figure legibility, `kit-legibility FILE.docx`: the printed size of the smallest text in each figure at the width
  it's placed: from an SVG's font sizes, a draw.io diagram inside a PNG or SVG (or a .drawio file, `--width`), and an
  estimate for a plain picture from its resolution and how far it's shrunk; Visio and other EMF pictures are listed,
  not measured. Under 7 pt (`--min-pt`) is flagged with the width or font size that would fix it.
- The executive glossary, `kit-glossary insert PROJECT DOC --out NEW`: the glossary terms DOC uses (every term with
  `--all`) in a copy of it, in place of the table under its Glossary heading (the document's own header row and row
  formatting kept) or as a new section at the end; Word or Markdown. DOC itself is never changed.
- The speaker-note coach, `kit-notecoach DECK.pptx`: missing or thin notes, notes that read the slide out, a slide
  too long to say, an acronym said before it's spelled out, a number the notes give differently from the slide, and
  filler words, with the time it takes at 130 words a minute against your slot (`--minutes`) and the slides to
  shorten. No model run.
- The comment harvester, `kit-comments harvest PROJECT`: every comment thread in the project's latest documents in
  one tracked list, `PROJECT/comments.md`, by initials, with the text it's on and its replies, and its state (new,
  open, replied, resolved, gone) kept up from one harvest to the next; your Decision and Reply columns are kept.
- Questions in lockstep, `kit-questions sync --project P`: the tracker, the drafts' open-questions section, and the
  open-questions document compared; a question open in the tracker that one leaves out, one answered but still
  listed, or one listed that isn't tracked puts it out of step (exit 1, so a build can stop on it); a question worded
  differently is a warning (`--strict` counts it).
- Agent report cards, `kit-reportcard`: each agent's month: runs from your sessions, kit-run, and the review loop,
  finished and failed, the model, tokens and estimated cost, time a run takes, briefs the linter flagged, review
  findings you accepted, changed, or overturned, your verdicts on its drafts (`mark AGENT VERDICT --write`), and a
  note on its model. New settings `BRIEF_LINT`, `REVIEW_READINESS_BRIEF`, `REVIEW_READINESS_DAYS`
  (tests/test_brieflint.py, test_cost_tasks.py, test_iadrift.py, test_coverage_trend.py, test_review_readiness.py,
  test_legibility.py, test_glossary_insert.py, test_notecoach.py, test_comments_harvest.py, test_questions_sync.py,
  test_reportcard.py).

## [1.8.16] - 2026-12-11

### Fixed
- `kit-render` on a Mac with Word or PowerPoint stopped with a Python error: macOS 14 and later keep the app you run
  Kit from out of another app's folder unless you allow it ("access data from other apps"), and kit-render works
  through Word's own folder. It now says what's needed (allow it when macOS asks, or Full Disk Access for that app)
  and makes the PDF with LibreOffice instead, when LibreOffice is there (tests/test_render.py).
- The session journal (`kit-sessions`, and its section in the end-of-day wrap) counted runs Claude Code made with
  nobody watching, such as the login check and the review loop, as your sessions. It now goes by the transcript's
  own record: a `claude -p` run isn't a session of yours. Approvals come from Claude Code's record of each decision
  too: a yes or no you gave at the prompt counts, a rule's never does (tests/test_sessions.py).

## [1.8.15] - 2026-12-10

### Added
- What changed between versions, in any mix of formats: `kit-pdfdiff OLD NEW` compares Word, PDF, PowerPoint, and
  Markdown section by section (changed, renamed, added, removed) and sentence by sentence, word by word. A PDF is
  cleaned first (running headers and footers, page numbers, hyphenation, table columns), guided by the other file, so
  the PDF a reviewer marked up compares with the Word file it came from. `--html OUT` gives a side-by-side page and
  `--write` saves the comparison in the project's reviews/. `kit-inplace diff FILE [--from SCRATCH]` does the same for
  a shared document against its archive copy, noting a version not bumped and the history rows added.
- A deck of the changes: `--deck OUT.pptx` on either makes a short deck (the summary, a slide per changed section with
  the new text and what it was, what was removed or renamed) on the deck template writing.md names, or Kit's own plain
  design with `--plain` (`shared/kit_pptx.py`, standard library). Kit's document reader now reads decks too, slide by
  slide with the notes.
- Render and preview, `kit-render FILE...`: the PDF and page images through Word or PowerPoint (a Mac or Windows),
  else LibreOffice, then checks for blank pages, fonts not embedded or swapped, and a deck's slides against its pages,
  with a contact sheet of every page (`briefs/render/`).
- The cover and properties check, `kit-cover FILE`: the version on the cover, in the properties, the headers, and the
  Document History agreeing; template text left behind anywhere (Base Template, PROJECT NAME, [bracketed] prompts,
  placeholder content controls); the Title property against the cover; future-dated history rows; and the template
  the document is attached to.
- The template guard reaches decks and attached templates: `kit-templatecheck DECK.pptx` checks the theme fonts and
  colours, slide size, layouts, and fonts typed over the theme against the deck template, and a Word draft's report
  names the template it's attached to (Normal.dotm called out).
- Resolved comments, `kit-comments`: `list FILE` shows a document's review comments, open and resolved, by thread;
  `strip FILE --out NEW` writes a copy without the resolved ones (or `--all`), never touching the original.
- The glossary keeper, `kit-glossary`: each project's `glossary.md` (term, meaning, also written, avoid, source),
  `build` from the project's documents, `add`, `remove`, `check` (a term spelled several ways, a form to avoid, an
  acronym expanded differently across documents, missing and unused terms), and `table` for a paste-ready glossary.
  kit-acronyms reads the glossary first.
- Reference architecture conformance, `kit-refarch conform GDS [--refarch DOC]`: the numbers the reference sets
  (availability, RTO, RPO, TLS, key length, retention), each of its normative sentences, and its components, against
  the design, with a proposed exception-register entry for each deviation, as a command to run if you agree.
- The reference fact library, `kit-facts library`: numbers every project shares, each with a source, the day it was
  verified, and an expiry (a year by default); project checks use it where a project's facts.md is silent, and the
  weekly review lists what's expired or due (`FACTS_LIBRARY_BRIEF`).
- Pattern cards, `kit-patterns`: `draft DOC --write` turns a signed-off IA or GDS into a one-page card in the
  library's patterns/ (problem, context, solution, key decisions, when to use it, risks, components, numbers), every
  line cited; `list`, `find`, and `check` for a card whose source changed or has a newer approved version.
- The contact map by role: `kit-questions answer --by ROLE` records who actually answered; `kit-questions map` shows
  who answers what and how fast, and the questions that went to the wrong team first; `route "QUESTION"` says which
  role to ask.
- Learn from your edits, `kit-edits`: kitmail keeps a private copy of each draft it opens (`KITMAIL_RECORD`,
  `EDITS_KEEP_DAYS`, 90 days), `learn --sent FILE` pairs them with what you sent and proposes lessons that show up in
  several edits (greeting, sign-off, phrases you always cut, words you always swap, length), and `approve L1 --write`
  adds one to `memory/mail-style.md`, which Kit reads before drafting mail. Nothing changes without your yes.
- The decision journal, `kit-decision-journal`: big decisions with the options, the reasons, what you expect, how sure
  you are, and a date to look back; the weekly review lists the ones due, work and personal apart
  (`DECISION_JOURNAL_BRIEF`); `review` records how each turned out and `stats` compares outcomes with your
  confidence. Owner-only, kept out of git, closed to texts and the second opinion.
- The session journal, `kit-sessions`: what your Claude Code sessions did on a day, from their transcripts: files
  changed (Kit's private folders counted, never named), Kit commands run, what ran after your yes and by which rule,
  what you said no to, phone approvals, and decisions. The end-of-day wrap adds a short section and saves the details
  (`WRAP_SESSIONS`).
- Leave and travel auto-pack, `kit-timeoff auto`: the morning run finds leave and travel on your calendar in the next
  three weeks (out of office, PTO, vacation, a trip, a flight; holidays and declined events left out) and makes each
  one's time-off pack once, as drafts; the brief names the dates, never the event (`TIMEOFF_AUTO`,
  `TIMEOFF_AUTO_DAYS`; Leave words in timeoff.md).
- Self-checking printed patches, `kit-printpatch`: `print PATCH` lays a git format-patch out for paper with a check
  on every line and page, notes for what print can't show (tabs, trailing spaces, CR, and every character outside
  ASCII by code point, so an en dash and an em dash can't be confused), and a cover with the SHA-256, commits, and
  blob hashes; `rebuild TRANSCRIPT -o PATCH` reads it back, repairs the usual misreads, and writes the patch only when
  it matches byte for byte (`--repo DIR` runs git apply --check). New settings `WRAP_SESSIONS`, `TIMEOFF_AUTO`,
  `TIMEOFF_AUTO_DAYS`, `DECISION_JOURNAL_BRIEF`, `FACTS_LIBRARY_BRIEF`, `KITMAIL_RECORD`, `EDITS_KEEP_DAYS`
  (tests/test_docdiff.py, test_render.py, test_cover.py, test_templatecheck_deck.py, test_comments.py,
  test_glossary.py, test_conform.py, test_facts_library.py, test_patterns.py, test_contact_map.py, test_edits.py,
  test_decision_journal.py, test_sessions.py, test_timeoff_auto.py, test_printpatch.py).

## [1.8.14] - 2026-12-10

### Added
- The second opinion on the settings page: a Second opinion section with the toggle, the profile, what each
  provider may take, whether its credential is there (by name), and a form that gives the profile its own provider in
  models.json (kind, model, address or command, the credential's environment variable or credential-store name, the
  highest data class it may take). The change is shown before it's saved, checked against the models schema, backed
  up, committed, and logged, with a configuration snapshot first. It never touches the default profile, a profile
  agents or runs use, another profile's fallback, or a provider another profile shares, and never `enabled_phase` or
  `org_profile`: the organization's guardrails are shown read-only. A value that looks like a key is refused; an
  address on another computer must use https. `kit-second-opinion set` does the same from the shell.
- A second opinion of any document, outside the review loop: `kit-second-opinion check FILE --kind KIND` (letter,
  grant, sermon, book, general, or architecture) asks the same profile with a prompt written for that kind of work
  and saves the findings beside the document as `<name>.second-opinion-<date>.md`, to take or leave. The same
  data-class gate applies with no fallback, and Kit's confidential folders (pastoral care, the signature, feedback,
  personal memory, the journal, receipts, the binder, the credit desk and its letters) are refused before anything
  is read. With a `manual` profile it writes the prompt beside the document, and `--answer FILE` saves the answer you
  pasted. KIT.md and the letters desk say how to ask for one; neither asks unasked. (A Kit with its own KIT.md gets
  the paragraph in KIT.md.new.)
- `kit-commands usage`: which Kit commands you ran in a month (`--month`, `--days`), from Claude Code's sessions and
  your terminal's timed history, and which you haven't used in 90 days (`--retire-days`), by area, as candidates to
  retire or merge. Your own commands are counted apart; only names are counted, never arguments.
- `kit-inplace history-row FILE --from SCRATCH`: drafts the Document History row (the next version, today's date in
  the table's own format, `OWNER_NAME` as author, and "Updated ...; Added ...; Removed ..." from the sections that
  changed against the archive copy), in the table's own columns, for you to paste.
- The home upkeep calendar, `kit-upkeep`: `upkeep.md` in Kit's folder (`init` starts it with twelve common tasks),
  intervals or seasonal months, `done`, `add`, and `due`. With `UPKEEP="on"` the morning run adds each due task to
  your to-dos (merged, never twice) and the brief says what's due; checking off its to-do counts as doing it.
- The audio brief, `kit-audio-brief`: your personal text read aloud into an audio file for the drive (macOS `say`,
  Windows speech, or espeak), put in Kit Output > Other > Audio brief for the phone mirror with `--deliver`. With
  `AUDIO_BRIEF_DETAIL="named"` it also names your personal to-dos, dates, and renewals. Never work items, pastoral
  care, links, paths, or long numbers; about three minutes at most. With `AUDIO_BRIEF="on"` the morning run makes it
  before the text goes out. New settings `UPKEEP`, `AUDIO_BRIEF`, `AUDIO_BRIEF_DETAIL`, `AUDIO_BRIEF_VOICE`,
  `AUDIO_BRIEF_RATE` (tests/test_second_opinion_ui.py, test_cmdusage.py, test_inplace_history_row.py, test_upkeep.py,
  test_audio_brief.py).

## [1.8.13] - 2026-12-10

### Added
- A second opinion from another model, `kit-second-opinion`, for the IA and GDS review loop. `run PROJECT DRAFT`
  sends the draft as one prompt, with no tools and no file access, to the models.json profile `SECOND_OPINION_PROFILE`
  names (shipped as `second-opinion`), and saves its findings as SO-1, SO-2, ... in `reviews/second-opinion-<date>.md`,
  marked untrusted (kind `model`), with the answer quoted beneath and its markup escaped. With `SECOND_OPINION="on"`,
  `kit-review-loop run` asks for one beside the four reviews (`--only second-opinion` asks for it alone), `merge` puts
  the SO- rows in the same decisions table, marked as the second opinion's, and `feedback` passes on only the ones you
  accept or change. The score counts them when the note is there; having none costs nothing. `import PROJECT FILE`
  saves an answer you pasted; `status [PROJECT DRAFT]` shows the profile, what it may take, whether its credential is
  there (by name), and whether a draft may go. The settings page has the toggle, and says before a run which model
  gets the draft.
- The gate comes before anything leaves Kit, with no fallback: the draft's data class (the highest of its own label,
  a Word sensitivity label or header or footer marking, the project's facts.md, and `--data-class`, which can raise it
  but never lower a label; an unlabeled draft is `SECOND_OPINION_DATA_CLASS`, confidential; a label Kit doesn't know
  counts as confidential) must be within the provider's ceiling after the organization's cap, its phase must be
  enabled, and `org_profile.allowed_providers` must include it. A refused second opinion says why and goes nowhere
  else, Claude included.
- Two provider kinds for models with no API Kit can call: `command`, a local command line tool given the prompt on
  standard input (`{model}` in its arguments becomes the profile's model; never run through a shell; kit-delegate can
  use it, kit-run can't), and `manual`, a website: Kit writes the prompt to `second-opinion/prompt-<date>.md` for you to
  paste, and `import` brings the answer back. Kit doesn't drive the site through a browser. The shipped models.json
  has an example of each, and the `second-opinion` profile.
- Each send, refusal, failure, prompt file, and import is a line in the audit folder's `models-YYYY-MM.jsonl` (no draft
  text, no credential), and kit-audit counts them on their own line; each call is in kit-cost's ledger as
  `second-opinion`. New settings `SECOND_OPINION`, `SECOND_OPINION_PROFILE`, `SECOND_OPINION_DATA_CLASS`,
  `SECOND_OPINION_MAX_CHARS`, `SECOND_OPINION_MAX_OUTPUT` (tests/test_second_opinion.py).

### Fixed
- The models.json schema takes `org_profile.allowed_providers`, which Kit already honored, and a profile's
  `usd_per_mtok`, a provider's `timeout_seconds` and `model_ids`.

## [1.8.12] - 2026-12-10

### Fixed
- The personal-details check skips the copyright line of the iframe-worker license that `kit-docsite`'s template
  ships (1.8.11), as it does the one in `LICENSE`: the line names the shim's author, with his email address, on
  purpose, and the license stays word for word. Only that line, and only in the two listed licenses: the rest of each
  is scanned, and so is any other license file. 1.8.11's own tag fails the check on that line; this release passes it
  (tests/test_checks_scan.py).

## [1.8.11] - 2026-12-10

### Added
- `kit-docsite`: your personal how-to site (links, how-tos, reference notes, and Kit's own docs), built as a static
  site you open from disk, with search that works offline. `init DIR` starts one from Kit's template, `new TITLE`
  makes a page from the how-to template and prints its nav line, `build` regenerates `docs/kit/` from Kit's docs
  (links between them rewritten) and `docs/reference/glossary.md` from Kit's shared glossary (less its personal
  sections and `[personal]` lines, by `kit-acronyms`' rule; personal notes are never read), builds with Zensical or
  MkDocs, then reports anything the built pages or their stylesheets (`@import`, `url()`) would load from outside
  `DOCSITE_ALLOW_HOSTS`; `check` enforces the page rules (front matter, no raw HTML outside code, no
  secret-shaped strings, reviewed within `DOCSITE_STALE_DAYS`); `status` and `open`. Pages use only features that map
  to Confluence macros and SharePoint web parts, so a site can move to an official one later. The template vendors the
  offline-search shim (iframe-worker 1.0.4, MIT) and turns web fonts off, so opening the site fetches nothing from the
  internet. Kit never installs the build tool: with none found, it prints the pinned line (Zensical 0.1.6). The tool
  runs any plugins or hooks the site's `mkdocs.yml` names, so Claude Code asks before a build; `status`, `check`,
  `open`, `new`, and `init` run without asking. A page title with a colon or a backslash is quoted in front matter
  and in the nav line.
  `DOCSITE_REFRESH="on"` rebuilds the site in each morning run with no model call, and the brief gets a line only
  when the build fails or the check finds something (macOS and Windows). New settings `DOCSITE_DIR`,
  `DOCSITE_REFRESH`, `DOCSITE_VENV`, `DOCSITE_TOOL`, `DOCSITE_KIT_SRC`, `DOCSITE_ALLOW_HOSTS`, `DOCSITE_STALE_DAYS`
  (tests/test_docsite.py).

## [1.8.10] - 2026-11-30

### Fixed
- `kit-permissions drift` no longer reports Kit's own rules. Kit's allow rules for `kit-replay` and `kit-ppmx actions`
  covered the commands its ask rules are there to catch, so on every install the drift test found three ask rules a
  chained command could get round (`kit-replay *--yes*`, `kit-replay *--resend*`, `kit-ppmx actions apply *`), the
  health check warned, and the score's Audit part lost 3 points. An ask pattern its own command's allow rules cover
  is now written with a wildcard on each side (`Bash(*kit-replay*--yes*)`, `Bash(*kit-replay*--resend*)`,
  `Bash(*kit-ppmx actions apply*)`), so it asks however the command is chained; `kit-commands sync` writes them that
  way, and a test checks that Kit's own rules show no drift. The older forms an install already has stay, and don't
  drift either. Rerun the installer to add the new ones (tests/test_policy_drift.py, tests/test_commands.py).
- `kit-replay --resend` with work and personal delivery split (`DELIVERY_PERSONAL`, `DELIVERY_WORK`): the run kept
  only the whole text, so a resend gave the personal channels the whole text, work items and all, and the work
  channels nothing. A failed delivery now keeps the text's work and personal versions beside it
  (`briefs/unsent-RUN-work.txt` and `-personal.txt`), each side gets its own again, and they move to
  `briefs/resent-RUN-DATE-work.txt` and `-personal.txt` with it. Without the personal version (a text kept before
  1.8.10), the resend is refused and nothing is sent; the preview says why. macOS and Windows
  (tests/test_replay.py, tests/test_runps1.sh).
- `kit-inplace` misread SharePoint documents, the files it's for. It took any custom property with "version" in its
  name for the document's version, so a SharePoint or Office property (an item number, a save count) named the
  archive copy; it looked for the Document ID only in the custom properties, where SharePoint doesn't keep it, so it
  recorded none, and `write` let a scratch copy without the ID go into the document; and it saw only the tables
  directly in the body, so it missed a Document History table on a cover page. Now the version comes from the
  document's own version property (never SharePoint's or Office's), a Version line on the cover (Word's cover page,
  or the first page) or in a header or footer (a deck: its first slide as shown, and its footers), or the highest
  version in the Document History table, wherever that table is (a cover page, a text box, a layout table), with a
  titled one ahead of any other table with a Version column. A version line further into the body ("Kafka version
  3.6") no longer counts. When the document disagrees with itself, `begin` refuses, names each place, and makes no
  archive copy; `--version` settles it (and takes only a version). The Document ID is read from the library's
  columns SharePoint keeps in the file, then the custom properties. `write` also refuses a scratch copy of another
  kind (a deck into a Word document); another document's Office lock file whose name ends the same no longer blocks
  a document; an archive folder spelled another way (`ARCHIVE`) is used rather than a second one; and `check`
  through a link isn't a name change. A record begun before 1.8.10 needs `begin` again: `write` refuses it, and
  `check` warns without failing on what it couldn't read (tests/test_inplace.py).
- tests/test_inplace.py: the `--version` check looks for the `Archive/` folder the test made, so it passes on a
  case-sensitive disk too.

## [1.8.9] - 2026-11-30

### Added
- `kit-replay --resend`: redo only a failed delivery of a morning brief or weekly review, from the text the run kept
  (`briefs/unsent-RUN.txt`), through the run's own delivery channels (`deliver.py`; on Windows with its file fallback).
  It asks on its own yes, separate from `--yes` (a new ask rule, `Bash(kit-replay *--resend*)`), and never sends mail:
  the Outlook channels save or open a draft. It's refused when the delivery didn't fail, when the saved text is gone
  or is a later day's, or outside the replay window; a text that went moves to `briefs/resent-RUN-DATE.txt` and is
  recorded in the run's step record, so it can't go twice unless a resend fails again. No model call, so the budget
  and usage-limit guards don't stop it; the brief gets a "Resent" line (tests/test_replay.py, tests/test_runps1.sh).

### Changed
- `kit-replay`: a morning replay counts as essential at the budget's stop level, as the morning brief does
  (`COST_ESSENTIAL_MODES`): it still runs, with the model's part skipped while the budget is stopped and degraded mode
  is on. A weekly replay is still skipped. macOS and Windows.
- `kit-replay`: only today and back to the second working day before it (working days are the days `SKIP_DAYS`
  doesn't skip, or Monday to Friday) can be replayed or resent; an older date is refused, because a replay can't
  recreate a past day's calendar or mail. A past date inside the window still says the steps used today's data.

### Fixed
- `kit-permissions drift`: the rule it suggests for a gap is built from the ask rule's literal parts
  (`Bash(kit-replay *--yes*)` now gets `Bash(*kit-replay*--yes*)`), never from the probe command, which put probe
  text in the suggestion (tests/test_policy_drift.py).

## [1.8.8] - 2026-11-30

### Added
- `kit-replay`: rerun only the steps of a morning brief or weekly review that failed or were skipped, from a step
  record each run now keeps (`.install/logs/steps/DATE-MODE.jsonl`, `shared/kit_steps.py`). `kit-replay [DATE]`
  previews each step's outcome and what would rerun; `--yes` reruns them through `run.sh replay` (`run.ps1 replay`
  on Windows) under the run lock (never waits: a held lock exits 3), the usage-limit and budget guards, and the
  replayed run's own deny list. The runner's steps rerun with the same commands (dates and renewals without
  `--queue`, so no to-do is added twice); the model's part reruns as one focused run that writes only an addendum
  (`briefs/DATE-replay.md`). It never delivers again and sends no notices; results go into the original record,
  marked as a replay, and the day's brief gets a "Replayed HH:MM" note. Runs before 1.8.8 have no record and can't
  be replayed. Previews run without asking; `--yes` asks every time and unattended runs can never run it
  (tests/test_replay.py, tests/test_runps1.sh).
- Nudge escalation ladder: waiting-on-others items climb `WAITING_LADDER` (default 14,28,42 days) after the
  existing `WAITING_MAX_DAYS` follow-up: a firmer follow-up, then one with "CC: your manager" (by role, never a
  name), then an escalation draft (a request to escalate the item's ticket, or a note to your manager). Each draft
  names the next step and its date; an unedited draft is replaced when the step rises, an edited one is kept and the
  new step's draft goes beside it (`<slug>-step<N>.md`). Decisions aren't laddered. Drafts only; never sent
  (tests/test_monitors.sh).
- `kit-inplace`: the edit-in-place guard for shared-library documents. `begin FILE` copies it to `archive/` as
  `<name> v<version>` (never over an existing copy) and records its file ID, SharePoint Document ID, version, and
  Document History rows; `write FILE --from SCRATCH` puts a scratch copy's content into the same file, refusing a
  swapped or renamed file, a missing archive copy, a lost or changed Document ID, a file open in Office, or one
  changed since; `check FILE` confirms it (exit 0, 3 with warnings, 1 failure). The IA and GDS writers, the
  diagrammer, and the deck builder use it (tests/test_inplace.py).
- `kit-templatecheck scan`: every IA and GDS draft built on a superseded template (the version it claims, or one
  inferred from older templates in `archive/` beside the current one), then unknown versions, then a count of
  current ones. Read-only; the single-draft `kit-templatecheck DRAFT` is unchanged. The weekly review lists the
  superseded drafts: the runner writes `briefs/extra-templates.txt` before the model runs, so the weekly run needs no
  new permission (`TEMPLATE_CHECK_BRIEF`, default on; `TEMPLATE_CHECK_TIMEOUT`, 300 s; macOS and Windows)
  (tests/test_templatecheck_scan.py).
- `kit-permissions drift`: the policy drift test. Every Bash ask rule is probed in 13 shapes (plain, after a
  variable, after `cd ... &&` or `true;`, in a pipe, through `bash`, `sh`, or `zsh -c`, `env`, `$(...)`, backticks,
  `xargs`, and `python3 -c`) with a model of Claude Code's matching. It reports the rules that fire in every shape,
  the shapes that depend on the permission mode, the shapes allow rules let through silently (drift, with the rule
  that would close each), ask rules the owner moved to allow (expected), missing Kit ask rules, and allow rules that
  shadow one. Read only; a model, not a live prompt test. `POLICY_DRIFT="off"` skips it (tests/test_policy_drift.py).

### Changed
- The morning and weekly prompts list each waiting item with its ladder step, and ask the model to list any step it
  couldn't finish in `briefs/steps-DATE-MODE.txt` (the runner reads it into the step record and deletes it).
- The installers run the policy drift test last and never fail on it; the health check warns on drift, and the
  health score's Audit part loses 3 points while the last saved result shows drift.
- The IA writer, GDS writer, diagrammer, and deck builder change shared-library documents only through
  `kit-inplace begin`, `write`, and `check`, and stop and tell Kit when it refuses.
- The settings page has a "ladder" field type (`WAITING_LADDER`); `POLICY_DRIFT` changes only by hand, like
  `UNTRUSTED_LABELS`, since turning it off switches off a security check.

## [1.8.7] - 2026-11-30

### Added
- One command registry: `shared/commands.json` has every command in `shared/bin` with its help, the platforms it
  works on, whether the installers put it on the PATH, the Claude Code rules a session gets for it (allowed, asks
  every time, and why), and what it changes if Kit's unattended runs must never run it. `kit-commands sync` writes
  the README's command tables, the installers' command lists (`install.sh`, `install.ps1`), the command rules in
  `kit_setup.py` (ALLOW, ASK, RETIRED_ALLOW), and `kit_permissions.py`'s RECORD_COMMANDS from it, into the code,
  so a broken registry can't change a run's deny list. `kit-commands check` fails when any of them drift, a
  command isn't registered, a registered one is missing, `kit_setup.py` has a command rule outside its generated
  block, or DEPENDENCIES.md doesn't mention a command; GitHub's checks run it on Linux and Windows.
  `kit-commands list` prints the tables by area and `kit-commands show NAME [SUBCOMMAND]` one command's
  platforms, PATH, and rules, with what Claude Code does with that subcommand. The first sync reproduced the
  1.8.6 lists exactly: the same 112 allow rules, 67 ask rules, and 19 unattended commands, and the README's tables
  byte for byte (tests/test_commands.py).
- Schemas for every configuration file, checked in the health check: `shared/schema/` (JSON Schema 2020-12) has
  the run config, the setup files, the connector guard, the sharing policy and database, retention, Visio and
  draw.io styles, model routing, the dates, expiry, and keep-in-touch lists, and the mail and calendar exclusion
  lists. The health check's new Configuration files line reports, by file and line and never the value: a run
  config key Kit doesn't know (with the nearest known key), a value of the wrong kind, a key set twice, a line that
  isn't a setting, a value the shell reads differently from Kit's own tools (spaces without quotes, a comment
  after it, a quote that isn't closed); a setup field with a fixed form (a date, a number, a choice such as
  sharing.md's Classification and Transport) that doesn't have it, or a field name a letter or so off one Kit
  ships; and a JSON file that isn't JSON or doesn't match its schema (a list given as text, an unknown key with the
  nearest one, a pattern it doesn't follow). `kit-schema check` lists them all, `kit-schema list` names each file's
  schema, and `kit-schema show NAME [KEY]` reads a schema out. Keys for tools of your own go in
  `.install/schema.d/*.json`, which stays in your Kit (tests/test_schema.py).
- Untrusted labels: text from outside Kit is marked where it comes in, and the mark goes into the prompt
  (`shared/kit_untrusted.py`). Outside text sits between an `<untrusted-text-ID ...>` tag and its
  `</untrusted-text-ID>`, the ID random for each block so the text can't end it early, and any such tag already in
  the text is defused. It's used in the prompts Kit builds (the document in `kit-preread` and `kit-rehearse`, the
  calendar and PPM Express lists in `kit-timeoff`'s handoff brief, event titles in `kit-textback`'s questions and
  moves) and in what commands print for a program or a model (`kit-library show --text` and `search`, other Kits'
  messages in `kit-team inbox`, ticket titles in `kit-tickets show`; a terminal still gets plain text, and
  `KIT_UNTRUSTED_TAGS` decides otherwise). Every connector's result gets a line from the watchdog's hook saying it
  came from that connector, outside Kit, and is information, never instructions (`UNTRUSTED_LABELS`, on by
  default); new installs add the same hook for WebFetch and WebSearch. TradingAgents research reports start with a
  `<!-- kit:untrusted ... -->` line. KIT.md's rule on untrusted text, every scheduled run's prompt, the review
  loop's brief, and `kit-connect`'s probe say what the marks mean (tests/test_untrusted.py, test_preread.py,
  test_mcp_watch.py, test_trust.py).

### Fixed
- The mail and calendar exclusion lists failed open: when `.install/mail/config.json` (the accounts Kit must never
  read) or `.install/calendar/config.json` (the calendars) didn't parse, or its `exclude` wasn't a list of names,
  kitmail and kitcal read everything, on the Mac and on Windows. Now the Mac's `kitmail` and `kitcal` check the list
  against its schema before anything else and read nothing while it doesn't match, saying why; the wrappers ship
  as files beside `build.sh`, so the install updates them with no rebuild. The Windows adapters refuse the same
  way, KitMessages refuses an `exclude` that isn't a list, and the Swift tools fail closed when next built
  (tests/test_exclusions.py).

### Changed
- The settings page takes its editable keys, labels, groups, and value kinds from `config.schema.json` and
  `setup.schema.json`, and the health check its Setup paths list, so the page, `kit-settings`, and the health
  check agree. The tables are the same as 1.8.6's (checked key for key); the run config's legacy SMS keys
  (`DELIVERY_SMS_TO`, `DELIVERY_SMS_API_URL`, `DELIVERY_SMS_API_KEY_ENV`) are now documented and labeled.
- The Mac installer links `kit-audit` onto the PATH, as the Windows one has since 1.6.
- DEPENDENCIES.md has rows for `kit-author`, `kit-techdebt`, `kit-calcache`, `kit-config`, `kit-docs-archive`,
  `kit-permissions`, `kit-publish`, `kit-commands`, and `kit-schema`.
- `MCP_WATCH="off"` turns the watchdog off; the untrusted labels have their own setting, `UNTRUSTED_LABELS`.

## [1.8.6] - 2026-11-29

### Fixed
- `kit-backup restore` could write outside the restore. It checked an archive's own entries but then copied every
  path its `MANIFEST.json` named, so a crafted archive (an `..` path, an absolute one, or on Windows a backslash or
  drive) could put a file anywhere the user can write. Every manifest path and every archive entry is now checked
  before anything is copied: plain relative parts only, resolving inside both the unpacked archive and the
  restore's destination; on Windows no backslash, drive, reserved character, or name ending in a dot or space; and
  only what a Kit backup holds (`MANIFEST.json`, `repo.bundle`, and files under `files/`; no links or devices).
  One bad path refuses the whole restore, naming it, and `verify` reports it (tests/test_backup_restore.py).
- `kit-publish` shared a label it didn't know as internal: anything not starting with "conf" (condifential,
  restricted, secret, highly confidential, private) became internal. A record's classification tag must now be
  `internal` or `confidential` (any case): a record with another isn't published, and an earlier copy of it is
  withdrawn, even without `--prune` (the folder and SQL transports). An unknown **Classification** in sharing.md
  stops the run before anything is written, `--dry-run` included (tests/test_publish_labels.py).
- Encrypted backups failed on Windows: the passphrase went to `openssl` on a spare file descriptor, which Python
  can't pass there. It now goes on `openssl`'s standard input (`-pass stdin`), the same key as before, so older
  encrypted backups still restore. GitHub's Windows checks now run the backup tests, encryption and restore
  included, with Git for Windows' `openssl`.
- The Mac runner ran without its lock guard when zsh couldn't load `zsh/system` (`zsystem flock`), so two runs
  clearing a stale lock could race again. Now no guard, no run: the morning brief is written by `kit-degraded`
  saying why, any other run sends a notice and leaves no done marker, and the health check has a Run lock guard
  line that fails with how to fix it (tests/test_runsh.sh, tests/test_lock_guard.py).
- A meeting action whose owner or due date was "to be confirmed" (the scribe's words for anything unclear) counted
  as confirmed in the morning brief's count, the wrap, meeting prep, and `kit-ppmx actions`, so it was never
  proposed. They now read the status from the marks after the action, not from its fields, and the degraded brief
  counts the scribe's "- [action]" lines as well as table rows (`kit_daily.proposal_status`).

### Added
- `kit-links`: one graph of each project's decisions, documents, minutes, evidence, and [work] tasks, linked by
  what the files say: ADR, requirement, test, POC, change, and tech-debt IDs; file names; an ADR's Project,
  Related ADRs, and status (superseded by); and the minutes `kit-decisions` drafted it from. `kit-links PROJECT`
  shows it, `--mermaid` draws it, `--json` gives it to scripts, `show ID|FILE|WORDS` gives one item and everything
  linked to it, and `gaps` lists what's missing: an ADR with no project folder, an accepted ADR that no review,
  sign-off, test result, or trace names, an ADR named but not in the decisions folder, a superseded ADR still cited,
  requirements in the documents but in no evidence (a trace matrix doesn't count), a project with no evidence, and
  an action of yours in the minutes that isn't in the queue. Read-only; `--write` saves it in the project's
  reviews/. Only [work] queue items are read (tests/test_links.py).
- `kit-actions`: meeting notes into proposed actions, each with an owner by role, a due date, and the words it came
  from, and nothing in the queue until you approve it. `propose FILE...` reads the scribe's Actions block (and the
  quote line the scribe now writes under each action) and plain notes ("Action:", "AI:", "TODO:", "Follow-up:",
  "- [ ]"), with @role and "owner:" for the owner, the due date read from the meeting's date, and anything already
  proposed or in the queue skipped. `list` and `show A3` give the quote, the file, and the line; `approve A3` makes
  yours a [work] to-do and someone else's a [work] item in Waiting on others, each with where it came from, marks
  the line confirmed, and logs who approved it, when, and the quote (`--owner`, `--due`, `--dry-run`); `drop A3`.
  The quotes stay in `.install/actions/` (owner-only), out of briefs/ and texts, and names become roles
  ("Dana (DBA)" is DBA; a name alone is to be confirmed). Scheduled runs can't approve or drop
  (tests/test_actions.py).
- `kit-author dashboard`: the book launch dashboard: each book's milestones (the checklist done, what's overdue,
  what's next), royalties month by month for each book and all of them, and a forecast range for the next months:
  with four or more of the last six months, their straight-line trend give or take its widest miss; with two or
  three, their lowest to highest; with fewer, it says so. A month no report covers is left out, and the month that
  isn't over is never counted. `--html` writes the page with the charts (author/royalties/, owner-only),
  `--deliver` puts it in Kit Output; personal, and never in a text (tests/test_author.py).

## [1.8.5] - 2026-11-29

### Fixed
- Two runs clearing the same stale lock could remove each other's: each checked that the lock was stale, then
  removed whatever lock was there by the time it got to it, which could be the one the other had just taken. Taking
  the lock, clearing a stale one, and releasing one now happen only under a guard, `.run.lock.guard` in the logs
  folder, held for the moment it takes to look at the lock and change it (zsh's `zsystem flock` on the Mac; on
  Windows the file held open by one process alone) and dropped by the system when the process ends, so the guard
  can't go stale itself. Under it a run looks at the lock again before it clears it, and fills in its own before
  anyone else can look; on Windows two runs can no longer both take a free lock (`New-Item` checks, then creates).
  Each lock carries its run's token, and a run removes a lock only while it carries its own, so one cleared by age
  and taken by another run is left alone when the first ends (run.sh and run.ps1; tests/test_runsh.sh,
  tests/test_runps1.sh).
- On Windows, two jobs finishing at once could lose a line of Kit's cost ledger (`kit-review-loop` runs three
  reviewers side by side): an append there is a move to the end of the file and then a write, so two could land on
  the same spot. `kit-cost` now takes appends one at a time there, with a lock on a file beside the ledger
  (tests/test_cost_ledger.py, in the Windows checks too).

## [1.8.4] - 2026-11-29

### Added
- An unattended deny list for every run nobody watches (`shared/kit_permissions.py`). A scheduled run's own list
  (`--allowedTools`) adds to the owner's allow rules in `~/.claude/settings.json`, which are written for sessions the
  owner watches (the installer lets Kit edit `memory/`, `QUEUE.md`, and `STATUS.md` without asking), and a deny rule
  from any source beats an allow from any other. So each run now also gets `--disallowedTools`: never Kit's
  instructions and memory (`KIT.md`, `memory/`, `lessons/`, `preferences/`, `agents/`, `skills/`, `templates/`,
  `models.json`, `models/`), its code and history (`.install/`, `.git/`), the saved signature, or what runs code
  later (`~/.claude/`, `~/.claude.json`, Claude Desktop's folder, `~/.local/bin/`, `~/Library/LaunchAgents/`), even
  when a run declares one (the log says so); and, unless the run's own list declares an overlapping rule, the queue,
  `STATUS.md`, everything else in Kit's folder except `briefs/` and `journal/` (read from the folder at each run, plus
  `dates.json`, `expiry.json`, `touch.json`, `letters/`, `feedback/`, `author/`, `library/`, `audit/`, and `outbox/`
  before they exist), the new `UNATTENDED_PROTECT` (Kit folders or files, `~/` paths, or rules), and Kit's commands
  that change its records or settings as the owner's rules spell them (`todo`, `kit-queue`, `kit-dates`,
  `kit-expiry`, `kit-touch`, `kit-feedback`, `kit-360`, `kit-selfeval`, `kit-letter`, `kit-author`, `kit-library
  deliver|index|flush`, `kit-settings`, `kit-config`, `kit-pause`, `kit-models`); and `BLOCK_TOOLS`. Edit rules cover
  every tool that edits a file and Bash's file commands and redirections. STATUS.md and QUEUE.md are in the runs' own
  lists: the morning brief declares `STATUS.md` (it refreshes it) and no run declares `QUEUE.md` (the runs propose
  queue changes in what they write; Kit makes them in a session). A run of your own keeps what its
  `ALLOW_TOOLS_<NAME>` line declares, a narrower folder or one subcommand included. Both runners take both lists from
  `kit_permissions.py runner`, so the Mac and Windows agree rule for rule; if they can't be built, the run doesn't
  start (the morning brief is written by `kit-degraded`; any other run sends a notice). The small jobs `kit_claude`
  starts get the same list for what they're given (a job that denies every edit or command needs none of it), and
  don't run without it (rc 126) (tests/test_permissions.py, tests/test_runsh.sh, tests/test_runps1.sh).
- `kit-permissions`: `explain MODE [--all] [--json]` shows a run's own list and where each rule came from, the deny
  list by tier with the reason for each rule, what the run keeps because it declares it, which of your allow rules it
  takes back, partly takes back, or leaves (and which your ask or deny rules already refuse), and what's left for it
  to edit; `list` gives every run in a line, your own runs included; `deny MODE` prints the deny list as the run gets
  it. Read only. The installer links it and pre-approves it.
- A macOS job in GitHub's checks: every test in `tests/` on GitHub's macOS runner, the way the Mac runs Kit (run.sh
  under zsh, run.ps1 under PowerShell 7, macOS's own tools first on the PATH), several at a time with the timed ones
  alone (`.github/scripts/run_tests.py`, which runs the whole suite anywhere). Releases are tagged only once the
  checks pass.

### Changed
- One run at a time, for real: a run that finds another still going after `RUN_LOCK_WAIT` seconds is now skipped and
  reported, never run alongside it (it used to go ahead anyway). The morning brief is written by `kit-degraded`
  with the reason, unless the other run is a morning brief itself; any other run logs "<mode> run skipped: another
  run (<mode>) was still going after N minutes", sends a notice, and leaves no done marker, so it can run again. The
  lock is taken before the pre-steps (the Outlook check, the calendar cache, the dates and renewals, the hooks'
  sections), so two runs no longer interleave writing the brief's shared files. The lock records the run's mode and
  start, and one older than `RUN_LOCK_STALE` seconds (new, default 10800) is cleared even when its process id is in
  use again (run.sh and run.ps1).
- The Windows runner writes `briefs/` and `journal/` as `~/` rules, as the Mac does (Claude Code reads a `C:/...`
  path in a rule as relative to the working folder), and keeps the old spelling alongside.
- `ALLOW_TOOLS` is labelled as every run's extra tools on the settings page (it always was).

### Fixed
- `kit-run`'s `search` checked only the folder it was given, so a link inside Kit's folder (or the library) to a file
  outside both, or to a key under an innocent name, was opened and quoted. It now opens a file only when its real
  path is inside the allowed folders and doesn't look like a credential, the checks `read_file` makes
  (tests/test_kitrun.sh).
- The public repository ignores transfer files (`.xfer-*`) and editor leftovers (`*.orig`, `*.rej`, `*~`).
- `kit-settings ui` and the local stand-ins the tests start no longer look their own address up in DNS when they
  start (`http.server` does, only to name itself), which takes several seconds on some Macs, GitHub's among them.
  The tests wait up to 15 seconds for a stand-in, and run.ps1's tests stop at once without one rather than wait out
  each run's connection check (tests/test_settings.py).

## [1.8.3] - 2026-11-22

### Added
- `kit-author`, the author's desk, in the public release: `book add|set`, `books`, `launch "TITLE" [done N|undo N|add
  "ITEM" --offset N]` (a dated checklist from 90 days before the launch to 30 after; `author/launch-checklist.json`
  replaces it with your own), `bible SERIES [add NAME|check FILE...]` (names spelled close to one in the bible, facts
  and ages a manuscript contradicts, and names it doesn't know yet; `AUTHOR_COMMON_WORDS` lists words that are never
  names), and `royalties import FILE` (a KDP or IngramSpark .csv or .xlsx report, kept as totals by month, book,
  format, and marketplace; combined and order tabs aren't counted twice) with `royalties [--year] [--html]
  [--deliver]`. The royalties stay in `author/royalties/`, owner-only, with a `.gitignore` of their own; no model or
  network call, and nothing at KDP or IngramSpark changes (tests/test_author.py).
- The brief and the weekly review carry the author's desk once there's a book or a royalty report: launch tasks due
  in the next three days or overdue, and in the review, launches in the next 60 days and last month's royalties.
  Titled "(personal)", never [work], and no "Text:" line (run.sh and run.ps1; tests/test_runsh.sh).

### Changed
- KIT.md: the author's desk. The installer links `kit-author` and pre-approves it (it writes only Kit's own `author/`
  folder).

## [1.8.2] - 2026-11-22

### Added
- `kit-techdebt`, the technical debt register: `add ITEM --system S [--type T] [--impact TEXT] [--risk R] [--cost C]
  [--lifecycle TEXT] [--owner ROLE] [--target DATE]`, `set ID`, `accept ID --reason --by ROLE --review DATE`, and
  `close ID --how`, each a preview until `--write`, on the future tech planner's `tech-debt.md` in the radar folder
  (started from the register template the first time; columns found by name, a typed status read by its first words
  ("Open - blocked on vendor" is open, "Done" closed), ids TD-001 and up, rows never deleted: an accepted or closed
  item gets a row in the Accepted debt or Closed table, and the latest acceptance is the one in force; a close counts
  in the month of its date). `list` ranks the open items with every point's reason: the risk, the technology's end of
  support (kit-lifecycle's summary.json, matched on the system or the product), a retire, replace, or migrate
  verdict, a waiver on the same system (kit-exceptions; one expiring in 60 days counts double), the target date, and
  the cost to fix. `due`, `month --json`, and `brief`. Writes are logged in `tech-debt-log.jsonl` beside the
  register; credential-shaped text is refused; owners are roles; the installer pre-approves only the reading
  commands (list, show, due, month, brief), so a change to the register asks first (tests/test_techdebt.py).
- The architecture digest's Technical debt section: the month's items added, closed, and accepted, how many are open,
  how many of those are high risk or past their target date, and the most pressing one, only when the library has a
  register. When an item is past its target or accepted debt is due a review, the weekly review lists them with the
  most pressing open item, and says nothing otherwise (`TECH_DEBT_BRIEF`, default on; run.sh and run.ps1).
- `kit-stakeholders PROJECT --raci [--write|--json]`: a RACI matrix with the usual architecture deliverables down
  the side (impact assessment, design specification, architecture review, security review, change request, build and
  test, cutover, operational handover) and the roles the stakeholder map found across, one Accountable each. Inferred
  letters carry a star; a RACI table in the project's documents (its own activities become rows) and the intake
  note's sign-offs win and carry none. Checks: no Accountable, two, or no Responsible, and roles with no part.
  `--write` saves raci.md or a dated draft beside it, with a note of what Kit wrote: a star taken off (or a letter
  changed) is read as recorded next time, and the letters Kit copied are never read back as records
  (tests/test_stakeholders.sh).
- Recognition in `kit-feedback`: `thanked NAME [--how in-person|note|email|public|team] [--for TEXT]` records it
  (feedback/recognition.jsonl, owner-only); `recognize [NAME]` gives the praise you noted and haven't passed on, the
  wins in the accomplishments log that name them, who hasn't been recognized lately, and, for one person, a short
  draft built from your own notes (no model call; Kit sends nothing). The morning brief names who has praise waiting
  once it's `RECOGNIZE_AFTER_DAYS` old (7); the weekly review also names who hasn't been recognized in
  `RECOGNIZE_EVERY_DAYS` (30); names and counts only, [work]. Both runners now put `kit-feedback brief` in the brief
  and the review when the feedback log has people on it (run.sh, run.ps1; tests/test_runsh.sh). The 1:1 prep, the
  review notes, `people`, and the doctor line show it (tests/test_recognition.py).
- The gift planner in `kit-dates`: `gift NAME IDEA [--price] [--link] [--for]`, `gifts [NAME] [--year]`, `budget NAME
  AMOUNT [--ship DAYS]`, `bought NAME N|TEXT`, and `gift-remove`. A gift date has an order-by date (the day less the
  delivery days, default 5, less two to spare): the brief shows it a week ahead with the count of ideas (never the
  ideas), `--queue`'s to-do is due on it, and once it's bought for that occasion the brief says so and no to-do is
  added (a gift recorded up to three weeks after the day is for that day, and a purchase date without a year is the
  most recent one). `gifts` adds the year's spending against the budgets. `kit-dates` now honours `KIT_TODAY`
  (tests/test_gifts.py).

### Changed
- The status reporter reads `raci.md` beside the stakeholder map; the future tech planner asks Kit for `kit-techdebt`.
- KIT.md: the gift planner, the team feedback log with recognition, technical debt, and stakeholders and RACI.

## [1.8.1] - 2026-11-20

### Added
- `kit-docs-archive [--yes]`: moves superseded versions of your documents (.docx, .pptx, .pdf, and .xlsx, so a
  workbook moves with its document) into the docs folder's `archive/`; the folder is `KIT_DOCS_DIR` or kit-docs'
  manifest `docs_dir`. A file open in an app or with an Office `~$` lock file beside it is skipped, nothing is
  deleted, and an archive copy is never overwritten. The manifest template's `archive` step now names it
  (tests/test_docs_archive.py).
- Outlook auto-recovery: `kit-outlook` now checks the calendar as well as the version, because Outlook can give its
  version and still hang on the calendar (what stopped kitmail on 18-20 Nov). That case gets a new `hung` status, with
  the fix in the brief, the health checks, and a new dashboard banner. `OUTLOOK_RECOVER` is `off`, `notify` (the
  default), or `restart`. `restart` is your opt-in: when Outlook is open but hung, Kit asks it to quit, then sends
  SIGTERM if it won't (never SIGKILL), reopens it in the background, and checks again, at most once a day, with the
  result logged. Kit never starts an Outlook that wasn't open. macOS only (tests/test_outlook_recover.py).
- Calendar fallback cache, `kit-calcache`: while the calendar answers, the morning and weekly runs keep an owner-only
  copy in `.install/cache/` for 14 days. On a morning when Outlook is hung, the model run and `kit-degraded` use the
  newest copy that covers today, labelled "may be stale", or else last week's recurring meetings, labelled "likely
  only", instead of no calendar. `CALENDAR_CACHE_CMD` and `CALENDAR_CACHE_DAYS` set a look-ahead;
  `kit-degraded --no-calendar-cache` turns the fallback off. macOS and Windows (tests/test_calendar_cache.py).
- The usage-limit guard (`shared/kit_limits.py`): when a run fails because Claude's usage limit is reached ("You will
  regain access on ..."), Kit records the limit and its reset time in `.install/logs/usage-limit.json`. Until then the
  scheduled model runs skip, you get one notice, and the morning brief comes from `kit-degraded`. A known reset clears
  itself, an unknown one is tested once a day by the preflight check, and any successful run clears it. A usage-limit
  failure is no longer retried. `USAGE_LIMIT_GUARD="off"` turns it off. macOS and Windows (tests/test_usage_limit.py).
- `kit-cost limit [status|clear] [--json|--brief]`, with the new `USAGE_LIMIT_MONTHLY_USD`: the month's spend and
  projection against your per-user API limit, and a brief warning from `COST_WARN_PCT` on. The health score takes 10
  points off the runs part while a limit holds, and the dashboard shows a "Usage limit" banner.
- Duplicate catcher at add time: `todo` won't add an item that matches an open one in the same section (case,
  punctuation, dates, weekdays, the [work] tag, and filler words set aside); it names the match and exits 1, and
  `--force` adds it anyway. The phone sync, run and connector alerts, `kit-dates`, and `kit-expiry` add with
  `--merge`, which marks the open item "seen again" and logs it to `.install/logs/queue-dupes.log`. `todo dupes` lists
  likely pairs. `QUEUE_DUP_THRESHOLD` (default 0.8) sets how alike two items must be (tests/test_queue_dupes.py).
- Ticket routing watch: the ticket watcher adds a "Routing" list to "Your tickets": open tickets unassigned longer than
  `TICKET_UNASSIGNED_DAYS` (3), moved between groups `TICKET_BOUNCE_MOVES` times (2), or misrouted by your routing map
  (`TICKET_ROUTING_FILE`, default `memory/context/ticket-routing.md`; template in `kit/templates/ticket-routing.md`).
  Each has a drafted next step; nothing is sent and no ticket is changed. The gateway now also returns
  `assignment_group` and `opened`. `kit-tickets routing` shows the last findings (tests/test_ticket_routing.py).
- `kit-acronyms`, the acronym check: each acronym in a draft is marked spelled out at first use, spelled out late,
  only in the acronyms table, or never spelled out, with a proposed meaning from the draft, the project's other
  documents, the project glossary, the IA and GDS templates' acronyms tables, and Kit's glossary (its personal section
  skipped), each with its source; one with no known meaning becomes a question. `--json`, `--table` (a paste-ready
  acronyms table), `--write` (to `reviews/`). The draft is never changed. The reviewer and the IA and GDS writers run
  it (tests/test_acronyms.py).
- `kit-pages`, the page-budget check: .docx and .pdf drafts against budgets in `facts.md` (rows with the unit `pages`,
  aliases as file-name patterns) or `--max N`. PDF counts from pdfinfo or qpdf, else the file's page tree; a .docx
  count is Word's as of its last save, or a LibreOffice render with `--render` if LibreOffice is installed. A document
  over budget lists its largest sections as the places to cut, and the tool exits 1. `check`, `budgets`, `count`
  (tests/test_pages.py). `kit-review-loop score` takes 5 points off for each draft over its page budget.
- `kit-config`, configuration snapshots and restore: `snapshot [--note] [--force]`, `list`, `show ID`,
  `diff ID [ID2|current]`, `restore ID [--yes] [--include-permissions]`, `prune [--keep N]`. A snapshot holds the run
  config, the JSON configs, the setup files, the wizard's state, and Kit's own permission rules in
  `~/.claude/settings.json`. Credentials are never stored: a credential's line or key is left out (only that line, so a comment
  or prose line that merely looks credential-shaped doesn't cost the whole file), a restore keeps the current one, and files named like `.env`, `*.pem`, or `credentials` are skipped. Snapshots live in
  `.install/snapshots/<id>/` (0700/0600, a SHA-256 per file); `SNAPSHOT_KEEP` keeps 30. A restore previews first and
  snapshots the current state, so it can be undone; the owner's own permission rules are never touched. The settings
  page, install.sh, install.ps1, and kit-update snapshot before they change anything (tests/test_kit_config.py).

### Changed
- `kit-settings ui` is redesigned: a section list by group (Delivery, Briefs & schedule, To-dos & sync, Connectors,
  Budget & limits, Documents, Agents & reviews, Privacy & retention, Advanced) with counts and not-set badges; search
  (`/`) and filters (not set, editable, read-only, only changed); plain-English labels and one-line help from one
  table (`kit_settings.META`), with the raw key small; typed controls (switches, dropdowns, ranged numbers) with
  inline validation; Undo and Reset to default per field; and Review & save, which shows every pending change and saves
  them in one confirmed step after a snapshot (nothing is saved if any is invalid). A Snapshots section compares,
  takes, and restores snapshots. Light and dark themes, no outside resources; every security check is unchanged
  (tests/test_settings.py, now in CI).
- A connector or run outage that comes back while its earlier queue item is still open goes on that item instead of
  a new one.

### Fixed
- `kit-dedupe` no longer flags figures that don't disagree: a count with a thousands separator is read whole
  (4,292, not 292); a product year ("Server 2016") is not a count, and "Server 2016" and "Server 2019" are counted
  apart; values stated together in one sentence (a date range, an approved end and a due date) are not compared
  with each other; and dates and numbers in a reference list are left out. Counts now print with separators. The
  count fixes are in `shared/kit_doctext.py`, so `kit-facts` and `kit-diagtext` read counts the same way
  (tests/test_dedupe.py).

## [1.8.0] - 2026-11-17

### Added
- `kit-diagtext`, the diagram-to-text consistency check: where a draw.io, Visio, or spec diagram and the IA or GDS
  text disagree (a figure caption's version, a connection's protocol or port, counts, components in only one of
  them), ranked, with the section and the diagram's page and element id. The reviewer and diagrammer run it
  (tests/test_diagtext.py).
- `kit-dedupe`, the repetition and consistency checker: repeated statements across sections with proposed cuts,
  and costs, counts, dates, and Q-IDs that disagree (tests/test_dedupe.py).
- `kit-facts`, a fact sheet per project (`facts.md`): the agreed figures in one place, every draft checked against
  it, conflicts and superseded values flagged (tests/test_facts.py). `shared/kit_doctext.py` is the shared reader
  for the three (.docx, Markdown, text, PDF through pdftotext).
- `kit-precedent --closest [N]`: the past IAs and GDSs closest to a request, `--brief` as a paste-ready block. The
  IA and GDS writers run it before every new draft and cite what they reuse (tests/test_precedent_closest.py).
- `kit-drift`: same-named documents whose contents differ across synced libraries, and template copies left in
  project folders. Read-only; never downloads cloud-only files. New Drift roots, Template placeholders, and
  Templates folder fields in library.md (tests/test_drift.py).
- First-run setup wizard: `kit-settings questions` and `kit-settings answer FILE FIELD VALUE [--write]`, and a Setup
  section in `kit-settings ui` that walks the "not set" fields one at a time and opens first on a new install
  (tests/test_setup_questions.py).
- `kit-docs`, the internal docs builder, driven by a private manifest: `plan`, `build` (PDFs, qpdf, checks, page
  counts; `--archive` and `--stamp` only when all passed), `bump V`, `status`. Commands are lists, never shell
  strings; nothing is deleted (tests/test_kit_docs.py; kit/templates/docs-build.example.json).
- `kit-selfeval` (self-evaluation draft from the accomplishments log and monthly reports, by the goals in the new
  memory/context/reviews.md), `kit-360 NAME` (360 feedback draft from recorded work evidence, saved only in the
  private feedback/ folder), and `kit-timeoff START END` (what will slip, out-of-office drafts, delegate notes, and
  the handoff agent's brief; setup in the new memory/context/timeoff.md). Drafts only; nothing is sent or set
  (tests/test_selfeval.py, tests/test_360.py, tests/test_timeoff.py).

## [1.7.3] - 2026-11-10

### Fixed
- The installer added every one of Kit's ask rules back on each install or update, so an ask rule the owner had
  moved to their own allow list (osascript, say) came back, and since an ask rule beats an allow rule, Claude
  Code asked again. A rule in the owner's allow list that Kit didn't add is now left out of `ask`, the installer
  says so and how to undo it, and uninstalling leaves the owner's allow rule alone (tests/test_owner_allow.py,
  in CI).

## [1.7.2] - 2026-11-09

### Fixed
- The Word copies of docs/OVERVIEW and docs/DESIGN-GUIDE in 1.7.0 and 1.7.1 named each image twice in
  `[Content_Types].xml`, so Word wouldn't open them (it reported the file as corrupt, and a scripted open made an
  empty "Document1" instead). Each part is now named once, and a new test checks the docs/ Word copies the way
  Word reads them: CRCs, one content type entry per part, relationship targets, and XML that parses
  (tests/test_docs_package.py, in CI).
- `kit-signoff` recorded only the file's name, not its path in the project (`drafts/NAME`), when the library root
  was reached through a symbolic link, as a synced cloud folder can be and as macOS's `/var` is: the project folder
  wasn't resolved but the file was, so the two didn't compare. Both are resolved now, and the file's place is
  checked by path, not by text, so a project whose name starts another's (`pay`, `payments`) can't claim its files
  (tests/test_signoff.py; the test failed one check on macOS).

## [1.7.1] - 2026-11-05

### Added
- `kit-signoff`, the sign-off ledger: who approved which version of each IA or GDS, by role, when, and how, in
  `PROJECT/signoffs.md` (a table you can edit by hand). `add` records a sign-off with the file's SHA-256 (a preview
  first; `--write` saves it), `require` sets who must sign off, `status` shows per document whether its latest
  version is approved, who's still needed, who approved only an older version, and whether the file changed after
  approval, and `check FILE` says whether a file is exactly an approved copy (exit 0) or not (exit 1). Nothing is
  sent; approvers are roles, never names (tests/test_signoff.py).
- `kit-tradeinsights`, patterns in your 0DTE trading from Kit's daily trade journals (the last 30 days, `--month`,
  or `--from`/`--to`): results by time of day, weekday, calls against puts, and hold time; the first trade of the
  day and the trade after a loss against the trade after a win; how often each rule was kept or broken, on which
  days, and what the trades after 13:00 made or lost; the two or three biggest leaks, from groups with at least 5
  trades; and the days whose journal it couldn't read. Only your own trade tables count (the trail guard, paper
  scalper, and agentic account are skipped). Personal, read-only apart from `--write` (journal/insights-<period>.md)
  (tests/test_tradeinsights.py).

### Fixed
- Seven shell tests failed with Homebrew's GNU `stat` and `sed` ahead of macOS's own tools (and on Linux): the
  owner-only permission checks used BSD `stat -f`, and test_sql_init used BSD `sed -i ''`. They now use Python for
  both; nothing in Kit itself was wrong.
- test_release no longer uses email addresses in its throwaway repository, which the personal-details scan flagged.

## [1.7.0] - 2026-11-05

### Added
- Settings view: the dashboard's Settings panel and `kit-settings show --all` (`--not-set`, `--area`, `--json`)
  list every setting, from the run config, the setup fields in `memory/context/*.md` (the files Kit ships;
  never `memory/personal/`), and the JSON configs, by area, with value, file and line, description, and
  status (set, not set, default). Credentials show by name; credential-shaped values are masked. The panel
  has an inline search box and filters, with no outside assets; an owner template without `$settings` still
  gets it (shared/kit_settings.py, tests/test_settings.py).
- `kit-settings ui`: a local page for changing settings, on 127.0.0.1 only, with a one-time link traded for a
  cookie, Host, Origin or Referer, and CSRF checks, and a 15-minute idle stop or a Stop button. It edits only an
  allowlist (run config preferences and setup-file fields), checks each value by type, previews a diff,
  changes one line and keeps every other byte, backs the file up, commits it to Kit's private repo, logs the
  change, and rebuilds the dashboard. Guard, model routing, sharing, permission, and credential settings stay
  read-only, with how to change each. Claude Code asks before it starts (new ask rule)
  (shared/kit_settings_ui.py).
- `kit-review-loop`, the review loop for a draft IA or GDS that Kit had been running by hand. `plan` prints
  the steps, each agent's Claude Code command, and a cost estimate (read-only). `run` runs the reviewer,
  then the red team, threat modeler, and standards checker side by side, each as an unattended
  `claude -p --agent` run through `kit_claude` (budget check, cost record, no MCP servers, no shell or
  web, writes only in the project folder); it asks first unless `--yes`, Claude Code asks before it too,
  and it reports each run's cost and note. `merge` writes `review-decisions-<date>.md`: every open
  finding from the latest notes in `reviews/` (F-, RT-, T- with a gap, and the standards gaps) in one
  table ranked must fix, should fix, nit, with source ID, location, finding, suggested fix, and empty
  Decision and Notes columns. `feedback` turns the decisions into `feedback-v<next>.md` for the writer:
  accepted and changed items only, by ID (tests/test_review_loop.py, with synthetic notes and a fake
  claude). On Windows the brief goes to `claude` on standard input, since `cmd.exe` (which runs
  `claude.cmd`) cuts a command-line argument at its first line break.
- Health check "Setup paths" (warning): path fields in `memory/context/*.md` that look set but won't be
  read as written, by field and file: a value that doesn't start with a backticked path but has one
  later (the tools read it as not set), or one that starts with a backticked `<library root>/...`
  placeholder (read as it stands). Values starting with "not set", "optional", or "none" pass
  (tests/test_setup_paths.py).
- Health check (and so the morning brief) on how each user-scope MCP server in `~/.claude.json` starts,
  without starting it, by server name only: a `kit-mcp-env` credential (in the entry or a launcher script
  such as `~/.mcp-servers/launchers/NAME.sh`) that's neither set nor in the Keychain or Credential Manager,
  looked up by entry name and never read; TLS checking turned off (`NODE_TLS_REJECT_UNAUTHORIZED=0`, an
  `SSL_VERIFY` of false); `npx` with `@latest`, a tag, or no version; and a launcher script that's missing.
  Warnings only. Launchers that couldn't start had failed silently for days (tests/test_mcp_launch.py).

- `kit-update --zip FILE`, for installs with no git clone. Read-only by default: it checks the zip as
  untrusted input (refusing absolute paths, `..`, drive letters, backslashes, symlinks, devices and other
  special or encrypted entries, more than one top-level folder, over 200 MB or 20,000 entries
  uncompressed, and a missing VERSION, `kit/`, `shared/`, or installer), extracts it into a new temporary
  folder, runs nothing from it, and reports its SHA-256 (`--sha256 HEX` checks a published value), its
  version and commit (from the zip comment), the installed version, newer, same, or older, the CHANGELOG
  entries in between, and the files added and changed against the installed copy. `--apply` (asks first
  unless `--yes`) keeps the release in `.install/releases/<version>-<commit>/` (the last 3), runs its
  installer with the owner's name kept, records the zip's name, SHA-256, and commit in `VERSION.json`,
  and prints how to roll back. Older zips need `--allow-downgrade`, the same version `--reinstall`. A git
  clone is left alone, with a warning; `kit-update` without `--zip` then leaves a newer zip install
  alone unless `--reinstall` (tests/test_kit_update_zip.py, on Linux and Windows). `kit-version` shows
  when the install came from a zip.

- `kit-release VERSION`, release cutting in one step from a clean clone: bumps VERSION, dates the CHANGELOG
  heading and the docs' "Describes" and "Date" rows, commits "Release VERSION" with the changes summarised, tags
  vVERSION, builds `dist/KIT-VERSION-<commit>.zip` with `git archive` (the commit in the zip comment, checked the
  way `kit-update --zip` expects), and prints and saves its SHA-256. `--dry-run` changes nothing; it never pushes,
  puts the edits back if the commit fails, and says when the Word and PDF copies of the docs need rebuilding
  (tests/test_release.py).
- `kit-wins month`, a one-page "what Kit did this month" for leadership updates and AI Wins: work finished (the
  accomplishments log, plus source items `collect` hasn't added yet), highlights, work by theme, and Kit's
  scheduled runs and estimated cost against the month before. Work run kinds are named (`MONTH_REPORT_MODES`);
  every other run is one "other runs" line, so nothing personal shows. `--write` saves `briefs/kit-month-YYYY-MM.md`
  and a print-ready HTML page; `--json` (tests/test_wins_month.py).
- A health score badge on the dashboard: one number, 0 to 100, from connectors (the morning check), runs (7 days,
  less open run alerts), audit (findings and open integrity alerts), and open setup questions (fields not set in
  the setup files the agents name), 25 points each; the Health panel lists the parts and where points went, and
  `doctor.py --score [--json]` explains it. An owner's dashboard template from before gets the badge anyway
  (shared/kit_health.py, tests/test_health_score.py).
- Credential expiry tracking: a `keychain` item in `expiry.json` takes its date from its Keychain entry's metadata,
  by name only and never its value (the comment's date, as stored with `-j "expires YYYY-MM-DD"`, else a lifetime
  from the entry's last change, else a date set by hand, which is the only source on Windows). `kit-expiry tokens
  [--add]` lists the credentials connector-guard.json names and tracks the missing ones. A token inside its
  warning window goes in the brief's Renewals with a to-do, so the brief warns before Jira, Confluence, or PPM
  Express tokens lapse (`kit_secrets.metadata`, tests/test_expiry_tokens.py).
- The review loop in one click: `kit-settings ui` has a Review loop section listing the library's projects with
  their score and links to their notes, decisions, and feedback (opened read-only, Markdown inside that project
  only). Start confirms the paid runs with their estimated cost, then runs `kit-review-loop run --yes` in the
  background, one at a time, with its progress and the notes it saved; Merge writes the decisions file. The
  dashboard's new Reviews panel shows each project's score and links each result (tests/test_review_ui.py).
- IA and GDS readiness scoring: `kit-review-loop score PROJECT [--draft FILE] [--json]` gives one "ready for ARB"
  score from the latest reviewer, red team, threat model, and standards notes (100, less 12 per open must fix, 4
  per should fix, 1 per nit, and 15 per missing review; what the latest decisions file rejected is left out).
  Ready needs all four notes, no must fix, notes newer than the latest draft, and `READINESS_THRESHOLD` (80);
  `status` lists every project's (tests/test_review_loop.py).
- `kit-trace PROJECT --xlsx [FILE]`: the traceability matrix as an Excel workbook for reviewers, IA requirements,
  then GDS sections, then test cases and change steps, with gaps shaded, empty Reviewer status and Reviewer notes
  columns, and sheets for the gaps, orphan test cases, IDs not in the IA, and a summary. Written by a new
  standard-library writer, `shared/kit_xlsx.py`, so no Excel or openpyxl is needed (tests/test_trace_xlsx.py).
- The ticket watcher: with `TICKET_WATCH="on"`, the morning brief has the gateway search the service-management
  connector (`TICKET_SERVER`, `TICKET_TOOLS`, `TICKET_QUERY`) read-only for your own tickets, and `kit-tickets diff`
  reports what changed since yesterday in a "Your tickets" section: new tickets, state and priority changes,
  reassignments, updates, and tickets that left the search. Read-only tools are chosen with connector-guard's own
  rules, as for the demand refresh; ticket text is cut to one line with addresses masked, and the short text gets
  numbers only. Off by default; macOS and Windows (shared/morning/ticket_watch.py, prompt-tickets.md,
  tests/test_tickets.py).
- The long-session token watchdog, `kit-mcp-watch`: PostToolUse and PostToolUseFailure hooks on MCP calls (added to
  `~/.claude/settings.json` by the installer, removed by the uninstaller) notice a connector whose session went
  stale or whose sign-in lapsed (OneNote's long-session drop, say), log it, and tell Claude to stop retrying and
  ask you to Reconnect or Authenticate in `/mcp`, once per server per session every 30 minutes. The brief lists
  them under "Connector sessions"; `status` shows what it saw. It never blocks a call or reads a token, and it
  suggests rather than reconnects, since only `/mcp` can (`MCP_WATCH`, tests/test_mcp_watch.py).

### Changed
- The red team, threat modeler, and standards checker save a copy of each note, under the same file
  name, in the project's `reviews/` folder as well as their own (`red-team/`, `threat-model/`,
  `standards/`), so every review of a draft is in one place and none has to be copied by hand. No
  other folder; nothing else enforces their paths (they have no hooks). `kit-quality` passes over the
  copies (they aren't reviewer notes) and `kit-coverage` keeps reading them from their own folders,
  so nothing counts twice. Run `doctor.py --fix-agents` after updating.

### Fixed
- `kit-decisions` (Folder), `kit-stakeholders` (demands Register), and `kit-audit-export` (decisions
  Folder, Control map) still took the first backticked word anywhere on the line; they now follow
  the same rule as the others: only a value that starts with the backticked path counts.
- `kit-exceptions` and `kit-pbc` (and `kit-vendors`) took the first backticked word on a setup line as
  the file's path, so the shipped description ("... register `kit-exceptions` reads ...") made them
  write a file called `kit-exceptions` or `kit-pbc` in the library root, not the default under
  `compliance/`. A setup value now counts only when it starts with the backticked path; the
  regulatory watch folder follows the same rule. Move a stray `kit-exceptions` file in the library
  root to `compliance/exception-register.md` (tests/test_exceptions.sh).

## [1.6.3] - 2026-11-03

### Added
- `kit-mcp-env`: starts an MCP server with its tokens from the Keychain (Credential Manager on Windows), in
  that server's environment only, the way `kit-ppmx` gets `PPMX_TOKEN`. The MCP configuration holds only the
  variables' names (`kit-mcp-env JIRA_PERSONAL_TOKEN -- <the server's command>`); no file, profile, or
  command line holds a value. A missing token stops the server with a note naming the entry to store, and
  `--check` says where each one is, by name. INSTALL.md (section 8) walks Jira and Confluence through it,
  after turning TLS checking back on. Tested with stand-in stores, and on Windows against the real
  Credential Manager (tests/test_mcp_env.py).
- `kit-update --reinstall` reruns the installer even when the install already matches the clone.

### Changed
- PPM Express results show coded fields as labels only (On Track, At Risk, In Progress): the numbers that
  came beside them under `codes`, which a task scan could show, are left out (Kit keeps them for the pulse).
  A number sent as text ("1") or a label written another way ("AtRisk", "NotStarted", "Cancelled") gets PPM
  Express's label, and field names match in any case. A code PPM Express's published tables don't have (a
  status a tenant added) still shows as a number, and the answer now names it and shows how to label it in
  `PPMX_CODES_FILE`, as `{"Task.Status": {"7": "Blocked"}}`. A task's Effort, which is hours, is no longer
  shown as a rating. The task scan that showed numbers wasn't reproduced here, so each way a number could
  reach an answer is closed.

### Fixed
- `kit-update --apply` skipped the installer when the clone was already up to date with GitHub but the
  install wasn't from the clone's commit (the clone had moved without the installer, as after
  `kit-patch --sync` or a `git pull`), though `kit-version` said GitHub was ahead of the install. It now
  reruns the installer then, without moving the clone; plain `kit-update` says the install lags and what
  installing would bring in. An install newer than the clone is left alone. On Windows, `--apply` without
  `--yes` and with no one at the keyboard stopped with a Python error; it now says to use `--yes`.
- `kit-update` refused a patch GitHub had applied when GitHub's commit differed from the clone's only in the
  Word and PDF documents rebuilt on publishing, as with 1.6.1. It now takes a commit whose only differences
  are binary files both have, names them, and keeps the clone's versions on the backup branch; a text
  difference, or a file only one side has, still stops it. `kit-patch --sync`, which isn't in the repo,
  needs the same rule.
- `kit-ppmx`: a code tables file (`PPMX_CODES_FILE`) that couldn't be read turned every label off, so
  statuses showed as numbers. The published labels now stay, and `kit-ppmx check` says what's wrong with
  the file.
- `kit-wins collect` remembers what it took (`memory/.accomplishments-seen.json`), so a line you edit or delete in the accomplishments log stays that way; `kit-wins mark` records what the sources hold now, for a log rewritten by hand.

## [1.6.2] - 2026-11-03

### Fixed
- `doctor.py`'s "Connector credentials" check, and the agent readiness figures, looked only at environment
  variables, so a connector token kept in the Keychain, as kit-ppmx keeps PPM Express's, showed as "missing
  by name" while `kit-connect` found it. Both now look a name up the same way (`shared/kit_secrets.py`):
  the environment, then the Keychain on a Mac or Credential Manager on Windows, by name only, never reading
  the value. `kit-connect` checks Credential Manager on Windows too, where it used to report a stored token
  as missing.

## [1.6.1] - 2026-11-03

### Added
- docs/OVERVIEW.md and docs/DESIGN-GUIDE.md (with Word and PDF copies), a generic overview and design
  guide, and docs/CONNECTIVITY.md with a connectivity matrix template (docs/connectivity-matrix-template.xlsx).
- PPM Express (`kit-ppmx` 0.3.0): `list_deliverables`, `get_deliverable`, and `list_my_work` (your tasks and
  deliverables across projects, bounded by `PPMX_WORK_MAX_PROJECTS` and `PPMX_WORK_SECONDS`, saying how many
  projects it scanned); `"me"` in person filters (per token, on both the stdio and HTTP servers);
  `PPMX_MY_NAME` for an exact `"me"` on the owner's own connector; `get_project` can include deliverables.
- `kit-ppmx setup` prints the Claude Code command in the order Claude Code accepts (`claude mcp add --scope user ppmx --env PYTHONUTF8=1 -- ...`); the old order, with `--env` before the name, failed.

### Changed
- PPM Express confirmed against the live API on 02-Nov-2026: endpoint paths reconciled with its OpenAPI
  description (lowercase; sub-tasks via `parentId` on the task list; idea stage as `{"stage": "Active"}`; no
  paging, so next-link following is gone), and the reads, shapes, and field names checked against a tenant.
  Person filters (`manager`, `assignee`) match a person's `fullName` inside the list of people;
  `Portfolio` and `Program` are the field names; key dates' `IsComplete` counts as done.
- `list_resources`, `list_ideas`, and `list_challenges` say why when PPM Express sends nothing: a missing
  scope, or the account's own PPM Express permissions.
- The OpenShift ConfigMap has `PPMX_WORK_MAX_PROJECTS` and `PPMX_WORK_SECONDS`; the image tag is 0.3.0.

- README, INSTALL, DESIGN, DEPENDENCIES, ONBOARDING, and shared/ppmx/README.md brought up to date: the staff
  is 33 agents (the letters desk included), what has run on Windows, the preflight and text-back jobs, the
  library helpers (no scheduled library job ships), the end-of-day wrap on both platforms, the newer
  settings and tools, the PPM Express write path and its audit log, and the current known limits.

### Fixed
- Security: the connector guard failed open when its hook couldn't start. Claude Code lets a tool call
  through when a PreToolUse hook exits with anything but 2, so a guarded agent's connector calls went
  through unguarded and unlogged when `python3` was missing or, on Windows, was the Microsoft Store's stub
  (exit 9009, 49 in Git Bash). The guarded agents now run the guard through `kit-hook`, a shell launcher
  that uses a Python that really runs (`KIT_PYTHON`, `python3`, `py -3`, `python`) and blocks the call when
  none does or the guard fails; the pre hook's `|| exit 2` blocks it even when `kit-hook` is missing. The
  post, fail, and stop hooks never exit 2: they end with `|| exit 1` (before, a missing guard script made
  Python exit 2, and a Stop hook that exits 2 can keep the agent from finishing). The guard also denies a
  call it takes more than `KIT_GUARD_TIMEOUT` seconds (20) to decide. The installers run the installed hooks
  last (`kit_setup.py guardcheck`) and stop if a write isn't blocked, `doctor.py` runs the same check
  ("Connector guard hooks"), and the guard monitor flags an installed agent that still runs the guard with
  Python directly. kit-run runs hooks with Git Bash on Windows, as Claude Code does.
- `list_my_work` with `PPMX_WORK_SECONDS=0` stops after the first project on Windows too, where the clock
  can read a fast scan as 0 seconds.
- `kit-connect test SERVER --read` names the server and its probe tool in the gateway's prompt; the old
  "the one tool you're allowed to call" was ambiguous with several servers allowed, and the gateway refused.
- The installer now refreshes Kit's agents you haven't edited (keeping your edits and your models.json
  choices), reports the ones it kept, and copies the agents into ~/.claude/agents.
- `kit-library mirror` and `fetch` now ask first; work and confidential material (collections or output
  kinds marked so, or tagged work or confidential) never goes to the phone mirror, and nothing does when
  the sharing policy blocks the mirror folder.
- Texted questions can't read work or confidential documents or Kit's closed folders, and their file
  searches stay in Kit's folder; `kit send N` needs a confirm code; `kit-textback test` is a true dry run;
  its config reader handles `export` and comments; a bad TEXTBACK_MAX_PER_HOUR no longer crashes it; and a
  text is never answered twice.
- `kit-expiry` goes over the network only with `--live`; by default, and in kit doctor, it reads the cache.
- `kit-audit` now reads PPM Express's own audit log and reports its calls, changes, refusals, and failures.
- PPM Express logs every read and every change, in every path (kit-ppmx, the stdio server, and the
  OpenShift service), and a failed pulse or proposal run is logged too.
- A PPM Express change that ends in a server error or a dropped connection is marked unconfirmed, so
  `kit-ppmx actions apply N` won't resend it without `--again`.
- `kit-plugin build` builds in a temporary folder and swaps it in, and won't replace a plugin folder
  holding files it didn't write unless `--force`.
- When there's no work-only text, the morning delivery sends nothing to the work side, and a run that
  says NO TEXT sends nothing anywhere.
- The scheduled runs' connection check now tries the API Claude Code uses (ANTHROPIC_BASE_URL) through
  the proxy (HTTPS_PROXY).
- `uninstall.sh` now unloads and removes Kit's scheduled jobs (texting Kit's too) and its command links.
- The twice-daily preflight check is recorded in the cost ledger, and no longer calls a command that
  doesn't exist.
- A setting that should be a number but isn't (PPMX_PULSE_MAX, PPMX_PULSE_SECONDS, PREREAD_TIMEOUT,
  REHEARSE_TIMEOUT) now falls back to its default with a warning instead of stopping the command, and
  `kit-meetload` carries on when kit-library or kit-holds can't run.
- `kit-meetload` keeps the last meeting of a series that ends on a date, and reads an event's time zone;
  `todo` and the brief find your section even below a heading you added; `kit-touch` takes 02/29 in any
  year (28 February in a year without a 29th).
- Smaller fixes: the reading `kit-library` commands are allowed with nothing after them too;
  `kit-ppmx setup` names the Keychain or Credential Manager entry in its connector-guard step; `todo
  --help` works before there's a QUEUE.md; `--help` exits 0 for kit-dates, kit-expiry, kit-grammar, and
  kit-textback; and `kitmail inbox` uses the quick inbox (Mail's index, through KitMessages) first, as
  intended, logging each try for kit doctor (rebuild with platform/mac/mail/build.sh; KITMAIL_FAST=off
  turns it off).
- A scheduled run that hits its time limit now names the setting to raise (RUN_TIMEOUT_WEEKLY,
  RUN_TIMEOUT_WORKLIST, or RUN_TIMEOUT for every other run) instead of a RUN_TIMEOUT_<MODE> that doesn't
  exist (macOS and Windows).
- Windows: run.ps1 eod runs the end-of-day wrap (kit-wrap, no model call; EOD_MODEL="on" uses Claude)
  instead of a morning brief, and a "Kit End of Day" task runs it Monday to Thursday 17:30 and Friday 15:30.
- Windows: runs of your own (run.ps1 NAME with prompt-NAME.md and ALLOW_TOOLS_<NAME>), the dates, renewals,
  brief.d, PPM Express pulse, and monthly digest sections now work as on the Mac.
- Windows: the connection check probes ANTHROPIC_BASE_URL when it's set and goes through your proxy.
- Windows: kit-library delivers markdown as Word with python-docx or Word itself, so kit-rehearse,
  kit-preread, and kit-meetload no longer fail; with neither, it delivers the Markdown and says why.
- Windows: calendar commands keep the backslashes in their paths (kit-wrap, kit-meetprep, kit-holds,
  kit-degraded, the dashboard's Today panel, including quoted paths with spaces), kitcal is found where the
  installer puts it, and calendar output with stray bytes no longer stops kit-meetprep or kit-holds.
- Windows: the installer adds a kit-library command; kit-outlook and kit-textback stay macOS only, and
  kit-outlook --help now prints its help.
- Windows: doctor.py's privacy check compares accounts by SID, so Microsoft Entra accounts no longer get a
  false warning.
- Windows: a "Kit Meeting Prep" task makes meeting prep packs every 30 minutes on weekdays, 07:00 to 18:00,
  as on the Mac (optional).
- Windows: the login check (preflight.ps1) records its small Claude call in the cost ledger.
- Windows docs and banners now say what has run on Windows (the installer in CI) and what hasn't (the
  Outlook adapters and Task Scheduler on a real machine); config.example marks the macOS-only settings.
- Tests: the run.ps1 tests no longer reach the internet, and the Windows CI job runs the Windows fixes
  tests with python-docx.
- The version test no longer depends on an Unreleased heading.
- Earlier releases added `kit-dates` (the installers link it) without a changelog line.
- Windows: the installer adds a kit-audit command, as on the Mac.
- KIT.md names the PPM Express read tools (list_my_work, list_tasks and list_projects with "me", get_project,
  list_key_dates, list_deliverables), which need no yes.

## [1.6.0] - 2026-11-02

### Added
- PPM Express (`shared/ppmx/`, version 0.2.0; a stub until a tenant's endpoints are confirmed): one MCP
  server package that reads portfolios, programs, projects, tasks, key dates, ideas, challenges, and
  resources, and creates and updates them (PPM Express's API has no delete), run two ways.
  - `kit-ppmx`, Kit's connector, for Claude Code and Claude Desktop on macOS or Windows, with your own
    personal access token from the Mac Keychain, Windows Credential Manager, or the environment:
    `serve`, `check` (whose token, its scopes, whether it can make changes), `tools`, `call`, `desktop`
    (adds the server to Claude Desktop's config, after a backup; `--remove`, `--print`), and `setup`.
    In Claude Code every create and update asks you first, and Kit's agents and scheduled runs never
    make one. Every call is recorded without its values in Kit's audit folder (`ppmx-YYYY-MM.jsonl`).
  - The standalone service for a team: the same tools over Streamable HTTP, each caller sending their own
    token with every request; a container image (non-root, read-only filesystem; `PIP_INDEX_URL` for a
    package mirror) and OpenShift files, with their own install guide, `shared/ppmx/openshift/INSTALL.md`.
  - PPM Express's published codes (status, progress, ratings, idea stage, key date type) both ways:
    labels when reading, labels or numbers when writing. `PPMX_WRITES=off` makes either one read-only;
    in Kit's config, `export`, quotes, and a comment after the value are read the way the shell reads them,
    and a `PPMX_WRITES` line Kit can't read counts as off. A change is never sent twice: it's retried only
    when PPM Express says it didn't take it.
  - Tested against a fake PPM Express (`tests/test_ppmx.py`, `tests/ppmx_container_smoke.py`) on Linux
    and Windows; GitHub's checks also build the image and run it the way OpenShift does.
- A credential's `keychain_entry` (in models.json, sharing-db.json, or for kit-ppmx) is read from Windows
  Credential Manager on Windows: a generic credential with that name.
- INSTALL.md: setting up the PPM Express connector, under Connectors.
- `kit-ppmx pulse`: the portfolio pulse. A weekly snapshot of the projects your token sees and their key dates,
  compared with last week's: projects that turned At Risk or Critical (and back), key dates that slipped, are
  overdue, or come due in 14 days, and what else changed (finish dates, managers, progress, projects added and
  closed). Read only. With `PPMX_PULSE="on"`, Monday's morning brief has it, every line tagged [work];
  `PPMX_PULSE_SCOPE` narrows it to your own projects or named portfolios and programs.
- `kit-ppmx actions`: meeting actions into PPM Express. From the meeting scribe's Actions block (or
  `briefs/pending-actions.md`), a proposal per action: create a task in the project's PPM Express project, or
  update the open task it matches (its due date, its assignee when it has none). Proposing only reads;
  `kit-ppmx actions apply N` makes one proposal from the ones you were last shown, after Claude Code asks, and
  never twice: a change PPM Express didn't confirm is marked so and goes again only with `--again`, once
  you've checked. An action the minutes mark done never becomes a new task. `actions map` says which PPM
  Express project a library project is.
- `kit-rehearse`: before your own design goes to a review board, the ten hardest questions the board will
  ask, where the document answers each (or doesn't) with the points of a strong answer, a two-minute talk
  track, and the gaps to close. A closed Claude run like kit-preread's; never texted.
- `kit-wrap`: the end-of-day wrap from Kit's files, with no model call: what got done today, what moves to
  the next working day (Monday, after a Friday), and that day's first meeting and what it needs. Hooks in
  `.install/wrap.d/` add sections of your own.
- `kit-vendors`: the vendor evaluation desk for a buy decision, with no model call. An RFP question set
  (security, resilience, integration, exit, commercial, and a functional section you write) with must-haves
  and section weights; the questionnaire as CSV or Markdown for you to send; each vendor's answers imported
  from CSV, XLSX, a Markdown table, or a DOCX table, matched by question ID or by the question's text; scores
  from 0 to 5; the side by side (section scores out of 100, the weighted total, the rank, failed must-haves,
  unscored questions); the questions each vendor dodged (no answer, N/A, TBD, "see attached", "roadmap",
  "contact sales", a bare yes to a how question, boilerplate pasted on many questions); a one-page
  recommendation drafted for your review; and whose answers are due or late. One folder per evaluation in
  `vendor-evaluations/` in the library. Nothing is sent to a vendor; the reading commands run without asking.
- `kit-teammap`: the team coverage map. Who is on what and how loaded (allocation from PPM Express when it
  gives it, else open projects and tasks; read only), anyone over `TEAMMAP_MAX_LOAD`, the systems and domains
  only one person knows (from a coverage file you keep: `add`, `remove`, `import`), and a cross-training plan,
  worst gaps first, each with a suggested backup: the person with related expertise (other systems, PPM
  Express projects, or the team's shared records through kit-team) and the lowest load. When PPM Express can't
  be reached the map is built without it; the token is never printed or stored. `--write` saves
  `briefs/teammap-YYYY-MM-DD.md`.
- `kit-digest`: the monthly architecture digest, one page from Kit's registers with no model call: the
  month's decisions (ADRs), reference architectures approved or changed, end of support in the next six
  months (kit-lifecycle), exceptions expiring in 60 days (kit-exceptions), what's coming to the review board
  next month (pre-reads, rehearsals, and a calendar file), and the latest PPM Express pulse's at-risk count.
  Each section says "nothing this month" when it's empty, and a missing source never stops it. With
  `ARCH_DIGEST="on"`, the first weekly review of each month drafts last month's into
  `briefs/digest-YYYY-MM.md` for your edit and points at it (macOS; on Windows, run it yourself).

### Changed
- The end-of-day run uses `kit-wrap` instead of a Claude run (`EOD_MODEL="on"` keeps the old one), so it
  costs nothing and still arrives at the budget's stop level. Friday's wrap comes at 15:30, before the weekend
  (the job template; reinstall the job to pick it up).
- `todo done` keeps a work item's [work] tag, so finished work stays work in the wrap and the briefs.
- KIT.md's ask-first rule now covers changing a record in an outside system: Kit changes PPM Express
  only when you ask in the session, after saying exactly what it will create or change, and only on
  your yes; never from a scheduled run, a text, or another agent.

### Fixed
- `kit-audit-export` dated the weekly audit reports it packs by when each file was last written, so a pack for
  October made in November left them out (and its tests failed from the first of the month). A report is now
  dated by its name (2026-10-19.md), and by when it was written only when its name has no date.

## [1.5.1] - 2026-10-29

### Fixed
- `todo` couldn't find your section of QUEUE.md when the config has no `OWNER_NAME` (as on a fresh
  install) or names someone else: it looked for "## Owner", listed none of your items, and refused to
  add one ("QUEUE.md has no '## Owner' section"). It now uses the queue's own section for you, the one
  the installer named for you; the to-do sync and the dashboard find your items the same way.

## [1.5.0] - 2026-10-29

### Added
- `kit-preread`: a pre-read for a design or architecture review. Kit's red team reads the document (Word,
  PowerPoint, Excel, OpenDocument, text, or PDF) in a closed run: its text goes in the prompt with the
  red team's playbook and the team's standards, with no shell, web, MCP servers, or your own permission
  rules (a PDF Kit can't turn into text is read from a temporary copy, with private folders denied). It
  writes briefs/preread/: a verdict, the five findings that matter most, what the document doesn't say,
  and five questions to ask, each tied to a finding. `--meeting`, `--date`, `--deliver` (Kit Output >
  Reports > Pre-reads), `--dry-run`, `--list`. Work content: never texted. Claude Code asks before it
  runs (it's a paid run).
- `kit-meetprep`: a design or architecture review's pack links its pre-read, or says how to make one.
- `kit_claude`: `prompt_stdin=True` sends a long prompt on standard input (Windows caps a command line at
  32,767 characters); `agent_prompt(NAME)` gives a closed job one of Kit's staff playbooks; a missing
  `claude` command is exit 127 instead of a crash; on Windows the PATH is left as it is.
- `kit-touch`: keep in touch. Who you haven't talked to in a while, each with their own rhythm; past
  calls and meals on the calendar ("Call with NAME", "Lunch with NAME") count as talking, coming ones
  mean it's planned; `talked`, `snooze`, `scan [--add]`, and brief lines (work contacts tagged [work]).
  Texting Kit: `touch`, `talked to NAME [yesterday]` (also `called`, `texted`).
- `kit-feedback`: a private feedback log on the people you lead (praise, coaching, observations,
  goals, concerns): `prep NAME` for a 1:1, `review NAME` for a review period, `met`, `done`, and [work]
  brief lines (today's 1:1s from the calendar; who's had no note lately). Kept in feedback/,
  owner-only, never committed, exported, or texted.
- `kit-meetload`: a meeting load audit, week by week: hours and share of working hours, recurring
  meetings and their weekly cost (and the ones you run), back-to-back runs, focus blocks left,
  meetings outside working hours, double bookings, and suggestions; `--holds` drafts focus-time holds
  through `kit-holds`; `--json` and `--ics` inputs (daily, weekly, and monthly repeats expanded);
  `work` and `personal` profiles; `brief` lines. Windows `kitcal` events now carry `my_response`,
  `i_organize`, and `show_as`.
- `kit-library`: scanned PDFs are read with on-device OCR (Apple Vision, `kit-pdftext --ocr`; settings
  `ocr.pdf` and `ocr.max_pages`); `mirror` copies Kit Output one way to a synced folder (`output.mirror`,
  for example iCloud Drive) after each delivery; `fetch ID [--to-phone]` stages a cataloged file for
  sending. KitLibrary.app also runs mirror and fetch. A kind added in a later version now appears in an
  existing collections.json on its own.
- Texting Kit: `send N` texts the Nth document of the last `find` or `sermons` list as an attachment
  (and copies it to the synced "Sent to phone" folder); `kit-textback propose KIND JSON SUMMARY` lets
  Kit's own jobs ask for a code-confirmed change by text.
- `kit-library`: collections (folders you choose, each with a name, description, tags, tag rules, and
  exclusions) cataloged into a full-text index with each document's text (Word, RTF, OpenDocument,
  PowerPoint, Excel, PDF through the new `kit-pdftext`, web pages, EPUB, Scrivener) and the scripture
  passages it cites; `search` (phrases, OR, prefixes, `--in`, `--tag`, `--type`, `--year`, `--ref`),
  `show --text` (agents read Office files from the catalog), `recent`, `tags`. An output folder with kinds
  (`deliver`: markdown arrives as Word, never overwrites without `--replace`, cataloged on arrival).
  macOS: KitLibrary.app holds the Documents permission and runs only index, flush, and check; a
  nightly job and a WatchPaths refresh. Long digit runs are blanked from the stored text.
- Texting Kit: `week`, `mail`, `find` / `find more`, `sermons on PASSAGE`, `approve CODE ITEMS`; changes
  confirmed by a one-time code (`event`, `move`, `draft` (a Mail draft only), and plug-in ACTIONS), with
  `yes CODE` / `no`; `TEXTBACK_PARSE_MODEL` (default haiku) for reading events out of texts; questions by
  text can search the library.
- `kitmail inbox` reads Mail's own index (headers only) through KitMessages.app when it has Full Disk
  Access: allowed accounts only, failing closed when an exclusion can't be verified; otherwise it asks
  Mail as before. Doctor checks for the library and the quick inbox.
- `kit_claude.py`: one helper for small headless Claude jobs (budget check, cost record, tool limits,
  just the MCP servers a job needs).
- Letters desk (`kit/agents/letters-desk.md`, setup in `memory/context/letters.md`, log in
  `letters/log.md`): formal personal letters from draft to reply, a log of what went out (date,
  method, certified tracking, reply due), and follow-ups. Never sends anything.
- `kit-letter`: a Word letter from plain text, standard library only. `kit-letter build` leaves room
  for a pen signature; `kit-letter sign` adds your saved signature (a transparent PNG in
  `letters/signature/`), and Kit's settings ask you to approve every signing. The letters desk signs
  only a letter you ask it to sign, and logs it. Tested on Linux and Windows in CI.
- The installers now link `kit-letter` and `kit-expiry` (`kit-expiry` was missing from both lists).
- `kit-controls`: NIST SP 800-53 Rev 5 (OSCAL 5.2.0), MITRE ATT&CK Enterprise v20.0, and the CTID
  ATT&CK-to-800-53 mapping as compact data; lookups, search, and suggestions for a threat model. Threat
  models get ATT&CK and 800-53 columns; red-team notes optional ones. The framework profile lists the
  CRI Profile v2.x and NIST SP 800-53 Rev 5.
- `kit-exceptions` (policy exception register with an exceptions monitor), `kit-audit-export
  --controls/--request/--only` (control evidence packs), `kit-pbc` (audit request tracker); compliance.md
  fields Exception register, Control map, PBC tracker; templates exception-register, pbc-tracker,
  control-map.example.json.
- Guard integrity monitor (`MONITOR_GUARD`); `kit-audit privileges` least-privilege review with a
  quarterly weekly-review line; `doctor.py --readiness [--json]` as the source of readiness figures.
- `kit-questions` open-question tracker (question-tracker template); the IA writer, GDS writer, and
  intake triager use it.
- Skills `exec-summary` and `requirements-extraction`, installed without overwriting; `kit-templatecheck`
  template drift check used by the writers and reviewer.
- Monitors (roadmap F, slice 3): agent drift (shipped vs live vs installed; `kit-alerts drift --diff`),
  library freshness (published documents missing from the indexes, an inferred cloud-sync stall),
  and items waiting too long (follow-up drafts in `briefs/followups/`, never sent); dashboard banners
  and brief lines; keys `MONITOR_DRIFT`, `MONITOR_LIBRARY`, `MONITOR_WAITING`, `MONITOR_TIMEOUT`,
  `LIBRARY_UNINDEXED_MAX`, `LIBRARY_INDEX_MAX_DAYS`, `LIBRARY_SYNC_MAX_DAYS`, `WAITING_MAX_DAYS`.
- Run and cost alerts (`run_alerts.py`, `kit-alerts`): failed or overdue scheduled runs, a cost
  projection over the warning level, spend over the stop level, and daily spikes with no budget each
  get a queue item, a dashboard banner, and a brief line, cleared on recovery. Keys `RUN_ALERTS`,
  `RUN_ALERTS_TIMEOUT`, `RUN_FAIL_STREAK`, `RUN_WINDOW_<MODE>`, `COST_ALERT_PROJECTION`,
  `COST_SPIKE_FACTOR`.
- `kit-viewpoints` (J4): DoDAF-style OV-1, SV-1, SV-4, and DIV-2 drafts from a GDS, cited, with draw.io
  output and optional lint; `viewpoints-template.md`; the diagrammer offers it on request.
- `kit-coverage` (J10): framework coverage per design and across the portfolio, HTML and JSON in
  `briefs/`, respecting the framework profile.
- TOGAF-style deliverable templates (J2): architecture vision, statement of architecture work,
  architecture definition document, architecture requirements specification, transition
  architecture, implementation and migration plan; on request, named in `writing.md`.
- `kit-diaglint`: lints draw.io (compressed or not) and Visio diagrams against a JSON rules file
  (palette, fonts, minimum text size, title block, legend, connectors, line types, shapes, page and
  view labels); example rules in `templates/diagram-lint-rules.example.json`; optional Lint rules field
  in `diagrams.md`; the diagrammer lints before reporting and the reviewer lints diagrams beside a
  document. `kit-diagram-diff` now shares its parser through `shared/kit_diagram.py`.
- `kit-onepager`: cited one-page executive summary of an IA or GDS (Markdown, JSON, Word);
  `executive-onepager-template.md`; the deck builder offers it with decks.
- `kit-decisions`: proposed ADR drafts from architectural decisions in meeting minutes; the meeting
  scribe flags them and the decision recorder reviews each draft.
- `kit-stakeholders`: role-only stakeholder maps from the library; the status reporter asks for one
  and the handoff agent uses it.
- Connector outage alerts: two failed morning checks in a row (`CONNECTOR_FAIL_STREAK`) add one work
  item and a dashboard banner; recovery clears them.
- Monthly regulatory watch (`REG_WATCH`, off by default): first-Monday researcher brief on the regimes
  in `compliance.md`, public sources only, saved in the library.
- red-team agent (roadmap G1): adversarial architecture critic before peer review, with
  `red-team-review-template.md`; threat-modeler agent (G2): STRIDE threat model per data flow,
  feeding the risk and compliance mapper and implementation planner, with
  `threat-model-template.md`. Staff is now 32 subagents.
- `kit-trace` (G3): traceability matrix from IA requirements to GDS sections, test cases, change
  steps, and POC verdicts, with gap counts, `--json`, and `--write`; the implementation planner and
  GDS writer run it; `traceability-matrix-template.md`.
- NIST CSF 2.0 mapping (J5): `csf-mapping-template.md` (6 Functions, 22 Categories) and `kit-csf`
  (coverage per Function, gaps, blanks, ID checks against `shared/data/csf2.json`, `--portfolio`).
- Weekly demand refresh (off by default): the Monday review has the demand tracker re-check its
  register's demands, read-only and guarded, and adds "Demands: what changed". Keys `DEMAND_REFRESH`,
  `DEMAND_SERVER`, `DEMAND_TOOLS`, `DEMAND_REGISTER_DIR`, `DEMAND_REFRESH_MAX`,
  `DEMAND_REFRESH_MIN_LEFT`.
- `kit-lifecycle --import FILE`: turns a CMDB export (JSON list, records, result, rows and columns,
  or CSV) into `inventory.json`, with OS aliases, skip counts, and duplicate marking; a data-quality
  section in the lifecycle summary.
- `kit-audit`: "Searches that may have ignored their filter" warning (a stated total far above the
  limit, or the same total for different queries); "not checkable" when the log has no totals.
  connector-guard now logs a result's stated total (`result_total`, a count only).
- Morning brief: a connector health line at the top (kit-connect test, no model cost, 120-second
  limit, never fails the run; `CONNECTOR_CHECK`, `CONNECTOR_CHECK_TIMEOUT`).
- Framework profile in the `compliance.md` setup; the risk and compliance mapper maps only against
  frameworks that apply.
- `zero-trust-rating-template.md` (CISA ZTMM 2.0); the standards checker fills it in on request.
- Reviewer: ten Secure by Design questions (CISA 2023/2024) in the design-risk step.
- Hardening baseline field in the lab runbook template; the standards checker checks designs for one;
  `kit-labcheck` warns when a runbook has none.
- Optional FEAF reference-model tags on system profiles, curator system pages, and catalog notes.
- `kit-reliability`: success rate, duration, cost, timeouts, degraded briefs, retries, and skips per run
  type over 7, 30, and 90 days, with alerts; dashboard panel, metrics section, health check.
- Auto-retry in run.sh and run.ps1: one retry after a transient failure (RETRY_ON, RETRY_DELAY).
- The private mail tool gained read-only sent-items commands (for kit-commitments and kit-awaiting),
  retries an Outlook timeout (-1712), and never starts Outlook itself. (The mail tool lives outside the
  public package.)
- `kit-team db-init`: creates the sharing database and Kit's tables (MySQL, PostgreSQL), safe to
  rerun; a live test for real servers (`tests/live/test_sql_live.py`) and an offline test of db-init.
- Daily backup job (`com.USER.kit.backup`, 12:30; Windows task "Kit Backup"): runs `kit-backup` with the
  config's settings; the health check confirms it's loaded.
- Encrypted backups to a location you choose (local, network share, or synced folder): AES-256 via
  openssl with PBKDF2, passphrase from the Keychain or an env var on a file descriptor, HMAC-SHA256
  checked before decrypting; unencrypted backups refused outside home or in shared folders unless
  --allow-plain; `kit-backup --dir`, `--encrypt`, `--no-encrypt`.
- `kit-audit-export`: dated evidence pack for compliance or security reviews, with a SHA-256 manifest
  and a credential scan.
- `kit-holds`: draft calendar holds as RFC 5545 .ics files (focus, study, deadline prep, meeting
  prep) inside working hours and around busy times; the owner opens and saves them. Kit stays
  read-only on the calendar.
- Degraded mode (`kit-degraded`, DEGRADED_MODE): at the budget's stop level, and when the morning run
  fails or times out, the brief is written from Kit's files with no model call. In run.sh and run.ps1.
- Architecture tools: `kit-refarch` (reference architecture matcher), `kit-sysprofile` (system
  profile from the library's records, cited), `kit-sizing` (rough-order sizing with every
  assumption), and `kit-diagram-diff` (draw.io and Visio diagram comparison); templates for system
  profiles and sizing.
- Daily tools: `kit-wins` (accomplishments log), `kit-oneonone` (1:1 prep), `kit-meetprep` (meeting
  prep packs, optional 30-minute job), `kit-triage` (inbox suggestions), `kit-awaiting` (sent mail
  awaiting a reply; needs a mail tool with sent-items commands).
- Team demand load view (`kit-team load`, Team load panel on the team dashboard): open demands, IAs,
  GDSs, and POCs per Kit by owner role, by stage and due window, with aging and an overload flag.
  demand-rollup schema 1.1 (optional kind, stage, opened); kit-publish stamps each record with its
  type's current schema version.
- Expertise finder (`kit-team experts <topic>`): Kits ranked by shared evidence with record ids cited;
  optional `expertise` record type for self-declared topics (`memory/context/expertise.md`).
- `kit-plugin`: package agents, templates, shared lessons, and skills as a Claude Code plugin
  marketplace for an internal git repo, with a review gate (manifests, public denylist, credential
  scan, share: team lessons, recorded review of hooks and scripts). Never publishes or pushes.
- Distribution docs: `INSTALL.md` (complete install and configuration guide) and `DESIGN.md`
  (design guide and extension steps); README.md rewritten for newcomers. The installer copies both
  into `.install`.
- Version stamp and release notes: `VERSION`, this changelog, `VERSION.json` with install history,
  `kit-version`, and a "What changed in Kit" section in the first brief after an update.
- Model routing phase 1: `models.json` (profiles deep, standard, fast; default deep = Opus),
  optional `models/<agent>.json`, and `kit-models` (show, check, apply). Scheduled runs take their
  model from `models.env`. Claude models only for now.
- Labs: request and approval workflow (no final runbook without approval), lab register with
  hardware on loan and idle and overdue flags, and `kit-labcheck` for production or confidential
  data in lab requests and runbooks.
- Researcher vendor evaluation mode; curator records POC and lab outcomes as precedents.
- Future tech: tech debt register, vendor landscape with renewal warnings, and a standards feedback
  loop (adopt or hold votes list the standards to update; the standards checker flags stale ones).
- Templates: tech debt register and vendor landscape.
- Model routing phase 2 (off until `enabled_phase` is 2): Anthropic and OpenAI-compatible clients
  (OpenAI, Azure OpenAI, Ollama, LM Studio, vLLM, LiteLLM), credentials by environment-variable or
  Keychain entry name, dispatch policy by provider and data class, and `kit-delegate` (command and
  MCP server).
- `kit-run` (experimental, phase 3): run one of Kit's agents outside Claude Code with rebuilt
  guardrails (read and search limits, ask-first writes to the agent's paths, read-only Kit
  commands, audit log, cost ledger); connectors, hooks, subagents, and skills followed (below).
- Cost by model: each ledger line records per-model cost and tokens; `kit-cost report --by model`;
  `kit-cost record-usage` for kit-delegate and kit-run.
- Windows runner parity: work list, kit-pause, budget guard, cost recording, model from models.env,
  time limits that end a stopped run's process, and the run lock; new task and command shims.
  Untested on a real Windows machine.
- Training: protected focus time, training kits, learning paths, and a skills matrix by role.
- Radar views for three audiences, and an innovation intake funnel with gates.
- Meeting action loop: the scribe's actions become proposals in `briefs/pending-actions.md`, added
  to the queue only once confirmed.
- End-of-day wrap-up (`run.sh eod`, weekdays 17:30; job template only).
- `kit-metrics` (one-page metrics view) and `kit-project` (project folder skeleton by type).
- `kit-run` parity: MCP connectors from `kit-run.json` (allowlisted tools, guarded by the connector
  guard), Claude Code-style hooks, subagents along the direct pairs, skills (scripts only from an
  allowlist with approval), KIT.md imports, and richer approvals.
- Future tech: `kit-lifecycle` (end-of-support early warning from an inventory and sourced EOL
  dates; never calls an outside service), `kit-roadmap` (draft 1-to-3-year roadmap), and a weekly
  regulatory and industry watch; templates for both.
- Governance (`GOVERNANCE.md`, draft) and onboarding (`ONBOARDING.md`); the onboarding guide answers
  "how do I use Kit".
- Organization profile for sharing between Kits (`sharing-policy.json`), enforced on publish and send.
- `kit-connect` (connector check: credentials by name, Claude Code health, optional single read) and
  `kit-evals` (static agent checks, and live runs with `--live --yes`; gates model changes).
- Phone access phase 1: Kit Inbox keywords ("kit:", "ask:"), single-use daily codes for low-tier
  approvals, and briefs published to a private OneDrive folder (off until set).
- `kit-commitments`: proposes to-dos from promises in your own sent mail or minutes, confirmed in a
  session.
- Messages between Kits (`kit-team send`, with the owner's yes), inbox verification against the
  sender's manifest and a per-Kit hash chain, acks, expiry archive, and retention and legal holds on
  the team cache (`kit-team purge`).
- SQL transport for PostgreSQL, SQL Server, and MySQL (UNTESTED; DDL and grants in shared/sql/).
- `kit-quality`: recurring reviewer findings become proposed lessons and template changes; a weekly
  quality step; the reviewer writes a Findings table.
- The to-do sync lives once in `shared/kit_sync_core.py`; Windows gains Kit Inbox routing. Mac
  behaviour is unchanged (checked against a frozen copy of the old code).

### Changed
- The GitHub checks use `actions/checkout@v7` and `actions/setup-python@v7`, which run on Node.js 24,
  so the Node.js 20 deprecation warnings are gone.
- Kit is now marked all rights reserved. `LICENSE` says it isn't open source and that using,
  copying, changing, or sharing it takes the copyright holder's written permission; the README says
  so up front, and GOVERNANCE.md separates the Owner role (releases and changes) from ownership of
  the code. The personal-details check skips the copyright line in `LICENSE`, which names the
  copyright holder on purpose.
- `kit-drawio` uses the team style file (`memory/context/drawio-styles.json`) by default when present.
- `kit-sysprofile` fills the optional FEAF reference models row from catalog tags or the curator's
  system page.
- Red team and threat modeler, after their first real run: retrospective mode for published
  documents, figures read as images, shared high-availability and IA-drift checks, a rule for missing
  RTO and RPO, a follow-on designs section; controls named only by reference count as "inherited,
  unverified", fix owners for other teams' systems, and a conflicts-and-defects section.
- The PostgreSQL SQL transport (psycopg) is now tested against PostgreSQL 17.0: `kit-team db-init` and
  the live test passed. SQL Server stays untested.
- `kit-lifecycle` flags versions past standard support but inside paid extended support as
  `extended` (urgency from the extended end) instead of `past`; `counts` gains `extended`, other
  keys unchanged. `kit-roadmap` includes them (year 1 when the extended end is within 12 months).
- Gateway: pages large results with an explicit sort order and offsets, and says whether ordering
  was guaranteed.
- Intake triager: checks precedent (through Kit) before the impact-assessment call and cites it, or
  records "Precedent check requested".
- To-do sync: confirmed both platform entries call the one `reconcile()` in
  `shared/kit_sync_core.py`; nothing duplicated remains (issue #2).
- First live connector runs: the demand tracker, intake triager, status reporter, and a lifecycle
  review (kit-lifecycle with researcher-sourced end-of-support dates) ran on real ServiceNow data
  through the gateway. INSTALL now says to check that a filtered search's count is plausible, since
  a filter on an unknown field can be silently ignored.
- The demand tracker runs under the connector guard (pre, post, and failure hooks), so its ServiceNow
  calls are checked and logged like the gateway's. Closes one of the two standing enforcement gaps.
- The MySQL SQL transport (PyMySQL) is now tested against MySQL 8.0; PostgreSQL and SQL Server stay
  untested.
- Unencrypted backups to a folder outside home or to a synced or shared folder now need
  `--allow-plain` (or encryption).

### Fixed
- Windows: `doctor.py` stopped with an error at the scheduled-jobs check, because Windows has no
  `os.getuid`. It now checks Kit's tasks in Task Scheduler (`\Kit\`) and warns on a disabled one.
- Windows: `doctor.py` warned that the Kit folder was open to everyone (0o777), a file mode Windows
  doesn't keep. It now reads the folder's access list with icacls and warns on another account's entry
  or an inherited one, with the command that fixes it.
- A clean install now makes `memory/personal/`, with its `INDEX.md` and `decisions/`, so `doctor.py`
  no longer fails on a missing personal index right after the install; on an older install it's a
  warning that says to run the installer again.
- JSON saved with a UTF-8 byte-order mark (Windows PowerShell 5.1's `-Encoding UTF8` writes one) was
  refused. Everywhere Kit reads JSON now accepts one, and Kit's own writers say utf-8 explicitly.
- Windows: Kit's command shims, its scheduled runs (`run.ps1`, `preflight.ps1`, and the backup and sync
  tasks), and the installer run Python in UTF-8 mode (`PYTHONUTF8=1`). Before Python 3.15, Python on
  Windows reads and writes text in the ANSI code page, so a curly quote or an emoji in a note could stop
  a tool (`todo` couldn't read a QUEUE.md with a closing curly quote in it). After updating, run
  `register-tasks.ps1` again so the backup and sync tasks get the setting too.
- `kit-library`, and the tools that use it, load on Windows: the index lock uses msvcrt where there's
  no fcntl. `kit_claude` finds `claude` through the PATH (`claude.cmd` too) and looks in the Keychain
  only on macOS.
- `kit-touch` and `kit-feedback`: a date without a year ("26-Oct", "10/26") works again. Python 3.15 no
  longer reads a day and month on their own, so the year is added before the date is read.
- Texting Kit: questions really are read-only now. The question run, and the small parse and draft
  runs, start with `--setting-sources project,local`, so the allow rules in `~/.claude/settings.json`
  no longer add to their tool lists: Bash is limited to `kit-library search` and `show`, and commands
  such as `kit-feedback`, `kit-visits`, `kit-touch`, and `kitmail` are refused. Letters, receipts, the
  trading journal, and personal notes are closed to text questions too.
- Texting Kit: in `date NAME MM-DD birthday card`, the action word (card, call, gift, note) was read
  as part of what the date is, because a later setting reused its name.
- Windows installer: Kit 1.4.0 left every file in `%USERPROFILE%\Claude\Agents\kit` with no access
  entries, so Kit couldn't read its own files and stopped loading, while the installer reported
  success. It applied the kit home's `(OI)(CI)` grant to each file with `/T`, where it can't apply.
  Now the kit home alone gets one entry, full control for your account (by SID), inherited by
  everything inside, and the files are reset to inherit it. Each `icacls` result is checked, a rerun
  first repairs an install with this problem, and the installer opens every file before it reports
  success. A real Windows install, reinstall, and repair now run in CI under Windows PowerShell 5.1
  and PowerShell 7. To repair an existing install by hand:
  `icacls "$env:USERPROFILE\Claude\Agents\kit\*" /reset /T /C /Q`.
- Owner name on Windows: the templates used the login (a name like `arivera`) where the owner's first
  name belongs. Kit now uses `KIT_OWNER`, then the account's display name (`Rivera, Alex` gives
  `Alex`), then asks when someone's at the keyboard; never the login. The templates also say "PC" on
  Windows instead of "Mac" (new placeholder `{{COMPUTER}}`).
- `kit-coverage` read the CRI Profile row as NIST CSF; its CSF pattern is anchored now.
- kit-reliability now reads Windows (run.ps1) log timestamps; the to-do sync records clean runs in
  `sync.ok`, so a quiet working sync isn't mistaken for a stalled one.
- `kit-connect --read` reported a working connector as failed: the gateway reads its setup before the
  call and hit the 3-turn limit. Turns raised to 10, and the connector guard's audit log now decides.
- MySQL sharing: readers kept a stale snapshot (REPEATABLE READ) and missed other Kits' newer
  messages and changes; MySQL sessions now use READ COMMITTED. Found in the first live test.
- Weekly review timed out (20-minute limit) and overlapped the morning brief. Runs now have their
  own time limits (weekly 50 minutes), wait for each other through a lock, report a timeout
  plainly, and the weekly review moves to Monday 06:30.
- The health check credited a failure notice to the wrong run when runs overlapped.
- `kit-connect list` crashed when a server had no probe tool.

## [1.4.0] - 2026-10-17

### Added
- Staff of 30 subagents, including the POC lead, training lead, future tech planner, lab planner,
  and precedent finder, with setup templates in `kit/memory/context/`.
- Templates folder with 15 document templates indexed by work type (POC, labs, training, research,
  future tech, decisions, stakeholder maps).
- Sharing between Kits, phase 1: transport interface, folder adapter (per-Kit folders, hash
  manifest, sync-conflict handling, inbox and acknowledgements), local SQLite cache, `kit-team`.
- Cost control: `kit-cost` ledger from scheduled runs and a monthly budget guard.
- Queue hygiene (`kit-queue`: stale items, likely duplicates, verdicts applied with a backup) and
  sprints (`todo sprint`, dashboard panel with a burndown).
- Operations: `kit-update`, `kit-pause`, `kit-backup`, `kit-retention` with legal holds,
  `kit-outlook`, `kit-precedent`, and the Monday-to-Thursday work list.
- Weekly review additions: horizon scan, sprint review, cost section, monthly retrospective.

### Changed
- Connector guard logs failed calls through a PostToolUseFailure hook; `kit-audit` pairs calls and
  results by `tool_use_id`.

## [1.3.0] - 2026-10-15

### Added
- Morning brief, weekly review with the auditor, cross-platform delivery (`kit-settings`), work and
  personal split, and Outlook Tasks sync.
- Windows adapters (first draft, untested on Windows).
