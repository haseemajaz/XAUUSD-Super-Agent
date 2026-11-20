# v2.5.126 — chart workspace refinement

- Arrange timeframe and overlay groups in one row when the chart panel is at least 640px wide, leaving more vertical space for chart review. Compact overlay buttons retain On/Off text and minimum 44px targets. Narrow panels retain the stacked layout.
- Show the existing closed-candle detail line at narrow viewport widths, with wrapping for long values. Hide it whenever the chart is unavailable to avoid showing a stale summary.
- CSS presentation change only; no chart calculations, API calls, financial rules, or execution safeguards changed.

No live broker or Windows/MT5 validation performed. Research only; execution disabled. See START_HERE_v2.5.126.md for fresh setup and limits.
