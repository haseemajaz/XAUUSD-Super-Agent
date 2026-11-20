# Chart-studio indicator integrity and presentation

## Scope

This complete project builds on the candle publication integrity revision. This pass targets the desktop chart studio's locally calculated RSI and tick-weighted overlay, numeric formatting and associated controls. The separate browser edition is retained unchanged. Scanner strategy calculations, trading rules and execution restrictions were not intentionally changed.

## Findings and changes

- **RSI warm-up:** The terminal's RSI array previously filled the first 14 uncomputed entries with 50, making insufficient history appear neutral. Those entries are now unavailable; RSI 14 begins after 14 close-to-close changes (at the 15th close). A genuinely flat series after warm-up still produces 50, and an uninterrupted rise or fall can produce 100 or 0. The lower panel with no computed RSI reports that more closed candles are needed.
- **Unavailable numeric values:** The terminal formatter previously coerced `null`, empty strings and booleans into numbers, potentially displaying missing ATR or other values as `0.00`. It now formats finite JavaScript numbers only; missing, nonnumeric and nonfinite values display an em dash. Actual numeric zero remains zero. Numeric strings in affected terminal presentation fields no longer display as numbers.
- **Tick-weighted day average:** The old “Session VWAP” used loaded candle typical prices weighted by broker tick volume, reset by source timestamp date. That name could imply a trading-session or exchange-traded VWAP and full-session coverage. The control and legend now say “Tick-weighted day avg”; the indicator library and side panel explain its limitations. The average resets on the calendar date in each source timestamp, uses only loaded candles and may omit earlier candles or gaps. MT5 timestamps from the included feed are UTC. It uses the serialized tick volumes, rounded to two decimals, not exchange-traded volume or quantity. A date with no positive weight is unavailable rather than an invented typical price; a zero-weight candle after a positive weight leaves the prior mean unchanged. The calculation uses an incremental, log-weighted mean to avoid overflow of simple `price × volume` and cumulative volume sums. Floating-point approximations and underflow of negligible relative weights remain possible. Invalid values fail closed for that source date; an unrecognizable date stops subsequent values because date boundaries cannot be established.
- **Volume meaning and design:** The lower study, table and candle cards identify tick volume as broker feed activity, not exchange volume. The mobile candle-card label column was widened to avoid awkward wrapping, retaining responsive numeric wrapping. The CSV column name `volume` is unchanged for compatibility and still contains tick-volume values. The existing saved overlay ID `vwap` remains unchanged so saved indicator selections continue to load.
- The studio guide and synthetic light/dark previews were updated. Historical change logs are retained as records of past behavior.

## Validation

- The full desktop Python suite passed **4,162 tests** on Linux. Three existing presentation test files were updated for the new terminology; behavior unrelated to the relabeling remains covered.
- Nine new Node tests exercise RSI warm-up and boundaries, missing/zero formatting, zero weights, date resets, invalid inputs and extreme finite prices and weights. The existing eight desktop chart-scale Node tests also passed.
- The new synthetic terminal browser suite passed **102 assertions** at 320, 390 and 1280 pixels in light and dark themes, checking warm-up, unavailable and recovered values, labels, accessible descriptions, controls, layout and request methods. Retained desktop dashboard/chart browser suites passed **1,142 assertions**. The separate browser edition passed 11 Node core tests, one Python launcher test and **1,007 synthetic browser assertions**. Network calls were mocked or served locally; no live broker was contacted.

From the desktop project directory with the test dependencies and Playwright/Chromium installed:

```sh
python -m unittest discover -s tests
node --test tests/terminal_indicator_integrity.test.cjs tests/desktop_chart_scale.test.cjs
node tests/browser_terminal_indicator_integrity.cjs
```

`CHROMIUM_PATH`, `APP_ROOT` and `EVIDENCE_OUT` can be set for the browser test. Tests use synthetic data and do not place orders.

## Limitations

These changes do not establish broker data accuracy, completeness, exchange volume, profitability, trading suitability or source authenticity. A date reset is not a verified exchange session boundary, and a loaded date may be incomplete. The existing terminal price formatter still rounds ordinary values and its chart scale is not a source-precision guarantee; extreme price ranges can be misleading or unrenderable. This is a targeted review, not a comprehensive financial, accessibility, security or performance audit. No native Windows/MT5 acceptance, live broker feed, real-money execution or long-running production test was performed. Research/shadow use only; execution remains disabled. Back up data and extract to a fresh folder rather than overwriting a running installation.
