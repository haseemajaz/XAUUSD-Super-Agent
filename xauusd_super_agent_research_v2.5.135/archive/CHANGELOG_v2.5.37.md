# v2.5.37 — Strict configuration fingerprints and detached provenance

Maintenance only. No strategy, application dependency or automatic execution added.

- Configuration fingerprints require native finite JSON mappings with string keys. Arbitrary object/default-string conversion, tuples, nonstring keys, nonfinite numbers, numpy/custom scalar types and cycles are refused. Normalize intended values explicitly before calling; do not hide unknown objects behind str().
- Valid native finite JSON configurations retain their historical canonical bytes and fingerprints. Boolean, integer, float and string representations remain deliberately distinct; dictionary insertion order does not affect hashes.
- Provenance captures a deep detached copy of configuration and context. Later caller mutations cannot change recorded configuration while leaving its hash stale. Returned packets themselves remain mutable and must not be edited after capture.
- Context cannot overwrite build_version, generated_utc, configuration_sha256 or runtime. Both configuration and context are checked for strict JSON encodability and nonfinite values before persistence.
- Offline research CLI configuration now includes base/scan timeframes, experimental inclusion, calendar-request status and mode. Active walk-forward fold lengths, validation fraction, support/trial counts, candidate thresholds, probability floor and familywise alpha are hashed and forwarded from the same recorded control mapping.
- Inactive walk-forward controls do not affect single-run fingerprints. Output paths and source file bytes are not configuration controls; separate source-frame hashes remain in provenance.

## Compatibility and limits

Research CLI fingerprints change because previously omitted controls are now represented. Preserve old reports and build labels; do not rewrite old hashes to make them match. Input source fingerprints are distinct from configuration fingerprints. A configuration hash alone is not a full experiment identity, authentication signature or proof of frozen out-of-sample evidence.

Native JSON means None, bool, int, finite float, str, list, and dict with str keys. Paths, datetimes, decimals, tuples, numpy scalars and custom classes require deliberate semantic normalization. No secret detection/redaction is provided: callers must not pass credentials or raw account identifiers. Concurrent mutation while constructing provenance is not certified; freeze inputs at the caller boundary.

Existing source metadata, calendar completeness/vintages, software/dependency versions, source order and experimental decisions still require evidence and lineage review. Database schemas remain web/paper/tracker 4/3/3, OHLC manifest 1. Stop launchers and preserve/back up complete coordinated histories/audit/risk/ownership state before upgrade. Windows/MT5 shadow validation, full soak and forced-shutdown/WAL recovery remain enhancement gates. Shared live-MT5 SDK backtesting stays disabled.
