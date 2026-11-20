# Trade Logic Research — v2.5.0

## Detailed XAUUSD decision model

The recommended model is a sequence of vetoes and estimates, not one blended
confidence percentage.

## 1. Data validity

Reject or quarantine the decision when:

- the price feed is stale;
- the signal candle is not closed;
- timestamps are not explicit UTC;
- required bars or ticks are missing;
- bid/ask quotes are crossed or nonpositive;
- the symbol specification is incomplete; or
- the signal has exceeded its playbook-specific expiry.

## 2. Market state

Classify separately:

- trend direction and persistence;
- volatility level and change;
- compression versus expansion;
- range versus directional structure;
- London, New York, overlap, Asia and rollover;
- normal versus economic-announcement state; and
- normal versus liquidity-dislocation spread.

Do not treat session as a universal directional signal. Precious-metal
returns, volatility, volume and spreads have documented intraday periodicity,
which makes session primarily an execution and regime variable.[^https://pmc.ncbi.nlm.nih.gov/articles/PMC5407636/]

## 3. Playbook-specific trigger

### Trend pullback

- aligned long-term structure;
- positive/negative slope, not only EMA ordering;
- pullback depth inside a frozen ATR band;
- no structural break during the pullback;
- recovery close with acceptable close location; and
- remaining reward after the next executable quote.

### Breakout

- level formed before the breakout candle;
- minimum ATR penetration;
- body/range expansion;
- decisive close location;
- volume confirmation when point-in-time volume exists;
- spread not expanding disproportionately; and
- no immediate higher-timeframe obstacle.

### Range reversal

- objectively stable range;
- low directional strength;
- rejection in the outer range zone;
- adequate distance to equilibrium;
- no announcement shock; and
- no new directional expansion.

### Liquidity sweep

- previously established extreme;
- minimum ATR excursion beyond it;
- reclaim close;
- rejection wick or displacement;
- no stale shelf; and
- invalidation beyond the actual raid extreme.

## 4. Independent evidence

Cap correlated evidence:

- structure;
- momentum;
- volume/liquidity;
- session/event state;
- higher-timeframe context; and
- macro/positioning.

Three moving-average conditions are still one momentum/structure family.
Require at least two genuinely independent families.

## 5. Probability

Raw pattern confidence is only a ranking score.

Convert it into probability only from earlier completed outcomes. Prefer a
playbook × timeframe calibrator when adequately supported; otherwise use a
global model and record the fallback. Evaluate probabilities with Brier score,
log loss and reliability bins.[^https://scikit-learn.org/stable/modules/calibration.html]

Use the uncertainty lower bound for release decisions. A high point estimate
from a small bin is not strong evidence.

## 6. Economics and execution

Calculate:

- executable entry;
- structural stop risk;
- spread and slippage in R;
- net reward R;
- net loss R;
- breakeven probability; and
- conservative expected R.

When tick history exists, resolve outcomes from bid/ask sequence. MetaTrader
provides bid, ask and millisecond tick time for this purpose.[^https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py]

## 7. Multiple-testing governance

Record every attempted strategy, filter, timeframe and threshold. Selecting the
best outcome from many trials inflates reported performance even when a normal
holdout is used repeatedly.[^https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf]

At minimum:

- declare the trial count;
- use nested chronological validation;
- adjust selection confidence for multiplicity;
- publish all candidate diagnostics;
- censor incomplete labels; and
- reserve an unchanged prospective demo period.

## 8. Promotion rule

A playbook remains research-only until it has:

- adequate completed outcomes;
- positive lower expectancy bound;
- acceptable drawdown;
- stable calibration;
- acceptable concentration by month, session and regime;
- resilience to wider spread and slippage;
- agreement between OHLC, tick replay and demo fills; and
- no material feature or outcome drift.

More detail is useful only when every extra condition is point-in-time,
testable and justified out of sample.