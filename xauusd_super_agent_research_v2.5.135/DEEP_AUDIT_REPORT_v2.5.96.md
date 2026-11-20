# Visual chart refinement — v2.5.96

## Outcome

A bounded presentation release on verified v2.5.95. Lower studies now have readable current values and reference scales, MACD rendering includes its signal line in the displayed range, indicator keyboard focus survives changes, and selected layout/drawing controls are explicit. No installed scanner or terminal was modified. Browser fixtures and screenshots are synthetic, not broker data.

## Investigated and corrected

- **Indicator focus loss:** changing a checkbox replaced the list and dropped keyboard focus. The matching replacement control is now focused in its original modal/sidebar container without scrolling. Subsequent Tab navigation remains usable; rows have 44px targets and a visible focus outline.
- **MACD scale escape:** the renderer scaled only the main series, so a signal line outside that extent could draw beyond its pane. Both finite series and zero now participate in a padded display range. Plot paths are clipped to the study pane. Main and signal lines use solid/dashed styles and separate color keys; the signal value is explicitly labelled. Indicator formulas are unchanged.
- **Lower-study readability:** Volume, RSI 14, MACD and ATR 14 show the current displayed range-end value, with unavailable values represented by an em dash. RSI has a fixed 0–100 scale and labelled 70/30 references; full-height panes also show 100/0. Other studies have numeric extent labels, volume starts at zero, and MACD includes a zero reference when it fits. Theme-aware colors replace fixed-color volume bars. Flat data has a finite display range; insufficient history shows “More closed candles needed.” rather than an invented zero.
- **Compact pane spacing:** visual review exposed crowded RSI edge labels in four-chart desktop mode. Study space now has a minimum reservation, and compact RSI panes show only the two threshold labels to avoid collisions. This is display geometry, not a change to calculations.
- **Truthful selected controls:** layout and drawing buttons expose synchronized pressed states; the selected layout receives a scoped visual highlight. Existing timeframe behavior is retained.

The same controlled before/after fixture observes focusPreserved false → true and macdWithinCanvas false → true. The deliberately exaggerated signal-range fixture tests rendering bounds, not authentic market behavior.

## Verification

- Baseline ZIP SHA-256: `7b64248630a4959627b8457c28163b16bf308e78ce20287e548079c680dcbc3f`. ZIP CRC and all 554 baseline payload hashes verified.
- Untouched baseline: **3,428 unit tests passed**. Final source, clean stage and exact-ZIP extraction: **3,448 tests each**, including 20 focused presentation regressions.
- **6,337 retained synthetic cases unchanged:** 5,484 replay/matrix, 728 launcher and 125 cleanup scenarios.
- Exact extraction: **108 new browser assertions**, **268 retained workspace/feature assertions**, **30 Overview browser assertions**, and **28 dashboard helper assertions**. Both themes, mobile/desktop, keyboard focus, actual canvas labels, finite ranges, missing history, multi-chart layouts and selected control states are covered. These are assertions/scenarios, not unique users or statistical acceptance.
- Python/JavaScript syntax, static asset references, UI-only source allowlist, ZIP CRC/membership, all 557 payload hashes and source/stage/extraction byte equality checked. Companion evidence includes source patch, baseline-manifest-checked portable reconstruction, raw logs and synthetic screenshots.
- Actual browser images and script-free artifact-helper captures reviewed at their native geometry. Mobile canvas snapshots are not shrunken desktop charts. No document-width horizontal overflow was observed in asserted states; timeframe/drawing strips and raw data tables intentionally scroll internally.

Verification claims require successful accompanying delivery_gate.json. During development, an inline-script separator error was found by browser startup validation and corrected before final source/stage/extraction gates. A crowded compact RSI scale was also found in visual review and corrected before final captures. Initial baseline-failure fixtures are intentional reproductions, not release acceptance failures.

## Scope and limitations

Production edits are limited to xau_terminal.html, scoped workspace CSS and build identity. Existing tests update build expectations; one new test module and this release's documentation are added. Strategy thresholds, risk permissions, execution behavior, server/API contracts, MT5 connection ownership, dependencies and indicator/statistical formulas are unchanged. Price geometry outside the lower-study reservation is unchanged. Existing v2.5.95 functionality is retained, not claimed as new here.

**Native Windows/MT5 shadow acceptance: OPEN. Authentic broker-data replay: OPEN.** Mocked Linux Chromium tests do not prove native connectivity, broker symbol mapping, actual feed freshness, device scaling, fills, costs, filesystem locking or profitability. Missing/stale feeds still require diagnosis on the actual machine. One lower study is displayed at a time; stacked study panes are not implemented. SMA 200 still needs sufficient history. Panel visibility remains session-only. Timestamps remain source-provided. Historical reports/changelogs describe earlier releases, not current acceptance.

## Safe handoff

Stop the old process, back up runtime data/logs/configuration, verify the checksum and extract into a fresh directory rather than overwriting a running installation. Keep execution disabled. Check both themes, keyboard selection, each lower study, four-chart panes, replay, empty/stale publications and broker symbol mapping in native shadow mode before accepting the build. This is bounded UI maintenance, not an error-free or live-trading-safety certification.
