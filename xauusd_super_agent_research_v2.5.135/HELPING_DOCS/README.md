# Helping documents — current release v2.5.128

Start with ../START_HERE_v2.5.128.md. The COMPLETE ZIP is the entire source-based app, not a patch or compiled installer.

- VALIDATION_v2.5.128/: source logs, baseline reproduction, scope checks, diff, individually inspected synthetic captures and browser results.
- VISUAL_PREVIEW_v2.5.128_LIGHT.png / DARK.png: actual Chromium captures of synthetic research alerts, not broker/performance evidence.
- ../DEEP_AUDIT_REPORT_v2.5.128.md and ../CHANGELOG_v2.5.128.md: scope and limits.
- ../COMPLETE_PACKAGE_SHA256SUMS.txt: current all-file integrity manifest.

Post-seal exact-ZIP results are in the separate FINAL_AUDIT_v2.5.128.zip. Embedded records precede final packaging. Earlier guides, reports, previews and manifests remain historical.

## Reproduce developer checks
From a separate app extraction with compatible Python dependencies: `python -m unittest discover -s tests`. New timer contracts use Node.js; this is a development test prerequisite, not an app runtime prerequisite.

Browser tests require Node.js, Playwright and Chromium in a separate development environment: `node tests/browser_research_alert.cjs`, `node tests/browser_stored_outcomes.cjs`, `node tests/browser_connection_help.cjs`. Optional APP_ROOT, EVIDENCE_OUT and CHROMIUM_PATH environment variables select paths. The fixtures intercept requests locally, freeze synthetic timestamps and mock notifications/audio. The alert fixture installs a deterministic browser clock and stops app polling before timer checks. No scanner, MT5 or broker is started. Use an output directory outside any running installation.

Execution remains disabled. Native Windows/MT5, broker, OS-notification/audio, screen-reader and other-browser acceptance remain open. This app still needs its documented Python/dependency setup and a separate supported MT5 terminal.
