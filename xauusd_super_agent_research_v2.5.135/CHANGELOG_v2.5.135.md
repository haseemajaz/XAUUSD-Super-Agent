# v2.5.135 — safer, clearer session history and diagnostics

- Build session-history elements with literal text instead of interpolating signal fields into HTML. The earlier history renderer accepted unescaped confidence and R:R strings.
- Validate displayed price, confidence and ratio values; mark missing or malformed values unavailable rather than producing $0.00, $NaN or malformed ratios. Preserve valid zero confidence.
- Research signal cards now mark out-of-range confidence unavailable, consistent with Signal detail; valid zero remains valid.
- Identify neutral/unknown direction as Watch instead of applying Sell styling. Add an explicit direction label and a clearer state callout.
- Limit the visible history and in-memory list to 80 entries, and restore focus to the history heading when the focused oldest entry is removed.
- Show feed/scanner metrics only for a verified feed and validate types/ranges. Missing readiness is not zero; zero-duration scans are still zero. No feed-verification criteria changed.
- Preserve existing history deduplication, snapshot identity checks, detail navigation, research calculations, backend APIs and execution restrictions. Version identity and version-sensitive test expectations are updated.

Tests use synthetic data. Native Windows/MT5, live-broker and desktop notification/audio acceptance remain open; execution remains disabled. See START_HERE_v2.5.135.md.
