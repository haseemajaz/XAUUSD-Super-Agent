# v2.5.131 — Research signal card accuracy

- Missing, malformed or nonpositive entry/stop/target prices and missing, malformed or nonpositive R:R display as Not available rather than zero or NaN. A valid 0% confidence remains 0%; an invalid score is labelled unavailable. Existing valid numeric price formatting remains two decimals.
- Signal card selection uses the same full identity as the detail selection, plus direction. A card with the same name and timeframe but a different timestamp, signal or price is no longer incorrectly highlighted.
- Unchanged signal lists are not rebuilt during polling, preserving keyboard focus. When the list changes, focus is restored where possible for a matching card. Filtered-empty, verified-empty and unavailable states remain distinct.
- Numeric fields are checked and escaped before being inserted into the card markup. The original grouping, filters and 30-card cap are retained. If the optional presentation helper fails, basic cards remain usable and do not display fabricated zero levels.
- Research calculations, risk rules and execution restrictions were not intentionally changed. Backend code is unchanged except build identity; version-dependent tests and one intentionally changed presentation contract were updated.

The new browser tests use synthetic data. Native Windows/MT5, live-broker and desktop notification/audio acceptance remain open.
