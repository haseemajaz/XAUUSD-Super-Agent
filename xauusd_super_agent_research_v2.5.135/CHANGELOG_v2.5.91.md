# v2.5.91 — launcher cleanup stabilization

- Attempt all scanner resource cleanup actions despite cleanup/diagnostic faults; keep incomplete actions available for explicit retry.
- Preserve primary scanner construction/start/CLI and server startup/app-run errors across secondary cleanup failures.
- Retain failed signal-handler restorations for explicit retry; do not overwrite host replacements.
- Guard server worker-coordinator creation and exit-hook registration; attempt cancellation and ownership cleanup independently without bypassing worker draining.
- Add 36 regression methods; companion evidence contains a 728-case independent fault matrix and retained gates.
- No trading-strategy, sizing, risk-limit, dependency, schema or runtime-data changes.

Enhancements remain paused. Ordinary scanner cleanup's existing False-return/outer-ownership limitation is not resolved by this patch. See DEEP_AUDIT_REPORT_v2.5.91.md. Native Windows/MT5 and authentic broker acceptance remain open. This release is not live-trading approval.
