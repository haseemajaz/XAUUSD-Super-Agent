# Start here — complete XAUUSD research project

This ZIP contains both editions, together with the full desktop source, tests and existing documentation. No previous ZIP or patch is required.

## Latest revision — Browser display precision and local-server hardening

The browser sample table, range and chart tooltips now adapt to 2–8 decimal places, and warn when the cap cannot distinguish prices. Very small nonzero first-to-last changes retain direction. The launcher now serves only public app assets, checks the exact loopback Host and adds browser security headers. The browser interface also has a more compact introduction and a keyboard skip link. See `BROWSER_PRECISION_AND_LOCAL_SECURITY_REPORT.md` for changes, tests and limitations. Use the exact address printed by the launcher; custom Host names are rejected. This revision does not change desktop trading or execution behavior.

## Earlier revision — Quote publication and display integrity

The desktop live publication now rejects contradictory bid, midpoint, ask or spread values, including tiny-value and floating-point overflow edge cases. The chart studio adjusts price precision to keep distinct values visually distinct, and clearly hides prices when that cannot be done within its display limit. Custom quote producers may need to supply consistent, unrounded numeric fields. See `QUOTE_PUBLICATION_INTEGRITY_REPORT.md` for details and test limits.

## Earlier revision — Chart-studio study confidence

The desktop chart summary now waits for at least 50 loaded candles before reporting its EMA-based trend, explains indicator formulas and limitations, and improves small-value study scales. This does not change the scanner or execution controls. See `TERMINAL_STUDY_CONFIDENCE_REPORT.md` for behavior, compatibility and test scope.

## Earlier revision — Desktop host access and browser expiry

Desktop pages and read APIs now reject unexpected Host authorities by default, reducing DNS-rebinding exposure. If you use a custom address, read `HOST_ACCESS_SECURITY_REPORT.md` before upgrading: custom hosts require an explicit allow-list, which is not authentication. The browser edition also hides the provider timestamp when its quote expires.

## Earlier revision — Studio alert integrity

Desktop studio alerts are now bound to their verified feed identity and clearly show whether they are monitoring or waiting. Older unscoped alerts are preserved but inactive until reviewed and explicitly armed. See `TERMINAL_ALERT_INTEGRITY_REPORT.md` for behavior, tests and limitations.

## Earlier revision — Chart drawing anchor integrity

New time-based drawings in the desktop chart studio use unique source timestamps and verified feed identity instead of shifting candle indices. Older index-based drawings are retained but hidden; recreate them as needed. Horizontal lines remain price-only and shared across feeds. See `TERMINAL_DRAWING_ANCHOR_INTEGRITY_REPORT.md` for details, tests and limits.

## Earlier revision — Historical replay integrity

The desktop chart studio now handles short replay histories, clamps playback to actual candle bounds, and hides other charts during active-chart replay. The replay controls disclose what remains live or unreplayed. See `TERMINAL_REPLAY_INTEGRITY_REPORT.md` for scope, validation and limitations.

## Earlier revision — Terminal candle CSV integrity

The desktop chart studio now escapes and checks candle CSV exports, identifies replay exports and explains their scope and spreadsheet limitations. See `TERMINAL_CANDLE_CSV_INTEGRITY_REPORT.md` for the precise changes, checks and limitations.

## Earlier revision — Terminal publication synchronization

The desktop chart studio matches each live chart response to the current verified quote publication, clears earlier chart data during refresh, and keeps historical replay separate from live updates. See `TERMINAL_PUBLICATION_SYNCHRONIZATION_REPORT.md` for checks, compatibility, tests and limitations.

## Earlier revision — Terminal indicator integrity

The desktop chart studio now withholds RSI until its 14 changes are available, avoids turning missing numeric values into zero, and clearly identifies its loaded-candle tick-weighted day average and tick-volume study. See `TERMINAL_INDICATOR_INTEGRITY_REPORT.md` for the precise calculation, compatibility, validation and limitations.

## Earlier revision — Chart publication integrity

The desktop scanner now verifies that dashboard candles are the exact recent suffix of the terminal candles before publishing either store. The chart labels broker tick volume and explains its limitations. Dashboard candle volume now uses the terminal's two-decimal precision. The complete desktop Python suite passed 4,162 tests on Linux. See `CANDLE_PUBLICATION_INTEGRITY_REPORT.md` for changes, compatibility and limits.

## Earlier revision — Desktop chart scale integrity

The desktop candle chart now adapts its price labels, explains when a scale cannot be displayed clearly, and separates chart values from its time-axis limitations. Hidden levels no longer change the chart scale. The full desktop Python suite passed 4,152 tests on Linux. See `DESKTOP_CHART_SCALE_INTEGRITY_REPORT.md` for scope, validation and limitations.

## Earlier revision — Signal price integrity

