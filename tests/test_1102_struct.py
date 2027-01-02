#!/usr/bin/env python3
"""Kit 1.10.2, the parts taken out of their commands and the checks on all of them: a design's figures in any order (307), a page's and a picture's
evidence (308), and every record Kit keeps saved, read, and saved again (330). Made-up records in throwaway Kits; no network, no model.
Run: python3 tests/test_1102_struct.py"""
import os
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
INSTALL = HERE.parent
sys.path[:0] = [str(HERE), str(INSTALL / "shared")]

import roundtrip  # noqa: E402
from small197 import check, done, new_kit, run  # noqa: E402


# ------------------------------------------------------------------ the records, one row each (roundtrip.py says what a row is)
BK = {"Claude/Agents/kit/author/books.json":'{"books": [{"title": "Quiet Waters", "status": "editing"}, {"title": "Two", "status": "editing"}]}'}


def b(**k):
    return dict({"files": BK}, **k)


W = '"Quiet Waters"'
PUBLIC = [
("answers.json",["kit-answers keep {A} --answer {N} --source 'The manual'"],None,"kit-answers kept"),
("author/books.json",["kit-author book add {A}"],None,"kit-author books",{"says":"A"}),
("author/bible/*.json",["kit-author bible Valley add {A} --fact eyes={N}"],None,"kit-author bible Valley"),
("author/readers/*.json",["kit-author readers add {A} --note {N}"],None,"kit-author readers"),
("author/promises.json",[f"kit-author promises {W} from {{H}}/cover.txt"],f"kit-author promises {W} from {{H}}/more.txt",f"kit-author promises {W}",b(says="N",shows="N",files=dict(BK,**{"cover.txt":"- {N}\n- This book shows how rivers begin.\n","more.txt":"- It teaches you to row.\n"}))),
("author/declined.json",[f"kit-author declined {W} add {{A}} 'as proposed' --why {{N}}"],None,f"kit-author declined {W}",b()),
("author/listings.json",[f"kit-author listing {W} --subtitle {{A}}"],"kit-author listing Two --subtitle {B}",f"kit-author listing {W}",b(says="A")),
("author/press.json",["kit-author press bio --short {A} --long {N}"],f"kit-author press {W} --contact {{B}} --order Shop=https://example.com/x","",b(rc=[1])),
("author/signing/signing.json",["kit-author sign mine add {N}"],"kit-author sign mine add {B}","kit-author sign mine",b(says="N",shows="N")),
("author/blurbs/blurbs.json",[f"kit-author blurbs ask {W} {{A}} --role {{N}}"],None,"kit-author blurbs",b()),
("author/style/*.json",["kit-author style Valley set capital {A}"],None,"kit-author style Valley",b(says="A")),
("author/names.json",["kit-author names say {A} ZOH-eh"],None,"",b(says="A")),
("author/pace.json",[f"kit-author pace {W} --target 50000 --deadline 2027-05-01 --words 5"],"kit-author pace Two --target 40000 --deadline 2027-05-01 --words 9","kit-author pace",b(says="",shows="")),
("author/sales/sales.json",["kit-author table {A} --date 2026-12-20 --bring 'Quiet Waters=20@15'"],None,"kit-author table",b(says="A")),
("author/more/pages.json",[f"kit-author pages {W} add {{A}} 4 {{N}}"],None,f"kit-author pages {W}",b(shows="AN")),
("author/more/figures.json",[f"kit-author figures {W} add 'Figure 1' --caption {{A}} --credit {{N}}"],f"kit-author figures {W} add 'Figure 2' --caption {{B}}",f"kit-author figures {W}",b(shows="AN",rc=[1])),
("author/more/corrections.json",[f"kit-author corrections {W} add {{A}} --at {{N}}"],None,f"kit-author corrections {W}",b(rc=[1])),
("author/more/places.json",[f"kit-author places {W} consignment {{A}} 4"],None,f"kit-author places {W}",b(says="A",rc=[1])),
("author/more/front.json",[f"kit-author front {W} --title-page {{A}} --spine {{N}}"],"kit-author front Two --title-page {B}",f"kit-author front {W}",b(rc=[1])),
("author/more/waste.json",[f"kit-author waste {W} proof 2 --cost 12 --why {{N}}"],"kit-author waste Two proof 2 --cost 12","kit-author waste",b(says="N",shows="")),
("purchases.json",["kit-cooloff buy {A} --cost 500 --why {N}"],None,"kit-cooloff buys"),
("dates.json",["kit-dates add {A} 1980-12-20"],None,"kit-dates all",{"says":"A"}),
("decision-journal/journal.md",["kit-decision-journal add {A} --chose {N} --option {B} --why {N} --expect quiet --confidence 70 --look-back 6m --write"],None,"kit-decision-journal list",{}),
("decision-journal/closed-off.json",["kit-decision-journal add {A} --chose One --option {B} --option Three --why w --expect quiet --confidence 70 --look-back 6m --write","kit-decision-journal closed D-001 {B} --back {N}"],"kit-decision-journal closed D-001 Three --back 40","kit-decision-journal show D-001",{"says":"BN","shows":"B"}),
("decisions/waiting.json",["kit-wsjf waiting add {A} --low 100 --high 900 --effort 3d"],None,"kit-wsjf waiting",{"says":"A"}),
("errands.json",["kit-errands place add Library --hours always","kit-errands add {A} --at Library --bring {N}"],None,"kit-errands"),
("evenings.json",["kit-meetload evening add 2026-12-03 --note {N}"],"kit-meetload evening add 2026-12-04","",{"says":"N"}),
("waitlist.json",["kit-meetload waitlist add {A} --note {N}"],None,"kit-meetload waitlist"),
("expiry.json",["kit-expiry add {A} --date 2027-03-01 --how {N}"],None,"kit-expiry"),
("money/amounts.json",["kit-expiry add {A} --date 2027-03-01 --cost 18.50"],None,"kit-expiry year",{"says":"A","later":False,"rc":[1]}),
("money/income-lumps.json",["kit-expiry lumps add {A} 2027-04 900"],None,"kit-expiry lumps",{"says":"A","rc":[1]}),
("money/benefits.json",["kit-expiry benefits add {A} --last 2027-02-01 --form {N}"],None,"kit-expiry benefits",{"rc":[1]}),
("feedback/people.json",["kit-feedback add-person {A} --role {N}"],None,"kit-feedback people"),
("feedback/notes.jsonl",["kit-feedback add-person {A}","kit-feedback add {A} {N} --kind praise"],"kit-feedback add {A} 'Another note'","kit-feedback show {A}",{"shows":"AN"}),
("feedback/recognition.jsonl",["kit-feedback add-person {A}","kit-feedback thanked {A} --for {N}"],"kit-feedback thanked {A} --for more","",{}),
("fitness/register.json",["kit-fitness add {A} Latency --target '200 ms' --how {N}"],None,"kit-fitness"),
("handoffs/personal.json",["kit-handoffs add {A} --to Ruth --by 2026-12-09 --personal --note {N}"],None,"kit-handoffs"),
("handoffs/work.json",["kit-handoffs add {A} --to Ruth --by 2026-12-09 --work --note {N}"],None,"kit-handoffs"),
("handoffs/church.json",["kit-handoffs add {A} --to Ruth --by 2026-12-09 --church --note {N}"],None,"kit-handoffs"),
("homelab/lab.json",["kit-homelab add atlas --role {A} --cpu {N}"],"kit-homelab add other --role x","kit-homelab",{}),
("homelab/drivers.json",["kit-homelab drivers latest nvidia 590.1 --source https://example.com/x"],"kit-homelab drivers latest cuda 13","kit-homelab drivers",{"says":"","shows":""}),
("household/house.json",["kit-household sitter plants {A}","kit-household own {A} --room Den --serial {N}"],None,"kit-household inventory",{}),
("lent.json",["kit-lent out {A} --to Sam --note {N}"],None,"kit-lent"),
("meals.json",["kit-meals add {A} --needs '2 cans beans @canned'"],None,"kit-meals known",{"says":"A"}),
("meeting-worth.json",["kit-meetload worth {A} yes --on 2026-11-30 --note {N}"],None,"kit-meetload worth",{}),
("memory/reuse.json",["kit-wins reuse add {A} --in {N} --hours 6"],None,"kit-wins reuse",{}),
("oncall.json",["kit-oncall service {A} --hours 'Mon-Fri 07:00-19:00' --zone America/New_York"],None,"kit-oncall",{"says":"A","rc":[1]}),
("quarter/quarters.json",["kit-quarter part {A} --hours 4","kit-quarter goal {A} {N}"],"kit-quarter part {B}","kit-quarter",{"shows":"AN"}),
("reading/pace.json",["kit-readtime pace add novel 5000 20 --what {A}"],None,"kit-readtime pace",{"says":"A","shows":""}),
("threads/choices.json",["kit-awaiting choices ask {N} --option {A} --option Later --to 'Ana; Ben'"],"kit-awaiting choices said 1 Ana A","kit-awaiting choices",{"shows":"A"}),
("threads/threads.json",["kit-threads new {A} --decides Ruth --record {N}"],None,"kit-threads"),
("threads/declined.json",["kit-threads no {A} --why {N}"],None,"kit-threads no"),
("threads/later.json",["kit-triage later {A} --until 2026-12-09"],None,"",{"says":"A"}),
("touch.json",["kit-touch add {A} --every 14 --note {N}"],None,"kit-touch list"),
("memos/memos.json",["kit-memo said {N}"],"kit-memo said 'I told Ruth I would call her Friday'","kit-memo",{"says":"N","shows":""}),
("times.json",["todo {A}","todo {B}","todo done 1 --took 45m"],"todo done 1 --took 45m","todo times",{"says":"A","shows":""}),
("QUEUE.md",["todo {A}"],None,"todo",{"says":"A"}),
("memory/context/retired-names.json",["kit-glossary retired add {A} {N}"],None,"kit-glossary retired",{}),
("memory/context/legal-holds.json",["kit-retention hold atlas --reason {N}"],"kit-retention hold other --reason x","kit-retention holds",{"says":"N","shows":"N"}),
("library/collections.json",["kit-library add Notes {L}/artifacts --about {N}"],"kit-library define urgent 'soon'","kit-library collections",{"says":"N","shows":"N"}),
("journal/orders.json",["kit-tradeinsights steps from {H}/one.json --write"],"kit-tradeinsights steps from {H}/two.json --write","kit-tradeinsights steps",{"says":"","shows":"","files":{"Claude/Agents/kit/journal/2026-12-10.md":"Made up\n","one.json":'{"results": [{"id": "a1", "state": "cancelled", "created_at": "2026-12-10T15:00:00Z", "updated_at": "2026-12-10T15:00:30Z", "price": "1.20", "quantity": "2", "chain_symbol": "SPXW", "legs": [{"side": "buy", "position_effect": "open", "option_type": "call", "strike_price": "6000", "expiration_date": "2026-12-10", "executions": []}]}]}',
 "two.json":'{"results": [{"id": "b1", "state": "cancelled", "created_at": "2026-12-11T15:10:00Z", "updated_at": "2026-12-11T15:10:30Z", "price": "1.20", "quantity": "2", "chain_symbol": "SPXW", "legs": [{"side": "buy", "position_effect": "open", "option_type": "call", "strike_price": "6010", "expiration_date": "2026-12-11", "executions": []}]}]}'}}),
("journal/reviews.json",["kit-tradeinsights satout add 2026-11-30 --why {N}"],"kit-tradeinsights satout add 2026-11-27","kit-tradeinsights satout",{"says":"N","shows":""}),
("LIBRARY/operations/assumptions.json",["kit-revisit assumptions add {A} --owner DBA --evidence {N} --expires 6m --in 'IA 3.2'"],None,"kit-revisit assumptions",{}),
("LIBRARY/operations/consumers.json",["kit-interface consumer {A} --of Orders --uses 'order.id'"],None,"kit-interface consumers",{"says":"A"}),
("LIBRARY/operations/runbooks.json",["kit-golive runbooks add {A} --system {N}"],None,"kit-golive runbooks",{"rc":[1]}),
("LIBRARY/operations/watches.json",["kit-golive watch {A} --sign {N} --who Ruth --from '2026-12-17 06:00'"],None,"",{"rc":[1]}),
("LIBRARY/operations/windows.json",["kit-golive windows add {A} 'Sat 22:00-04:00' --zone America/New_York"],None,"",{"says":"A"}),
("LIBRARY/operations/retirements.json",["kit-lifecycle retire new {A} --owner DBA --by 2027-03-01"],None,"kit-lifecycle retire",{"says":"A","rc":[1]}),
("LIBRARY/operations/reports.json",["kit-lifecycle reports add {A} --every weekly --readers {N}"],None,"kit-lifecycle reports",{}),
("LIBRARY/operations/standards.json",["kit-lifecycle standards moved {A} 5 --source {N}"],None,"kit-lifecycle standards",{}),
("LIBRARY/operations/board-questions.json",["kit-boardasks add {A} --board {N}"],None,"kit-boardasks",{}),
("LIBRARY/operations/debt-interest.json",["kit-techdebt add {A} --system Atlas --risk high --write","kit-techdebt interest note TD-001 {N} --hours 4"],"kit-techdebt interest note TD-001 more --hours 2","kit-techdebt interest",{"says":"N","shows":""}),
("LIBRARY/operations/estimates.json",["kit-project new delivery atlas --yes","kit-roadmap estimates add atlas --scope {N} --effort 40d"],"kit-roadmap estimates add atlas --scope more --effort 50d","kit-roadmap estimates",{"says":"N","shows":"","tables":["projects"],"rc":[1]}),
("LIBRARY/operations/duties.json",["kit-teammap duties set {A} Patching --owner {N} --backup Ops"],None,"",{}),
("LIBRARY/operations/domains.json",["kit-cmdb domains set example.com --owner {N} --dcs 2 --retires 2027-05-01"],"kit-cmdb domains set two.example.com --owner x --dcs 1","kit-cmdb domains",{"says":"N","shows":"N"}),
("LIBRARY/operations/feedback-asks.json",["kit-quality ask review --set {N}"],"kit-quality heard review {B}","kit-quality asks",{"says":"N","shows":""}),
("LIBRARY/operations/project-aliases.json",["kit-project new delivery atlas --yes","kit-project alias atlas {A}"],None,"kit-project aliases",{"says":"A"}),
("LIBRARY/operations/slipped.json",["kit-project new delivery atlas --yes","kit-project slipped atlas {A} {N}"],None,"kit-project slipped",{}),
("LIBRARY/operations/incidents/incidents.json",["kit-incidents new INC-1 {A} --systems {N}"],"kit-incidents new INC-2 {B}","kit-incidents",{}),
("LIBRARY/vendor-evaluations/*/eval.json",["kit-vendors new atlas --title {A}","kit-vendors vendor atlas {B}"],"kit-vendors vendor atlas Third","kit-vendors show atlas",{"says":"AB"}),
("LIBRARY/vendor-evaluations/claims.json",["kit-vendors claims add {A} {N} --due 2027-02-01"],None,"kit-vendors claims list",{}),
("LIBRARY/vendor-evaluations/exits.json",["kit-vendors exits add {A} --data-out {N}"],None,"kit-vendors exits",{}),
("LIBRARY/decisions/revisit-ledger.json",["kit-revisit wait add {A} --owner DBA --while {N} --until 2027-06-01"],None,"kit-revisit wait",{"rc":[1]}),
("meeting-aims.json",["kit-meetprep aim {A} {N}"],None,"kit-meetprep aim",{}),
("career/goals.json",["kit-wins goal new {A} --needs {H}/needs.txt"],"kit-wins goal new {B} --needs {H}/needs.txt","kit-wins goal {A}",{"files":{"needs.txt":"{N}\nLed a team\n"},"rc":[1],"shows":"A"}),
("feedback/skills.json",["kit-teammap skills has {A} Python --level 3 --role {N}"],"kit-teammap skills has {B} Python --level 2","",{}),
("LIBRARY/operations/shared-services.json",["kit-diaglint env clear {A}"],"kit-diaglint env clear {B}","kit-diaglint env cleared",{"says":"A"}),
("author/series-pages.json",[f"kit-author also {{A}} --order {W} --note {{N}}"],f"kit-author also {{B}} --order {W}","",b(rc=[1])),
("author/stores.json",[f"kit-author listing {W} store Shop --description {{H}}/d.txt --categories {{A}}"],f"kit-author listing {W} store Two --categories {{B}}",f"kit-author listing {W} stores",b(rc=[1],shows="",files=dict(BK,**{"d.txt":"{N}\n"}))),
("QUEUE.md",["todo add {A}"],"todo add {B}","todo",{"line":"<!-- from a later Kit: l’été -->","says":"A","shows":"A"}),
("LIBRARY/operations/clocks.json",["kit-golive clock new {A} {H}/run.txt --start '2027-01-16 22:00' --end '2027-01-17 04:00'"],"kit-golive clock new {B} {H}/run.txt --start '2027-01-16 22:00' --end '2027-01-17 04:00'","kit-golive clock",{"files":{"run.txt":"1. Stop {N} - 15m, rollback 10m\n2. Start it - 20m, rollback 5m\n"},"says":"A","rc":[1]}),
("LIBRARY/operations/examples.json",["kit-trace example add {A} --design {H}/d.md --input {N} --expect {N} --rests 'two sites'"],"kit-trace example add {B} --design {H}/d.md --input x --expect y --rests 'two sites'","",{"files":{"d.md":"# Design\n\nThe service runs at two sites.\n"}}),
("author/readers/concerns.json",[f"kit-author concerns {W} add {{N}} --reader {{A}} --at 'chapter 3'"],f"kit-author concerns {W} add 'The end came fast' --reader Ben",f"kit-author concerns {W}",b(shows="",rc=[1])),
("threads/office.json",["kit-meetprep office add {A} {N}"],None,"kit-meetprep office",{"shows":"N"}),
("quarter/weeks.json",["kit-meetload three set 'Été — “one”; Two' --week this"],"kit-meetload three set 'Three' --week 2026-12-14","",{"says":""}),
("library/asks.json",["kit-library add notes {H}/Docs","kit-library index","kit-library asks add 'living Été “water”' 1"],"kit-library asks add 'second living' 1","kit-library asks",{"files":{"Docs/well.md":"# The well\n\nliving Été water, a second time\n"},"says":"","shows":"","rc":[1]}),
("author/stories.json",["kit-author stories fine {A} {N}"],"kit-author stories fine {B} why","",{"says":"N"}),
]
# The names in the code that no row above writes, each under why. A new record is in neither, so the check below fails until it has a row, or a reason.
WITHOUT = {
    "comes with Kit: an update puts it there, and no command saves it":
        "VERSION.json agents-installed.json attack-to-800-53.json bible-verses.json commands.json config.schema.json contracts.json csf2.json diagram-lint-rules.example.json "
        "filetypes.json follow.json leaves.json manifest.json mitre-attack-enterprise.json models.schema.json nist-800-53r5.json privacy.json readers.json sweeps.json "
        "canary_preread.json canary_rehearse.json canary_textback.json files.json python-floor.json .kit-release.json eval-models.json",
    "another program's: Claude Code, a diagram's own parts, a plugin":
        ".claude.json .lsp.json .mcp.json settings.json claude_desktop_config.json hooks.json installed_plugins.json managed-settings.json marketplace.json plugin.json settings.local.json "
        "mxCell.json mxGeometry.json mxGraphModel.json guard.json",
    "typed by hand: a settings or reference file Kit reads and doesn't save":
        "aliases.json config.json connector-guard.json controls.json desk-retention.json diagram-lint-rules.json drawio-styles.json eol.json forecast-rules.json golive.json holds.json "
        "inventory.json launch-checklist.json limits.json models.json models-policy.json os-aliases.json palette.json ppmx-projects.json print-rates.json retention.json sharing-db.json "
        "sharing-policy.json sharing.json suppliers.json ticket-routing.json vsdx-finish.json who.json",
    "made again: a report, a cache, or a page's numbers that the next run writes whole":
        "agents.json alerts.json asked-today.json audit-status.json backup-offsite.json backup-status.json brief-changes.json claude-permissions.json closure-latest.json cmdb-counts.json "
        "command-speed.json connectors-alerts.json coverage.json degraded-latest.json dependency-radar.json expiry-cache.json first-ten.json gone-page.json heatmap-latest.json hygiene.json "
        "inbox-reading.json kit-docs-result.json kitmail-last-both.json kitmail-last.json log-sizes.json missed-runs.json mistakes.json policy-drift.json power.json quality.json read.json "
        "quality-proposed.json reliability.json restday-pages.json retention-report.json retention-sweep.json rule-use.json said.json selftest-partial.json selftest.json settings-page.json storage.json summary.json "
        "tickets-snapshot.json tickets-today.json timeline-latest.json usage-limit.json -spec.json",
    "a run's log: a line is added and none is saved again":
        "agent-verdicts.jsonl brief-tuning.jsonl brieflint.jsonl bundle-publish.jsonl connector-calls.jsonl connectors-history.jsonl cooloff.jsonl cost.jsonl health-history.jsonl hooks.jsonl "
        "kit-run-audit.jsonl lock-waits.1.jsonl lock-waits.jsonl mcp-watch.jsonl queue-auto.jsonl quiet.jsonl restday-held.jsonl restday-released.jsonl section-cost.jsonl sections.jsonl "
        "sent-texts.jsonl sent.jsonl log.jsonl tech-debt-log.jsonl undone.jsonl why-asked.jsonl prayer.jsonl",
    "Kit's own note: what it has done, shown, or is halfway through, none of it a person's words":
        ".accomplishments-seen.json .amounts-pending.json .arrived.json .derive.json .job.json .kit-installed.json .kit-made.json .receipt.json .schema.json .shown.json MANIFEST.json "
        "amounts-moved.json amounts-unsettled.json code-reviews.json commands-seen.json docs-build.json drafts-written.json entry.json first-run.json formats-doing.json formats.json "
        "imposters.json inbox-seen.json inbox-zero.json kit-builds.json kit-run.json kit-team-sent.json lane-jobs.json ledger-problems.json mcp-watch-state.json meeting-places.json "
        "moves.json owner.json pairs.json permission-changes.json permission-offers.json phone-codes.json ppmx-sent.json published.json queue-auto.json settings-seen.json "
        "setup-wizard.json sprint-history.json state.json sync-history.json toolwatch-held.json toolwatch.json unsent-eod.job.json unsent-eod.receipt.json update-undone.json upgrades.json",
    "kept, and not covered: its words come by way of a model, a calendar, a trade journal, or other records this table doesn't make":
        "ledger.json answers-asked.json brief-tuning.json coverage-history.json given.json meet.json opens.json peer-lessons.json pending.json principles-ledger.json queue-ignore.json quiet-day.json "
        "settings-profiles.json setups.json stand-ins.json switched-off.json team.json trials.json",
}


