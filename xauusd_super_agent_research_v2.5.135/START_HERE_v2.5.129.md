# Start here — XAUUSD Super Agent v2.5.129

## Complete source-based app

This archive is the full app, built from the supplied v2.5.128 COMPLETE archive. No older ZIP or patch is needed. It includes application source, assets, launchers, configuration examples, tests, historical documentation and current release notes. Its Active panel has been rebuilt from v2.5.128; it is not a recovery of the unfinished v2.5.129 session mentioned in the conversation.

It is not a standalone installer. Python, Python dependencies, MetaTrader 5 and your own broker session are not bundled. Private credentials and runtime data are not supplied. Nothing is installed automatically by extracting this archive.

## Fresh setup

1. Back up your current installation, runtime data and custom configuration; stop the running app. Verify the downloaded ZIP using the accompanying SHA256 file.
2. Extract the complete ZIP into a fresh folder, not over a running installation.
3. Install supported 64-bit Python 3.11 or 3.12 and a broker-supported MetaTrader 5 terminal separately. Open MT5 and sign in privately.
4. Run `SETUP_WINDOWS.bat` and follow its dependency setup. Internet access may be required.
5. Run `START.bat` and open the dashboard at http://localhost:5000. Use only one live launcher in an installation; do not run `START.bat` and `START_SCANNER.bat` simultaneously.
6. In the overview, select **Active**. Use **Show all observations** when more than six are available, expand **Research notes**, or select an observation to update Signal detail and the research checklist.

The previous START_HERE_v2.5.128.md and older changelogs/manifests are historical. Use the v2.5.129 manifest for this release. Full instructions and troubleshooting are also retained in README.md and earlier guides.

## Safety and limits

The app is research/shadow software; execution remains disabled. The checklist contains heuristics, not trade approval. An unavailable feed is not proof of an empty snapshot. No live broker, native Windows/MT5 installation, actual order execution, or native desktop notification/audio delivery was tested for this update. Browser fixtures are synthetic and are not investment evidence. Tests cannot establish that the software is error-free or fit for live trading.

See CHANGELOG_v2.5.129.md and HELPING_DOCS/VALIDATION_v2.5.129 for the scope and tests.
