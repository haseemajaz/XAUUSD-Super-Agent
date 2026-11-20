# v2.5.109 — clearer Radar watchlist filters and mobile cards

## Observed and fixed
Radar lab's working native selects lacked persistent visible labels. Selected M5/A values obscured their purpose. This pass adds Timeframe, Direction and Grade labels, a literal-text applied-filter summary, responsive two-column mobile/four-control desktop grouping, 44px targets and visible keyboard focus. Defaults become All/Both/All under their labels, keeping the same empty option values and filter predicates. Native select arrows already existed and are retained.

Reset filters is disabled when there is nothing to clear. Reset preserves a deterministic keyboard destination: if the focused Reset becomes disabled, focus returns to Timeframe. The summary changes only when its text changes and is independent of data availability. If the presentation helper fails to load, the original native filtering and reset handlers still work and the unused summary stays hidden.

Empty states now distinguish unavailable verified publication, a valid published cycle with no candidates, and available candidates excluded by filters. Only the last offers Clear filters; activating it restores the full watchlist and focuses Timeframe without a network request. A no-setup result is not an error or a promise of a later opportunity.

Visual inspection of the first 320px render found truncated default select text, a squeezed workflow chip and an overflowing Invalidation label. The final render uses compact contextual defaults, a full-row mobile workflow label, a stable score position, and untracked sentence-case level labels. Market/Trigger/Invalidation/Target values and candidate markup are unchanged.

## Verification
Verified input v108 ZIP SHA256: 1a52c509b09a94bcc88dc7aeba7552c2b62c2c08d9241c19dec09f961fc1dc94. All 593 payload hashes and archive CRC passed. The environment initially lacked declared Flask dependencies; the failed baseline run and dependency restoration log are retained. After restoring those declared packages without editing requirements, untouched v108 passed 3693 tests.

v109 adds 28 unit contracts, for 3721 total. The new synthetic browser harness passes 258 assertions across light/dark themes and widths 320/390/650/651/768/900/1100/1440. It checks targets, labels, containment, summary, 36 filter combinations per theme, unchanged candidate values, native Enter/Space/Tab/focus, reset focus restoration, refresh retention, repeated-summary deduplication, no extra requests on filtering/reset, distinct empty/unavailable/mixed-cycle/recovery states and missing-helper fallback. Source, stage and exact extracted-ZIP results and retained regression counts are recorded in delivery_gate.json in the companion evidence.

Individual final renders are reviewed, including the corrected narrow layout, filtered/empty/unavailable states and desktop grouping. An independent static capture and sampled text/focus/control-boundary contrasts accompany the evidence. This is Chromium/Linux/synthetic testing, not full WCAG, screen-reader, cross-browser or real-device certification. Counts are assertions/scenarios, not unique real-world workflows.

## Scope and limits
Only Radar presentation and explanatory empty-state copy changed, plus build version and tests. Scope verification normalizes exactly the empty-state replacement and dynamic default-option label before comparing Radar inline scripts byte-for-byte. Existing filtering predicates, candidate card renderer/values, coherent-publication validation and refresh/clear logic are otherwise unchanged. Shared workspace assets, Analytics v108 cards, Overview v107 tabs, Chart studio v106 palette, backend/API, strategy/risk, persistence, dependencies and runtime ownership are byte-identical.

No installed system was modified. Execution remains disabled. All fixture values and LIVE/HEALTHY labels are synthetic, not evidence of connectivity or performance. Windows/MT5 and authentic broker acceptance remain OPEN.

## Handoff
Verify checksums, back up runtime state, stop the prior process and extract into a fresh directory. Do not overwrite live state. Complete native shadow-mode acceptance before operational use. This release is downloadable and tested in the sandbox, not installed in the running system.
