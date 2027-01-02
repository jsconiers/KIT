#!/usr/bin/env python3
"""kit_setup.py: install Kit's files, and add Kit to (or remove it from) Claude Code.

  check        confirm ~/.claude/settings.json and ~/.claude/CLAUDE.md can be updated; changes nothing
  scaffold     copy Kit's starter files into ~/Claude/Agents/kit, never overwriting existing ones,
               then install Kit's skills (as "skills" does)
  skills       copy kit/skills/<name> into ~/.claude/skills/<name> when no skill of that name is
               there; a skill Kit installed earlier is refreshed only if it hasn't been edited since
  agents       copy Kit's staff (~/Claude/Agents/kit/agents) into ~/.claude/agents; scaffold does this too,
               after refreshing the agents in Kit's folder that you haven't edited
  activate     add Kit's import line to ~/.claude/CLAUDE.md and Kit's rules to ~/.claude/settings.json
               (Claude Code's auto memory is left alone)
  deactivate   remove exactly what activate added, as recorded in .install/manifest.json
  guardcheck   run the connector guard's hooks in ~/.claude/agents the way Claude Code does, and exit 1
               unless each guarded agent blocks a write and allows a read (the installers run it last)

Both Claude Code files are backed up to ~/Claude/Agents/kit/.install/backups/ before any change.
Standard library only; Python 3.8 or newer.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_version  # noqa: E402
import kit_day  # noqa: E402

HOME = Path.home()
KIT = HOME / "Claude" / "Agents" / "kit"
INSTALL_DIR = KIT / ".install"
MANIFEST = INSTALL_DIR / "manifest.json"
CLAUDE_DIR = HOME / ".claude"
CLAUDE_MD = CLAUDE_DIR / "CLAUDE.md"
SETTINGS = CLAUDE_DIR / "settings.json"
SKILLS_HOME = Path(os.path.expanduser(os.environ.get("KIT_SKILLS_DIR", str(CLAUDE_DIR / "skills"))))
SKILL_MARK = ".kit-installed.json"           # written into each skill folder Kit installs
AGENT_MARK = INSTALL_DIR / "agents-installed.json"   # hash of each agent file as Kit last wrote it
AGENTS_HOME = CLAUDE_DIR / "agents"
PACKAGE = Path(__file__).resolve().parent   # this file lives in shared/
REPO = PACKAGE.parent                        # repo root: holds kit/, shared/, platform/, README.md

IMPORT_LINE = "@~/Claude/Agents/kit/KIT.md"
COMMENT_START = "<!-- Kit, installed "
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

K = "~/Claude/Agents/kit"
# Kit keeps its own notes without prompting (the owner chose "save facts itself").
ALLOW = [f"Read({K}/**)", f"Edit({K}/memory/**)", f"Edit({K}/QUEUE.md)", f"Edit({K}/STATUS.md)"]
# Always prompt, even if a broader allow rule exists: Kit's rules, Claude Code's own settings,
# and commands that delete, push or post, install, or change system settings.
ASK = [
    f"Edit({K}/KIT.md)", f"Edit({K}/desks/**)", f"Edit({K}/lessons/**)", f"Edit({K}/preferences/**)", f"Edit({K}/.install/**)",
    "Edit(~/.claude/CLAUDE.md)", "Edit(~/.claude/settings.json)",
    "Bash(rm *)", "Bash(rmdir *)", "Bash(sudo *)",
    "Bash(git push)", "Bash(git push *)", "Bash(git reset --hard)", "Bash(git reset --hard *)", "Bash(git clean *)",
    "Bash(gh pr create *)", "Bash(gh pr merge *)", "Bash(gh issue create *)", "Bash(gh release create *)",
    "Bash(brew install *)", "Bash(brew uninstall *)", "Bash(brew upgrade *)",
    "Bash(pip install *)", "Bash(pip3 install *)", "Bash(python3 -m pip install *)",
    "Bash(npm install -g *)", "Bash(npm i -g *)",
    "Bash(defaults write *)", "Bash(launchctl *)", "Bash(softwareupdate *)", "Bash(osascript *)",
    # Every PPM Express change asks, even when the ppmx server is allowed as a whole. A scheduled run
    # can't answer, so it never makes one.
    "mcp__ppmx__create_project", "mcp__ppmx__update_project", "mcp__ppmx__create_task",
    "mcp__ppmx__update_task", "mcp__ppmx__create_key_date", "mcp__ppmx__update_key_date",
    "mcp__ppmx__create_idea", "mcp__ppmx__update_idea", "mcp__ppmx__set_idea_stage",
    "mcp__ppmx__create_record", "mcp__ppmx__update_record",
]
# >>> kit-commands: written by kit-commands sync from shared/commands.json; edit the registry, not these lines
# Kit's own commands: what Claude Code runs without asking in a session (ALLOW), and what asks every time (ASK),
# each command with its reason.
ALLOW += [
    # kit-triage: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-triage zero *)", "Bash(kit-triage later)", "Bash(kit-triage later *)", "Bash(kit-triage read *)",
    # kit-threads: Kit's own list, in Kit's folder; nothing is looked up, bought, or sent.
    "Bash(kit-threads)", "Bash(kit-threads *)",
    # kit-handoffs: Its reading commands; checkins --write saves only Kit's own drafts, never sent.
    "Bash(kit-handoffs)", "Bash(kit-handoffs list)", "Bash(kit-handoffs list *)", "Bash(kit-handoffs checkins)",
    "Bash(kit-handoffs checkins *)", "Bash(kit-handoffs brief-for *)",
    # kit-heatmap: It reads the mail files you give it and Kit's own files, and writes only Kit's briefs.
    "Bash(kit-heatmap)", "Bash(kit-heatmap *)",
    # kit-commitments: sweep and chat read session journals or a pasted chat and, with --write, save only Kit's
    # own commitments list.
    "Bash(kit-commitments sweep)", "Bash(kit-commitments sweep *)", "Bash(kit-commitments chat)",
    "Bash(kit-commitments chat *)",
    # kit-actions: Proposing, listing, showing, and the log change nothing but Kit's own proposals.
    "Bash(kit-actions)", "Bash(kit-actions list)", "Bash(kit-actions list *)", "Bash(kit-actions show *)",
    "Bash(kit-actions log)", "Bash(kit-actions brief)", "Bash(kit-actions propose *)",
    # kit-closure: Listing and showing only read the actions, the queue, the mail files, and the project's
    # documents; list --write saves only Kit's briefs.
    "Bash(kit-closure)", "Bash(kit-closure list)", "Bash(kit-closure list *)", "Bash(kit-closure show *)",
    # kit-wins: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-wins goal)", "Bash(kit-wins goal *)",
    # kit-feedback: Kit's own private feedback log; it is never shared or texted.
    "Bash(kit-feedback *)",
    # kit-decision-journal: Its reading commands; add and review change the journal only with --write, so Claude
    # Code asks.
    "Bash(kit-decision-journal list)", "Bash(kit-decision-journal list *)", "Bash(kit-decision-journal show *)",
    "Bash(kit-decision-journal due)", "Bash(kit-decision-journal due *)", "Bash(kit-decision-journal stats)",
    # kit-edits: It keeps draft copies and proposals in Kit's own folders; approve and drop change your mail
    # style, so Claude Code asks.
    "Bash(kit-edits record *)", "Bash(kit-edits learn *)", "Bash(kit-edits list)", "Bash(kit-edits list *)",
    "Bash(kit-edits compare *)", "Bash(kit-edits offers)",
    # kit-cooloff: It reads the held drafts and scores a draft you give it, or compares one with its thread, and
    # keeps your own list of purchases to think over; Kit buys nothing.
    "Bash(kit-cooloff)", "Bash(kit-cooloff list)", "Bash(kit-cooloff list *)", "Bash(kit-cooloff show *)",
    "Bash(kit-cooloff check *)", "Bash(kit-cooloff brief)", "Bash(kit-cooloff crossed *)", "Bash(kit-cooloff buys)",
    "Bash(kit-cooloff buys *)", "Bash(kit-cooloff buy *)", "Bash(kit-cooloff promises)",
    "Bash(kit-cooloff promises *)",
    # kit-meetload: It reads the calendar and the minutes; it writes only Kit's own files: the report with
    # --write, holds to open with --holds and focus, declutter's drafts with --write, and travel's notes, or its
    # drives as holds in a calendar file to open, with --draft. Nothing reaches the calendar or anyone's mail.
    "Bash(kit-meetload *)",
    # kit-tradeinsights: It reads the journals and writes into journal/ only with --write, tag, and conditions.
    "Bash(kit-tradeinsights)", "Bash(kit-tradeinsights *)",
    # kit-author: Books, launch checklists, series bibles, and royalty totals, all in Kit's own author/ folder
    # (and Kit Output with --deliver); nothing at KDP or IngramSpark changes.
    "Bash(kit-author)", "Bash(kit-author *)",
    # kit-dates: Kit's own important dates list and gift planner: Kit keeps its own notes without prompting.
    "Bash(kit-dates *)",
    # kit-touch: Kit's own keep-in-touch list.
    "Bash(kit-touch *)",
    # kit-memo: They read the memos you shared to Kit and propose; adding to a list is yes, which asks.
    "Bash(kit-memo)", "Bash(kit-memo show *)", "Bash(kit-memo promises)", "Bash(kit-memo brief)",
    # kit-imposter: It reads mail and writes drafts in Kit's folder; nothing is sent.
    "Bash(kit-imposter check *)", "Bash(kit-imposter scan)", "Bash(kit-imposter seen)", "Bash(kit-imposter brief)",
    "Bash(kit-imposter warn)", "Bash(kit-imposter warn *)",
    # kit-errands: Kit's own errand list, in Kit's folder; nothing is looked up, booked, or sent.
    "Bash(kit-errands)", "Bash(kit-errands *)",
    # kit-offline: It copies files you name into Kit's own offline/ folder; nothing is fetched or sent.
    "Bash(kit-offline)", "Bash(kit-offline list)", "Bash(kit-offline make *)",
    # kit-quarter: Kit's own list, in Kit's folder; nothing is looked up, bought, or sent.
    "Bash(kit-quarter)", "Bash(kit-quarter *)",
    # kit-lent: Kit's own list, in Kit's folder; nothing is looked up, bought, or sent.
    "Bash(kit-lent)", "Bash(kit-lent *)",
    # kit-meals: Kit's own list, in Kit's folder; nothing is looked up, bought, or sent.
    "Bash(kit-meals)", "Bash(kit-meals *)",
    # kit-household: Its reading commands; the pages and lists it writes stay in Kit's own folder.
    "Bash(kit-household)", "Bash(kit-household shutoffs)", "Bash(kit-household parts)", "Bash(kit-household parts *)",
    "Bash(kit-household inventory)", "Bash(kit-household inventory *)",
    # kit-library: Finding and reading cataloged documents, refreshing the catalog, and delivering finished work
    # to the output folder (which never overwrites without --replace); the reading commands are listed with
    # nothing after them too.
    "Bash(kit-library search *)", "Bash(kit-library find *)", "Bash(kit-library show *)",
    "Bash(kit-library recent *)", "Bash(kit-library collections *)", "Bash(kit-library tags *)",
    "Bash(kit-library rules *)", "Bash(kit-library output *)", "Bash(kit-library status *)",
    "Bash(kit-library --check *)", "Bash(kit-library deliver *)", "Bash(kit-library index *)",
    "Bash(kit-library flush *)", "Bash(kit-library)", "Bash(kit-library search)", "Bash(kit-library find)",
    "Bash(kit-library recent)", "Bash(kit-library collections)", "Bash(kit-library tags)", "Bash(kit-library output)",
    "Bash(kit-library status)", "Bash(kit-library --check)", "Bash(kit-library outbox)",
    "Bash(kit-library everywhere *)",
    # kit-textback: The status and the log only read Kit's own files.
    "Bash(kit-textback status *)", "Bash(kit-textback log *)",
    # kit-letter: Building a letter leaves room for a pen signature and changes nothing else.
    "Bash(kit-letter build *)",
    # kit-settings: The setup questions, look, and desks only read; answering or changing one asks.
    "Bash(kit-settings questions)", "Bash(kit-settings questions *)", "Bash(kit-settings look *)",
    "Bash(kit-settings desks)", "Bash(kit-settings desks *)",
    # kit-config: The inspector, the snapshot list, a snapshot, and a diff only read; snapshot, restore, and
    # prune change Kit's snapshots or settings, so they ask.
    "Bash(kit-config inspect)", "Bash(kit-config inspect *)", "Bash(kit-config list)", "Bash(kit-config list *)",
    "Bash(kit-config show *)", "Bash(kit-config diff *)",
    # kit-airegister: Listing, checking, suggesting, and the AI RMF list only read the register.
    "Bash(kit-airegister)", "Bash(kit-airegister list)", "Bash(kit-airegister list *)", "Bash(kit-airegister check)",
    "Bash(kit-airegister check *)", "Bash(kit-airegister suggest *)", "Bash(kit-airegister controls)",
    "Bash(kit-airegister controls *)",
    # kit-answers: Proposing, harvesting, listing, and dropping change only Kit's own proposals.
    "Bash(kit-answers list)", "Bash(kit-answers list *)", "Bash(kit-answers propose *)",
    "Bash(kit-answers harvest *)", "Bash(kit-answers drop *)", "Bash(kit-answers keep *)", "Bash(kit-answers kept)",
    "Bash(kit-answers kept *)", "Bash(kit-answers match *)", "Bash(kit-answers twice)", "Bash(kit-answers twice *)",
    # kit-bundle: check and log only read; a plan or a publish asks.
    "Bash(kit-bundle check *)", "Bash(kit-bundle log)", "Bash(kit-bundle log *)",
    # kit-recovery: It only reads the GDS and the IA.
    "Bash(kit-recovery *)",
    # kit-fitness: The register, one function, the stale list, and the brief line only read; adding, measuring,
    # and changing write the register, so they ask.
    "Bash(kit-fitness)", "Bash(kit-fitness list)", "Bash(kit-fitness list *)", "Bash(kit-fitness show *)",
    "Bash(kit-fitness stale)", "Bash(kit-fitness stale *)", "Bash(kit-fitness brief)",
    # kit-refarch: The conformance check reads the design and the reference and writes, only with --write, a
    # report of its own.
    "Bash(kit-refarch conform *)",
    # kit-precedent: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-precedent assume *)", "Bash(kit-precedent keep-answers)",
    # kit-signoff: The ledger's reading commands; add, require, and consent can write (with --write), so they
    # ask.
    "Bash(kit-signoff list *)", "Bash(kit-signoff status *)", "Bash(kit-signoff check *)",
    # kit-inplace: Its reading commands (history-row only drafts a row; diff writes only its own report in Kit's
    # briefs); begin and write change a shared document, so Claude Code asks.
    "Bash(kit-inplace status *)", "Bash(kit-inplace check *)", "Bash(kit-inplace history-row *)",
    "Bash(kit-inplace diff *)",
    # kit-spcheck: It reads the file and the sync client's record of it, and keeps only Kit's own note of the
    # identity.
    "Bash(kit-spcheck *)",
    # kit-derive: plan and drift only read the master and its copies; build writes files and push changes shared
    # documents, so Claude Code asks.
    "Bash(kit-derive plan *)", "Bash(kit-derive drift *)",
    # kit-pdfdiff: It reads two documents and writes only its own report, page, or deck.
    "Bash(kit-pdfdiff *)",
    # kit-render: Listing the engines only reads; a render opens the document in Office or LibreOffice, so
    # Claude Code asks.
    "Bash(kit-render --engines)",
    # kit-cover: It only reads the document.
    "Bash(kit-cover *)",
    # kit-legibility: It only reads the document.
    "Bash(kit-legibility *)",
    # kit-comments: Listing only reads; strip writes a new copy, so Claude Code asks.
    "Bash(kit-comments list *)", "Bash(kit-comments forecast *)", "Bash(kit-comments opposed *)",
    # kit-diagtext: It reads documents and writes, only with --write, a report in the project's reviews/.
    "Bash(kit-diagtext *)",
    # kit-dedupe: It reads documents and writes, only with --write, a report in the project's reviews/.
    "Bash(kit-dedupe *)",
    # kit-acronyms: It reads documents and writes, only with --write, a report in reviews/.
    "Bash(kit-acronyms *)",
    # kit-glossary: Its reading commands; build, add, and remove change the glossary only with --write, and
    # measure add and drop change the measures, so Claude Code asks.
    "Bash(kit-glossary show *)", "Bash(kit-glossary check *)", "Bash(kit-glossary table *)",
    "Bash(kit-glossary retired)", "Bash(kit-glossary page *)", "Bash(kit-glossary measure show *)",
    "Bash(kit-glossary measure check *)",
    # kit-tables: It reads the files you name and changes nothing.
    "Bash(kit-tables *)",
    # kit-pages: It reads documents and writes, only with --write, a report in reviews/.
    "Bash(kit-pages *)",
    # kit-docsite: Status and check only read, open shows the built site, new writes one page in the site
    # folder, and init fills only a new or empty folder.
    "Bash(kit-docsite status)", "Bash(kit-docsite status *)", "Bash(kit-docsite check)", "Bash(kit-docsite check *)",
    "Bash(kit-docsite open)", "Bash(kit-docsite open *)", "Bash(kit-docsite new *)", "Bash(kit-docsite init *)",
    # kit-upkeep: Kit's own home upkeep list: Kit keeps its own list without prompting, and due tasks go only to
    # your own to-do list.
    "Bash(kit-upkeep)", "Bash(kit-upkeep *)",
    # kit-audio-brief: Printing the script and listing the voices only read; making the audio, and --deliver,
    # which puts it where your phone mirror carries it, ask.
    "Bash(kit-audio-brief --script)", "Bash(kit-audio-brief --script *)", "Bash(kit-audio-brief voices)",
    # kit-facts: The fact sheet's reading commands; set and remove change it, so Claude Code asks.
    "Bash(kit-facts show *)", "Bash(kit-facts check *)", "Bash(kit-facts check-all *)",
    "Bash(kit-facts library show)", "Bash(kit-facts library show *)", "Bash(kit-facts library due)",
    "Bash(kit-facts library due *)", "Bash(kit-facts mine)", "Bash(kit-facts mine --all)",
    "Bash(kit-facts mine --write)", "Bash(kit-facts mine --personal)", "Bash(kit-facts source *)",
    # kit-drift: The copy drift watcher reads documents and writes, only with --write, a report.
    "Bash(kit-drift)", "Bash(kit-drift *)",
    # kit-docs: The docs builder's reading commands; building and bumping ask.
    "Bash(kit-docs plan)", "Bash(kit-docs plan *)", "Bash(kit-docs status)", "Bash(kit-docs status *)",
    "Bash(kit-docs --check)",
    # kit-selfeval: Review drafts read Kit's own logs and notes and write only Kit's own folders.
    "Bash(kit-selfeval)", "Bash(kit-selfeval *)",
    # kit-360: Review drafts read Kit's own logs and notes and write only Kit's own folders.
    "Bash(kit-360 *)",
    # kit-iadrift: It only reads the IA and the GDS.
    "Bash(kit-iadrift *)",
    # kit-diaglint: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-diaglint single *)", "Bash(kit-diaglint flows *)", "Bash(kit-diaglint arrows *)",
    # kit-readtime: It reads the files you give it and writes only Kit's briefs.
    "Bash(kit-readtime)", "Bash(kit-readtime *)",
    # kit-patterns: Its reading commands; draft --write adds a card, so Claude Code asks.
    "Bash(kit-patterns list)", "Bash(kit-patterns list *)", "Bash(kit-patterns find *)", "Bash(kit-patterns check)",
    "Bash(kit-patterns check *)", "Bash(kit-patterns lesson *)",
    # kit-review-loop: The plan only reads (it prints the steps, the agent commands, and the cost), and so do
    # the readiness score and status.
    "Bash(kit-review-loop plan *)", "Bash(kit-review-loop score *)", "Bash(kit-review-loop status)",
    "Bash(kit-review-loop status *)",
    # kit-second-opinion: Offer and status only read (offer checks whether a document may go and names the
    # model, sending nothing), and import saves an answer you pasted as a review note in the project.
    "Bash(kit-second-opinion offer *)", "Bash(kit-second-opinion status)", "Bash(kit-second-opinion status *)",
    "Bash(kit-second-opinion import *)",
    # kit-notecoach: It only reads the deck.
    "Bash(kit-notecoach *)",
    # kit-principles: It reads the ADRs; tag writes only its ledger beside them and report --write only its
    # report.
    "Bash(kit-principles)", "Bash(kit-principles *)",
    # kit-revisit: It reads the ADRs; its other commands write only its ledger beside them, and ack asks.
    "Bash(kit-revisit)", "Bash(kit-revisit *)",
    # kit-links: The cross-reference graph reads the library and Kit's [work] queue items, and writes, only with
    # --write, a report in the project's reviews/.
    "Bash(kit-links)", "Bash(kit-links *)",
    # kit-exceptions: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-exceptions forecast *)",
    # kit-vendors: The vendor evaluation desk's reading commands, and the claims log's and the exit-plan
    # register's list, due, and brief; the rest change an evaluation, the claims log, or the register in the
    # library, or write a file you name, so Claude Code asks.
    "Bash(kit-vendors)", "Bash(kit-vendors list)", "Bash(kit-vendors list *)", "Bash(kit-vendors due)",
    "Bash(kit-vendors due *)", "Bash(kit-vendors show *)", "Bash(kit-vendors gaps *)", "Bash(kit-vendors claims)",
    "Bash(kit-vendors claims list)", "Bash(kit-vendors claims list *)", "Bash(kit-vendors claims due)",
    "Bash(kit-vendors claims due *)", "Bash(kit-vendors claims brief)", "Bash(kit-vendors claims brief *)",
    "Bash(kit-vendors sensitivity *)", "Bash(kit-vendors exits)", "Bash(kit-vendors exits list)",
    "Bash(kit-vendors exits list *)", "Bash(kit-vendors exits due)", "Bash(kit-vendors exits due *)",
    "Bash(kit-vendors exits brief)",
    # kit-cmdb: Its reading commands: the counts cited, the check against the latest snapshot, and the
    # difference between snapshots; cite, uncite, snapshot, and check --write change the library, so they ask.
    "Bash(kit-cmdb cites)", "Bash(kit-cmdb cites *)", "Bash(kit-cmdb check)", "Bash(kit-cmdb diff)",
    "Bash(kit-cmdb diff *)", "Bash(kit-cmdb brief)", "Bash(kit-cmdb diagram *)", "Bash(kit-cmdb domains)",
    "Bash(kit-cmdb domains *)", "Bash(kit-cmdb owners *)",
    # kit-wsjf: It reads the demand register and writes only Kit's own briefs.
    "Bash(kit-wsjf)", "Bash(kit-wsjf *)",
    # kit-oncall: Kit's own list, in Kit's folder; nothing is looked up, bought, or sent.
    "Bash(kit-oncall)", "Bash(kit-oncall *)",
    # kit-golive: Kit's own records in the library; nothing is sent, and no document is changed.
    "Bash(kit-golive)", "Bash(kit-golive *)",
    # kit-incidents: Kit's own records in the library; nothing is sent, and no document is changed.
    "Bash(kit-incidents)", "Bash(kit-incidents *)",
    # kit-interface: Kit's own records in the library; nothing is sent, and no document is changed.
    "Bash(kit-interface)", "Bash(kit-interface *)",
    # kit-digest: The monthly architecture digest reads Kit's registers and writes only Kit's own files
    # (briefs/digest-*).
    "Bash(kit-digest)", "Bash(kit-digest *)",
    # kit-archradar: The radar reads Kit's registers and writes only Kit's own files (briefs/archradar-*).
    "Bash(kit-archradar)", "Bash(kit-archradar *)",
    # kit-questions: Its reading commands (map --write saves only Kit's own contact map; sync only reads;
    # register --write and --chase save only Kit's own briefs, drafts never sent); extract, ask, answer, and
    # status change the tracker only with --write, so Claude Code asks.
    "Bash(kit-questions list *)", "Bash(kit-questions due *)", "Bash(kit-questions apply *)",
    "Bash(kit-questions map)", "Bash(kit-questions map *)", "Bash(kit-questions route *)",
    "Bash(kit-questions sync *)", "Bash(kit-questions register)", "Bash(kit-questions register *)",
    "Bash(kit-questions sections)", "Bash(kit-questions sections *)",
    # kit-templatecheck: The template version scan only reads drafts and templates.
    "Bash(kit-templatecheck scan)", "Bash(kit-templatecheck scan *)",
    # kit-holes: It reads the project's drafts and writes only its own report in the project's reviews/.
    "Bash(kit-holes *)",
    # kit-precheck: It runs Kit's read-only document checks and writes only its own report in the project's
    # reviews/.
    "Bash(kit-precheck *)",
    # kit-lifecycle: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-lifecycle standards)", "Bash(kit-lifecycle standards *)", "Bash(kit-lifecycle retire)",
    "Bash(kit-lifecycle retire *)", "Bash(kit-lifecycle used *)", "Bash(kit-lifecycle unused)",
    # kit-depradar: It reads kit-lifecycle's flags and the library's documents; --write saves only its report in
    # the radar folder.
    "Bash(kit-depradar)", "Bash(kit-depradar *)",
    # kit-timeline: It only reads the document and the setup; --write saves only its report in the project's
    # reviews/ folder.
    "Bash(kit-timeline)", "Bash(kit-timeline *)",
    # kit-roadmap: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-roadmap estimates)", "Bash(kit-roadmap estimates *)", "Bash(kit-roadmap basis)",
    "Bash(kit-roadmap finished *)",
    # kit-techdebt: Only the reading commands: add, set, accept, and close change the team's register in the
    # library with --write, so Claude Code asks first, as for kit-facts set.
    "Bash(kit-techdebt)", "Bash(kit-techdebt list)", "Bash(kit-techdebt list *)", "Bash(kit-techdebt show *)",
    "Bash(kit-techdebt due)", "Bash(kit-techdebt due *)", "Bash(kit-techdebt month)", "Bash(kit-techdebt month *)",
    "Bash(kit-techdebt brief)", "Bash(kit-techdebt brief *)", "Bash(kit-techdebt interest)",
    "Bash(kit-techdebt interest *)",
    # kit-teammap: The team coverage map reads Kit's registers (and PPM Express, read only) and writes only
    # Kit's own files (the coverage file, briefs/teammap-*).
    "Bash(kit-teammap)", "Bash(kit-teammap *)",
    # kit-peer-lessons: Listing, showing, the brief line, and the states only read the team cache and your
    # decisions.
    "Bash(kit-peer-lessons)", "Bash(kit-peer-lessons list)", "Bash(kit-peer-lessons list *)",
    "Bash(kit-peer-lessons show *)", "Bash(kit-peer-lessons brief)", "Bash(kit-peer-lessons states)",
    "Bash(kit-peer-lessons states *)",
    # kit-peers: It reads Kit's own files and the team cache, and writes only peers.html in Kit's folder.
    "Bash(kit-peers)", "Bash(kit-peers *)",
    # kit-homelab: It reads the lab list and asks your own services what they serve; check keeps their answers.
    "Bash(kit-homelab)", "Bash(kit-homelab list)", "Bash(kit-homelab list *)", "Bash(kit-homelab check)",
    "Bash(kit-homelab check *)", "Bash(kit-homelab drivers)", "Bash(kit-homelab kit-model)", "Bash(kit-homelab best)",
    "Bash(kit-homelab best *)",
    # kit-lane: status asks each lane's address what it serves; report and brief read the month's ledger.
    "Bash(kit-lane status)", "Bash(kit-lane status *)", "Bash(kit-lane report)", "Bash(kit-lane report *)",
    "Bash(kit-lane brief)", "Bash(kit-lane brief *)",
    # kit-brieflint: Checking a brief, listing the rules, and reading the log only read.
    "Bash(kit-brieflint check *)", "Bash(kit-brieflint rules)", "Bash(kit-brieflint log)",
    "Bash(kit-brieflint log *)",
    # kit-reportcard: The cards only read; mark changes the verdicts only with --write, so Claude Code asks.
    "Bash(kit-reportcard)", "Bash(kit-reportcard --month *)", "Bash(kit-reportcard --agent *)",
    "Bash(kit-reportcard --json)", "Bash(kit-reportcard --json *)", "Bash(kit-reportcard calibrate)",
    "Bash(kit-reportcard calibrate *)",
    # kit-permissions: It reads the config, Kit's folder, and these settings; taking rules out with prune
    # --remove, and adding them with reading --add or offer --add, asks.
    "Bash(kit-permissions)", "Bash(kit-permissions *)",
    # kit-ppmx: The connection check, the tool list, and the setup steps change nothing; the portfolio pulse and
    # the proposals for meeting actions only read PPM Express.
    "Bash(kit-ppmx check)", "Bash(kit-ppmx check *)", "Bash(kit-ppmx tools)", "Bash(kit-ppmx tools *)",
    "Bash(kit-ppmx setup)", "Bash(kit-ppmx setup *)", "Bash(kit-ppmx pulse)", "Bash(kit-ppmx pulse *)",
    "Bash(kit-ppmx actions)", "Bash(kit-ppmx actions *)",
    # kit-selftest: It reads the last self-test's results; dates runs in a throwaway Kit of its own.
    "Bash(kit-selftest status)", "Bash(kit-selftest status *)", "Bash(kit-selftest show)",
    "Bash(kit-selftest show *)", "Bash(kit-selftest brief)", "Bash(kit-selftest dates)", "Bash(kit-selftest dates *)",
    "Bash(kit-selftest canaries)", "Bash(kit-selftest canaries --brief)", "Bash(kit-selftest canaries --json)",
    # kit-restday: Status, sunset, and the list only read.
    "Bash(kit-restday)", "Bash(kit-restday status)", "Bash(kit-restday status *)", "Bash(kit-restday sunset)",
    "Bash(kit-restday sunset *)", "Bash(kit-restday list)",
    # kit-unsent: The list only reads.
    "Bash(kit-unsent)", "Bash(kit-unsent --json)", "Bash(kit-unsent brief)",
    # kit-textaudit: It only reads the copies Kit keeps of what it sent.
    "Bash(kit-textaudit)", "Bash(kit-textaudit *)",
    # kit-audience: It only reads; --write keeps the preview in briefs/, and record keeps the run's audience
    # decision there.
    "Bash(kit-audience)", "Bash(kit-audience *)",
    # kit-a11y: It reads pages and changes nothing.
    "Bash(kit-a11y)", "Bash(kit-a11y *)",
    # kit-power: The look and the brief's line only read; resume starts Kit's own jobs, so it isn't allowed
    # ahead.
    "Bash(kit-power)", "Bash(kit-power brief)",
    # kit-storage: It reads folder sizes and keeps one line of them a day in Kit's folder.
    "Bash(kit-storage)", "Bash(kit-storage sample)", "Bash(kit-storage brief)", "Bash(kit-storage --json)",
    "Bash(kit-storage leftovers)",
    # kit-sandbox: try reads the sandbox and your config and changes neither; dryrun works only in throwaway
    # folders of its own and deletes them after; new and remove build or delete a folder, so they ask.
    "Bash(kit-sandbox try *)", "Bash(kit-sandbox dryrun)", "Bash(kit-sandbox dryrun *)",
    # kit-sync-doctor: The report and the brief line only read; scrub rewrites the sync's logs, so it asks.
    "Bash(kit-sync-doctor)", "Bash(kit-sync-doctor --json)", "Bash(kit-sync-doctor --days *)",
    "Bash(kit-sync-doctor --all)", "Bash(kit-sync-doctor --all *)", "Bash(kit-sync-doctor brief)",
    "Bash(kit-sync-doctor loops)", "Bash(kit-sync-doctor loops --days *)",
    # kit-hooks: The report, a hook's runs, and the brief line only read; isolate and restore change how the
    # brief runs your hooks, so they ask.
    "Bash(kit-hooks)", "Bash(kit-hooks report)", "Bash(kit-hooks report *)", "Bash(kit-hooks show *)",
    "Bash(kit-hooks brief)",
    # kit-tasks: It reads Kit's logs; `run` refuses any command Claude Code would ask about first, by your own
    # settings, and anything that isn't one of Kit's.
    "Bash(kit-tasks)", "Bash(kit-tasks waits)", "Bash(kit-tasks waits *)", "Bash(kit-tasks wasted)",
    "Bash(kit-tasks wasted *)", "Bash(kit-tasks run *)", "Bash(kit-tasks follow)", "Bash(kit-tasks follow *)",
    "Bash(kit-tasks stop)", "Bash(kit-tasks stop morning)", "Bash(kit-tasks life)", "Bash(kit-tasks life *)",
    "Bash(kit-tasks missed)",
    # kit-logs: It reads Kit's own records and logs; what it keeps is its own state, and nothing is sent.
    "Bash(kit-logs)", "Bash(kit-logs errors)", "Bash(kit-logs errors *)", "Bash(kit-logs trim)",
    "Bash(kit-logs waits)",
    # kit-upgrades: It runs the health check's own reading parts; --online sends only package names and versions
    # to osv.dev.
    "Bash(kit-upgrades)", "Bash(kit-upgrades check)", "Bash(kit-upgrades python)", "Bash(kit-upgrades packages)",
    "Bash(kit-upgrades packages --online)",
    # kit-quietday: It reads Kit's own files; --write saves only briefs/quiet-day.json, briefs/quiet-day.txt,
    # and its state.
    "Bash(kit-quietday)", "Bash(kit-quietday *)",
    # kit-changes: Without a subcommand it only reads.
    "Bash(kit-changes)", "Bash(kit-changes --json)",
    # kit-approvals: It reads the desks and writes only its own page in briefs/.
    "Bash(kit-approvals)", "Bash(kit-approvals *)",
    # kit-sections: Without a subcommand it only reads.
    "Bash(kit-sections)", "Bash(kit-sections --run *)", "Bash(kit-sections unread)", "Bash(kit-sections unread *)",
    # kit-tuning: The tally and the proposals only read.
    "Bash(kit-tuning)", "Bash(kit-tuning propose)",
    # kit-shortcuts: It reads Kit's settings; write saves only its own page.
    "Bash(kit-shortcuts)", "Bash(kit-shortcuts *)",
    # kit-retention: They read, or keep Kit's own records; nothing is sent, and no document is changed.
    "Bash(kit-retention sweep)",
    # kit-whatsnew: It reads the release notes; --write saves only Kit's own briefs.
    "Bash(kit-whatsnew)", "Bash(kit-whatsnew *)",
    # kit-life: It reads your personal tools' output and writes only life.html in Kit's folder.
    "Bash(kit-life)", "Bash(kit-life *)",
    # kit-wrap: The end-of-day wrap reads Kit's files and writes only its own wrap file.
    "Bash(kit-wrap)", "Bash(kit-wrap *)",
    # kit-sessions: It reads the transcripts and writes only its own file in briefs/.
    "Bash(kit-sessions)", "Bash(kit-sessions *)",
    # kit-replay: The preview only reads the run's step record.
    "Bash(kit-replay)", "Bash(kit-replay *)",
    # kit-undo: They only read the copies Kit kept; putting files back needs --yes, which asks.
    "Bash(kit-undo)", "Bash(kit-undo list)", "Bash(kit-undo list *)", "Bash(kit-undo show *)", "Bash(kit-undo last)",
    "Bash(kit-undo session)", "Bash(kit-undo session --run)",
    # kit-why: It only reads the briefs and the pieces they were made from.
    "Bash(kit-why *)",
    # kit-home: It reads Kit's own files and writes only its own page, for you alone.
    "Bash(kit-home)", "Bash(kit-home --open)", "Bash(kit-home palette)", "Bash(kit-home palette *)",
    "Bash(kit-home pins)",
    # kit-preview: They read the trials' notes and write their own page; a prompt preview costs two model runs,
    # and a trial is yours to start, so those ask.
    "Bash(kit-preview status)", "Bash(kit-preview show)", "Bash(kit-preview show *)", "Bash(kit-preview brief)",
    # kit-privacy: It reads names, counts, dates, and settings, never what's in a file, except `amounts`, which
    # looks for amounts and prints none of them; `follow` works in a throwaway Kit.
    "Bash(kit-privacy)", "Bash(kit-privacy show *)", "Bash(kit-privacy page)", "Bash(kit-privacy brief)",
    "Bash(kit-privacy follow)", "Bash(kit-privacy follow --json)",
    # kit-cost: It reads the ledger and the briefs.
    "Bash(kit-cost sections)", "Bash(kit-cost sections *)",
    # kit-expiry: Kit's own renewals list: Kit keeps its own notes without prompting.
    "Bash(kit-expiry *)",
    # kit-tickets: The ticket watcher's last check only reads Kit's own logs.
    "Bash(kit-tickets show)", "Bash(kit-tickets show *)",
    # kit-mcp-watch: The watchdog's report only reads Kit's own logs.
    "Bash(kit-mcp-watch status)", "Bash(kit-mcp-watch status *)",
    # kit-toolwatch: Listing reads the tool watch's own record; a scan starts each server only to list its tools
    # (it never calls one); holding a tool only takes it away from the unattended runs.
    "Bash(kit-toolwatch)", "Bash(kit-toolwatch status)", "Bash(kit-toolwatch show *)", "Bash(kit-toolwatch held)",
    "Bash(kit-toolwatch brief)", "Bash(kit-toolwatch brief *)", "Bash(kit-toolwatch scan)",
    "Bash(kit-toolwatch scan *)", "Bash(kit-toolwatch hold *)",
    # kit-formats: Without --yes they only show what would change.
    "Bash(kit-formats)", "Bash(kit-formats up)", "Bash(kit-formats down *)",
    # kit-schema: It only reads the configuration files and the schemas.
    "Bash(kit-schema)", "Bash(kit-schema *)",
    # kit-commands: Listing, showing, checking, and the usage report only read the registry, the files written
    # from it, and your session and shell history; sync writes a clone's files, so Claude Code asks.
    "Bash(kit-commands)", "Bash(kit-commands list)", "Bash(kit-commands list *)", "Bash(kit-commands show *)",
    "Bash(kit-commands check)", "Bash(kit-commands check *)", "Bash(kit-commands usage)",
    "Bash(kit-commands usage *)", "Bash(kit-commands cost *)", "Bash(kit-commands contracts)",
    "Bash(kit-commands retire)", "Bash(kit-commands retire --*)", "Bash(kit-commands retire trials)",
    "Bash(kit-commands examples)", "Bash(kit-commands slow)", "Bash(kit-commands slow *)",
    "Bash(kit-commands handbook)", "Bash(kit-commands loops)", "Bash(kit-commands loops *)",
    "Bash(kit-commands sweep)", "Bash(kit-commands sweep *)", "Bash(kit-commands reviews)",
    "Bash(kit-commands reviews --json)",
    # kit-sign: verify and fingerprint only read; sign uses your key, so Claude Code asks.
    "Bash(kit-sign verify *)", "Bash(kit-sign fingerprint *)",
    # kit-printpatch: check only reads; print and rebuild write files, so Claude Code asks.
    "Bash(kit-printpatch check *)",
]
ASK += [
    # kit: It runs any of Kit's commands, so a session uses the full names, which your rules know.
    "Bash(kit *)",
    # kit-commitments: mark records your verdict on a proposed commitment, so it asks every time; others only
    # reads your sent mail until --write, which proposes to-dos, so that asks; due sets the day a promise is
    # owed, which is yours to say.
    "Bash(kit-commitments mark *)", "Bash(*kit-commitments others*--write*)", "Bash(kit-commitments due *)",
    # kit-actions: Approving a meeting action puts it in the queue, and dropping one decides it: each asks,
    # every time.
    "Bash(kit-actions approve *)", "Bash(kit-actions drop *)",
    # kit-closure: close ticks to-dos in the queue, so it asks every time.
    "Bash(kit-closure close *)", "Bash(kit-closure *--yes*)",
    # kit-edits: What you corrected is noted, and a preference or a lesson is read by every session after it, so
    # each is yours to say (1.10).
    "Bash(kit-edits saw *)", "Bash(kit-edits keep *)", "Bash(kit-edits no *)", "Bash(kit-edits rule *)",
    # kit-cooloff: release opens a held draft in your mail app, and drop deletes one, so each asks.
    "Bash(kit-cooloff release *)", "Bash(kit-cooloff drop *)",
    # kit-author: Taking a reader off the team, or an endorsement off a book's list, deletes the record, so it
    # asks.
    "Bash(*kit-author readers remove*)", "Bash(*kit-author blurbs remove*)",
    # kit-lent: move only shows what would move until it's told --yes; that takes what you're owed and were
    # refunded out of the list and into the closed folder, and the yes is yours to give.
    "Bash(*kit-lent move*--yes*)",
    # kit-library: Changing what the library catalogs (collections, tags, rules, exclusions) asks first; copying
    # to the phone mirror (iCloud) and staging a file to text both send files off the Mac, so they ask too.
    "Bash(kit-library add *)", "Bash(kit-library remove *)", "Bash(kit-library about *)", "Bash(kit-library tag *)",
    "Bash(kit-library untag *)", "Bash(kit-library rule *)", "Bash(kit-library unrule *)",
    "Bash(kit-library exclude *)", "Bash(kit-library include *)", "Bash(kit-library define *)",
    "Bash(kit-library mirror)", "Bash(kit-library mirror *)", "Bash(kit-library fetch *)",
    # kit-textback: A test answer changes and sends nothing, but a question still asks Claude (a paid run), so
    # it asks first.
    "Bash(kit-textback test *)",
    # kit-letter: Signing a letter with the saved signature asks every time (kit-letter build is allowed).
    "Bash(kit-letter sign *)",
    # kit-settings: The settings page opens a local server that can change the run config and the setup files,
    # so it asks first.
    "Bash(kit-settings ui)", "Bash(kit-settings ui *)",
    # kit-answers: Applying writes answers into a project's question tracker, so it asks every time.
    "Bash(kit-answers apply *)",
    # kit-signoff: part only reads until it's told to write: with --write it records a ruling on a document's
    # sections, so that asks.
    "Bash(*kit-signoff part*--write*)",
    # kit-docsite: A build runs the site's build tool, which runs any plugins or hooks the site's mkdocs.yml
    # names, so it asks.
    "Bash(kit-docsite build)", "Bash(kit-docsite build *)",
    # kit-preread: A pre-read runs Claude on a document (a paid run), so it asks first.
    "Bash(kit-preread *)",
    # kit-review-loop: The run starts four paid agent runs on a draft, and a second opinion when it's on, so it
    # asks first (plan, merge, and feedback make no model call).
    "Bash(kit-review-loop run *)",
    # kit-second-opinion: Run and check send a document to another model, outside Claude, and set changes
    # models.json, so each asks first.
    "Bash(kit-second-opinion run *)", "Bash(kit-second-opinion check *)", "Bash(kit-second-opinion set *)",
    # kit-rehearse: A rehearsal runs Claude on a document (a paid run), so it asks first.
    "Bash(kit-rehearse *)",
    # kit-boardasks: The list only reads; add, drop, and import with --write change what's kept, so they ask.
    "Bash(*kit-boardasks add*)", "Bash(*kit-boardasks drop*)", "Bash(*kit-boardasks import*--write*)",
    # kit-revisit: ack, wait again, and wait end record that you've looked at a decision again, so they ask.
    "Bash(*kit-revisit ack*)", "Bash(*kit-revisit wait again*)", "Bash(*kit-revisit wait end*)",
    # kit-project: quiet only reads until --waiting --write, which keeps a line for each person as a draft in
    # briefs/drafts/: a small thing, and still yours to ask for.
    "Bash(*kit-project quiet*--write*)",
    # kit-peer-lessons: Accepting adds another person's lesson to the ones every session loads, and declining
    # decides it: each asks.
    "Bash(kit-peer-lessons accept *)", "Bash(kit-peer-lessons decline *)",
    # kit-homelab: kit-model --apply changes models.json. night run starts the jobs you queued, and a
    # transcribing one sends a recording to the model kit-lane names. So each asks.
    "Bash(kit-homelab kit-model --apply)", "Bash(kit-homelab kit-model --apply *)", "Bash(kit-homelab night run)",
    # kit-lane: run and transcribe send text or audio to a model outside Claude, so each asks. jobs move and
    # jobs back change which model a job goes to.
    "Bash(kit-lane run *)", "Bash(kit-lane transcribe *)", "Bash(kit-lane jobs move *)", "Bash(kit-lane jobs back *)",
    # kit-chat: A chat job runs Claude (a paid run), so it asks first.
    "Bash(kit-chat *)",
    # kit-permissions: It takes allow rules out of Claude Code's settings, or adds them; door --out writes a
    # file you name.
    "Bash(*kit-permissions prune*--remove*)", "Bash(*kit-permissions reading*--add*)",
    "Bash(*kit-permissions offer*--add*)", "Bash(*kit-permissions door*--out*)",
    # kit-ppmx: A PPM Express call from the command line can change PPM Express (a create_ or update_ tool), so
    # it asks first, and so does adding the server to Claude Desktop's config; making a meeting action's
    # proposal changes PPM Express, so it asks every time, one proposal at a time.
    "Bash(kit-ppmx call *)", "Bash(kit-ppmx desktop)", "Bash(kit-ppmx desktop *)", "Bash(*kit-ppmx actions apply*)",
    # kit-backup: It saves the page about where your backups and passwords are kept, and notes the date (1.10).
    "Bash(kit-backup gone *--write*)",
    # kit-selftest: run starts the whole test suite, which takes minutes, so it asks.
    "Bash(kit-selftest run)", "Bash(kit-selftest run *)", "Bash(kit-selftest canaries --model*)",
    # kit-restday: release sends texts, hold queues one, and wait sleeps for hours, so each asks.
    "Bash(kit-restday release *)", "Bash(kit-restday hold *)", "Bash(kit-restday wait *)",
    # kit-unsent: resend sends a text, and confirm records that one arrived, which only you can say, so they
    # ask.
    "Bash(kit-unsent resend *)", "Bash(kit-unsent confirm *)",
    # kit-hooks: They change which of your hooks the brief runs itself and which run on their own.
    "Bash(kit-hooks isolate *)", "Bash(kit-hooks restore *)",
    # kit-changes: check --write and promote move the state the morning brief compares with, which is the
    # runner's job, so each asks.
    "Bash(kit-changes check *)", "Bash(kit-changes promote)", "Bash(kit-changes promote *)",
    # kit-sections: append changes a brief and keep the state the next brief compares with: the runner's calls,
    # so each asks.
    "Bash(kit-sections append *)", "Bash(kit-sections keep *)",
    # kit-tuning: yes and drop change what every brief is asked for, and record adds to the tally, so each asks.
    "Bash(kit-tuning yes *)", "Bash(kit-tuning drop *)", "Bash(kit-tuning record *)",
    "Bash(kit-tuning propose --write*)",
    # kit-replay: A replay reruns steps and a model run, at a cost, and a resend delivers a brief again: each
    # asks, every time, separately.
    "Bash(*kit-replay*--yes*)", "Bash(*kit-replay*--resend*)",
    # kit-try: It runs any of Kit's commands, and shows what they show, so your rules for each command's own
    # name don't see it.
    "Bash(kit-try *)",
    # kit-expiry: move only shows what would move until it's told --yes; that takes what each renewal costs out
    # of the list and into the closed folder, and the yes is yours to give.
    "Bash(*kit-expiry move*--yes*)",
    # kit-toolwatch: Approving lets every unattended run use a new tool that may write, send, or trade, so it
    # asks.
    "Bash(kit-toolwatch approve *)",
    # kit-formats: --yes rewrites Kit's records (a copy of each is kept).
    "Bash(kit-formats *--yes*)",
]
# Allow rules earlier versions added that now ask instead. Activate takes them out again, but only where the install
# record shows Kit added them (an owner's own rule of the same text stays).
RETIRED_ALLOW = ["Bash(kit-handoffs * brief)", "Bash(kit-commitments mark *)", "Bash(kit-library mirror *)",
                 "Bash(kit-library fetch *)", "Bash(kit-docsite *)", "Bash(kit-commands retire *)"]
# <<< kit-commands

# Claude Code hooks Kit adds to settings.json: the long-session token watchdog (kit-mcp-watch) on every MCP call's
# result and failure, and the untrusted label on every connector's and the web's result ("the result above came
# from the jira connector, outside Kit, so it's untrusted"). They only log, label, and advise; they never block a
# call (kit-hook exits 1 at worst, which Claude Code treats as a non-blocking error). And the brief linter
# (kit-brieflint, 1.8.17) on every brief handed to an agent (the Agent tool; Task before Claude Code 2): a brief that
# breaks a standing rule gets "ask" (BRIEF_LINT), so Claude Code asks the owner and a run nobody watches turns it
# down; a failure inside the linter never stops a call. Removed again by deactivate, by their exact command.
WATCH = '/bin/sh "$HOME/Claude/Agents/kit/.install/shared/bin/kit-hook" kit-mcp-watch {event} || exit 1'
BRIEFLINT = '/bin/sh "$HOME/Claude/Agents/kit/.install/shared/bin/kit-hook" kit-brieflint brief || exit 1'
HOOKS = [("PostToolUse", "mcp__.*", WATCH.format(event="post")),
         ("PostToolUseFailure", "mcp__.*", WATCH.format(event="fail")),
         ("PostToolUse", "WebFetch|WebSearch", WATCH.format(event="web")),
         ("PreToolUse", "Agent|Task", BRIEFLINT)]


def add_hooks(data, s):
    """Add Kit's hooks to settings.json's "hooks", recording each in the manifest. A "hooks" value that isn't the
    shape Claude Code uses is left alone, with a note."""
    hooks = data.get("hooks")
    if hooks is None:
        hooks = data["hooks"] = {}
        s["created_hooks"] = True
    if not isinstance(hooks, dict):
        print('note: "hooks" in settings.json isn\'t an object, so Kit\'s hooks weren\'t added.')
        return
    added = s.setdefault("added_hooks", [])
    for event, matcher, cmd in HOOKS:
        groups = hooks.setdefault(event, [])
        if not isinstance(groups, list):
            print(f'note: "hooks.{event}" in settings.json isn\'t a list, so Kit\'s hook wasn\'t added there.')
            continue
        have = any(isinstance(g, dict) and any(isinstance(h, dict) and h.get("command") == cmd
                                               for h in (g.get("hooks") or [])) for g in groups)
        if not have:
            groups.append({"matcher": matcher, "hooks": [{"type": "command", "command": cmd, "timeout": 10}]})
        if [event, cmd] not in added:
            added.append([event, cmd])


def remove_hooks(data, s):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return
    for event, cmd in [tuple(x) for x in (s.get("added_hooks") or [])] or [(e, c) for e, _, c in HOOKS]:
        groups = hooks.get(event)
        if not isinstance(groups, list):
            continue
        keep = []
        for g in groups:
            if isinstance(g, dict) and isinstance(g.get("hooks"), list):
                g["hooks"] = [h for h in g["hooks"] if not (isinstance(h, dict) and h.get("command") == cmd)]
                if not g["hooks"]:
                    continue
            keep.append(g)
        if keep:
            hooks[event] = keep
        else:
            hooks.pop(event, None)
    if not hooks and s.get("created_hooks"):
        data.pop("hooks", None)


class Fail(Exception):
    """A problem to report; the command exits with status 1 and nothing further is changed."""


def _first_name(full):
    """The first name in a display name: "Alex Rivera" and "Rivera, Alex" give "Alex", and
    "Dr. Maria L. Chen Jr." gives "Maria". Empty when nothing in it looks like a name."""
    full = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", full or "")   # "(Contractor)", "[EXT]"
    if "," in full:                                             # directory style: "Last, First"
        full = full.split(",", 1)[1]
    for part in full.split():
        if not part.endswith(".") and any(c.isalpha() for c in part):
            return part
    return ""


def _windows_full_name():
    """The Windows account's display name: the directory's for a domain or work account, else the
    local account's full name. Empty when neither is set or reachable."""
    try:
        import ctypes
        from ctypes import wintypes
        get = ctypes.windll.secur32.GetUserNameExW
        get.argtypes = [ctypes.c_int, ctypes.c_wchar_p, ctypes.POINTER(wintypes.ULONG)]
        get.restype = wintypes.BOOLEAN
        size = wintypes.ULONG(512)
        buf = ctypes.create_unicode_buffer(size.value)
        if get(3, buf, ctypes.byref(size)) and buf.value.strip():   # 3 = NameDisplay
            return buf.value.strip()
    except Exception:  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
        pass
    try:
        import ctypes
        from ctypes import wintypes

        class USER_INFO_10(ctypes.Structure):
            _fields_ = [("name", ctypes.c_wchar_p), ("comment", ctypes.c_wchar_p),
                        ("usr_comment", ctypes.c_wchar_p), ("full_name", ctypes.c_wchar_p)]
        netapi = ctypes.windll.netapi32
        netapi.NetUserGetInfo.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, wintypes.DWORD,
                                          ctypes.POINTER(ctypes.c_void_p)]
        netapi.NetUserGetInfo.restype = wintypes.DWORD
        ptr = ctypes.c_void_p()
        if netapi.NetUserGetInfo(None, os.environ.get("USERNAME", ""), 10, ctypes.byref(ptr)) == 0 and ptr.value:
            try:
                return (ctypes.cast(ptr, ctypes.POINTER(USER_INFO_10)).contents.full_name or "").strip()
            finally:
                netapi.NetApiBufferFree(ptr)
    except Exception:  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
        pass
    return ""