# ------------------------------------------------------------------ 307: what a design says, found apart from judging it: no order decides
import json  # noqa: E402
import tempfile  # noqa: E402
import types  # noqa: E402

import kit_author_layout as layout  # noqa: E402
import kit_conform  # noqa: E402
import kit_disagree  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1102s-")).resolve()


def put(name, text):
    (TMP / name).write_text(text, encoding="utf-8")
    return TMP / name


def shuffled(x, r):
    """X with every list of evidence in it in another order."""
    if isinstance(x, dict):
        return {k: shuffled(v, r) for k, v in x.items()}
    if isinstance(x, list) and x and all(isinstance(v, dict) and "at" in v for v in x):
        x = list(x)
        r.shuffle(x)
    return x


if hasattr(kit_conform, "evidence"):
    design = kit_conform.evidence(put("design.md", "# Hub GDS v1.0\n\n## Targets\n\nAvailability is 99.9%. The RTO is 8 hours. The RPO is 15 minutes. Retention is 45 days. Connections use TLS 1.2 or later.\n\n"
                                      "## Parts\n\n| Component | Purpose |\n|---|---|\n| Kafka | Events |\n| Vault | Keys |\n\nKafka feeds Redis. Redis is required. RabbitMQ stays. RabbitMQ feeds the batch. Kafka runs.\n"))
    ref = kit_conform.evidence(put("ref.md", "# Reference\n\n## Targets\n\nAvailability is 99.95% or better. The RTO is 4 hours or less. The RTO is 2 hours. Retention is 30 days. Retention must not exceed 45 days.\n\n"
                                   "## Rules\n\nTopics must be encrypted at rest with AES-256. Connections must use TLS 1.2 or later. Every topic must have an owner.\n\n| Component | Purpose |\n|---|---|\n| Schema Registry | Schemas |\n| Kafka | Events |\n"))
    first = kit_conform.judge(design, ref, "the reference")
    want = json.dumps(first, ensure_ascii=False) + kit_conform.render(first, True)
    moved, r = 0, random.Random(307)
    for _ in range(40):
        a, b = shuffled(design, r), shuffled(ref, r)
        moved += a != design and b != ref
        got = kit_conform.judge(a, b, "the reference")
        if json.dumps(got, ensure_ascii=False) + kit_conform.render(got, True) != want:
            check(False, "307: the evidence in another order gives the same answer", kit_conform.render(got, True))
            break
    else:
        check(moved > 30, "307: the evidence in 40 other orders gives the same answer, word for word", moved)
