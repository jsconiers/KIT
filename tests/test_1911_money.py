#!/usr/bin/env python3
"""Kit 1.9.11: what fees took, trades opened during meetings, amounts kept anywhere else, and the wrong model for the job. Made-up
data in throwaway Kits; the only model is a fake server on this computer.

Run: python3 tests/test_1911_money.py
"""
import atexit
import json
import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401

os.environ["TZ"] = "America/New_York"                     # the calendar's own clock; one case below uses another
if hasattr(time, "tzset"):
    time.tzset()


def files(kit):
    """Every file in a Kit with its bytes, but for Kit's own logs and caches: what a command that changes nothing leaves the same."""
    return {str(p.relative_to(kit)): p.read_bytes() for p in kit.rglob("*") if p.is_file() and ".install/logs" not in str(p) and ".install/undo" not in str(p)}


def journal(rows, numbers=(), head="| Open | Close | Contract | P&L |", extra=""):
    n = head.count("|") - 1
    out = "# Journal\n\n"
    if numbers:
        out += "## Numbers\n\n| Metric | Value | Source |\n|---|---|---|\n" + "".join(f"| {k} | {v} | tool |\n" for k, v in numbers) + "\n"
    return out + "## Trades\n\n" + head + "\n" + "|---" * n + "|\n" + "".join("| " + " | ".join(r) + " |\n" for r in rows) + extra


# ---------------------------------------------------------------- 40: what fees took
print("what fees took")
home, kit = new_kit()
rc, out, err = run(home, "kit-tradeinsights", "fees")
check(rc == 1 and "no journal folder" in err, "fees: with no journals, it says so", (rc, out, err))
(kit / "journal").mkdir()
rc, out, err = run(home, "kit-tradeinsights", "fees")
check(rc == 0 and "No trades in the journals" in out, "fees: an empty journal folder", (rc, out, err))
two = [("09:40", "09:50", "SPXW 6000C", "+$100.00"), ("10:00", "10:10", "SPXW 6000P", "-$40.00")]
put(kit / "journal/2026-11-10.md", journal(two, [("Fee-inclusive P&L", "**+$54.80**"), ("Round trips", "2")]))
put(kit / "journal/2026-12-01.md", journal(two, [("Fees and commissions", "$6.00"), ("Gross P&L", "+$60.00"), ("Fee-inclusive P&L", "+$54.00")],
                                           extra="\n## Trail guard\n\n| Metric | Value |\n|---|---|\n| Fees | $999.00 |\n"))
put(kit / "journal/2026-12-02.md", journal([r + ("$1.10",) for r in two], head="| Open | Close | Contract | P&L | Fees |"))
before = files(kit)
rc, out, err = run(home, "kit-tradeinsights", "fees", "--json", today="2026-12-10")
d = json.loads(out)
check(rc == 0 and d["months"]["2026-11"]["fees"] == 5.2 and d["months"]["2026-12"]["fees"] == 8.2 and d["total"]["trips"] == 6 and d["total"]["gross"] == 180.0
      and d["total"]["fees_a_trip"] == 2.23 and d["how"] == {"given": 1, "column": 1, "less": 1}, "fees: by month and by round trip, from a fee total, a Fees column, or gross less net; the guard's aren't yours", out + err)
rc, out, err = run(home, "kit-tradeinsights", "fees", today="2026-12-10")
check(rc == 0 and "$13.40 on 6 round trips over 3 days, $2.23 a round trip" in out and "Fees took 7.4% of the gross" in out and "Nov-2026" in out and "11-Sep-2026 to 10-Dec-2026" in out, "fees: in words, with its dates", out + err)
check(files(kit) == before, "fees: nothing is written")
put(kit / "journal/2026-12-03.md", journal(two))
put(kit / "journal/2026-12-04.md", journal(two, [("Fees", "~$5.00 (estimated)"), ("Fee-inclusive P&L", "+$55.00")]))
put(kit / "journal/2026-12-07.md", journal(two, [("Round trips", "5"), ("Fee-inclusive P&L", "+$10.00")]))
put(kit / "journal/2026-12-08.md", journal(two, [("Fee-inclusive P&L", "+$75.00")]))
put(kit / "journal/2026-12-09.md", journal(two, [("Fees", "not available"), ("Fee-inclusive P&L", "not available")]))
rc, out, err = run(home, "kit-tradeinsights", "fees", "--json", today="2026-12-10")
why = {r["date"][-2:]: r["why"] for r in json.loads(out)["left_out"]}
check(json.loads(out)["total"] == d["total"] and set(why) == {"03", "04", "07", "08", "09"} and "gives no fees" in why["03"] and "estimate" in why["04"] and "2 of the 5" in why["07"] and "don't go together" in why["08"]
      and "gives no fees" in why["09"], "fees: a day with no fees, an estimate, a short table, or figures that disagree is left out with why, and never estimated", out)
