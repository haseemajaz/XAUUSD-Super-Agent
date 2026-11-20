# Browser chart time, scale and accessibility revision

## Scope

This complete package builds on the desktop Radar context revision. The changes in this pass affect the separate browser edition's chart presentation, responsive controls and explanatory text. The browser calculation/validation core, provider, refresh cadence, CSV numerical data, desktop scanner, broker connection and execution restrictions were not changed.

## Findings and changes

- **Time axis.** The previous chart used only hours and minutes for every tick. Synthetic samples separated by fractions of a second therefore had identical tick labels; repeated local times during a daylight-saving transition could also be indistinguishable. The axis now includes seconds or milliseconds for short plotted spans, local dates across midnight, the year across a year boundary, and numeric UTC offsets when the plotted endpoints cross an offset change. Consecutive tick labels that format identically are suppressed. Ticks are approximate scale positions, not necessarily observation times. The sample table and CSV remain the exact-time references at the supported millisecond precision.
- **Price-axis precision.** Axis labels adapt between two and eight decimal places to the selected price spread rather than collapsing ordinary sub-cent variations into identical rounded labels. If the spread would need more than eight decimal places for approximately four distinguishable increments, the chart is withheld rather than displaying an indistinguishable scale. If its labels leave less than 90 CSS pixels for the plot, it is also withheld. In either case the sample table, descriptive metrics and CSV remain available. Resizing reevaluates the chart without making a provider request. Axis values describe a possibly zoomed scale; they are not exact sample values. Tables and tooltips remain rounded to cents, while CSV exports browser-parsed numbers without display rounding.
- **Accessibility and visual design.** A current chart has a data-bearing accessible label describing its sample count, first and last values/times, gaps and table. The canvas is hidden when the chart is unavailable, with an explanatory visible state. The sample table remains the accessible full-data alternative. Plot endpoint markers are no longer clipped, and the three window controls fit in one row at narrow widths. Chart colors respond to light/dark changes without requesting data.
- **Average wording.** The existing calculation already required the latest 20 selected samples to have adjacent time differences from one through ten minutes. The interface now states that rule instead of claiming the samples are necessarily consecutive; such spacing cannot prove that no provider observations are missing. The calculation itself was not changed.

## Validation

- A synthetic before/after regression reproduced indistinguishable subsecond ticks in the previous build. The new test, `browser_edition/tests/browser_chart_time_integrity.cjs`, passed **285 assertions** across light/dark and 320, 390, 768 and 1280 px. It covers subsecond/second ticks, midnight and year transitions, a daylight-saving overlap, sub-cent and ultra-fine price ranges, a wide-label fallback and resize recovery, one sample, theme changes without network requests, accessible chart summaries, missing chart library, stale-data recovery and CSV retention. Requests are intercepted and use synthetic data.
- The browser edition also passed 11 core tests, one launcher test and 722 retained synthetic browser assertions. The unchanged desktop edition passed 4,138 Python unit tests on Linux with Flask and flask-cors installed separately for testing, plus 1,256 retained desktop browser assertions.
- Synthetic chart previews are in `validation_previews/browser_chart_integrity_revision/`. Contrast calculations for the chart tick/line colors against the chart surface were at least 4.5:1 for the tested light and dark pairs. These examples are not market data.

From the browser edition directory, with Node, Playwright and Chromium installed, run:

```
node tests/browser_chart_time_integrity.cjs . ./chart-test-previews
```

The test intercepts data requests and does not connect to a broker.

## Limits and setup

Freshness and provider-label checks do not prove quote accuracy or authenticity. Axis labels are approximate and depend on the device's local time zone and clock. The chart deliberately hides some extreme-precision or cramped cases; use the CSV for browser-parsed, unrounded values. JavaScript numeric conversion can already lose original JSON precision. This pass is not a comprehensive security, accessibility or trading audit. No live provider, broker, sustained operation, native Windows/MT5 acceptance, profitability or trading safety was tested. Execution remains disabled. Back up existing data and extract the complete ZIP to a fresh folder; do not overwrite a running installation. Begin with `START_HERE.md`.
