# AI system register

An example template for the team's register of AI use cases. `kit-airegister` reads and adds to it, and its
`check` says what's missing or out of date. Copy it, change it to suit the team, and point **AI system register** in
`memory/context/compliance.md` at the copy (default: `compliance/ai-system-register.md` in the library root). Delete
the guidance lines in angle brackets when filling it in. Keep the column names: `kit-airegister` finds the columns by
name, so their order can change.

| Field | Value |
|---|---|
| Updated | <DD-Mmm-YYYY> |
| Kept by | <role> |
| Classification | <internal or confidential> |

## How to fill it in

- **ID:** AI-0001 and up, never reused. `kit-airegister add` takes the next free number.
- **Use case:** what the AI does, in a few words ("ticket triage", "code review assistant").
- **Model:** the provider, the model, and its version, or "in-house" with the model's name.
- **Data:** the data it reads or produces, by kind ("service desk tickets with employee names"), never the data
  itself.
- **Risk tier:** low, medium, high, or prohibited, from the team's AI policy (the EU AI Act's minimal, limited, and
  unacceptable are read as low, medium, and prohibited).
- **NIST AI RMF controls:** the AI RMF subcategories that cover it, by ID ("GOVERN 1.6, MAP 1.1, MEASURE 2.10").
  `kit-airegister suggest ID` lists the ones to consider; `kit-airegister controls` lists them all.
- **Owner:** who owns the use case, by role only.
- **Status:** proposed, approved, live, paused, or retired.
- **Reviewed:** the last review, as DD-Mmm-YYYY: every 6 months for a high tier, every 12 for the rest.
- Never delete a row. Retire it with a status and a note.

## Register

| ID | Use case | Model | Data | Risk tier | NIST AI RMF controls | Owner | Status | Reviewed | Notes |
|---|---|---|---|---|---|---|---|---|---|
| <AI-0001> | <what it does> | <provider, model, version> | <data it touches> | <low, medium, high> | <GOVERN 1.6, MAP 1.1> | <role> | <status> | <DD-Mmm-YYYY> | |
