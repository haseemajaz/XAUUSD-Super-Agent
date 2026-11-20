# v2.5.66 — Scoped live readiness and conservative research cache binding

Maintenance release; no additional strategy or order-execution capability.

## Corrections
- Fast live checks always validate nonempty unique OHLC structure, aware/finite/unique/chronological indexes, supported labels and minimum timeframe spacing. They no longer skip these checks along with content validation.
- Explicit requirements must be nonempty unique supported lists/tuples; only None means no additional requirement list. The validation flag must be a genuine bool. Readiness output now states contents_validated and validation_scope.
- Full validation normalizes detached finite positive OHLC and optional finite nonnegative Volume, rejects malformed scalar types/geometry and preserves UTC nanosecond indexes. Fast mode deliberately does not recheck price/volume values.
- Nominal forming/stale decisions compare Timedeltas directly, so one nanosecond beyond the age limit cannot pass through total_seconds truncation. Existing nominal windows and D1/W1 one-hour spacing tolerance are unchanged.
- Research identity v2 uses direct SHA-256 over explicit canonical float64 candle columns and UTC nanosecond index bytes, rather than hashing pandas 64-bit row hashes. Known nonempty frames are required; numeric text/column order/timezone equivalents normalize consistently.
- Builders receive owned canonical OHLC[V] inputs in sorted timeframe order. Canonical source mutations are rejected after calculation, nested report output is detached, reserved source_frames/cache_binding fields cannot be supplied by builders, and new reports must be finite JSON mappings.
- Cache reuse additionally requires the same process-local callable token, explicit cache-context digest and unchanged report digest. Protocol shape/version/policy must match. Changed payloads, builders, contexts, legacy identity or old-process tokens rebuild rather than silently reuse.

## Compatibility and limitations
Readiness status remains READY for the selected validation scope, not full trade approval. validate_contents=False still requires prior trusted value validation; telemetry makes this visible. Historical research remains wall-clock independent. Nominal session-gap/DST/calendar assumptions were not redesigned.

Identity v2 and cache-binding schema 1 are research metadata changes, not database migrations. Prior cached reports are rebuilt. Process-local tokens deliberately cause a miss after restart; token-registry eviction can also cause conservative misses. Registry retention is bounded to 128 callables.

Changing parameters, broker-dependent settings or other relevant configuration must be passed through cache_context or cause a new builder/cache reset. Same-callable mutable ambient state is not automatically fingerprinted. Builders now receive only canonical OHLC and optional Volume, without extra columns/attrs or source index name/frequency metadata; raw source dtypes/metadata are not attested.

An unchanged cache hit still returns the same report object for existing save-on-change integration. Treat it as immutable: checksums protect the next lookup, not arbitrary mutation after return. Hashes are not signatures/authentication; a caller can fabricate/recompute data. Captures are not atomic against concurrent source mutation.

Thresholds, strategies, risk sizing and database schemas are unchanged. Back up state, extract fresh without shared writable scanner state, compare frozen old/new snapshots and perform native Windows/MT5 broker shadow validation before enhancements.
