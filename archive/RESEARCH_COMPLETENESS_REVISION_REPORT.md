# Research completeness and status revision

## Scope

This revision updates the Python/MT5 desktop edition's web research workspace. The separate public-price browser edition is unchanged. It is research/shadow software, not a trading system; automatic execution remains disabled. Existing version identifiers are retained; identify this build by this report and its archive name.

## Changes

- The web scanner now requires all requested, warmed, closed-candle timeframes before publishing a live cycle. A propagated `scan_all` exception aborts the cycle with the timeframe in the error. The API/UI invalidate cached live research instead of showing a successful partial cycle. This conservative policy also withholds quote, chart and radar during such failures, even if the broker connection itself remains available. On the Overview, these failures are labeled “Research cycle unavailable” with the specific reason, rather than diagnosing the connection as broken.
- The published `signals` array contains the entire eligible, lifecycle-accepted, candle-gated set rather than the first 40; aggregate bias, confluence and setup calculations now have access to the same eligible set. The signal-list presentation still has its own disclosed display limits. Eligibility filtering remains in force; this is not every raw detector output.
- The Operations timeframe count uses the published requested count instead of a fixed denominator of four. Missing or invalid counts are displayed as unavailable. Eight timeframes are currently requested by the web scanner.
- H1 absence or zero directional evidence is no longer inferred to be neutral. If the H1 conflict filter is enabled, non-H1 setups are withheld when the H1 comparison is unavailable; the interface explains this. An explicit valid H1 neutral result remains distinguishable.
- `/api/confluence` returns HTTP 503 for a stale/unavailable cycle or malformed input rather than an F grade. A fresh cycle without signals returns null scores and grades with “No current signals.” Analytics displays these states separately. API clients that expect HTTP 200 or numeric scores should handle the new contract.
- The system-status API lists only scoped web controls and explicitly discloses that standalone news, portfolio-risk and voting gates are not asserted for the web scanner. The calendar limitation also appears in Chart studio, Analytics and Radar. The Radar introduction no longer claims that all independent gates pass.
- Removed the duplicated Overview tool links visually (the persistent workspace navigation remains); tightened spacing in the evidence panel while preserving timestamps and calendar warning.

## Verification

- Full Python unit/regression suite: 4,185 tests passed on Linux with Flask dependencies supplied separately. The suite is synthetic and does not connect to MT5.
- Focused scanner harness exercises a missing H1 timeframe, a propagated H1 detector exception, and a cycle containing 46 accepted signals including H1. It also covers stale and genuinely empty confluence states.
- Synthetic Chromium checks covered Overview at 390 and 1280 pixels in light and dark modes, timeframe counts and invalid inputs, absent/invalid H1 direction, Analytics unavailable versus empty confluence, navigation and horizontal overflow. Scope notices were checked on Chart studio, Analytics and Radar at those widths and themes. `tests/browser_integrity_release.py` contains the core Overview/Analytics browser checks; it requires Python Playwright and Chromium and uses mocked local API responses, not broker data.

## Important limitations and next work

- A successful top-level `scan_all` call does not prove that every nested calculation succeeded: some existing detector internals catch exceptions or use fallback behavior. Session/alligator context collectors also report their own failures separately. This release does not instrument every individual detector or supply per-detector coverage; it must not be interpreted as such.
- A granular architecture could preserve independently verified quotes/charts/radar while separately withholding affected signal calculations and reporting per-timeframe/per-detector reasons. The current all-or-nothing policy intentionally favors clarity over availability, and may lead to prolonged unavailability when a broker lacks a requested timeframe. No automatic partial fallback was added.
- Some intermediate research files can be saved before a later cycle failure. Do not treat files on disk as proof of a currently valid live publication; use the fresh live API contract. Historical records do not become live when a cycle fails.
- Removing the 40-signal publication cap increases response size and client rendering work. Synthetic tests do not establish performance under extreme real-world signal volumes; measure with a representative broker feed and consider separating full analytical evidence from paginated presentation.
- The economic calendar is disclosed as unchecked, not integrated or enforced. Source freshness checks do not authenticate the broker or approve a trade. Existing scoring and signal narratives are not evidence of profitability.
- Windows, the installed MT5 terminal, broker symbol/history availability, actual detector performance and target-broker behavior were not tested here. Before real-world use, follow `WINDOWS_MT5_SHADOW_TEST_CHECKLIST.md` and test in shadow mode only.
