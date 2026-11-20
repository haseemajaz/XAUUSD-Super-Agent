# v2.5.127 — stored research outcomes UI audit

## Findings reproduced in v2.5.126
A failed saved-results read left both the error message and the previous statistics visible. A successful HTTP response with ready=false/total=0 was passed through numeric renderers, producing 0.0% rather than an empty-data state. A null profit factor was coerced to 0.00. Reproduction records are retained in the current evidence folder.

## Delivered improvements
- Distinct loading, empty, unavailable and loaded snapshot states; old statistics are hidden while checking and after failure. HTTP failure, invalid JSON and incomplete display fields do not expose metrics. Empty/pending-only data is not labelled as zero performance.
- One in-flight GET /api/db/backtest request with no-store caching and a six-second abort timeout. Startup shares the same loader. The existing 30-second tab refresh cadence is retained. A stale lazy-chart callback cannot render a superseded snapshot. No live run or trading action is started.
- Readable panel title, scope note and status; 24px summary values, responsive metric/breakdown layouts and complete names. Explicit Grade/TF/Win/Loss labels accompany recent observations. Status text uses textContent; newly enabled observation strings are escaped and nested numeric display fields are checked.
- Null profit factor reads Not defined; actual zero remains 0.00. No replacement financial ratio is calculated. Other valid numeric output formatting is retained.
- Existing server-supplied grade, timeframe and recent-observation data are connected to their existing renderers. Monte Carlo content is hidden when none is supplied. Chart calculations, plotting options and backend research calculations were not redesigned in this release.
- Stored outcomes remain independent of live-feed availability. A live disconnection is not treated as proof that stored history is unavailable.

## Verification performed this release
- **4,057 Linux unit tests passed**: 4,015 retained plus 42 new loader/response/UI tests. Two older presentation contracts were updated to test the equivalent current behavior (literal text rendering, Refresh wording and no live-run promise); three build-version expectation tests and the current README contract were advanced.
- **251 focused saved-outcomes Chromium assertions passed** in both themes at widths 320, 390, 650, 1100 and 1440. Tests cover preserved numeric strings, null and real-zero profit factors, full names, literal markup, connected breakdowns, absent simulation data, overflow, 44px Refresh, loading/empty/error/pending/HTTP/invalid-JSON/malformed nested data, single-flight requests, timeout, recovery, no moved-focus theft, unchanged research selection/filter state, GET-only requests and helper-file failure.
- **265 retained connection-help browser assertions passed** on the updated app.
- **18 saved-outcomes captures individually reviewed**, including desktop header and scrolled metrics, mobile summary, breakdowns/recent rows and loading/empty/error/long-error states in both themes. Original PNGs are retained; equivalent individual JPEG copies were used when the viewer failed to display a PNG. Vertical sidebar/page scrolling is intentional. Text contrast was measured for nine primary roles per theme: minimum 5.16:1 light / 6.47:1 dark. This is not a whole-application accessibility certification.
- **73 backend Python modules other than build_info.py are byte-identical** to the sealed v2.5.126 app. Confluence/build-setups logic, setup-card calculations, main candle-chart calculations and pause/freshness clearing blocks are also byte-identical. Build identity changes intentionally from 2.5.126 to 2.5.127.
- Package acceptance after sealing: fresh extraction, all-file manifest/CRC/source-byte checks, full unit suite, both browser suites and source/package capture comparison. The post-seal authoritative record is supplied separately in FINAL_AUDIT_v2.5.127.zip; embedded source evidence necessarily precedes final packaging.

## Scope and limits
All UI fixtures are synthetic and exercise response handling; they are not a live broker connection, an economically calibrated dataset, trading recommendations or performance evidence. The UI guard checks the fields it displays; it is not an independent financial audit or replacement for server research-profile validation. No database contents are repaired or migrated.

The previous 31 historical compatibility suites and frozen financial replay matrices were not rerun in this pass; their prior records remain historical. The complete unit suite and the retained v126 connection-help browser suite were rerun. Existing chart mechanics and unrelated app panels were not redesigned or fully audited.

This audit uses Linux/Python 3.13.15 and Chromium. Native Windows setup, MT5 integration, authentic broker replay, screen-reader and other-browser acceptance remain open. Windows launchers still require their documented 64-bit Python 3.11/3.12 setup. Dependency deprecation warnings remain visible in the unit logs and were not changed in this UI pass. Passing tests does not certify error-free operation, profitability or live-trading safety. **Execution remains disabled.** Nothing was installed on the user's computer.

## Complete delivery
The COMPLETE ZIP contains the whole updated source-based app, assets, launchers, configuration/sample data, requirements, retained docs/tests, current START_HERE guide, changelog, this report, previews and reproducible test tools/evidence. No previous ZIP or patch is needed. It is not a standalone Windows installer, a prebuilt Python environment, or an MT5 distribution. Credentials and personal runtime data are not bundled.

Back up your installation/runtime data and stop its launcher. Verify the external checksum, extract to a fresh folder and open START_HERE_v2.5.127.md. Use COMPLETE_PACKAGE_SHA256SUMS.txt for current extracted files; versioned v125/v126 manifests and reports are historical, not current file hashes.
