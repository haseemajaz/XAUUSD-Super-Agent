# Desktop Radar context integrity revision

## Scope

This is a complete project bundle based on the preceding desktop Radar integrity release. The changes in this pass are limited to presentation on the standalone desktop `/radar` page and its synthetic browser tests. The browser edition, scanner, research algorithms, backend, MT5 connection, risk gates and execution restrictions were not changed. Both editions and earlier documentation remain included.

## Findings and changes

- **Empty versus unavailable.** Missing or malformed candidate and cluster lists no longer read as verified empty results. Missing heatmap cells and fields no longer say “No setup”; that label requires an explicit `NO_SETUP` state and zero candidate count with no best candidate fields. A genuinely empty candidate or cluster list remains an empty result. Display validation does not independently prove the scanner's conclusions.
- **Matrix summary.** Missing, invalid or out-of-range scores, alignment, coverage and FVG counts are no longer replaced by zero. Candidate and cluster counts are unavailable if their lists are malformed; the A/B count is unavailable if a candidate grade is invalid. Coverage is withheld when it disagrees with the reported unique, valid required/available timeframe counts. Genuine zeros are retained. The coverage ring now has an accessible label and a visible explanation when coverage is unavailable. A missing generated timestamp is not silently replaced with the current time.
- **Structure and momentum.** Missing structure trend, event, range, raid and regime fields are labelled unavailable rather than presented as `WAIT`, a confirmed absence of a break or a normal market. Explicit `null` for the latest event still indicates no event. Missing multi-timeframe bias or alignment is not replaced by a neutral result.
- **FIB/FVG zones and clusters.** Invalid or absent distance and quality values are displayed as unavailable rather than zero or `NaN`. ATR-normalized fallback distances use the actual positive ATR, including values below one, rather than clamping the divisor to one. Invalid or absent zone values are not converted into fabricated prices. Missing cluster scores and labels are distinguished from valid zero scores. These are display-boundary changes, not recalculation of scanner outputs. The zone list only displays detectable zone objects; missing fields can prevent a zone appearing.
- **Responsive presentation.** Heatmap direction is written in text rather than implied by color. Missing cells have a dashed border and labels; the coverage ring retains its shape and zone details stack at narrow widths.

## Tests and evidence

- `tests/browser_radar_context_integrity.cjs` uses intercepted synthetic data and checks 496 assertions in light and dark themes at 320, 390, 768 and 1280 pixels. It covers missing and malformed lists, verified empty results, zero values, inconsistent coverage, fractional ATR, event absence versus missing data, escaping, accessibility labels, stale cycles, recovery and layout overflow. It does not test market accuracy.
- The retained desktop browser checks passed: 272 Radar, 48 setup-numeric, 150 confidence-integrity, 76 session-label, and 214 chart-workspace assertions. The desktop Python suite passed 4,138 tests on Linux with separately installed Flask and flask-cors.
- The browser edition passed 11 core tests, one launcher test and 722 synthetic browser assertions across its retained suites. No live provider or broker was used.
- Synthetic screenshots of the new context states are in `validation_previews/radar_context_revision/`.

To run the focused test from the desktop edition directory with Node, Playwright and Chromium installed:

```
node tests/browser_radar_context_integrity.cjs
```

The test uses intercepted packets; its numbers are not market data. Full setup and preceding revisions are documented in `START_HERE.md` and the other reports.

## Important limitations

This is not a comprehensive security or correctness audit. Coherent/fresh packets and field-level checks do not authenticate their source or validate trading conclusions. The main dashboard's Radar panel and unrelated screens were not audited in this pass. No real broker, live provider, sustained operation, native Windows/MT5 acceptance, profitability or trading safety was tested. Execution remains disabled. Back up data and extract into a fresh folder rather than overwriting a running installation.
