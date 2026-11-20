# Start here — XAUUSD Super Agent v2.5.134

## Complete merged app
This source-based complete app combines the supplied v2.5.133 release with the chart workspace improvements from the separate v2.5.126 release. No older ZIP or patch is required. The two branches both used the name v2.5.126 for different changes: the supplied release's connection help is retained and the other branch's chart improvements are added. Their historical changelogs are not interchangeable.

Your v2.5.133 includes the supplied branch's connection help, stored outcomes, research alerts, Active observations, selection refresh, Research signals, Signal detail and Setups improvements. This merged release adds the other branch's compact wide chart controls, visible mobile chart summary and suppression of old chart details when the chart is unavailable.

## Setup
1. Back up the existing installation, runtime data and settings. Stop the app. Verify the ZIP against its separate SHA256 file and extract to a **fresh folder**; do not overlay a running installation or reuse an old virtual environment.
2. Install supported 64-bit Python 3.11 or 3.12 and a broker-supported MetaTrader 5 terminal separately. Open MT5 and sign in privately. The ZIP is not a standalone compiled installer and does not bundle your broker credentials or third-party dependencies.
3. Run `SETUP_WINDOWS.bat`; dependency setup may require internet access. Run `START.bat` and open http://localhost:5000. Use only one live launcher per installation: `START.bat` or `START_SCANNER.bat`, not both.
4. Review your customized settings deliberately. An unavailable feed does not mean a verified empty snapshot.

The current complete-package manifest is `COMPLETE_PACKAGE_SHA256SUMS.txt`; earlier release manifests, guides and evidence are historical, and will not all match modified files in this release. See `CHANGELOG_v2.5.134.md` and `HELPING_DOCS/VALIDATION_v2.5.134` for scope.

## Safety and limitations
Research/shadow use only. Execution remains disabled. Grades and scores are not trade approval or calibrated win probabilities. Synthetic test data is not broker data, a trading recommendation, or proof of profitability. No installation was performed on your computer. Native Windows/MT5 installation, authentic broker replay, live-broker and native notification/audio acceptance remain unverified. Passing tests does not guarantee error-free or live-trading-safe software.
