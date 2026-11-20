# Deep audit — v2.5.86

## Outcome
Two related recovery bugs were reproduced against the verified v2.5.85 release and corrected: overlapping operational-warning reservation loss, and deep audit JSON escaping the report reader's error handling. No enhancements, dependencies, strategy/risk-setting changes, live-order integration, schemas, migrations or historical-file rewrites are included. The package remains research/paper software.

## 1. Overlapping warning failures erase an older reservation
### Reproduction
Keep a warning call pending from monotonic time 100. Start another call for the same key at 101 using interval zero (or a shorter positive interval); let the newer call raise OSError or KeyboardInterrupt. A normal 300-second warning at 110 should still see the older in-flight call. On v2.5.85 it emits, because the one-slot pending map replaced and then deleted that older reservation. The same loss can occur in a reentrant logging handler that catches a failed zero-interval nested call.

This is specifically a mixed-interval/overlapping-failure gap. Ordinary sequential calls and the usual same-interval suppression are not newly alleged to fail. An initial probe used a third interval of 1.5 seconds at time 102, when the older time-100 reservation had already expired for that caller; that was not a defect. The final saved probe uses a 300-second third interval and reproduces the actual premature emission.

### Correction
`operational_log` now retains each in-flight token/start time per key rather than a single latest pair. Admission compares the greatest active or successful start with the current caller's validated interval. Success and failure remove only the finishing token, deleting the key only after its final active reservation is released. Successful-start timestamps still never rewind. Logging remains outside the lock; exception propagation, numeric validation, distinct-key independence and explicit zero-interval permission remain unchanged.

There is no background retry, transport change, new timeout or exactly-once guarantee. Reservations remain until their calls return or raise; a hung logging handler is not repaired. Tracking is proportional to active overlapping calls. Success still means the logging call returned, not physical or durable delivery.

## 2. Deep audit JSON escapes report recovery
### Reproduction
A JSONL audit record containing an array nested to depth 10,000 or 20,000 raises RecursionError during JSON parsing in this environment. Audit verification, verified reads, construction and appends refuse the file, but with an exception outside their normal invalid-JSON ValueError family. `demo_report.load_jsonl` catches ValueError/OSError, so that parser error escapes instead of returning no rows plus a warning. A valid prefix followed by the unreadable record also crashes the report reader.

### Correction
`AuditLogger._read_unlocked` now includes RecursionError in its existing JSONDecodeError guard, raising its existing line-numbered ValueError with the parser exception as the cause. The report reader therefore returns an empty result and a warning, never partially accepted audit evidence. Appends and idempotent appends still refuse the unreadable existing chain. Stored bytes and trusted-head/hash-chain policies are unchanged. This is not an automatic audit repair, migration or bypass.

The patch normalizes parser-depth failures only. It does not introduce an explicit nesting/byte/line limit, catch MemoryError, replace JSON serialization, change payload type policy or normalize every possible resource failure. Audit hash formats and canonical serialization are unchanged. Depth-100 control data is handled by the existing hash-mismatch path; depth 4,000 was already handled in the reproduction environment and is not claimed as a new correction. Parser limits are runtime-dependent.

## Verification
- Baseline ZIP SHA-256: e131f37032d9248a14e9e0b0833438cfe78f93e5aabade284815303c1b63ef33. CRC, exact membership and all 512 manifest payload hashes verified before modification. Prior evidence internal hashes also verified.
- 24 new regression/control methods. On unpatched v2.5.85: 15 nonpassing methods, 9 passing controls, no skips; 7 failure entries and 8 error entries. These are not 15 distinct production bugs. Patched targeted run: 24 passed.
- Full-suite delivery gates: 3,139 tests on source, clean stage and fresh extraction of the exact final ZIP. This is 3,115 retained executed tests plus 24 new methods. Actual run logs and timing are retained in the evidence bundle; packaging is conditional on all gates passing.
- All 4,172 prior frozen cases must remain identical across baseline, worktree and stage: the previous 4,005 detector/execution/calibration/tick/walk/artifact/simulation/calendar/portfolio/native/boundary/sizing comparisons plus the previous 167 diagnostic/state cases. Intentional refusals are included, not counted as successful trading plans. The 288 sizing cases also match the existing independent high-precision Decimal reference on each root.
- New recovery matrix: 264 cases match independent contracts on worktree and stage; baseline matches 208/264. There are 56 intended changes: 32 overlap schedules and 24 deep-audit scenarios. The remaining 208 cases are unchanged.
- Recovery matrix composition: 128 deterministic overlap schedules (prior success present/absent, zero/short positive intervals, one/three overlapping calls, successful/failed newer calls, successful/failed older calls, long/short third intervals, OSError/KeyboardInterrupt); 64 valid two-record audit chains with independent canonical hash/reference records, idempotency and report checks; 24 deep-audit and 48 ordinary malformed-audit cases across verify/read/construct/append/idempotent-append/report paths, with and without a valid prefix. All audit files retain their bytes through refused reads/appends; valid idempotent retries retain theirs too. Thread events and bounded waits avoid sleep-based scheduling.
- Static gates: 198 Python files parse; seven JavaScript syntax checks pass; no direct order_send call found. These checks are not comprehensive security certification.
- All retained test files remain byte-identical except three build-version expectation updates. Retained method and assertion-site counts are preserved; see source_change_inventory.json for actual counts. The new regression file is an unlisted baseline probe, not a baseline-release payload.
- Final ZIP contains 516 payloads and its self-excluding manifest: 517 members. The release is staged only from the prior manifest plus four intentional additions (new tests, changelog, audit and validation documents). Post-suite hashes must match on worktree, stage and final extraction, and the prior 512 baseline payloads must remain unchanged.

## Related paths reviewed and residual limits
The preceding risk-state parser fix remains untouched. Existing strict HTTP, research-snapshot and backtest-artifact readers already normalize parser recursion failures; no duplicate correction was added. Adjacent calendar, market-snapshot, calibration and tracker readers were inspected, but this release does not certify every parser or normalize all of their exception contracts. No evidence justified changing strategy calculations, loss thresholds, trade admission or historical evidence.

Local environment: Linux, Python 3.13.14; pandas 3.0.6, NumPy 2.5.3, SciPy 1.18.1, Flask 3.1.3, Flask-CORS 6.0.5, Werkzeug 3.1.9. No dependency changes. Concurrency checks use mock logging, not real disk/network handlers. Audit integrity hashes detect byte/content inconsistency relative to their inputs; they are not authenticity signatures or proof that a recorded trade happened.

## Release decision
Enhancements remain paused. Back up runtime data and extract into a fresh directory rather than overlaying a running installation. Investigate unreadable saved state or audit evidence explicitly; do not delete it or reset risk anchors as a workaround. Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates. Passing these bounded tests does not establish broker fills, profitability, live-trading safety, complete security or universal absence of bugs.
