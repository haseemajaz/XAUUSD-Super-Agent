# Start here — XAUUSD Super Agent v2.5.132

## Complete app

This archive contains the complete updated source-based application, assets, launchers, configuration examples, tests, help files and documentation. No older ZIP or patch is needed. This is not a standalone Windows installer: Python, dependencies and MetaTrader 5 need separate setup. Broker credentials and personal runtime data are not included.

## Set up safely

1. Back up your existing installation, runtime data and custom settings. Stop the running app and verify this ZIP against SHA256SUMS_v2.5.132.txt.
2. Extract the complete ZIP into a new folder, not over a running installation.
3. Install supported 64-bit Python 3.11 or 3.12 and a broker-supported MetaTrader 5 terminal separately. Open MT5 and sign in privately.
4. Run `SETUP_WINDOWS.bat` and follow the dependency setup. Internet access may be required.
5. Run `START.bat` and open http://localhost:5000. Use only one live launcher in an installation: `START.bat` or `START_SCANNER.bat`, not both.

## Signal detail and checklist in this update

Missing, malformed or nonpositive prices and R:R show **Not available**; absent, invalid or out-of-range confidence does not appear as a zero score or progress bar. A genuine zero confidence remains 0%. Chart badges clear when the selected observation disappears or the feed is unavailable. Missing checklist data is marked with a question mark and described as unavailable, rather than passing or failing; a missing session is no longer labelled acceptable. The thresholds for valid values remain unchanged. Active cards give unavailable values extra space.

The current manifest is `RELEASE_MANIFEST_v2.5.132.sha256`. Older guides, manifests, reports and evidence are historical but retained for reference. See `README.md`, `CHANGELOG_v2.5.132.md` and `HELPING_DOCS/VALIDATION_v2.5.132` for more detail.

## Safety and limits

This is research/shadow software; execution remains disabled. Scores and checklists are not trade approval or calibrated win probabilities. An unavailable feed is not proof of an empty snapshot. Synthetic browser tests are not evidence of trading performance. Native Windows/MT5 installation, live-broker acceptance, desktop notifications and audio were not tested in this Linux audit. Passing tests does not certify error-free or live-trading-safe software.
