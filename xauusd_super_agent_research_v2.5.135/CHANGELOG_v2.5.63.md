# v2.5.63 — Indicator arithmetic and owned HTF evidence

Maintenance release; no new strategy variant or execution capability.

## Corrected
- Flat/doji candles no longer count as three consecutive bearish bodies in HTF bias. Eligible histories with zero points report `No directional evidence`, not `Insufficient data`.
- Shared RSI arithmetic explicitly returns 100 for positive gain/zero loss, 0 for zero gain/positive loss, and 50 for both zero. Missing rolling averages remain missing in the primitive; caller warm-up policies remain unchanged.
- Directional movement requires a strictly larger positive move; equal outside-bar moves give zero +DM and -DM. Shared SMA-ADX arithmetic removes fixed price-unit epsilon denominators, handles genuine zero range explicitly and checks mature arithmetic for non-finite results.
- Signal-filter regime inputs require at least 28 bars for the existing double-14 rolling calculation. Regime/HTF boundaries validate positive finite OHLC geometry and aware, finite, unique, chronological timestamps, normalize UTC and take owned copies. Numeric text is normalized; bool/temporal/complex/array prices are rejected.
- Master filtering captures detached H1/H4 inputs before bias and regime evaluation. Rejected inputs cannot consume dedup state.
- HTF swing thresholds use low + range fraction instead of an overflowing high-plus-low midpoint.
- Related RSI calculations in pattern indicators, directional score and market context share zero-case handling. MA/RSI retains its existing Wilder EWM smoothing; legacy backtest and pattern ADX retain SMA smoothing.

## Compatibility and unchanged policies
- Thresholds, H1/H4 weights, grading, sessions, risk sizing and stop/target multipliers are unchanged. Corrections can change indicator values and selected setups.
- Public signal-filter regime/HTF calls now reject malformed provided frames, including invalid short frames. Valid HTF histories under 50 bars are still insufficient. None remains supported by the bias helper; the master filter's existing short/missing-H1 neutral fallback is unchanged.
- EMA200 remains seeded under the existing history policy; no full-200-bar maturity rule was added. SMA-ADX is not a claim of equivalence to platform Wilder ADX.
- No database migrations/history repair: web/paper/tracker schemas 4/3/3, OHLC manifest 1 and Monte Carlo schema 1 remain unchanged.
- No order execution added; shared live-MT5 backtest endpoint remains disabled.

Run frozen old/new signal replay and native Windows/MT5 intended-broker shadow validation before enhancements. Back up existing data and test from a fresh extraction without sharing writable state across scanner processes.
