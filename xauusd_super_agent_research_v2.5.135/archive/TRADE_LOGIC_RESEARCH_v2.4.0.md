# Trade Logic Research — XAUUSD v2.4.0

## Recommended decision architecture

Use three distinct stages. Do not collapse them into one confidence number.

### Stage A — Candidate

A candidate describes a falsifiable setup:

- named playbook and timeframe;
- structural entry, invalidation and target;
- regime for which it was designed;
- closed-candle trigger;
- maximum valid entry deviation; and
- expiry in bars.

### Stage B — Trigger

The trigger should require objective price behavior:

- **trend pullback:** ordered EMA structure, directional slope, retracement,
  and recovery close;
- **breakout:** prior-level penetration, expansion, close location and volume
  when available;
- **range reversal:** low ADX, stable range, outer-zone rejection and adequate
  distance to equilibrium;
- **liquidity sweep:** meaningful excursion beyond a prior extreme followed by
  a reclaim; and
- **breakout retest:** breakout close first, then a later hold/rejection.

Avoid adding many correlated indicators. Structure, momentum, volume, session
and macro are separate evidence families; multiple moving averages are not
multiple independent votes.

### Stage C — Release

Release only after market-quality and risk checks:

- feed is fresh and the decision candle is closed;
- spread is acceptable relative to ATR and stop distance;
- no rollover or broker maintenance window;
- no configured high-impact news window;
- at least two independent evidence families agree;
- higher timeframes are not materially conflicting;
- structural R:R remains valid after the actual fill;
- calibrated probability is based on earlier outcomes; and
- conservative, cost-adjusted expected R clears the frozen threshold.

## Gold-specific research guidance

### Macro variables are regime context, not universal triggers

Track DXY, real yields, nominal yields, policy surprise, fiscal stress,
geopolitical risk, central-bank demand, positioning and options volatility.
Do not assume one sign forever. The real-yield relationship has been
counterbalanced in recent years by other demand and risk factors.[^https://www.gold.org/goldhub/gold-focus/2025/06/you-asked-we-answered-are-fiscal-concerns-driving-gold]

Use lagged, point-in-time rolling relationships and disable a macro feature
when its relationship is weak or unstable. Never backfill revised macro data
into earlier decisions.

### Announcements need a separate state

Research on gold specifically examines intraday return and volatility response
to FOMC announcements, supporting a dedicated event regime rather than a
generic volatility score.[^https://www.sciencedirect.com/science/article/pii/S1057521924004186]

For every important release, distinguish:

- pre-event compression;
- embargo/block window;
- initial shock;
- post-event price discovery; and
- normalization.

Do not train ordinary breakout or mean-reversion logic across these states
without separate labels.

### Use broker microstructure

MetaTrader tick history exposes bid and ask and requires UTC-aware request
times.[^https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py]
The next research upgrade should replay broker ticks for entry, stop and target
ordering and estimate session-specific spread/slippage distributions.

## Validation design

1. Freeze playbook rules before viewing the test fold.
2. Use chronological or purged walk-forward splits.
3. Keep training history as indicator warm-up but prohibit test outcomes from
   calibration.
4. Report every tried threshold, not only the winner.
5. Require adequate samples per playbook × timeframe × session.
6. Use uncertainty bounds, drawdown and concentration—not win rate alone.
7. Stress spread, slippage and same-bar assumptions.
8. Re-run on the intended broker because XAUUSD contract and spread behavior
   are broker-specific.
9. Follow with unchanged demo-forward validation.

## Next high-value enhancements

1. Tick-replay engine using bid/ask event order.
2. Point-in-time macro feature store with source timestamp and revision status.
3. Purged/embargoed fold generator for overlapping holding periods.
4. Playbook-specific calibration rather than one pooled confidence mapping.
5. Stability dashboard for expectancy, calibration error, spread and
   drawdown by regime/session/month.
6. Automated quarantine when live feature distributions or calibration drift
   beyond preregistered limits.

These changes should be evaluated as hypotheses. More detailed rules are not
automatically more accurate; complexity is accepted only when it improves
out-of-sample, cost-inclusive stability.