rc, out, err = run(home, "kit-tradeinsights", "fees", today="2026-12-10")
check("Left out, 5 days" in out and "Kit doesn't estimate them" in out and "03-Dec-2026: it gives no fees" in out, "fees: and says so", out)
home, kit = new_kit()
put(kit / "journal/2026-12-01.md", journal([("09:40", "09:50", "SPXW 6000C", "-$50.00")], [("Fees", "$2.00")]))
put(kit / "journal/2026-12-02.md", journal([("09:40", "09:50", "SPXW 6000C", "+$20.00")], [("Fee-inclusive P&L", "+$20.00")]))
put(kit / "journal/2026-12-03.md", journal([("09:40", "09:50", "SPXW 6000C", "+$20.00")], [("Fees", "$3.00")], head="| Open | Close | Contract | Net P&L |"))
rc, out, err = run(home, "kit-tradeinsights", "fees", "--json", today="2026-12-10")
check(json.loads(out)["total"]["gross"] == -7.0 and json.loads(out)["total"]["share_of_gross"] is None, "fees: a table after fees has them put back to give the gross, and a loss has no share", out + err)
rc, out, err = run(home, "kit-tradeinsights", "fees", today="2026-12-10")
check("wasn't a gain" in out and "come out at zero" in out and "02-Dec-2026" in out, "fees: a net that's the same as the gross is said", out)
rc, out, err = run(home, "kit-tradeinsights", "fees", "--from", "2026-12-09", "--to", "2026-12-01", today="2026-12-10")
check(rc == 1 and "is after" in err, "fees: dates the wrong way round", (rc, out, err))

# ---------------------------------------------------------------- 41: trades opened during meetings
print("trades during meetings")
home, kit = new_kit()
(kit / "journal").mkdir()
rc, out, err = run(home, "kit-tradeinsights", "meetings")
check(rc == 0 and "No trades in the journals" in out, "meetings: no trades", (rc, out, err))
D = "2026-12-01"


def m(title, a, b, day=D, **more):
    return dict({"title": title, "start": f"{day}T{a}:00", "end": f"{day}T{b}:00", "attendees": 4}, **more)


rows = [("10:00", "10:20", "SPXW 6000C", "-$80.00"), ("10:30", "10:40", "SPXW 6000C", "+$30.00"), ("11:15", "11:20", "SPXW 6000P", "+$10.00"), ("12:05", "12:10", "SPXW 6000P", "+$20.00"),
        ("13:05", "13:10", "SPXW 6000P", "+$5.00"), ("14:10", "14:20", "SPXW 6000P", "+$5.00"), ("15:10", "15:20", "SPXW 6000P", "+$5.00"), ("", "15:40", "SPXW 6000P", "+$1.00")]
put(kit / f"journal/{D}.md", journal(rows))
CAL = [m("Secret planning", "10:00", "10:30", my_response="accepted"), m("Copy of it", "10:00", "10:30", my_response="declined"), m("Maybe", "11:00", "11:30", my_response="tentative"),
       m("No", "12:00", "12:30", my_response="declined"), m("Asked", "13:00", "13:30", my_response="notResponded"), m("Mine", "14:00", "14:30", i_organize=True, my_response="organizer"),
       m("Focus", "15:00", "15:30", attendees=0), {"title": "Conference", "start": D, "end": D, "all_day": True, "my_response": "accepted"}]
