# Terminal publication synchronization revision

## Finding and scope

The chart studio independently requests its quote snapshot and chart candles. Even when both responses pass individual freshness checks, an intervening scan or account change can make them belong to different publications. Previously, the UI could show the older chart beside the newer quote. A slow chart request could also return after the user changed context. The behavior was reproduced using synthetic responses; this is not a claim about a particular real broker feed.

This revision targets the desktop chart studio and its shared live-safety helper. The bundled desktop application, static browser edition, earlier improvements, tests, and documentation remain included. Order execution remains disabled; the system is for research/shadow use.

## Changes

- Require a recent verified terminal snapshot and a ready, non-stale, closed-candle chart for the requested timeframe and symbol. Publication identity is compared using a 32-character lowercase hexadecimal publication ID, scan count, account hash, symbol, scan/quote times and freshness threshold. The snapshot's scan count must agree with its publication. Missing or inconsistent data fails closed.
- Clear prior candles, indicator results, chart labels and the candle table during loading or failure. Obsolete request responses cannot overwrite newer data. Show distinct loading, failed-request, unavailable/stale, and publication-mismatch messages, with refresh guidance.
- Reset the previous quote and alert baseline when account or symbol scope changes, rather than calculating a cross-account or cross-symbol price delta.
- Enter replay only from an available matched chart; invalidate pending chart requests, freeze historical candles and pause alerts. A live quote is labeled separately. Close replay before changing active chart, timeframe or layout. Closing reloads against the current quote.
- Light/dark loading, mismatch and replay layouts were inspected at mobile and desktop sizes. Representative synthetic screenshots are in `validation_previews/terminal_publication_synchronization/`.

## Compatibility and operational limitations

Use the bundled UI and server together. Older chart or snapshot endpoints lacking the required publication identity and readiness fields will be treated as unavailable. The quote and chart are still separate requests, not an atomic network operation; under fast scan turnover they can repeatedly fail to match. The studio intentionally remains blank until a later scan or a manual **Refresh charts** produces a match. A brief blank state during each replacement is expected. Browser clock correctness affects freshness checks. Matching metadata is not proof of the source's accuracy, candle completeness, authenticity, or broker execution price. Historical replay does not replay the quote, model fills, slippage or execution.

## Validation on Linux

- Desktop: full Python suite (4,162 tests); JavaScript unit tests for publication matching, indicator integrity and chart scale (25 tests).
- Synthetic Playwright tests: publication/replay races and failure recovery (104 assertions across light/dark and 320/1280 px); indicator integrity (102); workspace (266); chart scale (46); signal price (60); overview Radar (298); standalone Radar (272); opportunity export (200).
- Separate browser edition: 11 Node core tests, one Python launcher test, and 1,007 synthetic browser assertions covering chart time, DST, identity, independent refresh, freshness, response limits and general/edge cases.
- Test examples (from the desktop project directory): `node --test tests/terminal_publication_match.test.cjs tests/terminal_indicator_integrity.test.cjs tests/desktop_chart_scale.test.cjs`; `python -m unittest discover -s tests`; `node tests/browser_terminal_publication_integrity.cjs` (Playwright/Chromium required). Runtime dependencies and test dependencies must be installed as described in the project documentation.

These are local automated tests and synthetic browser fixtures, not live broker, Windows/MT5, security certification, financial performance or production-load validation. The listed tests do not prove the complete application defect-free. Test in a safe, non-trading environment before relying on any deployment.
