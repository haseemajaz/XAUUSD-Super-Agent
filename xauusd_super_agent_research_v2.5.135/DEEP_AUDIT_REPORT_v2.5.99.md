# Active-chart clarity and keyboard selection — v2.5.99

## Outcome
A focused UI-only enhancement on verified v2.5.98. The selected chart now has a visible blue overlay outline and an Active text badge. More tools contains a labelled native Active chart selector with explanatory help, enabling keyboard selection without clicking the plot. Chart regions expose numbered/timeframe names and current state. Existing chart calculations, geometry, drawing/panning, replay timers/slicing, quote status, alert logic, strategy and risk remain unchanged. No installed system was modified; execution remains disabled.

## Investigation and fixes
- Reproduced four-chart selection ambiguity: baseline active pane had only a 1px inset shadow, painted beneath its opaque canvas; all four headings looked equivalent. Baseline captures and computed styles record no overlay, no Active text and no native selector.
- Added a pointer-transparent 2px overlay above the canvas plus text, so the state does not rely on color alone. It does not resize or intercept the plot.
- Added a keyboard-operable native selector in More tools. It lists only the visible layout's charts, preserves native options when unchanged, refreshes labels after timeframe changes and synchronizes with pointer selection and layout changes. Invalid/hidden indexes are rejected without side effects. Selecting a chart routes through the same existing toolbar/summary synchronization.
- Added labelled chart regions and aria-current state. No live-region announcements or focus jumps were introduced. Desktop grid and mobile stacked layouts retain their existing dimensions.
- Visual review caught browser-default gray select styling; the new select now uses shared theme tokens, 44px minimum height and consistent borders/typography. Existing menus retain internal scrolling.

## Verification and scope
- Baseline ZIP SHA-256: 068df7578578ef90b7808af392ee082da2539d165093f2bf0b56c467f51dc183. CRC and 563 baseline payload hashes verified.
- Untouched baseline: 3,494 unit tests. Source, clean stage and exact ZIP extraction: 3,514 each, including 20 new selection regressions. Final logs and delivery_gate.json are authoritative.
- 6,337 retained synthetic cases unchanged: 5,484 replay/matrix, 728 launcher and 125 cleanup.
- Exact extraction browser checks: 192 new selection assertions, 594 retained workspace/feature assertions, 30 Overview and 28 helper assertions. Includes actual native keyboard selection, pointer selection, current-state synchronization, active-only timeframe change, invalid index, layout shrink, replay/offline state, both themes and 320/390/768/1440px widths. Counts describe scenarios/assertions, not unique users or statistical acceptance.
- Syntax/static-asset checks, production-file allowlist, ZIP membership/CRC, 566 payload hashes, post-test source/stage/extraction equality and portable patch reconstruction checked.
- Scope comparisons verify replay core, context/focus helpers, candle-table renderer, summary calculations, layout/timeframe functions byte-identical. The chart class differs only in delegating its existing click selection handler; down/move/up, plotting and indicator methods remain unchanged. Requirements and non-UI runtime files unchanged. Only build identity, terminal HTML, shared UI CSS and tests/docs differ.
- Synthetic screenshots inspected one at a time, with observations in visual_review.md. Required helper previews use script-free HTML with native-resolution mobile canvases, not scaled desktop charts.

## Development findings and limitations
The initial untouched-baseline test run failed because Flask was absent from this sandbox after environment restoration. Declared Flask/flask-cors dependencies were installed locally and baseline rerun; no requirements edits or skipped assertions. Initial failure log is retained separately, not used as acceptance evidence.

This is a bounded chart-ownership refinement, not a full visual redesign of Overview/Radar/Analytics, all-device certification or manual screen-reader acceptance. The native selector is in More tools; it does not automatically scroll the mobile page to a selected pane. Multi-chart replay retains the existing global flag/active-chart slicing behavior; synchronized replay ownership is not added. Fixtures intentionally repeat synthetic chart data across timeframes and do not validate authentic broker aggregation. Browser-local alert/session limitations remain. Native Windows/MT5 and authentic broker acceptance remain OPEN. No strategy-performance or profitability claims.

## Safe handoff
Release: xauusd_super_agent_research_v2.5.99.zip (566 payloads plus manifest). Companion evidence includes raw checks, before/after captures, exact source patch and portable reconstruction script. SHA256SUMS_v2.5.99.txt covers release, evidence and report.

Stop the old process, back up runtime state, verify checksums and extract into a fresh directory. Do not overwrite a running installation or copy synthetic fixtures into runtime state. Complete native shadow-mode validation before relying on the installed UI. Automatic order execution was not added or enabled.
