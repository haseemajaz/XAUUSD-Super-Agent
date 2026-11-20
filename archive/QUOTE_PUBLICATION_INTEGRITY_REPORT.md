# Quote publication and display integrity

## Findings and scope

This targeted desktop revision addresses two reproduced boundary failures. At extremely large prices, adding bid and ask could overflow in the browser freshness check and make an infinite tolerance accept contradictory prices. At very small prices, an absolute tolerance floor could accept an incorrect midpoint or spread. The chart studio also rounded quote values to two decimals, which could make distinct prices appear equal and a positive spread appear to be zero.

The Python live publication and shared JavaScript freshness checks now require positive finite bid, midpoint and ask, bid ≤ midpoint ≤ ask, nonnegative spread, and an uncrossed quote. Midpoint must match within relative tolerance 1e-12 and spread must match ask minus bid within relative tolerance 1e-9, both with no absolute tolerance floor. The Python midpoint uses existing overflow-safe arithmetic; JavaScript avoids an overflowing sum and compares relative errors without forming an overflowing tolerance. This checks coherence and freshness, not the authenticity, quality or profitability of a quote. Invalid publications fail closed through the existing unavailable state. The broker-observed tick persistence path now requires a positive, in-range, matching midpoint as well. Receipt-time-only legacy inserts retain their existing policy.

The chart studio displays bid, midpoint and ask using a shared decimal or scientific format that keeps unequal values distinct and positive within a 22-character limit. If that is impossible, those three prices are withheld with an explanation; the independently formatted spread remains visible. Positive small spreads and price changes no longer appear as zero. Values are rounded for display; alerts and other calculations do not use these formatted strings. The responsive note identifies the rounding and display limits.

## Compatibility and limitations

Custom producers that publish rounded, contradictory or out-of-range midpoint or spread fields may now be marked unavailable or rejected. Supply consistent unrounded finite numeric bid/ask values, their midpoint and their difference. Floating-point and differing producer arithmetic may still affect marginal cases. These checks do not prove a feed is correct, complete or secure, nor do they change trading logic. Existing host access protections remain: for local use open 127.0.0.1:5000 on the computer running the app; a permitted custom Host is not authentication. See `HOST_ACCESS_SECURITY_REPORT.md` before configuring a custom address.

The scanner strategy, indicator calculations, order-execution restrictions and browser edition were not intentionally changed. Both editions remain in the package. The project is research-only; no trading execution is enabled by this revision.

## Validation

With desktop dependencies, Node, Playwright and Chromium installed, from the desktop project folder run:

```sh
python -m unittest discover -s tests
node --test tests/terminal_quote_integrity.test.cjs tests/terminal_publication_match.test.cjs
node tests/browser_terminal_quote_integrity.cjs
node tests/browser_terminal_study_safety.cjs
node tests/browser_terminal_publication_integrity.cjs
node tests/browser_terminal_alert_integrity.cjs
node tests/browser_terminal_replay_integrity.cjs
node tests/browser_market_change.cjs "$PWD" /tmp/xau-market-check
```

The new tests exercise normal, tiny, zero-spread, subnormal, extreme and contradictory values; broker-observed persistence; real Flask state and terminal snapshot routes; unavailable and recovery states; and display-limit behavior. The focused synthetic UI suite passed 102 assertions across 320, 390 and 1280 pixels in light and dark. Retained synthetic suites passed 84 study, 104 publication, 150 alert, 692 replay and 218 market-snapshot assertions. Sixteen focused JavaScript tests passed. The prior full desktop run passed 4,176 tests before one additional route test was added; the final extracted package is retested separately. The browser edition's 11 core tests and 36 expiry assertions passed. Selected screenshots are included as synthetic visual references.

Tests used synthetic data on Linux. No native Windows, live MT5, real-broker, live execution, long-running operation, or complete accessibility/security/financial audit was performed. These changes do not establish trading accuracy or suitability.
