# Changelog — XAUUSD v1.0.0

## Feature-parity upgrade

- Added eight-timeframe closed-candle coverage through W1.
- Added candle matrix, Fibonacci/FVG delivery, persistent zone tracking,
  point-in-time FVG research, confirmed SMC, MA/RSI momentum, and the advanced
  trade-radar engines.
- Added a standalone responsive radar command center at `/radar`.
- Added JSON endpoints for every new packet and a one-click AI TXT export.
- Added optional gold-native macro, positioning, futures, and options context.

## Gold-specific adaptation

- Preserved XAUUSD broker aliases, quote precision, spread rules, risk sizing,
  session controls, and the existing v0.9 decision-quality radar.
- Did not copy BTC funding, open-interest, liquidation, crypto-exchange,
  CME-gap, or spot-ETF-flow logic.
- Replaced those inputs with optional verified DXY, Treasury/real-yield,
  gold-futures activity, COT, implied-volatility, and put/call observations.
- Missing optional context never blocks core MT5 scanning.

## APIs

- `GET /radar`
- `GET /api/radar`
- `GET /api/candle-matrix`
- `GET /api/fib-fvg`
- `GET /api/fib-fvg/events`
- `GET /api/fib-fvg/research`
- `GET /api/smc-price-action`
- `GET /api/ma-rsi`
- `GET /api/gold-intelligence`
- `POST /api/export-ai-analysis`

## Validation

- Expanded the automated suite to 83 tests.
- Preserved research/shadow-only operation.
- No automatic order-placement path was added.