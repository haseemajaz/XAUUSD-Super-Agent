# Changelog — v2.5.0

## Outcome integrity and walk-forward design

- Censored trades whose requested holding horizon extends beyond available
  data instead of treating a shortened horizon as a normal time exit.
- Added a nested validation segment inside every training fold for threshold
  selection.
- Adjusted candidate lower bounds for the declared number of attempted trials
  and recorded the trial count, family-wise alpha and resulting z-score.
- Added an outcome-only tail after each test interval. Later rows may resolve
  existing test trades but cannot create test decisions.
- Preserved explicit sparse-sample fallback behavior and full candidate
  diagnostics.

## Probability and selection accuracy

- Added Brier score, log loss, expected calibration error and reliability-bin
  output for out-of-sample predictions.
- Added hierarchical calibration by playbook and timeframe with a 30-outcome
  support threshold and transparent global fallback.
- Recorded each trade's calibration scope.
- Added calibrated, transaction-cost-adjusted expected-R ranking for
  simultaneous signals. Raw confidence remains the fallback only when no
  calibrated probability exists.

## Broker tick replay

- Added `tick_replay.py` with chronological executable bid/ask replay.
- Long exits use bid and short exits use ask.
- Target, stop, time exit, data-end censoring, gap behavior, MAE and MFE are
  handled from actual tick sequence.
- Added `tick_replay_cli.py` for reproducible CSV-driven replay with build and
  configuration provenance.
- Added MT5 UTC tick-range retrieval with millisecond timestamps.

## Trade release and risk controls

- Added feed-age, signal-age, closed-bar, cost-to-risk and calibration-sample
  gates.
- Included half the current spread in position stop-risk sizing by default.
- Added broker tick-grid, minimum stop-distance, volume-limit and
  spread-to-stop enforcement.
- Expanded MT5 symbol metadata with point size, stop/freeze levels, volume
  limit and contract size.

## Validation

- Expanded the automated suite from 128 to 140 tests.
- Added tests for end-of-data censoring, tick execution order, millisecond CSV
  loading, nested validation metadata, multiple-testing adjustment,
  hierarchical calibration, calibration scoring, feed freshness, calibration
  support, broker stop levels and tick-grid rejection.

No automatic order execution was added.