# XAUUSD Advanced Research Command Center

## Start

Run `START_SCANNER.bat` for the primary research scanner or `python server.py`
for the web app. Open:

- `http://localhost:5000/` for the original command center and v0.9 radar.
- `http://localhost:5000/radar` for the advanced eight-timeframe radar.

## Analysis layers

### Candle matrix

Summarizes every available closed timeframe using candle shape, audited candle
rules, trend, momentum, and weighted consensus. Incomplete required coverage or
strong higher-timeframe opposition can block A/B alerts.

### Fibonacci and price delivery

Builds active-pivot, 50-bar, and 200-bar Fibonacci maps; OTE/golden-pocket and
extension levels; FVG/IFVG/BPR maps; nested and stacked gaps; liquidity voids;
liquidity pools; displacement; price/time symmetry; and multi-timeframe
clusters. All levels are references, not orders.

### Persistent FVG research

Assigns stable IDs and stores NEW, PARTIAL, FILLED, INVERTED, and EXPIRED
transitions. Historical touch research uses point-in-time formation data,
enters only after a later touch, treats same-bar stop/target ambiguity as a
stop, and labels inadequate resolved samples explicitly.

### SMC and price action

Publishes only confirmed fractal swings. It derives HH/HL/LH/LL structure,
BOS/CHOCH, order blocks, breaker blocks, inducement references, compression,
expansion, inside/outside bars, NR7, engulfing, rejection, and multi-timeframe
alignment.

### MA and RSI

Tracks EMA 8/13/21/34/50/100/200, SMA 20/50/200, ribbon state and compression,
cross lifecycle, ATR-normalized slope/distance, RSI 7/14/21, RSI range regime,
50 reclaim/loss, confirmed regular/hidden divergence, and failure swings.
Overbought or oversold RSI is never a standalone reversal instruction.

### Advanced radar

Ranks watchlist candidates for EMA pullbacks, range breaks, volatility
squeezes, OTE, FIB/FVG clusters, IFVG, stacked gaps, liquidity
sweep/displacement, SMC block retests, compression expansion, MA ribbon
pullbacks, and RSI events. Cards include grade, workflow stage, trigger,
invalidation, two targets, R:R, blockers, checklist, opportunity clusters, and
timeframe heatmap.

## Optional gold context

Copy `data/gold_context.example.csv` to `data/gold_context.csv`, replace the
example with independently verified observations, and keep UTC timestamps.
Supported fields:

- DXY change %
- US 10-year yield change in basis points
- real-yield change in basis points
- gold-futures relative volume
- COT managed-money net-position percentile
- options IV rank
- put/call open-interest ratio

Future or stale rows are rejected. Missing optional fields do not stop MT5
scanning.

## AI export

Use **Export AI TXT** in the advanced radar or call
`POST /api/export-ai-analysis`. The export contains structured packets plus up
to 100 latest closed candles per available timeframe. Its embedded prompt
requires evidence-only, conditional analysis and a no-trade conclusion when
inputs conflict.

## Safety

Every new candidate is `WATCHLIST_ONLY`. Scores and grades are rankings, not
probabilities. Closed-candle confirmation and the existing news, spread,
freshness, risk, portfolio, drift, lifecycle, and broker constraints remain
authoritative. The project contains no automatic order execution.