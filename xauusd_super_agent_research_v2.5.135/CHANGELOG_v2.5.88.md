# v2.5.88 — saved-data refusal stabilization

- Normalize actual JSON parser RecursionError to contextual ValueError in calibration files, market snapshot manifests, calendar metadata sidecars, tracker state, and standalone analysis-export sources. Preserve the parser exception as the cause; do not reset or rewrite unreadable inputs.
- Normalize malformed calibration model structures to ValueError without weakening mathematical/evidence validation or changing valid predictions.
- Bound calibration probabilities before math.isfinite's float conversion so out-of-range huge integer probabilities produce ValueError rather than OverflowError on prediction, save and load.
- Refuse an explicitly present non-object calendar metadata sidecar, including JSON null; preserve the existing policy for genuinely absent sidecars.
- Normalize analysis-export in-memory serialization/rendering depth failures before creating destination output.
- Add 48 regression/control methods and accompanying independent 192-case reader/probability matrix.
- No enhancements, strategy changes, risk-limit changes, dependency-requirement changes, schema migration, historical-file rewrite or live-order capability.
