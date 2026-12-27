# Do the tests notice? The record for 1.9.8

`.github/scripts/mutate.py` copies Kit, puts one small mistake into a module (an `==` for `!=`, an `or` for `and`, a 2 for a 3, a
`True` for a `False`), runs the tests that name that module against the copy, and puts the line back. A mistake no test fails on is
listed as missed. Each missed one is then either a real gap, which gets a check in `tests/test_notice_198.py` with the mistake named
beside it, or harmless, which is listed here with the reason.

    python3 .github/scripts/mutate.py shared/kit_call.py shared/kit_same.py --per-file 12 --seed 1

The runs below were made on 26-Dec-2026 against the fifteen modules 1.9.8 added. They are a sample (ten or twelve places a module),
not every place a mistake could go.

| Run | What it ran against | Mistakes | Noticed |
|---|---|---|---|
| 1 | The eight shared parts (`kit_amounts`, `kit_same`, `kit_projectback`, `kit_still`, `kit_permreading`, `kit_reuse`, `kit_ahead`, `kit_call`), twelve places each | 96 | 59 |
| 2 | The same eight, after a test of 1.9.6's was mended and `tests/test_notice_198.py` was begun | 96 | 84 |
| 3 | The seven modules behind the new commands (`kit_depends`, `kit_disagree`, `kit_covered`, `kit_traderule`, `kit_partsign`, `kit_boardasks`, `kit_roles`), ten places each | 70 | 49 |
| 4 | All fifteen again, on the finished code | 166 | 150 |

So the tests noticed 108 of 166 at first, and 150 of 166 at the end. Of the 16 the last run still missed, 6 got a check
afterwards, each run against its mistake to see it fail, and 10 are left as harmless.

## Left as harmless

A mistake is left when a test for it would only hold the code to the way it happens to be written. A line and what became of it are
as the last run printed them.

- `shared/kit_call.py` line 63, 1 became 2: the last part of a path is the same whether the path is split once from the right or
  twice.
- `shared/kit_covered.py` line 120, False became True: whether a letter outside ASCII is written as itself or as an escape in the
  JSON. It reads back the same.
- `shared/kit_depends.py` line 350, 7 became 8: this was the 7 in `% 7`. Divided by 8, a number from 1 to 7 leaves itself; divided
  by 7, the 7 leaves 0 and the `or 7` beside it puts the 7 back. Every weekday gets the same start either way.
- `shared/kit_disagree.py` line 62, 1 became 2: the fallback for a unit of time the table doesn't have. Every unit the pattern can
  match is in the table, so it's never used.
- `shared/kit_permreading.py` line 189, 0 became 1: the exit code when the registry names no reading forms. Kit's own registry
  names them, so no install gets there.
- `shared/kit_roles.py` line 119, 2 became 3: weeks rounded to two places or three; a count of whole weeks reads the same.
- `shared/kit_roles.py` line 179, 3 became 4: how many meeting titles the "not placed" line names, three or four.
- `shared/kit_same.py` line 160, or became and: with one of the two notes empty, the comparison that follows finds nothing shared
  and says no as well. The answer is the same either way.
- `shared/kit_still.py` line 137, 40 became 41: the most projects the full list names, forty or forty-one. The line above them
  gives the count.
- `shared/kit_still.py` line 178, 1 became 2: how far the JSON is indented.

A cap on how many lines are shown is harmless only where nothing is said about the rest. Five of the caps have a line under them
that says "and N more": a mistake in two of them left the last line out without a word, and in three gave N one short. Each of the
five has a check now.

## What the runs found besides

- A test of 1.9.6's failed on its own from the morning of 26-Dec-2026 (a file's date taken from the real clock against a made-up
  day), so the module it covers looked untested. It uses a fixed date now.
- `kit-rehearse asked --top 12` listed every question kept, because twelve was also how the code said "no limit was asked for".
  It keeps what was asked apart from the default now.
- Under Python 3.8, a mistake in `tests/halfway.py` itself: one write through `pathlib` was counted as two steps, because 3.8's
  `pathlib` opens a file through `os.open` and both say so. The same thing made the tracer behind `kit-briefprep reuse`, which
  learns what a command reads, fail on 3.8.