def _interactive():
    """Someone at the keyboard: input and output are both a terminal. On Windows the NUL device
    also claims to be one, so there it must be a real console as well."""
    try:
        if not (sys.stdin and sys.stdin.isatty() and sys.stdout and sys.stdout.isatty()):
            return False
        if os.name == "nt":
            import ctypes
            import msvcrt
            mode = ctypes.c_ulong()
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)))
        return True
    except Exception:  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
        return False


RUN_CONFIG = INSTALL_DIR / "shared/morning/config"


def _named():
    """(the name already in Kit's run settings, whether it's only the one the settings' example had before 1.10.2)."""
    import kit_runconfig
    name = str(kit_runconfig.read(RUN_CONFIG).get("OWNER_NAME") or "").strip()
    return name, name == "Alex"


def _queue_name():
    """What an earlier install called its owner: the heading it put in the queue, or ""."""
    import kit_queue
    try:
        name = kit_queue.owner_section((KIT / "QUEUE.md").read_text(encoding="utf-8", errors="replace").splitlines()) or ""
    except OSError:
        name = ""
    return "" if name in ("your owner", "Owner") or "{{" in name else name


def record_owner():
    """Put the owner's name in the run settings when there's none, so the runs, the briefs, and the handbook call them one thing (1.10.2).
    A name that's there is theirs and stays. With no settings yet, they start as the example, with the name filled in. What to say about it, or ""."""
    name, example = _named()
    if name:
        other = owner()
        return (f"Kit's runs call you {name}, as its example settings did, and your new files say {other}: set the one you want with kit-settings (OWNER_NAME)."
                if example and other not in (name, "your owner") else "")
    new = owner()
    if new == "your owner" or not re.fullmatch(r"[\w .,'\u2019-]{1,60}", new):    # the settings are read as shell
        return "Kit doesn't know what to call you yet: set OWNER_NAME with kit-settings."
    try:
        start = RUN_CONFIG if RUN_CONFIG.exists() else RUN_CONFIG.with_name("config.example")      # a new one has every setting in it, as kit-settings starts it
        was = start.read_bytes().decode("utf-8") if start.exists() else ""
    except (OSError, UnicodeDecodeError):
        return f"Kit couldn't read {RUN_CONFIG}, so it left it alone: put OWNER_NAME=\"{new}\" in it."
    end, line = "\r\n" if "\r\n" in was else "\n", f'OWNER_NAME="{new}"'
    text, n = re.subn(r"(?m)^OWNER_NAME=[^\r\n]*", lambda m: line, was)
    RUN_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(RUN_CONFIG, text if n else was + (end if was and not was.endswith("\n") else "") + line + end)
    return f"Kit will call you {new} (OWNER_NAME in its settings; kit-settings changes it)."


