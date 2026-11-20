# Deep audit — v2.5.37

## Scope

Traced build_info.configuration_fingerprint/provenance and callers in offline research, tick replay, legacy backtesting, analysis exports, demo evidence and server reporting. This is a bounded metadata/reproducibility audit, not a strategy optimization or native-broker certification.

## Confirmed defects

1. `default=str` silently collapsed semantically different unsupported objects and strings into identical canonical JSON. Numeric/nonstring mapping keys could likewise become textual keys. Strict native JSON trees now require explicit semantic normalization; tuples/custom/numpy objects are not guessed.
2. NaN/Infinity were hashable through permissive JSON, contrary to finite research evidence requirements. Both configuration and extra context now fail before publication on nonfinite or unencodable values.
3. Provenance retained the caller's mutable configuration/context objects. Later mutations could contradict the recorded configuration SHA. Deep detached snapshots now supply both returned values and the hash computation. Shared acyclic references copy cleanly; cycles/deep unsupported nesting fail explicitly.
4. Context expansion could overwrite build identity, generation time, fingerprint and runtime. Reserved core fields now reject collision rather than silently winning precedence. Python already prevents a duplicate configuration argument; the boundary is explicit for all available context overrides.
5. Offline CLI recorded timeframe/mode/calendar status only as context and omitted experimental/fold-selection controls from the configuration hash. Base/scan timeframes, experimental inclusion, calendar-request status and active walk-forward controls now enter configuration. The same mapping is passed to run_walk_forward, preserving existing candidate/probability/alpha defaults rather than changing research policy. Inactive fold controls remain outside single-run identity.

## Tests and evidence

22 new regression methods cover object/string and tuple/list collisions, nonstring keys, native JSON/hash compatibility, distinct JSON scalar types, invalid/deep/cyclic inputs, reserved overrides, configuration/context detachment, genuine CLI fingerprints for experimental/timeframe/fold controls, inactive settings and exact forwarding of recorded controls. On v2.5.36 this suite produced 41 assertion failures and 2 errors across subcases; these are test outcomes, not 43 independently counted software bugs. Some cases define newly stricter contracts or new metadata fields.

All 1,159 source regression tests passed. Existing version assertions were advanced to 2.5.37 without weakening their integrity checks. Final syntax/staging/archive results are recorded in VALIDATION_REPORT_v2.5.37.txt and release QA. Existing native-valid configuration fingerprints remain byte-compatible; offline research CLI hashes intentionally change because their configuration content is now more complete.

## Remaining limitations and upgrade

A config SHA is not a signed source artifact or complete experiment ID. It does not bind input files, calendar contents/publication vintages, all dependencies, source completeness or statistical trial history. Source frame hashes remain separately recorded. Calendar request status is hashed, not a claim that calendar evidence is complete or authentic. Other caller-specific configuration coverage is not certified as exhaustive by this pass.

Provenance is a plain mutable returned mapping; consumers must not edit it and expect its old digest to remain valid. Concurrent caller writes during capture and malicious custom mappings are not supported. No automatic secret redaction is provided; normalization must be deliberate and credential-free. No arbitrary-precision, full performance, filesystem security or crash-recovery claim is made.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. Historical reports/hashes must be preserved rather than rewritten. Stop all launchers; preserve and back up the complete coordinated histories/audit/risk/ownership set. Live shared-MT5 SDK backtests remain disabled. Intended Windows/Python/Tk/MT5 startup/reconnect/stale-feed/spread/rollover/DST validation, frozen demo-fill comparisons, concurrent soak and forced-kill/WAL/backup recovery remain prerequisites before enhancements. No automatic execution, strategy expansion, profitability conclusion or claim that all possible bugs are removed.
