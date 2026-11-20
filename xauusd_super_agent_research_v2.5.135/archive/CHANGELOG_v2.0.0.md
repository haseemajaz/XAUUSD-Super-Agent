# Changelog — XAUUSD Super Agent v2.0.0

## XAUUSD Studio

Introduces an original XAUUSD-only professional charting workspace powered by
the same closed MetaTrader 5 candles and research packets as Super Agent.

- One-, two-, and four-chart layouts
- M1, M5, M15, M30, H1, H4, D1, and W1 timeframes
- Smooth pan, zoom, crosshair, auto-fit, OHLC inspection, and price axes
- EMA 20/50, SMA 200, Bollinger Bands, session VWAP, volume, RSI, MACD, and ATR
- Trend lines, horizontal/vertical levels, rectangles, Fibonacci retracements,
  and measurement drawings
- Persistent browser workspaces, drawings, indicator templates, and alerts
- Historical candle replay with step and play controls
- Price alerts with optional desktop notifications
- CSV candle export and PNG chart snapshots
- Direct Strategy Tester, Super Agent, and Radar integration
- Responsive desktop and mobile layouts
- Dedicated compact candle and terminal-snapshot APIs
- Windows app-mode launcher through `OPEN_XAUUSD_STUDIO.bat`

## Architecture and performance

- Chart history is cached separately from the main dashboard state.
- The three-second terminal quote packet contains compact summaries rather than
  the full SMC, Fibonacci, and MA/RSI maps.
- Full research objects remain available from their existing dedicated APIs.
- All analysis stays closed-candle and advisory-only. No order execution was
  introduced.