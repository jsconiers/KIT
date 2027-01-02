# Money, trading, and credit

Part of Kit's handbook, kept apart from KIT.md so it's read only when it's needed. Everything in KIT.md holds here too.

**Trading insights (`journal/insights-*.md`).** `kit-tradeinsights` reads the trade journals and shows where
{{OWNER}}'s 0DTE trading makes and loses money and which of his rules he breaks most. Personal; never [work].
Report what it says; don't advise trades. `kit-tradeinsights setups` gives results by setup (breakout, fade, reclaim:
`SETUPS`), and with `--like "short gamma, trend"` only on days with those conditions. A trade's setup comes from the
journal's Setup column, `kit-tradeinsights tag DATE HH:MM SETUP`, or a trade note from his phone that names one; a
day's conditions from the journal's Conditions line or `kit-tradeinsights conditions DATE "WORDS"`. Never guess one.
- Cancelled and replaced orders beside the fill they came before: `kit-tradeinsights steps from FILE` (1.10.2). What came first, never why.
- Which hours cost him: `kit-tradeinsights hours`. Report it; never advise a trade.
