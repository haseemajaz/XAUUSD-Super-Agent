# Desktop session-history enhancement

This complete project bundle is based on the v2.5.135 research desktop application. Follow `START_HERE_v2.5.135.md` for installation and operation. No previous package or patch is required. The desktop engine retains its v2.5.135 version identifier; this is a bundle-level UI revision, not a claim that the trading or research engine is a new version.

## What changed

In the desktop dashboard's History tab, search the retained observations by name, timeframe or signal, or filter by Buy, Sell or Watch. The result count shows the number matching out of all retained entries. Clear history filters restores the list. Filters are local display controls; they do not delete or modify observations or change other dashboard filters. When the feed is unavailable, existing freshness checks still disable detail actions.

History is not a complete scanner or alerts audit log: eligible scan cycles may record a top observation, with at most one entry per name and timeframe while retained. Up to 80 entries are kept in this page session; reloading clears them.

Research/shadow only, execution disabled. This is not a standalone installer. Native Windows, MT5 and real-broker operation have not been verified as part of this revision. See the bundle's `AUDIT_AND_VALIDATION.md` for this round's checks and limitations.
