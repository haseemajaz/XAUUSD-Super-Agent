# Candle publication integrity and tick-volume clarity

## Scope

This complete revision builds on the desktop chart-scale revision. It targets the desktop scanner's dashboard/terminal chart publication boundary and chart-volume presentation. The separate browser edition is included unchanged. Strategy calculations, order execution restrictions and broker connectivity were not intentionally changed.

## Finding and changes

- The two chart stores were checked separately, so an internally inconsistent dashboard and terminal candle set could be accepted as one publication. This was reproduced with a synthetic test; it is not evidence of an observed real-feed discrepancy.
- The scanner now builds terminal candles once and copies the recent suffix for the dashboard. Before either shared store is changed, the publisher requires nonempty matching timeframe maps and valid, nonempty rows: aware, strictly increasing timestamps; finite numerical OHLC values with valid geometry; and finite nonnegative volume. The dashboard rows must match the corresponding recent terminal suffix in exact timestamp text and numerical values. Invalid or inconsistent sets fail closed. Existing publication locking and freshness recheck remain in place. Exact timestamp text matching deliberately rejects equivalent differently formatted timestamps supplied by an alternate producer.
- The dashboard's serialized volume now uses the same rounding as the terminal, to two decimal places rather than zero. This changes the desktop state payload for fractional volume. The input and its representation remain floating-point approximations; consumers that assumed whole numbers should update. MT5 tick volume is typically an integer, but arbitrary synthetic or alternative input need not be.
- The chart control now says **Tick volume**, with a visible explanation that it is broker tick activity, not exchange-traded volume. MT5's `tick_volume` is the source for the feed's `Volume` field. Values are not a measure of global traded ounces, and the display does not establish broker feed accuracy.
- Responsive light/dark chart controls, fallback behavior, and keyboard interaction were rechecked. Synthetic previews appear in `validation_previews/candle_publication_integrity/`.

## Validation

- The full desktop Python suite passed **4,162 tests** on Linux, including ten new synthetic snapshot-consistency cases. A focused 44-test publication run also passed. Tests cover a shorter suffix, divergent OHLC/volume, timeframe and order mismatches, malformed values, exact timestamp text, values beyond floating-point integer precision, and no shared-store mutation on rejection.
- Desktop synthetic browser suites passed **2,189 assertions**, including 266 responsive chart-workspace assertions and 46 chart-scale assertions. The desktop scale Node suite passed 8 tests.
- The separate browser edition passed 11 Node core tests, one Python launcher test and **1,007 synthetic browser assertions**, including local smoke and edge cases. Synthetic data and intercepted requests were used; no real broker was contacted.
- The complete ZIP retains both editions and their existing documentation. The manifests are for file-integrity verification, not authenticity or trust.

From the desktop directory, with project test dependencies installed and `tests` on the Python path:

```sh
PYTHONPATH=tests python -m unittest test_chart_snapshot_consistency test_v2527_live_publication
python -m unittest discover -s tests
node --test tests/desktop_chart_scale.test.cjs
node tests/browser_chart_workspace.cjs "$PWD" /tmp/chart-previews
```

Playwright and Chromium are required for the browser test; platform-specific setup may differ.

## Limitations

These checks establish internal consistency at publication, not source accuracy, market freshness beyond existing checks, completeness, feed authenticity, trading suitability or profitability. They do not guarantee that broker data is error-free. This is targeted work, not a comprehensive security, accessibility, financial or performance audit. No native Windows/MT5 acceptance, live broker feed, real-money execution or long-running production test was performed. Research/shadow use only; execution remains disabled. Back up data and extract to a fresh folder rather than overwriting a running installation.
