# Changelog — v2.5.14

## Admission and portfolio integrity

- Every `open_paper_trade` now performs a fresh portfolio evaluation and trade
  insertion in one SQLite `BEGIN IMMEDIATE` transaction.
- The scanner passes its configured portfolio guard; omitted guards use defaults.
  Guards belonging to another ledger connection are rejected.
- `admit_paper_trade` returns the exact final context captured inside the
  transaction. The compatibility opener still returns a trade ID or None.
- Approved plans are snapshotted in reserved `ledger_plan` context and matched
  at open time: symbol, side, entry, stop, target, lots, risk amount, risk percent.
- Zero/boolean risk inputs are rejected. Legacy unbound pending approvals block
  opening until explicitly re-recorded; existing trades are not rewritten.
- Portfolio windows/order/session counts use normalized UTC instants. Invalid,
  future, unparseable, missing-P&L, non-finite, zero-risk, or unknown-status ledger
  rows fail closed. Float configuration values are normalized after validation.
- Alerts now follow successful final admission, rather than preceding insertion.

## Evidence integrity

- Audit verification and verified reads share writer locks across threads/processes.
- Evidence reports consume one verified snapshot and return no rows on failure.
- Duplicate JSON object keys are rejected.
- An optional externally trusted head can be checked by `read_verified`.
- Forward-demo approval requires boolean True and honors any recorded portfolio,
  news, and final paper-admission decisions in outcomes and denominators.

## Calendar integrity

- Optional coverage metadata specifies source generation and full coverage limits.
- A sidecar CSV hash binds metadata to the exact CSV snapshot.
- Missing coverage, stale/future source time, and inadequate event-window coverage
  are explicitly unavailable. Required coverage always blocks these cases.
- Permissive unavailable-source policy still blocks explicitly known in-window events.
- Scanner reloads the calendar each scan; malformed updates stop the cycle rather
  than silently reusing the previous calendar.
- Strict coverage and missing-source fail-closed defaults remain off; explicit
  production policy is required. A fictional, stale example sidecar is included.

## Validation and compatibility

- 33 new tests; 308 total tests passed.
- Simultaneous two-process admission leaves only one 0.6%-risk trade under a
  1.0% limit, rather than the baseline's two trades / 1.2% combined risk.
- Forced-kill during admission rolls back an uncommitted signal-context change,
  preserves integrity, releases the lock, and permits later valid admission.
- Old pending signals lacking a plan snapshot must be re-decided, not grandfathered.
- Audit verified reads now require writable sidecar-lock access in the log directory.
- No schema version change, strategy expansion, or automatic order execution.
