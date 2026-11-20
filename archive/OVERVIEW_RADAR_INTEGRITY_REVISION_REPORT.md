# Main dashboard Opportunity Radar — integrity and presentation revision

## Scope

This pass concerns the **Opportunity Radar on the main desktop dashboard**. It is separate from the standalone Radar page and the browser edition. The scanner's mathematics, server-side CSV endpoint, broker integration and disabled execution controls are unchanged. Prior revisions and both complete editions remain in this package.

## Findings and changes

- In the previous build, missing price fields were formatted as `$0.00`, unrecognized direction was styled as short, and malformed ETA, blockers or decision-trace arrays could interrupt dashboard rendering. A synthetic baseline test reproduced the interrupted card. This is a defensive boundary test, not evidence that a broker sent such data.
- Prices must now be finite positive JavaScript numbers, ordered entry bounds must be valid, and malformed numbers are shown as `Not available`. Valid sub-cent values that would round to zero are shown as `< $0.01`; real zero scores, ATR distances, ratios and ETA values remain visible where permitted. Display rounding is not source-precision verification.
- The renderer checks required scenario fields, known states/directions, ranking bounds, ETA ordering, and consistency between readiness status, boolean pass and blocker list. When these presentation checks fail, the card keeps available details but marks state, readiness, grade and classification as unverified. It is excluded from triggered and release-candidate counts and filters, and the count reports incomplete records. These checks do not independently verify levels, direction, risk geometry, calculations or the scanner's decision.
- A missing or malformed scenario list is distinguished from a valid empty list. The interface hides counts and disables the CSV link for an unavailable list or stale feed. A valid empty list remains exportable. This is a dashboard control only: direct access to the existing server endpoint is not changed. Incomplete individual scenarios may still appear in the full snapshot CSV; the link is not a certification of individual rows.
- Lists and optional context objects are handled defensively, text is escaped, and missing blocker information is not described as a clear result. Scenario fields remain visible and research rankings are explicitly not probabilities or trade approval. Light/dark warning treatment and compact mobile/desktop grids improve legibility. The full-width entry row no longer forces all other ordinary values into a single column.
- Two pre-existing unit assertions tied to exact renderer source strings were updated for the new safe ID and target/ratio split. Their original intent remains covered, with the new synthetic browser suite checking behavior.

## Validation

- `tests/browser_overview_radar_integrity.cjs`: **298 synthetic assertions**, light/dark at 320, 390, 768 and 1280 px. Includes valid and invalid values, true zeros, sub-cent prices, invalid arrays, missing lists, contradictory readiness, mixed-result filters/counts, empty and recovery states, CSV UI gating, escaped text, horizontal overflow and browser errors. Synthetic screenshots are in `validation_previews/overview_radar_integrity_revision/`.
- The desktop source passed **4,138 Python unit tests** on Linux with test dependencies installed separately. Retained synthetic desktop browser regressions passed **1,256 assertions** across Radar context, Radar, setups, sessions and chart workspace.
- The separate browser edition passed **11 core tests**, **1 launcher test**, **722 retained browser assertions** and **285 chart-integrity assertions**. Browser requests in these tests use synthetic/intercepted data. Native Windows, MT5 and a real broker were not tested.

To run the new test, install Node, Playwright and Chromium, then from the desktop folder:

```sh
APP_ROOT="$PWD" EVIDENCE_OUT=/tmp/radar-previews node tests/browser_overview_radar_integrity.cjs
```

The Chromium binary defaults to `/usr/local/bin/chromium`; set `CHROMIUM_PATH` if different. Python unit tests require the project's Python dependencies. These tests are not a full-system financial, accessibility or security audit. They do not establish data authenticity, provider availability, long-running reliability, profitability or live-trading safety. Use for research/shadow only; execution remains disabled. Back up existing data and extract to a fresh folder, not over a running installation.
