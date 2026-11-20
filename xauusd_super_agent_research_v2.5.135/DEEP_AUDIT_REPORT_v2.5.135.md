# Technical review — v2.5.135

This release builds on the complete merged v2.5.134 package; no files from that package were removed. The investigation concentrated on session-history rendering, its relationship to the current verified snapshot, and feed/scanner diagnostic presentation. It is not an audit of every module.

## Findings and changes
- Previously, a synthetic malformed history record could display missing prices as $0.00 or $NaN, and unvalidated score or ratio strings could be interpreted as HTML. History now builds field content as text and validates values. Unavailable is distinct from genuine 0% confidence. Unknown direction is Watch, not Sell.
- The underlying in-memory history was bounded to 80 but displayed history could keep growing. Both are now bounded; keyboard focus returns to the history heading if the focused card is evicted. Existing signal identity checks and snapshot-gated actions remain in place.
- Missing or invalid feed metrics no longer display as manufactured zeroes; metrics are hidden while the feed is not verified. A measured duration of zero is preserved. If an upstream server replaces missing data with zero, the UI cannot detect that substitution.
- Research list confidence now rejects values outside 0–100, consistent with signal detail.
- History cards wrap long or malformed text in light and dark modes and adapt to narrow layouts. These changes do not alter backend analysis or enable execution.

## Validation and limits
The final source passed 4,102 Python tests and 214 new focused browser assertions. The source validation folder records those results and earlier retained-feature browser checks. See the separate final audit for tests on the actual extracted ZIP, if provided. Browser fixtures are synthetic, not evidence of real broker performance, profitability or trade approval. No native Windows/MT5, authentic broker replay, or OS notification/audio acceptance has been performed. No software was installed on the user's machine. Research/shadow only; execution remains disabled.
