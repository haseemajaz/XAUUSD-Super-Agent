# Research checklist revision — start here

This single ZIP contains both editions, the complete desktop source, existing tests, launchers and documentation. No previous ZIP or patch is needed. For desktop setup, follow `START_HERE_v2.5.135.md`; for the separate browser edition, read `../START_HERE.md`. Extract into a fresh folder after stopping the application and backing up runtime data. The research engine retains its v2.5.135 identifier.

## What changed

- The desktop selected-observation checklist now looks for explicitly recognized Alligator and session observations in the selected timeframe of the current verified snapshot. Missing, unrecognized or conflicting candidate observations are unavailable, rather than automatically passing. Identical duplicate labels are allowed. The identified scanner labels and timeframe appear in the checklist; statuses are also written as words.
- A checked item means only that this displayed heuristic matched. Thresholds are labelled explicitly. The checklist is not a trade recommendation, broker confirmation or authorization to execute a trade. Observation names may change in future scanner versions; unrecognized labels cannot establish a match.
- Session-type scanner records can include day profiles, range observations and other unrelated context. They are not automatically treated as a session label in this checklist. Other session-like unknown labels are treated conservatively as unavailable.
- **Later bundle update:** The Setups session filter has since been changed to use recognized same-timeframe context and to hide unavailable or flagged context when enabled. See `START_HERE_SESSION_FILTER.md` for current behavior and the remaining separate confluence-category limitation. Do not use a setup or checklist as proof of session quality or trading safety.
- Previously delivered market-snapshot, account, history and browser-edition improvements remain included. See `START_HERE_MARKET_SNAPSHOT.md` and `../AUDIT_AND_VALIDATION.md`.

## Limits

The desktop app is source-based, not a standalone Windows installer, and requires Python, dependencies and MT5 setup. The independent browser edition uses public indicative reference data; it is not the MT5 scanner. Testing used synthetic browser fixtures, mocked GUI widgets and local Flask endpoint clients. Native Windows/MT5, real broker behavior, complete-system regression and security penetration testing were not performed. Research/shadow only; execution remains disabled. No guarantee of accuracy, availability or profitability.
