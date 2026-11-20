# Signal price integrity and presentation revision

## Scope

This complete package continues from the Opportunity export revision. This pass targets the **desktop dashboard's research-signal presentation**, selected chart levels and Grade A research alerts. It does not change the separate browser edition, underlying scanner strategies, order-execution restrictions, or market-data sources.

## Investigation and changes

- The signal display parser used JavaScript's general `Number` conversion. This accepted strings such as `0x10`, `0b10` and `0o10` as prices or other displayed numeric fields, even though they are not ordinary decimal feed values. The display parser now accepts finite numbers and complete decimal or scientific-notation strings only. Malformed values are unavailable rather than silently converted; true numeric zero remains valid where a zero score is meaningful.
- The old signal list, detail and research-alert formatting could show a positive sub-cent level as `$0.00`. These views now share a cents formatter: positive values below half a cent show `< $0.01`; other ordinary values are rounded to cents. Values of at least 1 trillion use rounded scientific notation to keep labels bounded. Detail uses digit grouping while list and alert formatting retain their compact form. A visible explanation accompanies signal list and detail; alert values are display approximations, not executable prices. This is a presentation change, not added market precision. Binary floating-point conversion can already have lost source precision.
- Selected chart levels now use the same strict decimal parser before changing the chart extent or drawing a line. Invalid values cannot become chart levels through generic numeric conversion. The chart still depends on the existing candle and feed validation and may be unavailable when data are invalid.
- Updated two older source-contract tests to check the new safeguards rather than requiring the previous implementation text. The new browser test directly exercises malformed and valid chart drawing, rounding boundaries, invalid scores and ratios, detail and list, in-app/desktop-notification text, narrow layouts and both color schemes. The original baseline failed the new decimal-parser test before the code change.
- Synthetic 320-pixel light/dark previews of the small-price card and detail are in `validation_previews/signal_price_integrity/`. The previews are synthetic interface examples, not prices or trade recommendations.

## Validation

- **4,151 desktop Python tests** passed on Linux. Flask and other dependencies were provided in the test environment; this is not a native Windows/MT5 test.
- The new synthetic Playwright regression passed **60 assertions**. Ten retained desktop browser suites passed **2,031 assertions** in total, including list/detail, alerts, chart workspace, Radar and opportunity export. A chart-suite invocation initially omitted required arguments; it was rerun with the required arguments and passed 214 assertions.
- The separate browser edition passed 11 core tests, one launcher test and **1,007 synthetic browser assertions** covering chart/time, DST, identity, refresh, response boundaries and local browser behavior. An initial local-server test failed because the server was not running; it passed after starting the local test server.
- The previous complete ZIP's files were compared with this revision: no original project files were removed. Checksums are included at the package root and inside the desktop project.

To rerun the focused desktop browser test, install Playwright and Chromium separately, then from the desktop project directory run:

```sh
node tests/browser_signal_price_integrity.cjs
```

The test intercepts application requests with synthetic data. `CHROMIUM_PATH`, `APP_ROOT`, and `EVIDENCE_OUT` may be set for local installations. It does not place orders or connect to a broker.

## Important limitations

This is a targeted improvement, not a comprehensive technical, security, accessibility, or trading audit. The synthetic tests do not establish the authenticity, accuracy or freshness of a real broker feed; do not validate live OS notifications, native Windows/MT5 behavior or sustained operation; and do not demonstrate profitability. Existing calculations and other chart labels have not all been redesigned or independently revalidated by this pass. The browser edition's indicative reference price is separate from the desktop broker-feed context. Research/shadow use only; execution remains disabled. Back up data and extract to a fresh folder rather than overwriting a running installation. Start with `START_HERE.md`.
