# Desktop chart scale and presentation revision

## Scope

This complete project continues from the signal-price integrity revision. This pass improves the **desktop research dashboard's closed-candle chart**, its summary and its unavailable states. The browser edition is included but unchanged. No scanner strategy, trading rules, broker connection or execution restriction was changed.

## Findings and changes

- **Price-scale integrity.** Previously, chart ticks used a fixed two-decimal/compact formatter. Closely spaced prices could receive identical tick labels, and a positive close or EMA could appear as zero. The chart now chooses one consistent, rounded scale for its six tick positions, close and displayed EMA values. It tries ordinary and scientific notation with bounded precision, checks that tick labels are distinct and that positive displayed values do not round to zero, and measures label widths against the reserved axis area. If these conditions cannot be met, it clears the plot and explains that the scale cannot be shown clearly rather than drawing a misleading one. Some extreme ranges therefore intentionally cannot be charted. Values are still browser-parsed floating-point approximations, not guaranteed source precision.
- **Selected-level scope.** Entry, stop-loss and target levels influence the chart extent only when the Trade Levels overlay is on. Previously hidden selected levels could change the scale, and a visible entry level was not included in extent calculation. Numeric validation remains in place. Turning the overlay on can deliberately change the scale; this does not validate a trade.
- **Time-axis honesty and layout.** The chart positions candles by their sequence, not by elapsed time; missing intervals are not displayed as proportional gaps. Its summary now says so. Clock tick labels use recognizable `HH:MM` text from source timestamp strings; they omit dates and offsets, do not convert time zones, and are not a full timestamp. Invalid clock text is omitted, consecutive duplicate labels are suppressed, and labels are constrained to the plot and moved below the volume bars. Inspect underlying source data for exact times and gaps.
- **Visual and accessibility improvements.** Live chart values and explanatory limits are now separate, readable blocks. The chart's accessible description includes its rounded close and axis limitations. When data or the chart scale are unavailable, stale pixels are cleared and the canvas is hidden from assistive technology; the visible status distinguishes unavailable data from an unrenderable scale. The status and canvas recover after data or layout changes. Light/dark synthetic previews at mobile and desktop sizes are included under `validation_previews/desktop_chart_scale/`.
- **Rendering efficiency.** The volume maximum is now computed once per draw rather than rescanned for every bar. The displayed EMA arrays are also reused within each draw instead of being recomputed for the summary. A synthetic 8,000-bar test checks functional rendering; this is not a sustained-load benchmark.
- Two existing tests were adjusted to exercise the revised helper behavior. The offline-state test now invokes the real unavailable-state helper and checks canvas clearing, assistive-technology hiding and the visible fallback rather than stubbing those behaviors.

## Validation

- The new focused synthetic Playwright suite passed **46 assertions** across light/dark themes, narrow and desktop widths. It covers sub-cent values, distinct ticks, overlay scope, scale fallback and recovery, offline state, clock-label placement, and 8,000 synthetic bars. The old ZIP reproduced the sub-cent close/EMA-as-zero problem before the fix.
- Eight new Node unit tests cover scale selection, fitting, sub-cent and extreme values, invalid inputs and source-clock labels. Retained desktop browser suites passed **2,091 assertions**, including the 214-check responsive chart workspace suite and prior signal, alert, Radar and export regressions.
- The separate browser edition passed 11 core tests, one launcher test and **1,007 synthetic browser assertions**. Requests in the synthetic tests were intercepted or served locally; no real broker was contacted.
- The complete desktop Python test suite passed **4,152 tests** on Linux with test dependencies installed separately. Both package manifests are included for integrity checking.

From the desktop project directory, with Playwright and Chromium installed separately, run:

```sh
node --test tests/desktop_chart_scale.test.cjs
node tests/browser_desktop_chart_scale.cjs
```

`CHROMIUM_PATH`, `APP_ROOT` and `EVIDENCE_OUT` can be set for local installations. These fixtures use synthetic data and do not place orders.

## Limitations

This is a targeted chart review, not a comprehensive security, accessibility, market-data or financial audit. Distinct rounded scale ticks do not prove that individual candle values or timestamps are accurate, complete, fresh or authenticated. Canvas width, fonts and floating-point behavior can affect whether a scale is displayable; this version deliberately withholds some extreme or cramped charts. Exact time zones, missing candles, full source precision and real broker behavior are not established by the visual chart. No native Windows/MT5 acceptance, live broker feed, real-money execution, profitability or long-running performance was tested. Research/shadow use only; execution remains disabled. Back up your data and extract the complete ZIP to a fresh folder rather than overwriting a running installation.
