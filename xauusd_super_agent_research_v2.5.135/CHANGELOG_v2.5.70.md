# v2.5.70 — peer moving-average and stored-evidence corrections

- MA/RSI price EMAs and candle-matrix EMA20/50 now reuse the existing stable first-seeded delta recurrence. Spans, weights and strategy thresholds are unchanged; tiny raw values can change.
- MA/RSI mature VWMA windows reuse exact-operand weighted price arithmetic. Opposite price/volume scales no longer erase a representable weighted mean. Unweighted SMA warm-up and genuine zero-volume fallback are preserved.
- Shared signed weighted means support WMA/HMA without normalized-weight drift. HMA extrapolation evaluates the complete 2*short-long expression before conversion, avoiding a spurious intermediate overflow; genuinely unrepresentable extrapolation raises ValueError.
- Tracker JSON parsing rejects finite-looking exponent literals that overflow binary64, including unknown nested metadata. Stored generation times are validated during recovery too.
- All mirrored events receive identity/geometry/time/state-transition validation, even without an audit sink. Original MIRROR snapshots are validated before audit promotion can replace their events/count.
- Tracker schema 3 and valid microsecond identity construction are unchanged. Existing corrupt evidence is rejected, not repaired, deleted, rekeyed or silently backfilled.
- 43 new regression/control methods. Two retained MA/RSI arithmetic-specific expected values now use an independent delta-recurrence reference, retaining exact equality; three other retained files update build identity only. No test method or assertion removed and no tolerance relaxed.
- No new strategy, live-order execution, dependency or feature. Real broker replay and native Windows/MT5 validation remain outstanding.

See DEEP_AUDIT_REPORT_v2.5.70.md, VALIDATION_REPORT_v2.5.70.txt and the release manifest. Back up state/audit files and extract into a fresh directory; do not merge a release over a running installation.
