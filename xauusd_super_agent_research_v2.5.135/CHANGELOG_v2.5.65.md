# v2.5.65 — Candle gate contracts and unrounded evidence

Maintenance release; no additional strategy or execution capability.

## Corrected
- Gate inputs require finite real scalar coverage, consensus and frame scores in their valid ranges. NaN/Infinity, booleans, arrays/complex values, missing scores and malformed frame containers cannot pass comparisons.
- When requirement metadata is present, coverage and consensus are cross-checked against known required frames and weights, then recalculated for decisions. Supplied available names, bias, alignment and conflict metadata are validated when present. Frame timeframe/bias declarations must agree with their key/score.
- Supported timeframe labels are explicit. Unknown requirements/labels cannot acquire generic weight and count as full coverage. Explicit empty requirements reject instead of silently selecting defaults. Requirements accept nonempty unique lists/tuples; only None selects defaults.
- Keep row score, weighted consensus, coverage and alignment unrounded. Higher-timeframe/local/consensus gates use raw evidence, avoiding threshold changes caused by one-decimal rounding.
- Preserve source precision for candle OHLC, ATR and EMA fields. Validate finite derived row JSON before returning it.
- Normalize and detach selected OHLC frames before analysis. Numeric text works throughout candle-rule evaluation; boolean/temporal/array/complex prices, invalid geometry, duplicate columns and malformed indexes reject. Required frames are captured before batch evaluation; invalid short provided frames reject before the 55-bar readiness check.

## Compatibility and unchanged policies
Gate side aliases remain BUY/LONG/BULLISH and SELL/SHORT/BEARISH, with whitespace/case normalization; string-like impersonating objects are not accepted. Unknown non-null signal timeframes reject.

Legacy minimal attribute adapters with coverage, consensus and frames remain supported after consumed-field validation. Without requirement metadata their coverage/consensus remain trusted upstream values; they are not independently verified readiness. Full matrices with previously rounded/inconsistent metadata should be rebuilt with this builder.

None/valid histories under 55 bars remain not ready. OHLC-only frames are supported; unused Volume/Spread and unselected extra frames are not attested. Default timeframe weights, 70% coverage threshold, 18/28/55 opposing-score thresholds, candle rule definitions, sessions and sizing remain unchanged.

The gate is an opposing-evidence filter, not trade approval or freshness/finality/provenance certification. Existing missing-local/HTF tolerance under the aggregate coverage policy remains unchanged. Fixed numerical tolerances in candle rules/range-position display were not redesigned; full price-unit invariance is not claimed.

No database migration/history repair or automatic execution added. Back up state, extract fresh without shared writable scanner state, and perform frozen old/new replay plus Windows/MT5 broker shadow validation before enhancements.
