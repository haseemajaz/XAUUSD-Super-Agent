# Changelog — v0.9.0

## Decision-quality context

- Added `market_context.py`.
- Added UTC session classification and rollover avoidance.
- Normalized MT5 Unix tick timestamps to naive UTC to prevent host-timezone
  shifts while retaining compatibility with the OHLC index.
- Added ATR percentile/regime classification using trailing data only.
- Added weighted multi-timeframe EMA20/EMA50 consensus.
- Added explicit readiness gates with visible blockers.

## Opportunity Radar

- Added A/B/C decision grades.
- Added `why_now`, `wait_for`, and `avoid_if` explanations.
- Added session, volatility, MTF, and readiness objects to every scenario.
- Enriched lifecycle events with score, readiness, and priority.

## API and dashboard

- Added `GET /api/opportunities/summary`.
- Added `GET /api/opportunities/export.csv`.
- Added radar filters and decision-trace details.
- Updated system status to v0.9.0 and documented the new protections.

## Validation

- Expanded the automated suite from 44 to 50 tests.
- Added market-context, readiness, rollover, and MTF alignment coverage.
- Automatic order execution remains disabled.