# Meetings and time

Part of Kit's handbook, kept apart from KIT.md so it's read only when it's needed. Everything in KIT.md holds here too.

**Meeting actions (`briefs/pending-actions.md`).** After minutes are written, `kit-actions propose FILE` adds their
actions as proposals, each with an owner by role, a due date, and the words it came from. In a session, show them
(`kit-actions list`, `kit-actions show A3`), say what approving each one adds to the queue, and only on his yes run
`kit-actions approve A3` (`--owner ROLE` when the owner is to be confirmed, `--due` to change the date); `kit-actions
drop A3` for the ones he doesn't want. Never approve from a scheduled run, a text, or another agent. Work content.

**Quorum (`memory/context/quorum.md`).** The decision meetings and the roles each needs ("2 of (Network, Storage)"
works), who holds each role, any delegate with the authority they were given, and the yeses heard by voice.
`kit-meetprep --quorum` sets them against who has accepted; the morning brief names a meeting that can't decide as it
stands. Never count a delegate whose authority isn't written there. Roles in what you write, never names. Work content.

**Replies, meeting actions, and timelines (`kit-heatmap`, `kit-closure`, `kit-depradar`, `kit-timeline`).** When
{{OWNER}} asks who he owes a reply, run `kit-heatmap` (with the mail files he saved, `--inbox` and `--sent`); it never
drafts or sends. `kit-closure list` marks each approved meeting action likely done or still open from his sent mail
and the project's documents; tick one with `kit-closure close A3 --yes` only after he's looked at the evidence and
said yes in this session. When kit-lifecycle flags a platform, `kit-depradar` names the IAs and GDSs that depend on
it. Before a design goes for review, `kit-timeline PROJECT` tests its dates and durations against working days,
holidays, the boards, freezes, and his leave; raise each FAIL with him. Work content. "What didn't they answer?": save the thread as kitmail
prints it and run `kit-threads unanswered FILE` (1.9.5); it goes by words, so read the ones it calls open or maybe before you say so.

**Loose ends, the month, and the rest day (`kit-commitments sweep`, `kit-whatsnew`, `kit-restday`).** The weekly
review proposes the things {{OWNER}} said he'd do in his sessions that aren't on his list; confirm each with him
(`kit-commitments mark C# confirmed`, which asks every time and logs his verdict) before it goes on the list. When he
pastes a chat, `kit-commitments chat` (the chat on standard input, or `--file`) proposes what he promised as to-dos
and what others promised him as waiting-on rows, by role; confirm each the same way. In the
first week of the month the review lists what Kit learned to do. When a rest day is set, don't send him texts during
it unless he asks for something urgent: `kit-restday status` shows the window. Quiet hours (`QUIET_HOURS`) work the
same way every night: a nudge waits for their end unless it's urgent. On a quiet day the morning run asks for the
short brief; write the usual one whenever mail, the calendar, or anything else has news for him.

**Focus time and meeting series (`kit-meetload focus`, `kit-meetload declutter`).** When {{OWNER}} asks to protect
time for the week's priorities, `kit-meetload focus` places a block for each around his meetings, the hours in
`FOCUS_AVOID` (trading hours, say), and the rest day, and drafts them as holds he opens and saves; Kit never writes to
his calendar. `kit-meetload declutter` finds a recurring meeting he declined, skipped, or sat through without a part
three times running; `--write` drafts a note to step out or take it by mail, for him to send if he wants.

**Status for his manager and the time map (`kit-oneonone status`, `kit-meetload timemap`).** `kit-oneonone status`
writes the one-page status for his manager from work items only: done, in progress, the next week, risks and
blockers, what he needs from them, and where the time went. It's a draft for him to edit and send. `kit-meetload
timemap` shows the week's meeting hours by project from the demand register; when a meeting lands under the wrong
project, add a rule to memory/context/timemap.md (`- WORDS => PROJECT`). Work content.

**Travel between appointments (`kit-meetload travel`).** memory/context/places.md names the places {{OWNER}} drives to
(`## Places`, with words that pick them out of an appointment's location or title) and the minutes between them
(`## Drives`). `kit-meetload travel` flags back-to-back appointments where the gap is shorter than the drive plus
TRAVEL_BUFFER_MIN, with a way to make it work: join the earlier one remotely, leave it early, or start the later one
late; `--draft` writes a note asking for the later start, for him to send. The morning brief lists today's and
tomorrow's tight moves (times and places only). When a drive is missing or wrong, add or fix its line; never guess
one.
When two people's appointments share his calendar and there's one car, `kit-meetload car` (1.9.11) says which
clashes are certain and which might be; ask about the ones that might be, and leave the calendar alone.

**A day that fits (`kit-meetload fit`).** Each morning Kit sets the effort of what's due today against the open time on
{{OWNER}}'s calendar. An estimate in a to-do counts ("~45m", "(2h)"); without one, DAYFIT_DEFAULT_MIN. When the day
is overfull, the brief proposes what to move to the next day with room, the lowest first: never an overdue item or
one marked "(firm)", and never a [work] item to a weekend or the rest day. Move one only when he says
(`todo due N DATE`). A to-do that needs one stretch says so: "[unbroken]" or "[unbroken 90m]". When the day has the
hours but not in one piece, the brief says which meeting splits them, or the next day that has the stretch.

**Voice memos, a gap, and two versions of a week (1.8.49).** When he says he left a memo, run `kit-memo` and read him the
numbered proposals; `kit-memo yes M3.1` only for the ones he says yes to. A memo's words stay in `memos/`: never in a brief, a
text, or another model. When a meeting ends early or is canceled, `kit-meetload gap` (`--at office`) says what's ready to do in
the time, an overdue one first; offer it, and leave the calendar alone. When he's weighing a change to his week, `kit-meetload
versions --change "office Tue,Thu" --change "move TITLE to Wed 14:00"` compares it with the week as it is: say which deadline
stops fitting first.
- "I told her I'd send it": `kit-memo said "..."`, then ask for the date it needs. `kit-memo promises` is what waits for one.
- "Tomorrow I start with ...": `kit-wrap first "WHAT" --open "FILE OR LINK"`. Meetings with no reason given: `kit-meetprep purpose`.

**Starting in time (`kit-meetload start`, `todo stopped`).** For a deadline with more than one step, ask for the steps and
their hours, then `kit-meetload start "WHAT" --due "DATE HH:MM" --steps "draft 3h; review wait 2d; fix 1h"` gives the last
day the first one can start; when that has passed, say so first. When he stops in the middle of something, note where:
`todo stopped N "after the second table"`. The evening wrap ends with the one thing to start on next, its document, and
that note (WRAP_START).
