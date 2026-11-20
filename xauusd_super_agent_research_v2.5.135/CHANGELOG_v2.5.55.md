# v2.5.55 — Monte Carlo accounting and display maintenance

## Corrected
- Simulation scalar inputs reject booleans, text and non-finite values; counts
  and seeds require genuine integers. NumPy scalar inputs normalize to native
  JSON values. None seeds remain allowed and nondeterministic.
- Workload validation precedes RNG allocation: <=100,000 trades and simulations
  individually, and <=5,000,000 nominal trade/simulation steps in total.
- Full-precision terminal balances determine probabilities and percentiles;
  two-decimal display rounding no longer changes tiny profit or terminal-loss
  classifications. Strict half-balance comparisons also avoid threshold
  underflow at subnormal balances. Fractional risk multiplies in a finite-safe order; any
  unrepresentable simulated change/balance fails rather than returning Infinity.
- Convex percentile interpolation avoids overflow from subtracting extreme
  signed balances. Reported percentiles/sample marks retain raw precision.
- Only final balances and at most ten first-50-trade paths are stored, instead
  of full trajectories for every simulation. Small runs select unique paths;
  sample counts no longer imply duplicated independent simulations.
- Nonpositive balances retain the existing stop policy and debt value, with
  selected display paths padded by the unchanged terminal balance. No clamp to
  zero or additional trading after insolvency is introduced.
- New simulation schema 1 records model, used probability/R inputs, balance/risk
  semantics, display horizon and sample indices. Reader checks unknown versions,
  alignment, sample count/start, absorbing state, allowed two-point steps and
  probability support. New simulation inputs must match parent report statistics.
  Legacy packets without declared schema keep the older structural reader.
- Dashboard median now is the pointwise median of available displayed paths,
  never a mean or zero-filled missing history. The label discloses that this is
  not the full-population median. New sampled paths are aligned; legacy missing
  points are omitted. Zero assumed win rate is shown as 0%, not unknown.
- Percentiles are not labelled best/worst extremes. The legacy prob_ruin field
  remains strictly final balance <50% of initial balance, not a path drawdown or
  first-passage ruin statistic. Currency is not assumed; chart uses balance units.
  Hypothetical IID assumptions, first-50 horizon and sample selection are disclosed.

## Unchanged
Historical analyzer censorship, stop-first replay, strategy thresholds, standalone
cancellation semantics and disabled shared-MT5 backtest run API remain. Schemas
web/paper/tracker 4/3/3 and OHLC manifest 1 unchanged. No orders, migrations or
historical repair. Projection inputs are still rounded historical summaries;
there is no new calibration, empirical distribution or profitability assessment.

48 focused regressions; existing 1,655 methods retained without relaxed assertions.
See audit/validation reports for reproduction and native integration limitations.
