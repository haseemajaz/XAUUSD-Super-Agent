# Browser refresh reliability revision

## Scope

This is the supplied complete project, with a targeted change to the browser edition. Both editions, documentation and prior tests remain in the bundle. The desktop app, its research engine, and the browser calculation core were not modified. No order execution was enabled.

## Finding and change

Previously, `Promise.allSettled` delayed applying both feed outcomes until both requests had finished. A failed spot request could therefore leave a prior, still-recent spot price and dependent statistics visible while the unrelated history request waited (up to its timeout). Conversely, a failed history response could leave old history visible while spot waited. Freshness limits eventually expired the cached readings, but did not respond immediately to the known failure.

The two requests still run concurrently. Each result is validated and applied as soon as it settles; a failed spot immediately hides the price and dependent chart, statistics, table and CSV, and failed history immediately hides the history-dependent outputs. Generation checks and offline cancellation prevent superseded responses from restoring data. The progress banner names pending requests and explains that prior readings can remain visible while they meet freshness checks; spot and history are not an atomic snapshot. The history panel now says when it is hidden because spot is unavailable, rather than implying the history feed itself failed. Narrow quote details use a more readable two-column layout, and the refresh control visibly indicates its disabled state.

## Validation of source

- 80 focused synthetic browser assertions across light and dark themes at 390 and 1280 pixels: immediate spot/history failure handling while the other feed is held, pending indicators, availability, recovery, offline cancellation and late results, and page overflow.
- Existing synthetic browser suites: 108 general checks, 26 edge checks, 128 response-freshness checks and 241 provider-identity checks. Ten Node calculation/validation tests and one local-launcher test passed.
- 4,138 desktop Python unit tests passed in this Linux workspace with Flask and flask-cors installed to a separate test-only directory. The initial attempt without Flask could not run all tests. Desktop source was not changed by this revision.
- Representative synthetic market-panel captures are included in `validation_previews/refresh_revision/`; light/dark, desktop/mobile, fresh and pending-failure views were reviewed.
- The incoming archive matched SHA-256 `1800c73ae8d648ab0acc35b6ce1b963502238d87509a273b8775f9304c3999be` and its 1,085-entry complete-project manifest verified before edits.

## Limits

These are synthetic checks, not a full security review, live-price validation, native Windows/MT5 acceptance or broker test. The public provider can be unavailable, delayed, incorrect or change its schema; the client clock matters. Requests are independent, and a still-recent earlier result may remain visible until its own request settles or expires. The browser app is not the MT5 desktop scanner and stops when closed. Research only; no profitability, accuracy or trading-safety guarantee. Back up data and extract into a fresh directory, not over a running installation.

To run the focused browser test, serve no live network: `node tests/browser_independent_refresh.cjs "$PWD" /tmp/refresh-previews` from `browser_edition`, with Playwright and Chromium installed. It intercepts its HTTP requests with synthetic data. Other browser suites may require a local server; see their comments.