f = put(home / "cal.json", CAL)
before = files(kit)
rc, out, err = run(home, "kit-tradeinsights", "meetings", "--calendar", str(f), "--json", today="2026-12-10")
d = json.loads(out)
check(rc == 0 and [r["open"] for r in d["rows"]] == ["10:00", "14:10"] and d["judged"] == 7 and d["no_open_time"] == 1 and d["in_a_meeting"]["pnl"] == -75.0,
      "meetings: only one you accepted or called counts; its first minute is in it and its last isn't", out + err)
check(d["not_counted"] == {"tentative": 1, "no answer": 1, "declined": 1, "own block": 1, "all-day": 1}, "meetings: the rest are said and not counted", d["not_counted"])
rc, out, err = run(home, "kit-tradeinsights", "meetings", "--calendar", str(f), today="2026-12-10")
check(rc == 0 and "2 of the 7 trades that can be judged" in out and "in the 10:00 to 10:30 meeting" in out and "01-Dec-2026" in out and "declined" in out and "tentative" in out and "all-day" in out and "Too few to go by" in out
      and "1 trade with no open time" in out, "meetings: in words", out + err)
check("Secret" not in out + err and "Conference" not in out and files(kit) == before, "meetings: no title is shown, and nothing is written", out)
f2 = put(home / "utc.json", [m("x", "15:00", "15:30", my_response="accepted", start=f"{D}T15:00:00Z", end=f"{D}T15:30:00Z")])
for zone in ("America/New_York", "America/Los_Angeles"):
    rc, out, err = run(home, "kit-tradeinsights", "meetings", "--calendar", str(f2), "--json", today="2026-12-10", TZ=zone)
    check([r["open"] for r in json.loads(out)["rows"]] == ["10:00"] and json.loads(out)["rows"][0]["from"] == "10:00", f"meetings: the calendar's clock is turned to New York's ({zone})", out + err)
rc, out, err = run(home, "kit-tradeinsights", "meetings", "--calendar", str(put(home / "bad.json", '{"error": "no"}')), today="2026-12-10")
check(rc == 1 and "isn't a list of events" in err, "meetings: a calendar that can't be read is never a free day", (rc, out, err))
empty_path = str(home / "nobin")
rc, out, err = run(home, "kit-tradeinsights", "meetings", "--json", today="2026-12-10", PATH=empty_path)
check(rc == 0 and json.loads(out)["calendar_failed"] and json.loads(out)["no_calendar"] == 7 and json.loads(out)["judged"] == 0, "meetings: no calendar and no saved copy, so none can be judged", (rc, out, err))
put(kit / f".install/cache/calendar-{D}.json", {"saved": f"{D}T06:45", "covers_from": D, "covers_to": D, "events": CAL})
put(kit / "journal/2026-12-08.md", journal([("10:05", "10:10", "SPXW 6000C", "+$1.00")]))       # a week on: only a guess from 01-Dec's calendar
rc, out, err = run(home, "kit-tradeinsights", "meetings", today="2026-12-10", PATH=empty_path)
check(rc == 0 and "The calendar wasn't read" in out and "2 of the 7 trades" in out and "1 trade on 1 day with no calendar" in out, "meetings: Kit's saved copy stands in for the day it covers, and never for another week's", out + err)
home, kit = new_kit()
put(kit / f"journal/{D}.md", journal([("10:00", "SPXW 6000C", "+$1.00")], head="| Close | Contract | P&L |"))
rc, out, err = run(home, "kit-tradeinsights", "meetings", "--calendar", str(f), today="2026-12-10")
check(rc == 0 and "None of the 1 trade" in out and "opens from FILE" in out, "meetings: with no open times, it says what's missing", out + err)

# ---------------------------------------------------------------- 42: amounts kept anywhere else
print("amounts kept anywhere else")
home, kit = new_kit()
rc, out, err = run(home, "kit-privacy", "amounts")
check(rc == 0 and "No amount found outside money/" in out and "Nothing was changed" in out, "amounts: none", (rc, out, err))
put(kit / "money/amounts.json", {"expiry.json": {"items": {"Gym": {"cost": 7771}}}})
put(kit / "expiry.json", {"warn_days": 30, "items": [{"name": "Gym", "expires": "2027-03-01", "cost": 7772}, {"name": "Domain", "expires": "2027-04-01", "note": "was $7773.50 last year"}]})
put(kit / "expiry.json.prev", {"items": [{"name": "Gym", "cost": "7774"}]})
put(kit / "lent.json", {"owed": [{"id": 1, "what": "Store", "amount": 7775, "got": 7776}], "returns": []})
put(kit / "trips.json", {"trips": [{"name": "Lake", "total": 7777, "paid_on": 20261201, "paid": True, "cost_center": 7778}], "rent": {"Ana Ruiz": 7779, "Bo Chen": 7780}})
for day in ("2026-12-01", "2026-12-02"):
    put(kit / f"journal/{day}.md", "# J\n\n| Close | P&L |\n|---|---|\n| 10:00 | +$7781.00 |\n| 10:05 | -$7782.00 |\n\nMade $7783 in all.\n")
