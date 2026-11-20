# Replay and alert visual refinement — v2.5.97

## Outcome and scope

A bounded UI release on verified v2.5.96. Replay controls no longer cover candles or lower studies: they occupy a full-width control area after the chart/panel layout and before the safety footer. Replay timestamps, scrubbing and stepping controls are clearer at mobile and desktop sizes. Alert inputs have persistent visible labels and clearer local-only context. No installed scanner or terminal was modified; screenshots and browser requests are synthetic.

## Investigated defects and improvements

1. **Replay occlusion and cramped layout:** reproduced the old narrow floating control box over the volume plot at 390px, obstructing values/bars. The control area is now in document flow, not overlaying any chart. It stacks at mobile widths and uses two columns on desktop. Four-chart desktop mode reserves sufficient layout height rather than squeezing study panes to make room. Additional vertical scrolling while replay is open is intentional.
2. **Replay control clarity:** explicit Historical replay / Chart candles only · not live wording; readable timestamp on its own mobile row; visible Candle position label; full-width slider; named Previous/Next candle buttons with 44px minimum targets. The slider also has a 44px minimum interaction box. The quote/feed header remains separate: replay wording describes chart candles, not a simulated broker quote.
3. **Replay keyboard entry/exit:** opening replay focuses its first step control and brings the control area into view without animation. Closing restores the initiating control where still visible; a closed More tools menu returns focus to its summary instead. A queued focus callback does nothing if replay has already closed. These are focus/presentation changes only.
4. **Responsive time-axis labels:** visual inspection of four-chart desktop with the sidebar exposed collisions between six fixed ticks. Tick count now follows available plot width with an upper bound of six, retaining readable timestamps without changing candle data or timestamp interpretation. A canvas-text measurement assertion verifies separation.
5. **Visible alert field labels:** Condition, Price and optional Alert note remain visible after typing. The condition's accessible name agrees with its visible label despite the shared fallback labeller. Price references a browser-local/no-order-execution help message. Consistent spacing and shrinkable grid columns retain readable inputs at 320px. Local alert creation, escaping, storage and triggering behavior are unchanged.

Playback core bytes match the baseline after removing the single new UI synchronization call. The existing alert-function segment is byte-identical. ui_scope_checks.json records both checks. Replay stepping, index bounds, slicing, timer interval and formula calculations were not redesigned. Existing multi-chart/global replay semantics are not expanded by this release.

## Verification

- Baseline ZIP SHA-256: `131a00f31483b5a0699db5cd77f482ed9b0b98f3f9a6edf9d9b77e894bd480cf`; ZIP CRC and all 557 baseline payload hashes verified.
- Untouched baseline: **3,448 tests passed**. Final source, clean staging directory and exact-ZIP extraction: **3,470 unit tests each**, including 22 new presentation regressions.
- **6,337 retained synthetic cases unchanged:** 5,484 replay/matrix, 728 launcher and 125 cleanup scenarios.
- Exact extraction: **90 new browser assertions**, **376 retained workspace/feature assertions**, **30 Overview assertions**, and **28 dashboard helper assertions**. New checks cover both themes, 320/390px mobile and 1440px desktop, actual non-overlap/touch targets, focus return, stepping/scrubbing/play-pause/close, labelled alerts, escaped notes, four-chart layout height and safety footer context.
- Syntax, static assets, source allowlist, ZIP membership/CRC, all 560 payload hashes, source/stage/extraction equality and portable source reconstruction verified. These claims require the accompanying successful delivery_gate.json. Test counts are assertions/scenarios, not unique users or statistical acceptance.
- Actual browser PNGs and required script-free helper renders reviewed individually at native geometry. Mobile captures use mobile-native canvases, not a scaled desktop screenshot. No document-width overflow was observed in asserted states; timeframe/drawing strips and data tables intentionally scroll internally.

A release gate first rejected an outdated expected browser-check count despite the browser script passing; the count and added axis coverage were reconciled before rerunning all gates. During development, browser tests caught focus returning to a now-closed details menu and a shared fallback name overriding the newly visible Condition label; both were corrected before final source/stage/extraction gates. A mobile screenshot initially used the desktop panel state; captures were corrected to explicitly open the independent mobile alert panel. Initial failed logs were replaced by successful reruns; the final gate/logs are authoritative. Baseline replay captures intentionally preserve the original defect.

## Unchanged and limitations

Production edits are limited to terminal HTML, scoped presentation CSS and build identity. Existing tests update build expectations; one new test module and this release's documentation are added. Strategy/risk/execution permissions, server/API contracts, MT5 connection ownership, dependencies, indicator/statistical formulas, replay calculations and alert-trigger rules are unchanged. No order execution or live backtest run is enabled.

**Native Windows/MT5 shadow acceptance: OPEN. Authentic broker-data replay: OPEN.** Mocked Linux Chromium cannot prove native connectivity, real feed freshness, broker symbol mapping, all-device scaling, filesystem locking, fills, costs or profitability. Missing/stale data still needs diagnosis on the actual scanner/terminal. Replay remains the existing local chart-history facility, not a broker-fill simulator; this release does not repair or expand multi-chart replay ownership. Browser-local alerts are not server-side delivery guarantees and depend on the existing session/feed behavior. Other historical limitations remain relevant.

## Safe handoff

Stop the old process, back up runtime database/logs/configuration, verify checksums and extract into a fresh directory. Do not overwrite a running installation. Keep execution disabled. On the intended Windows/MT5 machine, test both themes, replay entry/exit and page scrolling, stepping/scrubbing, four-chart study visibility, visible alert labels, storage-denied/unavailable states and broker symbol mapping in native shadow mode before acceptance. This is bounded maintenance, not all-device certification or live-trading approval.
