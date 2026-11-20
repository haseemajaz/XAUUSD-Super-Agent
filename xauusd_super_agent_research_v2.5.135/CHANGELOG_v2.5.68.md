# v2.5.68 — Pre-enhancement research integrity corrections

- Correct SMC BOS/CHOCH break-time ordering; same-close breaks share the preceding bias.
- Respect SMC/Fibonacci liquidity confirmation windows; report first/last touches by time.
- Retain raw prices for SMC structure, blocks/triggers and Fibonacci/OTE/overlap decisions.
- Report equal highs/lows as EH/EL and TRANSITION, not a false bearish structure.
- Use measured positive geometry for matrix/SMC positions, FVG widths/quarters/mitigation, ATR ratios and peer research scoring.
- Use explicit neutral position for flat reference ranges and single-price flat volume profiles.
- Share copied, real finite scalar, chronological aware UTC OHLC(V) validation across matrix/SMC/Fib/FVG research; preserve valid numeric strings/Decimal.
- Correct reproduced midpoint, Heikin-Ashi, legacy ATR fallback and anchored-VWAP finite-input overflows.
- Omit invalid conditional research plans; do not round advisory prices into collapsed geometry.
- Reuse the shared SMA ADX convention: mature flat ADX=0; insufficient warm-up retains 20. No threshold or smoothing retuning.
- Add 85 regression/control methods; retain 2,284 prior tests. Three prior files only update build identity; one objectively invalid forced-gap test fixture is repaired without changing assertions.

No new strategy, live order execution, schema migration or automatic history rewrite.
The scoped flat-ATR 0.1%-of-price fallback and Four-Price Doji tolerance remain explicit legacy policies. Numeric evidence/zone identities can change; EH/EL are new sequence labels.
Back up state and use a fresh extraction. Synthetic replay is not actual broker replay. Intended-broker Windows/MT5 shadow validation remains required. See the audit and validation reports; no bug-free, profitability or safe-live-trading claim is made.