put(kit / "library/list.csv", "Item,Price,Paid year\nLamp,7784,2026\nDesk,\"$7,785\",2026\n")
put(kit / "library/log.jsonl", '{"fee": 7786}\nnot json\n')
put(kit / "library/scan.pdf", "%PDF $7787")
put(kit / "meals.json", '{"cost": 77')
put(kit / "library/offer $7788.md", "Pay $7789 by June.")
put(kit / "desks/x.md", "For example $7790.")
before = files(kit)
rc, out, err = run(home, "kit-privacy", "amounts", "--json")
d = json.loads(out)
got = {(r["file"], r["field"]): (r["count"], r["sure"], r["open"]) for r in d["rows"]}
want = {("expiry.json", "items.cost"): (1, True, True), ("expiry.json", "items.note"): (1, True, True), ("expiry.json.prev", "items.cost"): (1, True, True), ("lent.json", "owed.amount"): (1, True, True),
        ("lent.json", "owed.got"): (1, True, True), ("trips.json", "trips.total"): (1, False, True), ("trips.json", "rent"): (2, True, True), ("journal/YYYY-MM-DD.md", "P&L"): (4, True, False),
        ("journal/YYYY-MM-DD.md", "in its text"): (2, True, False), ("library/list.csv", "Price"): (2, True, True), ("library/log.jsonl", "fee"): (1, True, True), ("library/offer #.md", "in its text"): (1, True, True)}
check(rc == 0 and got == want, "amounts: each file, field and count; money/ and Kit's own manuals left out, a date or a center isn't one, a name that's only maybe is apart", (json.dumps(d, indent=0), err))
rc, out, err = run(home, "kit-privacy", "amounts")
check(rc == 0 and "77" not in out + err and "Ana" not in out and "Gym" not in out and "Lake" not in out, "amounts: never an amount, or a row's name", out + err)
check("meals.json: it isn't whole JSON" in out and "library/log.jsonl: 1 line in it" in out and "1 .pdf" in out and "Maybe:" in out and "(in 2 files)" in out and "`kit-expiry move` and `kit-lent move`" in out,
      "amounts: a file that can't be read, or isn't text, is named and never taken for one with none", out)
check(files(kit) == before, "amounts: nothing is changed")

