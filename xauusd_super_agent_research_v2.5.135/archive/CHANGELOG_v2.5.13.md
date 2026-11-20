# Changelog — v2.5.13

## Maintenance fixes

- Validate complete bid/ask quotes before any paper-trade state mutation.
- Reject stale/future/naive broker quote timestamps; ignore pre-opening quotes.
- Validate stored opening timestamps before stop/target decisions.
- Share broker-tick validation across MT5 symbol resolution and tick retrieval.
- Bind paper opens to persisted signal identity and plan-declared symbol/side.
- Honor persisted portfolio blocks at paper-open time.
- Validate portfolio approval as a boolean and fail closed on non-finite totals.
- Isolate portfolio query snapshots from same-connection ledger threads.
- Preserve generator-based news events; normalize event/filter labels.
- Reject malformed calendar headers, missing fields, and naive CSV timestamps.
- Wire optional missing-calendar fail-closed behavior into scanner configuration.
- Validate audit JSON root type and safely append after a missing final newline.
- Block risk plans on corrupt/unreadable existing daily-risk state, preserving evidence.
- Restore prior in-memory anchor when daily-risk persistence fails, forcing retry.

## Compatibility and operational notes

- News CSV timestamps must now include `Z` or an explicit UTC offset.
- `news_fail_closed_if_unavailable` defaults to `False` to preserve deployment behavior;
  set it to `True` if missing news data must prohibit new signals.
- Paper checker quote maximum age defaults to 30 seconds; future tolerance is 1 second.
- Untimestamped quotes remain supported for synthetic callers; the live scanner
  explicitly requires the broker timestamp.
- Legacy naive *stored opening timestamps* retain the previous UTC interpretation.
- Non-finite portfolio totals serialize as `null`, not invented zero risk/P&L.
- Corrupt existing daily-risk state now blocks approval. Restore a verified state
  or reconstruct an authorized day-start anchor, then restart the manager; do not
  delete evidence merely to clear the gate.
- 25 new tests; 275 tests total passed. The earlier permissive-anchor test was
  intentionally changed to require fail-closed behavior.
- No strategy expansion or automatic execution added.
