# Start here — XAUUSD Super Agent v2.5.128

## This is the complete app
The main COMPLETE ZIP contains the full source-based application with this release's changes already applied. It is not a patch, and you do not need to install an older ZIP first.

Included: Python application modules, web pages and static assets, Windows setup/start launchers, dependency requirements, configuration/example data files, research tools, tests, all retained documentation and historical notes, this current guide, the v2.5.128 changelog/report, and a HELPING_DOCS folder with the visual preview, validation summary and pre-delivery audit evidence. Package manifests let you check the contents.

Not bundled: your broker login/session, private credentials, personal runtime data, the MetaTrader 5 terminal, a prebuilt Python environment, or third-party Python packages. This is **not a standalone compiled Windows installer**. Windows setup downloads declared packages when needed.

## What changed in v2.5.128
- A readable Grade A research-alert card with complete names and labelled price/RR fields.
- Native Dismiss and Keep open buttons, keyboard focus and a nonintrusive status announcement.
- A corrected 15-second timer: new observations reset it; hover, focus, backgrounding and Keep open pause it. Feed loss still clears the card.
- Literal strategy text stays text. Browser notification failures no longer block in-app alerts.
- Desktop alerts are optional and require clicking Enable desktop alerts. Permission changes affect future observations only, not the current/old card.

Research grading/calculations, risk rules, backend APIs, launchers and execution restrictions are unchanged. Earlier connection-help, stored-outcomes and Radar improvements remain included.

## Using research alerts
A qualified Grade A observation shows the latest card without moving your focus. It is research context, not an order or win-probability claim. Dismiss closes it; Escape closes it when keyboard focus is inside it. Hovering or using its controls pauses expiry. Keep open is temporary, survives replacement by a new observation, and resets on dismissal/feed loss. Long names and short screens scroll inside the card; no detail is deliberately truncated.

Desktop notifications are optional and subject to browser/OS permission and secure-context support. Enable them with the card's button if wanted; blocked browsers still show in-app alerts. If permission cannot be requested, retry the button or continue using in-app alerts. Enabling permission never replays this card. If assets fail to load, the alert stays hidden rather than showing stale details; reload the dashboard. Native OS delivery/audio remain unverified in this release's synthetic audit.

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
- Main app documentation: README.md. Current changes: CHANGELOG_v2.5.128.md. Scope/limits: DEEP_AUDIT_REPORT_v2.5.128.md. Historical changelogs/reports remain for context and are not current-version installation instructions.

## Safety and acceptance
This is research/shadow software. **Execution remains disabled.** No live account was connected during the audit and nothing was installed on your computer. Synthetic previews are not broker data, trading recommendations or performance evidence. Passing tests cannot certify error-free or live-trading-safe software. Authentic broker replay and native Windows/MT5 shadow acceptance remain open.
