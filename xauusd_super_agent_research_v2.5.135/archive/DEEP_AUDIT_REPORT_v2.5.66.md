# Pre-enhancement audit — v2.5.66

## Scope and baseline
This pass audits live_readiness.py: nominal candle age/spacing, validation-scope declarations, canonical input identity, owned research-builder inputs and cache reuse. It is not broker integration, a trading strategy enhancement or a whole-program bug-free/profitability certification.

Baseline v2.5.65 archive SHA-256: `8f07b8ba64a5bf8fbd8abd7fcae3f935c50972b0077d5752a64f8947b5c251a3`.
CRC, exact archive membership, all 428 manifest hashes and corresponding working payloads were verified before isolated work. The preceding delivered baseline suite passed 2,214 tests.

## Reproduced findings
| Finding | Evidence/mechanism | Correction |
| --- | --- | --- |
| Fast readiness bypasses index integrity | Duplicate final timestamps reported READY with validate_contents=False | Structural/index/minimum-spacing validation always runs |
| Invalid requirement/flag contracts | Empty or duplicate requirements accepted; falsy non-bool flag skips content checks | Explicit supported unique lists/tuples and genuine bool flag |
| Stale boundary truncation | A timestamp one nanosecond beyond the M5 stale limit could pass | Compare exact elapsed Timedelta against limit |
| Mutable cached body reused | Changing cached answer to 999 still returned it on identical frame identity | Verify current finite JSON report digest before reuse |
| Different builders reuse the wrong report | Replacing the callable on identical frames retained the first answer | Process-local callable token plus explicit context digest |
| Builder mutation breaks lineage | Builder changed caller Close to 100.3 while output retained the pre-mutation hash | Owned canonical inputs and post-build canonical identity check |
| Report aliasing/reserved-field gaps | Nested output shared caller-owned objects; arbitrary iterable/nonfinite output was accepted | Detached finite JSON mapping and protected lineage/cache fields |

The prior SHA envelope consumed non-cryptographic 64-bit pandas row hashes. The new identity directly hashes canonical numerical candle/index bytes. A targeted monkeypatch regression demonstrates independence from that intermediate row-hash function; no real-world collision attack or broker exploit is claimed.

## Current contracts
- Full validation verifies canonical OHLC[V] values and geometry, supported labels, unique ordered aware indexes, nominal age and minimum spacing.
- Fast validation skips OHLCV values by design but verifies structure/index/spacing/age and declares its limited scope. READY is not a blanket data-quality or trading approval claim.
- Identity v2 binds the same canonical float64 OHLC[V] representation supplied to the trusted builder in sorted timeframe order, plus UTC nanosecond index bytes and explicit envelope shape/labels. It does not attest original integer/text dtypes, extra columns/attrs, source index name/frequency metadata or data provenance.
- Cache-binding schema 1 covers same process-local callable/context and report-body checksum. Exact protocol shape/version/policy are checked. Token storage retains at most 128 callables and uses locking; misses after restart/eviction are intentional.
- Unchanged valid cache hits retain report-object identity for existing persistence integration. Fresh builder reports and inputs are detached; canonical mutations are rejected. This is not a trace of every read or transient mutation inside the callback.

## Regression evidence
40 new methods cover requirements/flags, fast-path structure/index/spacing, content-validation telemetry, invalid scalar values, nanosecond boundaries, canonical identity, pandas-row-hash independence, input ownership, report aliasing, changed builders/contexts/payloads, protocol corruption, finite JSON and reserved fields. The protocol regression also checks checksum, boolean schema version and false authentication-policy mutation.
Baseline new tests: 23 failures, 7 errors, 10 passes. These overlapping cases and newly introduced API contracts are not 30 independently counted production bugs. Patched focused methods pass all 40. Full suite comprises 2,214 retained tests plus 40 new tests. Prior assertions/fixtures are retained; three existing files only update expected build identity.

See VALIDATION_REPORT_v2.5.66.txt for source/stage/final archive, syntax and manifest verification.

## Remaining risks and gates
1. No native Windows/MT5 broker, demo execution, reconnect, rollover/DST or long process soak was run. Frozen old/new research/readiness replay and intended-broker shadow validation remain required.
2. Nominal UTC interval closure is not a broker calendar. Session gaps remain allowed; minimum spacing is not exact cadence/gap completeness or proof that a broker candle is finalized. D1/W1 one-hour shortening allowance and existing stale-age windows are unchanged.
3. Fast mode does not verify price/volume content or prove it stayed unchanged after prior validation. Data/quote/account qualification elsewhere in the application remains required.
4. Canonical capture is not atomic against concurrent writes to original columns/indexes. Cache hits return the existing mutable report; callers must treat cached payloads as immutable and serialize their own access. Registry locking is not a global market-data/cache lock.
5. Checksums are not authenticated evidence. A caller can fabricate data/recompute hashes, and a trusted callback can ignore its supplied frames, transiently mutate/restore values or use ambient state. Canonical post-build checks do not prove all internal reads.
6. Parameters/configuration affecting results must be represented in cache_context, a new callable or an explicit reset. Same-callable global/closure-state changes are not detected automatically. Broker/server/symbol identity is not part of OHLC identity unless the relevant context is supplied.
7. Legacy caches and old-process tokens rebuild; first-cycle latency and cache performance need native operational validation. Extra source columns/attrs are intentionally excluded from supported builder input, and arbitrary raw numeric-type precision is not promised beyond canonical float64 semantics.
8. Historical research remains wall-clock independent; content identity alone is not current/live readiness. Dataset quality, predictive value, friction assumptions and valid position sizing remain separate gates.

Web/paper/tracker schemas 4/3/3, OHLC manifest 1 and Monte Carlo 1 remain unchanged; research identity is now v2 and cache-binding metadata schema 1. No database migration, history repair, strategy variant or execution call added. Static direct order_send checks are scoped, not proof against every dynamic path.

Keep enhancements paused pending replay and broker shadow evidence. Back up state and test a fresh extraction without multiple processes sharing writable scanner data.
