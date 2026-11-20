# v2.5.31 — External context and calendar maintenance

- Require aware/nonmissing/microsecond-representable macro timestamps; refuse duplicate headers/observation instants, missing/extra columns and malformed quoted CSV records.
- Anchor relative macro-source paths to the installed project; remove silent skipping/fallback for structurally invalid records.
- Normalize valid direct numeric text before macro arithmetic; reject boolean context/Close values and datetime/timedelta Close-as-price conversion.
- Add explicit macro as_of/max_age evaluation and suppress direct stale/future context. Add context_status/evaluated_utc diagnostics; retain real generated_utc processing time.
- Handle expected optional source parse/read failures as technical-only packets with INVALID status/warnings; do not swallow unexpected programming exceptions. News failure policy remains separate.
- Bind supplied calendar coverage metadata to CSV SHA-256 as strictly as sidecars; reject conflicts and malformed quoted records.
- Reject boolean/unsupported-duration news windows and avoid datetime boundary overflow in coverage/event checks. Missing files cannot be marked available by a keyword.
- Add 46 regressions; update historical macro fixtures to explicit evaluation time. Build 2.5.31; DB schemas stay 4/3/3.
- No strategy, dependency or automatic order execution added. Missing/stale news default permissiveness and live MT5 backtest restriction remain unchanged.
