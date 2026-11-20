> Latest standalone Radar context display changes: see `../RADAR_CONTEXT_REVISION_REPORT.md`.

# Start here — session label/time consistency revision

This complete source-based project includes the desktop application and the separate browser edition. For desktop prerequisites, safe setup and launch, read `START_HERE_v2.5.135.md`. Back up existing data, stop the app and extract into a fresh directory; do not overwrite a running installation.

## Latest desktop Radar revision

The standalone desktop Radar view (`/radar`) now treats malformed candidate details and indicator values as unavailable instead of filling in misleading values. See the complete bundle’s `RADAR_INTEGRITY_REVISION_REPORT.md` for the precise scope and test results. The session consistency changes below remain in place.

## What changed

When the separate `research_context` field is present, the dashboard now checks that each recognized session label matches the UTC hour of its nominal closed-candle decision time under the existing detector's fixed-hour rules. Inconsistent evidence is unavailable; the enabled session filter hides its setups, and the checklist and filter status show the mismatch. Turning the filter off can show such setups with an unavailable-context warning. This may change displayed setups and research alerts when inputs are inconsistent.

The label and time may agree while both are wrong or old. This is not an independent market calendar, data authentication, a broker finality guarantee or a current-session check. The browser check does not itself impose a maximum decision-time age; the current scanner has separate nominal candle-readiness checks. Legacy snapshots with no `research_context` use the older, less-strict signal-list fallback. The new check does not run on that fallback. Changes to the Python session detector's UTC ranges require updating the browser mapping and parity tests together.

Earlier improvements and the original v2.5.135 desktop source are included. Research/shadow only; execution remains disabled. Native Windows/MT5, real broker data and long-running operation were not tested. See the root `AUDIT_AND_VALIDATION.md` for details.
