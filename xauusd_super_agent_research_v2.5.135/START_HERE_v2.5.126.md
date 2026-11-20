# Start here — XAUUSD Super Agent v2.5.126

## This is the complete app
The main COMPLETE ZIP contains the full source-based application with this release's changes already applied. It is not a patch, and you do not need to install an older ZIP first.

Included: Python application modules, web pages and static assets, Windows setup/start launchers, dependency requirements, configuration/example data files, research tools, tests, all retained documentation and historical notes, this current guide, the v2.5.126 changelog/report, and a HELPING_DOCS folder with the visual preview, validation summary and pre-delivery audit evidence. Package manifests let you check the contents.

Not bundled: your broker login/session, private credentials, personal runtime data, the MetaTrader 5 terminal, a prebuilt Python environment, or third-party Python packages. This is **not a standalone compiled Windows installer**. Windows setup downloads declared packages when needed.

## What changed in v2.5.126
- A Connection help action is always available in the dashboard feed banner.
- A redesigned native modal with readable type, labelled current status, four practical checks, and research-only guidance.
- Mobile scrolling, light/dark styling, visible keyboard focus, top and bottom close actions, Escape dismissal, inert background and focus return.
- Help opens only when requested. Feed updates do not reopen or dismiss it. The help itself makes no data requests and changes no application settings.
- Removed the old instruction to enable algorithmic trading and the unsupported fixed retry-cadence messages from this help.
- Native open/close remains usable if the optional status-enhancement script fails. In that fallback, consult the dashboard feed banner for current status.

Research calculations, freshness gates, setup filters, backend endpoints, account privacy and execution restrictions are unchanged. The version identifier changes to identify the new build.

## Using connection help
Open the dashboard and choose **Connection help** in the feed banner. Read the current status and scroll through the checks. Close with the top **Close**, bottom **Return to dashboard**, or Escape. Keyboard focus returns to the opening action. Feed status is not trade approval.

## Fresh Windows setup
1. Back up your current installation and any runtime data/configuration before upgrading. Stop its launcher first. Do not overlay this release onto a running installation.
2. Verify the downloaded ZIP against the accompanying SHA256 checksum, then extract the entire app folder into a new directory. Do not run individual files from inside the ZIP viewer.
3. The existing SETUP_WINDOWS.bat supports **64-bit Python 3.11 or 3.12**. Install a compatible runtime, or use the script's offered installation flow if appropriate. A broker-supported MetaTrader 5 terminal must be installed separately.
4. Open MetaTrader 5 yourself and log in using your own account/session. Do not put broker passwords in chat or new documentation files.
5. Run SETUP_WINDOWS.bat and let its dependency verification finish. It creates/repairs the private .venv and installs requirements.txt. Internet access and permissions may be required.
6. Run START.bat for the web dashboard. It uses that private environment and opens **http://localhost:5000**. A waiting/unavailable view is expected until a verified feed arrives.
7. Run only **one** live launcher in an installation: START.bat **or** START_SCANNER.bat—not both. Do not share one data directory between scanners.

The launcher/setup files themselves are unchanged by this release. Native Windows/MT5 installation and authentic broker replay have not been accepted in this Linux audit environment. These steps describe the shipped scripts, not a claim of successful installation on your computer.

## Upgrade and troubleshooting
- Keep your backup and old installation separate. Do not copy an old .venv into the new app.
- Review customized settings deliberately; do not overwrite newly shipped files with old code or blindly replace the new data directory. This release performs no data migration or evidence repair.
- If setup fails, keep the console error and review SETUP_WINDOWS.bat output and the existing Windows startup documentation. Do not disable safety checks or force a second launcher to bypass ownership errors.
- If the dashboard is unavailable, check the launcher console, MT5 connection and verified-feed state. An unavailable feed is not a confirmed no-signal result.
- Main app documentation: README.md. Current changes: CHANGELOG_v2.5.126.md. Scope/limits: DEEP_AUDIT_REPORT_v2.5.126.md. Historical changelogs/reports remain for context and are not current-version installation instructions.

## Safety and acceptance
This is research/shadow software. **Execution remains disabled.** No live account was connected during the audit and nothing was installed on your computer. Synthetic previews are not broker data, trading recommendations or performance evidence. Passing tests cannot certify error-free or live-trading-safe software. Authentic broker replay and native Windows/MT5 shadow acceptance remain open.
