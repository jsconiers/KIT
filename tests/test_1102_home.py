#!/usr/bin/env python3
"""Kit 1.10.2, the house, the car and the lab: which can matches the wall, a damaged parcel's papers in order, bins by shelf and month, a repair
photographed again, an outage over the calendar, a shared car in the wrong place, and the lab's night shift. Made-up records in throwaway Kits;
no calendar, model, or network, and no real job is started.

Run: python3 tests/test_1102_home.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, check, done, ev, new_kit, put, run, tmp  # noqa: E402


def go(home, tool, *a, **env):
    r = run(home, tool, *[str(x) for x in a], **env)
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)[:120]}: no traceback", r[2])
    return r


def house(home, *a, **env):
    return go(home, "kit-household", *a, **env)


print("141: paint, room by room")
home, kit = new_kit()
rc, out, err = house(home, "paint")
check(rc == 0 and out.startswith("No paint or finish written down"), "nothing written down: one line", (rc, out, err))
house(home, "finish", "Hall", "walls", "Alabaster", "--code", "SW 7008", "--sheen", "eggshell", "--batch", "B12", "--on", "2024-05")
house(home, "finish", "Den", "trim", "Snow, satin")
out = house(home, "paint", "den")[1]
check("No can is written down" in out and "Hall" not in out, "no can yet, and one room", out)
house(home, "can", "Alabaster", "--code", "SW7008", "--finish", "eggshell", "--batch", "b12", "--left", "a third", "--where", "garage")
house(home, "can", "Alabaster", "--code", "SW 7008", "--finish", "eggshell", "--batch", "B40")
house(home, "can", "Alabaster satin", "--code", "SW 7008", "--batch", "B12")
house(home, "can", "Alabaster", "--code", "SW 9999", "--finish", "eggshell")
house(home, "can", "Alabaster")
house(home, "can", "Barn red", "--code", "SW 1")
out = house(home, "paint", "hall")[1]
line = {n: next((ln for ln in out.splitlines() if f"can {n}," in ln), "") for n in range(1, 7)}
check("Matches" in line[1] and "the same batch" in line[1] and "a third left" in line[1] and "garage" in line[1], "the can that matches", out)
check("Matches" in line[2] and "ANOTHER BATCH" in line[2], "the same paint of another batch says so", out)
check("No: can 3" in line[3] and "satin" in line[3], "the same code in another finish is not a match", out)
check("No: can 4" in line[4] and "another code" in line[4], "the same name under another code is not a match", out)
check("May match" in line[5] and "read the can's label" in line[5], "a name alone only may match", out)
check(not line[6], "a paint nothing ties to the wall isn't listed", out)
rc, out, err = house(home, "touchup", "1", "by the switch", "--can", "3", "--on", "2026-11-20")
check(rc == 0 and "touched up 20-Nov-2026" in out and "it will show" in out, "a touch-up from the wrong can is said", (rc, out, err))
check("Touched up 20-Nov-2026: by the switch, from can 3" in house(home, "paint", "hall")[1], "and it's kept with the wall")
check(house(home, "touchup", "1", "x", "--on", "2026-12-20")[0] == 1, "a touch-up can't be in the future")
house(home, "can", "1", "gone")
house(home, "can", "New can")
check("7. " not in house(home, "paint")[1] and {c["id"] for c in json.loads((kit / "household/house.json").read_text(encoding="utf-8"))["cans"]} == {2, 3, 4, 5, 6, 7}, "a can's number isn't given to another")
check("Alabaster (SW 7008)" in house(home, "finishes")[1], "finishes reads as it did")

print("142: a damaged parcel, in order")
home, kit = new_kit()
check(house(home, "damaged")[1].startswith("No damaged parcel"), "none: one line")
a, b = put(tmp / "a.jpg", "one"), put(tmp / "b.jpg", "two")
house(home, "damaged", "A lamp", "--from", "The Shop")
house(home, "damaged", "A mirror")
check(house(home, "damaged", "1", "--print")[0] == 1, "nothing on it: no sheet")
house(home, "damaged", "1", "letter", "Claim refused")
house(home, "damaged", "1", "photo", "The box, crushed", "--on", "2026-11-20", "--file", a)
rc, out, err = house(home, "damaged", "1", "notice", "Left at the door", "--on", "2026-11-19")
check(rc == 0 and out.index("Left at the door") < out.index("crushed") < out.index("NO DAY GIVEN"), "by their days, whatever order they were added in, and the undated last", (rc, out, err))
rc, out, err = house(home, "damaged", "2", "photo", "Glass", "--on", "2026-11-21", "--file", a)
check(rc == 0 and "is on parcel 1, A lamp, too" in out, "one photo on two parcels is said", (rc, out, err))
check(house(home, "damaged", "1", "photo", "again", "--on", "2026-11-22", "--file", a)[0] == 1, "the same file twice on one parcel is refused")
check(house(home, "damaged", "1", "photo", "no file", "--on", "2026-11-22")[0] == 1 and house(home, "damaged", "1", "letter", "x", "--on", "2026-12-09")[0] == 1, "a photo with no file, and a day to come, are refused")
rc, out, err = house(home, "damaged", "1", "--print")
page = (kit / "household/parcel-1.html").read_text(encoding="utf-8")
check(rc == 0 and page.index("19-Nov-2026") < page.index("20-Nov-2026") < page.index("No day given") and "Mirror" not in page and "Glass" not in page, "one sheet, this parcel only", page[-900:])
check((kit / "household/.gitignore").read_text(encoding="utf-8").strip() == "*", "kept out of Kit's history")

print("143: bins by shelf and month")
home, kit = new_kit()
check(house(home, "bins")[1].startswith("No bin on the map"), "none: one line")
house(home, "bin", "Winter coats", "--shelf", "garage, top", "--months", "nov-feb", "--has", "coats; boots")
house(home, "bin", "Fans", "--shelf", "attic", "--months", "jun-nov")
house(home, "bin", "Cables", "--shelf", "attic")
out = house(home, "bins", today="2026-12-01")[1]
check("Wanted in December: Winter coats (garage, top)." in out and "And in January: Winter coats" in out and "Can go back up: Fans (attic)." in out, "a span over the new year, next month, and what's done", out)
check("never listed as wanted: Cables" in out and out.index("attic") < out.index("garage, top"), "one with no month is said, and shelves are in order", out)
out = house(home, "bins", "--month", "jul")[1]
check("Wanted in July: Fans" in out and "Winter" not in out, "July, and the winter bin isn't in it", out)
check("garage, top: 1. Winter coats" in house(home, "bins", "--find", "BOOTS")[1] and "in no bin" in house(home, "bins", "--find", "skis")[1], "where the boots are, and a thing in none")
check("it was on attic" in house(home, "bin", "cables", "--shelf", "office")[1] and len(json.loads((kit / "household/house.json").read_text(encoding="utf-8"))["bins"]) == 3, "a bin that moved is the same bin")
check(house(home, "bin", "X", "--shelf", "s", "--months", "winter")[0] == 1, "a season isn't a month")
check(house(home, "bins", "--print")[0] == 0 and "Winter coats" in (kit / "household/bins.html").read_text(encoding="utf-8"), "a map to print")

print("294: the same photo, later")
home, kit = new_kit()
house(home, "repair", "Leak under the sink", "--on", "2026-11-20")
check("no photo kept" in house(home, "repair", "1", "photos")[1], "none: one line")
P = ("repair", "1", "photo")
out = house(home, *P, "Pipe joint", "--angle", "from the door", "--on", "2026-11-20", "--file", a)[1]
check("ONE PHOTO, nothing to set beside it" in out, "one photo isn't a pair", out)
rc, out, err = house(home, *P, "Pipe joint", "--angle", "from the door", "--on", "2026-11-28", "--file", a)
check(rc == 1 and "the same file as photo 1" in err, "the old photo under a later day is refused", (rc, out, err))
c = put(tmp / "c.png", "three")
out = house(home, *P, "pipe joint", "--angle", "from above", "--on", "2026-11-28", "--file", b)[1]
check("another angle (from above)" in out and ", then " not in out, "another angle is named and not paired", out)
out = house(home, *P, "pipe  joint", "--angle", "From the door", "--on", "2026-11-27", "--file", c)[1]
check("photo 1, 20-Nov-2026, then photo 3, 27-Nov-2026" in out and "isn't marked done" in out, "the pair, by day", out)
check(not any(w in out.lower() for w in ("fixed", "better", "worse", "improved")), "nothing is said of what it shows", out)
check(house(home, *P, "x", "--angle", "y", "--file", c)[0] == 1, "no day, no photo")
house(home, "repair", "1", "photos", "--print")
check("27-Nov-2026" in (kit / "household/repair-1-photos.html").read_text(encoding="utf-8"), "side by side on a page")
check("Leak under the sink" in house(home, "repair")[1] and house(home, "repair", "done", "1")[0] == 0, "repair goes on as it did")

print("145: an outage over the calendar")
home, kit = new_kit()
check(house(home, "outages")[1].startswith("No outage is coming"), "none: one line, and the calendar isn't asked")
put(kit / "memory/context/places.md", "## Places\n- Home: 5 Oak Ln\n- Office: 100 Main St\n- Clinic: Clinic Road\n\n## Drives\n- Home to Office: 30\n- Home to Clinic: 15\n- Office to Clinic: 20\n")
D = "2026-12-03"
cal = put(tmp / "cal.json", [ev("Piano lesson", D, "10:00", "11:00"), ev("Plumber", D, "10:30", "11:30", location="5 Oak Ln"), ev("Review", D, "11:00", "12:00", location="100 Main St"), ev("Team call", D, "13:00", "14:00", location="Zoom"),
                             ev("Haircut", D, "14:00", "14:30"), ev("Supper", D, "18:00", "19:00"), ev("Visit", D, "09:30", "10:00", location="Somewhere Else Rd"), dict(ev("Birthday", D, "00:00", "23:59"), all_day=True)])
house(home, "outage", "water", "--on", D, "--from", "09:00", "--to", "15:00", "--note", "the city's notice")
house(home, "outage", "needs", "haircut", "water")
house(home, "outage", "needs", "piano", "power")
rc, out, err = house(home, "outages", "--json", cal)
check(rc == 0 and "Needs the water, by your own mark: Haircut, Thu 14:00" in out, "what was marked needs it", (rc, out, err))
check("May need the water: Plumber" in out and "(it's at home)" in out and "May need the water: Visit" in out and "Kit doesn't know its place" in out, "the rest only may", out)
check("Supper" not in out and "Review" not in out and "Team call" not in out and "2 others then: at another place, or online" in out, "outside the hours, elsewhere, or online: not listed, and counted", out)
check("1 other you marked as needing something else" in out and "All day, so not set against the hours: Birthday" in out, "what's marked for something else, and a whole day, are said", out)
check("cancel" not in out.lower() and "is off" not in out.lower() and "for you to settle" in out, "none is ever said to be off", out)
house(home, "outage", "internet", "--on", D)
out = house(home, "outages", "--json", cal)[1]
check("hours not all given, so whole days are counted" in out and "May need the internet: Team call" in out and "(it's online)" in out, "no hours given: the whole day, and said", out)
check(house(home, "outage", "power", "--on", D, "--from", "22:00", "--to", "04:00")[0] == 1 and house(home, "outage", "power", "--on", D, "--from", "22:00", "--to", "04:00", "--until", "2026-12-04")[0] == 0, "past midnight needs its last day")
check(house(home, "outages", "--json", cal, today="2026-12-10")[1].startswith("No outage is coming"), "one that's over isn't listed")

print("296: the car, in the right place")
car = [ev("Review", D, "11:00", "12:00", location="100 Main St"), ev("Checkup", D, "12:30", "13:30", location="Clinic Road"), ev("Tea", D, "15:00", "16:00")]
js = put(tmp / "car.json", car)
C = ("kit-meetload", "car", "--json", js)
DR = ("--drives", "review=Ann", "--drives", "checkup=Bo")
rc, out, err = go(home, *C, *DR, "--at", "Bo=Home")
check(rc == 1 and "THE CAR IS IN THE WRONG PLACE" in out and "bringing the car there is 30 min and the drive on is 15, with 30 min between" in out, "the car ends where the next driver isn't", (rc, out, err))
rc, out, err = go(home, *C, *DR, "--at", "Bo=office")
check(rc == 0 and "It works: Bo is there too" in out, "the next driver is there", (rc, out, err))
rc, out, err = go(home, *C, *DR)
check(rc == 0 and "Can't tell: where Bo is then isn't given" in out and "WRONG" not in out, "where they are isn't given: asked for, not guessed", (rc, out, err))
out = go(home, *C, "--drives", "review=Ann")[1]
check("who drives to Checkup isn't given" in out, "who drives isn't given", out)
check("no day has one driver" in go(home, *C, "--drives", "review=Ann", "--drives", "checkup=ann")[1], "one driver all day: nothing to show")
check("1 with no place" in out, "an appointment with no place is counted", out)
check(go(home, *C, "--drives", "review=Ann", "--drives", "review=Bo")[0] == 1, "two drivers for one appointment is refused")
late = put(tmp / "late.json", [car[0], ev("Checkup", D, "12:50", "13:30", location="Clinic Road")])
out = go(home, "kit-meetload", "car", "--json", late, *DR, "--at", "Bo=Home")[1]
check("only if Ann brings it to Home by 12:35" in out, "it works only if it's brought back, and by when", out)
check("Might both need it" in go(home, *C)[1], "car without --drives answers as it did")

print("140: the lab's night shift")
home, kit = new_kit()
L = ("kit-homelab", "night")
NIGHT = {"KIT_NOW": "2026-12-01T23:00", "KIT_POWER": "ac"}
check(go(home, *L)[1].startswith("Nothing is queued"), "nothing queued: one line")
rec = put(tmp / "talk.m4a", "sound")
go(home, *L, "add", "scans", "Books", "--minutes", "300", KIT_NOW="2026-12-01T12:00")
go(home, *L, "add", "transcribe", rec, "--minutes", "200", KIT_NOW="2026-12-01T12:00")
rc, out, err = go(home, *L, "add", "scans", "--minutes", "60", KIT_NOW="2026-12-01T12:00")
check(rc == 0 and "22:00  1. read the files in Books" in out and "03:00  3. read the new files" in out and "Waits for another night: 2. transcribe talk.m4a" in out, "what would run, and what wouldn't fit", (rc, out, err))
check("Nothing starts: the night shift is off" in out, "off unless it's turned on", out)
rc, out, err = go(home, *L, "run", **NIGHT)
check(rc == 1 and "the night shift is off, so nothing was started" in err, "run does nothing while it's off", (rc, out, err))
rc, out, err = go(home, *L, "run", LAB_NIGHT="on", KIT_POWER="ac", KIT_NOW="2026-12-01T12:00")
check(rc == 1 and "isn't the quiet hours" in err, "nor by day", (rc, out, err))
rc, out, err = go(home, *L, "run", LAB_NIGHT="on", KIT_POWER="battery", KIT_NOW="2026-12-01T23:00")
check(rc == 1 and "on battery" in err, "nor on battery", (rc, out, err))
check(go(home, *L, "add", "shell", "rm -rf x", "--minutes", "5")[0] == 1 and go(home, *L, "add", "scans", "--full", "--minutes", "5")[0] != 0, "only the two kinds of job, and no options of your own")
check(go(home, *L, "add", "transcribe", put(tmp / "notes.txt", "x"), "--minutes", "5")[0] == 1, "a text isn't a recording")
check(go(home, *L, "add", "transcribe", put(kit / "care/call.m4a", "x"), "--minutes", "5")[0] == 1, "a recording in a closed folder is refused when it's queued")
check(go(home, *L, "add", "scans", "--minutes", "900")[0] == 1, "one longer than the night is refused")

os.environ.update(KIT_DIR=str(kit), LAB_NIGHT="on", **NIGHT)
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
for m in [m for m in sys.modules if m.startswith("kit_")]:
    del sys.modules[m]
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("kit_homelab_cmd", str(BIN / "kit-homelab"))
hl = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_homelab_cmd", loader))
loader.exec_module(hl)
import kit_labnight  # noqa: E402
asked = []


def fake(cmd, **kw):
    asked.append((cmd, kw["timeout"]))
    return subprocess.CompletedProcess(cmd, 1 if "kit-lane" in cmd[1] else 0, "", "no speech model answers\n")


kit_labnight.subprocess = type("S", (), {"run": staticmethod(fake), "DEVNULL": subprocess.DEVNULL, "TimeoutExpired": subprocess.TimeoutExpired})
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = kit_labnight.cmd_night(hl, ["run"])
out = buf.getvalue()
check(rc == 1 and [pathlib.Path(c[1]).name for c, _t in asked] == ["kit-library", "kit-lane", "kit-library"] and asked[0][0][2:] == ["index", "Books", "--max-minutes", "420"], "each job by Kit's own command, and no longer than the night", (rc, asked))
check("Done: 1." in out and "Didn't finish: 2." in out and "no speech model answers. It stays in the queue" in out, "what was done, and what wasn't", out)
left = json.loads((kit / "homelab/lab.json").read_text(encoding="utf-8"))["night"]
check([x["id"] for x in left] == [2] and left[0]["failed"] and not left[0]["running"], "the done are off the queue, and the other is kept with why", left)
asked.clear()
os.environ["KIT_NOW"] = "2026-12-02T04:00"
with contextlib.redirect_stdout(io.StringIO()) as buf:
    kit_labnight.cmd_night(hl, ["run"])
check(not asked and "120 min left" in buf.getvalue(), "one that can't finish by morning isn't started", (asked, buf.getvalue()))
now = dt.datetime(2026, 12, 1, 3, 0)
check(kit_labnight.window(now, "22:00-06:00") == (dt.datetime(2026, 11, 30, 22), dt.datetime(2026, 12, 1, 6)) and kit_labnight.window(now, "01:00-02:00")[0] == dt.datetime(2026, 12, 2, 1), "the night that began yesterday, and hours already past")
done("1.10.2 home")
