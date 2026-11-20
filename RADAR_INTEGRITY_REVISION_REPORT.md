# Desktop Radar integrity revision

## Scope

This complete bundle builds on the prior data-boundaries release and retains both editions and previous files. This change targets the standalone desktop Opportunity Radar page (`/radar`), not the separate browser edition or the Radar panel on the main dashboard. The scanner, research algorithms, backend, MT5 connector, account handling and execution restrictions were not changed. The display can now withhold or relabel malformed inputs; this does not recompute grades, signals or risk.

## Findings and changes

- **Safe HTML boundaries.** Radar previously inserted the candidate direction into a class attribute and structure-event `age_bars` directly into HTML. A synthetic coherent packet with malicious values produced an injected attribute and executed an image error handler in the prior build. Direction now maps only exact `BUY` and `SELL` to fixed class names; anything else is labelled unavailable. Event age is rendered only as a nonnegative safe integer, otherwise “Age unavailable.” This is a defensive fix for tampered or malformed input, not evidence that a remote attacker controls the real API. It is not a comprehensive security audit.
- **Confluence zero.** The previous `confluence_score || readiness || 0` displayed readiness under the confluence label when the real confluence was zero. Zero now remains zero; missing, non-numeric or out-of-range confluence is unavailable and is not replaced with readiness.
- **Candidate fields.** Invalid direction, nonnumeric/negative trigger distance or R:R, and non-positive or nonnumeric price levels no longer appear as a fabricated zero, a sell direction, a bar or `$—`. Positive sub-cent prices are shown as less than one cent rather than rounded to $0. Missing candidate text and malformed blockers are treated conservatively. An explicit warning advises against relying on grade or stage while candidate details are incomplete. These UI checks do not verify the underlying trading geometry or regrade a candidate.
- **Momentum context.** Invalid or absent RSI and percentile values are labelled unavailable instead of falling back to a fabricated 50; invalid RSI has no filled meter. Missing phase and moving-average fields are also labelled unavailable. Legitimate numeric boundary values such as RSI 0 and percentile 100 remain visible.
- **Presentation.** On narrow screens, direction and context chips wrap without breaking ordinary words, while confluence and the incomplete-data warning remain readable. Normal candidate controls, filters, cycle coherence and freshness checks remain in place.

## Validation of source

- A synthetic before/after reproduction confirmed the old HTML attribute and image-handler injection and the zero-confluence fallback; neither injection occurred after the change and a true zero was displayed. Inputs were synthetic; a route from an external attacker to these fields was not demonstrated.
- 272 new synthetic Radar browser assertions cover valid zero/boundary values, malformed direction/age/numeric fields, no inserted attribute or image, unavailable states, filtering, stale publication and recovery, and no page/card overflow. They run in light and dark themes at 320, 390, 768 and 1280 pixels.
- The desktop Python suite passed 4,138 tests in Linux with Flask and flask-cors installed separately for testing. Four retained desktop browser checks passed: 48 setup-numeric, 150 confidence-integrity, 76 session-label and 214 chart-workspace assertions.
- The separate browser app code was unchanged. Its retained general browser test now waits for both independent feeds to finish before asserting that history export is available; the old test was timing-sensitive after the earlier independent-refresh change. Its 11 core tests, synthetic browser assertions and one launcher test passed.
- Representative desktop Radar synthetic previews are in `validation_previews/radar_integrity_revision/`. These are examples, not market data.

## Limitations and setup

Freshness and cycle checks do not authenticate the origin or independently verify the content. The new field checks are limited to the described UI paths; other views and endpoints were not exhaustively audited. Live market data, sustained operation, real brokers, native Windows/MT5 acceptance, complete security and profitability were not tested. This is research/shadow software, and execution remains disabled. Back up existing data and extract the complete ZIP into a fresh folder; do not overwrite a running installation. Start with `START_HERE.md`.

To run the focused synthetic Radar test from the desktop directory with Node, Playwright and Chromium installed:

```
node tests/browser_radar_integrity.cjs
```

The test intercepts API requests and does not connect to a broker.
