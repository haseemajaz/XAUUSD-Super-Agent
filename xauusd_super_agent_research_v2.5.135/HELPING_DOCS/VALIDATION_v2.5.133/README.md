# v2.5.133 source validation

In Linux with Python 3.13 and isolated Flask dependencies, 4,083 unit tests passed. Focused Chromium setup-card tests passed 133 assertions over light/dark themes and 320, 390, 650, 1100 and 1440px layouts, including text contrast, keyboard action, refresh, unavailable/empty/no-match states and literal hostile text. Retained signal-detail, selection-refresh, Active, signal-list, connection-help, stored-outcomes and alert suites passed 115, 107, 81, 91, 265, 251 and 147 assertions. Browser fixtures are synthetic and are not evidence of live-broker performance.

Run `tests/browser_setup_cards.cjs` with Node, Playwright and Chromium; these third-party test tools are not bundled. Set NODE_PATH and CHROMIUM_PATH if needed. These are source-run records, not results of a later exact-archive extraction check. Native Windows/MT5, live-broker and desktop notification/audio acceptance remain open.
