# Chart drawing anchor integrity revision

## Investigation

The chart studio previously stored horizontal positions as array indices. When the server sent a rolling candle window, the same index could refer to another candle. Positions outside the viewport were also clamped to its edge, which could suggest a false anchor. A measurement label used the mapped screen point instead of the stored price, yielding a non-numeric result. These issues were identified in source review and tested with synthetic local data.

## Changes

- New vertical lines, trends, rectangles, Fibonacci drawings and measurements are anchored to the exact unique source timestamp for each chosen candle, and to the matched publication's account identity hash and symbol. They are hidden if the feed differs, an anchor is absent, duplicated or cannot be verified; they can reappear if the same feed and exact timestamps return. Placement outside the price plot or on an ambiguous timestamp is rejected. Two-point placement checks that the first anchor and feed are still available.
- Drawings are clipped to the plot without moving off-screen anchors to the chart edge. Measurement labels calculate price changes from stored prices.
- Older index-only time-based drawings stay in browser storage and appear in Objects as unverified and hidden; they cannot be safely migrated without their original candle timestamps. Recreate them against the intended candles or delete them. Horizontal lines do not depend on a candle index and remain visible at their stored price. They are shared across feeds within a timeframe, so review them when switching feeds.
- The Objects panel shows readable anchor status, source timestamps and accessible delete controls in both themes. Changes persist in the same browser-local workspace. No execution or server calculations were changed. The browser-only edition is included unchanged.

## Validation and limits

Synthetic Chromium tests passed 88 assertions covering placement, legacy retention, rolling windows, missing and duplicate anchors, restored anchors, feed changes, measurements, storage, replay interactions, and light/dark Objects panels at 320 and 1280 pixels. Run `node tests/browser_terminal_drawing_anchors.cjs` from the desktop folder (requires Playwright and Chromium). On Linux, the full desktop Python suite passed 4,162 tests; focused synthetic browser regressions passed 692 replay, 80 candle-export, 104 publication, 102 indicator, and 266 chart-workspace assertions. Browser-edition core and launcher tests passed 11 and 1 tests respectively. Representative synthetic visual states are in `validation_previews/terminal_drawing_anchors/`.

Timestamps are matched as exact strings, not normalized across provider formatting changes. The identity is the matched account hash and symbol, not a guarantee that a broker will never revise candles. Timeframes share drawings across chart panels. Horizontal lines are price-only and are not feed-scoped. Saved drawings are not historical replays and may include later information; replay remains a visual aid, not a hindsight-free backtest. Local tests do not validate live trading, native Windows/MT5, real broker behavior, security comprehensively, profitability or production readiness. Execution remains disabled.
