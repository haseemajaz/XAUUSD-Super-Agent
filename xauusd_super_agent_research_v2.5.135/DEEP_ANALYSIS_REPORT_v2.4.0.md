# Deep Analysis Report — v2.4.0

## Executive assessment

The v2.3 build was operationally strong, but this deeper review found seven
research-accuracy risks:

1. Walk-forward test slices discarded the training history needed to form
   indicators at the boundary and skipped the first test-bar entry.
2. Next-bar fills automatically moved the setup's stop and target, changing
   the hypothesis after the signal.
3. Threshold selection optimized raw in-sample expectancy and could prefer a
   small lucky sample.
4. Calibration exposed only a point estimate, hiding sample uncertainty.
5. MT5 quotes were rounded to two decimals and bar timestamps were timezone
   naive.
6. Session windows and several directional assumptions were static.
7. DXY and real-yield changes were always treated as inverse gold signals,
   despite evidence that those relationships can change.

Version 2.4.0 corrects these issues and adds a detailed, auditable trade
qualification layer. It does not add order execution.

## Material corrections

### 1. Honest walk-forward boundaries

The test engine now keeps the training window as read-only indicator warm-up
and restricts only which bars may generate test decisions. A close on the final
training bar may enter at the first test open; no test close is used for that
entry.

Thresholds are selected by the lower bound `mean R - one standard error` when
at least 20 training trades exist. If no candidate meets that floor, the
sample-size fallback is explicit in the result instead of being hidden.

### 2. Structural execution semantics

Research CLI runs now preserve the signal's structural invalidation and target
levels. The older rebased-distance behavior remains available for comparison.
An entry is rejected if the next open makes the directional geometry invalid.

Per-bar spread data can override the fallback spread. Every trade records
round-trip spread, slippage, maximum adverse excursion and maximum favorable
excursion. When an OHLC bar contains both stop and target, the run must choose
and disclose `conservative`, `optimistic`, or `skip`; conservative is the
default.

### 3. Probability discipline

`trade_logic.py` explicitly distinguishes:

- **evidence score** — a transparent ranking score;
- **calibrated probability** — learned only from earlier completed outcomes;
- **breakeven probability** — derived from reward, loss and costs; and
- **expected R** — computed only when a valid calibrated probability exists.

Calibration now returns the observed bin count and a 90% Wilson interval.
Walk-forward evaluation uses the lower bound by default. A raw detector score
can rank candidates, but it cannot become a probability by naming convention.

### 4. Detailed release hierarchy

The integrated advisory gate evaluates, in order:

1. directional entry/stop/target geometry;
2. minimum gross R:R;
3. spread relative to ATR;
4. rollover/session risk;
5. extreme-volatility state;
6. higher-timeframe conflict;
7. economic-news blocking;
8. at least two independent evidence groups;
9. alignment between the evidence vote and candidate side; and
10. cost-adjusted EV when calibrated evidence exists.

Every check, blocker and warning is attached to the audit record. This remains
manual/paper-only advisory logic.

### 5. Feed and calendar correctness

MT5 quote values now retain broker precision, include millisecond tick time,
and use timezone-aware UTC. MetaTrader documents that tick requests and stored
bar/tick times use UTC, and that tick arrays expose bid, ask, last, time,
millisecond time and flags.[^https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py]

London and New York windows now use IANA time zones, so DST changes do not
silently move an open window by an hour. Scheduled weekend closure is separated
from unexpected missing data.

### 6. More selective playbook triggers

Donchian breakouts now require:

- penetration of the prior extreme by at least 0.10 ATR;
- range expansion;
- existing volume confirmation when broker tick volume is available; and
- a close in the outer 35% of the breakout candle.

Liquidity sweeps now require at least 0.08 ATR beyond the prior extreme before
the reclaim. HTF RSI is treated as momentum evidence, not an automatic
contrarian signal; mean reversion remains isolated to a range-qualified
playbook.

### 7. Regime-aware macro context

Gold's historical inverse relationship with real yields is useful context, but
the World Gold Council notes that since 2022 it has been counterbalanced by
central-bank demand and risk-mitigation flows.[^https://www.gold.org/goldhub/gold-focus/2025/06/you-asked-we-answered-are-fiscal-concerns-driving-gold]
Accordingly, DXY and real-yield changes now receive directional weight only
when the input file supplies a material rolling correlation with gold. Missing
or weak relationships become missing evidence, not a forced trade direction.

Gold trades nearly around the clock and liquidity varies by session; bid/ask
spread and displayed quantity are both relevant liquidity measures.[^https://www.cmegroup.com/education/articles-and-reports/liquidity-of-comex-gold-and-silver-is-excellent-during-asia-hours]
Economic releases are therefore treated as a dedicated veto window rather
than merely another score contribution.[^https://www.cmegroup.com/education/events/economic-releases-calendar]

## Validation evidence

- 128/128 unit and regression tests passed.
- Python compilation and AST parsing passed.
- No automatic order-execution path was introduced.
- New tests cover fold boundaries, structural levels, variable spreads,
  calibration uncertainty, EV discipline, weekend closures, DST behavior and
  correlation-aware macro context.

## Remaining limitations

1. Bar-based backtests cannot know the path inside a candle. The explicit
   same-bar policy exposes this uncertainty but does not replace tick replay.
2. Per-bar spread is better than a single constant but still does not model
   queueing, partial fills, requotes or latency tails.
3. Rolling macro correlations must be supplied from verified point-in-time
   data. The build does not invent or download them.
4. A 20-trade selection floor is only a guardrail. Strategy/timeframe/session
   cells need materially more prospective observations before reliance.
5. The stricter rules are hypotheses until validated unchanged on the intended
   broker's demo feed.
6. Windows + MetaTrader 5 runtime behavior must still be tested on the target
   machine.

## Release recommendation

Use v2.4.0 for research and shadow alerts only. Freeze the configuration and
acceptance criteria, collect at least 4–8 weeks of broker-specific demo-forward
evidence, and do not promote a playbook unless the lower expectancy bound,
drawdown, cost sensitivity, session split and regime concentration all pass.