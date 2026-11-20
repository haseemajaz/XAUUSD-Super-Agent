# Changelog — v2.5.85

Corrective audit release; no feature or trading-policy changes.

- Validate operational-warning keys and finite nonnegative intervals before clock, state or delivery side effects. Preserve zero interval and supported numeric adapters.
- Commit warning cooldowns only after a successful logging-call return; use token-owned in-flight reservations for concurrency and exception-safe retries.
- Guard RecursionError while loading deeply nested saved risk state; preserve file bytes and block planning/adoption rather than reset the anchor.
- Add 34 regression/control methods; require 3,115-test passes on source, clean stage and exact release-ZIP extraction, plus 4,005 unchanged prior comparisons and 167 new diagnostic/state reference matches.

See DEEP_AUDIT_REPORT_v2.5.85.md and companion evidence. Back up runtime data and extract fresh. Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates; enhancements remain paused.
