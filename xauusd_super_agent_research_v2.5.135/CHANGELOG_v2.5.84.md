# v2.5.84 — advisory sizing intermediate-range corrections

- Recover a finite positive risk budget when dividing a tiny configured percentage by 100 underflows before multiplication by equity.
- Recover finite per-lot risk when stop_distance/tick_size overflows before multiplication by tick value.
- Apply a valid finite broker volume cap to an exact positive quotient when the uncapped raw-lot float overflows; preserve the existing decimal lot-grid rounding policy.
- Recover a representable risk percentage when actual_risk/equity underflows before multiplication by 100.
- Fallbacks use exact native binary64 operands only when the existing calculation is nonpositive or nonfinite. Ordinary finite calculations retain their old path. True final overflow/underflow, unreportable final percentages, invalid inputs, daily-loss limits, broker constraints and over-budget results remain blocked.
- 35 new regression/control methods; 3,081 tests pass on source, clean stage and exact final ZIP extraction. Retained tests change only in three build-version expectations.
- 3,717 prior frozen comparisons remain identical. Another 288 sizing cases match an independent Decimal oracle: 128 previously blocked valid plans are recovered, eight still-blocked cases reach a more precise final-range refusal, 152 outputs remain identical, and 128 ordinary cases do not change. All pre-established temporary risk anchors remain unchanged.
- No enhancement, dependency, strategy tuning, risk-setting, schema, live-order or stored-history change. Authentic broker replay and Windows/MT5 shadow acceptance remain open gates before enhancements.
