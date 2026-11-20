# Deep stabilization audit — v2.5.87

## Outcome and scope
Two related serialization-integrity paths were reproduced on the verified v2.5.86 attachment and fixed. This release remains research/paper software. Enhancements remain paused. The prior v2.5.86 warning-reservation and deep-audit-reader fixes were already present; they were retained, not claimed as new fixes.

## 1. Audit writes can create evidence they cannot verify
### Reproductions
- Write a nested mapping `{2: "two", 10: "ten"}` through `AuditLogger.write`. The old canonical serializer sorts numeric keys as 2,10, but JSON stores them as text. Verification re-sorts those text keys as "10","2", producing a different SHA-256. The append reports success but verification and the next append fail. Negative integers, some float keys, nested lists and tuples also reproduce this ordering gap. Not every numeric-key ordering fails.
- Supply an object whose `__str__` returns a different value each time. The old code converts it separately for the body comparison, hash and final stored record. A successful append can therefore contain a different value from the one hashed.
- Mutate nested caller data after pre-lock body capture but before append. The old implementation retains aliases and stores the later value, not the representation captured for idempotency. A deterministic lock-boundary hook demonstrates this without timing sleeps.

### Correction
Retain existing audit JSON/default=str conversion, parse that result into an owned JSON tree, and canonicalize the stored representation. Idempotency checks, hashing and writing all use this detached tree. Custom value conversion occurs once per occurrence in the initial serialization, not repeatedly for comparison/hash/storage. A shared object appearing in multiple positions may still be converted once at each occurrence; this is not a general object-identity serializer.

Native finite JSON canonical hashes are unchanged at a fixed timestamp and rule version. Numeric-key payloads retain the existing JSON conversion to text, but their new hashes now describe that stored representation. New JSON field ordering may differ without changing canonical hashes. Mixed incomparable key types retain their prior rejection. Conflicting delivery IDs still fail closed; matching retries do not alter bytes. Existing corrupt audit files remain refused, never silently reset or repaired.

## 2. Research-export sealing has the same key-ordering gap and shallow aliases
### Reproductions
A valid export whose research profile contains nested numeric keys can pass in-memory sealing but fail checksum verification after JSON round-trip. Separately, mutate a profile, analytics list or row list after `seal_snapshot` returns: the old shallow return changes the supposedly sealed packet and invalidates its checksum.

### Correction
Capture the existing JSON representation into owned nested containers before computing its checksum. Return that detached normalized packet. Canonical checksums for ordinary native JSON input are unchanged. Arbitrary objects, cycles and nonfinite values remain refused. No schema or timestamp policy is relaxed, and existing artifacts are not rewritten.

## Validation gates
Only deliver the release if the accompanying gate logs confirm all of these:
- Baseline archive SHA-256: `8ed0e1214c054092cb696d87e249db96f099ed011c3f99371b9284269ae7e63c`. CRC, exact archive membership, all 516 manifest payload hashes, and previous evidence internal hashes verified.
- Unchanged baseline: 3,139 tests passed.
- New regression/control methods: 36 total. Against v2.5.86, 18 methods are nonpassing (7 failure entries and 11 error entries), and 18 controls pass; no skips. These are not 18 independent production bugs. Patched: all 36 pass.
- Final patched source, manifest-only stage and fresh extraction of the exact delivery ZIP: 3,175 tests per run. Retained test files remain byte-identical except three explicit build-version expectation updates; no assertions are weakened.
- 4,436 retained frozen scenarios compare identically between baseline and final stage: the prior 4,172 detector/execution/calibration/tick/walk/artifact/simulation/calendar/portfolio/native/boundary/sizing/diagnostic cases plus the prior 264 recovery cases. This includes intended refusals, not 4,436 approved trading decisions. Diagnostic and recovery outputs also match their independent contract outputs; sizing matches the retained Decimal reference.
- New independent 256-case matrix: final source/stage/extracted code must match all reference results. Baseline matches 112; there are 144 intended changes: 40 numeric-key audit scenarios, 40 numeric-key export scenarios, 32 stateful-text audit scenarios and 32 caller-mutation export scenarios. The other 112 scenarios are unchanged. The 36-method tests additionally cover idempotency, native canonical-hash compatibility, conversion failures, nonfinite/cyclic input, existing corrupt files and byte preservation.
- Python AST parsing and JavaScript syntax checks, production diff inventory, no direct order_send call, and exact ZIP membership/payload hashes after testing. Static syntax/search gates are not a security certification.

The matrix reference initially invoked a stateful fixture before the production call; that harness side effect was corrected by evaluating the reference on an independent deep copy. Final reference files and scripts use the corrected isolation. The initial failed harness assertion is not evidence of a remaining software defect.

## Related paths reviewed; changes deliberately not made
Reviewed neighbouring checksum/serialization and recovery paths in build_info, research_snapshot, backtest_artifact, fib_fvg_tracker, trade_ledger, app_paths, data_manager, calibration, news_gate, analysis_export, risk_manager and operational_log. Build provenance already uses strict owned native JSON data. Tracker incoming geometry is normalized into owned fields; the durable ledger outbox serializes its payload before audit delivery. Those paths were not patched speculatively. Ordinary reader/refusal and publication tests remain in the retained suite.

The prior transcript's proposed geometry underflow checks were not reapplied: final rounding to zero is an established geometry-helper contract, and changing it would be a policy change rather than a demonstrated regression fix.

Residual parser-depth exception inconsistencies remain in some standalone adjacent readers (including calibration, calendar sidecars, market snapshot manifests and tracker state); they were inspected but not normalized across the application in this patch. They can refuse malformed data via runtime parser errors rather than a uniform domain exception. No claim is made that every parser/resource exhaustion path is recovered. No arbitrary limits, broad exception swallowing, fallback reset or automatic data repair was added.

## Limits and release decision
No exhaustive security, performance, broker-fill or profitability audit was performed. Snapshot capture is a serialization snapshot, not an atomic transaction over caller data being concurrently mutated during the initial encoder traversal. User-defined __str__ code may have side effects or raise; no general sandboxing is provided. Hashes are integrity checks relative to supplied data, not authenticity signatures or proof a trade happened. File append I/O failures can still require explicit evidence recovery; no exactly-once physical delivery or power-loss guarantee is introduced. Additional serialization/parsing costs were not production-benchmarked.

Local Linux/Python tests and mocked MT5 interfaces cannot substitute for authentic broker replay and native Windows/MT5 shadow acceptance. Those remain open gates before enhancements, and passing these bounded tests does not establish a bug-free or live-trading-safe system. Back up runtime data and extract into a fresh directory rather than overlaying a running installation. Preserve unreadable evidence for investigation; do not delete it or reset risk anchors as a workaround.
