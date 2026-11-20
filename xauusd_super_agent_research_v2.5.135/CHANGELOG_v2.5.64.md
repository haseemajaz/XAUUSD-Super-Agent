# v2.5.64 — MA/RSI precision and finite dashboard evidence

Maintenance release; no additional strategy or execution capability.

## Corrections
- Preserve source precision in current price, ATR, EMA/SMA, HMA/VWMA/KAMA and divergence price evidence. Adaptive-MA comparisons use unrounded prices. ATR-normalized EMA slopes used by scoring are no longer quantized to three decimals before threshold comparison.
- Remove fixed price-unit epsilon floors from ATR normalization and trend efficiency. Divergence price contribution uses the actual positive left price rather than a unit-price floor.
- Compute VWMA with scaled prices/weights, avoiding overflowing raw price-volume products and volume totals. Mature zero-volume windows explicitly keep the unweighted fallback; arithmetic underflow is rejected, not labelled zero VWMA.
- Normalize WMA weights before summing; scale KAMA efficiency differences before rolling variation sums. Caller periods, warm-up, EMA/Wilder RSI policies and KAMA smoothing constants remain unchanged.
- Validate and detach supplied OHLCV: unique required columns, positive finite prices, valid geometry, finite nonnegative volume and aware/unique/chronological timestamps. Numeric text is normalized; invalid bool/temporal/array prices are rejected. UTC output indexes retain timestamp precision.
- Validate batch mapping/timeframe labels and capture all supplied frames before evaluation. Reject invalid derived output before returning a packet row; non-finite ATR no longer silently falls back to a price-based estimate.

## Compatibility
Supported timeframe labels are M1, M5, M15, M30, H1, H4, D1 and W1. None and valid histories below 220 bars remain not ready. Malformed provided short histories now raise ValueError. Empty/insufficient batch aggregate behaviour is unchanged; no new absent-data approval policy was added.

The existing positive price-based ATR fallback remains for genuine zero-range mature data. RSI/divergence display metrics retain their existing rounding where not used as MA score inputs. Dashboard display formatting is unchanged; API/files now carry more price precision.

Correction can change states, slopes and confluence scores around former rounding/epsilon boundaries. Scoring weights, thresholds, pivot confirmation/age policies, sessions, position sizing, detector variants and schemas remain unchanged. No automatic execution added.

Back up existing state, use a fresh extraction without shared writable scanner state, compare frozen old/new outputs and complete intended-broker Windows/MT5 shadow validation before enhancements.
