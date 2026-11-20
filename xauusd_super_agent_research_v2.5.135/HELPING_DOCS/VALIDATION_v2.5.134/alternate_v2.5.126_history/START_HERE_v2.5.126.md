# Start here — XAUUSD Super Agent v2.5.126

## Complete app
This ZIP contains the full source-based app, not a patch. No older ZIP is needed. It is not a standalone compiled Windows installer. Python, dependencies and a separately installed MetaTrader 5 terminal are required. Previous release guides, checksums and HELPING_DOCS are historical; use this guide for this release.

## What's new
- On wider chart panels, timeframe and overlay controls sit side by side. Compact overlay controls preserve their visible On/Off labels and 44px minimum touch targets.
- The closed-candle chart detail line is visible on narrow screens when a chart is available; it is hidden when the chart is unavailable so an old summary is not mistaken for current data.
- Existing chart inputs, display values, callbacks, research calculations and execution restrictions are unchanged. Synthetic interface fixtures are not market advice.

## Fresh Windows setup
1. Back up your current installation and data, stop the running app, and extract this ZIP into a fresh folder. Do not overlay a running installation or copy its old virtual environment.
2. Install compatible 64-bit Python 3.11 or 3.12 and MetaTrader 5 separately. Open MT5 and sign in yourself; never put your broker password in documentation or chat.
3. Run SETUP_WINDOWS.bat to create the private .venv and install requirements; internet and permissions may be needed. Run START.bat and open http://localhost:5000. A waiting view is expected until a verified feed arrives.
4. Run only one live launcher per installation: START.bat or START_SCANNER.bat, not both. Review customized settings deliberately.

See README.md and CHANGELOG_v2.5.126.md. COMPLETE_PACKAGE_SHA256SUMS.txt lists the shipped files, and the separate ZIP checksum can verify the download. The bundled HELPING_DOCS audit is from v2.5.125, not evidence of v2.5.126 testing.

## Safety and limits
Execution remains disabled. Nothing was installed on your computer. This source-based software is for research/shadow use. No authentic broker replay or native Windows/MT5 acceptance was performed for this release; these remain open. Passing offline tests does not establish profitability, live safety, or error-free behavior.
