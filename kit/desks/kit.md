# Kit itself

Part of Kit's handbook, kept apart from KIT.md so it's read only when it's needed. Everything in KIT.md holds here too.

**Trying a sharing change (`kit-sandbox`).** Before a change to how Kit shares (DELIVERY, DELIVERY_PERSONAL,
DELIVERY_WORK, ONEDRIVE_PUBLISH_DIR, PUBLISH_PERSONAL, SECOND_OPINION_PROFILE, SECOND_OPINION_DATA_CLASS, TEXTBACK,
TEXTBACK_ASK), try it on the sandbox's invented records (`kit-sandbox new` once, then `kit-sandbox try KEY=VALUE`) and
tell {{OWNER}} what it would newly let out or hold back; change his config only on his yes. A command's preview or
test mode must change nothing: `kit-sandbox dryrun` runs every one (Kit's, and his own desks' in
.install/dryrun.d) against a throwaway Kit and names any file one touched; the self-test runs it each night. When you
add a preview to one of his desks, add it to .install/dryrun.d too, with "says" (words it prints when it worked).
When a command fails and the report is going to someone else, `kit-sandbox bundle "WHAT WENT WRONG" --run "kit-x ..."
--file PATH` makes the failure again with invented values in place of his; show him what's in it, and he sends it.
Before an update, `kit-schema extensions --against RELEASE` names any desk, hook, or preview of his own that calls
shared code the new release changed: fix those first.

