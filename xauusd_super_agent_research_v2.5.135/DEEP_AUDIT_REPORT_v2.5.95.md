# Visual design and chart-control release — v2.5.95

## Outcome and scope

A bounded interface release on the verified v2.5.94 baseline, prioritizing mobile space, readable charts and controls that reflect what is actually visible. This downloadable build does not modify any installed scanner or trading terminal. All browser fixtures and screenshots are synthetic and labelled as such.

## Investigated defects and improvements

1. **Desktop Panels control:** reproduced an always-visible sidebar with `aria-expanded=false`; pressing Panels did not hide it. It now genuinely hides/reopens the desktop sidebar and reallocates chart width. Desktop and mobile retain independent session-only visibility across breakpoint changes. Candle data and Alert actions reopen their destination panel. The expanded state matches visibility. Sidebar content can scroll without forcing the desktop chart track taller.
2. **Ignored lower-study selection:** reproduced RSI checked while the actual canvas still drew VOLUME, because the renderer only draws the first lower study. Selection is now exclusive across Volume, RSI 14, MACD and ATR 14, with an explicit None choice. More tools includes a named Lower study selector, synchronized with the indicator library/sidebar. Multiple price overlays remain supported. Existing saved multi-study combinations normalize to the previously displayed first study, preserving renderer ordering rather than silently selecting a different one. Normalization alone does not write storage; the next explicit save uses the normalized presentation selection. No indicator formula changed.
3. **Compact shared mobile navigation:** brand and theme select share one row on Overview, Chart Studio, Radar and Analytics. The redundant visible Appearance word is clipped only at mobile width; the select retains its accessible Appearance label. Navigation links and research-only notice remain visible. Theme behavior remains Light/Dark/System.
4. **Readable overlay legend:** small colored line keys, direct labels and values replace concatenated abbreviations. Enabled Bollinger bands are included. Plot top spacing is measured after legend layout so wrapped legends do not overlap candles, including four-chart views. Missing warm-up values display an em dash, not the misleading numeric zero formerly produced for null SMA values. Bollinger bands are included in the enabled-overlay price extent, preventing drawing beyond the scale. This changes only plot bounds, not calculated bands or trading logic.
5. **Keyboard panel tabs:** tablist/tab/tabpanel relationships, selected states and roving tabindex are explicit. Left/Right, Home and End switch and focus tabs, including wraparound. Existing click behavior, panel IDs and focused input isolation remain.

The same before/after reproduction observes desktop `initialExpanded: false → true`, `hiddenAfterToggle: false → true`, and `selectedRSIRendered: false → true`. The original baseline canvas label is VOLUME; the corrected fixture label is RSI.

## Verification and evidence

- Verified baseline ZIP SHA-256: `7605700ad563b6bf792787198aa2f671abbb7645e0e6d4236dbe787943bfae46`; CRC and all 551 payload hashes verified before use. Prior v2.5.94 companion evidence was also verified before executing its harnesses.
- Untouched baseline: **3,410 unit tests passed**. Final source, clean staging directory and fresh exact-ZIP extraction: **3,428 unit tests each**, including 18 new focused presentation regressions.
- **6,337 retained synthetic cases unchanged:** 5,484 replay/matrix, 728 launcher and 125 cleanup scenarios.
- Exact extraction: **128 new v2.5.95 browser assertions**, **140 retained workspace/feature assertions**, **30 Overview browser assertions**, and **28 dashboard helper assertions**. Tests cover both themes, mobile/desktop, 320px navigation, actual canvas study labels, sidebar resize state, tab keyboard behavior, lower-study synchronization, missing values, overlay scale bounds, wrapped legends and multi-chart layouts. Retained checks cover unavailable/mixed-cycle publications, stale clearing, storage denial, focus, replay, refresh and escaped candle data.
- Syntax and static asset references, source-change allowlist, exact membership, payload SHA-256 values, ZIP CRC and source/stage/fresh byte equality checked. A portable baseline-manifest-checked reconstruction and source patch are included in companion evidence.
- Visual review uses actual browser captures and script-free helper renders. Mobile snapshots preserve mobile canvas geometry rather than shrinking a desktop canvas. Local timeframe/drawing bars and raw-data tables intentionally scroll internally; document-width overflow was not observed in asserted states.

These verification statements are valid only with the successful accompanying `delivery_gate.json`. Raw logs, fixtures, intentional baseline-failure observations, final screenshots and package integrity details are included in evidence. Synthetic QA is not all-device certification or broker acceptance.

## Unchanged and limitations

Strategy thresholds, risk and execution permissions, server/API contracts, MT5 feed ownership, requirements and indicator/statistical calculations are unchanged. Production edits are limited to four workspace HTML pages, scoped presentation CSS and build identity. Tests change only build expectations and add UI regressions. No order-execution capability or live backtest run is enabled.

**Native Windows/MT5 shadow acceptance: OPEN. Authentic broker-data replay: OPEN.** Linux and mocked Chromium tests cannot prove native terminal connectivity, broker symbol mapping, device scaling, filesystem locking, costs, fills, profitability or real-data freshness. Missing/stale live publications still require diagnosis on the actual scanner/terminal; styling cannot repair a feed. Prior platform/filesystem limits remain relevant.

Only one lower study is displayed at a time; this release makes that existing renderer constraint explicit. It does not implement stacked study panes. SMA 200 remains unavailable until enough history exists. Panel visibility is not persisted. Desktop has independent session visibility from mobile. Wide raw-data tables remain horizontally scrollable within their region. Source timestamps are displayed as supplied, not silently converted. Offline reports remain separate from saved legacy Analytics results.

Historical reports/changelogs in the distribution describe earlier releases, not current acceptance claims. This is bounded maintenance, not an error-free or live-trading-safety certification.

## Safe handoff

Stop the old process, back up runtime database/logs/configuration, verify the ZIP checksum and extract into a fresh directory rather than overwriting a running installation. Keep execution disabled. Perform native shadow acceptance for mobile navigation, panel hide/show, resize transitions, each lower study, wrapped legends, replay, empty/stale publications and current broker symbol mapping before accepting this build on the intended machine.