else:
    check(False, "307: a design's evidence can be had without judging it (kit_conform.evidence, judge)")
ways = []
for n, given in enumerate((("30 days", "45 days"), ("45 days", "30 days"))):
    one = kit_conform.check(put(f"d{n}.md", "# Hub GDS v1.0\n\nRetention is 45 days.\n"), put(f"r{n}.md", "# Ref\n\n" + "\n\n".join(f"Retention is {g}." for g in given) + "\n"))
    ways.append([t["status"] for t in one["targets"]])
check(ways[0] == ways[1] and ways[0], "307: a reference that gives two retention figures is judged the same whichever it gives first", ways)


def fact(n):
    return {"subject": "retention", "value": n * 1440.0, "shown": f"{n} days", "where": "", "text": "", "line": 1}


subject = kit_disagree.SUBJECTS[0]
said = set()
for order in ((100, 102, 104), (104, 102, 100), (102, 100, 104), (100, 104, 102), (102, 104, 100), (104, 100, 102)):
    a = [dict(fact(n), subject=subject) for n in order]
    said.add(tuple(row["status"] for row in kit_disagree.compare(a, [dict(fact(100), subject=subject)])))
check(len(said) == 1, "307: three close figures against one are the same answer in any order", said)

# ------------------------------------------------------------------ 308: a page's and a picture's evidence, and one writer
if hasattr(layout, "match"):
    def ref_(i, page, words):
        return {"id": i, "page": page, "words": words}
    pages = ["the river ran on and on", "and on past the mill", "quiet water", "the mill again", "the mill"]
    got = {m["ref"]["id"]: m for m in layout.match(pages, 0, [ref_(1, 3, "quiet water"), ref_(2, 1, "past the mill"), ref_(3, 1, "the mill"), ref_(4, 1, "no such words")])}
    check([got[i]["is"] for i in (1, 2, 3, 4)] == ["same", "moved", "twice", "gone"], "308: a page reference is the same, moved, in two places, or gone", got)
    check([got[i]["page"] for i in (1, 2, 3, 4)] == [None, 2, None, None], "308: only words found once have a page to offer", got)
    check(layout.match(pages, 3, [ref_(1, 9, "past the mill")])[0]["page"] is None, "308: and none for a sheet that comes before page 1")
    check(layout.match(["again and again", "and again"], 0, [ref_(1, 1, "again and again")])[0]["sheets"] in ([1], [1, 2]), "308: words that run into themselves are found from every start")
    m = layout.measure({"w": 1500, "h": 1200, "dpi": None}, "5x4in", 300)
    check((m["dpi"], m["small"], m["shape"]) == (300, False, False), "308: a picture that gives no dpi is measured by its pixels at the printed size", m)
    m = layout.measure({"w": 600, "h": 1200, "dpi": 300}, "5x4in", 300)
    check(m["small"] and m["shape"], "308: one that's too small and the wrong shape is both, whatever its own tag says", m)
    row = {"id": 1, "book": "Quiet Waters", "name": "Figure 1", "caption": "The mill", "file": "", "size": ""}
    was = json.dumps(row)
    edits = layout.from_captions([row], "Quiet Waters", [types.SimpleNamespace(text="Figure 1. The mill at dawn"), types.SimpleNamespace(text="Figure 2. The well"), types.SimpleNamespace(text="Figured it out.")])
    check([e[0] for e in edits] == ["set", "add"] and json.dumps(row) == was, "308: reading the captions says what would change, and changes nothing", edits)
