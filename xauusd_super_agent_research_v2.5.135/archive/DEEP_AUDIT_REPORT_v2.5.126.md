# v2.5.126 — connection-help UI audit

## Delivered change
A Connection help action in the dashboard feed banner opens a readable native dialog. It presents current feed-banner status, four troubleshooting checks and a research-only caution. It has top and bottom close actions, Escape dismissal, browser-native modal background isolation and focus return. Type is 14–28px, layouts wrap long messages, and the modal scrolls within short/mobile viewports.

The old help instruction to enable algorithmic trading and fixed retry-cadence messages were removed from the dashboard. Help is user-opened only; it does not start scanners, modify settings or make requests. Connection recovery updates text without automatically opening or dismissing help. Message copying uses textContent, never HTML interpretation. A native open/close fallback survives failure of the optional helper and points users to the feed banner for current status.

## Tests performed this release
- Full Linux unit suite: **4,015 tests passed** (3,995 retained plus 20 new contracts).
- Focused Chromium browser harness: **265 assertions passed**. Both system-selected light/dark themes; widths 320, 390, 650, 1100 and 1440; a 390×568 short viewport; native keyboard focus/Tab/Escape/close/focus return; unchanged selection and data state; no extra help requests; missing-helper fallback; long literal HTML-like messages; verified/unavailable status and no auto-open/dismiss; all five retained Overview tabs.
- 16 captures generated, representing 14 unique images: desktop top/bottom pairs are byte-identical because the whole dialog fits at 1440×1000. All 14 unique captures were individually visually reviewed. They cover the banner, desktop modal, mobile top/bottom, long text, verified presentation and short viewport, in both themes. Mobile vertical scrolling is intentional, with no horizontal dialog overflow at tested widths.
- Rendered text contrast checked for eight primary dialog roles per theme; minimum measured ratio **5.15:1 light / 6.46:1 dark**. This is a scoped text check, not a whole-application accessibility certification.
- All **73 pre-existing backend Python modules other than build_info.py are byte-identical** to the supplied v2.5.125 app. Build identity changed from 2.5.125 to 2.5.126; three version expectation tests and the prior current-README contract were updated. Dashboard inline changes are limited to help presentation and legacy overlay calls. Existing research logic, APIs, launchers, freshness/risk rules and execution paths were not edited.
- The supplied v2.5.125 COMPLETE ZIP hash matches its attached checksum.

Exact-ZIP acceptance is performed after packaging: fresh extraction, full unit suite, focused browser harness, archive CRC, complete-file manifest and source/package screenshot comparison. Its authoritative result is supplied separately in FINAL_ACCEPTANCE_v2.5.126.json; embedded source evidence necessarily precedes final packaging.

Dependency deprecation warnings (notably pandas API warnings) are preserved in the unit log; they are not test failures and were not changed during this UI-only pass.

## What was not retested or certified
This release does not claim to have rerun the prior 31 historical browser suites or the prior frozen financial replay matrices. Their old records are retained as historical evidence only. Unit tests and backend byte equality are not a claim of live trading safety, profitability, broker compatibility or error-free operation.

No live broker account was connected. The screenshots use synthetic fixtures, including a synthetically valid freshness envelope; they are not evidence of a live connection or trading performance. Native Windows setup and MT5 integration were not exercised in this Linux/Python 3.13 environment. The Windows launcher still requires its documented 64-bit Python 3.11/3.12 setup. Modern browser native-dialog support is required (for example, current Chromium/Edge); only Chromium was exercised here. Screen-reader and cross-browser acceptance remain open.

## Complete delivery
The COMPLETE archive contains the whole source-based app, static assets, data/configuration examples, requirements, launchers, retained tests/docs, current Start Here guide, changelog, this report, visual previews and reproducible test evidence under HELPING_DOCS. It is not a patch, a compiled standalone Windows installer, a prebuilt Python environment or an MT5 distribution. Credentials and personal runtime data are not bundled.

Use COMPLETE_PACKAGE_SHA256SUMS.txt to verify current extracted contents; versioned v2.5.125 manifests/reports are historical and do not describe current file hashes. Back up runtime/configuration data, stop the old launcher and extract into a fresh folder. Start with START_HERE_v2.5.126.md. **Execution remains disabled.** Nothing was installed on the user's computer.