# ---------------------------------------------------------------- 45: the wrong model for the job
print("the wrong model for the job")
SCRIPT, PORTFILE, LOG = tmp / "script.json", tmp / "port", tmp / "requests.jsonl"
answer = {"choices": [{"message": {"role": "assistant", "content": "Cleaned."}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}
SCRIPT.write_text(json.dumps({"openai": [answer] * 30}))
server = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(SCRIPT), str(PORTFILE), str(LOG)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(server.terminate)
for _ in range(200):
    if PORTFILE.exists() and PORTFILE.read_text().strip():
        break
    time.sleep(0.05)
PORT = PORTFILE.read_text().strip()
asked = lambda: [json.loads(x)["body"]["model"] for x in LOG.read_text().splitlines() if x.strip()] if LOG.exists() else []  # noqa: E731


def prov(path, **more):
    return dict({"kind": "openai-compatible", "phase": 2, "base_url": f"http://127.0.0.1:{PORT}/{path}", "credential_required": False, "max_data_class": "confidential"}, **more)


def models(**other):
    return {"default_profile": "big", "enabled_phase": 2, "org_profile": {"non_claude_max_data_class": "confidential"},
            "providers": {"homebox": prov("v1", audience="personal"), "cloud": prov("v1/", **other), "gateway": prov("work/v1", audience="work", max_data_class="internal")},
            "profiles": {"local": {"provider": "homebox", "model": "small-home"}, "big": {"provider": "cloud", "model": "big-cloud"}, "org": {"provider": "gateway", "model": "org-model"}},
            "lanes": {"personal": "local", "work": "org", "compare": "big"}}


def trial(job, *marks, model="small-home"):
    return [{"model": model, "job": job, "mark": k, "note": "dropped a line" if k == "poor" else "", "on": f"2026-11-{i + 10}"} for i, k in enumerate(marks)]


def lab(kit, *rows):
    put(kit / "homelab/lab.json", {"machines": [], "trials": [r for x in rows for r in x]})


home, kit = new_kit()
rc, out, err = run(home, "kit-lane", "jobs")
check(rc == 0 and "no personal lane" in out, "jobs: with no home model, it says so", (rc, out, err))
put(kit / "models.json", models())
rc, out, err = run(home, "kit-lane", "jobs")
check(rc == 0 and "No trials of the home model (small-home)" in out, "jobs: no trials", (rc, out, err))
lab(kit, trial("clean", "poor", "poor", "poor", "ok"), trial("summarize", "good", "good", "poor"), trial("outline", "poor", "poor"), trial("letters", "poor"), trial("extract", "poor", "poor", "poor", model="other-home"), [{"job": "clean"}])
STATE = kit / ".install/state/lane-jobs.json"
before = files(kit)
rc, out, err = run(home, "kit-lane", "jobs")
check(rc == 0 and "clean: 4 trials (1 ok, 3 poor), last 13-Nov-2026" in out and "kit-lane jobs move clean --to big" in out and out.count("jobs move") == 1 and "Too few" in out and "It stays where it is" in out
      and "other-home at extract" in out and "letters (1)" in out and "1 trial in homelab/lab.json couldn't be read" in out, "jobs: the trials, and one proposal, for the job done poorly", out + err)
rc, out, err = run(home, "kit-lane", "jobs", "move", "clean")
check(rc == 0 and "It would move to big" in out and "Nothing was changed" in out and "--to big --yes" in out and files(kit) == before, "jobs: without --yes nothing changes", (rc, out, err))
notes = put(home / "notes.txt", "um, call the printer")
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(notes))
check(rc == 0 and asked()[-1] == "small-home", "jobs: and the job still runs at home", (out, err))
for more in ({"KIT_SCHEDULED": "1"}, {"XPC_SERVICE_NAME": "com.example.kit.morning"}):
    for a in (("move", "clean", "--to", "big", "--yes"), ("back", "clean", "--yes")):
        rc, out, err = run(home, "kit-lane", "jobs", *a, **more)
        check(rc == 1 and "scheduled run" in err and not STATE.exists(), f"jobs: a scheduled run is refused ({a[0]}, {list(more)[0]})", (rc, out, err))
rc, out, err = run(home, "kit-lane", "jobs", "move", "clean", "--yes")
check(rc == 1 and "say where" in err and not STATE.exists(), "jobs: a yes has to name the model it's for", (rc, out, err))
for job in ("summarize", "outline", "extract", "transcribe", "letters"):
    rc, out, err = run(home, "kit-lane", "jobs", "move", job, "--to", "big", "--yes")
    check(rc == 1 and not STATE.exists(), f"jobs: {job} isn't moved: the trials of this model don't say so, or it's no job of the lane", (rc, out, err))
for to in ("org", "local", "nowhere"):
    rc, out, err = run(home, "kit-lane", "jobs", "move", "clean", "--to", to, "--yes")
    check(rc == 1 and "isn't offered there" in err and not STATE.exists(), f"jobs: never to the work lane, the home model itself, or a profile that isn't there ({to})", (rc, out, err))

CASES = (("a provider for work only", models(audience="work"), {}), ("one that takes public content only", models(max_data_class="public"), {}), ("one with no class given", models(max_data_class=None), {}),
         ("the organization's cap", dict(models(), org_profile={}), {}), ("the work lane's own address", models(base_url=f"http://127.0.0.1:{PORT}/work/v1/"), {}), ("a website", models(kind="manual"), {}))
for name, cfg, _x in CASES:
    if cfg["providers"]["cloud"].get("max_data_class") is None:
        del cfg["providers"]["cloud"]["max_data_class"]
    put(kit / "models.json", cfg)
    rc, out, err = run(home, "kit-lane", "jobs")
    rc2, out2, err2 = run(home, "kit-lane", "jobs", "move", "clean", "--to", "big", "--yes")
    check(rc == 0 and "jobs move" not in out and "offered nowhere else: " in out and rc2 == 1 and not STATE.exists(), f"jobs: private content is never offered to a lane that may not have it: {name}", (out, err, out2, err2))

put(kit / "models.json", models())
rc, out, err = run(home, "kit-lane", "jobs", "move", "clean", "--to", "big", "--yes", today="2026-12-01")
check(rc == 0 and "Moved. To put it back: kit-lane jobs back clean --yes" in out and json.loads(STATE.read_text())["jobs"]["clean"]["to"] == "big", "jobs: moved on your yes, with how to undo it", (rc, out, err))
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(notes))
check(rc == 0 and asked()[-1] == "big-cloud", "jobs: the file you name goes there next time", (out, err))
rc, out, err = run(home, "kit-lane", "sent", today=__import__("datetime").date.today().isoformat())      # the log goes by the real day
check("small-home" in out and "big-cloud" not in out, "jobs: and isn't counted as having gone to the home model", out + err)
rc, out, err = run(home, "kit-lane", "run", "summarize", "--input", str(notes))
check(asked()[-1] == "small-home", "jobs: no other job moves with it", (out, err))
rc, out, err = run(home, "kit-lane", "run", "clean", "--text", "um, hello")
rc2, out2, err2 = run(home, "kit-lane", "run", "clean", "--input", "-", inp="um, hello")
check(asked()[-2:] == ["small-home", "small-home"], "jobs: typed or piped text stays at home", (err, err2))
church = put(kit / "church/notes.txt", "um, the roof")
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(church))
check(rc == 0 and asked()[-1] == "small-home" and "stays on the home model" in err, "jobs: a file in a closed folder stays at home, and says so", (out, err))
n = len(asked())
care = put(kit / "care/list.txt", "um, a visit")
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(care))
check(rc == 2 and len(asked()) == n, "jobs: and a confidential one goes to no model at all", (rc, err))
work = put(home / "plan.txt", "[work] um, the review moved")
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(work))
check(asked()[-1] == "org-model", "jobs: work content still goes to the work lane, never where you moved a personal job", (out, err))
n = len(asked())
rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(work), "--audience", "personal")
check(rc == 2 and len(asked()) == n, "jobs: and marked personal, it's refused", (rc, err))
for name, cfg in (("may not take it any more", models(max_data_class="internal")), ("is another model now", models())):
    if "another" in name:
        cfg["profiles"]["big"]["model"] = "newer-cloud"
    put(kit / "models.json", cfg)
    n = len(asked())
    rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(notes))
    check(rc == 2 and len(asked()) == n and "jobs back clean --yes" in err, f"jobs: a lane that {name} is refused when the job runs, and nothing is sent", (rc, out, err))
    check("It's refused there now" in run(home, "kit-lane", "jobs")[1], f"jobs: and the list says so ({name})")
put(kit / "models.json", models())
good = STATE.read_text()
for broken in (good[:-20], '{"jobs": ["clean"]}'):
    STATE.write_text(broken)
    n = len(asked())
    rc, out, err = run(home, "kit-lane", "run", "clean", "--input", str(notes))
    rc2, out2, err2 = run(home, "kit-lane", "jobs", "back", "clean", "--yes")
    check(rc == 2 and len(asked()) == n and rc2 == 1 and STATE.read_text() == broken, "jobs: a damaged record isn't an empty one: the job is refused and the file is left as it is", (rc, err, rc2, err2))
STATE.write_text(good)
rc, out, err = run(home, "kit-lane", "jobs", "back", "clean")
check(rc == 0 and "Nothing was changed" in out and STATE.read_text() == good, "jobs: back shows first", (rc, out, err))
rc, out, err = run(home, "kit-lane", "jobs", "back", "clean", "--yes")
rc2, out2, err2 = run(home, "kit-lane", "run", "clean", "--input", str(notes))
check(rc == 0 and "back on the home model" in out and asked()[-1] == "small-home", "jobs: and puts it back on your yes", (out, err, err2))
server.terminate()

done("1.9.11 money")
