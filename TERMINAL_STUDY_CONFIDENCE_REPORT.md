# Chart-studio study confidence and scale revision

## Findings and scope

This targeted pass improves the desktop chart studio's locally calculated indicators and their presentation. It does not change the scanner, strategy rules, browser edition, order-execution controls, or the underlying EMA, MACD, RSI and ATR formulas.

The studio previously displayed a bullish/bearish/mixed trend with even one or two candles, although it compares the last close with EMA 20 and EMA 50. Because those EMAs are initialized at the first loaded close, they are mathematically defined immediately, but such an early badge is easy to overinterpret. The studio now shows **NEEDS HISTORY** until at least 50 loaded candles. The active chart's revealed candles determine the count in replay. Malformed/nonfinite inputs yield **UNAVAILABLE** instead of a directional conclusion. At 50 or more the prior strict comparison is retained; equalities remain mixed. Fifty is an interface minimum, not proof of convergence, complete data, or a reliable trend. Missing bars and the history window can affect the result. The summary explains that the comparison uses unrounded numbers while displayed numbers are rounded.

ATR and MACD lower-panel scales formerly rounded every tick to two decimals, so distinct scale values and small nonzero study readings could appear identical or as zero. The study panel now selects fitting decimal or scientific labels that distinguish its scale endpoints (and zero for MACD). It withholds the lower plot when the bounds or labels cannot be represented clearly in the available axis width. The current ATR/MACD value and the sidebar ATR preserve visible nonzero values below half a cent using additional precision; ordinary values still round to two decimal places. Outputs are approximate display values, not a guarantee of original precision. RSI keeps its fixed 0–100 scale and tick volume retains its existing meaning.

The indicator library and an expandable calculation-notes panel now explain conventions that can differ from other platforms:

- EMA 20/50 starts from the first loaded close. MACD is EMA 12 minus EMA 26, and signal is EMA 9 seeded with the first MACD.
- SMA 200 requires 200 closes; Bollinger Bands use a 20-close mean and two population standard deviations.
- RSI 14 uses Wilder smoothing after 14 close-to-close changes and shows 50 for a flat series after warm-up.
- ATR 14 is a simple moving average of 14 true ranges, **not** Wilder-smoothed ATR; the first loaded true range is high minus low because an earlier close is unavailable.
- The day-average proxy uses source-date grouping and loaded broker tick-volume weights, not exchange VWAP; see `TERMINAL_INDICATOR_INTEGRITY_REPORT.md`.

Indicators may differ from MT5 or another chart provider because of seeding, smoothing, data history, gaps and rounding. No signal, alert, order, or scanner qualification was added or changed.

## Validation

Run from the desktop project folder with Python/Flask dependencies, Node, Playwright and Chromium installed:

```sh
python -m unittest discover -s tests
node --test tests/terminal_study_safety.test.cjs tests/terminal_indicator_integrity.test.cjs tests/desktop_chart_scale.test.cjs
node tests/browser_terminal_study_safety.cjs
```

The desktop suite passed 4,170 Python tests on Linux; two existing source assertions were updated for the new local helper and the more accurate unavailable message. The combined JavaScript unit suites passed 23 tests, including six new tests for boundary counts, invalid values, zero and sub-cent formatting, distinguishable labels, extreme values and impossible scales. The new synthetic browser suite passed 84 assertions at 390 and 1280 pixels in light and dark, including replay at 49 and 50 candles and actual rendered scale labels. Retained synthetic suites passed 102 indicator, 692 replay, 104 publication and 150 alert assertions. The browser edition passed its 11 core tests and 36 expiry assertions. The desktop summary, indicator dialog, methods, and chart states were visually reviewed in light/dark at desktop and mobile widths.

All tests use local synthetic data, not a live market. This is a targeted review, not a comprehensive technical, accessibility, security or financial audit. No native Windows, MT5, real-broker, remote-network, live execution, profitability, or long-running operational testing was performed. The software remains research/shadow only; execution remains disabled.
