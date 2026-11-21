# Desktop trust overview revision

## Scope

- The web dashboard now groups feed status, quote observation and completed scan timestamps (UTC), and a permanent calendar-scope warning before the strategy filters. Timestamps are displayed only when the existing client freshness checks pass and clear when the feed is unavailable. These checks depend on the local clock and do not authenticate the source.
- Replaces the prominent “Verified feed” wording with “Feed checks passed” and explains what the checks do not prove. Existing data-state semantics and trading/research calculations are unchanged.
- The dashboard uses `server.py`'s web scanner. It does not apply `scanner.py`'s standalone `NewsGate` to web signals or radar. This revision explicitly discloses that limitation; it does not add a news feed, perform a calendar check, block observations, or change standalone news defaults. Calendar files alone do not enable a news gate for the dashboard.
- Removes a server connection diagnostic that suggested enabling MT5 algorithmic trading. The project remains research/shadow only and execution disabled.
- Adds `WINDOWS_MT5_SHADOW_TEST_CHECKLIST.md`. No checklist scenario is represented as already passed.

## Validation and limitations

The new `tests/browser_trust_overview.cjs` uses synthetic publications and tests fresh/unavailable/recovery states, UTC timestamp clearing, calendar disclosure, text injection, connection help, light/dark and widths 320, 390 and 1280px. Existing tests and exact results are described in the delivery message. Synthetic data and local browser checks are not evidence of broker accuracy or target-platform acceptance. No real Windows/MT5, broker, OS notifications or long-running acceptance test was performed. Existing browser edition remains separate and unchanged.

Local checks for this revision: the desktop Python suite ran 4,177 tests successfully on Linux/Python 3.13 with Flask installed in an isolated test folder (not the supported Windows/MT5 target). Three additional static scope tests passed. The new synthetic desktop browser test passed 132 assertions; existing market snapshot, connection help (after updating its expected wording), setup confidence, overview Radar and signal-focus scripts passed. Browser-edition core tests and selected browser scripts also passed before packaging. These are not native broker or production acceptance tests.
