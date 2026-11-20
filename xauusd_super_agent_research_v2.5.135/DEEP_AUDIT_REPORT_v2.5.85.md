# Deep audit — v2.5.85

## Outcome and scope
Three corrective areas were reproduced against the verified v2.5.84 release and patched: operational-warning input validation, failed-warning cooldown recovery, and deeply nested saved-risk-state parsing. No enhancement, dependency, trading strategy, risk-setting, database schema, live-order integration, migration or stored-history rewrite is included. This is research/paper software, not live execution approval.

## Confirmed findings and corrections

### 1. Operational-warning interval and key validation
Previously infinite intervals could suppress subsequent warnings indefinitely; NaN and negative intervals could repeatedly emit warnings. Boolean intervals were treated as numbers. Text intervals could emit once and then raise TypeError on a subsequent comparison. Malformed keys could be accepted or raise an incidental hash error.

`operational_log.warn_rate_limited` now validates a nonempty textual key and uses the existing finite-number validator for a finite, nonnegative interval before reading the clock, reserving state or calling logging. Numeric text, Decimal, Fraction and supported NumPy real scalars normalize consistently. Booleans, arrays, complex, temporal, missing, nonfinite, unrepresentable and malformed values fail with ValueError without consuming state. Zero remains explicitly valid and means emit every call. Keys are validated but not stripped or merged; messages pass unchanged to logging.

### 2. Failed logging no longer consumes a cooldown
Previously the last-emitted timestamp was written before the logging call. A raised OSError or interrupt therefore suppressed the immediate retry even though the call had failed.

A token-owned in-flight reservation now provides positive-interval concurrent suppression. Logging remains outside the lock to permit reentrant handlers. Only successful logging-call returns commit a last-success timestamp; failures clear only their own reservation and propagate the original exception. Maximum successful start timestamps prevent out-of-order completion from rewinding the cooldown. Zero-interval concurrent calls remain permitted. Deterministic regression tests cover same-key contention, reentrant same/different keys, overlapping success/failure completion and interrupt cleanup.

This verifies the logging-call boundary, not physical or durable delivery. A handler can internally swallow an error or partially write before raising. No exactly-once, durable-audit or remote transport guarantee is asserted. There is no new retry loop or logging transport.

### 3. Deep saved-state JSON fails closed instead of escaping
Sufficiently deep JSON caused RecursionError during construction, planning reload or identity adoption. The existing load guard omitted that parser failure.

`RiskManager._load_state` now includes RecursionError in its existing guarded read failures. The in-memory anchor becomes unavailable, the existing state-error path blocks planning, identity binding refuses with ValueError, and the original file bytes remain untouched. There is no reset to current equity or automatic repair. Existing missing-owned-anchor, ownership and daily-loss rules remain intact, as do v2.5.84 advisory sizing corrections.

No explicit nesting limit, parser replacement, MemoryError catch or general resource-exhaustion defense was added. In this environment depth 100 and 4,000 control inputs parse; depths 10,000 and 20,000 reproduce the prior escape. The initial depth-2,000 probe was already guarded on the baseline and is retained only as investigation provenance, not evidence of a defect.

## Verification and interpretation
- Baseline archive SHA-256: 196724ad532f831512c83803b0ff0a70b5501bf12cdb8c4f8f8bf36b8ca901e8. CRC, exact membership and all 508 manifest payload hashes verified before editing.
- 34 new regression/control test methods; 21 nonpassing methods and 13 passing controls on v2.5.84, with no skips. Subtests produced 20 failure entries and 7 error entries; those entries are not separate production bugs.
- Full suite: 3,115 tests, comprising 3,081 retained executed tests plus 34 new methods. Release gates require successful runs on the worktree, clean staged tree and fresh extraction of the exact final ZIP. Raw logs and final archive integrity are in the companion evidence bundle.
- All 4,005 frozen prior comparison cases must remain identical across baseline, worktree and stage. This includes 288 sizing cases independently checked against a high-precision Decimal reference. Matrices include intentional refusals: comparison counts are not counts of successful trade plans. The original simulation family includes 149 successes and one expected ValueError.
- A new 167-case diagnostic/state matrix matches an independent sequential contract reference after correction: 128 ordinary schedules, 16 invalid settings/keys, 8 failed-delivery retries, 3 numeric-text adapter sequences and 12 saved-state scenarios. Baseline matches 134/167; 33 intentional changes comprise 16 invalid inputs, 8 retries, 3 adapter sequences and 6 deep-state cases. The 128 ordinary schedules and 6 shallow-state cases remain identical. All saved-state files retain their bytes.
- Concurrent behavior is covered by deterministic event-controlled regression tests, not by the sequential matrix. Mock logging does not attest disk, email or broker delivery.
- Static gates: 197 Python files parse and seven JavaScript checks pass; no direct order_send call found. Static parsing and a textual API-call check are not comprehensive security analysis.
- All retained test files must remain byte-identical except three build-version expectation updates. Existing test-method and assertion counts are preserved. Packaging uses the previous manifest plus exactly four intentional new files: one regression file and three release documents. New release: 512 payloads plus its self-excluding manifest, 513 ZIP members.

## Additional review and limits
Related warning callers and saved-state ownership/reload paths were checked; health-readiness, news, backup, calibration and drift paths were also inspected. A bounded 200,000-case daily-loss/default-2% comparison found no mismatch; no speculative threshold change was made. This is bounded local evidence, not proof of correctness for all inputs, environments or integrations. Existing unmodified legacy span-EWM call sites are listed by static tooling and are not newly certified.

Linux Python 3.13.14; pandas 3.0.6, NumPy 2.5.3, SciPy 1.18.1, Flask 3.1.3, Flask-CORS 6.0.5, Werkzeug 3.1.9. No dependency changes. Operational logging now imports the already-used finite-number validator; no startup-latency guarantee is claimed.

## Release decision
Keep further enhancements paused. Back up runtime data and extract the release into a fresh directory; do not overlay a running installation. A quarantined saved-state file needs explicit operator investigation, not deletion or automatic anchor reset. Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates. Local tests do not establish broker fills, strategy profitability, security certification or a universally bug-free system.