else:
    check(False, "308: page and picture checks return evidence (kit_author_layout.match, measure, from_captions)")
source = (INSTALL / "shared" / "kit_author_layout.py").read_text(encoding="utf-8")
check(len(re.findall(r"desk\.save\(|as_json\(|ledger\.save\(", source)) == 1, "308: one place in the layout checks saves", re.findall(r".*desk\.save\(.*", source))

(TMP / "code").mkdir()
put("code/new_desk.py", 'DATA = KIT / "brand-new-record.json"\n\n\ndef _book(name):\n    return DIR / f"{name}.json"\n\n\nP = _book("made-from-a-word")\n')
found = roundtrip.names_in([TMP / "code"])
check(set(found) == {"brand-new-record.json", "made-from-a-word.json"}, "330: a new record is seen in the code, named whole or made from a word", found)

# ------------------------------------------------------------------ 304: readable at 40, 80 and 120 across
try:
    import kit_width  # noqa: E402
except ImportError:
    kit_width = None
    check(False, "304: a table can be laid out to the width of the screen (kit_width)")
if kit_width:
    head = ("Rank", "Demand", "Value", "Why")
    rows = [(1, "A payments hub for the whole region", 8, "it pays for itself, l\u2019\u00e9t\u00e9 included, and then some"), (2, "Small thing", 13, ""), (3, "internationalization-of-everything", 2.5, "asked for twice")]
    lines = ["| " + " | ".join(head) + " |", "|---|---|---|---|"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    whole = "\n".join(lines)
    for n in (40, 80, 120):
        out = "\n".join(kit_width.fit(["Before"] + lines + ["After"], n))
        check(not kit_width.unreadable(out, n, whole) and out.startswith("Before\n") and out.endswith("\nAfter"), f"304: a table at {n} across: every row fits and no word or figure is gone", out)
    check(kit_width.fit(lines, 200) == lines and kit_width.fit(lines) == lines, "304: a table that fits, and one that isn't going to a terminal, is as it was")
    check(kit_width.unreadable(whole, 80), "304: a row wider than the screen isn't readable")
    check(kit_width.unreadable(whole.replace("itself", "its"), 200, whole) and not kit_width.unreadable(whole.replace("internationalization-of-everything", "internationali..."), 200, whole), "304: a word cut short isn't readable, unless it's marked as cut")
    check(kit_width.unreadable("\x1b[31m\x1b[0m done", 80, "late done") and not kit_width.unreadable("\x1b[31mlate\x1b[0m done", 80, "late done"), "304: what's told by color alone isn't told")
    check(not kit_width.unreadable("A long line of prose " * 20, 40), "304: prose longer than the screen is left for the terminal to fold")
    use = "kit-x: what it does, in a sentence that goes on.\n\n  kit-x add NAME [--on DAY]           one more, kept\n                                      until you say\n  kit-x                               the list\n"
    out = kit_width.usage(use, 40)
    check(not kit_width.unreadable(out, 40, use) and "kept until you say" in " ".join(out.split()) and kit_width.usage(use, 120) == use, "304: a command's help folds to the screen, each form over what it does", out)
    if os.name != "nt":                       # a terminal of a given width is borrowed from the system, and Windows has none to lend
        import widths
        home, kit, _lib = new_kit(library=True)
        put_ = [("todo", "add", "Call the bank about the card"), ("kit-dates", "add", "Zo\u00eb Example", "2027-01-05")]
        for w in put_:
            run(home, *w)
        bins = INSTALL / "shared" / "bin"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
        env.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY="2026-12-01")
        for form in (("kit-brieflint", "rules"), ("kit-airegister", "controls"), ("kit-privacy",), ("kit-undo", "list"), ("kit-lane", "status"), ("kit-models",), ("kit-teammap",), ("kit-commands", "list"), ("kit-pause", "--help")):
            cmd = [sys.executable, bins / form[0], *form[1:]]
            piped = run(home, *form)[1]
            if form == ("kit-privacy",):      # on a narrow screen what each row repeats is said once, as the column's heading
                piped = re.sub(r"\bfiles\b|\b(?:history|backup|texts|models):", "", piped)
            bad = [f"{n}: {x}" for n in widths.WIDTHS for x in kit_width.unreadable(widths.on_screen(cmd, n, env, home), n, piped)]
            check(not bad and piped.strip(), f"304: {' '.join(form)} is readable at 40, 80 and 120 across, with every word it has in a pipe", "\n".join(bad))

# ------------------------------------------------------------------ 330: everything Kit writes, read again
roundtrip.covered(PUBLIC, WITHOUT, [INSTALL / "shared", INSTALL / "shared" / "bin"], "shared/")

done("1.10.2, parts and records")
