#!/usr/bin/env python3
"""Kit 1.9.11, the house and the car: a warranty about to end with something wrong (kit-household claims), a day with the car spoken for
(kit-meetload car), and the names of things compared (kit_same). Made-up data in throwaway Kits; no network.

Run: python3 tests/test_1911_home.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import check, done, ev, new_kit, put, run  # noqa: E402
import kit_same as ks  # noqa: E402

TODAY = "2026-12-20"

# ---------------------------------------------------------------- the names of things
print("names of things")
for a, b, want in (("the tripod", "Tripod or stand", "yes"), ("2 folding chairs", "Folding chair", "yes"), ("charger", "Phone and charger", "yes"), ("a pair of hiking boots", "hiking boots", "yes"),
                   ("camera", "Camera bag", "maybe"), ("car charger", "Phone and charger", "maybe"), ("day planner", "Clothes for each day", ""), ("table", "Books for the book table", "maybe"),
                   ("cart", "Car charger", ""), ("glass", "Glasses", ""), ("", "Tent", ""), ("the", "the", "")):
    check(ks.listed(a, b) == want and ks.listed(b, a) == want, f"{a!r} and {b!r}: {want or 'two things'}", (ks.listed(a, b), ks.listed(b, a)))
for a, b, want in (("Dishwasher", "The dishwasher leaks", "yes"), ("Washer", "The dishwasher leaks", ""), ("Acme dishwasher", "Dishwasher leaks", "maybe"), ("Water heater", "Water under the sink", ""),
                   ("Washer and dryer", "Dryer squeals", "yes")):
    check(ks.named(a, b) == want, f"{b!r} on {a!r}: {want or 'something else'}", ks.named(a, b))

# ---------------------------------------------------------------- 44: a warranty about to end
print("a warranty about to end")


def files(kit):
    return {p.relative_to(kit).as_posix(): p.read_bytes() for p in kit.rglob("*") if p.is_file() and not p.relative_to(kit).as_posix().startswith((".install/logs", ".install/undo", ".install/state", ".install/tmp", ".install/cache"))}


def thing(n, what, room="Kitchen", until="", terms="", serial="S1"):
    return {"id": n, "thing": what, "room": room, "value": None, "bought": "", "serial": serial, "maker": "", "photos": [], "receipts": [], "manual": {"file": "", "where": "", "link": "", "until": until, "terms": terms}}


def repair(n, what, on="2027-01-05", where="", done_=""):
    return {"id": n, "what": what, "on": on, "time": "", "who": "", "where": where, "clear": [], "tell": [], "done": done_}


def house(kit, things=(), repairs=(), expiry=None, benefits=None):
    put(kit / "household/house.json", {"sitter": {}, "shutoffs": [], "parts": [], "things": list(things), "repairs": list(repairs)})
    if expiry is not None:
        put(kit / "expiry.json", {"warn_days": 30, "items": expiry})
    if benefits is not None:
        put(kit / "money/benefits.json", {"rows": benefits})


def claims(home, *a):
    return run(home, "kit-household", "claims", *a, today=TODAY)


home, kit = new_kit()
rc, out, err = claims(home)
check(rc == 0 and "No repair is written down" in out and not err and not (kit / "household").exists(), "nothing on record: it says so, and makes nothing", (rc, out, err))
run(home, "kit-household", "own", "Dishwasher", "--room", "Kitchen", today=TODAY)
run(home, "kit-household", "repair", "Dishwasher leaks", "--on", "2027-01-05", today=TODAY)
rc, out, err = claims(home)
check(rc == 0 and "no warranty on record" in out, "a repair, and no warranty anywhere", (rc, out, err))
run(home, "kit-household", "manual", "Dishwasher", "--warranty-until", "2027-01-12", "--warranty", "parts only", today=TODAY)
before = files(kit)
rc, out, err = claims(home)
check(rc == 1 and "Claim first:\n- Dishwasher (Kitchen): warranty to 12-Jan-2027, 23 days left (parts only)" in out and "a visit on 05-Jan-2027" in out and "No serial number" in out and "AFTER" not in out,
      "the ordinary case, through the commands: claim first, with the visit and what a claim asks for", (rc, out, err))
check(files(kit) == before, "and nothing was written")
check(claims(home, "--days", "10")[0] == 0 and "runs longer" in claims(home, "--days", "10")[1], "--days narrows it, and says what it left out")
rc, out, err = claims(home, "--days", "soon")
check(rc == 1 and "--days is a number" in err, "--days that's no number is refused", err)
run(home, "kit-household", "repair", "done", "1", today=TODAY)
check(claims(home)[0] == 0 and "No repair is written down" in claims(home)[1], "a repair that's done asks nothing")

home, kit = new_kit()
house(kit, [thing(1, "Oven", terms="2 years"), thing(2, "Dishwasher", until="2026-12-20"), thing(3, "Fridge", until="2026-12-01"), thing(4, "Acme kettle", until="2027-01-02")],
      [repair(1, "Oven won't light"), repair(2, "Dishwasher leaks", on="2026-12-27"), repair(3, "Fridge hums"), repair(4, "Kettle clicks off"), repair(5, "Gate sticks"), repair(6, "Loose tile", where="under the dishwasher")])
rc, out, err = claims(home)
sure, _, rest = out.partition("Kit can't tell:")
check(rc == 1 and "No end date:\n- Oven (Kitchen): a warranty with no end date (2 years)" in rest and "Oven" not in sure, "a warranty with no date is said to have none, not guessed", out)
check("ends today" in sure and "27-Dec-2026, AFTER THE WARRANTY ENDS" in sure, "one that ends today still counts, and a visit after it is said", out)
check("1 on a warranty that's already over" in out and "Fridge" not in out, "one that's over isn't a claim", out)
check('Is repair 4, "Kettle clicks off" about the Acme kettle' in rest and 'Is repair 6, "Loose tile" about the Dishwasher' in rest and "Loose tile" not in sure, "a near match, or only where it is, is a question", out)
check("No warranty on record for: 5. Gate sticks" in out, "and a repair with no warranty is named", out)

home, kit = new_kit()
house(kit, [thing(1, "Heat pump", "Attic", until="2027-01-10"), thing(2, "Heat pump", "Garage", until="2027-01-20"), thing(3, "Heater", "Hall", until="2027-01-05"), thing(4, "Water heater", "Closet", until="2027-01-06")],
      [repair(1, "Heat pump rattles", where="the garage"), repair(2, "Water heater drips"), repair(3, "Kettle won't boil"), repair(4, "Lamp flickers")],
      expiry=[{"name": "Warranty R-2026-0003: kettle (Corner Shop)", "kind": "warranty", "expires": "2027-01-15"}, {"name": "Passport", "kind": "document", "expires": "2027-01-15"}, {"name": "Lamp warranty", "expires": None}],
      benefits=[{"id": 1, "what": "Kettle warranty", "kind": "warranty", "last": "not a day", "worth": 99.0, "form": "", "used": 0, "done": ""}, {"id": 2, "what": "Lamp", "kind": "credit", "last": "2027-01-01", "done": ""}])
rc, out, err = claims(home)
check("Heat pump (Garage): warranty to 20-Jan-2027" in out and "Attic" not in out, "two of one name are told apart by the room", out)
check("Water heater (Closet)" in out and "Heater (Hall)" not in out, "the fuller name wins", out)
check("- kettle: warranty to 15-Jan-2027" in out and "from kit-expiry." in out and "Passport" not in out and "99" not in out, "a warranty on the expiry list counts, a passport doesn't, and no amount is shown", out)
check("Lamp: a warranty with no end date" in out and "Kettle: a warranty with no end date" in out and "Traceback" not in err, "no date, and a date that can't be read, are both no date", (out, err))
house(kit, [thing(1, "Heat pump", "Attic", until="2027-01-10"), thing(2, "Heat pump", "Garage", until="2027-01-20")], [repair(1, "Heat pump rattles")], expiry=[], benefits=[])
rc, out, err = claims(home)
check("Claim first:" not in out and out.count("Is repair 1") == 2, "with no room said, both are asked about", out)
put(kit / "expiry.json", '{"items": [')
rc, out, err = claims(home)
check(rc == 1 and "expiry.json" in err and "isn't valid JSON" in err and not out, "a list that can't be read stops it: never an empty one", (rc, out, err))

# ---------------------------------------------------------------- 46: the car
print("the car")
PLACES = "## Places\n- Home: 1 Sample Lane\n- Clinic: clinic, 5 Test Rd\n- School: school\n- Rink: ice rink\n- Shop: shop\n\n## Drives\n- Home to Clinic: 30\n- Home to School: 20\n- Clinic to School: 25\n"


def car(events, *a, places=PLACES, name="cal.json"):
    home, kit = new_kit()
    if places is not None:
        put(kit / "memory/context/places.md", places)
    f = put(home / name, events)
    was = files(kit)
    r = run(home, "kit-meetload", "car", "--ics" if name.endswith("ics") else "--json", str(f), *a, today=TODAY)
    check(files(kit) == was and "Traceback" not in r[2], "it only reads", r)
    return r


def at(title, place, a, b, day="2026-12-21", **more):
    return ev(title, day, a, b, location=place, **more)


rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Recital", "School gym", "10:30", "12:00")])
check(rc == 1 and "Both need the car:\n- Mon 21-Dec-2026: Checkup (Clinic, 10:00 to 11:00) and Recital (School, 10:30 to 12:00): they overlap by 30 min." in out, "two at once in two places: certain", (rc, out, err))
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Recital", "School", "11:00", "12:00")])
check(rc == 1 and "Both need the car:" in out and "0 min between them, and the drive from one to the other is 25" in out, "back to back in two places: the drive alone is too long", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Recital", "School", "12:00", "13:00")])
check(rc == 1 and "Might both need it:" in out and "Both need the car:" not in out and "home and back out is 50 (20 more for parking)" in out, "an hour between: one can go straight there, two can't share it", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Recital", "School", "12:10", "13:00")])
check(rc == 0 and "no two of them" in out, "time to come home and go out again, to the minute: no clash", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Skating", "Ice rink", "11:00", "12:00"), at("Errand", "Shop", "18:00", "18:30")])
check(rc == 1 and "Might both need it:" in out and "no drive between them is known" in out and "Errand" not in out, "back to back with no drive on record: might, and hours apart isn't", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Bake sale", "School", "10:00", "11:00", all_day=True), at("Fair", "School", "08:00", "21:30"), at("Standup", "https://meet.example/x", "10:00", "11:00"),
                    at("Plumber", "home", "10:00", "11:00"), at("Lunch", "Somewhere new", "10:00", "11:00"), at("Home viewing", "", "10:00", "11:00"), at("Swim", "School", "10:00", "11:00", my_response="declined"), at("Hold", "School", "10:00", "11:00", show_as="free")])
check(rc == 0 and "1 appointment at a place" in out and "2 at a named place, all day" in out and "2 with no place" in out,
      "all day, twelve hours, online, at home, unnamed, declined and free: none is a clash, and what can't be told is counted", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), ev("Call the school", "2026-12-21", "10:00", "10:30")])
check(rc == 1 and "Both need the car:" not in out and "read out of its title" in out, "a place read from a title is only a might", out)
rc, out, err = car([at("Checkup", "Clinic", "10:00", "11:00"), at("Checkup two", "Clinic", "10:30", "11:30")])
check(rc == 0, "one place at one time: one car takes both", out)
rc, out, err = car([dict(at("Night class", "School", "22:00", "23:00", "2026-12-31"), end="2027-01-01T00:30:00"), at("Early shift", "Clinic", "00:10", "01:00", "2027-01-01")], "--from", "2026-12-31", "--days", "2")
check(rc == 1 and "Fri 01-Jan-2027" in out and "22:00 to 00:30 01-Jan-2027" in out, "across midnight at New Year", out)
rc, out, err = car([at("A", "Clinic", "10:00", "11:00"), at("B", "School", "10:30", "12:00")], "--as-json")
got = json.loads(out)
check(rc == 1 and got["clashes"][0]["certain"] and got["clashes"][0]["day"] == "2026-12-21" and got["need_the_car"] == 2, "--as-json", got)
rc, out, err = car([])
check(rc == 0 and "0 appointments" in out and "no two of them" in out, "an empty week", out)
rc, out, err = car([at("A", "Clinic", "10:00", "11:00")], places=None)
check(rc == 1 and "no places in" in err and not out, "no places written down: it says so", (rc, out, err))
rc, out, err = car([{"error": "not allowed"}])
check(rc == 1 and "answered with an error" in err and not out, "a calendar that fails is never an empty one", (rc, out, err))
rc, out, err = car([{"title": "Broken", "start": "whenever"}, at("A", "Clinic", "10:00", "11:00")])
check(rc == 0 and "couldn't be read in full" in out, "an event that can't be read is said", out)
rc, out, err = car([at("A", "Clinic", "10:00", "11:00"), at("B", "School", "11:00", "12:00")], places=PLACES.replace("- Home: 1 Sample Lane\n", ""))
check("no place called Home" in out, "with no Home, it says those drives can't be counted", out)
ICS = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Checkup\r\nLOCATION:5 Test Rd\\, Suite 2\r\nDTSTART:20261221T100000\r\nDTEND:20261221T110000\r\nEND:VEVENT\r\n"
       "BEGIN:VEVENT\r\nSUMMARY:Recital\r\nLOCATION:School\r\nDTSTART:20261221T103000\r\nDTEND:20261221T113000\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
rc, out, err = car(ICS, name="cal.ics")
check(rc == 1 and "Both need the car:" in out and "Checkup (Clinic" in out, "an .ics file's own places are read", (rc, out, err))
check(car([], "--days", "0")[0] == 1 and car([], "extra")[0] == 1, "a wrong --days or a stray word is refused")

done("1.9.11 the house and the car")
