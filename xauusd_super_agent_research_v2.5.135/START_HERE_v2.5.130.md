# Start here — XAUUSD Super Agent v2.5.130

## Complete app

This ZIP contains the complete updated source-based application, assets, launchers, configuration examples, tests, existing help files and documentation. No older ZIP or patch is required. It is not a standalone Windows installer: Python, dependencies and MetaTrader 5 need separate setup. Your broker credentials and runtime data are not included.

## Set up safely

1. Back up your existing installation and runtime data, then stop the app. Verify the downloaded ZIP against SHA256SUMS_v2.5.130.txt.
2. Extract the whole ZIP into a fresh folder. Do not extract over a running installation.
3. Install supported 64-bit Python 3.11 or 3.12 and a broker-supported MetaTrader 5 terminal separately. Open MT5 and sign in privately.
4. Run `SETUP_WINDOWS.bat` and complete the dependency setup. Internet access may be required.
5. Run `START.bat`, then visit http://localhost:5000. Run only one live launcher in the installation: `START.bat` or `START_SCANNER.bat`, not both.

## Using the new selection controls

Choose **Active** in the overview. A selected observation is labelled, and the panel shows its name and a **Go to selected detail** shortcut. Selection alone does not move the page; use the shortcut when you want to navigate. The shortcut disappears if the current selection cannot be verified. Where the same observation remains in a fresh snapshot, detail, confidence and checklist context are refreshed. The open full-context section is preserved for the same selection.

The current manifest is RELEASE_MANIFEST_v2.5.130.sha256. Earlier START_HERE guides, manifests, reports and evidence are historical; they remain included for reference. See README.md, CHANGELOG_v2.5.130.md and HELPING_DOCS/VALIDATION_v2.5.130 for details.

## Safety and limits

This is research/shadow software; execution remains disabled. Scores and checklists are not trade approval or calibrated win probabilities. A missing or unverified feed is not proof of an empty snapshot. Synthetic browser checks are not evidence of performance or broker compatibility. Native Windows/MT5 installation, live-broker acceptance, actual desktop notifications and audio were not tested in this Linux audit. Passing tests does not certify error-free or live-trading-safe software.
