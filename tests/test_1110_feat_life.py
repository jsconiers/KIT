#!/usr/bin/env python3
"""Kit 1.10 on books, forms, and the house: a large-print estimate, a short citation that fits two works, permissions before a reprint, a
form's own word count, use by the day at home, a bill that changed its unit, and a room's old names. Made-up records in throwaway Kits.

Run: python3 tests/test_1110_feat_life.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import check, done, new_kit, put, run, tmp  # noqa: E402

TODAY = "2026-12-01"
home, kit = new_kit()


def go(tool, *a):
    r = run(home, tool, *[str(x) for x in a], today=TODAY)
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)}: no traceback", r[2])
    return r


def refused(tool, *a):
    rc, out, err = go(tool, *a)
    return rc == 1 and not out.strip() and err.startswith(tool + ":")


# ---------------------------------------------------------------- 248: large print, estimated
print("large print, estimated")
wide = "| Port | Superintendent | Responsibilities | Administration | Characteristics |\n|---|---|---|---|---|\n| A | B | C | D | E |\n"
chapter = put(tmp / "ch.md", "# The harbor\n\n" + "\n\n".join(["The pilot came down to the water before anyone else and waited there for the light. " * 6] * 20) + "\n\n" + wide + "\n| A | B |\n|---|---|\n| one | two |\n")
rc, out, err = go("kit-author", "large", chapter, "--book-words", "60000")
pages = [int(ln.split(", about ")[1].split()[0].replace(",", "")) for ln in out.splitlines() if "the whole book" in ln]
check(rc == 1 and len(pages) == 4 and pages == sorted(set(pages)), "more pages at each larger size", (rc, out, err))
check("Table 1" in out and "needs another layout" in out and "Table 2" not in out, "the wide table is named, the narrow one isn't", out)
check("An estimate" in out and "Pictures aren't counted" in out, "it says it's an estimate", out)
rc, out, err = go("kit-author", "large", put(tmp / "short.md", "# One\n\nA few words.\n"))
check(rc == 0 and "A short sample" in out and "Table" not in out, "a short sample says so, and no table is no fault", (rc, out, err))
check(refused("kit-author", "large", tmp / "none.md"), "a file that isn't there")

# ---------------------------------------------------------------- 249: a citation that fits two works
print("a citation that fits two works")
REFS = """
# References

Marlowe, P., & Keene, K. L. (2016). *Harbor management: A guide* (15th ed.). Example Press.

Marlowe, P. (2016). *Harbor pilots at work*. Example Press.

Odell, R. (2001). *Tides*. Example Press.

