# Start here — XAUUSD Super Agent v2.5.135

## Complete app
This is the complete source-based app, building on the merged v2.5.134 release. It is not a patch or a standalone compiled Windows installer. The v2.5.133 feature set and v2.5.134 chart improvements are retained. No older ZIP is required.

## Improvements in this release
- Session-history prices, research scores and ratios are validated for display: missing, invalid or nonpositive prices/ratios are unavailable, while a genuine 0% confidence remains 0%. Invalid scores are unavailable.
- Research signal cards also mark confidence outside 0–100% as unavailable, consistent with Signal detail.
- Session-history signal text is created as literal text, not interpreted as HTML. Unknown direction is shown as Watch rather than styled as Sell.
- Visible history is bounded to the same 80 recent entries as its in-memory list; the oldest entry is removed when the limit is exceeded. If that entry owns keyboard focus, focus returns to the history heading.
- Feed/scanner metrics no longer turn missing or invalid values into a false zero, and are hidden while the feed is unverified. A genuine zero scan duration is shown as 0ms. These are presentation diagnostics, not a change to freshness or trading decisions. If the server itself substitutes a zero for missing data, the dashboard cannot distinguish it from a measured zero.

## Setup
1. Back up your existing installation, runtime data and settings, and stop the app. Verify the ZIP against the separate SHA256 file and extract it into a fresh folder; do not overlay a running installation or copy an old virtual environment.
2. Install supported 64-bit Python 3.11 or 3.12 and a broker-supported MetaTrader 5 terminal separately. Open MT5 and sign in privately. Broker credentials and third-party dependencies are not bundled.
3. Run `SETUP_WINDOWS.bat`; dependency setup may require internet access. Run `START.bat` and open http://localhost:5000. Use only one live launcher per installation: `START.bat` or `START_SCANNER.bat`, not both.
4. Review custom settings deliberately. A feed-unavailable state is not evidence of a verified no-signal result.

`COMPLETE_PACKAGE_SHA256SUMS.txt` covers current package files except itself. Earlier release manifests, guides and evidence are historical. See `CHANGELOG_v2.5.135.md` and `HELPING_DOCS/VALIDATION_v2.5.135` for scope and evidence.

## Safety and limits
Research/shadow use only. Execution remains disabled. Scores and checklists are not trade approval or calibrated win probabilities. Synthetic tests are not broker data or proof of profitability. No software was installed on your computer. Native Windows/MT5, authentic broker replay and OS notification/audio acceptance remain unverified. Passing tests does not establish error-free or live-trading-safe operation.
