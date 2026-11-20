# Data boundaries and timestamp revision

## Scope

This bundle is based on the complete independent-refresh revision and retains both app editions, setup files, prior documentation and tests. Work in this revision is confined to the separate browser edition. Desktop source, the trading engine, formulas, MT5 integration and execution restrictions were not modified.

## Findings and changes

1. **Timestamp collisions.** The earlier history validator accepted fractional milliseconds. Two distinct numeric timestamps could be retained but both became the same ISO millisecond timestamp in CSV when JavaScript Date truncated them. The prior release reproduced this with synthetic `...0001` and `...0002` second fractions. History rows must now convert to an integer number of milliseconds; unrepresentable rows are discarded and counted. Conflicts at a representable timestamp still reject the history. JSON parsing itself uses JavaScript floating-point numbers, so precision already lost in parsing cannot be recovered or reliably detected.
2. **Unbounded pre-validation body.** The earlier 10,000-point limit applied only after `response.json()` had already consumed and parsed the response. Each browser feed checks body bytes exposed by Fetch against a 2 MiB limit, independently of Content-Length, before JSON parsing; it rejects a chunk that crosses the limit and cancels/aborts the response. Invalid UTF-8, malformed JSON and absent readable streams fail closed with an explanation. The existing request timeout and independent-feed behavior remain. This mitigates but does not eliminate resource-exhaustion risk: browser/network buffering, decompression, individual chunks, JavaScript strings, parsed objects and rendering can consume additional memory. The cap may require revision if the provider changes its schema or response size.
3. **Clarity.** Local sample and spot times now include seconds, fractional milliseconds when needed, and the local UTC offset; this distinguishes repeated wall-clock times around daylight-saving transitions. Chart axis ticks are approximate. The display explicitly says prices are rounded to cents while CSV exports the unrounded JavaScript-parsed number, not the original JSON text. Short time spans use minutes or “less than a minute” instead of an apparent “0.0 hours.” The table was adjusted for narrow screens.

## Validation of source

- The new synthetic browser regression failed on the prior release at the sub-millisecond-discard assertion and passed on the revised source. 128 focused browser assertions across light/dark and 390/1280px cover fractional timestamps, distinct table and CSV values, exact limit and limit + 1 byte, misleading Content-Length, early cancellation of a larger stream, split multibyte UTF-8, malformed JSON/UTF-8, missing stream, failure/recovery and rounding disclosure. Three additional assertions verify the repeated daylight-saving hour with distinct numeric offsets.
- The existing synthetic suites passed: 108 general, 26 edge, 128 freshness, 241 identity and 80 independent-refresh checks. Eleven Node validation/calculation tests and one Python launcher test passed.
- 4,138 desktop unit tests passed in this Linux workspace; Flask and flask-cors were installed separately for testing. The desktop code was unchanged.
- Representative synthetic screenshots in `validation_previews/data_boundaries_revision/` show the table and oversized-history and oversized-spot states in light/dark at desktop/mobile widths. No live provider price validation was performed.

## Remaining limits

A modern browser supporting Fetch streaming, TextDecoder and Intl `shortOffset`/fractional seconds is required. The stream cap does not guarantee bounded total browser memory or prevent all malformed-response attacks. The timestamp checks cannot restore information lost by floating-point parsing. The external provider may be stale, unavailable or wrong; local device time must be correct. Spot and history are separate, indicative reference feeds, not broker quotes, and this browser edition is not the MT5 scanner. Native Windows/MT5, real-broker operation, complete security review, accuracy and profitability were not validated. Research only; execution remains disabled.

## Running focused tests

From `browser_edition`, with Node.js, Playwright and Chromium installed:

```
node --test tests/core.test.cjs
node tests/browser_response_limits.cjs "$PWD" /tmp/data-boundary-previews
node tests/browser_dst.cjs "$PWD"
```

The browser tests intercept provider calls and use synthetic data. The full project and desktop file manifests are in the package; extract into a fresh folder, not over a running installation.
