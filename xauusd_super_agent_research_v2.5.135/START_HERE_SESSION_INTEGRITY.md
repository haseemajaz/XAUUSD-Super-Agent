# Start here — session-context integrity revision

This is the complete source-based desktop application based on v2.5.135, with later dashboard and context revisions included. See `START_HERE_v2.5.135.md` for prerequisites, safe setup and launch. Back up your data, stop the app, and extract this complete project into a fresh directory; do not overwrite a running installation.

## Latest change

When the separate `research_context` field is present, the Setups session filter and selected-observation checklist now require a recognized, non-conflicting same-timeframe label with neutral direction and a valid, consistent UTC decision time no later than the scan publication time (with a one-second tolerance). An absent or invalid scan time, malformed direction, timestamp or context cannot establish session quality. The filter hides such setups when on; when explicitly off, its card warns that context is unavailable. This can change the setups shown and associated research alerts for malformed data.

The status explains why evidence is unavailable. The checklist shows the nominal closed-candle decision time when available. This is not a live session clock, independent verification, or trade approval. Alligator context also rejects impossible calendar dates. Legacy snapshots without the separate context field retain the older signal-list fallback; they do not receive the new strict direction and required-time checks. A present empty or malformed field never uses the fallback.

Research/shadow only; execution remains disabled. These changes do not validate the detector, broker clocks, data authenticity, or strategy performance. Native Windows/MT5 and live broker acceptance have not been tested. See the root `AUDIT_AND_VALIDATION.md` for exact scope and limitations.
