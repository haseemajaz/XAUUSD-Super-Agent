# v2.5.29 — Failed construction and native state maintenance

- Close allocated scanner resources on constructor exceptions/interruption, including failures after ledger creation.
- Protect SQLite row-factory/schema-version inspection as well as migration; close on initialization failure/interruption while preserving the original exception.
- Make scanner instances single-use; serialize start admission so duplicate/concurrent calls cannot operate on a closed ledger or close another active start.
- Move process signal installation out of construction; install only during main-thread start and restore prior handlers after success, failure or partial installation. Respect host replacement handlers.
- Track cleanup completion per resource; retries attempt only failed cleanup/invalidation steps.
- Clear MT5 readiness on failed initialization/resolution, health-query exceptions and shutdown errors. Clean initialized sessions on connection exceptions; retain uncertain shutdown ownership for retry before reinitialization.
- Avoid calling global MT5 shutdown from a never-initialized disconnected instance. This does not provide independent SDK sessions; the live backtest block remains.
- Validate feed configuration and historical request arguments before SDK calls; reject unsupported timeframes, invalid bar counts/closed_only and invalid tick ranges explicitly.
- Add 41 regressions; advance build to 2.5.29. Schemas remain web/paper/tracker 4/3/3. No strategy or automatic order execution added.
