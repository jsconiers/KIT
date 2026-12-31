"""kit_order: lists that come in the same order whatever the computer, the language, or a label does to them (1.10).

  natural(text)        a sort key that takes the numbers in a label by their value: G9 before G10, v1.9 before v1.10, and capitals and
                       accents by the letter itself, never by the language the computer is set to

A list that promises an order by date sorts by the date as kept (2026-12-30), never by the words it's shown in (30-Dec-2026), and uses
this for what's left when two share a day. A folder's files come in no promised order at all: put sorted() round every listing whose
order shows, or that picks one. Standard library only.
"""
import re


def natural(text):
    return [(0, int(x), "") if x.isdecimal() else (1, 0, x) for x in re.findall(r"\d+|\D+", str(text or ""))]
