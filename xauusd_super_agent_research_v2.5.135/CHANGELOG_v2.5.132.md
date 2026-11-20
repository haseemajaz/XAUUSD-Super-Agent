# v2.5.132 — Signal detail and checklist clarity

- Signal detail labels missing, malformed or nonpositive prices and R:R as Not available, and does not show NaN or a fabricated zero. Missing, malformed or out-of-range confidence is unavailable; a genuine zero remains 0%. The unavailable confidence progress bar is hidden.
- Chart level badges are cleared when the selected setup disappears or the feed becomes unavailable, and missing selected levels show a dash rather than $0.00.
- Checklist items that depend on missing score, ratio or session information are labelled unavailable with a distinct accessible question mark. Valid-data thresholds and low-quality-session warnings remain as before. Checklist statuses remain research heuristics, not approval.
- Active-observation cards use the same missing-value treatment and allocate extra space for unavailable levels in both themes.
- Adds a synthetic-data browser regression suite. Research backend modules and execution restrictions are unchanged apart from build identity. Native Windows/MT5 and live-broker acceptance remain unverified.