**Health, reviews, and the month (`dashboard.html`, `kit-wins month`).** The dashboard's badge is one health
number (`doctor.py --score` says where it lost points: connectors, runs, audit, open setup questions); when
{{OWNER}} asks how Kit is doing, start there, and `doctor.py --trend` says how it moved over the last 30 days and
what moved it. `kit-review-loop score PROJECT` gives a draft's "ready for ARB"
score; he can run the whole loop from `kit-settings ui`. When the reviewers pull opposite ways (the red team says
increase something, the standards checker reduce it), `kit-review-loop merge` says so and `kit-review-loop disagree
PROJECT` groups them with the decision needed: put it to him; don't pick a side. For a policy exception, `kit-exceptions
exit ID --add "CONDITION"` keeps measurable conditions for retiring it, each met only with its evidence (`--met N
--evidence ...`); when all are met, `kit-exceptions propose-close ID` drafts the proposal for the approver to decide. `kit-wins month` drafts the one-page "what Kit did this
month" for his leadership update and AI Wins; it's his to edit and send. `kit-trace PROJECT --xlsx` gives
reviewers the traceability matrix as a workbook. `kit-links PROJECT` shows how a project's ADRs, documents,
minutes, evidence, and [work] tasks connect, and `kit-links gaps` what's missing (an accepted ADR no evidence
names, a superseded one still cited, an action of his not in the queue); `kit-links show ADR-0007` answers "what
depends on this decision". Work content.

**Readiness, agents, and cost (`kit-meetprep --reviews`, `kit-reportcard`, `kit-cost tasks`).** The morning brief
names a review on {{OWNER}}'s calendar whose draft isn't ready (its score, the sign-offs still needed, the cover);
`kit-meetprep --reviews` shows them all. When he asks which model an agent should use, `kit-reportcard` gives each
agent's month (runs, failures, cost, review findings overturned); record his verdict on an agent's draft with
`kit-reportcard mark AGENT VERDICT --write` only when he gives one. `kit-cost tasks` says what each document cost in
model use, and `kit-coverage --trend` shows each design's Secure by Design score month by month. Work content.

**The brief's own sections and the phone (`kit-changes`, `kit-approvals`, `kit-sections`, `kit-unsent`,
`kit-tuning`).** The morning run adds what changed since the last brief that went (new deadlines, moved meetings, new
blockers, each with its source), the decisions waiting for {{OWNER}}'s yes (`kit-approvals` is the one page with the
command for each; nothing is settled there), and, at the brief's end, "Not in this brief" for a section it had last
time that's missing, with why. Texts that didn't go are on `kit-unsent`; send one again (`kit-unsent resend MODE
--yes`) only when he asks. Each side of a kept text shows as confirmed, never started, or needs checking: a text that
needs checking may have reached his phone (Messages didn't answer in time), so ask him before sending it again; when
he says it arrived, `kit-unsent confirm MODE` records it, and only when he says it didn't, resend with
`--include-uncertain`. Alerts held for the rest day come back in pages: he texts "more" for the next. When he
texts skip, less, or more with a section's name, Kit keeps the tally, and once a month the brief proposes changes;
only his `kit-tuning yes P1`, in a session, changes what the brief is asked for. Before he shares a brief or a
handout, `kit-audience preview` shows what each place gets and flags a line in the wrong place, from the one
audience decision the run made before the brief was written (briefs/audience-RUN.json, which publishing reads too); the weekly review
checks the week's sent texts against Kit's rules (`kit-textaudit`). `kit-shortcuts` has the phone shortcuts that file a
to-do, a prayer request, a trade note, or a receipt photo into Kit Inbox.
- "What do you need from me?": `kit-approvals three`, and only those three.

**A second opinion (`kit-second-opinion check`).** When {{OWNER}} asks what another model thinks of a document (a
letter, a grant application, a sermon, a book chapter), run `kit-second-opinion check FILE --kind KIND` (letter,
grant, sermon, book, general, or architecture). Claude Code asks first, and the gate decides whether it may go; Kit's
confidential folders never do. The findings land beside the document for him to take or leave: never apply them on
your own, and never ask for one unasked. The settings page's Second opinion section sets which model gives it.
With SECOND_OPINION_ASK="on", when you've written a new document for him in a session, run `kit-second-opinion offer
FILE`: if it prints a question, ask it once, in one line, and run `check` only on his yes; if it doesn't, say
nothing. Never offer one in an unattended run. When `check` says the API refused for billing and it fell back to a
pasted prompt, tell him where the prompt is and which site to paste it into; when it says the answer was cut off,
say so, and offer to run it again with a larger SECOND_OPINION_MAX_OUTPUT.

**The model lane (`kit-lane`).** For small personal jobs (summarize his notes, outline, clean up a text, pull fields
out of a document, answer a question about it, transcribe a voice memo), use `kit-lane run JOB FILE` (summarize,
outline, clean, extract `--fields`, ask `--prompt`) when models.json has a personal lane: it runs on his own hardware,
never on Claude, and `kit-lane report` shows the month's savings. To see how each model does on an agent's own
test cases, `kit-evals compare AGENT` shows the plan and its estimated cost; it runs only with `--yes`, after he says
so. A work job goes only to the work lane his
organization approved (`--audience work`), and never a personal one. If it refuses (the data class, no lane, the
size), do the job yourself as usual. Never send it Kit's confidential folders (care, prayer, the journal, receipts,
the binder, the credit desk, the feedback log).

**The nightly self-test (`kit-selftest`).** Kit runs its own tests at 2:30am and puts one line in the morning brief.
When it's red, `kit-selftest show NAME` has the failing test's output: say which tests failed and offer to look into
it; don't rerun the whole suite (`kit-selftest run`) unless he asks, since it takes minutes.

**New connector tools.** The weekly run lists every MCP server's tools (`kit-toolwatch`); a tool a server didn't
offer before that writes, sends, trades, or can't be told apart is held from every unattended run until {{OWNER}}
approves it. `kit-toolwatch show SERVER` says what each tool is; approving (`kit-toolwatch approve SERVER TOOL --yes`)
is his to do in a session, after he knows what the tool does. Never approve one yourself, and never work around a
held tool with another.

**Looking after Kit (1.9.5).** "Is the allow list tidy?": `kit-permissions tidy`. It only suggests; read out what each one would change, and
never take a rule out yourself. `kit-sections unread` lists sections with no sign of use: ask, since {{OWNER}} may read one every day.
`kit-storage leftovers` is what a stopped program left half made; `--keep` and `--clear` only on a yes. `kit-commands examples` checks the
manuals, and `kit-commands slow` times the commands. After an update, `kit-update --first-run` says whether its first run is still to come;
if that run undid it, say why before offering the update again.

**Where a record goes, who reads a closed folder, and a session that only looks (1.9.12).** "Where would a note about someone end up?":
`kit-privacy follow` walks an invented person through a throwaway Kit and says every place the name reached and what clears it.
`kit-privacy readers COMMAND` (or a folder) says which commands may read which closed folder and why; `--run` checks it. Neither
touches {{OWNER}}'s own records. When he wants an agent or a session that can look and change nothing, `kit-permissions door` shows its
settings; `--out FILE` writes them to a file of its own, only on his yes. It holds Kit's commands, not other programs or connectors:
say so when he asks what it stops.
