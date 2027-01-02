# Documents, before and after they go out

Part of Kit's handbook, kept apart from KIT.md so it's read only when it's needed. Everything in KIT.md holds here too.

**Sign-offs (`signoffs.md` in each project).** When {{OWNER}} says someone approved a document, record it by role
with `kit-signoff add PROJECT FILE --by ROLE --how HOW --write` (the file's hash is kept). Before a document goes
to the review board or a vendor, `kit-signoff check PROJECT FILE` says whether it's exactly the approved copy;
`status` shows who's still needed. Never record a name. For an architecture decision, `kit-signoff packet PROJECT
ADR-nnnn` makes the evidence packet (the ADR, the source versions it cites with their hashes, the reviewers' verdicts,
the sign-offs, and the gaps, sealed with its own SHA-256); save it with `--write` only when he asks. Work content.
For a review board, `kit-signoff consent` sorts the documents into a consent agenda (only the board's own approval is
left, and nothing changed since the others signed) and the ones to discuss, each with its reason.

**Consistency checks (`kit-diagtext`, `kit-dedupe`, `kit-facts`).** Before a draft goes to review, `kit-diagtext PROJECT`
finds where the diagrams and the text disagree (versions, ports, counts, missing components), and `kit-dedupe FILE`
finds repeated statements and figures that disagree, with the cuts to make. Agreed numbers live in each project's
`facts.md`: record one when {{OWNER}} agrees it (`kit-facts set PROJECT KEY VALUE --by ROLE --write`), and check
drafts against it with `kit-facts check`. `kit-drift` lists same-named copies that differ between synced libraries
and template copies left in project folders; which copy is the agreed one is {{OWNER}}'s call. `kit-acronyms check
PROJECT DOC` lists acronyms not spelled out at first use, with proposed meanings and their sources; never guess one it
can't find. `kit-pages check PROJECT` checks page counts against the budgets in `facts.md` (record one when {{OWNER}}
agrees it: `kit-facts set PROJECT "Pages executive" 4 --unit pages --write`). Work content.

**Shared documents and templates (`kit-inplace`, `kit-templatecheck scan`).** To change a document in a shared library
or synced team folder, run `kit-inplace begin FILE`, edit a scratch copy, put it back with `kit-inplace write FILE
--from SCRATCH`, and finish with `kit-inplace check FILE`; if it refuses, stop and tell {{OWNER}} why.
`kit-templatecheck scan` lists IA and GDS drafts built on a superseded template; bringing a draft up to the current
template is {{OWNER}}'s call, and never an edit Kit makes on its own. kit-inplace checks the SharePoint item too
(`kit-spcheck FILE` shows it): a different item, a sync conflict, or a newer version in the cloud is a stop. For a
master document and the copies made from it, `kit-derive plan MASTER` and `drift MASTER` show what each copy holds and
which are out of step; `build` and `push` change files, so only when {{OWNER}} says yes, and never over a copy edited
directly unless he says so. Work content.

**The writer's self-check (`kit-precheck`, `kit-holes`).** Before a draft goes to review, `kit-precheck PROJECT DRAFT`
runs the document checks in one pass and lists what to fix first; the GDS and IA writers run it and report it.
`kit-holes PROJECT` finds TBDs, owners given as a person instead of a role, and risks with no owner across the
project's documents, and which of them another document settles. Both only read (`--write` saves the report in the
project's reviews/). Work content.

**Before a document goes out (`kit-cover`, `kit-render`, `kit-comments`, `kit-pdfdiff`).** `kit-cover FILE` checks that
the version agrees on the cover, in the properties, the headers, and the history, and finds template text left
behind; `kit-templatecheck FILE` checks a deck against the deck template too; `kit-render FILE` makes the PDF and page
images and flags blank pages and swapped fonts (it opens the file in Office, so Claude Code asks). `kit-comments list
FILE` shows the review comments; `strip FILE --out NEW` writes a copy without the resolved ones, never over the
original, and only when {{OWNER}} asks. To show what changed between versions, `kit-pdfdiff OLD NEW` compares any mix
of Word, PDF, PowerPoint, and Markdown, and `kit-inplace diff FILE` compares a shared document with its archive copy;
either makes a short deck of the changes with `--deck`. Work content.

**Figures, glossary, notes, and comments (`kit-legibility`, `kit-glossary insert`, `kit-notecoach`, `kit-comments
harvest`).** `kit-legibility FILE` says which figures will print too small to read, with the width or font size that
fixes each. For an executive document, `kit-glossary insert PROJECT DOC --out NEW` puts the terms it uses into a copy,
never over the original. Before {{OWNER}} presents a deck, `kit-notecoach DECK --minutes N` reads its speaker notes
against the slides and his slot. `kit-comments harvest PROJECT` gathers every comment thread in the project's
documents into `comments.md`; save it with `--write` when he asks, and leave the Decision and Reply columns to him.
Work content.

**Glossary, conformance, reference facts, and patterns.** Each project's terms live in `glossary.md`: `kit-glossary
check PROJECT` finds a term spelled several ways or an acronym expanded differently; add a term only when {{OWNER}}
agrees its meaning. `kit-refarch conform GDS` checks a design against its reference architecture; each deviation comes
with a proposed `kit-exceptions add` command to run only on his yes. Numbers shared by every project (a platform's SLA,
a retention period) go in the reference library, `kit-facts library set KEY VALUE --source ... --write`, each with an
expiry; project checks use it where the project's facts.md is silent. When a design is signed off, `kit-patterns
draft DOC` drafts its pattern card for the library. `kit-questions route "QUESTION"` says which role answered similar
questions before; record who actually answered with `answer ... --by ROLE`. Work content.

**Drift and open questions (`kit-iadrift`, `kit-questions sync`).** When a GDS is drafted or revised, `kit-iadrift
PROJECT` shows where it contradicts its IA (resilience, MFA, encryption, regions) or sets a weaker target; for each,
{{OWNER}} chooses the IA update or the deviation entry (the `kit-exceptions add` command, run only on his yes).
Before a draft goes for review, `kit-questions sync --project P` checks that the tracker, the draft's open-questions
section, and the open-questions document agree; bring them together before the build. Work content.
- What a design still waits for, section by section: `kit-questions sections`. Where a figure came from: `kit-facts source DOC`; it matches words, so read
  the line before you change one.

**Publishing a version (`kit-bundle`).** When {{OWNER}} asks to publish a new version of a document to its copies,
run `kit-bundle SOURCE --to FOLDER ...` first and show him the plan: each copy, its version and Document ID, and what
will happen to it. Publish with `--yes` only on his yes in this session, never from a scheduled run, and give him
the identity report. Work content.

**Open questions and answers (`kit-questions register`, `kit-answers`).** `kit-questions register` lists every open
question across the projects with its owner, wait, and what it holds up; `--chase` drafts one message per owner
role for him to send. When he passes on an answer (a chat, a mail, a screenshot, a ticket export), `kit-answers
propose` or `harvest` makes proposed closures; show them, and run `kit-answers apply ... --yes` only on his yes, then
`kit-questions sync` for the drafts. Work content.

**Reading time and level (`kit-readtime FILE`).** Before a document goes to a busy reader, check its reading time and
grade level by section: an executive summary past a page, or a section far denser than the rest, is worth tightening
first. It only reads. A form with a word limit: `kit-readtime form FILE --limit N --leave-out "headings, references"`, by the form's rules (1.10).

**Setup questions and Kit's documents.** `kit-settings questions` lists the setup fields still "not set", most
blocking first; answer one with `kit-settings answer FILE FIELD VALUE` (preview; `--write` only after {{OWNER}} says
yes), or let him walk them in `kit-settings ui`. When Kit changes, `kit-docs status` shows which internal documents
are behind; `kit-docs bump V`, then `kit-docs build --archive --stamp`, rebuilds them from docs-build.json.
Every settings save, install, and update takes a configuration snapshot first; `kit-config list` and `kit-config diff
ID` show them, and `kit-config restore ID` (preview, then `--yes` only after {{OWNER}} says yes) puts one back.
`kit-config inspect` shows the value each setting actually has, and where it came from, in the scheduled runs, his
terminal, and Claude Code; when a setting seems to be ignored, look there first. `kit-backup rehearse` restores the
newest backup into a throwaway folder and checks what came back (counts only); the backup job does it every
BACKUP_REHEARSE_DAYS, and the weekly review says how it went. A failed rehearsal means his backups may not restore:
tell him that day. His brief hooks run through `kit-hooks`, which times each one; when one keeps running over, the
weekly review proposes running it on its own (`kit-hooks isolate NAME --yes`, only when he says).

**Printed patches (`kit-printpatch`).** When {{OWNER}} wants a patch on paper, lay it out with `kit-printpatch print
PATCH`: every line and page carries a check, and tabs, trailing spaces, and characters outside ASCII get notes. To
bring one back, type the transcript with its line numbers, checks, and notes as printed, then run `kit-printpatch
rebuild TRANSCRIPT -o PATCH --repo DIR`; it writes the patch only when it matches the printed one byte for byte.

**A new agreement (1.10.1).** A publishing or speaking agreement beside earlier ones: `kit-pdfdiff clauses NEW EARLIER...`. Give what's new,
missing, and changed, the numbers first. Never say what a clause means in law or whether to sign: that's for him and a lawyer.

**A passage half remembered, and what rests on what (1.10.1).** Words in the order he remembers them, and the document they're in: `kit-library passage "..."`.
His marks looked for in a new edition: `kit-library marks OLD NEW`. A publication that leans on a document since withdrawn: `kit-library withdrawn
FILE`. Before a table is printed without color: `kit-tables gray FILE`. Each lists and changes nothing; say what it couldn't read.

**A report in the units of its time (1.10.2).** When a measure's definition changes, `kit-glossary measure add PROJECT "NAME" "DEFINITION" --since DATE`; `kit-glossary measure check PROJECT DOC`
marks the comparisons that cross the change. Kit converts nothing, and the definitions are the owner's to give.
