# Deep Analysis Report — v2.5.0

## Executive assessment

The v2.4 release removed several optimistic bar-backtest assumptions, but the
next audit found five remaining material risks:

1. trades near a dataset boundary could be scored after a shorter holding
   period than configured;
2. threshold selection still reused the full training fold and did not adjust
   its lower bound for all attempted variants;
3. probability validation did not report proper scoring rules or reliability
   bins;
4. pooled calibration could hide major differences among playbooks and
   timeframes; and
5. broker risk sizing did not include spread or enforce tick-grid and minimum
   stop constraints.

Version 2.5.0 addresses these gaps and introduces executable bid/ask tick
replay. It remains research-only.

## Improvements completed

### 1. Honest holding horizons

If neither stop nor target is reached and the configured holding horizon
extends beyond available data, the event is now `DATA_END` censored. It is not
included in wins, losses, expectancy or profit factor.

Walk-forward test windows receive enough later rows to resolve final test
entries where the dataset permits. Those rows are outcome-only:
`signal_end` remains inside the declared test period.

### 2. Nested, multiplicity-aware selection

Threshold candidates are evaluated on the final nested validation segment of
each training fold, while all earlier bars remain point-in-time warm-up.
Selection uses:

`mean R - z × standard error`

where `z` is adjusted by a family-wise alpha divided by the declared trial
count. Every attempted variant should be declared—not merely the candidates
left in the final report.

This does not implement the full Deflated Sharpe Ratio, but it directly
addresses the same key governance issue: performance inflation rises when
multiple trials are attempted and only the winner is emphasized. The DSR
literature identifies both multiple-testing selection bias and non-normal
returns as important sources of inflated performance.[^https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf]

### 3. Probability quality rather than probability appearance

Out-of-sample folds now report:

- Brier score;
- log loss;
- expected calibration error;
- reliability bins with average prediction and observed win rate; and
- sample count.

Brier and log loss are proper scoring rules, while reliability diagrams compare
average predicted probabilities with observed event frequencies.[^https://scikit-learn.org/stable/modules/calibration.html]
The report keeps these metrics together because Brier score reflects
calibration, discrimination and uncertainty—not calibration alone.

Calibration uses a playbook × timeframe model only when that group has at
least 30 completed outcomes. Sparse groups back off to the global model and
the scope is recorded on every trade.

### 4. Executable bid/ask tick replay

The new tick engine:

- enters long at ask and short at bid;
- exits long at bid and short at ask;
- follows chronological tick order to resolve stop versus target;
- supports structural levels, slippage, time exits and data-end censoring;
- reports MAE, MFE, PnL and tick count; and
- rejects invalid or crossed quotes.

MetaTrader's tick API exposes bid, ask, millisecond time and flags and requires
UTC-aware request times.[^https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py]
The included CLI saves a provenance-stamped JSON result.

### 5. More complete trade release logic

The advisory release hierarchy now checks:

1. directional geometry;
2. gross R:R;
3. spread relative to ATR;
4. round-trip cost relative to stop risk;
5. feed freshness;
6. signal freshness when supplied;
7. closed-candle status;
8. rollover/session state;
9. extreme volatility;
10. higher-timeframe conflict;
11. economic news;
12. independent evidence groups;
13. vote alignment;
14. calibration support; and
15. conservative cost-adjusted expected R.

Gold's intraday returns, volume, volatility and bid/ask spreads exhibit
time-of-day periodicity, with market opens and closes materially relevant to
activity and liquidity.[^https://pmc.ncbi.nlm.nih.gov/articles/PMC5407636/]
This supports retaining session and broker-spread state as explicit gates
rather than static bonuses.

### 6. Broker-aware risk sizing

Risk per lot now includes half the current spread between a mid-price signal
and executable entry. The risk manager also checks:

- entry, stop and target alignment to broker tick size;
- broker minimum stop/target distance;
- broker volume limit in addition to volume maximum;
- spread as a fraction of stop distance; and
- existing daily, weekly, open-risk and loss-streak controls.

## Validation evidence

- 140/140 automated tests passed.
- Python compilation and AST parsing passed.
- Five embedded JavaScript bundles passed syntax validation.
- ZIP and per-file manifest integrity passed.
- No automatic order-execution call was added.

## Remaining limitations

1. Tick replay quality is limited by the broker history supplied to it. Missing
   ticks, quote filtering and server outages remain data-quality risks.
2. The multiplicity adjustment requires an honest declared trial count.
3. Thirty outcomes only permits subgroup calibration; it does not establish a
   durable edge.
4. Slippage remains a configured amount. Empirical conditional slippage by
   session, spread and event state is the next priority.
5. The new code still requires Windows + MetaTrader 5 validation on the
   intended broker.
6. Passing tests does not demonstrate profitability.

## Recommended next experiment

Collect broker ticks and shadow decisions without changing rules. Compare:

- conservative OHLC results;
- actual bid/ask tick replay;
- observed demo fills; and
- results after empirical slippage.

Freeze the comparison before inspecting outcomes. Promote no playbook unless
it remains positive across those execution models and passes the existing
drawdown, uncertainty and concentration gates.