Odell, R. (2004). *Tides and moons*. Example Press.
"""
f = put(tmp / "two.md", "# One\n\nHarbors differ (Marlowe, 2016). See (Odell 45), and (Marlowe & Keene, 2016).\n" + REFS)
was = f.read_bytes()
rc, out, err = go("kit-author", "cited", f, "--short")
check(rc == 1 and "Marlowe, 2016, fits 2 works" in out and "Odell, fits 2 works" in out, "both short forms are caught", (rc, out, err))
check('"Marlowe, 2016"' in out and '"(Odell 45)"' in out and "Keene, 2016" not in out, "where the text uses it, and not the one that names both authors", out)
check('"Tides"' in out and '"Tides and moons"' in out and f.read_bytes() == was, "the words that tell them apart, and the file is untouched", out)
rc, out, err = go("kit-author", "cited", put(tmp / "clear.md", "# One\n\nIn 2001 (Odell, 2001) and later (Odell, 2004).\n\n# References\n\nOdell, R. (2001). *Tides*. Example Press.\n\nOdell, R. (2004). *Moons*. Example Press.\n"), "--short")
check(rc == 0 and "(Odell" not in out, "the same author, told apart by the year every time: nothing to settle", (rc, out, err))

# ---------------------------------------------------------------- 250: permissions before a reprint
print("permissions before a reprint")
rc, out, err = go("kit-author", "rights", "reprint", "--on", "2027-03-01")
check(rc == 0 and "No rights logs yet" in out, "no log yet", (rc, out, err))
import kit_author_reprint as kr  # noqa: E402
import datetime as dt  # noqa: E402
on = dt.date(2027, 3, 1)
g = {"status": "granted", "grant": {"from": "Example House", "expires": "2027-02-28", "territory": "US"}}
check(kr.look(g, on, ["United States"], "")[0] == ["it ends Sun 28-Feb-2027, before the printing"], "ends the day before", kr.look(g, on, ["United States"], ""))
g["grant"]["expires"] = "2027-03-01"
check(kr.look(g, on, ["United States"], "") == ([], []), "good through the day of the printing", kr.look(g, on, ["United States"], ""))
need, ask = kr.look(g, on, kr.places("the USA, Canada"), "")
check(need == ['it covers "US", not Canada'], "a place it doesn't cover", (need, ask))
need, ask = kr.look({"status": "granted", "grant": {"territory": "World excluding Canada"}}, on, ["Canada"], "")
check(not need and any("no end date" in a for a in ask) and any("is Canada in that?" in a for a in ask), "worldwide but for a place is a question, never a yes; no end date is said", (need, ask))
check(kr.look({"status": "public-domain"}, on, ["Canada"], "") == ([], []) and kr.look({"status": "to-check"}, on, [], "")[0], "public domain has nothing to run out, and one not decided does")

# ---------------------------------------------------------------- 262: the form's own word count
print("the form's own word count")
form = put(tmp / "form.md", "# Need\n\none two three four five\n\n## Who\n\nsix seven eight\n\n# Plan\n\nnine ten\n\n| a | b |\n|---|---|\n| c | d |\n\n# References\n\nOdell, R. (2001). Tides.\n")
rc, out, err = go("kit-readtime", "form", form, "--limit", "20", "--leave-out", "headings, references", "--section", "Need=8", "--section", "Plan=20")
check(rc == 0 and "14 words of 20, 6 left" in out, "headings and references left out, the table counted in", (rc, out, err))
check("Need: 8 of 8 (100%), close to its limit" in out and out.index("Need:") < out.index("Plan:"), "a section counts what's under its smaller headings, and the nearest its limit comes first", out)
rc, out, err = go("kit-readtime", "form", form, "--limit", "13", "--leave-out", "headings, references")
check(rc == 1 and "1 " in out and "OVER" in out.upper(), "one word over is over", (rc, out, err))
rc, out, err = go("kit-readtime", "form", form)
check(rc == 0 and "Left out: nothing" in out and "22 words" in out, "with no rule given it leaves nothing out, and says so", (rc, out, err))
check(refused("kit-readtime", "form", form, "--section", "Budget=5") and refused("kit-readtime", "form", form, "--leave-out", "figures"), "a section or a rule it doesn't know is asked about, not guessed")

# ---------------------------------------------------------------- 255: use by the day at home
print("use by the day at home")
rc, out, err = go("kit-household", "use")
check(rc == 0 and "No bill written down yet" in out, "none yet", (rc, out, err))
go("kit-household", "use", "Electric", "900", "kWh", "--from", "2026-06-01", "--to", "2026-06-30")
rc, out, err = go("kit-household", "use", "Electric", "480", "kWh", "--from", "2026-07-01", "--to", "2026-07-30", "--away", "2026-07-02 to 2026-07-20")
check(rc == 0 and "16.0 a day" in out and "somebody home on 13, 36.9 for each" in out and "down 47% by the calendar, up 23% by the days somebody was home" in out, "a long trip isn't a saving", (rc, out, err))
check(refused("kit-household", "use", "Electric", "5", "therms", "--from", "2026-08-01", "--to", "2026-08-30"), "two units in one name are refused")
rc, out, err = go("kit-household", "use", "Electric", "5", "kWh", "--from", "2026-07-15", "--to", "2026-08-15")
check(rc == 1 and "already covers" in err, "nor two bills for the same days", (rc, out, err))

# ---------------------------------------------------------------- 259: a bill that changed its unit
print("a bill that changed its unit")
one = put(tmp / "old.txt", "Invoice 1204\nLabor: 12 hours @ $85.00   $1,020.00\nAir filters, 6 each at $4.50 = $27.00\nGravel 3 bags $6.00\nTravel $40.00\n")
two = put(tmp / "new.csv", "Description,Qty,Unit,Price,Amount\nLabor,3,half-day,400.00,1200.00\nAir filters,1,box,50.00,50.00\nGravel,3,bags,2.50,7.50\nPermit,1,each,90.00,90.00\n")
rc, out, err = go("kit-household", "bills", one, two)
check(rc == 1 and "Labor: it was $85.00 an hour, and now it's $400.00 a half-day" in out and "The bills don't say how many it is" in out, "the unit changed, and the price isn't compared until he says how many", (rc, out, err))
check("Gravel: $2.00 a bag before, $2.50 a bag now, up 25%" in out and "Only on the new bill: Permit" in out and "1 line with a price and no unit" in out, "what kept its unit is compared, and what can't be is said", out)
rc, out, err = go("kit-household", "bills", one, two, "--is", "half-day=4 hours", "--is", "box=12 each")
check("$100.00 against $85.00: up 18%" in out and "$4.17 against $4.50: down 7%" in out, "with the number it's compared", out)
rc, out, err = go("kit-household", "bills", one, one)
check(rc == 0 and "No line changed its unit" in out, "the same bill twice", (rc, out, err))

# ---------------------------------------------------------------- 256: a room's old names
print("a room's old names")
rc, out, err = go("kit-household", "renamed")
check(rc == 0 and "No earlier name" in out, "none yet", (rc, out, err))
go("kit-household", "finish", "Nursery", "walls", "Alabaster")
go("kit-household", "renamed", "Guest room", "--was", "Nursery", "--on", "2023-04")
rc, out, err = go("kit-household", "renamed", "Home office", "--was", "Guest room", "--on", "2025-06")
check(rc == 0 and '"nursery"' in out and '"guest room"' in out, "renamed twice: all its names", (rc, out, err))
rc, out, err = go("kit-household", "finishes", "home office")
check("Alabaster" in out, "the finishes noted under the first name are found by the last", (rc, out, err))
check("Alabaster" not in go("kit-household", "finishes", "hall")[1].replace("Alabaster, eggshell", ""), "and another room's search doesn't find them")
import kit_houserooms as hr  # noqa: E402
got = hr.ways(kit, "home office paint")
check(got[0] == "home office paint" and set(got[1:]) == {"nursery paint", "guest room paint"}, "a search said each way the room was called", got)
check(hr.ways(kit, "nurseryman") == ["nurseryman"], "whole words only", hr.ways(kit, "nurseryman"))
data = kit / "household/house.json"
data.write_text(data.read_text(encoding="utf-8")[:-9], encoding="utf-8")
was = data.read_bytes()
check(refused("kit-household", "renamed", "Den", "--was", "Study") and data.read_bytes() == was, "a damaged record stops it, and is kept")

done("1.10 books, forms, and the house")
