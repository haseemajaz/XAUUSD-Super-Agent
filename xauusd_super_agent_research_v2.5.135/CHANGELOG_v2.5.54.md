# v2.5.54 — Backtest evidence and result-reader maintenance

## Corrected
- Legacy analyzer requires finite native numeric terminal evidence, directional
  geometry, nonempty labels and unique (timeframe, trade ID) identities. WIN must
  have positive R, LOSS negative R; only win/loss/expired terminal states are
  supported. Pending, unknown and break-even labels are not silently omitted.
- Censored finite expired marks remain excluded from resolved statistics. Without
  resolved support, win rate and expectancy are null. Empty analysis remains {}.
- Finite sums/means, scaled profit factor and exact-operand equity prefixes avoid
  cancellation loss and gross-sum overflow. Unrepresentable totals, group sums,
  drawdowns or equity prefixes fail instead of publishing non-finite results.
- Replay no longer rounds target R, expired R or favorable/adverse excursions to
  two decimals internally. Display rounding remains; tiny wins no longer become
  contradictory zero-R wins.
- Saved and cached result APIs validate shape/support, finite metrics, terminal
  tail, breakdowns, provenance/configuration hash and optional simulation shape.
  Complete tails (all records retained, <=100) also recompute metrics, breakdowns
  and ordered equity prefixes. Larger reports are only partially checkable.
- File reads are bounded to 16 MiB on the opened handle, support UTF-8 BOM, and
  reject duplicate keys, non-finite constants and overflowed JSON numbers.
- Valid results explicitly return ready=true and memory/saved_file source.
  Invalid evidence returns 422/ready=false; inaccessible files return 503;
  missing files retain unavailable HTTP 200. Invalid caches never fall back to
  older files. Reads detach memory and never rewrite disk artifacts.
- Cancellation is checked before validation and again before publication. A
  malformed partial simulation from an observed cancellation cannot mask the
  cancellation. Cooperative cancellation limitations remain unchanged.
- Dashboard shows unknown metrics as dashes, real zero statistics as zeros,
  historical gross R and input-order cumulative R. Strategy badges describe
  positive/negative/flat reported R, not profitability from win rate alone.
  Invalid result reads hide prior displayed results; absent equity/simulation
  evidence clears the prior associated chart.

## Compatibility and evidence
Build identity: 2.5.54. Web/paper/tracker schemas: 4/3/3; OHLC manifest: 1.
The v2.5.53 runner mock results were completed with valid outcome, count, group,
curve, provenance-compatible and simulation fields. Existing assertions were not
removed, relaxed or skipped. Shared live-MT5 backtest run API remains disabled.
No strategy thresholds, broker orders, data migrations or historical repairs added.

See the audit and validation reports for synthetic tests and untested native gates.