def _owner_name():
    """First name for {{OWNER}} in templates: OWNER_NAME in the run settings (1.10.2); else KIT_OWNER; else what an
    earlier install called them; else the first name in the account's full
    name (the macOS or Linux account's real name; on Windows the directory's display name, or the
    local account's full name); else, with someone at the keyboard, ask. Never the bare login (a
    name like "arivera" or "jsmith"), which isn't what anyone wants to be called."""
    name, example = _named()
    if name and not example:
        return name
    name = os.environ.get("KIT_OWNER", "").strip() or _queue_name()
    if name:
        return name
    login = (os.environ.get("USER") or os.environ.get("USERNAME") or "").strip()
    full = ""
    if os.name == "nt":
        full = _windows_full_name()
    else:
        try:
            import pwd  # POSIX only
            full = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0]
        except Exception:  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
            full = ""
    if full.strip().lower() == login.lower():   # the "full name" is just the login again
        full = ""
    name = _first_name(full)
    if not name and _interactive():
        try:
            name = input("What first name should Kit call you? ").strip()
        except EOFError:
            name = ""
    return name or "your owner"


_OWNER = None


def owner():
    """The owner's name for the templates, worked out once, when a template first needs it."""
    global _OWNER
    if _OWNER is None:
        _OWNER = _owner_name()
    return _OWNER