The desktop dashboard now rejects malformed non-decimal signal values and avoids showing small positive signal prices as zero. Research alerts and selected chart levels use the same safeguards; signal views explain display rounding. See `SIGNAL_PRICE_INTEGRITY_REPORT.md` for changes, test results and limitations.

## Earlier revision — Opportunity export integrity

The main dashboard now provides clearer CSV safety guidance and download feedback. The server rejects malformed export fields and distinguishes an absent scenario list from an observed empty one. See `OPPORTUNITY_EXPORT_INTEGRITY_REPORT.md` for compatibility changes, tests and limitations.

## Earlier revision — main dashboard Opportunity Radar

The main dashboard Radar now handles missing, malformed and contradictory scenario details conservatively, preserves valid zeros, separates unavailable data from a confirmed empty result, and improves responsive cards. See `OVERVIEW_RADAR_INTEGRITY_REVISION_REPORT.md` for scope and validation.

## Earlier revision — browser chart integrity

The browser chart now displays clearer time and price scales, improves mobile and screen-reader presentation, and explains when a chart cannot be drawn clearly. The 20-sample average wording now describes its actual spacing rule. See `BROWSER_CHART_INTEGRITY_REVISION_REPORT.md` for exact scope and limitations.

## Earlier revision — desktop Radar context integrity

The standalone desktop Radar now distinguishes missing or contradictory context from verified empty results and real zero values. Coverage, structure, heatmap, cluster and zone labels were made more conservative, with responsive layout improvements. See `RADAR_CONTEXT_REVISION_REPORT.md` for the exact scope and tests.

## Earlier revision — desktop Radar integrity

The desktop `/radar` view now handles invalid candidate and indicator values conservatively, preserves genuine zero confluence, and safely renders direction and structure-event age. The scanner calculations and execution restrictions were not changed. See `RADAR_INTEGRITY_REVISION_REPORT.md` for the exact scope and tests.

## Earlier revision — data boundaries and timestamps

The browser edition limits each streamed provider response to 2 MiB before JSON parsing, rejects history timestamps that cannot be represented as whole milliseconds after numeric conversion, and shows clearer local timestamps and price-rounding labels. See `DATA_BOUNDARIES_REVISION_REPORT.md` for validation and limitations.

## Earlier revision — independent feed refresh

The browser edition now applies each feed response as soon as it arrives. If one feed fails while the other is still loading, the failed reading and any dependent results are hidden immediately. A refresh status explains that still-recent previous readings may remain visible while requests are pending. See `REFRESH_REVISION_REPORT.md` for test scope and limitations.

## Browser edition

Open `browser_edition/START_BROWSER_WINDOWS.bat` on Windows. On macOS/Linux run `sh browser_edition/START_BROWSER_MAC_LINUX.sh`, or run `python3 browser_edition/serve_browser.py`. Python 3 is required. The launcher starts a local-only web server and opens a browser; leave its console open. Internet is required for the third-party public reference feed. See `browser_edition/README.md` for the controls, calculations, privacy and limitations.

The browser edition checks response and observation times and rejects contradictory asset, currency or unit labels supplied by the provider. Missing identity or history response-time labels are disclosed; see the browser README for the limits. See `browser_edition/README.md`. The browser edition has 1-, 6- and 24-hour sample views, range and first-to-last statistics, a 20-sample mean where data is sufficient, an accessible full table and CSV export. These are public, indicative prices—not broker candles or MT5 signals. It does not execute trades, provide MT5 connectivity, or run while closed.

## Desktop edition — v2.5.135 base with dashboard improvements

Open `xauusd_super_agent_research_v2.5.135/START_HERE_SESSION_CONSISTENCY.md`, then follow `START_HERE_v2.5.135.md`. The desktop dashboard now validates directional confidence before weighting setups, explains affected timeframes and handles unavailable H1 context. It also retains the previous R:R, alert-value and nearby-level fixes. Read `AUDIT_AND_VALIDATION.md` for the changes and limitations. It is the full source-based desktop application, not a standalone Windows installer. Python, dependencies and MT5 need separate setup. Back up existing data, stop the app and extract into a fresh folder; don't overwrite a running installation.

## Important

The main web dashboard, legacy Tk GUI and console now display the account currency without converting values. Console account data is caller-supplied and its freshness is not independently verified. Confirm exact amounts and currency in your broker terminal.


Research/shadow use only; execution remains disabled. No guarantees of accuracy, profitability, continuous availability or live-trading safety. Native Windows/MT5, real broker and OS notification acceptance were not tested in this work. Read `AUDIT_AND_VALIDATION.md` for exact test scope.

## Package verification

`SHA256SUMS.txt` lists the files in this complete project. From the extracted project folder, `sha256sum -c SHA256SUMS.txt` checks them on systems with that command. The desktop subfolder also has `COMPLETE_PACKAGE_SHA256SUMS.txt`; older numbered release manifests are historical, not current. Checksums detect changes, not provenance or safety. Synthetic light/dark examples of focus recovery and provider-label warnings are in `validation_previews/`.
