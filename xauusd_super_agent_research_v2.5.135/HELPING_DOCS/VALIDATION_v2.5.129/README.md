# v2.5.129 validation records

Source regression: 4,065 Python unittest tests passed using Python 3.13 and isolated Flask dependencies in Linux. Focused Active browser test: 81 assertions passed in Chromium. Retained connection-help, stored-outcomes, and research-alert browser suites passed 265, 251 and 147 assertions, respectively. Tests use synthetic fixtures and do not test Windows, MT5, live brokers or native notifications. Captures were taken from synthetic UI fixtures; some surrounding feed status is intentionally unavailable while the panel itself is populated by the fixture and is not representative of a real live snapshot.

The browser suite is tests/browser_active_observations.cjs. Running it requires Node, Playwright and Chromium; set NODE_PATH and CHROMIUM_PATH if needed. The package does not include those third-party test tools.

Earlier evidence and manifests are historical. This source-run evidence does not itself assert the results of a later fresh-extraction run.
