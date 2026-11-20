# v2.5.89 — cleanup and optional-publication stabilization

- Preserve original operation exception identity when atomic JSON/text/byte temporary-file cleanup or tracker legacy-backup cleanup also fails. Attach best-effort secondary notes. Cleanup-only errors remain errors.
- Attempt all four SQLite backup temporary artifact suffixes even when removal, warning delivery or diagnostic formatting fails. Preserve active copy/publication errors; defer cleanup-only interrupts until all suffixes are attempted. Ordinary optional warning failures no longer misreport a validated published backup as failed.
- Compatibility-mirror and backup-retention warnings are explicitly best-effort for ordinary formatting/logging errors, without suppressing cancellation/exit requests or mandatory write/backup errors. Export results retain their warnings list.
- Add 45 regression/control methods and an independent 266-case fault matrix in the evidence bundle.
- No enhancements, strategy/risk-limit changes, schema migrations, dependency-requirement changes, historical-file rewrites or live-order integration.
