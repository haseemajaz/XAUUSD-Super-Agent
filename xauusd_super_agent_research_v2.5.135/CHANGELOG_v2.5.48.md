# Changelog — v2.5.48

Maintenance-only final excursion validation and evidence-preserving ERROR closure.

- WIN/LOSS/EXPIRED closures reject corrupt stored MFE/MAE instead of silently repairing negatives or carrying text/nonfinite values into normal outcome records.
- Explicit ERROR closure can complete even with corrupt peaks. Original invalid SQLite columns are retained as source evidence; affected audit metrics are JSON null and flagged INVALID_STORED with field/type metadata, not invented zeros.
- Valid peaks still merge with supplied final extrema. Legacy NULL-as-zero behavior remains. Invalid incoming extrema are rejected even for ERROR requests.
- Monitoring and trade-checker stored-peak validation share the same native finite nonnegative numeric rule, including Python-parseable but invalid SQLite TEXT values.
- Closure, quote watermark and sanitized outbox packet retain their existing owned transaction. Outbox/commit failure never yields a successful acknowledgement.
- Added 24 regressions covering corruption, explicit error reporting, retained evidence, rollback/replay, early/late commit, quote fences and strict hash-chained audit delivery.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, threshold, dependency or execution added. Existing quarantine, atomic monitoring, custom-adapter and hard-link backup requirements remain. Shared live-MT5 SDK backtesting stays disabled.

Operational note: raw ERROR rows intentionally retain invalid excursion evidence and are not automatically safe for whole-row JSON export or performance aggregation. Consumers must respect ERROR status and sanitized audit integrity metadata. This is not automatic historical repair or proof of original source authenticity. Stop all launchers and preserve coordinated runtime data before upgrading. Native Windows/Tk/MT5, sustained concurrency and coordinated recovery validation remain enhancement gates.
