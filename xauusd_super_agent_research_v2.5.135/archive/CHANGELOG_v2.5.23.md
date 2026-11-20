# v2.5.23 — UTC semantic identity and atomic candle revisions

Baseline v2.5.22. Maintenance only; no strategy or order-execution enhancement.

- Canonicalize new signal identity to an aware UTC instant at microsecond precision;
  serialize a versioned structured tuple rather than delimiter-concatenated strings.
- Resolve existing semantic identities inside BEGIN IMMEDIATE. Retain a single legacy
  signal ID, including non-UTC aliases, rather than retagging trade/outbox foreign keys.
- Reject ambiguous legacy duplicates, corrupt/naive/submicrosecond identity timestamps
  and conflicting canonical IDs without guessing, merging or overwriting history.
- Apply the same semantic-time lookup to candles. Equivalent timezone aliases reuse
  one candle ID and retain its logic foreign keys.
- Replace corrected OHLCV, close time, derived features and complete evaluation set
  atomically. Remove obsolete logic rows. Identical observations/reordered evaluations
  are no-ops rather than overwriting metadata or adding duplicate revision evidence.
- Queue candle_revision before/after/logic evidence in the correction transaction.
  Audit-enqueue failure rolls back both candle and logic changes.
- Validate candle timestamp order/awareness/precision, supported timeframe, runtime
  symbol, OHLCV numeric types and complete evaluation names/booleans/scores/reasons.
- Add nonunique semantic lookup indexes; table schema version remains 3.
- Preserve earlier live quote/transaction gates, pending re-decision behavior, admitted
  signal immutability and idempotent audit recovery.

Validation: 616/616 source/package tests, including 40 new regressions. Four independent
processes with timezone aliases produce one signal/trade; candle aliases/concurrent
writes, legacy-ID preservation, microsecond distinctions and DST folds covered.

Use record_signal's returned ID, not a recomputed candidate for a legacy record.
Do not mix old/new writers or silently merge preexisting duplicate history. No
retroactive reconstruction, broker calendar certification or performance guarantee.
