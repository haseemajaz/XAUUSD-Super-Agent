# Changelog — v2.5.86

Corrective audit release; no enhancements or trading-policy changes.

- Retain every active operational-warning reservation so a failed overlapping shorter/zero-interval call cannot erase an older pending attempt.
- Normalize audit JSON parser RecursionError through the existing line-numbered ValueError path; preserve report warning recovery and fail-closed append behavior without rewriting evidence.
- Add 24 regression/control methods. Require 3,139-test passes on source, clean stage and exact final ZIP extraction; 4,172 unchanged prior cases and 264 new recovery-reference matches.

See DEEP_AUDIT_REPORT_v2.5.86.md and the companion evidence bundle for scope, actual validation and limitations. Back up data and extract fresh. Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates; enhancements remain paused.