# What the templates call this computer ("on Alex's PC").
COMPUTER = "Mac" if sys.platform == "darwin" else ("PC" if os.name == "nt" else "computer")


def today():
    d = kit_day.today()
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def stamp():
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def real(path):
    """Write through symlinks (for dotfile setups) instead of replacing them."""
    return path.resolve() if path.is_symlink() else path


def write_text_atomic(path, text, new_mode=0o600):
    path = real(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = (path.stat().st_mode & 0o777) if path.exists() else new_mode
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")      # its own (1.10): two at once wrote one
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if os.name != "nt":            # POSIX permission bits are meaningless on Windows
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise


def backup(label):
    # 1.9.10: a folder of its own for each copy. Two made in one second shared a folder, and the second replaced the first.
    base, n = INSTALL_DIR / "backups" / f"{stamp()}-{label}", 1
    dest = base
    saved = []
    for src in (CLAUDE_MD, SETTINGS):
        if src.exists():
            while not saved:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.mkdir()                      # the making decides whose it is
                    break
                except FileExistsError:
                    n += 1
                    dest = base.with_name(f"{base.name}-{n}")
            shutil.copy2(str(real(src)), str(dest / src.name))
            saved.append(src.name)
    return dest if saved else None


def load_settings():
    """Return (settings dict, existed). Refuses anything it can't safely edit."""
    if not SETTINGS.exists():
        return {}, False
    try:
        data = json.loads(real(SETTINGS).read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise Fail(f"{SETTINGS} isn't valid JSON ({exc}). Nothing was changed; fix it and run this again.")
    if not isinstance(data, dict):
        raise Fail(f"{SETTINGS} doesn't hold a JSON object. Nothing was changed.")
    perms = data.get("permissions")
    if perms is not None and not isinstance(perms, dict):
        raise Fail(f'"permissions" in {SETTINGS} isn\'t an object. Nothing was changed.')
    for key in ("allow", "ask", "additionalDirectories"):
        if perms and key in perms and not isinstance(perms[key], list):
            raise Fail(f'"permissions.{key}" in {SETTINGS} isn\'t a list. Nothing was changed.')
    return data, True


def save_settings(data):
    write_text_atomic(SETTINGS, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def new_manifest():
    return {
        "kit_home": str(KIT),
        "installed": today(),
        "claude_md": {"created_file": False, "added_text": "", "added_newline": False},
        "settings": {
            "created_file": False,
            "created_permissions": False,
            "created_lists": [],
            "added": {"allow": [], "ask": [], "additionalDirectories": []},
            "auto_memory": {"changed": False, "previous": None},
        },
    }


def read_manifest():
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- commands

def cmd_check(args):
    data, _ = load_settings()
    if CLAUDE_MD.exists():
        try:
            real(CLAUDE_MD).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise Fail(f"can't read {CLAUDE_MD} ({exc.__class__.__name__}). Nothing was changed.")
    if (data.get("permissions") or {}).get("defaultMode") == "bypassPermissions":
        print("note: your settings run Claude Code with permission prompts bypassed. Kit's approval "
              "rules only work with prompts on, so consider changing defaultMode.")
    return 0


def cmd_scaffold(args):
    src = REPO / "kit"
    if not src.is_dir():
        raise Fail(f"can't find the starter files in {src}; run this from the unzipped package")
    KIT.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(KIT, 0o700)
    for folder in ("memory/people", "memory/projects", "memory/context", "memory/personal",
                   "memory/personal/decisions", "lessons", "preferences", ".install/backups"):
        (KIT / folder).mkdir(parents=True, exist_ok=True)
    date = today()
    before = kit_version.inventory(INSTALL_DIR)     # what the last install had, for release notes
    created, kept, newer = [], [], []
    marks = _read_agent_marks()
    agents = {"created": [], "updated": [], "current": [], "kept": []}
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = path.relative_to(src)
        dest = KIT / rel
        text = _render(path.read_text(encoding="utf-8"), date)
        if rel.parts[0] == "agents" and rel.suffix == ".md" and len(rel.parts) == 2:
            agents[_scaffold_agent(rel, dest, text, date, marks)].append(rel.stem)
            continue
        if not dest.exists():
            write_text_atomic(dest, text)
            created.append(str(rel))
        elif dest.read_text(encoding="utf-8", errors="replace") != text:      # one saved in another encoding is an edit of yours; it stopped the install (1.10)
            if rel.as_posix() == "KIT.md":
                write_text_atomic(dest.with_name("KIT.md.new"), text)
                newer.append(str(rel))
            else:
                kept.append(str(rel))   # Kit's notes and your edits always win over the starter files
    # Keep a complete copy of the whole package under .install, so nothing has to stay in
    # ~/Downloads and the scheduled runners/plists always find tools at a stable nested path.
    if REPO.resolve() != INSTALL_DIR.resolve():
        for name in ("README.md", "INSTALL.md", "DESIGN.md", "VERSION", "CHANGELOG.md", "GOVERNANCE.md",
                     "ONBOARDING.md"):
            if (REPO / name).exists():
                shutil.copy2(str(REPO / name), str(INSTALL_DIR / name))
        if (REPO / "tests/evals").is_dir():   # kit-evals reads its cases from here in the live Kit
            shutil.copytree(str(REPO / "tests/evals"), str(INSTALL_DIR / "tests/evals"), dirs_exist_ok=True)
        for sub in ("kit", "shared", "platform"):
            s = REPO / sub
            if s.is_dir():
                # Copy over the top rather than rmtree + copytree: a re-run refreshes the
                # packaged files and keeps what this install added (shared/morning/config,
                # the built KitCal and KitMail apps).
                shutil.copytree(str(s), str(INSTALL_DIR / sub), dirs_exist_ok=True)
    if os.name != "nt":
        for rel in ("shared/kit_setup.py", "platform/mac/install.sh", "platform/mac/uninstall.sh"):
            p = INSTALL_DIR / rel
            if p.exists():
                os.chmod(p, 0o700)
    if any(agents.values()):
        write_text_atomic(AGENT_MARK, json.dumps(marks, indent=2, sort_keys=True) + "\n")
    said = record_owner()
    print(f"Kit's files: {len(created)} created, {len(kept)} kept as they were.")
    print(f"Kit's staff in {KIT / 'agents'}: {len(agents['created'])} added, {len(agents['updated'])} updated, "
          f"{len(agents['current'])} already current, {len(agents['kept'])} kept (edited by you).")
    for name in agents["kept"]:
        print(f"Kept agent {name}: you've edited {KIT / 'agents' / (name + '.md')}, so it was left as it is. "
              f"Kit's version is in {INSTALL_DIR / 'kit' / 'agents' / (name + '.md')}.")
    prev, cur = kit_version.record(REPO, INSTALL_DIR)
    notes = kit_version.write_release_notes(KIT, REPO, prev, cur, before, kit_version.inventory(INSTALL_DIR))
    if notes:
        print(f"Kit updated from {prev.get('version')} to {cur['version']} ({cur['commit'][:7]}); "
              f"release notes in {notes}.")
    elif not prev:
        print(f"Kit version {cur['version']} ({cur['commit'][:7]}).")
    if said:
        print(said)
    if newer:
        print("Kept your KIT.md; the packaged version is KIT.md.new, so compare and merge if you like.")
    report_skills(install_skills())
    report_agents(install_agents())
    return 0


def _render(text, date):
    text = text.replace("{{DATE}}", date).replace("{{COMPUTER}}", COMPUTER)
    return text.replace("{{OWNER}}", owner()) if "{{OWNER}}" in text else text


def _agent_hash(text):
    """sha256 of an agent file without its `model:` line, which kit-models apply sets."""
    return hashlib.sha256(re.sub(r"(?m)^model:.*\n?", "", text, count=1).encode("utf-8")).hexdigest()


def _read_agent_marks():
    try:
        data = json.loads(AGENT_MARK.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _models_line(name, live_text):
    """The `model:` value the agent should carry: models.json's choice when there is one, else the
    line the live file already has (None to keep the packaged one)."""
    try:
        import kit_models as km
        cfg = km.load(KIT)
        if cfg.get("_path") or cfg.get("_per_agent"):
            return km.resolve_agent(cfg, name)["model"]
    except Exception:   # a broken models.json is kit-models check's to report, not the installer's  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
        pass
    m = re.search(r"(?m)^model:\s*(\S+)", live_text or "")
    return m.group(1) if m else None


def _with_model(text, model):
    if not model:
        return text
    try:
        import kit_models as km
        return km.set_model_line(text, model)
    except Exception:  # noqa: BLE001 - quiet: the installer runs before Kit's log folder is there
        return text


def _scaffold_agent(rel, dest, text, date, marks):
    """Install or refresh one agent in Kit's folder. Returns created, updated, current, or kept.
    An agent is refreshed only when it is Kit's unedited copy: it matches the hash recorded when Kit
    last wrote it or, for installs from before that record, the previously installed package copy.
    The `model:` line is left out of the comparison and kept as models.json sets it."""
    name, want = rel.stem, _agent_hash(text)
    if not dest.exists():
        write_text_atomic(dest, _with_model(text, _models_line(name, None)))
        marks[name] = want
        return "created"
    live = dest.read_text(encoding="utf-8", errors="replace")
    have = _agent_hash(live)
    if have == want:
        marks[name] = want
        return "current"
    base = marks.get(name)
    if base is None:
        prev = INSTALL_DIR / "kit" / rel   # the last install's package copy, before it's replaced below
        if prev.is_file() and prev.resolve() != (REPO / "kit" / rel).resolve():
            base = _agent_hash(_render(prev.read_text(encoding="utf-8"), date))
    if have != base:
        return "kept"     # the owner's edits win over Kit's version
    write_text_atomic(dest, _with_model(text, _models_line(name, live)))
    marks[name] = want
    return "updated"


def install_agents(src=None, dest_root=None):
    """Copy Kit's agents into ~/.claude/agents, where Claude Code loads them (as doctor.py
    --fix-agents does). Returns (installed, updated, current) name lists."""
    src = src or KIT / "agents"
    dest_root = dest_root or AGENTS_HOME
    installed, updated, current = [], [], []
    if not src.is_dir():
        return installed, updated, current
    dest_root.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.md")):
        dest, text = dest_root / f.name, f.read_text(encoding="utf-8")
        if dest.exists() and dest.read_text(encoding="utf-8") == text:
            current.append(f.stem)
            continue
        (updated if dest.exists() else installed).append(f.stem)
        write_text_atomic(dest, text)
    return installed, updated, current


def report_agents(result):
    installed, updated, current = result
    print(f"Kit's staff in {AGENTS_HOME}: {len(installed)} installed, {len(updated)} updated, "
          f"{len(current)} already current.")


def cmd_agents(args):
    report_agents(install_agents())
    return 0


def _skill_hash(folder):
    """sha256 over a skill folder's files (not Kit's marker), so edits since install show up."""
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != SKILL_MARK):
        h.update(f.relative_to(folder).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def install_skills(src=None, dest_root=None):
    """Copy each kit/skills/<name> into ~/.claude/skills/<name>. Never overwrites a skill the
    owner has: a folder of that name that Kit didn't install, or that changed since Kit installed
    it, is skipped and reported. Returns (installed, updated, current, skipped) name lists."""
    src = src or REPO / "kit" / "skills"
    dest_root = dest_root or SKILLS_HOME
    installed, updated, current, skipped = [], [], [], []
    if not src.is_dir():
        return installed, updated, current, skipped
    for folder in sorted(p for p in src.iterdir() if (p / "SKILL.md").is_file()):
        dest = dest_root / folder.name
        want = _skill_hash(folder)
        if dest.exists():
            try:
                mark = json.loads((dest / SKILL_MARK).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                mark = None
            if not isinstance(mark, dict) or mark.get("sha256") != _skill_hash(dest):
                skipped.append(folder.name)          # the owner's own skill, or edited since
                continue
            if mark["sha256"] == want:
                current.append(folder.name)
                continue
            updated.append(folder.name)
        else:
            installed.append(folder.name)
        # Copied whole beside it, then put in its place (1.10): a copy that stopped halfway had taken the old one, and what it left read as yours.
        dest_root.mkdir(parents=True, exist_ok=True)
        fresh = dest_root / f".{folder.name}.kit-new"
        if fresh.exists():
            shutil.rmtree(str(fresh))
        shutil.copytree(str(folder), str(fresh), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        write_text_atomic(fresh / SKILL_MARK, json.dumps(
            {"installed_by": "kit", "date": today(), "sha256": want}, indent=2) + "\n")
        old = dest_root / f".{folder.name}.kit-old"
        if old.exists():
            shutil.rmtree(str(old))
        if dest.exists():
            os.replace(str(dest), str(old))          # Kit's own, unedited copy: out of the way first, and gone once the new one is in (1.10.2)
        os.replace(str(fresh), str(dest))
        if old.exists():
            shutil.rmtree(str(old))
    return installed, updated, current, skipped


def report_skills(result):
    installed, updated, current, skipped = result
    parts = [f"{len(installed)} installed", f"{len(updated)} updated", f"{len(current)} already current"]
    print(f"Kit's skills in {SKILLS_HOME}: " + ", ".join(parts) + ".")
    for name in skipped:
        print(f"Skipped skill {name}: {SKILLS_HOME / name} is yours (or was edited), so it was left "
              f"as it is. Kit's version is in {REPO / 'kit' / 'skills' / name}.")


def cmd_skills(args):
    report_skills(install_skills())
    return 0


PERMISSION_CHANGES = INSTALL_DIR / "state" / "permission-changes.json"


def held_tools():
    """The tools the new-tool alarm holds from unattended runs (its held list alone), as their rules."""
    try:
        d = json.loads((INSTALL_DIR / "state" / "toolwatch-held.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    held = d.get("held", []) if isinstance(d, dict) else d if isinstance(d, list) else []
    return [h if isinstance(h, str) else str(h.get("rule") or h.get("tool") or "") for h in held if h]


def report_permission_changes(changes):
    """Say what this install did to Claude Code's rules, and what the new-tool alarm still holds (1.8.29); keep it in
    .install/state/permission-changes.json for kit-permissions changes and the release notes."""
    held = held_tools()
    rec = dict(changes, held=held, version=_version(), date=today())
    try:
        PERMISSION_CHANGES.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(PERMISSION_CHANGES, json.dumps(rec, indent=1) + "\n")
    except OSError:
        pass
    bits = []
    if changes["added"]:
        bits.append(f"added {len(changes['added'])} rule{'s' if len(changes['added']) != 1 else ''} ("
                    + ", ".join(changes["added"][:6]) + (", ..." if len(changes["added"]) > 6 else "") + ")")
    if changes["retired"]:
        bits.append("retired " + ", ".join(changes["retired"]))
    if changes["left_out"]:
        bits.append("left out (your allow list has them) " + ", ".join(changes["left_out"]))
    bits.append(f"kept {changes['kept']} as they were")
    print("Claude Code's rules: " + "; ".join(bits) + ".")
    if held:
        print(f"The new-tool alarm still holds {len(held)} tool{'s' if len(held) != 1 else ''} from unattended runs: "
              + ", ".join(held[:8]) + (", ..." if len(held) > 8 else "") + " (kit-toolwatch approve SERVER TOOL --yes)")
    try:                                                  # 1.9.8: reading forms that would still ask first; none is added here
        import kit_call                                   # asked as a command: the registry's own module sits above this one
        tools = Path(__file__).resolve().parent / "bin"
        got = kit_call.answer([sys.executable, str(tools / "kit-permissions"), "reading", "--json"], limit=30, what="the list of reading forms", kind=dict)
        asks = got.get("ask") or []
        if asks:
            print(f"{len(asks)} form{'s' if len(asks) != 1 else ''} of Kit's commands that only read would still ask first in a session. "
                  "`kit-permissions reading` lists them and adds the ones you choose.")
    except Exception:                                     # noqa: BLE001 - quiet: a line of advice, never what stops an install
        pass


def _version():
    for p in (INSTALL_DIR / "VERSION", Path(__file__).resolve().parent.parent / "VERSION"):
        try:
            return p.read_text(encoding="utf-8").strip()
        except OSError:
            continue
    return ""


def merge_rules(perms, s):
    """Claude Code's rules for Kit (1.8.29, from cmd_activate): retire the allow rules Kit added that it no longer
    wants, add ALLOW and ASK (an ask rule the owner moved to their own allow list is left out, and said so), and
    return what changed: {"added", "retired", "kept", "left_out"} for report_permission_changes(). PERMS is
    settings.json's "permissions" and S the install record's "settings"; both are changed in place."""
    changes = {"added": [], "retired": [], "kept": 0, "left_out": []}
    for item in RETIRED_ALLOW:
        if item in s["added"]["allow"] and item in (perms.get("allow") or []):
            perms["allow"].remove(item)
            s["added"]["allow"].remove(item)
            changes["retired"].append(f"allow {item}")
    # An ask rule the owner has moved to their own allow list (one Kit didn't add) is the owner's decision: an ask
    # rule beats an allow rule, so adding it back would undo that decision on every install. Leave it out, say so.
    owner_allowed = [r for r in ASK if r in (perms.get("allow") or []) and r not in s["added"]["allow"]]
    declined = [r for r in ALLOW if r in (s.get("declined") or []) and r not in (perms.get("allow") or [])]      # 1.8.49
    for key, wanted in (("allow", [r for r in ALLOW if r not in declined]), ("ask", ASK), ("additionalDirectories", [str(KIT)])):
        if key not in perms:
            perms[key] = []
            if key not in s["created_lists"]:
                s["created_lists"].append(key)
        for item in wanted:
            if key == "ask" and item in owner_allowed:
                if item in s["added"]["ask"]:
                    s["added"]["ask"].remove(item)
                continue
            if item not in perms[key]:
                perms[key].append(item)
                if item not in s["added"][key]:
                    s["added"][key].append(item)
                if key != "additionalDirectories":
                    changes["added"].append(f"{key} {item}")
            elif key != "additionalDirectories":
                changes["kept"] += 1
    if declined:
        changes["declined"] = [f"allow {r}" for r in declined]
        print(f"Left out {len(declined)} allow rule{'s' if len(declined) != 1 else ''} you took out with kit-permissions prune.")
    left_out = [r for r in owner_allowed if r not in perms["ask"]]
    changes["left_out"] = [f"ask {r}" for r in left_out]
    if left_out:
        print("Left out Kit's ask rule for " + ", ".join(left_out) + ": your allow list has it. Take it out "
              "of your allow list and rerun the installer to have Claude Code ask again.")
    return changes


def cmd_activate(args):
    data, existed = load_settings()                 # validates before anything is written
    claude_md_text = real(CLAUDE_MD).read_text(encoding="utf-8") if CLAUDE_MD.exists() else None
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    saved = backup("before-install")
    man = read_manifest() or new_manifest()
    s, c = man["settings"], man["claude_md"]

    # settings.json
    if not existed:
        s["created_file"] = True
    perms = data.get("permissions")
    if perms is None:
        perms = data["permissions"] = {}
        s["created_permissions"] = True
    changes = merge_rules(perms, s)
    add_hooks(data, s)
    # What Kit adds is on record before it's added (1.10): a stop between the two left Kit's rules with nothing to say whose they were.
    write_text_atomic(MANIFEST, json.dumps(man, indent=2) + "\n")
    auto = s["auto_memory"]
    if auto.get("changed"):   # an earlier version of this installer turned auto memory off: undo that
        if data.get("autoMemoryEnabled") is False:
            if auto["previous"] == "absent":
                data.pop("autoMemoryEnabled", None)
            else:
                data["autoMemoryEnabled"] = auto["previous"]
        auto["changed"] = False
        print("Turned Claude Code's auto memory back on, the way it was before Kit.")
    save_settings(data)

    # CLAUDE.md
    text = claude_md_text or ""
    if IMPORT_LINE not in (line.strip() for line in text.splitlines()):
        added_newline = bool(text) and not text.endswith("\n")
        if os.name == "nt":
            uninstall_hint = ("powershell -ExecutionPolicy Bypass -File "
                              "~/Claude/Agents/kit/.install/platform/windows/uninstall.ps1")
        else:
            uninstall_hint = "bash ~/Claude/Agents/kit/.install/platform/mac/uninstall.sh"
        block = ("\n" if text else "") + (
            f"{COMMENT_START}{today()}. To take Kit out, run "
            f"{uninstall_hint} -->\n{IMPORT_LINE}\n")
        c.update({"created_file": claude_md_text is None, "added_text": block, "added_newline": added_newline})
        write_text_atomic(MANIFEST, json.dumps(man, indent=2) + "\n")
        write_text_atomic(CLAUDE_MD, text + ("\n" if added_newline else "") + block)

    write_text_atomic(MANIFEST, json.dumps(man, indent=2) + "\n")
    report_permission_changes(changes)
    print("Kit is now loaded in every Claude Code session.")
    if saved:
        print(f"Backups of your Claude Code files: {saved}")
    return 0


def cmd_deactivate(args):
    man = read_manifest()
    data, existed = load_settings()
    saved = backup("before-uninstall")
    if man is None:
        print("note: no install record found, so only Kit-specific entries are removed; "
              "general command rules and auto memory are left alone.")
        man = new_manifest()
        man["settings"]["added"] = {
            "allow": ALLOW, "ask": [r for r in ASK if K in r], "additionalDirectories": [str(KIT)]}
    s, c = man["settings"], man["claude_md"]

    if existed:
        perms = data.get("permissions")
        if isinstance(perms, dict):
            for key, items in s["added"].items():
                if isinstance(perms.get(key), list):
                    perms[key] = [x for x in perms[key] if x not in items]
                    if not perms[key] and key in s["created_lists"]:
                        del perms[key]
            if not perms and s["created_permissions"]:
                del data["permissions"]
        remove_hooks(data, s)
        auto = s["auto_memory"]
        if auto["changed"] and data.get("autoMemoryEnabled") is False:   # untouched since install
            if auto["previous"] == "absent":
                data.pop("autoMemoryEnabled", None)
            else:
                data["autoMemoryEnabled"] = auto["previous"]
        if not data and s["created_file"]:
            real(SETTINGS).unlink()
        else:
            save_settings(data)

    if CLAUDE_MD.exists():
        text = real(CLAUDE_MD).read_text(encoding="utf-8")
        block = c.get("added_text") or ""
        if block and text.endswith(block):
            text = text[: -len(block)]
            if c.get("added_newline") and text.endswith("\n"):
                text = text[:-1]
        else:   # edited since install: remove just Kit's two lines
            text = "".join(line for line in text.splitlines(keepends=True)
                           if line.strip() != IMPORT_LINE and not line.strip().startswith(COMMENT_START))
        if not text.strip() and c.get("created_file"):
            real(CLAUDE_MD).unlink()
        else:
            write_text_atomic(CLAUDE_MD, text)

    if MANIFEST.exists():
        MANIFEST.rename(MANIFEST.with_name(f"manifest.removed-{stamp()}.json"))
    print("Kit is out of Claude Code: the import line and Kit's settings are removed.")
    if saved:
        print(f"Backups taken first: {saved}")
    return 0


def cmd_guardcheck(args):
    """Claude Code lets a connector call through when a guard hook can't start (no Python, or only the
    Microsoft Store's python3 stub), so the installers check the installed hooks really block."""
    import guard_check
    results, skipped = guard_check.check_all(AGENTS_HOME)
    if skipped:
        print(f"Connector guard: not checked: {skipped}.")
        return 0
    if not results:
        return 0
    bad, lines = guard_check.summary(results)
    if not bad:
        print(f"Connector guard: checked {len(results)} agents in {AGENTS_HOME}: each blocks a write and allows a read.")
        for line in guard_check.grouped(results, "notes"):
            print(f"  note: {line}")
        return 0
    print("kit: the connector guard doesn't work in these agents:", file=sys.stderr)
    for line in lines:
        print(f"  {line}", file=sys.stderr)
    print("kit: install Python 3.8 or newer so that python3, py -3, or python runs it (the Microsoft Store's\n"
          "     python3 stub doesn't count), or set KIT_PYTHON to one. An agent you edited needs the hooks of\n"
          "     Kit's own copy (.install/kit/agents). Then run the installer again; INSTALL.md, Troubleshooting,\n"
          "     has the details.", file=sys.stderr)
    return 1


def main(argv=None):
    if os.name != "nt":
        os.umask(0o077)
    parser = argparse.ArgumentParser(prog="kit_setup", description="Install or remove Kit.")
    sub = parser.add_subparsers(dest="cmd")
    sub.required = True
    sub.add_parser("check")
    sub.add_parser("scaffold")
    sub.add_parser("skills")
    sub.add_parser("agents")
    sub.add_parser("activate")
    sub.add_parser("deactivate")
    sub.add_parser("guardcheck")
    args = parser.parse_args(argv)
    handlers = {"check": cmd_check, "scaffold": cmd_scaffold, "skills": cmd_skills, "agents": cmd_agents, "activate": cmd_activate,
                "deactivate": cmd_deactivate, "guardcheck": cmd_guardcheck}
    try:
        return handlers[args.cmd](args) or 0
    except Fail as exc:
        print(f"kit: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
