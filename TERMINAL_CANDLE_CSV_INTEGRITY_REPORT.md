# Terminal candle CSV integrity revision

## Investigation

The desktop chart studio previously joined raw candle fields with commas and newlines. A timestamp containing a comma, a line break, or a quote could produce a malformed or ambiguous CSV. If unexpected formula-like timestamp text entered the chart, opening it in a spreadsheet could also be risky. The bundled server normally emits timestamps from the scanner; this finding is a defense-in-depth issue, not a demonstration of an attack on a live broker or normal feed. The server's `datetime.fromisoformat` can accept nonstandard date/time separators, so assuming every accepted time string is comma-free is not a safe CSV serialization rule.

## Changes

- A locally bundled serializer quotes timestamp text, doubles embedded quotation marks, and uses CRLF row separators. Common formula prefixes, including after leading whitespace, and leading tab/CR/LF receive an apostrophe. CSV protection varies across spreadsheet programs and import settings; this is not a guarantee against all formula interpretation.
- Before creating a download, validate the entire nonempty series (up to the chart endpoint's 500-candle limit): timestamp type, length and supported characters; finite numeric OHLC and tick volume; positive prices, nonnegative volume and candle geometry. A bad row stops the whole export. No partial file is intentionally produced.
- Keep the existing six-column header and serialize browser-parsed numeric values without display rounding. Source precision beyond JavaScript number precision cannot be recovered. Spreadsheets may still change numeric or text values.
- Add a responsive, keyboard-accessible export control to Candle data, with scope, tick-volume and precision guidance, expandable safety details and download-request feedback. More tools retains a direct export action. A replay export contains only candles revealed so far and uses a `_replay` filename suffix; other exports use the active chart. A download request does not prove the browser saved a file.
- The chart, feed, calculations and execution restrictions are otherwise unchanged. This is not an execution, order or fill record. The separate browser edition is included unchanged.

## Validation

On Linux: the full desktop Python suite, focused Node tests for the serializer and prior chart integrity, and local Playwright tests for real downloads from synthetic intercepted responses. The new browser suite passed 80 assertions; the combined desktop JavaScript suites passed 40 tests. The new tests check embedded commas, CR/LF, quotes, formula-like text, field counts, numeric precision, malformed values, no-data behavior, replay scope, dark/light themes and mobile/desktop layouts. Ten individually inspected screenshots are in `validation_previews/terminal_candle_export/`. Additional regression tests cover chart publication and indicator integrity, chart workspace, and chart scale. The separate browser edition was also retested locally. See the test files under each edition's `tests` directory for the exact cases.

Examples from the desktop directory: `node --test tests/terminal_candle_csv.test.cjs`; `node tests/browser_terminal_candle_export.cjs` (requires Playwright and Chromium); `python -m unittest discover -s tests` (requires the project's test dependencies).

These tests use synthetic data and do not establish spreadsheet safety in every application, market data correctness, profitability, comprehensive security, production readiness or native Windows/MT5 or live-broker behavior. Verify those separately in a safe, non-trading environment.
