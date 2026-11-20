# v2.5.87 — serialization integrity stabilization

- Audit writes now capture their existing JSON/default=str representation once, then use that detached representation for idempotency comparison, canonical hashing and stored records. Nested numeric keys no longer cause numeric-versus-text key ordering to produce an unverifiable hash. Stateful text conversion is not repeated during hashing and writing.
- Research snapshot sealing now captures the stored JSON representation before hashing and returns detached nested data. Numeric-key normalization and later caller mutation can no longer invalidate an otherwise valid sealed export.
- Added 36 regression/control methods and an independently checked 256-case serialization matrix in the accompanying evidence.
- Canonical hashes for ordinary native JSON input remain unchanged; existing files are not rewritten or repaired. Default=str audit conversion is preserved; research exports still reject arbitrary objects and nonfinite data.
- No enhancements, strategy changes, risk-limit changes, schema changes, migrations, dependency requirement changes or live-order integration.
